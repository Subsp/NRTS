"""Stable domain issues; transitions are append-only within each archive revision."""
from hashlib import sha256
import json


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def create(scope, dimension, code, subject, reason, **details):
    def stable(value):
        if isinstance(value,dict):
            return {k:stable(v) for k,v in value.items() if k not in ("read_id","taskDirectory")}
        if isinstance(value,list): return [stable(v) for v in value]
        return value
    identity = canonical([scope, dimension, code, stable(subject)])
    return {"id": "issue-" + sha256(identity.encode()).hexdigest()[:32],
            "scope": scope, "dimension": dimension, "code": code, "subject": subject,
            "reason": reason, "details": details, "status": "open",
            "events": [{"operation": "open", "reason": reason}]}


def mark(issue, operation, reason, **details):
    statuses = {"investigate": "investigating", "correct": "proposed",
                "verify": "resolved", "defer": "pending"}
    issue["status"] = statuses[operation]
    issue["events"].append({"operation": operation, "reason": reason, **details})


def route(code):
    if code.startswith("kernel."): return "repair_draft"
    if code.startswith("competition."): return "resolve_conflicts"
    if code.startswith("visual."): return "review_visual"
    if code.startswith("semantic."): return "review_semantics"
    if code.startswith(("evidence.", "version.", "design.", "reading.")): return "repair_evidence"
    if code.startswith("identity.") or "object.identity" in code or "port.ambiguous" in code: return "investigate_identity"
    if code.startswith("context."): return "investigate_context"
    return "repair_candidate"


def classify(item):
    code = item.get("issueCode") or "candidate.unresolved"
    if code != "model.gap" and code != "candidate.unresolved": return code
    reason = item.get("reason", "")+" "+" ".join(item.get("issues",[]))
    if any(word in reason for word in ("同名", "身份", "消歧")): return "identity.ambiguous"
    if any(word in reason for word in ("构型", "工况", "模拟", "实物")): return "context.distinction"
    return code


def archive_issues(result, reading):
    found = {i["id"]: i for i in reading}
    def record(code, subject, reason, operation, **details):
        issue = create(result["scope"], result["dimension"], code, subject, reason, **details)
        mark(issue, operation, reason)
        found.setdefault(issue["id"], issue)
    for item in result["invalidEvidence"] + result["deferred"]:
        reason = item.get("reason") or "；".join(item.get("issues", [])) or "待核"
        raw = item.get("candidate") or item.get("subject") or item.get("evidence") or reason
        record(classify(item), raw, reason, "defer")
    for review in result.get("agentConflictReviews", []):
        record("competition.alternatives", review["group"], review["reason"],
               "verify" if review["status"] == "recommended" else "defer", review=review)
    from agent_semantics import required
    semantic = {i["key"]:i for i in result.get("agentSemanticReviews", [])}
    visual = {i["key"]:i for i in result.get("agentVisualReviews", [])}
    for row in result["selectionRows"]:
        if not required(row): continue
        key = row["key"]
        is_visual = any(e.get("needsVisualReview") for e in row["evidence"])
        entry = (visual if is_visual else semantic).get(key, {})
        if is_visual or entry.get("verdict") != "supported":
            record("visual.human_approval" if is_visual else "semantic.insufficient",
                   key, entry.get("reason") or "未取得独立核验支持", "defer", review=entry)
    for issue in found.values(): issue["taskType"] = route(issue["code"])
    return list(found.values())
