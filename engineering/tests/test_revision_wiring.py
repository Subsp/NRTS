"""Real parser, repository and review tests on two diverging interface designs."""
import os
from pathlib import Path
import secrets
import tempfile
import unittest

from nrts.engineering.desk import Desk
from nrts.engineering.model import overlay,delta,impact
from nrts.engineering.named_connections import verify

DOC='Fabric.sysml'

def fabric(count=8,reroute=None,extra=None):
    """Synthetic multi-lane interface, independent of any private project."""
    route=reroute or {}
    rows=['package SignalPath {','    port def BitChannel;','    part imager {']
    rows.extend(f'        port tx{i} : BitChannel;' for i in range(count))
    rows.extend(['    }','    part processor {'])
    rows.extend(f'        port rx{i} : BitChannel;' for i in range(max(11,count)))
    rows.append('    }')
    rows.extend(f'    connection lane{i} connect imager.tx{i} to processor.rx{route.get(i,i)};' for i in range(count))
    if extra is not None:rows.append(f'    connection tap connect imager.tx{extra} to processor.rx10;')
    rows.append('}')
    return ('\n'.join(rows)+'\n').encode('utf8')


class Wiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        runtime=Path(os.getenv('DESK_RUNTIME',Path(__file__).resolve().parents[1]/'runtime'))
        cls.d=d=Desk(Path(temp.name),runtime,flexo=False)
        cls.addClassCleanup(d.close)
        key=secrets.token_urlsafe(24)
        d.access.setup('owner',key)
        cls.owner=d.access.lookup(d.access.login('owner',key))
        for name,role in (('driver','admin'),('reviewer','reviewer'),('secondary','engineer')):
            key=secrets.token_urlsafe(24)
            d.access.set_user(cls.owner,name,role,['*'],['*'],key)
            setattr(cls,name,d.access.lookup(d.access.login(name,key)))

    def resolve(self,base,left,right,choices=None,only=None):
        files=[{DOC:data} for data in (base,left,right)]
        idx=[self.d.engine.inspect(f) for f in files]
        self.assertTrue(all(x['valid'] for x in idx))
        return overlay(self.d.engine,*files,*idx,choices=choices,only=only)

    def edit(self,actor,name,text):
        b=self.d.fork(actor,self.p,self.root,name)['branch']
        before=self.d.source(actor,self.p,self.root,DOC)
        plan=self.d.preview(actor,self.p,b,self.root,'source',dict(name=DOC,sha=before['sha'],text=text.decode('utf8')))
        h=self.d.save(actor,plan['token'],name,plan['confirmSeal'])['revision']
        return b,h

    def start(self):
        obj=self.d.create(self.owner,secrets.token_hex(8),{DOC:fabric()},shared=False)
        self.p,self.root=obj['project'],obj['revision']

    def accept(self,who,plan):
        key=self.d.submit(who,plan['token'],'请独立复核',plan['confirmSeal'])['review']
        reviewed=self.d.recheck(self.reviewer,self.p,key)
        self.assertEqual(reviewed['upstream'],plan['upstream'])
        return self.d.decide(self.reviewer,self.p,key,'approve','已复核',reviewed['token'])['revision']

    def test_four_conflicts_after_trimming_and_swap(self):
        self.start()
        a,ah=self.edit(self.owner,'收窄至四路',fabric(4))
        b,bh=self.edit(self.secondary,'八路成对调换',fabric(reroute={i:i^1 for i in range(8)}))
        history=self.d.compare(self.owner,self.p,self.root,ah)
        old={item['key']:item for item in history['impact']['items'] if item.get('originSide')=='before'}
        self.assertIn('SignalPath::lane6',old)
        self.assertIn('SignalPath::processor::rx6',old)
        self.assertIn('变更前',old['SignalPath::lane6']['reason'])
        target=self.accept(self.owner,self.d.prepare_merge(self.owner,self.p,a,ah,self.root))
        def plan(votes=None):
            return self.d.prepare_merge(self.secondary,self.p,b,bh,target,votes)
        blocked=plan()['conflicts']
        self.assertEqual({x['connection'] for x in blocked},{'SignalPath::lane'+str(i) for i in range(4,8)})
        self.assertTrue(all(x['blockedIncoming'] and len(x['group'])==2 for x in blocked))
        votes={x['key']:'current' for x in blocked}
        with self.assertRaises(ValueError):plan(dict.fromkeys(votes,'incoming'))
        req=plan(votes)
        evidence=req['upstream']['wireFiles'][0]
        self.assertEqual(evidence['applied'],['SignalPath::lane'+str(i) for i in range(4)])
        self.assertEqual(evidence['skipped'],['SignalPath::lane'+str(i) for i in range(4,8)])
        self.assertEqual((req['delta']['connectionsAdded'],req['delta']['connectionsRemoved']),(4,4))
        self.assertEqual(req['summary']['unresolved'],0)
        final=self.accept(self.secondary,req)
        self.assertEqual(self.d.source(self.owner,self.p,final,DOC)['text'].encode(),fabric(4,{0:1,1:0,2:3,3:2}))
        self.assertEqual(self.d.source(self.owner,self.p,target,DOC)['text'].encode(),fabric(4))

    def test_preserve_disjoint_change_and_skip_entire_orphan(self):
        self.start()
        a,ah=self.edit(self.owner,'收窄',fabric(4))
        b,bh=self.edit(self.driver,'分支与旁路',fabric(reroute={2:9},extra=6))
        def preview(votes=None):
            return self.d.preview(self.secondary,self.p,a,ah,'combine',dict(branch=b,source=bh,choices=votes))
        blocked=preview()['conflicts']
        self.assertEqual(len(blocked),1)
        self.assertTrue(blocked[0]['blockedIncoming'])
        self.assertIn('imager::tx6',blocked[0]['reason'])
        plan=preview({blocked[0]['key']:'current'})
        revision=self.d.save(self.secondary,plan['token'],'跳过已删除端点',plan['confirmSeal'])['revision']
        self.assertEqual(self.d.source(self.owner,self.p,revision,DOC)['text'].encode(),fabric(4,{2:9}))
        self.assertEqual(self.d.info(self.driver,self.p,b)['revision']['id'],bh)
        ready=self.d.prepare_merge(self.secondary,self.p,a,revision,self.root)
        self.assertEqual(ready['editors'],['driver','owner','secondary'])
        review=self.d.submit(self.secondary,ready['token'],'合成提交',ready['confirmSeal'])['review']
        for actor in [self.driver,self.owner]:
            self.assertFalse(self.d.review(actor,self.p,review)['canReview'])
            with self.assertRaises(PermissionError):self.d.recheck(actor,self.p,review)
        checked=self.d.recheck(self.reviewer,self.p,review)
        result=self.d.decide(self.reviewer,self.p,review,'approve','完成回读',checked['token'])
        self.assertEqual(self.d.source(self.owner,self.p,result['revision'],DOC)['text'].encode(),fabric(4,{2:9}))

    def test_partial_swap_cannot_survive(self):
        base=fabric();cut=fabric(4);swap=fabric(reroute={2:6,6:2})
        bad=self.resolve(base,cut,swap)['conflicts']
        self.assertEqual(len(bad),1)
        self.assertEqual(bad[0]['group'],['SignalPath::lane2','SignalPath::lane6'])
        self.assertTrue(bad[0]['blockedIncoming'])
        with self.assertRaisesRegex(ValueError,'整组跳过'):
            self.resolve(base,cut,swap,{bad[0]['key']:'current'})
        with self.assertRaises(ValueError):
            self.resolve(base,cut,swap,{bad[0]['key']:'incoming'})
        # A separate safe move survives without the unpaired transfer.
        more=fabric(reroute={1:10,2:6,6:2})
        safe=self.resolve(base,cut,more,{bad[0]['key']:'current'})
        self.assertEqual(safe['files'][DOC],fabric(4,{1:10}))

    def test_same_wire_two_destinations_and_new_surviving_tap(self):
        base=fabric();left=fabric(reroute={6:9});right=fabric(reroute={6:10})
        x=self.resolve(base,left,right)['conflicts']
        self.assertEqual(len(x),1)
        self.assertFalse(x[0]['blockedIncoming'])
        self.assertIn('rx9',x[0]['current'])
        self.assertIn('rx10',x[0]['incoming'])
        self.assertEqual(self.resolve(base,left,right,{x[0]['key']:'incoming'})['files'][DOC],right)
        result=self.resolve(base,fabric(4),fabric(extra=2))
        self.assertEqual(result['files'][DOC],fabric(4,extra=2))

    def test_endpoint_proof_rejects_missing_or_partial_readback(self):
        index=self.d.engine.inspect({DOC:fabric()})
        destroyed=self.d.engine.inspect({DOC:fabric(4)})
        item=index['links'][6]
        ends=tuple(item['sourcePath']),tuple(item['targetPath'])
        verify(index,DOC,{item['key']:ends})
        with self.assertRaises(ValueError):verify(destroyed,DOC,{item['key']:ends})
        changed=self.d.engine.inspect({DOC:fabric(reroute={6:10})})
        with self.assertRaises(ValueError):verify(changed,DOC,{item['key']:ends})
        for half in [b'connection half;',b'connection half connect imager.tx2;',
                     b'connection half connect imager.tx6 to processor.rx10;']:
            raw=fabric(4).replace(b'connection lane2 connect imager.tx2 to processor.rx2;',half)
            self.assertFalse(self.d.engine.inspect({DOC:raw})['valid'])

    def test_literal_and_connection_conflicts_resolve_without_splitting_swaps(self):
        def frame(data,value):
            return data.replace(b'    part imager {',
                b'    private import ScalarValues::*;\n    attribute clockRate : Integer = '+str(value).encode()+b';\n    part imager {')
        base=frame(fabric(),60)
        left=frame(fabric(4),61)
        right=frame(fabric(reroute={i:i^1 for i in range(8)}),62)
        decisions=self.resolve(base,left,right)['conflicts']
        self.assertEqual(sum(x['kind']=='connection' for x in decisions),4)
        self.assertEqual(sum(x['kind']=='parameter' for x in decisions),1)
        choices={x['key']:'incoming' if x['kind']=='parameter' else 'current' for x in decisions}
        combined=self.resolve(base,left,right,choices)['files'][DOC]
        switched=fabric(4,{i:i^1 for i in range(4)})
        self.assertEqual(combined,frame(switched,62))
        # Selective rollback of just the clock retains all four accepted links.
        undo=self.resolve(combined,combined,left,only=['SignalPath::clockRate'])
        self.assertEqual(undo['files'][DOC],frame(switched,61))
        with self.assertRaisesRegex(ValueError,'无法|不支持'):
            self.resolve(combined,combined,left+b'// unverified structural delta\n',only=['SignalPath::clockRate'])

    def test_unrelated_new_claim_on_same_end_needs_explicit_decision(self):
        left=fabric(reroute={1:10})
        right=fabric(reroute={2:10})
        issues=self.resolve(fabric(),left,right)['conflicts']
        self.assertEqual(len(issues),1)
        self.assertIn('rx10',issues[0]['reason'])
        self.assertIn('lane1',issues[0]['reason'])
        self.assertFalse(issues[0]['blockedIncoming'])
        both=self.resolve(fabric(),left,right,{issues[0]['key']:'incoming'})
        self.assertEqual(both['files'][DOC],fabric(reroute={1:10,2:10}))

    def test_full_impact_selection_exceeds_preview_row_limit(self):
        for size in (48,68):
            left,right={DOC:fabric(size)},{DOC:fabric(size,{i:i^1 for i in range(size)})}
            old,new=[self.d.engine.inspect(x) for x in (left,right)]
            diff=delta(old,new,left,right,details=True)
            self.assertEqual(len(diff['addLinks']),40)
            self.assertEqual(diff['connectionsAdded'],size)
            result=impact(self.d.engine,new,diff,before=old)
            self.assertEqual(result['targets'],size)
            self.assertEqual(sum(x['status']=='selected' for x in result['items']),min(size,64))
            self.assertTrue(result['limited'])

