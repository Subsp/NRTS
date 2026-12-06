"""Exercise the deterministic hypothesis evaluation against committed exact inputs."""
import argparse
import json
from pathlib import Path
import subprocess

from hypothesis_core_driver import CoreDriver, cite, compile_driver, evidence_link, exact, patch_revision, propose, scoped, store_record
from hypothesis_lifecycle_regression import identity_proposition, lifecycle, status
from hypothesis_obligation_regression import obligation
from hypothesis_revision_regression import identity
from knowledge_b2_regression import binding, native_ref, native_registration, project_ref, read_registration, source_read
from knowledge_core_regression import KnowledgeClient, Session, failed, fixture, official, read, save
from native_facts_regression import modern, parse, PCB
from trusted_review_regression import compile_runner


def assert_input(witness):
    assert witness["inputFingerprint"]==identity("HypothesisEvaluationInput/1",witness["inputManifest"])


def input_test(work):
    work.mkdir(parents=True,exist_ok=False)
    project,source,_=fixture(work)
    runner=compile_driver(work/"runner")
    with KnowledgeClient(project,work/"audit") as client:
        s=Session(client);core=CoreDriver(runner,project,s)
        prop=identity_proposition()
        read_event=source_read(s,"doc-1")
        registered=s.write("evidence.register",read_registration(read_event))
        link=evidence_link(project,registered)
        premise=s.write("claim.propose",{"statement":{"subject":prop["subjectRef"],"predicate":prop["predicate"],
            "object":prop["objectRef"],"qualifiers":prop["qualifiers"]},"scope":prop["scope"],"evidenceLinks":[
                {"evidenceId":registered["evidenceId"],"role":"supports","obligation":"identity_correspondence"}]})
        head=premise["head"]
        assessment=s.write("claim.assess",{"claimRevisionId":head["claimRevisionId"],"assessmentMethod":"deterministic_rule","policyId":"nrts-claim/2"})
        proposed=propose(core,"identity_mapping","identity_ambiguity",prop)
        view=core.write("hypothesis.revise",patch_revision(proposed,"Pin a precise basis.",evidenceLinks=[link],
            evidenceObligations=[obligation(requiredObservations={"contentHash":read_event["contentHash"]})],
            premiseClaimRevisionRefs=[exact("claim_revision",head["claimRevisionId"],head)]))
        args=scoped(view)|{"revisionId":view["head"]["hypothesisRevisionId"]}
        original=core.inspect_evaluation_input(args);assert_input(original)
        assert original==core.inspect_evaluation_input(args)
        graph=original["inputManifest"]
        assert graph["failure"] is None and graph["hypothesisRevisionFingerprint"]==view["head"]["contentFingerprint"]
        assert graph["issueOccurrenceFingerprint"]==view["hypothesis"]["issueOccurrenceFingerprint"]
        assert graph["links"][0]["sourceRef"]["snapshotId"]==read_event["sourceRef"]["snapshotId"]
        assert graph["links"][0]["verifications"][0]["policyVersion"]==registered["verification"]["policyVersion"]
        assert graph["premises"][0]["assessments"][0]["assessmentId"]==assessment["assessmentId"]
        assert graph["premises"][0]["assessments"][0]["inputFingerprint"]==identity("HypothesisClaimAssessmentInput/1",head["claimRevisionId"],
            assessment["evidenceSetFingerprint"],assessment["premiseSetFingerprint"],assessment["policyId"],assessment["policyVersion"],assessment["validatorId"])
        assert graph["premises"][0]["reviewSummaryRef"]["id"]==identity("HypothesisReviewSummary/1","fixture",head["claimRevisionId"],
            assessment["evidenceSetFingerprint"],graph["premises"][0]["reviewPolicyId"],graph["premises"][0]["reviewPolicyVersion"])
        active=lifecycle(core,"activate",view)
        assert active["lifecycle"]=="active" and core.inspect_evaluation_input(args)==original
        bytes_before=source.read_bytes()
        try:
            source.write_text("The artifact snapshot changed.",encoding="utf-8")
            stale=core.inspect_evaluation_input(args);assert_input(stale)
            assert stale["inputFingerprint"]!=original["inputFingerprint"] and stale["inputManifest"]["links"][0]["currentness"]=="stale"
            assert not stale["inputManifest"]["premises"][0]["assessments"][0]["current"]
        finally:
            source.write_bytes(bytes_before)
        assert core.inspect_evaluation_input(args)==original
    save(work/"input-vector.json",original)
    return {"exactInputClosure":"PASS","independentInputFingerprint":"PASS","staleRecomputation":"PASS",
            "lifecycleIndependence":"PASS","fingerprint":original["inputFingerprint"]}


def evaluation_request(view):
    return cite(view)|{"revisionId":view["head"]["hypothesisRevisionId"]}


def evaluate(core,view,expected):
    result=core.write("hypothesis.evaluate",evaluation_request(view))
    assert result["evaluation"]["verdict"]==expected,result["evaluation"]["findings"]
    assert_input(result["evaluation"])
    return result


def review_test(work,driver):
    project,source,_=fixture(work)
    source.write_text("The fixture record confirms that A and B designate the same modelled entity.\n"
                      "The fixture record explicitly uses A and B for two different modelled entities.\n",encoding="utf-8")
    (project/"report.log").write_text("Comparative context.\nOutside this assignment.\n",encoding="utf-8")
    baseline=official(project)
    runner=compile_runner(work)
    result=subprocess.run([runner,project,work/"review-fixtures.json","evaluation-inputs"],capture_output=True,timeout=180)
    assert result.returncode==0,result.stderr.decode("utf-8","replace")
    input_refs=read(work/"review-fixtures.json"); row={}
    with KnowledgeClient(project,work/"audit") as client:
        s=Session(client);core=CoreDriver(driver,project,s)
        for current,revision_id in input_refs.items():
            prop=identity_proposition();prop["qualifiers"]={"fixtureCase":current}
            view=propose(core,"identity_mapping","identity_ambiguity",prop)
            premise=store_record(project,"claims",revision_id)
            view=core.write("hypothesis.revise",patch_revision(view,"Use the exact scoped review claim.",
                premiseClaimRevisionRefs=[exact("claim_revision",revision_id,premise)]))
            old=s.read("review.summary.get",{"claimRevisionId":revision_id,"scope":"fixture"})
            assert old["status"]==current
            expected="disputed" if current=="disputed" else "inconclusive"
            result=evaluate(core,view,expected)
            assert result["evaluation"]["reviewSummaryRefs"] and status(s,view)==view
            assert s.read("review.summary.get",{"claimRevisionId":revision_id,"scope":"fixture"})==old
            row[current]=expected
    assert official(project)==baseline
    return row


def evaluation_test(work):
    work.mkdir(parents=True,exist_ok=False)
    project,_,_=fixture(work)
    native=project/"layout.epro2";native.write_bytes(modern())
    meta=read(project/"对象.json");meta["documentIds"][native.name]="native-1";save(project/"对象.json",meta)
    pack=parse(native.read_bytes(),"fixture","native-1")
    pad=[e for e in pack["entities"] if e["kind"]=="Pad" and e["nativeKey"][0]==PCB]
    membership={f["subjectRef"]:f for f in pack["facts"] if f["predicate"]=="padOnNet" and f["subjectRef"] in {p["id"] for p in pad}}
    grouped={}
    for f in membership.values():
        grouped.setdefault(f["objectRef"],[]).append(f)
    same=next(v[:2] for v in grouped.values() if len(v)>=2)
    different=[same[0],next(v[0] for v in grouped.values() if v[0]["objectRef"]!=same[0]["objectRef"])]
    runner=compile_driver(work/"runner")
    baseline=official(project)
    evaluations={}
    with KnowledgeClient(project,work/"audit") as client:
        s=Session(client);core=CoreDriver(runner,project,s)
        evidence={}
        for f in same+[different[1]]:
            evidence[f["factId"]]=s.write("evidence.register",native_registration(s,"native-1",pack["sha256"],pack,f))

        def native_case(facts,usage):
            a,b=[native_ref(pack,f["subjectRef"]) for f in facts]
            prop={"subjectRef":a,"predicate":{"id":"connectivity.same_net","version":1},"objectRef":b,"qualifiers":{},
                  "scope":identity_proposition()["scope"]|{"designSnapshotRefs":[binding(pack,"native-1")]}}
            view=propose(core,"design_connectivity","claim_contradiction",prop)
            links=[evidence_link(project,evidence[f["factId"]],usage) for f in facts]
            return view, prop, links

        view,prop,links=native_case(same,"supports")
        evaluations["missingEvidence"]=evaluate(core,view,"inconclusive")["evaluation"]["hypothesisEvaluationId"]
        assert s.read("issue.get",{"id":view["hypothesis"]["issueId"]})["status"]=="open"
        condition=obligation(kind="native_net_membership",requiredSourceKinds=["native_fact"],minimumEvidenceCount=2)
        only_one=condition|{"minimumEvidenceCount":1}
        another=only_one|{"requiredScope":{"projectScope":"fixture","engineeringScope":prop["scope"]}}
        reuse=core.write("hypothesis.revise",patch_revision(view,"Check exclusive allocation.",evidenceLinks=links[:1],evidenceObligations=[only_one,another]))
        got=s.read("hypothesis.obligations.get",scoped(reuse))
        assert sorted(r["status"] for r in got["obligationResults"])==["satisfied","unsatisfied"]
        view=core.write("hypothesis.revise",patch_revision(reuse,"Use both exact pads.",evidenceLinks=links,evidenceObligations=[condition]))
        args=evaluation_request(view)
        failed("hypothesis.unauthorized",lambda:s.write("hypothesis.evaluate",args))
        failed("knowledge.schema",lambda:core.write("hypothesis.evaluate",args|{"verdict":"provisionally_supported"}))
        prior=client.call("project.snapshot");issue=s.read("issue.get",{"id":view["hypothesis"]["issueId"]})
        failed("knowledge.io",lambda:core.call("hypothesis.evaluate",args,basis=prior,key="fail-eval",fault=True))
        assert client.call("project.snapshot")["knowledgeSequence"]==prior["knowledgeSequence"]
        record=evaluate(core,view,"provisionally_supported")["evaluation"]
        evaluations["supported"]=record["hypothesisEvaluationId"]
        assert record["obligationResults"][0]["status"]=="satisfied" and len(record["directRuleFindings"][0]["factRefs"])==2
        assert status(s,view)==view and s.read("issue.get",{"id":view["hypothesis"]["issueId"]})==issue
        again=core.call("hypothesis.evaluate",args)
        assert again["value"]["evaluation"]==record and again["eventRef"] is None
        active=lifecycle(core,"activate",view)
        assert evaluate(core,active,"provisionally_supported")["evaluation"]==record
        ref_id=record["hypothesisEvaluationId"]
        query={"id":ref_id,"scope":"fixture"}
        failed("reference.cross_project",lambda:s.read("hypothesis.evaluation.get",query|{"projectId":"wrong"}))
        source=native.read_bytes()
        try:
            native.write_bytes(source+b"\n")
            stale=s.read("hypothesis.evaluation.currentness",query)
            assert stale["evaluation"]==record and stale["currentness"]=="stale"
            next_record=evaluate(core,active,"inconclusive")["evaluation"]
            assert next_record["obligationResults"][0]["status"]=="stale" and next_record["hypothesisEvaluationId"]!=ref_id
            evaluations["staleInput"]=next_record["hypothesisEvaluationId"]
        finally:
            native.write_bytes(source)
        assert s.read("hypothesis.evaluation.get",query)["currentness"]=="current"
        (project/".nrts/knowledge/v1/indexes/dependencies.json").unlink()
        s.refresh();s.write("store.rebuild_indexes",{})
        assert s.read("hypothesis.evaluation.get",query)["evaluation"]==record
        assert s.read("hypothesis.evaluations.list",scoped(active)|{"revisionId":record["hypothesisRevisionId"]})["total"]==2

        second,_,links_b=native_case(different,"contradicts")
        second=core.write("hypothesis.revise",patch_revision(second,"Pin fully scoped distinct-net facts.",evidenceLinks=links_b))
        evaluations["directRefutation"]=evaluate(core,second,"provisionally_refuted")["evaluation"]["hypothesisEvaluationId"]

        s.refresh()
        claim=s.write("claim.propose",{"statement":{"subject":prop["subjectRef"],"object":prop["objectRef"],"predicate":prop["predicate"],"qualifiers":{}},
            "scope":prop["scope"],"evidenceLinks":[{"evidenceId":r["evidenceRef"]["id"],"role":"supports","obligation":"scoped_pad_memberships"} for r in links]})
        claim_revision=claim["head"]
        assessment=s.write("claim.assess",{"claimRevisionId":claim_revision["claimRevisionId"],"assessmentMethod":"deterministic_rule","policyId":"nrts-claim/2"})
        assert assessment["verdict"]=="supported"
        core.fixture("fixture-opposite-assessment",{"id":assessment["assessmentId"]})
        proof=exact("claim_revision",claim_revision["claimRevisionId"],claim_revision)
        active=core.write("hypothesis.revise",patch_revision(active,"Test competing rule findings for the same exact claim.",premiseClaimRevisionRefs=[proof]))
        result=evaluate(core,active,"disputed")["evaluation"]
        assert result["supportingClaimAssessmentRefs"] and result["contradictingClaimAssessmentRefs"]
        evaluations["deterministicConflict"]=result["hypothesisEvaluationId"]

        body=identity_proposition();body["predicate"]={"id":"system.implements","version":1}
        empty=propose(core,"other_registered","test_failure",body)
        evaluations["noPolicy"]=evaluate(core,empty,"unassessed")["evaluation"]["hypothesisEvaluationId"]
        a=propose(core,"identity_mapping","identity_ambiguity",identity_proposition("identity.distinct_project_records"))
        prop=identity_proposition("identity.distinct_project_records");prop["objectRef"]=project_ref("fixture")
        issue=s.read("issue.get",{"id":a["hypothesis"]["issueId"]})
        b=propose(core,"identity_mapping","identity_ambiguity",prop,issue=issue)
        assert a["hypothesis"]["issueId"]==b["hypothesis"]["issueId"]
        for label,view in (("coexistingA",a),("coexistingB",b)):
            evaluations[label]=evaluate(core,view,"provisionally_supported")["evaluation"]["hypothesisEvaluationId"]
    assert official(project)==baseline
    review=work/"reviews";review.mkdir()
    return {"verdictCases":evaluations,"reviewPrecedence":review_test(review,runner),"exclusiveEvidenceReuse":"PASS",
            "publicationReplayAndRebuild":"PASS","separateIssueAndLifecycle":"PASS","modelCalls":0}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,required=True)
    parser.add_argument("--evaluate",action="store_true")
    arguments=parser.parse_args()
    test=evaluation_test if arguments.evaluate else input_test
    print(json.dumps(test(arguments.work.resolve())))
