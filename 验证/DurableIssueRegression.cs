using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed class DurableIssueRegression {
    const string Scope="fixture";
    readonly string root,package;
    readonly Map results=D.Obj();
    string publicExample,originalEvidence,latestEvidence;
    Map originalIssue,replacement;

    DurableIssueRegression(string root,string package){this.root=root;this.package=package;}
    static void Check(bool correct,string message){if(!correct)throw new Exception(message);}
    static void Failed(string code,Action action){
        try{action();}
        catch(KnowledgeError error){Check(error.Code==code,"Expected "+code+" but received "+error.Code+": "+error.Message);return;}
        throw new Exception("Expected rejection "+code);
    }
    static Map Ref(string kind,string id){return D.Obj("kind",kind,"id",id);}
    Map Call(string op,Map args,Map basis=null,string key=null,bool trusted=false){
        var request=D.Obj("protocolVersion",1,"operation",op,"arguments",args,"audit",
            D.Obj("runId","nrts.issue_core","toolInvocationId",Guid.NewGuid().ToString("N"),"toolVersion","knowledge/1",
                "toolRegistryVersion","knowledge/1","toolSchemaHash",KnowledgeContract.Fingerprint));
        if(basis!=null){
            request["expectedKnowledgeSequence"]=D.Get(basis,"knowledgeSequence");
            request["expectedProjectRevision"]=D.Get(basis,"projectRevision");
            request["idempotencyKey"]=key??Guid.NewGuid().ToString("N");
        }
        var reply=trusted?Project.ExecuteIssueMaintenance(root,request):Project.ExecuteKnowledge(root,request);
        if(!D.Flag(reply,"ok"))throw new KnowledgeError(D.Text(reply,"code"),D.Text(reply,"message"),D.Text(D.MapAt(reply,"details"),"field"));
        return D.MapAt(reply,"result");
    }
    Map Read(string op,Map args){return D.MapAt(Call(op,args),"value");}
    Map Snapshot(){return Call("project.snapshot",D.Obj());}
    Map Write(string op,Map args,bool trusted=true){return D.MapAt(Call(op,args,Snapshot(),null,trusted),"value");}
    Map GetIssue(string id){return Read("issue.get",D.Obj("id",id));}
    static string Id(Map issue){return D.Text(issue,"issueId");}
    static string Status(Map issue){return D.Text(issue,"status");}
    static long Seq(Map issue){return D.Int(issue,"issueSequence");}
    static Map NewIssue(string type,Map source,string subject="a",Map[] affected=null){
        return D.Obj("issueType",type,"scope",D.Obj("projectScope",Scope),"subjectRefs",new[]{Ref("project_object",subject)},
            "affectedRecordRefs",affected??new Map[0],"trigger",D.Obj("sourceKind","core","sourceRef",source),"reason","Observe an exact fixture problem.");
    }
    Map TransitionArgs(Map issue,string target){
        return D.Obj("issueId",Id(issue),"scope",Scope,"expectedIssueSequence",Seq(issue),"fromStatus",Status(issue),
            "toStatus",target,"reason","Controlled fixture transition.");
    }
    Map Transition(Map issue,string to){return Write("issue.request_transition",TransitionArgs(issue,to));}
    Map Ready(Map issue){return Transition(Transition(Transition(issue,"triaged"),"investigating"),"ready_to_validate");}
    string RegisterText(string doc,int line){
        var read=Write("evidence.read",D.Obj("sourceKind","text_span","scope",Scope,"artifactId",doc,
            "locator",D.Obj("projectionVersion","nrts-source/2","start",line,"end",line)),false);
        var result=Write("evidence.register",D.Obj("sourceKind","text_span","scope",Scope,"sourceRef",D.Get(read,"sourceRef"),
            "locator",D.Get(read,"locator"),"contentHash",D.Get(read,"contentHash"),"readEventRef",D.Get(read,"readEventId")),false);
        return D.Text(result,"evidenceId");
    }
    Map SupportedNativeProof(){
        string checksum=KnowledgeSource.KnowledgeFileHash(Path.Combine(root,"fixture.epro2"));
        var facts=Read("facts.query",D.Obj("documentId","doc-native","sha256",checksum,"predicate","padOnNet","limit",128));
        string snap=D.Text(facts,"artifactSnapshotId"),pack=D.Text(facts,"fingerprint");
        var pads=D.Maps(facts,"items").GroupBy(x=>D.Text(x,"nativeMemberRef")+":"+D.Text(x,"objectRef"))
            .Select(g=>g.GroupBy(f=>D.Text(f,"subjectRef")).Select(x=>x.First()).ToArray()).First(g=>g.Length>=2).Take(2).ToArray();
        var links=pads.Select(f=>{
            var e=Write("evidence.register",D.Obj("sourceKind","native_fact","scope",Scope,
                "sourceRef",D.Obj("artifactId","doc-native","snapshotId",snap,"sha256",checksum),
                "locator",D.Obj("factPackageFingerprint",pack,"factId",D.Text(f,"factId"))),false);
            return D.Obj("evidenceId",D.Text(e,"evidenceId"),"role","supports","obligation","scoped_pad_memberships");
        }).ToArray();
        var ends=pads.Select(f=>D.Obj("kind","native_entity","id",D.Text(f,"subjectRef"),"snapshotId",snap)).ToArray();
        var scope=D.Obj("projectScope",Scope,"engineeringStage","designed","designSnapshotRefs",
            new[]{D.Obj("kind","source_snapshot","id",snap,"artifactId","doc-native")},
            "configuration",D.Obj("state","unknown"),"conditions",new object[0]);
        var claim=Write("claim.propose",D.Obj("statement",D.Obj("subject",ends[0],"object",ends[1],
            "predicate",D.Obj("id","connectivity.same_net","version",1),"qualifiers",D.Obj()),"scope",scope,"evidenceLinks",links),false);
        string revision=D.Text(D.MapAt(claim,"head"),"claimRevisionId");
        var assessment=Write("claim.assess",D.Obj("claimRevisionId",revision,"assessmentMethod","deterministic_rule","policyId","nrts-claim/2"),false);
        Check(D.Text(assessment,"verdict")=="supported","The real Core could not independently confirm its native same-net fixture.");
        return assessment;
    }
    void Case(string key,Action action){action();results[key]="PASS";}
    Map Run(){
        var types=D.Maps(Read("issue.types.list",D.Obj()),"items").ToArray();
        Check(types.Length==14&&types.Select(t=>D.Text(t,"id")).Distinct().Count()==14&&types.Any(t=>!D.Flag(t,"blocksAffectedCandidates")),"Issue policies not registered distinctly.");
        originalEvidence=RegisterText("doc-1",1);
        Case("B3-01",()=>{
            string originalHash=KnowledgeSource.KnowledgeFileHash(Path.Combine(Path.GetDirectoryName(package),"legacy-archive.json"));
            var args=(Map)NativeFactJson.Read(File.ReadAllBytes(package));
            Check(originalHash==D.Text(args,"archiveSha256"),"Adapter did not bind the archive bytes.");
            var issue=Write("issue.legacy.import",args);
            Check(Status(issue)=="open"&&Seq(issue)==1,"Historical diagnostic status promoted into durable issue.");
            publicExample=Id(issue);
            var observed=Write("issue.legacy.import",args);
            Check(Id(observed)==Id(issue)&&Seq(observed)==2,"A repeated occurrence did not produce the expected single observation.");
            var before=Snapshot();
            var same=Write("issue.legacy.import",args);
            Check(Seq(same)==2&&D.Int(Snapshot(),"knowledgeSequence")==D.Int(before,"knowledgeSequence"),"Equivalent observation grew the event log.");
            var history=D.Maps(same,"stateHistory").ToArray();
            Check(D.Text(history[1],"eventType")=="observed"&&D.Text(history[1],"actorType")=="core","Issue observation lacks Core provenance.");
            var detail=D.MapAt(D.MapAt(same,"trigger"),"detailsRef");
            var provenance=Read("issue.legacy.get",D.Obj("scope",Scope,"id",D.Text(detail,"id")));
            Check(D.Text(provenance,"originalStatus")=="resolved"&&D.Text(provenance,"archiveSha256")==originalHash,
                "Legacy status or exact archive digest was lost.");
            Check(KnowledgeSource.KnowledgeFileHash(Path.Combine(Path.GetDirectoryName(package),"legacy-archive.json"))==originalHash,"Legacy archive bytes changed.");
            var alternate=(Map)NativeFactJson.Read(File.ReadAllBytes(Path.Combine(Path.GetDirectoryName(package),"repacked.json")));
            var repacked=Write("issue.legacy.import",alternate);
            Check(Id(repacked)==Id(issue)&&Seq(repacked)==3,"Repacking a legacy archive manufactured a different issue.");
            var observedRef=D.Maps(D.Maps(repacked,"stateHistory").Last(),"recordRefs").Single();
            var observedArchive=Read("issue.legacy.get",D.Obj("scope",Scope,"id",D.Text(observedRef,"id")));
            Check(D.Text(observedArchive,"archiveSha256")==D.Text(alternate,"archiveSha256"),
                "Repacked diagnostic observation did not preserve its own archive backlink.");
            var mereDifference=new Map(args);
            var differentContext=new Map(D.MapAt(args,"diagnostic"));differentContext["code"]="context.distinction";
            mereDifference["diagnostic"]=differentContext;
            Failed("issue.legacy_type_unknown",()=>Write("issue.legacy.import",mereDifference));
        });
        Case("B3-02",()=>{
            var args=NewIssue("source_changed",Ref("evidence",originalEvidence));
            originalIssue=Write("issue.open",args);
            string sourcePath=Path.Combine(root,"design.txt");
            File.AppendAllText(sourcePath,"Second synthetic file snapshot.\n");
            latestEvidence=RegisterText("doc-1",1);
            Check(latestEvidence!=originalEvidence,"Source change did not generate a distinct evidence identity.");
            var next=NewIssue("source_changed",Ref("evidence",latestEvidence));
            next["supersedesIssueId"]=Id(originalIssue);
            replacement=Write("issue.open",next);
            Check(Id(replacement)!=Id(originalIssue)&&D.Text(replacement,"identityFingerprint")==D.Text(originalIssue,"identityFingerprint")&&
                D.Text(replacement,"occurrenceFingerprint")!=D.Text(originalIssue,"occurrenceFingerprint")&&
                D.Text(replacement,"supersedesIssueId")==Id(originalIssue),"Snapshot occurrences were conflated or lost their relation.");
            Check(Status(GetIssue(Id(originalIssue)))=="open","Creating a replacement overwrote the earlier issue.");
        });
        Case("B3-03",()=>{
            var issue=GetIssue(publicExample);
            Failed("issue.transition_invalid",()=>Transition(issue,"resolved"));
            Failed("issue.transition_invalid",()=>Transition(issue,"investigating"));
            Failed("issue.type_unknown",()=>Write("issue.open",NewIssue("not_registered",Ref("project_object","a"))));
            Check(Status(GetIssue(publicExample))=="open"&&Seq(GetIssue(publicExample))==Seq(issue),"Rejected transition mutated history.");
        });
        Case("B3-04",()=>{
            var issue=GetIssue(publicExample);
            Failed("issue.unauthorized",()=>Write("issue.request_transition",TransitionArgs(issue,"resolved"),false));
            Failed("issue.unauthorized",()=>Write("issue.open",NewIssue("evidence_missing",Ref("project_object","a")),false));
            Failed("issue.sequence_required",()=>Write("issue.transition",D.Obj("issueId",Id(issue),"from","open","to","triaged","reason","Pretend legacy."),false));
            var spoof=TransitionArgs(issue,"triaged");spoof["actorType"]="human";
            Failed("knowledge.schema",()=>Write("issue.request_transition",spoof));
        });
        Case("B3-05",()=>{
            var assessment=SupportedNativeProof();
            var affected=new[]{Ref("claim_revision",D.Text(assessment,"claimRevisionId"))};
            var issue=Ready(Write("issue.open",NewIssue("evidence_missing",Ref("project_object","a"),affected:affected)));
            Failed("issue.resolution_required",()=>Transition(issue,"resolved"));
            var invalid=TransitionArgs(issue,"resolved");invalid["resolutionRefs"]=new[]{Ref("evidence",latestEvidence)};
            Failed("issue.resolution_unverified",()=>Write("issue.request_transition",invalid));
            var resolved=TransitionArgs(issue,"resolved");resolved["resolutionRefs"]=new[]{Ref("claim_assessment",D.Text(assessment,"assessmentId"))};
            var result=Write("issue.request_transition",resolved);
            Check(Status(result)=="resolved"&&Seq(result)==5,"Current deterministic evidence did not authorize resolution.");
            var settled=D.Maps(result,"stateHistory").Last();
            Check(D.Maps(settled,"resolutionRefs").Any(r=>D.Text(r,"id")==D.Text(assessment,"assessmentId")),"Resolution lost its exact reference.");
        });
        Case("B3-06",()=>{
            var issue=Ready(Write("issue.open",NewIssue("evidence_mismatch",Ref("evidence",latestEvidence))));
            var closed=Transition(issue,"unresolved");
            var reopened=D.Obj("issueId",Id(closed),"scope",Scope,"expectedIssueSequence",Seq(closed),"reason","New source reading.",
                "evidenceRefs",new[]{Ref("evidence",latestEvidence)});
            Failed("issue.new_input_required",()=>Write("issue.reopen",reopened));
            string evidence=RegisterText("doc-2",1);
            reopened["evidenceRefs"]=new[]{Ref("evidence",evidence)};
            var current=Write("issue.reopen",reopened);
            Check(Status(current)=="triaged"&&Seq(current)==6&&D.Text(D.Maps(current,"stateHistory").Last(),"eventType")=="reopened",
                "New verified evidence did not reopen the unresolved issue.");
            var claim=Write("claim.propose",D.Obj("statement",D.Obj("subject",Ref("project_object","a"),"object",Ref("project_object","b"),
                "predicate",D.Obj("id","identity.same_entity","version",1),"qualifiers",D.Obj()),
                "scope",D.Obj("projectScope",Scope,"engineeringStage","designed","designSnapshotRefs",new object[0],
                    "configuration",D.Obj("state","unknown"),"conditions",new object[0])),false);
            string head=D.Text(D.MapAt(claim,"head"),"claimRevisionId"),cid=D.Text(D.MapAt(claim,"claim"),"claimId");
            var versionedIssue=Transition(Ready(Write("issue.open",NewIssue("identity_ambiguity",Ref("project_object","b"),"b",
                new[]{Ref("claim_revision",head)}))),"unresolved");
            var reopenWithRevision=D.Obj("issueId",Id(versionedIssue),"scope",Scope,"expectedIssueSequence",Seq(versionedIssue),
                "reason","A new claim revision requires investigation.","recordRefs",new[]{Ref("claim_revision",head)});
            Failed("issue.new_input_required",()=>Write("issue.reopen",reopenWithRevision));
            var next=Write("claim.revise",D.Obj("claimId",cid,"expectedHeadRevisionId",head,"evidenceLinks",new object[0],
                "premiseClaimRevisionRefs",new object[0],"rationale","A more precise interpretation.","changeReason","New synthetic input"),false);
            reopenWithRevision["recordRefs"]=new[]{Ref("claim_revision",D.Text(next,"claimRevisionId"))};
            Check(Status(Write("issue.reopen",reopenWithRevision))=="triaged","A new exact revision could not reopen an unresolved issue.");
        });
        Case("B3-07",()=>{
            Failed("issue.supersedes_required",()=>Transition(originalIssue,"superseded"));
            var invalid=TransitionArgs(originalIssue,"superseded");invalid["supersedingIssueId"]=publicExample;
            Failed("issue.supersedes_invalid",()=>Write("issue.request_transition",invalid));
            var args=TransitionArgs(originalIssue,"superseded");args["supersedingIssueId"]=Id(replacement);
            var done=Write("issue.request_transition",args);
            Check(Status(done)=="superseded"&&D.Maps(D.Maps(done,"stateHistory").Last(),"resolutionRefs").Any(r=>D.Text(r,"id")==Id(replacement)),
                "Supersession did not preserve its exact successor link.");
        });
        var caseIssue=Write("issue.open",NewIssue("test_failure",Ref("project_object","b"),"b"));
        var stale=TransitionArgs(caseIssue,"triaged");
        var original=Snapshot();
        Func<string> compete=()=>{
            try{Call("issue.request_transition",stale,original,null,true);return "won";}
            catch(KnowledgeError error){return error.Code;}
        };
        var entrants=new[]{Task.Run(compete),Task.Run(compete)};
        Task.WaitAll(entrants);
        Check(entrants.Select(t=>t.Result).OrderBy(s=>s).SequenceEqual(new[]{"knowledge.version_conflict","won"}),"Concurrent writers were not serialized.");
        Failed("issue.sequence_conflict",()=>Write("issue.request_transition",stale));
        var input=NewIssue("review_dispute",Ref("project_object","a"));
        var previous=Snapshot();
        var issued=Call("issue.open",input,previous,"issue-key",true);
        Check(D.Json(issued)==D.Json(Call("issue.open",input,previous,"issue-key",true)),"Exact idempotent request did not replay original receipt.");
        var different=new Map(input);different["reason"]="Changed same-key request.";
        Failed("knowledge.idempotency_conflict",()=>Call("issue.open",different,previous,"issue-key",true));
        var expected=GetIssue(publicExample);
        var link=D.Obj("issueId",publicExample,"scope",Scope,"expectedIssueSequence",Seq(expected),"reason","Preserve the observed source.",
            "recordRefs",new[]{Ref("evidence",latestEvidence)});
        var linked=Write("issue.link_record",link);
        Check(D.Maps(linked,"linkedRecordRefs").Count()==1&&Seq(linked)==Seq(expected)+1,"Typed record link was not projected.");
        link["expectedIssueSequence"]=Seq(linked);
        Check(Seq(Write("issue.link_record",link))==Seq(linked),"Equal record link advanced the issue sequence.");
        var denied=NewIssue("evidence_missing",Ref("project_object","a"));denied["scope"]=D.Obj("projectScope","b");
        Failed("reference.cross_project",()=>Write("issue.open",denied));
        var wrong=NewIssue("test_failure",Ref("evidence",D.Hash("absent")));
        Failed("reference.not_found",()=>Write("issue.open",wrong));
        return D.Obj("cases",results,"publicIssueId",publicExample,"qualifiedProof","supported",
            "extraChecks",new[]{"issue_sequence_cas","workspace_gate_race","exact_idempotency_replay","durable_link","scope_isolation","unknown_reference"});
    }
    internal static void Main(string[] args){
        try{
            var results=new DurableIssueRegression(args[0],args[1]).Run();
            File.WriteAllText(args[2],D.Json(results)+"\n");
        }catch(Exception ex){Console.Error.WriteLine(ex);Environment.ExitCode=1;}
    }
}
}
