"""Offline regression: dependency closure, CAS, invalid patch rollback, semantic coverage."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "智能体"))
from agent_runtime import write_json
from agent_workspace import Workspace, closure, remove_dependents
from agent_semantics import check_reviews


def expect_failure(func):
    try:
        func()
    except (ValueError, OSError):
        return
    raise AssertionError("expected rejection")


def run():
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        root = base / "project"
        root.mkdir()
        folder = base / "draft"
        folder.mkdir()
        rows = [{"kind": "object", "key": "a", "parent": "@module"},
                {"kind": "port", "key": "p", "owner": "a"},
                {"kind": "port", "key": "q", "owner": "@module"},
                {"kind": "edge", "key": "e1", "source": "p", "target": "q"},
                {"kind": "edge", "key": "e2", "source": "p", "target": "q"}]
        archive = folder / "待语义复核.json"
        write_json(folder / "来源清单.json", {"projectRoot": str(root)})
        write_json(archive, {"scope": "root", "agentBaseRevision": "base", "selectionRows": rows,
                             "agentSelectedKeys": ["a", "p", "q", "e1", "e2"]})
        def validate(root, scope, operation, archive=None, revision=None, keys=()):
            assert revision == "base"
            problems = {"e2": "conflict"} if {"e1", "e2"} <= set(keys) else {}
            return {"ok": True, "valid": not problems, "issues": problems, "revision": revision}
        assert closure(rows, {"e1"}) == {"a", "p", "q", "e1"}
        assert remove_dependents(rows, {"a", "p", "q", "e1"}, {"a"}) == {"q"}
        w = Workspace(archive, validator=validate)
        state = w.initialize({"e1", "e2"})
        assert set(state["selected"]) == {"a", "p", "q", "e1"}
        assert state["rejected"] == {"e2": "conflict"}
        before = w.path.read_bytes()
        assert w.patch(0, ["e2"], [])["applied"] is False
        assert w.path.read_bytes() == before
        result = w.patch(0, ["e2"], ["e1"])
        assert result["applied"] and result["revision"] == 1
        expect_failure(lambda: w.patch(0, [], []))
        expect_failure(lambda: w.patch(1, ["invalid"], []))
        expect_failure(lambda: w.patch(1, ["e1"], ["e2"], allowed={"e2"}))
        expect_failure(lambda: w.patch(1, ["e1"], ["e2"], improve=True))
        assert "e2" in w.current()["selected"]
        assert w.call("get_draft", {"offset": 0, "limit": 2})["candidates"]["nextOffset"] == 2
        assert w.call("get_candidate", {"key": "e2"})["selected"]
        expect_failure(lambda: w.call("get_draft", {"limit": 1000}))
        assert not list(root.iterdir())
        archive.write_text("{}", encoding="utf-8")
        expect_failure(w.current)

    original = {"owner": "o", "doc": "a.txt", "sha256": "hash", "read_id": "old",
                "start": 1, "end": 1, "text": "A connects to B", "needsVisualReview": False}
    row = {"key": "e", "kind": "edge", "evidence": [original]}
    def checker(item, reads, docs):
        return item
    fresh = {**original, "read_id": "new"}
    decision = {"key": "e", "reason": "direct statement", "verdict": "supported", "evidence": [fresh]}
    assert check_reviews([row], [decision], {}, {}, checker)[0]["verdict"] == "supported"
    assert check_reviews([row], [{**decision, "evidence": [original]}], {}, {}, checker)[0]["verdict"] == "uncertain"
    assert check_reviews([row], [decision, decision], {}, {}, checker) == []
    assert check_reviews([{**row, "evidence": [{**original, "needsVisualReview": True}]}], [decision], {}, {}, checker) == []
    print("agent workspace / semantic regression passed")


if __name__ == "__main__":
    run()
