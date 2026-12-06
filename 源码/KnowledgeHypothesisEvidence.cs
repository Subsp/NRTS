using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    Map HypothesisEvidenceRecord(Map reference,string type){
        var record=Get(D.Text(reference,"id"),type);
        D.Require(D.Text(record,"projectId")==project.RootId,"reference.cross_project",
            "Evidence reference belongs to another project.","id");
        D.Require(D.Text(reference,"fingerprint")==D.Hash(record),"reference.fingerprint_mismatch",
            "Evidence reference fingerprint differs from the committed record.","fingerprint");
        return record;
    }
    Map HypothesisEvidenceProof(Map evidence,Map reference){
        var verification=HypothesisEvidenceRecord(reference,"EvidenceVerification");
        D.Require(D.Text(verification,"verificationId")==D.Text(reference,"id")&&
            D.Text(verification,"evidenceId")==D.Text(evidence,"evidenceId")&&
            D.Text(verification,"sourceSnapshotId")==SnapshotId(evidence)&&
            D.Text(verification,"contentHash")==D.Text(evidence,"contentHash"),"hypothesis.evidence_verification_mismatch",
            "Verification does not bind this evidence, exact snapshot and content.","verificationRefs");
        return verification;
    }
    static void RequireLinkScope(bool condition,string message){
        D.Require(condition,"hypothesis.evidence_scope",message,"scopeRef");
    }
    void CheckLinkSnapshot(Map evidence,Map requested,Map hypothesis,Map issue){
        string scope=IssueProjectScope(issue),document=EvidenceDocument(evidence),snapshot=SnapshotId(evidence);
        string kind=D.Text(requested,"kind");
        string readId=D.Text(D.MapAt(evidence,"capture"),"readEventRef");
        bool historicRead=readId.Length>0&&!project.KnowledgeDocumentInScope(project.RootId,document)&&
            project.KnowledgeProjectRef(scope,"@id:"+D.Text(Get(readId,"EvidenceReadEvent"),"scope"));
        D.Require(project.KnowledgeDocumentInScope(scope,document)||project.KnowledgeHistoricalDocumentInScope(scope,document)||historicRead,
            "reference.cross_project","The artifact has no proven ownership in this issue scope.","evidenceRef");
        var engineering=D.MapAt(D.MapAt(hypothesis,"proposition"),"scope");
        var bindings=D.Maps(engineering,"designSnapshotRefs").ToArray();
        if(bindings.Length>0&&(kind=="artifact_snapshot"||D.Text(evidence,"sourceKind")=="native_fact"||
            bindings.Any(b=>D.Text(b,"artifactId")==document)))
            RequireLinkScope(bindings.Any(b=>D.Text(b,"artifactId")==document&&D.Text(b,"id")==snapshot),
                "The evidence snapshot is outside the exact engineering scope.");
        if(kind=="artifact_snapshot"||kind=="native_design_member")
            RequireLinkScope(D.Text(requested,"artifactId")==document&&D.Text(requested,"snapshotId")==snapshot&&
                D.Text(requested,"sha256")==EvidenceSha(evidence),"The scope refers to a different artifact or snapshot.");
    }
    Map LinkReadEvent(Map evidence,string scope){
        string id=D.Text(D.MapAt(evidence,"capture"),"readEventRef");
        if(id.Length==0)return null;
        var read=Get(id,"EvidenceReadEvent");
        string readScope=D.Text(read,"scope"),document=EvidenceDocument(evidence);
        RequireLinkScope(D.Text(read,"projectId")==project.RootId&&D.Text(read,"readEventId")==id&&
            D.Text(read,"sourceKind")==D.Text(evidence,"sourceKind")&&D.Text(read,"contentHash")==D.Text(evidence,"contentHash")&&
            D.Json(D.Get(read,"sourceRef"))==D.Json(D.Get(evidence,"sourceRef"))&&D.Json(D.Get(read,"locator"))==D.Json(D.Get(evidence,"locator"))&&
            (project.KnowledgeDocumentInScope(readScope,document)||!project.KnowledgeDocumentInScope(project.RootId,document))&&
            (project.KnowledgeProjectRef(scope,"@id:"+readScope)||project.KnowledgeProjectRef(readScope,"@id:"+scope)),
            "The committed read event has a different source, locator or project scope.");
        return D.Obj("kind","read_event_scope","readEventRef",D.Obj("readEventId",id,"fingerprint",D.Hash(read)));
    }
    Map LinkNativePackage(Map evidence){
        string document=EvidenceDocument(evidence);
        var package=source.Native(document,EvidenceSha(evidence));
        var locator=D.MapAt(evidence,"locator");
        var fact=D.Maps(package,"facts").SingleOrDefault(f=>D.Text(f,"factId")==D.Text(locator,"factId"));
        RequireLinkScope(fact!=null&&D.Text(package,"artifactSnapshotId")==SnapshotId(evidence)&&
            D.Text(package,"fingerprint")==D.Text(locator,"factPackageFingerprint")&&D.Hash(fact)==D.Text(evidence,"contentHash"),
            "The original fact does not match the independently parsed package and locator.");
        return D.Obj("package",package,"fact",fact);
    }
    static Map LinkNativeMember(Map evidence,Map native,Map hypothesis){
        var package=D.MapAt(native,"package");
        var entities=D.Maps(package,"entities").ToDictionary(e=>D.Text(e,"id"),StringComparer.Ordinal);
        string memberId=D.Text(D.MapAt(native,"fact"),"nativeMemberRef");
        Map member;
        if(!entities.TryGetValue(memberId,out member))return null;
        string memberKind=D.Text(member,"nativeKind");
        string[] nativeKey=D.Strings(member,"nativeKey");
        if(!NativeFactSource.Types.Contains(memberKind)||nativeKey.Length!=2||nativeKey[0]!=memberKind)return null;
        var proposition=D.MapAt(hypothesis,"proposition");
        var pathMembers=D.Text(D.MapAt(proposition,"predicate"),"id")=="connectivity.design_path"?
            D.Maps(D.MapAt(proposition,"qualifiers"),"via"):Enumerable.Empty<Map>();
        var owners=new[]{D.MapAt(proposition,"subjectRef"),D.MapAt(proposition,"objectRef")}
            .Concat(pathMembers)
            .Where(e=>D.Text(e,"kind")=="native_entity"&&D.Text(e,"snapshotId")==SnapshotId(evidence))
            .Select(e=>{Map row;return entities.TryGetValue(D.Text(e,"id"),out row)?row:null;})
            .Select(e=>D.Text(e,"nativeKind").Length>0?D.Text(e,"id"):D.Text(e,"nativeMemberRef")).ToArray();
        RequireLinkScope(owners.Length==0||owners.Contains(memberId),"The fact belongs to a different design member from the hypothesis.");
        return D.Obj("kind","native_design_member","artifactId",EvidenceDocument(evidence),"snapshotId",SnapshotId(evidence),
            "sha256",EvidenceSha(evidence),"nativeFactsFingerprint",D.Text(package,"fingerprint"),"memberKind",memberKind,"nativeMemberId",nativeKey[1]);
    }
    Map ReadableLinkSource(Map evidence,string currentness,out bool readable){
        readable=false;
        if(currentness!="current")return null;
        string kind=D.Text(evidence,"sourceKind"),document=EvidenceDocument(evidence),sha=EvidenceSha(evidence);
        try{
            if(kind=="native_fact"){
                var native=LinkNativePackage(evidence);
                readable=true;
                return native;
            }
            if(kind=="text_span"||kind=="image_region"){
                string path=project.KnowledgeDocument(document);
                var bytes=SourceDocument.ReadSnapshot(path,CancellationToken.None);
                readable=NativeFactJson.Hash(bytes)==sha&&SourceSnapshot(document,sha,path)==SnapshotId(evidence)&&
                    ReadContent(kind,path,bytes,D.MapAt(evidence,"locator"))==D.Text(evidence,"contentHash");
            }
        }catch(IOException){}
        catch(UnauthorizedAccessException){}
        catch(KnowledgeError error){
            if(error.Code!="knowledge.source_changed"&&error.Code!="knowledge.source_unknown"&&error.Code!="source.unsupported")throw;
        }
        return null;
    }
    Map ResolveLinkScope(Map evidence,Map link,Map hypothesis,Map issue,Map native){
        var requested=D.MapAt(link,"scopeRef");
        string kind=D.Text(requested,"kind");
        CheckLinkSnapshot(evidence,requested,hypothesis,issue);
        var read=LinkReadEvent(evidence,IssueProjectScope(issue));
        var member=native==null?null:LinkNativeMember(evidence,native,hypothesis);
        if(kind=="artifact_snapshot")return requested;
        if(kind=="read_event_scope"){
            RequireLinkScope(read!=null&&D.Json(read)==D.Json(requested),"The scope does not identify the committed read event for this evidence.");
            return read;
        }
        if(kind=="native_design_member"){
            if(native==null)return null;
            RequireLinkScope(member!=null&&D.Json(member)==D.Json(requested),"The scope does not identify this fact's exact native member and package.");
            return member;
        }
        return member??read;
    }
    Map[] NormalizeHypothesisEvidenceLinks(Map args,Map hypothesis,Map issue){
        var links=new SortedDictionary<string,Map>(StringComparer.Ordinal);
        foreach(var input in D.Maps(args,"evidenceLinks")){
            var reference=D.MapAt(input,"evidenceRef");
            var evidence=HypothesisEvidenceRecord(reference,"Evidence");
            D.Require(V2(evidence)&&D.Text(evidence,"evidenceId")==D.Text(reference,"id"),"evidence.unverified",
                "An evidence link requires the committed evidence contract with an exact snapshot.","evidenceRef");
            string usage=D.Text(input,"usage");
            var refs=Set(D.Maps(input,"verificationRefs"));
            foreach(var verification in refs)HypothesisEvidenceProof(evidence,verification);
            string currentness=Currentness(evidence,"");bool readable;
            var native=ReadableLinkSource(evidence,currentness,out readable);
            var resolved=ResolveLinkScope(evidence,input,hypothesis,issue,native);
            RequireLinkScope(D.Text(D.MapAt(input,"scopeRef"),"kind")!="native_design_member"||resolved!=null,
                "The exact native member cannot be independently verified from the historical source.");
            D.Require(currentness!="current"||readable||D.Text(evidence,"sourceKind")=="code_span"||D.Text(evidence,"sourceKind")=="test_result",
                "hypothesis.evidence_locator","The current source did not reproduce the committed evidence locator.","evidenceRef");
            string id=D.Id("HypothesisEvidenceLink/1",D.Text(hypothesis,"hypothesisId"),reference,usage,refs,D.Get(input,"scopeRef"));
            Map existing;
            if(links.TryGetValue(id,out existing)){
                D.Require(D.Json(D.Get(existing,"note"))==D.Json(D.Get(input,"note")),"hypothesis.evidence_link_conflict",
                    "The same normalized link was supplied with different notes.","evidenceLinks");
                continue;
            }
            var link=new Map(input,StringComparer.Ordinal);
            link["verificationRefs"]=refs;link.Add("linkId",id);links.Add(id,link);
        }
        return links.Values.ToArray();
    }
    Map ReadHypothesisEvidenceLinks(Map args){
        Map issue;
        var hypothesis=ScopedDurableHypothesis(args,D.Text(args,"hypothesisId"),out issue);
        var view=DurableHypothesisView(hypothesis,issue);
        string id=D.Text(args,"revisionId");
        var revision=id.Length==0?D.MapAt(view,"head"):D.Maps(view,"revisionHistory").SingleOrDefault(r=>D.Text(r,"hypothesisRevisionId")==id);
        D.Require(revision!=null,"reference.not_found","The revision is not part of the scoped hypothesis.","revisionId");
        var page=Page(D.Maps(revision,"evidenceLinks"),args,32);
        page["items"]=D.Maps(page,"items").Select(link=>{
            var evidence=HypothesisEvidenceRecord(D.MapAt(link,"evidenceRef"),"Evidence");
            string currentness=Currentness(evidence,"");bool readable;
            var native=ReadableLinkSource(evidence,currentness,out readable);
            Map scope=null;
            try{scope=ResolveLinkScope(evidence,link,hypothesis,issue,native);}
            catch(KnowledgeError error){
                if(error.Code!="reference.cross_project"&&error.Code!="hypothesis.evidence_scope")throw;
                readable=false;
            }
            var item=D.Obj("link",link,"currentness",currentness,"sourceReadable",readable,"scopeStatus",scope==null?"unresolved":"resolved",
                "verifications",D.Maps(link,"verificationRefs").Select(r=>HypothesisEvidenceProof(evidence,r)).ToArray());
            if(scope!=null)item.Add("resolvedScopeRef",scope);
            return item;
        }).ToArray();
        page.Add("hypothesisRevisionId",D.Text(revision,"hypothesisRevisionId"));
        return page;
    }
}
}
