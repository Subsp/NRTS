using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed class HypothesisIdentityRegression {
    const string Scope="fixture";
    readonly string root;
    readonly Map cases=D.Obj();
    readonly List<string> extras=new List<string>();
    Map primary,parent,second;
    string occurrenceEvidence;
    int orphanFiles;

    HypothesisIdentityRegression(string root){this.root=root;}
    static void Check(bool ok,string description){if(!ok)throw new Exception(description);}
    static void Failed(string code,Action action){
        try{action();}
        catch(KnowledgeError ex){Check(ex.Code==code,"Expected "+code+" but received "+ex.Code+": "+ex.Message);return;}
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
        var response=trusted?Project.ExecuteIssueMaintenance(root,request):Project.ExecuteKnowledge(root,request);
        if(!D.Flag(response,"ok"))throw new KnowledgeError(D.Text(response,"code"),D.Text(response,"message"),D.Text(D.MapAt(response,"details"),"field"));
        return D.MapAt(response,"result");
    }
    Map Snapshot(){return Call("project.snapshot",D.Obj());}
    Map Read(string op,Map args){return D.MapAt(Call(op,args),"value");}
    Map Write(string op,Map args,bool core=true){return D.MapAt(Call(op,args,Snapshot(),null,core),"value");}
    static string IssueId(Map i){return D.Text(i,"issueId");}
    static string Occurrence(Map i){return D.Text(i,"occurrenceFingerprint");}
    static string HypothesisId(Map h){return D.Text(D.MapAt(h,"hypothesis"),"hypothesisId");}
    Map GetIssue(Map i){return Read("issue.get",D.Obj("id",IssueId(i)));}
    Map GetHypothesis(Map h){return Read("hypothesis.get",D.Obj("id",HypothesisId(h),"scope",Scope));}
    Map List(Map i){return Read("hypothesis.list",D.Obj("id",IssueId(i),"scope",Scope,"issueOccurrenceFingerprint",Occurrence(i)));}
    static Map Engineering(string stage="designed",Map[] bindings=null){
        return D.Obj("projectScope",Scope,"engineeringStage",stage,"designSnapshotRefs",bindings??new Map[0],
            "configuration",D.Obj("state","unknown"),"conditions",new Map[0]);
    }
    Map Open(string type,Map anchor,string previous=null,Map scope=null){
        var boundary=D.Obj("projectScope",Scope);
        if(scope!=null)boundary.Add("engineeringScope",scope);
        var input=D.Obj("issueType",type,"scope",boundary,"subjectRefs",new[]{Ref("project_object","a")},
            "affectedRecordRefs",new Map[0],"trigger",D.Obj("sourceKind","core","sourceRef",anchor),"reason","Synthetic issue for controlled identity checks.");
        if(previous!=null)input.Add("supersedesIssueId",previous);
        return Write("issue.open",input);
    }
    string Capture(){
        var read=Write("evidence.read",D.Obj("sourceKind","text_span","scope",Scope,"artifactId","doc-1",
            "locator",D.Obj("projectionVersion","nrts-source/2","start",1,"end",1)),false);
        var result=Write("evidence.register",D.Obj("scope",Scope,"sourceKind","text_span","sourceRef",D.Get(read,"sourceRef"),
            "locator",D.Get(read,"locator"),"contentHash",D.Text(read,"contentHash"),"readEventRef",D.Text(read,"readEventId")),false);
        return D.Text(result,"evidenceId");
    }
    static Map Proposition(string predicate,string subject="a",string obj="b",Map scope=null){
        return D.Obj("subjectRef",Ref("project_object",subject),"predicate",D.Obj("id",predicate,"version",1),
            "objectRef",Ref("project_object",obj),"qualifiers",D.Obj(),"scope",scope??Engineering());
    }
    Map Proposal(Map issue,Map proposition,string kind="identity_mapping"){
        var live=GetIssue(issue);
        return D.Obj("issueId",IssueId(live),"issueOccurrenceFingerprint",Occurrence(live),"expectedIssueSequence",D.Int(live,"issueSequence"),
            "hypothesisKind",kind,"hypothesisKindVersion",1,"proposition",proposition,"rationale","Initial bounded synthetic explanation.",
            "expectedObservations",new[]{"An exact project mapping is recorded."},
            "falsificationCriteria",new[]{"An authoritative mapping contradicts the proposed relation."},
            "changeReason","Open a proposed explanation for testing.");
    }
    void Case(string id,Action check){check();cases[id]="PASS";}

    void NativeCheck(){
        string checksum=KnowledgeSource.KnowledgeFileHash(Path.Combine(root,"fixture.epro2"));
        var facts=Read("facts.query",D.Obj("documentId","doc-native","sha256",checksum,"predicate","nativeMemberParent","limit",128));
        var fact=D.Maps(facts,"items").First();
        string snapshot=D.Text(facts,"artifactSnapshotId");
        var sourceRef=D.Obj("artifactId","doc-native","snapshotId",snapshot,"sha256",checksum);
        var ev=Write("evidence.register",D.Obj("scope",Scope,"sourceKind","native_fact","sourceRef",sourceRef,
            "locator",D.Obj("factPackageFingerprint",D.Text(facts,"fingerprint"),"factId",D.Text(fact,"factId"))),false);
        var scope=Engineering(bindings:new[]{D.Obj("kind","source_snapshot","id",snapshot,"artifactId","doc-native")});
        var issue=Open("native_structure_ambiguity",Ref("evidence",D.Text(ev,"evidenceId")),scope:scope);
        var subject=D.Obj("kind","native_entity","id",D.Text(fact,"subjectRef"),"snapshotId",snapshot);
        var obj=D.Obj("kind","native_entity","id",D.Text(fact,"objectRef"),"snapshotId",snapshot);
        var statement=D.Obj("subjectRef",subject,"predicate",D.Obj("id","structure.parent","version",1),"objectRef",obj,"qualifiers",D.Obj(),"scope",scope);
        var accepted=Write("hypothesis.propose",Proposal(issue,statement,"parent_membership"));
        Check(D.Text(accepted,"lifecycle")=="proposed"&&D.Int(List(issue),"total")==1,"Exact native parent reference did not produce a hypothesis.");
        var forged=new Map(statement);forged["subjectRef"]=D.Obj("kind","native_entity","id",D.Hash("absent member"),"snapshotId",snapshot);
        Failed("reference.not_found",()=>Write("hypothesis.propose",Proposal(issue,forged,"parent_membership")));
        extras.Add("native_snapshot_endpoints");
    }
    void ExactPremiseCheck(){
        var spec=Proposition("identity.same_entity");
        var claim=Write("claim.propose",D.Obj("statement",D.Obj("subject",D.Get(spec,"subjectRef"),"predicate",D.Get(spec,"predicate"),
            "object",D.Get(spec,"objectRef"),"qualifiers",D.Obj()),"scope",D.Get(spec,"scope")),false);
        var revision=D.MapAt(claim,"head");
        string revisionId=D.Text(revision,"claimRevisionId");
        var args=Proposal(parent,Proposition("identity.same_entity",scope:Engineering("configured")));
        args["premiseClaimRevisionRefs"]=new[]{Ref("claim_revision",revisionId)};
        Failed("scope.invalid",()=>Write("hypothesis.propose",args));
        var valid=Proposal(parent,Proposition("identity.same_entity",subject:"a",obj:"a"));
        valid["premiseClaimRevisionRefs"]=new[]{Ref("claim_revision",revisionId)};
        var result=Write("hypothesis.propose",valid);
        var pin=D.Maps(D.MapAt(result,"head"),"premiseClaimRevisionRefs").Single();
        Check(D.Text(pin,"id")==revisionId&&D.Text(pin,"fingerprint")==D.Hash(revision),"Exact premise revision was not pinned.");
        extras.Add("scoped_premise_fingerprint");
    }
    void RollbackCheck(){
        string store=Path.Combine(root,".nrts","knowledge","v1");
        var issue=Open("identity_ambiguity",Ref("project_object","fixture"));
        var args=Proposal(issue,Proposition("identity.distinct_project_records"));
        var eventsArea=new DirectoryInfo(Path.Combine(store,"records","issue-events"));
        var staged=new HashSet<string>(Directory.GetFiles(Path.Combine(store,"records","hypotheses"),"*.json"),StringComparer.OrdinalIgnoreCase);
        int eventCount=Directory.GetFiles(eventsArea.FullName,"*.json").Length;
        var baseline=Snapshot();
        string collision=null;
        try{
            KnowledgeStoreFaultFixture.OnRecordWrite=(stagedRecord,destination)=>{
                if(D.Text(stagedRecord,"type")!="IssueEvent")return;
                string target=Path.GetFullPath(destination);
                Check(String.Equals(Path.GetDirectoryName(target),eventsArea.FullName,StringComparison.OrdinalIgnoreCase),
                    "Fault injection must stay within the disposable issue events directory.");
                using(var obstacle=new FileStream(target,FileMode.CreateNew,FileAccess.Write,FileShare.None)){}
                collision=target;
            };
            Failed("knowledge.io",()=>Call("hypothesis.propose",args,baseline,"hypothesis-rollback",true));
        }finally{
            KnowledgeStoreFaultFixture.OnRecordWrite=null;
            if(collision!=null)File.Delete(collision);
        }
        var orphans=Directory.GetFiles(Path.Combine(store,"records","hypotheses"),"*.json").Where(f=>!staged.Contains(f)).ToArray();
        orphanFiles=orphans.Length;
        Check(collision!=null&&orphanFiles==1&&Directory.GetFiles(eventsArea.FullName,"*.json").Length==eventCount,
            "The failure did not occur at the issue-event write after staging the hypothesis.");
        var record=(Map)NativeFactJson.Read(File.ReadAllBytes(orphans.Single()));
        string id=D.Text(record,"id");
        Check(D.Int(Snapshot(),"knowledgeSequence")==D.Int(baseline,"knowledgeSequence")&&D.Int(List(issue),"total")==0&&
            D.Int(GetIssue(issue),"issueSequence")==D.Int(issue,"issueSequence"),"Issue attach failure was partially published.");
        Failed("reference.not_found",()=>Read("hypothesis.get",D.Obj("id",id,"scope",Scope)));
        var retried=D.MapAt(Call("hypothesis.propose",args,baseline,"hypothesis-rollback",true),"value");
        Check(HypothesisId(retried)==id&&D.Int(List(issue),"total")==1&&
            D.Int(GetIssue(issue),"issueSequence")==D.Int(issue,"issueSequence")+1,
            "The unpublished failure prevented a clean one-transaction retry.");
    }
    Map Run(){
        var registry=Read("hypothesis.types.list",D.Obj());
        Check(D.Maps(registry,"items").Count()==9&&D.Maps(registry,"localPredicates").Count()==4,
            "The versioned registry is incomplete.");
        occurrenceEvidence=Capture();
        parent=Open("identity_ambiguity",Ref("evidence",occurrenceEvidence));
        Case("B3-08",()=>{
            var basis=Snapshot();
            var receipt=Call("hypothesis.propose",Proposal(parent,Proposition("identity.same_entity")),basis,null,true);
            primary=D.MapAt(receipt,"value");
            var kinds=D.Maps(receipt,"recordRefs").Select(r=>D.Text(r,"kind")).ToArray();
            Check(kinds.SequenceEqual(new[]{"Hypothesis","HypothesisRevision","HypothesisEvent","IssueEvent"})&&
                D.Int(receipt,"knowledgeSequence")==D.Int(basis,"knowledgeSequence")+1,"Issue linkage was not one knowledge transaction.");
            second=Write("hypothesis.propose",Proposal(parent,Proposition("identity.distinct_project_records")));
            var items=D.Maps(List(parent),"items").ToArray();
            var attached=D.Maps(GetIssue(parent),"linkedHypothesisRefs").Select(r=>D.Text(r,"id")).ToArray();
            Check(items.Length==2&&items.All(h=>D.Text(h,"lifecycle")=="proposed")&&
                attached.OrderBy(x=>x).SequenceEqual(new[]{HypothesisId(primary),HypothesisId(second)}.OrderBy(x=>x))&&
                StatusUnchanged(parent),"Competing explanations did not coexist or modified issue lifecycle.");
        });
        Case("B3-10",()=>{
            var changed=Write("hypothesis.propose",Proposal(parent,Proposition("identity.same_entity","a","a")));
            var newScope=Write("hypothesis.propose",Proposal(parent,Proposition("identity.same_entity",scope:Engineering("specified"))));
            Check(new[]{HypothesisId(primary),HypothesisId(changed),HypothesisId(newScope)}.Distinct().Count()==3,
                "Different object or engineering scope overwrote a hypothesis.");
            var duplicate=Proposal(parent,Proposition("identity.same_entity","b","a"));
            duplicate["rationale"]="Reworded rationale must not overwrite the revision.";
            D.MapAt(duplicate,"proposition")["literalValue"]=null;
            long before=D.Int(GetIssue(parent),"issueSequence");
            var reused=Write("hypothesis.propose",duplicate);
            Check(HypothesisId(reused)==HypothesisId(primary)&&D.Json(D.Get(reused,"head"))==D.Json(D.Get(primary,"head"))&&
                D.Int(GetIssue(parent),"issueSequence")==before,"Equivalent proposition created another hypothesis or revision.");
        });
        Map successor=null;
        Case("B3-35",()=>{
            File.AppendAllText(Path.Combine(root,"design.txt"),"Next synthetic source snapshot.\n");
            successor=Open("identity_ambiguity",Ref("evidence",Capture()),IssueId(parent));
            var wrong=Proposal(successor,Proposition("identity.same_entity"));
            wrong["issueOccurrenceFingerprint"]=Occurrence(parent);
            Failed("hypothesis.occurrence_mismatch",()=>Write("hypothesis.propose",wrong));
            Failed("hypothesis.occurrence_mismatch",()=>Read("hypothesis.get",
                D.Obj("scope",Scope,"id",HypothesisId(primary),"issueOccurrenceFingerprint",Occurrence(successor))));
        });
        Case("B3-36",()=>{
            Check(D.Int(List(successor),"total")==0,"Old issue hypotheses were imported into a replacement automatically.");
            var result=Write("hypothesis.propose",Proposal(successor,Proposition("identity.same_entity")));
            Check(HypothesisId(result)!=HypothesisId(primary)&&
                D.Text(D.MapAt(result,"hypothesis"),"issueOccurrenceFingerprint")==Occurrence(successor),"Issue occurrence was not included in hypothesis identity.");
            Write("issue.request_transition",D.Obj("issueId",IssueId(parent),"scope",Scope,"expectedIssueSequence",D.Int(GetIssue(parent),"issueSequence"),
                "fromStatus","open","toStatus","superseded","supersedingIssueId",IssueId(successor),"reason","New snapshot."));
            var historical=GetHypothesis(primary);
            Check(D.Text(historical,"issueOccurrenceValidity")=="historical"&&D.Text(historical,"lifecycle")=="proposed"&&
                D.Int(List(successor),"total")==1,"Historical hypothesis was rewritten or reattached.");
            Failed("hypothesis.issue_closed",()=>Write("hypothesis.propose",Proposal(parent,Proposition("identity.distinct_project_records","b","b"))));
        });
        Case("B3-43",()=>{
            var args=Proposal(successor,Proposition("identity.same_entity","a","a"));
            args["competitionGroupId"]="unregistered-exclusion";
            Failed("hypothesis.competition_rule_required",()=>Write("hypothesis.propose",args));
        });
        Case("B3-45",RollbackCheck);
        Case("B3-47",()=>{
            var args=Proposal(successor,Proposition("identity.distinct_project_records"));
            var basis=Snapshot();
            var result=Call("hypothesis.propose",args,basis,"hypothesis-repeat",true);
            Check(D.Json(result)==D.Json(Call("hypothesis.propose",args,basis,"hypothesis-repeat",true)),"Committed hypothesis receipt could not be replayed.");
            var different=new Map(args);different["changeReason"]="Different semantic request under the same key.";
            Failed("knowledge.idempotency_conflict",()=>Call("hypothesis.propose",different,basis,"hypothesis-repeat",true));
        });
        Case("B3-50",()=>{
            var unknown=Proposal(successor,Proposition("identity.same_entity"),"unknown_kind");
            Failed("hypothesis.kind_unknown",()=>Write("hypothesis.propose",unknown));
            var wrongVersion=Proposal(successor,Proposition("identity.same_entity"));wrongVersion["hypothesisKindVersion"]=2;
            Failed("hypothesis.kind_unknown",()=>Write("hypothesis.propose",wrongVersion));
            Failed("hypothesis.predicate_unregistered",()=>Write("hypothesis.propose",Proposal(successor,Proposition("identity.unknown"))));
            var fake=Proposal(successor,Proposition("identity.same_entity"));fake["evaluationPolicyId"]="custom_policy";
            Failed("knowledge.schema",()=>Write("hypothesis.propose",fake));
        });
        var stale=Proposal(successor,Proposition("identity.same_entity","b","b"));
        var advance=Proposal(successor,Proposition("identity.same_entity","b","b",Engineering("specified")));
        Write("hypothesis.propose",advance);
        Failed("issue.sequence_conflict",()=>Write("hypothesis.propose",stale));
        extras.Add("issue_sequence_cas");
        var unsupported=Proposal(successor,Proposition("identity.same_entity","a","a"));
        Failed("hypothesis.unauthorized",()=>Write("hypothesis.propose",unsupported,false));
        unsupported["verdict"]="provisionally_supported";
        Failed("knowledge.schema",()=>Write("hypothesis.propose",unsupported));
        Failed("hypothesis.scope_required",()=>Read("hypothesis.list",D.Obj("id",IssueId(successor))));
        Failed("reference.cross_project",()=>Read("hypothesis.get",D.Obj("id",HypothesisId(primary),"scope","b")));
        Failed("hypothesis.lifecycle_contract",()=>Write("hypothesis.update",D.Obj("hypothesisId",HypothesisId(primary),"from","proposed",
            "to","investigating","reason","Legacy update attempt.","supportingEvidence",new string[0],"contradictingEvidence",new string[0]),false));
        var differentIssue=Open("identity_ambiguity",Ref("project_object","b"));
        var literal=Proposition("identity.same_entity");
        literal["literalValue"]=D.Obj("kind","literal","valueType","string","value","Invalid endpoint shape");
        Failed("hypothesis.statement_invalid",()=>Write("hypothesis.propose",Proposal(differentIssue,literal)));
        extras.Add("limited_read_and_write_authority");
        NativeCheck();
        // Premise tests need a live issue even after the first occurrence was superseded.
        parent=successor;
        ExactPremiseCheck();
        return D.Obj("cases",cases,"extraChecks",extras.ToArray(),"publicHypothesisId",HypothesisId(primary),
            "publicIssueId",D.Text(D.MapAt(primary,"hypothesis"),"issueId"),"initialRevision",D.MapAt(primary,"head"),
            "stagedUnpublishedBodyCount",orphanFiles,"modelCalls",0);
    }
    bool StatusUnchanged(Map issue){return D.Text(GetIssue(issue),"status")==D.Text(issue,"status");}
    internal static void Main(string[] args){
        try{File.WriteAllText(args[1],D.Json(new HypothesisIdentityRegression(args[0]).Run())+"\n");}
        catch(Exception ex){Console.Error.WriteLine(ex);Environment.ExitCode=1;}
    }
}
}
