"""Deterministic import of an explicit, single-scope register, with immutable source bytes.

Only the source set supplied by the caller is read. The normal Desk inspection and creation
paths still parse the resulting model with both compilers before it becomes a project.
"""
from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from decimal import Decimal

from .. import ratings, schedule
from ..kernel import Problem, UNITS, digest, packed
from .vault import demand, safe_set

MODEL = 'Register.sysml'
INDEX = 'register-index.json'
PACKAGE = 'Register'
MAX_ROWS = 3000     # Same bounded planning size as the original register assembler.
MAX_DEPTH = 14
MAX_RULES = 60      # The model policy limit. Never truncate the checked pairs.

_ALLOWED = {
    'equipment': {'object_id', 'parent_id', 'name', 'model', 'manufacturer',
                  'component_revision', 'quantity', 'property', 'value', 'unit'},
    'connection': {'connection_id', 'from_id', 'from_port', 'to_id', 'to_port', 'kind',
                   'domain', 'item', 'circuit', 'from_role', 'to_role', *schedule.END_LABELS},
    'parameter': {'object_id', 'terminal', 'connection_id', 'property', 'value', 'unit'},
}
_ERRORS = {
    'schedule.columns': '列名重复、别名冲突或表头过长',
    'schedule.schema': '表头不完整或混用了多类表头',
    'context': '缺少系统编号、设计版本或构型',
    'operating_scope': '缺少工况或依据类型',
    'literal': '文字含不支持的字符或长度超过 80',
    'malformed': '存在多余列、过长单元格或公式',
    'mixed_columns': '同一张表混用了设备、接线或参数字段',
    'identity': '缺少设备编码或名称',
    'cycle': '设备的父级指向自身',
    'quantity': '设备行只能表示一个明确实例，请逐台列出',
    'quantity_value': '设备属性必须具有参数名、数值和受支持的单位',
    'relation': '关系类型或传输内容不正确',
    'endpoint': '接线缺少两端设备编码、端口或连接编号',
    'internal': '仅内部通路可在同设备不同端口间连接',
    'domain': '未识别的接线维度',
    'circuit': '回路类型、用途或所在领域不匹配',
    'terminal_circuit': '同一端子的回路用途或载荷冲突',
    'parameter_owner': '参数指向未知端点、未知回路或不匹配的用途',
    'parameter_target': '参数必须明确指向一个设备端口或一条适用的接线',
    'parameter_role': '参数名不在可核实的参数词表内',
    'parameter_unit': '参数单位与声明用途不符',
    'parameter_value': '参数数值格式或取值范围不正确',
    'parameter_conflict': '同一目标的参数数值或单位冲突',
}
# The two declared roles and a *direct* connection are the evidence for a comparison.
# No traversal, unit conversion, guessed source/load, or inference from name similarity.
_PAIRS = {
    'Electrical': ('voltageDelivered', 'voltageLimit'),
    'Fluid': ('pressureDelivered', 'pressureLimit'),
    'Software': ('dataBits', 'acceptedBits'),
    'Data': ('dataBits', 'acceptedBits'),
}


def _location(entry):
    return f'{entry[0]} 第 {entry[1]} 行'


def _at(entries, reason):
    # When two identical citations precede a conflicting third one, report the
    # conflicting pair so the operator can find the offending source cell.
    if reason == 'parameter_conflict' and len(entries) > 2:
        def quantity(entry):
            f = entry[2]['fields']
            return f['value'], f['unit']
        first = entries[0]
        other = next((entry for entry in entries[1:] if quantity(entry) != quantity(first)), entries[1])
        entries = [first, other]
    where = '、'.join(_location(e) for e in entries[:2])
    raise ValueError(f'{where}，{_ERRORS.get(reason, reason)}。')


def _read(name, blob, budget):
    try:
        text = blob.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ValueError(f'{name} 需要使用 UTF-8 编码，可带字节序标记。') from exc
    demand('\0' not in text, f'{name} 含空字符。')
    table, lines = [], []
    reader = csv.reader(io.StringIO(text, newline=''), strict=True)
    try:
        while True:
            start = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                break
            demand(start == reader.line_num, f'{name} 第 {start} 行包含跨行单元格，请改为单行。')
            if not cells or not any(cells):
                continue
            if table:
                demand(len(cells) == len(table[0]), f'{name} 第 {start} 行列数与表头不一致。')
                demand(len(table) <= budget, f'单次登记最多处理 {MAX_ROWS} 条非空数据行。')
            else:
                demand(len(cells) <= 96, f'{name} 列数超过 96。')
            table.append(cells)
            lines.append(start)
    except csv.Error as exc:
        raise ValueError(f'{name} 第 {start} 行无法按逗号分隔表读取，请检查引号与列。') from exc
    demand(len(table) > 1, f'{name} 没有表头或有效数据行。')
    try:
        result = schedule.extract(name, table)
    except Problem as exc:
        raise ValueError(f'{name} 第 {lines[0]} 行，{_ERRORS.get(exc.code, "表头不符合登记格式")}。') from exc
    demand(result is not None, f'{name} 第 {lines[0]} 行，未识别设备、接线或参数表头。')
    claims, _ = result
    demand(len(claims) == len(lines) - 1, f'{name} 存在未解析的行。')
    kind = claims[0]['table']
    mapped = [schedule.ALIASES.get(h.strip().casefold().replace(' ', '_')) for h in table[0]]
    for header, field in zip(table[0], mapped):
        demand(field in _ALLOWED[kind] or field in schedule.CONTEXT,
               f'{name} 第 {lines[0]} 行，列“{header[:70]}”未知或不属于该类表格。')
    entries = []
    for number, row in zip(lines[1:], claims):
        row['locator']['row'] = number
        entry = (name, number, row)
        if row.get('invalid'):
            _at([entry], row['invalid'])
        if kind == 'parameter':
            row['valueColumn'] = mapped.index('value')
        entries.append(entry)
    source = dict(file=name, sha256=digest(blob), bytes=len(blob), rows=len(entries), kind=kind,
                  bom=blob.startswith(b'\xef\xbb\xbf'), headerRow=lines[0], columns=claims[0]['columns'])
    return entries, source


def _unique(groups):
    result = {}
    for uid, group in sorted(groups.items()):
        baseline = {k: v for k, v in group[0][2]['fields'].items() if v}
        for entry in group[1:]:
            current = {k: v for k, v in entry[2]['fields'].items() if v}
            if current != baseline:
                _at([group[0], entry], f'编号“{uid}”重复且声明冲突')
        result[uid] = group[0][2]['fields']
    return result


def _name(prefix, literal):
    # schedule.validate already excludes quotes, control characters and model syntax.
    value = prefix + '_' + literal
    return value if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', value) else "'" + value + "'"


def _structure(material, wires, parameter_rows):
    objects, links = _unique(material), _unique(wires)
    demand(objects, '需要至少一项设备登记，不能依据接线或参数猜测设备。')
    paths, children = {}, defaultdict(list)
    for uid, device in objects.items():
        chain = []
        parent = uid
        while parent:
            if parent in chain:
                _at(material[uid], f'设备“{uid}”的父级层次存在循环')
            if parent not in objects:
                _at(material[uid], f'未知上级设备“{parent}”')
            if len(chain) >= MAX_DEPTH:
                _at(material[uid], f'设备层次超过 {MAX_DEPTH} 级')
            chain.append(parent)
            parent = objects[parent]['parent_id']
        paths[uid] = tuple(_name('D', k) for k in reversed(chain))
        children[device['parent_id']].append(uid)

    endpoints = defaultdict(list)
    ends = {}
    for uid, link in links.items():
        kind = schedule.KINDS[link['kind'].casefold()]
        domain = schedule.DOMAINS[link['domain'].casefold()]
        pair = tuple((link[s + '_id'], link[s + '_port']) for s in ('from', 'to'))
        for terminal, direction in zip(pair, ('out', 'in')):
            if terminal[0] not in objects:
                _at(wires[uid], f'未知端点设备“{terminal[0]}”')
            role = (direction, link['item']) if kind == 'flow' else None
            endpoints[terminal].append((uid, domain, role))
        ends[uid] = (kind, domain, pair)
    for terminal, uses in endpoints.items():
        previous = uses[0]
        for current in uses[1:]:
            if current[1:] != previous[1:]:
                _at([wires[previous[0]][0], wires[current[0]][0]],
                    f'端口“{".".join(terminal)}”的维度、方向或传输内容冲突')
    # The original assembler can quarantine bad rows. Here the callback is fail-closed:
    # a conflict must not become an apparently valid, incomplete workbench project.
    roles = ratings.circuit_types(links, endpoints, wires, _at)
    quantities = ratings.parameters(parameter_rows, roles, links, endpoints, _at)
    return objects, links, paths, children, endpoints, ends, roles, quantities


def _reference(row):
    return dict(file=row['file'], row=row['row'])


def _comparisons(ends, params):
    checks, rules, missing = [], [], []
    for uid, (kind, domain, pair) in ends.items():
        if kind not in ('interface', 'connection') or domain not in _PAIRS:
            continue
        supply, limit = _PAIRS[domain]
        for src, dst in (pair, pair[::-1]):
            lhs = params.get((src, supply))
            rhs = params.get((dst, limit))
            if not lhs and not rhs:
                continue
            if not lhs or not rhs or lhs['unit'] != rhs['unit']:
                missing.append(dict(connection=uid, reason='单位不同' if lhs and rhs else '缺少配对参数',
                                    key=(lhs or rhs)['key'], source=_reference(lhs or rhs)))
                continue
            label = f'{uid} · {lhs["label"]} ≤ {rhs["label"]}'
            rule = dict(label=label[:60], key=lhs['key'], op='<=', other=rhs['key'])
            rules.append(rule)
            holds = Decimal(lhs['value']) <= Decimal(rhs['value'])
            checks.append(dict(**rule, connection=uid, left=lhs['value'], right=rhs['value'],
                               unit=lhs['unit'], status='holds' if holds else 'fails',
                               leftSource=_reference(lhs), rightSource=_reference(rhs)))
    demand(len(rules) <= MAX_RULES, f'直接配对判据超过工作台每个工程的 {MAX_RULES} 条限制，请拆分工程。')
    return checks, rules, missing


def _generate(context, records, sources):
    material, wires, params = defaultdict(list), defaultdict(list), []
    for entry in records:
        row = entry[2]
        f = row['fields']
        if row['table'] == 'equipment':
            material[f['object_id']].append(entry)
        elif row['table'] == 'connection':
            wires[f['connection_id']].append(entry)
        else:
            params.append(entry)
    objects, links, paths, children, terminals, ends, roles, quantities = _structure(material, wires, params)
    lines, bindings, citations = [], {}, {}
    def line(statement):
        lines.append(statement)
        return len(lines)
    def absolute(path):
        return '::'.join((PACKAGE, *path))
    def bind(entries, path, lineno, label, **more):
        key = absolute(path)
        for name, number, row in entries:
            data = dict(file=name, row=number, kind=row['table'], key=key, modelLine=lineno,
                        label=label, value=row['fields'].get('value', ''), unit=row['fields'].get('unit', ''),
                        fields=row['fields'], **more)
            if row['table'] == 'parameter':
                data['valueColumn'] = row['valueColumn']
            citations[name, number] = data
        return citations[entries[0][:2]]
    def attributes(target, path, indent):
        for label, _, _, entries in quantities.get(target, []):
            f = entries[0][2]['fields']
            term = ratings.TERMS[f['property']]
            dtype, literal = ratings.declaration(term, f['value'], f['unit'])
            lineno = line(f'{indent}attribute {term} : {dtype} = {literal}; // {label} ({f["unit"]})')
            bindings[target, term] = bind(entries, (*path, term), lineno, label, term=term,
                                          owner=absolute(path), target=list(target))

    # Stable identities derive only from explicit identifiers and the vocabulary.
    # Names and equipment model strings are annotations, never a type-equivalence claim.
    line(f'package {PACKAGE} {{')
    for domain in sorted({uses[0][1] for uses in terminals.values()}):
        line(f'    port def {domain};')
    for role in sorted(set(roles.values())):
        line(f'    port def {role} :> Electrical;')
    payloads = sorted({(d, r[1]) for uses in terminals.values() for _, d, r in uses if r})
    for payload in sorted({p for _, p in payloads}):
        line(f'    item def {_name("Payload", payload)};')
    for domain, payload in payloads:
        flow_port = _name('Flow_' + domain, payload)
        line(f'    port def {flow_port} :> {domain} {{ out item value : {_name("Payload", payload)}; }}')

    ports = defaultdict(list)
    for owner, terminal in sorted(terminals):
        ports[owner].append(terminal)
    def part(uid, indent):
        f, path = objects[uid], paths[uid]
        note = ' · '.join(f[k] for k in ('name', 'model', 'manufacturer', 'component_revision') if f.get(k))
        n = line(f'{indent}part {path[-1]} {{ // {note}')
        bound = bind(material[uid], path, n, f['name'], id=uid, parent=f['parent_id'])
        inner = indent + '    '
        if f.get('property'):
            attr, unit = _name('A', f['property']), f['unit']
            n = line(f'{inner}attribute {attr} : ISQ::{UNITS[unit]} = {f["value"]} [SI::{unit}];')
            for item in material[uid]:
                citations[item[:2]].update(attribute=bound['key'] + '::' + attr, attributeLine=n)
        for port in ports[uid]:
            target = uid, port
            _, domain, role = terminals[target][0]
            dtype = roles.get(target, domain)
            if role:
                dtype = ('~' if role[0] == 'in' else '') + _name('Flow_' + domain, role[1])
            ident = _name('P', port)
            statement = f'{inner}port {ident} : {dtype}'
            if target in quantities:
                line(statement + ' {')
                attributes(target, (*path, ident), inner + '    ')
                line(inner + '}')
            else:
                line(statement + ';')
        for child in children[uid]:
            part(child, inner)
        line(indent + '}')
    for root in children['']:
        part(root, '    ')

    for uid, (kind, domain, pair) in ends.items():
        f = links[uid]
        points = [(*paths[equipment], _name('P', terminal)) for equipment, terminal in pair]
        start, end = ('.'.join(p) for p in points)
        name = _name('C', uid)
        labels = ['.'.join(side) for side in pair]
        if kind == 'flow':
            payload = _name('Payload', f['item'])
            code = f'flow {name} of {payload} from {start}.value to {end}.value'
        else:
            declaration = 'interface' if kind == 'interface' else 'connection'
            code = f'{declaration} {name} connect {start} to {end}'
        note = ' · '.join(f[k] for k in ('kind', 'domain', 'circuit') if f.get(k))
        n = line('    ' + code + (' { // ' if (uid,) in quantities else '; // ') + note)
        if (uid,) in quantities:
            attributes((uid,), (name,), '        ')
            line('    }')
        bind(wires[uid], (name,), n, (' → ' if kind == 'flow' else ' — ').join(labels), id=uid,
             relation=kind, domain=domain, sourceKey=absolute(points[0]), targetKey=absolute(points[1]))
    line('}')
    model = ('\n'.join(lines) + '\n').encode('utf8')
    rows = [citations[e[:2]] for e in records]
    checks, rules, missing = _comparisons(ends, bindings)
    counts = dict(files=len(sources), rows=len(rows), equipment=len(objects), ports=len(terminals),
                  connections=len(links), parameters=len(bindings) + sum(bool(o.get('property')) for o in objects.values()),
                  series=sum(bool(link.get('circuit')) for link in links.values()),
                  duplicateRows=len(rows)-len(objects)-len(links)-len(bindings),
                  checks=len(checks), failed=sum(c['status']=='fails' for c in checks), unmatched=len(missing))
    warnings = [
        '端口来自接线表的显式端点。未推测设备内部导通、方向、额定能力或实物安装状态。',
        '仅比较直接连线或配接两端同单位的电压、压力及位宽供给值与上限。未计算串联路径、瞬态、容差或单位换算。',
        '位宽按整数建模，原单位保存在来源索引。其他参数按原单位声明。原件和索引反映导入时的登记值。',
    ]
    if counts['failed']:
        warnings.append(f'{counts["failed"]} 项供给或发送值超过登记上限，需核对后才能送审。')
    if missing:
        warnings.append(f'{len(missing)} 项直接配对缺少相应参数或单位不同，未判定为通过。')
    if counts['duplicateRows']:
        warnings.append('同内容重复行保留各自来源，同一声明只生成一次。')
    if any(any(f.get(k) for k in schedule.END_LABELS) for f in links.values()):
        warnings.append('板图和引脚标识仅留在来源索引，未复读板图核对。')
    summary = dict(context=context, counts=counts, rows=rows, warnings=warnings, sources=sources,
                   model=MODEL, index=INDEX, checks=checks, missing=missing, modelSha256=digest(model))
    return model, summary, rules


def prepare(raw: dict[str, bytes]) -> dict:
    """Return original attachments, generated SysML, an auditable row index and Desk rules."""
    demand(type(raw) is dict and 1 <= len(raw) <= 20, '请选择 1 至 20 份逗号分隔登记表。')
    safe_set(raw, need_model=False)
    demand(all(k.lower().endswith('.csv') for k in raw), '只接受扩展名为 .csv 的逗号分隔表。')
    demand(all(len(blob) < 2*1024**2 for blob in raw.values()), '每份登记表必须小于 2 兆字节。')
    demand(sum(map(len, raw.values())) <= 8*1024**2, '登记表合计不得超过 8 兆字节。')
    records, sources = [], []
    for name in sorted(raw):
        rows, source = _read(name, raw[name], MAX_ROWS-len(records))
        records.extend(rows)
        sources.append(source)
    def context(row):
        return {k: row['fields'].get(k, '') for k in schedule.CONTEXT}
    scope = context(records[0][2])
    for row in records[1:]:
        if context(row[2]) != scope:
            _at([records[0], row], '系统编号、设计版本、构型、工况或依据类型不同，请按单一范围分批导入')
    model, summary, rules = _generate(scope, records, sources)
    index = dict(schema='nrts.register-index/v1', **summary)
    files = {**raw, MODEL:model, INDEX:packed(index).encode('utf8')}
    safe_set(files)
    return dict(files=files, summary=summary, rules=rules)


def replay_sources(base: dict, current: dict, incoming: dict) -> set[str]:
    """Prove both descendants by replaying only unique numeric cells on the ancestor.

    All bytes count, including the supplied index, non-table attachments, quoting,
    headers and line endings. Only a successful proof may suppress attachment
    conflicts. The caller still compares model fields and handles competing edits.
    """
    from .registers import change, parameter_source, raw_tables

    def verified(files):
        demand(isinstance(files, dict) and INDEX in files and MODEL in files,
               '登记表分支缺少模型或行索引，不能自动重放。')
        report = prepare(raw_tables(files))
        demand(all(files[k] == report['files'][k] for k in (MODEL, INDEX)),
               '登记表与模型或来源索引不一致，请先核对原件。')
        return report

    origin = verified(base)
    fields = {row['key']: row['value'] for row in origin['summary']['rows'] if row['kind'] == 'parameter'}
    for files in (current, incoming):
        if files == base:
            continue
        checked = verified(files)
        demand(checked['summary']['context'] == origin['summary']['context'],
               '系统、设计版本、构型、工况或依据类型已变动，不能合并登记值。')
        demand(checked['rules'] == origin['rules'], '判据对象已改变，不能合并登记值。')
        values = {r['key']: r['value'] for r in checked['summary']['rows']
                  if r['kind'] == 'parameter' and r['key'] in fields and fields[r['key']] != r['value']}
        message = '含数值以外的表格、模型或附件变动，请在目标版本上重新修订。'
        demand(values, message)
        rebuilt, _ = change(base, parameter_source(base, values))
        demand(rebuilt == files, message)
    return set(raw_tables(base)) | {INDEX}


def replay_values(current: dict, values: dict[str, str], edited: dict[str, bytes]) -> dict[str, bytes]:
    """Materialize the selected values and verify against the independent model edit."""
    from .registers import change, parameter_source
    from .vault import models

    demand(type(values) is dict and values, '请选择需要重放的登记值。')
    rebuilt, _ = change(current, parameter_source(current, values))
    demand(models(rebuilt) == edited, '登记表重建模型与实际选定的参数不同，操作已停止。')
    return rebuilt
