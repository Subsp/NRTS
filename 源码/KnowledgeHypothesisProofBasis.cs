using System;
using System.Collections.Generic;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    sealed class HypothesisLinkBasis {
        internal Map Link,Evidence,Native,Scope;
        internal Map[] Verifications;
        internal string Currentness;
        internal bool Readable,ScopeInvalid;
    }
    sealed class HypothesisPremiseBasis {
        internal Map Reference,Claim,Revision,Review,ReviewReference;
        internal Map[] CurrentAssessments,Assessments,CurrentOpinions;
        internal string EvidenceFingerprint,PremiseFingerprint;
    }
    HypothesisLinkBasis[] CollectHypothesisLinks(Map revision,Map hypothesis,Map issue){
        return D.Maps(revision,"evidenceLinks").Select(link=>{
            var evidence=HypothesisEvidenceRecord(D.MapAt(link,"evidenceRef"),"Evidence");
            string currentness=Currentness(evidence,"");bool readable;
            var native=ReadableLinkSource(evidence,currentness,out readable);
            var row=new HypothesisLinkBasis{Link=link,Evidence=evidence,Native=native,Currentness=currentness,Readable=readable,
                Verifications=D.Maps(link,"verificationRefs").Select(r=>HypothesisEvidenceProof(evidence,r)).ToArray()};
            try{row.Scope=ResolveLinkScope(evidence,link,hypothesis,issue,native);}
            catch(KnowledgeError error){
                if(error.Code!="reference.cross_project"&&error.Code!="hypothesis.evidence_scope")throw;
                row.ScopeInvalid=true;
            }
            return row;
        }).ToArray();
    }
    void CheckHypothesisPremiseDepth(Map revision,int remaining,HashSet<string> path){
        string id=D.Text(revision,"claimRevisionId");
        D.Require(remaining>=0&&path.Add(id),"hypothesis.premise_budget","Claim premise depth exceeded or contains a cycle.","premiseClaimRevisionRefs");
        foreach(string parent in PremiseIds(revision).Distinct(StringComparer.Ordinal))
            CheckHypothesisPremiseDepth(Get(parent,"ClaimRevision"),remaining-1,path);
        path.Remove(id);
    }
    HypothesisPremiseBasis[] CollectHypothesisPremises(Map revision,Map hypothesis,Map issue,int maxDepth){
        var scope=D.Obj("projectScope",IssueProjectScope(issue),"engineeringScope",HypothesisEngineering(hypothesis));
        var refs=Set(D.Maps(revision,"premiseClaimRevisionRefs").Concat(D.Maps(revision,"evidenceObligations")
            .SelectMany(o=>D.Maps(o,"requiredClaimRevisionRefs"))));
        var result=new List<HypothesisPremiseBasis>();
        foreach(var reference in refs){
            var pinned=IssueRef(reference,scope);string id=D.Text(pinned,"id");
            D.Require(D.Text(pinned,"kind")=="claim_revision","reference.type_mismatch","Exact claim revision required.","premiseClaimRevisionRefs");
            var row=Get(id,"ClaimRevision");
            CheckHypothesisPremiseDepth(row,maxDepth,new HashSet<string>(StringComparer.Ordinal));
            var claim=Get(D.Text(row,"claimId"),"Claim");
            var assessments=Assessments(id).Where(V2).ToArray();
            var active=assessments.Where(a=>AssessmentCurrent(a,new HashSet<string>(StringComparer.Ordinal))).ToArray();
            var basis=ReviewInputs(row);var summary=ReviewSummary(id,IssueProjectScope(issue));
            var currentOpinions=D.Strings(summary,"opinionRefs").Select(oid=>Get(oid,"AgentReviewOpinion")).ToArray();
            var policy=D.Text(summary,"reviewPolicyId");long version=D.Int(summary,"reviewPolicyVersion");
            D.Require(currentOpinions.All(o=>D.Text(store.Find(D.Text(o,"opinionId")),"projectId")==project.RootId&&
                D.Text(o,"projectScope")==IssueProjectScope(issue)&&D.Text(o,"claimRevisionId")==id&&
                D.Text(o,"claimRevisionFingerprint")==RevisionFingerprint(row)&&D.Text(o,"evidenceSetFingerprint")==basis.EvidenceFingerprint&&
                D.Text(o,"reviewPolicyId")==policy&&D.Int(o,"reviewPolicyVersion")==version),
                "hypothesis.review_binding","Current opinion does not match the precise claim and evidence set.","premiseClaimRevisionRefs");
            // ReviewSummary is a projection. Pin its observable result and exact current input set without changing its public contract.
            var summaryRef=D.Obj("kind","review_summary","id",D.Id("HypothesisReviewSummary/1",project.RootId,id,basis.EvidenceFingerprint,policy,version),
                "fingerprint",D.Id("HypothesisReviewSummaryContent/1",summary,basis.EvidenceFingerprint,Set(currentOpinions.Select(o=>
                    D.Obj("id",D.Text(o,"opinionId"),"fingerprint",D.Hash(o))))));
            result.Add(new HypothesisPremiseBasis{Reference=pinned,Claim=claim,Revision=row,Assessments=assessments,CurrentAssessments=active,
                Review=summary,ReviewReference=summaryRef,CurrentOpinions=currentOpinions,EvidenceFingerprint=basis.EvidenceFingerprint,PremiseFingerprint=basis.PremiseFingerprint});
        }
        return result.ToArray();
    }
    static Map AssessmentReference(Map a){
        return D.Obj("kind","claim_assessment","id",D.Text(a,"assessmentId"),"fingerprint",D.Hash(a));
    }
    static bool ObservationEquals(Map observations,string field,string actual){
        return !observations.ContainsKey(field)||D.Text(observations,field)==actual;
    }
    static bool MatchesObligationObservation(Map rule,Map obligation,HypothesisLinkBasis link,Map hypothesis,HypothesisPremiseBasis[] premises){
        var obs=D.MapAt(obligation,"requiredObservations");var fact=D.MapAt(link.Native,"fact");
        string predicate=D.Text(fact,"predicate"),sub=D.Text(fact,"subjectRef"),obj=D.Text(fact,"objectRef");
        string id=D.Text(link.Evidence,"evidenceId");
        switch(D.Text(rule,"observationVerifierId")){
            case "source_statement/1":return obs.ContainsKey("contentHash")&&D.Text(obs,"contentHash")==D.Text(link.Evidence,"contentHash");
            case "native_member/1":return ObservationEquals(obs,"memberKind",D.Text(link.Scope,"memberKind"))&&
                ObservationEquals(obs,"nativeMemberId",D.Text(link.Scope,"nativeMemberId"));
            case "native_parent/1":
                var proposition=D.MapAt(hypothesis,"proposition");
                string subject=D.Text(D.MapAt(proposition,"subjectRef"),"id"),target=D.Text(D.MapAt(proposition,"objectRef"),"id");
                return predicate=="nativeMemberParent"&&D.Text(D.MapAt(proposition,"predicate"),"id")=="structure.parent"&&
                    sub==subject&&obj==target&&ObservationEquals(obs,"subjectRef",sub)&&ObservationEquals(obs,"objectRef",obj);
            case "native_terminal/1":return (predicate=="componentOwnsPad"||predicate=="componentHasPin")&&
                ObservationEquals(obs,"subjectRef",sub)&&ObservationEquals(obs,"objectRef",obj);
            case "native_net/1":return predicate=="padOnNet"&&ObservationEquals(obs,"subjectRef",sub)&&ObservationEquals(obs,"objectRef",obj);
            case "claim_assessment/1":
            case "independent_review/1":return premises.Any(p=>D.Maps(p.Revision,"evidenceLinks").Any(l=>D.Text(l,"evidenceId")==id));
            default:return false;
        }
    }
    static Map ObligationResult(string id,string status,string reason,IEnumerable<Map> evidence=null,IEnumerable<Map> verifications=null,
        IEnumerable<Map> assessments=null,IEnumerable<Map> reviews=null){
        return D.Obj("obligationId",id,"status",status,"reasonCodes",new[]{reason},"findings",new string[0],
            "matchedEvidenceRefs",Set(evidence??new Map[0]),"matchedVerificationRefs",Set(verifications??new Map[0]),
            "matchedClaimAssessmentRefs",Set(assessments??new Map[0]),"matchedReviewSummaryRefs",Set(reviews??new Map[0]));
    }
    Map[] AssessHypothesisObligations(Map revision,Map hypothesis,HypothesisLinkBasis[] links,HypothesisPremiseBasis[] premises){
        var results=new List<Map>();var used=new HashSet<string>(StringComparer.Ordinal);var exclusive=new HashSet<string>(StringComparer.Ordinal);
        var obligations=D.Maps(revision,"evidenceObligations").OrderBy(o=>D.Flag(RequirementSpec(o),"allowEvidenceReuse"))
            .ThenBy(o=>D.Text(o,"obligationId"),StringComparer.Ordinal);
        foreach(var obligation in obligations){
            var rule=RequirementSpec(obligation);string id=D.Text(obligation,"obligationId");
            var result=AssessHypothesisObligation(id,rule,obligation,hypothesis,links,premises,used,exclusive);
            results.Add(result);
        }
        return results.OrderBy(r=>D.Text(r,"obligationId"),StringComparer.Ordinal).ToArray();
    }
    Map AssessHypothesisObligation(string id,Map rule,Map obligation,Map hypothesis,HypothesisLinkBasis[] links,HypothesisPremiseBasis[] premises,
        HashSet<string> used,HashSet<string> exclusive){
        string stage=D.Text(HypothesisEngineering(hypothesis),"engineeringStage"),type=D.Text(rule,"requirementType");
        if(stage=="designed"&&(type=="assembly_record"||type=="physical_label"||type=="test_record"))
            return ObligationResult(id,"not_applicable","registered_hardware_stage_only");
        if(D.Flag(rule,"requiresHuman")||D.Text(rule,"observationVerifierId").Length==0)
            return ObligationResult(id,"requires_human","no_automatic_observation_verifier");
        var refs=new HashSet<string>(D.Maps(obligation,"requiredClaimRevisionRefs").Select(r=>D.Text(r,"id")),StringComparer.Ordinal);
        var required=premises.Where(p=>refs.Contains(D.Text(p.Reference,"id"))).ToArray();
        var predicates=required.Select(p=>D.MapAt(D.MapAt(p.Claim,"statement"),"predicate"))
            .Concat(new[]{D.MapAt(D.MapAt(hypothesis,"proposition"),"predicate")}).Select(D.Json).ToArray();
        if(!D.Maps(obligation,"requiredPredicates").All(r=>predicates.Contains(D.Json(r))))
            return ObligationResult(id,"invalid","required_predicate_does_not_bind");
        if(required.Length!=refs.Count||required.Any(p=>Verdicts(p.CurrentAssessments)!="supported"))
            return ObligationResult(id,required.Any(p=>p.Assessments.Length>0&&p.CurrentAssessments.Length==0)?"stale":"unsatisfied","precise_supported_claim_required");
        if(D.Flag(rule,"requiresReviewSummary")&&required.Any(p=>D.Text(p.Review,"status")!="provisionally_supported"))
            return ObligationResult(id,required.Any(p=>D.Text(p.Review,"status")=="stale")?"stale":"unsatisfied","precise_independent_review_required");
        var acceptedKinds=D.Strings(rule,"allowedSourceKinds");var kinds=D.Strings(obligation,"requiredSourceKinds");
        var usages=D.Strings(rule,"acceptedEvidenceLinkUsages");bool native=D.Strings(rule,"allowedScopeRules").Contains("native_design_member");
        bool reusable=D.Flag(rule,"allowEvidenceReuse"),invalid=false,stale=false;
        var matched=new SortedDictionary<string,HypothesisLinkBasis>(StringComparer.Ordinal);
        var verifications=new List<Map>();
        foreach(var link in links){
            string kind=D.Text(link.Evidence,"sourceKind"),evidenceId=D.Text(link.Evidence,"evidenceId");
            if(!usages.Contains(D.Text(link.Link,"usage"))||!acceptedKinds.Contains(kind)||(kinds.Length>0&&!kinds.Contains(kind))||
                exclusive.Contains(evidenceId)||(!reusable&&used.Contains(evidenceId)))continue;
            if(link.ScopeInvalid){invalid=true;continue;}
            var named=link.Verifications.Where(v=>D.Text(v,"policyVersion")==D.Text(obligation,"requiredVerificationPolicy")).ToArray();
            if(named.Length==0)continue;
            var verified=named.Where(v=>D.Text(v,"result")=="verified").ToArray();
            if(link.Currentness!="current"||named.Any(v=>D.Text(v,"result")=="unavailable")&&verified.Length==0){stale=true;continue;}
            if(verified.Length==0||!link.Readable||link.Scope==null||(native&&D.Text(link.Scope,"kind")!="native_design_member"))continue;
            if(!MatchesObligationObservation(rule,obligation,link,hypothesis,required)||matched.ContainsKey(evidenceId))continue;
            matched.Add(evidenceId,link);
            verifications.AddRange(verified.Select(v=>D.Obj("kind","evidence_verification","id",D.Text(v,"verificationId"),"fingerprint",D.Hash(v))));
            if(matched.Count==D.Int(obligation,"minimumEvidenceCount"))break;
        }
        bool enough=matched.Count==D.Int(obligation,"minimumEvidenceCount");
        if(enough){used.UnionWith(matched.Keys);if(!reusable)exclusive.UnionWith(matched.Keys);}
        string status=enough?"satisfied":invalid?"invalid":stale?"stale":"unsatisfied";
        return ObligationResult(id,status,enough?"registered_conditions_met":invalid?"scope_mismatch":stale?"source_or_verification_stale":"insufficient_distinct_evidence",
            matched.Values.Select(l=>D.MapAt(l.Link,"evidenceRef")),verifications,required.SelectMany(p=>p.CurrentAssessments.Where(a=>D.Text(a,"verdict")=="supported")
                .Select(AssessmentReference)),D.Flag(rule,"requiresReviewSummary")?required.Select(p=>p.ReviewReference):new Map[0]);
    }
    static Map SelectHypothesisRevision(Map view,string id){
        var revision=id.Length==0?D.MapAt(view,"head"):D.Maps(view,"revisionHistory").SingleOrDefault(r=>D.Text(r,"hypothesisRevisionId")==id);
        D.Require(revision!=null,"reference.not_found","The revision is not part of the scoped hypothesis.","revisionId");
        return revision;
    }
    Map ReadHypothesisObligations(Map args){
        Map issue;
        var hypothesis=ScopedDurableHypothesis(args,D.Text(args,"hypothesisId"),out issue);
        var revision=SelectHypothesisRevision(DurableHypothesisView(hypothesis,issue),D.Text(args,"revisionId"));
        var links=CollectHypothesisLinks(revision,hypothesis,issue);var premises=CollectHypothesisPremises(revision,hypothesis,issue,16);
        return D.Obj("hypothesisRevisionId",D.Text(revision,"hypothesisRevisionId"),"registryFingerprint",D.Get(RequirementRegistry(),"fingerprint"),
            "evidenceObligations",D.Get(revision,"evidenceObligations"),"obligationResults",AssessHypothesisObligations(revision,hypothesis,links,premises));
    }
}
}
