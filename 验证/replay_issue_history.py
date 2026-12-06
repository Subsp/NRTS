"""Replay archived responses against verified file snapshots. No model processes are started."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"智能体"))
import generate as g
import layer_build as lb
from easyeda import EXTENSIONS,range_context
from parallel_read import journal
from evidence_repair import evaluate


def migrated(event, docs):
    path=Path(docs[event["doc"]]["path"])
    if path.suffix.lower() not in EXTENSIONS or event.get("tool")!="read_text":return event
    source=g.native_source(str(path),event["sha256"])
    start,end=event.get("requestedStart",event["start"]),event.get("requestedEnd",event["end"])
    body="\n".join(source.lines[start-1:end])
    offset=event.get("offset",0)
    # Never import old locations by line number alone.
    if (body[offset:offset+16000]!=event["text"] or
        start+body[:offset].count("\n")!=event["start"] or
        event["start"]+event["text"].count("\n")!=event["end"]):
        return event
    return {**event,"documentId":docs[event["doc"]].get("documentId"),
            "designContexts":range_context(source.design_scopes,event["start"],event["end"])}


def old_valid(row,doc,events):
    facts={}
    for proof in row["evidence"]:
        try:
            # The old range checker had no native-context field; civil source formats share
            # the very same text-window predicate. Version semantics are tested separately.
            if events[proof["read_id"]]["doc"]!=doc["id"]:continue
            facts[proof["id"]]=g.checked_evidence(proof,events,{doc["id"]:{**doc,"file":"historical-window.txt"}})
        except (ValueError,KeyError,TypeError):pass
    def valid(f):
        v=f.get("versionScope")
        if not v:return True
        a=facts.get(v["anchor"])
        return a and not a["needsVisualReview"] and g.version_anchor(v["component"],v["revision"],a["text"])
    return {k for k,f in facts.items() if valid(f)}


def run(history):
    run,=history.glob("拓扑候选记录/*/初建-*")
    dirs={g.read_json(p/"待语义复核.json")["dimension"]:p for p in run.glob("dim-*")}
    cat=g.read_json(next(iter(dirs.values()))/"来源清单.json")
    docs={d["id"]:d for d in cat["documents"]}
    for d in docs.values():
        if d["readable"] and lb.digest(d["path"])!=d["digest"]:raise ValueError("源快照不匹配："+d["id"])
    rules=g.project_rules(Path(cat["projectRoot"]),persist_defaults=False)
    summaries={};cache={};keys={};changes=[]
    for dim,directory in dirs.items():
        old=g.read_json(directory/"待语义复核.json")
        summaries[dim]={"counts":Counter(),"issues":Counter(),"corrections":Counter(),"candidateBefore":Counter(
             r["kind"] for r in old["selectionRows"]),"oldEvidenceAfterValidation":len(old["evidence"])}
        for d in docs.values():
            keys[d["id"],dim]=lb.key(["reading-4-agent-contract",1,rules["version"],dim,old["definition"],d["owner"],d["file"],d["digest"]])
    for directory in sorted(run.glob("read-*")):
        original={e["read_id"]:e for e in journal(directory) if "read_id" in e}
        ev={k:migrated(e,docs) for k,e in original.items()}
        proof_schema=g.read_json(directory/"schema.json")["properties"]["assessments"]["items"]["properties"]["evidence"]["items"]
        for row in g.read_json(directory/"proposal.json")["assessments"]:
            dim=row["dimension"];doc=docs[row["doc"]];s=summaries[dim]
            old=g.read_json(dirs[dim]/"待语义复核.json")
            was_accepted=any(r["doc"]==doc["id"] for r in old["readings"])
            independent=old_valid(row,doc,original)
            new=evaluate(g,row,doc,ev,proof_schema,cat["scope"])
            proven={p["id"] for p in new["facts"]}
            open_issues=[i for i in new["issues"] if i["status"]!="resolved"]
            c=s["counts"];c["assessments"]+=1;c["rawEvidence"]+=len(row["evidence"])
            c["oldAcceptedAssessmentEvidence"]+=len(row["evidence"]) if was_accepted else 0
            c["oldStrictValidInherited"]+=len(independent) if was_accepted else 0
            c["previousCollateralLoss"]+=len(independent) if not was_accepted else 0
            c["recoveredCollateral"]+=len(independent & proven) if not was_accepted else 0
            c["newValidInherited"]+=len(proven);c["needsRereadIssues"]+=len(open_issues)
            c["deterministicRepairs"]+=len(new["repairs"])
            c["validFromRejectedAssessments"]+=len(proven) if not was_accepted else 0
            s["issues"].update(i["code"] for i in open_issues)
            for x in new["repairs"]:
                code=next(i["code"] for i in new["issues"] if i["id"]==x["issueId"])
                s["corrections"][code]+=1
                changes.append({"dimension":dim,"doc":doc["id"],"id":x["corrected"]["id"],"code":code,
                                "readId":x["event"]["read_id"],"verifiedClaim":x["corrected"]["id"] in proven})
            event_ids={p["read_id"] for p in new["facts"]}|{row["read_id"]}
            cache[keys[doc["id"],dim]]={**new,"events":[ev[i] for i in event_ids if i in ev],
                                        "finding":"部分通过" if open_issues and proven else "待核" if open_issues else row["finding"],"note":""}
    # Old synthesis outputs are immutable; absent calls cannot be reconstructed.
    for dim,directory in dirs.items():
        s=summaries[dim];raw=directory/"proposal.json"
        if not raw.exists():
            s["candidateAfter"]=None;s["candidateReplayStatus"]="无历史汇总响应";continue
        original=g.read_json(directory/"待语义复核.json")
        old_proposal=g.read_json(raw)
        def fake(cli,folder,prompt,schema):
            if "conflictReviews" in schema["properties"]:
                g.save(folder/"proposal.json",{"conflictReviews":[]});return
            g.save(folder/"proposal.json",old_proposal)
            existing={e["read_id"] for e in journal(folder) if "read_id" in e}
            with (folder/"阅读记录.jsonl").open("a",encoding="utf8") as stream:
                for e in journal(directory):
                    if e.get("read_id") and e["read_id"] not in existing:
                        stream.write(json.dumps(migrated(e,docs),ensure_ascii=False)+"\n")
        with tempfile.TemporaryDirectory() as tmp, patch.object(g,"ask_model",fake):
            report=g.read_json(Path(lb.synthesize(Path(tmp)/"dim",{**cat,"projectSnapshot":None},rules,dim,cache,keys,[],"offline")))
        s["candidateAfter"]=Counter(r["kind"] for r in report["selectionRows"])
        s["newEvidenceAfterValidation"]=len(report["evidence"])
        s["rejectionsBefore"]=Counter(i.get("issueCode","unclassified") for i in original["deferred"] if i.get("candidate"))
        s["rejectionsAfter"]=Counter(i.get("issueCode","unclassified") for i in report["deferred"] if i.get("candidate"))
    return {"dimensions":summaries,"corrections":changes}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history",type=Path);parser.add_argument("output",type=Path)
    args=parser.parse_args()
    result=run(args.history)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print({d:v["counts"] for d,v in result["dimensions"].items()})
