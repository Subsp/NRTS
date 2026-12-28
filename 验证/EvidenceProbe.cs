using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Drawing;

namespace LayerDesk {
public partial class Project {
    internal static void ProbeProof(string path,RefinementProof proof){using(var files=new ProofFiles())files.Verify(path,proof);}
}
static class EvidenceProbe {
    static void Fail(Action action,string diagnostic){
        try{action();}catch(Exception e){if(!Equals(e.Data["issueCode"],diagnostic)&&!e.Message.Contains(diagnostic))throw;return;}
        throw new Exception("Expected rejection: "+diagnostic);
    }
    static string Digest(string path){using(var f=File.OpenRead(path))return SourceDocument.Hash(f);}
    static RefinementProof Proof(string path,string text){return new RefinementProof{owner="p",doc=Path.GetFileName(path),start=1,end=1,location="第1页",text=text,sha256=Digest(path)};}
    public static int Main(string[] args){try{Run(args);return 0;}catch(Exception e){Console.Error.WriteLine(e.GetType().Name+" · "+e.Message);return 1;}}
    static void Run(string[] args){
        string dir=args[0],pdf=Path.Combine(dir,"source.pdf"),png=Path.Combine(dir,"image.png");
        var encoding=Console.InputEncoding;
        try{
            Console.InputEncoding=new System.Text.UTF8Encoding(true);
            if(System.Text.Encoding.UTF8.GetString(SourceDocument.ImagePage(File.ReadAllBytes(png),true)).Trim()!="60 48")throw new Exception("binary image input changed by console encoding");
        }finally{Console.InputEncoding=encoding;}
        var p=Proof(pdf,"Board A");Project.ProbeProof(pdf,p);
        p.text="forged";Fail(()=>Project.ProbeProof(pdf,p),"evidence.quote_mismatch");
        p.start=p.end=99999;p.location="第99999页";Fail(()=>Project.ProbeProof(pdf,p),"超出原件范围");
        p=Proof(png,"fake");Fail(()=>Project.ProbeProof(png,p),"图片证据");
        p.region=new[]{10,20,300,400};p.observation="标记";p.needsVisualReview=true;p.read_id="view";p.sourceId="P1";
        Project.ProbeProof(png,p);
        File.WriteAllText(Path.Combine(dir,"来源清单.json"),Project.Json(new{documents=new[]{new{id=p.sourceId,owner=p.owner,file=p.doc}}}));
        var pair=new{read_id="view",tool="view_page",doc="P1",sha256=p.sha256,start=1,end=1,region=p.region};
        File.WriteAllText(Path.Combine(dir,"阅读记录.jsonl"),new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(pair)+"\n");
        var plan=new RefinementPlan{archiveFolder=dir};SemanticReview.VerifyVisual(plan,p);
        p.region=new[]{0,0,1000,1000};Fail(()=>SemanticReview.VerifyVisual(plan,p),"阅读事件");
        p.start=p.end=2;p.location="第2页";Fail(()=>Project.ProbeProof(png,p),"图片证据");
        if(OriginalReader.RegionBounds(new[]{100,200,600,700},new Size(1000,500))!=new RectangleF(100,100,500,250))throw new Exception("ROI bounds");
        if(!SemanticReview.VersionAnchor("ISP","v2","ISP v1 / DSP v1 / ISP v2")||SemanticReview.VersionAnchor("ISP","v2","ISP v1 / DSP v2"))throw new Exception("version scope");

        var root=Project.Create(dir,"ISP");string file=Path.Combine(root,"board.txt");File.WriteAllText(file,"ISP v1.\nISP v2.\nA 与 B 尚未连接。\n在参考构型 R 中 A 连接 B。");
        var model=new Project(root);string id=model.RootId;
        var old=new EvidenceSource{owner=id,file="board.txt",sha256=Digest(file),location="第1-1行",excerpt="ISP v1",
                versionScope=new RevisionScope{component="ISP",revision="v1",owner=id,file="board.txt",sha256=Digest(file),location="第1-1行",start=1,end=1,excerpt="ISP v1"}};
        var part=model.Items[id].Part;part.nameSources=new List<EvidenceSource>{old};File.WriteAllText(Path.Combine(root,Project.ObjectFile),Project.Json(part));model=new Project(root);
        p=new RefinementProof{owner=id,doc="board.txt",start=2,end=2,location="第2-2行",sha256=Digest(file),text="ISP v2",
            versionScope=new RevisionScope{component="ISP",revision="v2",owner=id,file="board.txt",sha256=Digest(file),location="第2-2行",start=2,end=2,excerpt="ISP v2"}};
        var binding=new RefinementRow{kind="binding",owner="@module",name="ISP · board.txt",key="b",bindingRole="reference",evidence=new List<RefinementProof>{p}};
        plan=new RefinementPlan{refinementVersion=1,layerVersion=1,scope=id,scopeName="ISP",dimension="示意图",definition=model.Registry.dimensions["示意图"],selectionRows=new List<RefinementRow>{binding}};
        model.ApplyRefinement(plan,new[]{"b"});model=new Project(root);
        if(model.ObjectVersionSources(id,false).Any(s=>s.versionScope.revision=="v2"))throw new Exception("reference polluted object version");
        binding.bindingRole="applicability";if(!model.CheckSelection(plan,new[]{"b"}).ContainsKey("b"))throw new Exception("conflicting binding");
        var neg=new RefinementProof{owner=id,doc="board.txt",start=3,end=3,location="第3-3行",sha256=Digest(file),text="A 与 B 尚未连接。"};
        var sketch=new RefinementRow{key="s",scope=id,dimension="示意图",kind="sketch",left="A",right="B",direction="无向",condition="",name="功能关联",
                            evidence=new List<RefinementProof>{neg}};
        plan.selectionRows=new List<RefinementRow>{sketch};
        Fail(()=>model.ApplyRefinement(plan,new[]{"s"}),"人工语义");
        foreach(string condition in new[]{"否定","仅实验条件","择一","参考设计"}){
            sketch.condition=condition;
            plan.approvals["s"]=new SemanticDecision{fingerprint=SemanticReview.Fingerprint(plan,sketch),verdict="证据不足",reason=condition};
            Fail(()=>model.ApplyRefinement(plan,new[]{"s"}),"人工语义");
        }
        neg.start=neg.end=4;neg.location="第4-4行";neg.text="在参考构型 R 中 A 连接 B。";sketch.condition="参考构型 R";
        var decisionPath=Path.Combine(dir,"复核状态.json");
        var support=new SemanticDecision{fingerprint=SemanticReview.Fingerprint(plan,sketch),verdict="支持",reason="原文逐一指认 A、B 并限定构型 R",utc=DateTime.UtcNow.ToString("o")};
        LayerReview.Edit(decisionPath,s=>s.semanticHistory.Add(support));
        if(!SemanticReview.Confirm(null,model,plan,new[]{"s"},decisionPath,null))throw new Exception("stored decision");
        var clone=Project.Decode<RefinementRow>(Project.Json(sketch));
        if(SemanticReview.Fingerprint(plan,clone)!=support.fingerprint)throw new Exception("round-trip fingerprint mismatch "+Project.Json(clone)+" source "+Project.Json(sketch));
        SemanticReview.Require(plan,clone);
        Console.WriteLine("verify positive adoption");var applied=LayerReview.Adopt(decisionPath,model,plan,new[]{"s"});model=new Project(root);
        if(applied.Count!=1||model.Links.layerSketches.Single().semanticReview.reason!=support.reason)throw new Exception("audit not stored");
        LayerReview.Edit(decisionPath,s=>s.semanticHistory.Add(new SemanticDecision{fingerprint=support.fingerprint,utc="later",verdict="反证",reason="复核撤回"}));
        Console.WriteLine("verify revoked adoption");Fail(()=>LayerReview.Adopt(decisionPath,model,plan,new[]{"s"}),"复核决定已更新");
        model.evidenceStatus.Refresh(model,CancellationToken.None);
        if(model.evidenceStatus.Inspect(part.nameSources)!=EvidenceStatus.FileState.Match)throw new Exception("current source");
        File.AppendAllText(file,".");model.evidenceStatus.Refresh(model,CancellationToken.None);
        if(model.evidenceStatus.Stale(part.nameSources))throw new Exception("immutable evidence was replaced by an external edit to the visible old file");
        string oldHash=neg.sha256;
        var registered=model.RegisterSourceReplacement(id,"board.txt",file);neg.sha256=registered.sha256;
        if(!model.CurrentSourcesDifferFromTopology())throw new Exception("source update did not mark topology pending");
        var revised=new SemanticDecision{fingerprint=SemanticReview.Fingerprint(plan,sketch),verdict="支持",reason="修订后原文仍说明该参考构型",utc=DateTime.UtcNow.ToString("o")};
        LayerReview.Edit(decisionPath,s=>s.semanticHistory.Add(revised));plan.approvals["s"]=revised;
        var update=LayerReview.Adopt(decisionPath,model,plan,new[]{"s"});
        var unchanged=LayerReview.Adopt(decisionPath,model,plan,new[]{"s"});
        var committed=new Project(root);
        if(update.Single().status!="更新"||unchanged.Single().status!="相同"||committed.Links.layerSketches.Single().evidence.Single().sha256!=neg.sha256
            ||!committed.LinkText.Contains("evidenceHistory")||!committed.LinkText.Contains(oldHash))throw new Exception("025 evidence revision/history/retry");
        Console.WriteLine("PASS 025 revised evidence on disk, history and idempotent retry");
        File.Delete(file);model.evidenceStatus.Refresh(model,CancellationToken.None);
        var archivedState=model.evidenceStatus.Inspect(part.nameSources);string archivedPath=LayerLiterature.Resolve(model,part.nameSources.Single());
        if(archivedState!=EvidenceStatus.FileState.Match||archivedPath==null)throw new Exception("removing the visible old file lost archived evidence: status="+archivedState+", historyPath="+(archivedPath??"missing")+", revisions="+model.SourceHistory(model.DocumentId(id,"board.txt")).Count);
        Console.WriteLine("PASS evidence files, ROI, visual event, version binding, semantic gate and source status");
    }
}
}
