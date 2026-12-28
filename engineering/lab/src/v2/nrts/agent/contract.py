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
from ..kernel import Problem, digest, packed, require
from ..naming import HINTS

Key = Annotated[str, Field(pattern=r"^[a-f0-9]{24}$")]
Word = Annotated[str, Field(min_length=1,max_length=100,pattern=r"^[^\x00-\x1f\x7f]+$")]
Offset = Annotated[int, Field(ge=0,le=10_000_000)]
STRICT=ConfigDict(extra="forbid",strict=True,allow_inf_nan=False)
MAX_RESULT=14500
MAX_REQUEST=65536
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
    return {name:getattr(obj,name) for name in dir(type(obj))
            if hasattr(getattr(type(obj),name,None),"tool_args") and not name.startswith("_")}


def describe(actions):
    specs=[]
    for name,fn in actions.items():
        text=inspect.getdoc(fn)
        if name in HINTS:
            text=(text or "")+"\n"+HINTS[name]
        specs.append(dict(name=name,description=text,inputSchema=fn.tool_args.model_json_schema()))
    return specs


class References:
    """No user path or invented design ID is ever resolved by an action."""
    def __init__(self,scope,previous=None):
        self.scope=scope
        self.table=dict(previous.table) if previous and previous.scope==scope else {}

    def bind(self,kind,*values):
        spec=(kind,*values)
        ref=digest(packed([self.scope,spec]).encode())[:24]
        require(self.table.get(ref,spec)==spec,"agent.collision",kind)
        require(len(self.table)<12000 or ref in self.table,"agent.handles",kind)
        self.table[ref]=spec
        return ref

    def get(self,ref,kind):
        known=self.table.get(ref)
        require(known and known[0]==kind,"agent.reference",kind)
        return known[1:]


def safe_word(name,shared,*,designator=False):
    """No raw source excerpts. Names not already given by the user stay local."""
    if not isinstance(name,str) or not name or len(name)>100 or not name.isprintable():
        return None
    if "/" in name or "\\" in name or "://" in name:
        return None
    if name.casefold() in shared.casefold():
        return name
    if designator and re.fullmatch(r"[A-Za-z]{0,5}\d{1,6}([_-]\d{1,5})?[A-Za-z]?",name):
        return name
    return None


class ProcedureMismatch(Problem):
    """Explain a rejected candidate without giving the provider private labels or a draft."""
    def __init__(self,problem,flow,shared):
        super().__init__(problem.code,problem.details)
        missing=[]
        guards={g["name"] for g in flow["guards"]}
        for n,edge in enumerate(flow["edges"],1):
            for name in ("source","target","guard"):
                key=edge[name]
                if key and key not in (guards if name=="guard" else flow["states"]):
                    missing.append(dict(edge=n,field=name,name=safe_word(key,shared)))
        self.repair=dict(missing=missing[:8],omitted=max(0,len(missing)-8),saved=False,
                         stateCount=len(flow["states"]),guardCount=len(guards))


class ScopeMismatch(Problem):
    """Return only host-selected field names and values already shared by the engineer."""
    def __init__(self,scope,shared,fields):
        super().__init__("first.system","scope fields differ")
        self.mismatch=sorted(fields)
        self.known={k:value for k,v in scope.items() if (value:=safe_word(v,shared))}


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

    def call(self,name,arguments,*,entry=None,guide=False,oversize=False):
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
            if self.limit-n<=2:
                reply["budgetNotice"]="请汇总已核对范围、遗漏与阻塞原因。避免重复查询，未完成的任务保留在后续调查。"
            try:
                self.check()
                if oversize:
                    reply.update(error="agent.arguments",invalid=[dict(field="input",reason="too_long")],
                                 hint="输入超过 64 千字节，缩短本次参数后重试。本次未执行。")
                    return reply
                require(fn is not None,"agent.tool","unknown")
                if guide:
                    spec,=describe({name:fn})
                    reply.update(ok=True,guideOnly=True,canDisplay=False,preview=False,
                                 operation=name,description=spec["description"],schema=spec["inputSchema"])
                    return reply
                require(type(arguments) is dict and len(packed(arguments).encode())<=MAX_REQUEST,
                        "agent.arguments","object required")
                args=fn.tool_args.model_validate(arguments)
                if name=="parallel_review":
                    require(not any(view.proposal for view in self.presentations.values()),
                            "review.order","start independent readings before proposing")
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
                    from .navigation import record
                    view=record(self.project,name,args,view)
                    if self.live_drawings:
                        from .inflight import prepare
                        drawing=prepare(self,name,view,n)
                    self.presentations[n]=view
                self.activity=self.activity.seen(name,data)
                reply.update(ok=True,data=data,canDisplay=bool(view),preview=bool(view and view.proposal))
                if hasattr(self,"observations"):
                    self.observations[n]=data
                if name=="compare_load_cases":
                    from .load_cases import context
                    brief=context(data)
                else:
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
                reply["error"]=e.code if re.fullmatch(r"[a-z][a-z0-9_.-]{0,70}",e.code) else "agent.check"
                if entry and e.code=="agent.tool":
                    reply["hint"]="请查本轮入口的 action 枚举。参数放入 args，help=true 时省略 args。"
                if e.code=="view.network_name":
                    reply["hint"]="请用 search_design 在同一版图和投影中按 term 查网名，选择准确的 network 句柄。"
                if e.code=="placement.format":
                    reply["hint"]="此格式不支持完整的引脚核验。查 pad_memberships 查看设计焊盘归网，不能以此推断信号方向。"
                if e.code=="folder.limit":
                    reply["hint"]="扫描超过索引预算，清单未生成。请用户缩小资料目录，不要重复扫描。"
                if e.code in ("first.incomplete","schedule.ambiguous") and name=="prepare_system_import":
                    reply["hint"]="没有附加文件或建模。用 folder_inventory 看例外。允许时先 prepare_import 单独预览导入，确认后再查 system_scopes，不能忽略冲突或猜选。"
                if e.code in ("seed.conflict","seed.inventory","seed.protected","seed.unchanged"):
                    reply["hint"]="未更新。用 model_sources 查看状态。不可猜选、覆盖本地改动、重导替代换版或扩大权限。"
                if e.code=="first.incomplete" and name=="prepare_import":
                    reply["hint"]="未附加资料。用 folder_inventory 核对目录中的例外、原生模型文件和根记录。允许时另行预览扫描，不得跳过失败项。"
                if name=="prepare_behavior":
                    if isinstance(e,ProcedureMismatch):
                        reply.update(validation=e.repair,hint=(
                            "本次提议有未声明的端点或条件。validation.missing 列出迁移序号、字段和已共享名称。"
                            "按目标新增的中间状态须在同一 revision.add_states 声明，新增条件放 add_guards。"
                            "对已有状态核对精确名称。不能把缺失状态猜作另一个已有端点。不要重发原错误提案。"))
                    if e.code=="procedure.referenced":
                        reply["hint"]="初始状态或已有迁移仍引用该状态。若要求保留这些引用，必须停止，不能擅自删除或重写。"
                    if e.code=="procedure.competition":
                        reply["hint"]="同一状态和事件已有迁移。明确要求修改时按原 transitionRef 更新，不要叠加另一条竞争迁移。"
                if isinstance(e,ScopeMismatch) and name=="prepare_system_import":
                    reply.update(mismatchedFields=e.mismatch,knownScope=e.known,
                                 hint="只有一个登记范围。knownScope 仅列已共享的字段。若误把版本拼入系统名，逐字段精确重试。实际不一致则停止，不得省略条件或换版。")
                if e.code=="study.terminals":
                    reply["hint"]="无法唯一确定电源和负载。用 load_terminals 核对明确声明，不要猜配对。"
                if e.code=="agent.connector_hidden":
                    reply["hint"]="指定目标属于当前收起的连接件。可明确将 include_connectors 设为 true，表示仅在投影中纳入连接件。"
                if e.code=="wire.scope":
                    reply["hint"]="先核对端口归属。外部共网可用同级网络部件建模，让每个引脚分别接到相同网络。不得擅自断言同一芯片内部短接。跨层需要明确边界端口。"
                if e.code=="project.protected":
                    reply["hint"]="恢复的声明受保护。只可新增或修改属于本地追加设计的条目，不得修改导入声明或跨文件批量提交。"
                if e.code=="author.in_use":
                    reply["hint"]="对象或下级仍有外部引用。说明影响，不要替用户删除相关约束或接线。"
                if e.code=="pair.proof" and name=="internal_evidence":
                    reply["hint"]="只能查本方案 proofOptions 中已有的依据。没有声明时用 terminal 逐脚核对，不能证明内部导通。"
                if e.code in ("trace.requirement","trace.binding","trace.bindings","trace.target","trace.type"):
                    reply["hint"]="先用 trajectory_requirements 核对字段与类型。每个字段要有唯一的观测映射，目标来自当前状态机，不允许提供测量结果。"
                if e.code.startswith("task."):
                    reply["hint"]="可查 project_status.localTask。不同工程、修订、范围或已过期的目标不能续查。不得自行清除旧目标。"
                if e.code=="review.evidence":
                    reply["hint"]="使用该角色的 readableReceipts，不能读取建议回执。合并建议用 prepare_joint_edit。"
                if e.code=="state.rewind":
                    reply["hint"]="撤去的事件数至少为已提交数减已消费数，不能超过已提交数。"
                if e.code=="variant.page":
                    reply["hint"]="概览只能用 offset=0 和 detail=false。明细要选择非空类别，按上次返回的 next 续查。"
                if e.code in ("edit.conflict","source.stale","agent.timeout","agent.cancelled"):
                    self.expired=True
                    self.stop.set()
            except (OSError,UnicodeError):
                reply["error"]="agent.io"
            except Exception:
                reply["error"]="agent.internal"
            finally:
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
            require(answer.message.strip() and all(c in "\r\n\t\u3000" or c.isprintable() for c in answer.message),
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
