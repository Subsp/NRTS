"""End-to-end tool ledger against local kernels. No hosted inference or test doubles."""
import json
import os
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch

from nrts.engineering.agent.contract import Ledger, describe
from nrts.engineering.agent.investigation import Project
from nrts.engineering.desk import Desk
from nrts.engineering.registers import generate
from nrts.engineering.vault import branch, revision
from test_register_import import example
from test_replay import VALVE, REQUIREMENTS, MACHINE, OPEN, CLOSE, OBSERVE, SHUT, JAM


class ExerciseAssistant(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        runtime=Path(os.getenv('DESK_RUNTIME') or Path(__file__).resolve().parents[1]/'runtime')
        tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        home=Path(tmp.name)
        env=patch.dict(os.environ,NRTS_STORAGE=str(home/'work'),SYSMLV2_CACHE_DIR=str(home/'cache'),
                       NRTS_LIB=str(runtime/'nrts/library'),NRTS_SYSML=str(runtime/'nrts/sysmlv2.exe'))
        env.start()
        cls.addClassCleanup(env.stop)
        d=cls.d=Desk(home/'store',runtime,flexo=False,validate_runtime=False)
        cls.addClassCleanup(d.close)
        secret='A'+secrets.token_urlsafe(28)
        d.access.setup('QA',secret)
        cls.a=a=d.access.lookup(d.access.login('QA',secret))
        cls.motor=d.create(a,'actuator',{'valve.sysml':VALVE,'requirements.sysml':REQUIREMENTS},shared=False)
        raw=generate(example())
        cls.table=d.create(a,'tracker',raw['files'],shared=False,rules=raw['rules'])
        cls.key=raw['rules'][0]['key']

    def selection(self,item):
        p,r=item['project'],item['revision']
        b=self.d.fork(self.a,p,r,'test '+secrets.token_hex(6))['branch']
        tool=Ledger(Project(self.d,self.a,p,b,r))
        json.dumps(describe(tool.actions))
        return tool,p,b,r

    def test_trace_and_fixed_guard_exploration_are_separate(self):
        l,p,b,r=self.selection(self.motor)
        self.assertNotIn('schedules',l.actions)
        m=l.call('machines',{})
        self.assertTrue(m['ok'],m)
        self.assertTrue(any(x['machine']==MACHINE for x in m['data']['rows']))
        req=dict(machine=MACHINE,events=[OPEN,CLOSE],pathBudget=32,**OBSERVE)
        outcome=l.call('trial',req)
        self.assertTrue(outcome['ok'],outcome)
        y=outcome['data']
        self.assertEqual(y['trial'],req|dict(maxSteps=64))
        self.assertEqual(y['observation']['status'],'satisfied')
        self.assertEqual((y['current'],y['consumed'],len(y['rows'])),(SHUT,2,2))
        self.assertIn(JAM,y['exploration']['unreachable'])
        self.assertNotIn('probe',json.dumps(y))
        self.assertNotIn('revision',y)
        j=l.call('trial',dict(req,events=[CLOSE],pathBudget=1))
        self.assertEqual(j['data']['status'],'unhandled')
        self.assertNotIn('unreachable',j['data']['exploration'])
        self.assertFalse(j['data']['saved'])
        with self.d.v.db() as db:self.assertEqual(branch(db,p,b)['head'],r)

    def test_strict_read_only_invalid_bindings(self):
        l,p,b,r=self.selection(self.motor)
        for arg in [dict(maxSteps=True),dict(pathBudget=-1),dict(events=[3]),dict(revision='other'),
                    dict(bindings={'x':{'metric':'bad'}})]:
            out=l.call('trial',dict(dict(machine=MACHINE,events=[]),**arg))
            self.assertEqual(out.get('error'),'agent.arguments')
        self.assertEqual(l.call('trial',dict(machine=MACHINE,events=[],requirement='wrong'))['error'],'model.binding')
        self.assertEqual(l.call('trial',dict(machine='bad',events=[]))['error'],'model.trial')
        with self.d.v.db() as db:self.assertEqual(branch(db,p,b)['head'],r)

    def test_lookup_and_proposal_rebuild_rows(self):
        l,p,b,r=self.selection(self.table)
        self.assertNotIn('trial',l.actions)
        self.assertNotIn('machines',l.actions)
        self.assertEqual(l.call('overview',{})['data']['registration']['failed'],1)
        x=l.call('schedules',{})
        self.assertTrue(x['ok'],x)
        self.assertTrue(x['data']['paired'])
        row=x['data']['rows'][0]
        self.assertEqual(row['leftSource']['row'],4)
        self.assertEqual(row['status'],'fails')
        self.assertEqual(l.call('schedules',{'section':'missing'})['data']['total'],0)
        result=l.call('schedules',dict(section='rows',query='发送位宽'))['data']
        self.assertEqual(result['rows'][0]['key'],self.key)
        self.assertNotIn('fields',result['rows'][0])
        self.assertFalse(l.call('schedules',dict(file='no'))['ok'])
        count=len(self.d.plans)
        y=l.call('preview',dict(key=self.key,value='8'))
        self.assertTrue(y['ok'],y)
        self.assertFalse(y['data']['saved'])
        self.assertEqual(y['data']['registration']['failed'],0)
        self.assertEqual(y['data']['sourceRows']['rows'][0]['row'],4)
        self.assertEqual(len(self.d.plans),count)
        with self.d.v.db() as db:
            self.assertEqual(branch(db,p,b)['head'],r)
            self.assertEqual(revision(db,p,r)['summary']['register']['failed'],1)
        plan=self.d.preview(self.a,p,b,r,'parameters',{'changes':{self.key:'8'}})
        self.d.save(self.a,plan['token'],'manual')
        self.assertEqual(l.call('schedules',{})['error'],'source.stale')

