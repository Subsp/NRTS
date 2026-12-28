"""Reviewed re-import of the same native source units into an existing draft.

The incoming files can only come from the selected host directory.  The agent
cannot supply names, text, grants, conflict resolutions, locks or baselines.
"""
from . import model_seed, native, notation
from .kernel import Problem, digest, require
from .store import review_digest, subject_stamp


def disposition(state, name, incoming, granted):
    """Compare the two independent copies to the exact import, never to a label."""
    origin=state.get("modelSeed")
    before=(origin or {}).get("units",{}).get(name)
    if not incoming:
        return "missing"
    if not before:
        return "added" if origin else "unimported"
    local=digest(state["native"][name].encode())
    edited=local!=before["textHash"]
    if incoming==before:
        return "local" if edited else "same"
    if incoming["textHash"]==before["textHash"]:
        return "snapshot_local" if edited else "snapshot"
    if edited:
        return "converged" if local==incoming["textHash"] else "conflict"
    if name in origin["editable"] and (name not in granted or name in state.get("locked",())):
        return "protected"
    return "replace"


def plan(lib,key,state,expected=None):
    origin=state.get("modelSeed")
    require(origin,"seed.missing","import a native package first")
    model_seed.validate(origin,state)
    incoming,units=model_seed.read(lib,key)
    seed=dict(units=units,editable=list(origin["editable"]))
    if expected is not None:
        require(expected==model_seed.stamp(seed),"source.stale","native package changed")
    require(units.keys()==origin["units"].keys(),"seed.inventory","unit set changed")
    grants=set(lib.author_files(key,state))
    policy={name:disposition(state,name,units[name],grants) for name in units}
    require("conflict" not in policy.values(),"seed.conflict","both copies changed")
    require("protected" not in policy.values(),"seed.protected","local permission changed")
    require(seed!=origin,"seed.unchanged","no changed snapshots")
    # Do not rebuild from the directory. It lacks the user's independently
    # edited files, local overlays and the locked units from other sources.
    files=dict(state["native"])
    for name,action in policy.items():
        if action=="replace":
            files[name]=incoming[name]
    native.validate_units(files)
    return files,seed,policy


def _same_evidence(before,after):
    """Allow only a subject re-stamp by the compiler's independence proof.

    The transaction derives citations itself. No user or provider payload can
    change a link. A re-stamp cannot change its status, origin or locator.
    """
    if before["issues"]!=after["issues"] or before["bindings"].keys()!=after["bindings"].keys():
        return False
    for doc,prior in before["bindings"].items():
        current=after["bindings"][doc]
        if prior==current:
            continue
        if prior!=dict(current,links=prior["links"]) or len(prior["links"])!=len(current["links"]):
            return False
        for old,new in zip(prior["links"],current["links"],strict=True):
            if old==new:
                continue
            key=old["id"]
            if ("quote" not in old or key not in after["items"] or key not in before["items"]
                    or new!=dict(old,subject=subject_stamp(after["items"],key))
                    or old.get("subject")!=subject_stamp(before["items"],key)
                    or subject_stamp(before["items"],key,stop_at_package=True)
                       !=subject_stamp(after["items"],key,stop_at_package=True)):
                return False
    return True


def guard(lib,key,before,after):
    """Run under the writer lock on confirmation, and on the preview snapshot."""
    original=before["modelSeed"]
    seed=after["modelSeed"]
    require(original["editable"]==seed["editable"] and original["units"].keys()==seed["units"].keys() and
            before.get("locked")==after.get("locked"),"seed.policy","unchanged authority required")
    grants=set(lib.author_files(key,before))
    for name,u in seed["units"].items():
        action=disposition(before,name,u,grants)
        require(action not in ("conflict","protected"),"seed.protected","local permission changed")
        intended=u["textHash"] if action=="replace" else digest(before["native"][name].encode())
        require(digest(after["native"][name].encode())==intended,"seed.conflict","unexpected local content")
    require(_same_evidence(before,after),
            "seed.evidence","existing evidence would change")


def _obligations(items):
    return {key:item for key,item in items.items() if any(part in item["metaclass"]
            for part in ("Constraint","Requirement","VerificationCase"))}


def _keep_rules(before,files,items):
    """Do not let a source update drop or rewrite a previously protected rule.

    For a unit containing such a rule, inspect a compiler-located declaration.
    Unknown syntax is allowed unchanged, never guessed across a rewrite.
    """
    prior=before["native"]
    for key,item in _obligations(before["items"]).items():
        if item!=items.get(key):
            return False
        name=item["file"]
        if files[name]==prior[name]:
            continue
        keyword={"AssertConstraintUsage":"assert constraint","ConstraintDefinition":"constraint def",
                 "RequirementUsage":"requirement","RequirementDefinition":"requirement def",
                 "VerificationCaseUsage":"verification","VerificationCaseDefinition":"verification def",
                 "ConstraintUsage":"constraint"}.get(item["metaclass"])
        if not keyword:
            return False
        try:
            a=notation.locate(prior,item,keyword)
            b=notation.locate(files,items[key],keyword)
        except Problem:
            return False
        if a.text[a.start:a.end]!=b.text[b.start:b.end]:
            return False
    return True


def changed_range(current,incoming):
    """One exact line envelope. It may contain unchanged lines between edits."""
    if current==incoming:
        return None
    left=current.splitlines(keepends=True)
    right=incoming.splitlines(keepends=True)
    start=0
    while start<min(len(left),len(right)) and left[start]==right[start]:
        start+=1
    tail=0
    while tail<min(len(left),len(right))-start and left[-1-tail]==right[-1-tail]:
        tail+=1
    return dict(first=start+1,local=len(left)-start-tail,incoming=len(right)-start-tail)


def literal_change(state,name,text,span):
    """Optional typed comparison for exactly one changed numeric declaration.

    A matching line is not sufficient. Both compiler locations and the literal
    token in the *entire* unit must agree. Fail back to the raw local excerpt.
    """
    from .kernel import UNITS
    if not span or span["local"]!=1 or span["incoming"]!=1:
        return None
    source=state["native"]
    prior=source[name]
    if len(prior)>256000 or len(text)>256000:
        return None
    line=prior.splitlines(keepends=True)[span["first"]-1]
    if len(line)>512:
        return None
    candidates=[e for e in state["items"].values()
                if e.get("file")==name and e["metaclass"]=="AttributeUsage" and e.get("name")
                and not e.get("anonymous") and not e.get("projectionOnly") and e["name"] in line]
    if len(candidates)>6:
        return None
    for item in candidates:
        try:
            left=notation.locate(source,item,"attribute")
            start,stop,unit=left.literal()
            end=stop+len(text)-len(prior)
            if (unit not in {*UNITS,""} or end<=start or prior[:start]!=text[:start] or prior[stop:]!=text[end:]):
                continue
            right=notation.locate({**source,name:text},item,"attribute")
            if right.literal()!=(start,end,unit):
                continue
        except (Problem,OSError):
            continue
        return dict(path=item["path"],key=item["id"],before=prior[start:stop],after=text[start:end],unit=unit)
    return None


def excerpt(text,span,side,offset=0):
    """Bounded host-only lines. Preserve the start and end of long source lines."""
    if offset>=span[side]:
        return ""
    line=text.splitlines(keepends=True)[span["first"]-1+offset].rstrip("\r\n")
    return line if len(line)<=148 else line[:65]+"…"+line[-80:]


def sample(before,after):
    span=changed_range(before,after)
    if not span:
        return None
    return dict(span=span,left=excerpt(before,span,"local"),right=excerpt(after,span,"incoming"))


def _summary(before,after,policy):
    dirty=sorted(name for name,op in policy.items() if op not in ("same","local"))
    changed={name for name,op in policy.items() if op=="replace"}
    retained=sorted(name for name,op in policy.items() if op in ("local","snapshot_local"))
    affected=native.impacted_files(before,after)
    return dict(updated=len(dirty),replaced=len(changed),retained=len(retained),
                converged=sum(op=="converged" for op in policy.values()),
                direct=len(changed),dependent=len(affected-changed),affected=len(affected),
                retainedUnits=retained,dependentUnits=sorted(affected-changed),
                changes=[dict(name=name,action=policy[name],
                              sample=sample(before["native"][name],after["native"][name]),
                              previous=before["modelSeed"]["units"][name]["sha256"][:12],
                              incoming=after["modelSeed"]["units"][name]["sha256"][:12])
                         for name in dirty])


def run(lib,key,w,job,preview):
    base,state=w.read()
    require(base==job["base"],"edit.conflict",base)
    files,seed,policy=plan(lib,key,state,job["package"])
    sha=model_seed.stamp(seed)
    require(preview or job.get("sha")==sha,"source.stale","changed proposal")
    # Never trust a stale derived graph to identify the old rules or neighbors.
    prior=native.check_state(state)
    state["nativeNeighbors"]=prior["graph"]["relatedFiles"]
    captured={}
    def apply(target,before,revision):
        require(base==revision,"edit.conflict",revision)
        target.update(native=files,modelSeed=seed)
        model_seed.validate(seed,target)
        captured["state"]=target

    def inspect(folder,compiled,rows,items,origins):
        safe=_keep_rules(state,compiled,items)
        captured["protected"]=not safe
        require(preview or safe,"seed.rule","review intent separately")

    result=w.transact(base,"Refresh native sources "+sha[:16],apply,preview=preview,native=True,
                      inspect_graph=inspect,expected_review=None if preview else job["review"])
    after=captured["state"]
    checks=result["checks"]
    counts=checks["verification"]
    blockers=[]
    if captured["protected"]:
        blockers.append("seed.rule")
    if counts["violated"]:
        blockers.append("constraint.violated")
    if checks["routeChanges"]:
        blockers.append("native.intent_mismatch")
    if checks["evidenceImpact"]["requiresReview"] or not _same_evidence(state,after):
        blockers.append("seed.evidence")
    if preview:
        if not blockers:
            guard(lib,key,state,after)
        model_seed.verify(lib,key,after)
    impact=_summary(state,after,policy)
    if preview:
        # Enrichment is host-only. Never run an optional inspection after a save.
        for change in impact["changes"][:4]:
            if sample_data:=change["sample"]:
                name=change["name"]
                change["literal"]=literal_change(state,name,files[name],sample_data["span"])
    impact["ruleCountBefore"]=len(prior["verification"]["rules"])
    impact["ruleCountAfter"]=len(counts["rules"])
    impact["requiresReview"]=checks["evidenceImpact"]["requiresReview"]
    impact["retainedByIndependence"]=checks["evidenceImpact"]["retainedByIndependence"]
    impact["indexChanges"]=len(result["changed"])
    return dict(sha=sha,revision=result["revision"],saved=result["saved"],eligible=not blockers,
                units=seed["units"],blocked=blockers,impact=impact,issues=result["issues"],
                review=review_digest(checks,result["issues"]),
                checks={k:counts.get(k,0) for k in ("satisfied","violated","undecided","not_applicable")})
