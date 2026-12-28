"""Reviewable, document-local hypotheses. Never infer assembly or allocate hardware."""
import json
from .kernel import require
from . import refresh


def archived(w,state,uid):
    """Return only evidence for a surviving, unchanged candidate creation."""
    from .agent.context_reader import edge
    item=state["items"][uid]
    if item.get("file")!="Workshop.sysml":
        return []
    with w.db() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='typed_history' AND type='table'").fetchone():
            return []
        for rev,raw in db.execute("SELECT rev,operations FROM typed_history ORDER BY rev DESC"):
            entry=json.loads(raw)
            for i,effect in enumerate(entry["effects"]):
                if uid not in (effect.get("old"),effect.get("new")):
                    continue
                basis=entry.get("candidateEvidence")
                if not basis or effect.get("new")!=uid or effect.get("old"):
                    return []
                previous=w.at(db,rev)[1]["items"]
                if previous.get(uid)!=item:
                    return []
                command=entry["commands"][i]
                if command.get("as")=="group" or command["op"]=="port_def":
                    return basis
                if command["op"]=="part":
                    return [r for r in basis if item["name"] in edge(r["cell"])[:2]]
                if command["op"] in ("connect","port"):
                    # Replay the explicit order of distinct pairs in the saved proposal.
                    n=sum(c["op"]=="connect" for c in entry["commands"][:i])
                    groups={}
                    for r in basis:
                        groups.setdefault(tuple(sorted(edge(r["cell"])[:2])),[]).append(r)
                    return list(groups.values())[n] if n<len(groups) else []
    return []


def commands(w,state,basis):
    from .agent.context_reader import edge
    require(1<=len(basis)<=6 and len({r["doc"] for r in basis})==1,"relation.scope","one document")
    pairs={}
    for r in basis:
        pair=edge(r["cell"])
        require(pair is not None,"relation.syntax","explicit notation required")
        a,b,both=pair
        key=tuple(sorted((a,b)))
        normal=(*key,True) if both else pair
        require(pairs.setdefault(key,normal)==normal,"relation.conflict","different direction")
    labels=sorted({label for key in pairs for label in key})
    require(len(labels)<=11 and len(set(x.casefold() for x in labels))==len(labels),
            "relation.ambiguous","review endpoint spelling or reduce scope")
    units={k:v for k,v in state["items"].items() if v.get("file")=="Workshop.sysml"}
    packages=[k for k,v in units.items() if v["metaclass"]=="Package" and not v.get("owner")]
    require(len(packages)==1,"relation.scope","one draft package")
    package=packages[0]
    # Preserve previous names, including older drafts, by checking saved provenance.
    # Never identify a group from a human-readable label alone.
    source=basis[0]["doc"],basis[0]["sha"]
    previous=[]
    for uid,item in units.items():
        if item.get("owner")!=package or item["metaclass"]!="PartUsage":
            continue
        proof=archived(w,state,uid)
        if proof and all((p["doc"],p["sha"])==source for p in proof):
            previous.append(item["name"])
    require(len(previous)<=1,"relation.ambiguous","multiple groups for this source")
    if previous:
        title=previous[0]
    else:
        shown=[label for label in labels if len(label)<=16][:4]
        endpoint=" · ".join(shown)+("等" if shown and len(shown)<len(labels) else "")
        title=(endpoint+" 通信关系 (待核)").strip()
        used={v["name"] for v in units.values() if v.get("owner")==package}
        i=2
        while title in used or title+" 逻辑端口" in used:
            title=(endpoint+f" 通信关系 (待核资料 {i})").strip()
            i+=1
    def named(parent,name):
        ids=[k for k,v in units.items() if v.get("owner")==parent and v["name"]==name]
        require(len(ids)<=1,"relation.ambiguous","ambiguous local label")
        if ids:
            proof=archived(w,state,ids[0])
            require(proof and all((p["doc"],p["sha"])==(basis[0]["doc"],basis[0]["sha"]) for p in proof),
                    "relation.ambiguous","existing object is not a verified candidate in this snapshot")
            return ids[0]
        return None
    root=named(package,title)
    edits=[]
    if not root:
        edits.append({"op":"part","parent":package,"name":title,"as":"group"})
    children={label:named(root,label) if root else None for label in labels}
    for label,k in children.items():
        if not k:
            edits.append(dict(op="part",parent=root or "@group",name=label))
        else:
            require(units[k]["metaclass"]=="PartUsage","relation.ambiguous","expected participant")
    if edits:
        return edits
    require(len(pairs)<=3,"relation.batch","select at most three pairs")
    typename=title+" 逻辑端口"
    definition=named(package,typename)
    if not definition:
        edits.append({"op":"port_def","name":typename,"parent":package,"as":"type"})
    for i,(a,b,both) in enumerate(pairs.values()):
        link=a+(" 与 " if both else " 到 ")+b+" 待核通信"
        require(not named(root,link),"relation.exists","link already proposed")
        for side,local,other in (("a",a,b),("b",b,a)):
            edits.append({"op":"port","parent":children[local],"name":"对接 "+other,
                          "definition":definition or "@type","as":side+str(i)})
        edits.append(dict(op="connect",left="@a"+str(i),right="@b"+str(i),name=link))
    return edits


def verify(lib,key,w,state,job):
    from .agent.context_reader import grouped
    from .agent.proofs import fingerprint
    basis=job["relationBasis"]
    require(type(basis) is list and 1<=len(basis)<=6,"relation.scope","batch")
    for r in basis:
        require(type(r) is dict and set(r)=={"doc","sha","index","cell","mark"}
                and all(type(r[k]) is str for k in ("doc","sha","cell","mark"))
                and type(r["index"]) is int,"relation.scope","row")
        doc=r["doc"]
        b=state["bindings"].get(doc)
        require(b and b.get("snapshot") and b["ext"] not in (".epro",".epro2")
                and b["sha256"]==r["sha"] and 0<=r["index"]<state["sources"][doc]["count"],
                "source.stale","unbound row")
        refresh.read(lib,key,state,doc)
        row,=w.source_rows(state["sources"][doc],r["index"])
        require(fingerprint(row)==r["mark"] and r["cell"] in grouped(row),"source.stale","changed row")
    require(job["commands"]==commands(w,state,basis),"relation.scope","proposal differs from candidate")
