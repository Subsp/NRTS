"""Explicit local workspace and source allowlists for the trusted loopback workbench."""
import json
from pathlib import Path
import re
import secrets
import sqlite3
import zlib
from contextlib import closing
from zipfile import BadZipFile
from threading import Lock
import time

from .kernel import KEY, Problem, digest, require
from .store import Workspace, decode, native_workspace

EXTENSIONS = {".epro", ".epro2", ".csv", ".xlsx", ".md", ".txt", ".pdf", ".json", ".pptx", ".docx"}


def _child(root, name, directory=False):
    require(isinstance(name, str) and name not in ("", ".", "..") and name == name.rstrip(". ")
            and not any(c in name for c in (":", "/", "\\", "\0")) and Path(name).name == name,
            "library.path", "expected an immediate child")
    path = root / name
    require(not path.is_symlink() and not (hasattr(path, "is_junction") and path.is_junction())
            and path.resolve() == path and (path.is_dir() if directory else path.is_file()),
            "library.unavailable", name)
    if not directory:
        require(path.stat().st_nlink == 1, "library.path", "linked files not accepted")
    return path


def _identity(file):
    stat = file.stat()
    return stat.st_dev, stat.st_ino


def _validate_database(db_file):
    # Reject missing/foreign files before Workspace can initialize tables in them.
    try:
        with closing(sqlite3.connect(db_file.as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT state FROM history ORDER BY rev DESC LIMIT 1").fetchone()
            state = decode(row[0]) if row else None
            require(isinstance(state, dict) and {"items", "bindings", "issues", "retired", "sources"} <= state.keys()
                    and (native_workspace(state) or not (state["items"] or state["retired"] or state["bindings"])),
                    "library.database", "expected a native workspace or a new empty draft")
    except (sqlite3.Error, ValueError, TypeError, KeyError, zlib.error) as exc:
        raise Problem("library.database", "not a workspace") from exc


class Library:
    """Each page is pinned to its own workspace handle. A switch reloads that page only."""
    def __init__(self, manifest, initial):
        spec = Path(manifest).resolve()
        self.root = spec.parent
        require(spec.is_file() and spec.stat().st_size <= 65536, "library.config", "manifest")
        try:
            config = json.loads(spec.read_text("utf-8-sig"))
        except ValueError as exc:
            raise Problem("library.config", "invalid JSON") from exc
        require(isinstance(config, dict) and set(config) == {"projects", "sources"}
                and isinstance(config["projects"], list) and 1 <= len(config["projects"]) <= 32
                and isinstance(config["sources"], list) and len(config["sources"]) <= 128,
                "library.config", "expected projects and sources")
        self.projects, self.sources, self.tickets = {}, {}, {}
        self.lock = Lock()
        self.reviews = {}
        self.scans = {}
        self.interrupted_scan = None
        initial = Path(initial).resolve()
        self.default = None
        for entry in config["projects"]:
            require(isinstance(entry, dict) and set(entry) - {"wiring", "versions", "inbox", "authoring", "behavior"} == {"name", "folder", "draft"}
                    and isinstance(entry["name"], str) and 0 < len(entry["name"].strip()) <= 80
                    and type(entry["draft"]) is bool, "library.config", "project")
            require(type(entry.get("versions", False)) is bool and (not entry.get("versions") or entry["draft"]),
                    "library.config", "local versions require draft permission")
            require(type(entry.get("behavior",False)) is bool and (not entry.get("behavior") or entry["draft"]),
                    "library.config","behavior requires draft permission")
            allowed = entry.get("wiring", [])
            require(isinstance(allowed, list) and len(allowed) <= 64 and (not allowed or entry["draft"])
                    and all(isinstance(name, str) and re.fullmatch(r"[\w-][\w.-]{0,93}\.sysml", name)
                            for name in allowed), "library.config", "wiring requires a draft file list")
            authors = entry.get("authoring", [])
            require(isinstance(authors, list) and len(authors) <= 64 and (not authors or entry["draft"])
                    and all(isinstance(name, str) and re.fullmatch(r"[\w-][\w.-]{0,93}\.sysml", name)
                            for name in authors) and len(set(authors)) == len(authors),
                    "library.config", "authoring requires a draft file list")
            folder = _child(self.root, entry["folder"], True)
            file = _child(folder, "work.sqlite")
            identity = _identity(file)
            _validate_database(file)
            require(all(p["identity"] != identity and p["name"] != entry["name"] for p in self.projects.values()),
                    "library.duplicate", entry["name"])
            key = secrets.token_hex(16)
            self.projects[key] = dict(entry, identity=identity)
            if folder == initial:
                self.default = key
        require(self.default, "library.unknown", "initial workspace not listed")
        forbidden = {_identity(_child(self.root, p["folder"], True)) for p in self.projects.values()}
        for p in self.projects.values():
            if "inbox" not in p:
                continue
            require(p["draft"], "library.config", "folder import requires draft mode")
            folder = _child(self.root, p["inbox"], True)
            p["inbox_id"] = _identity(folder)
            require(p["inbox_id"] not in forbidden, "library.config", "dedicated source folder required")
            forbidden.add(p["inbox_id"])
        for entry in config["sources"]:
            require(isinstance(entry, dict) and set(entry) == {"doc", "file"}
                    and isinstance(entry["doc"], str) and re.fullmatch(KEY, entry["doc"])
                    and entry["doc"] not in self.sources, "library.config", "document")
            file = _child(self.root, entry["file"])
            require(file != spec and file.suffix.lower() in EXTENSIONS, "library.format", file.name)
            self.sources[entry["doc"]] = file.name
        self.workspaces = {}
        self.issue_readers = {}
        from .variants import reopen
        reopen(self)

    def issue_reader(self, key):
        from .issue_sources import IssueReader
        with self.lock:
            if key not in self.issue_readers:
                self.issue_readers[key] = IssueReader(self, key)
            return self.issue_readers[key]

    def workspace(self, key):
        require(key in self.projects, "library.unknown", "reopen the workbench")
        p = self.projects[key]
        folder = _child(self.root, p["folder"], True)
        require(_identity(_child(folder, "work.sqlite")) == p["identity"], "library.replaced", p["name"])
        with self.lock:
            if key not in self.workspaces:
                self.workspaces[key] = Workspace(folder, actor="user", read_only=True)
            return self.workspaces[key]

    def author_files(self, key, state):
        cfg=self.projects[key]
        names=list(cfg.get("authoring",[]))
        if state.get("modelSeed"):
            names=sorted(set(state["modelSeed"]["editable"]) & set(cfg.get("model_editable",())))
        # Only the trusted, user-selected folder launcher enables additive overlays.
        if cfg["draft"] and names and "approved" in cfg:
            names.extend(b["file"] for b in state.get("assemblies",{}).values())
            from . import formal_edits
            if formal_edits.active(state) and not state.get("modelSeed"):
                names.append(formal_edits.FILE)
        return names

    def describe(self, key, w, rev):
        with w.db() as db:
            resume = None
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='selection'").fetchone():
                row = db.execute("SELECT target FROM selection WHERE id=1 AND rev=?", (rev,)).fetchone()
                resume = row[0] if row else None
        names = dict(self.sources)
        bound_names = {}
        model = {}
        inbox = self.projects[key].get("inbox")
        if inbox:
            model = w.read(rev)[1]
            for doc, binding in model["bindings"].items():
                if binding.get("inbox") == inbox and binding.get("inboxPath"):
                    names[doc] = "/".join(binding["inboxPath"])
                    bound_names[doc] = names[doc]
        return dict(active=key, resume=resume, boundNames=bound_names, draft=self.projects[key]["draft"], inbox=inbox,
                    guided="approved" in self.projects[key], behavior=self.projects[key].get("behavior",False),
                    wiring=self.projects[key].get("wiring", []),
                    authoring=self.author_files(key,model),
                    versions=self.projects[key].get("versions", False),
                    recovered=self.projects[key].get("recovered"),variantWarnings=self.variant_warnings,
                    alternative=self.projects[key].get("parent"),
                    projects=[dict(key=k, name=p["name"], draft=p["draft"]) for k, p in self.projects.items()],
                    sources=[dict(doc=d, name=n) for d, n in names.items()] if self.projects[key]["draft"] else [])

    def _run(self, key, job, preview, progress=None):
        from .layout import derive
        from . import intake
        from .sources import ingest
        w = self.workspace(key)
        require(self.projects[key]["draft"], "library.read_only", "inspection only")
        if job["kind"] in ("reference_delta","reference_revert"):
            authority = self.projects[key].get("comparison")
            require(authority is not None,"merge.scope","no trusted reference")
            return authority.apply(self,key,job,preview)
        if job["kind"] in ("connect", "undo_wire", "proposal"):
            from .wiring import ACTOR, run
            allowed = self.projects[key].get("wiring")
            require(allowed, "wire.disabled", "file list required")
            return run(Workspace(w.path, actor=ACTOR, read_only=preview), allowed, job, preview)
        from . import refresh
        def recheck(before, after):
            self.workspace(key)
            from .model_seed import verify
            if job["kind"]=="model_refresh":
                from .model_refresh import guard
                guard(self,key,before,after)
            verify(self,key,after)
            for doc, b in after["bindings"].items():
                if b != before["bindings"].get(doc) and b.get("snapshot"):
                    refresh.read(self, key, after, doc)
            if job["kind"] in ("first_build","first_records"):
                require(intake.witness(self,key)==job["folder"],"source.stale","directory changed before save")
            if job["kind"] in ("assembly","first_build"):
                group=job["group"]
                previous=before.get("assemblies",{}).get(group,{}).get("inputs",{})
                current=after["assemblies"][group]["inputs"]
                for d in sorted(previous.keys()|current.keys()):
                    refresh.read(self,key,after,d)
            if job["kind"] == "procedure":
                for d in job["docs"]:
                    refresh.read(self,key,after,d)
            if job["kind"]=="handbook":
                from .manual_draft import reopen
                reopen(self,key,after)
            if job["kind"] in ("matched_layout","retag"):
                from .layout_materials import verify_sources
                verify_sources(self,key,w,after,job["doc"],job["schedule"])
            if job["kind"] in ("reconcile","retag"):
                for d in (job["doc"], job["schedule"]):
                    refresh.read(self, key, after, d)

        if job["kind"] in ("edit","undo_edit"):
            from .authoring import ACTOR, run
            from . import formal_edits
            def guard(before, after):
                recheck(before, after)
                if "relationBasis" in job:
                    from .relation_draft import verify
                    verify(self,key,w,before,job)
                if before.get(formal_edits.FIELD)!=after.get(formal_edits.FIELD):
                    formal_edits.verify_files(self,key,w,after)
                for group,record in after.get("assemblies",{}).items():
                    if record!=before.get("assemblies",{}).get(group):
                        for doc in record["inputs"]:
                            refresh.read(self,key,after,doc)
                require(before["issues"] == after["issues"] and before["bindings"] == after["bindings"],
                        "author.evidence", "source review required")
            state=w.read()[1]
            if "relationBasis" in job:
                from .relation_draft import verify
                verify(self,key,w,state,job)
            checked=run(Workspace(w.path,actor=ACTOR,read_only=preview,before_save=guard),
                        self.author_files(key,state),job,preview)
            if preview and formal_edits.FILE in checked["files"] and formal_edits.active(state):
                formal_edits.verify_files(self,key,w,state)
            return checked
        writable = Workspace(w.path, actor="workbench", before_save=recheck)
        if job["kind"]=="model_refresh":
            from .model_refresh import run
            return run(self,key,writable,job,preview)
        if job["kind"]=="model_seed":
            from .model_seed import run
            return run(self,key,writable,job,preview)
        if job["kind"]=="handbook":
            from .manual_draft import run
            return run(self,key,writable,job,preview)
        if job["kind"]=="network_undo":
            from .network_undo import run
            return run(self,key,writable,job,preview)
        if job["kind"]=="network":
            from .network_draft import run
            return run(self,key,writable,job,preview)
        if job["kind"]=="retag":
            from .layout_update import run
            return run(self,key,writable,job,preview)
        if job["kind"]=="revalidate_layout":
            from .design_revalidation import run
            return run(self,key,writable,job,preview)
        if job["kind"] in ("refresh", "reconcile"):
            action = refresh.refresh if job["kind"] == "refresh" else refresh.reconcile
            return action(self, key, writable, job, preview)
        if job["kind"]=="first_records":
            from .first_records import run
            return run(self,key,writable,job,preview,progress)
        if job["kind"]=="first_build":
            from .first_build import run
            return run(self,key,writable,job,preview,progress)
        if job["kind"]=="assembly":
            from .assembly import run
            return run(self,key,writable,job,preview)
        if job["kind"]=="procedure":
            from .procedure import run
            return run(self,key,writable,job,preview)
        if job["kind"] == "project":
            from .project_model import run
            return run(self, key, writable, job, preview)
        if job["kind"] == "directory":
            return intake.batch(self, key, writable, job, preview, progress)
        doc, base = job["doc"], job["base"]
        require(isinstance(doc, str), "library.source", "unlisted document")
        rev, state = w.read()
        require(type(base) is int and rev == base, "edit.conflict", rev)
        file = intake.source(self, key, state, doc)
        if job["kind"] == "attach":
            require(doc not in state["bindings"], "library.exists", doc)
            from csv import Error as CSVError
            from xml.etree.ElementTree import ParseError
            errors = (BadZipFile, ValueError, KeyError, ParseError, CSVError)
            if file.suffix.lower() == ".pdf":
                from pypdf.errors import PdfReadError
                errors += (PdfReadError,)
            try:
                result = ingest(writable, base, doc, file, snapshot=True, preview=preview,
                                large_design=file.suffix.lower() in (".epro", ".epro2"),
                                expected_sha=job.get("sha"), new_only=True)
            except errors as exc:
                raise Problem("library.parse", doc) from exc
            return dict(revision=result["revision"], sha=result["sha256"], records=result["extracted"],
                        issues=result["issues"], saved=result["saved"])
        binding = state["bindings"].get(doc)
        require(job["kind"] in ("layout","matched_layout") and binding and binding.get("snapshot")
                and binding["ext"] in (".epro", ".epro2") and file.suffix.lower() == binding["ext"]
                and isinstance(job["member"], str) and 0 < len(job["member"]) <= 256,
                "library.layout", doc)
        require(file.stat().st_size <= 40*1024**2 and digest(file.read_bytes()) == binding["sha256"] == job["sha"],
                "source.stale", doc)
        schedule = job.get("schedule")
        schedule_sha = None
        if job["kind"] == "matched_layout":
            schedule_sha = refresh.read(self, key, state, schedule)[0]
        result = derive(writable, base, doc, job["sha"], job["member"], preview=preview, schedule=schedule,
                        schedule_sha256=schedule_sha, expected_file_hash=job.get("fileHash"))
        layout = result["layout"]
        return dict(revision=result["revision"], saved=result["saved"], sha=job["sha"], schedule=layout.get("schedule"),
                    **{k: layout[k] for k in ("fileHash", "components", "pads", "nets", "connections", "padsWithoutNet", "standalonePads")})

    def request(self, key, op, args):
        if op == "library_versions":
            from .version_desk import request
            return request(self, key, args)
        if op == "library_assemblies":
            from .assembly import choices
            require(set(args)=={"base"},"library.request","assembly")
            return choices(self.workspace(key),args["base"])
        if op == "library_procedure":
            from .procedure import read
            return read(self,key,args)
        if op == "library_search":
            from .sources import search
            require(set(args) == {"doc", "base", "query", "offset"}
                    and isinstance(args["doc"], str) and type(args["base"]) is int
                    and isinstance(args["query"], str) and len(args["query"]) <= 200
                    and type(args["offset"]) is int and args["offset"] >= 0,
                    "library.request", "search")
            w = self.workspace(key)
            rev, state = w.read()
            require(rev == args["base"], "edit.conflict", rev)
            require(state["bindings"].get(args["doc"], {}).get("snapshot"), "library.source", "snapshot only")
            page = search(w, args["doc"], args["query"], args["offset"], 8)
            require(page["revision"] == rev == w.read()[0], "edit.conflict", rev)
            return page
        require(self.projects[key]["draft"], "library.read_only", "inspection only")
        if op in ("library_progress", "library_cancel"):
            require(set(args) == {"scan"} and isinstance(args["scan"], str), "library.request", "scan")
            with self.lock:
                task = self.scans.get((key, args["scan"]))
                require(task is not None, "folder.unknown", "no active scan")
                if op == "library_cancel":
                    task["cancelled"] = True
                return dict(task)
        if op == "library_preview":
            scan = None
            if args.get("kind") in ("directory","first_build","first_records") and "scan" in args:
                args = dict(args)
                scan = args.pop("scan")
                require(isinstance(scan, str) and re.fullmatch("[0-9a-f]{32}", scan), "library.request", "scan")
            fields = {"model_seed":{"package"}, "model_refresh":{"package"}, "reference_delta":{"chosen"}, "reference_revert":set(), "assembly":{"group"}, "first_build":{"folder","group","compilation"}, "first_records":{"folder"}, "procedure":{"docs","flow"}, "edit":{"commands"}, "undo_edit":set(), "refresh": {"doc"}, "revalidate_layout":{"doc"}, "reconcile": {"doc", "schedule"},
                      "handbook": {"doc"}, "retag": {"doc","schedule","member","sha"},
                      "network_undo": {"doc","member","sha"},
                      "network": {"doc","member","sha","nets"},
                      "matched_layout": {"doc","schedule","member","sha"}, "directory": set(), "project": set(), "attach": {"doc"}, "layout": {"doc", "sha", "member"}, "connect": {"connection"},
                      "undo_wire": {"edge"}, "proposal": {"task", "channel"}}
            if args.get("kind")=="edit" and "relationBasis" in args:
                from copy import deepcopy
                args=deepcopy(args)
                fields["edit"].add("relationBasis")
            require(isinstance(args.get("kind"), str) and args["kind"] in fields
                    and set(args) == {"kind", "base"} | fields[args["kind"]], "library.request", "preview")
            if args["kind"] == "network":
                from .net_scope import selection
                args = dict(args, nets=selection(args["nets"]))
            if args["kind"] == "reference_delta":
                from copy import deepcopy
                args = deepcopy(args)
            sequence = (key, scan or secrets.token_hex(16))
            if args["kind"] in ("directory","first_build","first_records"):
                task = dict(done=0, total=0, path="", cancelled=False)
                with self.lock:
                    require(len(self.scans) < 2 and sequence not in self.scans, "folder.busy", "two active scans")
                    self.scans[sequence] = task

                def update(done, total, path):
                    with self.lock:
                        require(not task["cancelled"], "folder.cancelled", done)
                        task.update(done=done, total=total, path=path)
                try:
                    result = self._run(key, args, True, update)
                    require(not task["cancelled"], "folder.cancelled", task["done"])
                finally:
                    with self.lock:
                        self.scans.pop(sequence, None)
            else:
                result = self._run(key, args, True)
            require(self.workspace(key).read()[0] == args["base"], "edit.conflict", args["base"])
            job = dict(args, sha=result["sha"], fileHash=result.get("fileHash"), review=result.get("review"))
            if args["kind"] in ("reference_delta","reference_revert"):
                job.update(reference=result["reference"],reviewed=tuple(result["chosen"]))
            result.pop("review", None)
            if result.get("eligible") is False:
                return result
            ticket = secrets.token_hex(24)
            with self.lock:
                now = time.monotonic()
                self.tickets = {k: v for k, v in self.tickets.items() if v[1] > now}
                if len(self.tickets) >= 32:
                    self.tickets.pop(next(iter(self.tickets)))
                if "_cache" in result:
                    cached = [t for _, _, t in self.tickets.values() if "_cache" in t]
                    for older in cached[:-1]:
                        older.pop("_cache", None)
                    job["_cache"] = result.pop("_cache")
                self.tickets[ticket] = key, now + 600, job
            return dict(result, ticket=ticket)
        require(op == "library_confirm" and set(args) == {"ticket"} and isinstance(args["ticket"], str),
                "library.request", "confirmation")
        with self.lock:
            found = self.tickets.get(args["ticket"])
            require(found and found[0] == key and found[1] > time.monotonic(), "library.expired", "preview again")
            del self.tickets[args["ticket"]]
        return self._run(key, found[2], False)
