using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using LayerDesk;

namespace NrtsStorageProbe {
public static class Program {
    static void Require(bool ok,string message){if(!ok)throw new InvalidOperationException(message);}
    static void Populate(string root){
        Directory.CreateDirectory(root);
        foreach(var id in new[]{"root","src","dst"}){
            string dir=id=="root"?root:Path.Combine(root,id);Directory.CreateDirectory(dir);
            File.WriteAllText(Path.Combine(dir,Project.ObjectFile),Project.Json(new Part{id=id,name=id,ports=new List<Port>()}));
        }
        File.WriteAllText(Path.Combine(root,Project.LinksFile),"{\"edges\":[]}");
        File.WriteAllText(Path.Combine(root,"src","source.txt"),"left right\n");
        File.WriteAllText(Path.Combine(root,"reference.txt"),"ModuleOne ModuleTwo left right");
        var p=new Project(root);
        var citation=new EvidenceSource{owner="src",file="source.txt",location="第1-1行",excerpt="left right",sha256=Project.TextHash("left right\n")};
        var raw=p.Items["root"].Part;raw.literature=new List<EvidenceSource>{citation};
        File.WriteAllText(Path.Combine(root,Project.ObjectFile),Project.Json(raw));
        File.WriteAllText(Path.Combine(root,Project.DimensionFile),Project.Json(p.Registry));
    }
    static void Apply(Project p){
        const string text="ModuleOne ModuleTwo left right";
        var proof=new RefinementProof{owner="root",doc="reference.txt",location="第1-1行",text=text,start=1,end=1,sha256=Project.TextHash(text)};
        var evidence=new List<RefinementProof>{proof};
        var rows=new List<RefinementRow>();
        foreach(var name in new[]{"ModuleOne","ModuleTwo"})rows.Add(new RefinementRow{kind="object",key="@new:"+name,parent="@module",name=name,evidence=evidence});
        var sketch=new RefinementRow{kind="sketch",scope="root",key="sketch-flow",name="流程概览",dimension="示意图",left="left",right="right",direction="单向",evidence=evidence};
        rows.Add(sketch);
        var plan=new RefinementPlan{refinementVersion=1,layerVersion=1,policyVersion="1.5",scope="root",dimension="示意图",definition=p.Registry.dimensions["示意图"],selectionRows=rows};
        // This fixed synthetic statement was checked above; exercise persistence after the human gate.
        plan.approvals[sketch.key]=new SemanticDecision{verdict="支持",reason="fixture: source contains both named endpoints",fingerprint=SemanticReview.Fingerprint(plan,sketch)};
        p.ApplyRefinement(plan,rows.Select(r=>r.key));
    }
    public static int Main(string[] args){
        Console.OutputEncoding=new UTF8Encoding(false);
        try{
            string op=args[0],root=Path.GetFullPath(args[1]);
            if(op=="init"){Populate(root);return 0;}
            if(op=="recover-conflict"){
                try{new Project(root);}catch(KnowledgeError e){Require(e.Code=="managed.recovery_required"&&e.Field.EndsWith(".nrts-transaction.json"),
                    "Missing recovery manifest diagnostic");return 0;}
                throw new Exception("External edit was not protected");
            }
            var p=new Project(root);
            if(op=="apply")Apply(p);
            if(op=="move")p.MoveDocument("src",Path.Combine(root,"src","source.txt"),"dst",Path.Combine(root,"dst"));
            if(op=="rule"){
                var d=Project.Decode<DimensionDefinition>(Project.Json(p.Registry.dimensions["示意图"]));d.question="reviewed question";p.SaveDimension("示意图",d);
            }
            if(op=="relocate-object"){
                p.Move("src","dst");
            }
            if(op=="reopen")Require(p.LinkDiagnostic==null,p.LinkDiagnostic);
            if(op=="quarantine"){
                Require(p.LinkDiagnostic!=null&&p.LinkDiagnostic.Contains("layerSketches[0]"),"Missing JSON path in quarantine");
                try{p.SaveEdges(new Edge[0]);throw new Exception("Discarded quarantined record");}catch(InvalidDataException){}
                try{p.SetLinks("{\"edges\":[]}");throw new Exception("Legacy repair wrote the graph");}
                catch(KnowledgeError e){Require(e.Code=="project.unmanaged_read_only","Missing unregistered write denial");}
            }
            if(op=="views"||op=="historical-views"){
                p.Layout.positions["root/src"]=new[]{10,20};
                p.Layout.View("机械","root","left",true).positions["root/src"]=new[]{30,40};
                p.Layout.View("数据流","root","left",true).positions["root/src"]=new[]{50,60};
                p.Layout.View("机械","root","right",true).positions["root/src"]=new[]{70,80};
                if(op=="views")p.SaveLayout();
                File.WriteAllText(Path.Combine(root,Project.LayoutFile),Project.Json(p.Layout));p=new Project(root);
                Require(p.Layout.View("机械","root","left").positions["root/src"][0]==30&&p.Layout.View("数据流","root","left").positions["root/src"][0]==50&&
                    p.Layout.View("机械","root","right").positions["root/src"][0]==70&&p.Layout.View("数据流","root").positions["root/src"][0]==10,"Scoped layout lost");
            }
            if(op=="historical-move"){
                File.Move(Path.Combine(root,"src","source.txt"),Path.Combine(root,"dst","source.txt"));
                var part=p.Items["root"].Part;var citation=part.literature.Single();
                citation.owner="dst";citation.documentId=p.DocumentId("dst","source.txt");
                File.WriteAllText(Path.Combine(root,Project.ObjectFile),Project.Json(part));
            }
            if(op=="identity"){
                var proof=p.Items["root"].Part.literature.Single();
                Require(proof.owner=="dst"&&proof.documentId==p.DocumentId("dst","source.txt")&&proof.documentId!=p.DocumentId("src","source.txt"),"Invalid relocation identity");
                Require(LayerLiterature.Resolve(p,proof)==Path.Combine(root,"dst","source.txt"),"Wrong source after relocation");
            }
            return 0;
        }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
    }
}
}
