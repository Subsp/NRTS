"""Reproduce one explicitly declared board mating, keeping the two local nets distinct.

The schedule provides the correspondence, the design files independently prove
their local endpoints. Neither source proves an assembled contact or direction.
"""
from copy import deepcopy
import re

from . import assembly, layout_finder, net_segments, schedule, terminal_trace
from .board_view import _head
from .kernel import packed, require
from .refresh import read

POLICY="declared-interface-and-two-independent-design-ends-v1"
SIDES={"left":"from","right":"to"}
MAX_PADS=16


def catalog(state):
    """Exact scheduled InterfaceUsages only. Reused connection codes are not keys."""
    items=state["items"]
    for group,record in sorted(state.get("assemblies",{}).items()):
        for key,claim in sorted(record["relations"].items()):
            e=items.get(claim["id"])
            if not e or e["metaclass"]!="InterfaceUsage" or e["file"]!=record["file"]:
                continue
            yield dict(id=e["id"],key=key,group=group,scope=record["scope"],file=e["file"],
                       left=e["left"],right=e["right"])


def _replay(reader,w,state,group):
    record=state["assemblies"][group]
    rows,inputs=assembly.records(reader.lib,reader.key,w,state,group)
    plan=assembly.replay(assembly.assemble(rows,inputs),state,record.get("additions",[]))
    # Rebuild the exact native text, identities, port owners and source links. Other
    # unresolved rows must not invalidate an independent, well-supported mate.
    replay=dict(state,bindings=deepcopy(state["bindings"]),assemblies=deepcopy(state["assemblies"]),
                issues=deepcopy(state["issues"]))
    plan.stage(replay)
    plan.finish(replay)
    def anchors(s):
        return sorted(packed([doc,link]) for doc,b in s["bindings"].items() for link in b["links"]
                      if link.get("origin")==assembly.ORIGIN and link["group"]==group)
    require(replay["assemblies"][group]==record and anchors(state)==anchors(replay),
            "pair.stale","declaration and its citations disagree")
    return rows,dict(inputs),plan.rejected


def _claim(rows,inputs,choice,kind="interface"):
    claims=[(doc,i,r) for doc,i,r in rows if r["table"]=="connection"
            and r["fields"].get("connection_id")==choice["key"]]
    require(claims and not any(r.get("invalid") for _,_,r in claims)
            and len({packed(r["fields"]) for _,_,r in claims})==1,
            "pair.stale","ambiguous schedule row")
    fields=claims[0][2]["fields"]
    require(schedule.KINDS.get(fields["kind"].casefold())==kind,"pair.stale","wrong declaration kind")
    quotes=[dict(doc=d,sha=inputs[d],index=i,locator=r["locator"]) for d,i,r in claims]
    return fields,quotes


def _support(reader,w,state,choice):
    require(choice["id"] not in assembly.outdated(state,w),"pair.stale","declaration withdrawn")
    rows,inputs,_=_replay(reader,w,state,choice["group"])
    fields,quotes=_claim(rows,inputs,choice)
    return rows,inputs,fields,quotes


def _ref(fields,side):
    return {key:fields.get(side+"_"+key,"") for key in schedule.NATIVE_END}


def _conflict(rows,fields,side,ref):
    """One terminal cannot point at two pins, or one pin at two terminals, in this scope."""
    end=(fields[side+"_id"],fields[side+"_port"])
    identity=("design_sha256","pcb_key","component_key","pin_number")
    for _,_,r in rows:
        if r["table"]!="connection":
            continue
        f=r["fields"]
        for other in SIDES.values():
            port=(f.get(other+"_id"),f.get(other+"_port"))
            alt=_ref(f,other)
            if not any(alt.values()):
                continue
            if port==end:
                if any(v and v!=ref[k] for k,v in alt.items()):
                    return True
            elif all(ref[k]==alt[k] for k in identity):
                return True
    return False


def _endpoint(reader,w,base,state,rows,fields,choice,side,docs,inputs):
    source=SIDES[side]
    ref=_ref(fields,source)
    port=state["items"][choice[side]]
    owner=state["items"][port["owner"]]
    result=dict(terminal=port["id"],owner=owner["id"],name=owner["name"],port=port["name"],
                deviceCode=fields[source+"_id"],reference=ref,status="unresolved",localTrace=False)
    return _verify_reference(reader,w,base,state,rows,fields,choice["scope"],source,docs,inputs,result)


def _verify_reference(reader,w,base,state,rows,fields,scope,source,docs,inputs,result):
    """Replay the design-side evidence before or after the first native compilation."""
    ref=result["reference"]
    def stop(reason):
        return dict(result,reason=reason)
    if not all(scope.get(k) for k in schedule.CONTEXT):
        return stop("missing_context")
    if schedule.DOMAINS[fields["domain"].casefold()] not in ("Electrical","Data","Communication"):
        return stop("unsupported_domain")
    if not all(ref.values()):
        result["missing"]=[key for key,v in ref.items() if not v]
        return stop("missing_reference")
    sha=ref["design_sha256"]
    if not re.fullmatch("[0-9a-f]{64}",sha):
        return stop("invalid_fingerprint")
    if _conflict(rows,fields,source,ref):
        return stop("competing_reference")
    matches=[d for d,value in docs.items() if value==sha]
    if len(matches)!=1:
        return stop("ambiguous_snapshot" if matches else "missing_snapshot")
    doc=matches[0]
    inputs[doc]=sha
    result.update(doc=doc,sha=sha)
    if state["bindings"][doc]["ext"]!=".epro2":
        return stop("legacy_snapshot")
    _,_,index=reader._open(w,base,doc,sha)
    key=["PCB",ref["pcb_key"],ref["component_key"]]
    found=[c for c in index.items.values() if c["nativeKey"]==key]
    if len(found)!=1:
        return stop("missing_component")
    target=found[0]
    chain=target["chain"]
    if (len(chain)!=2 or chain[1]["kind"]!="BOARD" or chain[1]["id"]!=target["board"]
            or not chain[0]["parentFact"]):
        result["boardEvidence"]="ownership_unverified"
        return stop("wrong_board")
    if chain[1]["uuid"]!=ref["board_key"]:
        result["boardEvidence"]="declared_board_mismatch"
        return stop("wrong_board")
    if target["ref"]!=ref["ref"]:
        return stop("wrong_designator")
    check=index.assess(target["id"])
    if check["alignment"]!="corroborated":
        result["detail"]=check["reason"]
        return stop("placement")
    args=reader,w,base,doc,sha,target["member"],target["id"]
    _,_,sheet,layout,review=terminal_trace._open(*args)
    paths=[p for p in review["rows"] if p["number"]==ref["pin_number"]]
    if not paths:
        return stop("missing_pin")
    if len(paths)>MAX_PADS:
        return stop("pin_limit")
    result.update(member=layout["member"],component=layout["id"],sheet=sheet["id"],
                  chain=deepcopy(chain),sheetChain=deepcopy(sheet["chain"]),paths=deepcopy(paths),
                  model=check["library"].get("model"),modelProof=deepcopy(check["library"]["proof"]),
                  placementKey=target["placementKey"],placementProof=deepcopy(target["proofs"]["key"]),
                  sheetProof=deepcopy(sheet["proofs"]["key"]))
    if (any(p["status"]!="verified" for p in paths) or len({p["sheetPin"] for p in paths})!=1
            or len({p["net"] for p in paths})!=1):
        result["detail"]=sorted({p["reason"] for p in paths if p["reason"]})
        return stop("unresolved_pin")
    _,board=net_segments._read(*args,None)
    pads=[p for p in board.contacts.get(layout["id"],[]) if p["number"]==ref["pin_number"]]
    require(len(paths)==len(pads) and all(p["verified"] for p in pads)
            and {(p["layoutPin"],p["pad"],p["net"]) for p in paths}
               =={(p["pin"],p["pad"],p["net"]) for p in pads},
            "placement.snapshot","terminal path disagrees with layout")
    net=board.nets[paths[0]["net"]]
    # Present one peer only if it is the only other participant. For a
    # branching net the caller can drill into the network rather than guessing.
    if net["state"]=="group" and net["components"]==2:
        peers=[k for k,contacts in board.contacts.items() if k!=layout["id"]
               and any(p["net"]==net["id"] and p["verified"] for p in contacts)]
        if len(peers)==1:
            peer=index.items[peers[0]]
            library=index.library.get(peer["device"])
            labeled=library and peer["libraryPart"]==library["footprint"]
            result["peer"]=dict(id=peer["id"],ref=peer["ref"],model=library.get("model") if labeled else None)
    return dict(result,status="corroborated",reason=None,network=deepcopy(net),
                localTrace=net["state"]=="group")


def _reason(ends):
    reason="incomplete"
    if all(e["status"]=="corroborated" for e in ends.values()):
        a,b=[e["reference"] for e in ends.values()]
        # Two exports of a board (even at different revisions) or two copies of
        # one layout cannot establish distinct board occurrences on their own.
        reason=("same_design_board" if a["board_key"]==b["board_key"] or
                a["pcb_key"]==b["pcb_key"] else None)
    return reason


def _stamp(state,docs):
    return assembly.fingerprint([(d,state["sources"][d]) for d in sorted(docs)])


def verify(reader,w,result,cancelled=None):
    """Recheck all inputs together, including the far end on a local backtrack."""
    reader.check(w)
    base,state=w.read()
    require(base==result["revision"],"edit.conflict",base)
    inputs=result["documents"]
    require(inputs.keys()<=state["sources"].keys() and _stamp(state,inputs)==result["coverage"],
            "placement.snapshot","board mating snapshot changed")
    for doc,sha in inputs.items():
        layout_finder._check(cancelled)
        require(read(reader.lib,reader.key,state,doc)[0]==sha,"source.stale",doc)
        w.verify_source_blocks(state["sources"][doc])
    layout_finder._check(cancelled)
    _head(w,base)


def inspect(reader,w,base,connection,*,progress=None,cancelled=None):
    reader.check(w)
    rev,state=w.read()
    require(type(base) is int and rev==base,"edit.conflict",rev)
    choices=[c for c in catalog(state) if c["id"]==connection]
    require(len(choices)==1,"pair.target","one declared interface usage required")
    choice=choices[0]
    def report(n):
        if progress:
            progress(n,3)
        layout_finder._check(cancelled)
    report(0)
    rows,inputs,fields,quotes=_support(reader,w,state,choice)
    docs=layout_finder._scope(reader,state,None,None)
    ends={}
    for i,side in enumerate(SIDES,1):
        report(i)
        ends[side]=_endpoint(reader,w,base,state,rows,fields,choice,side,docs,inputs)
    report(3)
    reason=_reason(ends)
    result=dict(revision=base,connection=choice,ends=ends,policy=POLICY,
                documents=inputs,coverage=_stamp(state,inputs),citations=quotes,
                status="declaration_only" if reason else "design_pair",reason=reason,
                physicalContinuity="unknown",physicalApplicability="unknown",direction="unknown",
                merged=False,readOnly=True)
    verify(reader,w,result,cancelled)
    return result


def quote(reader,w,result,side,*,field,index=0):
    """Select an existing source path by ordinal, never a user-supplied filename or line."""
    current=inspect(reader,w,result["revision"],result["connection"]["id"])
    require(current==result,"pair.stale","selection changed")
    return _verified_quote(reader,w,current,side,field,index)


def _verified_quote(reader,w,current,side,field,index):
    """Caller first reproduced the declaration and both ends from authorized inputs."""
    require(type(index) is int and index>=0,"pair.proof","nonnegative path index")
    if side=="schedule":
        require(field=="row" and index<len(current["citations"]),"pair.proof","schedule row")
        ref=current["citations"][index]
        _,state=w.read()
        rows=w.source_rows(state["sources"][ref["doc"]])
        row=next(r for i,r in enumerate(rows) if i==ref["index"])
        require(row["locator"]==ref["locator"],"pair.proof","wrong schedule row")
        answer=dict(ref,text=row["text"],field=field,revision=current["revision"],
                    columns=row.get("columns",{}),format=state["bindings"][ref["doc"]]["ext"])
    else:
        require(type(side) is str and side in SIDES,"pair.proof","one endpoint")
        end=current["ends"][side]
        require(index<len(end.get("paths",())),"pair.proof","no such pin/pad path")
        path=end["paths"][index]
        answer=terminal_trace.quote(reader,w,current["revision"],end["doc"],end["sha"],
               end["member"],end["component"],sheet_pin=path["sheetPin"],pad=path.get("pad"),field=field)
    verify(reader,w,current)
    return answer
