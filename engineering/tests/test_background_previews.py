"""Regression checks for the local background preview lifecycle and human review boundary."""
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import secrets
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from nrts.engineering.desk import Desk
from nrts.engineering.host import Gateway
from nrts.engineering.vault import digest

SOURCE = b"""package Capture {
    private import ScalarValues::*;
    part detector {
        attribute width : Integer = 3840;
        attribute frameRate : Integer = 60;
    }
}
"""
KEY = 'Capture::detector::width'
FILE = 'Capture.sysml'


class BackgroundPreviews(unittest.TestCase):
    """Use the actual identity store, version store, SysML tools, and host dispatcher."""

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        root = Path(temp.name)
        tools = Path(os.getenv('DESK_RUNTIME') or os.getenv('NRTS_RUNTIME') or
                     Path(__file__).resolve().parents[1]/'runtime')
        env = dict(NRTS_STORAGE=str(root/'storage'), SYSMLV2_CACHE_DIR=str(root/'cache'))
        if (tools/'nrts/sysmlv2.exe').is_file() and (tools/'nrts/library').is_dir():
            env.update(NRTS_LIB=str(tools/'nrts/library'), NRTS_SYSML=str(tools/'nrts/sysmlv2.exe'))
        settings = patch.dict(os.environ, env)
        settings.start()
        cls.addClassCleanup(settings.stop)
        cls.d = Desk(root, tools, flexo=False)
        cls.addClassCleanup(cls.d.close)
        cls.users = {}
        cls.account('owner', 'admin', 2)
        cls.account('design', 'engineer', 2)
        cls.account('auditor', 'reviewer')
        cls.account('outside', 'engineer', area='Logic')

    @classmethod
    def account(cls, name, role, count=1, area='Capture'):
        password = secrets.token_urlsafe(28)
        access = cls.d.access
        if role == 'admin':
            access.setup(name, password)
        else:
            access.set_user(cls.users['owner'][0], name, role, ['*'], [area], password)
        for i in range(count):
            session = access.login(name, password)
            cls.users[name+('2' if i else '')] = (access.lookup(session), session)

    def setUp(self):
        self.g = Gateway(self.d)
        for obj in (self.g.bench, self.g.design, self.g.turns, self.g.previews):
            self.addCleanup(obj.close)
        initial = self.d.create(self.actor('owner'), secrets.token_hex(6), {FILE: SOURCE},
                                shared=False, rules=[dict(key=KEY, op='<=', value='4096',
                                                        label='有效像素不超过 4096')])
        self.p, self.main, self.r = (initial[k] for k in ('project', 'branch', 'revision'))
        self.b = self.fork()
        self.original = self.record()

    def actor(self, user):
        return self.users[user][0]

    def call(self, op, who='design', **payload):
        actor, session = self.users[who]
        return self.g.command(actor, op, payload, session)

    def record(self):
        """Read back actual version heads, history and review states, independent of queue state."""
        with self.d.v.db() as db:
            return tuple(tuple(tuple(row) for row in db.execute(sql, (self.p,))) for sql in (
                'SELECT id,head,state FROM branches WHERE project=? ORDER BY id',
                'SELECT id,number,prev,other FROM revisions WHERE project=? ORDER BY number',
                'SELECT id,state FROM reviews WHERE project=? ORDER BY id'))

    def fork(self):
        return self.d.fork(self.actor('design'), self.p, self.r, secrets.token_hex(4))['branch']

    def begin(self, user='design', kind='parameters', width=4096, **override):
        payload = dict(p=self.p, b=self.b, r=self.r, kind=kind,
                       options=dict(changes={KEY: str(width)}) if kind=='parameters' else {})
        payload.update(override)
        state = self.call('beginPreview', user, **payload)
        self.assertEqual(state['state'], 'running')
        self.assertNotIn('token', state)
        self.assertNotIn('report', state)
        return state['job']

    def finish(self):
        queue = self.g.previews
        with queue.lock:
            threads = list(queue.workers)
        for thread in threads:
            thread.join(90)
            self.assertFalse(thread.is_alive(), '后台预演未在 90 秒内结束')
        self.assertFalse(queue.busy())

    def inspect(self, job, user='design'):
        self.finish()
        state = self.call('previewState', user, job=job)
        self.assertEqual(state.get('state'), 'ready', state)
        self.assertNotIn('token', state)
        self.assertNotIn('report', state)
        report = self.call('previewResult', user, job=job)['report']
        self.assertNotIn('token', report)
        return report

    def accept(self, job, user='design'):
        response = self.call('acceptPreview', user, job=job)
        self.assertTrue(response['acked'])
        self.assertIn('token', response)
        self.assertEqual(self.call('previewState', user), {})
        return response['token']

    def save(self, token, user='design', **override):
        payload = dict(token=token, p=self.p, b=self.b, r=self.r, note='人工确认改动')
        payload.update(override)
        return self.call('save', user, **payload)['revision']

    def edit(self, branch, width, user='design'):
        plan = self.d.preview(self.actor(user), self.p, branch, self.r, 'parameters',
                              dict(changes={KEY: str(width)}))
        return self.save(plan['token'], user, b=branch, confirmation=plan['confirmSeal'])

    def proposal(self, token, head, user='design', **override):
        payload = dict(p=self.p, b=self.b, r=head, token=token, note='申请独立审查')
        payload.update(override)
        return self.call('submit', user, **payload)['review']

    def refuse_job(self, job, user='design'):
        for op in ('previewResult', 'acceptPreview', 'discardPreview'):
            with self.subTest(op=op), self.assertRaises((ValueError, PermissionError)):
                self.call(op, user, job=job)

    def plan_keys(self):
        with self.d.plock:
            return set(self.d.plans)

    @contextmanager
    def hold_generated(self, user='design'):
        """Pause only the worker's return, after real parsing and token creation."""
        original = self.d.preview
        started, release = threading.Event(), threading.Event()
        held = {}
        def pause(*args, **kwargs):
            value = original(*args, **kwargs)
            held['token'] = value['token']
            started.set()
            if not release.wait(45):
                raise RuntimeError('等待测试放行超时')
            return value
        with patch.object(self.d, 'preview', side_effect=pause):
            try:
                job = self.begin(user)
                self.assertTrue(started.wait(75))
                yield job, held['token']
            finally:
                release.set()
                self.finish()

    def test_result_is_session_bound_single_use_and_never_auto_saved(self):
        job = self.begin()
        report = self.inspect(job)
        self.assertEqual(report['mode'], 'edit')
        self.assertEqual(self.call('previewState', 'design2'), {})
        self.refuse_job(job, 'design2')
        self.assertEqual(self.record(), self.original)
        with self.assertRaises(ValueError):
            self.begin()
        token = self.accept(job)
        self.assertTrue(token)
        self.refuse_job(job)
        self.assertEqual(self.record(), self.original)
        with self.assertRaises(ValueError):
            self.save(token, 'design2')
        with self.assertRaises(ValueError):
            self.proposal(token, self.r)
        saved = self.save(token)
        self.assertNotEqual(saved, self.r)
        self.assertEqual(len(self.record()[1]), 2)
        self.assertEqual(self.record()[2], ())
        with self.assertRaises(ValueError):
            self.save(token)

    def test_view_is_required_before_accepting(self):
        job = self.begin()
        self.finish()
        with self.assertRaises(ValueError):
            self.call('acceptPreview', job=job)
        self.inspect(job)
        self.call('discardPreview', job=job)
        self.assertEqual(self.record(), self.original)

    def test_cannot_apply_to_sibling_even_at_same_revision(self):
        sibling = self.fork()
        expected = self.record()
        job = self.begin()
        self.inspect(job)
        self.call('info', p=self.p, b=sibling)
        token = self.accept(job)
        with self.assertRaises(ValueError):
            self.save(token, b=sibling)
        self.assertEqual(self.record(), expected)

    def test_discard_ready_invalidates_even_the_internal_plan(self):
        before = self.plan_keys()
        job = self.begin()
        self.inspect(job)
        token, = self.plan_keys()-before
        self.assertEqual(self.call('discardPreview', job=job), dict(discarded=True, running=False))
        self.assertNotIn(token, self.plan_keys())
        self.refuse_job(job)
        with self.assertRaises(ValueError):
            self.save(token)
        self.assertEqual(self.record(), self.original)

    def test_discard_running_erases_late_result(self):
        with self.hold_generated() as (job, token):
            self.assertTrue(self.g.previews.busy())
            for op in ('acceptPreview', 'previewResult'):
                with self.assertRaises(ValueError):
                    self.call(op, job=job)
            self.assertTrue(self.call('discardPreview', job=job)['running'])
            self.assertEqual(self.call('previewState'), {})
            self.assertTrue(self.g.previews.busy())
        self.assertNotIn(token, self.plan_keys())
        self.refuse_job(job)
        with self.assertRaises(ValueError):
            self.save(token)
        self.assertEqual(self.record(), self.original)

    def test_concurrent_save_invalidates_finished_preview(self):
        before = self.plan_keys()
        job = self.begin()
        self.inspect(job)
        old, = self.plan_keys()-before
        self.edit(self.b, 4000, 'design2')
        expected = self.record()
        self.assertEqual(self.call('previewState', job=job), dict(stale=True))
        self.refuse_job(job)
        self.assertNotIn(old, self.plan_keys())
        self.assertEqual(self.record(), expected)

    def test_discard_and_accept_have_a_single_winner(self):
        before = self.plan_keys()
        job = self.begin()
        self.inspect(job)
        token, = self.plan_keys()-before
        barrier = threading.Barrier(2, timeout=15)
        def compete(operation):
            barrier.wait()
            try:
                return self.call(operation, job=job)
            except ValueError:
                return {}
        with ThreadPoolExecutor(max_workers=2) as pool:
            discard, accept = pool.map(compete, ('discardPreview', 'acceptPreview'))
        self.assertNotEqual(bool(discard), bool(accept))
        self.assertEqual(self.record(), self.original)
        self.assertEqual(self.call('previewState'), {})
        if discard:
            self.assertTrue(discard['discarded'])
            self.assertNotIn(token, self.plan_keys())
        else:
            self.assertEqual(accept['token'], token)
            self.save(token)
            self.assertEqual(len(self.record()[1]), 2)

    def test_revoked_worker_releases_plan_without_client_polling(self):
        self.account('retired', 'engineer')
        with self.hold_generated('retired') as (job, token):
            self.call('setUser', 'owner', user='retired', role='reader', projects=[self.p],
                      areas=['Capture'])
        self.assertNotIn(token, self.plan_keys())
        self.assertIsNone(self.d.access.lookup(self.users['retired'][1]))
        self.assertEqual(self.call('previewState', 'retired'), dict(stale=True))
        self.refuse_job(job, 'retired')
        self.assertEqual(self.record(), self.original)

    def test_accepted_preview_is_rechecked_at_save(self):
        job = self.begin()
        self.inspect(job)
        token = self.accept(job)
        self.edit(self.b, 4000, 'design2')
        latest = self.record()
        with self.assertRaisesRegex(ValueError, '版本已更新'):
            self.save(token)
        self.assertNotIn(token, self.plan_keys())
        self.assertEqual(self.record(), latest)

    def test_advance_while_running_never_resurrects_contended_plan(self):
        report = self.d.preview(self.actor('design2'), self.p, self.b, self.r,
                                'parameters', dict(changes={KEY: '4000'}))
        with self.hold_generated() as (job, token):
            self.save(report['token'], 'design2')
            self.assertEqual(self.call('previewState', job=job), dict(stale=True))
        self.assertNotIn(token, self.plan_keys())
        self.refuse_job(job)
        self.assertEqual(len(self.record()[1]), 2)

    def test_role_revoked_while_waiting_or_after_accept(self):
        for accepted in (False, True):
            who = 'revoked'+str(int(accepted))
            self.account(who, 'engineer')
            before = self.plan_keys()
            job = self.begin(who)
            self.inspect(job, who)
            token, = self.plan_keys()-before
            if accepted:
                self.assertEqual(token, self.accept(job, who))
            self.call('setUser', 'owner', user=who, role='reader', projects=[self.p],
                      areas=['Capture'])
            self.assertIsNone(self.d.access.lookup(self.users[who][1]))
            if not accepted:
                self.assertEqual(self.call('previewState', who, job=job), dict(stale=True))
                self.assertNotIn(token, self.plan_keys())
            self.refuse_job(job, who)
            with self.assertRaises((ValueError, PermissionError)):
                self.save(token, who)
            self.assertEqual(self.record(), self.original)

    def test_logout_retires_ready_result_and_expiration_drops_it(self):
        for logout in (False, True):
            who = 'temporary'+str(int(logout))
            self.account(who, 'engineer')
            before = self.plan_keys()
            job = self.begin(who)
            self.inspect(job, who)
            token, = self.plan_keys()-before
            if logout:
                session = self.users[who][1]
                self.d.access.logout(session)
                self.g.retire(session=session)
            else:
                now = time.monotonic()
                with patch('nrts.engineering.previews.time') as clock:
                    clock.monotonic.return_value = now+1201
                    self.assertEqual(self.call('previewState', who), {})
            self.assertNotIn(token, self.plan_keys())
            self.refuse_job(job, who)
            self.assertEqual(self.record(), self.original)

    def test_protected_branch_area_and_stale_source_are_rejected(self):
        with self.assertRaises(ValueError):
            self.begin(b=self.main)
        with self.assertRaises(PermissionError):
            self.begin('outside')
        options = dict(name=FILE, text=SOURCE.decode().replace('3840', '4000'), sha=digest(b'old'))
        with self.assertRaises(PermissionError):
            self.begin(kind='source', options=options)
        job = self.begin('owner', kind='source', options=options)
        self.finish()
        self.assertEqual(self.call('previewState', 'owner', job=job)['state'], 'failed')
        with self.assertRaises(ValueError):
            self.call('acceptPreview', 'owner', job=job)
        self.call('discardPreview', 'owner', job=job)
        options['sha'] = digest(SOURCE)
        job = self.begin('owner', kind='source', options=options)
        self.inspect(job, 'owner')
        self.assertEqual(self.record(), self.original)
        self.save(self.accept(job, 'owner'), 'owner')
        self.assertEqual(len(self.record()[1]), 2)

    def test_merge_preview_requires_human_submission_and_independent_approval(self):
        # An administrator normally has review rights, so rejection here also covers self-review.
        head = self.edit(self.b, 4000, 'owner')
        original = self.record()
        job = self.begin('owner', kind='merge', r=head, target=self.r)
        report = self.inspect(job, 'owner')
        self.assertEqual(report['mode'], 'submit')
        self.assertTrue(report['summary']['checkable'])
        self.refuse_job(job, 'owner2')
        token = self.accept(job, 'owner')
        self.assertEqual(self.record(), original)
        with self.assertRaises(ValueError):
            self.save(token, 'owner', r=head)
        key = self.proposal(token, head, 'owner')
        with self.assertRaises(ValueError):
            self.proposal(token, head, 'owner')
        self.assertEqual(self.record()[2], ((key, 'pending'),))
        self.assertEqual(self.record()[0], original[0])
        for actor in ('owner', 'owner2'):
            with self.assertRaises(PermissionError):
                self.call('recheck', actor, p=self.p, key=key)
        check = self.call('recheck', 'auditor', p=self.p, key=key)
        self.assertEqual(self.record()[0], original[0])
        decision = dict(p=self.p, key=key, decision='approve', note='独立复算通过', token=check['token'])
        with self.assertRaises(ValueError):
            self.call('decide', 'owner', **decision)
        merged = self.call('decide', 'auditor', **decision)
        self.assertEqual(self.record()[2], ((key, 'approved'),))
        self.assertIn((self.main, merged['revision'], 'open'), self.record()[0])

    def test_failed_rule_can_save_branch_but_never_submit(self):
        job = self.begin(width=5000)
        self.assertFalse(self.inspect(job)['summary']['checkable'])
        head = self.save(self.accept(job))
        old = self.record()
        job = self.begin(kind='merge', r=head, target=self.r)
        self.assertFalse(self.inspect(job)['summary']['checkable'])
        with self.assertRaises(ValueError):
            self.proposal(self.accept(job), head)
        self.assertEqual(self.record(), old)

    def test_new_main_invalidates_merge_preview_and_conflict_has_no_save_token(self):
        head = self.edit(self.b, 4096)
        other = self.fork()
        peer = self.edit(other, 4000, 'owner')
        job = self.begin(kind='merge', r=head, target=self.r)
        self.inspect(job)
        proposal = self.d.prepare_merge(self.actor('owner'), self.p, other, peer, self.r)
        key = self.proposal(proposal['token'], peer, 'owner', b=other)
        check = self.call('recheck', 'auditor', p=self.p, key=key)
        merged = self.call('decide', 'auditor', p=self.p, key=key, decision='approve',
                           note='独立复算通过', token=check['token'])
        self.assertEqual(self.call('previewState', job=job), dict(stale=True))
        self.refuse_job(job)
        old = self.record()
        job = self.begin(kind='merge', r=head, target=merged['revision'])
        report = self.inspect(job)
        self.assertEqual([c['key'] for c in report['conflicts']], [KEY])
        self.assertIsNone(self.accept(job))
        self.assertEqual(self.record(), old)

