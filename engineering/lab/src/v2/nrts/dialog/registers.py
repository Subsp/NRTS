"""Read-only cross-checks of scoped declarations with reversible navigation to each source."""
import re

from .. import assembly,refresh,register_review as review,scope_choice
from ..kernel import require
from . import analysis
from .readings import location
from .scenes import node,cards

STATUS={"unresolved":"依据不全","conflict":"声明不同","invalid":"含无效行","enriched":"可补全","same":"同一声明","single":"独立声明"}
WHY={"exact":"原行声明一致","same_values":"列布局不同，明示值一致","complete_witness":"有一行独立声明全部字段",
     "identity_mismatch":"父级、名称或数量不同","value_mismatch":"同一范围内有不同明示值",
     "same_document":"同一文档内有不同的行，不能按跨文档补全","incomplete_scope":"缺少工况或依据类型",
     "unknown_fields":"存在未能对齐的字段","no_complete_witness":"没有一行完整声明这些内容，不能拼成一条",
     "independent_declarations":"连接声明不同，未拼接两端","invalid_record":"至少一条记录无效，须逐行复核",
     "quantity_difference":"量值或单位的原始声明不同","same_quantity":"同一用途、数值和单位一致"}
KIND={"equipment":"设备","connection":"接线","parameter":"参数"}
FILTER=(("namesakes","同名|重名"),("contexts","不同版本|不同工况|多版本|跨版本|跨工况|跨构型|多种构型|不同范围|多范围"),
        ("conflict","冲突|矛盾|分歧|打架|不一致|竞争|不相符"),("unresolved","不能补全|依据不全|不完整"),
        ("enriched","互补|可补全|补全|补充了哪些"),("invalid","无效|不合法"),("same","完全相同|一致的声明"),("single","独立声明|只出现一次"))
SOURCE=r"设备编码|连接编号|设备名称|工程表|设备表|设备清单|登记表|接线表|接线清单|跨资料|各份资料|不同资料|多份资料|各个文件|多份文档|设备声明|型号声明|接线声明|参数声明"
ASK=r"对照|比对|调查|交叉核对|比较|排查|核查|看看|检查|有哪些|哪些|找出|列出|查看|查一下|核对|说说|说明|查"
KEY=r"[一-龥A-Za-z0-9_\-+. /]+"
SPECIAL=r"同名设备|重名设备|同名不同|设备同名|设备编码相同"
FILTER_KEYS="|".join(k for _,k in FILTER)
MORE=r"下一组(?!原文)|上一组(?!原文)|下(?:一)?页|上(?:一)?页|后一组|前一组|继续看"
WANT=r"(?:请|能否|帮我|我|先|只|就|想|要|再|还是|希望|麻烦|让我|给我|能不能|可以){0,10}"
SHOW=WANT+r"(?:看一下|看看|看|查看|显示|列出|对照|对比|比较|核对|筛选|按)\s*(.{1,90}?)\s*(?:这一列|这列|这一项|的差异|的区别|这一栏|是什么|吧|呢|吗)?"
FIELD_NAMES={label:key for key,label in review.TITLES.items()}
FIELD_NAMES.update({"设备型号":"model","型号差异":"model","制造商":"manufacturer","厂家":"manufacturer",
                    "设备名称":"name","部件修订":"component_revision","参数值":"value"})
ORD=r"第\s*([一二两三四五六七八九十\d]+)\s*(?:项|组|个|条|份|行来源|个设备|处)"
RESET=r"^(?:退出|结束|收起|关闭)(?:资料|声明|登记表|表格|设备表|交叉)?(?:调查|核对|比对|对照)$|^(?:回到|返回)(?:原图|整机|工程图|刚才的图)$"
ACTION=r"^(?:请|帮我|请帮我)?(?:按|根据|使用|用)(?:本|该|这个|这一|当前|所选)(?:组|个)?(?:范围|构型|版本)(?:重新)?(?:预览(?:建模)?|建立整机(?:拓扑)?|建模)$"


def trigger(q):
    if re.search(r"不要|不想|不用|取消|拒绝|先不|替换|换版|删除|确认(?:建模|导入|修改|执行)|物料表|物料清单|版图",q):
        return False
    return bool((re.search(SOURCE,q) and re.search(ASK,q) and
                 re.search(FILTER_KEYS+"|多份|跨资料|对照|比对|交叉|声明|差异|差别|重复",q)) or
                re.search(SPECIAL,q) and re.search(ASK,q))


def category(q):
    return next((key for key,pattern in FILTER if re.search(pattern,q)),"repeated")


def subject(q):
    match=re.search(r"(?:设备编码|连接编号|对象编码|设备名称|连接编码)(?:为|是|等于|[:：])?\s*[‘“]?([^，,。？?‘’“”\s]+)",q)
    if match:
        return re.split(r"的|在|有哪|有没有|是否|与|和",match[1],1)[0]
    match=re.fullmatch(r"(?:请|先|帮我)*(?:"+ASK+r")\s*(?:"+SOURCE+r")?(?:中的|里的|里|中)?\s*"
                       r"[「“]?("+KEY+r"?)[」”]?\s*的(?:型号|设备|参数|接线|跨资料|多版本)?"
                       r"(?:声明|分歧|记录|差异|来源|冲突|多份资料|不同版本)(?:呢|有哪些|有什么)?",q)
    if match:
        term=match[1].strip()
        if not re.fullmatch(SOURCE+r"|中|里|记录|所有|全部|这些|资料|每个设备|不同版本|不同工况|同名设备",term):
            return term
    return ""


def verify(d,ctx):
    if ctx.get("survey"):
        from .disagreements import verify as check_survey
        return check_survey(d,ctx)
    result=ctx["result"]
    require(result["revision"]==d.rev,"edit.conflict",d.rev)
    docs=set(review.authorized(d.lib,d.key,d.state))
    require(docs==set(result["inputs"]),"source.stale","coverage changed")
    for doc,sha in result["inputs"].items():
        current,_=refresh.read(d.lib,d.key,d.state,doc)
        require(current==sha,"source.stale",doc)


def heading(c):
    label=c["subject"] or "编码缺失"
    if c["kind"]=="parameter":
        name=c["citations"][0]["fields"].get("property") or "未注明用途"
        return " · ".join(s for s in (label,c["terminal"],name) if s)
    if c["names"]:
        return label+" · "+" / ".join(c["names"][:2])
    return KIND[c["kind"]]+" "+label


def subtitle(c):
    text=assembly.title(c["scope"])
    if c["namesakes"]>1:
        text+=f" · 同名 {c['namesakes']} 个编码"
    if c["scopes"]>1:
        text+=f" · 编码见于 {c['scopes']} 个范围"
    return text


def _message(ctx):
    r=ctx["result"]
    counts=r["counts"]
    count=len(ctx["rows"])
    if not count:
        return "没有符合这些条件的登记表声明。未改选其他对象。可以说“清除筛选”。"
    if ctx["category"]=="namesakes":
        return f"有 {count} 组同名记录，设备编码分别保留。同名不构成同一对象。"
    if ctx["category"]=="contexts":
        return f"有 {count} 组声明的编码见于多个范围。版本、构型、工况和依据类型分别核对。"
    numbers=((counts.get("conflict",0),"声明不同"),(counts.get("unresolved",0),"依据不全"),
             (r["invalidGroups"],"含无效行"),(counts.get("enriched",0),"可补全"))
    extra="，".join(f"{n} 组{label}" for n,label in numbers if n)
    return (f"已核对 {len(r['inputs'])} 份资料，当前列出 {count} 组。"
            +("全部资料中 "+extra+"。" if extra else "")+"可指定本组第几项。")


def _render(d,s,view,message,explanation):
    d.comparison_rows=s
    d.task="G2"
    d.paging=None
    d.menu=[]
    d.steps=[]
    d.gaps=d.sources=d.scope_menu=d.choice=None
    d.study=None
    d.view=view
    mode=s["mode"]
    if mode!="quote":
        d.proofs=[]
        d.original=""
    tape=dict(mode=mode,explanation=explanation,total=len(s["rows"]),offset=s["offset"],
              visible=len(view["nodes"]),documents=len(s["result"]["inputs"]),records=s["result"]["records"],
              prior=bool(s.get("prior")),warning=any(n["tone"]=="warning" for n in view["nodes"]))
    if mode!="cases":
        c=s["case"]
        tape.update(scope=assembly.title(c["scope"]),total=c["records"],offset=s["index"],tag=STATUS[c["status"]],
                    fieldCount=len(c["differences"]),fieldOffset=-1 if s.get("show") else s["column"],warning=c["status"] in ("conflict","invalid","unresolved"),
                    reason=WHY.get(c["reason"],"需要核对原行") if c["status"]!="single" else "此范围内只找到一条声明")
        if mode=="quote":
            rec=c["citations"][s["selected"]]
            tape.update(visible=1,offset=s["selected"],previous=d.original_pos>0,
                        hash=s["result"]["inputs"][rec["doc"]][:12],position=location(rec["locator"]),
                        more=d.original_pos+185<len(d.original))
    view["registerReview"]=tape
    return d.say(message)


def _list(d,s,offset=0):
    cases=s["rows"]
    if offset<0 or offset and offset>=len(cases):
        return d.say("这一侧没有其他声明了。")
    rows=[node(str(n),heading(c),subtitle(c),tag=STATUS[c["status"]],
               tone="warning" if c["status"] in ("conflict","invalid","unresolved") else "")
          for n,c in enumerate(cases[offset:offset+min(d.limit,4)])]
    view=cards("跨资料核对",rows)
    if cases:
        view["note"]=f"第 {offset+1}–{offset+len(rows)} 项，共 {len(cases)} 项"
    else:
        view["note"]="没有匹配的登记表声明"
    view["omitted"]=len(cases)-len(rows)
    ctx={k:s[k] for k in ("rows","result","subject","category","prior")}
    return _render(d,dict(ctx,offset=offset,mode="cases"),view,_message(ctx),
                   "按系统、版本、构型、工况和依据类型分开。未修改模型。")


def _summary(c,record,field):
    f=record["fields"]
    if field:
        return review.TITLES.get(field,field)+" · "+(f.get(field) or "本行未填")
    if c["kind"]=="equipment":
        return " · ".join(t for t in (f.get("name"),f.get("model") or "未给型号",f.get("component_revision")) if t)
    if c["kind"]=="connection":
        return " / ".join(f.get(k,"") for k in ("from_id","from_port"))+" — "+" / ".join(
            f.get(k,"") for k in ("to_id","to_port"))
    return (f.get("property") or "")+" · "+(f.get("value") or "缺值")+" "+f.get("unit","")


def _records(d,s,c,index=0,column=0,show=""):
    if index<0 or index>=c["records"]:
        return d.say("这一侧没有其他记录了。")
    columns=c["differences"]
    if column<0 or (column and column>=len(columns)):
        return d.say("没有更多不同字段了。")
    field=show or (columns[column] if columns else "")
    records=c["citations"][index:index+min(4,d.limit)]
    nodes=[node(str(n),d.source_name(r["doc"]),_summary(c,r,field),
                tag=("无效 · " if r.get("invalid") else "")+location(r["locator"]),tone="warning" if r.get("invalid") else "")
           for n,r in enumerate(records)]
    if field:
        for row,item in zip(records,nodes):
            if not row["fields"].get(field):
                item["unfilled"]=True
    why=WHY.get(c["reason"],"需要核对原行")
    if c["status"]=="single":
        why="此范围内只找到一条声明"
    context=subtitle(c)
    note=f"第 {index+1}–{index+len(records)} 项，共 {c['records']} 行"
    if field:
        note+=" · "+review.TITLES.get(field,field)
        if not show:
            note+=f"，差异字段 {column+1} / {len(columns)}"
    view=cards(heading(c),nodes,note=note)
    view["omitted"]=c["records"]-len(nodes)
    msg=why+"。"
    if c["status"] in ("conflict","unresolved"):
        msg+="这组不能直接合用。"
    if show:
        msg+=("当前字段未填。" if not any(r["fields"].get(field) for r in c["citations"]) else "当前字段没有差异。")
    if c["invalid"] and c["status"]!="invalid":
        msg+=f"另有 {c['invalid']} 行无效。"
    if columns and (column+1<len(columns) or show):
        msg+="可看下一项差异。"
    if c["namesakes"]>1 or c["scopes"]>1:
        msg+="同名或其他范围分别保留。"
    msg+="可指定第几条原文。"
    return _render(d,dict(s,case=c,mode="records",index=index,column=column,show=show),view,msg,context)


def _quote(d,s,idx,position=0):
    c=s["case"]
    if not 0<=idx<c["records"]:
        return d.say("这里没有其他原文。")
    rec=c["citations"][idx]
    doc=rec["doc"]
    d.proofs=[dict(doc=doc,sha=s["result"]["inputs"][doc],index=rec["index"],locator=rec["locator"])]
    analysis.reference(d)
    if position:
        if not 0<=position<len(d.original):
            return d.say("这一段已到边界。")
        analysis.raw_page(d,position)
    size=min(d.limit,4)
    return _render(d,dict(s,mode="quote",selected=idx,index=(idx//size)*size),d.view,
                   f"已核对第 {idx+1} 条原文，{location(rec['locator'])}。"
                   +("这是有疑问的记录，未据此定案。" if c["status"] in ("conflict","invalid","unresolved") else "没有修改工程。"),
                   subtitle(c))


def present(d,job,result):
    sub=job["subject"]
    category=job["category"]
    cases=review.select(result["cases"],category,sub)
    ctx=dict(result=result,rows=cases,subject=sub,category=category,prior=job.get("prior"))
    verify(d,ctx)
    return _list(d,ctx)


def begin(d,q):
    from .previews import start
    prior=(d.comparison_rows or {}).get("prior") if d.view.get("registerReview") else None
    if d.pending:
        if d.pending["job"].get("kind")!="assembly":
            return d.say("还有未处理的提议。请先取消或完成该提议。")
        prior=d.pending["job"]["group"]
        d.discard()
        d.auto_build=False
    elif not d.view.get("registerReview"):
        d.remember(force=True)
        if d.scope_menu:
            d.history[-1]["scope_menu"]=d.scope_menu
    d.task="G2"
    d.review=None
    d.gaps=d.sources=d.scope_menu=None
    sub=subject(q)
    selection=category(q)
    if selection=="repeated" and sub:
        selection=""
    return start(d,dict(kind="register_review",base=d.rev,category=selection,subject=sub,prior=prior))


def _filtered(d,s,rows,category,subject):
    return _list(d,dict(s,category=category,subject=subject,rows=rows))


def turn(d,q):
    if not d.lib or d.waiting or d.job:
        return
    active=d.view.get("registerReview")
    if trigger(q) and any(b.get("schedules") for b in d.state["bindings"].values()):
        return begin(d,q)
    if not active or active.get("survey") or not d.comparison_rows:
        return
    s=d.comparison_rows
    from .grids import trigger as grid_request
    if grid_request(q):
        return
    from .turns import number,SIMPLE
    from .mutations import propose
    if re.search(RESET,q) or q in ("退出核对","返回原图"):
        return d.back()
    if re.fullmatch(r"(?:再看|返回|回到|重新生成)(?:刚才的|之前的|建模)?预览",q) and s.get("prior"):
        verify(d,s)
        return propose(d,dict(kind="assembly",group=s["prior"]))
    if re.fullmatch(ACTION,q):
        if not d.config.get("draft"):
            return d.say("当前工程只允许调查，未提交建模任务。")
        if s["mode"]=="cases":
            return d.say("还没有选定建模范围。请先查看一组声明，不会依据列表顺序自动建模。")
        verify(d,s)
        return propose(d,dict(kind="assembly",group=s["case"]["group"]))
    back=re.fullmatch(r"返回|上一层|返回上层|上一级|回去|回到上层",q)
    if back and s["mode"]=="cases":
        return d.back()
    verify(d,s)
    if re.fullmatch(WANT+r"(?:显示|看|筛选|查看|查|还有哪些|列出)(?:一下|所有|全部|剩下的)?(?:"+FILTER_KEYS+r")(?:项|的|的项|的记录|声明|的资料)?",q):
        code=category(q)
        return _filtered(d,s,review.select(s["result"]["cases"],code,s["subject"]),code,s["subject"])
    if re.fullmatch(r"看全部|所有声明|全部声明|查看全部|清除筛选|取消筛选|全部资料",q):
        return _filtered(d,s,s["result"]["cases"],"","")
    if q in ("返回列表","回到列表","返回核对结果","返回声明列表") or (back and s["mode"]=="records"):
        return _list(d,s,s["offset"])
    if s["mode"]=="quote" and (back or re.search("返回对照|回到对照|回到记录|返回记录",q)):
        return _records(d,s,s["case"],s["index"],s["column"],s.get("show",""))
    if s["mode"]=="quote" and re.search("下(?:一)?页|上(?:一)?页",q):
        position=d.original_pos+(-185 if "上" in q else 185)
        if 0<=position<len(d.original):
            return _quote(d,s,s["selected"],position)
        return d.say("这一条原文已到边界。")
    if s["mode"]=="quote" and re.search("下一(?:份|条)|上一(?:份|条)|另一份|下一处",q):
        return _quote(d,s,s["selected"]+(-1 if "上" in q else 1))
    if s["mode"]=="records":
        columns=s["case"]["differences"]
        if re.search("下(?:一)?(?:项|个)?(?:差异|字段)|上(?:一)?(?:项|个)?(?:差异|字段)",q):
            if not columns:
                return d.say("所选记录没有不同字段。")
            at=s["column"]+(-1 if "上" in q else 1)
            return _records(d,s,s["case"],s["index"],0 if s.get("show") else at)
        ask=re.fullmatch(SHOW,q)
        if ask and (key:=FIELD_NAMES.get(ask[1].removesuffix("对照"))):
            if key in columns:
                return _records(d,s,s["case"],s["index"],columns.index(key))
            return _records(d,s,s["case"],s["index"],0,key)
    if re.search(MORE+"|"+SIMPLE+"|只讲重点",q):
        compacting=bool(re.search(SIMPLE+"|只讲重点",q))
        if compacting:
            d.simple=True
        delta=0 if compacting else (-1 if re.search("上一|上页|前一",q) else 1)*min(d.limit,4)
        def step(at):
            return (at//min(d.limit,4))*min(d.limit,4) if compacting else at+delta
        if s["mode"]=="cases":
            return _list(d,s,step(s["offset"]))
        return _records(d,s,s["case"],step(s["index"]),s["column"],s.get("show",""))
    if pick:=re.search(ORD,q):
        if len(pick[1])>6 or pick[1].count("十")>1 or len(re.findall(ORD,q))>1 or re.search("不要|不用|不是|先别|不查",q):
            return d.say("请一次指定当前组的一项。")
        n=number(pick[1])
        if n<1 or n>min(4,d.limit):
            return d.say("当前这一组没有这条记录。")
        if s["mode"]=="cases":
            index=s["offset"]+n-1
            if index<len(s["rows"]):
                return _records(d,s,s["rows"][index])
        else:
            index=s["index"]+n-1
            if index<s["case"]["records"]:
                return _quote(d,s,index)
        return d.say("当前这一组没有这条记录。")
    if s["mode"]=="cases" and (ask:=re.fullmatch(SHOW,q)):
        term=ask[1]
        found=review.select(s["rows"],subject=term)
        if not found:
            fields,error=scope_choice.fields(s["rows"],term)
            if fields and not error:
                found=scope_choice.subset(s["rows"],fields)
        # Clear the visible set on a miss. A subsequent ordinal must never
        # silently select one of the rows that belonged to the previous filter.
        return _filtered(d,s,found,s["category"],s["subject"])
    if re.search(r"原文|依据|证据|哪一行|出处|比较结果",q):
        if s["mode"]=="records" and s["case"]["records"]==1:
            return _quote(d,s,0)
        return d.say("请先指定本组第几项或第几条，未代选一份依据。")
