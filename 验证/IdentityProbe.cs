using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using LayerDesk;

internal class IdentityProbe {
    static void Assert(bool truth,string message){if(!truth)throw new Exception(message);}
    static void Denied(Action action){
        try{action();}
        catch(KnowledgeError error){Assert(error.Code=="project.unmanaged_read_only",error.Message);return;}
        throw new Exception("Legacy identity edit was written");
    }
    static void SaveHistoryFixture(Project p,params IdentityDecision[] decisions){
        var raw=Project.Decode<Dictionary<string,object>>(p.LinkText);
        raw["identityHistory"]=(p.Links.identityHistory??new List<IdentityDecision>()).Concat(decisions).ToArray();
        File.WriteAllText(Path.Combine(p.Root,Project.LinksFile),Project.Json(raw));
    }
    static Project View(Project p,string context){return p.CanvasModel("root","示意图",p.Links.layerSketches,null,context);}
    static void Main(string[] args){
        string root=args[0];var p=new Project(root);
        Assert(p.LinkDiagnostic==null,p.LinkDiagnostic);
        var rows=p.Links.layerSketches;var view=View(p,"");
        Assert(view.Links.edges.Count==5&&View(p,"回放").Links.edges.Count==6,"scenario partition");
        Assert(!view.Links.edges.Any(e=>e.from.node=="isp-c"),"agent mapping was taken as confirmed");
        var unconfirmed=view.Items.Single(i=>view.displayMentions.ContainsKey(i.Key)&&view.displayMentions[i.Key].id==rows[0].leftMention.id);
        Assert(unconfirmed.Value.Part.ports.Count==2&&unconfirmed.Value.Part.ports.Select(x=>x.id).Distinct().Count()==2,"unrelated conceptual anchors merged");
        Assert(unconfirmed.Value.Part.literature.Count==2&&view.participatingRows[unconfirmed.Key].Count==2,"first proof only");
        var reversed=p.CanvasModel("root","示意图",rows.AsEnumerable().Reverse().ToList(),null,"");
        Assert(Project.Json(unconfirmed.Value.Part.literature)==Project.Json(reversed.Items[unconfirmed.Key].Part.literature),"evidence order affects role");
        string initial=p.AgentRevision();
        Denied(()=>p.DecideIdentity(rows[0].leftMention.id,"isp-c","已确认","文字引文与工程工位逐项核对"));
        Assert(p.AgentRevision()==initial&&new Project(root).AgentRevision()==initial,"Denied mapping changed project.");
        var decisions=Enumerable.Range(0,4).Select(i=>new IdentityDecision{id="fixture-"+i,mentionId=rows[i].leftMention.id,
            sourceHash=rows[i].leftMention.sourceHash,targetId="isp-c",status=i<3?"已确认":"拒绝",basis="Historical fixture",
            utc=DateTime.UtcNow.ToString("o")}).ToArray();
        SaveHistoryFixture(p,decisions);
        p=new Project(root);view=View(p,"");
        Assert(view.Links.edges.Count(e=>e.from.node=="isp-c")==4,"three confirmed mentions do not share one instance");
        Assert(p.Decision(rows[3].leftMention.id).status=="拒绝"&&view.displayMentions.Values.Any(m=>m.id==rows[3].leftMention.id),"rejected alias");
        Denied(()=>p.EditPart("isp-c","主图像处理器","",null,"物理设备"));
        var raw=Project.Decode<Dictionary<string,object>>(p.Items["isp-c"].Original);
        raw["name"]="主图像处理器";raw["category"]="物理设备";
        File.WriteAllText(Path.Combine(p.Items["isp-c"].Dir,Project.ObjectFile),Project.Json(raw));
        p=new Project(root);view=View(p,"");
        Assert(view.Items["isp-c"].Part.name=="主图像处理器"&&p.Links.layerSketches[0].left=="ISP"&&p.Items["isp-c"].Part.category=="物理设备","rename or category");
        Denied(()=>p.DecideIdentity(rows[0].leftMention.id,null,"撤销","撤回对应"));
        SaveHistoryFixture(p,new IdentityDecision{id="fixture-undo",mentionId=decisions[0].mentionId,
            sourceHash=decisions[0].sourceHash,status="撤销",basis="Historical undo fixture",utc=DateTime.UtcNow.ToString("o"),
            undoOf=decisions[0].id});
        var fresh=new Project(root);
        Assert(fresh.Decision(rows[0].leftMention.id)==null&&fresh.Links.identityHistory.Count==5,"undo lost audit history");
        Denied(()=>fresh.EditPart("station-b","工位 A",""));
        Assert(new Project(root).Items["station-b"].Part.name=="工位 B","denied rename changed object");
        var a=new End{node="isp-a",port="port-isp-a"};var b=new End{node="isp-b",port="port-isp-b"};
        Assert(fresh.EndpointText(a).Contains("工位 A")&&fresh.EndpointText(b).Contains("工位 B")&&fresh.EndpointText(a)!=fresh.EndpointText(b),"endpoint paths");

        var candidate=new RefinementRow{kind="object",key="@new:one",parent="@module",name="CNN",dimension="示意图",evidence=rows[0].evidence};
        var plan=new RefinementPlan{refinementVersion=1,scope="root",layerVersion=1,dimension="示意图",definition=fresh.Registry.dimensions["示意图"],
            selectionRows=new List<RefinementRow>{candidate}};
        string id=fresh.CandidateObjectId("root",candidate);
        var preview=fresh.CanvasModel("root","示意图",new List<RefinementRow>(),plan.selectionRows);
        Assert(preview.Items.ContainsKey(id)&&!fresh.Items.ContainsKey(id),"preview changed formal graph");
        Assert(fresh.CheckSelection(plan,new[]{candidate.key}).Count==0,"valid preview");
        Denied(()=>fresh.ApplyRefinement(plan,new[]{candidate.key}));
        Assert(!new Project(root).Items.ContainsKey(id),"legacy refinement wrote a child");
        string fixture=Project.ObjectDirectory(root,candidate.name);Directory.CreateDirectory(fixture);
        File.WriteAllText(Path.Combine(fixture,Project.ObjectFile),Project.Json(new Part{id=id,name=candidate.name}));
        fresh=new Project(root);
        Assert(fresh.Items.ContainsKey(id),"historical candidate object identity not read");
        var second=Project.Decode<RefinementRow>(Project.Json(candidate));second.key="@new:two";second.name="cnn";
        plan.selectionRows=new List<RefinementRow>{second};
        Assert(fresh.CheckSelection(plan,new[]{second.key}).ContainsKey(second.key),"silently reused same-name existing object");
        var alternate=fresh.CanvasModel("root","示意图",new List<RefinementRow>(),plan.selectionRows);
        Assert(alternate.Items.ContainsKey(fresh.CandidateObjectId("root",second))&&alternate.Items[id].Part.name=="CNN","preview silently reused label");
        Console.WriteLine("PASS C# identity history, rename, undo, scope, ports, proof union, historical identity, preview and write denial");
    }
}
