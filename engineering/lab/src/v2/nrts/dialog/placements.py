"""Conversation for design occurrence comparisons. No model mutation, mapping or terminal inference."""
import re

from .. import correspondence,placement
from ..kernel import require
from . import analysis,formal
from .scenes import node,scene,cards

TRIGGER=r"实例标识|实例编号|同一(?:个|件|颗)?(?:器件|元件|实例)|原理图.{0,40}(?:版图|电路板|板上)|(?:版图|电路板|板上).{0,40}原理图|跨图对照|图页对照|对照图页|对应的?原理图"
FULL=r"请你|请|帮我|能否|可以|查一下|查一查|查查|查|查看|检查|核对|核实|查证|对照|比较|对比|比对|确认|调查|看看|看|找出|告诉我|显示|打开|列出|解释|怎么|如何|这个|当前|该|这两处|这两个|它们|它|两边|原理图|图页|版图|电路板|板上|这里|里面|上的|对应关系|是否|是不是|同样|相同|不同|同一|跨图|一个|两处|器件|元件|芯片|实例标识|实例编号|实例|匹配|对应|身份|关联|定位|位号|正式|系统|端口|有无|哪些|哪里|哪张|怎样|哪个|什么|同个|情况|结果|有没有|共同|一致|和|到|与|跟|上|中|内|在|的|吗|呢|吧|是|一|个|件|颗|[，、,：:/\s]"
PROOF=r"出处|原文|原件|原行|依据|记录|来源|哪一行|证据"
BACK=r"(?:返回|回到|回去|退回|回看)(?:上一步|上一层|图面|原图|对照|实例对照|跨图对照|对照图|对照结果|之前的图)?"
WHY=r"(?:请|帮我|能否|解释|说说|展开)*(?:为什么|怎么|如何|凭什么|判断依据|核对过程|判定依据|对照依据)(?:能|可以|这么|这样|判断|知道|区分|说|不同|对应|确定|核对|的|它们|是|同一个|器件|呢|吗)*"
REASONS={
    "missing_board":"缺少可确认的板级归属",
    "ambiguous_key":"存在重复或相互矛盾的实例标识",
    "missing_key":"缺少可核实的实例标识",
    "multiple_occurrences":"同一标识出现多次，可能涉及多单元符号或不同布局",
    "no_peer":"同一板下未找到相同实例标识的另一侧记录",
    "designation_mismatch":"两侧的位号缺失或不一致",
    "device_mismatch":"器件库关联缺失或不一致",
    "library_mismatch":"符号、封装或库定义未相互印证",
    "no_reference":"正式端口没有可复核的单一器件提及",
    "source_limit":"存在未读或失效引用",
    "mixed":"引用涉及多处不等价的设计记录",
    "legacy":"旧格式尚无可复验的跨图标识",
}
SIDE={placement.SHEET:"原理图",placement.LAYOUT:"版图"}
LABEL={"key":"实例标识","designation":"位号","device":"器件库引用","libraryPart":"符号或封装",
       "model":"库型号","parent":"归属","schematicParent":"原理图所属板","board":"板级记录","placement":"放置记录"}


def starts(q):
    from . import terminal_paths
    return (terminal_paths.starts(q) or re.search(TRIGGER,q)) and not re.search(r"不要|别查|禁止|取消|建立|新增|改为|连线|改名|删除|创建|写入|导入|生成|绑定|合并",q)


def _reader(d):
    if d.placement_reader is None:
        d.placement_reader=placement.Reader(d.lib,d.key)
    if d.placement_citations is None:
        d.placement_citations=correspondence.CitationIndex()
    return d.placement_reader


def _stop(d,message):
    formal.clear_proof(d)
    d.menu=[]
    if d.pcb:
        d.pcb.part=d.pcb.net_id=d.pcb.pending=d.pcb.from_placement=None
        d.pcb.selected=[]
    d.paging=d.placement=None
    d.view=cards("请明确对照对象",[],note="没有沿用上次的依据。")
    return d.say(message)


def _port_ids(d,q,*,extra=""):
    matches=d.book.find(q,("part","port"))
    residual=q
    for a,b,_ in reversed(matches):
        residual=residual[:a]+" "+residual[b:]
    if re.sub(extra+"|"+FULL if extra else FULL,"",residual):
        return _stop(d,"没有识别全部对象。请说所属部件和正式端口名。")
    valid=formal.ports(d)
    owners={i for a,b,options in matches for i in options if i in d.book.parts}
    owners.update(d.book.items[i]["owner"] for a,b,options in matches for i in options if i in valid
                  and q[a:b].casefold()==d.book.items[i]["path"].casefold())
    if len(owners)>1:
        return _stop(d,"请先指定一块板。跨板同名器件需分别查证。")
    scope=next(iter(owners)) if owners else formal.scope(d)
    rows=[]
    for a,b,options in matches:
        ports=[p for p in options if p in valid]
        if not ports:
            continue
        if scope and scope!=d.book.home:
            ports=[p for p in ports if d.book.items[p]["owner"]==scope]
        if not ports:
            return _stop(d,"指定部件下没有这个正式端口。请核对归属。")
        if len(ports)>1:
            if not d.view.get("placementChoice"):
                d.remember(force=True)
            formal.clear_proof(d)
            d.placement=None
            d.choice=(q,a,b,ports)
            d.task="J4"
            d.view=cards("先区分同名端口",[node(k,d.book.path(k,3),"所属部件待选",kind="port") for k in ports],limit=d.limit)
            d.view["placementChoice"]=True
            return d.say(f"有 {len(ports)} 个同名端口。请说所属部件。")
        rows.append(ports[0])
    if (not rows and not matches and d.placement and d.view.get("placementReview")
            and not d.placement["request"].get("design")):
        rows=d.placement["request"]["ids"]
    if not rows and not matches and d.design_port in valid:
        rows=[d.design_port]
    if not rows and not matches and d.view.get("formalReview") and len(d.menu)<=2:
        rows=[n["id"] for n in d.menu if n["id"] in valid]
    if not 1<=len(set(rows))<=2 or len({d.book.principal(i) for i in rows})!=1:
        return _stop(d,"请指定同一部件下的一至两个端口，例如“对照这块板上 U1 的原理图和版图”。")
    return list(dict.fromkeys(rows))


def _board_ids(d,q):
    from .board import hit
    board=d.pcb
    board.check()
    remaining=q
    ids=[]
    for ref,options in sorted(board.refs.items(),key=lambda pair:-len(pair[0])):
        if not hit(ref,remaining):
            continue
        if len(options)!=1:
            return _stop(d,"相同位号有多件器件。请先在版图按原行区分，再核对当前器件的实例标识。")
        uid=next(iter(options))
        ids.append((q.casefold().find(ref.casefold()),uid))
        remaining=re.sub(r"(?<![a-zA-Z0-9_])"+re.escape(ref)+r"(?![a-zA-Z0-9_])"," ",remaining,flags=re.I)
    if re.sub(FULL,"",remaining):
        return _stop(d,"本图未能完整定位所问位号。没有用上一次选中的器件代替。")
    if not ids and board.part in board.parts:
        ids=[(0,board.part)]
    if not 1<=len(ids)<=2:
        return _stop(d,"请先指定这张版图的一到两个位号。")
    return [uid for _,uid in sorted(ids)]


def _investigate(d,request):
    reader=_reader(d)
    ids=request["ids"]
    results=[]
    if request.get("design"):
        design=request["design"]
        for uid in ids:
            if d.state["bindings"][design["doc"]]["ext"]!=".epro2":
                results.append(dict(title=d.pcb.parts[uid]["ref"],reason="legacy"))
                continue
            row=reader.inspect(d.w,d.rev,design["doc"],design["sha"],design["member"],uid)
            results.append(dict(row,title=row["selected"]["ref"] or "无位号器件"))
        return results

    return placement.inspect_references(reader,d.w,d.rev,d.state["bindings"],d.book,ids,citations=d.placement_citations)


def verify(d,ctx):
    require(ctx and ctx["base"]==d.rev and ctx["key"]==d.key,"source.stale","old comparison")
    require(_investigate(d,ctx["request"])==ctx["rows"],"source.stale","changed comparison")
    if ctx.get("terminal"):
        from . import terminal_paths
        terminal_paths.verify(d,ctx)


def _layout(row):
    return next((r for r in (row.get("selected"),row.get("peer")) if r and r["kind"]==placement.LAYOUT),None)


def _compare(rows):
    if any(row["reason"] for row in rows):
        return "unresolved"
    if len(rows)==1:
        return "single"
    a,b=rows
    if (a["doc"],a["sha"],a["selected"]["board"])!=(b["doc"],b["sha"],b["selected"]["board"]):
        return "separate"
    if _layout(a)["id"]==_layout(b)["id"]:
        return "same"
    return "distinct"


def _entry(d,row):
    a=row.get("selected",{})
    name=a.get("ref") or row["title"]
    board=a.get("chain",[{}])[-1].get("name") if a.get("board") else None
    sides=[]
    for part in [x for x in (row.get("selected"),row.get("peer")) if x]:
        parent=part["chain"]
        sides.append(dict(id=part["id"],kind=part["kind"],label=SIDE[part["kind"]],member=part["member"],
                          name=part["memberName"] or "未命名",ref=part["ref"],instance=part["placementKey"],
                          line=part["proofs"].get("key",part["proofs"]["placement"])["line"],
                          hasKey="key" in part["proofs"],owner=parent[1]["name"] if len(parent)>1 else None))
    sides.sort(key=lambda r:r["kind"]!=placement.SHEET)
    return dict(name=name,subject=row["title"],port=row.get("port"),model=(row.get("library") or {}).get("model"),
                board=board,scope=a.get("board"),instance=a.get("placementKey"),sides=sides,
                document=d.source_name(row["doc"]) if row.get("doc") else None,hash=row.get("sha"),
                status=row.get("alignment","unverified"),reason=REASONS.get(row.get("reason")),counts=row.get("counts"))


def _scope(d,ctx):
    # Retain only the unique, explicitly resolved formal owner within this comparison.
    if not ctx["request"].get("design"):
        owners={d.book.items[row["port"]]["owner"] for row in ctx["rows"]}
        if len(owners)==1:
            d.view["reviewOwner"]=next(iter(owners))


def _show(d,ctx,*,message=None):
    if ctx.get("terminal"):
        from . import terminal_paths
        return terminal_paths.present(d,ctx,message)
    rows=ctx["rows"]
    kind=_compare(rows)
    entries=[_entry(d,row) for row in rows]
    labels={"single":"两侧记录相符","same":"指向同一版图器件","distinct":"不同设计实例",
            "separate":"跨板或跨快照","unresolved":"对照未完成"}
    if kind=="single":
        item=entries[0]
        text=f"{item['name']} 的图页和版图具有相同的板级归属及实例标识 {item['instance']}。"
    elif kind=="same":
        text="两处都能查到同一版图器件。这不能证明两个系统端口相同。"
    elif kind=="distinct":
        text="两处是同一板下的不同设计实例，标识分别为 "+ " 和 ".join(e["instance"] for e in entries)+"。"
    elif kind=="separate":
        text="两项不属于同一板或同一文件快照，不能用同名位号或标识合并。"
    elif len(rows)==1:
        text=entries[0]["reason"]+"。"
    else:
        text="有未核实项，不能判断两处是否对应同一器件。"
    text+="未建立端子映射，也未判定实物连接。"
    formal.clear_proof(d)
    d.placement=ctx
    d.paging=None
    d.menu=[]
    d.task="A3"
    d.view=scene("图页与版图对照",kind="list",note="只读 · 未映射系统端子或实物")
    _scope(d,ctx)
    d.view["placementReview"]=dict(mode="compare",status=kind,label=labels[kind],entries=entries)
    if len(rows)>1:
        options=["只看第一项","只看第二项"]
    else:
        options=[s["label"]+"标识原行" for s in entries[0]["sides"] if s["hasKey"]]
        if not rows[0]["reason"] and not ctx["request"].get("design"):
            options.append("进入对应版图")
        if not options:
            options=["返回"]
    d.view["choices"]=[dict(title=x,say=x) for x in options]
    return d.say(message or text)


FIELDS={
    "实例标识|实例编号|标识":"key","位号":"designation","符号":"symbol","封装":"footprint",
    "器件库(?:引用)?|库引用":"device","所属板":"owner","板级记录":"board",
    "归属":"parent","放置":"placement","(?:库)?型号":"model"
}


def _select(d,q,ctx):
    from .board import hit
    rows=ctx["rows"]
    hits=[]
    residue=q
    for i,row in enumerate(rows):
        ref=(row.get("selected") or {}).get("ref")
        if ref and hit(ref,q):
            hits.append(i)
            residue=re.sub(re.escape(ref)," ",residue,flags=re.I)
    if m:=re.search(r"第\s*([一二12])\s*(?:项|处|个|件)",q):
        hits.append(0 if m[1] in "1一" else 1)
        residue=residue.replace(m[0]," ")
    residue=re.sub("|".join(FIELDS)," ",residue)
    residue=re.sub(PROOF+r"|这条|查看|位置|图纸|进入|跳到|前往|只看|展开|转到|确认过|接着|那一处|呢|是|为什么","",residue)
    if re.sub(FULL,"",residue):
        return None
    if not hits and len(rows)==1:
        return 0
    return hits[0] if hits and len(set(hits))==1 and hits[0]<len(rows) else None


def _quote(d,ctx,i,q):
    row=ctx["rows"][i]
    if not row.get("selected"):
        return _show(d,ctx,message="这一项没有可核实的器件记录，未引用另一项的原行。")
    sides=[side for side,pattern in ((placement.SHEET,"原理图|图页"),(placement.LAYOUT,"版图|板上")) if re.search(pattern,q)]
    fields=[field for pattern,field in FIELDS.items() if re.search(pattern,q)]
    if len(fields)!=1:
        return _show(d,ctx,message="请一次指定一个字段，例如“原理图位号原文”或“版图标识原行”。")
    field=fields[0]
    if field=="model":
        if sides:
            return _show(d,ctx,message="本次的型号来自器件库。可以问“库型号原行”，未将它当作图上标注。")
        action=("library","model")
        available=row["library"] and row["library"].get("model")
    elif len(sides)==1:
        side="selected" if row["selected"]["kind"]==sides[0] else "peer"
        if field in ("symbol","footprint"):
            if (sides[0]==placement.SHEET)!=(field=="symbol"):
                return _show(d,ctx,message="请分别核对原理图符号或版图封装，未用另一侧的记录代替。")
            field="libraryPart"
        elif field=="owner":
            field="schematicParent" if sides[0]==placement.SHEET else "parent"
        focus=row[side]
        action=side,field
        available=focus and (field in focus["proofs"] or focus.get("board") and field in ("parent","schematicParent","board"))
    else:
        return _show(d,ctx,message="请指定原理图或版图的标识原行。也可查库型号原行。")
    if not available:
        return _show(d,ctx,message="缺少对应的核验记录。没有用另一侧或上一次的原文代替。")
    a=row["selected"]
    proof=_reader(d).quote(d.w,d.rev,row["doc"],row["sha"],a["member"],a["id"],*action)
    return show_proof(d,ctx,i,action,proof,query=q)


def show_proof(d,ctx,i,action,proof,*,query="",offset=None):
    """Render a kernel-located row. No model-supplied source text or path."""
    row=ctx["rows"][i]
    a=row["selected"]
    require((proof["doc"],proof["sha"],proof["revision"],proof["side"],proof["field"])==
            (row["doc"],row["sha"],d.rev,*action),"source.stale","placement record")
    d.placement=ctx
    d.original=proof["text"]
    label=SIDE.get(proof["scope"],"器件库")
    d.original_title=f"{a['ref'] or '器件'} · {label} · 第 {proof['line']} 行"
    d.original_note=f"{LABEL[action[1]]} · {proof['sha'][:12]}"
    token=row[action[0]].get("placementKey") if action[1]=="key" else None
    pos=d.original.find(token) if token else -1
    start=min(max(0,pos-70),max(0,len(d.original)-185))
    if offset is not None:
        require(type(offset) is int and 0<=offset<len(d.original),"agent.offset","placement page")
        start=offset
    return _raw(d,ctx,dict(index=i,query=query,line=proof["line"],label=label,field=action[1],instance=token,
                            archive=proof["archive"],sha=proof["sha"]),start)


def _raw(d,ctx,receipt,offset):
    if offset<0 and d.original_pos>0:
        offset=0
    if not 0<=offset<len(d.original):
        return d.say("这条原文已到头。可以返回对照结果。")
    analysis.raw_page(d,offset)
    _scope(d,ctx)
    d.view["placementReview"]=dict(mode="quote",receipt=receipt,offset=offset,
                                   label=receipt.get("originalLabel") or LABEL[receipt["field"]])
    commands=["返回引脚" if receipt.get("terminal") else "返回对照"]
    if offset+185<len(d.original):
        commands.append("下一页原文")
    if offset:
        commands.append("上一页原文")
    d.view["choices"]=[dict(title=x,say=x) for x in commands]
    return d.say(f"已重读{receipt.get('originalLabel') or receipt['label']}第 {receipt['line']} 行。"+
                 ("可接着看下一页。" if offset+185<len(d.original) else "前面还有原文。" if offset else ""))


def _jump(d,ctx,i):
    from .board import Board
    row=ctx["rows"][i]
    layout=_layout(row)
    if row["reason"] or not layout:
        return _show(d,ctx,message="不能唯一确定对应的版图记录，未选择器件。")
    design=dict(doc=row["doc"],sha=row["sha"],member=layout["member"])
    if ctx["request"].get("design"):
        board=d.pcb
        require(board.design==design,"source.stale","different board")
    else:
        board=Board(d,design)
        d.pcb=board
    require(layout["id"] in board.parts,"view.entity","missing layout occurrence")
    board.from_placement=ctx
    if row.get("port"):
        from .port_path import bind
        bind(board,row["port"],layout["id"],"实例对照")
    return board.component(layout["id"])


def _subgroup(d,ctx,i):
    args=ctx["request"]
    one=dict(ctx,request=dict(args,ids=[args["ids"][i]]),rows=[ctx["rows"][i]],parent=ctx)
    return _show(d,one)


def turn(d,q):
    if not d.lib or d.pending or d.waiting or d.scan:
        return
    review=d.view.get("placementReview")
    from . import terminal_paths
    if action:=terminal_paths.turn(d,q,review):
        return action
    if not review and d.pcb and d.pcb.history and re.fullmatch(r"(?:回到|返回|回看)(?:刚才的)?引脚(?:对照|列表|路径|表)?",q):
        if restored:=d.pcb.return_to_pins():
            return restored
    if not review and d.pcb and getattr(d.pcb,"from_placement",None) and re.fullmatch(
            r"(?:回到|返回|回看)(?:刚才的)?(?:(?:实例|跨图|图页)?对照(?:结果|图)?|引脚(?:对照|列表|路径|表)?)",q):
        ctx=d.pcb.from_placement
        if "引脚" in q and not ctx.get("terminal"):
            return d.say("当前没有已核实的引脚路径。可先核对原理图引脚。")
        verify(d,ctx)
        if not ctx["request"].get("design"):
            d.pcb=None
        return _show(d,ctx)
    if review:
        ctx=d.placement
        if re.fullmatch(BACK,q):
            if review["mode"]=="quote":
                verify(d,ctx)
                return _show(d,ctx)
            if ctx.get("parent"):
                verify(d,ctx["parent"])
                return _show(d,ctx["parent"])
            return d.pcb.back() if d.pcb else d.back()
        if review["mode"]=="quote" and re.fullmatch(r"(?:查看|看)?[上下]一页(?:原文)?",q):
            verify(d,ctx)
            return _raw(d,ctx,review["receipt"],review["offset"]+(185 if "下" in q else -185))
        if re.fullmatch(WHY,q):
            verify(d,ctx)
            return _show(d,ctx,message="先核对同一文件和板级归属，再比对原生实例标识、位号、器件库、符号与封装。缺少或重复时保留待查。")
        if re.fullmatch(r"(?:那|这|所以|是|能|这就|可以|说明|能否|是否|已经|就|证明|两个|它们|建立|确定|确认|了|的|有|吗|相同|同一|映射|实物|连接|端子|端口|接线|连通)+",q) and re.search("映射|实物|端子|端口|接线|连通",q):
            verify(d,ctx)
            return _show(d,ctx,message="没有写入。实例对照无法证明具体端子、端口映射或实际接线，还需要接口定义或装配记录。")
        if re.search(PROOF,q) and not re.search(r"扫描|资料目录|工程文件|端口|手册",q):
            verify(d,ctx)
            i=_select(d,q,ctx)
            if i is None:
                return _show(d,ctx,message="请明确本组的一项和要核对的原行。没有沿用旧引用。")
            return _quote(d,ctx,i,q)
        if re.search(r"(?:进入|打开|跳到|转到|前往).*(?:对应|这件|这个|核对过)?.*版图",q) and "原理图" not in q:
            verify(d,ctx)
            i=_select(d,q,ctx)
            return (_jump(d,ctx,i) if i is not None else _show(d,ctx,message="请先选择一项，例如“进入第一项的版图”。"))
        if re.match("只看|看|查看|展开|第",q) and not re.search("原理图|版图|映射|拓扑|端口|参数",q):
            i=_select(d,q,ctx)
            if i is not None:
                verify(d,ctx)
                return _subgroup(d,ctx,i) if len(ctx["rows"])>1 else _show(d,ctx)
    if not starts(q):
        return
    if d.pcb:
        ids=_board_ids(d,q)
        if isinstance(ids,dict):
            return ids
        request=dict(design=d.pcb.design,ids=ids)
    else:
        ids=_port_ids(d,q)
        if isinstance(ids,dict):
            return ids
        request=dict(ids=ids)
    results=_investigate(d,request)
    if not review and not d.view.get("placementChoice"):
        if d.pcb:
            d.pcb.remember()
        else:
            d.remember(force=True)
    return _show(d,dict(base=d.rev,key=d.key,request=request,rows=results))
