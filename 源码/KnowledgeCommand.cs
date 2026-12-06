using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
// This is a workspace capability. No request may assert human or formal writer authority.
internal static class KnowledgeCommand {
    internal static void ValidatePaths(string root,string input,string output){
        ManagedProject.RequireUnmanagedDestination(output);
        string prefix=Path.GetFullPath(root).TrimEnd(Path.DirectorySeparatorChar,Path.AltDirectorySeparatorChar)+Path.DirectorySeparatorChar;
        foreach(string file in new[]{input,output}){
            string path=Path.GetFullPath(file);
            D.Require(!path.StartsWith(prefix,StringComparison.OrdinalIgnoreCase),"knowledge.path","Knowledge command packets must stay outside the project tree.");
            for(string current=path;!String.IsNullOrEmpty(current);current=Path.GetDirectoryName(current))
                if(File.Exists(current)||Directory.Exists(current))D.Require((File.GetAttributes(current)&FileAttributes.ReparsePoint)==0,
                    "knowledge.path","Knowledge command packets may not traverse links.");
        }
    }
    internal static void Run(string root,string input,string output){
        ValidatePaths(root,input,output);
        Map response;
        try{
            D.Require(new FileInfo(input).Length<=2*1024*1024,"knowledge.budget","Command packet exceeds the request budget.");
            var request=(Map)NativeFactJson.Read(File.ReadAllBytes(input));
            response=Project.ExecuteKnowledge(root,request);
        }catch(KnowledgeError ex){response=Failure(ex);}
        catch(Exception ex){response=Failure(ex);}
        if(!D.Flag(response,"ok"))Environment.ExitCode=1;
        using(var stream=new FileStream(output,FileMode.CreateNew,FileAccess.Write,FileShare.None))
        using(var writer=new StreamWriter(stream,new UTF8Encoding(false)))writer.WriteLine(D.Json(response));
    }
    internal static Map Failure(Exception ex){
        var error=ex as KnowledgeError;
        string code=error==null?"knowledge.io":error.Code;
        return D.Obj("ok",false,"code",code,"message",ex.GetBaseException().Message,
            "details",D.Obj("field",error==null?null:error.Field,"repairable",code!="store.corrupt"&&code!="assessment.unauthorized"));
    }
}
public partial class Project {
    internal static Map ExecuteKnowledge(string root,Map request){
        return ExecuteKnowledge(root,request,false);
    }
    static bool ExactHypothesisMutation(string operation){
        return operation=="hypothesis.revise"||operation=="hypothesis.activate"||operation=="hypothesis.withdraw"||operation=="hypothesis.supersede"||
            operation=="hypothesis.evaluate"||operation=="dependency.rebuild"||operation=="knowledge.maintenance.refresh";
    }
    // Only a Core caller can choose the issue maintenance context. The
    // workspace transport cannot express it by supplying an actor or run ID.
    internal static Map ExecuteIssueMaintenance(string root,Map request){
        string operation=D.Text(request,"operation");
        bool durableHypothesis=ExactHypothesisMutation(operation)||
            operation=="hypothesis.propose"&&D.MapAt(request,"arguments").ContainsKey("hypothesisKind");
        D.Require(operation.StartsWith("issue.",StringComparison.Ordinal)||durableHypothesis,"issue.unauthorized",
            "Issue maintenance authority cannot perform other knowledge operations.","operation");
        return ExecuteKnowledge(root,request,true);
    }
    internal static Map ExecuteCandidateMaintenance(string root,Map request){
        D.Require(new[]{"candidate.v2.propose","candidate.v2.revise","candidate.v2.validate","decision.request.create"}.Contains(D.Text(request,"operation")),
            "candidate.unauthorized","The candidate maintenance authority cannot perform other operations.");
        return ExecuteKnowledge(root,request,false,true);
    }
    static Map ExecuteKnowledge(string root,Map request,bool issueCore,bool candidateCore=false){
        string operation=D.Text(request,"operation");
        Map audit=D.MapAt(request,"audit");
        KnowledgeContract.Record("AuditContext",audit);
        string clientSchema=D.Text(audit,"toolSchemaHash");
        bool unchangedRead=operation=="project.snapshot"||operation=="hypothesis.get"||operation=="hypothesis.list"||
            operation=="hypothesis.revision.get"||operation=="hypothesis.revisions.list";
        bool priorV5Read=clientSchema==KnowledgeStore.B32221Contract&&(unchangedRead||operation=="hypothesis.evidence.list");
        bool priorEvaluationRead=clientSchema==KnowledgeStore.B323C2Contract&&(unchangedRead||operation=="hypothesis.evidence.list"||
            operation=="hypothesis.obligations.get"||operation=="hypothesis.events.list"||operation=="hypothesis.evaluation.get"||
            operation=="hypothesis.evaluations.list"||operation=="hypothesis.evaluation.currentness"||
            (operation=="dependency.trace"||operation=="dependency.affected")&&D.MapAt(request,"arguments").ContainsKey("ref"));
        bool reads=D.Text(D.MapAt(KnowledgeContract.Operations,operation),"permission")=="read";
        bool commitRead=operation=="project.commit.get"||operation=="project.commit.list";
        bool priorB3Read=clientSchema==KnowledgeStore.B34Contract&&!IsCandidateV2Command(operation)&&!IsDecisionV2Command(operation)&&!commitRead&&reads;
        bool priorB4Read=clientSchema==KnowledgeStore.B4AContract&&!IsDecisionV2Command(operation)&&!commitRead&&reads;
        bool priorB4DecisionRead=clientSchema==KnowledgeStore.B4BContract&&!commitRead&&reads;
        D.Require(clientSchema==KnowledgeContract.Fingerprint||clientSchema==KnowledgeStore.B3221Contract&&unchangedRead||priorV5Read||
            priorEvaluationRead||priorB3Read||priorB4Read||priorB4DecisionRead,
            "knowledge.contract_changed","Tool schema is not the active knowledge contract.");
        var clock=Stopwatch.StartNew();
        root=KnowledgeStore.ValidateRoot(root);
        using(var gate=new ProjectGate(root)){
            D.Require(!File.Exists(DiskPath(Path.Combine(root,JournalFile))),"knowledge.project_busy","Project has a pending formal transaction.");
            var project=new Project(root);
            D.Require(String.IsNullOrEmpty(project.LinkDiagnostic),"knowledge.project_busy","Project graph is quarantined.");
            var revision=project.AgentRevision();
            var store=new KnowledgeStore(project.Root,project.RootId);
            var envelope=D.Obj("projectId",project.RootId,"operation",operation,"runId",D.Text(audit,"runId"),
                "toolInvocationId",D.Text(audit,"toolInvocationId"),"toolVersion",D.Text(audit,"toolVersion"),
                "toolRegistryVersion",D.Text(audit,"toolRegistryVersion"),"toolSchemaHash",D.Text(audit,"toolSchemaHash"),
                "argumentsHash",D.Hash(D.MapAt(request,"arguments")),"requestHash",D.Hash(request),"createdAt",D.Utc());
            Map response;
            try{
                if(candidateCore&&(operation=="candidate.v2.propose"||operation=="candidate.v2.revise")){
                    D.Require(!D.Array(D.MapAt(request,"arguments"),"operationSet").OfType<Map>().Any(op=>
                        D.Text(op,"type").Length>0&&D.Text(op,"type")!="design.same_net_relation"),
                        "candidate.unsupported_operation","Only the registered design same-net operation is admitted.");
                }
                KnowledgeContract.Input(request);
                var rule=KnowledgeContract.Operation(operation);
                var result=RunKnowledge(project,store,revision,operation,rule,request,envelope,issueCore,candidateCore?gate.Managed:null);
                response=D.Obj("ok",true,"code","knowledge.ok","message","Knowledge operation complete.","result",result);
            }catch(Exception error){response=KnowledgeCommand.Failure(error);}
            envelope.Add("status",D.Flag(response,"ok")?"completed":"rejected");
            envelope.Add("code",D.Text(response,"code"));envelope.Add("resultHash",D.Hash(response));
            if(store.ProjectionRecoveryRequired)envelope.Add("projectionRecoveryRequired",true);
            envelope.Add("durationMilliseconds",clock.ElapsedMilliseconds);
            if(!(IsCandidateV2Command(operation)||IsDecisionV2Command(operation)||commitRead)||!reads)store.Audit(envelope);
            response.Add("audit",envelope);
            return response;
        }
    }
    static bool IsCandidateV2Command(string operation){
        return operation.StartsWith("candidate.v2.",StringComparison.Ordinal)||operation=="change_plan.get";
    }
    static bool IsDecisionV2Command(string operation){
        return operation.StartsWith("decision.request.",StringComparison.Ordinal)||operation=="decision.get"||operation=="decision.list"||operation=="change_plan.blob.get";
    }
    static Map RunKnowledge(Project project,KnowledgeStore store,string revision,string operation,Map rule,Map request,Map audit,bool issueCore,ManagedProject candidateAuthority){
        string permission=D.Text(rule,"permission");
        D.Require(permission!="review_orchestrator"&&permission!="review_grant","review.unauthorized",
            "The public file command has no isolated review orchestrator or runtime authority.","operation");
        var args=D.MapAt(request,"arguments");
        if(operation=="issue.open"&&args.ContainsKey("issueType"))permission="issue_core";
        if(operation=="hypothesis.propose"&&args.ContainsKey("hypothesisKind"))permission="issue_core";
        if(operation=="issue.transition"&&issueCore)permission="issue_core";
        if(permission=="issue_core"){
            D.Require(issueCore,operation.StartsWith("hypothesis.",StringComparison.Ordinal)?"hypothesis.unauthorized":"issue.unauthorized",
                "Durable issue and hypothesis writes require the internal Core maintenance context.","operation");
            audit["authorizedPrincipal"]="nrts.issue_core";
        }
        if(permission=="candidate_core"){
            D.Require(candidateAuthority!=null,"candidate.unauthorized","Candidate mutations require trusted maintenance on a registered project.");
            audit["authorizedPrincipal"]="nrts.candidate_core";
            audit["projectInstanceId"]=candidateAuthority.InstanceId;
        }
        var core=new KnowledgeCore(project,store,revision,audit);
        if(permission=="read"){
            var value=core.Dispatch(operation,args);KnowledgeContract.Output(operation,value);
            return store.Receipt(revision,value,null,new Map[0]);
        }
        string key=D.Text(request,"idempotencyKey");
        bool hasRevision=request.ContainsKey("expectedKnowledgeRevision"),hasSequence=request.ContainsKey("expectedKnowledgeSequence");
        D.Require(!(ExactHypothesisMutation(operation)||permission=="candidate_core")||hasSequence,"knowledge.version_required",
            "This mutation requires the explicit expected knowledge sequence.","expectedKnowledgeSequence");
        D.Require(key.Length>0&&(hasRevision||hasSequence)&&request.ContainsKey("expectedProjectRevision"),
            "knowledge.version_required","Mutation requires knowledge revision, project revision, and idempotency key.");
        long expected=D.Int(request,hasSequence?"expectedKnowledgeSequence":"expectedKnowledgeRevision");
        D.Require(!hasRevision||!hasSequence||D.Int(request,"expectedKnowledgeRevision")==expected,
            "knowledge.version_conflict","Expected knowledge revision and sequence must agree.","expectedKnowledgeSequence");
        string projectBase=D.Text(request,"expectedProjectRevision");
        string actor=permission=="issue_core"?"nrts.issue_core":permission=="candidate_core"?"nrts.candidate_core":D.Text(audit,"runId");
        string hash=D.Id("Idempotency",D.Text(audit,"projectId"),actor,permission,operation,args,expected,projectBase);
        var previous=store.Replay(key,hash,D.Hash(new object[]{operation,args}),actor,expected,projectBase);
        if(previous!=null)return previous;
        D.Require(expected==store.Sequence&&projectBase==revision,
            "knowledge.version_conflict","Knowledge or project revision changed. Refresh before retrying.");
        if(permission=="issue_core")core.IssueIdempotencyKey=key;
        if(permission=="candidate_core"){core.CandidateIdempotencyKey=key;core.ManagedProjectInstanceId=candidateAuthority.InstanceId;}
        var result=core.Dispatch(operation,args);KnowledgeContract.Output(operation,result);
        if(permission=="maintenance"){
            D.Require(store.Exists,"knowledge.not_found","There is no existing store to rebuild.");
            store.Materialize(revision);
            return store.Receipt(revision,result,null,new Map[0]);
        }
        D.Require(permission=="workspace"||permission=="issue_core"||permission=="candidate_core","knowledge.forbidden","Command has no workspace authority.");
        if(core.NoMutation)return store.NoChange(key,hash,revision,result);
        return store.Commit(operation,revision,key,hash,audit,core.Records,core.Changes,result,core.DependencyBeforePublication);
    }
}
}
