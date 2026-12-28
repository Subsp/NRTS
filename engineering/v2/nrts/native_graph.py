"""Read-only index over the toolkit's compact graph. Never regenerate source from this view."""
from collections import Counter, defaultdict

from .kernel import digest, packed, require


def projection(rows, filenames, *, instance_ports=True, origins=None):
    raw = {r["@id"]: r for r in rows}
    require(len(raw) == len(rows), "native.identity", "duplicate interchange id")
    roots = [k for k, r in raw.items() if r["@type"] == "Namespace" and not r.get("owningRelationship")]
    require(len(roots) == len(filenames), "native.units", len(roots))
    kinds = {"PartUsage": "part", "PortUsage": "port", "AttributeUsage": "attribute",
             "PartDefinition": "part_def", "PortDefinition": "port_def"}
    wires = {"FlowUsage", "InterfaceUsage", "ConnectionUsage"}
    ids, items, owners, children = {}, {}, {}, defaultdict(list)
    # Every graph element has a source, including unnamed imports, bindings and expressions.
    units = {}
    neighbors = {file: set() for file in filenames}
    anonymous = Counter()

    def visit(key, filename, parent, names, depth=0):
        require(depth <= 192 and key not in units, "native.ownership", key)
        units[key] = filename
        r = raw[key]
        name, meta = r.get("declaredName"), r["@type"]
        # Keep anonymous connections discoverable, with revision-local identity only.
        if name or meta in wires:
            # Toolkit-generated identifiers include the temporary path. Anonymous edges
            # have a local structural position only and cannot anchor evidence or an intent.
            if not name:
                anonymous[(filename, parent, meta)] += 1
            names = [*names, name or "@" + meta]
            seed = [filename, names, meta]
            if not name:
                seed.extend([parent, anonymous[(filename, parent, meta)]])
            uid = "n" + digest(packed(seed).encode())[:32]
            require(uid not in items, "native.ambiguous", names)
            ids[key] = uid
            item = dict(id=uid, name=names[-1], path="::".join(names), file=filename,
                        kind=kinds.get(meta, meta), metaclass=meta, note="", owner=parent,
                        anonymous=not bool(name),
                        direction=r.get("direction"), references=[])
            items[uid] = item
            parent = uid
        owners[key] = parent
        for field in ("ownedRelationship", "ownedRelatedElement"):
            for entry in r.get(field, []):
                target = entry["@id"]
                children[key].append(target)
                visit(target, filename, parent, names, depth + 1)

    for root, file in zip(roots, filenames):
        visit(root, file, None, [])
    require(len(units) == len(raw), "native.unindexed", len(raw) - len(units))

    if origins is not None:
        origins.update((uid, key) for key, uid in ids.items())
    refs = defaultdict(set)
    for key, row in raw.items():
        owner = owners[key]
        source_file = units[key]
        for field, value in row.items():
            if field in ("ownedRelationship", "ownedRelatedElement", "owningRelationship", "owningRelatedElement"):
                continue
            for obj in value if isinstance(value, list) else [value]:
                if isinstance(obj, dict):
                    ref = obj.get("@id")
                    target_file = units.get(ref)
                    if target_file and target_file != source_file:
                        # Both incoming and outgoing relations may constrain a subject.
                        neighbors[source_file].add(target_file)
                        neighbors[target_file].add(source_file)
                    target = ids.get(ref)
                    if owner and target and target != owner:
                        refs[owner].add(target)
        if not owner:
            continue
        if row["@type"] in ("FeatureTyping", "ConjugatedPortTyping") and row.get("type"):
            typ = ids.get(row["type"]["@id"])
            if typ and row.get("typedFeature", {}).get("@id") in ids:
                items[owner]["definition"] = typ
        if row["@type"] == "FeatureValue":
            values = [raw[k] for k in children[key]]
            if (len(values) == 1 and values[0]["@type"].startswith("Literal") and "value" in values[0]
                    and row.get("owningRelatedElement", {}).get("@id") in ids):
                items[owner]["value"] = values[0]["value"]
    for uid, e in items.items():
        e["references"] = sorted(refs[uid])

    def end_path(end):
        subs = [raw[k] for k in children[end] if raw[k]["@type"] == "ReferenceSubsetting"]
        if len(subs) != 1:
            return []
        target = subs[0].get("referencedFeature", {}).get("@id")
        if target in ids:
            return [ids[target]]
        return [ids.get(raw[k]["chainingFeature"]["@id"]) for k in children[target]
                if raw[k]["@type"] == "FeatureChaining"]

    # A port declaration may serve many distinct part usages. Only bind a
    # direct, unique typing with explicit [1] and no local redefinitions.
    # The source paths remain unchanged even when an endpoint is projected.
    originals = {uid: key for key, uid in ids.items()} if instance_ports else {}
    projected = {}

    def singleton(key, explicit):
        ranges = [c for m in children[key] if raw[m]["@type"] == "OwningMembership"
                  for c in children[m] if raw[c]["@type"] == "MultiplicityRange"]
        if not ranges:
            return not explicit
        values = [c for r in ranges for m in children[r] for c in children[m]]
        return len(ranges) == len(values) == 1 and raw[values[0]]["@type"] == "LiteralInteger" and (
            raw[values[0]].get("value") == 1)

    def endpoint(path):
        if not path or not all(path) or items[path[-1]]["kind"] != "port":
            return None
        port = items[path[-1]]
        p = port["owner"]
        if not p:
            return None
        direct = items[p]["kind"] == "part"
        if not direct:
            if not instance_ports or len(path) < 2 or items[p]["kind"] != "part_def":
                return None
            part = items[path[-2]]
            if part["kind"] != "part" or part.get("definition") != p:
                return None
            key = originals[part["id"]]
            types = [m for m in children[key] if raw[m]["@type"] == "FeatureTyping"]
            if (len(types) != 1 or (raw[types[0]].get("type") or {}).get("@id") != originals[p]
                    or any(raw[m]["@type"] not in ("FeatureTyping", "OwningMembership") for m in children[key])
                    or not singleton(key, True) or not singleton(originals[path[-1]], False)):
                return None
            p = part["id"]
        while p and items[p]["kind"] == "part":
            if not direct and p != part["id"] and not singleton(originals[p], False):
                return None
            p = items[p]["owner"]
        if p and items[p]["metaclass"] != "Package":
            return None
        chain = path if direct else path[:-1]
        if any(items[b]["owner"] != a for a, b in zip(chain, chain[1:])):
            return None
        if direct:
            return port
        # This object exists only in the derived index. It cannot be used as
        # an evidence subject or as a declaration for native evaluation.
        uid = "v" + digest(packed(path[-2:]).encode())[:32]
        return dict(port, id=uid, owner=part["id"], path=part["path"]+"."+port["name"],
                    file=part["file"], projectionOnly=True, declaration=port["id"],
                    references=sorted(set(port["references"]) | {port["id"]}))

    omitted = []
    for key, uid in ids.items():
        e = items[uid]
        if e["metaclass"] not in wires:
            continue
        paths = [end_path(end) for m in children[key] if raw[m]["@type"] == "EndFeatureMembership"
                 for end in children[m]]
        e["endPaths"] = paths
        ends = [endpoint(path) for path in paths] if len(paths) == 2 else []
        if not ends or not all(ends):
            omitted.append(uid)
            continue
        for end in ends:
            if end.get("projectionOnly"):
                projected[end["id"]] = end
        e.update(kind="connection", left=ends[0]["id"], right=ends[1]["id"])
    items.update(projected)
    return items, dict(classes=dict(Counter(r["@type"] for r in rows)),
                       relatedFiles={k: sorted(v) for k, v in neighbors.items()},
                       named=len(items)-len(projected), projectedPorts=len(projected), omittedLinks=omitted,
                       projectedLinks=sum(x["kind"] == "connection" for x in items.values()))


def canvas(items):
    """Flatten package ownership for display only. Qualified identities stay distinct."""
    from .topology import index
    view = {}
    for key, e in items.items():
        parent = items.get(e["owner"], {})
        owner = e["owner"] if parent.get("kind") in ("part", "part_def", "port") else None
        view[key] = dict(e, owner=owner)
    return list(view.values()), index(view, native=True)
