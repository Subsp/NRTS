"""On-demand internal passage review in the selected drawing. No implicit scope joins."""
import re

from .. import board_pair,passages,scope_choice
from ..kernel import require
from . import analysis,board_review,net_review,previews,scopes
from .board import hit
from .board_pairs import ISSUES,_cells
from .placements import _reader
from .scenes import scene

REQUEST=net_review.INTERNAL
BLOCK=r"不要|不用|不必|取消|跳过|别查|不查|禁止|假设|假如|如果|写入|提交|增添|添加|改连接|更改|删除|合并|强制|忽略|替换"
WHY={
    **ISSUES,
    "missing_reference":"声明缺少完整引脚定位","other_domain":"不是电气内部声明",
    "other_basis":"不是设计依据","missing_context":"工况或依据未注明",
    "different_occurrence":"两端未指向同一设计器件","different_pins":"声明和图中引脚不一致",
    "quarantined":"对应的声明未获采纳","competing_declarations":"存在多个内部声明",
    "no_native_declaration":"没有精确对应的内部声明",
}
STOP={"no_assembly":"还没有已建立的整机接线表声明。保留两侧网络，内部通路待证。",
      "same_net":"两端已经同网，无需跨越器件。不能据此证明器件内部导通。",
      "no_arrangement":"没有完整的分段组合。先核对端点或网络缺口，未跨过断点。",
      "not_two_terminal":"无法核实为完整的两脚器件。未按局部可见的引脚推定通路。",
      "unresolved_contacts":"没有两个完整可核实的端点，无法核对内部通路。"}
ORDER=r"第\s*([一二两三四五六七八九十0-9]{1,4})\s*"
PROOF=r"原文|原行|原始记录|原始依据|接线表原件|声明原件|原始声明"
MOVE=r"^(?:请|再|接着|查看|回到|看|翻到|翻|换一|继续)*(上|下)一(?:页|组)(?:工况|原文|范围|条件)?$"


def _scopes(d,text):
    # Only strip enquiry verbs. All remaining conditions and version tokens
    # must match named fields in a single assembly, even on a follow-up.
    ask=re.sub(r"查证|核查|重查|改查|查一下|调查|只查|检查|查|复查|复验|哪个|哪些|切换为"," ",text)
    choices=scopes.generated(d)
    if not choices:
        # A bare request on a drawing is still answerable without a built
        # assembly. Never discard a named condition that cannot be checked.
        fields,error=scope_choice.fields([],ask)
        return fields,[],error
    return scope_choice.resolve(choices,ask)


def _context(board,q,identities):
    rest=net_review.QUALIFIED.sub(lambda m:m[1]+" ",q)
    for name in sorted(set(identities),key=len,reverse=True):
        rest=re.sub(r"(?<![a-zA-Z0-9_])"+re.escape(name)+r"(?![a-zA-Z0-9_])"," ",rest,flags=re.I)
    rest=re.sub(REQUEST+"|"+PROOF+"|"+ORDER+"(?:处|个器件|个中间器件|项|份)"," ",rest)
    rest=re.sub(r"设计声明|通路|声明|器件|电气|有没有|有无|有|是否|能否|证据|依据|么|哪一条|一下|这条|逐段|之间|到|路径|第二端|两端|各段|该处|沿途|沿|原件|请问|中间|可以|确定|成立|走通|连通|导通|帮忙|对应"," ",rest)
    fields,rows,error=_scopes(board.d,rest)
    if error or (fields and len(rows)!=1):
        return None,"没有唯一匹配的版本或工况。请说明一组条件，没有沿用其他记录。"
    return (rows[0]["key"] if fields else None),None


def begin(board,*,option=None,group=None,scope_offset=0):
    d=board.d
    args={k:v for k,v in board.args.items() if k in
          ("left","right","left_number","right_number","size","begin","net","gaps_only")}
    if args["net"] or args["gaps_only"] or (not args["right"] and args["left_number"]):
        return d.say("请先查看整个器件的两端，或明确要逐段核对的两个器件。")
    if option is not None:
        args["begin"]=0
    offset=board.offset if option is None else option
    if d.active_group and group and d.active_group!=group:
        return d.say("与当前整机范围不同，未换用其他工况。")
    request=dict(**{k:board.design[k] for k in ("doc","sha","member")},
                 left=args["left"],right=args["right"],left_number=args["left_number"],
                 right_number=args["right_number"],group=group or d.active_group,
                 option=offset if args["right"] else 0,max_gaps=3,scope_offset=scope_offset)
    board.remember()
    return previews.start(d,dict(kind="passages",base=d.rev,request=request,args=args,offset=offset))


def present(d,job,result):
    board=d.pcb
    require(board and result["request"]==job["request"] and result["revision"]==d.rev and
            all(result["request"][k]==board.design[k] for k in ("doc","sha","member")),
            "pair.stale","different selection")
    board.check()
    return net_review.show(board,**job["args"],offset=job["offset"],passage=result)


def verify(board,result,page):
    d=board.d
    query=result["request"]
    require(result["revision"]==page["revision"]==d.rev and
            all(query[k]==page[k] for k in ("doc","sha","member")) and
            query["left"]==page["left"]["id"] and query["right"]==(page["right"] or {}).get("id") and
            (not page["right"] or result["segmentStamp"]==net_review._stamp(page)) and
            (not d.active_group or query["group"]==d.active_group),
            "pair.stale","device selection or scope changed")
    board_pair.verify(_reader(d),d.w,result)


def _tag(entry):
    code=(entry.get("connection") or {}).get("key")
    return dict(component=entry["component"],ref=entry["ref"],numbers=entry["numbers"],
                status=entry["status"],code=code,text=("设计声明 "+code if entry["status"]=="declared_internal"
                else WHY[entry["reason"]]),cited=bool(entry.get("citations")))


def _missing(result,view):
    reason=result["reason"]
    if reason!="no_assembly":
        return STOP[reason]
    # Keep the gap visible even if nothing can be joined against this design.
    # Only mention devices which are visible on this page.
    names=dict.fromkeys(s[k]["ref"] for s in view.get("segments",[]) for k in ("before","after") if s[k])
    if view.get("part"):
        names[view["part"]["ref"]]=None
    if not names:
        return STOP[reason]
    subject="、".join(names)
    return f"还没有已建立的整机接线表声明。{subject} 内部通路待证，不能判定导通或断开。各网络仍独立。"


def annotate(board,result,data,view,text,opts):
    verify(board,result,data)
    reason=result["reason"]
    note="仅核查设计声明 · 未证明方向、额定能力或实物导通"
    if reason=="select_scope":
        # While choosing, avoid showing contacts/network controls from an unbound scope.
        for k in ("contacts","segments","part","search","issues","stops"):
            view.pop(k,None)
        view.update(mode="passage_scopes",label="请选择一组设计条件",warning="不跨工况拼接",
                    scopes=[dict(title=r["scope"]["system"],subtitle=scopes.badge(r["scope"]))
                            for r in result["scopes"]])
        n=result["scopeCount"]
        return (f"有 {n} 组已建模范围。请说版本、工况或本页第几组，逐组查证。",
                ["第一组"]+(["下一组"] if result["nextScope"] else []),note)
    if reason in STOP:
        return _missing(result,view),opts,"仅核对本版图 · 方向与实物通断均未确认"
    rows=[_tag(item) for item in result["boundaries"]]
    index={r["component"]:r for r in rows}
    group=result["scope"]
    label=scopes.badge(group)
    count=result["declared"]
    gaps=len(rows)-count
    view["passages"]=dict(declared=count,total=len(rows),scope=label,system=group["system"])
    if view["mode"]=="contacts":
        view["passages"]["single"]=rows[0]
    else:
        for row in view["segments"]:
            for side in ("before","after"):
                if boundary:=row[side]:
                    tag=index[boundary["component"]]
                    require(boundary["numbers"]==tag["numbers"],"pair.stale","changed pins")
                    row[side]=dict(boundary,review=tag)
        view["warning"]=f"{gaps} 处内部待证" if gaps else ""
        if result.get("searchLimited"):
            view["warning"]+=" · 搜索受限" if gaps else "搜索受限"
    description=f"{group['condition'] or '工况未注明'} · {count} / {len(rows)} 处有内部设计声明。"
    if gaps:
        first=next(t for t in rows if t["status"]=="unknown")
        description+=first["ref"]+" "+first["text"]+"，停在此处。"
    description+="各网络仍独立，实物导通未知。"
    if result.get("searchLimited"):
        description+="搜索受限。"
    if view["mode"]=="contacts" and view["warning"]:
        description+=view["warning"]+"。"
    cite=next((r for r in rows if r["cited"]),None)
    if cite:
        opts=[cite["code"]+" 声明原行",*opts]
    return description,opts,note


def _choose(board,q,result):
    from .turns import number
    if m:=re.fullmatch(MOVE,q):
        pos=result["scopeOffset"]+(passages.PAGE if m[1]=="下" else -passages.PAGE)
        if 0<=pos<result["scopeCount"]:
            return begin(board,scope_offset=pos)
        return board.d.say("这一侧没有更多工况，没有换用其他范围。")
    if m:=re.fullmatch(r"(?:请|选|查|查看|看|核对|本页|本组|用|按照|只|检查|按)*"+ORDER+"(?:组|项|个|条)(?:范围|条件|工况)?",q):
        index=number(m[1])-1
        if 0<=index<len(result["scopes"]):
            return begin(board,group=result["scopes"][index]["group"])
        return board.d.say("本页没有这一组，未换用其他工况。")
    fields,matches,error=_scopes(board.d,q)
    if not error and fields and len(matches)==1:
        return begin(board,group=matches[0]["key"])
    return board.d.say("没有唯一匹配的工况。请说明本页第几组，未拼接不同范围。")


def _page(board,info,offset):
    d=board.d
    cells=board.args["passage_cells"]
    if not 0<=offset<(len(cells) if cells else len(d.original)):
        return d.say("本行已到头，可以说“返回”。")
    if cells:
        d.original_pos=offset
        d.view=scene(d.original_title,kind="quote",note=d.original_note)
        shown=cells[offset:offset+info["size"]]
        d.view["quote"]="\n".join(k+"　"+v for k,v in shown)
        d.view["segmentReview"]=dict(info,cells=shown,offset=offset,total=len(cells))
    else:
        analysis.raw_page(d,offset)
        d.view["segmentReview"]=dict(info,offset=offset)
    return d.say("已重读"+d.original_title+"。"+(f"第 {offset+1}–{offset+len(shown)} 列，共 {len(cells)} 列。" if cells else ""))


def _quote(board,q,view,result):
    from .turns import number
    d=board.d
    if not result.get("boundaries"):
        return d.say("本次没有匹配的内部声明，未借用其他版本或位号。")
    rows=result["boundaries"]
    numbers=re.findall(ORDER+r"(?:处|个器件|个中间器件|项)",q)
    if len(numbers)>1 or len(re.findall(ORDER+r"份",q))>1:
        return d.say("请一次指定一处声明和一份来源，未代选。")
    n=re.search(ORDER+r"(?:处|个器件|个中间器件|项)",q)
    ix=number(n[1])-1 if n else None
    candidates=[]
    for i,row in enumerate(rows):
        code=row.get("connection",{}).get("key")
        if hit(row["ref"],q) or code and hit(code,q):
            candidates.append(i)
    if ix is not None:
        candidates.append(ix)
    # Reject extra names instead of defaulting to a previously selected row.
    permitted={name for row in rows for name in (row["ref"],row.get("connection",{}).get("key")) if name}
    group,problem=_context(board,q,permitted)
    if problem or group and group!=result["group"]:
        return d.say("指定的版本、工况或编号与当前范围不一致，没有读入其他声明。")
    if not candidates and len(rows)==1 and not numbers:
        candidates=[0]
    if len(set(candidates))!=1 or not 0<=candidates[0]<len(rows):
        return d.say("请指定一处中间器件或声明编号，没有替你选取。")
    i=candidates[0]
    selected=rows[i]
    if not selected.get("citations"):
        return d.say("此处没有唯一可定位的内部声明原行。可回到对应网段核对端点。")
    position=re.search(ORDER+r"份",q)
    count=len(selected["citations"])
    if not position and count>1:
        return d.say(f"这条声明存在 {count} 份来源，请说要看第几份声明原行。")
    j=number(position[1])-1 if position else 0
    if not 0<=j<count:
        return d.say("这条声明没有该份来源，未改看其他证据。")
    raw=passages.quote(_reader(d),d.w,result,i,index=j)
    board.remember()
    board_review.clear(d)
    loc=raw["locator"]
    line=loc.get("row") or loc.get("line")
    d.original=raw["text"]
    d.original_title=selected["connection"]["key"]+" · 内部声明"+(f" · 第 {line} 行" if line else "")
    d.original_note=d.source_name(raw["doc"])+" · "+raw["sha"][:12]
    cells=_cells(raw)
    board.args=dict(board.args,passage_cells=cells)
    info={k:view[k] for k in ("stamp","member","board","parent")}
    info.update(mode="quote",passageProof=True,doc=raw["doc"],sha=raw["sha"],file=d.source_name(raw["doc"]),
                line=line,locator=loc,label=scopes.badge(result["scope"]),key=selected["connection"]["key"],
                size=(4 if d.viewport_small or d.simple else 5) if cells else 185)
    return _page(board,info,0)


def respond(board,q,view):
    d=board.d
    result=board.args.get("passage")
    if re.fullmatch(net_review.BACK,q) or re.search(BLOCK,q):
        return
    from .turns import SIMPLE
    focus=re.fullmatch(r"(?:请|帮我|太多了|图面|这个|先|再|就|这里|信息|内容|有点|能不能|可以|，|,)*(?:"+SIMPLE+r"|只看一段|一次一段)(?:了|一点|一些|点|吧|好吗|吗|，简单点|，只看一段)*",q)
    restore=re.fullmatch("请?(?:多一点|恢复默认|恢复正常|恢复显示|恢复信息量|展开原来的组)",q)
    if view.get("passageProof"):
        if (focus or restore) and board.args["passage_cells"]:
            width=2 if focus else (4 if d.viewport_small else 5)
            return _page(board,dict(view,size=width),d.original_pos//width*width)
        if m:=re.fullmatch(MOVE,q):
            return _page(board,view,max(0,d.original_pos-view["size"]) if m[1]=="上" and d.original_pos else
                         d.original_pos+(view["size"] if m[1]=="下" else -view["size"]))
        if re.search(PROOF,q):
            board.back()
            if (re.search("声明|接线表",q) or board_review.identifiers(board,q)) and not re.search(
                    "焊盘|网络|引脚|端点|位号原行",q):
                return _quote(board,q,d.view["segmentReview"],result)
            return d.say("已收起上一条原行，请指定一处器件或声明编号。")
        return
    if view["mode"]=="passage_scopes":
        if not re.search(REQUEST,q) or not board_review.identifiers(board,q):
            return _choose(board,q,result)
        return
    if view["mode"] not in ("comparison","contacts"):
        return
    if result and (focus or restore):
        width=1 if focus else (2 if d.viewport_small else 3)
        if view["mode"]=="comparison":
            return net_review._visit(board,begin=board.args["begin"]//width*width,size=width)
        return net_review._visit(board,offset=board.offset//width*width,size=width)
    if result and re.search(PROOF,q) and (re.search("接线表|内部|声明|中间器件",q) or any(
            hit((row.get("connection") or {}).get("key"),q) for row in result["boundaries"])):
        if re.search("焊盘|网络|引脚|端点|位号原行",q):
            return d.say("请分别查接线表声明和版图原行，本次未选用任何一处。")
        return _quote(board,q,view,result)
    if result and re.match(r"^(?:请|这次|现在|再|只)*(?:换成|改用|改查|改看|切换到|换到|切到|查|按|用|看)",q):
        fields,matches,error=_scopes(d,q)
        if not error and fields and len(matches)==1:
            return begin(board,group=matches[0]["key"])
        if re.search("换成|改用|改查|切换到|换到|切到|工况|构型|版本",q) and not re.search(REQUEST,q):
            return d.say("没有唯一匹配的工况。请核对条件，当前选择未变。")
    if result and re.search("哪里断|哪一段|哪一处|卡在|缺口在哪|哪(?:些|几段|几处).{0,8}(?:没证|没[有]?声明|缺|待证|不确定|未核|不清楚|断)|缺什么|哪段",q) and not re.search(
            r"[A-Za-z0-9]|焊盘|网段原|端点|脚号|网络原",q):
        if result["reason"] in STOP:
            return d.say(_missing(result,view))
        pending=[r for r in result["boundaries"] if r["status"]!="declared_internal"]
        if not pending:
            return d.say("本组中间器件都有设计声明。仍缺少实物通断依据，不能判定实际导通。")
        return d.say("仍待证 · "+"、".join(r["ref"]+" "+WHY[r["reason"]] for r in pending)+"。没有推断导通或断开。")
    if result and not re.search(r"[A-Za-z0-9]",q) and re.search(
            "导通|真的通|能走通|不通|断路|实物|能用吗|信号方向|哪个方向|方向呢|同一个网|并成一个网|流向",q):
        if result["reason"] in STOP:
            return d.say(_missing(result,view))
        return d.say("没有判定导通或断开。设计声明不合并网络，方向和额定值需要独立依据，实物通断还需装配或测试记录。")
    proof_query=result and re.search("依据|证据",q) and not re.search("焊盘|网络|原理图|位号|端点|型号|手册|版本|引脚",q)
    if proof_query and not re.search(REQUEST,q) and result["reason"] in STOP:
        # A designator line verifies a label, never a through-device claim.
        return d.say(_missing(result,view))
    if re.search(REQUEST,q) or proof_query:
        if result and result.get("boundaries") and not re.search("改查|换成|重新|从|逐段|路径|工况|版本|构型|接线表原",q):
            matches=[r for r in result["boundaries"] if hit(r["ref"],q)]
            names=board_review.identifiers(board,q)
            if len(matches)==1 and names==[matches[0]["ref"]]:
                r=matches[0]
                group,problem=_context(board,q,[r["ref"]])
                if problem:
                    return d.say(problem)
                if group and group!=result["group"]:
                    return begin(board,group=group)
                if r["status"]=="declared_internal":
                    return d.say(f"{r['ref']} 对应设计声明 {r['connection']['key']}。实物导通未知，可核对声明原行。")
                return d.say(r["ref"]+" "+WHY[r["reason"]]+"。没有推断器件内部导通。")
        if not re.search(REQUEST,q):
            return
        rest=re.sub(REQUEST," ",q)
        if not re.sub(r"请|再|帮我|先|试试|查看|查证|检查|核查|重查|查|看看|看|核对|复核|找|能否|有没有|有|中间|的|这些|所有|一下|本组|是否|这个|这条|各段|图上|器件|所需|电气|通路|声明|接线表|证据|依据|设计|对应|和|吗|呢|哪些|待证|[，, ：: ]","",rest).strip():
            return begin(board,group=result["group"] if result else None)
