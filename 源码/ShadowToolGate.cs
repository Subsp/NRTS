using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal static class ShadowToolGate {
    static readonly Lazy<Map> Definition=new Lazy<Map>(()=>(Map)NativeFactJson.Read(File.ReadAllBytes(
        Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"智能体","shadow-tool-contract.json"))));
    internal static string Fingerprint{get{return D.Hash(Definition.Value);}}
    static readonly string[] ReadTools={
        "project.snapshot","facts.query","evidence.get","evidence.search","claim.get","claim.search",
        "claim.assessment.get","claim.assessment.list","review.summary.get","issue.get","issue.list","hypothesis.get",
        "hypothesis.list","hypothesis.revision.get","hypothesis.evidence.list","hypothesis.requirements.list",
        "hypothesis.obligations.get","hypothesis.evaluation.get","dependency.trace","dependency.closure",
        "knowledge.maintenance.preview","candidate.v2.get","candidate.v2.validations","change_plan.get"
    };
    static readonly string[] KnowledgeWrites={"issue.open","hypothesis.propose","hypothesis.revise","hypothesis.activate",
        "hypothesis.evaluate","knowledge.maintenance.refresh"};
    static readonly string[] CandidateWrites={"candidate.v2.propose","candidate.v2.validate"};

    internal static void Fields(Map packet,params string[] names){
        D.Require(packet!=null&&packet.Count==names.Length&&names.All(packet.ContainsKey),
            "shadow.schema","Unexpected or missing shadow envelope fields.");
    }
    internal static Map Permit(string task,string operation,bool synthetic){
        var policy=D.Get(D.MapAt(Definition.Value,"tasks"),task) as Map;
        D.Require(policy!=null,"shadow.task_type","Unknown shadow task type.");
        D.Require(synthetic||!D.Flag(policy,"syntheticOnly"),"shadow.real_read_only","This task requires an isolated synthetic project.");
        var tool=D.Get(D.MapAt(Definition.Value,"tools"),operation) as Map;
        D.Require(tool!=null&&D.Strings(tool,"allowedTaskTypes").Contains(task),"shadow.tool_denied","The tool is unavailable for this task.");
        bool read=ReadTools.Contains(operation);
        bool write=KnowledgeWrites.Contains(operation)||CandidateWrites.Contains(operation);
        if(LocalRead(operation)){
            var rules=D.MapAt(Definition.Value,"localSchemas");
            D.Require(D.Text(tool,"sideEffectClass")=="none"&&rules.ContainsKey(D.Text(tool,"inputSchema"))&&
                rules.ContainsKey(D.Text(tool,"outputSchema")),"shadow.contract_changed","The shadow read schema is unavailable.");
            return tool;
        }
        D.Require(read||write&&synthetic,"shadow.tool_denied","The tool exceeds the authority of this shadow gate.");
        var core=KnowledgeContract.Operation(operation);
        D.Require(read==(D.Text(core,"permission")=="read")&&D.Text(tool,"sideEffectClass")==
                (read?"none":"synthetic_knowledge")&&D.Text(core,"input")==D.Text(tool,"inputSchema")&&
            D.Text(core,"output")==D.Text(tool,"outputSchema"),"shadow.contract_changed","The registered tool differs from its Core contract.");
        return tool;
    }
    internal static void Scope(Map args,string scope,string operation){
        var requested=D.Get(args,"scope");
        if(requested is string)D.Require((string)requested==scope,"shadow.scope","The request is outside the authorized project scope.");
        if(requested is Map)D.Require(D.Text((Map)requested,"projectScope")==scope,"shadow.scope","Issue scope differs from the project scope.");
        if(args.ContainsKey("projectId"))D.Require(D.Text(args,"projectId")==scope,"shadow.scope","Project identity differs from the authorized scope.");
        if(operation=="issue.open")D.Require(requested is Map&&args.ContainsKey("issueType"),"shadow.schema","A scoped durable Issue is required.");
        if(operation=="hypothesis.propose")D.Require(args.ContainsKey("hypothesisKind"),"shadow.schema","A durable Hypothesis is required.");
        if(operation=="dependency.trace")D.Require(args.ContainsKey("recordRef"),"shadow.schema","An exact typed dependency reference is required.");
    }
    internal static void CloseCoreInput(Map args,string schema){
        var definitions=D.MapAt(KnowledgeContract.Contract,"$defs");
        RequireClosed(args,D.MapAt(definitions,schema),definitions);
    }
    static void RequireClosed(object value,Map rule,Map definitions){
        string reference=D.Text(rule,"$ref");
        if(reference.Length!=0){
            RequireClosed(value,D.MapAt(definitions,reference.Substring("#/$defs/".Length)),definitions);
            return;
        }
        var alternatives=D.Maps(rule,"oneOf").ToArray();
        if(alternatives.Length!=0){
            foreach(var candidate in alternatives){
                try{KnowledgeContract.ValidateRule(value,candidate,"shadow.arguments");}
                catch(KnowledgeError error){if(error.Code!="knowledge.schema")throw;continue;}
                RequireClosed(value,candidate,definitions);
                return;
            }
            return;
        }
        var map=value as Map;
        if(map!=null){
            var properties=D.MapAt(rule,"properties");
            foreach(var entry in map){
                D.Require(properties.ContainsKey(entry.Key),"shadow.schema","The B5 input field is not registered.");
                // The Core validates observation fields against the exact obligation requirement registry.
                if(entry.Key=="requiredObservations"&&map.ContainsKey("requirementType"))continue;
                RequireClosed(entry.Value,D.MapAt(properties,entry.Key),definitions);
            }
        }else if(D.Text(rule,"type")=="array"){
            var values=value as System.Collections.IEnumerable;
            if(values!=null)foreach(object item in values)RequireClosed(item,D.MapAt(rule,"items"),definitions);
        }
    }
    internal static bool Candidate(string operation){return CandidateWrites.Contains(operation);}
    internal static bool LocalRead(string operation){
        return operation=="shadow.reference.get"||operation=="shadow.design.context"||operation=="shadow.source.read";
    }
    internal static Map ReadLocal(string operation,Map args,Map tool,Project project,KnowledgeStore store){
        var schemas=D.MapAt(Definition.Value,"localSchemas");
        KnowledgeContract.ValidateRule(args,D.MapAt(schemas,D.Text(tool,"inputSchema")),"shadow.arguments");
        Map value;
        if(operation=="shadow.reference.get"){
            string kind=D.Text(args,"kind"),id=D.Text(args,"id");
            var record=store.Find(id);
            D.Require(record!=null&&D.Text(record,"type")==kind,"reference.not_found","The typed record does not resolve in this project.");
            value=D.Obj("kind",kind,"id",id,"fingerprint",D.Hash(D.MapAt(record,"data")));
        }else if(operation=="shadow.source.read"){
            string doc=D.Text(args,"documentId"),path=project.KnowledgeDocument(doc);
            long start=D.Int(args,"start"),end=D.Int(args,"end");
            D.Require(end>=start&&end-start<16&&!SourceDocument.IsEasyEda(path)&&SourceDocument.HasSourceLines(path),
                "shadow.source_scope","Only short line windows of authorized line-based documents are admitted.");
            var bytes=SourceDocument.ReadSnapshot(path,System.Threading.CancellationToken.None);
            string text=KnowledgeCore.ReadTextWindow(path,bytes,D.Obj("projectionVersion","nrts-source/2","start",start,"end",end));
            value=D.Obj("documentId",doc,"start",start,"end",end,"sha256",NativeFactJson.Hash(bytes),"text",text);
        }else{
            string doc=D.Text(args,"documentId");
            var source=new KnowledgeSource(project);
            string sha=source.Digest(doc);
            var terminals=project.Order.SelectMany(id=>project.Items[id].Part.ports
                .Where(port=>port.dimension==Project.Electric).Select(port=>{
                    var pin=port.nativeTerminal;
                    string state=pin==null?"missing":pin.artifactId==doc?"declared":"other_artifact";
                    Map reference=state=="declared"?D.Obj("artifactId",pin.artifactId,"snapshotId",pin.snapshotId,
                        "memberRef",pin.memberRef,"entityId",pin.entityId):null;
                    return D.Obj("objectId",id,"portId",port.id,"bindingState",state,"reference",reference);
                })).ToArray();
            value=D.Obj("documentId",doc,"sha256",sha,"terminals",terminals);
        }
        KnowledgeContract.ValidateRule(value,D.MapAt(schemas,D.Text(tool,"outputSchema")),"shadow.output");
        return value;
    }
    internal static void Run(string root,string input,string output){
        KnowledgeCommand.ValidatePaths(root,input,output);
        Map response;
        try{
            D.Require(new FileInfo(input).Length<=256*1024,"shadow.input_budget","The shadow request exceeds its limit.");
            response=Project.ExecuteShadowQuery(root,(Map)NativeFactJson.Read(File.ReadAllBytes(input)));
        }catch(KnowledgeError error){response=KnowledgeCommand.Failure(error);}
        catch(Exception){response=KnowledgeCommand.Failure(new KnowledgeError("shadow.io","The shadow query could not be completed."));}
        if(!D.Flag(response,"ok"))Environment.ExitCode=1;
        using(var stream=new FileStream(output,FileMode.CreateNew,FileAccess.Write,FileShare.None))
        using(var writer=new StreamWriter(stream,new UTF8Encoding(false)))writer.WriteLine(D.Json(response));
    }
}
public partial class Project {
    internal static Map ExecuteShadowQuery(string root,Map packet){
        return ExecuteShadow(root,packet,false);
    }
#if NRTS_SHADOW_FIXTURE
    internal static Map ExecuteSyntheticShadowFixture(string root,Map packet){
        return ExecuteShadow(root,packet,true);
    }
#endif
    static Map ExecuteShadow(string root,Map packet,bool synthetic){
        root=KnowledgeStore.ValidateRoot(root);
        using(var gate=new ProjectGate(root)){
            D.Require(!synthetic||gate.Managed!=null,"shadow.synthetic_registration","The synthetic fixture must be registered.");
            var project=new Project(root);
            D.Require(String.IsNullOrEmpty(project.LinkDiagnostic),"knowledge.project_busy","The project graph is quarantined.");
            string instance=gate.Managed!=null?gate.Managed.InstanceId:
                D.Id("ShadowReadProject/1",D.Text(ManagedProject.RegistrationEntry(root,"",project.RootId),"rootIdentity"),project.RootId);
            string revision=project.AgentRevision(),scope=project.RootId;
            var store=new KnowledgeStore(root,scope);
            if(D.Text(packet,"kind")=="describe"){
                ShadowToolGate.Fields(packet,"kind");
                return D.Obj("ok",true,"value",D.Obj("projectInstanceId",instance,"projectRevisionFingerprint",revision,
                    "issueScope",scope,"synthetic",synthetic,"knowledgeSequence",store.Sequence,"registryFingerprint",ShadowToolGate.Fingerprint));
            }
            ShadowToolGate.Fields(packet,"kind","taskType","toolId","arguments","projectInstanceId","projectRevisionFingerprint",
                "issueScope","agentRunId","toolCallId","knowledgeSequence");
            D.Require(D.Text(packet,"kind")=="invoke"&&D.Digest(D.Text(packet,"agentRunId"))&&D.Digest(D.Text(packet,"toolCallId"))&&
                D.Get(packet,"arguments") is Map,"shadow.schema","Invalid tool invocation envelope.");
            D.Require(D.Text(packet,"projectInstanceId")==instance&&D.Text(packet,"issueScope")==scope,"shadow.scope","The project instance or scope has changed.");
            D.Require(D.Text(packet,"projectRevisionFingerprint")==revision,"shadow.stale","The pinned project revision changed.");
            string operation=D.Text(packet,"toolId"),run=D.Text(packet,"agentRunId"),call=D.Text(packet,"toolCallId");
            var tool=ShadowToolGate.Permit(D.Text(packet,"taskType"),operation,synthetic);
            var args=D.MapAt(packet,"arguments");
            ShadowToolGate.Scope(args,scope,operation);
            var audit=D.Obj("runId",run,"toolInvocationId",call,"toolVersion","knowledge/1","toolRegistryVersion","knowledge/1",
                "toolSchemaHash",KnowledgeContract.Fingerprint);
            var request=D.Obj("protocolVersion",1,"operation",operation,"arguments",args,"audit",audit);
            bool read=D.Text(tool,"sideEffectClass")=="none";
            if(!read){
                long sequence=D.Int(packet,"knowledgeSequence");
                D.Require(synthetic&&sequence>=0,"shadow.schema","Shadow mutations require the observed knowledge sequence.");
                request["expectedKnowledgeSequence"]=sequence;
                request["expectedProjectRevision"]=revision;
                request["idempotencyKey"]=D.Id("ShadowCall/1",instance,run,call);
            }
            Map result;
            if(ShadowToolGate.LocalRead(operation)){
                result=store.Receipt(revision,ShadowToolGate.ReadLocal(operation,args,tool,project,store),null,new Map[0]);
            }else if(read){
                KnowledgeContract.Input(request);
                ShadowToolGate.CloseCoreInput(args,D.Text(tool,"inputSchema"));
                var core=new KnowledgeCore(project,store,revision,audit);
                var value=core.Dispatch(operation,args);
                KnowledgeContract.Output(operation,value);
                result=store.Receipt(revision,value,null,new Map[0]);
            }else{
                KnowledgeContract.Input(request);
                ShadowToolGate.CloseCoreInput(args,D.Text(tool,"inputSchema"));
                var receipt=ShadowToolGate.Candidate(operation)?ExecuteCandidateMaintenance(root,request):ExecuteIssueMaintenance(root,request);
                if(!D.Flag(receipt,"ok"))return D.Obj("ok",false,"code",D.Text(receipt,"code"));
                result=D.MapAt(receipt,"result");
            }
            D.Require(Encoding.UTF8.GetByteCount(D.Json(result))<=D.Int(tool,"maxOutputBytes"),
                read?"shadow.output_budget":"shadow.mutation_receipt_unavailable","The tool result exceeds its output budget.");
            return D.Obj("ok",true,"result",result);
        }
    }
}
}
