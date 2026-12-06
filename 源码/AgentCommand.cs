using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;

namespace LayerDesk {
internal sealed class AgentCommandRequest {
    public int protocolVersion;
    public string operation,scope,archive,baseRevision,expectedArchiveSha256;
    public string[] keys;
}
internal static class AgentCommand {
    internal static void Run(string root,string request,string output){
        ManagedProject.RequireUnmanagedDestination(output);
        // Never give the model an arbitrary output path. The caller owns these paths.
        string prefix=Path.GetFullPath(root).TrimEnd(Path.DirectorySeparatorChar,Path.AltDirectorySeparatorChar)+Path.DirectorySeparatorChar;
        foreach(string file in new[]{request,output})
            Project.Check(!Path.GetFullPath(file).StartsWith(prefix,StringComparison.OrdinalIgnoreCase),"命令记录必须位于工程树外。");
        Project.Check(!File.Exists(output),"命令输出文件已存在。");
        object result;
        try{
            var input=Project.Decode<AgentCommandRequest>(File.ReadAllText(request,Encoding.UTF8));
            Project.Check(input!=null&&input.protocolVersion==1,"不支持的 Agent 命令协议。");
            result=Project.AgentQuery(root,input);
        }catch(Exception ex){
            result=new{ok=false,code="command.rejected",message=ex.GetBaseException().Message};
            Environment.ExitCode=1;
        }
        File.WriteAllText(output,Project.Json(result),new UTF8Encoding(false));
    }
}
public partial class Project {
    internal string AgentRevision(){return AgentRevisionWithLinks(LinkText);}
    internal string AgentRevisionWithLinks(string links){
        // Metadata revision is distinct from document bytes, which ProofFiles verifies.
        return TextHash(Json(new{root=RootId,links,dimensions=dimensionText,
            objects=Order.OrderBy(x=>x,StringComparer.Ordinal).Select(id=>new{
                id,parent=Items[id].Parent,path=Relative(Path.Combine(Items[id].Dir,ObjectFile)),
                metadata=Items[id].Original,files=Items[id].Files.Select(Relative).OrderBy(x=>x,StringComparer.Ordinal).ToArray()
            }).ToArray()}));
    }
    internal static object AgentQuery(string root,AgentCommandRequest request){
        using(new ProjectGate(root)){
            Check(!File.Exists(DiskPath(Path.Combine(root,JournalFile))),"工程有待恢复事务；请先在正式客户端处理。");
            var p=new Project(root);
            Check(String.IsNullOrEmpty(p.LinkDiagnostic),"关系文件已隔离："+p.LinkDiagnostic);
            string revision=p.AgentRevision();
            Check(String.IsNullOrEmpty(request.baseRevision)||request.baseRevision==revision,"工程基线已变更，需要重新生成或重新建立草稿。");
            string scope=String.IsNullOrEmpty(request.scope)?p.RootId:request.scope;
            Check(p.Items.ContainsKey(scope),"未知工程对象。");
            if(request.operation=="snapshot"){
                var ids=new HashSet<string>(p.Order.Where(id=>id==scope||p.Items[id].Parent==scope));
                return new{ok=true,protocolVersion=1,revision,scope,projectId=p.RootId,
                    objects=p.Order.Where(ids.Contains).Select(id=>new{id,parent=p.Items[id].Parent,name=p.Items[id].Part.name,ports=p.Items[id].Part.ports}).ToArray(),
                    connections=p.Links.edges.Where(e=>ids.Contains(e.from.node)||ids.Contains(e.to.node)).ToArray(),
                    sketches=(p.Links.layerSketches??new List<RefinementRow>()).Where(r=>r.scope==scope).ToArray(),
                    dimensions=p.Registry.dimensions.Keys.ToArray()};
            }
            Check(request.operation=="validate","未知 Agent 命令；禁止写入正式工程。");
            Check(!String.IsNullOrWhiteSpace(request.archive),"缺少草稿归档。");
            string archive=Path.GetFullPath(request.archive);
            Check(!archive.StartsWith(p.Root.TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase),"草稿必须在工程树外。");
            var catalog=Decode<RefinementArchive.Catalog>(File.ReadAllText(Path.Combine(Path.GetDirectoryName(archive),"来源清单.json"),Encoding.UTF8));
            Check(catalog!=null&&catalog.projectId==p.RootId&&catalog.scope==scope,"草稿与工程身份不匹配。");
            var plan=RefinementArchive.Read(archive);
            Check(String.IsNullOrEmpty(request.expectedArchiveSha256)||plan.archiveSha256==request.expectedArchiveSha256,
                "草稿归档内容已变更。");
            Check(plan.scope==scope,"草稿与作用域不匹配。");
            Check(String.IsNullOrEmpty(plan.agentBaseRevision)||plan.agentBaseRevision==revision,"草稿基线已失效。");
            var index=plan.Index();var keys=new HashSet<string>(request.keys??new string[0]);
            Check(keys.All(index.ContainsKey),"未知草稿候选。");
            var issues=new Dictionary<string,string>();
            foreach(var row in plan.selectionRows.Where(r=>keys.Contains(r.key)))
                if(row.Dependencies().Any(k=>index.ContainsKey(k)&&!keys.Contains(k)))issues[row.key]="缺少候选依赖";
            var valid=new HashSet<string>(keys);
            valid.ExceptWith(Dependents(plan,issues.Keys));
            if(valid.Count>0)
                foreach(var entry in p.CheckSelection(plan,valid))issues[entry.Key]=entry.Value;
            return new{ok=true,protocolVersion=1,revision,scope,valid=issues.Count==0,issues,
                selected=plan.selectionRows.Where(r=>keys.Contains(r.key)).Select(r=>r.key).ToArray(),
                diff=plan.selectionRows.Where(r=>keys.Contains(r.key)).Select(r=>new{operation="adopt_candidate",row=r}).ToArray(),
                fingerprints=plan.selectionRows.ToDictionary(r=>r.key,r=>SemanticReview.Fingerprint(plan,r,index))};
        }
    }
}
}
