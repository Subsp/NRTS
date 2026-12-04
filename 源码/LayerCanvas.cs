using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows.Forms;

namespace LayerDesk {
public partial class Project {
    bool canvasProjection;
    internal readonly HashSet<string> pendingDraftEdges=new HashSet<string>();
    internal readonly Dictionary<string,RefinementRow> displayRows=new Dictionary<string,RefinementRow>();
    internal readonly Dictionary<string,List<RefinementRow>> participatingRows=new Dictionary<string,List<RefinementRow>>();
    internal readonly Dictionary<string,Mention> displayMentions=new Dictionary<string,Mention>();
    internal readonly Dictionary<string,string> canonicalTargets=new Dictionary<string,string>();
    internal readonly Dictionary<string,string> legacyDisplayIds=new Dictionary<string,string>();
    Project(Project original,bool draft){
        evidenceStatus=original.evidenceStatus;canvasProjection=true;Root=original.Root;RootId=original.RootId;Registry=original.Registry;
        Layout=draft?Decode<DiagramState>(Json(original.Layout)):original.Layout;
        Order=original.Order.ToList();
        foreach(var id in Order){
            var item=original.Items[id];Items.Add(id,new Item{Part=item.Part.ForCanvas(),Parent=item.Parent,Files=item.Files,Dir=item.Dir});
            children.Add(id,original.Children(id).ToList());
        }
        Links=new Relations{edges=original.Links.edges.ToList(),layerSketches=original.Links.layerSketches,identityHistory=original.Links.identityHistory};
    }
    internal string viewContext;
    internal static bool InContext(string condition,string context){
        return context==null||String.IsNullOrWhiteSpace(condition)||condition.Trim()==context;
    }
    internal Project CanvasModel(string scope,string dimension,List<RefinementRow> saved,List<RefinementRow> draft,string context=null,HashSet<string> selectedDraft=null){
        var view=new Project(this,draft!=null);var map=new Dictionary<string,string>{{"@module",scope}};
        view.viewContext=context;
        view.Links.edges.RemoveAll(e=>e.dimension==dimension&&e.MatchesReview()&&!InContext(e.review.condition,context));
        foreach(var id in Order)map["@id:"+id]=id;
        string prefix="~view:";while(Items.Keys.Any(id=>id.StartsWith(prefix,StringComparison.Ordinal))||
            Links.edges.Any(e=>e.id.StartsWith(prefix,StringComparison.Ordinal)))prefix+="~";
        var added=new HashSet<string>();
        var legacyPositions=new Dictionary<string,HashSet<string>>();
        var ends=new Dictionary<string,End>();
        Func<string,string,string,RefinementRow,string> node=(id,parent,name,row)=>{
            if(!view.Items.ContainsKey(id)){
                var part=new Part{id=id,name=name,ports=new List<Port>(),nameSources=new List<EvidenceSource>(),literature=new List<EvidenceSource>()};
                view.Items.Add(id,new Item{Part=part,Parent=parent});view.Order.Add(id);
                view.children[parent].Add(id);view.children.Add(id,new List<string>());view.displayRows[id]=row;
            }
            List<RefinementRow> rows;
            if(!view.participatingRows.TryGetValue(id,out rows))view.participatingRows[id]=rows=new List<RefinementRow>();
            if(!rows.Contains(row))rows.Add(row);
            UnionSources(view.Items[id].Part.literature,row.evidence.Select(p=>p.Citation()));
            return id;
        };
        Func<string,string,string,string,List<EvidenceSource>,End> terminal=(id,name,side,code,proof)=>{
            var part=view.Items[id].Part;
            var pin=part.ports.FirstOrDefault(p=>p.id==code);
            if(pin==null){pin=new Port{id=code,name=name,side=side,dimension=dimension,sources=new List<EvidenceSource>()};part.ports.Add(pin);}
            UnionSources(pin.sources,proof);
            return new End{node=id,port=code};
        };
        foreach(var r in saved.Concat(draft??new List<RefinementRow>())){
            if(!added.Add(r.key)||!InContext(r.condition,context))continue;
            var refs=r.evidence.Select(p=>p.Citation()).ToList();
            string owner;End a,b;
            if(r.kind=="object"){
                if(!map.TryGetValue(r.parent,out owner))continue;
                string stable=CandidateObjectId(owner,r);
                if(view.Items.ContainsKey(stable)&&view.Items[stable].Part.acceptedCandidate==stable)map[r.key]=stable;
                else map[r.key]=node(view.Items.ContainsKey(stable)?prefix+stable:stable,owner,r.name,r);
                continue;
            }
            if(r.kind=="binding"||r.kind=="port"){
                if(!map.TryGetValue(r.owner,out owner))continue;
                var part=view.Items[owner].Part;
                if(r.kind=="binding"){UnionSources(part.literature,refs);continue;}
                var port=part.ports.FirstOrDefault(p=>p.dimension==dimension&&p.name==r.name);
                ends[r.key]=terminal(owner,r.name,r.side,port==null?prefix+r.key:port.id,refs);
                continue;
            }
            if(r.kind=="sketch"){
                Func<bool,End> endpoint=left=>{
                    var mention=MentionOf(r,left);var decision=Decision(mention.id);
                    string obj=Confirmed(mention,decision)&&decision.targetId!=null&&map.ContainsKey("@id:"+decision.targetId)?decision.targetId:null;
                    if(obj!=null&&!Below(obj,scope)){
                        string canonical=obj;
                        obj=node(prefix+"external:"+canonical,scope,Items[canonical].Part.name,r);
                        view.canonicalTargets[obj]=canonical;view.displayMentions[obj]=mention;
                        view.Items[obj].Part.category=Items[canonical].Part.category;
                    }else if(obj==null){
                        obj=node(prefix+ViewOccurrence.From(r,left).id,scope,mention.label,r);view.displayMentions[obj]=mention;
                        view.Items[obj].Part.category=mention.category;
                        if((left?r.leftMention:r.rightMention)==null&&!String.IsNullOrWhiteSpace(r.roleSource)){
                            string old=prefix+"role:"+r.roleSource+"|"+mention.label;HashSet<string> replacements;
                            if(!legacyPositions.TryGetValue(old,out replacements))legacyPositions[old]=replacements=new HashSet<string>();
                            replacements.Add(obj);
                        }
                    }
                    var part=view.Items[obj].Part;
                    UnionSources(part.literature,refs);
                    List<RefinementRow> associated;
                    if(!view.participatingRows.TryGetValue(obj,out associated))view.participatingRows[obj]=associated=new List<RefinementRow>();
                    if(!associated.Contains(r))associated.Add(r);
                    UnionSources(part.nameSources,refs.Where(p=>p.owner==mention.owner&&p.file==mention.file&&p.location==mention.location));
                    return terminal(obj,r.name,left?"right":"left",prefix+"sketch:"+r.key+(left?":L":":R"),refs);
                };
                a=endpoint(true);b=endpoint(false);
            }else if(r.kind!="edge"||!ends.TryGetValue(r.source,out a)||!ends.TryGetValue(r.target,out b))continue;
            if(r.kind=="edge"&&Links.edges.Any(e=>e.dimension==dimension&&e.name==r.name&&e.MatchesReview()&&
                (e.from.Same(a)&&e.to.Same(b)||r.direction!="单向"&&e.from.Same(b)&&e.to.Same(a))&&e.review.direction==r.direction&&
                e.review.carrier==r.carrier&&e.review.condition==r.condition&&e.review.variant==r.variant&&e.review.relationType==r.relationType&&e.review.pathKind==r.pathKind&&
                String.Equals(e.review.via??"",r.via??"",StringComparison.Ordinal)))continue;
            var edge=new Edge{id=prefix+r.key,dimension=dimension,name=r.name,from=a,to=b};
            edge.review=new EdgeReview{dimension=dimension,name=r.name,from=a,to=b,carrier=r.carrier??r.name,
                direction=r.direction,relationType=r.relationType??r.name,condition=r.condition,sources=refs,note=r.note,semanticReview=r.semanticReview};
            if(r.kind=="sketch")edge.sketchNote=String.Join(" · ",new[]{r.name,r.condition}.Where(v=>!String.IsNullOrWhiteSpace(v)));
            view.Links.edges.Add(edge);view.displayRows[edge.id]=r;
            if(draft!=null&&draft.Contains(r)&&selectedDraft!=null&&!selectedDraft.Contains(r.key))view.pendingDraftEdges.Add(edge.id);
        }
        foreach(var old in legacyPositions.Where(entry=>entry.Value.Count==1))view.legacyDisplayIds[old.Value.Single()]=old.Key;
        return view;
    }
}
public partial class MainForm {
    Button exitPreview;
    Button contextButton;
    string activeContext;
    readonly Dictionary<string,string> contextsByView=new Dictionary<string,string>();
    List<string> availableContexts=new List<string>();
    string ContextKey(){return PageKey(model.Root,canvas.Scope,canvas.Mode);}
    IEnumerable<Edge> ScopedContextEdges(){
        return model.Links.edges.Where(e=>e.dimension==canvas.Mode&&(model.Below(e.from.node,canvas.Scope)||model.Below(e.to.node,canvas.Scope)));
    }
    void ShowContexts(){
        var menu=new WorkbenchTheme.Menu();
        foreach(string c in new[]{""}.Concat(availableContexts)){
            var entry=(ToolStripMenuItem)menu.Items.Add(c==""?"仅通用关系":c,null,(s,e)=>{
                contextsByView[ContextKey()]=c;shownProject=null;UpdateModulePane();canvas.Fit();
            });entry.Checked=c==activeContext;
        }
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("按场景对照关系列表",null,(s,e)=>{
            var lines=ScopedContextEdges().Select(x=>new{condition=x.MatchesReview()?x.review.condition:"",caption=EndLabel(x.from)+" — "+EndLabel(x.to)+"　"+x.name+"　"+(x.MatchesReview()?x.review.direction:"方向待核")})
                .Concat((model.Links.layerSketches??new List<RefinementRow>()).Concat(draftRows??new List<RefinementRow>()).Where(x=>(x.scope==canvas.Scope||draftRows!=null&&draftRows.Contains(x))&&(x.kind=="sketch"||x.kind=="edge")&&x.dimension==canvas.Mode)
                    .Select(x=>new{condition=x.condition,caption=(x.left??x.source)+"　"+x.name+"　"+(x.right??x.target)+"　"+x.direction})).ToList();
            string report=String.Join("\r\n\r\n",lines.GroupBy(x=>(x.condition??"").Trim()).OrderBy(g=>g.Key,StringComparer.Ordinal)
                .Select(g=>"【"+(g.Key==""?"通用":g.Key)+"】\r\n"+String.Join("\r\n",g.Select(x=>x.caption).Distinct().OrderBy(v=>v,StringComparer.Ordinal))));
            TextDialog("场景对照 · "+canvas.Mode,report,false,null);
        });
        menu.Closed+=(s,e)=>menu.Dispose();menu.Show(contextButton,0,contextButton.Height);
    }
    List<RefinementRow> draftRows;
    Action<string> draftDecision;
    Func<HashSet<string>> draftSelection;
    string draftRoot,draftScope,draftDimension;
    List<RefinementRow> shownRows;
    Project shownProject;string shownScope,shownDimension;
    void UpdateLayerCanvas(){
        if(draftRoot!=model.Root||draftScope!=canvas.Scope||draftDimension!=canvas.Mode)draftRows=null;
        exitPreview.Visible=draftRows!=null;
        if(shownProject==model&&shownScope==canvas.Scope&&shownDimension==canvas.Mode&&shownRows==draftRows)return;
        shownProject=model;shownScope=canvas.Scope;shownDimension=canvas.Mode;shownRows=draftRows;
        var saved=(model.Links.layerSketches??new List<RefinementRow>()).Where(r=>r.scope==canvas.Scope&&r.dimension==canvas.Mode).ToList();
        availableContexts=ScopedContextEdges().Where(e=>e.MatchesReview()).Select(e=>e.review.condition)
            .Concat(saved.Concat(draftRows??new List<RefinementRow>()).Select(r=>r.condition))
            .Where(v=>!String.IsNullOrWhiteSpace(v)).Select(v=>v.Trim()).Distinct().OrderBy(v=>v,StringComparer.Ordinal).ToList();
        string preferred;contextsByView.TryGetValue(ContextKey(),out preferred);
        activeContext=preferred==""||availableContexts.Contains(preferred)?preferred:availableContexts.Count==1?availableContexts[0]:"";
        contextButton.Visible=availableContexts.Count>0;contextButton.Text="场景 · "+(activeContext==""?"仅通用":activeContext)+" ▾";
        var target=(saved.Count>0||draftRows!=null||availableContexts.Count>0)?model.CanvasModel(canvas.Scope,canvas.Mode,saved,draftRows,availableContexts.Count>0?activeContext:null,draftRows!=null&&draftSelection!=null?draftSelection():null):model;
        if(canvas.Model!=target)canvas.SetModel(target,false);
    }
    void PreviewLayer(Project origin,string scope,string dimension,List<RefinementRow> data,bool activate){
        if(IsDisposed||Disposing)return;
        if(!activate&&(draftRows==null||draftRoot!=origin.Root||draftScope!=scope||!IsCurrent(origin)||canvas.Scope!=scope))return;
        if(data==null){if(draftRoot!=origin.Root||draftScope!=scope)return;draftRows=null;draftSelection=null;draftDecision=null;SetSelection(canvas.Scope,null,true,null);UpdateModulePane();return;}
        Project.Check(IsCurrent(origin)&&model.Items.ContainsKey(scope),"请先打开这份预览结果对应的工程，并确认目标对象仍然存在。");
        if(scope!=canvas.Scope)Navigate(scope,null,true);if(dimension!=canvas.Mode)Mode(dimension);
        draftRoot=model.Root;draftScope=scope;draftDimension=dimension;draftRows=data;
        UpdateModulePane();if(activate){Details();canvas.Fit();Activate();canvas.Focus();}
    }
    void SelectCanvasRow(string id,string edge){
        RefinementRow r;
        if((edge??id)!=null&&canvas.Model.displayRows.TryGetValue(edge??id,out r)){
            SetSelection(null,null,true,null);canvas.Selected=id;canvas.EdgeId=edge;
            Mention role=null;if(id!=null)canvas.Model.displayMentions.TryGetValue(id,out role);
            InfoText(draftRows==null?"已应用的示意关系":"草稿预览");
            InfoText(role==null?r.name:role.label,40,true);
            if(draftRows!=null&&draftRows.Contains(r)&&draftDecision!=null){
                bool chosen=draftSelection!=null&&draftSelection().Contains(r.key);
                InfoText(chosen?"拟采用":"待决 / 未选");
                InfoBtn(chosen?"从本次草稿移除":"加入本次草稿",()=>draftDecision(r.key));
            }
            if(r.kind=="sketch")InfoText(r.left+" — "+r.right,48);
            if(!String.IsNullOrEmpty(r.condition))InfoText(r.condition,68);
            if(r.kind=="sketch"){
                string canonical;
                if(id!=null&&canvas.Model.canonicalTargets.TryGetValue(id,out canonical))InfoBtn("定位工程对象 · "+model.Items[canonical].Part.name,()=>Navigate(canonical,null,true));
                foreach(bool left in new[]{true,false}){
                    var m=Project.MentionOf(r,left);
                    if(role!=null&&m.id!=role.id)continue;
                    var decision=model.Decision(m.id);string target=decision==null?null:decision.targetId;
                    string status=model.IdentityStatus(m,decision);
                    InfoText(m.label+" #"+Project.ShortId(m.id)+" · "+status+(target!=null&&model.Items.ContainsKey(target)?" · "+model.ObjectPath(target):""),42);
                    if(draftRows==null){string suggestion=left?r.leftId:r.rightId;InfoBtn("对应判断 · "+m.label,()=>IdentityDialog(m,suggestion));}
                }
            }
            List<RefinementRow> rows;if(id!=null&&canvas.Model.participatingRows.TryGetValue(id,out rows))
                foreach(var row in rows.OrderBy(v=>v.key))InfoText("参与关系 · "+row.name+"  "+row.left+" — "+row.right,38);
            var sources=role==null?r.evidence.Select(p=>p.Citation()):canvas.Model.Items[id].Part.literature;
            foreach(var c in sources){var path=LayerLiterature.Resolve(model,c);
                if(path!=null)InfoBtn(c.file+" · "+c.location,()=>ShowOriginal(path,c));}
            canvas.Invalidate();return;
        }
        SetSelection(id,edge,true,null);
    }
    void IdentityDialog(Mention mention,string proposed){
        var origin=model;var previous=origin.Decision(mention.id);
        string priorId=previous==null?null:previous.id;
        var targets=origin.Order.OrderByDescending(id=>origin.Below(id,canvas.Scope)).ThenBy(origin.ObjectPath,StringComparer.OrdinalIgnoreCase).ToList();
        var d=Dialog("文献提及对应 · "+mention.label,630,392);
        var label=new Label{Left=16,Top=14,Width=575,Height=54,AutoEllipsis=true,Text=mention.label+" · "+mention.file+" "+mention.location+"\n"+mention.anchor};
        d.Controls.Add(label);
        var target=SelectField(d,"工程对象",74,targets.Select(id=>origin.ObjectPath(id)+"  ["+id+"]").ToArray());
        string suggestion=previous!=null?previous.targetId:proposed=="@module"?canvas.Scope:(proposed??"").StartsWith("@id:")?proposed.Substring(4):null;
        target.SelectedIndex=targets.IndexOf(suggestion);
        var status=SelectField(d,"对应结论",140,new[]{"待核","候选","已确认","拒绝","撤销"});
        status.SelectedItem=previous==null?"待核":previous.status;
        var basis=Field(d,"判断依据（条目和原文位置随判断保留）",203,"");
        var history=(origin.Links.identityHistory??new List<IdentityDecision>()).Where(h=>h!=null&&h.mentionId==mention.id).ToList();
        d.Controls.Add(Btn("查看 "+history.Count+" 条判断记录",()=>TextDialog("对应历史 · "+mention.label,Project.Json(history),false,null)));
        var historyButton=d.Controls[d.Controls.Count-1];historyButton.Left=16;historyButton.Top=266;
        DialogButtons(d,"记录判断",()=>{
            Project.Check(IsCurrent(origin)&&draftRows==null,"请返回此工程的正式视图。");
            var fresh=new Project(origin.Root);var latest=fresh.Decision(mention.id);
            Project.Check((latest==null?null:latest.id)==priorId,"该提及已有新的对应判断，请重新打开。");
            fresh.DecideIdentity(mention.id,target.SelectedIndex<0?null:targets[target.SelectedIndex],status.Text,basis.Text);
            RefreshAfter(origin,"提及对应已记录");
        });
        ShowPage(PageKey("提及对应",origin.Root,mention.id),d);
    }
}
}
