"""Navigate existing citations. A located designator occurrence never assigns a system port to a pad."""
from collections import defaultdict
from itertools import islice
import json
import re
import sys
from pathlib import Path

from .board_view import _head
from .intake import identity, _read
from .kernel import Problem, digest, packed, require
from .project_model import records
from .store import subject_stamp


def _metadata(w, state):
    docs, folders = {}, {}
    for key, b in state["bindings"].items():
        parts = b.get("inboxPath")
        if not parts or parts[-1] != "对象.json" or not b.get("snapshot"):
            continue
        proofs = [l for l in b["links"] if l.get("origin") == "project" and l["field"] == ["id"]]
        if not proofs:
            continue
        rows = list(w.source_rows(state["sources"][key]))
        raw = "\n".join(r["text"] for r in rows)
        require(b["sha256"] in {digest(raw.encode()), digest(raw.encode("utf-8-sig"))}, "project.snapshot", key)
        obj, fields = records(raw)
        ref = obj.get("id")
        require(identity(parts) == key and ref not in folders and len(proofs) == 1
                and proofs[0]["externalId"] == ref, "project.identity", key)
        folders[ref] = parts[:-1]
        docs[key] = obj, fields
    return docs, folders


def _resolve_ref(ref, folders, state):
    require(isinstance(ref, dict) and isinstance(ref.get("owner"), str) and ref["owner"] in folders
            and isinstance(ref.get("file"), str), "correspondence.reference", "missing source owner")
    parts = ref["file"].replace("\\", "/").split("/")
    require(all(x and x not in (".", "..") and ":" not in x for x in parts),
            "correspondence.reference", "invalid document path")
    path = [*folders[ref["owner"]], *parts]
    key = identity(path)
    b = state["bindings"].get(key)
    require(b and b.get("inboxPath") == path and b.get("snapshot"), "correspondence.absent", key)
    require(ref.get("sha256") == b["sha256"], "source.stale", key)
    require(isinstance(ref.get("location"), str) and isinstance(ref.get("excerpt"), str)
            and 0 < len(ref["excerpt"]) <= 4096, "correspondence.locator", key)
    return key


def _members(w, state, doc, wanted):
    """Read only facts in this snapshot. Join by normalized occurrence, never by reference designator."""
    members, owners, targets, belongs = {}, defaultdict(list), defaultdict(list), defaultdict(list)
    for i, row in enumerate(w.source_rows(state["sources"][doc])):
        line = row["text"]
        if not any(token in line for token in ('"kind":"Board"', '"kind":"NativeDesignMember"',
                '"kind":"Component"', '"predicate":"nativeMemberParent"',
                '"predicate":"componentBelongsToDesignMember"')):
            continue
        obj = json.loads(line)
        kind = obj.get("kind")
        if kind in ("Board", "NativeDesignMember"):
            require(obj["id"] not in members, "view.duplicate", i)
            members[obj["id"]] = obj
        elif kind == "Component":
            for source in obj.get("designatorSources", []):
                n = source.get("normalizedLineStart")
                if n in wanted and n == source.get("normalizedLineEnd"):
                    targets[n].append((obj, source, i))
        elif obj.get("predicate") in ("nativeMemberParent", "componentBelongsToDesignMember"):
            require(obj["documentId"] == doc and obj["sha256"] == state["bindings"][doc]["sha256"]
                    and obj["validationStatus"] == "verified", "view.unverified", i)
            table = owners if obj["predicate"] == "nativeMemberParent" else belongs
            table[obj["subjectRef"]].append(obj["objectRef"])

    def chain(node):
        result = []
        while node in members and node not in result:
            result.append(node)
            if members[node]["kind"] == "Board":
                return result
            if len(owners[node]) != 1:
                break
            node = owners[node][0]
        return []

    pcbs = defaultdict(list)
    for node, member in members.items():
        if member["nativeKind"] == "PCB":
            route = chain(node)
            if route:
                pcbs[route[-1]].append(dict(member=node, name=member.get("title") or member["nativeKey"][-1],
                                              line=member["source"].get("recordLine")))
    for line, candidates in targets.items():
        if len(candidates) != 1:
            continue
        obj, src, i = candidates[0]
        member = obj["nativeMemberRef"]
        fields = src["rawFields"]
        if (belongs[obj["id"]] != [member] or member not in members
                or not isinstance(fields, dict) or fields.get("key") != "Designator"
                or fields.get("value") != obj.get("designator")):
            continue
        route = chain(member)
        yield line, dict(id=obj["id"], ref=obj.get("designator"), index=i,
                         member=member, kind=members[member]["nativeKind"], rawLine=src["recordLine"],
                         archive=src["archiveMember"], componentLine=obj["source"].get("recordLine"),
                         chain=[dict(id=v, name=members[v].get("title"), kind=members[v]["nativeKind"])
                                for v in route], layouts=pcbs[route[-1]] if route else [])


def _lines(raw, wanted):
    legacy = str(Path(__file__).resolve().parents[2] / "智能体")
    if legacy not in sys.path:
        sys.path.insert(0, legacy)
    from easyeda import design_lines
    require(wanted and max(wanted) <= 500000, "correspondence.locator", "out of range")
    return {i: line for i, line in enumerate(islice(design_lines(raw), max(wanted)), 1) if i in wanted}


def inspect(w, base, target, *, library=None, key=None, offset=0, limit=24):
    require(w.roots is None and not w.frozen, "access.native", "whole workspace required")
    rev, state = w.read()
    require(type(base) is int and rev == base, "edit.conflict", rev)
    require(type(offset) is int and offset >= 0 and type(limit) is int and 1 <= limit <= 48, "page.invalid", offset)
    groups = defaultdict(list)
    data = _collect(w, state, base, target, library, key, offset, limit,
                    _metadata(w, state), set(), groups)
    _locate(w, state, groups, library, key)
    _head(w, base)
    return data


def _collect(w, state, base, target, library, key, offset, limit, metadata, checked, groups):
    """One exact project binding. Group only file reads, never port or component identities."""
    docs, folders = metadata
    item = state["items"].get(target) if isinstance(target, str) else None
    require(item and item["kind"] in ("port", "part"), "correspondence.target", base)
    links = [(d, l) for d, b in state["bindings"].items() for l in b["links"]
             if l.get("origin") == "project" and l["id"] == target and l["field"][-1] == "id"]
    require(len(links) == 1, "correspondence.binding", target)
    doc, link = links[0]
    require(link["subject"] == subject_stamp(state["items"], target), "correspondence.stale", target)
    require(doc in docs, "correspondence.binding", target)
    obj, fields = docs[doc]
    require(all(link.get(k) == v for k, v in fields.get(tuple(link["field"]), {"column": -1}).items()),
            "correspondence.stale", target)
    if library is not None and doc not in checked:
        require(library.workspace(key).path == w.path, "library.unknown", "scope")
        owner = state["bindings"][doc]
        require(digest(_read(library, key, owner["inboxPath"], 24*1024**2)) == owner["sha256"],
                "source.stale", doc)
        checked.add(doc)
    if item["kind"] == "port":
        record = obj["ports"][link["field"][1]]
        refs = record.get("sources") or []
    else:
        record = obj
        refs = obj.get("literature") or []
    require(record.get("id") == link["externalId"] and isinstance(refs, list), "correspondence.binding", doc)
    result = []
    for i, ref in enumerate(refs[offset:offset+limit], offset):
        row = dict(index=i, status="unknown", terminalMapping="unknown")
        result.append(row)
        try:
            source = _resolve_ref(ref, folders, state)
            b = state["bindings"][source]
            row.update(doc=source, sha=b["sha256"], name="/".join(b["inboxPath"]), location=ref["location"],
                       excerpt=ref["excerpt"][:360], status="snapshot_match")
            if b["ext"] not in (".epro", ".epro2"):
                continue
            location = re.fullmatch(r"第([1-9]\d{0,5})-([1-9]\d{0,5})行", ref["location"])
            require(location and location[1] == location[2], "correspondence.locator", source)
            row["normalizedLine"] = int(location[1])
            groups[source].append((row, ref["excerpt"]))
        except Problem as error:
            row.update(status="unresolved", error=error.code)

    return dict(revision=base, target=target, externalId=record["id"], source=doc, rows=result,
                total=len(refs), next=offset+limit if offset+limit < len(refs) else None,
                physicalApplicability="unknown", terminalMapping="unknown", direction="unknown")


class CitationIndex:
    """One session's last decoded citations. Source bytes and bindings are always rechecked."""
    def __init__(self):
        self._cached = None

    def read(self, w, state, doc, sha, raw, wanted):
        from copy import deepcopy
        descriptor = state["sources"][doc]
        pin = (w.path, doc, sha, digest(packed(descriptor).encode()))
        cached = self._cached
        if cached and cached[0] == pin and wanted <= cached[1]:
            w.verify_source_blocks(descriptor)
            return cached[2], deepcopy(cached[3])
        lines = _lines(raw, wanted)
        matches = dict(_members(w, state, doc, wanted))
        if len(wanted) <= 96 and sum(map(len, lines.values())) <= 512_000:
            self._cached = pin, frozenset(wanted), lines, deepcopy(matches)
        return lines, matches


def _locate(w, state, groups, library, key, index=None):
    for source, group in groups.items():
        wanted = {row["normalizedLine"] for row, _ in group}
        b = state["bindings"][source]
        try:
            lines = {}
            if library is not None:
                raw = _read(library, key, b["inboxPath"], 40*1024**2)
                require(digest(raw) == b["sha256"], "source.stale", source)
                if index is not None:
                    lines, matches = index.read(w, state, source, b["sha256"], raw, wanted)
                else:
                    lines = _lines(raw, wanted)
            if library is None or index is None:
                matches = dict(_members(w, state, source, wanted))
            for row, quote in group:
                n = row["normalizedLine"]
                if library is not None:
                    if lines.get(n, "").count(quote) != 1:
                        row.update(status="unresolved", error="correspondence.quote")
                        continue
                    row["status"] = "located"
                component = matches.get(n)
                if component and ('"key":"Designator","value":'+json.dumps(component["ref"], ensure_ascii=False)) in quote:
                    row["component"] = component
                    if library is not None and component["kind"] == "PCB" and component["chain"]:
                        row["target"] = dict(id=component["id"],
                                             design=dict(doc=source, sha=b["sha256"], member=component["member"]))
        except (Problem, OSError, ValueError, KeyError) as error:
            for row, _ in group:
                row.update(status="unresolved", error=getattr(error, "code", "correspondence.read"))


def inspect_ports(w, base, targets, *, library=None, key=None, _index=None):
    """Read a bounded set of formal port citations against one revision and source set.

    This operation finds occurrences, not terminal assignments. The stdio service only
    reads its authorised snapshot. Original bytes may be checked by the local host.
    """
    require(w.roots is None and not w.frozen, "access.native", "whole workspace required")
    require(isinstance(targets, list) and 1 <= len(targets) <= 64 and
            all(isinstance(uid, str) for uid in targets) and len(set(targets)) == len(targets),
            "correspondence.targets", "expected 1 to 64 distinct ports")
    rev, state = w.read()
    require(type(base) is int and rev == base, "edit.conflict", rev)
    require(all(state["items"].get(uid, {}).get("kind") == "port" for uid in targets),
            "correspondence.target", base)
    if library is not None:
        require(library.workspace(key).path == w.path, "library.unknown", "scope")
    metadata, checked, groups = _metadata(w, state), set(), defaultdict(list)
    records = []
    for uid in targets:
        try:
            info = _collect(w, state, base, uid, library, key, 0, 48, metadata, checked, groups)
        except Problem as error:
            if error.code not in ("correspondence.binding", "correspondence.stale", "source.stale"):
                raise
            info = dict(target=uid, error=error.code, rows=[], next=None, total=None)
        records.append(info)
    _locate(w, state, groups, library, key, _index)
    results = []
    for info in records:
        uid, rows = info["target"], info["rows"]
        seen, occurrences, errors = set(), [], []
        for row in rows:
            if row.get("error"):
                errors.append(dict(index=row["index"], error=row["error"]))
            c = row.get("component")
            if not c or row["status"] not in ("located", "snapshot_match"):
                continue
            # A repeated citation is not a second occurrence. Different members
            # or snapshots are distinct, even if the component UUID is reused.
            ident = row["doc"], row["sha"], c["member"], c["id"]
            if ident in seen:
                continue
            seen.add(ident)
            occurrences.append(dict(doc=row["doc"], sha=row["sha"], index=row["index"],
                component=c["id"], member=c["member"], kind=c["kind"], ref=c["ref"],
                normalizedLine=row["normalizedLine"], rawLine=c["rawLine"],
                sourceIndex=c["index"], checked=row["status"] == "located",
                navigable=bool(row.get("target"))))
        layouts = sum(o["navigable"] for o in occurrences)
        missing = info.get("error")
        if missing:
            status = "unverified"
        elif info["next"] is not None:
            status = "partial"
        elif library is None:
            status = "snapshot_only"
        elif layouts > 1:
            status = "multiple_components"
        elif errors:
            status = "partial"
        elif layouts == 1:
            status = "one_component"
        elif occurrences:
            status = "mention_only"
        else:
            status = "no_component"
        results.append(dict(port=uid, owner=state["items"][uid]["owner"], status=status,
             total=info["total"], inspected=len(rows), next=info["next"], error=missing,
             errors=errors, occurrences=occurrences, layoutCount=layouts,
             terminalMapping="unknown", physicalApplicability="unknown", direction="unknown"))
    _head(w, base)
    return dict(revision=base, ports=results, originals=library is not None,
                locatedComponents=sum(x["layoutCount"] for x in results),
                unresolvedPorts=sum(x["status"] in ("unverified", "partial") for x in results))
