"""Trace an explicitly scheduled interface, one local design and one original at a time."""
import json
import re

from .. import board_pair,schedule
from ..kernel import require
from . import analysis,board_route,board_review as review,pair_audit,pair_scope,previews,scopes
from .board import Board,hit
from .placements import _reader
from .scenes import cards,edge,node,scene

ASK=r"(?:板间|跨板|两块板(?:之间)?的?)(?:配接|接口|接线|接点|线束|映射|连接(?!器)|对接|引脚)|配接.{0,14}(?:哪一?脚|引脚|版图|焊盘|接到哪|对应到哪)"
AVOID=r"不要|不用|不查|别查|停止|取消|别看|先别|删掉|撤销|撤回|建立|创建|移除|改接|改成|更新|写入|编辑|调整|添加|新建|修改|假如|假设|如果|例如|举例|操作方法"
BACK=r"(?:请|帮我)?(?:返回|回到|退回|回看|再看|重看)(?:刚才的?|上一步的?|上一层的?|这条|那条)?(?:板间|跨板)?(?:配接|板间连接)(?:图|总览|核对|关系|示意图)?"
SIDES={"left":"起点","right":"终点"}
SIDE=r"起点|终点|左侧|右侧|左边|右边|出发端|目的端|第一块板|第二块板|前一块板|后一块板"
NUM=r"[0-9一二三四五六七八九十两]{1,4}"
ISSUES={
    "missing_context":"接线表缺少工况或依据类型",
    "unsupported_domain":"不属于电气、数据或通信配接",
    "missing_reference":"接线表缺少原生定位",
    "invalid_fingerprint":"设计文件指纹格式不符",
    "competing_reference":"端口与引脚存在竞争映射",
    "ambiguous_snapshot":"多份已登记快照具有相同指纹",
    "missing_snapshot":"未找到对应的授权快照",
    "legacy_snapshot":"旧文件缺少可核对的定位键",
    "missing_component":"版图或器件标识无法唯一定位",
    "wrong_board":"所属板与接线表不符或缺失",
    "wrong_designator":"位号与版图不符",
    "placement":"原理图和版图的器件身份待查",
    "missing_pin":"未找到完全相同的引脚号",
    "pin_limit":"同一引脚对应的焊盘过多",
    "unresolved_pin":"图纸引脚到焊盘和网络的归属待查",
}


def starts(q):
    return (board_route.asked(q) or bool(re.search(ASK,q))) and not re.search(AVOID,q)


def _choices(d):
    return [r for r in board_pair.catalog(d.state) if not d.active_group or r["group"]==d.active_group]


def _context(d):
    return dict(key=d.key,group=d.active_group,base=d.rev)


def verify(d,ctx):
    require(ctx and all(ctx[k]==v for k,v in _context(d).items()),"pair.stale","wrong scope")
    if ctx.get("result") or ctx.get("audit"):
        board_pair.verify(_reader(d),d.w,ctx.get("result") or ctx["audit"])


def _clear(d):
    if not d.pcb:
        d.remember(force=True)
    d.pcb=d.member_doc=d.design_port=d.placement=d.paging=d.last_route=d.study=None
    d.board_pair=d.handbook=d.layout_search=d.choice=d.scope_menu=d.gaps=d.sources=None
    d.menu,d.steps=[],[]
    d.task="D3"
    review.clear(d)


def _list(d,ctx,message=None):
    if ctx.get("audit"):
        return pair_audit.show(d,ctx)
    verify(d,ctx)
    rows=ctx["options"]
    off,size=ctx["offset"],ctx["size"]
    shown=rows[off:off+size]
    nodes=[]
    for r in shown:
        names=[d.state["items"][d.state["items"][r[s]]["owner"]]["name"] for s in SIDES]
        nodes.append(node(r["id"],r["key"]+" · "+" / ".join(names),
                          r["scope"]["system"]+" · "+scopes.badge(r["scope"]),kind="port"))
    d.board_pair=ctx
    d.view=cards("接线表声明的配接",nodes,note="选定一条后，重读接线表与两端原件。")
    d.view["omitted"]=len(rows)-len(shown)
    d.view["matingReview"]=dict(mode="list",offset=off,shown=len(shown),total=len(rows),size=size)
    return d.say(message or f"当前有 {len(rows)} 条配接声明。请说连接编号或本组第几条。"+
                 ("还可说“下一组”。" if off+size<len(rows) else ""))


def _start(d,r):
    _clear(d)
    job=dict(kind="board_pair",base=d.rev,connection=r["id"],group=r["group"])
    if "pathRequest" in r:
        job["route"]=r["pathRequest"]
    return previews.start(d,job)


def _request(d,q):
    rows,named=pair_scope.matching(d,q,_choices(d))
    literal=[e for e in rows if hit(e["key"],q)]
    if not literal and (view:=d.view.get("interfaceReview")) and view.get("mode")=="pair" and re.search(
            "这个|当前|这条|该配接|两端|这对",q):
        selected=view["rows"][0]["connection"]
        literal=[r for r in rows if r["id"]==selected]
        if not literal:
            return d.say("当前接口没有匹配的接线表配接声明，没有换成其他接口。")
    if literal:
        rows=literal
    if len(rows)==1 and not re.search("哪些|列出|清单|列表|几条|多少",q):
        if literal or len(named)>=2 or re.fullmatch(
                r"(?:请|帮我|看|查|核对|查看|显示|追踪|一下|当前|本工程|的|这条|所有|全部|板间|跨板|配接|连接|情况|\s)+",q):
            return _start(d,rows[0])
    _clear(d)
    if not rows:
        d.view=scene("没有匹配的配接声明",note="停在板边界 · 实物连通性未知")
        return d.say("当前范围没有匹配的接线表配接。需要明确两端设备、端口和设计依据。没有按相同网名或位号跨板。")
    return _list(d,dict(_context(d),options=rows,offset=0,size=2 if d.viewport_small or d.simple else 3))


def _entry(d,side,end):
    status=end["status"]=="corroborated"
    net=end.get("network")
    reason=ISSUES.get(end["reason"],"")
    if end.get("boardEvidence")=="ownership_unverified":
        reason="版图缺少可核对的所属板记录。需补原生归属依据。"
    elif end.get("boardEvidence")=="declared_board_mismatch":
        reason="版图所属板与接线表冲突。需核对接线表的板标识和设计版本。"
    if status and not end["localTrace"]:
        reason="网络含未核对的端点" if net["state"]=="incomplete" else "未查到其他同网器件"
    return dict(side=side,label=SIDES[side],owner=end["name"],port=end["port"],terminal=end["terminal"],
                device=end["deviceCode"],ref=end["reference"]["ref"],number=end["reference"]["pin_number"],
                model=end.get("model"),component=end.get("component"),network=net,
                member=end.get("member"),file=d.source_name(end["doc"]) if end.get("doc") else None,
                board=end["chain"][-1]["name"] if end.get("chain") else None,
                layout=end["chain"][0]["name"] if end.get("chain") else None,
                verified=status,canTrace=end["localTrace"],reason=reason,
                peer=end.get("peer"),count=len(end.get("paths",[])))


def _show(d,ctx,message=None):
    result=ctx["result"]
    choice=result["connection"]
    data=[_entry(d,s,e) for s,e in result["ends"].items()]
    verified=result["status"]=="design_pair"
    path=ctx.get("route")
    if path:
        verified=board_route.decorate(ctx,data)
    nodes=[node(e["terminal"],e["owner"],e["port"],"port",tag=e["label"]) for e in data]
    link=edge(choice["left"],choice["right"],"interface","接线表声明")
    link["id"]=choice["id"]
    review.clear(d)
    d.board_pair=dict(ctx,proofChoice=None,cells=())
    d.task="D3"
    d.view=scene(choice["key"]+" · 板间配接",nodes,[link],note="两侧网络各自独立 · 实物导通和方向待核")
    d.view["matingReview"]=dict(mode="pair",status=result["status"],reason=result["reason"],
         name=choice["key"],scope=scopes.badge(choice["scope"]),connection=choice["id"],ends=data,
         sources=len(result["citations"]),row=result["citations"][0]["locator"].get("row"),
         physical=result["physicalContinuity"],direction=result["direction"],merged=False)
    if path:
        d.view["matingReview"].update(route=path["status"],status="design_pair" if verified else "declaration_only")
        d.view["title"]=choice["key"]+" · 跨板路径"
        if not verified:
            d.view["links"]=[]
            d.view["note"]="停在板边界 · 未确认贯通"
    if focus:=ctx.get("focus"):
        chosen,hidden=sorted(data,key=lambda e:e["side"]!=focus)
        other=hidden["label"]+"已收起"
        if hidden.get("hold") or hidden["reason"]:
            other+=" · "+(hidden.get("hold") or hidden["reason"])
        if path and not verified:
            other+=" · 未跨板"
        if result["reason"]=="same_design_board":
            other+=" · 独立板实例待查"
        d.view["nodes"]=[n for n in nodes if n["id"]==chosen["terminal"]]
        d.view.update(links=[],omitted=1)
        d.view["matingReview"].update(ends=[chosen],focus=focus,other=other)
        text="只看"+chosen["label"]+" · "+chosen["owner"]+"。"+other+"。可说“另一侧”或“看两端”。"
    elif path:
        text=board_route.summary(ctx,data)
    elif verified:
        if any(not e["canTrace"] for e in data):
            label="和".join(e["label"] for e in data if not e["canTrace"])
            text="两端引脚有设计依据。"+label+"的网络不能完整展开。实物导通和方向待核。"
        else:
            text="两端引脚均已对应。两侧网络各自独立，实物导通和方向待核。可说“看看起点的网”或“接线表原文”。"
    elif result["reason"]=="same_design_board":
        text="两端指向同一设计板或版图的记录。缺少两个独立板的依据，未跨板。"
    else:
        reasons=[e["label"]+e["reason"] for e in data if not e["verified"]]
        if data[0]["reason"] and data[0]["reason"]==data[1]["reason"]:
            reasons=["两端"+data[0]["reason"]]
        text="仅见配接声明。"+"。".join(reasons)+"。未跨板。"
    return d.say(message or text)


def present(d,job,result):
    route=None
    if job.get("route"):
        result,route=result["pair"],result["route"]
        require(route["request"]==dict(job["route"],connection=job["connection"]),"pair.stale","different modules")
    require(result["connection"]["id"]==job["connection"] and job["group"]==result["connection"]["group"]
            and (not d.active_group or d.active_group==job["group"]),"pair.stale","wrong interface")
    return restore(d,dict(_context(d),result=result,route=route))


def restore(d,ctx,message=None):
    verify(d,ctx)
    d.pcb=d.member_doc=d.design_port=d.placement=d.paging=None
    return _show(d,ctx,message)


def _net(d,ctx,side):
    result=ctx["result"]
    verify(d,ctx)
    e=result["ends"][side]
    if path:=ctx.get("route"):
        if (d.pcb and d.pcb.from_board_pair and d.pcb.from_board_pair[1]!=side and not path["crossing"]):
            return d.say("缺少已核对的完整路径，不能跨到对端。可返回跨板路径，分别检查两端的原件。")
        if not path["legs"][side]["qualified"] and e["localTrace"]:
            reason=board_route.GAPS.get(path["legs"][side]["reason"],"指定器件未核实")
            return d.say(board_route.side_name(ctx,side)+reason+"，没有把其他器件的网络当成指定路径。")
    if not e["localTrace"]:
        reason=_entry(d,side,e)["reason"]
        return d.say(board_route.side_name(ctx,side)+reason+"，不能继续展开该端网络。")
    board=Board(d,{k:e[k] for k in ("doc","sha","member")})
    if board.pad_mode:
        board.projection(False)
    n=e["network"]
    net=board.nets.get(n["id"])
    require(net and (net["name"],net["line"],len(net["ends"]))==(n["name"],n["line"],n["pads"]),
            "placement.snapshot","wrong local net")
    ends=[p for p in net["ends"] if p["part"]==e["component"] and p["number"]==e["reference"]["pin_number"]]
    require(len(ends)==len(e["paths"]) and {(p["pin"],p["pad"]) for p in ends}==
            {(p["layoutPin"],p["pad"]) for p in e["paths"]},"placement.snapshot","unexpected contacts")
    board.from_board_pair=ctx,side
    board.check()
    d.pcb=board
    d.board_pair=None
    board.net(n["id"],ends[0]["pad"] if len(ends)==1 else None)
    d.task="D3"
    message=board_route.side_name(ctx,side)+" · "+e["name"]+" 的 "+n["name"]+f" 只在本板内，涉及 {n['components']} 个器件。"
    if len(ends)>1:
        message+=f"该脚有 {len(ends)} 个焊盘。"
    return d.say(message+"可说“返回配接”。")


def _cells(raw):
    # Tabular snapshots store literal cells as a key-sorted object. Show the
    # connection and both ports first without cutting a fingerprint in half.
    if raw.get("format") not in (".csv",".xlsx"):
        return ()
    columns=raw["columns"]
    cells=json.loads(raw["text"])
    keys=["object_id","name","parent_id","connection_id","from_id","from_port","to_id","to_port","kind","domain",*schedule.CONTEXT,
          *[side+"_"+key for side in ("from","to") for key in
            ("ref","pin_number","board_key","pcb_key","component_key","design_sha256")]]
    first=[columns[k] for k in keys if columns.get(k) in cells]
    names=first+[n for n in cells if n not in first]
    return [(key,cells[key]) for key in names]


def _page(d,info,offset):
    cells=d.board_pair.get("cells")
    if cells:
        if not 0<=offset<len(cells):
            return d.say("这一行已到头。可以说“返回配接”。")
        d.original_pos=offset
        visible=cells[offset:offset+info["size"]]
        d.view=scene(d.original_title,kind="quote",note=d.original_note)
        d.view["quote"]="\n".join(k+"　"+v for k,v in visible)
        d.view["matingReview"]=dict(info,cells=visible,offset=offset,total=len(cells))
        return d.say("已重读"+d.original_title+f"。当前为第 {offset+1}–{offset+len(visible)} 列，共 {len(cells)} 列。")
    if not 0<=offset<len(d.original):
        return d.say("原行已到头。可以说“返回配接”。")
    analysis.raw_page(d,offset)
    d.view["matingReview"]=info
    return d.say("已重读"+d.original_title+"。")


def _quote(d,ctx,side,field,index):
    result=ctx["result"]
    if side=="schedule":
        count=len(result["citations"])
        label="接线表"
    else:
        paths=result["ends"][side].get("paths",[])
        count=len(paths)
        label=board_route.side_name(ctx,side)+{"number":"引脚号","pin":"图纸引脚","net":"网络","pad":"焊盘","footprint":"封装"}[field]
        if count and index is None and field in ("number","pin","net"):
            # The shared assertion may be displayed only if every path points
            # to this same exact record. Otherwise require an explicit pad.
            keys=[p["proofs"].get(field) for p in paths]
            if keys[0] and all(k==keys[0] for k in keys):
                index=0
    if not count:
        return d.say("这个位置没有核实过的原行。可以查接线表原文。")
    if index is None and count>1:
        unit="份" if side=="schedule" else "个焊盘"
        d.board_pair=dict(ctx,proofChoice=(side,field))
        return d.say(label+"对应 "+str(count)+" "+unit+"。请说第几个，没有代选。")
    if index is None:
        index=0
    if not 0<=index<count:
        return d.say("序号超出了该处的证据范围，未切换原文。")
    if side!="schedule" and field not in paths[index]["proofs"]:
        return d.say("这条记录没有该字段的依据。没有换成别的焊盘。")
    raw=board_pair.quote(_reader(d),d.w,result,side,field=field,index=index)
    review.clear(d)
    d.pcb=None
    d.board_pair=dict(ctx,proofChoice=None,cells=_cells(raw))
    loc=raw.get("locator",{})
    line=loc.get("row") or raw.get("line") or loc.get("line")
    d.original_title=label+(f" · 第 {line} 行" if line else "")
    d.original=raw["text"]
    d.original_note=d.source_name(raw["doc"])+" · "+raw["sha"][:12]
    d.task="D3"
    return _page(d,dict(mode="quote",side=side,field=field,index=index,line=line,doc=raw["doc"],
                        size=(4 if d.viewport_small or d.simple else 5) if d.board_pair["cells"] else 185,
                        locator=loc,sha=raw["sha"],archive=raw.get("archive")),0)


def _side(ctx,q):
    result=ctx["result"]
    picked=set()
    for part in re.findall(SIDE,q):
        picked.add(board_route.order(ctx)[0 if part in ("起点","左侧","左边","出发端","第一块板","前一块板") else 1])
    for side,e in result["ends"].items():
        if any(hit(e[k],q) for k in ("name","deviceCode","port")):
            picked.add(side)
    return next(iter(picked)) if len(picked)==1 else None


def _choose(d,q,ctx):
    from .turns import SIMPLE,number
    verify(d,ctx)
    rows=ctx["options"]
    if ctx.get("audit"):
        if reply:=pair_audit.narrow(d,q,ctx):
            return reply
    if re.fullmatch(r"(?:请|看|查看|翻到|继续看|换到|回到)*(上|下)一?(组|页)|继续|还有呢",q):
        pos=ctx["offset"]+(-1 if "上" in q else 1)*ctx["size"]
        if not 0<=pos<len(rows):
            return d.say("这个方向没有其他配接声明。")
        return _list(d,dict(ctx,offset=pos))
    if re.search(SIMPLE,q):
        d.simple=True
        return _list(d,dict(ctx,size=1))
    if re.fullmatch("恢复信息量|多一点|恢复正常|恢复默认",q):
        d.simple=False
        return _list(d,dict(ctx,size=2 if d.viewport_small else 3))
    visible=rows[ctx["offset"]:ctx["offset"]+ctx["size"]]
    if match:=re.fullmatch(r"(?:请|帮我|核对|检查|决定|选|看|看看|查|查看|展开|打开|追踪|这组|本组|的|\s)*第\s*("+NUM+r")\s*(?:条|个|项|组)(?:配接|连接)?",q):
        index=number(match[1])-1
        if not 0<=index<len(visible):
            return d.say("本组没有这一条。没有换到另一组或其他版本。")
        return _start(d,visible[index])
    if re.search(r"第\s*"+NUM+r"\s*(条|个|项)",q):
        return d.say("请只选当前组的一条配接，未合并多个条件。")
    selected=[r for r in rows if hit(r["key"],q)]
    if selected and not re.search(AVOID,q) and not starts(q):
        matched,_=pair_scope.matching(d,q,selected)
        if len(matched)!=1:
            return d.say("没有唯一匹配全部条件的配接，没有替你选取其他编号或端点。")
        if len(matched)==1 and matched[0] in visible:
            match=matched[0]
            if match.get("pathRequest") and not re.fullmatch(
                    r"(?:请|选择|选|看|要|查|核对|沿|用|就|走|追踪|连接|编号|那条|这条|第|\s)*"+
                    re.escape(match["key"])+r"(?:这条|那条|吧|[。.]|\s)*",q):
                return d.say("尚未改变起点、终点或器件。请只说连接编号，或重新说明两端的完整路径。")
            return _start(d,match)
        return d.say("编号不在本组或存在多个版本，请按本组第几条选择。")


def turn(d,q):
    if not d.lib or d.pending or d.job or d.waiting or d.scan:
        return
    info=d.view.get("matingReview")
    source=d.pcb.from_board_pair if d.pcb else None
    if board_route.asked(q) and re.search("不要|不需要|不用|不查|别查|别看|先别",q):
        return d.say("已保留当前视图，没有继续追踪或切换证据。")
    if board_route.asked(q) and not re.search(AVOID,q):
        return board_route.start(d,q)
    if (info or source or re.search(ASK,q)) and re.search("不要|不需要|不用|不查|别查|别看|先别",q) and re.search(
            ASK+"|起点|终点|原文|焊盘|另一侧|对端|上一条|下一条",q):
        return d.say("已保留当前视图，没有继续追踪或切换证据。")
    if not re.search(AVOID,q) and pair_audit.asked(q) and not (
            info and info["mode"]=="list" and d.board_pair.get("audit") and
            re.search("只看|只要|本批|筛选",q)):
        if reply:=pair_audit.begin(d,q):
            return reply
    if (info or source) and (ctx:=(source[0] if source else d.board_pair)) and ctx.get("route"):
        verify(d,ctx)
        if response:=board_route.follow(d,q,ctx):
            return response
    if (info or source) and re.fullmatch(BACK,q):
        ctx=source[0] if source else d.board_pair
        if ctx.get("result"):
            return restore(d,dict(ctx,focus=None))
    if source:
        ctx,side=source
        if re.fullmatch(r"(?:请|我想|再|看|换到|切换到|看看|切到|查看|打开|展开|核对)*(?:另一端|对端|另一边|另外一块板|另一块板|另一侧)(?:的|所在|网络|网|端点|板内|同网|呢|吧)*",q):
            if ctx["result"]["status"]!="design_pair" or ctx.get("route") and not ctx["route"]["crossing"]:
                return d.say("缺少已核对的两端配接，不能跨到对端。可说“返回配接”。")
            return _net(d,ctx,"right" if side=="left" else "left")
        if re.search("配接|起点|终点",q) and not starts(q) and not re.search(AVOID,q):
            if response:=_follow(d,q,ctx):
                return response
    if info and not d.pcb and not re.search(AVOID,q):
        ctx=d.board_pair
        verify(d,ctx)
        if info["mode"]=="list":
            if response:=_choose(d,q,ctx):
                return response
        else:
            if info["mode"]=="quote":
                if re.fullmatch("下一页|继续|下一段|往后|上一页|上一段|往前",q):
                    return _page(d,info,d.original_pos+(-1 if q[0]=="上" or "前" in q else 1)*info["size"])
                if re.fullmatch("返回|回到上一步|上一层|返回上层|退回",q):
                    return restore(d,ctx)
            explicit=starts(q) and (pair_scope.identifiers(q) or any(hit(r["key"],q) for r in _choices(d)))
            if not explicit:
                if response:=_follow(d,q,ctx):
                    return response
    if starts(q):
        return _request(d,q)


def _follow(d,q,ctx):
    from .turns import number,SIMPLE
    verify(d,ctx)
    result=ctx["result"]
    focus=ctx.get("focus")
    # An explicit new connection or conflicting qualifier must not borrow
    # proof, a diagram or a physical verdict from the previous selection.
    choice=result["connection"]
    addressed=any(hit(r["key"],q) for r in _choices(d))
    related=addressed or re.search(SIDE+"|配接|引脚|管脚|证据|焊盘|另一端|对端|为何|为什么|哪里断|同网|导通|缺什么|缺口|原文|原行|网络|跨板|只看|只讲|只保留|实物|两端",q)
    if related and not pair_scope.current(d,q,result,_side(ctx,q)):
        if addressed and not hit(choice["key"],q) and not re.search("原文|原行|依据|焊盘|引脚|第几个",q):
            return _request(d,q)
        return d.say("当前是 "+choice["key"]+"。指定的条件与本次配接不一致，没有替你选其他端点。请说明要核对的连接编号。")
    if addressed and hit(choice["key"],q) and re.fullmatch(r"(?:请|查看|看看|换到|核对|看|查|切到|\s)*"+re.escape(choice["key"]),q,re.I):
        return restore(d,dict(ctx,focus=None))
    if re.fullmatch(r"(?:请|帮我)?(?:恢复信息量|恢复正常|恢复默认|多一点|看两端|展开两侧|看两边|显示两端|一起看|回到两端)",q):
        d.simple=False
        return restore(d,dict(ctx,focus=None))
    if focus and re.fullmatch("返回|上一层|返回上层|退回",q):
        return restore(d,dict(ctx,focus=None))
    if focus and re.fullmatch(r"(?:再|看|切到|换到|换|展开|看看)*(?:另一侧|另一端|另一边|对端|下一组|上一组)(?:呢|吧)?",q):
        return restore(d,dict(ctx,focus="right" if focus=="left" else "left"))
    if re.search(SIMPLE+"|只讲|只看|单看|只要看|只保留|只显示",q) and not re.search("网络|同网|依据|原文|原行|记录|焊盘",q):
        side=_side(ctx,q)
        if not side:
            if not re.search(SIMPLE,q) or re.search(r"只讲|只看|只保留|只显示|两端|两边",q):
                return d.say("请指定要保留的起点或终点，没有替你选另一块板。")
            order=board_route.order(ctx)
            side=focus or next((s for s in order if not result["ends"][s]["localTrace"] or
                                ctx.get("route") and not ctx["route"]["legs"][s]["qualified"]),order[0])
        d.simple=True
        return restore(d,dict(ctx,focus=side))
    if ctx.get("proofChoice") and (pos:=re.fullmatch(r"(?:就|要|选|看|查看|打开|核对)*第\s*("+NUM+r")\s*(?:个|项|份|条)(?:焊盘|原文|依据)?",q)):
        return _quote(d,ctx,*ctx["proofChoice"],number(pos[1])-1)
    if re.search(r"同一个?网|是否同网|一个网络|合并|方向|导通|装配|实物|实际接通|实际连",q):
        return d.say("接线表的起点和终点只标明两侧。板内网络相互独立，同名也不能合并。实物导通、安装状态和信号方向都待核。")
    if re.search("差什么|缺什么|缺哪些|为什么|为何|哪里断|还需要|哪边没|哪端没|卡在|缺口|没法展开",q):
        gaps=[]
        for k,e in result["ends"].items():
            hint=_entry(d,k,e)["reason"]
            if ctx.get("route"):
                hint=board_route.GAPS.get(ctx["route"]["legs"][k]["reason"],hint)
            if e.get("missing"):
                hint+=" · "+"、".join(schedule_name for key,schedule_name in schedule.NATIVE_END.items() if key in e["missing"])
            if hint:
                gaps.append(board_route.side_name(ctx,k)+hint)
        if result["reason"]=="same_design_board":
            return d.say("两个位置可能是同一板的不同导出。要确认跨板，需不同设计归属或独立板实例的装配记录。")
        if len(gaps)==2 and gaps[0][2:]==gaps[1][2:]:
            gaps=["两端"+gaps[0][2:]]
        return d.say("。".join(gaps)+"。" if gaps else "已核对设计配接。判断实物导通还需对应构型的装配与测试记录。")
    evidence=bool(re.search("原行|原文|依据|证据|出处|来源|第几行|查证|记录",q))
    positions=re.findall("第\\s*("+NUM+r")\s*(?:个|份|条|项|处|颗)",q)
    if len(positions)>1:
        return d.say("请一次核对一个原始位置。")
    idx=number(positions[0])-1 if positions else None
    if evidence and re.search("电流|电压|额定|温度|功耗|功率|手册|规格书|数据表|试验|测试|实测",q):
        return
    if re.search("接线表|线缆表|电缆表|配接表|整机声明",q) and evidence:
        return _quote(d,ctx,"schedule","row",idx)
    side=_side(ctx,q)
    if not side and focus and not re.search(SIDE+"|两端|两板|两侧|两边|另一|对端",q) and re.fullmatch(
            r"(?:请|帮我|我想|查|看看|看|展开|只看|核对|查看|继续|这边|本侧|这里|该端|第|个|[零一二三四五六七八九十两\d]|原行|证据|原文|依据|焊盘|图纸|引脚|管脚|网络|同网|网|封装|记录|的|\s)+",q):
        side=focus
    if evidence:
        if not side:
            if re.search(SIDE+"|焊盘|引脚|网络|图纸|两端",q):
                return d.say("请说明只核对起点还是终点的原行。")
            if not re.fullmatch(r"(?:请|给我|帮我|查|看|看看|查看|展开|复查|核对|这条|当前|配接|声明|原行|原文|来源|依据|证据|记录|出处|的|在哪|呢|是什么|从哪来|第|份|条|个|[一二三四五六七八九十两0-9]|\s)+",q):
                return
            return _quote(d,ctx,"schedule","row",idx)
        field=("footprint" if "封装" in q else "net" if "网络" in q or "网名" in q
               else "pad" if "焊盘" in q else "pin" if "图纸引脚" in q else "number")
        return _quote(d,ctx,side,field,idx)
    if (re.search("看|展开|打开|核对|追踪|追到|沿着|连了|接到|到哪|什么网|哪些器件|哪几个|切到|换到",q)
            or side and re.search("网络$|所在网$|的网$|哪个网$",q)) and re.search(
            "网络|的网|哪个网|所在网|什么网|同网|哪些器件|哪几个|板内|连接了|接到",q):
        if side:
            return _net(d,ctx,side)
        return d.say("两侧网络独立。请说“展开起点的网”或“展开终点的网”。")
