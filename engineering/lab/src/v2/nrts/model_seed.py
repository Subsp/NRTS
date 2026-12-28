"""A reviewed copy of a local, top-level SysML package. Never follow model-supplied paths."""
import os
from pathlib import Path

from . import intake, native
from .kernel import Problem, digest, packed, require
from .store import review_digest


def policy(names):
    if not names:
        return ()
    require(isinstance(names,(tuple,list)) and all(isinstance(n,str) for n in names)
            and len(set(names))==len(names),"seed.policy","exact filenames, once each")
    native.validate_units({name:"x" for name in names})
    return tuple(sorted(names))


def authorized(lib,key):
    cfg=lib.projects[key]
    return bool(cfg["draft"] and "approved" in cfg and "model_editable" in cfg)


def names(lib,key):
    require(authorized(lib,key),"seed.disabled","a local, host-approved directory is required")
    root=intake.root(lib,key)
    candidates=[]
    with os.scandir(root) as contents:
        for n,entry in enumerate(contents):
            require(n<intake.MAX_INDEX,"folder.limit",intake.MAX_INDEX)
            if Path(entry.name).suffix.casefold()==".sysml":
                candidates.append(entry.name)
    if candidates:
        # A case collision, unsupported spelling, linked unit or unreadable file
        # invalidates the package. There is no fallback to a subset.
        native.validate_units({name:"x" for name in candidates})
    return sorted(candidates)


def read(lib,key):
    files={}
    units={}
    selection=names(lib,key)
    budget=native.MAX_BYTES
    for name in selection:
        data=intake._read(lib,key,[name],budget)
        budget-=len(data)
        try:
            files[name]=data.decode("utf-8-sig")
        except UnicodeError as exc:
            raise Problem("seed.encoding","expected UTF-8") from exc
        units[name]=dict(sha256=digest(data),bytes=len(data),textHash=digest(files[name].encode()))
    require(selection==names(lib,key),"source.stale","unit list changed")
    if files:
        native.validate_units(files)
    return files,units


def stamp(units):
    return digest(packed(units).encode())


def verify(lib,key,state):
    seed=state.get("modelSeed")
    if seed is None:
        return
    _,units=read(lib,key)
    require(units==seed["units"],"source.stale","model sources changed")
    validate(seed,state)


def validate(seed,state):
    """Recheck the authority recorded at import, including locked unit contents."""
    import re
    require(isinstance(seed,dict) and set(seed)=={"units","editable"} and
            isinstance(seed["units"],dict) and isinstance(seed["editable"],list),
            "seed.record","invalid unit manifest")
    units=seed["units"]
    files=state["native"]
    require(units and units.keys()<=files.keys() and
            seed["editable"]==sorted(set(seed["editable"]) & units.keys()),
            "seed.record","invalid file list")
    for name,u in units.items():
        require(isinstance(u,dict) and set(u)=={"sha256","bytes","textHash"} and
                type(u["bytes"]) is int and 0<u["bytes"]<=native.MAX_BYTES and
                all(isinstance(u[k],str) and re.fullmatch("[a-f0-9]{64}",u[k]) for k in ("sha256","textHash")),
                "seed.record","invalid fingerprint")
        if name not in seed["editable"]:
            require(name in state["locked"] and digest(files[name].encode())==u["textHash"],
                    "native.locked",name)
    require(sum(u["bytes"] for u in units.values())<=native.MAX_BYTES,"native.size",native.MAX_BYTES)


def plan(lib,key,state):
    require(not (state.get("modelSeed") or state["retired"] or
                 state.get("locked") or state.get("pin_names") or state.get("assemblies") or
                 state.get("procedure") or state.get("pinned")),"seed.occupied","existing model")
    # An unchanged empty overlay made by the raw folder scanner contains no
    # design declarations. Never replace a user-created or edited overlay.
    if state.get("native"):
        require(state["native"]==intake.STARTER and state["bindings"] and
                all(not b["links"] for b in state["bindings"].values()),"seed.occupied","existing model")
    else:
        require(not state["items"],"seed.occupied","existing model")
    files,units=read(lib,key)
    require(files,"seed.empty","no top-level SysML files")
    editable=policy(lib.projects[key]["model_editable"])
    require(set(editable)<=files.keys(),"seed.policy","requested unit is missing")
    return files,dict(units=units,editable=list(editable))


def run(lib,key,w,job,preview):
    base=job["base"]
    current,state=w.read()
    require(base==current,"edit.conflict",current)
    files,seed=plan(lib,key,state)
    require(job["package"]==stamp(seed),"source.stale","model selection changed")
    locked=sorted(files.keys()-set(seed["editable"]))

    def apply(target,before,now):
        require(now==base,"edit.conflict",now)
        target.update(native=files,modelSeed=seed,locked=locked,pin_names=[])
        validate(seed,target)

    result=w.transact(base,"Import approved native model "+job["package"][:16],apply,preview=preview,native=True,
                      expected_review=None if preview else job["review"])
    checks=result["checks"]
    decision=review_digest(checks,result["issues"])
    violation=checks["verification"]["violated"]
    return dict(sha=stamp(seed),revision=result["revision"],saved=result["saved"],eligible=not violation,
                units=seed["units"],editable=seed["editable"],locked=locked,review=decision,
                checks={name:checks["verification"].get(name,0) for name in ("satisfied","violated","undecided")},
                changes=len(result["changed"]),issues=result["issues"])
