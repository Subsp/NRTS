"""Stable, line-addressable electrical records from native EasyEDA Pro archives."""
import io
import json
import sys
import zipfile
from pathlib import PurePosixPath


EXTENSIONS = {".epro", ".epro2"}
DOCUMENTS = {"BOARD", "SCH", "SCH_PAGE", "PCB"}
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


def modern(z, members):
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

    by_id = {doc["uid"]: doc for doc in docs.values()}
    for doc in docs.values():
        doc["meta"] = next((row[3] or {} for (k, _), row in doc["rows"].items() if k=="META"), {})
        doc["deleted"] = any((row[3] or {}).get("isDelete") for (k, _), row in doc["rows"].items() if k=="DELETE_DOC")
    def active(doc):
        visited = set()
        while doc:
            if doc["deleted"] or doc["uid"] in visited:
                return False
            visited.add(doc["uid"])
            doc = by_id.get(doc["meta"].get("schematic") or doc["meta"].get("board"))
        return True
    for doc in docs.values():
        if not active(doc):
            continue
        yield f'{doc["member"]} | {doc["type"]} {doc["uid"]} | {compact(doc["meta"].get("title",""))}'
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
            yield f'{member}:{n} | {doc["uid"]} | {kind} {ident} {compact(fields)}{extra}'


def legacy(z, manifest, names):
    for name, board in manifest.get("boards", {}).items():
        yield "project.json | BOARD " + compact([name, board])
    for uid, sch in manifest.get("schematics", {}).items():
        for sheet in sch.get("sheets", []):
            yield "project.json | SHEET " + compact([uid, sch.get("name"), sheet.get("id"), sheet.get("name")])
    for uid, pcb in manifest.get("pcbs", {}).items():
        yield "project.json | PCB " + compact([uid, pcb.get("title") if isinstance(pcb,dict) else pcb])
    for member in sorted(names):
        ext = PurePosixPath(member).suffix.lower()
        if ext not in {".esch", ".epcb"}:
            continue
        yield member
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
                    yield f"{member}:{n} | {compact(row)}{extra}"


def design_lines(data):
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
        yield manifest + " | PROJECT " + compact({k:info[k] for k in ("title","editorVersion","description") if info.get(k)})
        if manifest == "project2.json":
            if not members:
                raise ValueError("工程缺少 .epru 设计数据")
            yield from modern(z, members)
        else:
            yield from legacy(z, meta, names)


if __name__ == "__main__":
    from native_input import read_input
    # The desktop and model use this same projection. Input is the exact bytes the desktop hashed.
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    try:
        for line in design_lines(read_input()):
            print(line)
    except Exception as exc:
        sys.exit("嘉立创工程读取失败：" + str(exc))
