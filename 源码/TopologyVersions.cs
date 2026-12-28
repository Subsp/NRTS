using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace LayerDesk {
public sealed class TopologyVersionInfo {
    public string id,title,createdUtc,parentId,beforeDigest,afterDigest;
    public bool isCurrent,canUndo;
    public string blockingReason;
}
internal sealed class TopologySnapshot {
    public Dictionary<string,string> metadata=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
    public Dictionary<string,string> documents=new Dictionary<string,string>(StringComparer.Ordinal);
    public string rules;
}
internal sealed class TopologyVersionRecord {
    public int schemaVersion=1;
    public string projectId;
    public TopologyVersionInfo version;
    public TopologySnapshot before,after;
}
internal sealed class TopologyLedger {
    public int schemaVersion=1;
    public string projectId,headId;
    public long generation;
    public List<string> versions=new List<string>();
}

public partial class Project {
    internal const string TopologyLedgerFile=".nrts-topology.json";
    [ThreadStatic] static TopologyApplication topologyApplication;
    sealed class TopologyApplication {
        internal string root,title,ledgerBefore,ledgerAfter,versionId;
        internal TopologyVersionRecord record;
        internal List<Change> changes;
        internal bool prepared,committed;
    }
    public string LastAppliedVersionId {get;private set;}
    static bool VersionMetadata(string relative){
        if(Eq(relative,SourceRevisionFile))return true;
        if(relative.Split('/','\\').Any(part=>part.StartsWith(".",StringComparison.Ordinal)))return false;
        string file=Path.GetFileName(relative);
        return Eq(file,ObjectFile)||Eq(relative,LinksFile)||Eq(relative,DimensionFile);
    }
    static string OrderedHash(Dictionary<string,string> values){return TextHash(Json(values.OrderBy(p=>p.Key,StringComparer.Ordinal).Select(p=>new[]{p.Key,p.Value}).ToArray()));}
    static string SnapshotHash(TopologySnapshot value){return TextHash(OrderedHash(value.metadata)+"\n"+OrderedHash(value.documents)+"\n"+value.rules);}
    static string SnapshotDifference(TopologySnapshot before,TopologySnapshot after){
        var differences=new List<string>();
        foreach(string key in before.metadata.Keys.Union(after.metadata.Keys,StringComparer.OrdinalIgnoreCase)){
            string a,b;before.metadata.TryGetValue(key,out a);after.metadata.TryGetValue(key,out b);if(a!=b)differences.Add(key);
        }
        foreach(string key in before.documents.Keys.Union(after.documents.Keys,StringComparer.Ordinal)){
            string a,b;before.documents.TryGetValue(key,out a);after.documents.TryGetValue(key,out b);if(a!=b)differences.Add("资料 "+key);
        }
        if(before.rules!=after.rules)differences.Add("图类型规则（"+TextHash(before.rules).Substring(0,12)+" → "+TextHash(after.rules).Substring(0,12)+"）");
        return String.Join("、",differences.Take(8));
    }
    TopologySnapshot CaptureTopologySnapshot(){
        var current=new Project(Root);Check(String.IsNullOrEmpty(current.LinkDiagnostic),"当前关系尚未修复，不能保存或回退拓扑版本。");
        // A registry is a JSON value, not an enumeration order. Serialize every
        // object key canonically while retaining all values and array order.
        var result=new TopologySnapshot{rules=Json(SemanticReview.Canonical(Decode<object>(Json(current.Registry))))};
        foreach(var item in current.Items.Values)result.metadata.Add(Relative(Path.Combine(item.Dir,ObjectFile)).Replace('\\','/'),item.Original);
        foreach(string name in new[]{LinksFile,DimensionFile,SourceRevisionFile})result.metadata[name]=Read(Within(name));
        // Layout is presentation state. It remains live across a topology undo, so
        // moving the viewport neither blocks undo nor gets overwritten by it.
        var sources=current.Order.SelectMany(id=>LayerLiterature.Collect(current,id)).Where(d=>d.Path!=null)
            .GroupBy(d=>d.DocumentId).Select(g=>g.First());
        foreach(var document in sources){
            string actual=ContentHash(document.Path);
            Check(actual!=null&&(document.Digest==null||Eq(document.Digest,actual)),"当前资料修订已缺失或内容已被外部修改："+document.FileName);
            result.documents.Add(document.DocumentId,actual);
        }
        return result;
    }
    TopologyLedger ReadTopologyLedger(out string original){
        original=Read(Within(TopologyLedgerFile));
        if(original==null)return new TopologyLedger{projectId=RootId};
        var ledger=Decode<TopologyLedger>(original);
        Check(ledger!=null&&ledger.schemaVersion==1&&ledger.projectId==RootId&&ledger.generation>=0&&ledger.versions!=null&&
            ledger.versions.All(RevisionKey)&&ledger.versions.Distinct().Count()==ledger.versions.Count&&
            (ledger.headId==null||ledger.versions.Contains(ledger.headId)),"拓扑版本索引无效，请先核对工程备份。");
        return ledger;
    }
    TopologyVersionRecord ReadTopologyVersion(string id){
        Check(RevisionKey(id),"拓扑版本标识无效。");
        string text=Read(HistoryPath("topology/"+id+".json"));Check(text!=null,"找不到这次拓扑应用的完整记录。");
        var record=Decode<TopologyVersionRecord>(text);
        Check(record!=null&&record.schemaVersion==1&&record.projectId==RootId&&record.version!=null&&record.version.id==id&&
            record.before!=null&&record.after!=null,"拓扑版本不属于当前工程或记录不完整。");
        Check(record.version.parentId==null||RevisionKey(record.version.parentId)&&record.version.parentId!=id,"拓扑版本的前序记录无效。");
        foreach(var snapshot in new[]{record.before,record.after}){
            Check(snapshot.metadata!=null&&snapshot.documents!=null&&snapshot.rules!=null&&
                snapshot.metadata.ContainsKey(ObjectFile)&&snapshot.metadata[ObjectFile]!=null,"拓扑版本缺少完整工程快照。");
            foreach(var file in snapshot.metadata.Keys){Within(file);Check(VersionMetadata(file),"拓扑快照包含非模型文件。");}
            Check(snapshot.documents.Values.All(SourceHash),"拓扑快照的资料指纹无效。");
        }
        Check(SnapshotHash(record.before)==record.version.beforeDigest&&SnapshotHash(record.after)==record.version.afterDigest,
            "拓扑版本记录内容已改变，不能回退。");
        return record;
    }
    /// <summary>Wrap one journalled project application. Capture, apply and publication
    /// share the existing project gate; the journal also covers the active index.</summary>
    public T ApplyVersioned<T>(string title,Func<T> apply){
        Check(apply!=null,"没有待应用操作。");
        using(BeginEdit()){
            Check(topologyApplication==null,"不能嵌套应用拓扑版本。");LastAppliedVersionId=null;
            EnableVersionFormat();
            var inputProject=new Project(Root);
            inputProject.FreezeSourceInputs(inputProject.Order.SelectMany(id=>LayerLiterature.Collect(inputProject,id)).GroupBy(d=>d.Owner+"\n"+d.FileName).Select(g=>g.First()).ToList());
            var context=new TopologyApplication{root=Root,title=String.IsNullOrWhiteSpace(title)?"应用图中建议":title,
                record=new TopologyVersionRecord{projectId=RootId,before=CaptureTopologySnapshot()}};
            topologyApplication=context;
            try{
                T result=apply();
                if(context.committed)LastAppliedVersionId=context.versionId;
                else Check(SnapshotHash(CaptureTopologySnapshot())==SnapshotHash(context.record.before),"该操作未通过拓扑事务提交，不能作为版本应用。");
                return result;
            }finally{topologyApplication=null;}
        }
    }
    void PrepareTopologyVersion(List<Change> changes){
        var context=topologyApplication;if(context==null||!Eq(context.root,Root))return;
        Check(!context.prepared,"一次拓扑应用只能提交一个工程事务。");
        var current=CaptureTopologySnapshot();
        Check(SnapshotHash(current)==SnapshotHash(context.record.before),"准备应用时工程已发生变化，请刷新后重新确认。变化位置："+SnapshotDifference(context.record.before,current));
        var ledger=ReadTopologyLedger(out context.ledgerBefore);context.versionId=Key();
        context.record.version=new TopologyVersionInfo{id=context.versionId,parentId=ledger.headId,title=context.title,
            createdUtc=DateTime.UtcNow.ToString("o"),beforeDigest=SnapshotHash(context.record.before)};
        ledger.headId=context.versionId;ledger.versions.Add(context.versionId);ledger.generation++;
        context.ledgerAfter=Json(ledger);context.changes=changes.ToList();
        changes.Add(Metadata(Within(TopologyLedgerFile),context.ledgerBefore,context.ledgerAfter));context.prepared=true;
    }
    void FinishTopologyVersion(){
        var context=topologyApplication;if(context==null||!Eq(context.root,Root)||!context.prepared)return;
        var after=CaptureTopologySnapshot();var before=context.record.before;
        var changed=new Dictionary<string,Change>(StringComparer.OrdinalIgnoreCase);
        foreach(var change in context.changes){
            Check(change.moveFrom==null&&VersionMetadata(change.path),"拓扑版本应用包含不支持的文件操作。");
            changed.Add(change.path.Replace('\\','/'),change);
        }
        foreach(string name in before.metadata.Keys.Union(after.metadata.Keys,StringComparer.OrdinalIgnoreCase)){
            string oldValue,newValue;before.metadata.TryGetValue(name,out oldValue);after.metadata.TryGetValue(name,out newValue);Change change;
            if(changed.TryGetValue(name,out change))Check(TextHash(newValue)==change.after,"拓扑提交期间文件又有修改："+name);
            else Check(oldValue==newValue,"拓扑提交期间另有修改："+name);
        }
        Check(OrderedHash(before.documents)==OrderedHash(after.documents),"应用期间原件或资料选择已改变，请重新生成并核对。");
        context.record.after=after;context.record.version.afterDigest=SnapshotHash(after);
        string folder=EnsureHistoryFolder("topology"),path=Path.Combine(folder,context.versionId+".json");
        WriteNew(path,Json(context.record));File.SetAttributes(DiskPath(path),File.GetAttributes(DiskPath(path))|FileAttributes.ReadOnly);
        StorageStep("version-recorded");
        Write(Within(TopologyLedgerFile),context.ledgerAfter,context.ledgerBefore);StorageStep("version-index-written");
    }
    void TopologyVersionCommitted(){
        var context=topologyApplication;if(context!=null&&Eq(context.root,Root)&&context.prepared)context.committed=true;
    }
    public List<TopologyVersionInfo> TopologyVersions(){
        using(BeginEdit()){
            string original;var ledger=ReadTopologyLedger(out original);string current=SnapshotHash(CaptureTopologySnapshot());
            return ledger.versions.AsEnumerable().Reverse().Select(id=>{
                var info=ReadTopologyVersion(id).version;info.isCurrent=id==ledger.headId;
                info.canUndo=info.isCurrent&&info.afterDigest==current;
                info.blockingReason=info.canUndo?null:info.isCurrent?"此后工程模型或资料已更改，不能覆盖后续修改。":"只能撤销当前最近一次应用。";return info;
            }).ToList();
        }
    }
    public List<string> ActiveTopologyVersionIds(){
        using(new ProjectGate(Root)){
            RecoverPending();string original;var ledger=ReadTopologyLedger(out original);var chain=new List<string>();
            for(string id=ledger.headId;id!=null;){
                Check(ledger.versions.Contains(id)&&!chain.Contains(id),"当前拓扑版本的前序记录无效。");
                chain.Add(id);id=ReadTopologyVersion(id).version.parentId;
            }
            return chain;
        }
    }
    public bool CurrentSourcesDifferFromTopology(){
        using(BeginEdit()){
            string original;var ledger=ReadTopologyLedger(out original);if(ledger.headId==null)return false;
            return OrderedHash(CaptureTopologySnapshot().documents)!=OrderedHash(ReadTopologyVersion(ledger.headId).after.documents);
        }
    }
    public void UndoLastTopologyApplication(string versionId){
        using(BeginEdit()){
            string original;var ledger=ReadTopologyLedger(out original);
            Check(ledger.headId==versionId,"只能撤销当前最近一次拓扑应用，请刷新版本列表。");
            var record=ReadTopologyVersion(versionId);var current=CaptureTopologySnapshot();
            Check(record.version.parentId==null||ledger.versions.Contains(record.version.parentId),"待恢复的前序版本不在工程索引中。");
            Check(SnapshotHash(current)==record.version.afterDigest,"此后工程模型或资料已更改。为保留后续修改，本次没有执行回退。");
            var target=record.before;var changes=new List<Change>();var writes=new List<Action>();
            var names=current.metadata.Keys.Union(target.metadata.Keys,StringComparer.OrdinalIgnoreCase).ToList();
            var removing=new HashSet<string>(names.Where(n=>{
                string value;return (!target.metadata.TryGetValue(n,out value)||value==null)&&Path.GetFileName(n)==ObjectFile;
            }).Select(n=>Path.GetDirectoryName(Within(n))),StringComparer.OrdinalIgnoreCase);
            foreach(string folder in removing){
                Check(!Eq(folder,Root),"不能删除工程根目录。");
                if(Directory.Exists(DiskPath(folder)))foreach(string entry in Directory.GetFileSystemEntries(DiskPath(folder)).Select(NormalPath))
                    Check(Eq(Path.GetFileName(entry),ObjectFile)||removing.Contains(entry),"新对象已有其他文件，不能自动回退："+folder);
            }
            foreach(string name in names.OrderByDescending(n=>n.Count(c=>c=='/'||c=='\\'))){
                string oldValue,next;current.metadata.TryGetValue(name,out oldValue);target.metadata.TryGetValue(name,out next);
                if(oldValue==next)continue;string path=Within(name);
                if(next==null){
                    bool folder=Path.GetFileName(path)==ObjectFile;
                    changes.Add(MetadataRemoval(path,oldValue,folder));
                    writes.Add(()=>{Check(Read(path)==oldValue,"回退前文件已改变："+name);File.Delete(DiskPath(path));if(folder)Directory.Delete(DiskPath(Path.GetDirectoryName(path)));StorageStep("version-undo-written");});
                }
            }
            foreach(string name in names.OrderBy(n=>n.Count(c=>c=='/'||c=='\\'))){
                string oldValue,next;current.metadata.TryGetValue(name,out oldValue);target.metadata.TryGetValue(name,out next);
                if(oldValue==next||next==null)continue;string path=Within(name);
                bool create=oldValue==null&&Path.GetFileName(path)==ObjectFile;
                changes.Add(Metadata(path,oldValue,next,create));
                writes.Add(()=>{if(create)PublishChild(Path.GetDirectoryName(path),next);else Write(path,next,oldValue);StorageStep("version-undo-written");});
            }
            ledger.headId=record.version.parentId;ledger.generation++;string updated=Json(ledger);
            changes.Add(Metadata(Within(TopologyLedgerFile),original,updated));
            Transaction("撤销拓扑应用 "+versionId,changes,()=>{
                foreach(var write in writes)write();
                Check(SnapshotHash(CaptureTopologySnapshot())==record.version.beforeDigest,"恢复后的拓扑与完整快照不一致，已停止提交。");
                Write(Within(TopologyLedgerFile),updated,original);StorageStep("version-undo-index-written");
            });LastAppliedVersionId=null;
        }
    }
}
}
