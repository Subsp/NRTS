"""Read-only, supplemental comparisons over a freshly generated register summary.

The six role pairs and operators mirror nrts.feasibility.CHANNELS.  Here the
evidence is the register's explicit endpoint and vocabulary binding, not a
native specialization proof, a series-path solver, or an approval rule.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from operator import eq, ge, le

from .. import ratings
from ..kernel import Problem
from . import registers

CHANNELS = (
    ('mechanical', 'shaftDiameter', '==', 'requiredBore'),
    ('optical', 'beamDiameter', '==', 'specifiedBeamDiameter'),
    ('electrical', 'voltageDelivered', '<=', 'voltageLimit'),
    ('fluid', 'pressureDelivered', '<=', 'pressureLimit'),
    ('software', 'dataBits', '<=', 'acceptedBits'),
    ('thermal', 'temperature', '>=', 'minimumTemperature'),
)
_LABELS = dict(mechanical='机械', optical='光学', electrical='电气',
               fluid='流体', software='软件', thermal='热学')
_CHANNEL = {ratings.SCHEMA[left][2]: (domain, left, op, right)
            for domain, left, op, right in CHANNELS}
_CHANNEL['Data'] = _CHANNEL['Software']
_OPS = {'==': ('=', eq), '<=': ('≤', le), '>=': ('≥', ge)}
_WARNINGS = (
    '仅按登记表中直接接线或配接两端的明确参数复算。补充检查不改变合稿判据，也不能代替人工审查或实物签核。',
    '轴径与要求孔径、光束直径与指定光束直径分别只比较名义值相等，不判断机械配合、公差、光路或光学性能。',
    '工作温度只比较登记的最低温度，不判断上限、温升或散热。未计算串联路径、内部导通或瞬态。',
    '覆盖按有候选参数的连接计，包含缺项。复算按有两端值的参数对计，同一连接可能有两组。直接判据与补充项不可重复累计。',
)
_STALE = '登记表、生成模型和来源索引未核对一致，未对本版模型作补充复算。'


def _source(row):
    if row is None:
        return None
    return {k: row[k] for k in ('file', 'row', 'key', 'modelLine', 'label', 'value', 'unit')}


def _endpoint(link, side):
    fields = link['fields']
    return dict(object_id=fields[side + '_id'], terminal=fields[side + '_port'])


def _number(row, unit):
    """Exact power-of-ten shift, independent of the caller's decimal context."""
    if row is None:
        return None
    value = Decimal(row['value'])
    if unit == 'mm' and row['unit'] == 'm':
        sign, digits, exponent = value.as_tuple()
        value = Decimal((sign, digits, exponent + 3))
    text = format(value, 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def _comparison(link, spec, first, second, params, direct):
    domain, prop, op, bound = spec
    owners = {'from': link['sourceKey'], 'to': link['targetKey']}
    left = params.get((owners[first], prop))
    right = params.get((owners[second], bound))
    if not left and not right:
        return None
    name, units, _ = ratings.SCHEMA[prop]
    limit, allowed, _ = ratings.SCHEMA[bound]
    symbol, compare = _OPS[op]
    # Both length roles accept metres or millimetres. The two width spellings
    # designate integer bits in ratings.declaration. No other units are inferred.
    unit = (left or right)['unit']
    if left and right and left['unit'] != right['unit']:
        pair = {left['unit'], right['unit']}
        if domain in ('mechanical', 'optical') and pair == {'m', 'mm'}:
            unit = 'mm'
        elif domain == 'software' and pair == {'bit', '位'}:
            unit = '位'
        else:
            raise ValueError('未定义这两个登记单位之间的换算，不能比较。')
    a, b = _number(left, unit), _number(right, unit)
    status, reason = 'unverified', ''
    if not left or not right:
        obj = _endpoint(link, first if not left else second)
        missing = name if not left else limit
        reason = f'{obj["object_id"]} / {obj["terminal"]} 缺少{missing}'
    else:
        status = 'holds' if compare(Decimal(a), Decimal(b)) else 'fails'
        if status == 'fails':
            if op == '==':
                reason = f'{name}与{limit}的名义值不同。'
            else:
                reason = f'{name}{"高于" if op == "<=" else "低于"}{limit}。'
    formula = f'{a or "?"} {unit} {symbol} {b or "?"} {unit}'
    conversions = []
    for row, number in ((left, a), (right, b)):
        if row and row['unit'] != unit:
            conversions.append(f'{row["value"]} {row["unit"]} = {number} {unit}')
    if conversions:
        formula += '（' + '，'.join(conversions) + '）'
    identifier = link['id']
    is_direct = bool(left and right and (identifier, left['key'], op, right['key']) in direct)
    return dict(connection=identifier, domain=domain, domainLabel=_LABELS[domain],
                label=f'{identifier} · {name} {symbol} {limit}', op=op, status=status, reason=reason,
                left=a, right=b, unit=unit, formula=formula, direct=is_direct,
                connectionSource=_source(link), leftSource=_source(left), rightSource=_source(right),
                leftOwner=owners[first], rightOwner=owners[second], leftTerm=prop, rightTerm=bound,
                leftProperty=name, rightProperty=limit, leftUnits=list(units), rightUnits=list(allowed),
                leftEndpoint=_endpoint(link, first), rightEndpoint=_endpoint(link, second))


def study(summary, paired):
    """Use only registers.generate(...)[summary] and a server-verified pairing flag.

    Never pass a submitted index, client-supplied pairing flag or cached revision.
    Use review(raw) if no trusted, freshly generated summary is already available.
    """
    counts = dict(connections=0, covered=0, checks=0, holds=0, failed=0, missing=0,
                  omitted=0, direct=0, extra=0)
    result = dict(paired=paired is True, advisoryOnly=True, physicalSignoff=False, counts=counts,
                  rows=[], omitted=[], warnings=[], reason='', duplicateSources={})
    if paired is not True:
        result.update(reason=_STALE, warnings=[_STALE])
        return result

    result.update(context=dict(summary['context']), model=summary['model'],
                  modelSha256=summary['modelSha256'], warnings=list(_WARNINGS))
    direct = {(c['connection'], c['key'], c['op'], c['other']) for c in summary['checks']}
    links, params = {}, {}
    refs = defaultdict(list)
    for row in summary['rows']:
        if row['kind'] == 'connection':
            links.setdefault(row['id'], row)
        elif row['kind'] == 'parameter':
            params.setdefault((row['owner'], row['term']), row)
        else:
            continue
        refs[row['key']].append(dict(file=row['file'], row=row['row']))
    # Keep duplicate citations once per model declaration, not once per path.
    result['duplicateSources'] = {key: values for key, values in refs.items() if len(values) > 1}
    for identifier, link in sorted(links.items()):
        spec = _CHANNEL.get(link['domain'])
        if link['relation'] not in ('connection', 'interface'):
            reason = '只复算直接接线或配接，不推测内部通路或流的含义。'
        elif spec is None:
            reason = '该连接维度不在六类直接配对范围内。'
        else:
            candidates = [_comparison(link, spec, first, second, params, direct)
                          for first, second in (('from', 'to'), ('to', 'from'))]
            pairs = [item for item in candidates if item is not None]
            if pairs:
                result['rows'].extend(pairs)
                continue
            reason = '两端没有登记该维度的配对参数，未根据端口名、相邻接线或其他工况推断。'
        result['omitted'].append(dict(connection=identifier, domain=spec[0] if spec else link['domain'],
                                      domainLabel=_LABELS[spec[0]] if spec else link['domain'],
                                      connectionSource=_source(link), reason=reason))
    rows = result['rows']
    counts['connections'] = len(links)
    counts['omitted'] = len(result['omitted'])
    counts['covered'] = len(links) - counts['omitted']
    counts['holds'] = sum(r['status'] == 'holds' for r in rows)
    counts['failed'] = sum(r['status'] == 'fails' for r in rows)
    counts['missing'] = sum(r['status'] == 'unverified' for r in rows)
    counts['checks'] = counts['holds'] + counts['failed']
    counts['direct'] = sum(r['direct'] for r in rows)
    counts['extra'] = counts['checks'] - counts['direct']
    if any(r['domain'] == 'software' and r['leftSource'] and r['rightSource']
           and r['leftSource']['unit'] != r['rightSource']['unit'] for r in rows):
        result['warnings'].append('位宽的 bit 与“位”按同一整数单位补充比较。原有直接判据仍按原表单位标记判断。')
    return result


def review(raw):
    """Rebuild only from source tables in one authorized, immutable file snapshot."""
    if not isinstance(raw, dict) or not all(isinstance(k, str) for k in raw):
        return study(None, False)
    try:
        report = registers.generate(registers.raw_tables(raw))
        manual = registers.recorded_inputs(raw)
    except (ValueError, Problem):
        return study(None, False)
    paired = all(raw.get(k) == report['files'][k] for k in (registers.MODEL, registers.INDEX))
    result = study(report['summary'], paired)
    if manual and paired:
        result['manualInputs'] = [{k: item[k] for k in ('file', 'connection', 'original')} for item in manual]
        result['warnings'].append('本版包含人工补录的设计声明，须复核其适用条件，不能用作实测结果。')
    return result

