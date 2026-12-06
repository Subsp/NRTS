using System;
using System.Collections.Generic;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    const string DurableIssueVersion="nrts-issue/1", IssueActor="nrts.issue_core", IssueRecords="issues", IssueEvents="issue-events";
    static readonly Map[] DurableIssueTypes={
        IssueType("identity_ambiguity","review",false,"identity_proof","legacy_diagnostic"),
        IssueType("evidence_missing","review",true,"claim_support","legacy_diagnostic","review_summary"),
        IssueType("evidence_mismatch","review",true,"claim_support","legacy_diagnostic","evidence_verification"),
        IssueType("version_applicability","review",true,"installed_revision_proof","legacy_diagnostic","review_summary"),
        IssueType("configuration_conflict","review",true,"manual_investigation","legacy_diagnostic"),
        IssueType("claim_contradiction","blocking",true,"claim_support","claim_assessment"),
        IssueType("native_structure_ambiguity","review",false,"native_parent_proof","legacy_diagnostic","native_diagnostic"),
        IssueType("candidate_validation","blocking",true,"manual_investigation","legacy_diagnostic","candidate_validation"),
        IssueType("source_changed","review",false,"manual_investigation","evidence_verification"),
        IssueType("review_dispute","review",true,"review_consensus","review_summary"),
        IssueType("review_inconclusive","review",false,"review_consensus","legacy_diagnostic","review_summary"),
        IssueType("test_failure","blocking",true,"manual_investigation","legacy_diagnostic"),
        IssueType("dependency_stale","review",true,"manual_investigation","dependency_graph"),
        IssueType("dependency_unavailable","review",true,"manual_investigation","dependency_graph","evidence_verification")
    };
    static Map IssueType(string id,string severity,bool blocks,string resolution,params string[] sources){
        return D.Obj("id",id,"version",1,"defaultSeverity",severity,"allowedCreationSources",new[]{"core"}.Concat(sources).ToArray(),
            "requiredSubjectRefs",true,"requiredScopeFields",new[]{"projectScope"},"allowedAgentOperations",
            new[]{"issue.open","issue.request_transition","issue.link_record","issue.attach_hypothesis","issue.reopen"},
            "resolutionPolicy",resolution,"blocksAffectedCandidates",blocks);
    }
    static Map IssueTypeSpec(string issueType){
        var type=DurableIssueTypes.SingleOrDefault(x=>D.Text(x,"id")==issueType);
        D.Require(type!=null,"issue.type_unknown","Issue type is not registered.","issueType");
        return type;
    }
    static readonly Dictionary<string,string[]> DurableIssueTransitions=new Dictionary<string,string[]>(StringComparer.Ordinal){
        {"open",new[]{"triaged","superseded"}},
        {"triaged",new[]{"investigating","superseded"}},
        {"investigating",new[]{"waiting_evidence","waiting_human","ready_to_validate","superseded"}},
        {"waiting_evidence",new[]{"investigating","superseded"}},
        {"waiting_human",new[]{"investigating","superseded"}},
        {"ready_to_validate",new[]{"resolved","unresolved","superseded"}},
        {"unresolved",new[]{"triaged","superseded"}},
        {"resolved",new[]{"triaged","superseded"}},
        {"superseded",new string[0]}
    };
    static readonly Dictionary<string,string> IssueReferenceTypes=new Dictionary<string,string>(StringComparer.Ordinal){
        {"claim","Claim"},{"claim_revision","ClaimRevision"},{"claim_assessment","ClaimAssessment"},
        {"evidence","Evidence"},{"evidence_verification","EvidenceVerification"},{"review_assignment","ReviewAssignment"},
        {"review_opinion","AgentReviewOpinion"},{"candidate_revision","Candidate"},{"issue","Issue"},
        {"hypothesis","Hypothesis"},{"legacy_issue_diagnostic","LegacyIssueDiagnostic"}
    };
    static bool IsDurableIssue(Map issue){return D.Int(issue,"schemaVersion")==3&&issue.ContainsKey("identityFingerprint");}
    static string IssueProjectScope(Map issue){
        return IsDurableIssue(issue)?D.Text(D.MapAt(issue,"scope"),"projectScope"):D.Text(issue,"scope");
    }
    Map NormalizeIssueScope(Map scope){
        string projectScope=D.Text(scope,"projectScope");
        Scope(projectScope);
        var result=D.Obj("projectScope",projectScope);
        if(!scope.ContainsKey("engineeringScope"))return result;
        var engineering=new Map(D.MapAt(scope,"engineeringScope"),StringComparer.Ordinal);
        D.Require(D.Text(engineering,"projectScope")==projectScope,"scope.invalid","Issue and engineering scopes designate different project objects.","scope");
        ScopeValue(D.MapAt(engineering,"configuration"),true,"configuration",false);
        foreach(var c in D.Maps(engineering,"conditions"))ScopeValue(c,false,"conditions[]",true);
        engineering["conditions"]=Set(D.Maps(engineering,"conditions"));engineering["designSnapshotRefs"]=Set(D.Maps(engineering,"designSnapshotRefs"));
        SemanticValue(engineering,"scope.engineeringScope");
        var sources=store.Of("evidence").Concat(store.Of("evidence-reads")).Select(Data).Where(V2).ToArray();
        foreach(var snapshot in D.Maps(engineering,"designSnapshotRefs")){
            string artifact=D.Text(snapshot,"artifactId"),id=D.Text(snapshot,"id");
            D.Require(project.KnowledgeDocumentInScope(projectScope,artifact),"reference.cross_project","Issue snapshot lies outside the issue project scope.","scope");
            D.Require(sources.Any(e=>SnapshotId(e)==id&&EvidenceDocument(e)==artifact),"reference.not_found","Issue snapshot is not registered.","scope");
        }
        result["engineeringScope"]=engineering;
        return result;
    }
    Map IssueClaim(Map row,string type){
        if(type=="Claim")return row;
        if(type=="ClaimAssessment"||type=="ReviewAssignment"||type=="AgentReviewOpinion")
            row=Get(D.Text(row,"claimRevisionId"),"ClaimRevision");
        return type=="ClaimRevision"||type=="ClaimAssessment"||type=="ReviewAssignment"||type=="AgentReviewOpinion"?
            Get(D.Text(row,"claimId"),"Claim"):null;
    }
    Map IssueRef(Map reference,Map issueScope){
        string kind=D.Text(reference,"kind"),id=D.Text(reference,"id"),scope=D.Text(issueScope,"projectScope");
        string fingerprint;
        if(kind=="project_object"){
            D.Require(project.KnowledgeProjectRef(scope,"@id:"+id),"reference.cross_project","Issue object is outside its project scope.","id");
            fingerprint=D.Id("IssueProjectObject/1",project.RootId,id);
        }else{
            string type;
            D.Require(IssueReferenceTypes.TryGetValue(kind,out type),"reference.type_mismatch","Issue reference type is not supported.","kind");
            var record=Get(id,type);
            var claim=IssueClaim(record,type);
            if(claim!=null){
                string owner=ClaimScope(claim);
                D.Require(project.KnowledgeProjectRef(scope,"@id:"+owner),"reference.cross_project","Issue claim is outside its project scope.","id");
                D.Require(!issueScope.ContainsKey("engineeringScope")||
                    V2(claim)&&D.Json(D.Get(claim,"scope"))==D.Json(D.Get(issueScope,"engineeringScope")),
                    "scope.invalid","Claim and issue do not have the same precise engineering scope.","id");
            }else if(type=="Evidence"||type=="EvidenceVerification"){
                string evidenceId=type=="Evidence"?id:D.Text(record,"evidenceId");
                CheckEvidenceScope(new[]{evidenceId},scope);
            }else{
                string owner=type=="Issue"?IssueProjectScope(record):type=="Hypothesis"?
                    IssueProjectScope(Get(D.Text(record,"issueId"),"Issue")):D.Text(record,"scope");
                D.Require(project.KnowledgeProjectRef(scope,"@id:"+owner),"reference.cross_project","Issue reference lies outside its project scope.","id");
            }
            fingerprint=D.Hash(record);
        }
        D.Require(!reference.ContainsKey("fingerprint")||D.Text(reference,"fingerprint")==fingerprint,
            "reference.fingerprint_mismatch","Issue reference content differs from its expected fingerprint.","fingerprint");
        return D.Obj("kind",kind,"id",id,"fingerprint",fingerprint);
    }
    Map[] IssueRefs(Map args,string field,Map scope){
        return Set(D.Maps(args,field).Select(r=>IssueRef(r,scope)));
    }
}
}
