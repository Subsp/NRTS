"""B4-A probes the production candidate and native planning routes on synthetic bytes."""
import argparse
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import shutil
from time import perf_counter
from uuid import uuid4

from hypothesis_core_driver import CoreDriver, compile_driver
from knowledge_b2_regression import (assess, binding, evidence_link, native_ref, native_registration,
                                     query_all, statement)
from knowledge_core_regression import CONTRACT_HASH, KnowledgeClient, Session, fixture, official, read, save
from native_facts_regression import modern, PCB
from runtime_audit import digest
from dependency_regression import ref


def exact(kind, field, row):
    return {"kind": kind, "id": row[field], "fingerprint": digest(row)}


def operation_fixture(work):
    project, _, _ = fixture(work)
    original = project / "design.epro2"
    original.write_bytes(modern())
    links = project / "关系.json"
    links.write_bytes(b'\xef\xbb\xbf{"edges":[]}\r\n')
    root = read(project / "对象.json")
    root["documentIds"]["design.epro2"] = "native-design"
    save(project / "对象.json", root)
    return project, original


class CandidateDriver:
    def __init__(self, runner, project, session):
        self.core = CoreDriver(runner, project, session)
        self.session = session

    def command(self, operation, args=None, *, key=None, base=None, mode="candidate-maintenance"):
        packet = {"protocolVersion": 1, "operation": operation, "arguments": args or {},
                  "audit": {"runId": "fixture", "toolInvocationId": uuid4().hex, "toolVersion": "knowledge/1",
                            "toolRegistryVersion": "knowledge/1", "toolSchemaHash": CONTRACT_HASH}}
        if mode == "candidate-maintenance":
            base = base or self.session.base
            packet.update(expectedProjectRevision=base["projectRevision"], expectedKnowledgeSequence=base["knowledgeSequence"],
                          idempotencyKey=key or uuid4().hex)
        return self.core.fixture(mode, packet)

    def write(self, op, args=None, **kw):
        reply = self.command(op, args, **kw)
        assert reply["ok"], reply
        self.session.base = reply["result"]
        return reply["result"]["value"]


def derive_case(work, binary, project, source):
    with KnowledgeClient(project, work/"setup-audit", binary) as client:
        s = Session(client)
        sha = sha256(source.read_bytes()).hexdigest()
        packet = query_all(s, "native-design", sha)
        entities = {row["id"]: row for row in packet["entities"]}
        member = next(row["id"] for row in entities.values()
                      if row.get("nativeKind") == "PCB" and row["nativeKey"][1] == PCB)
        same_pcb = [fact for fact in packet["facts"] if fact["predicate"] == "padOnNet" and fact["nativeMemberRef"] == member]
        a,b = next((a,b) for a in same_pcb for b in same_pcb if a["objectRef"] == b["objectRef"] and a["subjectRef"] < b["subjectRef"])
        ends = []
        for obj,fact in zip(("a","b"),(a,b)):
            path = project/obj/"对象.json"
            data = read(path)
            pad = entities[fact["subjectRef"]]
            net = entities[fact["objectRef"]]
            data["ports"]=[{"id":obj+"-terminal","name":"Signal terminal","dimension":"电子","terminalKind":"单脚",
                            "members":[{"pin":pad.get("terminalLabel") or "1","role":"signal","net":net["name"]}],
                            "nativeTerminal":{"artifactId":"native-design","snapshotId":packet["artifactSnapshotId"],
                                              "entityId":pad["id"],"memberRef":member}}]
            save(path,data)
            ends.append({"objectId":obj,"portId":obj+"-terminal","nativePadId":pad["id"]})
        s.refresh()
        registered=[s.write("evidence.register", native_registration(s,"native-design",sha,packet,f)) for f in (a,b)]
        storage=project/".nrts/knowledge/v1/records/evidence"
        evidences=[read(next(storage.glob(row["evidenceId"]+"-*.json")))["data"] for row in registered]
        verifications=[row["verification"] for row in registered]
        claim=s.write("claim.propose",statement(s,"connectivity.same_net",native_ref(packet,a["subjectRef"]),native_ref(packet,b["subjectRef"]),
                snapshots=[binding(packet,"native-design")],config="not_applicable")|
                {"evidenceLinks":[evidence_link(row["evidenceId"],"scoped_pad_memberships") for row in registered]})
        revision=claim["head"]
        assessment=assess(s,revision["claimRevisionId"])
        assert assessment["verdict"]=="supported",assessment
        op={"operationKey":"same-net","type":"design.same_net_relation","artifactId":"native-design","snapshotId":packet["artifactSnapshotId"],
            "from":ends[0],"to":ends[1],"memberRef":member,"direction":"undirected","claimScope":claim["claim"]["scope"]}
        inputs={"operationKey":"same-net","claimRevisionRef":exact("claim_revision","claimRevisionId",revision),
                "assessmentRef":exact("claim_assessment","assessmentId",assessment),
                "evidenceRefs":[exact("evidence","evidenceId",e) for e in evidences],
                "verificationRefs":[exact("evidence_verification","verificationId",v) for v in verifications]}
        return {"scope":"fixture","purpose":"Synthetic exact same-net relation","operationSet":[op],"basisBindings":[inputs],
                "issueRefs":[],"hypothesisEvaluationRefs":[],"changeReason":"Initial observed design basis"}


def run(work):
    work.mkdir(parents=True, exist_ok=False)
    runner=compile_driver(work/"driver")
    project,source=operation_fixture(work)
    args=derive_case(work,runner,project,source)
    untouched=official(project)
    with KnowledgeClient(project,work/"managed-audit",runner) as client:
        s=Session(client)
        c=CandidateDriver(runner,project,s)
        c.core.fixture("managed-register",{})
        denied=c.command("candidate.v2.propose",args,mode="public-command")
        assert denied["code"]=="candidate.unauthorized",denied
        base=s.base
        value=c.write("candidate.v2.propose",args,key="first",base=base)
        first=value["head"]
        cid=first["candidateId"]
        seq=s.base["knowledgeSequence"]
        assert c.write("candidate.v2.propose",args,key="first",base=base)==value and s.base["knowledgeSequence"]==seq
        revise={k:v for k,v in args.items() if k!="purpose"}|{"candidateId":cid,"expectedHeadRevisionId":first["revisionId"]}
        assert c.write("candidate.v2.revise",revise)["head"]==first and s.base["knowledgeSequence"]==seq
        edit=revise|{"changeReason":"Independent scope check complete"}
        current=c.write("candidate.v2.revise",edit)["head"]
        assert current["previousRevisionId"]==first["revisionId"] and current["candidateId"]==cid and current["revisionNumber"]==2
        assert c.command("candidate.v2.revise",edit)["code"]=="revision.conflict"
        assert s.read("candidate.v2.revisions",{"scope":"fixture","id":cid})["items"]==[first,current]
        validation_started=perf_counter()
        validated=c.write("candidate.v2.validate",{"scope":"fixture","id":current["revisionId"]})
        validation_seconds=round(perf_counter()-validation_started,3)
        assert validated["verdict"]=="valid",validated
        plan=s.read("change_plan.get",{"scope":"fixture","id":validated["planRef"]["id"]})
        assert plan["baseProjectRevisionFingerprint"]!=plan["predictedPostProjectRevisionFingerprint"]
        assert plan["dependencyClosureFingerprint"]==validated["dependencyClosureFingerprint"]
        [entry]=plan["entries"]
        assert entry["relativePath"]=="关系.json"
        assert entry["beforeSha256"]==untouched["关系.json"] and entry["beforeExists"]
        [after_file]=(project/".nrts/knowledge/v1/records/change-blobs-v1").glob(entry["afterBytesRef"]["id"]+"-*.json")
        after=b64decode(read(after_file)["data"]["base64"],validate=True)
        assert sha256(after).hexdigest()==entry["afterSha256"]
        assert read(after_file)["data"]["base64"]
        overlay=work/"overlay"
        shutil.copytree(project,overlay,ignore=shutil.ignore_patterns(".nrts"))
        (overlay/"关系.json").write_bytes(after)
        with KnowledgeClient(overlay,work/"overlay-audit",runner) as overlay_client:
            assert Session(overlay_client).base["projectRevision"]==plan["predictedPostProjectRevisionFingerprint"]
        assert c.write("candidate.v2.validate",{"scope":"fixture","id":current["revisionId"]})==validated
        assert s.read("candidate.v2.get",{"scope":"fixture","id":cid})["status"]=="validated"
        closure_args={"scope":"fixture","recordRef":ref("CandidateRevisionV2",current["revisionId"]),"purpose":"current_validation"}
        closure=s.read("dependency.closure",closure_args)
        assert closure["complete"] and digest(["NRTS.Knowledge",2,"NRTS.DependencyClosure/1",[closure["manifest"]]])==validated["dependencyClosureFingerprint"]
        bounded=s.read("dependency.closure",closure_args|{"maxNodes":1})
        assert not bounded["complete"] and "dependencyClosureFingerprint" not in bounded
        c.core.write("dependency.rebuild",{"scope":"fixture"},basis=s.base)
        assert s.read("dependency.closure",closure_args)==closure

        wrong=args|{"operationSet":[args["operationSet"][0]|{"memberRef":"1"*64}]}
        unsupported=args|{"operationSet":[args["operationSet"][0]|{"type":"design.intermediate_path"}]}
        assert c.command("candidate.v2.propose",unsupported)["code"]=="candidate.unsupported_operation"
        bad=c.write("candidate.v2.propose",wrong)["head"]
        blocked=c.write("candidate.v2.validate",{"scope":"fixture","id":bad["revisionId"]})
        assert blocked["verdict"]=="blocked" and blocked["findings"][0]["code"]=="candidate.basis_mismatch"

        archive = work/"archive"
        archive.mkdir()
        draft,catalog=archive/"待语义复核.json",archive/"来源清单.json"
        scope={"scope":"fixture","dimension":"电子"}
        proof={"sourceId":"F1","owner":"fixture","doc":"design.epro2","start":1,"end":1,
               "location":"第1-1行","text":"review provenance","sha256":untouched["design.epro2"]}
        ports=[dict(scope,kind="port",key=obj,owner="@id:"+obj,name="Signal terminal",evidence=[proof]) for obj in ("a","b")]
        edge=dict(scope,kind="edge",key="r",source="a",target="b",name="同网连接",relationType="同网连接",
                  direction="无向",pathKind="直接",evidence=[proof])
        save(draft,scope|{"refinementVersion":1,"layerVersion":1,"agentBaseRevision":s.base["projectRevision"],
                          "selectionRows":[*ports,edge]})
        save(catalog,{"scope":"fixture","projectId":"fixture","documents":[]})
        selected={"legacyArchive":str(draft),"selectedRowKeys":["r","a","b"]}
        archived=c.write("candidate.v2.propose",args|selected)["head"]
        draft_hash,catalog_hash=sha256(draft.read_bytes()).hexdigest(),sha256(catalog.read_bytes()).hexdigest()
        first_plan=c.write("candidate.v2.validate",{"scope":"fixture","id":archived["revisionId"]})["planRef"]
        catalog.write_bytes(catalog.read_bytes()+b"\n")
        new_archived=c.write("candidate.v2.revise",{k:v for k,v in (args|selected).items() if k!="purpose"}|
            {"candidateId":archived["candidateId"],"expectedHeadRevisionId":archived["revisionId"]})["head"]
        assert new_archived["archiveSnapshotRef"]==archived["archiveSnapshotRef"]
        assert new_archived["sourceManifestSnapshotRef"]!=archived["sourceManifestSnapshotRef"]
        new_plan=c.write("candidate.v2.validate",{"scope":"fixture","id":new_archived["revisionId"]})["planRef"]
        assert first_plan!=new_plan and sha256(draft.read_bytes()).hexdigest()==draft_hash
        assert sha256(catalog.read_bytes()[:-1]).hexdigest()==catalog_hash
        source_ref=ref("project_object","a")
        issue={"scope":{"projectScope":"fixture"},"issueType":"evidence_missing","subjectRefs":[source_ref],
               "affectedRecordRefs":[],"trigger":{"sourceKind":"core","sourceRef":source_ref},"reason":"Synthetic issue"}
        c.core.write("issue.open",issue,basis=s.base)
        s.refresh()
        assert s.read("candidate.v2.get",{"scope":"fixture","id":cid})["status"]=="validated"
        related=args["basisBindings"][0]["claimRevisionRef"]
        c.core.write("issue.open",issue|{"affectedRecordRefs":[related],"reason":"Exact basis issue"},basis=s.base)
        s.refresh()
        assert s.read("candidate.v2.get",{"scope":"fixture","id":cid})["status"]=="stale"
        rejected=c.write("candidate.v2.validate",{"scope":"fixture","id":current["revisionId"]})
        assert rejected["findings"][0]["code"]=="candidate.blocking_issue" and "planRef" not in rejected
        assert official(project)==untouched
        save(work/"results.json",{"candidateIdentity":"PASS","managedAuthority":"PASS","noOp":"PASS",
                                  "nativePlanning":"PASS","officialFilesUnchanged":"PASS","validationAndPlanSeconds":validation_seconds,
                                  "validation":validated,"plan":plan})
        print("PASS candidate identity, managed authority, revision CAS, no-op and native planning")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,required=True)
    run(parser.parse_args().work.resolve())
