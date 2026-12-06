"""Verify the first durable hypothesis batch through Core and released queries."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from durable_issue_regression import compile_fixture
from knowledge_core_regression import KnowledgeClient, ROOT, Session, failed, fixture, official, read, save
from native_facts_regression import modern


def run(work):
    work.mkdir(parents=True, exist_ok=False)
    project, text, _ = fixture(work)
    native = project / "fixture.epro2"
    native.write_bytes(modern())
    metadata = read(project / "对象.json")
    metadata["documentIds"][native.name] = "doc-native"
    save(project / "对象.json", metadata)
    baseline = official(project)
    runner = compile_fixture(work, entry_point="HypothesisIdentityRegression", defines=("NRTS_STORE_FAULT_TEST",))
    journal = work / "core-results.json"
    completed = subprocess.run([runner, project, journal], cwd=work, capture_output=True, timeout=180)
    if completed.returncode:
        raise AssertionError(completed.stderr.decode("utf-8", "replace") or completed.stdout.decode("utf-8", "replace"))
    result = read(journal)
    checked = (8, 10, 35, 36, 43, 45, 47, 50)
    assert result["cases"] == {f"B3-{index:02}": "PASS" for index in checked}
    assert result["stagedUnpublishedBodyCount"] == 1
    assert official(project) == baseline | {"design.txt": sha256(text.read_bytes()).hexdigest()}

    exe = ROOT / "NRTS.exe"
    released = exe.read_bytes()
    assert b"HypothesisIdentityRegression" not in released
    assert "HypothesisIdentityRegression".encode("utf-16-le") not in released
    assert b"KnowledgeStoreFaultFixture" not in released
    with KnowledgeClient(project, work/"public-audit", exe) as client:
        session = Session(client)
        issue = session.read("issue.get", {"id": result["publicIssueId"]})
        view = session.read("hypothesis.get", {"id": result["publicHypothesisId"], "scope": "fixture"})
        assert view["head"] == result["initialRevision"]
        assert view["lifecycle"] == "proposed" and view["issueOccurrenceValidity"] == "historical"
        assert "verdict" not in view
        args = {"issueId": issue["issueId"], "issueOccurrenceFingerprint": issue["occurrenceFingerprint"],
                "expectedIssueSequence": issue["issueSequence"], "hypothesisKind": "identity_mapping", "hypothesisKindVersion": 1,
                "proposition": view["hypothesis"]["proposition"], "changeReason": "Public caller has no direct authorization."}
        failed("hypothesis.unauthorized", lambda: session.write("hypothesis.propose", args))
        with_list = {"id": issue["issueId"], "scope": "fixture", "issueOccurrenceFingerprint": issue["occurrenceFingerprint"]}
        page = session.read("hypothesis.list", with_list | {"limit": 1})
        assert page["total"] >= 2 and page["nextOffset"] == 1 and len(page["items"]) == 1
        failed("hypothesis.scope_required", lambda: session.read("hypothesis.list", {"id": issue["issueId"]}))
        failed("reference.cross_project", lambda: session.read("hypothesis.list", with_list | {"scope": "a"}))
    result["releaseBoundary"] = "PASS"
    save(work / "results.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    run(parser.parse_args().work.resolve())
