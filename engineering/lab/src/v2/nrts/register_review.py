"""Compare literal declarations without merging across objects, versions or operating conditions."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import assembly,register_support,registers,refresh,ratings,schedule
from .board_view import _head
from .kernel import require
from .store import row_count

MAX_DOCS=48
MAX_TOTAL=16000
TITLES=dict(object_id="设备编码",parent_id="上级设备",name="名称",model="型号",quantity="数量",
            manufacturer="厂商",component_revision="部件版本",property="参数",unit="单位",value="数值",
            connection_id="连接编号",from_id="起点设备",from_port="起点端口",to_id="终点设备",to_port="终点端口",
            domain="维度",kind="关系类型",circuit="回路类型",from_role="起点用途",to_role="终点用途",
            terminal="端口",item="传输内容",**schedule.END_LABELS)
STATUSES=("conflict","invalid","unresolved","enriched","same","single")


def _identity(row):
    fields=row["fields"]
    if row["table"]=="equipment":
        return "equipment",fields.get("object_id",""),"",""
    if row["table"]=="connection":
        return "connection",fields.get("connection_id",""),"",""
    target=ratings.target(fields)
    if not target:
        return "parameter","","",fields.get("property","")
    prop=fields.get("property","")
    # Same external string can name a wire or an equipment occurrence.
    return "parameter",target[0],target[1] if len(target)==2 else "",ratings.TERMS.get(prop,prop)


def _assess(rows):
    generic=register_support.classify(rows)
    if generic.status=="invalid":
        valid=[r for r in rows if not r[2].get("invalid")]
        if valid and (known:=_assess(valid)).status=="conflict":
            # An erroneous line neither erases a genuine conflict between valid
            # lines nor makes a complementary declaration safe to merge.
            return known
    if generic.status=="conflict" and generic.reason in (
            "incomplete_scope","same_document","no_complete_witness","unknown_fields"):
        return register_support.Finding("unresolved",None,generic.reason,generic.differences)
    if rows[0][2]["table"]!="parameter" or generic.status!="conflict":
        return generic
    # Do not call two terms competing merely because the source column titles
    # differ. Only the confirmed target, role and the original quantity count.
    values={(r["fields"]["value"],r["fields"]["unit"]) for _,_,r in rows}
    if len(values)==1:
        return register_support.Finding("same",None,"same_quantity")
    return register_support.Finding("conflict",None,"quantity_difference",generic.differences)


def _cases(rows):
    buckets=defaultdict(list)
    for doc,index,record in rows:
        scope=assembly.context(record)
        group=assembly.fingerprint(scope)
        key=_identity(record)
        # A blank id must never group arbitrary records together.
        buckets[group,key,(doc,index) if not key[1] else None].append((doc,index,record))
    names=defaultdict(set)
    scopes=defaultdict(set)
    result=[]
    for (group,(kind,uid,terminal,term),missing),records in buckets.items():
        rec=records[0][2]
        scope=assembly.context(rec)
        finding=_assess(records)
        alias=sorted({r["fields"]["name"] for _,_,r in records if kind=="equipment" and r["fields"].get("name")})
        if uid:
            for label in alias:
                names[group,label].add(uid)
            scopes[kind,uid,terminal,term].add(group)
        # A P24/P48 disagreement should be considered before a blank supplier.
        def significance(field):
            explicit={r["fields"][field] for _,_,r in records if r["fields"].get(field)}
            return len(explicit)<2,field!="model",field
        differences=sorted(finding.differences,key=significance)
        case=dict(group=group,scope=scope,kind=kind,subject=uid,terminal=terminal,property=term,names=alias,
                  invalid=sum(bool(r.get("invalid")) for _,_,r in records),
                  status=finding.status,reason=finding.reason,differences=differences,
                  records=len(records),documents=len({d for d,_,_ in records}))
        case["citations"]=[dict(doc=d,index=i,locator=r["locator"],fields=r["fields"],
                                **({"invalid":r["invalid"]} if r.get("invalid") else {}))
                           for d,i,r in records]
        result.append(case)
    for case in result:
        key=case["kind"],case["subject"],case["terminal"],case["property"]
        case["scopes"]=len(scopes.get(key,()))
        case["namesakes"]=max((len(names[case["group"],n]) for n in case["names"]),default=0)
    result.sort(key=lambda c:(STATUSES.index(c["status"]),c["kind"],c["subject"],
                              assembly.title(c["scope"]),c["terminal"],c["property"]))
    return result


def authorized(lib,key,state):
    project=lib.projects[key]
    for doc,b in state["bindings"].items():
        if b.get("schedules") and b.get("snapshot") and (
                not b.get("inboxPath") or project.get("draft") or doc in project.get("review_sources",{})):
            yield doc


def scan(w,base,*,lib=None,key=None,cancelled=None,progress=None):
    """Independent reads followed by a single deterministic classification at the original revision."""
    rev,state=w.read()
    require(w.roots is None and not w.frozen,"access.native","whole workspace required")
    require(type(base) is int and rev==base,"edit.conflict",rev)
    if lib:
        require(lib.workspace(key).path==w.path,"investigation.scope","workspace")
        docs=sorted(authorized(lib,key,state))
    else:
        docs=sorted(k for k,b in state["bindings"].items() if b.get("schedules") and b.get("snapshot"))
    sizes=[row_count(state["sources"][k]) for k in docs]
    require(len(docs)<=MAX_DOCS and sum(sizes)<=MAX_TOTAL and max(sizes,default=0)<=assembly.MAX_INPUT,
            "schedule.size","register comparison")
    inputs={k:state["bindings"][k]["sha256"] for k in docs}

    def check():
        require(cancelled is None or not cancelled.is_set(),"folder.cancelled","cancelled")

    def read_document(doc):
        check()
        block=state["sources"][doc]
        rows=list(w.source_rows(block))
        require(len(rows)==row_count(block),"source.block_integrity",doc)
        if lib:
            sha,data=refresh.read(lib,key,state,doc)
            check()
            require(sha==inputs[doc] and registers.replay(data,state["bindings"][doc]["ext"],doc)==rows,
                    "schedule.snapshot",doc)
        check()
        return [(doc,i,r) for i,r in enumerate(rows) if r.get("table")]

    collected={}
    check()
    if progress:
        progress(0,len(docs))
    # Never share a compiler or mutable proposal between the source readers.
    with ThreadPoolExecutor(max_workers=3,thread_name_prefix="register") as pool:
        pending={pool.submit(read_document,k):k for k in docs}
        try:
            for future in as_completed(pending):
                check()
                collected[pending[future]]=future.result()
                if progress:
                    progress(len(collected),len(docs))
        except BaseException:
            for future in pending:
                future.cancel()
            raise
    data=[row for doc in docs for row in collected[doc]]
    cases=_cases(data)
    if lib:
        for k in docs:
            check()
            refresh.read(lib,key,state,k)
    check()
    _head(w,base)
    counts=dict(Counter(c["status"] for c in cases))
    return dict(invalidGroups=sum(c["invalid"]>0 for c in cases),revision=rev,scope="reopened_files" if lib else "snapshot_only",
                inputs=inputs,records=len(data),cases=cases,counts=counts)


def select(rows,category="",subject=""):
    if category=="namesakes":
        rows=[c for c in rows if c["namesakes"]>1]
    elif category=="contexts":
        rows=[c for c in rows if c["scopes"]>1]
    elif category=="repeated":
        rows=[c for c in rows if c["records"]>1 or c["namesakes"]>1 or c["scopes"]>1]
    elif category=="invalid":
        rows=[c for c in rows if c["invalid"]]
    elif category:
        require(category in STATUSES,"schedule.filter","unknown category")
        rows=[c for c in rows if c["status"]==category]
    if subject:
        rows=[c for c in rows if c["subject"]==subject or subject in c["names"]]
    return rows


def snapshot(w,base,*,category="",subject="",offset=0,limit=8,detail=None,record_offset=0):
    require(type(offset) is int and offset>=0 and type(limit) is int and 1<=limit<=16
            and type(record_offset) is int and record_offset>=0,"schedule.filter","page")
    result=scan(w,base)
    rows=select(result.pop("cases"),category,subject)
    result.update(total=len(rows),offset=offset)
    if detail is None:
        result["results"]=[{k:v if k!="names" else v[:3] for k,v in c.items() if k!="citations"}
                             for c in rows[offset:offset+limit]]
        result["next"]=offset+limit if offset+limit<len(rows) else None
    else:
        # The caller supplies an offset into this exact filtered result at the
        # pinned revision. It is not a system identity or a write token.
        require(type(detail) is int and 0<=detail<len(rows),"schedule.filter","declaration")
        c=rows[detail]
        fields=c["differences"] or (["name","model","component_revision"] if c["kind"]=="equipment"
                  else ["from_id","from_port","to_id","to_port"] if c["kind"]=="connection" else ["property","value","unit"])
        result["declaration"]={k:v for k,v in c.items() if k not in ("citations","names")}
        result["citations"]=[dict(ref,fields={k:ref["fields"].get(k,"")[:160] for k in fields},
                                  truncated=[k for k in fields if len(ref["fields"].get(k,""))>160],
                                  sha256=result["inputs"][ref["doc"]])
                             for ref in c["citations"][record_offset:record_offset+limit]]
        result["record_offset"]=record_offset
        result["next"]=record_offset+limit if record_offset+limit<c["records"] else None
    return result
