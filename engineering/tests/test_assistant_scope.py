"""Local dialogue integration. No network calls to a provider; invoke doubles are explicit."""
from pathlib import Path
import json
import os
import secrets
import tempfile
import threading
import unittest
from unittest.mock import patch

from nrts.engineering import conversation as dialog
from nrts.engineering.agent.contract import Answer, Ledger
from nrts.engineering.agent.investigation import Comparison, Project, bounded
from nrts.engineering.agent.provider import Stream
from nrts.engineering.desk import Desk
from nrts.engineering.vault import branch
from nrts.kernel import Problem

ROOT = Path(__file__).resolve().parents[1]
DEMO = {'filter.sysml': b"""package Filter {
    private import ScalarValues::*;
    part capture {
        attribute depth : Integer = 8;
        attribute reserve : Integer = 10;
    }
    part monitor { attribute depth : Integer = 3; }
}"""}
PART = 'Filter::capture'
SENSOR = PART + '::depth'
BUFFER = PART + '::reserve'
OTHER = 'Filter::monitor::depth'
RULES = [dict(key=SENSOR, op='<=', other=BUFFER, shift='-1', label='capacity'),
         dict(key=BUFFER, op='<=', value='16', label='limit')]
CHOICES = [dict(key=SENSOR, value='12'), dict(key=BUFFER, value='14')]


def secret():
    return 'A' + secrets.token_urlsafe(26)


class AssistantScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        runtime = Path(os.getenv('DESK_RUNTIME', ROOT/'runtime'))
        d = cls.d = Desk(Path(cls.temp.name), runtime, flexo=False, validate_runtime=False)
        pw = secret()
        d.access.setup('Owner', pw)
        cls.sid = d.access.login('Owner', pw)
        cls.owner = d.access.lookup(cls.sid)
        first = d.create(cls.owner, 'Scope test', DEMO, shared=False, rules=RULES)
        cls.p, cls.base, cls.main = first['project'], first['revision'], first['branch']
        b = d.fork(cls.owner, cls.p, cls.base, 'initial')['branch']
        token = d.preview(cls.owner, cls.p, b, cls.base, 'parameters', {'changes': {SENSOR:'9'}})['token']
        cls.head = d.save(cls.owner, token, 'new sensor')['revision']

    @classmethod
    def tearDownClass(cls):
        cls.d.close()
        cls.temp.cleanup()

    def setUp(self):
        self.turns = dialog.Turns(self.d)
        self.b = self.d.fork(self.owner, self.p, self.head, secret())['branch']

    def ask(self, **override):
        request = dict(question='查参数和依据', consent=True, model=self.turns.model)
        request.update(override)
        return self.turns.ask(self.owner, self.sid, self.p, self.b, self.head, request)

    def ledger(self, base=None):
        scope = (Comparison if base else Project)(self.d, self.owner, self.p, self.b, self.head, base=base)
        return Ledger(scope)

    def test_joint_preview_and_subset_are_independent(self):
        before = len(self.d.plans)

        def simulated(ledger, *args):
            self.assertIn('difference', ledger.actions)
            delta = ledger.call('difference', {})
            self.assertTrue(delta['ok'])
            self.assertEqual(delta['data']['basis'], 'local_indexes_and_verified_snapshots')
            self.assertFalse(delta['data']['nativeSyncChecked'])
            self.assertEqual(delta['data']['counts']['parameters'], 1)
            self.assertEqual(delta['data']['rows'][0]['before'], '8')
            self.assertEqual(delta['data']['rows'][0]['after'], '9')
            self.assertNotIn('lines', delta['data'])
            found = ledger.call('parameters', dict(query='depth'))
            self.assertEqual(found['data']['total'], 2)
            checks = ledger.call('checks', {})['data']
            self.assertEqual(checks['statusCounts'], {'holds':2})
            current = checks['rows'][0]
            self.assertEqual((current['shift'], current['rhsRaw'], current['right']), ('-1','10','9'))
            trial = ledger.call('preview_many', dict(changes=CHOICES))
            self.assertTrue(trial['preview'])
            self.assertFalse(trial['data']['saved'])
            self.assertFalse(trial['data']['blocked'])
            self.assertEqual(trial['data']['affectedChecks'], 2)
            projected = trial['data']['checks'][0]
            self.assertEqual((projected['shift'], projected['rhsRaw'], projected['right']), ('-1','14','13'))
            return Answer(type='preview', message='仅为联合预演', evidence=[1, 3, 4], display=4)

        with patch.object(dialog, 'invoke', side_effect=simulated):
            response = self.ask(base=self.base, focus=PART)
        self.assertTrue(response['ok'])
        self.assertEqual(response['proposal'], {SENSOR:'12', BUFFER:'14'})
        self.assertEqual(response['scope']['version'], 2)
        self.assertEqual(response['scope']['baseVersion'], 1)
        self.assertEqual({v['key'] for v in response['targets']}, {SENSOR, BUFFER})
        self.assertTrue(all(v['file'] == 'filter.sysml' for v in response['targets']))
        self.assertNotIn('token', json.dumps(response))
        select = self.ledger().call('preview', CHOICES[0])
        self.assertTrue(select['data']['blocked'])
        self.assertEqual(select['data']['checks'][0]['status'], 'fails')
        self.assertEqual(len(self.d.plans), before)
        with self.d.v.db() as db:
            self.assertEqual(branch(db, self.p, self.b)['head'], self.head)

    def test_no_baseline_without_explicit_scope(self):
        ledger = self.ledger()
        self.assertNotIn('difference', ledger.actions)
        self.assertEqual(ledger.call('difference', {})['error'], 'agent.tool')
        self.assertEqual(ledger.call('board', {})['error'], 'model.no_board')
        self.assertEqual(ledger.call('parameters', {'base':self.base})['error'], 'agent.arguments')
        self.assertEqual(ledger.call('save', {})['error'], 'agent.tool')
        self.assertEqual(ledger.call('decide', {})['error'], 'agent.tool')
        self.assertEqual(ledger.call('source', {})['error'], 'agent.tool')
        another = self.d.create(self.owner, 'Separate scope', DEMO, shared=False)
        with patch.object(dialog, 'invoke') as spy:
            for args in (dict(base=self.head), dict(base=another['revision']), dict(model='fabricated'),
                         dict(base=True), dict(focus='not-a-declaration'), dict(consent=1)):
                with self.assertRaises(ValueError):
                    self.ask(**args)
            spy.assert_not_called()

    def test_main_duplicate_and_unknown_edit_safeguards(self):
        master = Ledger(Project(self.d, self.owner, self.p, self.main, self.base))
        self.assertEqual(master.call('preview_many', dict(changes=CHOICES))['error'], 'model.branch')
        ledger = self.ledger()
        self.assertEqual(ledger.call('preview_many', dict(changes=[CHOICES[0]]*2))['error'], 'model.duplicate')
        self.assertEqual(ledger.call('preview_many', dict(changes=[CHOICES[0]]*13))['error'], 'agent.arguments')
        self.assertEqual(ledger.call('preview_many', dict(changes=[dict(key=BUFFER, value='10'),CHOICES[0]]))['error'],
                         'model.unchanged')
        self.assertEqual(ledger.call('preview', dict(key='depth',value='14'))['error'], 'model.unresolved')
        self.assertEqual(ledger.call('preview', dict(key=SENSOR,value='-bad'))['error'], 'model.preview')
        self.assertEqual(ledger.call('preview', dict(key=SENSOR,value=14))['error'], 'agent.arguments')
        self.assertEqual(ledger.call('preview_many', dict(changes=[dict(CHOICES[0],extra=True),CHOICES[1]]))['error'],
                         'agent.arguments')

    def test_area_permissions_and_revocation(self):
        ac = self.d.access
        pw, who = secret(), secret()
        ac.set_user(self.owner, who, 'engineer', [self.p], [PART], pw)
        sid = ac.login(who, pw)
        actor = ac.lookup(sid)
        ledger = Ledger(Project(self.d, actor, self.p, self.b, self.head))
        self.assertEqual(ledger.call('preview_many', dict(changes=[
            CHOICES[0], dict(key=OTHER,value='4')]))['error'], 'model.permission')
        self.assertNotIn('difference', ledger.actions)

        def simulated(ledger, *args):
            self.assertTrue(ledger.call('parameters', {})['ok'])
            ac.set_user(self.owner, who, 'reader', [self.p], [])
            self.assertEqual(ledger.call('checks', {})['error'], 'source.stale')
            return Answer(type='finding', message='stale result', evidence=[1], display=0)

        with patch.object(dialog, 'invoke', side_effect=simulated):
            out = self.turns.ask(actor, sid, self.p, self.b, self.head,
                                 dict(model=self.turns.model, consent=True, question='读取'))
        self.assertFalse(out['ok'])
        self.assertNotIn('citations', out)
        self.assertNotIn('message', out)
        self.assertEqual(len(self.turns.history), 0)
        with self.assertRaises(PermissionError):
            Project(self.d, ac.lookup(ac.login(who, pw)), self.p, self.b, self.head)

    def test_comparison_boundaries_cache_and_revocation(self):
        ac = self.d.access
        pw, who = secret(), secret()
        ac.set_user(self.owner, who, 'engineer', [self.p], [PART], pw)
        sid = ac.login(who, pw)
        actor = ac.lookup(sid)
        outside = self.d.create(self.owner, 'Unrelated', DEMO, shared=False)
        with self.assertRaises(PermissionError):
            Project(self.d, actor, outside['project'], outside['branch'], outside['revision'])
        with self.assertRaises(ValueError):
            Comparison(self.d, actor, self.p, self.b, self.head, base=outside['revision'])
        ledger = Ledger(Comparison(self.d, actor, self.p, self.b, self.head, base=self.base))
        with patch.object(self.d.engine, 'sync_diff', side_effect=AssertionError('no native sync')), \
             patch.object(self.d.v, 'raw', wraps=self.d.v.raw) as read:
            entry = ledger.call('difference', {})
            self.assertTrue(entry['ok'], entry)
            self.assertEqual(read.call_count, 2)
            self.assertEqual({call.args[0]['id'] for call in read.call_args_list}, {self.base,self.head})
            self.assertFalse(entry['data']['nativeSyncChecked'])
            self.assertNotIn('lines', json.dumps(entry['data']))
            self.assertNotIn('sha256', json.dumps(entry['data']))
            self.assertNotIn('attribute depth', json.dumps(entry['data']))
            self.assertEqual(ledger.call('difference', dict(query='depth'))['data']['total'], 1)
            self.assertEqual(ledger.call('difference', dict(base=outside['revision']))['error'], 'agent.arguments')
            denied = ledger.call('preview_many', dict(changes=[CHOICES[0], dict(key=OTHER,value='4')]))
            self.assertEqual(denied['error'], 'model.permission')
            self.assertNotIn('data', denied)
            ac.set_user(self.owner, who, 'reader', [], [])
            expired = ledger.call('difference', {})
            self.assertEqual(expired['error'], 'source.stale')
            self.assertNotIn('data', expired)
            self.assertEqual(read.call_count, 2)

    def test_previous_branch_is_stale(self):
        pending = self.d.preview(self.owner, self.p, self.b, self.head, 'parameters',
                                 dict(changes={OTHER:'4'}))

        def simulated(ledger, *args):
            self.assertTrue(ledger.call('overview', {})['ok'])
            self.d.save(self.owner, pending['token'], 'concurrent revision')
            return Answer(type='finding', message='stale answer', evidence=[1], display=0)

        with patch.object(dialog, 'invoke', side_effect=simulated):
            out = self.ask()
        self.assertFalse(out['ok'])
        self.assertNotIn('citations', out)
        self.assertNotIn('message', out)
        self.assertIn('刷新', out['error'])
        with self.assertRaises(ValueError):
            self.ask()

    def test_history_release_and_configured_models(self):
        with patch.dict(os.environ, NRTS_ASSISTANT_MODEL='site-local'):
            self.turns = dialog.Turns(self.d)
        self.assertEqual(self.turns.models, ['site-local', 'gpt-6.3-sol', 'gpt-6.3-astra', 'gpt-6.2-sol'])
        seen = []
        phrase = secret()

        def simulated(ledger, question, history, model, root, stats, cancel):
            seen.append(len(history))
            self.assertEqual(model, ledger.model)
            ledger.call('checks', {})
            return Answer(type='finding', message='已读取', evidence=[1], display=0)

        with patch.object(dialog, 'invoke', side_effect=simulated):
            self.ask(question=phrase)
            self.ask(follow=True)
            self.ask(follow=True, model='gpt-6.3-astra')
            self.ask(follow=True)
            self.ask(follow=True, base=self.base)
            self.ask(follow=True, base=self.base)
            self.ask(follow=True, focus=PART, base=self.base)
            self.turns.stop(self.sid)
            self.ask(follow=True, focus=PART, base=self.base)
        self.assertEqual(seen, [0,1,0,0,0,1,0,0])
        audit = self.d.events(self.owner, self.p)
        self.assertTrue(audit['intact'])
        self.assertNotIn(phrase, json.dumps(audit))
        self.assertNotIn(self.sid, json.dumps(audit))

    def test_interrupt_and_status(self):
        ready = threading.Event()
        answer = []

        def simulated(ledger, question, history, model, root, stats, cancel):
            ledger.call('parameters', {})
            ready.set()
            if not cancel.wait(10):
                raise AssertionError('expected cancellation')
            return Answer(type='finding', message='cancelled answer', evidence=[1], display=0)

        with patch.object(dialog, 'invoke', side_effect=simulated):
            t = threading.Thread(target=lambda: answer.append(self.ask(question='private question')))
            t.start()
            self.assertTrue(ready.wait(10))
            status = self.turns.status(self.sid)
            self.assertTrue(status['running'])
            self.assertEqual(status['model'], self.turns.model)
            self.assertEqual(status['events'][0]['tool'], 'parameters')
            self.assertNotIn('private question', json.dumps(status))
            self.assertNotIn(SENSOR, json.dumps(status))
            self.assertFalse(self.turns.status('other')['running'])
            self.turns.stop(self.sid)
            t.join(10)
            self.assertFalse(t.is_alive())
        self.assertFalse(answer[0]['ok'])
        self.assertNotIn('message', answer[0])
        self.assertFalse(self.turns.status(self.sid)['running'])
        self.assertFalse(self.turns.history)

    def test_cancel_while_loading_snapshot(self):
        loading = threading.Event()
        release = threading.Event()
        done = []
        original = self.d.v.index

        def paused(record):
            loading.set()
            self.assertTrue(release.wait(10))
            return original(record)

        with patch.object(self.d.v, 'index', side_effect=paused), patch.object(dialog, 'invoke') as remote:
            worker = threading.Thread(target=lambda: done.append(self.ask()))
            worker.start()
            try:
                self.assertTrue(loading.wait(10))
                self.assertTrue(self.turns.status(self.sid)['running'])
                with self.assertRaises(ValueError):
                    self.ask()
                self.turns.stop(self.sid)
            finally:
                release.set()
            worker.join(10)
            self.assertFalse(worker.is_alive())
            remote.assert_not_called()
        self.assertFalse(done[0]['ok'])
        self.assertIn('取消', done[0]['error'])
        self.assertFalse(self.turns.history)

    def test_switch_account_and_retry(self):
        pw, who = secret(), secret()
        ac = self.d.access
        ac.set_user(self.owner, who, 'reviewer', [self.p], ['*'], pw)
        sid = ac.login(who, pw)
        reviewer = ac.lookup(sid)
        seen = []
        def simulated(ledger, question, history, model, root, stats, cancel):
            seen.append([t['question'] for t in history])
            if question == 'offline':
                raise OSError('sensitive command details')
            ledger.call('overview', {})
            return Answer(type='finding', message='仅调查', evidence=[1], display=0)
        def other(phrase):
            return self.turns.ask(reviewer, sid, self.p, self.b, self.head,
                     dict(model=self.turns.model, consent=True, question=phrase, follow=True))
        with patch.object(dialog, 'invoke', side_effect=simulated):
            self.ask(question='owner only')
            other('reviewer only')
            failed = self.ask(question='offline', follow=True)
            self.assertNotIn('sensitive', json.dumps(failed))
            self.ask(question='retry', follow=True)
            self.turns.stop(self.sid)
            other('reviewer again')
            self.ask(question='explicit restart', follow=True)
            self.turns.close()
            self.assertFalse(self.turns.history)
            with self.assertRaises(ValueError):
                other('after shutdown')
        self.assertEqual(seen, [[], [], ['owner only'], ['owner only'], ['reviewer only'], []])

    def test_forged_or_mixed_preview_reference(self):
        def wrong(ledger, *args):
            ledger.call('checks', {})
            return Answer(type='preview', message='not a preview', evidence=[1], display=1)
        with patch.object(dialog, 'invoke', side_effect=wrong):
            response = self.ask()
        self.assertFalse(response['ok'])
        self.assertNotIn('proposal', response)
        def mixed(ledger, *args):
            for action in CHOICES:
                self.assertTrue(ledger.call('preview', action)['ok'])
            return Answer(type='preview', message='mixed', evidence=[1,2], display=2)
        with patch.object(dialog, 'invoke', side_effect=mixed):
            response = self.ask()
        self.assertFalse(response['ok'])
        self.assertNotIn('proposal', response)
        self.assertNotIn('message', response)
        self.assertFalse(self.turns.history)

    def test_blocked_single_then_repaired_joint_is_one_proposal(self):
        # One blocked trial is evidence of the failure. Never splice its value
        # into the corrected proposal or let it create a pending write.
        existing = len(self.d.plans)
        def repair(ledger, *args):
            fail = ledger.call('preview', dict(key=SENSOR, value='18'))
            self.assertTrue(fail['data']['blocked'])
            fix = ledger.call('preview_many', dict(changes=CHOICES))
            self.assertFalse(fix['data']['blocked'])
            return Answer(type='preview',message='只采用完整复算的提议',evidence=[2,1],display=2)
        with patch.object(dialog,'invoke',side_effect=repair):
            response=self.ask()
        self.assertTrue(response['ok'],response.get('error'))
        self.assertEqual(response['proposal'],{SENSOR:'12', BUFFER:'14'})
        self.assertEqual(response['proposalReceipt'],2)
        self.assertEqual([a['receipt'] for a in response['attempts']],[1,2])
        self.assertEqual([a['blocked'] for a in response['attempts']],[True,False])
        self.assertEqual(response['attempts'][0]['changes'],{SENSOR:'18'})
        self.assertIn('capacity',response['attempts'][0]['reasons'])
        self.assertEqual(response['attempts'][1]['changes'],response['proposal'])
        self.assertEqual(len(self.d.plans),existing)
        self.assertNotIn('token',json.dumps(response))

    def test_multiple_viable_answers_cannot_be_pooled(self):
        def two(ledger,*args):
            for v in ['7','8']:
                self.assertFalse(ledger.call('preview',dict(key=SENSOR,value=v))['data']['blocked'])
            return Answer(type='preview',message='不能合并两次独立结果',evidence=[1,2],display=2)
        with patch.object(dialog,'invoke',side_effect=two):
            response=self.ask()
        self.assertFalse(response['ok'])
        self.assertNotIn('proposal',response)
        self.assertNotIn('attempts',response)
        self.assertNotIn('message',response)
        self.assertFalse(self.turns.history)

    def test_two_blocked_results_do_not_make_a_correction(self):
        def two(ledger,*args):
            for v in ['11','12']:
                self.assertTrue(ledger.call('preview',dict(key=SENSOR,value=v))['data']['blocked'])
            return Answer(type='preview',message='两版均受阻',evidence=[1,2],display=2)
        with patch.object(dialog,'invoke',side_effect=two):
            response=self.ask()
        self.assertFalse(response['ok'])
        self.assertNotIn('proposal',response)
        self.assertFalse(self.turns.history)

    def test_later_failure_is_not_evidence_for_an_earlier_proposal(self):
        def two(ledger,*args):
            first=ledger.call('preview_many',dict(changes=CHOICES))
            self.assertFalse(first['data']['blocked'])
            self.assertTrue(ledger.call('preview',dict(key=SENSOR,value='11'))['data']['blocked'])
            return Answer(type='preview',message='时间倒置',evidence=[1,2],display=1)
        with patch.object(dialog,'invoke',side_effect=two):
            response=self.ask()
        self.assertFalse(response['ok'])
        self.assertNotIn('proposal',response)
        self.assertFalse(self.turns.history)

    def test_synthetic_board_two_layouts(self):
        from test_board_adapter import _fixture
        archive, model = _fixture()
        initial = self.d.create(self.owner, 'Board fixture',
                                {'D00.sysml':model, 'sample.epro2':archive}, shared=False)
        ledger = Ledger(Project(self.d, self.owner, initial['project'], initial['branch'], initial['revision']))
        hit = ledger.call('board', dict(query='TEST_TX'))['data']
        self.assertEqual(hit['total'], 2)
        self.assertEqual({x['same_name_boards'] for x in hit['rows']}, {2})
        self.assertFalse(any(x['assigned'] for x in hit['rows']))
        self.assertTrue(all(x['kind'] == 'direct' and x['line'] > 0 for x in hit['rows']))
        self.assertNotIn('archive_sha256', json.dumps(hit))
        layout = hit['layouts'][0]['name']
        narrowed = ledger.call('board', dict(query='TEST_TX', layout=layout))['data']
        self.assertEqual(narrowed['total'], 1)
        self.assertEqual(narrowed['rows'][0]['layout'], layout)
        self.assertEqual(ledger.call('board', dict(layout='missing'))['error'], 'model.unknown_layout')
        self.assertEqual(ledger.call('board', dict(query='BUS'))['data']['total'], 6)
        check = ledger.call('checks', {})['data']
        self.assertFalse(check['checkable'])
        self.assertFalse(check['physicalSignoff'])

    def test_boundaries_and_model_reports(self):
        page = bounded([{'field':'x'*5000}, {'field':'small'}, {'field':'tail'}], max_count=2, limit=500)
        self.assertTrue(page['partial'])
        self.assertEqual(page['omitted'],1)
        self.assertEqual(page['next'],2)
        self.assertTrue(page['rows'][0]['omitted'])
        self.assertEqual(page['rows'][1]['field'],'small')
        ledger = self.ledger()
        stats = {}
        stream = Stream(stats)
        stream.consume(json.dumps({'type':'turn.completed','model':'reported-by-provider'}))
        self.assertEqual(stats.get('modelReported'), 'reported-by-provider')
        stream.consume(json.dumps({'type':'item.completed','item':{'type':'mcp_tool_call','server':'elsewhere'}}))
        with self.assertRaises(Problem):
            stream.finish(ledger,0)


if __name__ == '__main__':
    unittest.main()

