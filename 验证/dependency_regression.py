"""Exercise the typed dependency index through the released client and trusted test driver."""
import argparse
import json
from pathlib import Path

from hypothesis_core_driver import CoreDriver, compile_driver
from hypothesis_revision_regression import identity, preserved_bytes
from knowledge_b2_regression import project_ref, read_registration, source_read, statement
from knowledge_core_regression import KnowledgeClient, Session, failed, fixture, official, read, save


def ref(kind, id):
    return {"kind":kind,"id":id}


def run_index(work):
    work.mkdir(parents=True,exist_ok=False)
    project,source,_=fixture(work)
    runner=compile_driver(work/"runner")
    original=official(project)
    with KnowledgeClient(project,work/"audit") as client:
        s=Session(client);core=CoreDriver(runner,project,s)
        e=s.write("evidence.register",read_registration(source_read(s,"doc-1")))
        v=e["verification"];eid=e["evidenceId"]
        q={"scope":"fixture","recordRef":ref("EvidenceVerification",v["verificationId"])}
        direct=s.read("dependency.direct",q)
        assert any(edge["sourceField"]=="evidenceId" and edge["dependsOnRef"]["id"]==eid for edge in direct["items"])
        assert direct["complete"] and all(edge["dependentRef"]["kind"]=="EvidenceVerification" for edge in direct["items"])
        failed("reference.not_found",lambda:s.read("dependency.direct",q|{"scope":"a"}))
        failed("reference.fingerprint_mismatch",lambda:s.read("dependency.direct",q|{"recordRef":q["recordRef"]|{"fingerprint":"0"*64}}))
        failed("reference.not_found",lambda:s.read("dependency.direct",q|{"recordRef":ref("EvidenceVerification","0"*64)}))
        current=s.read("dependency.closure",q|{"purpose":"current_validation"})
        historical=s.read("dependency.closure",q|{"purpose":"historical"})
        assert current["complete"] and current["sourceReadCount"]==1
        for mode,receipt,field in [("NRTS.DependencyClosure/1",current,"dependencyClosureFingerprint"),
                                  ("NRTS.HistoricalDependencyClosure/1",historical,"historicalClosureFingerprint")]:
            assert receipt[field]==identity(mode,receipt["manifest"])
        assert historical["manifest"]["selections"]==[]
        partial=s.read("dependency.closure",q|{"purpose":"current_validation","maxNodes":1})
        assert not partial["complete"] and "max_nodes" in partial["reasonCodes"] and "dependencyClosureFingerprint" not in partial
        trace=s.read("dependency.trace",q|{"limit":1})
        assert len(trace["items"])==1 and trace["nextOffset"]==1
        assert s.read("dependency.trace",{"ref":v["verificationId"]})["total"]>0
        inv=s.read("dependency.affected",{"scope":"fixture","changedRefs":[ref("Evidence",eid)]})
        assert any(row["recordRef"]["id"]==v["verificationId"] and row["path"] for row in inv["paths"])
        history=preserved_bytes(project);before=client.call("project.snapshot")
        failed("issue.unauthorized",lambda:s.write("dependency.rebuild",{"scope":"fixture"}))
        receipt=core.call("dependency.rebuild",{"scope":"fixture"})
        assert receipt["knowledgeSequence"]==before["knowledgeSequence"]
        index=project/".nrts/knowledge/v1/indexes/typed-dependencies.json"
        checksum=index.read_bytes(); index.unlink()
        core.call("dependency.rebuild",{"scope":"fixture"})
        assert index.read_bytes()==checksum
        after=preserved_bytes(project)
        assert all(after[k]==val for k,val in history.items())
        assert official(project)==original
    save(work/"dependency-vectors.json",{"historical":historical,"current":current})
    return {"D01":"PASS","D02":"PASS","D04-reference":"PASS","D05":"PASS","D18":"PASS","D19-prefix":"PASS","D22-rebuild":"PASS"}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(run_index(args.work.resolve())))
