"""Show old and proposed endpoint paths on separate lines. Never imply cross-version wiring."""
import re

from .. import renewal
from . import analysis
from .scenes import cards,node,scene,edge

LABELS={"withdrawn":"拟撤下","rerouted":"端点路径变化","retyped":"关系类别变化",
        "introduced":"拟新增","same_paths":"路径同名"}
KINDS={"InterfaceUsage":"接口配接","FlowUsage":"有向流","ConnectionUsage":"连接"}
DOMAINS={"Electrical":"电气","Mechanical":"机械","Thermal":"热学","Optical":"光学","Energy":"能量",
         "Fluid":"流体","Data":"数据","Communication":"通信","Software":"软件"}
NAMES=r"连线|接线|连接|关系|拓扑|通路|边"
REQUEST=r"(?:"+NAMES+r").{0,8}(?:会变|有变|哪些变|如何变|变化|改动|差异|对比|有几|清单|明细|新增|改接|撤下|列表|取消|删除|丢失|路径改变)|(?:变动|会变|哪些|查看|显示|预览|看一下|列出|有多少|准备建|怎么接|怎么连|减少|新增|改接|撤下|删除|变更|保留|不变).{0,9}(?:"+NAMES+r")|哪些会改接|哪些要撤下|比较两版连线"
PICK=r"(?:第|本组第)\s*([一二两三四五六七八九十0-9]+)\s*(?:条|个|项|组|处)"
RISK=("withdrawn","rerouted","retyped")
SOURCE=r"资料|依据|出处|原行|原文|引用|证据"


def _verify(d):
    r=d.review
    return renewal.reopen(d.lib,d.key,d.w,d.state,d.rev,r["job"]["group"],r["result"]["topologyReview"])


def _filter(rows,q):
    if re.search(r"撤下|删除|少了|移除|不再|丢失|消失",q):
        return [r for r in rows if r["status"]=="withdrawn"],"拟撤下的连接"
    if re.search(r"改接|改线|端点.*变",q):
        return [r for r in rows if r["status"]=="rerouted"],"端点路径有变"
    if re.search(r"维度.{0,3}变|变.{0,3}维度",q):
        return [r for r in rows if r["old"] and r["new"] and r["old"]["domain"]!=r["new"]["domain"]],"维度有变"
    if re.search(r"(?:传输内容|载荷).{0,3}变",q):
        return [r for r in rows if r["old"] and r["new"] and r["old"]["payload"]!=r["new"]["payload"]],"传输内容有变"
    if re.search(r"类别变化|类型变化",q):
        return [r for r in rows if r["status"]=="retyped"],"关系类别有变"
    if re.search(r"新增|增加|新出现",q):
        return [r for r in rows if r["status"]=="introduced"],"拟新增的连接"
    if re.search(r"不变|保留|路径同名",q):
        return [r for r in rows if r["status"]=="same_paths"],"两端路径同名"
    if re.search("有变|会变|变化|改动|变更|差异|不同",q):
        return [r for r in rows if r["status"]!="same_paths"],"拓扑差异"
    return rows,"建模中的连接"


def _display(d,ctx,view,message,options):
    d.gaps=None
    d.steps=[]
    d.paging=None
    d.task="G4"
    if ctx["mode"]!="quote":
        d.proofs=[]
        d.original=""
    d.review["renewal"]=ctx
    report=d.review["result"]
    counts=report["topologyReview"]["counts"]
    view["renewal"]=dict(mode=ctx["mode"],scope=report["title"],eligible=bool(d.pending),counts=counts,
                         manual=report["retainedManual"],quarantine=report["quarantined"])
    view["choices"]=[dict(title=t,say=t) for t in options]
    d.view=view
    return d.say(message)


def _short(path):
    return " / ".join(path.split("::")[-2:])


def _list(d,items,title,pos=0):
    if pos<0 or pos and pos>=len(items):
        return d.say("这边没有更多连接。")
    shown=items[pos:pos+min(d.limit,4)]
    rows=[]
    for n,r in enumerate(shown):
        value=r["new"] or r["old"]
        role=KINDS.get(value["meta"],"关系")
        sep=" → " if value["meta"]=="FlowUsage" else " — "
        rows.append(node(str(n),r["code"]+" · "+role,sep.join(map(_short,value["ends"])),
                         tag=LABELS[r["status"]],tone="warning" if r["status"] in RISK else ""))
    note=f"第 {pos+1}–{pos+len(rows)} 条，共 {len(items)} 条" if items else "此筛选下没有连接"
    view=cards(title,rows,note=note)
    view["omitted"]=len(items)-len(rows)
    message=f"本组共 {len(items)} 条。"
    message+="可以说第几条或完整连接编号。" if items else "未沿用上一项。"
    message+="这里比较端点路径与关系类别，不据此认定设备或数值相同。"
    next_steps=[]
    if pos:
        next_steps.append("上一组")
    if pos+len(shown)<len(items):
        next_steps.append("下一组")
    next_steps.append("返回预览")
    ctx=dict(mode="cases",items=items,shown=shown,title=title,pos=pos)
    return _display(d,ctx,view,message,next_steps)


def _detail(d,ctx,r):
    changes=set()
    if r["old"] and r["new"]:
        changes={i for i,(a,b) in enumerate(zip(r["old"]["ends"],r["new"]["ends"])) if a!=b}
    nodes=[]
    edges=[]
    for tag,key in (("已建","old"),("提议","new")):
        pair=r[key]
        if not pair:
            continue
        for i,path in enumerate(pair["ends"]):
            names=path.split("::")
            label=" / ".join(names[2:-1])
            cell=node(key+str(i),names[-1],label,kind="port",tag=tag,
                      tone="warning" if key=="old" and r["status"] in RISK else "")
            cell.update(ownerPath=label,changed=i in changes,portName=names[-1])
            nodes.append(cell)
        role={"InterfaceUsage":"interface","FlowUsage":"flow"}.get(pair["meta"],"connection")
        name=KINDS.get(pair["meta"],"连接")
        if pair["series"]:
            name="串联配接" if role=="interface" else "串联段"
        link=edge(key+"0",key+"1",role,name,
                  tone="warning" if key=="old" and r["status"] in RISK else "")
        link.update(domain=(pair["domain"] or "unclassified").casefold(),
                    domainLabel=DOMAINS.get(pair["domain"],"未分类"),
                    payload=pair["payload"].split("::")[-1].removeprefix("载荷 "))
        edges.append(link)
    view=scene(r["code"]+" · "+LABELS[r["status"]],nodes,edges,
               note="已建用实线，提议用虚线。仅有向流标方向。")
    view["versions"]=[dict(label=name,first=k+"0",second=k+"1") for k,name in
                      (("old","已建"),("new","提议")) if r[k]]
    options=["返回连接列表"]
    if r["proofs"]:
        options.insert(0,"新版依据")
    message={"withdrawn":"这条关系不在新提议里。旧图只作对照，不能据此断言实物断开。",
             "introduced":"这条连接只在提议里出现。可回查新版依据。",
             "rerouted":"同一连接编码的端点路径发生变化。请分开核对原有两端和拟用两端。",
             "retyped":"两端路径同名，关系类别有变。请核对维度、连接类型及传输内容。",
             "same_paths":"两端路径和关系类别相同。器件身份、参数与实物状态仍需单独核对。"}[r["status"]]
    return _display(d,dict(ctx,mode="pair",item=r),view,message,options)


def _cite(d,ctx,index=0,offset=0):
    item=ctx["item"]
    refs=item["proofs"]
    if not refs:
        return d.say("拟撤下的连接没有可用的新版引用，不能把旧记录当作新证据。")
    if not 0<=index<len(refs):
        return d.say("这里没有其他引用。")
    d.proofs=refs
    analysis.reference(d,offset=index)
    if offset:
        analysis.raw_page(d,offset)
    options=[]
    if index:
        options.append("上一份依据")
    if index+1<len(refs):
        options.append("下一份依据")
    options.append("返回端点对照")
    return _display(d,dict(ctx,mode="quote",index=index),d.view,
                    f"已打开 {item['code']} 的第 {index+1} / {len(refs)} 份新版引用。没有修改工程。",options)


def turn(d,q):
    if not (d.review and d.review["job"]["kind"]=="assembly" and d.review["result"].get("topologyReview")):
        return
    active=d.view.get("renewal")
    if d.pending and re.search(r"只(?:能|想|要|想要)?(?:确认|同意|批准|保存|保留|写入|应用|留下|接受|建模|要这)|其[余他].*不要|去掉|排除|别建|单独确认",q):
        d.discard()
        d.review=None
        d.overview()
        return d.say("资料建模按整组核验，不能单独写入其中一条。已撤回整组提议，工程未变。")
    if not active and not re.search(REQUEST,q) and not re.search(r"(?:看|对照|比较|显示|打开)(?:连接|关系|连线)\s*\S+",q):
        return
    if re.search(r"先别|不确认|取消|不要|不同意|拒绝|确认|同意|批准|放弃|写入|提交|先不|修改为|改成|换版|替换资料",q):
        return
    if re.search(r"改接|新增|增加|删除|移除|断开|撤下|改名|替换|改为|重建|不看|别看",q) and not re.search(
            r"哪些|哪几|是否|几条|查看|只看|看看|显示|列出|预览|拟撤下",q):
        d.discard()
        d.review=None
        d.overview()
        return d.say("原建模提议已撤下。需要改变接线时，请先核对资料或另外提出修改。")
    items=_verify(d)
    ctx=d.review.get("renewal") if active else None
    back=q in ("上一层","返回","上一级","回去")
    if re.fullmatch("(?:回到|返回|再看)(?:建模|这次)?(?:预览|提议|汇总)",q) or back and ctx and ctx["mode"]=="cases":
        from .mutations import describe
        r=d.review
        title,msg,rows,note,_=describe(d,r["job"],r["result"])
        d.view=cards(title,rows,note=note,limit=d.limit)
        if d.pending:
            d.pending.update(offset=0)
        r.pop("renewal",None)
        return d.say(msg+("尚未写入。" if d.pending else ""))
    from .turns import number,NEXT,PREV,SIMPLE
    if ctx:
        if re.fullmatch("(?:返回|回到)(?:拓扑差异|连接列表|列表|连线清单)",q) or (back and ctx["mode"]=="pair"):
            return _list(d,ctx["items"],ctx["title"],ctx["pos"])
        if ctx["mode"]=="quote":
            if back or re.fullmatch("(?:返回|回到)(?:端点对照|对照|端点)",q):
                return _detail(d,ctx,ctx["item"])
            if re.search("[上下]一?页",q):
                pos=d.original_pos+(185 if "下" in q else -185)
                return _cite(d,ctx,ctx["index"],pos) if 0<=pos<len(d.original) else d.say("本条原文已到边界。")
            if re.search("[上下]一(?:份|条)",q):
                return _cite(d,ctx,ctx["index"]+(1 if "下" in q else -1))
        if ctx["mode"]!="cases" and re.search(SOURCE,q):
            if re.search(r"旧|以往|原来|之前",q):
                return d.say("这里展示的是旧图的端点路径。旧版引用已停用，不用新版原件替代它。")
            return _cite(d,ctx)
        if ctx["mode"]=="cases":
            if re.search(SIMPLE+"|只讲重点",q):
                d.simple=True
                return _list(d,ctx["items"],ctx["title"],(ctx["pos"]//3)*3)
            if re.search(NEXT+"|"+PREV,q):
                move=-1 if re.search(PREV,q) else 1
                return _list(d,ctx["items"],ctx["title"],ctx["pos"]+move*min(4,d.limit))
            if m:=re.findall(PICK,q):
                if len(m)==1 and len(m[0])<=5 and 0<number(m[0])<=len(ctx["shown"]):
                    return _detail(d,ctx,ctx["shown"][number(m[0])-1])
                return d.say("请指定当前组的一条连接。")
    if re.fullmatch(r"(?:请|再|帮我)*(?:只看|看|对照|查看|展开|显示|比较)?\s*(?:连接|关系|连线)?(?:编号|编码)?\s*[^，。]{1,80}",q):
        name=re.sub(r"^(?:请|再|帮我)*(?:只看|看|对照|查看|展开|显示|比较)?\s*(?:连接|关系|连线)?(?:编号|编码)?\s*","",q)
        source=ctx["items"] if ctx else items
        found=[r for r in source if r["code"]==name]
        if len(found)==1:
            base=ctx or dict(mode="cases",items=found,shown=found,title="指定连接",pos=0)
            return _detail(d,base,found[0])
        if ctx and re.search(r"连接|关系|连线",q):
            outside=[r for r in items if r["code"]==name]
            if len(outside)==1:
                return _detail(d,ctx,outside[0])
        if re.fullmatch(r"[A-Za-z]+\d+[A-Za-z0-9._-]*",name):
            return _list(d,[],"没有匹配这个完整编号")
    if re.search(REQUEST,q):
        return _list(d,*_filter(items,q))
