"""A short, revocable thread of work across explicit human decisions.

The provider can ask for a fresh investigation after a change. It can neither
confirm the change nor continue from an unverified, declined or stale proposal.
"""
from dataclasses import dataclass

from ..dialog import mutations
from ..kernel import Problem, require

MAX_FOLLOW_UPS=12


@dataclass(frozen=True)
class Goal:
    question: str
    channel: str
    key: str
    base: int
    group: str|None
    stage: int
    completed: tuple
    work: tuple=()

    def current(self,d):
        return (self.channel,self.key,self.base,self.group)==(d.channel,d.key,d.rev,d.active_group)


@dataclass
class Offer:
    goal: Goal
    request: dict
    follow: bool
    decision: object=None
    explanation: str=""

    def matches(self,d):
        p=d.pending
        return (self.goal.current(d) and p and p["key"]==d.key and p["base"]==d.rev
                and p.get("service")=="library" and p.get("job")==self.request
                and (self.decision is None or p is self.decision))

    def capture(self,d,kind,q):
        if (kind=="say" and self.follow and self.decision is not None and self.matches(d)
                and mutations.ACCEPT.fullmatch(q) and mutations.consistent(d.pending,q)):
            return self
        return None

    def confirmed(self,d):
        g=self.goal
        after_group=(self.request["group"] if self.request["kind"]=="assembly" and
                     len(d.state.get("assemblies",{}))>1 else g.group)
        return (d.key==g.key and d.channel==g.channel and d.active_group==after_group and d.rev==g.base+1
                and not d.pending and not d.scan and not d.paused_preview
                and d.last_receipt==dict(kind=self.request["kind"],rev=d.rev)
                and self.decision is not None and self.decision.get("base")==g.base
                and self.decision.get("job")==self.request and g.stage<MAX_FOLLOW_UPS)


def goal(d,question,stage,events=()):
    work=d.live.previous_work
    if events:
        # Across approvals only the host's operation names survive. Handles,
        # evidence, document excerpts and the model's recommendations expire.
        ok=tuple(dict.fromkeys(e["tool"] for e in events if e["ok"] and not e.get("guideOnly")))
        work=(*work,(d.rev,ok))[-MAX_FOLLOW_UPS:]
    return Goal(question,d.channel,d.key,d.rev,d.active_group,stage,d.live.completed,work)


def after(session,d,response,captured):
    """Executed by the hub under its session lock. No background worker may call it."""
    if captured and captured.confirmed(d):
        # d.refresh() has invalidated all references from the former revision.
        # Keep only the user's goal and the host's success receipt. Never replay
        # a saved edit or feed a model response back to the approval parser.
        session.reset()
        session.stage=captured.goal.stage+1
        session.completed=(*captured.goal.completed,captured.request["kind"])
        session.previous_work=captured.goal.work
        session.saved_revision=d.rev
        session.history.append(dict(request=captured.goal.question,revision=d.rev,
                                    confirmed=dict(operation=captured.request["kind"],
                                                   fromRevision=captured.goal.base,toRevision=d.rev)))
        try:
            d.current()
            require(captured.confirmed(d),"edit.conflict","expired receipt")
            return session.launch(d,captured.goal.question,after_save=True)
        except (Problem,OSError) as e:
            session.phase="failed"
            session.error=getattr(e,"code","agent.provider")
            return d.say(f"草稿修订 {captured.goal.base+1} 已保存。继续调查前需要重新核对工程。")
    offer=session.offer
    if not offer:
        return response
    if session.job and session.job.project.pending_info:
        return response
    if offer.matches(d):
        if offer.decision is None and offer.explanation:
            # Background compilation can finish several polls later. Only the
            # matching host preview may carry the model's untrusted description.
            response["answerDetail"]=offer.explanation
            offer.explanation=""
        offer.decision=d.pending
        session.phase="preview"
        if offer.follow:
            # Make continuation visible before (and independently of) consent.
            response["continuesAfterConfirmation"]=True
    elif d.scan and offer.goal.current(d) and offer.request==d.scan.job:
        session.phase="checking"
    elif d.paused_preview and offer.goal.current(d) and offer.request==d.paused_preview[0]:
        session.phase="paused"
    else:
        session.offer=None
        session.phase="cancelled" if session.declined else "blocked"
        session.declined=False
    response["agent"]=session.status()
    return response
