"""Attach a complete approved inbox and recover its existing formal graph in one review.

The directory reader and formal importer remain authoritative. A file being
readable does not assert a part, an electrical relation or physical applicability.
"""
from . import first_build, intake, native, project_model
from .kernel import digest,packed,require
from .store import review_digest


def complete(rows):
    """Only a discovery hint. Always re-read the whole folder and validate the records."""
    return bool(rows and all(r["status"]=="ready" for r in rows)
                and any(r["path"]=="对象.json" for r in rows))


def preflight(lib,key,progress):
    """Cheap scope pin for a model request. Only a host preview can declare readiness."""
    rows,pin=intake.fingerprints(lib,key,progress)
    require(0<len(rows)<=intake.MAX_NEW and all("sha" in r for r in rows)
            and len({r["sha"] for r in rows})==len(rows)
            and any(r["path"]=="对象.json" for r in rows),
            "first.incomplete","all inputs and a root record required")
    return len(rows),pin


def stage(bundle,target,rev,edits,project):
    # A combined proposal can add exactly the recovered unit. Other material
    # remains source-only, including issues raised during ordinary acquisition.
    info,citations=project
    require(len(edits)==1 and edits[0].get("file")==project_model.FILE and
            set(edits[0])=={"file","text","sha256"} and edits[0]["sha256"] is None and
            digest(edits[0]["text"].encode())==info["fileHash"],"project.stale","formal unit only")
    sources=bundle.state["bindings"]
    require(all(doc in sources for doc,*_ in citations),"project.missing","unbound formal fields")
    require(all(v["source"] in sources and not v["targets"] for v in bundle.state["issues"].values()),
            "first.manifest","not an unbound source issue")
    bundle.stage_sources(target,rev,{d:b["sha256"] for d,b in sources.items()})
    target["issues"]=bundle.state["issues"].copy()


def run(lib,key,w,job,preview,progress=None):
    require(w.actor=="workbench" and w.before_save is not None,"access.ingest","trusted writer required")
    cache={} if preview else job.get("_cache",{})
    bundle,rows,total=first_build.capture(lib,key,w,job["base"],progress,job["folder"],
                                          preview=preview,cache=cache)
    require(complete(rows),"first.incomplete","entire inbox with a root record required")
    # Reopen formal records even on the approval path. This checks both
    # the original and each line in the parsed snapshot before compilation.
    text,citations,info=project_model.prepare(*project_model._inputs(lib,key,bundle,bundle.state))
    info["fileHash"]=digest(text.encode())
    signature=digest(packed([bundle.folder,rows,bundle.state,info,citations]).encode())
    require(preview or job["sha"]==signature,"project.stale","inventory or formal records changed")
    if progress:
        progress(total,total,"")
    indicators=sorted(b["inboxPath"] for b in bundle.state["bindings"].values()
                      if b["inboxPath"][-1]=="对象.json" or b["inboxPath"]==["关系.json"])
    expected=None if preview else job["review"]
    require(preview or expected,"project.stale","no compiled review")
    receipt=native.patch(w,job["base"],[dict(file=project_model.FILE,sha256=None,text=text)],
                         "Attach sources and recover formal records",preview=preview,
                         initial=bundle,project=(info,citations),expected_review=expected)
    outcome=dict(**receipt["project"],revision=receipt["revision"],saved=receipt["saved"],sha=signature,
                 attached=len(rows),citations=sum(len(fields) for *_,fields,ends in citations),
                 issues=receipt["issues"],eligible=not receipt["checks"]["verification"]["violated"])
    if preview:
        require(intake.witness(lib,key,progress)==bundle.folder,"source.stale","directory changed during preview")
        names=sorted(indicators,key=lambda p:(len(p),p))
        outcome.update(**first_build.previews(w,0,bundle.transient),
                       sourceNames=["/".join(p) for p in names[:6]],
                       review=review_digest(receipt["checks"],receipt["issues"]),_cache=cache)
    return outcome
