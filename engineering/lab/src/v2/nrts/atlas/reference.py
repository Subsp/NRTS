"""An explicitly authorised reference-to-draft merge. Only named, independently compiled links.

The reference text stays outside the editable draft. Both are checked immediately before save.
The public client has no file/path input, no source patch field and no write ticket.
"""
from pathlib import Path

from .. import native, notation
from ..kernel import require, digest, packed
from ..store import Workspace, review_digest


ACTOR="reference-review"
APPLY="Apply selected reference relations"
REVERT="Revert last reference relation batch"


class Reference:
    def __init__(self, paths, paths_to_relations):
        self.paths = tuple(Path(x) for x in paths)
        self.files = self.read()
        self.items, checks = native.compile_model(self.files)
        require(not checks["verification"]["violated"], "constraint.violated", "reference")
        self.hash = checks["modelHash"]
        self.spans = {}
        self.relations = {}
        for path in paths_to_relations:
            entries = [v for v in self.items.values() if v["path"] == path and v["kind"] == "connection"]
            require(len(entries)==1, "merge.reference", "unresolved reference")
            item = entries[0]
            kind = {"FlowUsage":"flow", "ConnectionUsage":"connection", "InterfaceUsage":"interface"}.get(item["metaclass"])
            require(kind and not item.get("anonymous"), "merge.reference", "named relation required")
            decl = notation.locate(self.files, item, kind)
            require(not decl.brace and decl.end-decl.start<=1000 and
                    item["id"] not in self.relations and item["left"]!=item["right"],
                    "merge.reference", "independent relation required")
            self.spans[item["id"]] = (item["file"], decl.start, decl.end)
            self.relations[item["id"]] = item
        require(1 <= len(self.relations) <= 12, "merge.scope", "bounded review")

    def read(self):
        from ..library import _child
        require(all(_child(p.parent,p.name)==p and p.stat().st_size<=native.MAX_BYTES for p in self.paths)
                and len({p.name for p in self.paths}) == len(self.paths) <= 64
                and sum(p.stat().st_size for p in self.paths)<=native.MAX_BYTES, "merge.reference","source scope")
        return {p.name:p.read_bytes().decode("utf8") for p in self.paths}

    def subset(self, omit):
        data = dict(self.files)
        for name, lo, hi in sorted((self.spans[k] for k in omit), reverse=True):
            data[name] = data[name][:lo] + data[name][hi:]
        return data

    def source(self, key):
        file,lo,hi = self.spans[key]
        text = self.files[file]
        return dict(file=file, sha=digest(text.encode()), line=1+text[:lo].count("\n"),
                    text=text[lo:hi], id=key, reference=self.hash)

    def initial(self, w):
        require(w.read()[0]==0, "merge.scope", "initialise only once")
        edits = [dict(file=k,text=v,sha256=None) for k,v in self.subset(self.relations).items()]
        native.patch(w,0,edits,"Isolated reference comparison",preview=False)
        require(set(self.missing(w.read()[1]))==set(self.relations),"merge.reference","incomplete baseline")

    @staticmethod
    def signature(e):
        a,b=e["left"],e["right"]
        return e["metaclass"], ((a,b) if e["metaclass"]=="FlowUsage" else tuple(sorted((a,b))))

    def missing(self, state):
        require(self.files==self.read(), "merge.stale", "reference changed")
        items = state["items"]
        missing = [k for k in self.relations if k not in items]
        require(state["native"]==self.subset(missing) and not state["bindings"] and not state["issues"],
                "merge.stale", "local changes or attachments")
        require(items.keys()==self.items.keys()-set(missing) and
                all(value==self.items[k] for k,value in items.items()),"merge.identity","reference base differs")
        seen = {self.signature(e) for e in items.values() if e["kind"]=="connection"}
        for key in missing:
            e=self.relations[key]
            require(all(items[x]["kind"]=="port" for x in (e["left"],e["right"])) and
                    self.signature(e) not in seen, "merge.duplicate", "existing relation")
            seen.add(self.signature(e))
        return missing

    def prepare(self, state, chosen):
        missing = self.missing(state)
        require(type(chosen) in (list,tuple) and 1<=len(chosen)<=12 and all(
            isinstance(x,dict) and set(x)=={"id","left","right"} and
            all(type(y) is str for y in x.values()) for x in chosen), "merge.selection","choose relations")
        keys = [x["id"] for x in chosen]
        require(set(keys)<=set(missing) and len(keys)==len(set(keys)), "merge.duplicate","obsolete or duplicate")
        for x in chosen:
            require(all(x[p]==self.relations[x["id"]][p] for p in ("left","right")),
                    "merge.endpoint", "wrong port")
        files=self.subset(set(missing)-set(keys))
        edits = [dict(file=k,sha256=digest(state["native"][k].encode()),text=v)
                 for k,v in files.items() if state["native"][k]!=v]
        return keys, files, edits

    def inverse(self, reader, rev, state):
        """Only undo the entire most recent reference batch. Never accept client deletion IDs."""
        head=reader.history(1)
        require(rev>=2 and head and head[0]["revision"]==rev and head[0]["actor"]==ACTOR
                and head[0]["reason"]==APPLY, "merge.undo", "last change is not an application")
        _, previous=reader.read(rev-1)
        old=set(self.missing(previous))
        now=set(self.missing(state))
        require(now<old and set(head[0]["changed"])==old-now, "merge.undo","reference delta")
        for field in ("bindings","sources","issues","locked","pin_names","pinned","retired",
                      "assemblies","procedure","operating"):
            require(previous.get(field)==state.get(field), "merge.undo",field)
        keys=[k for k in self.relations if k in old-now]
        files=previous["native"]
        edits=[dict(file=k,sha256=digest(state["native"][k].encode()),text=v)
               for k,v in files.items() if v!=state["native"][k]]
        return keys,files,edits,previous["items"]

    def apply(self, lib, key, job, preview):
        reader = lib.workspace(key)
        cfg = lib.projects[key]
        require(cfg.get("comparison") is self and cfg["draft"] and reader.roots is None and not reader.frozen,
                "library.read_only","scope")
        rev, s = reader.read()
        require(type(job["base"]) is int and rev==job["base"], "edit.conflict", rev)
        undo=job["kind"]=="reference_revert"
        if undo:
            keys,after,edits,expected=self.inverse(reader,rev,s)
        else:
            keys,after,edits=self.prepare(s,job["chosen"])
            expected={**s["items"], **{k:self.relations[k] for k in keys}}
        def allowed():
            return all(e["file"] in lib.projects[key].get("reference_files",()) for e in edits)
        require(allowed(), "merge.scope","file")
        require(preview or (job.get("reference")==self.hash and job.get("reviewed")==tuple(keys)
                and job.get("sha")==digest(packed(after).encode()) and isinstance(job.get("review"),str)),
                "merge.stale","reference review")

        def validate(folder, files, rows, items, origins):
            require(items==expected and files==after, "merge.identity","unreviewed change")

        def recheck(before, current):
            require(lib.workspace(key).path==reader.path and lib.projects[key].get("draft")
                    and lib.projects[key].get("comparison") is self and self.read()==self.files
                    and allowed() and current["items"]==expected and current["native"]==after and before==s,
                    "merge.stale","comparison changed")

        writer=Workspace(reader.path, actor=ACTOR,read_only=preview,before_save=recheck)
        result=native.patch(writer,rev,edits,REVERT if undo else APPLY,
                preview=preview, expected_review=None if preview else job["review"], inspect_graph=validate)
        checks=result["checks"]
        if preview:
            require(set(result["changed"])==set(keys) and not result["truncated"], "merge.delta","review differences")
            require(not checks["verification"]["violated"] and not checks["routeChanges"] and
                    not checks["evidenceImpact"]["requiresReview"] and not result["issues"],
                    "merge.validation","review blockers")
        return dict(revision=result["revision"], saved=result["saved"], sha=checks["modelHash"],
                    review=review_digest(checks,result["issues"]), chosen=keys, reference=self.hash, undo=undo,
                    sources=[self.source(k) for k in keys])


def lesson():
    from ..studio import EXAMPLES
    from .vocabulary import BASE
    return Reference(sorted((EXAMPLES/"system").glob("*.sysml")),
                     [BASE+name for name in ("boardHarness","coupling","frameTransfer")])


def enable(lib, ref):
    draft,= [p for p in lib.projects.values() if p["folder"]=="comparison"]
    draft.update(comparison=ref,reference_files=sorted({v[0] for v in ref.spans.values()}))
