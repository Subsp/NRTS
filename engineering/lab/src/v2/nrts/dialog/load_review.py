"""Read a load path, its actual limits and each requested source in one checked revision."""
import re

from .. import feasibility,ratings
from . import analysis,conditions,load_input as ask
from .scenes import VERDICT,cards,node,scene

INPUT={cn:k for k,(cn,_,kind) in ratings.SCHEMA.items() if kind=="DirectLoad"}
INPUT.update({"电输入功率":ask.POWER,"电输入":ask.POWER,"稳态电输入":ask.POWER,"负载端电压":ask.VOLTAGE,
              "电机端电压":ask.VOLTAGE,"负载电压":ask.VOLTAGE,"功率":ask.POWER,
              "启动时长":"startupDuration","堵转时长":"stallDuration","启动时间":"startupDuration",
              "堵转时间":"stallDuration"})
ORDINAL=re.compile(r"第\s*([零一二三四五六七八九十两\d]{1,3})\s*(?:段|项|条|个|步)")
INTRO=re.compile(r"^(?:请你?|帮我|给我|让我|显示|核对|检查|打开|看看|看下|看一下|查看|追溯|给出|出示|说说|看|查|再|那|[ ，,])*")
CITE=re.compile(r"(?:的)?(?:"+ask.PROOFS+r")(?:是|在)?(?:什么|哪里|哪儿|哪一行|怎么查的|呢|吗)?$")
DEFAULT={"","它","这","当前","这里","这一段","这个","这个结论","刚才","这一步","这条","刚才的","当前结论"}
ENDS={"这段","当前段","这一段","这条","这一项","这个","当前","这一项的"}
RATING={"上限","限值","额定值","这段限值"}
WIRING={"接线","配接","接线关系","接线表","布线","连接","关系","连线"}
BASELINE=re.compile(r"(?:原设计|原始设计|原有|声明|设计值|原来)(?:中|里)?的?")


def operands(r):
    actual={p["role"]:p for p in r.get("inputs",[])}
    trial={a["role"]:a for a in r.get("assumptions",[])}
    out=[]
    for role in r.get("requires",[]):
        entry=actual.get(role,{})
        temp=trial.get(role)
        out.append(dict(role=role,label=ratings.SCHEMA[role][0],
                        parameter=entry.get("id"),assumed=bool(temp),
                        value=conditions.display(temp) if temp else analysis.unit(entry.get("value")),
                        citations=len(entry.get("evidence",[]))))
    return out


def _review(r,mode,step=None):
    rows=r["rows"]
    return dict(mode=mode,step=step,temporary=bool(r.get("assumptions")),status=r["status"],
                phase=analysis.PHASES[r["phase"]],inputs=operands(r),demand=analysis.unit(r.get("demand")),
                violated=r["counts"].get("violated",0),gaps=r["counts"].get("undecided",0),
                total=len(rows),reason=r.get("reason"),physical=r["physicalApplicability"])


def _description(r):
    values=operands(r)
    if not r.get("demand"):
        return ""
    if r["phase"]=="steady" and len(values)==2:
        return values[0]["value"]+" ÷ "+values[1]["value"]+" = "+analysis.unit(r["demand"])
    if len(values)==2:
        return values[0]["value"]+"，持续 "+values[1]["value"]
    return analysis.unit(r["demand"])


def _critical(params,row):
    failed={uid for check in row.get("checks",[]) if check["status"]=="violated" for uid in check.get("inputs",[])}
    return [p for p in params if p["id"] in failed]


def _first(r):
    for status in ("violated","undecided"):
        for i,row in enumerate(r["rows"]):
            if row["status"]==status:
                return i
    return None


def _refresh(d):
    from .interface_review import check
    check(d,d.study)


def evaluate(d,a,b,phase,offset=None,changes=None):
    args=dict(library=d.lib,key=d.key)
    if changes:
        r=feasibility.series_case(d.w,d.rev,a,b,phase,changes,**args)
    else:
        r=feasibility.series(d.w,d.rev,a,b,phase,**args)
    d.study=dict(r,key=d.key,file=d.book.scope_file)
    d.task="F2" if not r["rows"] else "F3"
    d.last_route=None
    d.pair=[a,b]
    d.steps=r["rows"]
    return render(d,offset,checked=True)


def render(d,offset=None,*,checked=False):
    if not checked:
        _refresh(d)
    r=d.study
    rows=r["rows"]
    bad=[row for row in rows if row["status"]=="violated"]
    gaps=[row for row in rows if row["status"]=="undecided"]
    critical=[p for row in bad for p in _critical(row["parameters"],row)]
    d.proofs=analysis.pins(critical)+analysis.pins(r["inputs"])+analysis.pins([p for row in rows for p in row["parameters"]])
    d.proof_index=d.original_pos=0
    d.original=d.original_title=d.original_note=""
    phase=analysis.PHASES[r["phase"]]
    trial=bool(r.get("assumptions"))
    prefix="试算 · " if trial else ""
    title=prefix+phase+"负载"+(" · "+analysis.unit(r["demand"]) if r.get("demand") else "")
    if offset is None:
        offset=(_first(r) or 0)//d.step_limit*d.step_limit
    d.view=d.book.steps(rows,title,limit=d.step_limit,offset=offset,chart=d.chart,profile="electrical")
    for link in d.view["links"]:
        step=link["step"]
        row=rows[step-1]
        link["verdict"]=link["label"]
        if row["status"]=="violated":
            misses=[p["role"] for p in _critical(row["parameters"],row)]
            if misses:
                issue="双超限" if len(misses)>1 else "超时" if misses[0].endswith("DurationLimit") else "过流"
                link["label"]=str(step)+" · "+issue
                link["failedRoles"]=misses
        elif row["status"]=="undecided":
            link["label"]=str(step)+" · 未知"
    d.paging=("limits",offset,len(rows))
    d.view["loadReview"]=_review(r,"route")
    if r.get("reason"):
        d.view["note"]="未获得完整结论 · 设计与实物仍需核实"
        return d.say(prefix+analysis.REASONS.get(r["reason"],"尚未获得可复查的求值结果。")+"本次没有可用的完整结论。")
    txt=prefix+phase+"需求 "+_description(r)+"。"
    if bad:
        row=bad[0]
        place=d.book.name(d.book.principal(row["left"])) if row["role"]=="internal" else d.book.name(row["id"])
        gap=" " if place.isascii() or place[-1:].isascii() else ""
        txt+=f"第 {row['number']} 段{place}{gap}超限"
        same=_critical(row["parameters"],row)
        if same:
            txt+="，"+"、".join(("时长上限 " if p["role"].endswith("DurationLimit") else "允许值 ")+
                                 analysis.unit(p["value"]) for p in same)
        if len(bad)>1:
            txt+="，另有 "+str(len(bad)-1)+" 段超限"
        txt+="。"
    if gaps:
        txt+=f"有 {len(gaps)} 段仍缺依据，不能判为通过。"
    if not bad and not gaps:
        txt+=f"这条路径的 {len(rows)} 段均满足该工况的声明上限。"
    if trial:
        kept=[n["label"] for n in operands(r) if not n["assumed"]]
        txt+=("沿用设计"+"、".join(kept)+"。" if kept else "")+"未改工程，实物未核实。"
    else:
        txt+="仅核验设计，未确认实物。"
    return d.say(txt)


def segment(d,r,index):
    """Show real endpoint ownership alongside load limits. Adjacency is not flow direction."""
    from ..agent_sources import declared_model
    from .scenes import ROLES
    row=r["rows"][index]
    def end(uid):
        owner=d.book.principal(uid)
        models={declared_model(link) for b in d.state["bindings"].values()
                for link in b["links"] if link["id"]==owner and declared_model(link)}
        return dict(port=uid,label=d.book.name(uid),owner=owner,part=d.book.name(owner),
                    model=next(iter(models)) if len(models)==1 else "型号待核" if models else "")
    n=len(r["rows"])
    width=5 if d.simple else 8
    start=max(0,min(n-width,index-width//2))
    context=[dict(step=i+1,status=item["status"],name=d.book.name(item["id"]),
                  relation=item["id"],role=ROLES.get(item["role"],"连接"))
             for i,item in enumerate(r["rows"]) if start<=i<start+width]
    return dict(relation=row["id"],role=ROLES.get(row["role"],"连接"),
                ends=[end(row[which]) for which in ("left","right")],nearby=context,comparisons=[])


def explain(d,index):
    r=d.study
    _refresh(d)
    if not 0<=index<len(r["rows"]):
        return d.say("这条通路没有这个段号。")
    row=r["rows"][index]
    params=row["parameters"]
    d.proofs=analysis.pins(_critical(params,row))+analysis.pins(params)+d.book.proofs[row["id"]]+analysis.pins(r["inputs"])
    d.proof_index=0
    d.task="F4"
    values=[node(p["parameter"] or "assume_"+p["role"],p["label"],p["value"],kind="parameter",
                 tag="假设" if p["assumed"] else "设计输入") for p in operands(r)]
    details=[]
    local=segment(d,r,index)
    demands=[analysis.unit(r.get("demand"))]
    if r["phase"]!="steady":
        demands.append(next((x["value"] for x in operands(r) if x["role"]==r["phase"]+"Duration"),"未知"))
    for j,role in enumerate(row["roles"]):
        match=[p for p in params if p["role"]==role]
        item=match[0] if len(match)==1 else None
        value=analysis.unit(item["value"]) if item else "未知"
        status=row["checks"][j]["status"] if j<len(row.get("checks",[])) else "undecided"
        if status=="satisfied" and value=="未知":
            status="undecided"
        title=ratings.SCHEMA[role][0]
        values.append(node(item["id"] if item else "missing_"+role,title,value,kind="parameter",
                           tone=status,tag=VERDICT[status]))
        details.append(title+" "+value+"（"+VERDICT[status]+"）")
        local["comparisons"].append(dict(role=role,title=title,requested=demands[j],allowed=value,status=status,
                                        verdict=VERDICT[status],parameter=item["id"] if item else None,
                                        citations=len(item["evidence"]) if item else 0))
    path=d.book.path(row["left"],2)+" ↔ "+d.book.path(row["right"],2)
    d.view=cards(f"第 {index+1} 段 · "+d.book.name(row["id"]),values,note=path)
    d.view["loadReview"]=dict(_review(r,"step",index+1),segment=local)
    start=("试算 · " if r.get("assumptions") else "")+f"第 {index+1} 项{VERDICT[row['status']]}。"
    if row.get("reason"):
        start+=analysis.REASONS.get(row["reason"],"核对依据不足。")
    return d.say(start+_description(r)+"。"+"，".join(details)+"。")


def _no_evidence(d,text):
    # Refuse the requested subject explicitly. Do not leave the previous raw line on screen.
    render(d)
    d.proofs=[]
    return d.say(text)


def _role(name,phase):
    label=ask.LIMITS.get(name)
    if label=="current":
        return phase+"CurrentLimit"
    if label=="duration":
        return phase+"DurationLimit"
    return label


def cite(d,q,selection):
    r=d.study
    text=CITE.sub("",INTRO.sub("",q,count=1)).strip().removesuffix("的")
    if text in DEFAULT:
        return
    baseline=bool(BASELINE.search(text))
    text=BASELINE.sub("",text,count=1).strip()
    ordinal=ORDINAL.match(text)
    if (not ordinal and ORDINAL.search(text)) or len(ORDINAL.findall(text))>1:
        return _no_evidence(d,"没有唯一定位到所问的路径段。请说出段号和参数名。")
    if ordinal:
        from .turns import number
        step=number(ordinal[1])
        text=text[ordinal.end():].strip().removeprefix("的")
    else:
        step=selection.get("step")
        for word in sorted(ENDS,key=len,reverse=True):
            if text.startswith(word):
                text=text[len(word):].removeprefix("的")
                break
    role=INPUT.get(text)
    if role and not ordinal:
        if role not in r.get("requires",[]) and not any(p["role"]==role for p in r["inputs"]):
            return _no_evidence(d,"该输入属于其他工况，没有借用别的条件。")
        if any(t["role"]==role for t in r.get("assumptions",[])):
            if not baseline:
                return _no_evidence(d,"这项输入来自试算假设，没有原文。要核对资料，可以问原设计的"+ratings.SCHEMA[role][0]+"的原文。")
            d.remember()
            evaluate(d,*d.pair,r["phase"])
            r=d.study
        entries=[p for p in r["inputs"] if p["role"]==role]
        step=None
        name=ratings.SCHEMA[role][0]
        proofs=analysis.pins(entries) if len(entries)==1 else []
    elif ordinal or _role(text,r["phase"]) or text in RATING|WIRING:
        if step is None:
            i=_first(r)
            if i is None or r["counts"].get(r["rows"][i]["status"])!=1:
                return _no_evidence(d,"请说明第几段及需要核对的限值。")
            step=i+1
        if not 1<=step<=len(r["rows"]):
            return _no_evidence(d,"该段号不在本次路径内。")
        row=r["rows"][step-1]
        name=f"第 {step} 段"
        if not text:
            primary=_critical(row["parameters"],row) or row["parameters"]
            if primary:
                name+=ratings.SCHEMA[primary[0]["role"]][0] if len(primary)==1 else "的限值"
                proofs=analysis.pins(primary)
            else:
                name+="仅有接线，缺额定值"
                proofs=d.book.proofs[row["id"]]
        elif text in WIRING:
            proofs=d.book.proofs[row["id"]]
            name+="接线"
        else:
            kind=_role(text,r["phase"])
            if text in RATING:
                primary=_critical(row["parameters"],row) or row["parameters"]
                if len(primary)==1:
                    kind=primary[0]["role"]
            if kind not in row["roles"]:
                return _no_evidence(d,"该段本工况没有唯一对应的参数。请明确电流上限或允许持续时间。")
            name+=ratings.SCHEMA[kind][0]
            entries=[p for p in row["parameters"] if p["role"]==kind]
            proofs=analysis.pins(entries) if len(entries)==1 else []
    else:
        return
    if not proofs or r.get("reason")=="source_changed":
        return _no_evidence(d,"该项没有可用的独立原行，未用其他声明代替。")
    d.remember()
    d.proofs=proofs.copy()
    analysis.reference(d)
    d.view["loadReview"]=dict(_review(r,"quote",step),subject=name)
    return d.say(name+"。"+d.answer)


def turn(d,q):
    _refresh(d)
    v=d.view["loadReview"]
    phase=d.study["phase"]
    if conditions.RESET.fullmatch(q):
        d.remember()
        return evaluate(d,*d.pair,phase)
    if q in ("返回路径","回到路径","回到试算","返回试算","回到路径核验","回到通路","回到逐段核验","返回逐段核验"):
        return render(d)
    if CITE.search(q):
        return cite(d,q,v)
    if re.fullmatch(ask.PHASE_ONLY,q):
        target="startup" if re.search("起动|启动",q) else "stall" if "堵转" in q else "steady"
        d.remember()
        return evaluate(d,*d.pair,target)
    if re.fullmatch(r"(?>看看|解释|说明|核对|展开|再看|那|为什么|怎么算的|怎么判断|如何计算|怎么得出|哪里超限|"
                    r"哪一段|哪个超限|哪个环节|怎么会|什么原因|为什么会|为啥|有问题|到底|哪里|具体|为什么是|"
                    r"限值|第[零一二三四五六七八九十两\d ]{1,4}段|会|过载|超限|违反|满足|不满足|通过|不通过|呢|吗|[ ，,])+",
                    q) and d.steps:
        from .turns import number
        m=ORDINAL.search(q)
        idx=number(m[1])-1 if m else v["step"]-1 if v.get("step") else _first(d.study) or 0
        d.remember()
        return explain(d,idx)
