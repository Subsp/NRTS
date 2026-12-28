"""Role changes, concurrent engineering work, restart and nested branch tests."""
import os
from pathlib import Path
import secrets
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from nrts.engineering.desk import Desk

SOURCE=b"""package Survey {
    private import ScalarValues::*;
    part detector {
        attribute columns : Integer = 800;
        attribute padded : Integer = 816;
        attribute frameRate : Integer = 60;
    }
}
"""
COL='Survey::detector::columns'
PAD='Survey::detector::padded'
FPS='Survey::detector::frameRate'


class RevisionSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name)
        cls.runtime=Path(os.getenv('DESK_RUNTIME',Path(__file__).resolve().parents[1]/'runtime'))
        cls.d=d=Desk(cls.root,cls.runtime,flexo=False)
        cls.addClassCleanup(d.close)
        key=secrets.token_urlsafe(28)
        d.access.setup('owner',key)
        cls.owner=d.access.lookup(d.access.login('owner',key))
        cls.pw={}
        for name,role,areas in [('engineer','engineer',['*']),('narrow','engineer',[COL]),
                                ('audit','reviewer',['*']),('other','admin',['*'])]:
            key=secrets.token_urlsafe(28)
            cls.pw[name]=key
            d.access.set_user(cls.owner,name,role,['*'],areas,key)
            setattr(cls,name,d.access.lookup(d.access.login(name,key)))

    def setUp(self):
        obj=self.d.create(self.owner,secrets.token_hex(6),{'Survey.sysml':SOURCE},shared=False,
                          rules=[{'key':COL,'other':PAD,'op':'<=','label':'检查填充宽度'}])
        self.p=obj['project'];self.main=obj['branch'];self.initial=obj['revision']

    def branch(self,name,head=None):
        return self.d.fork(self.engineer,self.p,head or self.initial,name)['branch']

    def values(self,branch=None):
        return {z['key']:z['value'] for z in self.d.info(self.owner,self.p,branch)['index']['parameters']}

    def plan(self,b,values,who=None,head=None):
        return self.d.preview(who or self.engineer,self.p,b,head or self.initial,
                              'parameters',dict(changes=values))

    def edit(self,b,values,who=None,head=None):
        plan=self.plan(b,values,who,head)
        return self.d.save(who or self.engineer,plan['token'],'改参数',plan['confirmSeal'])['revision']

    def submit(self,b,r,main=None,who=None):
        actor=who or self.engineer
        plan=self.d.prepare_merge(actor,self.p,b,r,main or self.initial)
        return self.d.submit(actor,plan['token'],'送独立复核',plan['confirmSeal'])['review']

    def accept(self,key):
        verify=self.d.recheck(self.audit,self.p,key)
        return self.d.decide(self.audit,self.p,key,'approve','确认方案',verify['token'])['revision']

    def test_second_login_same_person_cannot_confirm_or_mutate(self):
        b=self.branch('方案')
        actor=self.d.access.lookup(self.d.access.login('engineer',self.pw['engineer']))
        plan=self.plan(b,{COL:'850'})
        self.assertFalse(plan['summary']['checkable'])
        plan['summary']['checkable']=True
        with self.assertRaises(ValueError):
            self.d.save(actor,plan['token'],'不同会话')
        r=self.d.save(self.engineer,plan['token'],'保留待返修方案')['revision']
        self.assertFalse(self.d.info(self.engineer,self.p,b)['revision']['summary']['checkable'])
        req=self.d.prepare_merge(self.engineer,self.p,b,r,self.initial)
        req['summary']['checkable']=True
        with self.assertRaises(ValueError):self.d.submit(self.engineer,req['token'],'客户端改变判据')
        self.assertEqual(self.d.info(self.owner,self.p)['reviews'],[])

    def test_simultaneous_save_exactly_one_revision(self):
        b=self.branch('共同方案')
        attempts=[(self.engineer,self.plan(b,{COL:'802'})),
                  (self.other,self.plan(b,{COL:'803'},self.other))]
        def submit(pair):
            actor,preview=pair
            try:return self.d.save(actor,preview['token'],'接收新值')['revision']
            except ValueError as exc:
                self.assertIn('版本已更新',str(exc))
                return None
        with ThreadPoolExecutor(max_workers=2) as workers:results=list(workers.map(submit,attempts))
        self.assertEqual(results.count(None),1)
        info=self.d.info(self.owner,self.p,b)
        self.assertEqual(len(info['history']),2)
        self.assertIn(info['revision']['id'],results)
        self.assertTrue(self.d.events(self.owner,self.p)['intact'])

    def test_prior_approval_does_not_cross_a_new_main(self):
        a=self.branch('采集列数')
        b=self.branch('帧频')
        left=self.edit(a,{COL:'805'})
        right=self.edit(b,{FPS:'62'})
        with patch.object(self.d.engine,'sync_diff',wraps=self.d.engine.sync_diff) as native:
            first=self.submit(a,left)
            self.assertEqual(native.call_count,1)
        second=self.submit(b,right)
        stale=self.d.recheck(self.audit,self.p,second)
        latest=self.accept(first)
        with self.assertRaises(ValueError):
            self.d.decide(self.audit,self.p,second,'approve','过期确认',stale['token'])
        self.assertEqual(self.d.review(self.owner,self.p,second)['state'],'stale')
        self.assertEqual(self.values(),{COL:'805',PAD:'816',FPS:'60'})
        fresh=self.submit(b,right,latest)
        self.accept(fresh)
        self.assertEqual(self.values(),{COL:'805',PAD:'816',FPS:'62'})

    def test_partial_undo_keeps_later_values_and_scope(self):
        a=self.branch('联合变更')
        first=self.edit(a,{COL:'810',PAD:'824'})
        merged=self.accept(self.submit(a,first))
        b=self.branch('独立后续',merged)
        head=self.edit(b,{FPS:'61'},head=merged)
        def undo(keys):
            return self.d.preview(self.narrow,self.p,b,head,'undo',dict(target=merged,keys=keys))
        with self.assertRaises(PermissionError):undo([COL,PAD])
        with self.assertRaises(PermissionError):undo([COL,FPS])
        restore=undo([COL])
        self.assertEqual(restore['changes'],[COL])
        result=self.d.save(self.narrow,restore['token'],'只恢复列数',restore['confirmSeal'])
        self.assertEqual(self.values(b),{COL:'800',PAD:'824',FPS:'61'})
        with self.assertRaises(PermissionError):
            self.d.prepare_merge(self.narrow,self.p,b,result['revision'],merged)
        self.accept(self.submit(b,result['revision'],merged))
        self.assertEqual(self.values(),{COL:'800',PAD:'824',FPS:'61'})

    def test_crossed_combinations_do_not_guess_a_common_base(self):
        a=self.branch('甲');b=self.branch('乙')
        ah=self.edit(a,{COL:'801',PAD:'832'})
        bh=self.edit(b,{COL:'802',FPS:'62'})
        x=self.branch('以甲为准',ah);y=self.branch('以乙为准',bh)
        def cross(target,head,src,revision):
            plan=self.d.preview(self.engineer,self.p,target,head,'combine',
                                dict(branch=src,source=revision,choices={COL:'current'}))
            return self.d.save(self.engineer,plan['token'],'保留本方案冲突值',plan['confirmSeal'])['revision']
        xh=cross(x,ah,b,bh)
        yh=cross(y,bh,a,ah)
        with self.assertRaisesRegex(ValueError,'多个共同起点'):
            self.d.preview(self.engineer,self.p,x,xh,'combine',dict(branch=y,source=yh))
        self.assertEqual(self.values(x),{COL:'801',PAD:'832',FPS:'62'})
        self.assertEqual(self.values(y),{COL:'802',PAD:'832',FPS:'62'})

    def test_revoked_reviewer_cannot_confirm_after_regrant(self):
        who='temporary'+secrets.token_hex(3)
        secret=secrets.token_urlsafe(22)
        self.d.access.set_user(self.owner,who,'reviewer',['*'],['*'],secret)
        actor=self.d.access.lookup(self.d.access.login(who,secret))
        b=self.branch('更换审查人')
        key=self.submit(b,self.edit(b,{COL:'814'}))
        pending=self.d.recheck(actor,self.p,key)
        self.d.access.set_user(self.owner,who,'reader',['*'],[])
        self.assertFalse(self.d.access.allowed(actor,'review',self.p,[COL]))
        self.d.access.set_user(self.owner,who,'reviewer',['*'],['*'])
        rebound=self.d.access.lookup(self.d.access.login(who,secret))
        with self.assertRaises(ValueError):
            self.d.decide(rebound,self.p,key,'approve','旧会话的复验',pending['token'])
        self.assertEqual(self.d.review(rebound,self.p,key)['state'],'pending')
        self.accept(key)
        self.assertEqual(self.values()[COL],'814')

    def test_dialogue_after_switch_cannot_write_other_scope(self):
        first=self.branch('原方案');second=self.branch('已切换')
        stale=self.plan(first,{COL:'808'})
        with self.assertRaisesRegex(ValueError,'当前界面'):
            self.d.save(self.engineer,stale['token'],'混淆方案',scope=(self.p,second,self.initial))
        self.assertEqual(self.values(first)[COL],'800')
        preview=self.plan(first,{COL:'808'})
        saved=self.d.save(self.engineer,preview['token'],'确认修改',scope=(self.p,first,self.initial))
        proposal=self.d.prepare_merge(self.engineer,self.p,first,saved['revision'],self.initial)
        with self.assertRaisesRegex(ValueError,'当前工程'):
            self.d.submit(self.engineer,proposal['token'],'切换过方案',scope=(self.p,second,saved['revision']))
        self.assertEqual(self.d.info(self.owner,self.p)['reviews'],[])
        self.assertEqual(self.values(second)[COL],'800')

    def test_restart_keeps_review_but_requires_fresh_confirmation(self):
        with tempfile.TemporaryDirectory() as temp:
            auth1=secrets.token_urlsafe(25)
            auth2=secrets.token_urlsafe(25)
            first=Desk(Path(temp),self.runtime,flexo=False,validate_runtime=False)
            try:
                first.access.setup('lead',auth1)
                lead=first.access.lookup(first.access.login('lead',auth1))
                first.access.set_user(lead,'witness','reviewer',['*'],['*'],auth2)
                witness=first.access.lookup(first.access.login('witness',auth2))
                project=first.create(lead,'重启验证',{'Survey.sysml':SOURCE},shared=False)
                p,h=project['project'],project['revision']
                b=first.fork(lead,p,h,'试验')['branch']
                pt=first.preview(lead,p,b,h,'parameters',dict(changes={FPS:'55'}))
                rev=first.save(lead,pt['token'],'帧率调整')['revision']
                candidate=first.prepare_merge(lead,p,b,rev,h)
                key=first.submit(lead,candidate['token'],'待批准')['review']
                old=first.recheck(witness,p,key)
            finally:first.close()
            again=Desk(Path(temp),self.runtime,flexo=False,validate_runtime=False)
            try:
                witness=again.access.lookup(again.access.login('witness',auth2))
                self.assertTrue(again.review(witness,p,key)['canReview'])
                with self.assertRaises(ValueError):
                    again.decide(witness,p,key,'approve','旧复验',old['token'])
                fresh=again.recheck(witness,p,key)
                result=again.decide(witness,p,key,'approve','重新核对后同意',fresh['token'])
                self.assertIn('= 55;',again.source(witness,p,result['revision'],'Survey.sysml')['text'])
                self.assertEqual(again.source(witness,p,h,'Survey.sysml')['text'].encode(),SOURCE)
                self.assertTrue(again.events(witness,p)['intact'])
            finally:again.close()

