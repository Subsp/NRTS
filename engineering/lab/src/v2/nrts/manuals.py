"""Search pinned handbook statements without creating component identities or operating rules."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from . import datasheet,refresh
from .board_view import _head
from .kernel import Problem,digest,packed,require
from .store import row_count

TYPES=(".txt",".md",".pdf",".docx")
MAX_DOCS=24
MAX_ROWS=24000
MAX_TABLE=1800
DIMENSIONS=datasheet.DIMENSIONS
CATEGORIES={"operating":"推荐工作条件","absolute":"绝对最大额定值"}
CONDITIONS=datasheet.CONDITIONS
BOUNDS={"minimum":"下限","typical":"典型值","maximum":"上限"}
PROOFS=("maker","model","revision","category","columns","data")
ALLOWED={"maker","model","revision","condition","category","property","bound"}


def validate(filters):
    require(isinstance(filters,dict) and filters.keys()<=ALLOWED and
            all(type(v) is str and datasheet._declared(v) for v in filters.values()) and
            ("category" not in filters or filters["category"] in CATEGORIES) and
            ("bound" not in filters or filters["bound"] in BOUNDS),"manual.filter","explicit fields only")
    return dict(filters)


def read(lib,key,w,state,doc):
    """Repeat intake parsing on the current authorized bytes, not text returned by an agent."""
    sha,data=refresh.read(lib,key,state,doc)
    verify_bytes(w,state,doc,sha,data)
    return sha


def verify_bytes(w,state,doc,sha,data):
    require(digest(data)==sha,"manual.snapshot",doc)
    ext=state["bindings"][doc]["ext"]
    require(ext in TYPES,"sheet.snapshot",doc)
    if ext==".docx":
        from .documents import word
        _,_,issues,rows=word(data)
    else:
        from .sources import load_text
        _,_,issues,rows=load_text(data,ext,snapshot=True)
    current=sorted((kind,packed(value)) for kind,_,value in issues if kind.startswith("source."))
    previous=sorted((i["kind"],packed(i["detail"])) for i in state["issues"].values()
                    if i.get("source")==doc and i["kind"].startswith("source.")
                    and i["kind"] not in ("source.changed","source.subject_changed"))
    require(sha==state["bindings"][doc]["sha256"] and current==previous and
            rows==list(w.source_rows(state["sources"][doc])),"manual.snapshot",doc)


def _rows(w,state,key,lib,doc):
    binding=state["bindings"][doc]
    sha=binding["sha256"]
    if lib:
        read(lib,key,w,state,doc)
    try:
        entries,report=datasheet._read(w,state,doc,sha)
    except Problem as exc:
        if exc.code!="word.partial":
            raise
        return [],dict(counts={"word.partial":1},partial=True,blank=0)
    out=[]
    for entry in entries:
        proof={role:ref["index"] for role,ref in zip(PROOFS,[*entry["context"],entry])
               if ref} if len(entry["context"])==5 else {"data":entry["index"]}
        out.append(dict(doc=doc,sha256=sha,index=entry["index"],locator=entry["locator"],proof=proof,
                        **entry["scope"],category=entry["category"],status=entry["status"],
                        **{k:entry[k] for k in ("property","condition","unit","values") if k in entry}))
    require(len(out)<=MAX_TABLE,"manual.budget","too many declarations")
    return out,dict(counts=dict(Counter(e["status"] for e in out)),
                    partial=report["partial"] or any(e["status"]!="parsed" for e in out),
                    blank=len(report["pagesWithoutText"]))


def catalog(w,state,pins,*,lib=None,key=None,check=None):
    """Process at most three documents at a time. Never use the first completed result as the answer."""
    require(w.roots is None and not w.frozen,"access.native","whole workspace required")
    require(isinstance(pins,dict) and 0<len(pins)<=MAX_DOCS,"manual.budget","select 1 to 24 documents")
    total=0
    for doc,sha in pins.items():
        binding=state["bindings"].get(doc,{})
        require(binding.get("snapshot") and binding.get("ext") in TYPES,"sheet.snapshot",doc)
        require(binding["sha256"]==sha,"source.stale",doc)
        total+=row_count(state["sources"][doc])
    require(total<=MAX_ROWS,"manual.budget","select fewer documents")
    rows=[]
    reports={}
    docs=sorted(pins)
    with ThreadPoolExecutor(max_workers=min(3,len(docs)),thread_name_prefix="manual") as pool:
        for start in range(0,len(docs),3):
            if check:
                check()
            batch={doc:pool.submit(_rows,w,state,key,lib,doc) for doc in docs[start:start+3]}
            for doc,task in batch.items():
                entries,reports[doc]=task.result()
                require(len(rows)+len(entries)<=MAX_TABLE,"manual.budget","select fewer declarations")
                rows.extend(entries)
    if check:
        check()
    rivals=defaultdict(list)
    for row in rows:
        if all(row.get(k) for k in ("maker","model","revision","property","condition","category")):
            rivals[datasheet.comparison_key(row,row)].append(row)
    for group in rivals.values():
        if len({r["doc"] for r in group})>1:
            # Equal printed values across files still have separate evidence. Even a unit
            # difference needs its own dimensional check, not an automatic choice.
            unique={(r["unit"],tuple((k,Decimal(v)) for k,v in r["values"].items()))
                    for r in group if r["status"]=="parsed"}
            repeated=len(unique)==1 and all(r["status"]=="parsed" for r in group)
            for row in group:
                row["coinciding"]=len(group)
                row["comparison"]="separate_equal" if repeated else "conflicting"
    if lib:
        # Re-pin all of the files, including files without matches.
        for doc in docs:
            if check:
                check()
            refresh.read(lib,key,state,doc)
    return dict(rows=rows,reports=reports,records=total,documents=len(docs),pins=pins,
                live=bool(lib),fingerprint=digest(packed([pins,reports,rows]).encode()))


def filtered(book,fields):
    fields=validate(fields)
    requested=fields.pop("bound",None)
    found=[]
    terms={k:datasheet.concept(k,v) for k,v in fields.items()}
    for row in book["rows"]:
        if any(datasheet.concept(k,row.get(k))!=v for k,v in terms.items()):
            continue
        tag=row["status"]
        if tag=="parsed":
            if row.get("comparison")=="conflicting":
                tag="conflicting"
            elif requested and requested not in row["values"]:
                tag="bound_missing"
        found.append(dict(row,result=tag))
    return found


def search(w,base,snapshots,filters,offset=0,limit=6):
    """Model Context Protocol clients can inspect pinned statements only, never paths or approval tickets."""
    require(type(offset) is int and offset>=0 and type(limit) is int and 1<=limit<=12,"page.invalid",limit)
    validate(filters)
    rev,state=w.read()
    require(type(base) is int and base==rev,"edit.conflict",rev)
    book=catalog(w,state,snapshots)
    rows=filtered(book,filters)
    _head(w,base)
    return dict(revision=rev,snapshots=snapshots,reopened=False,physicalApplicability="unknown",
                reports=book["reports"],results=rows[offset:offset+limit],count=len(rows),offset=offset,
                more=offset+limit<len(rows),fingerprint=book["fingerprint"])
