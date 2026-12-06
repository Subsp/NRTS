using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
public partial class Project {
    // Called by the in-process Orchestrator and Runtime. The file command has
    // no dispatch route to this capability, even with a caller-supplied token.
    internal static Map ReviewTransaction(string root,string operation,string subject,Func<KnowledgeCore,Map> action){
        root=KnowledgeStore.ValidateRoot(root);
        using(new ProjectGate(root)){
            D.Require(!File.Exists(DiskPath(Path.Combine(root,JournalFile))),"knowledge.project_busy","Project has a pending formal transaction.");
            var project=new Project(root);
            D.Require(String.IsNullOrEmpty(project.LinkDiagnostic),"knowledge.project_busy","Project graph is quarantined.");
            var revision=project.AgentRevision();
            var store=new KnowledgeStore(project.Root,project.RootId);
            string invocation=Guid.NewGuid().ToString("N");
            var audit=D.Obj("operation",operation,"projectId",project.RootId,"subjectRef",subject,"principal","nrts.review_runtime",
                "toolInvocationId",invocation,"createdAt",D.Utc());
            try{
                var core=new KnowledgeCore(project,store,revision,D.Obj("runId","nrts.review_runtime"));
                var result=action(core);
                var receipt=store.Commit(operation,revision,"review:"+invocation,D.Id("ReviewTransaction/1",operation,subject,invocation),
                    audit,core.Records,core.Changes,result);
                audit["status"]="completed";
                store.Audit(audit);
                return D.MapAt(receipt,"value");
            }catch(KnowledgeError ex){
                audit["status"]="rejected";audit["code"]=ex.Code;store.Audit(audit);throw;
            }catch(Exception){
                audit["status"]="rejected";audit["code"]="review.runtime_error";store.Audit(audit);throw;
            }
        }
    }
}
internal sealed partial class KnowledgeCore {
    const string ReviewAssignments="review-assignments", ReviewGrants="review-grants", ReviewRuns="review-runs",
        ReviewEvents="review-events", ReviewOpinions="review-opinions";
    static string RevisionFingerprint(Map revision){return D.Id("ReviewRevision/1",revision);}
    AssessmentInputs ReviewInputs(Map revision){
        return Inputs(revision,new HashSet<string>(StringComparer.Ordinal){D.Text(revision,"claimRevisionId")});
    }
    bool ReviewCurrent(Map assignment){
        if(D.Text(assignment,"projectRevisionFingerprint")!=projectRevision)return false;
        string revisionId=D.Text(assignment,"claimRevisionId"),claimId=D.Text(assignment,"claimId");
        var revision=ClaimHead(claimId);
        if(D.Text(revision,"claimRevisionId")!=revisionId||RevisionFingerprint(revision)!=D.Text(assignment,"claimRevisionFingerprint"))return false;
        var inputs=ReviewInputs(revision);
        return inputs.EvidenceFingerprint==D.Text(assignment,"evidenceSetFingerprint")&&
            inputs.PremiseFingerprint==D.Text(assignment,"premiseSetFingerprint");
    }
    string ReviewStatus(Map a,DateTimeOffset now){
        string id=D.Text(a,"reviewAssignmentId");
        if(KnowledgeDependencies.Events(store,id,"review_revoked").Any())return "revoked";
        if(!ReviewCurrent(a))return "stale";
        if(KnowledgeDependencies.Events(store,id,"review_submitted").Any())return "submitted";
        if(ReviewCrypto.Time(a,"expiresAt")<=now)return "expired";
        return KnowledgeDependencies.Events(store,id,"review_started").Any()?"running":"issued";
    }
    Map AssignmentView(string id,string scope){
        var assignment=Get(id,"ReviewAssignment");
        D.Require(D.Text(assignment,"projectScope")==scope,"reference.cross_project","Review assignment is outside the requested project scope.","scope");
        assignment["status"]=ReviewStatus(assignment,DateTimeOffset.UtcNow);
        return assignment;
    }
    internal Map IssueReview(string revisionId,string expectedProject,ReviewProfile profile,DateTimeOffset now,out ReviewLease lease,ReviewActivation activation){
        lease=null;
        D.Require(profile!=null&&D.Flag(profile.Definition,"enabled"),"review.profile_unknown","The Orchestrator requires an enabled registered profile.","reviewerProfileId");
        D.Require(expectedProject==projectRevision,"review.project_changed","The project changed before the assignment could be issued.","projectRevisionFingerprint");
        var revision=Get(revisionId,"ClaimRevision");
        D.Require(V2(revision),"review.revision_stale","A review requires an exact version 2 claim revision.","claimRevisionId");
        string claimId=D.Text(revision,"claimId");
        D.Require(D.Text(ClaimHead(claimId),"claimRevisionId")==revisionId,"review.revision_stale","The claim revision is no longer current.","claimRevisionId");
        var claim=Get(claimId,"Claim");
        string scope=ClaimScope(claim);
        var inputs=ReviewInputs(revision);
        if(activation!=null){
            D.Require(activation.Expires>now,"review.activation_time","The signed authorization expired before issuance.","expiresAt");
            D.Require(activation.ProjectId==project.RootId&&activation.ProjectRevision==projectRevision&&activation.RevisionId==revisionId&&
                activation.RevisionFingerprint==RevisionFingerprint(revision)&&activation.EvidenceFingerprint==inputs.EvidenceFingerprint&&
                activation.ProfileId==profile.Id&&activation.ProfileFingerprint==profile.Fingerprint,
                "review.integrity_mismatch","Signed activation does not match the current project, revision, evidence and profile.","authorization");
            D.Require(!KnowledgeDependencies.Events(store,activation.Id,"review_activation_consumed").Any(),"review.activation_replayed",
                "This signed activation has already issued an assignment.","requestId");
        }
        var matching=store.Of(ReviewAssignments).Select(Data).Where(a=>D.Text(a,"reviewerProfileId")==profile.Id).ToArray();
        D.Require(!matching.Any(a=>D.Int(a,"reviewerProfileVersion")==D.Int(profile.Definition,"profileVersion")&&
            D.Text(a,"reviewerProfileFingerprint")!=profile.Fingerprint),"review.profile_version_conflict",
            "A different installed profile definition requires a new version.","reviewerProfileVersion");
        D.Require(!matching.Any(a=>D.Text(a,"claimRevisionId")==revisionId&&D.Text(a,"reviewPolicyId")==ReviewProfile.Policy&&
            D.Int(a,"reviewPolicyVersion")==ReviewProfile.PolicyVersion&&
            new[]{"issued","running","submitted"}.Contains(ReviewStatus(a,now))),
            "review.profile_duplicate","This profile already has a live assignment or opinion for the exact input.","reviewerProfileId");

        var sources=new List<Map>();
        foreach(var link in inputs.Evidence.Where(e=>D.Flag(e,"usable")).GroupBy(e=>D.Text(e,"evidenceId")).Select(g=>g.First())){
            string id=D.Text(link,"evidenceId");
            var evidence=Get(id,"Evidence");
            string kind=D.Text(evidence,"sourceKind"),doc=EvidenceDocument(evidence);
            var allowDocs=D.Strings(profile.Definition,"allowedDocumentRefs");
            if(!D.Strings(profile.Definition,"allowedSourceKinds").Contains(kind)||allowDocs.Length>0&&!allowDocs.Contains(doc))continue;
            CheckEvidenceScope(new[]{id},scope);
            sources.Add(D.Obj("evidenceId",id,"sourceKind",kind,"sourceRef",D.Get(evidence,"sourceRef"),
                "verificationId",D.Text(link,"verificationId"),"locator",D.Get(evidence,"locator")));
        }
        D.Require(sources.Count>0&&sources.Count<=D.Int(profile.Budget,"maxReads"),
            "review.source_budget","The claim has no permitted verified source, or exceeds the profile read budget.","allowedSourceRefs");

        string nonce=ReviewCrypto.Token(),token=ReviewCrypto.Token(),issued=ReviewCrypto.Timestamp(now);
        DateTimeOffset limit=now.AddSeconds(D.Int(profile.Budget,"timeoutSeconds"));
        string expires=ReviewCrypto.Timestamp(activation!=null&&activation.Expires<limit?activation.Expires:limit);
        string idAssignment=D.Id("ReviewAssignment/1",project.RootId,revisionId,profile.Id,nonce);
        string idGrant=D.Id("ReviewGrant/1",project.RootId,idAssignment);
        string idRun=D.Id("ReviewRun/1",project.RootId,idAssignment);
        var assignment=D.Obj("schemaVersion",1,"reviewAssignmentId",idAssignment,"projectId",project.RootId,"projectScope",scope,
            "claimId",claimId,"claimRevisionId",revisionId,"claimRevisionFingerprint",RevisionFingerprint(revision),
            "evidenceSetFingerprint",inputs.EvidenceFingerprint,"premiseSetFingerprint",inputs.PremiseFingerprint,
            "projectRevisionFingerprint",projectRevision,"knowledgeSequence",store.Sequence,
            "reviewerProfileId",profile.Id,"reviewerProfileVersion",D.Int(profile.Definition,"profileVersion"),
            "reviewerProfileFingerprint",profile.Fingerprint,"reviewPolicyId",ReviewProfile.Policy,"reviewPolicyVersion",ReviewProfile.PolicyVersion,
            "promptSha256",D.Text(profile.Definition,"promptSha256"),"toolRegistrySha256",D.Text(profile.Definition,"toolRegistrySha256"),
            "allowedTools",D.Strings(profile.Definition,"allowedTools"),"allowedSourceRefs",Set(sources),"budget",profile.Budget,
            "issuedAt",issued,"expiresAt",expires,"nonceHash",ReviewCrypto.TextHash(nonce),"status","issued",
            "requestedModel",D.Text(profile.Definition,"requestedModel"),"provider",D.Text(profile.Definition,"provider"),
            "modelPolicyId",D.Text(profile.Definition,"modelPolicyId"),"fixedModel",D.Flag(profile.Definition,"fixedModel"),
            "inputFingerprint",D.Id("ReviewInput/1",D.Get(claim,"statement"),D.Get(claim,"scope"),RevisionFingerprint(revision),
                inputs.EvidenceFingerprint,inputs.PremiseFingerprint,profile.Fingerprint,Set(sources)));
        var grant=D.Obj("schemaVersion",1,"grantId",idGrant,"reviewAssignmentId",idAssignment,"agentRunId",idRun,
            "tokenHash",ReviewCrypto.TextHash(token),"issuedAt",issued,"expiresAt",expires,"consumedAt",null,"status","issued");
        Add(ReviewAssignments,idAssignment,"ReviewAssignment",assignment);
        Add(ReviewGrants,idGrant,"ReviewGrant",grant);
        if(activation!=null)Change("review_activation_consumed",activation.Id,D.Obj("reviewAssignmentId",idAssignment));
        lease=new ReviewLease(idAssignment,idGrant,idRun,token);
        return assignment;
    }
    Map ReviewGrantFor(ReviewLease lease,DateTimeOffset now,string requiredStatus){
        D.Require(lease!=null,"review.grant_invalid","A bound review grant is required.","grant");
        var grant=Get(lease.GrantId,"ReviewGrant");
        D.Require(ReviewCrypto.Matches(lease.Token,D.Text(grant,"tokenHash"))&&D.Text(grant,"agentRunId")==lease.RunId&&
            D.Text(grant,"reviewAssignmentId")==lease.AssignmentId,"review.grant_invalid","Review grant does not match its run or assignment.","grant");
        var assignment=Get(lease.AssignmentId,"ReviewAssignment");
        D.Require(!KnowledgeDependencies.Events(store,lease.GrantId,"review_grant_consumed").Any(),
            "review.grant_consumed","The grant already published an opinion.","grant");
        D.Require(ReviewCrypto.Time(grant,"expiresAt")>now,"review.grant_expired","The review grant expired.","grant");
        string state=ReviewStatus(assignment,now);
        D.Require(state!="revoked","review.grant_revoked","The review assignment was revoked.","reviewAssignmentId");
        if(state=="stale"){
            D.Require(D.Text(assignment,"projectRevisionFingerprint")==projectRevision,"review.project_changed",
                "The project revision changed during review.","projectRevisionFingerprint");
            D.Require(D.Text(ClaimHead(D.Text(assignment,"claimId")),"claimRevisionId")==D.Text(assignment,"claimRevisionId"),
                "review.revision_stale","The claim revision is no longer current.","claimRevisionId");
            throw new KnowledgeError("review.evidence_stale","The evidence or premise set changed during review.","evidenceSetFingerprint");
        }
        D.Require(state==requiredStatus,"review.assignment_state","The review command is invalid in this assignment state.","reviewAssignmentId");
        return assignment;
    }
    internal Map StartReview(ReviewLease lease,DateTimeOffset now,ReviewProfile profile){
        var a=ReviewGrantFor(lease,now,"issued");
        D.Require(profile.Fingerprint==D.Text(a,"reviewerProfileFingerprint")&&
            ReviewCrypto.TextHash(profile.Prompt)==D.Text(a,"promptSha256"),"review.integrity_mismatch",
            "Runtime profile or prompt differs from its assignment.","reviewerProfileId");
        Change("review_started",lease.AssignmentId,D.Obj("agentRunId",lease.RunId,"startedAt",ReviewCrypto.Timestamp(now)));
        var claim=Get(D.Text(a,"claimId"),"Claim");
        // The worker only receives this basis and the authorized fresh reads.
        return D.Obj("agentRunId",lease.RunId,"inputFingerprint",D.Text(a,"inputFingerprint"),
            "statement",D.Get(claim,"statement"),"scope",D.Get(claim,"scope"),
            "evidenceLinks",D.Maps(Get(D.Text(a,"claimRevisionId"),"ClaimRevision"),"evidenceLinks").ToArray());
    }
    internal Map RevokeReview(string assignmentId,DateTimeOffset now){
        var assignment=Get(assignmentId,"ReviewAssignment");
        string state=ReviewStatus(assignment,now);
        D.Require(state=="issued"||state=="running","review.assignment_state","Only active assignments can be revoked.","reviewAssignmentId");
        Change("review_revoked",assignmentId,D.Obj("revokedAt",ReviewCrypto.Timestamp(now)));
        return D.Obj("reviewAssignmentId",assignmentId,"status","revoked");
    }
}
}
