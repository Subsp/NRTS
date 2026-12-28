"""Read-only operations on a witnessed input prefix of one native state machine."""
from typing import Annotated,Literal

from pydantic import BaseModel,Field

from .. import procedure,state_machine,trace_check
from ..kernel import require
from .contract import Key,Offset,STRICT,Word,result,tool


class Observation(BaseModel):
    model_config=STRICT
    field: Word
    metric: Literal["final","entries","first_entry","transitions","events","steps","consumed"]
    target: Word|None=None


def exact(value,pairs,code):
    matches={key for key,ref in pairs if value in (ref,key,key.rsplit("::",1)[-1])}
    require(len(matches)==1,code,"one unambiguous match required")
    return next(iter(matches))


def binding(p,r,requirement,mapping):
    rules=r["requirements"]
    by_name={v["requirement"]:v for v in rules}
    require(len(by_name)==len(rules),"trace.requirement","ambiguous contract")
    if requirement is None:
        require(len(rules)==1 and not r["omittedRequirements"],"trace.requirement","choose one explicitly")
        name=rules[0]["requirement"]
    else:
        name=exact(requirement,[(k,p.refs.bind("trace_rule",r["machine"],k)) for k in by_name],"trace.requirement")
    spec=by_name[name]
    pairs=[(key,p.refs.bind("trace_field",name,key)) for key in spec["fields"]]
    bindings={}
    for observation in mapping:
        key=exact(observation.field,pairs,"trace.binding")
        require(key not in bindings,"trace.bindings","field repeated")
        metric=observation.metric
        raw=dict(metric=metric)
        space=trace_check.TARGETS[metric]
        if space:
            names=r[space] if space!="transitions" else [t["path"] for t in r[space]]
            kind={"states":"state","events":"signal","transitions":"transition"}[space]
            raw["target"]=exact(observation.target,[(s,p.refs.bind(kind,r["machine"],s)) for s in names],
                                "trace.target")
        else:
            require(observation.target is None,"trace.target","aggregate measurement")
        bindings[key]=raw
    require(set(bindings)==set(spec["fields"]),"trace.bindings","all declared fields required")
    return name,bindings


def trial_summary(p,trial):
    rule=trial.get("rule") or {}
    # A synthetic probe line does not locate the actual requirement.
    refs=[dict(line=d["line"],column=d.get("column"),status=d["status"])
          for d in rule.get("details",()) if d.get("file")==trial["file"] and d.get("line")]
    counts=trial["observations"]
    return dict(status=trial["status"],applicability=rule.get("applicability"),
                reason=trial.get("reason"),basis=trial["basis"],physicalApplicability="unknown",
                trialHash=trial["trialHash"][:12],traceHash=trial["traceHash"][:12],
                verifiedInModel=bool(rule),releaseChanged=False,requirement=p.state_label(trial["requirement"]),
                observations=[dict(field=p.state_label(name),fieldRef=p.refs.bind("trace_field",trial["requirement"],name),
                                   metric=o["metric"],target=p.state_label(o["target"]),value=o["value"])
                              for name,o in counts.items()],locations=refs[:8],moreLocations=max(0,len(refs)-8))


def reproduce(p,old,inputs,**kw):
    guards=old.get("guardAssumptions")
    args=(p.w,p.rev,old["machine"],inputs)
    r=(state_machine.simulate_case(*args,guards,**kw) if guards else state_machine.simulate(*args,**kw))
    require(old["modelHash"]==r["modelHash"] and old["machine"]==r["machine"]
            and r.get("guardAssumptions")==guards,"state.resume","different replay conditions")
    return r


class Trajectories:
    def current_replay(self):
        r=getattr(self,"_working_replay",None) or self.prior_sim
        require(r and r["machine"] in self.machines() and r["revision"]==self.rev,"state.resume","first replay a machine")
        if r["machine"].startswith(procedure.PKG+"::"):
            self.behavior_docs(self.state.get("procedure",{}).get("docs",[]))
        return r

    @tool
    def rewind_behavior(self,remove:Annotated[int,Field(ge=1,le=128)]=1):
        """从最近回放的已提交输入末尾撤去指定数量的事件，在同一模型、同一条件下从开头重放其余前缀。
        如果有多项尚未消费，至少要去掉全部未消费输入。不会撤销工程修订，旧需求试算随轨迹失效。"""
        old=self.current_replay()
        length=len(old["inputs"])-remove
        require(0<=length<=old["consumed"],"state.rewind","discard the unconsumed tail first")
        r=reproduce(self,old,old["inputs"][:length])
        require(r["consumed"]==length and old["trace"][:len(r["trace"])]==r["trace"],
                "state.resume","not a prefix")
        data,view=self.replay_summary(r,0)
        data.update(inputsRemoved=remove,previous=old["traceHash"][:12])
        return data,view

    @tool
    def survey_cases(self,offset:Offset=0):
        """列出最近一次有 path_budget 的回放实际探索过的输入用例及终点。仅固定条件、每个稳定状态展开一次。
        不代表全时序覆盖。未完成时 unvisited 仅表示未访问。用 follow_case 复演一个 case。"""
        from .project import page
        r=self.current_replay()
        survey=r["pathSurvey"]
        require(survey,"state.survey","start with a bounded survey")
        result_page=page(list(enumerate(survey["cases"])),offset,6)
        def row(i,c):
            return dict(case=self.refs.bind("survey_case",r["traceHash"],r["modelHash"],survey["budget"],i,c["traceHash"]),
                        status=c["status"],events=len(c["inputs"]),consumed=c["consumed"],steps=c["steps"],
                        destination=self.state_label(c["current"]),ordinal=r["states"].index(c["current"])+1,
                        traceHash=c["traceHash"][:12],prefix=[self.state_label(s) for s in c["inputs"][:6]],
                        more=max(0,len(c["inputs"])-6))
        result_page["rows"]=[row(i,c) for i,c in result_page["rows"]]
        result_page.update(conditional=bool(r.get("guardAssumptions")),complete=survey["reachabilityComplete"],
                           pending=survey["pending"],limits=survey["limits"],inconclusive=survey["inconclusive"],
                           unvisited=len(survey["unvisited"]),policy=survey["policy"],budget=survey["budget"])
        return result(result_page)

    @tool
    def follow_case(self,case:Key):
        """独立复演 survey_cases 的一个已探索用例，核对轨迹指纹、终点和停止原因。原来的固定条件继续有效。"""
        r=self.current_replay()
        base,model,budget,i,expected=self.refs.get(case,"survey_case")
        survey=r["pathSurvey"]
        require(survey and (r["traceHash"],r["modelHash"],survey["budget"])==(base,model,budget)
                and i<len(survey["cases"]),"state.survey","wrong exploration")
        c=survey["cases"][i]
        fresh=reproduce(self,r,list(c["inputs"]),path_budget=budget)
        require(fresh["traceHash"]==expected==c["traceHash"] and fresh["pathSurvey"]==survey
                and all(fresh[k]==c[k] for k in ("current","status","consumed")) and len(fresh["trace"])==c["steps"],
                "state.resume","witness mismatch")
        data,view=self.replay_summary(fresh,0)
        data.update(witnessRechecked=True)
        return data,view

    @tool
    def trajectory_requirements(self,offset:Offset=0):
        """查询当前回放模型中可用于单条轨迹试算的原生需求和对应的布尔或整型观测字段。
        字段名不确定时向用户询问映射，不能根据字段顺序推断工程含义。模型中可以有多条需求。"""
        from .project import page
        r=self.current_replay()
        data=page(r["requirements"],offset,2)
        def row(q):
            name=q["requirement"]
            return dict(requirement=self.refs.bind("trace_rule",r["machine"],name),name=self.state_label(name),
                        subject=self.state_label(q["subject"]),fields=[
                        dict(field=self.refs.bind("trace_field",name,f),name=self.state_label(f),type=q["types"][f])
                        for f in q["fields"]])
        data["rows"]=[row(q) for q in data["rows"]]
        data.update(traceHash=r["traceHash"][:12],omitted=r["omittedRequirements"],
                    trialConditions=bool(r.get("guardAssumptions")),explicitBindingsRequired=True)
        return result(data)

    @tool
    def check_trajectory(self,observations:Annotated[list[Observation],Field(min_length=1,max_length=16)],
                         requirement:Word|None=None):
        """复演当前轨迹并按指定观测映射做只读需求试算。只能选指标和目标，不能输入观测值。
        field 和 requirement 用名称或对应句柄。final 看终态是否为目标状态，entries 含初始，first_entry 从零起。
        events 计已消费的目标事件，transitions 计目标迁移，steps 与 consumed 计总数且无 target。
        只说明该轨迹在本次映射下的结果，不是实测、正式认证或全路径证明。临时条件请先还原。"""
        r=self.current_replay()
        require(not r.get("guardAssumptions"),"trace.conditional","trial guards are not a stored model")
        name,bindings=binding(self,r,requirement,observations)
        checked=reproduce(self,r,list(r["inputs"]),requirement=name,bindings=bindings,
                          path_budget=(r["pathSurvey"] or {}).get("budget",0))
        verdict=checked["traceCheck"]
        require(verdict and verdict["traceHash"]==checked["traceHash"]==r["traceHash"]
                and all(checked[k]==r[k] for k in ("status","consumed","current","trace","pathSurvey")),
                "state.resume","different trajectory")
        return self.replay_summary(checked,0)

    @tool
    def trajectory_evidence(self,location:Offset|None=None,offset:Offset=0):
        """查看单条轨迹试算的观测映射。选择从 0 起的 location 则仅在本机展示当前草稿中真实的需求原行。
        返回的是核验所用模型声明，不能充当现场测量依据。offset 为观测起点或该行字符起点。"""
        from ..kernel import digest
        r=self.current_replay()
        trial=r["traceCheck"]
        require(trial and trial["traceHash"]==r["traceHash"],"trace.requirement","run a trial first")
        data=trial_summary(self,trial)
        if location is None:
            rows=data["observations"]
            require(offset<len(rows),"agent.offset","observation")
            data.update(observations=rows[offset:offset+4],total=len(rows),offset=offset,
                        next=offset+4 if len(rows)>offset+4 else None)
            return result(data,"observation_page",simulation=r,offset=offset)
        lines=[d["line"] for d in trial.get("rule",{}).get("details",())
               if d.get("file")==trial["file"] and d.get("line")]
        require(location<len(lines),"trace.location","no native rule at this position")
        line=lines[location]
        unit=self.state["native"][trial["file"]]
        values=unit.split("\n")
        require(0<line<=len(values),"trace.location","line outside unit")
        text=values[line-1].rstrip("\r")
        require(offset<len(text),"agent.offset","line")
        sha=digest(unit.encode())
        return result(dict(line=line,location=location,locations=len(lines),offset=offset,total=len(text),
                           next=offset+185 if len(text)>offset+185 else None,scope="draft_unit",
                           traceHash=r["traceHash"][:12],unitHash=sha[:12],status=trial["status"]),
                      "trajectory_quote",simulation=r,quote=text[offset:offset+185],line=line,sha=sha)
