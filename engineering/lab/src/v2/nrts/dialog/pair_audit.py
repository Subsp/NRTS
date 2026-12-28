"""Language entry and bounded, reversible views of an independent board-mating scan."""
import re

from .. import board_audit
from ..kernel import require
from . import pair_scope,previews,scopes
from .board import hit
from .scenes import cards,node


STATUS={"design_pair":"两端可追","local_gap":"板内有缺口","unresolved":"配接待核","not_applicable":"不适用"}
MODES={"all":set(STATUS),"supported":{"design_pair","local_gap"},"traceable":{"design_pair"},
       "missing":{"unresolved","local_gap"},"unresolved":{"unresolved"},"excluded":{"not_applicable"}}
LABEL={"all":"配接核查","supported":"两端有设计依据","traceable":"两侧可追踪","missing":"有缺口",
       "unresolved":"配接待核","excluded":"不适用"}
BATCH=board_audit.LIMIT
ALL=r"全部|所有|整批|逐条|逐个|挨个|每一?条|一遍|总体|全工程|全项目|全都|批量|排查|总共|整体|汇总|统计|全查"
ASK=r"哪些|几条|多少|哪几|有几|能否|能不能|还有什么|如何|有没有|是否|找出|列出|只看|只列|列一下|筛出"
WHY=r"待核|核实|有据|没依据|依据|设计文件|证据|已查|缺口|实物|可追|能追|能查|能跨|查不到|查不清|对得上|不适用|缺失|成功|问题|未核|图纸|版图|两端|断点|存疑"
SUBJECT=r"配接|跨板(?:接口|映射|连接(?!器)|接线|引脚|对应)|板间(?:接口|接线|映射|连接(?!器)|引脚|对应)"


def mode(q):
    if re.search("不适用|不在.*范围|非电气",q):
        return "excluded"
    if re.search("待核|还没核|未核|未验证|没有.{0,5}依据|没有.{0,5}证据|没依据|缺少.{0,6}依据|没对应|没对上",q):
        return "unresolved"
    if re.search("缺口|断点|问题|存疑|缺失|缺证|缺依据|有风险|查不到|不清楚|不完整|不确定|不能追|不能跨",q):
        return "missing"
    if re.search("能追|可追|能展开|能跨",q):
        return "traceable"
    if re.search("(?:有|具备|带有)(?:了|明确|独立|两端|设计|图纸|版图|原生|完整|的|可靠|已核对|文件)*(?:依据|证据)|已对应|对得上|已核实",q):
        return "supported"
    return "all"


def asked(q):
    return (re.search(SUBJECT,q) and (re.search(ALL,q) or
            re.search(ASK,q) and re.search(WHY,q) or
            re.search("查查|核查|核对|检查|调查|复查",q) and re.search(WHY,q)))


def begin(d,q):
    from . import board_pairs as pairs
    choices=pairs._choices(d)
    if any(hit(r["key"],q) for r in choices):
        return
    matches,_=pair_scope.matching(d,q,choices)
    if not matches and (choices or pair_scope.identifiers(q)):
        return d.say("当前范围没有符合这些条件的配接。没有改为核查其他板或构型。")
    ids=[r["id"] for r in matches] if len(matches)!=len(choices) else None
    scope=mode(q)
    if re.search("实物|实际接通|实际连通|装配|导通",q):
        return d.say("接线表和版图只能核对设计配接。没有装配和测试记录，不能判断实物导通。可问“哪些板间配接有版图依据”。")
    return _start(d,ids,scope,0)


def _start(d,ids,scope,offset):
    from .board_pairs import _clear
    _clear(d)
    return previews.start(d,dict(kind="board_audit",base=d.rev,group=d.active_group,
                                 connections=ids,scope=scope,offset=offset,limit=BATCH))


def run(reader,w,job,cancelled=None,progress=None):
    return board_audit.inspect(reader,w,job["base"],group=job["group"],connections=job["connections"],
                               offset=job["offset"],limit=job["limit"],cancelled=cancelled,progress=progress)


def present(d,job,result):
    from .board_pairs import _context
    require(result["group"]==d.active_group==job["group"] and result["revision"]==d.rev==job["base"]
            and result["offset"]==job["offset"],"pair.stale","wrong audit scope")
    ctx=dict(_context(d),audit=result,job=job,offset=0,size=1 if d.simple else (2 if d.viewport_small else 3))
    return _filter(d,ctx,job["scope"])


def _filter(d,ctx,mode):
    options=[r["connection"] for r in ctx["audit"]["rows"] if r["status"] in MODES[mode]]
    return show(d,dict(ctx,filter=mode,offset=0,options=options))


def _tag(r):
    from .board_pairs import ISSUES,SIDES
    status=r["status"]
    if status=="not_applicable":
        return "非电气、数据或通信配接"
    if r["reason"]=="same_design_board":
        return "独立板实例待核"
    if status=="design_pair":
        return "两端设计引脚已对应"
    if status=="local_gap":
        missing=[SIDES[k] for k,e in r["ends"].items() if not e["traceable"]]
        return "、".join(missing)+"板内网络待核"
    gaps=[(SIDES[k],ISSUES.get(e["reason"],"未核实")) for k,e in r["ends"].items() if not e["verified"]]
    return ("两端"+gaps[0][1] if len(gaps)==2 and gaps[0][1]==gaps[1][1]
            else gaps[0][0]+gaps[0][1] if len(gaps)==1 else "两端原因不同，需分别核对")


def show(d,ctx):
    from .board_pairs import verify
    verify(d,ctx)
    data=ctx["audit"]
    filtered=ctx["options"]
    off,size=ctx["offset"],ctx["size"]
    shown=filtered[off:off+size]
    by_id={r["connection"]["id"]:r for r in data["rows"]}
    items=[]
    scoped={r["connection"]["group"] for r in data["rows"]}
    common=scopes.badge(data["rows"][0]["connection"]["scope"]) if len(scoped)==1 else ""
    for c in shown:
        r=by_id[c["id"]]
        names=" / ".join(r["ends"][k]["name"] for k in ("left","right"))
        tag=STATUS[r["status"]]
        tone="warning" if r["status"] in ("unresolved","local_gap") else ""
        label=_tag(r) if common else _tag(r)+" · "+c["scope"]["system"]+" · "+scopes.badge(c["scope"])
        items.append(node(c["id"],c["key"]+" · "+names,label,
                          "port",tag=tag,tone=tone))
    d.board_pair=ctx
    counts=data["counts"]
    total,checked=data["total"],data["checked"]
    skipped=data["quarantinedConnectionRowsInScopes"]
    hidden=total-len(items)
    more=data["next"] is not None
    summary=" · ".join(f"{v} {STATUS[k]}" for k,v in counts.items() if v)
    title=LABEL[ctx["filter"]]
    if not filtered:
        title="本批没有符合项" if checked else "未找到正式配接"
    if not data["complete"]:
        title+=f" · 总计 {total} 条，本批 {checked} 条"
    note="只核对设计，实物导通待查。"
    if skipped:
        note=f"同范围另有 {skipped} 行接线未入模。"+note
    if more:
        note="还有其他批次。"+note
    d.view=cards(title,items,note=note)
    d.view["omitted"]=hidden
    d.view["matingReview"]=dict(mode="list",offset=off,shown=len(shown),total=len(filtered),size=size,
                                audit=dict(summary=summary,checked=checked,total=total,
                                           start=data["offset"],counts=counts,subset=ctx["filter"],
                                           unadmitted=skipped,hidden=hidden,next=more,context=common,
                                           files=len(data["documents"]),scopes=data["reviewedScopes"]))
    prefix=f"已核对 {checked} 条。" if data["complete"] else f"共 {total} 条，本批核对 {checked} 条。"
    facts=(f"两端可追 {counts['design_pair']} 条，"
           f"有缺口 {counts['local_gap']+counts['unresolved']} 条，不适用 {counts['not_applicable']} 条。")
    if not checked:
        prefix="当前范围没有已入模的配接。"
        facts=""
    if len(filtered)==1 and ctx["filter"]!="all":
        row=by_id[filtered[0]["id"]]
        prefix=filtered[0]["key"]+" · "+_tag(row)+"。"
        if not data["complete"]:
            prefix=f"本批 {checked} 条中，"+prefix
        facts="仅说明设计，实物导通待核。"
    elif filtered and (ctx["filter"]!="all" or off or size==1):
        prefix=f"{LABEL[ctx['filter']]}共 {len(filtered)} 条，正看第 {off+1}–{off+len(shown)} 条。"
        facts=f"本批有 {counts['unresolved']+counts['local_gap']} 条存在缺口。"
    if skipped:
        facts+=f"另有 {skipped} 行接线未入模。"
    if not filtered and checked:
        facts+="本批没有符合筛选的项。"
    tip=("可说“下一组”。" if off+size<len(filtered) else "可说“下一批”。" if more else
         "说编号或本组第几条可逐端复核。" if filtered else "可说“看本批全部”。" if checked else "")
    return d.say(prefix+facts+tip)


def _unadmitted(d,ctx,codes):
    from .gaps import Gaps,REGISTER
    data=ctx["audit"]
    if not data["quarantinedConnectionRowsInScopes"]:
        return d.say("本批涉及的接线记录中，没有因建模校验被排除的行。端点没有设计依据仍然可能发生。")
    groups={r["connection"]["group"] for r in data["rows"]}
    if not groups:
        groups={data["group"]} if data["group"] else set(d.state["assemblies"])
    panel=Gaps(d)
    refs=[]
    keep={}
    for doc,entries in panel.groups[REGISTER].items():
        for item in entries:
            detail=item["detail"]
            if detail.get("group") in groups and detail.get("table")=="connection":
                refs.append((detail["group"],detail))
                keep.setdefault(doc,[]).append(item)
    require(len(refs)==data["quarantinedConnectionRowsInScopes"]
            and board_audit._unadmitted(refs)==data["quarantineStamp"],"pair.stale","unadmitted rows differ")
    if codes:
        if len(codes)!=1:
            return d.say("请只指定一个未入模的接线编号。没有自动选择其他记录。")
        keep={doc:[entry for entry in items if entry["detail"]["key"].casefold() in codes]
              for doc,items in keep.items()}
        keep={doc:items for doc,items in keep.items() if items}
        keys={(item["detail"]["key"],item["detail"]["group"]) for rows in keep.values() for item in rows}
        if len(keys)!=1:
            return d.say("没有唯一匹配该编号的未入模接线。没有展开其他构型的记录。")
    panel.groups.clear()
    panel.groups[REGISTER]=keep
    panel.total=sum(len(items) for items in keep.values())
    panel.code=REGISTER
    d.gaps=panel
    return panel.records(next(iter(keep))) if len(keep)==1 else panel.documents(REGISTER)


def narrow(d,q,ctx):
    if re.search("未入模|没入模|未建模|没建模|哪几行|哪两行|被排除|没加进|没进模型|被隔离|冲突原行|冲突行",q):
        return _unadmitted(d,ctx,pair_scope.identifiers(q))
    if re.fullmatch(r"(?:请|再|继续|接着|核对|看|查|查看|换到|转到|返回)*(?:上|下)一批(?:配接)?",q):
        data=ctx["audit"]
        offset=data["offset"]-ctx["job"]["limit"] if "上一批" in q else data["next"]
        if offset is None or offset<0:
            return d.say("这一侧没有其他批次。核查范围未变。")
        return _start(d,ctx["job"]["connections"],ctx["filter"],offset)
    if re.fullmatch(r"(?:请|看|再看|查看|恢复|显示|列出|回到|本批|所有|全部|配接|清单|取消筛选|不筛选|的|重新)+",q
                    ) and re.search("全部|所有|取消筛选|不筛选",q):
        return _filter(d,ctx,"all")
    if mode(q)!="all" and re.search(ASK+"|只要|仅看|筛选|看看|查看|那.*呢|^看",q) and not re.search(r"第.+[条项]|上一组|下一组",q):
        # Named questions are scoped afresh, never an implicit filter over
        # a previous set of owners or versions.
        matches,named=pair_scope.matching(d,q,[r["connection"] for r in ctx["audit"]["rows"]])
        if pair_scope.identifiers(q) or named or len(matches)!=ctx["audit"]["checked"]:
            return
        return _filter(d,ctx,mode(q))
