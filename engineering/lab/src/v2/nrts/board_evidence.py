"""Resolve the same pinned design selection for workbench and investigation hosts."""
import json

from .board_view import _head
from .kernel import require
from .sources import layout_record

KINDS = {"Component", "Net"}


def _access(w, state, design):
    require(w.roots is None and not w.frozen, "access.native", "whole workspace required")
    require(isinstance(design, dict) and set(design) == {"doc", "sha", "member"}
            and all(isinstance(s, str) and 0 < len(s) <= 256 for s in design.values()),
            "view.design", "expected document, snapshot and member")
    doc = design["doc"]
    binding = state["bindings"].get(doc)
    require(binding and binding.get("snapshot") and binding["sha256"] == design["sha"]
            and binding["ext"] in (".epro", ".epro2"), "source.stale", doc)
    return binding


def _binding(w, state, doc, entity):
    """Only a generated part with a single matching native record may be navigated."""
    links = [link for link in state["bindings"][doc]["links"]
             if link.get("origin") == "layout" and link.get("record") == entity["id"]
             and link.get("role") == entity["kind"] and link["locator"].get("entity") == entity["id"]
             and state["items"].get(link["id"], {}).get("kind") == "part"]
    if not links:
        return None
    require(len(links) == 1, "view.ambiguous_binding", entity["id"])
    key = links[0]["id"]
    require(layout_record(w, state, doc, key) == entity, "layout.missing_evidence", key)
    return dict(id=key, path=state["items"][key]["path"])


def resolve(w, state, design, key, *, detail=False):
    """Never take the component name, selected line or kind from the browser."""
    _access(w, state, design)
    require(isinstance(key, str) and 0 < len(key) <= 256, "view.entity", "identifier required")
    member, doc = design["member"], design["doc"]
    board = entity = None
    facts, total = [], 0
    for index, row in enumerate(w.source_rows(state["sources"][doc])):
        text = row["text"]
        if key not in text and (board or member not in text):
            continue
        data = json.loads(text)
        if data.get("id") == member:
            require(not board and data.get("kind") == "NativeDesignMember" and data.get("nativeKind") == "PCB",
                    "view.member", member)
            board = data
        if data.get("id") == key:
            require(not entity and data.get("nativeMemberRef") == member and data.get("kind") in KINDS
                    and row["locator"].get("entity") == key
                    and row["locator"].get("nativeKey") == data["nativeKey"]
                    and row["locator"].get("line") == data["source"].get("recordLine")
                    and row["locator"].get("member") == data["source"]["archiveMember"],
                    "view.scope", key)
            entity, location, position, label = data, row["locator"], index, row.get("display", {})
        if detail and "factId" in data and key in (data["subjectRef"], data["objectRef"]):
            require(data["documentId"] == doc and data["sha256"] == design["sha"]
                    and data["validationStatus"] == "verified" and data.get("nativeMemberRef") == member,
                    "view.unverified", index)
            total += 1
            if len(facts) < 12:
                facts.append(dict(index=index, id=data["factId"], predicate=data["predicate"],
                                  subject=data["subjectRef"], object=data["objectRef"]))
        if not detail and board and entity:
            break
    require(board and entity, "view.entity", key)
    name = entity.get("designator") or entity.get("name") or "未命名"
    path = (board.get("title") or member) + " / " + name
    target = dict(id=key, type=entity["kind"], path=path, file=doc, design=design,
                  line=location.get("line"), index=position)
    if not detail:
        return target
    return dict(target=target, record=entity, locator=location, display=label,
                model=_binding(w, state, doc, entity), facts=facts, total=total, truncated=total > len(facts),
                physicalApplicability="unknown", readOnly=True)


def inspect(w, base, design, key):
    rev, state = w.read()
    require(type(base) is int and rev == base, "edit.conflict", rev)
    result = resolve(w, state, design, key, detail=True)
    _head(w, base)
    return dict(result, revision=base)


def _connections(board, key, offset, limit):
    """Visit exact part -> net or net -> part records, retaining every terminal."""
    devices = {c["id"]: c for c in board["components"]}
    rows = []
    excluded = next((n for n in board["excluded"] if n["id"] == key), None)
    for net in board["nets"]:
        for terminal in net["ends"]:
            if key != net["id"] and key != terminal["part"]:
                continue
            part = devices[terminal["part"]]
            rows.append(dict(net=net["id"], name=net["name"], netLine=net["line"],
                             ref=part["ref"], partLine=part["line"], **terminal))
    end = offset + limit
    return dict(scope="same_board_verified_multi_device_including_connectors", total=len(rows),
                offset=offset, next=end if end < len(rows) else None, rows=rows[offset:end],
                excludedReason=excluded["reason"] if excluded else None,
                unresolved=len(excluded.get("issues", [])) if excluded else 0,
                direction="unknown", assembly="unknown")


def investigate(w, base, design, key, offset=0, limit=16):
    from .board_view import view
    require(type(offset) is int and offset >= 0 and type(limit) is int and 1 <= limit <= 32,
            "page.invalid", limit)
    trace = inspect(w, base, design, key)
    board = view(w, base, **design)
    trace["connections"] = _connections(board, key, offset, limit)
    return trace


def locate(w, base, key):
    require(w.roots is None and not w.frozen, "access.native", "whole workspace required")
    rev, state = w.read()
    require(type(base) is int and base == rev, "edit.conflict", rev)
    docs = [doc for doc, b in state["bindings"].items() if b.get("snapshot") and any(
        t.get("id") == key and t.get("origin") == "layout" and t.get("role") in KINDS
        and "entity" in t["locator"] for t in b["links"])]
    require(len(docs) == 1, "source.no_native_binding", key)
    doc = docs[0]
    record = layout_record(w, state, doc, key)
    design = dict(doc=doc, sha=state["bindings"][doc]["sha256"], member=record["nativeMemberRef"])
    target = resolve(w, state, design, record["id"])
    require(_binding(w, state, doc, record)["id"] == key, "layout.missing_evidence", key)
    _head(w, base)
    return dict(revision=base, target=target)


def common(board, left, right):
    """The net's verified identity is the join key. Keep each pad, including duplicate pin labels."""
    parts={p["id"]:p for p in board["components"]}
    require(left in parts and right in parts and left!=right,"view.pair","distinct components in one design")
    shared=[]
    for net in board["nets"]:
        a=[e for e in net["ends"] if e["part"]==left]
        b=[e for e in net["ends"] if e["part"]==right]
        if a and b:
            shared.append(dict(id=net["id"],name=net["name"],line=net["line"],left=a,right=b,total=len(net["ends"])))
    return sorted(shared,key=lambda n:(n["total"],n["name"],n["id"]))
