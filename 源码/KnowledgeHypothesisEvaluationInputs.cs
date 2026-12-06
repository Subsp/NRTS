using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    static readonly Map[] HypothesisEvaluationPolicies={
        EvaluationPolicy("identity_mapping",EvaluationRule("identity.same_entity",null,true,"exact_source_statement"),
            EvaluationRule("identity.distinct_project_records","distinct_project_records/1",false),EvaluationRule("design.represents",null,true,"exact_source_statement")),
        EvaluationPolicy("parent_membership",EvaluationRule("structure.parent","native_parent/1",false,"native_parent_link"),
            EvaluationRule("structure.no_declared_parent",null,false,"native_parent_link")),
        EvaluationPolicy("version_applicability",EvaluationRule("design.has_declared_label","native_label/1",false,"native_member_identity"),
            EvaluationRule("revision.applies_to",null,true,"assembly_record")),
        EvaluationPolicy("interface_mapping",EvaluationRule("interface.specified_mate",null,true,"interface_pin_mapping"),
            EvaluationRule("interface.observed_mate",null,true,"interface_pin_mapping","assembly_record"),EvaluationRule("interface.has_role",null,true,"interface_pin_mapping")),
        EvaluationPolicy("design_connectivity",EvaluationRule("connectivity.same_net","native_same_net/1",false,"native_net_membership"),
            EvaluationRule("connectivity.design_path","native_path/1",false,"native_net_membership","native_pin_or_pad_mapping")),
        EvaluationPolicy("configuration_explanation",EvaluationRule("system.implements",null,true,"assembly_record","test_record"),
            EvaluationRule("revision.applies_to",null,true,"assembly_record"),EvaluationRule("evidence.scope_explains",null,true,"exact_source_statement")),
        EvaluationPolicy("evidence_explanation",EvaluationRule("evidence.scope_explains",null,true,"exact_source_statement"),
            EvaluationRule("system.implements",null,true,"exact_source_statement")),
        EvaluationPolicy("source_structure_explanation",EvaluationRule("structure.parent","native_parent/1",false,"native_parent_link"),
            EvaluationRule("structure.no_declared_parent",null,false,"native_parent_link"),
            EvaluationRule("design.has_declared_label","native_label/1",false,"native_member_identity"))
    };
    static Map EvaluationRule(string predicate,string native,bool assessment,params string[] required){
        return D.Obj("predicateId",predicate,"predicateVersion",1,"directVerifier",native,"requiresExactAssessment",assessment,
            "requiredObligationTypes",required,"allowsExactAssessmentRefutation",true);
    }
    static Map EvaluationPolicy(string kind,params Map[] rules){
        return D.Obj("policyId","hypothesis."+kind,"policyVersion",1,"supportedHypothesisKinds",new[]{kind},
            "requiredObligationTypes",rules.SelectMany(r=>D.Strings(r,"requiredObligationTypes")).Distinct(StringComparer.Ordinal).OrderBy(x=>x,StringComparer.Ordinal).ToArray(),
            "claimAssessmentRules",rules,"reviewSummaryRules",new[]{"exact_claim_revision_and_current_evidence_set/1"},
            "directContradictionRules",new[]{"exact_claim_statement_and_scope/1","native_same_net/1"},
            "scopeCompatibilityRules",new[]{"exact_engineering_scope/1","native_member_snapshot/1"},
            "conflictRules",new[]{"current_deterministic_support_and_refutation/1","current_exact_review_dispute/1"},
            "allowMultipleSupportedHypotheses",true,"maxEvidenceCount",32,"maxPremiseDepth",16,"enabled",true);
    }
    const string HypothesisEvaluationInputDomain="HypothesisEvaluationInput/1";
    sealed class HypothesisEvaluationBasis {
        internal Map Policy,Rule,Manifest;
        internal HypothesisLinkBasis[] Links=new HypothesisLinkBasis[0];
        internal HypothesisPremiseBasis[] Premises=new HypothesisPremiseBasis[0];
        internal string Failure;
        internal string Fingerprint{get{return D.Id(HypothesisEvaluationInputDomain,Manifest);}}
    }
    static Map ManifestLink(HypothesisLinkBasis row){
        var native=D.MapAt(row.Native,"package");
        return D.Obj("linkId",D.Text(row.Link,"linkId"),"evidenceRef",D.Get(row.Link,"evidenceRef"),"usage",D.Text(row.Link,"usage"),
            "sourceKind",D.Text(row.Evidence,"sourceKind"),"sourceRef",D.Get(row.Evidence,"sourceRef"),"contentHash",D.Text(row.Evidence,"contentHash"),
            "locator",D.Get(row.Evidence,"locator"),"currentness",row.Currentness,"sourceReadable",row.Readable,"scopeInvalid",row.ScopeInvalid,
            "resolvedScopeRef",row.Scope,"nativeFactsFingerprint",D.Get(native,"fingerprint"),"nativeFactId",D.Get(D.MapAt(row.Native,"fact"),"factId"),
            "verifications",Set(row.Verifications.Select(v=>D.Obj("verificationId",D.Text(v,"verificationId"),"fingerprint",D.Hash(v),
                "sourceSnapshotId",D.Text(v,"sourceSnapshotId"),"contentHash",D.Text(v,"contentHash"),"policyVersion",D.Text(v,"policyVersion"),"result",D.Text(v,"result")))));
    }
    static Map ManifestPremise(HypothesisPremiseBasis row){
        var current=new HashSet<string>(row.CurrentAssessments.Select(a=>D.Text(a,"assessmentId")),StringComparer.Ordinal);
        return D.Obj("claimRevisionRef",row.Reference,"claimRevisionFingerprint",D.Get(row.Revision,"contentFingerprint")??D.Get(row.Reference,"fingerprint"),
            "evidenceSetFingerprint",row.EvidenceFingerprint,"premiseSetFingerprint",row.PremiseFingerprint,
            "reviewSummaryRef",row.ReviewReference,"reviewStatus",D.Text(row.Review,"status"),"reviewPolicyId",D.Text(row.Review,"reviewPolicyId"),
            "reviewPolicyVersion",D.Int(row.Review,"reviewPolicyVersion"),"opinions",Set(row.CurrentOpinions.Select(o=>D.Obj("id",D.Text(o,"opinionId"),"fingerprint",D.Hash(o)))),
            "assessments",Set(row.Assessments.Select(a=>{
                string id=D.Text(a,"assessmentId");
                // B2 keys the proof by its exact evidence and premise sets together with the claim revision and rule.
                var inputs=D.Id("HypothesisClaimAssessmentInput/1",D.Text(a,"claimRevisionId"),D.Text(a,"evidenceSetFingerprint"),
                    D.Text(a,"premiseSetFingerprint"),D.Text(a,"policyId"),D.Int(a,"policyVersion"),D.Get(a,"validatorId"));
                return D.Obj("assessmentId",id,"fingerprint",D.Hash(a),"inputFingerprint",inputs,"verdict",D.Text(a,"verdict"),
                    "policyId",D.Text(a,"policyId"),"policyVersion",D.Int(a,"policyVersion"),"ruleId",D.Get(a,"validatorId"),"current",current.Contains(id));
            })));
    }
    HypothesisEvaluationBasis CollectHypothesisEvaluation(Map hypothesis,Map revision,Map issue){
        string kind=D.Text(hypothesis,"hypothesisKind");
        var policy=HypothesisEvaluationPolicies.SingleOrDefault(p=>D.Flag(p,"enabled")&&D.Strings(p,"supportedHypothesisKinds").Contains(kind));
        var predicate=D.MapAt(D.MapAt(hypothesis,"proposition"),"predicate");
        var rule=D.Maps(policy,"claimAssessmentRules").SingleOrDefault(r=>D.Text(r,"predicateId")==D.Text(predicate,"id")&&D.Int(r,"predicateVersion")==D.Int(predicate,"version"));
        var basis=new HypothesisEvaluationBasis{Policy=policy,Rule=rule};
        var registry=RequirementRegistry();
        var manifest=D.Obj("schemaVersion",1,"projectId",project.RootId,"hypothesisId",D.Text(hypothesis,"hypothesisId"),
            "hypothesisRevisionId",D.Text(revision,"hypothesisRevisionId"),"hypothesisRevisionFingerprint",D.Text(revision,"contentFingerprint"),
            "issueId",D.Text(issue,"issueId"),"issueOccurrenceFingerprint",D.Text(issue,"occurrenceFingerprint"),
            "evaluationPolicyId",policy==null?"unregistered":D.Text(policy,"policyId"),"evaluationPolicyVersion",policy==null?0:D.Int(policy,"policyVersion"),
            "evaluationPolicyFingerprint",policy==null?null:D.Hash(policy),"predicateRegistryFingerprint",D.Id("HypothesisPredicates/1",Predicates,HypothesisOnlyPredicates),
            "hypothesisKindRegistryVersion",HypothesisRegistryVersion,"hypothesisKindRegistryFingerprint",D.Hash(HypothesisKinds),
            "evidenceRequirementRegistryVersion",D.Int(registry,"registryVersion"),"evidenceRequirementRegistryFingerprint",D.Text(registry,"fingerprint"));
        try{
            long limit=policy==null?32:D.Int(policy,"maxEvidenceCount");
            D.Require(D.Maps(revision,"evidenceLinks").Select(l=>D.Text(D.MapAt(l,"evidenceRef"),"id")).Distinct(StringComparer.Ordinal).Count()<=limit,
                "hypothesis.evidence_budget","Evidence set exceeds the registered evaluation budget.","evidenceLinks");
            basis.Links=CollectHypothesisLinks(revision,hypothesis,issue);
            basis.Premises=CollectHypothesisPremises(revision,hypothesis,issue,policy==null?16:(int)D.Int(policy,"maxPremiseDepth"));
            foreach(var obligation in D.Maps(revision,"evidenceObligations"))RequirementSpec(obligation);
        }catch(KnowledgeError error){basis.Failure=error.Code;}
        catch(IOException){basis.Failure="source.unavailable";}
        manifest.Add("failure",basis.Failure);
        manifest.Add("links",Set(basis.Links.Select(ManifestLink)));
        manifest.Add("premises",Set(basis.Premises.Select(ManifestPremise)));
        basis.Manifest=manifest;
        return basis;
    }
}
}
