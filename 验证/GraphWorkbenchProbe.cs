using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using LayerDesk;

namespace LayerDesk {
public partial class TopologyCanvas {
    internal void ProbeWorkbenchClickNode(string id){
        GraphWorkbenchProbe.Check(FocusElement(new CanvasElementRef("node",id,id)),"node is not visible: "+id);Update();
        var box=boxes[id];ProbeWorkbenchClick(new PointF(box.R.Left+Math.Min(55,box.R.Width/2),box.R.Top+10));
    }
    internal void ProbeWorkbenchClickPort(End end){
        GraphWorkbenchProbe.Check(FocusElement(new CanvasElementRef("port",end.node,end.port)),"port is not visible");Update();
        ProbeWorkbenchClick(Locate(end).P);
    }
    internal void ProbeWorkbenchClickEdge(string id){
        GraphWorkbenchProbe.Check(FocusElement(new CanvasElementRef("edge",null,id)),"edge is not visible");Update();
        RectangleF label;
        if(suggestionLabels.TryGetValue(id,out label)){ProbeWorkbenchClick(new PointF(label.Left+label.Width/2,label.Top+7));return;}
        var trace=traces[id];
        for(int i=1;i<trace.Line.Length;i++)foreach(float fraction in new[]{.5f,.25f,.75f}){
            var a=trace.Line[i-1];var b=trace.Line[i];var point=new PointF(a.X+(b.X-a.X)*fraction,a.Y+(b.Y-a.Y)*fraction);
            int row;if(HitPin(point)==null&&HitFileRow(point,out row)==null&&HitEdge(point)==id){ProbeWorkbenchClick(point);return;}
        }
        throw new InvalidDataException("no selectable point on edge "+id);
    }
    void ProbeWorkbenchClick(PointF world){
        var point=Point.Round(new PointF(origin.X+world.X*Zoom,origin.Y+world.Y*Zoom));
        GraphWorkbenchProbe.Mouse(this,0x201,1,point);GraphWorkbenchProbe.Mouse(this,0x202,0,point);GraphWorkbenchProbe.Pump();
    }
    internal bool ProbeWorkbenchKey(Keys key){
        var message=System.Windows.Forms.Message.Create(Handle,0x100,(IntPtr)key,IntPtr.Zero);return ProcessCmdKey(ref message,key);
    }
}

public partial class MainForm {
    internal void ProbeObserveInspector(){info.ControlRemoved+=(s,e)=>GraphWorkbenchProbe.ObserveRemoval(e.Control);}
    GraphWorkspace ProbeOpen(RefinementPlan plan,string path){
        var work=GetWorkspace(model,model.RootId);work.Open(model,plan,path);
        if(canvas.Mode!=plan.dimension)Mode(plan.dimension);RefreshGraphCanvas();GraphWorkbenchProbe.Pump();return work;
    }
    void ProbeSelectObject(GraphDraft draft,string key){
        var row=draft.Rows.Single(r=>r.key==key);
        canvas.ProbeWorkbenchClickNode(model.ResolvedObjectId(model.RootId,row));
        GraphWorkbenchProbe.Check(graphSelectedKey==key,"canvas selection did not open the corresponding suggestion: "+key);
    }
    void ProbeRefreshSelection(string key){
        GraphWorkbenchProbe.Trace("refresh-selection: "+key);var before=canvas.SelectedElement;
        GraphWorkbenchProbe.Check(graphSelectedKey==key&&before!=null,"no graph selection to preserve across refresh");
        Bind(new Project(model.Root),false);GraphWorkbenchProbe.Pump();var after=canvas.SelectedElement;
        GraphWorkbenchProbe.Check(graphSelectedKey==key&&after!=null&&before.Key==after.Key&&
            canvas.HighlightedSuggestionKeys.SetEquals(CurrentDraft().DependencyClosure(new[]{key})),"background project refresh lost selected suggestion, graph element or dependency highlight: "+key);
    }
    void ProbeNoResultWindow(){
        GraphWorkbenchProbe.Check(!Application.OpenForms.Cast<Form>().Any(f=>f is LayerDraftWindow),"a result-list window was opened");
        GraphWorkbenchProbe.Check(graphError==null,"graph action failed: "+graphError);
    }
    internal object ProbePrepare(string archive,string output){
        GraphWorkbenchProbe.Trace("prepare:open-plan");
        var plan=GraphWorkbenchProbe.Objects(model,archive);var work=ProbeOpen(plan,Path.Combine(archive,"objects.json"));var draft=work.Drafts[plan.dimension];
        graphBuildButton.PerformClick();GraphWorkbenchProbe.Pump();ProbeNoResultWindow();
        GraphWorkbenchProbe.Check(!work.Task.Busy,"one-click entry restarted an existing proposal instead of showing it");
        ProbeSelectObject(draft,"@new:processor");GraphWorkbenchProbe.Click(info,"对应已有对象");canvas.ProbeWorkbenchClickNode("a");
        var processor=draft.Rows.Single(r=>r.key=="@new:processor");
        GraphWorkbenchProbe.Check(processor.identityMode=="existing"&&processor.resolvedId=="a"&&draft.State(processor.key)==GraphDraft.Recheck,"object mapping was not kept as an unconfirmed change");
        ProbeSelectObject(draft,"@new:encoder");GraphWorkbenchProbe.Click(info,"确认此项");ProbeNoResultWindow();
        GraphWorkbenchProbe.Check(draft.State("@new:encoder")==GraphDraft.Confirmed&&draft.State("@new:cache")==GraphDraft.Pending,"right-side confirmation did not affect exactly the selected group");
        ProbeRefreshSelection("@new:encoder");
        var outputPort=draft.Rows.Single(r=>r.key=="encoder-output");
        canvas.ProbeWorkbenchClickPort(new End{node=draft.Rows.Single(r=>r.key=="@new:encoder").resolvedId,port=outputPort.resolvedId});
        GraphWorkbenchProbe.Check(graphSelectedKey==outputPort.key&&canvas.HighlightedSuggestionKeys.SetEquals(draft.DependencyClosure(new[]{outputPort.key})),
            "selected port did not highlight its object dependency before group confirmation");
        ProbeRefreshSelection(outputPort.key);
        GraphWorkbenchProbe.Click(info,"确认这组");ProbeNoResultWindow();
        GraphWorkbenchProbe.Check(draft.State(outputPort.key)==GraphDraft.Confirmed&&canvas.HighlightedSuggestionKeys.Count==2,
            "dependency group confirmation or persistent highlight was lost");
        GraphWorkbenchProbe.Check(new Project(model.Root).Items.Count==4,"confirmation modified the formal topology");
        canvas.Fit();GraphWorkbenchProbe.Pump();GraphWorkbenchProbe.Snapshot(this,Path.Combine(output,"graph-three-states.png"));
        exitPreview.PerformClick();GraphWorkbenchProbe.Pump();
        GraphWorkbenchProbe.Check(!work.ShowSuggestions&&CurrentDraft()==null&&canvas.HighlightedSuggestionKeys.Count==0,"current-only view still contains active suggestions or group highlights");
        exitPreview.PerformClick();GraphWorkbenchProbe.Pump();
        GraphWorkbenchProbe.Check(work.ShowSuggestions&&CurrentDraft()==draft&&draft.State("@new:encoder")==GraphDraft.Confirmed&&processor.resolvedId=="a","view toggle discarded graph edits");
        ProbeNoResultWindow();
        GraphWorkbenchProbe.Check(tree.Nodes.Count==1&&tree.Nodes[0].Nodes.Count>=4&&tree.Visible,"project tree lost its live object and file rows");
        return new{entry="graph only",mapping="explicit existing object",confirmation="right-side button",dependencyHighlight="object and selected port",toggle="preserved",treeRootRows=tree.Nodes.Count,treeChildRows=tree.Nodes[0].Nodes.Count,states=draft.Rows.Select(r=>new{r.key,state=draft.State(r.key)}).ToArray()};
    }
    internal object ProbeApplyAndUndo(string archive){
        GraphWorkbenchProbe.Trace("apply:open-plan");
        var plan=GraphWorkbenchProbe.Objects(model,archive);var work=ProbeOpen(plan,Path.Combine(archive,"objects.json"));var draft=work.Drafts[plan.dimension];
        GraphWorkbenchProbe.Trace("apply:plan-opened");
        GraphWorkbenchProbe.Check(draft.State("@new:encoder")==GraphDraft.Confirmed&&draft.Rows.Single(r=>r.key=="@new:processor").resolvedId=="a","reopening lost persisted confirmation or mapping");
        string id=draft.Rows.Single(r=>r.key=="@new:encoder").resolvedId;
        GraphWorkbenchProbe.Check(graphApply.Enabled,"confirmed proposal is not applicable");GraphWorkbenchProbe.Trace("apply:click");graphApply.PerformClick();GraphWorkbenchProbe.Trace("apply:clicked");GraphWorkbenchProbe.Pump();ProbeNoResultWindow();
        GraphWorkbenchProbe.Trace("apply:read-version");
        var applied=new Project(model.Root);var versions=applied.TopologyVersions();
        GraphWorkbenchProbe.Check(applied.Items.ContainsKey(id)&&versions.Count==1&&draft.IsApplied("@new:encoder"),"one graph apply did not create exactly one topology version");
        GraphWorkbenchProbe.Check(!graphApply.Enabled,"apply stayed enabled after consuming all confirmed suggestions");graphApply.PerformClick();GraphWorkbenchProbe.Pump();
        GraphWorkbenchProbe.Check(new Project(model.Root).TopologyVersions().Count==1,"a second click duplicated the application");
        GraphWorkbenchProbe.Check(Application.OpenForms.Cast<Form>().Count(f=>!f.IsDisposed)==1,"applying required an additional confirmation/result window");
        GraphWorkbenchProbe.Trace("apply:open-history");
        GraphWorkbenchProbe.Click(this,"版本");var history=GraphWorkbenchProbe.Window("拓扑版本");
        GraphWorkbenchProbe.Click(history,"撤销这次应用");var confirm=GraphWorkbenchProbe.Window("撤销这次拓扑应用");GraphWorkbenchProbe.Click(confirm,"撤销这次应用");
        GraphWorkbenchProbe.Pump();ProbeNoResultWindow();
        GraphWorkbenchProbe.Check(!new Project(model.Root).Items.ContainsKey(id)&&!draft.IsApplied("@new:encoder")&&draft.State("@new:encoder")==GraphDraft.Recheck&&draft.VisibleRows.Any(r=>r.key=="@new:encoder"),"version undo did not restore the suggestion for review");
        GraphWorkbenchProbe.Check(canvas.Model.Items.ContainsKey(id),"returned suggestion was not projected into the main graph");
        return new{reopen="preserved",applyVersions=versions.Count,extraResultWindows=0,undo="formal object removed; proposal visible and requires recheck"};
    }
    internal object ProbeReconnect(string archive,string output){
        var plan=GraphWorkbenchProbe.Wires(model,archive);var work=ProbeOpen(plan,Path.Combine(archive,"wires.json"));var draft=work.Drafts[plan.dimension];
        var element=canvas.Model.ElementsForSuggestion("wire").First(e=>e.kind=="edge");canvas.ProbeWorkbenchClickEdge(element.id);
        GraphWorkbenchProbe.Check(graphSelectedKey=="wire","edge selection did not select its proposal");ProbeRefreshSelection("wire");GraphWorkbenchProbe.Click(info,"改接终点");
        GraphWorkbenchProbe.Check(canvas.IsWiring&&graphRewireKey=="wire","explicit reconnect command did not start");canvas.ProbeWorkbenchClickPort(new End{node="c",port="pc"});
        var edge=draft.Rows.Single(r=>r.key=="wire");var target=draft.Rows.Single(r=>r.key==edge.target);
        GraphWorkbenchProbe.Check(target.owner=="@id:c"&&target.resolvedId=="pc"&&draft.State("wire")==GraphDraft.Recheck,"graph reconnection did not update the proposal endpoint");
        GraphWorkbenchProbe.Check(graphRewireKey==null&&canvas.PickablePort==null&&!canvas.IsWiring,"completed reconnect left interaction mode active");
        GraphWorkbenchProbe.Check(new Project(model.Root).Links.edges.Count==0,"draft reconnect wrote a formal edge");
        element=canvas.Model.ElementsForSuggestion("wire").First(e=>e.kind=="edge");canvas.ProbeWorkbenchClickEdge(element.id);GraphWorkbenchProbe.Click(info,"改接起点");
        GraphWorkbenchProbe.Check(canvas.ProbeWorkbenchKey(Keys.Escape)&&!canvas.IsWiring&&graphRewireKey==null&&canvas.PickablePort==null,"Esc did not clear both canvas and controller mode");
        canvas.Fit();GraphWorkbenchProbe.Pump();GraphWorkbenchProbe.Snapshot(this,Path.Combine(output,"graph-reconnect.png"));ProbeNoResultWindow();
        return new{reconnect="only selected proposal",formalEdges=0,cancel="canvas and controller cleared"};
    }
    internal object ProbeSourceWindowLifetime(){
        var work=CurrentWorkspace();Task running=work.Task.Run();
        GraphWorkbenchProbe.Wait(()=>work.Task.Activity=="probe-ready"||running.IsCompleted,"background task did not start");
        GraphWorkbenchProbe.Check(work.Task.Busy&&!work.Task.Stopping,"stub generation finished before the lifetime check: "+work.Task.Error);
        string original=File.ReadAllText(Path.Combine(model.Root,"source.txt"));EditSourceDocument(model,"root","source.txt");
        var page=GraphWorkbenchProbe.Window("修改当前资料 · source.txt");page.Close();GraphWorkbenchProbe.Pump();
        GraphWorkbenchProbe.Check(work.Task.Busy&&!work.Task.Stopping,"closing the source editor stopped the layer task");
        GraphWorkbenchProbe.Check(File.ReadAllText(Path.Combine(model.Root,"source.txt"))==original,"closing the source editor changed the original file");
        File.WriteAllText(Path.Combine(model.Root,".probe-release"),"release");GraphWorkbenchProbe.Wait(()=>running.IsCompleted,"background task did not complete");
        GraphWorkbenchProbe.Check(!work.Task.Stopping&&work.Task.Error==null,"background task did not finish normally: "+work.Task.Error);
        return new{activeTask="continued after editor close",original="unchanged",finish="normal"};
    }
    internal object ProbeIncrementalApplication(string archive){
        var plan=GraphWorkbenchProbe.Incremental(model,archive);var work=ProbeOpen(plan,Path.Combine(archive,"incremental.json"));var draft=work.Drafts[plan.dimension];
        ProbeSelectObject(draft,"@new:buffer");GraphWorkbenchProbe.Click(info,"确认此项");graphApply.PerformClick();GraphWorkbenchProbe.Pump();ProbeNoResultWindow();
        string objectId=draft.Rows.Single(r=>r.key=="@new:buffer").resolvedId;
        GraphWorkbenchProbe.Check(draft.IsApplied("@new:buffer")&&new Project(model.Root).Items.ContainsKey(objectId),"first group was not applied");
        GraphWorkbenchProbe.Check(!canvas.Model.ElementsForSuggestion("@new:buffer").Any()&&canvas.Model.ElementsForSuggestion("later-wire").Any(e=>e.kind=="edge"),"remaining edge lost its already-applied object dependency");
        var edge=canvas.Model.ElementsForSuggestion("later-wire").First(e=>e.kind=="edge");canvas.ProbeWorkbenchClickEdge(edge.id);GraphWorkbenchProbe.Click(info,"确认这组");
        graphApply.PerformClick();GraphWorkbenchProbe.Pump();ProbeNoResultWindow();
        GraphWorkbenchProbe.Check(draft.IsApplied("later-wire")&&new Project(model.Root).Links.edges.Count==1,"second group did not apply its edge");
        GraphWorkbenchProbe.Click(this,"版本");GraphWorkbenchProbe.Click(GraphWorkbenchProbe.Window("拓扑版本"),"撤销这次应用");
        GraphWorkbenchProbe.Click(GraphWorkbenchProbe.Window("撤销这次拓扑应用"),"撤销这次应用");ProbeNoResultWindow();
        GraphWorkbenchProbe.Check(draft.IsApplied("@new:buffer")&&!draft.IsApplied("later-wire")&&new Project(model.Root).Items.ContainsKey(objectId)&&
            canvas.Model.ElementsForSuggestion("later-wire").Any(e=>e.kind=="edge"),"undoing group two removed group one or hid the returned edge");
        return new{first="object applied",pending="edge remained selectable",second="edge applied",undo="object retained; edge returned"};
    }
}
}

internal static class GraphWorkbenchProbe {
    static string output;
    static readonly object logGate=new object();
    static int heartbeat,diagnosed;
    static string lastStep,lastRemovedControl;
    [DllImport("user32.dll")]static extern IntPtr SendMessageW(IntPtr hwnd,uint message,IntPtr keys,IntPtr coordinates);
    [DllImport("user32.dll")]static extern uint GetWindowThreadProcessId(IntPtr window,out uint process);
    [DllImport("kernel32.dll")]static extern uint GetCurrentThreadId();
    internal static void ObserveRemoval(Control control){
        uint process=0,owner=0;IntPtr handle=IntPtr.Zero;
        if(control.IsHandleCreated){handle=control.Handle;owner=GetWindowThreadProcessId(handle,out process);}
        lastRemovedControl=control.GetType().FullName+" handle="+handle.ToInt64().ToString("x")+" ownerThread="+owner+" currentThread="+GetCurrentThreadId();
    }
    internal static void Mouse(Control canvas,uint message,int keys,Point point){SendMessageW(canvas.Handle,message,(IntPtr)keys,(IntPtr)((point.X&65535)|((point.Y&65535)<<16)));}
    internal static void Check(bool ok,string message){
        if(ok)return;
        Trace("assertion-failed: "+message);
        try{var form=Application.OpenForms.Cast<Form>().FirstOrDefault(f=>f is MainForm&&!f.IsDisposed);
            if(form!=null)Snapshot(form,Path.Combine(output,"graph-failure.png"));
        }catch(Exception diagnostic){File.AppendAllText(Path.Combine(output,"graph-workbench.jsonl"),Project.Json(new{phase="failure-screenshot",error=diagnostic.Message})+Environment.NewLine);}
        throw new InvalidDataException(message);
    }
    internal static void Pump(){Application.DoEvents();Application.DoEvents();}
    internal static void Wait(Func<bool> condition,string message){var clock=Stopwatch.StartNew();while(!condition()&&clock.ElapsedMilliseconds<20000){Pump();Thread.Sleep(5);}Check(condition(),message);}
    internal static IEnumerable<Control> Controls(Control parent){foreach(Control child in parent.Controls){yield return child;foreach(var next in Controls(child))yield return next;}}
    internal static void Click(Control parent,string text){
        var button=Controls(parent).OfType<Button>().Single(b=>b.Text==text);Check(button.Enabled,"disabled action: "+text);
        Trace("scroll: "+text);var scroll=button.Parent as ScrollableControl;if(scroll!=null)scroll.ScrollControlIntoView(button);Trace("click: "+text);button.PerformClick();Trace("clicked: "+text);Pump();
    }
    internal static Form Window(string title){Pump();return Application.OpenForms.Cast<Form>().Single(f=>f.Text==title&&!f.IsDisposed);}
    internal static void Snapshot(Form form,string path){form.Update();Pump();using(var bitmap=new Bitmap(form.Width,form.Height)){form.DrawToBitmap(bitmap,new Rectangle(Point.Empty,form.Size));bitmap.Save(path);}}
    static List<RefinementProof> Evidence(Project project){
        string text=File.ReadAllText(Path.Combine(project.Root,"source.txt"));return new List<RefinementProof>{new RefinementProof{owner="root",doc="source.txt",start=1,end=1,location="第1-1行",text=text,sha256=Project.TextHash(text)}};
    }
    internal static RefinementPlan Objects(Project project,string archive){
        return new RefinementPlan{refinementVersion=1,layerVersion=1,scope="root",scopeName="相机",dimension="示意图",policyVersion="1.8",definition=project.Registry.dimensions["示意图"],archiveFolder=archive,
            selectionRows=new List<RefinementRow>{
                new RefinementRow{key="@new:encoder",kind="object",parent="@module",dimension="示意图",name="编码器",evidence=Evidence(project)},
                new RefinementRow{key="@new:cache",kind="object",parent="@module",dimension="示意图",name="缓存单元",evidence=Evidence(project)},
                new RefinementRow{key="@new:processor",kind="object",parent="@module",dimension="示意图",name="图像处理器",evidence=Evidence(project)},
                new RefinementRow{key="encoder-output",kind="port",owner="@new:encoder",dimension="示意图",name="输出",side="right",evidence=Evidence(project)}}};
    }
    internal static RefinementPlan Wires(Project project,string archive){
        var rows=new List<RefinementRow>();
        foreach(string id in new[]{"a","b"}){
            var port=project.Items[id].Part.ports.Single();rows.Add(new RefinementRow{key="port-"+id,kind="port",name=port.name,owner="@id:"+id,dimension=Project.Electric,
                identityMode="existing",resolvedId=port.id,identityFingerprint=Project.PortIdentityFingerprint(port),referenceOnly=true,evidence=new List<RefinementProof>()});
        }
        rows.Add(new RefinementRow{key="wire",kind="edge",source="port-a",target="port-b",name="信号连接",dimension=Project.Electric,carrier="SIG",direction="单向",
            relationType="同网连接",pathKind="直接",variant="确定",condition="",evidence=Evidence(project)});
        return new RefinementPlan{refinementVersion=1,layerVersion=1,scope="root",dimension=Project.Electric,policyVersion="1.8",definition=project.Registry.dimensions[Project.Electric],archiveFolder=archive,selectionRows=rows};
    }
    internal static RefinementPlan Incremental(Project project,string archive){
        return new RefinementPlan{refinementVersion=1,layerVersion=1,scope="root",dimension="示意图",policyVersion="1.8",definition=project.Registry.dimensions["示意图"],archiveFolder=archive,
            selectionRows=new List<RefinementRow>{
                new RefinementRow{key="@new:buffer",kind="object",parent="@module",name="缓存单元",dimension="示意图",evidence=Evidence(project)},
                new RefinementRow{key="buffer-out",kind="port",owner="@new:buffer",name="输出",dimension="示意图",side="right",evidence=Evidence(project)},
                new RefinementRow{key="unit-in",kind="port",owner="@id:b",name="输入",dimension="示意图",side="left",evidence=Evidence(project)},
                new RefinementRow{key="later-wire",kind="edge",source="buffer-out",target="unit-in",name="流程概览",dimension="示意图",direction="单向",carrier="SIG",
                    relationType="流程概览",basis="功能说明",pathKind="示意关联",variant="确定",condition="",via="",evidence=Evidence(project)}}};
    }
    static void Log(string phase,object detail){lock(logGate)File.AppendAllText(Path.Combine(output,"graph-workbench.jsonl"),Project.Json(new{phase,detail})+Environment.NewLine);}
    internal static void Trace(string step){lastStep=step;Interlocked.Exchange(ref heartbeat,Environment.TickCount);Log("checkpoint",new{step,time=DateTime.UtcNow.ToString("o")});}
    static MainForm Open(string project){Trace("window:construct");var form=new MainForm(project);form.ProbeObserveInspector();Trace("window:show");form.Show();form.MinimumSize=new Size(1400,900);form.Size=form.MinimumSize;Trace("window:pump");Pump();Trace("window:ready");return form;}
    [STAThread]static int Main(string[] args){
        output=args[2];
        Control.CheckForIllegalCrossThreadCalls=true;
        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        // Match the real workbench host. Repeated DoEvents without an outer
        // message loop can tear down its synchronization context while async
        // project/evidence refreshes are still posting their continuations.
        int result=1;EventHandler start=null;start=(s,e)=>{
            Application.Idle-=start;
            try{result=Run(args);}finally{Application.ExitThread();}
        };
        Application.Idle+=start;Application.Run();return result;
    }
    static int Run(string[] args){
        string phase="prepare";
        // Report a stalled step without changing its state. The parent can
        // inspect this disposable process before enforcing the outer timeout.
        var uiThread=Thread.CurrentThread;heartbeat=Environment.TickCount;
        using(var watchdog=new System.Threading.Timer(s=>{
            if(unchecked(Environment.TickCount-Interlocked.CompareExchange(ref heartbeat,0,0))>30000&&Interlocked.Exchange(ref diagnosed,1)==0){
                Log("stalled-operation",new{step=lastStep,managedThread=uiThread.ManagedThreadId,lastRemovedControl});
            }
        },null,1000,1000)){
        try{
            Check(Application.MessageLoop,"probe is not running under the application's normal UI message loop");
            using(var first=Open(args[0])){Log(phase,first.ProbePrepare(args[1],output));Trace("window:close-first");first.Close();Trace("window:closed-first");}
            Trace("window:disposed-first");
            using(var reopened=Open(args[0])){
                phase="apply-and-undo";Log(phase,reopened.ProbeApplyAndUndo(args[1]));
                phase="reconnect";Log(phase,reopened.ProbeReconnect(args[1],output));
                phase="incremental-application";Log(phase,reopened.ProbeIncrementalApplication(args[1]));
                phase="source-window-lifetime";Log(phase,reopened.ProbeSourceWindowLifetime());reopened.Close();
            }
            File.WriteAllText(Path.Combine(output,"graph-workbench.json"),Project.Json(new{result="pass",phases=5,screenshots=new[]{"graph-three-states.png","graph-reconnect.png"}}));return 0;
        }catch(Exception ex){Log(phase,new{error=ex.ToString()});File.WriteAllText(Path.Combine(output,"graph-workbench.json"),Project.Json(new{result="fail",phase,error=ex.ToString()}));return 1;}
        }
    }
}
