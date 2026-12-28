"""Strict reader for the NRTS D00_Review projection grammar, not a general SysML parser.

Source comments locate the original occurrences. The endpoints, physical owners,
scope and full membership of every represented network are checked independently.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import re

from .board_records import Native, digest, require

_NAME = r"[A-Za-z_][A-Za-z_0-9]*"
_PATH = rf"{_NAME}\.{_NAME}\.{_NAME}"
_HEADER = re.compile(r"// [^\r\n|]+\.epro2 \| SHA256 ([a-f0-9]{64})")
_TAG = re.compile(rf"// nrts-id: ({_NAME})(?: \| .*)?")
_DEF = re.compile(rf"(part|port) def ({_NAME});")
_PART = re.compile(rf"(part|port) ({_NAME}) : D00_Review::({_NAME})\s*([;{{])")
_EDGE = re.compile(rf"connection ({_NAME}) connect ({_PATH}) to ({_PATH});")


def _identifier(name: str) -> str:
    return re.sub("[^a-zA-Z0-9_]", "_", name)


def _record(note: str, kind: str) -> int:
    values = re.findall(rf"\| {kind} @([0-9]{{1,8}})(?: |$)", note)
    require(len(values) == 1, f"模型缺少唯一的 {kind} 原件行号")
    return int(values[0])


@dataclass(frozen=True, slots=True)
class Link:
    line: int
    name: str
    board: str
    net: str
    net_record: int
    records: tuple[int, ...]


class Projection:
    def __init__(self, model: bytes, source: Native):
        require(type(model) is bytes and 0 < len(model) <= 8 * 1024**2, "模型为空或超过审阅副本大小限制")
        try:
            text = model.decode("utf-8")
        except UnicodeError as exc:
            raise ValueError("模型应为 UTF-8 编码的 D00.sysml") from exc
        self.sha = digest(model)
        self.source = source
        self.lines = text.splitlines(keepends=True)
        require(3 < len(self.lines) <= 120_000 and all(len(s) <= 32_768 for s in self.lines),
                "模型的行数或单行长度超出读取范围")
        header = _HEADER.fullmatch(self.lines[0].removeprefix("\ufeff").strip())
        require(header is not None, "缺少电路原件摘要，需要 D00.sysml 审阅模型")
        require(header[1] == source.sha, "原件摘要与模型首行不符，请使用同一版本的电路原件及审阅模型")
        require(self.lines[1].strip() == "package D00_Review {" and self.lines[-1].strip() == "}",
                "只支持含 D00_Review 包和原件来源注释的审阅模型")
        self.links: dict[int, Link] = {}
        self.paths: dict[int, str] = {}
        self.by_record: dict[int, Link] = {}
        self._pin_path = {}
        self._tap_path = {}
        self._used_taps = set()
        self._nets = defaultdict(set)
        self._types = {}
        self._declared = set()
        self._scopes = set()
        self._scope = None
        self._part = None
        fixed = self.lines.copy()
        fixed[0] = fixed[0].replace("| SHA256 " + source.sha, "| SHA256 " + "0" * 64, 1)
        note = ""
        for number, raw in enumerate(self.lines[2:-1], 3):
            line = raw.strip()
            if not line:
                continue
            if line.startswith("//"):
                require(not note and _TAG.fullmatch(line), f"模型第 {number} 行不是完整来源注释")
                note = line
                continue
            if line == "}":
                require(not note and self._scope, f"模型第 {number} 行有孤立结束标记")
                if self._part:
                    self._part = None
                else:
                    self._scope = None
                continue
            tag = _TAG.fullmatch(note)
            require(tag, f"模型第 {number} 行缺少来源标识")
            if match := _DEF.fullmatch(line):
                require(not self._scope and match[2] not in self._types, "模型类型声明重复或层次不正确")
                self._types[match[2]] = match[1]
            elif match := _PART.fullmatch(line):
                self._declaration(match.groups(), tag[1], note)
            elif match := _EDGE.fullmatch(line):
                self._connection(number, match.groups(), tag[1], note)
                link = self.links[number]
                if len(link.records) == 2:
                    for path in match.groups()[1:]:
                        fixed[number-1] = fixed[number-1].replace(path, path.rsplit(".", 1)[0] + ".Pin")
            else:
                raise ValueError(f"模型第 {number} 行超出受支持的 D00 审阅语法")
            note = ""
        require(not note and not self._scope and self.links, "模型声明未闭合或没有可追踪连接")
        require(set(self.paths) == set(self.by_record) and self._used_taps == set(self._tap_path),
                "模型包含未连接或重复连接的端子")
        for row, members in self._nets.items():
            uid, name = source.nets[row]
            require(members == source.layouts[uid].members[name], f"网络第 {row} 行的归网成员缺失或重复")
        self.signature = digest("".join(fixed).encode())

    def _declaration(self, parts, tag: str, note: str) -> None:
        kind, name, typ, end = parts
        require(self._types.get(typ) == kind, "审阅类型缺少对应的部件或端口定义")
        full = ((self._part or self._scope or ("",))[0], name)
        require(full not in self._declared, "模型同一作用域内出现重复名称")
        self._declared.add(full)
        if not self._scope:
            require(kind == "part" and end == "{" and name.startswith("Scope_"), "模型版图层次不正确")
            ref = re.search(r"\| (PCB|BOARD) ([0-9a-fA-F-]+)$", note)
            require(ref, "缺少版图归属声明")
            candidates = [s for s in self.source.layouts.values()
                          if (s.key if ref[1] == "PCB" else s.parent) == ref[2]]
            require(len(candidates) == 1, "版图作用域不唯一，无法可靠绑定")
            scope = candidates[0]
            require(scope.key not in self._scopes and name == f"Scope_{_identifier(scope.name)}_{tag}",
                    "版图名或原件归属与模型不符")
            require(typ == ("DesignScope" if scope.parent else "UnplacedScope"), "版图装配归属不一致")
            self._scopes.add(scope.key)
            self._scope = name, scope
            return
        parent, scope = self._scope
        if not self._part:
            require(kind == "part", "模型端口缺少所属器件")
            if name.startswith("Net_"):
                net_row = _record(note, "NET")
                uid, net = self._net(net_row)
                require(uid == scope.key and typ == "SharedElectricalNet" and end == "{"
                        and name == f"Net_{_identifier(net)}_{tag}", "多端网来源与模型不一致")
                self._part = parent + "." + name, "net", net_row
            else:
                require(name.startswith("Ref_") and name.endswith("_" + tag) and typ.startswith("Type_"),
                        "器件声明与来源标识不一致")
                refs = re.findall(r"\bPCB ([\w-]+) record (\S+) @(\d{1,8})(?: |$)", note)
                if not refs:
                    require(end == ";" and "SCH_PAGE " in note and "PCB " not in note,
                            "带端子的器件缺少原生版图身份")
                    return
                require(len(refs) == 1, "器件声明无法唯一回指版图对象")
                uid, component, num = refs[0]
                ref = scope.designators.get(component)
                require(uid == scope.key and scope.component_lines.get(component) == int(num)
                        and ref and name == f"Ref_{_identifier(ref)}_{tag}", f"器件来源与第 {num} 行不一致")
                if end == "{":
                    self._part = parent + "." + name, "component", component
            return
        path, owner, record = self._part
        require(kind == "port" and typ == "DesignTerminal" and end == ";", "模型端子声明层次错误")
        path += "." + name
        if owner == "net":
            require(name.startswith("Tap_") and tag == "TAP" + name[4:], "多端网分支标识不一致")
            self._tap_path[path] = record
        else:
            row = _record(note, "PAD_NET")
            pad = scope.pads.get(row)
            require(pad and pad.net and pad.component == record and row not in self.paths
                    and name == f"Pin_{_identifier(pad.terminal)}_{tag}", f"模型端子与原件第 {row} 行身份不符")
            self.paths[row] = path
            self._pin_path[path] = row

    def _net(self, row: int) -> tuple[str, str]:
        require(row in self.source.nets, f"模型引用的网络记录 {row} 不存在")
        return self.source.nets[row]

    def _connection(self, number: int, parts, tag: str, note: str) -> None:
        name, left, right = parts
        require(not self._scope and ("", name) not in self._declared, "连接作用域或名称不明确")
        self._declared.add(("", name))
        net_row = _record(note, "NET")
        uid, net = self._net(net_row)
        if name.startswith("Attach_"):
            row = _record(note, "PAD_NET")
            pin_tag = left.rsplit("_", 1)[-1]
            require(self._pin_path.get(left) == row and self._tap_path.get(right) == net_row
                    and right.endswith(".Tap_" + pin_tag) and right not in self._used_taps
                    and name == "Attach_" + pin_tag and tag == "L" + pin_tag,
                    f"模型第 {number} 行的多端网分支无法追溯")
            self._used_taps.add(right)
            rows = (row,)
        else:
            require(left in self._pin_path and right in self._pin_path and left != right
                    and name == f"Net_{_identifier(net)}_{tag}" and len(self.source.layouts[uid].members[net]) == 2,
                    f"模型第 {number} 行的双端连接不完整")
            rows = self._pin_path[left], self._pin_path[right]
        link = Link(number, name, uid, net, net_row, rows)
        for row in rows:
            pad = self.source.pads[row]
            require(row not in self.by_record and (pad.board, pad.net) == (uid, net),
                    f"第 {number} 行的端点与原件第 {row} 行归网不一致")
            self._nets[net_row].add(row)
            self.by_record[row] = link
        self.links[number] = link

    def exchange(self, first: int, second: int, next_sha: str) -> bytes:
        return self.exchange_many([(first, second)], next_sha)

    def exchange_many(self, pairs: list[tuple[int, int]], next_sha: str) -> bytes:
        """Apply a disjoint set of swaps to one snapshot, binding only the final archive."""
        require(pairs and re.fullmatch("[a-f0-9]{64}", next_sha), "缺少端点变更或配套原件摘要")
        result = self.lines.copy()
        edited = set()
        for first, second in pairs:
            require(first in self.by_record and second in self.by_record, "端点缺少模型连接")
            for old, new in ((first, second), (second, first)):
                i = self.by_record[old].line - 1
                require(i not in edited and self.lines[i].count(self.paths[old]) == 1, "端点或目标行重复")
                result[i] = self.lines[i].replace(self.paths[old], self.paths[new], 1)
                edited.add(i)
        result[0] = result[0].replace("| SHA256 " + self.source.sha, "| SHA256 " + next_sha, 1)
        return "".join(result).encode("utf-8")
