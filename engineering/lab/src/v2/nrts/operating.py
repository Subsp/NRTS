"""Reconcile a pinned demand schedule and operating limits as one native draft."""
from collections import Counter
import json

from . import datasheet, materials
from .kernel import Problem, digest, packed, require
from .store import row_count


def _hash(value):
    return digest(packed(value).encode())


def _generated(w, state, doc, sha, kind):
    binding = state["bindings"].get(doc)
    require(binding and binding.get("snapshot") and binding["sha256"] == sha, "source.stale", doc)
    prior = binding.get("generated")
    if kind == "datasheet":
        edit, prepared = datasheet._prepare(w, state, doc, sha)
        info = prepared[0]
    else:
        require(row_count(state["sources"][doc]) <= 64, "operating.size", doc)
        existing = bool(prior and prior["sourceHash"] == sha)
        edit, info, anchors = materials._prepare(w, state, doc, sha, recheck=existing)
        prepared = (info, anchors)
    require(not info["partial"], "operating.partial", info)
    current = state.get("native", {}).get(edit["file"])
    if prior:
        require(prior["file"] == edit["file"] and current is not None
                and digest(current.encode()) == prior["fileHash"], "operating.local_edits", edit["file"])
        edit["sha256"] = prior["fileHash"]
    else:
        require(current is None, "operating.file_exists", edit["file"])
    return edit, prepared


def _facts(w, state, kind, prepared):
    """Keys retain identity, configuration, conditions, dimension and bound, not line positions."""
    info, anchors = prepared[:2]
    facts = {}
    if kind == "materials":
        rows = list(w.source_rows(state["sources"][info["source"]]))
        for anchor in anchors:
            if anchor["path"].count("::") != 3:
                continue
            record = rows[anchor["index"]]
            fields = json.loads(record["text"])
            key = packed({k: v for k, v in fields.items() if k not in ("value", "datasheet_sha256")})
            require(key not in facts, "operating.ambiguous", anchor["locator"])
            facts[key] = dict(index=anchor["index"], locator=anchor["locator"], path=anchor["path"],
                              value=fields["value"], unit=fields["unit"], fields=fields)
        require(len(facts) == len(rows), "operating.missing_property", info["source"])
    else:
        for path, row, bound in anchors:
            key = packed([row["scope"]["maker"], row["scope"]["model"], row["category"], row["property"],
                          row["condition"], row["unit"], bound])
            require(key not in facts, "operating.ambiguous", row["locator"])
            facts[key] = dict(index=row["index"], locator=row["locator"], path=path,
                              value=row["values"][bound], unit=row["unit"], revision=row["scope"]["revision"])
    return facts


def _link_hashes(state, doc, kind, prepared):
    info = prepared[0]
    require(state["bindings"][doc].get("generated") == dict(file=info["file"], sourceHash=info["sha256"],
            fileHash=info["fileHash"]), "operating.generation", doc)
    expected = (datasheet._links(state, *prepared[:2]) if kind == "datasheet"
                else materials._citations(state, prepared))
    actual = [e for e in state["bindings"][doc]["links"] if e.get("origin") == kind]
    hashes = Counter(_hash(e) for e in actual)
    require(hashes and hashes == Counter(_hash(e) for e in expected), "operating.evidence", doc)
    return hashes


def _baseline(w, state, doc, kind, facts):
    """Recover only proof-bearing automatic issues. Never infer a past link from similar text."""
    binding = state["bindings"][doc]
    prior = binding.get("generated")
    if not prior:
        return [], []
    sha = prior["sourceHash"]
    pending = {k: i for k, i in state["issues"].items() if i["source"] == doc and i["kind"] == "source.changed"
               and i["detail"].get("origin") == kind and i["detail"]["previous"] == sha}
    if pending:
        revisions = {issue["detail"]["priorRevision"] for issue in pending.values()}
        require(len(revisions) == 1, "operating.history", doc)
        _, old = w.read(revisions.pop())
        require(not any(e.get("origin") == kind for e in binding["links"]), "operating.active_links", doc)
    else:
        require(sha == binding["sha256"], "operating.history", doc)
        old = state
    require(old["bindings"][doc].get("generated") == prior, "operating.history", doc)
    _, previous = _generated(w, old, doc, sha, kind)
    actual = _link_hashes(old, doc, kind, previous)
    if pending:
        require(actual == Counter(i["detail"]["linkHash"] for i in pending.values()), "operating.history", doc)
    before = _facts(w, old, kind, previous)
    missing = [v["locator"] for k, v in before.items() if k not in facts]
    require(not missing, "operating.scope_loss", dict(source=doc, count=len(missing), oldLocations=missing[:12]))
    changes = []
    for key, new in facts.items():
        was = before.get(key)
        if was != new:
            def summary(fact):
                return {k: v for k, v in fact.items() if k != "fields"} if fact else None
            reasons = (["new"] if not was else [k for k in ("revision", "value", "locator")
                                                if was.get(k) != new.get(k)])
            changes.append(dict(source=doc, before=summary(was), after=summary(new),
                                changes=reasons or ["document_pin"]))
    return sorted(pending), changes


def _rules(schedule, sha, sheet, demands):
    # The same gates and expression generator as the one-off datasheet_check.
    name = "Operating_" + _hash(schedule)[:20]
    lines, cases, blocked = ["package " + name + " {"], [], []
    for demand in sorted(demands.values(), key=lambda d: d["path"]):
        diagnostic = {}
        fields = demand["fields"]
        matches = datasheet.match_bounds(fields, sheet, diagnostic)
        if not matches:
            blocked.append(dict(index=demand["index"], locator=demand["locator"], path=demand["path"],
                                **diagnostic))
            continue
        row = diagnostic["limit"]
        case = dict(path=demand["path"], index=demand["index"], locator=demand["locator"],
                    value=demand["value"], unit=demand["unit"], condition=fields["condition"],
                    documentRevision=row["scope"]["revision"], limitIndex=row["index"], limit=row["locator"],
                    scopeIndices=[e["index"] for e in row["context"]], assertions={})
        for path, _, bound in matches:
            rule = bound + "_" + _hash(demand["path"])[:20]
            expr = datasheet.expression(demand["path"], path, bound)
            lines.append("    assert constraint " + rule + " { " + expr + " }")
            case["assertions"][rule] = dict(bound=bound, value=row["values"][bound], unit=row["unit"], path=path,
                                             expression=expr)
        cases.append(case)
    require(not blocked and cases, "operating.unresolved",
            dict(sourceHash=sha, matched=len(cases), total=len(blocked), rows=blocked[:12],
                 truncated=len(blocked) > 12))
    return dict(file=name + ".sysml", text="\n".join(lines) + "\n}\n", sha256=None), cases


class Pair:
    def __init__(self, w, state, base, source, sha256, schedule, schedule_sha256, review_token):
        require(source != schedule, "operating.sources", source)
        require(not any(doc != schedule and b.get("operating", {}).get("source") == source
                        for doc, b in state["bindings"].items()), "operating.shared_sheet", source)
        self.actor = w.actor
        self.workspace = str(w.path)
        self.inputs = dict(base=base, source=source, sha256=sha256, schedule=schedule,
                           schedule_sha256=schedule_sha256)
        self.request = dict(operating=self.inputs, review=review_token)
        self.docs = [(source, sha256, "datasheet"), (schedule, schedule_sha256, "materials")]
        self.edits, self.prepared, self.resolve, self.changes = [], {}, [], []
        for doc, sha, kind in self.docs:
            edit, prepared = _generated(w, state, doc, sha, kind)
            facts = _facts(w, state, kind, prepared)
            resolved, changes = _baseline(w, state, doc, kind, facts)
            self.edits.append(edit)
            self.prepared[kind] = prepared
            self.resolve.extend(resolved)
            self.changes.extend(changes)
            if kind == "materials":
                demands = facts
        rule, self.cases = _rules(schedule, sha256, self.prepared["datasheet"], demands)
        previous = state["bindings"][schedule].get("operating")
        present = state.get("native", {}).get(rule["file"])
        if previous:
            require(previous["source"] == source and previous["file"] == rule["file"] and present is not None
                    and previous["fileHash"] == digest(present.encode()), "operating.local_edits", rule["file"])
            rule["sha256"] = previous["fileHash"]
        else:
            require(present is None, "operating.file_exists", rule["file"])
        self.edits.append(rule)
        self.marker = dict(source=source, sha256=sha256, scheduleHash=schedule_sha256,
                           file=rule["file"], fileHash=digest(rule["text"].encode()))
        self.identity = _hash([self.inputs, self.edits, self.prepared, self.resolve, self.changes, self.cases])

    def stage(self, w, state):
        # Repeat the snapshot/block reads under the transaction. No manual citations are removed.
        fresh = Pair(w, state, **self.inputs, review_token=None)
        require(self.identity == fresh.identity, "operating.changed", self.inputs["base"])
        for doc, _, kind in self.docs:
            binding = state["bindings"][doc]
            binding["links"] = [link for link in binding["links"] if link.get("origin") != kind]
        for key in self.resolve:
            del state["issues"][key]

    def finish(self, state, checks, preview):
        schedule = self.inputs["schedule"]
        state["bindings"][schedule]["operating"] = self.marker
        evidence = {}
        for doc, _, kind in self.docs:
            evidence[doc] = sum(_link_hashes(state, doc, kind, self.prepared[kind]).values())
        outcomes = _outcomes(checks, self.marker["file"], self.cases)
        eligible = (not checks["verification"]["violated"] and not checks["routeChanges"]
                    and all(status == "satisfied" for status in outcomes.values()))
        token = _hash([self.identity, self.workspace, self.actor, checks["modelHash"], checks["verification"],
                       checks["routeChanges"], checks["evidenceImpact"], sorted(state["issues"])])
        if not preview:
            require(eligible, "operating.blocked", outcomes)
            require(self.request["review"] == token, "operating.review_changed", self.inputs["base"])
        return dict(eligible=eligible, review_token=token if eligible and preview else None, pair=self.marker,
                    cases=self.cases, results=outcomes, citations=evidence, changes=self.changes[:32],
                    changedCount=len(self.changes), replacedIssues=self.resolve[:40],
                    replaceCount=len(self.resolve), resolvedCount=0 if preview else len(self.resolve),
                    truncated=len(self.resolve) > 40 or len(self.changes) > 32,
                    physicalApplicability="unknown")


def _outcomes(checks, filename, cases):
    rules = [r for r in checks["verification"]["rules"] if r["file"] == filename]
    require(Counter(r["name"] for r in rules) == Counter(name for c in cases for name in c["assertions"])
            and all(r["kind"] == "AssertConstraintUsage" for r in rules), "operating.verification", filename)
    return {r["name"]: r["status"] for r in rules}


def verify_bound_pairs(w, state, checks):
    """A verified release must still reproduce the rules and both sets of live citations."""
    for schedule, binding in state["bindings"].items():
        marker = binding.get("operating")
        if not marker:
            continue
        _verify_pair(w, state, checks, schedule)


def _verify_pair(w, state, checks, schedule):
    binding = state["bindings"][schedule]
    marker = binding["operating"]
    source, sha = marker["source"], marker["sha256"]
    require(binding["sha256"] == marker["scheduleHash"], "operating.stale", schedule)
    sheet_file, sheet = _generated(w, state, source, sha, "datasheet")
    table_file, table = _generated(w, state, schedule, binding["sha256"], "materials")
    _link_hashes(state, source, "datasheet", sheet)
    _link_hashes(state, schedule, "materials", table)
    facts = _facts(w, state, "materials", table)
    rule, cases = _rules(schedule, sha, sheet, facts)
    require(marker["file"] == rule["file"] and marker["fileHash"] == digest(rule["text"].encode())
            and all(state["native"].get(e["file"]) == e["text"] for e in (sheet_file, table_file, rule))
            and all(v == "satisfied" for v in _outcomes(checks, rule["file"], cases).values()),
            "operating.stale", schedule)
    return cases, facts


def trace(w, base, assertion):
    """Follow a specific generated assertion back to both current records and its actual verdict."""
    from .native import check_state
    require(w.roots is None and not w.frozen, "access.native", "whole workspace only")
    rev, state = w.read()
    require(rev == base, "edit.conflict", rev)
    item = state["items"].get(assertion)
    require(item and item["metaclass"] == "AssertConstraintUsage", "operating.assertion", assertion)
    docs = [doc for doc, b in state["bindings"].items() if b.get("operating", {}).get("file") == item["file"]]
    require(len(docs) == 1, "operating.assertion", assertion)
    schedule = docs[0]
    marker = state["bindings"][schedule]["operating"]
    checks = check_state(state)
    cases, facts = _verify_pair(w, state, checks, schedule)
    matches = [c for c in cases if item["name"] in c["assertions"]]
    require(len(matches) == 1, "operating.assertion", assertion)
    case = matches[0]
    fact = next(v for v in facts.values() if v["path"] == case["path"])
    bound = case["assertions"][item["name"]]
    refs = []
    for source, path, origin in ((schedule, case["path"], "materials"), (marker["source"], bound["path"], "datasheet")):
        binding = state["bindings"][source]
        ids = [k for k, e in state["items"].items() if e["kind"] == "attribute" and e["path"] == path
               and e["file"] == binding["generated"]["file"]]
        require(len(ids) == 1, "operating.evidence", path)
        links = [link for link in binding["links"] if link["id"] == ids[0] and link.get("origin") == origin]
        require(len(links) == (1 if origin == "materials" else 6), "operating.evidence", path)
        refs.append(dict(source=source, sha256=binding["sha256"], path=path, citations=links))
    rule, = [r for r in checks["verification"]["rules"] if r["file"] == item["file"] and r["name"] == item["name"]]
    with w.db() as db:
        head = db.execute("SELECT MAX(rev) FROM history").fetchone()[0]
    require(head == base, "edit.conflict", head)
    return dict(revision=base, assertion=assertion, rule=rule, expression=bound["expression"],
                condition=fact["fields"]["condition"], role=fact["fields"]["role"],
                sourcePin=fact["fields"]["datasheet_sha256"], evidence=refs,
                physicalApplicability="unknown", modelHash=checks["modelHash"])


def _follow_up(w, state, source, sha, schedule, table_sha, error):
    """Read a bounded set of exact affected rows. Never infer a new pin or use neighbouring lines."""
    if error.code not in ("operating.unresolved", "operating.partial", "sheet.no_usable_rows"):
        return None
    info = error.details
    pinned = {source: sha, schedule: table_sha}
    for doc, key in pinned.items():
        binding = state["bindings"].get(doc)
        require(binding and binding.get("snapshot") and binding["sha256"] == key, "source.stale", doc)
    requests = {}

    def add(doc, idx, reason):
        requests.setdefault((doc, idx), set()).add(reason)

    if error.code == "operating.unresolved":
        for row in info["rows"]:
            add(schedule, row["index"], row["reason"])
            for alt in row.get("investigation", {}).get("rows", []):
                add(source, alt["index"], alt["reason"])
    elif info["source"] == source:
        rows, _ = datasheet._read(w, state, source, sha)
        for row in rows:
            if row["status"] != "parsed":
                add(source, row["index"], row["status"])
    else:
        for sample in info.get("samples", []):
            add(schedule, sample["index"], sample["cause"])

    records = []
    for (doc, idx), reasons in list(requests.items())[:12]:
        row = next(w.source_rows(state["sources"][doc], idx))
        key = _hash([pinned, doc, idx, row, sorted(reasons)])
        records.append(dict(key=key, source=doc, sha256=pinned[doc], index=idx, locator=row["locator"],
                            reasons=sorted(reasons), excerpt=row["text"][:320], truncated=len(row["text"]) > 320))
    return dict(reads=records, budget=12, truncated=bool(info.get("truncated")) or len(requests) > 12,
                status="pending", externalRead=False, autoCorrected=False)


def reconcile(w, base, source, sha256, schedule, schedule_sha256, *, preview=True, review_token=None, token=None):
    from .native import patch
    require(w.roots is None and not w.frozen and (preview or not w.read_only), "access.native", schedule)
    require(preview or (review_token and token), "operating.review_required", schedule)
    _, state = w.read(base)
    try:
        pair = Pair(w, state, base, source, sha256, schedule, schedule_sha256, review_token)
    except Problem as exc:
        if not preview or not exc.code.startswith(("operating.", "materials.", "sheet.")):
            raise
        follow_up = _follow_up(w, state, source, sha256, schedule, schedule_sha256, exc)
        head, _ = w.read()
        require(head == base, "edit.conflict", head)
        return dict(revision=base, saved=False, operating=dict(eligible=False, review_token=None,
                    blocked=exc.code, detail=exc.details, followUp=follow_up))
    return patch(w, base, pair.edits, "Check operating demands of " + schedule, preview=preview,
                 token=token, materials=pair.prepared["materials"], datasheet=pair.prepared["datasheet"],
                 operating=pair)
