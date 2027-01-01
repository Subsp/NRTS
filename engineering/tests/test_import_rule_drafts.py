"""Old bundles, explicit opt-in and independent re-evaluation on import."""
import base64
import io
import json
import unittest
import zipfile

from nrts.engineering.host import inspect_files, recover_bundle
from nrts.engineering.model import evaluate
from nrts.engineering.vault import manifest


class SourceIndex:
    def inspect_input(self, actor, files):
        assert files == {"Model.sysml": b"package A {}"}
        return {"parameters": [
            {"key": key, "name": key, "editable": True, "unit": "W", "value": value}
            for key, value in (("supply", "24"), ("load", "20"), ("margin", "5"))
        ]}


def bundle(summary=None, raw=b"package A {}"):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        meta = {"files": manifest({"Model.sysml": b"package A {}"})}
        if summary is not None:
            meta["summary"] = summary
        archive.writestr("nrts-manifest.json", json.dumps(meta))
        archive.writestr("project/Model.sysml", raw)
    return stream.getvalue()


def item(raw, name="copy.zip"):
    return {"name": name, "data": base64.b64encode(raw).decode("ascii")}


class RuleImport(unittest.TestCase):
    def test_old_and_raw_inputs(self):
        self.assertEqual(recover_bundle(bundle()), {"Model.sysml": b"package A {}"})
        data = inspect_files(SourceIndex(), {}, [item(bundle())])
        self.assertEqual(data["ruleDraft"], [])
        plain = inspect_files(SourceIndex(), {}, [item(b"package A {}", "Model.sysml")])
        self.assertNotIn("ruleDraft", plain)

    def test_ignore_claimed_result_and_recheck(self):
        saved = {"label": "Margin", "key": "supply", "op": ">=", "other": "margin",
                 "shift": "1", "terms": [{"sign": "-", "key": "load", "value": "0"}],
                 "status": "holds", "left": "125", "right": "0", "unit": "mW"}
        data = inspect_files(SourceIndex(), {}, [item(bundle({"rules": [saved]}))])
        rule, = data["ruleDraft"]
        self.assertTrue({"status", "left", "right"}.isdisjoint(rule))
        self.assertEqual(rule["unit"], "W")
        self.assertEqual(rule["terms"], [{"key": "load", "sign": "-"}])
        result, = evaluate(data["ruleDraft"], data)
        self.assertEqual(result["status"], "fails")
        self.assertEqual(result["left"], "4")
        self.assertEqual(result["right"], "6")

    def test_invalid_draft_retains_files_only(self):
        valid = {"key": "supply", "op": ">", "value": "0"}
        for invalid in ({"key": "other"}, {"key": []}, {"op": []}, {"other": "supply"},
                        {"label": False}, {"other": []}, {"value": 12}, {"shift": {}},
                        {"terms": [{"sign": "-", "key": "supply"}]}):
            with self.subTest(invalid=invalid):
                rules = [valid, {**valid, **invalid}]
                data = inspect_files(SourceIndex(), {}, [item(bundle({"rules": rules}))])
                self.assertEqual(data["ruleDraft"], [])
                self.assertIn("ruleNotice", data)
                self.assertEqual(len(data["parameters"]), 3)

    def test_mismatched_snapshot_stops_before_drafts(self):
        with self.assertRaises(ValueError):
            inspect_files(SourceIndex(), {}, [item(bundle({"rules": []}, b"different"))])
