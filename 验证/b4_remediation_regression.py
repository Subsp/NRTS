"""B4 remediation, using disposable roots and the production Core plus test-only barriers."""
import argparse
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from time import monotonic, sleep

from candidate_v2_regression import CandidateDriver, derive_case, operation_fixture
from human_decision_regression import nominate
from hypothesis_core_driver import compile_driver
from knowledge_core_regression import KnowledgeClient, ROOT, Session, official, read, save
from project_coordination_regression import approve, command, committed, locations, snapshot

RELATION = "关系.json"


def compile_probe(folder):
    compiler=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    exe=folder/"B4RemediationProbe.exe"
    libraries=("System.Windows.Forms","System.Drawing","System.Web.Extensions","Microsoft.CSharp",
               "System.IO.Compression","System.Runtime.Serialization")
    subprocess.run([compiler,"/nologo","/nowarn:0649","/codepage:65001","/target:exe","/platform:x64",
                    "/main:B4RemediationProbe",f"/out:{exe}",*(f"/reference:{lib}.dll" for lib in libraries),
                    *sorted((ROOT/"源码").glob("*.cs")),ROOT/"验证/B4RemediationProbe.cs"],check=True,timeout=60)
    return exe


def invariants(project):
    sidecar=project/".nrts"
    official_rows=official(project)
    temps=sorted(x.name for x in project.rglob(".nrts-b4-*"))
    return {"formal":official_rows,"events":snapshot(project),"journal":locations(project)[0].exists(),
            "legacyJournal":(project/".nrts-transaction.json").exists(),"temporary":temps,
            "consumptions":sorted(x.name for x in sidecar.rglob("authorization-consumptions-v1/*"))}


def replace_same_bytes(path):
    same=path.parent.parent/"same-bytes.tmp"
    same.write_bytes(path.read_bytes())
    os.replace(same,path)


def run(work):
    work.mkdir(parents=True,exist_ok=False)
    runner=compile_driver(work/"driver",coordination=True)
    probe=compile_probe(runner.parent)
    source,design=operation_fixture(work)
    args=derive_case(work,runner,source,design)
    target_rows, legacy_rows=[],[]
    target_output=work/"B4-target-admission-tests.json"
    legacy_output=work/"B4-unmanaged-write-denial-tests.json"

    def note(rows,id,**fields):
        rows.append({"id":id,"status":"PASS",**fields})
        save(target_output,target_rows)
        save(legacy_output,legacy_rows)

    def fresh(label):
        folder=work/label
        folder.mkdir()
        return folder,Path(shutil.copytree(source,folder/"p"))

    def prepare(folder,project,proposal):
        with KnowledgeClient(project,folder/"audit",runner) as client:
            session=Session(client)
            c=CandidateDriver(runner,project,session)
            registered=c.core.fixture("managed-register",{})
            session.refresh()
            draft=c.write("candidate.v2.propose",proposal)
            val=c.write("candidate.v2.validate",{"scope":"fixture","id":draft["head"]["revisionId"]})
            return registered,draft,val

    for id, change in (
        ("R02",lambda path:path.unlink()),
        ("R03",lambda path:(path.unlink(),path.mkdir())),
        ("R07",lambda path:os.link(path,path.parent.parent/"external-alias")),
    ):
        folder,project=fresh(id)
        change(project/RELATION)
        before=official(project)
        _,_,validation=prepare(folder,project,args)
        assert validation["verdict"]!="valid" and "planRef" not in validation,validation
        assert official(project)==before and not locations(project)[0].exists()
        assert not list((project/".nrts").rglob("change-plans-v1/*.json"))
        note(target_rows,id,validation=validation,formal=before)
    folder,project=fresh("R12")
    original=project/RELATION
    external=folder/"real.json"
    original.rename(external)
    try:
        original.symlink_to(external)
    except OSError as error:
        target_rows.append({"id":"R12","status":"NOT RUN","reason":str(error)})
    else:
        _,_,val=prepare(folder,project,args)
        assert val["verdict"]!="valid" and "planRef" not in val
        assert external.read_bytes()==(source/RELATION).read_bytes()
        note(target_rows,"R12",validation=val)

    junction=folder/"project-junction"
    link_result=subprocess.run(["cmd.exe","/d","/c","mklink","/J",str(junction),str(project)],
                               capture_output=True,timeout=15)
    if link_result.returncode:
        target_rows.append({"id":"R12_junction","status":"NOT RUN","exitCode":link_result.returncode})
    else:
        output=folder/"junction-result.json"
        subprocess.run([probe,"root-alias",junction,folder,output],check=True,timeout=15)
        target_rows.extend(read(output))

    folder,project=fresh("R01")
    shutil.copytree(source,folder/"other")
    commit,plan=approve(runner,folder,project,args)
    entry=plan["targetAdmission"]
    assert entry["targetCount"]==1 and entry["targetFileRef"]==RELATION and len(entry["exactOperations"])==1
    assert entry["expectedResultSha256"]==plan["entries"][0]["afterSha256"]
    frozen,results=folder/"plan.json",folder/"guards.json"
    save(frozen,plan)
    subprocess.run([probe,"targets",project,frozen,results],check=True,timeout=30)
    for row in read(results):
        (legacy_rows if row["id"].startswith(("R31","R33")) else target_rows).append(row)
    note(target_rows,"R01",admission=entry)
    pre=invariants(project)
    committed(runner,project,commit,plan,pre["events"],pre["formal"])
    note(legacy_rows,"R32",before=pre,after=invariants(project))

    folder,project=fresh("r13-decision")
    with KnowledgeClient(project,folder/"audit",runner) as client:
        session=Session(client)
        c=CandidateDriver(runner,project,session)
        c.core.fixture("managed-register",{})
        session.refresh()
        _,validation=nominate(c,args)
        replace_same_bytes(project/RELATION)
        before=invariants(project)
        denial=c.command("decision.request.create",{"scope":"fixture","id":validation["validationId"]})
        assert denial["code"]=="decision.stale" and invariants(project)==before,denial
        note(target_rows,"R13_decision",response=denial,before=before,after=invariants(project))

    for id in ("R13","R14","R15"):
        folder,project=fresh(id)
        approved,plan=approve(runner,folder,project,args)
        path=project/RELATION
        if id=="R13":replace_same_bytes(path)
        if id=="R14":path.write_bytes(path.read_bytes()+b"\n")
        if id=="R15":path.chmod(stat.S_IREAD)
        try:
            before=invariants(project)
            denied=command(runner,project,"managed-commit",approved)
            assert denied["code"] in {"decision.stale","knowledge.version_conflict","project.target_write_unavailable"},denied
            assert invariants(project)==before
            note(target_rows,id,response=denied,before=before,after=invariants(project))
        finally:
            if id=="R15":path.chmod(stat.S_IWRITE)

    folder,project=fresh("r16-r18")
    unsupported=dict(args)
    unsupported["operationSet"]=[*args["operationSet"],args["operationSet"][0]|{"operationKey":"other-valid-operation"}]
    unsupported["basisBindings"]=[*args["basisBindings"],args["basisBindings"][0]|{"operationKey":"other-valid-operation"}]
    registered,_,validation=prepare(folder,project,unsupported)
    assert validation["verdict"]=="unsupported" and "planRef" not in validation,validation
    note(target_rows,"R16",validation=validation)
    with KnowledgeClient(project,folder/"req",runner) as client:
        session=Session(client)
        c=CandidateDriver(runner,project,session)
        before=invariants(project)
        denied=c.command("decision.request.create",{"scope":"fixture","id":validation["validationId"]})
        assert not denied["ok"] and invariants(project)==before,denied
        note(target_rows,"R17",response=denied)
        denied=command(runner,project,"managed-commit",{"scope":"fixture",
            "decisionRef":{"id":validation["validationId"],"kind":"decision_v2","fingerprint":"0"*64},
            "expectedKnowledgeSequence":session.base["knowledgeSequence"],"expectedProjectRevision":session.base["projectRevision"],
            "idempotencyKey":"unsupported"})
        assert denied["code"] in {"reference.not_found","reference.type_mismatch","reference.fingerprint_mismatch"},denied
        assert invariants(project)==before
        note(target_rows,"R18",response=denied,before=before,after=invariants(project))

    folder,project=fresh("R19")
    approved,plan=approve(runner,folder,project,args)
    ev=snapshot(project)
    done=committed(runner,project,approved,plan,ev,official(project))
    secondary=approved|{"idempotencyKey":"second-request","expectedProjectRevision":done["receipt"]["projectRevision"],
                       "expectedKnowledgeSequence":done["receipt"]["knowledgeSequence"]}
    denied=command(runner,project,"managed-commit",secondary)
    assert denied["code"]=="decision.consumed",denied
    note(target_rows,"R19",response=denied)

    folder,project=fresh("R20")
    approved,plan=approve(runner,folder,project,args)
    barrier=folder/"barrier"
    source_request,response=folder/"request.json",folder/"receipt.json"
    save(source_request,approved)
    before=invariants(project)
    env=dict(os.environ,NRTS_COORDINATION_TEST_BARRIER=str(barrier),NRTS_COORDINATION_TEST_STEP="before-target-replace")
    with subprocess.Popen([runner,project,source_request,response,"managed-commit"],env=env) as proc:
        try:
            deadline=monotonic()+30
            while not barrier.is_file():
                assert proc.poll() is None and monotonic()<deadline,"Did not reach final identity check"
                sleep(.04)
            replace_same_bytes(project/RELATION)
            barrier.with_suffix(".release").touch()
            assert proc.wait(timeout=20)==0
        finally:
            if proc.poll() is None:proc.kill()
    result=read(response)
    assert result["status"]=="aborted" and result["errorCode"]=="decision.stale" and invariants(project)==before,result
    note(target_rows,"R20",response=result,before=before,after=invariants(project))

    folder,project=fresh("legacy")
    (project/"维度.json").unlink(missing_ok=True)
    before=invariants(project)
    results=folder/"unguarded.json"
    subprocess.run([probe,"legacy",project,folder,results],check=True,timeout=30)
    legacy_rows.extend(read(results))
    binary=ROOT/"NRTS.exe"
    incoming=folder/"spoof.json"
    save(incoming,{"protocolVersion":1,"operation":"apply","actor":"core","managed":True,"scope":"fixture"})
    output=folder/"spoof-result.json"
    cmd=subprocess.run([binary,"--agent-command",project,incoming,output],capture_output=True,timeout=30)
    assert cmd.returncode==1 and read(output)["code"]=="command.rejected"
    note(legacy_rows,"R28",response=read(output))
    target=project/"agent-output.json"
    cmd=subprocess.run([binary,"--agent-command",project,incoming,target],capture_output=True,timeout=30)
    assert cmd.returncode==1 and not target.exists()
    sys.path.insert(0,str(ROOT/"智能体"))
    from agent_runtime import write_json
    from policy import project_rules
    from project_output import scratch_directory
    from unittest.mock import patch
    try:
        write_json(target,{"projectWrite":True})
    except ValueError:
        pass
    else:
        raise AssertionError("Legacy Agent wrote into formal project")
    assert project_rules(project)["dimensions"] and not (project/"维度.json").exists()
    with patch.dict(os.environ,{"TMPDIR":str(project)}):
        try:
            scratch_directory()
        except ValueError:
            pass
        else:
            raise AssertionError("A formal project was accepted as a scratch directory")
    native=subprocess.run([sys.executable,ROOT/"智能体/native_facts.py",project/"design.epro2",target,
                           "--project","fixture","--document","native-design"],capture_output=True,timeout=20)
    assert native.returncode==1 and not target.exists(),native
    marker=project/"slides-cancel"
    slides=subprocess.run([sys.executable,ROOT/"智能体/slides.py","render"],input=b"",capture_output=True,timeout=20,
                          env=dict(os.environ,NRTS_SLIDE_CANCEL=str(marker)))
    assert slides.returncode==1 and not marker.exists(),slides
    assert "输出目录必须位于所有正式工程之外" in slides.stderr.decode("utf-8")
    assert not target.exists()
    note(legacy_rows,"R29",commandExit=cmd.returncode,runtimeDenied=True,dimensionDefaultsReadOnly=True,
         nativeOutputExit=native.returncode,externalSlidesMarkerExit=slides.returncode)
    out=folder/"readonly.json"
    cmd=subprocess.run([binary,"--check-project-copy",project,out],capture_output=True,timeout=30)
    assert cmd.returncode==0 and read(out)["objects"]>=3
    note(legacy_rows,"R34",objects=read(out)["objects"])
    assert before==invariants(project)
    note(legacy_rows,"R35",before=before,after=invariants(project))
    print("Target admission and global write gate tested on disposable projects")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,required=True)
    run(parser.parse_args().work.resolve())
