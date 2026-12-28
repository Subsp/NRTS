"""Read-only drill-down for two exact local design revisions, with bounded pages.

Compare compiler identities. An addition next to a removal is never inferred to
be a rename. A source comparison describes stored snapshots, not current bytes.
"""
from collections import Counter
from pathlib import PurePosixPath

from .kernel import digest, packed, require
from .store import changed

CLASSES = {"PartUsage": "parts", "PortUsage": "ports", "FlowUsage": "flows",
           "InterfaceUsage": "interfaces", "ConnectionUsage": "connections"}
LINKS = ("connections", "interfaces", "flows")
STRUCTURE = (*LINKS, "parts", "ports", "declarations")
CATEGORIES = (*STRUCTURE, "issues", "sources")
FILTERS = ("all", "links", "structure", *CATEGORIES)


def _side_kind(row):
    return CLASSES.get(row["metaclass"], "declarations")


def _entries(a, b):
    for key in changed(a["items"], b["items"]):
        before, after = a["items"].get(key), b["items"].get(key)
        family = _side_kind(after or before)
        yield family, key, before, after
    for key in changed(a["issues"], b["issues"]):
        yield "issues", key, a["issues"].get(key), b["issues"].get(key)
    for key in changed(a["bindings"], b["bindings"]):
        yield "sources", key, a["bindings"].get(key), b["bindings"].get(key)


def summary(left, right, a, b):
    counts = Counter(category for category, *_ in _entries(a, b))
    counts.update(links=sum(counts[k] for k in LINKS), structure=sum(counts[k] for k in STRUCTURE),
                  all=sum(counts.values()))
    return dict(counts={name: counts[name] for name in FILTERS},
                stamp=digest(packed([left, right, a, b]).encode()))


def _path(index, key):
    row = index.get(key)
    if not row or row.get("anonymous") or row.get("projectionOnly"):
        return None
    return row["path"]


def _item(index, row):
    if not row:
        return None
    # Preserve usage paths, including intermediate instances of a reusable type.
    # The two leaf declarations alone do not identify such a path.
    ends = []
    if row["metaclass"] in ("ConnectionUsage", "InterfaceUsage", "FlowUsage"):
        paths = row.get("endPaths") or []
        if len(paths) == 2 and not row.get("projectionOnly"):
            for path, side in zip(paths, ("left", "right"), strict=True):
                if not path or path[-1] != row.get(side) or any(not _path(index, k) for k in path):
                    break
                ends.append(dict(path=index[path[-1]]["path"], names=[index[k]["name"] for k in path]))
    return dict(kind=_side_kind(row), metaclass=row["metaclass"], path=_path(index, row["id"]),
                parent=_path(index, row.get("owner")), definition=_path(index, row.get("definition")),
                conjugated=row.get("conjugated"), direction=row.get("direction"),
                ends=ends if len(ends) == 2 else [])


def _source_name(lib, state, doc):
    row = state["bindings"].get(doc, {})
    path = row.get("inboxPath")
    name = path[-1] if path else lib.sources.get(doc)
    return PurePosixPath(str(name).replace("\\", "/")).name if name else None


def _describe(lib, category, key, state, row, other):
    if row is None:
        return None
    if category == "issues":
        targets = [p for k in row.get("targets", []) if (p := _path(state["items"], k))]
        return dict(kind=category, reason=row["kind"], source=_source_name(lib, state, row.get("source")),
                    targetCount=len(targets), firstTarget=next(iter(targets), None))
    if category == "sources":
        # Do not transmit quotes, file paths, notes, or the serialized records.
        refs = row["links"]
        opposite = Counter(packed(l) for l in (other or {}).get("links", []))
        unique = 0
        example = None
        for link in refs:
            signature = packed(link)
            if opposite[signature]:
                opposite[signature] -= 1
            else:
                unique += 1
                if example is None:
                    example = _path(state["items"], link["id"])
        return dict(kind=category, source=_source_name(lib, state, key), citations=len(refs),
                    unmatched=unique, firstTarget=example,
                    snapshotChanged=not other or other["sha256"] != row["sha256"])
    return _item(state["items"], row)


def inspect(lib, key, *, left, right, stamp, category, offset, limit):
    from .variants import _point
    require(type(category) is str and category in FILTERS and type(limit) is int and 1 <= limit <= 10
            and type(offset) is int and offset >= 0, "variant.page", "invalid change page")
    _, a = _point(lib, key, left)
    _, b = _point(lib, key, right)
    details = summary(left, right, a, b)
    require(type(stamp) is str and stamp == details["stamp"], "release.stale", "revision pair changed")
    total = details["counts"][category]
    require(offset == 0 or offset < total, "variant.page", "invalid offset")
    categories = {"all": CATEGORIES, "links": LINKS, "structure": STRUCTURE}.get(category, (category,))
    rows = []
    seen = 0
    for group, uid, before, after in _entries(a, b):
        if group not in categories:
            continue
        seen += 1
        if seen <= offset:
            continue
        rows.append(dict(category=group, change="added" if before is None else "removed" if after is None else "changed",
                         fields=changed(before, after) if before and after and group in STRUCTURE else [],
                         before=_describe(lib, group, uid, a, before, after),
                         after=_describe(lib, group, uid, b, after, before)))
        if len(rows) >= limit:
            break
    end = offset + len(rows)
    require(len(rows) == min(limit, total-offset), "release.stale", "inconsistent change page")
    return dict(category=category, offset=offset, total=total, next=end if end < total else None, rows=rows)
