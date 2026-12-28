"""Origin-preserving schedule import, without project-specific parsing shortcuts."""
from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from nrts.engineering.register_import import INDEX, MODEL, prepare, replay_sources, replay_values
from nrts.kernel import digest

APP = Path(__file__).resolve().parents[1]
RUNTIME = Path(os.environ.get('DESK_RUNTIME', APP / 'runtime'))
REAL = Path(os.environ.get('NRTS_REGISTER_DIR', Path(__file__).resolve().parents[1] / 'examples' / 'register'))
HAS_REAL = all((REAL / f'{n}.csv').is_file() for n in ('equipment', 'wiring', 'measurements', 'ratings'))
HAS_TOOLS = (RUNTIME / 'sysml.exe').is_file() and (RUNTIME / 'nrts/sysmlv2.exe').is_file()

SCOPE = '系统编号,设计版本,构型,工况,依据类型,'
CASE = '记录设备,第三版,前舱,正常工作,设计,'
EQUIPMENT = '清册/设备表.CSV'
WIRES = '清册/接线表.csv'
VALUE = '输入.csv'


def example():
    """Different names, column aliases/order, quoted commas, blank rows and a UTF-8 marker."""
    return {
        EQUIPMENT: (SCOPE + '对象编号,父级标识,名称,型号\r\n' +
                    CASE + '箱体,,箱体,CA-1\r\n' +
                    CASE + 'S-1,箱体,"发送卡,主用",A01\r\n' +
                    CASE + 'R,箱体,记录卡,CRX-2\r\n').encode('utf8'),
        WIRES: (SCOPE + '线号,起点编号,源端口,终点编号,目标端口,维度,关系类型\n' +
                CASE + 'W01,S-1,发送,R,接收,数据,连接\n').encode('utf8'),
        VALUE: ('\r\n' + SCOPE + '单位,参数值,参数名,设备编号,端子\r\n\r\n' +
                CASE + '位,"32",发送位宽,S-1,发送\r\n' +
                CASE + '位,16,接收位宽上限,R,接收').encode('utf-8-sig'),
    }


def substitute(raw, name, before, after):
    if before.encode() not in raw[name]:
        raise AssertionError(f'fixture missing {before}')
    return {**raw, name: raw[name].replace(before.encode(), after.encode(), 1)}


def real():
    return {f'{n}.csv': (REAL / f'{n}.csv').read_bytes()
            for n in ('equipment', 'wiring', 'measurements', 'ratings')}


def locations(summary):
    return {(r['file'], r['row']): r for r in summary['rows']}


class RegisterImport(TestCase):
    def test_quoted_aliases_line_numbers_and_editable_cell(self):
        raw = example()
        result = prepare(raw)
        summary = result['summary']
        index = json.loads(result['files'][INDEX])
        self.assertEqual(index, dict(schema='nrts.register-index/v1', **summary))
        self.assertEqual(summary['modelSha256'], digest(result['files'][MODEL]))
        for source in summary['sources']:
            name = source['file']
            self.assertEqual(result['files'][name], raw[name])
            self.assertEqual(source['sha256'], digest(raw[name]))
            if name == VALUE:
                self.assertTrue(source['bom'])
                self.assertEqual(source['headerRow'], 2)
        self.assertEqual(summary['counts']['rows'], 6)
        self.assertEqual(summary['counts']['connections'], 1)
        self.assertEqual(summary['counts']['failed'], 1)
        refs = locations(summary)
        self.assertEqual(refs[EQUIPMENT, 3]['label'], '发送卡,主用')
        self.assertEqual(refs[VALUE, 4]['key'], "Register::'D_箱体'::'D_S-1'::'P_发送'::dataBits")
        self.assertEqual(refs[VALUE, 4]['valueColumn'], 6)
        self.assertEqual(refs[VALUE, 5]['value'], '16')
        self.assertTrue(all(('valueColumn' in r) == (r['kind'] == 'parameter') for r in refs.values()))
        self.assertEqual(summary['checks'][0]['leftSource'], {'file': VALUE, 'row': 4})
        self.assertEqual(summary['checks'][0]['rightSource'], {'file': VALUE, 'row': 5})
        self.assertEqual(result['rules'][0]['key'], refs[VALUE, 4]['key'])
        self.assertEqual(result['rules'][0]['other'], refs[VALUE, 5]['key'])
        self.assertEqual(result['rules'][0]['op'], '<=')

    def test_stable_names_independent_of_order_and_readable_labels(self):
        raw = example()
        ref = prepare(raw)
        self.assertEqual(ref, prepare(dict(reversed(list(raw.items())))))
        header, *body = raw[EQUIPMENT].splitlines()
        flipped = prepare({**raw, EQUIPMENT: b'\n'.join([header, *reversed(body)])})
        self.assertEqual(ref['files'][MODEL], flipped['files'][MODEL])
        self.assertNotEqual(ref['files'][INDEX], flipped['files'][INDEX])
        changed = prepare(substitute(raw, EQUIPMENT, '记录卡', '记录卡二代'))
        self.assertEqual(ref['rules'], changed['rules'])
        self.assertEqual([r['key'] for r in ref['summary']['rows']],
                         [r['key'] for r in changed['summary']['rows']])

    def test_duplicate_evidence_stays_but_does_not_multiply_objects_or_checks(self):
        raw = example()
        doubled = {name: blob + b'\n' + blob.splitlines()[-1] for name, blob in raw.items()}
        result = prepare(doubled)
        self.assertEqual(result['files'][MODEL], prepare(raw)['files'][MODEL])
        summary = result['summary']
        self.assertEqual(summary['counts']['duplicateRows'], 3)
        self.assertEqual(summary['counts']['rows'], 9)
        self.assertEqual(summary['counts']['checks'], 1)
        self.assertEqual(len(locations(summary)), 9)
        for name, left, right in ((EQUIPMENT, '记录卡', '改名'), (WIRES, '接收', '未声明的另一个端'),
                                  (VALUE, '16', '64')):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, '冲突'):
                prepare(substitute(doubled, name, left, right))
        copy = raw[VALUE].splitlines()[-1]
        tripled = raw[VALUE] + b'\n' + copy + b'\n' + copy.replace(b',16,', b',32,')
        with self.assertRaisesRegex(ValueError, '第 5 行.*第 7 行.*冲突'):
            prepare({**raw, VALUE: tripled})

    def test_source_change_preserves_every_other_byte_and_requires_consistent_sources(self):
        from nrts.engineering.registers import change, consistency, parameter_source
        raw = example()
        baseline = prepare(raw)
        cell = locations(baseline['summary'])[VALUE, 4]
        edit = dict(file=VALUE, row=4, key=cell['key'], value='8')
        self.assertEqual(parameter_source(baseline['files'], {cell['key']: '8'}), dict(edits=[edit]))
        duplicate = {**raw, VALUE: raw[VALUE] + b'\r\n' + raw[VALUE].splitlines()[3]}
        repeated = prepare(duplicate)
        with self.assertRaisesRegex(ValueError, '唯一'):
            parameter_source(repeated['files'], {cell['key']: '8'})
        repeated_edit = change(repeated['files'], dict(edits=[edit, dict(edit, row=6)]))[0]
        self.assertEqual(repeated_edit[VALUE], duplicate[VALUE].replace(b'"32"', b'"8"'))
        revised, detail = change(baseline['files'], dict(edits=[edit]))
        self.assertEqual(revised[VALUE], raw[VALUE].replace(b'"32"', b'"8"'))
        self.assertEqual(revised[EQUIPMENT], raw[EQUIPMENT])
        self.assertEqual(revised[WIRES], raw[WIRES])
        self.assertEqual(detail['changed'], [VALUE])
        self.assertEqual(consistency(revised)['state'], 'verified')
        self.assertEqual(consistency(revised)['failed'], 0)
        self.assertEqual(consistency(baseline['files'])['failed'], 1)
        for where in (INDEX, MODEL, VALUE):
            stale = {**baseline['files'], where: baseline['files'][where] + b'\n'}
            with self.subTest(name=where):
                self.assertEqual(consistency(stale)['state'], 'stale')
                with self.assertRaises(ValueError):
                    change(stale, dict(edits=[edit]))
        for bad in ([edit, edit], [dict(edit, key='wrong')], [dict(edit, value='1.5')],
                    [dict(edit, row=3)], [dict(edit, value='=1+1')], [dict(edit, row=True)]):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                change(baseline['files'], dict(edits=bad))

    def test_version_replacement_requires_same_scope_and_same_rules(self):
        from nrts.engineering.registers import change
        raw = example()
        baseline = prepare(raw)
        next_version = {k: v.replace('第三版'.encode(), '第四版'.encode()) for k, v in raw.items()}
        revised, _ = change(baseline['files'], dict(files=next_version))
        self.assertEqual(revised, prepare(next_version)['files'])
        altered = {k: v.replace('前舱'.encode(), '后舱'.encode()) for k, v in raw.items()}
        with self.assertRaisesRegex(ValueError, '构型'):
            change(baseline['files'], dict(files=altered))
        unmatched = substitute(raw, VALUE, '位,16', 'bit,16')
        with self.assertRaisesRegex(ValueError, '判据'):
            change(baseline['files'], dict(files=unmatched))

    def test_replay_two_independent_fields_and_partial_restore_in_one_quoted_table(self):
        raw = example()
        origin = prepare(raw)
        before = origin['files']
        left = prepare(substitute(raw, VALUE, '"32"', '"8"'))['files']
        right = prepare(substitute(raw, VALUE, '位,16', '位,24'))['files']
        both = prepare(substitute(substitute(raw, VALUE, '位,16', '位,24'), VALUE, '"32"', '"8"'))['files']
        cells = locations(origin['summary'])
        key_l, key_r = (cells[VALUE, n]['key'] for n in (4, 5))
        ignored = set(raw) | {INDEX}
        self.assertEqual(replay_sources(before, left, right), ignored)
        self.assertEqual(replay_values(left, {key_r: '24'}, {MODEL: both[MODEL]}), both)
        self.assertEqual(replay_values(right, {key_l: '8'}, {MODEL: both[MODEL]}), both)
        self.assertEqual(replay_sources(both, both, before), ignored)
        self.assertEqual(replay_values(both, {key_l: '32'}, {MODEL: right[MODEL]}), right)
        self.assertEqual(replay_values(both, {key_r: '16'}, {MODEL: left[MODEL]}), left)
        with self.assertRaisesRegex(ValueError, '重建模型'):
            replay_values(left, {key_r: '24'}, {MODEL: right[MODEL]})

    def test_replay_requires_a_proof_for_both_branches_and_all_bytes(self):
        raw = example()
        base = prepare(raw)['files']
        edit = substitute(raw, VALUE, '"32"', '"8"')
        good = prepare(edit)['files']
        for other in (
            {**good, '记录.txt': b'new document'},
            {**good, INDEX: base[INDEX]},
            {**good, MODEL: base[MODEL]},
            {k: v for k, v in good.items() if k != INDEX},
            prepare(substitute(edit, VALUE, '"8"', '8'))['files'],
            prepare(substitute(edit, EQUIPMENT, '记录卡', '记录卡新版'))['files'],
            prepare(substitute(edit, WIRES, '数据,连接', '数据,配接'))['files'],
            prepare(substitute(edit, VALUE, '位,16', 'bit,16'))['files'],
            prepare({k: v.replace('第三版'.encode(), '另一版'.encode()) for k, v in edit.items()})['files'],
            prepare({k: v.replace('正常工作'.encode(), '紧急停车'.encode()) for k, v in edit.items()})['files'],
            prepare({k: v.replace('前舱'.encode(), '后舱'.encode()) for k, v in edit.items()})['files'],
            prepare({k: v.replace(b'\r\n', b'\n') for k, v in edit.items()})['files'],
        ):
            with self.assertRaises(ValueError):
                replay_sources(base, good, other)
            with self.assertRaises(ValueError):
                replay_sources(base, other, good)

    def test_replay_refuses_non_unique_origins(self):
        raw = example()
        raw[VALUE] += b'\r\n' + raw[VALUE].splitlines()[3]
        current = prepare(raw)['files']
        duplicate = prepare({**raw, VALUE: raw[VALUE].replace(b'"32"', b'"8"')})['files']
        with self.assertRaisesRegex(ValueError, '唯一'):
            replay_sources(current, current, duplicate)

    def test_direction_flow_payload_and_terminal_conflicts(self):
        raw = substitute(example(), WIRES, '关系类型', '关系类型,传输内容')
        raw = substitute(raw, WIRES, '数据,连接', '数据,有向流,记录帧')
        built = prepare(raw)
        model = built['files'][MODEL].decode()
        self.assertIn("flow C_W01 of 'Payload_记录帧' from ", model)
        self.assertIn(": ~'Flow_Data_记录帧'", model)
        # The direction and payload are explicit, but the check set is scoped
        # to direct connections and mating pairs. No assertion for a flow.
        self.assertEqual(built['rules'], [])
        for body in ('W02,R,接收,S-1,发送,数据,有向流,记录帧', 'W02,S-1,发送,R,接收,数据,传输,其他',
                     'W02,S-1,发送,R,接收,数据,连接,', 'W02,S-1,发送,R,接收,通信,传输,记录帧'):
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, '冲突'):
                prepare({**raw, WIRES: raw[WIRES] + (CASE + body).encode()})

    def test_rule_limit_is_never_silently_truncated(self):
        raw = example()
        header, row = raw[WIRES].splitlines()
        wires = [row.replace(b'W01', f'Line{i:02d}'.encode()) for i in range(61)]
        self.assertEqual(len(prepare({**raw, WIRES: b'\n'.join([header, *wires[:60]])})['rules']), 60)
        with self.assertRaisesRegex(ValueError, '60 条'):
            prepare({**raw, WIRES: b'\n'.join([header, *wires])})

    def test_no_implicit_jumper_no_borrowed_limit_no_unit_conversion(self):
        raw = example()
        raw[EQUIPMENT] += (CASE + 'J,箱体,接线盒,Q1\r\n').encode()
        raw = substitute(raw, WIRES, 'R,接收', 'J,IN')
        raw[WIRES] += (CASE + 'W02,J,OUT,R,接收,数据,连接\n').encode()
        built = prepare(raw)
        self.assertEqual(built['summary']['counts']['connections'], 2)
        self.assertEqual(built['summary']['counts']['ports'], 4)
        self.assertEqual(built['summary']['counts']['unmatched'], 2)
        self.assertEqual(built['rules'], [])
        different = prepare(substitute(example(), VALUE, '位,16', 'bit,16'))
        self.assertEqual(different['summary']['missing'][0]['reason'], '单位不同')
        self.assertEqual(different['rules'], [])

    def test_equipment_only_and_inline_quantity(self):
        raw = {'equipment.csv': (SCOPE + '设备编号,上级编号,名称,参数,数值,单位\n' +
                                 CASE + 'RX,,接收机,标称电压,3.30,V\n').encode()}
        result = prepare(raw)
        summary = result['summary']
        self.assertEqual(summary['counts']['ports'], 0)
        self.assertEqual(summary['counts']['parameters'], 1)
        self.assertEqual(summary['rows'][0]['attribute'], "Register::D_RX::'A_标称电压'")
        self.assertIn('3.30 [SI::V]', result['files'][MODEL].decode())
        self.assertEqual(result['rules'], [])

    def test_mixed_scope_and_unknown_endpoints(self):
        raw = example()
        for before in CASE.strip(',').split(','):
            with self.subTest(scope=before), self.assertRaisesRegex(ValueError, '单一范围'):
                prepare(substitute(raw, WIRES, CASE, CASE.replace(before, '不同范围')))
        for name, old, new, error in (
            (EQUIPMENT, 'S-1,箱体', 'S-1,缺失上级', '未知上级'),
            (EQUIPMENT, '箱体,,', '箱体,S-1,', '循环'),
            (WIRES, 'S-1,发送', '未知,发送', '未知端点'),
            (WIRES, 'R,接收', '未知,接收', '未知端点'),
            (WIRES, 'R,接收', 'R,另一个端口', '未知端点'),
            (VALUE, 'R,接收', 'R,未知', '未知端点'),
            (VALUE, '接收位宽上限', '压力上限', '单位'),
            (VALUE, '16', '0', '数值'),
            (VALUE, '16', '1.25', '数值'),
            (VALUE, '16', '=2+8', '公式'),
            (VALUE, '16', '16e3', '数值'),
            (VALUE, '位,16', 'W,16', '单位'),
            (VALUE, '发送位宽', '传输宽度', '词表'),
            (WIRES, '数据,连接', '机械,连接', '用途'),
            (WIRES, '数据,连接', '数据,内部通路', '内部通路'),
            (WIRES, '数据,连接', '数据,传输', '传输内容'),
        ):
            with self.subTest(name=name, old=old, new=new), self.assertRaisesRegex(ValueError, error):
                prepare(substitute(raw, name, old, new))
        with self.assertRaisesRegex(ValueError, '至少一项设备'):
            prepare({WIRES: raw[WIRES]})

    def test_malformed_columns_and_text_are_rejected(self):
        raw = example()
        for before, after in (
            ('设备编号,端子', '设备编号,设备编码'),
            ('参数值', '参数值,未知列'),
            ('端子', '来源备注'),
            ('"32"', '"3\n2"'),
            ('"32"', '"3"2'),
            ('"32"', '32,'),
            ('"32"', '\0'),
            ('数据', 'Other'),
        ):
            name = WIRES if before == '数据' else VALUE
            with self.subTest(after=after), self.assertRaises(ValueError):
                prepare(substitute(raw, name, before, after))
        for blob in (b'', b'\xff', b'\r\n', b'x,y\na,b', b'a,b\n1,"bad'):
            with self.subTest(blob=blob), self.assertRaises(ValueError):
                prepare({'x.csv': blob})

    def test_budget_and_path_limits(self):
        raw = example()
        for item in ({}, {str(i) + '.csv': b'xx' for i in range(21)},
                     {'a.csv': b'0' * (2 * 1024**2)},
                     dict.fromkeys((f'{i}.csv' for i in range(5)), b'x' * 1_800_000),
                     {'x.csv': raw[EQUIPMENT], 'X.CSV': raw[EQUIPMENT]},
                     {'../x.csv': raw[EQUIPMENT]}, {'x.sysml': raw[EQUIPMENT]},
                     {'x.csv': raw[EQUIPMENT].decode()}):
            with self.subTest(count=len(item)), self.assertRaises(ValueError):
                prepare(item)
        over = raw[EQUIPMENT] + (raw[EQUIPMENT].splitlines()[-1] + b'\n') * 2998
        with self.assertRaisesRegex(ValueError, '3000'):
            prepare({EQUIPMENT: over})


@skipUnless(HAS_REAL, 'set NRTS_REGISTER_DIR to the four original drive-register tables')
class DriveRegister(TestCase):
    def test_four_real_tables_and_direct_checks(self):
        raw = real()
        result = prepare(raw)
        summary = result['summary']
        self.assertEqual(summary['counts'], dict(files=4, rows=82, equipment=8, ports=23, connections=15,
                         parameters=59, series=8, duplicateRows=0, checks=3, failed=2, unmatched=1))
        self.assertEqual(summary['context'], dict(system='驱动联调架', revision='A2', configuration='实验台',
                                                 condition='规定工作包线', basis='设计'))
        self.assertEqual([(c['connection'], c['left'], c['right'], c['status']) for c in summary['checks']],
                         [('T3', '24', '12', 'fails'), ('T4', '800', '900', 'holds'), ('T5', '16', '8', 'fails')])
        self.assertEqual(summary['missing'][0]['connection'], 'T7')
        self.assertEqual(summary['missing'][0]['source'], dict(file='measurements.csv', row=20))
        self.assertGreaterEqual(len(summary['warnings']), 3)
        self.assertEqual(set(result['files']), set(raw) | {MODEL, INDEX})
        refs = locations(summary)
        self.assertEqual(refs['measurements.csv', 12]['valueColumn'], 9)
        self.assertEqual(refs['ratings.csv', 2]['valueColumn'], 7)
        self.assertEqual(refs['measurements.csv', 4]['key'], "Register::D_M::'P_输入'::startupCurrent")
        self.assertEqual(refs['ratings.csv', 2]['key'], 'Register::C_L01::steadyCurrentLimit')
        for f, blob in raw.items():
            self.assertEqual(result['files'][f], blob)
            reader = csv.reader(io.StringIO(blob.decode('utf-8-sig'), newline=''), strict=True)
            next(reader)
            for fields in reader:
                if not fields:
                    continue
                r = refs[f, reader.line_num]
                if r['kind'] == 'parameter':
                    self.assertEqual(fields[r['valueColumn']], r['value'])

    def test_real_row_conflicts_scope_and_missing_circuit_reject_the_entire_import(self):
        raw = real()
        for name, old, new, reason in (
            ('ratings.csv', 'L01', 'L99', '未知回路'),
            ('ratings.csv', 'A2', 'A3', '单一范围'),
            ('measurements.csv', '规定工作包线', '停车检修', '单一范围'),
            ('measurements.csv', 'M,输入', 'M,输出', '未知端点'),
            ('wiring.csv', 'PDU,电源入口', '不存在,电源入口', '未知端点'),
            ('wiring.csv', '直流电源,中间端子', '直流电源,直流负载', '冲突'),
            ('wiring.csv', '电气,配接,,,', '流体,配接,,,', '用途'),
        ):
            with self.subTest(name=name, new=new), self.assertRaisesRegex(ValueError, reason):
                prepare(substitute(raw, name, old, new))
        duplicate = raw['measurements.csv'].splitlines()[11].replace(b',24,V', b',48,V')
        with self.assertRaisesRegex(ValueError, '冲突'):
            prepare({**raw, 'measurements.csv': raw['measurements.csv'] + b'\n' + duplicate})

    @skipUnless(HAS_TOOLS, 'the two packaged compilers are needed for actual Desk verification')
    def test_create_revise_and_read_back_real_register_with_both_compilers(self):
        from nrts.engineering.desk import Desk
        from nrts.engineering.registers import review
        raw = real()
        built = prepare(raw)
        with TemporaryDirectory() as scratch, patch.dict(os.environ, {
            'NRTS_STORAGE': str(Path(scratch) / 'native'),
            'SYSMLV2_CACHE_DIR': str(Path(scratch) / 'cache'),
            'NRTS_SYSML': str(RUNTIME / 'nrts/sysmlv2.exe'),
            'NRTS_LIB': str(RUNTIME / 'nrts/library'),
        }):
            d = Desk(Path(scratch) / 'workspace', RUNTIME, flexo=False)
            try:
                password = secrets.token_urlsafe(28)
                d.access.setup('owner', password)
                a = d.access.lookup(d.access.login('owner', password))
                project = d.create(a, '登记表工作台复核', built['files'], shared=False, rules=built['rules'])
                pid, rid = project['project'], project['revision']
                info = d.info(a, pid)
                idx, summary = info['index'], info['revision']['summary']
                self.assertFalse(summary['checkable'])
                self.assertEqual(summary['register']['state'], 'verified')
                self.assertEqual(summary['native']['status'], 'pass')
                self.assertEqual(summary['native']['errors'], 0)
                self.assertEqual([r['status'] for r in summary['rules']], ['fails', 'holds', 'fails'])
                self.assertEqual(len(idx['links']), 15)
                self.assertEqual(len(idx['parameters']), 59)
                self.assertTrue(all(p['editable'] for p in idx['parameters']))
                lines = {obj['key']: obj['line'] for obj in idx['objects']}
                links = {link['key']: link for link in idx['links']}
                for row in built['summary']['rows']:
                    self.assertEqual(lines[row['key']], row['modelLine'])
                    if row['kind'] == 'connection':
                        edge = links[row['key']]
                        self.assertEqual((edge['source'], edge['target']), (row['sourceKey'], row['targetKey']))
                branch = d.fork(a, pid, rid, '联调台改值')['branch']
                refs = locations(built['summary'])
                updates = [dict(file='measurements.csv', row=n, key=refs['measurements.csv', n]['key'], value=v)
                           for n, v in [(12, '12'), (16, '8')]]
                plan = d.preview(a, pid, branch, rid, 'register', dict(edits=updates))
                self.assertTrue(plan['summary']['checkable'])
                self.assertEqual(plan['summary']['native']['status'], 'pass')
                self.assertEqual(plan['summary']['register']['counts']['unmatched'], 1)
                self.assertEqual([r['status'] for r in plan['summary']['rules']], ['holds'] * 3)
                self.assertEqual(set(plan['changes']), {row['key'] for row in updates})
                commit = d.save(a, plan['token'], '修改两个接口登记值', scope=(pid, branch, rid))
                corrected = substitute(raw, 'measurements.csv', '供给电压,24,V', '供给电压,12,V')
                corrected = substitute(corrected, 'measurements.csv', '发送位宽,16,位', '发送位宽,8,位')
                rebuilt = prepare(corrected)
                self.assertEqual(built['rules'], rebuilt['rules'])
                self.assertEqual(d.v.raw(d.info(a, pid, branch)['revision']), rebuilt['files'])
                self.assertEqual(d.v.raw(d.info(a, pid)['revision']), built['files'])
                source = review(d, a, pid, branch, commit['revision'], lookup=('measurements.csv', 12))
                self.assertTrue(source['paired'])
                self.assertIn('供给电压,12,V', source['text'])
                self._replay_real(d, a, pid, rid, branch, commit['revision'], raw, corrected, refs)
            finally:
                d.close()

    def _replay_real(self, d, a, pid, start, branch, head, raw, corrected, refs):
        """Exercise three independently edited copies of the same source file."""
        left = refs['measurements.csv', 12]['key']
        startup = refs['measurements.csv', 4]['key']
        switched = {k: blob.replace('实验台'.encode(), '另一构型'.encode()) for k, blob in corrected.items()}
        forged = prepare(switched)['files']
        self.assertEqual(forged[MODEL], prepare(corrected)['files'][MODEL])
        with self.assertRaises(ValueError):
            d.preview(a, pid, branch, head, 'attach', dict(files={k: v for k, v in forged.items() if k != MODEL}))
        restore = d.preview(a, pid, branch, head, 'undo', dict(target=head, keys=[left]))
        self.assertEqual(restore['changes'], [left])
        self.assertEqual(restore['summary']['register']['state'], 'verified')
        self.assertEqual(restore['summary']['register']['failed'], 1)
        self.assertFalse(restore['summary']['checkable'])

        def independent(name, key, value):
            b = d.fork(a, pid, start, name)['branch']
            plan = d.preview(a, pid, b, start, 'parameters', dict(changes={key: value}))
            self.assertEqual(plan['summary']['register']['state'], 'verified')
            src = d.save(a, plan['token'], name, scope=(pid, b, start))
            return dict(branch=b, source=src['revision'])

        other = independent('电机启动电流登记为四安培', startup, '4')
        competing = independent('联调台供给改为十一伏', left, '11')
        clash = d.preview(a, pid, branch, head, 'combine', competing)
        self.assertEqual([(v['kind'], v['key']) for v in clash['conflicts']], [('parameter', left)])
        chosen = d.preview(a, pid, branch, head, 'combine', dict(competing, choices={left: 'incoming'}))
        self.assertTrue(chosen['summary']['checkable'])
        self.assertEqual(chosen['summary']['register']['state'], 'verified')
        self.assertEqual(chosen['changes'], [left])
        merged = d.preview(a, pid, branch, head, 'combine', other)
        self.assertTrue(merged['summary']['checkable'])
        self.assertEqual(merged['summary']['register']['state'], 'verified')
        self.assertEqual(merged['changes'], [startup])
        d.save(a, merged['token'], '联调端口与启动电流登记合并', scope=(pid, branch, head))
        expected = substitute(corrected, 'measurements.csv', '启动电流,3,A', '启动电流,4,A')
        self.assertEqual(d.v.raw(d.info(a, pid, branch)['revision']), prepare(expected)['files'])
        self.assertEqual(d.v.raw(d.info(a, pid)['revision']), prepare(raw)['files'])
