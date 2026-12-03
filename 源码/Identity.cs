using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;

namespace LayerDesk {
public sealed class Mention {
    public string id,label,owner,file,documentId,location,anchor,contextId,category,sourceHash;
    public int[] region;
    public string Key(){
        var values=String.IsNullOrEmpty(documentId)?new[]{owner,file}:new[]{documentId};
        return "m-"+Project.IdentityHash(values.Concat(new[]{location,String.Join(",",region??new int[0]),label,anchor,contextId}).ToArray()).Substring(0,32);
    }
}
public sealed class IdentityDecision {
    public string id,mentionId,targetId,status,basis,utc,undoOf,sourceHash;
}
public sealed class ViewOccurrence {
    public string id,scope,dimension,contextId,mentionId;
    internal static ViewOccurrence From(RefinementRow r,bool left){
        var mention=Project.MentionOf(r,left);
        return new ViewOccurrence{id="occ-"+Project.IdentityHash(r.scope,r.dimension,mention.contextId,mention.id).Substring(0,32),
            scope=r.scope,dimension=r.dimension,contextId=mention.contextId,mentionId=mention.id};
    }
}
public partial class Project {
    internal static readonly string[] Categories={"未指定","物理设备","软件","算法","数据","功能角色"};
    internal static string IdentityHash(params string[] values){
        var serial=String.Join(".",values.Select(v=>Convert.ToBase64String(Encoding.UTF8.GetBytes(v??""))));
        using(var stream=new MemoryStream(Encoding.ASCII.GetBytes(serial)))return SourceDocument.Hash(stream);
    }
    internal string CandidateObjectId(string parent,RefinementRow r){
        var anchors=r.evidence.Select(p=>IdentityHash(DocumentId(p.owner,p.doc),p.location,p.text)).Distinct().OrderBy(x=>x,StringComparer.Ordinal);
        return "obj-"+IdentityHash(parent,r.key,r.name,String.Join("/",anchors)).Substring(0,32);
    }
    internal string ResolvedObjectId(string parent,RefinementRow row){
        return String.IsNullOrEmpty(row.resolvedId)?CandidateObjectId(parent,row):row.resolvedId;
    }
    internal static string ResolvedPortId(string owner,RefinementRow row){
        return String.IsNullOrEmpty(row.resolvedId)?"port-"+IdentityHash(owner,row.key,row.dimension,row.name).Substring(0,32):row.resolvedId;
    }
    internal string ObjectIdentityFingerprint(string id){
        var item=Items[id];return IdentityHash(item.Part.id,item.Parent,item.Part.name,item.Part.category);
    }
    internal static string PortIdentityFingerprint(Port port){
        return IdentityHash(port.id,port.name,port.dimension,port.terminalKind,
            PinDefinitionsFingerprint(port.members));
    }
    internal static string PinDefinitionsFingerprint(IEnumerable<PinMember> members){
        return IdentityHash((members??new List<PinMember>()).OrderBy(m=>m.pin,StringComparer.Ordinal)
            .Select(m=>IdentityHash(m.pin,m.role,m.domain,m.net)).ToArray());
    }
    internal static string RelationFingerprint(object record){return IdentityHash(Json(SemanticReview.Canonical(Decode<object>(Json(record)))));}
    internal string ExistingRelationFingerprint(string id,bool sketch){
        if(LinkText==null)return null;
        var raw=Decode<Dictionary<string,object>>(LinkText);
        var record=Entries(raw,sketch?"layerSketches":"edges").SingleOrDefault(r=>Field(r,sketch?"key":"id")==id);
        return record==null?null:RelationFingerprint(record);
    }
    internal static Mention MentionOf(RefinementRow r,bool left){
        var m=left?r.leftMention:r.rightMention;
        if(m!=null)return m;
        // Older drafts contain no endpoint-level locator; keep separate occurrences until a reviewer maps them.
        string label=left?r.left:r.right;
        return new Mention{id="legacy-"+IdentityHash(r.scope,r.key,left?"left":"right").Substring(0,32),
            label=label,contextId=r.condition,category="未指定",sourceHash=IdentityHash((r.evidence??new List<RefinementProof>())
                .Select(p=>IdentityHash(p.owner,p.doc,p.sha256)).Distinct().OrderBy(v=>v,StringComparer.Ordinal).ToArray())};
    }
    internal void ValidateMention(RefinementRow r,bool left){
        string label=left?r.left:r.right;
        var m=left?r.leftMention:r.rightMention;
        Check(!String.IsNullOrWhiteSpace(label),"示意端点缺少原名。");
        Func<RefinementProof,string,bool> contains=(p,s)=>(p.text??"").Contains(s)||(p.observation??"").Contains(s);
        if(m==null){Check(r.evidence.Any(p=>contains(p,label)),"旧示意角色缺少原名依据。");return;}
        Check(!String.IsNullOrWhiteSpace(m.owner)&&!String.IsNullOrWhiteSpace(m.file)&&!String.IsNullOrWhiteSpace(m.location)&&
            (String.IsNullOrEmpty(m.documentId)||m.documentId==DocumentId(m.owner,m.file))&&m.id==m.Key()&&m.label==label&&!String.IsNullOrEmpty(m.anchor)&&m.anchor.Contains(label)&&Categories.Contains(m.category)
            &&(m.contextId??"")==((r.condition??"").Trim()),"端点提及标识、原名、类别或场景无效。");
        Check(r.evidence.Any(p=>p.owner==m.owner&&p.doc==m.file&&p.location==m.location&&p.sha256==m.sourceHash&&contains(p,m.anchor)&&
            (p.region??new int[0]).SequenceEqual(m.region??new int[0])),"端点的定位与取证内容不符："+label);
    }
    internal string ObjectPath(string id){
        var parts=new Stack<string>();for(string k=id;k!=null;k=Items[k].Parent)parts.Push(Items[k].Part.name);
        return String.Join(" / ",parts);
    }
    internal static string ShortId(string id){
        string code=id??"";return code.Length>10?code.Substring(Math.Max(0,code.Length-8)):code;
    }
    internal string EndpointText(End end){
        var p=Items[end.node].Part.ports.First(x=>x.id==end.port);
        // Two ports can share a label and the same suffix. Use the full port ID only in that case.
        string slot=ShortId(p.id);
        if(Items[end.node].Part.ports.Count(other=>other.name==p.name&&ShortId(other.id)==slot)>1)slot=p.id;
        return ObjectPath(end.node)+" ["+ShortId(end.node)+"] / "+p.name+" ["+slot+"]"+(String.IsNullOrEmpty(p.terminalKind)?"":" · "+p.terminalKind);
    }
    internal IdentityDecision Decision(string mention){
        var history=(Links.identityHistory??new List<IdentityDecision>()).Where(d=>d!=null&&d.mentionId==mention).ToList();
        var undone=new HashSet<string>(history.Where(d=>!String.IsNullOrEmpty(d.undoOf)).Select(d=>d.undoOf));
        return history.LastOrDefault(d=>String.IsNullOrEmpty(d.undoOf)&&!undone.Contains(d.id));
    }
    internal static bool Confirmed(Mention m,IdentityDecision d){
        return d!=null&&d.status=="已确认"&&d.sourceHash==m.sourceHash;
    }
    internal string IdentityStatus(Mention m,IdentityDecision d){
        if(d==null)return "待核";
        if(d.status=="已确认"&&!Confirmed(m,d))return "修订待核";
        if(d.targetId!=null&&!Items.ContainsKey(d.targetId))return "对象失效";
        return d.status;
    }
    internal bool HasExplicitMentionIdentity(string mention){
        return (Links.layerSketches??new List<RefinementRow>()).Any(r=>
            r.leftIdentityMode!=null&&MentionOf(r,true).id==mention||r.rightIdentityMode!=null&&MentionOf(r,false).id==mention);
    }
    void ValidateIdentityHistory(Relations links){
        var entries=new Dictionary<string,IdentityDecision>();var undone=new HashSet<string>();
        foreach(var d in links.identityHistory??new List<IdentityDecision>()){
            Check(d!=null&&!String.IsNullOrWhiteSpace(d.id)&&!entries.ContainsKey(d.id)&&!String.IsNullOrWhiteSpace(d.mentionId)&&
                !String.IsNullOrWhiteSpace(d.basis)&&new[]{"待核","候选","拒绝","已确认","撤销"}.Contains(d.status),"对象对应历史条目损坏。");
            if(d.status=="撤销"){
                IdentityDecision prior;
                Check(d.undoOf!=null&&entries.TryGetValue(d.undoOf,out prior)&&prior.status!="撤销"&&prior.mentionId==d.mentionId&&undone.Add(d.undoOf),"对应判断撤销记录无效。");
            }else if(d.status!="待核")Check(!String.IsNullOrEmpty(d.targetId),"对应判断缺少目标对象标识。");
            entries.Add(d.id,d);
        }
    }
    internal void DecideIdentity(string mention,string target,string status,string basis){
        Check(!HasExplicitMentionIdentity(mention),"这个提及已有按关系保存的明确对应。请更新建议，在主拓扑修改对应后应用；全局对应判断不能改写这些端点。");
        var current=(Links.layerSketches??new List<RefinementRow>()).SelectMany(r=>new[]{MentionOf(r,true),MentionOf(r,false)}).Where(m=>m.id==mention).ToList();
        Check(current.Count>0,"请先采纳此示意提及。");
        Check(current.Select(m=>m.sourceHash).Distinct().Count()==1,"同一提及含不同原件版本，请先核对各条示意依据。");
        var previous=Decision(mention);
        Check(new[]{"已确认","候选","拒绝","待核","撤销"}.Contains(status)&&!String.IsNullOrWhiteSpace(basis),"请选择对应结论并填写依据。");
        if(status=="撤销")Check(previous!=null,"没有可撤销的对应判断。");
        else if(status!="待核")Check(target!=null&&Items.ContainsKey(target),"请选择工程中的对应对象。");
        var decision=new IdentityDecision{id=Key(),mentionId=mention,targetId=status=="待核"||status=="撤销"?null:target,
            status=status,basis=basis.Trim(),sourceHash=current[0].sourceHash,utc=DateTime.UtcNow.ToString("o"),undoOf=status=="撤销"?previous.id:null};
        var raw=Decode<Dictionary<string,object>>(LinkText);Entries(raw,"identityHistory").Add(Raw(decision));SetLinks(Json(raw));
    }
    internal static void UnionSources(List<EvidenceSource> destination,IEnumerable<EvidenceSource> incoming){
        var all=destination.Concat(incoming).Where(s=>s!=null).GroupBy(s=>IdentityHash(s.owner,s.file,s.location,s.sha256,s.excerpt,s.observation,
            String.Join(",",s.region??new int[0]),s.versionScope==null?"":Json(s.versionScope))).OrderBy(g=>g.Key,StringComparer.Ordinal).Select(g=>g.First()).ToList();
        destination.Clear();destination.AddRange(all);
    }
}
}
