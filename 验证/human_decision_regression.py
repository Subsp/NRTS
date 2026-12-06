"""Verify the production signed decision ingress using an ephemeral test authority."""
import argparse
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from candidate_v2_regression import CandidateDriver, derive_case, exact, operation_fixture
from hypothesis_core_driver import compile_driver
from knowledge_core_regression import KnowledgeClient, Session, official, read, save
from runtime_audit import canonical

DECISION="NRTS/HumanDecision/1"
REVOCATION="NRTS/HumanDecisionRevoke/1"


def timestamp(now=None):
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%S.%f")+"0Z"


class Signer:
    def __init__(self, runner, instance):
        self.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        self.config=runner.parent/"human-decision-authorities.json"
        ints=self.key.public_key().public_numbers()

        def public(value):
            return b64encode(value.to_bytes((value.bit_length()+7)//8,"big")).decode("ascii")

        self.authority={"authorityId":"fixture-human","keyId":"fixture-public-key",
                        "role":"human_decision","enabled":True,"projectInstanceIds":[instance],
                        "modulus":public(ints.n),"exponent":public(ints.e)}
        self.install()

    def install(self,seconds=None):
        value={"version":"nrts-human-decision-installation/1","authorities":[self.authority]}
        if seconds is not None:
            value["requestLifetimeSeconds"]=seconds
        save(self.config,value)

    def sign(self,domain,payload):
        signature=self.key.sign(canonical([domain,payload]),padding.PKCS1v15(),hashes.SHA256())
        return {"domain":domain,"payload":payload,"signatureAlgorithm":"RSASSA-PKCS1-v1_5-SHA256",
                "signature":b64encode(signature).decode("ascii")}

    def decision(self, request, verdict="approve_for_apply"):
        excluded={"requestId","requesterRef","contentFingerprint","schemaVersion","projectId","createdAt"}
        payload=({k:v for k,v in request.items() if k not in excluded}|
        {"requestRef":exact("decision_request_v2","requestId",request),"verdict":verdict,"reason":"Synthetic reviewed scope",
         "signedAt":timestamp(),"authorityId":self.authority["authorityId"],"keyId":self.authority["keyId"]})
        return self.sign(DECISION,payload)

    def revoke(self, decision):
        payload={key:decision[key] for key in ("scope","projectInstanceId","authorityId","keyId")}
        return self.sign(REVOCATION,payload|{"decisionRef":exact("decision_v2","decisionId",decision),
                                            "reason":"Synthetic withdrawal","signedAt":timestamp()})


def submit(runner, project, packet):
    with TemporaryDirectory(dir=runner.parent) as temp:
        incoming,outgoing=(Path(temp)/p for p in ("signed.json","receipt.json"))
        save(incoming,packet)
        process=subprocess.run([runner,"--human-decision",project,incoming,outgoing],capture_output=True,timeout=30)
        assert outgoing.exists(),process.stderr.decode(errors="replace")
        response=read(outgoing)
        assert process.returncode==(0 if response["ok"] else 1),response
        return response


def prepare(work):
    work.mkdir(parents=True,exist_ok=False)
    runner=compile_driver(work/"driver")
    project,source=operation_fixture(work)
    args=derive_case(work,runner,project,source)
    return runner,project,source,args


def nominate(c,args):
    proposed=c.write("candidate.v2.propose",args)
    validated=c.write("candidate.v2.validate",{"scope":"fixture","id":proposed["head"]["revisionId"]})
    assert validated["verdict"]=="valid",validated
    return proposed,validated


def request(c,validation):
    return c.write("decision.request.create",{"scope":"fixture","id":validation["validationId"]})


def run(work):
    runner,project,source,args=prepare(work)
    before=official(project)
    with KnowledgeClient(project,work/"commands",runner) as client:
        session=Session(client)
        c=CandidateDriver(runner,project,session)
        project_entry=c.core.fixture("managed-register",{})
        first,validation=nominate(c,args)
        denial=c.command("decision.request.create",{"scope":"fixture","id":validation["validationId"]},mode="public-command")
        assert denial["code"]=="candidate.unauthorized"
        v=request(c,validation)
        initial=v["request"]
        seq=session.base["knowledgeSequence"]
        assert len(v["display"]["entries"])==1 and len(v["display"]["basisBindings"])==1
        assert request(c,validation)==v and session.base["knowledgeSequence"]==seq
        signer=Signer(runner,project_entry["instanceId"])
        packet=signer.decision(initial)
        content=packet["payload"]
        assert submit(runner,project,packet|{"domain":"NRTS/IndependentReview/1"})["code"]=="decision.signature_domain"
        assert submit(runner,project,packet|{"payload":content|{"reason":"altered"}})["code"]=="decision.signature"
        assert submit(runner,project,signer.sign(DECISION,content|{"keyId":"fixture-old-review"}))["code"]=="decision.unauthorized"
        assert submit(runner,project,signer.sign(DECISION,content|{"projectInstanceId":"0"*64}))["code"]=="decision.unauthorized"
        assert submit(runner,project,signer.sign(DECISION,content|{"challengeNonce":"0"*64}))["code"]=="decision.binding_mismatch"
        expired=signer.sign(DECISION,content|{"expiresAt":timestamp(datetime.now(timezone.utc)-timedelta(seconds=2))})
        assert submit(runner,project,expired)["code"]=="decision.expired"
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(lambda p:submit(runner,project,p),[packet,signer.decision(initial,"reject")]))
        assert len([x for x in outcomes if x["ok"]])==1,outcomes
        approved=outcomes[0]
        if approved["ok"]:
            assert submit(runner,project,packet)==approved
        else:
            session.refresh()
            subsequent=request(c,validation)["request"]
            packet=signer.decision(subsequent)
            approved=submit(runner,project,packet)
            assert approved["ok"],approved
        decision=approved["result"]["value"]
        assert session.read("decision.get",{"scope":"fixture","id":decision["decisionId"]})["status"]=="approved"
        signer.config.unlink()
        assert session.read("decision.get",{"scope":"fixture","id":decision["decisionId"]})["status"]=="stale"
        signer.install()
        revoke=signer.revoke(decision)
        result=submit(runner,project,revoke)
        assert result["ok"],result
        assert submit(runner,project,revoke)==result
        assert session.read("decision.get",{"scope":"fixture","id":decision["decisionId"]})["status"]=="revoked"

        session.refresh()
        reissued=request(c,validation)["request"]
        rejected=submit(runner,project,signer.decision(reissued,"reject"))
        assert rejected["ok"]
        assert session.read("decision.get",{"scope":"fixture","id":rejected["result"]["value"]["decisionId"]})["status"]=="rejected"
        session.refresh()
        later=request(c,validation)["request"]
        later_packet=signer.decision(later)
        content_edit=({k:v for k,v in args.items() if k!="purpose"}|
            {"candidateId":first["head"]["candidateId"],"expectedHeadRevisionId":first["head"]["revisionId"],
             "changeReason":"Validated basis replaced"})
        c.write("candidate.v2.revise",content_edit)
        assert submit(runner,project,later_packet)["code"]=="revision.conflict"
        assert session.read("decision.request.get",{"scope":"fixture","id":later["requestId"]})["status"]=="stale"
        assert official(project)==before
        save(work/"results.json",{"signedApproval":"PASS","rejectAndRevoke":"PASS","decisionConcurrency":"PASS",
                                  "candidateHeadInvalidation":"PASS","approvalReceipt":approved,
                                  "revocationReceipt":result,"productionKeyInstalled":False})
        print("PASS trusted signature, tampering, scope, expiry, decision race, revocation and candidate-head staleness")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work",type=Path,required=True)
    run(p.parse_args().work.resolve())
