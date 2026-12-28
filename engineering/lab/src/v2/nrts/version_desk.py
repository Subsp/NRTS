"""Local host controls for reviewed native versions. No agent or arbitrary output path."""
import json
import re
import secrets
import tempfile
import time
from pathlib import Path

from .kernel import Problem, digest, packed, require
from .library import _child, _identity
from .native import load
from .native_versions import INDEX, NativeVersions
from .store import Workspace, changed


class _CatalogVersions(NativeVersions):
    def __init__(self, lib, key):
        self.lib = lib
        self.key = key
        super().__init__(Workspace(lib.workspace(key).path, actor="workbench-versions"))

    def _checked_manifest(self, base, state):
        from .model_seed import verify
        verify(self.lib,self.key,state)
        from . import formal_edits
        if formal_edits.FIELD in state:
            formal_edits.verify_files(self.lib,self.key,self.w,state)
        index, checks = super()._checked_manifest(base, state)
        # In addition to auditing the saved rows, verify the actual authorized local copies.
        for doc, binding in state["bindings"].items():
            if not binding["links"]:
                continue
            from .intake import source as approved_source
            require(doc in self.lib.sources or (binding.get("inboxPath") and
                    binding.get("inbox") == self.lib.projects[self.key].get("inbox")), "release.unlisted", doc)
            source = approved_source(self.lib, self.key, state, doc)
            require(source.suffix.lower() == binding["ext"] and source.stat().st_size <= 40*1024**2
                    and digest(source.read_bytes()) == binding["sha256"], "source.stale", doc)
        return index, checks

    def review(self, base):
        p = self.plan(base, diff=True)
        _, current = self.w.read(base)
        before = {}
        if p["head"]:
            index, files = self.read(p["head"])
            _, previous = self.w.read(index["revision"])
            before = previous["items"]
            require(previous["native"] == files and digest(packed(before).encode()) == index["indexHash"],
                    "release.history_mismatch", index["revision"])
        p["graph"] = _delta(before, current["items"])
        # A numeric edit can leave every index key unchanged. Expose the value change
        # at a checked coordinate, not by parsing diff context or guessing a unit.
        p["literals"] = []
        p["uncheckedLiterals"] = 0
        if p["head"]:
            from .variants import _literal
            touched = {x["file"] for x in p["files"]}
            for key in sorted(before.keys() & current["items"].keys()):
                old,new = before[key],current["items"][key]
                if not (new["file"] in touched and old["kind"] == new["kind"] == "attribute"
                        and old["path"] == new["path"] and not new.get("anonymous")
                        and not new.get("projectionOnly")):
                    continue
                try:
                    a,b = _literal(previous,key),_literal(current,key)
                except Problem:
                    p["uncheckedLiterals"] += 1
                    continue
                if a!=b:
                    p["literals"].append(dict(path=new["path"],before=a,after=b))
        p["diff"] = {k: "".join(lines) for k, lines in p["diff"].items()}
        p["fileCount"] = len(current["native"])
        p["modelSourceCount"] = len(current.get("modelSeed",{}).get("units",{}))
        p["sourceCount"] = sum(bool(b["links"]) for b in current["bindings"].values())
        return p

    def recover_bound(self, job):
        """Materialize a read-only local snapshot without copying investigations, tickets or aliases."""
        from .variants import _check_sources, _populate, _stamp
        base, head, commit = job["base"], job["head"], job["commit"]
        with self.w.db(True) as db:
            require(self.w.at(db)[0] == base and self.head() == head, "release.stale", base)
            audit = self.audit(commit)
            _, original = self.w.at(db, audit["revision"])
            require(audit == job["audit"] and _stamp(original) == job["seal"], "release.review_required", commit)
            _check_sources(self.lib, self.key, self.w, original)
            name = "review-" + commit[:10] + "-" + secrets.token_hex(6)
            destination = self.lib.root / name
            with tempfile.TemporaryDirectory(dir=self.lib.root) as temp:
                path = Path(temp) / "fresh"
                _, result = _populate(db, path, original, commit, purpose="local-review")
                require(result["modelHash"] == audit["modelHash"] and
                        result["citationCount"] == audit["citationCount"], "release.reopen", commit)
                self.export(commit, path / "model")
                _check_sources(self.lib, self.key, self.w, original)
                require(self.head() == head, "release.stale", head)
                require(destination.parent.resolve() == self.lib.root and
                        not destination.exists() and not destination.is_symlink(), "release.destination", name)
                path.rename(destination)
        key = secrets.token_hex(16)
        owner = self.lib.projects[self.key]
        authority = {a:owner[a] for a in ("inbox", "approved", "inbox_id") if a in owner}
        pins = {doc:(tuple(b["inboxPath"]), b["sha256"]) for doc,b in original["bindings"].items()
                if b.get("inboxPath") and b.get("snapshot") and b.get("inbox") == owner.get("inbox")}
        project = dict(**authority, name=f"带依据恢复 · 修订 {audit['revision']} · {name[-6:]}",
                       folder=name, draft=False, recovered=commit, review_sources=pins,
                       identity=_identity(_child(destination, "work.sqlite")))
        with self.lib.lock:
            self.lib.projects = {**self.lib.projects, key:project}
        return dict(**audit, project=key, folder=name, evidenceIncluded=True,
                    documents=len(original["bindings"]), elements=len(original["items"]),
                    files=sorted(original["native"]))

    def recover(self, job):
        base, head, commit = job["base"], job["head"], job["commit"]
        # Serialize with draft writers and publishers until the fresh workspace is complete.
        with self.w.db(True) as db:
            require(self.w.at(db)[0] == base and self.head() == head, "release.stale", base)
            audit = self.audit(commit)
            require(audit == job["audit"], "release.review_required", commit)
            _, original = self.w.read(audit["revision"])
            name = "recovered-" + commit[:10] + "-" + secrets.token_hex(6)
            destination = self.lib.root / name
            with tempfile.TemporaryDirectory(dir=self.lib.root) as temp:
                path = Path(temp) / "fresh"
                export = path / "model"
                self.export(commit, export)
                index = json.loads((export / INDEX).read_bytes())
                fresh = Workspace(path)
                load(fresh, 0, [export / f for f in sorted(index["files"])],
                     index["locked"], index["pin_names"])
                _, state = fresh.read()
                for field in ("items", "native", "locked", "pinned", "pin_names"):
                    require(state.get(field) == original.get(field), "release.reopen", field)
                require(not state["bindings"] and not state["sources"] and not state["issues"]
                        and self.head() == head, "release.reopen", "fresh model only")
                require(not destination.exists() and not destination.is_symlink(), "release.destination", name)
                path.rename(destination)
        # Register only this validated result and never edit the user's catalog on disk.
        key = secrets.token_hex(16)
        project = dict(name=f"恢复 · 修订 {audit['revision']} · {name[10:]}", folder=name, draft=False,
                       identity=_identity(_child(destination, "work.sqlite")), recovered=commit)
        with self.lib.lock:
            self.lib.projects = {**self.lib.projects, key: project}
        return dict(**audit, project=key, folder=name, evidenceIncluded=False,
                    elements=len(state["items"]), files=sorted(state["native"]))


class _Inspection(_CatalogVersions):
    """Use the same release checks without creating a Git database or any approval."""
    def __init__(self,lib,key):
        self.lib,self.key=lib,key
        self.w=lib.workspace(key)
        self.repo=self.w.path/self.directory
        require(self.repo.resolve()==self.repo,"release.path","invalid repository")
        if self.repo.exists():
            require((self.repo/"HEAD").is_file() and
                    self.git("rev-parse","--is-bare-repository").strip()==b"true","release.path","not bare")

    def head(self):
        return super().head() if self.repo.exists() else ""

    def git(self,*args,**kwargs):
        require(args and args[0] in ("log","rev-parse","merge-base","ls-tree","cat-file") and
                "data" not in kwargs,"access.release","inspection only")
        return super().git(*args,**kwargs)


def _delta(before, after):
    def row(items, key):
        item = items.get(key)
        if not item:
            return None
        result = dict(kind=item["kind"], path=item["path"])
        if item["kind"] == "connection":
            result.update(left=items[item["left"]]["path"], right=items[item["right"]]["path"])
        return result

    keys = changed(before, after)
    return [dict(before=row(before, k), after=row(after, k)) for k in keys]


def inspect_version(lib,key,args):
    """Run the exact preview checks without issuing or retiring any host approval."""
    require(args.get("action") in ("history","options","compare","compare_page","review",
                                  "fork_review","merge_review","restore","restore_bound"),
            "access.release","inspection only")
    return _request(lib,key,args,inspect_only=True)


def request(lib,key,args):
    return _request(lib,key,args,inspect_only=False)


def _request(lib,key,args,*,inspect_only):
    """Opaque single-use reviews, separate from draft tickets. Never expose Git command arguments."""
    project = lib.projects[key]
    require(project["draft"] and project.get("versions"), "access.release", "host opt-in required")
    op = args.get("action")
    fields = {"fork_review":{"commit","name"}, "fork":{"ticket"}, "options":set(),"compare":{"left","right"},
              "compare_page":{"left","right","stamp","category","offset","limit"},
              "merge_review":{"peer","choices"},"merge":{"ticket"},
              "history": set(), "review": set(), "restore": {"commit"},
              "publish": {"ticket"}, "recover": {"ticket"}, "restore_bound":{"commit"}, "recover_bound":{"ticket"}}
    require(isinstance(op, str) and op in fields and set(args) == fields[op] | {"action", "base", "client"}
            and type(args["base"]) is int and isinstance(args["client"], str)
            and re.fullmatch("[0-9a-f]{32}", args["client"]), "library.request", "versions")
    base, client = args["base"], args["client"]
    w = lib.workspace(key)
    require(w.read()[0] == base, "release.stale", base)
    from . import variants
    if op in ("publish", "recover","recover_bound","fork","merge"):
        ticket = args["ticket"]
        require(isinstance(ticket, str), "library.request", "ticket")
        with lib.lock:
            job = lib.reviews.get(ticket)
            require(job and job["key"] == key and job["client"] == client and job["action"] == op
                    and job["base"] == base and job["expiry"] > time.monotonic(), "library.expired", op)
            del lib.reviews[ticket]
        versions = _CatalogVersions(lib, key)
        if op == "recover_bound":
            return versions.recover_bound(job)
        if op == "recover":
            return versions.recover(job)
        if op=="fork":
            return variants.fork(lib,key,job)
        if op=="merge":
            return variants.merge(lib,key,job["proposal"])
        commit = versions.publish(base, job["token"])
        return dict(commit=commit, revision=base, modelHash=job["modelHash"])

    # Leaving a review, including returning to history, drops this page's prior approval.
    if not inspect_only:
        with lib.lock:
            lib.reviews = {k: v for k, v in lib.reviews.items() if (v["key"], v["client"]) != (key, client)}
    if op == "compare_page":
        from . import variant_diff
        return variant_diff.inspect(lib, key, **{field: args[field] for field in fields[op]})
    versions = _Inspection(lib,key)
    head = versions.head()
    if op=="compare":
        return variants.compare(lib,key,args["left"],args["right"])
    if op=="options":
        return dict(projects=variants.options(lib,key),warnings=lib.variant_warnings)
    if op == "history":
        log = versions.git("log", "--format=%H%x09%s", "-50", head) if head else b""
        entries = []
        for line in log.decode("utf8").splitlines():
            oid, _, subject = line.partition("\t")
            match = re.fullmatch(r"Native workspace revision ([0-9]{1,19})", subject)
            entries.append(dict(commit=oid, revision=int(match[1]) if match else None))
        return dict(head=head, entries=entries)
    job = dict(base=base, head=head, key=key, client=client)
    if op=="merge_review":
        result,proposal=variants._review(lib,key,args["peer"],args["choices"])
        if not proposal:
            return result
        job.update(action="merge",proposal=proposal)
    elif op=="fork_review":
        result=variants._fork_review(lib,key,versions,args["commit"],args["name"])
        job.update(action="fork",commit=args["commit"],name=args["name"],preview=dict(result))
    elif op == "review":
        result = versions.review(base)
        job.update(action="publish", token=result.pop("token"), modelHash=result["modelHash"])
        require(head == result["head"], "release.stale", base)
        if not result["changed"]:
            return result
    else:
        commit = args["commit"]
        audit = versions.audit(commit)
        _, saved = w.read(audit["revision"])
        result = dict(**audit, files=sorted(saved["native"]), elements=len(saved["items"]),
                      locked=saved.get("locked", []), pinned=saved.get("pinned", {}))
        if op == "restore_bound":
            variants._check_sources(lib,key,w,saved)
            job.update(action="recover_bound",commit=commit,audit=audit,seal=variants._stamp(saved))
            result.update(evidenceIncluded=True,documents=len(saved["bindings"]))
        else:
            job.update(action="recover", commit=commit, audit=audit)
    require(versions.head() == head and w.read()[0] == base, "release.stale", base)
    if inspect_only:
        return result
    ticket = secrets.token_hex(32)
    with lib.lock:
        now = time.monotonic()
        lib.reviews = {k: v for k, v in lib.reviews.items()
                       if v["expiry"] > now and (v["key"], v["client"]) != (key, client)}
        if len(lib.reviews) >= 32:
            lib.reviews.pop(next(iter(lib.reviews)))
        lib.reviews[ticket] = dict(job, expiry=now + 600)
    return dict(**result, ticket=ticket)
