using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Text;
using LayerDesk;

public static class LargeReaderProbe {
    public static int Main(string[] args){
        Console.OutputEncoding=new UTF8Encoding(false);
        var bytes=File.ReadAllBytes(args[2]);int pages,width,height;
        using(var bmp=PdfPages.Render(bytes,48,10000,out pages)){width=bmp.Width;height=bmp.Height;}
        if(pages!=48||Math.Max(width,height)>4096)throw new Exception("Oversized desktop raster");
        using(var cancel=new CancellationTokenSource()){
            var jobs=new List<Task<bool>>();var flags=new List<string>();
            for(int i=0;i<3;i++){
                string file=i==1?args[3]:args[2],flag=Path.Combine(args[4],"worker-"+i);
                flags.Add(flag);
                var command="-B "+TopologyTask.Quote(args[1])+" --worker "+TopologyTask.Quote(file)+" --marker "+TopologyTask.Quote(flag);
                var info=new ProcessStartInfo(args[0],command){UseShellExecute=false,CreateNoWindow=true,
                    RedirectStandardInput=true,RedirectStandardError=true,RedirectStandardOutput=true};
                jobs.Add(Task.Run(()=>{try{OwnedProcess.Run(info,new byte[0],cancel.Token,30000);return false;}catch(OperationCanceledException){return true;}}));
            }
            try{
                var ready=Stopwatch.StartNew();
                while(!flags.All(p=>File.Exists(p)&&new FileInfo(p).Length>0)&&ready.ElapsedMilliseconds<20000)Thread.Sleep(10);
                var owned=flags.Select(p=>Int32.Parse(File.ReadAllText(p))).ToArray();
                var latency=Stopwatch.StartNew();cancel.Cancel();
                if(!Task.WaitAll(jobs.ToArray(),10000)||jobs.Any(t=>!t.Result))throw new Exception("Read cancellation did not complete");
                foreach(int pid in owned){
                    try{using(var proc=Process.GetProcessById(pid)){if(!proc.WaitForExit(3000))throw new Exception("Reader still alive");}}
                    catch(ArgumentException){}
                }
                Console.WriteLine(Project.Json(new{pages=pages,width=width,height=height,cancelledWorkers=owned.Length,
                    cancelledAllMs=latency.ElapsedMilliseconds,peakWorkingSetBytes=Process.GetCurrentProcess().PeakWorkingSet64}));
            }finally{cancel.Cancel();}
        }
        return 0;
    }
}
