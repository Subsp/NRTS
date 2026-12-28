"""Read-only investigation of one board's network fragments.

A fragment has positive pad-on-net facts. Two fragments can meet *different*
pins of one occurrence. The space between those pins stays an explicit gap,
never a connection, an internal conductive path, a direction or a rating.
"""
from collections import Counter, defaultdict, deque
from copy import deepcopy
from dataclasses import dataclass,replace
from zipfile import BadZipFile

from . import placement
from .kernel import Problem, require
from .terminal_trace import _finish, _order, _text

POLICY="layout_incidence_with_open_device_boundaries_v1"
BUDGET=10000
MAX_OPTIONS=24


@dataclass
class Layout:
    member: str
    parent: str | None
    refs: dict
    contacts: dict
    nets: dict
    # Only two-terminal, fully accounted-for placements enter this index.
    # It indexes unanswered questions, never inferred through-connections.
    boundaries: dict
    issues: dict
    gaps: dict
    raw_vetoes: dict
    connectors: frozenset


def _relation(facts,name,*,reverse=False):
    result={}
    for f in facts:
        if f["predicate"]!=name:
            continue
        a,b=f["subjectRef"],f["objectRef"]
        if reverse:
            a,b=b,a
        require(a not in result,"placement.snapshot","multiple owners or assignments")
        result[a]=(b,f["factId"])
    return result


def _two_terminal(members,part,ends):
    """Exclude partly visible ICs. Count actual active pins and pads, not just visible contacts."""
    from native_facts import active_rows
    if (len(ends)!=2 or ends[0]["net"]==ends[1]["net"] or ends[0]["pin"]==ends[1]["pin"]
            or ends[0]["number"]==ends[1]["number"] or not all(e["verified"] for e in ends)):
        return False
    symbol=members.get(("SYMBOL",part["symbol"]))
    foot=members.get(("FOOTPRINT",part["footprint"]))
    if not symbol or not foot or symbol.deleted or foot.deleted:
        return False
    pins=active_rows(symbol,"PIN")
    pads=active_rows(foot,"PAD")
    claims=[r for r in active_rows(symbol,"ATTR") if r.fields.get("key")=="Pin Number"]
    if len(pads)!=2 or len(pins)!=2 or len(claims)!=2:
        return False
    unit=pins[0].fields.get("partId")
    return (_text(unit) and pins[1].fields.get("partId")==unit and
            {k.key for k in pins}=={v["pinKey"] for v in ends} and
            {k.key for k in pads}=={v["padKey"] for v in ends})


def _build(reader_index,w,doc,source,data,member,left,*,members=None):
    if members is None:
        members=placement._members(data)
    from native_facts import Facts,active_rows,decode_key,emit_components,emit_members,emit_pcb
    facts=Facts("local",doc,data,"epro2","project2.json")
    refs=emit_members(facts,members)
    selected=reader_index.items[left]
    uid=selected["nativeKey"][1]
    require(refs.get((placement.LAYOUT,uid))==member,"placement.target","wrong layout")
    board=members[placement.LAYOUT,uid]
    devices=emit_components(facts,board,member)
    emit_pcb(facts,board,member,devices,members)
    positions,connectors={},set()
    placement._compare_rows(w,source,facts,positions=positions,connectors=connectors)
    items={x["id"]:x for x in facts.entities}
    require(len(items)==len(facts.entities),"placement.snapshot","duplicate layout entity")
    comp={}
    for key,(identifier,*_) in devices.items():
        part=reader_index.items[identifier]
        library=reader_index.library.get(part.get("device"),{})
        comp[identifier]=dict(id=identifier,ref=part["ref"],line=items[identifier]["source"]["recordLine"],
            symbol=library.get("symbol"),footprint=library.get("footprint"))
    attached=_relation(facts.facts,"componentBelongsToDesignMember")
    owned=_relation(facts.facts,"componentOwnsPad",reverse=True)
    belongs=_relation(facts.facts,"componentHasPin",reverse=True)
    mapped=_relation(facts.facts,"mapsPinToPad",reverse=True)
    joins=_relation(facts.facts,"padOnNet")
    nets={k:dict(id=k,name=x["name"],index=positions[k],line=x["source"]["recordLine"])
          for k,x in items.items() if x["kind"]=="Net"}
    named={v["name"]:k for k,v in nets.items()}

    # A rejected assignment has no padOnNet fact. Still mark every named net
    # touched by its conflicting raw claims, so that it cannot look complete.
    claims=defaultdict(list)
    holes=defaultdict(set)
    unknown=0
    for r in active_rows(board,"PAD_NET"):
        key=decode_key(r.key,"PAD_NET",4)
        name=r.fields.get("padNet")
        if not key or not key[0] or not key[2]:
            if isinstance(name,str) and name in named:
                holes[named[name]].add(("unknown",r.archive,r.line))
            else:
                unknown+=1
            continue
        claims[key[0],key[2]].append((key[1],name))

    by_pin=defaultdict(list)
    by_part=defaultdict(list)
    groups=defaultdict(list)
    total=0
    pads={}
    for k,row in items.items():
        if row["kind"]!="Pad":
            continue
        total+=1
        owner,ownership=owned.get(k,(None,None))
        pin,mapping=mapped.get(k,(None,None))
        target,network=joins.get(k,(None,None))
        logical,pin_fact=belongs.get(pin,(None,None))
        label=row.get("terminalLabel")
        raw=row["nativeKey"]
        active=claims.get(tuple(raw[1:]),[])
        problem=None
        if target:
            require(target in nets,"placement.snapshot","network out of scope")
            groups[target].append(k)
        if not owner or not comp[owner]["ref"] or attached.get(owner,(None,))[0]!=member:
            problem="owner"
        elif len(active)!=1:
            problem="competing_assignments"
            for _,name in active:
                if isinstance(name,str) and name in named:
                    holes[named[name]].add(k)
        elif target is None:
            problem="undeclared" if active[0][1] else "unassigned"
        elif logical!=owner or not pin or not _text(label) or items[pin].get("number")!=label:
            problem="pin"
        if problem and target:
            holes[target].add(k)
        if owner is None:
            pads[k]=dict(component=None,ref=None,number=label,pad=k,padKey=raw[-1],
                         index=positions[k],line=row["source"]["recordLine"],pin=None,pinLine=None,
                         net=target,verified=False,reason="standalone" if not raw[1] else "owner")
            continue
        if target:
            require(active and all(c==(label,nets[target]["name"]) for c in active),
                    "placement.snapshot","wrong assignment")
        record=dict(component=owner,ref=comp[owner]["ref"],number=label,pad=k,padKey=raw[-1],
            index=positions[k],line=row["source"]["recordLine"],pin=pin,
            pinKey=items[pin]["nativeKey"][-1] if pin else None,
            pinLine=items[pin]["source"]["recordLine"] if pin else None,
            net=target,verified=problem is None,reason=problem,
            facts=dict(ownership=ownership,pin=pin_fact,mapping=mapping,network=network))
        pads[k]=record
        by_part[owner].append(record)
        if pin:
            by_pin[pin].append(record)

    # The same pin may legitimately land on multiple pads, but conflicting
    # or partly unassigned occurrences cannot establish a whole-net fragment.
    for rows in by_pin.values():
        if len(rows)>1 and (len({e["net"] for e in rows})!=1 or not all(e["verified"] for e in rows)):
            for e in rows:
                if e["net"]:
                    holes[e["net"]].add(e["pad"])
                    e.update(verified=False,reason=e["reason"] or "pin_split")
    participants=defaultdict(set)
    for identifier,ends in by_part.items():
        for e in ends:
            if e["verified"]:
                participants[e["net"]].add(identifier)
    for k,net in nets.items():
        people=len(participants[k])
        state=("incomplete" if holes[k] else "single" if people==1 else "empty" if not people else "group")
        net.update(state=state,issues=len(holes[k]),components=people,pads=len(groups[k]))

    boundaries=defaultdict(list)
    for key,ends in by_part.items():
        ends.sort(key=lambda e:(_order(e["number"]),e["line"]))
        if _two_terminal(members,comp[key],ends):
            a,b=ends
            boundaries[a["net"]].append((key,b["net"]))
            boundaries[b["net"]].append((key,a["net"]))
    for options in boundaries.values():
        options.sort(key=lambda p:(_order(comp[p[0]]["ref"]),comp[p[0]]["line"],p))
    gaps={}
    for net,keys in holes.items():
        if not keys:
            continue
        items=[]
        for k in keys:
            if k in pads:
                items.append(pads[k])
            else:
                # Malformed assignments have no traceable materialized fact.
                items.append(dict(component=None,ref=None,number=None,pad=None,padKey=None,index=None,
                                 line=k[2],pin=None,pinLine=None,net=None,verified=False,reason="invalid_key"))
        gaps[net]=sorted(items,key=lambda e:e["line"])
    from .net_scope import raw_issues
    expected=Counter((nets[e["net"]]["name"],reader_index.items[key]["nativeKey"][-1],
                      e["number"],e["padKey"]) for key,ends in by_part.items() for e in ends
                     if e["net"] and e["verified"])
    vetoes=raw_issues(board,set(named),expected)
    return Layout(member,selected.get("board"),comp,dict(by_part),nets,dict(boundaries),
                  dict(incomplete=sum(n["state"]=="incomplete" for n in nets.values()),
                       uncertainAssignments=unknown,pads=total),gaps,vetoes,frozenset(connectors & comp.keys()))


def _routes(layout,left,right,max_gaps):
    """Find shortest *arrangements*. Do not join nets across any of these gaps."""
    def usable(net):
        return layout.nets[net]["state"]=="group"
    def neighbors(k):
        return {e["net"] for e in layout.contacts.get(k,[]) if e["verified"] and usable(e["net"])}

    starts,targets=neighbors(left),neighbors(right)
    order=lambda k:(_order(layout.nets[k]["name"]),k)
    queue=deque(((k,),()) for k in sorted(starts,key=order)[:BUDGET])
    # Record the first blocking fragment only. Do not search an incomplete net.
    blocks={}
    stopped_more=False
    def stop(device,net):
        nonlocal stopped_more
        if net in blocks or net not in layout.gaps:
            return
        if len(blocks)>=8:
            stopped_more=True
            return
        blocks[net]=dict(component=device,ref=layout.refs[device]["ref"],network=layout.nets[net])
    for e in layout.contacts.get(left,[]):
        if e["verified"]:
            stop(left,e["net"])
    paths=[]
    expanded=0
    limited=len(starts)>BUDGET
    beyond=False
    while queue:
        networks,devices=queue.popleft()
        expanded+=1
        if paths and len(devices)>len(paths[0][1]):
            break
        k=networks[-1]
        if k in targets:
            paths.append((networks,devices))
            if len(paths)==MAX_OPTIONS:
                limited=limited or any(len(ds)==len(devices) for ns,ds in queue)
                break
            continue
        if paths:
            continue
        for device,other in layout.boundaries.get(k,[]):
            if device in (left,right) or device in devices or other in networks:
                continue
            if not usable(other):
                stop(device,other)
                continue
            if len(devices)>=max_gaps:
                beyond=True
                break
            if len(queue)+expanded>=BUDGET:
                limited=True
                break
            queue.append((networks+(other,),devices+(device,)))
    return paths,dict(expanded=expanded,limited=limited,depthLimited=beyond and not paths,
                      stops=list(blocks.values()),moreStops=stopped_more,
                      startNets=len(starts),endNets=len(targets),maxBoundaries=max_gaps)


def _side(layout,key,net):
    rows=[e for e in layout.contacts[key] if e["net"]==net and e["verified"]]
    require(rows,"placement.snapshot","missing endpoint")
    return dict(first=rows[0],count=len(rows))


def _option(layout,start,end,networks,devices):
    owners=(start,*devices,end)
    sections=[]
    gaps=[]
    for i,net in enumerate(networks):
        row=layout.nets[net]
        a,b=_side(layout,owners[i],net),_side(layout,owners[i+1],net)
        sections.append(dict(network=row,left=a,right=b,otherComponents=row["components"]-2))
        if i:
            prev=sections[i-1]["right"]["first"]
            following=a["first"]
            require(prev["component"]==following["component"] and prev["pin"]!=following["pin"]
                    and prev["net"]!=following["net"],"placement.snapshot","invalid boundary")
            gaps.append(dict(component=owners[i],ref=prev["ref"],pins=[prev["pin"],following["pin"]],
                             numbers=[prev["number"],following["number"]],nets=[prev["net"],following["net"]],
                             internalConnection="unknown",direction="unknown",evidence="required"))
    return dict(segments=sections,gaps=gaps,kind="separate_segments" if gaps else "same_net")


def _part(layout,key):
    rows=layout.contacts.get(key,[])
    names={e["net"] for e in rows if e["verified"]}
    blocked={net for net in names if layout.nets[net]["state"]=="incomplete"}
    return dict(id=key,ref=layout.refs[key]["ref"],pads=len(rows),verifiedNets=len(names),
                unresolved=sum(not e["verified"] for e in rows),incompleteNets=len(blocked),
                missingContacts=sum(layout.nets[k]["issues"] for k in blocked))


def _read(reader,w,base,doc,sha,member,left,right):
    state,data,index=reader._open(w,base,doc,sha)
    for key in ([left,right] if right is not None else [left]):
        row=index.items.get(key) if type(key) is str else None
        require(row and row["kind"]==placement.LAYOUT and row["member"]==member and row["ref"],
                "placement.target","component must belong to this layout")
    require(left!=right,"segments.target","distinct components required")
    return state,_cached(reader,w,doc,member,left,state,data,index)


def _cached(reader,w,doc,member,left,state,data,index):
    with reader.lock:
        cached=reader._segments
        if not cached or cached[:2]!=(index,member):
            try:
                view=_build(index,w,doc,state["sources"][doc],data,member,left)
            except (BadZipFile,ValueError,TypeError,AttributeError,KeyError,IndexError,RuntimeError) as exc:
                raise Problem("placement.snapshot","layout fragments cannot be reproduced") from exc
            reader._segments=cached=(index,member,view)
    return cached[2]


def inspect(reader,w,base,doc,sha,member,left,right=None,*,left_number=None,right_number=None,
            net=None,gaps_only=False,offset=0,limit=4,max_gaps=3):
    """List one layout occurrence's contacts or separate verified networks near two occurrences."""
    require(type(offset) is int and offset>=0 and type(limit) is int and 1<=limit<=8
            and type(max_gaps) is int and 0<=max_gaps<=6,"segments.page","invalid page or depth")
    require(net is None or (type(net) is str and right is None),"segments.target","one net on one part")
    require(type(gaps_only) is bool and (not gaps_only or net is not None),"segments.target","select one attached net")
    state,layout=_read(reader,w,base,doc,sha,member,left,right)
    if left_number is not None or right_number is not None:
        # Restrict endpoints, never intermediate devices or whole-net completeness.
        contacts=dict(layout.contacts)
        for key,number in ((left,left_number),(right,right_number)):
            if number is None:
                continue
            require(key is not None and _text(number),"segments.number","literal number and component required")
            rows=[e for e in contacts.get(key,[]) if e["number"]==number]
            require(rows,"segments.number","no contact with that literal pad label")
            contacts[key]=rows
        layout=replace(layout,contacts=contacts)
    answer=dict(revision=base,doc=doc,sha=sha,member=member,parent=layout.parent,issues=layout.issues,
                leftNumber=left_number,rightNumber=right_number,
                policy=POLICY,left=_part(layout,left),right=_part(layout,right) if right is not None else None,
                direction="unknown",physicalContinuity="unknown",portMapping="unknown",
                scope="one_layout",readOnly=True,originalReopened=True,offset=offset)
    if right is None:
        rows=layout.contacts.get(left,[])
        if net is not None:
            rows=[e for e in rows if e["net"]==net]
            require(rows,"segments.target","net not on this component")
        if gaps_only:
            rows=layout.gaps.get(net,[])
        counts=Counter(e["number"] for e in rows)
        result=[dict(e,network=layout.nets.get(e["net"]),numberCount=counts[e["number"]])
                for e in rows[offset:offset+limit]]
        answer.update(kind="gaps" if gaps_only else "contacts",net=net,
                      selectedNet=layout.nets.get(net),rows=result)
    else:
        rows,search=_routes(layout,left,right,max_gaps)
        result=[_option(layout,left,right,*p) for p in rows[offset:offset+limit]]
        answer.update(kind="comparison",search=search,rows=result)
    require(offset==0 or offset<len(rows),"segments.page","no such page")
    answer.update(total=len(rows),next=offset+limit if offset+limit<len(rows) else None)
    _finish(reader,w,state,base,doc,sha)
    return deepcopy(answer)
