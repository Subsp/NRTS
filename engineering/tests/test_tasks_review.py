"""Closed-loop checks for quantitative requirements attached to a specific merge."""
import os
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch

from nrts.engineering.desk import Desk
from nrts.engineering.workflows import daybook, worklog


SOURCE = b"""package Capture {
    private import ScalarValues::*;
    part detector {
        attribute width : Integer = 3840;
        attribute padded : Integer = 3848;
        attribute frameRate : Integer = 60;
    }
}
"""
WIDTH = 'Capture::detector::width'
PAD = 'Capture::detector::padded'
RATE = 'Capture::detector::frameRate'
GOALS = [dict(key=WIDTH,op='=',value='4096'),dict(key=PAD,op='=',value='4104')]
CORRECT = {WIDTH:'4096',PAD:'4104'}
SHORT = {WIDTH:'4088',PAD:'4096'}


class TaskReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        root = Path(temp.name)
        runtime = Path(os.getenv('DESK_RUNTIME') or os.getenv('NRTS_RUNTIME')
                       or Path(__file__).resolve().parents[1]/'runtime')
        env = dict(NRTS_STORAGE=str(root/'storage'),SYSMLV2_CACHE_DIR=str(root/'cache'))
        if (runtime/'nrts/sysmlv2.exe').is_file() and (runtime/'nrts/library').is_dir():
            env.update(NRTS_LIB=str(runtime/'nrts/library'),NRTS_SYSML=str(runtime/'nrts/sysmlv2.exe'))
        settings = patch.dict(os.environ, env)
        settings.start()
        cls.addClassCleanup(settings.stop)
        cls.d = d = Desk(root, runtime, flexo=False)
        cls.addClassCleanup(d.close)
        key = secrets.token_urlsafe(28)
        d.access.setup('owner',key)
        cls.owner = d.access.lookup(d.access.login('owner',key))
        for name,role,area in [('design','engineer','Capture'),('audit','reviewer','Capture'),
                               ('outside','reviewer','Logic'),('viewer','reader','Capture')]:
            key = secrets.token_urlsafe(28)
            d.access.set_user(cls.owner,name,role,['*'],[area],key)
            setattr(cls,name,d.access.lookup(d.access.login(name,key)))

    def setUp(self):
        initial = self.d.create(self.owner,secrets.token_hex(6),{'Capture.sysml':SOURCE},shared=False,
                                rules=[dict(key=PAD,op='=',other=WIDTH,shift='8',label='固定补齐八列')])
        self.p,self.main,self.start = [initial[k] for k in ('project','branch','revision')]

    def open_task(self,goals=GOALS,where=None,who=None,name='更改有效像素'):
        b,r = where or (self.main,self.start)
        return worklog(self.d,who or self.owner,self.p,b,r,
                       dict(action='open',goal=name,criteria='核对输入与接收宽度',targets=goals))['id']

    def task(self,ref,where):
        rows = daybook(self.d,self.owner,self.p,*where)['tasks']
        return next(t for t in rows if t['id']==ref)

    def update(self,ref,action,where,who=None,seq=None):
        if seq is None:
            seq = self.task(ref,where)['seq']
        return worklog(self.d,who or self.owner,self.p,*where,
                       dict(action=action,id=ref,seq=seq,note='已核对本次实际数据'))

    def edit(self,values,where=None):
        if where is None:
            b = self.d.fork(self.design,self.p,self.start,secrets.token_hex(4))['branch']
            r = self.start
        else:
            b,r = where
        plan = self.d.preview(self.design,self.p,b,r,'parameters',dict(changes=values))
        saved = self.d.save(self.design,plan['token'],'修改局部参数',plan['confirmSeal'],scope=(self.p,b,r))
        return b,saved['revision']

    def plan(self,source,main=None):
        return self.d.prepare_merge(self.design,self.p,*source,main or self.start)

    def submit(self,source,ref=None,plan=None):
        plan = plan or self.plan(source)
        return self.d.submit(self.design,plan['token'],'送审当前方案',plan['confirmSeal'],
                             scope=(self.p,*source),task_id=ref)['review']

    def accept(self,key,check=None):
        check = check or self.d.recheck(self.audit,self.p,key)
        decision = self.d.decide(self.audit,self.p,key,'approve','独立复算通过',check['token'])
        return self.main,decision['revision']

    def test_engineering_pass_is_insufficient_for_bound_goal(self):
        ref = self.open_task()
        before = self.edit(SHORT)
        self.update(ref,'note',before,self.design)
        plan = self.plan(before)
        self.assertTrue(plan['summary']['checkable'])
        measured = plan['taskChoices'][0]['targets']
        self.assertEqual([(t['left'],t['right'],t['status']) for t in measured],
                         [('4088','4096','fails'),('4096','4104','fails')])
        for item in measured:
            item.update(left=item['right'],status='holds')
        with self.assertRaisesRegex(ValueError,'目标'):
            self.submit(before,ref,plan)
        self.assertEqual(self.d.info(self.owner,self.p)['reviews'],[])
        corrected = self.edit(CORRECT,before)
        key = self.submit(corrected,ref)
        for actor in [self.design,self.outside,self.viewer]:
            with self.assertRaises(PermissionError):
                self.d.recheck(actor,self.p,key)
        fresh = self.d.recheck(self.audit,self.p,key)
        self.assertEqual(fresh['task']['id'],ref)
        self.assertEqual([o['status'] for o in fresh['task']['targets']],['holds','holds'])
        main = self.accept(key,fresh)
        with self.assertRaisesRegex(ValueError,'记录|核对'):
            self.update(ref,'done',main)
        self.update(ref,'note',main)
        with self.assertRaises((PermissionError,ValueError)):
            self.update(ref,'done',main,self.audit)
        self.update(ref,'done',main)
        done = self.task(ref,main)
        self.assertEqual(done['log'][-1]['detail']['review'],key)
        self.assertTrue(done['applies'])
        self.assertFalse(self.task(ref,(self.main,self.start))['applies'])
        self.update(ref,'reopen',main)
        with self.assertRaisesRegex(ValueError,'记录|核对'):
            self.update(ref,'done',main)
        self.update(ref,'note',main)
        self.update(ref,'done',main)
        self.assertTrue(self.task(ref,main)['applies'])
        self.assertTrue(self.d.events(self.owner,self.p)['intact'])

    def test_approval_not_transferable_to_another_task_or_unbound_submission(self):
        a = self.open_task()
        b = self.open_task([dict(key=PAD,op='>=',value='4000')],name='另行核对缓冲区下限')
        candidate = self.edit(CORRECT)
        self.update(a,'note',candidate,self.design)
        approved = self.accept(self.submit(candidate,a))
        self.update(a,'done',approved)
        self.update(b,'note',approved)
        with self.assertRaisesRegex(ValueError,'关联|无关'):
            self.update(b,'done',approved)
        branch = self.d.fork(self.design,self.p,approved[1],'独立帧率方案')['branch']
        extra = self.edit({RATE:'61'},(branch,approved[1]))
        key = self.submit(extra,plan=self.plan(extra,approved[1]))
        self.assertNotIn('task',self.d.review(self.owner,self.p,key)['plan'])
        current = self.accept(key)
        self.assertFalse(self.task(a,current)['applies'])
        self.assertTrue(self.task(a,approved)['applies'])
        self.update(b,'note',current)
        with self.assertRaisesRegex(ValueError,'关联|无关'):
            self.update(b,'done',current)
        self.update(a,'reopen',current)
        with self.assertRaises(ValueError):
            self.update(a,'done',current)
        for ref in [a,b]:
            self.assertEqual(self.task(ref,current)['state'],'open')

    def test_stale_sequences_cancel_and_sibling_task_are_rejected(self):
        main = (self.main,self.start)
        ref = self.open_task()
        seq = self.task(ref,main)['seq']
        source = self.edit(CORRECT)
        sibling = self.edit({RATE:'62'})
        other = self.open_task(where=sibling)
        plan = self.plan(source)
        self.assertEqual([x['id'] for x in plan['taskChoices']],[ref])
        self.update(ref,'note',main,self.design)
        with self.assertRaisesRegex(ValueError,'更新'):
            self.update(ref,'cancel',main,seq=seq)
        with self.assertRaisesRegex(ValueError,'更新'):
            self.submit(source,ref,plan)
        self.update(ref,'cancel',main)
        plan = self.plan(source)
        self.assertEqual(plan['taskChoices'],[])
        with self.assertRaises(ValueError):
            self.submit(source,other,plan)
        self.update(ref,'reopen',main)
        self.assertEqual([t['id'] for t in self.plan(source)['taskChoices']],[ref])
        self.assertEqual(self.d.info(self.owner,self.p)['reviews'],[])

    def test_goal_uses_result_of_three_way_merge(self):
        ref = self.open_task()
        parallel = self.edit({RATE:'62'})
        self.update(ref,'note',parallel,self.design)
        self.assertEqual(self.plan(parallel)['taskChoices'][0]['targets'][0]['status'],'fails')
        widths = self.edit(CORRECT)
        first = self.accept(self.submit(widths))
        latest = self.plan(parallel,first[1])
        self.assertEqual([(t['left'],t['status']) for t in latest['taskChoices'][0]['targets']],
                         [('4096','holds'),('4104','holds')])
        main = self.accept(self.submit(parallel,ref,latest))
        # The source note was written against 3840/3848. The merge incorporated a
        # separate width change, so that note cannot attest to the final 4096/4104.
        with self.assertRaisesRegex(ValueError,'记录|核对'):
            self.update(ref,'done',main)
        self.update(ref,'note',main)
        self.update(ref,'done',main)
        self.assertTrue(self.task(ref,main)['applies'])

    def test_cancel_between_recheck_and_decision_invalidates_only_its_review(self):
        ref = self.open_task()
        source = self.edit(CORRECT)
        key = self.submit(source,ref)
        independent = self.submit(self.edit({RATE:'62'}))
        check = self.d.recheck(self.audit,self.p,key)
        initial = (self.main,self.start)
        self.update(ref,'cancel',initial)
        cancel = self.task(ref,initial)['log'][-1]['detail']
        self.assertEqual(cancel['invalidated'],[key])
        reviews = {item['id']:item for item in self.d.info(self.owner,self.p)['reviews']}
        self.assertEqual((reviews[key]['taskId'],reviews[key]['state']),(ref,'stale'))
        self.assertEqual((reviews[independent]['taskId'],reviews[independent]['state']),(None,'pending'))
        self.update(ref,'reopen',initial)
        with self.assertRaises(ValueError):
            self.accept(key,check)
        self.assertEqual(self.d.info(self.owner,self.p)['revision']['id'],self.start)
        resubmitted = self.submit(source,ref)
        self.assertNotEqual(resubmitted,key)
        self.assertEqual(self.d.review(self.owner,self.p,resubmitted)['state'],'pending')
        self.assertTrue(self.d.events(self.owner,self.p)['intact'])

    def test_read_only_and_invalid_quantitative_criteria(self):
        with self.assertRaises((PermissionError,ValueError)):
            self.open_task(who=self.viewer)
        for bad in [GOALS*7,[dict(GOALS[0],other=PAD)],[dict(GOALS[0],shift='1')],
                    [dict(GOALS[0],key='Capture::nonexistent')],[dict(GOALS[0],value='not a number')]]:
            with self.subTest(targets=bad),self.assertRaises(ValueError):
                self.open_task(bad)
        self.assertEqual(daybook(self.d,self.owner,self.p,self.main,self.start)['tasks'],[])

if __name__ == '__main__':
    unittest.main()
