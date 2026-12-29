"""Fast checks of the offline suite itself, including failure visibility."""
from concurrent.futures import ThreadPoolExecutor
import json
from unittest import TestCase
from unittest.mock import patch

from nrts.engineering.agent import evaluation


class ToolEvaluationTests(TestCase):
    def test_each_scenario(self):
        # Keep individual traces available to developers even though the settings
        # page deliberately never exposes them.
        for identifier, _, _, check in evaluation._CASES:
            with self.subTest(case=identifier):
                check()

    def test_public_report(self):
        report = evaluation.run_suite()
        self.assertEqual(set(report),{'total','passed','failed','durationMs','cases'})
        self.assertGreaterEqual(report['durationMs'],0)
        self.assertEqual(report['total'], len(report['cases']))
        self.assertEqual(report['total'],report['passed'])
        self.assertEqual(0,report['failed'])
        ids = {case['id'] for case in report['cases']}
        self.assertEqual(len(ids),report['total'])
        self.assertTrue({'page','bytes','ports','mapping','incomplete','difference','authorization',
                         'during','finish','receipts','budget','gates','writes'} <= ids)
        for case in report['cases']:
            self.assertEqual(set(case),{'id','ok','title','detail','durationMs'})
            self.assertTrue(case['title'] and case['detail'])
            self.assertIs(case['ok'],True)
            self.assertGreaterEqual(case['durationMs'],0)

    def test_continue_after_failure_and_never_render_exception(self):
        def broken():
            raise RuntimeError('private-do-not-return')
        tests = (('bad','失败示例','预期值',broken),evaluation._CASES[-1])
        with patch.object(evaluation,'_CASES',tests):
            report = evaluation.run_suite()
        self.assertEqual((report['total'],report['passed'],report['failed']),(2,1,1))
        self.assertEqual([x['ok'] for x in report['cases']],[False,True])
        self.assertIn('预期值',report['cases'][0]['detail'])
        self.assertNotIn('private-do-not-return',json.dumps(report))

    def test_catches_real_regression(self):
        from nrts.engineering import topology_query
        original = topology_query.neighborhood
        def no_more_pages(*args,**kwargs):
            return dict(original(*args,**kwargs),next=None)
        with patch.object(topology_query,'neighborhood',no_more_pages):
            report = evaluation.run_suite()
        failures = {x['id'] for x in report['cases'] if not x['ok']}
        self.assertTrue({'page','bytes','ports'} <= failures)
        self.assertNotIn('difference',failures)

    def test_concurrent_runs_do_not_share_grants_or_catalogs(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            reports = list(pool.map(lambda _:evaluation.run_suite(),range(2)))
        self.assertEqual([r['failed'] for r in reports],[0,0])
        self.assertIsNot(reports[0]['cases'],reports[1]['cases'])
