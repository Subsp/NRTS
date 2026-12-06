using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed class HypothesisRevisionRegression {
    const string Scope="fixture";
    readonly string root;
    readonly Map cases=D.Obj();
    readonly List<string> extras=new List<string>();
    Map original,other;
    int stagedRevisionCount;

    HypothesisRevisionRegression(string root){this.root=root;}
    static void Check(bool ok,string description){if(!ok)throw new Exception(description);}
    static void Failed(string code,Action action){
        try{action();}
        catch(KnowledgeError ex){Check(ex.Code==code,"Expected "+code+" but received "+ex.Code+": "+ex.Message);return;}
        throw new Exception("Expected rejection "+code);
    }
    static Map Ref(string kind,string id){return D.Obj("kind",kind,"id",id);}
    static string HypothesisId(Map view){return D.Text(D.MapAt(view,"hypothesis"),"hypothesisId");}
    static Map Head(Map view){return D.MapAt(view,"head");}
    static string RevisionId(Map view){return D.Text(Head(view),"hypothesisRevisionId");}
    Map Call(string op,Map args,Map basis=null,string key=null,bool trusted=false,bool useSequence=true){
        var request=D.Obj("protocolVersion",1,"operation",op,"arguments",args,"audit",
            D.Obj("runId","nrts.issue_core","toolInvocationId",Guid.NewGuid().ToString("N"),"toolVersion","knowledge/1",
                "toolRegistryVersion","knowledge/1","toolSchemaHash",KnowledgeContract.Fingerprint));
        if(basis!=null){
            request[useSequence?"expectedKnowledgeSequence":"expectedKnowledgeRevision"]=D.Get(basis,"knowledgeSequence");
            request["expectedProjectRevision"]=D.Get(basis,"projectRevision");
            request["idempotencyKey"]=key??Guid.NewGuid().ToString("N");
        }
        var answer=trusted?Project.ExecuteIssueMaintenance(root,request):Project.ExecuteKnowledge(root,request);
        if(!D.Flag(answer,"ok"))throw new KnowledgeError(D.Text(answer,"code"),D.Text(answer,"message"),D.Text(D.MapAt(answer,"details"),"field"));
        return D.MapAt(answer,"result");
    }
    Map Snapshot(){return Call("project.snapshot",D.Obj());}
    Map Read(string op,Map args){return D.MapAt(Call(op,args),"value");}
    Map Write(string op,Map args,bool core=true){return D.MapAt(Call(op,args,Snapshot(),null,core),"value");}
    Map View(string id){return Read("hypothesis.get",D.Obj("id",id,"scope",Scope));}
    static Map Engineering(string stage="designed"){
        return D.Obj("projectScope",Scope,"engineeringStage",stage,"designSnapshotRefs",new Map[0],
            "configuration",D.Obj("state","unknown"),"conditions",new Map[0]);
    }
    Map Open(){
        var anchor=Ref("project_object","a");
        return Write("issue.open",D.Obj("issueType","identity_ambiguity","scope",D.Obj("projectScope",Scope),
            "subjectRefs",new[]{anchor},"affectedRecordRefs",new Map[0],
            "trigger",D.Obj("sourceKind","core","sourceRef",anchor),"reason","Synthetic issue for revision tests."));
    }
    Map Propose(Map issue,string predicate){
        var statement=D.Obj("subjectRef",Ref("project_object","a"),"predicate",D.Obj("id",predicate,"version",1),
            "objectRef",Ref("project_object","b"),"qualifiers",D.Obj(),"scope",Engineering());
        var latest=Read("issue.get",D.Obj("id",D.Text(issue,"issueId")));
        return Write("hypothesis.propose",D.Obj("issueId",D.Text(latest,"issueId"),"issueOccurrenceFingerprint",D.Text(latest,"occurrenceFingerprint"),
            "expectedIssueSequence",D.Int(latest,"issueSequence"),"hypothesisKind","identity_mapping","hypothesisKindVersion",1,
            "proposition",statement,"rationale","Initial rationale.","expectedObservations",new[]{"A source identifies the relation."},
            "falsificationCriteria",new[]{"The source contradicts that relation."},"changeReason","Test initial hypothesis."));
    }
    static Map Revise(Map view,string reason){
        var h=D.MapAt(view,"hypothesis");
        return D.Obj("hypothesisId",HypothesisId(view),"scope",Scope,"issueId",D.Text(h,"issueId"),"issueOccurrenceFingerprint",D.Text(h,"issueOccurrenceFingerprint"),
            "propositionFingerprint",D.Text(h,"propositionFingerprint"),"scopeFingerprint",D.Text(h,"scopeFingerprint"),
            "expectedHypothesisSequence",D.Int(view,"hypothesisSequence"),"expectedHeadRevisionId",RevisionId(view),"changeReason",reason);
    }
    void Case(string id,Action test){test();cases[id]="PASS";}
    Map IssueOf(Map view){return Read("issue.get",D.Obj("id",D.Text(D.MapAt(view,"hypothesis"),"issueId")));}
    Map Revision(string id,string scope=Scope){return Read("hypothesis.revision.get",D.Obj("id",id,"scope",scope));}
    string Records(string group){return Path.Combine(root,".nrts","knowledge","v1","records",group);}
    string RecordFile(string group,string id){return Directory.GetFiles(Records(group),id+"-*.json").Single();}

    void PublicationFailure(){
        var beforeView=View(HypothesisId(original));var beforeIssue=IssueOf(beforeView);var basis=Snapshot();
        var proposal=Revise(beforeView,"Publish after the temporary failure.");proposal["rationale"]="A repairable publication test.";
        string folder=Path.Combine(root,".nrts","knowledge","v1","events"),collision=null;
        var staged=new HashSet<string>(Directory.GetFiles(Records("hypothesis-revisions"),"*.json"),StringComparer.OrdinalIgnoreCase);
        try{
            KnowledgeStoreFaultFixture.OnEventWrite=(entry,destination)=>{
                if(D.Text(entry,"operation")!="hypothesis.revise")return;
                string target=Path.GetFullPath(destination);
                Check(String.Equals(Path.GetDirectoryName(target),folder,StringComparison.OrdinalIgnoreCase),
                    "Fault fixture attempted to write outside its event folder.");
                using(var file=new FileStream(target,FileMode.CreateNew,FileAccess.Write,FileShare.None)){}
                collision=target;
            };
            Failed("knowledge.io",()=>Call("hypothesis.revise",proposal,basis,"revision-publication-failure",true));
        }finally{
            KnowledgeStoreFaultFixture.OnEventWrite=null;
            if(collision!=null)File.Delete(collision);
        }
        var uncommitted=Directory.GetFiles(Records("hypothesis-revisions"),"*.json").Where(f=>!staged.Contains(f)).ToArray();
        stagedRevisionCount=uncommitted.Length;
        Check(collision!=null&&stagedRevisionCount==1,"Fault fixture did not fail after staging the revision.");
        var raw=(Map)NativeFactJson.Read(File.ReadAllBytes(uncommitted.Single()));
        string stagedId=D.Text(raw,"id");
        Check(D.Int(Snapshot(),"knowledgeSequence")==D.Int(basis,"knowledgeSequence")&&
            D.Json(View(HypothesisId(original)))==D.Json(beforeView)&&D.Json(IssueOf(beforeView))==D.Json(beforeIssue),
            "A partially committed revision changed the durable hypothesis or issue.");
        Failed("reference.not_found",()=>Revision(stagedId));
        var receipt=Call("hypothesis.revise",proposal,basis,"revision-publication-failure",true);
        var retried=D.MapAt(receipt,"value");
        Check(RevisionId(retried)==stagedId&&D.Int(receipt,"knowledgeSequence")==D.Int(basis,"knowledgeSequence")+1&&
            D.Maps(retried,"revisionHistory").Count()==D.Maps(beforeView,"revisionHistory").Count()+1,
            "The failed publication could not be retried cleanly with the same request.");
    }
    Map UpgradeLegacy(){
        var issues=Read("issue.list",D.Obj("scope",Scope,"issueType","identity_ambiguity","status","open","limit",128));
        var available=D.Maps(issues,"items").SelectMany(issue=>D.Maps(Read("hypothesis.list",
            D.Obj("id",D.Text(issue,"issueId"),"scope",Scope,"limit",128)),"items"));
        var candidate=available.First(v=>D.Int(Head(v),"schemaVersion")==3&&D.Text(v,"lifecycle")=="proposed");
        string id=RevisionId(candidate);
        string path=RecordFile("hypothesis-revisions",id);
        string oldHash=KnowledgeSource.KnowledgeFileHash(path);
        var args=Revise(candidate,"Continue an exact initial revision published by the previous version.");
        args["rationale"]="Additional rationale appended to the pre-existing v3 revision.";
        var appended=Write("hypothesis.revise",args);
        Check(D.Int(Head(appended),"schemaVersion")==5&&D.Text(Head(appended),"previousRevisionId")==id&&
            KnowledgeSource.KnowledgeFileHash(path)==oldHash&&D.Json(Revision(id))==D.Json(Head(candidate)),
            "Previous release revision was overwritten or not readable after the append.");
        return D.Obj("legacyRevisionId",id,"legacySchemaVersion",3,"appendedRevisionId",RevisionId(appended),"appendedSchemaVersion",5,
            "initialRevisionSha256",oldHash);
    }
    Map Run(string priorProject){
        var issue=Open();
        original=Propose(issue,"identity.same_entity");
        other=Propose(issue,"identity.distinct_project_records");
        string stableId=HypothesisId(original),initialId=RevisionId(original),initialPath=RecordFile("hypothesis-revisions",initialId);
        string initialHash=KnowledgeSource.KnowledgeFileHash(initialPath);
        Map first=null;
        Case("B3-09",()=>{
            var baseline=Snapshot();var beforeIssue=IssueOf(original);
            var args=Revise(original,"Add a substantive observation.");args["rationale"]="A later investigation refined the rationale.";
            var receipt=Call("hypothesis.revise",args,baseline,null,true);
            first=D.MapAt(receipt,"value");
            Check(KnowledgeSource.KnowledgeFileHash(initialPath)==initialHash&&D.Json(Revision(initialId))==D.Json(Head(original))&&
                D.Int(Head(first),"schemaVersion")==5&&D.Text(Head(first),"previousRevisionId")==initialId,
                "Appending rewrote the initial revision or severed the predecessor.");
            Check(D.Json(IssueOf(first))==D.Json(beforeIssue)&&D.Json(D.Get(first,"hypothesis"))==D.Json(D.Get(original,"hypothesis"))&&
                D.Int(receipt,"knowledgeSequence")==D.Int(baseline,"knowledgeSequence")+1&&
                D.Maps(receipt,"recordRefs").Select(x=>D.Text(x,"kind")).SequenceEqual(new[]{"HypothesisRevision"})&&
                D.Int(first,"hypothesisSequence")==D.Int(original,"hypothesisSequence")&&D.Text(first,"lifecycle")=="proposed",
                "Revision affected a different sequence, issue, lifecycle, claim or evaluation.");
            string eventName=D.Text(receipt,"eventRef")+".json";
            var entry=(Map)NativeFactJson.Read(File.ReadAllBytes(Path.Combine(root,".nrts","knowledge","v1","events",eventName)));
            var change=D.Maps(entry,"changes").Single();
            Check(D.Text(change,"kind")=="hypothesis_revision_added"&&D.Text(change,"hypothesisRevisionId")==RevisionId(first),
                "The event is missing the durable revision-added marker.");
        });
        Case("B3-57",()=>{
            var premise=Write("claim.propose",D.Obj("statement",D.Obj("subject",Ref("project_object","a"),
                "predicate",D.Obj("id","identity.same_entity","version",1),"object",Ref("project_object","b"),"qualifiers",D.Obj()),
                "scope",Engineering()),false);
            var premiseRevision=D.MapAt(premise,"head");
            string premiseId=D.Text(premiseRevision,"claimRevisionId");
            var args=Revise(first,"Replace observations while retaining the rationale.");
            args.Remove("expectedHeadRevisionId");args["expectedRevisionNumber"]=2;
            args["expectedObservations"]=new[]{"首次观察 🔧","Second new observation.\nWith its original line ending."};
            args["falsificationCriteria"]=new string[0];
            args["premiseClaimRevisionRefs"]=new[]{Ref("claim_revision",premiseId),Ref("claim_revision",premiseId)};
            var next=Write("hypothesis.revise",args);
            Check(HypothesisId(next)==stableId&&RevisionId(next)!=RevisionId(first)&&D.Int(Head(next),"revisionNumber")==3&&
                D.Text(Head(next),"contentFingerprint")!=D.Text(Head(first),"contentFingerprint")&&
                D.Text(Head(next),"issueId")==D.Text(D.MapAt(original,"hypothesis"),"issueId")&&
                D.Text(Head(next),"issueOccurrenceFingerprint")==D.Text(D.MapAt(original,"hypothesis"),"issueOccurrenceFingerprint"),
                "A substantive change did not get a new bound identity, fingerprint and sequence.");
            Check(D.Strings(Head(next),"expectedObservations").SequenceEqual(new[]{"首次观察 🔧","Second new observation.\nWith its original line ending."})&&
                D.Strings(Head(next),"falsificationCriteria").Length==0&&D.Text(Head(next),"rationale")==D.Text(Head(first),"rationale"),
                "Patch omission, explicit clearing or observation order was not respected.");
            var pinned=D.Maps(Head(next),"premiseClaimRevisionRefs").Single();
            Check(D.Text(pinned,"id")==premiseId&&D.Text(pinned,"fingerprint")==D.Hash(premiseRevision),
                "The proposed premise did not preserve its exact revision fingerprint.");
            var page=Read("hypothesis.revisions.list",D.Obj("id",stableId,"scope",Scope,"limit",2));
            Check(D.Int(page,"total")==3&&D.Int(page,"nextOffset")==2&&
                D.Maps(page,"items").Select(r=>D.Text(r,"hypothesisRevisionId")).SequenceEqual(new[]{initialId,RevisionId(first)}),
                "Mixed revision versions cannot be read with stable pagination.");
        });
        Case("B3-58",()=>{
            var args=Revise(View(stableId),"Attempt to change the proposition.");args["propositionFingerprint"]=D.Hash("other proposition");
            Failed("hypothesis.proposition_changed",()=>Write("hypothesis.revise",args));
            var injected=Revise(View(stableId),"Attempt to submit mutable proposition.");
            injected["proposition"]=D.MapAt(D.MapAt(original,"hypothesis"),"proposition");
            Failed("knowledge.schema",()=>Write("hypothesis.revise",injected));
        });
        Case("B3-59",()=>{
            var args=Revise(View(stableId),"Attempt to change the scope.");args["scopeFingerprint"]=D.Hash("other scope");
            Failed("hypothesis.scope_changed",()=>Write("hypothesis.revise",args));
            args=Revise(View(stableId),"Attempt to revise the issue's obsolete occurrence.");
            args["issueOccurrenceFingerprint"]=D.Hash("different occurrence");
            Failed("hypothesis.occurrence_mismatch",()=>Write("hypothesis.revise",args));
        });
        Case("B3-60",()=>{
            var current=View(stableId);
            var noExpected=Revise(current,"Missing expected head.");noExpected.Remove("expectedHeadRevisionId");
            Failed("hypothesis.revision_version_required",()=>Write("hypothesis.revise",noExpected));
            var foreign=Revise(current,"Try a different hypothesis's head.");foreign["expectedHeadRevisionId"]=RevisionId(other);
            Failed("hypothesis.revision_conflict",()=>Write("hypothesis.revise",foreign));
            var skipped=Revise(current,"Try a future revision number.");skipped["expectedRevisionNumber"]=8;
            Failed("hypothesis.revision_conflict",()=>Write("hypothesis.revise",skipped));
            foreach(string wrong in new[]{initialId,RevisionId(other),D.Hash("future predecessor")}){
                var bad=Revise(current,"Try a predecessor other than the head.");bad["previousRevisionId"]=wrong;
                Failed("hypothesis.predecessor_invalid",()=>Write("hypothesis.revise",bad));
            }
            var advance=Revise(current,"Try to choose a new revision number.");advance["revisionNumber"]=99;
            Failed("knowledge.schema",()=>Write("hypothesis.revise",advance));
            var validPredecessor=Revise(current,"Explicitly confirm the current head.");validPredecessor["previousRevisionId"]=RevisionId(current);
            validPredecessor["rationale"]="The confirmed direct successor.";
            var after=Write("hypothesis.revise",validPredecessor);
            Check(D.Text(Head(after),"previousRevisionId")==RevisionId(current),"Valid explicit predecessor could not be confirmed.");
        });
        Case("B3-75",()=>{
            var baseline=Snapshot();var view=View(stableId);
            var args=Revise(view,"One of the competing revisions will commit.");
            args["rationale"]="Revision submitted during the same-head race.";
            Func<string> competing=()=>{
                try{Call("hypothesis.revise",args,baseline,null,true);return "accepted";}
                catch(KnowledgeError error){return error.Code;}
            };
            var contenders=new[]{Task.Run(competing),Task.Run(competing)};
            Task.WaitAll(contenders);
            Check(contenders.Select(t=>t.Result).OrderBy(x=>x).SequenceEqual(new[]{"accepted","knowledge.version_conflict"})&&
                D.Int(Head(View(stableId)),"revisionNumber")==D.Int(Head(view),"revisionNumber")+1,
                "The same-head race published more than one successor.");
            Failed("hypothesis.revision_conflict",()=>Write("hypothesis.revise",args));
            var wrongLifecycle=Revise(View(stableId),"Use a stale lifecycle precondition.");wrongLifecycle["expectedHypothesisSequence"]=2;
            Failed("hypothesis.sequence_conflict",()=>Write("hypothesis.revise",wrongLifecycle));
        });
        Case("B3-77",PublicationFailure);
        Map reasonContract=null;
        Case("B3-79",()=>{
            var basis=Snapshot();var args=Revise(View(stableId),"Commit and replay an exact request.");
            args["rationale"]="Stable idempotency example.";
            var result=Call("hypothesis.revise",args,basis,"revision-79",true);
            Check(D.Json(result)==D.Json(Call("hypothesis.revise",args,basis,"revision-79",true))&&
                D.Int(Snapshot(),"knowledgeSequence")==D.Int(result,"knowledgeSequence"),"Exact replay created another revision.");
            var different=new Map(args);different["rationale"]="Different request with occupied key.";
            Failed("knowledge.idempotency_conflict",()=>Call("hypothesis.revise",different,basis,"revision-79",true));
            var live=View(stableId);var before=Snapshot();var issueBefore=IssueOf(live);
            var oldHead=Head(live);string oldId=RevisionId(live),oldPath=RecordFile("hypothesis-revisions",oldId);
            string oldHash=KnowledgeSource.KnowledgeFileHash(oldPath);
            var reasonOnly=Revise(live,"Clarify why the same evidence was retained.");
            var appendedReceipt=Call("hypothesis.revise",reasonOnly,before,"revision-79-reason",true);
            var appended=D.MapAt(appendedReceipt,"value");var newHead=Head(appended);
            long sequence=D.Int(before,"knowledgeSequence"),nextSequence=D.Int(appendedReceipt,"knowledgeSequence");
            Check(RevisionId(appended)!=oldId&&D.Text(newHead,"previousRevisionId")==oldId&&
                D.Int(newHead,"revisionNumber")==D.Int(oldHead,"revisionNumber")+1&&nextSequence==sequence+1&&
                D.Text(newHead,"changeReason")==D.Text(reasonOnly,"changeReason")&&
                D.Text(newHead,"contentFingerprint")!=D.Text(oldHead,"contentFingerprint"),
                "Changing only the reason did not append a distinct revision and increment knowledge sequence once.");
            Check(D.Json(IssueOf(appended))==D.Json(issueBefore)&&D.Json(D.Get(appended,"hypothesis"))==D.Json(D.Get(live,"hypothesis"))&&
                D.Int(appended,"hypothesisSequence")==D.Int(live,"hypothesisSequence")&&
                D.Json(D.Get(appended,"stateHistory"))==D.Json(D.Get(live,"stateHistory"))&&D.Text(appended,"lifecycle")==D.Text(live,"lifecycle")&&
                D.Maps(appendedReceipt,"recordRefs").Select(x=>D.Text(x,"kind")).SequenceEqual(new[]{"HypothesisRevision"})&&
                D.Json(Revision(oldId))==D.Json(oldHead)&&KnowledgeSource.KnowledgeFileHash(oldPath)==oldHash,
                "A reason-only revision affected the issue, lifecycle, or preserved revision.");
            foreach(string field in new[]{"rationale","expectedObservations","falsificationCriteria","evidenceLinks","evidenceObligations","premiseClaimRevisionRefs"})
                Check(D.Json(D.Get(newHead,field))==D.Json(D.Get(oldHead,field)),"A reason-only revision changed "+field+".");
            Check(D.Json(Call("hypothesis.revise",reasonOnly,before,"revision-79-reason",true))==D.Json(appendedReceipt),
                "Exact replay of the reason-only append did not return its original receipt.");

            var unchanged=Revise(appended,D.Text(newHead,"changeReason"));var unchangedBasis=Snapshot();
            var noChange=Call("hypothesis.revise",unchanged,unchangedBasis,"revision-79-noop",true);
            Check(D.Json(D.MapAt(noChange,"value"))==D.Json(appended)&&D.Int(Snapshot(),"knowledgeSequence")==nextSequence&&
                D.Int(noChange,"knowledgeSequence")==nextSequence&&D.Get(noChange,"eventRef")==null&&!D.Maps(noChange,"recordRefs").Any()&&
                D.Json(Call("hypothesis.revise",unchanged,unchangedBasis,"revision-79-noop",true))==D.Json(noChange),
                "Identical revision content did not return a no-op with an idempotent receipt.");
            reasonContract=D.Obj("previousRevisionId",oldId,"newRevisionId",RevisionId(appended),"previousFingerprint",D.Text(oldHead,"contentFingerprint"),
                "newFingerprint",D.Text(newHead,"contentFingerprint"),"previousRevisionNumber",D.Int(oldHead,"revisionNumber"),
                "newRevisionNumber",D.Int(newHead,"revisionNumber"),"previousKnowledgeSequence",sequence,"newKnowledgeSequence",nextSequence,
                "identicalContentKnowledgeSequence",D.Int(noChange,"knowledgeSequence"),"identicalContentEvent",D.Get(noChange,"eventRef"),
                "previousRecordSha256",oldHash);
        });
        Map compatibility=null;
        Case("B3-80",()=>{
            Check(D.Int(Revision(initialId),"schemaVersion")==3&&D.Json(Revision(initialId))==D.Json(Head(original))&&
                KnowledgeSource.KnowledgeFileHash(initialPath)==initialHash,"The historical initial revision changed while reading.");
            if(priorProject!=null)compatibility=new HypothesisRevisionRegression(priorProject).UpgradeLegacy();
        });
        var scoped=Revise(View(stableId),"Invalid requested scope.");scoped["scope"]="b";
        Failed("reference.cross_project",()=>Write("hypothesis.revise",scoped));
        Failed("reference.cross_project",()=>Revision(initialId,"b"));
        extras.Add("query_and_write_scope");
        var draft=Revise(View(stableId),"A public caller cannot modify a durable hypothesis.");
        draft["rationale"]="Unauthorized request.";
        Failed("hypothesis.unauthorized",()=>Write("hypothesis.revise",draft,false));
        Failed("knowledge.version_required",()=>Call("hypothesis.revise",draft,Snapshot(),null,true,false));
        draft["verdict"]="provisionally_supported";
        Failed("knowledge.schema",()=>Write("hypothesis.revise",draft));
        extras.Add("core_authorization_and_no_verdict_field");
        return D.Obj("cases",cases,"extraChecks",extras.ToArray(),"hypothesisId",stableId,"initialRevisionId",initialId,
            "finalRevision",Head(View(stableId)),"stagedUnpublishedRevisionCount",stagedRevisionCount,"previousReleaseFixture",compatibility,
            "reasonContentContract",reasonContract,"modelCalls",0);
    }
    internal static void Main(string[] args){
        try{File.WriteAllText(args[1],D.Json(new HypothesisRevisionRegression(args[0]).Run(args.Length>2?args[2]:null))+"\n");}
        catch(Exception ex){Console.Error.WriteLine(ex);Environment.ExitCode=1;}
    }
}
}
