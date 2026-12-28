"""Circuit binding lifecycle on a disposable Desk and real local OpenSysML.

No live user storage, electrical editor or external service is needed. The
synthetic board uses two connected pads and one intentionally open contact.
"""
from copy import deepcopy
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from nrts.engineering import circuit_binding as binding
from nrts.engineering.desk import Desk
from nrts.engineering.electronics import SCOPE
from nrts.engineering.engine_io import documents, elements, sha_file, staged
from nrts.engineering.vault import digest, fingerprint, packed, rows


MODEL = b"""package Circuit {
    private import ScalarValues::*;
    port def Contact;
    part board { attribute designKey : String = "fixture-01"; }
    part U1 {
        attribute stableKey : String = "fixture-stable";
        attribute nominal : String = "Fixture";
        attribute pinLabel1 : String = "IN";
        port p1 : Contact;
        attribute pinLabel2 : String = "OUT";
        port p2 : Contact;
        attribute pinLabel3 : String = "NC";
        port p3 : Contact;
        attribute intentionallyOpen3 : Boolean = true;
    }
    part nets {
        port n_CLK : Contact;
        port n_DAT : Contact;
    }
    connection wire_U1_1 connect U1.p1 to nets.n_CLK;
    connection wire_U1_2 connect U1.p2 to nets.n_DAT;
}
"""


def board(nets=('CLK', 'DAT', ''), stable='fixture-stable'):
    records = []
    def add(kind, key, body):
        head = packed(dict(type=kind, id=key, ticket=len(records)+1))
        records.append(head+'||'+packed(body)+'|')
    add('DOCHEAD', 'head', dict(docType='PCB', uuid='a'*32))
    add('META', 'meta', dict(title='Fixture'))
    add('COMPONENT', 'comp', dict(attrs={'Unique ID':stable}))
    add('ATTR', 'des', dict(parentId='comp', key='Designator', value='U1'))
    for net in ('CLK', 'DAT'):
        add('NET', packed(['NET', net]), {})
    for i, net in enumerate(nets, 1):
        add('PAD_NET', packed(['PAD_NET', 'comp', str(i), 'pad'+str(i)]), dict(padNet=net))
    data = BytesIO()
    with zipfile.ZipFile(data, 'w') as stream:
        stream.writestr('project2.json', '{}')
        stream.writestr('fixture.epru', '\n'.join(records)+'\n')
    return data.getvalue()


def fixture(d):
    data = board()
    docs = documents({'Circuit.sysml':MODEL})[0]
    with staged(d.engine.exe, d.engine.scratch, docs) as runner:
        path = runner.convert('api-json')
        graph_hash = sha_file(path)
        wires = {x['declaredName']:x for x in elements(path) if x['@type'] == 'ConnectionUsage'}
    items = []
    for i, net in enumerate(('CLK', 'DAT'), 1):
        q = wires['wire_U1_'+str(i)]
        ends = [['U1', 'p'+str(i)], ['nets', 'n_'+net]]
        items.append(dict(qualifiedName=q['qualifiedName'], local=q['@id'], line=q['sysx:sourceLine'],
                          endpoints=ends, endpointHash=fingerprint(ends)))
    packet = dict(contract='nrts.circuit-design/1.0.0', decision='pending-human-review', writeAllowed=False,
                  releaseAllowed=False, model='Circuit.sysml', evidence='CircuitEvidence.sysml',
                  receiver=dict(projectId=None, branchId=None, commitId=None, elementId=None),
                  snapshot=digest(MODEL), candidate=digest(data), revision=digest(MODEL)[:16],
                  sourceGraph=graph_hash, configuration='fixture-01', condition='Test bench',
                  requirementVersion=digest(b'req'), verification=digest(b'results'),
                  ruleLibrary=digest(b'rules'), evidenceDigest=digest(b'evidence'), predecessor=None,
                  sourceArchive=None, diagnosticFailures=0, blockingFailures=0, bindings=items)
    packet['submission'] = fingerprint(packet)
    return {'Circuit.sysml':MODEL, 'Board.epro2':data, 'handoff.json':packed(packet).encode()}


def changed(raw, fn=None, *, pcb=None):
    out = dict(raw)
    data = json.loads(out['handoff.json'])
    del data['submission']
    if pcb is not None:
        out['Board.epro2'] = pcb
        data['candidate'] = digest(pcb)
    if fn:
        fn(data)
    data['submission'] = fingerprint(data)
    out['handoff.json'] = packed(data).encode()
    return out


class CircuitBinding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        tools = Path(os.environ.get('DESK_RUNTIME', Path(__file__).resolve().parents[1]/'runtime'))
        d = cls.d = Desk(Path(tmp.name), tools, flexo=False, validate_runtime=False)
        cls.addClassCleanup(d.close)
        secret = secrets.token_urlsafe(30)
        d.access.setup('LocalVerifier', secret)
        cls.a = d.access.lookup(d.access.login('LocalVerifier', secret))
        cls.raw = fixture(d)
        cls.main = d.create(cls.a, 'Local circuit', cls.raw, shared=False)

    def review(self, info=None, actor=None):
        x = info or self.main
        return binding.validate(self.d, self.a if actor is None else actor,
                                x['project'], x['branch'], x['revision'])

    def reject(self, raw, text=None):
        x = self.d.create(self.a, 'Invalid '+secrets.token_hex(6), raw, shared=False)
        with self.assertRaisesRegex(ValueError, text or '.'):
            self.review(x)

    def reader(self, *scopes):
        secret, name = secrets.token_urlsafe(30), 'Read'+secrets.token_hex(5)
        self.d.access.set_user(self.a, name, 'reader', list(scopes), [], secret)
        key = self.d.access.login(name, secret)
        return self.d.access.lookup(key), key

    def test_commit_branch_open_contact_and_read_only(self):
        with self.d.v.db() as db:
            before = rows(db,'SELECT id,git FROM revisions ORDER BY id')
        report = self.review()
        self.assertEqual((report['links'], report['pads'], report['nets']), (2,3,2))
        self.assertEqual([p['pin'] for p in report['openPins']], ['U1.3'])
        self.assertEqual(report['rows'][0]['endpoints'], [['U1','p1'],['nets','n_CLK']])
        self.assertIsNone(report['shared'])
        self.assertFalse(report['source']['labVerified'])
        self.assertEqual(report['context']['commitId'], report['git'])
        self.assertEqual(report['attachment']['contextHash'], fingerprint(report['context']))
        self.assertFalse(report['writeAllowed'] or report['releaseAllowed'])
        with self.d.v.db() as db:
            self.assertEqual(before, rows(db,'SELECT id,git FROM revisions ORDER BY id'))
        x = self.d.fork(self.a, report['project'], report['revision'], 'Independent')
        fork = self.review(x)
        self.assertEqual(fork['context']['branchId'], x['branch'])
        self.assertEqual(fork['attachment']['bindingHash'], report['attachment']['bindingHash'])
        self.assertNotEqual(fork['attachment']['contextHash'], report['attachment']['contextHash'])
        self.assertEqual(fork['git'], report['git'])

    def test_needs_both_read_grants_and_rechecks_revocation(self):
        p = self.main['project']
        for scope in (p, SCOPE):
            user, _ = self.reader(scope)
            with self.assertRaises(PermissionError):
                self.review(actor=user)
        user, key = self.reader(p, SCOPE)
        self.assertTrue(self.review(actor=user)['ok'])
        def retire(*args):
            self.d.access.logout(key)
            return None, 'local'
        with patch.object(binding, '_shared', side_effect=retire), self.assertRaises(PermissionError):
            self.review(actor=user)

    def test_missing_or_edited_core_file(self):
        for k in ('handoff.json', 'Board.epro2'):
            self.reject({name:val for name,val in self.raw.items() if name != k}, '同时包含')
        self.reject(dict(self.raw, **{'Circuit.sysml':MODEL+b'\n'}), '交接版本')
        self.reject(dict(self.raw, **{'checks.json':b'{}'}))
        self.reject(dict(self.raw, **{'handoff.json':b'{"contract":1,"contract":2}'}), '重复')

    def test_resealed_wrong_receiver_graph_or_release(self):
        for updates in ({'sourceGraph':digest(b'stale')}, {'configuration':'other'},
                        {'releaseAllowed':True}, {'blockingFailures':1},
                        {'receiver':dict(projectId='cloud', branchId='b', commitId='v', elementId='id')}):
            with self.subTest(updates=updates):
                self.reject(changed(self.raw, lambda p:p.update(updates)))

    def test_agent_pin_identifiers_nets_and_explicit_open(self):
        from nrts.engineering.agent.investigation import Project
        from nrts.engineering.agent.contract import Ledger
        x = self.main
        scope = Project(self.d, self.a, x['project'], x['branch'], x['revision'])
        trial = Ledger(scope)
        answer = trial.call('board', dict(query='net:CLK'))
        self.assertTrue(answer['ok'], answer)
        data = answer['data']
        self.assertEqual((data['total'], data['pins'], data['linked'], data['explicitlyOpen']), (1,3,2,1))
        self.assertFalse(data['physicalSignoff'])
        row = data['rows'][0]
        self.assertEqual((row['source'], row['target']), ('Circuit::U1::p1', 'Circuit::nets::n_CLK'))
        self.assertIn(row['source'], [t['key'] for t in scope.targets([data])])
        self.assertNotIn('submission', packed(answer))
        self.assertEqual(trial.call('board', dict(query='net:C'))['data']['total'],0)
        self.assertEqual(trial.call('board', dict(query='pin:U1.2'))['data']['rows'][0]['net'],'DAT')
        opened = trial.call('board', dict(query='open:'))['data']['rows']
        self.assertEqual(len(opened), 1)
        self.assertEqual(opened[0]['pin'], 'U1.3')
        self.assertTrue(opened[0]['intentionallyOpen'])
        self.assertNotIn('target',opened[0])
        self.assertEqual(trial.call('board', dict(layout='Wrong one'))['error'], 'model.unknown_layout')

    def test_agent_pin_check_requires_both_grants(self):
        from nrts.engineering.agent.investigation import Project
        from nrts.engineering.agent.contract import Ledger
        x = self.main
        secret, name = secrets.token_urlsafe(30), 'Rev'+secrets.token_hex(4)
        self.d.access.set_user(self.a, name, 'reviewer', [x['project']], [], secret)
        actor = self.d.access.lookup(self.d.access.login(name, secret))
        trial = Ledger(Project(self.d, actor, x['project'], x['branch'], x['revision']))
        self.assertTrue(trial.call('overview', {})['ok'])
        with patch.object(binding, 'validate', side_effect=AssertionError('not authorized')):
            self.assertEqual(trial.call('board', {})['error'], 'model.permission')

    def test_unrelated_lab_receipt_is_not_accepted_as_current(self):
        raw = dict(self.raw)
        raw['NRTS-CircuitReview.json'] = packed(dict(project=self.main['project'])).encode()
        self.reject(raw, '试验凭据')

    def test_resealed_duplicate_missing_reversed_or_shifted_link(self):
        def reverse(p):
            row = p['bindings'][0]
            row['endpoints'].reverse()
            row['endpointHash'] = fingerprint(row['endpoints'])
        for edit in (reverse, lambda p:p['bindings'].pop(),
                     lambda p:p['bindings'].append(deepcopy(p['bindings'][0])),
                     lambda p:p['bindings'][0].update(line=77),
                     lambda p:p['bindings'][1].update(local=p['bindings'][0]['local'])):
            self.reject(changed(self.raw,edit), '交接')

    def test_resealed_board_swapped_open_missing_or_changed_identity(self):
        for pcb in (board(('DAT','CLK','')), board(('CLK','DAT','CLK')), board(('CLK','DAT')),
                    board(stable='unrelated')):
            self.reject(changed(self.raw,pcb=pcb), '归网|物理引脚|器件身份')

    def test_actual_save_while_checking_invalidates_inflight_and_old_revision(self):
        x = self.d.fork(self.a, self.main['project'], self.main['revision'], 'Moved head')
        opts = dict(name='Circuit.sysml', sha=digest(MODEL), text=MODEL.decode()+'\n')
        edit = self.d.preview(self.a, x['project'], x['branch'], x['revision'], 'source', opts)
        saved = []
        def move(*args):
            saved.append(self.d.save(self.a, edit['token'], 'Change source bytes'))
            return None, 'local'
        with patch.object(binding, '_shared', side_effect=move), self.assertRaisesRegex(ValueError,'版本已更新'):
            self.review(x)
        with self.assertRaisesRegex(ValueError,'版本已更新'):
            self.review(x)
        with self.assertRaisesRegex(ValueError,'交接版本'):
            self.review(saved[0])

    def test_queued_shared_has_no_remote_identity(self):
        x = self.d.create(self.a, 'Pending replication', self.raw, shared=True)
        y = self.review(x)
        self.assertIsNone(y['shared'])
        self.assertEqual(y['sharedStatus'], 'pending')
        self.assertEqual(y['context']['commitId'], y['git'])


if __name__ == '__main__':
    unittest.main()

