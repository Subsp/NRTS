"""Run B3-1 against the production Core and the released file-command boundary."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from knowledge_core_regression import KnowledgeClient, ROOT, Session, failed, fixture, official, read, save
from native_facts_regression import modern
from issue_tracker import create, mark
from legacy_issue_adapter import LegacyIssueAdapter


def compile_fixture(work, entry_point="DurableIssueRegression", defines=()):
    csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    binary = work / ("IssueTests.exe" if entry_point == "DurableIssueRegression" else entry_point + ".exe")
    refs = ("System.Windows.Forms", "System.Drawing", "System.Web.Extensions", "Microsoft.CSharp",
            "System.IO.Compression", "System.Runtime.Serialization")
    sources = sorted((ROOT / "源码").glob("*.cs"), key=lambda path: path.name)
    definition_flags = ["/define:" + ",".join(defines)] if defines else []
    if "NRTS_STORE_FAULT_TEST" in defines:
        sources.append(ROOT/"验证/KnowledgeStoreFaultFixture.cs")
    if "NRTS_COORDINATION_PROBE" in defines:
        sources.append(ROOT/"验证/CoordinationProbe.cs")
    subprocess.run([csc, "/nologo", "/nowarn:0649", "/codepage:65001", "/target:exe", "/platform:x64",
                    "/main:LayerDesk." + entry_point, "/out:" + str(binary), *definition_flags,
                    *("/reference:" + name + ".dll" for name in refs), *sources, ROOT/"验证"/(entry_point + ".cs")],
                   check=True, timeout=120)
    packaged = work / "智能体"
    packaged.mkdir()
    shutil.copyfile(ROOT/"智能体/knowledge-contract.json", packaged/"knowledge-contract.json")
    shutil.copytree(ROOT/"建模规范", work/"建模规范")
    return binary


def run(work):
    work.mkdir(parents=True, exist_ok=False)
    project, source, _ = fixture(work)
    native = project/"fixture.epro2"
    native.write_bytes(modern())
    metadata = read(project/"对象.json")
    metadata["documentIds"][native.name] = "doc-native"
    save(project/"对象.json", metadata)
    baseline = official(project)
    archive = work/"legacy-archive.json"
    diag = create("fixture", "electronics", "identity.ambiguous", {"objectIds":["a","b"]}, "Historic synthetic ambiguity.")
    mark(diag, "verify", "Historic run marked its own diagnostic verified.")
    save(archive, {"issues":[diag]})
    adapter = LegacyIssueAdapter(archive)
    original = archive.read_bytes()
    assert adapter.get(diag["id"]) == diag
    payload = work/"import.json"
    save(payload, adapter.import_arguments(diag["id"], scope={"projectScope":"fixture"},
         subject_refs=[{"kind":"project_object","id":"a"}], reason="Import without migrating status."))
    another = work/"legacy-repacked.json"
    another.write_text(json.dumps({"issues":[diag]},ensure_ascii=False,indent=2),encoding="utf-8")
    assert another.read_bytes()!=original
    save(work/"repacked.json",LegacyIssueAdapter(another).import_arguments(diag["id"],scope={"projectScope":"fixture"},
         subject_refs=[{"kind":"project_object","id":"a"}],reason="Observe the same diagnostic in a different archive."))

    binary = compile_fixture(work)
    raw = work/"core-results.json"
    completed = subprocess.run([binary, project, payload, raw], cwd=work, capture_output=True, timeout=180)
    if completed.returncode:
        raise AssertionError(completed.stderr.decode("utf-8","replace") or completed.stdout.decode("utf-8","replace"))
    result = read(raw)
    assert result["cases"] == {f"B3-{i:02}":"PASS" for i in range(1,8)}
    assert archive.read_bytes() == original and adapter.archive_sha256 == sha256(original).hexdigest()
    assert official(project) == (baseline | {"design.txt":sha256(source.read_bytes()).hexdigest()})

    real = ROOT/"NRTS.exe"
    raw_binary = real.read_bytes()
    assert b"DurableIssueRegression" not in raw_binary and "DurableIssueRegression".encode("utf-16-le") not in raw_binary
    with KnowledgeClient(project, work/"public-audit", real) as client:
        session = Session(client)
        issue = session.read("issue.get", {"id":result["publicIssueId"]})
        assert issue["status"] == "open" and issue["issueSequence"] == 4
        listed = session.read("issue.list", {"scope":"fixture","issueType":"identity_ambiguity","status":"open","limit":1})
        assert listed["total"]==1 and listed["items"][0]["issueId"]==issue["issueId"]
        args={"issueId":issue["issueId"],"scope":"fixture","fromStatus":"open","toStatus":"triaged",
              "expectedIssueSequence":issue["issueSequence"],"reason":"Public process has no Core authority."}
        failed("issue.unauthorized",lambda:session.write("issue.request_transition",args))
        failed("issue.unauthorized",lambda:session.write("issue.legacy.import",read(payload)))
        fake={"issueId":issue["issueId"],"from":"open","to":"triaged","reason":"Try the old mutation entry."}
        failed("issue.sequence_required",lambda:session.write("issue.transition",fake))
    result["releaseBoundary"]="PASS"
    result["legacyArchiveSha256"]=adapter.archive_sha256
    result["modelCalls"]=0
    save(work/"results.json",result)
    print(json.dumps(result))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,required=True)
    run(parser.parse_args().work.resolve())
