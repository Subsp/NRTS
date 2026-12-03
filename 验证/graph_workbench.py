"""Run the real MainForm graph workflow against disposable offline evidence and a local task stub."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from workbench_regression import ROOT, HERE, private_run
from desktop_stack import capture


def fixture(root):
    def part(path, identifier, name, port=None):
        path.mkdir(parents=True, exist_ok=True)
        ports = [] if port is None else [dict(id=port, name="输出" if identifier == "a" else "输入", dimension="电子", side="right" if identifier == "a" else "left", sources=[])]
        (path / "对象.json").write_text(json.dumps(dict(id=identifier, name=name, preferredDimension="示意图", ports=ports), ensure_ascii=False), encoding="utf-8")
    part(root, "root", "相机")
    for identifier, name, pin in (("a", "图像处理器", "pa"), ("b", "处理单元", "pb"), ("c", "存储器", "pc")):
        part(root / identifier, identifier, name, pin)
    (root / "source.txt").write_text("编码器、缓存单元和图像处理器属于相机。图像处理器输出 SIG，通过信号连接传到处理单元输入，也可传到存储器输入。", encoding="utf-8")
    (root / "关系.json").write_text(json.dumps(dict(edges=[], layerSketches=[], identityHistory=[])), encoding="utf-8")


STUB = '''import argparse, json, time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument("--project");p.add_argument("--scope");p.add_argument("--update",action="store_true");a=p.parse_args()
print(json.dumps(dict(stage="reading",text="正在读取离线验证资料",activity="probe-ready",done=0,total=1)),flush=True)
release=Path(a.project)/".probe-release"
limit=time.monotonic()+25
while not release.exists() and time.monotonic()<limit: time.sleep(.025)
if not release.exists(): raise RuntimeError("probe did not release task")
result=Path(__file__).resolve().parent.parent/"stub-manifest.json"
result.write_text(json.dumps(dict(scope=a.scope,dimensions=[],errors=[],skipped=[])),encoding="utf-8")
print(json.dumps(dict(stage="complete",text="离线验证完成",result=str(result),done=1,total=1)),flush=True)
'''


def run(output):
    if os.name != "nt":
        raise SystemExit("Graph workbench probe requires Windows and .NET Framework; no UI test ran on this host.")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nrts-graph-workbench-") as tmp:
        work = Path(tmp)
        shutil.copytree(ROOT / "建模规范", work / "建模规范")
        (work / "智能体").mkdir()
        (work / "智能体/layer_build.py").write_text(STUB, encoding="utf-8")
        (work / "archive").mkdir()
        fixture(work / "project")
        executable = work / "GraphWorkbench.exe"
        shutil.copyfile(ROOT / "NRTS.exe.config", str(executable) + ".config")
        compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        subprocess.run([str(compiler), "/nologo", "/utf8output", "/nowarn:0649", "/codepage:65001", "/target:winexe", "/platform:x64", "/optimize+",
                        "/main:GraphWorkbenchProbe", "/out:" + str(executable), "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
                        "/reference:System.Web.Extensions.dll", "/reference:Microsoft.CSharp.dll", str(HERE / "GraphWorkbenchProbe.cs"),
                        *map(str, sorted((ROOT / "源码").glob("*.cs")))], check=True)
        previous = os.environ.get("LAYERDESK_PYTHON")
        os.environ["LAYERDESK_PYTHON"] = sys.executable
        try:
            code = private_run(executable, [work / "project", work / "archive", output], 120,
                               on_timeout=lambda pid: capture(pid, output))
        finally:
            if previous is None:
                os.environ.pop("LAYERDESK_PYTHON", None)
            else:
                os.environ["LAYERDESK_PYTHON"] = previous
        report = output / "graph-workbench.json"
        body = report.read_text(encoding="utf-8-sig") if report.exists() else "missing probe output"
        print(body, flush=True)
        if code:
            raise RuntimeError(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
