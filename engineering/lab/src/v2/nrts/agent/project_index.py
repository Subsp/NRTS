"""Trace containment and direct project citations without inventing inter-board cables."""
from collections import Counter,defaultdict

from .. import correspondence,formal_edits,placement
from ..dialog import placements
from ..kernel import require
from .contract import result,safe_word
from .layout_contrast import natural


def docs(p,uid,meta,seen):
    """Check only the declared file, owner and snapshot. Never treat a filename as a citation."""
    collect=correspondence._collect(p.w,p.state,p.rev,uid,p.lib,p.key,0,64,meta,seen,defaultdict(list))
    p.touch(collect["source"],p.documents[collect["source"]]["sha256"])
    matches={}
    missing=Counter()
    for e in collect["rows"]:
        doc=e.get("doc")
        if not doc or e.get("error") or e["status"]!="snapshot_match":
            missing[e.get("error") or "unverified"]+=1
            continue
        p.touch(doc,e["sha"])
        refs=matches.setdefault(doc,dict(doc=doc,sha=e["sha"],count=0,ext=p.documents[doc]["ext"]))
        refs["count"]+=1
    return dict(files=list(matches.values())[:3],fileCount=len(matches),references=collect["total"],
                unchecked=max(0,collect["total"]-64),errors=dict(missing))


def public(p,data):
    def summary(r):
        out=dict(ref=p.obj(r["id"]),name=safe_word(r["name"],p.shared,designator=data["view"]=="ports"))
        if data["view"]=="children":
            out.update(formalPorts=r["ports"],childParts=r["children"],directReferences=r["references"],
                       directFiles=r["fileCount"],errors=r["errors"],notChecked=r["unchecked"],
                       files=[dict(source=p.source_ref(s["doc"],s["sha"]),snapshot=s["sha"][:12],
                                   ext=s["ext"],references=s["count"]) for s in r["files"]])
        else:
            out["status"]=r["status"]
            if r.get("component"):
                layout=p.design_ref(r["doc"],r["sha"],r["member"])
                out.update(layout=layout,component=p.refs.bind("component",layout,r["component"]),
                           foldedConnector=r["connector"],
                           source=p.source_ref(r["doc"],r["sha"]),sheetLine=r["sheet"]["line"],
                           layoutLine=r["board"]["line"],snapshot=r["sha"][:12])
        return out
    return dict(owner=p.obj(data["owner"]),rows=[summary(r) for r in data["rows"]],
                **{k:data[k] for k in ("total","offset","next","view","ports","children","statuses","projectConnections")},
                statusScope="page" if data["total"]>64 else "selected_group",
                fileScope="direct_literature_snapshot_only",identityScope="same_file_design_occurrence_only",
                physicalApplicability="unknown",terminalMapping="unknown",connectionInferred=False,readOnly=True)


def confirmed(p,port,row):
    """Only the same checks as placement_matches can expose a scoped layout handle."""
    out=dict(id=port,name=p.book.name(port),status=row["reason"] or row["alignment"],
             problem=placements.REASONS.get(row["reason"],"跨图记录待核"))
    if row["reason"] or row.get("alignment")!="corroborated":
        return out
    def describe(side):
        return dict(name=side["memberName"] or "未命名",line=side["proofs"]["placement"]["line"],
                    ref=side["ref"],keyLine=side["proofs"].get("key",{}).get("line"))
    pcb=placements._layout(row)
    sheet=row["selected"] if row["selected"]["kind"]==placement.SHEET else row["peer"]
    require(row["port"]==port and pcb["board"] and pcb["board"]==sheet["board"]
            and pcb["kind"]==placement.LAYOUT and sheet["kind"]==placement.SHEET,
            "placement.snapshot","same design required")
    layout=p.design_ref(row["doc"],row["sha"],pcb["member"])
    board=p.board_data(layout,"pins",True)
    require(pcb["id"] in board.parts,"placement.snapshot","unknown occurrence")
    connector=bool(board.parts[pcb["id"]]["label"].get("connector"))
    return dict(out,problem=None,connector=connector,doc=row["doc"],sha=row["sha"],model=(row.get("library") or {}).get("model"),
                member=pcb["member"],component=pcb["id"],sheet=describe(sheet),board=describe(pcb))


def inspect(p,owner,name,view,offset,port):
    require(p.recovered_file and not p.book.scope_file,"project.missing","open the recovered project")
    require(not (owner and name) and (not port or view=="ports"),"agent.arguments","one owner, port view")
    counts=formal_edits.verify_files(p.lib,p.key,p.w,p.state)
    if formal_edits.FIELD in p.state:
        formal_edits.validate(p.w,p.state)
    for doc,sha in formal_edits.inputs(p.state).items():
        p.touch(doc,sha)
    objects={l["id"] for b in p.documents.values() for l in b["links"]
             if l.get("origin")=="project" and l["field"]==["id"] and p.book.includes(l["id"])
             and p.items[l["id"]]["kind"]=="part"}
    if owner:
        target=p.resolve(owner,{"part"})
    else:
        found=([uid for uid in objects if p.book.name(uid)==name] if name else
               [uid for uid in objects if p.items[uid].get("owner") not in objects])
        require(len(found)<=1,"agent.ambiguous_target","select one project occurrence")
        require(found,"view.scope","no such part")
        target=found[0]
    require(target in objects,"agent.reference","recovered object only")
    pcs=defaultdict(list)
    terminals=defaultdict(list)
    for uid in objects:
        pcs[p.items[uid].get("owner")].append(uid)
    for uid in p.formal:
        terminals[p.items[uid]["owner"]].append(uid)
    parts=sorted(pcs[target],key=lambda k:(-len(terminals[k]),natural(p.book.name(k)),k))
    pins=sorted(terminals[target],key=lambda k:(natural(p.book.name(k)),k))
    limit=min(5,p.view_limit)
    ids=parts if view=="children" else [k for k in pins if not port or p.book.name(k)==port]
    require(not offset or offset<len(ids),"agent.offset","no such group")
    shown=ids[offset:offset+limit]
    p.pin_claims(set(shown)|{target})
    rows=[]
    statuses={}
    if view=="children":
        meta=correspondence._metadata(p.w,p.state)
        checked=set()
        for uid in shown:
            p.check()
            rows.append(dict(id=uid,name=p.book.name(uid),ports=len(terminals[uid]),children=len(pcs[uid]),
                             **docs(p,uid,meta,checked)))
    elif shown:
        # A bounded scope can also report the status of all ports without hiding
        # missing references. Large groups expose page totals only.
        chosen=ids if len(ids)<=64 else shown
        matches=p.inspect_matches(dict(ids=chosen))
        statuses=dict(Counter(r["reason"] or r["alignment"] for r in matches))
        by_key=dict(zip(chosen,matches,strict=True))
        rows=[confirmed(p,uid,by_key[uid]) for uid in shown]
    data=dict(view=view,owner=target,name=p.book.name(target),offset=offset,rows=rows,children=len(parts),
              statuses=statuses,ports=len(pins),stride=limit,total=len(ids),projectConnections=counts["connections"],
              next=offset+limit if offset+limit<len(ids) else None)
    return result(public(p,data),"project_index",report=data)
