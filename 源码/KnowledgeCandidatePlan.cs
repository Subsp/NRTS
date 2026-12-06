using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    const string PlanPolicy="nrts-same-net-plan/1";
    sealed class CandidateBasis {
        internal string ClosureFingerprint,BasisFingerprint;
        internal Map[] Relations;
    }
    CandidateBasis CandidateEligibility(Map revision){
        string scope=D.Text(revision,"scope"),rid=D.Text(revision,"revisionId"),id=D.Text(revision,"candidateId");
        D.Require(D.Text(CandidateV2Head(id),"revisionId")==rid,"revision.conflict","Only the current candidate head may be validated.");
        D.Require(D.Text(revision,"baseProjectRevisionFingerprint")==projectRevision,"knowledge.version_conflict","Candidate project basis has changed.");
        D.Require(D.Text(revision,"policyVersion")==CandidatePolicy,"candidate.unsupported_operation","Candidate policy is unsupported.");
        var exact=CandidateReference("candidate_revision_v2",rid,revision);
        var closure=QueryDependencies(D.Obj("scope",scope,"recordRef",D.Obj("kind","CandidateRevisionV2","id",rid,
            "fingerprint",D.Text(exact,"fingerprint")),"purpose","current_validation"),"closure");
        D.Require(D.Flag(closure,"complete")&&D.Text(closure,"eligibility")=="current","candidate.incomplete_closure",
            "Candidate dependency closure is incomplete: "+String.Join(", ",D.Strings(closure,"reasonCodes")));
        var operations=D.Maps(revision,"operationSet").ToArray();
        D.Require(operations.Length==1,"candidate.unsupported_operation","Exactly one design relation operation is supported.");
        var bindings=D.Maps(revision,"basisBindings").ToArray();
        D.Require(!D.Maps(revision,"hypothesisEvaluationRefs").Any(),"candidate.unsupported_operation",
            "The initial same-net policy does not use hypothesis evaluations as an operation premise.");
        var claimIds=new HashSet<string>(StringComparer.Ordinal);
        var relationProofs=new List<Map>();
        for(int i=0;i<operations.Length;i++)
            relationProofs.Add(VerifyRelationBasis(scope,operations[i],bindings[i],claimIds));
        var relatedIds=new HashSet<string>(new[]{id,rid}.Concat(claimIds)
            .Concat(bindings.SelectMany(b=>new[]{D.MapAt(b,"claimRevisionRef"),D.MapAt(b,"assessmentRef")}
                .Concat(D.Maps(b,"evidenceRefs")).Concat(D.Maps(b,"verificationRefs"))).Select(r=>D.Text(r,"id"))),StringComparer.Ordinal);
        var issues=CandidateIssues(revision,relatedIds);
        string fingerprint=D.Text(closure,"dependencyClosureFingerprint");
        return new CandidateBasis{ClosureFingerprint=fingerprint,Relations=relationProofs.ToArray(),
            BasisFingerprint=D.Id("CandidateBasis/1",fingerprint,PlanPolicy,project.PredicateRegistryVersion(),
                project.CandidateDimensionFingerprint(),issues,relationProofs.Select(r=>D.Get(r,"review")).ToArray())};
    }
    Map[] CandidateIssues(Map revision,HashSet<string> relatedIds){
        string scope=D.Text(revision,"scope");
        var explicitIds=new HashSet<string>(D.Maps(revision,"issueRefs").Select(r=>D.Text(r,"id")),StringComparer.Ordinal);
        var affectedObjects=new HashSet<string>(D.Strings(revision,"affectedObjectRefs"),StringComparer.Ordinal);
        var result=new List<Map>();
        foreach(var item in store.Of(IssueRecords).Select(Data).Where(i=>IsDurableIssue(i)&&IssueProjectScope(i)==scope)){
            string id=D.Text(item,"issueId");
            var view=IssueView(id);
            var affected=D.Maps(item,"affectedRecordRefs").Concat(D.Maps(view,"linkedRecordRefs")).ToArray();
            bool related=explicitIds.Contains(id)||affected.Any(a=>D.Text(a,"kind")=="project_object"?
                affectedObjects.Contains(D.Text(a,"id")):relatedIds.Contains(D.Text(a,"id")));
            if(!related)continue;
            string status=D.Text(view,"status");
            bool blocking=D.Flag(IssueTypeSpec(D.Text(item,"issueType")),"blocksAffectedCandidates");
            D.Require(!blocking||status=="resolved"||status=="superseded","candidate.blocking_issue",
                "A scoped unresolved issue blocks this candidate: "+id);
            result.Add(D.Obj("issueId",id,"sequence",D.Int(view,"issueSequence"),"status",status));
        }
        return Set(result);
    }
    Map VerifyRelationBasis(string scope,Map operation,Map binding,HashSet<string> claimIds){
        D.Require(D.Text(operation,"type")=="design.same_net_relation"&&D.Text(operation,"direction")=="undirected",
            "candidate.unsupported_operation","Only a direct undirected design same-net relation is supported.");
        var claimRev=CandidateResolve(D.MapAt(binding,"claimRevisionRef"),"claim_revision");
        var assessment=CandidateResolve(D.MapAt(binding,"assessmentRef"),"claim_assessment");
        string crid=D.Text(claimRev,"claimRevisionId"),cid=D.Text(claimRev,"claimId");
        var claim=Get(cid,"Claim");claimIds.Add(cid);
        var statement=D.MapAt(claim,"statement");var claimScope=D.MapAt(claim,"scope");
        D.Require(V2(claim)&&V2(claimRev)&&ClaimScope(claim)==scope&&D.Json(claimScope)==D.Json(D.MapAt(operation,"claimScope"))&&
            D.Text(D.MapAt(statement,"predicate"),"id")=="connectivity.same_net"&&D.Int(D.MapAt(statement,"predicate"),"version")==1&&
            D.Text(claimScope,"engineeringStage")=="designed"&&D.Text(D.MapAt(claimScope,"configuration"),"state")=="not_applicable"&&
            D.Maps(claimScope,"conditions").All(c=>D.Text(c,"state")=="not_applicable")&&D.MapAt(statement,"qualifiers").Count==0,
            "candidate.basis_mismatch","The bound claim is not the exact design-only same-net proposition supported by this policy.");
        D.Require(D.Text(ClaimHead(cid),"claimRevisionId")==crid&&D.Text(assessment,"claimRevisionId")==crid&&
            D.Text(assessment,"method")=="deterministic_rule"&&D.Text(assessment,"validatorId")=="native_same_net/1"&&
            D.Text(assessment,"verdict")=="supported"&&AssessmentCurrent(assessment,new HashSet<string>(StringComparer.Ordinal))&&
            AssessmentState(crid)=="supported","candidate.basis_stale","The pinned deterministic same-net assessment is not current and supported.");
        var review=ReviewSummary(crid,scope);
        D.Require(D.Text(review,"status")!="disputed"&&!Opinions(crid,scope).Any(o=>D.Text(o,"verdict")=="contradicted"&&
            D.Text(OpinionView(o),"validity")=="current"),"candidate.review_disputed","A current independent review disputes this operation.");

        string artifact=D.Text(operation,"artifactId"),snapshot=D.Text(operation,"snapshotId"),member=D.Text(operation,"memberRef");
        var design=D.Maps(claimScope,"designSnapshotRefs").ToArray();
        D.Require(design.Length==1&&D.Text(design[0],"artifactId")==artifact&&D.Text(design[0],"id")==snapshot,
            "candidate.basis_mismatch","Operation must use the exact single artifact snapshot bound to the claim.");
        var from=D.MapAt(operation,"from");var to=D.MapAt(operation,"to");
        var nativeIds=new[]{D.Text(from,"nativePadId"),D.Text(to,"nativePadId")};
        var ends=new[]{D.MapAt(statement,"subject"),D.MapAt(statement,"object")};
        D.Require(nativeIds.Distinct(StringComparer.Ordinal).Count()==2&&ends.All(e=>D.Text(e,"kind")=="native_entity"&&D.Text(e,"snapshotId")==snapshot)&&
            new HashSet<string>(ends.Select(e=>D.Text(e,"id")),StringComparer.Ordinal).SetEquals(nativeIds),
            "candidate.basis_mismatch","The claim does not identify both selected native pads.");
        var evidence=D.Maps(binding,"evidenceRefs").Select(e=>CandidateResolve(e,"evidence")).ToArray();
        var verification=D.Maps(binding,"verificationRefs").Select(v=>CandidateResolve(v,"evidence_verification")).ToArray();
        var used=D.Maps(assessment,"findings").SelectMany(f=>D.Maps(f,"verificationRefs")).Where(v=>D.Flag(v,"usable")).ToArray();
        D.Require(evidence.Length==2&&verification.Length==2&&used.Length==2&&
            new HashSet<string>(evidence.Select(e=>D.Text(e,"evidenceId")),StringComparer.Ordinal).SetEquals(used.Select(v=>D.Text(v,"evidenceId")))&&
            new HashSet<string>(verification.Select(v=>D.Text(v,"verificationId")),StringComparer.Ordinal).SetEquals(used.Select(v=>D.Text(v,"verificationId")))&&
            evidence.All(e=>D.Text(e,"sourceKind")=="native_fact"&&EvidenceDocument(e)==artifact&&SnapshotId(e)==snapshot)&&
            verification.All(v=>D.Text(v,"result")=="verified"),"candidate.basis_mismatch","The exact two required scoped native memberships and their verified records must be pinned.");
        RequireCurrentEvidence(evidence.Select(e=>D.Text(e,"evidenceId")),false);
        string sha=EvidenceSha(evidence[0]);var packet=source.Native(artifact,sha);
        var facts=D.Maps(packet,"facts").Where(f=>evidence.Any(e=>D.Text(D.MapAt(e,"locator"),"factId")==D.Text(f,"factId"))).ToArray();
        var netIds=facts.Select(f=>D.Text(f,"objectRef")).Distinct(StringComparer.Ordinal).ToArray();
        D.Require(facts.Length==2&&netIds.Length==1&&facts.All(f=>D.Text(f,"predicate")=="padOnNet"&&D.Text(f,"nativeMemberRef")==member&&
            D.Text(f,"validationStatus")=="verified")&&new HashSet<string>(facts.Select(f=>D.Text(f,"subjectRef")),StringComparer.Ordinal).SetEquals(nativeIds),
            "candidate.basis_mismatch","Native re-read did not establish two exact pad memberships of the same scoped net.");
        var net=D.Maps(packet,"entities").SingleOrDefault(e=>D.Text(e,"id")==netIds[0]&&D.Text(e,"kind")=="Net");
        D.Require(net!=null,"candidate.basis_mismatch","Native network identity no longer resolves.");
        return D.Obj("operation",operation,"artifactSha256",sha,"netId",netIds[0],"netName",D.Text(net,"name"),"review",review);
    }
    Map ValidateCandidateV2(string id,string scope){
        D.Require(!String.IsNullOrEmpty(CandidateIdempotencyKey),"candidate.unauthorized","Trusted candidate validation required.");
        var rev=ScopedCandidateRecord(id,"CandidateRevisionV2",scope);
        var validation=D.Obj("schemaVersion",1,"projectId",project.RootId,"scope",scope,
            "candidateRevisionRef",CandidateReference("candidate_revision_v2",id,rev),"baseProjectRevisionFingerprint",projectRevision,
            "policyVersion",CandidatePolicy,"verdict","valid","findings",new Map[0]);
        try{
            var input=CandidateEligibility(rev);
            validation.Add("dependencyClosureFingerprint",input.ClosureFingerprint);
            validation.Add("basisInputFingerprint",input.BasisFingerprint);
            int staged=Records.Count;
            Map plan;
            try{plan=PlanCandidateV2(rev,input);}
            catch{
                Records.RemoveRange(staged,Records.Count-staged);
                throw;
            }
            validation.Add("planRef",CandidateReference("change_plan_v1",D.Text(plan,"planId"),plan));
        }catch(KnowledgeError error){
            if(error.Code=="store.corrupt")throw;
            validation["verdict"]=error.Code=="candidate.unsupported_operation"?"unsupported":"blocked";
            validation["findings"]=new[]{D.Obj("code",error.Code,"message",error.Message)};
        }catch(InvalidDataException error){
            validation["verdict"]="invalid";
            validation["findings"]=new[]{D.Obj("code","knowledge.kernel_rejected","message",error.Message)};
        }
        var prior=CandidateValidationHistory(D.Text(rev,"candidateId")).LastOrDefault();
        if(prior!=null){
            var body=new Map(prior);body.Remove("validationId");body.Remove("createdAt");
            if(D.Json(body)==D.Json(validation)){NoMutation=true;return prior;}
        }
        D.Require(CandidateValidationHistory(D.Text(rev,"candidateId")).Count()<128,"knowledge.budget","Validation history reached its budget.");
        string validationId=D.Id("CandidateValidationV2/1",project.RootId,store.Sequence+1,validation);
        validation["validationId"]=validationId;validation["createdAt"]=D.Utc();
        Add(CandidateValidations,validationId,"CandidateValidationV2",validation);
        return validation;
    }
    Map PlanCandidateV2(Map revision,CandidateBasis input){
        string scope=D.Text(revision,"scope"),relative=Project.LinksFile;
        byte[] before;
        var target=project.InspectRelationTarget(out before);
        D.Require(DecodeText(before)==project.LinkText,"knowledge.version_conflict","Project relations changed while planning.");
        var build=project.PlanNativeSameNet(scope,input.Relations);
        var after=new UTF8Encoding(false,true).GetBytes(D.Text(build,"links"));
        var readSet=new List<Map>();
        foreach(var path in project.CandidateMetadataPaths().Concat(input.Relations.Select(r=>project.KnowledgeDocument(D.Text(D.MapAt(r,"operation"),"artifactId"))))
            .Select(project.PlanRelative).Distinct(StringComparer.OrdinalIgnoreCase).OrderBy(x=>x,StringComparer.Ordinal)){
            if(String.Equals(path,relative,StringComparison.OrdinalIgnoreCase))continue;
            string physical=project.RootedPlanFile(path);
            var item=D.Obj("relativePath",path,"exists",File.Exists(physical));
            if(D.Flag(item,"exists"))item["sha256"]=KnowledgeSource.KnowledgeFileHash(physical);
            readSet.Add(item);
        }
        D.Require(readSet.Count<=512,"knowledge.budget","The protected read set exceeds the plan budget.");
        foreach(var r in input.Relations){
            string artifactPath=project.PlanRelative(project.KnowledgeDocument(D.Text(D.MapAt(r,"operation"),"artifactId")));
            D.Require(readSet.Any(row=>D.Text(row,"relativePath")==artifactPath&&D.Text(row,"sha256")==D.Text(r,"artifactSha256")),
                "knowledge.source_changed","Candidate source changed during planning.");
        }
        var entry=D.Obj("relativePath",relative,"operation","replace","beforeExists",true,
            "afterBytesRef",CandidateBlob(ChangeBlobs,"change_blob_v1","ChangeBlobV1",scope,after),"afterSha256",NativeFactJson.Hash(after),
            "ownerRef",project.RootId,"operationKeys",D.Maps(build,"effects").Select(x=>D.Text(x,"operationKey")).ToArray(),"createdDirectories",new string[0]);
        entry["beforeSha256"]=D.Text(target,"targetBaseSha256");
        entry["beforeBytesRef"]=CandidateBlob(ChangeBlobs,"change_blob_v1","ChangeBlobV1",scope,before);
        var plan=D.Obj("schemaVersion",1,"projectId",project.RootId,"scope",scope,
            "candidateRevisionRef",CandidateReference("candidate_revision_v2",D.Text(revision,"revisionId"),revision),
            "baseProjectRevisionFingerprint",projectRevision,"predictedPostProjectRevisionFingerprint",project.AgentRevisionWithLinks(D.Text(build,"links")),
            "operationEffects",D.Get(build,"effects"),"entries",new[]{entry},"protectedReadSet",readSet.ToArray(),
            "dependencyClosureFingerprint",input.ClosureFingerprint,"plannerVersion",PlanPolicy);
        string validationFingerprint=Project.CandidateValidationBasis(D.MapAt(plan,"candidateRevisionRef"),
            projectRevision,input.ClosureFingerprint,input.BasisFingerprint);
        plan["targetAdmission"]=project.BindRelationTarget(target,revision,plan,D.Maps(revision,"operationSet").ToArray(),validationFingerprint);
        string fingerprint=D.Id("ChangePlanContent/1",plan),id=D.Id("ChangePlanV1",project.RootId,fingerprint);
        plan["planId"]=id;plan["planFingerprint"]=fingerprint;
        project.RequireAdmittedPlan(plan,revision,validationFingerprint);
        project.CheckPlanFiles(plan,false);
        if(store.Find(id)==null)Add(ChangePlans,id,"ChangePlanV1",plan);
        return plan;
    }
}
}
