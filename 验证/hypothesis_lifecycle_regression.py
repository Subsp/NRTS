"""Exercise lifecycle transitions through the same Core transaction as release maintenance."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil

from hypothesis_core_driver import CoreDriver, cite, compile_driver, patch_revision, propose, scoped
from hypothesis_revision_regression import preserved_bytes, verify_revision_fingerprint
from knowledge_b2_regression import project_ref
from knowledge_core_regression import KnowledgeClient, KnowledgeError, Session, failed, fixture, read


def identity_proposition(predicate="identity.same_entity"):
    return {"subjectRef":project_ref("a"),"predicate":{"id":predicate,"version":1},"objectRef":project_ref("b"),"qualifiers":{},
            "scope":{"projectScope":"fixture","engineeringStage":"designed","designSnapshotRefs":[],
                     "conditions":[],"configuration":{"state":"unknown"}}}


def status(s,view):
    args=scoped(view)
    return s.read("hypothesis.get",{"id":args.pop("hypothesisId"),**args})


def lifecycle(core,action,view,**extra):
    return core.write("hypothesis."+action,cite(view)|{"reason":"Exercise the exact lifecycle transition."}|extra)


def run(work,previous):
    work.mkdir(parents=True,exist_ok=False); project,_,_=fixture(work)
    runner=compile_driver(work/"runner")
    with KnowledgeClient(project,work/"audit") as client:
        s=Session(client);core=CoreDriver(runner,project,s)
        a=propose(core,"identity_mapping","identity_ambiguity",identity_proposition(),anchor=project_ref("a"))
        issue=s.read("issue.get",{"id":a["hypothesis"]["issueId"]})
        b=propose(core,"identity_mapping","identity_ambiguity",identity_proposition("identity.distinct_project_records"),issue=issue)
        issue=s.read("issue.get",{"id":a["hypothesis"]["issueId"]})
        unrelated=propose(core,"identity_mapping","identity_ambiguity",identity_proposition(),anchor=project_ref("b"))
        failed("hypothesis.unauthorized",lambda:s.write("hypothesis.activate",cite(a)|{"reason":"No public authority"}))
        failed("knowledge.schema",lambda:core.write("hypothesis.withdraw",cite(a)))
        failed("knowledge.schema",lambda:core.write("hypothesis.activate",cite(a)|{"reason":"Try a verdict.","verdict":"supported"}))
        failed("hypothesis.transition_invalid",lambda:lifecycle(core,"supersede",a,successorHypothesisId=b["hypothesis"]["hypothesisId"]))

        args=cite(a)|{"reason":"Start this investigation."}
        basis=client.call("project.snapshot")
        failed("knowledge.io",lambda:core.call("hypothesis.activate",args,basis=basis,key="fault-activate",fault=True))
        assert status(s,a)==a and client.call("project.snapshot")["knowledgeSequence"]==basis["knowledgeSequence"]
        active=core.call("hypothesis.activate",args,basis=basis,key="fault-activate")
        assert core.call("hypothesis.activate",args,basis=basis,key="fault-activate")==active
        a=active["value"]
        assert a["lifecycle"]=="active" and a["hypothesisSequence"]==2 and len(a["revisionHistory"])==1
        assert active["knowledgeSequence"]==basis["knowledgeSequence"]+1
        failed("hypothesis.successor_invalid",lambda:lifecycle(core,"supersede",a,successorHypothesisId=a["hypothesis"]["hypothesisId"]))
        failed("hypothesis.successor_invalid",lambda:lifecycle(core,"supersede",a,successorHypothesisId=unrelated["hypothesis"]["hypothesisId"]))
        failed("reference.not_found",lambda:lifecycle(core,"supersede",a,successorHypothesisId="8"*64))

        basis=client.call("project.snapshot");activate=cite(b)|{"reason":"Prepare a controlled race."}
        def compete(index):
            try:
                return core.call("hypothesis.activate",activate,basis=basis,key=f"parallel-{index}")["value"],"accepted"
            except KnowledgeError as error:
                return None,error.code
        with ThreadPoolExecutor(max_workers=2) as pool:
            race=list(pool.map(compete,range(2)))
        assert sorted(code for _,code in race)==["accepted","knowledge.version_conflict"]
        b=next(value for value,_ in race if value)
        failed("hypothesis.sequence_conflict",lambda:lifecycle(core,"withdraw",b|{"hypothesisSequence":1}))
        replaced=lifecycle(core,"supersede",b,successorHypothesisId=a["hypothesis"]["hypothesisId"])
        assert replaced["lifecycle"]=="superseded" and replaced["hypothesisSequence"]==3
        failed("hypothesis.successor_cycle",lambda:lifecycle(core,"supersede",a,successorHypothesisId=b["hypothesis"]["hypothesisId"]))
        failed("hypothesis.lifecycle_closed",lambda:core.write("hypothesis.revise",patch_revision(replaced,"Terminal revision.")))
        failed("hypothesis.transition_invalid",lambda:lifecycle(core,"activate",replaced))

        withdrawn=lifecycle(core,"withdraw",a)
        proposed_withdrawn=lifecycle(core,"withdraw",unrelated)
        assert withdrawn["lifecycle"]==proposed_withdrawn["lifecycle"]=="withdrawn"
        failed("hypothesis.transition_invalid",lambda:lifecycle(core,"activate",withdrawn))
        query=scoped(replaced);page=s.read("hypothesis.events.list",query)
        assert [e["eventType"] for e in page["items"]]==["opened","activated","superseded"]
        failed("reference.cross_project",lambda:s.read("hypothesis.events.list",query|{"scope":"a"}))
        assert s.read("issue.get",{"id":issue["issueId"]})==issue

    old=work/"old";shutil.copytree(previous/"old",old);history=preserved_bytes(old)
    old_id=read(previous/"results.json")["v4"]["hypothesisId"]
    with KnowledgeClient(old,work/"old-audit") as client:
        s=Session(client);core=CoreDriver(runner,old,s)
        view=s.read("hypothesis.get",{"scope":"fixture","id":old_id})
        assert {r["schemaVersion"] for r in view["revisionHistory"]}=={3,4,5}
        for revision in view["revisionHistory"]:
            verify_revision_fingerprint(revision)
        changed=lifecycle(core,"activate",view)
        assert changed["revisionHistory"]==view["revisionHistory"]
    after=preserved_bytes(old)
    assert all(after.get(path)==digest for path,digest in history.items())
    return {"transitions":"PASS","successorAndCycle":"PASS","scope":"PASS","sequencesAndConcurrentCAS":"PASS",
            "publicationAndReplay":"PASS","separateIssueAndRevision":"PASS","mixedHistoryFiles":len(history)}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,required=True)
    parser.add_argument("--previous",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(run(args.work.resolve(),args.previous.resolve())))
