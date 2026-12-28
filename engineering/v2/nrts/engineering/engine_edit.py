"""Tiny lexical boundary for an already resolved OpenSysML value.

No model declarations, names, types or relations are inferred by pattern matching.
The engine's own value metaclass and declaration span are mandatory.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re

from .engine_io import Document


NUMBER = re.compile(rb'[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')
QUOTED = re.compile(rb"""//\*.*?\*/|//[^\r\n]*|/\*.*?\*/|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*" """,re.DOTALL | re.VERBOSE)
ASSIGN = re.compile(rb'(?<![=<>!])=(?!=)')
INTEGER_TYPES = {'Integer','Natural','PositiveInteger','NonnegativeInteger','NonNegativeInteger',
                 'UnlimitedNatural','Positive','Nonnegative'}


@dataclass(frozen=True, slots=True)
class Slot:
    file: str
    begin: int
    end: int
    value: str
    unit: str
    type_name: str


def _mask(text: bytes) -> bytes:
    # Comments are ignorable, quoted names and strings are NOT whitespace.
    return QUOTED.sub(lambda m:(b' ' if m[0].startswith(b'/') else b'Q')*len(m[0]),text)


def locate(document: Document, loc: tuple[int,int,int,int], kind: str, operator: str,
           value_text: str, type_name: str) -> Slot | None:
    if kind not in ('LiteralInteger','LiteralRational','LiteralReal') and not (
            kind=='OperatorExpression' and operator in ('[','+','-')):
        return None
    try:
        start = document.offset(*loc[:2])
        finish = document.offset(*loc[2:])
    except ValueError:
        return None
    if finish<=start:
        return None
    raw = document.utf8[start:finish]
    clean = _mask(raw)
    # A declaration may contain documentation or nested declarations after
    # the opening brace. Their literals are never part of this initializer.
    header = re.split(rb'[;{}]',clean,maxsplit=1)[0]
    assignments = list(ASSIGN.finditer(header))
    if not assignments:
        # SysML permits "default 5" in addition to "default = 5".
        assignments=list(re.finditer(rb'\bdefault\b',header))
    if len(assignments)!=1:
        return None
    i = assignments[0].end()
    while i<len(header) and header[i:i+1].isspace():
        i+=1
    token = NUMBER.match(header,i)
    if token is None:
        return None
    tail = header[token.end():].strip()
    unit = ''
    if tail:
        if not (tail.startswith(b'[') and tail.endswith(b']') and
                tail.count(b'[')==tail.count(b']')==1):
            return None
        lo = header.find(b'[',token.end()) + 1
        hi = header.rfind(b']')
        try:
            unit = raw[lo:hi].decode('utf-8').strip()
        except UnicodeError:
            return None
        if not unit:
            return None
    # Check that this is the value the upstream mapper attached, not e.g.
    # an identical-looking literal in a string or in an adjacent declaration.
    if not value_text:
        return None
    origin = _mask(value_text.encode('utf-8')).strip()
    matched = NUMBER.match(origin)
    if not matched or matched[0]!=token[0]:
        return None
    if origin[matched.end():].strip()!=tail:
        return None
    if operator=='[' and not unit:
        return None
    return Slot(document.name,start+token.start(),start+token.end(),token[0].decode('ascii'),unit,type_name)


def replacement(value: str, slot: Slot) -> bytes:
    if not isinstance(value,str) or len(value)>256 or not value.isascii():
        raise ValueError('请输入单个有限数值，不得附带单位、表达式或注释')
    raw=value.encode('ascii')
    if not NUMBER.fullmatch(raw):
        raise ValueError('只能替换数值字面量，不得附带单位、表达式或注释')
    try:
        number = Decimal(value)
    except (InvalidOperation,ValueError) as exc:
        raise ValueError('无法解析新数值') from exc
    if not number.is_finite() or abs(number.as_tuple().exponent)>4096:
        raise ValueError('数值超出允许范围')
    name = slot.type_name.rsplit('::',1)[-1]
    if name in INTEGER_TYPES and not re.fullmatch(r'[+-]?[0-9]+',value):
        raise ValueError('该属性为整数类型，请输入整数字面量')
    if name in ('Natural','UnlimitedNatural','Nonnegative','NonnegativeInteger','NonNegativeInteger') and number<0:
        raise ValueError('该属性不能为负数')
    if name in ('Positive','PositiveInteger') and number<=0:
        raise ValueError('该属性必须为正数')
    return raw


def apply_edits(docs: dict[str, Document], slots: dict[str, Slot], changes: dict[str,str],
                expected: dict[str,str] | None) -> dict[str,bytes]:
    if not isinstance(changes,dict) or not changes:
        raise ValueError('请给出非空的参数修改表')
    if expected is not None:
        if not isinstance(expected,dict) or not changes.keys()<=expected.keys():
            raise ValueError('预期值必须覆盖每个待修改参数')
        for name,old in expected.items():
            if name not in slots or not isinstance(old,str) or slots[name].value!=old:
                raise ValueError('参数不存在、不可编辑或预期值已变化，请重新读取模型')
    ranges: dict[str,list[tuple[Slot,bytes]]] = {}
    for name,value in changes.items():
        slot = slots.get(name)
        if slot is None:
            raise ValueError('参数缺失、限定名不唯一或不是可安全替换的数值常量')
        ranges.setdefault(slot.file,[]).append((slot,replacement(value,slot)))
    out = {}
    for name,doc in docs.items():
        parts = []
        cursor = 0
        for slot,value in sorted(ranges.get(name,()),key=lambda item:item[0].begin):
            if (slot.begin<cursor or slot.end<=slot.begin or
                    doc.utf8[slot.begin:slot.end]!=slot.value.encode('ascii')):
                raise ValueError('参数位置冲突或与原文不一致')
            parts.extend((doc.utf8[cursor:slot.begin],value))
            cursor = slot.end
        parts.append(doc.utf8[cursor:])
        out[doc.original]=doc.encode(b''.join(parts))
    return out

