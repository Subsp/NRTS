"""Evidence, direction and precision tests for advisory register comparisons."""
from __future__ import annotations

from copy import deepcopy
from decimal import localcontext
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from nrts.engineering import register_study as study, registers

REAL = Path(os.environ.get('NRTS_REGISTER_DIR', Path(__file__).resolve().parents[1] / 'examples' / 'register'))
SOURCES = ('equipment.csv', 'wiring.csv', 'measurements.csv', 'ratings.csv')
BASE = '系统编号,设计版本,构型,工况,依据类型,'
SCOPE = '联试架乙,复核版,前舱,额定,设计,'
DEVICES = '清册/设备表.csv'
WIRES = '清册/配接表.csv'
READINGS = '测量.csv'


def table(header, *lines):
    return (BASE + header + '\r\n' + ''.join(SCOPE + line + '\r\n' for line in lines)).encode()


def fixture(wires, readings=()):
    tables = {
        DEVICES: table('对象编号,父级标识,名称', '箱,,主机', 'X-5,箱,控制器', 'Y,箱,相邻件', 'Q,箱,隔离件'),
        WIRES: table('线号,起点编号,源端口,终点编号,目标端口,维度,关系类型,传输内容', *wires),
    }
    if readings:
        tables[READINGS] = table('设备编号,端子,参数名,参数值,单位', *readings)
    return tables


def one(domain, lhs, rhs, *, reverse=False):
    ends = 'Y,乙,X-5,甲' if reverse else 'X-5,甲,Y,乙'
    return fixture([f'跨接件,{ends},{domain},配接,'], ['X-5,甲,' + lhs, 'Y,乙,' + rhs])


class SupplementalStudy(TestCase):
    def examine(self, tables):
        baseline = deepcopy(tables)
        built = registers.generate(tables)
        previous = deepcopy(built)
        result = study.review(built['files'])
        self.assertEqual(result, study.study(built['summary'], True))
        self.assertEqual(result, json.loads(json.dumps(result, ensure_ascii=False, allow_nan=False)))
        self.assertTrue(result['paired'])
        self.assertTrue(result['advisoryOnly'])
        self.assertFalse(result['physicalSignoff'])
        self.assertEqual(built, previous)
        self.assertEqual(tables, baseline)
        counts = result['counts']
        self.assertEqual(counts['holds'] + counts['failed'], counts['checks'])
        self.assertEqual(counts['direct'] + counts['extra'], counts['checks'])
        self.assertEqual(counts['checks'] + counts['missing'], len(result['rows']))
        self.assertEqual(counts['omitted'] + counts['covered'], counts['connections'])
        self.assertEqual(len(result['omitted']), counts['omitted'])
        self.assertEqual(counts['direct'], len(built['rules']))
        return result

    def test_each_domain_positive_negative_and_reversed(self):
        # Expected values are independent of the implementation's role table.
        cases = [
            ('机械', 'mechanical', '轴直径,12,mm', '要求孔径,12,mm', '要求孔径,13,mm', '==', False),
            ('光学', 'optical', '光束直径,12,mm', '指定光束直径,0.012,m', '指定光束直径,0.013,m', '==', False),
            ('电气', 'electrical', '供给电压,11,V', '输入电压上限,12,V', '输入电压上限,10,V', '<=', True),
            ('流体', 'fluid', '供给压力,89,Pa', '压力上限,90,Pa', '压力上限,88,Pa', '<=', True),
            ('软件', 'software', '发送位宽,16,位', '接收位宽上限,32,位', '接收位宽上限,8,位', '<=', True),
            ('热学', 'thermal', '工作温度,300,K', '最低温度,299,K', '最低温度,301,K', '>=', False),
        ]
        for title, domain, lhs, good, bad, op, direct in cases:
            for rhs, expected in ((good, 'holds'), (bad, 'fails')):
                for reverse in (False, True):
                    with self.subTest(domain=domain, expected=expected, reverse=reverse):
                        row, = self.examine(one(title, lhs, rhs, reverse=reverse))['rows']
                        self.assertEqual((row['domain'], row['domainLabel'], row['op']), (domain, title, op))
                        self.assertEqual((row['status'], row['direct']), (expected, direct))
                        self.assertEqual(row['connectionSource']['row'], 2)
                        self.assertEqual(row['connectionSource']['file'], WIRES)
                        self.assertEqual(row['leftEndpoint'], dict(object_id='X-5', terminal='甲'))
                        self.assertEqual(row['rightEndpoint'], dict(object_id='Y', terminal='乙'))
                        for field, index in (('left', 2), ('right', 3)):
                            ref = row[field + 'Source']
                            self.assertEqual((ref['file'], ref['row']), (READINGS, index))
                            self.assertEqual(ref['key'], row[field + 'Owner'] + '::' + row[field + 'Term'])
                            self.assertGreater(ref['modelLine'], 0)
                            self.assertIn(ref['unit'], row[field + 'Units'])
                            self.assertEqual(ref['label'], row[field + 'Property'])

    def test_exact_lengths_without_float_or_ambient_precision(self):
        with localcontext() as ctx:
            ctx.prec = 2
            for title, left, right in (('机械', 'shaftDiameter', 'requiredBore'),
                                       ('光学', 'beamDiameter', 'specifiedBeamDiameter')):
                src = left + ',99999999999.99999999999999,m'
                match = right + ',99999999999999.99999999999000,mm'
                miss = right + ',99999999999999.99999999999001,mm'
                good, = self.examine(one(title, src, match))['rows']
                bad, = self.examine(one(title, src, miss))['rows']
                self.assertEqual((good['unit'], good['status']), ('mm', 'holds'))
                self.assertEqual(good['left'], '99999999999999.99999999999')
                self.assertEqual(good['left'], good['right'])
                self.assertEqual(bad['status'], 'fails')
                self.assertEqual(bad['right'], '99999999999999.99999999999001')
                self.assertIn('99999999999.99999999999999 m', good['formula'])
                self.assertEqual(good['leftSource']['unit'], 'm')

    def test_equal_limits_and_data_spelling_do_not_add_a_gate(self):
        for args in (('热学', '工作温度,300,K', '最低温度,300,K'),
                     ('电气', '供给电压,1.000,V', '输入电压上限,1,V'),
                     ('流体', '供给压力,11,Pa', '压力上限,11,Pa')):
            row, = self.examine(one(*args))['rows']
            self.assertEqual(row['status'], 'holds')
        supplied = one('数据', 'dataBits,8,bit', 'acceptedBits,8,位')
        original = registers.generate(supplied)
        self.assertEqual(original['rules'], [])
        self.assertEqual(original['summary']['missing'][0]['reason'], '单位不同')
        row, = self.examine(supplied)['rows']
        self.assertEqual((row['domain'], row['status'], row['direct']), ('software', 'holds', False))
        self.assertIn('8 bit = 8 位', row['formula'])
        self.assertEqual(registers.generate(supplied), original)

    def test_explicit_missing_sides_never_borrow_a_limit_from_another_port(self):
        data = fixture(['A,X-5,甲,Y,乙,电气,连接,', 'B,Q,甲,Y,另端,电气,配接,'],
                       ['X-5,甲,供给电压,9,V', 'Y,另端,输入电压上限,10,V'])
        result = self.examine(data)
        self.assertEqual(result['counts']['missing'], 2)
        a, b = result['rows']
        for row, field, endpoint, term in ((a, 'right', ('Y', '乙'), '输入电压上限'),
                                           (b, 'left', ('Q', '甲'), '供给电压')):
            self.assertEqual(row['status'], 'unverified')
            self.assertIsNone(row[field])
            self.assertIsNone(row[field + 'Source'])
            self.assertEqual(row[field + 'Endpoint'], dict(zip(('object_id', 'terminal'), endpoint)))
            self.assertEqual(row[field + 'Property'], term)
            self.assertEqual(row[field + 'Units'], ['V'])
            self.assertIn(term, row['reason'])
            self.assertIn('?', row['formula'])
        # An additional, explicitly supplied row is re-read with the original tables.
        more = {**data, '补录.csv': table('设备编号,端子,参数名,参数值,单位', 'Y,乙,输入电压上限,8,V')}
        corrected = self.examine(more)
        self.assertEqual(corrected['rows'][0]['status'], 'fails')
        self.assertEqual(corrected['rows'][0]['rightSource']['file'], '补录.csv')
        other = corrected['rows'][1]
        # Adding a property can move later declarations. Addresses must be
        # regenerated, even when endpoint identity and valuation are unchanged.
        for field in ('leftOwner', 'rightOwner', 'status', 'left', 'right', 'formula', 'reason'):
            self.assertEqual(other[field], b[field])
        for field in ('file', 'row', 'key'):
            self.assertEqual(other['connectionSource'][field], b['connectionSource'][field])
        new_line = other['connectionSource']['modelLine']
        self.assertNotEqual(new_line, b['connectionSource']['modelLine'])
        model = registers.generate(more)['files'][registers.MODEL].decode()
        self.assertIn('interface C_B ', model.splitlines()[new_line - 1])
        self.assertEqual(self.examine(data), result)

    def test_multiple_directions_per_connection_and_same_owner(self):
        wires = ['双向,X-5,甲,Y,乙,电气,配接,']
        first = ['X-5,甲,供给电压,5,V', 'X-5,甲,输入电压上限,6,V']
        initial = self.examine(fixture(wires, first))
        self.assertEqual(initial['counts']['covered'], 1)
        self.assertEqual(initial['counts']['missing'], 2)
        self.assertEqual(initial['counts']['checks'], 0)
        values = first + ['Y,乙,供给电压,8,V', 'Y,乙,输入电压上限,5,V']
        result = self.examine(fixture(wires, values))
        self.assertEqual(result['counts']['covered'], 1)
        self.assertEqual(result['counts']['checks'], 2)
        self.assertEqual([r['status'] for r in result['rows']], ['holds', 'fails'])

    def test_one_supplement_rechecks_every_link_at_the_same_declared_port(self):
        tables = fixture(['供电一,X-5,甲,Y,乙,电气,配接,', '供电二,Q,甲,Y,乙,电气,接线,'],
                         ['X-5,甲,供给电压,9,V', 'Q,甲,供给电压,12,V'])
        raw = registers.generate(tables)['files']
        old = study.review(raw)
        self.assertEqual(old['counts']['missing'], 2)
        first = next(r for r in old['rows'] if r['connection'] == '供电一')
        supplied, note = registers.supplement(raw, dict(connection=first['connection'],
            known=first['leftSource']['key'], value='10', unit='V', basis='构造案例的设计假设'))
        report = study.review(supplied)
        self.assertEqual(report['counts']['direct'], 2)
        self.assertEqual(report['counts']['missing'], 0)
        self.assertEqual({r['connection']:r['status'] for r in report['rows']},
                         {'供电一':'holds', '供电二':'fails'})
        self.assertEqual(report['rows'][0]['rightSource'], report['rows'][1]['rightSource'])
        self.assertTrue(report['manualInputs'][0]['original'])
        proof = note['changed'][0][:-4] + '.json'
        self.assertFalse(study.review({k: v for k, v in supplied.items() if k != proof})['paired'])
        self.assertFalse(study.review({**supplied, proof: b'{}'})['rows'])
        self.assertEqual(study.review(raw), old)

    def test_duplicate_evidence_does_not_multiply_connections_or_results(self):
        data = one('光学', '光束直径,12,mm', '指定光束直径,0.012,m')
        for name in (WIRES, READINGS):
            data[name] += data[name].splitlines()[-1] + b'\n'
        result = self.examine(data)
        row, = result['rows']
        self.assertEqual(row['rightSource']['row'], 3)
        self.assertEqual(row['leftSource']['row'], 2)
        for source, rows in (('connectionSource', [2, 3]), ('rightSource', [3, 4])):
            refs = result['duplicateSources'][row[source]['key']]
            self.assertEqual([r['row'] for r in refs], rows)

    def test_no_flow_internal_series_or_missing_role_inference(self):
        data = fixture(['F,X-5,甲,Y,乙,数据,传输,帧', 'I,Y,左,Y,右,机械,内部通路,',
                        'N,Q,主动端,Y,被动端,电气,配接,', 'O,X-5,传热口,Q,热口,能量,接线,'],
                       ['X-5,甲,发送位宽,16,位', 'Y,乙,接收位宽上限,8,位',
                        'Y,左,轴直径,7,mm', 'Y,右,要求孔径,7,mm'])
        result = self.examine(data)
        self.assertEqual(result['rows'], [])
        self.assertEqual(result['counts']['omitted'], 4)
        self.assertEqual({r['connection'] for r in result['omitted']}, {'F', 'I', 'N', 'O'})
        for row in result['omitted']:
            self.assertTrue(row['reason'])
            self.assertEqual(row['connectionSource']['file'], WIRES)
        self.assertEqual(self.examine({DEVICES: data[DEVICES]})['rows'], [])

    def test_stale_model_index_missing_and_malformed_records_are_not_evidence(self):
        built = registers.generate(one('热学', '工作温度,300,K', '最低温度,301,K'))
        raw = built['files']
        valid = study.review(raw)
        self.assertEqual(valid['counts']['failed'], 1)
        inactive = study.study(None, False)
        for flag in ('true', 1, False, None):
            self.assertEqual(study.study(built['summary'], flag), inactive)
        self.assertFalse(inactive['paired'])
        self.assertTrue(inactive['reason'])
        self.assertFalse(inactive['rows'])
        self.assertFalse(any(inactive['counts'].values()))
        for name, change in ((registers.MODEL, raw[registers.MODEL] + b'// stale'),
                             (registers.INDEX, raw[registers.INDEX] + b' '),
                             (READINGS, raw[READINGS].replace(b'301', b'299')),
                             (READINGS, raw[READINGS] + b'\xff'), (WIRES, b'invalid')):
            with self.subTest(name=name):
                self.assertEqual(study.review({**raw, name: change}), inactive)
                self.assertEqual(study.review({k: v for k, v in raw.items() if k != name}), inactive)
        self.assertEqual(study.review(raw), valid)

    @skipUnless(all((REAL / name).is_file() for name in SOURCES), 'Optional drive register unavailable')
    def test_real_drive_register_snapshot_and_boundaries(self):
        tables = {name: (REAL / name).read_bytes() for name in SOURCES}
        result = self.examine(tables)
        self.assertEqual(result, self.examine(dict(reversed(list(tables.items())))))
        self.assertEqual(result['counts'], dict(connections=15, covered=7, checks=6, holds=3,
                                               failed=3, missing=1, omitted=8, direct=3, extra=3))
        by_id = {r['connection']: r for r in result['rows']}
        self.assertEqual({k: r['status'] for k, r in by_id.items()},
                         dict(T1='fails', T2='holds', T3='fails', T4='holds',
                              T5='fails', T6='holds', T7='unverified'))
        self.assertEqual([k for k, row in by_id.items() if row['direct']], ['T3', 'T4', 'T5'])
        self.assertIn('0.012 m = 12 mm', by_id['T2']['formula'])
        self.assertEqual([row['connection'] for row in result['omitted']], [f'L{i:02}' for i in range(1, 9)])
        gap = by_id['T7']
        self.assertEqual(gap['rightEndpoint'], dict(object_id='OBS', terminal='备用电气口'))
        self.assertEqual((gap['connectionSource']['row'], gap['leftSource']['row']), (16, 20))
        self.assertIsNone(gap['rightSource'])
        self.assertEqual({name: (REAL / name).read_bytes() for name in SOURCES}, tables)

