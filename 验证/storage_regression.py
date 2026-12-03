"""Windows offline storage regression. All project data and processes are isolated fixtures."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import sys

REPO = Path(__file__).resolve().parents[1]


def run(work):
    binary = work / "StorageProbe.exe"
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run([str(compiler), "/nologo", "/nowarn:0649", "/codepage:65001", "/define:NRTS_STORAGE_PROBE",
                    "/target:exe", "/platform:x64", "/main:NrtsStorageProbe.Program", "/out:" + str(binary),
                    "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll", "/reference:System.Web.Extensions.dll",
                    *map(str, sorted((REPO / "源码").glob("*.cs"))), str(REPO / "验证/StorageProbe.cs")], check=True)
    shutil.copytree(REPO / "建模规范", work / "建模规范")
    results = []

    def call(operation, root):
        subprocess.run([binary, operation, root], check=True, timeout=20)

    def fixture(name):
        root = work / name
        call("init", root)
        return root

    def snapshot(root):
        return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in root.rglob("*") if p.is_file()}

    def paused(root, operation, step, occurrence=1):
        signal = work / (root.name + ".signal")
        env = dict(os.environ, NRTS_TEST_BARRIER=str(signal), NRTS_TEST_STEP=step, NRTS_TEST_OCCURRENCE=str(occurrence))
        proc = subprocess.Popen([binary, operation, root], env=env)
        deadline = time.monotonic() + 15
        while not signal.exists() and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(.02)
        if not signal.exists():
            proc.kill()
            proc.wait()
            raise AssertionError("Did not reach " + step)
        return proc, Path(str(signal) + ".release")

    for op, step, occurrence in [("apply", "object-written", 1), ("apply", "object-written", 2), ("apply", "before-links", 1),
                                 ("move", "document-moved", 1), ("move", "document-metadata", 1),
                                 ("move", "document-metadata", 2), ("move", "document-metadata", 3)]:
        root = fixture("kill-" + step + str(occurrence))
        original = snapshot(root)
        proc, _ = paused(root, op, step, occurrence)
        proc.kill()
        proc.wait()
        assert (root / ".nrts-transaction.json").exists()
        call("reopen", root)
        assert original == snapshot(root), step
        results.append(f"kill/reopen: {step} {occurrence}")

    root = fixture("external-conflict")
    proc, _ = paused(root, "move", "document-metadata")
    proc.kill()
    proc.wait()
    file = root / "对象.json"
    newer = json.loads(file.read_text(encoding="utf-8-sig"))
    newer["note"] = "external writer"
    file.write_text(json.dumps(newer, ensure_ascii=False), encoding="utf-8")
    before = snapshot(root)
    call("recover-conflict", root)
    assert before == snapshot(root)
    results.append("preserved later independent edit + recovery manifest")

    for other, step in [("rule", "contract-checked"), ("relocate-object", "object-written")]:
        root = fixture("interleave-" + other)
        a, release = paused(root, "apply", step)
        b = subprocess.Popen([binary, other, root])
        try:
            time.sleep(.4)
            assert b.poll() is None, "second process entered before commit"
            release.touch()
            assert a.wait(timeout=10) == 0 and b.wait(timeout=10) == 0
        finally:
            for proc in [a, b]:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        call("reopen", root)
        relation = json.loads((root / "关系.json").read_text(encoding="utf-8"))
        assert len(relation["layerSketches"]) == 1
        if other == "rule":
            data = json.loads((root / "维度.json").read_text(encoding="utf-8"))
            assert data["dimensions"]["示意图"]["question"] == "reviewed question"
        else:
            assert (root / "dst/ModuleOne/对象.json").is_file()
        results.append("two processes: apply + " + other)

    root = fixture("move-and-replace")
    call("move", root)
    shutil.copyfile(root / "dst/source.txt", root / "src/source.txt")
    call("identity", root)
    results.append("relocated source identity survives identical old-path copy")

    root = fixture("bad-sketch")
    (root / "关系.json").write_text('{"edges":[],"layerSketches":[null]}', encoding="utf-8")
    call("quarantine", root)
    call("views", root)
    results.extend(["quarantined malformed record + raw repair", "per scope/dimension/scenario layout"])

    root = fixture("old-rules")
    registry_path = root / "维度.json"
    reg = json.loads(registry_path.read_text(encoding="utf-8-sig"))
    old = json.loads((REPO / "建模规范/拓扑语义.json").read_text(encoding="utf-8"))["previousDefaults"]["电子"]
    reg["dimensions"]["电子"] = {**old, "name": "legacy-electrical", "extension": {"unit": "mA"}}
    registry_path.write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
    call("rule", root)
    sys.path.insert(0, str(REPO / "智能体"))
    import policy
    assert policy.project_rules(root)["dimensions"]["电子"] == reg["dimensions"]["电子"]
    implicit = fixture("implicit")
    (implicit / "维度.json").unlink()
    policy.project_rules(implicit)
    pinned = (implicit / "维度.json").read_bytes()
    assert json.loads(pinned)["baselineHash"] == hashlib.sha256(policy.RULE_FILE.read_bytes()).hexdigest()
    policy.project_rules(implicit)
    assert (implicit / "维度.json").read_bytes() == pinned
    results.append("desktop + Python retain old baseline; pin once on first generation")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    (work / "storage-results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, help="New directory for retaining fixtures and report")
    args = parser.parse_args()
    if args.work:
        args.work.mkdir(parents=True, exist_ok=False)
        run(args.work.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="nrts-storage-") as folder:
            run(Path(folder))
