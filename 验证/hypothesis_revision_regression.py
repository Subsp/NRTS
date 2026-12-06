"""Verify durable revision append across the production Core and release query boundary."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess

from durable_issue_regression import compile_fixture
from knowledge_core_regression import KnowledgeClient, ROOT, Session, failed, fixture, official, read, save


def preserved_bytes(project):
    store = project/".nrts"/"knowledge"/"v1"
    records = sorted((store/"records").rglob("*.json"))
    events = sorted((store/"events").glob("*.json"))
    schemas = sorted((store/"schemas").glob("*.json"))
    assert records and events and schemas
    return {path.relative_to(project): sha256(path.read_bytes()).hexdigest() for path in records + events + schemas}


def identity(domain, *values):
    canonical = json.dumps(["NRTS.Knowledge", 2, domain, list(values)], ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).hexdigest()


def verify_revision_fingerprint(revision):
    excluded = {"hypothesisRevisionId", "createdAt", "createdBy", "contentFingerprint"}
    domain = {3:1, 4:2, 5:3}[revision["schemaVersion"]]
    if domain == 1:
        excluded.update({"schemaVersion", "hypothesisId", "revisionNumber", "previousRevisionId"})
    content = {key: value for key, value in revision.items() if key not in excluded}
    assert identity(f"HypothesisRevisionContent/{domain}", content) == revision["contentFingerprint"]
    recomputed = identity(f"HypothesisRevision/{domain}", "fixture", revision["hypothesisId"], revision["revisionNumber"],
                          revision["previousRevisionId"], revision["contentFingerprint"])
    assert recomputed == revision["hypothesisRevisionId"]


def run(work, legacy_project):
    work.mkdir(parents=True, exist_ok=False)
    project, _, _ = fixture(work)
    baseline = official(project)
    runner = compile_fixture(work, entry_point="HypothesisRevisionRegression", defines=("NRTS_STORE_FAULT_TEST",))
    output = work/"core-results.json"
    command = [runner, project, output]
    if legacy_project is not None:
        legacy_project = legacy_project.resolve(strict=True)
        old_files = preserved_bytes(legacy_project)
        official_old = official(legacy_project)
        copied = work/"old"
        shutil.copytree(legacy_project, copied)
        assert old_files == preserved_bytes(copied) and old_files == preserved_bytes(legacy_project)
        command.append(copied)
    proc = subprocess.run(command, cwd=work, capture_output=True, timeout=180)
    if proc.returncode:
        raise AssertionError(proc.stderr.decode("utf-8","replace") or proc.stdout.decode("utf-8","replace"))
    result = read(output)
    assert result["cases"] == {f"B3-{i:02}":"PASS" for i in (9,57,58,59,60,75,77,79,80)}
    assert result["stagedUnpublishedRevisionCount"] == 1 and result["modelCalls"] == 0
    assert official(project) == baseline
    if legacy_project is not None:
        files_after = preserved_bytes(copied)
        assert all(files_after.get(name) == digest for name,digest in old_files.items())
        assert preserved_bytes(legacy_project) == old_files and official(copied) == official_old
        assert result["previousReleaseFixture"]["legacySchemaVersion"] == 3
        assert result["previousReleaseFixture"]["appendedSchemaVersion"] == 5
        result["preservedPreviousReleaseFiles"] = len(old_files)

    exe = ROOT/"NRTS.exe"
    module = exe.read_bytes()
    assert b"KnowledgeStoreFaultFixture" not in module and b"HypothesisRevisionRegression" not in module
    assert "KnowledgeStoreFaultFixture".encode("utf-16-le") not in module
    with KnowledgeClient(project, work/"public-audit", exe) as client:
        session = Session(client)
        hypothesis = session.read("hypothesis.get", {"id":result["hypothesisId"],"scope":"fixture"})
        head = hypothesis["head"]
        assert head == result["finalRevision"] and hypothesis["hypothesisSequence"] == 1
        assert hypothesis["lifecycle"] == "proposed" and "verdict" not in hypothesis
        verify_revision_fingerprint(head)
        occurrence = hypothesis["hypothesis"]["issueOccurrenceFingerprint"]
        before = session.read("hypothesis.revision.get", {"id":result["initialRevisionId"],"scope":"fixture",
                                                           "issueOccurrenceFingerprint":occurrence})
        assert before["schemaVersion"] == 3 and "issueId" not in before
        verify_revision_fingerprint(before)
        after = session.read("hypothesis.revision.get", {"id":head["hypothesisRevisionId"],"scope":"fixture"})
        assert after == head
        page = session.read("hypothesis.revisions.list", {"id":result["hypothesisId"],"scope":"fixture","limit":1})
        assert page["items"] == [before] and page["nextOffset"] == 1
        failed("reference.cross_project",lambda:session.read("hypothesis.revision.get", {"id":head["hypothesisRevisionId"],"scope":"b"}))
        args = {"hypothesisId":result["hypothesisId"],"scope":"fixture","issueId":head["issueId"],"issueOccurrenceFingerprint":occurrence,
                "propositionFingerprint":head["propositionFingerprint"],"scopeFingerprint":head["scopeFingerprint"],
                "expectedHeadRevisionId":head["hypothesisRevisionId"],"expectedHypothesisSequence":1,
                "changeReason":"Public attempt.","rationale":"No authorized principal."}
        failed("hypothesis.unauthorized",lambda:session.write("hypothesis.revise",args))
    result["releaseBoundary"] = "PASS"
    result["independentFingerprint"] = "PASS"
    save(work/"results.json",result)
    print(json.dumps(result))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,required=True)
    parser.add_argument("--legacy-project",type=Path)
    args=parser.parse_args()
    run(args.work.resolve(),args.legacy_project)
