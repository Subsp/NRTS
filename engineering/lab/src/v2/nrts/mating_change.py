"""Explain which exact schedule references a design-file replacement would retire.

The schedule itself is an independent design claim. Do not revoke the official
interface or turn the new document's matching hash into a verified pin path.
"""
from . import assembly, board_pair
from .board_view import _head
from .kernel import Problem,require
from .refresh import read


def _references(w,state,previous,proposed):
    declared={r["id"]:r for r in board_pair.catalog(state)}
    if not declared:
        return [],set()
    indexed={}
    participants=set()
    by_sha={}
    for k,b in state["bindings"].items():
        if b["ext"] in (".epro",".epro2"):
            by_sha.setdefault(b["sha256"],set()).add(k)
    for doc,b in sorted(state["bindings"].items()):
        links=[link for link in b["links"] if link.get("origin")==assembly.ORIGIN
               and link.get("role")=="InterfaceUsage" and link["id"] in declared]
        if not links:
            continue
        records=list(w.source_rows(state["sources"][doc]))
        for link in links:
            entry=declared[link["id"]]
            index=link["index"]
            require(type(index) is int and 0<=index<len(records),"source.locator",doc)
            row=records[index]
            require(row["locator"]==link["locator"] and row["text"]==link["quote"]
                    and row.get("table")=="connection" and not row.get("invalid")
                    and entry["key"]==link["externalId"]==row["fields"]["connection_id"]
                    and entry["group"]==link["group"]==assembly.fingerprint(assembly.context(row)),
                    "source.locator","unbound interface citation")
            if link["domain"] not in ("Electrical","Communication","Data"):
                continue
            fields=row["fields"]
            refs={side:board_pair._ref(fields,prefix) for side,prefix in board_pair.SIDES.items()}
            for side,ref in refs.items():
                if ref["design_sha256"] not in (previous,proposed):
                    continue
                key=(entry["id"],side)
                stage="previous" if ref["design_sha256"]==previous else "proposed"
                port=state["items"][entry[side]]
                owner=state["items"][port["owner"]]
                item=indexed.setdefault(key,dict(connection=entry["id"],code=entry["key"],group=entry["group"],
                        scope=entry["scope"],owner=owner["id"],ownerName=owner["name"],port=port["id"],
                        portName=port["name"],side=side,ref=ref,stage=stage,citations=[]))
                require(item["ref"]==ref,"pair.stale","competing design references")
                item["citations"].append(dict(doc=doc,sha=b["sha256"],index=index,locator=row["locator"]))
                participants.update(link["depends"])
                participants.add(doc)
                for other in refs.values():
                    participants.update(by_sha.get(other["design_sha256"],()))
    return sorted(indexed.values(),key=lambda r:(r["code"],r["group"],r["side"])),participants


def _witnesses(lib,key,state,participants):
    seen={}
    for other in sorted(participants):
        try:
            current=read(lib,key,state,other,current=False)[0]
        except (OSError,Problem):
            # The operator may have replaced a register and a design together.
            # An unavailable dependency is a gap, not permission to read beyond
            # the catalog or to pretend the mapping still holds.
            current=None
        seen[other]=dict(snapshot=state["bindings"][other]["sha256"],observed=current)
    return seen


def preview(lib,key,w,state,doc,proposed):
    if state["bindings"][doc]["ext"] not in (".epro2",".epro"):
        return None
    previous=state["bindings"][doc]["sha256"]
    rows,inputs=_references(w,state,previous,proposed)
    if not rows:
        return None
    # Only the dependency set for the affected references is pinned. Unrelated
    # documents cannot invalidate a review, even if they have similar names.
    witnesses=_witnesses(lib,key,state,inputs-{doc})
    revoked=sum(r["stage"]=="previous" for r in rows)
    summary=dict(total=len(rows),connections=len({r["connection"] for r in rows}),
                 previous=revoked,proposed=len(rows)-revoked,
                 concurrent=sum(r["snapshot"]!=r["observed"] for r in witnesses.values()),
                 changed=[k for k,r in witnesses.items() if r["snapshot"]!=r["observed"]],
                 stamp=assembly.fingerprint([doc,previous,proposed,rows,witnesses]))
    return dict(summary=summary,rows=rows,witnesses=witnesses)


def guard(lib,key,state,data):
    if data:
        require(_witnesses(lib,key,state,data["witnesses"])==data["witnesses"],
                "source.stale","board pair participants changed")


def inspect(lib,key,w,state,base,doc,receipt):
    """Reopen the proposed replacement and reproduce the cited scope before showing details."""
    _head(w,base)
    sha=read(lib,key,state,doc,current=False)[0]
    require(sha==receipt["sha"] and receipt["previous"]==state["bindings"][doc]["sha256"],
            "source.stale",doc)
    data=preview(lib,key,w,state,doc,sha)
    require(data and data["summary"]==receipt.get("matingImpact"),"source.stale",doc)
    require(read(lib,key,state,doc,current=False)[0]==sha,"source.stale",doc)
    _head(w,base)
    return data
