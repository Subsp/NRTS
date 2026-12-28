"""Native state machines. Keep sourced, proposed and hypothetical behavior separate."""
from collections import Counter
from copy import deepcopy
from typing import Annotated

from pydantic import BaseModel,Field

from .. import procedure,refresh,state_machine
from ..kernel import Problem,require
from .contract import Key,Offset,ProcedureMismatch,STRICT,Word,result,safe_word,tool

Name=Annotated[str,Field(min_length=1,max_length=32,pattern=r"^[\w\-·]+$")]


class Guard(BaseModel):
    model_config=STRICT
    name:Name
    value:bool|None


class Assumption(BaseModel):
    model_config=STRICT
    name:Name
    value:bool


class Transition(BaseModel):
    model_config=STRICT
    source:Name
    event:Name
    target:Name
    guard:Name|None=None
    action:Name|None=None


class Pair(BaseModel):
    model_config=STRICT
    source:Name
    event:Name


class NewProcess(BaseModel):
    model_config=STRICT
    name:Name
    initial:Name
    states:list[Name]=Field(min_length=1,max_length=64)
    guards:list[Guard]=Field(default_factory=list,max_length=32)
    edges:list[Transition]=Field(max_length=96)


class TransitionUpdate(BaseModel):
    """Change named fields on one exact, managed transition."""
    model_config=STRICT
    ref:Key
    event:Name|None=None
    target:Name|None=None
    guard:Name|None=None
    action:Name|None=None
    clear_guard:bool=False
    clear_action:bool=False


class Revision(BaseModel):
    model_config=STRICT
    set_guards:list[Guard]=Field(default_factory=list,max_length=32)
    add_guards:list[Guard]=Field(default_factory=list,max_length=32)
    remove_guards:list[Name]=Field(default_factory=list,max_length=32)
    update_transitions:list[TransitionUpdate]=Field(default_factory=list,max_length=32)
    add_states:list[Name]=Field(default_factory=list,max_length=32)
    remove_states:list[Name]=Field(default_factory=list,max_length=32)
    remove_transitions:list[Pair]=Field(default_factory=list,max_length=32)
    add_transitions:list[Transition]=Field(default_factory=list,max_length=32)


def edges(rows):
    return [dict(e.model_dump(),guard=e.guard or "",action=e.action or "") for e in rows]


def adjusted(original,r,refs):
    f=deepcopy(original)
    names={g["name"]:g for g in f["guards"]}
    require(len({g.name for g in r.set_guards})==len(r.set_guards),"procedure.guard","duplicate")
    removed_guards=set(r.remove_guards)
    require(len(removed_guards)==len(r.remove_guards) and
            not removed_guards.intersection(g.name for g in r.set_guards+r.add_guards),
            "procedure.guard","one change per condition")
    require(removed_guards<=names.keys(),"procedure.unknown_guard","existing conditions only")
    for g in r.set_guards:
        require(g.name in names,"procedure.unknown_guard","existing conditions only")
        names[g.name]["value"]=g.value
    for g in r.add_guards:
        require(g.name not in names,"procedure.guard","already declared")
        f["guards"].append(g.model_dump())
    # Resolve all addresses against the same pre-edit model. In particular
    # do not reconstruct an unshared action or guard from a displayed name.
    machine=procedure.PKG+"::"+original["name"]
    changed={}
    removed={(p.source,p.event) for p in r.remove_transitions}
    for patch in r.update_transitions:
        owner,path=refs.get(patch.ref,"transition")
        require(owner==machine and path not in changed,"procedure.edge","one change per managed transition")
        match=[e for e in f["edges"] if owner+"::"+procedure.transition(e)==path]
        require(len(match)==1 and (match[0]["source"],match[0]["event"]) not in removed,
                "procedure.edge","not a unique retained transition")
        values=patch.model_dump(include={"event","target","action","guard"},exclude_none=True)
        for field,clear in (("guard",patch.clear_guard),("action",patch.clear_action)):
            if clear:
                require(field not in values,"procedure.edge","cannot set and clear one field")
                require(match[0][field],"agent.unchanged","nothing to clear")
                values[field]=""
        require(any(match[0][key]!=v for key,v in values.items()),"agent.unchanged","no transition change")
        changed[path]=(match[0],values)
    for p in r.remove_transitions:
        matches=[e for e in f["edges"] if (e["source"],e["event"])==(p.source,p.event)]
        require(len(matches)==1,"procedure.edge","unique event at state")
        f["edges"].remove(matches[0])
    for edge,values in changed.values():
        edge.update(values)
    for name in r.remove_states:
        require(name in f["states"] and name not in r.add_states,"procedure.states","existing state")
        require(name!=f["initial"] and not any(name in (e["source"],e["target"]) for e in f["edges"]),
                "procedure.referenced","transition still refers to this state")
        f["states"].remove(name)
    f["states"].extend(r.add_states)
    f["edges"].extend(edges(r.add_transitions))
    # Check the complete proposed graph including any newly introduced edges.
    require(not removed_guards.intersection(e["guard"] for e in f["edges"]),
            "procedure.referenced","a transition still uses this condition")
    f["guards"]=[g for g in f["guards"] if g["name"] not in removed_guards]
    require(f!=original,"agent.unchanged","unchanged")
    return f


def process_stats(flow):
    return dict(states=len(flow["states"]),transitions=len(flow["edges"]),
                guarded=sum(bool(e["guard"]) for e in flow["edges"]),
                declaredConditions=len(flow["guards"]),unknownConditions=sum(g["value"] is None for g in flow["guards"]))


class Behaviors:
    def setup_behavior(self,d):
        self.behavior_enabled=bool(d.config.get("behavior"))
        self.prior_sim=d.sim if d.sim and d.sim["revision"]==d.rev else None

    def behavior_docs(self,docs):
        require(not any(i["kind"]=="source.changed" and i["source"] in docs for i in self.state["issues"].values()),
                "source.stale","obsolete process")
        for doc in docs:
            sha,_=refresh.read(self.lib,self.key,self.state,doc)
            self.touch(doc,sha)

    def machines(self):
        return {e["path"]:uid for uid,e in self.items.items() if e.get("metaclass")=="StateDefinition"
                and self.book.includes(uid) and uid not in self.book.layout_ids}

    @tool
    def processes(self,source:Key|None=None,offset:Offset=0):
        """列出本范围的原生状态定义和上次回放。可另给 sources 返回的一个 source，
        只读检查该资料的显式流程、未知条件、未识别行和疑点，不写入。定义不是实测行为。"""
        from .project import page
        machines=self.machines()
        meta=page([dict(machine=self.obj(uid),name=safe_word(k.split("::")[-1],self.shared),
                        managed=k.startswith(procedure.PKG+"::") and self.items[uid].get("file")==procedure.FILE)
                   for k,uid in sorted(machines.items())],offset,8)
        meta.update(behaviorAuthoring=self.behavior_enabled and self.draft,
                    priorReplay=self.prior_sim is not None,
                    previousWasTrial=bool(self.prior_sim and self.prior_sim.get("guardAssumptions")))
        if source:
            current=self.source_scope(source)
            raw=procedure.read(self.lib,self.key,dict(base=self.rev,docs=[current["source"]]))
            f=raw["flow"]
            try:
                unreachable=procedure.validate(f)
                invalid=None
            except Problem as exc:
                invalid,unreachable=exc.code,None
            meta.update(source=source,snapshot=current["sha"][:12],sourceProcess=process_stats(f),
                        invalid=invalid,ignored=raw["ignored"],structurallyUnreachable=len(unreachable) if not invalid else None,
                        problems=dict(Counter(i["reason"] for i in raw["problems"])))
        return result(meta)

    @tool
    def prepare_behavior(self,source:Key|None=None,new:NewProcess|None=None,revision:Revision|None=None,
                         continue_after_approval:bool=False):
        """三选一。source 为一份已授权流程资料，按原文单独预览。new 按用户描述新建，无文献背书。
        revision 仅编辑已有受管流程。局部改迁移用 update_transitions，ref 取回放中对应的 transitionRef，
        只传需要改的 event、target、guard 或 action，保留其余字段。add_guards 声明新条件，set_guards 只改原条件。
        新增中间状态时同一 revision 必须显式声明 add_states、改入边和 add_transitions 声明出边。已有端点用原名。
        用 clear_guard=true 或 clear_action=true 清空这一条迁移的条件或动作，null 仅保留原字段。
        删除用 remove_states、remove_transitions。明确要求删除条件声明时用 remove_guards，不能删除仍被引用的状态或条件。
        先编译并核对出处，偏离原件的项不能沿用已失效引用。假设试算请用 replay_behavior，不在这里修改。"""
        require(self.draft and self.behavior_enabled,"procedure.disabled","not authorized")
        require(sum(x is not None for x in (source,new,revision))==1,"agent.arguments","choose exactly one")
        prior=procedure.read(self.lib,self.key,dict(base=self.rev))
        old,docs=prior["flow"],prior["docs"]
        self.behavior_docs(docs)
        if new:
            require(not old,"procedure.exists","use revision")
            f=dict(new.model_dump(),edges=edges(new.edges))
            docs=[]
        elif source:
            doc=self.source_scope(source)["source"]
            require(doc in prior["candidates"],"procedure.scope","authorized process file")
            raw=procedure.read(self.lib,self.key,dict(base=self.rev,docs=[doc]))
            f=raw["flow"]
            require(not old or old==f,"procedure.protected","preserve prior changes")
            require(not old or docs!=[doc],"agent.unchanged","already modeled")
            docs=[doc]
        else:
            require(old,"procedure.missing","no managed process")
            f=adjusted(old,revision,self.refs)
        try:
            procedure.validate(f)
        except Problem as exc:
            if revision and exc.code in {"procedure.endpoint","procedure.unknown_guard"}:
                raise ProcedureMismatch(exc,f,self.shared) from exc
            raise
        if revision and revision.add_guards:
            require({g.name for g in revision.add_guards}<={e["guard"] for e in f["edges"]},
                    "procedure.guard","new condition must guard a transition")
        job=dict(kind="procedure",docs=docs,flow=f)
        r=procedure.run(self.lib,self.key,self.w,dict(job,base=self.rev),True)
        require(not r["saved"],"agent.preview","read only")
        info=dict(process_stats(f),eligible=r["eligible"],citations=r["citations"],sourceRecords=r["sourceRecords"],
                  problems=dict(Counter(i["reason"] for i in r["problems"])),ignored=r["ignored"],
                  structurallyUnreachable=len(r["unreachable"]),basedOnSource=bool(docs))
        if not r["eligible"]:
            return result(dict(info,saved=False))
        return self.proposal(job,follow=continue_after_approval,**info)

    def pick_machine(self,selection):
        available=self.machines()
        if not selection:
            require(len(available)==1,"state.machine","select exactly one definition")
            return next(iter(available))
        opts={k for k,uid in available.items() if selection in (k,k.split("::")[-1],self.obj(uid))}
        require(len(opts)==1,"state.machine","one matching definition")
        return next(iter(opts))

    def state_label(self,value):
        return safe_word(value.split("::")[-1],self.shared) if isinstance(value,str) else None

    def replay_summary(self,r,group):
        from ..dialog.flow_review import _groups
        trial=bool(r.get("guardAssumptions"))
        machine=r["machine"]
        groups=_groups(dict(states=r["states"],edges=r["transitions"]),min(self.view_limit,5))
        position=group-1
        from ..dialog.flow_review import replay_page,stopped_paths
        if not group:
            position=replay_page(r,groups)
        stops=stopped_paths(r)
        require(0<=position<len(groups),"agent.offset","transition group")
        ids=groups[position][1]
        paths={row["path"]:uid for uid,row in self.items.items() if self.book.includes(uid)
               and row.get("metaclass")=="TransitionUsage" and uid not in self.book.layout_ids}

        citations=self.direct_citations(set(paths.values())) if not trial else {}

        def state(path):
            return dict(name=self.state_label(path),ordinal=r["states"].index(path)+1,
                        stateRef=self.refs.bind("state",machine,path))

        rows=[]
        for i in ids:
            step=r["transitions"][i]
            path=step["path"]
            uid=paths.get(path)
            count=citations.get(uid,0)
            rows.append(dict(ordinal=i+1,source=state(step["source"]),target=state(step["target"]),
                             transitionRef=self.refs.bind("transition",machine,path),
                             event=self.state_label(step["event"]),automatic=not step["event"],
                             eventRef=self.refs.bind("signal",machine,step["event"]) if step["event"] else None,
                             hasGuard=step["guard"] is not None,guard=self.state_label(step["guard"]),
                             enabled=step["enabled"],action=self.state_label(step.get("action")),
                             hasAction=bool(step.get("action")),blocking=path in stops,
                             matchedAtStop=path in r.get("candidates",()),
                             directCitations=count,evidenceTarget=self.obj(uid) if count else None,
                             declarationTarget=self.obj(uid) if not trial else None))
        sequence={e["path"]:i+1 for i,e in enumerate(r["transitions"])}
        info=dict(machine=self.obj(self.machines()[machine]),model=r["modelHash"][:12],
                  scope="conditional_only" if trial else "stored_model",physicalExecution=False,
                  saved=False,traceHash=r["traceHash"][:12],status=r["status"],states=len(r["states"]),
                  transitions=len(r["transitions"]),eventsSubmitted=len(r["inputs"]),consumed=r["consumed"],
                  initial=state(r["initial"]),current=state(r["current"]),blocked=self.state_label(r.get("blockedEvent")),
                  steps=len(r["trace"]),stepsByOrdinal=[sequence[t["path"]] for t in r["trace"]],
                  actionsRecorded=sum(bool(t.get("action")) for t in r["trace"]),rows=rows,
                  blockingInScope=len(stops),blockingOnPage=sum(t["blocking"] for t in rows),
                  group=position+1,groups=len(groups))
        if survey:=r["pathSurvey"]:
            info["fixedGuardSurvey"]=dict(
                cases=len(survey["cases"]),statesVisited=survey["statesVisited"],
                transitionsTaken=survey["transitionsTaken"],unvisited=len(survey["unvisited"]),
                unreachable=len(survey["unreachable"]) if survey["reachabilityComplete"] else None,
                complete=survey["reachabilityComplete"],limits=survey["limits"],inconclusive=survey["inconclusive"])
        self._working_replay=r
        info.update(observationContracts=len(r["requirements"]),omittedContracts=r["omittedRequirements"])
        if r.get("traceCheck"):
            from .trajectories import trial_summary
            info["trial"]=trial_summary(self,r["traceCheck"])
        info["localLastStep"]=any(row["ordinal"]==info["stepsByOrdinal"][-1] for row in rows) if info["stepsByOrdinal"] else False
        return result(info,"replay",simulation=r,position=position)

    @tool
    def replay_behavior(self,events:Annotated[list[Word],Field(max_length=128)],
                        machine:Word|None=None,assumptions:Annotated[list[Assumption],Field(max_length=32)]|None=None,
                        resume:bool=False,path_budget:Annotated[int,Field(ge=0,le=256)]=0,
                        group:Annotated[int,Field(ge=0,le=256)]=0):
        """只读回放。machine 为 processes 返回的句柄或状态定义名，唯一时可省。events 逐个写精确事件名或 eventRef，
        空列表看初始状态。默认从头开始。resume 仅从相同模型同一假设下上次稳定终点继续。assumptions 只能临时设定受管流程
        已用的布尔条件，不会修改工程。path_budget 为探索用例数，0 不探索。group 从 1 起看一组，0 跟随当前状态。
        迁移原句用 read_evidence(target=该行 evidenceTarget)，模型声明用 declarationTarget，两者不同。
        trial 无原文背书。仅记录动作，未实际执行。可达性只针对固定条件。"""
        selected=self.pick_machine(machine)
        if selected.startswith(procedure.PKG+"::"):
            self.behavior_docs(self.state.get("procedure",{}).get("docs",[]))
        given={a.name:a.value for a in assumptions or ()}
        require(len(given)==len(assumptions or ()),"state.assumptions","one value per guard")
        prior=getattr(self,"_working_replay",None) or self.prior_sim
        inputs=[]
        if resume:
            require(prior and prior["machine"]==selected and prior["status"]=="stable"
                    and prior.get("guardAssumptions",{})==given,"state.resume","replay from start")
            inputs=list(prior["inputs"])
        if events:
            available=getattr(self,"_events",{})
            if selected not in available:
                available[selected]=state_machine.simulate(self.w,self.rev,selected,[])["events"]
                self._events=available
            for value in events:
                matches={e for e in available[selected] if value in (e,e.split("::")[-1],
                                                                   self.refs.bind("signal",selected,e))}
                require(len(matches)==1,"state.event","one declared event per input")
                inputs.append(next(iter(matches)))
        if given:
            r=state_machine.simulate_case(self.w,self.rev,selected,inputs,given,path_budget=path_budget)
        else:
            r=state_machine.simulate(self.w,self.rev,selected,inputs,path_budget=path_budget)
        if resume:
            require(prior["modelHash"]==r["modelHash"] and
                    prior["trace"]==r["trace"][:len(prior["trace"])],"state.resume","changed prefix")
        return self.replay_summary(r,group)

    @tool
    def replay_group(self,group:Annotated[int,Field(ge=1,le=256)]):
        """查看当前回放的第几组迁移或依据，不重发事件或改变条件。编号从 1 开始。"""
        r=getattr(self,"_working_replay",None) or self.prior_sim
        require(r and r["machine"] in self.machines(),"state.resume","no current replay")
        if r["machine"].startswith(procedure.PKG+"::"):
            self.behavior_docs(self.state.get("procedure",{}).get("docs",[]))
        return self.replay_summary(r,group)
