using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Linq;
using System.Drawing.Text;
using System.Windows.Forms;

namespace LayerDesk {
public partial class TopologyCanvas : Control {
    const int FileRowHeight=17,TitleH=39,PinPitch=16,Rail=112;
    class Box {
        public string Id,Name; public RectangleF R; public List<Box> Kids=new List<Box>();public int LeftPorts,RightPorts;public bool Rails;
        public IList<LayerLiterature> Files; public int Shown;public float ChildOffsetX;public string SuggestionState;
        public int FileRows{get{return Shown+(Files.Count>0?1:0);}}
        public int FileHeight{get{return FileRows*FileRowHeight;}}
        public RectangleF FileRow(int row){return new RectangleF(R.Left+7,R.Top+TitleH+row*FileRowHeight,R.Width-14,FileRowHeight);}
    }
    class Pin { public End E; public PointF P; public bool Right,OnRight,Projected,External,Qualified,ShowId; public Port Port; public string Host; }
    public Project Model; public string Mode=Project.Electric, Selected, EdgeId;
    public string Scope {get;private set;}
    internal Action<IEnumerable<SourceInk>> SourcesChanged;
    SourceKey sourceKey;
    readonly Dictionary<Port,string> captions=new Dictionary<Port,string>();
    SourceInk[] Inks(object item){return sourceKey==null?SourceKey.Empty:sourceKey.For(item);}
    string PortCaption(Port port){
        string caption;
        if(!captions.TryGetValue(port,out caption)){caption=GraphNames.Caption(port.name,port.sources,Mode,null);captions[port]=caption;}
        return caption;
    }
    internal string PortReference(Port port){
        var match=GraphNames.Prefix.Match(port.name);
        if(!match.Success||port.sources==null||port.sources.Any(s=>s!=null&&GraphNames.InQuote(port.name,s.excerpt)))return port.name;
        var inks=Inks(port);var original=match.Groups["doc"].Value;
        var ink=inks.FirstOrDefault(d=>port.sources.Any(s=>s!=null&&s.sourceId==original&&s.owner==d.Source.owner&&
            String.Equals(s.file,d.Source.file,StringComparison.OrdinalIgnoreCase)));
        if(ink==null&&original.StartsWith("D",StringComparison.Ordinal)&&inks.Length==1&&match.Groups["unit"].Success)ink=inks[0];
        if(ink==null)return port.name;
        var name=match.Groups["name"];
        string location=port.name.Substring(original.Length+1,name.Index-original.Length-1).TrimEnd(':');
        return name.Value+"  ·  "+ink.Code+(location.Length==0?"":" "+location);
    }
    string TaggedText(string name,SourceInk[] inks){
        return inks.Length==0?name:String.Join("+",inks.Select(d=>d.Code))+"  "+name;
    }
    static string BadgeCode(SourceInk[] inks,int i){return i==2&&inks.Length>3?"+"+(inks.Length-2):inks[i].Code;}
    static int BadgeWidth(string code){return 9+7*code.Length;}
    static int StripWidth(SourceInk[] inks){
        int width=0;for(int i=0;i<Math.Min(3,inks.Length);i++)width+=BadgeWidth(BadgeCode(inks,i))+3;
        return width;
    }
    RectangleF DrawBadges(Graphics g,SourceInk[] inks,RectangleF bounds,bool right,int reserved){
        for(int i=0;i<Math.Min(3,inks.Length);i++){
            var ink=inks[i];string code=BadgeCode(inks,i);
            float w=BadgeWidth(code);
            if(bounds.Width<w+reserved)break;
            var badge=new RectangleF(right?bounds.Right-w:bounds.Left,bounds.Top+(bounds.Height-12)/2,w,12);
            using(var fill=new SolidBrush(Color.FromArgb(25,ink.Color)))g.FillRectangle(fill,badge);
            if(ink.Striped)ink.Sample(g,badge.Left,badge.Bottom,badge.Width);
            DrawText(g,code,small,ink.Color,new RectangleF(badge.X+2,badge.Y,badge.Width-2,badge.Height));
            if(!right)bounds.X+=w+3;bounds.Width-=w+3;
        }
        return bounds;
    }
    void TaggedLabel(Graphics g,string name,SourceInk[] inks,Font font,Color fallback,RectangleF bounds,bool right=false){
        bounds=DrawBadges(g,inks,bounds,right,17);
        DrawText(g,name,font,fallback,bounds,right);
    }
    public Action<string> OnOpenModule;
    internal Func<string,List<LayerLiterature>> DocumentsFor;
    internal Action<string,LayerLiterature,Point> OnDocument;
    readonly HashSet<string> expandedFiles=new HashSet<string>();
    readonly ToolTip fileTip=new ToolTip{AutoPopDelay=10000};
    LayerLiterature pressedFile;string pressedFileOwner;
    public Action<string,string> OnSelect;
    public Action<End> OnPortSelect;
    public Action OnWireCancelled;
    public End SelectedPort {get;private set;}
    public bool PortSelectionOnly {get;set;}
    public Action<End,End,string,bool> OnWire; // new endpoints, existing edge, move source
    internal Func<End,End,string,bool> CanEditWire;
    internal Func<string,string> SuggestionState;
    internal readonly HashSet<string> HighlightedSuggestionKeys=new HashSet<string>(StringComparer.Ordinal);
    Func<string,bool> pickableNode;
    internal Func<string,bool> PickableNode{
        get{return pickableNode;}
        set{if(pickableNode==value)return;pickableNode=value;routeDirty=true;Invalidate();}
    }
    internal Func<End,bool> PickablePort;
    public Action OnViewChanged; public Action<string> Message;
    public float Zoom=1;PointF origin;Box rootBox;
    readonly Dictionary<string,Box> boxes=new Dictionary<string,Box>();
    readonly List<Box> visible=new List<Box>();readonly List<Pin> pins=new List<Pin>();
    readonly Dictionary<string,GraphicsPath> paths=new Dictionary<string,GraphicsPath>();
    readonly Dictionary<string,RectangleF> suggestionLabels=new Dictionary<string,RectangleF>();
    Point? dragTarget;Point down;PointF dragPos,panStart;string dragging,reconnect;bool movingStart,panning,moved,downOnPin;
    End start;PointF cursor;bool fit=true,suppressNextDoubleClick;
    readonly Font title=new Font("Microsoft YaHei UI",12,FontStyle.Bold,GraphicsUnit.Pixel);
    readonly Font regular=new Font("Microsoft YaHei UI",11,GraphicsUnit.Pixel),small=new Font("Microsoft YaHei UI",10,GraphicsUnit.Pixel);
    readonly Dictionary<Font,Font> displayFonts=new Dictionary<Font,Font>();float fontZoom;
    readonly List<PointF[]> tracks=new List<PointF[]>();
    readonly AdjustableArrowCap flowArrow=new AdjustableArrowCap(4,6);
    bool routeDirty=true;Relations lastLinks;
    string hoverEdge;
    Point lastWireClick;string lastWire;
    // KiCad schematic default theme: LAYER_WIRE, HOVERED, BRIGHTENED and SELECTION_SHADOWS (Windows).
    static readonly Color ElectricWire=Color.FromArgb(0,150,0),SelectionShadow=Color.FromArgb(204,102,179,255);
    static readonly Color Ink=Color.FromArgb(40,49,50), Muted=Color.FromArgb(92,104,104);
    Color WireColor {get{return appearance!=0?TraceStyle.Ink[appearance]:Mode==Project.DataFlow?Color.FromArgb(59,95,158):Mode==Project.Electric?ElectricWire:Mode==Project.Mechanical?Color.FromArgb(167,104,39):Color.FromArgb(105,77,145);}}
    public TopologyCanvas(){
        SetStyle(ControlStyles.AllPaintingInWmPaint|ControlStyles.UserPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.ResizeRedraw|ControlStyles.StandardClick|ControlStyles.StandardDoubleClick,true);
        TabStop=true;BackColor=Color.FromArgb(248,249,247);
    }
    void ClearDisplayFonts(){foreach(var f in displayFonts.Values)f.Dispose();displayFonts.Clear();}
    protected override void Dispose(bool disposing){if(disposing){fileTip.Dispose();ClearPaths();ClearDisplayFonts();flowArrow.Dispose();title.Dispose();regular.Dispose();small.Dispose();}base.Dispose(disposing);}
    void ClearPaths(){foreach(var p in paths.Values)p.Dispose();paths.Clear();suggestionLabels.Clear();}
    void Say(string s){if(Message!=null)Message(s);}
    public void SetModel(Project p,bool reset){
        string next=Scope;
        while(!reset&&next!=null&&!p.Items.ContainsKey(next))next=Model.Items[next].Parent;
        Model=p;sourceKey=new SourceKey(p,sourceKey);captions.Clear();routeDirty=true;CancelGesture();
        if(reset){expandedFiles.Clear();HighlightedSuggestionKeys.Clear();}
        if(reset||!p.Dimension(Mode)){
            var preferred=p.Items[p.RootId].Part.preferredDimension;
            Mode=p.Dimension(preferred)?preferred:p.Dimension(Project.Electric)?Project.Electric:p.Registry.dimensions.Keys.First();
        }
        SetScope(reset||next==null?p.RootId:next);
        if(reset){fit=true;Selected=p.RootId;EdgeId=null;SelectedPort=null;}
        else if(SelectedPort!=null&&(!p.Items.ContainsKey(SelectedPort.node)||!p.Items[SelectedPort.node].Part.ports.Any(port=>port.id==SelectedPort.port)))SelectedPort=null;
        Invalidate();
    }
    public void SetScope(string id){
        if(id==Scope)return;
        Scope=id;SelectedPort=null;HighlightedSuggestionKeys.Clear();CancelGesture();boxes.Clear();visible.Clear();pins.Clear();ClearPaths();
        rootBox=null;routeDirty=true;Fit();
    }
    public void SetMode(string m){Mode=m;captions.Clear();EdgeId=null;SelectedPort=null;HighlightedSuggestionKeys.Clear();routeDirty=true;CancelGesture();Invalidate();}
    internal bool IsWiring{get{return start!=null;}}
    public void CancelGesture(){dragTarget=null;lastWire=null;hoverEdge=null;start=null;dragging=null;pressedFileOwner=null;pressedFile=null;fileTip.SetToolTip(this,null);reconnect=null;panning=false;downOnPin=false;Capture=false;Cursor=Cursors.Default;Invalidate();}
    public void CancelWire(){bool active=start!=null;CancelGesture();if(active&&OnWireCancelled!=null)OnWireCancelled();}
    public bool BeginWire(End fixedEnd,string edgeId,bool moveSource){
        CancelGesture();
        if(Model==null||fixedEnd==null||!Model.Items.ContainsKey(fixedEnd.node)||
            !Model.Items[fixedEnd.node].Part.ports.Any(p=>p.id==fixedEnd.port&&p.dimension==Mode))return false;
        var edge=Model.Links.edges.FirstOrDefault(e=>e.id==edgeId);
        if(edgeId!=null&&(edge==null||edge.dimension!=Mode||!(moveSource?edge.to:edge.from).Same(fixedEnd)))return false;
        End other=edge==null?fixedEnd:edge.from.Same(fixedEnd)?edge.to:edge.from;
        if(CanEditWire!=null&&!CanEditWire(fixedEnd,other,edgeId)){Say("当前不能修改这条连接，请重新选择端口或建议。");return false;}
        start=new End{node=fixedEnd.node,port=fixedEnd.port};reconnect=edgeId;movingStart=moveSource;
        var pin=Locate(start);if(pin!=null)cursor=pin.P;
        Focus();Say("点击目标端口。按 Esc 取消。");Invalidate();return true;
    }
    internal void RefreshSuggestionStates(){routeDirty=true;Invalidate();}
    public void ClearPortSelection(){SelectedPort=null;Invalidate();}
    internal CanvasElementRef SelectedElement{
        get{
            if(SelectedPort!=null)return new CanvasElementRef("port",SelectedPort.node,SelectedPort.port);
            if(EdgeId!=null){
                var edge=Model==null?null:Model.Links.edges.FirstOrDefault(e=>e.id==EdgeId);
                return new CanvasElementRef("edge",edge==null||edge.from==null?null:edge.from.node,EdgeId);
            }
            return Selected==null?null:new CanvasElementRef("node",Selected,Selected);
        }
    }
    internal bool RestoreElementSelection(CanvasElementRef element){
        if(Model==null||element==null||element.id==null)return false;
        if(element.kind=="node"){
            if(!Model.Items.ContainsKey(element.id))return false;
            Selected=element.id;EdgeId=null;SelectedPort=null;
        }else if(element.kind=="port"){
            if(element.node==null||!Model.Items.ContainsKey(element.node)||
                !Model.Items[element.node].Part.ports.Any(p=>p.id==element.id&&p.dimension==Mode))return false;
            Selected=element.node;EdgeId=null;SelectedPort=new End{node=element.node,port=element.id};
        }else if(element.kind=="edge"){
            if(!Model.Links.edges.Any(e=>e.id==element.id&&e.dimension==Mode))return false;
            Selected=null;EdgeId=element.id;SelectedPort=null;
        }else return false;
        Invalidate();return true;
    }
    internal bool FocusSuggestion(string key){
        var elements=Model==null?new CanvasElementRef[0]:Model.ElementsForSuggestion(key).ToArray();
        var chosen=elements.OrderBy(e=>e.kind=="edge"?(Model.IsReplacementTargetEdge(e.id)?3:0):e.kind=="port"?1:2).FirstOrDefault();
        return chosen!=null&&FocusElement(chosen);
    }
    internal bool FocusElement(CanvasElementRef element){
        if(Model==null||element==null)return false;
        SelectedPort=null;Selected=element.kind=="edge"?null:element.node;EdgeId=element.kind=="edge"?element.id:null;
        if(element.kind=="port")SelectedPort=new End{node=element.node,port=element.id};
        if(IsHandleCreated)Update();PointF target;
        if(element.kind=="port"){
            var pin=Locate(SelectedPort);if(pin==null){Invalidate();return false;}target=pin.P;
        }else if(element.kind=="edge"){
            Trace trace;if(!traces.TryGetValue(element.id,out trace)||trace.Line.Length<2){Invalidate();return false;}
            int i=Enumerable.Range(1,trace.Line.Length-1).OrderByDescending(n=>Math.Abs(trace.Line[n].X-trace.Line[n-1].X)+Math.Abs(trace.Line[n].Y-trace.Line[n-1].Y)).First();
            target=new PointF((trace.Line[i].X+trace.Line[i-1].X)/2,(trace.Line[i].Y+trace.Line[i-1].Y)/2);
        }else{
            Box box;if(!boxes.TryGetValue(element.id,out box)){Invalidate();return false;}
            target=new PointF(box.R.Left+Math.Min(box.R.Width/2,100),box.R.Top+TitleH/2f);
        }
        float x=origin.X+target.X*Zoom,y=origin.Y+target.Y*Zoom,margin=Math.Min(48,Math.Min(Width,Height)/4f);
        origin=new PointF(origin.X+Math.Max(margin,Math.Min(Width-margin,x))-x,origin.Y+Math.Max(margin,Math.Min(Height-margin,y))-y);
        fit=false;Invalidate();return true;
    }
    string StateFor(IEnumerable<string> keys){
        if(SuggestionState==null)return null;
        var states=new HashSet<string>(keys.Select(k=>SuggestionState(k)).Where(s=>!String.IsNullOrEmpty(s)));
        return new[]{"需要重新检查","待确认","已确认，待应用","暂不采用"}.FirstOrDefault(states.Contains);
    }
    bool Highlights(IEnumerable<string> keys){return HighlightedSuggestionKeys.Count>0&&keys.Any(HighlightedSuggestionKeys.Contains);}
    string EdgeState(string id){
        if(SuggestionState!=null&&Model.IsReplacementTargetEdge(id)){
            if(Model.ReplacementKeysForEdge(id).Any(k=>{string s=SuggestionState(k);return s!=null&&s!="暂不采用";}))return "待替换";
            var replaced=new HashSet<string>(Model.ReplacementKeysForEdge(id));return StateFor(Model.SuggestionKeysForEdge(id).Where(k=>!replaced.Contains(k)));
        }
        return StateFor(Model.SuggestionKeysForEdge(id));
    }
    static DashStyle StateDash(string state){
        return state=="需要重新检查"?DashStyle.DashDot:state=="待确认"?DashStyle.Dash:state=="暂不采用"||state=="待替换"?DashStyle.Dot:DashStyle.Solid;
    }
    public void Fit(){fit=true;Invalidate();}
    public void ScaleBy(float factor,Point p){
        PointF w=World(p);Zoom=Math.Max(.01f,Math.Min(2.8f,Zoom*factor));origin=new PointF(p.X-w.X*Zoom,p.Y-w.Y*Zoom);fit=false;Invalidate();
    }
    PointF World(Point p){return new PointF((p.X-origin.X)/Zoom,(p.Y-origin.Y)/Zoom);}
    ScopedLayout ActiveView(bool edit=false){return Model.Layout.View(Mode,Scope,Model.viewContext,edit);}
    bool SavedPosition(string parent,string id,out int[] position){
        var positions=ActiveView().positions;string old;
        if(positions.TryGetValue(parent+"/"+id,out position))return true;
        return Model.legacyDisplayIds.TryGetValue(id,out old)&&positions.TryGetValue(parent+"/"+old,out position);
    }
    bool Folded(string id){return ActiveView().folded.Contains(id);}
    public void ToggleFold(string id){
        if(Model.Children(id).Count==0)return;
        var folded=ActiveView(true).folded;if(folded.Contains(id))folded.Remove(id);else folded.Add(id);
        routeDirty=true;if(OnViewChanged!=null)OnViewChanged();Invalidate();
    }
    IList<string> OrderedChildren(string parent){
        var children=Model.Children(parent);
        if(children.Count<2)return children;
        var incoming=children.ToDictionary(id=>id,id=>new HashSet<string>());
        foreach(var edge in Model.Links.edges.Where(e=>e.dimension==Mode&&e.MatchesReview()&&e.review.direction=="单向")){
            string a=edge.from.node,b=edge.to.node;
            while(a!=null&&!incoming.ContainsKey(a))a=Model.Items[a].Parent;
            while(b!=null&&!incoming.ContainsKey(b))b=Model.Items[b].Parent;
            if(a!=null&&b!=null&&a!=b)incoming[b].Add(a);
        }
        var sorted=new List<string>();var rest=children.ToList();
        while(rest.Count>0){
            int i=rest.FindIndex(id=>incoming[id].Count==0);
            if(i<0){sorted.AddRange(rest);break;} // Feedback loops retain their project order.
            string idToPlace=rest[i];rest.RemoveAt(i);sorted.Add(idToPlace);
            foreach(var waiting in rest)incoming[waiting].Remove(idToPlace);
        }return sorted;
    }
    Box Arrange(string id){
        var item=Model.Items[id];var b=new Box{Id=id,Name=item.Part.name,SuggestionState=StateFor(Model.SuggestionKeysForNode(id))};boxes.Add(id,b);
        foreach(var pin in portRows[id]){if(pin.OnRight)b.RightPorts++;else b.LeftPorts++;}
        b.Files=DocumentsFor==null?new List<LayerLiterature>():DocumentsFor(id);
        b.Shown=expandedFiles.Contains(id)?b.Files.Count:0;
        int header=TitleH+b.FileHeight+5,head=header+Math.Max(b.LeftPorts,b.RightPorts)*PinPitch;
        float width=b.LeftPorts*b.RightPorts>0?190:145,height=head+8;
        foreach(var pin in portRows[id].Where(p=>p.Projected)){
            int measured=TextRenderer.MeasureText(PinCaption(pin),regular).Width+StripWidth(Inks(pin.Port))+20;
            width=Math.Max(width,Math.Min(320,measured)*(b.LeftPorts*b.RightPorts>0?2:1));
        }
        int titleWidth=TextRenderer.MeasureText(b.Name,title,Size.Empty,TextFormatFlags.NoPrefix|TextFormatFlags.NoPadding|TextFormatFlags.SingleLine).Width;
        width=Math.Max(width,titleWidth+8+StripWidth(Inks(item.Part))+(Model.Children(id).Count>0?34:14));
        if(b.SuggestionState!=null)width=Math.Max(width,TextRenderer.MeasureText(b.SuggestionState,small).Width+90+StripWidth(Inks(item.Part)));
        for(int i=0;i<b.Shown;i++){
            int measured=TextRenderer.MeasureText(b.Files[i].Label,small,Size.Empty,TextFormatFlags.NoPadding|TextFormatFlags.NoPrefix|TextFormatFlags.SingleLine).Width;
            width=Math.Max(width,Math.Min(208,measured+28));
        }
        if(ExpandedInView(id)){
            var sizes=new List<Box>();foreach(string ch in OrderedChildren(id).Where(IncludedInView))sizes.Add(Arrange(ch));
            if(sizes.Count>0){
                b.Rails=id==Scope;
                float left=22+(b.Rails?rails[0].Total:0),right=22+(b.Rails?rails[1].Total:0);
                float top=(b.Rails?header:head)+14;
                float best=float.MaxValue;PointF[] chosen=null;
                for(int cols=1;cols<=Math.Min(sizes.Count,12);cols++){
                    int rows=(sizes.Count+cols-1)/cols;
                    var cw=new float[cols];var rh=new float[rows];
                    for(int i=0;i<sizes.Count;i++){cw[i%cols]=Math.Max(cw[i%cols],sizes[i].R.Width+MarginFor(sizes[i].Id,false)+MarginFor(sizes[i].Id,true));rh[i/cols]=Math.Max(rh[i/cols],sizes[i].R.Height);}
                    const int gapX=56,gapY=38;
                    float w=left+cw.Sum()+gapX*(cols-1)+right,h=Math.Max(height,top+rh.Sum()+gapY*(rows-1)+18);
                    float cost=Math.Max(w/1.85f,h);
                    if(cost>=best)continue;
                    best=cost;chosen=new PointF[sizes.Count];float y=top;
                    for(int row=0;row<rows;row++){float x=left;for(int col=0;col<cols&&row*cols+col<sizes.Count;col++){
                        int i=row*cols+col;chosen[i]=new PointF(x+MarginFor(sizes[i].Id,false),y);x+=cw[col]+gapX;}y+=rh[row]+gapY;}
                }
                if(Mode=="示意图"&&sizes.Count<=10)chosen=OverviewPositions(id,sizes,left,top)??chosen;
                if(b.Rails&&b.LeftPorts>0){
                    foreach(var child in sizes){
                        int[] saved;
                        if(SavedPosition(id,child.Id,out saved))
                            b.ChildOffsetX=Math.Max(b.ChildOffsetX,left+MarginFor(child.Id,false)-saved[0]);
                    }
                }
                for(int i=0;i<sizes.Count;i++){
                    var child=sizes[i];PointF at=chosen[i];int[] pos;
                    if(SavedPosition(id,child.Id,out pos))
                        at=new PointF(pos[0]+b.ChildOffsetX,Math.Max((b.Rails?header:head)+5,pos[1]));
                    child.R=new RectangleF(at,child.R.Size);b.Kids.Add(child);
                    width=Math.Max(width,child.R.Right+MarginFor(child.Id,true)+right);height=Math.Max(height,child.R.Bottom+18);
                }
            }
        }
        b.R=new RectangleF(0,0,width,height);return b;
    }
    void Place(Box b,float x,float y){
        b.R=new RectangleF(b.R.X+x,b.R.Y+y,b.R.Width,b.R.Height);visible.Add(b);
        int left=0,right=0;foreach(var pin in portRows[b.Id]){
            bool r=pin.OnRight;int row=r?right++:left++;
            float px=r?b.R.Right:b.R.Left;if(b.Rails)px+=r?-rails[1].TextWidth:rails[0].TextWidth;
            pin.P=new PointF(px,b.R.Top+TitleH+b.FileHeight+10+PinPitch*row);pin.Right=b.Rails?!r:r;pins.Add(pin);
        }
        foreach(var k in b.Kids)Place(k,b.R.X,b.R.Y);
    }
    void DrawText(Graphics g,string s,Font f,Color c,RectangleF r,bool alignRight=false){
        // At overview scale these glyphs are smaller than a legible character.
        if(f.Size*Zoom<5*DeviceDpi/96f)return;
        if(fontZoom!=Zoom){ClearDisplayFonts();fontZoom=Zoom;}
        Font native;if(!displayFonts.TryGetValue(f,out native)){native=new Font(f.FontFamily,Math.Max(1,f.Size*Zoom),f.Style,GraphicsUnit.Pixel);displayFonts.Add(f,native);}
        var rect=Rectangle.Round(new RectangleF(origin.X+r.X*Zoom,origin.Y+r.Y*Zoom,r.Width*Zoom,r.Height*Zoom));
        var state=g.Save();try{g.ResetTransform();TextRenderer.DrawText(g,s,native,rect,c,
            TextFormatFlags.NoPrefix|TextFormatFlags.NoPadding|TextFormatFlags.EndEllipsis|TextFormatFlags.SingleLine|TextFormatFlags.VerticalCenter|
            (alignRight?TextFormatFlags.Right:TextFormatFlags.Left));}finally{g.Restore(state);}
    }
    Box HitFileRow(PointF world,out int row){
        var box=visible.LastOrDefault(b=>b.R.Contains(world));
        row=box==null?-1:(int)Math.Floor((world.Y-box.R.Top-TitleH)/FileRowHeight);
        return box!=null&&row>=0&&row<box.FileRows&&box.FileRow(row).Contains(world)?box:null;
    }
    void DrawFiles(Graphics g,Box box){
        var link=Color.FromArgb(32,96,77);
        using(var border=new Pen(Color.FromArgb(99,146,127)))
        for(int i=0;i<box.FileRows;i++){
            var row=box.FileRow(i);bool more=i==box.Shown;
            if(more){
                DrawText(g,box.Shown==box.Files.Count?"收起资料":"资料 "+box.Files.Count+" 份 · 展开",small,link,row);
                continue;
            }
            var file=box.Files[i];
            float x=row.Left+3,y=row.Top+2;
            g.DrawRectangle(border,x,y,9,12);g.DrawLine(border,x+2,y+4,x+7,y+4);g.DrawLine(border,x+2,y+7,x+6,y+7);
            DrawText(g,file.Label,small,file.Path==null?Muted:link,new RectangleF(row.X+19,row.Y,row.Width-19,row.Height));
        }
    }
    void DrawBox(Graphics g,Box b){
        var r=b.R;bool group=Model.Children(b.Id).Count>0,selected=Selected==b.Id||Highlights(Model.SuggestionKeysForNode(b.Id));
        using(var fill=new SolidBrush(group?Color.FromArgb(240,242,240):Color.FromArgb(252,252,251)))g.FillRectangle(fill,r);
        using(var pen=new Pen(selected?Color.FromArgb(47,109,96):Color.FromArgb(169,178,174),selected?2:1){DashStyle=StateDash(b.SuggestionState)})g.DrawRectangle(pen,r.X,r.Y,r.Width,r.Height);
        if(PickableNode!=null&&PickableNode(b.Id))using(var pen=new Pen(Color.FromArgb(47,109,96),1.5f){DashStyle=DashStyle.Dot}){
            var target=r;target.Inflate(3,3);g.DrawRectangle(pen,target.X,target.Y,target.Width,target.Height);
        }
        using(var fill=new SolidBrush(group?Color.FromArgb(226,231,227):Color.FromArgb(235,238,236)))g.FillRectangle(fill,r.X+1,r.Y+1,r.Width-2,TitleH-1);
        var inks=Inks(Model.Items[b.Id].Part);int strip=StripWidth(inks);
        var header=new RectangleF(r.X+8,r.Y+1,r.Width-(group?34:14),21);
        DrawText(g,b.Name,title,Ink,header);
        Mention occurrence;bool role=Model.displayMentions.TryGetValue(b.Id,out occurrence);
        var decision=role?Model.Decision(occurrence.id):null;
        string category=Model.Items[b.Id].Part.category;
        string identity=(role?"资料角色"+(Model.independentRoles.Contains(b.Id)?"":" · "+Model.IdentityStatus(occurrence,decision)):"对象")+" #"+Project.ShortId(role?occurrence.id:b.Id);
        string canonical;if(Model.canonicalTargets.TryGetValue(b.Id,out canonical))identity="对象 #"+Project.ShortId(canonical)+" · 层外";
        if(!String.IsNullOrWhiteSpace(category)&&category!="未指定")identity+=" · "+category;
        if(Model.evidenceStatus.Stale(Model.Items[b.Id].Part.literature))identity="原件过期 · "+identity;
        if(b.SuggestionState!=null)identity=b.SuggestionState+" · "+identity;
        DrawText(g,identity,small,Muted,new RectangleF(header.X,header.Bottom,Math.Max(1,header.Width-strip),16));
        DrawBadges(g,inks,new RectangleF(header.Right-strip,header.Bottom,strip,16),false,0);
        DrawFiles(g,b);
        if(group&&Scope==Model.RootId)DrawText(g,Folded(b.Id)?"＋":"－",regular,Muted,new RectangleF(r.Right-23,r.Y+1,19,TitleH-1));
        else if(group&&b.Id!=Scope)DrawText(g,"›",regular,Muted,new RectangleF(r.Right-23,r.Y+1,19,TitleH-1));
        int left=0,right=0;foreach(var pin in portRows[b.Id]){
            bool side=pin.OnRight;int row=side?right++:left++;
            float col=b.Rails?rails[side?1:0].TextWidth:b.LeftPorts*b.RightPorts>0?r.Width/2:r.Width;
            TaggedLabel(g,(Model.evidenceStatus.Stale(pin.Port.sources)?"! ":"")+PinCaption(pin),Inks(pin.Port),regular,Muted,new RectangleF(side?r.Right-col+8:r.Left+8,r.Y+TitleH+b.FileHeight+2+row*PinPitch,col-16,PinPitch),side);
        }
        if(!group&&left+right==0&&b.Files.Count==0)DrawText(g,"当前图类型下没有端口",small,Muted,new RectangleF(r.X+8,r.Y+TitleH,r.Width-16,13));
    }
    PointF[] Route(Pin a,Pin b){bool resolved;return Route(a,b,out resolved);}
    PointF[] Route(Pin a,Pin b,out bool resolved){
        var obstacles=new List<RectangleF>();
        foreach(var box in visible){
            // Paths enter enclosing groups through the body; the title strip stays clear.
            bool ancestor=(a.Host!=null&&a.Host!=box.Id&&Model.Below(a.Host,box.Id))||(b.Host!=null&&b.Host!=box.Id&&Model.Below(b.Host,box.Id));
            var r=box.R;if(ancestor||box.Rails)r.Height=TitleH+box.FileHeight+(box.Rails?0:5+PinPitch*Math.Max(box.LeftPorts,box.RightPorts));
            var aExit=new PointF(a.P.X+(a.Right?PortLead(a):-PortLead(a)),a.P.Y);
            var bExit=new PointF(b.P.X+(b.Right?PortLead(b):-PortLead(b)),b.P.Y);
            if(box.Id!=a.Host&&OrthogonalRouter.TouchesBody(new[]{a.P,aExit},r)||
               box.Id!=b.Host&&OrthogonalRouter.TouchesBody(new[]{b.P,bExit},r)){
                resolved=false;return new[]{a.P,aExit,bExit,b.P};
            }
            r.Inflate(6,6);obstacles.Add(r);
            if(box.Rails){
                for(int side=0;side<2;side++){
                    var rail=rails[side];if(rail.TextWidth==0)continue;
                    float width=rail.TextWidth+rail.ReturnWidth;
                    obstacles.Add(new RectangleF(side==0?box.R.Left:box.R.Right-width,box.R.Top,width,box.R.Height));
                }
            }
        }
        obstacles.AddRange(labelAreas);
        return OrthogonalRouter.FindChecked(a.P,a.Right,b.P,b.Right,obstacles,tracks,out resolved,PortLead(a),PortLead(b));
    }
    float PortLead(Pin pin){
        if(!rootBox.Rails||pin.E==null||pin.Host!=Scope)return 12;
        if(pin.Projected)return rails[pin.Right?0:1].ReturnWidth+12;
        float lead;return portLeads.TryGetValue(pin.E.port,out lead)?lead:rails[pin.Right?0:1].ReturnWidth+12;
    }
    protected override void OnDpiChangedAfterParent(EventArgs e){
        base.OnDpiChangedAfterParent(e);Fit();
    }
    static bool SameNet(Edge edge,Edge selected){
        if(selected==null||edge.dimension!=Project.Electric||!edge.MatchesReview()||!selected.MatchesReview())return false;
        var a=edge.review;var b=selected.review;
        return a.relationType=="同网连接"&&b.relationType=="同网连接"&&a.carrier==b.carrier&&
            a.variant==b.variant&&a.condition==b.condition&&
            (edge.from.Same(selected.from)||edge.from.Same(selected.to)||edge.to.Same(selected.from)||edge.to.Same(selected.to));
    }
    float WireUnit(float pixel){return Math.Max(TraceStyle.Width[appearance],1.05f*pixel);}
    float StrokeWidth(Trace trace,float pixel){
        if(trace.Bands.Length<2)return WireUnit(pixel);
        // Reserve two readable lanes at overview scale and cap the envelope on crowded nets.
        return Math.Max(WireUnit(pixel),Math.Min(4,trace.Bands.Length)*1.6f*Math.Max(1,pixel));
    }
    static Pen WirePen(Color color,float width,bool projected,float unit,string state=null){
        var pen=new Pen(color,width);
        if(state!=null)pen.DashStyle=StateDash(state);
        else if(projected)pen.DashPattern=new[]{3*unit/width,unit/width};
        return pen;
    }
    void PaintWireCasings(Graphics g,IEnumerable<Trace> strokes){
        if(appearance!=2)return;
        float pixel=DeviceDpi/(96f*Zoom);
        foreach(var t in strokes)
            using(var casing=WirePen(Color.FromArgb(221,244,255),StrokeWidth(t,pixel)+2*pixel,t.Projected,WireUnit(pixel),EdgeState(t.Edge.id)))
                g.DrawPath(casing,paths[t.Edge.id]);
    }
    void PaintWire(Graphics g,Trace trace,bool net){
        var edge=trace.Edge;string state=EdgeState(edge.id);
        bool selected=edge.id==EdgeId||Highlights(Model.SuggestionKeysForEdge(edge.id));
        float pixel=DeviceDpi/(96f*Zoom);
        float unit=WireUnit(pixel),width=StrokeWidth(trace,pixel);
        var path=paths[edge.id];var bands=trace.Bands;
        if(trace.Unresolved){
            using(var pen=new Pen(selected?SelectionShadow:Ink,1.5f*pixel)){
                foreach(var end in new[]{edge.from,edge.to}){
                    var pin=Locate(end);float size=3*pixel;
                    float x=pin.P.X+(pin.Right?1:-1)*(size+5*pixel),y=pin.P.Y;
                    g.DrawLine(pen,x-size,y-size,x+size,y+size);g.DrawLine(pen,x-size,y+size,x+size,y-size);
                    DrawText(g,"待布线",small,Ink,new RectangleF(pin.P.X+(pin.Right?6:-64),pin.P.Y-16,60,14));
                }
            }
            return;
        }
        bool dim=EdgeId!=null&&!selected&&!net&&edge.id!=hoverEdge||(state=="暂不采用"||state=="待替换")&&!selected&&edge.id!=hoverEdge;
        Color baseInk=bands.Length==0?WireColor:bands[0];
        Color ink=edge.id==hoverEdge&&!selected?Color.Blue:net||selected&&appearance!=0?TraceStyle.Focus[appearance]:baseInk;
        if(dim)ink=Color.FromArgb(95,ink);
        if(selected)using(var halo=WirePen(SelectionShadow,width+4*pixel,trace.Projected,unit,state))g.DrawPath(halo,path);
        if(bands.Length>1&&(net||edge.id==hoverEdge||selected&&appearance!=0))
            using(var focus=WirePen(ink,width+2*pixel,trace.Projected,unit,state))g.DrawPath(focus,path);
        using(var pen=WirePen(ink,width,trace.Projected,unit,state)){
            if(bands.Length<2)g.DrawPath(pen,path);
            else for(int i=0;i<bands.Length;i++){
                pen.Color=dim?Color.FromArgb(95,bands[i]):bands[i];
                SourceInk.DrawBand(g,path,pen,i,bands.Length);
            }
        }
        if(edge.MatchesReview()&&(edge.review.direction=="单向"||Mode=="示意图"&&edge.review.direction=="双向")){
            using(var pen=new Pen(ink,unit)){
                var line=trace.Line;pen.CustomEndCap=flowArrow;
                DrawArrow(g,pen,line[line.Length-2],line[line.Length-1]);
                if(edge.review.direction=="双向")DrawArrow(g,pen,line[1],line[0]);
            }
        }
        if(edge.review!=null&&Model.evidenceStatus.Stale(edge.review.sources)&&trace.Line.Length>0){var p=trace.Line[0];DrawText(g,"!",small,Ink,new RectangleF(p.X+4,p.Y-14,12,14));}
        if(trace.Label!=null)DrawText(g,trace.Label,small,ink,trace.LabelArea,!trace.Local.Right);
    }
    void PaintSuggestionLabels(Graphics g){
        suggestionLabels.Clear();if(SuggestionState==null)return;
        var occupied=labelAreas.Concat(traces.Values.Where(t=>t.Summary!=null).Select(t=>t.SummaryArea)).ToList();
        foreach(var box in visible){
            var area=box.R;if(box.Kids.Count>0)area.Height=TitleH+box.FileHeight+(box.Rails?0:PinPitch*Math.Max(box.LeftPorts,box.RightPorts));
            occupied.Add(area);
            if(box.Rails)for(int side=0;side<2;side++)if(rails[side].TextWidth>0)
                occupied.Add(new RectangleF(side==0?box.R.Left:box.R.Right-rails[side].TextWidth,box.R.Top,rails[side].TextWidth,box.R.Height));
        }
        foreach(var trace in traces.Values.OrderByDescending(t=>t.Edge.id==EdgeId)){
            string state=EdgeState(trace.Edge.id);if(state==null||trace.Unresolved)continue;
            float width=TextRenderer.MeasureText(state,small,Size.Empty,TextFormatFlags.NoPrefix|TextFormatFlags.NoPadding|TextFormatFlags.SingleLine).Width+8;
            var candidates=new List<RectangleF>();
            foreach(int i in Enumerable.Range(1,trace.Line.Length-1).OrderByDescending(k=>Math.Abs(trace.Line[k].X-trace.Line[k-1].X))){
                var a=trace.Line[i-1];var b=trace.Line[i];
                if(a.Y==b.Y&&Math.Abs(a.X-b.X)>=width+8){
                    candidates.Add(new RectangleF((a.X+b.X-width)/2,a.Y+3,width,14));
                    candidates.Add(new RectangleF((a.X+b.X-width)/2,a.Y-17,width,14));
                }else if(a.X==b.X&&Math.Abs(a.Y-b.Y)>=20){
                    candidates.Add(new RectangleF(a.X+4,(a.Y+b.Y-14)/2,width,14));
                    candidates.Add(new RectangleF(a.X-width-4,(a.Y+b.Y-14)/2,width,14));
                }
            }
            foreach(var area in candidates){
                if(occupied.Any(r=>r.IntersectsWith(area))||traces.Values.Any(t=>t!=trace&&!t.Unresolved&&OrthogonalRouter.TouchesBody(t.Line,area)))continue;
                suggestionLabels[trace.Edge.id]=area;occupied.Add(area);
                using(var fill=new SolidBrush(BackColor))g.FillRectangle(fill,area);
                DrawText(g,state,small,Muted,new RectangleF(area.X+3,area.Y,area.Width-6,area.Height));break;
            }
        }
    }
    static void DrawArrow(Graphics g,Pen pen,PointF previous,PointF end){
        float dx=Math.Sign(end.X-previous.X),dy=Math.Sign(end.Y-previous.Y);
        g.DrawLine(pen,end.X-dx*.5f,end.Y-dy*.5f,end.X,end.Y);
    }
    protected override void OnPaint(PaintEventArgs e){
        base.OnPaint(e);if(Model==null||Width<4||Height<4)return;
        var g=e.Graphics;g.SmoothingMode=SmoothingMode.AntiAlias;g.TextRenderingHint=TextRenderingHint.ClearTypeGridFit;
        if(sourceKey.LinksAtBuild!=Model.Links)sourceKey=new SourceKey(Model,sourceKey);
        if(routeDirty||rootBox==null||lastLinks!=Model.Links){boxes.Clear();visible.Clear();pins.Clear();PrepareProjection();PrepareLabels();PlanRails();rootBox=Arrange(Scope);Place(rootBox,0,0);}
        if(fit){float dpi=DeviceDpi/96f;Zoom=Math.Max(.01f,Math.Min(1.32f*dpi,Math.Min((Width-58f*dpi)/rootBox.R.Width,(Height-58f*dpi)/rootBox.R.Height)));origin=new PointF((Width-rootBox.R.Width*Zoom)/2,(Height-rootBox.R.Height*Zoom)/2);fit=false;}
        using(var dots=new SolidBrush(Color.FromArgb(212,219,214))){for(int x=(int)origin.X%18;x<Width;x+=18)for(int y=(int)origin.Y%18;y<Height;y+=18)g.FillRectangle(dots,x,y,1,1);}
        g.TranslateTransform(origin.X,origin.Y);g.ScaleTransform(Zoom,Zoom);
        var viewport=new RectangleF(-origin.X/Zoom,-origin.Y/Zoom,Width/Zoom,Height/Zoom);
        foreach(var b in visible)if(viewport.IntersectsWith(b.R))DrawBox(g,b);
        bool reroute=routeDirty||lastLinks!=Model.Links;if(reroute)BuildTraces();
        if(reroute){BuildPaths();if(SourcesChanged!=null)SourcesChanged(
            visible.Where(b=>b.Id!=Model.RootId||Model.Items[b.Id].Part.nameSources!=null).SelectMany(b=>Inks(Model.Items[b.Id].Part))
            .Concat(pins.SelectMany(p=>Inks(p.Port)))
            .Concat(traces.Values.SelectMany(t=>Inks(t.Edge))));}
        PaintWireCasings(g,traces.Values);
        var selectedEdge=Model.Links.edges.Find(x=>x.dimension==Mode&&x.id==EdgeId);
        var front=new List<Trace>();
        foreach(var trace in traces.Values){
            var edge=trace.Edge;
            if(edge==selectedEdge||edge.id==hoverEdge||SameNet(edge,selectedEdge)||Highlights(Model.SuggestionKeysForEdge(edge.id)))front.Add(trace);
            else PaintWire(g,trace,false);
        }
        foreach(var t in front.OrderBy(t=>t.Edge==selectedEdge?2:t.Edge.id==hoverEdge?1:0))
            PaintWire(g,t,SameNet(t.Edge,selectedEdge));
        foreach(var t in traces.Values.Where(t=>t.Summary!=null))DrawText(g,t.Summary,small,Ink,t.SummaryArea);
        PaintSuggestionLabels(g);
        routeDirty=false;lastLinks=Model.Links;
        foreach(var dot in junctions)DrawJunction(g,dot);
        foreach(var p in pins){
            int degree;bool shared=!p.Projected&&uses.TryGetValue(p,out degree)&&degree>1;
            if(shared)DrawJunction(g,p.P);
            else{
                float r=start!=null&&start.Same(p.E)?5:2.6f;
                var portInk=Inks(p.Port);
                using(var f=new SolidBrush(Color.White))using(var pen=new Pen(portInk.Length==0?WireColor:portInk[0].Color,1.35f)){
                    g.FillEllipse(f,p.P.X-r,p.P.Y-r,r*2,r*2);g.DrawEllipse(pen,p.P.X-r,p.P.Y-r,r*2,r*2);}
            }
            bool picked=SelectedPort!=null&&SelectedPort.Same(p.E)||Highlights(Model.SuggestionKeysForPort(p.E)),pickable=PickablePort!=null&&PickablePort(p.E);
            if(picked||pickable){float r=shared?8:6;using(var pen=new Pen(Color.FromArgb(47,109,96),1.7f){DashStyle=picked?DashStyle.Solid:DashStyle.Dot})g.DrawEllipse(pen,p.P.X-r,p.P.Y-r,r*2,r*2);}
        }
        if(dragTarget.HasValue&&dragging!=null&&boxes.ContainsKey(dragging)){
            var bounds=boxes[dragging].R;bounds.Offset(dragTarget.Value.X-dragPos.X,dragTarget.Value.Y-dragPos.Y);
            using(var pen=new Pen(Ink,Math.Max(1f,1f/Zoom)){DashStyle=DashStyle.Dash})g.DrawRectangle(pen,bounds.X,bounds.Y,bounds.Width,bounds.Height);
        }
        if(start!=null){var a=Locate(start);var b=HitPin(cursor)??new Pin{P=cursor,Right=a!=null&&!a.Right};if(a!=null)using(var path=OrthogonalRouter.Chamfered(Route(a,b)))using(var pen=new Pen(WireColor,2){DashStyle=DashStyle.Dash})g.DrawPath(pen,path);}
    }
    Pin HitPin(PointF w){float best=(float)Math.Pow(Math.Min(PinPitch*.47f,8*DeviceDpi/(96f*Zoom)),2);Pin hit=null;
        foreach(var p in pins){float dx=p.P.X-w.X,dy=p.P.Y-w.Y,d=dx*dx+dy*dy;if(d<best){best=d;hit=p;}}return hit;}
    string HitEdge(PointF w){
        foreach(var label in suggestionLabels)if(label.Value.Contains(w))return label.Key;
        foreach(var t in traces.Values)if(t.Summary!=null&&t.SummaryArea.Contains(w))return t.Edge.id;
        foreach(var t in traces.Values)if(t.Label!=null&&t.LabelArea.Contains(w))return t.Edge.id;
        foreach(float tolerance in new[]{3f,8f})using(var pen=new Pen(Color.Black)){
            if(EdgeId!=null&&paths.ContainsKey(EdgeId)&&StrokeHit(EdgeId,w,pen,tolerance))return EdgeId;
            foreach(var k in paths.Keys)if(StrokeHit(k,w,pen,tolerance))return k;
        }
        return null;
    }
    bool StrokeHit(string id,PointF point,Pen probe,float tolerance){
        float pixel=DeviceDpi/(96f*Zoom);
        probe.Width=Math.Max(tolerance*pixel,StrokeWidth(traces[id],pixel));
        return paths[id].IsOutlineVisible(point,probe);
    }
    void SelectOne(string id,string edge){SelectedPort=null;Selected=id;EdgeId=edge;if(OnSelect!=null)OnSelect(id,edge);Invalidate();}
    public void SelectPort(End end){
        if(Model==null||end==null||!Model.Items.ContainsKey(end.node)||!Model.Items[end.node].Part.ports.Any(p=>p.id==end.port))return;
        bool selectingOwner=PickableNode!=null;Selected=end.node;EdgeId=null;
        if(OnSelect!=null)OnSelect(Selected,null);
        SelectedPort=new End{node=end.node,port=end.port};
        if(!selectingOwner&&OnPortSelect!=null)OnPortSelect(new End{node=end.node,port=end.port});Invalidate();
    }
    protected override bool ProcessCmdKey(ref System.Windows.Forms.Message msg,Keys keyData){
        if(keyData==Keys.Escape&&IsWiring){CancelWire();Say("已取消连线");return true;}
        if(keyData==Keys.Enter&&Model!=null){
            string id=SelectedPort==null?Selected:SelectedPort.node;
            if(id!=null&&Model.Items.ContainsKey(id)&&OnOpenModule!=null){CancelWire();OnOpenModule(id);return true;}
        }
        return base.ProcessCmdKey(ref msg,keyData);
    }
    protected override void OnMouseDoubleClick(MouseEventArgs e){
        base.OnMouseDoubleClick(e);if(Model==null||e.Button!=MouseButtons.Left||OnOpenModule==null)return;
        if(suppressNextDoubleClick){suppressNextDoubleClick=false;return;}
        var world=World(e.Location);int row;if(HitFileRow(world,out row)!=null)return;
        var pin=HitPin(world);
        if(pin!=null){CancelGesture();OnOpenModule(pin.E.node);return;}
        if(HitEdge(world)!=null)return;
        var box=visible.LastOrDefault(b=>b.R.Contains(world));if(box==null)return;
        if(Scope==Model.RootId&&Model.Children(box.Id).Count>0&&world.X>box.R.Right-26&&world.Y<box.R.Y+TitleH)return;
        CancelGesture();OnOpenModule(box.Id);
    }
    protected override void OnMouseDown(MouseEventArgs e){
        base.OnMouseDown(e);if(Model==null)return;Focus();PointF w=World(e.Location);cursor=w;down=e.Location;moved=false;downOnPin=false;
        if(e.Button==MouseButtons.Right){CancelWire();Say("已取消连线");return;}
        if(e.Button==MouseButtons.Middle){panning=true;panStart=origin;Capture=true;return;}
        if(e.Button!=MouseButtons.Left)return;
        if(e.Clicks==1)suppressNextDoubleClick=PickableNode!=null||PickablePort!=null;
        var pin=HitPin(w);
        if(pin!=null){
            if(start!=null){
                if(pin.Projected&&!PortSelectionOnly){Say("请先进入这个端口所属的对象，再修改连线。");return;}
                if(!start.Same(pin.E))FinishWire(pin.E);else CancelWire();return;
            }
            if(PortSelectionOnly||pin.Projected){SelectPort(pin.E);Say("已选中端口。双击或按 Enter 进入所属对象。");return;}
            var edge=Model.Links.edges.Find(x=>x.id==EdgeId);
            reconnect=null;if(edge!=null&&(edge.from.Same(pin.E)||edge.to.Same(pin.E))){
                movingStart=edge.from.Same(pin.E);reconnect=edge.id;start=movingStart?edge.to:edge.from;
            }else start=pin.E;
            if(CanEditWire!=null&&!CanEditWire(start,pin.E,reconnect)){
                CancelGesture();Say("这里不能编辑连线。请选择已保存在工程中的端口。");return;
            }
            downOnPin=true;Capture=true;Say("点击目标端口，或拖到目标端口。按 Esc 取消。");Invalidate();return;
        }
        if(start!=null){CancelWire();Say("已取消连线");return;}
        int row;var documentBox=HitFileRow(w,out row);
        if(e.Button==MouseButtons.Left&&documentBox!=null){
            if(e.Clicks>1)return;
            pressedFileOwner=documentBox.Id;pressedFile=row<documentBox.Shown?documentBox.Files[row]:null;Capture=true;return;
        }
        string line=HitEdge(w);if(line!=null){
            string message="已选中连线。";
            if(traces[line].Label==null||!traces[line].LabelArea.Contains(w)){
                using(var probe=new Pen(Color.Black)){
                    var hits=paths.Keys.Where(id=>StrokeHit(id,w,probe,3)).ToList();
                    if(hits.Count>1){
                        int previous=hits.IndexOf(lastWire);
                        if(previous>=0&&EdgeId==lastWire&&Math.Abs(e.X-lastWireClick.X)+Math.Abs(e.Y-lastWireClick.Y)<=4)line=hits[(previous+1)%hits.Count];
                        message="此处有 "+hits.Count+" 条连线，再次点击可切换";
                    }
                }
            }
            var trace=traces[line];
            if(!PortSelectionOnly&&!trace.Projected&&CanEditWire!=null&&CanEditWire(trace.Edge.from,trace.Edge.to,line))message+=" 拖动端点可修改连接。";
            lastWire=line;lastWireClick=e.Location;var before=Model;SelectOne(null,line);if(Object.ReferenceEquals(before,Model))Say(message);return;
        }
        lastWire=null;
        var b=visible.LastOrDefault(k=>k.R.Contains(w));if(b==null){panning=true;panStart=origin;Capture=true;return;}
        var beforeSelection=Model;bool choosing=PickableNode!=null||PickablePort!=null;
        SelectOne(b.Id,null);
        if(choosing||!Object.ReferenceEquals(beforeSelection,Model))return;
        if(Scope==Model.RootId&&Model.Children(b.Id).Count>0&&w.X>b.R.Right-26&&w.Y<b.R.Y+TitleH){ToggleFold(b.Id);return;}
        if(e.Button!=MouseButtons.Left||b.Id==Scope)return;
        Capture=true;
        if(w.Y<b.R.Y+TitleH){dragging=b.Id;var parent=boxes[Model.Items[b.Id].Parent];dragPos=new PointF(b.R.X-parent.R.X-parent.ChildOffsetX,b.R.Y-parent.R.Y);}
    }
    void FinishWire(End end){
        if(start==null||end==null)return;
        if(CanEditWire!=null&&!CanEditWire(start,end,reconnect)){Say("这个端口不能作为当前连接的目标，请重新选择，或按 Esc 取消。");return;}
        var begin=start;var edge=reconnect;var first=movingStart;CancelGesture();if(OnWire!=null)OnWire(begin,end,edge,first);
    }
    protected override void OnMouseMove(MouseEventArgs e){
        base.OnMouseMove(e);if(Model==null)return;cursor=World(e.Location);float dx=e.X-down.X,dy=e.Y-down.Y;
        if(Math.Abs(dx)+Math.Abs(dy)>4)moved=true;
        if(panning){origin=new PointF(panStart.X+dx,panStart.Y+dy);Invalidate();return;}
        if(dragging!=null&&moved){dragTarget=new Point(Math.Max(8,8*(int)Math.Round((dragPos.X+dx/Zoom)/8)),
            Math.Max(8,8*(int)Math.Round((dragPos.Y+dy/Zoom)/8)));Invalidate();return;}
        if(start!=null){Invalidate();return;}
        int row;var box=HitFileRow(cursor,out row);
        var pin=HitPin(cursor);bool onPin=pin!=null;
        string hit=box==null&&!onPin?HitEdge(cursor):null;
        if(hoverEdge!=hit){hoverEdge=hit;Invalidate();}
        string tip=box!=null&&row<box.Shown?(box.Files[row].Path??("原件缺失 · "+box.Files[row].FileName)):"";
        if(onPin){var port=pin.Port;tip=EndpointPath(pin.E)+" / "+PortReference(port)+(pin.ShowId?" ["+pin.E.node+" / "+pin.E.port+"]":"")+(pin.Projected?"  ·  双击进入端口所属对象":"");
            string state=StateFor(Model.SuggestionKeysForPort(pin.E));if(state!=null)tip+="\n"+state;
            if(port.sources!=null)tip+="\n"+String.Join("\n",port.sources.Where(s=>s!=null).Select(s=>s.file+" · "+s.location).Distinct());}
        if(hit!=null){var edge=Model.Links.edges.Find(x=>x.id==hit);if(edge!=null){
            tip=edge.MatchesReview()?GraphNames.Caption(edge.name,edge.review.sources,Mode,Model.Registry.dimensions[Mode].types):edge.name;
            if(tip=="—"&&edge.MatchesReview())tip=edge.review.relationType;
            string state=EdgeState(edge.id);if(state!=null)tip+="\n"+state;
            if(Mode=="示意图"&&edge.OverviewText()!=tip)tip+="\n"+(String.IsNullOrWhiteSpace(edge.sketchNote)?"":"补充说明：")+edge.OverviewText();
            var docs=Inks(edge);if(docs.Length>0)tip+="\n"+String.Join("\n",docs.Select(d=>d.Code+" · "+d.Breakout));}}
        if(!onPin&&box==null&&hit==null){var body=visible.LastOrDefault(b=>b.R.Contains(cursor));if(body!=null&&cursor.Y<body.R.Y+TitleH){
            Mention mention;string canonical;
            string identity=Model.displayMentions.TryGetValue(body.Id,out mention)&&!Model.canonicalTargets.ContainsKey(body.Id)?"资料角色 #"+mention.id:
                "对象 #"+(Model.canonicalTargets.TryGetValue(body.Id,out canonical)?canonical:body.Id);
            tip=body.Name+"\n"+identity+(body.SuggestionState==null?"":"\n关联建议："+body.SuggestionState);
        }}
        if(fileTip.GetToolTip(this)!=tip)fileTip.SetToolTip(this,tip);
        Cursor=onPin||box!=null||hit!=null?Cursors.Hand:Cursors.Default;
    }
    protected override void OnMouseLeave(EventArgs e){base.OnMouseLeave(e);if(hoverEdge!=null){hoverEdge=null;Invalidate();}}
    protected override void OnMouseUp(MouseEventArgs e){
        base.OnMouseUp(e);if(downOnPin&&moved&&start!=null){var p=HitPin(World(e.Location));if(p!=null&&(!p.Projected||PortSelectionOnly)&&!p.E.Same(start))FinishWire(p.E);else CancelWire();}
        int row=-1;var box=pressedFileOwner!=null&&Capture&&!moved?HitFileRow(World(e.Location),out row):null;
        var file=box!=null&&row<box.Shown?box.Files[row]:null;
        bool activate=box!=null&&box.Id==pressedFileOwner&&file==pressedFile&&e.Button==MouseButtons.Left;
        pressedFileOwner=null;pressedFile=null;
        downOnPin=false;if(dragging!=null&&moved&&dragTarget.HasValue){
            string parent=Model.Items[dragging].Parent;ActiveView(true).positions[parent+"/"+dragging]=new[]{dragTarget.Value.X,dragTarget.Value.Y};
            routeDirty=true;Invalidate();if(OnViewChanged!=null)OnViewChanged();
        }dragTarget=null;dragging=null;panning=false;Capture=false;
        if(activate){
            if(file==null){if(!expandedFiles.Remove(box.Id))expandedFiles.Add(box.Id);routeDirty=true;Invalidate();}
            else if(OnDocument!=null)OnDocument(box.Id,file,e.Location);
        }
    }
    protected override void OnMouseWheel(MouseEventArgs e){base.OnMouseWheel(e);ScaleBy(e.Delta>0?1.12f:1/1.12f,e.Location);}
}
}
