"""Check the production archive reader, decision migration, and source range validation."""
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="nrts-copy-") as work:
        exe = Path(work) / "CopyContracts.exe"
        compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        subprocess.run([compiler, "/nologo", "/codepage:65001", "/nowarn:0649", "/platform:x64",
                        "/out:" + str(exe), "/main:LayerDesk.CopyContractProbe",
                        "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
                        "/reference:System.Web.Extensions.dll","/reference:System.IO.Compression.dll","/reference:System.Runtime.Serialization.dll", "/reference:Microsoft.CSharp.dll",
                        *sorted((ROOT / "源码").glob("*.cs")), ROOT / "验证/CopyContractProbe.cs"], check=True)
        subprocess.run([exe, work], check=True)
