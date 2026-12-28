"""Conversational entry for explicitly deferred read-only investigations."""
import re

from .. import handoff
from ..kernel import Problem
from . import workers
from .scenes import cards,node

KEEP=re.compile(r"(?:请|帮我|先|现在|麻烦|把|将|这次|当前|这项|这份|这个|调查|任务|暂停|，|,|并|然后|一下)*"
                r"(?:保留|留到|留给|留着|保存到|保留到|记住|下次|重启后)"
                r"(?:只读|调查|上次|这次|任务|这项|这个|并|下次|重启后|，|,|再|等|程序|启动|打开|重开|重启|后|时|继续|接着|接续|提醒我|查|核对|工作台|到|再说|吧)*")
USE=re.compile(r"(?:请|帮我|现在|可以|麻烦)*(?:接续|继续|接着|恢复|重查|重新检查|重新核对|继续查)"
               r"(?:上次|重启前|之前|先前|刚才|留存|保留|保存|暂停|留到这次|的|那次|那项|那条|未完成|没查完)+"
               r"(?:本地|只读|调查|任务|问题|核对|工作|查|吧)*")
DROP=re.compile(r"(?:请|帮我|现在|麻烦)*(?:放弃|取消|不用继续|不再继续|丢弃)"
                r"(?:上次|重启前|之前|保留|留存|暂停|的|那项|那次)+(?:本地|只读|调查|任务|续查|问题|核对|吧)+")
PROGRESS=re.compile(r"(?:请|现在|帮我|看看|看|当前|报告|查看|说说|这次|调查|任务|的|到|查|做到|进行到|执行到)*"
                    r"(?:进度|哪一步|哪儿|哪里|哪了|查得怎么样)(?:如何|呢|了|怎样|怎么样|情况|多少|吗)*[?？]?")
ERRORS={
    "handoff.scope":"只能保留独立的本地只读调查。修改、外部模型和依赖先前对话的问题不能跨启动接续。",
    "handoff.unavailable":"当前系统不能保留跨启动调查，仍可在本窗口继续。",
    "handoff.occupied":"已有一项调查留到下次启动，没有覆盖。当前任务仍可在本窗口处理。",
    "handoff.stale":"没有可接续的同版调查。可以直接重新说明要核对的问题。"
}


def offered(d):
    return d.runner and not (d.job or d.active_group or d.pcb or (d.desk and d.desk.is_board)) and handoff.offered(d.w,handoff.scope(d.lib,d.key,d.w),d.launch,d.rev)


def turn(d,raw):
    text=re.sub(r"[ \t　]+","",raw.strip()).rstrip("。！!")
    if d.job and PROGRESS.fullmatch(text):
        return progress(d)
    keep=(KEEP.fullmatch(text) and re.search("下次|重启|重开",text) and
          re.search("暂停|留到|留给|保留|记住|保存到|继续|接着|接续",text))
    drop=DROP.fullmatch(text)
    resume=USE.fullmatch(text)
    if not (keep or drop or resume):
        return
    if d.pending or d.paused_preview or (d.desk and d.desk.proposal):
        return d.say("当前还有一份预览。请先处理或取消它。预览和确认不会带到下次启动。")
    if not d.lib or not d.runner:
        return d.say("这里没有可接续的本地调查。")
    if d.job and not keep:
        # "Last investigation" is ambiguous when there is already a current task.
        # It must never be interpreted as authority to stop or resume the current one.
        return d.say("当前另有调查。尚未操作任何任务。要处理当前任务，请说“继续当前调查”或“取消当前调查”。")
    try:
        if keep:
            if not d.job:
                return d.say("没有正在调查或已暂停的目标。请先说出要查的问题。")
            task=workers.current(d)
            if d.active_group or d.pcb or (d.desk and d.desk.is_board):
                return d.say(ERRORS["handoff.scope"])
            if task["status"] in ("waiting","working"):
                workers.control(d,"pause")
            handoff.keep(d.w,handoff.scope(d.lib,d.key,d.w),d.channel,d.job,d.rev)
            d.task="J3"
            return d.say("已暂停。一天内重启后，在首个窗口打开同一工程，说“继续上次调查”。修订变化即失效。")
        if d.active_group or d.pcb or (d.desk and d.desk.is_board):
            return d.say("请从原工程总览接续调查。未在当前局部视图替换调查对象。")
        job=handoff.take(d.w,handoff.scope(d.lib,d.key,d.w),d.launch,d.rev,d.channel,discard=bool(drop))
        d.task="J3"
        if drop:
            return d.say("已放弃上次保留的调查。没有执行，也没有写入。")
        d.job=job["task"]
        d.focus=job["target"]
        d.ask_text=job["question"]
        d.previous=None
        d.team_task=None
        d.review=None
        d.candidates=[]
        d.proofs=[]
        d.view=cards("接续本地调查",[node("question",d.book.name(d.focus),d.ask_text)],
                     note="重新核对同一修订，不带入旧提议或授权。")
        return workers.control(d,"resume")
    except Problem as err:
        if err.code not in ERRORS:
            raise
        return d.say(ERRORS[err.code])


def progress(d):
    task=workers.current(d)
    if task["status"]=="answered":
        d.waiting=True
        return workers.progress(d)
    work=task["work"]
    recent=[e for e in work["events"] if e["generation"]==work["generation"] and e["step"] in workers.EVENTS]
    stages={}
    for event in recent:
        step=event["step"]
        stages.pop(step,None)
        stages[step]=event["state"]
    stages=list(stages.items())[-min(d.limit,4):]
    labels={"running":"正在核对","done":"已完成","failed":"未完成","paused":"已暂停","retry":"正在重试",
            "retained":"沿用已核对结果","deferred":"留到下次启动","changed":"已更换目标","resumed":"重新核对"}
    d.task="J3"
    if stages:
        d.view=cards("本次调查进度",[node(k,workers.EVENTS[k],labels.get(s,"已记录")) for k,s in stages],
                     note="仅显示本轮的最近步骤。")
    if task["status"]=="paused":
        return d.say("任务已暂停。可以继续、更换目标，或把调查留到下次启动。")
    if task["status"] in ("waiting","working"):
        step=workers.EVENTS[stages[-1][0]] if stages else "等待本地核对"
        return d.say("调查中。最近一步是"+step+"。可随时暂停。")
    return d.say("这次调查已停止，未改动工程。可以要求重新调查。")
