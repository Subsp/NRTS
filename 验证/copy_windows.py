"""Exercise the Windows Forms copy, keyboard and layout using an isolated desktop."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from workbench_regression import HERE, ROOT, fixture, private_run


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nrts-copy-window-") as tmp:
        work = Path(tmp)
        for name in ("建模规范", "智能体"):
            shutil.copytree(ROOT / name, work / name)
        project = work / "含有长路径的资料目录" / "相机测量记录" / "工程"
        fixture(project, 12, 0, 1)
        meta = project / "对象.json"
        root = json.loads(meta.read_text(encoding="utf-8"))
        root["name"] = "实际测试的电子相机工程" * 6
        meta.write_text(json.dumps(root, ensure_ascii=False), encoding="utf-8")
        source = project / ("相机工程原始资料" * 3) / ("测量参数和适用工况记录" * 6 + ".txt")
        source.parent.mkdir()
        source.write_text("本次记录供电电压为 3.3 V。", encoding="utf-8")
        exe = work / "CopyWindows.exe"
        shutil.copyfile(ROOT / "NRTS.exe.config", str(exe) + ".config")
        csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        subprocess.run([str(csc), "/nologo", "/utf8output", "/codepage:65001", "/nowarn:0649",
                        "/target:winexe", "/platform:x64", "/main:CopyWindowProbe", "/out:" + str(exe),
                        "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
                        "/reference:System.Web.Extensions.dll","/reference:System.IO.Compression.dll","/reference:System.Runtime.Serialization.dll", "/reference:Microsoft.CSharp.dll",
                        str(HERE / "CopyWindowProbe.cs"), *map(str, (ROOT / "源码").glob("*.cs"))], check=True)
        code = private_run(exe, [project, output.resolve(), source], 95)
        report = output / "窗口验证.jsonl"
        if code:
            raise RuntimeError(report.read_text(encoding="utf-8-sig") if report.exists() else str(code))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
