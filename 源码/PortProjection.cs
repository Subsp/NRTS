using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;

namespace LayerDesk {
public partial class TopologyCanvas {
    PointF[] OverviewPositions(string parent,List<Box> children,float left,float top){
        var direct=new HashSet<string>(children.Select(b=>b.Id));
        var adjacent=direct.ToDictionary(id=>id,id=>new HashSet<string>());
        var incoming=new HashSet<string>();var outgoing=new HashSet<string>();
        Func<string,string> branch=id=>{
            while(id!=null&&id!=parent&&!direct.Contains(id))id=Model.Items[id].Parent;
            return id==parent?null:id;
        };
        foreach(var edge in viewEdges){
            string a=branch(edge.from.node),b=branch(edge.to.node);
            if(a==null||b==null||a==b)continue;
            adjacent[a].Add(b);adjacent[b].Add(a);
            if(edge.MatchesReview()&&edge.review.direction=="单向"){outgoing.Add(a);incoming.Add(b);}
        }
        if(!adjacent.Values.Any(v=>v.Count>0))return null;
        var ordered=children.Select(b=>b.Id).ToList();var level=new Dictionary<string,int>();var queue=new Queue<string>();
        foreach(string id in ordered.Where(k=>outgoing.Contains(k)&&!incoming.Contains(k))){level[id]=0;queue.Enqueue(id);}
        while(queue.Count>0||level.Count<ordered.Count){
            if(queue.Count==0){var next=ordered.First(k=>!level.ContainsKey(k));level[next]=0;queue.Enqueue(next);}
            var id=queue.Dequeue();
            foreach(var other in adjacent[id])if(!level.ContainsKey(other)){level[other]=level[id]+1;queue.Enqueue(other);}
        }
        if(level.Values.Max()>4)return null;
        var result=new PointF[children.Count];float x=left;
        foreach(var col in children.GroupBy(b=>level[b.Id]).OrderBy(g=>g.Key)){
            float y=top;foreach(var b in col){result[children.IndexOf(b)]=new PointF(x,y);y+=b.R.Height+42;}
            x+=col.Max(b=>b.R.Width)+100;
        }
        return result;
    }
    readonly Dictionary<string,List<Pin>> portRows=new Dictionary<string,List<Pin>>();
    readonly Dictionary<Tuple<string,string>,Pin> renderedEnds=new Dictionary<Tuple<string,string>,Pin>();
    readonly List<Edge> viewEdges=new List<Edge>();
    readonly HashSet<string> overviewBranches=new HashSet<string>();
    readonly HashSet<Tuple<string,string>> overviewOutputs=new HashSet<Tuple<string,string>>();

    bool ExpandedInView(string id){return Scope==Model.RootId?!Folded(id):id==Scope;}
    bool IncludedInView(string id){return overviewBranches.Count==0||overviewBranches.Contains(id);}
    string EndpointPath(End end){
        var names=new Stack<string>();
        for(string k=end.node;k!=null;k=Model.Items[k].Parent)names.Push(Model.Items[k].Part.name);
        return String.Join(" › ",names);
    }
    string PinCaption(Pin pin){
        if(!pin.Projected)return PortCaption(pin.Port);
        return (pin.External?"层外 · ":"内部 · ")+(pin.Qualified?EndpointPath(pin.E):Model.Items[pin.E.node].Part.name)+" / "+PortCaption(pin.Port)
            +(pin.ShowId?" ["+pin.E.node+" / "+pin.E.port+"]":"");
    }
    void PrepareProjection(){
        portRows.Clear();renderedEnds.Clear();viewEdges.Clear();overviewBranches.Clear();overviewOutputs.Clear();
        var hosts=new Dictionary<string,string>();
        if(Mode=="示意图"){
            var directed=Model.Links.edges.Where(e=>e.dimension==Mode&&e.MatchesReview()&&e.review.direction=="单向").ToList();
            overviewOutputs.UnionWith(directed.Select(e=>Tuple.Create(e.from.node,e.from.port)));
            overviewOutputs.ExceptWith(directed.Select(e=>Tuple.Create(e.to.node,e.to.port)));
            // Isolated object suggestions and explicit mapping targets must stay
            // selectable even when other overview branches already have ports.
            foreach(var id in Model.Order.Where(k=>Model.Below(k,Scope)&&
                (Model.Items[k].Part.ports.Any(p=>p.dimension==Mode)||
                 StateFor(Model.SuggestionKeysForNode(k))!=null||PickableNode!=null&&PickableNode(k)))){
                for(string k=id;k!=null&&overviewBranches.Add(k)&&k!=Scope;k=Model.Items[k].Parent){}
            }
        }
        foreach(var id in Model.Order){
            string parent=Model.Items[id].Parent,host;
            if(id==Scope)host=id;
            else if(parent==null||!hosts.TryGetValue(parent,out host)||!IncludedInView(id))continue;
            else if(host==parent&&ExpandedInView(parent))host=id;
            hosts.Add(id,host);
            if(host!=id)continue;
            portRows[id]=new List<Pin>();
            foreach(var p in Model.Items[id].Part.ports.Where(p=>p.dimension==Mode))
                AddDisplayedPort(new End{node=id,port=p.id},id,p,false);
        }
        foreach(var edge in Model.Links.edges.Where(e=>e.dimension==Mode)){
            string a,b;bool insideA=hosts.TryGetValue(edge.from.node,out a),insideB=hosts.TryGetValue(edge.to.node,out b);
            if(!insideA&&!insideB)continue;
            if(insideA&&insideB&&a==b&&(edge.from.node!=a||edge.to.node!=b))continue;
            EnsureDisplayedPort(edge.from,insideA?a:Scope,!insideA);
            EnsureDisplayedPort(edge.to,insideB?b:Scope,!insideB);
            viewEdges.Add(edge);
        }
        foreach(var rows in portRows.Values){
            var ambiguous=rows.Where(p=>p.Projected).GroupBy(PinCaption).Where(g=>g.Count()>1).SelectMany(g=>g).ToList();
            foreach(var pin in ambiguous)pin.Qualified=true;
            foreach(var same in ambiguous.GroupBy(PinCaption).Where(g=>g.Count()>1))foreach(var pin in same)pin.ShowId=true;
        }
    }
    void EnsureDisplayedPort(End end,string host,bool external){
        if(Locate(end)!=null)return;
        var p=Model.Items[end.node].Part.ports.First(v=>v.id==end.port);
        AddDisplayedPort(end,host,p,external);
    }
    void AddDisplayedPort(End end,string host,Port port,bool external){
        var key=Tuple.Create(end.node,end.port);
        var pin=new Pin{E=end,Host=host,Port=port,Projected=end.node!=host,External=external,OnRight=(port.side=="right"||overviewOutputs.Contains(key))!=external};
        portRows[host].Add(pin);renderedEnds.Add(key,pin);
    }
    Pin Locate(End end){
        Pin pin;return end!=null&&renderedEnds.TryGetValue(Tuple.Create(end.node,end.port),out pin)?pin:null;
    }
}
}
