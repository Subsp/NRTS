"""Language-only selection and disclosure of a single cross-board design path."""
import re
from .. import board_route
from . import board_review,previews
from .scenes import scene
from .placements import _reader

REQUEST=r"(?:跨板|板间|跨层).*?(?:追踪|查到|看到|查证|追到|到|至|路径|通路)|从.+?(?:经|通过|沿着?).*?配接.*?(?:至|到)"
ROUTE=re.compile(r"^[请帮我麻烦想查看核对沿着追踪跨板一下跟溯显示\s]{0,24}从(.+?)"
                 r"(?:(?:经由?|通过|沿着?|跨过|走|板间配接|跨板配接)\s*(?:板间|跨板|跨层)?"
                 r"(?:接口|配接|连接|接线)?\s*(?P<wire>[A-Za-z][A-Za-z_0-9.-]{0,46}[0-9])?\s*)?"
                 r"(?:板间|跨板|跨层)?(?:配接|连接|接口)?"
                 r"(?:一路)?(?:追踪|连接|查|走|追|查证|看|跟踪)?(?:到|至)(.+?)(?:的)?(?:跨板|板间|跨层)?(?:通路|路径|怎么走|怎么连)?[。？?]?$")
GAPS={"peer_ambiguous":"本板有多个匹配器件","peer_missing":"本板无法定位指定器件",
      "peer_is_connector":"指定的是接口器件本身","peer_not_on_net":"指定器件没有经核对的同网记录",
      "peer_contact_limit":"指定器件在此网络上的焊盘超出单次核对范围","local_gap":"板内端点不完整"}


def asked(q):
    return bool("从" in q and re.search(REQUEST,q))


def _parse(label,aliases):
    value=label.strip()
    if value in aliases:
        return [(uid,"") for uid in aliases[value]]
    candidates=[]
    for key,ids in aliases.items():
        if value.startswith(key):
            if m:=re.fullmatch(r"(?:上的器件|上的|内的|的|上|/|／|\s+)\s*(.+)",value[len(key):]):
                candidates.extend((uid,m[1].strip()) for uid in ids)
    return candidates


def _matches(state,choices,start,finish,wire):
    names={}
    for b in state["bindings"].values():
        for link in b["links"]:
            if (link.get("origin")=="schedule" and link.get("role")=="PartUsage"
                    and link["id"] in state["items"]):
                k=link["id"]
                for name in (state["items"][k]["name"],link["externalId"]):
                    names.setdefault(name,set()).add(k)
    options=[]
    for row in choices:
        if wire and row["key"]!=wire:
            continue
        a,b=[set(board_route.lineage(state,row,s)) for s in ("left","right")]
        for source,local in _parse(start,names):
            for target,remote in _parse(finish,names):
                if ((source in a-b and target in b-a) or (source in b-a and target in a-b)):
                    options.append((row,dict(source=source,target=target,source_device=local,target_device=remote)))
    return options


def start(d,q):
    from .board_pairs import _choices,_clear,_context,_list
    m=ROUTE.fullmatch(q) if len(q)<=320 else None
    matches=_matches(d.state,_choices(d),m[1],m[3],m["wire"]) if m else []
    _clear(d)
    if len(matches)!=1:
        multiple=len(matches)>1
        note="多条配接或同名部件，未代选。" if multiple else "没有唯一对应这两个模块的配接声明。"
        d.view=scene("停在板边界",note=note+"相同网名不能跨板。")
        if multiple:
            if len({row["id"] for row,_ in matches})!=len(matches):
                return d.say(note+"同一条连接对应多个解释。请分别说出两端的设备编码。")
            options=[dict(row,pathRequest=route) for row,route in matches]
            ctx=dict(_context(d),options=options,offset=0,size=1 if d.simple else 2 if d.viewport_small else 3)
            return _list(d,ctx,note+"请说本组第几条或唯一的连接编号。会保留刚才指定的起点、终点和器件。")
        return d.say(note+"请说明两端的模块名和配接编号。没有按同名器件、网络或其他关系跨板。")
    picked,route=matches[0]
    return previews.start(d,dict(kind="board_pair",base=d.rev,connection=picked["id"],group=picked["group"],route=route))


def run(reader,w,job,**kwargs):
    if job.get("route"):
        return board_route.inspect(reader,w,job["base"],job["connection"],**job["route"],**kwargs)
    from ..board_pair import inspect
    return inspect(reader,w,job["base"],job["connection"],**kwargs)


def order(ctx):
    return ctx["route"]["order"] if ctx.get("route") else ("left","right")


def side_name(ctx,side):
    return "起点" if side==order(ctx)[0] else "终点"


def decorate(ctx,data):
    path=ctx["route"]
    data.sort(key=lambda e:order(ctx).index(e["side"]))
    for e in data:
        side=e["side"]
        leg=path["legs"][side]
        e["label"]=side_name(ctx,side)
        e["path"]=[m["name"] for m in leg["modules"]]
        e["peer"]=leg["peer"]
        e["peerPins"]=list(dict.fromkeys(row["number"] for row in leg["contacts"]))
        e["hold"]=GAPS.get(leg["reason"],"")
        e["canTrace"]=e["canTrace"] and leg["qualified"]
    return path["status"]=="documented_path"


def summary(ctx,data):
    if ctx["route"]["status"]!="documented_path":
        reasons=[e["label"]+(e["hold"] or e["reason"]) for e in data if e["hold"] or e["reason"]]
        return "停在板边界。"+("。".join(reasons) or "两个端点的板实例未独立核实")+"。两侧网络各自独立。"
    title=ctx["result"]["connection"]["key"]
    left,right=[e["path"][0] for e in data]
    return f"已按 {title} 从{left}追到{right}。两侧板内网各自独立，实物导通和方向待核。可继续看起点模块原行或展开终点网络。"


def follow(d,q,ctx):
    from .board_pairs import restore,_page,_cells
    from .turns import number
    if not ctx.get("route"):
        return
    if re.fullmatch(r"(?:回到|返回|退回|看)(?:整条|这条|原来的)?(?:跨板|跨层|板间)(?:通路|追踪|路径)",q):
        return restore(d,dict(ctx,focus=None))
    if re.fullmatch(r"(?:这条|这两侧|两端|两个板|两块板|两边|这里)?(?:的)?(?:路径|通路|连接|网络|信号)?"
                    r"(?:怎么走|怎么连|怎么接|经过哪些器件|从哪到哪|经过哪些网络)(?:的|呢|吗)?[？?]?",q):
        if not ctx["route"]["crossing"]:
            return restore(d,dict(ctx,focus=None))
        def short(side):
            end=ctx["result"]["ends"][side]
            leg=ctx["route"]["legs"][side]
            peer=leg["peer"]
            return end["name"]+"内 "+(peer["ref"]+" 与 " if peer else "")+end["reference"]["ref"]+" 同属 "+end["network"]["name"]
        start,finish=order(ctx)
        line=ctx["result"]["connection"]["key"]
        note=short(start)+"。经 "+line+" 的设计配接，"+short(finish)+"。两侧网络独立，实物导通和方向待核。"
        return restore(d,dict(ctx,focus=None),note)
    if re.fullmatch(r"(?:为何|为什么|哪里|哪一侧)(?:停在板边界|跨不过去|没连上|有缺口|停了|断了)",q):
        return restore(d,dict(ctx,focus=None))
    m=re.fullmatch(r"(?:查看|展开|查|看|核对|复查|打开|复读|给出)?(起点|终点)(?:的)?(模块|板卡|设备|器件|芯片)"
                   r"(?:的)?(?:第([零一二三四五六七八九十两\d]+)(?:处|条|份|个))?(?:焊盘)?(?:原件|原行|原文|依据|来源|证据)",q)
    if not m:
        return
    side=order(ctx)[m[1]=="终点"]
    leg=ctx["route"]["legs"][side]
    module=m[2] in ("模块","板卡","设备")
    if module:
        field="module"
        idx=0 if m[2]=="模块" else len(leg["modules"])-1
        count=len(leg["modules"][idx]["citations"])
    else:
        field="peer_pad"
        count=len(leg["contacts"])
    if not count:
        return d.say("这一侧没有可核对的这类原行。未借用其他位置。")
    if count>1 and not m[3]:
        return d.say(f"这里有 {count} 条记录。请指定第几条。")
    i=number(m[3])-1 if m[3] else 0
    if not 0<=i<count:
        return d.say("没有这一条，未改用其他位置。")
    raw=board_route.quote(_reader(d),d.w,ctx["result"],ctx["route"],side,field,
                          index=idx if module else i,occurrence=i if module else 0)
    board_review.clear(d)
    d.pcb=None
    d.board_pair=dict(ctx,focus=None,proofChoice=None,cells=_cells(raw))
    loc=raw.get("locator",{})
    line=loc.get("row") or raw.get("line") or loc.get("line")
    d.original_title=m[1]+m[2]+(f" · 第 {line} 行" if line else "")
    d.original=raw["text"]
    d.original_note=d.source_name(raw["doc"])+" · "+raw["sha"][:12]
    return _page(d,dict(mode="quote",side=side,field=field,index=i,line=line,doc=raw["doc"],
                 size=(4 if d.viewport_small or d.simple else 5) if d.board_pair["cells"] else 185,
                 locator=loc,sha=raw["sha"],archive=raw.get("archive")),0)
