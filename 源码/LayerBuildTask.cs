using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading.Tasks;

namespace LayerDesk {
// Task lifetime belongs to the workbench, not to a result or source-reading window.
internal sealed class LayerBuildTask:IDisposable {
    internal readonly string Root,Scope;
    internal event Action Changed;
    internal bool Busy {get;private set;}
    internal bool Stopping {get;private set;}
    internal string Status {get;private set;}
    internal string Activity {get;private set;}
    internal string ManifestPath {get;private set;}
    internal string DirectoryPath {get;private set;}
    internal string Error {get;private set;}
    internal string NotificationError {get;private set;}
    internal int Done {get;private set;}
    internal int Total {get;private set;}
    internal TimeSpan Elapsed {get{return clock.Elapsed;}}
    readonly Stopwatch clock=new Stopwatch();
    Process process;OwnedProcess owned;bool disposed;
    internal LayerBuildTask(string root,string scope){Root=root;Scope=scope;Status="尚未生成";}
    void Notify(){
        if(disposed||Changed==null)return;
        try{Changed();NotificationError=null;}
        catch(Exception ex){NotificationError="任务仍在运行，但界面未能更新："+ex.GetBaseException().Message;}
    }
    internal async Task Run(bool update=false,string reread=null){
        if(Busy||disposed)return;
        Busy=true;Stopping=false;Error=null;ManifestPath=null;DirectoryPath=null;Done=Total=0;
        Status="正在读取当前层资料…";Activity="";clock.Restart();Notify();
        bool reportedFailure=false;
        string result=null,errorCode=null,stderr="";
        try{
            var script=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"智能体","layer_build.py");
            var args=TopologyTask.Quote(script)+" --project "+TopologyTask.Quote(Root)+" --scope "+TopologyTask.Quote(Scope);
            if(update)args+=" --update";
            if(reread!=null)args+=" --reread "+TopologyTask.Quote(reread);
            var start=new ProcessStartInfo(SourceDocument.PythonRuntime(),args){UseShellExecute=false,CreateNoWindow=true,
                RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
            start.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
            string preferred=start.EnvironmentVariables["TOPOLOGY_CODEX"];
            string cli=await Task.Run(()=>{try{return ParameterAgent.FindCli(preferred);}catch(InvalidDataException){return null;}});
            if(!Stopping&&!disposed){
                if(cli!=null)start.EnvironmentVariables["TOPOLOGY_CODEX"]=cli;
                process=Process.Start(start);owned=new OwnedProcess(process);
                var errors=process.StandardError.ReadToEndAsync();string line;
                while((line=await process.StandardOutput.ReadLineAsync())!=null){
                    if(Stopping||disposed)continue;
                    var message=Project.Decode<LayerProgress>(line);
                    Project.Check(message!=null,"生成任务返回了无法读取的进度记录。");
                    Done=message.done;Total=message.total;
                    if(!String.IsNullOrWhiteSpace(message.text))Status=message.text;
                    if(message.activity!=null)Activity=message.activity;
                    if(message.directory!=null)DirectoryPath=message.directory;
                    if(message.result!=null)result=message.result;
                    if(message.stage=="failed"||message.stage=="busy"){reportedFailure=true;errorCode=message.errorCode;}
                    Notify();
                }
                await Task.Run(()=>process.WaitForExit());stderr=await errors;
                if(!Stopping&&!disposed){
                    Project.Check(process.ExitCode==0,"生成中断（退出代码 "+process.ExitCode+"）。"+
                        (String.IsNullOrWhiteSpace(stderr)?" 最后阶段："+Status:Environment.NewLine+stderr.Trim()));
                    Project.Check(!String.IsNullOrWhiteSpace(result),reportedFailure?Status:"生成结束，但没有返回可打开的结果。");
                    ManifestPath=Path.GetFullPath(result);DirectoryPath=Path.GetDirectoryName(ManifestPath);
                    var manifest=Project.Decode<LayerManifest>(File.ReadAllText(ManifestPath));
                    Project.Check(manifest!=null&&manifest.scope==Scope,"生成结果与任务所属对象不符。");
                    if(manifest.failed||reportedFailure){
                        Error=String.Join(Environment.NewLine,manifest.errors??new string[0]);
                        if(String.IsNullOrWhiteSpace(Error))Error=Status;
                    }
                    Status=Error!=null?"生成未完成，可重试":(manifest.errors!=null&&manifest.errors.Length>0?"部分建议已就绪":"建议已显示在拓扑中");
                }
            }
        }catch(Exception ex){if(!Stopping&&!disposed){Error=ex.GetBaseException().Message;Status="生成未完成，可重试";}}
        // Only report a stopped task after the child has exited. Closing an inspector never reaches this path.
        if(owned!=null&&(Stopping||disposed||Error!=null))owned.Stop();
        if(process!=null){
            try{await Task.Run(()=>process.WaitForExit());}catch(InvalidOperationException){}
        }
        if(Stopping){Status="已停止，当前拓扑未改变";ManifestPath=null;}
        if(errorCode!=null&&Error!=null)Error+=Environment.NewLine+"记录代码："+errorCode;
        if(owned!=null){owned.Dispose();owned=null;}
        if(process!=null){process.Dispose();process=null;}
        Busy=false;clock.Stop();Notify();
    }
    internal void Stop(){
        if(!Busy)return;
        Stopping=true;Status="正在停止…";Notify();
        if(owned!=null)owned.Stop();
    }
    public void Dispose(){
        if(disposed)return;
        disposed=true;Stopping=true;if(owned!=null)owned.Stop();
        Changed=null;
    }
}
}
