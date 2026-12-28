"""Replay the bounded native machine and edit only the host-managed procedure."""
import copy
import json
from pathlib import Path
import re

from .. import procedure, refresh, state_machine
from ..kernel import require
from . import mutations
from .scenes import VERDICT, cards, edge, node, scene

RESULTS={"undecided":"条件未知，停在原处。","guard_false":"条件不满足，事件被阻止。",
         "cycle":"存在自动迁移循环，已停止。","unhandled":"当前状态没有处理此事件的迁移。",
         "ambiguous":"同一事件有多条可行迁移，不能代选。","limit":"到达步数上限，后续未证实。"}
SYNTHETIC={"StartSignal":"启动","StopSignal":"停止","idle":"待机","running":"运行","DriveModes":"电机控制",
           "controller":"电机控制","permitted":"电压许可","Stop":"停止","Enable":"开启"}
IDENT=procedure.IDENT


SIGNAL_PREFIX=re.compile(r"请|从头|依次|然后|接着|模拟|仿真|回放|触发|发送|输入|事件|发生了|发生|出现了|出现|收到|发出|启动电机仿真|[，, ：:]+")
SEQUENCE=re.compile(r"[、，,；; ]+|然后|接着|之后|并且|并|再")


def _signals(q,events,label):
    # A command prefix or conjunction may also be part of a declared event's name.
    # Never dispatch a prefix of an unknown sequence, or overwrite duplicate names.
    aliases={}
    for event in events:
        for value in {label(event),event}:
            aliases.setdefault(value,set()).add(event)
    def parse(text):
        parts=[]
        for term in re.split(r"[、，,；; ]+",text):
            if not term:
                continue
            # Preserve "再次启动" even in a multi-event list.
            term=term if term in aliases else re.sub(r"^(?:然后|接着|之后|并且)","",term)
            if term in aliases:
                parts.append(term)
            else:
                split=[p for p in SEQUENCE.split(term) if p]
                if not split or len(split)==1:
                    return
                parts.extend(split)
        if parts and all(len(aliases.get(token,()))==1 for token in parts):
            return [next(iter(aliases[token])) for token in parts]
    text=q
    while text:
        if answer:=parse(text):
            return answer,text
        token=SIGNAL_PREFIX.match(text)
        if not token:
            break
        text=text[token.end():]
    if token:=re.match(r"(?:再|重新|运行)(?:触发|发送|输入|发出|回放|模拟|仿真)?",text):
        tail=text[token.end():]
        if tail:
            return parse(tail),text
    return None,text


_STOPS={"undecided":"条件未知","guard_false":"条件不满足","ambiguous":"多条迁移可行",
        "cycle":"自动迁移循环","limit":"达到步数上限","unhandled":"当前状态无对应迁移"}


def _trace_marks(r,label):
    """Only replayed transitions get a step. A stop is not an additional step."""
    visits={}
    for number,entry in enumerate(r["trace"],1):
        visits.setdefault(entry["path"],[]).append(number)
    status=r["status"]
    if status=="stable":
        return visits,set(),None
    # Use the native stop and its candidates, never another transition
    # with the same displayed event, guard, or terminal state.
    from .flow_review import stopped_paths
    paths=stopped_paths(r)
    stopped=[e for e in r["transitions"] if e["path"] in paths]
    event=r["blockedEvent"]
    name=label(event) if event is not None else "自动迁移"
    reason=_STOPS[status]
    if status in ("guard_false","undecided") and len(stopped)==1:
        guard=stopped[0]["guard"]
        if isinstance(guard,str):
            reason=label(guard)+("未知" if status=="undecided" else "为假")
    return visits,paths,dict(event=name,reason=reason,
        automatic=event is None,related=len(stopped),status=status)


class Behavior:
    def __init__(self,dialog):
        self.d=dialog
        self.current=None
        self.original=None
        self.last_chart=None
        self.docs=[]
        self.observations=None

    def label(self,s):
        name=s.split("::")[-1]
        return SYNTHETIC.get(name,name) if self.d.demo and s.startswith("Bench::") else name

    def recognizes(self,q):
        if re.search("重新开始|仿真|回放|守卫|复位|重置|回退|可达|迁移|状态|如何到达|怎么到达|怎样到达|如何进入|复现.*分支|异常分支|验证轨迹|检查轨迹",q):
            return True
        return bool(self.d.sim and any(self.label(e) in q for e in self.d.sim["events"]))

    def source(self):
        return self.d.lib.request(self.d.key,"library_procedure",dict(base=self.d.rev))

    def extracted(self,doc):
        d=self.d
        supplied=self.source()
        raw=d.lib.request(d.key,"library_procedure",dict(base=d.rev,docs=[doc]))
        if supplied["flow"] and supplied["flow"]!=raw["flow"]:
            return d.say("已有人工调整的行为流程，请先核对出处差异。我没有覆盖它。")
        self.original=supplied["flow"]
        if self.original and supplied["docs"]==[doc]:
            return d.say("当前行为与这份描述一致，不重复写入。")
        d.task="H1"
        return self.preview(raw["flow"],[doc])

    def preview(self,flow,docs):
        d=self.d
        procedure.validate(flow)
        return mutations.propose(d,dict(kind="procedure",docs=docs,flow=flow))

    def edit(self,q):
        d=self.d
        d.task="H2"
        if not d.config.get("behavior"):
            return d.say("此工程没有授权修改行为模型。")
        source=self.source()
        self.original=source["flow"]
        flow=copy.deepcopy(self.original)
        if not flow:
            return d.say("当前没有受管的流程草稿。我可以先从授权的流程说明生成可核对的状态机。")
        if m:=re.fullmatch(r"(?:请)?(?:将|把)?(?:条件|守卫条件|守卫)?\s*("+IDENT+r")\s*(?:改为|改成|设为|设置为|调整为)\s*(真|假|满足|不满足|是|否|未知)",q):
            matches=[g for g in flow["guards"] if g["name"]==m[1]]
            require(len(matches)==1,"procedure.unknown_guard",m[1])
            matches[0]["value"]=procedure.VALUE[m[2]]
        elif m:=re.fullmatch(r"(?:请)?(?:新增|添加|增加)(?:一个)?状态\s*("+IDENT+r")",q):
            flow["states"].append(m[1])
        elif m:=re.fullmatch(r"(?:请)?(?:移除|删除)状态\s*("+IDENT+r")",q):
            require(m[1] in flow["states"],"procedure.states",m[1])
            require(not any(m[1] in (e["source"],e["target"]) for e in flow["edges"])
                    and flow["initial"]!=m[1],"procedure.referenced",m[1])
            flow["states"].remove(m[1])
        elif m:=re.fullmatch(r"(?:请)?(?:把|将)?(?:修改)?(事件|动作|守卫条件|守卫|条件)\s*("+IDENT+r")\s*(?:改为|改成|改名为|替换为|设为)\s*("+IDENT+r")",q):
            field={"事件":"event","动作":"action"}.get(m[1],"guard")
            matches=[e for e in flow["edges"] if e[field]==m[2]]
            if len(matches)!=1:
                return d.say("没有唯一定位到一条迁移，请明确当前事件或动作名。")
            matches[0][field]=m[3]
        elif m:=re.fullmatch(r"(?:请)?(?:移除|删除)迁移\s*("+IDENT+r")\s*收到\s*("+IDENT+r")",q):
            matches=[e for e in flow["edges"] if e["source"]==m[1] and e["event"]==m[2]]
            require(len(matches)==1,"procedure.edge",m[1])
            flow["edges"].remove(matches[0])
        elif m:=re.fullmatch(r"(?:请)?(?:添加|新增|增加)迁移[，,：: ]*(.+)",q):
            item=procedure._parse(m[1],False) or {}
            if not item.get("edge"):
                return d.say("请说明从哪个状态、收到什么事件、满足什么条件后进入哪个状态。")
            flow["edges"].append(item["edge"])
        else:
            return d.say("请明确要改的状态、事件、条件或动作，例如“把条件时钟稳定设为真”。尚未修改。")
        return self.preview(flow,source["docs"])

    def machine(self,q):
        d=self.d
        machines=[e["path"] for e in d.book.items.values() if e["metaclass"]=="StateDefinition"]
        if d.demo and "电机" in q and "Bench::DriveModes" in machines:
            return "Bench::controller"
        named=[m for m in machines if self.label(m) in q]
        if len(named)==1:
            return named[0]
        if d.sim:
            return d.sim["machine"]
        if len(machines)==1:
            return machines[0]
        return None

    def chart(self,pos=None):
        from .flow_review import _groups
        d=self.d
        r=d.sim
        require(r and r["revision"]==d.rev,"edit.conflict","replay")
        key,current=r["machine"],r["current"]
        if key.startswith(procedure.PKG+"::"):
            for doc in d.state.get("procedure",{}).get("docs",[]):
                refresh.read(d.lib,d.key,d.state,doc)
        groups=_groups(dict(states=r["states"],edges=r["transitions"]),min(d.limit,5))
        visits,stops,block=_trace_marks(r,self.label)
        if pos is None:
            from .flow_review import replay_page
            pos=replay_page(r,groups)
        if not 0<=pos<len(groups):
            return d.say("没有更多状态组。回放位置保持不变。")
        visible,indices=groups[pos]
        labels={s:self.label(s) for s in r["states"]}
        states=sorted(visible,key=lambda key:(key!=current,r["states"].index(key)))
        nodes=[node(s,labels[s],"当前" if s==current else "初始" if s==r["initial"] else "",
                    "state",focus=s==current) for s in states]
        for n in nodes:
            n["order"]=r["states"].index(n["id"])
        links=[]
        for ordinal,step in enumerate(r["transitions"],1):
            a,b=step["source"],step["target"]
            if ordinal-1 in indices:
                arrow=edge(a,b,"flow",self.label(step["event"]) if step["event"] else "自动",
                           tone="undecided" if step["enabled"] is None else "disabled" if not step["enabled"] else "")
                rule=step["guard"]
                arrow.update(id=step["path"],ordinal=ordinal,
                             condition=(self.label(rule)+" · " if isinstance(rule,str) else "")+
                                ({True:"真",False:"假",None:"未知"}[step["enabled"]] if rule is not None else "无条件"),
                             action=self.label(step["action"]) if step.get("action") else "",
                             recent=bool(r["trace"] and step["path"]==r["trace"][-1]["path"]))
                if order:=visits.get(step["path"]):
                    arrow["traversal"]=dict(first=order[0],last=order[-1],count=len(order))
                if step["path"] in stops:
                    arrow["atStop"]=True
                if not r.get("guardAssumptions") and key.startswith(procedure.PKG+"::") and d.state.get("procedure",{}).get("docs"):
                    arrow["inquiry"]=f"查看第{ordinal}条迁移的依据"
                links.append(arrow)
        summary=f"输入 {len(r['inputs'])} 个事件 · 已处理 {r['consumed']} 个 · 经过 {len(r['trace'])} 步"
        note=summary+"　动作仅记录，不控制设备"
        if len(links)<len(r['transitions']):
            note+=f"　另有 {len(r['transitions'])-len(links)} 条迁移"
        elif len(groups)>1:
            note+=f"　另有 {len(r['states'])-len(nodes)} 个状态"
        d.view=scene(self.label(key),nodes,links,note=note,omitted=len(r["transitions"])-len(links))
        d.view["stateMachine"]=True
        if assumptions:=r.get("guardAssumptions"):
            d.view["title"]="试算 · "+d.view["title"]
            d.view["note"]=note.replace("动作仅记录","临时假设 · 未改工程")
            d.view["temporaryGuards"]=[dict(name=k,value=v) for k,v in assumptions.items()]
        if r["trace"]:
            latest=r["trace"][-1]
            d.view["traceStatus"]="最近经过　"+self.label(latest["source"])+" → "+self.label(latest["target"])
        d.view["replay"]=dict(position=pos+1,groups=len(groups),current=labels[current],present=current in visible,
                              states=len(r["states"]),edges=len(r["transitions"]),consumed=r["consumed"],
                              submitted=len(r["inputs"]),steps=len(r["trace"]),status=r["status"])
        if block:
            d.view["replay"]["stop"]=dict(block,onPage=sum(bool(e.get("atStop")) for e in links))
        if trial:=r.get("traceCheck"):
            d.view["trajectoryCheck"]=trial_view(trial)
        self.last_chart=d.view

    def page(self,q):
        from .turns import number
        d=self.d
        if not d.sim or d.pending or d.sim["revision"]!=d.rev:
            return
        page=d.view.get("replay")
        if q in ("返回状态图","回到状态图","回到回放","回到状态机","回到当前状态","返回行为图"):
            index=None
        elif not page:
            return
        elif q in ("下一组","下一组状态","下一组迁移","上一组","上一组状态","上一组迁移","继续看","其余迁移"):
            index=page["position"]-1+(-1 if q.startswith("上") else 1)
        elif match:=re.fullmatch(r"(?:查看|显示|看|切到)?第\s*([一二三四五六七八九十两0-9]{1,3})\s*组(?:状态|迁移)?",q):
            index=number(match[1])-1
        elif q in ("只讲重点","少一点","只看当前状态","图太密","太复杂","精简","简单点"):
            d.simple=True
            index=None
        else:
            return
        if response:=self.chart(index):
            return response
        status=d.view["replay"]
        return d.say(f"第 {status['position']} 组，共 {status['groups']} 组。仍处于{status['current']}。未重发事件。")

    def run(self,key,signals,*,budget=0,requirement=False,prefix=""):
        d=self.d
        if key.startswith(procedure.PKG+"::"):
            for doc in d.state.get("procedure",{}).get("docs",[]):
                refresh.read(d.lib,d.key,d.state,doc)
            if any(i["kind"]=="source.changed" and i["source"] in d.state.get("procedure",{}).get("docs",[])
                   for i in d.state["issues"].values()):
                return d.say("行为依据已失效，暂不回放旧流程。")
        extras={}
        if requirement:
            root=Path(__file__).resolve().parents[2]/"examples/states"
            if (not d.demo or key not in ("Bench::controller","Bench::DriveModes")
                    or d.state["native"].get("requirements.sysml")!=(root/"requirements.sysml").read_text("utf8")
                    or "requirements.sysml" not in d.state.get("locked",[])):
                return d.say("该状态机没有获准使用的轨迹要求与观测量绑定，不能证明满足。")
            extras=dict(requirement="Trial::ReturnToIdle",bindings=json.loads((root/"observations.json").read_text("utf8")))
        r=state_machine.simulate(d.w,d.rev,key,signals,path_budget=budget,**extras)
        d.sim=r
        d.steps=[]
        d.pair=[]
        d.study=None
        d.task="H4" if budget or requirement else "H3"
        d.proofs=[]
        d.proof_index=0
        current=r["current"]
        labels={s:self.label(s) for s in r["states"]}
        self.chart()
        ids={e["path"]:uid for uid,e in d.book.items.items()}
        if r["trace"]:
            for step in reversed(r["trace"]):
                d.proofs.extend(d.book.proofs.get(ids.get(step["path"]),[]))
        d.proofs+=d.book.proofs.get(ids.get(current),[])
        if budget:
            survey=r["pathSurvey"]
            hidden="、".join(self.label(s) for s in survey["unreachable"][:4])
            paths=[c for c in survey["cases"] if c["status"]=="stable"]
            self.observations=(key,d.rev,paths)
            status=("固定条件下不可达的状态有"+hidden+"。" if hidden else "固定条件下所有状态均可达。") if (
                    survey["reachabilityComplete"]) else "搜索受限或存在未决条件，未访问的状态不能判为不可达。"
            return d.say(f"已到达 {survey['statesVisited']} / {len(r['states'])} 个状态。"+status)
        message=prefix+"当前处于"+labels[current]+"。"
        if r["status"]!="stable":
            message+=RESULTS.get(r["status"],"条件未决。")
        elif r["trace"] and (a:=r["trace"][-1].get("action")):
            message+="记录动作“"+self.label(a)+"”。"
        if r.get("traceCheck"):
            proof=r["traceCheck"]
            message+={"satisfied":"本次轨迹满足启动后回到待机的要求。",
                      "violated":"本次轨迹违反启动后回到待机的要求。",
                      "not_applicable":"未达到启动条件，轨迹要求不适用。"}.get(proof["status"],"无法证明本次轨迹满足要求。")
            if proof["status"]=="violated":
                message+="复现顺序为"+"、".join(self.label(e) for e in signals[:6])+"。"
        if not signals and r["events"] and not requirement:
            available=[self.label(e["event"]) for e in r["transitions"] if e["source"]==current and e["event"]]
            if available:
                message+="当前可核对的事件有"+"、".join(available[:4])+"。"
        return d.say(message)

    def turn(self,q):
        d=self.d
        has=lambda p:re.search(p,q)
        if has("生成|提取|构建|建立|解析") and has("流程|状态机|行为"):
            if not d.config.get("behavior"):
                return d.say("当前范围未启用流程编辑。请先打开包含流程资料的工程。")
            supplied=self.source()
            names=[k for k in supplied["candidates"] if d.source_name(k) in q]
            candidates=names or supplied["candidates"]
            if len(candidates)!=1:
                return d.say("请明确一份本地流程说明，避免把不同流程合并。")
            return self.extracted(candidates[0])
        if has("设为|设置为|改成|改为|增加|新增|添加|删除|移除|替换为|调整为|改名"):
            return self.edit(q)
        key=self.machine(q)
        if not key:
            return d.say("没有唯一的状态机。请明确对象或提供流程说明。")
        events=list(d.sim["inputs"][:d.sim["consumed"]]) if d.sim and key==d.sim["machine"] else []
        if has("可达|探索|异常分支|检查分支|搜索所有") and not has("如何到达|如何进入|怎样到达|怎么到达"):
            m=has(r"预算(?:为)?\s*(\d+)")
            budget=int(m[1]) if m else 120
            require(1<=budget<=256,"state.path_budget","invalid")
            return self.run(key,events,budget=budget)
        if has("验证轨迹|核对轨迹|检查轨迹|轨迹要求|轨迹需求"):
            return self.run(key,events,requirement=True)
        if has("如何到达|如何进入|怎样到达|怎么到达|复现.*分支|如何复现"):
            if not self.observations or self.observations[:2]!=(key,d.rev):
                return d.say("当前状态机还没有同版的可达性检查结果。请先要求检查可达性。")
            name=re.sub("^(?:请|帮我|我想知道|告诉我)*(?:如何到达|如何进入|怎样到达|怎么到达|如何复现|复现)(?:状态)?","",q)
            candidates=[e for e in self.observations[2] if name in
                        (self.label(e["current"]),self.label(e["current"])+"分支",self.label(e["current"])+"状态")]
            if len(candidates)==1:
                signals=candidates[0]["inputs"]
                return self.run(key,signals,prefix="复现顺序为"+("、".join(self.label(e) for e in signals) or "初始状态")+"。")
            return d.say("目前没有可重放的到达路径。")
        if has("重置|重新开始|回到初始|复位仿真"):
            return self.run(key,[])
        if has("回退|后退|倒退|退一步"):
            return self.run(key,events[:-1])
        if not d.sim or d.sim["machine"]!=key:
            self.observations=None
            self.run(key,[])
        signals,text=_signals(q,d.sim["events"],self.label)
        if has("从头|依次回放|回放事件"):
            events=[]
        if signals:
            return self.run(key,events+signals)
        if not text or re.fullmatch(r"(?:.*)(状态机|电机控制|仿真|模型|流程|回放)",text):
            return self.run(key,events)
        known=[self.label(event) for event in d.sim["events"]]
        if has("发送|触发|输入|事件|回放|发生|出现|收到|发出") or any(v in q for v in known):
            sample="、".join(known[:4])+("等" if len(known)>4 else "")
            return d.say("事件无法完整匹配，没有执行部分序列。"+("当前模型有"+sample+"。" if sample else "尚未声明事件。"))
        return self.run(key,events)


def trial_view(trial,offset=0):
    """Only measurements and approved labels. Probe programs never reach the browser."""
    metrics={"events":"已处理的事件次数","entries":"到达次数","first_entry":"首次到达步数","final":"最终处于",
             "transitions":"迁移次数","steps":"迁移总数","consumed":"已处理的事件总数"}
    details=trial.get("rule",{}).get("details",())
    bound=next((r for r in details if r.get("file")==trial["file"] and r.get("line")),None)
    readings=[]
    for name,r in trial["observations"].items():
        value=r["value"]
        readings.append(dict(name=name,metric=metrics[r["metric"]],target=(r.get("target") or "").split("::")[-1],
                             value="未知" if value is None else ("是" if value else "否") if type(value) is bool else str(value)))
    require(0<=offset<len(readings),"agent.offset","observation window")
    return dict(name=trial["requirement"].split("::")[-1],status=trial["status"],label=VERDICT[trial["status"]],
                location=(trial["file"]+f' · 第 {bound["line"]} 行') if bound else None,
                observations=readings[offset:offset+4],offset=offset,total=len(readings),
                note=("按指定映射试算 · 仅此轨迹 · 未验证实物"+
                      (f" · 第 {offset+1} 至 {min(len(readings),offset+4)} 项，共 {len(readings)} 项" if len(readings)>4 else "")))
