"""Ask what supports the space between two distinct nets on one occurrence.

The native drawing supplies pad incidence, never a device transfer rule.
A second, independently replayed source can declare an internal design
connection at these exact pins, in a single named engineering context.
Direction, operating limits and as-built continuity are separate questions.
"""
from collections import defaultdict
from copy import deepcopy

from . import assembly,board_pair,layout_finder,net_segments,schedule
from .kernel import digest,packed,require

POLICY="one-layout-explicit-internal-design-v1"
PAGE=4
DESIGN={"设计","设计声明","设计记录","design"}


def _scope(state,group,offset):
    groups=state.get("assemblies",{})
    require(type(offset) is int and offset>=0 and offset%PAGE==0 and
            (offset==0 or group is None and offset<len(groups)),"segments.page","scope page")
    if group is not None:
        require(type(group) is str and group in groups,"passage.scope","one built assembly required")
    if len(groups)==1 and group is None:
        group=next(iter(groups))
    if group is not None:
        scope=groups[group]["scope"]
        require(assembly.fingerprint(scope)==group,"pair.stale","assembly context")
        return dict(group=group,scope=scope)
    rows=sorted(groups.items(),key=lambda kv:(assembly.title(kv[1]["scope"]),kv[0]))
    return dict(group=None,scopeCount=len(rows),scopeOffset=offset,
                scopes=[dict(group=k,scope=x["scope"]) for k,x in rows[offset:offset+PAGE]],
                nextScope=offset+PAGE if offset+PAGE<len(rows) else None)


def _single(layout,key):
    contacts=layout.contacts.get(key,())
    if len(contacts)!=2 or not all(c["verified"] for c in contacts):
        return [],"unresolved_contacts"
    a,b=contacts
    if a["net"]==b["net"]:
        return [],"same_net"
    if (key,b["net"]) not in layout.boundaries.get(a["net"],()):
        return [],"not_two_terminal"
    return [dict(component=key,ref=a["ref"],pins=[a["pin"],b["pin"]],
                 numbers=[a["number"],b["number"]],nets=[a["net"],b["net"]])],None


def _candidates(rows,sha,pcb,component):
    # A designator, model string or network label is never a search key here.
    # Keep conflicting and quarantined rows visible to the negative result.
    found=defaultdict(list)
    for doc,i,row in rows:
        if row["table"]!="connection":
            continue
        f=row["fields"]
        if schedule.KINDS.get(f.get("kind","").casefold())!="internal":
            continue
        if any((f.get(s+"_design_sha256"),f.get(s+"_pcb_key"),f.get(s+"_component_key"))
               ==(sha,pcb,component) for s in board_pair.SIDES.values()):
            found[f.get("connection_id","")].append((doc,i,row))
    return found


def _match(reader,w,base,state,authority,boundary,source,index,docs,inputs,rows,stale):
    device=boundary["component"]
    native=index.items[device]["nativeKey"]
    found=_candidates(rows,source["sha"],native[1],native[2])
    initial=dict(component=device,ref=boundary["ref"],numbers=boundary["numbers"],
                 pins=boundary["pins"],nets=boundary["nets"],matchingCodes=len(found),
                 status="unknown",direction="unknown",physicalContinuity="unknown")
    def stop(reason):
        return dict(initial,reason=reason)
    if not found:
        return stop("no_native_declaration")
    if len(found)>1:
        return stop("competing_declarations")
    key,=found
    record=state["assemblies"][authority["group"]]
    relation=record["relations"].get(key)
    if not relation or any(row.get("invalid") for _,_,row in found[key]):
        return stop("quarantined")
    item=state["items"].get(relation["id"])
    require(item and item["file"]==record["file"] and item["metaclass"]=="ConnectionUsage",
            "pair.stale","internal usage")
    require(item["id"] not in stale,"pair.stale","withdrawn internal path")
    choice=dict(id=item["id"],key=key,file=item["file"],left=item["left"],right=item["right"],**authority)
    fields,quotes=board_pair._claim(rows,inputs,choice,"internal")
    initial.update(connection=choice,citations=quotes)
    a,b=(state["items"][choice[k]] for k in board_pair.SIDES)
    require(a["owner"]==b["owner"] and a["id"]!=b["id"] and fields["from_id"]==fields["to_id"],
            "pair.stale","two formal terminals of one owner required")
    if schedule.DOMAINS.get(fields["domain"].casefold())!="Electrical":
        return stop("other_domain")
    if not all(authority["scope"].get(k) for k in schedule.CONTEXT):
        return stop("missing_context")
    if authority["scope"]["basis"].casefold() not in DESIGN:
        return stop("other_basis")
    refs=[board_pair._ref(fields,k) for k in board_pair.SIDES.values()]
    if not all(all(r.values()) for r in refs):
        return stop("missing_reference")
    if any((r["design_sha256"],r["pcb_key"],r["component_key"])!=(source["sha"],*native[1:])
           for r in refs):
        return stop("different_occurrence")
    if {r["pin_number"] for r in refs}!=set(boundary["numbers"]):
        return stop("different_pins")
    ends={side:board_pair._endpoint(reader,w,base,state,rows,fields,choice,side,docs,inputs)
          for side in board_pair.SIDES}
    initial["ends"]=ends
    for e in ends.values():
        if e["status"]!="corroborated":
            return stop(e["reason"])
        require(e["doc"]==source["doc"] and e["member"]==source["member"] and e["component"]==device,
                "placement.snapshot","wrong layout occurrence")
    # Reverse traversal is allowed for a structural claim only. Neither order
    # supplies current direction or proof of a closed circuit.
    actual={(p["number"],p["layoutPin"],p["net"]) for e in ends.values() for p in e["paths"]}
    require(actual==set(zip(boundary["numbers"],boundary["pins"],boundary["nets"])),
            "placement.snapshot","inconsistent boundary incidence")
    require(ends["left"]["sheet"]==ends["right"]["sheet"] and
            ends["left"]["placementKey"]==ends["right"]["placementKey"],
            "placement.snapshot","different schematic occurrences")
    return dict(initial,status="declared_internal",reason=None)


def inspect(reader,w,base,doc,sha,member,left,right=None,*,group=None,scope_offset=0,
            option=0,left_number=None,right_number=None,max_gaps=3,progress=None,cancelled=None):
    """Recompute the selected fragment arrangement; never accept caller-provided boundaries."""
    layout_finder._check(cancelled)
    require(type(option) is int and option>=0 and (right is not None or
            option==0 and left_number is None and right_number is None),"segments.page","one option")
    require(type(max_gaps) is int and 0<=max_gaps<=6,"segments.page","boundary limit")
    state,layout=net_segments._read(reader,w,base,doc,sha,member,left,right)
    docs=layout_finder._scope(reader,state,None,None)
    require(docs.get(doc)==sha,"finder.source","selected drawing outside scope")
    source=dict(doc=doc,sha=sha,member=member)
    request=dict(**source,left=left,right=right,option=option,left_number=left_number,
                 right_number=right_number,max_gaps=max_gaps,group=group,scope_offset=scope_offset)
    result=dict(policy=POLICY,request=request,readOnly=True,documents={doc:sha},revision=base,
                direction="unknown",physicalApplicability="unknown",physicalContinuity="unknown",
                merged=False,declared=0,boundaries=[],status="unknown")
    if right is None:
        boundaries,reason=_single(layout,left)
    else:
        segments=net_segments.inspect(reader,w,base,doc,sha,member,left,right,left_number=left_number,
                         right_number=right_number,limit=1,offset=option,max_gaps=max_gaps)
        result.update(segmentStamp=digest(packed(segments).encode()),options=segments["total"],
                      searchLimited=segments["search"]["limited"] or segments["search"]["depthLimited"])
        boundaries=segments["rows"][0]["gaps"] if segments["rows"] else []
        reason="same_net" if segments["rows"] else "no_arrangement"
    result["required"]=len(boundaries)
    if progress:
        progress(0,len(boundaries)+1)
    def finish(reason):
        result["reason"]=reason
        result["coverage"]=board_pair._stamp(state,result["documents"])
        board_pair.verify(reader,w,result,cancelled)
        if progress:
            progress(len(boundaries)+1,len(boundaries)+1)
        layout_finder._check(cancelled)
        return deepcopy(result)
    authority=_scope(state,group,scope_offset)
    result.update(authority)
    if not boundaries:
        return finish(reason)
    if not result["group"]:
        if result["scopeCount"]:
            return finish("select_scope")
        # These are verified *ends* of open design gaps, not transfer rules.
        # Preserve their local identities even without a wiring schedule so an
        # agent can reopen either net. No assembly search has been performed.
        result["openEnds"]=[dict(component=b["component"],ref=b["ref"],numbers=b["numbers"],
            pins=b["pins"],nets=b["nets"],matchingCodes=None,status="unknown",reason="no_assembly",
            direction="unknown",physicalContinuity="unknown") for b in boundaries]
        return finish("no_assembly")
    layout_finder._check(cancelled)
    rows,sources,_=board_pair._replay(reader,w,state,result["group"])
    result["documents"].update(sources)
    _,_,index=reader._open(w,base,doc,sha)
    stale=assembly.outdated(state,w)
    for i,boundary in enumerate(boundaries,1):
        layout_finder._check(cancelled)
        item=_match(reader,w,base,state,authority,boundary,source,index,docs,result["documents"],rows,stale)
        result["boundaries"].append(item)
        if progress:
            progress(i,len(boundaries)+1)
    result["declared"]=sum(item["status"]=="declared_internal" for item in result["boundaries"])
    if result["declared"]==len(boundaries):
        result["status"]="all_declared"
        return finish(None)
    if result["declared"]:
        result["status"]="partial"
    return finish("missing_internal_evidence")


def quote(reader,w,result,boundary,side="schedule",*,field="row",index=0):
    current=inspect(reader,w,result["revision"],**result["request"])
    require(current==result,"pair.stale","path selection changed")
    require(type(boundary) is int and 0<=boundary<len(current["boundaries"]),"pair.proof","one passage")
    claim=current["boundaries"][boundary]
    require(claim.get("citations") and (side=="schedule" or claim["status"]=="declared_internal"),
            "pair.proof","no verified terminal proof")
    return board_pair._verified_quote(reader,w,dict(current,**claim),side,field,index)
