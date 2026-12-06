using System;
using System.Collections.Generic;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    const string HypothesisRecords="hypotheses", HypothesisRevisions="hypothesis-revisions", HypothesisEvents="hypothesis-events";
    static bool IsDurableHypothesis(Map hypothesis){
        return D.Int(hypothesis,"schemaVersion")==3&&hypothesis.ContainsKey("issueOccurrenceFingerprint");
    }
    static void CheckHypothesisOccurrence(Map issue,Map input){
        if(input.ContainsKey("issueOccurrenceFingerprint"))
            D.Require(IsDurableIssue(issue)&&D.Text(issue,"occurrenceFingerprint")==D.Text(input,"issueOccurrenceFingerprint"),
                "hypothesis.occurrence_mismatch","The specified occurrence does not match this issue.","issueOccurrenceFingerprint");
    }
    Map DurableHypothesisView(Map record,Map issue){
        string id=D.Text(record,"hypothesisId");
        var revisions=store.Of(HypothesisRevisions).Select(Data).Where(r=>D.Text(r,"hypothesisId")==id).ToArray();
        var history=store.Of(HypothesisEvents).Select(Data).Where(e=>D.Text(e,"hypothesisId")==id).ToArray();
        return ProjectHypothesis(record,revisions,history,issue);
    }
    static Map ProjectHypothesis(Map record,Map[] revisions,Map[] events,Map issue){
        string id=D.Text(record,"hypothesisId");
        D.Require(revisions.Length>0&&events.Length>0&&D.Text(record,"issueId")==D.Text(issue,"issueId")&&
            D.Text(record,"issueOccurrenceFingerprint")==D.Text(issue,"occurrenceFingerprint"),
            "store.corrupt","Hypothesis has no exact issue occurrence or complete initial records.","hypothesisId");
        for(int i=0;i<revisions.Length;i++){
            var row=revisions[i];
            D.Require(D.Text(row,"hypothesisId")==id&&D.Int(row,"revisionNumber")==i+1&&
                D.Text(row,"propositionFingerprint")==D.Text(record,"propositionFingerprint")&&
                D.Text(row,"scopeFingerprint")==D.Text(record,"scopeFingerprint")&&
                (i==0?D.Get(row,"previousRevisionId")==null:D.Text(row,"previousRevisionId")==D.Text(revisions[i-1],"hypothesisRevisionId")),
                "store.corrupt","Hypothesis revision history is not contiguous with its proposition.","hypothesisId");
            ValidateStoredHypothesisRevision(row,record,i,i==0?0:D.Int(revisions[i-1],"schemaVersion"));
        }
        for(int i=0;i<events.Length;i++)ValidateStoredHypothesisEvent(events[i],record,i,i==0?null:events[i-1]);
        return D.Obj("hypothesis",record,"head",revisions.Last(),"revisionHistory",revisions,"stateHistory",events,
            "lifecycle",D.Text(events.Last(),"toStatus"),"hypothesisSequence",D.Int(events.Last(),"hypothesisSequence"),
            "issueStatus",D.Text(issue,"status"),"issueOccurrenceValidity",D.Text(issue,"status")=="superseded"?"historical":"current");
    }
    Map ReadHypothesis(Map args){
        string id=D.Text(args,"id");
        var record=Get(id,"Hypothesis");
        var issue=IssueView(D.Text(record,"issueId"));
        D.Require(D.Text(args,"scope")==IssueProjectScope(issue),"reference.cross_project","Hypothesis is outside the requested issue scope.","scope");
        CheckHypothesisOccurrence(issue,args);
        return IsDurableHypothesis(record)?DurableHypothesisView(record,issue):HypothesisView(id);
    }
    Map ListHypotheses(Map args){
        string issueId=D.Text(args,"id"),scope=D.Text(args,"scope");
        var issue=IssueView(issueId);
        D.Require(!IsDurableIssue(issue)||scope.Length>0,"hypothesis.scope_required",
            "Durable hypothesis queries require an explicit issue scope.","scope");
        D.Require(scope.Length==0||scope==IssueProjectScope(issue),"reference.cross_project","Issue is outside the requested scope.","scope");
        CheckHypothesisOccurrence(issue,args);
        var records=store.Of(HypothesisRecords).Select(Data).Where(r=>D.Text(r,"issueId")==issueId);
        if(!IsDurableIssue(issue)&&!args.ContainsKey("limit")&&!args.ContainsKey("offset"))
            return D.Obj("items",records.Select(r=>HypothesisView(D.Text(r,"hypothesisId"))).ToArray());
        return Page(records.Select(r=>IsDurableHypothesis(r)?DurableHypothesisView(r,issue):HypothesisView(D.Text(r,"hypothesisId"))),args,32);
    }
    Map ProposeDurableHypothesis(Map args){
        string issueId=D.Text(args,"issueId");
        var issue=IssueView(issueId);
        D.Require(IsDurableIssue(issue),"hypothesis.issue_contract","A durable hypothesis requires a versioned issue occurrence.","issueId");
        CheckHypothesisOccurrence(issue,args);
        var kind=HypothesisKindSpec(D.Text(args,"hypothesisKind"),D.Int(args,"hypothesisKindVersion"));
        D.Require(D.Strings(kind,"allowedIssueTypes").Contains(D.Text(issue,"issueType")),"hypothesis.kind_scope",
            "This hypothesis kind is not permitted for the registered issue type.","hypothesisKind");
        D.Require(!args.ContainsKey("competitionGroupId")&&!args.ContainsKey("competitionRuleId"),"hypothesis.competition_rule_required",
            "No registered mutual exclusion rule is available in this batch.","competitionGroupId");

        var proposition=NormalizeHypothesisProposition(D.MapAt(args,"proposition"),issue,kind);
        var scope=D.MapAt(proposition,"scope");
        string occurrence=D.Text(issue,"occurrenceFingerprint");
        var statement=new Map(proposition,StringComparer.Ordinal);statement.Remove("scope");
        string propositionFingerprint=D.Id("HypothesisProposition/1",statement),scopeFingerprint=D.Id("HypothesisScope/1",scope);
        string identity=D.Id("HypothesisIdentity/1",project.RootId,issueId,occurrence,D.Text(kind,"hypothesisKind"),D.Int(kind,"version"),
            propositionFingerprint,scopeFingerprint);
        string id=D.Id("DurableHypothesis/1",identity);
        var premiseScope=D.Obj("projectScope",IssueProjectScope(issue),"engineeringScope",scope);
        var premises=IssueRefs(args,"premiseClaimRevisionRefs",premiseScope);
        D.Require(premises.All(r=>D.Text(r,"kind")=="claim_revision"),"reference.type_mismatch",
            "A premise must reference an exact scoped claim revision.","premiseClaimRevisionRefs");
        var old=store.Find(id);
        if(old!=null){
            NoMutation=true;
            return DurableHypothesisView(Data(old),issue);
        }

        string issueStatus=D.Text(issue,"status");
        D.Require(issueStatus!="superseded"&&issueStatus!="resolved","hypothesis.issue_closed",
            "The issue occurrence no longer accepts new hypotheses.","issueId");
        long expectedIssue=D.Int(args,"expectedIssueSequence");
        D.Require(expectedIssue==D.Int(issue,"issueSequence"),"issue.sequence_conflict",
            "Issue sequence changed before attaching the hypothesis.","expectedIssueSequence");

        string now=D.Utc(),reason=D.Text(args,"changeReason");
        var hypothesis=D.Obj("schemaVersion",3,"hypothesisId",id,"projectId",project.RootId,"issueId",issueId,"issueOccurrenceFingerprint",occurrence,
            "hypothesisKind",D.Text(kind,"hypothesisKind"),"hypothesisKindVersion",D.Int(kind,"version"),"proposition",proposition,
            "propositionFingerprint",propositionFingerprint,"scopeFingerprint",scopeFingerprint,"identityFingerprint",identity,
            "createdAt",now,"createdBy",IssueActor);
        var revisionBasis=D.Obj("propositionFingerprint",propositionFingerprint,"scopeFingerprint",scopeFingerprint,
            "rationale",D.Text(args,"rationale"),"expectedObservations",D.Strings(args,"expectedObservations"),
            "falsificationCriteria",D.Strings(args,"falsificationCriteria"),"evidenceLinks",new Map[0],"evidenceObligations",new Map[0],
            "premiseClaimRevisionRefs",premises,"changeReason",reason);
        string content=D.Id("HypothesisRevisionContent/1",revisionBasis);
        string revisionId=D.Id("HypothesisRevision/1",project.RootId,id,1,null,content);
        var initial=new Map(revisionBasis,StringComparer.Ordinal){
            {"schemaVersion",3},{"hypothesisRevisionId",revisionId},{"hypothesisId",id},{"revisionNumber",1},
            {"previousRevisionId",null},{"createdAt",now},{"createdBy",IssueActor},{"contentFingerprint",content}
        };
        string eventId=D.Id("HypothesisEvent/1",project.RootId,id,1);
        var opened=D.Obj("schemaVersion",3,"eventId",eventId,"hypothesisId",id,"hypothesisSequence",1,"eventType","opened",
            "fromStatus",null,"toStatus","proposed","actorType","core","actorRef",IssueActor,"reason",reason,"successorHypothesisId",null,
            "expectedHypothesisSequence",0,"idempotencyKey",IssueIdempotencyKey,"createdAt",now);
        Add(HypothesisRecords,id,"Hypothesis",hypothesis);
        Add(HypothesisRevisions,revisionId,"HypothesisRevision",initial);
        Add(HypothesisEvents,eventId,"HypothesisEvent",opened);
        var reference=D.Obj("kind","hypothesis","id",id,"fingerprint",D.Hash(hypothesis));
        AppendIssueEvent(issueId,expectedIssue,"hypothesis_attached",issueStatus,issueStatus,reason,hypotheses:new[]{reference});
        return ProjectHypothesis(hypothesis,new[]{initial},new[]{opened},issue);
    }
}
}
