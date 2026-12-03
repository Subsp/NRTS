using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Collections.Generic;
using LayerDesk;

// Run only in a private test desktop, with no pre-existing PowerPoint instance.
public static class OfficeOwnershipProbe {
    static void Assert(bool value,string message){if(!value)throw new IOException(message);}
    static int[] OfficePids(){
        using(var current=Process.GetCurrentProcess()){
            return Process.GetProcessesByName("POWERPNT").Where(p=>p.SessionId==current.SessionId).Select(p=>{using(p)return p.Id;}).OrderBy(p=>p).ToArray();
        }
    }
    static void Release(object o){if(o!=null)Marshal.ReleaseComObject(o);}
    static void Event(List<object> events,string state){events.Add(new {phase=state,pids=OfficePids()});}
    [STAThread] public static int Main(string[] args){
        string fixture=args[0],work=args[1],report=Path.Combine(work,"ownership.json");
        var events=new List<object>();dynamic app=null,decks=null,unsaved=null;
        try{
            Event(events,"entry");
            if(OfficePids().Length!=0||Type.GetTypeFromProgID("PowerPoint.Application")==null){
                File.WriteAllText(report,Project.Json(new{status="skipped",reason="PowerPoint is active in the current session or is unavailable",events=events}));return 77;
            }
            SlideExport.WritePdf(fixture,Path.Combine(work,"single.pdf"));
            for(int i=0;i<60&&OfficePids().Length!=0;i++)Thread.Sleep(100);
            Event(events,"after single conversion");Assert(OfficePids().Length==0,"PowerPoint remained after releasing all conversion references.");
            app=Activator.CreateInstance(Type.GetTypeFromProgID("PowerPoint.Application"));
            decks=app.Presentations;unsaved=decks.Add(0);unsaved.Saved=0;
            string name=unsaved.Name;int count=decks.Count;var owned=OfficePids();Event(events,"synthetic unsaved presentation open");
            SlideExport.WritePdf(fixture,Path.Combine(work,"shared.pdf"));
            Assert(owned.SequenceEqual(OfficePids())&&decks.Count==count&&unsaved.Name==name&&unsaved.Saved==0,"Shared unsaved state changed");
            Event(events,"shared conversion finished");
            string signal=Path.Combine(work,"cancel.open");
            Environment.SetEnvironmentVariable("NRTS_TEST_OFFICE_BARRIER",signal);
            using(var cancel=new CancellationTokenSource()){
                var watcher=new Thread(()=>{for(int i=0;i<400&&!File.Exists(signal);i++)Thread.Sleep(25);cancel.Cancel();});
                watcher.Start();bool stopped=false;
                try{SourceDocument.SlidePdf(File.ReadAllBytes(fixture),cancel.Token);}catch(OperationCanceledException){stopped=true;}
                watcher.Join();Assert(File.Exists(signal)&&stopped,"Original viewer cancellation failed");
            }
            Assert(decks.Count==count&&unsaved.Name==name&&unsaved.Saved==0&&owned.SequenceEqual(OfficePids()),"Shared presentation changed on cancellation");
            Event(events,"viewer cancel token after owned deck opened");
            string barrier=Path.Combine(work,"deadline.open");Environment.SetEnvironmentVariable("NRTS_TEST_OFFICE_BARRIER",barrier);
            var start=new ProcessStartInfo(SourceDocument.PythonRuntime(),"-B "+TopologyTask.Quote(Path.Combine(work,"timeout_case.py"))+" "+TopologyTask.Quote(fixture)){
                WorkingDirectory=work,UseShellExecute=false,CreateNoWindow=true};
            using(var child=Process.Start(start)){Assert(child.WaitForExit(20000)&&child.ExitCode==0,"Python deadline did not trigger expected timeout");}
            Assert(File.Exists(barrier)&&decks.Count==count&&unsaved.Name==name&&unsaved.Saved==0&&owned.SequenceEqual(OfficePids()),"Timeout failed to preserve unsaved state");
            Event(events,"render deadline elapsed with owned deck open");
            Environment.SetEnvironmentVariable("NRTS_TEST_OFFICE_BARRIER",null);
            string invalid=Path.Combine(work,"invalid.pptx");File.WriteAllText(invalid,"not a presentation");
            bool refused=false;try{SlideExport.WritePdf(invalid,Path.Combine(work,"invalid.pdf"));}catch(IOException){refused=true;}
            Assert(refused&&decks.Count==count&&unsaved.Saved==0,"Error path touched unsaved document");
            Event(events,"invalid content refused");
            unsaved.Saved=-1;unsaved.Close();Release(unsaved);unsaved=null;Release(decks);decks=null;Release(app);app=null;
            for(int i=0;i<60&&OfficePids().Length!=0;i++)Thread.Sleep(100);
            Event(events,"test released its presentation");Assert(OfficePids().Length==0,"Test instance persisted");
            File.WriteAllText(report,Project.Json(new{pass=true,events=events}));return 0;
        }catch(Exception ex){File.WriteAllText(report,Project.Json(new{pass=false,error=ex.ToString(),events=events}));return 1;}
        finally{
            if(unsaved!=null){try{unsaved.Saved=-1;unsaved.Close();}finally{Release(unsaved);}}
            Release(decks);Release(app);
        }
    }
}
