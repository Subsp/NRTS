"""Compare just the displayed end paths and native relationship kinds of two assembly projections.

An external connection code and two identical paths cannot prove the underlying
device identities, unchanged values or a physical installation.
"""
from collections import Counter

from . import assembly
from .kernel import require

PRIORITY=("withdrawn","rerouted","retyped","introduced","same_paths")


def _domain(items,port):
    """Read a generated specialization in its own package, including conjugates."""
    definition=items.get(port.get("definition"),{})
    if definition.get("metaclass")=="ConjugatedPortDefinition":
        definition=items.get(definition.get("owner"),{})
    if definition.get("metaclass")!="PortDefinition":
        return None
    if definition["path"] in {"NRTSOperating::Terminal","NRTSOperating::DirectSource","NRTSOperating::DirectLoad"}:
        return "Electrical"
    if definition["file"]!=port["file"]:
        return None
    bases=[items[i]["name"] for i in definition["references"] if i in items
           and items[i]["metaclass"]=="PortDefinition" and items[i]["file"]==port["file"]
           and items[i]["owner"]==definition["owner"] and items[i]["name"] in assembly.DOMAINS.values()]
    return bases[0] if len(bases)==1 else None


def _installed(items,item,ends):
    sides={_domain(items,items[item[k]]) for k in ("left","right")}
    domain=sides.pop() if len(sides)==1 else None
    refs=[items[k] for k in item["references"] if k in items]
    bases=[items[k] for ref in refs if ref["metaclass"]=="InterfaceDefinition" and ref["file"]==item["file"]
           for k in ref["references"] if k in items]
    series=any(ref["path"]=="NRTSOperating::SeriesPath" for ref in refs+bases)
    payload=""
    if item["metaclass"]=="FlowUsage":
        targets=[ref["path"] for ref in refs if ref["metaclass"]=="ItemDefinition" and ref["file"]==item["file"]]
        require(len(targets)==1,"schedule.changed","flow payload")
        payload=targets[0]
    return dict(meta=item["metaclass"],ends=ends,domain=domain,payload=payload,series=series)


def compare(state,plan):
    previous=state.get("assemblies",{}).get(plan.group)
    prior=(previous or {}).get("relations",{})
    if previous:
        require(previous["file"]==plan.file and previous["scope"]==plan.scope,
                "schedule.changed","scope")
    current={a["external"]:a for a in plan.anchors if a.get("ends")}
    results=[]
    for key in sorted(prior.keys()|current.keys()):
        before=prior.get(key)
        after=current.get(key)
        old=None
        if before:
            item=state["items"].get(before["id"])
            require(item and item["file"]==plan.file and item["path"]==before["path"]
                    and [state["items"].get(item.get(k),{}).get("path") for k in ("left","right")]==before["ends"],
                    "schedule.changed","old path")
            old=_installed(state["items"],item,before["ends"])
        new={k:after[k] for k in ("meta","ends","domain","payload","series")} if after else None
        if not new:
            status="withdrawn"
        elif not old:
            status="introduced"
        elif old["ends"]!=new["ends"]:
            status="rerouted"
        elif old!=new:
            status="retyped"
        else:
            status="same_paths"
        proofs=[dict(doc=r["doc"],sha=plan.inputs[r["doc"]],index=r["proof"]["index"],
                     locator=r["proof"]["locator"]) for r in after["rows"]] if new else []
        results.append(dict(code=key,status=status,old=old,new=new,proofs=proofs))
    results.sort(key=lambda r:(PRIORITY.index(r["status"]),r["code"]))
    return results


def summary(plan,rows):
    return dict(counts=dict(Counter(r["status"] for r in rows)),total=len(rows),
                fingerprint=assembly.fingerprint([plan.group,plan.inputs,rows]))


def reopen(lib,key,w,state,base,group,expected):
    from .board_view import _head
    _head(w,base)
    plan=assembly.assemble(*assembly.records(lib,key,w,state,group))
    rows=compare(state,plan)
    require(summary(plan,rows)==expected,"schedule.changed","proposal")
    _head(w,base)
    return rows
