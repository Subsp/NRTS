using System;
using System.IO;
using System.Linq;
using LayerDesk;

static class NativeDesignProbe {
    static string Read(string path){return File.ReadAllText(path);}
    static void Demand(bool condition,string failure){if(!condition)throw new Exception(failure);}
    static void Rejected(Project project,RefinementPlan plan,string part,string diagnostic){
        string root=Read(Path.Combine(project.Root,Project.ObjectFile)),links=Read(Path.Combine(project.Root,Project.LinksFile));
        var rejected=project.CheckSelection(plan,new[]{part});
        Demand(rejected.ContainsKey(part)&&rejected[part].Contains(diagnostic),"invalid native evidence was accepted or diagnosed incorrectly");
        Demand(root==Read(Path.Combine(project.Root,Project.ObjectFile))&&links==Read(Path.Combine(project.Root,Project.LinksFile)),"invalid proof changed metadata");
        Demand(new Project(project.Root).Items.Count==1,"invalid proof wrote a child");
    }
    public static int Main(string[] args){
        try{Run(args);return 0;}
        catch(Exception ex){Console.Error.WriteLine(ex.GetType().Name+": "+ex.Message);return 1;}
    }
    static void Run(string[] args){
        var project=new Project(args[0]);
        string goodFile=args[1];
        const string key="@new:module";
        foreach(string input in new[]{"wrong-page","cross-owner","missing-scope","revision-label","changed-sha","wrong-document","title-as-version"}){
            var invalid=Project.Decode<RefinementPlan>(Read(Path.Combine(goodFile,input+".json")));
            string diagnostic=input=="changed-sha"?"内容与生成建议时不同":input=="wrong-document"?"文献身份已变更":
                input=="title-as-version"?"缺少可核对的部件版本依据":"图页范围或结构归属";
            Rejected(project,invalid,key,diagnostic);
            Console.WriteLine("rejected "+input);
        }
        var valid=Project.Decode<RefinementPlan>(Read(Path.Combine(goodFile,"good.json")));
        var witness=valid.selectionRows[0].evidence[0];
        var snapshot=SourceDocument.DesignSnapshot(File.ReadAllBytes(Path.Combine(project.Root,witness.doc)));
        Demand(snapshot.Matches(witness.start,witness.end,witness.designScope),"fixture's native scope was not deserialized");
        witness=Project.Decode<RefinementRow>(Project.Json(valid.selectionRows[0])).evidence[0];
        Demand(snapshot.Matches(witness.start,witness.end,witness.designScope),"round-trip lost native scope");
        Demand(project.CheckSelection(valid,new[]{key}).Count==0,"native read-only refinement validation failed");
        try{project.ApplyRefinement(valid,new[]{key});throw new Exception("legacy native write was accepted");}
        catch(KnowledgeError error){Demand(error.Code=="project.unmanaged_read_only",error.Message);}
        Demand(witness.designScope.chain.Last().id=="page-A"&&new Project(project.Root).Items.Count==1,
            "native design scope was not preserved on read or a child was written");
        Console.WriteLine("PASS native design validation reopens source and scope and guards legacy writes");
    }
}
