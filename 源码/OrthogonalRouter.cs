using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Linq;

namespace LayerDesk {
internal static class OrthogonalRouter {
    static float[] Nearby(SortedSet<float> coordinates,float a,float b){
        if(coordinates.Count<=16)return coordinates.ToArray();
        var keep=new HashSet<float>{coordinates.Min,coordinates.Max};
        foreach(float center in new[]{a,b,(a+b)/2})foreach(float t in coordinates.OrderBy(x=>Math.Abs(x-center)).Take(5))keep.Add(t);
        return keep.OrderBy(x=>x).ToArray();
    }
    // Candidate tracks run through the gap between ports and just outside object bounds.
    public static PointF[] Find(PointF start,bool startRight,PointF end,bool endRight,
        IList<RectangleF> obstacles,IList<PointF[]> routed,float startLead=12,float endLead=12) {
        bool resolved;return FindChecked(start,startRight,end,endRight,obstacles,routed,out resolved,startLead,endLead);
    }
    public static PointF[] FindChecked(PointF start,bool startRight,PointF end,bool endRight,IList<RectangleF> obstacles,IList<PointF[]> routed,out bool resolved,float startLead=12,float endLead=12) {
        resolved=true;
        var a=new PointF(start.X+(startRight?startLead:-startLead),start.Y);
        var b=new PointF(end.X+(endRight?endLead:-endLead),end.Y);
        float mid=(a.X+b.X)/2;
        var tracks=new SortedSet<float>{a.X,b.X};
        var levels=new SortedSet<float>{a.Y,b.Y};
        AddLanes(tracks,mid);AddLanes(levels,(a.Y+b.Y)/2);
        foreach(var box in obstacles){
            tracks.Add(box.Left);tracks.Add(box.Right);levels.Add(box.Top);levels.Add(box.Bottom);
            tracks.Add((float)Math.Floor(box.Left/8)*8-8);tracks.Add((float)Math.Ceiling(box.Right/8)*8+8);
            levels.Add((float)Math.Floor(box.Top/8)*8-8);levels.Add((float)Math.Ceiling(box.Bottom/8)*8+8);
        }
        float best=float.MaxValue;PointF[] winner=null;
        Action<PointF[]> consider=points=>{
            var simple=new List<PointF>();int bends=0;
            foreach(var p in points){
                if(simple.Count>0&&simple.Last()==p)continue;
                if(simple.Count>1){
                    var prev=simple[simple.Count-2];var last=simple.Last();
                    if((prev.X==last.X&&last.X==p.X)||(prev.Y==last.Y&&last.Y==p.Y)){
                        if((last.X-prev.X)*(p.X-last.X)+(last.Y-prev.Y)*(p.Y-last.Y)<0)return;
                        simple.RemoveAt(simple.Count-1);
                    }else bends++;
                }simple.Add(p);
            }
            float score=bends*18;
            for(int i=1;i<simple.Count;i++){
                var u=simple[i-1];var v=simple[i];bool h=u.Y==v.Y;
                float lo=h?Math.Min(u.X,v.X):Math.Min(u.Y,v.Y),hi=h?Math.Max(u.X,v.X):Math.Max(u.Y,v.Y);
                score+=hi-lo;
                foreach(var box in obstacles){
                    if(h?(u.Y<=box.Top||u.Y>=box.Bottom):(u.X<=box.Left||u.X>=box.Right))continue;
                    float cross=Math.Min(hi,h?box.Right:box.Bottom)-Math.Max(lo,h?box.Left:box.Top);
                    if(i==1&&box.Contains(start))cross-=InteriorLength(start,a,box);
                    if(i==simple.Count-1&&box.Contains(end))cross-=InteriorLength(b,end,box);
                    if(cross>0)score+=10000+cross*10;
                }
                foreach(var line in routed)for(int j=1;j<line.Length;j++){
                    var x=line[j-1];var y=line[j];
                    if(h==(x.Y==y.Y)){
                        var distance=h?Math.Abs(x.Y-u.Y):Math.Abs(x.X-u.X);
                        if(distance<8){float along=Math.Min(hi,h?Math.Max(x.X,y.X):Math.Max(x.Y,y.Y))-Math.Max(lo,h?Math.Min(x.X,y.X):Math.Min(x.Y,y.Y));if(along>0)score+=along*(8-distance)*2;}
                    }else if(h?(x.X>lo&&x.X<hi&&u.Y>Math.Min(x.Y,y.Y)&&u.Y<Math.Max(x.Y,y.Y)):(x.Y>lo&&x.Y<hi&&u.X>Math.Min(x.X,y.X)&&u.X<Math.Max(x.X,y.X)))score+=30;
                }
                if(score>=best)return;
            }
            if(simple.Count>=2&&score<best){best=score;winner=simple.ToArray();}
        };
        foreach(float x in tracks.OrderBy(t=>Math.Abs(t-mid)))consider(new[]{start,a,new PointF(x,a.Y),new PointF(x,b.Y),b,end});
        foreach(float y in levels.OrderBy(t=>Math.Abs(t-(a.Y+b.Y)/2)))consider(new[]{start,a,new PointF(a.X,y),new PointF(b.X,y),b,end});
        // A blocked central aisle can require one more offset before passing the obstacle.
        if(best>=10000){var nearY=Nearby(levels,a.Y,b.Y);var nearX=Nearby(tracks,a.X,b.X);foreach(float y in nearY)foreach(float x in nearX){
            consider(new[]{start,a,new PointF(x,a.Y),new PointF(x,y),new PointF(b.X,y),b,end});
            consider(new[]{start,a,new PointF(a.X,y),new PointF(x,y),new PointF(x,b.Y),b,end});
        }}
        if(winner==null||IntersectsBox(winner,obstacles,start,a,b,end)){
            var detour=ClearDetour(start,a,b,end,obstacles,routed);
            if(detour!=null&&!IntersectsBox(detour,obstacles,start,a,b,end))return detour;
            resolved=false;
        }
        return winner??new[]{start,a,new PointF(a.X,b.Y),b,end};
    }
    static float InteriorLength(PointF a,PointF b,RectangleF r){
        if(a.Y==b.Y){
            if(a.Y<=r.Top||a.Y>=r.Bottom)return 0;
            return Math.Max(0,Math.Min(Math.Max(a.X,b.X),r.Right)-Math.Max(Math.Min(a.X,b.X),r.Left));
        }
        if(a.X<=r.Left||a.X>=r.Right)return 0;
        return Math.Max(0,Math.Min(Math.Max(a.Y,b.Y),r.Bottom)-Math.Max(Math.Min(a.Y,b.Y),r.Top));
    }
    internal static bool TouchesBody(PointF[] points,RectangleF body){
        for(int i=1;i<points.Length;i++)if(InteriorLength(points[i-1],points[i],body)>0)return true;
        return false;
    }
    static bool IntersectsBox(PointF[] points,IList<RectangleF> boxes,PointF start,PointF a,PointF b,PointF end){
        for(int i=1;i<points.Length;i++)foreach(var box in boxes){
            float inside=InteriorLength(points[i-1],points[i],box);
            if(i==1&&box.Contains(start))inside-=InteriorLength(start,a,box);
            if(i==points.Length-1&&box.Contains(end))inside-=InteriorLength(b,end,box);
            if(inside>0)return true;
        }return false;
    }
    // Search open horizontal/vertical corridors when the short candidate tracks cannot avoid a body.
    static PointF[] ClearDetour(PointF start,PointF a,PointF b,PointF end,IList<RectangleF> boxes,IList<PointF[]> routed){
        var xs=new SortedSet<float>{a.X,b.X};var ys=new SortedSet<float>{a.Y,b.Y};
        foreach(var r in boxes){xs.Add(r.Left);xs.Add(r.Right);ys.Add(r.Top);ys.Add(r.Bottom);}
        xs.Add(xs.Min-8);xs.Add(xs.Max+8);ys.Add(ys.Min-8);ys.Add(ys.Max+8);
        var x=xs.ToArray();var y=ys.ToArray();int nx=x.Length;
        int source=Array.IndexOf(y,a.Y)*nx+Array.IndexOf(x,a.X),target=Array.IndexOf(y,b.Y)*nx+Array.IndexOf(x,b.X);
        var dist=Enumerable.Repeat(float.MaxValue,2*nx*y.Length).ToArray();var parent=new int[dist.Length];
        var open=new SortedSet<Tuple<float,int>>();int initial=source*2;
        dist[initial]=0;parent[initial]=-1;open.Add(Tuple.Create(0f,initial));
        int goal=-1;
        while(open.Count>0){
            var next=open.Min;open.Remove(next);int state=next.Item2,cell=state/2,ix=cell%nx,iy=cell/nx;
            if(next.Item1!=dist[state])continue;
            if(cell==target){goal=state;break;}
            var p=new PointF(x[ix],y[iy]);
            for(int dir=0;dir<4;dir++){
                int axis=dir/2,step=dir%2==0?-1:1;
                int jx=ix+(axis==0?step:0),jy=iy+(axis==1?step:0);
                if(jx<0||jy<0||jx>=nx||jy>=y.Length)continue;
                var q=new PointF(x[jx],y[jy]);if(boxes.Any(r=>InteriorLength(p,q,r)>0))continue;
                if(cell==source&&axis==0&&(q.X-p.X)*(a.X-start.X)<0)continue;
                int dest=jy*nx+jx;if(dest==target&&axis==0&&(q.X-p.X)*(end.X-b.X)<0)continue;
                float cost=dist[state]+Math.Abs(q.X-p.X)+Math.Abs(q.Y-p.Y)+(axis==state%2?0:16);
                foreach(var line in routed)for(int j=1;j<line.Length;j++){
                    var u=line[j-1];var v=line[j];
                    if(axis==0&&p.Y==u.Y&&p.Y==v.Y)cost+=6*Math.Max(0,Math.Min(Math.Max(p.X,q.X),Math.Max(u.X,v.X))-Math.Max(Math.Min(p.X,q.X),Math.Min(u.X,v.X)));
                    if(axis==1&&p.X==u.X&&p.X==v.X)cost+=6*Math.Max(0,Math.Min(Math.Max(p.Y,q.Y),Math.Max(u.Y,v.Y))-Math.Max(Math.Min(p.Y,q.Y),Math.Min(u.Y,v.Y)));
                }
                int ns=dest*2+axis;if(cost>=dist[ns])continue;
                dist[ns]=cost;parent[ns]=state;open.Add(Tuple.Create(cost,ns));
            }
        }
        if(goal<0)return null;
        var reverse=new List<PointF>{end};
        for(int s=goal;s>=0;s=parent[s])reverse.Add(new PointF(x[s/2%nx],y[s/2/nx]));
        reverse.Add(start);reverse.Reverse();var result=new List<PointF>();
        foreach(var p in reverse){
            int n=result.Count;if(n>0&&result[n-1]==p)continue;
            if(n>1&&((result[n-2].X==p.X&&result[n-1].X==p.X)||(result[n-2].Y==p.Y&&result[n-1].Y==p.Y)))result.RemoveAt(n-1);
            result.Add(p);
        }return result.ToArray();
    }
    static void AddLanes(SortedSet<float> lanes,float center){
        float grid=(float)Math.Round(center/8)*8;
        for(int i=-2;i<=2;i++)lanes.Add(grid+i*8);
    }
    public static GraphicsPath Chamfered(PointF[] line){
        var path=new GraphicsPath();var last=line[0];
        for(int i=1;i<line.Length-1;i++){
            var a=line[i-1];var b=line[i];var c=line[i+1];
            float d1=Math.Abs(b.X-a.X)+Math.Abs(b.Y-a.Y),d2=Math.Abs(c.X-b.X)+Math.Abs(c.Y-b.Y);
            if(d1==0||d2==0)continue;
            float r=Math.Min(5,Math.Min(d1,d2)/2);
            var entry=new PointF(b.X+(a.X-b.X)*r/d1,b.Y+(a.Y-b.Y)*r/d1);
            var exit=new PointF(b.X+(c.X-b.X)*r/d2,b.Y+(c.Y-b.Y)*r/d2);
            path.AddLine(last,entry);
            path.AddLine(entry,exit);
            last=exit;
        }
        path.AddLine(last,line.Last());return path;
    }
}
}
