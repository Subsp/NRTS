"""Release validation for model-free use and missing runtime components."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
AGENT=ROOT/"智能体"


def run(*args, env=None):
    return subprocess.run(list(map(str,args)),capture_output=True,text=True,encoding="utf-8",errors="replace",
                          timeout=30,env=env or os.environ.copy())


with tempfile.TemporaryDirectory() as d:
    tmp=Path(d)
    for entry in ("generate.py","layer_build.py"):
        proc=run(sys.executable,"-S",AGENT/entry,"--help");assert proc.returncode==0,proc.stderr
    fake=tmp/"old-tool.cmd";fake.write_text("@echo off\n echo old-tool 0.1\n",encoding="ascii")
    result=run(sys.executable,AGENT/"doctor.py","--cli",fake)
    assert result.returncode and "--output-schema" in result.stdout
    missing=run(sys.executable,"-S",AGENT/"doctor.py","--cli",fake)
    assert missing.returncode and all(name+" 无法使用" in missing.stdout for name in ("Pillow","pypdfium2")),missing.stdout
    tool_report=tmp/"runtime.json"
    result=run(ROOT/"NRTS.exe","--agent-tools",tool_report,env={**os.environ,"LAYERDESK_PYTHON":str(tmp/"missing.exe")})
    assert result.returncode and "LAYERDESK_PYTHON" in json.loads(tool_report.read_text(encoding="utf-8-sig"))["error"]
    print("PASS optional-free help, missing packages, incorrect interpreter, incompatible model CLI")
