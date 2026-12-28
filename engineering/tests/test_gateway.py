"""Real HTTP server, project ledger and stdio MCP client. No network beyond loopback.
A scripted provider is used only to exercise the distinct opt-in dialogue boundary.
"""
import asyncio,contextlib,hashlib,http.client,json,os,secrets,sys,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
from nrts.engineering.desk import Desk
from nrts.engineering.host import Host,Gateway,recover_bundle
from nrts.engineering.agent.contract import Answer
from nrts.engineering import conversation
from nrts.engineering.vault import branch,rows
from nrts.kernel import Problem
BASE=Path(__file__).resolve().parents[1]
TEST={'input.sysml':b'package Control { private import ScalarValues::*; part logic { attribute rate : Integer = 12; } }\n'}
FIELD='Control::logic::rate'

def password():return secrets.token_urlsafe(30)
class Public(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.d=d=Desk(Path(cls.tmp.name),BASE/'runtime',flexo=False)
        cls.pw=pw=password()
        d.access.setup('Admin',pw)
        cls.session=d.access.login('Admin',pw)
        cls.actor=d.access.lookup(cls.session)
        source=d.create(cls.actor,'工具隔离验证',TEST,shared=False)
        cls.p=source['project'];cls.base=source['revision']
        cls.s=s=Host(d)
        cls.t=threading.Thread(target=s.serve_forever,daemon=True);cls.t.start()
    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown();cls.s.server_close();cls.t.join(3);cls.d.close();cls.tmp.cleanup()
    def setUp(self):
        self.b=self.d.fork(self.actor,self.p,self.base,secrets.token_hex(6))['branch']
        self.x=dict(p=self.p,b=self.b,r=self.base)
    def request(self,op,*,origin=True,cookie=True,**params):
        s=self.s
        conn=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=75)
        try:
            h={'Content-Type':'application/json','X-NRTS':'engineering'}
            if cookie:h['Cookie']=s.cookie+'='+self.session
            if origin:h['Origin']=s.origin
            conn.request('POST','/api',json.dumps(dict(op=op,**params)),h)
            resp=conn.getresponse()
            return resp.status,json.loads(resp.read())
        finally:conn.close()
    def grant(self):
        code,x=self.request('grant',**self.x)
        self.assertEqual(code,200)
        return x['grant']
    def test_boundary(self):
        self.assertEqual(self.request('info',origin=False,**self.x)[0],403)
        self.assertEqual(self.request('list',cookie=False)[0],401)
        self.assertEqual(self.request('ask',**self.x,model=conversation.MODEL,consent=False,question='查值')[0],422)
        self.assertEqual(self.request('ask',**self.x,model='unselected-model',consent=True,question='查值')[0],422)
        self.assertEqual(self.request('source',**self.x,name='../other.sysml')[0],422)
        self.assertEqual(self.request('source',**self.x,name='input.sysml')[0],200)
        self.assertEqual(recover_bundle(self.d.export(self.actor,self.p,self.base)),TEST)
    def test_forced_revoke(self):
        d=self.d
        tok=self.grant()
        self.assertEqual(self.s.gate.tool(tok,dict(tool='parameters'))[0]['value'],'12')
        self.request('revoke')
        with self.assertRaises(PermissionError):self.s.gate.tool(tok,dict(tool='parameters'))
        tok=self.grant()
        x=d.preview(self.actor,self.p,self.b,self.base,'parameters',{'changes':{FIELD:'15'}})
        d.save(self.actor,x['token'],'test change')
        with self.assertRaises(ValueError):self.s.gate.tool(tok,dict(tool='parameters'))
        with self.assertRaises(ValueError):self.s.gate.grant(self.actor,self.session,self.p,self.b,self.base)
    def test_scope(self):
        d=self.d;ac=d.access;pw=password()
        ac.set_user(self.actor,'scoped','engineer',[self.p],['Other'],pw)
        sid=ac.login('scoped',pw);a=ac.lookup(sid)
        tok=self.s.gate.grant(a,sid,self.p,self.b,self.base)['grant']
        with self.assertRaises(PermissionError):self.s.gate.tool(tok,dict(tool='preview',changes={FIELD:'18'}))
        ac.set_user(self.actor,'scoped','reader',[self.p],[])
        with self.assertRaises(PermissionError):self.s.gate.tool(tok,dict(tool='overview'))
        ac.set_user(self.actor,'scoped','reader',[],[])
        a=ac.lookup(ac.login('scoped',pw))
        with self.assertRaises(PermissionError):d.evidence(a,self.p,self.base)
        with self.assertRaises(PermissionError):d.trace(a,self.p,self.base,FIELD)
        self.assertEqual(d.list_projects(a),[])
    def test_agent_contract(self):
        def simulated(ledger,question,history,model,root,stats,cancel):
            self.assertEqual(set(ledger.actions),{'overview','parameters','impact','locate','preview','topology','board','checks','preview_many'})
            self.assertFalse(ledger.call('save',{})['ok'])
            self.assertEqual(ledger.call('parameters',{'query':'rate'})['data']['rows'][0]['key'],FIELD)
            self.assertTrue(ledger.call('overview',{})['ok'])
            self.assertTrue(ledger.call('impact',{'key':FIELD})['ok'])
            self.assertTrue(ledger.call('locate',{'query':'logic'})['ok'])
            self.assertTrue(ledger.call('preview',dict(key=FIELD,value='17'))['preview'])
            self.assertEqual(ledger.call('topology',{'key':'Control::logic'})['data']['total'],0)
            return Answer(type='preview',message='仅预演',evidence=[2,6],display=6)
        before=len(self.d.plans)
        with patch.object(conversation,'invoke',side_effect=simulated):
            status,r=self.request('ask',**self.x,model=self.s.gate.turns.model,consent=True,question='预演')
        self.assertEqual(status,200)
        self.assertTrue(r['ok'])
        self.assertEqual(r['proposal'],{FIELD:'17'})
        self.assertFalse('token' in json.dumps(r))
        self.assertEqual(before,len(self.d.plans))
        self.assertEqual(self.d.info(self.actor,self.p,self.b)['branch']['head'],self.base)
        with patch.object(conversation,'invoke',return_value=Answer(type='finding',message='虚构引用',evidence=[5],display=0)):
            status,r=self.request('ask',**self.x,model=self.s.gate.turns.model,consent=True,question='查询')
        self.assertEqual(status,200)
        self.assertFalse(r['ok'])
    def test_mcp(self):
        from mcp import ClientSession,StdioServerParameters
        from mcp.client.stdio import stdio_client
        token=self.grant()
        env=dict(os.environ,PYTHONPATH=str(BASE/'v2'),NRTS_DESK_PORT=str(self.s.server_port),NRTS_DESK_GRANT=token,PYTHONDONTWRITEBYTECODE='1')
        async def run():
            params=StdioServerParameters(command=sys.executable,args=['-B','-m','nrts.engineering.assistant'],env=env)
            async with stdio_client(params) as (read,write):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    names={x.name for x in (await session.list_tools()).tools}
                    self.assertEqual(names,{'overview','parameters','impact','locate','preview','topology'})
                    for name,args in [('overview',{}),('locate',{'query':'logic'}),('parameters',{}),
                                      ('impact',{'key':FIELD}),('topology',{'key':'Control::logic'}),('preview',{'changes':{FIELD:'17'}})]:
                        response=await session.call_tool(name,args)
                        self.assertFalse(response.isError)
                        if name=='preview':
                            info=response.structuredContent
                            self.assertIsInstance(info,dict)
                            self.assertNotIn('token',info)
                            self.assertNotIn('lines',info['delta'])
                            self.assertEqual(info['delta']['parameters'][0]['after'],'17')
                    self.request('revoke')
                    self.assertTrue((await session.call_tool('overview',{})).isError)
        asyncio.run(run())
        self.assertEqual(self.d.info(self.actor,self.p,self.b)['branch']['head'],self.base)
        self.assertTrue(self.d.events(self.actor,self.p)['intact'])
if __name__=='__main__':unittest.main()

