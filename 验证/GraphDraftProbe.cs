using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using LayerDesk;

// Compiled with the production sources. No substitute apply/identity implementation.
internal static class GraphDraftProbe {
    const string Text="ISP CNN 编码器 输出 输入 备用输出 接口 图像 流程概览 功能关联";
    static string work;
    static int assertions;
    static void Assert(bool value,string message){assertions++;if(!value)throw new Exception(message);}
    static void Reject(Action action,string fragment,string message){
        assertions++;try{action();}catch(Exception e){if(e.Message.Contains(fragment))return;throw new Exception(message+"; unexpected error: "+e.Message,e);}
        throw new Exception(message+"; no rejection");
    }
    static T Copy<T>(T value){return Project.Decode<T>(Project.Json(value));}
    static Project Fixture(string name,bool oldEdge=false){
        string root=Path.Combine(work,name);Directory.CreateDirectory(root);
        File.WriteAllText(Path.Combine(root,Project.ObjectFile),Project.Json(new Part{id="root",name="相机",ports=new List<Port>()}));
        foreach(string id in new[]{"isp","cnn","enc"}){
            string folder=Path.Combine(root,id);Directory.CreateDirectory(folder);
            var ports=id=="isp"?new List<Port>{new Port{id="out-1",name="输出",dimension="示意图",side="right",sources=new List<EvidenceSource>()},new Port{id="out-2",name="输出",dimension="示意图",side="right",sources=new List<EvidenceSource>()}}:
                new List<Port>{new Port{id=id=="cnn"?"in-1":"enc-in",name="输入",dimension="示意图",side="left",sources=new List<EvidenceSource>()}};
            File.WriteAllText(Path.Combine(folder,Project.ObjectFile),Project.Json(new Part{id=id,name=id=="isp"?"ISP":id=="cnn"?"CNN":"编码器",ports=ports}));
        }
        File.WriteAllText(Path.Combine(root,"source.txt"),Text,new UTF8Encoding(false));
        var edges=new List<Edge>();
        if(oldEdge){
            var a=new End{node="isp",port="out-1"};var b=new End{node="cnn",port="in-1"};
            edges.Add(new Edge{id="old-edge",name="功能关联",dimension="示意图",from=a,to=b,
                review=new EdgeReview{name="功能关联",dimension="示意图",from=a,to=b,relationType="功能关联",basis="功能说明",direction="单向",carrier="图像",pathKind="示意关联",variant="确定",condition="",via="",sources=new List<EvidenceSource>()}});
        }
        File.WriteAllText(Path.Combine(root,Project.LinksFile),Project.Json(new Relations{edges=edges,layerSketches=new List<RefinementRow>(),identityHistory=new List<IdentityDecision>()}));
        return new Project(root);
    }
    static List<RefinementProof> Proof(){return new List<RefinementProof>{new RefinementProof{owner="root",doc="source.txt",location="第1-1行",start=1,end=1,text=Text,sha256=Project.TextHash(Text)}};}
    static RefinementRow Obj(string key,string label){return new RefinementRow{key="@new:"+key,kind="object",parent="@module",name=label,dimension="示意图",evidence=Proof()};}
    static RefinementRow Port(string key,string owner,string label){return new RefinementRow{key=key,kind="port",owner=owner,name=label,dimension="示意图",side="left",evidence=Proof()};}
    static RefinementRow Edge(string key,string source,string target){return new RefinementRow{key=key,kind="edge",name="流程概览",dimension="示意图",source=source,target=target,
        relationType="流程概览",carrier="图像",basis="功能说明",direction="单向",pathKind="示意关联",variant="确定",condition="",via="",evidence=Proof()};}
    static RefinementPlan Plan(Project project,params RefinementRow[] rows){return new RefinementPlan{refinementVersion=1,layerVersion=1,scope="root",dimension="示意图",policyVersion="1.8",
        definition=project.Registry.dimensions["示意图"],selectionRows=rows.ToList()};}
    static string Archive(Project project,string name){string folder=Path.Combine(work,Path.GetFileName(project.Root)+"-"+name);Directory.CreateDirectory(folder);return Path.Combine(folder,"待语义复核.json");}
    static RefinementRow Row(GraphDraft draft,string key){return draft.Rows.Single(r=>r.key==key);}
    static Project Preview(GraphDraft draft){var p=new Project(draft.Origin.Root);return p.CanvasModel("root","示意图",p.Links.layerSketches,draft.ProjectionRows,null);}
    static void IdentityAndState(){
        var p=Fixture("identity");var plan=Plan(p,Obj("isp","ISP"),Port("output","@new:isp","输出"),Port("input","@id:cnn","输入"),Edge("flow","output","input"),Obj("separate","接口"));
        string original=Project.Json(plan),archive=Archive(p,"draft");
        LayerReview.Decide(LayerReview.StatePath(archive),new[]{"flow"},"采纳","legacy fixture history");
        var d=new GraphDraft(p,plan,archive);
        Assert(d.ConfirmedKeys.Count==0&&!d.IsApplied("flow"),"old accepted history became a new confirmation");
        Assert(Row(d,"@new:isp").identityMode=="unresolved"&&Row(d,"input").identityMode=="unresolved","same-label identities were inferred");
        Reject(()=>d.Confirm("flow"),"确认","unresolved identity was confirmable");
        d.PickObject("@new:isp","isp");
        Assert(Row(d,"output").identityMode=="unresolved","object mapping silently picked a same-name port");
        d.PickPort("output","out-2");d.PickPort("input","in-1");
        var view=Preview(d);var drawn=view.ElementsForSuggestion("flow").Single(e=>e.kind=="edge");var line=view.Links.edges.Single(e=>e.id==drawn.id);
        Assert(line.from.node=="isp"&&line.from.port=="out-2"&&line.to.node=="cnn"&&line.to.port=="in-1","preview ignored explicit identity");
        var group=d.DependencyClosure("flow");Assert(group.Count==4&&group.Contains("@new:isp"),"dependency group did not contain the object and ports");
        d.Confirm("flow");d.Confirm("@new:separate");
        Assert(d.ConfirmedKeys.Count==5&&d.Actions.Last().action=="confirm"&&d.Plan.approvals["flow"].actionId!=null,"structured confirmation was not saved");
        d.PickPort("output","out-1");
        Assert(d.State("flow")==GraphDraft.Recheck&&d.State("output")==GraphDraft.Recheck&&d.State("@new:separate")==GraphDraft.Confirmed,"invalidation affected the wrong dependency set");
        d.Undo();Assert(Row(d,"output").resolvedId=="out-2"&&d.State("flow")==GraphDraft.Confirmed,"undo did not restore the reviewed endpoint");
        SemanticReview.Require(d.Plan,Row(d,"flow"));
        Assert(Project.Json(plan)==original&&Project.Json(d.OriginalPlan)==original,"editing modified the input plan");
        var reopened=new GraphDraft(new Project(p.Root),plan,archive);
        Assert(reopened.ConfirmedKeys.Count==5&&Row(reopened,"output").resolvedId=="out-2","working draft did not survive reopening");
        reopened.Exclude("output");Assert(reopened.State("flow")==GraphDraft.Excluded&&reopened.State("input")==GraphDraft.Confirmed,"exclusion closure was incorrect");
        reopened.Restore("flow");Assert(reopened.State("flow")==GraphDraft.Pending&&reopened.State("output")==GraphDraft.Pending,"restore silently reconfirmed a dependency");
        reopened.Undo();reopened.Undo();Assert(reopened.State("flow")==GraphDraft.Confirmed,"group undo lost prior confirmation");
        var result=reopened.Apply();var actual=new Project(p.Root);string edgeId=result.Single(r=>r.key=="flow").modelId;
        Assert(actual.Links.edges.Single(e=>e.id==edgeId).from.port=="out-2"&&actual.Items.Values.Count(i=>i.Part.name=="ISP")==1,"apply disagreed with the identity preview");
        Assert(reopened.IsApplied("flow")&&!reopened.VisibleRows.Any(r=>r.key=="flow")&&!String.IsNullOrEmpty(reopened.LastVersionId),"applied state/version was missing");
        Console.WriteLine("PASS explicit identity, dependency states, structured confirmation, undo, reopen and apply");
    }
    static void IndependentNames(){
        var p=Fixture("independent");var plan=Plan(p,Obj("isp","ISP"));var d=new GraphDraft(p,plan,Archive(p,"draft"));
        d.PickObject("@new:isp",null);string id=Row(d,"@new:isp").resolvedId;
        Assert(id!="isp"&&Preview(d).Items.ContainsKey(id),"independent preview collapsed into the same-name object");
        d.Confirm("@new:isp");var applied=d.Apply();var fresh=new Project(p.Root);
        Assert(applied[0].modelId==id&&fresh.Items[id].Part.name=="ISP"&&fresh.Items.Values.Count(i=>i.Part.name=="ISP")==2,"same-model independent instances could not be created");
        Assert(fresh.Items[id].Dir!=fresh.Items["isp"].Dir,"display label was used as storage identity");
        Console.WriteLine("PASS independent same-name instances preserve separate stable IDs");
    }
    static void ReconnectOnlyChosenEdge(){
        var p=Fixture("reconnect");var plan=Plan(p,Port("a","@id:isp","输出"),Port("b","@id:cnn","输入"),Edge("first","a","b"),Port("later","@id:enc","备用输出"),Edge("second","a","b"));
        var d=new GraphDraft(p,plan,Archive(p,"draft"));
        d.ReconnectToPort("first",true,"later");d.Plan.Index();
        Assert(d.Rows.IndexOf(Row(d,"later"))<d.Rows.IndexOf(Row(d,"first")),"candidate endpoint was not ordered before its dependent edge");
        Assert(Row(d,"second").source=="a"&&Row(d,"a").owner=="@id:isp","rewiring changed a shared original port or another edge");
        d.Reconnect("first",true,"isp","out-2");d.Reconnect("first",false,"enc","enc-in");d.Reconnect("first",true,"isp","out-1");
        Assert(d.Rows.Count(r=>r.referenceOnly)==2&&d.Rows.Where(r=>r.referenceOnly).All(r=>r.evidence.Count==0),"unused endpoint references or invented port proof remained");
        d.Confirm("first");var results=d.Apply();var fresh=new Project(p.Root);var edge=fresh.Links.edges.Single(e=>e.id==results.Single(r=>r.key=="first").modelId);
        Assert(edge.from.node=="isp"&&edge.from.port=="out-1"&&edge.to.node=="enc"&&edge.to.port=="enc-in","reconnected endpoint did not apply");
        Assert(fresh.Items["isp"].Part.ports.Single(x=>x.id=="out-1").sources.Count==0&&fresh.Items["enc"].Part.ports[0].sources.Count==0,"edge proof was attributed to a manually chosen existing port");
        Assert(!d.IsApplied("second")&&Row(d,"second").source=="a","unchosen relation was applied");
        Console.WriteLine("PASS isolated rewiring, candidate endpoints and reference-only proof boundaries");
    }
    static void SourceInvalidation(){
        var p=Fixture("source-change");var plan=Plan(p,Obj("new","接口"));var d=new GraphDraft(p,plan,Archive(p,"draft"));d.Confirm("@new:new");
        var edit=p.BeginSourceEdit("root","source.txt");File.WriteAllText(edit.workPath,Text+" 新修订",new UTF8Encoding(false));p.RegisterSourceEdit(edit);
        string proofBefore=Project.Json(Row(d,"@new:new").evidence);d.InvalidateSource("root","source.txt");
        Assert(d.State("@new:new")==GraphDraft.Recheck&&d.ConfirmedKeys.Count==0&&Project.Json(Row(d,"@new:new").evidence)==proofBefore,"source invalidation changed the old locator or kept confirmation");
        Reject(()=>d.Confirm("@new:new"),"内容与生成建议时不同","old proof was reconfirmed against a new selected source revision");
        d.Undo();Reject(()=>d.Apply(),"内容与生成建议时不同","undo bypassed the current-source fingerprint gate");
        Assert(!new Project(p.Root).Items.Values.Any(i=>i.Part.name=="接口"),"source conflict left a partial object");
        Console.WriteLine("PASS new source revision invalidates confirmation and rejects old proof after undo");
    }
    static void IncrementalProjection(){
        var p=Fixture("incremental");var plan=Plan(p,Obj("new","接口"),Port("a","@new:new","输出"),Port("b","@id:cnn","输入"),Edge("later-edge","a","b"));
        var d=new GraphDraft(p,plan,Archive(p,"draft"));d.Confirm("@new:new");d.Apply();string objectVersion=d.LastVersionId;
        Assert(d.IsApplied("@new:new")&&d.ProjectionRows.Single(r=>r.key=="@new:new").projectionReference,"applied object is not retained as a projection reference");
        d.PickPort("b","in-1");var view=Preview(d);
        Assert(view.ElementsForSuggestion("later-edge").Any(e=>e.kind=="edge"),"pending edge disappeared after its object was applied");
        Assert(!view.ElementsForSuggestion("@new:new").Any(),"applied object dependency is still presented as a suggestion");
        d.Confirm("later-edge");d.Apply();string edgeVersion=d.LastVersionId;
        Assert(edgeVersion!=objectVersion,"separate graph applications were not versioned separately");
        new Project(p.Root).UndoLastTopologyApplication(edgeVersion);d.OnTopologyUndone(edgeVersion);
        Assert(d.IsApplied("@new:new")&&!d.IsApplied("later-edge")&&Preview(d).ElementsForSuggestion("later-edge").Any(e=>e.kind=="edge"),"undoing the second group lost the first applied object or pending edge");
        Console.WriteLine("PASS incremental application keeps projection dependencies and version ownership");
    }
    static void AliasedSourceInvalidation(){
        var p=Fixture("alias-source-change");const string aliasText=Text+" 控制器 R1";
        string aliasPath=Path.Combine(p.Root,"alias.txt");File.WriteAllText(aliasPath,aliasText,new UTF8Encoding(false));File.WriteAllText(Path.Combine(p.Root,"other.txt"),Text,new UTF8Encoding(false));p=new Project(p.Root);
        var direct=Obj("direct","接口");direct.evidence[0].doc="alias.txt";direct.evidence[0].documentId=p.DocumentId("root","alias.txt");direct.evidence[0].sha256=Project.TextHash(aliasText);
        var scoped=Obj("scoped","控制器");scoped.evidence[0].doc="other.txt";
        scoped.evidence[0].versionScope=new RevisionScope{owner="root",file="alias.txt",start=1,end=1,location="第1-1行",component="控制器",revision="R1",excerpt="控制器 R1",sha256=Project.TextHash(aliasText)};
        var plan=Plan(p,direct,scoped);var d=new GraphDraft(p,plan,Archive(p,"draft"));d.Confirm(new[]{direct.key,scoped.key});
        p.RegisterSourceReplacement("root","source.txt",aliasPath);p=new Project(p.Root);
        var edit=p.BeginSourceEdit("root","source.txt");File.WriteAllText(edit.workPath,aliasText+" 新修订",new UTF8Encoding(false));p.RegisterSourceEdit(edit);
        string proofBefore=Project.Json(d.Rows.Select(r=>r.evidence).ToList());var affected=d.InvalidateSource("root","source.txt");
        Assert(affected.Contains(direct.key)&&affected.Contains(scoped.key)&&d.ConfirmedKeys.Count==0&&d.State(direct.key)==GraphDraft.Recheck&&d.State(scoped.key)==GraphDraft.Recheck,"current family revision did not invalidate old alias or version-scope evidence");
        Assert(Project.Json(d.Rows.Select(r=>r.evidence).ToList())==proofBefore,"alias invalidation silently rewrote historical source locations");
        Reject(()=>d.Confirm(direct.key),"来源文件","old alias evidence was silently accepted as the new family revision");
        Console.WriteLine("PASS source-family aliases invalidate both explicit document IDs and inferred version-scope IDs");
    }
    static void MissingDependenciesNeverReappear(){
        var p=Fixture("missing-object");var plan=Plan(p,Obj("new","接口"),Port("a","@new:new","输出"),Port("b","@id:cnn","输入"),Edge("dependent","a","b"));
        var d=new GraphDraft(p,plan,Archive(p,"draft"));d.PickPort("b","in-1");d.Confirm("@new:new");d.Apply();d.Confirm("dependent");
        string objectId=Row(d,"@new:new").resolvedId,folder=new Project(p.Root).Items[objectId].Dir;Directory.Delete(folder,true);
        Reject(()=>d.Apply(),"依赖已被删除或修改","apply silently recreated a deleted applied object");
        Assert(!Directory.Exists(folder)&&d.State("@new:new")==GraphDraft.Recheck&&!d.IsApplied("@new:new")&&d.State("dependent")==GraphDraft.Recheck,"missing applied object was not reopened for explicit review");

        p=Fixture("missing-port");plan=Plan(p,Port("a","@id:isp","接口"),Port("b","@id:cnn","输入"),Edge("dependent","a","b"));d=new GraphDraft(p,plan,Archive(p,"draft"));
        d.PickPort("b","in-1");d.Confirm("a");d.Apply();d.Confirm("dependent");string portId=Row(d,"a").resolvedId;
        var fresh=new Project(p.Root);var item=fresh.Items["isp"];item.Part.ports.RemoveAll(port=>port.id==portId);File.WriteAllText(Path.Combine(item.Dir,Project.ObjectFile),Project.Json(item.Part));
        Reject(()=>d.Apply(),"依赖已被删除或修改","apply silently recreated a deleted applied port");
        Assert(!new Project(p.Root).Items["isp"].Part.ports.Any(port=>port.id==portId)&&d.State("a")==GraphDraft.Recheck&&!d.IsApplied("a"),"missing applied port was not reopened for explicit review");

        p=Fixture("deleted-edge-history");plan=Plan(p,Port("a","@id:isp","输出"),Port("b","@id:cnn","输入"),Edge("old","a","b"),Edge("pending","a","b"));d=new GraphDraft(p,plan,Archive(p,"draft"));
        d.Reconnect("old",true,"isp","out-1");d.Reconnect("old",false,"cnn","in-1");d.Confirm("old");d.Apply();
        fresh=new Project(p.Root);fresh.SaveEdges(new Edge[0]);d.PickPort("a","out-2");d.PickPort("b","in-1");d.Confirm("pending");d.Apply();fresh=new Project(p.Root);
        Assert(fresh.Links.edges.Count==1&&fresh.Links.edges[0].from.port=="out-2"&&d.IsApplied("old"),"a manually deleted completed relation was automatically restored");
        Console.WriteLine("PASS missing applied dependencies require new review; deleted completed edges stay deleted");
    }
    static void ReplacementAndVersionUndo(){
        var p=Fixture("replacement",true);var plan=Plan(p,Port("a","@id:isp","输出"),Port("b","@id:cnn","输入"),Edge("replace","a","b"));string archive=Archive(p,"draft");
        var d=new GraphDraft(p,plan,archive);d.Reconnect("replace",true,"isp","out-1");d.Reconnect("replace",false,"cnn","in-1");d.ReplaceExisting("replace","old-edge");
        var view=Preview(d);Assert(view.Links.edges.Any(e=>e.id=="old-edge")&&view.IsReplacementTargetEdge("old-edge")&&view.ElementsForSuggestion("replace").Any(e=>e.kind=="edge"&&e.id!="old-edge"),"replacement preview hid the old relation");
        d.Confirm("replace");var result=d.Apply();string version=d.LastVersionId;var current=new Project(p.Root);
        Assert(current.Links.edges.Count==1&&current.Links.edges[0].id!="old-edge"&&current.Links.edges[0].id==result.Single(r=>r.key=="replace").modelId,"replacement did not atomically remove exactly the old relation");
        current.UndoLastTopologyApplication(version);d.OnTopologyUndone(version);
        Assert(new Project(p.Root).Links.edges.Single().id=="old-edge"&&!d.IsApplied("replace")&&d.State("replace")==GraphDraft.Recheck,"version undo did not restore topology and unapply the draft");
        var reopened=new GraphDraft(new Project(p.Root),plan,archive);Assert(!reopened.IsApplied("replace"),"reopened draft trusted a rolled-back application");

        p=Fixture("replacement-concurrency",true);plan=Plan(p,Port("a","@id:isp","输出"),Port("b","@id:cnn","输入"),Edge("replace","a","b"));d=new GraphDraft(p,plan,Archive(p,"draft"));
        d.Reconnect("replace",true,"isp","out-1");d.Reconnect("replace",false,"cnn","in-1");d.ReplaceExisting("replace","old-edge");d.Confirm("replace");
        var raw=Project.Decode<Dictionary<string,object>>(p.LinkText);var records=((System.Collections.IEnumerable)raw["edges"]).Cast<Dictionary<string,object>>().ToList();records[0]["externalNote"]="changed after confirmation";raw["edges"]=records;p.SetLinks(Project.Json(raw));
        Reject(()=>d.Apply(),"旧连线已被修改","replacement overwrote a changed old relation");
        Assert(new Project(p.Root).Links.edges.Single().id=="old-edge","failed replacement partially deleted the old relation");
        Console.WriteLine("PASS explicit replacement fingerprint, atomic application and complete topology undo");
    }
    static Mention Mention(Project p,string label){var m=new Mention{label=label,owner="root",file="source.txt",documentId=p.DocumentId("root","source.txt"),location="第1-1行",anchor=label,contextId="",category="功能角色",sourceHash=Project.TextHash(Text)};m.id=m.Key();return m;}
    static RefinementRow Sketch(Project p,string key,string right){return new RefinementRow{key=key,kind="sketch",scope="root",dimension="示意图",name="流程概览",direction="单向",condition="",left="ISP",right=right,leftMention=Mention(p,"ISP"),rightMention=Mention(p,right),evidence=Proof()};}
    static void SketchDecisionsStayLocal(){
        var p=Fixture("sketch");var old=Sketch(p,"old-sketch","CNN");
        var raw=new Relations{edges=new List<Edge>(),layerSketches=new List<RefinementRow>{old},identityHistory=new List<IdentityDecision>()};p.SetLinks(Project.Json(raw));
        p.DecideIdentity(old.leftMention.id,"isp","已确认","fixture: previously checked source mention");p=new Project(p.Root);
        var before=p.CanvasModel("root","示意图",p.Links.layerSketches,null,null);string oldNode=before.ElementsForSuggestion("old-sketch").First(e=>e.kind=="edge").id;
        Assert(before.Links.edges.Single(e=>e.id==oldNode).from.node=="isp","old mapping fixture is invalid");
        var plan=Plan(p,Sketch(p,"new-one","编码器"),Sketch(p,"new-two","CNN"));var d=new GraphDraft(p,plan,Archive(p,"draft"));
        d.ResolveRole("new-one",true,"enc");Assert(Row(d,"new-two").leftId=="@id:enc"&&d.ConfirmedKeys.Count==0,"mapping a shared mention confirmed its relations");
        d.Confirm("new-one");Assert(d.ConfirmedKeys.SequenceEqual(new[]{"new-one"}),"confirming one relation accepted another same-mention relation");
        d.Apply();var fresh=new Project(p.Root);var saved=fresh.Links.layerSketches.Single(r=>r.key=="new-one");var after=fresh.CanvasModel("root","示意图",fresh.Links.layerSketches,null,null);
        string oldEdge=after.ElementsForSuggestion("old-sketch").First(e=>e.kind=="edge").id;string newEdge=after.ElementsForSuggestion("new-one").First(e=>e.kind=="edge").id;
        Assert(saved.leftIdentityMode=="mapped"&&saved.leftId=="@id:enc"&&after.Links.edges.Single(e=>e.id==newEdge).from.node=="enc","saved sketch did not retain its explicit mapping");
        Assert(after.Links.edges.Single(e=>e.id==oldEdge).from.node=="isp"&&fresh.Decision(old.leftMention.id).targetId=="isp","adopting a suggestion silently retargeted an unselected old relation");
        Reject(()=>fresh.DecideIdentity(old.leftMention.id,"cnn","已确认","fixture"),"按关系保存","global identity dialog pretended to change explicit row endpoints");
        Console.WriteLine("PASS per-row sketch mapping without unselected historical endpoint changes");
    }
    static void VisualGate(){
        var p=Fixture("visual");string image=Path.Combine(p.Root,"图.png");using(var bitmap=new Bitmap(12,12))bitmap.Save(image,System.Drawing.Imaging.ImageFormat.Png);
        string hash;using(var file=File.OpenRead(image))hash=SourceDocument.Hash(file);
        var proof=new RefinementProof{owner="root",doc="图.png",sourceId="T1",read_id="R1",start=1,end=1,location="第1页",sha256=hash,needsVisualReview=true,observation="图中标注接口",region=new[]{0,0,1000,1000}};
        var row=Obj("visual","接口");row.evidence=new List<RefinementProof>{proof};var plan=Plan(p,row);string archive=Archive(p,"draft");plan.archiveFolder=Path.GetDirectoryName(archive);
        var d=new GraphDraft(p,plan,archive);Reject(()=>d.Confirm(row.key,false),"图面证据","visual evidence was confirmed without a checkbox");
        Reject(()=>d.Confirm(row.key,true),"来源清单","visual checkbox bypassed the original reading event");
        File.WriteAllText(Path.Combine(plan.archiveFolder,"来源清单.json"),Project.Json(new {documents=new[]{new {id="T1",owner="root",file="图.png"}}}));
        File.WriteAllText(Path.Combine(plan.archiveFolder,"阅读记录.jsonl"),Project.Json(new {read_id="R1",doc="T1",tool="view_page",sha256=hash,start=1,end=1,region=new[]{0,0,1000,1000}}).Replace("\r","").Replace("\n",""));
        d.Confirm(row.key,true);Assert(d.Plan.approvals[row.key].visualChecked&&d.Plan.approvals[row.key].action=="graph-confirm","visual confirmation lost its structured decision");
        Console.WriteLine("PASS visual checkbox and reading-event gates remain independent");
    }
    static void CompletedApplicationSurvivesReviewFailure(){
        var p=Fixture("review-save-failure");var plan=Plan(p,Obj("new","接口"));string archive=Archive(p,"draft");
        Directory.CreateDirectory(LayerReview.StatePath(archive));
        var d=new GraphDraft(p,plan,archive);d.Confirm("@new:new");var result=d.Apply();
        Assert(result.Any(r=>!String.IsNullOrEmpty(r.warning))&&d.IsApplied("@new:new")&&!String.IsNullOrEmpty(d.LastVersionId),"review-file failure was reported as an unapplied topology");
        Assert(new Project(p.Root).Items.ContainsKey(Row(d,"@new:new").resolvedId),"successful model apply was lost after review-save failure");

        p=Fixture("working-save-failure");plan=Plan(p,Obj("new","接口"));archive=Archive(p,"draft");d=new GraphDraft(p,plan,archive);d.Confirm("@new:new");
        string working=d.WorkingFile,before=File.ReadAllText(working),signal=Path.Combine(work,"working-save-barrier");FileStream hold=null;
        Environment.SetEnvironmentVariable("NRTS_TEST_BARRIER",signal);Environment.SetEnvironmentVariable("NRTS_TEST_STEP","version-index-written");
        var locker=Task.Run(()=>{
            var deadline=DateTime.UtcNow.AddSeconds(25);
            while(!File.Exists(signal)){if(DateTime.UtcNow>deadline)throw new Exception("version commit barrier was not reached");Thread.Sleep(10);}
            before=File.ReadAllText(working);
            // Hold the old working state open without delete sharing only after the
            // topology transaction has committed its version index.
            hold=new FileStream(working,FileMode.Open,FileAccess.Read,FileShare.Read);File.WriteAllText(signal+".release","");
        });
        try{result=d.Apply();locker.Wait();}
        finally{Environment.SetEnvironmentVariable("NRTS_TEST_BARRIER",null);Environment.SetEnvironmentVariable("NRTS_TEST_STEP",null);if(hold!=null)hold.Dispose();}
        Assert(result.Any(r=>(r.warning??"").Contains("图上建议状态未能保存"))&&File.ReadAllText(working)==before&&d.IsApplied("@new:new"),"working-state failure lost the successful result or changed the locked state");
        var reopened=new GraphDraft(new Project(p.Root),plan,archive);
        Assert(reopened.IsApplied("@new:new")&&reopened.ConfirmedKeys.Count==0,"completion receipt did not recover the durable application");
        Reject(()=>reopened.Apply(),"请先在主拓扑确认","reopening a stale working state repeated a completed application");
        Assert(new Project(p.Root).Items.Values.Count(i=>i.Part.name=="接口")==1,"recovery duplicated an applied object");
        Console.WriteLine("PASS completed application warnings and durable receipt recovery after a real file-share failure");
    }
    static void Main(string[] args){
        Console.OutputEncoding=new UTF8Encoding(false);work=Path.GetFullPath(args[0]);Directory.CreateDirectory(work);
        IdentityAndState();IndependentNames();ReconnectOnlyChosenEdge();SourceInvalidation();AliasedSourceInvalidation();IncrementalProjection();MissingDependenciesNeverReappear();ReplacementAndVersionUndo();SketchDecisionsStayLocal();VisualGate();CompletedApplicationSurvivesReviewFailure();
        Console.WriteLine("PASS GraphDraft: "+assertions+" assertions against production code");
    }
}
