"""Browser-session isolation, bounded live jobs and a host-only approval boundary."""
from collections import deque
from contextlib import contextmanager
import re
import threading
import time

from ..kernel import Problem, require
from ..dialog import mutations
from .contract import Ledger
from . import mission, pending
from .project import Project
from .present import present

FAIL={
    "agent.timeout":"模型或工具等待超时。",
    "dialog.expired":"原提议已过期或被替换",
    "agent.executable":"没有找到可用的 Codex 程序。",
    "agent.provider":"实时模型未返回完整结果。请检查登录、网络和模型权限。",
    "agent.response":"模型回复不符合工程回执格式。",
    "agent.unexpected_tool":"模型调用超出了批准的工程工具范围。",
    "agent.citation":"模型引用与本轮成功回执不一致。",
    "agent.receipts":"模型调用和本机执行记录不一致。",
    "agent.display":"所选图面缺少对应的有效回执。",
    "agent.preview":"提议没有对应的合格预览回执。",
    "agent.capacity":"同时进行的调查已满。",
    "edit.conflict":"工程修订已经变化，旧结果已停用。",
    "release.git_unavailable":"没有找到 Git，无法访问本机保存的版本。当前草稿仍在本机。",
    "release.stale":"设计或版本已变化，请重新核对。",
    "source.stale":"原件已经变化，旧结果已停用。",
    "agent.cancelled":"调查已停止。",
}


class Job:
    def __init__(self,service,d,question,previous,history):
        self.stop=threading.Event()
        self.done=threading.Event()
        self.service=service
        self.question=question
        self.history=history
        self.stats={}
        self.error=self.answer=self.plan=None
        self.project=Project(d,self.stop,question,previous,"\n".join(r["request"] for r in history))
        self.project.resuming=getattr(d.live,"resuming",None)
        # Retain only the per-session locator index. The reader revalidates
        # source bytes, compressed blocks and revision even on a cache hit.
        cached=d.live.layout_hints
        if cached and cached[0]==(d.key,self.project.scope) and cached[1].lib is self.project.lib:
            self.project._reader=cached[1].navigation_reader(d.rev)
        self.project.stage=d.live.stage
        self.project.completed=d.live.completed
        self.project.previous_work=d.live.previous_work
        self.ledger=Ledger(self.project,self.stop,timeout=service.timeout,live_drawings=True)
        if self.project.resuming:
            from .reviews import READS
            self.project.verify_handoff()
            self.ledger.actions={k:v for k,v in self.ledger.actions.items() if k in READS|{"model_sources"}}
        self.project.review_service=service
        self.project.review_history=history
        self.project.review_deadline=self.ledger.deadline
        self.worker=threading.Thread(target=self.run,daemon=True,name="nrts-investigate")

    def run(self):
        try:
            self.answer=self.service.provider.run(self.ledger,self.question,self.history,self.stats)
            self.plan=self.ledger.finish(self.answer)
            self.project.verify()
        except Problem as e:
            self.error=e.code
        except Exception:
            self.error="agent.internal"
        finally:
            if self.ledger.expired:
                self.error=next((e["code"] for e in reversed(self.ledger.events)
                                 if e["code"] in ("edit.conflict","source.stale","agent.timeout")),self.error)
            if self.error:
                self.stop.set()
            if team:=self.project.review_team:
                self.stats["readers"]=team.reports()
            self.stats["duration"]=round(time.monotonic()-self.ledger.started,2)
            self.done.set()
            self.service.release(self)

    def memory(self):
        keep=set(self.answer.evidence)
        facts=[row for row in self.ledger.context if row["receipt"] in keep]
        return dict(request=self.question,answer=self.answer.message[:600],
                    revision=self.project.rev,display=self.answer.display,priorFacts=facts[-6:])


def history_window(history,limit=18000):
    """Keep recent conversations, preferentially retaining the most recent facts.

    Only in-session, authorized context. Never truncate a handle or a receipt.
    """
    from ..kernel import packed
    records=[dict(row) for row in history]
    remaining=limit-2  # surrounding list
    keep=[]
    for row in reversed(records):
        facts=row.pop("priorFacts",None)
        if facts is not None:
            row["priorFacts"]=[]
        size=len(packed(row))+bool(keep)
        if size>remaining:
            break
        remaining-=size
        keep.append((row,facts))
    for row,facts in keep:
        if facts is not None:
            for fact in reversed(facts):
                size=len(packed(fact))+bool(row["priorFacts"])
                if size<=remaining:
                    row["priorFacts"].insert(0,fact)
                    remaining-=size
    return [row for row,_ in reversed(keep)]


class LiveAgent:
    """The desktop host constructs this service. The web client cannot choose a provider."""
    def __init__(self,provider,*,capacity=3,timeout=900):
        self.provider=provider
        self.timeout=timeout
        self.capacity=capacity
        self.guard=threading.Lock()
        self.jobs=set()
        self.reserved=0
        self.closed=False

    @contextmanager
    def reserve(self,count):
        with self.guard:
            require(not self.closed and len(self.jobs)+self.reserved+count<=self.capacity,
                    "agent.capacity","independent reader slots unavailable")
            self.reserved+=count
        try:
            yield
        finally:
            with self.guard:
                self.reserved-=count

    def start(self,d,question,previous,history):
        with self.guard:
            require(not self.closed and len(self.jobs)+self.reserved<self.capacity,"agent.capacity","busy")
            job=Job(self,d,question,previous,history)
            self.jobs.add(job)
            try:
                job.worker.start()
            except Exception:
                self.jobs.discard(job)
                raise
        return job

    def release(self,job):
        with self.guard:
            self.jobs.discard(job)

    def close(self):
        with self.guard:
            self.closed=True
            jobs=list(self.jobs)
        for job in jobs:
            job.stop.set()
        for job in jobs:
            job.worker.join(2)


class Session:
    def __init__(self,service):
        self.service=service
        self.phase="ready"
        self.job=self.last=self.refs=None
        self.history=deque(maxlen=10)
        self.reports=deque(maxlen=25)
        self.reset()

    def reset(self):
        self.cancel()
        self.history.clear()
        self.refs=None
        self.layout_hints=None
        self.cursor=None
        self.plots=deque(maxlen=16)
        self.reading=None
        self.visible_gaps=None
        self.merge_shown=set()
        self.phase="ready"
        self.last=self.error=self.offer=self.paused=None
        self.stage=0
        self.completed=()
        self.previous_work=()
        self.saved_revision=None
        self.declined=False
        self.review_marker=None
        self.resuming=None

    def interrupt_for_reload(self,d):
        # Keep only the user's goal in memory for this exact, authenticated
        # tab. Never keep an outstanding decision or a partial tool result.
        task=None
        if not (d.pending or d.scan or d.paused_preview or d.flow_input):
            task=mission.goal(d,self.job.question,self.stage) if self.job else self.paused
        restricted=self.resuming
        self.reset()
        if task and task.current(d):
            self.paused=task
            self.phase="paused"
            self.resuming=restricted
            self.completed=task.completed
            self.previous_work=task.work
            self.saved_revision=task.base if task.completed else None

    def cancel(self):
        if self.job:
            self.job.stop.set()
            self.job=None
            self.phase="cancelled"

    def status(self):
        provider=self.service.provider
        summary=self.job.ledger.summary() if self.job else self.last or {}
        if self.job and (team:=self.job.project.review_team):
            summary.update(readers=len(team.peers),readersDone=sum(bool(r.finished) for r in team.peers),
                           readersFailed=sum(bool(r.failure) for r in team.peers))
        stats=self.job.stats if self.job else self.reports[-1]["stats"] if self.last and self.reports else {}
        return dict(driver=provider.identity,model=provider.model,effort=provider.effort,
                    modelRequested=stats.get("modelRequested",provider.model),
                    modelReported=stats.get("modelReported"),
                    phase=self.phase,error=self.error,stage=self.stage,
                    lastSavedRevision=self.saved_revision,**summary)

    def failed(self,d,code,job=None):
        # A failed follow-up cannot undo an already witnessed decision.
        # Keep only a goal for explicit retry, never the failed job or its proposed writes.
        saved=self.saved_revision
        if job is not None and job.project.completed:
            saved=job.project.rev
        retry=(saved is not None and job is not None and job.project.completed
               and code in ("agent.timeout","agent.provider","agent.capacity")
               and not job.project.pending_info and not (d.pending or d.scan or d.paused_preview)
               and job.project.scope==(d.channel,d.rev,d.active_group) and job.project.key==d.key)
        if retry:
            self.paused=mission.goal(d,job.question,self.stage)
        self.phase="failed"
        self.error=code
        if code in ("release.stale","edit.conflict","source.stale","source.locator","source.block_integrity"):
            self.plots.clear()
            self.cursor=self.reading=None
        if code=="release.stale":
            self.history.clear()
            self.refs=None
            self.merge_shown.clear()
        if code in ("edit.conflict","source.stale","source.locator","source.block_integrity"):
            self.history.clear()
            self.refs=None
            d.error(Problem(code,"agent result expired"))
        reason=FAIL.get(code,"本次调查没有形成可复核的结果。")
        if saved is not None:
            text=f"已保存草稿修订 {saved}。后续核对未完成。"+reason
            if retry:
                text+="可说“继续”重新核对，已确认的步骤不会重放。"
            return d.say(text)
        if code=="dialog.expired":
            return d.say(reason)
        return d.say(reason+"本次没有写入，也没有切换到本地问答。")

    def withdraw(self,d,job):
        if job and job.project.pending_info and d.pending is self.review_marker:
            d.discard()
            d.review=None
            d.candidates=[]
            self.review_marker=self.offer=None

    def progress(self,d):
        job=self.job
        if not job:
            return d.payload()
        if time.monotonic()>=job.ledger.deadline:
            self.withdraw(d,job)
            self.cancel()
            self.last=dict(job.ledger.summary(),active=None)
            self.reports.append(dict(stats=dict(job.stats,duration=self.last["elapsed"]),
                events=list(job.ledger.events),error="agent.timeout",revision=job.project.rev,display=None))
            return self.failed(d,"agent.timeout",job)
        if not job.done.is_set():
            from .progress import progress
            from .inflight import overlay
            return overlay(d,job,d.say(progress(job.ledger,job.project.completed,job.stats)))

        self.job=None
        self.last=job.ledger.summary()
        self.last["elapsed"]=job.stats["duration"]
        if team:=job.project.review_team:
            self.last.update(readers=len(team.peers),readersDone=sum(bool(r.finished) for r in team.peers),
                             readersFailed=sum(bool(r.failure) for r in team.peers),
                             readerCalls=sum(len(r["events"]) for r in team.reports()))
        report=dict(stats=dict(job.stats),events=list(job.ledger.events),error=job.error,
                    revision=job.project.rev,display=job.plan.kind if job.plan else None)
        self.reports.append(report)
        if job.error:
            self.withdraw(d,job)
            return self.failed(d,job.error,job)
        try:
            require(job.project.scope==(d.channel,d.rev,d.active_group),"edit.conflict","stale scope")
            job.project.verify()
            d.current()
            if job.project.pending_info:
                require(d.pending and d.pending is self.review_marker and
                        pending.seal(d)==job.project.pending_seal,"dialog.expired","changed preview")
                if not job.project.editing:
                    suffix=" 原提议仍待确认。"
                    if job.plan:
                        require(job.plan.kind=="pending_page" and "window" in job.project.pending_info,
                                "agent.display","cannot change a pending view")
                        mutations.show_page(d,job.plan.args["offset"])
                        suffix=(" 确认范围仍为整份提议，尚未写入。" if job.project.pending_info["window"].get("unit") in ("topology_group","behavior_group") else
                                f" 确认范围仍为全部 {len(d.pending['rows'])} 项，尚未写入。")
                    self.refs=job.project.refs
                    self.history.append(job.memory())
                    self.phase="preview"
                    self.review_marker=None
                    return d.say(job.answer.message+suffix)
            if job.project.editing:
                # Tickets never enter a worker. Validate the exact session-owned
                # decision here, then retire it before re-previewing a revision.
                require(d.pending and d.pending is self.review_marker and
                        d.pending["job"]["commands"]==job.project.editing and
                        time.monotonic()-d.pending["created"]<=600,"dialog.expired","draft changed")
                revised=any(row["tool"]=="prepare_revision" and not row.get("guideOnly") for row in job.ledger.events)
                if not revised:
                    require(not job.plan or job.plan.kind=="checks","agent.display","retain original review")
                    self.refs=job.project.refs
                    self.history.append(job.memory())
                    self.phase="preview"
                    self.review_marker=None
                    return d.say(job.answer.message+" 原提议仍待确认。")
                self.withdraw(d,job)
                if not job.plan or job.plan.kind not in ("preview","blocked_edit"):
                    self.phase="blocked"
                    self.refs=job.project.refs
                    self.history.append(job.memory())
                    return d.say(job.answer.message+" 原提议已撤回，未执行修改。")
                require(job.plan.args["job"]["kind"]=="edit","agent.preview","expected edited draft")
            self.phase="preview" if job.plan and job.plan.proposal else "blocked" if (
                        job.plan and job.plan.kind=="blocked_edit") else "completed"
            reply=present(d,job.project,job.plan)
            d.current()
            if job.plan and job.plan.kind=="open_design":
                require((d.key,d.rev)==(job.plan.args["key"],job.plan.args["rev"]),"release.stale","design")
                # connect reset the session. Previous handles and history stay retired.
                self.phase="completed"
                self.last=dict(job.ledger.summary(),elapsed=job.stats["duration"])
                return d.say("已切换到“"+d.config["name"]+"”的修订 "+str(d.rev)+"。")
            if job.plan and job.plan.kind=="open_scope":
                # focus() reset the live session. Do not resurrect references
                # to the previously scoped file through memory or back.
                require((d.key,d.channel,d.rev,d.active_group)==(
                        job.project.key,job.project.scope[0],job.project.rev,job.plan.args["group"]),
                        "edit.conflict","scope changed")
                self.phase="completed"
                self.last=dict(job.ledger.summary(),elapsed=job.stats["duration"])
                return d.say(job.answer.message)
        except (Problem,OSError,KeyError,ValueError,TypeError,IndexError,AttributeError,AssertionError) as e:
            report["error"]=getattr(e,"code","agent.display")
            d.discard()
            return self.failed(d,report["error"],job)
        from . import navigation
        navigation.remember(self,job.project,job.plan)
        reader=getattr(job.project,"_reader",None)
        if reader:
            self.layout_hints=((job.project.key,job.project.scope),reader.navigation_reader(job.project.rev))
        self.refs=job.project.refs
        self.history.append(job.memory())
        if job.plan and job.plan.kind in ("version_preview","handoff"):
            self.offer=None
            return reply or d.payload()
        if job.plan and job.plan.proposal:
            # Bind to the operation verified by the host. After approval the
            # optional follow-up receives a fresh project and no old references.
            self.offer=mission.Offer(mission.goal(d,job.question,self.stage,job.ledger.events),
                                     dict(job.plan.args["job"],base=d.rev),
                                     job.plan.args.get("follow",False),explanation=job.answer.message)
            return reply or d.payload()
        if (not job.plan and job.answer.type=="finding"
                and any(n in job.ledger.presentations for n in job.answer.evidence)):
            self.last["unchangedView"]=True
        response=d.say(job.answer.message)
        if d.detail or "\n" in job.answer.message:
            response["answerDetail"]=job.answer.message
        if job.plan and job.plan.kind=="replay" and d.view.get("replay"):
            # A host-only detail from this exact presentation. Never inject it
            # into a provider answer, subsequent memory or a saved receipt.
            recent=next((e for e in d.view["links"] if e.get("recent") and e.get("traversal")),None)
            if recent:
                names={n["id"]:n["name"] for n in d.view["nodes"]}
                response["localStep"]=dict(number=recent["traversal"]["last"],event=recent["label"],
                                           start=names[recent["a"]],end=names[recent["b"]],
                                           action=recent["action"],trial=bool(d.view.get("temporaryGuards")))
        if job.plan and (job.plan.returning or job.plan.kind=="atlas" and job.plan.args.get("pop")):
            response["restoredView"]=True
        if job.plan and job.plan.viewport:
            action=job.plan.viewport
            response["viewport"]={"center":"target","reset":"origin"}.get(action,action)
        return response

    def launch(self,d,q,*,after_save=False):
        self.phase="running"
        self.error=None
        self.last=None
        try:
            self.job=self.service.start(d,q,self.refs,history_window(self.history))
            self.review_marker=d.pending if self.job.project.pending_info else None
        except Problem as e:
            if after_save:
                raise
            return self.failed(d,e.code)
        if after_save:
            return d.say(f"已保存草稿修订 {d.rev}，正在按原目标复核。后续修改仍会先征求你的确认。")
        if self.job.project.pending_info:
            return d.say("正在核对这份提议。确认权仍在你手里，本次没有执行修改。")
        return d.say("已向实时模型提交目标。可以直接说停止，或改为其他目标。")

    def turn(self,d,kind,q):
        if kind=="poll":
            return self.progress(d) if self.job else None
        if kind!="say":
            return None
        if d.pending and d.pending.get("service")=="task":
            from .handoff import confirm
            return confirm(self,d,q)
        from ..dialog.previews import control
        action=control(q)
        stop=mutations.DECLINE.fullmatch(q) or action or re.fullmatch(r"(?:请|先)?(?:中止调查|停止调查|取消调查)[。！!]?",q)
        confirm=mutations.ACCEPT.fullmatch(q)
        if d.scan or d.pending or d.paused_preview:
            # Only the user's own exact action reaches the host's preview controller.
            # Never feed model output through the offline intent or approval parser.
            if d.pending:
                if self.job and self.job.project.pending_info:
                    if mutations.DECLINE.fullmatch(q):
                        self.cancel()
                    else:
                        return d.say("正在重新核对提议。这次没有执行修改，等核对完成后再决定。")
                if mutations.DECLINE.fullmatch(q):
                    self.declined=True
                    if d.pending.get("service")=="version":
                        self.phase="cancelled"
                        self.merge_shown.clear()
                elif q in ("仅此一步","只做这一步","先别继续","不要自动继续") and self.offer:
                    self.offer.follow=False
                    return d.say("这份提议仍未写入。确认后会在这一步停下。")
                elif any(mutations.ACCEPT.fullmatch(part.strip()) for part in re.findall(
                        r"""[“‘"']([^“”‘’"']{1,100})[”’"']""",q)):
                    return d.say("引号里的确认语句只作为引用。当前提议仍待决定，没有写入。")
                elif not (confirm or re.fullmatch(
                        r"(?:上|下)一(?:页|组|项|条)|查看详情|查看影响|查看差异|看依据|查看第[0-9一二三四五六七八九十两]{1,3}条迁移的依据|返回预览",q)):
                    if (d.pending.get("service") in ("library","version")
                            and not mutations.ACCEPT.fullmatch(q.strip("“”‘’'\\\""))):
                        if not pending.valid(d,d.pending):
                            d.discard()
                            self.offer=self.review_marker=None
                            return d.say("原提议已经过期，没有执行修改。请重新说明需要的改动。")
                        self.completed=()
                        self.saved_revision=None
                        self.stage=0
                        return self.launch(d,q)
                    return d.say("当前提议尚未写入。可以核对细节、确认或取消。要换个目标，请先取消这份提议。")
            elif action=="cancel":
                self.declined=True
            elif d.paused_preview and not re.fullmatch(
                    r"(?:请|现在|可以|接着)*(?:继续|恢复|重新开始|接着)(?:任务|扫描|调查|执行|建模|核对|工作|导入|预览|吧|做|查)*[。！!]?",q):
                return d.say("预览已暂停。可以让我继续核对或取消。")
            return None
        if confirm:
            return d.say("当前没有等待确认的提议。没有执行修改。")
        if action=="pause" and (self.job or self.paused):
            if self.job:
                self.paused=mission.goal(d,self.job.question,self.stage)
                self.cancel()
                self.phase="paused"
            return d.say("已暂停。继续时会在同一工程修订上重新调查，不重放写入。")
        if stop:
            self.cancel()
            self.merge_shown.clear()
            if d.view.get("divergence"):
                d.overview()
            self.paused=None
            self.phase="cancelled"
            if self.saved_revision is not None:
                return d.say(f"已保存草稿修订 {self.saved_revision}。后续调查已停止，没有追加修改。")
            return d.say("调查已停止，没有执行工程修改。")
        if self.paused and re.fullmatch(r"(?:请|现在)?(?:继续|恢复|接着)(?:刚才的|上次的|当前|任务|调查|吧|查|工作)*[。！!]?",q):
            goal,self.paused=self.paused,None
            if not goal.current(d):
                return self.failed(d,"edit.conflict")
            self.stage=goal.stage
            self.previous_work=goal.work
            self.completed=goal.completed
            return self.launch(d,goal.question)
        if self.job and re.fullmatch(r"(?:现在|当前)?(?:进度|任务进度|到哪了|进展如何)[？?]?",q):
            return self.progress(d)
        if not self.job and d.detail and re.fullmatch(r"继续说|展开说明|完整回答|后面呢|详细一点",q):
            return d.say(d.detail[d.detail_index:])
        if self.job:
            self.cancel()
        self.stage=0
        self.completed=()
        self.previous_work=()
        self.saved_revision=None
        self.paused=None
        self.resuming=None
        return self.launch(d,q)
