using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;

namespace LayerDesk {
internal sealed class EvidenceStatus {
    internal enum FileState { None, Match, Pending, NotLocated, Changed, Unreadable }
    volatile Dictionary<string,FileState> byProof;
    static string Key(EvidenceSource s){
        var v=s.versionScope;
        return Project.Json(new[]{s.owner,s.file,s.sha256,s.documentId,v==null?null:v.owner,v==null?null:v.file,v==null?null:v.sha256,v==null?null:v.documentId});
    }
    internal FileState Inspect(IEnumerable<EvidenceSource> sources){
        var records=byProof;var worst=FileState.None;
        foreach(var s in sources??Enumerable.Empty<EvidenceSource>()){
            if(s==null)continue;FileState value;
            if(records==null||!records.TryGetValue(Key(s),out value))value=FileState.Pending;
            if(value>worst)worst=value;
        }
        return worst;
    }
    internal string Describe(IEnumerable<EvidenceSource> sources){
        switch(Inspect(sources)){
            case FileState.Match:return "来源文件内容与取证时一致";
            case FileState.Changed:return "来源文件内容与取证时不同";
            case FileState.NotLocated:return "无法定位引用的来源文件";
            case FileState.Unreadable:return "无法读取来源文件";
            case FileState.Pending:return "来源文件内容尚未核对";
            default:return "";
        }
    }
    internal bool Stale(IEnumerable<EvidenceSource> sources){return Inspect(sources)>=FileState.NotLocated;}
    internal void Refresh(Project p,CancellationToken token){
        var results=new Dictionary<string,FileState>();var hashes=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        var paths=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        foreach(var item in p.Items.Values)foreach(var f in item.Files)paths[item.Part.id+"\\n"+Project.DocumentKey(item,f)]=f;
        var parts=p.Items.Values.Select(it=>it.Part);
        var empty=new List<EvidenceSource>();
        var sources=parts.SelectMany(part=>(part.literature??empty).Concat(part.nameSources??empty).Concat(part.ports.SelectMany(port=>port.sources??empty)))
            .Concat(p.Links.edges.Where(e=>e.review!=null).SelectMany(e=>e.review.sources??empty))
            .Concat((p.Links.layerSketches??new List<RefinementRow>()).SelectMany(r=>r.evidence.Select(x=>x.Citation())));
        Func<string,string,string,string,FileState> check=(owner,file,digest,id)=>{
            string path=null,actual;
            try{if(!String.IsNullOrWhiteSpace(file))path=p.ResolveSourceRevision(String.IsNullOrEmpty(id)?p.DocumentId(owner,file):id,digest);}
            catch(IOException){return FileState.Unreadable;}catch(UnauthorizedAccessException){return FileState.Unreadable;}
            if(path==null&&(!paths.TryGetValue(owner+"\\n"+file,out path)||(!String.IsNullOrEmpty(id)&&p.DocumentId(owner,file)!=id)))
                path=LayerLiterature.Resolve(p,new EvidenceSource{owner=owner,file=file,sha256=digest,documentId=id});
            if(path==null)return FileState.NotLocated;
            if(!hashes.TryGetValue(path,out actual)){
                try{using(var stream=File.OpenRead(Project.DiskPath(path)))actual=SourceDocument.Hash(stream);}
                catch(FileNotFoundException){return FileState.NotLocated;}catch(DirectoryNotFoundException){return FileState.NotLocated;}
                catch(IOException){return FileState.Unreadable;}catch(UnauthorizedAccessException){return FileState.Unreadable;}
                hashes[path]=actual;
            }
            if(String.IsNullOrEmpty(digest))return FileState.Pending;
            if(String.Equals(digest,actual,StringComparison.OrdinalIgnoreCase))return FileState.Match;
            var matched=LayerLiterature.Resolve(p,new EvidenceSource{owner=owner,file=file,sha256=digest,documentId=id});
            return matched==null?FileState.Changed:FileState.Match;
        };
        foreach(var s in sources.Where(x=>x!=null)){
            token.ThrowIfCancellationRequested();string k=Key(s);if(results.ContainsKey(k))continue;
            var value=check(s.owner,s.file,s.sha256,s.documentId);
            if(s.versionScope!=null){
                var v=s.versionScope;var version=check(v.owner,v.file,v.sha256,v.documentId);
                if(version>value)value=version;
            }
            results[k]=value;
        }
        byProof=results;
    }
}
public partial class Project {internal EvidenceStatus evidenceStatus=new EvidenceStatus();}
public partial class MainForm {
    CancellationTokenSource evidenceCheck;
    async void RefreshProofStatus(Project p){
        if(evidenceCheck!=null)evidenceCheck.Cancel();
        var next=new CancellationTokenSource();evidenceCheck=next;
        try{
            await Task.Run(()=>p.evidenceStatus.Refresh(p,next.Token),next.Token);
            if(!IsDisposed&&!Disposing&&model==p){canvas.Invalidate();Details();}
        }catch(OperationCanceledException){}catch(Exception ex){if(!IsDisposed&&!Disposing&&model==p)SetStatus("证据核验失败 · "+ex.Message,true);}
        finally{if(evidenceCheck==next)evidenceCheck=null;next.Dispose();}
    }
}
}
