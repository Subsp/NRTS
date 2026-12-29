"""Run with python -B -m unittest discover -s engineering/extensions/multilayer -v."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from multilayer import stackup
from multilayer.audit import audit
from multilayer.drawing import schematic
from multilayer.engine import facts
from multilayer.input import Halt, unique_json
from multilayer.knowledge import K, parse_model
from multilayer.parts import FP, LIB, convert_geometry, networks
from multilayer.recheck import verify
from multilayer.system import emit, parse
from multilayer.workflow import context, model

ROUTER = os.environ.get('NRTS_ROUTER', HERE / ('router.exe' if os.name == 'nt' else 'router'))
NATIVE = all(os.environ.get(name) for name in ('NRTS_LIB', 'NRTS_OPENSYSML', 'NRTS_SYSML', 'NRTS_NGSPICE'))


def source(key):
    return (HERE / 'examples' / (key + '.sysml')).read_text(encoding='utf-8')


def read(path):
    return json.loads(path.read_bytes())


def run(key, output, *args, expected=0, environment=None):
    cmd = [sys.executable, '-B', '-X', 'utf8', str(HERE / 'run.py'), '--model',
           str(HERE / 'examples' / (key + '.sysml')), '--out', str(output), *map(str, args)]
    env = os.environ.copy()
    env.update(environment or {})
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                          env=env, timeout=480, cwd=output.parent)
    if proc.returncode != expected:
        raise AssertionError((proc.returncode, proc.stdout[:600], proc.stderr[-500:]))
    return read(output / 'report.json')


class Models(unittest.TestCase):
    def test_examples_round_trip(self):
        counts = {'A02': (4, 8, 3), 'B100': (15, 204, 100), 'B144': (15, 292, 144),
                  'W96': (14, 196, 96), 'H12': (93, 423, 136), 'M16': (72, 192, 42)}
        for key, expected in counts.items():
            with self.subTest(key=key):
                design = parse(source(key))
                self.assertEqual(emit(design), source(key))
                stats = facts(design)
                self.assertEqual(tuple(stats[k] for k in ('parts', 'connectedPins', 'networks')), expected)
                view = context(design, source(key))
                self.assertEqual(len(view['schematic']['pins']), stats['ports'])
                self.assertEqual(set(view['nets']), set(networks(design['parts'])))
                ElementTree.fromstring(schematic(view))

    def test_declarative_profiles(self):
        self.assertEqual(len(stackup.choices()), 11)
        for key, stack in stackup.choices().items():
            design, text = model(source('B100'), key)
            self.assertEqual(parse(text), design)
            self.assertEqual(len(set(stack['order'])), stack['count'])
            planes = {'G4': [2], 'G6': [2, 5], 'G8': [2, 7], 'G10': [2, 9], 'G12': [2, 5, 8, 11]}
            self.assertEqual([i for i, layer in enumerate(stack['order'], 1)
                              if layer in stackup.reserved(design)], planes.get(key, []))
            self.assertAlmostEqual(stack['nominalMm'], 1.6, places=3)
        self.assertEqual(len(FP), 24)
        self.assertEqual(len(LIB), 41)

    def test_duplicate_pad_rejected(self):
        raw = K.files['PackageGeometry.sysml']
        bad = raw.replace('incrementX : LengthValue = 1.55 [mm]', 'incrementX : LengthValue = 0 [mm]', 1)
        self.assertNotEqual(bad, raw)
        with self.assertRaises(ValueError):
            convert_geometry(parse_model(bad, 'PackageGeometry.sysml').pattern1)

    def test_model_tampering(self):
        text = source('A02')
        for old, new in [(K.id, '0'*64), ('R1.p1 to', 'R1.p2 to'), ('R1.p1 to', 'R1.p3 to'),
                         ('0.22 [mm]', '0.001 [mm]'), ('part R1[1]', 'part R1[2]'),
                         ('minimumTrace {', 'unboundRule {'), ('n_VOUT;', 'n_OTHER;')]:
            with self.subTest(change=new):
                changed = text.replace(old, new, 1)
                self.assertNotEqual(changed, text)
                with self.assertRaises(Halt):
                    parse(changed)

    def test_typed_edit(self):
        base = source('H12')
        design, text = model(base, 'G8', ['R40=20k'])
        self.assertEqual(next(p['value'] for p in design['parts'] if p['ref'] == 'R40'), '20k')
        self.assertEqual(parse(text)['stack'], 'G8')
        self.assertEqual(source('H12'), base)
        for edits in (['X1=3k'], ['R404=2k'], ['R40=2k', 'R40=3k'], ['R40=abc'], ['R40=1k\n.end']):
            with self.assertRaises(Halt):
                model(base, edits=edits)

    def test_serialization_limits(self):
        for bad in ('{"x":1,"x":2}', '[NaN]', '[Infinity]', b'\xff'):
            with self.assertRaises(Halt):
                unique_json(bad)
        with self.assertRaises(Halt):
            unique_json('["123"]', limit=3)

    def test_inspect_is_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'preview'
            report = run('A02', path, '--inspect', '--router', 'absent')
            self.assertEqual(report['status'], 'inspected')
            self.assertFalse(report['eligible'] or report['writeAllowed'] or report['releaseAllowed'])
            self.assertFalse((path / 'board.json').exists())
            self.assertEqual((path / 'Circuit.sysml').read_text(encoding='utf-8'), source('A02'))
            for name, checksum in report['files'].items():
                self.assertEqual(hashlib.sha256((path / name).read_bytes()).hexdigest(), checksum)
            same = run('A02', path, '--inspect', '--set', 'R1=12k', expected=2)
            self.assertEqual(same, report)

    def test_missing_executables_never_approve(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            a = run('A02', path / 'a', '--router', 'absent', expected=3)
            self.assertEqual(a['error']['code'], 'router')
            b = run('A02', path / 'b', '--preflight', expected=2, environment={'NRTS_SYSML': ''})
            self.assertEqual(b['error']['code'], 'runtime')
            self.assertFalse(a['eligible'] or b['eligible'])


@unittest.skipUnless(Path(ROUTER).is_file(), '需要自行编译的布线器')
class Routing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.root = Path(cls.folder.name)
        cls.path = cls.root / 'main'
        cls.report = run('H12', cls.path, '--via-study', '--router', Path(ROUTER).resolve())
        cls.design = parse(source('H12'))
        cls.packet = read(cls.path / 'board.json')

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_trace_review(self):
        report = self.report
        self.assertEqual((report['geometry'], report['connected'], report['planes']), ('passed', 136, 'pending'))
        self.assertFalse(report['eligible'] or report['nativeChecked'] or report['fillChecked'])
        measured = verify(self.design, report['modelHash'], self.packet)
        self.assertTrue(measured['ok'])
        self.assertFalse(audit(self.design, self.packet['board'], require_planes=True)['ok'])
        self.assertEqual(len(list(self.path.glob('Board-L*.svg'))), 6)
        for path in self.path.glob('*.svg'):
            ElementTree.parse(path)
        fresh = run('H12', self.root / 'fresh', '--recheck', self.path / 'board.json')
        self.assertEqual(fresh['status'], 'rechecked')
        self.assertEqual(fresh['connected'], 136)

    def test_faults_on_copper(self):
        def remove_net(board):
            net = board['tracks'][0]['net']
            board['tracks'] = [t for t in board['tracks'] if t['net'] != net]
        def invade(board):
            plane = next(iter(stackup.reserved(self.design)))
            next(t for t in board['tracks'] if t['net'] != 'GND')['layer'] = plane
        changes = {
            'missing net': remove_net,
            'missing via': lambda b: b['vias'].pop(),
            'unknown layer': lambda b: b['tracks'][0].update(layer=999),
            'reference trespass': invade,
            'thin track': lambda b: b['tracks'][0].update(width=.001),
            'oversize drill': lambda b: b['vias'][0].update(drill=.64),
            'short': lambda b: b['tracks'].append(dict(b['tracks'][0], net='VIN' if b['tracks'][0]['net']!='VIN' else 'GND')),
            'locked part': lambda b: b['placed']['X1'].__setitem__(0, 1),
            'layer change': lambda b: b['stackup'].update(count=8),
        }
        for name, change in changes.items():
            with self.subTest(fault=name):
                board = copy.deepcopy(self.packet['board'])
                change(board)
                self.assertFalse(audit(self.design, board)['ok'])

    def test_reject_false_receipt(self):
        for key in ('modelHash', 'knowledgeId'):
            with self.assertRaises(Halt):
                verify(self.design, self.report['modelHash'], dict(self.packet, **{key: '0' * 64}))
        for key in ('pads', 'boxes'):
            packet = copy.deepcopy(self.packet)
            packet['board'][key] = []
            with self.assertRaises(Halt):
                verify(self.design, self.report['modelHash'], packet)
        bad = copy.deepcopy(self.packet)
        bad['board']['tracks'][0]['layer'] = 999
        bad['board']['ok'] = True
        case = self.root / 'fault.json'
        case.write_text(json.dumps(bad), encoding='utf-8')
        result = run('H12', self.root / 'rerun', '--recheck', case, expected=2)
        self.assertEqual(result['error']['code'], 'geometry')

    def test_slide_invariants(self):
        study = read(self.path / 'via-study.json')
        original = self.packet['board']
        self.assertFalse(study['eligible'])
        if study['selectedIndex'] is None:
            self.assertFalse(any(t['valid'] for t in study['trials']))
            self.assertFalse((self.path / 'revision').exists())
            return
        selected = study['trials'][study['selectedIndex']]
        self.assertTrue(K.ViaStudy.SlideAllowed(**selected['inputs']))
        revised = read(self.path / 'revision' / 'board.json')
        self.assertTrue(verify(self.design, self.report['modelHash'], revised)['ok'])
        candidate = revised['board']
        self.assertEqual(original['placed'], candidate['placed'])
        self.assertEqual(sum(a != b for a, b in zip(original['vias'], candidate['vias'], strict=True)), 1)
        self.assertEqual(original['routing']['length'], candidate['routing']['length'])

    def test_fixed_stack_comparison(self):
        r = run('B100', self.root / 'matrix', '--matrix', 'S4', 'G6', '--router', Path(ROUTER).resolve())
        self.assertEqual(r['status'], 'compared')
        self.assertEqual({q['placementHash'] for q in r['results']}, {r['placementHash']})
        self.assertEqual([q['connected'] for q in r['results']], [100, 100])


@unittest.skipUnless(NATIVE, '需要配套的两个模型内核和仿真器')
class Electrical(unittest.TestCase):
    def test_reject_before_router(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'reject'
            r = run('H12', path, '--router', 'missing', '--set', 'R40=20k', '--preflight', expected=3)
            self.assertEqual((r['preflight'], r['geometry']), ('blocked', 'not-run'))
            self.assertFalse((path / 'board.json').exists() or r['gate']['routingAllowed'])
            self.assertTrue(r['failedChecks'])
            self.assertEqual(r['bindings'], 423)

    def test_measurements_and_receiver(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'inspect'
            r = run('H12', path, '--inspect', '--preflight')
            self.assertEqual((r['preflight'], r['bindings'], r['measurements']), ('passed', 423, 67))
            self.assertFalse(r['eligible'] or r['nativeChecked'])
            self.assertGreater(r['wiringChecks'], r['bindings'])


if __name__ == '__main__':
    unittest.main()
