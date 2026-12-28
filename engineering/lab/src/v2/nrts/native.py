"""Native multi-file SysML drafts. Text is authoritative, all indices are replaceable."""
import difflib
import json
import os
import re
import tempfile
from collections import Counter
from pathlib import Path

from .kernel import Problem, digest, packed, require, toolkit
from .native_graph import projection

MAX_BYTES = 16 * 1024**2


def validate_units(files):
    require(isinstance(files, dict) and 1 <= len(files) <= 64, "native.files", "1..64")
    require(len({k.casefold() for k in files}) == len(files), "native.duplicate", "case collision")
    for k, v in files.items():
        require(re.fullmatch(r"[\w-][\w.-]{0,93}\.sysml", k)
                and not re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])", k.split(".")[0]),
                "native.filename", k)
        require(isinstance(v, str) and v.strip() and "\0" not in v, "native.text", k)
    require(sum(len(v.encode()) for v in files.values()) <= MAX_BYTES, "native.size", MAX_BYTES)


def run(folder, files, command, *options, names=()):
    paths = [str(folder / k) for k in sorted(files)]
    lib = os.environ.get("NRTS_LIB")
    require(lib and Path(lib).is_dir(), "kernel.library_missing", lib)
    return toolkit(command, *options, "--lib", lib, *paths, *names, timeout=60)


def materialize(folder, files):
    validate_units(files)
    for name, text in files.items():
        (folder / name).write_bytes(text.encode())


def verdicts(p, folder, files):
    lines = p.stdout.strip().splitlines()
    require(p.returncode in (0, 1) and lines and not p.stderr.strip(),
            "native.verify", (p.stderr or p.stdout)[-500:])
    lengths = {name: len(text.splitlines()) for name, text in files.items()}
    rules = []
    for raw in lines[:-1]:
        line = raw.lstrip()
        m = re.fullmatch(r"(.+):(\d+):(\d+)\s+(.+) \((\w+)(?:, (satisfies .+|assumption))?\): (satisfied|VIOLATED|undecided)(?: \((.*)\))?", line)
        require(m, "native.verdict", line[:300])
        file, number, col, name, kind, claim, status, reason = m.groups()
        path = Path(file)
        require(path.parent == folder and path.name in files and
                1 <= int(number) <= lengths[path.name], "native.location", file)
        row = dict(file=path.name, line=int(number), column=int(col), name=name,
                   kind=kind, claim=claim, status=status.lower(), reason=reason)
        if claim == "assumption":
            require(raw != line, "native.unexpected_detail", line[:200])
            row.update(role="assumption", claim=None)
        if raw != line:
            require(rules and rules[-1]["kind"] == "SatisfyRequirementUsage"
                    and kind == "ConstraintUsage" and status in ("VIOLATED", "undecided")
                    and (rules[-1]["status"] in ("undecided", "violated")
                         or rules[-1]["reason"] == "an assumption does not hold"),
                    "native.unexpected_detail", line[:200])
            rules[-1].setdefault("details", []).append(row)
        else:
            rules.append(row)
    counts = Counter(r["status"] for r in rules)
    a, b, c = (counts[x] for x in ("satisfied", "violated", "undecided"))
    require(lines[-1] == f"{a} satisfied, {b} violated, {c} undecided" and p.returncode == int(b > 0),
            "native.totals", lines[-1])
    return dict(satisfied=a, violated=b, undecided=c, rules=rules,
                status="violated" if b else "undecided" if c else "evaluated" if a else "unruled")


def _strict(folder, files):
    p = run(folder, files, "check", "--strict", "--format", "json")
    try:
        data = json.loads(p.stdout)
    except ValueError as e:
        raise Problem("kernel.failed", p.stderr[-400:]) from e
    require(not p.returncode and not data["findings"], "sysml.invalid", data["findings"][:12])
    return data


# Ignore quoted identifiers, strings, notes and block comments. The native graph
# comparison below, not this lexical pass, decides whether the probe is usable.
_TOKENS = re.compile(r"""//[^\r\n]*|/\*.*?\*/|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|\bassume\b""", re.S)


def _conjunction(folder, files, rows):
    """Evaluate A and B in the same disposable paths, preserving native graph identities."""
    probe = {k: _TOKENS.sub(lambda m: "require" if m[0] == "assume" else m[0], v)
             for k, v in files.items()}
    materialize(folder, probe)
    _strict(folder, probe)
    p = run(folder, probe, "convert", "--to", "compact-json")
    require(not p.returncode, "native.probe_convert", p.stderr[-300:])
    actual = json.loads(p.stdout)
    require(isinstance(actual, list) and len(rows) == len(actual), "native.probe_graph", "size")
    for expected, found in zip(rows, actual):
        if expected["@type"] == "RequirementConstraintMembership" and expected["kind"] == "assumption":
            expected = dict(expected, kind="requirement")
        require(expected == found, "native.probe_graph", expected["@id"])
    return verdicts(run(folder, probe, "verify"), folder, probe)["rules"]


def _applicability(folder, files, rows, result):
    """A true A ⇒ B alone cannot certify applicability. Never discard a raw violation."""
    result["nativeCounts"] = {k: result[k] for k in ("satisfied", "violated", "undecided")}
    result["not_applicable"] = 0
    claims = [r for r in result["rules"] if r["kind"] == "SatisfyRequirementUsage"]
    if not claims or not any(r["@type"] == "RequirementConstraintMembership" and
                             r.get("kind") == "assumption" for r in rows):
        return
    # Replacing a keyword shifts later columns on the same line. Never join
    # ambiguous statements by position in the solver output or subject name.
    def key(r):
        return r["file"], r["line"], r["name"], r["claim"]

    counts = Counter(map(key, claims))
    alternate = {}
    if any(r["status"] == "satisfied" for r in claims):
        try:
            require(not any(r["@type"] == "SatisfyRequirementUsage" and r.get("isNegated")
                            for r in rows), "native.probe_negated", "negative claim")
            for row in _conjunction(folder, files, rows):
                if row["kind"] == "SatisfyRequirementUsage":
                    alternate.setdefault(key(row), []).append(row["status"])
        except (Problem, ValueError) as exc:
            result["probeError"] = getattr(exc, "code", "native.probe_format")
    for r in claims:
        r["nativeStatus"] = r["status"]
        if r["status"] != "satisfied":
            r["applicability"] = "applicable" if r["status"] == "violated" else "unknown"
            continue
        matches = alternate.get(key(r), [])
        combined = matches[0] if r["claim"] and counts[key(r)] == len(matches) == 1 else "unknown"
        r["conjunctionStatus"] = combined
        if combined == "satisfied":
            r["applicability"] = "applicable"
            continue
        r["applicability"] = "not_applicable" if combined == "violated" else "unknown"
        r["status"] = "not_applicable" if combined == "violated" else "undecided"
        result["satisfied"] -= 1
        result[r["status"]] += 1
    result["status"] = ("violated" if result["violated"] else "undecided" if result["undecided"]
                        else "evaluated" if result["satisfied"] else "not_applicable")


def compile_model(files, *, instance_ports=True, evidence=None, inspect_graph=None):
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        materialize(folder, files)
        data = _strict(folder, files)
        verdict = verdicts(run(folder, files, "verify"), folder, files)
        graph = run(folder, files, "convert", "--to", "compact-json")
        require(graph.returncode == 0, "native.convert", graph.stderr[-400:])
        try:
            rows = json.loads(graph.stdout)
            del graph
            origins = {} if evidence is not None or inspect_graph is not None else None
            items, stats = projection(rows, sorted(files), instance_ports=instance_ports, origins=origins)
        except (KeyError, ValueError, TypeError, AttributeError) as e:
            raise Problem("native.graph", str(e)[:300]) from e
        if inspect_graph is not None:
            inspect_graph(folder, files, rows, items, origins)
        _applicability(folder, files, rows, verdict)
        if evidence is not None:
            from .native_evidence import narrow
            evidence["independent"], evidence["method"] = narrow(
                folder, files, evidence["previous"], rows, origins, run, materialize)
        return items, dict(**data["summary"], verification=verdict, graph=stats,
                           modelHash=digest(packed(files).encode()))


def routes(items, names):
    """Only explicit, host-selected named flows. No inference from a label or a net."""
    result = {}
    for path in names:
        found = [e for e in items.values() if e["path"] == path and e["metaclass"] == "FlowUsage"]
        require(len(found) == 1 and found[0]["kind"] == "connection" and "@" not in path,
                "native.flow_unknown", path)
        e = found[0]
        result[path] = {}
        for side, key in (("source", e["left"]), ("target", e["right"])):
            port = items[key]
            identity = [port["file"], port["path"]]
            if port.get("projectionOnly"):
                identity.append(port["declaration"])
            result[path][side] = identity
    return result


def enforce_routes(state, previous, checks, preview):
    pinned = previous.get("pinned", {})
    actual = routes(state["items"], state.get("pin_names", []))
    diff = {key: dict(expected=v, actual=actual.get(key)) for key, v in pinned.items()
            if actual.get(key) != v}
    checks["routeChanges"] = diff
    require(preview or not diff, "native.intent_mismatch", diff)
    state["pinned"] = actual


def impacted_files(previous, current):
    """Traverse BOTH revisions. Removing an import must not erase the former dependency."""
    old, new = previous.get("native", {}), current["native"]
    names = old.keys() | new.keys()
    dirty = {name for name in names if old.get(name) != new.get(name)}
    if not dirty:
        return dirty
    graphs = []
    for state in (previous, current):
        graph = state.get("nativeNeighbors")
        if not isinstance(graph, dict) or graph.keys() != state.get("native", {}).keys():
            return set(names)  # Old revision without a checked graph.
        graphs.append(graph)
    pending = list(dirty)
    while pending:
        changed = pending.pop()
        for graph in graphs:
            for name in graph.get(changed, ()):
                if name not in dirty:
                    dirty.add(name)
                    pending.append(name)
    return dirty


def check_state(state, mode="inspect", *, inspect_graph=None):
    if "native" not in state:
        from .constraints import assess
        return assess(state["items"], mode=mode)[1]
    # Earlier revisions did not index per-instance inherited ports. Verify
    # them exactly as saved until an explicit native edit rebuilds the index.
    require(state.get("nativeView", 1) in (1, 2), "native.view_version", state.get("nativeView"))
    items, checks = compile_model(state["native"], instance_ports=state.get("nativeView", 1) == 2,
                                  inspect_graph=inspect_graph)
    require(items == state["items"], "native.index_changed", "rebuild with pinned toolkit")
    require(routes(items, state.get("pin_names", [])) == state.get("pinned", {}), "native.intent_mismatch", "route")
    if mode != "inspect":
        require(not checks["verification"]["violated"], "constraint.violated", checks["verification"])
    return checks


def evaluate(w, base, names):
    rev, s = w.read()
    require(base == rev and "native" in s, "native.revision", rev)
    return evaluate_snapshot(s,rev,names)


def evaluate_snapshot(s,rev,names):
    """Evaluate only exact indexed paths from a previously compiled in-memory snapshot."""
    require(0 < len(names) <= 32, "native.names", names)
    wanted = set(names)
    matches = Counter(e["path"] for e in s["items"].values()
                      if not e.get("projectionOnly") and e["path"] in wanted)
    arguments = []
    for name in names:
        require(matches[name] == 1 and len(name) <= 512, "native.names", name)
        if re.fullmatch(r"\w+(?:::\w+)*", name):
            arguments.append(name)
        else:
            # Pass a sequence of quoted names, never a command option or expression.
            parts = name.split("::")
            require(all(re.fullmatch(r"[\w .+()/#@%Ωµ=,·|\-]+", p) for p in parts),
                    "native.names", name)
            arguments.append("::".join(f"'{p}'" for p in parts))
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        materialize(folder, s["native"])
        p = run(folder, s["native"], "eval", names=arguments)
        require(not p.returncode and not p.stderr.strip(), "native.eval", (p.stderr or p.stdout)[-600:])
        return dict(revision=rev, output=p.stdout[:16000], truncated=len(p.stdout) > 16000)


def receipt(w, request_id):
    """Read one actor's save outcome and the current head from one database snapshot."""
    require(w.roots is None and not w.frozen, "access.native", "whole workspace only")
    require(isinstance(request_id, str) and 0 < len(request_id.strip()) <= 100, "request.token", request_id)
    with w.db() as db:
        head, kind, saved, revision, base, contributors = db.execute(
            """SELECT head, json_extract(request, '$[2][0]'), json_extract(response, '$.saved'),
                      json_extract(response, '$.revision'), json_extract(response, '$.base'), json_extract(response, '$.contributors')
               FROM (SELECT MAX(rev) AS head FROM history)
               LEFT JOIN receipts ON actor=? AND token=?""", (w.actor, request_id)
        ).fetchone()
    if kind != "native":
        # It could still be in flight, rejected, rolled back, or never sent.
        return dict(revision=head, status="unknown")
    require(saved in (0, 1) and isinstance(base, int) and isinstance(revision, int)
            and revision == base + saved and revision <= head, "native.receipt_invalid", request_id)
    return dict(revision=head, resultRevision=revision, base=base, current=revision == head,
                status="saved" if saved else "unchanged",
                **({"contributors": json.loads(contributors)} if contributors else {}))


def read(w, base=None, file=None, offset=0, limit=8000):
    rev, s = w.read()
    require(base is None or rev == base, "edit.conflict", rev)
    docs = s.get("native", {})
    require(docs or not s["items"], "native.separate_workspace", rev)
    result = dict(revision=rev, files=[dict(file=k, sha256=digest(v.encode()), chars=len(v))
                                      for k, v in docs.items()], locked=s.get("locked", []), pinned=s.get("pinned", {}))
    if file is not None:
        require(file in docs, "native.missing", file)
        require(0 <= offset <= len(docs[file]) and 1 <= limit <= 16000, "page.invalid", offset)
        result.update(file=file, offset=offset, text=docs[file][offset:offset+limit])
    return result


def patch(w, base, edits, reason, *, preview=True, token=None, lock=(), pin=(), materials=None, layout=None, datasheet=None,
          expected_review=None, contributors=None, operating=None, inspect_graph=None, project=None, procedure=None, operations=None, assembly=None, layout_change=None, formal_edit=None, initial=None):
    require(w.roots is None and not w.frozen, "access.native", "whole workspace only")
    require(1 <= len(edits) <= 64, "native.batch", len(edits))

    def change(s, before, rev):
        require(base == rev, "edit.conflict", rev)
        require("native" in s or not (s["items"] or s["retired"]), "native.separate_workspace", rev)
        if initial is not None:
            from .first_build import Prepared
            require(type(initial) is Prepared and bool(assembly)!=bool(project) and
                    w.actor=="workbench" and w.before_save and token is None and
                    (not project or not (lock or pin or inspect_graph)) and
                    not any((layout_change,operating,procedure,materials,layout,
                             datasheet,formal_edit,operations,contributors)),
                    "access.ingest","one initial model on an empty draft")
            if assembly:
                initial.stage(s,rev,assembly)
            else:
                from .first_records import stage
                stage(initial,s,rev,edits,project)
        if layout_change:
            if layout_change.kind == "network_undo":
                require(edits == layout_change.edits and layout == layout_change.binding, "network.changed", base)
            else:
                require(layout_change.kind in ("retag", "network") and layout and edits == [layout_change.edit]
                        and layout == (layout_change.info, layout_change.anchors), layout_change.kind+".changed", base)
            layout_change.stage(w,s)
        if operating:
            operating.stage(w, s)
        if procedure:
            procedure.stage(w, s)
        if assembly:
            assembly.stage(s)
        files = dict(s.get("native", {}))
        diffs = []
        touched = set()
        for edit in edits:
            name = edit.get("file")
            require(isinstance(name, str) and name not in touched, "native.repeated", name)
            require(name not in s.get("locked", []), "native.locked", name)
            if name in {x["file"] for x in s.get("assemblies",{}).values()}:
                require(assembly and name==assembly.file, "schedule.protected", name)
            if s.get("procedure") and procedure is None:
                from .procedure import FILE
                require(name!=FILE,"procedure.protected",name)
            touched.add(name)
            old = files.get(name)
            expected = digest(old.encode()) if old is not None else None
            require("sha256" in edit and edit["sha256"] == expected, "native.stale", name)
            new = edit["text"]
            match = edit.get("match")
            if match is not None:
                require(old is not None and isinstance(match, str) and match and isinstance(new, str),
                        "native.match", name)
                pos = old.find(match)
                require(pos >= 0 and old.find(match, pos+1) < 0, "native.not_unique", name)
                new = old[:pos] + new + old[pos + len(match):]
            if new is None:
                require(old is not None, "native.missing", name)
                del files[name]
            else:
                require(isinstance(new, str), "native.text", name)
                files[name] = new
            if old != new:
                diffs.extend(difflib.unified_diff((old or "").splitlines(), (new or "").splitlines(),
                                                  fromfile=name, tofile=name, lineterm=""))
        from . import formal_edits
        if formal_edits.FILE in touched and formal_edits.active(s):
            from .authoring import ACTOR
            require(w.actor==ACTOR and operations and isinstance(formal_edit,formal_edits.Extension) and
                    touched=={formal_edits.FILE} and formal_edits.FILE in files,
                    "project.protected","recovered model requires typed additions")
            formal_edit.stage(s,files)
        else:
            require(formal_edit is None,"project.protected","wrong model")
        validate_units(files)
        require(set(lock) <= files.keys(), "native.lock", lock)
        s["locked"] = sorted(set(lock) | set(s.get("locked", [])))
        s["pin_names"] = sorted(set(pin) | set(s.get("pin_names", [])))
        s["native"] = files
        return dict(files=sorted(touched), diff="\n".join(diffs)[:16000],
                    **({"contributors": contributors} if contributors else {}),
                    truncated=sum(len(x)+1 for x in diffs)>16000)

    request = ["native", edits, list(lock), list(pin)]
    if layout_change:
        request.append(layout_change.request)
    if operating:
        request.append(operating.request)
    if datasheet:
        request.append(datasheet[0])
    if materials:
        request.append(materials[0])
    if layout:
        request.append(layout[0])
    if project:
        request.append(project[0])
    if procedure:
        request.append(procedure.request)
    if assembly:
        request.append(assembly.request)
    if initial is not None:
        request.append(dict(folder=initial.folder))
    if formal_edit is not None:
        request.append(formal_edit.request)
    if expected_review is not None:
        request.append(dict(integrationReview=expected_review, contributors=contributors))
    return w.transact(base, reason, change, request, token, preview, native=True,
                      blocks=initial.blocks if initial is not None else None,
                      materials=materials, layout=layout, datasheet=datasheet, expected_review=expected_review,
                      operating=operating, inspect_graph=inspect_graph, project=project, procedure=procedure, operations=operations, assembly=assembly, layout_change=layout_change,
                      formal_edit=formal_edit)


def load(w, base, paths, locked=(), pin=()):
    require(sum(p.stat().st_size for p in paths) <= MAX_BYTES, "native.size", MAX_BYTES)
    require(len({p.name for p in paths}) == len(paths), "native.duplicate", "duplicate basename")
    edits = []
    for path in paths:
        require(path.stat().st_size <= MAX_BYTES, "native.size", path.name)
        edits.append(dict(file=path.name, sha256=None, text=path.read_bytes().decode("utf8")))
    return patch(w, base, edits, "Import native sources", preview=False, lock=locked, pin=pin)


def export(w, base, out):
    rev, s = w.read()
    require(rev == base and "native" in s, "native.revision", rev)
    checks = check_state(s)
    out.mkdir(parents=True, exist_ok=False)
    materialize(out, s["native"])
    return dict(revision=rev, path=str(out), draft=True, checks=checks)
