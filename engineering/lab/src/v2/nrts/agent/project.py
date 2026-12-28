"""Engineering tools for one authorised project, independent of the provider and its prompts."""
from collections import Counter
from typing import Annotated, Literal

from pydantic import Field

from .. import correspondence, refresh, routes, views, project_model
from ..dialog.scenes import Book
from ..kernel import require
from ..store import Workspace
from .contract import Key, Offset, References, Word, result, safe_word, tool
from .designs import Designs
from .context_reader import ContextReader
from .changes import Changes
from .inventory import FolderTools
from .surveys import Surveys
from .navigation import Navigator
from .model_facets import Facet,FacetTools
from .proofs import Proofs
from .placements import PlacementTools
from .pending import PendingTools
from .systems import Systems
from .studies import Studies
from .behaviors import Behaviors
from .trajectories import Trajectories
from .handoff import Handoffs
from .versions import DesignVersions
from .crossings import Crossings
from .projections import Projections
from .declarations import Declarations
from .material_joins import MaterialJoins
from .reviews import Reviews
from .internal_routes import InternalRoutes
from .model_sources import ModelSources, summary as source_summary
from .editor import Editor,change_scope,raw_literal


def page(rows,offset,size=10):
    require(offset==0 or 0<offset<len(rows),"agent.offset","page")
    end=offset+size
    return dict(total=len(rows),next=end if end<len(rows) else None,
                offset=offset,rows=rows[offset:end])


class Project(ContextReader,Designs,Changes,FolderTools,Surveys,Navigator,FacetTools,Proofs,Systems,Studies,Editor,Behaviors,Trajectories,Handoffs,DesignVersions,Crossings,Projections,Declarations,MaterialJoins,Reviews,InternalRoutes,ModelSources,PlacementTools,PendingTools):
    """Only the host chooses the workspace. The model never receives its path or write ticket."""
    def __init__(self,d,stop,question,previous=None,shared=""):
        require(d.lib and d.w.roots is None and not d.w.frozen,"agent.scope","whole local workspace")
        self.lib,self.key,self.rev,self.stop=d.lib,d.key,d.rev,stop
        self.w=Workspace(d.w.path,actor="workbench-agent",read_only=True)
        self.scope=(d.channel,self.rev,d.active_group)
        self.state=d.state
        self.groups=self.state.get("assemblies",{})
        self.requires_scope=len(self.groups)>1 and not d.active_group
        self.book=Book(d.state,False,d.book.scope_file)
        self.items=self.book.items
        self.draft=bool(d.config.get("draft"))
        self.setup_editor(d)
        self.setup_behavior(d)
        self.setup_versions(d)
        self.refs=References(self.scope,previous)
        self.shared=shared+"\n"+question
        self.excerpt_grants=dict(d.config.get("excerpt_grants",{}))
        self.design_grants=dict(d.config.get("design_grants",{}))
        self.probe_grants=dict(d.config.get("probe_grants",{}))
        self.share_names=bool(d.config.get("share_names",False))
        self.question=question
        self.stage=0
        self.completed=()
        self.pins={}
        self.probe_pins={}
        self.bound={}
        self.focus=d.focus if not d.pcb and d.focus in self.book.focusable else None
        self.frame=dict(kind=d.view["kind"],nodes=len(d.view["nodes"]),links=len(d.view["links"]),
                        condensed=d.simple,facet=d.facet,more=d.view.get("omitted",0),
                        focus=self.object_row(self.focus) if self.focus else None)
        self.view_limit=d.limit
        self.step_limit=d.step_limit
        self.capture(d)
        self.setup_crossing(d)
        if self.current_crossing:
            self.frame.update(crossingPath=self.current_crossing)
        self.setup_board(d)
        self.folder=bool(d.config.get("approved") or d.config.get("inbox"))
        self.documents=self.state.get("bindings",{})
        self.changed_source=self.last_change(d)
        self.formal={x["id"] for b in self.documents.values() for x in b.get("links",())
                     if x.get("origin")=="project" and x.get("field",[])[-1:]==["id"]
                     and self.items.get(x["id"],{}).get("kind")=="port" and self.book.includes(x["id"])}
        self.setup_pending(d)
        self.capture_placements(d)
        self.check()

    def last_change(self,d):
        # Only a host receipt for this exact workspace and revision can carry a
        # document through an approval. It conveys neither a write nor a finding.
        scope=getattr(d,"receipt_sources",None)
        if not scope or not d.last_receipt or scope["scope"]!=(d.key,*self.scope):
            return None
        if scope["receipt"]!=d.last_receipt or scope["receipt"]["rev"]!=self.rev:
            return None
        data=dict(operation=scope["receipt"]["kind"],revision=self.rev,snapshotsOnly=True)
        for key,target in (("doc","source"),("schedule","schedule")):
            doc=scope.get(key)
            if doc and (binding:=self.documents.get(doc)) and binding.get("snapshot"):
                sha=binding["sha256"]
                data[target]=self.source_ref(doc,sha)
                data[target+"Snapshot"]=sha[:12]
                data[target+"Links"]=len(binding["links"])
                if key=="doc" and scope.get("member") and scope.get("sha")==sha:
                    data["layout"]=self.design_ref(doc,sha,scope["member"])
        return data

    def check_access(self,name,args):
        # Multiple independently built systems need an explicit engineering
        # context. Source discovery and scope choice remain available.
        if self.review_team and name.startswith("prepare_") and (
                not self.review_team.verified or any(x.task.propose_edits or not x.answer for x in self.review_team.peers)):
            require(name=="prepare_joint_edit","review.recheck","use a single rechecked proposal")
        if self.pending_info:
            from .pending import permitted
            require(name in permitted(self),"agent.pending","only the active preview can be investigated")
        if self.requires_scope:
            from .catalog import SCOPE_TOOLS
            require(name in SCOPE_TOOLS and (name!="read_evidence" or args.hit),
                    "agent.select_scope","open one system")

    def check(self):
        require(not self.stop.is_set(),"agent.cancelled","closed")
        with self.w.db() as db:
            rev=db.execute("SELECT MAX(rev) FROM history").fetchone()[0]
        require(self.rev==rev,"edit.conflict",rev)

    def touch(self,doc,sha):
        b=self.documents.get(doc)
        require(b and b.get("snapshot") and b["sha256"]==sha,
                "source.stale","snapshot changed")
        self.pins[doc]=sha

    def verify(self):
        self.check()
        self.verify_version_pins()
        self.verify_model_sources()
        self.verify_directory()
        self.verify_probes()
        self.verify_handoff()
        for doc,sha in self.pins.items():
            self.check()
            found,_=refresh.read(self.lib,self.key,self.state,doc)
            require(sha==found,"source.stale","changed before presentation")
        for doc,sha in self.bound.items():
            self.check()
            found,_=refresh.read(self.lib,self.key,self.state,doc,current=False)
            require(sha==found,"source.stale","changed since survey")
        self.check()

    def obj(self,uid):
        return self.refs.bind("item",uid) if uid else None

    def resolve(self,ref,kinds=None):
        uid,=self.refs.get(ref,"item")
        require(uid in self.items and self.book.includes(uid) and uid not in self.book.layout_ids,
                "agent.reference","scope")
        require(not kinds or self.items[uid]["kind"] in kinds,"agent.kind","wrong object type")
        return uid

    def design_word(self,design,value,*,designator=False):
        grant=self.design_grants.get(design["doc"])==design["sha"]
        return safe_word(value,value if grant and isinstance(value,str) else self.shared,
                         designator=designator)

    def object_row(self,uid):
        e=self.items[uid]
        owner=e.get("owner")
        if owner not in self.items or not self.book.includes(owner):
            owner=None
        def title(key):
            name=self.book.name(key)
            return safe_word(name,name if self.share_names and isinstance(name,str) else self.shared,
                             designator=self.items[key]["kind"]=="port")
        return dict(ref=self.obj(uid),name=title(uid),
                    kind=e["kind"],metaclass=e["metaclass"],owner=self.obj(owner),
                    editing=change_scope(self,uid),literal=raw_literal(self,uid),
                    recoveredOrigin=(("user_addition" if uid in self.additions[self.recovered_file] else "recovered")
                                     if self.recovered_file and e["file"]==self.recovered_file else None),
                    parentName=title(owner) if owner else None,
                    children=dict(Counter(self.items[k]["kind"] for k in self.book.children.get(uid,()))))

    @tool
    def project_status(self):
        """查询本修订的正式模型、快照、未决问题与图面。布局里的同网和示意线不计为整机关系。"""
        kinds=Counter(self.items[k]["kind"] for k in self.book.focusable)
        members=Counter(self.items[k]["kind"] for k in self.book.definition_members
                        if self.book.includes(k) and k not in self.book.layout_ids
                        and self.items[k]["kind"] in ("part","port","connection","attribute")
                        and not self.items[k].get("anonymous") and not self.items[k].get("projectionOnly"))
        links=Counter()
        if "native" in self.state and not self.requires_scope:
            for item in views.view(self.w,self.rev)["links"]:
                if (item["role"] in ("connection","interface","flow","membership")
                        and self.book.includes(item["id"]) and item["id"] not in self.book.definition_members
                        and not self.book.layout_ids.intersection([item["id"],item["left"],item["right"]])):
                    links[item["role"]]+=1
        return result(dict(revision=self.rev,draft=self.draft,approvedFolder=self.folder,
                           nativePackage=source_summary(self),localTask=self.task_status(),loadTerminals=self.load_scope(),
                           items=None if self.requires_scope else dict(kinds),
                           modelRelations=None if self.requires_scope else dict(links),
                           definitionMembersExcluded=None if self.requires_scope else dict(members),
                           projectPortCitations=None if self.requires_scope else len(self.formal),
                           registerFiles=sum(bool(b.get("schedules")) for b in self.documents.values()),
                           builtSystems=len(self.groups),requiresScope=self.requires_scope,
                           scoped=bool(self.scope[2]),pendingOperation=(self.pending_info or {}).get("operation"),
                           pendingEditCount=len(self.editing or ()),
                           snapshots=dict(Counter(v["ext"] for v in self.documents.values() if v.get("snapshot"))),
                           issues=dict(Counter(v["kind"] for v in self.state["issues"].values()).most_common(12)),
                           issueTotal=len(self.state["issues"]),frame=self.frame,
                           alreadyRecovered=project_model.FILE in self.state.get("native",{}),
                           stateDefinitions=len(self.machines()) if not self.requires_scope else None,
                           replayAvailable=bool(self.prior_sim),versionEnabled=self.versioned,
                           canReturnFromRecovery=bool(self.recovery),
                           confirmedThisGoal=list(self.completed),lastConfirmedSource=self.changed_source,
                           formalRecords=any(b.get("inboxPath",[])[-1:]==["对象.json"] for b in self.documents.values()),
                           home=None if self.requires_scope else self.obj(self.book.home),
                           roots=None if self.requires_scope else len(self.book.top)))

    @tool
    def objects(self,terms:Annotated[list[Word],Field(max_length=12)]|None=None,
                owner:Key|None=None,kind:Literal["all","part","port","attribute","connection","state"]="all",
                offset:Offset=0):
        """按完整名称、声明的编码、逐段限定路径或上级列举正式对象。terms 分项返回命中数，歧义和缺失并存，不按名称自动合并。名称未获授权时只返回句柄。"""
        terms=terms or []
        parent=self.resolve(owner) if owner else None
        matches,counts=self.match_objects(terms,parent,kind)
        info=page(matches,offset)
        info["rows"]=[dict(self.object_row(uid),matched=hits) for uid,hits in info["rows"]]
        return result(dict(info,perTerm=counts))

    def match_objects(self,terms,parent=None,kind="all"):
        """One identity rule for discovery and navigation. Page only after checking all hits."""
        wanted={term.casefold():term for term in terms}
        require(len(wanted)==len(terms),"agent.duplicate","duplicate terms")
        counts=dict.fromkeys(terms,0)
        # Aliases come from the scoped compiled model or its actual source
        # declarations. Do not invent per-page aliases or take the first match.
        named={t:set(self.book.labels.get(t,())) for t in wanted}
        depths={t.count(" / ")+1 for t in wanted if " / " in t}
        matches=[]
        for uid in self.book.focusable:
            e=self.items[uid]
            if parent and e.get("owner")!=parent:
                continue
            if kind=="state":
                if e.get("metaclass") not in ("StateUsage","StateDefinition"):
                    continue
            elif kind!="all" and e["kind"]!=kind:
                continue
            hits={wanted[t] for t,ids in named.items() if uid in ids}
            if wanted:
                parts=e["path"].split("::")
                for i in range(len(parts)):
                    for sep in ("::","."," / "):
                        tail=sep.join(parts[i:]).casefold()
                        if tail in wanted:
                            hits.add(wanted[tail])
                # Formal projects may show a disambiguated title instead of a
                # generated declaration name. Resolve the complete displayed
                # owner chain; partial segments are never a fuzzy match.
                for depth in depths:
                    label=self.book.path(uid,depth).casefold()
                    if label in wanted:
                        hits.add(wanted[label])
            hits=sorted(hits)
            if not terms or hits:
                matches.append((uid,hits))
                for term in hits:
                    counts[term]+=1
        matches.sort(key=lambda m:(self.items[m[0]]["path"],m[0]))
        return matches,counts

    @tool
    def show_model(self,focus:Key|None=None,facet:Facet="structure",
                   density:Literal["keep","less","default"]="keep",offset:Offset=0,
                   viewpoint:Literal["auto","neighbors","inside","selected"]="auto",name:Word|None=None):
        """把同一模型投影到图面。保持当前选中部件切换维度时，只传 viewpoint='selected' 和 facet。
        指定部件可用 name 精确名称、编码或完整路径，或传 focus 句柄。选区模式 selected 不接受二者。neighbors 直接关系，inside 看下一级。
        对外接口图用 facet='interface'，按 relations[].ref 核对接口本身，directionSources 指方向来源。端口清单不是接口图。
        auto 无 focus 时整机，给定有子件的部件时仅结构维度展开子层，其他维度查该对象本身。
        功能、需求、行为用 statements 表达，不算物理连线。分组和返回见 navigate。版图请用 show_layout。"""
        require(self.book.parts,"agent.no_model","no structure")
        if name is not None:
            require(focus is None and viewpoint!="selected","agent.arguments","choose name, focus or selected")
            focus=self.exact_part(name)
        if viewpoint=="selected":
            require(focus is None,"agent.arguments","selected uses only the current viewport")
            require(self.has_atlas,"agent.no_view","use the panel workbench")
            selected=self.explicit_selection()
            require(selected,"agent.no_selection","no explicit part on the current graph")
            uid=self.resolve(selected,{"part"})
            data,plan=self.model(uid,facet,density,offset,"neighbors")
            require(data["selection"]==data["anchor"]==selected,"agent.no_selection","part changed")
            return dict(data,scopeOfClaims="direct_only",physicalApplicability="unknown"),plan
        uid=self.resolve(focus,{"part","port"}) if focus else None
        if self.has_atlas:
            return self.model(uid,facet,density,offset,viewpoint)
        require(viewpoint=="auto","agent.no_view","use the panel workbench")
        port=uid and self.items[uid]["kind"]=="port"
        scope=self.book.principal(uid) or self.book.home
        if port:
            require(facet=="structure","agent.facet","direct neighbors")
            require(not offset,"agent.offset","port")
            data=dict(subject=self.obj(uid),mode="port",scope=self.obj(scope))
        else:
            chart=views.view(self.w,self.rev)
            preview=self.book.project(chart,scope,facet,limit=3 if density=="less" else 7,focus=uid,offset=offset)
            total=len(preview["nodes"])+preview["omitted"]
            require(offset==0 or offset<total,"agent.offset","group")
            data=dict(subject=self.obj(uid),mode=facet,scope=self.obj(scope),objectCount=total,
                      relationships="only explicitly declared formal connections")
        return result(data,"model",uid=uid,offset=offset,density=density,facet=facet)

    @tool
    def mapping(self,owner:Key|None=None,ports:Annotated[list[Key],Field(min_length=1,max_length=64)]|None=None,
                offset:Offset=0,port:Key|None=None):
        """核查正式端口的直接来源和设计实例。port 传一个端口句柄，ports 传句柄列表，二选一。owner 只收部件句柄。
        one_component 只说明器件能定位，不能证明端子映射、方向、接线或实装。继续跨图核对可调用 placement_matches。"""
        require(not port or ports is None,"agent.arguments","port or ports")
        if port:
            ports=[port]
        parent=self.resolve(owner,{"part"}) if owner else None
        if ports is None:
            ids=sorted(i for i in self.formal if not parent or self.items[i]["owner"]==parent)
        else:
            ids=[self.resolve(r,{"port"}) for r in ports]
            require(all(not parent or self.items[i]["owner"]==parent for i in ids),"agent.owner","port")
        require(1<=len(ids)<=64 and len(set(ids))==len(ids),"correspondence.targets","1..64")
        self.pin_claims(set(ids))
        inspected=correspondence.inspect_ports(self.w,self.rev,ids,library=self.lib,key=self.key)
        rows=inspected["ports"]
        for row in rows:
            for item in row["occurrences"]:
                if item["checked"]:
                    self.touch(item["doc"],item["sha"])
        info=page(rows,offset,self.view_limit)
        info.update(counts=dict(Counter(r["status"] for r in rows)),terminalAssignment="unknown",
                    physicalApplicability="unknown",direction="unknown")
        def occ(o):
            data=dict(snapshot=o["sha"][:12],line=o["rawLine"],kind=o["kind"],checked=o["checked"])
            if o["navigable"] and o["checked"]:
                layout=self.design_ref(o["doc"],o["sha"],o["member"])
                data.update(layout=layout,component=self.refs.bind("component",layout,o["component"]))
            return data
        info["rows"]=[dict(port=self.obj(v["port"]),owner=self.obj(v["owner"]),status=v["status"],
                           ref=safe_word(self.items[v["port"]]["name"],self.shared,designator=True),
                           occurrences=[occ(o) for o in v["occurrences"][:4]],occurrenceCount=len(v["occurrences"]),
                           error=v["error"]) for v in info["rows"]]
        return result(info,"mapping",owner=parent,ports=ids,offset=offset)

    @tool
    def trace_model(self,start:Key,end:Key,mode:Literal["structure","flow"]="structure",
                    require_quotes:bool=False,alternative:Annotated[int,Field(ge=0,le=7)]=0,offset:Offset=0):
        """按明确关系追踪两个端点并画出路径。核对逐段方向用 structure，结构次序不代表方向。
        配接另附同一对端口的独立流声明 transfer，along 顺本次次序、against 逆、multiple 两向均有、无此字段则未知。
        directionSources 是流声明的句柄，可用 native_declaration 查原行。仅查连续有向传输用 flow，不能跨缺口。offset 从 0 开始。"""
        a,b=self.resolve(start,{"part","port"}),self.resolve(end,{"part","port"})
        r=routes.search(self.w,self.rev,a,b,mode,require_quotes=require_quotes,transfer_scope=self.book)
        r=routes.check_sources(self.w,self.lib,self.key,r)
        require(alternative==0 or alternative<len(r["paths"]),"agent.alternative","no such path")
        path=r["paths"][alternative] if r["paths"] else []
        require(offset==0 or offset<len(path),"agent.offset","path step")
        visited=routes.visited_items(r)
        require(all(self.book.includes(uid) and uid not in self.book.layout_ids for uid in visited),
                "route.scope","foreign connection")
        self.pin_claims(visited)
        steps=[]
        for step in path:
            for proof in step["evidence"]:
                self.touch(proof["doc"],proof["sha"])
            steps.append(dict(start=self.obj(step["start"]["id"]),end=self.obj(step["end"]["id"]),
                              relation=self.obj(step["id"]),direction=step["direction"],
                              role=step["role"],citations=step["evidenceCount"]))
            if step.get("directionSources"):
                ids=step["directionSources"]
                groups=step["transferSources"]
                # For opposing flows always include witnesses on both sides of the cap.
                limit=4//len(groups)
                sample=[(sense,key) for sense,keys in groups.items() for key in keys[:limit]]
                steps[-1].update(transfer=step["transfer"],directionSources=[self.obj(k) for _,k in sample],
                                 directionCount=len(ids),directions=[sense for sense,_ in sample])
        end_offset=offset+self.step_limit
        return result(dict(alternatives=len(r["paths"]),length=len(steps),firstSteps=steps[:20],
                           status=r["status"],stale=r["stale"],omitted=r["omitted"],
                           offset=offset,visibleSteps=steps[offset:end_offset],
                           next=end_offset if end_offset<len(steps) else None,
                           truncated=r["truncated"],withoutQuotes=r["withoutQuotes"],
                           checkedDocuments=r["checkedDocuments"],feasibility="unknown",
                           branches=len(r["branches"]),physicalContinuity="unknown",mode=mode),
                      "trace",a=a,b=b,mode=mode,quoted=require_quotes,choice=alternative,offset=offset)
