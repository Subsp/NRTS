"""Independent terminal evidence on the immutable camera-project archive."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from nrts.engineering import terminal_review as terminals
from nrts.engineering.desk import Desk
from nrts.engineering.vault import digest

APP = Path(__file__).resolve().parents[1]
RUNTIME = Path(os.environ.get('DESK_RUNTIME') or APP / 'runtime')
SITE = Path(os.environ.get('NRTS_STUDIO_HOME') or APP.parent / 'site')
PAIRED = SITE / 'examples/paired'
READY = all(f.is_file() for f in (SITE / 'lab/manifest.json', PAIRED / 'D00.sysml', RUNTIME / 'sysml.exe'))
LAYOUT = 'f3a00f72811c489ea4fc51a878beb174'
UNBOUND = '7e9787f4500f4b5b8d65ee051f04cb09'


@skipUnless(READY, 'requires the staged board, verifier and compiler')
class TerminalReview(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = root = Path(tmp.name)
        settings = patch.dict(os.environ, {
            'NRTS_STORAGE': str(root / 'native'), 'SYSMLV2_CACHE_DIR': str(root / 'cache'),
            'NRTS_SYSML': str(RUNTIME / 'nrts/sysmlv2.exe'), 'NRTS_LIB': str(RUNTIME / 'nrts/library'),
            'NRTS_STUDIO_HOME': str(SITE), 'NRTS_STUDIO_SCRATCH': str(root / 'scratch'),
        })
        settings.start()
        cls.addClassCleanup(settings.stop)
        cls.d = d = Desk(root / 'vault', RUNTIME, flexo=False)
        cls.addClassCleanup(d.close)
        password = secrets.token_urlsafe(28)
        d.access.setup('owner', password)
        cls.owner = d.access.lookup(d.access.login('owner', password))
        cls.files = {p.name: p.read_bytes() for p in PAIRED.iterdir() if p.suffix in ('.sysml', '.epro2')}
        cls.archive = next(v for k, v in cls.files.items() if k.endswith('.epro2'))
        cls.model = cls.files['D00.sysml']
        obj = d.create(cls.owner, '相机平台端子逐条核对', cls.files, shared=False)
        cls.scope = tuple(obj[k] for k in ('project', 'branch', 'revision'))
        for who, projects in (('observer', [cls.scope[0]]), ('outsider', ['other'])):
            pwd = secrets.token_urlsafe(28)
            d.access.set_user(cls.owner, who, 'reader', projects, ['*'], pwd)
            setattr(cls, who, d.access.lookup(d.access.login(who, pwd)))

    def inspect(self, ref='', pin='', *, record=None, board=LAYOUT, actor=None, offset=0):
        return terminals.inspect(self.d, actor or self.owner, *self.scope, board, ref, pin,
                                 record=record, offset=offset)

    def test_original_on_current_revision_and_exact_peer(self):
        before = self.d.info(self.owner, self.scope[0])
        result = self.inspect('J29', '2')
        self.assertTrue(result['readOnly'] and result['quoted'])
        self.assertFalse(result['crossed'])
        self.assertEqual(result['direction'], 'unknown')
        self.assertEqual(result['physicalContinuity'], 'unknown')
        self.assertEqual(result['revision'], self.scope[2])
        self.assertEqual(result['archiveSha'], digest(self.archive))
        self.assertEqual(result['modelSha'], digest(self.model))
        self.assertEqual((result['status'], result['net'], result['netLine']), ('verified', 'B65_L22_P', 23424))
        self.assertEqual(result['pads'], [30081])
        self.assertEqual(result['total'], 1)
        self.assertIsNone(result['next'])
        peer, = result['peers']
        self.assertEqual((peer['ref'], peer['pin'], peer['line']), ('J1', 'H3', 29565))
        self.assertTrue(peer['verified'])
        self.assertEqual(peer['placement'], 'multiple_occurrences')
        self.assertIn('B65_L22_P', peer['text'])
        self.assertIn('H3', peer['text'])
        self.assertTrue(result['symbol'] and result['footprint'])
        proof = {r['kind']: r for r in result['proofs']}
        self.assertEqual(set(proof), {'layout', 'board', 'sheet', 'placement', 'library', 'pin', 'number',
                                      'footprint', 'pad', 'net'})
        self.assertEqual(proof['sheet']['line'], 14338)
        self.assertIn('B65_L22_P', proof['pad']['text'])
        self.assertTrue(all(0 < len(p['text']) <= 480 for p in proof.values()))
        after = self.d.info(self.owner, self.scope[0])
        self.assertEqual(before['history'], after['history'])
        self.assertEqual(self.d.v.raw(after['revision']), self.files)
        self.assertEqual(list((self.root / 'scratch').iterdir()), [])

    def test_nonunique_reverse_terminal_by_record_and_reader_visibility(self):
        outcome = self.inspect(record=29565, actor=self.observer)
        self.assertEqual((outcome['ref'], outcome['pin']), ('J1', 'H3'))
        self.assertEqual((outcome['status'], outcome['reason']), ('unresolved', 'multiple_occurrences'))
        self.assertFalse(outcome['net'] or outcome['peers'] or outcome['quoted'])
        self.assertTrue(outcome['proofs'])
        self.assertTrue(all(not row['text'] and row['line'] for row in outcome['proofs']))

    def test_unassigned_pin_is_not_a_connection(self):
        report = self.inspect('CN1', '7')
        self.assertEqual((report['status'], report['reason']), ('partial', 'unassigned_pad'))
        self.assertEqual(report['pads'], [29911])
        self.assertEqual(report['total'], 0)
        self.assertFalse(report['peers'] or report['net'] or report['crossed'])

    def test_orphan_layout_is_not_borrowed_from_the_other_two(self):
        report = self.inspect('J29', '2', board=UNBOUND)
        self.assertEqual((report['status'], report['reason']), ('unresolved', 'missing_board'))
        self.assertFalse(report['peers'] or report['net'] or report['crossed'])

    def test_paged_power_net_discloses_incomplete_evidence(self):
        report = self.inspect('J29', '5', offset=12, actor=self.observer)
        self.assertEqual((report['status'], report['reason']), ('partial', 'incomplete_net'))
        self.assertGreater(report['issues'], 0)
        self.assertEqual((len(report['peers']), report['total'], report['next']), (12, 365, 24))
        self.assertEqual(len({r['line'] for r in report['peers']}), 12)
        self.assertTrue(all(not p['text'] and not p['truncated'] for p in report['peers']))
        self.assertFalse(report['crossed'])

    def test_authority_head_and_exact_selection_are_checked_before_launch(self):
        d, (p, b, r) = self.d, self.scope
        with patch.object(terminals, '_worker') as worker:
            with self.assertRaises(PermissionError):
                self.inspect('J29', '2', actor=self.outsider)
            with self.assertRaises(ValueError):
                terminals.inspect(d, self.owner, p, b, 'stale', LAYOUT, 'J29', '2')
            for args in (dict(board='unknown'), dict(board=UNBOUND, record=30081), dict(ref='j29', pin='2'),
                         dict(ref='J29', pin=2), dict(ref='J29', pin='2', record=29565),
                         dict(record=True), dict(offset=-1)):
                with self.subTest(selection=args), self.assertRaises(ValueError):
                    self.inspect(**args)
            worker.assert_not_called()

    def test_logout_during_review_withholds_the_answer(self):
        d = self.d
        key = secrets.token_urlsafe(28)
        d.access.set_user(self.owner, 'transient', 'reader', [self.scope[0]], ['*'], key)
        session = d.access.login('transient', key)
        actor = d.access.lookup(session)
        def revoke(*args):
            d.access.logout(session)
            return dict(status='unresolved', net='', pads=[], peers=[], total=0)
        with patch.object(terminals, '_worker', side_effect=revoke), self.assertRaises(PermissionError):
            self.inspect('J29', '2', actor=actor)

    def test_readers_must_reconcile_the_pad_and_all_counterparts(self):
        with patch.object(terminals, '_worker', return_value=dict(
                status='verified', net='B65_L22_P', netLine=23424, pads=[30081], peers=[], total=0)):
            with self.assertRaisesRegex(ValueError, '同网对端'):
                self.inspect('J29', '2')

    def test_revision_advancing_during_review_and_reopening_the_changed_archive(self):
        from nrts.engineering.board import inspect_board

        d, (p, _, r), a = self.d, self.scope, self.owner
        branch = d.fork(a, p, r, '端子复核中改换电路版本')['branch']
        option, = [v for v in inspect_board(self.archive, self.model)['options']
                   if v['board'] == LAYOUT and v['records'] == [30081, 30083]]
        preview = d.preview(a, p, branch, r, 'board', dict(operation=option['operation']))
        worker = terminals._worker
        moved = {}

        def advance(*args):
            old = worker(*args)
            self.assertEqual((old['net'], old['peers'][0]['pin']), ('B65_L22_P', 'H3'))
            moved.update(d.save(a, preview['token'], '交换相机板两条信号用于复核',
                                preview['confirmSeal'], scope=(p, branch, r)))
            return old

        with patch.object(terminals, '_worker', side_effect=advance), self.assertRaisesRegex(ValueError, '版本已更新'):
            terminals.inspect(d, a, p, branch, r, LAYOUT, record=30081)
        current = terminals.inspect(d, a, p, branch, moved['revision'], LAYOUT, record=30081)
        self.assertEqual(current['status'], 'verified')
        self.assertEqual((current['ref'], current['pin'], current['net']), ('J29', '2', 'B65_L22_N'))
        self.assertEqual((current['peers'][0]['ref'], current['peers'][0]['pin']), ('J1', 'H4'))
        self.assertEqual(current['peers'][0]['line'], 29564)
        self.assertIn('B65_L22_N', current['peers'][0]['text'])
        self.assertNotEqual(current['archiveSha'], digest(self.archive))
        self.assertNotEqual(current['modelSha'], digest(self.model))
        self.assertEqual(d.v.raw(d.info(a, p)['revision']), self.files)

    @skipUnless((SITE / 'examples/rain/Rainlily_R1_2.epro2').is_file(), 'requires the separate Rain project')
    def test_legacy_reader_does_not_invent_rain_library_alignment(self):
        # Exercise the isolated reader directly. Rain has no paired D00 workbench model.
        raw = (SITE / 'examples/rain/Rainlily_R1_2.epro2').read_bytes()
        req = dict(board='de2c71ffb8fe54e1387f1e67dd273fb6', parent='7ad8be1c97cf2f905839cea0a39882f8',
                   component='00000000000000da', ref='J3', pin='2', archiveSha=digest(raw), offset=0)
        result = terminals._worker(self.d, raw, req)
        self.assertEqual((result['status'], result['reason']), ('unresolved', 'library_mismatch'))
        self.assertFalse(result['net'] or result['peers'])
