"""Exercise managed-project admission and the legacy write fences on disposable projects."""
import argparse
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def run(work):
    work.mkdir(parents=True, exist_ok=False)
    runner = work / "ManagedProjectProbe.exe"
    compiler = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
    references = ("System.Windows.Forms", "System.Drawing", "System.Web.Extensions",
                  "Microsoft.CSharp", "System.IO.Compression", "System.Runtime.Serialization")
    subprocess.run([compiler, "/nologo", "/nowarn:0649", "/codepage:65001",
                    "/target:exe", "/platform:x64", "/main:ManagedProjectProbe",
                    f"/out:{runner}", *(f"/reference:{name}.dll" for name in references),
                    *sorted((ROOT / "源码").glob("*.cs")), ROOT / "验证" / "ManagedProjectProbe.cs"],
                   check=True, timeout=90)
    shutil.copytree(ROOT / "建模规范", work / "建模规范")
    subprocess.run([runner, work], check=True, timeout=45)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    run(parser.parse_args().work.resolve())
