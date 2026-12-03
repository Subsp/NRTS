using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Windows.Forms;
[assembly:System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]
[assembly:System.Reflection.AssemblyTitle(LayerDesk.WorkbenchBrand.FullName)]
[assembly:System.Reflection.AssemblyProduct(LayerDesk.WorkbenchBrand.FullName)]
[assembly:System.Reflection.AssemblyFileVersion("1.8.6.0")]

namespace LayerDesk {
internal static class WorkbenchBrand {
    public const string Name="NRTS";
    public const string FullName=Name+" (NeRd's Terminal System)";
    public const string Title=FullName+" 1.8.6";
    public static string Example(string name){
        string local=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,name);
        return Directory.Exists(local)?local:Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"..","NRTS 1.8",name));
    }
}
public partial class MainForm:WorkbenchForm {
    static readonly Color Dark=WorkbenchTheme.Carbon,TextInk=WorkbenchTheme.Ink,Sub=WorkbenchTheme.Muted,Paper=WorkbenchTheme.Paper;
    readonly ProjectTree tree=new ProjectTree();readonly TopologyCanvas canvas=new TopologyCanvas();readonly FlowLayoutPanel info=new FlowLayoutPanel();
    readonly Label location=new Label(),status=new Label(),counts=new Label(),modeTitle=new Label();
    Project model;string selected,edgeId,selectedFile;bool rebuilding;
    Button graphBuildButton;
    readonly Timer timer=new Timer{Interval=420};FileSystemWatcher watch;int refreshFailures;
    readonly ToolTip tips=new ToolTip();
    static readonly Dictionary<Tuple<float,bool>,Font> faces=new Dictionary<Tuple<float,bool>,Font>();
    static Font Face(float size,bool bold=false){var key=Tuple.Create(size,bold);Font f;
        if(!faces.TryGetValue(key,out f))faces[key]=f=new Font("Microsoft YaHei UI",Math.Max(8,size*.90f),bold?FontStyle.Bold:FontStyle.Regular);return f;}
    static Label LabelOf(string text,Color color,float size,bool bold=false){
        return new Label{Text=text,ForeColor=color,Font=Face(size,bold),TextAlign=ContentAlignment.MiddleLeft,AutoEllipsis=true};
    }
    static Button Btn(string text,Action click,bool dark=false){
        var b=new Button{Text=text,AutoSize=true,AutoSizeMode=AutoSizeMode.GrowAndShrink,Height=30,FlatStyle=FlatStyle.Flat,Cursor=Cursors.Hand,
            Margin=new Padding(2,2,3,2),Padding=new Padding(6,2,6,2)};
        WorkbenchTheme.ButtonStyle(b,dark?WorkbenchTheme.Smoke:Color.White,dark?Color.White:TextInk);b.Click+=(s,e)=>click();return b;
    }
    static FlowLayoutPanel Row(DockStyle dock,int h){return new FlowLayoutPanel{Dock=dock,Height=h,WrapContents=false,AutoSize=false,Margin=Padding.Empty};}
    void Guard(Action action){try{action();}catch(Exception ex){SetStatus(ex.Message,true);WorkbenchNotice.Show(this,ex.Message,WorkbenchBrand.Name);}}
    void SetStatus(string msg,bool error=false){status.Text=msg;status.ForeColor=error?Color.DarkRed:Sub;}
    public MainForm(string path){
        SuspendLayout();Text=WorkbenchBrand.Title;Font=Face(9);StartPosition=FormStartPosition.CenterScreen;
        AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
        MinimumSize=new Size(930,540);Size=new Size(1400,830);KeyPreview=true;BackColor=Paper;
        var top=new Panel{Dock=DockStyle.Top,Height=50,BackColor=Dark,Padding=new Padding(14,5,14,5)};
        var logo=LabelOf(WorkbenchBrand.Name,Color.White,19,true);logo.Dock=DockStyle.Left;logo.Width=88;
        tips.SetToolTip(logo,WorkbenchBrand.FullName);
        location.Dock=DockStyle.Fill;location.ForeColor=Color.WhiteSmoke;location.Font=Face(10);location.TextAlign=ContentAlignment.MiddleLeft;location.AutoEllipsis=true;
        var projectActions=Row(DockStyle.Right,42);projectActions.AutoSize=true;projectActions.AutoSizeMode=AutoSizeMode.GrowAndShrink;projectActions.Padding=new Padding(0,2,0,0);projectActions.FlowDirection=FlowDirection.RightToLeft;
        var quick=Btn("一键建立",()=>Guard(OpenLayerBuild),true);graphBuildButton=quick;
        quick.AccessibleName="一键建立";tips.SetToolTip(quick,"根据当前对象和下一层子对象的资料生成草稿，确认后再应用到工程。");
        WorkbenchTheme.Primary(quick);projectActions.Controls.Add(quick);
        projectActions.Controls.Add(Btn("打开工程",()=>Guard(OpenProject),true));projectActions.Controls.Add(Btn("新建工程",()=>Guard(NewProject),true));projectActions.Controls.Add(Btn("工程目录",()=>Guard(()=>Reveal(model.Root)),true));
        projectActions.Controls.Add(Btn("打开已有建议…",()=>Guard(PickArchive),true));
        string testRig=WorkbenchBrand.Example("多工位相机测试台");
        if(Directory.Exists(testRig)){projectActions.Controls.Add(Btn("相机测试台",()=>Guard(()=>{Bind(new Project(testRig),true);Mode(Project.Mechanical);canvas.Fit();StartWatch();}),true));}
        top.Controls.Add(location);top.Controls.Add(projectActions);top.Controls.Add(logo);
        var bottom=new Panel{Dock=DockStyle.Bottom,Height=32,BackColor=Paper,Padding=new Padding(14,0,14,0)};
        status.Dock=DockStyle.Fill;status.TextAlign=ContentAlignment.MiddleLeft;status.AutoEllipsis=true;counts.Dock=DockStyle.Right;counts.Width=178;counts.ForeColor=Sub;counts.TextAlign=ContentAlignment.MiddleRight;bottom.Controls.Add(status);bottom.Controls.Add(counts);
        var body=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=3,RowCount=1,Margin=Padding.Empty,Padding=Padding.Empty,CellBorderStyle=TableLayoutPanelCellBorderStyle.Single,BackColor=WorkbenchTheme.Rule};
        body.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,250));body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));body.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,238));body.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        var left=new Panel{Dock=DockStyle.Fill,Margin=Padding.Empty,BackColor=Color.White};
        var treeHead=new Panel{Dock=DockStyle.Top,Height=49,Padding=new Padding(13,6,9,6)};
        var treeTitle=LabelOf("工程文件",TextInk,12,true);treeTitle.Dock=DockStyle.Fill;
        var refresh=Btn("刷新",()=>Guard(RefreshProject));refresh.Dock=DockStyle.Right;refresh.AccessibleName="刷新工程";
        tips.SetToolTip(refresh,"重新读取工程目录中的对象和资料（F5）");treeHead.Controls.Add(treeTitle);treeHead.Controls.Add(refresh);
        var leftActions=Row(DockStyle.Bottom,44);leftActions.Padding=new Padding(7,3,0,0);
        leftActions.Controls.Add(Btn("＋ 对象",()=>Guard(NewPart)));leftActions.Controls.Add(Btn("＋ 资料",()=>Guard(AddDocument)));
        tree.Dock=DockStyle.Fill;tree.BorderStyle=BorderStyle.None;tree.Indent=16;tree.ItemHeight=29;tree.Font=Face(10);tree.ForeColor=TextInk;
        var images=new ImageList{ImageSize=new Size(16,16),ColorDepth=ColorDepth.Depth32Bit};
        images.Images.Add(IconBox(false));images.Images.Add(IconBox(true));tree.ImageList=images;
        left.Controls.Add(tree);left.Controls.Add(treeHead);left.Controls.Add(leftActions);
        var grip=new Panel{Dock=DockStyle.Right,Width=5,Cursor=Cursors.VSplit,BackColor=Paper};left.Controls.Add(grip);grip.BringToFront();
        int gripX=0,gripWidth=0;
        grip.MouseDown+=(s,e)=>{if(e.Button==MouseButtons.Left){gripX=Cursor.Position.X;gripWidth=left.Width;grip.Capture=true;}};
        grip.MouseMove+=(s,e)=>{if(grip.Capture){int max=Math.Min(Px(540),body.Width-(int)body.ColumnStyles[2].Width-Px(345));
            body.ColumnStyles[0].Width=Math.Max(Px(205),Math.Min(max,gripWidth+Cursor.Position.X-gripX));}};
        grip.MouseUp+=(s,e)=>{grip.Capture=false;};
        var middle=new Panel{Dock=DockStyle.Fill,Margin=Padding.Empty,BackColor=Paper};
        var midTop=new TableLayoutPanel{Dock=DockStyle.Top,AutoSize=true,AutoSizeMode=AutoSizeMode.GrowAndShrink,ColumnCount=1,RowCount=2,BackColor=Color.White};
        midTop.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        midTop.RowStyles.Add(new RowStyle(SizeType.AutoSize));midTop.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        var scopeHeader=new Panel{Dock=DockStyle.Top,Height=33,Padding=new Padding(8,2,4,1)};
        back=Btn("‹ 上一级",GoUp);back.Dock=DockStyle.Left;modeTitle.Dock=DockStyle.Fill;modeTitle.Font=Face(12,true);modeTitle.ForeColor=TextInk;modeTitle.Padding=new Padding(6,0,0,0);modeTitle.TextAlign=ContentAlignment.MiddleLeft;modeTitle.AutoEllipsis=true;
        exitPreview=Btn("退出草稿预览",()=>ToggleGraphSuggestions());exitPreview.Dock=DockStyle.Right;exitPreview.Visible=false;
        contextButton=Btn("场景 ▾",ShowContexts);contextButton.Dock=DockStyle.Right;contextButton.Visible=false;
        scopeHeader.Controls.Add(modeTitle);scopeHeader.Controls.Add(contextButton);scopeHeader.Controls.Add(exitPreview);scopeHeader.Controls.Add(back);
        var modes=Row(DockStyle.Top,38);modes.Padding=new Padding(10,2,0,0);modes.WrapContents=true;modes.AutoSize=true;
        BuildDimensionPicker(modes);
        modes.Controls.Add(Btn("＋ 连线",()=>Guard(()=>LinkDialog(null))));modes.Controls.Add(Btn("编辑关系文件…",()=>Guard(RawEditor)));modes.Controls.Add(Btn("显示全图",canvas.Fit));
        modes.Controls.Add(Btn("版本",()=>Guard(ShowTopologyVersions)));
        var wireMenu=new WorkbenchTheme.Menu();var wireButton=Btn("连线样式 ▾",()=>{});wireButton.AccessibleName="连线显示方式";
        var full=wireMenu.Items.Add("显示公共网络的全部连线",null,(s,e)=>canvas.ToggleFullWires());wireMenu.Items.Add(new ToolStripSeparator());
        for(int i=0;i<TraceStyle.Names.Length;i++){int style=i;wireMenu.Items.Add(TraceStyle.Names[i],null,(s,e)=>canvas.SetAppearance(style));}
        wireMenu.Items.Add(new ToolStripSeparator());wireMenu.Items.Add("画布快捷键    F1",null,(s,e)=>ShowShortcuts());
        wireMenu.Opening+=(s,e)=>{full.Enabled=canvas.Mode==Project.Electric;((ToolStripMenuItem)full).Checked=canvas.FullWires;
            for(int i=0;i<TraceStyle.Names.Length;i++)((ToolStripMenuItem)wireMenu.Items[i+2]).Checked=i==canvas.Appearance;};
        wireButton.Click+=(s,e)=>wireMenu.Show(wireButton,0,wireButton.Height);modes.Controls.Add(wireButton);
        FormClosed+=(s,e)=>wireMenu.Dispose();
        midTop.Controls.Add(scopeHeader,0,0);midTop.Controls.Add(modes,0,1);
        var help=BuildDimensionHelp();
        middle.Controls.Add(BuildModuleBody());middle.Controls.Add(BuildGraphBar());middle.Controls.Add(midTop);middle.Controls.Add(help);
        var right=new Panel{Dock=DockStyle.Fill,Margin=Padding.Empty,BackColor=Color.White};
        var inspector=LabelOf("属性与资料",TextInk,12,true);inspector.Dock=DockStyle.Top;inspector.Height=49;inspector.Padding=new Padding(13,0,0,0);
        info.Dock=DockStyle.Fill;info.FlowDirection=FlowDirection.TopDown;info.WrapContents=false;info.AutoScroll=true;info.Padding=new Padding(10,0,4,12);right.Controls.Add(info);right.Controls.Add(inspector);
        body.Controls.Add(left,0,0);body.Controls.Add(middle,1,0);body.Controls.Add(right,2,0);
        var legend=new SourceLegend();
        canvas.SourcesChanged=legend.ShowSources;
        Controls.Add(body);Controls.Add(legend);Controls.Add(bottom);Controls.Add(top);
        canvas.OnSelect=SelectCanvasRow;canvas.OnPortSelect=SelectGraphPort;canvas.Message=s=>SetStatus(s);
        canvas.OnWireCancelled=()=>{if(graphRewireKey!=null)CancelGraphPick();};
        canvas.OnOpenModule=id=>{if(model.Items.ContainsKey(id))Navigate(id,null,true);else SelectCanvasRow(id,null);};
        canvas.DocumentsFor=id=>canvas.Model==model?ObjectDocuments(id):LayerLiterature.Collect(canvas.Model,id);
        canvas.OnDocument=(id,doc,point)=>Guard(()=>{if(canvas.Model==model)OpenCanvasDocument(id,doc,point);
            else if(doc.Path!=null)ShowOriginal(doc.Path,doc.Citations.FirstOrDefault());});
        canvas.CanEditWire=(a,b,edge)=>CurrentDraft()!=null?CanEditGraphWire(a,b,edge):draftRows==null&&new[]{a,b}.All(e=>e!=null&&model.Items.ContainsKey(e.node)&&model.Items[e.node].Part.ports.Any(p=>p.id==e.port))&&
            (edge==null||!canvas.Model.displayRows.ContainsKey(edge));
        canvas.OnWire=(a,b,edge,first)=>Guard(()=>{
            if(CurrentDraft()!=null){ReconnectGraphWire(a,b,edge,first);return;}
            if(!canvas.CanEditWire(a,b,edge)){SetStatus("这里不能编辑连线。请选择已保存在工程中的端口。");return;}Wire(a,b,edge,first);});
        canvas.OnViewChanged=()=>Guard(()=>{if(draftRows!=null)return;try{model.SaveLayout();SetStatus("视图已保存");}catch{Reload(false);throw;}});
        tree.RowClick=OpenTreeRow;
        tree.AfterSelect+=(s,e)=>{if(rebuilding||model==null||tree.PointerSelecting)return;OpenTreeRow(e.Node);};
        tree.NodeMouseDoubleClick+=(s,e)=>{var t=(Entry)e.Node.Tag;if(t.File!=null&&!t.Folder)Guard(()=>OpenEntry(t.File));};
        tree.KeyDown+=(s,e)=>{if(e.KeyCode==Keys.Enter&&selectedFile!=null){e.Handled=true;Guard(()=>OpenEntry(selectedFile));}};
        tree.MayDrag=n=>{if(draftRows!=null)return false;var a=(Entry)n.Tag;return a.File==null?a.Id!=model.RootId:!a.Folder&&!Project.Reserved(Path.GetFileName(a.File));};
        tree.MayDrop=CanDrop;tree.Status=s=>SetStatus(s);
        tree.MoveEntry=(a,b)=>Guard(()=>MoveEntry((Entry)a.Tag,(Entry)b.Tag));
        timer.Tick+=(s,e)=>{
            if(tree.DragActive||canvas.Capture||activeSourceMenu!=null)return;
            RefreshProject();
        };
        KeyDown+=(s,e)=>{if(Shortcut(e.KeyData))e.SuppressKeyPress=true;};
        FormClosed+=(s,e)=>{StopWatch();timer.Dispose();tips.Dispose();};
        Shown+=(s,e)=>StartWatch();
        ResumeLayout(true);Bind(new Project(path),true);
    }
    int Px(int value){return (int)Math.Round(value*DeviceDpi/96.0);}
    protected override void OnLoad(EventArgs e){
        var area=Screen.FromControl(this).WorkingArea;MinimumSize=new Size(Math.Min(MinimumSize.Width,area.Width),Math.Min(MinimumSize.Height,area.Height));
        if(Width>area.Width||Height>area.Height)Size=new Size(Math.Min(Width,area.Width),Math.Min(Height,area.Height));
        base.OnLoad(e);
    }
    bool CanDrop(TreeNode a,TreeNode b){
        if(!tree.MayDrag(a)||a==b)return false;var src=(Entry)a.Tag;var dest=(Entry)b.Tag;
        if(dest.File!=null&&!dest.Folder)return false;
        if(src.File==null&&(dest.File!=null||model.Below(dest.Id,src.Id)))return false;
        string name=Path.GetFileName(src.File??model.Items[src.Id].Dir);
        string path=Path.Combine(dest.File??model.Items[dest.Id].Dir,name);
        return !File.Exists(path)&&!Directory.Exists(path);
    }
    void MoveEntry(Entry src,Entry dest){RequireFormalEdit();
        if(src.File==null){MovePart(src.Id,dest.Id);return;}
        selectedFile=model.MoveDocument(src.Id,src.File,dest.Id,dest.File??model.Items[dest.Id].Dir);
        selected=dest.Id;edgeId=null;Reload(false);if(canvas.Scope!=model.RootId&&canvas.Scope!=dest.Id)Navigate(dest.Id,selectedFile,true);
        SetStatus("资料已移至「"+model.Items[dest.Id].Part.name+"」，标签随文件保留");
    }
    void OpenEntry(string file){
        if(file==Path.Combine(model.Root,Project.LinksFile))RawEditor();
        else{
            var owner=model.Items.Values.FirstOrDefault(i=>i.Files.Any(f=>Project.Eq(f,file)));
            var revision=owner==null||model.IsHistoricalSource(owner.Part.id,Project.DocumentKey(owner,file))?null:model.CurrentSource(owner.Part.id,Project.DocumentKey(owner,file));
            string path=revision==null?file:revision.path;
            if(UsesOriginalReader(path))ShowOriginal(path,null);else OpenFile(path);
        }
    }
    static bool UsesOriginalReader(string file){
        return SourceDocument.IsPresentation(file)||(SourceDocument.HasSourceLines(file)&&
            !new[]{".svg",".dxf",".csv"}.Contains(Path.GetExtension(file).ToLowerInvariant()));
    }
    static bool OpensFile(string file){
        return new[]{".pdf",".md",".txt",".csv",".png",".jpg",".jpeg",".webp"}.Contains(Path.GetExtension(file).ToLowerInvariant());
    }
    static Bitmap IconBox(bool document){var bmp=new Bitmap(16,16);using(var g=Graphics.FromImage(bmp))using(var pen=new Pen(document?Color.Gray:Dark,1.3f)){
        if(document){g.DrawRectangle(pen,4,2,8,11);g.DrawLine(pen,6,6,10,6);g.DrawLine(pen,6,9,10,9);}
        else{using(var b=new SolidBrush(Color.FromArgb(229,235,230)))g.FillRectangle(b,1,4,14,10);g.DrawRectangle(pen,1,4,13,9);g.DrawLine(pen,2,7,13,7);}
    }return bmp;}
    class Entry{public string Id,File;public bool Folder;}
    void StopWatch(){var old=watch;watch=null;if(old!=null)old.Dispose();}
    bool fullRefreshPending;
    void QueueRefresh(bool layoutOnly=false){if(!layoutOnly)fullRefreshPending=true;refreshFailures=0;timer.Interval=420;if(!timer.Enabled)timer.Start();}
    void WatchDirectory(){
        var next=new FileSystemWatcher(model.Root,"*"){IncludeSubdirectories=true,NotifyFilter=NotifyFilters.FileName|NotifyFilters.DirectoryName|NotifyFilters.LastWrite,SynchronizingObject=this};
        string layout=Path.Combine(model.Root,Project.LayoutFile);
        Func<string,bool> isLayout=f=>String.Equals(f,layout,StringComparison.OrdinalIgnoreCase);
        string history=Path.Combine(model.Root,Project.HistoryDirectory)+Path.DirectorySeparatorChar;
        Func<string,bool> staging=f=>Path.GetFileName(f).StartsWith(".layer-",StringComparison.Ordinal)||f.StartsWith(history,StringComparison.OrdinalIgnoreCase);
        FileSystemEventHandler change=(s,e)=>{if(s==watch&&!staging(e.FullPath))QueueRefresh(isLayout(e.FullPath));};
        next.Created+=change;next.Deleted+=change;next.Changed+=change;
        next.Renamed+=(s,e)=>{if(s==watch&&!(staging(e.OldFullPath)&&staging(e.FullPath)))
            QueueRefresh((isLayout(e.FullPath)||staging(e.FullPath))&&(isLayout(e.OldFullPath)||staging(e.OldFullPath)));};
        next.Error+=(s,e)=>{if(s==watch){StopWatch();QueueRefresh();}};
        watch=next;try{next.EnableRaisingEvents=true;}catch{StopWatch();throw;}
    }
    void StartWatch(){
        StopWatch();
        try{WatchDirectory();}catch(Exception ex){SetStatus("暂时无法自动检测文件变化。"+ex.Message,true);}
        QueueRefresh();
    }
    bool scanBusy,scanQueued;
    async void RefreshProject(){
        timer.Stop();
        if(scanBusy){scanQueued=true;return;}
        scanBusy=true;var origin=model;bool layoutOnly=!fullRefreshPending;fullRefreshPending=false;string expected=origin.LayoutText;
        try{
            string watchError=null;
            if(watch==null||!watch.EnableRaisingEvents){
                try{StopWatch();WatchDirectory();}catch(Exception ex){watchError=ex.GetBaseException().Message;}
            }
            var snapshot=await System.Threading.Tasks.Task.Run(()=>{
                var path=Path.Combine(origin.Root,Project.LayoutFile);
                if(layoutOnly&&File.Exists(path)&&File.ReadAllText(path)==expected)return null;
                return new Project(origin.Root);
            });
            if(IsDisposed||Disposing||!Object.ReferenceEquals(model,origin)||scanQueued)return;
            if(snapshot!=null)Bind(snapshot,false);
            if(watchError!=null){
                SetStatus((snapshot==null?"":"工程已读取。")+"暂时无法自动检测文件变化，可按 F5 刷新。"+watchError,true);
                ScheduleRefreshRetry();return;
            }
            refreshFailures=0;
        }catch(Exception ex){if(!IsDisposed&&!Disposing){SetStatus("暂时无法刷新工程，可按 F5 重试。"+ex.GetBaseException().Message,true);
            ScheduleRefreshRetry();}}
        finally{scanBusy=false;if(scanQueued&&!IsDisposed&&!Disposing){scanQueued=false;QueueRefresh();}}
    }
    void ScheduleRefreshRetry(){
        if(++refreshFailures<=4){fullRefreshPending=true;timer.Interval=420*refreshFailures;timer.Start();}
    }
    void Reload(bool reset){Bind(new Project(model.Root),reset);}
    void Bind(Project p,bool reset){
        var previousDraft=reset?null:CurrentDraft();string previousGraphKey=graphSelectedKey;
        var previousElement=previousDraft==null?null:canvas.SelectedElement;
        if(reset)dimensionChosen=false;
        if(activeSourceMenu!=null)activeSourceMenu.Close();
        string top=!reset&&tree.TopNode!=null?tree.TopNode.Name:null;
        string keepDoc=!reset&&inspectorDocumentFiles!=null&&!inspectorDocumentFiles.IsDisposed?inspectorDocumentFiles.SelectedItem as string:null;
        var expanded=new HashSet<string>();if(!reset)foreach(TreeNode n in tree.Nodes)Remember(n,expanded);model=p;
        canvas.SetModel(p,reset);
        if(reset||selected!=null&&!p.Items.ContainsKey(selected))selected=canvas.Scope;
        if(reset||selectedFile!=null&&!File.Exists(selectedFile))selectedFile=null;
        if(reset||!p.Links.edges.Any(x=>x.id==edgeId))edgeId=null;
        rebuilding=true;tree.BeginUpdate();try{tree.Nodes.Clear();var root=Tree(p.RootId);tree.Nodes.Add(root);Restore(root,expanded,reset);root.Expand();}finally{tree.EndUpdate();rebuilding=false;}
        SetSelection(edgeId==null?selected:null,edgeId,true,selectedFile);
        if(keepDoc!=null&&inspectorDocumentFiles!=null&&!inspectorDocumentFiles.IsDisposed){
            int index=inspectorDocumentFiles.Items.IndexOf(keepDoc);if(index>=0)inspectorDocumentFiles.SelectedIndex=index;
        }
        if(top!=null){var n=tree.Nodes.Find(top,true).FirstOrDefault();if(n!=null&&n.IsVisible)tree.TopNode=n;}
        RefreshProofStatus(p);
        location.Text=p.Items[p.RootId].Part.name+"    /    本地工程";tips.SetToolTip(location,p.Root);
        Text=WorkbenchBrand.Title+" · "+p.Items[p.RootId].Part.name;
        counts.Text=p.Items.Count+" 个对象    "+p.Links.edges.Count+" 条关系";SetModeButtons();UpdateModulePane();SetStatus(p.LinkDiagnostic!=null?"关系已隔离，使用「编辑关系文件」修复 · "+p.LinkDiagnostic:p.StorageNotice??"已重新读取工程目录",p.LinkDiagnostic!=null);
        if(previousDraft!=null&&previousDraft==CurrentDraft()&&previousGraphKey!=null&&
            (previousDraft.Rows.Any(r=>r.key==previousGraphKey&&!previousDraft.IsApplied(r.key))||GraphNotes().Any(n=>n.key==previousGraphKey))){
            graphSelectedKey=previousGraphKey;canvas.RestoreElementSelection(previousElement);
            if(!ShowGraphSelection())graphSelectedKey=null;
        }
    }
    void Remember(TreeNode n,HashSet<string> set){if(n.IsExpanded)set.Add(n.Name);foreach(TreeNode ch in n.Nodes)Remember(ch,set);}
    void Restore(TreeNode n,HashSet<string> set,bool reset){if(reset&&model.Layout.folded.Contains(n.Name))return;if(set.Contains(n.Name)||(reset&&n.Nodes.Cast<TreeNode>().Any(x=>((Entry)x.Tag).File==null)))n.Expand();foreach(TreeNode ch in n.Nodes)Restore(ch,set,reset);}
    TreeNode Tree(string id){
        var item=model.Items[id];var n=new TreeNode(item.Part.name,0,0){Name=id,Tag=new Entry{Id=id},ToolTipText=item.Dir};
        var children=model.Children(id).ToDictionary(k=>model.Items[k].Dir,k=>k,StringComparer.OrdinalIgnoreCase);
        AddFiles(n,item.Dir,id,children);
        if(id==model.RootId&&model.LinkText!=null){string f=Path.Combine(model.Root,Project.LinksFile);n.Nodes.Add(new TreeNode(Project.LinksFile,1,1){Name=f,Tag=new Entry{Id=id,File=f},ForeColor=Sub});}
        return n;
    }
    void AddFiles(TreeNode parent,string directory,string id,Dictionary<string,string> children){
        foreach(string d in model.Folders[directory]){
            string child;if(children.TryGetValue(d,out child)){parent.Nodes.Add(Tree(child));continue;}
            var folder=new TreeNode(Path.GetFileName(d),0,0){Name=d,Tag=new Entry{Id=id,File=d,Folder=true},ForeColor=Sub};
            parent.Nodes.Add(folder);AddFiles(folder,d,id,children);
        }
        foreach(string f in model.Items[id].Files.Where(x=>Path.GetDirectoryName(x)==directory))
            parent.Nodes.Add(new TreeNode(Path.GetFileName(f),1,1){Name=f,Tag=new Entry{Id=id,File=f},ForeColor=Sub});
    }
    void SelectItem(string id,string edge,bool sync){SetSelection(id,edge,sync,null);}
    void SetSelection(string id,string edge,bool sync,string file){
        graphSelectedKey=null;canvas.ClearPortSelection();canvas.HighlightedSuggestionKeys.Clear();
        selected=id;edgeId=edge;selectedFile=file;canvas.Selected=id;canvas.EdgeId=edge;canvas.Invalidate();
        if(id!=null&&sync){var nodes=tree.Nodes.Find(file??id,true);if(nodes.Length>0){rebuilding=true;tree.SelectedNode=nodes[0];rebuilding=false;}}
        if(id==null&&(sync||edge!=null)){rebuilding=true;tree.SelectedNode=null;rebuilding=false;}
        Details();
    }
    void InfoText(string s,int h=26,bool strong=false){var l=LabelOf(s,strong?TextInk:Sub,strong?10:9,strong);l.Size=new Size(Px(210),Px(h));info.Controls.Add(l);tips.SetToolTip(l,s);}
    void InfoBtn(string s,Action a){
        var button=Btn(s,()=>Guard(a));
        if(button.PreferredSize.Width>Px(210)){button.AutoSize=false;button.Width=Px(210);button.AutoEllipsis=true;}
        tips.SetToolTip(button,s);info.Controls.Add(button);
    }
    void ShowShortcuts(){
        TextDialog("画布快捷键",String.Join("\r\n",new[]{
            "在画布或工程树中选中对象后","  Enter     进入对象子视图","  F2        编辑对象名称和说明","",
            "在画布中选中连线后","  Enter     查看连线、两端端口和来源记录","  F2        编辑名称和端点",
            "  Delete    删除连线，需要确认","  Ctrl+←    定位端点一的对象","  Ctrl+→    定位端点二的对象","",
            "Esc         取消正在创建或改接的线，再按一次清除选择","Home        显示当前画布的全部内容",
            "Alt+←       返回上一级对象","F5          刷新工程","Ctrl+O      打开工程","F1          查看此表"}),false,null);
    }
    protected override bool ProcessCmdKey(ref Message msg,Keys keyData){
        return Shortcut(keyData)||base.ProcessCmdKey(ref msg,keyData);
    }
    bool Shortcut(Keys key){
        if(model==null)return false;
        if(key==Keys.F1){ShowShortcuts();return true;}
        if(key==Keys.F5){Guard(RefreshProject);return true;}
        if(key==(Keys.Control|Keys.O)){Guard(OpenProject);return true;}
        if(key==(Keys.Alt|Keys.Left)){Guard(GoUp);return true;}
        bool onCanvas=canvas.ContainsFocus;
        var row=tree.SelectedNode==null?null:tree.SelectedNode.Tag as Entry;
        if(!onCanvas&&!(tree.Focused&&row!=null&&row.File==null))return false;
        if(key==(Keys.Control|Keys.Z)&&onCanvas&&CurrentDraft()!=null){GraphAction(()=>CurrentDraft().Undo());return true;}
        if(key==Keys.Escape&&(graphPickKind!=null||graphRewireKey!=null)){
            CancelGraphPick();canvas.Invalidate();ShowGraphSelection();SetStatus("已取消本次选择或改接。");return true;
        }
        if(CurrentDraft()!=null&&(key==Keys.Delete||key==Keys.F2)){
            if(graphSelectedKey!=null){if(key==Keys.Delete)GraphAction(()=>CurrentDraft().Exclude(graphSelectedKey));else ShowGraphSelection();}
            else SetStatus("请先选择图中的建议。正式对象在应用前保持不变。");
            return true;
        }
        if(key==Keys.Escape){
            if(canvas.IsWiring){canvas.CancelGesture();SetStatus("已取消连线操作");}
            else if(canvas.Capture)return false;
            else{graphSelectedKey=null;SelectItem(null,null,true);SetStatus("已清除选择");}
            return true;
        }
        if(canvas.IsWiring||canvas.Capture)return false;
        if(onCanvas&&key==Keys.Home){canvas.Fit();return true;}
        if(selectedFile!=null)return false;
        var edge=edgeId==null?null:model.Links.edges.Find(e=>e.id==edgeId);
        if(edge!=null){
            if(key==Keys.Enter)Guard(()=>ShowEdge(edge));
            else if(key==Keys.F2)Guard(()=>LinkDialog(edge));
            else if(key==Keys.Delete)Guard(()=>DeleteLink(edge));
            else if(key==(Keys.Control|Keys.Left)||key==(Keys.Control|Keys.Right))
                Guard(()=>FollowEdge(edge,key==(Keys.Control|Keys.Left)?edge.from:edge.to));
            else return false;
            return true;
        }
        if(selected==null)return false;
        if(key==Keys.Enter){Guard(()=>Navigate(selected,null,true));return true;}
        if(key==Keys.F2){Guard(EditPart);return true;}
        if(key==Keys.Delete){SetStatus("Delete 仅用于删除所选连线。对象保存在工程目录中。");return true;}
        return false;
    }
    void ShowEdge(Edge edge){
        string ends="端点一   "+EndLabel(edge.from)+"\r\n端点二   "+EndLabel(edge.to);
        if(edge.review!=null){
            if(!edge.MatchesReview())ends+="\r\n这条连线已修改。以下是此前保存的来源记录。";
            ShowReview(edge.review,edge.name+"\r\n"+ends+"\r\n");return;
        }
        TextDialog("连线详情",edge.name+"\r\n"+model.DimensionName(edge.dimension)+"\r\n"+ends,false,null);
    }
    void Details(){
        if(ShowGraphSelection())return;
        info.SuspendLayout();try{while(info.Controls.Count>0){var c=info.Controls[0];tips.SetToolTip(c,null);info.Controls.Remove(c);c.Dispose();}
            if(draftRows!=null)InfoText("当前画布正在预览生成结果。预览不会自动应用这些建议。",52);
            if(edgeId!=null){
                var e=model.Links.edges.FirstOrDefault(x=>x.id==edgeId);if(e==null)return;
                InfoText("选中连线",25);InfoText(String.IsNullOrEmpty(e.name)?model.DimensionName(e.dimension)+"连接":e.name,38,true);
                if(e.dimension=="示意图"&&e.OverviewText()!=e.name)
                    InfoText((String.IsNullOrWhiteSpace(e.sketchNote)?"资料摘要：":"补充说明：")+e.OverviewText(),60,true);
                bool directed=e.MatchesReview()&&e.review.direction=="单向";
                InfoText(directed?"源端":"端点一",23);InfoText(EndLabel(e.from),55,true);InfoText(directed?"目的端":"端点二",23);InfoText(EndLabel(e.to),55,true);
                if(e.review!=null){
                    if(e.MatchesReview())InfoText(model.DimensionName(e.dimension)+" · "+e.review.direction+" · "+model.evidenceStatus.Describe(e.review.sources)+" · "+(e.review.semanticReview==null?"尚无人工关系判断记录":"人工结论 "+e.review.semanticReview.verdict),58,true);
                    else InfoText("当前端点、名称或维度与复核时不同。",44,true);
                    InfoBtn("查看来源记录",()=>ShowReview(e.review));
                    if(e.review.sources!=null&&e.review.sources.Count>0)InfoBtn("打开引用原文",()=>OpenEdgeSource(e.review));
                }
                InfoBtn("修改名称或端点",()=>LinkDialog(e));InfoBtn("删除这条连线",()=>DeleteLink(e));return;
            }
            if(selected==null)return;var it=model.Items[selected];
            if(selectedFile!=null){
                string f=selectedFile;InfoText("工程文件",23);InfoText(Path.GetFileName(f),48,true);
                InfoText("所属对象",27,true);InfoText(it.Part.name);InfoText("对象内路径",27,true);InfoText(Project.DocumentKey(it,f),54);
                string sourceKey=Project.DocumentKey(it,f);bool historical=model.IsHistoricalSource(it.Part.id,sourceKey);
                var revision=historical?null:model.CurrentSource(it.Part.id,sourceKey);
                if(historical)InfoText("历史资料 · 已归入另一份资料的修订",44,true);
                else if(revision!=null)InfoText("当前修订 · #"+Project.ShortId(revision.revisionId),30,true);
                var bytes=new FileInfo(revision==null?f:revision.path).Length;InfoText(bytes.ToString("N0")+" 字节",28);
                string[] tags;if(it.Part.documentTags!=null&&it.Part.documentTags.TryGetValue(Project.DocumentKey(it,f),out tags)&&tags!=null)InfoText(String.Join(" · ",tags),36);
                InfoBtn(historical?"打开历史文件":"打开文件",()=>OpenEntry(f));
                if(!historical)InfoBtn("修正资料…",()=>EditSourceDocument(model,it.Part.id,sourceKey));
                if(revision!=null)InfoBtn("查看修订历史",()=>ShowSourceHistory(model,revision.documentId));
                if(!historical&&SourceDocument.Supports(f)){
                    InfoBtn("提取并确认参数",()=>InspectParameters(it,f));
                    FactSet set;if(it.Part.documentParameters!=null&&it.Part.documentParameters.TryGetValue(Project.DocumentKey(it,f),out set)&&set!=null&&set.rows!=null){
                        InfoText("已记录参数 · "+set.rows.Count,32,true);
                        string unit=SourceDocument.IsPresentation(f)||Path.GetExtension(f).Equals(".pdf",StringComparison.OrdinalIgnoreCase)?" 页":" 段";
                        foreach(var fact in set.rows.Take(5))InfoText(fact.name+"  "+fact.value+"  ·  第 "+fact.page+unit,42);
                    }
                }return;
            }
            InfoText(it.Parent==null?"工程根对象":String.IsNullOrWhiteSpace(it.Part.kind)?"物理对象":it.Part.kind,23);InfoText(it.Part.name,36,true);
            InfoText((it.Part.category??"未指定类别")+" · 对象 "+it.Part.id,39);
            List<RefinementRow> associated;
            if(canvas.Model!=null&&canvas.Model.participatingRows.TryGetValue(selected,out associated)){
                foreach(var row in associated.Where(r=>r.kind=="sketch").OrderBy(r=>r.key)){
                    InfoText("示意 · "+row.left+"　"+row.name+"　"+row.right,38);
                    foreach(bool left in new[]{true,false}){
                        var m=Project.MentionOf(row,left);var d=model.Decision(m.id);
                        if(draftRows==null&&Project.Confirmed(m,d)&&d.targetId==selected)InfoBtn(m.label+" · 对应判断",()=>IdentityDialog(m,null));
                    }
                }
                foreach(var citation in canvas.Model.Items[selected].Part.literature){
                    string path=LayerLiterature.Resolve(model,citation);
                    if(path!=null)InfoBtn(citation.file+" · "+citation.location,()=>ShowOriginal(path,citation));
                }
            }
            AddObjectLiterature(selected);
            if(ObjectDocuments(selected).Count>0||model.Children(selected).Count>0)InfoBtn(RefinementDialog.ActionTitle,()=>ReadTopology(it.Part.id,canvas.Mode));
            var proofState=model.evidenceStatus.Describe(it.Part.literature);if(proofState!="")InfoText(proofState,28,true);
            if(!String.IsNullOrWhiteSpace(it.Part.note))InfoText(it.Part.note,63);
            if(it.Part.documentParameters!=null){
                foreach(string path in it.Files){FactSet set;
                    if(it.Part.documentParameters.TryGetValue(Project.DocumentKey(it,path),out set)&&set!=null&&set.rows!=null&&set.rows.Count>0){
                        var local=path;InfoBtn(Path.GetFileNameWithoutExtension(path)+" · "+set.rows.Count+" 项参数",()=>InspectParameters(it,local));
                    }}
            }
            InfoBtn("编辑属性",EditPart);
            if(model.Dimension(it.Part.preferredDimension))InfoText("默认图类型  ·  "+model.DimensionName(it.Part.preferredDimension));
            if(it.Part.preferredDimension!=canvas.Mode)InfoBtn("设为默认图类型",()=>{RequireFormalEdit();model.SetPreferredDimension(it.Part.id,canvas.Mode);Reload(false);SetStatus("默认图类型已保存");});
            InfoText("所属目录",27,true);InfoText(it.Dir==model.Root?"工程根目录":it.Dir.Substring(model.Root.Length+1),34);
            if(it.Parent!=null)InfoBtn("移动到…",MoveDialog);
            var ports=it.Part.ports.Where(p=>p.dimension==canvas.Mode).ToList();InfoText(ModeName+"端口  ·  "+ports.Count,34,true);
            foreach(var p in ports){
                string reference=canvas.PortReference(p);
                InfoText("○   "+reference,23);
                if(p.members!=null&&p.members.Count>0)tips.SetToolTip(info.Controls[info.Controls.Count-1],
                    reference+Environment.NewLine+String.Join(Environment.NewLine,p.members));
            }
            InfoBtn("＋ 添加端口",NewPort);
            var localReferences=new HashSet<string>(ObjectDocuments(selected).Select(d=>d.Path),StringComparer.OrdinalIgnoreCase);
            var otherFiles=it.Files.Where(f=>!localReferences.Contains(f)).ToList();
            if(otherFiles.Count>0){InfoText("其他资料  ·  "+otherFiles.Count,35,true);var docs=new WorkbenchTheme.Rows{Width=Px(210),Height=Px(Math.Min(135,24*otherFiles.Count+5)),IntegralHeight=false,HorizontalScrollbar=true};
                docs.Items.AddRange(otherFiles.Select(f=>Project.DocumentKey(it,f)).ToArray());info.Controls.Add(docs);
                Action open=()=>{if(docs.SelectedIndex>=0)Guard(()=>OpenEntry(otherFiles[docs.SelectedIndex]));};
                docs.DoubleClick+=(s,e)=>open();docs.KeyDown+=(s,e)=>{if(e.KeyCode==Keys.Enter){e.Handled=true;open();}};tips.SetToolTip(docs,"双击或按回车打开资料");
            }
            InfoBtn("＋ 添加资料",AddDocument);
            if(it.Files.Count>0)InfoBtn("编辑资料标签",DocumentTags);
        }finally{info.ResumeLayout();}
    }
    bool IsCurrent(Project origin){return String.Equals(model.Root,origin.Root,StringComparison.OrdinalIgnoreCase);}
    void RefreshAfter(Project origin,string message){if(IsCurrent(origin)){Reload(false);SetStatus(message);}}
    void InspectParameters(Item item,string path){RequireFormalEdit();
        var origin=model;ShowPage(PageKey("参数",origin.Root,item.Part.id,path),()=>new ParameterDialog(origin,item.Part.id,path,RequireFormalEdit),
            f=>RefreshAfter(origin,"所选参数及原文页码已写入对象"));
    }
    void Mode(string m){canvas.SetMode(m);edgeId=null;SetSelection(selected??canvas.Scope,null,true,selectedFile);SetModeButtons();UpdateModulePane();}
    void ShowReview(EdgeReview r,string header=null){
        var lines=new List<string>{r.name,model.DimensionName(r.dimension)+" · "+r.direction,r.note??"",model.evidenceStatus.Describe(r.sources),r.semanticReview==null?"尚无人工关系判断记录":"人工结论 · "+r.semanticReview.verdict+" · "+r.semanticReview.reason+" · "+r.semanticReview.utc};
        if(!String.IsNullOrWhiteSpace(r.relationType))lines.Add(String.Join(" · ",new[]{r.relationType,r.carrier,r.claimLevel,r.pathKind,r.variant,r.condition}.Where(x=>!String.IsNullOrWhiteSpace(x))));
        foreach(var source in r.sources??new List<EvidenceSource>()){
            if(source==null)continue;
            string path=LayerLiterature.Resolve(model,source);
            string version;
            if(path==null)version=model.evidenceStatus.Describe(new[]{source});
            else if(String.IsNullOrWhiteSpace(source.sha256))version="这条引用没有保存文件指纹。";
            else using(var stream=File.OpenRead(Project.DiskPath(path)))version=String.Equals(SourceDocument.Hash(stream),source.sha256,StringComparison.OrdinalIgnoreCase)?"文件内容与引用时一致":"文件内容已改变";
            lines.Add("");lines.Add(source.file+" · "+source.location+" · "+version);lines.Add(source.excerpt);
        }
        TextDialog("连线来源记录",(header==null?"":header+"\r\n")+String.Join("\r\n",lines),false,null);
    }
    public static void Reveal(string dir){Process.Start(new ProcessStartInfo("explorer.exe","\""+dir+"\""){UseShellExecute=true});}
    void OpenFile(string f){
        if(OpensFile(f)){
            if(Path.GetExtension(f).Equals(".md",StringComparison.OrdinalIgnoreCase)||Path.GetExtension(f).Equals(".txt",StringComparison.OrdinalIgnoreCase)){TextDialog(Path.GetFileName(f),File.ReadAllText(f),false,null);return;}
            Process.Start(new ProcessStartInfo(f){UseShellExecute=true});
        }else Process.Start(new ProcessStartInfo("explorer.exe","/select,\""+f+"\""){UseShellExecute=true});
    }
    void OpenProject(){Browse("打开工程",()=>new FolderBrowserDialog{Description="选择含有 对象.json 的工程目录"},
        path=>{Bind(new Project(path),true);StartWatch();});}
    void NewProject(){Ask("工程","新建工程","工程名称","",name=>Browse(PageKey("新工程目录",name),
        ()=>new FolderBrowserDialog{Description="选择新工程的上级目录"},path=>{Bind(new Project(Project.Create(path,name)),true);StartWatch();}));}
    void RequireFormalEdit(){
        Project.Check(draftRows==null,"当前为只读草稿。请先点击「退出草稿预览」再编辑正式工程。");
        Project.Check(canvas.Model==null||!(new[]{canvas.Selected,canvas.EdgeId}).Any(k=>k!=null&&canvas.Model.displayRows.ContainsKey(k)),
            "当前选中示意角色。请在工程树选择具体对象后编辑。");
    }
    string Current{get{return selected??canvas.Scope;}}
    void EditPart(){RequireFormalEdit();
        var origin=model;string id=Current,mode=canvas.Mode;var initial=origin.Items[id];
        var d=Dialog("对象属性",475,300);var name=Field(d,"显示名称",13,initial.Part.name);var note=Field(d,"说明",75,initial.Part.note??"");
        var category=SelectField(d,"对象类别",137,Project.Categories);category.SelectedIndex=Math.Max(0,Array.IndexOf(Project.Categories,initial.Part.category));
        DialogButtons(d,"保存",()=>{
            RequireFormalEdit();var fresh=new Project(origin.Root);
            Project.Check(fresh.Items.ContainsKey(id)&&fresh.Items[id].Original==initial.Original,"对象已变更，请重新打开。");
            var proof=name.Text.Trim()==initial.Part.name?null:GraphNames.CheckManual(fresh,id,mode,name.Text.Trim());
            fresh.EditPart(id,name.Text,note.Text,proof,category.Text);RefreshAfter(origin,"对象属性已保存");
        });ShowPage(PageKey("属性",origin.Root,id),d);
    }
    void DocumentTags(){RequireFormalEdit();
        var origin=model;string id=Current;var item=origin.Items[id];var files=item.Files;
        Pick(PageKey(origin.Root,id),"资料标签","选择资料",files.Select(f=>Project.DocumentKey(item,f)).ToArray(),files,choice=>{
            var d=Dialog("资料标签",450,180);string[] tags=null;if(item.Part.documentTags!=null)item.Part.documentTags.TryGetValue(Project.DocumentKey(item,choice),out tags);
            var field=Field(d,"标签（多个标签用逗号分隔）",15,String.Join("，",tags??new string[0]));
            DialogButtons(d,"保存",()=>{RequireFormalEdit();var fresh=new Project(origin.Root);Project.Check(fresh.Items.ContainsKey(id)&&fresh.Items[id].Original==item.Original,"对象已变更，请重新打开。");
                fresh.TagDocument(id,choice,field.Text.Split(new[]{',','，'},StringSplitOptions.RemoveEmptyEntries).Select(x=>x.Trim()).Where(x=>x.Length>0).Distinct().ToArray());
                RefreshAfter(origin,"资料标签已保存");});ShowPage(PageKey("标签",origin.Root,id,choice),d);
        });
    }
    void NewPart(){RequireFormalEdit();var origin=model;string parent=Current,mode=canvas.Mode;
        Ask(PageKey(origin.Root,parent,mode),"新建子对象","子对象名称（资料原名或通用名） · 上级对象："+origin.Items[parent].Part.name,"",s=>{
            RequireFormalEdit();var fresh=new Project(origin.Root);var proof=GraphNames.CheckManual(fresh,parent,mode,s);string added=fresh.AddPart(parent,s,proof);
            if(IsCurrent(origin)&&Current==parent){selected=added;edgeId=null;selectedFile=null;Reload(false);canvas.Fit();}
            else RefreshAfter(origin,"子对象已添加");
        });}
    void NewPort(){RequireFormalEdit();var origin=model;string id=Current,mode=canvas.Mode;
        Ask(PageKey(origin.Root,id,mode),"添加"+ModeName+"端口","端口名称（资料原名或通用名）","",s=>{
            RequireFormalEdit();var fresh=new Project(origin.Root);var proof=GraphNames.CheckManual(fresh,id,mode,s);fresh.AddPort(id,s,mode,proof);RefreshAfter(origin,"端口已添加");
        });}
    void AddDocument(){RequireFormalEdit();var origin=model;string id=Current,title="将资料复制到 "+origin.Items[id].Part.name;
        Browse(PageKey("添加资料",origin.Root,id),()=>new OpenFileDialog{Title=title,CheckFileExists=true},file=>{
            RequireFormalEdit();var fresh=new Project(origin.Root);Project.Check(fresh.Items.ContainsKey(id),"目标对象已移除。");
            string name=Path.GetFileName(file);Project.Check(!Project.Reserved(name),"此名称由工程格式使用，请先更名。");
            File.Copy(file,Path.Combine(fresh.Items[id].Dir,name),false);RefreshAfter(origin,"资料已添加");
        });}
    void MovePart(string id,string to){model.Move(id,to);selected=id;edgeId=null;selectedFile=null;Reload(false);
        if(!model.Below(id,canvas.Scope))Navigate(to,null,true);canvas.Fit();SetStatus("对象已移动，原有连线已保留。");}
    void MoveDialog(){RequireFormalEdit();var origin=model;var id=Current;var list=origin.Order.Where(x=>!origin.Below(x,id)&&x!=origin.Items[id].Parent).ToList();
        Project.Check(list.Count>0,"没有其他可用的目标对象。");
        Pick(PageKey(origin.Root,id),"移动对象","移入哪个对象？",list.Select(x=>x==origin.RootId?origin.Items[x].Part.name:origin.Items[x].Dir.Substring(origin.Root.Length+1)).ToArray(),list,
            target=>{RequireFormalEdit();var fresh=new Project(origin.Root);Project.Check(fresh.Items.ContainsKey(id)&&fresh.Items[id].Parent==origin.Items[id].Parent,"对象已移动，请重新选择。");
                fresh.Move(id,target);RefreshAfter(origin,"对象已移动，原有连线已保留。");});}
    string EndpointPort(End e){return canvas.PortReference(model.Items[e.node].Part.ports.First(p=>p.id==e.port));}
    string EndLabel(End e){return model.EndpointText(e);}
    void Wire(End a,End b,string existing,bool moveFirst){RequireFormalEdit();
        if(a.Same(b))return;var list=model.Links.edges.ToList();var old=list.Find(x=>x.id==existing);
        var next=new Edge{id=old==null?Project.Key():old.id,dimension=canvas.Mode,name=old==null?"连接":old.name,sketchNote=old==null?null:old.sketchNote,from=moveFirst&&old!=null?b:a,to=moveFirst&&old!=null?a:b};
        SaveEdge(list,next);
    }
    void SaveEdge(List<Edge> list,Edge e){SaveEdge(model,canvas.Scope,list,e);}
    void SaveEdge(Project target,string scope,List<Edge> list,Edge e){RequireFormalEdit();
        Project.Check(!e.from.Same(e.to),"请选择两个不同的端口。");
        int i=list.FindIndex(v=>v.id==e.id);
        if(i<0||list[i].name!=e.name)GraphNames.CheckManual(target,scope,e.dimension,e.name,true);
        bool sameEnds=i>=0&&list[i].dimension==e.dimension&&list[i].from.Same(e.from)&&list[i].to.Same(e.to);
        if(sameEnds&&list[i].name==e.name&&(list[i].sketchNote??"")==(e.sketchNote??""))return;
        if(!sameEnds)Project.Check(!list.Any(v=>v.id!=e.id&&v.dimension==e.dimension&&((v.from.Same(e.from)&&v.to.Same(e.to))||(v.from.Same(e.to)&&v.to.Same(e.from)))),"这两个端口已经连接。");
        if(i<0)list.Add(e);else list[i]=e;
        target.SaveEdges(list);if(!IsCurrent(target))return;
        if(target!=model)Reload(false);
        if(canvas.Scope==scope&&canvas.Mode==e.dimension)SelectItem(null,e.id,false);
        UpdateModulePane();counts.Text=model.Items.Count+" 个对象    "+list.Count+" 条关系";SetStatus("连线已保存");
    }
    void DeleteLink(Edge e){RequireFormalEdit();
        var origin=model;string version=origin.LinkText,id=e.id;
        WorkbenchNotice.Confirm(this,"删除连线「"+e.name+"」？","删除连线","删除连线",()=>{
            RequireFormalEdit();var fresh=new Project(origin.Root);
            Project.Check(fresh.LinkText==version&&fresh.Links.edges.Any(x=>x.id==id),"关系文件已更改，请重新选择。");
            fresh.SaveEdges(fresh.Links.edges.Where(x=>x.id!=id));RefreshAfter(origin,"连线已删除");
        },PageKey(origin.Root,id));
    }
    Func<End> EndpointPicker(Form dialog,Project origin,string scope,string caption,int top,List<End> choices,End initial){
        var sorted=choices.OrderByDescending(e=>origin.Below(e.node,scope)).ThenBy(origin.EndpointText,StringComparer.OrdinalIgnoreCase)
            .ThenBy(e=>e.node,StringComparer.Ordinal).ThenBy(e=>e.port,StringComparer.Ordinal).ToList();
        var search=Field(dialog,caption+" · 搜索名称、路径或标识",top,"");
        var pick=new WorkbenchTheme.Choices{Left=16,Top=top+54,Width=dialog.ClientSize.Width-138,DropDownStyle=ComboBoxStyle.DropDownList};
        var jump=Btn("定位对象",()=>{});jump.Left=pick.Right+4;jump.Top=pick.Top;jump.Width=96;
        var filtered=new List<End>();
        Func<End> current=()=>pick.SelectedIndex<0?null:filtered[pick.SelectedIndex];
        Action<End> filter=keep=>{
            string query=search.Text.Trim();pick.BeginUpdate();
            try{pick.Items.Clear();filtered.Clear();
                foreach(var e in sorted){
                    string label=(origin.Below(e.node,scope)?"本层":"外部")+" · "+origin.EndpointText(e);
                    if(query.Length>0&&(label+" "+e.node+" "+e.port).IndexOf(query,StringComparison.OrdinalIgnoreCase)<0)continue;
                    filtered.Add(e);pick.Items.Add(label);
                }
                pick.SelectedIndex=keep==null?-1:filtered.FindIndex(e=>e.Same(keep));
                if(pick.SelectedIndex<0&&filtered.Count==1)pick.SelectedIndex=0;
            }finally{pick.EndUpdate();}
        };
        search.TextChanged+=(s,e)=>filter(current());jump.Click+=(s,e)=>Guard(()=>{
            var end=current();Project.Check(end!=null&&IsCurrent(origin)&&model.Items.ContainsKey(end.node),"请选择有效的端点。");Navigate(end.node,null,true);Activate();
        });
        dialog.Controls.Add(pick);dialog.Controls.Add(jump);filter(initial);return current;
    }
    void LinkDialog(Edge edit){RequireFormalEdit();
        var origin=model;string mode=canvas.Mode,scope=canvas.Scope,version=origin.LinkText;var options=(from id in model.Order from port in model.Items[id].Part.ports where port.dimension==mode select new End{node=id,port=port.id}).ToList();
        var sources=edit==null?options.Where(e=>model.Below(e.node,canvas.Scope)).ToList():options;
        Project.Check(sources.Count>0,"请先在当前模块或子模块中添加此维度的端口。");
        Project.Check(options.Count>=2,"请先在此维度添加两个端口。");var d=Dialog(edit==null?"创建连线":"编辑连线",705,mode=="示意图"?459:401);
            var name=Field(d,"名称",18,edit==null?"连接":edit.name);
            var initial=edit==null?sources.FirstOrDefault(e=>e.node==selected)??sources[0]:edit.from;
            var a=EndpointPicker(d,origin,scope,"端点一",78,sources,initial);
            var b=EndpointPicker(d,origin,scope,"端点二",175,options,edit==null?options.First(e=>!e.Same(initial)):edit.to);
            var note=mode=="示意图"?Field(d,"补充说明（可选）",270,edit==null?"":edit.sketchNote??""):null;
            DialogButtons(d,"保存",()=>{RequireFormalEdit();var fresh=new Project(origin.Root);
                if(edit!=null)Project.Check(fresh.LinkText==version,"连线已更改，请重新打开。");
                var from=a();var to=b();Project.Check(from!=null&&to!=null,"请为两端选择具体端口。");
                Project.Check(origin.EndpointText(from)==fresh.EndpointText(from)&&origin.EndpointText(to)==fresh.EndpointText(to),"对象路径或端口已更改，请重新核对。");
                var next=new Edge{id=edit==null?Project.Key():edit.id,dimension=mode,name=name.Text.Trim(),sketchNote=note==null?null:note.Text.Trim(),from=from,to=to};
                SaveEdge(fresh,scope,fresh.Links.edges.ToList(),next);});
            ShowPage(PageKey("连线",origin.Root,scope,mode,edit==null?"":edit.id),d);
    }
    void RawEditor(){RequireFormalEdit();var initial=model;string scope=canvas.Scope;string s=File.Exists(Path.Combine(model.Root,Project.LinksFile))?File.ReadAllText(Path.Combine(model.Root,Project.LinksFile)):Project.Json(model.Links);
        TextDialog("编辑关系文件 · 关系.json",s,true,t=>{RequireFormalEdit();var fresh=new Project(initial.Root,true);Project.Check((fresh.LinkText??Project.Json(fresh.Links))==s,"磁盘文件已更新，请重新打开。");
            foreach(var e in fresh.ReadLinks(t).edges)if(!initial.Links.edges.Any(old=>old.id==e.id&&old.name==e.name)&&!String.IsNullOrEmpty(e.name))
                GraphNames.CheckManual(fresh,scope,e.dimension,e.name,true);
            fresh.SetLinks(t);RefreshAfter(initial,"关系文件已保存");});}
    void TextDialog(string name,string s,bool edit,Action<string> save){var d=Dialog(name,780,610);
        d.FormBorderStyle=FormBorderStyle.Sizable;d.MaximizeBox=true;d.MinimumSize=new Size(420,260);
        var text=new TextBox{Multiline=true,ScrollBars=ScrollBars.Both,WordWrap=false,AcceptsReturn=true,AcceptsTab=true,ReadOnly=!edit,Font=new Font("Microsoft YaHei UI",10),Dock=DockStyle.Fill,Text=s.Replace("\r\n","\n").Replace("\n","\r\n")};
        d.Controls.Add(text);DialogButtons(d,edit?"保存":"关闭",()=>{if(save!=null)save(text.Text);},closeOnly:!edit);
        ShowPage(PageKey("文本",model.Root,name,edit?"":s),d);
    }
    static WorkbenchForm Dialog(string title,int w,int h){var form=new WorkbenchForm();form.SuspendLayout();form.Text=title;form.Font=Face(9);
        form.AutoScaleDimensions=new SizeF(96,96);form.AutoScaleMode=AutoScaleMode.Dpi;form.Size=new Size(w,h);form.Padding=new Padding(12);
        form.StartPosition=FormStartPosition.CenterParent;form.MinimizeBox=true;form.MaximizeBox=false;form.FormBorderStyle=FormBorderStyle.FixedDialog;form.BackColor=Paper;
        form.Load+=(s,e)=>form.ResumeLayout(true);return form;}
    static TextBox Field(Form f,string label,int y,string value){f.Controls.Add(new Label{Text=label,Left=16,Top=y,Width=f.ClientSize.Width-30});var t=new TextBox{Text=value,Left=16,Top=y+23,Width=f.ClientSize.Width-32};f.Controls.Add(t);return t;}
    static ComboBox SelectField(Form f,string label,int y,string[] names){f.Controls.Add(new Label{Text=label,Left=16,Top=y,Width=f.ClientSize.Width-32});var t=new WorkbenchTheme.Choices{DropDownStyle=ComboBoxStyle.DropDownList,Left=16,Top=y+23,Width=f.ClientSize.Width-32};t.Items.AddRange(names);t.SelectedIndex=0;f.Controls.Add(t);return t;}
    static void DialogButtons(WorkbenchForm f,string ok,Action apply,bool closeOnly=false){
        var bar=Row(DockStyle.Bottom,39);bar.FlowDirection=FlowDirection.RightToLeft;
        var save=Btn(ok,()=>{try{apply();f.Complete(DialogResult.OK);}catch(Exception x){WorkbenchNotice.Show(f,x.Message,"操作未完成");}});
        WorkbenchTheme.Primary(save);bar.Controls.Add(save);f.AcceptButton=save;
        if(closeOnly)f.CancelButton=save;
        else{var cancel=Btn("取消",()=>f.Complete(DialogResult.Cancel));bar.Controls.Add(cancel);f.CancelButton=cancel;}
        f.Controls.Add(bar);
    }
    void Ask(string context,string title,string label,string initial,Action<string> accepted){
        var d=Dialog(title,480,195);
        var prompt=new Label{Text=label,Left=16,Top=12,Width=d.ClientSize.Width-32,Height=43,AutoEllipsis=true};
        var t=new TextBox{Text=initial,Left=16,Top=58,Width=d.ClientSize.Width-32};
        d.Controls.Add(prompt);d.Controls.Add(t);
        DialogButtons(d,"确定",()=>{Project.Check(!String.IsNullOrWhiteSpace(t.Text),"请输入名称。");accepted(t.Text.Trim());});
        ShowPage(PageKey("输入",context,title),d);
    }
    void Pick(string context,string title,string label,string[] labels,List<string> vals,Action<string> accepted){
        var d=Dialog(title,450,180);var t=SelectField(d,label,15,labels);
        DialogButtons(d,"确定",()=>accepted(vals[t.SelectedIndex]));ShowPage(PageKey("选择",context,title),d);
    }
}
public static class EntryPoint {
    [STAThread] public static void Main(string[] args){
        if(args.Length==3&&args[0]=="--check-project-copy"){
            try{var project=new Project(args[1]);File.WriteAllText(args[2],Project.Json(new{objects=project.Items.Count,
                edges=project.Links.edges.Count,sketches=(project.Links.layerSketches??new List<RefinementRow>()).Count,
                diagnostic=project.LinkDiagnostic,objectIds=project.Order,dimensions=project.Registry.dimensions.Keys.ToArray()}));
                if(!String.IsNullOrEmpty(project.LinkDiagnostic))Environment.ExitCode=1;
            }catch(Exception ex){File.WriteAllText(args[2],Project.Json(new{diagnostic=ex.GetBaseException().Message}));Environment.ExitCode=1;}return;
        }
        if(args.Length==2&&args[0]=="--agent-tools"){
            try{string cli=null;try{cli=ParameterAgent.FindCli(Environment.GetEnvironmentVariable("TOPOLOGY_CODEX"));}catch(InvalidDataException){}
                File.WriteAllText(args[1],Project.Json(new{python=SourceDocument.PythonRuntime(),codex=cli}));}
            catch(Exception ex){File.WriteAllText(args[1],Project.Json(new{error=ex.Message}));Environment.ExitCode=1;}return;
        }
        if(args.Length==3&&args[0]=="--render-presentation"){
            try{SlideExport.WritePdf(args[1],args[2]);}
            catch(Exception ex){Console.OutputEncoding=Encoding.UTF8;Console.Error.WriteLine(ex.GetBaseException().Message);Environment.ExitCode=1;}
            return;
        }
        if(args.Length==4&&(args[0]=="--source-catalog"||args[0]=="--refinement-catalog"||args[0]=="--layer-catalog")){
            try{TopologyTask.ExportCatalog(args[1],args[2],args[3],args[0]=="--refinement-catalog",args[0]=="--layer-catalog");}
            catch(Exception ex){File.WriteAllText(args[3],Project.Json(new {error=ex.Message}));Environment.ExitCode=1;}
            return;
        }
        Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        try{
            if(args.Length==2&&args[0]=="--open-review"){
                string file=RefinementArchive.ResultPath(args[1]);var candidate=RefinementArchive.Read(file);
                var owner=RefinementArchive.Resolve(null,candidate,file);var form=new MainForm(owner.Root);
                form.Shown+=(s,e)=>form.BeginInvoke(new Action(()=>form.OpenArchive(file)));Application.Run(form);
            }else{
                var missing=StartWindow.Missing(AppDomain.CurrentDomain.BaseDirectory);
                string path=args.Length>0?args[0]:null;
                if(path==null||missing.Length>0||!File.Exists(Path.Combine(path,Project.ObjectFile))){
                    string hint=missing.Length>0?"发行包缺少："+String.Join("、",missing)+"。请从完整发行包补齐。":
                        path!=null?"未找到工程："+path:null;
                    using(var welcome=new StartWindow(hint)){Application.Run(welcome);path=welcome.SelectedProject;}
                }
                if(path!=null)Application.Run(new MainForm(path));
            }
        }
        catch(Exception ex){WorkbenchNotice.Show(null,ex.Message,"无法打开 "+WorkbenchBrand.Name);}
    }
}
}
