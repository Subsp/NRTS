using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using LayerDesk;

internal class IdentityProbe {
    static void Assert(bool truth,string message){if(!truth)throw new Exception(message);}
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
        for(int i=0;i<3;i++)p.DecideIdentity(rows[i].leftMention.id,"isp-c","已确认","文字引文与工程工位逐项核对");
        p.DecideIdentity(rows[3].leftMention.id,"isp-c","拒绝","同一页的第二个实例使用另一工位");
        p=new Project(root);view=View(p,"");
        Assert(view.Links.edges.Count(e=>e.from.node=="isp-c")==4,"three confirmed mentions do not share one instance");
        Assert(p.Decision(rows[3].leftMention.id).status=="拒绝"&&view.displayMentions.Values.Any(m=>m.id==rows[3].leftMention.id),"rejected alias");
        p.EditPart("isp-c","主图像处理器","",null,"物理设备");
        p=new Project(root);view=View(p,"");
        Assert(view.Items["isp-c"].Part.name=="主图像处理器"&&p.Links.layerSketches[0].left=="ISP"&&p.Items["isp-c"].Part.category=="物理设备","rename or category");
        p.DecideIdentity(rows[0].leftMention.id,null,"撤销","撤回对应");
        var fresh=new Project(root);
        Assert(fresh.Decision(rows[0].leftMention.id)==null&&fresh.Links.identityHistory.Count==5,"undo lost audit history");
        bool rejected=false;
        try{fresh.EditPart("station-b","工位 A","");}catch(InvalidDataException){rejected=true;}
        Assert(rejected,"duplicate rename");
        var a=new End{node="isp-a",port="port-isp-a"};var b=new End{node="isp-b",port="port-isp-b"};
        Assert(fresh.EndpointText(a).Contains("工位 A")&&fresh.EndpointText(b).Contains("工位 B")&&fresh.EndpointText(a)!=fresh.EndpointText(b),"endpoint paths");

        var candidate=new RefinementRow{kind="object",key="@new:one",parent="@module",name="CNN",dimension="示意图",evidence=rows[0].evidence};
        var plan=new RefinementPlan{refinementVersion=1,scope="root",layerVersion=1,dimension="示意图",definition=fresh.Registry.dimensions["示意图"],
            selectionRows=new List<RefinementRow>{candidate}};
        string id=fresh.CandidateObjectId("root",candidate);
        var preview=fresh.CanvasModel("root","示意图",new List<RefinementRow>(),plan.selectionRows);
        Assert(preview.Items.ContainsKey(id)&&!fresh.Items.ContainsKey(id),"preview changed formal graph");
        fresh.ApplyRefinement(plan,new[]{candidate.key});fresh=new Project(root);
        Assert(fresh.Items.ContainsKey(id)&&fresh.ApplyRefinement(plan,new[]{candidate.key})==0,"preview/commit ids or idempotence");
        var second=Project.Decode<RefinementRow>(Project.Json(candidate));second.key="@new:two";second.name="cnn";
        plan.selectionRows=new List<RefinementRow>{second};
        Assert(fresh.CheckSelection(plan,new[]{second.key}).ContainsKey(second.key),"silently reused same-name existing object");
        var alternate=fresh.CanvasModel("root","示意图",new List<RefinementRow>(),plan.selectionRows);
        Assert(alternate.Items.ContainsKey(fresh.CandidateObjectId("root",second))&&alternate.Items[id].Part.name=="CNN","preview silently reused label");
        Console.WriteLine("PASS C# identity history, rename, undo, scope, ports, proof union, preview/commit identity");
    }
}
