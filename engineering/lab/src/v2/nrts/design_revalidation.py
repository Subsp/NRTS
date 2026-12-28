"""Strict, separately authorised revalidation of an equivalent native design archive.

A changed archive is stale until a fresh host preview has been confirmed. Ordinary
refresh still invalidates every dependent statement. This operation is limited to
an entire proven-identical design payload and complete, generated layout evidence.
"""
from collections import Counter
from copy import deepcopy
import json

from . import archive_witness, layout, model_board, native, net_scope, refresh
from .kernel import Problem, digest, packed, require
from .store import decode, record_issue


def stamp(v):
    return digest(packed(v).encode())


class StagedRecords:
    """Verify the incoming compressed chunks before the transaction installs them."""
    def __init__(self,descriptor,blocks):
        self.descriptor=descriptor
        self.blocks=blocks

    def source_rows(self,descriptor):
        require(descriptor==self.descriptor,"source.block_integrity","wrong descriptor")
        n=0
        for key in descriptor["blocks"]:
            block=self.blocks.get(key)
            require(block and digest(block)==key,"source.block_integrity","missing chunk")
            rows=decode(block)
            require(0<len(rows)<=descriptor["size"],"source.block_integrity","invalid row count")
            n+=len(rows)
            yield from rows
        require(n==descriptor["count"],"source.block_integrity","incomplete records")


class Occurrences:
    """Bidirectional native identities. A fact includes both ends and the owning member."""
    def __init__(self,reader,state,doc):
        self.by_record={}
        self.unique={}
        sha=state["bindings"][doc]["sha256"]
        # Native design snapshot rows always emit all entities ahead of their facts.
        for row in reader.source_rows(state["sources"][doc]):
            loc=row["locator"]
            if "entity" in loc:
                data=json.loads(row["text"])
                key=loc["entity"]
                require(key==data["id"] and loc["nativeKey"]==data["nativeKey"]
                        and loc["member"]==data["source"]["archiveMember"]
                        and loc.get("line")==data["source"].get("recordLine"),
                        "archive.locator","wrong entity")
                ident=stamp(["occurrence",data["kind"],data["nativeKey"]])
            elif "fact" in loc:
                data=json.loads(row["text"])
                if data["predicate"]=="memberBelongsToArtifactSnapshot":
                    continue
                key=loc["fact"]
                require(key==data["factId"] and data["documentId"]==doc and data["sha256"]==sha
                        and data["validationStatus"]=="verified","archive.locator","wrong fact")
                ends=[]
                for field in ("subjectRef","objectRef","nativeMemberRef"):
                    ref=data.get(field)
                    if ref is None:
                        ends.append(None)
                    else:
                        require(ref in self.by_record,"archive.identity","unknown endpoint")
                        ends.append(self.by_record[ref])
                ident=stamp(["fact",data["predicate"],ends,data["sources"],data.get("parserVersion")])
            else:
                raise Problem("archive.locator","not a native record")
            require(key not in self.by_record and ident not in self.unique,
                    "archive.identity","ambiguous occurrence")
            self.by_record[key]=ident
            self.unique[ident]=key

    def find(self,prior,key):
        ident=prior.by_record.get(key)
        require(ident and ident in self.unique,"archive.identity","record not reproduced")
        return self.unique[ident]

    def links(self,links):
        # Record numbers, quote IDs and row indices change across snapshots.
        # Require a bijection of endpoint identity, subject, role and provenance.
        return Counter(stamp([row["id"],row["subject"],row["role"],row["label"],
                              row["status"],self.by_record[row["record"]]]) for row in links)


def supports(state,doc):
    b=state["bindings"][doc]
    links=b["links"]
    if (not links or not b.get("snapshot") or b["ext"] not in (".epro2",".epro")
            or any(v.get("origin")!="layout" for v in links)):
        return False
    targets={row["id"] for row in links}
    if any(i["kind"] in ("source.changed","source.subject_changed") and
           (i["source"]==doc or targets.intersection(i["targets"])) for i in state["issues"].values()):
        return False
    for b2 in state["bindings"].values():
        for link in b2["links"]:
            if (link.get("designSource")==doc or doc in link.get("depends",())
                    or (link["id"] in targets and link.get("origin")!="layout")):
                return False
    return not any(doc in g.get("inputs",{}) for g in state.get("assemblies",{}).values())


def validate(lib,key,w,state,base,doc,sha,data,change,blocks,desc):
    prior=state["bindings"][doc]
    require(supports(state,doc),"archive.scope","requires isolated generated layout evidence")
    require(sha!=prior["sha256"] and sha==digest(data),"source.stale",doc)
    require(not any(k!=doc and b["sha256"]==sha for k,b in state["bindings"].items()),
            "library.duplicate_source",doc)
    target=deepcopy(state)
    change(target,state,base)
    b=target["bindings"][doc]
    witness=archive_witness.same_payload(prior,data,b.get("designContents"))
    require(witness,"archive.contents","exact design payload not proved")
    require(not b["links"] and target["items"]==state["items"] and target["native"]==state["native"],
            "archive.scope","unexpected structural change")
    require(all(target["bindings"][k]==other for k,other in state["bindings"].items() if k!=doc),
            "archive.scope","other bindings changed")
    refs=[r for r in model_board.catalog(state) if r["doc"]==doc]
    require(0<len(refs)<=32,"archive.scope","layout bounds")
    w.verify_source_blocks(state["sources"][doc])
    staged=StagedRecords(desc,blocks)
    old=Occurrences(w,state,doc)
    new=Occurrences(staged,target,doc)
    require(old.unique.keys()==new.unique.keys(),"archive.identity","changed native records")
    order=prior.get("layoutOrder",{})
    b["layoutOrder"]={new.find(old,v["record"]):order.get(v["record"],v["record"])
                      for v in prior["links"] if v["role"] in ("Component","Pad","Net")}
    require(len(set(b["layoutOrder"].values()))==len(b["layoutOrder"]),
            "archive.identity","duplicate presentation rank")
    checked_files=[]
    for ref in refs:
        _,units,_,previous=model_board._check(w,state,doc,prior["sha256"],ref["member"])
        member=new.find(old,ref["member"])
        requested=ref.get("netScope",{}).get("networks")
        ids=[new.find(old,k) for k in requested] if requested else None
        catalog=dict(bindings=target["bindings"],sources=target["sources"],items={},native={})
        _,info,anchors=layout._prepare(staged,catalog,doc,sha,member,net_ids=ids)
        require(info["file"]==previous["file"] and info["fileHash"]==previous["fileHash"]
                and info["board"]==new.find(old,previous["board"]),
                "archive.model","generated file or board changed")
        if ids:
            net_scope.replay(staged,target,doc,data,info)
        layout.bind(target,(info,anchors))
        checked_files.append(dict(file=info["file"],modelHash=info["fileHash"],
                                  subjectCount=len(units),nets=info["nets"],pads=info["pads"],
                                  oldMember=ref["member"],newMember=member))
    require(old.links(prior["links"])==new.links(b["links"]),
            "archive.evidence","evidence set changed")
    for f in checked_files:
        model_board._check(staged,target,doc,sha,f["newMember"])
    # Only retire exact transient invalidations caused by this replacement. Never
    # remove a previously pending issue, even if the design happens to be equal.
    expected={"issues":{}}
    for link in prior["links"]:
        record_issue(expected,"source.changed",doc,[link["id"]],
                     dict(previous=prior["sha256"],locator=link["locator"],quote_hash=digest(link["quote"].encode())))
    require(len(expected["issues"])==len(prior["links"]),"archive.evidence","nonunique old claims")
    for uid,issue in expected["issues"].items():
        require(uid not in state["issues"] and target["issues"].get(uid)==issue,
                "archive.evidence","cannot prove issue origin")
        del target["issues"][uid]
    require(target["issues"]==state["issues"],"archive.issues","independent issues changed")
    for k in set(target)|set(state):
        if k not in ("bindings","sources"):
            require(target.get(k)==state.get(k),"archive.scope","collateral change")
    checks=native.check_state(target)
    require(not checks["errors"],"archive.model","failed native check")
    receipt=dict(previous=prior["sha256"],current=sha,base=base,witness=witness,
                 contentHash=b["designContents"]["membersHash"],members=b["designContents"]["count"],
                 recordCount=len(new.unique),rechecked=len(b["links"]),files=checked_files,
                 priorLinkHash=stamp(prior["links"]),currentLinkHash=stamp(b["links"]),
                 indexHash=stamp(target["items"]),modelHash=stamp(target["native"]))
    b["designRevalidation"]=receipt
    return target,receipt


def run(lib,key,w,job,preview):
    from .sources import prepare_import
    base,state=w.read()
    require(type(job["base"]) is int and job["base"]==base,"edit.conflict",base)
    doc=job["doc"]
    sha,data=refresh.read(lib,key,state,doc,current=False)
    b=state["bindings"][doc]
    require(preview or job.get("sha")==sha,"source.stale",doc)
    require(supports(state,doc),"archive.scope","layout-only scope required")
    change,blocks,desc,count=prepare_import(base,doc,data,b["ext"],True,True)
    target,receipt=validate(lib,key,w,state,base,doc,sha,data,change,blocks,desc)
    review=stamp([receipt,desc,target["bindings"][doc]["layoutOrder"]])
    require(preview or review==job.get("review"),"archive.changed","different evidence")
    def install(current,before,rev):
        require(base==rev and current==state,"edit.conflict",rev)
        require(refresh.read(lib,key,current,doc,current=False)[0]==sha,"source.stale",doc)
        current["bindings"][doc]=target["bindings"][doc]
        current["sources"][doc]=desc
        return {}
    r=w.transact(base,"Revalidate equivalent native design archive "+doc,install,blocks=blocks,preview=preview)
    return dict(sha=sha,previous=b["sha256"],review=review,saved=r["saved"],revision=r["revision"],
                issues=r["issues"],parsedIssues=count,invalidated=0,revalidation=receipt,
                impact=refresh.page(state,refresh.affected(state,doc)))
