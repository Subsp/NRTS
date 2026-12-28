"""End-to-end domain tests, with real compilers and Git. Temporary projects stay local."""
import json,secrets,sys,os,unittest,zipfile,io,tempfile
from pathlib import Path
from nrts.engineering.desk import Desk
from nrts.engineering.vault import *
from nrts.engineering.model import *
HOME=Path(__file__).resolve().parents[1]
CAM=Path(os.environ.get('NRTS_TEST_CAMERA',HOME / 'private' / 'Conditions.sysml'))
def readmap(d):return {x['name']:x['key'] for x in d['index']['parameters']}
def valmap(d):return {x['name']:x['value'] for x in d['index']['parameters']}
def secret():return secrets.token_urlsafe(32)
@unittest.skipUnless(CAM.is_file(),'需要本机相机模型或设置 NRTS_TEST_CAMERA')
class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.d=d=Desk(Path(cls.tmp.name),HOME/'runtime',flexo=False)
        cls.raw={CAM.name:CAM.read_bytes()}
        cls.original=digest(cls.raw[CAM.name])
        access=d.access
        pw=secret();access.setup('admin',pw)
        cls.ad=ad=access.lookup(access.login('admin',pw))
        cls.engineers=[]
        cls.actors={}
        for name,role,areas in [('alpha','engineer',['ReportedLogic']),('beta','engineer',['ReportedSimulation']),
                                ('carol','reviewer',['*']),('all','engineer',['*']),('audit','reader',['*'])]:
            pw=secret();access.set_user(ad,name,role,['*'],areas,pw)
            cls.actors[name]=access.lookup(access.login(name,pw))
    @classmethod
    def tearDownClass(cls):
        cls.d.close();cls.tmp.cleanup()
        assert cls.original==digest(CAM.read_bytes())
    def new(self):
        idx=self.d.inspect_input(self.ad,self.raw)
        m={p['name']:p['key'] for p in idx['parameters']};self.keys=m
        q=self.d.create(self.ad,'案例'+secrets.token_hex(3),self.raw,shared=False,rules=[
            dict(key=m['classifierBits'],op='<=',value='10',label='判据上限'),
            dict(key=m['widthPixels'],op='<=',other=m['paddedWidthPixels'],label='仿真宽度')])
        self.pid=q['project'];self.root=q['revision'];self.main=q['branch']
        self.al=self.actors['alpha'];self.be=self.actors['beta'];self.rv=self.actors['carol'];self.all=self.actors['all']
    def edit(self,actor,branch,head,values):
        p=self.d.preview(actor,self.pid,branch,head,'parameters',{'changes':{self.keys[k]:v for k,v in values.items()}})
        saved=self.d.save(actor,p['token'],'修改数值')
        return saved['revision'],p
    def merge(self,actor,b,h,target):
        p=self.d.prepare_merge(actor,self.pid,b,h,target)
        self.assertFalse(p.get('conflicts'))
        req=self.d.submit(actor,p['token'],'提交审查')['review']
        with self.assertRaises(PermissionError):self.d.recheck(actor,self.pid,req)
        s=self.d.recheck(self.rv,self.pid,req)
        m=self.d.decide(self.rv,self.pid,req,'approve','独立复验通过',s['token'])
        with self.assertRaises(ValueError):self.d.decide(self.rv,self.pid,req,'approve','重复',s['token'])
        return m['revision']
    def test_dual(self):
        self.new();d=self.d;p=self.pid;root=self.root
        d.tag(self.rv,p,root,'冻结基线')
        A=d.fork(self.al,p,root,'图像')['branch'];B=d.fork(self.be,p,root,'传感')['branch']
        with self.assertRaises(PermissionError):self.edit(self.al,A,root,{'widthPixels':'4096'})
        with self.assertRaises(PermissionError):d.export(self.actors['audit'],p,root)
        with self.assertRaises(ValueError):self.edit(self.ad,self.main,root,{'classifierBits':'10'})
        a,pa=self.edit(self.al,A,root,{'classifierBits':'10'})
        with self.assertRaises(ValueError):d.save(self.al,pa['token'],'重复保存')
        with self.assertRaises(ValueError):self.edit(self.al,A,root,{'classifierBits':'11'})
        b,pb=self.edit(self.be,B,root,{'widthPixels':'4096'})
        self.assertFalse(pb['summary']['checkable'])
        plan=d.prepare_merge(self.be,p,B,b,root)
        with self.assertRaises(ValueError):d.submit(self.be,plan['token'],'越界')
        b2,_=self.edit(self.be,B,b,{'paddedWidthPixels':'4104'})
        waiting=d.submit(self.be,d.prepare_merge(self.be,p,B,b2,root)['token'],'主线未推进时')['review']
        ma=self.merge(self.al,A,a,root)
        self.assertEqual(d.review(self.rv,p,waiting)['state'],'stale')
        mb=self.merge(self.be,B,b2,ma)
        self.assertEqual(valmap(d.info(self.ad,p))['classifierBits'],'10')
        self.assertEqual(valmap(d.info(self.ad,p))['widthPixels'],'4096')
        undo=d.fork(self.al,p,mb,'恢复位宽')['branch']
        plan=d.preview(self.al,p,undo,mb,'undo',{'target':ma,'keys':[self.keys['classifierBits']]})
        rr=d.save(self.al,plan['token'],'仅撤销甲')['revision']
        items={x['key'].split('::')[-1]:x for x in d.evidence(self.rv,p,rr)['items']}
        self.assertEqual(items['classifierBits']['state'],'stale')
        self.assertEqual(items['classifierBits']['basis']['rev'],ma)
        self.assertEqual(items['widthPixels']['state'],'historical')
        final=self.merge(self.al,undo,rr,mb)
        s=d.info(self.ad,p)
        self.assertEqual(s['revision']['id'],final)
        finalproof={x['key'].split('::')[-1]:x for x in d.evidence(self.rv,p,final)['items']}
        self.assertEqual(finalproof['classifierBits']['state'],'reviewed')
        self.assertEqual(finalproof['classifierBits']['changes'],2)
        self.assertEqual(finalproof['widthPixels']['basis']['rev'],mb)
        vals=valmap(s)
        self.assertEqual((vals['classifierBits'],vals['widthPixels'],vals['paddedWidthPixels']),('8','4096','4104'))
        self.assertEqual(s['tags'][0]['rev'],root)
        self.assertEqual(len(d.compare(self.rv,p,root,final)['delta']['parameters']),2)
        self.assertTrue(d.events(self.rv,p)['intact'])
        raw=d.export(self.ad,p,root)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:self.assertEqual(z.read('project/'+CAM.name),self.raw[CAM.name])
        self.assertEqual(d.v.history(p).git('rev-parse','refs/heads/main').decode().strip(),s['revision']['git'])
    def test_conflict(self):
        self.new();d=self.d;p=self.pid;root=self.root
        A=d.fork(self.ad,p,root,'甲')['branch'];B=d.fork(self.ad,p,root,'乙')['branch']
        a,_=self.edit(self.ad,A,root,{'classifierBits':'9'})
        b,_=self.edit(self.ad,B,root,{'classifierBits':'10'})
        plan=d.submit(self.ad,d.prepare_merge(self.ad,p,A,a,root)['token'],'甲审查')
        with self.assertRaises(PermissionError):d.recheck(self.ad,p,plan['review'])
        h=d.decide(self.rv,p,plan['review'],'approve','复验',d.recheck(self.rv,p,plan['review'])['token'])['revision']
        choice=d.prepare_merge(self.ad,p,B,b,h)
        self.assertEqual(choice['conflicts'][0]['current'],'9')
        selected=d.prepare_merge(self.ad,p,B,b,h,{self.keys['classifierBits']:'incoming'})
        k=d.submit(self.ad,selected['token'],'处理冲突')
        d.decide(self.rv,p,k['review'],'reject','保留甲')
        self.assertEqual(valmap(d.info(self.ad,p))['classifierBits'],'9')
    def test_combination_only_in_draft(self):
        self.new();d=self.d;p=self.pid;root=self.root
        A=d.fork(self.ad,p,root,'组合验证甲')['branch'];B=d.fork(self.ad,p,root,'组合验证乙')['branch']
        a,_=self.edit(self.ad,A,root,{'classifierBits':'9'})
        b,_=self.edit(self.ad,B,root,{'widthPixels':'3824'})
        with self.assertRaises(PermissionError):d.preview(self.al,p,A,a,'combine',dict(branch=B,source=b))
        x=d.preview(self.ad,p,A,a,'combine',dict(branch=B,source=b))
        b2,_=self.edit(self.ad,B,b,{'widthPixels':'3832'})
        with self.assertRaises(ValueError):d.save(self.ad,x['token'],'来源版本发生变化')
        z=d.preview(self.ad,p,A,a,'combine',dict(branch=B,source=b2))
        c=d.save(self.ad,z['token'],'将乙带入甲')['revision']
        self.assertEqual(d.info(self.ad,p,A)['revision']['other'],b2)
        self.assertEqual(d.info(self.ad,p,B)['revision']['id'],b2)
        self.assertEqual(d.info(self.ad,p)['revision']['id'],root)
        final=d.preview(self.ad,p,A,c,'undo',dict(target=a,keys=[self.keys['classifierBits']]))
        d.save(self.ad,final['token'],'仅恢复甲')
        self.assertEqual(valmap(d.info(self.ad,p,A))['widthPixels'],'3832')
        self.assertEqual(valmap(d.info(self.ad,p,A))['classifierBits'],'8')
    def test_attachment_and_raw(self):
        self.new();p=self.pid;d=self.d
        A=d.fork(self.all,p,self.root,'补充资料')['branch']
        q=d.preview(self.all,p,A,self.root,'attach',dict(files={'原件/校验文档.txt':b'abc'}))
        h=d.save(self.all,q['token'],'新增依据')['revision']
        with self.assertRaises(ValueError):d.preview(self.all,p,A,h,'attach',dict(files={'../other':b'ab'}))
        text=d.source(self.all,p,h,CAM.name)
        plan=d.preview(self.all,p,A,h,'source',{'name':CAM.name,'sha':text['sha'],'text':text['text'].replace('= 3840;','= 3832;')})
        final=d.save(self.all,plan['token'],'原文编辑')['revision']
        self.assertEqual(valmap(d.info(self.ad,p,A))['widthPixels'],'3832')
        with zipfile.ZipFile(io.BytesIO(d.export(self.all,p,final))) as z:self.assertEqual(z.read('project/原件/校验文档.txt'),b'abc')
if __name__=='__main__':unittest.main(verbosity=2)
