"""Offline assertions for evidence, coverage, cache context and review migration."""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"智能体"))
import generate as g
import layer_build as lb
from parallel_read import journal
from review_context import coverage, dimension_signature, prior_decisions

def check():
    event={"read_id":"r","doc":"A","tool":"read_text","sha256":"digest","unit":"页","count":10,"start":1,"end":1,"text":"Cover"}
    assert not coverage([event])["complete"]
    assert not coverage([{**event,"count":1,"offset":10}])["complete"]
    assert coverage([{**event,"start":i,"end":i} for i in range(1,11)])["complete"]
    cat={"objects":[{"id":"id","name":"board","ports":[]}],"connections":[]}
    def signature(c):return dimension_signature(c,"示意图",{},["digest"],"1")
    for different in [{**cat,"objects":[{**cat["objects"][0],"nameSources":[{"versionScope":{"revision":"v2"}}]}]},
                      {**cat,"layerSketches":[{"dimension":"示意图","condition":"运行时"}]},
                      {**cat,"connections":[{"dimension":"示意图","via":"hub"}]},
                      {**cat,"identityDecisions":[{"status":"rejected"}]}]:
        assert signature(cat)!=signature(different)
    assert signature(cat)==signature({**cat,"positions":{"a":[10,20]}})
    proof={"id":"R1","text":"Board v2"}
    for change in ({**proof},{"id":"R1","text":"altered"}):
        proposal={"evidence":[change],"deferred":[]}
        g.merge_inherited(proposal,[proof]);assert proposal["evidence"]==[proof] and bool(proposal["deferred"])==(change!=proof)
    assert g.version_anchor("ISP","v2","ISP rev. v2") is False or g.version_anchor("ISP","v2","ISP v2")
    assert g.version_anchor("ISP","v2","ISP v2") and not g.version_anchor("ISP","v2","ISP v1; DSP v2")
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)
        cat={"documents":[{"id":"A","owner":"id","file":"source.txt","digest":"digest"}],"objects":[]}
        def fake(cli,run,prompt,schema):
            (run/"阅读记录.jsonl").write_text(json.dumps(event)+"\n",encoding="utf-8")
            g.save(run/"proposal.json",{"assessments":[{"doc":"A","dimension":"示意图","read_id":"r","finding":"未发现相关内容","note":"","evidence":[]}]})
        with patch.object(g,"ask_model",fake):
            readings,issues=lb.checked_read(cat["documents"],folder/"group",cat,{"示意图":{}},{"A":["示意图"]},None)
        assert not issues and readings["A","示意图"]["finding"]=="阅读不足" and readings["A","示意图"]["retry"]
        log=folder/"阅读记录.jsonl"
        log.write_bytes(b'{"read_id":"ok"}\n'+b'{"bad":')
        events=journal(folder);assert events[0]["read_id"]=="ok" and events[1]["tool"]=="journal"
        log.write_bytes(b'{"bad":\n{"valid":1}\n')
        try: journal(folder);assert False
        except ValueError:pass
        row={"kind":"port","name":"port","owner":"@module","key":"port-0","evidence":[{"doc":"source","sha256":"abc","text":"quoted"}]}
        old=folder/"archive.json";prev={"scope":"id","dimension":"示意图","selectionRows":[row],"deferred":[]}
        g.save(old,prev);g.save(folder/"复核状态.json",{"excluded":{"port-0":"反证"}})
        for modified in [False,True]:
            new=copy.deepcopy(prev);new["selectionRows"][0]["key"]="port-9"
            if modified:new["selectionRows"][0]["evidence"][0]["sha256"]="xxx"
            prior_decisions(old,new);assert ("依据已变" if modified else "依据一致") in new["previousDecisions"]["port-9"]
    print("PASS synthesis signatures, bounded coverage/retry, duplicate namespace, journal recovery and cross-run decisions")

def desktop():
    from PIL import Image
    from reportlab.pdfgen import canvas
    with tempfile.TemporaryDirectory() as d:
        work=Path(d);shutil.copy2(root/"pdfium.dll",work);shutil.copytree(root/"智能体",work/"智能体");shutil.copytree(root/"建模规范",work/"建模规范")
        pdf=canvas.Canvas(str(work/"source.pdf"));pdf.drawString(100,350,"Board A");pdf.save()
        Image.new("RGB",(60,48)).save(work/"image.png")
        csc=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        exe=work/"Evidence.exe"
        subprocess.run([str(csc),"/nologo","/utf8output","/nowarn:0649","/target:exe","/platform:x64","/out:"+str(exe),"/main:LayerDesk.EvidenceProbe",
            "/reference:System.Windows.Forms.dll","/reference:System.Drawing.dll","/reference:System.Web.Extensions.dll","/reference:System.IO.Compression.dll","/reference:System.Runtime.Serialization.dll","/reference:Microsoft.CSharp.dll",*map(str,(root/"源码").glob("*.cs")),str(root/"验证/EvidenceProbe.cs")],check=True)
        subprocess.run([str(exe),str(work)],check=True,env={**os.environ,"LAYERDESK_PYTHON":sys.executable})
if __name__=="__main__":
    check()
    if os.name=="nt":desktop()

