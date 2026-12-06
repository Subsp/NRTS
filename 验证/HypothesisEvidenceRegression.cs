using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed class HypothesisEvidenceRegression {
    readonly string root,scope;
    readonly Map cases=D.Obj();
    Map hypothesis,first, second, textLink, textProof, nativeLink, archiveState, initialV4;

    HypothesisEvidenceRegression(string root,string scope){this.root=root;this.scope=scope;}
    static void Check(bool ok,string message){if(!ok)throw new Exception(message);}
    static void Failed(string expected,Action test){
        try{test();}
        catch(KnowledgeError error){Check(error.Code==expected,expected+" != "+error.Code+": "+error.Message);return;}
        throw new Exception("Expected "+expected);
    }
    void Case(string id,Action test){test();cases.Add(id,"PASS");}
    Map Call(string op,Map args,Map basis=null,string key=null,bool trusted=false){
        var request=D.Obj("protocolVersion",1,"operation",op,"arguments",args,"audit",D.Obj("runId","nrts.issue_core",
            "toolInvocationId",Guid.NewGuid().ToString("N"),"toolVersion","knowledge/1","toolRegistryVersion","knowledge/1","toolSchemaHash",KnowledgeContract.Fingerprint));
        if(basis!=null){
            request["expectedKnowledgeSequence"]=D.Get(basis,"knowledgeSequence");
            request["expectedProjectRevision"]=D.Get(basis,"projectRevision");
            request["idempotencyKey"]=key??Guid.NewGuid().ToString("N");
        }
        var reply=trusted?Project.ExecuteIssueMaintenance(root,request):Project.ExecuteKnowledge(root,request);
        if(!D.Flag(reply,"ok"))throw new KnowledgeError(D.Text(reply,"code"),D.Text(reply,"message"),D.Text(D.MapAt(reply,"details"),"field"));
        return D.MapAt(reply,"result");
    }
    Map Snapshot(){return Call("project.snapshot",D.Obj());}
    Map Read(string op,Map args){return D.MapAt(Call(op,args),"value");}
    Map Write(string op,Map args,bool trusted=false){return D.MapAt(Call(op,args,Snapshot(),null,trusted),"value");}
    static Map Ref(string kind,string id){return D.Obj("kind",kind,"id",id);}
    static Map Pin(string kind,string id,Map record){return D.Obj("kind",kind,"id",id,"fingerprint",D.Hash(record));}
    static Map Head(Map view){return D.MapAt(view,"head");}
    static string RevisionId(Map view){return D.Text(Head(view),"hypothesisRevisionId");}
    static Map Hypothesis(Map view){return D.MapAt(view,"hypothesis");}
    static string HypothesisId(Map view){return D.Text(Hypothesis(view),"hypothesisId");}
    Map View(Map view){return Read("hypothesis.get",D.Obj("id",HypothesisId(view),"scope",D.Text(D.MapAt(D.MapAt(Hypothesis(view),"proposition"),"scope"),"projectScope")));}
    Map ProjectEvidence(Map view,string revisionId=null){
        var query=D.Obj("hypothesisId",HypothesisId(view),"scope",D.Text(D.MapAt(D.MapAt(Hypothesis(view),"proposition"),"scope"),"projectScope"));
        if(revisionId!=null)query.Add("revisionId",revisionId);
        return Read("hypothesis.evidence.list",query);
    }
    Map Issue(Map view){return Read("issue.get",D.Obj("id",D.Text(Hypothesis(view),"issueId")));}
    Map Proposition(Map subject,string predicate,Map target,Map engineering=null){
        var row=D.Obj("subjectRef",subject,"predicate",D.Obj("id",predicate,"version",1),"qualifiers",D.Obj(),
            "scope",engineering??D.Obj("projectScope",scope,"engineeringStage","designed","designSnapshotRefs",new Map[0],
                "configuration",D.Obj("state","unknown"),"conditions",new Map[0]));
        row.Add(D.Text(target,"kind")=="literal"?"literalValue":"objectRef",target);
        return row;
    }
    Map Propose(string issueType,string kind,Map proposition,Map anchor,string reason){
        var engineering=D.MapAt(proposition,"scope");
        var issue=Write("issue.open",D.Obj("issueType",issueType,"scope",D.Obj("projectScope",D.Text(engineering,"projectScope"),"engineeringScope",engineering),
            "subjectRefs",new[]{anchor},"affectedRecordRefs",new Map[0],"trigger",D.Obj("sourceKind","core","sourceRef",anchor),"reason",reason),true);
        return Write("hypothesis.propose",D.Obj("issueId",D.Text(issue,"issueId"),"issueOccurrenceFingerprint",D.Text(issue,"occurrenceFingerprint"),
            "expectedIssueSequence",D.Int(issue,"issueSequence"),"hypothesisKind",kind,"hypothesisKindVersion",1,"proposition",proposition,
            "rationale",reason,"expectedObservations",new[]{"Check the exact source scope."},"falsificationCriteria",new[]{"The scope refers to a different member."},
            "changeReason","Open a scoped test hypothesis."),true);
    }
    static Map Revise(Map view,string reason,params Map[] links){
        var h=Hypothesis(view);
        var args=D.Obj("hypothesisId",HypothesisId(view),"issueId",D.Text(h,"issueId"),"issueOccurrenceFingerprint",D.Text(h,"issueOccurrenceFingerprint"),
            "scope",D.Text(D.MapAt(D.MapAt(h,"proposition"),"scope"),"projectScope"),"expectedHeadRevisionId",RevisionId(view),
            "expectedHypothesisSequence",D.Int(view,"hypothesisSequence"),"propositionFingerprint",D.Text(h,"propositionFingerprint"),
            "scopeFingerprint",D.Text(h,"scopeFingerprint"),"changeReason",reason);
        if(links!=null)args["evidenceLinks"]=links;
        return args;
    }
    Map Record(string id){
        return D.MapAt(new KnowledgeStore(root,scope).Find(id),"data");
    }
    Map RegisterText(string document){
        var read=Write("evidence.read",D.Obj("sourceKind","text_span","scope",scope,"artifactId",document,
            "locator",D.Obj("projectionVersion","nrts-source/2","start",1,"end",1)));
        return Write("evidence.register",D.Obj("sourceKind","text_span","scope",scope,"sourceRef",D.Get(read,"sourceRef"),"locator",D.Get(read,"locator"),
            "readEventRef",D.Text(read,"readEventId"),"contentHash",D.Text(read,"contentHash")));
    }
    static Map Link(Map evidence,string usage,Map[] verifications,Map linkScope=null,string note=null){
        var row=D.Obj("evidenceRef",Pin("evidence",D.Text(evidence,"evidenceId"),evidence),"usage",usage,
            "verificationRefs",verifications.Select(v=>Pin("evidence_verification",D.Text(v,"verificationId"),v)).ToArray());
        if(linkScope!=null)row.Add("scopeRef",linkScope);
        if(note!=null)row.Add("note",note);
        return row;
    }
    static Map With(Map original,string field,object value){var copy=new Map(original);copy[field]=value;return copy;}
    static Map[] Links(Map view){return D.Maps(Head(view),"evidenceLinks").ToArray();}
    string[] Events(){return Directory.GetFiles(Path.Combine(root,".nrts","knowledge","v1","events"),"*.json");}
    string[] Revisions(){return Directory.GetFiles(Path.Combine(root,".nrts","knowledge","v1","records","hypothesis-revisions"),"*.json");}
    Map WriteRevision(Map args){return Write("hypothesis.revise",args,true);}
    Map RevisionReceipt(Map args,Map before,string key){return Call("hypothesis.revise",args,before,key,true);}
    void RejectBeforePublication(string error,Map args){
        int events=Events().Length,records=Revisions().Length;long sequence=D.Int(Snapshot(),"knowledgeSequence");
        Failed(error,()=>WriteRevision(args));
        Check(events==Events().Length&&records==Revisions().Length&&sequence==D.Int(Snapshot(),"knowledgeSequence"),"Rejected link touched the store.");
    }
    Map ExactNativeScope(Map pack,Map member){
        return D.Obj("kind","native_design_member","artifactId",D.Text(pack,"documentId"),"snapshotId",D.Text(pack,"artifactSnapshotId"),
            "sha256",D.Text(pack,"sha256"),"nativeFactsFingerprint",D.Text(pack,"fingerprint"),"nativeMemberId",D.Strings(member,"nativeKey")[1],
            "memberKind",D.Text(member,"nativeKind"));
    }
    Map RegisterNative(Map pack,Map fact){
        return Write("evidence.register",D.Obj("scope",scope,"sourceKind","native_fact","sourceRef",
            D.Obj("artifactId",D.Text(pack,"documentId"),"snapshotId",D.Text(pack,"artifactSnapshotId"),"sha256",D.Text(pack,"sha256")),
            "locator",D.Obj("factId",D.Text(fact,"factId"),"factPackageFingerprint",D.Text(pack,"fingerprint"))));
    }
    Map NativePrototype(Map pack,Map entity){
        var engineering=D.Obj("projectScope",scope,"engineeringStage","designed","configuration",D.Obj("state","unknown"),"conditions",new Map[0],
            "designSnapshotRefs",new[]{D.Obj("kind","source_snapshot","id",D.Text(pack,"artifactSnapshotId"),"artifactId",D.Text(pack,"documentId"))});
        return Proposition(D.Obj("kind","native_entity","id",D.Text(entity,"id"),"snapshotId",D.Text(pack,"artifactSnapshotId")),
            "structure.no_declared_parent",D.Obj("kind","literal","valueType","boolean","value",true),engineering);
    }
    void FailedPublication(){
        var before=Snapshot();var live=View(hypothesis);var issue=Issue(live);
        string key="evidence-link-failed-publication",collision=null;
        var args=Revise(live,"Publish scoped evidence after a transient failure.",textLink);
        var records=new HashSet<string>(Revisions());int events=Events().Length;
        try{
            KnowledgeStoreFaultFixture.OnEventWrite=(entry,path)=>{
                if(D.Text(entry,"operation")!="hypothesis.revise")return;
                using(var file=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None)){}
                collision=path;
            };
            Failed("knowledge.io",()=>RevisionReceipt(args,before,key));
        }finally{
            KnowledgeStoreFaultFixture.OnEventWrite=null;
            if(collision!=null)File.Delete(collision);
        }
        var orphan=Revisions().Where(p=>!records.Contains(p)).Single();
        string id=D.Text((Map)NativeFactJson.Read(File.ReadAllBytes(orphan)),"id");
        Failed("reference.not_found",()=>Read("hypothesis.revision.get",D.Obj("id",id,"scope",scope)));
        Check(D.Json(View(hypothesis))==D.Json(live)&&D.Json(Issue(live))==D.Json(issue)&&Events().Length==events&&
            D.Int(Snapshot(),"knowledgeSequence")==D.Int(before,"knowledgeSequence"),"Orphan leaked into the published revision history.");
        var receipt=RevisionReceipt(args,before,key);
        Check(RevisionId(D.MapAt(receipt,"value"))==id&&Events().Length==events+1,"Retry did not publish the exact revision.");
        Failed("knowledge.idempotency_conflict",()=>RevisionReceipt(With(args,"changeReason","Different request."),before,key));
    }
    Map Run(string foreignRoot,string legacyRoot,string legacyId){
        var a=Ref("project_object","a");var b=Ref("project_object","b");
        hypothesis=Propose("identity_ambiguity","identity_mapping",Proposition(a,"identity.same_entity",b),a,"Test exact evidence links.");
        first=RegisterText("doc-1");second=RegisterText("doc-2");
        var text=Record(D.Text(first,"evidenceId"));var other=Record(D.Text(second,"evidenceId"));
        textProof=D.MapAt(first,"verification");var foreignProof=D.MapAt(second,"verification");
        textLink=Link(text,"context",new[]{textProof});
        var source=D.MapAt(text,"sourceRef");var artifact=With(source,"kind","artifact_snapshot");
        string readId=D.Text(D.MapAt(text,"capture"),"readEventRef");
        var readScope=D.Obj("kind","read_event_scope","readEventRef",D.Obj("readEventId",readId,"fingerprint",D.Hash(Record(readId))));
        string reason="Normalize one stable set.";
        Map vector=null;
        Case("B3-61",()=>{
            RejectBeforePublication("knowledge.schema",Revise(hypothesis,reason,With(textLink,"usage","proves")));
            var state=WriteRevision(Revise(hypothesis,reason,new[]{"supports","contradicts","context","qualifies"}.Select(u=>With(textLink,"usage",u)).ToArray()));
            Check(Links(state).Select(r=>D.Text(r,"usage")).OrderBy(x=>x).SequenceEqual(new[]{"context","contradicts","qualifies","supports"}),"Wrong usage set.");
        });
        Case("B3-62",()=>{
            var another=Write("evidence.verify",D.Obj("id",D.Text(text,"evidenceId")));
            Check(D.Text(another,"verificationId")!=D.Text(textProof,"verificationId"),"Missing a second verification.");
            var full=Link(text,"context",new[]{textProof,another,textProof});
            var shortLink=Link(text,"supports",new[]{textProof});
            var state=WriteRevision(Revise(View(hypothesis),reason,full,shortLink,full,textLink));
            Check(Links(state).Length==3&&Links(state).Max(x=>D.Maps(x,"verificationRefs").Count())==2,"Duplicate or differing verification sets handled incorrectly.");
            var reordered=Link(text,"context",new[]{another,textProof});
            var basis=Snapshot();var noop=RevisionReceipt(Revise(state,reason,shortLink,textLink,reordered),basis,"normalized-order");
            Check(D.Get(noop,"eventRef")==null&&D.Int(noop,"knowledgeSequence")==D.Int(basis,"knowledgeSequence"),"Order or duplicates caused a mutation.");
        });
        Case("B3-63",()=>{
            var foreign=new HypothesisEvidenceRegression(foreignRoot,"foreign").RegisterText("doc-1");
            string id=D.Text(foreign,"evidenceId");
            var outside=With(textLink,"evidenceRef",Pin("evidence",id,new HypothesisEvidenceRegression(foreignRoot,"foreign").Record(id)));
            RejectBeforePublication("reference.not_found",Revise(View(hypothesis),reason,outside));
            var missing=With(textLink,"evidenceRef",D.Obj("kind","evidence","id",D.Hash("absent"),"fingerprint",D.Hash("forged")));
            RejectBeforePublication("reference.not_found",Revise(View(hypothesis),reason,missing));
            RejectBeforePublication("reference.fingerprint_mismatch",Revise(View(hypothesis),reason,
                With(textLink,"evidenceRef",With(D.MapAt(textLink,"evidenceRef"),"fingerprint",D.Hash("forged")))));
        });
        Case("B3-64",()=>{
            RejectBeforePublication("hypothesis.evidence_verification_mismatch",Revise(View(hypothesis),reason,Link(text,"context",new[]{foreignProof})));
            var bad=With(textProof,"sourceSnapshotId",D.Text(D.MapAt(other,"sourceRef"),"snapshotId"));
            var id=D.Hash("synthetic persisted verification with inconsistent snapshot");bad["verificationId"]=id;
            // This negative fixture can outlive the producer that created an inconsistent receipt.
            var store=new KnowledgeStore(root,scope);var snapshot=Snapshot();string fingerprint=D.Text(snapshot,"projectRevision");
            store.Commit("synthetic.fixture",fingerprint,"invalid-snapshot",D.Hash(id),D.Obj(),
                new[]{store.Record("evidence-verifications",id,"EvidenceVerification",bad)},new Map[0],D.Obj());
            RejectBeforePublication("hypothesis.evidence_verification_mismatch",Revise(View(hypothesis),reason,Link(text,"context",new[]{bad})));
            var fake=With(textLink,"verificationRefs",new[]{Pin("evidence_verification",D.Hash("absent verification"),textProof)});
            RejectBeforePublication("reference.not_found",Revise(View(hypothesis),reason,fake));
            var forged=With(textLink,"verificationRefs",new[]{Pin("evidence_verification",D.Text(textProof,"verificationId"),other)});
            RejectBeforePublication("reference.fingerprint_mismatch",Revise(View(hypothesis),reason,forged));
        });
        Case("B3-65",()=>{
            var state=WriteRevision(Revise(View(hypothesis),reason,Link(text,"supports",new Map[0])));
            var row=D.Maps(ProjectEvidence(state),"items").Single();
            Check(!D.Maps(row,"verifications").Any()&&D.Text(row,"currentness")=="current"&&D.Text(state,"lifecycle")=="proposed"&&!row.ContainsKey("verdict"),"Lineage became a verification or verdict.");
        });
        Case("B3-89",()=>{
            var basis=WriteRevision(Revise(View(hypothesis),reason,Link(text,"context",new[]{textProof},readScope,"Original note.")));
            var changed=WriteRevision(Revise(basis,reason,Link(text,"context",new[]{textProof},readScope,"Clarified note. 复核")));
            Check(D.Text(Links(basis).Single(),"linkId")==D.Text(Links(changed).Single(),"linkId")&&
                D.Text(Head(basis),"contentFingerprint")!=D.Text(Head(changed),"contentFingerprint"),"Note affected identity or was omitted from revision content.");
            var usage=WriteRevision(Revise(changed,reason,Link(text,"supports",new[]{textProof},readScope,"Clarified note. 复核")));
            var verify=WriteRevision(Revise(usage,reason,Link(text,"supports",new Map[0],readScope,"Clarified note. 复核")));
            Check(new[]{changed,usage,verify}.Select(v=>D.Text(Links(v).Single(),"linkId")).Distinct().Count()==3,"Usage or verifications missing from link identity.");
            vector=Head(changed);
        });
        Case("B3-90",()=>{
            var live=View(hypothesis);var copy=WriteRevision(Revise(live,"Retain links.",(Map[])null));
            Check(D.Json(Links(copy))==D.Json(Links(live)),"Omitted links were lost.");
            var cleared=WriteRevision(Revise(copy,"Clear links."));
            Check(Links(cleared).Length==0&&D.Maps(ProjectEvidence(cleared,RevisionId(copy)),"items").Any(),"Clear affected a historical revision.");
            RejectBeforePublication("knowledge.schema",With(Revise(cleared,"Reject null."),"evidenceLinks",null));
        });
        Case("B3-95",()=>{
            var live=View(hypothesis);var bv=Snapshot();var originalIssue=Issue(live);int events=Events().Length;
            var receipt=RevisionReceipt(Revise(live,"Change only the reason.",(Map[])null),bv,"reason-only");
            var change=D.MapAt(receipt,"value");
            Check(D.Int(receipt,"knowledgeSequence")==D.Int(bv,"knowledgeSequence")+1&&Events().Length==events+1&&
                D.Int(Head(change),"revisionNumber")==D.Int(Head(live),"revisionNumber")+1&&
                D.Text(Head(change),"previousRevisionId")==RevisionId(live)&&D.Int(change,"hypothesisSequence")==D.Int(live,"hypothesisSequence")&&
                D.Json(Issue(change))==D.Json(originalIssue)&&D.Json(D.Get(change,"stateHistory"))==D.Json(D.Get(live,"stateHistory")),"Reason-only mutation changed an unrelated sequence or event.");
        });
        Case("B3-96",()=>{
            var legacy=new HypothesisEvidenceRegression(legacyRoot,"fixture");
            var old=legacy.Read("hypothesis.get",D.Obj("id",legacyId,"scope","fixture"));
            initialV4=Head(old);
            string original=legacy.Revisions().Single(p=>Path.GetFileName(p).StartsWith(RevisionId(old)+"-",StringComparison.Ordinal));
            string hash=KnowledgeSource.KnowledgeFileHash(original);
            var slot=legacy.RegisterText("doc-1");var evidence=legacy.Record(D.Text(slot,"evidenceId"));
            var next=legacy.WriteRevision(Revise(old,"Upgrade by adding a link.",Link(evidence,"context",new[]{D.MapAt(slot,"verification")})));
            Check(D.Int(initialV4,"schemaVersion")==4&&!D.Maps(initialV4,"evidenceLinks").Any()&&
                KnowledgeSource.KnowledgeFileHash(original)==hash&&D.Int(Head(next),"schemaVersion")==5&&Links(next).Length==1&&
                D.Text(Head(next),"previousRevisionId")==RevisionId(old)&&D.Int(Head(next),"revisionNumber")==D.Int(initialV4,"revisionNumber")+1,
                "A migration rewrote v4 or an append skipped history.");
        });
        cases.Add("B3-103","PASS");
        Case("B3-97",FailedPublication);
        cases.Add("B3-115","PASS");
        Case("B3-98",()=>{
            var before=Snapshot();var live=View(hypothesis);int count=Events().Length;
            var args=Revise(live,"Parallel exact-head append.",textLink);
            Func<string> worker=()=>{try{RevisionReceipt(args,before,Guid.NewGuid().ToString("N"));return "accepted";}catch(KnowledgeError ex){return ex.Code;}};
            var contenders=new[]{Task.Run(worker),Task.Run(worker)};Task.WaitAll(contenders);
            Check(contenders.Select(x=>x.Result).OrderBy(x=>x).SequenceEqual(new[]{"accepted","knowledge.version_conflict"})&&Events().Length==count+1,"Multiple concurrent candidates were published.");
            var winner=View(hypothesis);var replayBase=Snapshot();var request=Revise(winner,"Commit a replayable request.",textLink);
            var receipt=RevisionReceipt(request,replayBase,"append-for-replay");
            Check(D.Json(receipt)==D.Json(RevisionReceipt(request,replayBase,"append-for-replay"))&&
                D.Int(Snapshot(),"knowledgeSequence")==D.Int(receipt,"knowledgeSequence"),"Exact replay changed sequence or receipt.");
        });
        Case("B3-101",()=>{
            Check(D.Int(vector,"schemaVersion")==5,"Expected a v5 record.");
            KnowledgeContract.Record("HypothesisRevisionV5",vector);
            Failed("knowledge.schema",()=>KnowledgeContract.Record("HypothesisRevisionV5",With(vector,"extraneous",true)));
            Failed("knowledge.schema",()=>KnowledgeContract.Record("HypothesisRevisionV4",With(initialV4,"evidenceLinks",D.Get(vector,"evidenceLinks"))));
            var args=Revise(View(hypothesis),reason,With(textLink,"linkId",D.Hash("supplied id")));
            RejectBeforePublication("knowledge.schema",args);
            RejectBeforePublication("knowledge.schema",With(Revise(View(hypothesis),reason,textLink),"contentFingerprint",D.Hash("supplied fingerprint")));
            RejectBeforePublication("hypothesis.occurrence_mismatch",With(Revise(View(hypothesis),reason,textLink),"issueId",D.Hash("wrong issue")));
        });
        Case("B3-108",()=>{
            var result=WriteRevision(Revise(View(hypothesis),reason,Link(text,"context",new[]{textProof},artifact),Link(text,"context",new[]{textProof},readScope)));
            Check(D.Maps(ProjectEvidence(result),"items").Select(v=>D.Text(D.MapAt(v,"resolvedScopeRef"),"kind")).OrderBy(x=>x)
                .SequenceEqual(new[]{"artifact_snapshot","read_event_scope"}),"Source scope variants did not resolve.");
            RejectBeforePublication("knowledge.schema",Revise(result,reason,With(textLink,"scopeRef",null)));
            RejectBeforePublication("knowledge.schema",Revise(result,reason,With(textLink,"scopeRef",D.Obj("kind","unregistered"))));
            RejectBeforePublication("knowledge.schema",Revise(result,reason,With(textLink,"scopeRef",With(readScope,"scope","self-reported"))));
        });
        Case("B3-109",()=>{
            var result=View(hypothesis);
            RejectBeforePublication("hypothesis.evidence_scope",Revise(result,reason,Link(text,"context",new Map[0],With(artifact,"snapshotId",D.Hash("another snapshot")))));
            string otherReadId=D.Text(D.MapAt(other,"capture"),"readEventRef");
            var wrong=With(readScope,"readEventRef",D.Obj("readEventId",otherReadId,"fingerprint",D.Hash(Record(otherReadId))));
            RejectBeforePublication("hypothesis.evidence_scope",Revise(result,reason,Link(text,"context",new Map[0],wrong)));
        });
        Case("B3-110",()=>{
            var live=View(hypothesis);
            RejectBeforePublication("hypothesis.evidence_link_conflict",Revise(live,reason,With(textLink,"note","A"),With(textLink,"note","B")));
            RejectBeforePublication("hypothesis.evidence_link_conflict",Revise(live,reason,With(textLink,"note","B"),textLink));
        });
        Case("B3-111",()=>{
            var live=View(hypothesis);var query=D.Obj("id",RevisionId(live),"scope",scope);
            Check(D.Json(Read("hypothesis.revision.get",query))==D.Json(Read("hypothesis.revision.get",With(query,"projectId",scope))),"Old query changed its result.");
            Failed("reference.cross_project",()=>Read("hypothesis.revision.get",With(query,"projectId","foreign")));
            var evidence=D.Obj("hypothesisId",HypothesisId(live),"scope",scope,"projectId","foreign");
            Failed("reference.cross_project",()=>Read("hypothesis.evidence.list",evidence));
            Failed("reference.cross_project",()=>Read("hypothesis.evidence.list",With(With(evidence,"projectId",scope),"scope","a")));
            Failed("hypothesis.occurrence_mismatch",()=>Read("hypothesis.evidence.list",With(With(evidence,"projectId",scope),"issueOccurrenceFingerprint",D.Hash("other"))));
        });
        Case("B3-113",()=>{
            var live=View(hypothesis);var args=Revise(live,reason,(Map[])null);
            RejectBeforePublication("knowledge.schema",With(args,"evidenceObligations",new[]{D.Obj("requirementType","independent_review")}));
            RejectBeforePublication("knowledge.schema",With(args,"evidenceObligations",null));
            Check(!D.Maps(Head(WriteRevision(With(args,"evidenceObligations",new Map[0]))),"evidenceObligations").Any(),"Empty obligations were not preserved.");
        });
        Case("B3-114",()=>{
            var claim=new KnowledgeStore(root,scope).Of("assessments").ToArray();
            var old=View(hypothesis);var revised=WriteRevision(Revise(old,"Both purposes are statements of intent.",With(textLink,"usage","supports"),With(textLink,"usage","contradicts")));
            var now=new KnowledgeStore(root,scope).Of("assessments").ToArray();
            Check(D.Json(claim)==D.Json(now)&&!revised.ContainsKey("verdict")&&D.Json(D.Get(old,"stateHistory"))==D.Json(D.Get(revised,"stateHistory")),"Links assessed a claim or changed the hypothesis lifecycle.");
        });
        TestNativeAndHistorical(text,textProof,reason);
        return D.Obj("cases",cases,"vector",vector,"hypothesisId",HypothesisId(hypothesis),"v4",initialV4,"archiveState",archiveState);
    }

    void TestNativeAndHistorical(Map text,Map verification,string reason){
        string path=Path.Combine(root,"design.epro2");byte[] bytes=File.ReadAllBytes(path);
        var pack=NativeFacts.Parse(path,scope,"doc-native").Package();
        var members=D.Maps(pack,"entities").Where(e=>D.Text(e,"nativeKind")=="PCB").Take(2).ToArray();
        var fixture=D.Maps(pack,"facts").First(f=>D.Text(f,"nativeMemberRef")==D.Text(members[0],"id")&&
            D.Text(f,"predicate")=="memberBelongsToArtifactSnapshot");
        var registration=RegisterNative(pack,fixture);var native=Record(D.Text(registration,"evidenceId"));
        Map nativeProof=D.MapAt(registration,"verification");
        var member=ExactNativeScope(pack,members[0]);nativeLink=Link(native,"context",new[]{nativeProof},member);
        var view=Propose("native_structure_ambiguity","parent_membership",NativePrototype(pack,members[0]),Ref("project_object","a"),"Use an exact native source.");
        Map applied=null;
        Case("B3-106",()=>{
            applied=WriteRevision(Revise(view,reason,nativeLink));
            var result=D.Maps(ProjectEvidence(applied),"items").Single();
            Check(D.Json(D.Get(result,"resolvedScopeRef"))==D.Json(member)&&D.Flag(result,"sourceReadable"),"Native member did not resolve independently.");
            foreach(var invalid in new[]{With(member,"nativeFactsFingerprint",D.Hash("other package")),With(member,"memberKind","SCH"),
                With(member,"nativeMemberId",D.Strings(members[1],"nativeKey")[1])})
                RejectBeforePublication("hypothesis.evidence_scope",Revise(applied,reason,With(nativeLink,"scopeRef",invalid)));
        });
        Case("B3-112",()=>{
            var verifier=D.Maps(D.Maps(ProjectEvidence(applied),"items").Single(),"verifications").Single();
            Check(D.Text(verifier,"policyVersion")=="nrts-source/2"&&D.Text(D.MapAt(native,"capture"),"toolVersion")==NativeFacts.Parser&&
                D.Json(verifier)==D.Json(nativeProof),"Policy and parser version were mixed or original verification was altered.");
        });
        Case("B3-107",()=>{
            try{
                File.AppendAllText(path,"\n");
                RejectBeforePublication("hypothesis.evidence_scope",Revise(applied,"Unavailable exact native scope.",nativeLink));
                var archive=WriteRevision(Revise(applied,"Keep the archived fact without an asserted member.",Link(native,"context",new[]{nativeProof})));
                var result=D.Maps(ProjectEvidence(archive),"items").Single();
                Check(D.Text(result,"currentness")=="stale"&&D.Text(result,"scopeStatus")=="unresolved"&&!D.Flag(result,"sourceReadable")&&
                    !result.ContainsKey("resolvedScopeRef"),"Unavailable package resolved an exact member.");
                var past=D.Maps(ProjectEvidence(archive,RevisionId(applied)),"items").Single();
                Check(D.Text(past,"scopeStatus")=="unresolved"&&D.Json(D.MapAt(D.MapAt(past,"link"),"scopeRef"))==D.Json(member),"Historical link lost its original explicit scope.");
            }finally{File.WriteAllBytes(path,bytes);}
        });
        Case("B3-105",()=>{
            string textPath=Path.Combine(root,"design.txt");var original=File.ReadAllBytes(textPath);
            try{
                File.WriteAllText(textPath,"Different bytes for the same artifact.");
                var unavailable=Write("evidence.verify",D.Obj("id",D.Text(text,"evidenceId")));
                Check(D.Text(unavailable,"result")=="unavailable","Expected a persisted unavailable verification result.");
                var args=Revise(View(hypothesis),"Keep historic checks.",Link(text,"context",new[]{verification,unavailable}));
                var result=WriteRevision(args);
                var stale=D.Maps(ProjectEvidence(result),"items").Single();
                File.Delete(textPath);
                var unknown=D.Maps(ProjectEvidence(result),"items").Single();
                var missing=WriteRevision(Revise(result,"Append with original unavailable source.",Link(text,"context",new[]{unavailable})));
                Check(D.Text(stale,"currentness")=="stale"&&D.Text(unknown,"currentness")=="unknown"&&!D.Flag(stale,"sourceReadable")&&!D.Flag(unknown,"sourceReadable")&&
                    D.Maps(unknown,"verifications").Any(v=>D.Text(v,"result")=="unavailable")&&Links(missing).Length==1,
                    "Stale, unknown or unavailable status was lost or falsely presented as current.");
                archiveState=D.Obj("stale",stale,"unknown",unknown);
            }finally{File.WriteAllBytes(textPath,original);}
        });
    }

    Map Replay(Map plan){
        var results=D.Obj();
        foreach(var row in D.Maps(plan,"cases")){
            string label=D.Text(row,"label");var anchor=D.MapAt(row,"anchor");
            var proposed=Propose(D.Text(row,"issueType"),D.Text(row,"hypothesisKind"),D.MapAt(row,"proposition"),anchor,"Offline replay of "+label+".");
            var rows=D.Maps(row,"links").Select(link=>{
                string evidenceId=D.Text(link,"evidenceId");var evidence=Record(evidenceId);
                var proofs=D.Strings(link,"verificationIds").Select(Record).ToArray();
                if(link.ContainsKey("registerNative")){
                    var capture=D.MapAt(link,"registerNative");
                    var registered=Write("evidence.register",capture);
                    evidence=Record(D.Text(registered,"evidenceId"));
                    proofs=new[]{D.MapAt(registered,"verification")};
                }else if(evidence.Count==0&&link.ContainsKey("register")){
                    var capture=D.MapAt(link,"register");
                    var read=Write("evidence.read",D.Obj("scope",scope,"sourceKind","text_span","artifactId",D.Text(capture,"artifactId"),"locator",D.Get(capture,"locator")));
                    var registered=Write("evidence.register",D.Obj("scope",scope,"sourceKind","text_span","sourceRef",D.Get(read,"sourceRef"),"locator",D.Get(read,"locator"),
                        "readEventRef",D.Text(read,"readEventId"),"contentHash",D.Text(read,"contentHash")));
                    evidence=Record(D.Text(registered,"evidenceId"));
                    proofs=new[]{D.MapAt(registered,"verification")};
                }
                return Link(evidence,D.Text(link,"usage"),proofs,link.ContainsKey("scopeRef")?D.MapAt(link,"scopeRef"):null);
            }).ToArray();
            if(D.Flag(row,"expectRejected")){
                RejectBeforePublication("hypothesis.evidence_scope",Revise(proposed,"Try a foreign PCB fact.",rows));
                results.Add(label,D.Obj("status","PASS","rejection","hypothesis.evidence_scope"));continue;
            }
            var result=WriteRevision(Revise(proposed,"Preserve exact historical links.",rows));var queried=ProjectEvidence(result);
            var items=D.Maps(queried,"items").ToArray();
            Check(items.Length==rows.Length&&items.All(v=>D.Flag(v,"sourceReadable")&&D.Text(v,"currentness")=="current")&&D.Text(result,"lifecycle")=="proposed",
                label+" did not preserve the exact link or currentness.");
            results.Add(label,D.Obj("status","PASS","revision",Head(result),"links",items));
        }
        return results;
    }
    internal static void Main(string[] args){
        try{
            var plan=(Map)NativeFactJson.Read(File.ReadAllBytes(args[3]));
            var result=new HypothesisEvidenceRegression(args[0],"fixture").Run(args[1],args[2],D.Text(plan,"legacyHypothesisId"));
            result.Add("history",new HypothesisEvidenceRegression(D.Text(plan,"project"),D.Text(plan,"projectId")).Replay(plan));
            var fixedRecord=D.MapAt(plan,"fixedRecord");
            var fingerprint=typeof(KnowledgeCore).GetMethod("HypothesisRevisionContent",BindingFlags.NonPublic|BindingFlags.Static);
            string fixedFingerprint=(string)fingerprint.Invoke(null,new object[]{fixedRecord});
            var created=With(With(fixedRecord,"createdAt","2042-01-01T00:00:00Z"),"createdBy","different actor");
            Check((string)fingerprint.Invoke(null,new object[]{created})==fixedFingerprint,"Creation metadata changed content identity.");
            result.Add("fixedFingerprint",fixedFingerprint);
            File.WriteAllText(args[4],D.Json(result)+"\n");
        }catch(Exception error){Console.Error.WriteLine(error);Environment.ExitCode=1;}
    }
}
}
