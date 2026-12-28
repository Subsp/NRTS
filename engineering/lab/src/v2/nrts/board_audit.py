"""Review a bounded set of declared interfaces, sharing only verified work.

Count independent sources separately from successful endpoint correspondence.
Never combine networks, application conditions, or the results of different
queries. Opening any member calls the full single-pair reader again.
"""
from collections import Counter
from . import assembly,board_pair as pair,layout_finder
from .kernel import require

LIMIT=24
STATUSES=("design_pair","local_gap","unresolved","not_applicable")


def _unadmitted(rows):
    return assembly.fingerprint(sorted(assembly.fingerprint(
        [group,r["doc"],r["index"],r["locator"],r["key"],r["reason"]]) for group,r in rows))


def _category(ends,reason):
    if all(e.get("reason")=="unsupported_domain" for e in ends.values()):
        return "not_applicable"
    if reason:
        return "unresolved"
    return "design_pair" if all(e["localTrace"] for e in ends.values()) else "local_gap"


def _local(e):
    return dict(terminal=e["terminal"],owner=e["owner"],name=e["name"],port=e["port"],
                verified=e["status"]=="corroborated",reason=e["reason"],traceable=e["localTrace"],
                reference=e["reference"]["ref"],pin=e["reference"]["pin_number"])


def _eligible(state,group,connections):
    groups=state.get("assemblies",{})
    require(group is None or type(group) is str and group in groups,"pair.target","unknown design context")
    choices=[c for c in pair.catalog(state) if not group or c["group"]==group]
    if connections is None:
        return choices
    require(type(connections) is list and 1<=len(connections)<=assembly.MAX_ROWS
            and all(type(k) is str and k for k in connections) and len(set(connections))==len(connections),
            "pair.target","distinct interface IDs are required")
    ids=set(connections)
    selected=[c for c in choices if c["id"] in ids]
    require(len(selected)==len(ids),"pair.target","unapproved or out-of-scope declaration")
    return selected


def inspect(reader,w,base,*,group=None,connections=None,offset=0,limit=8,cancelled=None,progress=None):
    """Read in catalog order; counts refer to this batch only, never the unchecked tail."""
    reader.check(w)
    rev,state=w.read()
    require(type(base) is int and rev==base,"edit.conflict",rev)
    require(type(offset) is int and offset>=0 and type(limit) is int and 1<=limit<=LIMIT,
            "pair.page","invalid batch extent")
    layout_finder._check(cancelled)
    candidates=_eligible(state,group,connections)
    size=len(candidates)
    require(offset==0 or offset<size,"pair.page","outside the list")
    selected=candidates[offset:offset+limit]
    # An empty catalog may still have unresolved records. Report only the
    # structural rows in the relevant register scope, never as hidden pairs.
    groups={r["group"] for r in selected}
    if not candidates:
        groups={group} if group else set(state.get("assemblies",{}))
    budget=len(groups)+len(selected)*2
    def notify(n):
        if progress:
            progress(n,budget)
        layout_finder._check(cancelled)
    notify(0)
    stale=assembly.outdated(state,w)
    require(not any(c["id"] in stale for c in selected),"pair.stale","declaration withdrawn")
    sources={}
    documents=layout_finder._scope(reader,state,None,None)
    scope={}
    quarantine=[]
    for index,k in enumerate(sorted(groups),1):
        rows,inputs,errors=pair._replay(reader,w,state,k)
        scope[k]=rows,inputs
        quarantine.extend((k,e) for e in errors if e["table"]=="connection")
        sources.update(inputs)
        notify(index)
    # Group native reads by exact document, layout and occurrence. The placement
    # reader can then reuse the checked index within its one-document cache.
    tasks=[]
    slots=[]
    for index,c in enumerate(selected):
        rows,inputs=scope[c["group"]]
        fields,citations=pair._claim(rows,inputs,c)
        slots.append((fields,len(citations),{}))
        for side,prefix in pair.SIDES.items():
            ref=pair._ref(fields,prefix)
            order=tuple(ref[k] for k in ("design_sha256","pcb_key","component_key","pin_number"))
            tasks.append((order,index,side))
    for step,(_,index,side) in enumerate(sorted(tasks),1):
        fields,count,ends=slots[index]
        c=selected[index]
        rows,_=scope[c["group"]]
        end=pair._endpoint(reader,w,base,state,rows,fields,c,side,documents,sources)
        # Keep paths, full quotes and intermediate geometry out of batch data.
        ends[side]=end
        notify(len(groups)+step)
    reports=[]
    for c,(_,count,ends) in zip(selected,slots):
        reason=pair._reason(ends)
        reports.append(dict(connection=c,status=_category(ends,reason),reason=reason,citations=count,
                            ends={k:_local(ends[k]) for k in pair.SIDES}))
    counts=Counter(r["status"] for r in reports)
    after=offset+len(reports)
    result=dict(policy=pair.POLICY,revision=base,group=group,documents=sources,coverage=pair._stamp(state,sources),
                total=size,offset=offset,checked=len(reports),complete=offset==0 and after==size,
                next=after if after<size else None,rows=reports,counts={k:counts[k] for k in STATUSES},
                unchecked=size-len(reports),quarantinedConnectionRowsInScopes=len(quarantine),
                quarantineStamp=_unadmitted(quarantine),
                reviewedScopes=len(scope),readOnly=True,merged=False,
                physicalContinuity="unknown",direction="unknown",physicalApplicability="unknown")
    pair.verify(reader,w,result,cancelled)
    return result
