"""Exercise B2 through the released Windows knowledge command, with synthetic sources."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import time
import uuid

from knowledge_core_regression import KnowledgeClient, KnowledgeError, Session, failed, fixture, official, save, sha
from native_facts_regression import modern, PCB, OLD, ORPHAN

RULE = "nrts-claim/2"
PROJECTION = "nrts-source/2"
ROOT = Path(__file__).resolve().parents[1]


def source_read(session, document, start=1, end=1):
    return session.write("evidence.read", {
        "sourceKind": "text_span", "scope": session.snapshot["scope"], "artifactId": document,
        "locator": {"projectionVersion": PROJECTION, "start": start, "end": end},
    })


def read_registration(read):
    return {k: read[k] for k in ("sourceKind", "scope", "sourceRef", "locator", "contentHash")} | {
        "readEventRef": read["readEventId"],
    }


def query_all(session, document, source_sha):
    by_id, entities = {}, {}
    offset = 0
    while offset is not None:
        packet = session.read("facts.query", {"documentId": document, "sha256": source_sha, "offset": offset})
        for item in packet["items"]:
            by_id[item["factId"]] = item
        for item in packet["entities"]:
            entities[item["id"]] = item
        offset = packet["nextOffset"]
    return packet | {"facts": list(by_id.values()), "entities": list(entities.values())}


def native_registration(session, document, source_sha, packet, fact):
    return {"scope": session.snapshot["scope"], "sourceKind": "native_fact",
            "sourceRef": {"artifactId": document, "snapshotId": packet["artifactSnapshotId"], "sha256": source_sha},
            "locator": {"factPackageFingerprint": packet["fingerprint"], "factId": fact["factId"]}}


def native_ref(packet, id):
    return {"kind": "native_entity", "id": id, "snapshotId": packet["artifactSnapshotId"]}


def binding(packet, document):
    return {"kind": "source_snapshot", "id": packet["artifactSnapshotId"], "artifactId": document}


def project_ref(id):
    return {"kind": "project_object", "id": id}


def statement(session, predicate, subject, obj, *, stage="designed", snapshots=(), qualifiers=None, config="unknown"):
    return {"statement": {"subject": subject, "predicate": {"id": predicate, "version": 1},
                          "object": obj, "qualifiers": qualifiers or {}},
            "scope": {"projectScope": session.snapshot["scope"], "engineeringStage": stage,
                      "designSnapshotRefs": list(snapshots), "configuration": {"state": config}, "conditions": []}}


def evidence_link(id, obligation, role="supports"):
    return {"evidenceId": id, "obligation": obligation, "role": role}


def assess(session, revision):
    return session.write("claim.assess", {"claimRevisionId": revision, "assessmentMethod": "deterministic_rule", "policyId": RULE})


def revise(claim, links=(), premises=(), rationale=""):
    return {"claimId": claim["claim"]["claimId"], "expectedHeadRevisionId": claim["head"]["claimRevisionId"],
            "evidenceLinks": list(links), "premiseClaimRevisionRefs": list(premises),
            "rationale": rationale, "changeReason": "New checked basis"}


def audit_failure(code, call, field=None):
    try:
        call()
    except KnowledgeError as exc:
        assert exc.code == code, (code, exc.code, str(exc))
        if field is not None:
            assert exc.details.get("field") == field, exc.details
    else:
        raise AssertionError(f"Expected {code}")


def run(work, binary):
    work.mkdir(parents=True, exist_ok=False)
    project, text_path, sentence = fixture(work)
    design = project / "design.epro2"
    design.write_bytes(modern())
    image = project / "preview.png"
    from PIL import Image
    Image.new("RGB", (12, 8), (44, 13, 99)).save(image)
    from knowledge_core_regression import read
    document = read(project / "对象.json")
    document["documentIds"].update({"design.epro2": "doc-native", "preview.png": "doc-image"})
    save(project / "对象.json", document)
    baseline = official(project)
    status = {}
    with KnowledgeClient(project, work/"workspace", binary) as client:
        s = Session(client)
        first = source_read(s, "doc-1")
        rargs = read_registration(first)
        one = s.write("evidence.register", rargs)
        id = one["evidenceId"]
        raw = next((project/".nrts/knowledge/v1/records/evidence").glob(id+"-*.json"))
        immutable = sha(raw)
        second = source_read(s, "doc-1")
        repeated = s.write("evidence.register", read_registration(second))
        assert repeated["evidenceId"] == id and repeated["reused"] and second["readEventId"] != first["readEventId"]
        assert s.read("evidence.read.get", {"id": first["readEventId"]}) == first
        assert s.read("evidence.read.get", {"id": second["readEventId"]}) == second
        assert sha(raw) == immutable
        forged = rargs | {"readEventRef":"a"*64}
        audit_failure("reference.not_found", lambda: s.write("evidence.register", forged))
        audit_failure("source.snapshot_mismatch", lambda: s.write("evidence.register", rargs | {"sourceRef": first["sourceRef"] | {"sha256":"1"*64}}), "sourceRef")
        audit_failure("reference.cross_project", lambda: s.write("evidence.register", rargs | {"scope":"a"}))
        audit_failure("knowledge.locator", lambda: s.write("evidence.read", {"sourceKind":"image_region","scope":"fixture","artifactId":"doc-image",
            "locator":{"projectionVersion":PROJECTION,"coordinates":"normalized_1000","page":1,"region":[3,0,3,500]}}), "locator.region")
        image_read = s.write("evidence.read", {"sourceKind":"image_region","scope":"fixture","artifactId":"doc-image",
            "locator":{"projectionVersion":PROJECTION,"coordinates":"normalized_1000","page":1,"region":[0,0,500,500]}})
        image_ev = s.write("evidence.register", read_registration(image_read))
        assert image_ev["verification"]["result"] == "verified"
        incomplete = s.write("evidence.register", {
            "scope":"fixture","sourceKind":"code_span","sourceRef":first["sourceRef"],"contentHash":first["contentHash"],
            "locator":{"repositoryId":"fixture-repository","checkoutId":"synthetic","relativeFile":"source/design.txt",
                        "fileSha256":sha(text_path),"start":1,"end":1}})
        assert incomplete["verification"]["result"] == "unsupported" and incomplete["verification"]["verifierId"] is None
        audit_failure("knowledge.path", lambda: s.write("evidence.register", {
            "scope":"fixture","sourceKind":"code_span","sourceRef":first["sourceRef"],"contentHash":first["contentHash"],
            "locator":{"repositoryId":"fixture-repository","checkoutId":"synthetic","relativeFile":"../design.txt",
                        "fileSha256":sha(text_path),"start":1,"end":1}}))
        packet = query_all(s, "doc-native", sha(design))
        facts = packet["facts"]
        entities = packet["entities"]
        layouts = {e["nativeKey"][1]: e["id"] for e in entities if e.get("nativeKind")=="PCB"}
        local = [f for f in facts if f["predicate"] == "padOnNet" and f["nativeMemberRef"] == layouts[PCB]]
        matching = next(([a,b] for a in local for b in local if a["subjectRef"]!=b["subjectRef"] and a["objectRef"]==b["objectRef"]), None)
        assert matching is not None and OLD in layouts and ORPHAN in layouts, layouts
        a, b = matching
        wrong = next(f for f in local if f["objectRef"] != a["objectRef"])
        other = next(f for f in facts if f["predicate"]=="padOnNet" and f["nativeMemberRef"]==layouts[OLD])
        registered = {}
        for f in (a,b,wrong,other):
            args = native_registration(s,"doc-native",sha(design),packet,f)
            registered[f["factId"]] = s.write("evidence.register",args)["evidenceId"]
        audit_failure("source.snapshot_mismatch", lambda: s.write("evidence.register", args | {"locator": args["locator"] | {"factPackageFingerprint": "1"*64}}))
        audit_failure("reference.not_found", lambda: s.write("evidence.register", args | {"locator": args["locator"] | {"factId": "1"*64}}))
        status["B2-02"] = "PASS"
        before_rows = s.read("evidence.get", {"id":id})
        assert before_rows["currentness"]=="current" and before_rows["verificationHistory"]["total"]==2
        explicit = s.write("evidence.verify", {"id":id})
        assert explicit["result"]=="verified" and explicit["verificationId"]!=one["verification"]["verificationId"]
        assert s.read("evidence.get",{"id":id,"targetSnapshotId":"1"*64})["currentness"]=="not_applicable"
        status["B2-01"] = "PASS"

        def same(a,b,**kw):
            return statement(s,"connectivity.same_net",native_ref(packet,a["subjectRef"]),native_ref(packet,b["subjectRef"]),
                             snapshots=[binding(packet,"doc-native")],**kw)

        def links(a,b):
            return [evidence_link(registered[x["factId"]],"scoped_pad_memberships") for x in (a,b)]

        spec = same(a,b)
        proposal = s.write("claim.propose",spec | {"displayText":"Version one"})
        cid, rev = proposal["claim"]["claimId"],proposal["head"]["claimRevisionId"]
        assert proposal["head"]["revisionNumber"] == 1
        head_base = s.base
        reverse = s.write("claim.propose",same(b,a) | {"displayText":"Different wording"})
        assert reverse["claim"]["claimId"]==cid and s.base["knowledgeRevision"]==head_base["knowledgeRevision"]
        identity_spec = statement(s,"identity.same_entity",project_ref("a"),project_ref("b"))
        i = s.write("claim.propose",identity_spec)
        any_claim=s.write("claim.propose",statement(s,"identity.same_entity",project_ref("a"),project_ref("b"),config="any"))
        assert any_claim["claim"]["claimId"]!=i["claim"]["claimId"]
        impl = statement(s,"system.implements",project_ref("a"),project_ref("b"))
        other_impl = statement(s,"system.implements",project_ref("b"),project_ref("a"))
        assert s.write("claim.propose",impl)["claim"]["claimId"] != s.write("claim.propose",other_impl)["claim"]["claimId"]
        audit_failure("predicate.unknown",lambda:s.write("claim.propose",spec | {"statement":spec["statement"] | {"predicate":{"id":"connectivity.same_net","version":2}}}))
        assert s.read("claim.get",{"id":cid})["assessmentState"] == "unassessed"
        status["B2-04"] = status["B2-05"] = "PASS"
        checked = s.write("claim.revise",revise(proposal, links(a,b)))
        audit_failure("revision.conflict",lambda:s.write("claim.revise",revise(proposal,links(a,b))))
        active = {"claim":proposal["claim"],"head":checked}
        latest=s.base
        nc=s.write("claim.revise",revise(active,links(a,b)),key="stable")
        assert nc["status"]=="no_change" and s.base["knowledgeRevision"]==latest["knowledgeRevision"]
        a_support = assess(s,checked["claimRevisionId"])
        assert a_support["verdict"]=="supported",a_support
        assert s.read("claim.get",{"id":cid})["assessmentState"]=="supported"
        assert s.read("claim.validate",{"claimRevisionId":checked["claimRevisionId"]})["proofStatus"]=="complete"
        assert client.call("claim.revise",revise(active,links(a,b)),base=latest,idempotency_key="stable")["value"]==nc
        audit_failure("knowledge.idempotency_conflict",lambda:client.call("claim.revise",revise(active,links(a,b)),base=s.base,idempotency_key="stable"))
        assert s.read("claim.get",{"id":cid,"revisionId":rev})["revision"]==proposal["head"]
        for pair, verdict in (((a,wrong),"contradicted"),((a,other),"inconclusive")):
            p=s.write("claim.propose",same(*pair) | {"evidenceLinks":links(*pair)})
            val=assess(s,p["head"]["claimRevisionId"])
            assert val["verdict"]==verdict,val
        status["B2-08"] = "PASS"
        id_text=evidence_link(id,"identity_correspondence")
        irev=s.write("claim.revise",revise(i,[id_text,id_text,id_text | {"role":"contradicts"}]))
        assert len(irev["evidenceLinks"])==2 and irev["conflictingEvidenceUses"]==[id]
        iv=assess(s,irev["claimRevisionId"])
        assert iv["verdict"]=="inconclusive"
        report_read=source_read(s,"doc-2")
        report=s.write("evidence.register",{
            "scope":"fixture","sourceKind":"test_result","sourceRef":report_read["sourceRef"],"contentHash":report_read["contentHash"],
            "locator":{"testRunId":"fixture-run","subjectId":"a","configurationId":"fixture-setup","testCaseId":"fixture-identity",
                       "artifactSha256":report_read["sourceRef"]["sha256"],"resultLocation":"line:1"}})
        assert report["verification"]["result"]=="unsupported"
        design_claim=s.write("claim.propose",impl)
        design_revision=s.write("claim.revise",revise(design_claim,[evidence_link(id,"implementation_evidence")]))
        observed=s.write("claim.propose",statement(s,"behavior.tested_result",project_ref("a"),
            {"kind":"literal","valueType":"boolean","value":True},stage="tested") | {
                "evidenceLinks":[evidence_link(report["evidenceId"],"trusted_test_observation")]})
        assert design_claim["claim"]["claimId"]!=observed["claim"]["claimId"]
        software=[assess(s,r["claimRevisionId"]) for r in (design_revision,observed["head"])]
        assert all(a["verdict"]=="inconclusive" for a in software)
        status["B2-09"] = "PASS"
        ihead={"claim":i["claim"],"head":irev}
        premise={"kind":"claim_revision","id":checked["claimRevisionId"]}
        linked=s.write("claim.revise",revise(ihead,[id_text],[premise]))
        dependent=assess(s,linked["claimRevisionId"])
        assert dependent["findings"][0]["premiseRefs"][0]["assessmentRefs"]==[a_support["assessmentId"]]
        audit_failure("dependency.cycle",lambda:s.write("claim.revise",revise(active,links(a,b),[{"kind":"claim_revision","id":linked["claimRevisionId"]}])))
        audit_failure("reference.type_mismatch",lambda:s.write("claim.revise",revise(active,links(a,b),[{"kind":"claim_revision","id":id}])))
        audit_failure("reference.not_found",lambda:s.write("claim.revise",revise(active,[evidence_link("1"*64,"scoped_pad_memberships")])))
        status["B2-07"] = "PASS"
        p={"claimRevisionId":checked["claimRevisionId"],"policyId":RULE}
        for method in ("agent_review","human_review"):
            audit_failure("assessment.unauthorized",lambda:s.write("claim.assess",p | {"assessmentMethod":method}),"assessmentMethod")
        audit_failure("knowledge.schema",lambda:s.write("claim.assess",p | {"assessmentMethod":"deterministic_rule","verdict":"supported"}))
        audit_failure("assessment.unauthorized",lambda:s.write("claim.assess",p | {"assessmentMethod":"deterministic_rule","policyId":"unregistered"}))
        status["B2-10"] = "PASS (unauthorized methods); BLOCKED (trusted review enrollment)"
        s.write("evidence.verify",{"id":registered[a["factId"]]})
        assert s.read("claim.assessment.get",{"id":a_support["assessmentId"]})["validity"]=="stale"
        assert s.read("claim.assessment.get",{"id":dependent["assessmentId"]})["validity"]=="stale"
        assert s.read("claim.get",{"id":cid})["assessmentState"]=="stale"
        audit_failure("revision.conflict",lambda:s.write("claim.assess",p | {"assessmentMethod":"deterministic_rule",
            "evidenceSetFingerprint":a_support["evidenceSetFingerprint"]}))
        support2=assess(s,checked["claimRevisionId"])
        assert support2["evidenceSetFingerprint"]!=a_support["evidenceSetFingerprint"]
        assert len(s.read("claim.assessment.list",{"claimRevisionId":checked["claimRevisionId"]})["items"])==2
        status["B2-11"] = "PASS (exact basis, staleness); BLOCKED (simultaneous independent authoritative reviewers)"
        left=KnowledgeClient(project,work/"race-left",binary)
        right=KnowledgeClient(project,work/"race-right",binary)
        with left,right,ThreadPoolExecutor(2) as executor:
            def race(item):
                actor, name=item
                try:
                    actor.call("claim.revise",revise(active,links(a,b),rationale=name),base=s.base,idempotency_key=uuid.uuid4().hex)
                    return "won"
                except KnowledgeError as exc:
                    return exc.code
            assert sorted(executor.map(race,[(left,"one"),(right,"two")]))==["knowledge.version_conflict","won"]
        s.refresh()
        status["B2-06"] = "PASS"
        text_path.write_text(sentence+"\nNew scope.\n",encoding="utf-8")
        s.refresh()
        assert s.read("evidence.get",{"id":id})["currentness"]=="stale"
        assert s.write("evidence.verify",{"id":id})["result"]=="unavailable"
        moved=s.write("evidence.register",read_registration(source_read(s,"doc-1",2,2)) | {
            "lineage":{"kind":"corrects","evidenceId":id,"reason":"Second line on another snapshot"}})
        assert moved["evidenceId"]!=id and sha(raw)==immutable
        assert s.read("evidence.get",{"id": moved["evidenceId"]})["lineage"][0]["priorEvidenceRef"]==id
        assert s.read("evidence.get",{"id":id})["verificationHistory"]["items"][0]["result"]=="verified"
        status["B2-03"] = "PASS"
        timings={}
        for name, args in (("single",{"id":id}),("paged",{"limit":2})):
            start=time.monotonic()
            result=s.read("evidence.get" if name=="single" else "evidence.search",args)
            import json
            timings[name]={"endToEndMilliseconds":round((time.monotonic()-start)*1000,2),
                           "valueBytes":len(json.dumps(result,ensure_ascii=True,separators=(",",":")).encode("ascii"))}
        page=s.read("evidence.search",{"limit":2})
        assert len(page["items"])==2 and page["nextOffset"]==2
        next_page=s.read("evidence.search",{"limit":2,"offset":page["nextOffset"]})
        assert not ({x["evidenceId"] for x in page["items"]}&{x["evidenceId"] for x in next_page["items"]})
        audit_failure("knowledge.schema",lambda:s.read("evidence.search",{"limit":129}),"ListArguments.evidence.search.limit")
        status["B2-15"] = "PASS"
        assert official(project)==baseline | {"design.txt":sha(text_path)}
        result={"status":status,"measurements":timings,
                "nonPcb":{"source":"synthetic text and test report","designClaimId":design_claim["claim"]["claimId"],
                          "observedClaimId":observed["claim"]["claimId"],"assessments":software,
                          "testEvidenceVerification":report["verification"]},
                "sample":{"evidenceVerification":one["verification"],"claimRevision":checked,"claimAssessment":a_support}}
    save(work/"results.json",result)
    print(result["status"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",required=True,type=Path)
    parser.add_argument("--binary",type=Path,default=ROOT/"NRTS.exe")
    options=parser.parse_args()
    run(options.work,options.binary)
