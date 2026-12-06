"""Bounded pre-freeze issue investigation. A model can propose, never publish a row."""
from copy import deepcopy
from collections import Counter
import json

from issue_tracker import canonical, classify, create, mark, route
from proposal_io import model_rows
from parallel_read import journal
from agent_semantics import covers


def identify(scope, dim, item):
    reason=item.get("reason") or "；".join(item.get("issues",[])) or "待核"
    subject=item.get("candidate") or item.get("subject") or item.get("evidence") or reason
    return create(scope,dim,classify(item),subject,reason)


def investigate_context(g, folder, catalog, issues, cli):
    eligible=[i for i in issues if route(i["code"]) in ("investigate_identity","investigate_context")]
    if not eligible: return
    chosen=eligible[:4]
    for i in eligible[4:]: mark(i,"defer","本轮身份和工况调查预算已用尽")
    location=folder/"身份工况调查"
    location.mkdir()
    docs={d["id"]:d for d in catalog["documents"] if d["readable"]}
    g.save(location/"来源清单.json",{**catalog,"documents":list(docs.values())})
    schema=g.record({"issueFindings":g.array(g.record({"issueId":g.STR,"assessment":{"type":"string","enum":["distinct","coexist","uncertain"]},
                      "reason":g.STR,"evidence":g.array(g.evidence)}))})
    task={"issues":chosen,"documents":[{"id":d["id"],"owner":d["owner"],"file":d["file"]} for d in docs.values()]}
    index={i["id"]:i for i in chosen}
    for i in chosen: mark(i,"investigate","回查身份或构型；不创建或合并任何实体")
    try:
        g.ask_model(cli,location,"调查指定问题，逐一回读支持区别的原文。不同版本、工况、对象可共存。\n"+json.dumps(task,ensure_ascii=False),schema)
        data,errors=model_rows(location,schema)
        if errors: raise ValueError("；".join(errors))
        reads={e["read_id"]:e for e in journal(location) if "read_id" in e}
        counts=Counter(x["issueId"] for x in data["issueFindings"])
        for x in data["issueFindings"]:
            item=index.get(x["issueId"])
            if not item or counts[x["issueId"]]!=1 or not x["reason"].strip():continue
            try: proofs=[g.checked_evidence(p,reads,docs) for p in x["evidence"]]
            except (KeyError,TypeError,ValueError):continue
            if not proofs:continue
            item["details"]["investigation"]={**x,"evidence":proofs}
    except Exception as exc:
        for item in chosen: item["details"]["error"]=str(exc)
    for item in chosen:
        mark(item,"defer","已记录回读建议；需要明确身份映射或适用工况后才能变更图")


def correct_candidates(g, folder, catalog, base, result, shape, render, cli):
    issues=[identify(catalog["scope"],result["dimension"],i) for i in result["deferred"]]
    investigate_context(g,folder,catalog,issues,cli)
    good={e["id"]:e for e in result["evidence"]}
    jobs=[]
    for issue,item in zip(issues,result["deferred"]):
        raw=item.get("candidate")
        if not raw:continue
        groups=[k for k in ("objects","ports","edges","sketches","bindings") if raw in base.get(k,[])]
        if not groups or not raw.get("evidence") or not all(isinstance(k,str) and k in good and
                not good[k].get("needsVisualReview") for k in raw["evidence"]):
            mark(issue,"defer","缺少完整的已核验文本依据或可编辑的原始候选")
            continue
        group=groups[0]
        if len(jobs)>=4:
            mark(issue,"defer","本维度候选修正预算已用尽");continue
        jobs.append((issue,group,raw))
    if not jobs:return result,issues
    location=folder/"候选修正";location.mkdir()
    allowed={good[k]["sourceId"] for _,_,raw in jobs for k in raw["evidence"]}
    docs={d["id"]:d for d in catalog["documents"] if d["id"] in allowed}
    g.save(location/"来源清单.json",{**catalog,"documents":list(docs.values())})
    groups=list(dict.fromkeys(group for _,group,_ in jobs))
    schema=g.record({"candidateRepairs":g.array(g.record({"issueId":g.STR,"reason":g.STR,
        "replacement":{"anyOf":[shape["properties"][group]["items"] for group in groups]},
        "evidence":g.array(g.evidence)}))})
    requests=[{"issueId":i["id"],"reason":i["reason"],"kind":group,"original":raw,
               "proofs":[good[k] for k in raw["evidence"]]} for i,group,raw in jobs]
    for i,group,raw in jobs:mark(i,"investigate","冻结前单轮回读指定候选的全部依据")
    try:
        g.ask_model(cli,location,"仅修正有明确原文支持的指定候选。保留原有全部依据、工况与版本；回读每条引文。没有支持则不提出。\n"+
                    json.dumps({"requests":requests},ensure_ascii=False),schema)
        ans,errors=model_rows(location,schema)
        if errors:raise ValueError("；".join(errors))
        reads={e["read_id"]:e for e in journal(location) if "read_id" in e}
        answers=ans["candidateRepairs"];counts=Counter(x["issueId"] for x in answers)
        from proposal_io import mismatch
        for i,group,raw in jobs:
            if counts[i["id"]]!=1:continue
            x=next(v for v in answers if v["issueId"]==i["id"])
            new=x["replacement"]
            if not x["reason"].strip() or mismatch(new,shape["properties"][group]["items"],group):continue
            if raw==new or sorted(raw["evidence"])!=sorted(new["evidence"]):continue
            if group=="objects" and new["parent"] not in ("@module","@id:"+catalog["scope"]):continue
            if any(new.get(k)!=raw.get(k) for k in ("condition","variant","claimLevel")):continue
            try: fresh=[g.checked_evidence(p,reads,docs) for p in x["evidence"]]
            except (ValueError,TypeError,KeyError):continue
            if not all(any(covers(good[k],p) for p in fresh) for k in raw["evidence"]):continue
            trial=deepcopy(base)
            trial[group][trial[group].index(raw)]=new
            updated=render(trial)
            if any(d.get("candidate")==new for d in updated["deferred"]):continue
            def claims(report):
                return {canonical({k:v for k,v in r.items() if k not in ("key","source","target","conflictGroup")})
                        for r in report["selectionRows"]}
            if not claims(result)<claims(updated):continue
            before=canonical(result["selectionRows"])
            import hashlib
            mark(i,"correct",x["reason"],original=raw,corrected=new,priorRowsSha256=hashlib.sha256(before.encode()).hexdigest(),rereads=fresh)
            mark(i,"verify","重新执行候选及选择行校验；后续重新执行独立语义检查")
            base[group]=trial[group];result=updated
    except Exception as exc:
        for i,_,_ in jobs:i["details"]["error"]=str(exc)
    for i,_,_ in jobs:
        if i["status"]!="resolved":mark(i,"defer","本轮未获得可重新验证的修正")
    return result,issues
