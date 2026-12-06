"""Benchmark actual mouse messages and reader page changes on a private desktop."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from workbench_regression import ROOT, HERE, fixture, private_run

def run(out):
    out=out.resolve();out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nrts-input-") as d:
        work=Path(d)
        for name in ("建模规范","智能体"):shutil.copytree(ROOT/name,work/name)
        shutil.copyfile(ROOT/"pdfium.dll",work/"pdfium.dll")
        exe=work/"Interaction.exe";shutil.copyfile(ROOT/"NRTS.exe.config",str(exe)+".config")
        cc=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        subprocess.run([str(cc),"/nologo","/utf8output","/nowarn:0649","/codepage:65001","/target:winexe","/platform:x64","/optimize+",
                        "/main:InteractionProbe","/out:"+str(exe),"/reference:System.Windows.Forms.dll","/reference:System.Drawing.dll",
                        "/reference:System.Web.Extensions.dll","/reference:System.IO.Compression.dll","/reference:System.Runtime.Serialization.dll","/reference:Microsoft.CSharp.dll",str(HERE/"InteractionProbe.cs"),*map(str,(ROOT/"源码").glob("*.cs"))],check=True)
        for n,edges,docs in ((50,100,10),(200,500,100),(1000,2000,1000)):
            data=work/f"case{n}";fixture(data,n,edges,docs)
            shutil.copyfile(HERE/"fixtures/cases.pdf",data/"cases.pdf")
            # Ensure a real background read crossing the UI event loop even on a warm filesystem.
            src=data/"fingerprint.bin";blob=b"x"*(8*1024*1024);src.write_bytes(blob)
            meta=data/"对象.json";part=json.loads(meta.read_text(encoding="utf-8"));part["literature"]=[dict(owner="root",file=src.name,sha256=hashlib.sha256(blob).hexdigest(),excerpt="x")]
            meta.write_text(json.dumps(part,ensure_ascii=False),encoding="utf-8")
            report=out/f"interaction-{n}.jsonl"
            if report.exists():raise FileExistsError(report)
            code=private_run(exe,[data,report],240)
            body=report.read_text(encoding="utf-8-sig") if report.exists() else "missing output"
            print(n,body,flush=True)
            if code:raise RuntimeError(body)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("output",type=Path);run(p.parse_args().output)

