using System;
using System.Collections;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using LayerDesk;

internal static class InteractionProbe {
    const BindingFlags Any=BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic;
    [DllImport("user32.dll")]static extern IntPtr SendMessageW(IntPtr hwnd,uint message,IntPtr keys,IntPtr coordinates);
    static object F(object o,string name){return o.GetType().GetField(name,Any).GetValue(o);}
    static object Invoke(object o,string name,params object[] args){return o.GetType().GetMethod(name,Any).Invoke(o,args);}
    static string output;
    static readonly Dictionary<string,List<double>> dragTimes=new Dictionary<string,List<double>>();
    static void TimeStage(string phase,Stopwatch watch){if(!dragTimes.ContainsKey(phase))dragTimes.Add(phase,new List<double>());dragTimes[phase].Add(watch.Elapsed.TotalMilliseconds);watch.Restart();}
    static void Record(object result){File.AppendAllText(output,new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(result)+Environment.NewLine,Encoding.UTF8);}
    static void Check(bool ok,string message){if(!ok)throw new InvalidDataException(message);}
    static void Measure(string operation,int n,Action<int> act){
        var values=new List<double>();
        for(int i=0;i<n;i++){var clock=Stopwatch.StartNew();act(i);values.Add(clock.Elapsed.TotalMilliseconds);}
        values.Sort();Record(new{operation,n,p50_ms=values[(n-1)/2],p95_ms=values[(int)Math.Ceiling(n*.95)-1],max_ms=values[n-1]});
    }
    static void WaitUi(Func<bool> done){
        var clock=Stopwatch.StartNew();while(!done()){Application.DoEvents();Thread.Sleep(1);Check(clock.ElapsedMilliseconds<15000,"界面等待超时");}
    }
    static void Mouse(TopologyCanvas c,uint msg,int keys,int x,int y){
        SendMessageW(c.Handle,msg,(IntPtr)keys,(IntPtr)((x&65535)|((y&65535)<<16)));
    }
    static void Drag(TopologyCanvas c,int i){
        var watch=Stopwatch.StartNew();var boxes=((IEnumerable)F(c,"visible")).Cast<object>().ToList();var origin=(PointF)F(c,"origin");
        object chosen=null;Point point=Point.Empty;
        foreach(var b in boxes){
            if((string)F(b,"Id")==c.Scope)continue;
            var rect=(RectangleF)F(b,"R");
            foreach(var along in new[]{.25f,.5f,.7f}){
                point=Point.Round(new PointF(origin.X+(rect.X+rect.Width*along)*c.Zoom,origin.Y+(rect.Y+8)*c.Zoom));
                if(!c.ClientRectangle.Contains(point)||point.X<35||point.X>c.ClientSize.Width-35)continue;
                var world=(PointF)Invoke(c,"World",point);
                if(boxes.LastOrDefault(other=>((RectangleF)F(other,"R")).Contains(world))!=b||Invoke(c,"HitPin",world)!=null||Invoke(c,"HitEdge",world)!=null)continue;
                chosen=b;break;
            }
            if(chosen!=null)break;
        }
        Check(chosen!=null,"没找到视区内可拖动的对象标题");
        int sign=i%2==0?1:-1,delta=sign*24;
        TimeStage("find visible title",watch);Mouse(c,0x201,1,point.X,point.Y);TimeStage("mouse down",watch);
        Check((string)F(c,"dragging")==(string)F(chosen,"Id"),"鼠标未命中对象标题");
        Mouse(c,0x200,1,point.X+delta/2,point.Y+sign*4);c.Update();
        Mouse(c,0x200,1,point.X+delta,point.Y+sign*8);c.Update();
        TimeStage("mouse move x2",watch);Mouse(c,0x202,0,point.X+delta,point.Y+sign*8);TimeStage("mouse up/save",watch);c.Update();TimeStage("reroute/redraw",watch);Application.DoEvents();TimeStage("drain messages",watch);
        Check((string)F(c,"dragging")==null,"拖动未结束");
    }
    sealed class HeldContext:SynchronizationContext {
        public readonly BlockingCollection<Action> queue=new BlockingCollection<Action>();
        public override void Post(SendOrPostCallback d,object state){queue.Add(()=>d(state));}
    }
    static Action CaptureRefresh(MainForm form){
        var saved=SynchronizationContext.Current;var held=new HeldContext();
        try{
            SynchronizationContext.SetSynchronizationContext(held);Invoke(form,"RefreshProofStatus",F(form,"model"));
            Action release;Check(held.queue.TryTake(out release,10000),"后台证据复核未送达完成回调");return release;
        }finally{SynchronizationContext.SetSynchronizationContext(saved);}
    }
    [STAThread]static int Main(string[] args){
        output=args[1];Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        int result=1;EventHandler start=null;start=(s,e)=>{
            Application.Idle-=start;
            try{result=Run(args);}finally{Application.ExitThread();}
        };
        Application.Idle+=start;Application.Run();return result;
    }
    static int Run(string[] args){
        try{
            var root=args[0];var model=new Project(root);var id=model.Children(model.RootId).First();
            using(var form=new MainForm(root)){
                form.Show();form.Update();Application.DoEvents();
                var c=(TopologyCanvas)F(form,"canvas");Invoke(form,"Navigate",id,null,true);c.Fit();c.Update();
                var layout=Path.Combine(root,Project.LayoutFile);string before=File.ReadAllText(layout);
                Measure("mouse-drag/two-moves-and-layout-save",20,i=>Drag(c,i));
                foreach(var kv in dragTimes){var v=kv.Value.OrderBy(x=>x).ToList();Record(new{stage=kv.Key,p50_ms=v[9],p95_ms=v[18]});}
                Check(before!=File.ReadAllText(layout),"拖动后持久化位置未更新");
                Measure("manual-name/checked-source",20,i=>{
                    var refs=GraphNames.CheckManual(model,model.RootId,Project.Electric,"NX1");
                    Check(refs.Count==1&&refs[0].file=="说明.txt","未实际核对命名引文");
                });
                using(var reader=new OriginalReader(Path.Combine(root,"cases.pdf"),null)){
                    reader.Show();reader.Update();Application.DoEvents();var number=(NumericUpDown)F(reader,"number");var picture=(PictureBox)F(reader,"picture");
                    WaitUi(()=>number.Maximum>=2&&picture.Image!=null);
                    Measure("open-original/turn-page-in-viewer",20,i=>{var old=picture.Image;number.Value=1+(i+1)%2;WaitUi(()=>picture.Image!=null&&!Object.ReferenceEquals(old,picture.Image));reader.Update();Application.DoEvents();
                        Check(picture.Image!=null&&!Object.ReferenceEquals(old,picture.Image),"原件翻页未刷新");});Record(new{phase="close reader"});reader.Close();Record(new{phase="reader closed"});
                }
                Record(new{phase="hold scope"});var oldResult=CaptureRefresh(form);Record(new{phase="navigate scope"});Invoke(form,"Navigate",model.RootId,null,true);
                Record(new{phase="release scope"});oldResult();Check(c.Scope==model.RootId,"较早范围的结果覆盖当前范围");
                Record(new{phase="hold project"});oldResult=CaptureRefresh(form);
                var second=new Project(root);Invoke(form,"Bind",second,true);
                var inspector=(Control)F(form,"info");int fills=0;
                ControlEventHandler change=(s,e)=>fills++;inspector.ControlAdded+=change;oldResult();inspector.ControlAdded-=change;
                Check(fills==0,"较早工程的结果刷新了新工程属性栏");
                Record(new{phase="hold close"});oldResult=CaptureRefresh(form);form.Close();oldResult();
                Check(form.IsDisposed,"关闭后原窗口复活");
                Record(new{test="delayed-ui-callback",scope=true,rebind=true,closed=true});
            }
            return 0;
        }catch(Exception ex){
            var cause=ex.GetBaseException();Record(new{error=cause.GetType().Name+" · "+cause.Message,stack=cause.StackTrace});return 1;
        }
    }
}
