using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using LayerDesk;

internal static class CopyWindowProbe {
    const BindingFlags Private=BindingFlags.Instance|BindingFlags.NonPublic;
    static string output,source;
    static int serial;
    static void Log(object o){
        File.AppendAllText(Path.Combine(output,"窗口验证.jsonl"),new JavaScriptSerializer().Serialize(o)+Environment.NewLine);
    }
    static void Check(bool ok,string msg){if(!ok)throw new InvalidOperationException(msg);}
    static void Pump(){Application.DoEvents();Application.DoEvents();}
    static void Wait(Func<bool> ready,Func<string> detail=null){
        var time=Stopwatch.StartNew();while(!ready()&&time.ElapsedMilliseconds<5000){Pump();Thread.Sleep(5);}
        Check(ready(),"timed out waiting for window"+(detail==null?"":": "+detail()));
    }
    static IEnumerable<Control> Tree(Control c){
        foreach(Control child in c.Controls){yield return child;foreach(var nested in Tree(child))yield return nested;}
    }
    static Button ButtonNamed(Control c,string text){return Tree(c).OfType<Button>().Single(x=>x.Text==text);}
    static void Call(object o,string name,params object[] args){o.GetType().GetMethod(name,Private).Invoke(o,args);}
    static void Key(Form f,Keys key){
        var ctl=f.ActiveControl??f;bool used=(bool)typeof(Control).GetMethod("ProcessDialogKey",Private).Invoke(ctl,new object[]{key});
        Check(used,"key not handled: "+key);Pump();
    }
    static void Click(Button b){
        var center=new IntPtr(((b.Height/2)<<16)|(b.Width/2));
        WorkbenchForm.SendMessage(b.Handle,0x201,new IntPtr(1),center);
        WorkbenchForm.SendMessage(b.Handle,0x202,IntPtr.Zero,center);Pump();
    }
    static WorkbenchForm Find(string title){Pump();return Application.OpenForms.Cast<Form>().OfType<WorkbenchForm>().Single(f=>f.Text==title);}
    static void KeysAndClicks(MainForm main){
        for(int rename=0;rename<2;rename++){
            foreach(string action in new[]{"enter","escape","cancel","confirm"}){
                int calls=0;string title="删除连线检查"+(++serial);
                WorkbenchNotice.Confirm(main,"删除当前选中的连线？",title,"删除连线",()=>calls++);
                var f=Find(title);var safe=ButtonNamed(f,"取消");var yes=ButtonNamed(f,"删除连线");
                Check(f.AcceptButton==safe&&f.CancelButton==safe&&f.ActiveControl==safe,"destructive default or focus");
                if(rename==1){yes.Text="执行选定操作";safe.Text="返回工程";}
                if(action=="enter"||action=="escape")Key(f,action=="enter"?Keys.Enter:Keys.Escape);else Click(action=="cancel"?safe:yes);
                Check(f.IsDisposed&&calls==(action=="confirm"?1:0),"confirm/"+action+" calls="+calls);Log(new{test="confirm",action,rename,calls});
            }
            foreach(string action in new[]{"enter","escape","click"}){
                string title="普通提示"+(++serial);WorkbenchNotice.Show(main,"文件可供查阅。",title);
                var f=Find(title);var safe=(Button)f.AcceptButton;if(rename==1)safe.Text="返回";
                if(action=="click")Click(safe);else Key(f,action=="enter"?Keys.Enter:Keys.Escape);
                Check(f.IsDisposed,"notice/"+action);Log(new{test="notice",action,rename});
            }
            foreach(bool edit in new[]{false,true})foreach(string action in new[]{"enter","escape","click"}){
                int writes=0;string title="文本窗口"+(++serial);Action<string> write=edit?(Action<string>)(t=>writes++):null;
                Call(main,"TextDialog",title,"段落一\n段落二",edit,write);
                var f=Find(title);var primary=(Button)f.AcceptButton;var cancel=(Button)f.CancelButton;
                Check((primary==cancel)==!edit,"close only/role");
                if(rename==1){primary.Text="完成操作";if(primary!=cancel)cancel.Text="返回";}
                if(action=="click")Click(primary);else{primary.Select();Key(f,action=="enter"?Keys.Enter:Keys.Escape);}
                Check(f.IsDisposed&&writes==(edit&&action!="escape"?1:0),"text/"+edit+"/"+action);Log(new{test="text",edit,action,rename,writes});
            }
        }
    }
    static void Layout(WorkbenchForm f,string kind,int pct,params Button[] buttons){
        f.Show();Pump();if(f.MinimumSize.Width>0)f.Size=f.MinimumSize;Pump();
        float factor=pct/100f/(f.DeviceDpi/96f);
        var nativeSize=f.Size;
        var targetSize=new Size((int)Math.Ceiling(nativeSize.Width*factor),(int)Math.Ceiling(nativeSize.Height*factor));
        var screen=Screen.FromHandle(f.Handle);Panel host=null;Control surface=f;Control[] content=null;
        bool embedded=targetSize.Width>screen.WorkingArea.Width||targetSize.Height>screen.WorkingArea.Height;
        try{
        if(embedded){
            // Form.SetBoundsCore caps even a non-top-level Form. Host its actual
            // loaded controls (including the original custom caption) directly,
            // preserving dock order, padding and theme at the full logical size.
            content=f.Controls.Cast<Control>().ToArray();f.Hide();f.SuspendLayout();
            host=new Panel{Size=nativeSize,Padding=f.Padding,Font=f.Font,BackColor=f.BackColor,ForeColor=f.ForeColor,Visible=true};
            host.Controls.AddRange(content);host.CreateControl();surface=host;
        }
        if(Math.Abs(factor-1)>.02){
            var controls=Tree(surface).PrependForm(surface).ToArray();
            var fonts=controls.Select(c=>c.Font).Distinct().ToDictionary(x=>x,x=>new Font(x.FontFamily,x.Size*factor,x.Style));
            var original=controls.Select(c=>c.Font).ToArray();
            f.AutoScaleMode=AutoScaleMode.None;surface.Scale(new SizeF(factor,factor));
            for(int i=0;i<controls.Length;i++)controls[i].Font=fonts[original[i]];
        }
        if(!embedded)f.MinimumSize=targetSize;surface.Size=targetSize;
        surface.PerformLayout();Pump();
        Log(new{test="layout-size",kind,pct,nativeDpi=f.DeviceDpi,nativeWidth=nativeSize.Width,nativeHeight=nativeSize.Height,
            targetWidth=targetSize.Width,targetHeight=targetSize.Height,physicalWidth=surface.Width,physicalHeight=surface.Height,
            clientWidth=surface.ClientSize.Width,clientHeight=surface.ClientSize.Height,screenWidth=screen.Bounds.Width,screenHeight=screen.Bounds.Height,
            workWidth=screen.WorkingArea.Width,workHeight=screen.WorkingArea.Height,
            embeddedLayoutHost=embedded,layoutSurface=embedded?"actual-controls-panel":"native-form",offscreen=surface.Width>screen.WorkingArea.Width||surface.Height>screen.WorkingArea.Height});
        Check(surface.Width>=targetSize.Width&&surface.Height>=targetSize.Height,kind+"/"+pct+" cannot retain the required logical layout size");
        foreach(var b in buttons){
            string name=b.AccessibilityObject.Name;
            Check(!String.IsNullOrWhiteSpace(name),"no accessible name: "+b.Text);
            for(Control parent=b.Parent;parent!=null;parent=parent.Parent){
                var box=parent.RectangleToClient(b.RectangleToScreen(b.ClientRectangle));
                Check(box.Left>=-1&&box.Top>=-1&&box.Right<=parent.ClientSize.Width+1&&box.Bottom<=parent.ClientSize.Height+1,
                    kind+"/"+pct+" clips "+b.Text+" at "+parent.GetType().Name+" "+box+"/"+parent.ClientSize);
            }
            Check(TextRenderer.MeasureText(b.Text,b.Font,new Size(Int32.MaxValue,Int32.MaxValue),TextFormatFlags.NoPadding).Width<=b.ClientSize.Width,
                kind+"/"+pct+" truncates "+b.Text);
            if(b.Enabled){Check(b.CanSelect&&b.TabStop,kind+"/not selectable "+b.Text);}
        }
        using(var bmp=new Bitmap(surface.Width,surface.Height)){
            surface.DrawToBitmap(bmp,new Rectangle(Point.Empty,surface.Size));bmp.Save(Path.Combine(output,kind+"-"+pct+".png"),ImageFormat.Png);
        }
        Log(new{test="layout",kind,pct,nativeDpi=f.DeviceDpi,width=surface.Width,height=surface.Height,buttons=buttons.Select(b=>b.AccessibilityObject.Name).ToArray()});
        }finally{
            if(host!=null){
                host.Controls.Clear();f.Controls.AddRange(content);f.Padding=host.Padding;f.Font=host.Font;
                f.ResumeLayout(true);f.Size=targetSize;f.Show();host.Dispose();Pump();
            }
        }
    }
    static IEnumerable<Control> PrependForm(this IEnumerable<Control> children,Control parent){
        yield return parent;foreach(var child in children)yield return child;
    }
    static void Layouts(string path,Project p,int pct){
        using(var main=new MainForm(path)){
            Layout(main,"主工具栏",pct,ButtonNamed(main,"一键建立"),ButtonNamed(main,"打开已有建议…"),ButtonNamed(main,"打开工程"),
                ButtonNamed(main,"＋ 连线"),ButtonNamed(main,"编辑关系文件…"),ButtonNamed(main,"显示全图"),ButtonNamed(main,"连线样式 ▾"));
            var q=ButtonNamed(main,"一键建立");var tip=(ToolTip)typeof(MainForm).GetField("tips",Private).GetValue(main);
            Check(q.AccessibilityObject.Name=="一键建立"&&tip.GetToolTip(q).Length>0,"toolbar accessibility/tooltip");
            Call(main,"ShowReview",new EdgeReview{dimension=Project.Electric,name="供电路径",direction="无向",sources=new List<EvidenceSource>{
                new EvidenceSource{owner=p.RootId,file=source.Substring(path.Length+1).Replace('\\','/'),location="第 1 段",excerpt=String.Concat(Enumerable.Repeat("本段记录显示一次测量。",100))}}},null);
            using(var evidence=Find("连线来源记录")){
                Layout(evidence,"来源详情",pct,(Button)evidence.AcceptButton);
                var box=Tree(evidence).OfType<TextBox>().Single();Check(box.ReadOnly&&box.Multiline&&box.ScrollBars==ScrollBars.Both&&box.Text.Contains("第 1 段"),"source details");
            }
            using(var draft=new LayerDraftWindow(p,p.RootId,(a,b)=>{},()=>{},(a,b,c)=>{})){
                var manifest=Path.Combine(path,"示例草稿.json");
                File.WriteAllText(manifest,Project.Json(new LayerManifest{scope=p.RootId,dimensions=new List<LayerDimension>{new LayerDimension{id=Project.Electric,name="电子"}},skipped=new string[0],errors=new[]{"缺少能确认这条连接的引脚记录，需要核对原文。"}}));
                draft.LoadManifest(manifest);Layout(draft,"草稿",pct,ButtonNamed(draft,"打开选中原文"),ButtonNamed(draft,"应用勾选项"),ButtonNamed(draft,"勾选全部建议"));
            }
            using(var parameter=new ParameterDialog(p,p.RootId,source)){
                var reading=(Label)typeof(ParameterDialog).GetField("status",Private).GetValue(parameter);string opening=reading.Text;
                parameter.Show();Wait(()=>ButtonNamed(parameter,"开始提取").Enabled||reading.Text!=opening,()=>reading.Text);
                Log(new{test="parameter-read",pct,status=reading.Text,source,sourceKnown=p.Items[p.RootId].Files.Contains(source)});
                Check(ButtonNamed(parameter,"开始提取").Enabled,"parameter source did not become readable: "+reading.Text);
                Layout(parameter,"提取参数",pct,ButtonNamed(parameter,"开始提取"),ButtonNamed(parameter,"导出提取任务"),ButtonNamed(parameter,"导入提取结果…"),ButtonNamed(parameter,"应用勾选项"));
                ButtonNamed(parameter,"开始提取").Select();Key(parameter,Keys.Tab);Check(parameter.ActiveControl!=ButtonNamed(parameter,"开始提取"),"Tab navigation");
            }
            WorkbenchNotice.Confirm(main,"从「"+p.Items[p.RootId].Part.name+"」删除所选连线？","确认移除","删除连线",()=>{});
            using(var f=Find("确认移除"))Layout(f,"删除确认",pct,ButtonNamed(f,"删除连线"),ButtonNamed(f,"取消"));
        }
    }
    [STAThread]static int Main(string[] args){
        output=args[1];source=args[2];File.WriteAllText(Path.Combine(output,"窗口验证.jsonl"),"");
        try{
            Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
            using(var main=new MainForm(args[0])){main.Show();Pump();KeysAndClicks(main);}
            var p=new Project(args[0]);foreach(int pct in new[]{100,150,200})Layouts(args[0],p,pct);
            Log(new{test="complete",monitors=Screen.AllScreens.Length});return 0;
        }catch(Exception ex){Log(new{error=ex.ToString()});return 1;}
    }
}
