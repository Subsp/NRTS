using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed class IndependentReviewRuntime {
    readonly string root;
    readonly Func<DateTimeOffset> clock;
    readonly Func<Map,Map> backend;
    internal IndependentReviewRuntime(string root,Func<DateTimeOffset> clock,Func<Map,Map> backend){
        this.root=root;this.clock=clock;this.backend=backend;
    }
    internal Map Issue(string revision,string projectRevision,ReviewProfile profile,out ReviewLease lease,ReviewActivation activation=null){
        ReviewLease granted=null;
        var assignment=Project.ReviewTransaction(root,"review.assignment.create",revision,
            core=>core.IssueReview(revision,projectRevision,profile,clock(),out granted,activation));
        lease=granted;
        return assignment;
    }
    internal void Revoke(string id){Project.ReviewTransaction(root,"review.assignment.revoke",id,core=>core.RevokeReview(id,clock()));}
    internal Map Start(ReviewLease lease,ReviewProfile profile){
        return Invoke(lease,"review.run.start",core=>core.StartReview(lease,clock(),profile));
    }
    internal Map Read(ReviewLease lease,string id,out string content){
        string text=null;
        var result=Invoke(lease,"review.run.record_read_event",core=>core.RecordReviewRead(lease,clock(),id,out text));
        content=text;
        return result;
    }
    internal Map Tool(ReviewLease lease,string tool,string read){
        return Invoke(lease,"review.run.record_tool_invocation",core=>core.RecordReviewTool(lease,clock(),tool,read));
    }
    internal Map RecordModel(ReviewLease lease,Map observation){
        return Invoke(lease,"review.run.record_model_invocation",core=>core.RecordReviewModel(lease,clock(),observation));
    }
    internal Map Finish(ReviewLease lease,string errorCode=null){
        return Invoke(lease,"review.run.finish",core=>core.FinishReview(lease,clock(),errorCode));
    }
    internal Map Submit(ReviewLease lease,Map binding,Map result){
        return Invoke(lease,"review.opinion.submit",core=>core.SubmitReview(lease,clock(),binding,result));
    }
    Map Invoke(ReviewLease lease,string operation,Func<KnowledgeCore,Map> action){
        return Project.ReviewTransaction(root,operation,lease==null?null:lease.AssignmentId,action);
    }
    internal static Map Binding(Map a){
        return D.Obj("claimRevisionId",D.Text(a,"claimRevisionId"),"claimRevisionFingerprint",D.Text(a,"claimRevisionFingerprint"),
            "evidenceSetFingerprint",D.Text(a,"evidenceSetFingerprint"));
    }
    internal Map Execute(string revision,string expectedProject,ReviewProfile profile,ReviewActivation activation=null){
        ReviewLease lease;
        var assignment=Issue(revision,expectedProject,profile,out lease,activation);
        var start=Start(lease,profile);
        var records=new List<Map>();
        var content=new List<Map>();
        try{
            foreach(var allowed in D.Maps(assignment,"allowedSourceRefs")){
                string evidenceId=D.Text(allowed,"evidenceId"),body;
                var read=Read(lease,evidenceId,out body);
                Tool(lease,ReviewProfile.ReadTool,D.Text(read,"readEventId"));
                records.Add(read);
                content.Add(D.Obj("evidenceId",evidenceId,"sourceKind",D.Text(read,"sourceKind"),"contentHash",D.Text(read,"contentHash"),"content",body,
                    "allowedUses",D.Maps(start,"evidenceLinks").Where(l=>D.Text(l,"evidenceId")==evidenceId)
                        .Select(l=>D.Obj("role",D.Text(l,"role"),"obligation",D.Text(l,"obligation"))).ToArray()));
            }
            var seconds=(int)Math.Floor((ReviewCrypto.Time(assignment,"expiresAt")-clock()).TotalSeconds);
            D.Require(seconds>0,"review.grant_expired","No authorized provider time remains.","grant");
            var job=D.Obj("schemaVersion",1,"prompt",profile.Prompt,"promptSha256",D.Text(assignment,"promptSha256"),
                "toolRegistrySha256",D.Text(assignment,"toolRegistrySha256"),"inputFingerprint",D.Text(assignment,"inputFingerprint"),
                "executionInputFingerprint",KnowledgeCore.ReviewExecutionInput(assignment,records),
                "provider",D.Text(assignment,"provider"),"requestedModel",D.Text(assignment,"requestedModel"),
                "timeoutSeconds",seconds,"maxOutputBytes",D.Int(profile.Budget,"maxOutputBytes"),
                "context",D.Obj("statement",D.Get(start,"statement"),"scope",D.Get(start,"scope"),"sources",content.ToArray()));
            var observation=backend(job);
            RecordModel(lease,observation);
            Finish(lease);
            return Submit(lease,Binding(assignment),D.MapAt(observation,"output"));
        }catch(Exception ex){
            var error=ex as KnowledgeError;
            try{Finish(lease,error==null?"review.backend_failed":error.Code);}
            catch(KnowledgeError){/* A terminal run or expired grant has its own audit. */}
            throw;
        }
    }
}
internal static class InstalledReviewOrchestrator {
    // Trusted application entry point. It never accepts profiles, provider
    // observations or a capability from a model or file-command packet.
    internal static Map Run(string projectRoot,ReviewActivation activation){
        return new IndependentReviewRuntime(projectRoot,()=>DateTimeOffset.UtcNow,InvokeInstalledWorker)
            .Execute(activation.RevisionId,activation.ProjectRevision,ReviewProfile.Installed(activation.ProfileId),activation);
    }
    static Map InvokeInstalledWorker(Map job){
        string worker=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"智能体","review_runtime.py");
        var start=new ProcessStartInfo(SourceDocument.PythonRuntime(),"-I -B "+TopologyTask.Quote(worker)){
            UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,
            WorkingDirectory=AppDomain.CurrentDomain.BaseDirectory,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
        try{
            var output=OwnedProcess.Run(start,Encoding.UTF8.GetBytes(D.Json(job)),CancellationToken.None,
                checked((int)D.Int(job,"timeoutSeconds")*1000));
            return (Map)NativeFactJson.Read(output);
        }catch(Exception ex){
            if(ex is TimeoutException)throw new KnowledgeError("review.backend_timeout","The provider exceeded the authorized timeout.");
            throw new KnowledgeError("review.backend_failed","The installed isolated provider did not complete.");
        }
    }
}
}
