"""Local shared model. Revisions are optimistic concurrency tokens, not Git branches."""

import json
import sqlite3
import time
import zlib
from collections import defaultdict
from copy import deepcopy
from threading import Lock
from contextlib import closing, contextmanager
from pathlib import Path

from pydantic import ValidationError

from .constraints import assess
from .kernel import (
    UNITS,
    Element,
    Problem,
    closure,
    digest,
    packed,
    refs,
    require,
)


def encode(obj):
    return zlib.compress(packed(obj).encode(), 3)


def decode(blob):
    return json.loads(zlib.decompress(blob))


def changed(a, b):
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def lineage(items, k):
    ids = []
    while k and k not in ids:
        ids.append(k)
        k = items.get(k, {}).get("owner")
    return ids


def element(data):
    try:
        return Element.model_validate(data).model_dump(exclude_none=True)
    except ValidationError as e:
        raise Problem("element.invalid", e.errors(include_input=False, include_url=False)) from e


def row_count(d):
    return len(d) if isinstance(d, list) else d["count"]


def subject_stamp(items, key, *, stop_at_package=False):
    if key not in items:
        return None
    seen = {}
    stack = [key]
    while stack:
        i = stack.pop()
        if i in items and i not in seen:
            seen[i] = items[i]
            if stop_at_package and i != key and items[i].get("metaclass") == "Package":
                # Package references also contain anonymous constraints of
                # siblings. Only the full native graph may prove those unrelated.
                continue
            stack.extend(refs(items[i]))
    return digest(packed(seen).encode())


def review_digest(checks, issues):
    """Bind a combined preview to model content, verification, policy and evidence impact."""
    return digest(packed([checks["modelHash"], checks["verification"], checks["routeChanges"],
                          checks["evidenceImpact"], issues]).encode())


def native_workspace(state):
    """A first attachment can select native mode before any model file exists."""
    return "native" in state or any(b.get("snapshot") for b in state["bindings"].values())


def empty():
    return dict(items={}, sources={}, issues={}, bindings={}, retired=[])


class Workspace:
    def __init__(self, path, actor="local", *, read_only=False, roots=None, frozen=(), before_save=None):
        self.path = Path(path).resolve()
        self.path.mkdir(parents=True, exist_ok=True)
        self.database = self.path / "work.sqlite"
        self.actor = actor
        self.before_save = before_save
        self.read_only = read_only
        self.roots = None if roots is None else frozenset(roots)
        self.frozen = frozenset(frozen)
        self._lookup = None
        self._lookup_lock = Lock()
        with self.db() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS history (rev INTEGER PRIMARY KEY, actor TEXT, ts REAL, reason TEXT, state BLOB, changes TEXT)"
            )
            db.execute(
                "INSERT OR IGNORE INTO history VALUES(0,'system',0,'initial',?,'[]')", (encode(empty()),)
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS collisions (id INTEGER PRIMARY KEY, rev INTEGER, base INTEGER, actor TEXT, code TEXT, detail TEXT, proposed TEXT, ts REAL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS receipts (actor TEXT, token TEXT, request TEXT, response TEXT, PRIMARY KEY(actor,token))"
            )

    @contextmanager
    def db(self, write=False):
        with closing(sqlite3.connect(self.database, timeout=60, isolation_level=None)) as db:
            if write:
                db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                if write:
                    db.commit()
            except BaseException:
                db.rollback()
                raise

    def at(self, db, rev=None):
        if rev is None:
            row = db.execute("SELECT rev,state FROM history ORDER BY rev DESC LIMIT 1").fetchone()
        else:
            require(type(rev) is int and 0 <= rev < 2**62, "revision.invalid", rev)
            row = db.execute("SELECT rev,state FROM history WHERE rev=?", (rev,)).fetchone()
        require(row, "revision.unknown", rev)
        return row[0], decode(row[1])

    def read(self, rev=None):
        with self.db() as db:
            return self.at(db, rev)

    def _lookup_snapshot(self):
        # Only query/trace may share this immutable view. Transactions, read(), and
        # the final compiler check must always get their own independent state.
        with self._lookup_lock:
            with self.db() as db:
                rev, blob = db.execute("SELECT rev,state FROM history ORDER BY rev DESC LIMIT 1").fetchone()
            cached = self._lookup
            if cached is None or cached[0] != rev or cached[1] != blob:
                s = decode(blob)
                reverse = defaultdict(set)
                terms = {}
                for key, e in s["items"].items():
                    terms[key] = " ".join((key, e["name"], e["kind"], e["note"],
                                           e.get("metaclass", ""), e.get("path", ""))).casefold()
                    for target in refs(e):
                        reverse[target].add(key)
                cached = self._lookup = (rev, blob, s, terms, dict(reverse))
            return cached

    def query(self, keyword="", owner=None, offset=0, limit=50):
        rev, _, s, terms, _ = self._lookup_snapshot()
        term = keyword.casefold()
        require(0 <= offset and 1 <= limit <= 200, "page.invalid", [offset, limit])
        rows = [
            e
            for k, e in s["items"].items()
            if (owner is None or e.get("owner") == owner)
            and term in terms[k]
        ]
        return dict(
            revision=rev,
            total=len(rows),
            elements=deepcopy(rows[offset : offset + limit]),
            issues=len(s["issues"]),
            writable=not self.read_only,
        )

    def trace(self, key):
        rev, _, s, _, reverse = self._lookup_snapshot()
        require(key in s["items"], "element.unknown", key)
        seen, pending = {key}, [key]
        while pending:
            for dependent in reverse.get(pending.pop(), ()):
                if dependent not in seen:
                    seen.add(dependent)
                    pending.append(dependent)
        return deepcopy(dict(
            revision=rev,
            element=s["items"][key],
            references=sorted(refs(s["items"][key])),
            dependents=sorted(seen - {key}),
            sources=[
                dict(source=doc, sha256=entry["sha256"], **b)
                for doc, entry in s["bindings"].items()
                for b in entry["links"]
                if b["id"] == key
            ],
            issues=[i for i in s["issues"].values() if key in i["targets"]],
        ))

    def history(self, limit=20):
        require(1 <= limit <= 100, "page.invalid", limit)
        with self.db() as db:
            return [
                dict(revision=v, actor=a, time=t, reason=r, changed=json.loads(k))
                for v, a, t, r, k in db.execute(
                    "SELECT rev,actor,ts,reason,changes FROM history ORDER BY rev DESC LIMIT ?", (limit,)
                )
            ]

    def collisions(self):
        with self.db() as db:
            return [
                dict(
                    id=i,
                    revision=v,
                    base=b,
                    actor=a,
                    code=c,
                    detail=json.loads(d),
                    proposed=json.loads(p),
                    time=t,
                )
                for i, v, b, a, c, d, p, t in db.execute(
                    "SELECT * FROM collisions ORDER BY id DESC LIMIT 30"
                )
            ]

    def verify_source_blocks(self, descriptor):
        """Verify every referenced compressed block before reusing a decoded index."""
        if isinstance(descriptor, list):
            return  # Inline records are included directly in the caller's descriptor hash.
        with self.db() as db:
            for h in descriptor["blocks"]:
                rec = db.execute("SELECT block FROM source_blocks WHERE hash=?", (h,)).fetchone()
                require(rec and digest(rec[0]) == h, "source.block_integrity", h)

    def source_rows(self, descriptor, index=None):
        # Revisions created before block storage contain the rows inline.
        if isinstance(descriptor, list):
            yield from descriptor if index is None else [descriptor[index]]
            return
        size = descriptor["size"]
        with self.db() as db:
            for i, h in enumerate(descriptor["blocks"]):
                if index is not None and i != index // size:
                    continue
                rec = db.execute("SELECT block FROM source_blocks WHERE hash=?", (h,)).fetchone()
                require(rec and digest(rec[0]) == h, "source.block_integrity", h)
                rows = decode(rec[0])
                yield from rows if index is None else [rows[index % size]]

    def transact(self, base, reason, change, request=None, token=None, preview=False, blocks=None, *,
                 native=False, materials=None, layout=None, datasheet=None, expected_review=None, operating=None,
                 inspect_graph=None, project=None, procedure=None, operations=None, assembly=None, layout_change=None, formal_edit=None):
        require(preview or not self.read_only, "access.read_only", self.actor)
        require(type(base) is int and base >= 0, "revision.invalid", base)
        require(
            token is None or isinstance(token, str) and 0 < len(token.strip()) <= 100,
            "request.token",
            token,
        )
        require(isinstance(reason, str) and 0 < len(reason.strip()) <= 300, "reason.required", "1..300")
        fail = None
        request = packed([base, reason, request])
        with self.db(not preview) as db:
            if preview:
                db.execute("BEGIN")
            if token and not preview:
                require(isinstance(token, str) and len(token) <= 100, "request.token", token)
                rec = db.execute(
                    "SELECT request,response FROM receipts WHERE actor=? AND token=?",
                    (self.actor, token),
                ).fetchone()
                if rec:
                    require(rec[0] == request, "request.reused", token)
                    return dict(json.loads(rec[1]), replayed=True)
            rev, latest = self.at(db)
            if native and rev == base:
                # Native changes replace the entire derived index before inspecting
                # any deltas. Avoid two redundant large index deserializations.
                before = latest
                s = {k: deepcopy(v) for k, v in latest.items() if k != "items"}
                s["items"] = latest["items"]
            else:
                _, before = self.at(db, base)
                s = decode(encode(latest))
            if native and preview:
                # Native preview needs only this independent snapshot. A long
                # compiler run must not keep a read lock over another save.
                # Native edits require the exact base again on every write.
                db.rollback()
            try:
                info = change(s, before, rev)
                summary = None
                affected_files = set()
                evidence = None
                if "native" in s:
                    from .native import compile_model, enforce_routes, impacted_files
                    if native:
                        require(self.roots is None and not self.frozen, "access.native", self.actor)
                        if (latest.get("native") and s["native"] != latest["native"]
                                and any("quote" in link for doc in latest["bindings"].values()
                                        for link in doc["links"])):
                            evidence = dict(previous=latest)
                        options = dict(evidence=evidence) if evidence is not None else {}
                        if inspect_graph is not None:
                            options["inspect_graph"] = inspect_graph
                        s["items"], summary = compile_model(s["native"], **options)
                        s["nativeView"] = 2
                        enforce_routes(s, latest, summary, preview)
                        if not preview:
                            require(not summary["verification"]["violated"], "constraint.violated",
                                    summary["verification"])
                    else:
                        require(s["items"] == latest["items"] and s["native"] == latest.get("native"),
                                "native.use_native_patch", rev)
                        from .native import check_state
                        summary = check_state(s, "draft" if not preview else "inspect")
                    s["nativeNeighbors"] = summary["graph"]["relatedFiles"]
                    if native:
                        affected_files = impacted_files(latest, s)
                items = s["items"]
                delta = changed(latest["items"], items)
                for k in self.roots or ():
                    require(
                        k in latest["items"]
                        and k in items
                        and latest["items"][k].get("owner") == items[k].get("owner"),
                        "access.root_boundary",
                        k,
                    )
                for k in delta:
                    for version in (items, latest["items"]):
                        if k not in version:
                            continue
                        path = set(lineage(version, k))
                        require(not self.frozen.intersection(path), "access.frozen", k)
                        require(
                            self.roots is None or self.roots.intersection(path),
                            "access.outside_scope",
                            k,
                        )
                # A rename/retype outside a frozen subtree can still affect its meaning.
                protected = closure(latest["items"], self.frozen, True) if self.frozen else set()
                require(
                    not protected.intersection(delta),
                    "access.frozen_dependency",
                    sorted(protected.intersection(delta)),
                )
                require(
                    not self.frozen or not (closure(latest["items"], self.frozen) & set(delta)),
                    "access.frozen_reference",
                    delta,
                )
                if self.frozen:
                    for k in delta:
                        require(not (refs(items.get(k, {})) & protected), "access.frozen_dependency", k)
                independent = evidence["independent"] if evidence else set()
                review = []
                spared = stamp_updates = 0
                if delta or native:
                    for doc, entry in s["bindings"].items():
                        keep = []
                        for link in entry["links"]:
                            k = link["id"]
                            if "quote" in link:
                                prior = link.get("subject") or subject_stamp(latest["items"], k)
                                current = subject_stamp(items, k)
                                changed_subject = prior != current
                                affected = (native and items.get(k, {}).get("file") in affected_files
                                            and link in latest["bindings"].get(doc, {}).get("links", []))
                                if affected and k in independent:
                                    # Only re-stamp an intact prior citation after the raw graph
                                    # proves isolation and the non-package closure is identical.
                                    if (changed_subject and link.get("subject") == subject_stamp(latest["items"], k)
                                            and subject_stamp(latest["items"], k, stop_at_package=True)
                                            == subject_stamp(items, k, stop_at_package=True)):
                                        link["subject"] = current
                                        changed_subject = False
                                        stamp_updates += 1
                                    if not changed_subject:
                                        spared += 1
                                if changed_subject or (affected and k not in independent):
                                    if native:
                                        review.append(dict(source=doc, subject=k, cause=(
                                            "subject" if changed_subject else "dependency")))
                                    record_issue(
                                        s,
                                        "source.subject_changed",
                                        doc,
                                        [k],
                                        dict(
                                            previous=entry["sha256"],
                                            locator=link["locator"],
                                            subject=prior,
                                            quote_hash=digest(link["quote"].encode()),
                                            **({"origin": "materials"} if link.get("origin") == "materials" else {}),
                                        ),
                                    )
                                    continue
                            keep.append(link)
                        entry["links"] = keep
                if summary is None:
                    _, summary = assess(items, mode="inspect" if preview else "draft")
                if datasheet:
                    from .datasheet import bind as bind_sheet
                    require(native, "native.use_native_patch", rev)
                    info["datasheet"] = bind_sheet(s, datasheet)
                if materials:
                    from .materials import bind
                    require(native, "native.use_native_patch", rev)
                    info["materials"] = bind(s, materials)
                if assembly:
                    require(native, "native.use_native_patch", rev)
                    info["assembly"] = assembly.finish(s)
                if project:
                    from .project_model import bind as bind_project
                    require(native, "native.use_native_patch", rev)
                    info["project"] = bind_project(s, project)
                if layout:
                    from .layout import bind as bind_layout
                    require(native, "native.use_native_patch", rev)
                    info["layout"] = bind_layout(s, layout)
                if native:
                    summary["evidenceImpact"] = dict(
                        method=evidence["method"] if evidence else "file_dependencies",
                        retainedByIndependence=spared, refreshedStamps=stamp_updates,
                        requiresReview=len(review),
                        review=review[:40], truncated=len(review) > 40)
                if formal_edit is not None:
                    from .formal_edits import Extension
                    from .authoring import ACTOR
                    require(native and operations and self.actor==ACTOR and isinstance(formal_edit,Extension),
                            "project.protected","typed additions only")
                    summary["evidenceImpact"]["reproducedFormalFields"]=formal_edit.finish(self,s)
                if layout_change:
                    require(native and (layout_change.kind == "network_undo" or
                            layout and layout_change.kind in ("retag", "network")), "layout.plan", rev)
                    info[layout_change.kind] = layout_change.finish(self, s, summary, preview)
                if operating:
                    info["operating"] = operating.finish(s, summary, preview)
                if procedure:
                    require(native and (preview or not info["truncated"]),"procedure.preview","complete preview required")
                    procedure.finish(s,summary,preview)
                if expected_review is not None:
                    require(native and not preview and review_digest(summary, len(s["issues"])) == expected_review,
                            "integration.review_changed", base)
                saved = not preview and s != latest
                result = dict(
                    revision=rev + int(saved),
                    base=base,
                    rebased=base != rev,
                    changed=delta,
                    saved=saved,
                    checks=summary,
                    issues=len(s["issues"]),
                    **(info or {}),
                )
                if preview:
                    result["preview"] = [
                        dict(id=k, old=latest["items"].get(k), new=items.get(k)) for k in delta
                    ]
                if saved:
                    if self.before_save:
                        self.before_save(latest, s)
                    if operations is not None:
                        from .authoring import ACTOR
                        require(native and self.actor==ACTOR and isinstance(operations,dict),"author.journal",rev)
                        db.execute("""CREATE TABLE IF NOT EXISTS typed_history (
                            rev INTEGER PRIMARY KEY, before_hash TEXT, after_hash TEXT, operations TEXT)""")
                        db.execute("INSERT INTO typed_history VALUES(?,?,?,?)",(rev+1,
                                   digest(packed(latest["native"]).encode()),digest(packed(s["native"]).encode()),
                                   packed(operations)))
                    if blocks:
                        db.execute(
                            "CREATE TABLE IF NOT EXISTS source_blocks (hash TEXT PRIMARY KEY, block BLOB NOT NULL)"
                        )
                        db.executemany("INSERT OR IGNORE INTO source_blocks VALUES(?,?)", blocks.items())
                    db.execute(
                        "INSERT INTO history VALUES(?,?,?,?,?,?)",
                        (rev + 1, self.actor, time.time(), reason, encode(s), packed(delta)),
                    )
                if token and not preview:
                    db.execute(
                        "INSERT INTO receipts VALUES(?,?,?,?)",
                        (self.actor, token, request, packed(result)),
                    )
            except Problem as err:
                if preview or err.code not in (
                    "edit.conflict",
                    "name.collision",
                    "id.taken",
                    "delete.in_use",
                ):
                    raise
                db.execute(
                    "INSERT INTO collisions VALUES(NULL,?,?,?,?,?,?,?)",
                    (rev, base, self.actor, err.code, packed(err.details), request, time.time()),
                )
                fail = err
        if fail:
            raise fail
        return result

    def patch(self, base, ops, reason, token=None, preview=False, *, strict_base=False):
        require(isinstance(ops, list) and 1 <= len(ops) <= 5000, "patch.size", "1..5000")

        def edit(state, original, rev):
            require(not strict_base or rev == base, "edit.conflict", rev)
            require(not native_workspace(state), "native.use_native_patch", rev)
            items, old = state["items"], original["items"]
            touched = set()
            for op in ops:
                require(isinstance(op, dict) and set(op) <= {"op", "id", "fields"}, "op.invalid", op)
                key, action, fields = op.get("id"), op.get("op"), op.get("fields", {})
                require(
                    isinstance(key, str) and isinstance(fields, dict) and "id" not in fields,
                    "op.invalid",
                    op,
                )
                require(key not in touched, "patch.repeated_id", key)
                touched.add(key)
                if action == "create":
                    require(key not in items and key not in state["retired"], "id.taken", key)
                    items[key] = element({"id": key, **fields})
                else:
                    require(key in old, "element.unknown", key)
                    require(key in items, "edit.conflict", key)
                    if action == "update":
                        require(fields and "kind" not in fields, "update.fields", key)
                        observed = set(fields)
                        if observed & {"value", "unit"}:
                            observed.update({"value", "unit"})
                        if observed & {"left", "right", "constraints"}:
                            observed.update({"left", "right", "constraints"})
                        stale = [
                            f
                            for f in observed
                            if items[key].get(f) != old[key].get(f)
                            and (f not in fields or items[key].get(f) != fields[f])
                        ]
                        require(not stale, "edit.conflict", dict(id=key, fields=stale))
                        if "unit" in fields and fields["unit"] != items[key].get("unit"):
                            prior = items[key].get("unit")
                            require("value" in fields, "unit.explicit_value", key)
                            require(
                                isinstance(fields["unit"], str)
                                and fields["unit"] in UNITS
                                and (prior is None or UNITS[prior] == UNITS[fields["unit"]]),
                                "unit.dimension_change",
                                key,
                            )
                        items[key] = element({**items[key], **fields})
                    else:
                        require(action == "delete" and not fields, "op.invalid", action)
                        require(old[key] == items[key], "edit.conflict", key)
                        del items[key]
                        state["retired"].append(key)
            for k in touched:
                if k not in items:
                    blocked = [a for a, e in items.items() if k in refs(e)]
                    require(not blocked, "delete.in_use", blocked)
                elif base != rev:
                    deps = closure(items, [k]) - {k}
                    for dep in deps - touched:
                        require(
                            dep in old and old[dep] == items.get(dep),
                            "edit.conflict",
                            dict(id=k, dependency=dep),
                        )
            # Imported facts cannot silently survive manual changes to their subject.
            modified = set(changed(items, original["items"])) & touched
            for doc, entry in state["bindings"].items():
                for b in entry["links"]:
                    if b["id"] in modified and "quote" not in b:
                        baseline = entry.get("baseline", {}).get(b["id"])
                        if baseline is not None and items.get(b["id"]) == baseline:
                            continue
                        record_issue(state, "manual_override", doc, [b["id"]], b["locator"])

        return self.transact(base, reason, edit, ops, token, preview)

    def restore(self, base, target, reason):
        require(self.roots is None and not self.frozen, "access.restore", "full workspace only")

        def change(s, _, rev):
            require(base == rev, "edit.conflict", rev)
            _, prior = self.read(target)
            require(("native" in s) == ("native" in prior), "native.restore_mode", target)
            if "native" in prior:
                require(all(prior["native"].get(k) == s["native"][k] for k in s["locked"]),
                        "native.locked", target)
                prior["locked"] = s["locked"]
                prior["pin_names"] = s.get("pin_names", [])
                s.update(prior)
                return
            prior["retired"] = sorted(
                (set(prior["retired"]) | set(s["items"]) | set(s["retired"])) - prior["items"].keys()
            )
            for entry in prior["bindings"].values():
                for link in entry["links"]:
                    if "quote" in link and "subject" not in link:
                        link["subject"] = subject_stamp(prior["items"], link["id"])
            s.update(prior)

        return self.transact(base, reason, change, native='native' in self.read(base)[1])


def record_issue(s, kind, source, targets, detail):
    data = dict(kind=kind, source=source, targets=sorted(set(targets)), detail=detail)
    key = digest(packed(data).encode())[:24]
    s["issues"][key] = dict(id=key, **data)
    return key
