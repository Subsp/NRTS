using System;
using System.Collections.Generic;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    const string HypothesisRegistryVersion="nrts-hypothesis/1";
    static readonly Map[] HypothesisOnlyPredicates={
        Predicate("identity.distinct_project_records","project_object","project_object",true,"distinct_project_records",null,null),
        Predicate("structure.no_declared_parent","native_entity","literal:boolean",false,"complete_parent_scan",null,"designed"),
        Predicate("interface.has_role","project_object|project_port|native_entity","literal:string",false,"interface_role",null,null),
        Predicate("evidence.scope_explains","project_object|native_entity","literal:string",false,"evidence_scope",null,null)
    };
    static readonly Map[] HypothesisKinds={
        HypothesisKind("identity_mapping","identity_ambiguity evidence_missing",
            "identity.same_entity identity.distinct_project_records design.represents","native_fact text_span"),
        HypothesisKind("parent_membership","native_structure_ambiguity identity_ambiguity evidence_missing",
            "structure.parent structure.no_declared_parent","native_fact text_span"),
        HypothesisKind("version_applicability","version_applicability evidence_missing evidence_mismatch",
            "design.has_declared_label revision.applies_to","native_fact text_span image_region test_result"),
        HypothesisKind("interface_mapping","identity_ambiguity evidence_missing candidate_validation version_applicability",
            "interface.specified_mate interface.observed_mate interface.has_role","native_fact text_span image_region test_result"),
        HypothesisKind("design_connectivity","claim_contradiction candidate_validation evidence_missing native_structure_ambiguity",
            "connectivity.same_net connectivity.design_path","native_fact text_span"),
        HypothesisKind("configuration_explanation","configuration_conflict review_dispute version_applicability",
            "system.implements revision.applies_to evidence.scope_explains","native_fact text_span code_span test_result"),
        HypothesisKind("evidence_explanation","evidence_missing evidence_mismatch source_changed dependency_stale dependency_unavailable review_inconclusive",
            "evidence.scope_explains system.implements","native_fact text_span image_region code_span test_result"),
        HypothesisKind("source_structure_explanation","native_structure_ambiguity source_changed dependency_unavailable",
            "structure.parent structure.no_declared_parent design.has_declared_label","native_fact text_span"),
        HypothesisKind("other_registered","test_failure evidence_missing review_dispute review_inconclusive",
            "system.implements behavior.tested_result","text_span code_span test_result")
    };
    static Map HypothesisKind(string id,string issues,string predicates,string sourceKinds){
        return D.Obj("hypothesisKind",id,"version",1,"allowedIssueTypes",issues.Split(' '),"statementSchema","HypothesisProposition",
            "allowedPredicateRefs",predicates.Split(' ').Select(p=>D.Obj("id",p,"version",1)).ToArray(),
            "defaultEvaluationPolicyId","hypothesis."+id,"allowedEvidenceKinds",sourceKinds.Split(' '),
            "requiredScopeFields",new[]{"projectScope","engineeringStage","designSnapshotRefs","configuration","conditions"},
            "maxEvidenceCount",32,"enabled",true);
    }
    static Map HypothesisKindSpec(string id,long version){
        var spec=HypothesisKinds.SingleOrDefault(k=>D.Text(k,"hypothesisKind")==id&&D.Int(k,"version")==version&&D.Flag(k,"enabled"));
        D.Require(spec!=null,"hypothesis.kind_unknown","Hypothesis kind and version must be registered.","hypothesisKind");
        return spec;
    }
    static Map HypothesisPredicateSpec(Map proposed,Map kind){
        string id=D.Text(proposed,"id");
        long version=D.Int(proposed,"version");
        D.Require(D.Maps(kind,"allowedPredicateRefs").Any(p=>D.Text(p,"id")==id&&D.Int(p,"version")==version),
            "hypothesis.predicate_unregistered","The registered kind does not accept this predicate and version.","proposition.predicate");
        var predicate=Predicates.Concat(HypothesisOnlyPredicates).SingleOrDefault(p=>D.Text(p,"id")==id&&D.Int(p,"version")==version);
        D.Require(predicate!=null,"hypothesis.predicate_unregistered","Predicate and version are not registered.","proposition.predicate");
        return predicate;
    }
    Map NormalizeHypothesisProposition(Map input,Map issue,Map kind){
        var predicateRef=D.MapAt(input,"predicate");
        var rule=HypothesisPredicateSpec(predicateRef,kind);
        var providedScope=D.MapAt(input,"scope");
        string issueScope=IssueProjectScope(issue);
        var scope=NormalizeIssueScope(D.Obj("projectScope",issueScope,"engineeringScope",providedScope));
        var engineering=D.MapAt(scope,"engineeringScope");
        var required=D.Get(D.MapAt(issue,"scope"),"engineeringScope");
        D.Require(required==null||D.Json(required)==D.Json(engineering),"hypothesis.scope_mismatch",
            "Hypothesis engineering scope must match this exact issue occurrence.","proposition.scope");
        string stage=D.Text(engineering,"engineeringStage");
        D.Require(D.Text(rule,"requiredStage").Length==0||D.Text(rule,"requiredStage")==stage,"scope.invalid",
            "The registered predicate requires a different engineering stage.","proposition.scope.engineeringStage");
        ScopeValue(D.MapAt(engineering,"configuration"),D.Flag(rule,"allowsAnyConfiguration"),"configuration",false);
        var bindings=D.Maps(engineering,"designSnapshotRefs").ToArray();
        D.Require(bindings.Select(b=>D.Text(b,"id")).Distinct(StringComparer.Ordinal).Count()==bindings.Length,
            "scope.invalid","Snapshot cannot be bound to more than one artifact.","proposition.scope.designSnapshotRefs");
        var subject=D.MapAt(input,"subjectRef");
        var obj=D.Get(input,"objectRef") as Map;
        var literal=D.Get(input,"literalValue") as Map;
        D.Require((obj==null)!=(literal==null),"hypothesis.statement_invalid",
            "A proposition requires exactly one object reference or literal value.","proposition.objectRef");
        D.Require(D.Strings(rule,"subjectKinds").Contains(EndpointKind(subject,engineering))&&
            D.Strings(rule,"objectKinds").Contains(EndpointKind(obj??literal,engineering)),
            "reference.type_mismatch","Hypothesis endpoints do not match the registered predicate.","proposition");
        if(D.Text(rule,"id")=="structure.no_declared_parent")
            D.Require(D.Flag(literal,"value"),"hypothesis.statement_invalid","The absence predicate uses the positive boolean assertion.","proposition.literalValue");
        if(obj!=null&&D.Flag(rule,"symmetric")&&StringComparer.Ordinal.Compare(D.Json(subject),D.Json(obj))>0){
            var swap=subject;subject=obj;obj=swap;
        }
        var qualifiers=D.MapAt(input,"qualifiers");
        SemanticValue(qualifiers,"proposition.qualifiers");
        if(D.Text(rule,"id")=="connectivity.design_path"){
            KnowledgeContract.Record("PathQualifiers",qualifiers);
            foreach(var member in D.Maps(qualifiers,"via"))
                D.Require(EndpointKind(member,engineering)=="native_entity","reference.type_mismatch",
                    "Path intermediate must be native.","proposition.qualifiers.via");
        }
        return D.Obj("subjectRef",subject,"predicate",predicateRef,"objectRef",obj,"literalValue",literal,
            "qualifiers",qualifiers,"scope",engineering);
    }
}
}
