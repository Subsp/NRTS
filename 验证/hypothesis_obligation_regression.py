"""Check the published obligation contract and registry through the release command."""
import argparse
import json
from pathlib import Path
import shutil

from hypothesis_revision_regression import identity, preserved_bytes
from hypothesis_core_driver import CoreDriver, compile_driver, evidence_link, patch_revision, propose, scoped
from knowledge_b2_regression import project_ref, read_registration, source_read
from knowledge_core_regression import KnowledgeClient, Session, failed, fixture, official, read


def obligation(scope="fixture", kind="exact_source_statement", **updates):
    return {"requirementType":kind,"requirementRegistryVersion":1,"description":"Inspect the exact source.",
            "requiredSourceKinds":["text_span"],"requiredScope":{"projectScope":scope},"requiredPredicates":[],
            "requiredClaimRevisionRefs":[],"requiredVerificationPolicy":"nrts-source/2","minimumEvidenceCount":1,
            "requiredObservations":{},"mandatory":True}|updates


def test_registry(work, archived):
    work.mkdir(parents=True,exist_ok=False)
    project=work/"project"
    shutil.copytree(archived/"project",project)
    previous=preserved_bytes(project)
    old_official=official(project)
    original=read(archived/"results.json")
    hid=original["hypothesisId"]
    with KnowledgeClient(project,work/"audit") as client:
        s=Session(client)
        args={"hypothesisId":hid,"scope":"fixture"}
        op="hypothesis.obligations.validate"
        base=obligation()
        registry=s.read("hypothesis.requirements.list",{})
        assert len(registry["items"])==12
        assert registry["fingerprint"]==identity("EvidenceRequirements/1",1,registry["items"])
        verifiers={k["requirementType"]:k["observationVerifierId"] for k in registry["items"]}
        assert verifiers["assembly_record"] is None and verifiers["native_parent_link"]=="native_parent/1"

        def verify(*obligations):
            return s.read(op,args|{"evidenceObligations":list(obligations)})["evidenceObligations"]

        row,=verify(base,base,base|{"requiredSourceKinds":["text_span","text_span"]})
        expected=identity("HypothesisEvidenceObligation/1",hid,{k:v for k,v in base.items() if k!="description"})
        assert row["obligationId"]==expected
        assert verify(base|{"description":"Other description"})[0]["obligationId"]==expected
        observed=base|{"requiredObservations":{"contentHash":"1"*64}}
        assert len({v["obligationId"] for v in verify(base,observed)})==2
        for code,options in [
            ("hypothesis.requirement_unknown",{"requirementType":"unknown"}),
            ("hypothesis.requirement_unknown",{"requirementRegistryVersion":2}),
            ("hypothesis.requirement_parameters",{"requiredSourceKinds":["native_fact"]}),
            ("hypothesis.requirement_parameters",{"minimumEvidenceCount":33}),
            ("hypothesis.requirement_parameters",{"requiredVerificationPolicy":"some-other-policy"}),
            ("hypothesis.requirement_parameters",{"requiredPredicates":[{"id":"unknown","version":1}]}),
            ("scope.invalid",{"requiredScope":{"projectScope":"a"}}),
            ("knowledge.schema",{"requiredObservations":{"contentHash":"missing"}}),
            ("knowledge.schema",{"requiredObservations":{"invented":True}}),
            ("knowledge.schema",{"satisfiedByEvidenceRefs":[]}),
            ("knowledge.schema",{"status":"satisfied"}),
            ("knowledge.schema",{"verdict":"supported"}),
        ]:
            failed(code,lambda:verify(base|options))
        failed("hypothesis.obligation_conflict",lambda:verify(base,base|{"description":"Conflicting description"}))
    assert preserved_bytes(project)==previous==preserved_bytes(archived/"project") and official(project)==old_official
    return {"registry":"PASS","strictInput":"PASS","identities":"PASS","unchangedHistoricalFiles":len(previous),"registryFingerprint":registry["fingerprint"]}


def test_matching(work):
    folder=work/"matching";folder.mkdir()
    project,source,_=fixture(folder)
    original=official(project)
    runner=compile_driver(folder/"runner")
    with KnowledgeClient(project,folder/"audit") as client:
        s=Session(client);core=CoreDriver(runner,project,s)
        engineering={"projectScope":"fixture","engineeringStage":"designed","designSnapshotRefs":[],
                     "configuration":{"state":"unknown"},"conditions":[]}
        prop={"subjectRef":project_ref("a"),"predicate":{"id":"identity.same_entity","version":1},"objectRef":project_ref("b"),
              "scope":engineering,"qualifiers":{}}
        s.refresh()
        reader=source_read(s,"doc-1");registration=s.write("evidence.register",read_registration(reader))
        link=evidence_link(project,registration)
        view=propose(core,"identity_mapping","identity_ambiguity",prop)
        issue_id=view["hypothesis"]["issueId"]
        issue_before=s.read("issue.get",{"id":issue_id})
        check=obligation(requiredObservations={"contentHash":reader["contentHash"]})
        alternate=check|{"requiredSourceKinds":[]}
        distinct=check|{"minimumEvidenceCount":2}
        human=obligation(kind="interface_pin_mapping")
        ignored=obligation(kind="assembly_record")
        obligation_set=[check,alternate,distinct,human,ignored]
        args=patch_revision(view,"Attach normalized conditions.",evidenceObligations=obligation_set,evidenceLinks=[link])
        base=client.call("project.snapshot")
        receipt=core.call("hypothesis.revise",args,basis=base)
        current=receipt["value"]
        assert receipt["knowledgeSequence"]==base["knowledgeSequence"]+1 and current["hypothesisSequence"]==view["hypothesisSequence"]
        assert current["head"]["revisionNumber"]==view["head"]["revisionNumber"]+1 and s.read("issue.get",{"id":issue_id})==issue_before
        assert all("status" not in o for o in current["head"]["evidenceObligations"])

        def statuses(v):
            result=s.read("hypothesis.obligations.get",scoped(v))
            return {r["obligationId"]:r["status"] for r in result["obligationResults"]}

        matches=statuses(current)
        assert sorted(matches.values())==["not_applicable","requires_human","satisfied","satisfied","unsatisfied"]
        treated=core.write("hypothesis.revise",patch_revision(current,"Keep context only.",evidenceLinks=[link|{"usage":"context"}]))
        assert treated["head"]["evidenceObligations"]==current["head"]["evidenceObligations"]
        assert "satisfied" not in statuses(treated).values()
        fresh=core.write("hypothesis.revise",patch_revision(treated,"Restore source support.",evidenceLinks=[link]))
        old=source.read_bytes()
        try:
            source.write_text("Modified to exercise stale currentness.",encoding="utf-8")
            assert "stale" in statuses(fresh).values() and "satisfied" not in statuses(fresh).values()
        finally:
            source.write_bytes(old)
        failed("knowledge.schema",lambda:core.write("hypothesis.revise",patch_revision(fresh,"Reject null.",evidenceObligations=None)))
        cleared=core.write("hypothesis.revise",patch_revision(fresh,"Clear only current obligations.",evidenceObligations=[]))
        assert cleared["head"]["evidenceObligations"]==[] and cleared["head"]["evidenceLinks"]==fresh["head"]["evidenceLinks"]
        previous=s.read("hypothesis.obligations.get",scoped(fresh)|{"revisionId":fresh["head"]["hypothesisRevisionId"]})
        assert previous["evidenceObligations"]==fresh["head"]["evidenceObligations"]
    assert official(project)==original
    return {"appendAndClear":"PASS","usageAndDistinctEvidence":"PASS","humanAndApplicability":"PASS","stale":"PASS",
            "selectedStatuses":sorted(matches.values())}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--match",action="store_true")
    args=p.parse_args()
    result=test_registry(args.work.resolve(),args.archive.resolve())
    if args.match:
        result.update(test_matching(args.work.resolve()))
    print(json.dumps(result))
