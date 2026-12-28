"""Integration checks for the signed OpenSysML renderer, project gates and the private board viewer."""
import hashlib,http.client,json,os,secrets,tempfile,threading,unittest
from pathlib import Path
from nrts.engineering.desk import Desk
from nrts.engineering.host import Host
from nrts.engineering.vault import revision,branch
from nrts.engineering.electronics import VIEW,VIEW_SHA,SCOPE
from nrts.engineering.__main__ import current_url,window_hint

BASE=Path(__file__).resolve().parents[1]
MODEL='''package Payload {
    port def Pixel;
    part sourcePart { port tx : Pixel; }
    part recorder { port rx : Pixel; }
    connection primary connect sourcePart.tx to recorder.rx;
}
package Housing {
    part panel;
}
'''.replace('\n','\r\n').encode()
def random_key():return secrets.token_urlsafe(26)

class DiagramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.d=d=Desk(Path(cls.temp.name),BASE/'runtime',flexo=False)
        pw=random_key();d.access.setup('Lead',pw)
        cls.sid=d.access.login('Lead',pw);cls.a=d.access.lookup(cls.sid)
        job=d.create(cls.a,'图形验证',{'topic/structure.sysml':MODEL},shared=False)
        cls.p=job['project'];cls.r=job['revision'];cls.main=job['branch']
        for usr,role,projects,areas in [('design','engineer',[cls.p],['Payload']),('read','reader',[cls.p],[]),('eLab','reader',[SCOPE],[])]:
            pw=random_key()
            d.access.set_user(cls.a,usr,role,projects,areas,pw,create_only=True)
            session=d.access.login(usr,pw)
            setattr(cls,usr,d.access.lookup(session))
            setattr(cls,usr+'_sid',session)
        cls.doc=d.panel.present(cls.a,cls.p,cls.r,{})
        cls.token=cls.doc['stamp']
        cls.ids={t.get('fqn'):t['id'] for t in cls.doc['graph']['nodes']}
        cls.s=Host(d)
        cls.th=threading.Thread(target=cls.s.serve_forever,daemon=True);cls.th.start()
    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown();cls.s.server_close();cls.th.join(4)
        cls.d.close();cls.temp.cleanup()
    def op(self,actor,branch_id,ops,r=None,token=None):
        return self.d.preview(actor,self.p,branch_id,r or self.r,'diagram',{'stamp':token or self.token,'operations':ops})
    def new_branch(self):
        return self.d.fork(self.a,self.p,self.r,'方案'+secrets.token_hex(4))['branch']
    def get(self,path,cookie=''):
        h={'Cookie':self.s.cookie+'='+cookie} if cookie else {}
        c=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=30)
        try:
            c.request('GET',path,headers=h)
            resp=c.getresponse()
            return resp.status,resp.read(),dict(resp.getheaders())
        finally:c.close()
    def test_signed_renderer(self):
        g=self.doc['graph']
        self.assertIn('#tree',self.doc['views']['pseudoViews'])
        self.assertEqual(len(g['edges']),1)
        self.assertEqual(g['edges'][0]['from'],self.ids['Payload::sourcePart::tx'])
        self.assertEqual(g['edges'][0]['to'],self.ids['Payload::recorder::rx'])
        self.assertNotIn('file://',json.dumps(self.doc))
        self.assertIn('topic/structure.sysml',json.dumps(self.doc))
        self.assertTrue(self.d.panel.present(self.a,self.p,self.r,{'view':'#table'})['graph']['rows'])
        with self.assertRaises(ValueError):self.d.panel.present(self.a,self.p,self.r,{'file':'../not-a-model.sysml'})
        with self.assertRaises(ValueError):self.d.panel.present(self.a,self.p,self.r,{'depth':75})
    def test_master_and_scope(self):
        own=[dict(kind='addMember',ownerId=self.ids['Payload::sourcePart'],memberKind='port',name='monitor',type='Pixel')]
        other=[dict(kind='addMember',owner='Housing',memberKind='part',name='spacer')]
        b=self.new_branch()
        with self.assertRaises(ValueError):self.op(self.a,self.main,own)
        with self.assertRaises(PermissionError):self.op(self.read,b,own)
        with self.assertRaises(PermissionError):self.op(self.design,b,other)
        with self.assertRaises(PermissionError):self.op(self.design,b,[dict(kind='rename',id=self.ids['Payload::sourcePart'],name='changed')])
        with self.assertRaises(PermissionError):self.d.panel.present(self.eLab,self.p,self.r,{})
        answer=self.op(self.design,b,own)
        self.assertTrue(answer['summary']['checkable'])
        self.assertTrue(any('monitor' in line and line.startswith('+') for line in answer['delta']['lines']))
        with self.d.v.db() as db:self.assertEqual(branch(db,self.p,b)['head'],self.r)
    def test_bounded_topology_tool(self):
        with self.d.v.db() as db:idx=self.d.v.index(revision(db,self.p,self.r))
        key='Payload::sourcePart'
        answer=self.d.panel.neighborhood(self.a,self.p,self.r,idx,key)
        self.assertEqual(answer['total'],1)
        self.assertEqual(answer['connections'][0]['target'],'Payload::recorder::rx')
        with self.assertRaises(PermissionError):self.d.panel.neighborhood(self.read,self.p,self.r,idx,key)
        self.assertNotIn('stamp',answer)
    def test_preview_commit_reopen(self):
        request=[dict(kind='rename',id=self.ids['Payload::recorder'],name='frameBuffer')]
        b=self.new_branch()
        a=self.op(self.a,b,request)
        b2=self.op(self.a,b,request)
        # OpenSysML may express a rename as deletion + creation. Require the actual
        # signed preview and exercise the refusal without its explicit consent.
        if a['upstream']['confirmDeletes'] or a['upstream']['confirmConflicts']:
            rejected=self.op(self.a,b,request)
            with self.assertRaisesRegex(ValueError,'明确确认'):
                self.d.save(self.a,rejected['token'],'未确认时不得改名')
        p=self.d.save(self.a,a['token'],'重命名并校验引用',a['confirmSeal'])
        self.assertNotEqual(p['revision'],self.r)
        with self.assertRaises(ValueError):self.op(self.a,b,request,r=p['revision'])
        with self.assertRaises(ValueError):self.d.save(self.a,b2['token'],'不允许使用旧预览')
        with self.d.v.db() as db:
            self.assertEqual(branch(db,self.p,self.main)['head'],self.r)
            raw=self.d.v.raw(revision(db,self.p,p['revision']))['topic/structure.sysml']
            self.assertIn(b'frameBuffer.rx',raw)
            self.assertNotIn(b'recorder',raw)
            self.assertNotIn(b'\n',raw.replace(b'\r\n',b''))
        fresh=self.d.panel.present(self.a,self.p,p['revision'],{})
        self.assertIn('Payload::frameBuffer',[n['fqn'] for n in fresh['graph']['nodes']])
    def test_independent_layout(self):
        nid=self.ids['Payload::recorder']
        self.assertEqual(self.d.panel.present(self.read,self.p,self.r,{})['placement']['nodes'],{})
        opts={'seq':0,'stamp':self.token,'nodes':[{'id':nid,'layout':dict(x=201.31,y=88,width=155,height=82)}],'edges':[{'index':0,'route':[dict(x=150,y=43)]}]}
        self.d.panel.arrange(self.read,self.p,self.r,opts)
        state=self.d.panel.present(self.read,self.p,self.r,{})['placement']
        self.assertEqual(state['nodes'][nid]['x'],201.31)
        self.assertEqual(state['edges']['0'][0]['y'],43)
        self.assertEqual(self.d.panel.present(self.a,self.p,self.r,{})['placement']['nodes'],{})
        with self.assertRaises(ValueError):self.d.panel.arrange(self.read,self.p,self.r,opts)
        with self.assertRaises(ValueError):self.d.panel.arrange(self.read,self.p,self.r,dict(opts,seq=1,nodes=[dict(id=nid,layout=dict(x=float('nan'),y=0))]))
        self.d.panel.arrange(self.read,self.p,self.r,dict(stamp=self.token,reset=True,seq=1))
        with self.d.v.db() as db:self.assertEqual(self.d.v.raw(revision(db,self.p,self.r))['topic/structure.sysml'],MODEL)
    def test_unsafe_edit_rejected(self):
        b=self.new_branch()
        for val in [dict(kind='setLayout',id=self.ids['Payload::sourcePart'],layout=dict(x=5,y=1)),
                    dict(kind='rename',id=self.ids['Payload::sourcePart'],name='bad; name'),
                    dict(kind='delete',id='not-available'),dict(kind='addMember',owner='outside',memberKind='port',name='fake')]:
            with self.assertRaises(ValueError):self.op(self.a,b,[val])
    def test_reader_boundary(self):
        self.assertEqual(self.get('/electronics/view')[0],401)
        self.assertEqual(self.get('/electronics/view',self.read_sid)[0],403)
        self.assertEqual(self.get('/electronics/../suite/models/UnifiedRules.sysml',self.sid)[0],404)
        self.assertEqual(self.get('/SHA256SUMS.json',self.sid)[0],404)
        with self.assertRaises(PermissionError):self.s.gate.electronics.read(self.read,'测试报告.md')
        with self.assertRaises(PermissionError):self.d.panel.related(self.eLab,self.p,self.r,dict(stamp=self.token,id=self.ids['Payload::recorder']))
        for path in ['/panel.html','/official-view.js','/libavoid.wasm']:
            code,raw,h=self.get(path);self.assertEqual(code,200)
            if path=='/panel.html':
                self.assertEqual(h['X-Frame-Options'],'SAMEORIGIN')
                self.assertIn("frame-ancestors 'self'",h['Content-Security-Policy'])
            if path.endswith('.wasm'):self.assertEqual(h['Content-Type'],'application/wasm')
    def test_reuse_active_library(self):
        folder=Path(self.temp.name)
        with window_hint(self.s,folder):
            self.assertEqual(current_url(folder,'board'),self.s.url('board'))
            self.assertEqual(current_url(folder,'electronics'),self.s.url('electronics'))
            self.assertNotIn(self.sid,(folder/'.engineering-window.json').read_text('utf8'))
        self.assertIsNone(current_url(folder,'projects'))
    def test_paired_camera_routing(self):
        if not all(os.getenv(k) for k in ('NRTS_TEST_BOARD','NRTS_TEST_D00')):self.skipTest('paired model not present')
        ep=Path(os.environ['NRTS_TEST_BOARD']);model=Path(os.environ['NRTS_TEST_D00'])
        if not (self.s.gate.electronics.root/VIEW).is_file():self.skipTest('No private archive')
        z=self.d.create(self.a,'相机拓扑配对',{ep.name:ep.read_bytes(),model.name:model.read_bytes()},shared=False)
        p=z['project'];r=z['revision'];m=self.s.gate.electronics
        board=self.d.inspect_board(self.a,p,r)
        doc=self.d.panel.open(self.a,p,r,{})
        self.assertTrue(doc['bound'])
        self.assertEqual(len(doc['graph']['nodes']),1939)
        self.assertEqual(len(doc['graph']['edges']),714)
        self.assertEqual({s['trace']['line'] for s in doc['graph']['edges']},{t['line'] for t in board['traces']})
        original=m.info(self.a,p,r)['binding']
        self.assertEqual((original['number'],original['status']),(1,'exact'))
        b=self.d.fork(self.a,p,r,'独立实验')['branch']
        with self.assertRaises(ValueError):
            self.d.preview(self.a,p,b,r,'diagram',dict(stamp=doc['stamp'],operations=[dict(kind='delete',id='n1')]))
        trial=self.d.preview(self.a,p,b,r,'board',dict(operation=board['options'][0]['operation']))
        r2=self.d.save(self.a,trial['token'],'端点交换，需复检')['revision']
        self.assertFalse(trial['summary']['checkable'])
        after=m.info(self.a,p,r2)['binding']
        self.assertEqual(after['status'],'ancestor')
        self.assertNotEqual(after['sha'],original['sha'])
        self.assertEqual(after['archiveSha'],original['sha'])
        self.assertEqual(m.info(self.a,p,r)['binding']['status'],'exact')
        with self.assertRaises(PermissionError):m.info(self.eLab,p,r2)
    def test_private_package(self):
        e=self.s.gate.electronics
        if not (e.root/VIEW).is_file():self.skipTest('The private board viewer is installed separately')
        self.assertEqual(e.info(self.eLab)['digest'],VIEW_SHA)
        code,raw,h=self.get('/electronics/view',self.eLab_sid)
        self.assertEqual(code,200)
        self.assertIn(b'nrtsRules',raw)
        self.assertIn('sandbox allow-scripts',h['Content-Security-Policy'])
        self.assertNotIn('allow-downloads',h['Content-Security-Policy'])
        self.assertIn('allow-downloads',self.get('/electronics/view',self.sid)[2]['Content-Security-Policy'])
        self.assertNotIn('allow-same-origin',h['Content-Security-Policy'])
        self.assertIn("connect-src 'none'",h['Content-Security-Policy'])
        self.assertIn('UnifiedRules',e.read(self.eLab,'suite/models/UnifiedRules.sysml')['text'])
        for name in ['../private','src/browser_test.py','suite/models/../../replay.py','testdata']:
            with self.assertRaises(ValueError):e.read(self.eLab,name)
        old=e.root
        try:
            e.root=Path(self.temp.name)/'incomplete';e.root.mkdir()
            (e.root/VIEW).write_text('other version','utf8')
            self.assertEqual(self.get('/electronics/view',self.eLab_sid)[0],404)
        finally:e.root=old

