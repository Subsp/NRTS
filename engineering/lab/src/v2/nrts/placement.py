"""Cross-reference design occurrences using the archive's own per-board placement key.

A schematic occurrence and a board occurrence keep distinct identities. No system
port, terminal, physical installation, inter-board connection or version follows.
"""
from collections import Counter,defaultdict
from io import BytesIO
from pathlib import Path
from threading import Lock
from zipfile import ZipFile,BadZipFile
import sys

from .board_view import _head
from .kernel import Problem,digest,packed,require
from .refresh import read
from .sources import guard_archive


KEY="Unique ID"
LIMIT=240*1024**2
POLICY="same_snapshot_board_placement_device_symbol_footprint_v1"
SHEET="SCH_PAGE"
LAYOUT="PCB"


def _valid(value):
    return (type(value) is str and 0<len(value)<=192 and value.strip()==value
            and all(ch.isprintable() for ch in value) and value.casefold() not in
            {"?","-","null","undefined","none","n/a","unknown","待定","未知","0"})


def _place(kind,uid,record):
    return dict(scope=kind,uuid=uid,archive=record.archive,line=record.line,
                record=record.key,ticket=record.ticket if record.has_ticket else None)


def _attributes(member,active_rows):
    # Read all active declarations before assessing uniqueness. A duplicate
    # competing with an empty declaration is not a unique declaration.
    by_owner=defaultdict(lambda:defaultdict(list))
    for row in active_rows(member,"ATTR"):
        fields=row.fields
        parent=fields.get("parentId")
        kind=fields.get("key")
        if type(parent) is str and kind in (KEY,"Designator","Device","Symbol","Footprint"):
            by_owner[parent][kind].append(row)
    return by_owner


def _single(items):
    if len(items)==1:
        v=items[0].fields.get("value")
        if _valid(v):
            return v


def _item(m,row,fields,component,board,chain):
    def where(rec):
        return _place(m.kind,m.uid,rec)
    attr=fields[KEY]
    nested=row.fields.get("attrs")
    inline=type(nested) is dict and KEY in nested
    token=nested[KEY] if inline else None
    keys=[r.fields.get("value") for r in attr]+([token] if inline else [])
    key=(_single(attr) if m.kind==SHEET and not inline else
         token if m.kind==LAYOUT and not attr and _valid(token) else None)
    role="Symbol" if m.kind==SHEET else "Footprint"
    proofs=dict(placement=where(row))
    if key:
        proofs["key"]=where(row if inline else attr[0])
    for name,tag in (("Designator","designation"),("Device","device"),(role,"libraryPart")):
        if _single(fields[name]):
            proofs[tag]=where(fields[name][0])
    result=dict(id=component["id"],member=component["nativeMemberRef"],kind=m.kind,memberName=m.title,
                nativeKey=component["nativeKey"],board=board,chain=chain,placementKey=key,
                ref=_single(fields["Designator"]),device=_single(fields["Device"]),
                libraryPart=_single(fields[role]),keyClaims=len(keys),proofs=proofs)
    return result,{v for v in keys if _valid(v)}


def _tree(facts,refs,members):
    parent={}
    for record in facts.facts:
        if record["predicate"]=="nativeMemberParent":
            parent[record["subjectRef"]]=(record["objectRef"],record["factId"])
    inverse={ref:k for k,ref in refs.items()}
    chains={}
    for key,ref in refs.items():
        if key[0] not in (LAYOUT,SHEET):
            continue
        here=ref
        hops=[]
        for kind in ((SHEET,"SCH","BOARD") if key[0]==SHEET else (LAYOUT,"BOARD")):
            if not here or inverse[here][0]!=kind:
                break
            m=members[inverse[here]]
            target,fact=parent.get(here,(None,None))
            hops.append(dict(id=here,kind=kind,name=m.title,uuid=m.uid,parentFact=fact,
                             heading=_place(kind,m.uid,m.heading),
                             parents=[_place(kind,m.uid,r) for _,_,r in m.parents][:4],
                             parentDeclarations=len(m.parents)))
            here=target
        chains[ref]=hops
    return chains


def _compare_rows(w,source,facts,*,positions=None,connectors=None):
    """Every reproduced placement and ownership fact must equal the pinned fact, including its source."""
    canonical={x["id"]:x for x in facts.entities}
    subset={x["factId"]:x for x in facts.facts}
    seen=set()
    for index,row in enumerate(w.source_rows(source)):
        loc=row["locator"]
        key=loc.get("entity",loc.get("fact"))
        if key in canonical:
            entry=canonical[key]
            s=entry["source"]
            expected=dict(member=s["archiveMember"],line=s.get("recordLine"),nativeKey=entry["nativeKey"],entity=key)
        elif key in subset:
            entry=subset[key]
            expected=dict(fact=key)
        else:
            continue
        require(key not in seen and loc==expected and row["text"]==packed(entry),"placement.snapshot",index)
        seen.add(key)
        if positions is not None and key in canonical:
            positions[key]=index
        if connectors is not None and key in canonical and row.get("display",{}).get("connector"):
            connectors.add(key)
    require(len(seen)==len(canonical)+len(subset),"placement.snapshot","missing ownership fact")


def _members(data):
    guard_archive(data,LIMIT)
    legacy=str(Path(__file__).resolve().parents[2]/"智能体")
    if legacy not in sys.path:
        sys.path.insert(0,legacy)
    from native_facts import read_modern,decode
    with ZipFile(BytesIO(data)) as z:
        names=sorted(n for n in z.namelist() if n.lower().endswith(".epru"))
        require(z.namelist().count("project2.json")==1 and names and len(set(names))==len(names),
                "placement.format","one modern project required")
        decode(z.read("project2.json"))
        return read_modern(z,names)


def _parse(data,doc,w,source,*,members=None):
    if members is None:
        members=_members(data)
    from native_facts import Facts,emit_members,emit_components,active_rows
    facts=Facts("local",doc,data,"epro2","project2.json")
    refs=emit_members(facts,members)
    chains=_tree(facts,refs,members)
    items={}
    keys=defaultdict(lambda:defaultdict(set))
    for native,ref in refs.items():
        m=members[native]
        if m.kind not in (SHEET,LAYOUT):
            continue
        chain=chains[ref]
        board=chain[-1]["id"] if chain and chain[-1]["kind"]=="BOARD" else None
        attributes=_attributes(m,active_rows)
        start=len(facts.entities)
        emit_components(facts,m,ref)
        entities={c["nativeKey"][-1]:c for c in facts.entities[start:]}
        for row in active_rows(m,"COMPONENT"):
            if not row.key or row.key not in entities:
                continue
            item,claims=_item(m,row,attributes[row.key],entities[row.key],board,chain)
            items[item["id"]]=item
            if board:
                # A layout collision counts even for an item with another bad field.
                for claim in claims:
                    keys[board,claim][m.kind].add(item["id"])
    _compare_rows(w,source,facts)
    library={}
    for (kind,uid),m in members.items():
        if kind!="DEVICE" or m.deleted:
            continue
        rows=active_rows(m,"META")
        if len(rows)!=1:
            continue
        fields=rows[0].fields
        symbol,foot=fields.get("Symbol"),fields.get("Footprint")
        if not all(_valid(code) and (k,code) in members and not members[k,code].deleted
                   for k,code in (("SYMBOL",symbol),("FOOTPRINT",foot))):
            continue
        library[uid]=dict(device=uid,symbol=symbol,footprint=foot,model=m.title,
                          proof=_place(kind,uid,rows[0]))
    return Index(items,keys,library)


class Index:
    def __init__(self,items,keys,library):
        self.items,self.keys,self.library=items,keys,library

    def assess(self,uid):
        require(type(uid) is str and uid in self.items,"placement.target","component in this snapshot")
        source=self.items[uid]
        board,token=source["board"],source["placementKey"]
        result=dict(selected=source,peer=None,library=None,counts=None,policy=POLICY,alignment="unverified",
                    physicalApplicability="unknown",portMapping="unknown",terminalMapping="unknown",
                    connection="unknown",direction="unknown",merged=False)

        def reject(code):
            return dict(result,reason=code)
        if not board:
            return reject("missing_board")
        if not token:
            return reject("ambiguous_key" if source["keyClaims"]>1 else "missing_key")
        group=self.keys[board,token]
        left,right=group.get(SHEET,set()),group.get(LAYOUT,set())
        result["counts"]=dict(schematic=len(left),layout=len(right))
        if len(left)>1 or len(right)>1:
            return reject("multiple_occurrences")
        if not left or not right:
            return reject("no_peer")
        a,b=self.items[next(iter(left))],self.items[next(iter(right))]
        if a["placementKey"]!=token or b["placementKey"]!=token:
            return reject("ambiguous_key")
        if not a["ref"] or a["ref"]!=b["ref"]:
            return reject("designation_mismatch")
        if not a["device"] or a["device"]!=b["device"]:
            return reject("device_mismatch")
        library=self.library.get(a["device"])
        if not library or (a["libraryPart"],b["libraryPart"])!=(library["symbol"],library["footprint"]):
            return reject("library_mismatch")
        return dict(result,peer=b if source is a else a,library=library,alignment="corroborated",reason=None)


class Reader:
    """One approved workspace, one reproducible index. Never take a filename from an agent."""
    def __init__(self,lib,key):
        self.lib,self.key=lib,key
        self._index=self._pin=self._terminals=self._segments=None
        self._layouts={}
        self.lock=Lock()

    def navigation_reader(self,base):
        """Retain only locator hints, never a selected board, placement or proof.

        Entries are published once, and layout_finder returns detached copies.
        Even a hit must check the authorised bytes, block hashes and revision.
        Don't stall a new navigation behind a cancelled reader.
        """
        fresh=Reader(self.lib,self.key)
        if self.lock.acquire(blocking=False):
            try:
                fresh._layouts={k:v for k,v in self._layouts.items() if v[0][0]==base}
            finally:
                self.lock.release()
        return fresh

    def check(self,w):
        require(self.lib and w.roots is None and not w.frozen and w.read_only
                and self.lib.workspace(self.key).path==w.path,"investigation.scope","placement catalog")

    def _open(self,w,base,doc,sha):
        self.check(w)
        rev,state=w.read()
        require(type(base) is int and rev==base,"edit.conflict",rev)
        require(type(doc) is str and doc in state["bindings"] and doc in state["sources"],
                "placement.target","approved source ID")
        b=state["bindings"][doc]
        require(b.get("snapshot") and sha==b["sha256"],"source.stale",doc)
        require(b["ext"]==".epro2","placement.format","modern placement keys required")
        _,data=read(self.lib,self.key,state,doc)
        source=state["sources"][doc]
        pin=(base,doc,sha,digest(packed(source).encode()))
        with self.lock:
            if pin!=self._pin:
                try:
                    built=_parse(data,doc,w,source)
                except (BadZipFile,ValueError,TypeError,AttributeError,KeyError,IndexError,RuntimeError) as exc:
                    raise Problem("placement.snapshot","native placement cannot be reproduced") from exc
                self._pin,self._index=pin,built
                self._terminals=self._segments=None
            else:
                w.verify_source_blocks(source)
            index=self._index
        _head(w,base)
        return state,data,index

    def inspect(self,w,base,doc,sha,member,component):
        return self.inspect_many(w,base,doc,sha,[(member,component)])[0]

    def inspect_many(self,w,base,doc,sha,targets):
        """Batch one file at one immutable revision, never carry a verdict between calls."""
        from copy import deepcopy
        require(type(targets) is list and 1<=len(targets)<=64,"placement.target","expected 1 to 64 occurrences")
        state,_,index=self._open(w,base,doc,sha)
        rows=[]
        for member,component in targets:
            info=index.assess(component)
            require(info["selected"]["member"]==member,"placement.target","wrong design member")
            rows.append(dict(deepcopy(info),doc=doc,sha=sha,revision=base,originalReopened=True))
        require(read(self.lib,self.key,state,doc)[0]==sha,"source.stale",doc)
        _head(w,base)
        return rows

    def quote(self,w,base,doc,sha,member,component,side,field):
        """Only an inspected record may be read. Actual archive paths are resolved here."""
        from .native_quote import _records
        state,data,index=self._open(w,base,doc,sha)
        info=index.assess(component)
        require(info["selected"]["member"]==member and side in ("selected","peer","library") and info[side],
                "placement.target","not on this placement")
        item=info[side]
        if side=="library":
            require(field=="model","source.locator","device entry")
            proof=item["proof"]
        elif field in ("parent","schematicParent","board"):
            chain=item["chain"]
            pos={"parent":0,"schematicParent":1,"board":len(chain)-1}[field]
            require(item["board"] and (field!="schematicParent" or item["kind"]==SHEET),
                    "source.locator","no owner record")
            branch=chain[pos]
            require(field=="board" or branch["parentDeclarations"]==1,"source.locator","nonunique owner evidence")
            proof=branch["heading"] if field=="board" else branch["parents"][0]
        else:
            require(type(field) is str and field in item["proofs"],"source.locator","placement proof")
            proof=item["proofs"][field]
        where=proof["archive"],proof["line"]
        try:
            scope,h,_,raw=_records(data,[where])[where]
        except (BadZipFile,ValueError,TypeError,AttributeError,KeyError,IndexError,RuntimeError) as exc:
            raise Problem("source.locator","placement proof changed") from exc
        expected=("DOCHEAD" if field=="board" else "META" if field in ("parent","schematicParent","model")
                  else "COMPONENT" if field=="placement" or field=="key" and item["kind"]==LAYOUT else "ATTR")
        require(scope==(proof["scope"],proof["uuid"]) and h["type"]==expected
                and (expected=="DOCHEAD" or h.get("id","")==proof["record"])
                and h.get("ticket")==proof["ticket"],"source.locator","wrong placement record")
        require(read(self.lib,self.key,state,doc)[0]==sha,"source.stale",doc)
        _head(w,base)
        return dict(proof,doc=doc,sha=sha,revision=base,side=side,field=field,text=raw)

    def summary(self,w,base,doc,sha):
        state,_,index=self._open(w,base,doc,sha)
        counts,groups=Counter(),set()
        for uid,item in index.items.items():
            result=index.assess(uid)
            counts[item["kind"],result["reason"] or "corroborated"]+=1
            if result["peer"]:
                groups.add((item["board"],item["placementKey"]))
        require(read(self.lib,self.key,state,doc)[0]==sha,"source.stale",doc)
        _head(w,base)
        return dict(doc=doc,sha=sha,revision=base,originalReopened=True,pairs=len(groups),
                    counts={side:{k:n for (s,k),n in counts.items() if s==side} for side in (SHEET,LAYOUT)},
                    policy=POLICY,portMapping="unknown",physicalApplicability="unknown")


def inspect_references(reader,w,base,bindings,book,ids,*,citations=None,check=None,touch=None):
    """Use only cited occurrences. A port name or refdes is never a match key."""
    from .correspondence import inspect_ports
    data=inspect_ports(w,base,ids,library=reader.lib,key=reader.key,_index=citations)
    groups=defaultdict(list)
    results=[]
    for info in data["ports"]:
        uid=info["port"]
        found=info["occurrences"]
        entry=dict(title=book.path(uid,2),port=uid)
        results.append(entry)
        for x in found:
            if touch and x["checked"]:
                touch(x["doc"],x["sha"])
        if info["error"] or info["errors"] or info["next"] is not None:
            entry.update(reason="source_limit")
        elif not found:
            entry.update(reason="no_reference")
        elif bindings[found[0]["doc"]]["ext"]!=".epro2":
            entry.update(reason="legacy")
        else:
            require(all(x["checked"] for x in found),"source.stale","unconfirmed occurrence")
            groups[found[0]["doc"],found[0]["sha"]].append((entry,found))
    for (doc,sha),group in groups.items():
        if check:
            check()
        rows=reader.inspect_many(w,base,doc,sha,[(refs[0]["member"],refs[0]["component"]) for _,refs in group])
        for row,(entry,found) in zip(rows,group,strict=True):
            allowed={(o["member"],o["id"]) for o in (row["selected"],row.get("peer")) if o}
            if any((x["doc"],x["sha"])!=(doc,sha) or (x["member"],x["component"]) not in allowed for x in found):
                entry.update(reason="mixed")
            else:
                entry.update(row)
    return results
