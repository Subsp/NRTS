"""Attach exact native rule references and evaluated values, without interpreting expression text."""
from collections import defaultdict

from . import native
from .kernel import Problem


def key(rule):
    return (rule["file"],rule["line"],rule["column"],rule["kind"],rule["name"])


def inputs(state,revision,verification,files=None):
    """Bound optional explanations. No rule status ever comes from this function."""
    index=defaultdict(list)
    items=state["items"]
    for item in items.values():
        if not item.get("anonymous") and not item.get("projectionOnly"):
            index[item["file"],item["metaclass"],item["name"]].append(item)
    proof=[]
    values=defaultdict(list)
    priority={"violated":0,"undecided":1,"not_applicable":2}
    for rule in sorted(verification["rules"],key=lambda r:priority.get(r["status"],3)):
        if files is not None and rule["file"] not in files:
            continue
        matches=index[rule["file"],rule["kind"],rule["name"]]
        if len(matches)!=1:
            continue
        ref=matches[0]
        attrs=[]
        for uid in ref["references"]:
            attr=items.get(uid)
            if not attr or attr["metaclass"]!="AttributeUsage" or attr.get("anonymous") or attr.get("projectionOnly"):
                continue
            if len(attrs)>=12:
                break
            data=dict(id=uid,path=attr["path"])
            attrs.append(data)
            if data["path"] in values or len(values)<32:
                values[data["path"]].append(data)
        proof.append(dict(rule=list(key(rule)),path=ref["path"],id=ref["id"],inputs=attrs))
        if len(proof)==64:
            break
    if not values:
        return proof
    try:
        result=native.evaluate_snapshot(state,revision,list(values))
    except Problem:
        # A rule may refer to an unbound feature. Keep the real verification status
        # and the reference, but never invent a numeric explanation.
        return proof
    if not result["truncated"]:
        seen=defaultdict(list)
        for line in result["output"].splitlines():
            path,sep,value=line.partition(" = ")
            if sep and path in values and value and len(value)<=120:
                seen[path].append(value)
        for path,outputs in seen.items():
            if len(outputs)==1:
                for attr in values[path]:
                    attr["value"]=outputs[0]
    return proof
