using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;

namespace LayerDesk {
public partial class Project {
    // One coordinator for all windows and project mutations. File-level expected-content
    // checks still protect edits made by other tools outside this coordinator.
    sealed class ProjectGate:IDisposable {
        readonly Mutex gate;
        internal ProjectGate(string root){
            string key=TextHash(CanonicalFilePath(root).TrimEnd(Path.DirectorySeparatorChar).ToUpperInvariant());
            gate=new Mutex(false,@"Local\NRTS-project-"+key);
            try { if(!gate.WaitOne(5000))throw new IOException("工程正在由另一窗口写入，请刷新后重试。"); }
            catch(AbandonedMutexException){}catch{gate.Dispose();throw;}
        }
        public void Dispose(){gate.ReleaseMutex();gate.Dispose();}
    }
    internal static string TextHash(string value){
        if(value==null)return null;
        using(var bytes=new MemoryStream(Encoding.UTF8.GetBytes(value)))return SourceDocument.Hash(bytes);
    }
    const string JournalFile=".nrts-transaction.json";
    public string StorageNotice {get;private set;}
    public string LinkDiagnostic {get;private set;}
    [ThreadStatic] static string applyingRoot;
    sealed class Change {
        public string path,before,after,moveFrom,fileHash;
        public bool createFolder,remove,removeFolder;
    }
    sealed class Journal {
        public int version=1;
        public string purpose,linkGuard,dimensionGuard;
        public List<Change> entries;
    }
    string Relative(string path){
        string prefix=Root.TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar;
        var absolute=Path.GetFullPath(path);
        Check(absolute.StartsWith(prefix,StringComparison.OrdinalIgnoreCase),"事务路径超出工程。");
        return absolute.Substring(prefix.Length);
    }
    string Within(string relative){
        Check(!String.IsNullOrWhiteSpace(relative)&&!Path.IsPathRooted(relative)&&!relative.Contains(":")
            &&!relative.Split('/','\\').Any(s=>s.Length==0||s=="."||s==".."||s.TrimEnd(' ','.')!=s),"恢复清单含无效路径。");
        string path=CanonicalFilePath(Path.Combine(Root,relative));
        for(var cur=path;!Eq(cur,Root);cur=Path.GetDirectoryName(cur)){
            Check(!String.IsNullOrEmpty(cur),"恢复路径离开工程。");
            Check(!(Directory.Exists(DiskPath(cur))||File.Exists(DiskPath(cur)))||!IsLink(cur),"事务路径经过重解析点："+relative);
        }
        return path;
    }
    Change Metadata(string file,string original,string next,bool create=false){
        return new Change{path=Relative(file),before=original,after=TextHash(next),createFolder=create};
    }
    Change MetadataRemoval(string file,string original,bool folder=false){
        Check(original!=null,"待删除的元数据不存在。");
        return new Change{path=Relative(file),before=original,remove=true,removeFolder=folder};
    }
    static bool TransactionMetadata(string relative){
        return Reserved(Path.GetFileName(relative))||Eq(relative,SourceRevisionFile)||Eq(relative,TopologyLedgerFile);
    }
    static string ContentHash(string file){
        if(!File.Exists(DiskPath(file)))return null;
        using(var stream=new FileStream(DiskPath(file),FileMode.Open,FileAccess.Read,FileShare.Read))return SourceDocument.Hash(stream);
    }
    void CheckGuard(Journal journal){
        Check(journal.version==1&&journal.entries!=null&&journal.entries.Count>0,"恢复清单版本或条目无效。");
        foreach(var pair in new[]{Tuple.Create(LinksFile,journal.linkGuard),Tuple.Create(DimensionFile,journal.dimensionGuard)})
            if(!journal.entries.Any(e=>Eq(e.path,pair.Item1)))
                Check(TextHash(Read(Path.Combine(Root,pair.Item1)))==pair.Item2,"事务期间另有修改："+pair.Item1);
    }
    void Rollback(Journal journal){
        CheckGuard(journal);
        // Validate every path and hash before the first rollback action. A later edit
        // blocks recovery and leaves both the live files and manifest for inspection.
        var steps=new List<Action>();
        var ownedFolders=new HashSet<string>(journal.entries.Where(c=>c.createFolder)
            .Select(c=>Path.GetDirectoryName(Within(c.path))),StringComparer.OrdinalIgnoreCase);
        foreach(var change in journal.entries.AsEnumerable().Reverse()){
            string path=Within(change.path);
            if(change.moveFrom!=null){
                string from=Within(change.moveFrom);
                Check(!Reserved(Path.GetFileName(path))&&!Reserved(Path.GetFileName(from))&&Path.GetFileName(path)==Path.GetFileName(from)
                    &&!Path.GetFileName(path).StartsWith(".")&&change.fileHash!=null,"恢复清单中的文献迁移无效。");
                string before=ContentHash(from),after=ContentHash(path);
                if(before==change.fileHash&&after==null)continue;
                Check(before==null&&after==change.fileHash,"文献路径或内容已变更："+path);
                steps.Add(()=>{Check(!File.Exists(DiskPath(from))&&ContentHash(path)==change.fileHash,"文献恢复时已变更："+path);File.Move(DiskPath(path),DiskPath(from));});continue;
            }
            Check(TransactionMetadata(change.path),"恢复清单中的元数据路径无效。");
            string current=Read(path);
            if(change.remove){
                Check(change.before!=null&&change.after==null&&!change.createFolder&&(!change.removeFolder||Eq(Path.GetFileName(path),ObjectFile)),"恢复清单中的删除记录无效。");
                if(current==change.before)continue;
                Check(current==null,"删除后又有其他文件写入："+path);
                string folder=Path.GetDirectoryName(path);
                if(change.removeFolder)Check(!Eq(folder,Root)&&(!Directory.Exists(DiskPath(folder))||Directory.GetFileSystemEntries(DiskPath(folder)).Length==0),"被回收的对象目录已有其他内容："+folder);
                steps.Add(()=>{
                    Check(Read(path)==null,"恢复时文件已重新出现："+path);
                    if(change.removeFolder){Check(!Directory.Exists(DiskPath(folder))||Directory.GetFileSystemEntries(DiskPath(folder)).Length==0,"恢复对象目录时已有其他内容："+folder);Directory.CreateDirectory(DiskPath(folder));}
                    Write(path,change.before,null);
                });continue;
            }
            Check(change.after!=null&&!change.removeFolder&&(!change.createFolder||change.before==null&&Eq(Path.GetFileName(path),ObjectFile)),"恢复清单中的元数据无效。");
            if(change.createFolder){
                var folder=Path.GetDirectoryName(path);
                Check(!Eq(folder,Root),"不能回收工程根目录。");
                if(Directory.Exists(DiskPath(folder))){
                    foreach(string child in Directory.GetFileSystemEntries(DiskPath(folder)).Select(NormalPath))
                        Check(Eq(child,path)||ownedFolders.Contains(child),"新对象内有独立新增内容："+child);
                    if(current==null)steps.Add(()=>Directory.Delete(DiskPath(folder)));
                }
            }
            if(current==change.before)continue;
            Check(TextHash(current)==change.after,"写入后又有修改："+path);
            if(change.before!=null)steps.Add(()=>Write(path,change.before,current));
            else steps.Add(()=>{
                Check(Read(path)==current,"恢复时文件已变更："+path);
                string folder=Path.GetDirectoryName(path);
                if(change.createFolder)Check(!Eq(folder,Root)&&Directory.GetFileSystemEntries(DiskPath(folder)).Length==1,"新对象已新增其他内容："+folder);
                File.Delete(DiskPath(path));
                if(change.createFolder)Directory.Delete(DiskPath(folder));
            });
        }
        foreach(var step in steps)step();
    }
    void RecoverPending(){
        if(Eq(applyingRoot,Root))return;
        string file=Path.Combine(Root,JournalFile),text=Read(file);
        if(text==null)return;
        try{Rollback(Decode<Journal>(text));File.Delete(DiskPath(file));StorageNotice="已恢复上次未提交的工程事务。";}
        catch(Exception ex){throw new IOException("未完成事务需要人工核对。已保留恢复清单 "+file+"。"+ex.Message,ex);}
    }
    ProjectGate BeginEdit(bool repair=false){
        var gate=new ProjectGate(Root);
        try{RecoverPending();Check(Read(Path.Combine(Root,DimensionFile))==dimensionText,"工程维度基线已更改，请刷新。");Check(repair||String.IsNullOrEmpty(LinkDiagnostic),"请先使用编辑关系文件修复工程。"+LinkDiagnostic);return gate;}
        catch{gate.Dispose();throw;}
    }
    void Transaction(string purpose,List<Change> entries,Action body){
        if(entries.Count==0)return;
        PrepareTopologyVersion(entries);
        var journal=new Journal{purpose=purpose,entries=entries,linkGuard=TextHash(LinkText),dimensionGuard=TextHash(dimensionText)};
        CheckGuard(journal);
        foreach(var change in entries){
            string path=Within(change.path);
            if(change.moveFrom!=null)Check(ContentHash(Within(change.moveFrom))==change.fileHash&&!File.Exists(DiskPath(path)),"待移动原件已更改。");
            else Check(Read(path)==change.before,"事务开始前文件已修改："+path);
        }
        string file=Path.Combine(Root,JournalFile);
        Write(file,Json(journal),null);
        string previous=applyingRoot;applyingRoot=Root;
        try{
            try{body();FinishTopologyVersion();}catch(Exception failure){
                try{Rollback(journal);File.Delete(DiskPath(file));}
                catch(Exception conflict){throw new IOException(failure.Message+"；事务待恢复："+file+"。"+conflict.Message,failure);}
                throw;
            }
            File.Delete(DiskPath(file));
            TopologyVersionCommitted();
        }finally{applyingRoot=previous;}
    }
    // Compiled only into the regression executable, never into a release.
#if NRTS_STORAGE_PROBE
    static int hit;
#endif
    [System.Diagnostics.Conditional("NRTS_STORAGE_PROBE")]
    internal static void StorageStep(string step){
#if NRTS_STORAGE_PROBE
        string signal=Environment.GetEnvironmentVariable("NRTS_TEST_BARRIER");
        if(signal==null||step!=Environment.GetEnvironmentVariable("NRTS_TEST_STEP"))return;
        int occurrence;int.TryParse(Environment.GetEnvironmentVariable("NRTS_TEST_OCCURRENCE"),out occurrence);
        if(++hit!=Math.Max(1,occurrence))return;
        File.WriteAllText(signal,step);
        while(!File.Exists(signal+".release"))Thread.Sleep(25);
#endif
    }
}
}
