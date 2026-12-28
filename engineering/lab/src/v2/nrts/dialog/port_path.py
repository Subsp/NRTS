"""Read-only navigation from a declared port into one verified layout occurrence."""
import re

from .. import correspondence,refresh
from ..kernel import require
from . import formal,placements


# Ask for an actual descent. Asking what the existing citation itself says
# (e.g. "对应哪件版图器件") still inspects only that citation.
DOWN=r"下钻(?:到|至)?|追(?:查|踪|溯)?(?:到|至)|跳到|直达|深入到|展开|进入|打开|带我去"
DEST=r"版图(?:上的?|中的?)?(?:设计)?(?:器件|元件|芯片)?|设计器件|板上的器件"
GROUP=r"(?:回到|返回|退回|再看)(?:刚才的|刚刚的|原来的|这组)?(?:正式)?端口(?:核对|清单|分组|列表)"
ORDINAL=re.compile(r"(?:本组|这一组|这组|当前组)?第\s*([一二三四五六七八九十两\d]+)\s*个(?:正式|工程|系统)?端口")
EXTRA=r"(?:"+DOWN+"|"+DEST+r"|从|沿着|沿|继续|这条依据|这处引用|刚才的|本组|工程|正式|那个|此|所指的|对应的|再|直接|一下|这个端口)"


def bind(board,uid,occurrence,via):
    """Keep the journey origin on the board, independent of the active part or net."""
    d=board.d
    require(uid in formal.ports(d) and occurrence in board.source_parts,
            "correspondence.binding","invalid route origin")
    sources=[doc for doc,b in d.state["bindings"].items() for link in b["links"]
             if link.get("origin")=="project" and link["id"]==uid and link["field"][-1:]==["id"]]
    require(len(sources)==1,"correspondence.binding",uid)
    owner=d.book.items[uid]["owner"]
    board.from_port=dict(key=d.key,base=d.rev,source=sources[0],design=dict(board.design),
                         anchor=dict(port=uid,owner=owner,component=occurrence,via=via,
                                     label=d.book.path(uid,2),member=board.design["member"],
                                     terminalMapping="unknown",physicalApplicability="unknown"))
    d.design_port=uid
    verify(board)


def verify(board):
    d=board.d
    route=board.from_port
    require(route and route["key"]==d.key and route["base"]==d.rev and
            route["design"]==board.design and route["anchor"]["component"] in board.source_parts,
            "correspondence.stale","different formal port route")
    refresh.read(d.lib,d.key,d.state,route["source"])


def return_group(d):
    uid=d.view.get("proofPort")
    if d.pcb:
        if not d.pcb.from_port:
            return d.say("这张版图没有从端口清单进入。请指明要核对哪一组正式端口。")
        d.pcb.check()
        uid=d.pcb.from_port["anchor"]["port"]
    elif d.view.get("placementReview") and d.placement:
        rows=d.placement["rows"]
        if len(rows)==1:
            uid=rows[0].get("port")
    frame=formal.collection(d,uid)
    if not frame:
        return d.say("还没有核对过这组端口。告诉我要检查哪个部件的端口映射。")
    while d.history.pop() is not frame:
        pass
    return formal.reopen(d,frame)


def _select(d,q):
    from .turns import number
    orders=list(ORDINAL.finditer(q))
    if orders:
        if len(orders)!=1 or not d.view.get("formalReview"):
            return d.say("请先核对一个部件的端口清单，再指定这一组中的一个端口。")
        i=number(orders[0][1])-1
        if not 0<=i<len(d.view["nodes"]):
            return d.say("这一组没有这个端口。未切换到其他组。")
        rest=ORDINAL.sub("",q)
        if re.sub(EXTRA+"|"+placements.FULL,"",rest):
            return d.say("位置之外还有其他名称。请单独说这一组的第几个端口。")
        return d.view["nodes"][i]["id"]
    if not d.book.find(q,("part","port")):
        named=bool(re.sub(EXTRA+"|"+placements.FULL,"",q))
        if not named and d.view.get("formalProof"):
            return d.view["proofPort"]
        if not named and d.paging and d.paging[0]=="port" and d.focus in formal.ports(d):
            return d.focus
        if not named and d.view.get("formalReview") and len(d.menu)==1:
            return d.menu[0]["id"]
        return d.say("请指明所属部件和端口名，或说当前组第几个端口。未沿用上次的选择。")
    ids=placements._port_ids(d,q,extra=EXTRA)
    if isinstance(ids,dict):
        return ids
    if len(ids)!=1:
        return d.say("请只指定一个端口。没有把多个提及合在一起。")
    return ids[0]


def descend(d,q):
    """A direct citation is sufficient for navigation, not for any assignment.
    A sheet reference requires the same independent proof as manual cross-probing.
    """
    if not (re.search(DOWN,q) and re.search(DEST,q) and
            (re.search("端口|这条依据|这处引用",q) or d.view.get("formalProof"))):
        return
    if re.search(r"别|不要|禁止|取消|不想|不必|不许|不用|修改|新增|删除|创建|建立|写入|连线|绑定",q):
        return d.say("未切换或修改工程。下钻只用于核对版图器件，不能建立端子映射。")
    uid=_select(d,q)
    if isinstance(uid,dict):
        return uid
    require(uid in formal.ports(d),"correspondence.binding",uid)
    placements._reader(d)
    info,=correspondence.inspect_ports(d.w,d.rev,[uid],library=d.lib,key=d.key,
                                       _index=d.placement_citations)["ports"]
    if info["status"]=="one_component" and len(info["occurrences"])==1:
        from .designs import port_read
        return port_read(d,q,[uid])
    request=dict(ids=[uid])
    rows=placements._investigate(d,request)
    ctx=dict(key=d.key,base=d.rev,request=request,rows=rows)
    if not d.view.get("placementChoice"):
        d.remember(force=True)
    if rows[0]["reason"]:
        return placements._show(d,ctx,message=placements.REASONS[rows[0]["reason"]]+
                                "。没有选定版图器件，也未绑定端子。")
    d.placement=ctx
    d.scope=d.book.principal(uid)
    d.focus=uid
    d.paging=d.study=d.last_route=None
    d.steps=[]
    placements._jump(d,ctx,0)
    d.task="B2"
    from .board import model
    part=d.pcb.parts[d.pcb.part]
    return d.say(f"{d.book.path(uid,2)} 经同板实例对照定位到 {d.pcb.data['name']} 的 {part['ref']}。"
                 +"端子映射仍待查。"+("型号 "+model(part)+"。" if model(part) else "型号待核。"))
