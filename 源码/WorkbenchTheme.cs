using System;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace LayerDesk {
internal static class WorkbenchTheme {
    internal static readonly Color Carbon=Color.FromArgb(36,40,43), Ink=Color.FromArgb(38,42,44),
        Paper=Color.FromArgb(244,244,239), Rule=Color.FromArgb(204,208,206), Muted=Color.FromArgb(86,94,96),
        Amber=Color.FromArgb(243,198,66), Smoke=Color.FromArgb(62,68,72), Selected=Color.FromArgb(223,226,224);

    internal static void ButtonStyle(Button button,Color surface,Color ink){
        button.FlatStyle=FlatStyle.Flat;button.UseVisualStyleBackColor=false;
        button.BackColor=surface;button.ForeColor=ink;button.FlatAppearance.BorderSize=1;
        bool dark=surface.GetBrightness()<.45f;
        button.FlatAppearance.BorderColor=dark?Muted:Rule;
        button.FlatAppearance.MouseOverBackColor=dark?Muted:Selected;
        button.FlatAppearance.MouseDownBackColor=dark?Carbon:Rule;
        button.Cursor=Cursors.Hand;
    }
    internal static void Primary(Button button){
        ButtonStyle(button,Amber,Ink);
        button.FlatAppearance.BorderColor=Amber;
        button.FlatAppearance.MouseOverBackColor=Color.FromArgb(255,216,98);
        button.FlatAppearance.MouseDownBackColor=Color.FromArgb(222,177,48);
    }
    internal static Panel Section(string title,Control content){
        var section=new Panel{Dock=DockStyle.Fill,Margin=new Padding(2)};
        var header=new Label{Dock=DockStyle.Top,AutoEllipsis=true,Text=title,TextAlign=ContentAlignment.MiddleLeft,
            Height=25,Padding=new Padding(7,0,3,0),BackColor=Smoke,ForeColor=Color.White};
        content.Dock=DockStyle.Fill;section.Controls.Add(content);section.Controls.Add(header);
        return section;
    }
    internal sealed class Choices:ComboBox{
        internal Choices(){DrawMode=DrawMode.OwnerDrawFixed;FlatStyle=FlatStyle.Flat;BackColor=Color.White;}
        protected override void OnDrawItem(DrawItemEventArgs e){
            DrawChoice(e,e.Index<0?Text:GetItemText(Items[e.Index]),Enabled);base.OnDrawItem(e);
        }
    }
    internal sealed class Rows:ListBox{
        internal Rows(){DrawMode=DrawMode.OwnerDrawFixed;BorderStyle=BorderStyle.FixedSingle;}
        protected override void OnDrawItem(DrawItemEventArgs e){
            string text=e.Index<0?"":GetItemText(Items[e.Index]);
            if(HorizontalScrollbar){int width=TextRenderer.MeasureText(e.Graphics,text,Font).Width+6;
                if(width>HorizontalExtent)HorizontalExtent=width;}
            DrawChoice(e,text,Enabled);base.OnDrawItem(e);
        }
        protected override void OnFontChanged(EventArgs e){base.OnFontChanged(e);ItemHeight=Font.Height+2;}
    }
    static void DrawChoice(DrawItemEventArgs e,string text,bool enabled){
        bool active=(e.State&DrawItemState.Selected)!=0;
        using(var bg=new SolidBrush(active?Selected:Color.White))e.Graphics.FillRectangle(bg,e.Bounds);
        var area=e.Bounds;area.X+=3;area.Width=Math.Max(0,area.Width-3);
        TextRenderer.DrawText(e.Graphics,text,e.Font,area,enabled?Ink:SystemColors.GrayText,
            TextFormatFlags.NoPrefix|TextFormatFlags.Left|TextFormatFlags.VerticalCenter|TextFormatFlags.SingleLine|TextFormatFlags.EndEllipsis);
        if((e.State&DrawItemState.Focus)!=0)e.DrawFocusRectangle();
    }
    internal static void Style(Control c){
        if(c is TopologyCanvas || c is SourceLegend)return;
        var b=c as Button;
        if(b!=null&&b.FlatStyle!=FlatStyle.Flat)ButtonStyle(b,Color.White,Ink);
        var box=c as TextBoxBase;
        if(box!=null){if(box.BorderStyle!=BorderStyle.None)box.BorderStyle=BorderStyle.FixedSingle;
            box.BackColor=Color.White;box.ForeColor=Ink;}
        var combo=c as ComboBox;
        if(combo!=null){combo.FlatStyle=FlatStyle.Flat;combo.BackColor=Color.White;combo.ForeColor=Ink;}
        var list=c as ListBox;if(list!=null){list.BorderStyle=BorderStyle.FixedSingle;list.BackColor=Color.White;list.ForeColor=Ink;}
        var tree=c as TreeView;if(tree!=null){tree.BorderStyle=BorderStyle.FixedSingle;tree.BackColor=Color.White;tree.ForeColor=Ink;}
        var details=c as ListView;if(details!=null){details.BorderStyle=BorderStyle.FixedSingle;details.BackColor=Color.White;details.ForeColor=Ink;}
        var split=c as SplitContainer;if(split!=null){split.BackColor=Rule;split.Panel1.BackColor=split.Panel2.BackColor=Paper;}
        var tabs=c as TabControl;
        if(tabs!=null){tabs.DrawMode=TabDrawMode.OwnerDrawFixed;tabs.DrawItem+=DrawTab;
            tabs.ControlAdded+=(s,e)=>Style(e.Control);}
        var page=c as TabPage;if(page!=null){page.UseVisualStyleBackColor=false;page.BackColor=Paper;}
        foreach(Control child in c.Controls)Style(child);
    }
    static void DrawTab(object sender,DrawItemEventArgs e){
        var tabs=(TabControl)sender;if(e.Index<0||e.Index>=tabs.TabCount)return;
        bool active=tabs.SelectedIndex==e.Index;
        using(var bg=new SolidBrush(active?Carbon:Paper))e.Graphics.FillRectangle(bg,e.Bounds);
        if(active)using(var stripe=new SolidBrush(Amber))e.Graphics.FillRectangle(stripe,e.Bounds.Left,e.Bounds.Bottom-3,e.Bounds.Width,3);
        TextRenderer.DrawText(e.Graphics,tabs.TabPages[e.Index].Text,tabs.Font,e.Bounds,active?Color.White:Ink,
            TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPrefix);
        if(tabs.Focused&&active)e.DrawFocusRectangle();
    }
    internal sealed class Menu : ContextMenuStrip {
        public Menu(){Renderer=new ToolStripProfessionalRenderer(new MenuColors()){RoundedEdges=false};BackColor=Paper;ForeColor=Ink;}
    }
    sealed class MenuColors:ProfessionalColorTable {
        public override Color ToolStripDropDownBackground{get{return Paper;}}
        public override Color MenuItemSelected{get{return Selected;}}
        public override Color MenuItemBorder{get{return Muted;}}
        public override Color MenuBorder{get{return Carbon;}}
        public override Color ImageMarginGradientBegin{get{return Paper;}}
        public override Color ImageMarginGradientMiddle{get{return Paper;}}
        public override Color ImageMarginGradientEnd{get{return Paper;}}
        public override Color CheckBackground{get{return Amber;}}
        public override Color CheckSelectedBackground{get{return Amber;}}
    }
}

internal static class WorkbenchNotice {
    internal static void Show(WorkbenchForm owner,string message,string title){Present(owner,message,title,null,null,null);}
    internal static void Confirm(WorkbenchForm owner,string message,string title,string actionText,Action confirm,string context=null){
        Present(owner,message,title,actionText,confirm,context);
    }
    static void Present(WorkbenchForm owner,string message,string title,string actionText,Action confirm,string context){
        Func<WorkbenchForm> create=()=>{
            var dialog=new WorkbenchForm{Text=title,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,MinimizeBox=false,
                ShowInTaskbar=false,StartPosition=owner==null?FormStartPosition.CenterScreen:FormStartPosition.CenterParent,
                Font=SystemFonts.MessageBoxFont,Size=new Size(460,210)};
            var content=new Panel{Dock=DockStyle.Fill,Padding=new Padding(14)};
            var body=new TextBox{Text=message,ReadOnly=true,Multiline=true,Dock=DockStyle.Fill,ScrollBars=ScrollBars.Vertical,
                BorderStyle=BorderStyle.None,TabStop=false,AccessibleName=title};
            var actions=new FlowLayoutPanel{Dock=DockStyle.Bottom,AutoSize=true,FlowDirection=FlowDirection.RightToLeft};
            var safe=new Button{Text=confirm!=null?"取消":"确定",AutoSize=true};
            WorkbenchTheme.Primary(safe);actions.Controls.Add(safe);
            safe.Click+=(s,e)=>dialog.Complete(confirm!=null?DialogResult.No:DialogResult.OK);
            if(confirm!=null){
                var yes=new Button{Text=actionText,AutoSize=true};actions.Controls.Add(yes);
                yes.Click+=(s,e)=>dialog.Complete(DialogResult.OK);
            }
            content.Controls.Add(body);content.Controls.Add(actions);dialog.Controls.Add(content);
            dialog.AcceptButton=safe;dialog.CancelButton=safe;dialog.Shown+=(s,e)=>safe.Select();
            return dialog;
        };
        if(owner==null){using(var dialog=create())dialog.ShowDialog();return;}
        owner.ShowPage(WorkbenchForm.PageKey("notice",title,message,context),create,f=>{if(confirm!=null)confirm();});
    }
}

// Keep the native window styles and shell commands. Only the frame geometry,
// title and buttons are drawn by the application.
public partial class WorkbenchForm:Form {
    WindowCaption caption;
    Size normalSize;
    [DllImport("user32.dll")] static extern bool IsZoomed(IntPtr hwnd);
    [DllImport("user32.dll")] internal static extern IntPtr SendMessage(IntPtr hwnd,int msg,IntPtr w,IntPtr l);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr hwnd,int msg,IntPtr w,IntPtr l);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd,int attr,ref int value,int size);
    [StructLayout(LayoutKind.Sequential)] struct WindowRect{public int left,top,right,bottom;}
    bool Resizable {get{return FormBorderStyle==FormBorderStyle.Sizable || FormBorderStyle==FormBorderStyle.SizableToolWindow;}}
    protected override Size SizeFromClientSize(Size clientSize){return clientSize;}
    protected override CreateParams CreateParams{
        get{var cp=base.CreateParams;cp.Style&=~0x00c00000;return cp;} // WS_CAPTION, including the dialog frame
    }
    protected override void OnHandleCreated(EventArgs e){
        base.OnHandleCreated(e);
        if(Environment.OSVersion.Version.Major>=6){int disabled=1;DwmSetWindowAttribute(Handle,2,ref disabled,4);DwmSetWindowAttribute(Handle,33,ref disabled,4);}
    }
    protected override void OnLoad(EventArgs e){
        if(caption==null){
            // Give absolute-positioned fields and docked pages their original, local coordinates.
            SuspendLayout();
            var original=Controls.Cast<Control>().ToArray();
            var body=new Panel{Dock=DockStyle.Fill,BackColor=WorkbenchTheme.Paper,ForeColor=WorkbenchTheme.Ink,Padding=Padding,Size=ClientSize};
            body.SuspendLayout();body.Controls.AddRange(original);WorkbenchTheme.Style(body);
            Padding=new Padding(FrameWidth);BackColor=WorkbenchTheme.Carbon;
            caption=new WindowCaption(this);Controls.Add(body);Controls.Add(caption);
            body.ResumeLayout(true);ResumeLayout(true);
        }
        base.OnLoad(e);
    }
    int FrameWidth{get{return WindowState==FormWindowState.Maximized?0:Math.Max(1,(int)Math.Round((Resizable?4:1)*DeviceDpi/96.0));}}
    protected override void OnResize(EventArgs e){
        base.OnResize(e);if(caption!=null){Padding=new Padding(FrameWidth);caption.Sync();}
    }
    protected override void OnTextChanged(EventArgs e){base.OnTextChanged(e);if(caption!=null)caption.Sync();}
    protected override void WndProc(ref Message m){
        switch(m.Msg){
            case 0x112: // The framework adds a native sizing frame on restore even with a full client area.
                int command=m.WParam.ToInt32()&0xfff0;
                if((command==0xf020||command==0xf030)&&WindowState==FormWindowState.Normal)normalSize=Size;
                base.WndProc(ref m);
                if(command==0xf120&&WindowState==FormWindowState.Normal&&!normalSize.IsEmpty){Size=normalSize;normalSize=Size.Empty;}
                return;
            case 0xa3: // WM_NCLBUTTONDBLCLK
                if(m.WParam==(IntPtr)2&&MaximizeBox&&Resizable){
                    SendMessage(m.HWnd,0x112,(IntPtr)(IsZoomed(m.HWnd)?0xf120:0xf030),IntPtr.Zero);return;
                }break;
            case 0x83: // WM_NCCALCSIZE: preserve the shell's work area when maximized.
                if(IsZoomed(m.HWnd)&&m.LParam!=IntPtr.Zero){
                    var area=Screen.FromHandle(m.HWnd).WorkingArea;
                    var rect=new WindowRect{left=area.Left,top=area.Top,right=area.Right,bottom=area.Bottom};
                    Marshal.StructureToPtr(rect,m.LParam,false);
                }
                m.Result=IntPtr.Zero;return;
            case 0x85: case 0xae: case 0xaf: m.Result=IntPtr.Zero;return;
            case 0x86: m.Result=(IntPtr)1;return;
            case 0x84: // WM_NCHITTEST: the OS performs move, resize, double click and snapping.
                if(caption!=null){
                    int xy=unchecked((int)m.LParam.ToInt64());
                    Point p=PointToClient(new Point((short)xy,(short)(xy>>16)));
                    int hit=Hit(p);m.Result=(IntPtr)hit;return;
                }break;
        }
        base.WndProc(ref m);
    }
    int Hit(Point p){
        int edge=FrameWidth,corner=Math.Max(edge,edge*3);
        if(Resizable&&WindowState==FormWindowState.Normal){
            bool l=p.X<edge,r=p.X>=ClientSize.Width-edge,t=p.Y<edge,b=p.Y>=ClientSize.Height-edge;
            if((l||t)&&p.X<corner&&p.Y<corner)return 13;
            if((r||t)&&p.X>=ClientSize.Width-corner&&p.Y<corner)return 14;
            if((l||b)&&p.X<corner&&p.Y>=ClientSize.Height-corner)return 16;
            if((r||b)&&p.X>=ClientSize.Width-corner&&p.Y>=ClientSize.Height-corner)return 17;
            if(l)return 10;if(r)return 11;if(t)return 12;if(b)return 15;
        }
        if(caption.Bounds.Contains(p)&&p.X<caption.Left+caption.ButtonsStart)return 2;
        return 1;
    }
    sealed class WindowCaption:Panel {
        readonly WorkbenchForm window;
        readonly Button max;
        readonly ToolTip hints=new ToolTip();
        public int ButtonsStart{get{return Controls.Count==0?Width:Controls.Cast<Control>().Min(c=>c.Left);}}
        public WindowCaption(WorkbenchForm owner){
            window=owner;Dock=DockStyle.Top;DoubleBuffered=true;BackColor=WorkbenchTheme.Carbon;AccessibleName="窗口标题栏";
            Height=(int)Math.Round(30*owner.DeviceDpi/96.0);
            if(owner.ControlBox){
                if(owner.MinimizeBox)Add("最小化",0xf020);
                if(owner.MaximizeBox)max=Add("最大化",0xf030);
                Add("关闭窗口",0xf060);
            }
            Sync();
        }
        Button Add(string title,int command){
            var b=new FrameButton(command){Dock=DockStyle.Right,Width=(int)Math.Round(43*window.DeviceDpi/96.0),AccessibleName=title,TabStop=false};
            WorkbenchTheme.ButtonStyle(b,WorkbenchTheme.Carbon,Color.White);b.FlatAppearance.BorderSize=0;
            if(command==0xf060)b.FlatAppearance.MouseOverBackColor=Color.FromArgb(168,60,52);
            // A physical button click fires while WinForms still holds mouse capture.
            // Dispatch after mouse-up so Windows can perform the system command.
            hints.SetToolTip(b,title);b.Click+=(s,e)=>PostMessage(window.Handle,0x112,(IntPtr)(command==0xf030&&IsZoomed(window.Handle)?0xf120:command),IntPtr.Zero);
            Controls.Add(b);b.SendToBack();return b;
        }
        public void Sync(){
            AccessibleDescription=window.Text;
            if(max!=null){((FrameButton)max).Restore=window.WindowState==FormWindowState.Maximized;
                max.AccessibleName=((FrameButton)max).Restore?"还原":"最大化";hints.SetToolTip(max,max.AccessibleName);max.Invalidate();}
            Invalidate();
        }
        protected override void OnPaint(PaintEventArgs e){
            base.OnPaint(e);int m=Math.Max(4,Height/4);
            using(var brush=new SolidBrush(WorkbenchTheme.Amber))
                e.Graphics.FillPolygon(brush,new[]{new Point(m,m),new Point(m+7,m),new Point(m+7,Height-m-4),new Point(m+3,Height-m),new Point(m,Height-m)});
            TextRenderer.DrawText(e.Graphics,window.Text,Font,new Rectangle(m+15,0,Math.Max(0,ButtonsStart-m-20),Height),Color.White,
                TextFormatFlags.Left|TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPrefix|TextFormatFlags.SingleLine);
        }
        protected override void WndProc(ref Message m){
            if(m.Msg==0x84){
                int xy=unchecked((int)m.LParam.ToInt64());var p=PointToClient(new Point((short)xy,(short)(xy>>16)));
                m.Result=(IntPtr)(p.X<ButtonsStart?-1:1);return;
            }
            base.WndProc(ref m);
        }
        protected override void Dispose(bool disposing){if(disposing)hints.Dispose();base.Dispose(disposing);}
    }
    sealed class FrameButton:Button {
        readonly int command;internal bool Restore;
        public FrameButton(int command){this.command=command;DoubleBuffered=true;}
        protected override void OnPaint(PaintEventArgs e){
            base.OnPaint(e);int a=Math.Max(4,(int)Math.Round(DeviceDpi/96.0*5));int x=Width/2-a,y=Height/2-a;
            using(var p=new Pen(ForeColor,Math.Max(1,DeviceDpi/96f))){
                if(command==0xf020)e.Graphics.DrawLine(p,x,y+a*2,x+a*2,y+a*2);
                else if(command==0xf060){e.Graphics.DrawLine(p,x,y,x+a*2,y+a*2);e.Graphics.DrawLine(p,x+a*2,y,x,y+a*2);}
                else if(Restore){e.Graphics.DrawRectangle(p,x+3,y,2*a-3,2*a-3);using(var brush=new SolidBrush(BackColor))e.Graphics.FillRectangle(brush,x,y+3,2*a-3,2*a-3);e.Graphics.DrawRectangle(p,x,y+3,2*a-3,2*a-3);}
                else e.Graphics.DrawRectangle(p,x,y,a*2,a*2);
            }
        }
    }
}
}
