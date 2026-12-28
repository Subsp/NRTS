"""Literal, scope-preserving differences between the last snapshot and one proposed register.

This helps explain a source replacement. It does not narrow the revocation set,
approve an edit or carry an old observation forward to a new file fingerprint.
"""
from collections import Counter, defaultdict

from . import assembly, refresh, register_review, registers, schedule
from .kernel import digest, packed, require
from .store import decode, row_count

FORMATS={".md",".docx",".xlsx",".csv"}
ORDER=("invalid","ambiguous","removed","changed","added","relocated","unchanged")


def _buckets(rows):
    out=defaultdict(list)
    for i,r in enumerate(rows):
        if not r.get("table"):
            continue
        scope=assembly.context(r)
        group=assembly.fingerprint(scope)
        ident=register_review._identity(r)
        # Only complete scopes with a usable key may be paired across files.
        # We still account for each incomplete declaration on its own side.
        match=bool(ident[1] and all(scope.values()) and not r.get("invalid"))
        key=(group,ident)
        out[key].append(dict(index=i,record=r,pairable=match))
    return out


def _literal(r):
    row=r["record"]
    return packed([row["fields"],row.get("invalid")])


def _kind(before,after):
    all_rows=before+after
    if any(r["record"].get("invalid") for r in all_rows):
        return "invalid"
    if not all(r["pairable"] for r in all_rows):
        return "ambiguous"
    if len(before)>1 or len(after)>1:
        # Do not pair duplicates by line number or sort records into invented
        # before/after pairs. A moved or competing set needs separate review.
        if (Counter(_literal(r) for r in before)==Counter(_literal(r) for r in after)
                and len({_literal(r) for r in all_rows})==1):
            return "unchanged" if before==after else "relocated"
        return "ambiguous"
    if not before:
        return "added"
    if not after:
        return "removed"
    if _literal(before[0])!=_literal(after[0]):
        return "changed"
    return "unchanged" if before==after else "relocated"


def compare(old,new):
    require(max(len(old),len(new))<=assembly.MAX_INPUT,"schedule.size","delta")
    a,b=_buckets(old),_buckets(new)
    items=[]
    for group,identity in sorted(a.keys()|b.keys()):
        kind,subject,terminal,term=identity
        before=a.get((group,identity),[])
        after=b.get((group,identity),[])
        status=_kind(before,after)
        source=(before or after)[0]["record"]
        different=[]
        if status=="changed":
            x,y=before[0]["record"]["fields"],after[0]["record"]["fields"]
            different=sorted((k for k in x.keys()|y.keys() if x.get(k)!=y.get(k)),
                             key=lambda k:(k not in ("from_id","to_id","from_port","to_port","model","value"),k))
        items.append(dict(status=status,group=group,scope=assembly.context(source),kind=kind,
                          subject=subject,terminal=terminal,property=term,fields=different,
                          before=before,after=after))
    items.sort(key=lambda r:(ORDER.index(r["status"]),r["kind"],r["subject"],r["terminal"],r["property"],r["group"]))
    return items


def summary(items):
    counts=dict(Counter(c["status"] for c in items))
    return dict(available=True,before=sum(len(c["before"]) for c in items),
                after=sum(len(c["after"]) for c in items),groups=len(items),counts=counts,
                touchedScopes=sorted({c["group"] for c in items if c["status"] not in ("relocated","unchanged")}),
                fingerprint=assembly.fingerprint(items))


def preview(w,state,doc,desc,blocks):
    """Use the exact staged import, not a second parser or caller-provided rows."""
    binding=state["bindings"][doc]
    if binding["ext"] not in FORMATS:
        return
    prev=state["sources"][doc]
    size=max(row_count(prev),row_count(desc))
    if size>assembly.MAX_INPUT:
        return dict(available=False,reason="schedule.size",limit=assembly.MAX_INPUT) if binding.get("schedules") else None
    after=[]
    for key in desc["blocks"]:
        blob=blocks.get(key)
        require(blob and digest(blob)==key,"source.block_integrity",doc)
        after.extend(decode(blob))
    require(len(after)==row_count(desc),"source.block_integrity",doc)
    if not binding.get("schedules") and not any(r.get("table") for r in after):
        return
    before=list(w.source_rows(prev))
    require(len(before)==row_count(prev),"source.block_integrity",doc)
    return summary(compare(before,after))


def reopen(lib,key,w,state,base,doc,result):
    """Load detail from the exact older snapshot and the still-authorized proposed file."""
    from .board_view import _head
    _head(w,base)
    binding=state["bindings"][doc]
    meta=result.get("registerDelta",{})
    require(meta.get("available") and binding["sha256"]==result["previous"],"source.stale",doc)
    sha,data=refresh.read(lib,key,state,doc,current=False)
    require(sha==result["sha"],"source.stale",doc)
    before=list(w.source_rows(state["sources"][doc]))
    after=registers.replay(data,binding["ext"],doc)
    result_rows=compare(before,after)
    require(summary(result_rows)==meta,"schedule.snapshot",doc)
    require(refresh.read(lib,key,state,doc,current=False)[0]==sha,"source.stale",doc)
    _head(w,base)
    return result_rows


def original_dependents(state,doc,item):
    """Trace actual citations. Neither similar text nor a matching name creates dependency."""
    by_index={r["index"]:r["record"] for r in item["before"]}
    direct=set()
    for link in state["bindings"][doc]["links"]:
        if (link.get("origin")!=assembly.ORIGIN or link.get("group")!=item["group"]
                or link.get("index") not in by_index):
            continue
        row=by_index[link["index"]]
        require(link["locator"]==row["locator"] and link["quote"]==row["text"],"source.locator",doc)
        direct.add(link["id"])
    return refresh.impact(state,direct)
