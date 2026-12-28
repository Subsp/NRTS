"""Narrow a citation review only when two native interchange graphs prove independence."""
from collections import Counter, defaultdict
import json
import re

from .kernel import Problem, require


# The source check is intentionally stricter than native numeric equivalence.
# A renamed declaration, comment edit, unit change or new dependency is not
# evidence of an isolated literal change.
_TOKEN = re.compile(r"(?<![\w.])(?:[0-9]+(?:\.[0-9]+)?|true|false)(?![\w.])")
_LITERAL = {"LiteralInteger", "LiteralRational", "LiteralReal", "LiteralBoolean"}
_OWNERSHIP = {"ownedRelationship", "owningRelatedElement", "ownedRelatedElement", "owningRelationship"}


def literal_edits(old, new):
    if old.keys() != new.keys():
        return None
    edits = Counter()
    for file, prior in old.items():
        current = new[file]
        if prior == current:
            continue
        left, right = _TOKEN.split(prior), _TOKEN.split(current)
        if left != right:
            return None
        edits.update((a, b) for a, b in zip(_TOKEN.findall(prior), _TOKEN.findall(current)) if a != b)
    return edits or None


def _references(value):
    if isinstance(value, dict):
        if "@id" in value:
            yield value["@id"]
        for v in value.values():
            yield from _references(v)
    elif isinstance(value, list):
        for v in value:
            yield from _references(v)


def independent(old, new, edits, origins):
    """Return subjects outside all changed connected components of the compact model."""
    require(len(old) == len(new), "native.dependency_shape", "size")
    changed, actual = set(), Counter()
    for a, b in zip(old, new):
        if a == b:
            continue
        require(a["@type"] in _LITERAL and dict(a, value=b["value"]) == b,
                "native.dependency_shape", "non-literal")
        changed.add(b["@id"])
        actual[json.dumps(a["value"]), json.dumps(b["value"])] += 1
    require(changed and actual == edits, "native.dependency_shape", "source mismatch")

    # Topology is identical in both snapshots. Keep anonymous expressions,
    # constraints, relations, usages and type declarations in the same walk.
    # Only namespace containment of ordinary members can be cut. If a package
    # itself is referenced, retain its entire scope (including wildcard imports).
    types = {row["@id"]: row["@type"] for row in new}
    containers = {k for k, t in types.items() if t in ("Namespace", "Package")}
    graph = defaultdict(set)
    referenced = set()
    membership = []
    for row in new:
        k = row["@id"]
        for field, value in row.items():
            if not isinstance(value, (dict, list)):
                continue
            for target in _references(value):
                if target not in types:
                    continue  # external library, unchanged by the local edit
                if field not in _OWNERSHIP:
                    referenced.update(containers.intersection((k, target)))
                if k in containers and field == "ownedRelationship" and types[target] == "OwningMembership":
                    membership.append((k, target))
                    continue
                if target in containers and field == "owningRelatedElement" and types[k] == "OwningMembership":
                    continue  # inverse of the same membership
                graph[k].add(target)
                graph[target].add(k)
    for parent, member in membership:
        if parent in referenced:
            graph[parent].add(member)
            graph[member].add(parent)
    seen, pending = set(changed), list(changed)
    while pending:
        for key in graph[pending.pop()] - seen:
            seen.add(key)
            pending.append(key)
    seen.update(containers)
    return {uid for uid, key in origins.items() if key in types and key not in seen}


def narrow(folder, files, previous, rows, origins, run, materialize):
    """A failed proof must always fall back to the original file dependency gate."""
    old = previous["native"]
    neighbors = previous.get("nativeNeighbors")
    if (previous.get("nativeView") != 2 or not isinstance(neighbors, dict)
            or neighbors.keys() != old.keys() or len(rows) > 100_000):
        return set(), "file_dependencies"
    edits = literal_edits(old, files)
    if not edits:
        return set(), "source_change"
    try:
        # Reuse the disposable paths only after all current-model work has
        # finished. The toolkit includes the path in its native identifiers.
        materialize(folder, old)
        p = run(folder, old, "convert", "--to", "compact-json")
        require(not p.returncode and not p.stderr.strip(), "native.dependency_convert", p.returncode)
        before = json.loads(p.stdout)
        return independent(before, rows, edits, origins), "literal_dependencies"
    except (Problem, KeyError, ValueError, TypeError, OSError, RecursionError) as exc:
        return set(), getattr(exc, "code", "native.dependency_unavailable")
