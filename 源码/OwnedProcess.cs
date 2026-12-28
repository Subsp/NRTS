using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Win32.SafeHandles;
namespace LayerDesk {
// A job contains only the launched helper and its children. Office automation servers
// can belong to the user and are never enumerated or terminated by process name.
internal sealed class OwnedProcess:IDisposable {
    [StructLayout(LayoutKind.Sequential)] struct BasicLimits {
        public long processTime,jobTime; public uint flags; public UIntPtr min,max;
        public uint active; public UIntPtr affinity; public uint priority,scheduling;
    }
    [StructLayout(LayoutKind.Sequential)] struct Limits {
        public BasicLimits basic; public ulong r,w,o,rb,wb,ob;
        public UIntPtr processMemory,jobMemory,peakProcess,peakJob;
    }
    [DllImport("kernel32.dll",SetLastError=true)] static extern SafeFileHandle CreateJobObject(IntPtr security,string name);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool SetInformationJobObject(SafeFileHandle job,int type,ref Limits limits,int size);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool AssignProcessToJobObject(SafeFileHandle job,IntPtr process);
    readonly SafeFileHandle job;readonly Process process;readonly bool attached;
    internal OwnedProcess(Process p){
        process=p;job=CreateJobObject(IntPtr.Zero,null);
        var limits=new Limits();limits.basic.flags=0x2000;
        if(!job.IsInvalid&&SetInformationJobObject(job,9,ref limits,Marshal.SizeOf(typeof(Limits)))){
            try{attached=AssignProcessToJobObject(job,p.Handle);}catch(InvalidOperationException){}
        }
    }
    internal void Stop(){
        if(attached){job.Dispose();return;}
        try{if(!process.HasExited)using(var stop=Process.Start(new ProcessStartInfo("taskkill.exe","/PID "+process.Id+" /T /F"){UseShellExecute=false,CreateNoWindow=true})){stop.WaitForExit(2000);}}
        catch(InvalidOperationException){}catch(System.ComponentModel.Win32Exception){}
    }
    public void Dispose(){Stop();job.Dispose();}
    internal static byte[] Run(ProcessStartInfo start,byte[] input,CancellationToken cancel,int timeout){
        cancel.ThrowIfCancellationRequested();
        using(var deadline=CancellationTokenSource.CreateLinkedTokenSource(cancel)){
            deadline.CancelAfter(timeout);
            using(var p=Process.Start(start))using(var owned=new OwnedProcess(p))
            using(var registration=deadline.Token.Register(owned.Stop))using(var output=new MemoryStream()){
                try{
                    var stdout=p.StandardOutput.BaseStream.CopyToAsync(output);var stderr=p.StandardError.ReadToEndAsync();
                    Task stdin=Task.FromResult(0);
                    if(input!=null)stdin=Task.Run(async()=>{using(var pipe=p.StandardInput.BaseStream)await pipe.WriteAsync(input,0,input.Length).ConfigureAwait(false);});
                    var exit=Task.Run(()=>p.WaitForExit());
                    Task.WhenAll(stdout,stderr,stdin,exit).Wait(deadline.Token);
                    if(p.ExitCode!=0)throw new IOException("辅助程序退出 "+p.ExitCode+" · "+stderr.Result.Trim().Substring(0,Math.Min(600,stderr.Result.Trim().Length)));
                    return output.ToArray();
                }catch(Exception){
                    cancel.ThrowIfCancellationRequested();
                    if(deadline.IsCancellationRequested)throw new TimeoutException("任务超过 "+timeout/1000+" 秒，已取消。");
                    throw;
                }
            }
        }
    }
}
}
