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
    static void BatchAudit(string dir,Project project,RefinementPlan plan,RefinementRow row){
        string archiveFolder=Path.Combine(dir,"batch-audit");
        string taskFolder=Path.Combine(archiveFolder,"独立核验-1");
        Directory.CreateDirectory(taskFolder);
        string archivePath=Path.Combine(archiveFolder,"待语义复核.json");
        string log=Path.Combine(taskFolder,"阅读记录.jsonl");
        var original=row.evidence.Single();
        original.read_id="original";
        var fresh=Project.Decode<RefinementProof>(Project.Json(original));
        fresh.sourceId="D1";fresh.read_id="fresh";
        var finding=new AgentSemanticFinding{key=row.key,verdict="supported",reason="直接支持关系",
            taskDirectory="独立核验-1",evidence=new List<RefinementProof>{fresh}};
        plan.agentSemanticReviews=new List<AgentSemanticFinding>{finding};
        File.WriteAllText(Path.Combine(taskFolder,"agent-task.json"),Project.Json(new{protocolVersion=1,taskType="review_semantics"}));
        File.WriteAllText(Path.Combine(taskFolder,"核验结论.json"),Project.Json(plan.agentSemanticReviews));
        string read=new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(new{read_id=fresh.read_id,doc=fresh.sourceId,tool="read_text",
            sha256=fresh.sha256,unit="行",text=fresh.text,start=fresh.start,end=fresh.end})+"\n";
        File.WriteAllText(log,read);
        string intact=Project.Json(plan);
        File.WriteAllText(archivePath,intact);
        var loaded=RefinementArchive.Read(archivePath);
        var loadedRow=loaded.Index()[row.key];
        var supported=AgentBatchReview.Supported(loaded,loadedRow);
        if(supported==null)throw new Exception("fresh text evidence not eligible");
        var approved=new SemanticDecision{method="agent-assisted-batch",verdict="支持",reason=supported.reason,
            fingerprint=SemanticReview.Fingerprint(loaded,loadedRow),agentReportFingerprint=AgentBatchReview.Stamp(loaded,loadedRow,supported)};
        loaded.approvals[row.key]=approved;
        SemanticReview.Require(loaded,loadedRow);
        File.Delete(log);
        Fail(()=>SemanticReview.Require(loaded,loadedRow),"批量核验记录已失效");
        File.WriteAllText(log,read.Replace("\"fresh\"","\"original\""));
        Fail(()=>SemanticReview.Require(loaded,loadedRow),"批量核验记录已失效");
        File.WriteAllText(log,read);
        plan.scopeName="报告更新";
        File.WriteAllText(archivePath,Project.Json(plan));
        Fail(()=>SemanticReview.Require(loaded,loadedRow),"批量核验记录已失效");
        string before=File.ReadAllText(Path.Combine(project.Root,Project.LinksFile));
        Fail(()=>project.ApplyRefinement(loaded,new[]{row.key}),"未纳管工程仅可读取");
        if(File.ReadAllText(Path.Combine(project.Root,Project.LinksFile))!=before)throw new Exception("modified batch archive changed project");
        var reopened=RefinementArchive.Read(archivePath);
        reopened.approvals[row.key]=approved;
        Fail(()=>SemanticReview.Require(reopened,reopened.Index()[row.key]),"批量核验记录已失效");
        File.WriteAllText(archivePath,intact);
        SemanticReview.Require(loaded,loadedRow);
        plan.agentSemanticReviews=null;plan.scopeName="ISP";
        original.read_id=null;
        Console.WriteLine("PASS batch approval bound to candidate archive and fresh read log");
    }
    static void Run(string[] args){
        string dir=args[0],pdf=Path.Combine(dir,"source.pdf"),png=Path.Combine(dir,"image.png");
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

        var root=Path.Combine(dir,"ISP");Directory.CreateDirectory(root);
        File.WriteAllText(Path.Combine(root,Project.ObjectFile),Project.Json(new Part{id="isp",name="ISP"}));
        File.WriteAllText(Path.Combine(root,Project.LinksFile),"{\"edges\":[]}");
        string file=Path.Combine(root,"board.txt");File.WriteAllText(file,"ISP v1.\nISP v2.\nA 与 B 尚未连接。\n在参考构型 R 中 A 连接 B。");
        var model=new Project(root);string id=model.RootId;
        var old=new EvidenceSource{owner=id,file="board.txt",sha256=Digest(file),location="第1-1行",excerpt="ISP v1",
                versionScope=new RevisionScope{component="ISP",revision="v1",owner=id,file="board.txt",sha256=Digest(file),location="第1-1行",start=1,end=1,excerpt="ISP v1"}};
        var part=model.Items[id].Part;part.nameSources=new List<EvidenceSource>{old};File.WriteAllText(Path.Combine(root,Project.ObjectFile),Project.Json(part));model=new Project(root);
        p=new RefinementProof{owner=id,doc="board.txt",start=2,end=2,location="第2-2行",sha256=Digest(file),text="ISP v2",
            versionScope=new RevisionScope{component="ISP",revision="v2",owner=id,file="board.txt",sha256=Digest(file),location="第2-2行",start=2,end=2,excerpt="ISP v2"}};
        var binding=new RefinementRow{kind="binding",owner="@module",name="ISP · board.txt",key="b",bindingRole="reference",evidence=new List<RefinementProof>{p}};
        plan=new RefinementPlan{refinementVersion=1,layerVersion=1,scope=id,scopeName="ISP",dimension="示意图",definition=model.Registry.dimensions["示意图"],selectionRows=new List<RefinementRow>{binding}};
        if(model.CheckSelection(plan,new[]{"b"}).Count!=0)throw new Exception("reference binding preview");
        Fail(()=>model.ApplyRefinement(plan,new[]{"b"}),"未纳管工程仅可读取");
        var historical=p.Citation();historical.bindingRole="reference";part.literature=new List<EvidenceSource>{historical};
        File.WriteAllText(Path.Combine(root,Project.ObjectFile),Project.Json(part));model=new Project(root);
        if(model.ObjectVersionSources(id,false).Any(s=>s.versionScope.revision=="v2"))throw new Exception("reference polluted object version");
        binding.bindingRole="applicability";if(!model.CheckSelection(plan,new[]{"b"}).ContainsKey("b"))throw new Exception("conflicting binding");
        var neg=new RefinementProof{owner=id,doc="board.txt",start=3,end=3,location="第3-3行",sha256=Digest(file),text="A 与 B 尚未连接。"};
        var sketch=new RefinementRow{key="s",scope=id,dimension="示意图",kind="sketch",left="A",right="B",direction="无向",condition="",name="功能关联",
                            evidence=new List<RefinementProof>{neg}};
        plan.selectionRows=new List<RefinementRow>{sketch};
        Fail(()=>SemanticReview.Require(plan,sketch),"人工语义");
        foreach(string condition in new[]{"否定","仅实验条件","择一","参考设计"}){
            sketch.condition=condition;
            plan.approvals["s"]=new SemanticDecision{fingerprint=SemanticReview.Fingerprint(plan,sketch),verdict="证据不足",reason=condition};
            Fail(()=>SemanticReview.Require(plan,sketch),"人工语义");
        }
        neg.start=neg.end=4;neg.location="第4-4行";neg.text="在参考构型 R 中 A 连接 B。";sketch.condition="参考构型 R";
        BatchAudit(dir,model,plan,sketch);
        var decisionPath=Path.Combine(dir,"复核状态.json");
        var support=new SemanticDecision{fingerprint=SemanticReview.Fingerprint(plan,sketch),verdict="支持",reason="原文逐一指认 A、B 并限定构型 R",utc=DateTime.UtcNow.ToString("o")};
        LayerReview.Edit(decisionPath,s=>s.semanticHistory.Add(support));
        if(!SemanticReview.Confirm(null,model,plan,new[]{"s"},decisionPath,null))throw new Exception("stored decision");
        var clone=Project.Decode<RefinementRow>(Project.Json(sketch));
        if(SemanticReview.Fingerprint(plan,clone)!=support.fingerprint)throw new Exception("round-trip fingerprint mismatch "+Project.Json(clone)+" source "+Project.Json(sketch));
        SemanticReview.Require(plan,clone);
        Fail(()=>LayerReview.Adopt(decisionPath,model,plan,new[]{"s"}),"未纳管工程仅可读取");
        LayerReview.Edit(decisionPath,s=>s.semanticHistory.Add(new SemanticDecision{fingerprint=support.fingerprint,utc="later",verdict="反证",reason="复核撤回"}));
        plan.decisionFile=decisionPath;
        Fail(()=>SemanticReview.Require(plan,clone,plan.Index(),SemanticReview.Latest(decisionPath)),"复核决定已更新");
        model.evidenceStatus.Refresh(model,CancellationToken.None);
        if(model.evidenceStatus.Inspect(part.nameSources)!=EvidenceStatus.FileState.Match)throw new Exception("current source");
        File.AppendAllText(file,".");model.evidenceStatus.Refresh(model,CancellationToken.None);
        if(!model.evidenceStatus.Stale(part.nameSources))throw new Exception("stale source");
        string oldHash=neg.sha256;neg.sha256=Digest(file);
        var revised=new SemanticDecision{fingerprint=SemanticReview.Fingerprint(plan,sketch),verdict="支持",reason="修订后原文仍说明该参考构型",utc=DateTime.UtcNow.ToString("o")};
        LayerReview.Edit(decisionPath,s=>s.semanticHistory.Add(revised));plan.approvals["s"]=revised;
        if(oldHash==neg.sha256)throw new Exception("evidence source digest did not change");
        SemanticReview.Require(plan,sketch,plan.Index(),SemanticReview.Latest(decisionPath));
        Fail(()=>LayerReview.Adopt(decisionPath,model,plan,new[]{"s"}),"未纳管工程仅可读取");
        Fail(()=>LayerReview.Adopt(decisionPath,model,plan,new[]{"s"}),"未纳管工程仅可读取");
        if((new Project(root).Links.layerSketches??new List<RefinementRow>()).Count!=0)throw new Exception("legacy repeated adoption changed the graph");
        Console.WriteLine("PASS revised evidence validation and repeat write denial");
        File.Delete(file);model.evidenceStatus.Refresh(model,CancellationToken.None);
        if(model.evidenceStatus.Inspect(part.nameSources)!=EvidenceStatus.FileState.NotLocated)throw new Exception("missing source");
        Console.WriteLine("PASS evidence files, ROI, visual event, version binding, semantic gate and source status");
    }
}
}
