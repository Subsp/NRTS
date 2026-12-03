using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;

namespace LayerDesk {
internal sealed class EvidenceStatus {
    Dictionary<string,string> byProof;
    static string Key(EvidenceSource s){return s.owner+"\n"+s.file+"\n"+s.sha256;}
    internal string Describe(IEnumerable<EvidenceSource> sources){
        var records=byProof;
        if(sources==null)return "";
        foreach(var s in sources.Where(x=>x!=null)){
            string value;if(records==null||!records.TryGetValue(Key(s),out value))return "原件待核验";
            if(value!="原件有效")return value;
        }
        return sources.Any()?"原件有效":"";
    }
    internal bool Stale(IEnumerable<EvidenceSource> sources){string s=Describe(sources);return s=="原件缺失"||s=="原件已变化"||s=="无法读取原件";}
    internal void Refresh(Project p,CancellationToken token){
        var results=new Dictionary<string,string>();var hashes=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        var paths=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        foreach(var item in p.Items.Values)foreach(var f in item.Files)paths[item.Part.id+"\n"+Project.DocumentKey(item,f)]=f;
        var parts=p.Items.Values.Select(it=>it.Part);
        var empty=new List<EvidenceSource>();
        var sources=parts.SelectMany(part=>(part.literature??empty).Concat(part.nameSources??empty).Concat(part.ports.SelectMany(port=>port.sources??empty)))
            .Concat(p.Links.edges.Where(e=>e.review!=null).SelectMany(e=>e.review.sources??empty))
            .Concat((p.Links.layerSketches??new List<RefinementRow>()).SelectMany(r=>r.evidence.Select(x=>x.Citation())));
        Func<string,string,string,string> check=(owner,file,digest)=>{
            string path,actual;if(!paths.TryGetValue(owner+"\n"+file,out path)||!File.Exists(path))return "原件缺失";
            if(String.IsNullOrEmpty(digest))return "原件待核验";
            if(!hashes.TryGetValue(path,out actual)){
                try{using(var f=File.OpenRead(path))actual=SourceDocument.Hash(f);}
                catch(IOException){actual="";}catch(UnauthorizedAccessException){actual="";}
                hashes[path]=actual;
            }
            return actual==""?"无法读取原件":String.Equals(digest,actual,StringComparison.OrdinalIgnoreCase)?"原件有效":"原件已变化";
        };
        foreach(var s in sources.Where(x=>x!=null)){
            token.ThrowIfCancellationRequested();var k=Key(s);
            var value=check(s.owner,s.file,s.sha256);
            if(value=="原件有效"&&s.versionScope!=null)value=check(s.versionScope.owner,s.versionScope.file,s.versionScope.sha256);
            string previous;if(!results.TryGetValue(k,out previous)||previous=="原件有效")results[k]=value;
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
