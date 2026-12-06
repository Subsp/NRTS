using System;
using System.IO;
using System.Text;
using LayerDesk;
using D=LayerDesk.KnowledgeData;

internal static class ManagedProjectProbe {
    static void Assert(bool value,string message){if(!value)throw new InvalidDataException(message);}
    static void Reject(string code,Action action){
        try{action();}
        catch(KnowledgeError error){Assert(error.Code==code,"Expected "+code+", got "+error.Code+": "+error.Message);return;}
        throw new InvalidDataException("Expected rejection "+code);
    }
    static int Main(string[] args){
        try{Run(args[0]);return 0;}
        catch(Exception error){Console.Error.WriteLine(error.GetType().FullName+": "+error.Message+"\n"+error.StackTrace);return 1;}
    }
    static string Seed(string input,string name){
        string root=Path.Combine(input,name);
        Directory.CreateDirectory(root);
        File.WriteAllText(Path.Combine(root,Project.ObjectFile),Project.Json(new Part{id=name,name=name}));
        File.WriteAllText(Path.Combine(root,Project.LinksFile),"{\"edges\":[]}");
        return root;
    }
    static void Run(string input){
        string root=Seed(input,"managed"),legacy=Seed(input,"legacy");
        Reject("project.write_required",()=>Project.Create(input,"denied"));
        Assert(!Directory.Exists(Path.Combine(input,"denied")),"Create initialized a formal project.");
        var project=new Project(root);
        var old=new Project(legacy);
        Reject("project.unmanaged_read_only",()=>old.EditPart(old.RootId,"legacy edited","denied"));
        Assert(new Project(legacy).Items[old.RootId].Part.name=="legacy","Legacy metadata changed.");
        Assert(!Directory.Exists(Path.Combine(legacy,".nrts")),"Read or denial automatically registered legacy project.");
        string objectFile=Path.Combine(root,Project.ObjectFile);
        byte[] before=File.ReadAllBytes(objectFile);
        string config=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"managed-projects.json");
        var entry=ManagedProject.RegistrationEntry(root,D.Id("fixture-managed-project"),project.RootId);
        string configBytes=D.Json(D.Obj("version","nrts-managed-project/1","projects",new[]{entry}));
        File.WriteAllText(config,configBytes,new UTF8Encoding(false));
        Reject("managed.registration_mismatch",()=>new Project(root));
        string legacyJournal=Path.Combine(root,ManagedProject.LegacyJournal);
        File.WriteAllText(legacyJournal,"blocked fixture");
        Reject("managed.recovery_required",()=>Project.RegisterManagedProject(root));
        File.Delete(legacyJournal);
        Project.RegisterManagedProject(root);
        Project.RegisterManagedProject(root);
        var admitted=new Project(root);
        Assert(admitted.RootId==project.RootId,"Managed project read changed identity.");

        Reject("managed.write_required",()=>admitted.EditPart(admitted.RootId,"denied",null));
        Reject("managed.write_required",()=>admitted.ApplyRefinement(new RefinementPlan(),new string[0]));
        Reject("managed.write_required",()=>admitted.ApplyWithResults(new RefinementPlan(),new string[0]));
        Reject("managed.write_required",()=>admitted.AddPort(admitted.RootId,"port",Project.Electric));
        Reject("managed.write_required",()=>admitted.ImportDocument(admitted.RootId,objectFile));
        Reject("managed.write_required",()=>admitted.SetLinks("{}"));
        Reject("managed.write_required",()=>Project.Write(objectFile,"{}",File.ReadAllText(objectFile)));
        Reject("managed.write_required",()=>ManagedProject.RequireUnmanagedDestination(Path.Combine(root,"report.json")));
        Assert(Convert.ToBase64String(before)==Convert.ToBase64String(File.ReadAllBytes(objectFile)),"Formal metadata changed.");

        string folder=Path.Combine(root,".nrts"),journal=Path.Combine(folder,ManagedProject.JournalName);
        using(new FileStream(Path.Combine(folder,"managed-project.lock"),FileMode.Open,FileAccess.ReadWrite,FileShare.None)){
            Reject("managed.busy",()=>new Project(root));
        }
        File.WriteAllText(journal,"pending fixture");
        Reject("managed.recovery_required",()=>new Project(root));
        Assert(File.ReadAllText(journal)=="pending fixture","Ordinary reads changed the pending journal.");
        File.Delete(journal);
        File.Delete(config);
        Reject("managed.registration_mismatch",()=>new Project(root));
        File.WriteAllText(config,configBytes,new UTF8Encoding(false));
        Assert(new Project(root).RootId==project.RootId,"Managed project failed to reopen.");
        Console.WriteLine("PASS managed registration, fail-closed admission, legacy writes, output fence, lock and pending journal");
    }
}
