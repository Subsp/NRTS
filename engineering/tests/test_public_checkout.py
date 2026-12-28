"""Public checkout contract. No private archive, external account or model endpoint."""
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from nrts.engineering import workflows, lab_runner
from nrts.engineering.desk import Desk
from nrts.engineering.vault import branch, revision

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples'
SIZES = dict(apollo=33, budget=1, lanes=1, motion=2, register=4, rig=1, valve=2)


class PublicAssets(unittest.TestCase):
    def test_seven_projects_and_source_bytes(self):
        with patch.dict(os.environ, NRTS_STUDIO_HOME=str(ROOT)):
            self.assertEqual(workflows.PUBLIC, set(SIZES))
            for key, size in SIZES.items():
                with self.subTest(case=key):
                    data = workflows.read_case(key)
                    expected = json.loads((EXAMPLES / (key + '.json')).read_bytes())
                    self.assertEqual(len(data), size)
                    self.assertEqual({k: sha256(v).hexdigest() for k, v in data.items()}, expected)
                    for name, payload in data.items():
                        self.assertTrue(payload == (EXAMPLES / key / name).read_bytes())

    def test_corrupt_local_override_is_not_silently_replaced(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, NRTS_STUDIO_HOME=tmp):
            root = Path(tmp) / 'examples'
            (root / 'budget').mkdir(parents=True)
            (root / 'budget.json').write_bytes((EXAMPLES / 'budget.json').read_bytes())
            (root / 'budget/PowerBudget.sysml').write_text('package Invalid {}', encoding='utf8')
            with self.assertRaises(ValueError):
                workflows.read_case('budget')
            self.assertEqual(len(workflows.read_case('motion')), 2)

    def test_receiver_source_is_not_an_installed_design_lab(self):
        env = dict(os.environ, NRTS_STUDIO_HOME=str(ROOT))
        code = """import runpy, sys
activate = runpy.run_path(sys.argv[1])['activate']
try:
    activate()
except ValueError:
    pass
else:
    raise AssertionError('reader was accepted as an active circuit lab')
activate(reader=True)
from nrts import placement, terminal_trace, net_segments
from nrts.launcher import prepare
"""
        subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', '-c', code, lab_runner.__file__],
                       env=env, check=True, timeout=45, cwd=ROOT)

    def test_runtime_sources_cover_expected_files(self):
        runtime = ROOT / 'runtime'
        pinned = json.loads((runtime / 'checksums.json').read_bytes())
        sources = json.loads((ROOT / 'tools/runtime.lock.json').read_bytes())
        fetched = [path for item in sources.values() for path in item['outputs']]
        self.assertEqual(len(set(fetched)), len(fetched))
        self.assertFalse(set(fetched).difference(pinned))
        self.assertTrue(all(v['url'].startswith(('https://repo.maven.apache.org/maven2/',
                                                 'https://github.com/')) for v in sources.values()))
        for name in pinned.keys() - set(fetched):
            self.assertEqual(sha256((runtime / name).read_bytes()).hexdigest(), pinned[name])


class PublicChanges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        runtime = ROOT / 'runtime'
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        home = Path(tmp.name)
        env = patch.dict(os.environ, NRTS_STUDIO_HOME=str(ROOT), NRTS_STORAGE=str(home / 'work'),
                         SYSMLV2_CACHE_DIR=str(home / 'cache'), NRTS_LIB=str(runtime / 'nrts/library'),
                         NRTS_SYSML=str(runtime / 'nrts/sysmlv2.exe'))
        env.start()
        cls.addClassCleanup(env.stop)
        cls.d = Desk(home / 'db', runtime, flexo=False)
        cls.addClassCleanup(cls.d.close)
        key = secrets.token_urlsafe(30)
        cls.d.access.setup('operator', key)
        cls.a = cls.d.access.lookup(cls.d.access.login('operator', key))

    def new_copy(self, key):
        return workflows.copy_case(self.d, self.a, {'case': key, 'name': 'copy ' + key,
                                                   'confirm': True, 'shared': False})

    def test_catalog_and_valve_import(self):
        catalog = workflows.catalog(self.d, self.a)
        self.assertEqual({k['key'] for k in catalog if k['available']}, set(SIZES))
        self.assertEqual(len(catalog), len(SIZES))
        item = self.new_copy('valve')
        with self.d.v.db() as db:
            files = revision(db, item['project'], item['revision'])['files']
        self.assertEqual(set(files), {'valve.sysml', 'requirements.sysml'})

    def test_power_change_and_restoration_keep_mainline_frozen(self):
        base = self.new_copy('budget')
        pid, head = base['project'], base['revision']
        fork = self.d.fork(self.a, pid, head, 'larger processor')['branch']
        original = workflows.read_case('budget')

        def change(rid, part, value):
            preview = self.d.preview(self.a, pid, fork, rid, 'parameters', {'changes': {part: value}})
            return self.d.save(self.a, preview['token'], 'check available power')['revision']

        blocked = change(head, 'PowerBudget::processor::demandWatts', '85')
        recovered = change(blocked, 'PowerBudget::source::availableWatts', '140')
        with self.d.v.db() as db:
            self.assertEqual(branch(db, pid, base['branch'])['head'], head)
            self.assertEqual(branch(db, pid, fork)['head'], recovered)
            for rid, power, state in ((head, '20', 'holds'), (blocked, '-5', 'fails'), (recovered, '15', 'holds')):
                summary = revision(db, pid, rid)['summary']
                rule, = summary['rules']
                self.assertEqual((rule['left'], rule['status']), (power, state))
                if state == 'fails':
                    self.assertFalse(summary['checkable'])
        self.assertEqual(original, workflows.read_case('budget'))

