"""Exercise source and committed-event propagation in isolated knowledge stores."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from dependency_regression import ref
from hypothesis_core_driver import CoreDriver, compile_driver, evidence_link, exact, patch_revision, propose, scoped
from hypothesis_evaluation_regression import evaluate
from hypothesis_lifecycle_regression import identity_proposition
from hypothesis_obligation_regression import obligation
from hypothesis_revision_regression import preserved_bytes
from knowledge_b2_regression import read_registration, source_read
from knowledge_core_regression import KnowledgeClient, KnowledgeError, Session, candidate_archive, failed, fixture, official, read, save
from knowledge_legacy import refinement_archive


def run(work):
    work.mkdir(parents=True,exist_ok=False); project,source,sentence=fixture(work)
    runner=compile_driver(work/"runner");original=official(project);result={}
    with KnowledgeClient(project,work/"audit") as client:
        s=Session(client);core=CoreDriver(runner,project,s)
        event=source_read(s,"doc-1");seed=s.write("evidence.register",read_registration(event))
        ev=seed["evidenceId"]
        second=s.write("evidence.register",read_registration(source_read(s,"doc-2")))
        v=seed["verification"];q={"scope":"fixture","recordRef":ref("EvidenceVerification",v["verificationId"])}
        control={"scope":"fixture","recordRef":ref("Evidence",second["evidenceId"]),"purpose":"current_validation"}
        control_fp=s.read("dependency.closure",control)["dependencyClosureFingerprint"]
        proposition=identity_proposition()
        claim=s.write("claim.propose",{"statement":{"subject":proposition["subjectRef"],"predicate":proposition["predicate"],
            "object":proposition["objectRef"],"qualifiers":{}},"scope":proposition["scope"],"evidenceLinks":[{"evidenceId":ev,
                "role":"supports","obligation":"identity_correspondence"}]})
        claim_id=claim["head"]["claimRevisionId"]
        evaluation=propose(core,"identity_mapping","identity_ambiguity",proposition)
        evaluation=core.write("hypothesis.revise",patch_revision(evaluation,"Software source provenance test.",evidenceLinks=[evidence_link(project,seed)],
            premiseClaimRevisionRefs=[exact("claim_revision",claim_id,claim["head"])],
            evidenceObligations=[obligation(requiredObservations={"contentHash":event["contentHash"]})]))
        e0=evaluate(core,evaluation,"inconclusive")["evaluation"]
        no_assessment=client.call("project.snapshot")["knowledgeSequence"]
        s.refresh();s.write("claim.assess",{"claimRevisionId":claim_id,"assessmentMethod":"deterministic_rule","policyId":"nrts-claim/2"})
        assessment_impact=s.read("knowledge.maintenance.preview",{"scope":"fixture","fromKnowledgeSequence":no_assessment})
        assert any(r["ref"]["id"]==e0["hypothesisEvaluationId"] and r["eligibility"]=="needs_revalidation" for r in assessment_impact["items"])
        association=s.read("dependency.trace",{"scope":"fixture","recordRef":ref("Issue",evaluation["hypothesis"]["issueId"]),"edgeKinds":["association"]})
        assert association["complete"] and any(edge["dependsOnRef"]["kind"]=="Hypothesis" for edge in association["items"])
        s.refresh()
        archive=candidate_archive(work,project,s.base["projectRevision"],sentence,event["sourceRef"]["sha256"])
        mapped=refinement_archive(archive)
        candidate=s.write("candidate.propose",{"scope":"fixture","archive":str(archive),"archiveSha256":mapped["archiveSha256"],
            "operations":[mapped["rows"][0]["operation"]],"claimRevisionRefs":[claim_id],"evidenceRefs":[ev]})
        cid=candidate["candidateId"]
        cq={"scope":"fixture","recordRef":ref("Candidate",cid),"purpose":"current_validation"}
        blocked=s.read("dependency.closure",cq)
        assert blocked["eligibility"]=="blocked" and "legacy_unresolved" in blocked["reasonCodes"] and "dependencyClosureFingerprint" not in blocked
        assert s.write("candidate.validate",{"id":cid})["status"]=="blocked"
        previous=preserved_bytes(project)
        baseline=client.call("project.snapshot")
        s.refresh();changed=s.write("evidence.verify",{"id":ev})
        observed=s.read("knowledge.maintenance.preview",{"scope":"fixture","fromKnowledgeSequence":baseline["knowledgeSequence"]})
        assert any(row["ref"]["id"]==claim_id for row in observed["items"])
        assert s.read("dependency.closure",control)["dependencyClosureFingerprint"]==control_fp
        eval_id=e0["hypothesisEvaluationId"]
        historical=s.read("dependency.closure",q|{"purpose":"historical"})["historicalClosureFingerprint"]

        choice={"scope":"fixture","artifactIds":["doc-1"]}
        expected=client.call("project.snapshot")
        failed("issue.unauthorized",lambda:s.write("knowledge.maintenance.refresh",choice))
        preview=s.read("knowledge.maintenance.preview",choice)
        assert preview["issues"]==[] and client.call("project.snapshot")["knowledgeSequence"]==expected["knowledgeSequence"]
        original_bytes=source.read_bytes()
        try:
            source.write_bytes(original_bytes+b"\nint regression_example;\n")
            preview=s.read("knowledge.maintenance.preview",choice)
            impacts={r["ref"]["id"]:r for r in preview["items"]}
            assert preview["changes"] and impacts[ev]["eligibility"]=="stale" and impacts[eval_id]["eligibility"]=="needs_revalidation" and impacts[cid]["eligibility"]=="blocked"
            assert impacts[eval_id]["verdict"]=="inconclusive" and second["evidenceId"] not in impacts
            assert s.read("dependency.closure",control)["dependencyClosureFingerprint"]==control_fp
            assert s.read("dependency.closure",q|{"purpose":"historical"})["historicalClosureFingerprint"]==historical
            before=client.call("project.snapshot")
            snapshot_bytes=source.read_bytes()
            failed("knowledge.version_conflict",lambda:core.call("knowledge.maintenance.refresh",choice,basis=before,key="source-race",fault="move-source-before-publication"))
            assert source.read_bytes()!=snapshot_bytes and client.call("project.snapshot")["knowledgeSequence"]==before["knowledgeSequence"]
            source.write_bytes(snapshot_bytes)
            failed("knowledge.io",lambda:core.call("knowledge.maintenance.refresh",choice,basis=before,key="failed-publish",fault=True))
            assert client.call("project.snapshot")["knowledgeSequence"]==before["knowledgeSequence"]
            assert all(r["action"]=="proposed" for r in s.read("knowledge.maintenance.preview",choice)["issues"])
            def competing(index):
                try:
                    return core.call("knowledge.maintenance.refresh",choice,basis=before,key=f"race-{index}")
                except KnowledgeError as error:
                    return error.code
            with ThreadPoolExecutor(max_workers=2) as pool:
                replies=list(pool.map(competing,range(2)))
            applied=next(r for r in replies if isinstance(r,dict))
            assert "knowledge.version_conflict" in replies and applied["knowledgeSequence"]==before["knowledgeSequence"]+1
            assert any(i["action"]=="opened" and i["issueType"]=="source_changed" for i in applied["value"]["issues"])
            repeat=core.call("knowledge.maintenance.refresh",choice)
            assert repeat["knowledgeSequence"]==applied["knowledgeSequence"] and repeat["eventRef"] is None
            assert all(i["action"]=="reused" for i in repeat["value"]["issues"])
            source.unlink()
            unknown=s.read("knowledge.maintenance.preview",choice)
            assert any(r["ref"]["id"]==ev and r["eligibility"]=="unavailable" for r in unknown["items"])
            assert any(r["issueType"]=="dependency_unavailable" for r in unknown["issues"])
            result={"sourceChange":preview,"sourceUnavailable":unknown,"applied":applied,"repeated":repeat,
                    "verificationEvent":observed,"newVerificationId":changed["verificationId"],"newAssessmentImpact":assessment_impact}
        finally:
            source.write_bytes(original_bytes)
        metadata=project/"对象.json"
        packet=metadata.read_bytes()
        try:
            save(metadata,read(metadata)|{"name":"Changed project metadata fixture"})
            assert s.read("dependency.closure",cq)["eligibility"]=="stale"
            assert s.read("candidate.get",{"id":cid})["status"]=="stale"
            assert s.read("dependency.closure",control)["dependencyClosureFingerprint"]==control_fp
        finally:
            metadata.write_bytes(packet)
        newest=core.write("hypothesis.revise",patch_revision(evaluation,"Change the precise revision head."))
        assert newest["head"]["hypothesisRevisionId"]!=evaluation["head"]["hypothesisRevisionId"]
        old=s.read("dependency.closure",{"scope":"fixture","recordRef":ref("HypothesisRevision",evaluation["head"]["hypothesisRevisionId"]),
            "purpose":"current_validation"})
        assert old["eligibility"]=="stale"
        assert s.read("hypothesis.evaluation.get",{"id":eval_id,"scope":"fixture"})["evaluation"]==e0
        preclaim=client.call("project.snapshot")["knowledgeSequence"]
        s.refresh()
        next_claim=s.write("claim.revise",{"claimId":claim["claim"]["claimId"],"expectedHeadRevisionId":claim_id,
            "evidenceLinks":claim["head"]["evidenceLinks"],"premiseClaimRevisionRefs":[],"rationale":"Refine the exact software premise.","changeReason":"New evidence basis"})
        assert next_claim["claimRevisionId"]!=claim_id
        revised=s.read("knowledge.maintenance.preview",{"scope":"fixture","fromKnowledgeSequence":preclaim})
        assert any(row["ref"]["id"]==eval_id for row in revised["items"]) and any(row["ref"]["id"]==cid for row in revised["items"])
        budget={"scope":"fixture","recordRefs":[ref("Evidence",ev)],"maxNodes":1}
        before_budget=client.call("project.snapshot")
        limited=core.call("knowledge.maintenance.refresh",budget,basis=before_budget,key="limited-budget")
        assert not limited["value"]["complete"] and any(i["issueType"]=="dependency_unavailable" and i["action"]=="opened" for i in limited["value"]["issues"])
        assert core.call("knowledge.maintenance.refresh",budget,basis=before_budget,key="limited-budget")==limited
        failed("knowledge.idempotency_conflict",lambda:core.call("knowledge.maintenance.refresh",budget|{"maxNodes":2},basis=before_budget,key="limited-budget"))
        assert core.call("knowledge.maintenance.refresh",budget)["knowledgeSequence"]==limited["knowledgeSequence"]
    assert official(project)==original
    current=preserved_bytes(project)
    assert all(current[path]==digest for path,digest in previous.items())
    save(work/"dependency-maintenance.json",result)
    return {"D03":"PASS","D06-verification-and-assessment":"PASS","D07":"PASS","D08":"PASS","D09-project":"PASS","D10":"PASS","D12":"PASS","D13":"PASS",
            "D15":"PASS","D16-publish":"PASS","D17-CAS-and-source-race":"PASS","D20-source-to-candidate":"PASS","D22-refresh":"PASS",
            "B3-19-claim-head":"PASS","B3-23-budget-issue":"PASS","B3-26-idempotency":"PASS"}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--work",type=Path,required=True)
    print(json.dumps(run(p.parse_args().work.resolve())))
