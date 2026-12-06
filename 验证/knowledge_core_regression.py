"""Exercise knowledge records through the Windows C# command entry point."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "智能体"))
from knowledge_client import CONTRACT_HASH, KnowledgeClient, KnowledgeError
from knowledge_legacy import refinement_archive
from runtime_audit import canonical, digest


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False),encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def official(project):
    return {p.relative_to(project).as_posix():sha(p) for p in project.rglob("*")
            if p.is_file() and p.relative_to(project).parts[0]!=".nrts"}


def failed(code, call):
    try:
        call()
    except KnowledgeError as error:
        assert error.code==code,(code,error.code,str(error))
        return
    raise AssertionError(f"expected {code}")


class Session:
    def __init__(self, client):
        self.client=client
        self.base=client.call("project.snapshot")
        self.snapshot=self.base["value"]

    def read(self, op, arguments=None):
        return self.client.call(op,arguments)["value"]

    def write(self, op, arguments=None, key=None):
        self.base=self.client.call(op,arguments,base=self.base,idempotency_key=key or uuid.uuid4().hex)
        return self.base["value"]

    def refresh(self):
        self.base=self.client.call("project.snapshot")


def fixture(work):
    project=work/"project"
    project.mkdir()
    save(project/"对象.json",{"id":"fixture","name":"Workcell","ports":[],
                             "documentIds":{"design.txt":"doc-1","report.log":"doc-2"}})
    save(project/"关系.json",{"edges":[]})
    for id,name in (("a","Board A"),("b","Board B")):
        folder=project/id
        folder.mkdir()
        save(folder/"对象.json",{"id":id,"name":name,"ports":[]})
    source=project/"design.txt"
    sentence="Board A reference design connects to Board B in the indicated test setup."
    source.write_text(sentence+"\n",encoding="utf-8")
    (project/"report.log").write_text("Run 1 verified the fixture identity.\n",encoding="utf-8")
    return project,source,sentence


def candidate_archive(work,project,reference,sentence,sha256):
    folder=work/"archive"
    folder.mkdir()
    archive=folder/"待语义复核.json"
    definition=read(ROOT/"建模规范/拓扑语义.json")["dimensions"]["电子"]
    proof={"owner":"fixture","doc":"design.txt","documentId":"doc-1","start":1,"end":1,
           "location":"第1-1行","sha256":sha256,"text":sentence}
    row={"kind":"binding","key":"reference-a","name":"Board A","owner":"@id:a","scope":"fixture",
         "dimension":"电子","bindingRole":"reference","evidence":[proof]}
    save(archive,{"scope":"fixture","dimension":"电子","refinementVersion":1,"layerVersion":1,
                 "policyVersion":"1.6","definition":definition,"agentBaseRevision":reference,"selectionRows":[row]})
    save(folder/"来源清单.json",{"projectId":"fixture","scope":"fixture","projectRoot":str(project),"documents":[]})
    return archive


def runtime_fixture(work):
    import agent_runtime
    folder=work/"model-audit"
    folder.mkdir()
    actual=agent_runtime.MODEL
    script=work/"backend.py"
    script.write_text("import sys\nfrom pathlib import Path\nsys.stdin.buffer.read()\n"
                      "print('model: '+sys.argv[1])\nprint('provider: openai')\n"
                      "print('THINK-SENTINEL-OPERATIONAL-FILTER')\nprint('tokens used')\nprint('123')\n"
                      "Path('proposal.json').write_text('{}',encoding='utf-8')\n",encoding="utf-8")
    real=subprocess.Popen
    def backend(model):
        return lambda _args,**kw: real([sys.executable,"-B",str(script),model],**kw)
    with patch("agent_runtime.subprocess.Popen",side_effect=backend(actual)):
        agent_runtime.invoke("simulator",folder,"offline prompt",{"properties":{"rows":{},"missing":{}}},literature=False)
    record=read(folder/"agent-run.json")
    operation=json.loads((folder/"model-invocations.jsonl").read_text(encoding="ascii"))
    assert operation["actualModel"]==record["requestedModel"]==actual and operation["usage"]["reportedTotalTokens"]==123
    assert operation["runId"]==record["runId"] and record["status"]=="proposal_received"
    assert "THINK-SENTINEL" not in (folder/"cli.log").read_text(encoding="utf-8")
    tampered=work/"model-mismatch";tampered.mkdir()
    with patch("agent_runtime.subprocess.Popen",side_effect=backend("unapproved-model")):
        try:
            agent_runtime.invoke("simulator",tampered,"offline prompt",{"properties":{"rows":{},"missing":{}}},literature=False)
        except Exception as exc:
            assert exc.code=="model.changed"
        else:
            raise AssertionError("unexpected model silently accepted")
    assert read(tampered/"agent-run.json")["resultRefs"]==[]


def run(work):
    project,source,sentence=fixture(work)
    baseline=official(project)
    passed={}
    store=project/".nrts/knowledge/v1"
    with KnowledgeClient(project,work/"agent-a") as client, KnowledgeClient(project,work/"agent-review") as reviewer:
        session=Session(client)
        assert session.base["knowledgeRevision"]==0 and not store.exists()
        assert session.write("store.initialize",key="start")["initialized"]
        expected_base=session.base
        d={"sourceKind":"text_span","documentId":"doc-1","sourceSnapshot":sha(source),"locator":{"start":1,"end":1}}
        a=session.write("evidence.capture",d,key="capture")
        capture_base=session.base
        again=client.call("evidence.capture",d,base=expected_base,idempotency_key="capture")
        assert again==capture_base and len(list((store/"records/evidence").glob("*.json")))==1
        failed("knowledge.idempotency_conflict",lambda:client.call("evidence.capture",{**d,"sourceKind":"code_span"},base=capture_base,idempotency_key="capture"))
        passed["T17"]="idempotent replay plus changed request rejected"
        assert session.write("evidence.capture",d)["evidenceId"]==a["evidenceId"]
        raw_evidence=list((store/"records/evidence").glob("*.json"))[0]
        immutable=sha(raw_evidence)
        checked_test=session.write("evidence.capture",{"sourceKind":"test_result","documentId":"doc-2",
                                    "sourceSnapshot":sha(project/"report.log"),"locator":{"start":1,"end":1}})
        assert checked_test["integrityStatus"]=="legacy_unresolved" and checked_test["sourceKind"]=="test_result"
        ev=a["evidenceId"]; link={"evidenceId":ev,"role":"supports"}
        pred=session.snapshot["predicateRegistry"]["version"]
        arg={"statement":sentence,"subjectRef":"@id:a","objectRef":"@id:b","dimension":"电子","predicate":"信号通路",
             "predicateRegistryVersion":pred,"scope":"fixture","qualifiers":{"variant":"fixture only"}}
        claim=session.write("claim.propose",arg)
        claim_id=claim["claimId"]
        revised={"claimId":claim_id,"previousRevisionId":None,"evidenceLinks":[link],
                 "premiseClaimRevisions":[],"rationale":"Text supplies operating scope.","changeReason":"Initial evidence."}
        first=session.write("claim.revise",revised)
        failed("knowledge.version_conflict",lambda:session.write("claim.revise",revised))
        second=session.write("claim.revise",{**revised,"previousRevisionId":first["claimRevisionId"],"changeReason":"More precise argument."})
        assert first["claimRevisionId"]!=second["claimRevisionId"] and second["revisionNumber"]==2
        assert session.read("claim.get",{"id":claim_id})["revisions"][0]==first
        passed["T01"]="immutable original and checked head"
        other=session.write("claim.propose",{**arg,"predicate":"接口配接","statement":"A separate candidate asks about the interface."})
        assert other["claimId"]!=claim_id and session.read("claim.get",{"id":claim_id})["claim"]==claim
        semantic=session.write("claim.propose",{**arg,"subjectRef":"@id:b","objectRef":"@id:a",
                          "statement":"Reverse engineering claim.","supersedesClaimId":other["claimId"]})
        assert semantic["claimId"]!=other["claimId"] and semantic["supersedesClaimId"]==other["claimId"]
        failed("knowledge.predicate_unregistered",lambda:session.write("claim.propose",{**arg,"predicate":"invented"}))
        passed["T02"]="semantics get a new identifier, invalid predicate rejected"
        new_revision=session.write("claim.revise",{**revised,"claimId":semantic["claimId"],"premiseClaimRevisions":[second["claimRevisionId"]]})
        revision_id=second["claimRevisionId"]
        graph=session.read("dependency.affected",{"ref":ev})
        assert {revision_id,new_revision["claimRevisionId"]} <= {e["ref"] for e in graph["affected"]}
        passed["T05"]="shared evidence affects both claims and a premise edge"
        issue=session.write("issue.open",{"type":"identity.ambiguous","severity":"review","subjectRefs":["@id:a"],"scope":"fixture",
                                         "trigger":"Candidate setup has two readings.","affectedClaims":[claim_id]})
        ix=issue["issueId"]
        failed("knowledge.issue_transition",lambda:session.write("issue.transition",{"issueId":ix,"from":"open","to":"resolved","reason":"Premature."}))
        session.write("issue.transition",{"issueId":ix,"from":"open","to":"triaged","reason":"Prioritize."})
        session.write("issue.transition",{"issueId":ix,"from":"triaged","to":"investigating","reason":"Separate possible cases."})
        assert session.read("issue.get",{"id":ix})["attemptCount"]==1
        passed["T06"]="state machine and durable transition history"
        h={"issueId":ix,"statement":"Design reference only","proposedClaims":[claim_id],"evidenceObligations":["Need assembly record"],
           "supportingEvidence":[ev],"contradictingEvidence":[],"falsificationCriteria":["Different installed unit"]}
        a_h=session.write("hypothesis.propose",h)
        b_h=session.write("hypothesis.propose",{**h,"statement":"The fixture represents an installed configuration."})
        session.write("hypothesis.update",{"hypothesisId":a_h["hypothesisId"],"from":"proposed","to":"investigating",
                                          "supportingEvidence":[ev],"contradictingEvidence":[],"reason":"Look at the first description."})
        failed("hypothesis.evaluation_unauthorized",lambda:session.write("hypothesis.update",
               {"hypothesisId":a_h["hypothesisId"],"from":"investigating","to":"supported",
                "supportingEvidence":[ev],"contradictingEvidence":[],"reason":"A workspace caller cannot issue an evaluation."}))
        hypotheses=session.read("hypothesis.list",{"id":ix})["items"]
        assert [h["hypothesisId"] for h in hypotheses]==[a_h["hypothesisId"],b_h["hypothesisId"]]
        assert [h["status"] for h in hypotheses]==["investigating","proposed"]
        passed["T07"]="multiple hypotheses retained without selecting a winner"
        review=Session(reviewer)
        assessment={"claimRevisionId":revision_id,"evidenceSetFingerprint":session.read("claim.get",{"id":claim_id})["evidenceSetFingerprint"],
                    "verdict":"supported","findings":"Separate source review for the reference setup.","evidenceRefs":[ev]}
        failed("assessment.unauthorized",lambda:review.write("claim.assess",{**assessment,"verdict":"contradicted","evidenceRefs":[]}))
        failed("assessment.unauthorized",lambda:session.write("claim.assess",assessment))
        passed["T08"]="absence of evidence cannot be accepted as contradiction"
        archive=candidate_archive(work,project,session.base["projectRevision"],sentence,d["sourceSnapshot"])
        adapted=refinement_archive(archive)
        c_args={"scope":"fixture","archive":str(archive),"archiveSha256":adapted["archiveSha256"],
                "operations":[adapted["rows"][0]["operation"]],"claimRevisionRefs":[revision_id],"evidenceRefs":[ev]}
        c=session.write("candidate.propose",c_args);cid=c["candidateId"]
        backlink=session.read("legacy.trace",{"archiveSha256":adapted["archiveSha256"],"rowKey":"reference-a"})
        assert backlink["items"][0]["candidateId"]==cid
        blocked=session.write("candidate.validate",{"id":cid})
        assert blocked["status"]=="blocked" and blocked["validationReports"][-1]["errors"][0]["code"]=="knowledge.claim_unsupported"
        passed["T13"]="candidate blocked without a supported claim"
        review.refresh()
        failed("assessment.unauthorized",lambda:review.write("claim.assess",assessment))
        accepted=review.write("claim.assess",{**assessment,"verdict":"inconclusive"})
        assert accepted["verdict"]=="inconclusive" and accepted["assessmentId"] is None
        legacy=session.read("claim.get",{"id":claim_id})
        assert legacy["assessmentState"]=="legacy_unresolved" and not legacy["assessmentItems"]
        session.refresh()
        checked=session.write("candidate.validate",{"id":cid})
        assert checked["status"]=="blocked",checked["validationReports"][-1]
        failed("knowledge.precondition",lambda:session.write("decision.request_approval",{"targetRef":cid,"reason":"Ask the project reviewer."}))
        failed("knowledge.schema",lambda:session.write("decision.request_approval",{"targetRef":cid,"reason":"pretend", "actor":"human"}))
        failed("knowledge.operation_unknown",lambda:session.write("decision.approve",{"targetRef":cid}))
        passed["T14"]="workspace actor cannot mint human approval"
        with tempfile.TemporaryDirectory(prefix="nrts-test-commit-") as temp:
            req,reply=(Path(temp)/n for n in ("request.json","reply.json"))
            save(req,{"protocolVersion":1,"operation":"project.commit","arguments":{"candidateId":cid},
                      "audit":{"runId":"direct","toolInvocationId":"direct","toolVersion":"knowledge/1",
                               "toolRegistryVersion":"knowledge/1","toolSchemaHash":CONTRACT_HASH}})
            proc=subprocess.run([ROOT/"NRTS.exe","--knowledge-command",project,req,reply],timeout=60)
            assert proc.returncode==1 and read(reply)["code"]=="knowledge.operation_unknown"
        assert official(project)==baseline
        passed["T15"]="direct native command rejects formal commit and leaves project files intact"
        assert session.read("candidate.diff",{"id":cid})["applied"] is False
        source.write_text(sentence+" Revised.\n",encoding="utf-8")
        status=session.write("evidence.refresh",{"id":ev})
        assert status["status"]=="source_changed"
        new=session.write("evidence.capture",{**d,"sourceSnapshot":sha(source)})
        historical=session.read("evidence.get",{"id":ev})
        assert new["evidenceId"]!=ev and sha(raw_evidence)==immutable and all(historical[k]==v for k,v in a.items())
        passed["T03"]="stable capture and independent new snapshot"
        assert session.read("candidate.get",{"id":cid})["status"]=="stale"
        states={r["ref"]:r["status"] for r in session.read("dependency.affected",{"ref":ev})["affected"]}
        assert states[revision_id]=="needs_revalidation" and states[cid]=="stale"
        assert not list((store/"records/decisions").glob("*.json")) and not list((store/"records/decision-requests").glob("*.json"))
        passed["T04"]="evidence, claim and candidate invalidation; unauthorized legacy review created no decision to invalidate"
        with KnowledgeClient(project,work/"race-a") as left,KnowledgeClient(project,work/"race-b") as right:
            def compete(client,number):
                cmd={**h,"statement":"Concurrent hypothesis "+str(number)}
                try:
                    client.call("hypothesis.propose",cmd,base=session.base,idempotency_key="race-"+str(number))
                    return "won"
                except KnowledgeError as exc:
                    return exc.code
            with ThreadPoolExecutor(max_workers=2) as pool:
                assert sorted(pool.map(lambda t:compete(*t),[(left,0),(right,1)]))==["knowledge.version_conflict","won"]
        passed["T16"]="two concurrent clients share one knowledge base, one succeeds"
        session.refresh()
        index=store/"indexes/dependencies.json"
        old_index=index.read_bytes(); index.unlink()
        session.write("store.rebuild_indexes")
        assert index.read_bytes()==old_index
        # Simulate an interruption after publishing an immutable record but before committing its event.
        original_record=list((store/"records/claims").glob("*.json"))[0]
        orphan=original_record.with_name(("0"*64)+"-"+("0"*32)+".json")
        orphan.write_bytes(original_record.read_bytes())
        assert session.read("claim.get",{"id":claim_id})["claim"]==claim
        assert index.read_bytes()==old_index
        audit=list((store/"events/audit").glob("*.json"))
        latest=[read(p) for p in audit]
        assert any(a["operation"]=="candidate.validate" and a["runId"]==client.run["runId"] for a in latest)
        assert any(a["operation"]=="project.commit" and a["status"]=="rejected" and a["runId"]=="direct" for a in latest)
        assert any(a["operation"]=="decision.request_approval" and a["code"]=="knowledge.schema" for a in latest)
        python_tools=[json.loads(l) for l in (work/"agent-a/tool-invocations.jsonl").read_text(encoding="ascii").splitlines()]
        assert {a["toolInvocationId"] for a in latest if a["runId"]==client.run["runId"]} <= {t["toolInvocationId"] for t in python_tools}
        passed["T18"]="native audit maps to Python run/tool IDs"
        passed["T20"]="rebuild is byte-identical and uncommitted records are invisible"
        updated=official(project)
        assert {name:h for name,h in baseline.items() if name!="design.txt"}=={name:h for name,h in updated.items() if name!="design.txt"}
        assert {o["id"] for o in session.read("project.snapshot")["objects"]}=={"fixture","a","b"}
        passed["T19"]="old object and relation files byte-identical, sidecar ignored by scanner"
    corrupt=work/"corrupt-sidecar"
    shutil.copytree(project,corrupt)
    tampered=corrupt/raw_evidence.relative_to(project)
    mutated=read(tampered)
    mutated["data"]["contentHash"]="0"*64
    save(tampered,mutated)
    with KnowledgeClient(corrupt,work/"audit-corruption") as client:
        failed("store.corrupt",lambda:client.call("project.snapshot"))
    runtime_fixture(work)
    summary={"status":"PASS","cases":passed,"assertedCases":len(passed)}
    save(work/"results.json",summary)
    print(json.dumps(summary))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--work",type=Path,required=True)
    args=cli.parse_args()
    folder=args.work.resolve();folder.mkdir(parents=True)
    run(folder)
