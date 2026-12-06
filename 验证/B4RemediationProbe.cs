using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using LayerDesk;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

internal static class B4RemediationProbe {
    static void Require(bool ok,string label){if(!ok)throw new InvalidDataException(label);}
    static Map Reject(string label,Action operation,params string[] codes){
        try{operation();}
        catch(Exception error){
            var ex=error.GetBaseException() as KnowledgeError;
            Require(ex!=null&&codes.Contains(ex.Code),label+": "+error.GetBaseException().Message);
            return D.Obj("id",label,"status","PASS","code",ex.Code,"message",ex.Message);
        }
        throw new InvalidDataException("Unexpected acceptance: "+label);
    }
    static Map Entry(string name,string digest,params string[] dirs){
        return D.Obj("relativePath",name,"operation","replace","beforeExists",true,"beforeSha256",digest,
            "afterSha256",digest,"operationKeys",new[]{"op"},"createdDirectories",dirs);
    }
    static Map Check(Project project,string id,params Map[] rows){
        return Reject(id,()=>project.CheckPlanFiles(D.Obj("entries",rows),false),"candidate.target_not_admitted");
    }
    static Map[] Targets(Project project,Map valid){
        var result=new List<Map>();
        string name=Project.LinksFile,digest=Project.TextHash("fixture");
        string otherPath=Path.Combine(Path.GetDirectoryName(project.Root),"other");
        var other=new Project(otherPath);
        string installed=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"managed-projects.json");
        var settings=(Map)NativeFactJson.Read(File.ReadAllBytes(installed));
        var second=ManagedProject.RegistrationEntry(other.Root,D.Id("other-instance",other.Root),other.RootId);
        settings["projects"]=D.Maps(settings,"projects").Concat(new[]{second}).ToArray();
        File.WriteAllText(installed,D.Json(settings));
        Project.RegisterManagedProject(other.Root);
        using(ManagedProject.Enter(project.Root)){
            project.CheckPlanFiles(valid,false);
            result.Add(Reject("R31",()=>project.EditPart(project.RootId,"denied","denied"),"managed.write_required"));
            result.Add(Reject("R31_relations",()=>project.SetLinks("{}"),"managed.write_required"));
            result.Add(Check(project,"R04",Entry(name,digest),Entry("child\\"+name,digest)));
            result.Add(Check(project,"R05",Entry(name,digest),Entry(name,digest)));
            result.Add(Check(project,"R06",Entry(name,digest),Entry(".\\"+name.ToUpperInvariant(),digest)));
            result.Add(Check(project,"R08",Entry(name,digest),Entry(Project.ObjectFile,digest)));
            result.Add(Check(project,"R09",Entry(name,digest,"new-relationship")));
            result.Add(Check(project,"R10",Entry(name,digest,"new-object","new-port")));
            result.Add(Check(project,"R11",Entry("..\\"+name,digest)));
            var old=new Map(valid);old.Remove("targetAdmission");
            result.Add(Reject("historical_plan_read_only",()=>project.CheckPlanFiles(old,false),"candidate.target_not_admitted"));
            var flags=BindingFlags.Instance|BindingFlags.NonPublic;
            var type=typeof(Project).GetNestedType("RelationWriteContext",BindingFlags.NonPublic);
            var guard=type.GetMethod("Require",flags);
            var owner=ManagedProject.Current(project.Root);
            var wrong=Activator.CreateInstance(type,flags,null,
                new object[]{owner,valid,new string('1',64),D.Text(valid,"baseProjectRevisionFingerprint"),false},null);
            var write=typeof(Project).GetMethod("ChangePlannedFile",flags);
            result.Add(Reject("R33",()=>{
                write.Invoke(project,new object[]{null,valid,D.Maps(valid,"entries").Single(),null});
            },"managed.write_required"));
            result.Add(Reject("R33_uninstalled",()=>guard.Invoke(wrong,new object[]{project,valid}),"managed.write_required"));
            using(ManagedProject.Enter(other.Root))
                result.Add(Reject("R33_other_instance",()=>guard.Invoke(wrong,new object[]{other,valid}),"managed.write_required"));
            ((IDisposable)wrong).Dispose();
            result.Add(Reject("R33_expired",()=>guard.Invoke(wrong,new object[]{project,valid}),"managed.write_required"));
        }
        return result.ToArray();
    }
    static Map[] Legacy(Project p,string folder){
        string id=p.RootId,before=p.AgentRevision(),graph=Project.Json(p.Links),layout=Project.Json(p.Layout);
        string objectFile=Path.Combine(p.Root,Project.ObjectFile);
        string external=Path.Combine(folder,"outside.txt");
        File.WriteAllText(external,"test source");
        var plan=new RefinementPlan();
        var keys=new string[0];
        string code="project.unmanaged_read_only";
        var commit=typeof(Project).GetMethod("CommitRefinement",BindingFlags.Instance|BindingFlags.NonPublic);
        var result=new[]{
            Reject("R21",()=>p.EditPart(id,"denied","denied"),code),
            Reject("R22",()=>p.ApplyRefinement(plan,keys),code),
            Reject("R23",()=>commit.Invoke(p,new object[]{plan,keys,null,false,null}),code),
            Reject("R24",()=>LayerReview.Adopt(Path.Combine(folder,"absent-review.json"),p,plan,keys),code),
            Reject("R25_add",()=>p.AddPart(id,"blocked"),code),
            Reject("R25",()=>p.AddPort(id,"blocked",Project.Electric),code),
            Reject("R26",()=>p.SaveEdges(new Edge[0]),code),
            Reject("R27",()=>p.ImportDocument(id,external),code),
            Reject("R27_move",()=>p.Move("a","b"),code),
            Reject("R27_document_move",()=>p.MoveDocument(id,external,id,p.Root),code),
            Reject("R30",()=>p.SetPreferredDimension(id,Project.Electric),code),
            Reject("R30_layout",()=>p.SaveLayout(),code),
            Reject("R36",()=>Project.Create(folder,"absent-new"),"project.write_required"),
            Reject("R36_raw_create",()=>Project.Write(Path.Combine(folder,"对象.json"),"{}",null),"project.write_required"),
            Reject("R35_write",()=>Project.Write(objectFile,"{}",File.ReadAllText(objectFile)),code),
            Reject("R35_retry",()=>p.EditPart(id,"denied","denied"),code)
        };
        Require(before==p.AgentRevision()&&graph==Project.Json(p.Links)&&layout==Project.Json(p.Layout),"In-memory project changed");
        Require(new Project(p.Root).AgentRevision()==before&&!File.Exists(Path.Combine(p.Root,".nrts","managed-project.json"))&&
            !Directory.Exists(Path.Combine(folder,"absent-new"))&&!File.Exists(Path.Combine(folder,"absent-review.json")),
            "Denied write changed the formal project or auto-registered");
        return result;
    }
    public static int Main(string[] args){
        try{
            Map[] rows;
            if(args[0]=="root-alias")
                rows=new[]{Reject("R12_junction",()=>ManagedProject.RegistrationEntry(args[1],D.Id("test"),"fixture"),
                    "managed.registration_mismatch")};
            else{
                var p=new Project(args[1]);
                rows=args[0]=="legacy"?Legacy(p,args[2]):Targets(p,(Map)NativeFactJson.Read(File.ReadAllBytes(args[2])));
            }
            File.WriteAllText(args[3],D.Json(rows),new System.Text.UTF8Encoding(false));
            return 0;
        }catch(Exception error){Console.Error.WriteLine(error);return 1;}
    }
}
