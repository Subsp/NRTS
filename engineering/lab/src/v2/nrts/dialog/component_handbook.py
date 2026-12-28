"""Scope handbook questions to a visible occurrence or one explicit placement on this board."""
import re

from .. import manual_query
from ..kernel import require
from . import workers


def _current(d):
    view=d.view
    scene=view.get("designReview",{})
    if scene.get("mode")=="component" and len(scene["parts"])==1:
        return scene["parts"][0]["id"]
    if view.get("designProof"):
        return (view["designProof"].get("part") or {}).get("id")
    if view.get("manualReview") and d.handbook:
        direct=d.handbook["request"].get("identity") or {}
        return direct.get("layout",{}).get("component")


def submit(d,q):
    from .handbook import _clear
    board=d.pcb
    uid=(d.view.get("selection") or {}).get("id")
    scoped=bool(re.search(manual_query.SCOPE,q))
    explicit=re.search(manual_query.EXPLICIT,q,re.I)
    independent=re.search(manual_query.REFERENCE,q)
    if re.search(manual_query.BLOCK,q):
        return _clear(d,"已停止查手册。没有继续补读或写入。")
    if board and re.fullmatch(manual_query.NARROW,q):
        scoped=True
    if not (independent or scoped or explicit) and re.match(r"(请|帮我)?(只|再|改|换|那|继续)",q):
        return _clear(d,"没有可继续筛选的手册结果。请指定器件或型号重新查手册。")
    if not board:
        return workers.submit(d,q,uid if uid in d.state["items"] else None)
    matches=[] if independent or manual_query._named(q,manual_query.RAW_LABELS["model"]) else [
        k for k,v in board.source_parts.items() if manual_query.placement_name(q,v["ref"])]
    if not (scoped or matches):
        return workers.submit(d,q,uid if uid in d.state["items"] else None)
    board.check()
    if len(matches)>1:
        return _clear(d,"这个范围内有多个器件。请先按版图位置或完整型号打开其中一个，再说“查这个器件的手册”。")
    part=_current(d) if scoped else matches[0]
    if not part or matches and part!=matches[0]:
        return _clear(d,"没有唯一选中所问的版图器件。请先打开具体器件，再查手册。")
    if part not in board.parts or part not in board.bound or part not in board.model_ids:
        return _clear(d,"当前器件没有经过核对的物料表身份。可按厂商和型号独立查手册，不能据此认定适用。")
    return workers.submit(d,q,board.model_ids[part],reset=True)


def restore(d,direct):
    board=d.pcb
    origin=direct["layout"]
    part=origin["component"]
    require(board and board.design["doc"]==origin["doc"] and board.design["sha"]==origin["sha256"]
            and board.design["member"]==origin["member"] and part in board.parts
            and board.model_ids.get(part)==direct["part"] and part in board.bound,"manual.stale","layout")
    board.check()
    d.handbook=None
    if board.mode=="component" and board.part==part:
        return board.component(part,board.offset)
    return board.component(part)
