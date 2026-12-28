"""Conservative board-local nominal pad centres, never a connectivity solver.

Use only the active mapped occurrence, its own footprint and an already
verified pin network. Support top-side orthogonal placements. Exact contact
with a same-label top trace endpoint is a drawing witness, never a proof of
physical conduction, copper extent, layer transitions or assembly.
"""
from collections import defaultdict, Counter
from decimal import Decimal
from fractions import Fraction
import json

from .kernel import digest, require


def _number(value):
    if type(value) not in (int, Decimal) or (type(value) is Decimal and not value.is_finite()):
        return None
    if abs(value)>10**9 or type(value) is Decimal and abs(value.as_tuple().exponent)>18:
        return None
    return Fraction(value)


def _point(fields,x,y):
    a,b=_number(fields.get(x)),_number(fields.get(y))
    return None if a is None or b is None else (a,b)


def locate(part,pad):
    """Translate and rotate a nominal centre only. Never assume underside mirroring."""
    if not part or not pad:
        return None,"unverified"
    if any(type(r.get("layerId")) is not int or r["layerId"]!=1 for r in (part,pad)):
        return None,"layer"
    if any(r.get(key) for r in (part,pad) for key in
           ("isDelete","mirror","mirrored","isMirror","flip","transform","scale","rotation","groupId")):
        return None,"transform"
    angle=_number(part.get("angle"))
    if angle is None or angle%90:
        return None,"angle"
    origin=_point(part,"x","y")
    local=_point(pad,"centerX","centerY")
    if origin is None or local is None:
        return None,"coordinates"
    u,v=local
    x,y=[(u,v),(-v,u),(-u,-v),(v,-u)][int(angle%360)//90]
    return (origin[0]+x,origin[1]+y),None


def _fields(payload):
    if not payload.strip():
        return {}
    value=json.loads(payload,parse_float=Decimal)
    return value if isinstance(value,dict) else {}


def _position(source):
    return source["archiveMember"],source["recordLine"]


class Anchors:
    """Keep source addresses for each endpoint. Only a bounded, scoped sample leaves this object."""

    def __init__(self,package,member,net,ends,chosen,verify):
        self.name=net["name"]
        self.watch=set()
        self.active={}
        self.lines={}
        self.pairs=[]
        self.order={uid:i for i,uid in enumerate(chosen)}
        subset=[e for e in ends if e["part"] in self.order]
        self.total=len(subset)
        if len(subset)>4096:
            return
        grouped=defaultdict(list)
        for x in package["facts"]:
            if x.get("nativeMemberRef")!=member["id"]:
                continue
            pred=x["predicate"]
            if pred in ("componentOwnsPad","mapsPinToPad","componentHasPin","padOnNet"):
                a,b=x["subjectRef"],x["objectRef"]
                grouped[(pred,a if pred=="padOnNet" else b)].append(x)
        def unique(predicate,target,owner):
            rows=grouped[predicate,target]
            require(len(rows)==1 and rows[0]["objectRef" if predicate=="padOnNet" else "subjectRef"]==owner,
                    "issue.snapshot","pad or pin provenance")
            return rows[0]
        board=member["nativeKey"][1]
        for e in sorted(subset,key=lambda r:(self.order[r["part"]],r["line"])):
            part=verify(e["part"],"Component")
            pad=verify(e["pad"],"Pad")
            pin=verify(e["pin"],"Pin")
            uid=part["nativeKey"][-1]
            require(pad["nativeKey"][:2]==[board,uid] and pin["nativeKey"][:2]==[board,uid]
                    and pad["terminalLabel"]==pin["number"]==e["number"]
                    and pad["source"]["recordLine"]==e["line"],"issue.snapshot","pin assignment")
            unique("componentOwnsPad",e["pad"],e["part"])
            unique("componentHasPin",e["pin"],e["part"])
            unique("padOnNet",e["pad"],net["id"])
            link=unique("mapsPinToPad",e["pad"],e["pin"])
            foot=[s["rawFields"].get("value") for s in link["sources"]
                  if s["rawFields"].get("key")=="Footprint" and s["rawFields"].get("parentId")==uid]
            anchor=[s for s in link["sources"] if s["rawFields"].get("num")==e["number"]
                    and s["recordId"]==pad["nativeKey"][-1]]
            require(len(foot)==len(anchor)==1 and foot[0],"source.locator","ambiguous footprint")
            origin=("PCB",board,"COMPONENT",uid)
            physical=("FOOTPRINT",foot[0],"PAD",pad["nativeKey"][-1])
            self.watch.update((origin,physical))
            self.pairs.append((e,origin,_position(part["source"]),physical,_position(anchor[0])))

    def record(self,doc,client,head,position,payload):
        key=(doc[0],doc[1],head["type"],head.get("id"))
        if key not in self.watch:
            return
        priority=(-head.get("ticket",0),client)
        current=self.active.get(key)
        if current and current[0]<priority:
            return
        stamp=digest(payload)
        if current and current[0]==priority and current[1]!=stamp:
            self.active[key]=(priority,None,None,None)
            return
        self.active[key]=(priority,stamp,position,_fields(payload))

    def line(self,position,payload):
        row=_fields(payload)
        self.lines[position]=(_point(row,"startX","startY"),_point(row,"endX","endY"))

    def _at(self,key,position):
        row=self.active.get(key)
        return row[3] if row and row[2]==position else None

    def project(self,records,drawn):
        candidates=defaultdict(list)
        counts=Counter()
        if not self.pairs and self.total:
            counts["budget"]=self.total
        visible={tuple(row) for row in drawn if len(row)==6}
        for r in records:
            if r["kind"]!="LINE" or r["layer"]!=1 or not r["xy"] or (r["line"],1,*r["xy"]) not in visible:
                continue
            for xy in set(self.lines.get((r["archive"],r["line"]),())):
                if xy is not None:
                    candidates[xy].append(r)
        grouped=defaultdict(list)
        for end,origin,op,foot,fp in self.pairs:
            part=self._at(origin,op)
            pad=self._at(foot,fp)
            xy,why=locate(part,pad)
            if why:
                counts[why]+=1
            elif pad.get("num")!=end["number"]:
                counts["unverified"]+=1
            elif xy not in candidates:
                counts["no_exact_endpoint"]+=1
            else:
                grouped[xy].append((end,part,fp))
        matches=[]
        for xy,rows in grouped.items():
            if len(rows)!=1:
                counts["coincident"]+=len(rows)
                continue
            e,part,fp=rows[0]
            trace=candidates[xy][0]
            matches.append(dict(id=e["part"],number=e["number"],line=e["line"],pinLine=e["pinLine"],
                                footprintLine=fp[1],footprintArchive=fp[0],angle=int(part["angle"]),
                                traceLine=trace["line"],archive=trace["archive"],traceHash=trace["lineHash"],
                                hits=len(candidates[xy]),xy=list(map(float,xy))))
        matches.sort(key=lambda v:(self.order[v["id"]],v["line"]))
        # First give each visible device a label, then fill any spare places.
        front={}
        for row in matches:
            front.setdefault(row["id"],row)
        chosen=list(front.values())+[r for r in matches if r is not front[r["id"]]]
        return dict(checked=self.total,exact=len(matches),pending=dict(counts),shown=chosen[:8])
