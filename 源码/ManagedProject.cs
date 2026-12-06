using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed class ManagedProject : IDisposable {
    const string ConfigName="managed-projects.json";
    const string Version="nrts-managed-project/1";
    const string MarkerName="managed-project.json";
    const string LockName="managed-project.lock";
    internal const string LegacyJournal=".nrts-transaction.json";
    internal const string JournalName="project-coordination.json";
    [ThreadStatic] static Dictionary<string,ManagedProject> held;
    readonly string root;
    readonly FileStream handle;
    int depth=1;
    internal readonly string InstanceId, ProjectId, RootIdentityFingerprint;

    ManagedProject(string root,Map entry,FileStream handle){
        this.root=root;this.handle=handle;InstanceId=D.Text(entry,"instanceId");ProjectId=D.Text(entry,"projectId");
        RootIdentityFingerprint=D.Text(entry,"rootIdentity");
    }
    static string Normalize(string path){
        string full=Path.GetFullPath(path);
        return full.Length>Path.GetPathRoot(full).Length?full.TrimEnd(Path.DirectorySeparatorChar,Path.AltDirectorySeparatorChar):full;
    }
    static string Sidecar(string root,string name){return Path.Combine(root,".nrts",name);}
    static string Disk(string path){return Project.DiskPath(path);}
    static bool Equal(string a,string b){return String.Equals(a,b,StringComparison.OrdinalIgnoreCase);}
    static void Require(bool condition,string message){
        D.Require(condition,"managed.registration_mismatch",message);
    }
    static bool Present(string path){
        try{File.GetAttributes(Disk(path));return true;}
        catch(FileNotFoundException){return false;}
        catch(DirectoryNotFoundException){return false;}
    }
    static void PlainPath(string path){
        for(string cursor=path;!String.IsNullOrEmpty(cursor);cursor=Path.GetDirectoryName(cursor))
            if(Present(cursor))Require((File.GetAttributes(Disk(cursor))&FileAttributes.ReparsePoint)==0,
                "Managed project paths cannot traverse reparse points.");
    }
    static Map Read(string path){
        PlainPath(path);
        Require(new FileInfo(Disk(path)).Length<=128*1024,"Managed registration exceeds its size limit.");
        var value=NativeFactJson.Read(File.ReadAllBytes(Disk(path))) as Map;
        Require(value!=null,"Managed registration must be an object.");
        return value;
    }
    static Map[] Entries(){
        string file=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,ConfigName);
        if(!Present(file))return new Map[0];
        var config=Read(file);
        var entries=D.Maps(config,"projects").ToArray();
        Require(config.Count==2&&D.Text(config,"version")==Version&&D.Get(config,"projects") is System.Collections.IList&&entries.Length<=64,
            "Unknown managed installation registration format.");
        foreach(var entry in entries){
            string path=D.Text(entry,"root");
            Require(entry.Count==4&&Path.IsPathRooted(path)&&Normalize(path)==path&&D.Digest(D.Text(entry,"rootIdentity"))&&
                D.Digest(D.Text(entry,"instanceId"))&&D.Text(entry,"projectId").Length>0,"Incomplete managed installation registration.");
        }
        Require(entries.Select(x=>D.Text(x,"root")).Distinct(StringComparer.OrdinalIgnoreCase).Count()==entries.Length&&
            entries.Select(x=>D.Text(x,"rootIdentity")).Distinct(StringComparer.Ordinal).Count()==entries.Length&&
            entries.Select(x=>D.Text(x,"instanceId")).Distinct(StringComparer.Ordinal).Count()==entries.Length,
            "Managed installation registration is ambiguous.");
        return entries;
    }
    static Map Entry(string root,Map[] entries,bool markerPresent){
        var entry=entries.SingleOrDefault(x=>Equal(root,D.Text(x,"root")));
        for(string parent=Path.GetDirectoryName(root);!String.IsNullOrEmpty(parent);parent=Path.GetDirectoryName(parent))
            Require(!entries.Any(x=>Equal(parent,D.Text(x,"root")))&&!Present(Sidecar(parent,MarkerName)),
                "The project cannot be opened through an independent root inside a managed project.");
        if(entry==null&&!markerPresent&&entries.Length==0)return null;
        if(entry==null&&!markerPresent){
            if(!Directory.Exists(Disk(root)))return null;
            string identity=RootIdentity(root,false);
            Require(!entries.Any(x=>D.Text(x,"rootIdentity")==identity),"The project was opened through an unregistered root alias.");
            return null;
        }
        Require(entry!=null&&D.Text(entry,"rootIdentity")==RootIdentity(root,true),"Managed installation and project root do not match.");
        return entry;
    }
    static Map Marker(Map entry){
        return D.Obj("version",Version,"projectId",D.Text(entry,"projectId"),"instanceId",D.Text(entry,"instanceId"),
            "rootIdentity",D.Text(entry,"rootIdentity"));
    }
    static bool Pending(string root){return Present(Sidecar(root,JournalName));}
    internal static bool LooksManaged(string path){
        string root=Normalize(path);
        return Present(Sidecar(root,MarkerName))||Pending(root)||Entries().Any(e=>Equal(root,D.Text(e,"root")));
    }
    static void Verify(string root,Map entry){
        string marker=Sidecar(root,MarkerName),lockPath=Sidecar(root,LockName);
        Require(Present(marker)&&Present(lockPath)&&D.Json(Read(marker))==D.Json(Marker(entry)),
            "Managed installation and project marker do not match.");
        PlainPath(lockPath);
        D.Require(!Present(Path.Combine(root,LegacyJournal)),"managed.recovery_required","A managed project has a pending legacy transaction.");
    }
    internal static ManagedProject Enter(string path,bool allowPending=false){
        string root=Normalize(path);
        ManagedProject previous;
        if(held!=null&&held.TryGetValue(root,out previous)){previous.depth++;return previous;}
        var entry=Entry(root,Entries(),Present(Sidecar(root,MarkerName)));
        if(entry==null){
            D.Require(!Pending(root),"managed.recovery_required","A coordination journal requires a trusted project registration.");
            return null;
        }
        Verify(root,entry);
        FileStream handle;
        try{handle=new FileStream(Disk(Sidecar(root,LockName)),FileMode.Open,FileAccess.ReadWrite,FileShare.None);}
        catch(IOException){throw new KnowledgeError("managed.busy","The managed project is busy or its exclusive lock is unavailable.");}
        try{
            Verify(root,entry);
            D.Require(allowPending||!Pending(root),"managed.recovery_required","The managed project requires trusted recovery.");
            var scope=new ManagedProject(root,entry,handle);
            if(held==null)held=new Dictionary<string,ManagedProject>(StringComparer.OrdinalIgnoreCase);
            held.Add(root,scope);
            return scope;
        }catch{handle.Dispose();throw;}
    }
    internal static ManagedProject Current(string path){
        string root=Normalize(path);
        D.Require(held!=null&&held.ContainsKey(root),
            "managed.unauthorized","Target admission requires the authenticated project lock.");
        return held[root];
    }
    internal void RecheckRoot(){
        Require(depth>0&&RootIdentity(root,true)==RootIdentityFingerprint,
            "The registered project root changed during the transaction.");
    }
    internal Map ReadRelationTarget(string path,out byte[] bytes){
        RecheckRoot();
        string expected=Path.Combine(root,Project.LinksFile);
        D.Require(path==expected,"candidate.target_not_admitted","The relation target is not the literal registered root file.");
        try{
            PlainPath(path);
            var attributes=File.GetAttributes(Disk(path));
            D.Require((attributes&(FileAttributes.Directory|FileAttributes.Device|FileAttributes.ReparsePoint))==0,
                "candidate.target_not_admitted","The relation target must be an existing ordinary file.",path);
            using(var stream=new FileStream(Disk(path),FileMode.Open,FileAccess.Read,FileShare.Read)){
                FileIdentity info;
                var stable=new WideFileIdentity();
                var final=new StringBuilder(32768);
                uint size=GetFinalPathNameByHandle(stream.SafeFileHandle,final,(uint)final.Capacity,0);
                D.Require(GetFileInformationByHandle(stream.SafeFileHandle,out info)&&
                    (info.attributes&((uint)FileAttributes.Directory|(uint)FileAttributes.Device|(uint)FileAttributes.ReparsePoint))==0&&
                    info.links==1&&GetFileInformationByHandleEx(stream.SafeFileHandle,18,out stable,24)&&
                    (stable.low!=0||stable.high!=0)&&size>0&&size<final.Capacity&&
                    final.ToString()==@"\\?\"+expected,
                    "candidate.target_not_admitted","The relation target has an alias or lacks a canonical file identity.",path);
                D.Require(stream.Length<=8*1024*1024,"knowledge.budget","The relation target exceeds the planning limit.",path);
                using(var reader=new BinaryReader(stream)){
                    bytes=reader.ReadBytes((int)stream.Length);
                    D.Require(bytes.LongLength==stream.Length,"candidate.target_not_admitted","The relation target changed during the read.",path);
                }
                return D.Obj("targetCanonicalPath",expected,"targetVolumeIdentity",stable.volume.ToString("x16"),
                    "targetFileIdentity",stable.high.ToString("x16")+stable.low.ToString("x16"),
                    "targetBaseSha256",NativeFactJson.Hash(bytes));
            }
        }catch(IOException){
            throw new KnowledgeError("candidate.target_not_admitted","The existing relation target could not be opened and identified.",path);
        }catch(UnauthorizedAccessException){
            throw new KnowledgeError("candidate.target_not_admitted","Permission to inspect the existing relation target was denied.",path);
        }
    }
    internal void RequireRelationWriteAccess(string path){
        RecheckRoot();
        try{
            using(var stream=new FileStream(Disk(path),FileMode.Open,FileAccess.ReadWrite,FileShare.Read)){}
        }catch(IOException){
            throw new KnowledgeError("project.target_write_unavailable","The exact relation file is not writable.");
        }catch(UnauthorizedAccessException){
            throw new KnowledgeError("project.target_write_unavailable","Permission to replace the exact relation file was denied.");
        }
    }
    internal static void CheckProjectIdentity(ManagedProject current,string projectId){
        Require(current==null||current.ProjectId==projectId,"Managed project root object differs from its registered identity.");
    }
    internal string CoordinationJournal(){return Disk(Sidecar(root,JournalName));}
    internal bool HasCoordinationJournal(){return Pending(root);}
    internal static void RequireLegacyWriter(ManagedProject current){
        if(current==null)throw new KnowledgeError("project.unmanaged_read_only","未纳管工程仅可读取，不能保存工程内容。");
        throw new KnowledgeError("managed.write_required","已纳管工程只能通过正式审批和提交命令保存工程内容。");
    }
    internal static Map RegistrationEntry(string path,string instanceId,string projectId){
        string root=Normalize(path);
        return D.Obj("root",root,"instanceId",instanceId,"projectId",projectId,"rootIdentity",RootIdentity(root,true));
    }
    // The installation entry must already exist. No public knowledge request calls registration.
    internal static void Register(string path){
        string root=Normalize(path),marker=Sidecar(root,MarkerName),lockPath=Sidecar(root,LockName);
        var entry=Entry(root,Entries(),Present(marker));
        Require(entry!=null,"The project is absent from the managed installation registration.");
        D.Require(!Present(Path.Combine(root,LegacyJournal))&&!Pending(root),"managed.recovery_required","Resolve pending transactions before registration.");
        PlainPath(Path.Combine(root,Project.ObjectFile));
        var document=Project.Decode<Part>(File.ReadAllText(Disk(Path.Combine(root,Project.ObjectFile))));
        Require(document!=null&&document.id==D.Text(entry,"projectId"),"Managed project root object differs from its registered identity.");
        if(Present(marker)){Verify(root,entry);return;}
        PlainPath(Path.GetDirectoryName(lockPath));
        Directory.CreateDirectory(Disk(Path.GetDirectoryName(lockPath)));
        PlainPath(lockPath);
        using(var handle=new FileStream(Disk(lockPath),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None)){
            D.Require(!Present(Path.Combine(root,LegacyJournal))&&!Pending(root),"managed.recovery_required","Resolve pending transactions before registration.");
            if(Present(marker)){Require(D.Json(Read(marker))==D.Json(Marker(entry)),"Registration marker changed.");return;}
            string temp=marker+"."+Guid.NewGuid().ToString("N");
            try{
                using(var file=new FileStream(Disk(temp),FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                    byte[] bytes=Encoding.UTF8.GetBytes(D.Json(Marker(entry)));
                    file.Write(bytes,0,bytes.Length);file.Flush(true);
                }
                File.Move(Disk(temp),Disk(marker));
            }finally{if(File.Exists(Disk(temp)))File.Delete(Disk(temp));}
        }
    }
    internal static void RequireUnmanagedDestination(string path){
        string full=Normalize(Project.NormalOutputPath(path));
        PlainPath(full);
        var entries=Entries();
        for(string dir=Path.GetDirectoryName(full);!String.IsNullOrEmpty(dir);dir=Path.GetDirectoryName(dir)){
            bool marker=Present(Sidecar(dir,MarkerName));
            if(marker||Present(Sidecar(dir,JournalName))||entries.Any(x=>Equal(dir,D.Text(x,"root"))))
                throw new KnowledgeError("managed.write_required","Managed files cannot be written by a legacy output command.");
            if(Present(Path.Combine(dir,Project.ObjectFile))||Present(Path.Combine(dir,LegacyJournal)))
                throw new KnowledgeError("project.unmanaged_read_only","Legacy outputs must be outside every formal project.");
        }
        D.Require(!Project.Reserved(Path.GetFileName(full)),"project.write_required",
            "Legacy output commands cannot create or replace formal metadata.");
        if(!Present(full))return;
        using(var file=CreateFile(Disk(full),0,7,IntPtr.Zero,3,0,IntPtr.Zero)){
            FileIdentity info;
            D.Require(!file.IsInvalid&&GetFileInformationByHandle(file,out info)&&info.links==1&&
                (info.attributes&((uint)FileAttributes.Device|(uint)FileAttributes.ReparsePoint|(uint)FileAttributes.Directory))==0,
                "project.output_not_admitted","The existing output must be an ordinary file without aliases.");
        }
    }
    public void Dispose(){
        if(--depth!=0)return;
        held.Remove(root);handle.Dispose();
    }

    [StructLayout(LayoutKind.Sequential)]
    struct FileIdentity {
        public uint attributes,createdLow,createdHigh,accessedLow,accessedHigh,writtenLow,writtenHigh,
            volume,sizeHigh,sizeLow,links,indexHigh,indexLow;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct WideFileIdentity {
        public ulong volume,low,high;
    }
    [DllImport("kernel32.dll",SetLastError=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    static extern bool GetFileInformationByHandleEx(SafeFileHandle file,int informationClass,out WideFileIdentity info,int size);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern SafeFileHandle CreateFile(string name,uint access,uint share,IntPtr attributes,uint disposition,uint flags,IntPtr template);
    [DllImport("kernel32.dll",SetLastError=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    static extern bool GetFileInformationByHandle(SafeFileHandle file,out FileIdentity info);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern uint GetFinalPathNameByHandle(SafeFileHandle file,StringBuilder path,uint capacity,uint flags);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode)]
    static extern uint GetDriveType(string root);
    static string RootIdentity(string root,bool strict){
        if(strict)PlainPath(root);
        using(var handle=CreateFile(Disk(root),0,7,IntPtr.Zero,3,0x02000000,IntPtr.Zero)){
            FileIdentity info;
            if(handle.IsInvalid||!GetFileInformationByHandle(handle,out info)){
                Require(!strict,"The physical identity of the project root could not be established.");return "";
            }
            if(strict){
                var final=new StringBuilder(32768);
                uint size=GetFinalPathNameByHandle(handle,final,(uint)final.Capacity,0);
                string value=final.ToString();
                Require(size>0&&size<final.Capacity&&value.StartsWith(@"\\?\",StringComparison.Ordinal)&&
                    Equal(value.Substring(4),root)&&GetDriveType(Path.GetPathRoot(root))==3,
                    "Managed projects require a canonical root on a local fixed volume.");
                Require(info.indexHigh!=0||info.indexLow!=0,"The project volume does not expose a stable directory identity.");
            }
            return D.Id(Version,(long)info.volume,(long)info.indexHigh,(long)info.indexLow);
        }
    }
}
}
