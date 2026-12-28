"""Re-type a previously generated, intact layout without overwriting independent work."""
from collections import Counter

from . import layout, model_board, refresh
from .kernel import digest, packed, require, UNITS


def fingerprint(value):
    return digest(packed(value).encode())


def members(state,doc,member):
    views=[r for r in model_board.catalog(state) if r["doc"]==doc and r["member"]==member]
    require(len(views)==1,"retag.member",member)
    file=views[0]["file"]
    return file,{uid for uid,e in state["items"].items() if e.get("file")==file}


def pending(state,ids):
    return {key:issue for key,issue in state["issues"].items() if
            issue["kind"] in ("source.changed","source.subject_changed") and
            ids.intersection(issue["targets"])}


def proof_links(bindings,ids,origin):
    return [(doc,l) for doc,b in bindings.items() for l in b["links"]
            if l.get("origin")==origin and l["id"] in ids]


def historical(w,state,doc,sha,member,schedule,ids):
    """A superseded binding is eligible only with a complete, immutable prior proof set."""
    retired=pending(state,ids)
    if not retired:
        return state,[]
    revs=set()
    for issue in retired.values():
        detail=issue["detail"]
        require(issue["source"]==schedule and issue["kind"]=="source.changed" and
                detail.get("origin")=="layout_schedule" and "linkHash" in detail and
                type(detail.get("priorRevision")) is int, "retag.history",issue["id"])
        revs.add(detail["priorRevision"])
    require(len(revs)==1 and not proof_links(state["bindings"],ids,"layout_schedule"),
            "retag.history",member)
    _,old=w.read(revs.pop())
    require(old["bindings"][doc]["sha256"]==sha and members(old,doc,member)[1]==ids,
            "retag.history",member)
    expected=Counter((d,fingerprint(link),link["id"],old["bindings"][d]["sha256"]) for d,link in
                     proof_links(old["bindings"],ids,"layout_schedule"))
    actual=Counter((i["source"],i["detail"]["linkHash"],i["targets"][0],i["detail"]["previous"])
                   for i in retired.values())
    require(expected==actual and expected,"retag.history",member)
    return old,sorted(retired)


def values(links):
    """One literal assertion per design instance. Never fold records by reference or part number."""
    return {l["component"]:dict(fields=l["fields"],locator=l["locator"]) for l in links
            if l.get("fields") and (l.get("kind")=="part" or l.get("origin")=="layout_schedule")}


def compare(old,new):
    require(set(old)<=set(new),"retag.loss",len(set(old)-set(new)))
    changes=[]
    for component,match in sorted(new.items()):
        before=old.get(component)
        fields=match["fields"]
        if before:
            prior=before["fields"]
            require(all(fields.get(k)==prior.get(k) for k in
                ("design_sha256","board_key","pcb_key","component_key","board","ref","quantity")),
                "retag.identity",fields["ref"])
            if "property" in prior:
                require(fields.get("property")==prior["property"] and
                        UNITS.get(fields.get("unit"))==UNITS[prior["unit"]],"retag.loss",fields["ref"])
        if before!=match:
            changes.append(dict(component=component,before=before,after=match))
    return changes


class Retag:
    kind = 'retag'

    def __init__(self,w,state,base,doc,sha,member,schedule,schedule_sha,review=None):
        require(w.roots is None and not w.frozen and doc!=schedule,"access.native",doc)
        self.inputs=dict(base=base,doc=doc,sha=sha,member=member,schedule=schedule,schedule_sha=schedule_sha)
        self.request=dict(retag=self.inputs,review=review)
        self.workspace=str(w.path)
        self.actor=w.actor
        file,self.ids=members(state,doc,member)
        old,self.resolve=historical(w,state,doc,sha,member,schedule,self.ids)
        ref,units,checked,prior=model_board._check(w,old,doc,sha,member)
        require("netScope" not in prior,"network.scope",member)
        require(ref["file"]==file and set(units)==self.ids and file in state["native"] and
                old["native"][file]==state["native"][file] and
                all(state["items"][i]==units[i] for i in self.ids),"retag.local_edits",file)
        # The earlier design evidence is checked before any link is detached from the staging state.
        board_links=proof_links(state["bindings"],self.ids,"layout")
        expected=proof_links(checked,self.ids,"layout")
        require(board_links and Counter(map(fingerprint,board_links))==Counter(map(fingerprint,expected)),
                "retag.history",file)
        old_material=proof_links(checked,self.ids,"layout_schedule")
        require(all(k==schedule for k,_ in old_material),"retag.schedule",schedule)
        foreign=[l for b in state["bindings"].values() for l in b["links"]
                 if l["id"] in self.ids and l.get("origin") not in ("layout","layout_schedule")]
        require(not foreign,"retag.other_evidence",file)
        fresh=dict(bindings=state["bindings"],sources=state["sources"],items={},native={})
        self.edit,self.info,self.anchors=layout._prepare(w,fresh,doc,sha,member,schedule,schedule_sha)
        require(self.info["file"]==file and self.info["board"]==prior["board"] and
                all(prior[k]==self.info[k] for k in ("components","pads","nets","connections","padsWithoutNet")),
                "retag.identity",file)
        self.edit["sha256"]=prior["fileHash"]
        self.changes=compare(values([l for _,l in old_material]),values(self.anchors))
        self.previous=prior.get("schedule",{}).get("sha256")
        self.changed=self.previous!=schedule_sha or prior["fileHash"]!=self.info["fileHash"] or bool(self.resolve)
        self.identity=fingerprint([self.inputs,prior,self.info,self.anchors,self.resolve,self.changes])
        self.intact={k:v for k,v in state["issues"].items() if k not in self.resolve}

    def stage(self,w,state):
        current=Retag(w,state,**self.inputs)
        require(current.identity==self.identity and self.changed,"retag.changed",self.inputs["member"])
        for source in (self.inputs["doc"],self.inputs["schedule"]):
            b=state["bindings"][source]
            b["links"]=[l for l in b["links"] if l["id"] not in self.ids or
                        l.get("origin") not in ("layout","layout_schedule")]
        for key in self.resolve:
            del state["issues"][key]

    def finish(self,w,state,checks,preview):
        # Verify the newly compiled member, endpoints and full citation multiset again.
        doc,sha,member=(self.inputs[k] for k in ("doc","sha","member"))
        model_board._check(w,state,doc,sha,member)
        intact=state["issues"]==self.intact
        eligible=bool(self.changed and intact and not checks["evidenceImpact"]["requiresReview"] and
                      not checks["routeChanges"] and not checks["verification"]["violated"])
        token=fingerprint([self.identity,self.workspace,self.actor,checks["modelHash"],checks["verification"],
                           checks["evidenceImpact"],checks["routeChanges"],sorted(state["issues"])])
        if not preview:
            require(eligible,"retag.blocked",member)
            require(self.request["review"]==token,"retag.changed",member)
        return dict(eligible=eligible,review=token if eligible and preview else None,changes=self.changes,
                    resolves=len(self.resolve),resolved=0 if preview else len(self.resolve),
                    previous=self.previous,physicalApplicability="unknown")


def run(lib,key,w,job,preview):
    from .native import patch
    base,state=w.read()
    require(type(job["base"]) is int and base==job["base"],"edit.conflict",base)
    doc,schedule,member=job["doc"],job["schedule"],job["member"]
    require(all(type(x) is str and 0<len(x)<=256 for x in (doc,schedule,member)),"library.request","retag")
    sha=refresh.read(lib,key,state,doc)[0]
    material=refresh.read(lib,key,state,schedule)[0]
    require(sha==job["sha"],"source.stale",doc)
    plan=Retag(w,state,base,doc,sha,member,schedule,material,job.get("review"))
    if not plan.changed:
        require(preview,"retag.changed",doc)
        return dict(eligible=False,sha=sha,unchanged=True,saved=False,revision=base)
    result=patch(w,base,[plan.edit],"Recheck exact design materials",preview=preview,
                 layout=(plan.info,plan.anchors),layout_change=plan)
    return dict(sha=sha,fileHash=plan.info["fileHash"],schedule=plan.info["schedule"],
                saved=result["saved"],revision=result["revision"],unchanged=False,**result["retag"])
