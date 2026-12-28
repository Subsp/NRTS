using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using LayerDesk;

namespace LayerDesk {
// Included only in the probe build: exercise the canvas's real hit testing and window messages.
public partial class TopologyCanvas {
    Point ProbePoint(PointF world){return Point.Round(new PointF(origin.X+world.X*Zoom,origin.Y+world.Y*Zoom));}
    void ProbeClick(PointF world){
        var point=ProbePoint(world);CanvasWorkflowProbe.Mouse(this,0x201,1,point);CanvasWorkflowProbe.Mouse(this,0x202,0,point);Update();Application.DoEvents();
    }
    void ProbePaint(){
        using(var bitmap=new Bitmap(Width,Height))using(var graphics=Graphics.FromImage(bitmap))
            OnPaint(new PaintEventArgs(graphics,ClientRectangle));
    }
    internal static object ProbeWorkflow(Project project,string output){
        int opened=0,selected=0,documents=0,ports=0,wires=0,cancelled=0,pickNodes=0,pickPorts=0;string openedId=null;
        End sentA=null,sentB=null;string sentEdge=null;bool sentSource=false;
        using(var form=new Form{ClientSize=new Size(1200,760)})using(var canvas=new TopologyCanvas{Dock=DockStyle.Fill}){
            form.Controls.Add(canvas);canvas.DocumentsFor=id=>LayerLiterature.Collect(canvas.Model,id);
            canvas.OnOpenModule=id=>{opened++;openedId=id;};canvas.OnSelect=(id,edge)=>selected++;
            canvas.OnDocument=(id,doc,at)=>documents++;canvas.OnPortSelect=end=>ports++;
            canvas.OnWireCancelled=()=>cancelled++;
            canvas.OnWire=(wireFrom,wireTo,edge,source)=>{wires++;sentA=wireFrom;sentB=wireTo;sentEdge=edge;sentSource=source;};
            canvas.CanEditWire=(fromEnd,toEnd,edge)=>true;canvas.PortSelectionOnly=true;
            canvas.SetModel(project,true);canvas.SetMode(Project.Electric);form.Show();canvas.Update();Application.DoEvents();canvas.ProbePaint();
            var box=canvas.boxes["a"];var titlePoint=new PointF(box.R.Left+30,box.R.Top+9);
            canvas.ProbeClick(titlePoint);
            CanvasWorkflowProbe.Check(canvas.Selected=="a"&&selected==1&&opened==0,"single click entered the object");
            var point=canvas.ProbePoint(titlePoint);
            CanvasWorkflowProbe.Mouse(canvas,0x203,1,point);CanvasWorkflowProbe.Mouse(canvas,0x202,0,point);Application.DoEvents();
            CanvasWorkflowProbe.Check(opened==1&&openedId=="a","double click did not enter exactly once");
            var message=System.Windows.Forms.Message.Create(canvas.Handle,0x100,(IntPtr)Keys.Enter,IntPtr.Zero);
            CanvasWorkflowProbe.Check(canvas.ProcessCmdKey(ref message,Keys.Enter)&&opened==2&&openedId=="a","Enter did not enter selected object");
            CanvasWorkflowProbe.Check(box.Shown==0&&box.FileRows==1,"default card lists document filenames");
            var fileArea=box.FileRow(0);canvas.ProbeClick(new PointF(fileArea.Left+25,fileArea.Top+8));canvas.ProbePaint();
            box=canvas.boxes["a"];
            CanvasWorkflowProbe.Check(box.Shown==box.Files.Count&&box.Shown>0&&documents==0&&opened==2,"document summary did not expand without navigation");
            fileArea=box.FileRow(0);canvas.ProbeClick(new PointF(fileArea.Left+25,fileArea.Top+8));
            CanvasWorkflowProbe.Check(documents==1&&opened==2,"document row lost its open action");

            var a=new End{node="a",port="pa"};var b=new End{node="b",port="pb"};var c=new End{node="c",port="pc"};
            canvas.ProbeClick(canvas.Locate(a).P);
            CanvasWorkflowProbe.Check(canvas.SelectedPort!=null&&canvas.SelectedPort.Same(a)&&ports==1&&!canvas.IsWiring&&opened==2,"selecting a port started wiring or navigation");
            CanvasWorkflowProbe.Check(canvas.BeginWire(a,"e0",false),"explicit reconnect did not start");
            canvas.ProbeClick(canvas.Locate(c).P);
            CanvasWorkflowProbe.Check(wires==1&&sentA.Same(a)&&sentB.Same(c)&&sentEdge=="e0"&&!sentSource&&!canvas.IsWiring,"target reconnection callback contract");
            CanvasWorkflowProbe.Check(canvas.BeginWire(b,"e0",true),"source reconnect did not start");
            canvas.ProbeClick(canvas.Locate(c).P);
            CanvasWorkflowProbe.Check(wires==2&&sentA.Same(b)&&sentB.Same(c)&&sentSource,"source reconnection callback contract");
            canvas.CanEditWire=(from,to,edge)=>!to.Same(c);
            CanvasWorkflowProbe.Check(canvas.BeginWire(a,"e0",false),"valid start rejected");canvas.ProbeClick(canvas.Locate(c).P);
            CanvasWorkflowProbe.Check(wires==2&&canvas.IsWiring,"disallowed target reached OnWire");
            CanvasWorkflowProbe.Check(canvas.ProcessCmdKey(ref message,Keys.Escape)&&!canvas.IsWiring,"Escape did not cancel reconnect");
            canvas.CanEditWire=(from,to,edge)=>false;
            CanvasWorkflowProbe.Check(!canvas.BeginWire(a,"e0",false)&&!canvas.IsWiring,"explicit mode bypassed edit guard");
            canvas.CanEditWire=(from,to,edge)=>true;canvas.BeginWire(a,"e0",false);canvas.CancelWire();
            CanvasWorkflowProbe.Check(!canvas.IsWiring&&wires==2&&cancelled==2,"cancel invoked a write callback or did not notify the controller");

            canvas.ScaleBy(.87f,new Point(280,170));float zoom=canvas.Zoom;PointF atOrigin=canvas.origin;
            canvas.SetModel(project,false);canvas.ProbePaint();
            CanvasWorkflowProbe.Check(canvas.Zoom==zoom&&canvas.origin==atOrigin,"SetModel(false) refitted or reset the view");
            canvas.SuggestionState=key=>key=="edge-one"?"需要重新检查":"待确认";canvas.RefreshSuggestionStates();canvas.ProbePaint();
            CanvasWorkflowProbe.Check(canvas.boxes["a"].SuggestionState=="需要重新检查","shared node hid a suggestion requiring recheck");
            canvas.SuggestionState=key=>"已确认，待应用";canvas.RefreshSuggestionStates();canvas.ProbePaint();
            CanvasWorkflowProbe.Check(canvas.boxes["a"].SuggestionState=="已确认，待应用"&&canvas.Zoom==zoom&&canvas.origin==atOrigin,"state refresh lost status or viewport");
            string selectedNode=canvas.Selected,selectedEdge=canvas.EdgeId;var selectedPort=canvas.SelectedPort;
            canvas.HighlightedSuggestionKeys.Add("edge-one");canvas.ProbePaint();
            CanvasWorkflowProbe.Check(canvas.Highlights(project.SuggestionKeysForNode("a"))&&canvas.Highlights(project.SuggestionKeysForNode("b"))&&
                canvas.Highlights(project.SuggestionKeysForPort(a))&&canvas.Highlights(project.SuggestionKeysForEdge("e0"))&&
                !canvas.Highlights(project.SuggestionKeysForNode("c")),"dependency highlighting missed participating elements or highlighted an unrelated node");
            CanvasWorkflowProbe.Check(canvas.Selected==selectedNode&&canvas.EdgeId==selectedEdge&&canvas.SelectedPort==selectedPort&&canvas.Zoom==zoom&&canvas.origin==atOrigin,
                "dependency highlighting changed the selected element or viewport");
            canvas.HighlightedSuggestionKeys.Clear();canvas.ProbePaint();
            canvas.PickableNode=id=>{pickNodes++;return id=="a";};canvas.PickablePort=end=>{pickPorts++;return end.Same(c);};canvas.ProbePaint();
            CanvasWorkflowProbe.Check(pickNodes>0&&pickPorts>0,"target highlights were not evaluated");
            canvas.origin=new PointF(-5000,-5000);
            CanvasWorkflowProbe.Check(canvas.FocusElement(new CanvasElementRef("node","a","a"))&&canvas.Zoom==zoom,"element focus changed zoom");
            var focused=canvas.boxes["a"].R;var focusPoint=canvas.ProbePoint(new PointF(focused.Left+Math.Min(focused.Width/2,100),focused.Top+TitleH/2f));
            CanvasWorkflowProbe.Check(canvas.ClientRectangle.Contains(focusPoint),"element focus did not pan the target into view");
            CanvasWorkflowProbe.Check(canvas.FocusSuggestion("edge-one")&&canvas.EdgeId=="e0"&&canvas.Zoom==zoom,"suggestion focus missed its existing edge");
            using(var bitmap=new Bitmap(canvas.Width,canvas.Height)){canvas.DrawToBitmap(bitmap,canvas.ClientRectangle);bitmap.Save(Path.Combine(output,"canvas-workflow.png"));}
            form.Close();
        }
        return new{singleClick="select",doubleClick="enter",enter="enter",documents,ports,wires,cancelled,guard="checked at start and finish",viewport="preserved",focus="pan without zoom",dependencyHighlight="selection and viewport unchanged",pickNodes,pickPorts};
    }
}
}

internal static class CanvasWorkflowProbe {
    [DllImport("user32.dll")]static extern IntPtr SendMessageW(IntPtr hwnd,uint message,IntPtr keys,IntPtr coordinates);
    internal static void Mouse(Control canvas,uint message,int keys,Point point){SendMessageW(canvas.Handle,message,(IntPtr)keys,(IntPtr)((point.X&65535)|((point.Y&65535)<<16)));}
    internal static void Check(bool ok,string message){if(!ok)throw new InvalidDataException(message);}
    static List<RefinementProof> Proof(string label){return new List<RefinementProof>{new RefinementProof{owner="root",doc="source.txt",location="第1-1行",start=1,end=1,text=label}};}
    static RefinementRow PortRow(string key,string owner,string id,bool reference=false){
        return new RefinementRow{key=key,kind="port",owner=owner,name=id=="pa"?"输出":"输入",dimension=Project.Electric,side=id=="pa"?"right":"left",
            identityMode="existing",resolvedId=id,referenceOnly=reference,evidence=reference?new List<RefinementProof>():Proof(key)};
    }
    static RefinementRow EdgeRow(string key,string from,string to){
        return new RefinementRow{key=key,kind="edge",source=from,target=to,name="连接",dimension=Project.Electric,direction="单向",carrier="SIG",
            condition="",variant="确定",relationType="同网连接",pathKind="直接",via="",evidence=Proof(key)};
    }
    static Mention Mention(string id,string label){return new Mention{id=id,label=label,owner="root",file="source.txt",location="第1-1行",sourceHash="revision-one",contextId="",category="功能角色"};}
    static RefinementRow Sketch(string key,Mention left,Mention right){
        return new RefinementRow{key=key,kind="sketch",scope="root",dimension="示意图",left=left.label,right=right.label,leftMention=left,rightMention=right,
            name="流程概览",direction="单向",condition="",evidence=Proof(key)};
    }
    static Project CheckProjection(Project project,string output,out object result){
        string original=Project.Json(new{parts=project.Order.Select(id=>project.Items[id].Part).ToList(),links=project.Links,layout=project.Layout});
        var rows=new List<RefinementRow>{
            new RefinementRow{key="@new:reuse",kind="object",parent="@module",name="资料中的 A",dimension=Project.Electric,identityMode="existing",resolvedId="a",evidence=Proof("object")},
            new RefinementRow{key="@new:accepted",kind="object",parent="@module",name="已应用对象",dimension=Project.Electric,identityMode="new",resolvedId="accepted",evidence=Proof("accepted")},
            new RefinementRow{key="@new:same-name",kind="object",parent="@module",name="对象 A",dimension=Project.Electric,identityMode="unresolved",resolvedId="candidate-a",evidence=Proof("same name")},
            new RefinementRow{key="binding",kind="binding",owner="@new:reuse",name="资料关联",dimension=Project.Electric,evidence=Proof("binding")},
            PortRow("port-a","@new:reuse","pa"),PortRow("port-ref","@id:a","pa",true),PortRow("port-b","@id:b","pb"),
            new RefinementRow{key="port-same-name",kind="port",owner="@id:a",name="输出",dimension=Project.Electric,side="right",identityMode="unresolved",resolvedId="candidate-port",evidence=Proof("new port")},
            EdgeRow("edge-one","port-a","port-b"),EdgeRow("edge-two","port-ref","port-b")};
        var view=project.CanvasModel("root",Project.Electric,new List<RefinementRow>(),rows);
        Check(view.Items.ContainsKey("candidate-a")&&view.Items["a"].Part.name=="对象 A","same-name object was implicitly merged");
        Check(view.Items["a"].Part.ports.Any(p=>p.id=="candidate-port")&&view.Items["a"].Part.ports.Any(p=>p.id=="pa"),"same-name port was implicitly merged");
        Check(view.SuggestionKeysForNode("a").Contains("@new:reuse")&&view.SuggestionKeysForNode("a").Contains("binding"),"reused object or binding has no graph mapping");
        Check(view.SuggestionKeysForNode("accepted").Contains("@new:accepted"),"accepted object was omitted from reverse mapping");
        var end=new End{node="a",port="pa"};
        Check(new[]{"port-a","port-ref","edge-one","edge-two"}.All(view.SuggestionKeysForPort(end).Contains),"shared existing port lost participating suggestions");
        Check(view.Links.edges.Count==1&&new[]{"edge-one","edge-two"}.All(view.SuggestionKeysForEdge("e0").Contains),"matching existing edge was duplicated or omitted");
        Check(!view.displayRows.ContainsKey("a")&&!view.displayRows.ContainsKey("e0"),"formal objects were marked as editable virtual objects");
        foreach(var row in rows){
            var elements=view.ElementsForSuggestion(row.key).ToList();Check(elements.Count>0,"unlocated row "+row.key);
            foreach(var element in elements){
                var keys=element.kind=="node"?view.SuggestionKeysForNode(element.id):element.kind=="edge"?view.SuggestionKeysForEdge(element.id):view.SuggestionKeysForPort(new End{node=element.node,port=element.id});
                Check(keys.Contains(row.key),"asymmetric graph index for "+row.key);
            }
        }
        Check(view.Items["a"].Part.ports.Single(p=>p.id=="pa").sources.Count==1,"reference-only port imported unrelated source evidence");
        string after=Project.Json(new{parts=project.Order.Select(id=>project.Items[id].Part).ToList(),links=project.Links,layout=project.Layout});
        if(original!=after){File.WriteAllText(Path.Combine(output,"projection-before.json"),original);File.WriteAllText(Path.Combine(output,"projection-after.json"),after);}
        // JavaScriptSerializer may enumerate reflected properties in a different
        // order after deserializing a projection. Compare every data value and
        // preserve array order, while normalizing only JSON object key order.
        Check(Project.Json(SemanticReview.Canonical(Project.Decode<object>(original)))==Project.Json(SemanticReview.Canonical(Project.Decode<object>(after))),
            "projection mutated formal data (see projection-before.json and projection-after.json)");
        var replacement=EdgeRow("edge-replacement","port-a","port-b");replacement.replacesEdgeId="e0";
        var replacementView=project.CanvasModel("root",Project.Electric,new List<RefinementRow>(),rows.Take(7).Concat(new[]{replacement}).ToList());
        Check(replacementView.Links.edges.Count==2&&replacementView.IsReplacementTargetEdge("e0")&&replacementView.ReplacementKeysForEdge("e0").Contains(replacement.key),"explicit replacement hid or lost the old edge");
        Check(replacementView.ElementsForSuggestion(replacement.key).Count(e=>e.kind=="edge")==2,"replacement cannot locate both old and new relations");

        var shared=Mention("mention-shared","ISP");var first=Sketch("sketch-one",shared,Mention("mention-one","CNN"));var second=Sketch("sketch-two",shared,Mention("mention-two","编码器"));
        var sketches=project.CanvasModel("root","示意图",new List<RefinementRow>{first,second},null);
        string role=sketches.displayMentions.Single(p=>p.Value.id==shared.id).Key;
        Check(sketches.SuggestionKeysForNode(role).Count()==2&&sketches.Items[role].Part.ports.Count==2,"shared role does not map to both relations and distinct anchors");
        var changed=Project.Decode<RefinementRow>(Project.Json(first));changed.leftIdentityMode="mapped";changed.leftId="@id:a";
        var mapped=project.CanvasModel("root","示意图",new List<RefinementRow>{first,second},new List<RefinementRow>{changed});
        Check(mapped.Links.edges.Single(e=>e.id.EndsWith(":"+first.key,StringComparison.Ordinal)).from.node=="a","draft override or explicit role target was ignored");
        var newObject=new RefinementRow{key="@new:role",kind="object",parent="@module",name="另一 ISP",dimension="示意图",identityMode="new",resolvedId="new-role",evidence=Proof("new role")};
        changed.leftId=newObject.key;
        var mappedNew=project.CanvasModel("root","示意图",new List<RefinementRow>(),new List<RefinementRow>{newObject,changed});
        Check(mappedNew.Links.edges.Single(e=>e.dimension=="示意图").from.node=="new-role","role could not target a new object in the same draft");
        project.Links.identityHistory=new List<IdentityDecision>{new IdentityDecision{id="decision",mentionId=shared.id,status="已确认",targetId="a",sourceHash=shared.sourceHash}};
        changed.leftIdentityMode="independent";changed.leftId=null;
        var independent=project.CanvasModel("root","示意图",new List<RefinementRow>{first,second},new List<RefinementRow>{changed});
        Check(independent.Links.edges.Single(e=>e.id.EndsWith(":"+first.key,StringComparison.Ordinal)).from.node!="a"&&
            independent.Links.edges.Single(e=>e.id.EndsWith(":"+second.key,StringComparison.Ordinal)).from.node=="a","independent role reused an older mapping");
        Check(independent.independentRoles.Count==1,"independent role would display an older confirmed mapping");
        result=new{suggestions=rows.Count,existingEdges=view.Links.edges.Count,reverseIndex="symmetric",sharedRoles="covered",identity="explicit",formalMutation=false,rawSerializationChanged=original!=after};
        return view;
    }
    [STAThread]static int Main(string[] args){
        string report=Path.Combine(args[1],"canvas-workflow.json");
        try{
            Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
            var project=new Project(args[0]);Check(project.LinkDiagnostic==null,project.LinkDiagnostic);
            object projection;var view=CheckProjection(project,args[1],out projection);var interaction=TopologyCanvas.ProbeWorkflow(view,args[1]);
            File.WriteAllText(report,Project.Json(new{result="pass",projection,interaction}));return 0;
        }catch(Exception ex){File.WriteAllText(report,Project.Json(new{result="fail",error=ex.ToString()}));return 1;}
    }
}
