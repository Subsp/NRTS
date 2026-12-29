"""Local inspector boundary, distinct from the assistant turn and external grant."""
import json
import unittest

from nrts.engineering.agent.evaluation import _session, _CAMERA, _GAIN
from nrts.engineering.tool_desk import handle


class Inspector(unittest.TestCase):
    def setUp(self):
        self.ctx=_session()
        self.ledger=self.ctx.__enter__()
        self.addCleanup(self.ctx.__exit__,None,None,None)
        self.d=self.ledger.project.d
        self.d.v.db=lambda write=False:self.d.db
        self.scope=dict(p='p',b='b',r='now')
        self.actor={'user':'tester'}

    def invoke(self,op='toolCatalog',**kw):
        return handle(self.d,self.actor,op,{**self.scope,**kw})

    def debug(self,name,args,**kw):
        return self.invoke('toolDebug',name=name,arguments=args,**kw)['response']

    def test_discovery_matches_live(self):
        view=self.invoke()
        self.assertEqual({t['name'] for t in view['tools']},set(self.ledger.actions))
        self.assertNotIn('difference',self.ledger.actions)
        self.assertEqual(self.invoke(base='base')['scope']['baseVersion'],1)
        self.assertTrue(self.debug('difference',{},base='base')['ok'])
        for name in ('save','execute','submit','difference','decide','grant','ask','toolEvaluate','trial'):
            with self.subTest(name=name),self.assertRaises(ValueError):
                self.debug(name,{})

    def test_audit_no_payload(self):
        line=self.debug('locate',dict(query='test-secret-argument'))
        self.assertTrue(line['ok'])
        self.assertNotIn('budgetNotice',line)
        res=self.debug('topology',dict(key=_CAMERA,session='test-secret-token'))
        self.assertEqual(res['error'],'agent.arguments')
        rows=self.d.db.execute('select detail from events where action="toolDebug"').fetchall()
        self.assertEqual(len(rows),2)
        for row in rows:
            self.assertNotIn('test-secret',row[0])
            self.assertIn('resultHash',json.loads(row[0])['events'][0])
        self.assertFalse(self.ledger.events)

    def test_strict_envelope(self):
        for data in (dict(base='now'),dict(base=[]),dict(base=1),dict(r='base'),dict(simulate=False)):
            with self.subTest(data=data),self.assertRaises(ValueError):
                self.invoke(**data)
        for args in (None,[],{'query':'x'*8200}):
            with self.assertRaises(ValueError):
                self.debug('locate',args)
        with self.assertRaises(ValueError):
            self.invoke('toolEvaluate')

    def test_manual_preview_only(self):
        args=dict(key=_GAIN,value='3')
        res=self.debug('preview',args)
        self.assertTrue(res['preview'])
        self.assertIs(res['data']['saved'],False)
        self.assertNotIn('token',res)
        self.assertEqual(self.d.previews,[('parameters',True,{_GAIN:'3'})])
        self.d.edit=False
        self.assertEqual(self.debug('preview',args)['error'],'model.permission')
        self.assertEqual(len(self.d.previews),1)

    def test_revocation_before_and_during(self):
        self.d.export=False
        with self.assertRaises(PermissionError):
            self.invoke()
        with self.assertRaises(PermissionError):
            self.debug('overview',{})
        self.d.export=True
        original=self.d.panel.neighborhood
        def interrupt(*args,**kwargs):
            res=original(*args,**kwargs)
            self.d.export=False
            return res
        self.d.panel.neighborhood=interrupt
        with self.assertRaises(ValueError):
            self.debug('topology',dict(key=_CAMERA))

    def test_no_project_for_synthetic_tests(self):
        self.d.export=False
        result=handle(None,self.actor,'toolEvaluate',dict(op='toolEvaluate'))
        self.assertEqual(result['passed'],result['total'])
        self.assertFalse(self.d.db.execute('select * from events').fetchall())

