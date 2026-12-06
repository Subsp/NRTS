"""Offline regression for the task boundary and competing-claim selection."""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "智能体"))
from agent_runtime import ToolGate, fingerprint, invoke, make_contract, write_json
from agent_review import assess, conflict_groups, suggested_keys


def run():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        manifest = folder / "来源清单.json"
        write_json(manifest, {"scope": "root", "documents": [{"id": "D1"}]})
        task = make_contract(folder, "prompt", {"properties": {"conflictReviews": {}}}, "mock")
        assert task["taskType"] == "resolve_conflicts"
        assert task["permissions"]["projectWrite"] is False
        task["budget"]["maxToolCalls"] = 2
        write_json(folder / "agent-task.json", task)
        gate = ToolGate(folder, manifest)
        class Reader:
            def call(self, name, args):
                return [{"type": "text", "text": '{"read_id":"r1"}'}]
        assert gate.call(Reader(), "read_text", {"doc": "D1"})
        for args in ({"doc": "D2"}, {"doc": "D1"}):
            try:
                gate.call(Reader(), "read_text", args)
            except ValueError:
                pass
            else:
                raise AssertionError("unauthorized or over-budget call accepted")
        events = [json.loads(x) for x in (folder / "agent-tool-events.jsonl").read_text(encoding="utf-8").splitlines()]
        assert [e["ok"] for e in events if e["event"] == "tool_finished"] == [True, False, False]
        manifest.write_text("{}", encoding="utf-8")
        try:
            ToolGate(folder, manifest)
        except ValueError:
            pass
        else:
            raise AssertionError("changed source manifest accepted")

        parameters = folder / "parameter-audit"
        parameters.mkdir()
        prompt = "第一行\n第二行\r\n"
        with patch("agent_runtime.subprocess.Popen", side_effect=OSError("offline subprocess unavailable")):
            try:
                invoke("offline", parameters, prompt, {"properties": {"rows": {}, "missing": {}}}, literature=False)
            except OSError:
                pass
            else:
                raise AssertionError("expected subprocess startup failure")
        persisted = (parameters / "prompt.txt").read_bytes()
        task = json.loads((parameters / "agent-task.json").read_bytes())
        assert persisted == prompt.encode("utf-8")
        assert task["input"]["promptSha256"] == fingerprint(persisted)

    rows = [{"kind": "edge", "key": "a", "conflictGroup": "g"},
            {"kind": "edge", "key": "b", "conflictGroup": "g"},
            {"kind": "port", "key": "p"}]
    groups = conflict_groups(rows)
    def proof(item, reads, docs):
        if item["read_id"] not in reads:
            raise ValueError("unread source")
        return {"text": "actual excerpt", "needsVisualReview": False}
    raw = [{"group": "g", "alternatives": [
        {"key": "a", "verdict": "supported", "reason": "direct", "evidence": [{"read_id": "r"}]},
        {"key": "b", "verdict": "refuted", "reason": "explicit exclusion", "evidence": [{"read_id": "r"}]}]}]
    result = assess(groups, raw, {"r": {}}, {}, proof)
    assert suggested_keys(rows, result) == {"a", "p"}
    assert len(rows) == 3
    assert suggested_keys(rows, assess(groups, raw, {}, {}, proof)) == {"p"}
    raw[0]["alternatives"][1]["verdict"] = "uncertain"
    assert suggested_keys(rows, assess(groups, raw, {"r": {}}, {}, proof)) == {"p"}
    assert suggested_keys(rows, assess(groups, raw + raw, {"r": {}}, {}, proof)) == {"p"}
    print("agent runtime / conflict regression passed")


if __name__ == "__main__":
    run()
