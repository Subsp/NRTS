"""Rebuild both launchers from a source-only snapshot and compare managed code."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
ps=Path(os.environ["WINDIR"])/"System32/WindowsPowerShell/v1.0/powershell.exe"


def cmd(script,*args):
    return subprocess.check_output([str(ps),"-NoProfile","-File",str(script),*map(str,args)],text=True,errors="replace").strip()


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


with tempfile.TemporaryDirectory(prefix="nrts-rebuild-") as temp:
    source=Path(temp)
    for name in ("源码","智能体","PDFium-licenses","建模规范"):
        shutil.copytree(ROOT/name,source/name,ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("构建发行.ps1","NRTS.exe.config","层图工作台.exe.config","requirements.txt","使用说明.md","pdfium.dll","环境检查.ps1"):
        shutil.copyfile(ROOT/name,source/name)
    cmd(source/"构建发行.ps1")
    manifest=lambda root: json.loads((root/"发行清单.json").read_text(encoding="utf-8-sig"))
    built,published=manifest(source),manifest(ROOT)
    assert built["sources"]==published["sources"] and built["compiler"]==published["compiler"]
    if published.get("sourceCommit") and (ROOT/".git").exists():
        for name,checksum in published["sources"].items():
            tracked=subprocess.check_output(["git","-C",str(ROOT),"show",published["sourceCommit"]+":源码/"+name])
            assert hashlib.sha256(tracked).hexdigest()==checksum,name
    for name,checksum in published["files"].items():
        if not name.endswith(".exe"):assert checksum==built["files"][name], name
    rebuilt=cmd(HERE/"assembly_code.ps1",source/"NRTS.exe");original=cmd(HERE/"assembly_code.ps1",ROOT/"NRTS.exe")
    assert rebuilt==original and len(rebuilt)==64
    assert sha(source/"NRTS.exe")==sha(source/"层图工作台.exe")
    assert sha(ROOT/"NRTS.exe")==sha(ROOT/"层图工作台.exe")
    print(json.dumps(dict(sourceCommit=published.get("sourceCommit"),compiler=built["compiler"],normalizedMethodIL=rebuilt,
                          binaryOriginal=sha(ROOT/"NRTS.exe"),binaryRebuild=sha(source/"NRTS.exe")),ensure_ascii=False))
