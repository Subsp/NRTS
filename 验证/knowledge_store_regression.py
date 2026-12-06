"""Check the B1 commit boundary using a disposable project and the native command."""
import argparse
import json
from pathlib import Path
import shutil
import stat
import subprocess
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from knowledge_core_regression import KnowledgeClient, ROOT, Session, candidate_archive, failed, fixture, official, read, save, sha
from knowledge_legacy import refinement_archive
from runtime_audit import digest


GROUPS={"evidence","evidence-reads","evidence-verifications","claims","assessments","issues","hypotheses","candidates",
        "decision-requests","decisions","project-commits","review-assignments","review-grants","review-runs","review-events","review-opinions",
        "issue-events","issue-legacy","hypothesis-revisions","hypothesis-events","hypothesis-evaluations",
        "candidate-identities-v2","candidate-revisions-v2","candidate-validations-v2","change-plans-v1","change-blobs-v1","archive-snapshots-v1",
        "decision-requests-v2","decisions-v2","decision-revocations-v2","project-commits-v2","authorization-consumptions-v1"}


def journal(store):
    return {f.name:sha(f) for f in (store/"events").glob("*.json")}


def raw_command(binary, root, out, contract, operation, args=None, base=None, key=None, actor="b1-regression"):
    token=uuid4().hex
    request=out/(token+"-in.json")
    receipt=out/(token+"-out.json")
    packet={"protocolVersion":1,"operation":operation,"arguments":args or {},
            "audit":{"runId":actor,"toolInvocationId":token,"toolVersion":"knowledge/1",
                     "toolRegistryVersion":"knowledge/1","toolSchemaHash":contract}}
    if base is not None:
        packet.update(expectedKnowledgeRevision=base["knowledgeRevision"],
                      expectedProjectRevision=base["projectRevision"],idempotencyKey=key)
    save(request,packet)
    p=subprocess.run([binary,"--knowledge-command",root,request,receipt],timeout=90)
    answer=read(receipt)
    assert p.returncode==(0 if answer["ok"] else 1),answer
    return answer


def clone(source, out):
    shutil.copytree(source,out)
    return out/".nrts/knowledge/v1"


def assert_store_compatibility(work, legacy_release):
    work.mkdir()
    project, file, sentence=fixture(work)
    old_binary=legacy_release/"NRTS.exe"
    active=digest(read(ROOT/"智能体/knowledge-contract.json"))
    old_contract=read(legacy_release/"智能体/knowledge-contract.json")
    prior=digest(old_contract)
    local=ROOT/"NRTS.exe"
    assert active!=prior
    old=raw_command(old_binary,project,work,prior,"project.snapshot")["result"]
    init=raw_command(old_binary,project,work,prior,"store.initialize",base=old,key="old-init")
    args={"documentId":"doc-1","sourceKind":"text_span","sourceSnapshot":sha(file),"locator":{"start":1,"end":1}}
    capture=raw_command(old_binary,project,work,prior,"evidence.capture",args,init["result"],"old-evidence")
    assert capture["ok"]
    store=project/".nrts/knowledge/v1"
    events=journal(store)
    old_record=next((store/"records/evidence").glob("*.json"))
    evidence_hash=sha(old_record)
    schema=store/"schemas/knowledge-contract.json"
    schema_hash=sha(schema)
    prior_manifest=read(store/"manifest.json")
    before=raw_command(local,project,work,active,"project.snapshot")["result"]
    assert before["knowledgeRevision"]==2
    assert before["value"]["knowledge"]["projectRevisionFingerprint"]==old["projectRevision"]
    assert raw_command(local,project,work,active,"evidence.capture",args,init["result"],"old-evidence")["result"]==capture["result"]
    next_args={"documentId":"doc-2","sourceKind":"test_result","sourceSnapshot":sha(project/"report.log"),
               "locator":{"start":1,"end":1}}
    added=raw_command(local,project,work,active,"evidence.capture",next_args,before,"b1-evidence")
    assert added["ok"] and added["result"]["knowledgeRevision"]==3,added
    assert sha(schema)==schema_hash and sha(old_record)==evidence_hash
    assert digest(read(store/"schemas"/("knowledge-contract-"+active+".json")))==active
    assert {k:journal(store)[k] for k in events}==events
    assert read(store/"manifest.json.bak")==prior_manifest
    # A separate fixture intentionally uses the old release to produce authentic
    # compatibility records. That release never receives the new schema.
    compatibility=work/"d"
    compatibility.mkdir()
    model,file,sentence=fixture(compatibility)
    context=raw_command(old_binary,model,compatibility,prior,"project.snapshot")["result"]
    baseline=official(model)

    def old_write(op, value, actor="b1-regression"):
        nonlocal context
        reply=raw_command(old_binary,model,compatibility,prior,op,value,context,uuid4().hex,actor)
        assert reply["ok"],reply
        context=reply["result"]
        return context["value"]

    if "claim.validate" in old_contract["x-operations"]:
        claim=old_write("claim.propose",{"statement":{"subject":{"kind":"project_object","id":"a"},
            "predicate":{"id":"system.implements","version":1},"object":{"kind":"project_object","id":"b"},"qualifiers":{}},
            "scope":{"projectScope":"fixture","engineeringStage":"designed","designSnapshotRefs":[],
                     "configuration":{"state":"unknown"},"conditions":[]}})
        revision=claim["head"]["claimRevisionId"]
        assessment=old_write("claim.assess",{"claimRevisionId":revision,"assessmentMethod":"deterministic_rule","policyId":"nrts-claim/2"})
        old_store=model/".nrts/knowledge/v1"
        originals={p:sha(p) for p in (old_store/"records").rglob("*.json")}
        original_events=journal(old_store)
        pinned=old_store/"schemas/knowledge-contract.json"
        pinned_digest=sha(pinned)
        with KnowledgeClient(model,compatibility/"new-client",local) as client:
            upgraded=Session(client)
            view=upgraded.read("claim.assessment.get",{"id":assessment["assessmentId"]})
            assert view["validity"]=="current" and all(view[key]==value for key,value in assessment.items())
            assert upgraded.read("review.summary.get",{"claimRevisionId":revision,"scope":"fixture"})["status"]=="not_reviewed"
            upgraded.write("evidence.capture",next_args)
        assert all(sha(p)==checksum for p,checksum in originals.items()) and sha(pinned)==pinned_digest
        assert {k:journal(old_store)[k] for k in original_events}==original_events
        assert official(model)==baseline
        return {"priorContract":prior,"activeContract":active,"existingEventsPreserved":len(events),
                "oldDeterministicAssessmentPreserved":True}

    rule=context["value"]["predicateRegistry"]["version"]
    evidence=old_write("evidence.capture",args)["evidenceId"]
    claim=old_write("claim.propose",{"statement":sentence,"subjectRef":"@id:a","objectRef":"@id:b",
        "dimension":"电子","predicate":"信号通路","predicateRegistryVersion":rule,"scope":"fixture","qualifiers":{}})
    claim_id=claim["claimId"]
    revision=old_write("claim.revise",{"claimId":claim_id,"previousRevisionId":None,"evidenceLinks":[{"evidenceId":evidence,"role":"supports"}],
        "premiseClaimRevisions":[],"rationale":"Historical basis","changeReason":"Initial revision"})["claimRevisionId"]
    current=raw_command(old_binary,model,compatibility,prior,"claim.get",{"id":claim_id})["result"]["value"]
    legacy=old_write("claim.assess",{"claimRevisionId":revision,"verdict":"supported",
        "evidenceSetFingerprint":current["evidenceSetFingerprint"],"evidenceRefs":[evidence],"findings":"Historical review"},"old-independent-run")
    archive=candidate_archive(compatibility,model,context["projectRevision"],sentence,args["sourceSnapshot"])
    frozen=refinement_archive(archive)
    candidate=old_write("candidate.propose",{"scope":"fixture","archive":str(archive),"archiveSha256":frozen["archiveSha256"],
        "operations":[frozen["rows"][0]["operation"]],"claimRevisionRefs":[revision],"evidenceRefs":[evidence]})["candidateId"]
    assert old_write("candidate.validate",{"id":candidate})["status"]=="validated"
    decision=old_write("decision.request_approval",{"targetRef":candidate,"reason":"Historical request only"})["decisionId"]
    original_store=model/".nrts/knowledge/v1"
    original_records={p:sha(p) for p in (original_store/"records").rglob("*.json")}
    with KnowledgeClient(model,compatibility/"b2-client",local) as client:
        upgraded=Session(client)
        assert upgraded.read("claim.assessment.get",{"id":legacy["assessmentId"]})["validity"]=="legacy_unresolved"
        old_evidence=upgraded.read("evidence.get",{"id":evidence})
        assert old_evidence["integrityStatus"]=="legacy_unresolved" and old_evidence["legacyIntegrityStatus"]=="verified"
        failed("knowledge.claim_unsupported",lambda:upgraded.write("decision.request_approval",{"targetRef":candidate,"reason":"No new approval transition"}))
        assert official(model)==baseline
        file.write_text(sentence+" Updated.\n",encoding="utf-8")
        upgraded.refresh()
        assert upgraded.write("evidence.refresh",{"id":evidence})["status"]=="source_changed"
        affected={item["ref"]:item["status"] for item in upgraded.read("dependency.affected",{"ref":evidence})["affected"]}
        assert affected[revision]=="needs_revalidation" and affected[candidate]=="stale" and affected[decision]=="blocked"
    assert all(sha(p)==hash_ for p,hash_ in original_records.items())
    return {"priorContract":prior,"activeContract":active,"existingEventsPreserved":len(events),
            "oldDecisionPreservedAndInvalidated":True}


def reject_junctions(work, links):
    target=links/"separate"
    marker=target/"unchanged.txt"
    expected=sha(marker)
    project=links/"site/project"
    junction=project/".nrts"
    alias=links/"alias"
    assert junction.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
    assert alias.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
    assert junction.resolve()==target and alias.resolve()==project
    contract=digest(read(ROOT/"智能体/knowledge-contract.json"))
    for path in (project,alias):
        result=raw_command(ROOT/"NRTS.exe",path,work,contract,"project.snapshot")
        assert not result["ok"] and result["code"]=="store.path",result
    assert list(target.iterdir())==[marker] and sha(marker)==expected


def run(work, legacy_release=None, junction_fixture=None):
    project, source, _=fixture(work)
    baseline=official(project)
    results={}
    with KnowledgeClient(project,work/"client") as client:
        session=Session(client)
        store=project/".nrts/knowledge/v1"
        assert not store.exists() and session.base["knowledgeRevision"]==0
        assert session.write("store.initialize",key="first")["initialized"]
        assert set(p.name for p in (store/"records").iterdir())==GROUPS
        assert all((store/name).is_dir() for name in ("events","indexes","schemas"))
        manifest=store/"manifest.json"
        index=store/"indexes/dependencies.json"
        initial=read(manifest)
        expected_project=session.base["projectRevision"]
        assert initial["projectRevisionFingerprint"]==expected_project and initial["knowledgeSequence"]==1
        results["layout_and_fingerprint"]="PASS"

        args={"sourceKind":"text_span","documentId":"doc-1","sourceSnapshot":sha(source),"locator":{"start":1,"end":1}}
        original_base=session.base
        proof=session.write("evidence.capture",args,key="known")
        assert read(manifest)["knowledgeSequence"]==2
        assert read(store/"manifest.json.bak")==initial
        assert read(store/"indexes/dependencies.json.bak")["knowledgeSequence"]==1
        assert read(store/"events/0000000000000002.json")["projectRevisionFingerprint"]==expected_project
        before=journal(store)
        reply=client.call("evidence.capture",args,base=original_base,idempotency_key="known")
        failed("knowledge.idempotency_conflict",lambda:client.call("evidence.capture",args,base=session.base,idempotency_key="known"))
        assert reply["value"]==proof and reply["knowledgeRevision"]==2 and journal(store)==before
        results["immutable_commit_and_idempotent_replay"]="PASS"

        # A derived manifest cannot be published over a directory. The event and
        # monotonically numbered transaction still commit, and recovery is explicit.
        last_manifest=read(manifest)
        manifest.unlink()
        manifest.mkdir()
        capture={"sourceKind":"test_result","documentId":"doc-2","sourceSnapshot":sha(project/"report.log"),
                 "locator":{"start":1,"end":1}}
        prior_base=session.base
        evidence=session.write("evidence.capture",capture,key="delayed-projection")
        assert session.base["knowledgeRevision"]==3
        assert read(store/"events/0000000000000003.json")["sequence"]==3
        audit=[read(f) for f in (store/"events/audit").glob("*.json")]
        assert any(a["operation"]=="evidence.capture" and a["status"]=="completed" and a.get("projectionRecoveryRequired") for a in audit)
        manifest.rmdir()
        replay=client.call("evidence.capture",capture,base=prior_base,idempotency_key="delayed-projection")
        assert replay["value"]==evidence and replay["knowledgeRevision"]==3
        assert not manifest.exists()
        committed=journal(store)
        current_index=index.read_bytes()
        index.unlink()
        manifest.write_text('{"interrupted"',encoding="ascii")
        session.write("store.rebuild_indexes",key="recover")
        assert session.base["knowledgeRevision"]==3 and journal(store)==committed
        assert index.read_bytes()==current_index
        assert read(manifest)["knowledgeSequence"]>last_manifest["knowledgeSequence"]
        assert read(manifest)["projectRevisionFingerprint"]==expected_project
        results["publication_failure_and_recovery"]="PASS"

        final_base=session.base
        with KnowledgeClient(project,work/"worker-1") as left,KnowledgeClient(project,work/"worker-2") as right:
            def write(pair):
                who,n=pair
                try:
                    who.call("evidence.capture",args,base=final_base,idempotency_key="race-"+str(n))
                    return "committed"
                except Exception as ex:
                    return ex.code
            with ThreadPoolExecutor(max_workers=2) as pool:
                assert sorted(pool.map(write,[(left,0),(right,1)]))==["committed","knowledge.version_conflict"]
        assert read(manifest)["knowledgeSequence"]==4
        results["unified_project_gate"]="PASS"
    assert official(project)==baseline

    # Removing the newest event must not make the history appear successfully rolled back.
    missing_project=work/"missing-event"
    missing=clone(project,missing_project)
    (missing/"events/0000000000000004.json").rename(missing/"last-event.held")
    with KnowledgeClient(missing_project,work/"missing-client") as client:
        failed("store.corrupt",lambda:client.call("project.snapshot"))
    results["published_watermark_detects_missing_tail"]="PASS"
    missing_record_project=work/"missing-record"
    missing_record=clone(project,missing_record_project)
    next((missing_record/"records/evidence").glob(proof["evidenceId"]+"-*.json")).rename(missing_record/"missing-record.held")
    with KnowledgeClient(missing_record_project,work/"missing-record-client") as client:
        failed("store.corrupt",lambda:client.call("project.snapshot"))
    results["committed_missing_record_refused"]="PASS"

    # Recompute the event checksum after introducing a malicious record route.
    corrupt_project=work/"bad-route"
    bad=clone(project,corrupt_project)
    entry=bad/"events/0000000000000002.json"
    data=read(entry)
    data["records"][0]["group"]="../../outside"
    del data["fingerprint"]
    data["fingerprint"]=digest(data)
    save(entry,data)
    with KnowledgeClient(corrupt_project,work/"bad-client") as client:
        failed("store.corrupt",lambda:client.call("project.snapshot"))
    results["forged_path_rejection"]="PASS"
    if junction_fixture:
        reject_junctions(work,junction_fixture)
        results["junction_rejection"]="PASS"
    compatible=assert_store_compatibility(work/"old-upgrade",legacy_release) if legacy_release else None
    if legacy_release:
        results["previous_3b_store_and_schema_preserved"]="PASS"
    summary={"status":"PASS","checks":results,"legacyStore":compatible}
    save(work/"results.json",summary)
    print(json.dumps(summary))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--work",required=True,type=Path)
    cli.add_argument("--legacy-release",type=Path)
    cli.add_argument("--junction-fixture",type=Path,
                     help="Prepared project alias and sidecar junctions for Windows path isolation testing")
    args=cli.parse_args()
    folder=args.work.resolve();folder.mkdir(parents=True)
    run(folder,args.legacy_release.resolve(strict=True) if args.legacy_release else None,
        args.junction_fixture.resolve(strict=True) if args.junction_fixture else None)
