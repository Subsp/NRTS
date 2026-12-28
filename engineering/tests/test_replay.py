"""Run the real state-machine kernels against disposable engineering snapshots."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch

from nrts.engineering import replay
from nrts.engineering.desk import Desk
from nrts.engineering.vault import fingerprint, revision, rows


VALVE = b"""package Valve {
    item def OpenSignal;
    item def CloseSignal;
    attribute pressure : ScalarValues::Integer = 4;
    attribute permitted : ScalarValues::Boolean = pressure <= 4;
    state def Modes {
        entry; then shut;
        state shut;
        transition opening first shut accept OpenSignal if permitted then flowing;
        state flowing;
        transition closing first flowing accept CloseSignal then shut;
        state jammed;
    }
    state controller : Modes;
}
"""
REQUIREMENTS = b"""package Review {
    attribute def Reading {
        attribute openCount : ScalarValues::Integer;
        attribute isShut : ScalarValues::Boolean;
    }
    requirement def SafeStop {
        subject observation : Reading;
        assume constraint { observation.openCount >= 1 }
        require constraint { observation.isShut == true }
    }
}
"""
MACHINE = 'Valve::controller'
DEF = 'Valve::Modes'
OPEN, CLOSE = 'Valve::OpenSignal', 'Valve::CloseSignal'
SHUT, FLOW, JAM = (DEF+'::'+name for name in ('shut','flowing','jammed'))
OBSERVE = dict(requirement='Review::SafeStop', bindings={
    'openCount':dict(metric='events', target=OPEN),
    'isShut':dict(metric='final', target=SHUT)
})


class BehaviorReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        runtime = Path(os.getenv('DESK_RUNTIME') or os.getenv('NRTS_RUNTIME')
                       or Path(__file__).resolve().parents[1]/'runtime')
        exe, lib = runtime/'nrts/sysmlv2.exe', runtime/'nrts/library'
        env = dict(NRTS_STORAGE=str(root/'storage'),SYSMLV2_CACHE_DIR=str(root/'compiler-cache'))
        if exe.is_file() and lib.is_dir():
            env.update(NRTS_SYSML=str(exe),NRTS_LIB=str(lib))
        stack.enter_context(patch.dict(os.environ,env))
        if not (Path(os.getenv('NRTS_SYSML','')).is_file() and Path(os.getenv('NRTS_LIB','')).is_dir()):
            raise unittest.SkipTest('The native replay runtime and its library are required.')
        cls.d = d = Desk(root/'work',runtime,flexo=False,validate_runtime=False)
        stack.callback(d.close)
        password = secrets.token_urlsafe(28)
        d.access.setup('Operator',password)
        cls.owner = d.access.lookup(d.access.login('Operator',password))
        cls.docs = {'valve.sysml':VALVE,'review.sysml':REQUIREMENTS,'notes.txt':b'not a model'}
        x = d.create(cls.owner,'Valve control',cls.docs,shared=False)
        cls.p,cls.b,cls.r = x['project'],x['branch'],x['revision']

    def ctx(self, actor=None, b=None, r=None):
        return self.d, self.owner if actor is None else actor, self.p, b or self.b, r or self.r

    def other(self, raw):
        x = self.d.create(self.owner,'Fixture '+secrets.token_hex(4),raw,shared=False)
        return self.d,self.owner,x['project'],x['branch'],x['revision']

    def reader(self, scope):
        key, name = secrets.token_urlsafe(26), 'Reader'+secrets.token_hex(5)
        self.d.access.set_user(self.owner,name,'reader',[scope],[],key)
        token = self.d.access.login(name,key)
        return self.d.access.lookup(token), token

    def get(self, events, **opts):
        return replay.run(*self.ctx(),dict(machine=MACHINE,events=events,**opts))

    def records(self):
        with self.d.v.db() as db:
            return (rows(db,'SELECT id,git,idx,files FROM revisions ORDER BY id'),
                    rows(db,'SELECT id,head FROM branches ORDER BY id'),
                    rows(db,'SELECT seq,seal FROM events ORDER BY seq'))

    def test_discovery_read_only_stable_receipt_and_source_locations(self):
        reader, _ = self.reader(self.p)
        before = self.records()
        ctx = self.ctx(reader)
        result = replay.catalog(*ctx)
        self.assertTrue(result['available'])
        self.assertEqual([m['machine'] for m in result['machines']], [MACHINE, DEF])
        m = result['machines'][0]
        self.assertEqual((m['file'],m['line'],m['definitionLocation']['line']), ('valve.sysml',14,6))
        self.assertEqual((m['transitions'][0]['line'],m['transitions'][0]['guardLocation']['line']),(9,5))
        self.assertEqual(m['requirements'][0]['fields'], ['openCount','isShut'])
        self.assertEqual(set(result['sources']), {'valve.sysml','review.sysml'})
        request = dict(machine=MACHINE,events=[OPEN,CLOSE])
        data = replay.run(*ctx,request)
        self.assertTrue(data['readOnly'])
        self.assertEqual(data['revision'],self.r)
        self.assertEqual(data['current'],SHUT)
        self.assertEqual(data['consumed'],2)
        self.assertEqual(data['traceCheck'],None)
        self.assertEqual([x['line'] for x in data['trace']],[9,11])
        self.assertEqual(data['receipt'],fingerprint({k:v for k,v in data.items() if k!='receipt'}))
        self.assertEqual(data,replay.run(*ctx,request))
        self.assertEqual(json.loads(json.dumps(data,allow_nan=False)),data)
        self.assertEqual(before,self.records())
        with self.d.v.db() as db:
            self.assertEqual(self.d.v.raw(revision(db,self.p,self.r)),self.docs)

    def test_applicability_violations_and_selected_observations(self):
        passed = self.get([OPEN,CLOSE],**OBSERVE)
        self.assertEqual(passed['checks']['undecided'],2)
        self.assertEqual(passed['traceCheck']['status'],'satisfied')
        self.assertEqual(passed['traceCheck']['physicalApplicability'],'unknown')
        self.assertEqual(self.get([],**OBSERVE)['traceCheck']['status'],'not_applicable')
        failure = self.get([OPEN],**OBSERVE)['traceCheck']
        self.assertEqual(failure['status'],'violated')
        self.assertEqual(failure['rule']['details'][0]['file'],'review.sysml')
        alternate = dict(OBSERVE['bindings'],isShut=dict(metric='final',target=FLOW))
        changed = self.get([OPEN,CLOSE],requirement=OBSERVE['requirement'],bindings=alternate)
        self.assertEqual(changed['traceHash'],passed['traceHash'])
        self.assertNotEqual(changed['receipt'],passed['receipt'])
        self.assertEqual(changed['traceCheck']['status'],'violated')

    def test_blocked_event_and_step_budget_never_claim_requirement_result(self):
        for events,limit,status,consumed in [([CLOSE],4,'unhandled',0),([OPEN,CLOSE],1,'limit',1)]:
            with self.subTest(status=status):
                record = self.get(events,maxSteps=limit,**OBSERVE)
                self.assertEqual(record['fault']['status'],status)
                self.assertEqual((record['consumed'],record['blockedEvent']),(consumed,CLOSE))
                self.assertEqual(record['traceCheck']['status'],'undecided')
                self.assertEqual(record['traceCheck']['reason'],'incomplete_trace')
                self.assertNotIn('probeHash',record['traceCheck'])

    def test_actual_coverage_is_not_overwritten_by_path_survey(self):
        report = self.get([], pathBudget=12)
        self.assertEqual(report['coverage']['statesVisited'], 1)
        survey = report['pathSurvey']
        self.assertTrue(survey['reachabilityComplete'])
        self.assertEqual(survey['statesVisited'], 2)
        self.assertEqual(survey['unreachable'], [JAM])
        short = self.get([], pathBudget=1)['pathSurvey']
        self.assertFalse(short['reachabilityComplete'])
        self.assertEqual(short['unreachable'], [])
        self.assertIn(FLOW,short['unvisited'])
        self.assertIn('cases',short['limits'])

    def test_ambiguous_and_automatic_cycle_are_reported(self):
        choices = VALVE.replace(b'state flowing;',
                    b'transition other first shut accept OpenSignal if true then shut; state flowing;')
        ctx = self.other({'valve.sysml':choices})
        ambiguous = replay.run(*ctx,dict(machine=MACHINE,events=[OPEN],pathBudget=10))
        self.assertEqual(ambiguous['status'],'ambiguous')
        self.assertFalse(ambiguous['trace'])
        self.assertEqual(len(ambiguous['candidates']),2)
        self.assertFalse(ambiguous['pathSurvey']['reachabilityComplete'])
        cycle = VALVE.replace(b'accept OpenSignal if permitted',b'if true').replace(b'accept CloseSignal',b'if true')
        result = replay.run(*self.other({'valve.sysml':cycle}),dict(machine=MACHINE,events=[]))
        self.assertEqual((result['status'],result['consumed'],len(result['trace'])),('cycle',0,2))

    def test_unsupported_machine_and_hierarchical_input_fail_closed(self):
        inline = VALVE.replace(b'if permitted',b'if pressure <= 4')
        for docs in ({'valve.sysml':inline}, {'drive/valve.sysml':VALVE},
                     {'passive.sysml':b'package Passive { part valve; }'}):
            ctx = self.other(docs)
            options = replay.catalog(*ctx)
            self.assertFalse(options['available'])
            self.assertTrue(options['reason'])
            self.assertNotIn(str(self.d.root),options['reason'])
            with self.assertRaises(ValueError):
                replay.run(*ctx,dict(machine=MACHINE,events=[]))

    def test_one_unsupported_definition_does_not_hide_a_usable_machine(self):
        extra = VALVE.replace(b'package Valve',b'package Other').replace(b'if permitted',b'if pressure <= 4')
        ctx = self.other({'valve.sysml':VALVE, 'other.sysml':extra})
        cat = replay.catalog(*ctx)
        self.assertTrue(cat['available'])
        self.assertEqual([m['machine'] for m in cat['machines']], [MACHINE,DEF])
        self.assertEqual({m['machine'] for m in cat['unsupported']}, {'Other::controller','Other::Modes'})
        self.assertTrue(all(m['reason'] and m['file']=='other.sysml' for m in cat['unsupported']))
        with patch.dict(os.environ,{'NRTS_SYSML':''}):
            self.assertFalse(replay.catalog(*ctx)['available'])
            with self.assertRaisesRegex(ValueError,'本机'):
                replay.run(*ctx,dict(machine=MACHINE))

    def test_input_limits_unknown_signals_and_metric_types(self):
        for opts in (dict(maxSteps=0),dict(maxSteps=True),dict(maxSteps=257),dict(pathBudget=-1),
                     dict(pathBudget=257),dict(pathBudget=False),dict(events=[OPEN]*129),
                     dict(events='OpenSignal'),dict(bindings=OBSERVE['bindings']),
                     dict(files={'valve.sysml':'caller data'}),dict(revision='not the chosen revision')):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                replay.run(*self.ctx(),dict(machine=MACHINE,**opts))
        with self.assertRaises(ValueError):
            self.get(['OpenSignal'])
        with self.assertRaises(ValueError):
            self.get([],requirement=OBSERVE['requirement'],
                     bindings=dict(OBSERVE['bindings'],isShut=dict(metric='steps')))

    def test_permission_scope_and_revocation_while_computing(self):
        denied, _ = self.reader('Other')
        with self.assertRaises(PermissionError):
            replay.catalog(*self.ctx(denied))
        with self.assertRaises(PermissionError):
            replay.run(*self.ctx(denied),dict(machine=MACHINE))
        reader, token = self.reader(self.p)
        original = replay.sm._replay
        def retire(*args):
            result = original(*args)
            self.d.access.logout(token)
            return result
        with patch.object(replay.sm,'_replay',side_effect=retire), self.assertRaises(PermissionError):
            replay.run(*self.ctx(reader),dict(machine=MACHINE,events=[OPEN]))

    def test_branch_edit_while_running_and_new_guard(self):
        fork = self.d.fork(self.owner,self.p,self.r,'Increased pressure')['branch']
        ctx = self.ctx(b=fork)
        plan = self.d.preview(self.owner,self.p,fork,self.r,'parameters',dict(changes={'Valve::pressure':'5'}))
        saved = []
        original = replay.sm._replay
        def advance(*args):
            result = original(*args)
            saved.append(self.d.save(self.owner,plan['token'],'Higher pressure',plan['confirmSeal']))
            return result
        request = dict(machine=MACHINE,events=[OPEN])
        with patch.object(replay.sm,'_replay',side_effect=advance), self.assertRaisesRegex(ValueError,'版本已更新'):
            replay.run(*ctx,request)
        with self.assertRaises(ValueError):
            replay.catalog(*ctx)
        head = saved[0]['revision']
        after = replay.run(*self.ctx(b=fork,r=head),request)
        self.assertEqual((after['status'],after['number']),('guard_false',2))
        self.assertFalse(after['transitions'][0]['enabled'])
        self.assertEqual(self.get([OPEN])['current'],FLOW)


if __name__ == '__main__':
    unittest.main()

