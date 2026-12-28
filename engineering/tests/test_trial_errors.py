"""Unsuccessful native runs must never be eligible for adoption, or expose tool diagnostics."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from types import SimpleNamespace
from nrts.engineering.bench import _unsuccessful, CODE
from nrts.engineering.terminal_review import _failure


class NoReceipt(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.data=dict(contract=CODE,operation='rainlily.route',status='error',
                       error='eda.command',message='restricted_native_output',
                       artifacts={'candidate':'restricted_native_output'})
    def check_report(self,stage='ReadSource',op='rainlily.route',rc=2):
        (self.path/'progress.jsonl').write_text(json.dumps(dict(step=stage)),'utf8')
        (self.path/'report.json').write_text(json.dumps(self.data),'utf8')
        result=_unsuccessful(self.path,op,rc)
        self.assertNotIn('restricted_native_output',result)
        self.assertIn('未取得有效结论',result)
        return result
    def test_native_no_receipt_is_not_a_blocking_rule(self):
        reason=self.check_report()
        self.assertIn('原生编辑器未返回成功回执',reason)
        self.assertIn('重读原始资料',reason)
        self.assertNotIn('违规',reason)
    def test_error_from_other_trials_is_not_reused(self):
        self.assertNotIn('原生编辑器',self.check_report(op='verify'))
        self.assertNotIn('原生编辑器',self.check_report(rc=1))
        self.data.update(status='candidate')
        self.assertNotIn('原生编辑器',self.check_report())
    def test_unsupported_codes_paths_and_invalid_metadata_remain_private(self):
        self.data.update(error='restricted_native_output')
        self.check_report('restricted_native_output')
        self.data.update(error=['bad'])
        self.check_report([])
        (self.path/'progress.jsonl').write_bytes(b'[')
        (self.path/'report.json').write_bytes(b'unknown')
        self.assertIn('未取得有效结论',_unsuccessful(self.path,'adc.verify',2))
    def test_editor_verification_error_and_missing_report(self):
        self.data.update(operation='adc.verify')
        current=self.check_report('在独立会话中重开工程并核对网表','adc.verify')
        self.assertIn('重开工程并核对网表',current)
        self.assertIn('未返回成功回执',current)
        self.data.update(operation='verify',error='TimeoutExpired')
        self.assertIn('本机工具超时',self.check_report('Reevaluate','verify'))
        self.assertIn('未收到完整回执',_unsuccessful(self.path/'absent','verify',2))
    def test_terminal_diagnostics_reject_free_text(self):
        def message(code,data):
            return _failure(SimpleNamespace(returncode=code,stdout=json.dumps(data).encode()))
        self.assertIn('追查原理图与焊盘',message(2,dict(stage='trace',error='io')))
        self.assertIn('读写被中断',message(2,dict(stage='import',error='io')))
        self.assertIn('可用资源不足',message(0xC000012D,{}))
        self.assertNotIn('private-path',message(2,dict(stage='private-path',error='private-path')))
        self.assertIn('不沿用旧结论',message(2,{'stage':[],'error':'other'}))
        self.assertIn('不沿用旧结论',message(2,['bad']))

