"""Build a local, board-internal connectivity draft from one pinned design member."""
from collections import Counter, defaultdict
import json

from .kernel import digest, packed, require
from .pad_scope import classify
from .sources import material_name
from .store import subject_stamp


MAX_LAYOUT_ITEMS = 2500


def layout_target(doc, native_key):
    """One stable file per document and intrinsic board layout, across revisions."""
    scope = digest(packed([doc, native_key]).encode())
    return "layout-" + scope + ".sysml", "Layout " + doc + " " + scope[:12]


def within_budget(components, pads, nets):
    return 0 < components + pads + nets <= MAX_LAYOUT_ITEMS


def _prepare(w, state, doc, sha, member, schedule=None, schedule_sha256=None, *, page=None, net_ids=None):
    from .layout_materials import emit, reconcile
    require((schedule is None) == (schedule_sha256 is None), "layout.schedule_pair", doc)
    binding = state["bindings"].get(doc)
    require(binding and binding.get("snapshot") and binding["ext"] in (".epro", ".epro2"),
            "layout.snapshot", doc)
    require(binding["sha256"] == sha, "source.stale", doc)
    entities, records, facts = {}, {}, defaultdict(list)
    connector_tags = set()
    for i, row in enumerate(w.source_rows(state["sources"][doc])):
        data = json.loads(row["text"])
        if "kind" in data:
            key = data["id"]
            if data.get("nativeMemberRef") != member and key != member and data["kind"] != "Board":
                continue
            entities[key] = data
            if net_ids is not None and data["kind"] == "Component" and row.get("display", {}).get("connector"):
                connector_tags.add(key)
            field = "id"
        else:
            if data.get("nativeMemberRef") != member:
                continue
            key, field = data["factId"], "factId"
            require(data["documentId"] == doc and data["sha256"] == sha and
                    data["validationStatus"] == "verified", "layout.unverified", key)
            facts[data["predicate"]].append(data)
        require(key not in records, "layout.duplicate", key)
        quote = packed(field) + ":" + packed(key)
        require(quote in row["text"], "layout.quote", key)
        display = (data.get("title") or data.get("designator") or data.get("terminalLabel")
                   or data.get("name") or data.get("predicate") or "")
        records[key] = dict(index=i, locator=row["locator"], quote=quote, record=key,
                            label=display[:120], role=data.get("kind", data.get("predicate")))

    pcb = entities.get(member, {})
    require(pcb.get("nativeKind") == "PCB" and pcb.get("kind") == "NativeDesignMember",
            "layout.member", member)
    parents = [r for r in facts["nativeMemberParent"] if r["subjectRef"] == member]
    require(len(parents) == 1 and entities.get(parents[0]["objectRef"], {}).get("kind") == "Board",
            "layout.parent", member)
    board = parents[0]["objectRef"]
    # A document and its intrinsic layout key identify one draft. Refresh must not
    # silently overwrite an earlier draft, including when the source hash changes.
    filename, package = layout_target(doc, pcb["nativeKey"])
    if page is None:
        require(filename not in state.get("native", {}) and
                all(e["path"] != package for e in state["items"].values()), "layout.exists", filename)

    def group(kind):
        return {k: v for k, v in entities.items() if v["kind"] == kind}

    components, pads, nets = group("Component"), group("Pad"), group("Net")
    if net_ids is None:
        require(within_budget(len(components), len(pads), len(nets)), "layout.size",
                dict(components=len(components), pads=len(pads), nets=len(nets)))
    else:
        require(schedule is None and page is None, "network.scope", member)
    assigned, owners, membership = {}, {}, {}
    for predicate, left, right, index, reverse in (
        ("componentBelongsToDesignMember", components, {member}, assigned, False),
        ("componentOwnsPad", components, pads, owners, True),
        ("padOnNet", pads, nets, membership, False),
    ):
        for f in facts[predicate]:
            a, b = f["subjectRef"], f["objectRef"]
            require(a in left and b in right, "layout.scope", f["factId"])
            key, target = (b, a) if reverse else (a, b)
            require(key not in index, "layout.conflict", key)
            index[key] = (target, f["factId"])
    contacts, net_scope = {}, None
    if net_ids is not None:
        from .net_scope import narrow
        components, pads, nets, assigned, owners, membership, contacts, net_scope = narrow(
            net_ids, entities, facts, components, pads, nets, assigned, owners, membership)
    free, missing_owners = classify(entities, member, pads, owners)
    require(assigned.keys() == components.keys() and not missing_owners,
            "layout.incomplete", member)

    def label(prefix, key, field):
        item = entities[key]
        value = item.get(field) or ""
        # Only whitelist literal name characters. Keep unsafe labels in the source record.
        readable = value + " " if material_name(value) else ""
        return prefix + " " + readable + digest(packed(item["nativeKey"]).encode())[:12]

    matches, summary = {}, None
    if schedule is not None:
        matches, summary, results = reconcile(w, state, schedule, schedule_sha256, sha,
                                              entities[board], pcb, components)
        if page is not None:
            offset, limit = page
            return dict(summary, member=member, results=results if limit is None else results[offset:offset+limit])
        summary["samples"] = [r for r in results if r["status"] != "matched"][:12]
        summary["partial"] = bool(summary["samples"] or summary["untyped"])
        require(matches, "layout.no_matches", summary)

    board_name = label("Board", board, "title")
    pcb_name = label("PCB", member, "title")
    path = package + "::" + board_name + "::" + pcb_name
    anchors = []
    # One selected logical board and one layout per document scope. This does
    # not constrain how many physical units exist in an assembly.
    lines = [f"package '{package}' {{", f"    part '{board_name}'[1] {{", f"        part '{pcb_name}'[1] {{"]

    lines[1:1] = [f"    part def '{typ}';" for typ in sorted({r["model"] for r in matches.values()})]

    if net_scope:
        lines.insert(0, "// Partial board design: selected nets and their pads only. No assembly inference.")

    def cite(target, kind, keys, ends=None):
        for key in keys:
            anchors.append(dict(path=target, kind=kind, ends=ends, **records[key]))

    cite(package+"::"+board_name, "part", [board])
    cite(path, "part", [member, parents[0]["factId"]])
    by_component = defaultdict(list)
    for pad, (owner, _) in owners.items():
        by_component[owner].append(pad)
    contact = {}
    # The archive wrapper changes occurrence identifiers. On a proven equivalent
    # repackage only, preserve declaration order so the validated model is byte-stable.
    # Identity, claims and endpoints always use the current snapshot's actual keys.
    order=binding.get("layoutOrder",{})
    def presentation(key):
        return order.get(key,key),key
    for key in sorted(components,key=presentation):
        component = label("Component", key, "designator")
        obj = path+"::"+component
        match = matches.get(key)
        typing = f"[1] : '{match['model']}'" if match else ""
        lines.append(f"            part '{component}'{typing} {{")
        if match:
            emit(match, package, obj, anchors, lines)
        cite(obj, "part", [key, assigned[key][1]])
        for pad in sorted(by_component[key],key=presentation):
            name = label("Pad", pad, "terminalLabel")
            pad_path = obj+"::"+name
            lines.append(f"                part '{name}' {{ port contact; }}")
            cite(pad_path, "part", [pad, owners[pad][1]])
            cite(pad_path+"::contact", "port", [pad, *contacts.get(pad, ())])
            contact[pad] = (f"'{component}'.'{name}'.contact", pad_path+"::contact")
        lines.append("            }")
    for pad in sorted(free, key=presentation):
        name = label("Standalone pad", pad, "terminalLabel")
        pad_path = path+"::"+name
        lines.append(f"            part '{name}' {{ port contact; }}")
        cite(pad_path, "part", [pad])
        cite(pad_path+"::contact", "port", [pad])
        contact[pad] = (f"'{name}'.contact", pad_path+"::contact")
    for key in sorted(nets,key=presentation):
        net = label("Net", key, "name")
        lines.append(f"            part '{net}' {{ port tap; }}")
        cite(path+"::"+net, "part", [key])
        cite(path+"::"+net+"::tap", "port", [key])
    for pad, (target, fact) in sorted(membership.items(),key=lambda item:presentation(item[0])):
        net = label("Net", target, "name")
        end, left = contact[pad]
        name = "Membership " + digest(packed(pads[pad]["nativeKey"]).encode())[:16]
        lines.append(f"            connection '{name}' connect {end} to '{net}'.tap;")
        proof = [fact, pad, target] if pad in free else [fact, owners[pad][1], pad, target]
        cite(path+"::"+name, "connection", proof,
             (left, path+"::"+net+"::tap"))
    lines.extend(["        }", "    }", "}", ""])
    text = "\n".join(lines)
    omitted = Counter({k: len(v) for k, v in facts.items()
                       if k not in ("nativeMemberParent", "componentBelongsToDesignMember",
                                    "componentOwnsPad", "padOnNet", "memberBelongsToArtifactSnapshot")})
    missing = sorted(pads.keys() - membership.keys())
    info = dict(source=doc, sha256=sha, member=member, board=board, file=filename,
                fileHash=digest(text.encode()), components=len(components), pads=len(pads), nets=len(nets),
                connections=len(membership), standalonePads=len(free), padsWithoutNet=len(missing), sampleMissing=missing[:12],
                unprojectedFacts=dict(omitted), pinsNotProjected=len(group("Pin")),
                scope="internal_design_only", citations=len(anchors))
    if net_scope:
        info["netScope"] = dict(net_scope, connectors=len(connector_tags & components.keys()))
    if summary:
        info["schedule"] = summary
    return dict(file=filename, sha256=None, text=text), info, anchors


def bind(state, prepared):
    """Check the compiled endpoint paths before adding evidence within the same transaction."""
    info, anchors = prepared
    binding = state["bindings"][info["source"]]
    name = info["file"]
    require(binding["sha256"] == info["sha256"] and digest(state["native"][name].encode()) == info["fileHash"],
            "layout.stale", name)
    items = state["items"]
    index = {e["path"]: e for e in items.values() if e["file"] == name}
    stamps = {}
    for anchor in anchors:
        e = index.get(anchor["path"])
        require(e and e["kind"] == anchor["kind"] and not e.get("projectionOnly"),
                "layout.unresolved", anchor["path"])
        if anchor.get("ends"):
            require(tuple(items[e[k]]["path"] for k in ("left", "right")) == anchor["ends"],
                    "layout.endpoints", anchor["path"])
        key = e["id"]
        if key not in stamps:
            stamps[key] = subject_stamp(items, key)
        if "fields" in anchor:
            schedule = info["schedule"]
            other = state["bindings"][schedule["source"]]
            require(other["sha256"] == schedule["sha256"], "layout.schedule_stale", name)
            if anchor["definition"]:
                target = index.get(anchor["definition"])
                require(target and target["kind"] == "part_def" and e.get("definition") == target["id"],
                        "layout.schedule_type", anchor["path"])
            other["links"].append(dict(id=key, origin="layout_schedule", subject=stamps[key],
                                       quote=anchor["quote"], index=anchor["index"], locator=anchor["locator"],
                                       component=anchor["component"], fields=anchor["fields"],
                                       designSource=info["source"], designHash=info["sha256"],
                                       status="quoted_not_verified"))
            continue
        binding["links"].append(dict(id=key, origin="layout", subject=stamps[key],
                                     quote=anchor["quote"], index=anchor["index"], locator=anchor["locator"],
                                     record=anchor["record"], role=anchor["role"], label=anchor["label"],
                                     status="quoted_not_verified",
                                     **({"netScope": info["netScope"]} if "netScope" in info and
                                        anchor["role"] == "NativeDesignMember" else {})))
    return info


def audit_rows(w, base, source, sha256, member, schedule, schedule_sha256):
    """Host-only reconciliation across an already bounded imported sheet. Never sent to the page."""
    require(w.roots is None and not w.frozen and schedule and schedule_sha256,"access.native",source)
    rev,state=w.read()
    require(rev==base,"edit.conflict",rev)
    return _prepare(w,state,source,sha256,member,schedule,schedule_sha256,page=(0,None))


def investigate(w, base, source, sha256, member, schedule, schedule_sha256, offset=0, limit=12):
    require(w.roots is None and not w.frozen, "access.native", source)
    require(schedule and schedule_sha256 and offset >= 0 and 1 <= limit <= 40, "layout.page", limit)
    rev, state = w.read()
    require(rev == base, "edit.conflict", rev)
    return dict(revision=rev, designSource=source, designHash=sha256,
                **_prepare(w, state, source, sha256, member, schedule, schedule_sha256, page=(offset, limit)))


def derive(w, base, source, sha256, member, *, preview=True, token=None, schedule=None, schedule_sha256=None,
           expected_file_hash=None):
    from .native import patch
    require(w.roots is None and not w.frozen and (preview or not w.read_only), "access.native", source)
    _, state = w.read(base)
    edit, info, anchors = _prepare(w, state, source, sha256, member, schedule, schedule_sha256)
    require(expected_file_hash is None or expected_file_hash == info["fileHash"], "layout.stale", member)
    return patch(w, base, [edit], "Derive internal layout from " + source, preview=preview,
                 token=token, layout=(info, anchors))
