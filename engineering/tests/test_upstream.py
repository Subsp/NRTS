"""End-to-end native sync checks on generated isolated models."""
import os
import secrets
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from nrts.engineering.desk import Desk
from nrts.engineering.upstream import decode_result

SOURCE = """package Camera {
    private import ScalarValues::*;
    part processing {
        attribute classifierBits : Integer = 8;
        attribute width : Integer = 3840;
        attribute padded : Integer = 3848;
    }
}
"""
FILENAME='model.sysml'

def model(source):
    return {FILENAME:source.encode('utf8')}

class NativeChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        runtime=(Path(os.environ['NRTS_OPENSYSML']).resolve().parent if os.getenv('NRTS_OPENSYSML')
                 else Path(os.getenv('NRTS_RUNTIME',Path(__file__).resolve().parents[1]/'runtime')))
        if not (runtime/'sysml.exe').is_file():
            raise unittest.SkipTest('Set NRTS_RUNTIME to the engineering runtime directory')
        cls.d=d=Desk(Path(tmp.name),runtime,flexo=False)
        cls.addClassCleanup(d.close)
        password=secrets.token_urlsafe(28)
        d.access.setup('owner',password)
        cls.a=d.access.lookup(d.access.login('owner',password))
        for name,role in [('review','reviewer'),('reader','reader')]:
            password=secrets.token_urlsafe(28)
            d.access.set_user(cls.a,name,role,['*'],['*'],password)
            setattr(cls,name,d.access.lookup(d.access.login(name,password)))

    def start(self):
        p=self.d.create(self.a,secrets.token_hex(6),model(SOURCE),shared=False)
        self.pid=p['project']
        self.base=p['revision']
        return self.d.fork(self.a,self.pid,self.base,'first')['branch']

    def edit(self,b,r,text):
        doc=self.d.source(self.a,self.pid,r,FILENAME)
        return self.d.preview(self.a,self.pid,b,r,'source',dict(name=FILENAME,sha=doc['sha'],text=text))

    def accept(self,pt):
        d=self.d
        key=d.submit(self.a,pt['token'],'submit',pt['confirmSeal'])['review']
        result=d.recheck(self.review,self.pid,key)
        self.assertEqual(result['upstream'],pt['upstream'])
        return d.decide(self.review,self.pid,key,'approve','accept',result['token'])['revision']

    def test_delete_requires_new_confirmation_at_submission(self):
        d=self.d;b=self.start()
        short=SOURCE.replace('        attribute padded : Integer = 3848;\n','')
        pt=self.edit(b,self.base,short)
        self.assertTrue(pt['upstream']['confirmDeletes'])
        with self.assertRaises(ValueError):d.save(self.a,pt['token'],'no','not approved')
        pt=self.edit(b,self.base,short)
        r=d.save(self.a,pt['token'],'drop',pt['confirmSeal'])['revision']
        plan=lambda:d.prepare_merge(self.a,self.pid,b,r,self.base)
        with self.assertRaises(ValueError):d.submit(self.a,plan()['token'],'no')
        self.accept(plan())
        self.assertTrue(d.info(self.a,self.pid)['revision']['meta']['deleteConfirmed'])

    def test_structural_merge_and_recheck(self):
        d=self.d;b=self.start()
        peer=d.fork(self.a,self.pid,self.base,'monitor')['branch']
        pt=self.edit(b,self.base,SOURCE.replace('= 8;','= 9;').replace('= 3840;','= 3848;'))
        r=d.save(self.a,pt['token'],'main changes')['revision']
        dest=self.accept(d.prepare_merge(self.a,self.pid,b,r,self.base))
        second=self.edit(peer,self.base,SOURCE.replace('    part processing','    part monitor;\n    part processing'))
        src=d.save(self.a,second['token'],'add')['revision']
        plan=lambda:d.prepare_merge(self.a,self.pid,peer,src,dest)
        m=plan()
        self.assertGreater(m['upstream']['original']['conflict'],0)
        self.assertTrue(m['upstream']['confirmConflicts'])
        self.assertEqual(m['upstream']['gitFiles'],[FILENAME])
        self.assertEqual(m['delta']['parameters'],[])
        with self.assertRaises(ValueError):d.submit(self.a,m['token'],'without resolution')
        final=self.accept(plan())
        text=d.source(self.a,self.pid,final,FILENAME)['text']
        for x in ['part monitor;','= 9;','width : Integer = 3848;']:self.assertIn(x,text)
        self.assertEqual(d.compare(self.a,self.pid,dest,final)['upstream']['final']['create'],2)

    def test_failure_never_uses_legacy_approval(self):
        b=self.start()
        with patch('nrts.engineering.upstream.diff',side_effect=ValueError('engine stopped')):
            with self.assertRaisesRegex(ValueError,'engine stopped'):
                self.edit(b,self.base,SOURCE.replace('= 8;','= 9;'))
        self.assertEqual(self.d.info(self.a,self.pid,b)['revision']['id'],self.base)

    def test_parameter_choice_does_not_acknowledge_a_second_file(self):
        d=self.d
        raw={**model(SOURCE),'other.sysml':b'package Other { part Lens; }\n'}
        p=d.create(self.a,secrets.token_hex(6),raw,shared=False)
        self.pid=p['project']
        root=p['revision']
        a,b=[d.fork(self.a,self.pid,root,name)['branch'] for name in ('main change','other change')]
        key='Camera::processing::classifierBits'
        def apply(branch,value):
            pt=d.preview(self.a,self.pid,branch,root,'parameters',dict(changes={key:value}))
            return d.save(self.a,pt['token'],'edit')['revision']
        first=apply(a,'9')
        dest=self.accept(d.prepare_merge(self.a,self.pid,a,first,root))
        second=apply(b,'10')
        plan=d.prepare_merge(self.a,self.pid,b,second,dest,{key:'incoming'})
        self.assertGreater(plan['upstream']['combined']['conflict'],0)
        self.assertFalse(plan['upstream']['confirmConflicts'])
        name='other.sysml'
        doc=d.source(self.a,self.pid,second,name)
        pt=d.preview(self.a,self.pid,b,second,'source',dict(name=name,sha=doc['sha'],text=doc['text']+'// review\n'))
        third=d.save(self.a,pt['token'],'comment')['revision']
        mixed=d.prepare_merge(self.a,self.pid,b,third,dest,{key:'incoming'})
        self.assertTrue(mixed['upstream']['confirmConflicts'])
        with self.assertRaises(ValueError):d.submit(self.a,mixed['token'],'unconfirmed')

    def test_full_graph_not_per_file(self):
        left=model(SOURCE)
        left['sub/one.sysml']=b'package Support { part thing; }\n'
        right=dict(left)
        right[FILENAME]=SOURCE.replace('= 8;','= 10;').encode()
        result=self.d.engine.sync_diff(right,left)
        self.assertEqual(result['delete'],0)
        self.assertGreater(result['update'],0)

    def test_identity_preview_and_rename(self):
        b=self.start()
        with self.assertRaises(PermissionError):
            self.d.preview(self.reader,self.pid,b,self.base,'identity',dict(name=FILENAME))
        pt=self.d.preview(self.a,self.pid,b,self.base,'identity',dict(name=FILENAME))
        self.assertGreater(pt['identity']['annotated'],0)
        self.assertTrue(pt['upstream']['confirmDeletes'])
        r=self.d.save(self.a,pt['token'],'identity',pt['confirmSeal'])['revision']
        doc=self.d.source(self.a,self.pid,r,FILENAME)['text']
        self.assertTrue(doc.startswith(SOURCE))
        self.assertIn('IdentityMetadata::ElementId',doc)
        self.assertTrue(pt['summary']['checkable'],pt['summary']['blocks'])
        self.accept(self.d.prepare_merge(self.a,self.pid,b,r,self.base))
        left='package Test { part def Box { @IdentityMetadata::ElementId { id = "8f3a41d0"; } } }\nmetadata : IdentityMetadata::ProjectRef about Test { projectId = "example"; }\n'
        right=left.replace('Box','Camera')
        diff=self.d.engine.sync_diff(model(right),model(left))
        self.assertEqual(diff['delete']+diff['create'],0)
        self.assertIn('8f3a41d0',[r['element'] for r in diff['entries']])

    def test_rejects_partial_and_refused(self):
        for text in [b'not a report',b'sync diff against unbound scope\n1 create(s), 0 update(s), 0 delete(s), 0 conflict(s)\n',
                     b'sync diff against unbound scope\ndelete   foo\n0 create(s), 0 update(s), 1 delete(s), 0 conflict(s)\n']:
            with self.assertRaises(ValueError):decode_result(CompletedProcess([],0,text,b''))
