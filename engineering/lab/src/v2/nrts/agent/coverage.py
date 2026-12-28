"""Account for unresolved records without creating a new engineering identity.

A repeated label does not imply a net. A page key includes the file, snapshot
and package member. Unlocated rows never disappear from the denominator.
"""
from collections import Counter, defaultdict

from .. import disagreements, issue_groups, issue_sources
from ..kernel import require
from .contract import result, safe_word

PIC = "source.image_unread"
TEXT = "source.no_text"
PAD = issue_groups.CODE
PARENT = ("native.parent_unresolved","native.parent_ambiguous")
TITLES = dict(overview="待核资料", documents="按资料核对", pages="图文缺口",
              pads="待核焊盘 · 按版图", labels="待核焊盘 · 按标注")


def page_key(doc, binding, issue):
    """Use ordinal AND package member; a missing member must not absorb a known one."""
    loc = issue.get("detail") or {}
    page = loc.get("page")
    member = loc.get("member")
    if type(page) is not int or page < 1 or not binding.get("snapshot") or not binding.get("sha256"):
        return None
    if binding.get("ext")==".pptx" and (not isinstance(member,str) or not member):
        return None
    if member is not None and not isinstance(member,str):
        return None
    return doc, binding["sha256"], page, member


def account(issues,bindings,source=None):
    counts = Counter()
    docs = defaultdict(Counter)
    pages = defaultdict(list)
    unlocated = 0
    samples = {}
    for key,issue in sorted(issues.items()):
        doc,kind = issue["source"],issue["kind"]
        if source is not None and doc!=source:
            continue
        counts[kind] += 1
        docs[doc][kind] += 1
        samples.setdefault((doc,kind),key)
        samples.setdefault((None,kind),key)
        if kind in (PIC,TEXT):
            location = page_key(doc, bindings.get(doc,{}), issue)
            if location:
                pages[location].append((key,kind))
            else:
                unlocated += 1
    both = sum({kind for _,kind in values}=={PIC,TEXT} for values in pages.values())
    stats = dict(records=sum(counts.values()),documents=len(docs),kinds=len(counts),
                 padRecords=counts[PAD],parentRecords=sum(counts[k] for k in PARENT),
                 imageReports=counts[PIC],noTextReports=counts[TEXT],uniqueAffectedPages=len(pages),
                 pageOverlap=both,unlocatedPageRecords=unlocated,
                 repeatedOnPage=counts[PIC]+counts[TEXT]-unlocated-len(pages),
                 merged=False,closed=0)
    return stats,counts,docs,pages,samples


def survey_rows(p,a,view,source,design,clues):
    """All raw pad locators have already been checked by the native survey."""
    groups = defaultdict(list)
    for item in a["bins"]["labels"]:
        doc = item["doc"]
        if source is not None and doc!=source:
            continue
        if design and item["member"]!=design["member"]:
            continue
        groups[(doc,a["inputs"][doc],item["member"])].append(item)
    unlocated=sum(row["pads"] for row in a["unlocated"] if source is None or row["doc"]==source)
    require(not (design and unlocated),"issue.no_line","unlocated members in this document")
    pairs = []
    for (doc,sha,member),items in groups.items():
        layout = p.design_ref(doc,sha,member)
        for subset in ([items] if view=="pads" else ([item] for item in items)):
            first = subset[0]
            hints = first.get("spelling",[])
            handle = p.refs.bind("case",a["coverage"],"labels",first["id"])
            row = dict(source=p.source_ref(doc,sha),snapshot=sha[:12],layout=layout,
                       layoutTitle=safe_word(first["title"],p.shared,designator=True),memberLine=first["memberLine"],
                       records=sum(i["pads"] for i in subset),groups=len(subset),
                       ambiguous=sum(i["pads"] for i in subset if i["reason"]=="ambiguous"),
                       caseOnlyHints=sum(i["pads"] for i in subset if i.get("spelling")),
                       singleCaseHints=sum(i["pads"] for i in subset if len(i.get("spelling",[]))==1),
                       example=handle,exampleLine=first["citations"][0]["locator"]["line"])
            if view=="labels":
                row.update(label=safe_word(first["name"],p.shared),definitionsWithDifferentCase=len(hints),
                           firstDefinitionLine=hints[0]["line"] if len(hints)==1 else None,
                           reason=first["reason"])
            local = dict(doc=doc,title=first["title"],literal=first["name"],
                         differentCase=hints[0]["name"] if len(hints)==1 else None)
            pairs.append((row,local))
    pairs.sort(key=lambda r:(-r[0]["records"],r[1]["doc"],r[0]["memberLine"] or 0,
                             r[0]["layout"],r[0]["exampleLine"] or 0,r[0]["example"]))
    filtered = [pair for pair in pairs if not clues or pair[0]["caseOnlyHints"]]
    details = dict(verifiedLayouts=len(groups),verifiedGroups=sum(k["groups"] for k,_ in pairs),
                   locatedPads=sum(k["records"] for k,_ in pairs),unlocatedPads=unlocated,
                   ambiguousPads=sum(k["ambiguous"] for k,_ in pairs),
                   padsWithCaseHint=sum(k["caseOnlyHints"] for k,_ in pairs),
                   padsWithSingleCaseHint=sum(k["singleCaseHints"] for k,_ in pairs),
                   complete=not unlocated,caseHintsOnly=clues,matchingRecords=sum(k["records"] for k,_ in filtered),
                   canInferNet=False,applicability="unknown")
    return filtered,details


def overview(p,view,source,layout,offset,clues):
    require(not layout or view in ("pads","labels"),"agent.arguments","layout for pad views")
    require(not clues or view=="labels","agent.arguments","case hints need individual labels")
    design=p.design(layout) if layout else None
    doc=None
    if source:
        doc,sha=p.refs.get(source,"source")
        p.touch(doc,sha)
    if design:
        require(not doc or doc==design["doc"],"agent.layout","different document")
        doc=design["doc"]
    summary,counts,docs,pages,samples = account(p.state["issues"],p.documents,doc)
    audit = None
    pairs = []
    def origin(key):
        record=p.documents.get(key,{})
        if not record.get("snapshot"):
            return dict(source=None,snapshot=None)
        sha=record["sha256"]
        return dict(source=p.source_ref(key,sha),snapshot=sha[:12])
    def handle(key):
        return p.refs.bind("issue",key)
    if view=="overview":
        for code,n in sorted(counts.items(),key=lambda x:(-x[1],x[0])):
            pairs.append((dict(kind=code,records=n,documents=sum(bool(v[code]) for v in docs.values()),
                               exampleIssue=handle(samples[None,code]),canRereadDesign=code in issue_sources.KINDS),{}))
    elif view=="documents":
        for key,row in sorted(docs.items(),key=lambda x:(-sum(x[1].values()),x[0])):
            main=sorted(row,key=lambda c:(-row[c],c))[0]
            pairs.append((dict(origin(key),records=sum(row.values()),kinds=len(row),leadingKind=main,
                               leadingCount=row[main],exampleIssue=handle(samples[key,main])),dict(doc=key)))
    elif view=="pages":
        for (key,sha,page,member),entries in sorted(pages.items(),key=lambda x:(
                -len({k for _,k in x[1]}),x[0][0],x[0][2],x[0][3] or "")):
            codes = {k for _,k in entries}
            sample=next((k for k,kind in entries if kind==PIC),entries[0][0])
            pairs.append((dict(origin(key),page=page,records=len(entries),imageUnread=PIC in codes,noText=TEXT in codes,
                               exampleIssue=handle(sample),hidden=p.state["issues"][sample]["detail"].get("hidden") is True,
                               canInspectPicture=PIC in codes and p.documents[key]["ext"]==".pptx"),dict(doc=key)))
    else:
        audit = p._survey()
        pairs,details = survey_rows(p,audit,view,doc,design,clues)
        summary.update(details)
        if not design:
            require(details["locatedPads"]+details["unlocatedPads"]==summary["padRecords"],
                    "issue.snapshot","incomplete count")
    limit=max(1,min(6,p.view_limit))
    require(offset==0 or offset<len(pairs),"agent.offset","no such page")
    current=pairs[offset:offset+limit]
    tail=offset+len(current)
    data=dict(summary,view=view,scope="layout" if design else "source" if doc else "all",
              summaryScope="source" if doc else "all",snapshotOnly=audit is None,
              total=len(pairs),next=tail if tail<len(pairs) else None,offset=offset,rows=[r for r,_ in current])
    return result(data,"gap_overview",data=data,locals=[x for _,x in current],audit=audit,
                  document=doc,scale=max((r["records"] for r,_ in pairs),default=0))


def present(d,p,args):
    from ..dialog import gaps
    from ..dialog.scenes import scene
    a=args["audit"]
    if a is not None:
        disagreements.verify(d.lib.issue_reader(d.key),d.w,a)
    info=args["data"]
    view=info["view"]
    rows=[]
    def label(kind):
        return gaps.CATEGORIES.get(kind,gaps.MISC)[0]
    for r,local in zip(info["rows"],args["locals"],strict=True):
        path=d.source_name(local["doc"]) if "doc" in local else ""
        if view=="overview":
            name=label(r["kind"])
            detail=f'{r["documents"]} 份资料 · '+gaps.CATEGORIES.get(r["kind"],gaps.MISC)[1]
        elif view=="documents":
            name=path
            detail=f'{r["kinds"]} 类 · {label(r["leadingKind"])} {r["leadingCount"]} 条'
        elif view=="pages":
            name=path
            detail=f'第 {r["page"]} 页 · '+"、".join(x for x,b in (("图片未读",r["imageUnread"]),
                ("缺可读正文",r["noText"]),("隐藏页",r["hidden"])) if b)
        elif view=="pads":
            name=local["title"]
            detail=f'{path} · {r["groups"]} 组标注'
            if r["caseOnlyHints"]:
                detail+=f' · {r["caseOnlyHints"]} 条有大小写线索'
        else:
            name=local["literal"]
            detail=local["title"]+f' · 示例第 {r["exampleLine"]} 行'
            if local["differentCase"]:
                detail+=f' · 近名定义 {local["differentCase"]} 在第 {r["firstDefinitionLine"]} 行'
            elif r["definitionsWithDifferentCase"]:
                detail+=f' · {r["definitionsWithDifferentCase"]} 个大小写近名'
            else:
                detail+=" · "+("定义歧义" if r["reason"]=="ambiguous" else "缺精确同名定义")
        rows.append(dict(title=name,detail=detail,count=r["records"],snapshot=r.get("snapshot"),path=path))
    note="记录可能指向同一位置 · 未重新读取原件" if a is None else "已重读焊盘标注 · 标注相同或近似均不能证明同网"
    d.view=scene(TITLES[view],note=note,kind="list",omitted=info["total"]-len(rows))
    d.view["gapOverview"]=dict({k:v for k,v in info.items() if k!="rows"},rows=rows,scale=args["scale"],
                              file=d.source_name(args["document"]) if args["document"] else "")
    d.task="C1"
