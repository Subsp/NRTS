"""Stable, line-addressable electrical records from native EasyEDA Pro archives."""
import io
import json
import sys
import zipfile
from pathlib import PurePosixPath


EXTENSIONS = {".epro", ".epro2"}
DOCUMENTS = {"BOARD", "SCH", "SCH_PAGE", "PCB"}
OWNER_FIELDS = {"SCH": ("board", "BOARD"), "SCH_PAGE": ("schematic", "SCH"), "PCB": ("board", "BOARD")}
FIELDS = {
    "META": ("title", "board", "schematic", "source", "zIndex"),
    "COMPONENT": ("partId", "x", "y", "rotation", "angle", "attrs"),
    "ATTR": ("parentId", "key", "value"),
    "WIRE": ("locked",),
    "LINE": ("lineGroup", "startX", "startY", "endX", "endY"),
    "TEXT": ("value", "x", "y"),
    "NET": ("differentialName",),
    "PAD_NET": ("padNet",),
    "PAD": ("num", "netName"),
    "STRING": ("value", "text"),
}


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029").replace("\x85","\\u0085")


def declared_revision(value, member, line, field):
    return {"value": value.strip(), "member": member, "recordLine": line, "field": field}


def design_node(kind, uid, title="", revisions=()):
    return {"kind": kind, "id": uid, "title": title if isinstance(title, str) else "",
            "revisions": list(revisions)}


def scope_for(key, nodes, owners, root, format):
    chain, visited = [], set()
    while key in nodes and key not in visited:
        visited.add(key)
        node = nodes[key]
        if key == root:
            chain.append({**node, "ownedBy": ""})
            return {"format": format, "chain": list(reversed(chain))}
        owner, field = owners.get(key, (root, "archive-member"))
        chain.append({**node, "ownedBy": field})
        key = owner
    return None


def page_revisions(attributes):
    # A library component's Version attribute is not a declared drawing revision.
    # Page title blocks contain @Page Name on the same parent record.
    titles = {parent for parent, key, value, _, _ in attributes if parent and key == "@Page Name" and value}
    return [declared_revision(value, member, line, "title-block.Version")
            for parent, key, value, member, line in attributes
            if parent in titles and key == "Version" and isinstance(value, str) and value.strip()]


def modern(z, members, root, project):
    docs = {}
    for member in members:
        doc = None
        with z.open(member) as stream:
            for n, line in enumerate(stream, 1):
                head, sep, payload = line.rstrip(b"\r\n").partition(b"||")
                if not sep:
                    if not line.strip():
                        continue
                    raise ValueError(f"{member}:{n} 记录格式无法识别")
                header = json.loads(head)
                kind = header["type"]
                payload = payload.removesuffix(b"|")
                if kind == "DOCHEAD":
                    meta = json.loads(payload)
                    typ, uid = meta["docType"], meta["uuid"]
                    client = meta.get("client", "")
                    doc = docs.setdefault((typ, uid), {"type": typ, "uid": uid, "rows": {}, "member":member}) if typ in DOCUMENTS else None
                    continue
                if doc is None or kind not in FIELDS and kind != "DELETE_DOC":
                    continue
                if kind == "LINE" and doc["type"] != "SCH_PAGE":
                    continue
                key = kind, header.get("id", "")
                rank = (-int(header.get("ticket", 0)), client)
                previous = doc["rows"].get(key)
                if previous is not None and rank > previous[0]:
                    continue
                body = json.loads(payload) if payload.strip() else None
                if body == "":
                    body = None
                if body is not None:
                    names = ("isDelete",) if kind == "DELETE_DOC" else FIELDS[kind]
                    body = {k:body[k] for k in names if body.get(k) not in (None, "", {})}
                if previous is not None and rank == previous[0] and previous[3] != body:
                    raise ValueError(f"{member}:{n} 相同 ticket 与 client 的记录冲突：{key}")
                doc["rows"][key] = (rank, member, n, body)

    nodes, owners = {root: project}, {}
    for key, doc in docs.items():
        metas = [row[3] for (k, _), row in doc["rows"].items() if k == "META" and row[3] is not None]
        doc["meta"] = metas[0] if metas else {}
        doc["deleted"] = any((row[3] or {}).get("isDelete") for (k, _), row in doc["rows"].items() if k=="DELETE_DOC")
        field, parent_kind = OWNER_FIELDS.get(doc["type"], ("", ""))
        target = doc["meta"].get(field)
        if target:
            owners[key] = ((parent_kind, target) if isinstance(target, str) else None, "META." + field)
        elif doc["type"] == "SCH_PAGE":
            owners[key] = (None, "META.schematic")
        if any(meta != doc["meta"] for meta in metas):
            owners[key] = (None, "ambiguous META")
        if not doc["deleted"]:
            attrs = [(body.get("parentId"), body.get("key"), body.get("value"), member, n)
                     for (kind, _), (_, member, n, body) in doc["rows"].items() if kind == "ATTR" and body]
            revisions = page_revisions(attrs) if doc["type"] == "SCH_PAGE" else []
            nodes[key] = design_node(doc["type"], doc["uid"], doc["meta"].get("title"), revisions)

    def active(key):
        while key in docs:
            if docs[key]["deleted"]:
                return False
            key = owners.get(key, (root, ""))[0]
        return True
    for key, doc in docs.items():
        if not active(key):
            continue
        scope = scope_for(key, nodes, owners, root, "epro2")
        yield f'{doc["member"]} | {doc["type"]} {doc["uid"]} | {compact(doc["meta"].get("title",""))}', scope
        designators = {}
        if doc["type"] == "PCB":
            for (kind, _), (_, member, n, fields) in doc["rows"].items():
                if kind=="ATTR" and fields and fields.get("key")=="Designator" and fields.get("parentId") and fields.get("value"):
                    designators[fields["parentId"]] = (member, n, fields["value"])
        for (kind, ident), (_, member, n, fields) in doc["rows"].items():
            if fields is None or kind=="DELETE_DOC":
                continue
            extra = ""
            if kind=="PAD_NET" and isinstance(ident,str) and ident.startswith("["):
                pin=json.loads(ident)
                if len(pin)>=3 and pin[1] in designators:
                    source,at,name = designators[pin[1]]
                    label = str(at) if source==member else f"{source}:{at}"
                    extra = f" | Designator@{label}={compact(name)} pin={compact(pin[2])}"
            yield f'{member}:{n} | {doc["uid"]} | {kind} {ident} {compact(fields)}{extra}', scope


def legacy(z, manifest, names, root, project):
    nodes, owners, members, headers = {root: project}, {}, {}, []
    for name, board in manifest.get("boards", {}).items():
        key = ("BOARD", name)
        nodes[key] = design_node(*key, title=name)
        headers.append(("project.json | BOARD " + compact([name, board]), key))
        if isinstance(board, dict):
            for field, kind in (("schematic", "SCH"), ("pcb", "PCB")):
                uid = board.get(field)
                if isinstance(uid, str) and uid:
                    child = (kind, uid)
                    owners[child] = (None, "ambiguous BOARD") if child in owners else (key, "boards." + field)

    def member_key(member, key):
        members[member] = None if member in members else key

    for uid, sch in manifest.get("schematics", {}).items():
        key = ("SCH", uid)
        nodes[key] = design_node(*key, title=sch.get("name", ""))
        for sheet in sch.get("sheets", []):
            number, page_uid = sheet.get("id"), sheet.get("uuid")
            sheet_key = ("SCH_PAGE", page_uid) if isinstance(page_uid, str) and page_uid else None
            if sheet_key is not None:
                if sheet_key in nodes:
                    owners[sheet_key] = (None, "ambiguous sheet UUID")
                else:
                    nodes[sheet_key] = design_node(*sheet_key, title=sheet.get("name", ""))
                    owners[sheet_key] = (key, "schematics.sheets")
                if type(number) in (str, int) and str(number) and "/" not in str(number):
                    member_key(f"SHEET/{uid}/{number}.esch", sheet_key)
            headers.append(("project.json | SHEET " + compact([uid, sch.get("name"), number, sheet.get("name")]), sheet_key))
    for uid, pcb in manifest.get("pcbs", {}).items():
        title = pcb.get("title") if isinstance(pcb, dict) else pcb
        key = ("PCB", uid)
        nodes[key] = design_node(*key, title=title)
        member_key(f"PCB/{uid}.epcb", key)
        headers.append(("project.json | PCB " + compact([uid, title]), key))
    for member, key in members.items():
        if key is None or key[0] != "SCH_PAGE" or member not in names:
            continue
        attrs = []
        with z.open(member) as stream:
            for n, line in enumerate(stream, 1):
                if line.lstrip().startswith(b'["ATTR"'):
                    row = json.loads(line)
                    if len(row) >= 5:
                        attrs.append((row[2], row[3], row[4], member, n))
        nodes[key]["revisions"] = page_revisions(attrs)
    for line, key in headers:
        yield line, scope_for(key, nodes, owners, root, "epro")
    for member in sorted(names):
        ext = PurePosixPath(member).suffix.lower()
        if ext not in {".esch", ".epcb"}:
            continue
        scope = scope_for(members.get(member), nodes, owners, root, "epro")
        yield member, scope
        designators = {}
        if ext == ".epcb":
            with z.open(member) as stream:
                for n, line in enumerate(stream, 1):
                    if not line.strip().startswith(b'["ATTR"'):
                        continue
                    row = json.loads(line)
                    if len(row)>8 and row[7]=="Designator" and row[8]:
                        designators[row[3]] = (n,row[8])
        with z.open(member) as stream:
            for n, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                if row[0] in FIELDS and (row[0] != "LINE" or ext == ".esch"):
                    extra = ""
                    if row[0]=="PAD_NET" and len(row)>3 and row[1] in designators:
                        at,name = designators[row[1]]
                        extra = f" | Designator@{at}={compact(name)} pin={compact(row[2])}"
                    yield f"{member}:{n} | {compact(row)}{extra}", scope


def design_records(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        manifest = "project2.json" if "project2.json" in names else "project.json"
        if manifest not in names:
            raise ValueError("没有嘉立创专业版工程清单")
        members = sorted(n for n in names if n.lower().endswith(".epru"))
        used = [manifest, *members] if manifest == "project2.json" else [manifest, *(n for n in names if n.lower().endswith((".esch",".epcb")))]
        if len(set(used)) != len(used) or sum(z.getinfo(n).file_size for n in used) > 768*1024*1024:
            raise ValueError("嘉立创工程包中存在重名的设计记录文件，或这些文件解压后的总大小超过读取上限")
        meta = json.loads(z.read(manifest))
        info = meta.get("config",meta)
        root = ("PROJECT", manifest)
        project = design_node(*root, title=info.get("title", ""))
        format = "epro2" if manifest == "project2.json" else "epro"
        yield (manifest + " | PROJECT " + compact({k:info[k] for k in ("title","editorVersion","description") if info.get(k)}),
               scope_for(root, {root: project}, {}, root, format))
        if manifest == "project2.json":
            if not members:
                raise ValueError("工程缺少 .epru 设计数据")
            yield from modern(z, members, root, project)
        else:
            yield from legacy(z, meta, names, root, project)


def design_lines(data):
    for line, _ in design_records(data):
        yield line


def design_snapshot(data):
    lines, scopes = [], []
    previous = None
    for number, (line, scope) in enumerate(design_records(data), 1):
        lines.append(line)
        if scope is not None:
            if scope is previous:
                scopes[-1]["end"] = number
            else:
                scopes.append({"start": number, "end": number, "scope": scope})
        previous = scope
    return lines, scopes


def range_context(scopes, start, end):
    return [{"start": max(row["start"], start), "end": min(row["end"], end), "scope": row["scope"]}
            for row in scopes if row["start"] <= end and start <= row["end"]]


if __name__ == "__main__":
    # The desktop and model use this same projection. Input is the exact bytes the desktop hashed.
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    try:
        raw = sys.stdin.buffer.read()
        if len(sys.argv) == 4 and sys.argv[1] == "--knowledge-window":
            from itertools import islice
            start, end = map(int, sys.argv[2:])
            if not 1 <= start <= end <= start + 119:
                raise ValueError("无效的证据行范围")
            selected = list(islice(design_lines(raw), start - 1, end))
            if len(selected) != end - start + 1:
                print(compact({"error": "out_of_range"}))
            elif sum(len(line) for line in selected) + len(selected) - 1 > 262144:
                print(compact({"error": "window_too_large"}))
            else:
                print(compact({"text": "\n".join(selected)}))
            sys.exit(0)
        elif sys.argv[1:] == ["--scoped"]:
            lines, scopes = design_snapshot(raw)
            print(compact(scopes))
        else:
            lines = design_lines(raw)
        for line in lines:
            print(line)
    except Exception as exc:
        sys.exit("嘉立创工程读取失败：" + str(exc))
