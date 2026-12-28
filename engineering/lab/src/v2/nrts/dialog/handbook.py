"""A reversible, read-only investigation of declared limits and their exact sources."""
from pathlib import PurePosixPath
import re

from .. import manuals,manual_query,refresh
from ..kernel import Problem,require
from . import analysis,readings
from .scenes import node,cards


ERROR={
    "word.partial":"文档读取不全","missing_scope":"范围不全","unparsed":"表格不完整",
    "invalid_number":"数值不明","dimension_mismatch":"量纲不符","unknown_unit":"单位不明",
    "missing_context":"条件不明","inverted_range":"范围倒置","competing_rows":"同表有多项",
    "conflicting":"同版多份声明不一致","bound_missing":"所问数值未给出",
}
PROOFS={"maker":"厂商声明","model":"型号声明","revision":"文档修订","category":"栏目标题",
        "columns":"表头","data":"参数原行","identity":"设备清单原行"}
PROOF_WORDS={"identity":"器件身份|设备清单|器件型号|厂商和型号|选中.*依据",
             "columns":"表头|列名","category":"栏目|标题|哪类条件",
             "revision":"文档修订|手册版本|版本","maker":"厂商|制造商|厂家","model":"型号"}
RANK=r"第\s*([零一二两三四五六七八九十\d]+)\s*(?:项|条|个|份|行|组)"
SOURCE=r"哪(?:一)?行|依据|出处|引用|证据|原始|原件|原文|原行|表头|栏目标题"
LEAVE=r"取消|放弃|不确认|拒绝|同意|写入|确认|批准|执行|应用|换版|重新导入|改名|删除|新增|撤销"
ADJUST=r"(?:请|再|帮我|麻烦|改为|改看|换成|改成|换个|只|先|就|查|选|看|用|按|我想|的是|要|说的|限制到|是|还是|那|讲|限|关注|的|下|一个|一下| )*"


def _verify(d,ctx):
    require(ctx,"manual.stale","no current lookup")
    info=ctx["request"]
    require(ctx["rev"]==d.rev,"manual.stale","workspace")
    for doc,sha in info["pins"].items():
        require(refresh.read(d.lib,d.key,d.state,doc)[0]==sha,"source.stale",doc)
    if direct:=info["identity"]:
        require(manual_query.identity(d.w,d.state,d.lib,d.key,direct["part"])==direct,
                "manual.stale","target")


def open_result(d,request):
    d.task="C4"
    d.sources=d.gaps=d.paging=None
    d.original=""
    d.steps=d.proofs=[]
    book=manuals.catalog(d.w,d.state,request["pins"])
    require(book["fingerprint"]==request["fingerprint"],"manual.stale","source results")
    ctx=dict(rev=d.rev,narrow=d.viewport_small,book=book,request=request,filters=request["filters"],offset=0,mode="records")
    _verify(d,ctx)
    d.handbook=ctx
    return _show(d,ctx)


def _unit(row):
    label=manuals.CONDITIONS.get(row.get("condition"),row.get("condition") or "工况未明")
    values=manual_query.ALIASES["property"]
    prop=values.get(row.get("property"),row.get("property") or "参数未明")
    return label+" · "+prop


def _explain(row,asked):
    if row["result"]!="parsed":
        if row["result"]=="bound_missing":
            return manuals.BOUNDS[asked]+"未声明。不能用其他数值替代。"
        return ERROR.get(row["result"],"缺少依据")+"，不采作可用限值。"
    terms=[manuals.BOUNDS[b]+v+" "+row["unit"] for b,v in row["values"].items() if not asked or b==asked]
    answer=manuals.CATEGORIES[row["category"]]+"，"+_unit(row)+"，"+"，".join(terms)+"。"
    if row["category"]=="absolute":
        return answer+"绝对额定值不能代替工作范围。"
    if asked=="typical" or set(row["values"])=={"typical"}:
        return answer+"典型值不保证上限或下限。"
    return answer+"实物适用性未知。"


def _entry(d,row):
    name=PurePosixPath(d.source_name(row["doc"])).name
    model=row.get("model","型号不明")
    revision=row.get("revision","修订不明")
    scope=row.get("maker","厂商不明")+" · "+model+" · "+revision
    status=row["result"]
    label=manuals.CATEGORIES.get(row["category"],"类别未明")
    fields=dict(source=name,scope=scope,kind=label,parameter=_unit(row),
                position=readings.location(row["locator"]),hash=row["sha256"][:12],
                values=[dict(label=title,value=row.get("values",{}).get(k)) for k,title in manuals.BOUNDS.items()],
                unit=row.get("unit") or "",status=status,category=row["category"],
                reason=ERROR.get(status,""),comparison=row.get("comparison"))
    warning=status!="parsed" or row["category"]=="absolute"
    card=node(str(row["doc"])+"/"+str(row["index"]),model+" · "+_unit(row),name+" · "+revision,
              tag=fields["reason"] or label,tone="warning" if warning else "")
    return fields,card


def _display(d,ctx,view,message,choices,entries=(),position=""):
    book=ctx["book"]
    info=ctx["request"]
    unknown=sum(sum(n for code,n in rep["counts"].items() if code!="parsed")+rep["blank"]
                for rep in book["reports"].values())
    direct=info.get("identity")
    subject="按手册声明独立核对"
    if direct:
        label=direct.get("layout",{}).get("title") or direct["name"]
        subject=" · ".join(filter(None,[label,direct["reference"],direct["maker"],direct["model"]]))
        if direct["componentRevision"]:
            subject+=" · 部件修订 "+direct["componentRevision"]
    view["manualReview"]=dict(mode=ctx["mode"],declarations=list(entries),
              summary=f"复读 {book['documents']} 份资料，{book['records']} 行",unresolved=unknown,
              position=position,subject=subject,requested=ctx["filters"].get("bound"))
    if direct and (origin:=direct.get("layout")):
        view["manualReview"]["layout"]=dict(title=origin["title"],reference=origin["reference"],
            maker=direct["maker"],model=direct["model"],line=origin["line"],
            materialPosition=readings.location(direct["locator"]),physicalApplicability="unknown")
        choices=[*choices[:3],"回到器件"]
    view["choices"]=[dict(title=say,say=say) for say in choices[:4]]
    d.view=view
    d.handbook=ctx
    d.task="C4"
    return d.say(message)


def _show(d,ctx,pos=0,single=None):
    matches=manuals.filtered(ctx["book"],ctx["filters"])
    if pos<0 or pos and pos>=len(matches):
        return d.say("这侧没有更多声明。")
    size=2 if ctx["narrow"] or d.simple else 3
    page=matches[pos:pos+size]
    rows=[single] if single is not None else page
    if single is None and len(matches)==1:
        single=matches[0]
    mode="entry" if single else "records"
    d.original=""
    d.proofs=[]
    entries=[]
    nodes=[]
    for r in rows:
        entry,n=_entry(d,r)
        entries.append(entry)
        nodes.append(n)
    options=[]
    if single:
        answer=_explain(single,ctx["filters"].get("bound"))
        title=entries[0]["scope"]
        note=entries[0]["source"]+" · "+entries[0]["position"]
        options=["参数原行","表头依据"]
        if ctx["request"]["identity"]:
            options.append("器件身份依据")
        if len(matches)>1:
            options.append("返回声明列表")
        elif ctx["filters"]!=ctx["request"]["filters"]:
            options.append("回到查证结果")
    elif rows:
        note=f"第 {pos+1}–{pos+len(rows)} 条，共 {len(matches)} 条"
        title="手册声明"
        concerns=sum(r["result"]!="parsed" for r in matches)
        if any(r.get("comparison")=="conflicting" for r in matches):
            answer="同一厂商、型号、修订和工况有不一致的声明，不能择一当作限值。"
        elif len({r["category"] for r in matches})>1:
            answer="推荐工作条件和绝对额定值分列。你需要哪一类？"
        elif len({r.get("revision") for r in matches})>1:
            answer="有不同修订的声明。请指定文档修订号，不能默认使用较新版本。"
        else:
            answer="请指定要看的工况或本组第几条。未选定实物。"
        answer=f"查到 {len(matches)} 条。"+(f"其中 {concerns} 条待核。" if concerns else "")+answer
        if pos:
            options.append("上一组")
        if pos+size<len(matches):
            options.append("下一组")
        options.append("看第一条")
    else:
        title="没有符合范围的声明"
        note="没有改用其他型号或工况"
        answer="没有所问组合的原行，不会沿用此前的数值。可以回到查证结果。"
        options=["回到查证结果"]
    view=cards(title,nodes,note=note)
    view["omitted"]=len(matches)-len(nodes)
    return _display(d,dict(ctx,mode=mode,offset=pos,page=page,item=single),view,answer,options,entries)


def _quote(d,ctx,row,role):
    label=PROOFS.get(role)
    if role in ("identity","placement"):
        ref=ctx["request"].get("identity")
        if not ref:
            return d.say("当前是独立的文档查证，没有选定器件身份。")
        if role=="placement":
            if not ref.get("layout"):
                return d.say("当前声明没有绑定版图位号。")
            ref=dict(ref["layout"],nativeRole="designator")
            label="版图位号原行"
        elif ref.get("layout"):
            label="物料表原行"
    else:
        if role not in row["proof"]:
            return d.say("这条声明没有可单独核实的"+PROOFS[role]+"。")
        manuals.read(d.lib,d.key,d.w,d.state,row["doc"])
        ref=dict(doc=row["doc"],sha256=row["sha256"],index=row["proof"][role])
    d.proofs=[ref]
    analysis.reference(d)
    options=["返回这条声明"]
    if row and role!="data":
        options.insert(0,"参数原行")
    if row and role!="columns":
        options.insert(0,"表头依据")
    return _display(d,dict(ctx,mode="quote",item=row,role=role),d.view,
                    "已复读"+label+"。文件指纹 "+ref["sha256"][:12]+"。",options,position=d.view["note"])


def _clear(d,reason):
    d.handbook=None
    d.original=""
    d.proofs=[]
    d.view=cards("已停止查证",[],note="未写入工程。")
    return d.say(reason)


def _same_subject(ctx,q,item):
    # A rank or “show original” is scoped to this investigation, never an
    # instruction to ignore a different part, condition, document or rating.
    text=re.sub(RANK,"",q)
    text=re.sub(r"当前选中(?:器件|设备)?的?依据|器件身份|设备清单|器件型号|厂商和型号|"
                r"文档修订|栏目标题|参数原行|依据|原件|原始|原文|原行|引用|证据|出处|"
                r"指给我看|哪一?行|表头|列名|标题|栏目|哪类条件|原始行|这一条|这条|本条|本组|"
                r"这项|该条|那条|上面|刚才|选中|选|展示|给出|显示|返回|定位|回查|打开|来自|对应|"
                r"出自|取自|依据|声明|能不能|复查|再看|确认下|在哪|看看|手册原行","",text)
    try:
        fields=manual_query.filters(ctx["book"],text)
    except Problem:
        return False
    if re.search(manual_query.SCOPE,q) and not ctx["request"].get("identity"):
        return False
    return not fields or bool(item and all((item.get(k) if k!="bound" else ctx["filters"].get(k))==v
                                           for k,v in fields.items()))


def _refine(d,ctx,q):
    if re.search("重新|另一份|换份|查手册|补读|核对手册|查找|规格书",q):
        return
    text=re.sub("^"+ADJUST,"",q)
    if not re.search(manual_query.REFERENCE,q):
        text=re.sub(r"^(?:那|那么)?(?:这份|该份|这本)?手册(?:里|中|上)的?","",text)
        text=re.sub(r"(?:是多少|呢|吗)[？?]?$","",text)
    if not text:
        return
    matches=ctx["book"]["rows"]
    terms=set(manuals.CATEGORIES.values())|set(manuals.CONDITIONS.values())|set(manuals.BOUNDS.values())
    for options in manual_query.ALIASES.values():
        terms.update(options)
        terms.update(options.values())
    for r in matches:
        terms.update(r.get(k) for k in ("maker","model","property","revision","condition") if r.get(k))
    terms.update(t for variants in manual_query.ALTERNATE.values() for t in variants)
    if text not in terms and not re.fullmatch(r"(?:文档修订号?|厂商|厂家|型号|条件名|参数名|手册版本).{1,110}",text):
        return
    try:
        update=manual_query.filters(ctx["book"],text)
    except Problem:
        return _clear(d,"没有唯一识别这项条件。请按原资料中的拼写重新查手册。")
    if not update:
        return
    obj=ctx["request"].get("identity")
    if obj and any(update.get(k,obj[k])!=obj[k] for k in ("maker","model")):
        return _clear(d,"所问厂商或型号和当前器件的原行不一致。要查其他型号，请单独查手册。")
    current=ctx["item"]
    next_ctx=dict(ctx,filters={**ctx["filters"],**update})
    if current and update.keys()=={"bound"}:
        # A follow-up about a column does not change the selected record.
        exact=[r for r in manuals.filtered(ctx["book"],next_ctx["filters"]) if
               (r["doc"],r["index"])==(current["doc"],current["index"])]
        require(len(exact)==1,"manual.stale","selected declaration")
        return _show(d,next_ctx,ctx["offset"],exact[0])
    return _show(d,next_ctx)


def turn(d,q):
    ctx=d.handbook
    if d.pending or not ctx or not d.view.get("manualReview"):
        return
    if re.search(LEAVE,q):
        return
    if re.search(manual_query.BLOCK,q):
        return _clear(d,"已停止查手册。没有继续补读或写入。")
    direct=ctx["request"].get("identity") or {}
    if direct.get("layout") and re.fullmatch(r"退出(?:查证|手册|补读)|(?:回到|返回)(?:版图)?(?:选中对象|对象|器件|元件|芯片)",q):
        from .component_handbook import restore
        _verify(d,ctx)
        return restore(d,direct)
    if re.fullmatch(r"退出(?:查证|手册|补读)|回到(?:工程|选中对象|对象)|返回对象",q):
        d.handbook=None
        d.proofs=[]
        d.overview(focus=d.focus)
        return d.say("已离开手册查证。没有写入工程。")
    from .turns import NEXT,PREV,SIMPLE,number
    _verify(d,ctx)
    if proof:=re.fullmatch(r"(?:请|帮我)?(?:看|查|复读|核对|回查|打开|查看)?(?:一下)?"
                           r"(版图位号|物料表|器件身份|手册型号|手册修订|手册厂商)的?(?:原行|原文|依据|证据|出处)",q):
        role={"版图位号":"placement","物料表":"identity","器件身份":"identity",
              "手册型号":"model","手册修订":"revision","手册厂商":"maker"}[proof[1]]
        if not ctx["item"] and role not in ("placement","identity"):
            return d.say("请先指定当前组第几条手册声明。")
        if proof[1]=="物料表" and not direct.get("layout"):
            return d.say("当前声明没有绑定版图物料行。")
        return _quote(d,ctx,ctx["item"],role)
    if q in ("回到查证结果","恢复筛选","最初结果","清除筛选"):
        return _show(d,dict(ctx,filters=ctx["request"]["filters"]))
    if q in ("返回声明列表","返回列表","回到声明列表"):
        return _show(d,ctx,ctx["offset"])
    if q in ("返回这条声明","回到限值","回到声明","返回","退回","上一层"):
        if ctx["mode"]=="quote":
            return _show(d,ctx,ctx["offset"],ctx["item"])
        if ctx["mode"]=="entry" and len(ctx["page"])>1:
            return _show(d,ctx,ctx["offset"])
        return _show(d,dict(ctx,filters=ctx["request"]["filters"]))
    if ctx["mode"]=="quote" and re.search(r"上一页|下一页",q):
        old=d.view
        result=analysis.more(d,q,-1 if "上" in q else 1)
        d.view["manualReview"]=old["manualReview"]
        d.view["choices"]=old["choices"]
        return d.payload() if result else None
    if re.search(SIMPLE,q):
        d.simple=True
        return _show(d,ctx,ctx["offset"]//2*2)
    if ctx["item"] and re.fullmatch(r"[上下]一(?:项|条|个|份)(?:声明)?",q):
        values=manuals.filtered(ctx["book"],ctx["filters"])
        pos=values.index(ctx["item"])+(-1 if "上" in q else 1)
        if not 0<=pos<len(values):
            return d.say("没有其他声明。")
        size=2 if ctx["narrow"] or d.simple else 3
        return _show(d,ctx,pos//size*size,values[pos])
    if re.fullmatch(NEXT+"|"+PREV,q):
        step=2 if ctx["narrow"] or d.simple else 3
        return _show(d,ctx,ctx["offset"]+(-step if re.search(PREV,q) else step))
    item=ctx.get("item")
    if picks:=re.findall(RANK,q):
        if len(picks)!=1 or len(picks[0])>5 or not 0<number(picks[0])<=len(ctx["page"]):
            return d.say("请指定当前组的一条声明。")
        item=ctx["page"][number(picks[0])-1]
    source=re.search(SOURCE,q) and not re.search(r"补读|查手册|搜索|检索",q)
    if (source or picks) and not _same_subject(ctx,q,item):
        return _clear(d,"这次的范围和当前声明未能对应。请带上型号和工况重新查手册。")
    if source:
        if not item:
            return d.say("请指定当前组第几条声明，再回查原件。")
        which=next((role for role,pat in PROOF_WORDS.items() if re.search(pat,q)),"data")
        return _quote(d,ctx,item,which)
    if picks:
        return _show(d,ctx,ctx["offset"],item)
    if r:=_refine(d,ctx,q):
        return r
