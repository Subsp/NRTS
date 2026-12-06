"""Read-only cross references for frozen archives and their original review roles."""
from pathlib import Path
import hashlib
import json


def refinement_archive(archive):
    path = Path(archive)
    raw = path.read_bytes()
    draft = json.loads(raw.decode("utf-8-sig"))
    identity = hashlib.sha256(raw).hexdigest()
    rows = []
    for row in draft.get("selectionRows", []):
        rows.append({
            "legacyRowKey": row["key"],
            "operation": {"type":"adopt_candidate","key":row["key"]},
            "proofs": [{"legacyProofId":p.get("id"),"readId":p.get("read_id"),
                        "documentId":p.get("documentId"),"sha256":p.get("sha256"),
                        "start":p.get("start"),"end":p.get("end"),"designScope":p.get("designScope"),
                        "needsVisualReview":p.get("needsVisualReview",False)}
                       for p in row.get("evidence",[])],
            "nativeAdmission": "unverified"
        })
    return {"archiveSha256":identity,"scope":draft.get("scope"),"baseProjectRevision":draft.get("agentBaseRevision"),
            "rows":rows,"legacyIssues":draft.get("issues",[]),
            "legacyIndependentReviews":draft.get("agentSemanticReviews",[])}


def review_history(decision_file):
    source = Path(decision_file)
    raw = source.read_bytes()
    saved = json.loads(raw.decode("utf-8-sig"))
    return {"legacyReviewHash":hashlib.sha256(raw).hexdigest(),
            "historicalReviewRecords":saved.get("semanticHistory",[]),
            "knowledgeApproval":None}
