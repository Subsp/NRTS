using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using LayerDesk;

namespace NrtsSourceVersionProbe {
public static class Program {
    const string Initial="Alpha Beta\n";
    static void Require(bool condition,string message){if(!condition)throw new Exception(message);}
    static void Rejected(Action action,string message){try{action();}catch(InvalidDataException){return;}throw new Exception(message);}
    static void Populate(string root){
        Directory.CreateDirectory(root);
        File.WriteAllText(Path.Combine(root,Project.ObjectFile),Project.Json(new Part{id="root",name="Root",ports=new List<Port>()}));
        File.WriteAllText(Path.Combine(root,Project.LinksFile),"{\"edges\":[]}");
        File.WriteAllText(Path.Combine(root,"source.txt"),Initial,new UTF8Encoding(false));
        var project=new Project(root);File.WriteAllText(Path.Combine(root,Project.DimensionFile),Project.Json(project.Registry));
        new Project(root).BeginSourceEdit("root","source.txt");
    }
    static void Apply(Project project){
        var source=project.CurrentSource("root","source.txt");
        var proof=new RefinementProof{owner="root",doc="source.txt",documentId=source.documentId,sha256=source.sha256,
            location="第1-1行",start=1,end=1,text=File.ReadAllText(source.path).TrimEnd('\r','\n')};
        var rows=new[]{"Alpha","Beta"}.Select(name=>new RefinementRow{kind="object",key="@new:"+name,parent="@module",name=name,
            evidence=new List<RefinementProof>{proof}}).ToList();
        var plan=new RefinementPlan{refinementVersion=1,layerVersion=1,policyVersion="1.5",scope="root",dimension="示意图",
            definition=project.Registry.dimensions["示意图"],selectionRows=rows};
        project.ApplyVersioned("fixture application",()=>project.ApplyWithResults(plan,rows.Select(r=>r.key)));
        Require(project.LastAppliedVersionId!=null,"Missing committed version id");
    }
    static void Sources(string root){
        var p=new Project(root);var initial=p.CurrentSource("root","source.txt");
        var a=p.BeginSourceEdit("root","source.txt"),b=p.BeginSourceEdit("root","source.txt");
        File.WriteAllText(a.workPath,"Alpha Beta revised\n",new UTF8Encoding(false));
        var revised=p.RegisterSourceEdit(a);
        Require(revised.changed&&revised.previousRevisionId==initial.revisionId,"Revision did not advance");
        Require(File.ReadAllText(Path.Combine(root,"source.txt"))==Initial,"Original visible bytes changed");
        Require(File.ReadAllText(initial.path)==Initial,"Archived original was edited through work copy");
        Require(!p.RegisterSourceEdit(a).changed,"Retry was not idempotent");
        File.WriteAllText(b.workPath,"independent draft\n");
        Rejected(()=>p.RegisterSourceEdit(b),"Concurrent edit overwrote current source");
        Require(File.ReadAllText(b.workPath)=="independent draft\n","Rejected work copy lost");
        var current=LayerLiterature.Collect(new Project(root),"root");
        Require(current.Count==1&&current[0].Path==revised.path,"Generation source is not the selected revision");
        var old=new EvidenceSource{owner="root",file="source.txt",documentId=initial.documentId,sha256=initial.sha256};
        Require(LayerLiterature.Resolve(p,old)==initial.path,"Historical citation did not resolve original bytes");
        File.WriteAllText(Path.Combine(root,"source.txt"),"external edit\n");
        Require(LayerLiterature.Collect(new Project(root),"root").Single().Path==revised.path,"Visible old file entered current inputs");
        string catalog=Path.Combine(Path.GetDirectoryName(root),Path.GetFileName(root)+"-catalog.json");
        TopologyTask.ExportCatalog(root,"root",catalog,true,true);
        var raw=Project.Decode<Dictionary<string,object>>(File.ReadAllText(catalog));
        var documents=((System.Collections.IEnumerable)raw["documents"]).Cast<Dictionary<string,object>>().ToArray();
        Require(documents.Length==1&&(string)documents[0]["path"]==revised.path&&(string)documents[0]["digest"]==revised.sha256,"Real catalog ignored current revision");
    }
    static void Alias(string root){
        string replacement=Path.Combine(root,"revision-two.txt");File.WriteAllText(replacement,"Alpha Beta new source\n",new UTF8Encoding(false));
        var p=new Project(root);string aliasId=p.DocumentId("root","revision-two.txt");
        var result=p.RegisterSourceReplacement("root","source.txt",replacement);
        var docs=LayerLiterature.Collect(new Project(root),"root");
        Require(result.changed&&docs.Count==1&&docs[0].FileName=="source.txt"&&docs[0].Path==result.path,"Revision alias was recollected as a separate source");
        Require(File.Exists(replacement),"Retired source file was deleted");
        Require(p.ResolveSourceRevision(aliasId,result.sha256)!=null,"Alias history did not retain original bytes");
        Rejected(()=>p.BeginSourceEdit("root","revision-two.txt"),"Retired alias was editable as a separate family");
    }
    static void Roundtrip(string root){
        var p=new Project(root);string original=File.ReadAllText(Path.Combine(root,Project.ObjectFile));Apply(p);
        string id=p.LastAppliedVersionId;p=new Project(root);
        Require(p.Items.Count==3&&p.TopologyVersions().Single().canUndo,"Version was not coherent or undoable");
        p.Layout.positions["fixture-layout"]=new[]{25,50};p.SaveLayout();string view=File.ReadAllText(Path.Combine(root,Project.LayoutFile));
        p.UndoLastTopologyApplication(id);p=new Project(root);
        Require(p.Items.Count==1&&File.ReadAllText(Path.Combine(root,Project.ObjectFile))==original,"Undo did not restore full model");
        Require(File.ReadAllText(Path.Combine(root,Project.LayoutFile))==view,"Undo overwrote live layout");
        Require(!p.TopologyVersions().Any(v=>v.isCurrent),"Undone version remained current");
        Apply(p);Require(new Project(root).Items.Count==3,"Removed object directories blocked reapplication");
    }
    static void LaterEdit(string root){
        var p=new Project(root);Apply(p);string id=p.LastAppliedVersionId;p=new Project(root);p.EditPart("root","Root","independent edit");p=new Project(root);
        string before=File.ReadAllText(Path.Combine(root,Project.ObjectFile));
        Rejected(()=>p.UndoLastTopologyApplication(id),"Undo overwrote a later model edit");
        Require(File.ReadAllText(Path.Combine(root,Project.ObjectFile))==before&&!p.TopologyVersions().Single().canUndo,"Later edit was not preserved");
    }
    static void SourcePending(string root){
        var p=new Project(root);Apply(p);string id=p.LastAppliedVersionId;p=new Project(root);
        var session=p.BeginSourceEdit("root","source.txt");File.WriteAllText(session.workPath,"Alpha Beta revised\n");p.RegisterSourceEdit(session);
        p=new Project(root);Require(p.Items.Count==3&&p.CurrentSourcesDifferFromTopology(),"Source edit silently replaced topology or lost pending status");
        Rejected(()=>p.UndoLastTopologyApplication(id),"Undo overwrote a later source selection");
    }
    static void Tamper(string root){
        var p=new Project(root);var current=p.CurrentSource("root","source.txt");
        File.SetAttributes(current.path,FileAttributes.Normal);File.WriteAllText(current.path,"tampered bytes\n");
        Rejected(()=>p.CurrentSource("root","source.txt"),"Corrupted archived bytes were accepted");
        Rejected(()=>Apply(p),"Corrupted revision entered topology application");
    }
    public static int Main(string[] args){
        Console.OutputEncoding=new UTF8Encoding(false);
        try{
            string operation=args[0],root=Path.GetFullPath(args[1]);
            if(operation=="init")Populate(root);
            else if(operation=="sources")Sources(root);
            else if(operation=="alias")Alias(root);
            else if(operation=="roundtrip")Roundtrip(root);
            else if(operation=="later-edit")LaterEdit(root);
            else if(operation=="source-pending")SourcePending(root);
            else if(operation=="tamper")Tamper(root);
            else if(operation=="apply")Apply(new Project(root));
            else if(operation=="undo"){var p=new Project(root);p.UndoLastTopologyApplication(p.TopologyVersions().Single(v=>v.isCurrent).id);}
            else if(operation=="reopen")Require(new Project(root).LinkDiagnostic==null,"Invalid graph after recovery");
            else throw new Exception("Unknown probe operation");
            return 0;
        }catch(Exception error){Console.Error.WriteLine(error);return 1;}
    }
}
}
