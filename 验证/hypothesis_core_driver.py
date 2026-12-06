"""Isolated test transport for production Core maintenance authority."""
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from durable_issue_regression import compile_fixture
from knowledge_core_regression import CONTRACT_HASH, KnowledgeError, ROOT, read, save


def compile_driver(work, coordination=False):
    work.mkdir()
    defines=("NRTS_STORE_FAULT_TEST","NRTS_COORDINATION_PROBE") if coordination else ("NRTS_STORE_FAULT_TEST",)
    runner=compile_fixture(work,entry_point="HypothesisCoreDriver",defines=defines)
    for script in (ROOT/"智能体").glob("*.py"):
        shutil.copyfile(script,work/"智能体"/script.name)
    return runner


class CoreDriver:
    def __init__(self,runner,project,session):
        self.runner=runner
        self.project=project
        self.session=session

    def call(self,operation,arguments,*,basis=None,key=None,fault=False):
        if basis is None:
            basis=self.session.client.call("project.snapshot")
        request={"protocolVersion":1,"operation":operation,"arguments":arguments,
                 "expectedKnowledgeSequence":basis["knowledgeSequence"],"expectedProjectRevision":basis["projectRevision"],
                 "idempotencyKey":key or uuid4().hex,"audit":{"runId":"nrts.issue_core","toolInvocationId":uuid4().hex,
                     "toolVersion":"knowledge/1","toolRegistryVersion":"knowledge/1","toolSchemaHash":CONTRACT_HASH}}
        with TemporaryDirectory(dir=self.runner.parent) as directory:
            folder=Path(directory); source=folder/"request.json"; target=folder/"receipt.json"
            save(source,request)
            command=[self.runner,self.project,source,target]
            if fault:
                command.append(fault if isinstance(fault,str) else "fail-publication")
            proc=subprocess.run(command,capture_output=True,timeout=160)
            assert proc.returncode==0,proc.stderr.decode("utf-8","replace")
            reply=read(target)
        if not reply["ok"]:
            raise KnowledgeError(reply["code"],reply["message"],reply.get("details"))
        return reply["result"]

    def write(self,operation,arguments,**kwargs):
        return self.call(operation,arguments,**kwargs)["value"]

    def inspect_evaluation_input(self,arguments):
        return self.fixture("inspect-evaluation-input",arguments)

    def fixture(self,mode,arguments):
        with TemporaryDirectory(dir=self.runner.parent) as directory:
            folder=Path(directory); source=folder/"request.json"; target=folder/"input-basis.json"
            save(source,arguments)
            run=subprocess.run([self.runner,self.project,source,target,mode],capture_output=True,timeout=160)
            assert run.returncode==0,run.stderr.decode("utf-8","replace")
            return read(target)


def cite(view):
    model=view["hypothesis"]
    return {k:model[k] for k in ("hypothesisId","issueId","issueOccurrenceFingerprint")}|{
        "scope":model["proposition"]["scope"]["projectScope"],"expectedHypothesisSequence":view["hypothesisSequence"]}


def patch_revision(view,reason,**patch):
    model=view["hypothesis"]
    return cite(view)|{k:model[k] for k in ("propositionFingerprint","scopeFingerprint")}|{
        "expectedHeadRevisionId":view["head"]["hypothesisRevisionId"],"changeReason":reason}|patch


def scoped(view):
    return {key:value for key,value in cite(view).items() if key in {"hypothesisId","scope","issueOccurrenceFingerprint"}}


def propose(driver,kind,issue_type,prop,*,anchor=None,issue=None,reason="Independent regression hypothesis."):
    if issue is None:
        scope=prop["scope"];anchor=anchor or {"kind":"project_object","id":scope["projectScope"]}
        issue=driver.write("issue.open",{"issueType":issue_type,"scope":{"projectScope":scope["projectScope"],"engineeringScope":scope},
            "subjectRefs":[anchor],"affectedRecordRefs":[],"trigger":{"sourceKind":"core","sourceRef":anchor},"reason":reason})
    issue=driver.session.read("issue.get",{"id":issue["issueId"]})
    return driver.write("hypothesis.propose",{"issueId":issue["issueId"],"issueOccurrenceFingerprint":issue["occurrenceFingerprint"],
        "expectedIssueSequence":issue["issueSequence"],"hypothesisKind":kind,"hypothesisKindVersion":1,"proposition":prop,
        "rationale":reason,"expectedObservations":["Check the precise proposition."],"falsificationCriteria":["An exact rule disproves this proposition."],
        "changeReason":"Open an investigation."})


def store_record(project,group,id):
    folder=project/".nrts/knowledge/v1/records"/group
    candidates=list(folder.glob(id+"-*.json"))
    assert len(candidates)==1,(group,id,len(candidates))
    return read(candidates[0])["data"]


def exact(kind,id,record):
    from runtime_audit import digest
    return {"kind":kind,"id":id,"fingerprint":digest(record)}


def evidence_link(project,registered,usage="supports",**extra):
    evidence_id=registered["evidenceId"]
    record=store_record(project,"evidence",evidence_id)
    verify=registered["verification"]
    return {"evidenceRef":exact("evidence",evidence_id,record),"usage":usage,
            "verificationRefs":[exact("evidence_verification",verify["verificationId"],verify)]}|extra
