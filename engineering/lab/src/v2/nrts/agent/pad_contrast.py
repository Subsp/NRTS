"""Contrast two named layouts without equating any physical device or modelling its internals."""
from collections import Counter, defaultdict

from ..kernel import require
from .contract import result,safe_word
from .layout_contrast import natural


def footprint_check(p,board):
    """Reopen one immutable design. A blank PAD_NET slot is not a library pad.

    Never disregard a numbered slot, a populated net, an extra footprint pad,
    an ambiguous record, or a blank assignment targeting a real footprint pad.
    """
    from .. import refresh
    from ..sources import _design_snapshot
    src=board.design
    doc=src["doc"]
    if p.documents[doc]["ext"]!=".epro2":
        return {}
    sha,raw=refresh.read(p.lib,p.key,p.state,doc)
    require(sha==src["sha"],"source.stale","layout")
    package,members=_design_snapshot(raw,doc,True)
    from native_facts import active_rows,attrs,decode_key
    require(package["sha256"]==sha,"source.stale","layout parse")
    entries={e["id"]:e for e in package["entities"]}
    header=entries[src["member"]]
    board_id=header["nativeKey"][1]
    member=members["PCB",board_id]
    footprint=attrs(member,"Footprint")
    assignments=defaultdict(list)
    for r in active_rows(member,"PAD_NET"):
        k=decode_key(r.key,"PAD_NET",4)
        if not k or not k[0] or not k[2]:
            # Unknown slots cannot safely be attributed to a particular device.
            return {}
        assignments[k[0]].append((k[1],k[2],r))
    results={}
    for uid,part in board.parts.items():
        if part["ownedPads"]<2 or len(board.pins[uid])!=2:
            continue
        origin=entries.get(uid)
        require(origin and origin["nativeMemberRef"]==header["id"] and origin["kind"]=="Component"
                and origin["source"]["recordLine"]==part["line"],"issue.snapshot","component")
        key=origin["nativeKey"][-1]
        links=footprint.get(key,())
        if len(links)!=1:
            continue
        library=members.get(("FOOTPRINT",links[0].fields["value"]))
        if not library or library.deleted:
            continue
        pads=active_rows(library,"PAD")
        if len(pads)!=2 or not all(r.key and r.fields.get("num") for r in pads):
            continue
        stamp={(r.key,r.fields["num"]):r.line for r in pads}
        if len(stamp)!=2:
            continue
        pairs=set()
        for network,end in board.pins[uid]:
            e=entries[end["pad"]]
            expected=(e["nativeKey"][-1],end["number"])
            require(e["nativeKey"][:2]==[board_id,key] and e["terminalLabel"]==end["number"] and
                    e["source"]["recordLine"]==end["line"],"issue.snapshot","assignment")
            pairs.add((expected,board.nets[network]["name"],end["line"]))
        if {pair for pair,_,_ in pairs}!=set(stamp):
            continue
        extra=[]
        seen=set()
        valid=True
        for number,pad,r in assignments[key]:
            label=r.fields.get("padNet")
            if not number and not label and pad not in {x.key for x in pads}:
                extra.append(r.line)
                continue
            item=((pad,number),label,r.line)
            if item not in pairs or item in seen:
                valid=False
                break
            seen.add(item)
        if valid and seen==pairs and part["ownedPads"]==len(extra)+2:
            results[uid]=dict(footprintLines=sorted(stamp.values()),blankSlots=len(extra),
                              examples=sorted(extra)[:3],recordCount=part["ownedPads"])
    return results


def catalogue(board):
    candidates=defaultdict(list)
    for uid,part in board.parts.items():
        if part["ref"] and part["ref"]!="未标位号":
            candidates[part["ref"]].append(uid)
    return candidates


def find(board,uid,library):
    part=board.parts[uid]
    if part["label"].get("connector"):
        return None,"connector"
    if part["ownedPads"]<2:
        return None,"pad_count"
    pins=board.pins[uid]
    if len(pins)!=2 or len({e["pad"] for _,e in pins})!=2:
        return None,"partial_projection"
    if len({e["number"] for _,e in pins})!=2 or len({e["pin"] for _,e in pins})!=2:
        return None,"repeated_number"
    if uid not in library:
        return None,"footprint_unverified"
    ordered=sorted(pins,key=lambda p:natural(p[1]["number"]))
    return dict(id=uid,proof=library[uid],split=ordered[0][0]!=ordered[1][0],numbers=[e["number"] for _,e in ordered],
                networks=[n for n,_ in ordered]),None


def index(a,b,left_lib,right_lib):
    l,r=catalogue(a),catalogue(b)
    skipped=Counter()
    pairs=[]
    for ref in sorted(l.keys()|r.keys(),key=natural):
        if not (l.get(ref) and r.get(ref)):
            skipped["single_layout"]+=1
            continue
        if len(l[ref])!=1 or len(r[ref])!=1:
            skipped["duplicate_designator"]+=1
            continue
        left,why=find(a,l[ref][0],left_lib)
        right,other=find(b,r[ref][0],right_lib)
        if why or other or left["numbers"]!=right["numbers"]:
            skipped[why or other or "different_terminal_labels"]+=1
            continue
        pairs.append(dict(ref=ref,left=left,right=right,different=left["split"]!=right["split"]))
    return pairs,dict(skipped)


def item(board,uid):
    record=board.parts[uid]
    label=record["label"]
    return dict(id=uid,ref=record["ref"],model=label.get("model"),value=label.get("value"),
                line=record["line"],libraryLine=label.get("line"))


def describe(board,side):
    uid=side["id"]
    focus=item(board,uid)
    groups={}
    points=[]
    pins=sorted(board.pins[uid],key=lambda p:natural(p[1]["number"]))
    for net,contact in pins:
        points.append(dict(number=contact["number"],line=contact["line"],pinLine=contact["pinLine"],network=net))
        if net in groups:
            continue
        source=board.nets[net]
        others=[e for e in source["ends"] if e["part"]!=uid]
        peers=[e for e in others if not board.parts[e["part"]]["label"].get("connector")]
        peers.sort(key=lambda e:(-len(board.on[e["part"]]),natural(board.parts[e["part"]]["ref"]),
                                 natural(e["number"]),e["line"] or 0,e["pad"]))
        limit=2 if side["split"] else 4
        samples=[dict(item(board,e["part"]),number=e["number"],padLine=e["line"]) for e in peers[:limit]]
        groups[net]=dict(id=net,name=source["name"],line=source["line"],total=len(others),
                         folded=len(others)-len(peers),omitted=max(0,len(peers)-limit),samples=samples)
    return dict(board.design,title=board.data["name"],parent=board.data["parent"],
                part=focus,proof=side["proof"],split=side["split"],points=points,groups=list(groups.values()))


def public(p,a):
    def info(side):
        layout=p.design_ref(side["doc"],side["sha"],side["member"])
        def group(g):
            return dict(network=p.refs.bind("net",layout,g["id"]),peerCount=g["total"],netLine=g["line"],
                        name=safe_word(g["name"],p.shared),hiddenConnectors=g["folded"],more=g["omitted"],
                        examples=[dict(component=p.refs.bind("component",layout,s["id"]),
                                       designator=safe_word(s["ref"],p.shared,designator=True),
                                       number=safe_word(s["number"],p.shared,designator=True),
                                       line=s["padLine"]) for s in g["samples"]])
        return dict(layout=layout,source=p.source_ref(side["doc"],side["sha"]),snapshot=side["sha"][:12],
                    component=p.refs.bind("component",layout,side["part"]["id"]),line=side["part"]["line"],
                    grouping="separate_nets" if side["split"] else "same_net",
                    libraryPads=2,blankNonPadSlots=side["proof"]["blankSlots"],
                    pins=[dict(pinLine=s["pinLine"],network=p.refs.bind("net",layout,s["network"]),line=s["line"],
                               number=safe_word(s["number"],p.shared,designator=True)) for s in side["points"]],
                    groups=[group(g) for g in side["groups"]])
    summary={k:a[k] for k in ("checked","differences","total","offset","next","skipped","sameValue","sameModel")}
    if a["total"]:
        summary.update(left=info(a["left"]),right=info(a["right"]),
                       designator=safe_word(a["ref"],p.shared,designator=True),
                       shown=[safe_word(ref,p.shared,designator=True) for ref in a["shown"]])
    return dict(summary,scope="unique_labels_two_owned_pads_both_in_verified_pin_projection",
                internalPath="unknown",physicalApplicability="unknown",shortCircuit="unknown",
                identity="not_established",order="unspecified",readOnly=True)


def inspect(p,left,right,designator,offset):
    require(left!=right,"agent.layout","distinct layout references required")
    a=p.board_data(left,"pins",True)
    p.check()
    b=p.board_data(right,"pins",True)
    p.check()
    require(a.design!=b.design,"agent.layout","distinct layout members required")
    left_lib=footprint_check(p,a)
    p.check()
    right_lib=footprint_check(p,b)
    pairs,skipped=index(a,b,left_lib,right_lib)
    differences=[r for r in pairs if r["different"]]
    picked=[r for r in pairs if r["ref"]==designator] if designator else differences
    require(not offset or offset<len(picked),"agent.offset","outside comparison")
    report=dict(checked=len(pairs),differences=len(differences),total=len(picked),offset=offset,skipped=skipped,
                next=offset+1 if offset+1<len(picked) else None,sameValue=None,sameModel=None,
                designator=designator,documents=[a.design,b.design])
    if picked:
        q=picked[offset]
        l=describe(a,q["left"])
        r=describe(b,q["right"])
        def same(k):
            x,y=l["part"][k],r["part"][k]
            return x==y if x and y and x!="*" and y!="*" else None
        start=offset//6*6
        report.update(left=l,right=r,ref=q["ref"],different=q["different"],
                      shown=[row["ref"] for row in picked[start:start+6]],sameValue=same("value"),sameModel=same("model"))
    p.check()
    return result(public(p,report),"pad_contrast",report=report)
