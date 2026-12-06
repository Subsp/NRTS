using System;
using System.Collections.Generic;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    static string HypothesisTarget(string eventType,string from){
        switch(eventType){
            case "opened":return from==null?"proposed":null;
            case "activated":return from=="proposed"?"active":null;
            case "withdrawn":return from=="proposed"||from=="active"?"withdrawn":null;
            case "superseded":return from=="active"?"superseded":null;
            default:return null;
        }
    }
    static void ValidateStoredHypothesisEvent(Map row,Map hypothesis,int position,Map prior){
        string id=D.Text(hypothesis,"hypothesisId"),type=D.Text(row,"eventType");
        string from=prior==null?null:D.Text(prior,"toStatus"),target=HypothesisTarget(type,from);
        var next=D.Get(row,"successorHypothesisId");
        D.Require(target!=null&&D.Text(row,"toStatus")==target&&Object.Equals(D.Get(row,"fromStatus"),from)&&
            D.Text(row,"hypothesisId")==id&&D.Int(row,"hypothesisSequence")==position+1&&D.Int(row,"expectedHypothesisSequence")==position&&
            D.Text(row,"eventId")==D.Id("HypothesisEvent/1",D.Text(hypothesis,"projectId"),id,position+1)&&
            (type=="superseded"?D.Digest(D.Text(row,"successorHypothesisId"))&&D.Text(row,"successorHypothesisId")!=id:next==null),
            "store.corrupt","Hypothesis lifecycle history has an illegal state or event identity.","hypothesisId");
    }
    static void CheckExactHypothesisWrite(Map args,Map hypothesis,Map view){
        D.Require(D.Text(args,"issueId")==D.Text(hypothesis,"issueId"),"hypothesis.occurrence_mismatch",
            "The specified issue does not own the hypothesis.","issueId");
        D.Require(D.Int(args,"expectedHypothesisSequence")==D.Int(view,"hypothesisSequence"),"hypothesis.sequence_conflict",
            "Hypothesis lifecycle sequence changed before the request.","expectedHypothesisSequence");
    }
    void VerifyHypothesisSuccessor(Map hypothesis,Map issue,string successor){
        string id=D.Text(hypothesis,"hypothesisId");
        D.Require(successor!=id,"hypothesis.successor_invalid","A hypothesis cannot replace itself.","successorHypothesisId");
        var target=Get(successor,"Hypothesis");
        D.Require(IsDurableHypothesis(target)&&D.Text(target,"projectId")==project.RootId&&D.Text(target,"issueId")==D.Text(issue,"issueId")&&
            D.Text(target,"issueOccurrenceFingerprint")==D.Text(issue,"occurrenceFingerprint")&&
            D.Text(target,"hypothesisKind")==D.Text(hypothesis,"hypothesisKind"),"hypothesis.successor_invalid",
            "Successor must have the same project, issue occurrence and registered kind.","successorHypothesisId");
        var links=store.Of(HypothesisEvents).Select(Data).Where(e=>D.Text(e,"eventType")=="superseded")
            .ToDictionary(e=>D.Text(e,"hypothesisId"),e=>D.Text(e,"successorHypothesisId"),StringComparer.Ordinal);
        var visited=new HashSet<string>(StringComparer.Ordinal){id};
        string current=successor;
        while(current!=null){
            D.Require(visited.Add(current),"hypothesis.successor_cycle","This successor would create a replacement cycle.","successorHypothesisId");
            string next;current=links.TryGetValue(current,out next)?next:null;
        }
        string state=D.Text(DurableHypothesisView(target,issue),"lifecycle");
        D.Require(state=="proposed"||state=="active","hypothesis.successor_invalid","Successor must still participate in investigation.","successorHypothesisId");
    }
    Map TransitionHypothesis(Map args,string type){
        string id=D.Text(args,"hypothesisId");Map issue;
        var hypothesis=ScopedDurableHypothesis(args,id,out issue);
        var view=DurableHypothesisView(hypothesis,issue);
        CheckExactHypothesisWrite(args,hypothesis,view);
        string from=D.Text(view,"lifecycle"),target=HypothesisTarget(type,from);
        D.Require(target!=null,"hypothesis.transition_invalid","Transition is unavailable from the committed lifecycle state.","hypothesisId");
        if(type=="activated")D.Require(D.Text(view,"issueOccurrenceValidity")=="current","hypothesis.issue_closed",
            "An obsolete issue occurrence cannot activate a hypothesis.","issueOccurrenceFingerprint");
        string successor=null;
        if(type=="superseded"){
            successor=D.Text(args,"successorHypothesisId");VerifyHypothesisSuccessor(hypothesis,issue,successor);
        }
        long sequence=D.Int(view,"hypothesisSequence")+1;
        string eventId=D.Id("HypothesisEvent/1",project.RootId,id,sequence);
        var row=D.Obj("schemaVersion",3,"eventId",eventId,"hypothesisId",id,"hypothesisSequence",sequence,"eventType",type,
            "fromStatus",from,"toStatus",target,"actorType","core","actorRef",IssueActor,"reason",D.Text(args,"reason"),
            "successorHypothesisId",successor,"expectedHypothesisSequence",sequence-1,"idempotencyKey",IssueIdempotencyKey,"createdAt",D.Utc());
        Add(HypothesisEvents,eventId,"HypothesisEvent",row);
        Change("hypothesis_"+type,id,D.Obj("eventId",eventId,"hypothesisSequence",sequence,"successorHypothesisId",successor));
        return ProjectHypothesis(hypothesis,D.Maps(view,"revisionHistory").ToArray(),D.Maps(view,"stateHistory").Concat(new[]{row}).ToArray(),issue);
    }
    Map ReadHypothesisEvents(Map args){
        Map issue;var hypothesis=ScopedDurableHypothesis(args,D.Text(args,"hypothesisId"),out issue);
        return Page(D.Maps(DurableHypothesisView(hypothesis,issue),"stateHistory"),args,32);
    }
}
}
