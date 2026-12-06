"""Run real one-click scheduling with deterministic offline model responses."""
import copy
import io
import json
import os
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"智能体"))
import generate as g
import layer_build as layer
from reader import Reader, read_json, save
from review_context import coverage
from proposal_io import file_digest, model_rows

def check():
    with tempfile.TemporaryDirectory() as tmp:
        temp=Path(tmp); project=temp/"files"; project.mkdir(); home=temp/"records";home.mkdir()
        documents=[]
        for i in range(1,5):
            path=project/f"s{i}.txt";path.write_text("Board\n",encoding="utf-8")
            documents.append({"id":f"T{i}","documentId":f"uid{i}","file":path.name,"owner":"root","path":str(path),"readable":True})
        catalog={"scope":"root","projectId":"root","name":"Board","objects":[{"id":"root","name":"Board","parent":None,"ports":[]}],"documents":documents,"connections":[]}
        rules=g.project_rules(None);dims=["示意图","机械"]
        rules={**rules,"dimensions":{k:rules["dimensions"][k] for k in dims}}
        step=1; calls=[]
        def fake(cli,folder,prompt,schema):
            docs=read_json(folder/"来源清单.json")["documents"]
            if "assessments" in schema["properties"]:
                ids=[d["id"] for d in docs];calls.append(("read",tuple(ids)))
                if step==1 and ids==["T4"]:return
                readings=[];reader=Reader({"documents":docs},folder)
                for doc in docs:
                    event=json.loads(reader.call("read_text",{"doc":doc["id"],"start":1})[0]["text"])
                    for dim in dims:
                        fact={"id":"p","read_id":event["read_id"],"start":1,"end":1,"text":"Board","observation":"Board","roles":[],"versionScope":None}
                        readings.append({"doc":doc["id"],"dimension":dim,"read_id":event["read_id"],"finding":"有关","note":"实读","evidence":[fact]})
                save(folder/"proposal.json",{"assessments":readings})
                return
            dim="示意图" if "sketches" in schema["properties"] else "机械";calls.append(("synth",dim))
            if step==1 and dim=="机械":return
            data={field:[] for field in schema["properties"]}
            if dim=="机械" and step==2:
                del data["objects"];data["bindings"]=[{"owner":17}]
                data["ports"]=[{"owner":"@module","name":"Board","dimension":dim,"evidence":["unknown"]}]
            save(folder/"proposal.json",data)
        with patch.dict(os.environ,{"TOPOLOGY_CODEX":"offline"}),patch.object(g,"ask_model",fake),patch.object(g,"project_rules",lambda _, **kwargs:rules),redirect_stdout(io.StringIO()):
            progress=[]
            def run(extra=()):
                events=io.StringIO()
                with redirect_stdout(events):
                    path=layer.build_locked(project,home,copy.deepcopy(catalog),2,extra)
                progress[:]=[json.loads(line) for line in events.getvalue().splitlines()]
                return read_json(Path(path))
            first=run()
            assert progress[-1]["stage"]=="partial" and all(n["issueCode"] and n["category"]=="unresolved" for n in first["errorNotes"])
            assert any("proposal.json" in s and "s4.txt" in s for s in first["errors"]),first
            assert next(d["path"] for d in first["dimensions"] if d["id"]=="示意图")
            assert not next(d["path"] for d in first["dimensions"] if d["id"]=="机械")
            calls.clear();step=2;second=run()
            assert [x for x in calls if x[0]=="read"]==[("read",("T4",))],calls
            assert any("bindings[0]" in s for s in second["errors"]) and any("objects" in s for s in second["errors"])
            report=read_json(Path(next(d["path"] for d in second["dimensions"] if d["id"]=="机械")))
            assert report["generationErrors"] and len(report["evidence"])==4 and not report["ports"] and report["deferred"]
            calls.clear();step=3;third=run();assert not third["errors"] and calls==[("synth","机械")],calls
            assert progress[-1]["stage"]=="complete" and all("stage" in event for event in progress)
            calls.clear();once=run();assert not calls and once==third and progress[-1]["stage"]=="reuse"
            calls.clear();run(["uid1/机械"]);assert ("read",("T1",)) in calls and [x for x in calls if x[0]=="synth"]==[("synth","机械")],calls
            original_digest=layer.digest
            def edited_prompt(path):
                return "prompt-edited" if Path(path)==g.HERE/"子对象细化提示.md" else original_digest(path)
            with patch.object(layer,"digest",edited_prompt):
                calls.clear();run();assert calls==[("synth","机械")],calls
                calls.clear();run();assert not calls,calls
                old_version=rules["version"];rules["version"]="synthetic-next"
                try:
                    calls.clear();run()
                    assert {x[1] for x in calls if x[0]=="synth"}==set(dims),calls
                    assert {doc for kind,group in calls if kind=="read" for doc in group}=={d["id"] for d in documents},calls
                finally:
                    rules["version"]=old_version
            with patch.object(g,"ask_model",lambda *args:None):
                calls.clear();total_failure=run(["*"])
                assert total_failure["failed"] and progress[-1]["stage"]=="failed" and progress[-1]["result"]
        # Both ordinary and one-click synthesis validate event hashes against the initial catalog.
        doc=documents[0];path=Path(doc["path"]);doc["digest"]=file_digest(path)
        reader=Reader({"documents":[doc]},home)
        def read(r):return json.loads(r.call("read_text",{"doc":doc["id"],"start":1})[0]["text"])
        first_ev=read(reader);path.write_text("Board changed",encoding="utf-8");mixed_ev=read(Reader({"documents":[doc]},home));path.write_text("Board\n",encoding="utf-8")
        assert file_digest(path)==doc["digest"]==first_ev["sha256"]!=mixed_ev["sha256"]
        def raw(ev,k):return dict(id=k,read_id=ev["read_id"],start=1,end=1,text=ev["text"],observation="quoted",roles=[],versionScope=None)
        proposal={"objects":[],"ports":[],"edges":[],"evidence":[raw(first_ev,"ok"),raw(mixed_ev,"bad")],"deferred":[]}
        result=g.validate(proposal,[first_ev,mixed_ev],catalog,g.select_dimension(rules,"示意图"))
        assert [p["id"] for p in result["evidence"]]==["ok"] and result["invalidEvidence"][0]["issueCode"]=="source.snapshot_changed"
        proposal["evidence"].extend([raw(first_ev,"dupe"),raw(first_ev,"dupe")]);duplicate=g.validate(proposal,[first_ev,mixed_ev],catalog,g.select_dimension(rules,"示意图"))
        assert [p["id"] for p in duplicate["evidence"]]==["ok"]
        from types import SimpleNamespace
        for item in documents:item["availability"]="按行读取文本"
        def snapshot_model(cli,folder,prompt,schema):
            docs=read_json(folder/"来源清单.json")["documents"];source=docs[0]
            if "gaps" in schema["properties"]:
                ev=json.loads(Reader({"documents":docs},folder).call("read_text",{"doc":source["id"],"start":1})[0]["text"])
                save(folder/"proposal.json",{"evidence":[raw(ev,"original")],"gaps":[]});return
            path.write_text("changed during synthesis",encoding="utf-8")
            ev=json.loads(Reader({"documents":docs},folder).call("read_text",{"doc":"T1","start":1})[0]["text"])
            path.write_text("Board\n",encoding="utf-8")
            data={field:[] for field in schema["properties"]};data["evidence"]=[raw(ev,"altered")];save(folder/"proposal.json",data)
        args=SimpleNamespace(project=project,scope="root",refine=True,dimension="示意图",board_level=False,relation_type=None,question=None,workers=2,output=temp/"ordinary",show_contract=False)
        with patch.dict(os.environ,{"TOPOLOGY_CODEX":"offline"}),patch.object(g,"ask_model",snapshot_model),patch.object(g,"get_catalog",lambda *args:copy.deepcopy(catalog)),patch.object(g,"project_rules",lambda _:rules),redirect_stdout(io.StringIO()):
            g.run(args)
            normal=read_json(next(args.output.glob("*/待语义复核.json")))
            assert normal["evidence"] and any(e["issueCode"]=="source.snapshot_changed" for e in normal["invalidEvidence"])
            cache={"x":{"facts":[raw(first_ev,"original")],"events":[first_ev],"finding":"有关","note":""}}
            scoped={**catalog,"documents":[doc]}
            out=layer.synthesize(temp/"cached",scoped,rules,"示意图",cache,{("T1","示意图"):"x"},[],"offline")
            cached=read_json(Path(out))
            assert len(cached["evidence"])==1 and cached["generationErrors"] and any(e["issueCode"]=="source.snapshot_changed" for e in cached["invalidEvidence"])
        empty=project/"empty.txt";empty.write_bytes(b"");r=Reader({"documents":[{**doc,"path":str(empty)}]},home)
        inspection=json.loads(r.call("inspect_document",{"doc":doc["id"]})[0]["text"]);assert inspection["read_id"] and coverage([inspection])["empty"]
        assert not coverage([])["complete"]
        long=project/"long.txt";long.write_text("x"*25000,encoding="utf-8");r=Reader({"documents":[{**doc,"path":str(long)}]},home)
        a=read(r);b=json.loads(r.call("read_text",{"doc":doc["id"],"start":1,"offset":a["nextOffset"]})[0]["text"])
        assert not coverage([a])["complete"] and coverage([b,a])["complete"]
        legacy = temp / "legacy-project"
        legacy.mkdir()
        (legacy / "对象.json").write_text('{"id":"legacy","name":"Legacy","ports":[]}', encoding="utf-8")
        (legacy / "关系.json").write_text('{"edges":[]}',encoding="utf-8")
        baseline = {p.name: p.read_bytes() for p in legacy.iterdir()}
        with patch.object(g, "ask_model", side_effect=AssertionError("empty project must not call a model")), redirect_stdout(io.StringIO()):
            result = layer.build(legacy, "", output=temp / "legacy-drafts")
        manifest = read_json(Path(result))
        assert not manifest["failed"] and not manifest["errors"] and manifest["dimensions"], manifest
        assert {p.name: p.read_bytes() for p in legacy.iterdir()} == baseline
        print("PASS missing output, failed read group, bad field types, unknown references, duplicate ids, partial synthesis, targeted retry, read-change-restore, empty inspection and contiguous windows")
        print("PASS one-click build of a legacy project leaves absent dimension metadata absent")
if __name__=="__main__":check()

