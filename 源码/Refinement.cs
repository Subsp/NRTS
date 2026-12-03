using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Text.RegularExpressions;

namespace LayerDesk {
public sealed class RefinementProof {
    public string owner,doc,location,sha256,text,observation,sourceId,documentId;
    public string read_id;
    public int start,end;
    public bool needsVisualReview;
    public string[] roles;
    public int[] region;
    public bool HasVisualObservation(){
        return needsVisualReview&&!String.IsNullOrWhiteSpace(observation)&&region!=null&&region.Length==4&&
            region.All(x=>x>=0&&x<=1000)&&region[0]<region[2]&&region[1]<region[3];
    }
    public RevisionScope versionScope;
    public EvidenceSource Citation(){return new EvidenceSource{documentId=documentId,owner=owner,file=doc,location=location,sha256=sha256,excerpt=text,sourceId=sourceId,versionScope=versionScope,
        observation=needsVisualReview?observation:null,region=needsVisualReview?region:null};}
}
public sealed class RefinementRow {
    internal bool projectionReference;
    // A graph edit chooses identity explicitly; labels remain the original source names.
    // Null is a legacy archive, not permission to infer identity from a matching label.
    public string identityMode,resolvedId,identityFingerprint;
    public string leftIdentityMode,rightIdentityMode;
    public string replacesEdgeId,replacesSketchKey,replacedFingerprint;
    public bool referenceOnly;
    public string bindingRole;
    public SemanticDecision semanticReview;
    public string reviewQuestion;
    public string terminalKind;
    public List<PinMember> members;
    public string key,kind,parent,owner,name,note,side,source,target;
    public string scope,left,right,leftId,rightId,roleSource;
    public Mention leftMention,rightMention;
    public ViewOccurrence leftOccurrence,rightOccurrence;
    public string conflictGroup;
    public string[] supportingBases;
    public string relationType,carrier,basis,direction,pathKind,via,variant,condition,dimension,claimLevel;
    public List<RefinementProof> evidence;
    public void CheckTerminals(){
        Project.Check(members!=null&&new[]{"单脚","同用途脚组","网络或边界"}.Contains(terminalKind),"电子端口“"+name+"”缺少可识别的端口类别或引脚清单。请按当前建模规则重新生成建议，并核对端口类别和每个引脚的记录。");
        const string pinList=@"^\s*(?:[Pp][Ii][Nn]\s+|引脚\s*|触点\s*)?[A-Za-z]{0,2}\d+(?:\s*[,，、/／;；]\s*[A-Za-z]{0,2}\d+)+(?=$|\s|[（(])";
        Project.Check(terminalKind=="同用途脚组"||!Regex.IsMatch(name,pinList),"列举多个引脚的端口需要逐脚声明："+name);
        if(terminalKind=="网络或边界"){Project.Check(members.Count==0,"网络或边界不能代替一组器件引脚。");return;}
        Project.Check(terminalKind=="单脚"?members.Count==1:members.Count>=2,"端口类别与引脚数不符："+name);
        Project.Check(members.All(m=>m!=null&&!String.IsNullOrWhiteSpace(m.pin)&&!String.IsNullOrWhiteSpace(m.role)&&!Regex.IsMatch(m.pin,pinList))&&
            members.Select(m=>m.pin.Trim()).Distinct(StringComparer.OrdinalIgnoreCase).Count()==members.Count,"端口“"+name+"”的引脚清单不完整或有重复。请每条记录只填一个引脚号及其用途，并检查是否重复列出了同一引脚。");
        if(terminalKind=="同用途脚组"){
            var first=members[0];
            Project.Check(!String.IsNullOrWhiteSpace(first.domain)&&!String.IsNullOrWhiteSpace(first.net)&&
                members.All(m=>m.role.Trim()==first.role.Trim()&&(m.domain??"").Trim()==first.domain.Trim()&&(m.net??"").Trim()==first.net.Trim()),
                "端口“"+name+"”暂不能合并为同用途脚组：各引脚的用途、电气域或网络信息不完整，或记录彼此不同。请逐个核对，再决定是否分成不同端口。");
        }
    }
    public IEnumerable<string> Dependencies(){
        if(kind=="object")yield return parent;
        if(kind=="port"||kind=="binding")yield return owner;
        if(kind=="sketch"){if(leftIdentityMode!="independent"&&!String.IsNullOrEmpty(leftId))yield return leftId;if(rightIdentityMode!="independent"&&!String.IsNullOrEmpty(rightId))yield return rightId;}
        if(kind=="edge"){yield return source;yield return target;}
    }
}
public sealed class RefinementPlan {
    public int refinementVersion,layerVersion;
    public string scope,scopeName,dimension,policyVersion,previousArchive;
    public DimensionDefinition definition;
    public List<RefinementRow> selectionRows;
    public List<Dictionary<string,object>> deferred,invalidEvidence,evidence;
    internal IEnumerable<ReviewNote> DeferredNotes(){
        var catalog=new Dictionary<string,Dictionary<string,object>>(StringComparer.Ordinal);
        foreach(var proof in evidence??new List<Dictionary<string,object>>()){
            object id;if(proof!=null&&proof.TryGetValue("id",out id)&&id is string)
                catalog[(string)id]=catalog.ContainsKey((string)id)?null:proof;
        }
        foreach(var entry in deferred??new List<Dictionary<string,object>>())if(entry!=null)yield return new ReviewNote(entry,scope,dimension,catalog);
    }
    public List<LayerReading> readings;
    public Dictionary<string,string> previousDecisions;
    internal string archiveFolder,decisionFile;
    internal Dictionary<string,SemanticReview.Event> visualEvents;
    internal Dictionary<string,RefinementArchive.Document> visualDocuments;
    internal Dictionary<string,SemanticDecision> approvals=new Dictionary<string,SemanticDecision>();
    public string PreviousDecision(string key){string s;return previousDecisions!=null&&previousDecisions.TryGetValue(key,out s)?"上轮决定 · "+s:"";}
    public Dictionary<string,RefinementRow> Index(){
        Project.Check(refinementVersion==1&&selectionRows!=null,"请选择细化任务生成的“待语义复核.json”。");
        var rows=new Dictionary<string,RefinementRow>();
        foreach(var r in selectionRows){
            Project.Check(r!=null&&!String.IsNullOrWhiteSpace(r.key)&&!rows.ContainsKey(r.key)&&!String.IsNullOrWhiteSpace(r.name),"候选缺少名称或标识重复。");
            Project.Check(r.kind=="port"||r.kind=="edge"||r.kind=="object"||(layerVersion==1&&(r.kind=="binding"||r.kind=="sketch"&&dimension=="示意图")),"未知候选类型。");
            Project.Check(r.kind=="object"?r.key.StartsWith("@new:",StringComparison.Ordinal):!r.key.StartsWith("@",StringComparison.Ordinal),"候选标识无效。");
            Project.Check(r.identityMode==null||(r.kind=="object"||r.kind=="port")&&new[]{"new","existing","unresolved"}.Contains(r.identityMode)&&!String.IsNullOrWhiteSpace(r.resolvedId),"建议的对象或端口对应无效。");
            Project.Check(r.identityMode!=null||String.IsNullOrEmpty(r.resolvedId)&&String.IsNullOrEmpty(r.identityFingerprint),"显式对象或端口标识缺少对应方式。");
            Project.Check(!r.referenceOnly||r.kind=="port"&&r.identityMode=="existing","只有明确指定的已有端口可以作为端点引用。");
            Project.Check(r.evidence!=null&&(r.referenceOnly||r.evidence.Count>0)&&r.evidence.All(p=>p!=null&&(!String.IsNullOrWhiteSpace(p.text)||p.HasVisualObservation())),"建议“"+r.name+"”缺少可核对的依据。请提供引用原文；仅有图像时，还需记录观察内容和图中范围。");
            foreach(var mode in new[]{r.leftIdentityMode,r.rightIdentityMode})Project.Check(mode==null||r.kind=="sketch"&&(mode=="mapped"||mode=="independent"),"示意端点对应方式无效。");
            if(r.kind=="sketch")Project.Check((r.leftIdentityMode!="mapped"||!String.IsNullOrEmpty(r.leftId))&&(r.rightIdentityMode!="mapped"||!String.IsNullOrEmpty(r.rightId)),"已对应的示意端点缺少对象标识。");
            Project.Check((String.IsNullOrEmpty(r.replacesEdgeId)||r.kind=="edge")&&(String.IsNullOrEmpty(r.replacesSketchKey)||r.kind=="sketch"&&r.replacesSketchKey!=r.key)&&
                ((String.IsNullOrEmpty(r.replacesEdgeId)&&String.IsNullOrEmpty(r.replacesSketchKey))||!String.IsNullOrWhiteSpace(r.replacedFingerprint)),"待替换关系的类型或记录指纹无效。");
            foreach(string k in r.Dependencies()){
                if(r.kind=="edge")Project.Check(k!=null&&rows.ContainsKey(k)&&rows[k].kind=="port","候选连线缺少来源或目标端口。");
                else Project.Check(k!=null&&(k=="@module"||k.StartsWith("@id:",StringComparison.Ordinal)||(rows.ContainsKey(k)&&rows[k].kind=="object")),"建议“"+r.name+"”引用的对象“"+k+"”无法识别。请检查该对象是否属于本次生成范围，以及新增对象是否已列在它之前。");
            }
            rows.Add(r.key,r);
        }
        return rows;
    }
}

public sealed class LayerReading {public string doc,file,finding,note,documentId;}
public partial class Project {
    internal sealed class RowConflict:Exception {
        public readonly string Key;
        internal RowConflict(RefinementRow row,string reason):base(row.name+" · "+reason){Key=row.key;}
    }
    internal static HashSet<string> Dependents(RefinementPlan plan,IEnumerable<string> keys){
        var result=new HashSet<string>(keys);
        bool changed;do{changed=false;foreach(var r in plan.selectionRows)if(r.Dependencies().Any(result.Contains))changed|=result.Add(r.key);}while(changed);
        return result;
    }
    internal Dictionary<string,string> CheckSelection(RefinementPlan plan,IEnumerable<string> keys){
        var active=new HashSet<string>(keys);var issues=new Dictionary<string,string>();
        foreach(var group in plan.selectionRows.Where(r=>active.Contains(r.key)&&!String.IsNullOrWhiteSpace(r.conflictGroup)).GroupBy(r=>r.conflictGroup).Where(g=>g.Count()>1))
            foreach(var alternative in group){active.Remove(alternative.key);issues[alternative.key]="竞争关系 "+group.Key+" · 请对比方向和通路，保留一项后重新核验。";}
        var snapshot=new Project(Root);
        using(var files=new ProofFiles()){
            while(active.Count>0){
                try{snapshot.CommitRefinement(plan,active,files,true);break;}
                catch(RowConflict ex){
                    foreach(var key in Dependents(plan,new[]{ex.Key})){
                        active.Remove(key);issues[key]=key==ex.Key?ex.Message:"此建议依赖的对象或端口暂时无法应用。请先处理以下问题："+ex.Message;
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
            Check(group.Select(v=>v.revision.Trim()).Distinct(StringComparer.OrdinalIgnoreCase).Count()==1,"部件“"+group.Key+"”的依据涉及不同版本，请核对各版本的适用范围后分别处理。依据版本："+
                String.Join(" / ",group.Select(v=>v.revision+"（"+v.file+" "+v.location+"）").Distinct()));
    }
    static List<Dictionary<string,object>> Entries(Dictionary<string,object> data,string field){
        object value;
        var entries=data.TryGetValue(field,out value)&&value!=null?((IEnumerable)value).Cast<Dictionary<string,object>>().ToList():new List<Dictionary<string,object>>();
        data[field]=entries;return entries;
    }
    static Dictionary<string,object> Raw(object value){return Decode<Dictionary<string,object>>(Json(value));}
    static string Field(Dictionary<string,object> data,string key){object v;return data.TryGetValue(key,out v)?v as string:null;}
    static bool MergeProofs(Dictionary<string,object> data,string field,IEnumerable<RefinementProof> proofs,string bindingRole=null){
        var entries=Entries(data,field);bool changed=false;
        foreach(var proof in proofs){
            var same=entries.FirstOrDefault(e=>Field(e,"bindingRole")==bindingRole&&Field(e,"owner")==proof.owner&&Field(e,"file")==proof.doc&&Field(e,"location")==proof.location&&Field(e,"sha256")==proof.sha256&&Field(e,"excerpt")==proof.text&&
                (!String.IsNullOrWhiteSpace(proof.text)||Field(e,"observation")==proof.observation&&e.ContainsKey("region")&&Json(e["region"])==Json(proof.region)));
            if(same!=null){
                if(proof.versionScope!=null&&(!same.ContainsKey("versionScope")||same["versionScope"]==null)){same["versionScope"]=Raw(proof.versionScope);changed=true;}
                continue;
            }
            var citation=proof.Citation();citation.bindingRole=bindingRole;entries.Add(Raw(citation));changed=true;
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
            Check(Eq(hashes[path],proof.sha256),"来源文件“"+proof.doc+"”的内容与生成建议时不同。请核对文件，并基于当前内容重新生成建议。");
            var ext=Path.GetExtension(path).ToLowerInvariant();
            bool text=SourceDocument.HasSourceLines(path);
            bool slide=SourceDocument.IsPresentation(path);
            Check(text||slide||new[]{".pdf",".png",".jpg",".jpeg",".webp"}.Contains(ext),"无法核对该格式的证据。");
            string at=text?"第"+proof.start+"-"+proof.end+"行":"第"+proof.start+"页";
            Check(proof.start>0&&proof.end>=proof.start&&at==proof.location&&(text||proof.start==proof.end),"来源文件“"+proof.doc+"”的引用位置无法核对：记录为“"+proof.location+"”。请检查页码或起止行号是否与建议中的位置记录一致。");
            if(!text&&!slide&&ext!=".pdf"){
                if(!lines.ContainsKey(path)){SourceDocument.ImagePage(File.ReadAllBytes(path),true);lines[path]=new string[0];}
                Check(proof.start==1&&proof.HasVisualObservation(),"图片证据只允许第 1 页并须提供图面观察范围。");
                return;
            }
            string[] contents;
            if(!lines.TryGetValue(path,out contents)){
                contents=ext==".pdf"?PdfPages.Read(File.ReadAllBytes(path)):slide?SourceDocument.SlideText(File.ReadAllBytes(path)):SourceDocument.IsEasyEda(path)?SourceDocument.DesignLines(File.ReadAllBytes(path)):
                    Regex.Split(File.ReadAllText(path),@"\r\n|[\r\n\v\f\x1C-\x1E\x85\u2028\u2029]");lines.Add(path,contents);
            }
            Check(proof.end<=contents.Length,"引用超出原件范围。");
            if((slide||ext==".pdf")&&proof.needsVisualReview){Check(proof.HasVisualObservation(),"图面引证缺少观察或有效的图面范围。");return;}
            Check(!proof.needsVisualReview,"行文本没有对应图页。");
            Check(!String.IsNullOrWhiteSpace(proof.text),"文本引文为空。");
            string fragment=String.Join(" ",contents.Skip(proof.start-1).Take(proof.end-proof.start+1));
            if(!(Regex.Replace(fragment,@"\s+"," ").Contains(Regex.Replace(proof.text.Trim(),@"\s+"," ")))){
                var error=new InvalidDataException("在“"+proof.doc+"”的"+at+"中找不到这段引文。请核对引用文字和位置，必要时重新生成建议。");
                error.Data["issueCode"]="evidence.quote_mismatch";throw error;
            }
        }
        public void Dispose(){foreach(var stream in handles.Values)stream.Dispose();}
    }
    public int ApplyRefinement(RefinementPlan plan,IEnumerable<string> checkedKeys){
        using(BeginEdit())using(var proofs=new ProofFiles())return new Project(Root).CommitRefinement(plan,checkedKeys,proofs);
    }
    internal List<AdoptionResult> ApplyWithResults(RefinementPlan plan,IEnumerable<string> keys){
        var results=new List<AdoptionResult>();
        using(BeginEdit())using(var proofs=new ProofFiles())new Project(Root).CommitRefinement(plan,keys,proofs,false,results);
        return results;
    }
    int CommitRefinement(RefinementPlan plan,IEnumerable<string> checkedKeys,ProofFiles proofFiles,bool checkOnly=false,List<AdoptionResult> results=null){
        Check(LinkDiagnostic==null,"关系文件已隔离，请先修复："+LinkDiagnostic);
        var index=plan.Index();var selected=new HashSet<string>(checkedKeys);
        Check(selected.Count>0&&selected.All(index.ContainsKey),"请选择有效的候选项。");
        Check(Items.ContainsKey(plan.scope)&&Dimension(plan.dimension),"工程中找不到原对象或所选维度。");
        var rule=Registry.dimensions[plan.dimension];var previous=plan.definition;
        Check(CompatibleContract(plan.dimension,previous,rule),"图类型“"+DimensionName(plan.dimension)+"”的当前建模规则与这份生成结果使用的规则不同。请按当前规则重新生成建议。");
        if(!checkOnly)StorageStep("contract-checked");
        var rows=plan.selectionRows.Where(r=>selected.Contains(r.key)).Select(r=>Decode<RefinementRow>(Json(r))).ToList();
        foreach(var group in rows.Where(r=>!String.IsNullOrWhiteSpace(r.conflictGroup)).GroupBy(r=>r.conflictGroup))
            if(group.Count()>1)throw new RowConflict(group.First(),"同一关系的方向或通路存在相互竞争的主张，请核对各项证据后仅选择一项。组 "+group.Key);
        foreach(var group in rows.Where(r=>!String.IsNullOrEmpty(r.replacesEdgeId)||!String.IsNullOrEmpty(r.replacesSketchKey)).GroupBy(r=>r.replacesEdgeId??r.replacesSketchKey))
            if(group.Count()>1)throw new RowConflict(group.First(),"同一旧关系不能同时被两条建议替换，请明确选择一条。");
        foreach(var r in rows)Check(r.Dependencies().All(k=>!index.ContainsKey(k)||selected.Contains(k)),"建议“"+r.name+"”依赖的对象或端口没有一并勾选。请同时勾选这些前置项，或取消勾选此建议。");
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
        plan.visualEvents=null;
        var latestSemantics=checkOnly||plan.decisionFile==null?null:SemanticReview.Latest(plan.decisionFile);
        var pins=new Dictionary<string,End>();
        var links=LinkText==null?new Dictionary<string,object>():Decode<Dictionary<string,object>>(LinkText);
        var edgeRecords=Entries(links,"edges");var edges=Decode<List<Edge>>(Json(Links.edges));bool linksChanged=false;
        foreach(var r in rows){
          var outcome=new AdoptionResult{key=r.key,modelId=r.key,status="相同"};
          if(results!=null)results.Add(outcome);
          try{
            if(!checkOnly&&SemanticReview.Required(r))r.semanticReview=SemanticReview.Require(plan,r,index,latestSemantics);
            foreach(var proof in r.evidence){
                if(proof.needsVisualReview)SemanticReview.VerifyVisual(plan,proof);
                string path;Check(files.TryGetValue(proof.owner+"\n"+proof.doc,out path)&&File.Exists(DiskPath(path)),"在本次对象范围内找不到来源文件“"+proof.doc+"”。请核对文件是否仍在本次范围包含的对象资料中，以及相关引用是否完整，再重新生成建议。");
                CheckLocation(Path.GetDirectoryName(path));Check(!IsLink(path),"原件已改为链接。");
                proofFiles.Verify(path,proof);
                string actualId=DocumentId(proof.owner,proof.doc);Check(String.IsNullOrEmpty(proof.documentId)||actualId==proof.documentId,"文献身份已变更："+proof.doc);proof.documentId=actualId;
                var v=proof.versionScope;
                if(v!=null){
                    Check(!String.IsNullOrWhiteSpace(v.component)&&!String.IsNullOrWhiteSpace(v.revision)&&SemanticReview.VersionAnchor(v.component,v.revision,v.excerpt)&&
                        files.TryGetValue(v.owner+"\n"+v.file,out path)&&File.Exists(DiskPath(path)),"缺少可核对的部件版本依据。");
                    CheckLocation(Path.GetDirectoryName(path));Check(!IsLink(path),"版本依据已改为链接。");
                    proofFiles.Verify(path,new RefinementProof{start=v.start,end=v.end,location=v.location,sha256=v.sha256,text=v.excerpt});
                }
            }
            var versions=r.evidence.Where(p=>p.versionScope!=null).Select(p=>p.versionScope).ToList();
            if(!String.IsNullOrEmpty(r.replacesEdgeId)){
                var previousEdge=edges.SingleOrDefault(e=>e.id==r.replacesEdgeId);
                var previousRecord=edgeRecords.SingleOrDefault(e=>Field(e,"id")==r.replacesEdgeId);
                Check(previousEdge!=null&&previousRecord!=null&&previousEdge.dimension==plan.dimension&&
                    (Below(previousEdge.from.node,plan.scope)||Below(previousEdge.to.node,plan.scope)),"待替换的旧连线已不存在或不在本次范围内。");
                Check(RelationFingerprint(previousRecord)==r.replacedFingerprint,"待替换的旧连线已被修改，请重新对照并确认。");
                edges.Remove(previousEdge);edgeRecords.Remove(previousRecord);linksChanged=true;
            }else if(!String.IsNullOrEmpty(r.replacesSketchKey)){
                var sketches=Entries(links,"layerSketches");var prior=sketches.SingleOrDefault(s=>Field(s,"key")==r.replacesSketchKey&&Field(s,"scope")==plan.scope);
                Check(prior!=null&&Field(prior,"dimension")==plan.dimension,"待替换的旧示意已不存在或不在本次范围内。");
                Check(RelationFingerprint(prior)==r.replacedFingerprint,"待替换的旧示意已被修改，请重新对照并确认。");
                sketches.Remove(prior);linksChanged=true;
            }
            if(r.kind=="binding"){
                RefinementNode owner;Check(nodes.TryGetValue(r.owner,out owner)&&r.evidence.Any(p=>p.text!=null&&p.text.Contains(owner.Name)),"无法关联建议“"+r.name+"”的资料：目标对象不存在于本次范围内，或引用文字中找不到该对象的名称。请核对对象和引用内容后重新生成。");
                string role=r.bindingRole??"reference";
                Check(new[]{"reference","contradiction","applicability"}.Contains(role),"未知文献绑定用途。");
                if(role=="applicability"){Check(versions.Count>0&&versions.All(v=>Eq(v.component.Trim(),owner.Name.Trim())),"适用版本必须直接指认当前对象。");CheckVersions(ancestry(owner).Concat(owner.PortVersions).Concat(versions));owner.Versions.AddRange(versions);}
                bool updated=MergeProofs(owner.Data,"literature",r.evidence,role);
                owner.Changed|=updated;outcome.Set(owner.Id,false,updated);
            }else if(r.kind=="sketch"){
                Check(r.scope==plan.scope&&r.dimension=="示意图"&&new[]{"无向","单向","双向"}.Contains(r.direction),"示意关系的层次或方向无效。");
                GraphNames.CheckNew(r,plan.dimension,rule.types);
                CheckVersions(versions);
                ValidateMention(r,true);
                ValidateMention(r,false);
                // A graph proposal owns its explicit endpoint decisions. Applying it must
                // not retarget other, already applied rows through global mention history.
                foreach(bool left in new[]{true,false}){
                    string mode=left?r.leftIdentityMode:r.rightIdentityMode;
                    if(mode==null)continue;
                    string reference=left?r.leftId:r.rightId,target=null;
                    if(mode=="mapped"){
                        RefinementNode chosen;
                        if(nodes.TryGetValue(reference,out chosen))target=chosen.Id;
                        else if(reference.StartsWith("@id:",StringComparison.Ordinal)&&Items.ContainsKey(reference.Substring(4)))target=reference.Substring(4);
                        Check(target!=null,"示意对应的对象已不存在，请重新选择。");
                    }
                    if(left)r.leftId=target==null?null:"@id:"+target;
                    else r.rightId=target==null?null:"@id:"+target;
                }
                var records=Entries(links,"layerSketches");
                bool existed=records.Any(x=>Field(x,"scope")==plan.scope&&Field(x,"key")==r.key);
                bool updated=UpsertSketch(records,r);linksChanged|=updated;outcome.Set(r.key,!existed,updated);
            }else if(r.kind=="object"){
                if(plan.layerVersion==1)Check(r.parent=="@module"||r.parent=="@id:"+plan.scope,"只能新增本层直属对象。");
                RefinementNode parent;Check(nodes.TryGetValue(r.parent,out parent),"父对象已移动或不存在："+r.parent);
                Check(r.identityMode!="unresolved","请先确认“"+r.name+"”是已有对象还是独立对象。");
                string candidateId=ResolvedObjectId(parent.Id,r);
                var n1=all.SingleOrDefault(n=>n.Id==candidateId);
                if(r.identityMode=="existing"){
                    Check(n1!=null,"对应的已有对象不在本次范围内，请重新选择。");
                    Check(!String.IsNullOrEmpty(r.identityFingerprint)&&Items.ContainsKey(candidateId)&&ObjectIdentityFingerprint(candidateId)==r.identityFingerprint,"所选对象的名称或归属已变化，请重新确认对应。");
                }else Check(n1==null||n1.Parent==parent.Id&&n1.Name==r.name&&Field(n1.Data,"acceptedCandidate")==candidateId,"候选对象身份或父级已变化。");
                bool added=n1==null;
                if(added){
                    Check(r.identityMode=="new"||!all.Any(n=>n.Parent==parent.Id&&Eq(n.Name,r.name)),"“"+parent.Name+"”下已有名为“"+r.name+"”的对象。请核对来源，引用已有对象的标识，或在对应工位建立独立实例。");
                    GraphNames.CheckNew(r,plan.dimension,rule.types);
                    string storageName=r.identityMode=="new"?r.name+" ["+IdentityHash(candidateId).Substring(0,12)+"]":r.name;
                    string dir=ObjectDirectory(parent.Dir,storageName);CheckLocation(dir);
                    Check(!Directory.Exists(DiskPath(dir))&&!File.Exists(DiskPath(dir))&&!all.Any(n=>Eq(n.Dir,dir)),"目标名称已被占用："+r.name);
                    n1=new RefinementNode{Id=candidateId,Name=r.name,Parent=parent.Id,Dir=dir,Changed=true};
                    n1.Data=Raw(new Part{id=n1.Id,name=r.name,note=r.note,kind="子对象",acceptedCandidate=candidateId,preferredDimension=plan.dimension,ports=new List<Port>(),nameSources=r.evidence.Select(p=>p.Citation()).ToList()});all.Add(n1);
                }
                byId[n1.Id]=n1;n1.Versions.AddRange(versions);CheckVersions(ancestry(n1).Concat(n1.PortVersions));
                nodes.Add(r.key,n1);bool updated=MergeProofs(n1.Data,"literature",r.evidence);n1.Changed|=updated;outcome.Set(n1.Id,added,updated);
            }else if(r.kind=="port"){
                RefinementNode node;Check(nodes.TryGetValue(r.owner,out node),"端口所属对象已移动或不存在："+r.owner);
                Check(r.identityMode!="unresolved","请先确认“"+r.name+"”对应哪个端口，或明确建立独立端口。");
                node.PortVersions.AddRange(versions);CheckVersions(ancestry(node).Concat(node.PortVersions));
                var ports=Entries(node.Data,"ports");string portId=ResolvedPortId(node.Id,r);
                var port=ports.SingleOrDefault(p=>Field(p,"id")==portId);
                if(r.identityMode=="existing"){
                    Check(port!=null&&Field(port,"dimension")==plan.dimension,"所选端口不存在或图类型不匹配，请重新选择。");
                    Check(!String.IsNullOrEmpty(r.identityFingerprint)&&PortIdentityFingerprint(Decode<Port>(Json(port)))==r.identityFingerprint,"所选端口的定义已变化，请重新确认。");
                }else if(port!=null)Check(Field(port,"name")==r.name&&Field(port,"dimension")==plan.dimension,"候选端口标识已被其他定义使用。");
                else Check(r.identityMode=="new"||!ports.Any(p=>Field(p,"name")==r.name&&Field(p,"dimension")==plan.dimension),"已有同名端口，请在图上明确选择对应端口或独立端口。");
                bool added=port==null;string previousPort=added||results==null?null:Json(port);
                if(port==null){GraphNames.CheckNew(r,plan.dimension,rule.types);port=Raw(new Port{id=portId,name=r.name,side=r.side=="right"?"right":"left",dimension=plan.dimension});ports.Add(port);node.Changed=true;}
                if(plan.dimension==Electric&&rule.basis.Contains("文本网络表")){
                    r.CheckTerminals();
                    if(String.IsNullOrEmpty(Field(port,"terminalKind"))){
                        port["terminalKind"]=r.terminalKind;port["members"]=r.members;node.Changed=true;
                    }else{
                        var saved=Decode<Port>(Json(port));
                        Check(saved.terminalKind==r.terminalKind&&saved.members!=null&&
                            Json(saved.members.OrderBy(m=>m.pin,StringComparer.Ordinal).ToList())==Json(r.members.OrderBy(m=>m.pin,StringComparer.Ordinal).ToList()),
                            "对象“"+node.Name+"”的端口“"+r.name+"”已有引脚记录，与建议中的端口类别或引脚清单不同。请对照原资料核对两份记录，再决定采用哪份内容。");
                    }
                }
                if(!r.referenceOnly){node.Changed|=MergeProofs(port,"sources",r.evidence);node.Changed|=MergeProofs(node.Data,"literature",r.evidence);}
                pins.Add(r.key,new End{node=node.Id,port=Field(port,"id")});if(results!=null)outcome.Set(node.Id+"/"+Field(port,"id"),added,Json(port)!=previousPort);
            }else{
                var a=pins[r.source];var b=pins[r.target];
                CheckVersions(versions.Concat(ancestry(byId[a.node])).Concat(ancestry(byId[b.node])).Concat(
                    index[r.source].evidence.Concat(index[r.target].evidence).Select(p=>p.versionScope)));
                Check(!a.Same(b)&&r.dimension==plan.dimension&&rule.types.Contains(r.relationType)&&rule.basis.Contains(r.basis),"连线“"+r.name+"”未通过端点或建模规则检查。请确认两端不同，并核对图类型、关系类型和依据类型是否符合当前规则。");
                Check(new[]{"单向","双向","无向"}.Contains(r.direction)&&!String.IsNullOrWhiteSpace(r.carrier),"连线缺少方向或载荷。");
                Version policy;
                bool versioned=Version.TryParse(plan.policyVersion,out policy);
                if(versioned&&policy>=new Version(1,4)){
                    Check(new[]{"确定","参考构型","择一"}.Contains(r.variant)&&(r.variant!="择一"||!String.IsNullOrWhiteSpace(r.condition)),"连线“"+r.name+"”没有有效的构型说明。请确认它属于已确定的构型、参考构型还是备选分支；若为备选分支，还需说明选择条件。");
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
                        new[]{"文档明确说明互连","原理图连通","引脚对照"}.Contains(r.basis),"接口配接“"+r.name+"”未通过检查。请核对两端是否为边界端口、方向是否为无向、连接路径是否写清，并补齐实际接线及必要的中间连接件依据。");
                }
                if(versioned&&policy>=new Version(1,2)&&plan.dimension=="数据流"&&rule.basis.Contains("源码与配置闭合路径")){
                    var roles=new HashSet<string>(r.evidence.SelectMany(p=>p.roles??new string[0]));
                    Check(r.direction=="单向"&&new[]{"设计交付","运行观测"}.Contains(r.claimLevel)&&
                        roles.IsSupersetOf(new[]{"发送","载荷","接收"}),"数据流“"+r.name+"”的信息不完整。请分别提供发送方、传递的数据和接收方的依据，确认单向传递，并说明这是设计规定的路径，还是某次运行中的观测。");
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
                        (String.Equals(existing.review.via??"",r.via??"",StringComparison.Ordinal)||
                         existing.review.via==null&&!String.IsNullOrEmpty(r.via)&&existing.review.note==String.Join(" · ",new[]{r.basis,r.via}.Where(x=>!String.IsNullOrWhiteSpace(x)))),
                        byId[a.node].Name+" / "+index[r.source].name+" 与 "+byId[b.node].Name+" / "+index[r.target].name+
                        " 之间已有连线“"+existing.name+"”，与建议“"+r.name+"”的定义不同。请核对方向、传递内容、构型和路径。");
                    var record=edgeRecords.First(e=>Field(e,"id")==existing.id);
                    var reviewRecord=(Dictionary<string,object>)record["review"];string before=results==null?null:Json(reviewRecord);
                    var bases=(existing.review.supportingBases??new string[0]).Concat(r.supportingBases??new string[0])
                        .Concat(new[]{existing.review.basis,r.basis}).Where(s=>!String.IsNullOrWhiteSpace(s)).Distinct().OrderBy(s=>s,StringComparer.Ordinal).ToArray();
                    if(bases.Length>1&&!bases.SequenceEqual(existing.review.supportingBases??new string[0])){
                        existing.review.supportingBases=bases;reviewRecord["supportingBases"]=bases;linksChanged=true;
                    }
                    if(!String.IsNullOrEmpty(r.claimLevel)&&String.IsNullOrEmpty(existing.review.claimLevel)){
                        existing.review.claimLevel=r.claimLevel;reviewRecord["claimLevel"]=r.claimLevel;linksChanged=true;
                    }
                    if(!checkOnly&&Json(existing.review.semanticReview)!=Json(r.semanticReview)){reviewRecord["semanticReview"]=Raw(r.semanticReview);linksChanged=true;}
                    linksChanged|=MergeProofs(reviewRecord,"sources",r.evidence);if(results!=null)outcome.Set(existing.id,false,before!=Json(reviewRecord));
                    continue;
                }
                GraphNames.CheckNew(r,plan.dimension,rule.types);
                var edge=new Edge{id=Key(),name=r.name,dimension=plan.dimension,from=a,to=b};
                edge.review=new EdgeReview{name=r.name,dimension=plan.dimension,from=a,to=b,relationType=r.relationType,carrier=r.carrier,
                    pathKind=r.pathKind,variant=r.variant,condition=r.condition,direction=r.direction,claimLevel=r.claimLevel,via=r.via,basis=r.basis,semanticReview=r.semanticReview,note=String.Join(" · ",new[]{r.basis,r.via}.Where(x=>!String.IsNullOrWhiteSpace(x))),sources=r.evidence.Select(p=>p.Citation()).ToList()};
                edge.review.supportingBases=r.supportingBases;
                edges.Add(edge);edgeRecords.Add(Raw(edge));linksChanged=true;outcome.Set(edge.id,true,true);
            }
          }catch(InvalidDataException ex){if(checkOnly||plan.layerVersion==1)throw new RowConflict(r,ex.Message);throw;}
        }
        if(checkOnly)return 0;
        var changes=new List<Change>();var writes=new List<Action>();
        foreach(var node in all.Where(n=>n.Changed)){
            CheckLocation(node.Dir);string path=Path.Combine(node.Dir,ObjectFile),next=Json(node.Data);
            changes.Add(Metadata(path,node.Original,next,node.Original==null));
            writes.Add(()=>{if(node.Original==null)PublishChild(node.Dir,next);else Write(path,next,node.Original);StorageStep("object-written");});
        }
        if(linksChanged){
            string path=Path.Combine(Root,LinksFile),next=Json(links);
            changes.Add(Metadata(path,LinkText,next));
            writes.Add(()=>{StorageStep("before-links");new Project(Root,true).ReadLinks(next);Write(path,next,LinkText);});
        }
        Transaction("采纳拓扑候选",changes,()=>{foreach(var write in writes)write();});
        return changes.Count;
    }
}
}
