using System;
using System.Collections.Generic;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    internal string IssueIdempotencyKey {get;set;}
    IEnumerable<Map> DurableHistory(string id){
        return store.Of(IssueEvents).Select(Data).Where(e=>D.Text(e,"issueId")==id);
    }
    Map DurableIssueView(Map issue){
        return ProjectDurableIssue(issue,DurableHistory(D.Text(issue,"issueId")).ToArray());
    }
    static Map ProjectDurableIssue(Map issue,Map[] events){
        var last=events.LastOrDefault();
        D.Require(last!=null,"store.corrupt","Durable issue is missing its opening event.","issueId");
        for(int index=0;index<events.Length;index++){
            var item=events[index];
            D.Require(D.Int(item,"issueSequence")==index+1&&D.Int(item,"expectedIssueSequence")==index&&
                D.Text(item,"issueId")==D.Text(issue,"issueId")&&
                (index==0?D.Text(item,"eventType")=="opened"&&D.Text(item,"toStatus")=="open"&&D.Get(item,"fromStatus")==null:
                    D.Text(item,"eventType")!="opened"&&D.Text(item,"fromStatus")==D.Text(events[index-1],"toStatus")),
                "store.corrupt","Durable issue event sequence or state history is inconsistent.","issueId");
        }
        string state=D.Text(last,"toStatus");
        var result=new Map(issue,StringComparer.Ordinal){
            {"status",state},{"issueSequence",D.Int(last,"issueSequence")},{"stateHistory",events},
            {"attemptCount",events.Count(e=>D.Text(e,"fromStatus")!=D.Text(e,"toStatus")&&D.Text(e,"toStatus")=="investigating")},
            {"allowedActions",DurableIssueTransitions[state]},
            {"linkedRecordRefs",Set(events.Where(e=>D.Text(e,"eventType")=="record_linked").SelectMany(e=>D.Maps(e,"recordRefs")))},
            {"linkedHypothesisRefs",Set(events.Where(e=>D.Text(e,"eventType")=="hypothesis_attached").SelectMany(e=>D.Maps(e,"hypothesisRefs")))}
        };
        var candidates=D.Maps(issue,"affectedRecordRefs").Concat(D.Maps(result,"linkedRecordRefs"))
            .Where(r=>D.Text(r,"kind")=="candidate_revision");
        result["blockingCandidateRefs"]=D.Flag(IssueTypeSpec(D.Text(issue,"issueType")),"blocksAffectedCandidates")&&
            state!="resolved"&&state!="superseded"?Set(candidates):new Map[0];
        return result;
    }
    Map IssueList(Map args){
        string scope=D.Text(args,"scope"),kind=D.Text(args,"issueType"),status=D.Text(args,"status"),q=D.Text(args,"query");
        if(scope.Length>0)Scope(scope);
        var items=store.Of(IssueRecords).Select(Data).Where(x=>scope.Length==0||IssueProjectScope(x)==scope)
            .Where(x=>kind.Length==0||D.Text(x,"issueType")==kind||D.Text(x,"type")==kind)
            .Select(x=>IssueView(D.Text(x,"issueId"))).Where(x=>(status.Length==0||D.Text(x,"status")==status)&&
                (q.Length==0||new[]{D.Text(x,"issueType"),D.Text(x,"type"),D.Text(x,"trigger"),D.Text(D.MapAt(x,"trigger"),"ruleId"),
                D.Text(x,"status")}.Any(s=>s.IndexOf(q,StringComparison.OrdinalIgnoreCase)>=0)));
        return Page(items,args,32);
    }
    Map OpenDurableIssue(Map args){
        var scope=NormalizeIssueScope(D.MapAt(args,"scope"));
        var trigger=D.MapAt(args,"trigger");
        D.Require(D.Text(trigger,"sourceKind")=="core","issue.trigger_unauthorized",
            "Only the compatible importer or its registered Core producer can declare this trigger kind.","trigger.sourceKind");
        var source=IssueRef(D.MapAt(trigger,"sourceRef"),scope);
        var details=trigger.ContainsKey("detailsRef")?IssueRef(D.MapAt(trigger,"detailsRef"),scope):source;
        return RegisterDurableIssue(args,scope,source,details);
    }
    Map RegisterDurableIssue(Map args,Map scope,Map source,Map details,object stableSource=null){
        string type=D.Text(args,"issueType");
        var spec=IssueTypeSpec(type);
        string sourceKind=D.Text(D.MapAt(args,"trigger"),"sourceKind");
        D.Require(D.Strings(spec,"allowedCreationSources").Contains(sourceKind),"issue.trigger_unauthorized","Issue type does not accept this source.","trigger.sourceKind");
        var subjects=IssueRefs(args,"subjectRefs",scope);var affected=IssueRefs(args,"affectedRecordRefs",scope);
        D.Require(subjects.Length>0,"issue.subject_required","An issue requires an explicit subject.","subjectRefs");
        string rule=(sourceKind=="legacy_diagnostic"?"legacy.":"core.")+type;
        string triggerFingerprint=D.Id("IssueTrigger/1",sourceKind,stableSource??source,rule,D.Int(spec,"version"));
        string identity=D.Id("IssueIdentity/1",project.RootId,type,scope,subjects,affected,rule,D.Int(spec,"version"));
        string occurrence=D.Id("IssueOccurrence/1",identity,triggerFingerprint);
        string issueId=D.Id("DurableIssue/1",identity,occurrence);
        string observation=D.Id("IssueObservation/1",occurrence,details);
        string supersedes=D.Text(args,"supersedesIssueId");
        string reason=D.Text(args,"reason");
        var existing=store.Find(issueId);
        if(existing!=null){
            var issue=Data(existing);
            D.Require(D.Text(issue,"supersedesIssueId")==supersedes,"issue.identity_conflict","Existing issue has different predecessor metadata.","supersedesIssueId");
            var history=DurableHistory(issueId).ToArray();
            if(history.Any(e=>D.Text(e,"eventType")=="observed"&&D.Text(e,"observationFingerprint")==observation)){
                NoMutation=true;return ProjectDurableIssue(issue,history);
            }
            string status=D.Text(history.Last(),"toStatus");
            var seen=AppendIssueEvent(issueId,D.Int(history.Last(),"issueSequence"),"observed",status,status,reason,
                recordRefs:new[]{details},observation:observation);
            return ProjectDurableIssue(issue,history.Concat(new[]{seen}).ToArray());
        }
        if(supersedes.Length>0){
            var predecessor=Get(supersedes,"Issue");
            D.Require(IsDurableIssue(predecessor)&&IssueProjectScope(predecessor)==D.Text(scope,"projectScope")&&
                D.Text(predecessor,"issueType")==type,"issue.supersedes_invalid",
                "The replacement requires another durable issue of the same type in this project scope.","supersedesIssueId");
        }
        var trigger=D.Obj("sourceKind",sourceKind,"sourceRef",source,"ruleId",rule,"ruleVersion",D.Int(spec,"version"),
            "triggerFingerprint",triggerFingerprint,"detailsRef",details);
        var created=D.Obj("schemaVersion",3,"issueId",issueId,"projectId",project.RootId,"issueType",type,"scope",scope,
            "subjectRefs",subjects,"affectedRecordRefs",affected,"trigger",trigger,"identityFingerprint",identity,"occurrenceFingerprint",occurrence,
            "createdAt",D.Utc(),"createdBy",IssueActor,"initialSeverity",D.Text(spec,"defaultSeverity"),
            "supersedesIssueId",supersedes.Length==0?null:supersedes);
        Add(IssueRecords,issueId,"Issue",created);
        var opened=AppendIssueEvent(issueId,0,"opened",null,"open",reason,observation:observation);
        return ProjectDurableIssue(created,new[]{opened});
    }
    Map AppendIssueEvent(string id,long expected,string kind,string from,string to,string reason,
        Map[] evidence=null,Map[] hypotheses=null,Map[] resolutions=null,Map[] recordRefs=null,string observation=null){
        long next=expected+1;
        string eventId=D.Id("IssueEvent/1",project.RootId,id,next);
        var row=D.Obj("schemaVersion",3,"eventId",eventId,"issueId",id,"issueSequence",next,"eventType",kind,
            "fromStatus",from,"toStatus",to,"actorType","core","actorRef",IssueActor,
            "reason",reason,"evidenceRefs",evidence??new Map[0],"hypothesisRefs",hypotheses??new Map[0],
            "resolutionRefs",resolutions??new Map[0],"recordRefs",recordRefs??new Map[0],
            "observationFingerprint",observation,"expectedIssueSequence",expected,"idempotencyKey",IssueIdempotencyKey,"createdAt",D.Utc());
        Add(IssueEvents,eventId,"IssueEvent",row);
        return row;
    }
    Map IssueForChange(Map args,out Map[] history){
        string id=D.Text(args,"issueId");
        var issue=Get(id,"Issue");
        D.Require(IsDurableIssue(issue),"issue.legacy_record","The existing legacy issue uses its original workflow contract.","issueId");
        D.Require(D.Text(args,"scope")==IssueProjectScope(issue),"reference.cross_project","Requested scope does not own this issue.","scope");
        history=DurableHistory(id).ToArray();
        var last=history.LastOrDefault();
        D.Require(last!=null,"store.corrupt","Durable issue is missing its opening event.","issueId");
        D.Require(D.Int(last,"issueSequence")==D.Int(args,"expectedIssueSequence"),
            "issue.sequence_conflict","Issue sequence changed before the update.","expectedIssueSequence");
        return issue;
    }
    Map[] IssueEvidenceRefs(Map args,Map scope){
        var refs=IssueRefs(args,"evidenceRefs",scope);
        D.Require(refs.All(r=>D.Text(r,"kind")=="evidence"),"reference.type_mismatch","evidenceRefs must reference evidence records.","evidenceRefs");
        return refs;
    }
    Map[] IssueHypothesisRefs(Map args,Map scope,string issue){
        var refs=IssueRefs(args,"hypothesisRefs",scope);
        D.Require(refs.All(r=>D.Text(r,"kind")=="hypothesis"&&D.Text(Get(D.Text(r,"id"),"Hypothesis"),"issueId")==issue),
            "reference.type_mismatch","Hypotheses must belong to this exact issue.","hypothesisRefs");
        return refs;
    }
    IEnumerable<Map> KnownIssueReferences(Map issue,Map[] history){
        var trigger=D.MapAt(issue,"trigger");
        return D.Maps(issue,"subjectRefs").Concat(D.Maps(issue,"affectedRecordRefs"))
            .Concat(new[]{D.MapAt(trigger,"sourceRef")})
            .Concat(history.SelectMany(x=>D.Maps(x,"evidenceRefs").Concat(D.Maps(x,"resolutionRefs")).Concat(D.Maps(x,"recordRefs"))))
            .GroupBy(D.Json,StringComparer.Ordinal).Select(g=>g.First());
    }
    IEnumerable<Map> KnownIssueEvidence(IEnumerable<Map> refs){
        foreach(var record in refs){
            string kind=D.Text(record,"kind"),id=D.Text(record,"id");
            if(kind=="evidence")yield return Get(id,"Evidence");
            if(kind=="evidence_verification")yield return Get(D.Text(Get(id,"EvidenceVerification"),"evidenceId"),"Evidence");
            if(kind=="claim_revision"||kind=="claim_assessment"){
                string revision=kind=="claim_revision"?id:D.Text(Get(id,"ClaimAssessment"),"claimRevisionId");
                foreach(var proof in D.Maps(Get(revision,"ClaimRevision"),"evidenceLinks"))yield return Get(D.Text(proof,"evidenceId"),"Evidence");
            }
        }
    }
    void RequireNewIssueInput(Map issue,Map[] history,Map[] submitted,Map[] records,bool newSnapshot){
        var refs=KnownIssueReferences(issue,history).ToArray();
        var known=KnownIssueEvidence(refs).GroupBy(e=>D.Text(e,"evidenceId")).Select(g=>g.First()).ToArray();
        bool hasNewEvidence=submitted.Any(reference=>{
            string id=D.Text(reference,"id");
            if(known.Any(oldEvidence=>D.Text(oldEvidence,"evidenceId")==id))return false;
            var e=Get(id,"Evidence");
            var v=Verifications(id).LastOrDefault();
            if(!V2(e)||D.Text(v,"result")!="verified"||Currentness(e,"")!="current")return false;
            return !newSnapshot||known.Any(old=>V2(old)&&EvidenceDocument(old)==EvidenceDocument(e)&&SnapshotId(old)!=SnapshotId(e));
        });
        bool hasNewRecord=!newSnapshot&&records.Any(reference=>NewIssueInvestigationInput(reference,refs,known,history.Last()));
        D.Require(hasNewEvidence||hasNewRecord,"issue.new_input_required",
            "A new scoped source, revision or verified investigation input is required for this transition.","evidenceRefs");
    }
    bool NewIssueInvestigationInput(Map proposed,Map[] knownRefs,Map[] evidence,Map last){
        string id=D.Text(proposed,"id"),kind=D.Text(proposed,"kind");
        if(knownRefs.Any(r=>D.Text(r,"id")==id))return false;
        if(kind=="claim_revision"){
            var revision=Get(id,"ClaimRevision");
            string claim=D.Text(revision,"claimId");
            if(D.Text(ClaimHead(claim),"claimRevisionId")!=id)return false;
            return knownRefs.Where(r=>D.Text(r,"kind")=="claim_revision").Select(r=>Get(D.Text(r,"id"),"ClaimRevision"))
                .Any(r=>D.Text(r,"claimId")==claim&&D.Int(r,"revisionNumber")<D.Int(revision,"revisionNumber"));
        }
        if(kind=="evidence_verification"){
            var verification=Get(id,"EvidenceVerification");
            string evidenceId=D.Text(verification,"evidenceId");
            var reviewed=evidence.SingleOrDefault(e=>D.Text(e,"evidenceId")==evidenceId);
            return reviewed!=null&&D.Text(verification,"result")=="verified"&&Currentness(reviewed,"")=="current"&&
                D.Text(Verifications(evidenceId).LastOrDefault(),"verificationId")==id&&
                StringComparer.Ordinal.Compare(D.Text(verification,"createdAt"),D.Text(last,"createdAt"))>0;
        }
        return false;
    }
    void RequireIssueResolution(Map issue,Map[] resolutions){
        D.Require(resolutions.Length>0,"issue.resolution_required","Resolution requires exact supporting records.","resolutionRefs");
        var policy=D.Text(IssueTypeSpec(D.Text(issue,"issueType")),"resolutionPolicy");
        D.Require(policy!="manual_investigation","issue.resolution_unverified",
            "The registered policy has no independent automatic resolution evaluator.","resolutionRefs");
        var affected=new HashSet<string>(D.Maps(issue,"affectedRecordRefs").Where(r=>D.Text(r,"kind")=="claim_revision").Select(r=>D.Text(r,"id")));
        foreach(var reference in resolutions){
            D.Require(D.Text(reference,"kind")=="claim_assessment","issue.resolution_unverified",
                "The issue policy requires a current deterministic claim assessment.","resolutionRefs");
            var assessment=Get(D.Text(reference,"id"),"ClaimAssessment");
            string revisionId=D.Text(assessment,"claimRevisionId");
            D.Require(affected.Contains(revisionId)&&D.Text(assessment,"method")=="deterministic_rule"&&
                D.Text(assessment,"reviewerPrincipal")=="nrts.core"&&D.Text(assessment,"verdict")=="supported"&&
                AssessmentCurrent(assessment,new HashSet<string>(StringComparer.Ordinal))&&AssessmentState(revisionId)=="supported",
                "issue.resolution_unverified","The assessment is not a current decisive proof of an exact affected claim revision.","resolutionRefs");
            var statement=D.MapAt(Get(D.Text(Get(revisionId,"ClaimRevision"),"claimId"),"Claim"),"statement");
            string predicate=D.Text(D.MapAt(statement,"predicate"),"id");
            bool applicable=policy=="claim_support"||policy=="identity_proof"&&(predicate=="identity.same_entity"||predicate=="design.represents")||
                policy=="installed_revision_proof"&&predicate=="revision.applies_to"||policy=="native_parent_proof"&&predicate=="structure.parent";
            if(policy=="review_consensus"){
                string summary=D.Text(ReviewSummary(revisionId,IssueProjectScope(issue)),"status");
                applicable=summary=="provisionally_supported";
            }
            D.Require(applicable,"issue.resolution_unverified","The deterministic proof does not discharge the registered IssueType policy.","resolutionRefs");
        }
    }
    Map ChangeDurableIssue(Map args,bool reopen){
        Map[] history;
        var issue=IssueForChange(args,out history);
        string id=D.Text(issue,"issueId"),from=D.Text(history.Last(),"toStatus");
        string to=reopen?"triaged":D.Text(args,"toStatus");
        D.Require((reopen?(from=="resolved"||from=="unresolved"):D.Text(args,"fromStatus")==from)&&
            DurableIssueTransitions[from].Contains(to),"issue.transition_invalid","Issue state transition is not allowed.","toStatus");
        var scope=D.MapAt(issue,"scope");
        var evidence=IssueEvidenceRefs(args,scope);
        var hypotheses=IssueHypothesisRefs(args,scope,id);
        var resolutions=IssueRefs(args,"resolutionRefs",scope);
        var inputs=IssueRefs(args,"recordRefs",scope);
        string successorId=D.Text(args,"supersedingIssueId");
        D.Require(to=="superseded"||successorId.Length==0,"issue.supersedes_invalid","Only a supersession event accepts a replacement issue.","supersedingIssueId");
        if(to=="superseded"){
            D.Require(successorId.Length>0,"issue.supersedes_required","Supersession requires a replacement issue.","supersedingIssueId");
            var successor=Get(successorId,"Issue");
            D.Require(IsDurableIssue(successor)&&D.Text(successor,"supersedesIssueId")==id&&IssueProjectScope(successor)==IssueProjectScope(issue),
                "issue.supersedes_invalid","Replacement issue must explicitly identify this predecessor.","supersedingIssueId");
            D.Require(resolutions.Length==0,"issue.resolution_invalid","Supersession records only the explicit replacement reference.","resolutionRefs");
            resolutions=new[]{IssueRef(Ref("issue",successorId),scope)};
        }else if(to=="resolved")RequireIssueResolution(issue,resolutions);
        else D.Require(resolutions.Length==0,"issue.resolution_invalid","Resolution references apply only to a resolved issue.","resolutionRefs");
        bool returning=to=="triaged"&&(from=="unresolved"||from=="resolved");
        if(returning||from=="waiting_human"&&to=="investigating")RequireNewIssueInput(issue,history,evidence,inputs,from=="resolved");
        else D.Require(inputs.Length==0,"issue.transition_invalid","New investigation input only applies to returning issues.","recordRefs");
        var step=AppendIssueEvent(id,D.Int(history.Last(),"issueSequence"),returning?"reopened":"transitioned",from,to,
            D.Text(args,"reason"),evidence,hypotheses,resolutions,inputs);
        return ProjectDurableIssue(issue,history.Concat(new[]{step}).ToArray());
    }
    Map LinkDurableIssue(Map args,bool attachHypothesis){
        Map[] history;
        var issue=IssueForChange(args,out history);
        string id=D.Text(issue,"issueId"),status=D.Text(history.Last(),"toStatus");
        D.Require(status!="superseded","issue.transition_invalid","Superseded issues are immutable history.","issueId");
        string kind=attachHypothesis?"hypothesis_attached":"record_linked",field=attachHypothesis?"hypothesisRefs":"recordRefs";
        var refs=attachHypothesis?IssueHypothesisRefs(args,D.MapAt(issue,"scope"),id):IssueRefs(args,field,D.MapAt(issue,"scope"));
        D.Require(refs.All(r=>D.Text(r,"id")!=id),"dependency.cycle","An issue cannot link to itself.","recordRefs");
        var previous=new HashSet<string>(history.Where(e=>D.Text(e,"eventType")==kind)
            .SelectMany(e=>D.Maps(e,field)).Select(D.Json),StringComparer.Ordinal);
        var novel=refs.Where(r=>!previous.Contains(D.Json(r))).ToArray();
        if(novel.Length==0){NoMutation=true;return ProjectDurableIssue(issue,history);}
        var linked=AppendIssueEvent(id,D.Int(history.Last(),"issueSequence"),kind,status,status,D.Text(args,"reason"),
            hypotheses:attachHypothesis?novel:null,recordRefs:attachHypothesis?null:novel);
        return ProjectDurableIssue(issue,history.Concat(new[]{linked}).ToArray());
    }
}
}
