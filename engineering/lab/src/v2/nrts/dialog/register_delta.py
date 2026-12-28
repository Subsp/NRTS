"""Review changes to register declarations within a still-revocable refresh proposal."""
import re

from .. import assembly,refresh,register_delta as delta
from ..kernel import require
from ..register_review import TITLES
from .readings import location
from .scenes import cards,node,scene,compact

LABELS={"changed":"字段改变","added":"新出现","removed":"不再出现","unchanged":"原行一致",
        "relocated":"同值重排","ambiguous":"无法配对","invalid":"含无效行"}
FILTERS=(("unchanged","未改|没改|没变|不变|没[有]?变化|未变|原行一致|相同"),("relocated","重排|移位|换行|位置变"),
         ("ambiguous","无法配对|无法对齐|多行"),("invalid","无效|错误"),("removed","不再出现|删除|少了|消失|移除|撤下|删掉"),
         ("added","多了|增加|新增|新出现"),("changed","字段改变|字段变更|改值|数值改|改动的字段"))
REQUEST=r"新旧|前后对照|两版|这次(?:改动|变化|变动)|换版(?:改|变)|前后变化|哪些.{0,6}(?:没|未|不再|相同|多了|少了|新增|被删|消失)|(?:改|动|变)了(?:什么|啥|哪些|哪几)|哪几行|对比.{0,6}(?:原版|旧版|新版|两版)|差异|具体改|改了|变了|变化(?:的行|清单|情况)|哪些.{0,8}(?:变动|改变|改动|调整|变化|不同|不一致)|修改了|改动明细|差别"
RESET=r"回到预览|返回预览|回到汇总|返回汇总|回到提议|返回提议|回到摘要|返回摘要|查看摘要|重新看预览"
ORD=r"第\s*([零一二两三四五六七八九十\d]+)\s*(?:项|条|组|个|处)"
BLOCKED=("invalid","ambiguous")


def counted(meta):
    if not meta.get("available"):
        return "超出逐行核对范围，未作局部差异判断。"
    counts=meta["counts"]
    changed="，".join(f"{LABELS[k]} {counts[k]} 组" for k in delta.ORDER[:-1] if counts.get(k))
    return (changed or "登记表明示字段未变")+"。"


def _width(d):
    return min(d.limit,4)


def _description(item):
    row=(item["before"] or item["after"])[0]["record"]["fields"]
    more={"equipment":row.get("name"),"parameter":row.get("property"),"connection":"接线"}
    return " · ".join(s for s in (item["subject"] or "编码缺失",item["terminal"],more[item["kind"]]) if s)


def _amount(r,field):
    if not field:
        return ""
    f=r["record"]["fields"]
    value=f.get(field)
    if not value:
        return "未填" if field in f else "无此列"
    return value+(" "+f["unit"] if field=="value" and f.get("unit") else "")


def _change(item,field):
    if not field:
        return f"旧版 {len(item['before'])} 行　新版 {len(item['after'])} 行"
    a,b=_amount(item["before"][0],field),_amount(item["after"][0],field)
    return TITLES.get(field,field)+"　"+compact(a,30)+" → "+compact(b,30)


def _render(d,view,ctx,text,options=()):
    d.review["delta"]=ctx
    d.review.pop("drill",None)
    d.task="G3" if ctx["mode"]!="effects" else "G4"
    d.steps=[]
    d.proofs=[]
    d.original=""
    meta=d.review["result"]
    view["deltaReview"]=dict(mode=ctx["mode"],file=d.source_name(d.review["job"]["doc"]),
                             previous=meta["previous"][:12],sha=meta["sha"][:12],
                             affected=meta["impact"]["total"],summary=counted(meta["registerDelta"]))
    if ctx.get("item") is not None:
        item=ctx["item"]
        view["deltaReview"].update(scope=assembly.title(item["scope"]),status=LABELS[item["status"]])
    view["choices"]=[dict(title=q,say=q) for q in options]
    d.view=view
    return d.say(text)


def _pages(start,size,count):
    return (["上一组"] if start else [])+(["下一组"] if start+size<count else [])


def _list(d,items,offset=0,title="换版差异"):
    if offset<0 or offset and offset>=len(items):
        return d.say("这边没有更多差异。")
    sample=items[offset:offset+_width(d)]
    rows=[]
    for i,item in enumerate(sample):
        field=item["fields"][0] if item["fields"] else None
        rows.append(node(str(i),_description(item),_change(item,field),
                         tone="warning" if item["status"] in (*BLOCKED,"removed") else "",
                         tag=LABELS[item["status"]]))
    note=f"第 {offset+1}–{offset+len(rows)} 组，共 {len(items)} 组" if rows else "没有符合条件的记录"
    view=cards(title,rows,note=note)
    view["omitted"]=len(items)-len(rows)
    meta=d.review["result"]["registerDelta"]
    text=(f"这里有 {len(items)} 组。请说当前组第几项。" if rows else "没有符合这个条件的登记表记录。")
    text+="只对照表中明示字段。换版仍需重验全部旧引用。"
    ctx=dict(mode="cases",items=items,offset=offset,shown=len(rows),title=title)
    options=_pages(offset,len(rows),len(items))
    if len(items)!=meta["groups"]:
        options.append("查看全部登记行")
    options.append("返回预览")
    return _render(d,view,ctx,text,options)


def _records(item):
    return [(side,r) for side in ("before","after") for r in item[side]]


def _detail(d,ctx,item,field=0,start=0):
    records=_records(item)
    fields=item["fields"]
    if field<0 or (field and field>=len(fields)):
        return d.say("这组没有更多不同的字段。")
    if not 0<=start<len(records):
        return d.say("这一侧没有其他记录。")
    key=fields[field] if fields else ""
    rows=[]
    for i,(side,r) in enumerate(records[start:start+_width(d)]):
        rec=r["record"]
        tag="旧快照" if side=="before" else "新版原件"
        if key:
            primary=TITLES.get(key,key)+" · "+_amount(r,key)
        elif item["kind"]=="connection":
            f=rec["fields"]
            primary=" — ".join(" / ".join(f.get(s+k,"") for k in ("_id","_port")) for s in ("from","to"))
        else:
            f=rec["fields"]
            primary=" · ".join(x for x in [f.get("name"),f.get("model"),f.get("property"),
                                            _amount(r,"value") if f.get("value") else ""] if x) or "内容待核"
        rows.append(node(str(i),primary,location(rec["locator"]),tag=tag+(" · 无效" if rec.get("invalid") else ""),
                         tone="warning" if rec.get("invalid") else ""))
    note=(f"差异字段 {field+1} / {len(fields)}" if key else LABELS[item["status"]])
    if len(records)>len(rows):
        note+=f" · 行 {start+1}–{start+len(rows)} / {len(records)}"
    view=cards(_description(item),rows,note=note)
    view["omitted"]=len(records)-len(rows)
    text={"invalid":"有无效行，没有把它和旧值配成一项修改。",
          "ambiguous":"无法唯一配对。可能有多条声明或缺少适用范围，按两边原行分别保留。",
          "removed":"新版没有原来范围内的这条声明。没有自动改接到其他设备或版本。",
          "added":"旧版没有这个范围内的声明，仍需检查它与其他资料能否合用。",
          "changed":"两行的编码和适用范围一致。"+"可分别问旧版和新版原行。",
          "relocated":"声明的明示字段一致，行位置或原文表示发生变化。旧引用不能沿用。",
          "unchanged":"原行一致，文件指纹不同。仍需核验新引用。"}[item["status"]]
    options=_pages(start,len(rows),len(records))
    if field:
        options.append("上一项差异")
    if field+1<len(fields):
        options.append("下一项差异")
    if item["before"]:
        options.append("这条影响哪些对象")
    options.append("返回差异列表")
    return _render(d,view,dict(ctx,mode="records",item=item,field=field,start=start,visible=len(rows)),text,options)


def _quote(d,ctx,at,offset=0):
    rows=_records(ctx["item"])
    if not 0<=at<len(rows):
        return d.say("这里没有其他原行。")
    side,entry=rows[at]
    r=entry["record"]
    text=r["text"]
    if not 0<=offset<len(text):
        return d.say("这一行已到边界。")
    old=side=="before"
    title=("旧版快照 · " if old else "新版原件 · ")+location(r["locator"])
    view=scene(title,kind="quote",note="提取的原行记录 · "+("仅供对照，已非当前原件" if old else "已复核待换版文件"))
    part=view["quote"]=text[offset:offset+185]
    options=[]
    if offset:
        options.append("上一页原文")
    if offset+len(part)<len(text):
        options.append("下一页原文")
    options.append("返回对照")
    return _render(d,view,dict(ctx,mode="quote",at=at,pos=offset),
                   title+"。"+("来自旧版快照，不能用作新版证明。" if old else "来自拟换入的原件，尚未写入。"),options)


def _effects(d,ctx,pos=0):
    item=ctx["item"]
    doc=d.review["job"]["doc"]
    paths=delta.original_dependents(d.state,doc,item)
    if pos<0 or pos and pos>=len(paths):
        return d.say("这一侧没有更多引用。")
    shown=refresh.page(d.state,paths,pos,_width(d))
    rows=[]
    for j,r in enumerate(shown["rows"]):
        name=r["path"].split("::")
        label=" / ".join(name[-2:])
        via="依赖 "+r["viaPath"].split("::")[-1] if r["via"] else "直接引用这条旧记录"
        rows.append(node(str(j),label,via,tag="间接" if r["via"] else "直接"))
    note="按已有引用和依赖追踪，未把同名当作关联。"
    view=cards("这条旧记录的引用",rows,note=note)
    view["omitted"]=len(paths)-len(rows)
    options=_pages(pos,len(rows),len(paths))+["返回对照","查看整份换版影响"]
    text=(f"这条旧记录直接关联 {shown['direct']} 项，间接关联 {shown['dependent']} 项。" if paths else
          "没有找到直接引用这条旧记录的模型声明。")
    return _render(d,view,dict(ctx,mode="effects",effect_offset=pos),
                   text+f"整份文件换版仍需复核 {d.review['result']['impact']['total']} 项。",options)


def turn(d,q):
    if not d.pending or not d.review or d.review["job"]["kind"]!="refresh":
        return
    data=d.review["result"]
    if not (meta:=data.get("registerDelta")):
        return
    active=d.view.get("deltaReview")
    if not active and not re.search(REQUEST+"|只看(?:未变|没改|新增|无效|改动|删除)|查看全部登记行",q):
        return
    if re.search(RESET,q) or re.search(r"整份(?:文件)?(?:换版)?影响",q):
        d.review.pop("delta",None)
        return
    if re.search(r"确认|批准|同意|不要|别看|取消|终止|不看|放弃|执行|换成|替换为|改成|更换为",q):
        return
    if not meta["available"]:
        return d.say("超过逐行检查的处理上限，无法列出差异。整份文件的失效范围仍按完整依赖计算。")
    doc=d.review["job"]["doc"]
    if "deltaItems" not in d.review:
        d.review["deltaItems"]=delta.reopen(d.lib,d.key,d.w,d.state,d.rev,doc,data)
    else:
        sha,_=refresh.read(d.lib,d.key,d.state,doc,current=False)
        require(sha==data["sha"],"source.stale",doc)
    all_items=d.review["deltaItems"]
    ctx=d.review.get("delta") if active else None
    back=q in ("返回","回去","回上一层","上一层","回到上层")
    from .turns import number,NEXT,PREV,SIMPLE
    if ctx:
        mode=ctx["mode"]
        if back and mode=="cases":
            from .impacts import turn as show
            return show(d,"返回预览")
        if q in ("回到列表","返回列表","返回差异列表","返回差异") or (back and mode=="records"):
            return _list(d,ctx["items"],ctx["offset"],ctx["title"])
        if mode in ("quote","effects") and (back or re.search("返回对照|回到对照",q)):
            return _detail(d,ctx,ctx["item"],ctx["field"],ctx["start"])
        if ctx.get("item") is not None and re.search(r"这(?:条|行|个|项)|本(?:条|行|项)|当前",q) and re.search("影响|关联|依赖|引用",q):
            return _effects(d,ctx)
        if mode=="quote" and re.search(r"[上下]一?页",q):
            return _quote(d,ctx,ctx["at"],ctx["pos"]+(-185 if "上" in q else 185))
        if mode=="records" and re.search("[上下]一?(?:项|个)?(?:差异|字段)",q):
            return _detail(d,ctx,ctx["item"],ctx["field"]+(-1 if "上" in q else 1),ctx["start"])
        if mode in ("records","quote") and re.search(r"旧版|新版|旧快照|原来的那条|现在的那条|旧原文|新原文",q) and not re.search("新旧|差异|对比",q):
            if ("旧" in q or "原来" in q) and ("新" in q or "现在" in q):
                return d.say("请先指定旧版或新版中的一份原行。")
            target="before" if "旧" in q or "原来" in q else "after"
            matches=[i for i,(side,r) in enumerate(_records(ctx["item"])) if side==target]
            if len(matches)==1:
                return _quote(d,ctx,matches[0])
            return d.say("这一侧有多行，请指定当前组第几条。" if matches else "这一侧没有对应声明。")
        if mode in ("cases","records","effects") and re.search(NEXT+"|"+PREV+"|"+SIMPLE+"|只讲重点",q):
            small=re.search(SIMPLE+"|只讲重点",q)
            change=0 if small else _width(d)*(-1 if re.search(PREV,q) else 1)
            def step(at):
                return (at//_width(d))*_width(d) if small else at+change
            if small:
                d.simple=True
            if mode=="cases":
                return _list(d,ctx["items"],step(ctx["offset"]),ctx["title"])
            if mode=="effects":
                return _effects(d,ctx,step(ctx["effect_offset"]))
            return _detail(d,ctx,ctx["item"],ctx["field"],step(ctx["start"]))
        if mode in ("cases","records") and (picked:=re.findall(ORD,q)):
            if len(picked)!=1 or len(picked[0])>6:
                return d.say("请指定当前组的一项。")
            i=number(picked[0])-1
            if mode=="cases" and 0<=i<ctx["shown"]:
                return _detail(d,ctx,ctx["items"][ctx["offset"]+i])
            if mode=="records" and 0<=i<ctx["visible"]:
                return _quote(d,ctx,ctx["start"]+i)
            return d.say("这一组没有这条记录。")
    if q in ("查看全部登记行","全部登记行","所有登记行","清除筛选","全部对照"):
        return _list(d,all_items,title="全部登记行")
    for status,pattern in FILTERS:
        if re.search(pattern,q):
            return _list(d,[i for i in all_items if i["status"]==status],title=LABELS[status])
    if re.search("影响|波及|直接引用|间接引用|依赖范围",q):
        return
    if re.search(REQUEST,q):
        return _list(d,[i for i in all_items if i["status"]!="unchanged"])
    if ctx and (hit:=re.fullmatch(r"(?:我想|我|请|帮我)*(?:只看|查看|筛选|看)\s*(.{1,80})",q)):
        return _list(d,[i for i in ctx["items"] if i["subject"]==hit[1]],title="在本组内按完整编码核对")
