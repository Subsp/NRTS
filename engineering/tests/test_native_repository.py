"""Isolated loopback Flexo acceptance. No configured projects or credentials are used."""
import os,secrets,time,tempfile,unittest
from pathlib import Path
from nrts.engineering.desk import Desk
from nrts.engineering.upstream import sync_elements

@unittest.skipUnless(os.getenv('NRTS_CHECK_NATIVE_LIVE')=='1','set NRTS_CHECK_NATIVE_LIVE=1 for loopback Flexo')
class NativeRepository(unittest.TestCase):
    def test_real_branch_readback(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
            root=Path(scratch)
            runtime=(Path(os.environ['NRTS_OPENSYSML']).resolve().parent if os.getenv('NRTS_OPENSYSML')
                     else Path(os.getenv('NRTS_RUNTIME',Path(__file__).resolve().parents[1]/'runtime')))
            d=Desk(root,runtime)
            try:
                pw=secrets.token_urlsafe(28)
                d.access.setup('owner',pw)
                a=d.access.lookup(d.access.login('owner',pw))
                raw={'camera.sysml':b'package Camera { private import ScalarValues::*; part processor { attribute bits : Integer = 8; } }\n'}
                p=d.create(a,'Native integration',raw)
                pid=p['project']
                def wait():
                    start=time.monotonic()
                    while time.monotonic()-start<350:
                        state=d.sync_state(a,pid)
                        for j in state['jobs']:
                            if j['state']=='failed':self.fail(j['message'])
                        if d.stack.issue:self.fail(d.stack.issue)
                        if all(j['state']=='verified' for j in state['jobs']):
                            return state['jobs'][0]['receipt']
                        time.sleep(.4)
                    self.fail(str(state['repo']))
                first=wait()
                self.assertTrue(first['native']['verified'])
                self.assertGreater(first['native']['counts']['create'],0)
                self.assertEqual(d.sync.readback(pid,p['revision'],retrieve=True),raw)
                b=d.fork(a,pid,p['revision'],'Sensor')
                pt=d.preview(a,pid,b['branch'],p['revision'],'parameters',
                             {'changes':{'Camera::processor::bits':'10'}})
                r=d.save(a,pt['token'],'10 bits')
                second=wait()
                self.assertEqual(second['native']['previous'],first['native']['head'])
                self.assertNotEqual(second['native']['branch'],first['native']['branch'])
                self.assertGreater(second['native']['counts']['update'],0)
                self.assertIn(b'10;',d.sync.readback(pid,r['revision'],retrieve=True)['camera.sysml'])
                self.assertEqual(d.sync.readback(pid,p['revision'],retrieve=True),raw)
                self.assertTrue(d.sync.readback(pid,r['revision'])['parameters'])
                # A different approved deletion cannot authorize a new one in the live store.
                native=second['native']
                branch=native['branch']
                head=lambda:d.sync._head(pid,branch)
                reduced=d.sync.engine.graph({'camera.sysml':b'package Camera { part processor; }\n'})
                with self.assertRaisesRegex(ValueError,'未经此版本确认'):
                    sync_elements(d.sync.engine,d.stack,pid,branch,native['head'],reduced,head,
                                  approved=['some-other-element'])
                self.assertEqual(head(),native['head'])
                # Persistent state on same branch, generated ids, and explicitly approved deletes.
                minted=d.preview(a,pid,b['branch'],r['revision'],'identity',dict(name='camera.sysml'))
                saved=d.save(a,minted['token'],'stable identities',minted['confirmSeal'])
                third=wait()
                self.assertEqual(third['native']['previous'],second['native']['head'])
                self.assertGreater(third['native']['counts']['delete'],0)
                self.assertIn(b'IdentityMetadata::ElementId',d.sync.readback(pid,saved['revision'],retrieve=True)['camera.sysml'])
                self.assertEqual(d.sync.readback(pid,p['revision'],retrieve=True),raw)
                print('Verified',first['native']['counts'],second['native']['counts'],second['archive'])
            finally:
                d.close()
