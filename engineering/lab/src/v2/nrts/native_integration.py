"""Session-scoped native integrations. Workers can preview but never save or publish."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import secrets
from threading import Event, Lock, Thread
import time

from .kernel import Problem, digest, packed, require, preview_cancel
from .native import MAX_BYTES, patch
from .store import review_digest


def _head(w):
    with w.db() as db:
        return db.execute("SELECT MAX(rev) FROM history").fetchone()[0]


def _merge(files, batches, joins):
    """Positions always refer to the original bytes decoded as text, never a previous edit."""
    grouped = defaultdict(dict)
    for role, edits in [*sorted(batches.items()), ("@join", joins)]:
        seen = set()
        for edit in edits:
            name = edit["file"]
            require(isinstance(name, str) and name not in seen, "native.repeated", name)
            seen.add(name)
            original = files.get(name)
            sha = digest(original.encode()) if original is not None else None
            require(edit["sha256"] == sha, "native.stale", dict(file=name, batch=role))
            match, text = edit.get("match"), edit["text"]
            if match is not None:
                require(original is not None and match and isinstance(text, str), "native.match", name)
                pos = original.find(match)
                require(pos >= 0 and original.find(match, pos+1) < 0, "native.not_unique", name)
                span = (pos, pos+len(match))
            else:
                span = None
            grouped[name].setdefault((span, text), []).append(role)

    conflicts, merged, contributors = [], [], {}
    for name, edits in sorted(grouped.items()):
        original = files.get(name)
        roles = sorted({r for group in edits.values() for r in group})
        contributors[name] = roles
        if any(span is None for span, _ in edits):
            if len(edits) != 1:
                conflicts.append(dict(file=name, batches=roles, cause="whole_file"))
                continue
            text = next(iter(edits))[1]
        else:
            ordered = sorted(edits, key=lambda pair: pair[0])
            if any(a[0][1] > b[0][0] for a, b in zip(ordered, ordered[1:])):
                conflicts.append(dict(file=name, batches=roles, cause="overlap"))
                continue
            chunks, start = [], 0
            for (i, j), replacement in ordered:
                chunks.extend([original[start:i], replacement])
                start = j
            text = "".join(chunks + [original[start:]])
        sha = digest(original.encode()) if original is not None else None
        merged.append(dict(file=name, sha256=sha, text=text))
    return merged, conflicts, contributors


def _summary(result):
    checks = result["checks"]
    verdict = checks["verification"]
    failures = [r for r in verdict["rules"] if r["status"] != "satisfied"]
    return dict(modelHash=checks["modelHash"], verification=verdict["status"],
                violated=verdict["violated"], undecided=verdict["undecided"],
                notApplicable=verdict["not_applicable"], findings=failures[:8],
                moreFindings=len(failures) > 8, routeChanges=checks["routeChanges"],
                changed=len(result["changed"]), issues=result["issues"],
                evidenceReview=checks["evidenceImpact"]["requiresReview"])


def _preview(w, base, edits, stop):
    require(not stop.is_set(), "integration.cancelled", base)
    scope = preview_cancel.set(stop)
    try:
        result = patch(w, base, edits, "Native batch preview")
        require(not stop.is_set(), "integration.cancelled", base)
        return result
    finally:
        preview_cancel.reset(scope)


class Integrations:
    """One active read-only team per host. Completed reviews are local to this session."""

    def __init__(self, w):
        self.w = w
        self.jobs = {}
        self.lock = Lock()

    def _get(self, job):
        require(job in self.jobs, "integration.unknown", job)
        return self.jobs[job]

    def start(self, base, batches, joins=None, workers=4):
        w = self.w
        require(w.roots is None and not w.frozen, "access.native", "whole workspace only")
        joins = joins or []
        require(type(workers) is int and 1 <= workers <= 4 and 1 <= len(batches) <= 16,
                "integration.budget", "1..16 batches, 1..4 workers")
        require(all(role.isprintable() and role == role.strip() and 1 <= len(role) <= 80 and role != "@join" and edits
                    for role, edits in batches.items()), "integration.batch", "named nonempty batches")
        require(sum(map(len, batches.values())) + len(joins) <= 64, "native.batch", "64 edits")
        require(len(packed([batches, joins]).encode()) <= MAX_BYTES, "integration.size", MAX_BYTES)
        require(type(base) is int and base == _head(w), "edit.conflict", base)
        with self.lock:
            require(not any(j["state"] in {"running", "cancelling", "saving"} for j in self.jobs.values()),
                    "integration.busy", "wait or cancel current job")
            if len(self.jobs) >= 4:
                del self.jobs[next(iter(self.jobs))]
            job = secrets.token_hex(16)
            data = dict(job=job, base=base, state="running", ready=False, total=len(batches),
                        completed=0, batches={}, started=time.monotonic(), stop=Event())
            self.jobs[job] = data
            thread = Thread(target=self._run, args=(data, deepcopy(batches), deepcopy(joins), workers),
                            name="native-integrate", daemon=True)
            thread.start()
            return self._visible(data)

    def _run(self, data, batches, joins, workers):
        base, stop, w = data["base"], data["stop"], self.w

        def inspect(role):
            try:
                return _summary(_preview(w, base, batches[role], stop))
            except Problem as error:
                return dict(error=error.code, detail=error.details)

        try:
            rev, state = w.read()
            require(rev == base, "edit.conflict", rev)
            merged, conflicts, contributors = _merge(state.get("native", {}), batches, joins)
            original_hash = digest(packed(state.get("native", {})).encode())
            del state
            if conflicts:
                with self.lock:
                    data.update(conflicts=conflicts, contributors=contributors)
                raise Problem("integration.conflict", conflicts)
            with ThreadPoolExecutor(max_workers=min(workers, len(batches))) as pool:
                pending = {pool.submit(inspect, k): k for k in sorted(batches)}
                for future in as_completed(pending):
                    report = future.result()
                    with self.lock:
                        data["batches"][pending[future]] = report
                        data["completed"] += 1
                    if stop.is_set():
                        for f in pending:
                            f.cancel()
                        raise Problem("integration.cancelled", base)
            require(_head(w) == base, "edit.conflict", base)
            blocked = sorted(k for k, r in data["batches"].items() if r.get("error") or
                             r.get("violated") or r.get("routeChanges"))
            require(not blocked, "integration.batch_blocked", blocked)
            # Even individually safe proposals may violate a shared rule when combined.
            combined = _preview(w, base, merged, stop)
            require(_head(w) == base, "edit.conflict", base)
            review = review_digest(combined["checks"], combined["issues"])
            summary = _summary(combined)
            token = digest(packed([data["job"], base, batches, joins, review]).encode())
            with self.lock:
                data.update(combined=summary, contributors=contributors, diff=combined["diff"],
                            truncated=combined["truncated"], evidenceImpact=combined["checks"]["evidenceImpact"])
                require(not summary["violated"] and not summary["routeChanges"],
                        "integration.combined_blocked", base)
                require(summary["modelHash"] != original_hash, "integration.unchanged", base)
                require(not stop.is_set(), "integration.cancelled", base)
                data.update(state="ready", ready=True, integration_token=token, edits=merged, review=review)
        except Exception as error:
            with self.lock:
                if stop.is_set():
                    data.update(state="cancelled", error="integration.cancelled")
                elif isinstance(error, Problem):
                    status = "stale" if error.code == "edit.conflict" else "blocked"
                    data.update(state=status, error=error.code, detail=error.details)
                else:
                    data.update(state="failed", error="integration.worker", detail=type(error).__name__)
        finally:
            with self.lock:
                data["seconds"] = round(time.monotonic()-data["started"], 3)

    @staticmethod
    def _visible(data):
        internal = {"stop", "started", "edits", "review", "request"}
        return deepcopy({k: v for k, v in data.items() if k not in internal})

    def status(self, job):
        with self.lock:
            data = self._get(job)
            if data["ready"] and _head(self.w) != data["base"]:
                data.update(state="stale", ready=False, error="edit.conflict")
                data.pop("integration_token", None)
                data.pop("edits", None)
            return self._visible(data)

    def read(self, job, file, offset=0, limit=8000):
        """Return an exact page of the combined source, including a deletion marker."""
        with self.lock:
            data = self._get(job)
            require(data["ready"], "integration.not_ready", data["state"])
            require(_head(self.w) == data["base"], "edit.conflict", data["base"])
            edit = next((e for e in data["edits"] if e["file"] == file), None)
            require(edit is not None, "native.missing", file)
            text = edit["text"]
            size = len(text) if text is not None else 0
            require(0 <= offset <= size and 1 <= limit <= 16000, "page.invalid", offset)
            return dict(base=data["base"], file=file, previous=edit["sha256"],
                        sha256=digest(text.encode()) if text is not None else None,
                        deleted=text is None, chars=size, offset=offset, truncated=offset+limit < size,
                        text=text[offset:offset+limit] if text is not None else None)

    def cancel(self, job):
        with self.lock:
            data = self._get(job)
            require(data["state"] not in ("saving", "saved"), "integration.committed_or_saving", job)
            data["stop"].set()
            if data["state"] == "running":
                data["state"] = "cancelling"
            elif data["ready"]:
                data.update(ready=False, state="cancelled", error="integration.cancelled")
                data.pop("integration_token")
                data.pop("edits")
            return self._visible(data)

    def apply(self, job, integration_token, request_id):
        require(not self.w.read_only, "access.read_only", self.w.actor)
        require(isinstance(request_id, str) and 0 < len(request_id.strip()) <= 100,
                "request.token", request_id)
        with self.lock:
            data = self._get(job)
            previous = data["state"]
            require(previous == "ready" or previous == "saved" and data["request"] == request_id,
                    "integration.not_ready", previous)
            require(data["integration_token"] == integration_token, "integration.token", job)
            data.update(state="saving", ready=False)
        try:
            labels = " / ".join(sorted(data["batches"]))
            if len(labels) > 200:
                labels = labels[:199] + "…"
            reason = f"协同草稿 · {labels} · {job}"
            result = patch(self.w, data["base"], data["edits"], reason,
                           preview=False, token=request_id, expected_review=data["review"],
                           contributors=data["contributors"])
        except Exception as error:
            with self.lock:
                stale = isinstance(error, Problem) and error.code in ("edit.conflict", "integration.review_changed")
                data.update(state="stale" if stale else previous, ready=not stale and previous == "ready")
                if stale:
                    data.pop("integration_token", None)
                    data.pop("edits", None)
                    data["error"] = error.code
            raise
        with self.lock:
            data.update(state="saved", revision=result["revision"], request=request_id, saved=result["saved"])
        return result
