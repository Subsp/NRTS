"""Offline transport checks. Real process, loopback and ledger; a synthetic provider.

The only transient test server is the normal one-turn loopback channel. No
external model service, API keys, session data or actual user files are needed.
"""
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from nrts.engineering import conversation as dialog
from nrts.engineering.agent import provider
from nrts.engineering.desk import Desk

ROOT = Path(__file__).resolve().parents[1]
# This process uses the same line protocol as bridge.py, with no file or remote service calls.
CHILD = r"""
import json, os, socket, sys, threading

mode = sys.argv[1]
model = sys.argv[sys.argv.index('-m')+1]
def send(obj):
    print(json.dumps(obj), flush=True)
def item(what, **fields):
    send(dict(type='item.completed', item=dict(type=what, **fields)))

assert '--no-read-memories' in sys.argv
assert 'project_doc_max_bytes=0' in sys.argv
assert 'NRTS_PRIVATE_VALUE' not in os.environ
assert 'NRTS_DESK_GRANT' not in os.environ
assert 'PYTHONPATH' not in os.environ
assert sys.stdin.buffer.read().strip()
if mode == 'unsupported':
    send(dict(type='turn.failed', message='unknown model, server diagnostic secret'))
    raise SystemExit(17)

port, token = os.environ.pop('NRTS_TURN_LINK').split('.', 1)
def request(**fields):
    with socket.create_connection(('127.0.0.1', int(port)), timeout=10) as conn:
        conn.sendall(json.dumps(dict(fields, key=token)).encode() + b'\n')
        return json.loads(conn.makefile('rb').readline())

specs = request(discover=True)
names = {s['name'] for s in specs}
assert {'parameters','preview_many','checks','impact'} <= names
assert not names.intersection({'save','decide','submit','difference'})
send(dict(type='turn.started', **({'model':'unexpected'} if mode == 'inconsistent' else {})))
read = request(name='parameters', arguments={'query':'rate'})
assert read['ok'] and read['data']['rows'][0]['value'] == '51'
if mode == 'hang':
    threading.Event().wait(45)
if mode != 'missing':
    item('mcp_tool_call', server='nrts', tool='parameters', status='completed')
item('tool_call', tool='other-tool' if mode == 'external' else 'exec')
if mode == 'broken':
    send(['unexpected','provider','data'])
if mode == 'duplicate':
    item('mcp_tool_call', server='nrts', tool='parameters', status='completed')
if mode == 'bad-ref':
    evidence = [read['receipt'] + 1]
else:
    evidence = [read['receipt']]
item('agent_message', text=json.dumps(dict(type='finding',message='simulated rate 51',
                                           evidence=evidence,display=0)))
report = 'different-model' if mode == 'mismatch' else model
send(dict(type='turn.completed', **({} if mode == 'absent' else {'model':report})))
"""


class LocalChannel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        runtime = Path(os.getenv('DESK_RUNTIME', ROOT/'runtime'))
        d = cls.d = Desk(Path(cls.temp.name), runtime, flexo=False, validate_runtime=False)
        pw = secrets.token_urlsafe(28)
        d.access.setup('Owner', pw)
        cls.sid = d.access.login('Owner', pw)
        cls.actor = d.access.lookup(cls.sid)
        model = b'package Demo { private import ScalarValues::*; part unit { attribute rate : Integer = 51; } }'
        first = d.create(cls.actor, 'Channel test', {'demo.sysml':model}, shared=False)
        cls.p, cls.r, cls.b = first['project'], first['revision'], first['branch']

    @classmethod
    def tearDownClass(cls):
        cls.d.close()
        cls.temp.cleanup()

    def setUp(self):
        self.turns = dialog.Turns(self.d)

    def ask(self, mode):
        fake_key = secrets.token_urlsafe(25)
        args = dict(model='gpt-6.2-sol', consent=True, question='read the rate')
        cmd = [sys.executable, '-I', '-B', '-c', CHILD, mode, '-m', 'unset', '-']
        with patch.dict(os.environ, NRTS_PRIVATE_VALUE=fake_key, NRTS_DESK_GRANT=fake_key), \
             patch.object(provider, 'discover', return_value=sys.executable), \
             patch.object(provider, 'command', return_value=cmd) as launch:
            result = self.turns.ask(self.actor, self.sid, self.p, self.b, self.r, args)
            launch.assert_called_once()
            self.assertNotIn(fake_key, json.dumps(result))
            self.assertNotIn('server diagnostic secret', json.dumps(result))
            return result

    def test_model_name_absence_and_mismatch(self):
        ok = self.ask('ok')
        self.assertTrue(ok['ok'], ok)
        self.assertEqual(ok['model'], 'gpt-6.2-sol')
        self.assertEqual(ok['reported'], 'gpt-6.2-sol')
        self.assertEqual(ok['events'][0]['tool'], 'parameters')
        self.assertEqual(ok['targets'][0]['key'], 'Demo::unit::rate')
        absent = self.ask('absent')
        self.assertTrue(absent['ok'])
        self.assertIsNone(absent['reported'])
        for mode in ('mismatch','inconsistent'):
            with self.subTest(mode=mode):
                rejected = self.ask(mode)
                self.assertFalse(rejected['ok'])
                self.assertIn('模型', rejected['error'])
                self.assertNotIn('message', rejected)
                self.assertNotIn('citations', rejected)
                self.assertFalse(self.turns.history)

    def test_reject_unknown_tools_or_invalid_receipts(self):
        for mode in ('missing','duplicate','external','bad-ref','broken','unsupported'):
            with self.subTest(mode=mode):
                response = self.ask(mode)
                self.assertFalse(response['ok'])
                self.assertNotIn('message', response)
                self.assertNotIn('proposal', response)
                self.assertNotIn('citations', response)
                if mode == 'unsupported':
                    self.assertIn('重新授权', response['error'])
                    self.assertEqual(response['events'], [])
                elif mode == 'external':
                    self.assertIn('未授权', response['error'])
                elif mode in ('missing','duplicate'):
                    self.assertIn('调用数', response['error'])
                elif mode == 'bad-ref':
                    self.assertIn('引用', response['error'])
                self.assertFalse(self.turns.history)

    def test_actual_process_stop_and_reauthorize(self):
        answers = []
        worker = threading.Thread(target=lambda: answers.append(self.ask('hang')))
        worker.start()
        try:
            deadline = time.monotonic()+12
            while self.turns.status(self.sid)['calls'] != 1:
                if time.monotonic() > deadline or not worker.is_alive():
                    self.fail('did not reach the loopback query')
                worker.join(.05)
            status = self.turns.status(self.sid)
            self.assertTrue(status['running'])
            self.assertGreater(status['elapsed'], 0)
            self.assertEqual(status['events'][0]['tool'], 'parameters')
        finally:
            self.turns.stop(self.sid)
            worker.join(12)
        self.assertFalse(worker.is_alive())
        self.assertFalse(answers[0]['ok'])
        self.assertIn('取消', answers[0]['error'])
        self.assertFalse(self.turns.history)
        self.assertFalse(self.turns.status(self.sid)['running'])
        self.assertFalse(list((self.d.root/'temp').glob('turn-*')))
        self.assertTrue(self.ask('ok')['ok'])

    def test_timeout_no_late_results(self):
        with patch.object(dialog, 'TURN_SECONDS', 2.2):
            result = self.ask('hang')
        self.assertFalse(result['ok'])
        self.assertIn('超时', result['error'])
        self.assertNotIn('message', result)
        self.assertFalse(self.turns.history)
        self.assertFalse(list((self.d.root/'temp').glob('turn-*')))


if __name__ == '__main__':
    unittest.main()

