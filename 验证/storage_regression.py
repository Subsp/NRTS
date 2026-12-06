"""Windows offline storage regression. All project data and processes are isolated fixtures."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys

REPO = Path(__file__).resolve().parents[1]


def run(work):
    binary = work / "StorageProbe.exe"
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run([str(compiler), "/nologo", "/nowarn:0649", "/codepage:65001",
                    "/target:exe", "/platform:x64", "/main:NrtsStorageProbe.Program", "/out:" + str(binary),
                    "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll", "/reference:System.Web.Extensions.dll","/reference:System.IO.Compression.dll","/reference:System.Runtime.Serialization.dll",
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

    # Crash points for the admitted production transaction are in project_coordination_regression.py.
    # This suite checks the retired persistence paths and continued read-only compatibility.
    for operation in ("apply","move","rule","views","relocate-object"):
        root=fixture("denied-"+operation)
        before=snapshot(root)
        for _ in range(2):
            failure=subprocess.run([binary,operation,root],capture_output=True,timeout=20)
            assert failure.returncode==1 and b"KnowledgeError" in failure.stderr,failure.stderr
            assert before==snapshot(root)
        call("reopen",root)
        results.append(operation+": denied twice; project bytes and journal unchanged")

    root=fixture("external-conflict")
    file=root/"对象.json"
    newer=json.loads(file.read_text(encoding="utf-8-sig"))
    newer["note"]="external writer"
    file.write_text(json.dumps(newer,ensure_ascii=False),encoding="utf-8")
    (root/".nrts-transaction.json").write_text('{"version":1,"entries":[]}',encoding="utf-8")
    before=snapshot(root)
    call("recover-conflict",root)
    assert before==snapshot(root)
    results.append("preserved independent edit and inactive legacy journal")

    root=fixture("move-and-replace")
    call("historical-move",root)
    shutil.copyfile(root/"dst/source.txt",root/"src/source.txt")
    call("identity",root)
    results.append("relocated source identity survives identical old-path copy")

    root=fixture("bad-sketch")
    path=root/"关系.json"
    path.write_text('{"edges":[],"layerSketches":[null]}',encoding="utf-8")
    before=snapshot(root)
    call("quarantine",root)
    assert snapshot(root)==before
    path.write_text('{"edges":[]}',encoding="utf-8")
    call("historical-views",root)
    results.extend(["quarantined malformed record and denied raw repair","read historical scoped layout"])

    root=fixture("old-rules")
    registry_path=root/"维度.json"
    reg=json.loads(registry_path.read_text(encoding="utf-8-sig"))
    old=json.loads((REPO/"建模规范/拓扑语义.json").read_text(encoding="utf-8"))["previousDefaults"]["电子"]
    reg["dimensions"]["电子"]={**old,"name":"legacy-electrical","extension":{"unit":"mA"}}
    registry_path.write_text(json.dumps(reg,ensure_ascii=False),encoding="utf-8")
    sys.path.insert(0,str(REPO/"智能体"))
    import policy
    assert policy.project_rules(root)["dimensions"]["电子"]==reg["dimensions"]["电子"]
    implicit=fixture("implicit")
    (implicit/"维度.json").unlink()
    before=snapshot(implicit)
    first,second=policy.project_rules(implicit),policy.project_rules(implicit)
    assert first==second and snapshot(implicit)==before
    results.append("desktop and Python accept prior dimension definitions; absent defaults remain in memory")
    print(json.dumps(results,ensure_ascii=False,indent=2))
    (work/"storage-results.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")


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
