"""Bounded native evaluation. Neither a role nor a rating is inferred from a name."""
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from .. import feasibility, ratings
from ..kernel import require
from .contract import Key, Offset, STRICT, Word, result, safe_word, tool
from .load_cases import LoadCases
from .rule_studies import RuleStudies

Domain=Literal["mechanical","optical","electrical","fluid","software","thermal"]
Phase=Literal["steady","startup","stall"]


class Assumption(BaseModel):
    model_config=STRICT
    role: Word
    value: Word|None
    unit: Word|None


Values=Annotated[list[Assumption],Field(min_length=1,max_length=2)]


def trial(values):
    # Only closed numerical inputs. The native evaluator checks the applicable
    # role, positivity and units. Never splice provider content into source.
    return [x.model_dump() for x in values] if values else []


def parameters(project,values):
    return [dict(target=project.obj(p["id"]),role=p["role"],value=p["value"],
                 citations=len(p.get("evidence",[]))) for p in values[:6]]


def details(r):
    return dict(physicalApplicability="unknown",reopened=len(r["documents"]),
                model=r["modelHash"][:12],scope=r["scope"])


class Studies(LoadCases,RuleStudies):
    def study_bound(self,r,rows):
        require(r["revision"]==self.rev,"edit.conflict","study expired")
        for file in r["documents"]:
            require(file["reopened"],"source.stale","study source not opened")
            self.touch(file["doc"],file["sha256"])
        ids={uid for row in rows for uid in (row["id"],row["left"],row["right"])}
        ids.update(p["id"] for row in rows for p in row["parameters"])
        ids.update(p["id"] for p in r.get("inputs",[]))
        require(all(self.book.includes(uid) and uid not in self.book.layout_ids
                    and uid not in self.book.definition_members for uid in ids),"study.scope","foreign element")
        self.pin_claims(ids)

    def operator_pair(self,r):
        a,b=r["left"],r["right"]
        attr=self.items[a].get("definition")
        pair=self.refs.bind("study_pair",r["id"],a,b,r["domain"])
        name=self.book.external.get(r["id"]) or self.items[r["id"]]["name"]
        return dict(pair=pair,relation=self.obj(r["id"]),start=self.obj(a),end=self.obj(b),
                    label=safe_word(name,self.shared,designator=True),domain=r["domain"],operator=r["op"],
                    sameType=bool(attr and self.items[b].get("definition")==attr),
                    requiredRoles=r["roles"],parameters=parameters(self,r["parameters"]),
                    parameterCount=len(r["parameters"]),assumptions=r.get("assumptions",[]),
                    status=r["status"],reason=r.get("reason"))

    @tool
    def check_interfaces(self,domain:Domain|None=None,connection:Key|None=None,
                         endpoint:Key|None=None,offset:Offset=0):
        """按原生模型直接相连的两个端口和参数角色核验互补关系，不把同型等同于适用。
        connection 传关系句柄，endpoint 传端口句柄。按 next 翻组。batchCounts 只统计指定批次，批次内翻组不要重复相加。
        unassessed 是缺少配对规则的其他连接，不作满足处理。pair 可用 examine_pair 单独核查或试算。"""
        filters=dict(domain=domain,connection=self.resolve(connection,{"connection"}) if connection else None,
                     endpoint=self.resolve(endpoint,{"port"}) if endpoint else None)
        start=offset//16*16
        kwargs=dict(library=self.lib,key=self.key,scope_file=self.book.scope_file)
        r=feasibility.interfaces(self.w,self.rev,start,**kwargs,**filters)
        self.study_bound(r,r["rows"])
        require(offset==0 or offset<r["total"],"agent.offset","interface group")
        page=r["rows"][offset-start:offset-start+min(self.view_limit,5)]
        end=offset+len(page)
        data=dict(details(r),total=r["total"],unassessed=r["unassessed"],batchStart=start,batchSize=len(r["rows"]),
                  batchCounts=r["counts"],nextBatch=r["next"],complete=r["complete"],reason=r.get("reason"),
                  offset=offset,next=end if end<r["total"] else None,
                  rows=[self.operator_pair(row) for row in page])
        view=dict(r,key=self.key,file=self.book.scope_file,filters=filters,offset=start)
        return result(data,"interface_study",study=view,pos=offset,one=len(r["rows"])==r["total"]==1)

    @tool
    def examine_pair(self,pair:Key,assumptions:Values|None=None):
        """重新核验 check_interfaces 的单对接口。试算时仅显式替换 requiredRoles 中的参数。
        每个假设为 role、数字字符串 value 和原生单位 unit（mm、m、V、Pa、bit、K），未知时后两者均为 null。
        baseline 是原设计，trial 仅为假设。用 read_evidence(target=参数句柄) 另查实有的来源。"""
        uid,left,right,domain=self.refs.get(pair,"study_pair")
        filters=dict(domain=domain,connection=uid)
        kwargs=dict(library=self.lib,key=self.key,scope_file=self.book.scope_file)
        r=feasibility.interfaces(self.w,self.rev,0,**kwargs,**filters)
        self.study_bound(r,r["rows"])
        hits=[i for i,row in enumerate(r["rows"]) if (row["left"],row["right"])==(left,right)]
        require(len(hits)==1,"study.pair","pair changed")
        idx,=hits
        row=r["rows"][idx]
        plan=dict(r,key=self.key,file=self.book.scope_file,filters=filters,offset=0)
        data=dict(details(r),baseline=self.operator_pair(row),trial=None,designChanged=False)
        if assumptions:
            test=feasibility.interface_case(self.w,self.rev,uid,domain,left,right,trial(assumptions),**kwargs)
            self.study_bound(test,[test["baseline"],test["trial"]])
            require(test["modelHash"]==r["modelHash"] and test["baseline"]["status"]==row["status"],
                    "investigation.stale","changed pair")
            data.update(scope=test["scope"],trial=self.operator_pair(test["trial"]))
            plan.update(case=dict(index=idx,trial=test["trial"]))
        return result(data,"interface_study",study=plan,pos=idx,one=True)

    @tool
    def check_load(self,start:Key,end:Key,phase:Phase="steady",assumptions:Values|None=None,
                   offset:Offset|None=None,step:Annotated[int,Field(ge=1,le=24)]|None=None):
        """核验端到端显式直流串联路径。start、end 分别为源与负载的部件或端口句柄，逐段核对额定值。
        steady 按稳态电输入功率、负载端电压求电流；startup、stall 分别核对启动、堵转的电流和时长。
        可按 requires 的角色单独给出明确试算假设，禁止用轴功率或源端电压冒充负载条件。绝不把试算当原始值。
        默认聚焦首个超限或缺口。offset 从 0 开始翻段，step 从 1 开始看该段参数。实装始终未知。"""
        require(offset is None or not step,"agent.arguments","step or offset")
        a=self.resolve(start,{"part","port"})
        b=self.resolve(end,{"part","port"})
        require(a!=b,"study.pair","distinct endpoints")
        kwargs=dict(library=self.lib,key=self.key)
        if assumptions:
            r=feasibility.series_case(self.w,self.rev,a,b,phase,trial(assumptions),**kwargs)
        else:
            r=feasibility.series(self.w,self.rev,a,b,phase,**kwargs)
        rows=r["rows"]
        self.study_bound(r,rows)
        def compact(row):
            failed=[row["roles"][k] for k,c in enumerate(row.get("checks",[])) if c["status"]=="violated"]
            return dict(step=row["number"],relation=self.obj(row["id"]),role=row["role"],
                        start=self.obj(row["left"]),end=self.obj(row["right"]),
                        status=row["status"],reason=row.get("reason"),failedRoles=failed,
                        limits=parameters(self,row["parameters"]),limitCount=len(row["parameters"]))
        if step:
            offset=step-1
        if offset is None:
            from ..dialog.load_review import _first
            offset=(_first(r) or 0)//self.step_limit*self.step_limit
        require((not step and not offset) or offset<len(rows),"agent.offset","step outside path")
        stop=offset+(1 if step else self.step_limit)
        data=dict(details(r),start=start,end=end,phase=phase,inputs=parameters(self,r["inputs"]),
                  requires=r.get("requires",[]),assumptions=r.get("assumptions",[]),
                  status=r["status"],reason=r.get("reason"),demand=r["demand"],counts=r["counts"],
                  complete=r["complete"],steps=len(rows),offset=offset,designChanged=False,
                  next=stop if stop<len(rows) else None,visibleSteps=[compact(row) for row in rows[offset:stop]],
                  violated=[row["number"] for row in rows if row["status"]=="violated"],
                  unknown=[row["number"] for row in rows if row["status"]=="undecided"])
        return result(data,"load_study",study=dict(r,key=self.key,file=self.book.scope_file),pos=offset,one=bool(step))

    @tool
    def estimate_load(self,electrical_input_watts:Word,load_voltage_volts:Word):
        """仅按用户明确给出的直流稳态电输入瓦数和负载端电压伏数试算电流，输入正数字符串。
        不读取或替换设计额定值，不检查通路。未说明电输入或负载端条件时应询问或明确说明假设。"""
        changes=[dict(role="steadyElectricalInputPower",value=electrical_input_watts,unit="W"),
                 dict(role="steadyLoadVoltage",value=load_voltage_volts,unit="V")]
        r=feasibility.input_case(self.w,self.rev,changes)
        data={k:r[k] for k in ("demand","physicalApplicability","pathChecked","status","scope","assumptions","reason")}
        return result(data,"load_trial",values=changes)


def present(d,kind,a):
    from ..dialog import interface_review as interface,load_input,load_review as load
    if kind=="load_trial":
        load_input.isolated(d,a["values"])
        return
    r,i=a["study"],a["pos"]
    interface.check(d,r)
    if kind=="interface_study":
        d.remember()
        if a["one"]:
            interface._one(d,r,i)
        else:
            interface._list(d,r,i)
        return
    d.study=r
    d.task="F3" if r["rows"] else "F2"
    d.last_route=None
    d.pair=[r["start"],r["end"]]
    d.steps=r["rows"]
    if a["one"]:
        load.explain(d,i)
    else:
        load.render(d,i,checked=True)
