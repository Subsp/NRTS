using System;
using System.IO;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    internal Map HypothesisEvaluationInputWitness(Map args){
        Map issue;
        var hypothesis=ScopedDurableHypothesis(args,D.Text(args,"hypothesisId"),out issue);
        var revision=SelectHypothesisRevision(DurableHypothesisView(hypothesis,issue),D.Text(args,"revisionId"));
        var basis=CollectHypothesisEvaluation(hypothesis,revision,issue);
        return D.Obj("inputFingerprint",basis.Fingerprint,"inputManifest",basis.Manifest);
    }
}
public partial class Project {
    internal static Map FixtureDependencyBatch(string root,Map request){
        using(new ProjectGate(root)){
            var project=new Project(root);var store=new KnowledgeStore(project.Root,project.RootId);
            var claim=D.MapAt(store.Find(D.Text(request,"claimId")),"data");
            var revision=D.MapAt(store.Find(D.Text(request,"revisionId")),"data");
            var staged=new List<Map>();var revisions=new List<string>();bool cycle=D.Flag(request,"cycle"),future=D.Flag(request,"future");
            int count=future?1:cycle?2:500;
            for(int i=0;i<count;i++)revisions.Add(D.Id("DependencyFixtureRevision/1",i,cycle,future));
            for(int i=0;i<count;i++){
                string cid=D.Id("DependencyFixtureClaim/1",i,cycle,future),rid=revisions[i];
                var copy=new Map(claim);copy["claimId"]=cid;copy["displayText"]="Synthetic dependency fixture "+i;
                staged.Add(store.Record("claims",cid,"Claim",copy));
                copy=new Map(revision);copy["claimRevisionId"]=rid;copy["claimId"]=cid;
                if(future)copy["schemaVersion"]=97;
                bool start=i%20==0;
                copy["premiseClaimRevisionRefs"]=cycle||!start?new[]{D.Obj("kind","claim_revision","id",revisions[cycle?1-i:i-1])}:new Map[0];
                if(!start||cycle)copy["evidenceLinks"]=new Map[0];
                staged.Add(store.Record("claims",rid,"ClaimRevision",copy));
            }
            store.Commit("test.dependency-batch",project.AgentRevision(),Guid.NewGuid().ToString("N"),D.Hash(revisions),D.Obj(),staged,new Map[0],D.Obj());
            return D.Obj("recordCount",staged.Count,"firstRevisionId",revisions[0],"lastRevisionId",revisions.Last());
        }
    }
    internal static Map FixtureHypothesisInput(string root,Map request){
        using(new ProjectGate(root)){
            var project=new Project(root);
            var core=new KnowledgeCore(project,new KnowledgeStore(project.Root,project.RootId),project.AgentRevision(),D.Obj("runId","nrts.issue_core"));
            return core.HypothesisEvaluationInputWitness(request);
        }
    }
    internal static Map FixtureOppositeAssessment(string root,Map request){
        using(new ProjectGate(root)){
            var project=new Project(root);var store=new KnowledgeStore(project.Root,project.RootId);
            string id=D.Text(request,"id");var original=D.MapAt(store.Find(id),"data");
            D.Require(store.Find(id)!=null&&D.Text(original,"verdict")=="supported","fixture.assessment","A real supported synthetic assessment is required.");
            string alternate=D.Id("FixtureAssessmentContradiction/1",id);
            var candidate=new Map(original);candidate["assessmentId"]=alternate;candidate["verdict"]="contradicted";
            KnowledgeContract.Record("ClaimAssessmentV2",candidate);
            store.Commit("test.fixture.opposite_rule",project.AgentRevision(),"test-fixture-"+alternate,alternate,D.Obj(),
                new[]{store.Record("assessments",alternate,"ClaimAssessment",candidate)},new Map[0],candidate);
            return candidate;
        }
    }
}
internal static class HypothesisCoreDriver {
    internal static void Main(string[] args){
        string collision=null;
        try{
            if(args.Length==4&&args[0]=="--human-decision"){
                HumanDecisionCommand.Run(args[1],args[2],args[3]);
                return;
            }
            if(args.Length==4&&args[0]=="--knowledge-command"){
                KnowledgeCommand.Run(args[1],args[2],args[3]);
                return;
            }
            var request=(Map)NativeFactJson.Read(File.ReadAllBytes(args[1]));
            if(args.Length>3&&(args[3]=="managed-commit"||args[3]=="managed-recover"||args[3]=="managed-status")){
                Map coordinationResponse;
                try{
                    coordinationResponse=args[3]=="managed-commit"?Project.ExecuteManagedProjectCommit(args[0],request):
                        args[3]=="managed-recover"?Project.RecoverManagedProject(args[0]):Project.ManagedRecoveryStatus(args[0]);
                }catch(KnowledgeError error){coordinationResponse=KnowledgeCommand.Failure(error);}
                File.WriteAllText(args[2],D.Json(coordinationResponse));
                return;
            }
            if(args.Length>3&&args[3]=="managed-register"){
                string root=args[0];var project=new Project(root);
                var entry=ManagedProject.RegistrationEntry(root,D.Id("ManagedCandidateFixture",root),project.RootId);
                string config=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"managed-projects.json");
                File.WriteAllText(config,D.Json(D.Obj("version","nrts-managed-project/1","projects",new[]{entry})));
                Project.RegisterManagedProject(root);
                File.WriteAllText(args[2],D.Json(entry));
                return;
            }
            if(args.Length>3&&args[3]=="candidate-maintenance"){
                Map managedResponse;
                try{managedResponse=Project.ExecuteCandidateMaintenance(args[0],request);}
                catch(KnowledgeError error){managedResponse=KnowledgeCommand.Failure(error);}
                File.WriteAllText(args[2],D.Json(managedResponse));
                return;
            }
            if(args.Length>3&&args[3]=="public-command"){
                Map publicResponse;
                try{publicResponse=Project.ExecuteKnowledge(args[0],request);}
                catch(KnowledgeError error){publicResponse=KnowledgeCommand.Failure(error);}
                File.WriteAllText(args[2],D.Json(publicResponse));
                return;
            }
            if(args.Length>3&&args[3]=="inspect-evaluation-input"){
                File.WriteAllText(args[2],D.Json(Project.FixtureHypothesisInput(args[0],request)));
                return;
            }
            if(args.Length>3&&args[3]=="fixture-opposite-assessment"){
                File.WriteAllText(args[2],D.Json(Project.FixtureOppositeAssessment(args[0],request)));
                return;
            }
            if(args.Length>3&&args[3]=="fixture-dependency-batch"){
                File.WriteAllText(args[2],D.Json(Project.FixtureDependencyBatch(args[0],request)));
                return;
            }
            if(args.Length>3&&args[3]=="dependency-measure"){
                var clock=Stopwatch.StartNew();var value=Project.ExecuteKnowledge(args[0],request);
                File.WriteAllText(args[2],D.Json(D.Obj("response",value,"elapsedMilliseconds",clock.ElapsedMilliseconds,
                    "peakWorkingSetBytes",Process.GetCurrentProcess().PeakWorkingSet64)));
                return;
            }
            if(args.Length>3&&args[3]=="fail-publication"){
                string folder=Path.GetFullPath(Path.Combine(args[0],".nrts","knowledge","v1","events"));
                KnowledgeStoreFaultFixture.OnEventWrite=(e,path)=>{
                    if(D.Text(e,"operation")!=D.Text(request,"operation"))return;
                    if(!String.Equals(Path.GetDirectoryName(Path.GetFullPath(path)),folder,StringComparison.OrdinalIgnoreCase))
                        throw new IOException("Fixture fault path is outside its own store.");
                    using(var file=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None)){}
                    collision=path;
                };
            }
            if(args.Length>3&&args[3]=="move-source-before-publication"){
                var source=Path.Combine(args[0],"design.txt");
                KnowledgeStoreFaultFixture.OnEventWrite=(entry,path)=>{
                    if(D.Text(entry,"operation")=="knowledge.maintenance.refresh")File.AppendAllText(source,"\nexternal edit at publication\n");
                };
            }
            Map reply;
            try{reply=Project.ExecuteIssueMaintenance(args[0],request);}
            catch(KnowledgeError error){reply=KnowledgeCommand.Failure(error);}
            File.WriteAllText(args[2],D.Json(reply));
        }catch(Exception error){Console.Error.WriteLine(error);Environment.ExitCode=1;}
        finally{
            KnowledgeStoreFaultFixture.OnEventWrite=null;
            if(collision!=null)File.Delete(collision);
        }
    }
}
}
