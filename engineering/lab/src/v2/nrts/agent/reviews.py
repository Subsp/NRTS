"""Two independent, revision-pinned investigations for one coordinating model.

Each reader has an isolated tool channel, references and budget. No reader can
open a different project, issue tickets, change the view or start another reader.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import copy
from dataclasses import dataclass,field
import secrets
import threading
import time
from typing import Annotated

from pydantic import BaseModel,Field
from ..dialog.scenes import Book
from ..kernel import Problem,require
from .contract import STRICT,Key,Ledger,References,result,tool,READER_LIMIT


class Assignment(BaseModel):
    model_config=STRICT
    role: Annotated[str,Field(min_length=1,max_length=28,pattern=r"^[^\x00-\x1f\x7f]+$")]
    goal: Annotated[str,Field(min_length=2,max_length=320,pattern=r"^[^\x00-\x1f\x7f]+$")]
    propose_edits: bool=False


PeerNumber=Annotated[int,Field(ge=1,le=2)]
ReceiptNumber=Annotated[int,Field(ge=1,le=READER_LIMIT)]
READS=frozenset("""
    project_status objects definitions native_declaration model_sources model_source_difference sources folder_inventory model_facets show_model navigate trace_model
    recheck_import model_check inspect_rules try_rule mapping placement_matches placement_record project_index layouts compare_layouts compare_pad_groups show_layout plot_layout networks find_components
    design_path terminal prove_terminal modeled_layouts search_design focus_design design_evidence
    investigate inspect_case issues inspect_issue review_gaps view_picture find_text read_evidence
    system_scopes check_interfaces examine_pair check_load compare_load_cases load_terminals estimate_load
    rewind_behavior survey_cases follow_case trajectory_requirements check_trajectory trajectory_evidence
    processes replay_behavior replay_group board_links trace_boards open_crossing crossing_evidence
    declarations declaration_evidence material_options material_rows material_evidence
    internal_routes internal_evidence engineering_context inspect_files pad_memberships
""".split())


class Stop:
    """Cancellation flows from the coordinator to both readers, never from reader to reader."""
    def __init__(self,parent):
        self.parent=parent
        self.local=threading.Event()

    def set(self):
        self.local.set()

    def is_set(self):
        return self.local.is_set() or self.parent.is_set()

    def wait(self,timeout=None):
        end=time.monotonic()+timeout if timeout is not None else None
        while not self.is_set():
            left=.05 if end is None else min(.05,end-time.monotonic())
            if left<=0:
                return self.is_set()
            self.local.wait(left)
        return True


def isolate(p):
    # The source tree and compiled state are read-only for this revision. UI
    # cursors, caches, provenance handles and draft issuers are never shared.
    q=copy(p)
    q.stop=Stop(p.stop)
    q.review_team=q.review_service=None
    q.pins,q.bound,q.version_pins={},{},{}
    q.probe_pins={}
    q.comparisons,q.cached_boards={},{}
    q.refs=References(p.scope,p.refs)
    q.book=Book(p.state,False,p.book.scope_file)
    q.items=q.book.items
    q.frame=dict(p.frame)
    for k in tuple(q.__dict__):
        if k.startswith("_"):
            delattr(q,k)
    return q


@dataclass
class Reader:
    number:int
    task:Assignment
    attempt:int=1
    ledger:object=None
    stats:dict=field(default_factory=dict)
    answer:object=None
    commands:object=None
    failure:str|None=None
    started:float=0
    finished:float=0

    def run(self,provider,question,history):
        self.started=time.monotonic()
        ledger=self.ledger
        try:
            # The original user goal is authoritative. A division of work is
            # untrusted data and cannot expand the set of available operations.
            response=provider.run(ledger,question,history,self.stats)
            plan=ledger.finish(response)
            require(response.type in ("finding","preview") and any(
                e["receipt"] in response.evidence and e["tool"] in READS-{"project_status"}
                for e in ledger.events),"review.unsubstantiated","no independent result")
            if response.type=="preview":
                require(self.task.propose_edits and plan and plan.kind=="preview" and
                        plan.args["job"]["kind"]=="edit","review.forbidden","not a typed edit")
                self.commands=plan.args["job"]["commands"]
            ledger.project.verify()
            self.answer=response
        except Problem as exc:
            self.failure=exc.code
        except Exception:
            self.failure="agent.internal"
        finally:
            self.finished=time.monotonic()
            self.ledger.stop.set()
            self.stats["duration"]=round(self.finished-self.started,2)

    def summary(self):
        ledger=self.ledger
        return dict(reader=self.number,role=self.task.role,attempt=self.attempt,
                    status="failed" if self.failure else "completed" if self.answer else "working",
                    error=self.failure,calls=len(ledger.events) if ledger else 0,
                    requestedEdit=self.task.propose_edits,proposed=len(self.commands or []))

    def brief(self):
        r=self.summary()
        if self.answer:
            r.update(comment=self.answer.message[:380],display=self.answer.display,
                     readableReceipts=[i for i in sorted(self.answer.evidence) if self.ledger.events[i-1]["tool"] in READS],
                     evidence=[dict(receipt=i,tool=self.ledger.events[i-1]["tool"],
                                    canDisplay=i in self.ledger.presentations and not self.ledger.presentations[i].proposal)
                               for i in sorted(self.answer.evidence)])
        return r


def merge_references(p,peers):
    # Compute the complete set before publishing even one handle.
    refs=dict(p.refs.table)
    pins,bound,probes=dict(p.pins),dict(p.bound),dict(p.probe_pins)
    units=p.observed_units
    observed=p.observed_directory
    for peer in peers:
        if not peer.answer:
            continue
        project=peer.ledger.project
        if project.observed_directory is not None:
            require(observed in (None,project.observed_directory),"source.stale","folder inventory changed")
            observed=project.observed_directory
        if project.observed_units is not None:
            require(units is None or units==project.observed_units,"source.stale","native package changed")
            units=project.observed_units
        for src,dest,err in ((project.refs.table,refs,"agent.collision"),
                             (project.pins,pins,"source.stale"),(project.bound,bound,"source.stale"),
                             (project.probe_pins,probes,"source.stale")):
            for k,v in src.items():
                require(dest.get(k,v)==v,err,"parallel observations differ")
                dest[k]=v
    require(len(refs)<=12000,"agent.handles","combined")
    p.refs.table,p.pins,p.bound,p.observed_units=refs,pins,bound,units
    p.observed_directory=observed
    p.probe_pins=probes


def combine(peers):
    """Order of completion confers no right to overwrite or silently discard work."""
    commands=[]
    written,read,symbols=set(),set(),set()
    for peer in peers:
        require(peer.answer and (not peer.task.propose_edits or peer.commands),
                "review.incomplete","missing investigation or requested edit")
        part=peer.commands or []
        direct={cmd["target"] for cmd in part if "target" in cmd}
        dependency={cmd[k] for cmd in part for k in ("parent","left","right","definition","payload") if k in cmd}
        local={cmd["as"] for cmd in part if "as" in cmd}
        require(not (direct & (written|read) or dependency & written or local & symbols),
                "review.overlap","same target, changed dependency or duplicate alias")
        written.update(direct)
        read.update(dependency)
        symbols.update(local)
        commands+=part
    from ..authoring import MAX_EDITS
    require(0<len(commands)<=MAX_EDITS,"review.edits","no bounded proposal")
    return commands


class Review:
    def __init__(self,p,tasks):
        self.peers=[Reader(i,t) for i,t in enumerate(tasks,1)]
        self.token=p.refs.bind("review",secrets.token_hex(12))
        self.retry=False
        self.previous=[]
        self.verified=False

    def run(self,p,peers):
        service=p.review_service
        deadline=min(p.review_deadline-6,time.monotonic()+225)
        require(deadline>time.monotonic(),"agent.timeout","too little time for readers")
        with service.reserve(len(peers)):
            p.review_team=self
            if self.verified:
                new,=peers
                self.retry=True
                self.verified=False
                self.previous.append(self.peers[new.number-1])
                self.peers[new.number-1]=new
            for peer in peers:
                q=isolate(p)
                ledger=Ledger(q,q.stop,limit=READER_LIMIT,timeout=deadline-time.monotonic())
                ledger.assignment=peer.task.model_dump()
                ledger.actions={k:v for k,v in ledger.actions.items() if k in READS or
                                (k=="prepare_edits" and peer.task.propose_edits)}
                ledger.observations={}
                peer.ledger=ledger
            with ThreadPoolExecutor(max_workers=len(peers),thread_name_prefix="nrts-review") as pool:
                futures=[pool.submit(peer.run,service.provider,p.question,p.review_history) for peer in peers]
                for future in futures:
                    future.result()
        p.check()
        merge_references(p,peers)
        p.verify()
        self.verified=True
        return self.receipt()

    def receipt(self):
        data=dict(review=self.token,readers=[r.brief() for r in self.peers],
                  complete=all(x.answer for x in self.peers),retried=self.retry,coordinatorMustVerify=True,
                  saved=False,modelIndependence=False)
        return result(data,"team",readers=[r.summary() for r in self.peers])

    def reports(self):
        return [dict(reader=r.number,attempt=r.attempt,error=r.failure,stats=dict(r.stats),
                     events=list(r.ledger.events) if r.ledger else [])
                for r in [*self.previous,*self.peers]]


class Reviews:
    review_team=review_service=None

    def review_scope(self,ref):
        team=self.review_team
        require(team and team.verified and team.token==ref,"review.stale","current turn only")
        return team

    @tool
    def parallel_review(self,assignments:Annotated[list[Assignment],Field(min_length=2,max_length=2)]):
        """在同一修订下并行发起恰好两个相互隔离的真实模型调查。指定不同角色 role 和目标 goal。
        只在需要多角色交叉核对时使用。默认只读。用户明确要求独立的受管编辑时才对相应角色设 propose_edits。
        每人二十次工具预算，无签发权。交叉复核后可综合只读发现再预览。任一角色申请编辑则仅联合编辑。"""
        require(self.review_service is not None and not self.review_team,"review.limit","one pair")
        require(all(t.role.strip() and t.goal.strip() for t in assignments)
                and len({t.role.strip() for t in assignments})==2 and len({t.goal.strip() for t in assignments})==2,
                "review.distinct","need distinct checks")
        team=Review(self,assignments)
        return team.run(self,team.peers)

    @tool
    def retry_reader(self,review:Key,reader:PeerNumber):
        """本轮只允许单独重试一个失败的角色一次。沿用原调查目标，保留另一角色的结果，不写入工程。"""
        team=self.review_scope(review)
        old=team.peers[reader-1]
        require(old.failure and not team.retry,"review.retry","only one failed role may retry")
        return team.run(self,[Reader(reader,old.task,attempt=2)])

    @tool
    def review_evidence(self,review:Key,reader:PeerNumber,receipt:ReceiptNumber):
        """只接受该角色 readableReceipts 列出的只读回执。可展示其只读图面。修改建议另用 prepare_joint_edit，不能作为事实引用。
        角色意见不是事实依据，你应自行复查关键条件和不同意见。"""
        team=self.review_scope(review)
        peer=team.peers[reader-1]
        require(peer.answer and receipt in peer.answer.evidence,"review.evidence","uncited")
        ledger=peer.ledger
        plan=ledger.presentations.get(receipt)
        event=ledger.events[receipt-1]
        require(event["ok"] and event["tool"] in READS,"review.evidence","observations only")
        require(not plan or not plan.proposal,"review.forbidden","read only")
        return (dict(reader=reader,receipt=receipt,tool=event["tool"],
                     observation=ledger.observations[receipt]),plan)

    @tool
    def prepare_joint_edit(self,review:Key,continue_after_approval:bool=False):
        """仅在两角色调查均成功后整合全部受管编辑。先核对引用，重叠写入或合并违规应停止并解释。
        统一编译、权限、引用、约束和路径重验通过后，才交宿主预览。此工具不会写入。"""
        team=self.review_scope(review)
        commands=combine(team.peers)
        self.verify()
        return self.check_edit(dict(kind="edit",commands=commands),continue_after_approval)


def show(d,readers):
    from ..dialog.scenes import node,cards
    rows=[]
    for r in readers:
        state="未完成" if r["error"] else "已核对"
        edits=f" · {r['proposed']} 项建议" if r["proposed"] else ""
        rows.append(node(str(r["reader"]),r["role"],f'{r["calls"]} 次工具调用'+edits,
                         tag=state,tone="warning" if r["error"] else ""))
    d.view=cards("分工核查",rows,note="共用同一工程修订 · 分开查证 · 未写入")
    d.task="J2"
