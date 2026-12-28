"""Evidence-first dialogue tools. Views never invent an edge or a rating."""
import json
import re

from .. import agent_sources, feasibility, native, refresh, routes
from ..kernel import Problem,require
from .scenes import cards, compact, node, edge, scene, VERDICT, ROLES

PHASES={"steady":"稳态","startup":"启动","stall":"堵转"}
REASONS={
    "missing_input":"缺少本工况的输入参数，不能借用其他工况。",
    "unknown_assumption":"本次假设中有未知值，不能判定。",
    "source_changed":"资料已变化，须复核新旧记录。",
    "shaft_power_is_not_input":"只有轴端输出功率，缺少相同工况的电输入或效率依据。",
    "no_profile":"没有声明工况和参数用途。",
    "non_terminal":"中间还有未核准的负载或电源。",
    "not_dc_source_to_load":"这两个端点没有声明为直流电源与用电端。",
    "ambiguous_path":"有多条路径，不能把全部电流都算到某一段。",
    "series_not_declared":"尚未逐段声明串联通路。",
    "branch_current_unknown":"通路有分支，分流情况未知。",
    "incomplete_circuit":"有接线未建模，不能排除支路。",
    "no_explicit_path":"没有找到有依据的连续通路。",
    "missing_rating":"缺少这一段的额定值或允许持续时间。",
    "ambiguous_rating":"该段有多项相互竞争的额定值。",
    "ambiguous_input":"无法唯一确定本次输入。",
    "missing_role":"缺少互补的参数。",
    "ambiguous_role":"对应多条参数，不能任取其一。",
    "no_complementary_roles":"还没有可配对的接口参数。",
    "unbound_or_indeterminate":"参数缺失或原生求值不确定。",
    "nonpositive_or_unbound":"缺少大于零且可求值的输入。",
    "inconclusive":"搜索未覆盖全部可能路径。",
}
UNIT_NAMES={"A":"安","W":"瓦","m":"米","mm":"毫米","V":"伏","Pa":"帕","K":"开尔文","s":"秒","Hz":"赫兹"}


def unit(text):
    return re.sub(r"\s*\[([a-zA-Z]+)\]",lambda m: " "+UNIT_NAMES.get(m[1],m[1]),str(text or "未知"))


def pins(entries):
    return [p for e in entries for p in e.get("evidence",[])]


def named_reference(d,q):
    """An explicit subject may never inherit a citation from the previous selection."""
    term=re.sub(r"^(?:请你|请|麻烦)?(?:帮我|给我|让我)?(?:出示|展开|显示|打开|查一下|核对|查看|看看|解释|告诉我|看)?","",q.strip())
    term=re.sub(r"的?(?:原文依据|原文|依据|证据|出处|原行|哪一行|引用|来源|根据什么|怎么知道的)(?:呢|吗|是什么|在哪里|在哪)?$","",term).strip()
    if term in ("","它","它们","这","这个","这里","这条","当前","刚才","当前对象","当前选区","当前结论",
                "这条结论","刚才这条","这个结论","本次结论","这一步","这条关系","该项","这一项","下一处","另一条"):
        return reference(d)
    # A model citation is narrower than the generic proofs for that object. In
    # particular, the incoming cable and the part definition are not proof.
    model=term.endswith("型号")
    if model:
        term=term.removesuffix("型号").strip().removesuffix("的").strip()
    if model and term in ("","它","这个","当前","这个对象","当前对象","当前选区","这个部件","该设备"):
        selected=d.view.get("inspectedObject") or (d.view.get("selection") or {}).get("id")
        ids={selected} if selected in d.book.items and d.book.includes(selected) else set()
    else:
        ids={uid for uid in d.book.labels.get(term.casefold(),()) if d.book.includes(uid)}
        if "/" in term:
            ids.update(uid for uid in d.book.focusable if d.book.includes(uid) and
                       term in (d.book.path(uid,2),d.book.path(uid,3)))
    if model:
        ids={u for u in ids if d.book.items[u]["kind"]=="part"}
    d.original=d.original_title=d.original_note=""
    d.proofs=[]
    d.proof_index=d.original_pos=0
    if len(ids)!=1:
        d.view=scene("需要明确出处",note="未引用上次选区的资料。")
        return d.say("同名对象有多个，请指明所属部件。" if ids else "没有找到与所问对象完全对应的依据，没有沿用上一项。")
    uid=next(iter(ids))
    if uid in refresh.pending(d.state):
        raise Problem("source.stale",uid)
    d.view=cards(d.book.path(uid,2),[d.book.caption(uid)])
    d.focus=uid
    d.task="C3"
    if model:
        if not d.lib:
            return d.say("当前窗口没有获准回查原件，无法核实型号依据。")
        trace=d.w.trace(uid)
        require(trace["revision"]==d.rev,"edit.conflict",trace["revision"])
        for link in trace["sources"]:
            if not agent_sources.declared_model(link) or not link.get("quote") or type(link.get("index")) is not int:
                continue
            doc=link["source"]
            sha=link["sha256"]
            observed,_=refresh.read(d.lib,d.key,d.state,doc)
            require(observed==sha,"source.stale",doc)
            raw,=d.w.source_rows(d.state["sources"][doc],link["index"])
            require(link["locator"]==raw["locator"] and link["quote"] in raw["text"],
                    "source.locator","declared model")
            d.proofs.append(dict(doc=doc,sha=sha,index=link["index"],locator=link["locator"],
                                 inspectedObject=uid))
        if not d.proofs:
            return d.say(d.book.name(uid)+"没有直接声明型号的资料行，未用类型名或接线记录代替。")
    else:
        d.proofs=d.book.proofs[uid].copy()
    return reference(d)


def reference(d,step=None,offset=0):
    if step is not None:
        if not d.steps or not 0<=step<len(d.steps):
            return d.say("当前没有这一步。请先说明要核对哪条通路。")
        row=d.steps[step]
        if d.view.get("loadReview"):
            from .load_review import _critical
            d.proofs=pins(_critical(row["parameters"],row) or row["parameters"])+d.book.proofs[row["id"]]
        else:
            d.proofs=pins(row.get("parameters",[]))+row.get("evidence",[])+d.book.proofs[row["id"]]
        if not d.proofs:
            return d.say("这一段只有设计声明，没有确切的原文引用，不能当作实物证明。")
    if not d.proofs:
        return d.say("当前结论没有可直接回查的资料行。模型声明与实物依据需要区分。")
    distinct={}
    for proof in d.proofs:
        distinct[proof["doc"],proof["index"],proof.get("nativeRole")]=proof
    d.proofs=list(distinct.values())
    if not 0<=offset<len(d.proofs):
        return d.say("当前已经没有更多引用。")
    proof=d.proofs[offset]
    doc=proof["doc"]
    sha=proof.get("sha") or proof["sha256"]
    if proof.get("nativeRole") and d.state["bindings"][doc]["ext"]==".epro2":
        from ..native_quote import original
        record=original(d.lib,d.key,d.w,d.rev,doc,sha,proof["index"],proof["nativeRole"])
        role={"designator":"位号","record":"设计记录","model":"器件库型号","device":"器件库关联"}[record["role"]]
        d.proof_index=offset
        if proof.get("designContext"):
            proof=dict(proof,receipt=dict(file=d.source_name(doc),sha=sha,doc=doc,
                archive=record["member"],line=record["line"],role=record["role"]))
            d.proofs[offset]=proof
        d.original=record["text"]
        d.original_title=f"{role} · 第 {record['line']} 行"
        d.original_note=f"引用 {offset+1} / {len(d.proofs)}　文件指纹 {sha[:12]}　"+record["member"]
        raw_page(d,0)
        return d.say(f"已核对同一份原件的{role}，图中为第 {record['line']} 行原文。"+
                     ("可以继续看这一行的下一页。" if len(d.original)>185 else ""))
    load=d.view.get("loadReview")
    result=agent_sources.citation(d.lib,d.key,d.w,d.rev,doc,sha,proof["index"])
    loc=result["locator"]
    if proof.get("designContext"):
        d.proofs[offset]=dict(proof,receipt=dict(file=d.source_name(doc),sha=sha,doc=doc,
            line=loc.get("row",loc.get("line")),role="material" if "row" in loc else "record"))
    pos=(((loc.get("sheet","")+" " if loc.get("sheet")!="CSV" else "")+"第 "+str(loc["row"])+" 行") if "row" in loc else
         "第 "+str(loc["line"])+" 行" if "line" in loc else "第 "+str(loc["page"])+" 页" if "page" in loc else
         compact(json.dumps(loc,ensure_ascii=False),62))
    if loc.get("member")=="word/document.xml":
        pos=(f"表 {loc['table']} 第 {loc['row']} 行" if "table" in loc else f"正文第 {loc['paragraph']} 段")
    elif "page" in loc and "paragraph" in loc:
        pos=f"第 {loc['page']} 页第 {loc['paragraph']} 段"+("（隐藏页）" if loc.get("hidden") else "")
    text=result["text"]
    if "procedureLine" in proof:
        # A page may contain several independent transitions. Never show its
        # opening paragraph as the source for an unrelated later sentence.
        raw,=d.w.source_rows(d.state["sources"][doc],proof["index"])
        exact=proof["procedureLine"]
        require(loc==proof["procedureLocator"]==raw["locator"] and
                exact in (line.strip() for line in raw["text"].splitlines()),
                "source.locator","behavior row no longer matches")
        text=exact
    try:
        record=json.loads(text)
    except (json.JSONDecodeError, ValueError):
        record=None
    if type(record) is dict and not any(isinstance(v,(dict,list)) for v in record.values()):
        text="　".join(k+" "+str(v) for k,v in record.items() if v not in ("",None))
    d.proof_index=offset
    d.original=text
    d.original_pos=0
    d.original_title=d.source_name(doc)+" · "+pos
    d.original_note=f"引用 {offset+1} / {len(d.proofs)}　文件指纹 {result['sha256'][:12]}　已复查原件"
    if result.get("heading"):
        d.original_note+="　可问表头"
    raw_page(d,0)
    if load:
        d.view["loadReview"]=dict(load,mode="quote",step=step+1 if step is not None else load.get("step"))
    return d.say(f"已重新打开同一份原件，定位到{pos}。"+("还有其他依据可以继续看。" if len(d.proofs)>offset+1 else ""))


def more(d,q,sign):
    if re.search("原文|下页|上一页|下一页",q):
        position=d.original_pos+sign*185
        if not 0<=position<len(d.original):
            return d.say("这一行已经到头了。可以看其他依据，或回到原图。")
        reference(d,offset=d.proof_index)
        load=d.view.get("loadReview")
        raw_page(d,position)
        if load:
            d.view["loadReview"]=load
        return d.say("仍是同一个原文位置，已重新核对来源。")
    return reference(d,offset=d.proof_index+sign)


def raw_page(d,offset):
    text=d.original
    part=text[offset:offset+185]
    d.original_pos=offset
    more=offset+len(part)<len(text)
    d.view=scene(d.original_title,kind="quote",note=d.original_note+("　下页还有原文" if more else ""))
    d.view["quote"]=part
    if 0<=d.proof_index<len(d.proofs):
        if uid:=d.proofs[d.proof_index].get("inspectedObject"):
            d.view["inspectedObject"]=uid
        detail=d.proofs[d.proof_index].get("designContext")
        if detail:
            receipt=d.proofs[d.proof_index]["receipt"]
            d.view["designProof"]=dict(detail,receipt=receipt,more=more,offset=offset)
        origin=d.proofs[d.proof_index].get("portContext")
        if origin:
            from .formal import attach
            attach(d,origin,more)
    return bool(part)


def neighbors(d,uid,offset=0):
    """Only explicit, incident port links, without transitive closure through a part."""
    from ..views import view
    if d.chart is None:
        d.chart=view(d.w,d.rev)
    d.task="D1"
    d.focus=uid
    d.scope=d.book.principal(uid)
    d.facet="structure"
    d.steps=[]
    d.study=d.last_route=None
    d.pair=[]
    items=d.book.items
    by_peer={}
    for e in d.chart["links"]:
        if e["role"] not in ("connection","interface","flow","membership"):
            continue
        entry=items[e["id"]]
        a,b=entry["left"],entry["right"]
        if uid in (a,b) and a!=b:
            by_peer.setdefault(a if b==uid else b,[]).append(e)
    peers=sorted(by_peer,key=lambda x:items[x]["path"])[offset:offset+d.limit-1]
    ids=[i for x in peers for i in by_peer[x]]
    routes.check_sources(d.w,d.lib,d.key,dict(paths=[ids],revision=d.rev))
    proof=routes._proofs(d.w,d.state,{i["id"] for i in ids})
    d.proofs=d.book.proofs[uid]+[p for i in ids for p in proof[i["id"]]]
    d.proof_index=0
    d.paging=("port",offset,len(by_peer))
    nodes=[node(i,d.book.name(d.book.principal(i)),d.book.name(i),"port",
                focus=(i==uid),tag="选定端口" if i==uid else "直接端点") for i in [uid]+peers]
    links=[edge(items[e["id"]]["left"],items[e["id"]]["right"],e["role"]) for e in ids]
    note=f"显示 {len(peers)} / {len(by_peer)} 个直接端点。箭头只表示已声明的流向。"
    if not peers:
        note="仅在当前模型内核对，缺少连线不能证明实物断开。"
    d.view=scene(d.book.path(uid,2),nodes,links,note=note,omitted=len(by_peer)-len(peers))
    return d.say(f"这个端口直接关联 {len(by_peer)} 个端点。"+("未沿部件继续扩展。" if peers else "没有找到明确连接。"))


def trace(d,a,b,mode="structure",*,quoted=False,choice=0,offset=0,only_flow=None):
    r=routes.search(d.w,d.rev,a,b,mode,require_quotes=quoted,only_flow=only_flow,transfer_scope=d.book)
    if d.lib:
        r=routes.check_sources(d.w,d.lib,d.key,r)
    d.pair=[a,b]
    d.last_route=(a,b,mode,quoted,choice)
    d.task="D2" if mode=="structure" else "D4"
    title=d.book.name(a)+(" → " if mode=="flow" else " ↔ ")+d.book.name(b)
    if not r["paths"]:
        d.steps=[]
        d.proofs=[]
        stops=[node(x["port"],d.book.path(x["port"],2),"显式通路在这里停止",tone="undecided")
               for x in r.get("stops",[]) if x.get("port") in d.book.items]
        d.view=cards(title,stops[:4],note="仅核对模型中可追溯的连接")
        return d.say(("搜索未穷尽，结论待查。" if r["truncated"] else "没有找到连续的显式路径。")+
                     ("仅按已声明的传输方向查找。" if mode=="flow" else "")+
                     ("部分关系缺少可用引文。" if r["withoutQuotes"] else "")+"不能据此判定实物断开。")
    if choice>=len(r["paths"]):
        return d.say("已没有其他已找到的通路。")
    path=r["paths"][choice]
    d.steps=steps=[dict(x,left=x["start"]["id"],right=x["end"]["id"]) for x in path]
    d.proofs=pins(steps)
    d.proof_index=0
    d.view=d.book.steps(steps,title,limit=d.step_limit,offset=offset,chart=d.chart)
    d.paging=("trace",offset,len(steps))
    internal=sum(e["role"]=="internal" for e in steps)
    mates=sum(e["role"]=="interface" for e in steps)
    if mates:
        d.task="D3"
    text=f"这条路径共 {len(steps)} 段"
    if internal:
        text+=f"，经过 {internal} 段器件内部通路"
    if mates:
        text+=f"，有 {mates} 处接口配接"
    if len(r["paths"])>1 or r["truncated"]:
        text+="。"+("还有其他通路" if len(r["paths"])>1 else "搜索结果有限")
    if r["branches"]:
        text+="。有 "+str(len(r["branches"]))+" 处分支"
    if any(e.get("transfer") for e in steps):
        return d.say(text+"。流向标注只来自同一对端口的传输声明，不代表整段贯通或实物装配。")
    return d.say(text+("。箭头来自明确的数据流声明。" if mode=="flow" else "。只表示设计连接次序，方向和实物装配未确认。"))


def channel(d,offset=0):
    from .interface_review import inspect
    return inspect(d,offset=offset)


def power_pair(d,ids,*,use_selection=True):
    if len(ids)==2:
        return ids
    if not ids and use_selection and d.pair:
        return d.pair
    # Permit an omitted source only where the native role resolves to a single exact instance.
    _,types=feasibility._roles(d.state)
    options=[]
    for role in ("DirectSource","DirectLoad"):
        group=[u for u,e in d.book.items.items() if d.book.includes(u) and e["kind"]=="port" and types.get(e.get("definition"))==role]
        if ids:
            selected=[i for i in group if ids[0] in (i,d.book.principal(i))]
            if selected:
                group=selected
        if len(group)!=1:
            return None
        options.append(group[0])
    if ids and (len(ids)>1 or not any(ids[0] in (i,d.book.principal(i)) for i in options)):
        return None
    return options


def limits(d,a,b,phase,offset=None,*,changes=None):
    from .load_review import evaluate
    return evaluate(d,a,b,phase,offset,changes)


def explain(d,index):
    if d.study and d.study.get("phase") in PHASES and d.view.get("loadReview"):
        from .load_review import explain as step_details
        return step_details(d,index)
    if not 0<=index<len(d.steps):
        return d.say("当前结果中没有这一步，可以换一段。")
    row=d.steps[index]
    d.proofs=pins(row.get("parameters",[]))+row.get("evidence",[])+d.book.proofs[row["id"]]
    d.proof_index=0
    d.task="F4" if "status" in row else "D4"
    detail=d.book.path(row["left"],2)+(" → " if row.get("role")=="flow" else " ↔ ")+d.book.path(row["right"],2)
    values=[node(p["id"],d.book.name(p["id"]),unit(p["value"]),tag="模型参数") for p in row.get("parameters",[])]
    if d.study and d.study.get("phase") in PHASES:
        values=[node(p["id"],d.book.name(p["id"]),unit(p["value"]),tag="输入") for p in d.study["inputs"]]+values
        d.proofs+=pins(d.study["inputs"])
    title=d.book.name(row["id"])
    d.view=cards(title,values or [node("step",ROLES.get(row.get("role"),"连接"),detail)],note=detail)
    if row.get("reason"):
        return d.say(REASONS.get(row["reason"],"核对依据不足。"))
    if values:
        return d.say(f"第 {index+1} 项{VERDICT[row['status']]}。"+("可回查参数原行。" if d.proofs else "只有设计声明。"))
    return d.say(ROLES.get(row["role"],"连接")+"。"+detail+"。"+("原行可回查。" if d.proofs else "没有可回查的资料行。"))
