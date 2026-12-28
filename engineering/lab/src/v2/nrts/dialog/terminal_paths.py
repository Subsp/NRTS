"""Talk through a sheet pin, its pad occurrences and the layout-local net, one scope at a time."""
import re

from .. import terminal_trace
from ..kernel import require
from . import formal,placements as compare
from .scenes import scene

PIN=r"(?:引脚|管脚|针脚|脚号|脚位)"
NUMBER=r"(?:[a-zA-Z][a-zA-Z0-9_.+\-]*|[0-9][a-zA-Z0-9_.+\-]*)"
# The unquoted, spoken ordinal is normalized. Literal design keys are never renumbered.
SPOKEN=r"(?:[二三四五六七八九]?十[一二三四五六七八九]?|[零一二三四五六七八九])"
AFTER=re.compile(PIN+r"\s*(?:编号|号)?\s*(?:是|为|第|[:：#])?\s*("+NUMBER+"|"+SPOKEN+r"(?![零一二三四五六七八九十百共]))\s*(?:号)?")
BEFORE=re.compile(r"(?<![A-Za-z0-9_.+\-])(?:第\s*)?("+NUMBER+r")\s*(?:号)?(?:引脚|针脚|管脚|脚)")
ORDINAL_PIN=re.compile(r"第\s*("+SPOKEN+r")\s*号?(?:引脚|针脚|管脚|脚)")
EXACT=re.compile(PIN+r'\s*[“「"]([^”」"]{1,128})[”」"]')
ORDER=re.compile(r"(?:本组|这组)?第\s*([一二三四五六七八九123456789])\s*(?:项|处|条|行|个)")
PROOF=r"(?:原文|原行|哪一行|记录|出处|来源|证据|依据)"
MORE=r"(?:再|请|看|换|查看|接着|翻到|跳到|给我看|继续看)*(?:下(?:一|个)?组|上(?:一|个)?组|下一页|上一页|继续|接着看|再看一组)"
BACK=r"(?:返回|回到|回看|退回|回去)(?:刚才的|该|这组|上一步)?(?:原理图|图页|引脚|焊盘|引脚与焊盘|引脚对照|引脚列表|引脚表|引脚路径|引脚映射)?"
NETWORK=r"(?:帮我|请|再|看|看看|查看|沿着|沿|打开|追踪|追查|展开|进入|继续|去|到|跟踪|追|跟着|查|显示|转到|转向|定位|从|走|只看|当前|对应|这个|该|这条|此|这|那|一个|同|整条|整|网络|网|相连|连接|到|还|有|哪些|什么|其他|其它|器件|芯片|元件|接点|节点|板上|版图|中|在|上|呢|的|吗|与|着|，|,|\s)+"
HINTS=r"(?:引脚编号|引脚号|管脚号|符号引脚|引脚|脚位|管脚|针脚|脚号|焊盘号|焊盘|对应表|对照表|列表|落在哪|落到|哪里|哪个|哪几个|哪条|哪一|哪些|怎么|有几个|多少|有几|所有|全部|全体|各个|列出|一共|每个|每一|分别|几号|几条|怎么走|网络名|网络|接到了|接到|接了|接入|接的|接在|接|挂在|网名|同网|网|连接|连到|连着|连的|连|查出|沿着|从|追到|追踪|溯源|映射关系|映射|路径|之间|去向|具体|哪个|什么|分配给|分配|落|有没有|对应|位于|哪里|这件|当前|颗|只看|给我|一下|请|究竟|上面|还是|对应的|怎样|到|是|哪|了|这|那|块|条|有|个|呢|吗|[，,：:、\s])"
FAIL={
    "ambiguous_pin":"符号引脚编号不唯一",
    "missing_number":"缺少原理图引脚编号",
    "missing_layout_pin":"未核实同一符号引脚在版图中的使用",
    "different_symbol_pin":"两侧没有相同的符号引脚原行",
    "missing_pad":"封装焊盘或器件归属未核实",
    "competing_nets":"同一引脚的焊盘声明了不同网络",
    "incomplete_group":"同号焊盘没有全部核实",
    "unassigned_pad":"焊盘未分配网络",
    "undeclared_net":"未查到对应的网络声明",
}
PROOFS={"pin":"符号引脚","number":"引脚编号","footprint":"封装焊盘","pad":"焊盘分配","net":"网络声明"}


def starts(q,review=False):
    if re.search("不要|禁止|不是要|别查|取消|不要|建立|新建|写入|改为|修改|删除|移除|应用|合并|替换|添加|生成",q):
        return False
    specific=ORDINAL_PIN.search(q) or re.search(PIN+r"|焊盘|[A-Za-z0-9]\s*号?脚",q)
    return bool(specific and (review or re.search(r"原理图|图页|跨图|符号引脚",q)))


def _args(d,ctx,index):
    row=ctx["rows"][index]
    owner=row["selected"]
    return compare._reader(d),d.w,d.rev,row["doc"],row["sha"],owner["member"],owner["id"]


def verify(d,ctx):
    state=ctx["terminal"]
    page=terminal_trace.inspect(*_args(d,ctx,state["index"]),number=state["number"],
                                offset=state["offset"],limit=state["size"])
    require(page==state["page"],"source.stale","terminal correspondence changed")


def _root(ctx):
    return {k:v for k,v in ctx.items() if k!="terminal"}


def _query(d,ctx,index,number,*,offset=0,size=None,previous=None):
    row=ctx["rows"][index]
    if row["reason"]:
        return compare._show(d,_root(ctx),message=compare.REASONS.get(row["reason"],"实例尚未核实")+"，不能跨图追踪引脚。")
    size=size or (2 if d.viewport_small or d.simple else 4)
    page=terminal_trace.inspect(*_args(d,ctx,index),number=number,offset=offset,limit=size)
    state=dict(page=page,index=index,number=number,offset=offset,size=size,previous=previous)
    return present(d,dict(ctx,terminal=state))


def _detail(row):
    return dict(number=row["number"] or "待查",sheetPin=row["sheetPin"],layoutPin=row["layoutPin"],
                pad=row["pad"],padKey=row["padKey"],net=row["net"],name=row["netName"],status=row["status"],
                reason=FAIL.get(row["reason"]),count=row.get("padCount",0),expected=row.get("expectedPadCount"),
                lines={k:v["line"] for k,v in row["proofs"].items()})


def present(d,ctx,message=None):
    t=ctx["terminal"]
    page=t["page"]
    items=[_detail(r) for r in page["rows"]]
    summary=page["summary"]
    entry=compare._entry(d,ctx["rows"][t["index"]])
    offset,total=page["offset"],page["total"]
    part=entry["name"]
    label=f"{offset+1}–{offset+len(items)} / {total} 条" if items else "没有可显示的路径"
    unknown=(summary["ambiguousNumbers"]+summary["unmatchedPads"]+summary["unscopedBoardRecords"]+
             summary["conflictingAssignments"]+summary["sheetPins"]-summary["mappedPins"]+
             summary["mappedPads"]-summary["verifiedPaths"])
    if t["number"] is None:
        lead=(f"{part} 有 {summary['sheetPins']} 个原理图引脚，已核对 {summary['mappedPads']} 个焊盘。"
              f"{summary['verifiedPaths']} 条路径可追至版图网络。")
    else:
        lead=f"{part} 的 {t['number']} 脚有 {total} 条记录。"
    if not items:
        lead=("没有找到这个精确引脚编号。请核对编号、大小写和前导零。" if t["number"] is not None
              else "当前符号单元没有可独立核对的引脚。")
        if summary["ambiguousNumbers"]:
            lead+=f"存在 {summary['ambiguousNumbers']} 个引脚编号冲突。"
    elif len(items)==1:
        r=items[0]
        text=f"{part} · {r['number']} 脚"
        lead=(text+"对应焊盘 "+r["padKey"]+"，版图网络为 "+r["name"]+"。"
              if not r["reason"] else text+"。"+r["reason"]+"，已停止追踪。")
        if (r["expected"] or 0)>1:
            lead+=f"同号焊盘有 {r['expected']} 个，当前只看这一处。"
    elif any(r["reason"] for r in items):
        lead+="本组有待核实项。"
    if unknown and items and not any(r["reason"] for r in items):
        lead+="该器件另有待核实项。"
    if page["next"] is not None:
        lead+="还有下一组。"
    formal.clear_proof(d)
    d.menu=[]
    d.paging=None
    d.placement=ctx
    d.task="D1"
    d.view=scene("引脚与焊盘对照",kind="list",note="仅限同一版图 · 未判定实物接线和信号方向")
    compare._scope(d,ctx)
    d.view["placementReview"]=dict(mode="pins",entries=[entry],label=label,rows=items,summary=summary,
        number=t["number"],offset=offset,total=total,next=page["next"],warningCount=unknown,
        status="unresolved" if unknown or not items or any(r["reason"] for r in items) else "verified")
    actions=[]
    if len(items)==1:
        if items[0]["status"]=="verified":
            actions.append("沿网追踪")
        actions+=["焊盘分配原行"] if items[0]["pad"] else ["符号引脚原行"]
    elif items:
        actions+=["只看第一项"]
    if page["next"] is not None:
        actions.append("下一组")
    if offset:
        actions.append("上一组")
    if not actions or len(actions)<3:
        actions.append("全部引脚" if t["number"] is not None else "返回对照")
    d.view["choices"]=[dict(title=say,say=say) for say in actions[:3]]
    return d.say(message or lead)


def _field(q):
    text=re.sub(PROOF," ",q)
    fields=[]
    patterns=[("封装焊盘|封装","footprint"),("引脚编号|针脚编号|脚号|引脚号|引脚号码|编号","number"),
              ("符号引脚|原理图引脚|管脚|引脚","pin"),("网络声明|网名|网络","net"),
              ("焊盘分配|版图焊盘|板上焊盘|焊盘","pad")]
    for pattern,key in patterns:
        if re.search(pattern,text):
            fields.append(key)
            text=re.sub(pattern," ",text)
    text=re.sub("可否|我要|现在|帮我|请|看一下|查看|看看|核对|重读|检查|查|看|打开|显示|这一处|这个|这条|当前|这项|这|的|呢|是|在哪|上|[ ，、,]","",text)
    if not text.strip() and len(fields)==1:
        return fields[0]


def _proof(d,ctx,index,field):
    state=ctx["terminal"]
    record=state["page"]["rows"][index]
    if field not in record["proofs"]:
        return present(d,ctx,"这条路径没有这一项依据。没有从别的焊盘借用原行。")
    proof=terminal_trace.quote(*_args(d,ctx,state["index"]),sheet_pin=record["sheetPin"],
                               pad=record["pad"],field=field)
    token={"pin":record["pinKey"],"number":record["number"],"pad":record["padKey"],
           "footprint":record["padKey"],"net":record["netName"]}[field]
    label=PROOFS[field]
    d.original=proof["text"]
    d.original_title=f"{label} · 第 {proof['line']} 行"
    d.original_note=f"本次设计文件 · {proof['sha'][:12]}"
    # Give the value in the body priority over a digit in a ticket or record ID.
    if field=="number" and token:
        literal=re.search(r'"value"\s*:\s*"('+re.escape(token)+r')"',d.original)
        pos=literal.start(1) if literal else -1
    else:
        pos=d.original.find(token) if token and d.original.count(token)==1 else -1
    start=min(max(pos-65,0),max(0,len(d.original)-185))
    info=dict(index=index,line=proof["line"],label=state["page"]["ref"]+" · "+(record["number"] or "待查")+" 脚",
              field=field,instance=token,highlight=pos,sha=proof["sha"],archive=proof["archive"],terminal=True,
              sheetPin=record["sheetPin"],pad=record["pad"],originalLabel=label)
    return compare._raw(d,ctx,info,start)


def _network(d,ctx,index):
    from .board import Board
    t=ctx["terminal"]
    page=t["page"]
    row=page["rows"][index]
    if row["status"]!="verified":
        return present(d,ctx,FAIL.get(row["reason"],"依据未齐")+"。未向其他器件延伸。")
    design=dict(doc=page["doc"],sha=page["sha"],member=page["layoutMember"])
    board=d.pcb if ctx["request"].get("design") else Board(d,design)
    require(board and board.design==design,"source.stale","terminal board selection")
    board.check()
    net=board.nets.get(row["net"])
    if not net:
        excluded=next((x for x in board.data.get("excluded",[]) if x["id"]==row["net"]),None)
        reason=("该网络仅见一个器件" if excluded and excluded["reason"]=="single"
                else "该网络有未核实的端点" if excluded and excluded["reason"]=="incomplete"
                else "当前视图缺少完整引脚对应")
        return present(d,ctx,reason+"。已保留焊盘及网络原行，没有推断其他连接。")
    origin=[e for e in net["ends"] if e["part"]==page["layout"] and e["pad"]==row["pad"]
            and e.get("pin")==row["layoutPin"] and e["number"]==row["number"]]
    require(len(origin)==1 and net["name"]==row["netName"],"source.stale","terminal path changed")
    if d.pcb is board:
        board.remember()
    else:
        board.from_placement=ctx
    d.pcb=board
    if uid:=ctx["rows"][t["index"]].get("port"):
        from .port_path import bind
        bind(board,uid,page["layout"],"引脚对照")
    return board.net(row["net"],origin=row["pad"])


def _ordinal(q,count):
    hits=list(ORDER.finditer(q))
    if not hits:
        return (0 if count==1 else None),q
    if len(hits)!=1:
        return None,q
    n=hits[0][1]
    pos=int(n)-1 if n.isascii() else "一二三四五六七八九".index(n)
    return (pos if pos<count else None),ORDER.sub("",q)


def _number(q):
    matches=(list(EXACT.finditer(q)) or list(AFTER.finditer(q)) or list(BEFORE.finditer(q))
             or list(ORDINAL_PIN.finditer(q)))
    if not matches:
        return None,q
    if len(matches)>1:
        return False,q
    m=matches[0]
    key=m[1]
    if m.re==BEFORE and key[0].isalpha() and not m[0].startswith("第") and m[0].endswith(("引脚","管脚","针脚")):
        # "U17 引脚" names another occurrence. Never treat the unknown U17 as
        # a request for pin U17 on the previously selected component.
        return None,q
    if m.re!=EXACT and re.fullmatch(SPOKEN,key):
        from .turns import number
        key=str(number(key))
    return key,q[:m.start()]+" "*(m.end()-m.start())+q[m.end():]


def _narrow(d,ctx,i):
    prev=ctx["terminal"]
    if len(prev["page"]["rows"])<=1:
        return present(d,ctx)
    return _query(d,ctx,prev["index"],prev["number"],offset=prev["offset"]+i,size=1,previous=prev)


def _one_up(d,ctx):
    prev=ctx["terminal"].get("previous")
    if prev:
        back=dict(ctx,terminal=prev)
        verify(d,back)
        return present(d,back)
    return compare._show(d,_root(ctx))


def _goto(d,ctx,q):
    t=ctx["terminal"]
    review=d.view["placementReview"]
    page=t["page"]
    quote=review["mode"]=="quote"
    if re.fullmatch(BACK,q) or re.fullmatch(r"返回(?:上一组|上一步)|回到刚才的图",q):
        compare.verify(d,ctx)
        return present(d,ctx) if quote else _one_up(d,ctx)
    if re.fullmatch(r"(?:回到|返回|回看)(?:实例|跨图|图页)?对照(?:结果)?",q):
        compare.verify(d,ctx)
        return compare._show(d,_root(ctx))
    if quote and re.fullmatch(r"(?:查看|看)?[上下]一页(?:原文)?",q):
        compare.verify(d,ctx)
        return compare._raw(d,ctx,review["receipt"],review["offset"]+(185 if "下" in q else -185))
    if re.fullmatch(MORE,q):
        compare.verify(d,ctx)
        prev="上" in q
        start=t["offset"]-t["size"] if prev else page["next"]
        if start is None or start<0:
            return present(d,ctx,"这一方向没有更多路径。可说“全部引脚”或“返回对照”。")
        return _query(d,ctx,t["index"],t["number"],offset=max(0,start),size=t["size"],previous=t["previous"])
    if re.fullmatch(compare.WHY,q) or re.fullmatch(r"(?:怎么|为什么|如何|是怎么)(?:对应|追到|核对|匹配|确定)(?:的|上|到|网络|焊盘|引脚|呢)*",q):
        compare.verify(d,ctx)
        return present(d,ctx,"先核实同一设计实例和符号单元，再按原始引脚记录查封装焊盘、板上分配和网络声明。不同网络或证据缺口处停止。")
    if re.fullmatch(r"(?:是否|这是|那|这|可以|能否|确定|确认|已经|能|证明|说明|哪|个|什么|谁|是|了|信号|电流|方向|流向|输入|输出|实物|连线|接线|连接|系统|端口|映射|通了|接通|吗|呢|的)+",q) and re.search("方向|流向|输入|输出|实物|系统|接通",q):
        compare.verify(d,ctx)
        return present(d,ctx,"这里只核对板内网络。信号方向要看接口声明，实物接线和系统端口需要独立依据。")
    count=len(page["rows"])
    i,text=_ordinal(q,count)
    original=re.search(PROOF,q)
    network=re.search("网络|网|相连",text) and re.fullmatch(NETWORK,text)
    focus=ORDER.search(q) and re.fullmatch(r"(?:只看|看|查看|展开|聚焦|显示|放大|选|选择|请|帮我|的|路径|\s)*",text)
    if original or network or focus:
        compare.verify(d,ctx)
        if not count:
            return present(d,ctx,"当前没有可追踪的引脚记录。请核对编号，没有沿用上一次的原行。")
        if i is None:
            return present(d,ctx,"请说本组中的一项，例如“第一项的焊盘原行”。未代选其他引脚。")
        if original:
            field=_field(text)
            if not field:
                return present(d,ctx,"请明确本项的一处依据，例如“引脚编号原行”“焊盘分配原行”或“网络原行”。")
            return _proof(d,ctx,i,field)
        return _network(d,ctx,i) if network else _narrow(d,ctx,i)


def _mask(d,q):
    # Preserve resolved identifiers, including the "::" of a disambiguated path and
    # Chinese names that happen to contain words like "网". Keep original offsets.
    spans=d.book.find(q,("part","port")) if not d.pcb else []
    def omit(match):
        if any(a<match.end() and match.start()<b for a,b,_ in spans):
            return match[0]
        return " "*(match.end()-match.start())
    return re.sub(HINTS,omit,q)


def turn(d,q,review):
    ctx=d.placement if review else None
    if ctx and ctx.get("terminal"):
        if action:=_goto(d,ctx,q):
            return action
    if not starts(q,bool(review)):
        return
    if re.search(PROOF,q):
        return
    requested,remainder=_number(q)
    if requested is False or requested is not None and not terminal_trace._text(requested):
        return compare._stop(d,"请一次说一个完整的引脚编号，或要求列出全部引脚。")
    clean=_mask(d,remainder)
    if ctx:
        i=compare._select(d,clean,ctx)
        if i is not None:
            compare.verify(d,ctx)
            return _query(d,_root(ctx),i,requested)
        if not re.sub(compare.FULL,"",clean):
            compare.verify(d,ctx)
            return compare._show(d,_root(ctx),message="请先说本组的一项或位号，例如“只看第二项”。")
    ids=compare._board_ids(d,clean) if d.pcb else compare._port_ids(d,clean)
    if isinstance(ids,dict):
        if d.choice and d.view.get("placementChoice"):
            # Keep the full spoken goal across a same-name clarification.
            _,a,b,options=d.choice
            d.choice=(q,a,b,options)
        return ids
    if len(ids)!=1:
        return compare._stop(d,"请先指定同一件器件，再查它的引脚和焊盘。")
    request=dict(ids=ids)
    if d.pcb:
        request["design"]=d.pcb.design
    rows=compare._investigate(d,request)
    if not ctx and not d.view.get("placementChoice"):
        if d.pcb:
            d.pcb.remember()
        else:
            d.remember(force=True)
    return _query(d,dict(base=d.rev,key=d.key,request=request,rows=rows),0,requested)
