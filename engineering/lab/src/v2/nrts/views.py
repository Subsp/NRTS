"""Read-only semantic facets over the current compiled model, not separately edited graphs."""
from collections import defaultdict
from .board_view import _head
from .kernel import require
from .native import check_state

PROFILE = {"NRTSViews::"+k.capitalize(): k for k in
           ("mechanical", "electrical", "energy", "data", "thermal", "fluid", "optical", "communication", "software")}
PHYSICAL = {"mechanical", "electrical", "thermal", "fluid", "optical"}
DIMENSIONS = {"机械": "mechanical", "电子": "electrical", "数据流": "data"}
FUNCTION = {"ActionUsage", "ActionDefinition", "PerformActionUsage", "AllocationUsage"}
REQUIREMENT = {"RequirementUsage", "RequirementDefinition", "AssertConstraintUsage",
               "SatisfyRequirementUsage", "VerificationCaseUsage", "VerificationCaseDefinition"}
BEHAVIOR = {"StateDefinition", "StateUsage", "TransitionUsage"}


def _typed(state, checks=None):
    items = state["items"]
    domains = {e["id"]: PROFILE[e["path"]] for e in items.values()
               if e.get("path") in PROFILE and e["kind"] == "port_def"}
    parents = defaultdict(set)
    if not domains:
        return {}

    def graph(folder, files, rows, index, origins):
        ids = {val: uid for uid, val in origins.items()}
        for row in rows:
            if row["@type"] == "Subclassification":
                source = ids.get(row["subclassifier"]["@id"])
                target = ids.get(row["superclassifier"]["@id"])
                if source and target and index[source]["kind"] == index[target]["kind"] == "port_def":
                    parents[source].add(target)

    validated = check_state(state, inspect_graph=graph)
    if checks is not None:
        checks.update(validated)
    values = defaultdict(set)
    for uid, item in items.items():
        if item["kind"] != "port":
            continue
        pending = [item.get("definition")]
        seen = set()
        while pending:
            key = pending.pop()
            if key not in items or key in seen:
                continue
            seen.add(key)
            if key in domains:
                values[uid].add(domains[key])
            if items[key]["metaclass"] == "ConjugatedPortDefinition":
                pending.append(items[key]["owner"])
            pending.extend(parents[key])
    return values


def view(w, base, *, checks=None):
    require(w.roots is None and not w.frozen, "access.native", "whole workspace required")
    rev, state = w.read()
    require(type(base) is int and base == rev, "edit.conflict", rev)
    return _compiled(w,rev,state,checks=checks)


def _compiled(w,rev,state,*,checks=None):
    """Project a host-compiled revision, including a private pre-commit model."""
    require("native" in state, "view.native", rev)
    items = state["items"]
    dimensions = defaultdict(set, _typed(state, checks))
    roles, used = {}, set()
    for doc, b in state["bindings"].items():
        for link in b["links"]:
            uid = link["id"]
            if uid not in items:
                continue
            used.add(doc)
            if link.get("origin") == "project" and items[uid]["kind"] in ("connection", "port"):
                dim = DIMENSIONS.get(link.get("dimension"))
                if dim:
                    dimensions[uid].add(dim)
            if link.get("origin")=="schedule" and link.get("domain") and items[uid]["kind"] in ("connection","port"):
                dimensions[uid].add(link["domain"].lower())
            if link.get("origin") == "layout":
                role = link.get("role")
                if role == "padOnNet" or (items[uid]["kind"] == "part" and role in
                                         ("Pad", "Component", "Net", "Board", "NativeDesignMember")):
                    roles[uid] = role
                    dimensions[uid].add("electrical")

    def part(key):
        while key and items[key]["kind"] not in ("part", "part_def"):
            key = items[key].get("owner")
        return key

    from .assembly import outdated
    stale = outdated(state,w)
    relation, omitted = [], []
    seen = set()

    def add(uid, a, b, role, facets):
        if not a or not b or (uid, a, b, role) in seen:
            return
        seen.add((uid, a, b, role))
        tags = set(facets)
        if tags & PHYSICAL:
            tags.add("physical")
        relation.append(dict(id=uid, left=a, right=b, role=role, facets=sorted(tags)))

    for uid, e in items.items():
        meta = e["metaclass"]
        owner = part(e.get("owner"))
        if e["kind"] == "part":
            add(uid, owner, uid, "contains", {"structure"})
        if meta in ("ConnectionUsage", "InterfaceUsage", "FlowUsage"):
            if e["kind"] != "connection" or uid in stale:
                omitted.append(uid)
                continue
            a, b = e["left"], e["right"]
            left, right = part(a), part(b)
            tags = dimensions[uid] | (dimensions[a] & dimensions[b])
            if meta == "InterfaceUsage":
                tags.add("interface")
            if meta == "FlowUsage":
                tags.add("flow")
            else:
                tags.add("structure")
            role = "membership" if roles.get(uid) == "padOnNet" else {
                "ConnectionUsage": "connection", "FlowUsage": "flow", "InterfaceUsage": "interface"}[meta]
            add(uid, left, right, role, tags)
            continue
        facet = ("function" if meta in FUNCTION else "requirement" if meta in REQUIREMENT
                 else "behavior" if meta in BEHAVIOR else None)
        if facet:
            dimensions[uid].add(facet)
            add(uid, owner or e.get("owner"), uid, "owns", {facet})
            for ref in e.get("references", []):
                peer = part(ref)
                if not peer and items[ref]["metaclass"] in (FUNCTION | BEHAVIOR | REQUIREMENT):
                    peer = ref
                if peer and peer != uid:
                    add(uid, uid, peer, "references", {facet})
        if e["kind"] == "part":
            for ref in e.get("references", []):
                if items[ref]["metaclass"] in FUNCTION:
                    add(uid, uid, ref, "references", {"function"})
    # Port declarations are not evidence of a link. Include their owners even in an empty facet.
    for uid, labels in list(dimensions.items()):
        if items[uid]["kind"] == "port" and labels:
            node = part(uid)
            if node:
                dimensions[node].update(labels)
    _head(w, rev)
    return dict(revision=rev, links=relation, roles=roles,
                domains={k:sorted(v | ({"physical"} if v & PHYSICAL else set())) for k,v in dimensions.items() if v},
                omitted=omitted, unattached=sorted(set(state["sources"]) - used), assembly="unknown")
