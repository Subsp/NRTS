"""Display checked graphs while the model prepares its answer.

Never hand a local frame to the provider, infer a command from text or move a
session's cursor on a partial result. Feedback is not an approval or citation.
"""
from dataclasses import dataclass
import json

from ..kernel import packed,require


@dataclass(frozen=True)
class Drawing:
    receipt: int
    scene: str
    simple: bool
    zoom: int


def prepare(ledger,name,view,number):
    p=ledger.project
    if (name not in ("navigate","show_model","focus_design") or p.pending_info or p.resuming
            or p.review_team or getattr(ledger,"assignment",None)
            or any(v.proposal for v in ledger.presentations.values())):
        return
    if view.kind=="atlas":
        from .navigation import signature
        from ..atlas import explore
        cursor=view.args["cursor"]
        scene=explore.projection(p.graph(cursor.simple),cursor.focus)
        require(scene.get("view")=="generic" and signature(scene)==view.args["signature"],
                "agent.display","viewport changed")
        simple,zoom=cursor.simple,cursor.zoom
    elif view.kind=="board_projection":
        from .projections import fingerprint
        matches=[b for b in p.cached_boards.values() if b.design==view.args["design"]]
        if len(matches)!=1:
            return
        scene=matches[0].d.view
        require(fingerprint(scene)==view.args["signature"],"agent.display","board changed")
        simple,zoom=p.simple,view.reading.zoom if view.reading else 100
    else:
        return
    p.verify()
    ledger.check()
    return Drawing(number,packed(scene),simple,zoom)


def overlay(d,job,reply):
    """Only the last completed read in this job. Final display still goes through Ledger.finish."""
    ledger=job.ledger
    drawing=ledger.drawing
    if (drawing is None or not reply["busy"] or reply["pending"] or ledger.expired or job.stop.is_set()
            or job.done.is_set() or job.project.scope!=(d.channel,d.rev,d.active_group)
            or job.project.key!=d.key or d.live.job is not job or ledger.active
            or len(ledger.events)!=drawing.receipt or not ledger.events[-1]["ok"]):
        return reply
    return dict(reply,scene=json.loads(drawing.scene),interimGraph=drawing.receipt,
                condensed=drawing.simple,zoomPercent=drawing.zoom,confirmation=None,
                answer="临时图已展开，智能体还在核对。可以说“停止”回到原图。")
