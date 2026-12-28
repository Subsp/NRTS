"""Concise, source-specific cards for questions about operating limits and their citations."""
import json
from pathlib import PurePosixPath
import re

from .. import refresh
from ..kernel import require
from ..source_choice import file_hits
from .scenes import cards, node
from . import analysis

PROPERTIES={"Voltage":"电压","Power":"功率","Current":"电流","Diameter":"直径","Temperature":"温度","Frequency":"频率"}
STAGES={**analysis.PHASES,"assembly":"装配","pulse":"脉冲","idle":"待机"}
SOURCE=r"出处|来源|原件|原文|原行|引用|哪一行|哪一段|哪张表|证据|依据|手册.*(?:限值|上限|下限)|要求.*哪里"
CANCEL=r"放弃|取消|不要|先别|拒绝|不执行|不用了|不同意|不确认|同意|确认|批准|提交|执行吧|按这个"
BACK=r"回到(?:补读|预览|核对|工况|摘要)|返回(?:补读|预览|核对|工况|摘要)|再看提议|刚才的提议|回到结果"


def location(loc):
    if "table" in loc:
        return f"表 {loc['table']} 第 {loc['row']} 行"
    if "page" in loc and "paragraph" in loc:
        return f"第 {loc['page']} 页第 {loc['paragraph']} 段"
    if "paragraph" in loc:
        return f"正文第 {loc['paragraph']} 段"
    if "row" in loc:
        s=loc.get("sheet")
        return (s+" " if s and s!="CSV" else "")+f"第 {loc['row']} 行"
    return (f"第 {loc['page']} 页 " if loc.get("page") else "")+(f"第 {loc['line']} 行" if loc.get("line") else "")


def label(row):
    return " · ".join((row["ref"],STAGES.get(row["condition"],row["condition"]),
                       PROPERTIES.get(row["property"],row["property"])))


def show(row):
    return row["value"]+" "+row["unit"]+"　"+row["limits"]


def prepare(d,job,result):
    op=result["operating"]
    if op.get("blocked"):
        return "补读待核","资料不足以核对完整工况。不更新工程。",[],"",False
    doc=job["schedule"]
    rows=[]
    table=list(d.w.source_rows(d.state["sources"][doc]))
    prior=(d.previous or {}).get("reply",{}).get("work",{})
    wanted={r["index"] for r in prior.get("readings",[])}
    for case in sorted(op["cases"],key=lambda x:x["index"] not in wanted):
        r=json.loads(table[case["index"]]["text"])
        limits="，".join(("上限" if v["bound"]=="maximum" else "下限")+v["value"]+" "+v["unit"]
                         for v in case["assertions"].values())
        data=dict(r,limits=limits,index=case["index"],limitIndex=case["limitIndex"],revision=case["documentRevision"])
        rows.append(data)
    # Memorize only reverified rows from this preview. All cited bytes are reopened on inspection.
    result["displayRows"]=rows
    cards_list=[node(str(x["index"]),label(x),show(x),tag=x["revision"]) for x in rows]
    verification=result["verification"]
    allowed=result["eligible"]
    message=f"已核对全表 {len(rows)} 组工况，满足 {verification['satisfied']} 项约束。"
    if verification["violated"] or verification["undecided"]:
        message+=f"违反 {verification['violated']} 项，未知 {verification['undecided']} 项。"
    note="可直接问我手册原行或工况表原行。确认范围为整张表。"
    if not allowed:
        message+="不能写入。"
    return "补读与复核",message,cards_list,note,allowed


def record(d,work):
    d.sources=None
    if work.get("choices"):
        choices=work["choices"]
        rows=[node(x["doc"],x["label"],x["scope"]+" · "+x["detail"],
                   tag="版本已固定" if x["pinned"] else "缺手册依据") for x in choices]
        d.sources=dict(kind="choice",rows=rows,offset=0,task=d.previous,rev=d.rev,title="请区分资料范围")
        return show_rows(d,0)
    if work.get("plan",{}).get("intent")=="search":
        results=work.get("citations",[])
        rows=[node(str(i),PurePosixPath(d.source_name(p["doc"])).name,location(p["locator"]))
              for i,p in enumerate(results)]
        d.sources=dict(kind="search",rows=rows,offset=0,proofs=results,rev=d.rev,title="资料命中位置")
        return show_rows(d,0)
    if work.get("readings") and not work.get("proposal"):
        readings=work["readings"]
        rows=[node(str(x["index"]),label(x),show(x),tag=x["revision"]) for x in readings]
        d.sources=dict(kind="blocked",rows=rows,offset=0,proofs=work["citations"],rev=d.rev,
                       title="工况核对",stats=work["verified"])
        return show_rows(d,0)


def show_rows(d,pos):
    session=d.sources
    if pos<0 or (pos and pos>=len(session["rows"])):
        return d.say("这侧没有更多记录。")
    session["offset"]=pos
    d.view=cards(session["title"],session["rows"],offset=pos,limit=d.limit)
    if session["kind"]=="blocked":
        counts=session["stats"]
        return d.say(f"全表满足 {counts['satisfied']} 项，违反 {counts['violated']} 项，未知 {counts['undecided']} 项。未写入。")
    return d.say(d.previous["reply"]["text"])


def citation(d,rows,job,pos,manual):
    target=rows[pos]
    d.proofs=[dict(doc=job[field],sha=d.state["bindings"][job[field]]["sha256"],index=target[idx])
              for field,idx in (("schedule","index"),("doc","limitIndex"))]
    for proof in d.proofs:
        refresh.read(d.lib,d.key,d.state,proof["doc"])
    return analysis.reference(d,offset=int(manual))


def turn(d,q):
    from . import workers
    from .turns import NEXT,PREV,SIMPLE,number
    has=lambda pat:re.search(pat,q,re.I)
    if has(CANCEL):
        return
    selection=has(r"第\s*([零一二三四五六七八九十两\d]+)\s*(?:项|个|张|条|组|份|处)")
    relative=number(selection[1])-1 if selection else 0
    manual=bool(has("手册|规格书|数据表|限值|上限|下限"))
    review=d.review
    if review and d.pending and review["job"]["kind"]=="reconcile":
        rows=review["result"].get("displayRows",[])
        if has(BACK):
            d.view=cards(d.pending["title"],d.pending["rows"],note=d.pending["note"],limit=d.limit)
            d.pending["offset"]=0
            return d.say(f"仍是原来核验的整张表，共 {len(rows)} 组，尚未写入。")
        if d.view["kind"]=="quote" and has(r"下一页|上一页|再看一条|下一条引用|另一份依据"):
            return analysis.more(d,q,-1 if has(PREV) else 1)
        if has(SOURCE) and not has("换版|改为|替换|重新补读|补读另一"):
            pos=d.pending["offset"]+relative
            if not 0<=pos<len(rows) or not 0<=relative<d.limit:
                return d.say("当前这一组没有这条工况。")
            return citation(d,rows,review["job"],pos,manual)
        return
    src=d.sources
    if not src:
        return
    require(src["rev"]==d.rev,"edit.conflict",d.rev)
    if has(BACK):
        return show_rows(d,src["offset"])
    if has(SIMPLE):
        d.simple=True
        return show_rows(d,src["offset"])
    if has(NEXT+"|"+PREV):
        if d.view["kind"]=="quote" and has("页|原文|引用"):
            return analysis.more(d,q,1 if has(NEXT) else -1)
        return show_rows(d,src["offset"]+(d.limit if has(NEXT) else -d.limit))
    pos=src["offset"]+relative
    if selection and not (0<=relative<d.limit and 0<=pos<len(src["rows"])):
        return d.say("当前这一组没有这一项，请补充名称。")
    if src["kind"]=="choice":
        explicit=file_hits({i["id"]:d.source_name(i["id"]) for i in src["rows"]},q)
        if selection:
            target=src["rows"][pos]["id"]
            if explicit and explicit!=[target]:
                return d.say("资料名与所选位置不一致，请明确要核对的文件。")
            explicit=[target]
        task=src["task"]
        if len(explicit)==1:
            name=d.source_name(explicit[0])
            d.sources=None
            return workers.submit(d,task["question"]+"，使用文件「"+name+"」",task["target"]["id"])
        if has(r"^(?:用|就|查|看|选|核对|只看|按|是)?(?:构型|版本|文档修订|[a-zA-Z]+\d+)") and not has("补读"):
            d.sources=None
            return workers.submit(d,task["question"]+"，"+q,task["target"]["id"])
    elif (selection or has(SOURCE)) and not has("补读|搜索|另查|查找|换版|检索"):
        if not src["proofs"]:
            return d.say("未查到可核对的原行。")
        d.proofs=src["proofs"]
        return analysis.reference(d,offset=2*pos+int(manual) if src["kind"]=="blocked" else pos)
    d.sources=None
