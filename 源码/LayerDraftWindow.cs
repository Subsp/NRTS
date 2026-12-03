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
    public string scope; public List<LayerDimension> dimensions; public string[] skipped,errors;public bool failed;public int? documentCount;
}
internal sealed class LayerDimension {
    public string id,name,path; public override string ToString(){return name;}
}
internal sealed class LayerProgress {public string text,result,activity,directory;public int done,total;}

internal sealed class LayerDraftWindow:WorkbenchForm {
    readonly Project project; readonly string scope;readonly Action<string,EvidenceSource> open;readonly Action changed;
    readonly ComboBox dims=new WorkbenchTheme.Choices{DropDownStyle=ComboBoxStyle.DropDownList,Width=140};
    readonly ProgressBar progress=new ProgressBar{Dock=DockStyle.Top,Height=12,AccessibleName="一键建立进度"};
    readonly Label status=new Label{Dock=DockStyle.Top,Height=40,TextAlign=ContentAlignment.MiddleLeft,Padding=new Padding(10,0,0,0),AutoEllipsis=true};
    readonly TextBox activity=new TextBox{Dock=DockStyle.Fill,ReadOnly=true,Multiline=true,ScrollBars=ScrollBars.Vertical,AccessibleName="当前任务活动"};
    readonly Button reread=new Button{Text="指定重读 ▾",AutoSize=true};
    readonly Button retry=new Button{Text="更新资料",AutoSize=true,Visible=false},records=new Button{Text="打开任务记录",AutoSize=true,Visible=false};
    readonly SplitContainer split=new SplitContainer{Dock=DockStyle.Fill,Size=new Size(940,610),SplitterDistance=490};
    readonly FlowLayoutPanel header=new FlowLayoutPanel{Dock=DockStyle.Top,AutoSize=true,WrapContents=true};
    readonly FlowLayoutPanel actions=new FlowLayoutPanel{Dock=DockStyle.Bottom,Height=38,Visible=false};
    readonly Timer clock=new Timer{Interval=500};
    readonly Stopwatch elapsed=new Stopwatch();
    string stage,runDirectory;int done,total;
    readonly Button exclude=new Button{Text="排除选中行",AutoSize=true},conflicts=new Button{Text="排除冲突项",AutoSize=true};
    readonly CheckBox showExcluded=new CheckBox{Text="显示已排除",AutoSize=true};
    readonly Button previewGraph=new Button{Text="在主画布预览",AutoSize=true},selectAll=new Button{Text="勾选全部候选",AutoSize=true};
    readonly ListView rows=new ListView{Dock=DockStyle.Fill,View=View.Details,FullRowSelect=true,HideSelection=false,CheckBoxes=true,MultiSelect=true};
    readonly TextBox detail=new TextBox{Dock=DockStyle.Fill,Multiline=true,ReadOnly=true,ScrollBars=ScrollBars.Vertical};
    readonly ComboBox citations=new WorkbenchTheme.Choices{Dock=DockStyle.Top,DropDownStyle=ComboBoxStyle.DropDownList};
    readonly Button original=new Button{Text="打开选中原文",AutoSize=true},apply=new Button{Text="采纳本维度勾选项",AutoSize=true};
    readonly Dictionary<string,ListViewItem> items=new Dictionary<string,ListViewItem>();
    readonly Dictionary<string,HashSet<string>> checks=new Dictionary<string,HashSet<string>>();
    RefinementPlan plan;LayerManifest manifest;Process process; OwnedProcess owned;string manifestFile,decisionFile;bool filling,busy,stopping,checking;
    LayerReview reviewState=new LayerReview();
    readonly Action<string,List<RefinementRow>,bool> preview;
    public LayerDraftWindow(Project project,string scope,Action<string,EvidenceSource> open,Action changed,Action<string,List<RefinementRow>,bool> preview){
        this.project=project;this.scope=scope;this.open=open;this.changed=changed;this.preview=preview;
        Text=project.Items[scope].Part.name+" · 一键建立";Size=new Size(1000,730);MinimumSize=new Size(720,540);
        header.Controls.Add(new Label{Text="维度",AutoSize=true,Margin=new Padding(10,9,3,0)});header.Controls.Add(dims);
        WorkbenchTheme.Primary(apply);header.Controls.Add(apply);header.Controls.Add(original);
        header.Controls.Add(previewGraph);
        var tools=new FlowLayoutPanel{Dock=DockStyle.Bottom,AutoSize=true};
        tools.Controls.AddRange(new Control[]{selectAll,conflicts,exclude,showExcluded});
        rows.Columns.Add("候选或待核项",420);rows.Resize+=(s,e)=>rows.Columns[0].Width=Math.Max(80,rows.ClientSize.Width-5);
        split.Panel1.Controls.Add(rows);split.Panel2.Controls.Add(detail);split.Panel2.Controls.Add(citations);
        actions.Controls.AddRange(new Control[]{retry,reread,records});
        activity.Visible=false;Controls.Add(split);Controls.Add(activity);Controls.Add(tools);Controls.Add(actions);Controls.Add(header);Controls.Add(progress);Controls.Add(status);
        split.VisibleChanged+=(s,e)=>tools.Visible=split.Visible;
        clock.Tick+=(s,e)=>UpdateStatus();Disposed+=(s,e)=>clock.Dispose();
        retry.Click+=(s,e)=>Generate(true);
        reread.Click+=(s,e)=>{if(plan==null)return;
            var menu=new WorkbenchTheme.Menu{ShowImageMargin=false};string dim=plan.dimension;
            menu.Items.Add("重读本维度所有资料",null,(a,b)=>Generate(true,dim));
            foreach(var r in plan.readings??new List<LayerReading>()){
                var token=(String.IsNullOrEmpty(r.documentId)?r.file:r.documentId)+"/"+dim;
                menu.Items.Add(r.file.Replace("&","&&"),null,(a,b)=>Generate(true,token));
            }
            menu.Closed+=(a,b)=>PostIfOpen(this,menu.Dispose);menu.Show(reread,new Point(0,reread.Height));
        };
        records.Click+=(s,e)=>Try(()=>{Project.Check(Directory.Exists(runDirectory),"任务目录已移动。");Process.Start(new ProcessStartInfo(runDirectory){UseShellExecute=true});});
        rows.SelectedIndexChanged+=(s,e)=>Describe();dims.SelectedIndexChanged+=(s,e)=>{if(!filling)Try(Choose);};
        rows.ItemCheck+=(s,e)=>Cascade(e);rows.ItemChecked+=(s,e)=>{if(!filling&&IsHandleCreated)PostIfOpen(this,State);};
        selectAll.Click+=(s,e)=>{foreach(var i in items.Values)if(i.Tag is RefinementRow&&!reviewState.excluded.ContainsKey(i.Name))i.Checked=true;};
        conflicts.Click+=(s,e)=>ExcludeConflicts();
        exclude.Click+=(s,e)=>Try(ExcludeSelected);showExcluded.CheckedChanged+=(s,e)=>Try(Choose);
        previewGraph.Click+=(s,e)=>Try(()=>Preview(true));
        FormClosed+=(s,e)=>preview(null,null,false);
        original.Click+=(s,e)=>Try(OpenProof);apply.Click+=(s,e)=>Try(Apply);
        FormClosed+=(s,e)=>{stopping=true;if(owned!=null)owned.Stop();};
        Disposed+=(s,e)=>{stopping=true;if(owned!=null)owned.Stop();};
        State();
    }
    void Try(Action a){try{a();}catch(Exception e){WorkbenchNotice.Show(this,e.Message,"一键建立");}}
    void ShowActivity(bool visible){
        activity.Visible=visible;split.Visible=header.Visible=!visible;
    }
    void UpdateStatus(){
        var t=elapsed.Elapsed;
        status.Text=stage+(total>0?"　已结束 "+done+" / "+total+" 个子任务":"")+"　已用 "+(int)t.TotalMinutes+" 分 "+t.Seconds+" 秒";
    }
    void SetActivity(string text){
        string value=(text??"").Replace("\r\n","\n").Replace("\n",Environment.NewLine);
        if(value!=activity.Text)activity.Text=value;
    }
    public async void Generate(bool update=false,string rereadTarget=null){
        if(busy||checking||stopping||!update&&manifest!=null)return;busy=true;State();retry.Visible=records.Visible=actions.Visible=false;
        stage="正在启动一键建立";runDirectory=null;done=total=0;elapsed.Restart();clock.Start();UpdateStatus();
        SetActivity("当前层："+project.Items[scope].Part.name+Environment.NewLine+"正在准备文献阅读器。关闭此任务窗口会取消本次生成。");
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
                total=p.total;done=p.done;stage=p.text;UpdateStatus();
                progress.Style=p.total<=0?ProgressBarStyle.Marquee:ProgressBarStyle.Continuous;
                progress.Maximum=Math.Max(1,p.total);progress.Value=Math.Max(0,Math.Min(p.done,progress.Maximum));
                if(!String.IsNullOrEmpty(p.activity))SetActivity(p.activity);
                if(p.directory!=null){runDirectory=p.directory;actions.Visible=records.Visible=true;}
                if(p.result!=null)path=p.result;
            }
            await Task.Run(()=>process.WaitForExit());string errors=await stderr;if(stopping)return;
            Project.Check(process.ExitCode==0,"任务进程退出（代码 "+process.ExitCode+"）。"+Environment.NewLine+
                (String.IsNullOrWhiteSpace(errors)?"最后阶段："+stage:errors.Trim()));
            Project.Check(path!=null,"任务进程已结束，但没有返回草稿位置。最后阶段："+stage);
            LoadManifest(path);runDirectory=Path.GetDirectoryName(path);actions.Visible=records.Visible=true;
            bool issues=manifest.errors.Length>0;
            ShowActivity(manifest.failed);retry.Visible=true;
            if(issues){
                status.Text=manifest.failed?"本次未完成，点击「更新资料」可重试":"已打开部分草稿。点击「更新资料」可补充取证";
                if(manifest.failed)SetActivity(String.Join(Environment.NewLine,manifest.errors));
            }else status.Text=manifest.documentCount==0?"当前层没有可整理的文献":stage+"　·　"+project.Items[scope].Part.name;
        }catch(Exception ex){if(!stopping){status.Text="一键建立未完成，可查看原因后重试";ShowActivity(true);SetActivity(ex.GetBaseException().Message);actions.Visible=retry.Visible=true;}}
        finally{if(owned!=null){owned.Dispose();owned=null;}if(process!=null){process.Dispose();process=null;}busy=false;if(!stopping){clock.Stop();elapsed.Stop();progress.Style=ProgressBarStyle.Continuous;State();}}
    }
    internal void LoadManifest(string file){
        if(file==manifestFile)return;
        var next=Project.Decode<LayerManifest>(File.ReadAllText(file));Project.Check(next.scope==scope,"草稿不属于当前层。");
        manifest=next;checks.Clear();plan=null;filling=true;
        try{dims.Items.Clear();foreach(var d in manifest.dimensions)dims.Items.Add(d);
            var sketch=manifest.dimensions.Find(d=>d.id=="示意图");if(dims.Items.Count>0)dims.SelectedIndex=sketch==null?0:dims.Items.IndexOf(sketch);
        }finally{filling=false;}Choose();manifestFile=file;
    }
    void Choose(){
        var d=dims.SelectedItem as LayerDimension;plan=null;var notes=new List<ReviewNote>();
        decisionFile=null;reviewState=new LayerReview();
        if(d!=null&&d.path!=null){
            decisionFile=LayerReview.StatePath(d.path);reviewState=LayerReview.Read(decisionFile);
            plan=RefinementArchive.Read(d.path);Project.Check(plan.scope==scope&&plan.dimension==d.id,"维度草稿与当前层不符。");
            foreach(var entry in plan.deferred??new List<Dictionary<string,object>>())notes.Add(new ReviewNote(entry));
            if(plan.invalidEvidence!=null&&plan.invalidEvidence.Count>0)notes.Add(new ReviewNote(plan.invalidEvidence.Count+" 条引文未通过校验"));
        }
        if(manifest!=null)notes.AddRange(manifest.errors.Concat(manifest.skipped.Select(n=>n+" · 维度定义待补齐")).Select(n=>new ReviewNote(n)));
        var data=plan==null?new List<RefinementRow>():plan.selectionRows;HashSet<string> keep=null;
        if(d!=null){
            if(!checks.TryGetValue(d.id,out keep))checks[d.id]=keep=new HashSet<string>();
            keep.ExceptWith(reviewState.excluded.Keys);
        }
        filling=true;rows.BeginUpdate();
        try{rows.Items.Clear();items.Clear();
            foreach(var r in data){
                string reason;bool omitted=reviewState.excluded.TryGetValue(r.key,out reason);
                if(omitted&&!showExcluded.Checked)continue;
                string label=r.kind=="sketch"?r.left+"  "+r.name+"  "+r.right:r.kind=="binding"?"文献 · "+r.name:r.kind=="object"?"对象 · "+r.name:r.kind=="port"?"端口 · "+r.name:"连线 · "+r.name;
                if(!String.IsNullOrEmpty(r.conflictGroup))label+=" · 竞争主张 "+r.conflictGroup.Substring(0,Math.Min(6,r.conflictGroup.Length))+" · "+r.direction+" "+r.pathKind+" "+r.via;
                if(r.kind=="edge"){var src=data.First(x=>x.key==r.source);var dst=data.First(x=>x.key==r.target);label+="　"+src.name+" — "+dst.name;}
                if(omitted)label="已排除 · "+label;else if(reviewState.accepted.Contains(r.key))label="已采纳 · "+label;
                var item=new ListViewItem(label){Name=r.key,Tag=r};items.Add(r.key,item);rows.Items.Add(item);
            }
            foreach(var note in notes){
                bool omitted=reviewState.excluded.ContainsKey(note.key);
                if(!omitted||showExcluded.Checked)rows.Items.Add(new ListViewItem((omitted?"已排除 · ":note.conflict?"冲突 · ":"待核 · ")+note.caption){Name=note.key,Tag=note,ForeColor=WorkbenchTheme.Muted});
            }
            if(plan!=null&&plan.readings!=null)foreach(var reading in plan.readings){
                string label=reading.file+" · "+reading.finding;
                rows.Items.Add(new ListViewItem(label){Tag=label+Environment.NewLine+reading.note,ForeColor=WorkbenchTheme.Muted});
            }
            if(rows.Items.Count>0)rows.Items[0].Selected=true;
        }finally{rows.EndUpdate();filling=false;}
        filling=true;
        try{if(keep!=null)foreach(var k in keep){ListViewItem i;if(!reviewState.excluded.ContainsKey(k)&&items.TryGetValue(k,out i))i.Checked=true;}}
        finally{filling=false;}Describe();State();Preview(false);
    }
    void Preview(bool activate){
        if(plan!=null)preview(plan.dimension,plan.selectionRows.Where(r=>!reviewState.excluded.ContainsKey(r.key)).ToList(),activate);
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
        if(citations.Items.Count>0)citations.SelectedIndex=0;
        AdoptionResult accepted;if(item!=null&&reviewState.applied.TryGetValue(item.Name,out accepted))detail.AppendText(Environment.NewLine+accepted.status+" · 工程标识 "+accepted.modelId);
        string reason;if(item!=null&&reviewState.excluded.TryGetValue(item.Name,out reason))detail.Text="已排除 · "+reason+Environment.NewLine+detail.Text;
        State();
    }
    void State(){
        bool ready=!busy&&!checking;
        reread.Visible=plan!=null;reread.Enabled=ready&&plan!=null;
        rows.Enabled=dims.Enabled=retry.Enabled=showExcluded.Enabled=ready;previewGraph.Enabled=selectAll.Enabled=ready&&plan!=null&&plan.selectionRows.Count>0;
        apply.Enabled=ready&&CheckedKeys().Any();conflicts.Enabled=ready&&plan!=null;original.Enabled=citations.SelectedIndex>=0;
        var sel=rows.SelectedItems.Cast<ListViewItem>().Where(i=>i.Name!="").ToList();
        exclude.Enabled=ready&&decisionFile!=null&&sel.Count>0;
        exclude.Text=sel.Count>0&&sel.All(i=>reviewState.excluded.ContainsKey(i.Name))?"恢复选中行":"排除选中行";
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
        checking=true;State();status.Text="正在本地校验勾选项…";
        Task.Run(()=>project.CheckSelection(current,keys)).ContinueWith(task=>{
            PostIfOpen(this,()=>FinishConflictCheck(task));
        },TaskScheduler.Default);
    }
    void FinishConflictCheck(Task<Dictionary<string,string>> task){
        if(stopping)return;
        try{
            var problems=task.GetAwaiter().GetResult();
            foreach(var note in rows.Items.Cast<ListViewItem>().Select(i=>i.Tag).OfType<ReviewNote>().Where(n=>n.conflict&&!reviewState.excluded.ContainsKey(n.key)))problems[note.key]=note.detail;
            foreach(var group in problems.GroupBy(p=>p.Value))LayerReview.Decide(decisionFile,group.Select(p=>p.Key),"排除",group.Key);
            Choose();status.Text=problems.Count==0?"勾选项通过本地校验":"已排除 "+problems.Count+" 个冲突或依赖项，可采纳其余勾选项。「显示已排除」可查看原因或恢复。";
        }catch(Exception ex){if(!stopping)status.Text=ex.GetBaseException().Message;}
        finally{checking=false;State();}
    }
    void OpenProof(){var tag=rows.SelectedItems[0].Tag;var r=tag as RefinementRow;
        var c=(r!=null?r.evidence:((ReviewNote)tag).proofs)[citations.SelectedIndex].Citation();
        string file=LayerLiterature.Resolve(new Project(project.Root),c);Project.Check(file!=null,"工程中找不到引用原件。");open(file,c);}
    void Apply(){
        var keys=CheckedKeys().ToArray();
        List<AdoptionResult> results;
        try{LayerReview.VerifySelection(decisionFile,keys);if(!SemanticReview.Confirm(this,project,plan,keys,decisionFile,open))return;results=LayerReview.Adopt(decisionFile,project,plan,keys);}
        catch(Project.RowConflict ex){
            foreach(ListViewItem i in rows.SelectedItems.Cast<ListViewItem>().ToList())i.Selected=false;
            var item=items[ex.Key];item.Selected=true;item.EnsureVisible();detail.Text=ex.Message+Environment.NewLine+detail.Text;
            status.Text="已定位冲突，可排除选中行或检查全部勾选项。";return;
        }
        if(changed!=null)changed();
        checks[plan.dimension].Clear();filling=true;
        try{foreach(var item in items.Values)item.Checked=false;}finally{filling=false;}
        Choose();status.Text="复核完成 · "+String.Join("，",results.GroupBy(x=>x.status).Select(g=>g.Key+" "+g.Count()+" 项"));State();
    }
}
public partial class MainForm {
    void OpenLayerBuild(){
        var origin=model;var scope=canvas.Scope;
        var window=(LayerDraftWindow)ShowPage(PageKey("本层初建",origin.Root,scope),
            ()=>new LayerDraftWindow(origin,scope,ShowOriginal,()=>{if(IsCurrent(origin)&&draftScope==scope)draftRows=null;RefreshAfter(origin,"已采纳本层候选");},
                (dim,rows,activate)=>PreviewLayer(origin,scope,dim,rows,activate)));
        window.Generate();
    }
}
}
