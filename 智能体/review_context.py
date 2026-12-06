"""Deterministic synthesis context, coverage and previous human decisions."""
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from project_output import output_path


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def dimension_signature(catalog, dimension, definition, documents, version):
    objects = [{**{k:v for k,v in obj.items() if k != "ports"},
                "ports":[p for p in obj.get("ports") or [] if p.get("dimension")==dimension]}
               for obj in catalog["objects"]]
    return digest([version, definition, objects, catalog.get("schemaVersion"), catalog.get("identityDecisions"),
                   [e for e in catalog.get("connections",[]) if e["dimension"]==dimension],
                   [s for s in catalog.get("layerSketches",[]) if s["dimension"]==dimension], documents])


def coverage(events):
    size=max((e.get("count",0) for e in events), default=0)
    spans=[];windows={}
    empty=any(e.get("tool")=="inspect_document" and e.get("count")==0 for e in events)
    for e in events:
        if e.get("tool")=="read_text" and "requestedStart" in e:
            window=windows.setdefault((e["requestedStart"],e["requestedEnd"]),{})
            window[e.get("offset",0)]=e.get("nextOffset")
        if e.get("tool")=="read_text" and not e.get("offset") and not e.get("nextOffset"):
            spans.append((e["start"], e["end"]))
        if e.get("tool")=="view_page" and e.get("region")==[0,0,1000,1000]:
            spans.append((e["start"], e["end"]))
    for interval,pieces in windows.items():
        offset=0
        while offset in pieces:
            following=pieces[offset]
            if following is None:spans.append(interval);break
            if following<=offset:break
            offset=following
    ranges=[]
    for start,end in sorted(spans):
        if ranges and start<=ranges[-1][1]+1:
            ranges[-1][1]=max(ranges[-1][1],end)
        else:
            ranges.append([start,end])
    return {"count":size,"unit":next((e.get("unit") for e in events if e.get("unit")),""),
            "complete":empty or bool(size and ranges==[[1,size]]),"empty":empty, "ranges":ranges,
            "searches":[{k:e.get(k) for k in ("query","start","end")} for e in events if e.get("tool")=="find_in_document"]}


def previous_run(base, run, catalog, result):
    """Find the last matching regular generation, including pre-index archives."""
    pointer=base/("复核索引-"+digest([str(Path(catalog["projectRoot"]).resolve()).casefold(),catalog["projectId"],result["scope"],result["dimension"]])[:20]+".json")
    if pointer.is_file():
        folder=base/json.loads(pointer.read_text(encoding="utf-8"))["folder"]
        if folder.parent.resolve()==base.resolve() and folder.name.startswith("取证-") and (folder/"待语义复核.json").is_file():
            prior_decisions(folder/"待语义复核.json",result);return pointer
    states=sorted(base.glob("取证-*/复核状态.json"),key=lambda f:f.stat().st_mtime_ns,reverse=True)
    for state in states:
        if state.parent==run:continue
        metadata=state.parent/"来源清单.json";archive=state.parent/"待语义复核.json"
        if not metadata.is_file() or not archive.is_file():continue
        source=json.loads(metadata.read_text(encoding="utf-8-sig"))
        if source.get("projectId")!=catalog["projectId"] or source.get("scope")!=result["scope"]:continue
        if str(source.get("projectRoot","")).casefold()!=str(catalog["projectRoot"]).casefold():continue
        if json.loads(archive.read_text(encoding="utf-8-sig")).get("dimension")==result["dimension"]:
            prior_decisions(archive,result);break
    return pointer


def remember_run(pointer, run):
    pointer=output_path(pointer)
    tmp=output_path(pointer.with_suffix("."+uuid4().hex+".tmp"))
    tmp.write_text(json.dumps({"folder":run.name},ensure_ascii=False),encoding="utf-8")
    tmp.replace(pointer)


def prior_decisions(old_path, result):
    if not old_path:
        return
    archive=Path(old_path)
    result["previousArchive"]=str(archive.resolve())
    state=archive.parent/"复核状态.json"
    previous=json.loads(archive.read_text(encoding="utf-8-sig"))
    decisions=json.loads(state.read_text(encoding="utf-8-sig")) if state.exists() else {}
    def records(plan):
        rows={r["key"]:r for r in plan["selectionRows"]}
        cache={}
        def signature(k):
            if k not in rows:
                return k
            if k not in cache:
                row=rows[k]
                identity={f:row[f] for f in ("kind","name","dimension","relationType","carrier","direction","pathKind","via","condition","variant","claimLevel","left","right","leftId","rightId","leftMentionId","rightMentionId","terminalKind","members","roleSource","bindingRole") if f in row}
                for f in ("parent","owner","source","target"):
                    if row.get(f): identity[f]=signature(row[f])
                for side in ("leftMention","rightMention"):
                    if isinstance(row.get(side),dict): identity[side]=row[side].get("id")
                cache[k]=digest([plan.get("scope"),plan.get("dimension"),identity])
            return cache[k]
        for k,r in rows.items():
            proofs=[{f:p.get(f) for f in ("owner","doc","location","sha256","text","region","observation","versionScope")} for p in r["evidence"]]
            for p in proofs:
                if p.get("versionScope"):
                    p["versionScope"]={f:v for f,v in p["versionScope"].items() if f!="anchor"}
            yield signature(k),k,digest([plan.get("policyVersion"),plan.get("definition"),sorted(map(digest,proofs))])
    prior=dict(previous.get("decisionTrail",{}));current={}
    restored={r.get("key") for r in decisions.get("history",[]) if r.get("action")=="恢复"}
    names={r["key"]:r["name"] for r in previous["selectionRows"]}
    for claim,key,evidence in records(previous):
        decision=decisions.get("excluded",{}).get(key)
        decision="已排除 · "+decision if decision is not None else "已采纳" if key in decisions.get("accepted",[]) else None
        if decision:
            current.setdefault(claim,[]).append([decision,evidence,names[key]])
        elif key in restored:prior.pop(claim,None)
    prior.update(current)
    if not prior: return
    result["decisionTrail"]=prior
    summary={}; matched=set()
    for claim,key,evidence in records(result):
        if claim not in prior: continue
        matched.add(claim)
        summary[key]="；".join(action+(" · 依据一致，可重新确认" if old==evidence else " · 依据已变，请重审") for action,old,label in prior[claim])
    result["previousDecisions"]=summary
    for claim in sorted(prior.keys()-matched):
        result["deferred"].append({"issueCode":"review.claim_absent","category":"unresolved","subject":claim,"reason":"此前命题本次未出现 · "+prior[claim][0][2]+" · "+prior[claim][0][0],"evidence":[]})

