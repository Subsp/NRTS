"""A human-supplied uncompressed frame scenario. Never infer physical rates from topology."""
from decimal import Decimal
from fractions import Fraction

from . import frame_sharing as sharing,native
from .kernel import require
from .routes import search

from .frame_input import MISSING,parse,validate


def link(w,state,base,focus,pair,*,flow_id=None,lib=None,key=None,offset=0):
    from .store import lineage
    from .routes import check_sources,check_documents
    from .assembly import outdated
    items=state["items"]
    require(type(offset) is int and offset>=0 and offset%4==0,"page.invalid","flows")
    require(focus in items and len(pair or ())<=2 and all(k in items for k in pair or ()),
            "assistant.frame_scope","unknown endpoints")
    blocked=outdated(state,w)
    paths=[]
    stale=0
    for e in items.values():
        if e["metaclass"]!="FlowUsage" or e["kind"]!="connection":
            continue
        if flow_id and flow_id!=e["id"]:
            continue
        left,right=(set(lineage(items,e[side])) for side in ("left","right"))
        if pair and len(pair)==2:
            matches=pair[0] in left and pair[1] in right
        elif pair:
            matches=pair[0] in left|right
        else:
            matches=flow_id==e["id"] or focus in left|right|{e["id"]}
        if not matches:
            continue
        if (left|right|{e["id"]}) & blocked:
            stale+=1
        else:
            paths.append(e)
    paths.sort(key=lambda e:e["path"])
    if len(paths)!=1 or stale:
        offset=min(offset,max(0,(len(paths)-1)//4*4))
        return dict(count=len(paths),stale=stale,offset=offset,candidates=[e["path"] for e in paths[offset:offset+4]])
    flow,=paths
    ends=flow["left"],flow["right"]
    directed=check_sources(w,lib,key,search(w,base,*ends,"flow",only_flow=flow["id"]))
    # A second flow between the same ports can carry another payload. Bind
    # the selected declaration to the exact visible path, never its neighbour.
    choices=[i for i,p in enumerate(directed["paths"]) if len(p)==1 and p[0]["id"]==flow["id"]]
    require(len(choices)==1,"assistant.frame_scope","declared direction unavailable")
    route=check_sources(w,lib,key,search(w,base,*ends))
    if lib:
        check_documents(w,lib,key,base,{flow["id"],*ends})
    direct=directed["paths"][choices[0]][0]
    return dict(count=1,pair=list(ends),id=flow["id"],name=flow["path"],path=route["status"],choice=choices[0],
                payload=direct["payload"],citations=direct["evidence"],evidenceCount=direct["evidenceCount"],
                hops=len(route["paths"][0]) if route["paths"] else None,ambiguous=len(route["paths"])>1
                or route["truncated"],branches=len(route["branches"]),flowTruncated=directed["truncated"])


def _exact(value):
    # Operands have finite decimal scales. Avoid cancelling nearly equal
    # floating-point rates when the result is a sub-bit/s difference.
    return format(Decimal(value.numerator)/Decimal(value.denominator),"f")


def study(d,*,stream_limit=False):
    """Verify one shared net budget with exact arithmetic and native integer-boundary checks.

    A repeated workload means concurrent identical images at the same per-stream
    rate, not evidence of extra links, cameras, or an as-built transfer capability.
    """
    validate(d)
    missing=[label for field,label in MISSING.items() if field not in d]
    result=dict(scenario=d,missing=missing,assumptions="user_scenario_uncompressed_payload_only")
    streams=int(d.get(sharing.FIELD,"1"))
    shared=streams>1
    if shared:
        result.update(assumptions="user_identical_concurrent_uncompressed_shared_net_budget",
                      sharedStreams=streams,frameRateBasis="each_stream",budgetBasis="all_streams")
    if "capacity" in d:
        limit=Fraction(d["capacity"])*d["scale"]
        require(limit<=10**16,"assistant.scenario","network range")
        result["available"]=float(limit/10**9)
    if any(k not in d for k in ("width","height","bits")):
        return result
    per_frame=int(d["width"])*int(d["height"])*int(d["bits"])
    size=per_frame*streams
    require(size<10**15,"assistant.scenario","frame size")
    result["frameBits"]=per_frame
    if shared:
        result["aggregateFrameBits"]=size
    if "fps" in d and (shared or stream_limit):
        result["eachRequired"]=_exact(per_frame*Fraction(d["fps"])/10**9)
    if "capacity" not in d:
        if "fps" in d:
            demand=Fraction(size)*Fraction(d["fps"])
            require(demand<10**15,"assistant.scenario","range")
            result["required"]=float(demand/10**9)
        return result
    whole=limit//size
    require(whole<10**15,"assistant.scenario","range")
    # Frame size is built from the original operands in SysML, independently
    # of the exact rational reference calculation in Python.
    source=f"""package FrameStudy {{
    private import ScalarValues::*;
    calc def Payload {{
        in samples : Real;
        in frames : Real;
        return : Real;
        samples * frames
    }}
    attribute frameBits : Real = {d["width"]} * {d["height"]} * {d["bits"]};
    attribute simultaneousImages : Real = {streams};
    attribute batchBits : Real = frameBits * simultaneousImages;
    attribute usableBitsPerSecond : Real = {d["capacity"]} * {d["scale"]};
    assert constraint atBoundary {{ Payload(batchBits, {whole}) <= usableBitsPerSecond }}
    assert constraint nextAbove {{ Payload(batchBits, {whole+1}) > usableBitsPerSecond }}
"""
    expected=dict(atBoundary="satisfied",nextAbove="satisfied")
    if "fps" in d:
        demand=Fraction(size)*Fraction(d["fps"])
        require(demand<10**15,"assistant.scenario","range")
        source+=f"""    attribute oneStream : Real = Payload(frameBits, {d["fps"]});
    attribute grossBitsPerSecond : Real = oneStream * simultaneousImages;
    assert constraint fits {{ grossBitsPerSecond <= usableBitsPerSecond }}
"""
        expected["fits"]="satisfied" if demand<=limit else "violated"
        if shared or stream_limit:
            each=per_frame*Fraction(d["fps"])
            count=limit//each
            require(count<10**15,"assistant.scenario","stream count range")
            source+=f"""    assert constraint lastWholeStream {{ oneStream * {count} <= usableBitsPerSecond }}
    assert constraint overByOneStream {{ oneStream * {count+1} > usableBitsPerSecond }}
"""
            expected.update(lastWholeStream="satisfied",overByOneStream="satisfied")
            result.update(maxWholeStreams=count,streamBoundary=dict(
                atBps=_exact(each*count),nextBps=_exact(each*(count+1)),usableBps=_exact(limit)))
    _,checks=native.compile_model({"frame-demand.sysml":source+"}\n"})
    rules=checks["verification"]["rules"]
    require(len(rules)==len(expected) and {r["name"]:r["status"] for r in rules}==expected,
            "assistant.scenario","independent calculation disagrees")
    result.update(maxWholeFps=whole,checks=expected,
                  boundary=dict(at=whole*size,next=(whole+1)*size,usable=int(limit)))
    if "fps" in d:
        result.update(required=float(demand/10**9),margin=float((limit-demand)/10**9),
                      exact=dict(required=_exact(demand/10**9),available=_exact(limit/10**9),
                                 margin=_exact((limit-demand)/10**9),differenceBps=_exact(abs(limit-demand))),
                      excess=str(abs(limit-demand)),status=expected["fits"],rule="fits")
    return result


def frame_case(w,base,flow,scenario):
    """Read a pinned snapshot, never claim a live-file check or infer rates from the flow name."""
    from .board_view import _head
    require(w.roots is None and not w.frozen,"access.native","whole workspace required")
    rev,state=w.read()
    require(type(base) is int and base==rev,"edit.conflict",rev)
    require(type(flow) is str and state["items"].get(flow,{}).get("metaclass")=="FlowUsage",
            "assistant.frame_scope","expected one flow ID")
    require(type(scenario) is dict and scenario.keys()<=MISSING.keys()|{"unit",sharing.FIELD},
            "assistant.scenario","expected only frame parameters")
    values=scenario.copy()
    if "unit" in values:
        require(values["unit"] in ("Mbps","Gbps"),"assistant.scenario","network units")
        values["scale"]=10**6 if values.pop("unit")=="Mbps" else 10**9
    validate(values)
    path=link(w,state,rev,flow,[],flow_id=flow)
    require(not path.get("stale"),"source.stale","outdated flow declaration")
    require(path["count"]==1,"assistant.frame_scope","no current declaration")
    result=study(values,stream_limit=sharing.FIELD in values)
    _head(w,rev)
    return dict(revision=rev,scopeCheck="attached_snapshots_only",originalsReopened=False,
                physicalApplicability="unknown",payloadApplicability="unknown",assumptionOrigin="caller",
                calculation=result,path=path)
