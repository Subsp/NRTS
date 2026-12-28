"""Look up occurrences across authorised layout snapshots without inferring identity.

Search results are hints for selecting one design member. They do not establish a
symbol-to-package link or a circuit. The chosen board is independently re-opened
and replayed by the more specific design tools.
"""
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
import json

from .board_view import _head
from .kernel import Problem,digest,packed,require
from .refresh import read
from .terminal_trace import _text

MAX_FILES=64
MAX_ROWS=2_000_000
PAGE=12


@dataclass
class Index:
    members: dict
    by_ref: dict
    networks: dict | None = None


def _check(flag):
    require(flag is None or not flag.is_set(),"folder.cancelled","layout search cancelled")


def _index(w,source,doc,sha,cancelled,*,networks=False):
    members={}
    boards={}
    parent={}
    parts=defaultdict(lambda:defaultdict(list))
    if networks:
        from .layout_inventory import Collector
        collector=Collector(doc,sha)
    for i,row in enumerate(w.source_rows(source)):
        if i%256==0:
            _check(cancelled)
        loc=row["locator"]
        native=loc.get("nativeKey")
        data=None
        if networks:
            data=json.loads(row["text"])
            collector.take(i,row,data)
        if native and native[0] in ("PCB","BOARD"):
            e=data if networks else json.loads(row["text"])
            k=e["id"]
            require(k==loc["entity"] and native==e["nativeKey"] and loc["line"]==e["source"].get("recordLine")
                    and loc["member"]==e["source"]["archiveMember"],"placement.snapshot","occurrence locator")
            if e["kind"]=="Board":
                boards[k]=e.get("title")
            elif e["kind"]=="NativeDesignMember" and e.get("nativeKind")=="PCB":
                require(k not in members,"placement.snapshot","duplicate board")
                members[k]=dict(member=k,name=e.get("title") or native[1],line=loc.get("line"),
                                archive=loc["member"],uuid=native[1],parent=None,parentName=None)
            elif e["kind"]=="Component" and e.get("designator"):
                ref=e["designator"]
                parts[ref.casefold()][e["nativeMemberRef"]].append(dict(id=k,ref=ref,line=loc.get("line")))
        elif loc.get("fact") and "nativeMemberParent" in row["text"]:
            f=data if networks else json.loads(row["text"])
            if f["predicate"]!="nativeMemberParent":
                continue
            key=f["subjectRef"]
            require(f["documentId"]==doc and f["sha256"]==sha and f["validationStatus"]=="verified"
                    and f["factId"]==loc["fact"] and key not in parent,
                    "placement.snapshot","ambiguous parent")
            parent[key]=f["objectRef"]
    for k,m in members.items():
        if k in parent:
            require(parent[k] in boards,"placement.snapshot","unresolved parent")
            m.update(parent=parent[k],parentName=boards[parent[k]])
    require(all(member in members for rows in parts.values() for member in rows),
            "placement.snapshot","part on a different board")
    stats=collector.finish(members,cancelled) if networks else None
    return Index(members,{ref:dict(items) for ref,items in parts.items()},stats)


def _scope(reader,state,source,sha):
    approved={}
    cfg=reader.lib.projects[reader.key]
    for k,b in state["bindings"].items():
        if not b.get("snapshot") or b["ext"] not in (".epro2",".epro"):
            continue
        if b.get("inboxPath"):
            if not cfg["draft"] and k not in cfg.get("review_sources",{}):
                continue
        elif k not in reader.lib.sources:
            continue
        approved[k]=b["sha256"]
    if source is not None:
        require(type(source) is str and source in approved and approved[source]==sha,
                "finder.source","one approved source and its snapshot required")
        return {source:sha}
    require(sha is None,"finder.source","no fingerprint without a source")
    return approved


def _pin(state,docs):
    keys=[]
    size=0
    for doc,sha in sorted(docs.items()):
        src=state["sources"][doc]
        size+=len(src) if isinstance(src,list) else src["count"]
        keys.append((doc,sha,digest(packed(src).encode())))
    require(len(keys)<=MAX_FILES and size<=MAX_ROWS,"finder.limit","narrow search to a file")
    return keys


def _inventory(reader,w,state,base,doc,sha,signature,cancelled,*,networks=False):
    _check(cancelled)
    read(reader.lib,reader.key,state,doc)
    with reader.lock:
        hit=reader._layouts.get(doc)
    key=base,sha,signature
    if hit and hit[0]==key and (not networks or hit[1].networks is not None):
        w.verify_source_blocks(state["sources"][doc])
        return hit[1]
    try:
        index=_index(w,state["sources"][doc],doc,sha,cancelled,**({"networks":True} if networks else {}))
    except (ValueError,KeyError,IndexError,TypeError,AttributeError) as exc:
        raise Problem("placement.snapshot","invalid snapshot index") from exc
    _check(cancelled)
    with reader.lock:
        if len(reader._layouts)>=MAX_FILES and doc not in reader._layouts:
            reader._layouts.clear()
        present=reader._layouts.get(doc)
        # A concurrent reference-only lookup should not evict a richer index.
        if not present or present[0]!=key or networks or present[1].networks is None:
            reader._layouts[doc]=(key,index)
    return index


def _entry(index,member,refs,doc,sha,ext):
    hits=[]
    for ref in refs:
        access=index.by_ref[ref.casefold()][member]
        hits.append(dict(query=ref,count=len(access),unique=access[0] if len(access)==1 else None))
    return dict(index.members[member],doc=doc,sha=sha,ext=ext,occurrences=hits,
                uniqueWithinLayout=all(v["unique"] is not None for v in hits))


def find(reader,w,base,designators,*,source=None,sha=None,member_name=None,offset=0,limit=6,
         cancelled=None,progress=None,all_results=False):
    """Return only layouts containing *every* exact reference, never a cross-layout union."""
    reader.check(w)
    require(type(base) is int and base>=0,"edit.conflict","expected revision")
    require(type(designators) is list and 1<=len(designators)<=2 and all(_text(t) for t in designators)
            and len({r.casefold() for r in designators})==len(designators),
            "finder.query","one or two distinct references")
    require(member_name is None or _text(member_name),"finder.query","literal member name")
    require(type(offset) is int and offset>=0 and type(limit) is int and 1<=limit<=PAGE,
            "finder.page","invalid page")
    rev,state=w.read()
    require(rev==base,"edit.conflict",rev)
    docs=_scope(reader,state,source,sha)
    keys=_pin(state,docs)
    rows=[]
    counts=[0]*len(designators)
    scanned=0
    if progress:
        progress(0,len(keys))
    for done,(doc,hash_value,signature) in enumerate(keys,1):
        index=_inventory(reader,w,state,base,doc,hash_value,signature,cancelled)
        candidates=set(index.members)
        if member_name is not None:
            candidates={k for k in candidates if index.members[k]["name"].casefold()==member_name.casefold()}
        scanned+=len(candidates)
        found=set(candidates)
        for i,ref in enumerate(designators):
            occurrences=index.by_ref.get(ref.casefold(),{})
            counts[i]+=len(candidates.intersection(occurrences))
            found.intersection_update(occurrences)
        for k in found:
            rows.append(_entry(index,k,designators,doc,hash_value,state["bindings"][doc]["ext"]))
        if progress:
            progress(done,len(keys))
    rows.sort(key=lambda r:(r["doc"],r["archive"],r["line"] or 0,r["member"]))
    _check(cancelled)
    # A replacement while another file was being scanned invalidates the choice set.
    for doc in docs:
        read(reader.lib,reader.key,state,doc)
        w.verify_source_blocks(state["sources"][doc])
        _check(cancelled)
    _head(w,base)
    require(offset==0 or offset<len(rows),"finder.page","no such group")
    if all_results:
        require(len(rows)<=512,"finder.limit","narrow search to a file")
        limit=len(rows)
    return dict(revision=base,documents=docs,coverage=digest(packed(keys).encode()),layouts=scanned,counts=counts,refs=list(designators),
                total=len(rows),offset=offset,next=offset+limit if offset+limit<len(rows) else None,
                rows=deepcopy(rows[offset:offset+limit]),scope="approved_snapshots",
                layoutFilter=member_name,readOnly=True,identity="unresolved",direction="unknown")


def verify(reader,w,result,*,cancelled=None):
    """Revalidate every file that contributed to a page, including negative searches."""
    reader.check(w)
    rev,state=w.read()
    require(rev==result["revision"],"edit.conflict",rev)
    if "layoutScope" in result:
        scope=result["layoutScope"]
        require(_scope(reader,state,scope["source"],scope["sha"])==result["documents"],
                "finder.source","authorisation changed")
    require(digest(packed(_pin(state,result["documents"])).encode())==result["coverage"],
            "placement.snapshot","layout scope changed")
    for doc,sha in result["documents"].items():
        _check(cancelled)
        require(read(reader.lib,reader.key,state,doc)[0]==sha,"source.stale",doc)
        w.verify_source_blocks(state["sources"][doc])
    _head(w,rev)
