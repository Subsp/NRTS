using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using LayerDesk;

internal static class WorkbenchChecks {
    const BindingFlags Flags=BindingFlags.Instance|BindingFlags.NonPublic|BindingFlags.Public;
    [DllImport("user32.dll")]static extern int GetGuiResources(IntPtr handle,int type);
    static object Call(object o,string n,params object[] args){return o.GetType().GetMethod(n,Flags).Invoke(o,args);}
    static object Field(object o,string n){return o.GetType().GetField(n,Flags).GetValue(o);}
    static string log;
    static void Record(object value){File.AppendAllText(log,new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(value)+Environment.NewLine);}
    static void Check(bool ok,string detail){if(!ok)throw new Exception(detail);}
    static void Measure(string name,int count,Action<int> action){
        var times=new List<double>();var watch=new Stopwatch();
        for(int i=0;i<count;i++){watch.Restart();action(i);Application.DoEvents();times.Add(watch.Elapsed.TotalMilliseconds);}
        times.Sort();Record(new{operation=name,n=count,p50_ms=times[(count-1)/2],p95_ms=times[(int)Math.Ceiling(count*.95)-1],max_ms=times.Last()});
    }
    static IEnumerable<Control> AllControls(Control parent){
        foreach(Control child in parent.Controls){yield return child;foreach(var item in AllControls(child))yield return item;}
    }
    static void ShowOriginal(string document){
        using(var reader=new OriginalReader(document,null)){
            reader.Show();var clock=Stopwatch.StartNew();
            while(!AllControls(reader).OfType<RichTextBox>().Any(t=>t.Text.Contains("3.3 V."))&&clock.ElapsedMilliseconds<5000){
                Application.DoEvents();Thread.Sleep(2);
            }
            Check(AllControls(reader).OfType<RichTextBox>().Any(t=>t.Text.Contains("3.3 V.")),"reader did not display text");reader.Close();
        }
    }
    static void Resources(string stage){using(var p=Process.GetCurrentProcess())Record(new{stage=stage,gdi=GetGuiResources(p.Handle,0),user=GetGuiResources(p.Handle,1),privateBytes=p.PrivateMemorySize64,peakWorkingSet=p.PeakWorkingSet64});}
    [STAThread] static int Main(string[] args){
        log=args[1];try{
            var root=args[0];Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
            if(args.Length>2&&args[2]=="core"){Core(root);return 0;}
            var fixture=new Project(root);int size=fixture.Items.Count;
            var module=fixture.Items.Values.First(it=>it.Parent==fixture.RootId);
            var id=module.Part.id;string document=Path.Combine(root,"说明.txt");
            MainForm form=null;Measure("open",1,i=>{form=new MainForm(root);form.Show();form.Update();});
            using(form){
                var canvas=(TopologyCanvas)Field(form,"canvas");var view=fixture.Children(id);
                var timer=new System.Windows.Forms.Timer{Interval=16};var clock=Stopwatch.StartNew();double last=0,gap=0;
                timer.Tick+=(s,e)=>{double now=clock.Elapsed.TotalMilliseconds;gap=Math.Max(gap,now-last);last=now;};timer.Start();
                Measure("project-rescan",5,i=>{new Project(root);});
                Measure("enter-view",5,i=>{Call(form,"Navigate",i%2==0?id:fixture.RootId,null,true);canvas.Update();});
                Measure("zoom",10,i=>{canvas.ScaleBy(i%2==0?1.05f:1/1.05f,new Point(200,100));canvas.Update();});
                var selection=new Action<int>(i=>{Call(form,"SetSelection",view[i%view.Count],null,false,null);});
                if(size<=50)Resources("before-select");Measure("select",size<=50?1000:12,selection);
                if(size<=50){
                    ShowOriginal(document);using(var warm=new RefinementDialog(fixture,id,Project.Electric,(p,c)=>{})){warm.Show();warm.Update();warm.Close();}
                    GC.Collect();GC.WaitForPendingFinalizers();GC.Collect();Resources("before-windows");
                    Measure("open-original",100,i=>ShowOriginal(document));
                    Measure("open-review",100,i=>{using(var w=new RefinementDialog(fixture,id,Project.Electric,(p,c)=>{})){w.Show();w.Update();w.Close();}});
                    GC.Collect();GC.WaitForPendingFinalizers();GC.Collect();Resources("after-GC");
                    var digests=Directory.GetFiles(root,"*.json",SearchOption.AllDirectories).ToDictionary(p=>p,p=>File.ReadAllText(p));
                    var preview=new List<RefinementRow>();
                    Call(form,"PreviewLayer",Field(form,"model"),canvas.Scope,canvas.Mode,preview,true);
                    foreach(var cmd in new[]{"NewPart","AddDocument","NewPort","EditPart","RawEditor"}){
                        bool blocked=false;try{Call(form,cmd);}catch(TargetInvocationException ex){blocked=ex.InnerException is InvalidDataException;}
                        Check(blocked,"preview permitted "+cmd);
                    }
                    Check(digests.All(p=>File.ReadAllText(p.Key)==p.Value),"preview changed model");
                    Record(new{test="024-preview",result="pass"});
                }
                timer.Stop();timer.Dispose();Resources("end");Record(new{size=size,uiHeartbeatMaxMs=gap});form.Close();
            }
            return 0;
        }catch(Exception e){Record(new{error=e.ToString()});return 1;}
    }
    static void SharedReview(string root){
        var projectDir=Project.Create(root,"Unit A");string path=Path.Combine(projectDir,"note.txt");
        File.WriteAllText(path,"Unit A 接线说明。");string hash;using(var f=File.OpenRead(path))hash=SourceDocument.Hash(f);
        var project=new Project(projectDir);var scope=project.RootId;string dim=Project.Electric;
        var evidence=new List<RefinementProof>{new RefinementProof{owner=scope,doc="note.txt",text="Unit A 接线说明。",start=1,end=1,location="第1-1行",sha256=hash}};
        var rows=new[]{"r1","r2"}.Select(k=>new RefinementRow{kind="binding",key=k,owner="@module",name="note.txt",evidence=evidence}).ToList();
        var plan=new RefinementPlan{scope=scope,refinementVersion=1,layerVersion=1,dimension=dim,definition=project.Registry.dimensions[dim],selectionRows=rows};
        string archive=Path.Combine(root,"待语义复核.json"),decision=LayerReview.StatePath(archive),manifest=Path.Combine(root,"manifest.json");
        File.WriteAllText(archive,Project.Json(plan));
        File.WriteAllText(manifest,Project.Json(new LayerManifest{scope=scope,dimensions=new List<LayerDimension>{new LayerDimension{id=dim,name=dim,path=archive}},skipped=new string[0],errors=new string[0]}));
        LayerReview.Decide(decision,new[]{"r1"},"排除","重复记录");
        var first=LayerReview.Adopt(decision,project,plan,new[]{"r2"});var again=LayerReview.Adopt(decision,project,plan,new[]{"r2"});
        Check(first[0].modelId==scope&&first[0].status=="更新"&&again[0].status=="相同","upsert result or saved target");
        using(var layer=new LayerDraftWindow(project,scope,(p,c)=>{},()=>{},(d,r,a)=>{}))
        using(var regular=new RefinementDialog(project,scope,dim,(p,c)=>{})){
            layer.LoadManifest(manifest);regular.OpenArchive(archive);
            var a=(Dictionary<string,ListViewItem>)Field(layer,"items");var b=(Dictionary<string,TreeNode>)Field(regular,"nodes");
            Check(!a.ContainsKey("r1")&&!b.ContainsKey("r1")&&a["r2"].Text.StartsWith("有历史应用记录 · ")&&b["r2"].Text.StartsWith("有历史应用记录 · "),"archive entry drift");
            ((CheckBox)Field(layer,"showExcluded")).Checked=true;((CheckBox)Field(regular,"showExcluded")).Checked=true;
            Call(regular,"MarkAll",true);
            Check(a["r1"].Text.StartsWith("暂不采用 · ")&&!b["r1"].Checked&&b["r1"].Text.StartsWith("暂不采用 · "),"select all restored excluded");
        }
        Record(new{test="023-two-entrypoints",status="pass",modelId=scope});
    }
    static void Core(string root){
        Directory.CreateDirectory(root);
        SharedReview(root);
        var pdfFile=Path.Combine(root,"cases.pdf");
        if(File.Exists(pdfFile)){
            var bytes=File.ReadAllBytes(pdfFile);var expected=Project.Decode<string[]>(File.ReadAllText(Path.Combine(root,"expected.json")));
            var actual=PdfPages.Read(bytes);Check(actual.SequenceEqual(expected),"desktop/agent text difference");
            for(int i=1;i<=actual.Length;i++){
                int count;using(var image=PdfPages.Render(bytes,i,360,out count)){
                    Check(count==actual.Length,"render count");image.Save(Path.Combine(root,"desktop-"+i+".png"),System.Drawing.Imaging.ImageFormat.Png);
                }
            }
            Record(new{test="VAL-01",pages=actual.Length,result="equal"});
        }
        var pages=new Dictionary<int,string>{{1,"NX1 supply is 3.3 V."},{2,"NX1 supply is 5.0 V."},{3,"NX1 supply is 3.3 V."}};
        var facts=pages.Select(x=>new Fact{name="电压",subject="NX1",value=x.Key==2?"5.0 V":"3.3 V",page=x.Key,quote=x.Value}).ToList();
        foreach(var rows in new[]{facts,facts.AsEnumerable().Reverse().ToList()}){
            var res=ParameterAgent.Validate(Project.Json(new Proposal{rows=rows,missing=new List<string>()}),pages);
            Check(res.rows.Count==2&&res.rows[0].citations.Count==2&&res.missing.Count==1,"parameter conflict or evidence lost");
        }
        var longDoc=new SourceDocument{FileName="long.pdf",Pages=new[]{new string('x',10020)+"NX1 = 42 V"}};
        Check(ParameterAgent.Prompt(longDoc,longDoc.Excerpts("1","NX1"),"NX1").Contains("NX1 = 42 V"),"missing selected page tail");
        var pf=Project.Create(root,"参数记录");var pfFile=Path.Combine(pf,"voltage.txt");File.WriteAllText(pfFile,String.Join(((char)12).ToString(),pages.Values));
        var src=SourceDocument.Open(pfFile);var fresh=new Project(pf);var combined=ParameterAgent.Validate(Project.Json(new Proposal{rows=facts,missing=new List<string>()}),pages);
        fresh.SaveReviewedFacts(fresh.RootId,pfFile,src,new[]{combined.rows[0]},combined.rows);
        var saved=new Project(pf).Items[fresh.RootId].Part.documentParameters["voltage.txt"];
        Check(saved.rows.Count==1&&saved.decisions.Count==1&&saved.decisions[0].alternatives.Count==2,"parameter conflict history");
        var review=Path.Combine(root,"state.json");LayerReview.Decide(review,new[]{"r"},"排除","错误对象");
        try{LayerReview.VerifySelection(review,new[]{"r"});throw new Exception("excluded row allowed");}catch(InvalidDataException){}
        LayerReview.Decide(review,new[]{"r"},"恢复","复查");LayerReview.VerifySelection(review,new[]{"r"});
        Check(LayerReview.Read(review).history.Count==2,"review history");
        var records=new List<Dictionary<string,object>>();var proof=new RefinementProof{owner="o",doc="d.txt",sha256="old",text="original"};
        var sketch=new RefinementRow{key="s",scope="o",dimension="示意图",kind="sketch",name="流程",left="A",right="B",evidence=new List<RefinementProof>{proof}};
        Check(Project.UpsertSketch(records,sketch),"sketch add");proof.sha256="new";
        Check(Project.UpsertSketch(records,sketch)&&!Project.UpsertSketch(records,sketch)&&records[0].ContainsKey("evidenceHistory"),"sketch revision");
        bool resolved;var start=new PointF(5,5);var end=new PointF(55,35);
        OrthogonalRouter.FindChecked(start,true,end,false,new[]{new RectangleF(-25,-25,75,75)},new List<PointF[]>(),out resolved);
        Check(!resolved,"unresolved wire presented as clear");
        string system=Environment.GetFolderPath(Environment.SpecialFolder.System);
        var psi=new ProcessStartInfo(Path.Combine(system,"ping.exe"),"127.0.0.1 -n 12"){CreateNoWindow=true,UseShellExecute=false,RedirectStandardError=true,RedirectStandardInput=true,RedirectStandardOutput=true};
        var clock=Stopwatch.StartNew();
        try{OwnedProcess.Run(psi,new byte[2*1024*1024],CancellationToken.None,600);throw new Exception("blocked writer escaped deadline");}catch(TimeoutException){}
        Check(clock.ElapsedMilliseconds<5000,"process deadline");
        Record(new{checks="023,025,032,033,034,VAL-06",blockedStdinMs=clock.ElapsedMilliseconds,pass=true});
    }
}
