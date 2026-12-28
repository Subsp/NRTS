"""Typed, same-package structural links for explicitly enabled native drafts."""
import re

from .kernel import Problem, digest, require
from .native import patch
from .store import changed, review_digest

NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,79}")
ACTOR = "workbench-wiring"
ADD = "Connect ports "


def declared_directions(items,definition):
    return {(e.get("direction") or "").lower() for e in items.values() if e.get("owner")==definition
            and e.get("metaclass") in ("ItemUsage","AttributeUsage","ReferenceUsage") and e.get("direction")}


def peer_roles(items,left,right,definition):
    """The workbench pairs complementary peers for explicitly directional payloads."""
    if declared_directions(items,definition) & {"in","out"}:
        require(items[left]["definition"]!=items[right]["definition"],"wire.role","same payload roles")


def plan(state, spec):
    """Pure validation for either a human choice or a read-only investigation suggestion."""
    require(isinstance(spec, dict) and set(spec) == {"left", "right", "name"}
            and all(isinstance(v, str) for v in spec.values()), "wire.request", "two ports and name")
    left, right, name = spec["left"], spec["right"], spec["name"]
    require(NAME.fullmatch(name), "wire.name", "expected an identifier")
    items = state["items"]
    sides, chain, types, directions = [], [], [], []
    for key in (left, right):
        port = items.get(key)
        require(port and port.get("metaclass") == "PortUsage" and not port.get("projectionOnly"),
                "wire.port", key)
        part = items.get(port["owner"])
        require(part and part["kind"] == "part" and part["file"] == port["file"]
                and NAME.fullmatch(part["name"]) and NAME.fullmatch(port["name"]), "wire.owner", key)
        package = items.get(part["owner"])
        require(package and package["metaclass"] == "Package" and package["owner"] is None
                and package["file"] == part["file"], "wire.scope", key)
        definition = items.get(port.get("definition"))
        require(definition and definition["metaclass"] in ("PortDefinition", "ConjugatedPortDefinition"),
                "wire.type", key)
        types.append(definition["owner"] if definition["metaclass"] == "ConjugatedPortDefinition"
                     else definition["id"])
        directions.append((port.get("direction") or "").lower())
        chain.append((package["id"], part["id"], key))
        sides.append(part["name"] + "." + port["name"])
    require(chain[0][0] == chain[1][0] and chain[0][1] != chain[1][1], "wire.scope", sides)
    require(types[0] == types[1] and types[0] in items, "wire.incompatible", sides)
    peer_roles(items,left,right,types[0])
    require(directions[0] != directions[1] or directions[0] not in ("in", "out"), "wire.direction", sides)
    for e in items.values():
        require(e["owner"] != package["id"] or e["name"] != name, "wire.collision", name)
        if e["kind"] == "connection" and e["metaclass"] in ("ConnectionUsage", "InterfaceUsage"):
            require({e["left"], e["right"]} != {left, right}, "wire.duplicate", e["path"])
    file = package["file"]
    units = [e["id"] for e in items.values() if e["file"] == file and e["owner"] is None
             and e["metaclass"] == "Package"]
    require(units == [package["id"]], "wire.scope", "expected one top-level package per file")
    require(file not in state.get("locked", []), "native.locked", file)
    require(not any(e["file"] == file and link.get("origin") in ("layout", "layout_schedule", "materials", "datasheet")
                    for b in state["bindings"].values() for link in b["links"]
                    if (e := items.get(link["id"]))), "wire.generated", file)
    text = state["native"][file]
    # Only an unambiguous final package close. Compilation must also prove the exact owner and both paths.
    close = re.search(r"(?m)^[ \t]*}[ \t]*(?:\r?\n[ \t]*)*\Z", text)
    require(close, "wire.syntax", "expected final standalone closing brace")
    line = "    connection " + name + " connect " + sides[0] + " to " + sides[1] + ";"
    updated = text[:close.start()] + line + ("\r\n" if "\r\n" in text else "\n") + text[close.start():]
    return dict(file=file, chain=chain, line=line, text=updated, type=items[types[0]]["path"])


def options(state, anchor, name, offset=0, limit=8):
    """Compare a bounded page of direct ports using the same planner as native preview."""
    require(isinstance(name, str) and NAME.fullmatch(name), "wire.name", "expected an identifier")
    require(type(offset) is int and offset >= 0 and type(limit) is int and 1 <= limit <= 16,
            "page.invalid", offset)
    items = state["items"]
    target = items.get(anchor) if isinstance(anchor, str) else None
    require(target and target.get("metaclass") == "PortUsage" and not target.get("projectionOnly"),
            "wire.port", "direct model port required")

    def summary(port):
        definition = items.get(port.get("definition"))
        return dict(id=port["id"], path=port["path"], direction=port.get("direction"),
                    declaredType=definition["path"] if definition else None)

    ports = sorted((p for p in items.values() if p.get("file") == target["file"] and
                    p["metaclass"] == "PortUsage" and p["id"] != anchor and not p.get("projectionOnly")),
                   key=lambda p: (p["path"], p["id"]))
    found = []
    for p in ports[offset:offset + limit]:
        try:
            plan(state, dict(left=anchor, right=p["id"], name=name))
            blocker = None
        except Problem as err:
            blocker = err.code
        found.append(dict(**summary(p), blocker=blocker))
    return dict(selected=summary(items[anchor]), name=name, ports=found,
                total=len(ports), next=offset+limit if offset+limit < len(ports) else None,
                scope="same_file_direct_ports", verification="not_compiled", physicalApplicability="unknown")


def _prove_singletons(rows, origins, chain):
    raw = {r["@id"]: r for r in rows}

    def children(r):
        return [raw[v["@id"]] for field in ("ownedRelationship", "ownedRelatedElement")
                for v in r.get(field, [])]

    for _, part, port in chain:
        for uid in (part, port):
            members = children(raw[origins[uid]])
            ranges = [m for rel in members if rel["@type"] == "OwningMembership"
                      for m in children(rel) if m["@type"] == "MultiplicityRange"]
            if ranges:
                bounds = [v for m in ranges for rel in children(m) for v in children(rel)]
                require(len(ranges) == len(bounds) == 1 and bounds[0]["@type"] == "LiteralInteger"
                        and bounds[0].get("value") == 1, "wire.multiple", uid)
            if uid == port:
                require(sum(m["@type"] in ("FeatureTyping", "ConjugatedPortTyping") for m in members) == 1,
                        "wire.type", uid)


def _proof(before, after, plan, spec):
    delta = changed(before, after)
    require(len(delta) == 1 and delta[0] not in before and delta[0] in after, "wire.delta", len(delta))
    edge = after[delta[0]]
    require(edge["metaclass"] == "ConnectionUsage" and edge["file"] == plan["file"]
            and edge["owner"] == plan["chain"][0][0] and edge["name"] == spec["name"]
            and edge.get("left") == spec["left"] and edge.get("right") == spec["right"]
            and edge.get("endPaths") == [list(side[1:]) for side in plan["chain"]],
            "wire.endpoints", spec["name"])
    return edge["id"]


def _inverse(w, base, current, edge):
    require(base > 0 and isinstance(edge, str), "wire.undo", base)
    with w.db() as db:
        row = db.execute("SELECT actor,reason FROM history WHERE rev=?", (base,)).fetchone()
    wire = current["items"].get(edge)
    require(row and row[0] == ACTOR and row[1].startswith(ADD) and wire and wire["kind"] == "connection",
            "wire.undo", base)
    _, previous = w.read(base-1)
    require(edge not in previous["items"] and changed(previous["items"], current["items"]) == [edge],
            "wire.undo", edge)
    spec = {f: wire[f] for f in ("name", "left", "right")}
    p = plan(previous, spec)
    require(current["native"] == {**previous["native"], p["file"]: p["text"]}
            and _proof(previous["items"], current["items"], p, spec) == edge, "wire.undo", edge)
    p["text"] = previous["native"][p["file"]]
    return p, spec, previous


def run(w, allowed, job, preview):
    from .investigations import browser
    require((preview or not w.read_only) and w.actor == ACTOR and w.roots is None and not w.frozen and allowed, "wire.disabled", "not enabled")
    base = job["base"]
    rev, current = w.read()
    require(type(base) is int and rev == base, "edit.conflict", rev)
    undo = job["kind"] == "undo_wire"
    origin = ""
    if undo:
        p, spec, previous = _inverse(w, base, current, job["edge"])
    else:
        if job["kind"] == "proposal":
            feed = browser(w, "conversation", {"channel": job["channel"]})
            q = next((q for q in feed["entries"] if q["task"] == job["task"] and q["base"] == base
                      and q["current"] and q["status"] == "answered"), None)
            require(q and q["reply"].get("connection"), "wire.proposal", "no current proposal")
            spec = q["reply"]["connection"]
            origin = " / investigation " + q["task"]
        else:
            spec = job["connection"]
        p = plan(current, spec)
    file = p["file"]
    require(file in allowed, "wire.file", file)
    edit = dict(file=file, sha256=digest(current["native"][file].encode()), text=p["text"])
    proof = {}

    def validate(folder, files, rows, items, origins):
        _prove_singletons(rows, origins, p["chain"])
        if undo:
            require(items == previous["items"] and files == previous["native"], "wire.undo", base)
            proof["edge"] = _proof(items, current["items"], p, spec)
        else:
            proof["edge"] = _proof(current["items"], items, p, spec)

    try:
        result = patch(w, base, [edit],
                       ("Undo connection " if undo else ADD) + spec["name"] + origin, preview=preview,
                       expected_review=None if preview else job["review"], inspect_graph=validate)
    except Problem as exc:
        if exc.code == "sysml.invalid":
            # The compiler emits temporary absolute paths. Limit feedback to stable local positions.
            locations = [{"line": f.get("line"), "column": f.get("col")} for f in exc.details
                         if isinstance(f, dict)]
            raise Problem(exc.code, {"file": file, "findings": locations}) from exc
        raise
    checks = result["checks"]
    if preview:
        require(not checks["verification"]["violated"], "constraint.violated", checks["verification"]["violated"])
        require(not checks["routeChanges"], "native.intent_mismatch", "protected flow")
        require(not checks["evidenceImpact"]["requiresReview"], "wire.evidence",
                checks["evidenceImpact"]["requiresReview"])
        require(not result["truncated"], "wire.diff", "diff too long")
    return dict(revision=result["revision"], saved=result["saved"], file=file, edge=proof["edge"],
                connection=spec, endpoints=[current["items"][spec[k]]["path"] for k in ("left", "right")],
                type=p["type"], undo=undo, diff=result["diff"], issues=result["issues"],
                verification=checks["verification"]["status"], review=review_digest(checks, result["issues"]),
                sha=checks["modelHash"], physicalApplicability="unknown")
