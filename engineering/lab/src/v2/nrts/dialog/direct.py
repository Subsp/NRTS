"""Read-only gestures on the current diagram. Never interpret an object label as a request."""
from dataclasses import replace
import re

from ..atlas import explore
from ..atlas.state import Focus
from ..kernel import Problem, require


def atlas(d, gesture, target):
    desk=d.desk
    z=d.view
    require(desk and desk.f and not desk.proposal and not z.get("comparison")
            and z.get("kind")=="atlas" and z.get("view")==desk.f.view,
            "view.entity","diagram unavailable")
    f,g=desk.f,desk.g
    if desk.c:
        desk.c.check()
    if gesture=="view":
        if target=="返回":
            return desk.back()
        if target in ("查看来源","收起来源"):
            require(z.get("selection") and not z.get("selectionHidden") and not z.get("contactHold"),
                    "view.entity","selection")
            return desk.show(replace(f,source=target=="查看来源",citation=0))
        if f.view=="generic":
            if target=="展开当前部件":
                return atlas(d,"open",f.key)
            if target in ("查看当前部件的端口","只看当前对象的相邻关系"):
                require(f.key in g.nodes or f.key in g.ports,"view.entity","object")
                if target=="查看当前部件的端口":
                    return desk.show(explore.point_key(g,explore.owner(g,f.key),section="ports"))
                return desk.show(explore.point_key(g,f.key,near=True))
            if target in ("工程拓扑","回到上层","上一组","下一组","定位端点一","定位端点二",
                          "上一条资料依据","下一条资料依据"):
                return explore.navigate(desk,target)
        return None
    item=next((x for x in z["selectable"] if x["id"]==target),None)
    require(item and not (z.get("selectionHidden") and target==f.key),"view.entity","not visible")
    if gesture=="pick":
        return desk.select(item)
    if gesture=="open" and f.view=="generic" and target in g.nodes:
        if g.children_of(target):
            return desk.show(Focus("generic",scope=target))
        if g.by_owner[target]:
            return desk.show(explore.point_key(g,target,section="ports"))
    # A terminal or relationship has no lower structural layer. Reopen its
    # exact declaration / citation, also for a leaf without ports.
    return desk.show(replace(f.select(target),source=True))


def board(d,gesture,target):
    from . import designs,board_review
    from .board import Board
    if d.view.get("storedLayouts"):
        require(gesture=="open" and target in d.stored and
                any(n["id"]==target for n in d.view["nodes"]),"view.entity","layout")
        current=Board(d,d.stored[target])
        if current.net_scope:
            current.projection(True)
        d.pcb=current
        return current.home()
    b=d.pcb
    require(b and gesture=="view" and (d.view.get("designReview") or d.view.get("designProof")),
            "view.entity","design")
    if target=="返回":
        if not b.history and b.mode=="home" and len(getattr(d,"stored",{}) or {})>1:
            b.check()
            return designs.stored(d)
        return b.back()
    if target in ("回到版图","显示连接器","隐藏连接器","上一组","下一组","下一页原文","回到接点图"):
        return b.turn(target)
    # Ordinals bind only to the currently displayed, bounded board page.
    if re.fullmatch(r"查看本组第[1-9][0-9]{0,2}(?:个器件(?:的(?:位号原文|型号原文))?|对器件的共同网络|个网络|个端点的(?:网络|原文|器件))",target):
        b.check()
        return board_review.order(b,target)


def navigate(d,gesture,target,revision):
    def refused(message):
        return dict(d.payload(),navigationNotice=message)
    if d.pending or d.paused_preview or d.scan or d.waiting or d.job or d.flow_input or (d.live and d.live.job):
        return refused("请先完成当前调查或预览。没有发送新问题。")
    if revision!=d.rev or d.head()!=d.rev:
        return refused("工程修订已改变，请重新载入。")
    try:
        is_atlas=d.view.get("kind")=="atlas"
        old=d.desk.f if is_atlas and d.desk else None
        reply=(atlas if is_atlas else board)(d,gesture,target)
        if not reply:
            return refused("当前图面没有这项本地操作。")
        if d.live:
            from ..agent.navigation import cursor
            live=d.live
            if old and old!=d.desk.f:
                previous=cursor(old,d.simple)
                if gesture=="view" and target=="返回" and live.plots and getattr(live.plots[-1],"focus",None)==d.desk.f:
                    live.plots.pop()
                elif not live.plots or live.plots[-1]!=previous:
                    live.plots.append(previous)
            live.cursor=cursor(d.desk.f,d.simple) if old and d.desk else None
            live.reading=live.visible_gaps=None
        return dict(d.payload(),answer="")
    except (Problem,OSError) as exc:
        from .host import ERRORS
        return refused(ERRORS.get(getattr(exc,"code",""),"当前对象或资料已变化，请重新核对。"))
