"""Check multiple operating conditions on one witnessed, explicit series path."""
from typing import Annotated, Literal

from pydantic import Field

from .. import feasibility, ratings
from ..agent_sources import declared_model
from ..dialog import analysis
from ..store import subject_stamp
from ..kernel import require
from .contract import Key, Offset, result, safe_word, tool

Cases=Annotated[list[Literal["steady","startup","stall"]],Field(min_length=2,max_length=3)]


def trace(project,uid):
    """Reuse the same evidence replay as an individual follow-up. Raw cells stay on this host."""
    project.check()
    data,plan=project.read_evidence(target=project.obj(uid))
    if not data.get("locatorReplayed"):
        return None,None
    meta={key:data[key] for key in ("source","snapshot","position","citations")}
    args=plan.args
    doc=args["doc"]
    item=project.documents[doc]
    path=item.get("inboxPath") or ()
    name=path[-1] if path else project.lib.sources.get(doc) or "本机资料"
    # This is the exact record the proof tool just checked against the current
    # source and its original locator. No second free-text lookup by content.
    row,=project.w.source_rows(project.state["sources"][doc],args["index"])
    text=row["text"]
    start=max(0,(args.get("begin") or 0)-45)
    position=data["position"]
    line=position.get("row") or position.get("line") or position.get("recordLine")
    # Presentation may select cells of a verified schedule row. These are never
    # parsed out of a free-text quote or sent in the model's tool response.
    values=row.get("fields",{}) if row.get("table") and not row.get("invalid") else {}
    cells={k:values[k] for k in ("revision","configuration","condition","object_id","terminal",
                                 "connection_id","property","value","unit") if values.get(k)}
    local=dict(sourceName=str(name),snapshot=data["snapshot"],position=position,
               cells=cells,sheet=row["locator"].get("sheet"),
               line=line,text=("…" if start else "")+text[start:start+178]+("…" if len(text)>start+178 else ""),
               citations=data["citations"])
    return meta,local


def parameter(p,item):
    ref=p.obj(item["id"])
    proof,original=trace(p,item["id"]) if item.get("evidence") else (None,None)
    role=item["role"]
    return (dict(target=ref,role=role,value=item["value"],proof=proof),
            dict(role=role,label=ratings.SCHEMA[role][0] if role in ratings.SCHEMA else role,
                 value=analysis.unit(item["value"]),origin=original))


def part_models(p):
    """Only a unique in-scope declaration may label a part on the local view."""
    values={}
    for b in p.documents.values():
        for link in b["links"]:
            uid=link["id"]
            if (link.get("origin")=="schedule" and link.get("role")=="PartUsage" and
                    uid in p.book.parts and p.book.includes(uid) and link.get("quote") and
                    (model:=declared_model(link)) and link.get("subject")==subject_stamp(p.items,uid)):
                values.setdefault(uid,set()).add(model)
    return {uid:next(iter(names)) for uid,names in values.items() if len(names)==1}


def segment(p,row,models):
    left=p.book.principal(row["left"])
    right=p.book.principal(row["right"])
    p.pin_claims({left,right}.intersection(models))
    label=p.book.external.get(row["id"]) or p.book.name(row["id"])
    return dict(step=row["number"],label=label,role=row["role"],
                left=dict(name=p.book.name(left),model=models.get(left),port=p.book.name(row["left"])),
                right=dict(name=p.book.name(right),model=models.get(right),port=p.book.name(row["right"])))


def under_review(row):
    return row["status"]=="undecided" or any(
        c.get("status") not in ("violated","satisfied") for c in row.get("checks",[]))


def make_case(p,r,models):
    rows=r["rows"]
    failed=[v for v in rows if v["status"]=="violated"]
    unknown=[v for v in rows if under_review(v)]
    focus=next(iter(failed or unknown),None)
    values=[parameter(p,i) for i in r.get("inputs",[])[:2]]
    data=dict(phase=r["phase"],status=r["status"],steps=len(rows),demand=r["demand"],
              counts=r["counts"],reason=r.get("reason"),complete=bool(r["complete"] and not unknown),
              violated=[v["number"] for v in failed],unknown=[v["number"] for v in unknown],
              inputs=[pair[0] for pair in values],focus=None)
    card=dict(phase=analysis.PHASES[r["phase"]],status=r["status"],demand=analysis.unit(r["demand"]),
              steps=len(rows),states=[v["status"] for v in rows],reason=analysis.REASONS.get(r.get("reason")),
              violated=data["violated"],unknown=data["unknown"],inputs=[pair[1] for pair in values],focus=None)
    proofs=sum(1 for pair in values if pair[0].get("proof"))
    if focus is not None:
        row=focus
        where=segment(p,row,models)
        limits=[]
        preview=[]
        for i,role in enumerate(row["roles"]):
            items=[v for v in row["parameters"] if v["role"]==role]
            state=row["checks"][i]["status"] if i<len(row["checks"]) else "undecided"
            if len(items)==1 and row.get("checks"):
                meta,local=parameter(p,items[0])
                proofs+=int(bool(meta["proof"]))
            else:
                meta=dict(role=role,value=None,matches=len(items),proof=None)
                local=dict(role=role,label=ratings.SCHEMA[role][0],value="未知",origin=None)
            limits.append(dict(meta,status=state))
            preview.append(dict(local,status=state))
        relation,line=trace(p,row["id"]) if not r.get("reason") else (None,None)
        proofs+=int(bool(relation))
        data["focus"]=dict(step=where["step"],role=where["role"],relation=p.obj(row["id"]),
                           designator=safe_word(where["label"],p.shared,designator=True),
                           start=p.obj(row["left"]),end=p.obj(row["right"]),status=row["status"],
                           limits=limits,proof=relation,reason=row.get("reason"))
        card["focus"]=dict(where,limits=preview,origin=line)
    return data,card,proofs


def terminals(p):
    """Bounded discovery on model declarations, not a certificate of connectivity."""
    _,types=feasibility.profile_types(p.state)
    if not types:
        return []
    ports=[]
    for uid in p.book.focusable:
        item=p.items[uid]
        declared=types.get(item.get("definition"))
        if (item["kind"]=="port" and declared in ("DirectSource","DirectLoad") and
                p.items[item["definition"]]["metaclass"]=="PortDefinition"):
            ports.append((uid,declared))
    return sorted(ports,key=lambda row:p.items[row[0]]["path"])


def counts(p,declared):
    sources=[uid for uid,t in declared if t=="DirectSource"]
    loads=[uid for uid,t in declared if t=="DirectLoad"]
    pair=dict(start=p.obj(sources[0]),end=p.obj(loads[0])) if len(sources)==len(loads)==1 else None
    return dict(sources=len(sources),loads=len(loads),uniquePair=pair,
                modelDeclarationsOnly=True,connected="unknown",physicalApplicability="unknown")


class LoadCases:
    def load_scope(self):
        if self.requires_scope:
            return None
        found=terminals(self)
        return counts(self,found) if found else None

    @tool
    def load_terminals(self,offset:Offset=0):
        """列出当前范围由可信原生类型明确声明的直流源端口和负载端口。只能用于选择端点，不证明连通。
        uniquePair 仅在各一个时可直接交给 check_load 或 compare_load_cases。多个时结合 owner、端口和用户范围核对。"""
        from .project import page
        found=terminals(self)
        out=page(found,offset,6)
        out["rows"]=[dict(self.object_row(uid),role=role) for uid,role in out["rows"]]
        return result(dict(out,**counts(self,found)))

    @tool
    def compare_load_cases(self,start:Key|None=None,end:Key|None=None,*,phases:Cases):
        """同一路径的多工况对照。只有一对已声明的直流源和负载且未指定别的对象时，只传 phases 即可。
        否则 start、end 同时传入明确的部件或端口句柄。phases 传 steady、startup、stall 中两至三项。
        对每个工况按原生设计逐段核算，列出所有超限和缺口。图上并列各工况首个超限段或待核段及已回读原行。
        已带 proof 的参数已实际定位，无需逐项再次读取。其他段用 check_load。无依据不猜，不按损害程度排名。
        将此回执作为 display 可让使用者同屏看到多个风险位置及原始依据。无实装结论。"""
        require(len(phases)==len(set(phases)),"study.phase","duplicate phase")
        if start is None or end is None:
            require(start is None and end is None,"study.pair","both endpoints required")
            pair=(self.load_scope() or {}).get("uniquePair")
            require(pair,"study.terminals","exactly one typed source and one typed load required")
            start,end=pair["start"],pair["end"]
        a=self.resolve(start,{"part","port"})
        b=self.resolve(end,{"part","port"})
        require(a!=b,"study.pair","distinct endpoints")
        rows,records,cards,proofs=[],[],[],0
        models=part_models(self)
        for phase in phases:
            self.check()
            r=feasibility.series(self.w,self.rev,a,b,phase,library=self.lib,key=self.key)
            self.study_bound(r,r["rows"])
            require(not records or r["modelHash"]==records[0]["modelHash"],"edit.conflict","model changed")
            if r["rows"]:
                require(not rows or [(v["id"],v["left"],v["right"]) for v in rows]==[
                    (v["id"],v["left"],v["right"]) for v in r["rows"]],"study.path","paths differ")
                rows=r["rows"]
            records.append(dict(r,key=self.key,file=self.book.scope_file))
            data,visual,count=make_case(self,r,models)
            cards.append((data,visual))
            proofs+=count
        path=[segment(self,row,models) for row in rows]
        local=dict(route=path,cases=[v for _,v in cards],revision=self.rev,
                   origin=self.book.name(self.book.principal(a)),destination=self.book.name(self.book.principal(b)),
                   physicalApplicability="unknown")
        summary=dict(start=start,end=end,cases=[d for d,_ in cards],replayedLocations=proofs,
                     model=records[0]["modelHash"][:12],sameRevision=True,scope="explicit_model_only",
                     physicalApplicability="unknown",designChanged=False,focusOrder="first_violation_then_gap")
        return result(summary,"load_cases",studies=records,visual=local)


def context(data):
    """Keep re-openable handles for follow-up questions, never duplicate local quotes."""
    brief={k:data[k] for k in ("start","end","model","scope","physicalApplicability")}
    brief["cases"]=[]
    for case in data["cases"]:
        row={k:case[k] for k in ("phase","status","steps","demand","violated","unknown","reason")}
        row["inputs"]={i["role"]:i["target"] for i in case["inputs"]}
        if focus:=case["focus"]:
            row["focus"]={k:focus[k] for k in ("step","relation","designator")}
            row["focus"]["limits"]={i["role"]:i["target"] for i in focus["limits"] if i.get("target")}
        brief["cases"].append(row)
    return brief


def present(d,a):
    from ..dialog.interface_review import check
    from ..dialog.scenes import scene
    for r in a["studies"]:
        check(d,r)
    first=a["studies"][0]
    d.task="F3"
    d.study=d.last_route=None
    d.pair=[first["start"],first["end"]]
    d.steps=[]
    v=a["visual"]
    d.view=scene("工况对照",note="按设计路径核验 · 实装待核",kind="load_cases")
    d.view["loadCases"]=v
