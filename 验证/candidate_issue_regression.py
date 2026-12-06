"""Exercise pre-freeze candidate and identity investigation through the normal build."""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"智能体"))
import generate as g
import layer_build
from agent_runtime import ToolGate, make_contract, write_json
from issue_tracker import canonical
from reader import Reader, read_json


DIMENSION = "机械"
DOCUMENT = [
    "Stable 已在检验记录中实名确认。",
    "ValveA 已在检验记录中实名确认。",
    "ValveB 已在检验记录中实名确认。",
    "ValveC 已在检验记录中实名确认。",
    "Stable 是本工位已确认的对象，备注不能将其复制到本工位。",
    "工位甲与工位乙分别拥有同名支架，须保持身份独立。",
    "模拟构型与实物构型可以共存，不能混用工况资料。",
    "测试记录中的同名端座仍需要分别检查两个序列号。",
]


def candidate(name, key, evidence):
    return {"name":name,"key":"@new:"+key,"parent":"@module","note":"",
            "nameEvidence":evidence,"evidence":[evidence]}


class Model:
    def __init__(self):
        self.calls = Counter()
        self.synthesis_read = None
        self.outside = None

    def __call__(self, cli, folder, prompt, schema):
        task = json.loads(prompt.splitlines()[-1])
        manifest = folder/"来源清单.json"
        catalog = read_json(manifest)
        docs = {Path(d["file"]).stem:d["id"] for d in catalog["documents"]}
        contract = make_contract(folder,prompt,schema,cli)
        write_json(folder/"agent-task.json",contract)
        gate, reader = ToolGate(folder,manifest), Reader(catalog,folder)
        kind = contract["taskType"]
        self.calls[kind] += 1

        def read(doc, first, last):
            result = gate.call(reader,"read_text",{"doc":doc,"start":first,"end":last})
            return json.loads(result[0]["text"])

        def proof(reading, line, identifier, scoped=False):
            return {"id":identifier,"read_id":reading["read_id"],"start":line,"end":line,
                    "text":reading["text"].splitlines()[line-reading["start"]],"observation":"固定合成取证",
                    "roles":[],**({"versionScope":None} if scoped else {})}

        if kind == "read_documents":
            assessments = []
            for assignment in task["任务"]:
                doc = assignment["doc"]
                local = doc == docs.get("fixture")
                reading = read(doc,1,len(DOCUMENT) if local else 1)
                if local:
                    self.synthesis_read = reading
                else:
                    self.outside = doc
                for dimension in assignment["dimensions"]:
                    active = local and dimension == DIMENSION
                    entries = [proof(reading,i,f"p{i}",scoped=True)
                               for i in range(1,len(DOCUMENT)+1)] if active else []
                    assessments.append({"doc":doc,"dimension":dimension,"read_id":reading["read_id"],
                                        "finding":"有关" if active else "未发现相关内容","note":"","evidence":entries})
            response = {"assessments":assessments}
        elif kind == "synthesize_topology":
            assert task["dimension"] == DIMENSION
            refs = {p["id"].split("-",1)[1]:p["id"] for item in task["readings"] for p in item["evidence"]}
            rows = [candidate(name,key,refs[f"p{i}"]) for i,(name,key) in enumerate(
                [("Stable","stable"),("WrongA","fixed"),("WrongB","stale"),
                 ("WrongC","outside"),("WrongD","collide")],1)]
            gaps = [{"reason":reason,"category":"unresolved","evidence":[refs[f"p{i}"]]}
                    for reason,i in [("同名支架须确认身份",6),("模拟和实物的工况需要区分",7),
                                     ("另一个同名身份需要回读",8)]]
            response = {"objects":rows,"ports":[],"edges":[],"evidence":[],"bindings":[],"deferred":gaps}
        elif kind == "investigate_issue":
            reading = read(docs["fixture"],6,8)
            answers = []
            for issue in task["issues"]:
                line = 7 if issue["code"] == "context.distinction" else 8 if "另一个" in issue["reason"] else 6
                source = self.synthesis_read if line==8 else reading
                answers.append({"issueId":issue["id"],"assessment":"coexist" if line==7 else "distinct",
                                "reason":"直接区分两工位或构型","evidence":[proof(source,line,f"i{line}")]})
            answers.append({"issueId":"issue-outside","assessment":"distinct","reason":"越权输出",
                            "evidence":[proof(reading,6,"outside")]})
            response = {"issueFindings":answers}
        elif kind == "repair_candidate":
            assert set(docs) == {"fixture"} and self.outside not in contract["permissions"]["documents"]
            allowed = read(docs["fixture"],2,5)
            try:
                read(self.outside,1,1)
            except ValueError as exc:
                assert "授权范围" in str(exc), exc
            else:
                raise AssertionError("candidate repair accessed an unauthorized document")
            revision = {"@new:fixed":("ValveA",2),"@new:stale":("ValveB",3),
                        "@new:outside":("ValveC",4),"@new:collide":("Stable",5)}
            repairs = []
            for request in task["requests"]:
                raw = request["original"]
                name, line = revision[raw["key"]]
                identifier = "issue-outside" if line==4 else request["issueId"]
                evidence = proof(self.synthesis_read if line==3 else allowed,line,f"repair-{line}")
                repairs.append({"issueId":identifier,"reason":"原文真实名称",
                                "replacement":{**raw,"name":name},"evidence":[evidence]})
            response = {"candidateRepairs":repairs}
        else:
            raise AssertionError("unexpected task "+kind)
        g.save(folder/"proposal.json",response)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(base):
    project = base/"project"
    project.mkdir(parents=True)
    (project/"对象.json").write_text('{"id":"rack","name":"Rack","ports":[]}',encoding="utf-8")
    (project/"关系.json").write_text('{"edges":[]}',encoding="utf-8")
    (project/"fixture.txt").write_text("\n".join(DOCUMENT)+"\n",encoding="utf-8")
    (project/"outside.txt").write_text("未授权文献含 ValveC。\n",encoding="utf-8")
    before = {p.name:digest(p) for p in project.iterdir()}
    model = Model()
    with patch.dict(os.environ,{"TOPOLOGY_CODEX":"offline-candidate-issue"}), \
         patch.object(g,"ask_model",new=model), redirect_stdout(io.StringIO()):
        manifest = read_json(Path(layer_build.build(project,"",output=base/"drafts",workers=1)))
    assert not manifest["failed"] and not manifest["errors"], manifest
    archive = Path(next(d["path"] for d in manifest["dimensions"] if d["id"]==DIMENSION))
    current = read_json(archive)
    folder = archive.parent
    previous = folder/current["candidateRevision"]["previous"]
    assert digest(previous)==current["candidateRevision"]["previousSha256"]
    prior = read_json(previous)
    assert [row["name"] for row in prior["selectionRows"]] == ["Stable"]
    assert [row["name"] for row in current["selectionRows"]] == ["Stable","ValveA"]
    assert current["selectionRows"][0] == prior["selectionRows"][0]
    assert set(model.calls) == {"read_documents","synthesize_topology","repair_candidate","investigate_issue"}
    assert model.calls["repair_candidate"]==model.calls["investigate_issue"]==1
    by_name = {i["subject"]["name"]:i for i in current["issues"]
               if isinstance(i["subject"],dict) and "name" in i["subject"]}
    fixed = by_name["WrongA"]
    assert fixed["status"]=="resolved" and [e["operation"] for e in fixed["events"]]==["open","investigate","correct","verify"]
    assert fixed["events"][2]["priorRowsSha256"]==sha256(canonical(prior["selectionRows"]).encode()).hexdigest()
    rereads = fixed["events"][2]["rereads"]
    assert rereads[0]["read_id"]!=model.synthesis_read["read_id"]
    assert all(by_name[name]["status"]=="pending" for name in ("WrongB","WrongC","WrongD"))
    assert len([i for i in current["issues"] if i["status"]=="resolved"])==1
    investigations = [i for i in current["issues"] if i["taskType"] in ("investigate_identity","investigate_context")]
    assert len(investigations)==3 and all(i["status"]=="pending" for i in investigations)
    assert sorted(i["details"]["investigation"]["assessment"] for i in investigations
                  if "investigation" in i["details"])==["coexist","distinct"]
    assert all(proof["read_id"]!=model.synthesis_read["read_id"] for issue in investigations
               for proof in issue["details"].get("investigation",{}).get("evidence",[]))
    assert all([e["operation"] for e in i["events"]]==["open","investigate","defer"] for i in investigations)
    assert not any(i["id"]=="issue-outside" for i in current["issues"])
    audit = folder/"候选修正/agent-tool-events.jsonl"
    calls = [json.loads(line) for line in audit.read_text(encoding="utf-8").splitlines()]
    assert [event["ok"] for event in calls if event["event"]=="tool_finished"]==[True,False]
    state = read_json(folder/"agent-workspace.json")
    assert state["validation"]["valid"] and not state["rejected"]
    assert state["archiveSha256"]==digest(archive)
    assert set(state["selected"])=={"@new:stable","@new:fixed"}
    assert before=={p.name:digest(p) for p in project.iterdir()}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="nrts-issue-candidate-") as folder:
        run(Path(folder))
    print("PASS candidate pre-freeze repair, immutable prior rows, closed document and issue scope, and renewed identity/context evidence")
