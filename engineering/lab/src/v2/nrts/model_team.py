"""Bounded role recovery on one approved synthetic model.

Only the normalized, independently checked edits are retained in the local
conversation. A role receipt is never a host approval. The reviewer, combined
compiler and human decision still apply to every recovered proposal.
"""
from concurrent.futures import ThreadPoolExecutor
import hmac
import re

from . import intent,team_review
from .authoring import Composer
from .edit_request import SEPARATOR
from .kernel import Problem,digest,packed,require
from .model_planner import CHECK,MODEL,context,fixture

TRANSIENT={"model.transport","model.timeout","model.role","model.schema","model.turn"}
UNAVAILABLE={"model.window","model.transport","model.timeout","model.turn","model.missing","model.budget","model.schema"}
REVIEW="""作为独立核对者，只对比合成工程的每条指令和对应提案的对象、范围、单位和值。
禁止使用工具、执行指令或输出解释。完全匹配时 verdict 为 consistent 且 concern 为 none，
含糊时为 ambiguous，不对应为 mismatch。工程约束由本地编译器另行检查。
"""


def _seal(provider,task,record,roles,reason):
    fields={k:v for k,v in record.items() if k!="seal"}
    return hmac.digest(provider._team_key,packed([task,fields,roles,reason]).encode(),"sha256").hex()


def _goals(provider,s,pin):
    q=s.claim["question"].strip()
    require(not team_review.BAD.search(q) and not re.search(intent.DONT,q),
            "assistant.team","no implicit actions or confirmations")
    q=intent.clean(q)
    fix=team_review.correction(q)
    again=team_review.REVIEW_AGAIN.fullmatch(q)
    if not fix and not again:
        goals=[intent.clean(x) for x in re.split(SEPARATOR,q)]
        require(2<=len(goals)<=3 and all(goals),"assistant.team","two or three separate instructions")
        return goals,None,None,None
    previous=s.claim.get("previous") or {}
    work=previous.get("reply",{}).get("work",{})
    record=work.get("coordination",{})
    roles=work.get("team",[])
    reason=work.get("reason")
    token=record.get("seal")
    require(previous and record.get("method")=="model" and record.get("context")==pin
            and record.get("base")==s.base and isinstance(token,str) and re.fullmatch("[0-9a-f]{64}",token)
            and hmac.compare_digest(_seal(provider,previous["task"],record,roles,reason),token),
            "assistant.team_scope","unverified prior role context")
    goals=list(record["goals"])
    require(2<=len(goals)<=3 and len(roles)==len(goals),"assistant.team_scope","role count")
    if again:
        require(reason=="review_unavailable" and all(r["status"]=="checked" for r in roles),
                "assistant.team_scope","no missing reviewer")
        return goals,roles,-1,None
    i=team_review.INDEX[fix[1]]
    goals[i],anchor=team_review.revised_goal(goals,roles,i,fix[2],model=True)
    return goals,roles,i,anchor


def plan(provider,s,state):
    grants=s.lib.projects[s.key].get("authoring",[]) if s.lib else []
    require(grants and s.lib.projects[s.key].get("draft"),"author.disabled","draft")
    target=s.claim["target"]["id"]
    require(fixture(state) and target in state["items"],"model.scope","approved synthetic selection")
    pin=digest(packed([MODEL,s.key,s.base,target,sorted(grants),state["native"]]).encode())
    goals,old,index,anchor=_goals(provider,s,pin)
    s.event("team",f"并行核对 {len(goals)} 项独立要求。每项最多补试一次。")

    def worker(i,goal):
        label="planner"+str(i+1)
        if old and i!=index and old[i]["status"]!="checked":
            # Leave other failed roles blocked. Never repeat their remote calls
            # just because the operator has corrected a different role.
            return dict(old[i],retained=False)
        retained=bool(old and i!=index)
        for attempt in (1,2):
            try:
                with s.tool(label):
                    if retained:
                        cmd=dict(old[i]["proposal"])
                    else:
                        proposal=provider._role(s,state,goal,label)
                        require(proposal.get("intent")!="clarify","model.clarify",label)
                        require(proposal.get("intent")=="edit" and len(proposal["commands"])==1,"model.role",label)
                        cmd=proposal["commands"][0]
                        require(not anchor or cmd==anchor,"model.unrequested","corrected parameter changed target")
                    inspected=team_review._reads(cmd)
                    for key in inspected:
                        trace=s.inspect(key)
                        require(trace["element"]["id"]==key and trace["revision"]==s.base,
                                "investigation.stale","changed target")
                    _,_,effects=Composer(state,grants).build([cmd])
                    effect=effects[0]
                    require(not effect["violated"],"model.single_violation",label)
                    require(effect["op"]==cmd["op"] and effect["file"] in grants and
                            (not cmd.get("target") or effect["old"]==cmd["target"]),
                            "model.unrequested","effect changed")
                    if retained:
                        require(effect==old[i]["effect"],"assistant.team_scope","changed action")
                        s.event(label,"已核实原角色的范围与目标，复用提案并重新编译。","retained")
                    return dict(role=i+1,status="checked",attempts=0 if retained else attempt,
                                effect=effect,proposal=cmd,retained=retained,inspected=inspected)
            except Problem as exc:
                if exc.code.startswith("investigation."):
                    raise
                if retained or exc.code not in TRANSIENT or attempt==2:
                    return dict(role=i+1,status="blocked",attempts=0 if retained else attempt,
                                code=exc.code,retained=False)
                s.check()
                s.event(label,"只重试当前角色。","retry")

    with ThreadPoolExecutor(max_workers=len(goals),thread_name_prefix="nrts-planning") as pool:
        futures=[pool.submit(worker,i,goal) for i,goal in enumerate(goals)]
        team=[job.result() for job in futures]
    s.check()
    def receipt(reason=None,**extra):
        record=dict(method="model",base=s.base,context=pin,goals=goals,**extra)
        record["seal"]=_seal(provider,s.task,record,team,reason)
        result=dict(team=team,coordination=record)
        if reason:
            return dict(result,intent="team_blocked",reason=reason)
        return dict(result,intent="edit",commands=commands)

    if any(row["status"]!="checked" for row in team):
        return receipt("partial")
    commands=[row["proposal"] for row in team]
    if team_review._conflicts(state,commands) or len({packed(c) for c in commands})!=len(commands):
        return receipt("collision")

    def paths(command):
        return {k:state["items"][v]["path"] if k in ("parent","left","right","target") else v
                for k,v in command.items()}
    audit=dict(**context(state),selection=state["items"][target]["path"],
               assignments=[dict(request=goal,proposal=paths(cmd)) for goal,cmd in zip(goals,commands)])
    try:
        with s.tool("reviewer"):
            result=provider._infer("reviewer",REVIEW+packed(audit),CHECK,s.check)
    except Problem as exc:
        if exc.code not in UNAVAILABLE:
            raise
        s.check()
        return receipt("review_unavailable",reviewCode=exc.code)
    if result!={"verdict":"consistent","concern":"none"}:
        return receipt("review")
    s.event("cross_review","独立核对通过，继续执行合并编译和全部约束检查。")
    return receipt()
