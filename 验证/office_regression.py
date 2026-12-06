"""VAL-08. Run real PowerPoint on a private desktop; skips a session with existing user work."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from workbench_regression import ROOT, HERE, private_run


def run(work, log):
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    sources = sorted((ROOT / "源码").glob("*.cs"))
    flags = [compiler, "/nologo", "/nowarn:0649", "/codepage:65001", "/platform:x64", "/target:winexe",
             "/define:NRTS_OFFICE_PROBE", "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
             "/reference:System.Web.Extensions.dll","/reference:System.IO.Compression.dll","/reference:System.Runtime.Serialization.dll", "/reference:Microsoft.CSharp.dll"]
    probe = work / "OfficeProbe.exe"
    subprocess.run([*flags, "/out:" + str(probe), "/main:OfficeOwnershipProbe", *sources, HERE / "OfficeOwnershipProbe.cs"], check=True)
    subprocess.run([*flags, "/out:" + str(work / "NRTS.exe"), "/main:LayerDesk.EntryPoint", *sources], check=True)
    shutil.copytree(ROOT / "智能体", work / "智能体", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(ROOT / "NRTS.exe.config", str(probe) + ".config")
    shutil.copyfile(ROOT / "NRTS.exe.config", work / "NRTS.exe.config")
    (work / "timeout_case.py").write_text(
        "import sys\nfrom pathlib import Path\nsys.path.insert(0,str(Path(__file__).parent/'智能体'))\n"
        "from slides import render\ntry:\n render(Path(sys.argv[1]).read_bytes(),timeout=3)\n"
        "except ValueError as ex:\n sys.exit(0 if getattr(ex,'code',None)=='slides.timeout' else 1)\nsys.exit(1)\n", encoding="utf-8")
    os.environ["LAYERDESK_PYTHON"] = sys.executable
    code = private_run(probe, [HERE / "fixtures/office-slide.pptx", work], 60)
    result = json.loads((work / "ownership.json").read_text(encoding="utf-8-sig"))
    output = json.dumps(result, ensure_ascii=False, indent=2)
    print(output)
    if log:
        log.write_text(output, encoding="utf-8")
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="nrts-office-") as folder:
        sys.exit(run(Path(folder), args.log))
