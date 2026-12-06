using System;
using System.Collections.Generic;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    const int EvidenceRequirementVersion=1;
    static readonly Map[] EvidenceRequirements={
        Requirement("exact_source_statement","text_span","artifact_snapshot","source_statement",false,true,"contentHash"),
        Requirement("native_parent_link","native_fact","native_design_member","native_parent",false,true,"subjectRef","objectRef"),
        Requirement("native_member_identity","native_fact","native_design_member","native_member",false,true,"memberKind","nativeMemberId"),
        Requirement("native_pin_or_pad_mapping","native_fact","native_design_member","native_terminal",false,true,"subjectRef","objectRef"),
        Requirement("native_net_membership","native_fact","native_design_member","native_net",false,false,"subjectRef","objectRef"),
        Requirement("assembly_record","text_span image_region","artifact_snapshot",null,true,false),
        Requirement("bom_entry","text_span","artifact_snapshot",null,true,false),
        Requirement("physical_label","image_region text_span","artifact_snapshot",null,true,false),
        Requirement("test_record","test_result text_span","artifact_snapshot",null,true,false),
        Requirement("interface_pin_mapping","native_fact text_span","artifact_snapshot",null,true,false),
        Requirement("independent_review","native_fact text_span image_region code_span test_result","artifact_snapshot","independent_review",false,true),
        Requirement("registered_claim_assessment","native_fact text_span image_region code_span test_result","artifact_snapshot","claim_assessment",false,true)
    };
    static Map Requirement(string type,string kinds,string scope,string verifier,bool human,bool reuse,params string[] fields){
        string[] predicates=type=="native_parent_link"?new[]{"structure.parent"}:type=="native_pin_or_pad_mapping"?
            new[]{"structure.parent","connectivity.design_path"}:type=="native_net_membership"?
            new[]{"connectivity.same_net","connectivity.design_path"}:new string[0];
        var shape=fields.ToDictionary(key=>key,key=>(object)(key=="contentHash"||key=="subjectRef"||key=="objectRef"?
            D.Obj("type","string","format","sha256"):D.Obj("type","string","minLength",1,"maxLength",512)),StringComparer.Ordinal);
        return D.Obj("requirementType",type,"registryVersion",EvidenceRequirementVersion,"allowedSourceKinds",kinds.Split(' '),
            "allowedScopeRules",new[]{scope},"acceptedEvidenceLinkUsages",new[]{"supports"},"requiredVerificationPolicies",new[]{SourcePolicy},
            "minimumEvidenceCountRange",D.Obj("minimum",1,"maximum",32),"requiredPredicateRefs",predicates.Select(p=>D.Obj("id",p,"version",1)).ToArray(),
            "requiresHuman",human,"allowEvidenceReuse",reuse,"observationSchema",D.Obj("type","object","properties",shape,"additionalProperties",false),
            "observationVerifierId",verifier==null?null:verifier+"/1","requiresClaimAssessment",type=="registered_claim_assessment"||type=="independent_review",
            "requiresReviewSummary",type=="independent_review","enabled",true);
    }
    static Map RequirementSpec(Map obligation){
        var rule=EvidenceRequirements.SingleOrDefault(r=>D.Text(r,"requirementType")==D.Text(obligation,"requirementType")&&
            D.Int(r,"registryVersion")==D.Int(obligation,"requirementRegistryVersion")&&D.Flag(r,"enabled"));
        D.Require(rule!=null,"hypothesis.requirement_unknown","Unknown requirement type or registry version.","requirementType");
        return rule;
    }
    static Map RequirementRegistry(){
        var rules=EvidenceRequirements.OrderBy(r=>D.Text(r,"requirementType"),StringComparer.Ordinal).ToArray();
        return D.Obj("registryVersion",EvidenceRequirementVersion,"fingerprint",D.Id("EvidenceRequirements/1",EvidenceRequirementVersion,rules),"items",rules);
    }
    static Map HypothesisEngineering(Map hypothesis){return D.MapAt(D.MapAt(hypothesis,"proposition"),"scope");}
    Map[] NormalizeObligations(Map args,Map hypothesis,Map issue){
        var result=new SortedDictionary<string,Map>(StringComparer.Ordinal);
        foreach(var value in D.Maps(args,"evidenceObligations")){
            var rule=RequirementSpec(value);var engineering=HypothesisEngineering(hypothesis);
            var scope=NormalizeIssueScope(D.MapAt(value,"requiredScope"));
            D.Require(D.Text(scope,"projectScope")==IssueProjectScope(issue)&&(!scope.ContainsKey("engineeringScope")||
                D.Json(D.Get(scope,"engineeringScope"))==D.Json(engineering)),"scope.invalid","Obligation scope differs from the exact hypothesis scope.","requiredScope");
            var kinds=D.Strings(value,"requiredSourceKinds").Distinct(StringComparer.Ordinal).OrderBy(k=>k,StringComparer.Ordinal).ToArray();
            var acceptedKinds=D.Strings(rule,"allowedSourceKinds");
            D.Require(kinds.All(acceptedKinds.Contains),"hypothesis.requirement_parameters","Source kinds are outside the registered requirement.","requiredSourceKinds");
            var predicates=Set(D.Maps(value,"requiredPredicates"));
            var registeredPredicates=Predicates.Concat(HypothesisOnlyPredicates).ToArray();
            var allowedPredicates=D.Maps(rule,"requiredPredicateRefs").Select(D.Json).ToArray();
            D.Require(predicates.All(p=>registeredPredicates.Any(r=>D.Text(r,"id")==D.Text(p,"id")&&D.Int(r,"version")==D.Int(p,"version"))&&
                (allowedPredicates.Length==0||allowedPredicates.Contains(D.Json(p)))),"hypothesis.requirement_parameters","Predicate or version is outside the requirement.","requiredPredicates");
            var referenceScope=D.Obj("projectScope",IssueProjectScope(issue),"engineeringScope",engineering);
            var premises=IssueRefs(value,"requiredClaimRevisionRefs",referenceScope);
            D.Require(premises.All(p=>D.Text(p,"kind")=="claim_revision"),"reference.type_mismatch","An obligation premise must be an exact claim revision.","requiredClaimRevisionRefs");
            D.Require(!D.Flag(rule,"requiresClaimAssessment")||premises.Length>0,"hypothesis.requirement_parameters",
                "This requirement needs an exact claim revision.","requiredClaimRevisionRefs");
            var range=D.MapAt(rule,"minimumEvidenceCountRange");long minimum=D.Int(value,"minimumEvidenceCount");
            D.Require(minimum>=D.Int(range,"minimum")&&minimum<=D.Int(range,"maximum"),"hypothesis.requirement_parameters","Evidence count is outside the registry range.","minimumEvidenceCount");
            D.Require(D.Strings(rule,"requiredVerificationPolicies").Contains(D.Text(value,"requiredVerificationPolicy")),"hypothesis.requirement_parameters",
                "Unknown verification policy for this requirement.","requiredVerificationPolicy");
            var observations=D.MapAt(value,"requiredObservations");
            KnowledgeContract.ValidateRule(observations,D.MapAt(rule,"observationSchema"),"requiredObservations");
            var normalized=new Map(value,StringComparer.Ordinal);
            normalized["requiredSourceKinds"]=kinds;normalized["requiredScope"]=scope;
            normalized["requiredPredicates"]=predicates;normalized["requiredClaimRevisionRefs"]=premises;
            var identity=new Map(normalized,StringComparer.Ordinal);identity.Remove("description");
            string id=D.Id("HypothesisEvidenceObligation/1",D.Text(hypothesis,"hypothesisId"),identity);
            normalized.Add("obligationId",id);
            Map existing;
            if(result.TryGetValue(id,out existing)){
                D.Require(D.Json(existing)==D.Json(normalized),"hypothesis.obligation_conflict","The same obligation was supplied with different descriptions.","evidenceObligations");
                continue;
            }
            KnowledgeContract.Record("EvidenceObligationV5",normalized);result.Add(id,normalized);
        }
        return result.Values.ToArray();
    }
    Map ValidateHypothesisObligations(Map args){
        Map issue;
        var hypothesis=ScopedDurableHypothesis(args,D.Text(args,"hypothesisId"),out issue);
        return D.Obj("hypothesisId",D.Text(hypothesis,"hypothesisId"),"registryFingerprint",D.Get(RequirementRegistry(),"fingerprint"),
            "evidenceObligations",NormalizeObligations(args,hypothesis,issue));
    }
}
}
