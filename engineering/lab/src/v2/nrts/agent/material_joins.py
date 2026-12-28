"""Audit exact placement/material joins. Never infer a part from a bare designator."""
from collections import Counter,defaultdict
import json
from typing import Literal

from .. import agent_sources,layout as modeling,layout_update,refresh,registers
from ..dialog import materials
from ..kernel import require
from ..store import row_count
from .contract import Key,Offset,Word,result,safe_word,tool
from .proofs import checked,fingerprint
from .surveys import position

MAX_SHEETS=24
MAX_ROWS=24000


def schedules(state):
    return {doc:b["sha256"] for doc,b in state["bindings"].items()
            if b.get("snapshot") and b["ext"] in (".csv",".xlsx") and not b.get("schedules")}


def other_sources(reports):
    """Only compare rows that already resolve to the same occurrence on this exact design."""
    claims=defaultdict(list)
    for k,report in reports.items():
        for entry in report["results"]:
            if entry["status"] in materials.USABLE:
                claims[entry["component"]].append((k,entry))
    for items in claims.values():
        for doc,r in items:
            fields=r["fields"]
            scope=(fields["board"],fields.get("version"))
            facts=("manufacturer","model","property","value","unit")
            same=[]
            alternate=[]
            competing=[]
            for other,v in items:
                if other==doc:
                    continue
                f=v["fields"]
                if scope!=(f["board"],f.get("version")):
                    alternate.append(other)
                elif any(fields.get(key)!=f.get(key) for key in facts) or r["status"]!=v["status"]:
                    competing.append(other)
                else:
                    same.append(other)
            r.update(otherConfigurations=alternate,otherStatements=competing,separateSame=same)


def span(p,layout):
    if not hasattr(p,"_materials"):
        p._materials={}
    if layout in p._materials:
        return p._materials[layout]
    pins=schedules(p.state)
    require(pins,"layout.schedule","no candidate material files")
    require(len(pins)<=MAX_SHEETS and sum(row_count(p.state["sources"][k]) for k in pins)<=MAX_ROWS,
            "materials.budget","too many material rows")
    board=p.board_data(layout,"pins",True)
    design=board.design
    info={}
    for k,sha in pins.items():
        p.check()
        p.touch(k,sha)
        actual,raw=refresh.read(p.lib,p.key,p.state,k)
        rows=registers.replay(raw,p.documents[k]["ext"],k)
        require(actual==sha and rows==list(p.w.source_rows(p.state["sources"][k])),
                "materials.snapshot","sheet mismatch")
        report=modeling.audit_rows(p.w,p.rev,design["doc"],design["sha"],design["member"],k,sha)
        for index,(entry,row) in enumerate(zip(report["results"],rows,strict=True)):
            require(entry["index"]==index and row["locator"]==entry["locator"],"materials.snapshot","bad row")
            fields=json.loads(row["text"])
            component=board.source_parts.get(entry.get("component"))
            rawmodel=component["label"].get("model") if component else None
            entry.update(fields=fields,modelDisagrees=bool(rawmodel and fields.get("model") and rawmodel!=fields["model"]),
                         layoutLine=component.get("line") if component else None,nativeModel=rawmodel)
        info[k]=report
    other_sources(info)
    for report in info.values():
        report["fingerprint"]=fingerprint(report)
    # Keep the audit of one layout per turn. Dropping the transient cache has
    # no effect on keyed evidence or plan identity.
    p._materials={layout:(board,info)}
    return board,info


def summary(report):
    keys=("total","typed","untyped","counts","physicalApplicability")
    out={k:report[k] for k in keys}
    eligible=[r for r in report["results"] if r["status"] in materials.USABLE]
    out.update(designDisagreements=sum(bool(r["modelDisagrees"]) for r in eligible),
               differentStatements=sum(bool(r["otherStatements"]) for r in eligible),
               otherConfigurations=sum(bool(r["otherConfigurations"]) for r in eligible),
               matchingStatements=sum(bool(r["separateSame"]) for r in eligible))
    return out


def problem(r):
    return bool(r["modelDisagrees"] or r.get("otherStatements"))


def label(r):
    return ("原生型号与表中型号不同" if r["modelDisagrees"] else
            "同一构型的资料声明不一致" if r.get("otherStatements") else
            materials.REASONS[r["status"]])


def sheet(p,selection,source):
    doc,sha=p.refs.get(source,"source")
    require(doc in selection and selection[doc]["sha256"]==sha,"layout.schedule","not a material table")
    return doc,selection[doc]


def serialize(p,layout,doc,report,r):
    f=r["fields"]
    uid=r.get("component")
    data=dict(row=p.refs.bind("material_row",layout,doc,report["fingerprint"],r["index"]),
              matched=r["status"] in materials.USABLE,status=r["status"],position=position(r["locator"]),
              designator=safe_word(r["ref"],p.shared,designator=True),
              layoutLine=r["layoutLine"],component=p.refs.bind("component",layout,uid) if uid else None,
              designModelDeclared=bool(r["nativeModel"]),modelDisagrees=r["modelDisagrees"])
    for key in ("board","version","model","manufacturer"):
        if value:=f.get(key):
            data[key]=safe_word(value,p.shared)
            data[key+"Tag"]=p.refs.bind("material_"+key,value)
    for key in ("otherConfigurations","otherStatements","separateSame"):
        data[key]=[p.source_ref(k,p.documents[k]["sha256"]) for k in r.get(key,())]
    return data


def presentation(d,kind,a):
    from .present import board
    from ..dialog.scenes import cards,node
    current=board(d,a["design"],True)
    d.task="G2" if a["conflict"] else "G1"
    lines=[]
    if kind=="material_options":
        for doc,s in a["page"]:
            count=s["designDisagreements"]+s["differentStatements"]
            lines.append(node(doc,d.source_name(doc),materials.headline(s),
                              tag=f'{count} 处差异' if count else "物料原表",tone="warning" if count else ""))
        heading="物料表与版图"
    else:
        heading=d.source_name(a["doc"])
        for r in a["page"]:
            t=r["fields"]
            ref=r["ref"] or "位号缺失"
            title=ref+" · "+(t.get("model") or "型号缺失")
            detail=label(r)
            if r["nativeModel"] and r["modelDisagrees"]:
                detail+=" · 设计为 "+r["nativeModel"]
            if r["layoutLine"]:
                detail+=f" · 图行 {r['layoutLine']}"
            lines.append(node(str(r["index"]),title,detail,tag=materials.line(r),
                              tone="warning" if problem(r) or r["status"]!="matched" else ""))
    extent=(f'{a["offset"]+1}–{a["offset"]+len(lines)} / {a["total"]}' if lines else "此范围没有记录")
    d.view=cards(heading,lines,limit=d.limit,note=current.data["name"]+" · "+extent+" · 设计范围，实装未知")
    d.view["omitted"]=a["total"]-len(lines)


class MaterialJoins:
    @tool
    def material_options(self,layout:Key,offset:Offset=0):
        """比对一张版图与各物料表的原生键、快照、唯一位号、数量和构型。typed 为有行能对应，不代表无矛盾。
        designDisagreements 是版图与表的型号差异，differentStatements 是同构型跨表差异，otherConfigurations 可共存。"""
        from .project import page
        board,all_tables=span(self,layout)
        group=page([(k,summary(r)) for k,r in all_tables.items()],offset,min(5,self.view_limit))
        page_data=group.pop("rows")
        items=[dict(schedule=self.source_ref(k,self.documents[k]["sha256"]),
                    snapshot=self.documents[k]["sha256"][:12],**info) for k,info in page_data]
        conflict=any(r["designDisagreements"] or r["differentStatements"] for r in items)
        return result(dict(group,layout=layout,rows=items,modeled=board.modeled,awaiting=board.awaiting),
                      "material_options",design=board.design,page=page_data,conflict=conflict,offset=offset,total=group["total"])

    @tool
    def material_rows(self,layout:Key,schedule:Key,designator:Word|None=None,
                      show:Literal["all","typed","unmatched","questions","outside","conflicts"]="all",offset:Offset=0):
        """按 material_options 的 schedule 和 layout 逐行看物料对照。重复位号分开，matched_without_property 只采用型号。
        questions 含缺证和差异。看原件用 material_evidence，位号和型号以本机核实为准，不覆盖原生声明。"""
        from .project import page
        board,tables=span(self,layout)
        doc,report=sheet(self,tables,schedule)
        def include(r):
            if designator and designator!=r["ref"]:
                return False
            code=r["status"]
            return dict(all=True,typed=code in materials.USABLE,unmatched=code not in materials.USABLE,
                        questions=problem(r) or (code!="matched" and code not in materials.OUTSIDE),
                        outside=code in materials.OUTSIDE,conflicts=problem(r) or
                        code in ("competing_rows","mixed_configurations","reference_mismatch"))[show]
        selected=[r for r in report["results"] if include(r)]
        group=page(selected,offset,min(4,self.view_limit))
        rows=group.pop("rows")
        records=[serialize(self,layout,doc,report,r) for r in rows]
        data=dict(group,layout=layout,schedule=schedule,rows=records,wholeTable=summary(report))
        return result(data,"material_rows",design=board.design,doc=doc,page=rows,conflict=any(map(problem,rows)),
                      offset=offset,total=group["total"])

    @tool
    def material_evidence(self,row:Key,role:Literal["table","columns","placement","model"]="table",offset:Offset=0):
        """按 material_rows 的 row 复读物料行、表头、版图位号或版图声明的型号。原文只在本机展示。
        表格按列名整理显示。单个物料行的命中不能证明实际装配，也不能消除其他组的差异。"""
        layout,doc,expected,index=self.refs.get(row,"material_row")
        board,all_tables=span(self,layout)
        require(doc in all_tables and all_tables[doc]["fingerprint"]==expected,"materials.snapshot","audit mismatch")
        report=all_tables[doc]
        item=report["results"][index]
        if role in ("placement","model"):
            require(item.get("component") and not offset,"manual.selection","no unique occurrence")
            handle=self.refs.bind("component",layout,item["component"])
            return self.design_evidence(layout,component=handle,field="designator" if role=="placement" else "model")
        sha=report["sha256"]
        record,q=checked(self.w,self.lib,self.key,self.rev,doc,sha,index)
        head=role=="columns"
        require(not head or q.get("heading"),"source.locator","no columns")
        selected=q["heading"] if head else record
        text=selected["text"] if head else agent_sources.table_text(q,selected["text"])
        require(offset<len(text),"agent.offset","character")
        data=dict(source=self.source_ref(doc,sha),snapshot=sha[:12],role=role,row=row,reopened=True,
                  position=position(selected["locator"]),physicalApplicability="unknown",status=item["status"],
                  next=offset+185 if offset+185<len(text) else None)
        return result(data,"original",target=None,doc=doc,sha=sha,index=index,
                      expected=fingerprint([record,q.get("heading")]),begin=None,mention=False,heading=head,pos=offset,table_first=not head)

    @tool
    def prepare_layout(self,layout:Key,schedule:Key|None=None,continue_after_approval:bool=False):
        """只读编译一张有明确父级的小型完整设计，超出范围用 networks 做局部建模。省略 schedule 仅建原生拓扑。
        给出物料表可核对器件型号或在已建整版图复验。筛选只影响查看范围。只采用确切匹配的型号，保留缺证。
        若原生声明有差异或同构型跨表矛盾，先调查，不用物料表覆盖。"""
        require(self.draft,"author.disabled","read only")
        design=self.design(layout)
        board=self.board_data(layout,"pins",True)
        require(not board.net_scope,"network.scope","partial draft cannot be retagged")
        info={}
        schedule_id=sha=None
        if schedule:
            _,tables=span(self,layout)
            schedule_id,report=sheet(self,tables,schedule)
            sha=report["sha256"]
            info["table"]=summary(report)
            require(report["typed"],"layout.no_matches","no matched occurrences")
            require(not info["table"]["designDisagreements"],"manual.model_conflict","model mismatch")
            require(not info["table"]["differentStatements"],"materials.competing","different tables")
        if board.modeled:
            require(schedule,"layout.exists","already modeled")
            job=dict(kind="retag",schedule=schedule_id,**design)
            trial=layout_update.run(self.lib,self.key,self.w,dict(job,base=self.rev),True)
            info.update(unchanged=trial["unchanged"],changes=len(trial.get("changes",[])),
                        resolves=trial.get("resolves",0),eligible=trial["eligible"])
        else:
            job=dict(kind="layout",**design)
            if schedule:
                job.update(kind="matched_layout",schedule=schedule_id)
            trial=modeling.derive(self.w,self.rev,design["doc"],design["sha"],design["member"],preview=True,
                                  schedule=schedule_id,schedule_sha256=sha)
            scope=trial["layout"]
            info.update({k:scope[k] for k in ("components","pads","nets","connections","padsWithoutNet","citations")})
            info.update(unchanged=False,eligible=True)
        require(not trial["saved"],"agent.preview","read only")
        info.update(physicalApplicability="unknown",layout=layout,schedule=schedule)
        if not info["eligible"]:
            return result(dict(info,saved=False))
        return self.proposal(job,follow=continue_after_approval,**info)
