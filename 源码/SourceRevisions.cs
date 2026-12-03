using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

namespace LayerDesk {
public sealed class SourceEditSession {
    public string id,projectId,documentId,owner,file,baseRevisionId,baseSha256,workPath;
}
public sealed class SourceRevisionResult {
    public string documentId,revisionId,previousRevisionId,sha256,previousSha256,path,owner,file,createdUtc;
    public bool changed;
}
public sealed class SourceRevisionRecord {
    public string id,parentId,sha256,format,createdUtc;
    public long length;
}
public sealed class SourceDocumentHistory {
    public string documentId,owner,file;
    public List<SourceRevisionRecord> revisions=new List<SourceRevisionRecord>();
}
public sealed class SourceRevisionCatalog {
    public int schemaVersion=1;
    public string projectId;
    public long generation;
    public Dictionary<string,string> current=new Dictionary<string,string>(StringComparer.Ordinal);
    public Dictionary<string,string> retiredAliases=new Dictionary<string,string>(StringComparer.Ordinal);
    public List<SourceDocumentHistory> documents=new List<SourceDocumentHistory>();
}

public partial class Project {
    internal const string SourceRevisionFile=".nrts-sources.json";
    internal const string HistoryDirectory=".nrts-history";
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,EntryPoint="GetLongPathNameW",ExactSpelling=true)]
    static extern uint GetLongSourcePath(string path,StringBuilder buffer,uint capacity);
    internal static string CanonicalFilePath(string path){
        string full=NormalPath(Path.GetFullPath(path));
        if(Environment.OSVersion.Platform!=PlatformID.Win32NT)return full;
        var tail=new Stack<string>();string existing=full;
        while(!Directory.Exists(DiskPath(existing))&&!File.Exists(DiskPath(existing))){
            string parent=Path.GetDirectoryName(existing);if(String.IsNullOrEmpty(parent)||Eq(parent,existing))return full;
            tail.Push(Path.GetFileName(existing));existing=parent;
        }
        var buffer=new StringBuilder(32768);uint length=GetLongSourcePath(DiskPath(existing,true),buffer,(uint)buffer.Capacity);
        if(length==0||length>=buffer.Capacity)return full;
        string canonical=NormalPath(buffer.ToString());while(tail.Count>0)canonical=Path.Combine(canonical,tail.Pop());return canonical;
    }
    internal static IDisposable AcquireProjectLock(string root){return new ProjectGate(root);}
    static bool RevisionKey(string value){return value!=null&&value.Length==32&&value.All(Uri.IsHexDigit);}
    static bool SourceHash(string value){return value!=null&&value.Length==64&&value.All(Uri.IsHexDigit);}
    internal string HistoryPath(string relative){return Within(HistoryDirectory+"/"+relative);}
    internal string EnsureHistoryFolder(string relative){
        string path=HistoryPath(relative);Directory.CreateDirectory(DiskPath(path));
        // Recheck after creation so a redirected history directory is never accepted.
        return HistoryPath(relative);
    }
    internal SourceRevisionCatalog ReadSourceCatalog(out string original){
        original=Read(Within(SourceRevisionFile));
        if(original==null){
            var root=Decode<Dictionary<string,object>>(Read(Within(ObjectFile)));object version;
            Check(!root.TryGetValue("schemaVersion",out version)||!(version is int)||(int)version<2,"资料修订清单已缺失，不能回退为扫描旧文件。请从工程备份恢复清单。");
            return new SourceRevisionCatalog{projectId=RootId};
        }
        var shape=Decode<Dictionary<string,object>>(original);
        Check(shape!=null&&new[]{"schemaVersion","projectId","generation","current","documents"}.All(shape.ContainsKey),"资料修订清单缺少必要字段，不能使用旧文件替代当前修订。");
        var catalog=Decode<SourceRevisionCatalog>(original);
        Check(catalog!=null&&catalog.schemaVersion==1&&catalog.projectId==RootId&&catalog.generation>=0&&
            catalog.current!=null&&catalog.documents!=null,"资料修订清单不属于当前工程，或格式无法读取。");
        var ids=new HashSet<string>(StringComparer.Ordinal);
        foreach(var document in catalog.documents){
            Check(document!=null&&!String.IsNullOrWhiteSpace(document.documentId)&&ids.Add(document.documentId)&&
                !String.IsNullOrWhiteSpace(document.owner)&&!String.IsNullOrWhiteSpace(document.file)&&
                !Path.IsPathRooted(document.file)&&!document.file.Split('/','\\').Any(p=>p==".."||p=="."||p.Length==0)&&
                document.revisions!=null,"资料修订清单存在重复或无效的资料标识。");
            var revisions=new HashSet<string>(StringComparer.Ordinal);
            foreach(var revision in document.revisions){
                Check(revision!=null&&RevisionKey(revision.id)&&revisions.Add(revision.id)&&SourceHash(revision.sha256)&&
                    revision.length>=0&&revision.format!=null&&revision.format.Length<=40&&
                    (revision.format==""||revision.format.StartsWith(".")&&revision.format.IndexOfAny(Path.GetInvalidFileNameChars())<0&&
                    !revision.format.Contains("/")&&!revision.format.Contains("\\")),"资料修订记录无效。");
                Check(revision.parentId==null||revisions.Contains(revision.parentId)&&revision.parentId!=revision.id,"资料修订的前序记录无效。");
            }
            string current;
            Check(catalog.current.TryGetValue(document.documentId,out current)&&revisions.Contains(current),"资料没有明确选定的当前修订。");
        }
        Check(catalog.current.Count==ids.Count,"资料修订选择包含未知资料。");
        if(catalog.retiredAliases==null)catalog.retiredAliases=new Dictionary<string,string>(StringComparer.Ordinal);
        foreach(var alias in catalog.retiredAliases)Check(ids.Contains(alias.Key)&&ids.Contains(alias.Value)&&alias.Key!=alias.Value&&
            !catalog.retiredAliases.ContainsKey(alias.Value),"资料修订存在无效的历史文件归属。");
        return catalog;
    }
    string RevisionPath(SourceRevisionRecord revision,bool verify){
        string path=HistoryPath("sources/"+revision.sha256.ToLowerInvariant()+revision.format);
        Check(File.Exists(DiskPath(path)),"历史原件已缺失，请保留当前工作文件并检查工程备份。");
        if(verify){
            using(var stream=new FileStream(DiskPath(path),FileMode.Open,FileAccess.Read,FileShare.Read))
                Check(stream.Length==revision.length&&Eq(SourceDocument.Hash(stream),revision.sha256),"历史原件内容已被外部修改，无法继续使用这份修订。");
        }
        return path;
    }
    SourceRevisionResult RevisionResult(SourceDocumentHistory document,SourceRevisionRecord revision,bool changed=false,bool verify=true){
        var previous=document.revisions.FirstOrDefault(r=>r.id==revision.parentId);
        return new SourceRevisionResult{documentId=document.documentId,revisionId=revision.id,previousRevisionId=revision.parentId,
            sha256=revision.sha256,previousSha256=previous==null?null:previous.sha256,path=RevisionPath(revision,verify),
            owner=document.owner,file=document.file,createdUtc=revision.createdUtc,changed=changed};
    }
    SourceRevisionRecord CaptureSourceBytes(string path,string format,string parentId){
        Check(File.Exists(DiskPath(path))&&!IsLink(path),"找不到可读取的原件，或原件已改为文件系统链接。");
        string folder=EnsureHistoryFolder("sources"),temporary=Path.Combine(folder,".copy-"+Key());
        try{
            long length;string hash;
            using(var source=new FileStream(DiskPath(path),FileMode.Open,FileAccess.Read,FileShare.Read))
            using(var copy=new FileStream(DiskPath(temporary),FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){
                source.CopyTo(copy);length=copy.Length;copy.Flush(true);copy.Position=0;hash=SourceDocument.Hash(copy);
            }
            var result=new SourceRevisionRecord{id=Key(),parentId=parentId,sha256=hash,format=format,length=length,createdUtc=DateTime.UtcNow.ToString("o")};
            string target=HistoryPath("sources/"+hash+format);
            if(File.Exists(DiskPath(target)))RevisionPath(result,true);
            else File.Move(DiskPath(temporary),DiskPath(target));
            File.SetAttributes(DiskPath(target),File.GetAttributes(DiskPath(target))|FileAttributes.ReadOnly);
            RevisionPath(result,true);
            return result;
        }finally{if(File.Exists(DiskPath(temporary)))File.Delete(DiskPath(temporary));}
    }
    SourceDocumentHistory EnsureSource(SourceRevisionCatalog catalog,string owner,string file){
        Item item=null;Check(owner!=null&&file!=null&&Items.TryGetValue(owner,out item),"资料所属对象已不存在。");
        string id=DocumentId(owner,file);var document=catalog.documents.FirstOrDefault(d=>d.documentId==id);
        if(document!=null){RevisionPath(document.revisions.First(r=>r.id==catalog.current[id]),true);return document;}
        string path=item.Files.FirstOrDefault(f=>Eq(DocumentKey(item,f),file));
        Check(path!=null,"找不到待登记的工程资料："+file);
        var revision=CaptureSourceBytes(path,Path.GetExtension(file).ToLowerInvariant(),null);
        document=new SourceDocumentHistory{documentId=id,owner=owner,file=file};document.revisions.Add(revision);
        catalog.documents.Add(document);catalog.current.Add(id,revision.id);return document;
    }
    void SaveSourceCatalog(SourceRevisionCatalog catalog,string original){
        catalog.generation++;string next=Json(catalog),path=Within(SourceRevisionFile);
        string rootPath=Within(ObjectFile),before=Read(rootPath);var data=Decode<Dictionary<string,object>>(before);object version;
        Check(Field(data,"id")==RootId,"工程根对象身份已改变，请重新打开工程。");
        bool upgrade=!data.TryGetValue("schemaVersion",out version)||!(version is int)||(int)version!=2;
        bool pinRules=dimensionText==null;string pinned=pinRules?Json(Registry):null;
        if(!upgrade&&!pinRules){Write(path,next,original);return;}
        data["schemaVersion"]=2;string upgraded=upgrade?Json(data):before;
        // The old executable rejects schema 2. Publish the format gate and source
        // selection together. Pin the effective rules once, so a later installation
        // template cannot change the meaning of this project's archived snapshots.
        var changes=new List<Change>{Metadata(path,original,next)};
        if(upgrade)changes.Add(Metadata(rootPath,before,upgraded));
        if(pinRules)changes.Add(Metadata(Within(DimensionFile),null,pinned));
        Transaction("启用资料修订",changes,()=>{
            if(upgrade)Write(rootPath,upgraded,before);StorageStep("source-format-written");
            Write(path,next,original);if(pinRules)Write(Within(DimensionFile),pinned,null);
        });
        if(upgrade){Items[RootId].Original=upgraded;Items[RootId].Part=Decode<Part>(upgraded);}
        if(pinRules)dimensionText=pinned;
    }
    void EnableVersionFormat(){
        var raw=Decode<Dictionary<string,object>>(Read(Within(ObjectFile)));object version;
        if(raw.TryGetValue("schemaVersion",out version)&&version is int&&(int)version==2&&dimensionText!=null)return;
        string original;var catalog=ReadSourceCatalog(out original);SaveSourceCatalog(catalog,original);
    }
    /// <summary>Freeze one explicit input selection. Historical citations never add historical revisions to this set.</summary>
    internal void FreezeSourceInputs(IEnumerable<LayerLiterature> documents){
        using(BeginEdit()){
            string original;var catalog=ReadSourceCatalog(out original);int count=catalog.documents.Count;
            foreach(var document in documents.Where(d=>d.Path!=null))EnsureSource(catalog,document.Owner,document.FileName);
            if(catalog.documents.Count!=count)SaveSourceCatalog(catalog,original);
        }
    }
    public SourceRevisionResult CurrentSource(string owner,string file){
        string original;var catalog=ReadSourceCatalog(out original);string id=DocumentId(owner,file);
        Check(!catalog.retiredAliases.ContainsKey(id),"该文件已登记为另一份资料的历史修订，请从当前资料打开。");
        var document=catalog.documents.FirstOrDefault(d=>d.documentId==id);
        if(document==null)return null;
        var result=RevisionResult(document,document.revisions.First(r=>r.id==catalog.current[id]));result.owner=owner;result.file=file;return result;
    }
    internal string CanonicalSourceFile(string owner,string file){
        Item item;Check(Items.TryGetValue(owner,out item),"资料所属对象已不存在。");
        string absolute=CanonicalFilePath(file);
        string found=item.Files.FirstOrDefault(path=>Eq(CanonicalFilePath(path),absolute));
        Check(found!=null,"资料不属于此对象，或已移动。请刷新工程后重新打开参数提取。");return found;
    }
    internal string CurrentParameterPath(string owner,string file){
        file=CanonicalSourceFile(owner,file);var item=Items[owner];
        string key=DocumentKey(item,file);Check(!IsHistoricalSource(owner,key),"这份文件已作为历史修订保留，请从当前资料提取参数。");
        var revision=CurrentSource(owner,key);return revision==null?file:revision.path;
    }
    internal SourceDocument OpenParameterSource(string owner,string file,CancellationToken cancel){
        string path;SourceRevisionResult revision;
        using(new ProjectGate(Root)){
            var current=new Project(Root);file=current.CanonicalSourceFile(owner,file);path=current.CurrentParameterPath(owner,file);
            revision=current.CurrentSource(owner,DocumentKey(current.Items[owner],file));
        }
        var document=SourceDocument.Open(path,cancel);
        Check(revision==null||Eq(document.Digest,revision.sha256),"当前资料修订的内容已改变，请重新打开参数提取。");
        document.FileName=Path.GetFileName(file);return document;
    }
    internal List<SourceRevisionResult> CurrentSourceDocuments(){
        string original;var catalog=ReadSourceCatalog(out original);var result=new List<SourceRevisionResult>();
        foreach(var document in catalog.documents){
            if(catalog.retiredAliases.ContainsKey(document.documentId))continue;
            string owner=null,file=null;
            foreach(var item in Items.Values){
                foreach(string path in item.Files){
                    string key=DocumentKey(item,path);
                    if(DocumentId(item.Part.id,key)==document.documentId){owner=item.Part.id;file=key;break;}
                }
                if(owner!=null)break;
                if(item.Part.documentIds!=null){
                    var entry=item.Part.documentIds.FirstOrDefault(p=>p.Value==document.documentId);
                    if(entry.Key!=null){owner=item.Part.id;file=entry.Key;break;}
                }
            }
            if(owner==null&&document.owner!=null&&Items.ContainsKey(document.owner)&&DocumentId(document.owner,document.file)==document.documentId){owner=document.owner;file=document.file;}
            if(owner==null)continue;
            var revision=RevisionResult(document,document.revisions.First(r=>r.id==catalog.current[document.documentId]),false,false);
            revision.owner=owner;revision.file=file;result.Add(revision);
        }
        return result;
    }
    internal string CurrentDocumentId(string documentId){
        string original,target;var catalog=ReadSourceCatalog(out original);
        return catalog.retiredAliases.TryGetValue(documentId,out target)?target:documentId;
    }
    internal bool IsHistoricalSource(string owner,string file){return CurrentDocumentId(DocumentId(owner,file))!=DocumentId(owner,file);}
    public List<SourceRevisionResult> SourceHistory(string documentId){
        string original;var catalog=ReadSourceCatalog(out original);var document=catalog.documents.FirstOrDefault(d=>d.documentId==documentId);
        return document==null?new List<SourceRevisionResult>():document.revisions.Select(r=>RevisionResult(document,r)).ToList();
    }
    public string ResolveSourceRevision(string documentId,string sha256){
        if(String.IsNullOrWhiteSpace(documentId)||String.IsNullOrWhiteSpace(sha256))return null;
        string original;var catalog=ReadSourceCatalog(out original);var document=catalog.documents.FirstOrDefault(d=>d.documentId==documentId);
        var revision=document==null?null:document.revisions.FirstOrDefault(r=>Eq(r.sha256,sha256));
        return revision==null?null:RevisionPath(revision,true);
    }
    public SourceEditSession BeginSourceEdit(string owner,string file){
        using(BeginEdit()){
            string original;var catalog=ReadSourceCatalog(out original);int count=catalog.documents.Count;
            var document=EnsureSource(catalog,owner,file);if(catalog.documents.Count!=count)SaveSourceCatalog(catalog,original);
            Check(!catalog.retiredAliases.ContainsKey(document.documentId),"该文件已归入另一份资料，请编辑它的当前修订。");
            var revision=document.revisions.First(r=>r.id==catalog.current[document.documentId]);
            var edit=new SourceEditSession{id=Key(),projectId=RootId,documentId=document.documentId,owner=owner,file=file,
                baseRevisionId=revision.id,baseSha256=revision.sha256};
            string folder=EnsureHistoryFolder("edits/"+edit.id);edit.workPath=Path.Combine(folder,Path.GetFileName(file));
            // A byte copy, never a hard link: editing cannot change an archived revision.
            using(var source=new FileStream(DiskPath(RevisionPath(revision,true)),FileMode.Open,FileAccess.Read,FileShare.Read))
            using(var destination=new FileStream(DiskPath(edit.workPath),FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                source.CopyTo(destination);destination.Flush(true);
            }
            WriteNew(Path.Combine(folder,".edit.json"),Json(edit));return edit;
        }
    }
    public SourceRevisionResult RegisterSourceEdit(SourceEditSession session){
        Check(session!=null&&RevisionKey(session.id)&&session.projectId==RootId,"编辑会话不属于当前工程。");
        using(BeginEdit()){
            string manifest=HistoryPath("edits/"+session.id+"/.edit.json");
            string saved=Read(manifest);Check(saved!=null,"找不到资料编辑记录，请重新打开资料编辑。");
            var edit=Decode<SourceEditSession>(saved);
            Check(edit!=null&&Json(edit)==Json(session)&&edit.projectId==RootId,"编辑会话已经更改，请重新打开资料编辑。");
            string expected=HistoryPath("edits/"+edit.id+"/"+Path.GetFileName(edit.file));
            Check(Eq(CanonicalFilePath(edit.workPath),CanonicalFilePath(expected)),"编辑文件离开了这次工作副本。");
            string original;var catalog=ReadSourceCatalog(out original);
            var document=catalog.documents.FirstOrDefault(d=>d.documentId==edit.documentId);
            Check(document!=null,"找不到编辑会话对应的资料。");
            Check(!catalog.retiredAliases.ContainsKey(document.documentId),"这份资料已被归入另一资料家族。工作副本已保留，请从当前资料重新登记。");
            var current=document.revisions.First(r=>r.id==catalog.current[document.documentId]);
            var next=CaptureSourceBytes(expected,Path.GetExtension(edit.file).ToLowerInvariant(),current.id);
            if(current.id!=edit.baseRevisionId){
                Check(current.parentId==edit.baseRevisionId&&Eq(current.sha256,next.sha256),"这份资料已由另一编辑会话更新。已保留你的工作文件，请先比较两份修改。");
                return RevisionResult(document,current);
            }
            Check(Eq(current.sha256,edit.baseSha256),"编辑会话的基础原件不一致。");
            if(Eq(next.sha256,current.sha256))return RevisionResult(document,current);
            document.revisions.Add(next);catalog.current[document.documentId]=next.id;SaveSourceCatalog(catalog,original);
            return RevisionResult(document,next,true);
        }
    }
    /// <summary>The caller explicitly selects both the document family and replacement file.
    /// If the replacement was already a project source, retire its independent current-input identity.
    /// Neither file names nor modification times infer this relationship.</summary>
    public SourceRevisionResult RegisterSourceReplacement(string owner,string file,string replacementPath,string expectedRevisionId=null){
        Check(!String.IsNullOrWhiteSpace(replacementPath),"请选择修正版文件。");
        using(BeginEdit()){
            string original;var catalog=ReadSourceCatalog(out original);
            var document=EnsureSource(catalog,owner,file);
            Check(!catalog.retiredAliases.ContainsKey(document.documentId),"请选择此资料家族的当前资料。");
            string path=CanonicalFilePath(replacementPath);
            if(path.StartsWith(Root.TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))Within(Relative(path));
            string format=Path.GetExtension(file).ToLowerInvariant();
            Check(Eq(Path.GetExtension(path),format),"修正版须保持原资料格式；请先转换为 "+format+" 再登记。");
            var previous=document.revisions.First(r=>r.id==catalog.current[document.documentId]);
            Check(expectedRevisionId==null||previous.id==expectedRevisionId,"这份资料已由另一编辑会话更新。导入文件已保留，请先比较当前修订后再登记。");
            var next=CaptureSourceBytes(path,format,previous.id);
            SourceDocumentHistory alias=null;
            foreach(var candidate in Items.Values){
                string input=candidate.Files.FirstOrDefault(f=>Eq(f,path));if(input==null)continue;
                string key=DocumentKey(candidate,input),id=DocumentId(candidate.Part.id,key);
                if(id!=document.documentId){
                    alias=EnsureSource(catalog,candidate.Part.id,key);string target;
                    Check(!catalog.retiredAliases.TryGetValue(id,out target)||target==document.documentId,"这个文件已经归入另一份资料，不能重复归属。");
                    Check(!catalog.retiredAliases.Values.Contains(id),"这个文件已有其他历史文件归属，请先选择该资料家族的当前资料。");
                }
                break;
            }
            bool changed=!Eq(next.sha256,previous.sha256);
            if(changed){document.revisions.Add(next);catalog.current[document.documentId]=next.id;}
            bool retired=alias!=null&&!catalog.retiredAliases.ContainsKey(alias.documentId);
            if(alias!=null)catalog.retiredAliases[alias.documentId]=document.documentId;
            if(changed||retired||original==null||Json(catalog)!=original)SaveSourceCatalog(catalog,original);
            return RevisionResult(document,changed?next:previous,changed||retired);
        }
    }
}
}
