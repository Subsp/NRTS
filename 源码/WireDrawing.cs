using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Linq;

namespace LayerDesk {
internal static class TraceStyle {
    internal static readonly string[] Names={"A  绿色连线","B  灰色细线","C  蓝色连线"};
    // Normal, emphasis and hover use KiCad and GitHub Primer light-theme tokens.
    internal static readonly Color[] Ink={Color.FromArgb(0,150,0),Color.FromArgb(31,35,40),Color.FromArgb(9,105,218)};
    internal static readonly Color[] Focus={Color.Magenta,Color.FromArgb(9,105,218),Color.FromArgb(154,103,0)};
    internal static readonly float[] Width={1.6f,1.3f,2.2f};
}
public partial class TopologyCanvas {
    int appearance;
    internal bool FullWires {get;private set;}
    internal void SetAppearance(int style){appearance=style;Invalidate();}
    internal int Appearance{get{return appearance;}}
    internal void ToggleFullWires(){FullWires=!FullWires;routeDirty=true;Invalidate();}
    class Trace {
        public Edge Edge; public PointF[] Line;public bool Projected,Unresolved;
        public Color[] Bands=Array.Empty<Color>();
        public Pin Local; public string Label; public RectangleF LabelArea;
        public string Summary; public RectangleF SummaryArea;
    }
    readonly Dictionary<string,Trace> traces=new Dictionary<string,Trace>();
    readonly Dictionary<Pin,int> uses=new Dictionary<Pin,int>();
    readonly Dictionary<string,string> tags=new Dictionary<string,string>();
    readonly Dictionary<string,End> tagLocals=new Dictionary<string,End>();
    readonly Dictionary<string,int> labelWidths=new Dictionary<string,int>();
    readonly Dictionary<string,int> west=new Dictionary<string,int>(),east=new Dictionary<string,int>();
    readonly List<RectangleF> labelAreas=new List<RectangleF>();
    int MarginFor(string id,bool right){int w;return (right?east:west).TryGetValue(id,out w)?w:0;}
    readonly HashSet<PointF> junctions=new HashSet<PointF>();
    const int LanePitch=12;
    readonly Dictionary<string,float> returnLanes=new Dictionary<string,float>(),portLeads=new Dictionary<string,float>();
    class PortRail {
        public float TextWidth,ReturnWidth,LeadWidth;
        public float Total{get{return TextWidth+LeadWidth;}}
    }
    readonly PortRail[] rails={new PortRail(),new PortRail()};
    void PlanRails(){
        returnLanes.Clear();portLeads.Clear();
        var edges=Model.Links.edges.Where(e=>e.dimension==Mode&&(e.from.node==Scope||e.to.node==Scope)
            &&Model.Below(e.from.node,Scope)&&Model.Below(e.to.node,Scope)).ToList();
        for(int side=0;side<2;side++){
            var rail=rails[side];rail.TextWidth=rail.ReturnWidth=rail.LeadWidth=0;
            var ports=portRows[Scope].Where(p=>p.OnRight==(side==1)).ToList();
            if(ports.Count==0)continue;
            var rows=new Dictionary<string,int>();
            for(int i=0;i<ports.Count;i++){
                var pin=ports[i];if(!pin.Projected)rows.Add(pin.E.port,i);
                var size=System.Windows.Forms.TextRenderer.MeasureText(TaggedText(PinCaption(pin),Inks(pin.Port)),regular,Size.Empty,System.Windows.Forms.TextFormatFlags.NoPadding|System.Windows.Forms.TextFormatFlags.NoPrefix|System.Windows.Forms.TextFormatFlags.SingleLine);
                rail.TextWidth=Math.Max(rail.TextWidth,Math.Min(pin.Projected?320:224,Math.Max(Rail,size.Width+20)));
            }
            var loops=edges.Where(e=>e.from.node==Scope&&e.to.node==Scope&&rows.ContainsKey(e.from.port)&&rows.ContainsKey(e.to.port)).ToList();
            var slots=new List<List<Edge>>();
            int labelRoom=MarginFor(Scope,side==0);
            foreach(var e in loops.OrderBy(e=>Math.Abs(rows[e.from.port]-rows[e.to.port])).ThenBy(e=>e.id,StringComparer.Ordinal)){
                int lo=Math.Min(rows[e.from.port],rows[e.to.port]),hi=Math.Max(rows[e.from.port],rows[e.to.port]);
                int slot=slots.FindIndex(used=>used.All(v=>Math.Max(rows[v.from.port],rows[v.to.port])<lo||Math.Min(rows[v.from.port],rows[v.to.port])>hi));
                if(slot<0){slot=slots.Count;slots.Add(new List<Edge>());}slots[slot].Add(e);
                returnLanes[e.id]=labelRoom+18+LanePitch*slot;
            }
            rail.ReturnWidth=labelRoom+(slots.Count==0?0:18+LanePitch*(slots.Count-1))+8;
            var outward=new HashSet<string>();
            foreach(var e in edges.Where(e=>!returnLanes.ContainsKey(e.id))){
                foreach(var end in new[]{e.from,e.to})if(end.node==Scope&&rows.ContainsKey(end.port))outward.Add(end.port);
            }
            int lane=0;
            foreach(var p in ports.Where(p=>!p.Projected&&outward.Contains(p.E.port))){
                float lead=rail.ReturnWidth+12+(outward.Count<4?0:LanePitch*(lane++%12));
                portLeads[p.E.port]=lead;rail.LeadWidth=Math.Max(rail.LeadWidth,lead);
            }
            rail.LeadWidth=Math.Max(rail.LeadWidth,rail.ReturnWidth);
        }
    }
    void CountTerminal(Pin pin){if(pin.E.port=="")return;int count;uses.TryGetValue(pin,out count);uses[pin]=count+1;}
    void PrepareLabels(){
        tags.Clear();tagLocals.Clear();labelWidths.Clear();west.Clear();east.Clear();
        var edges=Model.Links.edges.Where(e=>e.dimension==Mode&&Model.Below(e.from.node,Scope)&&Model.Below(e.to.node,Scope)).ToList();
        if(Mode==Project.Electric){
            int localCount=edges.Count;
            var nets=edges.Where(e=>e.MatchesReview()&&e.review.relationType=="同网连接"&&e.review.pathKind=="直接"&&
                !String.IsNullOrWhiteSpace(e.review.carrier)).Select(e=>new{Edge=e,Boundary=NetBoundary(e)}).Where(n=>n.Boundary!=null);
            // Match the actual boundary pin and configuration before abbreviating a repeated net.
            var groups=nets.GroupBy(n=>new{n.Boundary.port,n.Edge.review.carrier,n.Edge.review.condition,n.Edge.review.variant}).Where(g=>g.Count()>=(localCount>=12?2:3)).ToList();
            foreach(var group in groups){
                string name=group.Key.carrier;string shortName=name.Substring(name.LastIndexOf(':')+1);
                var netPort=Model.Items[Scope].Part.ports.First(p=>p.id==group.Key.port);
                var citations=netPort.sources??group.SelectMany(n=>n.Edge.review.sources??new List<EvidenceSource>()).ToList();
                if(!citations.Any(s=>s!=null&&GraphNames.InQuote(shortName,s.excerpt)))continue;
                if(groups.Any(other=>other.Key!=group.Key&&other.Key.carrier.Substring(other.Key.carrier.LastIndexOf(':')+1)==shortName))continue;
                int measured=System.Windows.Forms.TextRenderer.MeasureText(shortName,small,Size.Empty,
                    System.Windows.Forms.TextFormatFlags.NoPadding|System.Windows.Forms.TextFormatFlags.NoPrefix).Width+16;
                if(measured>116)continue; // A long unabridged identifier is clearer on the boundary in full wiring.
                int span=Math.Max(38,measured);labelWidths[shortName]=span;
                foreach(var n in group){
                    var edge=n.Edge;
                    tags[edge.id]=shortName;
                    var end=n.Boundary==edge.from?edge.to:edge.from;tagLocals[edge.id]=end;
                    bool right=Model.Items[end.node].Part.ports.First(p=>p.id==end.port).side=="right";
                    if(end.node==Scope)right=!right;
                    (right?east:west)[end.node]=Math.Max(MarginFor(end.node,right),span);
                }
            }
        }
    }
    End NetBoundary(Edge edge){
        bool both=edge.from.node==Scope&&edge.to.node==Scope;
        End boundary=null;
        foreach(var end in new[]{edge.from,edge.to}){
            if(end.node!=Scope)continue;
            var p=Model.Items[Scope].Part.ports.First(port=>port.id==end.port);
            if(p.terminalKind!="网络或边界"&&!(String.IsNullOrEmpty(p.terminalKind)&&p.name==edge.review.carrier))continue;
            if(both&&p.name!=edge.review.carrier)continue;
            if(boundary!=null)return null;
            boundary=end;
        }
        return boundary;
    }
    void BuildTraces(){
        traces.Clear();tracks.Clear();uses.Clear();labelAreas.Clear();
        foreach(var edge in viewEdges){
            var a=Locate(edge.from);var b=Locate(edge.to);
            var t=new Trace{Edge=edge,Projected=a.Projected||b.Projected,Bands=SourceInk.BandsFor(Inks(edge))};string label;
            if(!FullWires&&!t.Projected&&tags.TryGetValue(edge.id,out label)){
                t.Local=tagLocals[edge.id]==edge.from?a:b;t.Label=label;
                var p=t.Local.P;bool right=t.Local.Right;int span=labelWidths[label];
                t.Line=new[]{p,new PointF(p.X+(right?span:-span),p.Y)};
                t.LabelArea=new RectangleF(right?p.X+3:p.X-span,p.Y-15,span-3,14);
                if(labelAreas.Any(r=>r.IntersectsWith(t.LabelArea))||
                    visible.Any(box=>!Model.Below(t.Local.E.node,box.Id)&&box.R.IntersectsWith(t.LabelArea))){
                    t.Label=null;t.Local=null;t.Line=null;
                }else{labelAreas.Add(t.LabelArea);tracks.Add(t.Line);}
            }
            traces.Add(edge.id,t);
        }
        var all=traces.Values.ToList();
        foreach(var t in all.Where(item=>item.Line==null).OrderByDescending(item=>returnLanes.ContainsKey(item.Edge.id))){
            var a=Locate(t.Edge.from);var b=Locate(t.Edge.to);float lane;
            if(rootBox.Rails&&returnLanes.TryGetValue(t.Edge.id,out lane)){
                float x=a.P.X+(a.Right?lane:-lane);
                t.Line=new[]{a.P,new PointF(x,a.P.Y),new PointF(x,b.P.Y),b.P};
                if(visible.Any(box=>box.Id!=Scope&&OrthogonalRouter.TouchesBody(t.Line,box.R)))t.Line=null;
            }
            if(t.Line==null){bool resolved;t.Line=Route(a,b,out resolved);t.Unresolved=!resolved;}
            if(!t.Unresolved)tracks.Add(t.Line);
        }
        foreach(var trace in all.Where(t=>!t.Unresolved)){
            CountTerminal(Locate(trace.Edge.from));CountTerminal(Locate(trace.Edge.to));
        }
        if(Mode=="示意图")PlaceSummaries(all.Where(t=>!t.Unresolved).ToList());
        int failed=all.Count(t=>t.Unresolved);
        if(failed>0&&Message!=null)Message(failed+" 条关系缺少避障通路，端点处标记「待布线」。可移动对象后重试。");
    }
    void PlaceSummaries(List<Trace> all){
        var occupied=new List<RectangleF>();
        foreach(var box in visible){
            var r=box.R;
            if(box.Kids.Count>0)r.Height=TitleH+box.FileHeight+(box.Rails?0:PinPitch*Math.Max(box.LeftPorts,box.RightPorts));
            occupied.Add(r);
            if(box.Rails)for(int i=0;i<2;i++)if(rails[i].TextWidth>0)
                occupied.Add(new RectangleF(i==0?box.R.Left:box.R.Right-rails[i].TextWidth,box.R.Top,rails[i].TextWidth,box.R.Height));
        }
        foreach(var t in all){
            var caption=t.Edge.OverviewText();
            if(String.IsNullOrWhiteSpace(caption))continue;
            float width=Math.Min(200,System.Windows.Forms.TextRenderer.MeasureText(caption,small).Width+8);
            foreach(int i in Enumerable.Range(1,t.Line.Length-1).OrderByDescending(k=>Math.Abs(t.Line[k].X-t.Line[k-1].X))){
                var a=t.Line[i-1];var b=t.Line[i];float span=Math.Abs(a.X-b.X)-8;
                if(a.Y!=b.Y||span<Math.Min(52,width))continue;
                float w=Math.Min(width,span);var area=new RectangleF((a.X+b.X-w)/2,a.Y-16,w,14);
                if(occupied.Any(r=>r.IntersectsWith(area)))continue;
                t.Summary=caption;t.SummaryArea=area;occupied.Add(area);break;
            }
        }
    }
    // Follow a confirmed common endpoint only until its two drawn strokes diverge.
    // A later incidental crossing (even on the same net) has no junction there.
    static PointF? BranchPoint(PointF[] a,PointF[] b){
        PointF start=a[0],p=start;if(b[0]!=start)return null;
        int i=1,j=1;
        while(i<a.Length&&j<b.Length){
            if(a[i]==p){i++;continue;}if(b[j]==p){j++;continue;}
            int dx=Math.Sign(a[i].X-p.X),dy=Math.Sign(a[i].Y-p.Y);
            if(dx!=Math.Sign(b[j].X-p.X)||dy!=Math.Sign(b[j].Y-p.Y))return p==start?(PointF?)null:p;
            float da=Math.Max(Math.Abs(a[i].X-p.X),Math.Abs(a[i].Y-p.Y));
            float db=Math.Max(Math.Abs(b[j].X-p.X),Math.Abs(b[j].Y-p.Y));
            p=da<=db?a[i++]:b[j++];
        }return null;
    }
    void BuildPaths(){
        ClearPaths();junctions.Clear();
        var stems=new Dictionary<Pin,List<KeyValuePair<Edge,PointF[]>>>();
        foreach(var t in traces.Values){
            if(t.Unresolved){
                var stubs=new GraphicsPath();
                foreach(var end in new[]{t.Edge.from,t.Edge.to}){var p=Locate(end);stubs.StartFigure();stubs.AddLine(p.P,new PointF(p.P.X+(p.Right?6:-6),p.P.Y));}
                paths.Add(t.Edge.id,stubs);continue;
            }
            var path=OrthogonalRouter.Chamfered(t.Line);paths.Add(t.Edge.id,path);
            if(Mode!=Project.Electric||t.Projected||t.Local!=null)continue;
            foreach(var end in new[]{t.Edge.from,t.Edge.to}){
                var pin=pins.Find(p=>p.E.Same(end));int degree;if(pin==null||!uses.TryGetValue(pin,out degree)||degree<2)continue;
                var points=path.PathPoints;if(end==t.Edge.to)Array.Reverse(points);
                List<KeyValuePair<Edge,PointF[]>> earlier;
                if(!stems.TryGetValue(pin,out earlier))stems[pin]=earlier=new List<KeyValuePair<Edge,PointF[]>>();
                foreach(var other in earlier){
                    if(!SameNet(t.Edge,other.Key)&&(t.Edge.review!=null||other.Key.review!=null))continue;
                    var branch=BranchPoint(points,other.Value);
                    if(branch.HasValue&&Math.Abs(branch.Value.X-pin.P.X)+Math.Abs(branch.Value.Y-pin.P.Y)>=14)junctions.Add(branch.Value);
                }
                earlier.Add(new KeyValuePair<Edge,PointF[]>(t.Edge,points));
            }
        }
    }
    void DrawJunction(Graphics g,PointF p){
        float r=Math.Min(6.5f,Math.Max(4.8f,3.7f*DeviceDpi/(96f*Zoom)));
        using(var fill=new SolidBrush(sourceKey==null?WireColor:Color.FromArgb(44,54,60)))g.FillEllipse(fill,p.X-r,p.Y-r,2*r,2*r);
    }
}
}
