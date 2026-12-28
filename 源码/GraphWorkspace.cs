using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace LayerDesk {
internal sealed class GraphWorkspace:IDisposable {
    internal readonly string Root,Scope;
    internal readonly LayerBuildTask Task;
    internal readonly Dictionary<string,GraphDraft> Drafts=new Dictionary<string,GraphDraft>();
    internal readonly Dictionary<string,List<ReviewNote>> Notes=new Dictionary<string,List<ReviewNote>>();
    internal readonly Dictionary<string,string> NoteFiles=new Dictionary<string,string>();
    internal bool ShowSuggestions=true;
    internal string ManifestPath;
    internal GraphWorkspace(string root,string scope){Root=root;Scope=scope;Task=new LayerBuildTask(root,scope);}
    internal void Load(string path,Project project){
        var manifest=Project.Decode<LayerManifest>(File.ReadAllText(path));
        Project.Check(manifest!=null&&manifest.scope==Scope&&manifest.dimensions!=null,"生成结果不属于当前对象。");
        var next=new Dictionary<string,GraphDraft>();var notes=new Dictionary<string,List<ReviewNote>>();
        foreach(var dimension in manifest.dimensions){
            if(dimension==null||String.IsNullOrEmpty(dimension.id)||String.IsNullOrEmpty(dimension.path))continue;
            var plan=RefinementArchive.Read(dimension.path);
            Project.Check(plan.scope==Scope&&plan.dimension==dimension.id,"生成结果的对象或图类型不一致。");
            var file=LayerReview.StatePath(dimension.path);
            next.Add(dimension.id,new GraphDraft(project,plan,file));
            var unresolved=plan.DeferredNotes().ToList();
            if(plan.invalidEvidence!=null&&plan.invalidEvidence.Count>0)
                unresolved.Add(new ReviewNote(plan.invalidEvidence.Count+" 条引用需要重新核对。"));
            if(manifest.errorNotes!=null)foreach(var note in manifest.errorNotes.Where(n=>n!=null))unresolved.Add(new ReviewNote(note,Scope,dimension.id));
            else foreach(var note in manifest.errors??new string[0])unresolved.Add(new ReviewNote(note));
            ReviewNote.Disambiguate(unresolved);notes.Add(dimension.id,unresolved);
        }
        // Load a complete set before replacing the visible session, so a bad result cannot erase work.
        foreach(var old in Drafts.Values)old.Persist();
        if(next.Count==0&&Drafts.Count>0)return;
        Drafts.Clear();Notes.Clear();NoteFiles.Clear();foreach(var pair in next)Drafts.Add(pair.Key,pair.Value);
        foreach(var pair in notes)Notes.Add(pair.Key,pair.Value);
        foreach(var dimension in manifest.dimensions.Where(d=>d!=null&&!String.IsNullOrEmpty(d.id)&&next.ContainsKey(d.id)))NoteFiles[dimension.id]=LayerReview.StatePath(dimension.path);
        ManifestPath=Path.GetFullPath(path);ShowSuggestions=true;
    }
    internal void Open(Project project,RefinementPlan plan,string file){
        Project.Check(plan.scope==Scope,"建议不属于当前对象。");
        GraphDraft old;if(Drafts.TryGetValue(plan.dimension,out old))old.Persist();
        Drafts[plan.dimension]=new GraphDraft(project,plan,LayerReview.StatePath(file));
        Notes[plan.dimension]=plan.DeferredNotes().ToList();NoteFiles[plan.dimension]=LayerReview.StatePath(file);ShowSuggestions=true;
    }
    public void Dispose(){Task.Dispose();}
}

public partial class MainForm {
    readonly Dictionary<string,GraphWorkspace> graphWorkspaces=new Dictionary<string,GraphWorkspace>(StringComparer.OrdinalIgnoreCase);
    FlowLayoutPanel graphBar;
    Label graphStatus;
    Button graphApply,graphUndo,graphStop,graphUpdate,graphMore;
    GraphDraft displayedDraft;
    string graphSelectedKey,graphPickKind,graphPickKey,graphRewireKey,graphError;
    GraphDraft graphPickingDraft;
    bool graphManaged,graphRefreshing,graphPickingLeft;
    static string GraphKey(string root,string scope){return root+"\0"+scope;}
    GraphWorkspace CurrentWorkspace(){
        GraphWorkspace value;
        return model!=null&&canvas.Scope!=null&&graphWorkspaces.TryGetValue(GraphKey(model.Root,canvas.Scope),out value)?value:null;
    }
    GraphDraft CurrentDraft(bool visible=true){
        var work=CurrentWorkspace();GraphDraft draft;
        return work!=null&&(!visible||work.ShowSuggestions)&&work.Drafts.TryGetValue(canvas.Mode,out draft)?draft:null;
    }
    Control BuildGraphBar(){
        graphBar=new FlowLayoutPanel{Dock=DockStyle.Top,AutoSize=true,WrapContents=true,Padding=new Padding(8,3,6,3),BackColor=Color.White,Visible=false};
        graphStatus=LabelOf("",Sub,9);graphStatus.Size=new Size(225,32);graphStatus.Margin=new Padding(3,0,7,0);
        graphApply=Btn("应用已确认项",()=>GraphAction(ApplyGraphDraft));WorkbenchTheme.Primary(graphApply);
        graphUndo=Btn("撤销",()=>GraphAction(()=>{var draft=CurrentDraft();if(draft!=null)draft.Undo();}));
        graphStop=Btn("停止",()=>{var work=CurrentWorkspace();if(work!=null)work.Task.Stop();});
        graphUpdate=Btn("更新建议",()=>Guard(()=>StartGraphBuild(true)));
        graphMore=Btn("更多 ▾",()=>Guard(ShowGraphMenu));
        graphBar.Controls.AddRange(new Control[]{graphStatus,graphApply,graphUndo,graphStop,graphUpdate,graphMore});
        Disposed+=(s,e)=>{foreach(var work in graphWorkspaces.Values)work.Dispose();};
        return graphBar;
    }
    GraphWorkspace GetWorkspace(Project origin,string scope){
        string key=GraphKey(origin.Root,scope);GraphWorkspace work;
        if(graphWorkspaces.TryGetValue(key,out work))return work;
        work=new GraphWorkspace(origin.Root,scope);graphWorkspaces.Add(key,work);
        work.Task.Changed+=()=>{if(!IsDisposed&&!Disposing&&CurrentWorkspace()==work)UpdateGraphBar();};
        return work;
    }
    async void StartGraphBuild(bool update=false){
        var origin=model;string scope=canvas.Scope,dimension=canvas.Mode;
        var work=GetWorkspace(origin,scope);work.ShowSuggestions=true;
        if(work.Task.Busy){UpdateGraphBar();return;}
        if(!update&&work.Drafts.Count>0){RefreshGraphCanvas();return;}
        UpdateGraphBar();
        try{
            await work.Task.Run(update);
            if(IsDisposed||Disposing)return;
            if(work.Task.ManifestPath!=null){
                var fresh=new Project(origin.Root);work.Load(work.Task.ManifestPath,fresh);
                if(CurrentWorkspace()==work){
                    if(canvas.Mode==dimension&&!work.Drafts.ContainsKey(canvas.Mode)&&work.Drafts.Count>0)
                        Mode(work.Drafts.ContainsKey("示意图")?"示意图":work.Drafts.Keys.First());
                    RefreshGraphCanvas();
                    SetStatus(work.Task.Error==null?"建议已显示在图上。选择对象或连线即可确认或修正。":work.Task.Status,work.Task.Error!=null);
                }else SetStatus("“"+origin.Items[scope].Part.name+"”的建议已就绪。返回该对象后可继续处理。");
            }else if(CurrentWorkspace()==work){UpdateGraphBar();SetStatus(work.Task.Status,work.Task.Error!=null);}
        }catch(Exception ex){graphError=ex.GetBaseException().Message;UpdateGraphBar();SetStatus(graphError,true);}
    }
    internal void OpenGraphArchive(string file){
        file=RefinementArchive.ResultPath(file);var plan=RefinementArchive.Read(file);
        var owner=RefinementArchive.Resolve(model,plan,file);
        if(!IsCurrent(owner)){Bind(owner,true);StartWatch();}
        var work=GetWorkspace(owner,plan.scope);work.Open(owner,plan,file);
        if(canvas.Scope!=plan.scope)Navigate(plan.scope,null,true);
        if(canvas.Mode!=plan.dimension)Mode(plan.dimension);
        RefreshGraphCanvas();SetStatus("已在拓扑中打开已有建议。");
    }
    void SyncGraphContext(){
        var draft=CurrentDraft();
        if(graphRewireKey!=null&&!canvas.IsWiring)CancelGraphPick();
        if(draft!=displayedDraft){
            CancelGraphPick();graphSelectedKey=null;graphError=null;
            if(draft!=null){draftRows=draft.ProjectionRows.ToList();draftRoot=model.Root;draftScope=canvas.Scope;draftDimension=canvas.Mode;graphManaged=true;}
            else if(graphManaged){draftRows=null;graphManaged=false;}
            displayedDraft=draft;
        }
        canvas.PortSelectionOnly=draft!=null;
        if(draft==null)canvas.HighlightedSuggestionKeys.Clear();
        canvas.SuggestionState=draft==null?(Func<string,string>)null:key=>draft.Rows.Any(r=>r.key==key&&!draft.IsApplied(key))?draft.State(key):GraphNoteState(key);
    }
    void RefreshGraphCanvas(){
        if(graphRefreshing||IsDisposed)return;
        graphRefreshing=true;
        try{
            var draft=CurrentDraft();displayedDraft=draft;
            if(draft!=null){draftRows=draft.ProjectionRows.ToList();draftRoot=model.Root;draftScope=canvas.Scope;draftDimension=canvas.Mode;graphManaged=true;}
            else if(graphManaged){draftRows=null;graphManaged=false;}
            shownRows=null;shownProject=null;UpdateModulePane();canvas.RefreshSuggestionStates();UpdateGraphBar();
            if(!ShowGraphSelection())Details();
        }finally{graphRefreshing=false;}
    }
    void ToggleGraphSuggestions(){
        var work=CurrentWorkspace();
        if(work==null){draftRows=null;SetSelection(canvas.Scope,null,true,null);UpdateModulePane();return;}
        work.ShowSuggestions=!work.ShowSuggestions;CancelGraphPick();graphSelectedKey=null;RefreshGraphCanvas();
    }
    void UpdateGraphBar(){
        if(graphBar==null||model==null)return;
        var work=CurrentWorkspace();var draft=CurrentDraft(false);graphBar.Visible=work!=null;
        if(graphBuildButton!=null)graphBuildButton.Enabled=work==null||!work.Task.Busy;
        if(work==null)return;
        bool busy=work.Task.Busy;int confirmed=draft==null?0:draft.ConfirmedKeys.Count();
        graphStatus.Text=busy?work.Task.Status:draft==null?(work.Drafts.Count>0?"此图类型没有建议，可切换图类型查看":work.Task.Status):
            "待确认 "+draft.Rows.Count(r=>!draft.IsApplied(r.key)&&draft.State(r.key)==GraphDraft.Pending)+" · 已确认 "+confirmed+" · 需检查 "+draft.Rows.Count(r=>!draft.IsApplied(r.key)&&draft.State(r.key)==GraphDraft.Recheck);
        if(!busy&&draft!=null&&draft.Rows.Count>0&&draft.Rows.All(r=>draft.IsApplied(r.key)||draft.State(r.key)==GraphDraft.Excluded))
            graphStatus.Text="已应用 "+draft.Rows.Count(r=>draft.IsApplied(r.key))+" 项 · 待处理 0 项";
        if(!busy&&!String.IsNullOrEmpty(work.Task.Error))graphStatus.Text=work.Drafts.Count>0?"上次更新未完成 · 已保留建议":"生成未完成 · 请查看运行详情";
        tips.SetToolTip(graphStatus,graphError??graphStatus.Text);
        graphApply.Enabled=!busy&&draft!=null&&confirmed>0&&work.ShowSuggestions;graphApply.Text="应用已确认项"+(confirmed>0?" ("+confirmed+")":"");
        graphUndo.Enabled=!busy&&draft!=null&&draft.CanUndo&&work.ShowSuggestions;
        graphStop.Visible=busy;graphStop.Enabled=!work.Task.Stopping;
        graphUpdate.Visible=!busy;graphUpdate.Enabled=!busy;
        int unresolved=UnlocatedGraphItems().Count;graphMore.Text=unresolved>0?"待定位 "+unresolved+" ▾":"更多 ▾";
        exitPreview.Visible=draft!=null;exitPreview.Text=work.ShowSuggestions?"仅看当前版本":"显示本次建议";
    }
    void ShowGraphMenu(){
        var work=CurrentWorkspace();if(work==null)return;var draft=CurrentDraft(false);
        var menu=new WorkbenchTheme.Menu{ShowImageMargin=false};
        int unlocated=UnlocatedGraphItems().Count;
        var pending=menu.Items.Add("未定位内容 ("+unlocated+")",null,(s,e)=>Guard(ShowUnlocatedGraphItems));pending.Enabled=unlocated>0;
        int excluded=(draft==null?0:draft.Rows.Count(r=>draft.State(r.key)==GraphDraft.Excluded))+GraphNotes().Count(n=>GraphNoteState(n.key)==GraphDraft.Excluded);
        var omitted=menu.Items.Add("暂不采用的内容 ("+excluded+")",null,(s,e)=>Guard(ShowExcludedGraphItems));omitted.Enabled=excluded>0;
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("运行详情",null,(s,e)=>TextDialog("一键建立 · 运行详情",work.Task.Status+Environment.NewLine+(work.Task.Error??"")+Environment.NewLine+(work.Task.NotificationError??"")+Environment.NewLine+(work.Task.Activity??""),false,null));
        menu.Closed+=(s,e)=>menu.Dispose();menu.Show(graphMore,0,graphMore.Height);
    }
    void GraphAction(Action action){
        graphError=null;
        try{Project.Check(CurrentWorkspace()==null||!CurrentWorkspace().Task.Busy,"正在更新建议，请等待完成或先停止更新。");action();}
        catch(Project.RowConflict ex){graphSelectedKey=ex.Key;graphError=ex.Message;}
        catch(Exception ex){graphError=ex.GetBaseException().Message;}
        RefreshGraphCanvas();
        if(graphError!=null){FocusGraphSuggestion(graphSelectedKey);SetStatus(graphError,true);}
    }
    void ApplyGraphDraft(){
        var draft=CurrentDraft(false);Project.Check(draft!=null,"当前图类型没有可应用的建议。");
        var results=draft.Apply();
        var message=LayerDraftWindow.ApplicationSummary(results,model.Items[canvas.Scope].Part.name);
        graphSelectedKey=null;CancelGraphPick();
        try{Reload(false);}catch(Exception ex){graphError=message+"。工程刷新失败："+ex.GetBaseException().Message;return;}
        SetStatus(message,results.Any(r=>!String.IsNullOrWhiteSpace(r.warning)));
    }
    bool TrySelectGraphElement(string id,string edge){
        var draft=CurrentDraft();if(draft==null)return false;
        if(graphPickingDraft==draft&&graphPickKind!=null){
            if(graphPickKind=="replacement"){
                string existing=edge;var row=draft.Rows.First(r=>r.key==graphPickKey);
                if(row.kind=="sketch"){
                    RefinementRow old;existing=edge!=null&&canvas.Model.displayRows.TryGetValue(edge,out old)&&old.kind=="sketch"&&
                        (model.Links.layerSketches??new List<RefinementRow>()).Any(r=>r.key==old.key)?old.key:null;
                }else if(edge==null||!model.Links.edges.Any(e=>e.id==edge))existing=null;
                if(existing==null)SetStatus("请选择图中的已有"+(row.kind=="sketch"?"示意关系":"连线")+"，或按 Esc 取消。");
                else{string target=existing;GraphAction(()=>{draft.ReplaceExisting(graphPickKey,target);CancelGraphPick();});}
                return true;
            }
            string actual=id,canonical;
            if(actual!=null&&canvas.Model.canonicalTargets.TryGetValue(actual,out canonical))actual=canonical;
            if(actual!=null&&model.Items.ContainsKey(actual)){
                string target=actual,kind=graphPickKind,key=graphPickKey;bool left=graphPickingLeft;
                GraphAction(()=>{if(kind=="object")draft.PickObject(key,target);else if(kind=="role")draft.ResolveRole(key,left,target);else if(kind=="note")AssignGraphNote(key,target);CancelGraphPick();});
            }else SetStatus("请选择当前图中的工程对象，或按 Esc 取消。");
            return true;
        }
        var keys=(edge!=null?canvas.Model.SuggestionKeysForEdge(edge):canvas.Model.SuggestionKeysForNode(id)).Where(k=>draft.Rows.Any(r=>r.key==k&&!draft.IsApplied(k))).ToList();
        if(id!=null)keys.AddRange(GraphNotesForNode(id).Select(n=>n.key));
        if(keys.Count==0)return false;
        selected=null;edgeId=null;selectedFile=null;canvas.Selected=id;canvas.EdgeId=edge;
        if(!keys.Contains(graphSelectedKey))graphSelectedKey=keys[0];
        ShowGraphSelection(keys);canvas.Invalidate();return true;
    }
    void SelectGraphPort(End end){
        var draft=CurrentDraft();if(draft==null||graphPickKind!=null)return;
        var keys=canvas.Model.SuggestionKeysForPort(end).Where(k=>draft.Rows.Any(r=>r.key==k&&!draft.IsApplied(k))).ToList();
        if(keys.Count==0)return;
        graphSelectedKey=keys.FirstOrDefault(k=>draft.Rows.Any(r=>r.key==k&&r.kind=="port"))??keys[0];ShowGraphSelection(keys);
    }
    bool ShowGraphSelection(IEnumerable<string> available=null){
        var draft=CurrentDraft();if(draft==null||graphSelectedKey==null)return false;
        var row=draft.Rows.FirstOrDefault(r=>r.key==graphSelectedKey);if(row==null)return ShowGraphNote(graphSelectedKey);
        info.SuspendLayout();
        try{
            while(info.Controls.Count>0){var child=info.Controls[0];tips.SetToolTip(child,null);info.Controls.Remove(child);child.Dispose();}
            InfoText(draft.State(row.key),28,true);InfoText(row.name,40,true);
            var options=(available??new[]{row.key}).Select(k=>draft.Rows.FirstOrDefault(r=>r.key==k)).Where(r=>r!=null).ToList();
            if(options.Count>1){
                var choose=new WorkbenchTheme.Choices{Width=Px(208),DropDownStyle=ComboBoxStyle.DropDownList};
                choose.Items.AddRange(options.Select(r=>(object)((r.kind=="binding"?"资料对应":r.kind=="port"?"端口":r.kind=="edge"?"连接":"对象")+" · "+r.name)).ToArray());
                choose.SelectedIndex=options.FindIndex(r=>r.key==row.key);
                choose.SelectedIndexChanged+=(s,e)=>{if(choose.SelectedIndex>=0){graphSelectedKey=options[choose.SelectedIndex].key;ShowGraphSelection(options.Select(r=>r.key));}};
                info.Controls.Add(choose);
            }
            if(canvas.Selected!=null)foreach(var note in GraphNotesForNode(canvas.Selected)){
                var key=note.key;InfoBtn("问题 · "+note.caption,()=>{graphSelectedKey=key;ShowGraphSelection();});
            }
            if(graphError!=null)InfoText(graphError,64,true);
            string problem;if(draft.Issues.TryGetValue(row.key,out problem))InfoText(problem,64,true);
            if(graphPickingDraft==draft&&graphPickKind!=null){InfoText(graphPickKind=="replacement"?"点击图中要被替换的旧线。":"点击图中的目标对象。",44,true);InfoBtn("取消选择",()=>{CancelGraphPick();ShowGraphSelection();});return true;}
            if(row.kind=="sketch"){
                InfoText(row.left+(row.direction=="单向"?" → ":row.direction=="双向"?" ↔ ":" — ")+row.right,48);InfoText(String.IsNullOrWhiteSpace(row.condition)?"适用条件：未注明":"适用条件："+row.condition,42);
                InfoBtn("对应起点对象",()=>StartGraphObjectPick(row.key,"role",true));
                InfoBtn("对应终点对象",()=>StartGraphObjectPick(row.key,"role",false));
                InfoBtn("起点保留为独立角色",()=>GraphAction(()=>draft.ResolveRole(row.key,true,null)));
                InfoBtn("终点保留为独立角色",()=>GraphAction(()=>draft.ResolveRole(row.key,false,null)));
            }else if(row.kind=="object"){
                InfoText(row.identityMode=="unresolved"?"同名对象需要明确对应。":row.identityMode=="existing"&&model.Items.ContainsKey(row.resolvedId)?"对应："+model.ObjectPath(row.resolvedId):"作为独立对象",48);
                InfoBtn("对应已有对象",()=>StartGraphObjectPick(row.key,"object",false));
                InfoBtn("保留为独立对象",()=>GraphAction(()=>draft.PickObject(row.key,null)));
            }else if(row.kind=="edge"){
                var index=draft.Plan.Index();
                InfoText("起点："+GraphEndpointLabel(index,row.source),48);
                InfoText("终点："+GraphEndpointLabel(index,row.target),48);
                InfoText("方向："+row.direction,27);
                InfoBtn("改接起点",()=>BeginGraphReconnect(row.key,true));
                InfoBtn("改接终点",()=>BeginGraphReconnect(row.key,false));
            }else if(row.kind=="port"){
                InfoText("端口："+row.name,34);
                InfoBtn("选择已有端口",()=>ChooseGraphExistingPort(row));
                InfoBtn("作为新端口",()=>GraphAction(()=>draft.PickPort(row.key,null)));
            }
            if(row.kind=="edge"||row.kind=="sketch"){
                bool replacing=!String.IsNullOrEmpty(row.replacesEdgeId)||!String.IsNullOrEmpty(row.replacesSketchKey);
                if(replacing){
                    InfoText("应用后替换图中标记的旧线。",44,true);
                    InfoBtn("取消替换",()=>GraphAction(()=>draft.CancelReplacement(row.key)));
                }else InfoBtn("替换已有连接",()=>StartGraphReplacement(row.key));
            }
            var dependencyKeys=draft.DependencyClosure(new[]{row.key}).ToList();
            canvas.HighlightedSuggestionKeys.Clear();canvas.HighlightedSuggestionKeys.UnionWith(dependencyKeys);canvas.Invalidate();
            if(dependencyKeys.Count>1){
                InfoText("本次确认包含 "+dependencyKeys.Count+" 项（含所需对象和端口）。",48);
                InfoBtn("查看本组对象和端口",()=>ShowGraphDependencies(draft,dependencyKeys));
            }
            bool needsImage=draft.Rows.Where(r=>dependencyKeys.Contains(r.key)).Any(r=>r.evidence.Any(p=>p.needsVisualReview));
            CheckBox visual=null;
            if(needsImage){visual=new CheckBox{Text="已核对本组标记的原图",Width=Px(208),Height=Px(40),AutoSize=false};info.Controls.Add(visual);}
            if(draft.State(row.key)==GraphDraft.Excluded)InfoBtn("恢复此项",()=>GraphAction(()=>draft.Restore(row.key)));
            else{
                var checkedImage=visual;InfoBtn(dependencyKeys.Count>1?"确认这组":"确认此项",()=>GraphAction(()=>draft.Confirm(row.key,checkedImage!=null&&checkedImage.Checked,null)));
                InfoBtn("暂不采用",()=>GraphAction(()=>draft.Exclude(row.key)));
            }
            if(row.evidence.Count>0){
                InfoText("出处 · "+row.evidence.Count+" 处",30,true);
                foreach(var proof in row.evidence.Take(3)){
                    var p=proof;InfoBtn(Path.GetFileName(p.doc)+" · "+p.location,()=>OpenGraphProof(p));
                }
                if(row.evidence.Count>3)InfoBtn("查看全部出处",()=>ShowGraphSources(row));
                InfoBtn("修正来源资料…",()=>ChooseGraphSourceEdit(row));
            }
            return true;
        }finally{info.ResumeLayout(true);}
    }
    string GraphEndpointLabel(Dictionary<string,RefinementRow> index,string key){
        RefinementRow port;if(key==null||!index.TryGetValue(key,out port))return "未指定";
        string owner=port.owner;
        if(owner=="@module")owner=model.Items[canvas.Scope].Part.name;
        else if(owner!=null&&owner.StartsWith("@id:")&&model.Items.ContainsKey(owner.Substring(4)))owner=model.ObjectPath(owner.Substring(4));
        else{RefinementRow part;if(owner!=null&&index.TryGetValue(owner,out part))owner=part.name;}
        return owner+" / "+port.name;
    }
    void ShowGraphDependencies(GraphDraft draft,List<string> keys){
        var menu=new WorkbenchTheme.Menu{ShowImageMargin=false};
        foreach(var row in draft.Rows.Where(r=>keys.Contains(r.key))){
            string key=row.key;
            string label=row.kind=="port"?GraphEndpointLabel(draft.Plan.Index(),row.key):row.name;
            string kind=row.kind=="object"?"对象":row.kind=="port"?"端口":row.kind=="binding"?"资料对应":"连接";
            var entry=menu.Items.Add(kind+" · "+label+(draft.IsApplied(key)?" · 已应用":""),null,(s,e)=>{
                if(CurrentDraft()!=draft)return;graphSelectedKey=key;FocusGraphSuggestion(key);ShowGraphSelection();
            });entry.Enabled=!draft.IsApplied(key);
        }
        menu.Closed+=(s,e)=>menu.Dispose();menu.Show(info,new Point(0,0));
    }
    void StartGraphObjectPick(string key,string kind,bool left){
        CancelGraphPick();
        graphPickingDraft=CurrentDraft();graphPickKey=key;graphPickKind=kind;graphPickingLeft=left;graphSelectedKey=key;
        canvas.CancelWire();canvas.PickableNode=id=>model.Items.ContainsKey(id)&&(id==canvas.Scope||model.Items[id].Parent==canvas.Scope);
        canvas.Invalidate();ShowGraphSelection();SetStatus("请选择图中的目标对象。按 Esc 取消。");
    }
    void StartGraphReplacement(string key){
        CancelGraphPick();graphPickingDraft=CurrentDraft();graphPickKey=key;graphPickKind="replacement";graphSelectedKey=key;
        canvas.Focus();ShowGraphSelection();SetStatus("请选择要被这条建议替换的旧线。按 Esc 取消。");
    }
    void CancelGraphPick(){
        graphPickKind=graphPickKey=graphRewireKey=null;graphPickingDraft=null;
        canvas.PickableNode=null;canvas.PickablePort=null;canvas.CancelWire();
    }
    void BeginGraphReconnect(string key,bool source){
        var draft=CurrentDraft();Project.Check(draft!=null,"请先显示本次建议。");
        CancelGraphPick();
        var element=canvas.Model.ElementsForSuggestion(key).FirstOrDefault(e=>e.kind=="edge"&&!canvas.Model.IsReplacementTargetEdge(e.id));
        Project.Check(element!=null,"当前连线无法定位，请先处理所需对象和端口。");
        var edge=canvas.Model.Links.edges.Single(e=>e.id==element.id);graphRewireKey=key;graphPickingDraft=draft;
        canvas.PickablePort=end=>end!=null&&canvas.Model.Items.ContainsKey(end.node)&&canvas.Model.Items[end.node].Part.ports.Any(p=>p.id==end.port&&p.dimension==canvas.Mode);
        if(!canvas.BeginWire(source?edge.to:edge.from,edge.id,source)){
            CancelGraphPick();SetStatus("这条线的端点已变化，请重新选择并检查端口。");return;
        }
        canvas.Invalidate();SetStatus("点击新的"+(source?"起点":"终点")+"端口。按 Esc 取消。");
    }
    bool CanEditGraphWire(End a,End b,string edge){
        return CurrentDraft()!=null&&graphRewireKey!=null&&graphPickingDraft==CurrentDraft()&&a!=null&&b!=null&&!a.Same(b)&&
            new[]{a,b}.All(end=>canvas.Model.Items.ContainsKey(end.node)&&canvas.Model.Items[end.node].Part.ports.Any(p=>p.id==end.port&&p.dimension==canvas.Mode));
    }
    void ReconnectGraphWire(End fixedEnd,End target,string edge,bool source){
        var draft=CurrentDraft();Project.Check(draft!=null&&graphRewireKey!=null,"请先选择需要改接的建议线。");
        string key=graphRewireKey;
        GraphAction(()=>{
            var candidate=canvas.Model.SuggestionKeysForPort(target).Select(k=>draft.Rows.FirstOrDefault(r=>r.key==k&&r.kind=="port")).FirstOrDefault(r=>r!=null);
            if(candidate!=null)draft.ReconnectToPort(key,source,candidate.key);
            else{Project.Check(model.Items.ContainsKey(target.node),"请先确认端口所属对象。");draft.Reconnect(key,source,target.node,target.port);}
            CancelGraphPick();graphSelectedKey=key;
        });
    }
    void ChooseGraphExistingPort(RefinementRow row){
        var draft=CurrentDraft();var menu=new WorkbenchTheme.Menu{ShowImageMargin=false};
        string owner=GraphObjectId(draft,row.owner);
        foreach(var id in model.Order.Where(id=>id==owner))foreach(var p in model.Items[id].Part.ports.Where(p=>p.dimension==canvas.Mode)){
            string portId=p.id;
            menu.Items.Add(model.ObjectPath(id)+" / "+p.name,null,(s,e)=>GraphAction(()=>draft.PickPort(row.key,portId)));
        }
        if(menu.Items.Count==0){menu.Dispose();SetStatus("该对象在当前图类型没有已有端口。可选择“作为新端口”，或先调整对象对应。");return;}
        menu.Closed+=(s,e)=>menu.Dispose();menu.Show(info,new Point(0,0));
    }
    string GraphObjectId(GraphDraft draft,string reference){
        if(reference=="@module")return draft.Plan.scope;
        if(reference!=null&&reference.StartsWith("@id:",StringComparison.Ordinal))return reference.Substring(4);
        var row=draft.Rows.FirstOrDefault(r=>r.key==reference&&r.kind=="object");
        return row==null?null:model.ResolvedObjectId(GraphObjectId(draft,row.parent),row);
    }
    void FocusGraphSuggestion(string key){
        if(key==null||canvas.Model==null)return;
        canvas.FocusSuggestion(key);
    }
    void OpenGraphProof(RefinementProof proof){
        var citation=proof.Citation();var path=LayerLiterature.Resolve(new Project(model.Root),citation);
        Project.Check(path!=null,"找不到与这处引用匹配的资料版本。");ShowOriginal(path,citation);
    }
    void ShowGraphSources(RefinementRow row){
        var menu=new WorkbenchTheme.Menu{ShowImageMargin=false};
        foreach(var proof in row.evidence){var p=proof;menu.Items.Add(Path.GetFileName(p.doc)+" · "+p.location,null,(s,e)=>Guard(()=>OpenGraphProof(p)));}
        menu.Closed+=(s,e)=>menu.Dispose();menu.Show(info,new Point(0,0));
    }
    List<Tuple<string,string>> UnlocatedGraphItems(){
        var result=new List<Tuple<string,string>>();var work=CurrentWorkspace();var draft=CurrentDraft(false);
        if(work==null)return result;
        List<ReviewNote> notes;if(work.Notes.TryGetValue(canvas.Mode,out notes))result.AddRange(notes.Where(n=>!GraphNoteLocated(n.key)&&GraphNoteState(n.key)!=GraphDraft.Excluded).Select(n=>Tuple.Create(n.key,n.caption)));
        if(draft!=null&&canvas.Model!=null&&work.ShowSuggestions)result.AddRange(draft.VisibleRows.Where(r=>!canvas.Model.ElementsForSuggestion(r.key).Any()).Select(r=>Tuple.Create(r.key,r.name+
            (!String.IsNullOrWhiteSpace(r.condition)&&r.condition.Trim()!=activeContext?" · 场景："+r.condition:" · 尚未定位到图中"))));
        return result;
    }
    void ShowUnlocatedGraphItems(){
        var items=UnlocatedGraphItems();var draft=CurrentDraft(false);var work=CurrentWorkspace();
        string dimension=canvas.Mode;
        var page=Dialog("未定位内容",640,400);var list=new WorkbenchTheme.Rows{Dock=DockStyle.Fill,HorizontalScrollbar=true};
        foreach(var item in items)list.Items.Add(item.Item2);
        var actions=new FlowLayoutPanel{Dock=DockStyle.Bottom,AutoSize=true,WrapContents=true};
        actions.Controls.Add(Btn("查看相关项",()=>Guard(()=>{
            Project.Check(CurrentWorkspace()==work&&canvas.Mode==dimension,"当前对象或图类型已切换。请回到打开这个列表时的图，再继续处理。");
            if(list.SelectedIndex<0)return;string key=items[list.SelectedIndex].Item1;
            if(draft!=null&&draft.Rows.Any(r=>r.key==key)){
                var row=draft.Rows.First(r=>r.key==key);work.ShowSuggestions=true;graphSelectedKey=key;
                if(!String.IsNullOrWhiteSpace(row.condition))contextsByView[ContextKey()]=row.condition.Trim();
                RefreshGraphCanvas();FocusGraphSuggestion(key);page.Close();return;
            }
            List<ReviewNote> notes;if(work.Notes.TryGetValue(dimension,out notes)){
                var note=notes.FirstOrDefault(n=>n.key==key);if(note==null)return;
                work.ShowSuggestions=true;graphSelectedKey=key;RefreshGraphCanvas();page.Close();
            }
        })));
        actions.Controls.Add(Btn("关闭",page.Close));page.Controls.Add(list);page.Controls.Add(actions);
        if(list.Items.Count>0)list.SelectedIndex=0;ShowPage(PageKey("未定位内容",model.Root,canvas.Scope,canvas.Mode),page);
    }
    void ShowExcludedGraphItems(){
        var draft=CurrentDraft(false);var work=CurrentWorkspace();
        string dimension=canvas.Mode;
        var items=draft==null?new List<Tuple<string,string>>():draft.Rows.Where(r=>draft.State(r.key)==GraphDraft.Excluded).Select(r=>Tuple.Create(r.key,r.name)).ToList();
        items.AddRange(GraphNotes().Where(n=>GraphNoteState(n.key)==GraphDraft.Excluded).Select(n=>Tuple.Create(n.key,n.caption)));
        var page=Dialog("暂不采用的内容",600,360);var list=new WorkbenchTheme.Rows{Dock=DockStyle.Fill,HorizontalScrollbar=true};
        foreach(var item in items)list.Items.Add(item.Item2);
        var actions=new FlowLayoutPanel{Dock=DockStyle.Bottom,AutoSize=true,Padding=new Padding(8)};
        actions.Controls.Add(Btn("查看并恢复",()=>Guard(()=>{
            Project.Check(CurrentWorkspace()==work&&canvas.Mode==dimension,"当前对象或图类型已切换。请回到打开这个列表时的图，再继续处理。");
            if(list.SelectedIndex<0)return;work.ShowSuggestions=true;graphSelectedKey=items[list.SelectedIndex].Item1;
            RefreshGraphCanvas();page.Close();
        })));
        actions.Controls.Add(Btn("关闭",page.Close));page.Controls.Add(list);page.Controls.Add(actions);
        if(list.Items.Count>0)list.SelectedIndex=0;ShowPage(PageKey("暂不采用的内容",model.Root,canvas.Scope,canvas.Mode),page);
    }
}
}
