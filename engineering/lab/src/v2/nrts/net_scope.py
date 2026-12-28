"""Positive, whole-net selection inside one verified design member.

The saved scope identifies source entities, never display names. Each selected
net has to be complete twice: from pinned facts and from current native rows.
Unselected nets, other pins on the same devices and unrelated ownerless pads
are not part of a claim. This operation cannot create a system port or route.
"""
from collections import Counter, defaultdict
from zipfile import BadZipFile

from .kernel import Problem, digest, packed, require
from .layout import MAX_LAYOUT_ITEMS, within_budget

BASIS = "complete_layout_nets_v1"


def selection(keys):
    require(type(keys) is list and 0 < len(keys) <= MAX_LAYOUT_ITEMS and
            all(type(k) is str and 0 < len(k) <= 256 for k in keys)
            and len(set(keys)) == len(keys), "network.selection", "one or more unique layout net identifiers")
    return sorted(keys)


def _signature(rows):
    return digest(packed(sorted(rows)).encode())


def _map(facts, predicate):
    result = {}
    for f in facts[predicate]:
        key = f["objectRef"]
        require(key not in result, "layout.conflict", key)
        result[key] = f["subjectRef"], f["factId"]
    return result


def narrow(keys, entities, facts, components, pads, nets, assigned, owners, membership):
    """Reduce only the write set. Validate full-snapshot scope and duplicates before calling."""
    keys = selection(keys)
    requested = set(keys)
    require(requested <= nets.keys(), "network.selection", "unknown net in selected layout")
    joins = {k: row for k, row in membership.items() if row[0] in requested}
    devices = {owners[k][0] for k in joins if k in owners}
    require(within_budget(len(devices), len(joins), len(keys)), "layout.size",
            dict(components=len(devices), pads=len(joins), nets=len(keys)))
    require(joins.keys() <= owners.keys() and devices <= assigned.keys(),
            "network.incomplete", "missing owner or layout assignment")
    mapped = _map(facts, "mapsPinToPad")
    belongs = _map(facts, "componentHasPin")
    pin_pads = defaultdict(set)
    for pad, (pin, _) in mapped.items():
        pin_pads[pin].add(pad)
    people = defaultdict(set)
    contacts, proof = {}, []
    for pad, (net, network) in joins.items():
        owner, ownership = owners[pad]
        pin, mapping = mapped.get(pad, (None, None))
        part, pin_fact = belongs.get(pin, (None, None))
        number = pads[pad].get("terminalLabel")
        require(pin and part == owner and entities.get(pin, {}).get("kind") == "Pin"
                and number and entities[pin].get("number") == number
                and (components[owner].get("designator") or "").strip(),
                "network.incomplete", pad)
        require(all(membership.get(k, (None,))[0] == net for k in pin_pads[pin]),
                "network.split_pin", pin)
        people[net].add(owner)
        contacts[pad] = [pin, pin_fact, mapping]
        proof.append((net, pad, owner, pin, number, ownership, pin_fact, mapping, network))
    require(all(len(people[k]) >= 2 for k in keys), "network.incomplete", "two distinct components required")
    extension = dict(basis=BASIS, networks=keys, proof=_signature(proof),
                     outside=dict(components=len(components)-len(devices), pads=len(pads)-len(joins),
                                  nets=len(nets)-len(keys), memberships=len(membership)-len(joins),
                                  unowned=len(pads.keys()-owners.keys()),
                                  unassigned=len(components.keys()-assigned.keys())))
    return ({k: components[k] for k in devices}, {k: pads[k] for k in joins}, {k: nets[k] for k in keys},
            {k: assigned[k] for k in devices}, {k: owners[k] for k in joins}, joins, contacts, extension)


def raw_issues(board, names, contacts):
    """Index vetoes by exact net name, including active rows absent from positive facts."""
    from native_facts import active_rows, decode_key
    assignments = Counter()
    lines = {}
    issues = {}
    for row in active_rows(board, "PAD_NET"):
        name = row.fields.get("padNet")
        if not isinstance(name, str) or name not in names:
            continue
        key = decode_key(row.key, "PAD_NET", 4)
        if not key or not all(key):
            issues.setdefault(name, ("invalid_key", row.line))
            continue
        assignments[name, *key] += 1
        lines[name, *key] = row.line
    for row in active_rows(board, "PAD"):
        name = row.fields.get("netName")
        if isinstance(name, str) and name in names:
            issues.setdefault(name, ("standalone", row.line))
    for key, count in assignments.items():
        if count != 1 or count != contacts.get(key):
            issues.setdefault(key[0], ("unaccounted_assignment", lines[key]))
    for key, count in contacts.items():
        if count != assignments.get(key):
            issues.setdefault(key[0], ("unaccounted_assignment", None))
    return issues


def _raw_claims(board, selected, contacts):
    """No selected net may have even one unreconciled native assignment."""
    require(len(selected) == len(set(selected.values())), "network.ambiguous", "duplicate native name")
    vetoes = raw_issues(board, set(selected.values()), contacts)
    if vetoes:
        _, line = next(iter(vetoes.values()))
        raise Problem("network.incomplete", line or "unaccounted pad assignment")


def replay(w, state, doc, data, info):
    """Reparse the approved bytes, independently recover the contacts, compare every assignment."""
    from . import net_segments, placement
    member = info["member"]
    scope = info["netScope"]
    require(state["bindings"][doc]["ext"] == ".epro2", "placement.format", doc)
    require(doc == info["source"] and digest(data) == state["bindings"][doc]["sha256"] == info["sha256"],
            "source.stale", doc)
    source = state["sources"][doc]
    try:
        members = placement._members(data)
        index = placement._parse(data, doc, w, source, members=members)
        start = next((k for k,x in index.items.items() if x["kind"] == placement.LAYOUT
                      and x["member"] == member and x["ref"]), None)
        require(start is not None, "network.incomplete", member)
        raw = net_segments._build(index, w, doc, source, data, member, start, members=members)
        uid = index.items[start]["nativeKey"][1]
        board = members[placement.LAYOUT, uid]
        require(raw.parent and raw.parent == info["board"], "layout.parent", member)
        selected = {}
        keys = selection(scope["networks"])
        for k in keys:
            net = raw.nets.get(k)
            require(net and net["state"] == "group" and not net["issues"] and k not in raw.gaps,
                    "network.incomplete", k)
            selected[k] = net["name"]
        proof, contacts = [], Counter()
        for part, ends in raw.contacts.items():
            for e in ends:
                net = e["net"]
                if net not in selected:
                    continue
                require(e["verified"] and all(e["facts"].values()), "network.incomplete", e["pad"])
                fs = e["facts"]
                proof.append((net, e["pad"], part, e["pin"], e["number"],
                              fs["ownership"], fs["pin"], fs["mapping"], fs["network"]))
                placement_key = index.items[part]["nativeKey"][-1]
                contacts[selected[net], placement_key, e["number"], e["padKey"]] += 1
        _raw_claims(board, selected, contacts)
        require(len(proof) == info["connections"] == info["pads"] == sum(raw.nets[k]["pads"] for k in keys)
                and _signature(proof) == scope["proof"], "network.evidence", member)
        return [dict(net=k, name=selected[k], line=raw.nets[k]["line"], pads=raw.nets[k]["pads"],
                     components=raw.nets[k]["components"]) for k in keys]
    except (BadZipFile, ValueError, TypeError, AttributeError, KeyError, IndexError, RuntimeError) as exc:
        raise Problem("placement.snapshot", "network selection cannot be reproduced") from exc
