using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using Map=System.Collections.Generic.Dictionary<string,object>;

namespace LayerDesk {
internal sealed class KnowledgeError:Exception {
    internal readonly string Code;
    internal readonly string Field;
    internal KnowledgeError(string code,string message,string field=null):base(message){Code=code;Field=field;}
}

internal static class KnowledgeData {
    internal static Map Obj(params object[] entries){return NativeFactSource.Obj(entries);}
    internal static object Get(Map m,string k){return NativeFactSource.Val(m,k);}
    internal static string Text(Map m,string key){return NativeFactSource.Str(m,key);}
    internal static long Int(Map m,string key){
        object v=Get(m,key);return v is long?(long)v:v is int?(int)v:-1;
    }
    internal static bool Flag(Map m,string key){return Object.Equals(Get(m,key),true);}
    internal static Map MapAt(Map m,string key){return Get(m,key) as Map??Obj();}
    internal static IList<object> Array(Map m,string key){
        var a=Get(m,key) as IEnumerable<object>;return a==null?new object[0]:a.ToArray();
    }
    internal static string[] Strings(Map m,string key){return Array(m,key).Cast<string>().ToArray();}
    internal static IEnumerable<Map> Maps(Map m,string key){return Array(m,key).Cast<Map>();}
    internal static string Utc(){return DateTime.UtcNow.ToString("o",CultureInfo.InvariantCulture);}
    internal static string Hash(object value){return NativeFactJson.Hash(value);}
    internal static string Json(object value){return NativeFactJson.Encode(value);}
    internal static bool Digest(string value){return Regex.IsMatch(value??"",@"\A[0-9a-f]{64}\z");}
    internal static void Require(bool condition,string code,string message){if(!condition)throw new KnowledgeError(code,message);}
    internal static void Require(bool condition,string code,string message,string field){if(!condition)throw new KnowledgeError(code,message,field);}
    internal static string Id(string domain,params object[] values){return Hash(new object[]{"NRTS.Knowledge",2,domain,values});}
}

internal sealed class KnowledgeStore {
    // A commit is visible only when the append-only event has reached its final name.
    // A crash before publication may leave unreachable records. Their names include
    // a transaction nonce, so recovery and retry never overwrite an immutable file.
    internal static readonly string[] Groups={"evidence","claims","assessments","issues","hypotheses","candidates",
        "evidence-verifications","evidence-reads","decision-requests","decisions","project-commits",
        "review-assignments","review-grants","review-runs","review-events","review-opinions","issue-events","issue-legacy",
        "hypothesis-revisions","hypothesis-events","hypothesis-evaluations",
        "candidate-identities-v2","candidate-revisions-v2","candidate-validations-v2","change-plans-v1","change-blobs-v1","archive-snapshots-v1",
        "decision-requests-v2","decisions-v2","decision-revocations-v2","project-commits-v2","authorization-consumptions-v1"};
    internal const int Version=1;
    const int MaxRecordBytes=16*1024*1024;
    const string PriorContract="442da7af1d5f7755b642e6b2e0ce77b6c2974da2b8ff0c196073b6c2053abfdc";
    const string B1Contract="c5b6f8977cd62d8c7f57b2e2305991720b54817db2d6565366a1a44f5e25bb01";
    const string B2Contract="01eb20148ea5caed12f4d23074d02fd9322ce11c7728422559ed9e9efd418e5d";
    const string B21Contract="bfea336ae407c52ebf26ce416c1aca9eea690aaa87632568b5df8a08414c0453";
    const string B31Contract="1f1d7bc3f8f914014a54420474b8c45121d59309f2234dc0e5d5ef6f8d77be76";
    const string B321Contract="aec3db928056247ccede4d4a8af2fd5dd0e8305241b2be8ffc5951143fe5451e";
    internal const string B3221Contract="489fa31b59b42f327d7c71259a5930d5a2cd40174125181ce7e9fa53dac685aa";
    internal const string B32221Contract="bc03a6519a58f403cf3a002b5c43e39a64b43169e06b290640805e1d91179bfc";
    const string B323A1Contract="b4330806a43a1c1388243f641cab629d59bf56c9544144a9b963f843f702aec0";
    const string B323A2Contract="b2a98a7353f252417b6aed43714418d52c86fd72f30f7d8ff361dcbf0b6f9f23";
    const string B323B1Contract="c4e9e0675db1a8ed3c9a764f357379f3d27b118ec8f52565860e6dea1bb9e5a3";
    internal const string B323C2Contract="1d1e2710b4804e52625d6211525aa4ab1b3e9267d989d36c59324938604be433";
    const string B33Contract="d89443c71f543386b8502101bd6087705ed84184275babfefa40c06b30139bb4";
    internal const string B34Contract="c65933152f65ac63aba764b607bb046d5f5edd198cf0eb5b70877e402715bab3";
    internal const string B4AContract="814dd11ba06d9b7bb16185b4c484b5af9f293a22728e44c8014d49beafe28642";
    internal const string B4BContract="e1e3f28b7055dc7b9f8068855846f5a27ba4a249240134d9412154236d05e9b9";
    const string B4CContract="3cd0ec7f4c86d40dfa6d5081a49a5f012f7e157719dca12dda415d523b98f739";
    static readonly UTF8Encoding Utf8=new UTF8Encoding(false,true);
    static readonly StringComparer Ordinal=StringComparer.Ordinal;
    readonly string root,path,projectId;
    readonly List<Map> events=new List<Map>();
    readonly Dictionary<string,Map> committed=new Dictionary<string,Map>(Ordinal);
    readonly List<Map> insertionOrder=new List<Map>();
    readonly Dictionary<string,Map> idempotency=new Dictionary<string,Map>(Ordinal);
    string fingerprint;
    internal long Sequence {get{return events.Count;}}
    internal string EventPrefixFingerprint {get{return fingerprint;}}
    internal Map EventAt(long sequence){return sequence>0&&sequence<=events.Count?events[(int)sequence-1]:null;}
    internal string CreatedAt {get{return events.Count==0?null:KnowledgeData.Text(events[0],"createdAt");}}
    internal string LastProjectRevision {get{
        if(events.Count==0)return null;
        string current=KnowledgeData.Text(events.Last(),"projectRevisionFingerprint");
        return current.Length>0?current:KnowledgeData.Text(events.Last(),"projectRevision");
    }}
    internal bool ProjectionRecoveryRequired {get;private set;}
    internal bool Exists {get{return Directory.Exists(path);}}
    internal IEnumerable<Map> Events {get{return events;}}
    internal IEnumerable<Map> Records {get{return insertionOrder;}}

    internal KnowledgeStore(string root,string projectId){
        this.root=Path.GetFullPath(root);
        this.projectId=projectId;
        path=Path.Combine(this.root,".nrts","knowledge","v1");
        fingerprint=KnowledgeData.Hash(new object[]{Version,projectId});
        Guard(path);
        if(!Exists)return;
        string folder=Path.Combine(path,"events");
        // indexes and manifest are disposable materializations of the committed log.
        Guard(folder);
        if(Directory.Exists(folder))
            foreach(string name in Directory.GetFiles(folder,"*.json").OrderBy(f=>f,Ordinal)){
                string expected=FileName(Sequence+1)+".json";
                KnowledgeData.Require(Path.GetFileName(name)==expected,"store.corrupt","Knowledge event sequence is incomplete.");
                AddCommitted(Read(name));
            }
        CheckManifestWatermark(Path.Combine(path,"manifest.json"));
        CheckManifestWatermark(Path.Combine(path,"manifest.json.bak"));
        string receipts=Path.Combine(path,"events","receipts");
        Guard(receipts);
        if(Directory.Exists(receipts))
            foreach(string file in Directory.GetFiles(receipts,"*.json")){
                var row=Read(file);
                var content=new Map(row);content.Remove("fingerprint");
                string key=KnowledgeData.Text(row,"idempotencyKey");
                long sequence=KnowledgeData.Int(row,"baseSequence");
                KnowledgeData.Require(KnowledgeData.Text(row,"projectId")==projectId&&sequence>=0&&sequence<=Sequence&&
                    Path.GetFileName(file)==KnowledgeData.Id("NoChangeKey",key)+".json"&&
                    KnowledgeData.Text(row,"fingerprint")==KnowledgeData.Hash(content)&&!idempotency.ContainsKey(key),
                    "store.corrupt","Invalid no-change receipt.");
                idempotency.Add(key,row);
            }
    }
    static string FileName(long sequence){return sequence.ToString("D16",CultureInfo.InvariantCulture);}
    internal static string ValidateRoot(string root){
        string full=Path.GetFullPath(root);
        KnowledgeData.Require(Directory.Exists(full),"store.path","Project root does not exist.");
        for(string current=full;!String.IsNullOrEmpty(current);current=Path.GetDirectoryName(current))
            CheckNotLink(current);
        return full;
    }
    static void CheckNotLink(string location){
        try{
            KnowledgeData.Require((File.GetAttributes(location)&FileAttributes.ReparsePoint)==0,
                "store.path","Knowledge path traverses a link.");
        }catch(FileNotFoundException){}catch(DirectoryNotFoundException){}
    }
    void Guard(string target){
        string full=Path.GetFullPath(target);
        string prefix=root.TrimEnd(Path.DirectorySeparatorChar,Path.AltDirectorySeparatorChar)+Path.DirectorySeparatorChar;
        KnowledgeData.Require(full.StartsWith(prefix,StringComparison.OrdinalIgnoreCase),"store.path","Knowledge path leaves the project.");
        for(string current=full;current.Length>=root.Length;current=Path.GetDirectoryName(current)){
            CheckNotLink(current);
            if(String.Equals(current,root,StringComparison.OrdinalIgnoreCase))break;
        }
    }
    Map Read(string file){
        Guard(file);
        KnowledgeData.Require(new FileInfo(file).Length<=MaxRecordBytes,"store.corrupt","Knowledge record exceeds the read budget.");
        return (Map)NativeFactJson.Read(File.ReadAllBytes(file));
    }
    void Write(string destination,Map value,bool replace,string backup=null){
        Guard(destination);
        if(backup!=null)Guard(backup);
        string parent=Path.GetDirectoryName(destination);
        Directory.CreateDirectory(parent);
        string temporary=Path.Combine(parent,Guid.NewGuid().ToString("N")+".tmp");
        byte[] data=Utf8.GetBytes(KnowledgeData.Json(value)+"\n");
        KnowledgeData.Require(data.Length<=MaxRecordBytes,"store.budget","Knowledge record exceeds the write budget.");
        try{
            using(var stream=new FileStream(temporary,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                stream.Write(data,0,data.Length);stream.Flush(true);
            }
            if(replace&&File.Exists(destination))File.Replace(temporary,destination,backup);
            else File.Move(temporary,destination);
        }finally{if(File.Exists(temporary))File.Delete(temporary);}
    }
    static string RecordFile(Map item){
        string key=KnowledgeData.Text(item,"id"),tx=KnowledgeData.Text(item,"transaction");
        KnowledgeData.Require(KnowledgeData.Digest(key)&&Regex.IsMatch(tx,@"\A[0-9a-f]{32}\z")
            &&Groups.Contains(KnowledgeData.Text(item,"group")),"store.corrupt","Invalid knowledge record reference.");
        return key+"-"+tx+".json";
    }
    void AddCommitted(Map entry){
        var hashable=new Map(entry);
        hashable.Remove("fingerprint");
        KnowledgeData.Require(KnowledgeData.Text(entry,"projectId")==projectId&&KnowledgeData.Int(entry,"sequence")==Sequence+1
            &&KnowledgeData.Text(entry,"previousFingerprint")==fingerprint&&KnowledgeData.Text(entry,"fingerprint")==KnowledgeData.Hash(hashable),
            "store.corrupt","Knowledge event fingerprint, identity or sequence is invalid.");
        string projectFingerprint=KnowledgeData.Text(entry,"projectRevision");
        KnowledgeData.Require(KnowledgeData.Digest(projectFingerprint)&&(!entry.ContainsKey("projectRevisionFingerprint")||
            KnowledgeData.Text(entry,"projectRevisionFingerprint")==projectFingerprint),
            "store.corrupt","Knowledge event project fingerprint is invalid.");
        foreach(var pointer in KnowledgeData.Maps(entry,"records")){
            string id=KnowledgeData.Text(pointer,"id"),group=KnowledgeData.Text(pointer,"group");
            string committedPath=Path.Combine(path,"records",group,RecordFile(pointer));
            Guard(committedPath);
            KnowledgeData.Require(File.Exists(committedPath),"store.corrupt","Committed event references a missing immutable record.","records");
            var record=Read(committedPath);
            KnowledgeData.Require(KnowledgeData.Hash(record)==KnowledgeData.Text(pointer,"sha256")
                &&KnowledgeData.Text(record,"id")==id&&KnowledgeData.Text(record,"group")==group
                &&KnowledgeData.Text(record,"projectId")==projectId&&!committed.ContainsKey(id),
                "store.corrupt","Immutable knowledge record changed or was reused.");
            committed.Add(id,record);
            insertionOrder.Add(record);
        }
        string idem=KnowledgeData.Text(entry,"idempotencyKey");
        KnowledgeData.Require(!idempotency.ContainsKey(idem),"store.corrupt","Repeated committed idempotency key.");
        idempotency.Add(idem,entry);events.Add(entry);fingerprint=KnowledgeData.Text(entry,"fingerprint");
    }
    internal Map Replay(string key,string digest,string legacyDigest,string runId,long expectedSequence,string expectedProject){
        Map entry;
        if(!idempotency.TryGetValue(key,out entry))return null;
        bool matches=KnowledgeData.Text(entry,"requestHash")==digest;
        if(!entry.ContainsKey("requestVersion")){
            matches=KnowledgeData.Text(entry,"requestHash")==legacyDigest&&KnowledgeData.Text(KnowledgeData.MapAt(entry,"audit"),"runId")==runId
                &&KnowledgeData.Int(entry,"sequence")-1==expectedSequence&&KnowledgeData.Text(entry,"projectRevision")==expectedProject;
        }
        KnowledgeData.Require(matches,"knowledge.idempotency_conflict","Idempotency key was used for a different request.","idempotencyKey");
        return KnowledgeData.MapAt(entry,"result");
    }
    internal Map Receipt(string projectRevision,Map value,string eventRef,Map[] refs){
        return KnowledgeData.Obj("value",value,"knowledgeRevision",Sequence,"projectRevision",projectRevision,
            "knowledgeSequence",Sequence,"projectRevisionFingerprint",projectRevision,"eventRef",eventRef,"recordRefs",refs,
            "findings",new Map[0]);
    }
    internal Map NoChange(string key,string digest,string projectRevision,Map value){
        var reply=Receipt(projectRevision,value,null,new Map[0]);
        var item=KnowledgeData.Obj("projectId",projectId,"idempotencyKey",key,"requestVersion",2,"requestHash",digest,
            "baseSequence",Sequence,"result",reply);
        item["fingerprint"]=KnowledgeData.Hash(item);EnsureLayout();
        Write(Path.Combine(path,"events","receipts",KnowledgeData.Id("NoChangeKey",key)+".json"),item,false);
        return reply;
    }
    internal Map Find(string id){Map record;return committed.TryGetValue(id,out record)?record:null;}
    internal IEnumerable<Map> Of(string group){return Records.Where(r=>KnowledgeData.Text(r,"group")==group);}
    internal Map Manifest(string projectRevision){
        return KnowledgeData.Obj("schemaVersion",Version,"projectId",projectId,"knowledgeSequence",Sequence,
            "projectRevisionFingerprint",projectRevision,"projectRevision",projectRevision,
            "lastCommittedProjectRevision",LastProjectRevision,"createdAt",CreatedAt,"storeFingerprint",fingerprint);
    }
    internal Map Record(string group,string id,string type,Map content){
        KnowledgeData.Require(Groups.Contains(group)&&KnowledgeData.Digest(id)&&Find(id)==null,
            "knowledge.immutable","Immutable knowledge record already exists or is invalid.");
        return KnowledgeData.Obj("schemaVersion",Version,"projectId",projectId,"id",id,"group",group,"type",type,"data",content);
    }
    internal Map Commit(string operation,string projectRevision,string key,string digest,Map audit,IEnumerable<Map> added,
        IEnumerable<Map> changes,Map result,Action beforePublication=null){
        return Publish(Prepare(operation,projectRevision,key,digest,audit,added,changes,result),beforePublication);
    }
    internal sealed class PreparedCommit {
        internal readonly Map Event;
        internal readonly Map[] DeferredRecords;
        internal PreparedCommit(Map entry,Map[] deferredRecords){Event=entry;DeferredRecords=deferredRecords;}
    }
    internal PreparedCommit Prepare(string operation,string projectRevision,string key,string digest,Map audit,IEnumerable<Map> added,
        IEnumerable<Map> changes,Map result,bool deferRecords=false){
        var entries=added.ToArray();
        KnowledgeData.Require(entries.Select(e=>KnowledgeData.Text(e,"id")).Distinct(Ordinal).Count()==entries.Length,
            "knowledge.immutable","Duplicate immutable record in one command.");
        string tx=Guid.NewGuid().ToString("N");
        EnsureLayout();
        var pointers=entries.Select(record=>KnowledgeData.Obj("id",KnowledgeData.Text(record,"id"),
            "group",KnowledgeData.Text(record,"group"),"transaction",tx,"sha256",KnowledgeData.Hash(record))).ToArray();
        if(!deferRecords)WritePreparedRecords(entries,pointers);
        string eventRef=FileName(Sequence+1);
        var refs=entries.Select(e=>KnowledgeData.Obj("kind",KnowledgeData.Text(e,"type"),"id",KnowledgeData.Text(e,"id"))).ToArray();
        var reply=Receipt(projectRevision,result,eventRef,refs);
        reply["knowledgeRevision"]=Sequence+1;reply["knowledgeSequence"]=Sequence+1;
        var entry=KnowledgeData.Obj("schemaVersion",Version,"projectId",projectId,"projectRevision",projectRevision,
            "projectRevisionFingerprint",projectRevision,
            "sequence",Sequence+1,"previousFingerprint",fingerprint,"operation",operation,"idempotencyKey",key,
            "requestVersion",2,"requestHash",digest,"audit",audit,"records",pointers,"changes",changes.ToArray(),
            "result",reply,"createdAt",KnowledgeData.Utc());
        entry.Add("fingerprint",KnowledgeData.Hash(entry));
        return new PreparedCommit(entry,deferRecords?entries:null);
    }
    void WritePreparedRecords(Map[] records,Map[] pointers){
        for(int i=0;i<records.Length;i++){
            var pointer=pointers[i];
            string destination=Path.Combine(path,"records",KnowledgeData.Text(pointer,"group"),RecordFile(pointer));
#if NRTS_STORE_FAULT_TEST
            KnowledgeStoreFaultFixture.BeforeRecordWrite(records[i],destination);
#endif
            Write(destination,records[i],false);
        }
    }
    internal Map Publish(PreparedCommit prepared,Action beforePublication=null,Action afterPublication=null){
        var entry=prepared.Event;
        KnowledgeData.Require(KnowledgeData.Int(entry,"sequence")==Sequence+1&&
            KnowledgeData.Text(entry,"previousFingerprint")==fingerprint,"knowledge.version_conflict","The prepared knowledge event slot changed.");
        string publication=Path.Combine(path,"events",FileName(Sequence+1)+".json");
#if NRTS_STORE_FAULT_TEST
        KnowledgeStoreFaultFixture.BeforeEventWrite(entry,publication);
#endif
        if(beforePublication!=null)beforePublication();
        if(prepared.DeferredRecords!=null)
            WritePreparedRecords(prepared.DeferredRecords,KnowledgeData.Maps(entry,"records").ToArray());
        Write(publication,entry,false);
        AddCommitted(entry);
        if(afterPublication!=null)afterPublication();
        // The event is already durable. A failed derived update cannot reject that transaction.
        try{MaterializeProjections(KnowledgeData.Text(entry,"projectRevision"));}
        catch(IOException){ProjectionRecoveryRequired=true;}
        catch(UnauthorizedAccessException){ProjectionRecoveryRequired=true;}
        catch(KnowledgeError ex){if(ex.Code!="store.path"&&ex.Code!="store.budget")throw;ProjectionRecoveryRequired=true;}
        return KnowledgeData.MapAt(entry,"result");
    }
    void EnsureLayout(){
        foreach(string name in Groups.Select(g=>Path.Combine("records",g)).Concat(new[]{Path.Combine("events","audit"),"indexes","schemas"})){
            string dir=Path.Combine(path,name);Guard(dir);Directory.CreateDirectory(dir);
        }
        string schema=Path.Combine(path,"schemas","knowledge-contract.json");
        Guard(schema);
        if(!File.Exists(schema))Write(schema,KnowledgeContract.Contract,false);
        else{
            string installed=KnowledgeData.Hash(Read(schema)),active=KnowledgeContract.Fingerprint;
            if(installed==active)return;
            KnowledgeData.Require(installed==PriorContract||installed==B1Contract||installed==B2Contract||installed==B21Contract||installed==B31Contract||
                installed==B321Contract||installed==B3221Contract||installed==B32221Contract||installed==B323A1Contract||installed==B323A2Contract||
                installed==B323B1Contract||installed==B323C2Contract||installed==B33Contract||installed==B34Contract||
                installed==B4AContract||installed==B4BContract||installed==B4CContract,
                "store.schema_conflict","Stored knowledge schema is not a recognized version 1 contract.");
            string versioned=Path.Combine(path,"schemas","knowledge-contract-"+active+".json");
            Guard(versioned);
            if(!File.Exists(versioned))Write(versioned,KnowledgeContract.Contract,false);
            else KnowledgeData.Require(KnowledgeData.Hash(Read(versioned))==active,"store.schema_conflict","The active schema copy has changed.");
        }
    }
    internal void Materialize(string projectRevision){
        if(!Exists)return;
        EnsureLayout();
        MaterializeProjections(projectRevision);
    }
    internal void MaterializeDependencyIndex(Map index){
        KnowledgeData.Require(Exists,"knowledge.not_found","There is no existing store to rebuild.");
        EnsureLayout();
        WriteProjection(Path.Combine(path,"indexes","typed-dependencies.json"),index,false);
    }
    void MaterializeProjections(string projectRevision){
        var index=KnowledgeDependencies.Index(this);
        WriteProjection(Path.Combine(path,"indexes","dependencies.json"),index,false);
        WriteProjection(Path.Combine(path,"manifest.json"),Manifest(projectRevision),true);
        ProjectionRecoveryRequired=false;
    }
    Map PriorProjection(string file){
        Guard(file);
        if(!File.Exists(file))return null;
        try{return Read(file);}
        catch(System.Xml.XmlException){return null;}
        catch(InvalidCastException){return null;}
        catch(ArgumentException){return null;}
        catch(InvalidDataException){return null;}
        catch(KnowledgeError ex){if(ex.Code!="store.corrupt")throw;return null;}
    }
    void CheckManifestWatermark(string file){
        var view=PriorProjection(file);
        if(view==null||KnowledgeData.Int(view,"schemaVersion")!=Version||
            KnowledgeData.Text(view,"projectId")!=projectId||!KnowledgeData.Digest(KnowledgeData.Text(view,"storeFingerprint")))return;
        KnowledgeData.Require(KnowledgeData.Int(view,"knowledgeSequence")<=Sequence,
            "store.corrupt","Published manifests reference a missing knowledge event.");
    }
    void WriteProjection(string file,Map value,bool manifest){
        var previous=PriorProjection(file);
        if(previous!=null&&KnowledgeData.Json(previous)==KnowledgeData.Json(value))return;
        long version=KnowledgeData.Int(previous,"knowledgeSequence");
        bool usable=KnowledgeData.Int(previous,"schemaVersion")==Version&&version>=0&&version<=Sequence;
        if(usable&&manifest){
            string priorFingerprint=version==0?KnowledgeData.Hash(new object[]{Version,projectId}):KnowledgeData.Text(events[(int)version-1],"fingerprint");
            usable=KnowledgeData.Text(previous,"projectId")==projectId&&KnowledgeData.Text(previous,"storeFingerprint")==priorFingerprint;
        }
        if(usable&&!manifest)usable=KnowledgeData.Get(previous,"edges") is IList<object>&&KnowledgeData.Get(previous,"invalidated") is IList<object>;
        Write(file,value,true,usable?file+".bak":null);
    }
    internal void Audit(Map record){
        if(!Exists)return; // Merely inspecting an old project does not initialize it.
        Write(Path.Combine(path,"events","audit",Guid.NewGuid().ToString("N")+".json"),record,false);
    }
}
}
