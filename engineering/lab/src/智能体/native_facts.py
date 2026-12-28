"""Deterministic, read-only facts from EasyEDA Pro snapshots."""
import argparse
from project_output import output_path
from collections import defaultdict
from dataclasses import dataclass, field
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

from easyeda import DOCUMENTS, EXTENSIONS, FIELDS, OWNER_FIELDS

PARSER = "easyeda-native-facts/1"
MAX_BYTES = 768 * 1024 * 1024
MEMBER_ID = re.compile(r"(?:[0-9a-fA-F]{16}|[0-9a-fA-F]{32}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})\Z")
LIBRARIES = {"SYMBOL": {"ATTR", "PIN"}, "DEVICE": {"META"}, "FOOTPRINT": {"PAD"}}


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode("ascii")).hexdigest()


def pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate JSON property: " + key)
        result[key] = value
    return result


def bad_number(value):
    raise ValueError("invalid JSON number: " + value)


def decode(raw):
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=bad_number)


def text(value):
    return value if isinstance(value, str) else ""


def at(row, index):
    return row[index] if len(row) > index else None


@dataclass
class Record:
    archive: str
    line: int
    key: str
    fields: dict
    ticket: int = None
    client: str = ""
    normalized: int = None
    has_ticket: bool = False
    # Display hints never participate in a native identity, proof or edit priority.
    display: dict = field(default=None, compare=False, repr=False)
    catalog: tuple = field(default=None, compare=False, repr=False)
    untagged: bool = field(default=False, compare=False, repr=False)

    def source(self, fields=None):
        result = {"archiveMember": self.archive, "recordId": self.key, "recordLine": self.line,
                  "rawFields": self.fields if fields is None else fields}
        if self.has_ticket:
            result["editTicket"] = self.ticket
        if self.normalized is not None:
            result.update(normalizedLineStart=self.normalized, normalizedLineEnd=self.normalized)
        return result


@dataclass
class Member:
    kind: str
    uid: str
    heading: Record
    rows: dict = field(default_factory=dict)
    parents: list = field(default_factory=list)
    title: str = ""
    versions: set = field(default_factory=set)
    deleted: bool = False
    meta_ties: dict = field(default_factory=dict)


def read_modern(z, members):
    # Buffer compressed record streams in bounded blocks. ZipExtFile's short
    # peeks repeatedly move the compressed tail on large library payloads.
    # Binary iteration preserves original bytes, blank lines and record numbers.
    members_by_key = {}
    for archive in members:
        current = None
        client = ""
        with io.BufferedReader(z.open(archive),buffer_size=512*1024) as stream:
            for line, raw in enumerate(stream, 1):
                if not raw.strip():
                    continue
                head, sep, body = raw.rstrip(b"\r\n").partition(b"||")
                if not sep:
                    raise ValueError(f"invalid native record: {archive}:{line}")
                h = decode(head)
                kind = h["type"]
                if kind == "DOCHEAD":
                    doc = decode(body.removesuffix(b"|"))
                    typ, uid = doc.get("docType"), doc.get("uuid")
                    if not isinstance(typ, str) or not isinstance(uid, str):
                        raise ValueError(f"missing native document type or ID: {archive}:{line}")
                    client = text(doc.get("client"))
                    current = None
                    if typ in DOCUMENTS or typ in LIBRARIES:
                        if not isinstance(uid, str) or not uid or (typ in DOCUMENTS and not MEMBER_ID.fullmatch(uid)):
                            raise ValueError(f"invalid design member ID: {archive}:{line}")
                        ticket = h.get("ticket")
                        if ticket is not None and (type(ticket) is not int or not 0 <= ticket < 2**63):
                            raise ValueError(f"invalid edit ticket: {archive}:{line}")
                        record = Record(archive, line, "DOCHEAD", {"docType": typ, "uuid": uid}, ticket,
                                        has_ticket=ticket is not None)
                        current = members_by_key.setdefault((typ, uid), Member(typ, uid, record))
                        if text(doc.get("version")):
                            current.versions.add(doc["version"])
                    continue
                if current is None:
                    continue
                visible = current.kind in DOCUMENTS and (kind in FIELDS or kind == "DELETE_DOC")
                if ((not visible or kind == "LINE" and current.kind != "SCH_PAGE")
                    and not (current.kind in LIBRARIES and kind in LIBRARIES[current.kind] | {"DELETE_DOC"})):
                    continue
                key = h.get("id", "")
                if not isinstance(key, str):
                    raise ValueError(f"invalid native record ID: {archive}:{line}")
                ticket = h.get("ticket", 0)
                if type(ticket) is not int or not 0 <= ticket < 2**63:
                    raise ValueError(f"invalid edit ticket: {archive}:{line}")
                slot = kind, key
                previous = current.rows.get(slot)
                if previous and (-ticket, client) > (-previous.ticket, previous.client):
                    continue
                payload = body.removesuffix(b"|")
                obj = decode(payload) if payload.strip() else None
                if obj is not None and obj != "" and not isinstance(obj, dict):
                    raise ValueError(f"invalid native payload: {archive}:{line}")
                fields = None if obj is None or obj == "" else filter_fields(kind, obj)
                record = Record(archive, line, key, fields, ticket, client, has_ticket="ticket" in h)
                if current.kind == "DEVICE" and kind == "META" and fields is not None:
                    tags = obj.get("tags")
                    tags = [v for v in tags if isinstance(v, str)] if isinstance(tags, list) else []
                    attrs_ = obj.get("attributes")
                    rating = text(attrs_.get("Value")) if isinstance(attrs_, dict) else ""
                    record.display = dict(category=tags[-1][:64] if tags else "", value=rating[:64],
                                          connector=bool(tags and tags[0] == "连接器" and "测试" not in tags[-1]))
                    # Same-file display hints only. No fields, identities or proof records change.
                    if isinstance(attrs_, dict):
                        code = tuple(text(attrs_.get(k)) for k in (
                            "Manufacturer", "Manufacturer Part", "Supplier", "Supplier Part", "Supplier Footprint"))
                        if all(v and v == v.strip() and len(v) <= 160 and v.isprintable()
                               and v.casefold() not in ("-", "*", "n/a", "none", "null", "unknown", "未知")
                               and not v.startswith("=") for v in code):
                            record.catalog = code
                    record.untagged = obj.get("tags") in (None, [])
                    if previous and (ticket, client) == (previous.ticket, previous.client):
                        if record.display != previous.display:
                            record.display = None  # Equally ranked alternatives cannot supply a display value.
                        if record.catalog != previous.catalog or record.untagged != previous.untagged:
                            record.catalog = None
                            record.untagged = False
                if previous and (ticket, client) == (previous.ticket, previous.client) and fields != previous.fields:
                    if kind != "META" or current.kind not in OWNER_FIELDS:
                        raise ValueError(f"conflicting native record: {archive}:{line}")
                    ties = current.meta_ties.setdefault(slot, [])
                    if not any(item.fields == fields for item in ties):
                        ties.append(record)
                    continue
                if not previous or (ticket, client) != (previous.ticket, previous.client):
                    current.meta_ties.pop(slot, None)
                current.rows[slot] = record
    normalized = 1
    for member in members_by_key.values():
        metas = [row for (kind, _), row in member.rows.items() if kind == "META" and row.fields is not None]
        metas.extend(row for group in member.meta_ties.values() for row in group)
        member.deleted = any(row.fields and row.fields.get("isDelete") is True
                             for (kind, _), row in member.rows.items() if kind == "DELETE_DOC")
        titles = {text((row.fields or {}).get("title")) for row in metas}
        member.title = next(iter(titles)) if len(titles) == 1 else ""
        parent = OWNER_FIELDS.get(member.kind)
        if parent:
            attr, parent_kind = parent
            member.parents = [(parent_kind, (row.fields or {}).get(attr), row) for row in metas]
    if any(m.meta_ties for m in members_by_key.values()):
        return members_by_key  # The old text projection rejects equal-rank META collisions.
    for member in members_by_key.values():
        owner = usable_parent(member, projection=True)
        if member.kind not in DOCUMENTS or member.deleted or deleted_ancestor(owner, members_by_key, projection=True):
            continue
        normalized += 1
        member.heading.normalized = normalized
        for (kind, _), row in member.rows.items():
            if row.fields is not None and kind != "DELETE_DOC":
                normalized += 1
                row.normalized = normalized
    return members_by_key


def filter_fields(kind, obj):
    names = {"DELETE_DOC": ("isDelete",), "PIN": ("partId",),
             "ATTR": ("parentId", "key", "value", "partId")}.get(kind, FIELDS.get(kind, ()))
    fields = {k: obj[k] for k in names if obj.get(k) not in (None, "", {})}
    if kind == "META" and isinstance(obj.get("attributes"), dict):
        fields.update({k: obj["attributes"][k] for k in ("Symbol", "Footprint") if text(obj["attributes"].get(k))})
    return fields


def usable_parent(member, projection=False):
    if not member.parents or member.meta_ties:
        return None
    kind, candidate, first = member.parents[0]
    if not text(candidate) or any(uid != candidate for _, uid, _ in member.parents):
        return None
    if projection and any(pick(row, *FIELDS["META"]) != pick(first, *FIELDS["META"]) for _, _, row in member.parents):
        return None
    return kind, candidate
    return None


def deleted_ancestor(owner, members, projection=False):
    while owner in members:
        member = members[owner]
        if member.deleted:
            return True
        owner = usable_parent(member, projection)
    return False


def read_legacy(z, archive_names, manifest):
    members = {}
    files = {}
    normalized = 1

    def member(kind, uid, title, path, fields, version=""):
        nonlocal normalized
        if kind != "SCH":
            normalized += 1
        record = Record("project.json", None, path, fields, normalized=normalized if kind != "SCH" else None)
        result = Member(kind, uid, record, title=text(title), versions={version} if text(version) else set())
        if not uid or (kind != "BOARD" and not MEMBER_ID.fullmatch(uid)):
            raise ValueError("invalid legacy design member ID: " + path)
        key = kind, uid
        if key in members:
            raise ValueError("duplicate legacy design member: " + path)
        members[key] = result
        return result

    pending = []
    for uid, board in manifest.get("boards", {}).items():
        member("BOARD", uid, uid, f"/boards/{pointer(uid)}", {"name": uid})
        if isinstance(board, dict):
            for kind, key in (("SCH", "schematic"), ("PCB", "pcb")):
                target = board.get(key)
                if target is not None and target != "":
                    loc = f"/boards/{pointer(uid)}/{key}"
                    pending.append((kind, target, uid, Record("project.json", None, loc, {key: target, "board": uid})))
    for uid, sch in manifest.get("schematics", {}).items():
        base = f"/schematics/{pointer(uid)}"
        member("SCH", uid, sch.get("name"), base, {"id": uid, "name": text(sch.get("name"))}, sch.get("version"))
        for i, sheet in enumerate(sch.get("sheets", [])):
            page = sheet.get("uuid")
            if page is None:
                normalized += 1
                continue
            if not isinstance(page, str):
                raise ValueError("invalid legacy page UUID")
            loc = f"{base}/sheets/{i}"
            child = member("SCH_PAGE", page, sheet.get("name"), loc,
                           {"uuid": page, "id": name_number(sheet.get("id")), "name": text(sheet.get("name"))},
                           sheet.get("version"))
            source = Record("project.json", None, loc, {"schematic": uid, "uuid": page}, normalized=normalized)
            child.parents.append(("SCH", uid, source))
            number = name_number(sheet.get("id"))
            if number and "/" not in number:
                add_file(files, f"SHEET/{uid}/{number}.esch", child)
    for uid, pcb in manifest.get("pcbs", {}).items():
        title = text(pcb.get("title") if isinstance(pcb, dict) else pcb)
        child = member("PCB", uid, title, f"/pcbs/{pointer(uid)}", {"id": uid, "title": title})
        add_file(files, f"PCB/{uid}.epcb", child)
    for kind, target, parent, source in pending:
        if isinstance(target, str) and (kind, target) in members:
            members[kind, target].parents.append(("BOARD", parent, source))
    for archive in sorted(archive_names):
        normalized += 1
        owner = files.get(archive)
        with io.BufferedReader(z.open(archive),buffer_size=512*1024) as stream:
            for line, raw in enumerate(stream, 1):
                if not raw.strip():
                    continue
                row = decode(raw)
                kind = row[0]
                if kind not in FIELDS or kind == "LINE" and archive.lower().endswith(".epcb"):
                    continue
                normalized += 1
                if owner is None:
                    continue
                key, fields = legacy_fields(kind, row, owner.kind)
                owner.rows[kind, f"{archive}:{line}"] = Record(archive, line, key, fields, normalized=normalized)
    return members


def pointer(value):
    return value.replace("~", "~0").replace("/", "~1")


def name_number(value):
    return str(value) if type(value) is int else text(value)


def add_file(files, path, member):
    if path in files:
        raise ValueError("ambiguous legacy archive member: " + path)
    files[path] = member


def legacy_fields(kind, row, member_kind):
    key = text(at(row, 1))
    if kind == "PAD" and member_kind == "PCB":
        return key, {"num": name_number(at(row, 5)), "netName": text(at(row, 3))}
    if kind == "ATTR":
        parent, name, value = (3, 7, 8) if member_kind == "PCB" else (2, 3, 4)
        return key, {"parentId": text(at(row, parent)), "key": text(at(row, name)), "value": text(at(row, value))}
    if kind == "PAD_NET":
        component, number, net, pad = (at(row, i) for i in (1, 2, 3, 4))
        return canonical([kind, component, number, pad]), {"padNet": net}
    if kind == "NET":
        return canonical([kind, key]), {}
    return key, {}


class Facts:
    def __init__(self, project, document, data, format, manifest):
        digest = hashlib.sha256(data).hexdigest()
        snapshot = fingerprint([project, document, digest])
        self.context = dict(projectId=project, documentId=document, sha256=digest,
                            artifactSnapshotId=snapshot, parserVersion=PARSER)
        self.body = dict(schemaVersion=1, **self.context, format=format,
                         project={"id": project}, artifact={"id": document, "manifest": manifest},
                         snapshot={"id": snapshot, "sha256": digest})
        self.entities, self.facts, self.issues = [], [], []

    def entity(self, kind, key, source, **properties):
        ref = fingerprint([self.context["artifactSnapshotId"], kind, key])
        self.entities.append(dict(id=ref, kind=kind, nativeKey=key, source=source, **properties))
        return ref

    def fact(self, predicate, subject, obj, member_ref, *sources):
        ref = fingerprint([self.context["artifactSnapshotId"], predicate, subject, obj])
        self.facts.append(dict(factId=ref, predicate=predicate, subjectRef=subject, objectRef=obj,
                               nativeMemberRef=member_ref, sources=list(sources), **self.context,
                               derivation="parsed", validationStatus="verified"))

    def issue(self, code, member, key, *sources):
        issue_id = fingerprint([self.context["artifactSnapshotId"], code, member, key])
        self.issues.append(dict(issueId=issue_id, code=code, memberRef=member, recordKey=key, sources=list(sources)))

    def finish(self):
        body = {**self.body, "entities": sorted(self.entities, key=lambda item: item["id"]),
                "facts": sorted(self.facts, key=lambda item: item["factId"]),
                "issues": sorted(self.issues, key=lambda item: item["issueId"])}
        for group, key in (("entities", "id"), ("facts", "factId"), ("issues", "issueId")):
            if len({item[key] for item in body[group]}) != len(body[group]):
                raise ValueError("non-unique fact package: " + group)
        return dict(**body, fingerprint=fingerprint(body))


def active_rows(member, kind):
    return [r for (k, _), r in member.rows.items() if k == kind and r.fields is not None]


def attrs(member, name):
    grouped = defaultdict(list)
    for r in active_rows(member, "ATTR"):
        parent = text(r.fields.get("parentId"))
        if parent and r.fields.get("key") == name and text(r.fields.get("value")):
            grouped[parent].append(r)
    return grouped


def revision_sources(member):
    if member.kind != "SCH_PAGE":
        return []
    title_blocks = attrs(member, "@Page Name")
    return [r.source(pick(r, "parentId", "key", "value"))
            for parent, rows in attrs(member, "Version").items() if parent in title_blocks for r in rows]


def pick(row, *keys):
    fields = row.fields or {}
    return {k: fields[k] for k in keys if k in fields}


def decode_key(key, kind, size):
    try:
        parts = decode(key)
    except ValueError:
        return None
    if isinstance(parts, list) and len(parts) == size and parts[0] == kind and all(isinstance(x, str) for x in parts):
        return parts[1:]
    return None


def emit_members(facts, members):
    valid = {key: m for key, m in members.items() if m.kind in DOCUMENTS and not m.deleted
             and not deleted_ancestor(usable_parent(m), members)}
    refs = {}
    for key, m in valid.items():
        source = m.heading.source()
        titles = [r.source(pick(r, "title")) for r in active_rows(m, "META") if "title" in r.fields]
        if m.heading.line is None:
            titles = [source]
        refs[key] = facts.entity("Board" if m.kind == "BOARD" else "NativeDesignMember", list(key), source,
                                nativeKind=m.kind, title=m.title, titleSources=titles, editVersions=sorted(m.versions),
                                declaredRevisions=revision_sources(m))
        facts.fact("memberBelongsToArtifactSnapshot", refs[key], facts.context["artifactSnapshotId"],
                   refs[key], source)
    for key, m in valid.items():
        if m.kind not in OWNER_FIELDS:
            continue
        ref = refs[key]
        attr, _ = OWNER_FIELDS[m.kind]
        sources = [r.source(pick(r, "schematic", "board", "uuid", "pcb", attr)) for _, _, r in m.parents]
        targets = {(kind, text(uid)) for kind, uid, _ in m.parents}
        if m.meta_ties or len(targets) > 1:
            facts.issue("native.parent_ambiguous", ref, m.uid, *sources)
        elif len(targets) == 1 and next(iter(targets)) in refs:
            facts.fact("nativeMemberParent", ref, refs[next(iter(targets))], ref, *sources)
        else:
            facts.issue("native.parent_unresolved", ref, m.uid, *(sources or [m.heading.source()]))
    return refs


def emit_components(facts, member, member_ref):
    designators = attrs(member, "Designator")
    components = {}
    rows = defaultdict(list)
    for r in active_rows(member, "COMPONENT"):
        rows[r.key].append(r)
    for key, group in rows.items():
        r = group[0]
        if not key or len(group) != 1:
            facts.issue("native.component_identity_ambiguous", member_ref, key, *(a.source({}) for a in group))
            continue
        records = designators.get(key, [])
        names = {a.fields["value"] for a in records}
        label = next(iter(names)) if len(names) == 1 else ""
        if len(names) > 1:
            facts.issue("native.designator_ambiguous", member_ref, key, *(a.source(pick(a, "parentId", "key", "value")) for a in records))
        source = r.source(pick(r, "partId"))
        ref = facts.entity("Component", [member.kind, member.uid, key], source,
                           nativeMemberRef=member_ref, designator=label,
                           designatorSources=[a.source(pick(a, "parentId", "key", "value")) for a in records])
        facts.fact("componentBelongsToDesignMember", ref, member_ref, member_ref, source)
        components[key] = (ref, r)
    return components


def emit_pcb(facts, member, member_ref, components, members):
    nets = defaultdict(list)
    net_refs = {}
    for row in active_rows(member, "NET"):
        labels = decode_key(row.key, "NET", 2)
        if labels and labels[0]:
            nets[labels[0]].append(row)
    for name, records in nets.items():
        sources = [r.source({}) for r in records]
        if len(records) != 1:
            facts.issue("native.net_ambiguous", member_ref, name, *sources)
            continue
        net_refs[name] = facts.entity("Net", [member.uid, name], sources[0], nativeMemberRef=member_ref, name=name)

    grouped = defaultdict(list)
    for r in active_rows(member, "PAD_NET"):
        key = decode_key(r.key, "PAD_NET", 4)
        if key and key[0] and key[2]:
            placement, terminal, pad_id = key
            grouped[placement, pad_id].append((terminal, r))
        else:
            facts.issue("native.pad_key_unresolved", member_ref, [r.archive, r.line], r.source(pick(r, "padNet")))
    package_pins = PcbPins(facts, member, member_ref, components, members)
    for (placement, pad_id), claims in grouped.items():
        sources = [r.source(pick(r, "padNet")) for label, r in claims]
        labels = {label for label, _ in claims}
        key = [member.uid, placement, pad_id]
        ref = facts.entity("Pad", key, sources[0], nativeMemberRef=member_ref,
                           terminalLabel=next(iter(labels)) if len(labels) == 1 else "")
        if placement in components:
            facts.fact("componentOwnsPad", components[placement][0], ref, member_ref, *sources)
        else:
            facts.issue("native.pad_owner_unresolved", member_ref, key, *sources)
        assignments = {text(r.fields.get("padNet")) for _, r in claims}
        if len(assignments) != 1 or len(labels) != 1:
            facts.issue("native.pad_assignment_ambiguous", member_ref, key, *sources)
        else:
            assign_net(facts, member_ref, key, ref, next(iter(assignments)), net_refs, sources)
            if placement in components:
                package_pins.map_pad(placement, pad_id, next(iter(labels)), ref, sources)

    standalone = defaultdict(list)
    for row in active_rows(member, "PAD"):
        if row.key:
            standalone[row.key].append(row)
    for pad, records in standalone.items():
        key = [member.uid, "", pad]
        row = records[0]
        if len(records) != 1:
            facts.issue("native.pad_assignment_ambiguous", member_ref, key, *(r.source(pick(r, "num", "netName")) for r in records))
            continue
        source = row.source(pick(row, "num", "netName"))
        ref = facts.entity("Pad", key, source, nativeMemberRef=member_ref, terminalLabel=text(row.fields.get("num")))
        assign_net(facts, member_ref, key, ref, text(row.fields.get("netName")), net_refs, [source])


def assign_net(facts, member, key, pad, name, nets, sources):
    if name in nets:
        facts.fact("padOnNet", pad, nets[name], member, *sources)
    elif name:
        facts.issue("native.pad_net_unresolved", member, key, *sources)


def emit_pins(facts, member, member_ref, components, members):
    symbols = attrs(member, "Symbol")
    for placement, (component, record) in components.items():
        part = text(record.fields.get("partId"))
        links = symbols.get(placement, [])
        ids = {entry.fields["value"] for entry in links}
        if not part or len(ids) != 1:
            continue
        symbol = members.get(("SYMBOL", next(iter(ids))))
        if symbol is None or symbol.deleted:
            continue
        numbers = attrs(symbol, "Pin Number")
        for row in active_rows(symbol, "PIN"):
            if not row.key or row.fields.get("partId") != part:
                continue
            values = {v.fields["value"] for v in numbers.get(row.key, []) if v.fields.get("partId") == part}
            if len(values) > 1:
                facts.issue("native.pin_number_ambiguous", member_ref, [placement, row.key], row.source())
                continue
            source = row.source(pick(row, "partId"))
            pin = facts.entity("Pin", [member.uid, placement, symbol.uid, row.key], source,
                               nativeMemberRef=member_ref, number=next(iter(values)) if values else "")
            facts.fact("componentHasPin", component, pin, member_ref, record.source(pick(record, "partId")),
                       *(item.source(pick(item, "parentId", "key", "value")) for item in links), source,
                       *(item.source(pick(item, "parentId", "key", "value", "partId"))
                         for item in numbers.get(row.key, []) if item.fields.get("partId") == part))


class PcbPins:
    """Only a source-linked device, symbol and footprint can establish the mapping."""
    def __init__(self, facts, member, member_ref, components, members):
        self.facts, self.member, self.member_ref = facts, member, member_ref
        self.components, self.members = components, members
        self.device, self.footprint = attrs(member, "Device"), attrs(member, "Footprint")
        self.contexts, self.emitted = {}, {}

    def context(self, placement):
        devices, footprints = self.device.get(placement, []), self.footprint.get(placement, [])
        if len(devices) != 1 or len(footprints) != 1:
            return None
        device = self.members.get(("DEVICE", devices[0].fields["value"]))
        foot = self.members.get(("FOOTPRINT", footprints[0].fields["value"]))
        if device is None or foot is None or device.deleted or foot.deleted:
            return None
        metas = active_rows(device, "META")
        if len(metas) != 1 or metas[0].fields.get("Footprint") != foot.uid:
            return None
        symbol = self.members.get(("SYMBOL", metas[0].fields.get("Symbol")))
        if symbol is None or symbol.deleted:
            return None
        numbers = attrs(symbol, "Pin Number")
        pins = defaultdict(list)
        for pin in active_rows(symbol, "PIN"):
            rows = [r for r in numbers.get(pin.key, []) if text(r.fields.get("partId")) and
                    r.fields.get("partId") == pin.fields.get("partId")]
            if len(rows) == 1:
                pins[rows[0].fields["value"]].append((pin, rows[0]))
        pads = {r.key: r for r in active_rows(foot, "PAD") if r.key}
        sources = [devices[0].source(pick(devices[0], "parentId", "key", "value")),
                   footprints[0].source(pick(footprints[0], "parentId", "key", "value")),
                   metas[0].source({"attributes": pick(metas[0], "Symbol", "Footprint")})]
        return symbol.uid, pins, pads, sources

    def map_pad(self, placement, pad_id, label, pad, raw_sources):
        if placement not in self.contexts:
            self.contexts[placement] = self.context(placement)
        context = self.contexts[placement]
        if context is None:
            return
        symbol, pins, pads, sources = context
        physical = pads.get(pad_id)
        if physical is None or not label or physical.fields.get("num") != label or len(pins.get(label, [])) != 1:
            return
        logical, number = pins[label][0]
        key = placement, logical.key
        source = logical.source(pick(logical, "partId"))
        logical_sources = [*sources, source, number.source(pick(number, "parentId", "key", "value", "partId"))]
        if key not in self.emitted:
            pin = self.facts.entity("Pin", [self.member.uid, placement, symbol, logical.key], source,
                                    nativeMemberRef=self.member_ref, number=label)
            self.emitted[key] = pin
            self.facts.fact("componentHasPin", self.components[placement][0], pin, self.member_ref, *logical_sources)
        self.facts.fact("mapsPinToPad", self.emitted[key], pad, self.member_ref, *logical_sources,
                        physical.source(pick(physical, "num")), *raw_sources)


def parse(data, project, document):
    return parse_with_members(data, project, document)[0]


def parse_with_members(data, project, document):
    """Return compiled facts and the same in-memory members for local display projection."""
    if not text(project).strip() or not text(document).strip() or len(data) > MAX_BYTES:
        raise ValueError("invalid project/document identity or archive size")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        manifest = "project2.json" if "project2.json" in z.namelist() else "project.json"
        format = "epro2" if manifest == "project2.json" else "epro"
        suffixes = (".epru",) if format == "epro2" else (".esch", ".epcb")
        names = sorted((name for name in z.namelist() if name.lower().endswith(suffixes)))
        used = [manifest, *names]
        if len(set(used)) != len(used) or z.namelist().count(manifest) != 1 or not names:
            raise ValueError("missing or duplicate native archive member")
        if sum(z.getinfo(name).file_size for name in used) > MAX_BYTES:
            raise ValueError("expanded native archive exceeds read budget")
        metadata = decode(z.read(manifest))
        members = read_modern(z, names) if format == "epro2" else read_legacy(z, names, metadata)
    facts = Facts(project, document, data, format, manifest)
    for key, ref in emit_members(facts, members).items():
        member = members[key]
        if member.kind not in ("PCB", "SCH_PAGE"):
            continue
        components = emit_components(facts, member, ref)
        if member.kind == "PCB":
            emit_pcb(facts, member, ref, components, members)
        else:
            emit_pins(facts, member, ref, components, members)
    return facts.finish(), members


def same_net(package, left, right):
    """Return a same-layout net and its two source facts, or no derivation."""
    refs = {e["id"]: e for e in package["entities"]}
    pads = [refs.get(key, {}) for key in (left, right)]
    if left == right or any(p.get("kind") != "Pad" for p in pads):
        return None
    scope = pads[0]["nativeMemberRef"]
    if pads[1]["nativeMemberRef"] != scope:
        return None
    proof = [[f for f in package["facts"] if f["subjectRef"] == key and f["predicate"] == "padOnNet"
              and f["nativeMemberRef"] == scope and f["validationStatus"] == "verified"
              and all(f[k] == package[k] for k in ("artifactSnapshotId", "sha256", "parserVersion"))]
             for key in (left, right)]
    if any(len(items) != 1 for items in proof):
        return None
    a, b = (items[0] for items in proof)
    net = refs.get(a["objectRef"], {})
    if a["objectRef"] != b["objectRef"] or net.get("kind") != "Net" or net.get("nativeMemberRef") != scope:
        return None
    return {"predicate": "sameNet", "netRef": net["id"], "nativeMemberRef": scope,
            "derivation": "derived", "factRefs": [a["factId"], b["factId"]]}


def design_path(package, left, intermediaries, right):
    """Verify a supplied path without inferring direction or component behavior."""
    if not intermediaries:
        return None
    steps = []
    cursor = left
    scope = None
    for component, entry, exit in intermediaries:
        network = same_net(package, cursor, entry)
        if not network or entry == exit or scope not in (None, network["nativeMemberRef"]):
            return None
        scope = network["nativeMemberRef"]
        ownership = [[f["factId"] for f in package["facts"] if f["predicate"] == "componentOwnsPad"
                      and f["subjectRef"] == component and f["objectRef"] == pad
                      and f["nativeMemberRef"] == scope and f["validationStatus"] == "verified"
                      and all(f[k] == package[k] for k in ("artifactSnapshotId", "sha256", "parserVersion"))]
                     for pad in (entry, exit)]
        if any(len(refs) != 1 for refs in ownership):
            return None
        steps.extend([network, {"componentRef": component, "pads": [entry, exit],
                               "factRefs": [refs[0] for refs in ownership]}])
        cursor = exit
    network = same_net(package, cursor, right)
    if not network or network["nativeMemberRef"] != scope:
        return None
    steps.append(network)
    return {"predicate": "hasDesignPath", "derivation": "derived", "nativeMemberRef": scope,
            "endpoints": [left, right], "steps": steps}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--project", required=True)
    cli.add_argument("--document", required=True)
    args = cli.parse_args()
    destination = output_path(args.output)
    if args.source.suffix.lower() not in EXTENSIONS or args.source.stat().st_size > MAX_BYTES:
        cli.error("expected a supported native archive within the read budget")
    package = parse(args.source.read_bytes(), args.project, args.document)
    with destination.open("x", encoding="ascii", newline="\n") as stream:
        stream.write(canonical(package) + "\n")


if __name__ == "__main__":
    main()
