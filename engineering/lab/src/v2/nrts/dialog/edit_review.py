"""Small, inspectable groups for a single concrete edit, including its native verification."""
from collections import Counter
import re

from .. import native,refresh,rule_trace
from ..kernel import require
from . import analysis
from .scenes import cards,node,VERDICT,EXAMPLE_NAMES

CHANGES=r"预览|改什么|准备改|哪些修改|返回提议|回到提议|看变动|再看一次|改了什么|看修改|做哪些修改"
EFFECTS=r"依赖|影响范围|有何影响|什么影响|影响哪些|影响谁|影响到|波及|受影响|哪些受|关联声明|改动影响"
RULES=r"为什么|原因|哪条|哪里|违反|违规|超限|什么限制|哪些限制|依据|核验结果|重新检查|重算|约束|哪一项|规则|判定|能不能保存"
CURRENT=r"(?:(?:检查|核对|校验|重新计算|重新验证|复算|重算|列出|有哪些|查看|显示|看看|复核|重新检查|工程检查).{0,12}(?:约束|规则|违规|违规项|工程可行性|设计限值|违反)|^(?:请|帮我|执行|做一次|做个|运行)*(?:工程检查|约束检查|可行性检查|检查工程|验证工程|当前约束|工程约束|重算约束|本工程的规则))"
DETAIL=r"具体|涉及|哪些参数|说明|展开|详细|为什么|原因|输入|怎么算|哪一行|如何得出|看数值|依据|解释|判定过程"
DENY=r"不要|别动|别改|取消|不同意|不想|拒绝|撤销|确认|同意|批准|采纳|保存吧|算了|别执行|暂停|不改|先不|别写"
NARROW=r"^(?:请|帮我|我想)?(?:只保留|仅保留|只要|只改|只做|只加|只留下|只应用|只添加|保留)\s*(.+)$"


def short(book,path):
    words=path.split("::")[-2:]
    return " / ".join(EXAMPLE_NAMES.get(s,s) if book.example else s for s in words)


def literal_pair(change):
    suffix=" ["+change["unit"]+"]" if change["unit"] else ""
    return " → ".join(analysis.unit(change[k]+suffix) for k in ("before","after"))


def verb_row(book,c,i,aliases,literals=None):
    from .mutations import OPS
    def caption(key):
        value=c.get(key)
        if value in book.items:
            return book.path(value,2)
        return aliases.get(value,"")
    op=c["op"]
    value=analysis.unit(c.get("value","")+(" ["+c["unit"]+"]" if c.get("unit") else "")) if "value" in c else ""
    where=caption("parent")
    target=caption("target")
    name=c.get("name") or target
    if op=="connect":
        detail=caption("left")+" — "+caption("right")
        if c.get("definition"):
            detail+=" · "+caption("definition")
    elif op in ("bound","constraint"):
        detail=" ".join((caption("left"),c["opSymbol"],value or caption("right")))
    elif op=="set" and literals and i in literals and literals[i]["target"]==c["target"] and literals[i]["after"]==c["value"]:
        detail=literal_pair(literals[i])
    elif op in ("rename","move","set"):
        detail=target+" → "+(value if op=="set" else where if op=="move" else name)
    elif op=="port":
        detail=where+" · "+("共轭" if c.get("conjugated") else "")+caption("definition")
    elif op=="delete":
        detail="删除此对象及其所属内容"
    else:
        detail=" · ".join(x for x in (where,value,caption("definition"),caption("payload")) if x)
    if c.get("as"):
        aliases["@"+c["as"]]=" / ".join(x for x in (where.split(" / ")[-1],name) if x)
    return node(str(i),name,detail,tag=OPS.get(op,op),tone="warning" if op=="delete" else "")


def merge_rows(d, result):
    """Translate a checked replay into the same typed rows as an ordinary edit."""
    aliases={}
    literals={e["index"]:e for e in result["parameterChanges"]}
    rows=[]
    for i,(command,effect) in enumerate(zip(result["operations"],result["effects"],strict=True)):
        require(command["op"]==effect["op"],"release.stale","operation mismatch")
        rows.append(verb_row(d.book,command,i,aliases,literals))
        if effect["new"] and effect["after"]:
            aliases[effect["new"]]=short(d.book,effect["after"])
    return rows


def connection_row(book,delta):
    def label(text):
        return EXAMPLE_NAMES.get(text,text) if book.example else text
    ends=[dict(end,ownerName=" / ".join(label(x) for x in end["parent"].split("::")[1:]) or label(end["parent"]),portName=label(end["name"]))
          for end in delta["ends"]]
    return dict(delta,caption=label(delta["name"]),ends=ends)


def undo_rows(book,result,offset):
    for i,delta in enumerate(result.get("connectionChanges",[]),offset):
        line=connection_row(book,delta)
        removing=line["side"]=="remove"
        yield node(str(i),line["caption"]," — ".join(p["ownerName"]+" / "+p["portName"] for p in line["ends"]),
                   tag="移除连接" if removing else "恢复连接",tone="warning" if removing else "")


    start=offset+len(result.get("connectionChanges",[]))
    for i,change in enumerate(result.get("parameterChanges",[]),start):
        yield node(str(i),book.path(change["target"],2),literal_pair(change),tag="恢复参数")


def projection(d,review,start,end,undo):
    """The canvas and change list share the same page bounds and compiler identities."""
    state=review["result"]
    changes=state.get("connectionChanges",[])
    by_key={(c["id"],c["side"]):c for c in changes}
    paths={}
    for i in range(start,end):
        if undo:
            j=i-len(state["files"])
            change=changes[j] if 0<=j<len(changes) else None
        else:
            effect=state["effects"][i]
            change=by_key.get((effect.get("new"),"add")) if effect["op"]=="connect" else (
                by_key.get((effect.get("old"),"remove")) if effect["op"]=="delete" else None)
        if change:
            paths[str(i)]=connection_row(d.book,change)
    checks=state["checks"]
    return dict(connections=paths,undo=undo,eligible=bool(d.pending),
                reproducedFormalFields=state.get("evidence",{}).get("reproducedFormalFields",0),
                direct=state["impact"]["direct"],dependent=state["impact"]["dependent"],
                offset=start,shown=end-start,total=len(review["editRows"]),
                unshown=len(review["editRows"])-len(review["presented"]),
                checks={key:checks.get(key,0) for key in ("satisfied","violated","undecided","not_applicable")})


def message(r,n):
    msg=f"拟修改 {n} 项，间接影响 {r['impact']['dependent']} 项。"
    checks=r["checks"]
    if checks["violated"]:
        msg+=f"违反 {checks['violated']} 项约束，不能保存。"
    elif not r["eligible"]:
        msg+="这会改变已确认的通路，不能保存。" if r.get("routeChanges") else "涉及受保护的依据或变更范围过大，不能保存。"
    elif checks["rules"]:
        msg+=f"满足 {checks['satisfied']} 项约束。"
    if checks["undecided"]:
        msg+=f"{checks['undecided']} 项仍无法判定。"
    if checks.get("not_applicable"):
        msg+=f"{checks['not_applicable']} 项不适用。"
    return msg


def size(d):
    return min(5,d.limit)


def display(d,offset=0,prefix=""):
    r=d.review
    rows=r["editRows"]
    if offset<0 or offset>=len(rows):
        return d.say("这侧没有更多修改。")
    r.update(focus="edits",pos=offset)
    visible=min(len(rows),offset+size(d))
    r["presented"].update(range(offset,visible))
    remaining=len(rows)-len(r["presented"])
    undo=r["job"]["kind"]=="undo_edit"
    merge=r["job"]["kind"]=="merge"
    msg=message(r["result"],len(r["result"]["files"]) if undo else len(rows))
    if basis:=r["job"].get("relationBasis"):
        from .readings import location
        doc=basis[0]["doc"]
        positions=[location(next(iter(d.w.source_rows(d.state["sources"][doc],b["index"])))["locator"]).strip()
                   for b in basis]
        msg+="待核逻辑关系依据为 "+d.source_name(doc)+" "+"、".join(positions)+"。未核实实装和接线。"
    if merge:
        result=r["result"]
        if d.pending:
            msg=f"合并后有 {len(rows)} 项修改，联合核验已通过。只会更新当前草稿。"
        elif "variant.conditions" in result["blocked"]:
            msg="合并后仍有条件未确定或不适用，不能合并。可问“查看核验结果”。"
        else:
            msg="两份方案联合核验未通过。"+msg
    if undo:
        msg=msg.replace(f"拟修改 {len(r['result']['files'])} 项",f"拟将 {len(r['result']['files'])} 份文件恢复到上次修改前",1)
    if d.pending:
        if remaining:
            msg+=f"还有 {remaining} 项未展示，可以继续看。整批还没写入。"
        else:
            msg+="还没写入。是否确认合并？" if merge else "还没写入。要按这份提议执行吗？"
    d.view=cards(r["title"],rows,offset=offset,limit=size(d))
    d.view["changeReview"]=projection(d,r,offset,visible,undo)
    d.steps=[]
    d.study=d.paging=None
    d.proofs=[]
    d.task="E4" if undo else "E3" if any(c["op"] in ("bound","constraint","set","quantity") for c in d.candidates) else (
        "E2" if any(c["op"] in ("port_def","port","interface_def","connect") for c in d.candidates) else "E1")
    if merge:
        d.task="I4"
        d.view["changeReview"]["merge"]=dict(name=r["peerName"],revision=r["result"]["revision"])
        d.view["note"]="只合入当前草稿。原方案保存点和传入方案均保留。"
    from .workers import team_context
    group=team_context(d)
    if group and d.candidates and d.candidates==group.get("commands"):
        d.task="J2"
        retained=sum(bool(x.get("retained")) for x in group["team"])
        scope="本地分工" if group.get("coordination",{}).get("method")=="local" else "模型分工"
        summary=f"{scope} · {len(group['team'])} 项独立核对"
        if retained:
            summary+=f"，其中 {retained} 项沿用原检查"
        d.view["changeReview"]["team"]=dict(method=scope,summary=summary,retained=retained)
        d.view["note"]=summary+"。整批已重新校验。"
        if not prefix:
            prefix=scope+"，联合复验。"
    return d.say(prefix+msg)


def unshown(d):
    if not d.pending or not d.review or "editRows" not in d.review:
        return
    missing=sorted(set(range(len(d.review["editRows"])))-d.review["presented"])
    if missing:
        return display(d,missing[0],"刚才还有未展示的变更，这次没有执行。")


def narrow(d,text):
    from .turns import number
    from . import mutations
    commands=d.candidates
    d.discard()
    d.review=None
    d.candidates=[]
    pieces=re.split(r"\s*(?:、|和|及|与|还有|以及|[，,])\s*",text)
    take=set()
    for part in pieces:
        if m:=re.fullmatch(r"第\s*([零一二三四五六七八九十两\d]+)\s*(?:项|个|条)(?:修改|变更)?",part):
            match={number(m[1])-1}
        elif m:=re.fullmatch(r"前\s*([零一二三四五六七八九十两\d]+)\s*(?:项|个|条)",part):
            n=number(m[1])
            if not 0<n<=len(commands):
                return d.say("没有那么多变更。旧提议已取消，请重新说明。")
            take.update(range(n))
            continue
        else:
            match={i for i,c in enumerate(commands) if part and part in {c.get("name"),
                   d.book.name(c["target"]) if c.get("target") in d.book.items else None}}
        if len(match)!=1 or not 0<=min(match)<len(commands):
            return d.say("无法唯一确定要保留的修改。旧提议已取消，请告诉我确切的对象和改法。")
        take.update(match)
    selected=[c for i,c in enumerate(commands) if i in take]
    aliases={"@"+c["as"] for c in selected if c.get("as")}
    required={c[k] for c in selected for k in ("target","parent","definition","left","right","payload")
              if c.get(k,"").startswith("@")}
    if not required<=aliases:
        return d.say("所选变更依赖未保留的部件或类型。已取消原提议，没有追加其他变更。请把所需定义一起说明。")
    return mutations.propose(d,dict(kind="edit",commands=selected))


def list_items(d,context,title,rows,msg,mode,offset=0):
    if offset<0 or (offset and offset>=len(rows)):
        return d.say("这一侧没有更多结果。")
    context.update(focus=mode,pos=offset,display=(title,rows,msg,mode))
    d.view=cards(title,rows,offset=offset,limit=d.limit)
    return d.say(msg)


def effects(d,r):
    result=r["result"]
    paths=refresh.impact(d.state,{x["old"] for x in result["effects"] if x.get("old") in d.state["items"]})
    rows=[]
    for uid,via in paths.items():
        rows.append(node(uid,d.book.path(uid,2),
                         "受 "+d.book.path(via,2)+" 影响" if via else "本次直接修改",
                         tag="间接" if via else "直接"))
    return list_items(d,r,"依赖关系",rows,f"按当前声明追踪到 {len(rows)} 项。新声明另列在提议中。","effects")


def rule_name(d,rule):
    raw=rule["name"]
    return EXAMPLE_NAMES.get(raw,raw) if d.book.example else raw


def rules(d,r):
    ordered=sorted(r["result"]["checks"]["rules"],key=lambda row:(
        {"violated":0,"undecided":1,"not_applicable":2}.get(row["status"],3),row["file"],row["line"]))
    r["ordered"]=ordered
    prefix="提议" if "editRows" in r else "当前模型"
    rows=[]
    totals=Counter()
    for i,rule in enumerate(ordered):
        name=rule_name(d,rule)
        status=rule["status"]
        totals[status]+=1
        place=f"{rule['file']} · 第 {rule['line']} 行"
        rows.append(node(str(i),name,place,tag=VERDICT.get(status,"未知"),tone=status))
    msg="、".join(str(totals[k])+" 项"+v for k,v in VERDICT.items() if totals[k])
    return list_items(d,r,prefix+"的规则核验",rows,(msg+"。可以追问具体原因。" if msg else "没有可求值的原生规则，不能据此判断设计可行。"),"rules")


def detail(d,r,pos):
    ordered=r["ordered"]
    if not 0<=pos<len(ordered):
        return d.say("本组没有这条核验结果。")
    rule=ordered[pos]
    pin=next((p for p in r["result"]["ruleInputs"] if p["rule"]==list(rule_trace.key(rule))),None)
    inputs=pin.get("inputs",[]) if pin else []
    data=[]
    d.proofs=[]
    for attr in inputs:
        value=analysis.unit(attr["value"]) if attr.get("value") else "未能独立求值"
        if attr["id"] in d.book.items:
            d.proofs+=d.book.proofs[attr["id"]]
        data.append(node(attr["id"],short(d.book,attr["path"]),value,kind="attribute"))
    label=VERDICT.get(rule["status"],"未知")
    text=rule_name(d,rule)+f" · {label}。核验位置在 {rule['file']} 第 {rule['line']} 行。"
    if rule["status"]=="not_applicable":
        text+="前提不成立，未用于证明该工况。"
    elif rule["status"]=="undecided":
        text+="现有依据不足，不能判为满足。"
    elif not data:
        text+="没有唯一的参数明细。"
    if "editRows" in r:
        text+="这是提议的计算结果，未写入。"
    d.proof_index=0
    r["selected"]=pos
    return list_items(d,r,"规则引用的参数",data,text,"detail")


def current(d):
    if not d.book.parts or "native" not in d.state:
        return d.say("当前模型没有可自动核验的整机规则。")
    if refresh.pending(d.state):
        return d.say("有旧依据待复核。请先核对换版影响，暂不作工程结论。")
    for doc,binding in d.state["bindings"].items():
        if d.lib and binding.get("snapshot") and binding.get("links"):
            refresh.read(d.lib,d.key,d.state,doc)
    verification=native.check_state(d.state)["verification"]
    if d.book.scope_file:
        verification=dict(verification,rules=[rule for rule in verification["rules"] if rule["file"]==d.book.scope_file])
    proof=rule_trace.inputs(d.state,d.rev,verification)
    d.remember()
    d.steps,d.proofs=[],[]
    d.task="F4"
    d.review=dict(result=dict(checks=verification,ruleInputs=proof),job=dict(kind="query_rules"))
    return rules(d,d.review)


def turn(d,q):
    from .turns import NEXT,PREV,ORDINAL,SIMPLE,number
    from ..intent import EDIT_WORDS
    has=lambda p:re.search(p,q,re.I)
    r=d.review
    if d.candidates and (m:=re.fullmatch(NARROW,q)):
        return narrow(d,m[1])
    if has(DENY) or has(EDIT_WORDS) or d.pcb:
        return
    if not d.pending and not (r and "editRows" in r) and has(CURRENT) and not has(
            "接口|路径|启动|稳态|堵转|流程|状态机|受影响|手册|补读|版本|方案|数据流"):
        return current(d)
    if not r or r["job"].get("kind") not in ("edit","undo_edit","query_rules","merge"):
        return
    editing="editRows" in r
    mode=r["focus"]
    if has(SIMPLE+"|"+NEXT+"|"+PREV):
        if has(SIMPLE):
            d.simple=True
            pos=0
        else:
            pos=r["pos"]+(1 if has(NEXT) else -1)*(size(d) if mode=="edits" else d.limit)
        if mode=="edits":
            return display(d,pos)
        return list_items(d,r,*r["display"],offset=pos)
    if editing and has(CHANGES+"|回到修改|返回修改"):
        return display(d)
    if editing and has(EFFECTS):
        return effects(d,r)
    if mode=="detail" and has("返回|上一层|返回规则|回到规则"):
        return rules(d,r)
    if mode=="detail" and has("原文|查证据|原行|资料依据"):
        return analysis.reference(d)
    if has(RULES+"|"+DETAIL) or mode=="rules" and has(ORDINAL):
        if mode!="rules":
            answer=rules(d,r)
            if not r["ordered"] or not has(DETAIL+"|"+ORDINAL):
                return answer
        if not r["ordered"]:
            return d.say("没有可求值的规则，当前无法判定。")
        if m:=has(ORDINAL):
            idx=number(m[1])-1
            if not 0<=idx<d.limit:
                return d.say("当前组里没有这一条。")
            return detail(d,r,r["pos"]+idx)
        matches=[i for i,row in enumerate(r["ordered"]) if row["name"] and (row["name"] in q or rule_name(d,row) in q)]
        if len(matches)==1:
            return detail(d,r,matches[0])
        if has(DETAIL):
            return detail(d,r,r["pos"])
        return rules(d,r)
    if not d.pending:
        d.review=None
        d.candidates=[]
