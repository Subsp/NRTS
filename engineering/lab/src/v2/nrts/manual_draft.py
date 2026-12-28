"""Host-authorized native declarations, without an equipment link or an operating verdict."""
import secrets

from . import manuals,native,operating,refresh
from .kernel import require

MAX_DECLARATIONS=32
KIND="datasheet"


def inputs(state):
    return {doc:b["sha256"] for doc,b in state["bindings"].items()
            if b.get("snapshot") and b["ext"] in manuals.TYPES}


def reopen(lib,key,state):
    """Recheck even sources without matches. They were part of the conflict search."""
    for doc in sorted(inputs(state)):
        refresh.read(lib,key,state,doc)


def verify_bound(w,state):
    """Publication/audit must reproduce all auto-generated declarations and all six citations."""
    checked=set()
    paired={b["operating"]["source"] for b in state["bindings"].values() if b.get("operating")}
    for doc,b in state["bindings"].items():
        if doc in paired or b["ext"] not in manuals.TYPES:
            continue
        if not b.get("generated") and not any(l.get("origin")==KIND for l in b["links"]):
            continue
        edit,prepared=operating._generated(w,state,doc,b["sha256"],KIND)
        require(state["native"].get(edit["file"])==edit["text"],"manual.generated",doc)
        operating._link_hashes(state,doc,KIND,prepared)
        checked.add(doc)
    if checked:
        # A document added after the original preview may contradict a
        # generated reference without changing its bytes or its citations.
        book=manuals.catalog(w,state,inputs(state))
        for row in book["rows"]:
            if row["doc"] in checked:
                require(row.get("comparison")!="conflicting","manual.competing",row["doc"])


class Sheet:
    """The same two-phase transaction hook as an operating pair, with no demand, rules or assembly."""

    def __init__(self,w,state,base,doc,book,review):
        self.actor=w.actor
        self.workspace=str(w.path)
        self.base=base
        self.doc=doc
        self.pins=inputs(state)
        require(self.pins==book["pins"] and doc in self.pins,"manual.stale",doc)
        require(not any(b.get("operating",{}).get("source")==doc for b in state["bindings"].values()),
                "manual.paired",doc)
        binding=state["bindings"][doc]
        require(binding.get("generated") or not any(l.get("origin")==KIND for l in binding["links"]),
                "manual.generated",doc)
        self.sha=self.pins[doc]
        self.request=dict(handbook=dict(base=base,doc=doc,pins=self.pins,fingerprint=book["fingerprint"]),
                          review=review)
        self.rows=[r for r in manuals.filtered(book,{}) if r["doc"]==doc]
        require(self.rows and not book["reports"][doc]["partial"],"manual.incomplete",doc)
        require(all(r["result"]=="parsed" and set(r["proof"])==set(manuals.PROOFS) for r in self.rows),
                "manual.competing",doc)
        require(len(self.rows)<=MAX_DECLARATIONS,"manual.too_many",len(self.rows))
        self.edit,self.prepared=operating._generated(w,state,doc,self.sha,KIND)
        facts=operating._facts(w,state,KIND,self.prepared)
        self.resolve,self.changes=operating._baseline(w,state,doc,KIND,facts)
        self.attributes=len(facts)
        require(self.attributes==sum(len(r["values"]) for r in self.rows),"manual.snapshot",doc)
        self.identity=operating._hash([self.request["handbook"],self.edit,self.prepared,self.resolve,self.changes])
        self.unchanged=bool(state["bindings"][doc].get("generated") and not self.resolve)
        if self.unchanged:
            require(not self.changes and state["native"][self.edit["file"]]==self.edit["text"],"manual.generated",doc)

    def stage(self,w,state):
        # Read the immutable record blocks again *inside* the write transaction.
        book=manuals.catalog(w,state,inputs(state))
        fresh=Sheet(w,state,self.base,self.doc,book,None)
        require(not fresh.unchanged and self.identity==fresh.identity,"manual.stale",self.doc)
        b=state["bindings"][self.doc]
        b["links"]=[l for l in b["links"] if l.get("origin")!=KIND]
        for issue in self.resolve:
            del state["issues"][issue]

    def finish(self,state,checks,preview):
        citations=sum(operating._link_hashes(state,self.doc,KIND,self.prepared).values())
        require(citations==6*self.attributes,"manual.snapshot",self.doc)
        eligible=(not checks["verification"]["violated"] and not checks["routeChanges"]
                  and not checks["evidenceImpact"]["requiresReview"])
        token=operating._hash([self.identity,self.workspace,self.actor,checks["modelHash"],checks["verification"],
                              checks["routeChanges"],checks["evidenceImpact"],state["issues"]])
        if not preview:
            require(eligible and self.request["review"]==token,"manual.stale",self.doc)
        return dict(eligible=eligible,review=token if eligible and preview else None,citations=citations)

    def entries(self):
        # Group bounds only by their actual source row. A located revision
        # change may preserve a numerical value and still needs to be shown.
        before={}
        for change in self.changes:
            new=change["after"]
            key=(new["index"],new["path"].rsplit("::",1)[-1])
            before[key]=change["before"]
        return [dict(row,previous={k:before[(row["index"],k)] for k in row["values"]
                                  if (row["index"],k) in before}) for row in self.rows]


def run(lib,key,w,job,preview):
    base,state=w.read()
    require(type(job["base"]) is int and base==job["base"],"edit.conflict",base)
    doc=job["doc"]
    pins=inputs(state)
    require(isinstance(doc,str) and doc in pins,"library.source","authorized handbook required")
    require(preview or job["sha"]==pins[doc] and job.get("review"),"manual.stale",doc)
    book=manuals.catalog(w,state,pins,lib=lib,key=key)
    sheet=Sheet(w,state,base,doc,book,job.get("review"))
    result=dict(sha=sheet.sha,fileHash=sheet.prepared[0]["fileHash"],pins=pins,rows=sheet.entries(),
                attributes=sheet.attributes,replacements=len(sheet.resolve),changes=len(sheet.changes),
                unchanged=sheet.unchanged,physicalApplicability="unknown",documents=len(pins))
    if sheet.unchanged:
        require(preview,"manual.stale",doc)
        return dict(result,revision=base,saved=False,eligible=False,citations=6*sheet.attributes)
    receipt=native.patch(w,base,[sheet.edit],"Recheck document declarations "+doc,
                         preview=preview,token=None if preview else secrets.token_hex(24),
                         datasheet=sheet.prepared,operating=sheet)
    if preview:
        reopen(lib,key,state)
    return dict(result,**receipt["operating"],revision=receipt["revision"],saved=receipt["saved"],
                issues=receipt["issues"],verification=receipt["checks"]["verification"])
