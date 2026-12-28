"""Exercise graph projection and canvas selection/reconnection on a private Windows desktop."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from workbench_regression import ROOT, HERE, private_run


def fixture(root):
    def save(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    save(root / "对象.json", dict(id="root", name="工程", preferredDimension="电子", ports=[]))
    for identifier, label, pin, side in (("a", "对象 A", "pa", "right"), ("b", "对象 B", "pb", "left"), ("c", "对象 C", "pc", "left")):
        ports = [dict(id=pin, name="输出" if side == "right" else "输入", side=side, dimension="电子", sources=[])]
        if identifier == "a":
            ports.append(dict(id="pa-other", name="输出", side="right", dimension="电子", sources=[]))
        save(root / identifier / "对象.json", dict(id=identifier, name=label, ports=ports))
    save(root / "accepted" / "对象.json", dict(id="accepted", acceptedCandidate="accepted", name="已应用对象", ports=[]))
    (root / "source.txt").write_text("对象 A 输出 SIG 到对象 B 输入。ISP CNN 编码器。", encoding="utf-8")
    (root / "a" / "本地资料.txt").write_text("资料行打开测试。", encoding="utf-8")
    first, second = dict(node="a", port="pa"), dict(node="b", port="pb")
    review = dict(name="连接", dimension="电子", direction="单向", carrier="SIG", condition="", variant="确定", relationType="同网连接", pathKind="直接", via="", sources=[], **{"from": first, "to": second})
    save(root / "关系.json", dict(edges=[dict(id="e0", name="连接", dimension="电子", review=review, **{"from": first, "to": second})], layerSketches=[], identityHistory=[]))


def run(output):
    if os.name != "nt":
        raise SystemExit("Canvas workflow probe requires Windows, .NET Framework and an interactive desktop; it has not run on this host.")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nrts-canvas-workflow-") as tmp:
        work = Path(tmp)
        shutil.copytree(ROOT / "建模规范", work / "建模规范")
        fixture(work / "project")
        executable = work / "CanvasWorkflow.exe"
        shutil.copyfile(ROOT / "NRTS.exe.config", str(executable) + ".config")
        compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        subprocess.run([str(compiler), "/nologo", "/utf8output", "/nowarn:0649", "/codepage:65001", "/target:winexe", "/platform:x64", "/optimize+",
                        "/main:CanvasWorkflowProbe", "/out:" + str(executable), "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
                        "/reference:System.Web.Extensions.dll", "/reference:Microsoft.CSharp.dll", str(HERE / "CanvasWorkflowProbe.cs"),
                        *map(str, sorted((ROOT / "源码").glob("*.cs")))], check=True)
        code = private_run(executable, [work / "project", output], 90)
        report = output / "canvas-workflow.json"
        body = report.read_text(encoding="utf-8-sig") if report.exists() else "missing probe output"
        print(body, flush=True)
        if code:
            raise RuntimeError(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
