using System;
using System.Collections.Generic;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    const int CurrentHypothesisRevisionVersion=5;
    static readonly string[] HypothesisRevisionFields={
        "rationale","expectedObservations","falsificationCriteria","evidenceLinks","evidenceObligations","premiseClaimRevisionRefs"
    };
    static Map HypothesisRevisionBody(Map row){
        return HypothesisRevisionFields.ToDictionary(key=>key,key=>D.Get(row,key),StringComparer.Ordinal);
    }
    static string HypothesisRevisionContent(Map row){
        var basis=HypothesisRevisionBody(row);
        basis.Add("propositionFingerprint",D.Get(row,"propositionFingerprint"));
        basis.Add("scopeFingerprint",D.Get(row,"scopeFingerprint"));
        basis.Add("changeReason",D.Get(row,"changeReason"));
        if(D.Int(row,"schemaVersion")==3)return D.Id("HypothesisRevisionContent/1",basis);
        foreach(string key in new[]{"schemaVersion","hypothesisId","issueId","issueOccurrenceFingerprint","revisionNumber","previousRevisionId"})
            basis.Add(key,D.Get(row,key));
        return D.Id(D.Int(row,"schemaVersion")==4?"HypothesisRevisionContent/2":"HypothesisRevisionContent/3",basis);
    }
    static string HypothesisRevisionIdentity(Map revision,string projectId,string content){
        string domain="HypothesisRevision/"+(D.Int(revision,"schemaVersion")-2).ToString(System.Globalization.CultureInfo.InvariantCulture);
        return D.Id(domain,projectId,D.Text(revision,"hypothesisId"),D.Int(revision,"revisionNumber"),
            D.Get(revision,"previousRevisionId"),content);
    }
    static void ValidateStoredHypothesisRevision(Map revision,Map hypothesis,int position,long previousVersion){
        long version=D.Int(revision,"schemaVersion");
        D.Require(position==0?version==3:(version==4||version==CurrentHypothesisRevisionVersion)&&version>=previousVersion&&
            D.Text(revision,"issueId")==D.Text(hypothesis,"issueId")&&
            D.Text(revision,"issueOccurrenceFingerprint")==D.Text(hypothesis,"issueOccurrenceFingerprint"),
            "store.corrupt","Hypothesis revision has an invalid version or issue occurrence binding.","hypothesisRevisionId");
        string content=HypothesisRevisionContent(revision);
        D.Require(content==D.Text(revision,"contentFingerprint")&&
            HypothesisRevisionIdentity(revision,D.Text(hypothesis,"projectId"),content)==D.Text(revision,"hypothesisRevisionId"),
            "store.corrupt","Hypothesis revision identity or content fingerprint is inconsistent.","hypothesisRevisionId");
    }
    void AssertHypothesisProject(Map args){
        D.Require(!args.ContainsKey("projectId")||D.Text(args,"projectId")==project.RootId,
            "reference.cross_project","Project assertion differs from the open project.","projectId");
    }
    Map ScopedDurableHypothesis(Map args,string id,out Map issue){
        AssertHypothesisProject(args);
        var hypothesis=Get(id,"Hypothesis");
        D.Require(IsDurableHypothesis(hypothesis),"hypothesis.lifecycle_contract",
            "Legacy hypotheses do not participate in durable revisions.","hypothesisId");
        issue=IssueView(D.Text(hypothesis,"issueId"));
        D.Require(D.Text(hypothesis,"projectId")==project.RootId&&D.Text(issue,"projectId")==project.RootId,
            "reference.cross_project","Hypothesis or issue belongs to another project.","hypothesisId");
        D.Require(D.Text(args,"scope")==IssueProjectScope(issue),"reference.cross_project","Hypothesis is outside the requested issue scope.","scope");
        CheckHypothesisOccurrence(issue,args);
        return hypothesis;
    }
    Map ReadHypothesisRevisions(Map args){
        Map issue;
        var hypothesis=ScopedDurableHypothesis(args,D.Text(args,"id"),out issue);
        return Page(D.Maps(DurableHypothesisView(hypothesis,issue),"revisionHistory"),args,32);
    }
    Map ReadHypothesisRevision(Map args){
        AssertHypothesisProject(args);
        string id=D.Text(args,"id");
        var revision=Get(id,"HypothesisRevision");
        Map issue;
        var hypothesis=ScopedDurableHypothesis(args,D.Text(revision,"hypothesisId"),out issue);
        return D.Maps(DurableHypothesisView(hypothesis,issue),"revisionHistory").Single(r=>D.Text(r,"hypothesisRevisionId")==id);
    }
    Map ReviseDurableHypothesis(Map args){
        string id=D.Text(args,"hypothesisId");
        Map issue;
        var hypothesis=ScopedDurableHypothesis(args,id,out issue);
        var view=DurableHypothesisView(hypothesis,issue);
        CheckExactHypothesisWrite(args,hypothesis,view);
        var head=D.MapAt(view,"head");
        string lifecycle=D.Text(view,"lifecycle"),headId=D.Text(head,"hypothesisRevisionId");
        long number=D.Int(head,"revisionNumber");
        D.Require(lifecycle=="proposed"||lifecycle=="active","hypothesis.lifecycle_closed",
            "A terminal hypothesis cannot accept revisions.","hypothesisId");
        D.Require(D.Text(view,"issueOccurrenceValidity")=="current","hypothesis.issue_closed",
            "Historical issue occurrences cannot accept revisions.","issueOccurrenceFingerprint");
        D.Require(D.Text(args,"propositionFingerprint")==D.Text(hypothesis,"propositionFingerprint"),
            "hypothesis.proposition_changed","A different proposition requires a new hypothesis.","propositionFingerprint");
        D.Require(D.Text(args,"scopeFingerprint")==D.Text(hypothesis,"scopeFingerprint"),
            "hypothesis.scope_changed","A different scope requires a new hypothesis.","scopeFingerprint");
        bool byId=args.ContainsKey("expectedHeadRevisionId"),byNumber=args.ContainsKey("expectedRevisionNumber");
        D.Require(byId||byNumber,"hypothesis.revision_version_required","Supply the expected revision head or number.","expectedHeadRevisionId");
        D.Require(!byId||D.Text(args,"expectedHeadRevisionId")==headId,
            "hypothesis.revision_conflict","Hypothesis revision head changed or belongs to another hypothesis.","expectedHeadRevisionId");
        D.Require(!byNumber||D.Int(args,"expectedRevisionNumber")==number,
            "hypothesis.revision_conflict","Hypothesis revision number changed.","expectedRevisionNumber");
        D.Require(!args.ContainsKey("previousRevisionId")||D.Text(args,"previousRevisionId")==headId,
            "hypothesis.predecessor_invalid","A new revision can only follow the exact current head.","previousRevisionId");

        var body=HypothesisRevisionBody(head);
        // An absent patch field carries its exact committed value forward.
        foreach(string key in new[]{"rationale","expectedObservations","falsificationCriteria"})
            if(args.ContainsKey(key))body[key]=D.Get(args,key);
        if(args.ContainsKey("evidenceLinks"))body["evidenceLinks"]=NormalizeHypothesisEvidenceLinks(args,hypothesis,issue);
        if(args.ContainsKey("evidenceObligations"))body["evidenceObligations"]=NormalizeObligations(args,hypothesis,issue);
        if(args.ContainsKey("premiseClaimRevisionRefs")){
            var scope=D.Obj("projectScope",IssueProjectScope(issue),"engineeringScope",D.Get(D.MapAt(hypothesis,"proposition"),"scope"));
            var refs=IssueRefs(args,"premiseClaimRevisionRefs",scope);
            D.Require(refs.All(r=>D.Text(r,"kind")=="claim_revision"),"reference.type_mismatch",
                "A premise must reference an exact scoped claim revision.","premiseClaimRevisionRefs");
            body["premiseClaimRevisionRefs"]=refs;
        }
        string reason=D.Text(args,"changeReason");
        if(reason==D.Text(head,"changeReason")&&D.Json(body)==D.Json(HypothesisRevisionBody(head))){
            NoMutation=true;
            return view;
        }

        var revision=new Map(body,StringComparer.Ordinal){
            {"schemaVersion",CurrentHypothesisRevisionVersion},{"hypothesisId",id},{"revisionNumber",number+1},
            {"issueId",D.Text(hypothesis,"issueId")},{"issueOccurrenceFingerprint",D.Text(hypothesis,"issueOccurrenceFingerprint")},
            {"propositionFingerprint",D.Text(hypothesis,"propositionFingerprint")},{"scopeFingerprint",D.Text(hypothesis,"scopeFingerprint")},
            {"previousRevisionId",headId},{"changeReason",reason},{"createdBy",IssueActor},{"createdAt",D.Utc()}
        };
        string content=HypothesisRevisionContent(revision),revisionId=HypothesisRevisionIdentity(revision,project.RootId,content);
        revision.Add("contentFingerprint",content);revision.Add("hypothesisRevisionId",revisionId);
        Add(HypothesisRevisions,revisionId,"HypothesisRevision",revision);
        Change("hypothesis_revision_added",id,D.Obj("hypothesisRevisionId",revisionId,"previousRevisionId",headId,
            "revisionNumber",number+1,"contentFingerprint",content));
        return ProjectHypothesis(hypothesis,D.Maps(view,"revisionHistory").Concat(new[]{revision}).ToArray(),D.Maps(view,"stateHistory").ToArray(),issue);
    }
}
}
