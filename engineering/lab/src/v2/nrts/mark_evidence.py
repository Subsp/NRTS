"""Check unresolved pad labels against same-member, versioned drawing records.

An exact netName on a drawing primitive is a separate observation. Neither
it nor an alternate spelling establishes an electrical assignment or a path.
"""
from collections import Counter
import math
import io
from zipfile import ZipFile, BadZipFile

from . import disagreements, issue_groups, refresh
from .kernel import Problem, require, digest, packed

PRIMITIVES = ("LINE","VIA","ARC","POUR","FILL","POLY","PAD")
KINDS = dict(LINE="线段",VIA="过孔",ARC="圆弧",POUR="铺铜",FILL="填充",POLY="多边形",PAD="焊盘图元")
LIMIT = 240000


def points(kind,obj):
    keys={"LINE":("startX","startY","endX","endY"),"VIA":("centerX","centerY"),
          "COMPONENT":("x","y")}.get(kind)
    if not keys or not obj:
        return None
    values=[obj.get(k) for k in keys]
    if any(type(v) not in (float,int) or abs(v)>10**9 or not math.isfinite(v) for v in values):
        return None
    return values


def observe(raw, allowed, *, cancelled=None, components=None, anchors=None):
    """Input must already be a parsed, size-checked snapshot with verified members.

    Keep the highest edit ticket and then the least client for each original
    primitive ID, as native_facts.read_modern does. Suppress unresolved ties.
    """
    from native_facts import decode, text
    with ZipFile(io.BytesIO(raw)) as z:
        winners={}
        found={}
        no_key=Counter()
        for archive in sorted(n for n in z.namelist() if n.lower().endswith(".epru")):
            current=doc=None
            with io.BufferedReader(z.open(archive),buffer_size=512*1024) as stream:
                for number,line in enumerate(stream,1):
                    if number%256==0:
                        require(not cancelled or not cancelled.is_set(),"folder.cancelled","drawing review")
                    if not line.strip():
                        continue
                    head,sep,payload=line.rstrip(b"\r\n").partition(b"||")
                    h=decode(head)
                    kind=h["type"]
                    if kind=="DOCHEAD":
                        descriptor=decode(payload.removesuffix(b"|"))
                        uid=descriptor.get("uuid")
                        doc=(descriptor.get("docType"),uid)
                        current=uid if descriptor.get("docType")=="PCB" and uid in allowed else None
                        client=text(descriptor.get("client"))
                        continue
                    if anchors and doc and kind in ("COMPONENT","PAD") and doc[0] in ("PCB","FOOTPRINT"):
                        anchors.record(doc,client,h,(archive,number),payload.removesuffix(b"|"))
                    if not current:
                        continue
                    key=h.get("id")
                    if kind=="COMPONENT" and components and (archive,number) in components:
                        owner,record,component=components[archive,number]
                        require(current==owner and key==record,"source.locator","wrong component record")
                        obj=decode(payload.removesuffix(b"|"))
                        if isinstance(obj,dict) and (xy:=points(kind,obj)):
                            found[current,component]=xy
                    if kind not in PRIMITIVES:
                        continue
                    if not isinstance(key,str) or not key:
                        no_key[current]+=1
                        continue
                    ticket=h.get("ticket",0)
                    require(type(ticket) is int and 0<=ticket<2**63,"mark.ticket","invalid drawing ticket")
                    slot=(current,kind,key)
                    rank=(-ticket,client)
                    old=winners.get(slot)
                    if old and rank>old[0]:
                        continue
                    payload=payload.removesuffix(b"|")
                    obj=decode(payload) if payload.strip() else None
                    deleted=obj is None or obj=="" or isinstance(obj,dict) and obj.get("isDelete") is True
                    require(deleted or isinstance(obj,dict),"mark.format","unrecognised drawing record")
                    label=None if deleted else obj.get("netName")
                    layer=None if deleted else obj.get("layerId")
                    if anchors and kind=="LINE" and label==anchors.name and layer==1:
                        anchors.line((archive,number),payload)
                    entry=dict(kind=kind,archive=archive,line=number,lineHash=digest(line),
                               xy=points(kind,None if deleted else obj),
                               layer=layer if type(layer) is int and abs(layer)<=100000 else None)
                    # Do not equate linked geometry across history. Equal-priority
                    # rows with unequal content cannot supply a trusted witness.
                    signature=digest(payload)
                    if old and rank==old[0]:
                        if old[1]!=signature:
                            winners[slot]=(rank,None,None,None)
                        continue
                    winners[slot]=(rank,signature,label,entry)
                    require(len(winners)<=LIMIT,"mark.limit","too many drawing primitives")
    index={uid:dict(records={},unkeyed=no_key[uid],ambiguous=0,
                    centers={u:xy for (owner,u),xy in found.items() if owner==uid})
           for uid in allowed}
    for (uid,kind,_),(_,signature,label,entry) in winners.items():
        if not signature:
            index[uid]["ambiguous"]+=1
        elif isinstance(label,str) and label.strip():
            index[uid]["records"].setdefault(label,[]).append(entry)
    for scope in index.values():
        for records in scope["records"].values():
            records.sort(key=lambda r:(PRIMITIVES.index(r["kind"]),r["archive"],r["line"]))
    return index


def lookup(reader,w,report,item,record,*,cancelled=None,cache=None):
    """Recover a checked label case and one original pad within its exact snapshot."""
    require(item.get("kind")=="native","issue.unsupported","native pad labels only")
    q=disagreements.quote(reader,w,report,item,record)
    cite=item["citations"][record]
    doc=item["doc"]
    rev,state=w.read()
    require(rev==report["revision"],"edit.conflict",rev)
    require(state["bindings"][doc]["ext"]==".epro2","placement.format","modern design required")
    verified=reader.read(w,rev,cite["id"],cite["anchor"])
    ctx=verified["context"]
    require(verified["code"]==issue_groups.CODE and ctx["member"]==item["member"]
            and ctx["nativeKind"]=="PCB" and ctx["nativeKey"][0]=="PCB"
            and issue_groups._label((r["fields"] for r in verified["records"]),cite["id"])==item["name"],
            "issue.snapshot","pad membership or label")
    uid=ctx["nativeKey"][1]
    key=(doc,q["sha"],uid)
    sha,raw=refresh.read(reader.library,reader.key,state,doc)
    require(sha==q["sha"],"source.stale","evidence")
    if cache is not None and key in cache:
        scope=cache[key]
    else:
        try:
            scope=observe(raw,{uid},cancelled=cancelled)[uid]
        except (ValueError,TypeError,KeyError,AttributeError,BadZipFile,OSError) as exc:
            raise Problem("mark.format","invalid drawing record") from exc
        if cache is not None:
            cache.clear()
            cache[key]=scope
    rows=scope["records"].get(item["name"],[])
    hits=Counter(r["kind"] for r in rows)
    examples=[next(r for r in rows if r["kind"]==kind) for kind in PRIMITIVES if kind in hits]
    case=item.get("spelling",[])
    data=dict(doc=doc,sha=sha,member=item["member"],title=item["title"],name=item["name"],
              reason=item["reason"],pads=item["pads"],ref=cite.get("ref"),terminal=cite.get("pin"),
              line=cite["locator"]["line"],archive=cite["locator"]["archive"],lineHash=cite["lineHash"],
              types=dict(hits),examples=examples,alternate=case[0] if len(case)==1 else None,variants=len(case),
              matches=len(rows),unkeyed=scope["unkeyed"],ambiguous=scope["ambiguous"],
              evidenceHash=digest(packed(rows).encode()))
    disagreements.verify(reader,w,report,cancelled)
    return data


def sketch(scope,name=None,*,limit=44000):
    """A bounded, local-only coordinate plot. A point never anchors a terminal.

    Show by exact name only, keeping each layer number and drawing row.
    Rejected ties and unaddressed records remain outside the projection.
    """
    focus=[]
    context=[]
    missed=Counter()
    for label,rows in sorted(scope["records"].items()):
        selected=name is None or label==name
        for r in rows:
            if not r["xy"]:
                if selected:
                    missed[r["kind"]]+=1
                continue
            target=focus if selected else context
            target.append([r["line"],r["layer"],*r["xy"]])
    hidden=max(0,len(focus)+len(context)-limit)
    focus=focus[:limit]
    context=context[:limit-len(focus)]
    return dict(focus=focus,context=context,omitted=hidden,notPlotted=dict(missed),
                incomplete=bool(scope["ambiguous"] or scope["unkeyed"] or hidden))


def by_layout(p,layout,network,component):
    """Reparse the exact native member. Trust no model-supplied positions or text."""
    from .sources import _design_snapshot
    from .dialog.board_review import component as describe
    design=p.design(layout)
    doc,member=design["doc"],design["member"]
    require(p.documents[doc]["ext"]==".epro2","placement.format","modern design required")
    b=p.board_data(layout,"pins",False)
    sha,raw=refresh.read(p.lib,p.key,p.state,doc)
    require(design["sha"]==sha,"source.stale","board")
    package,members=_design_snapshot(raw,doc,True)
    require(package["sha256"]==sha and package["documentId"]==doc,"issue.snapshot","source identity")
    del members
    table={e["id"]:(i,e) for i,e in enumerate(package["entities"])}
    verified={}
    def verify(uid,kind):
        if (uid,kind) in verified:
            return verified[uid,kind]
        require(uid in table,"view.scope","not in original")
        i,entry=table[uid]
        row=next(p.w.source_rows(p.state["sources"][doc],i),None)
        require(row and row["text"]==packed(entry) and entry["kind"]==kind
                and (uid==member or entry.get("nativeMemberRef")==member),
                "issue.snapshot","member witness")
        verified[uid,kind]=entry
        return entry
    header=verify(member,"NativeDesignMember")
    require(header["nativeKind"]=="PCB","view.member","board expected")
    uuid=header["nativeKey"][1]
    selected=None
    net_line=None
    if network:
        key=p.net(layout,network)
        require(key in b.nets,"view.scope","network not in pin projection")
        original=verify(key,"Net")
        selected=original.get("name")
        net_line=original["source"]["recordLine"]
        require(selected and b.nets[key]["name"]==selected and original["nativeKey"]==[uuid,selected],
                "source.locator","network label")
        require(sum(1 for _,e in table.values() if e["kind"]=="Net" and e.get("nativeMemberRef")==member
                    and e.get("name")==selected)==1,"view.conflict","not a unique name")
        owners={r["part"] for r in b.nets[key]["ends"]}
    else:
        owners=set(b.parts)
    first=None
    if component:
        first=p.occurrence(layout,component)
        require(first in owners,"view.scope","component outside selection")
        require(b.visible(first),"agent.connector_hidden","hidden connector")
    ranked=sorted((u for u in b.ranking() if u in owners),key=lambda u:u!=first)
    chosen=ranked[:min(p.view_limit,6)]
    expected={}
    for part in chosen:
        e=verify(part,"Component")
        raw_key=e["nativeKey"]
        require(raw_key[:2]==["PCB",uuid] and len(raw_key)==3,"view.scope","different layout")
        record=e["source"]
        position=(record["archiveMember"],record["recordLine"])
        require(position not in expected,"source.locator","duplicate origin")
        expected[position]=(uuid,raw_key[2],part)
    p.check()
    from .pad_geometry import Anchors
    anchors=Anchors(package,header,original,b.nets[key]["ends"],chosen,verify) if network else None
    scope=observe(raw,{uuid},cancelled=p.stop,components=expected,anchors=anchors)[uuid]
    p.check()
    marks=scope["records"].get(selected,[]) if selected is not None else [
        r for rows in scope["records"].values() for r in rows]
    counts=Counter(m["kind"] for m in marks)
    examples=[next(m for m in marks if m["kind"]==k) for k in PRIMITIVES if k in counts]
    parts=[dict(describe(b,part),xy=scope["centers"].get(part)) for part in chosen]
    plot=sketch(scope,selected)
    landings=anchors.project(marks,plot["focus"]) if anchors else None
    return dict(design,title=b.data["name"],name=selected,reason="declared" if selected else "layout",
                line=net_line,types=dict(counts),matches=len(marks),examples=examples,variants=0,
                unkeyed=scope["unkeyed"],ambiguous=scope["ambiguous"],parts=parts,peers=len(ranked),
                landings=landings,plot=plot)


def by_case(p,case,index):
    coverage,category,uid=p.refs.get(case,"case")
    require(category=="labels","issue.unsupported","native labels only")
    a=p._survey()
    require(coverage==a["coverage"],"issue.stale","different survey")
    item=next((c for c in a["bins"]["labels"] if c["id"]==uid),None)
    require(item is not None and index<len(item["citations"]),"issue.range","missing citation")
    if not hasattr(p,"_mark_cache"):
        p._mark_cache={}
    data=lookup(p.lib.issue_reader(p.key),p.w,a,item,index,cancelled=p.stop,cache=p._mark_cache)
    scope,=p._mark_cache.values()
    data.update(parts=[],peers=0,plot=sketch(scope,item["name"]))
    return data
