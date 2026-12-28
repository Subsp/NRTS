"""A tool-driven, local investigative assistant. All output facts come from checked readers."""
from concurrent.futures import ThreadPoolExecutor
import re

from . import agent_sources, capacity, intent, investigations as desk, native, routes
from .kernel import Problem, require
from .refresh import pending

NAMES={"manual":"查证厂商手册声明","assembly":"核对设备和连接来源","procedure":"提取流程与条件","team_blocked":"角色交叉核验未通过","help":"介绍可用操作","clarify":"澄清意图","inspect":"检查模型和直接依据","route":"追踪关系",
       "focus":"定位视图","peers":"检查同级端口","channels":"核验接口参数","series":"核验路径负载",
       "rules":"检查原生约束","capacity":"调查数据流和瓶颈","search":"检索资料","followup":"补读并复验工况",
       "issue":"核对问题原件","board":"核对板内网络","edit":"编译修改建议"}
SAY={"not_applicable":"工况不适用","satisfied":"满足","violated":"违反","undecided":"无法判定"}
REASONS={
    "model.unrequested":"提案与要求的名称、目标、数值或单位不一致，没有生成可写入的变更。",
    "model.budget":"本次模型调用预算已用完，未形成可用提案。",
    "model.schema":"模型回复格式不完整，未使用这份结果。",
    "model.turn":"模型没有返回一份完整、独立的答复。没有发起工程操作。",
    "model.window":"本次调查的可用时间不足。没有继续提交请求。",
    "model.missing":"本机模型服务不可用。没有使用外部结果。",
    "model.intent":"未能确认模型建议的操作类型。请说明目标和范围。",
    "model.command":"模型建议的操作没有明确目标。未提交修改。",
    "model.transport":"模型服务没有返回。工程未修改，仍可在本地核对。",
    "model.timeout":"模型等待超时。工程未修改，仍可在本地核对。",
    "model.tools":"模型尝试了未授权的工具操作，回复已拒绝。",
    "manual.selection":"没有唯一、完整且有效的厂商与型号原行。可以说出具体型号独立查手册，不会自动认定适用。",
    "manual.model_conflict":"版图库的型号与物料表不同。尚不能确定应使用哪份手册。请核对两处原行，未代选型号。",
    "manual.empty":"授权范围内没有已附加的可读手册。请先附加一份有文字的资料。",
    "manual.cancelled":"没有继续查手册，未执行修改。",
    "manual.unknown":"未能识别完整的型号、修订或条件。没有改用相似的编号，也没有按位号认定型号。",
    "manual.snapshot":"原文解析与资料快照不一致，不能据此回答。",
    "manual.ambiguous":"请一次指定一个厂商、型号、参数、工况或限值种类。没有自动选定其中一项。",
    "manual.filter":"这项限制条件无法原样核对，未作推断。",
    "manual.filename":"无法唯一定位指定的手册文件。请用已授权目录下的完整相对名称。",
    "manual.context":"请用文档修订号查手册。板卡或实物版本不能代替手册修订。",
    "manual.budget":"授权资料超出单次补读预算。请指定手册文件名，未选择部分资料作结论。",
    "schedule.empty":"未找到适用的设备清单。请核对上级编号和适用范围。",
    "schedule.extension_target":"手工增补引用的对象已改变，不能自动转移到其他对象。",
    "schedule.generated":"设备清单生成的声明受原件保护。可新增独立声明，或核对资料换版。",
    "schedule.extension_stale":"资料已变更，请先复核整机草稿。",
    "schedule.extension_mismatch":"上级设备身份改变，请确认资料与手工增补的对应关系。",
    "procedure.disabled":"此工作区未开放行为建模。","procedure.budget":"请缩小到一份流程说明。",
    "assistant.team":"请分别说出两到三项独立的修改，每项说明对象和改法。仍需在预览后确认。",
    "assistant.team_unchanged":"该项没有变化。请明确新的改法，未重复调用模型。",
    "assistant.team_value":"这一项还没有核实参数对象。请完整重述该项的对象、数值和单位。",
    "assistant.team_scope":"没有相同范围的分工记录，或没有这一项。请重新提出各项要求。",
    "assistant.ambiguous":"存在同名对象，请用完整路径指定。",
    "assistant.endpoints":"请给出两个不同端点的完整路径，或选中起点后说明终点。",
    "assistant.missing":"未找到唯一对应的声明。请核对完整路径。",
    "assistant.edit_clarify":"需要更明确的修改指令。可选中上层后说“新增测温模块”，或选中参数后说“改为 18 伏”。",
    "assistant.payload":"这个端口类型没有唯一的载荷方向。请先说明要传输什么，或直接声明普通端口。",
    "assistant.rule_clarify":"请给出具体的规则名、参数和比较条件。例如新增规则 供电余量，要求输出低于额定上限。",
    "assistant.interface_clarify":"请说明接口名称、两端各自的部件和端口，或先定义使用的端口类型。",
    "author.scope":"操作超出当前的共同归属范围。请说明两个部件共同的上级。",
    "author.name":"请给出单个名称，不要把多个操作放进名称。",
    "author.type":"所指定的类型和目标声明不一致。请先核对部件、端口或接口类型。",
    "author.constraint":"请给出两个不同的参数，或给出一个带单位的限值。",
    "wire.duplicate":"两端已有连接，未重复建立。",
    "wire.role":"同一类型的两个端口承担相同传输角色，不能直接配对。",
    "assistant.frame_scope":"没有唯一对应的有向数据流。请按模型给出流名称或发送端和接收端，不会套用刚才的传输条件。",
    "assistant.scenario":"工况存在歧义，暂不合计。请给出单路未压缩条件，或说明各路是否同工况、同时发送且共用净带宽。",
    "assistant.library":"请从授权资料目录打开工程。","assistant.table_budget":"工况表过大，本次保留待查。",
    "author.in_use":"其他声明仍引用这个对象，不能直接修改。","author.protected":"所选对象包含受保护的声明或约束。",
    "author.file":"目标不在允许编辑的文件内。请选择自主设计包，或回到资料换版流程。",
    "author.generated":"不能直接改写资料生成的模型。","author.unit":"单位与当前声明不一致，请保留原单位。",
    "author.disabled":"当前工程没有授予模型编辑权限。","author.exists":"同层已经存在这个名称。",
    "author.literal":"计算式或默认值不能被直接改写为常数。","author.value":"请给出明确的数值和原单位。",
    "wire.incompatible":"端口类型或接口角色不兼容。","wire.direction":"接口角色顺序或端口方向不符。",
    "wire.scope":"两端跨过了尚未声明的边界。请先补充上层端口。","wire.multiple":"存在多个实例，不能唯一定位端口。",
    "word.partial":"文档有未读内容。可以查询已读原行，不能据此确认完整限值或行为。",
    "assistant.budget":"核对范围过大，请指明工况表名称。",
    "assistant.table_budget":"这份表格超出单次补读范围，未作推断。",
    "source.stale":"原件与快照已经不同，请先让我核对换版影响。","library.unavailable":"授权资料已移动或不可读。",
    "route.overlap":"两端包含相同端口。请指定两个不同的端点。",
    "study.native":"当前尚无可求值的原生模型。","view.native":"请先建立系统草稿。",
}


def _plain(text,unknown=False,**data):
    return dict(text=text[:4500], outcome="unknown" if unknown else "suggestion",work=data)


def _inspect(session,state,plan,base_trace):
    uid=plan["focus"]
    trace=base_trace if uid==session.claim["target"]["id"] else session.inspect(uid)
    items=state["items"]
    e=items[uid]
    children=[i for i in items.values() if i["owner"]==uid]
    ports=[i for i in children if i["kind"]=="port"]
    parts=[i for i in children if i["kind"]=="part"]
    attrs=([e] if e["kind"]=="attribute" else [i for i in children if i["kind"]=="attribute"])
    text=[e["path"]]
    if uid in pending(state):
        return _plain(e["path"]+" 的依据已失效，请先重新核对来源。", True,
                      inspection=dict(id=uid,stale=True))
    names=[]
    checked=set()
    citations=[]
    scopes=set()
    for link in trace["sources"]:
        if session.lib and link["source"] not in checked:
            from .refresh import read
            read(session.lib,session.key,state,link["source"])
            checked.add(link["source"])
        if session.lib and len(citations)<8 and type(link.get("index")) is int and link.get("quote"):
            doc=link["source"]
            citations.append(agent_sources._cite(doc,state["bindings"][doc],link["index"],link))
        if link.get("origin")=="schedule":
            from .assembly import title
            scopes.add(title(state["assemblies"][link["group"]]["scope"]))
        if model:=agent_sources.declared_model(link):
            names.append(model)
    names=list(dict.fromkeys(names))
    text.extend("适用范围 · "+s for s in sorted(scopes))
    if names:
        text.append("来源声明型号"+"、".join(names[:5])+("，存在多个候选。" if len(names)>1 else "。"))
    elif e.get("definition") in items:
        text.append("声明类型为 "+items[e["definition"]]["path"]+"，未确认实物型号。")
    else:
        text.append("没有与当前对象直接绑定的型号。")
    for label,group in (("下级部件",parts),("端口",ports)):
        if group:
            text.append(label+" "+str(len(group))+" 个 · "+"、".join(c["name"] for c in group[:8])+
                        ("…" if len(group)>8 else ""))
    if attrs:
        with session.tool("native_eval"):
            values=native.evaluate(session.w,session.base,[x["path"] for x in attrs[:8]])
            text.append("当前参数\n"+values["output"].strip()[:750])
    if e["kind"]=="connection":
        text.append("显式端点为 "+items[e["left"]]["path"]+(" → " if e["metaclass"]=="FlowUsage" else " ↔ ")+items[e["right"]]["path"])
    text.append(f"有 {len(trace['sources'])} 处直接引用，{len(trace['issues'])} 项待核对。实物适用性未知。")
    q=session.claim["question"]
    missing=("型号" in q and len(names)!=1) or ("参数" in q and not attrs)
    return _plain("\n".join(text),missing,citations=citations,inspection=dict(
        id=uid,stale=False,models=[m[:240] for m in names[:5]],modelCount=len(names),
        scope=sorted(scopes)[:3],portCount=len(ports),issues=len(trace["issues"]),
        direct=len(trace["sources"])))


def _path(session,state,plan):
    pair=plan["pair"]
    for uid in pair:
        if uid not in session.references:
            session.inspect(uid)
    with session.tool("model_route"):
        r=routes.search(session.w,session.base,*pair,mode=plan["mode"])
        r=routes.check_sources(session.w,session.lib,session.key,r)
    diagram=dict(kind="route",start=pair[0],end=pair[1],mode=plan["mode"])
    if not r["paths"]:
        message="搜索预算不足或存在未投影关系。" if r["status"]=="inconclusive" else "没有找到连续的显式路径。"
        if r["stops"]:
            message+="可追溯的断点包括 "+state["items"][r["stops"][0]["port"]]["path"]+"。"
        return _plain(message+"不能由同名或同类型推断配接。",True,diagram=diagram)
    path=r["paths"][0]
    if len(path)<=5:
        for step in path:
            session.inspect(step["id"])
    internal=[s for s in path if s["role"]=="internal"]
    desc=f"找到 {len(r['paths'])} 条路径，首条有 {len(path)} 段"
    desc+="，其中 "+str(len(internal))+" 段器件内部通路。" if internal else "。"
    def label(step):
        edge=state["items"][step["id"]]
        parent=state["items"].get(edge.get("owner"),{})
        return parent.get("name","")+" / "+edge["name"] if step["role"]=="internal" else edge["name"]
    desc+="\n"+" → ".join(label(s) for s in path[:12])
    if len(path)>12:
        desc+="…"
    if len(path)==1:
        desc+="\n"+path[0]["start"]["path"]+(" → " if plan["mode"]=="flow" else " ↔ ")+path[0]["end"]["path"]
    desc+=("\n方向取自模型声明。" if plan["mode"]=="flow" else "\n仅为结构连接顺序，方向和装配未知。")
    if r["truncated"]:
        desc+="已到搜索或显示上限。"
    citations=[]
    for step in path:
        for pin in step["evidence"]:
            if session.lib and len(citations)<8:
                citations.append(agent_sources._cite(pin["doc"],state["bindings"][pin["doc"]],pin["index"],pin))
    return _plain(desc,diagram=diagram,citations=citations)


def _board_pair(s,target,labels):
    from .board_view import view
    from .board_evidence import common
    with s.tool("board_pair"):
        data=view(s.w,s.base,**target["design"])
        pair=[next(p for p in data["components"] if p["id"]==target["id"])]
        for ref in labels:
            matches=[p for p in data["components"] if p["ref"]==ref]
            if len(matches)!=1:
                return _plain("此版图中位号 "+ref+" 对应 "+str(len(matches))+" 个器件，无法唯一核对。请指定同一版图中的器件。", True)
            if matches[0] not in pair:
                pair.append(matches[0])
        if len(pair)!=2:
            return _plain("请选中一个器件并给出同一版图内唯一的对端位号。", True)
        a,b=pair
        s.inspect(b["id"])
        rows=common(data,a["id"],b["id"])
        lines=[a["ref"]+" / "+b["ref"]+" · 当前版图有 "+str(len(rows))+" 条已验证的共同网络。"]
        def pins(ends):
            return "、".join(e["number"]+"（行 "+str(e["line"])+"）" for e in ends[:4])+("…" if len(ends)>4 else "")
        for row in rows[:4]:
            s.inspect(row["id"])
            lines.append(row["name"]+" · 网络行 "+str(row["line"])+"　"+a["ref"]+" / "+pins(row["left"])+
                         " ↔ "+b["ref"]+" / "+pins(row["right"]))
        if len(rows)>4:
            lines.append("这里只列前 4 条，在图面展开全部端子。")
        if not rows:
            lines.append("未核验网络不参与比较，未发现同网不能证明断开，不推定经过中介器件。")
        lines.append("仅核对设计中的同网归属，信号类型、方向和实物配接仍需其他依据。")
        return _plain("\n".join(lines),not rows,diagram=dict(kind="board",target=target,other=b["id"]))


def _board(session,state,trace):
    target=trace["target"]
    design=target["design"]
    if session.lib:
        from .refresh import read
        read(session.lib,session.key,state,design["doc"])
    q=session.claim["question"]
    if target["type"]=="Component" and re.search("共同|同网|相同|连接|直连|关系|走线|路径|连通|之间|相连|有无|映射|对照",q):
        labels=list(dict.fromkeys(re.findall(r"(?<![a-zA-Z0-9_])[a-zA-Z]{1,8}[0-9]+[a-zA-Z]?(?![a-zA-Z0-9_])",q)))
        if labels:
            return _board_pair(session,target,labels)
    c=trace["connections"]
    label=trace.get("display") or {}
    model=label.get("model") or trace["record"].get("model")
    text=[target["path"]+" · 原件第 "+str(target["line"])+" 行。"]
    if model:
        text.append("型号 "+str(model))
    else:
        text.append("未找到唯一的型号声明。")
    text.append("找到 "+str(c["total"])+" 个可追溯的多器件网络端点。")
    grouped={}
    for r in c["rows"]:
        grouped.setdefault(r["net"],r)
    for entry in list(grouped.values())[:4]:
        text.append(str(entry["name"])+" · 网络原行 "+str(entry["netLine"]))
    if c["next"] is not None:
        text.append("仅展示部分端点，可回到版图逐个查看。")
    text.append("不能由同网判断信号方向、跨板连接或实物装配。")
    return _plain("\n".join(text),not c["total"],diagram=dict(kind="board",target=target))


def _plan_edit(session,plan):
    require(session.lib and session.lib.projects[session.key].get("authoring"),"author.disabled","draft")
    with session.tool("compile_proposal"):
        from .authoring import run, ACTOR
        from .store import Workspace
        w=Workspace(session.w.path,actor=ACTOR,read_only=True)
        r=run(w,session.lib.author_files(session.key,w.read(session.base)[1]),
              dict(kind="edit",commands=plan["commands"],base=session.base),True)
    present=session.w.read(session.base)[1]["items"]
    for effect in r["effects"]:
        if effect.get("old") and effect["old"] in present and effect["old"] not in session.references:
            session.inspect(effect["old"])
    text=f"已编译 {len(r['effects'])} 项建议，间接影响 {r['impact']['dependent']} 个声明。"
    if r["eligible"]:
        text+="可以告诉我要保留哪些修改，或进一步核对差异。尚未修改工程。"
    else:
        text+="当前方案无法保存。"+("存在违反的原生约束。" if r["checks"]["violated"] else "请核对来源或受保护目标。")
    return _plain(text,not r["eligible"],commands=plan["commands"])


def _capacity(session,state,plan,focus):
    previous=session.claim.get("previous") or {}
    from . import frame_input,frame_sharing
    earlier=previous.get("reply",{}).get("work",{})
    last=earlier.get("scenario",{}) if plan.get("continueScenario") else {}
    supplied=earlier.get("unassigned",{}) if plan.get("fromOptions") else last
    prior=earlier.get("sharingQuestion") if plan.get("continueScenario") or plan.get("fromOptions") else None
    values,ask=frame_input.request(session.claim["question"],supplied,prior)
    query=frame_input.question(session.claim["question"])

    def check_route():
        with session.tool("role_path"):
            return capacity.link(session.w,state,session.base,focus,plan.get("pair"),
                                 flow_id=plan.get("flow"),lib=session.lib,key=session.key,offset=plan.get("offset",0))
    def check_rate():
        with session.tool("role_rate"):
            return capacity.study(values,stream_limit=query=="streams")
    def check_rules():
        with session.tool("role_rules"):
            return native.check_state(state)["verification"]

    if ask:
        path=check_route()
    else:
        session.event("parallel","并行核对流向、负载和现有约束，再校核三份结果。")
        with ThreadPoolExecutor(max_workers=3,thread_name_prefix="nrts-review") as pool:
            jobs=[pool.submit(f) for f in (check_route,check_rate,check_rules)]
            path,rate,rules=[f.result() for f in jobs]
    session.check()
    if path.get("stale"):
        return _plain("要查的数据流有过期依据。请先重新核对资料，再判断传输条件。",True,blocked="source.stale",scenario={})
    if path["count"]!=1:
        summary=("这个方向没有对应的明确数据流。" if not path["count"] else
                 f"这个范围有 {path['count']} 条可能的数据流。")
        return _plain(summary+"请指定模型中的流名称或发送端和接收端。"+"、".join(path["candidates"]),
                      True,scenario={},options=path["candidates"],count=path["count"],offset=path["offset"],
                      unassigned=values if path["candidates"] else {},
                      sharingQuestion=ask if path["candidates"] else None)
    pair=path["pair"]
    plan.update(pair=pair,flow=path["id"])
    if last:
        require(earlier.get("plan",{}).get("flow")==path["id"],"assistant.frame_scope","flow replaced")
    proof=session.inspect(path["id"])
    for uid in pair:
        if uid not in session.references:
            session.inspect(uid)
    require([proof["element"][x] for x in ("left","right")]==pair,"assistant.binding",path["id"])
    if ask:
        session.event("clarify","已核对所选流。共享条件还没有明确，未使用上次的容量结论。")
        return _plain(frame_sharing.clarify(ask),True,scenario=values,sharingQuestion=ask)
    session.event("cross_review","已重读有向流及两端。将结构通路和用户给出的传输条件分开判断。")
    diagram=dict(kind="route",start=pair[0],end=pair[1],mode="flow")
    summary_check=dict(violated=rules["violated"],undecided=rules["undecided"])
    review=dict(path=path,query=query,model=summary_check,removed=sorted(set(last)-set(values)),
                changed=sorted(k for k,v in values.items() if last.get(k)!=v))
    summary=[path["name"]+" · "+state["items"][pair[0]]["name"]+" → "+state["items"][pair[1]]["name"]+"。"]
    if path["hops"] is not None:
        summary.append("结构上有 "+str(path["hops"])+" 段路径"+("，另有待区分的分支。" if path["ambiguous"] else "。"))
    else:
        summary.append("有传输意图，但尚未找到对应的显式结构连接。")
    if rules["violated"] or rules["undecided"]:
        summary.append(f"全模型另有 {rules['violated']} 项违反、{rules['undecided']} 项未判定，未归因于这条流。")
    group=rate.get("sharedStreams")
    trial=f"{group} 路同工况同时共用净带宽" if group else "单路未压缩"
    if rate["missing"]:
        summary.append(trial+"试算还缺"+"、".join(rate["missing"])+"。请给出每路的图像条件和总可用净带宽。")
    else:
        summary.append(f"按你给定的{trial}条件，净载荷需 {rate['required']:.10g} 吉比特每秒，"
                       f"可用 {rate['available']:.10g} 吉比特每秒，"
                       +("已超过净带宽。" if rate["status"]=="violated" else "在给定净带宽内。"))
        summary.append("这段估算只检查图像净载荷，未核验协议开销、缓存和持续处理能力。")
    if "maxWholeFps" in rate:
        summary.append(("每路" if group else "")+f"净载荷的整帧上限是每秒 {rate['maxWholeFps']} 帧，已复查再加一帧将超过限值。")
    if "maxWholeStreams" in rate:
        summary.append(f"同样图像规格和帧率下，按净载荷最多共用 {rate['maxWholeStreams']} 路，未证明实物支持。")
    if "margin" in rate:
        summary.append(("缺少" if rate["margin"]<0 else "余量为")+f"{abs(rate['margin']):.10g} 吉比特每秒。")
    return _plain("\n".join(summary),bool(rate["missing"] or not path["hops"] or path["ambiguous"]),
                  scenario=values,diagram=diagram,calculation=rate,frameReview=review)


def _execute(s,state,plan,trace):
    kind=plan["intent"]
    uid=s.claim["target"]["id"]
    if kind=="help":
        return _plain("我能核查当前器件和参数、追踪两个端点、定位风险、检索资料并拟定修改。"
                      "可问“当前对象有哪些端口”，或选中上层后说“新增测温模块”。工程修改需经过预览确认。")
    if kind=="clarify":
        return _plain("请说明要检查的对象、参数或两个端点。我还不能从这句话确定工程操作。",True)
    if kind=="issue":
        keys=s.claim["target"].get("members",[uid])
        for k in keys:
            if k!=uid:
                s.inspect(k)
        return _plain("回查了 "+str(len(keys))+" 个问题对象的原始记录。记录已定位，仍需结合构型和实际连接判断。",True)
    if kind=="board":
        return _board(s,state,trace)
    if kind=="team_blocked":
        explanation={"partial":"有角色未通过独立编译或超过尝试次数。","collision":"多个角色修改同一对象，目标有冲突。",
                     "review":"交叉复核未确认指令与提案一致。",
                     "review_unavailable":"交叉复核没有返回可用结论。"}
        ambiguous=[str(e["role"]) for e in plan["team"] if e.get("code")=="model.clarify"]
        detail=("第 "+"、".join(ambiguous)+" 项指令不够明确。请补充对象路径、值及原单位。" if ambiguous else explanation[plan["reason"]])
        return _plain(detail+"保留各角色结果，未合并。",True,team=plan["team"])
    if kind=="edit":
        result=_plan_edit(s,plan)
        if "team" in plan:
            result["work"]["team"]=plan["team"]
            result["text"]="已核对各独立角色，并将所有建议一起复验。"+result["text"]
        return result
    if kind=="assembly":
        return _assemble(s,state,plan)
    if kind=="inspect":
        return _inspect(s,state,plan,trace)
    if kind=="route":
        return _path(s,state,plan)
    if kind=="capacity":
        return _capacity(s,state,plan,uid)
    if kind=="search":
        with s.tool("source_search"):
            r=agent_sources.search(s,state,plan["query"])
        info=f"已检索 {r['documents']} 份快照、{r['records']} 条记录，命中 {r['hits']} 处。"
        info+="达到读取预算，仅列已读范围。" if r["bounded"] else ""
        info+="可让我查原行。出现同词不代表同一对象。" if r["hits"] else "缺少匹配依据。"
        return _plain(info,not r["hits"],citations=r["citations"])
    if kind=="procedure":
        with s.tool("extract_procedure"):
            return agent_sources.procedure(s,state,s.claim["question"])
    if kind=="manual":
        from .manual_query import lookup
        return lookup(s,state,s.claim["question"])
    if kind=="followup":
        with s.tool("read_and_recheck"):
            return agent_sources.followup(s,state,s.claim["question"])
    if kind=="peers":
        with s.tool("port_options"):
            opts=desk.port_options(s.w,s.task,s.lease,"proposedLink",0,16)
        valid=[e for e in opts["ports"] if not e["blocker"]]
        message="同文件结构预检共 "+str(opts["total"])+" 个候选，本页可继续核对 "+str(len(valid))+" 个。"
        message+="、".join(e["path"] for e in valid[:5])
        return _plain(message+"。还需要设计意图和参数，未自动选边。",len(valid)!=1 or opts["next"] is not None)
    if kind=="focus":
        from .views import view
        focus=plan["focus"]
        if focus not in s.references:
            s.inspect(focus)
        with s.tool("model_facets"):
            facets=view(s.w,s.base)
        display=plan["facet"] in facets["domains"].get(focus,[]) or any(
            plan["facet"] in e["facets"] and focus in (e["id"],e["left"],e["right"]) for e in facets["links"])
        if not display and plan["facet"]!="structure":
            return _plain("当前对象没有该维度的显式记录。可以切回结构视图核对。",True)
        return _plain("已确定图中位置 · "+state["items"][focus]["path"],diagram=dict(kind="focus",focus=focus,facet=plan["facet"]))
    if kind=="rules":
        with s.tool("native_check"):
            rules=native.check_state(state)["verification"]
        if not rules["rules"]:
            return _plain("当前没有已声明的可执行规则。不能仅凭模型可编译就认定工程可行。",True)
        bad=[r["name"] or r["file"] for r in rules["rules"] if r["status"]!="satisfied"]
        return _plain(f"全模型约束满足 {rules['satisfied']} 项，违反 {rules['violated']} 项，"
                      f"无法判定 {rules['undecided']} 项，不适用 {rules.get('not_applicable',0)} 项。"
                      +"、".join(bad[:6])+" 实物适用性尚未核验。",bool(rules["undecided"]))
    if kind in ("channels","series"):
        from .feasibility import interfaces, series
        with s.tool("study_"+kind):
            if kind=="series":
                a,b=plan["pair"]
                for p in (a,b):
                    if p not in s.references:
                        s.inspect(p)
                r=series(s.w,s.base,a,b,plan["phase"],library=s.lib,key=s.key)
                diagram=dict(kind="series",start=a,end=b,phase=plan["phase"])
            else:
                r=interfaces(s.w,s.base,library=s.lib,key=s.key)
                diagram=dict(kind="channels")
        bad=[row for row in r["rows"] if row["status"]!="satisfied"]
        for row in bad[:3]:
            if row["id"] not in s.references:
                s.inspect(row["id"])
        message=("电流需求 "+r["demand"]+"。" if r.get("demand") else "")
        message+=f"本次核对 {len(r['rows'])} 项，结论为"+SAY[r["status"]]+"。"
        message+="、".join(row["path"]+" "+SAY[row["status"]] for row in bad[:3])
        if r.get("reason"):
            message+="请在图中核对工况和缺失的输入。"
        return _plain(message,r["status"] in ("undecided","not_applicable"),diagram=diagram)
    raise Problem("assistant.intent","unsupported")


def investigate(s):
    target=s.claim["target"]
    trace=s.inspect(target["id"])
    _,state=s.w.read(s.base)
    plan=None
    try:
        if s.provider and target["id"] in state["items"]:
            with s.tool("model_plan"):
                plan=s.provider.plan(s,state)
        else:
            from .example_terms import EXAMPLE_NAMES
            from . import team_review
            if (not ("issue" in target or "design" in target) and
                    team_review.recognize(s.claim["question"],s.claim.get("previous"))):
                plan=team_review.plan(s,state)
            else:
                plan=intent.plan(state,s.claim,names=EXAMPLE_NAMES if getattr(s.lib,"is_example",False) else None)
        require(plan.get("intent") in NAMES,"assistant.intent","unsupported")
        s.event("plan",NAMES[plan["intent"]])
        try:
            result=_execute(s,state,plan,trace)
        except Problem as exc:
            if not plan.get("team") or exc.code.startswith("investigation."):
                raise
            s.check()
            s.event("blocked",exc.code,"blocked")
            result=_plain("各项已单独核对，联合检查未通过。"+REASONS.get(exc.code,"本次未合并。"),
                          True,team=plan["team"],blocked=exc.code)
        if plan.get("coordination"):
            result["work"]["coordination"]=plan["coordination"]
        if plan.get("reason") and plan.get("team"):
            result["work"]["reason"]=plan["reason"]
        s.check()
        result.setdefault("work",{})["plan"]={k:v for k,v in plan.items() if k in ("intent","pair","mode","phase","facet","flow")}
        return result
    except Problem as error:
        if error.code not in REASONS and not error.code.startswith(("wire.","author.","sysml.","native.","operating.")):
            raise
        text=REASONS.get(error.code,"这项操作没有通过工程内核检查。")
        if error.code=="assistant.scenario" and error.details=="sharing denied":
            text="条件不同，已撤下合计。请给出要单独核对的一路及它可用的净带宽。"
        if error.code in ("assistant.ambiguous","author.in_use"):
            text+="\n"+"\n".join(error.details[:6])
        elif error.code=="assistant.missing":
            text+=" "+str(error.details)[:100]
        s.event("blocked",error.code,"blocked")
        if (error.code in ("assistant.frame_scope","assistant.scenario") or (plan or {}).get("intent")=="capacity"
            or error.code=="assistant.ambiguous" and re.search("瓶颈|净带宽|采集链",s.claim["question"])):
            return _plain(text,True,blocked=error.code,plan=dict(intent="capacity"),scenario={})
        if error.code.startswith("manual.") or (plan or {}).get("intent")=="manual":
            return _plain(text,True,blocked=error.code,plan=dict(intent="manual"))
        return _plain(text,True,blocked=error.code)


def _assemble(session,state,plan):
    from . import assembly
    require(session.lib and session.lib.projects[session.key]["draft"],"assistant.library","draft required")
    q=session.claim["question"]
    with session.tool("equipment_scopes"):
        result=assembly.choices(session.w,session.base)
    rows=result["choices"]
    if not rows:
        ready=any(b.get("inboxPath",[])[-1:]==["对象.json"] for b in state["bindings"].values())
        if ready:
            return _plain("当前目录包含旧工程正式记录。请在资料面板核对系统草稿，示意线不参与建模。",
                          proposal=dict(kind="project"))
        return _plain("尚无带明确设备编码和归属的设备清单。请先附加设备清单和接线表。仅凭器件名称不能建立拓扑。",True)
    from . import scope_choice
    fixed,matches,error=scope_choice.resolve(rows,q)
    if error or len(matches)!=1:
        return _plain((error or scope_choice.MULTIPLE)+f" 可核对 {len(matches)} 组。"+
                      "\n"+"\n".join(r["title"] for r in matches[:4]),True,
                      scopeSelection=dict(fields=fixed,reason=error))
    selected=matches[0]
    if not selected["equipment"]:
        return _plain("所选范围缺少设备清单。保留接线和待查端点，未借用其他版本。",True,
                      scopeSelection=dict(fields={},reason="这组缺少设备清单。未借用其他版本。"))
    proposal=dict(kind="assembly",group=selected["key"])
    with session.tool("compile_equipment"):
        r=assembly.run(session.lib,session.key,session.w,dict(proposal,base=session.base),True)
    answer=f'{r["title"]}。已编译 {r["objects"]} 个设备、{r["ports"]} 个端口、{r["links"]} 条关系。'
    if r["partial"]:
        answer+=f'另有 {r["quarantined"]} 行待查，未加入模型。'
    if not r["eligible"]:
        return _plain(answer+"仍需复核受影响的引用或约束，无法保存。",True)
    return _plain(answer+"请核对预览。尚未修改工程，实物适用性未知。",proposal=proposal)
