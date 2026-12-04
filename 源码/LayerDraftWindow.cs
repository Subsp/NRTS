using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace LayerDesk {
internal sealed class LayerManifest {
    public List<Dictionary<string,object>> errorNotes; public string scope; public List<LayerDimension> dimensions; public string[] skipped,errors;public bool failed;public int? documentCount;
}
internal sealed class LayerDimension {
    public string id,name,path; public override string ToString(){return name;}
}
internal sealed class LayerProgress {public string stage,errorCode,text,result,activity,directory;public int done,total;}

internal sealed class LayerDraftWindow:WorkbenchForm {
    readonly Project project; readonly string scope;readonly Action<string,EvidenceSource> open;readonly Action changed;
    readonly ComboBox dims=new WorkbenchTheme.Choices{DropDownStyle=ComboBoxStyle.DropDownList,Width=140};
    readonly ProgressBar progress=new ProgressBar{Dock=DockStyle.Top,Height=12,AccessibleName="一键建立进度"};
    readonly Label status=new Label{Dock=DockStyle.Top,Height=40,TextAlign=ContentAlignment.MiddleLeft,Padding=new Padding(10,0,0,0),AutoEllipsis=true};
    readonly TextBox activity=new TextBox{Dock=DockStyle.Fill,ReadOnly=true,Multiline=true,ScrollBars=ScrollBars.Vertical,AccessibleName="当前任务活动"};
    readonly Button reread=new Button{Text="指定重读 ▾",AutoSize=true};
    readonly Button retry=new Button{Text="更新草稿",AutoSize=true,Visible=false},records=new Button{Text="打开任务记录",AutoSize=true,Visible=false};
    readonly SplitContainer split=new SplitContainer{Dock=DockStyle.Fill,Size=new Size(940,610),SplitterDistance=490};
    readonly FlowLayoutPanel header=new FlowLayoutPanel{Dock=DockStyle.Top,AutoSize=true,WrapContents=true};
    readonly FlowLayoutPanel actions=new FlowLayoutPanel{Dock=DockStyle.Bottom,Height=38,Visible=false};
    readonly Timer clock=new Timer{Interval=500};
    readonly Stopwatch elapsed=new Stopwatch();
    string stage,runDirectory;int done,total;
    readonly Button exclude=new Button{Text="暂不采用选中项",AutoSize=true},conflicts=new Button{Text="检查草稿冲突",AutoSize=true};
    readonly CheckBox showExcluded=new CheckBox{Text="显示暂不采用项",AutoSize=true};
    readonly Button previewGraph=new Button{Text="在主画布预览",AutoSize=true},selectAll=new Button{Text="勾选 Agent 建议",AutoSize=true};
    readonly ListView rows=new ListView{Dock=DockStyle.Fill,View=View.Details,FullRowSelect=true,HideSelection=false,CheckBoxes=true,MultiSelect=true};
    readonly TextBox detail=new TextBox{Dock=DockStyle.Fill,Multiline=true,ReadOnly=true,ScrollBars=ScrollBars.Vertical};
    readonly ComboBox citations=new WorkbenchTheme.Choices{Dock=DockStyle.Top,DropDownStyle=ComboBoxStyle.DropDownList};
    readonly Button original=new Button{Text="打开选中原文",AutoSize=true},apply=new Button{Text="应用勾选项",AutoSize=true};
    readonly Button detailToggle=new Button{Text="展开证据与说明",AutoSize=true};
    readonly Dictionary<string,ListViewItem> items=new Dictionary<string,ListViewItem>();
    readonly Dictionary<string,HashSet<string>> checks=new Dictionary<string,HashSet<string>>();
    RefinementPlan plan;LayerManifest manifest;Process process; OwnedProcess owned;string manifestFile,decisionFile;bool filling,busy,stopping,checking;
    LayerReview reviewState=new LayerReview();
    readonly Action<string,List<RefinementRow>,bool> preview;
    internal string LastApplication {get;private set;}
    public LayerDraftWindow(Project project,string scope,Action<string,EvidenceSource> open,Action changed,Action<string,List<RefinementRow>,bool> preview){
        this.project=project;this.scope=scope;this.open=open;this.changed=changed;this.preview=preview;
        Text=project.Items[scope].Part.name+" · 一键建立";Size=new Size(1000,730);MinimumSize=new Size(720,540);
        header.Controls.Add(new Label{Text="应用范围：当前图类型",AutoSize=true,Margin=new Padding(10,9,3,0)});header.Controls.Add(dims);
        apply.AccessibleDescription="只应用当前图类型下勾选的建议。";
        WorkbenchTheme.Primary(apply);header.Controls.Add(apply);header.Controls.Add(original);
        header.Controls.Add(previewGraph);header.Controls.Add(detailToggle);
        split.Panel2Collapsed=true;detailToggle.Click+=(s,e)=>{split.Panel2Collapsed=!split.Panel2Collapsed;detailToggle.Text=split.Panel2Collapsed?"展开证据与说明":"收起证据与说明";};
        var tools=new FlowLayoutPanel{Dock=DockStyle.Bottom,AutoSize=true};
        tools.Controls.AddRange(new Control[]{selectAll,conflicts,exclude,showExcluded});
        rows.Columns.Add("建议和待确认内容",420);rows.Resize+=(s,e)=>rows.Columns[0].Width=Math.Max(80,rows.ClientSize.Width-5);
        split.Panel1.Controls.Add(rows);split.Panel2.Controls.Add(detail);split.Panel2.Controls.Add(citations);
        actions.Controls.AddRange(new Control[]{retry,reread,records});
        activity.Visible=false;Controls.Add(split);Controls.Add(activity);Controls.Add(tools);Controls.Add(actions);Controls.Add(header);Controls.Add(progress);Controls.Add(status);
        split.VisibleChanged+=(s,e)=>tools.Visible=split.Visible;
        clock.Tick+=(s,e)=>UpdateStatus();Disposed+=(s,e)=>clock.Dispose();
        retry.Click+=(s,e)=>Generate(true);
        reread.Click+=(s,e)=>{if(plan==null)return;
            var menu=new WorkbenchTheme.Menu{ShowImageMargin=false};string dim=plan.dimension;
            menu.Items.Add("重读当前图类型的全部资料",null,(a,b)=>Generate(true,dim));
            foreach(var r in plan.readings??new List<LayerReading>()){
                var token=(String.IsNullOrEmpty(r.documentId)?r.file:r.documentId)+"/"+dim;
                menu.Items.Add(r.file.Replace("&","&&"),null,(a,b)=>Generate(true,token));
            }
            menu.Closed+=(a,b)=>PostIfOpen(this,menu.Dispose);menu.Show(reread,new Point(0,reread.Height));
        };
        records.Click+=(s,e)=>Try(()=>{Project.Check(Directory.Exists(runDirectory),"找不到任务记录目录，可能已移动或删除。");Process.Start(new ProcessStartInfo(runDirectory){UseShellExecute=true});});
        rows.SelectedIndexChanged+=(s,e)=>Describe();dims.SelectedIndexChanged+=(s,e)=>{if(!filling)Try(Choose);};
        rows.ItemCheck+=(s,e)=>Cascade(e);rows.ItemChecked+=(s,e)=>{if(!filling&&IsHandleCreated)PostIfOpen(this,()=>{State();Preview(false);});};
        selectAll.Click+=(s,e)=>Try(()=>{SelectAgent();Preview(true);});
        conflicts.Click+=(s,e)=>ExcludeConflicts();
        exclude.Click+=(s,e)=>Try(ExcludeSelected);showExcluded.CheckedChanged+=(s,e)=>Try(Choose);
        previewGraph.Click+=(s,e)=>Try(()=>Preview(true));
        FormClosed+=(s,e)=>preview(null,null,false);
        original.Click+=(s,e)=>Try(OpenProof);apply.Click+=(s,e)=>Try(Apply);
        FormClosed+=(s,e)=>{stopping=true;if(owned!=null)owned.Stop();};
        Disposed+=(s,e)=>{stopping=true;if(owned!=null)owned.Stop();};
        State();
    }
    void SelectAgent(){
        if(plan==null)return;
        var d=dims.SelectedItem as LayerDimension;
        if(d!=null&&!String.IsNullOrEmpty(plan.agentBaseRevision)){
            var fresh=RefinementArchive.Read(d.path);
            plan.agentSelectedKeys=fresh.agentSelectedKeys;
        }
        var chosen=plan.AgentSuggestedKeys();
        filling=true;
        try{
            var selected=checks[plan.dimension];selected.Clear();
            foreach(var i in items.Values)i.Checked=false;
            var index=plan.Index();
            foreach(var row in plan.selectionRows){
                if(!chosen.Contains(row.key)||!items.ContainsKey(row.key)||reviewState.excluded.ContainsKey(row.key))continue;
                if(row.Dependencies().Any(k=>index.ContainsKey(k)&&!selected.Contains(k)))continue;
                selected.Add(row.key);items[row.key].Checked=true;
            }
        }finally{filling=false;}
        State();
        status.Text="已选择 "+CheckedKeys().Count()+" 项；其余候选保留供决策。";
    }
    internal HashSet<string> SelectionSnapshot(){return new HashSet<string>(CheckedKeys());}
    internal void SelectFromCanvas(string key){
        if(busy||checking||plan==null||!items.ContainsKey(key))return;
        var item=items[key];
        item.Selected=true;item.EnsureVisible();item.Checked=!item.Checked;
        State();Preview(false);
    }
    void Try(Action a){try{a();}catch(Exception e){WorkbenchNotice.Show(this,e.Message,"一键建立");}}
    void ShowActivity(bool visible){
        activity.Visible=visible;split.Visible=header.Visible=!visible;
    }
    void UpdateStatus(){
        var t=elapsed.Elapsed;
        status.Text=stage+(total>0?"　已结束 "+done+"/"+total+" 个任务":"")+" · 用时 "+(int)t.TotalMinutes+" 分 "+t.Seconds+" 秒";
    }
    void SetActivity(string text){
        string value=(text??"").Replace("\r\n","\n").Replace("\n",Environment.NewLine);
        if(value!=activity.Text)activity.Text=value;
    }
    public async void Generate(bool update=false,string rereadTarget=null){
        if(busy||checking||stopping||!update&&manifest!=null)return;busy=true;State();retry.Visible=records.Visible=actions.Visible=false;
        string failureCode=null;bool partial=false,failed=false;
        stage="正在准备生成草稿…";runDirectory=null;done=total=0;elapsed.Restart();clock.Start();UpdateStatus();
        SetActivity("当前层："+project.Items[scope].Part.name+Environment.NewLine+"正在准备读取资料。");
        ShowActivity(true);progress.Value=0;progress.Style=ProgressBarStyle.Marquee;
        try{
            string script=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"智能体","layer_build.py");
            var start=new ProcessStartInfo(SourceDocument.PythonRuntime(),String.Join(" ",new[]{script,"--project",project.Root,"--scope",scope}.Select(TopologyTask.Quote))+(update?" --update":"")+(rereadTarget==null?"":" --reread "+TopologyTask.Quote(rereadTarget))){
                UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,
                StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
            start.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
            string preferred=start.EnvironmentVariables["TOPOLOGY_CODEX"];
            string cli=await Task.Run(()=>{try{return ParameterAgent.FindCli(preferred);}catch(InvalidDataException){return null;}});
            if(stopping)return;if(cli!=null)start.EnvironmentVariables["TOPOLOGY_CODEX"]=cli;
            process=Process.Start(start);owned=new OwnedProcess(process);var stderr=process.StandardError.ReadToEndAsync();string line,path=null;
            while((line=await process.StandardOutput.ReadLineAsync())!=null){
                if(stopping)continue;var p=Project.Decode<LayerProgress>(line);
                total=p.total;done=p.done;
                if(!String.IsNullOrWhiteSpace(p.text))stage=p.text;
                if(p.stage=="failed"||p.stage=="busy"){failed=true;if(failureCode==null)failureCode=p.errorCode;}
                if(p.stage=="partial"){partial=true;failureCode=p.errorCode;}
                UpdateStatus();
                progress.Style=p.total<=0?ProgressBarStyle.Marquee:ProgressBarStyle.Continuous;
                progress.Maximum=Math.Max(1,p.total);progress.Value=Math.Max(0,Math.Min(p.done,progress.Maximum));
                if(!String.IsNullOrEmpty(p.activity))SetActivity(p.activity);
                if(p.directory!=null){runDirectory=p.directory;actions.Visible=records.Visible=true;}
                if(p.result!=null)path=p.result;
            }
            await Task.Run(()=>process.WaitForExit());string errors=await stderr;if(stopping)return;
            Project.Check(process.ExitCode==0,"生成中断（退出代码 "+process.ExitCode+"）。"+Environment.NewLine+
                (String.IsNullOrWhiteSpace(errors)?"最后阶段："+stage:errors.Trim()));
            Project.Check(!String.IsNullOrWhiteSpace(path),failed?stage:"生成任务已结束，但没有返回可打开的草稿。最后阶段："+stage);
            LoadManifest(path);runDirectory=Path.GetDirectoryName(path);actions.Visible=records.Visible=true;
            bool unsuccessful=failed||manifest.failed;
            var reasons=(manifest.errors??new string[0]).Where(x=>!String.IsNullOrWhiteSpace(x)).ToList();
            if(reasons.Count==0&&manifest.errorNotes!=null)reasons.AddRange(manifest.errorNotes.Where(n=>n!=null&&n.ContainsKey("reason")).Select(n=>Convert.ToString(n["reason"])));
            bool issues=unsuccessful||partial||reasons.Count>0;
            ShowActivity(unsuccessful);retry.Visible=true;
            if(issues){
                status.Text=unsuccessful?"本次生成未完成。可点击“更新草稿”重试。":"已打开部分草稿。可点击“更新草稿”继续尝试。";
                if(unsuccessful)SetActivity(reasons.Count>0?String.Join(Environment.NewLine,reasons):stage);
                if(!String.IsNullOrEmpty(failureCode))status.Text+=" 记录代码："+failureCode;
            }else status.Text=manifest.documentCount==0?"本次没有找到可用于生成的资料。":stage+"　·　"+project.Items[scope].Part.name;
        }catch(Exception ex){if(!stopping){status.Text="草稿生成未完成，请查看下方原因后重试。";ShowActivity(true);SetActivity(ex.GetBaseException().Message+(String.IsNullOrEmpty(failureCode)?"":Environment.NewLine+"记录代码："+failureCode));actions.Visible=retry.Visible=true;}}
        finally{if(owned!=null){owned.Dispose();owned=null;}if(process!=null){process.Dispose();process=null;}busy=false;if(!stopping){clock.Stop();elapsed.Stop();progress.Style=ProgressBarStyle.Continuous;State();}}
    }
    internal void LoadManifest(string file){
        if(file==manifestFile)return;
        var next=Project.Decode<LayerManifest>(File.ReadAllText(file));Project.Check(next.scope==scope,"草稿不属于当前层。");
        manifest=next;checks.Clear();plan=null;filling=true;
        try{dims.Items.Clear();foreach(var d in manifest.dimensions)dims.Items.Add(d);
            var sketch=manifest.dimensions.Find(d=>d.id=="示意图");if(dims.Items.Count>0)dims.SelectedIndex=sketch==null?0:dims.Items.IndexOf(sketch);
        }finally{filling=false;}Choose();manifestFile=file;
        if(plan!=null&&plan.agentSelectedKeys!=null){SelectAgent();Preview(true);}
    }
    void Choose(){
        var d=dims.SelectedItem as LayerDimension;plan=null;var notes=new List<ReviewNote>();
        decisionFile=null;reviewState=new LayerReview();
        if(d!=null&&d.path!=null){
            decisionFile=LayerReview.StatePath(d.path);reviewState=LayerReview.Read(decisionFile);
            plan=RefinementArchive.Read(d.path);Project.Check(plan.scope==scope&&plan.dimension==d.id,"这份草稿的对象或图类型与当前选择不符。");
            notes.AddRange(plan.DeferredNotes());
            if(plan.invalidEvidence!=null&&plan.invalidEvidence.Count>0){
                string oldLabel=plan.invalidEvidence.Count+" 条引文未通过校验";
                var note=new ReviewNote(new Dictionary<string,object>{{"subject",plan.invalidEvidence},{"category","unresolved"},
                    {"issueCode","evidence.invalid"},{"reason",plan.invalidEvidence.Count+" 条引文未通过检查，请核对引用位置和原文。"}},scope,d.id);
                note.legacyKey=LayerReview.NoteId(oldLabel);notes.Add(note);
            }
        }
        if(manifest!=null){
            string dimension=d==null?"":d.id;
            if(manifest.errorNotes!=null){
                foreach(var entry in manifest.errorNotes){
                    if(entry==null)continue;
                    var note=new ReviewNote(entry,scope,dimension);
                    note.legacyKey=LayerReview.NoteId(note.detail);
                    notes.Add(note);
                }
            }else notes.AddRange((manifest.errors??new string[0]).Select(n=>new ReviewNote(n)));
            foreach(var skipped in manifest.skipped??new string[0]){
                var note=new ReviewNote(new Dictionary<string,object>{{"subject",skipped},{"issueCode","dimension.incomplete"},
                    {"category","unresolved"},{"reason",skipped+" · 请补全此图类型的生成规则。"}},scope,dimension);
                note.legacyKey=LayerReview.NoteId(skipped+" · 维度定义待补齐");notes.Add(note);
            }
        }
        ReviewNote.Disambiguate(notes);
        if(decisionFile!=null)reviewState=LayerReview.ReconcileNotes(decisionFile,notes,plan);
        var data=plan==null?new List<RefinementRow>():plan.selectionRows;HashSet<string> keep=null;
        bool firstSelection=false;
        if(d!=null){
            if(!checks.TryGetValue(d.id,out keep)){checks[d.id]=keep=new HashSet<string>();firstSelection=true;}
            keep.ExceptWith(reviewState.excluded.Keys);
        }
        filling=true;rows.BeginUpdate();
        try{rows.Items.Clear();items.Clear();
            foreach(var r in data){
                string reason;bool omitted=reviewState.excluded.TryGetValue(r.key,out reason);
                if(omitted&&!showExcluded.Checked)continue;
                string label=r.kind=="sketch"?r.left+"  "+r.name+"  "+r.right:r.kind=="binding"?"资料 · "+r.name:r.kind=="object"?"对象 · "+r.name:r.kind=="port"?"端口 · "+r.name:"连线 · "+r.name;
                if(!String.IsNullOrEmpty(r.conflictGroup)){
                    var review=(plan.agentConflictReviews??new List<AgentConflictReview>()).FirstOrDefault(x=>x!=null&&x.group==r.conflictGroup);
                    label+=(review!=null&&review.status=="recommended"&&review.selected==r.key?" · Agent 推荐":" · 竞争主张")+" · "+r.direction+" "+r.pathKind+" "+r.via;
                }
                if(r.kind=="edge"){var src=data.First(x=>x.key==r.source);var dst=data.First(x=>x.key==r.target);label+="　"+src.name+" — "+dst.name;}
                if(AgentBatchReview.Supported(plan,r)!=null)label+=" · 已回读";
                else if(SemanticReview.Required(r))label+=" · 待核";
                label=reviewState.Caption(r.key)+label;
                var item=new ListViewItem(label){Name=r.key,Tag=r};items.Add(r.key,item);rows.Items.Add(item);
            }
            foreach(var note in notes){
                bool omitted=reviewState.excluded.ContainsKey(note.key);
                if(!omitted||showExcluded.Checked)rows.Items.Add(new ListViewItem((omitted?"暂不采用 · ":note.conflict?"冲突 · ":"待确认 · ")+note.caption){Name=note.key,Tag=note,ForeColor=WorkbenchTheme.Muted});
            }
            if(showExcluded.Checked&&plan!=null&&plan.readings!=null)foreach(var reading in plan.readings){
                string label=reading.file+" · "+reading.finding;
                rows.Items.Add(new ListViewItem(label){Tag=label+Environment.NewLine+reading.note,ForeColor=WorkbenchTheme.Muted});
            }
            if(rows.Items.Count>0)rows.Items[0].Selected=true;
        }finally{rows.EndUpdate();filling=false;}
        filling=true;
        try{if(keep!=null)foreach(var k in keep){ListViewItem i;if(!reviewState.excluded.ContainsKey(k)&&items.TryGetValue(k,out i))i.Checked=true;}}
        finally{filling=false;}
        if(firstSelection&&plan!=null&&plan.agentSelectedKeys!=null)SelectAgent();
        Describe();State();Preview(false);
    }
    void Preview(bool activate){
        if(plan!=null){
            // Keep unresolved alternatives visible; the selection is a separate transaction state.
            preview(plan.dimension,plan.selectionRows.Where(r=>!reviewState.excluded.ContainsKey(r.key)).ToList(),activate);
        }
        else preview(null,null,false);
    }
    void Cascade(ItemCheckEventArgs e){
        if(filling)return;var row=rows.Items[e.Index].Tag as RefinementRow;
        if(row==null||reviewState.excluded.ContainsKey(row.key)){e.NewValue=CheckState.Unchecked;return;}
        bool check=e.NewValue==CheckState.Checked;filling=true;
        try{var todo=new Stack<string>();var visited=new HashSet<string>();todo.Push(row.key);
            while(todo.Count>0){string k=todo.Pop();if(!visited.Add(k))continue;
                if(check)checks[plan.dimension].Add(k);else checks[plan.dimension].Remove(k);
                if(k!=row.key)items[k].Checked=check;
                var deps=check?((RefinementRow)items[k].Tag).Dependencies().Where(items.ContainsKey):
                    items.Values.Select(i=>(RefinementRow)i.Tag).Where(r=>r.Dependencies().Contains(k)).Select(r=>r.key);
                foreach(string v in deps)todo.Push(v);
            }
        }finally{filling=false;}
    }
    void Describe(){
        citations.Items.Clear();var item=rows.SelectedItems.Cast<ListViewItem>().FirstOrDefault();var row=item==null?null:item.Tag as RefinementRow;
        var note=item==null?null:item.Tag as ReviewNote;
        if(row==null)detail.Text=item==null?"":note==null?Convert.ToString(item.Tag):note.detail;
        else{
            detail.Text=String.Join(Environment.NewLine,new[]{item.Text,SemanticReview.Prompt(row),plan.PreviousDecision(row.key),row.direction,row.condition,row.note,row.carrier}
                .Concat(row.evidence.Select(p=>p.doc+" · "+p.location+Environment.NewLine+p.text+Environment.NewLine+p.observation)).Where(v=>!String.IsNullOrWhiteSpace(v)));
        }
        foreach(var p in row!=null?row.evidence:note!=null?note.proofs:new List<RefinementProof>()){
            if(note!=null)detail.AppendText(Environment.NewLine+p.doc+" · "+p.location+"　"+(p.versionScope==null?"":p.versionScope.revision)+Environment.NewLine+p.text);
            citations.Items.Add(p.doc+" · "+p.location);
        }
        if(row!=null&&!String.IsNullOrEmpty(row.conflictGroup)){
            var investigation=(plan.agentConflictReviews??new List<AgentConflictReview>()).FirstOrDefault(x=>x!=null&&x.group==row.conflictGroup);
            if(investigation!=null){
                detail.AppendText(Environment.NewLine+"Agent 调查 · "+investigation.reason);
                var alternative=(investigation.alternatives??new List<AgentConflictAlternative>()).FirstOrDefault(a=>a!=null&&a.key==row.key);
                if(alternative!=null){
                    detail.AppendText(Environment.NewLine+alternative.verdict+" · "+alternative.reason);
                    foreach(var proof in alternative.evidence??new List<RefinementProof>())
                        detail.AppendText(Environment.NewLine+proof.doc+" · "+proof.location+" · "+proof.text);
                }
            }
        }
        if(citations.Items.Count>0)citations.SelectedIndex=0;
        AdoptionResult accepted;if(item!=null&&reviewState.applied.TryGetValue(item.Name,out accepted))detail.AppendText(Environment.NewLine+accepted.status+" · 工程标识 "+accepted.modelId);
        string reason;if(item!=null&&reviewState.excluded.TryGetValue(item.Name,out reason))detail.Text="暂不采用 · "+reason+Environment.NewLine+detail.Text;
        State();
    }
    void State(){
        bool ready=!busy&&!checking;
        reread.Visible=plan!=null;reread.Enabled=ready&&plan!=null;
        rows.Enabled=dims.Enabled=retry.Enabled=showExcluded.Enabled=ready;previewGraph.Enabled=selectAll.Enabled=ready&&plan!=null&&plan.selectionRows.Count>0;
        apply.Enabled=ready&&CheckedKeys().Any();conflicts.Enabled=ready&&plan!=null;original.Enabled=citations.SelectedIndex>=0;
        var sel=rows.SelectedItems.Cast<ListViewItem>().Where(i=>i.Name!="").ToList();
        exclude.Enabled=ready&&decisionFile!=null&&sel.Count>0;
        exclude.Text=sel.Count>0&&sel.All(i=>reviewState.excluded.ContainsKey(i.Name))?"恢复选中项":"暂不采用选中项";
    }
    IEnumerable<string> CheckedKeys(){
        HashSet<string> chosen;return plan!=null&&checks.TryGetValue(plan.dimension,out chosen)?chosen.AsEnumerable():Enumerable.Empty<string>();
    }
    void ExcludeSelected(){
        var selected=rows.SelectedItems.Cast<ListViewItem>().Where(i=>i.Name!="").Select(i=>i.Name).ToList();
        bool restore=selected.All(reviewState.excluded.ContainsKey);
        var keys=new HashSet<string>(selected);
        if(restore){
            foreach(var r in plan.selectionRows.AsEnumerable().Reverse())if(keys.Contains(r.key))keys.UnionWith(r.Dependencies().Where(items.ContainsKey));
        }else keys=Project.Dependents(plan,keys);
        LayerReview.Decide(decisionFile,keys,restore?"恢复":"排除","人工排除或恢复");
        Choose();status.Text=(restore?"已恢复 ":"已排除 ")+keys.Count+" 项";
    }
    void ExcludeConflicts(){
        if(busy||checking||plan==null)return;
        var keys=CheckedKeys().ToArray();var current=plan;
        if(keys.Length==0)keys=plan.selectionRows.Where(r=>!reviewState.excluded.ContainsKey(r.key)).Select(r=>r.key).ToArray();
        checking=true;State();status.Text="正在检查建议是否可以应用…";
        Task.Run(()=>project.CheckSelection(current,keys)).ContinueWith(task=>{
            PostIfOpen(this,()=>FinishConflictCheck(task));
        },TaskScheduler.Default);
    }
    void FinishConflictCheck(Task<Dictionary<string,string>> task){
        if(stopping)return;
        try{
            var problems=task.GetAwaiter().GetResult();
            foreach(var note in rows.Items.Cast<ListViewItem>().Select(i=>i.Tag).OfType<ReviewNote>().Where(n=>n.conflict&&!reviewState.excluded.ContainsKey(n.key)))problems[note.key]=note.detail;
            // Do not discard an unresolved competing claim just because the selected set is invalid.
            var affected=new HashSet<string>(problems.Keys);
            var checkedSet=checks[plan.dimension];checkedSet.ExceptWith(affected);
            Choose();status.Text=problems.Count==0?"当前选择通过工程结构检查。":"有 "+problems.Count+" 个问题或依赖项已取消选择；候选与原文仍保留。";
            Preview(false);
        }catch(Exception ex){if(!stopping)status.Text=ex.GetBaseException().Message;}
        finally{checking=false;State();}
    }
    void OpenProof(){var tag=rows.SelectedItems[0].Tag;var r=tag as RefinementRow;
        var c=(r!=null?r.evidence:((ReviewNote)tag).proofs)[citations.SelectedIndex].Citation();
        string file=LayerLiterature.Resolve(new Project(project.Root),c);Project.Check(file!=null,"工程中找不到这条引用对应的资料文件。");open(file,c);}
    void Apply(){
        var keys=CheckedKeys().ToArray();
        List<AdoptionResult> results;
        try{LayerReview.VerifySelection(decisionFile,keys);if(!SemanticReview.Confirm(this,project,plan,keys,decisionFile,open))return;results=LayerReview.Adopt(decisionFile,project,plan,keys);}
        catch(Project.RowConflict ex){
            foreach(ListViewItem i in rows.SelectedItems.Cast<ListViewItem>().ToList())i.Selected=false;
            var item=items[ex.Key];item.Selected=true;item.EnsureVisible();detail.Text=ex.Message+Environment.NewLine+detail.Text;
            status.Text="这项建议暂时无法应用。已选中相关项，请查看原因。";return;
        }
        LastApplication=ApplicationSummary(results,project.Items[scope].Part.name);
        if(changed!=null)changed();
        checks[plan.dimension].Clear();filling=true;
        try{foreach(var item in items.Values)item.Checked=false;}finally{filling=false;}
        Choose();status.Text=LastApplication;State();
    }
    internal static string ApplicationSummary(List<AdoptionResult> results,string objectName){
        string counts=String.Join("，",results.GroupBy(x=>x.status).Select(g=>g.Key+" "+g.Count()+" 项"));
        return (results.Any(r=>r.status=="新增"||r.status=="更新")?"已将勾选项应用到「"+objectName+"」。":"本次没有更改工程对象或关系。")+counts;
    }
}
public partial class MainForm {
    void OpenLayerBuild(){
        var origin=model;var scope=canvas.Scope;
        LayerDraftWindow window=null;
        window=(LayerDraftWindow)ShowPage(PageKey("本层初建",origin.Root,scope),
            ()=>new LayerDraftWindow(origin,scope,ShowOriginal,()=>{if(IsCurrent(origin)&&draftScope==scope)draftRows=null;RefreshAfter(origin,window.LastApplication);},
                (dim,rows,activate)=>{
                    if(rows!=null&&window!=null&&(activate||
                        draftRows!=null&&draftRoot==origin.Root&&draftScope==scope&&IsCurrent(origin)&&canvas.Scope==scope)){
                        draftDecision=key=>{if(!window.IsDisposed)window.SelectFromCanvas(key);};
                        draftSelection=()=>window.SelectionSnapshot();
                    }
                    PreviewLayer(origin,scope,dim,rows,activate);
                }));
        window.Generate();
    }
}
}
