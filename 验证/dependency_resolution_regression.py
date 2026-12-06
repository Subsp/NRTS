import argparse
import json
from pathlib import Path
import shutil

from dependency_regression import ref
from hypothesis_core_driver import CoreDriver, compile_driver
from hypothesis_revision_regression import preserved_bytes
from knowledge_core_regression import KnowledgeClient, Session, official, read, save


def run(work, previous):
    work.mkdir(parents=True,exist_ok=False)
    project=work/"project";shutil.copytree(previous,project);original=official(project);immutable=preserved_bytes(project)
    paths=project/".nrts/knowledge/v1/records/issue-events"
    issue_id=next(r["issueId"] for f in paths.glob("*.json") if (r:=read(f)["data"])["toStatus"]=="resolved" and r["resolutionRefs"])
    source=next(project.glob("*.epro2"));contents=source.read_bytes();runner=compile_driver(work/"runner")
    with KnowledgeClient(project,work/"audit") as client:
        s=Session(client);core=CoreDriver(runner,project,s);old=s.read("issue.get",{"id":issue_id})
        args={"scope":"fixture","recordRefs":[ref("Issue",issue_id)]}
        preview=s.read("knowledge.maintenance.preview",args)
        assert next(r for r in preview["items"] if r["ref"]["id"]==issue_id)["resolutionCurrentness"]=="current"
        try:
            source.write_bytes(contents+b"\n")
            changed=core.call("knowledge.maintenance.refresh",args)["value"]
            still=s.read("issue.get",{"id":issue_id})
            assert still==old and still["status"]=="resolved"
            assert next(r for r in changed["items"] if r["ref"]["id"]==issue_id)["resolutionCurrentness"]=="stale"
            assert any(i["issueType"]=="dependency_stale" and i["action"]=="opened" for i in changed["issues"])
        finally:
            source.write_bytes(contents)
    assert official(project)==original and all(preserved_bytes(project)[k]==v for k,v in immutable.items())
    result={"D14":"PASS","originalIssueId":issue_id,"maintenance":changed};save(work/"results.json",result)
    print(json.dumps({"D14":"PASS"}))


if __name__=="__main__":
    p=argparse.ArgumentParser(description="Check historical issue resolution against current proof.")
    p.add_argument("--work",type=Path,required=True);p.add_argument("--previous",type=Path,required=True)
    a=p.parse_args();run(a.work.resolve(),a.previous.resolve())
