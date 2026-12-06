"""Synthetic quotation repair windows, scoped repair, independent visual advice and equal-size CAS."""
from copy import deepcopy
from hashlib import sha256
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"智能体"))
import generate as g
from agent_workspace import Workspace
from evidence_repair import evaluate, reread, exact_range
from visual_review import investigate
from reader import Reader
from agent_runtime import write_json
from issue_tracker import create, mark
from PIL import Image


def cases():
    return json.loads((ROOT/"验证/fixtures/evidence-repair-cases.json").read_text(encoding="utf8"))


def history():
    schema=g.proposal_schema(False,"示意图",{"types":[],"basis":[]})[1]
    for row in cases():
        original=deepcopy(row)
        doc={"id":row["doc"],"digest":"frozen-test-snapshot","owner":"board","file":"excerpt.txt"}
        log={}
        for rid,w in row["windows"].items():
            body="\n".join(w["lines"].get(str(i),"") for i in range(w["start"],w["end"]+1))
            log[rid]={"read_id":rid,"unit":"行","tool":"read_text","sha256":doc["digest"],
                      "doc":doc["id"],"start":w["start"],"end":w["end"],"text":body}
        result=evaluate(g,row,doc,log,schema,"board")
        changes={x["corrected"]["id"]:x["corrected"] for x in result["repairs"]}
        valid={f["id"] for f in result["facts"]}
        assert original==row
        case=row["case"]
        if case=="L1":assert changes["L1-moved"]["start"]==11 and "L1-valid" in valid
        if case=="L2":assert (changes["L2-left"]["start"],changes["L2-right"]["start"])==(21,52)
        if case=="L3":assert not changes and not valid and result["issues"][0]["code"]=="evidence.location"
        if case in ("V1","V2"):
            anchor,key=(f"{case}-anchor",f"{case}-target")
            assert changes[key]["versionScope"]["anchor"]==anchor and anchor in valid and key not in valid
            assert any(i["code"]=="version.applicability_unproven" and i["status"]!="resolved" for i in result["issues"])
        assert all(x["original"]!=x["corrected"] and x["validation"]=="passed" for x in result["repairs"])
    event={"tool":"read_text","start":10,"end":11,"unit":"行","text":"AAAA\n X  Y"}
    assert exact_range("AA",event) is None and exact_range("X Y",event) is None
    assert exact_range("X  Y",event)==(11,11)
    assert exact_range("AA",{**event,"tool":"view_page"}) is None


def local_repair(temp):
    path=temp/"source.txt";path.write_text("good\ncorrect quotation\nBoard V2\n",encoding="utf8")
    doc={"id":"D","documentId":"stable","owner":"board","file":path.name,"path":str(path),"digest":sha256(path.read_bytes()).hexdigest()}
    catalog={"scope":"board","documents":[doc]}
    def read(folder,n):return json.loads(Reader(catalog,folder).call("read_text",{"doc":"D","start":n})[0]["text"])
    e=read(temp,1)
    def raw(key,ev,quote):return {"id":key,"text":quote,"read_id":ev["read_id"],"roles":[],"observation":"source","start":ev["start"],"end":ev["end"],"versionScope":None}
    good=raw("g",e,"good");bad=raw("x",e,"incorrect");bad["versionScope"]={"component":"Board","revision":"V2","anchor":"z"}
    row={"dimension":"机械","evidence":[good,bad,{"id":"malformed"}]}
    schema=g.proposal_schema(False,"机械",{"types":[],"basis":[]})[1]
    events={e["read_id"]:e}
    first=evaluate(g,row,doc,events,schema,"board")
    assert first["facts"]==[good] and len(first["issues"])==2
    issue=next(i for i in first["issues"] if i["code"]=="evidence.location")
    def fake(cli,folder,prompt,shape):
        assert set(g.read_json(folder/"来源清单.json")["documents"][0])==set(doc) and issue["id"] in prompt
        target=raw("x",read(folder,2),"correct quotation")
        target["versionScope"]=bad["versionScope"]
        anchor=raw("z",read(folder,3),"Board V2")
        g.save(folder/"proposal.json",{"evidenceRepairs":[{"issueId":issue["id"],"reason":"新阅读","replacement":target,"anchors":[anchor]}]})
    with patch.object(g,"ask_model",fake):
        reread(g,temp/"local",catalog,doc,row,events,schema,first,"stub",[issue["id"]])
    assert {f["id"] for f in first["facts"]}=={"g","x","z"} and issue["status"]=="resolved"
    assert any(i["status"]=="pending" for i in first["issues"])


def visual(temp):
    p=temp/"panel.png";Image.new("RGB",(80,80)).save(p)
    doc={"id":"D","owner":"part","file":p.name,"path":str(p),"digest":sha256(p.read_bytes()).hexdigest()}
    cat={"scope":"part","documents":[doc]}
    def proof(folder,region):
        ev=json.loads(Reader(cat,folder).call("view_page",{"doc":"D","page":1,"region":region})[0]["text"])
        item={"id":"p","read_id":ev["read_id"],"text":"","start":1,"end":1,"roles":[],"observation":"标记区域"}
        return ev,item
    region=[100,100,800,800];ev,item=proof(temp,region)
    original=g.checked_evidence(item,{ev["read_id"]:ev},{"D":doc})
    row={"key":"s","dimension":"示意图","kind":"sketch","evidence":[original]}
    for name,area,expected in [("correct",region,"supported"),("different",[0,0,100,100],"uncertain")]:
        out=temp/name;out.mkdir()
        def fake(cli,folder,prompt,schema):
            assert json.loads(prompt.splitlines()[-1])["dimension"]=="示意图"
            fresh,record=proof(folder,area)
            g.save(folder/"proposal.json",{"visualReviews":[{"key":"s","verdict":"supported","reason":"局部观察","evidence":[record]}]})
        object_row={"key":"@new:part","kind":"object","evidence":[]}
        with patch.object(g,"ask_model",fake):
            result=investigate(g,out,cat,[object_row,row],"stub",dimension="示意图")[0]
        assert result["verdict"]==expected and result["humanApprovalRequired"]
        assert result["evidence"][0]["read_id"]!=ev["read_id"]


def quality(temp):
    folder=temp/"draft";folder.mkdir();root=temp/"project";root.mkdir()
    def proof(file):return {"read_id":file,"owner":"o","doc":file,"sha256":"sha-"+file,"text":"A to B",
                            "start":1,"end":1,"needsVisualReview":False}
    rows=[{"kind":"edge","key":key,"name":"A to B","evidence":[proof(x) for x in refs]}
          for key,refs in [("old",["D1"]),("better",["D1","D2"]),("alias",["D1","D2"]),("empty",[])]]
    archive=folder/"draft.json"
    write_json(folder/"来源清单.json",{"projectRoot":str(root)})
    write_json(archive,{"scope":"o","dimension":"机械","agentBaseRevision":"base","selectionRows":rows,
                        "agentSemanticReviews":[{"key":r["key"],"verdict":"supported",
                             "evidence":[{**e,"read_id":"fresh-"+e["read_id"]} for e in r["evidence"]]} for r in rows]})
    w=Workspace(archive,validator=lambda *a:{"issues":{},"valid":True})
    w.initialize(["old"])
    assert w.patch(0,["better"],["old"],improve=True)["applied"]
    for add,drop in [(["old"],["better"]),(["alias"],["better"]),(["empty"],[])]:
        try:w.patch(1,add,drop,improve=True)
        except ValueError:pass
        else:raise AssertionError("quality-neutral swap or unsupported increase accepted")
    assert w.current()["revision"]==1


if __name__=="__main__":
    history()
    with tempfile.TemporaryDirectory() as tmp:
        temp=Path(tmp);local_repair(temp);visual(temp);quality(temp)
    print("PASS L1/L2/L3/V1/V2, scope-limited reread, independent page/region, equal-size improvement and no cycles")
