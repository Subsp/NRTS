"""User-facing lifecycle of the external client, with a disposable local project only.

The server and the standard I/O tool processes are real. External model startup
is forbidden here. Only one history test substitutes an explicit local response.
"""
import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
from http.client import HTTPConnection
from http.cookies import SimpleCookie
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

import nrts.engineering as engineering
from nrts.engineering import client_check, conversation
from nrts.engineering.agent import provider
from nrts.engineering.agent.contract import Answer
from nrts.engineering.desk import Desk
from nrts.engineering.host import Host
from nrts.engineering.vault import branch, digest


ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(engineering.__file__).resolve().parent
FIELD = 'Modeled::capture::sampleRate'
FILE = {'exercise.sysml': b"""package Modeled {
    private import ScalarValues::*;
    part capture {
        attribute sampleRate : Integer = 51;
        attribute depth : Integer = 8;
    }
}
"""}
TOOLS = {'overview', 'locate', 'topology', 'parameters', 'impact', 'preview'}


@asynccontextmanager
async def client(host, token):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(
        command=sys.executable, args=['-I', '-B', '-X', 'utf8', str(ENGINE/'assistant.py')],
        env={'NRTS_DESK_PORT':str(host.server_port), 'NRTS_DESK_GRANT':token})
    with open(os.devnull, 'w', encoding='utf8') as sink:
        async with stdio_client(params, errlog=sink) as (reader, writer):
            async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=45)) as session:
                await session.initialize()
                yield session


class AssistantLifecycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        runtime = Path(os.getenv('DESK_RUNTIME', ROOT/'runtime'))
        cls.d = d = Desk(Path(cls.temp.name), runtime, flexo=False, validate_runtime=False)
        cls.addClassCleanup(d.close)
        cls.password = secrets.token_urlsafe(26)
        d.access.setup('TestAdmin', cls.password)
        cls.owner = d.access.lookup(d.access.login('TestAdmin', cls.password))
        doc = d.create(cls.owner, 'Temporary client test', FILE, shared=False)
        change = d.fork(cls.owner, doc['project'], doc['revision'], 'Review copy')
        cls.x = dict(p=doc['project'], b=change['branch'], r=doc['revision'])
        cls.server = host = Host(d)
        cls.thread = threading.Thread(target=host.serve_forever, daemon=True)
        cls.thread.start()
        cls.addClassCleanup(host.server_close)
        cls.addClassCleanup(cls.thread.join, 4)
        cls.addClassCleanup(host.shutdown)

    def setUp(self):
        guard = patch.object(provider, 'discover', side_effect=AssertionError('outside model call'))
        self.outside = guard.start()
        self.addCleanup(guard.stop)
        self.sid = self.login()

    def tearDown(self):
        self.request('logout')
        self.outside.assert_not_called()
        self.assertFalse(self.d.plans)
        with self.d.v.db() as db:
            self.assertEqual(branch(db, self.x['p'], self.x['b'])['head'], self.x['r'])

    def request(self, operation, *, sid=None, **fields):
        host = self.server
        session = self.sid if sid is None else sid
        headers = {'Content-Type':'application/json', 'Origin':host.origin, 'X-NRTS':'engineering'}
        if session:
            headers['Cookie'] = host.cookie+'='+session
        conn = HTTPConnection('127.0.0.1', host.server_port, timeout=58)
        try:
            conn.request('POST', '/api', json.dumps(dict(op=operation, **fields)), headers)
            resp = conn.getresponse()
            cookie = SimpleCookie(resp.getheader('Set-Cookie', ''))
            token = cookie[host.cookie].value if host.cookie in cookie else ''
            return resp.status, json.loads(resp.read()), token
        finally:
            conn.close()

    def api(self, operation, **fields):
        status, result, _ = self.request(operation, **fields)
        self.assertEqual(status, 200, operation)
        return result

    def login(self, user='TestAdmin', password=None, old=''):
        status, _, sid = self.request('login', sid=old, user=user, password=password or self.password)
        self.assertEqual(status, 200)
        self.assertTrue(sid)
        return sid

    def grant(self):
        grant = self.api('grant', **self.x)
        self.assertEqual(grant['expires'], 900)
        return grant['grant']

    def audit(self, *secrets_used):
        events = self.d.events(self.owner, self.x['p'])
        self.assertTrue(events['intact'])
        transcript = json.dumps(events, ensure_ascii=False)
        self.assertFalse(any(secret in transcript for secret in secrets_used if secret))
        return events['events']

    def test_official_selfcheck_preserves_existing_client(self):
        token = self.grant()
        original = self.server.gate.grants[digest(token.encode())]
        async def use():
            async with client(self.server, token) as c:
                self.assertFalse((await c.call_tool('overview', {})).isError)
                # Run the exact same /api operation as the GUI, while the existing
                # external process is still alive at the same revision.
                result = await asyncio.to_thread(self.api, 'toolCheck', **self.x)
                self.assertTrue(result['ok'] and result['readback'] and result['revoked'])
                self.assertTrue(result['parameterChecked'])
                self.assertFalse(result['externalModel'])
                self.assertEqual(result['number'], 1)
                self.assertEqual(set(result['tools']), TOOLS)
                self.assertFalse(any(value in json.dumps(result) for value in (FIELD, token, self.sid)))
                check = await c.call_tool('parameters', {'query':'sampleRate'})
                self.assertFalse(check.isError)
                data = check.structuredContent
                sample = data['result'] if isinstance(data,dict) else data
                self.assertEqual([(row['key'],row['value']) for row in sample], [(FIELD,'51')])
        asyncio.run(use())
        self.assertIs(self.server.gate.grants.get(digest(token.encode())), original)
        self.assertFalse(any(g.get('purpose')=='check' for g in self.server.gate.grants.values()))
        history = self.audit(token, self.sid)
        self.assertTrue(any(e['action']=='toolCheck' and e['detail'].get('valid') for e in history))

    def test_selfcheck_no_numeric_parameters_and_reader_denial(self):
        doc = self.d.create(self.owner, 'No numeric sample', {'empty.sysml':b'package Plain { part sensor; }'},
                            shared=False)
        result = self.api('toolCheck', p=doc['project'], b=doc['branch'], r=doc['revision'])
        self.assertTrue(result['readback'] and result['revoked'])
        self.assertFalse(result['parameterChecked'])
        pwd = secrets.token_urlsafe(26)
        self.d.access.set_user(self.owner, 'ClientReader', 'reader', [self.x['p']], [], pwd)
        sid = self.login('ClientReader', pwd)
        for operation in ('grant', 'toolCheck'):
            self.assertEqual(self.request(operation, sid=sid, **self.x)[0], 403)
        self.assertNotEqual(self.request('toolCheck', p=doc['project'], b=doc['branch'], r=self.x['r'])[0], 200)
        self.assertFalse(any(g.get('purpose')=='check' for g in self.server.gate.grants.values()))

    def test_selfcheck_transport_failure_cleanup_and_minimal_scope(self):
        gate = self.server.gate
        tested = []
        sentinel = secrets.token_urlsafe(28)
        async def broken(state, port, token, *args):
            self.assertEqual(port, self.server.server_port)
            for operation in ('topology','locate','impact','preview'):
                with self.assertRaises(PermissionError):
                    gate.tool(token, {'tool':operation})
            self.assertEqual(gate.tool(token, {'tool':'overview'})['number'], 1)
            tested.append(digest(token.encode()))
            raise OSError(sentinel)
        token = self.grant()
        with patch.object(client_check, '_probe', side_effect=broken):
            code, body, _ = self.request('toolCheck', **self.x)
        self.assertEqual(code, 422)
        self.assertNotIn(sentinel, str(body))
        self.assertEqual(len(tested), 1)
        self.assertNotIn(tested[0], gate.grants)
        self.assertIn(digest(token.encode()), gate.grants)
        self.assertEqual(gate.tool(token, {'tool':'overview'})['number'], 1)
        self.assertFalse(next(e for e in self.audit(token, self.sid, sentinel)
                              if e['action']=='toolCheck')['detail']['valid'])

    def _while_reading(self, mode):
        """Pause immediately after a legitimate local read but before its response."""
        if mode == 'policy':
            pw = secrets.token_urlsafe(26)
            self.d.access.set_user(self.owner, 'TempTech', 'engineer', [self.x['p']], ['*'], pw)
            self.sid = self.login('TempTech', pw, old=self.sid)
        token = self.grant()
        key = digest(token.encode())
        prior = self.sid
        gate = self.server.gate
        reached = threading.Event()
        proceed = threading.Event()
        original = self.d.trace
        def pause(*args):
            data = original(*args)
            reached.set()
            if not proceed.wait(18):
                raise AssertionError('request did not retire in time')
            return data

        def retire():
            if mode == 'manual':
                r = self.api('revoke')
                self.assertTrue(r['revoked'])
                self.assertGreaterEqual(r['count'], 1)
            elif mode == 'replace':
                other = self.grant()
                self.assertEqual(gate.tool(other, {'tool':'overview'})['number'], 1)
            elif mode == 'expiry':
                # Advance only this test capability. Do not alter the host clock.
                with gate.lock:
                    gate.grants[key]['until'] = time.monotonic()-1
            elif mode == 'logout':
                self.api('logout')
            elif mode == 'relogin':
                self.sid = self.login(old=prior)
            elif mode == 'policy':
                self.d.access.set_user(self.owner, 'TempTech', 'reader', [self.x['p']], [])
            else:
                self.fail(mode)

        async def task():
            async with client(self.server, token) as c:
                read = await c.call_tool('overview', {})
                self.assertFalse(read.isError)
                with patch.object(self.d, 'trace', side_effect=pause):
                    job = asyncio.create_task(c.call_tool('impact', {'key':FIELD}))
                    try:
                        self.assertTrue(await asyncio.to_thread(reached.wait, 13))
                        await asyncio.to_thread(retire)
                    finally:
                        proceed.set()
                    first = await job
                next_read = await c.call_tool('parameters', {'query':'sampleRate'})
                for answer in (first, next_read):
                    self.assertTrue(answer.isError)
                    self.assertFalse(answer.structuredContent)
                    self.assertFalse(any(value in str(answer) for value in (FIELD, token, prior)))
        asyncio.run(task())
        actions = self.audit(token, prior)
        self.assertFalse(any(e['action']=='tool' and e['detail'].get('tool')=='impact' for e in actions))
        if mode in ('manual','replace','logout','relogin'):
            self.assertNotIn(key, gate.grants)
            reason = {'manual':'manual','replace':'replaced'}.get(mode,'logout')
            self.assertTrue(any(e['action']=='revoke' and e['detail'].get('reason')==reason for e in actions))
        if mode in ('logout','relogin','policy'):
            self.assertEqual(self.request('list', sid=prior)[0], 401)

    def test_manual_revocation_during_local_read(self):
        self._while_reading('manual')

    def test_replacement_during_local_read(self):
        self._while_reading('replace')

    def test_expiry_during_local_read(self):
        self._while_reading('expiry')

    def test_logout_during_local_read(self):
        self._while_reading('logout')

    def test_login_rotation_during_local_read(self):
        self._while_reading('relogin')

    def test_role_change_during_local_read(self):
        self._while_reading('policy')

    def test_external_revocation_preserves_web_dialogue(self):
        histories = []
        def local_reply(ledger, text, history, model, root, stats, cancel):
            histories.append(len(history))
            self.assertTrue(ledger.call('overview', {})['ok'])
            return Answer(type='finding', message='Synthetic local check', evidence=[1], display=0)
        args = dict(**self.x, model=self.server.gate.turns.model, consent=True, follow=True,
                    question='Synthetic read')
        with patch.object(conversation, 'invoke', side_effect=local_reply):
            self.assertTrue(self.api('ask', **args)['ok'])
            token = self.grant()
            self.api('revoke')
            self.assertTrue(self.api('ask', **args)['ok'])
            with self.assertRaises(PermissionError):
                self.server.gate.tool(token, {'tool':'overview'})
        self.assertEqual(histories, [0,1])


if __name__ == '__main__':
    unittest.main()

