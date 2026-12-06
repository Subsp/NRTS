using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    IEnumerable<Map> RunEvents(string runId,string type){
        return store.Of(ReviewEvents).Where(r=>D.Text(r,"type")==type)
            .Select(Data).Where(r=>D.Text(r,"agentRunId")==runId);
    }
    static bool SameBasis(Map left,Map right,string name){return D.Text(left,name)==D.Text(right,name);}
    string ReviewReadContent(Map authorized){
        var evidence=Get(D.Text(authorized,"evidenceId"),"Evidence");
        var v=Get(D.Text(authorized,"verificationId"),"EvidenceVerification");
        D.Require(D.Text(v,"result")=="verified"&&D.Text(v,"evidenceId")==D.Text(evidence,"evidenceId")&&
            D.Text(v,"sourceSnapshotId")==SnapshotId(evidence)&&SameBasis(v,evidence,"contentHash")&&
            D.Json(D.Get(evidence,"sourceRef"))==D.Json(D.Get(authorized,"sourceRef")),
            "review.evidence_unverified","Review evidence does not match its admitted verification.","evidenceId");
        string document=EvidenceDocument(evidence), sha=EvidenceSha(evidence);
        var locator=D.MapAt(evidence,"locator");
        if(D.Text(evidence,"sourceKind")=="native_fact"){
            var package=source.Native(document,sha);
            var fact=D.Maps(package,"facts").SingleOrDefault(f=>D.Text(f,"factId")==D.Text(locator,"factId"));
            D.Require(fact!=null&&D.Text(package,"artifactSnapshotId")==SnapshotId(evidence)&&
                D.Text(package,"fingerprint")==D.Text(locator,"factPackageFingerprint")&&D.Hash(fact)==D.Text(evidence,"contentHash"),
                "review.evidence_stale","The exact native fact cannot be reproduced.","evidenceId");
            return D.Json(fact);
        }
        D.Require(D.Text(evidence,"sourceKind")=="text_span","review.source_unauthorized","The review profile cannot independently read this modality.","evidenceId");
        string path=project.KnowledgeDocument(document);
        var bytes=SourceDocument.ReadSnapshot(path,CancellationToken.None);
        D.Require(NativeFactJson.Hash(bytes)==sha,"review.evidence_stale","The precise source bytes changed.","evidenceId");
        string content=ReadTextWindow(path,bytes,locator);
        D.Require(ReviewCrypto.TextHash(content)==D.Text(evidence,"contentHash"),
            "review.evidence_stale","The precise read projection changed.","evidenceId");
        return content;
    }
    Map ReviewReadSource(Map assignment,string evidenceId){
        var row=D.Maps(assignment,"allowedSourceRefs").SingleOrDefault(s=>D.Text(s,"evidenceId")==evidenceId);
        D.Require(row!=null,"review.source_unauthorized","Evidence is outside this assignment or its permitted modalities.","evidenceId");
        return row;
    }
    void UnfinishedReview(ReviewLease lease){
        D.Require(store.Find(lease.RunId)==null&&!RunEvents(lease.RunId,"ReviewModelInvocation").Any(),
            "review.run_state","Evidence and tools must be recorded before the model invocation and completed run.","agentRunId");
    }
    internal Map RecordReviewRead(ReviewLease lease,DateTimeOffset now,string evidenceId,out string content){
        content=null;
        var a=ReviewGrantFor(lease,now,"running");
        UnfinishedReview(lease);
        var allowed=ReviewReadSource(a,evidenceId);
        var prior=RunEvents(lease.RunId,"ReviewReadEvent").ToArray();
        var budget=D.MapAt(a,"budget");
        D.Require(!prior.Any(x=>D.Text(x,"evidenceId")==evidenceId),"review.read_duplicate","The exact evidence has already been read in this isolated run.","evidenceId");
        D.Require(prior.Length<D.Int(budget,"maxReads"),"review.source_budget","The run exhausted its authorized read budget.","evidenceId");
        string body=ReviewReadContent(allowed);
        int bytes=Encoding.UTF8.GetByteCount(body);
        D.Require(prior.Sum(r=>D.Int(r,"byteCount"))+bytes<=D.Int(budget,"maxReadBytes"),
            "review.source_budget","The authorized evidence exceeds the run byte budget.","evidenceId");
        string id=D.Id("ReviewReadEvent/1",project.RootId,lease.RunId,evidenceId,store.Sequence+1);
        var read=D.Obj("schemaVersion",1,"readEventId",id,"reviewAssignmentId",lease.AssignmentId,"agentRunId",lease.RunId,
            "evidenceId",evidenceId,"verificationId",D.Text(allowed,"verificationId"),"sourceRef",D.Get(allowed,"sourceRef"),
            "sourceKind",D.Text(allowed,"sourceKind"),"locator",D.Get(allowed,"locator"),"contentHash",ReviewCrypto.TextHash(body),
            "byteCount",bytes,"createdAt",ReviewCrypto.Timestamp(now));
        Add(ReviewEvents,id,"ReviewReadEvent",read);
        content=body;
        return read;
    }
    internal Map RecordReviewTool(ReviewLease lease,DateTimeOffset now,string tool,string readEventId){
        var a=ReviewGrantFor(lease,now,"running");
        UnfinishedReview(lease);
        D.Require(D.Strings(a,"allowedTools").Contains(tool)&&tool==ReviewProfile.ReadTool,
            "review.tool_unauthorized","Tool is not authorized for this assignment.","toolId");
        var read=Get(readEventId,"ReviewReadEvent");
        D.Require(D.Text(read,"agentRunId")==lease.RunId&&D.Text(read,"reviewAssignmentId")==lease.AssignmentId,
            "review.read_invalid","The read event belongs to a different run.","readEventId");
        var invocations=RunEvents(lease.RunId,"ReviewToolInvocation").ToArray();
        D.Require(!invocations.Any(x=>D.Text(x,"readEventId")==readEventId),"review.tool_duplicate","The read already has a recorded tool invocation.","readEventId");
        D.Require(invocations.Length<D.Int(D.MapAt(a,"budget"),"maxToolCalls"),
            "review.source_budget","The run exhausted its authorized tool budget.","toolId");
        string id=D.Id("ReviewToolInvocation/1",project.RootId,lease.RunId,tool,readEventId);
        var call=D.Obj("schemaVersion",1,"toolInvocationId",id,"reviewAssignmentId",lease.AssignmentId,"agentRunId",lease.RunId,
            "toolId",tool,"readEventId",readEventId,"resultHash",D.Hash(read),"createdAt",ReviewCrypto.Timestamp(now));
        Add(ReviewEvents,id,"ReviewToolInvocation",call);
        return call;
    }
    void CompleteReviewReads(ReviewLease lease,out Map[] reads,out Map[] calls){
        reads=RunEvents(lease.RunId,"ReviewReadEvent").ToArray();
        calls=RunEvents(lease.RunId,"ReviewToolInvocation").ToArray();
        D.Require(reads.Length>0,"review.read_required","The run has no fresh authorized source read.","readEventRefs");
        D.Require(reads.Select(x=>D.Text(x,"readEventId")).OrderBy(x=>x,StringComparer.Ordinal)
            .SequenceEqual(calls.Select(x=>D.Text(x,"readEventId")).OrderBy(x=>x,StringComparer.Ordinal)),
            "review.run_incomplete","Fresh reads and registered tool invocations do not match.","toolInvocationRefs");
    }
    internal static string ReviewExecutionInput(Map a,IEnumerable<Map> reads){
        var basis=Set(reads.Select(r=>D.Obj("readEventId",D.Text(r,"readEventId"),"contentHash",D.Text(r,"contentHash"))));
        return D.Id("ReviewExecutionInput/1",D.Text(a,"inputFingerprint"),basis);
    }
    internal Map RecordReviewModel(ReviewLease lease,DateTimeOffset now,Map observation){
        var a=ReviewGrantFor(lease,now,"running");
        UnfinishedReview(lease);
        KnowledgeContract.Record("ReviewModelObservation",observation);
        Map[] reads,calls;
        CompleteReviewReads(lease,out reads,out calls);
        foreach(string field in new[]{"promptSha256","toolRegistrySha256","inputFingerprint","provider","requestedModel"})
            D.Require(SameBasis(a,observation,field),"review.integrity_mismatch","Runtime metadata differs from the authorized input.",field);
        string realized=ReviewExecutionInput(a,reads);
        D.Require(realized==D.Text(observation,"executionInputFingerprint"),"review.integrity_mismatch",
            "The model input is not bound to these recorded reads.","executionInputFingerprint");
        var modelResult=D.MapAt(observation,"output");
        KnowledgeContract.Record("ReviewResult",modelResult);
        D.Require(Encoding.UTF8.GetByteCount(D.Json(modelResult))<=D.Int(D.MapAt(a,"budget"),"maxOutputBytes"),
            "review.output_budget","The provider output exceeds the authorized budget.","output");
        string actual=D.Text(observation,"actualModel");
        string identity=actual.Length==0?"unknown":actual==D.Text(a,"requestedModel")?"verified":"mismatch";
        string id=D.Id("ReviewModelInvocation/1",project.RootId,lease.RunId);
        var model=D.Obj("schemaVersion",1,"modelInvocationId",id,"reviewAssignmentId",lease.AssignmentId,"agentRunId",lease.RunId,
            "provider",D.Text(a,"provider"),"requestedModel",D.Text(a,"requestedModel"),"actualModel",D.Get(observation,"actualModel"),
            "modelIdentityStatus",identity,"promptSha256",D.Text(a,"promptSha256"),"toolRegistrySha256",D.Text(a,"toolRegistrySha256"),
            "inputFingerprint",D.Text(a,"inputFingerprint"),"executionInputFingerprint",realized,"outputSha256",D.Hash(modelResult),
            "finishReason",D.Text(observation,"finishReason"),"createdAt",ReviewCrypto.Timestamp(now));
        Add(ReviewEvents,id,"ReviewModelInvocation",model);
        return model;
    }
    internal Map FinishReview(ReviewLease lease,DateTimeOffset now,string errorCode){
        var a=ReviewGrantFor(lease,now,"running");
        D.Require(store.Find(lease.RunId)==null,"review.run_state","The run has already finished.","agentRunId");
        var model=RunEvents(lease.RunId,"ReviewModelInvocation").SingleOrDefault();
        Map[] reads,calls;
        if(errorCode==null){
            CompleteReviewReads(lease,out reads,out calls);
            D.Require(model!=null&&D.Text(model,"finishReason")=="completed","review.run_incomplete",
                "The run lacks a completed provider invocation.","modelInvocationRef");
        }else{
            reads=RunEvents(lease.RunId,"ReviewReadEvent").ToArray();calls=RunEvents(lease.RunId,"ReviewToolInvocation").ToArray();
        }
        var started=KnowledgeDependencies.Events(store,lease.AssignmentId,"review_started").Single();
        var attestation=D.Obj("schemaVersion",1,"agentRunId",lease.RunId,"reviewAssignmentId",lease.AssignmentId,
            "reviewerProfileId",D.Text(a,"reviewerProfileId"),"startedAt",D.Text(started,"startedAt"),"finishedAt",ReviewCrypto.Timestamp(now),
            "requestedModel",D.Text(a,"requestedModel"),"actualModel",D.Get(model,"actualModel"),"provider",D.Text(a,"provider"),
            "modelIdentityStatus",model==null?"unknown":D.Text(model,"modelIdentityStatus"),
            "promptSha256",D.Text(a,"promptSha256"),"toolRegistrySha256",D.Text(a,"toolRegistrySha256"),
            "inputFingerprint",D.Text(a,"inputFingerprint"),"executionInputFingerprint",D.Get(model,"executionInputFingerprint"),
            "modelInvocationRef",D.Get(model,"modelInvocationId"),"toolInvocationRefs",calls.Select(t=>D.Text(t,"toolInvocationId")).ToArray(),
            "readEventRefs",reads.Select(r=>D.Text(r,"readEventId")).ToArray(),"outputSha256",D.Get(model,"outputSha256"),
            "finishReason",errorCode==null?D.Text(model,"finishReason"):"failed",
            "status",errorCode==null?"completed":"failed","errorCode",errorCode);
        Add(ReviewRuns,lease.RunId,"AgentRunAttestation",attestation);
        return attestation;
    }
}
}
