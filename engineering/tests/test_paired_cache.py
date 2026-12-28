"""Isolate the export-cache policy with small thresholds and instrumented upstream calls.

End-to-end graph exports are checked separately against the real OpenSysML runtime.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
import time
import unittest
from unittest.mock import patch
import zlib

from nrts.engineering import engine
from nrts.engineering.engine_io import documents


PREFIX = b"@prefix sysml: <s>.\n@prefix elmt: <e>.\n"
FILES = {"unit.sysml": b"package Unit {}"}


class GraphRetention(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TemporaryDirectory())
        self.exe = Path(self.tmp)/"sysml.exe"
        self.exe.write_bytes(b"test executable identity")
        self.engine = engine.Engine(self.exe, Path(self.tmp)/"model")
        self.payload = PREFIX + b"# graph data\n"*180
        self.exports = 0
        self.delay = 0
        self.valid = True
        self.enterContext(patch.multiple(engine, _GRAPH_ENTRY_LIMIT=160, _GRAPH_MAX_INPUT=4096,
                                         _GRAPH_BUDGET=320, staged=self.stage))

    @contextmanager
    def stage(self, exe, scratch, docs):
        yield self

    def version(self):
        return {"build": "test instrumentation"}

    def validate(self):
        return self.valid, [], [], {}

    def convert(self, kind):
        self.assertEqual(kind, "ttl")
        self.exports += 1
        if self.delay:
            time.sleep(self.delay)
        return self

    def read_bytes(self):
        return self.payload

    def test_small_graph_path_does_not_call_codec(self):
        self.payload = PREFIX.ljust(160, b" ")
        with patch.object(engine.zlib, "compress", side_effect=AssertionError), \
                patch.object(engine.zlib, "decompressobj", side_effect=AssertionError):
            self.assertIs(self.engine.graph(FILES), self.payload)
            self.assertIs(self.engine.graph(FILES), self.payload)
        self.assertEqual(self.exports, 1)

    def test_large_graph_source_binding_and_fresh_recheck(self):
        raw = self.engine.graph(FILES)
        key = documents(FILES)[1]
        packed = self.engine._graphs[key]
        self.assertIsInstance(packed, engine._PackedGraph)
        self.assertLess(len(packed), len(raw))
        self.assertEqual(packed.checksum, sha256(raw).digest())
        self.assertEqual(self.engine.graph(FILES), raw)
        self.assertEqual(self.exports, 1)
        self.engine.graph({"new.sysml":FILES["unit.sysml"]})
        self.engine.graph({"unit.sysml":FILES["unit.sysml"] + b"\n"})
        self.assertEqual(self.exports, 3)
        another = engine.Engine(self.exe, Path(self.tmp)/"independent")
        self.assertEqual(another.graph(FILES), raw)
        self.assertEqual(self.exports, 4)
        self.exe.write_bytes(b"changed executable")
        self.assertEqual(self.engine.graph(FILES), raw)
        self.assertEqual(self.exports, 5)
        self.assertEqual(list(self.engine._graphs), [key])

    def test_invalid_compressed_data_is_never_returned(self):
        original = self.engine.graph(FILES)
        key = documents(FILES)[1]
        packed = self.engine._graphs[key]
        altered = original[:-1] + b"?"
        invalid = [
            replace(packed,source="another input"), replace(packed,checksum=b"unknown"),
            replace(packed,size=packed.size-1), replace(packed,size=packed.size+1),
            replace(packed,size=10**8), replace(packed,payload=b"bad stream"),
            replace(packed,payload=packed.payload[:-1]), replace(packed,payload=packed.payload+b"tail"),
            replace(packed,payload=zlib.compress(altered)),
            replace(packed,payload=zlib.compress(b"F"*60000)),
        ]
        for i, entry in enumerate(invalid, 2):
            with self.subTest(i=i):
                self.engine._graphs[key] = entry
                self.assertEqual(self.engine.graph(FILES), original)
                self.assertEqual(self.exports, i)
        self.engine._graphs[key] = invalid[0]
        self.valid = False
        with self.assertRaisesRegex(ValueError, "未通过"):
            self.engine.graph(FILES)
        self.assertNotIn(key, self.engine._graphs)

    def test_large_and_incompressible_exports_still_return_without_retention(self):
        for data in (PREFIX.ljust(4097,b"S"), PREFIX + bytes(range(256))*3):
            self.payload = data
            self.assertIs(self.engine.graph(FILES), data)
            self.assertEqual(len(self.engine._graphs), 0)
        self.payload = PREFIX + b"Z"*800
        with patch.object(engine.zlib, "compress", side_effect=zlib.error("test")):
            self.assertIs(self.engine.graph(FILES), self.payload)
            self.assertEqual(len(self.engine._graphs), 0)
        self.assertEqual(self.exports, 3)

    def test_eviction_uses_retained_size_and_last_access(self):
        models = [{f"a{i}.sysml": f"package A{i} {{}}".encode()} for i in range(6)]
        self.payload = PREFIX.ljust(110,b" ")
        for i in (0,1,0,2):
            self.engine.graph(models[i])
        self.assertEqual(list(self.engine._graphs),[documents(models[i])[1] for i in (0,2)])
        self.payload = PREFIX + b" "*2400
        self.engine.graph(models[3])
        self.assertEqual(len(self.engine._graphs),3)
        self.assertLessEqual(sum(map(len,self.engine._graphs.values())),320)
        self.payload = PREFIX
        self.engine._graphs.clear()
        for m in models:
            self.engine.graph(m)
        self.assertEqual(len(self.engine._graphs),5)
        self.assertNotIn(documents(models[0])[1], self.engine._graphs)

    def test_single_export_for_concurrent_lookups(self):
        self.delay = .02
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(self.engine.graph,[FILES]*12))
        self.assertEqual(results,[self.payload]*12)
        self.assertEqual(self.exports,1)

    def test_parallel_codecs_are_bounded_across_engines(self):
        real = zlib.compress
        started = Barrier(6, timeout=20)
        lock = Lock()
        active = peak = 0
        def observe(*args):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak,active)
            try:
                time.sleep(.01)
                return real(*args)
            finally:
                with lock:
                    active -= 1
        def retain(i):
            started.wait()
            return engine._cache_entry(str(i), self.payload)
        with patch.object(engine.zlib, "compress", side_effect=observe), ThreadPoolExecutor(max_workers=6) as pool:
            entries=list(pool.map(retain,range(6)))
        self.assertGreaterEqual(peak,1)
        self.assertLessEqual(peak,2)
        self.assertTrue(all(entry.restore(str(i)) == self.payload for i,entry in enumerate(entries)))
