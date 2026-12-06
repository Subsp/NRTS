using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    internal const string DecisionRequests="decision-requests-v2",Decisions="decisions-v2",DecisionRevocations="decision-revocations-v2";
    internal string ManagedProjectInstanceId {get;set;}
    static readonly string[] DecisionBindingFields={"candidateRevisionRef","validationRef","planRef","planFingerprint",
        "baseProjectRevisionFingerprint","dependencyClosureFingerprint","basisInputFingerprint","policyVersion"};
    static Map DecisionBinding(Map record){return DecisionBindingFields.ToDictionary(k=>k,k=>D.Get(record,k),StringComparer.Ordinal);}
    Map DecisionFor(string requestId){
        return store.Of(Decisions).Select(Data).SingleOrDefault(d=>D.Text(D.MapAt(d,"requestRef"),"id")==requestId);
    }
    Map RevocationFor(string decisionId){
        return store.Of(DecisionRevocations).Select(Data).SingleOrDefault(d=>D.Text(D.MapAt(d,"decisionRef"),"id")==decisionId);
    }
    bool DecisionConsumed(string decisionId){
        return KnowledgeDependencies.Events(store,decisionId,"human_decision_consumed").Any();
    }
    Map RequireCurrentPlan(Map validation,Map plan){
        D.Require(D.Text(validation,"verdict")=="valid","decision.precondition","Only a current valid nonempty change plan may be authorized.");
        var revision=CandidateResolve(D.MapAt(validation,"candidateRevisionRef"),"candidate_revision_v2");
        var current=CandidateEligibility(revision);
        D.Require(current.ClosureFingerprint==D.Text(validation,"dependencyClosureFingerprint")&&
            current.BasisFingerprint==D.Text(validation,"basisInputFingerprint")&&D.Text(validation,"baseProjectRevisionFingerprint")==projectRevision,
            "decision.stale","Candidate verification inputs or project base have changed.");
        D.Require(D.Text(plan,"baseProjectRevisionFingerprint")==projectRevision&&
            D.Json(D.MapAt(plan,"candidateRevisionRef"))==D.Json(D.MapAt(validation,"candidateRevisionRef"))&&
            D.Json(D.MapAt(validation,"planRef"))==D.Json(CandidateReference("change_plan_v1",D.Text(plan,"planId"),plan)),
            "decision.stale","The exact plan no longer applies.");
        project.RequireAdmittedPlan(plan,revision,Project.CandidateValidationBasis(D.MapAt(validation,"candidateRevisionRef"),
            projectRevision,current.ClosureFingerprint,current.BasisFingerprint));
        project.CheckPlanFiles(plan,false);
        return revision;
    }
    string DecisionStatus(Map request,Map decision,Map revocation,DateTimeOffset now){
        if(decision!=null&&DecisionConsumed(D.Text(decision,"decisionId")))return "consumed";
        if(revocation!=null)return "revoked";
        if(decision!=null&&D.Text(decision,"verdict")=="reject")return "rejected";
        if(now>=HumanDecisionCommand.Time(request,"expiresAt")||decision!=null&&now>=HumanDecisionCommand.Time(decision,"expiresAt"))return "expired";
        try{
            if(decision!=null)VerifyApprovalSignature(request,decision,D.Text(request,"projectInstanceId"),now);
            RequireCurrentPlan(CandidateResolve(D.MapAt(request,"validationRef"),"candidate_validation_v2"),
                CandidateResolve(D.MapAt(request,"planRef"),"change_plan_v1"));
        }catch(KnowledgeError error){if(error.Code=="store.corrupt")throw;return "stale";}
        catch(IOException){return "stale";}
        catch(UnauthorizedAccessException){return "stale";}
        return decision==null?"pending":"approved";
    }
    Map DecisionRequestView(Map request,DateTimeOffset now,bool isNew=false){
        var decision=isNew?null:DecisionFor(D.Text(request,"requestId"));
        var revocation=decision==null?null:RevocationFor(D.Text(decision,"decisionId"));
        var plan=CandidateResolve(D.MapAt(request,"planRef"),"change_plan_v1");
        var revision=CandidateResolve(D.MapAt(request,"candidateRevisionRef"),"candidate_revision_v2");
        return D.Obj("request",request,"decision",decision,"revocation",revocation,
            "status",isNew?"pending":DecisionStatus(request,decision,revocation,now),
            "display",D.Obj("operationEffects",D.Get(plan,"operationEffects"),"entries",D.Get(plan,"entries"),"basisBindings",D.Get(revision,"basisBindings")));
    }
    Map DecisionView(Map decision,DateTimeOffset now){
        var request=CandidateResolve(D.MapAt(decision,"requestRef"),"decision_request_v2");
        return D.Obj("decision",decision,"status",DecisionStatus(request,decision,RevocationFor(D.Text(decision,"decisionId")),now));
    }
    Map DispatchDecisionV2(string command,Map args){
        string id=D.Text(args,"id"),scope=D.Text(args,"scope");
        var now=DateTimeOffset.UtcNow;
        Scope(scope);
        switch(command){
            case "decision.request.create":return CreateDecisionRequest(id,scope,now);
            case "decision.request.get":return DecisionRequestView(ScopedCandidateRecord(id,"DecisionRequestV2",scope),now);
            case "decision.request.list":return Page(store.Of(DecisionRequests).Select(Data)
                .Where(d=>D.Text(d,"scope")==scope).Select(d=>DecisionRequestView(d,now)),args,32);
            case "decision.get":return DecisionView(ScopedCandidateRecord(id,"DecisionV2",scope),now);
            case "decision.list":return Page(store.Of(Decisions).Select(Data)
                .Where(d=>D.Text(d,"scope")==scope).Select(d=>DecisionView(d,now)),args,32);
            case "change_plan.blob.get":return ScopedCandidateRecord(id,"ChangeBlobV1",scope);
            default:throw new KnowledgeError("knowledge.operation_unknown","Unknown decision operation.");
        }
    }
    Map CreateDecisionRequest(string id,string scope,DateTimeOffset now){
        D.Require(D.Digest(ManagedProjectInstanceId)&&!String.IsNullOrEmpty(CandidateIdempotencyKey),
            "decision.unauthorized","Approval requests require trusted maintenance on the registered project.");
        var validation=ScopedCandidateRecord(id,"CandidateValidationV2",scope);
        D.Require(D.Text(validation,"verdict")=="valid","decision.precondition","Candidate validation is not eligible.");
        var plan=CandidateResolve(D.MapAt(validation,"planRef"),"change_plan_v1");
        RequireCurrentPlan(validation,plan);
        var binding=DecisionBinding(validation);
        binding["validationRef"]=CandidateReference("candidate_validation_v2",id,validation);
        binding["planFingerprint"]=D.Get(plan,"planFingerprint");
        foreach(var prior in store.Of(DecisionRequests).Select(Data).Where(d=>D.Text(d,"scope")==scope&&
            D.Text(d,"projectInstanceId")==ManagedProjectInstanceId&&D.Json(DecisionBinding(d))==D.Json(binding))){
            var view=DecisionRequestView(prior,now);
            if(D.Text(view,"status")=="pending"||D.Text(view,"status")=="approved"){NoMutation=true;return view;}
        }
        string nonce=ReviewCrypto.TextHash(ReviewCrypto.Token());
        var request=new Map(binding){{"schemaVersion",1},{"projectId",project.RootId},{"scope",scope},{"projectInstanceId",ManagedProjectInstanceId},
            {"challengeNonce",nonce},{"issuedAt",ReviewCrypto.Timestamp(now)},{"expiresAt",ReviewCrypto.Timestamp(now.AddSeconds(HumanDecisionCommand.RequestLifetimeSeconds()))},
            {"requesterRef",CandidateCore},{"createdAt",ReviewCrypto.Timestamp(now)}};
        string fingerprint=D.Id("DecisionRequestContent/2",request),requestId=D.Id("DecisionRequestV2",ManagedProjectInstanceId,fingerprint);
        request["requestId"]=requestId;request["contentFingerprint"]=fingerprint;
        Add(DecisionRequests,requestId,"DecisionRequestV2",request);
        return DecisionRequestView(request,now,true);
    }
    internal Map RecordSignedDecision(string domain,Map payload,Map packet,string hash,DateTimeOffset now){
        var signed=HumanDecisionCommand.Time(payload,"signedAt");
        D.Require(signed<=now.AddMinutes(1),"decision.time","Signing time exceeds the permitted clock skew.");
        if(domain==HumanDecisionCommand.RevokeDomain)return RecordSignedRevocation(payload,packet,hash,now,signed);
        var request=CandidateResolve(D.MapAt(payload,"requestRef"),"decision_request_v2");
        string requestId=D.Text(request,"requestId"),scope=D.Text(request,"scope");
        D.Require(DecisionFor(requestId)==null,"decision.already_decided","This exact request already has a decision.");
        D.Require(scope==D.Text(payload,"scope")&&D.Text(request,"projectInstanceId")==D.Text(payload,"projectInstanceId")&&
            D.Text(request,"challengeNonce")==D.Text(payload,"challengeNonce")&&D.Json(DecisionBinding(request))==D.Json(DecisionBinding(payload)),
            "decision.binding_mismatch","The signed packet does not describe this exact request and plan.");
        var issued=HumanDecisionCommand.Time(request,"issuedAt");
        var expires=HumanDecisionCommand.Time(payload,"expiresAt");
        D.Require(D.Text(payload,"issuedAt")==D.Text(request,"issuedAt")&&signed>=issued&&expires>=signed&&now<expires&&
            expires<=HumanDecisionCommand.Time(request,"expiresAt"),"decision.expired","The signed decision is outside the authorized request window.");
        RequireCurrentPlan(CandidateResolve(D.MapAt(request,"validationRef"),"candidate_validation_v2"),
            CandidateResolve(D.MapAt(request,"planRef"),"change_plan_v1"));
        var record=new Map(payload);record.Remove("challengeNonce");
        string id=D.Id("DecisionV2",D.Text(payload,"projectInstanceId"),hash);
        RecordDecisionMetadata(record,packet,hash,now,"decisionId",id);
        Add(Decisions,id,"DecisionV2",record);
        return record;
    }
    Map RecordSignedRevocation(Map payload,Map packet,string hash,DateTimeOffset now,DateTimeOffset signed){
        var decision=CandidateResolve(D.MapAt(payload,"decisionRef"),"decision_v2");
        string id=D.Text(decision,"decisionId");
        D.Require(D.Text(decision,"scope")==D.Text(payload,"scope")&&D.Text(decision,"projectInstanceId")==D.Text(payload,"projectInstanceId")&&
            D.Text(decision,"authorityId")==D.Text(payload,"authorityId"),"decision.binding_mismatch",
            "Only the originating human authority may revoke the exact decision.");
        D.Require(D.Text(decision,"verdict")=="approve_for_apply"&&RevocationFor(id)==null&&!DecisionConsumed(id),
            "decision.precondition","This decision cannot be revoked.");
        D.Require(signed>=HumanDecisionCommand.Time(decision,"signedAt")&&now-signed<=TimeSpan.FromMinutes(5),
            "decision.time","Revocation time is outside the signature validity window.");
        var record=new Map(payload);
        string revocationId=D.Id("DecisionRevocationV2",D.Text(payload,"projectInstanceId"),hash);
        RecordDecisionMetadata(record,packet,hash,now,"revocationId",revocationId);
        Add(DecisionRevocations,revocationId,"DecisionRevocationV2",record);
        return record;
    }
    void RecordDecisionMetadata(Map record,Map packet,string fingerprint,DateTimeOffset now,string key,string id){
        record["schemaVersion"]=1;record["projectId"]=project.RootId;record[key]=id;
        record["createdAt"]=ReviewCrypto.Timestamp(now);record["signedPayloadFingerprint"]=fingerprint;
        record["signatureAlgorithm"]=D.Get(packet,"signatureAlgorithm");record["signature"]=D.Get(packet,"signature");
    }
}
public partial class Project {
    internal void CheckPlanFiles(Map plan,bool after,bool recovering=false){
        var entry=RequireAdmittedPlan(plan);
        string expected=D.Text(entry,after?"afterSha256":"beforeSha256");
        D.Require(VerifyRelationTarget(plan,!after&&!recovering)==expected,
            "decision.stale","The formal relation file differs from its frozen bytes.",LinksFile);
        foreach(var read in D.Maps(plan,"protectedReadSet"))RequirePlanFile(D.Text(read,"relativePath"),D.Text(read,"sha256"));
    }
    void RequirePlanFile(string relative,string expected){
        string path=RootedPlanFile(relative);
        D.Require(!Directory.Exists(path),"decision.stale","A directory occupies a protected or planned file path.",relative);
        string sha=File.Exists(path)?KnowledgeSource.KnowledgeFileHash(path):"";
        D.Require(sha==expected,"decision.stale","A protected input or planned path differs from its exact bytes.",relative);
    }
}
}
