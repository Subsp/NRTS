"""VAL-10 with a local, controlled progress emitter and private desktop; never calls a model."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from workbench_regression import ROOT, HERE, private_run, save


def run(work, log):
    root=work/"fixture"
    save(root/"对象.json",dict(id="root",name="生命周期测试",ports=[]))
    (root/"input.txt").write_text("A B",encoding="utf8")
    compiler=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    exe=work/"WindowRaceProbe.exe"
    subprocess.run([compiler,"/nologo","/nowarn:0649","/codepage:65001","/platform:x64","/target:winexe","/main:WindowRaceProbe","/out:"+str(exe),
                    "/reference:System.Windows.Forms.dll","/reference:System.Drawing.dll","/reference:System.Web.Extensions.dll","/reference:System.IO.Compression.dll","/reference:System.Runtime.Serialization.dll","/reference:Microsoft.CSharp.dll",
                    HERE/"WindowRaceProbe.cs",*sorted((ROOT/"源码").glob("*.cs"))],check=True)
    shutil.copytree(ROOT/"建模规范",work/"建模规范")
    shutil.copyfile(ROOT/"NRTS.exe.config",str(exe)+".config")
    code=private_run(exe,[root,log],90)
    report=log.read_text(encoding="utf-8-sig");print(report)
    if code: raise RuntimeError("window lifecycle regression failed")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--log",type=Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="nrts-windowrace-") as folder:
        work=Path(folder)
        run(work,args.log.resolve() if args.log else work/"result.json")
