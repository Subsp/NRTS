"""Compile and execute the real GraphDraft, identity, adoption and version code on Windows."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]


def run(work):
    if os.name != "nt":
        raise SystemExit("GraphDraft regression requires Windows and .NET Framework; it has not run on this host.")
    work = work.resolve()
    work.mkdir(parents=True, exist_ok=False)
    executable = work / "GraphDraftProbe.exe"
    shutil.copytree(ROOT / "建模规范", work / "建模规范")
    shutil.copytree(ROOT / "智能体", work / "智能体", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copyfile(ROOT / "NRTS.exe.config", str(executable) + ".config")
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run([str(compiler), "/nologo", "/utf8output", "/nowarn:0649", "/codepage:65001", "/define:NRTS_STORAGE_PROBE", "/target:exe", "/platform:x64", "/main:GraphDraftProbe",
                    "/out:" + str(executable), "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
                    "/reference:System.Web.Extensions.dll", "/reference:Microsoft.CSharp.dll",
                    *map(str, sorted((ROOT / "源码").glob("*.cs"))), str(ROOT / "验证/GraphDraftProbe.cs")], check=True)
    subprocess.run([str(executable), str(work / "fixtures")], check=True, timeout=180,
                   env={**os.environ, "LAYERDESK_PYTHON": sys.executable, "PYTHONDONTWRITEBYTECODE": "1"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    run(args.work or Path(tempfile.gettempdir()) / ("nrts-graph-draft-" + uuid.uuid4().hex))
