import argparse
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from dependency_regression import ref
from hypothesis_core_driver import CoreDriver, compile_driver
from knowledge_b2_regression import project_ref, read_registration, source_read, statement
from knowledge_core_regression import CONTRACT_HASH, KnowledgeClient, Session, fixture, save


def run(work):
    work.mkdir(parents=True,exist_ok=False)
    project,_,_=fixture(work);runner=compile_driver(work/"runner")
    with KnowledgeClient(project,work/"audit") as client:
        s=Session(client);core=CoreDriver(runner,project,s)
        captured=s.write("evidence.register",read_registration(source_read(s,"doc-1")))
        evidence_id=captured["evidenceId"]
        claim=s.write("claim.propose",statement(s,"identity.same_entity",project_ref("a"),project_ref("b"))|{
            "evidenceLinks":[{"evidenceId":evidence_id,"role":"supports","obligation":"identity_correspondence"}]})
        args={"claimId":claim["claim"]["claimId"],"revisionId":claim["head"]["claimRevisionId"]}
        batch=core.fixture("fixture-dependency-batch",args)
        assert batch["recordCount"]==1000
        clock=perf_counter();rebuild=core.call("dependency.rebuild",{"scope":"fixture"});rebuild_seconds=perf_counter()-clock
        assert rebuild["value"]["nodeCount"]>1000
        probe=core.fixture("dependency-measure",{"protocolVersion":1,"operation":"dependency.affected",
            "arguments":{"scope":"fixture","changedRefs":[ref("Evidence",evidence_id)],"maxDepth":30,"maxNodes":1500},
            "audit":{"runId":"dependency-scale","toolInvocationId":uuid4().hex,"toolVersion":"knowledge/1",
                     "toolRegistryVersion":"knowledge/1","toolSchemaHash":CONTRACT_HASH}})
        result=probe.pop("response");assert result["ok"],result
        value=result["result"]["value"]
        assert value["complete"] and value["nodeCount"]>=500 and any(len(p["path"])>=20 for p in value["paths"])
        cycle=core.fixture("fixture-dependency-batch",args|{"cycle":True})
        invalid=s.read("dependency.closure",{"scope":"fixture","recordRef":ref("ClaimRevision",cycle["lastRevisionId"]),"purpose":"current_validation"})
        assert not invalid["complete"] and "hard_dependency_cycle" in invalid["reasonCodes"] and "dependencyClosureFingerprint" not in invalid
        future=core.fixture("fixture-dependency-batch",args|{"future":True})
        guarded=s.read("dependency.closure",{"scope":"fixture","recordRef":ref("ClaimRevision",future["firstRevisionId"]),"purpose":"current_validation"})
        assert not guarded["complete"] and guarded["eligibility"]=="blocked" and guarded["reasonCodes"]==["unsupported"]
        assert "dependencyClosureFingerprint" not in guarded
    return {"scale":"PASS","D04-hard-cycle":"PASS","records":batch["recordCount"],"nodes":rebuild["value"]["nodeCount"],
        "edges":rebuild["value"]["edgeCount"],"visited":value["nodeCount"],"sourceReads":value["sourceReadCount"],
        "rebuildSecondsIncludingProcessAndPipe":round(rebuild_seconds,3),**probe}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--work",type=Path,required=True)
    work=p.parse_args().work.resolve();results=run(work);save(work/"results.json",results);print(json.dumps(results))
