"""Read-only view of native design facts. No new identities or model writes."""
from collections import Counter, defaultdict
import io
import json
import zipfile

from .kernel import require
from .pad_scope import classify


def _member_labels(members):
    """Project only one active link and one unambiguous metadata row, from this parse."""
    from native_facts import active_rows,attrs
    library={}
    catalog=defaultdict(list)
    for (kind,uid),member in members.items():
        if kind!="DEVICE" or member.deleted or not member.title:
            continue
        metas=active_rows(member,"META")
        if len(metas)!=1 or metas[0].display is None:
            continue
        row=metas[0]
        library[uid]=dict(model=member.title[:160],device=uid,archive=row.archive,
                          line=row.line,**row.display)
        if row.catalog and len(member.title)<=160:
            catalog[row.catalog].append((uid,row))
    # Only fold for display. Do not transfer values, tags, device or part identities.
    # Reject competing tagged records, different titles, or a clash on either
    # manufacturer or supplier identity in the same active library.
    maker=defaultdict(set)
    vendor=defaultdict(set)
    for key in catalog:
        maker[key[:2]].add(key)
        vendor[key[2:4]].add(key)
    for key,items in catalog.items():
        if len(maker[key[:2]])!=1 or len(vendor[key[2:4]])!=1:
            continue
        donors=[row for uid,row in items if not row.untagged]
        if len(donors)!=1 or not donors[0].display["connector"] or not donors[0].display["category"]:
            continue
        if len({library[uid]["model"] for uid,row in items})!=1:
            continue
        for uid,row in items:
            if row.untagged:
                library[uid].update(connector=True,foldBasis="same_file_catalog",
                                    foldArchive=donors[0].archive,foldLine=donors[0].line)
    result={}
    for (kind,uid),member in members.items():
        if kind!="PCB" or member.deleted:
            continue
        for record,links in attrs(member,"Device").items():
            if len(links)==1:
                link=links[0]
                info=library.get(link.fields["value"])
                if info:
                    result[kind,uid,record]=dict(info,linkLine=link.line,linkArchive=link.archive)
    return result


def library_labels(data):
    """Standalone inspection still reopens the archive. Import uses the same verified parse."""
    from native_facts import read_modern
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if "project2.json" not in archive.namelist():
            return {}
        names=sorted(n for n in archive.namelist() if n.lower().endswith(".epru"))
        return _member_labels(read_modern(archive,names))


def _read(w, base, doc, sha):
    require(w.roots is None and not w.frozen, "access.native", "whole workspace required")
    rev, state = w.read()
    require(type(base) is int and rev == base, "edit.conflict", rev)
    b = state["bindings"].get(doc)
    require(b and b.get("snapshot") and b["sha256"] == sha and b["ext"] in (".epro", ".epro2"),
            "source.stale", doc)
    return w.source_rows(state["sources"][doc])


def _head(w, base):
    with w.db() as db:
        head = db.execute("SELECT max(rev) FROM history").fetchone()[0]
    require(head == base, "edit.conflict", head)


def boards(w, base, doc, sha):
    members = []
    for row in _read(w, base, doc, sha):
        data = json.loads(row["text"])
        if data.get("kind") == "NativeDesignMember" and data.get("nativeKind") == "PCB":
            members.append(dict(id=data["id"], name=data.get("title") or data["nativeKey"][1],
                                line=row["locator"].get("line")))
    _head(w, base)
    return dict(revision=base, members=members)


def legacy_labels(data,member_key):
    """Display-only catalogue fields from a unique link in this exact layout.

    A library title is neither a fitted part nor an instance value. Keep
    these fields out of the model, material reconciliation and pin proofs.
    """
    from .sources import guard_archive,native_reader
    guard_archive(data,240*1024**2)
    reader=native_reader()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        name=f"PCB/{member_key[1]}.epcb"
        names=z.namelist()
        if "project2.json" in names or names.count("project.json")!=1 or names.count(name)!=1:
            return {}
        manifest=reader.decode(z.read("project.json"))
        devices=manifest.get("devices")
        if not isinstance(devices,dict):
            return {}
        member=reader.read_legacy(z,[name],manifest).get(member_key)
        if not member:
            return {}
        result={}
        for key,links in reader.attrs(member,"Device").items():
            if len(links)!=1:
                continue
            device=devices.get(links[0].fields["value"])
            if not isinstance(device,dict):
                continue
            attributes=device.get("attributes")
            if not isinstance(attributes,dict):
                attributes={}
            info=dict(libraryTitle=device.get("title"),libraryPart=attributes.get("Manufacturer Part"),
                      libraryValue=attributes.get("Value"))
            values={k:s for k,s in info.items() if isinstance(s,str) and s.isprintable()
                    and s.strip() not in ("","*","-") and len(s)<=160}
            if values:
                result[(*member_key,key)]=dict(values,libraryLinkLine=links[0].line)
        return result


def view(w, base, doc, sha, member, *, legacy_data=None):
    rows = _read(w, base, doc, sha)
    identities={} if legacy_data is not None else None
    result = project(rows, doc, sha, member, identities=identities)
    if identities is not None:
        from .kernel import digest
        require(digest(legacy_data)==sha,"source.stale","board catalogue")
        labels=legacy_labels(legacy_data,identities[member])
        for part in result["components"]:
            part["label"].update(labels.get(identities[part["id"]],{}))
    _head(w, base)
    return dict(result, revision=base, source=doc, sha256=sha, member=member, readOnly=True)


def project(rows, doc, sha, member, *, identities=None):
    entities, facts, display = {}, defaultdict(list), {}
    for index, row in enumerate(rows):
        data = json.loads(row["text"])
        if "kind" in data:
            key = data["id"]
            if key != member and data.get("nativeMemberRef") != member and data["kind"] != "Board":
                continue
            require(key not in entities, "view.duplicate", key)
            entities[key] = data
            if identities is not None:
                identities[key] = tuple(data["nativeKey"])
            display[key] = dict(index=index, line=row["locator"].get("line"), label=row.get("display", {}))
        elif data.get("nativeMemberRef") == member:
            require(data["documentId"] == doc and data["sha256"] == sha and data["validationStatus"] == "verified",
                    "view.unverified", index)
            facts[data["predicate"]].append((data["subjectRef"], data["objectRef"], index))
    return _projection(entities, display, facts, member)


def _projection(entities, display, facts, member):
    """Common pin, pad and net checks for an opened layout and the cross-file index."""
    pcb = entities.get(member, {})
    require(pcb.get("kind") == "NativeDesignMember" and pcb.get("nativeKind") == "PCB", "view.member", member)

    def group(kind):
        return {k for k, e in entities.items() if e["kind"] == kind}

    def mapping(predicate, left, right, reverse=False):
        result = {}
        for a, b, idx in facts[predicate]:
            require(a in left and b in right, "view.scope", idx)
            key, value = (b, a) if reverse else (a, b)
            require(key not in result, "view.conflict", idx)
            result[key] = value
        return result

    parts, pads, pins, nets = map(group, ("Component", "Pad", "Pin", "Net"))
    parents = mapping("nativeMemberParent", {member}, group("Board"))
    attached = mapping("componentBelongsToDesignMember", parts, {member})
    owner = mapping("componentOwnsPad", parts, pads, True)
    free, orphans = classify(entities, member, pads, owner)
    pin_owner = mapping("componentHasPin", parts, pins, True)
    pin_of = mapping("mapsPinToPad", pins, pads, True)
    links = mapping("padOnNet", pads, nets)
    endpoints, problems = defaultdict(list), defaultdict(list)
    for pad, net in links.items():
        component, pin = owner.get(pad), pin_of.get(pad)
        number = entities[pad].get("terminalLabel")
        if pad in free:
            reason = "standalone"
        elif component not in attached or not entities[component].get("designator", "").strip():
            reason = "owner"
        elif not pin or pin_owner.get(pin) != component:
            reason = "mapping"
        elif not number or number != entities[pin].get("number"):
            reason = "number"
        else:
            endpoints[net].append(dict(pad=pad, part=component, number=number, pin=pin,
                line=display[pad]["line"], index=display[pad]["index"], pinLine=display[pin]["line"]))
            continue
        problems[net].append(dict(reason=reason, line=display[pad]["line"], index=display[pad]["index"]))

    groups, excluded = [], []
    for key in sorted(nets):
        ends = endpoints[key]
        info = dict(id=key, name=entities[key].get("name") or "未命名网络", line=display[key]["line"])
        if problems[key]:
            # One proven occurrence can reopen this net's raw gaps. This is
            # never shown as a successful net or an inferred endpoint.
            anchor = min((e["part"] for e in ends), default=None)
            excluded.append(dict(info, reason="incomplete", issues=problems[key], investigationPart=anchor))
        elif len({e["part"] for e in ends}) < 2:
            excluded.append(dict(info, reason="single" if ends else "empty"))
        else:
            groups.append(dict(info, ends=ends))
    owned = Counter(owner.values())
    devices = [dict(id=k, ref=entities[k].get("designator") or "未标位号", ownedPads=owned[k], **display[k])
               for k in sorted(parts)]
    return dict(name=pcb.get("title") or pcb["nativeKey"][1], archive=pcb["source"]["archiveMember"],
                parent=entities[parents[member]].get("title") if member in parents else None,
                components=devices, nets=groups, excluded=excluded, reasons=dict(Counter(r["reason"] for r in excluded)),
                unassignedComponents=len(parts - attached.keys()), boardRef=parents.get(member),
                orphanPads=len(orphans), standalonePads=len(free), pads=len(pads), unconnected=len(pads - links.keys()))
