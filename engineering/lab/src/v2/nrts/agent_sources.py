"""Authorized evidence retrieval and bounded, exact pairing of demands and operating limits."""
from collections import defaultdict
import json
import re

from . import refresh
from .board_view import _head
from .kernel import require


def declared_model(link):
    """Model identity is declared on one directly bound row, not a type or neighboring reference."""
    if link.get("origin")=="schedule":
        return link.get("model")
    if link.get("origin") in ("materials","layout_schedule"):
        return link.get("fields",{}).get("model")


def citation(lib, key, w, base, doc, sha256, index):
    require(w.roots is None and not w.frozen and lib and lib.workspace(key).path==w.path,
            "investigation.scope", "host library required")
    rev,state=w.read()
    require(type(base) is int and base==rev, "edit.conflict",rev)
    sha,data=refresh.read(lib,key,state,doc)
    require(sha256==sha and type(index) is int and 0<=index<state["sources"][doc]["count"],"source.stale",doc)
    row,=w.source_rows(state["sources"][doc],index)
    result=dict(revision=rev, doc=doc, sha256=sha, index=index, locator=row["locator"],
                text=row["text"][:4800],truncated=len(row["text"])>4800)
    if "headingIndex" in row:
        # A line of values is not self-describing. Re-read both ends of its
        # binding before displaying the column meanings from this very table.
        from .registers import replay
        rows=replay(data,state["bindings"][doc]["ext"],doc)
        h=row["headingIndex"]
        require(type(h) is int and 0<=h<index<len(rows) and rows[index]==row,"schedule.snapshot",doc)
        header,=w.source_rows(state["sources"][doc],h)
        require(rows[h]==header,"schedule.snapshot",doc)
        result["heading"]=dict(index=h,locator=header["locator"],text=header["text"])
    elif (ext:=state["bindings"][doc]["ext"]) in (".csv",".xlsx") and "sheet" in row["locator"]:
        # A spreadsheet snapshot stores keyed rows, never a synthetic row zero.
        # Reuse the importer, including blank lines and sheet order. The index
        # of a cell row inside the snapshot is not its original row number.
        from .sources import load_bom
        headers={}
        rows=load_bom(data,ext,doc,snapshot=True,headings=headers)[3]
        sheet=row["locator"]["sheet"]
        require(sheet in headers and index<len(rows) and rows[index]==row,"schedule.snapshot",doc)
        if row.get("representation")=="worksheet":
            result["representation"]="worksheet"
        else:
            result["heading"]=dict(index=None,locator=dict(sheet=sheet,row=1),text="\t".join(headers[sheet]))
            result["representation"]="keyed_row"
    _head(w,rev)
    return result


def table_text(proof,body):
    """Local presentation only. The canonical string for citation matching is unchanged."""
    require(proof.get("representation")=="keyed_row" and proof.get("heading"),
            "source.locator","expected a replayed table row with headings")
    fields=json.loads(body)
    titles=[key.strip().casefold() for key in proof["heading"]["text"].split("\t")]
    require(isinstance(fields,dict) and not set(fields).difference(titles) and
            all(type(v) is str for v in fields.values()),"source.locator","missing table key")
    order=dict.fromkeys(("ref","model","manufacturer","board","version","quantity","property",
                         "value","unit",*titles))
    # Preserve every key, including empty cells and the design digest, in a
    # deterministic order. Quoting keeps field-like data inside the value.
    return json.dumps({k:fields[k] for k in order if k in fields},ensure_ascii=False,separators=(", ",": "))


def schedule_cells(proof,row):
    """Present short, replayed register rows in source column order. No fuzzy key matching."""
    if (proof.get("representation")!="keyed_row" or not proof.get("heading") or
            not row.get("table") or not row.get("columns") or len(row["text"])>640):
        return
    titles=proof["heading"]["text"].split("\t")
    if not titles or len(titles)>16 or len(set(titles))!=len(titles):
        return
    cells=json.loads(row["text"])
    if (not isinstance(cells,dict) or set(cells)!=set(titles) or
            not all(type(v) is str for v in cells.values())):
        return
    highlights={row["columns"].get(k) for k in ("connection_id","property","value","unit","model")}
    return [dict(heading=key,value=cells[key],focus=key in highlights and bool(cells[key])) for key in titles]


def _cite(doc,b,index,row):
    return dict(doc=doc,sha256=b["sha256"],index=index,locator=row["locator"],
                label="/".join(b.get("inboxPath",[])) or doc)


def search(session,state,query):
    require(0<len(query)<=100, "assistant.query", "1..100")
    require(session.lib,"assistant.library","reopen the authorized source folder")
    budget=120000
    bounded=False
    found=[]
    hits=count=0
    docs=sorted((k for k,_ in names_for(session,state)),
                key=lambda k:(state["bindings"][k]["ext"] in (".epro",".epro2"),k))
    for doc in docs[:48]:
        b=state["bindings"][doc]
        count+=1
        session.check()
        refresh.read(session.lib,session.key,state,doc)
        for index,row in enumerate(session.w.source_rows(state["sources"][doc])):
            if not budget:
                bounded=True
                break
            budget-=1
            if index and not index%12000:
                session.check()
            if query.casefold() in row["text"].casefold():
                hits+=1
                if len(found)<8:
                    found.append(_cite(doc,b,index,row))
        if bounded:
            break
    bounded=bounded or len(docs)>count
    return dict(hits=hits,records=120000-budget,documents=count,bounded=bounded,citations=found)


def names_for(session,state):
    cfg=session.lib.projects[session.key]
    for doc,b in state["bindings"].items():
        if not b.get("snapshot"):
            continue
        if b.get("inboxPath") and not cfg.get("draft") and doc not in cfg.get("review_sources",{}):
            continue
        name="/".join(b.get("inboxPath",[])) or session.lib.sources.get(doc,doc)
        yield doc,name


def _requested(q,demands):
    fields={"电压":"Voltage","电流":"Current","直径":"Diameter","功率":"Power","温度":"Temperature",
            "频率":"Frequency","电阻":"Resistance","电容":"Capacitance","长度":"Length","扭矩":"Torque",
            "转速":"Speed","压力":"Pressure","流量":"Flow","带宽":"Bandwidth","时延":"Latency"}
    conditions={"稳态":"steady","启动":"startup","起动":"startup","堵转":"stall","脉冲":"pulse",
                "装配":"assembly","待机":"idle","空载":"no_load","满载":"full_load"}
    def values(mapping):
        return {v.casefold() for k,v in mapping.items() if k in q or re.search(
                r"(?<![a-zA-Z])"+v+r"(?![a-zA-Z])",q,re.I)}
    versions=re.findall(r"(?:构型|版本|板版)\s*[是为]?\s*([a-zA-Z0-9_.-]+)",q)
    text=re.sub(r"(?:文档修订|构型|版本|板版)\s*[是为]?\s*[a-zA-Z0-9_.-]+","",q)
    requested={v.casefold() for v in re.findall(r"(?<![a-zA-Z0-9_])([a-zA-Z]{1,5}[0-9]+)(?![a-zA-Z0-9_])",text)}
    strengths=(requested,values(fields),values(conditions),{v.casefold() for v in versions})
    if any(len(x)>1 for x in strengths):
        return set()
    return {n for n,_,row in demands if all(not allowed or row.get(k,"").casefold() in allowed
        for k,allowed in zip(("ref","property","condition","version"),strengths))}


def followup(session,state,q):
    """Resolve cited conditions before counting groups. Never pick a table just because its peer is missing."""
    from .source_choice import file_hits
    require(session.lib,"assistant.library","choose a source folder")
    names=dict(names_for(session,state))
    mentions=set(file_hits(names,q))
    extensions=re.findall(r"\.(?:csv|xlsx|txt|md|pdf|docx)(?![a-zA-Z0-9_])",q,re.I)
    if extensions and not mentions:
        return dict(text="指定的资料未能在本工程唯一定位，未改用其他文件。",outcome="unknown")
    text=q
    for key in sorted(mentions,key=lambda d:-len(names[d])):
        title=names[key]
        for label in (title,title.split("/")[-1]):
            text=re.sub(re.escape(label)," ",text,flags=re.I)
    if re.search(r"\.(?:csv|xlsx|txt|md|pdf|docx)(?![a-zA-Z0-9_])",text,re.I):
        return dict(text="有指定的资料未找到。没有忽略文件名或改用其他资料。",outcome="unknown")
    documents=defaultdict(list)
    schedules=[]
    for doc in names:
        b=state["bindings"][doc]
        if b["ext"] in (".txt",".md",".pdf",".docx"):
            documents[b["sha256"]].append(doc)
        if b["ext"] in (".csv",".xlsx") and not b.get("schedules"):
            schedules.append(doc)
    explicit=mentions.intersection(schedules)
    manuals=mentions-set(schedules)
    if explicit:
        schedules=[s for s in schedules if s in explicit]
    require(len(schedules)<=24,"assistant.budget","more than 24 schedules")
    candidates=[]
    seen=False
    for schedule in schedules:
        session.check()
        require(state["sources"][schedule]["count"]<=5000,"assistant.table_budget","limit 5000")
        demands=[]
        for n,row in enumerate(session.w.source_rows(state["sources"][schedule])):
            fields=json.loads(row["text"])
            if isinstance(fields,dict) and fields.get("role")=="demand":
                demands.append((n,row,fields))
        if not demands:
            continue
        seen=True
        matching=_requested(text,demands)
        if not matching:
            continue
        pins={e[2].get("datasheet_sha256") for e in demands}
        group=documents.get(next(iter(pins)),[]) if len(pins)==1 else []
        if manuals and not manuals.intersection(group):
            continue
        candidates.append((group,schedule,demands,matching))
    if not candidates:
        if seen:
            return dict(text="工况表中没有同时符合位号、参数、版本和条件的声明，未用其他行拼凑。",outcome="unknown")
        if documents and not explicit and not re.search("工况表|查验工况|匹配手册",text):
            from .manual_query import lookup
            return lookup(session,state,q)
        return dict(text="没有找到能核验这项需求的工况表。仍需明确对象、版本、工况及手册指纹。",outcome="unknown")
    if len(candidates)>1 or len(manuals)>1:
        choices=[]
        for group,key,demands,matching in candidates:
            rows=[x for i,_,x in demands if i in matching]
            versions=sorted({(x.get("board",""),x.get("version","")) for x in rows})
            fields=rows[0]
            desc=" · ".join((fields.get("ref",""),fields.get("condition",""),fields.get("property","")))
            choices.append(dict(doc=key,label=names[key][-100:],scope=" ".join(versions[0])[:68] if len(versions)==1
                                else f"{len(versions)} 个构型",detail=desc[:76],pinned=len(group)==1))
        return dict(text=f"有 {len(candidates)} 组相关资料。请说明工况表、版本或构型，没有合并同名对象。",
                    outcome="unknown",work=dict(choices=choices))
    group,schedule,demands,matching=candidates[0]
    if len(group)!=1:
        return dict(text="工况表没有指向唯一的手册快照。需要核实手册版本或文件指纹，保留未知。",outcome="unknown")
    doc,=group
    refresh.read(session.lib,session.key,state,schedule)
    session.event("pin","工况表指向唯一手册快照 · "+state["bindings"][doc]["sha256"][:12])
    marker=session.claim["target"]["id"]
    target=state["items"].get(marker,{})
    if target.get("metaclass")!="Package":
        # A table identified by its own pins does not identify an unrelated selected part.
        bound={e["id"] for e in state["bindings"][schedule]["links"] if e.get("origin")=="materials"}
        if marker not in bound and "按工况表" not in q:
            return dict(text="工况表没有与选区建立可核对的身份映射。若要独立核验整张表，请明确说“按工况表补读”。",
                        outcome="unknown")
    proposal=dict(kind="reconcile",doc=doc,schedule=schedule)
    result=refresh.reconcile(session.lib,session.key,session.w,dict(base=session.base,**proposal),True)
    info=result["operating"]
    if info.get("blocked"):
        return dict(text="已补读，无法形成完整的工况对照。"+info["blocked"]+"。保留待查。",outcome="unknown")
    evidence=[]
    summaries=[]
    relevant=[case for case in info["cases"] if case["index"] in matching]
    asked=re.findall(r"文档修订(?:号)?\s*(?:为|是)?\s*([A-Za-z0-9_.-]+)",text)
    if asked and (len(set(asked))!=1 or any(row["documentRevision"]!=asked[0] for row in relevant)):
        return dict(text="所问文档修订号与手册不符，没有采用其他版本的限值。",outcome="unknown")
    if not relevant:
        return dict(text="所问声明没有可验证的原始行，仍需补查。",outcome="unknown")
    summary_rows=[]
    for case in relevant[:4]:
        for source,index in [(schedule,case["index"]),(doc,case["limitIndex"])]:
            row,=session.w.source_rows(state["sources"][source],index)
            evidence.append(_cite(source,state["bindings"][source],index,row))
        limits="、".join(("上限" if v["bound"]=="maximum" else "下限")+v["value"]+" "+v["unit"]
                          for v in case["assertions"].values())
        fields=next(v for i,_,v in demands if i==case["index"])
        summary_rows.append(dict(ref=fields["ref"],condition=case["condition"],property=fields["property"],
                                 value=case["value"],unit=case["unit"],limits=limits,revision=case["documentRevision"],
                                 index=case["index"],limitIndex=case["limitIndex"]))
        summaries.append(" / ".join(case["path"].split("::")[-2:])+"　"+case["condition"]+
                         " 工况要求 "+case["value"]+" "+case["unit"]+"，手册 "+case["documentRevision"]+" "+limits+"。")
    checks=result["verification"]
    prefix="已核对工况表的独立声明，不推定与其他对象同一。"
    if len(relevant)>4:
        prefix+=f"共 {len(relevant)} 条匹配，列出前 4 条。"
    if len(relevant)!=len(info["cases"]):
        prefix+="仅显示所问行。复验和预览范围为整张表，需检查其余改动。"
    status=f"全表原生求值满足 {checks['satisfied']} 项，违反 {checks['violated']} 项，未知 {checks['undecided']} 项。"
    writable=session.lib.projects[session.key]["draft"]
    allowed=info["eligible"] and writable
    return dict(text="\n".join([prefix,*summaries,status,
               "可预览资料与断言，确认前不写入。" if allowed else "当前不可入模。"]),
               outcome="suggestion" if allowed else "unknown",
               work=dict(citations=evidence,readings=summary_rows,verified={k:checks[k] for k in ("satisfied","violated","undecided")},**(dict(proposal=proposal) if allowed else {})))


def procedure(session,state,q):
    """Choose an exact, authorized process document. Inspection does not mint a write ticket."""
    lib,key=session.lib,session.key
    require(lib and lib.projects[key].get("behavior"),"procedure.disabled","source scope")
    info=lib.request(key,"library_procedure",dict(base=session.base))
    options=info["docs"] or info["candidates"]
    labels={doc:"/".join(state["bindings"][doc].get("inboxPath") or []) or lib.sources.get(doc,doc)
            for doc in options}
    def mentions(label):
        return re.search(r"(?<![A-Za-z0-9_./-])"+re.escape(label)+r"(?![A-Za-z0-9_./-])",q)
    named=[doc for doc,label in labels.items() if mentions(label)]
    if not named:
        named=[doc for doc,label in labels.items() if mentions(label.split("/")[-1])]
    if len(named)!=1:
        if len(options)==1 and not re.search(r"\.\w+",q):
            named=options
        else:
            return dict(text="请明确指定一份流程资料的文件名。可核对 "+"、".join(str(v) for v in list(labels.values())[:6]),
                        outcome="unknown")
    doc=named[0]
    raw=lib.request(key,"library_procedure",dict(base=session.base,docs=[doc]))
    f=raw["flow"]
    if not (f["name"] and f["initial"] and f["edges"]):
        return dict(text="无法唯一定位流程名、初始状态和明确迁移。请核对文档，未生成推断的流程。",outcome="unknown")
    if info["flow"] and info["flow"]!=f:
        return dict(text="当前已有人工编辑的流程。请在“运行流程”中对照来源，未自动替换。",outcome="unknown")
    proposal=dict(kind="procedure",doc=doc)
    unknown=sum(g["value"] is None for g in f["guards"])
    text=(f"{f['name']} · 从 {f['initial']} 开始。提取到 {len(f['states'])} 个状态、{len(f['edges'])} 条明确迁移。"
          f"未知条件 {unknown} 个，待查 {len(raw['problems'])} 项。可打开图面，编译核对后再确认。")
    return dict(text=text,outcome="unknown" if raw["problems"] or unknown else "suggestion",
                work=dict(diagram=proposal))
