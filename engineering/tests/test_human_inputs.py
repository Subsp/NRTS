"""Manual design supplements enter the same immutable revision and review paths as the design."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json, os, secrets
from unittest import TestCase, skipUnless
from unittest.mock import patch

from nrts.engineering.agent.contract import Ledger
from nrts.engineering.agent.investigation import Project
from nrts.engineering.desk import Desk
from nrts.engineering import registers
from nrts.engineering.workflows import read_case
from test_register_study import fixture

RUNTIME=Path(os.environ.get('DESK_RUNTIME') or Path(__file__).resolve().parents[1]/'runtime')
SITE=Path(os.environ.get('NRTS_STUDIO_HOME',''))
TABLES=fixture(['C1,X-5,甲,Y,乙,电气,配接,'],['X-5,甲,供给电压,24,V'])
BUILT=registers.generate(TABLES)
INPUT=dict(connection='C1',known=BUILT['summary']['missing'][0]['key'],unit='V',value='12',basis='Engineering hypothesis')


class HumanDeclarations(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root=Path(tmp.name)
        env=patch.dict(os.environ,NRTS_STORAGE=str(root/'data'),SYSMLV2_CACHE_DIR=str(root/'cache'),
                       NRTS_LIB=str(RUNTIME/'nrts/library'),NRTS_SYSML=str(RUNTIME/'nrts/sysmlv2.exe'))
        env.start()
        cls.addClassCleanup(env.stop)
        d=cls.d=Desk(root/'desk',RUNTIME,flexo=False,validate_runtime=False)
        cls.addClassCleanup(d.close)
        pw=secrets.token_urlsafe(28)
        d.access.setup('Owner',pw)
        cls.a=d.access.lookup(d.access.login('Owner',pw))
        revpw=secrets.token_urlsafe(28)
        d.access.set_user(cls.a,'Reviewer','reviewer',['*'],['*'],revpw)
        cls.reviewer=d.access.lookup(d.access.login('Reviewer',revpw))

    def test_no_implicit_rating_or_unknown_endpoint(self):
        for invalid in [dict(value=''),dict(value='NaN'),dict(unit='mV'),dict(known='other'),
                        dict(connection='C2'),dict(basis=' '),dict(extra=True)]:
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                registers.supplement(BUILT['files'],dict(INPUT,**invalid))
        changed,_=registers.supplement(BUILT['files'],INPUT)
        self.assertTrue(all(changed[k]==v for k,v in TABLES.items()))
        with self.assertRaises(ValueError):registers.supplement(changed,INPUT)
        self.assertTrue(registers.recorded_inputs(changed)[0]['original'])
        del changed['RegisterInputs/input-01.json']
        with self.assertRaises(ValueError):registers.consistency(changed)

    def test_add_limit_block_fix_and_recheck(self):
        d,a=self.d,self.a
        y=d.create(a,'manual design input',BUILT['files'],shared=False,rules=BUILT['rules'])
        p,r=y['project'],y['revision']
        b=d.fork(a,p,r,'supplement')['branch']
        plan=d.preview(a,p,b,r,'register',dict(supplement=INPUT))
        self.assertFalse(plan['summary']['checkable'])
        self.assertEqual(plan['summary']['rules'][0]['status'],'fails')
        self.assertEqual(plan['summary']['register']['counts']['unmatched'],0)
        bad=d.save(a,plan['token'],'manual',plan['confirmSeal'])['revision']
        self.assertFalse(d.prepare_merge(a,p,b,bad,r)['summary']['checkable'])
        with self.assertRaises(ValueError):
            d.preview(a,p,b,bad,'attach',dict(files={'RegisterInputs/input-01.json':b'{}'}))
        cached=Ledger(Project(d,a,p,b,bad))
        reply=cached.call('schedules',{'section':'study'})
        self.assertTrue(reply['ok'],reply)
        self.assertEqual(reply['data']['manualInputs'][0]['connection'],'C1')
        self.assertNotIn(INPUT['basis'],json.dumps(reply))
        self.assertEqual(reply['data']['rows'][0]['status'],'fails')
        undo=d.preview(a,p,b,bad,'undo',dict(target=bad))
        self.assertEqual(undo['summary']['register']['counts']['unmatched'],1)
        fixed=d.preview(a,p,b,bad,'parameters',{'changes':{INPUT['known']:'12'}})
        self.assertTrue(fixed['summary']['checkable'])
        ok=d.save(a,fixed['token'],'feed revision',fixed['confirmSeal'])['revision']
        submit=d.prepare_merge(a,p,b,ok,r)
        self.assertTrue(submit['summary']['checkable'])
        req=d.submit(a,submit['token'],'recheck',submit['confirmSeal'],scope=(p,b,ok))['review']
        self.assertFalse(d.review(a,p,req)['canReview'])
        rep=d.recheck(self.reviewer,p,req)
        self.assertEqual(rep['summary']['register']['additions'][0]['basis'],INPUT['basis'])
        accepted=d.decide(self.reviewer,p,req,'approve','verified',rep['token'])['revision']
        after=d.info(a,p)['revision']
        self.assertEqual(after['id'],accepted)
        self.assertEqual(after['summary']['register']['checks'],1)
        self.assertEqual(d.v.raw(d.info(a,p,y['branch'],r)['revision']),BUILT['files'])

    @skipUnless((SITE/'examples/paired.json').is_file() and (SITE/'lab/manifest.json').is_file(),
                'requires the local board and original-file reader')
    def test_agent_terminal_has_no_unrestricted_source(self):
        d,a=self.d,self.a
        rec=d.create(a,'readable endpoints',read_case('paired'),shared=False)
        tool=Ledger(Project(d,a,rec['project'],rec['branch'],rec['revision']))
        self.assertIn('terminal',tool.actions)
        self.assertEqual(tool.call('terminal',dict(layout='unknown',ref='J29',pin='2'))['error'],'model.unknown_layout')
        x=tool.call('terminal',dict(layout='Board1',ref='J29',pin='2'))
        self.assertTrue(x['ok'],x)
        z=x['data']
        self.assertEqual((z['status'],z['net'],z['peers'][0]['placement']),('verified','B65_L22_P','multiple_occurrences'))
        self.assertNotIn('text',json.dumps(z))
        self.assertFalse(z['physicalSignoff'])

