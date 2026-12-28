"""Read-only paths from a particular sheet's logical pin to a layout pad and named board net.

Each level has its own identity. Never identify an object by a net, reference or pad label,
and never derive an electrical direction or system port from the result.
"""
from collections import Counter,defaultdict
from copy import deepcopy
from dataclasses import replace
import re
from zipfile import BadZipFile

from . import placement
from .board_view import _head
from .kernel import Problem,require
from .refresh import read

POLICY="same_placement_symbol_pin_exact_footprint_assignment_v1"
BOUND=12


def _text(value):
    # "0" is a valid terminal designation even though it cannot be a placement key.
    return (type(value) is str and 0<len(value)<=128 and value==value.strip() and value.isprintable()
            and value.casefold() not in ("?","-","null","none","undefined","unknown","n/a","待定","未知"))


def _order(value):
    return [(len(s.lstrip("0")),s.lstrip("0"),len(s)) if s.isascii() and s.isdigit()
            else (-1,s.casefold(),0) for s in re.split(r"([0-9]+)",value or "")]


def _slice(member,component):
    """Keep every live claim for this occurrence, including duplicate names and collisions."""
    from native_facts import decode_key
    key=component["nativeKey"][-1]
    kept={}
    nets=set()
    unknown=0
    for slot,r in member.rows.items():
        kind,uid=slot
        if r.fields is None:
            continue
        if kind=="COMPONENT" and uid==key or kind=="ATTR" and r.fields.get("parentId")==key:
            kept[slot]=r
        elif kind=="PAD_NET" and member.kind==placement.LAYOUT:
            parts=decode_key(uid,"PAD_NET",4)
            if not parts or not parts[0] or not parts[2]:
                unknown+=1
                continue
            if parts[0]==key:
                kept[slot]=r
                name=r.fields.get("padNet")
                if type(name) is str and name:
                    nets.add(name)
    if member.kind==placement.LAYOUT:
        for slot,r in member.rows.items():
            if slot[0]=="NET" and r.fields is not None:
                labels=decode_key(slot[1],"NET",2)
                if labels and labels[0] in nets:
                    kept[slot]=r
    return replace(member,rows=kept),unknown


def _proof(scope,uid,source,kind):
    return dict(scope=scope,uuid=uid,archive=source["archiveMember"],line=source["recordLine"],
                record=source["recordId"],ticket=source.get("editTicket"),kind=kind)


def _replay(w,source,doc,data,sheet,layout,library):
    # Reuse the version-aware EDA reader, not a second interpretation of its wire format.
    members=placement._members(data)
    from native_facts import Facts,emit_components,emit_pins,emit_pcb,active_rows,decode_key
    facts=Facts("local",doc,data,"epro2","project2.json")
    sym=library["symbol"]
    symbol=members["SYMBOL",sym]
    pin_numbers=defaultdict(list)
    # Even an extra empty claim makes a number unsafe for an automatic cross-reference.
    for r in active_rows(symbol,"ATTR"):
        if r.fields.get("key")=="Pin Number" and type(r.fields.get("parentId")) is str:
            pin_numbers[r.fields["parentId"]].append(r)
    for comp in (sheet,layout):
        kind,uid,key=comp["nativeKey"]
        limited,unscoped=_slice(members[kind,uid],comp)
        parts=emit_components(facts,limited,comp["member"])
        require(list(parts)==[key] and parts[key][0]==comp["id"],"placement.snapshot","component")
        if kind==placement.SHEET:
            emit_pins(facts,limited,comp["member"],parts,members)
        else:
            emit_pcb(facts,limited,comp["member"],parts,members)
    # Compare entities, verification facts and all positive source references verbatim.
    placement._compare_rows(w,source,facts)
    entities={e["id"]:e for e in facts.entities}
    require(len(entities)==len(facts.entities) and len({f["factId"] for f in facts.facts})==len(facts.facts),
            "placement.snapshot","duplicate terminal record")
    by_type=defaultdict(lambda:defaultdict(list))
    for f in facts.facts:
        by_type[f["predicate"]][f["subjectRef"]].append(f)
    expected=defaultdict(set)
    for p in active_rows(members["FOOTPRINT",library["footprint"]],"PAD"):
        num=p.fields.get("num")
        if _text(num) and p.key:
            expected[num].add(p.key)
    for record in active_rows(limited,"PAD_NET"):
        c,label,pad_id=decode_key(record.key,"PAD_NET",4)
        expected[label].add(pad_id)
    return _assemble(entities,by_type,sheet,layout,library,pin_numbers,unscoped,facts.issues,expected)


def _assemble(items,by_type,sheet,layout,library,pin_numbers,unscoped,issues,expected):
    pins=by_type["componentHasPin"]
    pad_owners=by_type["componentOwnsPad"][layout["id"]]
    owned={f["objectRef"]:f for f in pad_owners}
    mapped=by_type["mapsPinToPad"]
    network=by_type["padOnNet"]
    sym=library["symbol"]
    uid=layout["nativeKey"][1]
    part=items[sheet["id"]]["source"]["rawFields"].get("partId")
    # A pin in a different symbol unit or a pad with the same text is not an alternative.
    lookup=defaultdict(list)
    for link in pins[layout["id"]]:
        pin=items[link["objectRef"]]
        lookup[tuple(pin["nativeKey"][2:])].append((link,pin))
    seen=Counter(items[link["objectRef"]]["number"] for link in pins[sheet["id"]])
    rows=[]
    traced=set()
    nets=set()
    matched=set()
    for tie in pins[sheet["id"]]:
        pin=items[tie["objectRef"]]
        sym_id,pin_key=pin["nativeKey"][2:]
        label=pin["number"]
        proofs=dict(pin=_proof("SYMBOL",sym,pin["source"],"PIN"))
        line=dict(number=label,sheetPin=pin["id"],layoutPin=None,symbol=sym,pinKey=pin_key,part=part,
                  pad=None,padKey=None,net=None,netName=None,proofs=proofs,
                  facts=dict(sheetPin=tie["factId"]),status="unverified",reason=None)
        linked=lookup[sym_id,pin_key]
        raw=pin_numbers[pin_key]
        if (not _text(label) or len(raw)!=1 or raw[0].fields.get("value")!=label
                or raw[0].fields.get("partId")!=part or not _text(part) or sym_id!=sym
                or pin["source"]["rawFields"].get("partId")!=part or seen[label]!=1):
            rows.append(dict(line,reason="ambiguous_pin" if label else "missing_number"))
            continue
        proofs["number"]=_proof("SYMBOL",sym,raw[0].source(),"ATTR")
        if len(linked)!=1:
            rows.append(dict(line,reason="missing_layout_pin"))
            continue
        owner,pin_b=linked[0]
        if (pin_b["source"]!=pin["source"] or pin_b["number"]!=label or
                owner["nativeMemberRef"]!=layout["member"] or tie["nativeMemberRef"]!=sheet["member"]):
            rows.append(dict(line,reason="different_symbol_pin"))
            continue
        line["layoutPin"]=pin_b["id"]
        line["facts"]["layoutPin"]=owner["factId"]
        group=[]
        for f in mapped[pin_b["id"]]:
            pad=items[f["objectRef"]]
            key=pad["id"]
            if (key not in owned or pad["terminalLabel"]!=label or pad["nativeMemberRef"]!=layout["member"]
                    or f["nativeMemberRef"]!=layout["member"]):
                continue
            # Source identity fields are preserved by the native mapsPinToPad producer.
            physical=[s for s in f["sources"] if "num" in s["rawFields"] and
                      s["rawFields"]["num"]==label and s["recordId"]==pad["nativeKey"][-1]]
            if len(physical)!=1:
                continue
            record=deepcopy(line)
            record.update(pad=key,padKey=pad["nativeKey"][-1])
            record["proofs"].update(footprint=_proof("FOOTPRINT",library["footprint"],physical[0],"PAD"),
                                    pad=_proof(placement.LAYOUT,uid,pad["source"],"PAD_NET"))
            record["facts"].update(mapping=f["factId"],owned=owned[key]["factId"])
            traced.add(key)
            matched.add(pin["id"])
            on=network[key]
            if len(on)==1:
                net=items[on[0]["objectRef"]]
                require(net["nativeMemberRef"]==layout["member"] and net["kind"]=="Net" and
                        net["name"]==pad["source"]["rawFields"].get("padNet"),
                        "placement.snapshot","pad and network disagree")
                record["facts"]["network"]=on[0]["factId"]
                record["proofs"]["net"]=_proof(placement.LAYOUT,uid,net["source"],"NET")
                record.update(net=net["id"],netName=net["name"])
                nets.add(net["id"])
            else:
                record["reason"]="undeclared_net" if pad["source"]["rawFields"].get("padNet") else "unassigned_pad"
            group.append(record)
        if not group:
            rows.append(dict(line,reason="missing_pad"))
            continue
        distinct={r["net"] for r in group if r["net"]}
        complete={r["padKey"] for r in group}==expected[label] and all(r["net"] for r in group)
        for row in group:
            row["padCount"]=len(group)
            row["expectedPadCount"]=len(expected[label])
            if len(distinct)>1:
                row.update(reason="competing_nets",status="conflict")
            elif row["reason"]:
                row["status"]="partial"
            elif not complete:
                row.update(reason="incomplete_group",status="partial")
            else:
                row["status"]="verified"
            rows.append(row)
    rows.sort(key=lambda r:(_order(r["number"]),r["proofs"].get("pad",r["proofs"]["pin"])["line"]))
    return dict(rows=rows,summary=dict(sheetPins=len(pins[sheet["id"]]),mappedPins=len(matched),
             layoutPads=len(owned),mappedPads=len(traced),unmatchedPads=len(owned)-len(traced),
             verifiedPaths=sum(row["status"]=="verified" for row in rows),namedNets=len(nets),
             ambiguousNumbers=sum(i["code"]=="native.pin_number_ambiguous" for i in issues),
             conflictingAssignments=sum(i["code"]=="native.pad_assignment_ambiguous" for i in issues),
             unscopedBoardRecords=unscoped))


def _open(reader,w,base,doc,sha,member,component):
    state,data,index=reader._open(w,base,doc,sha)
    occurrence=index.assess(component)
    require(occurrence["selected"]["member"]==member,"placement.target","wrong terminal owner")
    require(occurrence["alignment"]=="corroborated","terminal.placement",occurrence["reason"])
    a,b=occurrence["selected"],occurrence["peer"]
    sheet,layout=(a,b) if a["kind"]==placement.SHEET else (b,a)
    with reader.lock:
        pin=(index,sheet["id"],layout["id"])
        cached=reader._terminals
        if not cached or cached[0]!=pin:
            try:
                review=_replay(w,state["sources"][doc],doc,data,sheet,layout,occurrence["library"])
            except (BadZipFile,ValueError,TypeError,AttributeError,KeyError,IndexError,RuntimeError) as exc:
                raise Problem("placement.snapshot","terminal path cannot be reproduced") from exc
            cached=pin,review
            reader._terminals=cached
    return state,data,sheet,layout,cached[1]


def _finish(reader,w,state,base,doc,sha):
    require(read(reader.lib,reader.key,state,doc)[0]==sha,"source.stale",doc)
    _head(w,base)


def inspect(reader,w,base,doc,sha,member,component,*,number=None,offset=0,limit=6):
    """Enumerate occurrences, not combinations of equal numbers. Reopen sources even on cache hits."""
    require(number is None or _text(number),"terminal.number","exact pin number")
    require(type(offset) is int and offset>=0 and type(limit) is int and 1<=limit<=BOUND,
            "terminal.page","expected a bounded page")
    state,_,sheet,layout,review=_open(reader,w,base,doc,sha,member,component)
    rows=review["rows"]
    if number is not None:
        rows=[r for r in rows if r["number"]==number]
    require(offset==0 or offset<len(rows),"terminal.page","offset outside this selection")
    total=len(rows)
    _finish(reader,w,state,base,doc,sha)
    return dict(revision=base,doc=doc,sha=sha,ref=sheet["ref"],instance=sheet["placementKey"],
                sheet=sheet["id"],layout=layout["id"],sheetMember=sheet["member"],layoutMember=layout["member"],
                board=sheet["board"],policy=POLICY,number=number,summary=dict(review["summary"]),
                total=total,offset=offset,next=offset+limit if offset+limit<total else None,
                rows=deepcopy(rows[offset:offset+limit]),originalReopened=True,
                portMapping="unknown",direction="unknown",physicalApplicability="unknown",merged=False)


def quote(reader,w,base,doc,sha,member,component,*,sheet_pin,pad,field):
    """The client may select only a typed field on a reproduced path, never a filename or line."""
    from .native_quote import _records
    require(field in ("pin","number","footprint","pad","net") and type(sheet_pin) is str
            and (pad is None or type(pad) is str),"terminal.proof","exact path record required")
    state,data,_,_,review=_open(reader,w,base,doc,sha,member,component)
    rows=[row for row in review["rows"] if row["sheetPin"]==sheet_pin and row.get("pad")==pad]
    require(len(rows)==1 and field in rows[0]["proofs"],"terminal.proof","not a field on this path")
    row=rows[0]
    proof=row["proofs"][field]
    address=proof["archive"],proof["line"]
    try:
        scope,header,fields,raw=_records(data,[address])[address]
    except (BadZipFile,ValueError,TypeError,AttributeError,KeyError,IndexError,RuntimeError) as exc:
        raise Problem("source.locator","terminal row changed") from exc
    require(scope==(proof["scope"],proof["uuid"]) and header["type"]==proof["kind"]
            and header.get("id","")==proof["record"] and header.get("ticket")==proof["ticket"],
            "source.locator","wrong terminal record")
    if field=="pin":
        require(fields.get("partId")==row["part"] and header["id"]==row["pinKey"],"source.locator",field)
    if field=="number":
        require(fields.get("key")=="Pin Number" and fields.get("parentId")==row["pinKey"]
                and fields.get("partId")==row["part"] and fields.get("value")==row["number"],
                "source.locator",field)
    if field=="footprint":
        require(header["id"]==row["padKey"] and fields.get("num")==row["number"],"source.locator",field)
    if field=="pad" and row["net"]:
        require(fields.get("padNet")==row["netName"],"source.locator",field)
    _finish(reader,w,state,base,doc,sha)
    return dict(proof,doc=doc,sha=sha,revision=base,field=field,sheetPin=sheet_pin,pad=pad,text=raw)
