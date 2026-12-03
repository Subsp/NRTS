using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using LayerDesk;

internal static class WindowRaceProbe {
    static string folder,exe;static int runs;static readonly List<string> errors=new List<string>();
    const BindingFlags Private=BindingFlags.NonPublic|BindingFlags.Instance;
    static object Field(object o,string key){return o.GetType().GetField(key,Private).GetValue(o);}
    static void Check(bool ok,string message){if(!ok)throw new Exception(message);}
    static void Pump(Func<bool> ready){
        var clock=Stopwatch.StartNew();while(!ready()&&clock.ElapsedMilliseconds<7000){Application.DoEvents();Thread.Sleep(3);}
        Check(ready(),"timed out waiting for fixture signal");
    }
    static string FileAt(string kind){return Path.Combine(folder,kind);}
    static bool Alive(int pid){try{using(var p=Process.GetProcessById(pid))return !p.HasExited;}catch(ArgumentException){return false;}}
    static int Helper(string[] args){
        folder=Environment.GetEnvironmentVariable("NRTS_TEST_SESSION");var path=FileAt("beat");
        if(args[0]=="--beat"){
            File.WriteAllText(FileAt("worker"),Process.GetCurrentProcess().Id.ToString());
            for(int i=0;i<300;i++){File.AppendAllText(path,".");Thread.Sleep(40);}return 0;
        }
        string mode=Environment.GetEnvironmentVariable("NRTS_TEST_MODE");
        if(mode=="malformed"){
            File.WriteAllText(FileAt("helper"),Process.GetCurrentProcess().Id.ToString());
            using(var worker=Process.Start(new ProcessStartInfo(exe,"--beat"){UseShellExecute=false,CreateNoWindow=true})){
                for(int i=0;i<120&&!File.Exists(path);i++)Thread.Sleep(20);
                Console.WriteLine("broken progress event!");Console.Out.Flush();Thread.Sleep(15000);
            }return 1;
        }
        File.WriteAllText(FileAt("ready"),"");
        var timer=Stopwatch.StartNew();while(!File.Exists(FileAt("go"))&&timer.ElapsedMilliseconds<10000)Thread.Sleep(4);
        if(mode=="error"){Console.Error.WriteLine("fixture failure");return 7;}
        if(mode.StartsWith("stage-")){
            string stage=mode.Substring(6);
            var progress=new LayerProgress{stage=stage=="missing"?"complete":stage,text="各阶段共用说明",done=1,total=1,
                errorCode=stage=="failed"?"layer.failed":null,result=stage=="missing"?null:FileAt("manifest.json")};
            var writer=new StreamWriter(Console.OpenStandardOutput(),new System.Text.UTF8Encoding(false)){AutoFlush=true};
            writer.WriteLine(Project.Json(progress).Replace("\r","").Replace("\n",""));return 0;
        }
        Console.WriteLine(Project.Json(new LayerProgress{text="done",done=1,total=1,result=FileAt("manifest.json")}).Replace("\r","").Replace("\n",""));return 0;
    }
    static LayerDraftWindow Draft(Project p){return new LayerDraftWindow(p,p.RootId,(path,refdoc)=>{},()=>{},(d,rows,focus)=>{});}
    static void StartCase(string root,string mode,Project project){
        folder=Path.Combine(root,"session"+(++runs));Directory.CreateDirectory(folder);
        Environment.SetEnvironmentVariable("NRTS_TEST_SESSION",folder);Environment.SetEnvironmentVariable("NRTS_TEST_MODE",mode);
        File.WriteAllText(FileAt("manifest.json"),Project.Json(new LayerManifest{scope=project.RootId,skipped=new string[0],errors=new string[0],dimensions=new List<LayerDimension>()}));
    }
    static void ProgressProtocol(string root,Project project){
        foreach(string kind in new[]{"complete","reuse","partial","failed","missing"}){
            StartCase(root,"stage-"+kind,project);
            if(kind=="failed")File.WriteAllText(FileAt("manifest.json"),Project.Json(new LayerManifest{scope=project.RootId,failed=true,
                skipped=new string[0],errors=new[]{"fixture failure detail"},dimensions=new List<LayerDimension>()}));
            using(var draft=Draft(project)){
                draft.Show();draft.Generate();Pump(()=>File.Exists(FileAt("ready")));File.WriteAllText(FileAt("go"),"");Pump(()=>!(bool)Field(draft,"busy"));
                string status=((Label)Field(draft,"status")).Text,activity=((TextBox)Field(draft,"activity")).Text;
                bool opened=Field(draft,"manifest")!=null;
                Check(opened==(kind!="missing"),kind+" result presence");
                if(kind=="missing")Check(status.Contains("未完成")&&activity.Contains("没有返回"),"missing result marked as complete");
                else if(kind=="partial")Check(status.Contains("部分草稿"),"partial result marked as complete");
                else if(kind=="failed")Check(status.Contains("未完成")&&status.Contains("layer.failed")&&activity.Contains("fixture failure detail"),"failure details were lost");
                else Check(status.Contains("各阶段共用说明"),kind+" success text lost: "+status);
            }
        }
    }
    static void GenerateRace(string root,Project p,string mode,bool closeParent,bool cancel){
        StartCase(root,mode,p);
        using(var owner=new WorkbenchForm()){
            owner.Show();var draft=Draft(p);owner.ShowPage("draft",draft);draft.Generate();
            Pump(()=>File.Exists(FileAt("ready")));var target=closeParent?owner:(WorkbenchForm)draft;
            FormClosingEventHandler veto=(s,e)=>e.Cancel=true;if(cancel)target.FormClosing+=veto;
            File.WriteAllText(FileAt("go"),"");target.Close();
            if(cancel){
                Pump(()=>!(bool)Field(draft,"busy"));Check(!draft.IsDisposed&&!(bool)Field(draft,"stopping"),"cancelled close poisoned generation");
                var label=(Label)Field(draft,"status");Check(mode=="error"?label.Text.Contains("未完成"):label.Text.Contains("done"),"completion after cancelled close");
                target.FormClosing-=veto;target.Close();
            }
            Pump(()=>draft.IsDisposed&&!(bool)Field(draft,"busy"));
            if(closeParent)Check(owner.IsDisposed,"owner remained open");else owner.Close();
        }
    }
    static void Malformed(string root,Project p){
        StartCase(root,"malformed",p);
        using(var d=Draft(p)){
            d.Show();d.Generate();Pump(()=>File.Exists(FileAt("beat"))&&!(bool)Field(d,"busy"));
            int pid=Int32.Parse(File.ReadAllText(FileAt("worker")));int helper=Int32.Parse(File.ReadAllText(FileAt("helper")));Pump(()=>!Alive(pid)&&!Alive(helper));
            string before=File.ReadAllText(FileAt("beat"));Thread.Sleep(130);
            Check(before==File.ReadAllText(FileAt("beat"))&&((Label)Field(d,"status")).Text.Contains("未完成"),"helper survived invalid progress");
            d.Close();
        }
    }
    static void Reviews(string root,Project project){
        var row=new RefinementRow{kind="sketch",key="R",scope=project.RootId,dimension="示意图",left="A",right="B",name="流程概览",direction="单向",
            evidence=new List<RefinementProof>{new RefinementProof{owner=project.RootId,doc="input.txt",location="第1-1行",text="A B",sha256=new string('a',64),start=1,end=1}}};
        var plan=new RefinementPlan{refinementVersion=1,layerVersion=1,scope=project.RootId,dimension="示意图",definition=project.Registry.dimensions["示意图"],
            selectionRows=new List<RefinementRow>{row}};
        string file=Path.Combine(root,"decision.json");
        using(var main=new WorkbenchForm()){
            main.Show();var draft=Draft(project);main.ShowPage("draft",draft);
            Check(!SemanticReview.Confirm(draft,project,plan,new[]{row.key},file,(path,refdoc)=>{}),"unexpected approval");
            var child=Application.OpenForms.Cast<Form>().Single(f=>f.Text=="人工复核 · "+row.name);
            FormClosingEventHandler veto=(s,e)=>e.Cancel=true;main.FormClosing+=veto;main.Close();Application.DoEvents();
            Check(!child.IsDisposed&&!draft.IsDisposed&&!main.IsDisposed,"owner cancellation orphaned live review");
            main.FormClosing-=veto;child.FormClosing+=veto;main.Close();Application.DoEvents();
            Check(main.IsDisposed&&draft.IsDisposed&&child.IsDisposed&&!File.Exists(file),"orphaned independent review or spurious decision");
        }
        for(int i=0;i<12;i++)using(var owner=new WorkbenchForm()){
            owner.Show();var page=Draft(project);owner.ShowPage("check",page);
            var manifest=Path.Combine(root,"check-manifest.json");string candidate=Path.Combine(root,"待语义复核.json");
            File.WriteAllText(candidate,Project.Json(plan));File.WriteAllText(manifest,Project.Json(new LayerManifest{scope=project.RootId,errors=new string[0],skipped=new string[0],
                dimensions=new List<LayerDimension>{new LayerDimension{id="示意图",name="示意图",path=candidate}}}));
            page.LoadManifest(manifest);typeof(LayerDraftWindow).GetMethod("ExcludeConflicts",Private).Invoke(page,null);
            if(i%2==0)owner.Close();else page.Close();
            for(int n=0;n<5;n++){Application.DoEvents();Thread.Sleep(4);}Check(page.IsDisposed,"closed review remained live");
        }
        using(var parameter=new ParameterDialog(project,project.RootId,Path.Combine(project.Root,"input.txt"))){
            parameter.Show();FormClosingEventHandler veto=(s,e)=>e.Cancel=true;parameter.FormClosing+=veto;parameter.Close();
            Check(!((CancellationTokenSource)Field(parameter,"cancel")).IsCancellationRequested,"cancelled close cancelled parameter job");
            parameter.FormClosing-=veto;parameter.Close();Check(((CancellationTokenSource)Field(parameter,"cancel")).IsCancellationRequested,"parameter job not cancelled");
        }
    }
    [STAThread] static int Main(string[] args){
        exe=Assembly.GetExecutingAssembly().Location;
        if(args[0]=="--beat"||args[0].EndsWith(".py"))return Helper(args);
        try{
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);Application.ThreadException+=(s,e)=>errors.Add(e.Exception.ToString());
            string work=args[0];var project=new Project(work);string tmp=Path.GetDirectoryName(work);
            Environment.SetEnvironmentVariable("TOPOLOGY_CODEX",exe);Environment.SetEnvironmentVariable("LAYERDESK_PYTHON",exe);
            for(int i=0;i<12;i++)GenerateRace(tmp,project,i%2==0?"done":"error",i%4>=2,i>=4&&i<8);
            ProgressProtocol(tmp,project);Malformed(tmp,project);Reviews(tmp,project);
            Check(errors.Count==0,String.Join("\n",errors));File.WriteAllText(args[1],Project.Json(new{progressProtocols=5,generationCloseRaces=12,validationCloseRaces=12,
                malformedProgress="helper and heartbeat child exited",parentClose="nested review disposed",cancelledClose="generation and parameter reader stayed usable",unhandledUiErrors=errors.Count}));return 0;
        }catch(Exception e){File.WriteAllText(args[1],e.ToString());return 1;}
    }
}
