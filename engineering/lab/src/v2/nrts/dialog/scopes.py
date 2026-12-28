"""Dialogue about one declared system, revision, configuration, condition and basis."""
import re

from .. import assembly, intent, scope_choice
from ..kernel import require
from . import workers
from .scenes import cards, node


ASK = r"建模范围|适用范围|有哪些(?:构型|工况|设计版本|整机|设备清单)|哪几(?:种|个|组)(?:构型|工况|版本|整机)|可建模的|资料分组|已建(?:立)?的?(?:范围|整机|构型)"
OPEN = r"^(?:请|帮我|我想|只|先)*(?:打开|看看|看|转到|切到|切换到|换到|回到|显示|查看|进入)"
VIEW = r"(?:选|仅|只|先)?(?:查看|看看|看|列出|显示|核对|筛选|有哪些|还有)"
RESET = r"全部范围|所有范围|取消筛选|重新选|从头选|查看全部|看全部|别的构型|其他构型|还有哪些|所有构型"
MORE = r"详情|详细|完整信息|什么区别|有什么不同|具体情况|看清楚"
CHOOSE = r"改成|换到|改用|换成|切到|切换到|转到"


def known(d):
    """Reading grouped rows requires exactly the same workspace as a build."""
    return d.lib and d.w.roots is None and not d.w.frozen and any(
        b.get("schedules") for b in d.state["bindings"].values())


def badge(scope):
    return " · ".join(scope[k] or "未注明" for k in ("revision","configuration","condition","basis"))


def describe(row):
    s=row["scope"]
    return node(row["key"],s["system"]+" · "+s["revision"],
                " · ".join(s[k] or "未注明" for k in ("configuration","condition","basis")),
                tag="已有草稿" if row["generated"] else f'{row["equipment"]} 设备行' if row["equipment"] else "缺设备清单",
                tone="warning" if not row["equipment"] or row["invalid"] else "")


def generated(d):
    return [dict(key=k,scope=r["scope"],title=assembly.title(r["scope"]),
                 generated=True,equipment=1,invalid=r.get("unresolved",0))
            for k,r in sorted(d.state.get("assemblies",{}).items(),key=lambda p:assembly.title(p[1]["scope"]))]


def focus(d,group):
    revision=d.rev
    record=d.state.get("assemblies",{}).get(group)
    require(record,"edit.conflict","scope expired")
    d.active_group=group
    # Reset the entire conversational cursor. A path, quote or job from a different
    # configuration must not be reused by a pronoun or a pagination request.
    d.refresh()
    require(d.rev==revision,"edit.conflict",revision)
    require(d.book.home,"schedule.empty","system root not found")
    d.overview()
    d.task="B1"
    return record


def show(d,message="",offset=0):
    menu=d.scope_menu
    rows=scope_choice.subset(menu["rows"],menu["fields"])
    if not 0<=offset<len(rows):
        return d.say("这一侧没有其他分组。")
    menu.update(offset=offset,shown=rows[offset:offset+d.limit])
    d.paging=None
    d.steps,d.study,d.proofs=[],None,[]
    d.task="B1" if menu["purpose"]=="open" else "A3"
    title="已建立的整机" if menu["purpose"]=="open" else "资料中的适用范围"
    extra=menu.get("unknown",0)
    note=f"另有 {extra} 行缺少必要的范围信息，未归组" if extra else "不同工况或依据各自保留"
    d.view=cards(title,[describe(r) for r in rows],note=note,offset=offset,limit=d.limit)
    return d.say(message or f"共 {len(rows)} 组。可直接说版本、构型或工况。")


def start(d,rows,purpose,*,fixed=None,reason="",unknown=0):
    if not rows:
        return d.say("还没有可核对的整机范围。")
    d.scope_menu=dict(rows=rows,purpose=purpose,fields=fixed or {},unknown=unknown)
    d.pcb=d.material=d.table_request=d.design_request=d.gaps=d.sources=None
    return show(d,reason)


def resume(d,selection):
    result=assembly.choices(d.w,d.rev)
    fixed=selection["fields"]
    rows=scope_choice.subset(result["choices"],fixed)
    require(rows,"edit.conflict","scope changed")
    return start(d,result["choices"],"build",fixed=fixed,unknown=result["unknown"],
                 reason=selection["reason"] or f"仍有 {len(rows)} 组。请说还要限定哪种构型、工况或依据。")


def decide(d,row,purpose):
    d.scope_menu=None
    if purpose=="open":
        record=focus(d,row["key"])
        return d.say("正在查看"+row["title"]+f"。有 {len(record['relations'])} 条关系，{record['unresolved']} 行待核。")
    if not d.config.get("draft"):
        return d.say("当前工程只允许调查，未提交建模任务。")
    d.task="A4"
    return workers.submit(d,scope_choice.command(row),d.book.default)


def details(d,row):
    scope=row["scope"]
    values=[node(k,scope_choice.NAMES[k],v or "未注明") for k,v in scope.items()]
    if "connection" in row:
        values.append(node("count","原始记录",f'{row["equipment"]} 行设备、{row["connection"]} 行接线、{row["parameter"]} 行参数'))
    d.scope_menu.update(single=row,info=values,pos=0)
    return info(d,0)


def info(d,offset):
    values=d.scope_menu["info"]
    if not 0<=offset<len(values):
        return d.say("该组的字段已到头。")
    d.scope_menu["pos"]=offset
    d.view=cards("这一组的详细范围",values,offset=offset,limit=d.limit)
    return d.say("仅核对范围，没有修改。可以让我返回列表、查看已有整机或按这组建模。")


def inspect_scoped(d,q):
    """Resolve the whole scope prefix before routing a device question."""
    if d.pcb or not d.state.get("assemblies") or not re.search("型号|参数|适用条件|额定值|什么器件|设备信息",q):
        return
    if re.search(intent.EDIT_WORDS+"|物料|补读|换版|手册|状态机|修改|接到|建立|建模|采纳|确认|删除|保存|连接|取消|原件|依据|证据",q):
        return
    text=re.sub(r"^(?:(?:请|帮我|我想|看看|查一下|查看|查询|查查|查|核对|看|在)\s*)+","",q)
    rows=generated(d)
    m=re.fullmatch(r"(.{1,160}?)(?:下的|中的|时的|的|[，,])\s*(.+)",text)
    if not m or not re.search("型号|参数|适用条件|额定值|什么器件|设备信息",m[2]):
        return
    prefix=m[1].strip()
    if not re.search(r"[a-zA-Z]+\d|版本|构型|工况|实测|设计",prefix):
        return
    fixed,matches,error=scope_choice.resolve(rows,prefix)
    is_device=any(a==0 and b==len(prefix) for a,b,_ in d.book.find(prefix,("port","part","attribute")))
    if is_device and (error or not fixed):
        return
    if is_device:
        return d.say("这个名字也可能指当前的部件。请先说明要查看的整机版本，再问对象。")
    if error or not fixed or len(matches)!=1:
        return start(d,rows,"open",fixed=fixed,reason=error or "请先明确要查询哪组已建整机。")
    focus(d,matches[0]["key"])
    from .turns import respond
    return respond(d,m[2])


def turn(d,q):
    from .turns import BUILD, NEXT, ORDINAL, PREV, SIMPLE, number
    has=lambda p: re.search(p,q,re.I)
    menu=d.scope_menu
    if not menu and not known(d):
        return
    if response:=inspect_scoped(d,q):
        return response
    if has(ASK) and not has(r"型号|额定|手册|参数|原文|证据|出处|设为|设置|状态机|补读|修改"):
        if has("已建|已有的整机"):
            return start(d,generated(d),"open")
        result=assembly.choices(d.w,d.rev)
        return start(d,result["choices"],"browse",unknown=result["unknown"])
    if not menu:
        if d.pcb and not has("整机"):
            return
        if not has(OPEN) or has(BUILD+"|状态机|流程|版本历史|方案|修订|差异|引用|接线|手册|物料|版图|资料|设计文件"):
            return
        rows=generated(d)
        fields,error=scope_choice.fields(rows,q)
        version_switch=has(r"切到|切换到|转到|换到") and has(r"[A-Za-z]+\d") and not d.book.find(q)
        if not rows or (not fields and not version_switch and not (has("整机") and has(r"\d|版本|构型|工况"))):
            return
        if error:
            if not version_switch and not has("整机|版本|构型|工况"):
                return
            return start(d,rows,"open",reason=error)
        shown=scope_choice.subset(rows,fields)
        if len(shown)==1:
            return decide(d,shown[0],"open")
        return start(d,rows,"open",fixed=fields if shown else {},reason="" if shown else scope_choice.MISSING)
    # A topic switch ends this clarification. A later ordinal cannot silently reuse it.
    if has("资料目录|重新扫描|换版|状态机|恢复修订|保存版本|方案|物料|版图|网络|电流|路径|原文|端口|调查|补读|改名|新增|参数|手册|关联|追踪|怎么查的|查看总图"):
        d.scope_menu=None
        return
    if has(RESET):
        menu["fields"]={}
        menu.pop("single",None)
        return show(d)
    if has(SIMPLE):
        d.simple=True
        return info(d,0) if menu.get("single") else show(d)
    if has(NEXT+"|"+PREV):
        step=d.limit if has(NEXT) else -d.limit
        if menu.get("single"):
            return info(d,menu["pos"]+step)
        return show(d,offset=menu["offset"]+step)
    if has(r"返回|回到上层|上一层|回列表"):
        if menu.pop("single",None):
            return show(d,offset=menu["offset"])
        if menu["fields"]:
            menu["fields"]={}
            return show(d)
        d.scope_menu=None
        d.overview()
        return d.say("已回到工程概览。")
    build=(has(BUILD) or has("按.*建$|建立吧|建立草稿")) and not has(intent.DONT)
    if build:
        menu["purpose"]="build"
    ordinal=has(ORDINAL)
    single=menu.get("single")
    text=re.sub(MORE,"",q)
    if ordinal:
        text=re.sub(ORDINAL,"",text,count=1)
        idx=number(ordinal[1])-1
        if single or not 0<=idx<len(menu["shown"]) or re.search(ORDINAL,text):
            return d.say("请按当前可见的一组说明，或直接说具体的版本和构型。")
        single=menu["shown"][idx]
    prior=single["scope"] if single else menu["fields"]
    fixed,choices,error=scope_choice.resolve(menu["rows"],text,prior,replace=bool(has(CHOOSE)) and not single)
    if error:
        return d.say(error)
    if not single:
        menu["fields"]=fixed
    if len(choices)>1:
        return show(d,f"还剩 {len(choices)} 组，请再说明构型、工况或依据。")
    row=choices[0]
    if has(MORE) or (not build and single and has(VIEW) and menu["purpose"]!="open"):
        return details(d,row)
    if not build and has(OPEN) and row["generated"] and has("整机|已建|已经"):
        return decide(d,row,"open")
    if not build and (menu["purpose"]=="browse" or menu["purpose"]=="build" and has(VIEW)):
        if single:
            return details(d,row)
        return show(d,"只剩这一组。可以让我查看详情，或按这组建模。")
    if not row["equipment"]:
        return d.say("这组没有设备清单。待查记录已保留，不引用其他版本。")
    return decide(d,row,menu["purpose"])
