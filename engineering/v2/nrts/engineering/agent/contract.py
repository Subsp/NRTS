"""A revision-bound tool contract shared by live and offline tests.

Providers get data, opaque handles and a choice of presentation receipts.
Only the trusted workbench can render a view or start a human preview.
"""
from collections import Counter
from dataclasses import dataclass
import inspect
import json
import re
import threading
import time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model
from ...kernel import Problem, digest, packed, require
from .naming import HINTS
from .catalog import RECOVERY, annotate

Key = Annotated[str, Field(pattern=r"^[a-f0-9]{24}$")]
Word = Annotated[str, Field(min_length=1,max_length=100,pattern=r"^[^\x00-\x1f\x7f]+$")]
Offset = Annotated[int, Field(ge=0,le=10_000_000)]
STRICT=ConfigDict(extra="forbid",strict=True,allow_inf_nan=False)
MAX_RESULT=14500
MAX_REQUEST=8192
LIMIT=40
READER_LIMIT=20


class Answer(BaseModel):
    model_config=STRICT
    type: Literal["finding","clarify","preview","conversation"]
    message: Annotated[str, Field(min_length=1,max_length=1200)]
    evidence: list[Annotated[int, Field(ge=1,le=LIMIT)]] = Field(max_length=LIMIT)
    display: Annotated[int, Field(ge=0,le=LIMIT)]


@dataclass(frozen=True)
class Presentation:
    kind: str
    args: dict
    reading: object|None=None
    returning: bool=False
    viewport: str|None=None

    @property
    def proposal(self):
        return self.kind in ("preview","version_preview","handoff")


def result(payload,kind=None,**args):
    return payload,Presentation(kind,args) if kind else None


def tool(fn):
    """Make a closed, strict contract. Validate here even if a client skips discovery."""
    parameters={}
    for key,p in inspect.signature(fn).parameters.items():
        if key=="self":
            continue
        assert p.annotation is not inspect.Signature.empty
        parameters[key]=(p.annotation,... if p.default is inspect.Signature.empty else p.default)
    model=create_model(fn.__name__,__config__=STRICT,**parameters)
    fn.tool_args=model
    return fn


def tools(obj):
    hidden=getattr(obj,'muted_tools',())
    return {name:getattr(obj,name) for name in dir(type(obj))
            if name not in hidden and hasattr(getattr(type(obj),name,None),"tool_args") and not name.startswith("_")}


def describe(actions):
    specs=[]
    for name,fn in actions.items():
        text=inspect.getdoc(fn)
        if name in HINTS:
            text=(text or "")+"\n"+HINTS[name]
        schema=annotate(name,fn.tool_args.model_json_schema())
        specs.append(dict(name=name,description=text,inputSchema=schema))
    return specs


class Ledger:
    """Budget, typed dispatch and provenance. Never returns exception text or source data."""
    def __init__(self,project,stop=None,*,limit=LIMIT,timeout=900,live_drawings=False):
        self.project=project
        self.actions=tools(project)
        self.stop=stop or threading.Event()
        self.started=time.monotonic()
        self.deadline=self.started+timeout
        self.limit=limit
        self.events=[]
        self.context=[]
        self.presentations={}
        self.lock=threading.Lock()
        from .progress import Activity
        self.activity=Activity()
        self.active=None
        self.rejected=0
        self.over_budget=Counter()
        self.expired=False
        self.sealed=False
        self.live_drawings=live_drawings
        self.drawing=None

    def check(self):
        require(not self.stop.is_set() and not self.sealed,"agent.cancelled","closed")
        require(time.monotonic()<self.deadline,"agent.timeout","deadline")
        self.project.check()

    def call(self,name,arguments,*,entry=None,guide=False):
        with self.lock:
            if self.stop.is_set() or self.sealed:
                return dict(ok=False,error="agent.cancelled")
            if len(self.events)>=self.limit:
                self.rejected+=1
                self.over_budget[entry or (name if type(name) is str and name in self.actions else "unknown")]+=1
                return dict(ok=False,error="agent.budget",remaining=0)
            n=len(self.events)+1
            moment=time.monotonic()
            fn=self.actions.get(name) if type(name) is str else None
            self.active=name if fn else "unknown"
            self.drawing=None
            drawing=None
            reply=dict(receipt=n,revision=self.project.rev,remaining=self.limit-n,ok=False)
            if self.limit>1 and self.limit-n<=2:
                reply["budgetNotice"]="请汇总已核对范围、遗漏与阻塞原因。避免重复查询，未完成的任务保留在后续调查。"
            try:
                self.check()
                require(fn is not None,"agent.tool","unknown")
                if guide:
                    spec,=describe({name:fn})
                    reply.update(ok=True,guideOnly=True,canDisplay=False,preview=False,
                                 operation=name,description=spec["description"],schema=spec["inputSchema"])
                    return reply
                require(type(arguments) is dict and len(packed(arguments).encode())<=MAX_REQUEST,
                        "agent.arguments","object required")
                args=fn.tool_args.model_validate(arguments)
                if hasattr(self.project,"check_access"):
                    self.project.check_access(name,args)
                data,view=fn(**dict(args))
                self.check()
                require(len(packed(data).encode())<=MAX_RESULT,"agent.result","narrow scope")
                if (view and getattr(self.project,"pending_info",None) and name!="prepare_revision"
                        and not (name=="inspect_pending" and view.kind=="pending_page")):
                    # Read receipts can inform the answer, but cannot displace an open approval.
                    view=None
                if view:
                    require(view.kind=="preview","agent.preview","view")
                    self.presentations[n]=view
                self.activity=self.activity.seen(name,data)
                reply.update(ok=True,data=data,canDisplay=bool(view),preview=bool(view and view.proposal))
                if hasattr(self,"observations"):
                    self.observations[n]=data
                brief=dict(data)
                if isinstance(brief.get("rows"),list):
                    brief["rows"]=brief["rows"][:2]
                if len(packed(brief))<=2600:
                    self.context.append(dict(receipt=n,tool=name,data=brief))
            except ValidationError as e:
                reply.update(error="agent.arguments",invalid=[
                    dict(field=str(v["loc"][0])[:48] if v["loc"] else "input",reason=v["type"])
                    for v in e.errors(include_input=False)[:4]])
                if entry and entry!=name:
                    reply["hint"]="同一入口传 action 和 help=true，不带 args 可查完整参数。"
                if name=="find_text":
                    reply["hint"]="term 是一个必填的字面词。also 是至多 7 个其他字面词的数组。source 只能用 sources 的单一 source 句柄，after 用上一页 next。首次搜索省略 after。"
            except Problem as e:
                reply.update(error=e.code)
                if e.code in ("edit.conflict","source.stale","agent.timeout","agent.cancelled"):
                    self.expired=True
                    self.stop.set()
            except (OSError,UnicodeError):
                reply["error"]="agent.io"
            except Exception:
                reply["error"]="agent.internal"
            finally:
                if reply.get('error') in RECOVERY:
                    reply.setdefault('hint',RECOVERY[reply['error']])
                # Limit diagnostics to schema names. An extra key may itself contain
                # text copied from a private document. Do not persist it or its value.
                extra={}
                if entry:
                    extra["entry"]=entry
                if guide:
                    extra["guideOnly"]=True
                if reply.get("invalid") and fn:
                    fields=fn.tool_args.model_fields
                    extra["invalid"]=[dict(field=row["field"] if row["field"] in fields else "other",
                                           reason=row["reason"] if re.fullmatch("[a-z_]{1,50}",row["reason"]) else "other")
                                      for row in reply["invalid"]]
                self.events.append(dict(tool=self.active,receipt=n,ok=reply["ok"],**extra,
                                        code=reply.get("error"),elapsed=round(time.monotonic()-moment,3),
                                        resultHash=digest(packed(reply).encode())))
                if reply['ok']:
                    self.drawing=drawing
                self.active=None
            return reply

    def finish(self,answer):
        with self.lock:
            self.check()
            self.sealed=True
            require(isinstance(answer,Answer),"agent.response","shape")
            require(answer.message.strip() and all(c in "\r\n\t" or c.isprintable() for c in answer.message),
                    "agent.response","text")
            cited=set(answer.evidence)
            valid={e["receipt"] for e in self.events if e["ok"] and not e.get("guideOnly")}
            require(cited<=valid and len(cited)==len(answer.evidence),"agent.citation","receipt")
            if answer.type in ("finding","preview"):
                require(cited,"agent.citation","no receipt")
            if answer.display:
                require(answer.display in cited and answer.display in self.presentations,"agent.display","view")
            plan=self.presentations.get(answer.display)
            require(bool(plan and plan.proposal)==(answer.type=="preview"),"agent.preview","type")
            return plan

    def summary(self):
        events=list(self.events)
        return dict(calls=len(events),successful=sum(r["ok"] for r in events),active=self.active,
                    rejected=self.rejected,elapsed=round(time.monotonic()-self.started,1),
                    errors=dict(Counter(r["code"] for r in events if not r["ok"])))
