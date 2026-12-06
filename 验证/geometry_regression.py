"""VAL-06. Render actual WinForms canvas paths at simulated DPI on an isolated Windows desktop."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from workbench_regression import ROOT, HERE, private_run, save


def run(work, log):
    root=work/"fixture"
    source=dict(owner="root",file="nets.txt",location="第1-1行",excerpt="GND",sha256="a"*64)
    def port(pin, side, dim, **kwargs):
        return dict(id=pin,name=pin,side=side,dimension=dim,**kwargs)
    save(root/"对象.json",dict(id="root",name="系统",ports=[port("GND","left","电子",terminalKind="网络或边界",sources=[source])]))
    (root/"nets.txt").write_text("GND",encoding="utf8")
    for ident in "abc":
        pins=[port("GND","left","电子"),port("OUT","right","电子"),port("IN","left","电子"),port("示意输出","right","示意图"),port("示意输入","left","示意图")]
        save(root/ident/"对象.json",dict(id=ident,name=ident,ports=pins))
    for i in range(5):
        (root/"a"/("原件名称用于布局测试"+str(i)+".txt")).write_text("document",encoding="utf8")
    edges=[]
    def edge(dim, a, ap, b, bp, kind, direction):
        left=dict(node=a,port=ap);right=dict(node=b,port=bp)
        values={"dimension":dim,"name":kind,"from":left,"to":right}
        review=dict(**values,relationType=kind,carrier="GND" if kind=="同网连接" else "数据",pathKind="直接",
                    condition="",variant="确定",direction=direction,sources=[source] if kind=="同网连接" else [])
        edges.append(dict(id="edge"+str(len(edges)),review=review,**values))
    for ident in "abc":
        edge("电子","root","GND",ident,"GND","同网连接","无向")
    edge("电子","a","OUT","b","IN","信号","单向")
    edge("电子","b","OUT","c","IN","信号","单向")
    edge("示意图","a","示意输出","c","示意输入","流程概览","双向")
    edge("示意图","b","示意输出","c","示意输入","流程概览","单向")
    save(root/"关系.json",dict(edges=edges))
    compiler=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    exe=work/"GeometryProbe.exe"
    subprocess.run([compiler,"/nologo","/nowarn:0649","/codepage:65001","/platform:x64","/target:winexe","/main:GeometryProbe","/out:"+str(exe),
                    "/reference:System.Windows.Forms.dll","/reference:System.Drawing.dll","/reference:System.Web.Extensions.dll","/reference:System.IO.Compression.dll","/reference:System.Runtime.Serialization.dll","/reference:Microsoft.CSharp.dll",
                    HERE/"GeometryProbe.cs",*sorted((ROOT/"源码").glob("*.cs"))],check=True)
    shutil.copytree(ROOT/"建模规范",work/"建模规范")
    shutil.copyfile(ROOT/"NRTS.exe.config",str(exe)+".config")
    code=private_run(exe,[root,log],90)
    report=log.read_text(encoding="utf-8-sig");print(report)
    if code: raise RuntimeError("geometry probe failed")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--log",type=Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="nrts-geometry-") as folder:
        work=Path(folder)
        run(work,args.log.resolve() if args.log else work/"result.json")
