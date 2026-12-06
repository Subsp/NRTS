using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    internal bool NoMutation { get; private set; }
    const string SourcePolicy="nrts-source/2";

    static bool V2(Map value){return D.Int(value,"schemaVersion")==2;}
    static string EvidenceDocument(Map value){return V2(value)?D.Text(D.MapAt(value,"sourceRef"),"artifactId"):D.Text(value,"documentId");}
    static string EvidenceSha(Map value){return V2(value)?D.Text(D.MapAt(value,"sourceRef"),"sha256"):D.Text(value,"sha256");}
    static string SnapshotId(Map value){return D.Text(D.MapAt(value,"sourceRef"),"snapshotId");}

    Map ReadSource(Map args){
        string kind=D.Text(args,"sourceKind"),scope=D.Text(args,"scope"),document=D.Text(args,"artifactId");
        var locator=D.MapAt(args,"locator");
        Scope(scope);
        D.Require(project.KnowledgeDocumentInScope(scope,document),"reference.cross_project","Document is outside the declared project scope.","artifactId");
        string path=project.KnowledgeDocument(document);
        var bytes=SourceDocument.ReadSnapshot(path,CancellationToken.None);
        string sha=NativeFactJson.Hash(bytes);
        string snapshot=SourceSnapshot(document,sha,path);
        string hash=ReadContent(kind,path,bytes,locator);
        var receipt=D.Obj("schemaVersion",2,"projectId",project.RootId,"scope",scope,"sourceKind",kind,
            "sourceRef",D.Obj("artifactId",document,"snapshotId",snapshot,"sha256",sha),"locator",locator,"contentHash",hash,
            "toolId","nrts.source_reader","toolVersion",SourcePolicy,"createdAt",D.Utc(),"runRef",run);
        var id=D.Id("EvidenceReadEvent",project.RootId,store.Sequence+1,receipt);
        receipt.Add("readEventId",id);
        Add("evidence-reads",id,"EvidenceReadEvent",receipt);
        return receipt;
    }
    string SourceSnapshot(string document,string sha,string path){
        return SourceDocument.IsEasyEda(path)?D.Text(source.Native(document,sha),"artifactSnapshotId"):
            D.Id("SourceSnapshot",project.RootId,document,sha);
    }
    static string ReadContent(string kind,string path,byte[] bytes,Map loc){
        if(kind=="image_region"){
            CheckRegion(loc);
            D.Require(SourceDocument.IsImage(path)&&D.Int(loc,"page")==1,"source.unsupported","This installation can verify regions of standalone images.","locator.page");
            var png=SourceDocument.ImagePage(bytes);
            var area=D.Array(loc,"region").Select(Convert.ToInt32).ToArray();
            using(var input=new MemoryStream(png))
            using(var bitmap=new Bitmap(input)){
                int x=area[0]*bitmap.Width/1000,y=area[1]*bitmap.Height/1000;
                int right=(area[2]*bitmap.Width+999)/1000,bottom=(area[3]*bitmap.Height+999)/1000;
                using(var region=bitmap.Clone(Rectangle.FromLTRB(x,y,right,bottom),PixelFormat.Format32bppArgb))
                using(var output=new MemoryStream()){
                    region.Save(output,ImageFormat.Png);
                    return NativeFactJson.Hash(output.ToArray());
                }
            }
        }
        return Project.TextHash(ReadTextWindow(path,bytes,loc));
    }
    internal static string ReadTextWindow(string path,byte[] bytes,Map loc){
        string suffix=Path.GetExtension(path).ToLowerInvariant();
        var pages=suffix==".pdf"||SourceDocument.IsPresentation(path);
        string text;
        if(pages){
            int page=checked((int)D.Int(loc,"page"));
            D.Require(loc.Count==2&&page>=1,"knowledge.locator","Use an explicit page text locator.","locator");
            var content=suffix==".pdf"?PdfPages.Read(bytes):SourceDocument.SlideText(bytes);
            D.Require(page<=content.Length,"knowledge.locator","Page is outside the available source.","locator.page");
            text=content[page-1];
        }else{
            D.Require(loc.Count==3&&SourceDocument.HasSourceLines(path),"source.unsupported","No line projection is available for this source.","locator");
            int start=checked((int)D.Int(loc,"start")),end=checked((int)D.Int(loc,"end"));
            D.Require(start>=1&&end>=start&&end-start<120,"knowledge.locator","Invalid line window or exceeds 120 lines.","locator");
            if(SourceDocument.IsEasyEda(path))text=SourceDocument.KnowledgeDesignWindow(bytes,start,end);
            else{
                string decoded=SourceDocument.DecodeText(bytes);
                var lines=Regex.Split(decoded,@"\r\n|[\r\n\v\f\x1C-\x1E\x85\u2028\u2029]");
                int count=decoded.Length==0?0:lines.Length-(lines.Last().Length==0?1:0);
                D.Require(end<=count,"knowledge.locator","Line window is outside the source.","locator.end");
                text=String.Join("\n",lines.Skip(start-1).Take(end-start+1));
            }
        }
        D.Require(!String.IsNullOrWhiteSpace(text)&&text.Length<=262144,"knowledge.locator","Text window is empty or exceeds its budget.","locator");
        return text;
    }
    static void CheckRegion(Map loc){
        var a=D.Array(loc,"region").Select(Convert.ToInt32).ToArray();
        D.Require(a.Length==4&&a.All(n=>n>=0&&n<=1000)&&a[0]<a[2]&&a[1]<a[3],
            "knowledge.locator","Region must have positive extents in normalized 0–1000 coordinates.","locator.region");
    }

    Map RegisterEvidence(Map args){
        string scope=D.Text(args,"scope"),kind=D.Text(args,"sourceKind");
        var sr=D.MapAt(args,"sourceRef");
        string document=D.Text(sr,"artifactId"),sha=D.Text(sr,"sha256"),snapshot=D.Text(sr,"snapshotId");
        var loc=D.MapAt(args,"locator");
        KnowledgeContract.Record(D.Text(args,"sourceKind")+"Locator",loc);
        if(kind=="image_region")CheckRegion(loc);
        Scope(scope);
        D.Require(project.KnowledgeDocumentInScope(scope,document),"reference.cross_project","Document is outside the declared project scope.","sourceRef.artifactId");
        string path=project.KnowledgeDocument(document);
        D.Require(sha==source.Digest(document)&&snapshot==SourceSnapshot(document,sha,path),"source.snapshot_mismatch","Source identity or snapshot differs from registered bytes.","sourceRef");
        string idRead=D.Text(args,"readEventRef"),hash=D.Text(args,"contentHash"),adapter;
        var basis=new System.Collections.Generic.List<Map>();
        string result="verified",reason=null;
        if(kind=="native_fact"){
            D.Require(idRead.Length==0,"knowledge.locator","Native facts use the fact package as the verification basis.","readEventRef");
            var pack=source.Native(document,sha);
            string fp=D.Text(loc,"factPackageFingerprint");
            D.Require(fp==D.Text(pack,"fingerprint"),"source.snapshot_mismatch","Fact package fingerprint differs from the independent parser result.","locator.factPackageFingerprint");
            var fact=D.Maps(pack,"facts").SingleOrDefault(f=>D.Text(f,"factId")==D.Text(loc,"factId"));
            D.Require(fact!=null,"reference.not_found","Fact is absent in this package.","locator.factId");
            string actual=D.Hash(fact);
            D.Require(hash.Length==0||hash==actual,"source.snapshot_mismatch","Fact content hash differs.","contentHash");
            hash=actual;adapter=NativeFacts.Parser;
            basis.Add(Ref("native_fact_package",fp));
        }else if(kind=="text_span"||kind=="image_region"){
            var read=Get(idRead,"EvidenceReadEvent");
            D.Require(D.Text(read,"sourceKind")==kind&&D.Json(D.MapAt(read,"sourceRef"))==D.Json(sr)
                &&D.Json(D.MapAt(read,"locator"))==D.Json(loc),"source.snapshot_mismatch","Read event does not cover this precise source, snapshot and locator.","readEventRef");
            D.Require(hash==D.Text(read,"contentHash"),"source.snapshot_mismatch","Captured content differs from the read event.","contentHash");
            adapter=SourcePolicy;
            basis.Add(Ref("evidence_read_event",idRead));
        }else{
            D.Require(idRead.Length==0,"evidence.unverified","This modality has no trusted reader.","readEventRef");
            if(kind=="code_span"){
                var relative=D.Text(loc,"relativeFile").Replace('\\','/');
                D.Require(!Path.IsPathRooted(relative)&&!relative.Contains(":")&&relative.Split('/').All(p=>p.Length>0&&p!="."&&p!="..")
                    &&D.Int(loc,"end")>=D.Int(loc,"start"),"knowledge.path","Code locator must be relative with a valid range.","locator.relativeFile");
            }
            result="unsupported";reason="No trusted snapshot adapter independently verifies this modality.";adapter="none";
            basis.Add(Ref("source_snapshot",snapshot));
            D.Require(D.Digest(hash),"knowledge.locator","An unverified record still requires a declared content hash.","contentHash");
        }
        var fix=D.MapAt(args,"lineage");
        if(fix.Count>0)CheckEvidenceScope(new[]{D.Text(fix,"evidenceId")},scope);
        string id=D.Id("Evidence",project.RootId,kind,sr,loc,hash,adapter);
        D.Require(!D.Text(fix,"evidenceId").Equals(id,StringComparison.Ordinal),"dependency.cycle","Evidence cannot correct itself.","lineage.evidenceId");
        var old=store.Find(id);
        if(old==null){
            Add("evidence",id,"Evidence",D.Obj("schemaVersion",2,"evidenceId",id,"projectId",project.RootId,
                "sourceKind",kind,"sourceRef",sr,"locator",loc,"contentHash",hash,
                "capture",D.Obj("toolId","nrts.knowledge","toolVersion",adapter,"readEventRef",idRead.Length==0?null:idRead)));
        }
        if(fix.Count>0)Change("evidence_"+D.Text(fix,"kind"),id,D.Obj("priorEvidenceRef",D.Text(fix,"evidenceId"),"reason",D.Text(fix,"reason")));
        var verification=AppendVerification(id,snapshot,hash,adapter,result,basis.ToArray(),reason);
        return D.Obj("evidenceId",id,"verification",verification,"reused",old!=null);
    }
    Map AppendVerification(string id,string snapshot,string hash,string adapter,string result,Map[] basis,string reason){
        var v=D.Obj("schemaVersion",2,"projectId",project.RootId,"evidenceId",id,"sourceSnapshotId",snapshot,"contentHash",hash,
            "verifierId",adapter=="none"?null:"nrts.core","verifierVersion",adapter,"policyVersion",SourcePolicy,
            "basisRefs",basis,"result",result,"findings",reason==null?new string[0]:new[]{reason},"createdAt",D.Utc(),"runRef",run);
        string vr=D.Id("EvidenceVerification",project.RootId,id,store.Sequence+1,v);
        v.Add("verificationId",vr);Add("evidence-verifications",vr,"EvidenceVerification",v);
        return v;
    }
    System.Collections.Generic.IEnumerable<Map> Verifications(string id){
        return store.Of("evidence-verifications").Select(Data).Where(v=>D.Text(v,"evidenceId")==id);
    }
    Map VerifyEvidence(string id){
        var e=Get(id,"Evidence");var old=Verifications(id).LastOrDefault();
        if(!V2(e))throw new KnowledgeError("evidence.unverified","Legacy evidence must be captured using the current contract.","id");
        string kind=D.Text(e,"sourceKind"),result="verified",reason=null;
        string adapter=D.Text(D.MapAt(e,"capture"),"toolVersion"),hash=D.Text(e,"contentHash");
        Map locator=D.MapAt(e,"locator");
        try{
            string document=EvidenceDocument(e),path=project.KnowledgeDocument(document),sha=EvidenceSha(e);
            var bytes=SourceDocument.ReadSnapshot(path,CancellationToken.None);
            if(NativeFactJson.Hash(bytes)!=sha){result="unavailable";reason="Exact historic source bytes are unavailable.";}
            else if(kind=="native_fact"){
                var pack=source.Native(document,sha);
                var fact=D.Maps(pack,"facts").SingleOrDefault(f=>D.Text(f,"factId")==D.Text(locator,"factId"));
                if(fact==null||D.Text(pack,"artifactSnapshotId")!=SnapshotId(e)||D.Text(pack,"fingerprint")!=D.Text(locator,"factPackageFingerprint")||D.Hash(fact)!=hash){
                    result="invalid";reason="Independent parser did not reproduce the original evidence.";
                }
            }else if(kind=="text_span"||kind=="image_region"){
                if(ReadContent(kind,path,bytes,locator)!=hash){result="invalid";reason="Content could not be reproduced.";}
            }else{result="unsupported";reason="No trusted snapshot adapter verifies this modality.";}
        }catch(KnowledgeError ex){
            result=ex.Code=="knowledge.source_unknown"?"unavailable":ex.Code=="source.unsupported"?"unsupported":"invalid";
            reason=ex.Code;
        }catch(IOException){result="unavailable";reason="Source bytes could not be read.";}
        return AppendVerification(id,SnapshotId(e),hash,adapter,result,
            D.Maps(old,"basisRefs").Concat(new[]{Ref("evidence",id)}).ToArray(),reason);
    }
    static Map Ref(string kind,string id){return D.Obj("kind",kind,"id",id);}
    string Currentness(Map e,string target){
        if(!V2(e))return "unknown";
        if(target.Length>0&&target!=SnapshotId(e))return "not_applicable";
        try{return source.Digest(EvidenceDocument(e))==EvidenceSha(e)?"current":"stale";}
        catch(KnowledgeError ex){if(ex.Code!="knowledge.source_unknown")throw;return "unknown";}
        catch(IOException){return "unknown";}
        catch(UnauthorizedAccessException){return "unknown";}
    }
    Map EvidenceView(Map e,Map args){
        string id=D.Text(e,"evidenceId");
        if(!V2(e)){
            e["legacyIntegrityStatus"]=D.Get(e,"integrityStatus");e["integrityStatus"]="legacy_unresolved";
        }
        var verifications=Page(Verifications(id),args,32);
        e["currentness"]=Currentness(e,D.Text(args,"targetSnapshotId"));
        e["verificationHistory"]=verifications;
        e["latestVerification"]=Verifications(id).LastOrDefault();
        e["lineage"]=KnowledgeDependencies.Events(store,id,"evidence_corrects")
            .Concat(KnowledgeDependencies.Events(store,id,"evidence_supersedes")).ToArray();
        return e;
    }
}
}
