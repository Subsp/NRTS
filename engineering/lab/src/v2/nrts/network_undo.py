"""Undo the most recent verified addition to a board, never a general revision reset."""
import re

from . import layout, model_board, net_scope, refresh
from .kernel import require
from .network_draft import ADD, fingerprint

UNDO = "Undo selected layout nets to revision "
# An initially non-native empty workspace has no file for the compiler. Keep
# the native mode and compile an explicit, declaration-free unit in that case.
EMPTY = {"Empty.sysml": "// No design declarations in this draft.\n"}


def _step(w, base, state):
    """History metadata narrows the candidate. State and provenance checks still govern eligibility."""
    require(w.roots is None and not w.frozen and base > 0, "network.undo", base)
    with w.db() as db:
        def receipt(n):
            result = db.execute("SELECT actor,reason FROM history WHERE rev=?", (n,)).fetchone()
            require(result and result[0] == "workbench", "network.undo", n)
            return result[1]
        position = base
        reason = receipt(position)
        if match := re.fullmatch(re.escape(UNDO)+r"([0-9]{1,19})", reason):
            position = int(match[1])
            require(0 < position < base and w.at(db,position)[1] == state, "network.undo", position)
            reason = receipt(position)
        require(reason.startswith(ADD) and position > 0, "network.undo", base)
        doc = reason[len(ADD):]
        previous = w.at(db, position-1)[1]
    return doc, position-1, previous


def identify(w, base, state):
    """Choose at most one changed generated member from the latest host operation."""
    doc,position,previous = _step(w,base,state)
    candidates = [ref for ref in model_board.catalog(state) if ref["doc"] == doc and "netScope" in ref
                  and state.get("native",{}).get(ref["file"]) != previous.get("native",{}).get(ref["file"])]
    require(len(candidates)==1,"network.undo",base)
    return {k:candidates[0][k] for k in ("doc","sha","member")},position,previous


class UndoNetwork:
    kind = "network_undo"

    def __init__(self, w, state, data, base, design, position, prior, review):
        self.design, self.prior = design, prior
        self.base, self.position = base, position
        self.workspace, self.actor = str(w.path), w.actor
        self.current = fingerprint(state)
        self.request = dict(undoNetwork=design,base=base,target=position,current=self.current,review=review)
        doc,sha,member = (design[k] for k in ("doc","sha","member"))
        _, self.units, _, now = model_board._check(w,state,doc,sha,member)
        rows = net_scope.replay(w,state,doc,data,now)
        file = now["file"]
        self.file = file
        files = prior.get("native",{})
        require(sha == prior["bindings"].get(doc,{}).get("sha256") and state["sources"] == prior["sources"]
                and file not in state.get("locked",[]) and state["issues"] == prior["issues"]
                and set(state["items"]) == set(prior["items"]) | set(self.units)
                and all(state["items"].get(k)==v for k,v in prior["items"].items())
                and {k:v for k,v in state["native"].items() if k!=file} == {k:v for k,v in files.items() if k!=file},
                "network.undo",base)
        require(all(d==doc and e.get("origin")=="layout" for d,b in state["bindings"].items()
                    for e in b["links"] if e["id"] in self.units), "network.external", member)
        self.binding = None
        kept = set()
        if file in files:
            _,_,_,old = model_board._check(w,prior,doc,sha,member)
            require("netScope" in old and old["board"] == now["board"], "network.undo", base)
            kept = set(old["netScope"]["networks"])
            inputs = dict(bindings=prior["bindings"],sources=prior["sources"],items={},native={})
            _,info,anchors = layout._prepare(w,inputs,doc,sha,member,net_ids=sorted(kept))
            require(old == info, "network.undo", base)
            self.binding = (info,anchors)
        require(kept < set(now["netScope"]["networks"]), "network.undo", base)
        self.removed = [row for row in rows if row["net"] not in kept]
        self.remaining = len(kept)
        self.empty = not files
        self.edits = [dict(file=file,sha256=now["fileHash"],text=files.get(file))]
        if self.empty:
            require("native" not in prior and not prior["items"] and not prior.get("retired"),
                    "network.undo",base)
            self.edits.append(dict(file="Empty.sysml",sha256=None,text=EMPTY["Empty.sysml"]))

    def stage(self,w,state):
        require(str(w.path)==self.workspace and w.actor==self.actor and fingerprint(state)==self.current,
                "network.changed",self.base)
        binding=state["bindings"][self.design["doc"]]
        binding["links"]=[e for e in binding["links"] if e["id"] not in self.units]

    def finish(self,w,state,checks,preview):
        """Accept only an exact reconstruction, including unrelated bindings, issues and constraints."""
        if self.binding:
            model_board._check(w,state,**self.design)
        if self.empty:
            require(state.get("native")==EMPTY and not state["items"] and not state.get("locked")
                    and not state.get("pin_names"),"network.undo",self.base)
            # The native checker records the empty pin map and dependency
            # list too. Match their exact neutral forms, not arbitrary values.
            expected = dict(self.prior, native=EMPTY, locked=[], pin_names=[], pinned={},
                            nativeView=2, nativeNeighbors={"Empty.sysml":[]})
            unchanged = state == expected and not any(self.prior.get(k) for k in
                          ("locked","pin_names","pinned","nativeNeighbors"))
        else:
            unchanged = state == self.prior
        require(unchanged,"network.undo",self.base)
        eligible = not (checks["evidenceImpact"]["requiresReview"] or checks["routeChanges"]
                        or checks["verification"]["violated"])
        token = fingerprint([self.current,self.position,self.workspace,self.actor,self.design,
                             self.removed,fingerprint(state),checks["modelHash"],checks["verification"],
                             checks["evidenceImpact"],checks["routeChanges"]])
        if not preview:
            require(eligible,"network.blocked",self.base)
            require(self.request["review"]==token,"network.changed",self.base)
        return dict(eligible=eligible,review=token if eligible and preview else None)


def run(lib,key,w,job,preview):
    from .native import patch
    rev,state=w.read()
    require(type(job["base"]) is int and rev==job["base"],"edit.conflict",rev)
    design,position,prior=identify(w,rev,state)
    require(all(k in job and job[k]==v for k,v in design.items()),"network.undo",rev)
    doc=design["doc"]
    sha,data=refresh.read(lib,key,state,doc)
    require(sha==design["sha"],"source.stale",doc)
    plan=UndoNetwork(w,state,data,rev,design,position,prior,job.get("review"))
    result=patch(w,rev,plan.edits,UNDO+str(position),preview=preview,
                 layout=plan.binding,layout_change=plan)
    if preview:
        refresh.read(lib,key,state,doc)
    return dict(sha=sha, revision=result["revision"], saved=result["saved"], remaining=plan.remaining,
                removed=plan.removed, target=position, emptyUnit=plan.empty, **result["network_undo"])
