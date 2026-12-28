"""Native draft incidence view. The compiled graph supplies identity, ownership and both ends."""
from collections import Counter, defaultdict

from .board_view import _head
from .kernel import packed, require
from .layout import _prepare, bind


def catalog(state):
    """Hints only. The view must revalidate the entire generated scope before rendering."""
    views = []
    for doc, b in state["bindings"].items():
        for link in b["links"]:
            if link.get("origin") == "layout" and link.get("role") == "NativeDesignMember":
                item = state["items"].get(link["id"])
                if b.get("snapshot") and item and item["kind"] == "part":
                    views.append(dict(doc=doc, sha=b["sha256"], member=link["record"],
                                      file=item["file"], model=item["id"],
                                      **({"netScope":link["netScope"]} if "netScope" in link else {})))
    return views


def _check(w, state, doc, sha, member):
    current = state["bindings"].get(doc)
    require(current and current["sha256"] == sha and current.get("snapshot"), "source.stale", doc)
    matches = [v for v in catalog(state) if v["doc"] == doc and v["member"] == member]
    require(len(matches) == 1, "model_board.binding", member)
    ref, = matches
    file = ref["file"]
    units = {k: e for k, e in state["items"].items() if e.get("file") == file}
    claims = defaultdict(list)
    schedules = set()
    for source, b in state["bindings"].items():
        for link in b["links"]:
            if link["id"] not in units or link.get("origin") not in ("layout", "layout_schedule"):
                continue
            claims[source].append(link)
            if link["origin"] == "layout_schedule":
                require(link["designSource"] == doc and link["designHash"] == sha, "layout.schedule_stale", file)
                schedules.add((source, b["sha256"]))
    require(len(schedules) <= 1, "layout.schedule_stale", file)
    # Reproduce the expected file and citations in memory from the pinned sources alone.
    # Bind against the actual model, never regenerate or replace its elements.
    inputs = dict(bindings=state["bindings"], sources=state["sources"], items={}, native={})
    scope = ref.get("netScope")
    if "netScope" in ref:
        from .net_scope import BASIS, selection
        require(type(scope) is dict and scope.get("basis") == BASIS and not schedules,
                "model_board.evidence", file)
        selection(scope.get("networks"))
    _, info, anchors = _prepare(w, inputs, doc, sha, member, *next(iter(schedules), (None, None)),
                                net_ids=scope["networks"] if scope else None)
    require(info.get("netScope") == scope, "model_board.evidence", file)
    require(info["file"] == file and file in state["native"], "layout.stale", file)
    bindings = {d: dict(b, links=[]) for d, b in state["bindings"].items()}
    bind(dict(state, bindings=bindings), (info, anchors))
    for source, b in bindings.items():
        require(Counter(map(packed, b["links"])) == Counter(map(packed, claims[source])),
                "model_board.evidence", file)
    return ref, units, bindings, info


def project(w, state, doc, sha, member):
    require(w.roots is None and not w.frozen, "access.native", "whole workspace required")
    ref, items, bindings, info = _check(w, state, doc, sha, member)
    roles, facts, schedule = {}, {}, {}
    for link in bindings[doc]["links"]:
        key = link["id"]
        if "entity" in link["locator"] and items[key]["kind"] == "part":
            require(key not in roles, "model_board.identity", key)
            roles[key] = link
        if link["role"] == "padOnNet":
            require(key not in facts, "model_board.identity", key)
            facts[key] = link
    for b in bindings.values():
        for link in b["links"]:
            if link.get("origin") == "layout_schedule" and items[link["id"]]["kind"] == "part":
                schedule[link["id"]] = link["fields"]["model"]
    wanted = {l["index"] for l in roles.values() if l["role"] == "Component"}
    labels = {i: row.get("display", {}) for i, row in enumerate(w.source_rows(state["sources"][doc]))
              if i in wanted}

    board = ref["model"]
    parts, pads, nets = {}, {}, {}
    for key, link in roles.items():
        role, parent = link["role"], items[key]["owner"]
        if role not in ("Component", "Pad", "Net"):
            continue
        standalone = role=="Pad" and parent==board and link["locator"]["nativeKey"][1]==""
        require(standalone or (role == "Pad" and roles.get(parent, {}).get("role") == "Component") or
                (role != "Pad" and parent == board), "model_board.owner", key)
        row = dict(id=key, record=link["record"], line=link["locator"].get("line"), label=link["label"])
        if role == "Component":
            parts[key] = dict(row, display=labels[link["index"]], scheduleModel=schedule.get(key))
        elif role == "Net":
            nets[key] = row
        else:
            pads[key] = dict(row, part=None if standalone else parent)

    contacts = {}
    for key, item in items.items():
        if item["kind"] == "port" and item["owner"] in pads:
            require(item["owner"] not in contacts, "model_board.identity", key)
            contacts[item["owner"]] = key
    require(contacts.keys() == pads.keys(), "model_board.identity", board)
    for key, pad in pads.items():
        pad["contact"] = contacts[key]

    connections = []
    seen = set()
    for key, item in items.items():
        if item["kind"] != "connection":
            continue
        left, right = items.get(item["left"]), items.get(item["right"])
        require(key in facts and item["owner"] == board and left and right
                and left["kind"] == right["kind"] == "port" and left["owner"] in pads
                and right["owner"] in nets and left["owner"] not in seen, "model_board.endpoints", key)
        pad, net = left["owner"], right["owner"]
        seen.add(pad)
        connections.append(dict(id=key, part=pads[pad]["part"], pad=pad, net=net, left=left["id"],
                                right=right["id"], fact=facts[key]["record"], index=facts[key]["index"]))
    require((len(parts), len(pads), len(nets), len(connections)) ==
            (info["components"], info["pads"], info["nets"], info["connections"]),
            "model_board.incomplete", board)
    return dict(**ref, components=list(parts.values()), pads=list(pads.values()), nets=list(nets.values()),
                connections=connections, unassigned=[k for k in pads if k not in seen],
                origin="native_model", scope="internal_design_only", physicalApplicability="unknown",
                modelHash=info["fileHash"], readOnly=True)


def view(w, base, doc, sha, member):
    rev, state = w.read()
    require(type(base) is int and rev == base, "edit.conflict", rev)
    require(all(isinstance(k, str) and k for k in (doc, sha, member)), "model_board.binding", base)
    result = project(w, state, doc, sha, member)
    _head(w, base)
    return dict(result, revision=rev)


def trace(w, base, key, offset=0, limit=16):
    """Exact model identity only. The returned rows are design membership, not signal flow."""
    require(type(offset) is int and offset >= 0 and type(limit) is int and 1 <= limit <= 32,
            "page.invalid", offset)
    rev, state = w.read()
    require(type(base) is int and rev == base, "edit.conflict", rev)
    require(w.roots is None and not w.frozen, "access.native", "whole workspace required")
    item = state["items"].get(key) if isinstance(key, str) else None
    matches = [s for s in catalog(state) if item and item["file"] == s["file"]]
    require(len(matches) == 1, "model_board.binding", key)
    ref, = matches
    result = project(w, state, ref["doc"], ref["sha"], ref["member"])
    pads = {p["id"]: p for p in result["pads"]}
    parts = {p["id"]: p for p in result["components"]}
    nets = {n["id"]: n for n in result["nets"]}
    whole = key == result["model"]
    rows = [c for c in result["connections"] if whole or any(
        c[k] == key for k in ("id", "part", "pad", "net", "left", "right"))]
    missing = [p for p in result["unassigned"] if whole or key in (p, pads[p]["part"], pads[p]["contact"])]
    require(rows or missing or whole or key in parts or key in nets, "model_board.binding", key)
    entries = []
    for c in (rows + [dict(id=None, part=pads[p]["part"], pad=p, net=None) for p in missing])[offset:offset+limit]:
        entries.append(dict(connection=c if c["id"] else None, part=parts.get(c["part"]),
                            pad=pads[c["pad"]], net=nets.get(c["net"])))
    _head(w, base)
    return dict(revision=base, design=ref, rows=entries, connected=len(rows), unassigned=len(missing),
                next=offset+limit if offset+limit < len(rows)+len(missing) else None,
                scope=result["scope"], physicalApplicability="unknown", direction="unknown")
