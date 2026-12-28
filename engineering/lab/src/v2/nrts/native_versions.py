"""Host-only, whole-model Git releases. No checkout, staging area or remote transport."""
from collections import Counter, defaultdict
import difflib
import json
from pathlib import Path
import re
import tempfile

from .kernel import Problem, digest, packed, require
from .native import MAX_BYTES, check_state, compile_model, impacted_files, routes, validate_units
from .store import subject_stamp
from .versions import LocalRepository

INDEX = "native-index.json"
FORMAT = "nrts-native-1"
MAX_INDEX = 16 * 1024**2


def _hash(value):
    return digest(packed(value).encode())


def _evidence(w, state):
    """Re-read every cited row, including older direct quotes that lack a row number."""
    result, stamps = [], {}
    for doc, binding in state["bindings"].items():
        if not binding["links"]:
            continue
        require(binding.get("snapshot") and doc in state["sources"], "release.source", doc)
        pending = defaultdict(list)
        for link in binding["links"]:
            key = link["id"]
            if key not in stamps:
                stamps[key] = subject_stamp(state["items"], key)
            require(stamps[key] and stamps[key] == link.get("subject") and link.get("quote")
                    and link.get("status") == "quoted_not_verified", "release.subject", key)
            if link.get("origin") == "layout_schedule":
                design = state["bindings"].get(link["designSource"], {})
                require(design.get("sha256") == link["designHash"], "release.source", key)
            pending[packed(link["locator"])].append(link)
        seen = set()
        for idx, row in enumerate(w.source_rows(state["sources"][doc])):
            loc = packed(row["locator"])
            if loc not in pending:
                continue
            require(loc not in seen, "release.location", idx)
            seen.add(loc)
            for link in pending[loc]:
                require(link.get("index", idx) == idx and link["quote"] in row["text"],
                        "release.quote", link["id"])
                # Never include original names, locators, quotations, record payloads or logs.
                result.append(_hash([doc, binding["sha256"], link, row]))
        require(len(seen) == len(pending), "release.location", len(pending) - len(seen))
    return sorted(result)


def _manifest(revision, state, checks, evidence):
    files, items = state["native"], state["items"]
    locked, pins = state.get("locked", []), state.get("pin_names", [])
    require(isinstance(locked, list) and locked == sorted(set(locked)) and set(locked) <= files.keys(),
            "release.locks", locked)
    require(isinstance(pins, list) and pins == sorted(set(pins)), "release.pins", pins)
    require(routes(items, pins) == state.get("pinned", {}), "native.intent_mismatch", "release")
    verdict = checks["verification"]
    for status in ("violated", "undecided"):
        require(not verdict[status], "constraint." + status, verdict[status])
    require(not verdict.get("not_applicable"), "release.not_applicable", verdict.get("not_applicable"))
    require(type(revision) is int and 0 < revision < 2**62, "release.revision", revision)
    provenance={}
    if "modelSeed" in state:
        from .model_seed import validate
        validate(state["modelSeed"],state)
        provenance["modelSeed"]=state["modelSeed"]
    return dict(**provenance,format=FORMAT, revision=revision, nativeView=state.get("nativeView", 1), locked=locked, pin_names=pins,
                pinned=state.get("pinned", {}), files={k: digest(v.encode()) for k, v in files.items()},
                modelHash=checks["modelHash"], indexHash=_hash(items), verificationHash=_hash(verdict),
                dependencies=checks["graph"]["relatedFiles"], citations=evidence)


class NativeVersions(LocalRepository):
    directory = "native-versions.git"
    ref = "refs/heads/native"

    def _read_tree(self, commit):
        """Read regular blobs by object ID. No paths from Git reach the filesystem here."""
        require(isinstance(commit, str) and re.fullmatch("[0-9a-f]{40}", commit), "commit.invalid", commit)
        self.git("merge-base", "--is-ancestor", commit, self.ref)
        entries = self.git("ls-tree", "-zl", commit).split(b"\0")[:-1]
        require(2 <= len(entries) <= 65, "release.tree", len(entries))
        blobs, total = {}, 0
        for entry in entries:
            metadata, name = entry.decode("utf8").split("\t", 1)
            mode, kind, oid, size = metadata.split()
            require(mode == "100644" and kind == "blob" and name not in blobs and
                    re.fullmatch("[0-9a-f]{40}", oid), "release.tree", name)
            if name == INDEX:
                require(int(size) <= MAX_INDEX, "release.index_size", size)
            else:
                total += int(size)
                require(total <= MAX_BYTES, "native.size", total)
            blobs[name] = self.git("cat-file", "blob", oid).decode("utf8")
        require(INDEX in blobs, "release.index", commit)
        index_text = blobs.pop(INDEX)
        validate_units(blobs)
        index = json.loads(index_text)
        require(isinstance(index, dict) and index.get("format") == FORMAT and
                type(index.get("nativeView")) is int and index["nativeView"] in (1, 2),
                "release.format", commit)
        refs = index["citations"]
        require(isinstance(refs, list) and all(isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v)
                                               for v in refs) and refs == sorted(refs), "release.citations", commit)
        items, checks = compile_model(blobs, instance_ports=index["nativeView"] == 2)
        state = dict(native=blobs, items=items, **{k: index[k] for k in ("locked", "pin_names", "pinned", "nativeView")})
        if "modelSeed" in index:
            state["modelSeed"]=index["modelSeed"]
        require(packed(_manifest(index["revision"], state, checks, refs)) == index_text, "release.mismatch", commit)
        return index, blobs

    def read(self, commit):
        try:
            return self._read_tree(commit)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise Problem("release.invalid", commit) from exc

    def _checked_manifest(self, base, state):
        require(state.get("native"), "native.draft_only", "native files required")
        require(not state["issues"], "release.unresolved", sorted(state["issues"])[:40])
        checks = check_state(state, "publish")
        from .operating import verify_bound_pairs
        verify_bound_pairs(self.w, state, checks)
        from .manual_draft import verify_bound as verify_handbooks
        verify_handbooks(self.w,state)
        if state.get("assemblies") or any(l.get("origin")=="schedule" for b in state["bindings"].values() for l in b["links"]):
            from .assembly import verify_bound
            verify_bound(self.w, state)
        from . import formal_edits
        if formal_edits.FIELD in state:
            formal_edits.validate(self.w,state)
        index = _manifest(base, state, checks, _evidence(self.w, state))
        require(len(packed(index).encode()) <= MAX_INDEX, "release.index_size", MAX_INDEX)
        return index, checks

    def audit(self, commit):
        """Check a release against its original local revision even after later edits."""
        index, _ = self.read(commit)
        base = index["revision"]
        _, saved = self.w.read(base)
        local, checks = self._checked_manifest(base, saved)
        require(index == local, "release.history_mismatch", base)
        return dict(commit=commit, revision=base, modelHash=index["modelHash"], releaseHash=_hash(index),
                    verification=checks["verification"]["status"], citationCount=len(index["citations"]),
                    localRevisionMatched=True, semanticReview="not_certified")

    def _prepare(self, base, state, head):
        index, checks = self._checked_manifest(base, state)
        old, before = self.read(head) if head else ({}, {})
        files = state["native"]
        paths = sorted(before.keys() | files.keys())
        changes = [dict(file=k, previous=old.get("files", {}).get(k), current=index["files"].get(k))
                   for k in paths if before.get(k) != files.get(k)]
        touched = impacted_files(dict(native=before, nativeNeighbors=old.get("dependencies", {})),
                                 dict(native=files, nativeNeighbors=index["dependencies"]))
        policy = ("locked", "pin_names", "pinned", "nativeView")
        prior, current = Counter(old.get("citations", [])), Counter(index["citations"])
        desc = dict(base=base, head=head, releaseHash=_hash(index), modelHash=index["modelHash"],
                    files=changes, affected=sorted(touched), changed=index != dict(old, revision=base),
                    policyChanged=any(old.get(k) != index[k] for k in policy),
                    citationsChanged=prior != current, citationsAdded=sum((current - prior).values()),
                    citationsRemoved=sum((prior - current).values()),
                    citationCount=len(index["citations"]), verification=checks["verification"]["status"],
                    locked=index["locked"], pinned=index["pinned"])
        plan = dict(desc, token=_hash([FORMAT, str(self.w.path), desc]))
        return plan, index, before

    def plan(self, base, *, diff=False):
        rev, state = self.w.read()
        require(type(base) is int and rev == base, "release.stale", rev)
        head = self.head()
        plan, _, before = self._prepare(base, state, head)
        if diff:
            plan["diff"] = {c["file"]: list(difflib.unified_diff(
                before.get(c["file"], "").splitlines(keepends=True),
                state["native"].get(c["file"], "").splitlines(keepends=True),
                fromfile=c["file"], tofile=c["file"])) for c in plan["files"]}
        with self.w.db() as db:
            current = db.execute("SELECT MAX(rev) FROM history").fetchone()[0]
        require(current == base and self.head() == head, "release.stale", current)
        return plan

    def publish(self, base, token):
        # Serialize workspace writers through the final atomic Git reference update.
        with self.w.db(True) as db:
            rev, state = self.w.at(db)
            require(type(base) is int and rev == base, "release.stale", rev)
            parent = self.head()
            plan, index, _ = self._prepare(base, state, parent)
            require(token == plan["token"], "release.review_required", parent)
            require(plan["changed"], "release.no_changes", base)
            tree_entries = []
            for name, content in sorted({INDEX: packed(index), **state["native"]}.items()):
                blob = self.git("hash-object", "-w", "--stdin", data=content.encode()).decode().strip()
                tree_entries.append(f"100644 blob {blob}\t{name}\0")
            tree = self.git("mktree", "-z", data="".join(tree_entries).encode()).decode().strip()
            oid = self.git("commit-tree", tree, *(["-p", parent] if parent else []),
                           "-m", f"Native workspace revision {base}").decode().strip()
            self.git("update-ref", "--no-deref", self.ref, oid, parent or "0" * 40)
            return oid

    def export(self, commit, destination):
        """Revalidate and reconstruct a new directory. No copies of the evidence store."""
        index, files = self.read(commit)
        out = Path(destination).absolute()
        require(not out.exists() and not out.is_symlink(), "release.destination", str(out))
        require(not out.resolve().is_relative_to(self.repo.resolve()), "release.destination", str(out))
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            folder = Path(tmp) / "model"
            folder.mkdir()
            for name, text in {INDEX: packed(index), **files}.items():
                with (folder / name).open("xb") as stream:
                    stream.write(text.encode())
                require((folder / name).read_bytes() == text.encode(), "release.mismatch", name)
            require(not out.exists(), "release.destination", str(out))
            folder.rename(out)
        return dict(commit=commit, revision=index["revision"], path=str(out), files=sorted(files), modelHash=index["modelHash"],
                    locked=index["locked"], pinned=index["pinned"], citationCount=len(index["citations"]),
                    evidenceIncluded=False)
