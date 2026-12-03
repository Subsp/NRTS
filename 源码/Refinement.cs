using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Text.RegularExpressions;

namespace LayerDesk {
public sealed class RefinementProof {
    public string owner,doc,location,sha256,text,observation,sourceId;
    public int start,end;
    public bool needsVisualReview;
    public string[] roles;
    public int[] region;
    public bool HasVisualObservation(){
        return needsVisualReview&&!String.IsNullOrWhiteSpace(observation)&&region!=null&&region.Length==4&&
            region.All(x=>x>=0&&x<=1000)&&region[0]<region[2]&&region[1]<region[3];
    }
    public RevisionScope versionScope;
    public EvidenceSource Citation(){return new EvidenceSource{owner=owner,file=doc,location=location,sha256=sha256,excerpt=text,sourceId=sourceId,versionScope=versionScope,
        observation=needsVisualReview?observation:null,region=needsVisualReview?region:null};}
}
public sealed class RefinementRow {
    public string terminalKind;
    public List<PinMember> members;
    public string key,kind,parent,owner,name,note,side,source,target;
    public string scope,left,right,leftId,rightId,roleSource;
    public string relationType,carrier,basis,direction,pathKind,via,variant,condition,dimension,claimLevel;
    public List<RefinementProof> evidence;
    public void CheckTerminals(){
        Project.Check(members!=null&&new[]{"单脚","同用途脚组","网络或边界"}.Contains(terminalKind),"电子端口缺少逐脚声明，请按当前规则重新生成："+name);
        const string pinList=@"^\s*(?:[Pp][Ii][Nn]\s+|引脚\s*|触点\s*)?[A-Za-z]{0,2}\d+(?:\s*[,，、/／;；]\s*[A-Za-z]{0,2}\d+)+(?=$|\s|[（(])";
        Project.Check(terminalKind=="同用途脚组"||!Regex.IsMatch(name,pinList),"列举多个引脚的端口需要逐脚声明："+name);
        if(terminalKind=="网络或边界"){Project.Check(members.Count==0,"网络或边界不能代替一组器件引脚。");return;}
        Project.Check(terminalKind=="单脚"?members.Count==1:members.Count>=2,"端口类别与引脚数不符："+name);
        Project.Check(members.All(m=>m!=null&&!String.IsNullOrWhiteSpace(m.pin)&&!String.IsNullOrWhiteSpace(m.role)&&!Regex.IsMatch(m.pin,pinList))&&
            members.Select(m=>m.pin.Trim()).Distinct(StringComparer.OrdinalIgnoreCase).Count()==members.Count,"引脚号或用途缺失，或成员重复："+name);
        if(terminalKind=="同用途脚组"){
            var first=members[0];
            Project.Check(!String.IsNullOrWhiteSpace(first.domain)&&!String.IsNullOrWhiteSpace(first.net)&&
                members.All(m=>m.role.Trim()==first.role.Trim()&&(m.domain??"").Trim()==first.domain.Trim()&&(m.net??"").Trim()==first.net.Trim()),
                "组内引脚用途、电气域或网络不同或待核："+name);
        }
    }
    public IEnumerable<string> Dependencies(){
        if(kind=="object")yield return parent;
        if(kind=="port"||kind=="binding")yield return owner;
        if(kind=="sketch"){if(!String.IsNullOrEmpty(leftId))yield return leftId;if(!String.IsNullOrEmpty(rightId))yield return rightId;}
        if(kind=="edge"){yield return source;yield return target;}
    }
}
public sealed class RefinementPlan {
    public int refinementVersion,layerVersion;
    public string scope,scopeName,dimension,policyVersion;
    public DimensionDefinition definition;
    public List<RefinementRow> selectionRows;
    public List<Dictionary<string,object>> deferred,invalidEvidence;
    public List<LayerReading> readings;
    public Dictionary<string,RefinementRow> Index(){
        Project.Check(refinementVersion==1&&selectionRows!=null,"请选择细化任务生成的“待语义复核.json”。");
        var rows=new Dictionary<string,RefinementRow>();
        foreach(var r in selectionRows){
            Project.Check(r!=null&&!String.IsNullOrWhiteSpace(r.key)&&!rows.ContainsKey(r.key)&&!String.IsNullOrWhiteSpace(r.name),"候选缺少名称或标识重复。");
            Project.Check(r.kind=="port"||r.kind=="edge"||r.kind=="object"||(layerVersion==1&&(r.kind=="binding"||r.kind=="sketch"&&dimension=="示意图")),"未知候选类型。");
            Project.Check(r.kind=="object"?r.key.StartsWith("@new:",StringComparison.Ordinal):!r.key.StartsWith("@",StringComparison.Ordinal),"候选标识无效。");
            Project.Check(r.evidence!=null&&r.evidence.Count>0&&r.evidence.All(p=>p!=null&&(!String.IsNullOrWhiteSpace(p.text)||p.HasVisualObservation())),"候选缺少有效证据。");
            foreach(string k in r.Dependencies()){
                if(r.kind=="edge")Project.Check(k!=null&&rows.ContainsKey(k)&&rows[k].kind=="port","候选连线缺少来源或目标端口。");
                else Project.Check(k!=null&&(k=="@module"||k.StartsWith("@id:",StringComparison.Ordinal)||(rows.ContainsKey(k)&&rows[k].kind=="object")),"候选的上级对象无效。");
            }
            rows.Add(r.key,r);
        }
        return rows;
    }
}

public sealed class LayerReading {public string doc,file,finding,note;}
public partial class Project {
    internal sealed class RowConflict:Exception {
        public readonly string Key;
        internal RowConflict(RefinementRow row,string reason):base(row.name+" · "+reason){Key=row.key;}
    }
    internal static HashSet<string> Dependents(RefinementPlan plan,IEnumerable<string> keys){
        var result=new HashSet<string>(keys);
        foreach(var r in plan.selectionRows)if(r.Dependencies().Any(result.Contains))result.Add(r.key);
        return result;
    }
    internal Dictionary<string,string> CheckSelection(RefinementPlan plan,IEnumerable<string> keys){
        var active=new HashSet<string>(keys);var issues=new Dictionary<string,string>();
        var snapshot=new Project(Root);
        using(var files=new ProofFiles()){
            while(active.Count>0){
                try{snapshot.CommitRefinement(plan,active,files,true);break;}
                catch(RowConflict ex){
                    foreach(var key in Dependents(plan,new[]{ex.Key})){
                        active.Remove(key);issues[key]=key==ex.Key?ex.Message:"依赖冲突项："+ex.Message;
                    }
                }
            }
        }
        return issues;
    }
    sealed class RefinementNode {
        public string Id,Name,Parent,Dir,Original;
        public Dictionary<string,object> Data;
        public bool Changed;
        public List<RevisionScope> Versions=new List<RevisionScope>();
        public List<RevisionScope> PortVersions=new List<RevisionScope>();
    }
    static string ComponentKey(string name){
        string bare=Regex.Replace(name,@"\b(?:v\d+[a-z0-9]*(?:[.-][a-z0-9]+)*|rev(?:ision)?(?:[\s.:-]+[a-z0-9]+|\d+[a-z0-9]*)(?:[.-][a-z0-9]+)*)\b"," ",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        bare=Regex.Replace(bare,@"\s+"," ").Trim();return bare.Length==0?name.Trim():bare;
    }
    static void CheckVersions(IEnumerable<RevisionScope> versions){
        foreach(var group in versions.Where(v=>v!=null).GroupBy(v=>ComponentKey(v.component),StringComparer.OrdinalIgnoreCase))
            Check(group.Select(v=>v.revision.Trim()).Distinct(StringComparer.OrdinalIgnoreCase).Count()==1,"同一部件存在不同版本的依据："+group.Key+" · "+
                String.Join(" / ",group.Select(v=>v.revision+"（"+v.file+" "+v.location+"）").Distinct()));
    }
    static List<Dictionary<string,object>> Entries(Dictionary<string,object> data,string field){
        object value;
        var entries=data.TryGetValue(field,out value)&&value!=null?((IEnumerable)value).Cast<Dictionary<string,object>>().ToList():new List<Dictionary<string,object>>();
        data[field]=entries;return entries;
    }
    static Dictionary<string,object> Raw(object value){return Decode<Dictionary<string,object>>(Json(value));}
    static string Field(Dictionary<string,object> data,string key){object v;return data.TryGetValue(key,out v)?v as string:null;}
    static bool MergeProofs(Dictionary<string,object> data,string field,IEnumerable<RefinementProof> proofs){
        var entries=Entries(data,field);bool changed=false;
        foreach(var proof in proofs){
            var same=entries.FirstOrDefault(e=>Field(e,"owner")==proof.owner&&Field(e,"file")==proof.doc&&Field(e,"location")==proof.location&&Field(e,"sha256")==proof.sha256&&Field(e,"excerpt")==proof.text&&
                (!String.IsNullOrWhiteSpace(proof.text)||Field(e,"observation")==proof.observation&&e.ContainsKey("region")&&Json(e["region"])==Json(proof.region)));
            if(same!=null){
                if(proof.versionScope!=null&&(!same.ContainsKey("versionScope")||same["versionScope"]==null)){same["versionScope"]=Raw(proof.versionScope);changed=true;}
                continue;
            }
            entries.Add(Raw(proof.Citation()));changed=true;
        }
        return changed;
    }
    void CheckLocation(string dir){
        string p=Path.GetFullPath(dir),root=Root.TrimEnd(Path.DirectorySeparatorChar);
        Check(Eq(p,root)||p.StartsWith(root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase),"候选目标超出工程。");
        while(!Eq(p,root)){Check(!File.Exists(DiskPath(p))&&(!Directory.Exists(DiskPath(p))||!IsLink(p)),"候选目录已变更。");p=Path.GetDirectoryName(p);}
    }
    void PublishChild(string path,string contents){
        string parent=Path.GetDirectoryName(path),stage=Path.Combine(Root,".layer-"+Key());
        Check(Directory.Exists(DiskPath(parent))&&!File.Exists(DiskPath(path))&&!Directory.Exists(DiskPath(path)),"子对象目录已存在或父对象已移动："+path);
        Directory.CreateDirectory(DiskPath(stage));string file=DiskPath(Path.Combine(stage,ObjectFile));
        try{WriteNew(file,contents);MoveDirectory(stage,path);}
        finally{if(File.Exists(file))File.Delete(file);if(Directory.Exists(DiskPath(stage)))Directory.Delete(DiskPath(stage));}
    }
    sealed class ProofFiles:IDisposable {
        readonly Dictionary<string,FileStream> handles=new Dictionary<string,FileStream>(StringComparer.OrdinalIgnoreCase);
        readonly Dictionary<string,string> hashes=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        readonly Dictionary<string,string[]> lines=new Dictionary<string,string[]>(StringComparer.OrdinalIgnoreCase);
        public void Verify(string path,RefinementProof proof){
            path=DiskPath(path);
            if(!handles.ContainsKey(path)){
                var stream=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read);
                handles.Add(path,stream);hashes.Add(path,SourceDocument.Hash(stream));
            }
            Check(Eq(hashes[path],proof.sha256),"原件内容已变更，请重新生成候选："+proof.doc);
            var ext=Path.GetExtension(path).ToLowerInvariant();
            bool text=SourceDocument.HasSourceLines(path);
            bool slide=SourceDocument.IsPresentation(path);
            Check(text||slide||new[]{".pdf",".png",".jpg",".jpeg",".webp"}.Contains(ext),"无法核对该格式的证据。");
            string at=text?"第"+proof.start+"-"+proof.end+"行":"第"+proof.start+"页";
            Check(proof.start>0&&proof.end>=proof.start&&at==proof.location&&(text||proof.start==proof.end),"原文定位无效："+proof.doc);
            if(!text&&!slide)return;
            string[] contents;
            if(!lines.TryGetValue(path,out contents)){
                contents=slide?SourceDocument.SlideText(File.ReadAllBytes(path)):SourceDocument.IsEasyEda(path)?SourceDocument.DesignLines(File.ReadAllBytes(path)):
                    Regex.Split(File.ReadAllText(path),@"\r\n|[\r\n\v\f\x1C-\x1E\x85\u2028\u2029]");lines.Add(path,contents);
            }
            Check(proof.end<=contents.Length,"引用超出原件范围。");
            if(slide&&proof.needsVisualReview){Check(proof.HasVisualObservation(),"图面引证缺少观察或有效的图面范围。");return;}
            Check(!proof.needsVisualReview,"行文本没有对应图页。");
            string fragment=String.Join(" ",contents.Skip(proof.start-1).Take(proof.end-proof.start+1));
            Check(Regex.Replace(fragment,@"\s+"," ").Contains(Regex.Replace(proof.text.Trim(),@"\s+"," ")),"引文与对应行不符："+proof.doc+" "+at);
        }
        public void Dispose(){foreach(var stream in handles.Values)stream.Dispose();}
    }
    public int ApplyRefinement(RefinementPlan plan,IEnumerable<string> checkedKeys){
        string token;using(var bytes=new MemoryStream(System.Text.Encoding.UTF8.GetBytes(Root.ToUpperInvariant())))token=SourceDocument.Hash(bytes);
        using(var gate=new Mutex(false,"Local\\NRTS-refinement-"+token)){
            bool locked=false;try{
                try{locked=gate.WaitOne(5000);}catch(AbandonedMutexException){locked=true;}
                Check(locked,"其他窗口正在采纳候选，请稍后重试。");
                using(var proofs=new ProofFiles())return new Project(Root).CommitRefinement(plan,checkedKeys,proofs);
            }finally{if(locked)gate.ReleaseMutex();}
        }
    }
    int CommitRefinement(RefinementPlan plan,IEnumerable<string> checkedKeys,ProofFiles proofFiles,bool checkOnly=false){
        var index=plan.Index();var selected=new HashSet<string>(checkedKeys);
        Check(selected.Count>0&&selected.All(index.ContainsKey),"请选择有效的候选项。");
        Check(Items.ContainsKey(plan.scope)&&Dimension(plan.dimension),"工程中找不到原对象或所选维度。");
        var rule=Registry.dimensions[plan.dimension];var previous=plan.definition;
        Check(CompatibleContract(plan.dimension,previous,rule),"维度规则已变更，请重新生成候选。");
        var rows=plan.selectionRows.Where(r=>selected.Contains(r.key)).ToList();
        foreach(var r in rows)Check(r.Dependencies().All(k=>!index.ContainsKey(k)||selected.Contains(k)),"勾选项缺少依赖的对象或端口。");
        var all=new List<RefinementNode>();var nodes=new Dictionary<string,RefinementNode>();
        var files=new Dictionary<string,string>();
        foreach(var id in Order.Where(x=>plan.layerVersion==1?x==plan.scope||Items[x].Parent==plan.scope:Below(x,plan.scope))){
            var it=Items[id];var n=new RefinementNode{Id=id,Name=it.Part.name,Dir=it.Dir,Parent=it.Parent,Original=it.Original,Data=Decode<Dictionary<string,object>>(it.Original)};
            n.Versions.AddRange(ObjectVersionSources(id,id==plan.scope).Select(s=>s.versionScope));
            n.PortVersions.AddRange(it.Part.ports.SelectMany(p=>p.sources??new List<EvidenceSource>()).Where(s=>s!=null&&s.versionScope!=null).Select(s=>s.versionScope));
            nodes.Add("@id:"+id,n);all.Add(n);if(id==plan.scope)nodes.Add("@module",n);
            foreach(var d in LayerLiterature.Collect(this,id))if(d.Path!=null)files[d.Owner+"\n"+d.FileName]=d.Path;
        }
        var byId=all.ToDictionary(n=>n.Id);
        Func<RefinementNode,List<RevisionScope>> ancestry=node=>{
            var versions=new List<RevisionScope>();
            while(node!=null){versions.AddRange(node.Versions);if(node.Parent==null||!byId.TryGetValue(node.Parent,out node))break;}
            return versions;
        };
        var pins=new Dictionary<string,End>();
        var links=LinkText==null?new Dictionary<string,object>():Decode<Dictionary<string,object>>(LinkText);
        var edgeRecords=Entries(links,"edges");var edges=Decode<List<Edge>>(Json(Links.edges));bool linksChanged=false;
        foreach(var r in rows){
          try{
            foreach(var proof in r.evidence){
                string path;Check(files.TryGetValue(proof.owner+"\n"+proof.doc,out path)&&File.Exists(DiskPath(path)),"找不到本范围内的证据："+proof.doc);
                CheckLocation(Path.GetDirectoryName(path));Check(!IsLink(path),"原件已改为链接。");
                proofFiles.Verify(path,proof);
                var v=proof.versionScope;
                if(v!=null){
                    Check(!String.IsNullOrWhiteSpace(v.component)&&!String.IsNullOrWhiteSpace(v.revision)&&v.excerpt!=null&&v.excerpt.Contains(v.revision)&&
                        files.TryGetValue(v.owner+"\n"+v.file,out path)&&File.Exists(DiskPath(path)),"缺少可核对的部件版本依据。");
                    CheckLocation(Path.GetDirectoryName(path));Check(!IsLink(path),"版本依据已改为链接。");
                    proofFiles.Verify(path,new RefinementProof{start=v.start,end=v.end,location=v.location,sha256=v.sha256,text=v.excerpt});
                }
            }
            var versions=r.evidence.Where(p=>p.versionScope!=null).Select(p=>p.versionScope).ToList();
            if(r.kind=="binding"){
                RefinementNode owner;Check(nodes.TryGetValue(r.owner,out owner)&&r.evidence.Any(p=>p.text!=null&&p.text.Contains(owner.Name)),"文献绑定的对象已更改。");
                owner.Changed|=MergeProofs(owner.Data,"literature",r.evidence);
            }else if(r.kind=="sketch"){
                Check(r.scope==plan.scope&&r.dimension=="示意图"&&new[]{"无向","单向","双向"}.Contains(r.direction),"示意关系的层次或方向无效。");
                GraphNames.CheckNew(r,plan.dimension,rule.types);
                CheckVersions(versions);
                foreach(var end in new[]{Tuple.Create(r.left,r.leftId),Tuple.Create(r.right,r.rightId)}){
                    Check(!String.IsNullOrWhiteSpace(end.Item1)&&r.evidence.Any(p=>p.text!=null&&p.text.Contains(end.Item1)),"示意角色缺少原名依据。");
                    Check(String.IsNullOrEmpty(end.Item2)||nodes.ContainsKey(end.Item2)&&nodes[end.Item2].Name==end.Item1,"示意对象已移动或更名。");
                }
                var records=Entries(links,"layerSketches");
                if(!records.Any(item=>Field(item,"scope")==plan.scope&&Field(item,"key")==r.key)){records.Add(Raw(r));linksChanged=true;}
            }else if(r.kind=="object"){
                if(plan.layerVersion==1)Check(r.parent=="@module"||r.parent=="@id:"+plan.scope,"只能新增本层直属对象。");
                RefinementNode parent;Check(nodes.TryGetValue(r.parent,out parent),"父对象已移动或不存在："+r.parent);
                var hits=all.Where(n=>n.Parent==parent.Id&&Eq(n.Name,r.name)).ToList();Check(hits.Count<=1,"存在多个同名子对象："+r.name);
                var n1=hits.FirstOrDefault();
                if(n1==null){
                    GraphNames.CheckNew(r,plan.dimension,rule.types);
                    string dir=ObjectDirectory(parent.Dir,r.name);CheckLocation(dir);
                    Check(!Directory.Exists(DiskPath(dir))&&!File.Exists(DiskPath(dir))&&!all.Any(n=>Eq(n.Dir,dir)),"目标名称已被占用："+r.name);
                    n1=new RefinementNode{Id=Key(),Name=r.name,Parent=parent.Id,Dir=dir,Changed=true};
                    n1.Data=Raw(new Part{id=n1.Id,name=r.name,note=r.note,kind="子对象",preferredDimension=plan.dimension,ports=new List<Port>(),nameSources=r.evidence.Select(p=>p.Citation()).ToList()});all.Add(n1);
                }
                byId[n1.Id]=n1;n1.Versions.AddRange(versions);CheckVersions(ancestry(n1).Concat(n1.PortVersions));
                nodes.Add(r.key,n1);n1.Changed|=MergeProofs(n1.Data,"literature",r.evidence);
            }else if(r.kind=="port"){
                RefinementNode node;Check(nodes.TryGetValue(r.owner,out node),"端口所属对象已移动或不存在："+r.owner);
                node.PortVersions.AddRange(versions);CheckVersions(ancestry(node).Concat(node.PortVersions));
                var ports=Entries(node.Data,"ports");var matches=ports.Where(p=>Field(p,"name")==r.name&&Field(p,"dimension")==plan.dimension).ToList();
                Check(matches.Count<=1,"同名端口不唯一："+node.Name+" / "+r.name);
                var port=matches.FirstOrDefault();
                if(port==null){GraphNames.CheckNew(r,plan.dimension,rule.types);port=Raw(new Port{id=Key(),name=r.name,side=r.side=="right"?"right":"left",dimension=plan.dimension});ports.Add(port);node.Changed=true;}
                if(plan.dimension==Electric&&rule.basis.Contains("文本网络表")){
                    r.CheckTerminals();
                    if(String.IsNullOrEmpty(Field(port,"terminalKind"))){
                        port["terminalKind"]=r.terminalKind;port["members"]=r.members;node.Changed=true;
                    }else{
                        var saved=Decode<Port>(Json(port));
                        Check(saved.terminalKind==r.terminalKind&&saved.members!=null&&
                            Json(saved.members.OrderBy(m=>m.pin,StringComparer.Ordinal).ToList())==Json(r.members.OrderBy(m=>m.pin,StringComparer.Ordinal).ToList()),
                            "已有端口的引脚声明与候选不同，请复核："+node.Name+" / "+r.name);
                    }
                }
                node.Changed|=MergeProofs(port,"sources",r.evidence);node.Changed|=MergeProofs(node.Data,"literature",r.evidence);
                pins.Add(r.key,new End{node=node.Id,port=Field(port,"id")});
            }else{
                var a=pins[r.source];var b=pins[r.target];
                CheckVersions(versions.Concat(ancestry(byId[a.node])).Concat(ancestry(byId[b.node])).Concat(
                    index[r.source].evidence.Concat(index[r.target].evidence).Select(p=>p.versionScope)));
                Check(!a.Same(b)&&r.dimension==plan.dimension&&rule.types.Contains(r.relationType)&&rule.basis.Contains(r.basis),"连线端点或维度依据已失效。");
                Check(new[]{"单向","双向","无向"}.Contains(r.direction)&&!String.IsNullOrWhiteSpace(r.carrier),"连线缺少方向或载荷。");
                Version policy;
                bool versioned=Version.TryParse(plan.policyVersion,out policy);
                if(versioned&&policy>=new Version(1,4)){
                    Check(new[]{"确定","参考构型","择一"}.Contains(r.variant)&&(r.variant!="择一"||!String.IsNullOrWhiteSpace(r.condition)),"构型或择一条件不完整。");
                    if(plan.dimension==Electric||plan.dimension==Mechanical)Check(r.pathKind=="直接"||r.pathKind=="经中介","电子及机械连线的通路性质无效。");
                }
                if(plan.dimension=="示意图"&&rule.basis.Contains("多处原文归纳"))
                    Check(r.pathKind=="示意关联"&&String.IsNullOrWhiteSpace(r.claimLevel),"示意图关系的通路性质或交付级别无效。");
                if(plan.dimension==Electric&&rule.basis.Contains("文本网络表")&&r.relationType=="同网连接")
                    Check(index[r.source].members.Concat(index[r.target].members).All(m=>(m.net??"").Trim()==r.carrier.Trim()),
                        "同网关系与端口逐脚记录的作用域网名不一致："+r.name);
                if(r.relationType=="接口配接"&&plan.dimension==Electric&&rule.basis.Contains("文本网络表")){
                    Check(r.direction=="无向"&&index[r.source].terminalKind=="网络或边界"&&index[r.target].terminalKind=="网络或边界"&&
                        (r.pathKind=="直接"&&String.IsNullOrWhiteSpace(r.via)||r.pathKind=="经中介"&&!String.IsNullOrWhiteSpace(r.via))&&
                        r.evidence.Any(p=>(p.roles??new string[0]).Contains("电气连通"))&&
                        (r.pathKind!="经中介"||r.evidence.Any(p=>(p.roles??new string[0]).Contains("中介")))&&
                        new[]{"文档明确说明互连","原理图连通","引脚对照"}.Contains(r.basis),"接口配接的边界端口、实际接线或中介证据不完整。");
                }
                if(versioned&&policy>=new Version(1,2)&&plan.dimension=="数据流"&&rule.basis.Contains("源码与配置闭合路径")){
                    var roles=new HashSet<string>(r.evidence.SelectMany(p=>p.roles??new string[0]));
                    Check(r.direction=="单向"&&new[]{"设计交付","运行观测"}.Contains(r.claimLevel)&&
                        roles.IsSupersetOf(new[]{"发送","载荷","接收"}),"软件交付缺少单向收发、载荷或交付级别。");
                    Check((r.claimLevel=="运行观测")==(r.basis=="运行收发记录")&&
                        (r.claimLevel!="运行观测"||roles.Contains("运行收发")),"运行观测缺少本次收发记录。");
                    Check(r.basis!="源码与配置闭合路径"||roles.Contains("路由匹配"),"源码与配置没有闭合路由。");
                }
                var existing=edges.FirstOrDefault(e=>{
                    if(!(e.from.Same(a)&&e.to.Same(b))&&!(e.from.Same(b)&&e.to.Same(a)))return false;
                    if(e.MatchesReview()&&e.review.variant=="择一"&&r.variant=="择一"&&!String.IsNullOrWhiteSpace(e.review.condition)&&
                        !String.IsNullOrWhiteSpace(r.condition)&&e.review.condition!=r.condition)return false;
                    // Multiple documented deliveries can share an interface, including request and reply.
                    if(plan.dimension=="数据流"&&e.MatchesReview()&&r.direction=="单向"&&e.review.direction=="单向"){
                        if(!e.from.Same(a)||e.review.carrier!=r.carrier)return false;
                        if(!String.IsNullOrEmpty(e.review.claimLevel)&&!String.IsNullOrEmpty(r.claimLevel)&&e.review.claimLevel!=r.claimLevel)return false;
                    }
                    return true;
                });
                if(existing!=null){
                    Check(existing.name==r.name&&existing.MatchesReview()&&existing.review.direction==r.direction&&
                        (r.direction!="单向"||existing.from.Same(a))&&existing.review.carrier==r.carrier&&existing.review.variant==r.variant&&
                        existing.review.condition==r.condition&&existing.review.pathKind==r.pathKind&&existing.review.relationType==r.relationType&&
                        (String.IsNullOrWhiteSpace(r.via)||(existing.review.note??"").Contains(r.via)),
                        byId[a.node].Name+" / "+index[r.source].name+" 与 "+byId[b.node].Name+" / "+index[r.target].name+
                        " 已有连线「"+existing.name+"」，与候选「"+r.name+"」的定义不同。");
                    var record=edgeRecords.First(e=>Field(e,"id")==existing.id);
                    var reviewRecord=(Dictionary<string,object>)record["review"];
                    if(!String.IsNullOrEmpty(r.claimLevel)&&String.IsNullOrEmpty(existing.review.claimLevel)){
                        existing.review.claimLevel=r.claimLevel;reviewRecord["claimLevel"]=r.claimLevel;linksChanged=true;
                    }
                    linksChanged|=MergeProofs(reviewRecord,"sources",r.evidence);
                    continue;
                }
                GraphNames.CheckNew(r,plan.dimension,rule.types);
                var edge=new Edge{id=Key(),name=r.name,dimension=plan.dimension,from=a,to=b};
                edge.review=new EdgeReview{name=r.name,dimension=plan.dimension,from=a,to=b,relationType=r.relationType,carrier=r.carrier,
                    pathKind=r.pathKind,variant=r.variant,condition=r.condition,direction=r.direction,claimLevel=r.claimLevel,note=String.Join(" · ",new[]{r.basis,r.via}.Where(x=>!String.IsNullOrWhiteSpace(x))),sources=r.evidence.Select(p=>p.Citation()).ToList()};
                edges.Add(edge);edgeRecords.Add(Raw(edge));linksChanged=true;
            }
          }catch(InvalidDataException ex){if(checkOnly||plan.layerVersion==1)throw new RowConflict(r,ex.Message);throw;}
        }
        if(checkOnly)return 0;
        var undo=new Stack<Action>();int count=0;
        try{
            foreach(var node in all.Where(n=>n.Changed)){
                CheckLocation(node.Dir);var file=Path.Combine(node.Dir,ObjectFile);var next=Json(node.Data);
                if(node.Original==null){
                    PublishChild(node.Dir,next);
                    undo.Push(()=>{Check(Read(file)==next&&Directory.GetFileSystemEntries(DiskPath(node.Dir)).Length==1,"新对象已被其他窗口修改。");File.Delete(DiskPath(file));Directory.Delete(DiskPath(node.Dir));});
                }else{Write(file,next,node.Original);undo.Push(()=>Write(file,node.Original,next));}
                count++;
            }
            if(linksChanged){
                var fresh=new Project(Root);var next=Json(links);fresh.ReadLinks(next);
                Write(Path.Combine(Root,LinksFile),next,LinkText);count++;
            }
        }catch(Exception failure){
            if(undo.Count>0&&LinkText!=Read(Path.Combine(Root,LinksFile))){
                // Another editor may already have connected a new endpoint. Keep its supporting objects valid.
                throw new IOException("另一个窗口同时保存了关系。已保留已写入的对象和端口，请刷新后重试；已有项会复用。",failure);
            }
            var errors=new List<string>();
            foreach(var action in undo){try{action();}catch(Exception e){errors.Add(e.Message);}}
            if(errors.Count>0)throw new IOException(failure.Message+"；部分数据在撤回时被修改，请刷新核查："+String.Join(" / ",errors),failure);
            throw;
        }
        return count;
    }
}
}
