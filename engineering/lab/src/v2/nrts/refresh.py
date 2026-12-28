"""Host-only replacement of approved snapshots, with explicit dependency and review receipts."""
import secrets
from . import intake
from .kernel import digest, packed, require, refs


def read(lib, key, state, doc, *, current=True):
    require(isinstance(doc, str) and doc in state["bindings"], "library.source", "expected snapshot")
    binding = state["bindings"][doc]
    require(binding.get("snapshot"), "library.source", "snapshot only")
    file = intake.source(lib, key, state, doc)
    ext = file.suffix.lower()
    require(binding["ext"] == ext, "source.format_changed", doc)
    cap = (40 if ext in (".epro", ".epro2") else 24)*1024**2
    require(file.stat().st_size <= cap, "source.size", doc)
    if binding.get("inboxPath"):
        data = intake._read(lib, key, binding["inboxPath"], cap)
    else:
        with file.open("rb") as stream:
            data = stream.read(cap+1)
    require(len(data) <= cap, "source.size", doc)
    sha = digest(data)
    require(not current or binding["sha256"] == sha, "source.stale", doc)
    return sha, data


def impact(state, subjects):
    # Only explicit references or containment yield a model dependency. Preserve the witness.
    from collections import defaultdict, deque
    items = state["items"]
    reverse = defaultdict(set)
    for uid, item in items.items():
        for other in refs(item):
            reverse[other].add(uid)
    visited = {uid: None for uid in sorted(set(subjects)) if uid in items}
    pending = deque(visited)
    while pending:
        parent = pending.popleft()
        for child in sorted(reverse[parent]):
            if child not in visited:
                visited[child] = parent
                pending.append(child)
    return visited


def affected(state, doc):
    binding = state["bindings"][doc]
    direct = {link["id"] for link in binding["links"]}
    direct.update(l["id"] for b in state["bindings"].values() for l in b["links"]
                  if l.get("origin")=="schedule" and doc in l["depends"])
    for b in state["bindings"].values():
        direct.update(l["id"] for l in b["links"] if l.get("origin") == "layout_schedule"
                      and l.get("designSource") == doc)
    # Include earlier unresolved targets if a second correction replaces an intermediate snapshot.
    direct.update(uid for i in state["issues"].values() if i["source"] == doc
                  and i["kind"] in ("source.changed", "source.subject_changed") for uid in i["targets"])
    return impact(state, direct)


def page(state, paths, offset=0, limit=24):
    require(type(offset) is int and offset >= 0 and type(limit) is int and 1 <= limit <= 40,
            "page.invalid", offset)
    direct = sum(v is None for v in paths.values())
    items = state["items"]
    return dict(direct=direct, dependent=len(paths)-direct, total=len(paths),
                files=sorted({items[k]["file"] for k in paths if "file" in items[k]}),
                next=offset+limit if offset+limit<len(paths) else None,
                rows=[dict(id=k, path=items[k].get("path",items[k]["name"]), via=paths[k],
                           viaPath=items[paths[k]].get("path") if paths[k] else None)
                      for k in list(paths)[offset:offset+limit]])


def pending(state):
    seeds = {uid for i in state["issues"].values() if i["kind"] in ("source.changed","source.subject_changed")
             for uid in i["targets"]}
    return impact(state, seeds) if seeds else {}


def refresh(lib, key, w, job, preview):
    from .sources import prepare_import
    base, state = w.read()
    require(type(job["base"]) is int and base == job["base"], "edit.conflict", base)
    doc = job["doc"]
    sha, data = read(lib, key, state, doc, current=False)
    b = state["bindings"][doc]
    previous = b["sha256"]
    require(sha != previous, "library.unchanged", doc)
    require(not any(v.get("sha256") == sha for v in state["bindings"].values()), "library.duplicate_source", doc)
    require(preview or sha == job["sha"], "source.stale", doc)
    ext = b["ext"]
    change, blocks, desc, count = prepare_import(base, doc, data, ext, ext in (".epro",".epro2"), True)
    paths = affected(state, doc)
    from .register_delta import preview as register_changes
    comparison = register_changes(w,state,doc,desc,blocks)
    from . import mating_change
    design=mating_change.preview(lib,key,w,state,doc,sha)
    mapping=design["summary"] if design else None
    review = digest(packed([base, doc, previous, sha, desc, paths, count, comparison, mapping]).encode())
    require(preview or job.get("review") == review, "source.stale", doc)

    def replace(target, before, current):
        require(read(lib, key, state, doc, current=False)[0] == sha, "source.stale", doc)
        mating_change.guard(lib,key,state,design)
        info = change(target, before, current)
        info["invalidated"] = sum(i["source"] == doc and i["kind"] == "source.changed"
                                  and i["detail"].get("previous") == previous for i in target["issues"].values())
        return info

    result = w.transact(base, "Replace approved snapshot " + doc, replace, blocks=blocks, preview=preview)
    return dict(sha=sha, previous=previous, review=review, impact=page(state, paths), records=desc["count"],
                **({"registerDelta":comparison} if comparison else {}),
                **({"matingImpact":mapping} if mapping else {}),
                invalidated=result["invalidated"], issues=result["issues"], revision=result["revision"],
                saved=result["saved"], parsedIssues=count)


def reconcile(lib, key, w, job, preview):
    from .operating import reconcile as pair
    base, state = w.read()
    require(type(job["base"]) is int and base == job["base"], "edit.conflict", base)
    source, schedule = job["doc"], job["schedule"]
    manual = read(lib, key, state, source)[0]
    table = read(lib, key, state, schedule)[0]
    sha = digest(packed([source, manual, schedule, table]).encode())
    require(preview or job["sha"] == sha, "source.stale", schedule)
    result = pair(w, base, source, manual, schedule, table, preview=preview, review_token=job.get("review"),
                  token=None if preview else secrets.token_hex(24))
    op = dict(result["operating"])
    review = op.pop("review_token")
    if preview:
        require(read(lib, key, state, source)[0] == manual and read(lib,key,state,schedule)[0] == table,
                "source.stale", schedule)
    return dict(sha=sha, review=review, operating=op, revision=result["revision"], saved=result["saved"],
                verification=result.get("checks", {}).get("verification"), diff=result.get("diff"),
                eligible=op["eligible"], issues=result.get("issues", len(state["issues"])))
