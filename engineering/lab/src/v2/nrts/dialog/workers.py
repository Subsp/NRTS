"""Bridge conversational requests to the existing leased investigative workers."""
import re
import secrets

from .. import investigations,intent
from ..kernel import Problem,require
from . import analysis,mutations
from .scenes import cards,compact,node

MODEL_PREFIX=re.compile(r"^(?:请|用|让|使用|请用)(?:外部)?模型\s*[，,：: ]*")
NO_SEND=re.compile(r"不要|不用|别用|只在本地|仅在本地|不允许|禁止|不得|暂不|不发|不提交|取消|不许|别发|假如|举例|例如")


EVENTS={
    "manual_identity":"复读器件型号和厂商","manual_reopen":"按文件并行回查手册","manual_compare":"对照工况、修订和限值类别",
    "equipment_scopes":"核对设备范围","scope":"固定当前工程和修订","inspect":"核对目标与依据","plan":"选择工程工具",
    "model_route":"沿实际端点追踪","model_plan":"等待模型规划","native_check":"重新执行工程规则",
    "compile_proposal":"编译修改草稿","board_pair":"核对两端网络","study_series":"逐段核验",
    "role_path":"追踪流向","role_rate":"核算传输负载","role_rules":"复核工程约束",
    "cross_review":"独立复核结果","pin":"匹配资料快照","read_and_recheck":"补读原始资料",
    "source_search":"检索授权资料","native_eval":"求值工程参数","compile_equipment":"编译整机结构",
    "parallel":"分配并行调查","report":"整理结论","blocked":"保留待查项","control":"调整任务",
    "team":"分配独立要求","planner1":"核对第一项","planner2":"核对第二项","planner3":"核对第三项",
    "reviewer":"交叉检查各项身份","stop":"调查已中止","extract_procedure":"核对行为来源",
}


def entries(d):
    return investigations.browser(d.w,"conversation",dict(channel=d.channel))["entries"]


def restore(d):
    if d.runner and d.book.default:
        for e in entries(d):
            if not e["current"]:
                continue
            if e.get("work") and e["status"] in ("waiting","working","paused","failed","exhausted"):
                d.job=e["task"]
                d.waiting=e["status"] in ("waiting","working")
                break
            if e["status"]=="answered":
                d.previous=e
                break


def submit(d,q,uid=None,*,mode="local",design=None,team_repeat=False,reset=False):
    require(not d.live,"agent.mode","offline investigation disabled in live dialogue")
    if not d.runner:
        return d.say("这个工程未启用调查服务。")
    uid=uid or d.focus or d.book.default
    if not uid:
        return d.say("这里还没有可调查的对象。可以先从已授权资料建模。")
    args=dict(base=d.rev, id=uid, question=q, mode=mode, request=secrets.token_hex(16),channel=d.channel)
    if design:
        args["design"]=design
    if mode!="local":
        from ..model_planner import fixture
        if not d.runner.provider or not fixture(d.state) or design:
            return d.say("该工程没有启用外部模型。仍可在本地调查，没有发送资料。")
    if (not reset and d.previous and d.previous["target"]["id"]==uid and d.previous["base"]==d.rev
            and d.previous["target"].get("design")==design
            and (team_repeat or not d.previous.get("reply",{}).get("work",{}).get("team"))):
        args["parent"]=d.previous["task"]
    job=d.runner.dispatch(d.w,d.lib,d.key,args)
    d.job=job["entry"]["task"]
    d.waiting=True
    d.ask_text=q
    return d.say("正在查当前工程。可以随时说暂停或提出新的调查目标。")


def current(d):
    found=next((r for r in entries(d) if r["task"]==d.job),None)
    require(found and found["current"],"investigation.stale","no current task")
    return found


def control(d,action,question=None,*,external=False):
    require(not d.live,"agent.mode","offline investigation disabled in live dialogue")
    if not d.job:
        return d.say("当前没有可控制的调查任务。")
    task=current(d)
    d.task="J3"
    if task["status"] in ("cancelled","expired","stale"):
        d.job=None
        d.waiting=False
        return d.say("这项任务已关闭，不能再接续。没有写入工程。")
    if action=="cancel":
        investigations.browser(d.w,"cancel_question",dict(channel=d.channel,task=d.job,base=d.rev))
        d.job=None
        d.waiting=False
        return d.say("已取消，旧任务不能再写回结果。")
    remote=task["work"]["mode"] in ("model","team")
    if action in ("resume","retarget"):
        if external!=remote:
            return d.say("这项调查由外部模型处理。没有发送新消息。要继续可说“请模型继续当前调查”，或“请模型改查”并说明新目标。"
                         if remote else "这是本地调查。没有把本地问题交给外部模型。可以先取消当前调查。")
        if remote and question and NO_SEND.search(question):
            return d.say("未发送新问题，原调查目标没有改变。")
    args=dict(action=action,task=d.job,base=d.rev,channel=d.channel,generation=task["work"]["generation"])
    if question:
        args["question"]=question
    d.runner.dispatch(d.w,d.lib,d.key,args,control_action=True)
    d.waiting=action!="pause"
    if question:
        d.ask_text=question
    return d.say({"pause":"已暂停。接下来可以继续或调整目标。也可以说“把调查留到下次启动”。","resume":"正在从固定的工程修订继续。","retarget":"已更换目标，旧结果不再生效。"}[action])


def progress(d):
    if not d.waiting:
        return d.say(d.answer)
    task=current(d)
    state=task["status"]
    events=task.get("work",{}).get("events",[])
    if state in ("waiting","working"):
        action=EVENTS.get(events[-1]["step"],"核对工程") if events else "等待调查员接手"
        return d.say("正在"+action+"。")
    d.waiting=False
    if state!="answered":
        if d.view.get("manualReview"):
            d.handbook=None
            d.proofs=[]
            d.original=""
            d.view=cards("手册核对已停用",[],note="没有显示上一轮的数值。")
        return d.say({"failed":"调查未完成，没有写入工程。可以更换目标或继续执行。",
                      "paused":"调查已暂停。","cancelled":"调查已取消。"}.get(state,"本次任务已失效，请重新调查。"))
    d.job=None
    d.previous=task
    return present(d,task)


def summarize(d):
    if not d.previous:
        return d.say("还没有完成的调查。")
    events=d.previous.get("work",{}).get("events",[])
    done={}
    for event in events:
        key=event["step"]
        if key in EVENTS and key not in ("scope","plan","report"):
            done[key]=EVENTS[key]
    d.view=cards("本次实际调用",[node(k,v,"只读核对") for k,v in done.items()],limit=d.limit)
    return d.say(f"共记录 {len(events)} 次执行进度。"+("最后做过交叉核对。" if "cross_review" in done else "各步骤按实际调用列出。"))


def present(d,task):
    result=task["reply"]
    text=result["text"]
    work=result.get("work",{})
    plan=work.get("plan",{})
    diagram=work.get("diagram",{})
    intent=plan.get("intent")
    d.proofs=work.get("citations",[])
    d.proof_index=0
    from . import readings,handbook
    if work.get("manual"):
        return handbook.open_result(d,work["manual"])
    d.handbook=None
    if intent=="manual" or intent=="followup" and d.view.get("manualReview") and not any(
            work.get(k) for k in ("readings","proposal","choices")):
        d.original=""
        d.proofs=[]
        d.sources=None
        d.view=cards("手册查证 · 未选定",[],note="未确认实物适用性，也未写入工程。")
        return d.say(text)
    if response:=readings.record(d,work):
        return response
    if intent=="assembly" and work.get("scopeSelection"):
        from . import scopes
        return scopes.resume(d,work["scopeSelection"])
    d.team_task=task["task"] if work.get("team") else None
    if work.get("team") and not work.get("commands"):
        return team_result(d,work)
    if work.get("commands"):
        d.task="E3" if any(c.get("op")=="set" for c in work["commands"]) else "E1"
        return mutations.propose(d,dict(kind="edit",commands=work["commands"]),team_task=d.team_task)
    if work.get("proposal"):
        d.task="C4" if intent=="followup" else "A4"
        return mutations.propose(d,work["proposal"])
    if intent=="capacity":
        from . import frame_review
        return frame_review.render(d,work,text)
    if diagram.get("kind")=="route":
        a,b=diagram["start"],diagram["end"]
        return analysis.trace(d,a,b,diagram["mode"])
    if diagram.get("kind")=="focus":
        d.focus=diagram["focus"]
        d.overview(focus=d.focus,scope=d.book.principal(d.focus),facet=diagram["facet"])
        return d.say("已定位到"+d.book.path(d.focus)+"。")
    if diagram.get("kind")=="procedure":
        return d.behavior.extracted(diagram["doc"])
    if diagram.get("kind")=="series":
        return analysis.limits(d,diagram["start"],diagram["end"],diagram["phase"])
    if diagram.get("kind")=="channels":
        return analysis.channel(d)
    if intent=="inspect":
        info=work.get("inspection") or {}
        uid=info.get("id")
        if uid not in d.book.items or not d.book.includes(uid):
            # The dispatch target may only be the starting selection. Never infer
            # that an older report without a subject referred to the same item.
            d.proofs=[]
            return d.say("调查回执缺少当前范围内的对象标识。请重新核对这个对象。")
        return inspect_view(d,uid,info,task["question"])
    return d.say(text)


def inspect_view(d,uid,info,question):
    """Tie the answer, projection and follow-up scope to the inspected identity."""
    from dataclasses import replace
    from ..atlas.explore import point_key
    from ..atlas.desk import Desk
    from ..atlas.graph import Graph
    d.remember()
    d.focus=uid
    d.steps=[]
    d.study=d.last_route=None
    d.pair=[]
    d.proof_index=0
    if info.get("stale"):
        d.proofs=[]
        d.view=cards("依据待复查",[],note="已停止使用旧声明。")
        return d.say("依据已失效，请先重新核对相关资料。")
    item=d.book.items[uid]
    part=item["kind"]=="part"
    ports=[k for k in d.book.children[uid] if d.book.items[k]["kind"]=="port"]
    require(info.get("portCount")==len(ports),"investigation.stale",uid)
    wants_ports=part and bool(re.search("接口|端口|检查当前对象|核对当前对象",question))
    if wants_ports and d.open_graph():
        if not d.desk or not d.desk.g:
            d.desk=Desk(d)
            d.desk.g=Graph(d,d.desk.instrument)
        g=d.desk.g
        require(uid in g.nodes,"view.entity",uid)
        d.desk.show(replace(point_key(g,uid,section="ports"),key=uid))
        require(d.view.get("anchor")==uid and d.view["totalPorts"]==len(ports),"view.entity",uid)
    else:
        d.overview(scope=d.book.principal(uid),focus=uid)
    d.focus=uid
    d.task="C1"
    d.view=dict(d.view,inspectedObject=uid)
    name=d.book.path(uid,2) if not part else d.book.name(uid)
    scope=info["scope"]
    if re.search(r"适用|工况|条件|版本",question):
        if not scope:
            return d.say(name+" 没有可确认的版本与适用条件。")
        return d.say(name+" 的适用范围 · "+"、".join(scope)+"。未核实实物适用性。")
    names=info["models"]
    if len(names)>1:
        desc=f"有 {info['modelCount']} 个型号候选，尚未确定。"
    elif names:
        desc="来源声明型号 "+names[0]+"。"
    elif item.get("definition") in d.book.items:
        desc="声明类型为 "+d.book.name(item["definition"])+"，未确认实物型号。"
    else:
        desc="没有与当前对象直接绑定的型号。"
    if wants_ports:
        desc+=f"有 {len(ports)} 个直接端口。"
        if d.view.get("moreParts"):
            desc+="可继续看下一组。"
    if scope:
        desc+="适用范围 · "+scope[0]+"。"
    return d.say(name+"。"+desc)


def team_context(d):
    prior=d.previous
    if not prior or prior["base"]!=d.rev or prior["task"]!=getattr(d,"team_task",None):
        return None
    if prior["target"]["id"]!=(d.focus or d.book.default):
        return None
    work=prior["reply"].get("work",{})
    if not work.get("team"):
        return None
    return work


def team_result(d,work):
    from ..assistant import REASONS
    local=work.get("coordination",{}).get("method")=="local"
    goals=work.get("coordination",{}).get("goals",[])
    hints={"model.single_violation":"独立检查违反约束","model.role":"每项只接受一个独立操作",
           "model.clarify":"对象、值或单位不明确","model.transport":"服务没有返回",
           "model.timeout":"本次超时","kernel.unavailable":"本地编译未完成",
           "assistant.missing":"找不到指定对象","assistant.ambiguous":"请明确所属部件"}
    rows=[]
    for i,role in enumerate(work["team"]):
        label="第 "+str(role["role"])+" 项"
        code=role.get("code")
        tag="需补充" if code else "沿用单项核对" if role.get("retained") else "单项通过"
        detail=(hints.get(code) or REASONS.get(code,"独立核验未通过")) if code else (
            "重试后通过" if role.get("attempts",1)>1 else "已核对")
        if i<len(goals):
            detail+=" · "+goals[i]
        rows.append(node(str(i),label,detail,tag=tag,tone="warning" if code else ""))
    d.view=cards("本地分工核对" if local else "模型分工核对",rows,limit=d.limit)
    pending=bool(d.pending and d.candidates==work.get("commands"))
    checked=sum(bool(x.get("status")=="checked") for x in work["team"])
    violations=(d.review["result"].get("checks",{}).get("violated",0)
                if d.review and "editRows" in d.review and work.get("commands")==d.candidates else 0)
    verdict=("整批核验通过，尚未写入" if pending else f"整批违反 {violations} 项约束" if violations else
             "同一目标存在不同改法" if work.get("reason")=="collision" else
             "交叉核对未通过" if work.get("reason")=="review" else
             "交叉核对未完成" if work.get("reason")=="review_unavailable" else "没有可写入的整批提议")
    d.view["teamReview"]=dict(checked=checked,total=len(rows),verdict=verdict,pending=pending,violations=violations)
    d.task="J2"
    if work.get("reason")=="collision":
        return d.say("多项要求改动同一目标，未合并。请明确保留的改法，或重新指定其中一项。")
    if work.get("reason")=="review_unavailable":
        if work.get("coordination",{}).get("reviewCode")=="model.budget":
            return d.say("单项已核对，模型调用预算已用完。交叉复核未完成，不能写入。")
        return d.say("单项已核对，交叉复核没有返回结论。没有写入。可说“请模型只重试交叉复核”。")
    if work.get("reason")=="review":
        return d.say("交叉检查发现要求与提案不一致。本次没有合并，也没有写入。")
    blocked=[item for item in work["team"] if item.get("code")]
    if blocked:
        numbers="、".join(str(row["role"]) for row in blocked)
        kept="其他结果已保留，" if len(blocked)<len(work["team"]) else ""
        return d.say("第 "+numbers+" 项未通过。"+kept+"整组没有写入。"+
                     ("可以只重述有问题的那一项。" if local else f"可说“请模型重试第{blocked[0]['role']}项”，或完整重述这一项。"))
    if work.get("blocked"):
        return d.say("单项核对通过，联合检查失败。"+REASONS.get(work["blocked"],"本次没有写入。"))
    if d.review and "editRows" in d.review and work.get("commands")==d.candidates:
        r=d.review["result"]
        if r["checks"]["violated"]:
            return d.say(f"单项核对分别通过，合起来违反 {r['checks']['violated']} 项约束。不能写入。可以问我为什么违反。")
        if not r["eligible"]:
            return d.say("单项核对分别通过，整批变更未通过工程检查，不能保存。")
    if d.pending:
        return d.say("各项已分别核对，联合检查通过。仍未写入。可以说“返回提议”核对整批变更。")
    return d.say("各项已分别核对。当前没有可确认的提议，请核对联合检查结果。")


def team_turn(d,raw):
    from .. import team_review
    text=raw.strip()
    q=text.strip("。！？!?")
    older=team_context(d)
    if team_review.STATUS.fullmatch(q):
        return team_result(d,older) if older else d.say("当前选区没有可回看的分工记录。")
    model=MODEL_PREFIX.match(q)
    core=q[model.end():] if model else q
    fresh=team_review.GROUP.fullmatch(core)
    fix=team_review.correction(core)
    review=team_review.REVIEW_AGAIN.fullmatch(core)
    if not fresh and not fix and not review:
        return
    if (fix or review) and not older:
        if d.pending:
            d.discard()
            d.review=None
            d.candidates=[]
            d.overview()
        return d.say("当前没有可更正的分工提议。请说明对象和改法，或重新提出整组要求。")
    if team_review.BAD.search(text) or re.search(intent.DONT,text) or model and NO_SEND.search(text):
        if d.pending:
            d.discard()
            d.review=None
            d.candidates=[]
        return d.say("没有发起修改。请明确给出每项要求，核对完提议后再决定是否写入。")
    if fix or review:
        record=older.get("coordination",{})
        method=record.get("method")
        problem=None
        if method not in ("local","model"):
            problem="这组核对记录不完整，需重述整组要求。"
        elif method=="model" and not model:
            problem="这组使用外部模型。未发送新消息。要继续可说“请模型”再说明要更正的项或重试交叉复核。"
        elif method=="local" and model:
            problem="这组要求只在本地核对。没有把此前的内容交给外部模型。"
        elif review and (method!="model" or older.get("reason")!="review_unavailable"):
            problem="没有中断的交叉复核。已经给出异议的提案需要先更正，不能原样重试。"
        elif fix:
            rows=older["team"]
            try:
                team_review.revised_goal(record.get("goals",[]),rows,team_review.INDEX[fix[1]],fix[2],
                                         model=method=="model")
            except Problem as exc:
                problem={"assistant.team_scope":f"这次只分了 {len(rows)} 项，没有该项。请说明要改哪一项。",
                         "assistant.team_unchanged":"这一项已经单独通过。请说明新的要求，或更正未通过的项。",
                         "assistant.team_value":"还没核实这一项的参数。请完整重述这一项的对象、数值和单位。",
                         "author.unit":"请使用原来的单位，或完整重述这一项的对象、数值和单位。",
                         "assistant.team":"一次只更正一项。请简短说明这一项的新要求。"}.get(exc.code)
                if not problem:
                    raise
        if problem:
            active=d.team_task
            d.discard()
            d.review=None
            d.candidates=[]
            d.team_task=active
            team_result(d,older)
            return d.say(problem+" 整组未写入。")
    if not d.lib or not d.config.get("draft") or not d.config.get("authoring"):
        return d.say("当前工程未授权编辑。仍可进行只读调查。")
    d.discard()
    d.review=d.choice=d.wire=None
    d.candidates=[]
    d.task="J2"
    if model:
        return submit(d,fresh[1] if fresh else core,mode="team",team_repeat=bool(fix or review))
    return submit(d,text,team_repeat=bool(fix))
