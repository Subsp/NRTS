"""Offline reproduction of the identity and relation cases from the review handoff."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "智能体"))
import generate
import layer_build


def verify(directory):
    def part(path, identifier, name):
        path.mkdir(parents=True, exist_ok=True)
        port = dict(name="供电", id="port-" + identifier, dimension="电子", side="left")
        (path / "对象.json").write_text(json.dumps(dict(id=identifier, name=name, ports=[port]), ensure_ascii=False), encoding="utf8")

    project = directory / "project"
    part(project, "root", "相机")
    part(project / "A", "station-a", "工位 A")
    part(project / "B", "station-b", "工位 B")
    part(project / "A/ISP", "isp-a", "ISP")
    part(project / "B/ISP", "isp-b", "ISP")
    part(project / "canonical", "isp-c", "图像处理器")
    facts = []
    for doc, lines in {"A.txt": ["ISP CNN", "ISP 编码器"], "B.txt": ["ISP CNN"], "C.txt": ["ISP CNN"]}.items():
        data = "\n".join(lines).encode()
        (project / doc).write_bytes(data)
        for n, line in enumerate(lines, 1):
            facts.append(dict(id=doc[0]+str(n), owner="root", doc=doc, text=line, location=f"第{n}-{n}行",
                              start=n, end=n, sha256=hashlib.sha256(data).hexdigest(), needsVisualReview=False))
    def row(left_ref, right_ref, *, right="CNN", condition="", extra=(), target="@id:isp-c"):
        return dict(left="ISP", right=right, leftId=target, rightId="", leftEvidence=left_ref, rightEvidence=right_ref,
                    leftAnchor="ISP", rightAnchor=right, condition=condition, name="流程概览", direction="单向",
                    evidence=list(dict.fromkeys([left_ref, right_ref, *extra])))
    def convert(rows):
        out=dict(evidence=facts,definition=dict(types=["流程概览"]),selectionRows=[],deferred=[])
        layer_build.extras(out,dict(sketches=rows),dict(scope="root",name="相机",objects=[dict(id="isp-c",name="图像处理器")]),"示意图")
        return out
    sample=row("A1","C1",extra=["B1"])
    first=convert([sample])["selectionRows"][0]
    ordered=convert([{**sample,"evidence":list(reversed(sample["evidence"]))}])["selectionRows"][0]
    assert first==ordered and first["leftMention"]["file"]=="A.txt" and first["rightMention"]["file"]=="C.txt"
    assert convert([{**sample,"leftEvidence":""}])["deferred"]
    rows=[row("A1","A1"),row("B1","B1"),row("C1","C1"),row("A2","A2",right="编码器"),
          row("A1","A2",right="编码器"),row("A1","A1",condition="采集"),row("A1","A1",condition="回放")]
    verified=convert(rows)
    sketches=verified["selectionRows"]
    assert len(sketches)==7 and not verified["deferred"] and len({r["leftMention"]["id"] for r in sketches[:4]})==4
    assert sketches[0]["leftMention"]==sketches[4]["leftMention"]
    (project / "关系.json").write_text(json.dumps(dict(edges=[],layerSketches=sketches),ensure_ascii=False),encoding="utf8")

    cat=dict(scope="root",name="相机",connections=[],objects=[dict(id="root",name="相机",ports=[])],
             documents=[dict(id="T1",file="A.txt",owner="root",readable=True,digest=facts[0]["sha256"])])
    rule=generate.select_dimension(generate.project_rules(None),"示意图")
    event=dict(read_id="r",tool="read_text",start=1,end=1,text="ISP CNN",doc="T1",sha256=facts[0]["sha256"],unit="行")
    proof=dict(id="p",read_id="r",start=1,end=1,text="ISP CNN",observation="列出 ISP 和 CNN",roles=[],versionScope=None)
    edge=dict(a="ISP",ap="接口",b="CNN",bp="接口",name="功能关联",dimension="示意图",direction="单向",via="",scope="root",relationType="功能关联",
              carrier="图像",basis="功能说明",pathKind="示意关联",variant="确定",condition="",claimLevel="",evidence=["p"])
    def validate(edges):
        return generate.validate(dict(evidence=[proof,{**proof,"id":"q"}],edges=edges,ports=[],objects=[],deferred=[]),[event],cat,rule)
    claims=[edge,{**edge,"direction":"无向"},{**edge,"evidence":["q"]}]
    checked=validate(claims)
    result=checked["edges"]
    assert len(result)==2 and len({e["conflictGroup"] for e in result})==1 and len(next(e for e in result if e["direction"]=="单向")["evidence"])==2, checked["deferred"]
    assert result==validate(list(reversed(claims)))["edges"]
    # Different intermediaries / direct route remain separate claims even when every endpoint is identical.
    import unittest.mock
    with unittest.mock.patch.object(generate,"edge_issues",return_value=[]):
        paths=validate([{**edge,"pathKind":kind,"via":via} for kind,via in [("直接",""),("经中介","J1"),("经中介","J2")]])["edges"]
    assert len(paths)==3 and len({e["conflictGroup"] for e in paths})==1

    binary=directory/"IdentityProbe.exe"
    compiler=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run([compiler,"/nologo","/nowarn:0649","/codepage:65001","/target:exe","/platform:x64","/main:IdentityProbe","/out:"+str(binary),
                    "/reference:System.Windows.Forms.dll","/reference:System.Drawing.dll","/reference:System.Web.Extensions.dll","/reference:System.IO.Compression.dll","/reference:System.Runtime.Serialization.dll","/reference:Microsoft.CSharp.dll",
                    *sorted((ROOT/"源码").glob("*.cs")), ROOT/"验证/IdentityProbe.cs"],check=True)
    shutil.copytree(ROOT/"建模规范",directory/"建模规范")
    subprocess.run([binary,project],check=True,timeout=40)
    print("PASS 001–009, 016 · per-endpoint evidence, ambiguous imports, manual mapping/undo, preview/commit, context, anchors, selection labels, relation conflicts")


if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="nrts-identity-") as tmp:
        verify(Path(tmp))
