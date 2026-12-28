"""Small, disclosure-aware projections of complete networks on an explicitly opened design."""
from collections import Counter

from ..kernel import require
from .board import description, model, natural
from .scenes import cards


def _row(board, network, size, focus, degree):
    key=network["net"]
    state=network.get("state","complete")
    title=network["name"]
    result=dict(net=key,name=title,state=state,pads=network["pads"],components=network["components"],
                gap=network.get("reason"),gapLine=network.get("gapLine"),line=network["line"],
                points=[],other=0,folded=0,also=[])
    if state!="complete":
        # An incomplete net does not get an apparently valid path through some
        # of its endpoints. The user can still ask which original record failed.
        return result
    source=next((r for r in board.pin_nets if r["id"]==key),None)
    require(source and source["name"]==title and source["line"]==network["line"]
            and len(source["ends"])==network["pads"]
            and len({e["part"] for e in source["ends"]})==network["components"],
            "network.evidence", key)
    parts=board.source_parts
    by_part={}
    for end in source["ends"]:
        p=parts[end["part"]]
        if not board.include and p["label"].get("connector") and end["part"] not in focus:
            result["folded"]+=1
            continue
        by_part.setdefault(end["part"],[]).append(end)
    def order(k):
        return (k not in focus, -degree[k], natural(parts[k]["ref"]), parts[k]["line"], k)
    ordered=sorted(by_part,key=order)
    # Unfolding must actually expose a connector even on a two-place display.
    # Keep the first requested occurrence and name any other focused device left out.
    if board.include:
        lead=next((k for k in ordered if parts[k]["label"].get("connector")),None)
        if lead is not None and lead not in ordered[:size]:
            ordered.remove(lead)
            ordered.insert(1,lead)
    result["also"]=[parts[k]["ref"] for k in ordered[size:] if k in focus]
    for part in ordered[:size]:
        p=parts[part]
        ends=by_part[part]
        point=min(ends,key=lambda e:(natural(e["number"]),e["line"],e["pad"]))
        result["points"].append(dict(part=part,ref=p["ref"],purpose=description(p) or "器件",
                   model=model(p) or "型号待查",connector=bool(p["label"].get("connector")),
                   pad=point["pad"],number=point["number"],line=point["line"],others=len(ends)-1))
    result["other"]=result["pads"]-len(result["points"])-result["folded"]
    return result


def apply(board, records, mode, total, offset, *, focus=(), prior=0, outside=None):
    """Visible rows only. Summaries always describe the whole selection, never just this page."""
    d=board.d
    size=2 if d.viewport_small or d.simple else 3
    # Show the requested devices and the most connected real occurrences
    # first. Ranking for display cannot reclassify or remove a component.
    degree=Counter(k for net in board.pin_nets for k in {e["part"] for e in net["ends"]})
    rows=[_row(board,r,size,set(focus),degree) for r in records]
    # No clickable ID can be used as a document path, edit or user approval.
    d.view["netChart"]=dict(mode=mode,board=board.data["name"],parent=board.data.get("parent"),
                 rows=rows,total=total,offset=offset,previous=prior,otherNets=outside,
                 partial=True,include=board.include,revision=d.rev)


def proposal(d,offset=0):
    p=d.pending
    if not p or not d.pcb or p.get("job",{}).get("kind") not in ("network","network_undo"):
        return
    result=d.review["result"]
    add=p["job"]["kind"]=="network"
    full=result["added" if add else "removed"]
    width=p["width"] if offset else width_for(d)
    require(0<=offset<len(full),"network.changed",offset)
    rows=full[offset:offset+width]
    p.update(width=width,offset=offset,netCount=len(full))
    d.view=cards(p["title"],p["rows"][:len(full)],note=p["note"],offset=offset,limit=width)
    require([r["net"] for r in rows]==[n["id"] for n in d.view["nodes"][:len(rows)]],
            "network.changed",d.rev)
    apply(d.pcb,rows,"add" if add else "remove",len(full),offset,
          prior=result["previous" if add else "remaining"],
          outside=result["outside"]["nets"] if add else None)


def width_for(d):
    return 2 if d.viewport_small or d.simple else 3
