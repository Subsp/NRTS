using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed class FakeReviewBackend {
    internal const string Support="The fixture record confirms that A and B designate the same modelled entity.";
    internal const string Counter="The fixture record explicitly uses A and B for two different modelled entities.";
    internal const string PrivateMarker="PRIVATE_OTHER_OPINION_DO_NOT_SUPPLY";
    readonly Map output;
    readonly string actual;
    internal FakeReviewBackend(Map output,string actual="mock-sol"){this.output=output;this.actual=actual;}
    internal Map Run(Map payload){
        Check(!D.Json(payload).Contains(PrivateMarker),"A prior review leaked into this runtime.");
        var context=D.MapAt(payload,"context");
        Check(D.Maps(context,"sources").Any(),"Backend did not receive authorized source content.");
        return D.Obj("actualModel",actual,"requestedModel",D.Get(payload,"requestedModel"),"provider",D.Get(payload,"provider"),
            "inputFingerprint",D.Get(payload,"inputFingerprint"),"executionInputFingerprint",D.Get(payload,"executionInputFingerprint"),
            "promptSha256",D.Get(payload,"promptSha256"),"toolRegistrySha256",D.Get(payload,"toolRegistrySha256"),
            "finishReason","completed","output",output);
    }
    internal static void Check(bool ok,string message){if(!ok)throw new Exception(message);}
}
internal sealed class TrustedReviewRegression {
    const string Scope="fixture";
    readonly string root;
    readonly Map results=D.Obj();
    readonly string eSupport,eAgainst,contextEvidence,unlinked;
    readonly ReviewProfile profileA,profileB;
    DateTimeOffset now=DateTimeOffset.UtcNow;
    string disputedRevision,disputedOpinion,secretChecked;
    Map fixtureResult;
    TrustedReviewRegression(string root){
        this.root=root;
        profileA=Profile("test.evidence-led");
        profileB=Profile("test.scope-led");
        eSupport=Capture("doc-1",1);
        eAgainst=Capture("doc-1",2);
        contextEvidence=Capture("doc-2",1);
        unlinked=Capture("doc-2",2);
    }
    static void Check(bool ok,string message){FakeReviewBackend.Check(ok,message);}
    static void Fails(string code,Action action){
        try{action();}
        catch(KnowledgeError ex){Check(ex.Code==code,"Expected "+code+", received "+ex.Code+": "+ex.Message);return;}
        throw new Exception("Expected rejection "+code);
    }
    static ReviewProfile Profile(string id){
        string prompt="Independent synthetic review instructions for "+id+".";
        return new ReviewProfile(D.Obj("reviewerProfileId",id,"profileVersion",1,"role","independent_agent",
            "promptId",id+".prompt","promptVersion",1,"promptSha256",ReviewCrypto.TextHash(prompt),"toolRegistryVersion","test/1",
            "toolRegistrySha256",D.Hash("isolated-test-registry"),"scopePolicy","claim_revision_evidence","allowedTools",new[]{ReviewProfile.ReadTool},
            "allowedSourceKinds",new[]{"text_span"},"allowedDocumentRefs",new string[0],"provider","fake/fixture",
            "requestedModel","mock-sol","modelPolicyId","fixed-test/1","fixedModel",true,
            "budget",D.Obj("timeoutSeconds",120,"maxReads",8,"maxReadBytes",16384,"maxToolCalls",8,"maxOutputBytes",8192),"enabled",true),prompt);
    }
    Map Packet(string op,Map args,Map basis){
        var request=D.Obj("protocolVersion",1,"operation",op,"arguments",args,"audit",
            D.Obj("runId","review-regression-public","toolInvocationId",Guid.NewGuid().ToString("N"),"toolVersion","knowledge/1",
                "toolRegistryVersion","knowledge/1","toolSchemaHash",KnowledgeContract.Fingerprint));
        if(basis!=null){
            request["expectedKnowledgeRevision"]=D.Get(basis,"knowledgeRevision");
            request["expectedProjectRevision"]=D.Get(basis,"projectRevision");
            request["idempotencyKey"]=Guid.NewGuid().ToString("N");
        }
        return request;
    }
    Map Call(string op,Map arguments,bool mutation=false){
        Map basis=null;
        if(mutation)basis=Receipt("project.snapshot",D.Obj(),null);
        return D.MapAt(Receipt(op,arguments,basis),"value");
    }
    Map Receipt(string op,Map arguments,Map basis){
        var answer=Project.ExecuteKnowledge(root,Packet(op,arguments,basis));
        if(!D.Flag(answer,"ok"))throw new KnowledgeError(D.Text(answer,"code"),D.Text(answer,"message"),D.Text(D.MapAt(answer,"details"),"field"));
        return D.MapAt(answer,"result");
    }
    string ProjectVersion(){return D.Text(Receipt("project.snapshot",D.Obj(),null),"projectRevision");}
    string Capture(string doc,int line){
        var read=Call("evidence.read",D.Obj("sourceKind","text_span","scope",Scope,"artifactId",doc,
            "locator",D.Obj("projectionVersion","nrts-source/2","start",line,"end",line)),true);
        var ev=Call("evidence.register",D.Obj("sourceKind","text_span","scope",Scope,"sourceRef",D.Get(read,"sourceRef"),
            "locator",D.Get(read,"locator"),"contentHash",D.Get(read,"contentHash"),"readEventRef",D.Get(read,"readEventId")),true);
        return D.Text(ev,"evidenceId");
    }
    static Map Link(string id,string role){return D.Obj("evidenceId",id,"role",role,"obligation","identity_correspondence");}
    Map Claim(string which){
        var configured=D.Obj("projectScope",Scope,"engineeringStage","designed","designSnapshotRefs",new object[0],
            "configuration",D.Obj("state","unknown"),"conditions",new object[0]);
        var statement=D.Obj("subject",D.Obj("kind","project_object","id","a"),"predicate",D.Obj("id","identity.same_entity","version",1),
            "object",D.Obj("kind","project_object","id","b"),"qualifiers",D.Obj("fixtureCase",which));
        return Call("claim.propose",D.Obj("statement",statement,"scope",configured,
            "evidenceLinks",new[]{Link(eSupport,"supports"),Link(eAgainst,"contradicts"),Link(contextEvidence,"context")}),true);
    }
    static string Revision(Map claim){return D.Text(D.MapAt(claim,"head"),"claimRevisionId");}
    Map ViewSummary(string revision){return Call("review.summary.get",D.Obj("claimRevisionId",revision,"scope",Scope));}
    string Summary(string revision){return D.Text(ViewSummary(revision),"status");}
    Map Output(string verdict,bool partial=false,string id=null,string quote=null){
        string relation=verdict=="contradicted"?"contradicts":"supports";
        string ev=id??(relation=="supports"?eSupport:eAgainst),citation=quote??(relation=="supports"?FakeReviewBackend.Support:FakeReviewBackend.Counter);
        var f=D.Obj("evidenceId",ev,"relation",relation,"obligation","identity_correspondence","coverage",partial?"partial":"direct",
            "quote",citation,"explanation","Synthetic first-hand source for the exact fixture.");
        return D.Obj("verdict",verdict,"rationale",FakeReviewBackend.PrivateMarker,"evidenceRefs",new[]{ev},"findings",new[]{f});
    }
    IndependentReviewRuntime Runtime(Map output,string actual="mock-sol"){
        return new IndependentReviewRuntime(root,()=>now,new FakeReviewBackend(output,actual).Run);
    }
    Map Execute(string revision,ReviewProfile profile,string verdict){
        return Runtime(Output(verdict)).Execute(revision,ProjectVersion(),profile);
    }
    sealed class Pending {
        internal Map Assignment,Output;
        internal ReviewLease Lease;
        internal IndependentReviewRuntime Runtime;
        internal readonly List<Map> Reads=new List<Map>();
    }
    Pending Begin(string revision,Map output,ReviewProfile profile=null){
        var runtime=Runtime(output);
        ReviewLease lease;
        var assignment=runtime.Issue(revision,ProjectVersion(),profile??profileA,out lease);
        runtime.Start(lease,profile??profileA);
        return new Pending{Runtime=runtime,Lease=lease,Assignment=assignment,Output=output};
    }
    void Read(Pending p,string evidence,bool recordTool=true){
        string text;
        var read=p.Runtime.Read(p.Lease,evidence,out text);
        p.Reads.Add(read);
        if(recordTool)p.Runtime.Tool(p.Lease,ReviewProfile.ReadTool,D.Text(read,"readEventId"));
    }
    Map Observation(Pending p,string actual="mock-sol"){
        var a=p.Assignment;
        return D.Obj("provider",D.Text(a,"provider"),"requestedModel",D.Text(a,"requestedModel"),"actualModel",actual,
            "promptSha256",D.Text(a,"promptSha256"),"toolRegistrySha256",D.Text(a,"toolRegistrySha256"),"inputFingerprint",D.Text(a,"inputFingerprint"),
            "executionInputFingerprint",KnowledgeCore.ReviewExecutionInput(a,p.Reads),"finishReason","completed","output",p.Output);
    }
    void Prepare(Pending p,string actual="mock-sol"){
        foreach(var allowed in D.Maps(p.Assignment,"allowedSourceRefs"))Read(p,D.Text(allowed,"evidenceId"));
        p.Runtime.RecordModel(p.Lease,Observation(p,actual));
        p.Runtime.Finish(p.Lease);
    }
    Map Submit(Pending p){return p.Runtime.Submit(p.Lease,IndependentReviewRuntime.Binding(p.Assignment),p.Output);}
    void Case(string id,Action action){action();results[id]="PASS";}
    Map SignedReview(Map claim){
        string rev=Revision(claim);
        var check=Call("claim.validate",D.Obj("claimRevisionId",rev));
        var payload=D.Obj("schemaVersion",1,"requestId",D.Hash("synthetic-launch"),"orchestratorKeyId","fixture-signer","projectId",Scope,
            "projectRootFingerprint",ReviewActivation.RootFingerprint(root),"projectRevisionFingerprint",ProjectVersion(),
            "claimRevisionId",rev,"claimRevisionFingerprint",D.Id("ReviewRevision/1",D.MapAt(claim,"head")),
            "evidenceSetFingerprint",D.Text(check,"evidenceSetFingerprint"),"reviewerProfileId",profileA.Id,
            "reviewerProfileFingerprint",profileA.Fingerprint,"issuedAt",ReviewCrypto.Timestamp(now),"expiresAt",ReviewCrypto.Timestamp(now.AddMinutes(1)));
        using(var signer=new RSACryptoServiceProvider(2048,new CspParameters(24))){
            signer.PersistKeyInCsp=false;
            var pub=signer.ExportParameters(false);
            var key=D.Obj("keyId","fixture-signer","modulus",Convert.ToBase64String(pub.Modulus),"exponent",Convert.ToBase64String(pub.Exponent),
                "allowedProfiles",new[]{profileA.Id},"enabled",true);
            var packet=D.Obj("keyId","fixture-signer","authorization",payload,
                "signature",Convert.ToBase64String(signer.SignData(Encoding.UTF8.GetBytes(D.Json(payload)),"SHA256")));
            var tampered=new Map(payload);tampered["claimRevisionId"]=D.Hash("different-claim");
            var forged=new Map(packet);forged["authorization"]=tampered;
            Fails("review.orchestrator_signature",()=>ReviewActivation.Verify(root,forged,new[]{key},now));
            Fails("review.activation_time",()=>ReviewActivation.Verify(root,packet,new[]{key},now.AddMinutes(2)));
            var activation=ReviewActivation.Verify(root,packet,new[]{key},now);
            var runtime=Runtime(Output("supported"));
            var opinion=runtime.Execute(rev,ProjectVersion(),profileA,activation);
            Fails("review.activation_replayed",()=>runtime.Execute(rev,ProjectVersion(),profileA,activation));
            return opinion;
        }
    }

    Map Run(){
        Case("T01",()=>{
            var claim=Claim("single");
            string rev=Revision(claim);
            Check(Summary(rev)=="not_reviewed","An empty claim already has a review.");
            var opinion=SignedReview(claim);
            Check(D.Text(opinion,"verdict")=="supported"&&Summary(rev)=="awaiting_independent_review","Single review did not await independent agreement.");
        });
        Case("T02",()=>{
            string rev=Revision(Claim("agree-support"));
            Execute(rev,profileA,"supported");Execute(rev,profileB,"supported");
            Check(Summary(rev)=="provisionally_supported","Independent support not recognized.");
        });
        Case("T03",()=>{
            string rev=Revision(Claim("agree-counter"));
            Execute(rev,profileA,"contradicted");Execute(rev,profileB,"contradicted");
            Check(Summary(rev)=="provisionally_contradicted","Independent direct counterevidence not recognized.");
            var partial=Begin(Revision(Claim("weak-counter")),Output("contradicted",true));
            Prepare(partial);
            Fails("review.direct_evidence_required",()=>Submit(partial));
            var forged=Begin(Revision(Claim("mistaken-quote")),Output("contradicted",quote:"Fabricated counterevidence."));
            Prepare(forged);
            Fails("review.quote_mismatch",()=>Submit(forged));
        });
        Case("T04",()=>{
            disputedRevision=Revision(Claim("disputed"));
            var a=Execute(disputedRevision,profileA,"supported");var b=Execute(disputedRevision,profileB,"contradicted");
            var summary=ViewSummary(disputedRevision);
            disputedOpinion=D.Text(a,"opinionId");
            Check(D.Text(summary,"status")=="disputed"&&D.Int(summary,"independentReviewerCount")==2,"Review conflict not recognized.");
            Check(D.Strings(summary,"opinionRefs").SequenceEqual(new[]{disputedOpinion,D.Text(b,"opinionId")}),"Conflicting opinions were not both preserved.");
            foreach(var reviewer in D.Maps(summary,"reviewers"))
                Check(D.Text(reviewer,"actualModel")=="mock-sol"&&D.Text(reviewer,"provider")=="fake/fixture","Actual model attribution lost.");
            fixtureResult=D.Obj("revision",disputedRevision,"opinionId",disputedOpinion,"summary",summary);
        });
        Case("T05",()=>{
            string rev=Revision(Claim("inconclusive"));
            Execute(rev,profileA,"supported");Execute(rev,profileB,"inconclusive");
            Check(Summary(rev)=="inconclusive","Inconclusive review incorrectly strengthened or contradicted another opinion.");
        });
        Case("T06",()=>{
            string rev=Revision(Claim("same-profile"));
            var first=Begin(rev,Output("supported"));
            ReviewLease second;
            Fails("review.profile_duplicate",()=>first.Runtime.Issue(rev,ProjectVersion(),profileA,out second));
            Prepare(first);Submit(first);
            Fails("review.profile_duplicate",()=>first.Runtime.Issue(rev,ProjectVersion(),profileA,out second));
            Check(Summary(rev)=="awaiting_independent_review","Same profile satisfied reviewer count.");
        });
        Case("T07",()=>{
            var claim=Claim("stale-head");string rev=Revision(claim);
            var historical=Execute(rev,profileA,"supported");
            var pending=Begin(rev,Output("supported"),profileB);
            Prepare(pending);
            var next=Call("claim.revise",D.Obj("claimId",D.Text(D.MapAt(claim,"claim"),"claimId"),"expectedHeadRevisionId",rev,
                "evidenceLinks",D.Get(D.MapAt(claim,"head"),"evidenceLinks"),"premiseClaimRevisionRefs",new object[0],
                "rationale","Revised independent basis.","changeReason","Synthetic revision progression"),true);
            Fails("review.revision_stale",()=>Submit(pending));
            Check(Summary(D.Text(next,"claimRevisionId"))=="not_reviewed"&&Summary(rev)=="stale","Old opinion counted for new revision.");
            Check(D.Text(Call("review.opinion.get",D.Obj("id",D.Text(historical,"opinionId"),"scope",Scope)),"validity")=="stale",
                "Old revision history was not preserved.");
        });
        Case("T09",()=>{
            var pending=Begin(Revision(Claim("one-use")),Output("supported"));
            Prepare(pending);Submit(pending);
            secretChecked=pending.Lease.Token;
            Fails("review.grant_consumed",()=>Submit(pending));
        });
        Case("T10",()=>{
            var expires=Begin(Revision(Claim("expires")),Output("supported"));
            var before=now;now=now.AddMinutes(3);
            Fails("review.grant_expired",()=>Submit(expires));
            now=before;
            var revoked=Begin(Revision(Claim("revoked")),Output("supported"));
            revoked.Runtime.Revoke(revoked.Lease.AssignmentId);
            Fails("review.grant_revoked",()=>Submit(revoked));
        });
        Case("T11",()=>{
            Fails("review.profile_unknown",()=>ReviewProfile.Installed("bogus"));
            Check(ReviewProfile.Installed("review.evidence-led").Id=="review.evidence-led","Release profile is not registered.");
            string rev=Revision(Claim("wrong-profile"));
            var runtime=Runtime(Output("supported"));ReviewLease lease;
            runtime.Issue(rev,ProjectVersion(),profileA,out lease);
            Fails("review.integrity_mismatch",()=>runtime.Start(lease,profileB));
            runtime.Start(lease,profileA);
            var stolen=new ReviewLease(lease.AssignmentId,lease.GrantId,D.Hash("foreign-run"),lease.Token);
            Fails("review.grant_invalid",()=>runtime.Submit(stolen,D.Obj(),D.Obj()));
            var fake=new ReviewLease(lease.AssignmentId,lease.GrantId,lease.RunId,ReviewCrypto.Token());
            Fails("review.grant_invalid",()=>runtime.Submit(fake,D.Obj(),D.Obj()));
            Fails("review.unauthorized",()=>Call("review.assignment.create",D.Obj("claimRevisionId",rev,"reviewerProfileId",profileA.Id),true));
            Fails("review.unauthorized",()=>Call("review.run.start",D.Obj("reviewAssignmentId",lease.AssignmentId,
                "agentRunId",lease.RunId,"grantId",lease.GrantId),true));
        });
        Case("T12",()=>{
            foreach(string actual in new[]{"different-provider-model",null}){
                var pending=Begin(Revision(Claim(actual??"unknown-model")),Output("supported"));
                Prepare(pending,actual);
                Fails("review.model_identity",()=>Submit(pending));
            }
        });
        Case("T13",()=>{
            var pending=Begin(Revision(Claim("changed-digests")),Output("supported"));
            Read(pending,eSupport);
            foreach(string field in new[]{"promptSha256","toolRegistrySha256","executionInputFingerprint"}){
                var altered=Observation(pending);altered[field]=D.Hash("forged-"+field);
                Fails("review.integrity_mismatch",()=>pending.Runtime.RecordModel(pending.Lease,altered));
            }
            pending.Runtime.RecordModel(pending.Lease,Observation(pending));
            pending.Runtime.Finish(pending.Lease);
            foreach(string field in new[]{"claimRevisionId","claimRevisionFingerprint","evidenceSetFingerprint"}){
                var binding=IndependentReviewRuntime.Binding(pending.Assignment);binding[field]=D.Hash("forged-"+field);
                Fails("review.integrity_mismatch",()=>pending.Runtime.Submit(pending.Lease,binding,pending.Output));
            }
            Fails("review.output_mismatch",()=>pending.Runtime.Submit(pending.Lease,IndependentReviewRuntime.Binding(pending.Assignment),Output("contradicted")));
        });
        Case("T14",()=>{
            var pending=Begin(Revision(Claim("empty-read")),Output("supported"));
            Fails("review.read_required",()=>pending.Runtime.RecordModel(pending.Lease,Observation(pending)));
            Fails("reference.not_found",()=>pending.Runtime.Tool(pending.Lease,ReviewProfile.ReadTool,D.Hash("invented-read")));
            Read(pending,eAgainst);
            pending.Runtime.RecordModel(pending.Lease,Observation(pending));pending.Runtime.Finish(pending.Lease);
            Fails("review.read_required",()=>Submit(pending));
        });
        Case("T15",()=>{
            var pending=Begin(Revision(Claim("scope")),Output("supported"));
            string content;
            Fails("review.source_unauthorized",()=>pending.Runtime.Read(pending.Lease,unlinked,out content));
            Fails("review.source_unauthorized",()=>pending.Runtime.Read(pending.Lease,D.Hash("outside-project"),out content));
            Read(pending,eSupport);
            Fails("review.tool_unauthorized",()=>pending.Runtime.Tool(pending.Lease,"shell",D.Text(pending.Reads[0],"readEventId")));
            Fails("reference.cross_project",()=>Call("review.opinion.get",D.Obj("id",disputedOpinion,"scope","a")));
            Fails("reference.cross_project",()=>Call("review.summary.get",D.Obj("claimRevisionId",disputedRevision,"scope","a")));
        });
        Case("T16",()=>{
            var arg=D.Obj("claimRevisionId",disputedRevision,"assessmentMethod","deterministic_rule","policyId","nrts-claim/2","verdict","supported");
            Fails("knowledge.schema",()=>Call("claim.assess",arg,true));
            arg.Remove("verdict");arg["assessmentMethod"]="agent_review";
            Fails("assessment.unauthorized",()=>Call("claim.assess",arg,true));
        });
        Case("T17",()=>{
            var arg=D.Obj("claimRevisionId",disputedRevision,"assessmentMethod","human_review","policyId","nrts-claim/2");
            Fails("assessment.unauthorized",()=>Call("claim.assess",arg,true));
            foreach(string command in new[]{"human_review.submit","decision.create","project.commit"})
                Fails("knowledge.operation_unknown",()=>Call(command,D.Obj(),true));
        });
        Case("T18",()=>{
            var pending=Begin(Revision(Claim("missing-tool")),Output("supported"));
            Read(pending,eSupport,false);
            Fails("review.run_incomplete",()=>pending.Runtime.RecordModel(pending.Lease,Observation(pending)));
            Fails("review.run_incomplete",()=>Submit(pending));
            pending.Runtime.Finish(pending.Lease,"review.backend_failed");
            Fails("review.run_incomplete",()=>Submit(pending));
        });
        Case("T19",()=>{
            var pending=Begin(Revision(Claim("concurrent")),Output("supported"));Prepare(pending);
            Func<string> compete=()=>{
                try{Submit(pending);return "accepted";}
                catch(KnowledgeError error){return error.Code;}
            };
            var contenders=new[]{Task.Run(compete),Task.Run(compete)};
            Task.WaitAll(contenders);
            Check(contenders.Select(t=>t.Result).OrderBy(x=>x).SequenceEqual(new[]{"accepted","review.grant_consumed"}),"Concurrent submission was not serialized.");
            var page=Call("review.opinion.list",D.Obj("claimRevisionId",D.Text(pending.Assignment,"claimRevisionId"),"scope",Scope));
            Check(D.Int(page,"total")==1,"An assignment produced multiple opinions.");
        });
        Case("T20",()=>{
            var first=ViewSummary(disputedRevision);
            string index=Path.Combine(root,".nrts","knowledge","v1","indexes","dependencies.json");
            File.Delete(index);
            Call("store.rebuild_indexes",D.Obj(),true);
            Check(D.Json(ViewSummary(disputedRevision))==D.Json(first),"Rebuilt review summary differs from committed opinions and events.");
        });
        Case("T22",()=>{
            string revision=Revision(Claim("deterministic-separate"));
            var deterministic=Call("claim.assess",D.Obj("claimRevisionId",revision,"assessmentMethod","deterministic_rule","policyId","nrts-claim/2"),true);
            Execute(revision,profileA,"supported");Execute(revision,profileB,"contradicted");
            var stored=Call("claim.assessment.get",D.Obj("id",D.Text(deterministic,"assessmentId")));
            Check(D.Text(stored,"verdict")=="inconclusive"&&D.Text(stored,"reviewerPrincipal")=="nrts.core"&&
                D.Text(stored,"validity")=="current"&&Summary(revision)=="disputed",
                "Model opinions interfered with the Core rule or previous assessment query.");
        });
        Case("T08",()=>{
            string rev=Revision(Claim("stale-evidence"));
            Execute(rev,profileA,"supported");
            var pending=Begin(rev,Output("contradicted"),profileB);Prepare(pending);
            Call("evidence.verify",D.Obj("id",eSupport),true);
            Fails("review.evidence_stale",()=>Submit(pending));
            Check(Summary(rev)=="stale","Old evidence set opinion counted as current.");
        });
        Case("T21",()=>{
            string rev=Revision(Claim("stale-source"));
            var a=Execute(rev,profileA,"supported");
            var open=Begin(rev,Output("contradicted"),profileB);
            Prepare(open);
            string metadata=Path.Combine(root,"对象.json");
            byte[] exact=File.ReadAllBytes(metadata);
            File.WriteAllText(metadata,Encoding.UTF8.GetString(exact).Replace("Workcell","Renamed fixture"));
            Fails("review.project_changed",()=>Submit(open));
            File.WriteAllBytes(metadata,exact);
            File.AppendAllText(Path.Combine(root,"design.txt"),"Synthetic source change.\n");
            Fails("review.evidence_stale",()=>Submit(open));
            Check(Summary(rev)=="stale","Updated source preserved old review fitness.");
            Check(D.Text(Call("review.opinion.get",D.Obj("id",D.Text(a,"opinionId"),"scope",Scope)),"validity")=="stale",
                "Historical opinion is not queryable.");
        });
        string journal=Path.Combine(root,".nrts","knowledge","v1");
        Check(!Directory.GetFiles(journal,"*.json",SearchOption.AllDirectories).Any(f=>File.ReadAllText(f).Contains(secretChecked)),
            "A plaintext grant was retained.");
        return D.Obj("cases",results,"disputedFixture",fixtureResult);
    }
    internal static void Main(string[] args){
        try{
            var fixture=new TrustedReviewRegression(args[0]);
            var results=args.Length>2&&args[2]=="evaluation-inputs"?fixture.EvaluationInputs():
                args.Length>2&&args[2]=="dependency-inputs"?fixture.DependencyInputs():
                args.Length>2&&args[2]=="shadow-dispute"?fixture.ShadowDispute():fixture.Run();
            File.WriteAllText(args[1],D.Json(results)+"\n");
        }catch(Exception ex){Console.Error.WriteLine(ex);Environment.ExitCode=1;}
    }
    Map ShadowDispute(){
        var claim=Claim("shadow-dispute");
        string revision=Revision(claim);
        Execute(revision,profileA,"supported");
        Execute(revision,profileB,"contradicted");
        var summary=ViewSummary(revision);
        Check(D.Text(summary,"status")=="disputed","The B5 source conflict did not produce a review dispute.");
        return D.Obj("claimId",D.Text(D.MapAt(claim,"claim"),"claimId"),"revision",revision,"summary",summary);
    }
    Map EvaluationInputs(){
        var values=D.Obj();
        foreach(var target in new[]{"disputed","provisionally_supported","provisionally_contradicted"}){
            string revision=Revision(Claim(target));
            Execute(revision,profileA,target=="provisionally_contradicted"?"contradicted":"supported");
            Execute(revision,profileB,target=="provisionally_supported"?"supported":"contradicted");
            Check(Summary(revision)==target,"Unexpected current review summary in the evaluation fixture.");
            values.Add(target,revision);
        }
        return values;
    }
    Map Maintain(string op,Map args){
        var basis=Receipt("project.snapshot",D.Obj(),null);var request=Packet(op,args,basis);
        request.Remove("expectedKnowledgeRevision");request.Add("expectedKnowledgeSequence",D.Get(basis,"knowledgeSequence"));
        var reply=Project.ExecuteIssueMaintenance(root,request);
        if(!D.Flag(reply,"ok"))throw new KnowledgeError(D.Text(reply,"code"),D.Text(reply,"message"));
        return D.MapAt(reply,"result");
    }
    Map DependencyInputs(){
        var claim=Claim("dependency-review");string revision=Revision(claim);
        var committed=Call("claim.assess",D.Obj("claimRevisionId",revision,"assessmentMethod","deterministic_rule","policyId","nrts-claim/2"),true);
        var original=Call("claim.assessment.get",D.Obj("id",D.Text(committed,"assessmentId")));
        var claimRow=D.MapAt(claim,"claim");var engineering=D.MapAt(claimRow,"scope");var statement=D.MapAt(claimRow,"statement");
        var anchor=D.Obj("kind","project_object","id","a");var scope=D.Obj("projectScope",Scope,"engineeringScope",engineering);
        var issue=D.MapAt(Maintain("issue.open",D.Obj("issueType","identity_ambiguity","scope",scope,"subjectRefs",new[]{anchor},
            "affectedRecordRefs",new Map[0],"trigger",D.Obj("sourceKind","core","sourceRef",anchor),"reason","Investigate exact competing review opinions.")),"value");
        var h=D.MapAt(Maintain("hypothesis.propose",D.Obj("issueId",D.Text(issue,"issueId"),"issueOccurrenceFingerprint",D.Text(issue,"occurrenceFingerprint"),
            "expectedIssueSequence",D.Int(issue,"issueSequence"),"hypothesisKind","identity_mapping","hypothesisKindVersion",1,
            "proposition",D.Obj("subjectRef",D.Get(statement,"subject"),"objectRef",D.Get(statement,"object"),"predicate",D.Get(statement,"predicate"),
                "qualifiers",D.Get(statement,"qualifiers"),"scope",engineering),"rationale","Precise comparison.","expectedObservations",new[]{"Check independently."},
            "falsificationCriteria",new[]{"Find a direct counterexample."},"changeReason","Start dependency replay.",
            "premiseClaimRevisionRefs",new[]{D.Obj("kind","claim_revision","id",revision)})),"value");
        var hypothesis=D.MapAt(h,"hypothesis");
        var evaluate=D.Obj("scope",Scope,"hypothesisId",D.Get(hypothesis,"hypothesisId"),"issueId",D.Get(hypothesis,"issueId"),
            "issueOccurrenceFingerprint",D.Get(hypothesis,"issueOccurrenceFingerprint"),"revisionId",D.Get(D.MapAt(h,"head"),"hypothesisRevisionId"),
            "expectedHypothesisSequence",1);
        var empty=D.MapAt(D.MapAt(Maintain("hypothesis.evaluate",evaluate),"value"),"evaluation");
        Execute(revision,profileA,"supported");
        Check(Summary(revision)=="awaiting_independent_review","One review did not remain pending.");
        var first=D.MapAt(D.MapAt(Maintain("hypothesis.evaluate",evaluate),"value"),"evaluation");
        long watermark=D.Int(Receipt("project.snapshot",D.Obj(),null),"knowledgeSequence");
        Execute(revision,profileB,"contradicted");
        var refresh=D.Obj("scope",Scope,"fromKnowledgeSequence",watermark);
        var preview=Call("knowledge.maintenance.preview",refresh);
        foreach(var old in new[]{empty,first})Check(D.Maps(preview,"items").Any(row=>D.Text(D.MapAt(row,"ref"),"id")==D.Text(old,"hypothesisEvaluationId")&&
            D.Text(row,"eligibility")=="needs_revalidation"),"Selection from an empty or populated review set did not propagate.");
        var next=D.MapAt(D.MapAt(Maintain("hypothesis.evaluate",evaluate),"value"),"evaluation");
        Check(D.Text(next,"verdict")=="disputed"&&D.Json(original)==D.Json(Call("claim.assessment.get",D.Obj("id",D.Text(committed,"assessmentId")))),
            "Disputed review did not preserve the exact deterministic assessment.");
        var applied=Maintain("knowledge.maintenance.refresh",refresh);var repeated=Maintain("knowledge.maintenance.refresh",refresh);
        var disputes=D.Maps(D.MapAt(applied,"value"),"issues").Where(i=>D.Text(i,"issueType")=="review_dispute").ToArray();
        Check(disputes.Length==1&&D.Text(disputes[0],"action")=="opened"&&D.Int(applied,"knowledgeSequence")==D.Int(repeated,"knowledgeSequence"),
            "Exact disputed review registration was not idempotent.");
        var assignments=new KnowledgeStore(root,Scope).Of("review-assignments").Select(r=>D.MapAt(r,"data")).ToArray();
        string assignment=D.Text(assignments.Last(),"reviewAssignmentId");
        string metadata=Path.Combine(root,"对象.json");byte[] metadataBytes=File.ReadAllBytes(metadata);
        try{
            File.WriteAllText(metadata,Encoding.UTF8.GetString(metadataBytes).Replace("Workcell","Changed project for dependency check"));
            var projectImpact=Call("knowledge.maintenance.preview",D.Obj("scope",Scope,"recordRefs",new[]{D.Obj("kind","ReviewAssignment","id",assignment)}));
            Check(D.Maps(projectImpact,"items").Any(i=>D.Text(D.MapAt(i,"ref"),"id")==assignment&&D.Text(i,"eligibility")=="needs_revalidation"),
                "Explicit project binding did not make the assignment ineligible.");
            Check(D.Json(original)==D.Json(Call("claim.assessment.get",D.Obj("id",D.Text(committed,"assessmentId")))),
                "Unbound deterministic assessment was invalidated by the project version.");
        }finally{File.WriteAllBytes(metadata,metadataBytes);}
        Call("evidence.verify",D.Obj("id",eSupport),true);
        Check(Summary(revision)=="stale","Historical opinions were reused under a new evidence set.");
        return D.Obj("D06-opinion","PASS","D11","PASS","D13-review","PASS","baselineEvaluation",D.Get(empty,"hypothesisEvaluationId"),
            "D09-review-project","PASS","disputedEvaluation",D.Get(next,"hypothesisEvaluationId"),"reviewDispute",disputes[0]);
    }
}
}
