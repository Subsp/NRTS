using System;
using System.Linq;
using System.Collections.Generic;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    const string HypothesisEvaluations="hypothesis-evaluations";
    sealed class HypothesisDecision {
        internal string Verdict,Reason;
        internal Map[] Obligations,Supporting,Contradicting,Reviews,Rules;
    }
    static bool ExactHypothesisClaim(Map hypothesis,Map claim){
        var proposition=D.MapAt(hypothesis,"proposition");
        var statement=D.MapAt(claim,"statement");
        return V2(claim)&&D.Json(D.Get(claim,"scope"))==D.Json(D.Get(proposition,"scope"))&&
            D.Json(D.Get(statement,"subject"))==D.Json(D.Get(proposition,"subjectRef"))&&
            D.Json(D.Get(statement,"object"))==D.Json(D.Get(proposition,"objectRef")??D.Get(proposition,"literalValue"))&&
            D.Json(D.Get(statement,"predicate"))==D.Json(D.Get(proposition,"predicate"))&&D.Json(D.Get(statement,"qualifiers"))==D.Json(D.Get(proposition,"qualifiers"));
    }
    Map DirectHypothesisResult(Map hypothesis,HypothesisEvaluationBasis basis){
        string validator=D.Text(basis.Rule,"directVerifier");
        if(validator.Length==0)return null;
        var proposition=D.MapAt(hypothesis,"proposition");
        var engineering=HypothesisEngineering(hypothesis);
        var subject=D.MapAt(proposition,"subjectRef");
        var target=D.Get(proposition,"objectRef") as Map??D.MapAt(proposition,"literalValue");
        if(validator=="distinct_project_records/1"){
            var scope=D.Text(engineering,"projectScope");
            string left=D.Text(subject,"id"),right=D.Text(target,"id");
            if(left==right||D.Text(subject,"kind")!="project_object"||D.Text(target,"kind")!="project_object"||
                !project.KnowledgeProjectRef(scope,"@id:"+left)||!project.KnowledgeProjectRef(scope,"@id:"+right))return null;
            return D.Obj("ruleId",validator,"result","supported","projectObjectRefs",new[]{left,right},"factRefs",new Map[0]);
        }
        // The independent B2 validators do not prove a named configuration or external conditions.
        if(D.Text(D.MapAt(engineering,"configuration"),"state")=="known"||
            D.Maps(engineering,"conditions").Any(c=>D.Text(c,"state")!="not_applicable")||
            (validator!="native_path/1"&&D.MapAt(proposition,"qualifiers").Count>0))return null;
        var facts=new List<Map>();
        foreach(var link in basis.Links){
            string usage=D.Text(link.Link,"usage");
            if((usage!="supports"&&usage!="contradicts")||link.ScopeInvalid||link.Scope==null||!link.Readable||link.Currentness!="current"||
                link.Native==null||!link.Verifications.Any(v=>D.Text(v,"policyVersion")==SourcePolicy&&D.Text(v,"result")=="verified"))continue;
            var fact=new Map(D.MapAt(link.Native,"fact"),StringComparer.Ordinal);
            if(D.Text(fact,"validationStatus")!="verified")continue;
            fact["snapshotId"]=SnapshotId(link.Evidence);
            fact["subjectEntity"]=D.Maps(D.MapAt(link.Native,"package"),"entities").SingleOrDefault(e=>D.Text(e,"id")==D.Text(fact,"subjectRef"));
            facts.Add(fact);
        }
        var statement=D.Obj("subject",subject,"object",target,"qualifiers",D.Get(proposition,"qualifiers"));
        var proof=new List<Map>();string verdict=Prove(statement,validator,facts,proof);
        if(verdict=="inconclusive")return null;
        return D.Obj("ruleId",validator,"result",verdict,"factRefs",Set(proof.Select(f=>D.Obj("factId",D.Text(f,"factId"),
            "snapshotId",D.Text(f,"snapshotId"),"nativeMemberRef",D.Text(f,"nativeMemberRef")))));
    }
    static string HypothesisVerdict(bool executable,bool reviewDispute,bool positive,bool negative,bool complete){
        if(!executable)return "unassessed";
        if(reviewDispute||positive&&negative)return "disputed";
        if(negative)return "provisionally_refuted";
        return positive&&complete?"provisionally_supported":"inconclusive";
    }
    HypothesisDecision DecideHypothesis(Map revision,Map hypothesis,HypothesisEvaluationBasis basis){
        bool executable=basis.Failure==null&&basis.Rule!=null&&!basis.Links.Any(l=>l.ScopeInvalid);
        var obligations=D.Maps(revision,"evidenceObligations").ToArray();
        var results=executable?AssessHypothesisObligations(revision,hypothesis,basis.Links,basis.Premises):
            obligations.Select(o=>ObligationResult(D.Text(o,"obligationId"),"invalid","evaluation_input_not_executable")).ToArray();
        var exact=basis.Premises.Where(p=>ExactHypothesisClaim(hypothesis,p.Claim)).ToArray();
        var support=Set(exact.SelectMany(p=>p.CurrentAssessments.Where(a=>D.Text(a,"verdict")=="supported").Select(AssessmentReference)));
        var contradict=D.Flag(basis.Rule,"allowsExactAssessmentRefutation")?
            Set(exact.SelectMany(p=>p.CurrentAssessments.Where(a=>D.Text(a,"verdict")=="contradicted").Select(AssessmentReference))):new Map[0];
        var direct=executable?DirectHypothesisResult(hypothesis,basis):null;
        bool positive=support.Length>0||D.Text(direct,"result")=="supported";
        bool negative=contradict.Length>0||D.Text(direct,"result")=="contradicted";
        var satisfied=new HashSet<string>(results.Where(r=>D.Text(r,"status")=="satisfied").Select(r=>D.Text(r,"obligationId")),StringComparer.Ordinal);
        var requiredTypes=D.Strings(basis.Rule,"requiredObligationTypes");
        bool covered=obligations.Where(o=>D.Flag(o,"mandatory")).All(o=>satisfied.Contains(D.Text(o,"obligationId")))&&
            requiredTypes.All(t=>obligations.Any(o=>D.Text(o,"requirementType")==t&&satisfied.Contains(D.Text(o,"obligationId"))));
        bool premisesReady=D.Maps(revision,"premiseClaimRevisionRefs").All(reference=>basis.Premises.Any(p=>
            D.Text(p.Reference,"id")==D.Text(reference,"id")&&Verdicts(p.CurrentAssessments)=="supported"));
        bool reviewDispute=basis.Premises.Any(p=>D.Text(p.Review,"status")=="disputed");
        string verdict=HypothesisVerdict(executable,reviewDispute,positive,negative,covered&&premisesReady&&(!D.Flag(basis.Rule,"requiresExactAssessment")||support.Length>0));
        string reason=verdict=="unassessed"?(basis.Failure??(basis.Rule==null?"no_executable_registered_policy":"scope_conflict")):
            verdict=="disputed"?(reviewDispute?"current_exact_review_dispute":"deterministic_support_and_refutation"):
            verdict=="provisionally_refuted"?"current_exact_direct_refutation":verdict=="provisionally_supported"?"mandatory_obligations_and_proof_met":
            "missing_or_inconclusive_deterministic_basis";
        return new HypothesisDecision{Verdict=verdict,Reason=reason,Obligations=results,Supporting=support,Contradicting=contradict,
            Reviews=Set(basis.Premises.Select(p=>p.ReviewReference)),Rules=direct==null?new Map[0]:new[]{direct}};
    }
    static Map HypothesisEvaluationView(Map record,HypothesisEvaluationBasis current){
        bool available=current.Failure==null;
        return D.Obj("evaluation",record,"currentness",available?(D.Text(record,"inputFingerprint")==current.Fingerprint?"current":"stale"):"unavailable",
            "currentInputFingerprint",available?current.Fingerprint:null);
    }
    Map EvaluateHypothesis(Map args){
        Map issue;
        var hypothesis=ScopedDurableHypothesis(args,D.Text(args,"hypothesisId"),out issue);
        var view=DurableHypothesisView(hypothesis,issue);CheckExactHypothesisWrite(args,hypothesis,view);
        var revision=SelectHypothesisRevision(view,D.Text(args,"revisionId"));
        var basis=CollectHypothesisEvaluation(hypothesis,revision,issue);string fingerprint=basis.Fingerprint;
        string id=D.Id("HypothesisEvaluation/1",project.RootId,D.Text(revision,"hypothesisRevisionId"),fingerprint);
        if(store.Find(id)!=null){
            NoMutation=true;
            return HypothesisEvaluationView(Get(id,"HypothesisEvaluation"),basis);
        }
        var decision=DecideHypothesis(revision,hypothesis,basis);
        var record=D.Obj("schemaVersion",1,"hypothesisEvaluationId",id,"projectId",project.RootId,"hypothesisId",D.Text(hypothesis,"hypothesisId"),
            "hypothesisRevisionId",D.Text(revision,"hypothesisRevisionId"),"hypothesisRevisionFingerprint",D.Text(revision,"contentFingerprint"),
            "issueId",D.Text(issue,"issueId"),"issueOccurrenceFingerprint",D.Text(issue,"occurrenceFingerprint"),"inputFingerprint",fingerprint,"inputManifest",basis.Manifest,
            "evaluationPolicyId",D.Text(basis.Manifest,"evaluationPolicyId"),"evaluationPolicyVersion",D.Int(basis.Manifest,"evaluationPolicyVersion"),
            "verdict",decision.Verdict,"obligationResults",decision.Obligations,"supportingClaimAssessmentRefs",decision.Supporting,
            "contradictingClaimAssessmentRefs",decision.Contradicting,"reviewSummaryRefs",decision.Reviews,"directRuleFindings",decision.Rules,
            "findings",new[]{decision.Reason},"createdAt",D.Utc());
        Add(HypothesisEvaluations,id,"HypothesisEvaluation",record);
        Change("hypothesis_evaluation_added",D.Text(hypothesis,"hypothesisId"),D.Obj("hypothesisEvaluationId",id,"hypothesisRevisionId",D.Text(revision,"hypothesisRevisionId")));
        return HypothesisEvaluationView(record,basis);
    }
    Map ReadHypothesisEvaluationRecord(Map record,Map hypothesis,Map issue,Map view){
        var revision=SelectHypothesisRevision(view,D.Text(record,"hypothesisRevisionId"));
        string fingerprint=D.Id(HypothesisEvaluationInputDomain,D.Get(record,"inputManifest"));
        D.Require(D.Text(record,"projectId")==project.RootId&&D.Text(record,"hypothesisId")==D.Text(hypothesis,"hypothesisId")&&
            D.Text(record,"issueId")==D.Text(issue,"issueId")&&D.Text(record,"issueOccurrenceFingerprint")==D.Text(issue,"occurrenceFingerprint")&&
            D.Text(record,"hypothesisRevisionFingerprint")==D.Text(revision,"contentFingerprint")&&D.Text(record,"inputFingerprint")==fingerprint&&
            D.Text(record,"hypothesisEvaluationId")==D.Id("HypothesisEvaluation/1",project.RootId,D.Text(revision,"hypothesisRevisionId"),fingerprint),
            "store.corrupt","Stored hypothesis evaluation has inconsistent identity or scope.","id");
        return HypothesisEvaluationView(record,CollectHypothesisEvaluation(hypothesis,revision,issue));
    }
    Map ReadHypothesisEvaluation(Map args){
        AssertHypothesisProject(args);
        var record=Get(D.Text(args,"id"),"HypothesisEvaluation");Map issue;
        var hypothesis=ScopedDurableHypothesis(args,D.Text(record,"hypothesisId"),out issue);
        return ReadHypothesisEvaluationRecord(record,hypothesis,issue,DurableHypothesisView(hypothesis,issue));
    }
    Map ListHypothesisEvaluations(Map args){
        string id=D.Text(args,"hypothesisId"),revisionId=D.Text(args,"revisionId");Map issue;
        var hypothesis=ScopedDurableHypothesis(args,id,out issue);var view=DurableHypothesisView(hypothesis,issue);
        if(revisionId.Length>0)SelectHypothesisRevision(view,revisionId);
        var rows=store.Of(HypothesisEvaluations).Select(Data).Where(r=>D.Text(r,"hypothesisId")==id&&
            (revisionId.Length==0||D.Text(r,"hypothesisRevisionId")==revisionId)).Reverse();
        var page=Page(rows,args,32);
        page["items"]=D.Maps(page,"items").Select(r=>ReadHypothesisEvaluationRecord(r,hypothesis,issue,view)).ToArray();
        return page;
    }
}
}
