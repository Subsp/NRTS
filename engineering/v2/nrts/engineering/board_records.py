"""EasyEDA Pro modern record stream subset for local D00 candidate previews.

Adapted from this project's 智能体/native_facts.py and 智能体/easyeda.py
(ffc77f4, read_modern and emit_pcb). This independent subset accepts only a
single, unambiguous, current .epru stream. It never opens a filesystem path.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from io import BytesIO
import json
import re
import zipfile
import zlib


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def _unique(pairs: list) -> dict:
    result = {}
    for name, value in pairs:
        require(name not in result, "原件存在重复字段，不能确定有效记录")
        result[name] = value
    return result


def _invalid_number(_):
    raise ValueError("原件存在无效数字")


def _json(raw):
    try:
        return json.loads(raw, object_pairs_hook=_unique, parse_constant=_invalid_number)
    except (json.JSONDecodeError, UnicodeError, RecursionError, TypeError) as exc:
        raise ValueError("电路归档记录不是有效的结构化数据") from exc


def _identity(raw: str, kind: str, length: int) -> list:
    parts = _json(raw)
    require(isinstance(parts, list) and len(parts) == length and parts[0] == kind
            and all(type(p) is str for p in parts), "电路归档缺少完整对象身份")
    return parts[1:]


@dataclass(frozen=True, slots=True)
class Pad:
    line: int
    board: str
    component: str
    terminal: str
    native_id: str
    net: str
    span: tuple[int, int] | None

    @property
    def identity(self) -> tuple[str, str, str]:
        return self.board, self.component, self.native_id


@dataclass(slots=True)
class Layout:
    key: str
    name: str = ""
    title: str = ""
    parent: str = ""
    component_lines: dict[str, int] = field(default_factory=dict)
    designators: dict[str, str] = field(default_factory=dict)
    nets: dict[str, int] = field(default_factory=dict)
    pads: dict[int, Pad] = field(default_factory=dict)
    members: dict[str, set[int]] = field(default_factory=lambda: defaultdict(set))
    routes: dict[str, dict[str, list[int]]] = field(default_factory=dict)


@dataclass(slots=True)
class Native:
    data: bytes
    member: str
    stream: bytes
    layouts: dict[str, Layout]
    nets: dict[int, tuple[str, str]]
    pads: dict[int, Pad]
    signature: str
    sha: str

    def changed(self, records: tuple[int, int]) -> bytes:
        """Exchange just the two existing JSON string tokens, preserving all other raw fields."""
        return self.changed_pairs([records])

    def changed_pairs(self, pairs: list[tuple[int, int]]) -> bytes:
        """Read all token spans against the same bytes, then repack the archive once."""
        raw = self.stream
        edits = []
        for first, second in pairs:
            require(first in self.pads and second in self.pads, "缺少待交换的归网记录")
            left, right = self.pads[first], self.pads[second]
            require(left.span is not None and right.span is not None, "只支持具备明确归网记录的器件端子")
            require(left.board == right.board and left.component == right.component and left.net != right.net,
                    "只能对调同一版图同一器件上的两条不同网络")
            a, b = left.span
            c, d = right.span
            edits.extend(((a, b, raw[c:d]), (c, d, raw[a:b])))
        require(edits, "请选择待交换的归网记录")
        cursor = 0
        chunks = []
        for start, end, token in sorted(edits):
            require(cursor <= start < end <= len(raw), "原始归网记录定位不完整或重复")
            chunks.extend((raw[cursor:start], token))
            cursor = end
        chunks.append(raw[cursor:])
        replacement = b"".join(chunks)
        target = BytesIO()
        with zipfile.ZipFile(BytesIO(self.data)) as source, zipfile.ZipFile(target, "w") as dest:
            dest.comment = source.comment
            for entry in source.infolist():
                content = replacement if entry.filename == self.member else source.read(entry)
                dest.writestr(entry, content)
        return target.getvalue()


# Only match one top-level field value. The rewritten stream is re-parsed and
# reconciled before any bytes are released to the caller.
_NET_VALUE = re.compile(rb'"padNet"\s*:\s*("(?:[^"\\]|\\.)*")')
_ID = re.compile(r"(?:[0-9A-Fa-f]{16}|[0-9A-Fa-f]{32}|[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12})")
_ROUTING = {"LINE", "ARC", "VIA"}
_KINDS = {"META", "DELETE_DOC", "COMPONENT", "ATTR", "NET", "PAD_NET", "PAD"} | _ROUTING


def _safe_text(value, what: str) -> str:
    require(isinstance(value, str) and len(value) <= 512 and (not value or value.isprintable()), what)
    return value


def _scan(data: bytes, member: str, stream: bytes, extra: list) -> Native:
    layouts = {}
    parents = {}
    scope = None
    uid = ""
    doc = ""
    identities = set()
    seen_records = set()
    seen_documents = set()
    nets, pads = {}, {}
    offset = 0
    fixed = sha256()
    source = memoryview(stream)
    cursor = 0
    for line, raw in enumerate(BytesIO(stream), 1):
        start = offset
        offset += len(raw)
        require(line <= 250_000 and len(raw) <= 2_097_152, "电路记录超出候选预览的读取范围")
        if not raw.strip():
            continue
        head, sep, body = raw.rstrip(b"\r\n").partition(b"||")
        require(sep and (body.endswith(b"|") or offset == len(stream)), f"电路原件第 {line} 行分隔符不完整")
        body = body.removesuffix(b"|")
        header = _json(head)
        require(isinstance(header, dict) and isinstance(header.get("type"), str), "电路记录头不完整")
        kind = header["type"]
        if kind == "DOCHEAD":
            info = _json(body)
            require(isinstance(info, dict), "文档头不完整")
            doc = info.get("docType")
            scope = None
            if doc not in ("BOARD", "PCB"):
                continue
            uid = info.get("uuid")
            require(isinstance(uid, str) and _ID.fullmatch(uid), "原件中的版图身份无效")
            require((doc, uid) not in seen_documents, "存在多段版图修订，请先生成已归并的原件快照")
            seen_documents.add((doc, uid))
            if doc == "PCB":
                scope = layouts[uid] = Layout(uid)
            else:
                parents[uid] = ""
            continue
        if doc not in ("PCB", "BOARD") or kind not in _KINDS:
            continue
        if doc == "BOARD" and kind not in ("META", "DELETE_DOC"):
            continue
        record = header.get("id")
        require(isinstance(record, str) and bool(record), f"第 {line} 行原生标识缺失")
        ticket = header.get("ticket", 0)
        require(type(ticket) is int and 0 <= ticket < 2**63, "原件编辑序号不明确")
        slot = (doc, uid, kind, "" if kind == "META" else record)
        require(slot not in seen_records, "同一对象含多条修订，不能直接修改历史记录")
        seen_records.add(slot)
        obj = _json(body) if body.strip() else None
        require(isinstance(obj, dict), "原件含空记录或删除记录，需重新生成审阅快照")
        if kind == "DELETE_DOC":
            require(not obj.get("isDelete"), "版图已被删除")
        elif kind == "META":
            title = _safe_text(obj.get("title", ""), "版图标题格式不支持")
            if scope is None:
                parents[uid] = title
            else:
                scope.title = title
                scope.parent = _safe_text(obj.get("board", ""), "版图的父项标识不明确")
        elif kind == "COMPONENT":
            scope.component_lines[record] = line
        elif kind == "ATTR" and obj.get("key") == "Designator":
            key = _safe_text(obj.get("parentId", ""), "器件位号缺少所属对象")
            name = _safe_text(obj.get("value", ""), "器件位号不支持")
            require(not key or not name or scope.designators.setdefault(key, name) == name,
                    "器件位号冲突，不能追溯端子")
        elif kind == "NET":
            (name,) = _identity(record, "NET", 2)
            if name:
                _safe_text(name, "网络名不支持")
                require(name not in scope.nets, "同一版图内的网络身份不唯一")
                scope.nets[name] = line
                nets[line] = (uid, name)
        elif kind in _ROUTING:
            # Record association only. A net name on an item is not proof of
            # layer connectivity or contact with any particular pad.
            name = _safe_text(obj.get("netName", ""), "布线记录的网络名不明确")
            if name:
                scope.routes.setdefault(name, {}).setdefault(kind, []).append(line)
        elif kind in ("PAD_NET", "PAD"):
            span = None
            if kind == "PAD_NET":
                placement, pin, pad_id = _identity(record, "PAD_NET", 4)
                require(placement and pad_id, "归网记录中的器件或焊盘标识为空")
                net = _safe_text(obj.get("padNet", ""), "焊盘网络名不明确")
                if net:
                    matches = list(_NET_VALUE.finditer(body))
                    require(len(matches) == 1 and _json(matches[0][1]) == net,
                            f"第 {line} 行归网字段不能安全定位")
                    a, b = matches[0].span(1)
                    base = start + len(head) + len(sep)
                    span = (base + a, base + b)
                    fixed.update(source[cursor:span[0]])
                    fixed.update(b'""')
                    cursor = span[1]
            else:
                placement, pin, pad_id = "", str(obj.get("num", "")), record
                net = _safe_text(obj.get("netName", ""), "独立焊盘的网络名不明确")
            pad = Pad(line, uid, placement, pin, pad_id, net, span)
            require(pad.identity not in identities, "焊盘实体有多条归网声明")
            identities.add(pad.identity)
            pads[line] = scope.pads[line] = pad
            if net:
                scope.members[net].add(line)
    fixed.update(source[cursor:])
    require(layouts and pads and nets, "原件没有可核对的版图与焊盘网络")
    for layout in layouts.values():
        require(set(layout.members) <= set(layout.nets), "原件有未解析的焊盘网络")
        require(all(not p.component or p.component in layout.component_lines for p in layout.pads.values()),
                "原件有无法定位器件的焊盘")
        require(not layout.parent or layout.parent in parents, "版图声明的所属板卡不存在")
        layout.name = parents.get(layout.parent) or layout.title or layout.key
    signature = digest(json.dumps([member, fixed.hexdigest(), extra], ensure_ascii=True).encode())
    return Native(data, member, stream, layouts, nets, pads, signature, digest(data))


def read_native(data: bytes) -> Native:
    """Read in memory only. Never extract archive paths, follow links or accept ambiguous duplicate names."""
    require(type(data) is bytes and 0 < len(data) <= 32 * 1024**2, "电路原件为空、格式错误或超过 32 兆字节")
    try:
        with zipfile.ZipFile(BytesIO(data)) as z:
            entries = z.infolist()
            require(1 <= len(entries) <= 1024, "原件成员数量不支持")
            names = set()
            expanded = 0
            for info in entries:
                name = info.filename
                original = info.orig_filename
                require(original == name and name and "\\" not in name and ":" not in name
                        and all(p not in ("", ".", "..") for p in name.removesuffix("/").split("/")),
                        "原件成员名不规范")
                require(name.casefold() not in names, "原件归档含重复成员")
                names.add(name.casefold())
                require(not info.flag_bits & 1 and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                        "原件加密或使用未支持的压缩格式")
                expanded += info.file_size
                require(expanded <= 64 * 1024**2, "原件展开后超过 64 兆字节读取限制")
            member_names = [x.filename for x in entries if x.filename.lower().endswith(".epru")]
            require("project2.json" in z.namelist() and len(member_names) == 1,
                    "需要含单一记录流的 EasyEDA Pro 二代电路归档")
            member = member_names[0]
            require(z.getinfo("project2.json").file_size <= 2 * 1024**2, "归档清单超出预览限制")
            require(isinstance(_json(z.read("project2.json")), dict), "归档缺少项目清单")
            extra = [(x.filename, digest(z.read(x))) for x in entries if x.filename != member]
            if z.comment:
                extra.append(("", digest(z.comment)))
            return _scan(data, member, z.read(member), extra)
    except (zipfile.BadZipFile, EOFError, OSError, NotImplementedError, zlib.error) as exc:
        raise ValueError("电路归档不完整、损坏或压缩方式不支持") from exc
