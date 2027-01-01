"""Exercise the split editor against a temporary NRTS library and the real OpenSysML server."""
import json
import os
import secrets
import tempfile
import unittest
from pathlib import Path

from nrts.engineering.desk import Desk
from nrts.engineering.editor import EditorSessions

BASE = Path(__file__).resolve().parents[1]
RUNTIME = Path(os.getenv('NRTS_TEST_EDITOR_RUNTIME', BASE/'runtime'))
SOURCE = 'package Drive { part motor { port control; } }'


@unittest.skipUnless((RUNTIME/'sysml-lsp.exe').is_file(), 'Restore the OpenSysML tools first')
class EditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = tempfile.TemporaryDirectory()
        cls.addClassCleanup(root.cleanup)
        cls.desk = d = Desk(Path(root.name), RUNTIME, flexo=False, validate_runtime=RUNTIME == BASE/'runtime')
        cls.addClassCleanup(d.close)
        password = secrets.token_urlsafe(28)
        d.access.setup('owner', password)
        cls.sid = d.access.login('owner', password)
        cls.admin = d.access.lookup(cls.sid)
        row = d.create(cls.admin, '集成验证', {'drive.sysml': SOURCE.encode()}, shared=False)
        cls.p, cls.r, cls.main = row['project'], row['revision'], row['branch']
        cls.b = d.fork(cls.admin, cls.p, cls.r, '草稿验证')['branch']
        cls.sha = d.source(cls.admin, cls.p, cls.r, 'drive.sysml')['sha']
        for user, role, areas in [('observer', 'reader', []), ('limited', 'engineer', ['Drive::motor'])]:
            d.access.set_user(cls.admin, user, role, [cls.p], areas, password)
            sid = d.access.login(user, password)
            setattr(cls, user, (d.access.lookup(sid), sid))

    def setUp(self):
        self.pool = EditorSessions(self.desk, maximum=2)
        self.addCleanup(self.pool.retire)
        self.request = dict(p=self.p, b=self.b, r=self.r, file='drive.sysml', tab=secrets.token_hex(12),
                            seq=0, action='sync', sha=self.sha)

    def call(self, identity=None, **opts):
        actor, session = identity or (self.admin, self.sid)
        return self.pool.request(actor, session, {**self.request, **opts})

    def test_live_diagnostics_recovery_and_revision_isolation(self):
        self.assertFalse(self.call()['diagnostics'])
        old = self.desk.panel.present(self.admin, self.p, self.r, {})
        self.assertTrue(self.call(text='package Drive {', seq=1)['diagnostics'])
        edit = SOURCE.replace('port control;', 'port control; port sensor;')
        value = self.call(text=edit, seq=2)
        self.assertFalse(value['diagnostics'])
        self.assertTrue(any(n.get('fqn') == 'Drive::motor::sensor' for n in value['graph']['nodes']))
        self.assertTrue(self.call(seq=1)['stale'])
        with self.assertRaises(ValueError):
            self.call(seq=2, text=edit+' ')
        self.assertEqual(self.desk.source(self.admin, self.p, self.r, 'drive.sysml')['text'], SOURCE)
        self.assertEqual(self.desk.panel.present(self.admin, self.p, self.r, {})['stamp'], old['stamp'])
        self.assertFalse(any(n.get('fqn') == 'Drive::motor::sensor' for n in old['graph']['nodes']))

    def test_same_tab_id_on_different_accounts(self):
        self.assertTrue(self.call(text='package Drive {', seq=2)['diagnostics'])
        self.assertFalse(self.call(self.observer)['diagnostics'])
        self.assertEqual(len(self.pool.buffers), 2)
        self.pool.retire(self.sid)
        self.assertEqual(len(self.pool.buffers), 1)
        self.call(self.observer, action='close')
        self.assertFalse(self.pool.buffers)

    def test_readers_can_inspect_but_cannot_modify_source(self):
        for user in (self.observer, self.limited):
            self.assertFalse(self.call(user)['diagnostics'])
            with self.assertRaises(PermissionError):
                self.call(user, text=SOURCE+' ', seq=2)
        with self.assertRaises(ValueError):
            self.call(b=self.main, text=SOURCE+' ')
        with self.assertRaises(ValueError):
            self.call(text=SOURCE+' ', sha='stale')

    def test_only_language_queries_on_the_named_model(self):
        hover = self.call(action='hover', line=0, column=23)
        self.assertIn('motor', json.dumps(hover))
        for change in [dict(action='workspace/executeCommand'), dict(file='../unknown.sysml'),
                       dict(action='completion', line=0, column=-1), dict(tab='bad')]:
            with self.assertRaises(ValueError):
                self.call(**change)
        links = self.call(action='references', line=0, column=23)
        self.assertNotIn('file://', json.dumps(links))

    def test_evicted_tab_can_rebuild_without_publishing(self):
        for i in range(4):
            self.assertFalse(self.call(tab=secrets.token_hex(15))['diagnostics'])
        self.assertEqual(len(self.pool.buffers), 2)
        self.assertTrue(self.call(seq=6, text='package Drive {')['diagnostics'])
        self.assertFalse(self.call(seq=7)['diagnostics'])
        self.pool.retire()
        self.assertFalse(list((self.desk.root/'editor-temp').iterdir()))
