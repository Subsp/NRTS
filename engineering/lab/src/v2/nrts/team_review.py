"""Run bounded, independent local edit reviews on one immutable model revision.

No external provider or write capability is needed. Every unblocked set goes
through the normal joint native preview, and only the host may offer it.
"""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import re

from . import intent
from .authoring import Composer
from .edit_request import MEASURE,SEPARATOR
from .example_terms import EXAMPLE_NAMES
from .kernel import Problem,digest,packed,require

GROUP=re.compile(
    r"^(?:请你|请|帮我|麻烦|让|用|采用|安排|交给|在本地|本地)*"
    r"(?:(?:两|三|2|3|多)(?:位|个)?(?:角色|智能体|助手|人)|分工|并行提案|交叉复核|分头|并行核对|并行检查)"
    r"(?:在本地|并行|分别|独立|分工|交叉|进行|协作|帮我|提案|核对|复核|检查|评估|修改|一下|下面|以下|这几条|这些|改动|变更|两项|三项|[，,：: ])*"
    r"(.+)$",re.S)
CORRECT=re.compile(
    r"^(?:请|只|帮我|把|将|仅|重新|更正|修正|调整|重做|重试|重查|重审|复查|核对)*"
    r"第\s*([123一二三两])\s*(?:项|条|个角色|个任务|处)"
    r"\s*(?:改成|改为|换成|换为|应该是|应为|调到|调整为|重做|重新核对|重新检查|重试|重查|再试|再查|修正|更正|重新试试|再试一次|[：:，,])"
    r"[，,：: ]*(.*)$",re.S)
RETRY=re.compile(r"^(?:请|只|帮我|仅|再|重新)*(?:重试|重做|复查|重查|再查|重新核对|重审)\s*第\s*([123一二三两])\s*(?:项|条|个角色|个任务)(?:一次|试试|吧)?$")
REVIEW_AGAIN=re.compile(r"^(?:请|只|帮我|仅|再)*(?:重试|重做|再做|重新做|重新进行|再试一次)(?:一下)?(?:交叉复核|交叉检查|独立复核|复核任务)(?:一次|吧)?$")


def correction(q):
    if m:=RETRY.fullmatch(q):
        q="第"+m[1]+"项重试"
    return CORRECT.fullmatch(q)


STATUS=re.compile(r"^(?:我想|请|帮我|看|查看|说说|回顾|展开|显示|说明|告诉我|核对|刚才|这次|的)*"
                  r"(?:角色|各角色|各个角色|分工|多角色|并行|交叉复核|各项|协作)"
                  r"(?:分工|各自|的|结果|情况|结论|状态|怎么查的|如何|有哪些|任务|详情|提案|进度|过程|记录|明细|怎么样|呢|通过了吗)*$")
BAD=re.compile(r"不要|不许|不准|禁止|假设|如果|取消|别改|是否|能否|[?？]|(?:批准|同意|确认)(?:全部|执行|修改|写入)?")
INDEX=dict(zip("一二两三123",(0,1,1,2,0,1,2)))


def _identity(index,goal,names):
    """Bind each assignment alone, without siblings' aliases as a fallback."""
    commands=index.commands(goal,names)
    require(len(commands)==1,"model.role","one independent operation per assignment")
    return commands[0]


def _reads(command):
    return list(dict.fromkeys(command[k] for k in ("target","parent","left","right","definition","payload")
                              if command.get(k)))


def _conflicts(state,commands):
    assigned=set()
    named=set()
    for cmd in commands:
        key=cmd.get("target")
        if key:
            if key in assigned:
                return True
            assigned.add(key)
        if cmd.get("name"):
            owner=cmd.get("parent") or state["items"].get(key,{}).get("owner")
            if owner:
                pair=(owner,cmd["name"])
                if pair in named:
                    return True
                named.add(pair)
    return False


def revised_goal(goals,roles,index,replacement,*,model):
    """Validate the same one-role correction before queueing and inside the worker."""
    require(len(roles)==len(goals) and 0<=index<len(goals),"assistant.team_scope","role index")
    role=roles[index]
    checked=role["status"]=="checked"
    replacement=intent.clean(replacement)
    if not replacement:
        require(not (model and checked),"assistant.team_unchanged","unchanged checked role")
        return goals[index],None
    require(len(re.split(SEPARATOR,replacement))==1,"assistant.team","one role only")
    anchor=None
    if value:=re.fullmatch(MEASURE,replacement):
        effect=role.get("effect",{})
        require(checked and effect.get("op")=="set" and effect.get("before"),
                "assistant.team_value","missing verified target")
        if model:
            edit=role.get("proposal",{})
            require(edit.get("op")=="set","assistant.team_value","missing checked parameter")
            number,unit=value.groups()
            require(intent.UNITS.get(unit,unit)==edit["unit"],"author.unit","retain the original unit")
            require(Decimal(edit["value"])!=Decimal(number),"assistant.team_unchanged","unchanged parameter")
            anchor=dict(edit,value=number)
        replacement="把"+effect["before"]+"改为"+replacement
    require(not (model and checked and goals[index]==replacement),
            "assistant.team_unchanged","unchanged checked role")
    require(len("；".join([*goals[:index],replacement,*goals[index+1:]]))<=1400,
            "assistant.team","assignment size")
    return replacement,anchor


def _goals(s,context):
    text=s.claim["question"].strip()
    require(not BAD.search(text) and not re.search(intent.DONT,text),"assistant.team","no implicit edits or approvals")
    if m:=GROUP.fullmatch(intent.clean(text)):
        goals=[intent.clean(x) for x in re.split(SEPARATOR,m[1])]
        require(2<=len(goals)<=3 and all(goals),"assistant.team","two or three independent goals")
        return goals,None
    change=correction(intent.clean(text))
    prior=(s.claim.get("previous") or {}).get("reply",{}).get("work",{})
    record=prior.get("coordination",{})
    require(change and record.get("method")=="local" and record.get("context")==context and
            record.get("base")==s.base,"assistant.team_scope","no current same-revision team")
    goals=record["goals"][:]
    selected=INDEX[change[1]]
    require(0<=selected<len(goals) and 2<=len(goals)<=3,"assistant.team_scope","unknown role")
    goals[selected],_=revised_goal(goals,prior["team"],selected,change[2],model=False)
    return goals,(selected,prior)


def recognize(text,previous):
    return bool(GROUP.fullmatch(intent.clean(text)) or
                (previous and previous.get("reply",{}).get("work",{}).get("coordination") and
                 correction(intent.clean(text))))


def plan(s,state):
    target=s.claim["target"]["id"]
    grants=s.lib.author_files(s.key,state) if s.lib else []
    require(grants and s.lib.projects[s.key].get("draft"),"author.disabled","draft")
    context=digest(packed([s.base,target,sorted(grants),state["native"]]).encode())
    goals,revisit=_goals(s,context)
    names=EXAMPLE_NAMES if getattr(s.lib,"is_example",False) else None
    evidence=dict(method="local",base=s.base,context=context,goals=goals)
    s.event("team","按同一工程修订独立核对 "+str(len(goals))+" 项要求。")
    old=revisit[1]["team"] if revisit else None

    def worker(index,goal):
        ticket="planner"+str(index+1)
        for attempt in (1,2):
            try:
                with s.tool(ticket):
                    cmd=_identity(intent.Index(state,target),goal,names)
                    for key in _reads(cmd):
                        trace=s.inspect(key)
                        require(trace["element"]["id"]==key and trace["revision"]==s.base,
                                "investigation.stale","role target changed")
                    signature=digest(packed([context,goal,cmd]).encode())
                    # Reuse only the independent result. The union is always recompiled.
                    if (old and index!=revisit[0] and old[index].get("status")=="checked" and
                            old[index].get("digest")==signature):
                        s.event(ticket,"原要求、对象、修订和可改范围未变。复用单项检查，仍将联合复验。","retained")
                        return cmd,dict(old[index],retained=True)
                    _,_,effects=Composer(state,grants).build([cmd])
                    row=effects[0]
                    require(not row["violated"],"model.single_violation",ticket)
                    return cmd,dict(role=index+1,attempts=attempt,status="checked",digest=signature,
                                    inspected=_reads(cmd),effect=row,retained=False)
            except Problem as exc:
                if exc.code.startswith("investigation."):
                    raise
                if exc.code=="kernel.unavailable" and attempt==1:
                    s.check()
                    s.event(ticket,"仅重试未返回的本地编译。","retry")
                    continue
                return None,dict(role=index+1,attempts=attempt,status="blocked",code=exc.code)

    with ThreadPoolExecutor(max_workers=len(goals),thread_name_prefix="nrts-local-review") as pool:
        jobs=[pool.submit(worker,i,goal) for i,goal in enumerate(goals)]
        results=[f.result() for f in jobs]
    s.check()
    team=[row for cmd,row in results]
    commands=[cmd for cmd,row in results]

    def blocked(reason):
        return dict(intent="team_blocked",team=team,reason=reason,coordination=evidence)

    if not all(commands):
        return blocked("partial")
    if _conflicts(state,commands):
        return blocked("collision")
    with s.tool("reviewer"):
        # Independently parse the intact batch. Cross-clause name shadowing,
        # changes of meaning or altered native identities invalidate the proposal.
        try:
            batch=intent.Index(state,target).commands("；".join(goals),names)
        except Problem:
            return blocked("review")
        if batch!=commands:
            return blocked("review")
        for cmd,row in zip(commands,team):
            effect=row["effect"]
            if (effect["op"]!=cmd["op"] or effect["file"] not in grants or
                    cmd.get("target") and effect["old"]!=cmd["target"]):
                return blocked("review")
    s.event("cross_review","逐项对象、操作和文件权限与整批要求相符。即将联合编译和复验约束。")
    return dict(intent="edit",commands=commands,team=team,coordination=evidence)
