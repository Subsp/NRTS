"""Verified, independent alternatives under one host registry. No copied task or approval state."""
from collections import Counter
from decimal import Decimal
import json
import re
import secrets
import tempfile
import time
from pathlib import Path

from . import authoring, native, refresh
from .board_view import _head
from .kernel import Problem, digest, packed, require
from .library import _child, _identity, _validate_database
from .native_versions import NativeVersions, _evidence
from .store import Workspace, changed, encode
from .version_desk import _CatalogVersions, _Inspection

COHORT = "design_alternatives"
FOLDER = r"alternative-[a-f0-9]{24}"
AUTHORITY = ("draft","versions","inbox","inbox_id","approved","authoring","behavior","wiring","model_editable")
IMMUTABLE = ("bindings","sources","issues","procedure","locked","pinned","pin_names","retired","nativeView","modelSeed","formalAdditions")


def _label(name):
    require(isinstance(name,str) and re.fullmatch(r"[\w .\-＋()（）·]{1,52}",name)
            and name==name.strip(),"variant.name","1..52 letters, digits or spaces")
    return name


def _stamp(s):
    return digest(packed(s).encode())


def _versions(lib,key,*,inspect_only=False):
    p=lib.projects.get(key)
    require(p and p["draft"] and p.get("versions"),"access.release","host opt-in")
    return (_Inspection if inspect_only else _CatalogVersions)(lib,key)


def _cohort(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(COHORT,)).fetchone()


def _register(lib,parent,row):
    """Only fixed, same-directory children with the recorded database identity are reopened."""
    folder,name,identity,commit,seal,initial=row
    require(re.fullmatch(FOLDER,folder) and re.fullmatch("[a-f0-9]{40}",commit) and
            re.fullmatch("[a-f0-9]{64}",seal) and re.fullmatch("[a-f0-9]{40}",initial),"variant.registry",parent)
    _label(name)
    top=lib.projects[parent]
    dbfile=_child(_child(lib.root,folder,True),"work.sqlite")
    ident=_identity(dbfile)
    require(identity==packed(ident) and ident!=top["identity"],"variant.identity",folder)
    _validate_database(dbfile)
    with lib.lock:
        for k,p in lib.projects.items():
            if p.get("folder")==folder and p.get("parent")==parent:
                require(p["identity"]==ident,"variant.identity",folder)
                return k
            require(p["identity"]!=ident and p["name"]!=name,"library.duplicate",name)
        key=secrets.token_hex(16)
        entry={a:top[a] for a in AUTHORITY if a in top}
        entry.update(parent=parent,name=name,folder=folder,identity=ident,ancestor=commit,seal=seal,initial=initial)
        lib.projects={**lib.projects,key:entry}
        return key


def reopen(lib):
    lib.variant_warnings=[]
    for parent,p in list(lib.projects.items()):
        if not p.get("versions") or not p["draft"] or p.get("parent"):
            continue
        w=lib.workspace(parent)
        with w.db() as db:
            if not _cohort(db):
                continue
            rows=db.execute("SELECT folder,name,identity,ancestor,seal,initial FROM design_alternatives ORDER BY rowid").fetchall()
        require(len(rows)<=24,"variant.limit",24)
        for row in rows:
            try:
                _register(lib,parent,row)
            except (Problem,OSError) as error:
                lib.variant_warnings.append(dict(root=parent,reason=getattr(error,"code","variant.unavailable")))


def _check_sources(lib,key,w,state):
    from .model_seed import verify
    verify(lib,key,state)
    for doc,b in state["bindings"].items():
        require(b.get("snapshot"),"release.source",doc)
        _,data=refresh.read(lib,key,state,doc)
        descriptor=state["sources"][doc]
        if b.get("generated"):
            from . import manuals
            if b["ext"] in manuals.TYPES:
                manuals.verify_bytes(w,state,doc,b["sha256"],data)
        if b.get("schedules"):
            # Generated declarations depend on column meanings as well as row
            # text. Reparse all headers from the verified bytes on publication.
            from .registers import replay
            rows=list(w.source_rows(descriptor))
            require(replay(data,b["ext"],doc)==rows,"schedule.snapshot",doc)
            n=len(rows)
        else:
            # Every accessible block is verified, including uncited records.
            n=sum(1 for _ in w.source_rows(descriptor))
        require(n==(len(descriptor) if isinstance(descriptor,list) else descriptor["count"]),"source.block_integrity",doc)


def _fork_review(lib,key,versions,commit,name):
    p=lib.projects[key]
    require(not p.get("parent") and p.get("authoring"),"variant.disabled","parent with editable files required")
    _label(name)
    require(all(name!=proj["name"] for proj in lib.projects.values()),"library.duplicate",name)
    audit=versions.audit(commit)
    _,state=versions.w.read(audit["revision"])
    allowed=lib.author_files(key,state) if state.get("modelSeed") else p["authoring"]
    require(set(allowed)-set(state.get("locked",[])),"variant.disabled","no editable declaration")
    _check_sources(lib,key,versions.w,state)
    return dict(audit=audit,seal=_stamp(state),name=name,elements=len(state["items"]),
                documents=len(state["bindings"]),editable=allowed)


def _populate(source_db,path,state,commit,*,purpose="alternative"):
    require(purpose in ("local-review","alternative"),"variant.destination","unknown seed")
    review=purpose=="local-review"
    dest=Workspace(path,actor="workbench-review" if review else "workbench-variants")
    blocks={h for d in state["sources"].values() if isinstance(d,dict) for h in d["blocks"]}
    with dest.db(True) as db:
        require(dest.at(db)[0]==0,"variant.destination","expected a fresh directory")
        if blocks:
            db.execute("CREATE TABLE source_blocks (hash TEXT PRIMARY KEY, block BLOB NOT NULL)")
            for h in sorted(blocks):
                block=source_db.execute("SELECT block FROM source_blocks WHERE hash=?",(h,)).fetchone()
                require(block and digest(block[0])==h,"source.block_integrity",h)
                db.execute("INSERT INTO source_blocks VALUES(?,?)",(h,block[0]))
        db.execute("INSERT INTO history VALUES(1,?,?,?,?,?)",
                   (dest.actor,time.time(),("Reopen reviewed version " if review else "Start design alternative from ")+commit,encode(state),packed(sorted(state["items"]))))
    require(dest.read()==(1,state),"variant.seed",commit)
    versions=NativeVersions(dest)
    begin=versions.publish(1,versions.plan(1)["token"])
    audit=versions.audit(begin)
    return begin,audit


def fork(lib,key,job):
    versions=_versions(lib,key)
    base,commit,name=job["base"],job["commit"],job["name"]
    folder="alternative-"+secrets.token_hex(12)
    with versions.w.db(True) as db:
        require(versions.w.at(db)[0]==base and versions.head()==job["head"],"release.stale",base)
        verified=_fork_review(lib,key,versions,commit,name)
        require(job["preview"]==verified,"release.review_required",commit)
        _,state=versions.w.at(db,verified["audit"]["revision"])
        db.execute("""CREATE TABLE IF NOT EXISTS design_alternatives (
           folder TEXT PRIMARY KEY,name TEXT UNIQUE,identity TEXT,ancestor TEXT,seal TEXT,initial TEXT)""")
        require(db.execute("SELECT count(*) FROM design_alternatives").fetchone()[0]<24,"variant.limit",24)
        require(not db.execute("SELECT 1 FROM design_alternatives WHERE name=?",(name,)).fetchone(),
                "library.duplicate",name)
        with tempfile.TemporaryDirectory(dir=lib.root) as tmp:
            local=Path(tmp)/"prepared"
            initial,audit=_populate(db,local,state,commit)
            require(verified["audit"]["modelHash"]==audit["modelHash"] and
                    verified["audit"]["citationCount"]==audit["citationCount"],"variant.seed",initial)
            _check_sources(lib,key,versions.w,state)
            destination=lib.root/folder
            require(destination.parent.resolve()==lib.root and not destination.exists() and not destination.is_symlink(),
                    "variant.destination","new root required")
            local.rename(destination)
        identity=packed(_identity(_child(destination,"work.sqlite")))
        entry=(folder,name,identity,commit,verified["seal"],initial)
        db.execute("INSERT INTO design_alternatives VALUES (?,?,?,?,?,?)",entry)
    project=_register(lib,key,entry)
    return dict(project=project,name=name,revision=1,parentRevision=base,initial=initial,
                citations=audit["citationCount"],source=commit,folder=folder)


def family(lib,key):
    top=lib.projects[key].get("parent",key)
    return {k:p for k,p in lib.projects.items() if k==top or p.get("parent")==top}


def options(lib,key):
    rows=[]
    for k,p in family(lib,key).items():
        versions=_versions(lib,k,inspect_only=True)
        head=versions.head()
        rev=versions.w.read()[0]
        log=versions.git("log","--format=%H%x09%s","-250",head) if head else b""
        saved=[]
        for line in log.decode("utf8").splitlines():
            commit,_,s=line.partition("\t")
            m=re.fullmatch(r"Native workspace revision (\d{1,19})",s)
            if m:
                saved.append(dict(commit=commit,revision=int(m[1])))
        rows.append(dict(key=k,name=p["name"],revision=rev,head=head,ancestor=p.get("ancestor"),
                         saved=saved,main=not p.get("parent")))
    return rows


def _journals(w,first,last):
    """Exact operation trail. Detect deletions, hand-edited source or holes in the lineage."""
    require(0<=last-first<=128,"variant.range","at most 128 intervening revisions")
    if last==first:
        return []
    result=[]
    with w.db() as db:
        require(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='typed_history'").fetchone(),
                "variant.untracked",first)
        prior=w.at(db,first)[1]
        for rev in range(first+1,last+1):
            row=db.execute("SELECT before_hash,after_hash,operations FROM typed_history WHERE rev=?",(rev,)).fetchone()
            current=w.at(db,rev)[1]
            require(row and all(prior.get(a)==current.get(a) for a in IMMUTABLE)
                    and _stamp(prior["native"])==row[0] and _stamp(current["native"])==row[1],"variant.untracked",rev)
            job=json.loads(row[2])
            if job["undo"]:
                require(result and result[-1]["hash"]==row[0] and result[-1]["before"]==row[1],
                        "variant.untracked","undo crossed branch point")
                result.pop()
            else:
                require(1<=len(job["commands"])==len(job["effects"])<=12,"variant.untracked",rev)
                result.append(dict(**job,hash=row[1],before=row[0]))
            prior=current
    return result


def _point(lib,key,point):
    require(isinstance(point,dict) and set(point)=={"project","revision"} and isinstance(point["project"],str)
            and point["project"] in family(lib,key) and type(point["revision"]) is int and point["revision"]>0,
            "variant.point","pick a revision of this design")
    w=lib.workspace(point["project"])
    state=w.read(point["revision"])[1]
    require(state.get("native"),"native.draft_only","no native file")
    return w,state


def _measure(state):
    """Display existing attributes. Only profile-specialized, matched contexts may be subtracted."""
    from .feasibility import _roles
    from .notation import qualified
    items=state["items"]
    roles,definitions=_roles(state)
    paths=Counter(e["path"] for e in items.values())
    typed={}
    for owner,groups in roles.items():
        for role,ids in groups.items():
            if len(ids)==1:
                typed.setdefault(ids[0],[]).append(role)
    attrs=[k for k,x in items.items() if x["kind"]=="attribute" and k not in definitions
           and not x.get("anonymous") and not x.get("projectionOnly") and paths[x["path"]]==1]
    attrs.sort(key=lambda k:(k not in typed,items[k]["path"]))
    data={}
    for k in attrs[:160]:
        path=items[k]["path"]
        data[k]=dict(id=k,path=path,value=None,role=typed[k][0] if len(typed.get(k,[]))==1 else None)
    def evaluate(folder,files,rows,index,origins):
        by_path={}
        for k,e in data.items():
            try:
                by_path[qualified(e["path"])]=k
            except Problem:
                pass
        for i in range(0,len(by_path),16):
            names=list(by_path)[i:i+16]
            result=native.run(folder,files,"eval",names=names)
            if result.returncode or result.stderr.strip():
                continue
            for line in result.stdout.splitlines():
                label,sep,value=line.partition(" = ")
                if sep and label in by_path and re.fullmatch(
                       r"-?\d+(?:\.\d+)?(?:[Ee][+-]?\d+)?(?: \[[^]\r\n]{1,42}\])?|true|false",value):
                    data[by_path[label]]["value"]=value
    report=native.check_state(state,inspect_graph=evaluate)
    return data,len(attrs)-len(data),report["verification"]


def _unchanged_context(a,b,uid):
    """Conservative: same native files modulo this one scalar at a verified coordinate."""
    from .notation import locate
    def mask(state):
        item=state["items"][uid]
        files=dict(state["native"])
        d=locate(files,item,"attribute")
        start,end,unit=d.literal()
        files[item["file"]]=d.text[:start]+"$"+d.text[end:]
        return files,unit
    try:
        return mask(a)==mask(b)
    except Problem:
        return False


def _volts(k,state,fields):
    values=[x["value"] for i,x in fields.items() if x["role"]=="steadyLoadVoltage" and
            state["items"][i]["owner"]==state["items"][k]["owner"]]
    return values[0] if len(values)==1 else None


def _measure_delta(k,a,b,lhs,rhs,lineage):
    before,after=lhs.get(k),rhs.get(k)
    if not before or not after or before["value"] is None or after["value"] is None:
        return None,"missing"
    if not lineage:
        return None,"lineage"
    if before["role"]!="steadyElectricalInputPower" or after["role"]!=before["role"]:
        return None,"context"
    voltage=_volts(k,a,lhs)
    if (not voltage or voltage!=_volts(k,b,rhs) or not voltage.endswith(" [V]") or
            Decimal(voltage.split()[0])<=0 or not _unchanged_context(a,b,k)):
        return None,"context"
    x,y=before["value"],after["value"]
    if not x.endswith(" [W]") or not y.endswith(" [W]"):
        return None,"unit"
    return format(Decimal(y.split()[0])-Decimal(x.split()[0]),"f")+" W","steady_electrical_input"


def _related(lib,lp,rp):
    """Shared branch point plus an unbroken trail of explicit edits, no remove-and-reuse."""
    try:
        if lp["project"]==rp["project"]:
            a,b=sorted([lp["revision"],rp["revision"]])
            histories=_journals(lib.workspace(lp["project"]),a,b)
        else:
            histories=[]
            parent=lib.projects[lp["project"]].get("parent",lp["project"])
            top=lib.workspace(parent)
            points=[]
            for point in (lp,rp):
                key=point["project"]
                w=lib.workspace(key)
                if key!=parent:
                    child=lib.projects[key]
                    seed=w.read(1)[1]
                    require(child["seal"]==_stamp(seed),"variant.seed",key)
                    anchor,_=_versions(lib,parent,inspect_only=True).read(child["ancestor"])
                    rev=anchor["revision"]
                    require(top.read(rev)[1]==seed,"variant.seed",key)
                    histories.extend(_journals(w,1,point["revision"]))
                else:
                    rev=point["revision"]
                points.append(rev)
            histories+=_journals(top,*sorted(points))
        return all(c["op"]=="set" for job in histories for c in job["commands"])
    except Problem:
        return False


def compare(lib,key,left,right):
    _,a=_point(lib,key,left)
    _,b=_point(lib,key,right)
    from .version_desk import _delta
    from .variant_diff import summary
    graph=_delta(a["items"],b["items"])
    def sources(s):
        return {k:v["sha256"] for k,v in s["bindings"].items()}
    x,xcut,xa=_measure(a)
    y,ycut,ya=_measure(b)
    lineage=_related(lib,left,right)
    measures=[]
    matched_power=[]
    for k in sorted(x.keys()|y.keys()):
        unchanged=x.get(k)==y.get(k) and x.get(k,{}).get("value") is not None
        if unchanged and x[k].get("role")!="steadyElectricalInputPower":
            continue
        # Equal readings are a comparison result only under the same conditions.
        # Keep them separate from the existing list of changed declarations.
        delta,reason=_measure_delta(k,a,b,x,y,lineage)
        if delta is not None and sources(a)!=sources(b):
            delta,reason=None,"evidence"
        target=matched_power if unchanged else measures
        basis=(dict(supply=_volts(k,a,x),role="steadyElectricalInputPower",
                    continuousLineage=True,otherNativeDeclarationsUnchanged=True,physicalSavings="unknown")
               if delta is not None else None)
        target.append(dict(before=x.get(k),after=y.get(k),delta=delta,reason=reason,basis=basis))
    def structure(s):
        result=Counter(e["metaclass"] for e in s["items"].values())
        return dict(elements=len(s["items"]),parts=result["PartUsage"],ports=result["PortUsage"],
                    interfaces=result["InterfaceUsage"],flows=result["FlowUsage"],connections=result["ConnectionUsage"],
                    cases=result["StateDefinition"],issues=len(s["issues"]),sources=len(s["bindings"]),
                    citations=sum(len(b["links"]) for b in s["bindings"].values()))
    def issues(s):
        return Counter(i["kind"] for i in s["issues"].values())
    links=sum(any(e and e["kind"]=="connection" for e in row.values()) for row in graph)
    return dict(left=structure(a),right=structure(b),details=summary(left,right,a,b),
                graph=graph[:1000],graphChanges=len(graph),linkChanges=links,
                sourcesChanged=changed(sources(a),sources(b)),files=changed(a["native"],b["native"]),
                checks=[{k:report[k] for k in ("violated","satisfied","undecided","not_applicable")} for report in (xa,ya)],
                issues=[issues(a),issues(b)],issueChanges=len(changed(a["issues"],b["issues"])),parameters=measures,
                unchangedPower=matched_power,omittedAttributes=[xcut,ycut],truncated=len(graph)>1000 or bool(xcut or ycut))


def _commands(history):
    """Resolve batch-local aliases to stable identities. Only combine additive declarations and sets."""
    ops=[]
    for row in history:
        aliases={}
        for raw,effect in zip(row["commands"],row["effects"]):
            c=dict(raw)
            require(effect.get("op")==c["op"],"variant.untracked","command receipt")
            for k in ("parent","definition","left","right","target","payload"):
                if isinstance(c.get(k),str) and c[k].startswith("@"):
                    require(c[k][1:] in aliases,"variant.untracked","alias")
                    c[k]=aliases[c[k][1:]]
            if "as" in c:
                aliases[c.pop("as")]=effect["new"]
            require(c["op"] not in ("delete","move","rename"),"variant.structural",effect["before"])
            ops.append((c,effect))
    # Repeated parameter assignments are evaluated by their final explicit value.
    last={cmd["target"]:i for i,(cmd,_) in enumerate(ops) if cmd["op"]=="set"}
    return [(cmd,x) for i,(cmd,x) in enumerate(ops) if cmd["op"]!="set" or i==last[cmd["target"]]]


def _literal(state,uid):
    from .notation import locate
    d=locate(state["native"],state["items"][uid],"attribute")
    a,b,unit=d.literal()
    return dict(value=d.text[a:b],unit=unit)


def _merge_inputs(lib,key,peer):
    require(isinstance(peer,str) and peer in lib.projects and lib.projects[peer].get("parent")==key,
            "variant.family","only an alternative of this primary design")
    info=lib.projects[peer]
    root,child=_versions(lib,key,inspect_only=True),_versions(lib,peer,inspect_only=True)
    head=child.head()
    require(head,"variant.unpublished",peer)
    source=child.audit(head)
    anchor=root.audit(info["ancestor"])
    first=anchor["revision"]
    seed=root.w.read(first)[1]
    require(child.w.read(1)[1]==seed and _stamp(seed)==info["seal"],"variant.seed",peer)
    base,ours=root.w.read()
    other,them=child.w.read()
    require(source["revision"]==other and head==child.head(),"variant.unpublished",other)
    root._checked_manifest(base,ours)
    require(all(ours.get(k)==seed.get(k)==them.get(k) for k in IMMUTABLE),
            "variant.protected","sources, issues, locks or protected routes differ")
    return (root,child,seed,ours,them,dict(base=base,head=root.head(),peer=peer,other=other,source=head,first=first,
            ancestor=info["ancestor"],grants=lib.author_files(key,ours) if ours.get("modelSeed") else lib.projects[key].get("authoring",[])))


def _combine(root,child,seed,ours,them,meta,choices):
    require(isinstance(choices,dict) and len(choices)<=12 and all(
            isinstance(k,str) and v in ("current","proposed") for k,v in choices.items()),"variant.resolution","invalid")
    local=_commands(_journals(root.w,meta["first"],meta["base"]))
    incoming=_commands(_journals(child.w,1,meta["other"]))
    require(len(incoming)<=12,"variant.limit","split into smaller alternatives")
    local_targets={c["target"] for c,e in local if c["op"]=="set"}
    commands=[]
    conflicts=[]
    ignored=0
    for cmd,receipt in incoming:
        uid=receipt["new"]
        if cmd["op"]=="set":
            # A change to a newly added attribute is replayed after its declaration.
            if uid in seed["items"]:
                require(cmd["target"]==uid and uid in ours["items"] and uid in them["items"] and
                        seed["items"][uid]["path"]==ours["items"][uid]["path"]==them["items"][uid]["path"],
                        "variant.identity",uid)
                before,current,proposed=(_literal(state,uid) for state in (seed,ours,them))
                require(proposed==dict(unit=cmd["unit"],value=cmd["value"]) and
                        before["unit"]==current["unit"]==proposed["unit"],"variant.untracked","literal")
                if current==proposed or before==proposed:
                    ignored+=1
                    continue
                if before!=current:
                    require(uid in local_targets,"variant.untracked",uid)
                    conflicts.append(dict(id=uid,path=receipt["after"],base=before,current=current,
                                          proposed=proposed,choice=choices.get(uid)))
                    if choices.get(uid)!="proposed":
                        continue
        elif uid in ours["items"]:
            # A same-name insertion on two sides is not evidence of shared identity.
            raise Problem("variant.add_collision",receipt["after"])
        commands.append(cmd)
    require(set(choices)<={x["id"] for x in conflicts},"variant.resolution","not a current conflict")
    return dict(conflicts=conflicts,commands=commands,skipped=ignored)


def _review(lib,key,peer,choices):
    root,child,seed,ours,them,meta=_merge_inputs(lib,key,peer)
    combined=_combine(root,child,seed,ours,them,meta,choices)
    commands=combined.pop("commands")
    missing=any(not e["choice"] for e in combined["conflicts"])
    result=dict(**combined,ancestor=meta["ancestor"],ancestorRevision=meta["first"],
                base=meta["base"],source=meta["source"],revision=meta["other"],
                eligible=False,blocked=(["variant.conflict"] if missing else ["variant.identical"]))
    if missing or not commands:
        return result,None
    require(1<=len(commands)<=12,"variant.limit","one batch of 12")
    job=dict(base=meta["base"],kind="edit",commands=commands)
    read_only=Workspace(root.w.path,actor=authoring.ACTOR,read_only=True)
    # Prove that the logged operations produce the approved incoming files, not arbitrary local text.
    source_ops=_commands(_journals(child.w,1,meta["other"]))
    reproduced,index,_=authoring.Composer(seed,meta["grants"]).build([c for c,_ in source_ops])
    require(reproduced==them["native"] and index==them["items"],"variant.untracked","changes outside proposal")
    checked=authoring.run(read_only,meta["grants"],job,True)
    # Only compiler-derived changes and the normalized replay behind this specific
    # review are available to the host. Merge accepts no commands from the browser.
    result.update({k:checked[k] for k in ("effects","checks","blocked","eligible","diff","impact",
        "files","parameterChanges","connectionChanges","ruleInputs","routeChanges","evidence")})
    result["operations"]=[dict(c) for c in commands]
    result["eligible"]=bool(checked["eligible"] and not checked["checks"]["undecided"]
                            and not checked["checks"].get("not_applicable"))
    if checked["eligible"] and not result["eligible"]:
        result["blocked"]=["variant.conditions"]
    _head(root.w,meta["base"])
    _head(child.w,meta["other"])
    require(root.head()==meta["head"] and child.head()==meta["source"],"release.stale",meta["base"])
    if not result["eligible"]:
        return result,None
    job.update(sha=checked["sha"],review=checked["review"])
    return result,dict(meta=meta,job=job,choices=choices)


def merge(lib,key,proposal):
    previous=proposal["meta"]
    peer=previous["peer"]
    child=_versions(lib,peer)
    root=_versions(lib,key)
    # Assemble the independent compilation before acquiring the source writer lock. A fresh
    # Workspace initializes its tables, which would otherwise contend with this same process.
    result,expected=_review(lib,key,peer,proposal["choices"])
    require(result["eligible"] and expected==proposal,"release.review_required",peer)
    with child.w.db(True) as db:
        require(child.w.at(db)[0]==previous["other"] and child.head()==previous["source"],
                "release.stale",previous["other"])
        def guard(before,after):
            require(all(before.get(k)==after.get(k) for k in IMMUTABLE),"variant.protected","binding change")
            require(child.head()==previous["source"] and root.head()==previous["head"],"release.stale",peer)
            require(lib.workspace(key).path==root.w.path and lib.workspace(peer).path==child.w.path,
                    "variant.identity",peer)
            root._checked_manifest(previous["base"]+1,after)
        target=Workspace(root.w.path,actor=authoring.ACTOR,before_save=guard)
        r=authoring.run(target,previous["grants"],proposal["job"],False)
        return dict(saved=r["saved"],revision=r["revision"],source=previous["source"],
                    checks=r["checks"],effects=r["effects"],published=False)
