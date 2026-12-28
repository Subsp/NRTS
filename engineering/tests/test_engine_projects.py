"""Opt-in, offline regression against explicitly selected existing model roots.

The files are read as bytes. Engine only receives snapshots. Paths, model
source and graph bytes are never written to fixtures or normal test output.
Set NRTS_OPENSYSML and any NRTS_TEST_* root below to include the associated
real project in unittest discovery.
"""
from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path
import tempfile
import unittest

from nrts.engineering.engine import Engine


def snapshot(root):
    return {p.relative_to(root).as_posix():p.read_bytes() for p in sorted(root.rglob('*'))
            if p.is_file() and p.suffix.lower() in ('.sysml','.kerml') and not p.is_symlink()}


def stamp(files):
    return {name:sha256(value).hexdigest() for name,value in files.items()}


@unittest.skipUnless(os.environ.get('NRTS_OPENSYSML'),'point NRTS_OPENSYSML at the tested executable')
class ExistingProjects(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.engine=Engine(Path(os.environ['NRTS_OPENSYSML']),Path(tmp.name))

    def review(self,files):
        r=self.engine.inspect(files)
        self.assertTrue(r['valid'] and r['indexed'])
        self.assertEqual(r['evidence']['errors'],0)
        self.assertEqual(r['evidence']['indexed_files'],len(files))
        self.assertTrue(r['objects'])
        return r

    @unittest.skipUnless(os.environ.get('NRTS_TEST_CAMERA_ROOT'),'optional camera fixture')
    def test_camera_scope(self):
        root=Path(os.environ['NRTS_TEST_CAMERA_ROOT'])
        original={name:(root/name).read_bytes() for name in ('Conditions.sysml','Review/D00.sysml')}
        start=stamp(original)
        r=self.review(original)
        self.assertEqual(len(r['parameters']),9)
        self.assertEqual(len(r['links']),716)
        self.assertEqual(r['evidence']['unresolved_links'],0)
        k='ReportedSimulation::AXU5EVB_P_Test::simulatedSensor::widthPixels'
        next_files=self.engine.edit(original,{k:'4096'},{k:'3840'})
        # Boolean assertions avoid copying private source text into failure messages.
        self.assertTrue(next_files['Review/D00.sysml']==original['Review/D00.sysml'])
        self.assertTrue(next_files['Conditions.sysml']==original['Conditions.sysml'].replace(b'= 3840;',b'= 4096;'))
        self.assertTrue(self.engine.graph(next_files).startswith(b'@prefix'))
        self.assertEqual(stamp({k:(root/k).read_bytes() for k in original}),start)

    @unittest.skipUnless(os.environ.get('NRTS_TEST_RAINLILY_ROOT'),'optional Rainlily fixture')
    def test_rainlily_models(self):
        root=Path(os.environ['NRTS_TEST_RAINLILY_ROOT'])
        projects=sorted(p for p in root.glob('Rainlily *') if p.is_dir() and not p.is_symlink())
        self.assertGreaterEqual(len(projects),3)
        for folder in projects:
            original=snapshot(folder)
            before=stamp(original)
            r=self.review(original)
            self.assertGreater(len(r['links']),0)
            if r['parameters']:
                target=next(x for x in r['parameters'] if x['editable'])
                self.assertTrue(self.engine.impacts(r,[target['key']]))
            self.assertTrue(stamp(snapshot(folder))==before)

    @unittest.skipUnless(os.environ.get('NRTS_TEST_APOLLO_ROOT'),'optional Airbus Apollo 11 fixture')
    def test_apollo_structural_effect(self):
        root=Path(os.environ['NRTS_TEST_APOLLO_ROOT'])
        fs=snapshot(root)
        self.assertEqual(len(fs),33)
        start=stamp(fs)
        r=self.review(fs)
        key='TechnicalComponentsPackage::LunarModuleDescentStage::powerLoad'
        dest='TechnicalComponentsPackage::ApolloLunarModule::powerLoad'
        self.assertTrue(any(x['key']==dest and x['basis']=='expression' and x['via']==key
                            for x in self.engine.impacts(r,[key])))
        changed=self.engine.edit(fs,{key:'1900'},{key:'1000'})
        self.assertEqual([k for k in fs if changed[k]!=fs[k]],['Technical/TechnicalComponentsPackage.sysml'])
        second=self.review(changed)
        self.assertEqual(next(x['value'] for x in second['parameters'] if x['key']==key),'1900')
        self.assertTrue(self.engine.graph(fs).startswith(b'@prefix'))
        self.assertTrue(stamp(snapshot(root))==start)


if __name__=='__main__':
    unittest.main()

