"""Use the production system graph for both worker planning and host rendering.

A cursor is just a scope, semantic facet and offsets. Back navigation recomputes
and rechecks a view from the current authorised revision, never a cached page.
"""
import json
from dataclasses import dataclass,replace
from types import SimpleNamespace
from typing import Annotated,Literal

from pydantic import Field

from ..atlas import explore
from ..atlas.graph import Graph
from ..atlas.state import Focus
from ..kernel import digest,packed,require
from .contract import Key,Word,result,safe_word,tool
from .model_facets import describe,subjects


@dataclass(frozen=True)
class Cursor:
    focus: Focus
    simple: bool
    detail: int
    zoom: int=100


@dataclass(frozen=True)
class Reading:
    """Only validated inputs of a specific read. Never store a page, a verdict or an authority."""
    scope: tuple
    operation: str
    arguments: str
    kind: str
    zoom: int=100


READ_VIEWS=frozenset("""
    folder_inventory mapping model_sources model_source_difference placement_matches placement_record project_index layouts compare_layouts compare_pad_groups show_layout plot_layout networks
    terminal prove_terminal design_path modeled_layouts focus_design design_evidence
    compare_load_cases trace_model trace_boards open_crossing crossing_evidence internal_routes internal_evidence
    native_declaration model_facets inspect_rules try_rule find_text read_evidence declarations declaration_evidence
    material_options material_rows material_evidence investigate inspect_case issues inspect_issue review_gaps view_picture
""".split())


def record(project,name,args,view):
    if name not in READ_VIEWS or not hasattr(project,"scope") or view.proposal:
        return view
    values=args.model_dump(mode="json")
    if name=="model_facets":
        # Replay the resolved occurrence, never a subsequent selection or a reused label.
        values.update(target=view.args["data"]["target"],name=None)
    if name in ("focus_design","design_evidence","plot_layout") and not values["layout"] and not values.get("case"):
        values["layout"]=project.active_layout
    if name in ("open_crossing","crossing_evidence") and not values["path"]:
        values["path"]=project.current_crossing
    return replace(view,reading=Reading(project.scope,name,packed(values),view.kind))


def restore(p,reading):
    """Each return re-enters the same scoped read, subject to the current permissions and source pins."""
    from .contract import tools
    name=reading.operation
    require(reading.scope==p.scope and name in READ_VIEWS,"agent.no_history","previous scope")
    fn=tools(p)[name]
    validated=fn.tool_args.model_validate_json(reading.arguments)
    p.check_access(name,validated)
    data,plan=fn(**dict(validated))
    # A live survey may report an unreadable source as a gap. A return must
    # refuse a changed witness before even the model sees a replacement view.
    p.verify()
    require(plan and not plan.proposal and plan.kind==reading.kind,"agent.no_history","view unavailable")
    return data,replace(plan,reading=reading,returning=True)


def stride(f):
    if f.section=="ports":
        return explore.PORT_LIMIT
    return explore.PART_LIMIT-int(bool(f.anchor))


def cursor(f,simple):
    return Cursor(f,simple,f.slice*(3 if simple else explore.LINK_LIMIT))


def signature(z):
    return digest(packed({k:z.get(k) for k in (
        "scope","anchor","facet","section","ownership","formalPorts","nodes","links","selection","rows","hidden","statements","totalStatements",
        "partPage","chunk","chunks","detailPage","moreParts","moreDetails","totalLinks","totalParts","totalPorts")}).encode())


def info(p,z):
    key=(z.get("selection") or {}).get("id")
    parts=[p.obj(n["id"]) for n in z["nodes"]]
    ports=[p.obj(r["id"]) for r in z["rows"]] if z["section"]=="ports" else []
    labels=[safe_word(p.book.name(r["id"]),p.shared,designator=True)
            for r in z["rows"]] if ports else []
    ownership=z.get("ownership")
    coverage=({k:ownership[k] for k in ("directChildren","parentPorts","childPorts","groupPorts")}
              if ownership else None)
    return dict(scope=p.obj(z["scope"]),anchor=p.obj(z["anchor"]),selection=p.obj(key),
                containment=coverage,formalPorts=z.get("formalPorts"),
                section=z["section"] or "overview",facet=z["facet"],visibleParts=parts,
                visiblePorts=ports,portLabels=labels,partsInScope=z["totalParts"],portsInList=z["totalPorts"],
                modelPartCountIncludingRoot=len(p.book.parts),scopePartIncluded=z["scopePartIncluded"],
                directChildrenOfScope=len([v for v in p.book.parts if p.items[v].get("owner")==z["scope"]]) if z["scope"] else len(p.book.top),
                subgroup=z["chunk"]+1,subgroups=z["chunks"],
                visibleLinks=len(z["links"]),linksInScope=z["totalLinks"],crossing=z["crossing"],
                statementCount=z.get("totalStatements",0),
                group=z["partPage"]+1,detailGroup=z["detailPage"]+1,
                next=bool(z["moreParts"] or z["moreDetails"]),
                previous=bool(z["partPage"] or z["chunk"] or z["detailPage"]))


class Navigator:
    def capture(self,d):
        self.has_atlas=bool(d.open_graph() and not d.demo)
        self.simple=d.simple
        self.prior=tuple(d.live.plots) if d.live else ()
        self.here=None
        self.reading=d.live.reading if d.live and d.live.reading and d.live.reading.scope==self.scope else None
        if self.has_atlas and d.desk and d.desk.f and d.view.get("view")=="generic":
            f=d.desk.f
            if d.live and d.live.cursor and d.live.cursor.focus==f and d.live.cursor.simple==d.simple:
                self.here=d.live.cursor
            else:
                self.here=cursor(f,d.simple)
            self.frame["viewport"]=info(self,d.view)
        elif (self.has_atlas and self.reading and self.reading.operation=="model_facets"
              and d.view.get("facetComparison")):
            meta=d.view["facetComparison"]
            if (self.focus==meta["id"] and self.focus in self.book.parts
                    and self.obj(self.focus)==json.loads(self.reading.arguments)["target"]):
                self.frame["facetComparison"]=dict(selection=self.obj(self.focus),
                    facets=[r["facet"] for r in meta["rows"]],scope="direct_only")
        self.paged_read=None
        if self.reading and self.reading.kind=="project_index" and d.view.get("projectIndex"):
            from .project_index import public
            current=d.view["projectIndex"]
            self.frame["projectIndex"]=public(self,current)
            self.paged_read=("offset",current["offset"],current["stride"],current["next"])
        elif self.reading and self.reading.kind=="pad_contrast" and d.view.get("padContrast"):
            from .pad_contrast import public
            comp=d.view["padContrast"]
            self.frame["padComparison"]=public(self,comp)
            self.paged_read=("offset",comp["offset"],1,comp["next"])
        elif self.reading and self.reading.kind=="layout_contrast" and d.view.get("layoutContrast"):
            from .layout_contrast import public
            comp=d.view["layoutContrast"]
            self.frame["layoutComparison"]=public(self,comp)
            self.paged_read=("offset",comp["offset"],comp["stride"],comp["next"])
        elif self.reading and self.reading.kind=="layouts" and d.view.get("layoutAtlas"):
            atlas=d.view["layoutAtlas"]
            visible=[dict(layout=self.design_ref(r["doc"],r["sha"],r["member"]),
                          source=self.source_ref(r["doc"],r["sha"]),snapshot=r["sha"][:12],line=r["line"],
                          title=safe_word(r["name"],self.shared,designator=True),
                          titleCount=r["titleCount"],visible=r["visible"],verified=r["verified"],
                          parentKnown=bool(r["parent"])) for r in atlas["rows"]]
            self.frame["layoutInventory"]=dict(offset=atlas["offset"],next=atlas["next"],total=atlas["total"],
                                               visible=visible,includeConnectors=atlas["include"])
            self.paged_read=("offset",atlas["offset"],atlas["stride"],atlas["next"])
        elif self.reading and self.reading.kind=="gap_overview" and d.view.get("gapOverview"):
            g=d.view["gapOverview"]
            refs=getattr(d.live,"visible_gaps",None)
            if refs and refs[0]==self.reading:
                self.frame["gaps"]=dict(view=g["view"],offset=g["offset"],next=g["next"],visible=refs[1])
            self.paged_read=("offset",g["offset"],min(6,self.view_limit),g["next"])
        elif self.reading and self.reading.kind=="slide_picture" and d.view.get("slidePicture"):
            pic=d.view["slidePicture"]
            current=pic["index"]
            following=current+1 if current+1<pic["count"] else None
            self.frame["picture"]=dict(page=pic["page"],index=current,count=pic["count"],next=following,semanticReview=False)
            self.paged_read=("index",current,1,following)
        self.can_position=bool(self.here or self.reading and self.reading.kind in {"board_projection","layout"})
        if self.can_position:
            self.frame["zoomPercent"]=(self.here or self.reading).zoom
        self.frame["canReturn"]=bool(self.prior)
        if self.prior:
            last=self.prior[-1]
            self.frame["returnTo"]=last.operation if isinstance(last,Reading) else "show_model"
        self.frame["multilevel"]=self.has_atlas

    def graph(self,simple):
        require(self.has_atlas,"agent.no_view","system workbench required")
        if not hasattr(self,"_graph"):
            host=SimpleNamespace(rev=self.rev,state=self.state,lib=self.lib,w=self.w,key=self.key,
                                 book=self.book,chart=None,simple=simple,live=True)
            self._graph=Graph(host)
        self._graph.d.simple=simple
        return self._graph

    def render(self,target,*,pop=False):
        g=self.graph(target.simple)
        f=target.focus
        z=explore.projection(g,f)
        require(z["partPage"]==f.page and z["detailPage"]==f.slice and z["chunk"]==f.chunk,
                "agent.offset","outside viewport")
        g.check_visible([*z["links"],*z["statements"]])
        self.pin_claims(subjects(z))
        meta=info(self,z)
        meta.update(describe(self,z))
        meta.update(condensed=target.simple,canReturn=len(self.prior)>1 if pop else bool(self.prior or self.here or self.reading))
        return result(meta,"atlas",cursor=target,signature=signature(z),pop=pop)

    def model(self,uid,facet,density,offset,viewpoint="auto"):
        simple=self.simple if density=="keep" else density=="less"
        g=self.graph(simple)
        if not uid:
            require(viewpoint=="auto","agent.no_selection","target required")
            f=Focus("generic",facet=facet)
        elif viewpoint=="inside" or (viewpoint=="auto" and facet=="structure" and uid in g.nodes and g.children_of(uid)):
            require(uid in g.nodes and g.children_of(uid),"agent.no_children","no sublevel")
            f=Focus("generic",scope=uid,facet=facet)
        else:
            require(uid not in g.ports or facet not in explore.FACTS,"agent.facet","select the owning part")
            f=replace(explore.point_key(g,uid,near=True),facet=facet,explicit=True)
        n=stride(f)
        require(offset%n==0,"agent.offset","use navigate for next group")
        return self.render(cursor(replace(f,page=offset//n),simple))

    @tool
    def adjust_view(self,action:Literal["zoom","reset","center","left","right","up","down","origin"],
                    percent:Annotated[int,Field(ge=65,le=240)]|None=None):
        """当前正式拓扑或版图的视窗操作。zoom 传绝对百分比 65 到 240。reset 回到 100% 和原点。
        center 回到选区，其他方向按屏移动。只调整呈现，不切换对象、投影、连接器范围或工程。"""
        require((action=="zoom")==bool(percent),"agent.arguments","only zoom needs a percentage")
        current=self.here or self.reading
        require(self.can_position and current,"agent.no_view","open a topology first")
        level=percent or (100 if action=="reset" else current.zoom)
        if self.here:
            _,plan=self.render(replace(current,zoom=level))
        else:
            _,plan=restore(self,replace(current,zoom=level))
        data=dict(action=action,zoomPercent=level,previous=current.zoom,selectionChanged=False,
                  authority="display_only",browserPosition="local")
        return data,replace(plan,returning=False,viewport=action)

    @tool
    def navigate(self,action:Literal["back","home","up","less","default","next","previous",
                 "ports","inside","neighbors","select"],target:Key|None=None,name:Word|None=None):
        """back 可沿原路返回上一张原件、对照、版图、追踪或正式图，并重新查验。用 project_status.frame.viewport 看当前范围和可见对象句柄。
        ports 仅看端口清单。接口或其他维度的图用 show_model(name=部件名, facet=维度)。inside 下钻，neighbors 聚焦，select 选本组。目标用 target 句柄或 name 精确名称、编码、图面路径（父 / 子）二选一，歧义用 objects 核查。两者都省略则用当前焦点。
        端口页的 portLabels 与 visiblePorts 一一对应，空值代表名称未共享。
        next 和 previous 按正式图、原生版图、资料缺口或当前页嵌图分组翻页，less 和 default 保留原组锚点，back 重新核对并返回上一视图。"""
        anchored=action in ("ports","inside","neighbors","select")
        require(anchored or (target is None and name is None),"agent.arguments","unexpected target")
        require(target is None or name is None,"agent.arguments","choose one target")
        if action=="back":
            require(self.prior,"agent.no_history","no previous view")
            if isinstance(self.prior[-1],Reading):
                return restore(self,self.prior[-1])
            return self.render(self.prior[-1],pop=True)
        if action=="home":
            return self.model(None,"structure","keep",0)
        if action in ("next","previous") and self.paged_read:
            field,index,stride,following=self.paged_read
            if action=="next":
                require(following is not None,"agent.last_page","no later group")
                new_index=following
            else:
                require(index>0,"agent.first_page","no earlier group")
                new_index=max(0,index-stride)
            fn={"slide_picture":self.view_picture,"gap_overview":self.review_gaps,
                "layouts":self.layouts,"project_index":self.project_index,"layout_contrast":self.compare_layouts,"pad_contrast":self.compare_pad_groups}[self.reading.kind]
            args=json.loads(self.reading.arguments)
            args[field]=new_index
            params=fn.tool_args.model_validate(args)
            self.check_access(fn.__name__,params)
            row,plan=fn(**dict(params))
            return row,record(self,fn.__name__,params,plan)
        if action in ("next","previous") and self.board_page:
            # Retain the exact selection and projection, including a contact
            # anchor and the connector setting. Do not jump to a formal atlas.
            page=self.board_page
            args=json.loads(self.reading.arguments)
            if action=="next":
                require(page["next"] is not None,"agent.last_page","no later network group")
                args["offset"]=page["next"]
            else:
                require(page["offset"]>0,"agent.first_page","no earlier network group")
                args["offset"]=max(0,page["offset"]-page["stride"])
            params=self.focus_design.tool_args.model_validate(args)
            self.check_access("focus_design",params)
            row,plan=self.focus_design(**dict(params))
            return row,record(self,"focus_design",params,plan)
        g=self.graph(self.simple)
        if anchored:
            if name is not None:
                kind="part" if action in ("ports","inside") else "all"
                matches,_=self.match_objects([name],kind=kind)
                ids=[uid for uid,_ in matches if self.items[uid]["kind"] in ("part","port")]
                require(len(ids)<=1,"agent.ambiguous_target","inspect all candidates with objects")
                require(ids,"agent.no_selection","check name with objects")
                uid=ids[0]
            else:
                uid=self.resolve(target,{"part","port"}) if target else self.focus
            require(uid in g.nodes or uid in g.ports,"agent.no_selection","specify an object")
            if action=="inside":
                require(uid in g.nodes and g.children_of(uid),"agent.no_children","no sublevel")
                f=Focus("generic",scope=uid)
            elif action=="select":
                require(self.here and uid in {r["id"] for r in explore.projection(g,self.here.focus)["selectable"]},
                        "agent.not_visible","select a visible item")
                f=self.here.focus.select(uid)
            else:
                require(action!="ports" or uid in g.nodes,"agent.kind","part expected")
                f=explore.point_key(g,uid,section="ports" if action=="ports" else "near")
                f=replace(f,explicit=action!="ports")
            return self.render(cursor(f,self.simple))
        require(self.here,"agent.no_view","select a system view")
        here=self.here
        f=here.focus
        if action=="up":
            parent=g.nodes[f.scope]["parent"] if f.scope in g.nodes else None
            scope=f.scope if f.section else parent
            require(f.section or f.scope and f.scope!=g.root or f.facet!="structure",
                    "agent.no_parent","already at root")
            return self.render(cursor(Focus("generic",scope=scope or ""),here.simple))
        if action in ("less","default"):
            simple=action=="less"
            if simple==here.simple:
                return self.render(here)
            k=3 if simple else explore.LINK_LIMIT
            f=replace(f,chunk=0,slice=here.detail//k)
            g=self.graph(simple)
            z=explore.projection(g,f)
            if simple and f.key and f.explicit:
                for i in range(z["chunks"]):
                    candidate=explore.projection(g,replace(f,chunk=i))
                    if (candidate["selection"] or {}).get("id")==f.key:
                        z=candidate
                        break
            f=replace(f,chunk=z["chunk"],slice=z["detailPage"])
            return self.render(Cursor(f,simple,here.detail))
        z=explore.projection(g,f)
        if action=="next":
            require(z["moreDetails"] or z["moreParts"],"agent.last_page","no later group")
            if z["moreDetails"]:
                f=replace(f,slice=f.slice+1)
            elif z["moreInGroup"]:
                f=replace(f,chunk=f.chunk+1,slice=0)
            else:
                f=replace(f,page=f.page+1,chunk=0,slice=0)
        elif f.slice:
            f=replace(f,slice=f.slice-1)
        else:
            require(f.page or f.chunk,"agent.first_page","no prior group")
            f=replace(f,chunk=f.chunk-1) if f.chunk else replace(f,page=f.page-1,chunk=10**8)
            last=explore.projection(g,replace(f,slice=10**8))
            f=replace(f,chunk=last["chunk"],slice=last["detailPage"])
        return self.render(cursor(f.select(""),here.simple))


def show(d,a):
    from ..atlas.desk import Desk
    target=a["cursor"]
    d.simple=target.simple
    d.desk=Desk(d)
    d.desk.g=Graph(d)
    d.desk.show(target.focus,remember=False)
    require(signature(d.view)==a["signature"],"agent.display","viewport changed")
    d.live.cursor=replace(target,focus=d.desk.f)


def remember(session,project,plan):
    if not plan:
        return
    old=project.here or project.reading
    if plan.viewport:
        # Zoom and pan do not add virtual layers to the engineer's route.
        session.reading=plan.reading
        return
    if plan.returning or (plan.kind=="atlas" and plan.args.get("pop")):
        session.plots.pop()
    elif old and old!=(session.cursor if plan.kind=="atlas" else plan.reading):
        if not session.plots or session.plots[-1]!=old:
            session.plots.append(old)
    session.reading=plan.reading
    session.visible_gaps=None
    if plan.kind=="gap_overview" and plan.reading:
        # Only opaque selection handles of visible rows, never titles, labels or source passages.
        selectors=("example","exampleIssue","source","layout","kind","page","canInspectPicture")
        session.visible_gaps=(plan.reading,[{k:r[k] for k in selectors if k in r} for r in plan.args["data"]["rows"]])
    if plan.kind!="atlas":
        session.cursor=None
