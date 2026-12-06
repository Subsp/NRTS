"""Exercise journal publication and recovery through the production coordinator."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter, sleep

from candidate_v2_regression import CandidateDriver, derive_case, exact, operation_fixture
from human_decision_regression import Signer, nominate, request, submit
from hypothesis_core_driver import compile_driver
from knowledge_core_regression import CONTRACT_HASH, KnowledgeClient, Session, official, read, save


def locations(project):
    sidecar=project/".nrts"
    return sidecar/"project-coordination.json",sidecar/"knowledge/v1/events"


def snapshot(project):
    return {p.name:sha256(p.read_bytes()).hexdigest() for p in locations(project)[1].glob("*.json")}


def command(runner, project, op, arguments=None, env=None):
    with TemporaryDirectory(dir=project.parent) as temp:
        incoming,outgoing=(Path(temp)/p for p in ("request.json","receipt.json"))
        save(incoming,arguments or {})
        result=subprocess.run([runner,project,incoming,outgoing,op],capture_output=True,env=env,timeout=45)
        assert result.returncode==0,result.stderr.decode(errors="replace")
        return read(outgoing)


def pause_and_interrupt(runner, project, op, arguments, step, operation=None):
    with TemporaryDirectory(dir=project.parent) as temp:
        storage=Path(temp)
        incoming,outgoing,barrier=(storage/p for p in ("request.json","receipt.json","barrier"))
        save(incoming,arguments)
        env=dict(os.environ,NRTS_COORDINATION_TEST_BARRIER=str(barrier),NRTS_COORDINATION_TEST_STEP=step)
        proc=subprocess.Popen([runner,project,incoming,outgoing,op],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            deadline=perf_counter()+30
            while not barrier.exists():
                if proc.poll() is not None or perf_counter()>=deadline:
                    diagnostics=proc.communicate()[1].decode(errors="replace") if proc.poll() is not None else ""
                    raise AssertionError(f"Did not reach {step}: {proc.poll()}, {read(outgoing) if outgoing.exists() else diagnostics}")
                sleep(.05)
            if operation:operation()
        finally:
            if proc.poll() is None:proc.kill()
            proc.communicate(timeout=15)


def approve(runner, work, project, proposal):
    with KnowledgeClient(project,work/"audit",runner) as client:
        s=Session(client)
        c=CandidateDriver(runner,project,s)
        instance=c.core.fixture("managed-register",{})
        _,validation=nominate(c,proposal)
        view=request(c,validation)
        signer=Signer(runner,instance["instanceId"])
        packet=signer.decision(view["request"])
        evidence=submit(runner,project,packet)
        assert evidence["ok"],evidence
        s.refresh()
        plan=s.read("change_plan.get",{"id":validation["planRef"]["id"],"scope":"fixture"})
        decision=exact("decision_v2","decisionId",evidence["result"]["value"])
        arguments={"scope":"fixture","decisionRef":decision,"expectedKnowledgeSequence":s.base["knowledgeSequence"],
                   "expectedProjectRevision":s.base["projectRevision"],"idempotencyKey":"apply-"+work.name}
        return arguments,plan


def committed(runner, project, arguments, plan, before_events, initial, receipt=None):
    value=receipt or command(runner,project,"managed-commit",arguments)
    assert value["status"]=="committed" and not value["recoveryRequired"],value
    assert value["receipt"]["knowledgeSequence"]==len(before_events)+1
    current=snapshot(project)
    assert len(current)==len(before_events)+1 and all(current[k]==v for k,v in before_events.items())
    diff=initial|{e["relativePath"]:e["afterSha256"] for e in plan["entries"]}
    assert official(project)==diff
    event=read(locations(project)[1]/max(current))
    assert event["operation"]=="project.commit.v2" and len(event["records"])==2
    assert {r["group"] for r in event["records"]}=={"project-commits-v2","authorization-consumptions-v1"}
    assert value["receipt"]["projectRevision"]==plan["predictedPostProjectRevisionFingerprint"]
    assert command(runner,project,"managed-commit",arguments)==value
    assert snapshot(project)==current and official(project)==diff
    different=arguments|{"idempotencyKey":"another","expectedProjectRevision":value["receipt"]["projectRevision"],
                         "expectedKnowledgeSequence":value["receipt"]["knowledgeSequence"]}
    assert command(runner,project,"managed-commit",different)["code"]=="decision.consumed"
    return value


def run(work, quick):
    work.mkdir(parents=True,exist_ok=False)
    runner=compile_driver(work/"driver",coordination=True)
    seed=work/"seed"
    seed.mkdir()
    source_project,original=operation_fixture(seed)
    args=derive_case(seed,runner,source_project,original)
    fixture_count=0
    def make(label):
        nonlocal fixture_count
        fixture_count+=1
        folder=work/f"p{fixture_count:02d}"
        folder.mkdir()
        (folder/"scenario.txt").write_text(label,encoding="utf-8")
        project=folder/"project"
        shutil.copytree(source_project,project)
        request,plan=approve(runner,folder,project,args)
        return project,request,plan,snapshot(project),official(project)
    checks,witnesses={},{}
    def witness(label,p,prior,files,response=None):
        witnesses[label]={"formalBefore":files,"formalAfter":official(p),"eventPrefixBefore":prior,
                          "eventPrefixAfter":snapshot(p),"journalPresent":locations(p)[0].exists(),
                          "observedStatus":response}
    project,packet,plan,events,before=make("ok")
    start=perf_counter()
    successful=committed(runner,project,packet,plan,events,before)
    positive_seconds=round(perf_counter()-start,3)
    checks["C01-C02"]="PASS"
    if not quick:
        for step in ("before-journal","journal-published","file-written","before-final-verification","before-event"):
            p,q,plan0,e,b=make(step)
            pause_and_interrupt(runner,p,"managed-commit",q,step)
            recovered=command(runner,p,"managed-recover")
            assert recovered["status"]==("idle" if step=="before-journal" else "aborted"),recovered
            assert snapshot(p)==e and official(p)==b and not locations(p)[0].exists()
            checks[step]="PASS"
            witness(step,p,e,b,recovered["status"])
        for step in ("event-published","before-projection","projections-written","before-cleanup","before-receipt"):
            p,q,plan0,e,b=make(step)
            pause_and_interrupt(runner,p,"managed-commit",q,step)
            recovered=command(runner,p,"managed-recover")
            if step!="before-receipt":
                assert recovered["status"]=="committed",recovered
            committed(runner,p,q,plan0,e,b)
            checks[step]="PASS"
            witness(step,p,e,b,recovered["status"])
        p,q,plan0,e,b=make("repeat-rollback")
        pause_and_interrupt(runner,p,"managed-commit",q,"file-written")
        pause_and_interrupt(runner,p,"managed-recover",{},"rollback-file")
        assert command(runner,p,"managed-recover")["status"]=="aborted" and snapshot(p)==e and official(p)==b
        checks["repeat-rollback"]="PASS"
        p,q,plan0,e,b=make("post-external")
        pause_and_interrupt(runner,p,"managed-commit",q,"event-published")
        path=p/"关系.json"
        preserved=b'{"edges":[],"changedByExternal":"known fixture"}'
        path.write_bytes(preserved)
        stopped=command(runner,p,"managed-recover")
        assert stopped["status"]=="committed" and stopped["recoveryRequired"] and path.read_bytes()==preserved and len(snapshot(p))==len(e)+1
        checks["C08"]="PASS"
        witness("post-external",p,e,b,stopped["status"])
        p,q,plan0,e,b=make("pre-external")
        pause_and_interrupt(runner,p,"managed-commit",q,"file-written")
        path=p/"关系.json"
        path.write_bytes(preserved)
        stopped=command(runner,p,"managed-recover")
        assert stopped["status"]=="recovery_required" and stopped["recoveryRequired"] and path.read_bytes()==preserved and snapshot(p)==e
        checks["external-unknown-bytes"]="PASS"
        witness("pre-external",p,e,b,stopped["status"])
        for problem in ("damaged-journal","missing-event","legacy-journal"):
            p,q,plan0,e,b=make(problem)
            pause_and_interrupt(runner,p,"managed-commit",q,"file-written")
            journal,event_dir=locations(p)
            if problem=="damaged-journal":journal.write_bytes(journal.read_bytes()+b"invalid")
            if problem=="missing-event":(event_dir/min(e)).unlink()
            if problem=="legacy-journal":(p/".nrts-transaction.json").write_text("legacy fixture",encoding="utf-8")
            before_recovery=official(p)
            result=command(runner,p,"managed-recover")
            assert journal.exists() and official(p)==before_recovery and (result.get("recoveryRequired") or result["code"]=="managed.recovery_required")
            checks[problem]="PASS"
            witness(problem,p,e,b,result.get("status") or result["code"])
        p,q,plan0,e,b=make("capacity")
        env=dict(os.environ,NRTS_COORDINATION_TEST_BARRIER=str(work/"unused"),
            NRTS_COORDINATION_TEST_STEP="file-written",NRTS_COORDINATION_TEST_ACTION="io")
        stopped=command(runner,p,"managed-commit",q,env)
        assert stopped["status"]=="aborted" and stopped["errorCode"]=="managed.io" and snapshot(p)==e and official(p)==b
        checks["simulated-capacity-failure"]="PASS"
        witness("simulated-capacity-failure",p,e,b,stopped["status"])
        p,q,plan0,e,b=make("ev-change")
        (p/"design.epro2").write_bytes((p/"design.epro2").read_bytes()+b"external source edit")
        proposal=command(runner,p,"managed-commit",q)
        assert not proposal.get("ok",False) and proposal["code"] in {"candidate.basis_stale","knowledge.source_changed","candidate.incomplete_closure"}
        assert snapshot(p)==e and sha256((p/"关系.json").read_bytes()).hexdigest()==b["关系.json"]
        checks["changed-source-before-commit"]="PASS"
        p,q,plan0,e,b=make("busy")
        read_packet={"protocolVersion":1,"operation":"project.snapshot","arguments":{},"audit":{
            "runId":"busy","toolInvocationId":"busy","toolVersion":"knowledge/1","toolRegistryVersion":"knowledge/1","toolSchemaHash":CONTRACT_HASH}}
        def assert_busy():
            response=command(runner,p,"public-command",read_packet)
            assert response["code"]=="managed.busy",response
        pause_and_interrupt(runner,p,"managed-commit",q,"journal-published",assert_busy)
        assert command(runner,p,"public-command",read_packet)["code"]=="managed.recovery_required"
        assert command(runner,p,"managed-status")["status"]=="recovery_required"
        assert command(runner,p,"managed-recover")["status"]=="aborted"
        checks["cooperating-reader-blocked"]="PASS"
        p,q,plan0,e,b=make("competition")
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(lambda key:command(runner,p,"managed-commit",q|{"idempotencyKey":key}),["first","second"]))
        assert sum(o.get("status")=="committed" for o in outcomes)==1 and len(snapshot(p))==len(e)+1,outcomes
        checks["same-base-competing-commits"]="PASS"
    save(work/"results.json",{"cases":checks,"recoveryWitnesses":witnesses,"syntheticReceipt":successful,"before":before,"after":official(project),
                              "applyAndReplaySeconds":positive_seconds})
    print("PASS "+", ".join(checks))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,required=True)
    parser.add_argument("--quick",action="store_true")
    options=parser.parse_args()
    run(options.work.resolve(),options.quick)
