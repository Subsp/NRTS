"""Prioritise authorised layouts by verifiable multi-component nets.

Per-layout counts refer only to the same pin projection that can be opened
in the workbench. A shared net is counted once regardless of fanout. An
empty projection is never a reason to remove a source or reject a design.
"""
from collections import Counter,defaultdict
from copy import deepcopy

from . import board_view,layout,layout_finder as finder
from .kernel import digest,packed,require


def summary(view):
    """Only a library classification from this file can fold a connector."""
    hidden={v["id"] for v in view["components"] if v["label"].get("connector")}
    complete=set()
    visible=set()
    visible_nets=0
    for network in view["nets"]:
        owners={e["part"] for e in network["ends"]}
        complete.update(owners)
        remaining=owners-hidden
        if len(remaining)>=2:
            visible_nets+=1
            visible.update(remaining)
    count=len(view["nets"])
    excluded=view["reasons"]
    return dict(verified=count,joined=len(complete),visible=visible_nets,visibleJoined=len(visible),
                folded=count-visible_nets,connectors=len(hidden),components=len(view["components"]),
                catalogFolds=sum(p["label"].get("foldBasis")=="same_file_catalog" for p in view["components"]),
                unassignedComponents=view["unassignedComponents"],
                pads=view["pads"],orphanPads=view["orphanPads"],standalonePads=view["standalonePads"],unconnected=view["unconnected"],
                incomplete=excluded.get("incomplete",0),single=excluded.get("single",0),
                empty=excluded.get("empty",0))


def whole_check(row,native,paths):
    """First failing structural check in _prepare order. No compilation or authority to write."""
    file,package=layout.layout_target(row["doc"],["PCB",row["uuid"]])
    nets=sum(row[k] for k in ("verified","single","empty","incomplete"))
    items=row["components"]+row["pads"]+nets
    issues=[]
    if not row["parent"]:
        issues.append("layout.parent")
    if file in native or package in paths:
        issues.append("layout.exists")
    if not layout.within_budget(row["components"],row["pads"],nets):
        issues.append("layout.size")
    if row["unassignedComponents"] or row["orphanPads"]:
        issues.append("layout.incomplete")
    return dict(items=items,nets=nets,limit=layout.MAX_LAYOUT_ITEMS,first=issues[0] if issues else None,
                blockers=issues,compiled=False)


class Collector:
    """One decode pass per file. Keep only the operands needed by board_view."""
    def __init__(self,doc,sha):
        self.doc,self.sha=doc,sha
        self.boards={}
        self.entities=defaultdict(dict)
        self.facts=defaultdict(lambda:defaultdict(list))
        self.display=defaultdict(dict)

    def take(self,i,row,e):
        loc=row["locator"]
        member=e.get("nativeMemberRef")
        kind=e.get("kind")
        if kind:
            key=e["id"]
            if kind=="Board":
                require(key not in self.boards,"view.duplicate",key)
                self.boards[key]=dict(kind=kind,title=e.get("title"))
                return
            if kind=="NativeDesignMember":
                if e["nativeKind"]!="PCB":
                    return
                member=key
                item=e
            elif member and kind in ("Component","Pad","Pin","Net"):
                item={k:e[k] for k in ("kind","name","number","terminalLabel","designator") if k in e}
                if kind=="Pad":
                    item["nativeKey"]=e["nativeKey"]
            else:
                return
            require(loc["entity"]==key and e["nativeKey"]==loc["nativeKey"] and
                    e["source"].get("recordLine")==loc.get("line") and e["source"]["archiveMember"]==loc["member"],
                    "placement.snapshot","layout record locator")
            require(key not in self.entities[member],"view.duplicate",key)
            self.entities[member][key]=item
            self.display[member][key]=dict(index=i,line=loc.get("line"),label=row.get("display",{}))
        elif member:
            require(e["documentId"]==self.doc and e["sha256"]==self.sha and
                    e["validationStatus"]=="verified" and e["factId"]==loc["fact"],"view.unverified",i)
            self.facts[member][e["predicate"]].append((e["subjectRef"],e["objectRef"],i))

    def finish(self,members,cancelled):
        stats={}
        for key,board in members.items():
            finder._check(cancelled)
            entities=self.entities.pop(key,{})
            require(entities.keys().isdisjoint(self.boards),"view.duplicate",key)
            entities.update(self.boards)
            view=board_view._projection(entities,self.display.pop(key,{}),
                                        self.facts.pop(key,defaultdict(list)),key)
            require(view["name"]==board["name"] and view["archive"]==board["archive"]
                    and view["parent"]==board["parentName"] and view["boardRef"]==board["parent"],"placement.snapshot","layout scope")
            stats[key]=summary(view)
        return stats


def metric(row,include):
    return (row["verified"],row["joined"]) if include else (row["visible"],row["visibleJoined"])


def select(rows,include,mode):
    """Reversible filters never remove the underlying records."""
    require(type(include) is bool and mode in ("all","linked","other","unassigned","eligible","blocked"),
            "finder.filter","unknown layout filter")
    kept=[]
    for row in rows:
        n,_=metric(row,include)
        if (mode=="linked" and not n or mode=="other" and n or mode=="unassigned" and row["parent"]
                or mode=="eligible" and row["whole"]["first"] or mode=="blocked" and not row["whole"]["first"]):
            continue
        kept.append(row)
    return sorted(kept,key=lambda r:(-metric(r,include)[0],-metric(r,include)[1],
                  r["doc"],r["archive"],r["line"] or 0,r["member"]))


def scan(reader,w,base,*,source=None,sha=None,include=False,mode="all",offset=0,limit=6,
         cancelled=None,progress=None,all_results=False,layout_title=None,same_titles_only=False):
    reader.check(w)
    require(type(base) is int and base>=0,"edit.conflict","expected revision")
    require(type(offset) is int and offset>=0 and type(limit) is int and 1<=limit<=finder.PAGE,
            "finder.page","invalid page")
    select([],include,mode)
    rev,state=w.read()
    require(rev==base,"edit.conflict",rev)
    docs=finder._scope(reader,state,source,sha)
    keys=finder._pin(state,docs)
    rows=[]
    paths={e["path"] for e in state["items"].values()}
    empty_files=0
    if progress:
        progress(0,len(keys))
    for done,(doc,file_sha,signature) in enumerate(keys,1):
        index=finder._inventory(reader,w,state,base,doc,file_sha,signature,cancelled,networks=True)
        if not index.members:
            empty_files+=1
        for k,member in index.members.items():
            row=dict(member,doc=doc,sha=file_sha,**index.networks[k])
            row["whole"]=whole_check(row,state.get("native",{}),paths)
            rows.append(row)
        if progress:
            progress(done,len(keys))
    finder._check(cancelled)
    require(type(same_titles_only) is bool and
            (layout_title is None or type(layout_title) is str and layout_title.strip()),
            "finder.filter","expected an exact layout title")
    titles=Counter(r["name"] for r in rows if r["name"]!=r["uuid"])
    for r in rows:
        r["titleCount"]=titles[r["name"]] if r["name"]!=r["uuid"] else 0
    chosen=[r for r in select(rows,include,mode)
            if (layout_title is None or r["titleCount"] and r["name"]==layout_title)
            and (not same_titles_only or r["titleCount"]>1)]
    require(offset==0 or offset<len(chosen),"finder.page","no such group")
    if all_results:
        require(len(rows)<=512,"finder.limit","narrow to one file")
        limit=len(chosen)
    result=dict(revision=base,documents=docs,coverage=digest(packed(keys).encode()),
                layoutScope=dict(source=source,sha=sha),layouts=len(rows),filesWithoutLayouts=empty_files,
                repeatedTitleGroups=sum(n>1 for n in titles.values()),
                repeatedTitleMembers=sum(n for n in titles.values() if n>1),
                # Legacy default across the inventory, even when showing connectors.
                withVisibleNets=sum(bool(row["visible"]) for row in rows),
                withNetsInView=sum(bool(metric(r,include)[0]) for r in rows),
                connectorOnly=sum(not row["visible"] and bool(row["verified"]) for row in rows),
                withoutVerifiedNets=sum(not row["verified"] for row in rows),
                wholeEligible=sum(not r["whole"]["first"] for r in rows),
                wholeBlocked=dict(Counter(r["whole"]["first"] for r in rows if r["whole"]["first"])),
                missingParents=sum(not row["parent"] for row in rows),
                withIncompleteNets=sum(bool(row["incomplete"]) for row in rows),
                total=len(chosen),includeConnectors=include,filter=mode,offset=offset,
                next=offset+limit if offset+limit<len(chosen) else None,rows=deepcopy(chosen[offset:offset+limit]),
                readOnly=True,scope="verified_multi_component_nets",direction="unknown",
                physicalApplicability="unknown",systemPortMapping="unknown")
    # Re-check all files, including those with no matching layout. A concurrent
    # replacement in the last file must not leave an apparently valid ranking.
    finder.verify(reader,w,result,cancelled=cancelled)
    finder._check(cancelled)
    return result
