using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows.Forms;

namespace LayerDesk {
public partial class Project {
    bool canvasProjection;
    internal readonly Dictionary<string,RefinementRow> displayRows=new Dictionary<string,RefinementRow>();
    Project(Project original,bool draft){
        canvasProjection=true;Root=original.Root;RootId=original.RootId;Registry=original.Registry;
        Layout=draft?Decode<DiagramState>(Json(original.Layout)):original.Layout;
        Order=original.Order.ToList();
        foreach(var id in Order){
            var item=original.Items[id];Items.Add(id,new Item{Part=item.Part.ForCanvas(),Parent=item.Parent,Files=item.Files,Dir=item.Dir});
            children.Add(id,original.Children(id).ToList());
        }
        Links=new Relations{edges=original.Links.edges.ToList(),layerSketches=original.Links.layerSketches};
    }
    internal Project CanvasModel(string scope,string dimension,List<RefinementRow> saved,List<RefinementRow> draft){
        var view=new Project(this,draft!=null);var map=new Dictionary<string,string>{{"@module",scope}};
        foreach(var id in Order)map["@id:"+id]=id;
        string prefix="~view:";while(Items.Keys.Any(id=>id.StartsWith(prefix,StringComparison.Ordinal))||
            Links.edges.Any(e=>e.id.StartsWith(prefix,StringComparison.Ordinal)))prefix+="~";
        var added=new HashSet<string>();
        var ends=new Dictionary<string,End>();
        Func<string,string,string,RefinementRow,string> node=(id,parent,name,row)=>{
            if(!view.Items.ContainsKey(id)){
                var sources=row.evidence.Select(p=>p.Citation()).ToList();
                var part=new Part{id=id,name=name,ports=new List<Port>(),nameSources=sources,literature=sources};
                view.Items.Add(id,new Item{Part=part,Parent=parent});view.Order.Add(id);
                view.children[parent].Add(id);view.children.Add(id,new List<string>());view.displayRows[id]=row;
            }return id;
        };
        Func<string,string,string,string,List<EvidenceSource>,End> terminal=(id,name,side,code,proof)=>{
            var part=view.Items[id].Part;
            if(!part.ports.Any(p=>p.id==code))part.ports.Add(new Port{id=code,name=name,side=side,dimension=dimension,sources=proof});
            return new End{node=id,port=code};
        };
        foreach(var r in saved.Concat(draft??new List<RefinementRow>())){
            if(!added.Add(r.key))continue;
            var refs=r.evidence.Select(p=>p.Citation()).ToList();
            string owner;End a,b;
            if(r.kind=="object"){
                if(!map.TryGetValue(r.parent,out owner))continue;
                string existing=view.Children(owner).FirstOrDefault(k=>view.Items[k].Part.name==r.name);
                map[r.key]=existing??node(prefix+r.key,owner,r.name,r);continue;
            }
            if(r.kind=="binding"||r.kind=="port"){
                if(!map.TryGetValue(r.owner,out owner))continue;
                var part=view.Items[owner].Part;
                if(r.kind=="binding"){part.literature.AddRange(refs);continue;}
                var port=part.ports.FirstOrDefault(p=>p.dimension==dimension&&p.name==r.name);
                ends[r.key]=port==null?terminal(owner,r.name,r.side,prefix+r.key,refs):new End{node=owner,port=port.id};
                continue;
            }
            if(r.kind=="sketch"){
                Func<string,string,string,string,End> endpoint=(refId,label,side,code)=>{
                    string obj;
                    if(String.IsNullOrEmpty(refId)||!map.TryGetValue(refId,out obj))
                        obj=node(prefix+"role:"+r.roleSource+"|"+label,scope,label,r);
                    return terminal(obj,"接口",side,prefix+"sketch:"+code,refs);
                };
                a=endpoint(r.leftId,r.left,"right","out");b=endpoint(r.rightId,r.right,"left","in");
            }else if(r.kind!="edge"||!ends.TryGetValue(r.source,out a)||!ends.TryGetValue(r.target,out b))continue;
            if(r.kind=="edge"&&Links.edges.Any(e=>e.dimension==dimension&&e.name==r.name&&e.MatchesReview()&&
                (e.from.Same(a)&&e.to.Same(b)||r.direction!="单向"&&e.from.Same(b)&&e.to.Same(a))&&e.review.direction==r.direction&&
                e.review.carrier==r.carrier&&e.review.condition==r.condition&&e.review.variant==r.variant&&e.review.relationType==r.relationType&&e.review.pathKind==r.pathKind))continue;
            var edge=new Edge{id=prefix+r.key,dimension=dimension,name=r.name,from=a,to=b};
            edge.review=new EdgeReview{dimension=dimension,name=r.name,from=a,to=b,carrier=r.carrier??r.name,
                direction=r.direction,relationType=r.relationType??r.name,condition=r.condition,sources=refs,note=r.note};
            if(r.kind=="sketch")edge.sketchNote=String.Join(" · ",new[]{r.name,r.condition}.Where(v=>!String.IsNullOrWhiteSpace(v)));
            view.Links.edges.Add(edge);view.displayRows[edge.id]=r;
        }
        return view;
    }
}
public partial class MainForm {
    Button exitPreview;
    List<RefinementRow> draftRows;
    string draftRoot,draftScope,draftDimension;
    List<RefinementRow> shownRows;
    Project shownProject;string shownScope,shownDimension;
    void UpdateLayerCanvas(){
        if(draftRoot!=model.Root||draftScope!=canvas.Scope||draftDimension!=canvas.Mode)draftRows=null;
        exitPreview.Visible=draftRows!=null;
        if(shownProject==model&&shownScope==canvas.Scope&&shownDimension==canvas.Mode&&shownRows==draftRows)return;
        shownProject=model;shownScope=canvas.Scope;shownDimension=canvas.Mode;shownRows=draftRows;
        var saved=(model.Links.layerSketches??new List<RefinementRow>()).Where(r=>r.scope==canvas.Scope&&r.dimension==canvas.Mode).ToList();
        var target=(saved.Count>0||draftRows!=null)?model.CanvasModel(canvas.Scope,canvas.Mode,saved,draftRows):model;
        if(canvas.Model!=target)canvas.SetModel(target,false);
    }
    void PreviewLayer(Project origin,string scope,string dimension,List<RefinementRow> data,bool activate){
        if(IsDisposed||Disposing)return;
        if(!activate&&(draftRows==null||draftRoot!=origin.Root||draftScope!=scope||!IsCurrent(origin)||canvas.Scope!=scope))return;
        if(data==null){draftRows=null;SetSelection(canvas.Scope,null,true,null);UpdateModulePane();return;}
        Project.Check(IsCurrent(origin)&&model.Items.ContainsKey(scope),"请先打开草稿所属工程及对象。");
        if(scope!=canvas.Scope)Navigate(scope,null,true);if(dimension!=canvas.Mode)Mode(dimension);
        draftRoot=model.Root;draftScope=scope;draftDimension=dimension;draftRows=data;
        UpdateModulePane();if(activate){canvas.Fit();Activate();canvas.Focus();}
    }
    void SelectCanvasRow(string id,string edge){
        RefinementRow r;
        if((edge??id)!=null&&canvas.Model.displayRows.TryGetValue(edge??id,out r)){
            SetSelection(null,null,true,null);canvas.Selected=id;canvas.EdgeId=edge;
            InfoText(draftRows==null?"已采纳示意":"草稿预览");InfoText(r.name,40,true);
            if(r.kind=="sketch")InfoText(r.left+" — "+r.right,48);
            if(!String.IsNullOrEmpty(r.condition))InfoText(r.condition,68);
            foreach(var proof in r.evidence){var c=proof.Citation();var path=LayerLiterature.Resolve(model,c);
                if(path!=null)InfoBtn(c.file+" · "+c.location,()=>ShowOriginal(path,c));}
            canvas.Invalidate();return;
        }
        SetSelection(id,edge,true,null);
    }
}
}
