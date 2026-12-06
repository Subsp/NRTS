"""Exercise the review store using a test-only compiled backend and released public commands."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from knowledge_core_regression import KnowledgeClient, ROOT, Session, failed, fixture, official, read, save


def compile_runner(work):
    cc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    code = ROOT / "源码"
    exe = work / "ReviewTests.exe"
    inputs = sorted(code.glob("*.cs"), key=lambda p: p.name)
    refs = ("System.Windows.Forms", "System.Drawing", "System.Web.Extensions", "Microsoft.CSharp",
            "System.IO.Compression", "System.Runtime.Serialization")
    command = [cc, "/nologo", "/nowarn:0649", "/codepage:65001", "/target:exe", "/platform:x64",
               "/main:LayerDesk.TrustedReviewRegression", "/out:" + str(exe)]
    command.extend("/reference:" + reference + ".dll" for reference in refs)
    subprocess.run([*command, *inputs, ROOT / "验证/TrustedReviewRegression.cs"], check=True, timeout=180)
    packaged = work / "智能体"
    packaged.mkdir()
    for name in ("knowledge-contract.json", "review-profiles.json"):
        shutil.copyfile(ROOT / "智能体" / name, packaged / name)
    shutil.copytree(ROOT / "建模规范", work / "建模规范")
    return exe


def adapter_test():
    from review_runtime import execute
    prompt = "Synthetic provider plumbing only"
    context = {"statement": {}, "scope": {}, "sources": [
        {"content": "fixture", "contentHash": sha256(b"fixture").hexdigest()},
    ]}
    job = {"schemaVersion": 1, "prompt": prompt, "context": context, "provider": "openai/responses", "requestedModel": "mock",
           "promptSha256": sha256(prompt.encode()).hexdigest(), "toolRegistrySha256": "2"*64, "inputFingerprint": "3"*64,
           "executionInputFingerprint": "4"*64, "timeoutSeconds": 3, "maxOutputBytes": 1024}

    def stub(payload, timeout):
        assert timeout == 3 and payload["tools"] == [] and payload["store"] is False
        assert "previous_response_id" not in payload and "agentRunId" not in payload["input"]
        assert payload["reasoning"]["effort"] == "medium"
        assert json.loads(payload["input"]) == context
        return {"status": "completed", "output": [{"type": "message", "role": "assistant",
                "content": [{"type": "output_text", "text": "{\"verdict\":\"inconclusive\"}"}]}]}

    response = execute(job, stub)
    assert response["requestedModel"] == "mock" and response["actualModel"] is None
    altered = job | {"promptSha256": "f"*64}
    try:
        execute(altered, lambda *_: (_ for _ in ()).throw(AssertionError("unexpected provider call")))
    except ValueError:
        pass
    else:
        raise AssertionError("tampered prompt was accepted")


def run(work):
    work.mkdir(parents=True, exist_ok=False)
    project, source, _ = fixture(work)
    source.write_text("The fixture record confirms that A and B designate the same modelled entity.\n"
                      "The fixture record explicitly uses A and B for two different modelled entities.\n", encoding="utf-8")
    (project / "report.log").write_text("Comparative context.\nOutside this assignment.\n", encoding="utf-8")
    baseline = official(project)
    exe = compile_runner(work)
    proc = subprocess.run([exe, project, work/"fixture-results.json"], cwd=work, capture_output=True, timeout=240)
    if proc.returncode:
        raise AssertionError(proc.stderr.decode("utf-8", "replace") or proc.stdout.decode("utf-8", "replace"))
    report = read(work/"fixture-results.json")
    assert report["cases"] == {f"T{i:02}": "PASS" for i in range(1, 23)}
    assert official(project) == (baseline | {"design.txt": sha256(source.read_bytes()).hexdigest()})
    binary = ROOT / "NRTS.exe"
    bytecode = binary.read_bytes()
    assert b"FakeReviewBackend" not in bytecode and "FakeReviewBackend".encode("utf-16-le") not in bytecode
    contested = report["disputedFixture"]
    with KnowledgeClient(project, work/"public-audit", binary) as client:
        session = Session(client)
        opinion = session.read("review.opinion.get", {"id": contested["opinionId"], "scope": "fixture"})
        assert opinion["validity"] == "stale" and opinion["runAttestation"]["provider"] == "fake/fixture"
        assert contested["summary"]["status"] == "disputed"
        current = session.read("review.summary.get", {"claimRevisionId": contested["revision"], "scope": "fixture"})
        assert current["status"] == "stale" and len(current["historicalOpinionRefs"]) == 2
        denied = {"claimRevisionId": contested["revision"], "reviewerProfileId": "review.evidence-led"}
        failed("review.unauthorized", lambda: session.write("review.assignment.create", denied))
        for op in ("review.run.start", "review.run.finish"):
            context = {"agentRunId": opinion["agentRunId"], "reviewAssignmentId": opinion["reviewAssignmentId"], "grantId": "2"*64}
            failed("review.unauthorized", lambda: session.write(op, context))
        forged = {"agentRunId": opinion["agentRunId"], "reviewAssignmentId": opinion["reviewAssignmentId"], "grantId": "2"*64,
                  "binding": {k: opinion[k] for k in ("claimRevisionId", "claimRevisionFingerprint", "evidenceSetFingerprint")},
                  "output": {k: opinion[k] for k in ("verdict","rationale","evidenceRefs","findings")}}
        failed("review.unauthorized", lambda: session.write("review.opinion.submit", forged))
        unsigned = work / "unprovisioned-launch.json"
        receipt = work / "unprovisioned-receipt.json"
        save(unsigned, {"keyId": "unprovisioned", "signature": "AA==", "authorization": {
            "schemaVersion": 1, "orchestratorKeyId": "unprovisioned", "requestId": "1"*64, "projectId": "fixture",
            "projectRootFingerprint": "2"*64, "projectRevisionFingerprint": session.base["projectRevision"],
            "claimRevisionId": contested["revision"], "claimRevisionFingerprint": "3"*64, "evidenceSetFingerprint": "4"*64,
            "reviewerProfileId": "review.evidence-led", "reviewerProfileFingerprint": "5"*64,
            "issuedAt": "2026-01-01T00:00:00.0000000Z", "expiresAt": "2026-01-01T00:01:00.0000000Z"}})
        refused = subprocess.run([binary, "--review-orchestrate", project, unsigned, receipt], timeout=20)
        assert refused.returncode == 1 and read(receipt)["code"] == "review.orchestrator_untrusted"
    adapter_test()
    report["releaseIngress"] = "PASS"
    report["isolatedProviderTransport"] = "PASS (stub; no network)"
    report["modelCalls"] = 0
    save(work/"results.json", report)
    print(json.dumps({"cases": report["cases"], "releaseIngress": report["releaseIngress"],
                      "isolatedProviderTransport": report["isolatedProviderTransport"], "modelCalls": 0}))


if __name__ == "__main__":
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--work", type=Path, required=True)
    run(arguments.parse_args().work.resolve())
