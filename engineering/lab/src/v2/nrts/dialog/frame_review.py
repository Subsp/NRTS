"""Show a single declared flow and a separate user-supplied throughput scenario."""
import re

from .. import capacity,frame_input
from ..kernel import require
from . import analysis
from .scenes import cards,node


def previous(d):
    if not d.previous or d.previous["base"]!=d.rev:
        return
    work=d.previous["reply"].get("work",{})
    if work.get("plan",{}).get("intent")!="capacity":
        return
    if d.view.get("frameReview") or d.view.get("frameQuestion") or (
            d.task=="J1" and d.view.get("title")=="本次实际调用"):
        return work


def route(d,q):
    from .workers import submit
    if d.pending or d.pcb or d.scan or re.search("请模型|使用模型|让模型|工况表|手册|规格书|取消|禁止|不要|先别|不想",q):
        return
    prior=previous(d)
    if prior and d.view.get("frameReview"):
        if re.fullmatch(r"(?:请|帮我|查|看|看看|查看|展开|核对|给我|说说)*(?:这条|本条|当前|该|这段)?"
                        r"(?:数据流|流|传输|流向|图中箭头|箭头|有向流)的?(?:依据|出处|原文|原行|来源|引用|证据)(?:呢|是什么|在哪|在哪里)?",q):
            verify(d,d.view)
            d.remember()
            return analysis.reference(d,step=0)
        if re.fullmatch(r"(?:请|帮我|查|看|看看|查看|展开|核对|给我|说说)*(?:这次|本次|当前|这些|该|本)?"
                        r"(?:输入|假设|数字|数值|工况|帧率|位深|净带宽|带宽|分辨率|路数|共享条件)的?(?:依据|出处|原文|来源|证据)(?:呢|是什么|在哪|在哪里)?",q):
            verify(d,d.view)
            if d.view["frameReview"].get("sharedStreams"):
                return d.say("路数、每路图像规格和共享净带宽来自本次对话。模型只用于核对所选的流，未确认实物并发能力。")
            return d.say("试算的图像规格和可用净带宽来自本次对话。可问“这条流的依据”核对模型声明。")
    start=re.search("瓶颈|吞吐|帧率|码率|净带宽|采集链|"+frame_input.MAXIMUM,q)
    if not start and (not prior or not (re.search(frame_input.FOLLOW+"|"+frame_input.WHY,q,re.I)
                                         or frame_input.reply_to_choice(q,prior))):
        return
    if re.search("建立|新增|规则|约束|删除|添加|撤销|确认|修改工程|写入|改名|新建|固化|替换资料|方案|版本",q):
        return
    uid=d.previous["target"]["id"] if prior else d.focus
    if re.search("采集链|整个系统|整机",q) and not d.book.find(q,("part","port")):
        uid=d.book.home or uid
    if prior:
        _stop(d)
        d.view=cards("重核传输条件",[],note="正在核对当前原件和输入。")
    return submit(d,q,uid,reset=not bool(prior))


def _stop(d):
    d.steps=d.proofs=d.pair=[]
    d.paging=d.last_route=d.study=None
    d.original=""
    d.history=[r for r in d.history if not r["view"].get("frameReview")]


def invalid(d,work,text):
    _stop(d)
    d.task="J1"
    rows=[]
    for i,name in enumerate(work.get("options",())):
        owner,_,leaf=name.rpartition("::")
        rows.append(node(str(i),f"第 {i+1} 条 · {leaf}",owner[-76:] or "等待选择有向流"))
    needs_flow=bool(rows or "options" in work or work.get("blocked") in ("assistant.frame_scope","assistant.ambiguous"))
    d.view=cards("请确认数据流" if needs_flow else "传输条件待补充",rows,note="没有沿用上次的判断。")
    if rows:
        start,count=work.get("offset",0),work["count"]
        last=start+len(rows)
        d.view["note"]=f"显示第 {start+1}–{last} 条，共 {count} 条。按当前组选择。"
        if count>4:
            nav=(["上一组"] if start else [])+(["下一组"] if last<count else [])
            d.view["choices"]=[dict(title=n,say=n) for n in nav]
            text=f"共 {count} 条数据流，显示第 {start+1}–{last} 条。请说本组第几条，也可说“{nav[-1]}”。"
        else:
            d.view["choices"]=[dict(title=f"第 {i+1} 条",say=f"第{i+1}条") for i in range(len(rows))]
            text=f"有 {count} 条数据流。请说要看第几条，也可以告诉我流名称。"
    d.view["omitted"]=max(0,work.get("count",0)-len(rows))
    d.view["frameQuestion"]=True
    return d.say(text)


def _structure(path):
    if not path["hops"]:
        return "未找到明确结构通路"
    if path["ambiguous"]:
        return "结构路径待区分"
    return f"模型中 {path['hops']} 段结构通路"


def _quantity(value):
    return f"{value:.10g}"


def _rounded_together(calc,digits):
    return (bool(calc.get("margin")) and
            format(calc["available"],f".{digits}g")==format(calc["required"],f".{digits}g"))


def answer(calc,question):
    values=calc["scenario"]
    n=calc.get("sharedStreams")
    if question=="streams":
        if "maxWholeStreams" in calc:
            k=calc["maxWholeStreams"]
            b=calc["streamBoundary"]
            if not k:
                return (f"这个帧率下一路也传不完。单路需 {b['nextBps']}，可用 {b['usableBps']} 比特每秒。"
                        "仅算未压缩净载荷。")
            return (f"同工况同时共用这份净带宽，最多 {k} 路。"
                    f"{k} 路需 {b['atBps']}，{k+1} 路需 {b['nextBps']}，可用 {b['usableBps']} 比特每秒。仅算未压缩净载荷。")
        return "还缺"+"、".join(calc["missing"])+"，暂不能核对并发路数上限。"
    if question=="ceiling" and "maxWholeFps" in calc:
        maximum=calc["maxWholeFps"]
        bounds=calc["boundary"]
        unit=f"{n} 路同时发送，每路" if n else "按净载荷"
        return (f"{unit}每秒最多 {maximum} 整帧。{maximum} 帧共需 {_quantity(bounds['at']/1e9)}，"
                f"{maximum+1} 帧需 {_quantity(bounds['next']/1e9)}，可用 {_quantity(calc['available'])} 吉比特每秒。")
    if question=="margin" and "margin" in calc:
        m=calc["margin"]
        if m==0:
            return "净载荷刚好占满可用净带宽，没有余量。"
        return ("净带宽还差 " if m<0 else "净带宽还有 ")+_quantity(abs(m))+" 吉比特每秒。"
    if question=="formula" and "frameBits" in calc:
        msg=f"{values['width']} × {values['height']} × {values['bits']} = {calc['frameBits']} 比特每帧。"
        if "required" in calc:
            if n:
                msg+=f"每路每秒 {values['fps']} 帧，单路 {calc['eachRequired']}，{n} 路共 {_quantity(calc['required'])} 吉比特每秒。"
            else:
                msg+=f"乘每秒 {values['fps']} 帧，得到 {_quantity(calc['required'])} 吉比特每秒。"
        return msg+"输入取自本次对话。"
    if calc["missing"]:
        msg="还缺"+"、".join(calc["missing"])+"。"
        if "required" in calc:
            msg+=f"净载荷需 {_quantity(calc['required'])} 吉比特每秒，尚不能判断是否够用。"
        elif "maxWholeFps" in calc:
            msg+=(f"{n} 路同时传，每路" if n else "可用净带宽")+f"最多容纳每秒 {calc['maxWholeFps']} 整帧，尚未给出目标帧率。"
        else:
            msg+="请补充缺少的输入。" if values else "请告诉我图像规格和可用净带宽。"
        return msg
    if _rounded_together(calc,7):
        gap=calc["exact"]["differenceBps"]+" 比特每秒"
        return ("带宽不足。净载荷还差 " if calc["margin"]<0 else "在净带宽内。净载荷仅余 ")+gap+"。未计协议开销和缓存。"
    if not calc["margin"]:
        return (f"{n} 路合计" if n else "")+"净载荷刚好占满可用净带宽，未留余量。未计协议开销和缓存。"
    scenario=f"{n} 路同工况同时发送" if n else "按给定单路未压缩工况"
    return (f"{scenario}，净载荷需 {calc['required']:.7g} 吉比特每秒，可用 {calc['available']:.7g}。"+
            ("带宽不足。" if calc["status"]=="violated" else "在净带宽内。")+"未计协议开销和缓存。")


def verify(d,view):
    """Revalidate a saved projection against the same answered inquiry and raw source files."""
    task=d.previous or {}
    work=task.get("reply",{}).get("work",{})
    path=work.get("frameReview",{}).get("path",{})
    r=view["frameReview"]
    require(task.get("base")==d.rev and len(view["links"])==1 and path.get("id")==view["links"][0]["id"]
            and r["operands"]==work.get("scenario"),"source.stale","replaced frame study")
    _verify_link(d,path)


def _verify_link(d,path):
    a,b=path["pair"]
    now=capacity.link(d.w,d.state,d.rev,a,[a,b],flow_id=path["id"],lib=d.lib,key=d.key)
    require(now==path,"source.stale","flow proof changed")


def render(d,work,text):
    _stop(d)
    if not work.get("frameReview"):
        return invalid(d,work,text)
    review=work["frameReview"]
    path=review["path"]
    a,b=path["pair"]
    # Reproduce the flow and its structural path after background completion.
    # Evidence may have changed without changing the workspace revision.
    _verify_link(d,path)
    analysis.trace(d,a,b,"flow",choice=path["choice"],only_flow=path["id"])
    # A named one-hop study is not a page of the general route list.
    d.paging=d.last_route=None
    require(len(d.steps)==1 and d.steps[0]["id"]==path["id"],"source.stale","flow projection")
    d.task="J1"
    calc=work["calculation"]
    status=calc.get("status","undecided")
    label={"satisfied":"净载荷未超限","violated":"净带宽不足","undecided":"工况未齐"}[status]
    flags=review["model"]
    structural=_structure(path)
    issues=[]
    if calc.get("margin")==0:
        issues.append("无余量")
        label="净带宽用尽"
    if not path["hops"] or path["ambiguous"]:
        issues.append(structural)
    if flags["violated"] or flags["undecided"]:
        issues.append(f"全模型另有 {flags['violated']} 项违反、{flags['undecided']} 项未定")
    # The declaration and its direction do not change when the user tries another
    # input. Only the separate scenario reports a capacity failure or lack of margin.
    link=d.view["links"][0]
    link["inquiry"]="这条流的依据"
    if not path["hops"] or path["ambiguous"]:
        link["tone"]="undecided"
    hue="violated" if status=="violated" else "" if status=="satisfied" and not issues else "undecided"
    fields=calc["scenario"]
    shape=(fields.get("width","?")+" × "+fields.get("height","?")+" · "+fields.get("bits","?")+" 位 · "+
           fields.get("fps","?")+" 帧/秒")
    cargo=path["payload"]
    payload=d.book.name(cargo[0]) if len(cargo)==1 else "传输内容待核"
    caption=" · ".join(issues) or payload+" · 未核验实物"
    shown=calc["exact"] if _rounded_together(calc,10) else {k:_quantity(calc[k]) for k in ("required","available") if k in calc}
    d.view.update(frameReview=dict(mode=review["query"],label=label,status=status,frame=shape,
                  flowId=link["id"],tone=hue,sharedStreams=calc.get("sharedStreams"),
                  streamCeiling=calc.get("maxWholeStreams"),
                  flow=d.book.name(path["id"]),payload=payload,operands=fields,warning=" · ".join(issues),
                  required=shown.get("required"),available=shown.get("available"),
                  margin=_quantity(calc["margin"]) if "margin" in calc else None,
                  ceiling=calc.get("maxWholeFps"),frameBits=calc.get("frameBits"),
                  missing=calc["missing"],structure=structural),note=caption)
    options=[]
    if "required" in calc:
        options.append("这个数怎么算的")
    if "maxWholeFps" in calc:
        options.append("每秒最多多少帧")
    if "margin" in calc:
        options.append("带宽余量是多少")
    options.append("看看怎么查的")
    d.view["choices"]=[dict(title=say,say=say) for say in options[:3]]
    scope=d.book.name(d.book.principal(a))+"到"+d.book.name(d.book.principal(b))+"。"
    message=answer(calc,review["query"])
    reminders=[s for s in issues if s!="无余量" or review["query"] not in ("evaluate","margin")]
    prefix="。".join(reminders)+"。" if reminders else scope if review["query"]=="evaluate" else ""
    return d.say(prefix+message)
