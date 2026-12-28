"""One residual decision at a time. Context comparisons and original rows are optional."""
import re

from .. import assembly,disagreements as audit,register_review
from ..kernel import require
from . import previews
from .labels import caption
from .readings import location
from .scenes import cards,compact,node,scene

BINS={"questions":"仍需判断","missing":"资料不全","labels":"待核标注","contexts":"不同范围",
      "namesakes":"同名不同编码","aligned":"可相互印证","deferred":"本次暂存"}
AXES=dict(system="系统",revision="版本",configuration="构型",condition="工况",basis="依据类型")
GAPS=dict(incomplete_scope="缺少明确适用范围",incomplete_assertion="空白处不能当成反例",
          invalid_record="有无效原行",same_document="同一份资料中有不完整的记录",
          no_complete_witness="没有一份原行独立给出全部字段",unknown_fields="存在未对齐字段")
FILTERS=(
 ("deferred",r"暂存|保留待决|搁置|暂缓|已跳过|跳过的|留待核对"),
 ("questions",r"冲突|分歧|还要我判断|需要我判断|要问我的|仍需判断|待决定|要我决定|剩下的问题|待我判断"),
 ("missing",r"缺资料|资料不全|资料缺口|还缺的资料|证据不足|需要补什么|待补资料"),
 ("labels",r"标注|同标注|待核标注|待查标注|同名网络|焊盘|同标注焊盘"),
 ("contexts",r"多版本|不同范围|多种构型|版本|工况|构型|不同版本|不同工况|不同构型|可以并存的|并存的范围"),
 ("namesakes",r"同名|同名项|同名不同编码|同名设备|重名设备|同名对象"),
 ("aligned",r"印证|一致|相互印证|能补全的|可相互印证|可补全|能自动核对的"))
ASK=r"(?:歧义|争议|分歧|冲突|待查标注|需要我判断|需要我决定|要问我)"
BATCH=r"(?:批量|自动|自主|一起|一遍|一轮|全部|整个工程|所有资料|只问|只把|只告诉|只列|剩下|哪些需要我|还要我|只留下|需要我判断|需要我决定)"
EXCLUDE=r"不要|不必|不用|先别|不想|假如|举例|比如|取消|中止|删除|提交|覆盖|强制|替换|换版|合并到|写入|自动采用|只查|这块板|当前板|当前范围|只看|仅查|仅看|这份|此处|这个|这几|选中|指定|本板|该板|原话|原文|先不|不想|不需要|不进行|别再|禁止|如果|停止|终止"
PICK=re.compile(r"(?:请|帮我|打开|查证|复核|核对|看|查看|读|重读|展开|说明|给我|列出|只看|本组|当前|这组|的|\s)*"
                r"第\s*([零一二三四五六七八九十两0-9]{1,4})\s*(?:组|项|个|条|份|处)(?:的|记录|原件|原行|依据|原文|证据|详情|来源|分歧|问题|是什么|呢|吧|[。？?])*")


def asked(q):
    return (len(q)<=180 and not re.search(EXCLUDE+r"|[A-Za-z0-9/\\]|[“”「」]",q) and
            re.search(ASK,q) and re.search(BATCH,q) and
            re.search("调查|查查|查一|核查|核对|看一|梳理|整理|排查|汇总|处理|比对|找出|逐一|自动|只问|查清|哪些|只把|只列",q))


def verify(d,s):
    require(s["key"]==d.key and s["result"]["revision"]==d.rev,"investigation.stale",d.rev)
    audit.verify(d.lib.issue_reader(d.key),d.w,s["result"])


def _start(d):
    if d.pending:
        return d.say("还有一份待确认的提议。请先处理或取消它，之后可以让我批量调查歧义。")
    if not d.view.get("registerReview",{}).get("survey"):
        d.remember(force=True)
        if d.scope_menu:
            d.history[-1]["scope_menu"]=d.scope_menu
    d.task="G2"
    d.review=d.sources=d.gaps=d.pcb=d.study=d.choice=d.board_pair=d.scope_menu=None
    d.placement=d.member_doc=d.design_port=d.layout_search=d.handbook=None
    d.auto_build=False
    return previews.start(d,dict(kind="disagreements",base=d.rev))


def present(d,job,result):
    require(result["revision"]==job["base"],"investigation.stale",d.rev)
    s=dict(result=result,key=d.key,deferred=(),survey=True)
    verify(d,s)
    return _list(d,s,"questions")


def _rows(s,category):
    groups=s["result"]["bins"]
    if category in ("questions","deferred"):
        return [r for r in groups["questions"] if (r["id"] in s["deferred"])==(category=="deferred")]
    return groups[category]


def _brief(s):
    r=s["result"]
    n=r["counts"]
    waiting=n["questions"]-len(s["deferred"])
    remain=n["missing"]+n["labels"]
    parked=f"，暂存 {len(s['deferred'])} 组" if s["deferred"] else ""
    skipped=sum(u["pads"] for u in r["unlocated"])
    warning=f"另有 {skipped} 处焊盘无法定位。" if skipped else ""
    return f"待判断 {waiting} 组{parked}，缺资料或待核标注 {remain} 组。"+warning


def _topic(c):
    name=c["name"] or "未填编码"
    if c.get("term"):
        return compact(" / ".join(x for x in (name,c["terminal"],c["citations"][0]["fields"].get("property")) if x),34)
    return compact(name,32)


def _field(c):
    return next((k for k in c.get("fields",[]) if len(_values(c,k))>1),None)


def _values(c,k):
    return sorted({r["fields"][k] for r in c["citations"] if r["fields"].get(k) and not r.get("invalid")})


def _question(c):
    k=_field(c)
    if not k:
        return "明示字段不同，需核对适用的原件"
    values=_values(c,k)
    stated=" / ".join(compact(v,18) for v in values[:2])
    return register_review.TITLES.get(k,"字段")+" "+stated+(f" 等 {len(values)} 种" if len(values)>2 else "")


def _describe(d,cat,c):
    if cat=="labels":
        why="重名定义" if c["reason"]=="ambiguous" else "缺少网络定义"
        identity=c["title"]+(f" · 版图第 {c['memberLine']} 行" if c["memberLine"] else "")
        return caption(c["name"])+" · "+identity,d.source_name(c["doc"])+f" · {c['pads']} 处焊盘",why
    label=_topic(c)
    scope=assembly.title(c["scope"]) if c["scope"] else ""
    if cat=="contexts":
        diff="、".join(AXES[k] for k in c["axes"])
        return label+f" · {c['groups']} 个范围",diff+"分别保留",f"另 {c['pending']} 组待核" if c["pending"] else "可并存"
    if cat=="namesakes":
        return label+f" · {c['groups']} 个编码",scope,f"另 {c['pending']} 组待核" if c["pending"] else "分开保留"
    if cat=="missing":
        return label+" · "+GAPS.get(c["reason"],"依据不足"),scope,"需补资料"
    if cat=="aligned":
        label+=" · "+{"complete_witness":"一份原行完整","equivalent_quantity":"同量同值"}.get(c["reason"],"声明一致")
        return label,scope,"可印证"
    return label+" · "+_question(c),scope,"暂存未解" if cat=="deferred" else "待判断"


def _show(d,s,v,msg,**detail):
    result=s["result"]
    category=s["category"]
    count=result["counts"]
    waiting=count["questions"]-len(s["deferred"])
    d.task="G2"
    d.comparison_rows=s
    d.view=v
    d.study=d.paging=None
    d.menu,d.steps,d.proofs=[],[],[]
    d.original=d.original_title=d.original_note=""
    d.original_pos=0
    d.view["registerReview"]=dict(mode=s["mode"],category=category,survey=True,counts=count,
         coverage=result["coverage"],waiting=waiting,parked=len(s["deferred"]),complete=result["complete"],
         documents=result["documents"],records=result["registerRows"],pads=result["padsVerified"],
         padIssues=result["padIssues"],unrelated=result["otherIssues"],explanation=_brief(s),
         visible=1 if s["mode"]=="quote" else len(v["nodes"]),fieldCount=0,fieldOffset=0,prior=False,
         warning=bool(waiting or s["deferred"] or count["missing"] or count["labels"] or not result["complete"]),
         **detail)
    return d.say(msg)


def _list(d,s,category,offset=0,prefix=""):
    result=s["result"]
    groups=_rows(s,category)
    if offset<0 or offset and offset>=len(groups):
        return d.say("这一侧没有更多组。")
    size=1 if d.simple or category in ("questions","deferred") else 2 if d.viewport_small else 3
    current=groups[offset:offset+size]
    rows=[]
    for c in current:
        label,note,tag=_describe(d,category,c)
        risk=category in ("questions","missing","labels","deferred") or c.get("pending")
        rows.append(node(c["id"],label,note,tone="warning" if risk else "",tag=tag))
    summary=(f"第 {offset+1}–{offset+len(rows)} 组，共 {len(groups)} 组" if groups else "此分类没有记录")
    v=cards("分歧调查 · "+BINS[category],rows,note=summary)
    v["omitted"]=len(groups)-len(rows)
    msg=_brief(s)
    if not result["documents"]:
        msg="未找到获准核对的登记表或待查焊盘。不能判断没有分歧。"
    elif not result["registerRows"] and category=="questions":
        msg="本轮没有可复核的登记表，无法排除声明冲突。"+msg+"可说“查看待核标注”。"
    elif current and category=="questions":
        c=current[0]
        msg+=_topic(c)+" 的"+_question(c)+"。有能确定适用范围的原件吗？可看第一项或说“先搁置”。"
    elif category=="questions":
        msg+="本轮仅核对登记表和待查焊盘。可看不同范围、同名设备、待核标注或缺资料。"
    elif category=="labels":
        msg+="同名标注仅按文件及版图分组，不证明同网或断路。"
    elif category=="namesakes":
        msg+="同名而设备编码不同，分开保留。"
    elif category=="contexts":
        msg+="分别核对版本、构型、工况及依据类型。范围内的分歧仍保留。"
    elif category=="aligned":
        msg+="一致性只用于调查，未替换原行或写入工程。"
    elif category=="missing":
        msg+="缺范围或单一完整依据的记录需补资料，不能猜选。"
    else:
        msg+="暂存只对本轮对话有效，原有分歧仍未解决。"
    ctx=dict(s,category=category,mode="cases",offset=offset,size=size,case=None,index=0)
    return _show(d,ctx,v,prefix+msg,total=len(groups),offset=offset,tag=BINS[category])


def _line(d,cat,c,r):
    name=d.source_name(r["doc"])+" · "+location(r["locator"])
    if c["kind"]=="native":
        return name,(r.get("ref") or "器件待核")+" · 焊盘 "+(r.get("pin") or "未标号"),"待核"
    fields=r["fields"]
    value=[r["subject"]]
    if cat=="contexts":
        name=assembly.title(r["scope"])+" · "+name
    if (k:=_field(c)) and k in fields:
        value=[register_review.TITLES.get(k,"字段")+" "+(fields.get(k) or "未填")]
    elif c["kind"]=="equipment":
        value.extend([fields.get("name"),fields.get("model"),fields.get("component_revision")])
    elif c["kind"]=="connection":
        value.extend([fields.get("from_id"),fields.get("from_port"),fields.get("to_id"),fields.get("to_port")])
    else:
        value.extend([fields.get("property"),fields.get("value"),fields.get("unit")])
    return name," · ".join(x for x in value if x) or "此处未填","无效行" if r.get("invalid") else "原行"


def _records(d,s,c,index=0):
    rows=c["citations"]
    size=1 if d.simple else 2 if d.viewport_small else 3
    if not 0<=index<len(rows):
        return d.say("这一侧没有更多原行。")
    visible=rows[index:index+size]
    category=s["category"]
    nodes=[]
    for i,r in enumerate(visible):
        name,label,tag=_line(d,category,c,r)
        nodes.append(node(str(index+i),name,label,tag=tag,tone="warning" if tag!="原行" else ""))
    name,scope,tag=_describe(d,category,c)
    v=cards(name,nodes,note=f"第 {index+1}–{index+len(nodes)} 条，共 {len(rows)} 条")
    v["omitted"]=len(rows)-len(nodes)
    ctx=dict(s,mode="records",case=c,index=index,recordSize=size)
    msg=tag+"。"+scope+"。可按本组第几条原文回查。"+("没有认定同网。" if category=="labels" else "未合并声明。")
    return _show(d,ctx,v,msg,total=len(rows),offset=index,scope=scope,tag=tag)


def _quote(d,s,idx,page=0):
    item=s["case"]
    if not 0<=idx<len(item["citations"]):
        return d.say("这里没有其他原件记录。")
    q=audit.quote(d.lib.issue_reader(d.key),d.w,s["result"],item,idx)
    text=q["text"]
    if not 0<=page<len(text):
        return d.say("这段原文已到边界。")
    where=location(q["locator"])
    v=scene(d.source_name(q["doc"]),kind="quote",note="仅核对这一处原件，未写入")
    v["quote"]=text[page:page+185]
    # A compact view can start in the middle of the original record group.
    # Return to that same group after reading a visible row.
    start=s["index"]
    if not start<=idx<start+s["recordSize"]:
        start=(idx//s["recordSize"])*s["recordSize"]
    ctx=dict(s,mode="quote",selected=idx,index=start,page=page)
    return _show(d,ctx,v,"已重读"+where+"。"+("仅显示可核对的原文片段。" if q["truncated"] else "未修改工程。"),
                 offset=idx,total=len(item["citations"]),position=where,hash=q["sha"][:12],
                 original=dict(doc=q["doc"],sha=q["sha"],locator=q["locator"],offset=page),
                 previous=bool(page),more=page+185<len(text),truncated=q["truncated"])


def _defer(d,s):
    if s["category"]!="questions":
        return d.say("这里只保留各自的依据，没有需要在此选择的分歧。")
    rows=_rows(s,"questions")
    if not rows:
        return d.say("本轮没有等待判断的分歧。")
    item=s["case"] or rows[s["offset"]]
    kept=(*s["deferred"],item["id"])
    return _list(d,dict(s,deferred=kept),"questions",0,"已在本轮搁置这一组，仍未解决。")


def turn(d,q):
    if not d.lib or d.job or d.scan or d.waiting:
        return
    if asked(q) and not (d.view.get("registerReview",{}).get("survey") and q in (
            "只问我剩下的问题","只列需要我判断的","哪些需要我判断","哪些需要我决定")):
        return _start(d)
    if not d.view.get("registerReview",{}).get("survey"):
        return
    s=d.comparison_rows
    require(s and s.get("survey"),"issue.stale","survey missing")
    if re.fullmatch(r"退出核对|退出调查|返回原图|回到工程图|结束调查",q):
        return d.back()
    verify(d,s)
    back=q in ("返回","回去","返回上层","上一级","上一层")
    cat=s["category"]
    mode=s["mode"]
    if re.search(r"不要|不用|先别|不需要|不想",q):
        return d.say("保留当前视图，没有替你选择或处理分歧。")
    if cat=="labels" and len(q)<50 and re.search("合并|断开|同网|一个网|连起来|合用",q) and re.search(
            "为什么|是否|同名|这些|算不算|可以|能否|能不能|吗|[?？]",q):
        return d.say("只有标注相同。每个原生版图都有独立的网络定义和焊盘归属。缺少唯一网络定义时，同网和断路都不能确认。")
    if re.fullmatch("先搁置|搁置|跳过|先跳过|保留待决|暂不判断|先放着|搁置这一组|先保留两种说法|先不决定",q):
        return _defer(d,s)
    if re.fullmatch(r"选择|采用|按.+为准|就用.+|采纳.+|按第.+处理|选第.+|合并这些|确认合并|确认采用|都算一个",q):
        return d.say("这里不能凭选择改变原件结论。请补充能定位到相同对象和工况的依据，再核对。")
    if q in ("清除筛选","返回调查汇总","返回汇总","回到分歧调查","还需要我做什么","只问我剩下的问题","只列需要我判断的","哪些需要我判断","哪些需要我决定"):
        return _list(d,s,"questions")
    for category,words in FILTERS:
        if re.fullmatch(r"(?:查|只|再|想|请|查一下|显示|我要|查看|看|展开|列出|筛选|还有哪些|结果|全部|所有|哪些)*"
                        r"(?:"+words+r")(?:的|项|记录|问题|分歧|还有哪些|有哪些|呢|吧|[？?]){0,4}",q):
            return _list(d,s,category)
    if q in ("返回列表","回到列表","回到分组") or back and mode=="records":
        return _list(d,s,cat,s["offset"])
    if mode=="quote":
        if back or q in ("返回对照","返回记录"):
            return _records(d,s,s["case"],s["index"])
        if q in ("下一页","下一页原文","上一页","上一页原文"):
            return _quote(d,s,s["selected"],s["page"]+(185 if "下" in q else -185))
        if q in ("下一条","上一条","上一份","下一份"):
            return _quote(d,s,s["selected"]+(1 if "下" in q else -1))
    if back:
        return d.back() if cat=="questions" else _list(d,s,"questions")
    from .turns import number,SIMPLE
    if re.fullmatch(r"上一组|下一组|下一页|上一页|继续|恢复信息量|恢复正常|只讲重点|"+SIMPLE,q):
        advance=q in ("上一组","下一组","下一页","上一页","继续")
        if not advance:
            d.simple=q not in ("恢复信息量","恢复正常")
        stride=(1 if "上" not in q else -1) if advance else 0
        def position(start,span):
            return max(0,start-span) if stride<0 and start else start+stride*span
        if mode=="cases":
            return _list(d,s,cat,position(s["offset"],s["size"]))
        return _records(d,s,s["case"],position(s["index"],s["recordSize"]))
    if mode=="cases" and q in ("为什么","依据呢","看依据","查看依据","给我看原件","核实一下","展开这项"):
        rows=_rows(s,cat)
        if s["offset"]<len(rows) and (cat=="questions" or len(rows[s["offset"]:s["offset"]+s["size"]])==1):
            return _records(d,s,rows[s["offset"]])
        return d.say("请说本组第几项，每一项只显示自己的依据。")
    if m:=PICK.fullmatch(q):
        idx=number(m[1])-1
        if mode=="cases":
            groups=_rows(s,cat)[s["offset"]:s["offset"]+s["size"]]
            if 0<=idx<len(groups):
                return _records(d,s,groups[idx])
        elif 0<=idx<min(s["recordSize"],len(s["case"]["citations"])-s["index"]):
            return _quote(d,s,s["index"]+idx)
        return d.say("本组没有这一项，未改看另一组。")
    if re.search("第.{0,6}(条|项|组|份)|原文|原行|表头",q):
        return d.say("请一次只说当前组的一项或一条原文，没有改选其他依据。")
