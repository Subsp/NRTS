using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Windows.Forms;

namespace LayerDesk {
internal static class RefinementArchive {
    public sealed class Catalog {
        public string projectRoot{get;set;} public string projectId{get;set;} public string scope{get;set;}
        public List<Document> documents{get;set;}
    }
    public sealed class Document {
        public string id{get;set;} public string documentId{get;set;} public string owner{get;set;} public string file{get;set;} public string path{get;set;}
    }
    const string ResultFile="待语义复核.json";
    public static string ResultPath(string path){
        string file=Path.GetFullPath(path);
        if(Directory.Exists(file))return Path.Combine(file,ResultFile);
        if(new[]{"proposal.json","来源清单.json","维度任务.json"}.Contains(Path.GetFileName(file),StringComparer.OrdinalIgnoreCase)){
            file=Path.Combine(Path.GetDirectoryName(file),ResultFile);
            Project.Check(File.Exists(file),"这次任务尚未产生可预览的“"+ResultFile+"”。");
        }
        return file;
    }
    sealed class WorkspaceState {public int protocolVersion,revision;public string archiveSha256,baseRevision;public string[] selected;}
    public static RefinementPlan Read(string file){
        file=Path.GetFullPath(file);
        RefinementPlan plan;string archiveSha256;
        using(var stream=File.OpenRead(file)){
            archiveSha256=SourceDocument.Hash(stream);
            stream.Position=0;
            using(var reader=new StreamReader(stream,Encoding.UTF8))plan=Project.Decode<RefinementPlan>(reader.ReadToEnd());
        }
        Project.Check(plan!=null&&plan.refinementVersion==1&&plan.selectionRows!=null&&!String.IsNullOrEmpty(plan.scope)&&!String.IsNullOrEmpty(plan.dimension),
            "这份文件不是当前程序支持的生成结果文件，或缺少必要信息。请打开任务目录中的“"+ResultFile+"”。");
        plan.archiveFile=file;plan.archiveSha256=archiveSha256;plan.archiveFolder=Path.GetDirectoryName(file);var index=plan.Index();
        if(!String.IsNullOrEmpty(plan.agentBaseRevision)){
            plan.agentSelectedKeys=new List<string>();
            string stateFile=Path.Combine(plan.archiveFolder,"agent-workspace.json");
            if(File.Exists(stateFile)){
                try{
                    var state=Project.Decode<WorkspaceState>(File.ReadAllText(stateFile,Encoding.UTF8));
                    if(state!=null&&state.protocolVersion==1&&state.archiveSha256==plan.archiveSha256&&state.baseRevision==plan.agentBaseRevision&&state.selected!=null&&state.selected.All(index.ContainsKey))
                        plan.agentSelectedKeys=state.selected.Distinct().ToList();
                }catch(IOException){}catch(ArgumentException){}catch(InvalidOperationException){}
            }
        }
        return plan;
    }
    static bool LocalPath(string p){return !String.IsNullOrEmpty(p)&&p.Length>2&&Char.IsLetter(p[0])&&p[1]==':'&&(p[2]=='\\'||p[2]=='/');}
    static bool OwnsDocument(Project p,Document d){
        Item owner;return d!=null&&d.owner!=null&&d.file!=null&&p.Items.TryGetValue(d.owner,out owner)&&owner.Files.Any(f=>String.Equals(Project.DocumentKey(owner,f),d.file,StringComparison.OrdinalIgnoreCase));
    }
    static bool Matches(Project p,RefinementPlan plan,Catalog catalog){
        if(p==null||!p.Items.ContainsKey(plan.scope))return false;
        if(catalog==null)return true;
        if(!String.IsNullOrEmpty(catalog.projectId))return p.RootId==catalog.projectId;
        return catalog.documents==null||catalog.documents.Count==0||catalog.documents.Any(d=>OwnsDocument(p,d));
    }
    static IEnumerable<string> RootHints(Catalog catalog){
        if(catalog==null)yield break;
        if(LocalPath(catalog.projectRoot))yield return catalog.projectRoot;
        // Earlier records contain owned document paths, but no explicit project root.
        foreach(var doc in catalog.documents??new List<Document>()){
            if(doc==null||!LocalPath(doc.path))continue;
            for(var d=Directory.GetParent(doc.path);d!=null;d=d.Parent){
                if(File.Exists(Path.Combine(d.FullName,Project.ObjectFile))&&File.Exists(Path.Combine(d.FullName,Project.LinksFile)))yield return d.FullName;
            }
        }
    }
    public static Project Resolve(Project current,RefinementPlan plan,string file){
        string catalogFile=Path.Combine(Path.GetDirectoryName(file),"来源清单.json");
        var catalog=File.Exists(catalogFile)?Project.Decode<Catalog>(File.ReadAllText(catalogFile,Encoding.UTF8)):null;
        Project.Check(catalog==null||catalog.scope==plan.scope,"“来源清单.json”与生成结果文件指向不同对象。请确认这两份文件来自同一次任务，不要混用不同任务目录中的文件。");
        Project owner=null;
        if((catalog==null||!String.IsNullOrEmpty(catalog.projectId))&&Matches(current,plan,catalog))owner=current;
        if(owner==null){
            foreach(string root in RootHints(catalog).Distinct(StringComparer.OrdinalIgnoreCase)){
                if(!File.Exists(Path.Combine(root,Project.ObjectFile)))continue;
                var other=current!=null&&String.Equals(current.Root,root,StringComparison.OrdinalIgnoreCase)?current:new Project(root);
                if(Matches(other,plan,catalog)){
                    owner=current!=null&&current.RootId==other.RootId&&Matches(current,plan,catalog)?current:other;break;
                }
            }
            if(owner==null&&Matches(current,plan,catalog))owner=current;
        }
        string name=String.IsNullOrEmpty(plan.scopeName)?plan.scope:plan.scopeName;
        Project.Check(owner!=null,"找不到这份生成结果文件所属的工程。记录中的对象是“"+name+"”，图类型标识是“"+plan.dimension+"”。请先打开对应工程，再打开这份记录；工程移动后也可按此步骤重试。");
        Project.Check(owner.Dimension(plan.dimension),"工程“"+owner.Items[owner.RootId].Part.name+"”已缺少记录中的维度“"+plan.dimension+"”。");
        return owner;
    }
    public static void Pick(WorkbenchForm window,Project project,string scope,string dimension,Action<string> selected){
        window.Browse(WorkbenchForm.PageKey("候选文件",project.Root,scope,dimension),()=>Picker(project,scope,dimension),selected);
    }
    static OpenFileDialog Picker(Project project,string scope,string dimension){
        string home=Path.Combine(Path.GetDirectoryName(project.Root),"拓扑候选记录"),recent=null;
        if(Directory.Exists(home)){
            foreach(var d in new DirectoryInfo(home).GetDirectories("取证-*").OrderByDescending(i=>i.LastWriteTimeUtc)){
                var p=Path.Combine(d.FullName,ResultFile);if(!File.Exists(p))continue;
                try{
                    var plan=Read(p);
                    if(recent==null)recent=p;
                    if(plan.scope==scope&&plan.dimension==dimension){recent=p;break;}
                }catch(IOException){}catch(InvalidDataException){}catch(ArgumentException){}catch(InvalidOperationException){}
            }
        }
        return new OpenFileDialog{Title="打开候选记录",Filter="待语义复核.json|待语义复核.json|候选文件 (*.json)|*.json",
            InitialDirectory=recent==null?home:Path.GetDirectoryName(recent),FileName=recent==null?"":ResultFile};
    }
}
}
