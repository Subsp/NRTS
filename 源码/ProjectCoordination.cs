using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    internal const string ProjectCommits="project-commits-v2",AuthorizationConsumptions="authorization-consumptions-v1";
    Map ProjectCommitView(string command,Map args){
        string scope=D.Text(args,"scope");Scope(scope);
        if(command=="project.commit.get")return ScopedCandidateRecord(D.Text(args,"id"),"ProjectCommitV2",scope);
        return Page(store.Of(ProjectCommits).Select(Data).Where(r=>D.Text(r,"scope")==scope),args,32);
    }
    bool CandidateWasCommitted(string id){
        return store.Of(ProjectCommits).Select(Data).Any(row=>D.Text(D.MapAt(row,"candidateRevisionRef"),"id")==id);
    }
    internal Map LoadCommitPlan(Map decision,string scope,string instance,DateTimeOffset now){
        D.Require(D.Text(decision,"scope")==scope&&D.Text(decision,"projectInstanceId")==instance,
            "decision.unauthorized","Decision does not authorize this project instance and scope.");
        D.Require(!DecisionConsumed(D.Text(decision,"decisionId")),"decision.consumed","Decision was already consumed by a published commit.");
        var request=CandidateResolve(D.MapAt(decision,"requestRef"),"decision_request_v2");
        var revocation=RevocationFor(D.Text(decision,"decisionId"));
        D.Require(revocation==null&&D.Text(decision,"verdict")=="approve_for_apply","decision.precondition","Decision is revoked or does not approve application.");
        VerifyApprovalSignature(request,decision,instance,now);
        var plan=CandidateResolve(D.MapAt(decision,"planRef"),"change_plan_v1");
        var validation=CandidateResolve(D.MapAt(decision,"validationRef"),"candidate_validation_v2");
        RequireCurrentPlan(validation,plan);
        D.Require(D.Text(plan,"planFingerprint")==D.Text(decision,"planFingerprint")&&D.Json(DecisionBinding(request))==D.Json(DecisionBinding(decision)),
            "decision.binding_mismatch","Decision bindings differ from the exact request.");
        return plan;
    }
    static void VerifyApprovalSignature(Map request,Map decision,string instance,DateTimeOffset now){
        D.Require(now<HumanDecisionCommand.Time(request,"expiresAt")&&now<HumanDecisionCommand.Time(decision,"expiresAt"),
            "decision.expired","The authorized application window expired.");
        var payload=new Map(decision);
        foreach(string field in new[]{"schemaVersion","projectId","decisionId","createdAt","signedPayloadFingerprint","signature","signatureAlgorithm"})
            payload.Remove(field);
        payload["challengeNonce"]=D.Get(request,"challengeNonce");
        var packet=D.Obj("domain",HumanDecisionCommand.DecisionDomain,"payload",payload,
            "signatureAlgorithm",D.Get(decision,"signatureAlgorithm"),"signature",D.Get(decision,"signature"));
        HumanDecisionCommand.Verify(packet,instance);
        D.Require(NativeFactJson.Hash(HumanDecisionCommand.SigningBytes(HumanDecisionCommand.DecisionDomain,payload))==D.Text(decision,"signedPayloadFingerprint"),
            "decision.binding_mismatch","The stored decision is not the originally signed payload.");
    }
    internal void VerifyFinalApproval(Map decision,string instance,DateTimeOffset now){
        VerifyApprovalSignature(CandidateResolve(D.MapAt(decision,"requestRef"),"decision_request_v2"),decision,instance,now);
    }
    internal Map ExactDecision(Map reference){return CandidateResolve(reference,"decision_v2");}
    internal Map ExactPlan(Map reference){return CandidateResolve(reference,"change_plan_v1");}
    internal byte[] ExactPlanBytes(Map reference,string expected){
        var blob=CandidateResolve(reference,"change_blob_v1");
        var bytes=Convert.FromBase64String(D.Text(blob,"base64"));
        D.Require(bytes.Length==D.Int(blob,"byteLength")&&bytes.Length<=1024*1024&&D.Text(blob,"sha256")==expected&&NativeFactJson.Hash(bytes)==expected,
            "managed.recovery_conflict","A frozen byte blob does not match its planned length and digest.");
        return bytes;
    }
    internal Map StageProjectCommit(Map decision,Map plan,string rootInstance,string transactionId,string commitId,DateTimeOffset now){
        string decisionId=D.Text(decision,"decisionId"),scope=D.Text(decision,"scope"),date=ReviewCrypto.Timestamp(now);
        var decisionRef=CandidateReference("decision_v2",decisionId,decision);
        var commit=D.Obj("schemaVersion",1,"scope",scope,"projectId",project.RootId,"projectInstanceId",rootInstance,
            "commitId",commitId,"transactionId",transactionId,"decisionRef",decisionRef,"candidateRevisionRef",D.Get(decision,"candidateRevisionRef"),
            "validationRef",D.Get(decision,"validationRef"),"planRef",D.Get(decision,"planRef"),"priorProjectRevisionFingerprint",projectRevision,
            "projectRevisionFingerprint",D.Get(plan,"predictedPostProjectRevisionFingerprint"),"priorKnowledgeSequence",store.Sequence,
            "committedKnowledgeSequence",store.Sequence+1,"dependencyClosureFingerprint",D.Get(decision,"dependencyClosureFingerprint"),
            "basisInputFingerprint",D.Get(decision,"basisInputFingerprint"),"changesManifestFingerprint",D.Id("ProjectChangesManifest/1",D.Get(plan,"entries"),D.Get(plan,"protectedReadSet")),
            "operationEffects",D.Get(plan,"operationEffects"),"committedAt",date);
        Add(ProjectCommits,commitId,"ProjectCommitV2",commit);
        string consumptionId=D.Id("AuthorizationConsumption/1",rootInstance,decisionId);
        Add(AuthorizationConsumptions,consumptionId,"AuthorizationConsumptionV1",D.Obj("schemaVersion",1,"scope",scope,
            "projectId",project.RootId,"projectInstanceId",rootInstance,"consumptionId",consumptionId,"decisionRef",decisionRef,
            "commitRef",CandidateReference("project_commit_v2",commitId,commit),"createdAt",date));
        Change("human_decision_consumed",decisionId,D.Obj("commitId",commitId,"consumptionId",consumptionId));
        return commit;
    }
}
public partial class Project {
    const string CoordinationVersion="nrts-project-coordination/1";
    internal static Map ExecuteManagedProjectCommit(string root,Map request){
        KnowledgeContract.Record("ProjectCommitCommandV2",request);
        root=KnowledgeStore.ValidateRoot(root);
        using(var gate=new ProjectGate(root,false,true)){
            D.Require(gate.Managed!=null,"managed.unauthorized","A registered managed project is required.");
            if(gate.Managed.HasCoordinationJournal()){
                var afterRecovery=RecoverLocked(root,gate.Managed);
                if(D.Flag(afterRecovery,"recoveryRequired"))return afterRecovery;
            }
            var project=new Project(root);
            D.Require(project.LinkDiagnostic==null,"knowledge.project_busy","The formal graph is quarantined.");
            var store=new KnowledgeStore(project.Root,project.RootId);
            var audit=D.Obj("operation","project.commit.v2","projectId",project.RootId,"projectInstanceId",gate.Managed.InstanceId,
                "authorizedPrincipal","nrts.project_coordinator","createdAt",D.Utc());
            var core=new KnowledgeCore(project,store,project.AgentRevision(),audit);
            string key=D.Text(request,"idempotencyKey"),hash=D.Id("ManagedProjectCommitRequest/1",gate.Managed.InstanceId,request);
            string expected=D.Text(request,"expectedProjectRevision");
            long expectedSequence=D.Int(request,"expectedKnowledgeSequence");
            var previous=store.Replay(key,hash,"","nrts.project_coordinator",expectedSequence,expected);
            if(previous!=null)return CoordinationResult("committed",false,previous,null);
            var decision=core.ExactDecision(D.MapAt(request,"decisionRef"));
            D.Require(expectedSequence==store.Sequence&&expected==project.AgentRevision(),"knowledge.version_conflict","Expected project or knowledge base is no longer current.");
            var now=DateTimeOffset.UtcNow;
            var plan=core.LoadCommitPlan(decision,D.Text(request,"scope"),gate.Managed.InstanceId,now);
            string commitId=D.Id("ProjectCommitV2",gate.Managed.InstanceId,D.Get(request,"decisionRef"),D.Get(decision,"planRef"));
            string transactionId=D.Id("ProjectCoordinationTransaction/1",commitId,key,store.Sequence);
            string planPost=D.Text(plan,"predictedPostProjectRevisionFingerprint");
            var entry=project.RequireAdmittedPlan(plan);
            VerifyRelationBlobs(core,entry);
            using(var handles=new ProtectedPlanFiles(project,plan)){
                project.CheckPlanFiles(plan,false);
                gate.Managed.RequireRelationWriteAccess(project.RootedPlanFile(LinksFile));
                var commit=core.StageProjectCommit(decision,plan,gate.Managed.InstanceId,transactionId,commitId,now);
                var prepared=store.Prepare("project.commit.v2",planPost,key,hash,audit,core.Records,core.Changes,commit,true);
                var journal=D.Obj("version",CoordinationVersion,"schemaVersion",1,"rootIdentity",gate.Managed.RootIdentityFingerprint,
                    "projectInstanceId",gate.Managed.InstanceId,"projectId",project.RootId,"scope",D.Get(commit,"scope"),"transactionId",transactionId,
                    "commitId",commitId,"planRef",D.Get(commit,"planRef"),"decisionRef",D.Get(commit,"decisionRef"),"validationRef",D.Get(commit,"validationRef"),
                    "priorKnowledgeSequence",store.Sequence,"expectedKnowledgeSequence",store.Sequence+1,"priorStoreFingerprint",store.EventPrefixFingerprint,
                    "eventFingerprint",D.Get(prepared.Event,"fingerprint"),"preparedRecordPointers",D.Get(prepared.Event,"records"),"idempotencyKey",key,
                    "requestFingerprint",hash,"priorProjectRevisionFingerprint",expected,"projectRevisionFingerprint",planPost,
                    "entries",new[]{entry},"protectedReadSet",D.Get(plan,"protectedReadSet"));
                journal["coordinationFingerprint"]=D.Id("ProjectCoordinationJournal/1",journal);
                KnowledgeContract.Record("ProjectCoordinationJournalV1",journal);
                string journalPath=gate.Managed.CoordinationJournal();
                CoordinationStep("before-journal");
                PublishCoordinationBytes(journalPath,Encoding.UTF8.GetBytes(D.Json(journal)),false);
                try{
                    D.Require(D.Json(ReadCoordinationJournal(gate.Managed))==D.Json(journal),
                        "managed.journal_invalid","The installed coordination journal differs from the prepared journal.");
                    CoordinationStep("journal-published");
                    using(var writer=new RelationWriteContext(gate.Managed,plan,commitId,expected,false))
                        project.ChangePlannedFile(core,plan,entry,writer);
                    CoordinationStep("file-written");
                    CoordinationStep("before-final-verification");
                    var receipt=store.Publish(prepared,()=>{
                        CoordinationStep("before-event");
                        var fresh=new Project(root);
                        D.Require(String.IsNullOrEmpty(fresh.LinkDiagnostic),"managed.post_graph","The resulting formal relation graph is quarantined.");
                        D.Require(fresh.AgentRevision()==planPost,"managed.post_revision","The resulting project revision differs from the approved post revision.");
                        D.Require(fresh.CandidateDimensionFingerprint()==project.CandidateDimensionFingerprint(),
                            "managed.post_policy","The engineering rules changed during coordinated application.");
                        fresh.CheckPlanFiles(plan,true);
                        var authoritative=new KnowledgeStore(fresh.Root,fresh.RootId);
                        D.Require(authoritative.Sequence==store.Sequence&&authoritative.EventPrefixFingerprint==store.EventPrefixFingerprint&&
                            authoritative.EventAt(store.Sequence+1)==null,"knowledge.version_conflict","The planned knowledge event slot changed.");
                        core.VerifyFinalApproval(decision,gate.Managed.InstanceId,DateTimeOffset.UtcNow);
                    },()=>{
                        CoordinationStep("event-published");CoordinationStep("before-projection");
                    });
                    CoordinationStep("projections-written");
                    if(store.ProjectionRecoveryRequired)return CoordinationResult("committed",true,receipt,"store.projection_recovery_required");
                    CoordinationStep("before-cleanup");
                    File.Delete(journalPath);
                    CoordinationStep("before-receipt");
                    return CoordinationResult("committed",false,receipt,null);
                }catch(Exception failure){
                    if(!gate.Managed.HasCoordinationJournal())throw;
                    handles.Dispose();
                    var recovered=RecoverLocked(root,gate.Managed);
                    if(D.Text(recovered,"status")=="aborted")
                        recovered["errorCode"]=CoordinationCode(failure);
                    return recovered;
                }
            }
        }
    }
    internal static Map RecoverManagedProject(string root){
        root=KnowledgeStore.ValidateRoot(root);
        using(var gate=new ProjectGate(root,false,true)){
            D.Require(gate.Managed!=null,"managed.unauthorized","Recovery needs an explicitly registered managed project.");
            return RecoverLocked(root,gate.Managed);
        }
    }
    internal static Map ManagedRecoveryStatus(string root){
        root=KnowledgeStore.ValidateRoot(root);
        using(var gate=new ProjectGate(root,false,true)){
            D.Require(gate.Managed!=null,"managed.unauthorized","Recovery status is limited to registered managed projects.");
            return D.Obj("projectInstanceId",gate.Managed.InstanceId,"status",gate.Managed.HasCoordinationJournal()?"recovery_required":"idle");
        }
    }
    static string CoordinationCode(Exception error){return error is KnowledgeError?((KnowledgeError)error).Code:"managed.io";}
    static Map CoordinationResult(string status,bool recovery,Map receipt,string code){
        return D.Obj("status",status,"recoveryRequired",recovery,"receipt",receipt,"errorCode",code);
    }
    static Map ReadCoordinationJournal(ManagedProject managed){
        string path=managed.CoordinationJournal();
        D.Require(!IsLink(path)&&new FileInfo(path).Length<=1024*1024,"managed.journal_invalid","Coordination journal is not an admissible file.");
        var journal=(Map)NativeFactJson.Read(File.ReadAllBytes(path));
        KnowledgeContract.Record("ProjectCoordinationJournalV1",journal);
        var contents=new Map(journal);contents.Remove("coordinationFingerprint");
        D.Require(D.Text(journal,"coordinationFingerprint")==D.Id("ProjectCoordinationJournal/1",contents)&&
            D.Text(journal,"rootIdentity")==managed.RootIdentityFingerprint&&D.Text(journal,"projectInstanceId")==managed.InstanceId&&
            D.Text(journal,"projectId")==managed.ProjectId,"managed.journal_invalid","Coordination journal failed identity and fingerprint validation.");
        return journal;
    }
    static Map RecoverLocked(string root,ManagedProject managed){
        string file=managed.CoordinationJournal();
        if(!managed.HasCoordinationJournal())return CoordinationResult("idle",false,null,null);
        Map committed=null;
        try{
            var store=new KnowledgeStore(root,managed.ProjectId);
            var journal=ReadCoordinationJournal(managed);
            long prior=D.Int(journal,"priorKnowledgeSequence"),expected=D.Int(journal,"expectedKnowledgeSequence");
            D.Require(expected==prior+1,"managed.journal_invalid","Invalid coordination event slot.");
            var published=store.EventAt(expected);
            if(published!=null){
                D.Require(store.Sequence==expected&&D.Text(published,"fingerprint")==D.Text(journal,"eventFingerprint")&&
                    D.Text(published,"previousFingerprint")==D.Text(journal,"priorStoreFingerprint")&&
                    D.Text(published,"requestHash")==D.Text(journal,"requestFingerprint")&&
                    D.Text(published,"idempotencyKey")==D.Text(journal,"idempotencyKey")&&
                    D.Json(D.Get(published,"records"))==D.Json(D.Get(journal,"preparedRecordPointers")),
                    "managed.recovery_conflict","The occupied event slot is not the event bound to this journal.");
                var receipt=D.MapAt(published,"result");var commit=D.MapAt(receipt,"value");
                D.Require(D.Text(commit,"commitId")==D.Text(journal,"commitId")&&D.Text(commit,"transactionId")==D.Text(journal,"transactionId")&&
                    D.Text(commit,"projectInstanceId")==managed.InstanceId&&D.Text(published,"operation")=="project.commit.v2",
                    "managed.recovery_conflict","Published event does not match the expected ProjectCommit.");
                committed=receipt;
            }else D.Require(store.Sequence==prior&&store.EventPrefixFingerprint==D.Text(journal,"priorStoreFingerprint"),
                "managed.recovery_conflict","The authoritative event chain does not match the journal prefix.");
            var project=new Project(root);
            var core=new KnowledgeCore(project,store,project.AgentRevision(),D.Obj("runId","nrts.project_coordinator"));
            var plan=core.ExactPlan(D.MapAt(journal,"planRef"));
            D.Require(D.Json(D.Get(plan,"entries"))==D.Json(D.Get(journal,"entries"))&&
                D.Json(D.Get(plan,"protectedReadSet"))==D.Json(D.Get(journal,"protectedReadSet"))&&
                D.Text(plan,"baseProjectRevisionFingerprint")==D.Text(journal,"priorProjectRevisionFingerprint")&&
                D.Text(plan,"predictedPostProjectRevisionFingerprint")==D.Text(journal,"projectRevisionFingerprint"),
                "managed.journal_invalid","Journal files or bases differ from the frozen plan.");
            var entry=project.RequireAdmittedPlan(plan);
            VerifyRelationBlobs(core,entry);
            using(var handles=new ProtectedPlanFiles(project,plan)){
                if(committed!=null){
                    project.CheckPlanFiles(plan,true);
                    D.Require(project.LinkDiagnostic==null&&project.AgentRevision()==D.Text(journal,"projectRevisionFingerprint"),
                        "managed.recovery_conflict","Published commit is authoritative but formal files do not match.");
                    store.Materialize(project.AgentRevision());
                }else{
                    foreach(var read in D.Maps(plan,"protectedReadSet"))project.RequirePlanFile(D.Text(read,"relativePath"),D.Text(read,"sha256"));
                    using(var writer=new RelationWriteContext(managed,plan,D.Text(journal,"commitId"),
                        D.Text(journal,"priorProjectRevisionFingerprint"),true))
                        project.ChangePlannedFile(core,plan,entry,writer);
                    CoordinationStep("rollback-file");
                    var fresh=new Project(root);
                    fresh.CheckPlanFiles(plan,false,true);
                    D.Require(fresh.LinkDiagnostic==null&&fresh.AgentRevision()==D.Text(journal,"priorProjectRevisionFingerprint"),
                        "managed.recovery_conflict","Recovered files do not reproduce the exact prior project.");
                }
            }
            File.Delete(file);
            return CoordinationResult(committed==null?"aborted":"committed",false,committed,null);
        }catch(Exception error){
            return CoordinationResult(committed==null?"recovery_required":"committed",true,committed,CoordinationCode(error));
        }
    }
    static void VerifyRelationBlobs(KnowledgeCore core,Map entry){
        core.ExactPlanBytes(D.MapAt(entry,"beforeBytesRef"),D.Text(entry,"beforeSha256"));
        core.ExactPlanBytes(D.MapAt(entry,"afterBytesRef"),D.Text(entry,"afterSha256"));
    }
    sealed class RelationWriteContext:IDisposable {
        readonly ManagedProject owner;
        readonly string instance,projectBase,commit,planFingerprint;
        internal readonly bool Recovery;
        bool active=true;
        internal RelationWriteContext(ManagedProject owner,Map plan,string commit,string projectBase,bool recovery){
            this.owner=owner;instance=owner.InstanceId;this.projectBase=projectBase;this.commit=commit;
            planFingerprint=D.Text(plan,"planFingerprint");Recovery=recovery;
        }
        internal void Require(Project project,Map plan){
            D.Require(active&&Object.ReferenceEquals(owner,ManagedProject.Current(project.Root))&&
                owner.InstanceId==instance&&D.Text(D.MapAt(plan,"targetAdmission"),"projectInstanceId")==instance&&
                D.Text(plan,"baseProjectRevisionFingerprint")==projectBase&&D.Text(plan,"planFingerprint")==planFingerprint&&
                D.Digest(commit)&&owner.HasCoordinationJournal(),"managed.write_required",
                "Only an active authenticated relation coordination transaction may replace the formal target.");
            var journal=ReadCoordinationJournal(owner);
            D.Require(D.Text(journal,"commitId")==commit&&D.Text(journal,"priorProjectRevisionFingerprint")==projectBase&&
                D.Text(D.MapAt(journal,"planRef"),"fingerprint")==D.Hash(plan),"managed.write_required",
                "The formal writer is not bound to the exact installed journal.");
        }
        public void Dispose(){active=false;}
    }
    void ChangePlannedFile(KnowledgeCore core,Map plan,Map entry,RelationWriteContext writer){
        D.Require(writer!=null,"managed.write_required","Formal write authorization is missing.");
        writer.Require(this,plan);
        bool apply=!writer.Recovery;
        string path=RootedPlanFile(LinksFile);
        string before=D.Text(entry,"beforeSha256"),after=D.Text(entry,"afterSha256");
        string current=VerifyRelationTarget(plan,apply);
        if(!apply&&current==before)return;
        D.Require(current==(apply?before:after),"managed.recovery_conflict",
            "The relation file contains unknown bytes. No bytes were overwritten.",LinksFile);
        var bytes=core.ExactPlanBytes(D.MapAt(entry,apply?"afterBytesRef":"beforeBytesRef"),apply?after:before);
        PublishCoordinationBytes(path,bytes,true,()=>{
            CoordinationStep("before-target-replace");
            writer.Require(this,plan);
            D.Require(VerifyRelationTarget(plan,apply)==current,"managed.recovery_conflict",
                "The relation file changed immediately before replacement.",LinksFile);
        });
    }
    static void PublishCoordinationBytes(string path,byte[] bytes,bool exists,Action beforeRename=null){
        string temp=Path.Combine(Path.GetDirectoryName(path),".nrts-b4-"+Guid.NewGuid().ToString("N"));
        try{
            using(var stream=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                stream.Write(bytes,0,bytes.Length);stream.Flush(true);
            }
            if(beforeRename!=null)beforeRename();
            if(exists)File.Replace(temp,path,null);else File.Move(temp,path);
        }finally{if(File.Exists(temp))File.Delete(temp);}
    }
    sealed class ProtectedPlanFiles:IDisposable {
        readonly List<FileStream> handles=new List<FileStream>();
        internal ProtectedPlanFiles(Project project,Map plan){
            try{
                foreach(var read in D.Maps(plan,"protectedReadSet").Where(r=>D.Flag(r,"exists")))
                    handles.Add(new FileStream(project.RootedPlanFile(D.Text(read,"relativePath")),FileMode.Open,FileAccess.Read,FileShare.Read));
            }catch{Dispose();throw;}
        }
        public void Dispose(){foreach(var handle in handles)handle.Dispose();handles.Clear();}
    }
    [System.Diagnostics.Conditional("NRTS_COORDINATION_PROBE")]
    static void CoordinationStep(string step){
#if NRTS_COORDINATION_PROBE
        CoordinationProbe.Hit(step);
#endif
    }
}
}
