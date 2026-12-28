"""Intersect explicit connection, object, context and pin qualifiers before using a selection."""
import re

from .. import board_pair
from .board import hit


# Any identifier in an otherwise natural follow-up must be supported in that
# scope. For exact schedule labels with separators, don't split off a prefix.
CODE=re.compile(r"(?<![A-Za-z0-9_.-])(?=[A-Za-z_.-]*[0-9])[A-Za-z][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)*(?![A-Za-z0-9_-])")
PIN=re.compile(r"(?<![A-Za-z0-9_.-])([0-9]{1,10}[A-Za-z]?|[A-Za-z]+[0-9]+)\s*(?:号|的)?\s*(?:引脚|管脚|脚)(?!号)")
CONTEXT=("revision","configuration","condition")


def identifiers(q):
    return {m.casefold() for m in CODE.findall(q)}


def _mentions(text,values):
    return {v for v in values if v and hit(v,text)}


def matching(d,q,rows,*,extras=()):
    """No union of a known connection with an unrelated owner or unknown code."""
    aliases={}
    for b in d.state["bindings"].values():
        for link in b["links"]:
            if link.get("origin")=="schedule" and link.get("role")=="PartUsage":
                aliases.setdefault(link["id"],set()).add(link["externalId"])
    rows_by_id={}
    all_names={v for uid,keys in aliases.items() if uid in d.state["items"]
               for v in (d.state["items"][uid]["name"],*keys)}
    scopes={k:set() for k in CONTEXT}
    labels=set()
    for row in board_pair.catalog(d.state):
        owners=set()
        terminals=set()
        for side in board_pair.SIDES:
            port=d.state["items"][row[side]]
            uid=port["owner"]
            owners.add(d.state["items"][uid]["name"])
            owners.update(aliases.get(uid,()))
            terminals.add(port["name"])
        rows_by_id[row["id"]]=(owners,terminals)
        all_names.update(owners)
        labels.update(terminals)
        for k in scopes:
            scopes[k].add(row["scope"][k])
    named=_mentions(q,all_names)
    ports=_mentions(q,labels)
    contexts={k:_mentions(q,names) for k,names in scopes.items()}
    codes=identifiers(q)
    matches=[]
    for r in rows:
        owners,terminals=rows_by_id[r["id"]]
        if not named<=owners or not ports<=terminals:
            continue
        if any(keys and keys!={r["scope"][k]} for k,keys in contexts.items()):
            continue
        values=[r["key"],*owners,*terminals,*r["scope"].values(),*extras]
        allowed={m for v in values if v and hit(v,q) for m in identifiers(v)}
        if codes<=allowed:
            matches.append(r)
    return matches,named


def current(d,q,result,side=None):
    """A current result can only answer questions about the same named end(s)."""
    choice=result["connection"]
    ends=result["ends"]
    def labels(e):
        return (e["name"],e["port"],e["deviceCode"],e["reference"]["ref"],
                e["reference"]["pin_number"],(e.get("network") or {}).get("name"))
    possible=[ends[side]] if side else list(ends.values())
    extras=[v for e in possible for v in labels(e)]
    matches,_=matching(d,q,[choice],extras=extras)
    if not matches:
        return False
    if side:
        for which,e in ends.items():
            if side!=which and any(v not in extras and hit(v,q) for v in labels(e) if v):
                return False
    pins=set(PIN.findall(q))-{e["reference"]["ref"] for e in possible}
    return not pins or len(pins)==1 and pins<={e["reference"]["pin_number"] for e in possible}
