using System;
using System.Collections.Generic;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    internal Map SubmitReview(ReviewLease lease,DateTimeOffset now,Map binding,Map result){
        var a=ReviewGrantFor(lease,now,"running");
        KnowledgeContract.Record("ReviewSubmissionBinding",binding);
        foreach(string field in new[]{"claimRevisionId","claimRevisionFingerprint","evidenceSetFingerprint"})
            D.Require(SameBasis(a,binding,field),"review.integrity_mismatch","Submitted review refers to a different bound claim or basis.",field);
        D.Require(store.Find(lease.RunId)!=null,"review.run_incomplete","A completed Core run is required.","agentRunId");
        var attestation=Get(lease.RunId,"AgentRunAttestation");
        D.Require(D.Text(attestation,"status")=="completed"&&D.Text(attestation,"reviewAssignmentId")==lease.AssignmentId&&
            SameBasis(attestation,a,"reviewerProfileId")&&SameBasis(attestation,a,"inputFingerprint"),
            "review.run_incomplete","Run attestation is incomplete or belongs to another input.","runAttestationRef");
        D.Require(D.Text(attestation,"modelIdentityStatus")!="mismatch"&&
            (!D.Flag(a,"fixedModel")||D.Text(attestation,"modelIdentityStatus")=="verified"),
            "review.model_identity","The actual provider model does not satisfy the installed policy.","actualModel");
        KnowledgeContract.Record("ReviewResult",result);
        D.Require(D.Hash(result)==D.Text(attestation,"outputSha256"),"review.output_mismatch","Opinion differs from the attested model output.","output");

        Map[] reads,calls;
        CompleteReviewReads(lease,out reads,out calls);
        D.Require(D.Strings(attestation,"readEventRefs").SequenceEqual(reads.Select(r=>D.Text(r,"readEventId")))&&
            D.Strings(attestation,"toolInvocationRefs").SequenceEqual(calls.Select(r=>D.Text(r,"toolInvocationId"))),
            "review.run_incomplete","Attestation does not cover the run's registered tool and read events.","runAttestationRef");
        var revision=Get(D.Text(a,"claimRevisionId"),"ClaimRevision");
        var claim=Get(D.Text(revision,"claimId"),"Claim");
        var findings=D.Maps(result,"findings").ToArray();
        var refs=D.Strings(result,"evidenceRefs");
        var links=D.Maps(revision,"evidenceLinks").ToArray();
        var reread=new Dictionary<string,string>(StringComparer.Ordinal);
        D.Require(refs.Distinct().Count()==refs.Length&&
            new HashSet<string>(refs,StringComparer.Ordinal).SetEquals(findings.Select(f=>D.Text(f,"evidenceId"))),
            "review.evidence_required","Every cited evidence item must be described in the findings.","evidenceRefs");
        foreach(var f in findings){
            string id=D.Text(f,"evidenceId");
            var allowed=ReviewReadSource(a,id);
            var read=reads.SingleOrDefault(r=>D.Text(r,"evidenceId")==id);
            D.Require(read!=null,"review.read_required","Cited evidence was not freshly read by this reviewer.","evidenceRefs");
            string text;
            if(!reread.TryGetValue(id,out text)){text=ReviewReadContent(allowed);reread.Add(id,text);}
            D.Require(D.Text(read,"contentHash")==ReviewCrypto.TextHash(text)&&
                text.IndexOf(D.Text(f,"quote"),StringComparison.Ordinal)>=0,
                "review.quote_mismatch","Finding quotes must occur verbatim in the authorized read.","findings.quote");
            D.Require(links.Any(l=>D.Text(l,"evidenceId")==id&&D.Text(l,"role")==D.Text(f,"relation")&&
                D.Text(l,"obligation")==D.Text(f,"obligation")),
                "review.finding_unbound","Finding is outside the precise revision's evidence purpose or obligation.","findings");
        }
        string verdict=D.Text(result,"verdict");
        if(verdict!="inconclusive"){
            string relation=verdict=="supported"?"supports":"contradicts";
            var obligations=D.Strings(PredicateSpec(D.MapAt(claim,"statement")),"obligations");
            D.Require(obligations.All(o=>findings.Any(f=>D.Text(f,"relation")==relation&&
                D.Text(f,"obligation")==o&&D.Text(f,"coverage")=="direct")),
                "review.direct_evidence_required","A decisive opinion requires quoted, direct evidence for each declared obligation.","findings");
            var scope=D.MapAt(claim,"scope");
            bool unprovenCondition=D.Maps(scope,"conditions").Any(cn=>D.Text(cn,"state")=="unknown");
            bool needsQualification=D.Text(D.MapAt(scope,"configuration"),"state")=="known"||
                D.Maps(scope,"conditions").Any(cn=>D.Text(cn,"state")=="known");
            D.Require(!unprovenCondition&&(!needsQualification||findings.Any(f=>D.Text(f,"relation")=="qualifies"&&D.Text(f,"coverage")=="direct"))&&
                ReviewInputs(revision).Premises.All(p=>D.Text(p,"state")=="supported"),
                "review.scope_unproven","Decisive opinions need a qualified scope and supported hard prerequisites.","findings");
        }
        string opinionId=D.Id("AgentReviewOpinion/1",project.RootId,lease.AssignmentId,lease.RunId);
        var opinion=D.Obj("schemaVersion",1,"opinionId",opinionId,"reviewAssignmentId",lease.AssignmentId,"agentRunId",lease.RunId,
            "claimRevisionId",D.Text(a,"claimRevisionId"),"claimRevisionFingerprint",D.Text(a,"claimRevisionFingerprint"),
            "evidenceSetFingerprint",D.Text(a,"evidenceSetFingerprint"),"reviewerProfileId",D.Text(a,"reviewerProfileId"),
            "reviewPolicyId",D.Text(a,"reviewPolicyId"),"reviewPolicyVersion",D.Int(a,"reviewPolicyVersion"),
            "runAttestationRef",lease.RunId,"projectScope",D.Text(a,"projectScope"),"verdict",verdict,"rationale",D.Text(result,"rationale"),
            "findings",findings,"evidenceRefs",refs,"createdAt",ReviewCrypto.Timestamp(now));
        Add(ReviewOpinions,opinionId,"AgentReviewOpinion",opinion);
        Change("review_grant_consumed",lease.GrantId,D.Obj("opinionId",opinionId,"consumedAt",ReviewCrypto.Timestamp(now)));
        Change("review_submitted",lease.AssignmentId,D.Obj("opinionId",opinionId,"agentRunId",lease.RunId));
        return opinion;
    }
    void ReviewScope(Map revision,string scope){
        var claim=Get(D.Text(revision,"claimId"),"Claim");
        D.Require(ClaimScope(claim)==scope,"reference.cross_project","Review query is outside the requested project scope.","scope");
    }
    Map OpinionView(Map opinion){
        var view=new Map(opinion,StringComparer.Ordinal);
        var assignment=Get(D.Text(opinion,"reviewAssignmentId"),"ReviewAssignment");
        view["validity"]=ReviewCurrent(assignment)?"current":"stale";
        view["runAttestation"]=Get(D.Text(opinion,"runAttestationRef"),"AgentRunAttestation");
        return view;
    }
    Map GetOpinion(string id,string scope){
        var opinion=Get(id,"AgentReviewOpinion");
        D.Require(D.Text(opinion,"projectScope")==scope,"reference.cross_project","Opinion is outside the requested project scope.","scope");
        return OpinionView(opinion);
    }
    IEnumerable<Map> Opinions(string revision,string scope){
        ReviewScope(Get(revision,"ClaimRevision"),scope);
        return store.Of(ReviewOpinions).Select(Data).Where(o=>D.Text(o,"claimRevisionId")==revision&&D.Text(o,"projectScope")==scope);
    }
    Map ReviewSummary(string revision,string scope){
        var opinions=Opinions(revision,scope).Select(OpinionView).ToArray();
        bool staleAssignment=store.Of(ReviewAssignments).Select(Data)
            .Any(a=>D.Text(a,"claimRevisionId")==revision&&D.Text(a,"projectScope")==scope&&!ReviewCurrent(a));
        var current=opinions.Where(o=>D.Text(o,"validity")=="current"&&D.Text(o,"reviewPolicyId")==ReviewProfile.Policy&&
            D.Int(o,"reviewPolicyVersion")==ReviewProfile.PolicyVersion)
            .GroupBy(o=>D.Text(o,"reviewerProfileId"),StringComparer.Ordinal).Select(g=>g.First())
            .GroupBy(o=>D.Text(o,"agentRunId"),StringComparer.Ordinal).Select(g=>g.First()).ToArray();
        var verdicts=new HashSet<string>(current.Select(o=>D.Text(o,"verdict")),StringComparer.Ordinal);
        string state=current.Length==0?(staleAssignment||opinions.Length>0?"stale":"not_reviewed"):
            current.Length==1?"awaiting_independent_review":
            verdicts.Contains("supported")&&verdicts.Contains("contradicted")?"disputed":
            verdicts.Contains("inconclusive")?"inconclusive":
            verdicts.Contains("supported")?"provisionally_supported":"provisionally_contradicted";
        var result=D.Obj("schemaVersion",1,"projectId",project.RootId,"projectScope",scope,"claimRevisionId",revision,
            "reviewPolicyId",ReviewProfile.Policy,"reviewPolicyVersion",ReviewProfile.PolicyVersion,
            "status",state,"independentReviewerCount",current.Length,
            "opinionRefs",current.Select(o=>D.Text(o,"opinionId")).ToArray(),
            "historicalOpinionRefs",opinions.Select(o=>D.Text(o,"opinionId")).ToArray(),
            "reviewers",current.Select(o=>D.Obj("reviewerProfileId",D.Text(o,"reviewerProfileId"),"agentRunId",D.Text(o,"agentRunId"),
                "provider",D.Text(D.MapAt(o,"runAttestation"),"provider"),"actualModel",D.Get(D.MapAt(o,"runAttestation"),"actualModel"))).ToArray());
        KnowledgeContract.Record("ReviewSummary",result);
        return result;
    }
}
}
