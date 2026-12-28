"""Offline OpenSysML adapter checks. Point NRTS_OPENSYSML at the 0.14.1 sysml binary."""
from __future__ import annotations

import codecs
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import tempfile
import unittest

from nrts.engineering.engine import Engine
from nrts.engineering.engine_io import documents


def runtime():
    root=Path(__file__).resolve().parents[2]
    candidates=(os.environ.get('NRTS_OPENSYSML'),os.environ.get('SYSML_EXE'),
                Path(__file__).resolve().parents[1]/'runtime'/'sysml.exe',
                root/'opensysml'/'bin'/'sysml.exe',root/'bin'/'sysml.exe')
    for raw in candidates:
        if raw and Path(raw).is_file():
            return Path(raw)
    return None


BINARY=runtime()
SAMPLE={
    'base/A.sysml':b'package Hardware { part def Device { attribute n : ScalarValues::Integer = 5; port inlet; } }\n',
    'B.sysml':b'package Assembly { part main : Hardware::Device; attribute doubled : ScalarValues::Integer = main.n * 2; }\n',
}
N='Hardware::Device::n'


class InputTests(unittest.TestCase):
    def test_rejects_unsafe_or_duplicate_paths_and_binary(self):
        for case in ({}, {'../out.sysml':b''}, {'a/../other.sysml':b''}, {'/root.sysml':b''},
                     {'D:/drive.sysml':b''}, {'bad.sysml:copy':b''},{'A.sysml':b'','a.sysml':b''},
                     {'COM1.sysml':b''},{'p.sysml':b'','p.sysml/x.sysml':b''},
                     {'bad.sysml':b'\0bad'},{'a.sysml':'text'},{'a.txt':b''}):
            with self.subTest(names=list(case)):
                with self.assertRaises(ValueError):
                    documents(case)

    def test_missing_executable_is_not_a_parser_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                Engine(Path(d)/'missing.exe',Path(d)).inspect(SAMPLE)


@unittest.skipUnless(BINARY,'OpenSysML 0.14.1 is required for these real engine tests')
class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.scratch=Path(self.temp.name)
        self.engine=Engine(BINARY,self.scratch)

    def tearDown(self):
        self.assertFalse(list(self.scratch.iterdir()),'model scratch not removed')

    def test_real_validation_cross_file_dependencies_and_graph(self):
        index=self.engine.inspect(SAMPLE)
        self.assertTrue(index['valid'] and index['indexed'])
        self.assertEqual(index['evidence']['version'],'0.14.1')
        self.assertEqual(index['evidence']['validation_exit'],0)
        self.assertEqual(index['evidence']['indexed_files'],2)
        self.assertEqual(len(index['evidence']['api_sha256']),64)
        self.assertEqual(set(index['packages']),{'Assembly','Hardware'})
        self.assertEqual(index['parameters'][0]['file'],'base/A.sysml')
        self.assertEqual(index['parameters'][0]['key'],N)
        self.assertEqual(index['parameters'][0]['value'],'5')
        self.assertEqual(index['parameters'][0]['type'],'ScalarValues::Integer')
        hits={x['key']:x for x in self.engine.impacts(index,[N])}
        self.assertEqual(hits['Assembly::doubled']['basis'],'expression')
        self.assertEqual(hits[N]['status'],'selected')
        self.assertEqual(hits['Assembly::main']['basis'],'typed_owner')
        self.assertEqual(hits['Hardware']['status'],'context')
        self.assertFalse(any(x['key']=='Assembly::doubled' for x in index['parameters']))
        output=self.engine.graph(SAMPLE)
        self.assertIn(b'sysx:sourceDocument',output)
        self.assertIn(b'base/A.sysml',output)
        self.assertIn(b'B.sysml',output)
        self.assertIn(b'@prefix sysml:',output)
        self.assertNotIn(str(self.scratch).encode(),output)
        self.assertEqual(self.engine.edit(SAMPLE,{N:'6'},{N:'5'})['B.sysml'],SAMPLE['B.sysml'])

    def test_byte_exact_unicode_inline_commented_and_multiple_edits(self):
        source=("package '工况' {\r\n"
                "  // value = 30; attribute x : Integer = 30;\r\n"
                "  part '采集' { attribute '位数' : ScalarValues::Integer = 30; attribute q : ScalarValues::Real = -1.25e-3; }\r\n"
                "  attribute energy : ISQ::EnergyValue = 30 [SI::J]; // retained 30\r\n"
                "  attribute text : ScalarValues::String = \"30\";\r\n"
                "}\r\n")
        for codec,bom in [('utf-8',codecs.BOM_UTF8),('utf-16-le',codecs.BOM_UTF16_LE)]:
            with self.subTest(codec=codec):
                fs={'层/示范.sysml':bom+source.encode(codec)}
                index=self.engine.inspect(fs)
                self.assertTrue(index['valid'],index['diagnostics'])
                by_name={p['name']:p for p in index['parameters']}
                self.assertEqual(set(by_name),{'位数','q','energy'})
                self.assertEqual(by_name['energy']['unit'],'SI::J')
                self.assertEqual(by_name['q']['value'],'-1.25e-3')
                desired={by_name[k]['key']:v for k,v in [('位数','12'),('q','0.5'),('energy','42')]}
                out=self.engine.edit(fs,desired)
                final=source.replace('Integer = 30; attribute q','Integer = 12; attribute q').replace(
                    '-1.25e-3','0.5').replace('30 [SI::J]','42 [SI::J]')
                self.assertEqual(out['层/示范.sysml'],bom+final.encode(codec))
                self.assertEqual(fs['层/示范.sysml'],bom+source.encode(codec))

    def test_only_exact_qualified_literal_and_valid_precondition(self):
        files={'scope.sysml':b'''package Scope {
          part left { attribute n : ScalarValues::Integer = 5; }
          part right { attribute n : ScalarValues::Integer = 8; }
          attribute sumN : ScalarValues::Integer = left.n + right.n;
        }'''}
        left='Scope::left::n'
        right='Scope::right::n'
        index=self.engine.inspect(files)
        self.assertEqual({p['key'] for p in index['parameters']},{left,right})
        for changes,expected in [({},None),({'n':'7'},None),({left:'7'},{left:'6'}),
                                 ({left:'7',right:'21'},{left:'5'}),({'Scope::sumN':'9'},None),
                                 ({left:'2;'},None),({left:'nan'},None),({left:'8 [SI::W]'},None),
                                 ({left:'4.5'},None),({left:'1+1'},None),({left:'9\n'},None),
                                 ({left:'8','bad':'1'},None),({left:1},None)]:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    self.engine.edit(files,changes,expected)
        out=self.engine.edit(files,{left:'15'},{left:'5'})
        self.assertEqual(out['scope.sysml'],files['scope.sysml'].replace(b'= 5;',b'= 15;'))
        impacts={r['key'] for r in self.engine.impacts(index,[left])}
        self.assertIn('Scope::sumN',impacts)
        self.assertNotIn(right,impacts)
        with self.assertRaises(ValueError):
            self.engine.impacts(index,['n'])

    def test_real_diagnostics_are_distinct_from_exchange_result(self):
        bad={'invalid.sysml':b'package X { part bad : UnknownType; }'}
        r=self.engine.inspect(bad)
        self.assertFalse(r['valid'])
        self.assertFalse(r['indexed'])
        self.assertGreater(r['evidence']['errors'],0)
        self.assertTrue(any(d['file']=='invalid.sysml' and d['line']==1 for d in r['diagnostic_records']))
        self.assertNotIn(str(self.scratch),str(r))
        with self.assertRaises(ValueError):
            self.engine.edit(bad,{'X::bad':'0'})
        with self.assertRaises(ValueError):
            self.engine.graph(bad)

    def test_named_connection_resolves_both_engine_endpoints(self):
        files={'net.sysml':b'''package Board {
          port def Bus;
          part tx { port p : Bus; attribute bits : ScalarValues::Integer = 10; }
          part rx { port p : Bus; }
          connection data connect tx.p to rx.p;
        }'''}
        r=self.engine.inspect(files)
        self.assertTrue(r['indexed'],r['diagnostics'])
        link,=r['links']
        self.assertEqual((link['source'],link['target']),('Board::tx::p','Board::rx::p'))
        self.assertFalse(link['directed'])
        selected=self.engine.impacts(r,['Board::tx::bits'])
        hint=next(x for x in selected if x['key']=='Board::data')
        self.assertEqual((hint['basis'],hint['status']),('owner_connection','candidate'))

    def test_cache_cannot_be_poisoned_by_consumer_or_same_named_revision(self):
        ref=self.engine.inspect(SAMPLE)
        ref['parameters'].clear()
        ref['evidence']['version']='fake'
        with ThreadPoolExecutor(3) as pool:
            snapshots=list(pool.map(self.engine.inspect,[SAMPLE]*3))
        for s in snapshots:
            self.assertEqual(s['parameters'][0]['value'],'5')
            self.assertEqual(s['evidence']['version'],'0.14.1')
        result=self.engine.edit(SAMPLE,{N:'11'},{N:'5'})
        newer=self.engine.inspect(result)
        self.assertNotEqual(newer['digest'],ref['digest'])
        self.assertEqual(newer['parameters'][0]['value'],'11')
        with self.assertRaises(ValueError):
            self.engine.edit(result,{N:'12'},{N:'5'})

    def test_kernel_file_and_sysml_default_comment_quantity(self):
        files={'cfg/plant.kerml':b'package Kernel { feature spins : ScalarValues::Integer = 6; }',
               'demo.sysml':"""package P {
 attribute t : ScalarValues::Integer default 15;
 attribute q : ScalarValues::Integer = //* default 15 */ 12;
 attribute z : ScalarValues::Integer = // 原设
 12; // x
 attribute a : ScalarValues::Real = -.5;
}""".encode('utf8')}
        idx=self.engine.inspect(files)
        self.assertTrue(idx['valid'] and idx['indexed'])
        self.assertEqual(len(idx['parameters']),5)
        edited=self.engine.edit(files,{'P::t':'43','Kernel::spins':'4','P::q':'9','P::a':'.25','P::z':'18'})
        expected=(files['demo.sysml'].replace(b'default 15;',b'default 43;')
                  .replace(b'*/ 12;',b'*/ 9;').replace(b'\n 12; // x',b'\n 18; // x').replace(b'-.5;',b'.25;'))
        self.assertEqual(edited['demo.sysml'],expected)
        self.assertEqual(edited['cfg/plant.kerml'],files['cfg/plant.kerml'].replace(b'= 6;',b'= 4;'))
        self.assertIn(b'cfg/plant.kerml',self.engine.graph(edited))

    def test_duplicate_in_one_scope_and_missing_reference_never_edit(self):
        files={'conflict.sysml':b'package P { attribute n : ScalarValues::Integer = 1; attribute n : ScalarValues::Integer = 2; }'}
        r=self.engine.inspect(files)
        self.assertFalse(r['valid'])
        self.assertTrue(any(x['code']=='name-conflict' for x in r['diagnostic_records']))
        with self.assertRaises(ValueError):
            self.engine.edit(files,{'P::n':'30'})


if __name__=='__main__':
    unittest.main()

