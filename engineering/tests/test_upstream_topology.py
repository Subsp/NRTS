"""Run the official language service and native sync on the same draft."""
import os, secrets, tempfile, unittest
from pathlib import Path
from nrts.engineering.desk import Desk

MODEL=b'''package Payload {
    port def Pixel;
    part sourcePart { port tx : Pixel; }
    part recorder { port rx : Pixel; }
    connection primary connect sourcePart.tx to recorder.rx;
}
package Housing {
    part panel;
}
'''.replace(b'\n',b'\r\n')

class StableTopology(unittest.TestCase):
    def test_rename_preserves_minted_ids_and_connections(self):
        runtime=(Path(os.environ['NRTS_OPENSYSML']).resolve().parent if os.getenv('NRTS_OPENSYSML')
                 else Path(os.getenv('NRTS_RUNTIME',Path(__file__).resolve().parents[1]/'runtime')))
        if not (runtime/'sysml-lsp.exe').is_file():
            self.skipTest('Set NRTS_RUNTIME to the engineering 1.1.0 runtime')
        tmp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        d=Desk(Path(tmp.name),runtime,flexo=False)
        self.addCleanup(d.close)
        pw=secrets.token_urlsafe(25)
        d.access.setup('engineer',pw)
        a=d.access.lookup(d.access.login('engineer',pw))
        name='topic/structure.sysml'
        root=d.create(a,'Stable topology',{name:MODEL},shared=False)
        p=root['project'];r=root['revision']
        b=d.fork(a,p,r,'Identity')['branch']
        trial=d.preview(a,p,b,r,'identity',dict(name=name))
        self.assertGreater(trial['identity']['annotated'],0)
        base=d.save(a,trial['token'],'Mint identifiers',trial['confirmSeal'])['revision']
        doc=d.panel.present(a,p,base,{})
        nodes={x['fqn']:x['id'] for x in doc['graph']['nodes']}
        source=d.source(a,p,base,name)['text']
        op=dict(kind='rename',id=nodes['Payload::recorder'],name='frameBuffer')
        preview=d.preview(a,p,b,base,'diagram',dict(stamp=doc['stamp'],operations=[op]))
        change=preview['upstream']['final']
        self.assertGreater(change['update'],0)
        self.assertEqual(change['create']+change['delete']+change['conflict'],0)
        after=d.save(a,preview['token'],'Rename part')['revision']
        text=d.source(a,p,after,name)['text']
        self.assertNotIn('recorder',text)
        self.assertIn('frameBuffer.rx',text)
        ids=lambda doc:sorted(x.split('id = ')[1] for x in doc.splitlines() if 'id = ' in x)
        self.assertTrue(ids(source))
        self.assertEqual(ids(source),ids(text))
        self.assertIn('Payload::frameBuffer',[x['fqn'] for x in d.panel.present(a,p,after,{})['graph']['nodes']])
