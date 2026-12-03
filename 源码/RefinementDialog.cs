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
internal sealed class RefinementDialog:WorkbenchForm {
    internal const string ActionTitle="AGENT拓扑生成";
    Project project;
    string scope,dimension;
    internal Project TargetProject{get{return project;}}
    internal string TargetScope{get{return scope;}}
    internal string TargetDimension{get{return dimension;}}
    internal string LastApplication {get;private set;}
    internal Action<string> OpenOtherArchive;
    internal Action BoardOnly;
    readonly Action<string,EvidenceSource> openSource;
    readonly TextBox question=new TextBox{Dock=DockStyle.Fill,AccessibleName="生成要求"};
    readonly TreeView tree=new TreeView{Dock=DockStyle.Fill,CheckBoxes=true,HideSelection=false,AccessibleName="建议对象与连线"};
    readonly TextBox detail=new TextBox{Dock=DockStyle.Fill,ReadOnly=true,Multiline=true,ScrollBars=ScrollBars.Vertical};
    readonly ListBox proofs=new WorkbenchTheme.Rows{Dock=DockStyle.Fill,HorizontalScrollbar=true,IntegralHeight=false,AccessibleName="建议的原文与出处"};
    readonly Label status=new Label{Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleLeft,AutoEllipsis=true};
    readonly Button generate=Button("生成建议"),load=Button("打开已有建议…"),apply=Button("应用勾选项"),all=Button("全选"),none=Button("清空"),open=Button("打开原文"),records=Button("打开生成记录");
    readonly Dictionary<string,TreeNode> nodes=new Dictionary<string,TreeNode>();
    readonly CheckBox showExcluded=new CheckBox{Text="显示暂不采用项",AutoSize=true};
    LayerReview review=new LayerReview(); string decisionPath,archivePath;
    RefinementPlan plan; bool checking,running,closing;
    string directory; Process process; OwnedProcess owned;
    bool boardLevel;
    readonly BoardProgress progress=new BoardProgress();
    readonly RowStyle progressRow=new RowStyle(SizeType.Absolute,0);
    readonly Timer progressTimer=new Timer{Interval=350};
    internal void StartBoardOverview(){
        boardLevel=true;Text=project.Items[scope].Part.name+" · 板间连接建议";
        question.Text="根据资料列出整机中的电路板、对外连接器，以及有明确资料依据的板间配接建议。";question.ReadOnly=true;load.Visible=false;
        progressRow.Height=42;progress.Visible=true;
        Shown+=async(s,e)=>await Run();
    }
    static Button Button(string text){return new Button{Text=text,AutoSize=true};}
    public RefinementDialog(Project project,string scope,string dimension,Action<string,EvidenceSource> openSource){
        this.project=project;this.scope=scope;this.dimension=dimension;this.openSource=openSource;
        WorkbenchTheme.Primary(apply);
        UpdateContext();
        StartPosition=FormStartPosition.CenterParent;Font=new Font("Microsoft YaHei UI",9);Size=new Size(940,660);MinimumSize=new Size(680,460);
        var layout=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=6,Padding=new Padding(10)};
        foreach(int height in new[]{25,34})layout.RowStyles.Add(new RowStyle(SizeType.Absolute,height));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(progressRow);layout.RowStyles.Add(new RowStyle(SizeType.Percent,100));layout.RowStyles.Add(new RowStyle(SizeType.Absolute,39));
        layout.Controls.Add(new Label{Text="生成要求",AutoSize=true},0,0);layout.Controls.Add(question,0,1);
        var toolbar=new FlowLayoutPanel{Dock=DockStyle.Fill,AutoSize=true,AutoSizeMode=AutoSizeMode.GrowAndShrink,WrapContents=true};
        toolbar.Controls.AddRange(new Control[]{generate,load,records});layout.Controls.Add(toolbar,0,2);
        var boards=Button("仅生成板间连接建议");toolbar.Controls.Add(boards);
        var decision=Button("暂不采用 / 恢复选中项");toolbar.Controls.Add(decision);toolbar.Controls.Add(showExcluded);
        showExcluded.CheckedChanged+=(s,e)=>{if(archivePath!=null)Guard(()=>Preview(archivePath));};
        decision.Click+=(s,e)=>Guard(()=>{var row=tree.SelectedNode==null?null:tree.SelectedNode.Tag as RefinementRow;
            Project.Check(row!=null,"请先选择一项建议。");bool restore=!review.Eligible(row.key);
            var keys=restore?new HashSet<string>{row.key}:Project.Dependents(plan,new HashSet<string>{row.key});
            if(restore)foreach(var r in plan.selectionRows.AsEnumerable().Reverse())if(keys.Contains(r.key))keys.UnionWith(r.Dependencies().Where(nodes.ContainsKey).Where(k=>nodes[k].Tag is RefinementRow));
            LayerReview.Decide(decisionPath,keys,restore?"恢复":"排除","人工决定");Preview(archivePath);});
        Shown+=(s,e)=>boards.Visible=BoardOnly!=null&&!boardLevel;
        boards.Click+=(s,e)=>Guard(()=>BoardOnly());
        progress.Visible=false;layout.Controls.Add(progress,0,3);
        progressTimer.Tick+=(s,e)=>progress.RefreshFrom(directory);Disposed+=(s,e)=>progressTimer.Dispose();
        var panels=new SplitContainer{Dock=DockStyle.Fill,Size=new Size(850,450),SplitterDistance=420};panels.Panel1.Controls.Add(WorkbenchTheme.Section("建议对象与连线",tree));
        var right=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=3};
        right.RowStyles.Add(new RowStyle(SizeType.Percent,67));right.RowStyles.Add(new RowStyle(SizeType.Percent,33));right.RowStyles.Add(new RowStyle(SizeType.Absolute,38));
        right.Controls.Add(WorkbenchTheme.Section("选中项详情",detail),0,0);right.Controls.Add(WorkbenchTheme.Section("原文与出处",proofs),0,1);right.Controls.Add(open,0,2);panels.Panel2.Controls.Add(right);layout.Controls.Add(panels,0,4);
        var foot=new Panel{Dock=DockStyle.Fill};var buttons=new FlowLayoutPanel{Dock=DockStyle.Right,AutoSize=true,WrapContents=false};
        buttons.Controls.AddRange(new Control[]{all,none,apply});foot.Controls.Add(status);foot.Controls.Add(buttons);layout.Controls.Add(foot,0,5);Controls.Add(layout);
        generate.Click+=async(s,e)=>await Run();load.Click+=(s,e)=>Guard(ChooseArchive);
        records.Click+=(s,e)=>Guard(()=>Process.Start(new ProcessStartInfo(directory){UseShellExecute=true}));
        apply.Click+=(s,e)=>Guard(()=>{var keys=nodes.Values.Where(n=>n.Checked&&n.Tag is RefinementRow).Select(n=>((RefinementRow)n.Tag).key).ToArray();LayerReview.VerifySelection(decisionPath,keys);if(!SemanticReview.Confirm(this,this.project,plan,keys,decisionPath,openSource))return;
            var results=LayerReview.Adopt(decisionPath,this.project,plan,keys);
            LastApplication=LayerDraftWindow.ApplicationSummary(results,this.project.Items[scope].Part.name);Complete(DialogResult.OK);});
        all.Click+=(s,e)=>MarkAll(true);none.Click+=(s,e)=>MarkAll(false);
        tree.AfterCheck+=(s,e)=>Change(e.Node);tree.AfterSelect+=(s,e)=>Describe(e.Node);
        proofs.SelectedIndexChanged+=(s,e)=>open.Enabled=proofs.SelectedIndex>=0;
        open.Click+=(s,e)=>Guard(OpenProof);proofs.DoubleClick+=(s,e)=>Guard(OpenProof);
        FormClosed+=(s,e)=>{closing=true;if(owned!=null)owned.Stop();};
        Disposed+=(s,e)=>{closing=true;if(owned!=null)owned.Stop();};
        detail.Text="生成后，请在左侧查看建议对象、端口和连线。勾选一条连线时，系统会同时勾选它需要的对象和端口。";
        status.Text="生成范围：当前对象及其全部下级对象。";State();
    }
    void Guard(Action action){try{action();}catch(Exception ex){status.Text=ex.Message;WorkbenchNotice.Show(this,ex.Message,ActionTitle);}}
    void State(){
        generate.Enabled=load.Enabled=question.Enabled=!running;tree.Enabled=!running;
        all.Enabled=none.Enabled=plan!=null&&plan.selectionRows.Count>0&&!running;
        apply.Enabled=!running&&nodes.Values.Any(n=>n.Tag is RefinementRow&&n.Checked);
        records.Enabled=directory!=null&&Directory.Exists(directory);open.Enabled=proofs.SelectedIndex>=0;
    }
    void UpdateContext(){
        Text=project.Items[project.RootId].Part.name+" › "+project.Items[scope].Part.name+" · "+project.DimensionName(dimension)+" · "+ActionTitle;
        question.Text=project.Registry.dimensions[dimension].question;
    }
    void ChooseArchive(){
        RefinementArchive.Pick(this,project,scope,dimension,file=>{if(OpenOtherArchive!=null)OpenOtherArchive(file);else OpenArchive(file);});
    }
    internal void OpenArchive(string file){Preview(file);}
    void Preview(string file){
        file=RefinementArchive.ResultPath(file);
        var candidate=RefinementArchive.Read(file);
        var owner=RefinementArchive.Resolve(project,candidate,file);
        foreach(var row in candidate.selectionRows)foreach(var key in row.Dependencies().Where(k=>k.StartsWith("@id:",StringComparison.Ordinal))){
            string id=key.Substring(4);Project.Check(owner.Items.ContainsKey(id)&&owner.Below(id,candidate.scope),"记录引用的子对象已移出范围或已删除："+id);
        }
        if(owner!=project||scope!=candidate.scope||dimension!=candidate.dimension){
            project=owner;scope=candidate.scope;dimension=candidate.dimension;UpdateContext();
        }
        archivePath=file;decisionPath=LayerReview.StatePath(file);review=LayerReview.Read(decisionPath);plan=candidate;directory=Path.GetDirectoryName(file);checking=true;tree.BeginUpdate();
        try{
            tree.Nodes.Clear();nodes.Clear();proofs.Items.Clear();detail.Clear();
            var root=tree.Nodes.Add(project.Items[scope].Part.name);nodes["@module"]=root;nodes["@id:"+scope]=root;
            var wires=tree.Nodes.Add("建议连线");
            foreach(var r in plan.selectionRows){
                if(!showExcluded.Checked&&!review.Eligible(r.key))continue;
                TreeNode parent=r.kind=="edge"||r.kind=="sketch"?wires:OwnerNode(r.kind=="port"||r.kind=="binding"?r.owner:r.parent);
                string name=r.name;
                if(r.kind=="port")name="端口 · "+name;
                if(r.kind=="binding")name="资料 · "+name;
                if(r.kind=="sketch")name=r.left+"  "+r.name+"  "+r.right;
                if(!String.IsNullOrEmpty(r.conflictGroup))name+=" · 竞争主张 "+r.conflictGroup.Substring(0,Math.Min(6,r.conflictGroup.Length))+" · "+r.direction+" "+r.pathKind+" "+r.via;
                if(r.kind=="edge")name+="　"+Endpoint(r.source)+(r.direction=="单向"?" → ":r.direction=="双向"?" ↔ ":" — ")+Endpoint(r.target);
                var n=parent.Nodes.Add(review.Caption(r.key)+name);if(!review.Eligible(r.key))n.ForeColor=WorkbenchTheme.Muted;n.Tag=r;nodes.Add(r.key,n);
            }
            tree.ExpandAll();tree.SelectedNode=tree.Nodes.Cast<TreeNode>().SelectMany(Descendants).FirstOrDefault(n=>n.Tag!=null)??root;
        }finally{tree.EndUpdate();checking=false;}
        var messages=(plan.deferred??new List<Dictionary<string,object>>()).Select(d=>d.ContainsKey("reason")?Convert.ToString(d["reason"]):d.ContainsKey("issues")?String.Join("；",((System.Collections.IEnumerable)d["issues"]).Cast<object>()):"还缺少原文支持").ToList();
        int invalid=plan.invalidEvidence==null?0:plan.invalidEvidence.Count;
        if(messages.Count+invalid>0){var n=tree.Nodes.Add("待确认内容（"+(messages.Count+invalid)+"）");foreach(string m in messages)n.Nodes.Add(m);if(invalid>0)n.Nodes.Add("有 "+invalid+" 条引用未通过检查，详情请查看生成记录。");}
        if(plan.selectionRows.Count==0)detail.Text="本次没有可应用的建议。请查看待确认内容，或调整生成要求后重试。";
        SelectionStatus();
    }
    static IEnumerable<TreeNode> Descendants(TreeNode root){foreach(TreeNode n in root.Nodes){yield return n;foreach(var child in Descendants(n))yield return child;}}
    TreeNode OwnerNode(string key){
        TreeNode n;if(nodes.TryGetValue(key,out n))return n;
        Project.Check(key.StartsWith("@id:",StringComparison.Ordinal),"这项建议缺少上级对象。");
        string id=key.Substring(4);Project.Check(project.Items.ContainsKey(id)&&project.Below(id,scope),"原有对象已移动或不存在："+id);
        var item=project.Items[id];var parent=OwnerNode("@id:"+item.Parent);
        n=parent.Nodes.Add(item.Part.name+"（已有）");nodes[key]=n;return n;
    }
    string Endpoint(string key){var n=nodes[key];return n.Parent.Text+" / "+((RefinementRow)n.Tag).name;}
    void Describe(TreeNode n){
        proofs.Items.Clear();var row=n.Tag as RefinementRow;
        if(row==null){detail.Text=n.Text;return;}
        var lines=new List<string>{n.FullPath,SemanticReview.Prompt(row),plan.PreviousDecision(row.key)};string reason;AdoptionResult applied;if(review.applied.TryGetValue(row.key,out applied))lines.Add(applied.status+" · 工程标识 "+applied.modelId);if(review.excluded.TryGetValue(row.key,out reason))lines.Add("暂不采用的原因 · "+reason);
        if(row.kind=="sketch")lines.Add(String.Join(" · ",new[]{row.direction,row.condition}.Where(x=>!String.IsNullOrWhiteSpace(x))));
        if(row.kind=="port"&&row.members!=null){lines.Add(row.terminalKind);lines.AddRange(row.members.Select(m=>m.ToString()));}
        if(row.kind=="object"){lines.Add(row.note);lines.Add("应用后按对象标识定位。同名对象的标识不同时，请核对它们是否为同一对象。");}
        if(row.kind=="edge")lines.Add(String.Join(" · ",new[]{row.relationType,row.carrier,row.direction,row.claimLevel,row.basis,row.pathKind,row.via,row.variant,row.condition}.Where(x=>!String.IsNullOrWhiteSpace(x))));
        foreach(var p in row.evidence){
            string at=p.doc+" · "+p.location+(p.needsVisualReview?" · 需要对照原图确认":"");
            if(p.roles!=null&&p.roles.Length>0)at+=" · "+String.Join("、",p.roles);
            if(p.versionScope!=null)at+=" · "+p.versionScope.component+" "+p.versionScope.revision+"（"+p.versionScope.file+" "+p.versionScope.location+"）";
            proofs.Items.Add(at);lines.Add("");lines.Add(at);lines.Add(p.text);lines.Add(p.observation);
        }
        detail.Text=String.Join(Environment.NewLine,lines);if(proofs.Items.Count>0)proofs.SelectedIndex=0;
    }
    void OpenProof(){
        if(tree.SelectedNode==null||proofs.SelectedIndex<0)return;
        var row=(RefinementRow)tree.SelectedNode.Tag;var citation=row.evidence[proofs.SelectedIndex].Citation();
        string path=LayerLiterature.Resolve(project,citation);Project.Check(path!=null,"工程中找不到这条引用对应的资料文件。");openSource(path,citation);
    }
    void MarkAll(bool value){checking=true;try{foreach(var n in nodes.Values.Where(n=>n.Tag is RefinementRow))n.Checked=value&&review.Eligible(((RefinementRow)n.Tag).key);}finally{checking=false;}SelectionStatus();}
    void Change(TreeNode node){
        if(checking)return;checking=true;
        try{
            var r=node.Tag as RefinementRow;
            if(r==null){node.Checked=false;return;}
            if(node.Checked&&(!review.Eligible(r.key)||r.Dependencies().Any(k=>!review.Eligible(k))))node.Checked=false;
            if(node.Checked)Require(r);
            else foreach(var candidate in plan.selectionRows.Where(c=>nodes.ContainsKey(c.key))){
                if(candidate.Dependencies().Any(key=>!nodes.ContainsKey(key)||nodes[key].Tag is RefinementRow&&!nodes[key].Checked))nodes[candidate.key].Checked=false;
            }
        }finally{checking=false;SelectionStatus();}
    }
    void Require(RefinementRow row){foreach(string key in row.Dependencies()){var n=nodes[key];if(n.Tag is RefinementRow&&!n.Checked){n.Checked=true;Require((RefinementRow)n.Tag);}}}
    void SelectionStatus(){status.Text="已选 "+nodes.Values.Count(n=>n.Tag is RefinementRow&&n.Checked)+" / "+(plan==null?0:plan.selectionRows.Count)+" 项"+(decisionPath!=null&&!File.Exists(decisionPath)?" · 尚无保存的复核记录":"");State();}
    async Task Run(){
        if(running)return;
        directory=null;progressRow.Height=42;progress.Visible=true;progress.ResetRun();progressTimer.Start();
        try{
            Project.Check(project.Registry.dimensions[dimension].Ready(),"请先补全当前图类型的设置，再生成建议。");
            var runtime=SourceDocument.PythonRuntime();
            var script=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"智能体","generate.py");
            var args=new[]{script,"--project",project.Root,"--scope",scope,"--dimension",dimension,"--refine","--question",question.Text};
            if(boardLevel)args=args.Concat(new[]{"--board-level"}).ToArray();
            var start=new ProcessStartInfo(runtime,String.Join(" ",args.Select(TopologyTask.Quote))){UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
            start.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
            start.EnvironmentVariables["TOPOLOGY_CODEX"]=ParameterAgent.FindCli(start.EnvironmentVariables["TOPOLOGY_CODEX"]);
            process=Process.Start(start);owned=new OwnedProcess(process);running=true;plan=null;tree.Nodes.Clear();nodes.Clear();proofs.Items.Clear();detail.Clear();directory=null;
            status.Text="正在读取资料并生成对象与连线建议…";State();
            var err=process.StandardError.ReadToEndAsync();string dir=await process.StandardOutput.ReadLineAsync();
            var output=process.StandardOutput.ReadToEndAsync();if(!closing){directory=dir;State();}
            await Task.Run(()=>process.WaitForExit());var errors=await err;await output;
            if(closing)return;
            if(process.ExitCode!=0)throw new InvalidDataException("生成未完成。"+errors.Trim());
            Preview(Path.Combine(directory,"待语义复核.json"));
            progress.RefreshFrom(directory);progress.Finish(true);
        }catch(Exception ex){if(!closing){progress.RefreshFrom(directory);progress.Finish(false);status.Text="生成未完成";detail.Text=ex.Message;}}
        finally{if(!IsDisposed)progressTimer.Stop();running=false;if(owned!=null){owned.Dispose();owned=null;}if(process!=null){process.Dispose();process=null;}if(!closing)State();}
    }
}
}
