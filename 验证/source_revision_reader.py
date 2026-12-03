"""Offline contract checks for the current-revision catalog and the real reader."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "智能体"))
import generate
from reader import Reader


class SourceRevisionReaderTests(unittest.TestCase):
    def fixture(self, root):
        old = root / "source.txt"
        old.write_text("old revision\n", encoding="utf-8")
        data = b"current revision\n"
        digest = hashlib.sha256(data).hexdigest()
        archived = root / ".nrts-history" / "sources" / (digest + ".txt")
        archived.parent.mkdir(parents=True)
        archived.write_bytes(data)
        return {"id": "T1", "owner": "root", "file": "source.txt", "documentId": "doc-one",
                "documentRevisionId": "a" * 32, "digest": digest, "path": str(archived), "readable": True}, old

    def test_current_path_keeps_original_name_and_ignores_old_visible_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            doc, old = self.fixture(root)
            old.write_text("independent external edit\n", encoding="utf-8")
            self.assertEqual(generate.pinned_source_digest(doc), doc["digest"])
            event = json.loads(Reader({"documents": [doc]}, root).call("read_text", {"doc": "T1", "start": 1})[0]["text"])
            self.assertEqual(event["text"], "current revision")
            self.assertEqual(event["sha256"], doc["digest"])

    def test_exported_revision_hash_cannot_be_silently_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            doc, _ = self.fixture(Path(directory))
            Path(doc["path"]).write_text("tampered revision\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                generate.pinned_source_digest(doc)

    def test_reader_checks_the_bytes_it_actually_opens(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            doc, _ = self.fixture(root)
            generate.pinned_source_digest(doc)
            reader = Reader({"documents": [doc]}, root)
            Path(doc["path"]).write_text("changed after catalog verification\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                reader.call("read_text", {"doc": "T1", "start": 1})
            self.assertNotIn("T1", reader.cache)
            self.assertFalse((root / "阅读记录.jsonl").exists())

    def test_revision_catalog_requires_a_pinned_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            doc, _ = self.fixture(root)
            del doc["digest"]
            with self.assertRaises(ValueError):
                generate.pinned_source_digest(doc)
            with self.assertRaises(ValueError):
                Reader({"documents": [doc]}, root).call("inspect_document", {"doc": "T1"})


if __name__ == "__main__":
    unittest.main()
