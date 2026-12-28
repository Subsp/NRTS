"""Read-only triage of register assertions and unresolved native pad labels.

One question per conflicting declaration key, never per source or per pair of
rows. Context and namesake views may overlap. They are not issue counters.
"""
from collections import Counter,defaultdict
from fractions import Fraction

from . import assembly,issue_groups,ratings,refresh,register_review
from .kernel import Problem,require,digest,packed

POLICY="scoped-disagreement-survey-v1"
BINS=("questions","missing","contexts","namesakes","labels","aligned")
MAX_ARCHIVES=32
MAX_PAD_ISSUES=6000


def _archives(state):
    return Counter(i["source"] for i in state["issues"].values() if i["kind"]==issue_groups.CODE)


def _inputs(reader,state):
    keys=set(register_review.authorized(reader.library,reader.key,state))|_archives(state).keys()
    return {doc:state["bindings"][doc]["sha256"] for doc in sorted(keys)}


def verify(reader,w,report,cancelled=None):
    reader.check(w)
    rev,state=w.read()
    require(rev==report["revision"] and reader.key==report["project"],"investigation.stale",rev)
    inputs=_inputs(reader,state)
    require(report["inputs"]==inputs,"source.stale","comparison scope changed")
    for doc,sha in inputs.items():
        require(cancelled is None or not cancelled.is_set(),"folder.cancelled","cancelled")
        observed,_=refresh.read(reader.library,reader.key,state,doc)
        require(sha==observed,"source.stale",doc)
    reader._current(w,rev)


def _equivalent(c):
    """Only a validated term with the same terminal role can use an exact unit comparison."""
    term=c["property"]
    if c["kind"]!="parameter" or c["invalid"] or term not in ratings.SCHEMA:
        return False
    quantities=set()
    for row in c["citations"]:
        f=row["fields"]
        if ratings.parameter_error(f) or ratings.TERMS.get(f["property"])!=term:
            return False
        unit=f["unit"]
        # All multi-unit roles in the registered schema are lengths or bit counts.
        scale=Fraction(1,1000) if unit=="mm" else 1
        quantities.add(({"mm":"m","位":"bit"}.get(unit,unit),Fraction(f["value"])*scale))
    return len(quantities)==1


def _classify(c):
    if not all(c["scope"].values()):
        return "missing","incomplete_scope"
    if c["status"]=="conflict":
        if _equivalent(c):
            return "aligned","equivalent_quantity"
        # Empty cells or columns supplied by only one row cannot constitute a choice.
        fields=[r["fields"] for r in c["citations"] if not r.get("invalid")]
        different=any(len({row[k] for row in fields if row.get(k)})>1 for k in c["differences"])
        if different:
            return "questions",c["reason"]
        return "missing","incomplete_assertion"
    if c["status"] in ("unresolved","invalid"):
        return "missing",c["reason"]
    if c["status"] in ("same","enriched"):
        return "aligned",c["reason"]
    return "single",c["reason"]


def _distinct_first(rows,key):
    """Show a witness from each competing value or identity before its duplicate sources."""
    seen=set()
    first,other=[],[]
    for row in rows:
        value=key(row)
        if not row.get("invalid") and value and value not in seen:
            first.append(row)
            seen.add(value)
        else:
            other.append(row)
    return first+other


def _registers(result,bins):
    contexts=defaultdict(list)
    names=defaultdict(list)
    counters=Counter()
    for c in result["cases"]:
        mode,reason=_classify(c)
        counters[mode]+=1
        c.update(disposition=mode,assessment=reason)
        # Keep the display, the comparison units and the unmodified literal values together.
        for ref in c["citations"]:
            ref.update(scope=c["scope"],subject=c["subject"],sha=result["inputs"][ref["doc"]])
        if mode=="questions" and c["differences"]:
            field=c["differences"][0]
            c["citations"]=_distinct_first(c["citations"],lambda r:r["fields"].get(field))
        if mode!="single":
            bins[mode].append(dict(kind=c["kind"],name=c["subject"],terminal=c["terminal"],term=c["property"],
                                   scope=c["scope"],fields=c["differences"],reason=reason,
                                   invalid=c["invalid"],citations=c["citations"]))
        if c["subject"]:
            if all(c["scope"].values()):
                contexts[c["kind"],c["subject"],c["terminal"],c["property"]].append(c)
            for label in c["names"]:
                names[c["group"],label].append(c)
    for index,mode in ((contexts,"contexts"),(names,"namesakes")):
        for key,rows in sorted(index.items()):
            if len(rows)<2:
                continue
            distinct=mode=="contexts"
            c=rows[0]
            axes=[k for k in assembly.CONTEXT if len({row["scope"][k] for row in rows})>1] if distinct else []
            if (distinct and not axes) or (not distinct and len({row["subject"] for row in rows})<2):
                continue
            citations=[]
            for row in rows:
                hits=row["citations"]
                citations.extend(r for r in hits if distinct or r["fields"].get("name")==key[1])
            if not distinct and len({r["subject"] for r in citations})<2:
                continue
            citations=_distinct_first(citations,lambda r:assembly.fingerprint(r["scope"]) if distinct else r["subject"])
            bins[mode].append(dict(kind=c["kind"],name=c["subject"] if distinct else key[1],axes=axes,
                             scope=None if distinct else c["scope"],terminal=c["terminal"],term=c["property"],
                             reason="separate_scopes" if distinct else "separate_codes",groups=len(rows),
                             pending=sum(r["disposition"] in ("questions","missing") for r in rows),
                             citations=citations))
    return dict(counters)


def _pads(reader,w,rev,doc,total,check):
    index=issue_groups.Comparisons(reader,w,rev,doc)
    require(len(index.by_id)==total,"issue.snapshot",doc)
    groups=[]
    for key,items in sorted(index.buckets.items()):
        member,label=key
        refs=[]
        title=member_line=None
        # Resolve every pad and owner, not just one representative per label.
        for start in range(0,len(items),issue_groups.REFERENCES):
            check()
            for trace in index._verified(key,items[start:start+issue_groups.REFERENCES]):
                target,ctx=trace["target"],trace["context"]
                if title is None:
                    raw=index.index[1][member][1]["source"]
                    title=ctx.get("title") or "未题名版图"
                    member_line=raw.get("recordLine")
                for ordinal,row in enumerate(trace["records"]):
                    refs.append(dict(id=target["id"],anchor=target["issue"],index=ordinal,doc=doc,
                                     sha=index.sha,locator=dict(archive=row["archive"],line=row["line"]),
                                     part=ctx.get("component"),ref=ctx.get("designator"),pin=ctx.get("terminal"),
                                     pad=ctx["pad"],lineHash=row["sha256"]))
        refs.sort(key=lambda r:(r["locator"]["archive"],r["locator"]["line"],r["id"],r["index"]))
        groups.append(dict(name=label,kind="native",reason=index._definition(key),title=title,member=member,
                           memberLine=member_line,doc=doc,pads=len(items),citations=refs,
                           spelling=index.case_hints(key)))
    return groups


def scan(reader,w,base,*,cancelled=None,progress=None):
    reader.check(w)
    rev,state=w.read()
    require(type(base) is int and rev==base,"edit.conflict",rev)
    docs=_archives(state)
    require(len(docs)<=MAX_ARCHIVES and sum(docs.values())<=MAX_PAD_ISSUES,
            "schedule.size","native survey limit")
    inputs=_inputs(reader,state)
    bins={k:[] for k in BINS}
    def check():
        require(cancelled is None or not cancelled.is_set(),"folder.cancelled","cancelled")
    def report(n):
        check()
        if progress:
            progress(n,len(inputs))
        check()
    registers=register_review.scan(w,rev,lib=reader.library,key=reader.key,cancelled=cancelled,
                                   progress=lambda n,_:report(n))
    counts=_registers(registers,bins)
    unlocated=[]
    for number,doc in enumerate(sorted(docs),1):
        check()
        try:
            groups=_pads(reader,w,rev,doc,docs[doc],check)
        except Problem as e:
            # Never downgrade a changed file, a foreign reader or an integrity error to an advisory.
            if e.code not in ("issue.no_line","issue.ambiguous","issue.pad","issue.label","issue.member","issue.range"):
                raise
            unlocated.append(dict(doc=doc,sha=inputs[doc],reason=e.code,pads=docs[doc]))
        else:
            bins["labels"].extend(groups)
        report(number+len(registers["inputs"]))
    bins["labels"].sort(key=lambda r:(-r["pads"],r["name"],r["doc"],r["memberLine"] or 0,r["member"]))
    for mode,items in bins.items():
        for item in items:
            item["id"]=digest(packed([POLICY,mode,item]).encode())
    count={k:len(rows) for k,rows in bins.items()}
    facts=dict(policy=POLICY,project=reader.key,revision=rev,inputs=inputs,documents=len(inputs),
               padIssues=sum(docs.values()),padsVerified=sum(r["pads"] for r in bins["labels"]),
               registerRows=registers["records"],declarations=len(registers["cases"]),
               disposition=counts,counts=count,unlocated=unlocated,complete=not unlocated,
               otherIssues=len(state["issues"])-sum(docs.values()),readOnly=True,merged=False,
               connectivity="not_established",physicalApplicability="unknown")
    result=dict(facts,bins=bins,coverage=digest(packed([facts,[[r["id"] for r in bins[k]] for k in BINS]]).encode()))
    verify(reader,w,result,cancelled)
    check()
    return result


def quote(reader,w,report,item,index):
    verify(reader,w,report)
    rev=report["revision"]
    require(type(index) is int and 0<=index<len(item["citations"]) and
            any(item==x for k in BINS for x in report["bins"][k]),"issue.stale","unknown declaration")
    ref=item["citations"][index]
    doc=ref["doc"]
    require(doc in report["inputs"] and report["inputs"][doc]==ref["sha"] and
            type(ref["index"]) is int and ref["index"]>=0,"issue.stale","invalid evidence")
    if item["kind"]=="native":
        actual=reader.read(w,rev,ref["id"],ref["anchor"])
        require(actual["target"]["issue"]["doc"]==item["doc"]==doc and
                actual["context"]["pad"]==ref["pad"] and actual["context"]["member"]==item["member"]
                and ref["index"]<len(actual["records"]),"issue.stale",doc)
        row=actual["records"][ref["index"]]
        require(row["sha256"]==ref["lineHash"] and row["line"]==ref["locator"]["line"] and
                row["archive"]==ref["locator"]["archive"],"issue.stale",doc)
        text=row["excerpt"]
        truncated=row["truncated"]
    else:
        state=w.read()[1]
        row,=w.source_rows(state["sources"][doc],ref["index"])
        require(row["fields"]==ref["fields"] and row["locator"]==ref["locator"] and
                assembly.context(row)==ref["scope"] and row["table"]==item["kind"],"issue.stale",doc)
        text,truncated=row["text"],False
    verify(reader,w,report)
    return dict(doc=doc,sha=ref["sha"],locator=ref["locator"],text=text,truncated=truncated)


def page(reader,w,base,category="questions",*,offset=0,limit=4,case=None,coverage=None):
    """A client can page only into this exact replay. Raw document text stays with the source reader."""
    require(category in BINS and type(offset) is int and offset>=0 and type(limit) is int and 1<=limit<=8,
            "page.invalid",offset)
    result=scan(reader,w,base)
    token=result["coverage"]
    require((coverage is None and not offset and case is None) or token==coverage,"issue.stale","coverage")
    bins=result.pop("bins")
    result.pop("inputs")
    unlocated=result.pop("unlocated")
    result["unlocatedDocuments"]=len(unlocated)
    result["unlocatedPads"]=sum(u["pads"] for u in unlocated)
    rows=bins[category]
    if case is not None:
        hit=next((r for r in rows if r["id"]==case),None)
        require(hit is not None,"issue.stale","unknown group")
        rows=hit["citations"]
    require(not offset or offset<len(rows),"page.invalid",offset)
    out=[]
    for r in rows[offset:offset+limit]:
        if case is None:
            record={k:v for k,v in r.items() if k!="citations"}
            record.update(records=len(r["citations"]))
        else:
            record={k:v for k,v in r.items() if k!="fields"}
            if "fields" in r:
                record["fields"]={k:v[:180] for k,v in r["fields"].items()}
                record["truncated"]=any(len(v)>180 for v in r["fields"].values())
        out.append(record)
    return dict(result,category=category,case=case,offset=offset,total=len(rows),results=out,
                next=offset+len(out) if offset+len(out)<len(rows) else None)
