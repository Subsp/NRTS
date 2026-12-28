"""Resolve a handbook lookup from explicit words or a direct, current item declaration."""
import json
import re

from . import manuals,refresh,registers
from .board_view import _head
from .kernel import Problem,require
from .source_choice import file_hits
from .store import subject_stamp

EXT=r"\.(?:csv|xlsx|pdf|docx|md|txt|pptx|epro2?)(?![a-zA-Z0-9_])"
BLOCK=r"(?:不必|不要|别|取消|不用|禁止|拒绝|先不|停止)(?:再|去|给我)?(?:看|查|读|调查|补读|翻|找)"
SCOPE=r"当前(?:选中)?(?:的)?(?:部件|对象|设备|器件|元件|芯片|传感器|端口|零件|选区)|这(?:个|颗|台|只|块|款|根)(?:器件|元件|芯片|设备|部件|零件|传感器|对象|电机|端口|型号)|它的"
EXPLICIT=r"手册|规格书|规格表|数据表|限值表|datasheet"
REFERENCE=r"(?:别|不)看工况表|只查手册|只看手册|单查手册|独立查"
NARROW=r"(?:那|那么)?(?:手册(?:里|上|中)的?)?(?:推荐工作条件|绝对最大额定值?|典型值)(?:呢|吗)?"
RAW_LABELS={
    "maker":"制造商|厂家|厂商|品牌","model":"器件型号|具体型号|型号|料号","revision":"文档修订号?|手册修订号?|文档版本|手册版本",
    "property":"参数名|参数名称|属性名","condition":"条件名|工况名",
}
ALIASES={
    "property":{**{k:v[0] for k,v in manuals.DIMENSIONS.items() if k!="Force"},
                "Force":"作用力","Pressure":"压力","Flow rate":"流量","Resistance":"电阻",
                "Capacitance":"电容","Torque":"扭矩","Bandwidth":"带宽","Speed":"转速"},
    "condition":{**manuals.CONDITIONS,"continuous":"连续","nominal":"额定工况","transient":"瞬态"},
    "bound":manuals.BOUNDS,
    "category":{"absolute":"绝对最大","operating":"推荐工作"},
}
ALTERNATE={"minimum":("最小值","最低值"),"typical":("典型",),"maximum":("最大值","最高值"),
           "absolute":("绝对最大额定值","绝对最大额定"),"operating":("推荐工作条件","推荐条件","推荐范围","工作范围","推荐值"),"startup":("起动",)}
ID=r"[A-Za-z0-9]+(?:[._/+%-][A-Za-z0-9]+)*"


def recognizes(q):
    if re.search(r"替换资料|换版|更换手册|重新读取文件|手册更新|资料更新|工况表.*补读|匹配手册|查验工况",q):
        return False
    if re.search(r"推荐工作条件|绝对最大额定|典型值|手册(?:里|上|中|有|提到|写)|"+REFERENCE,q):
        return True
    return bool(re.search(EXPLICIT,q,re.I) and re.search(
        r"查|翻|核对|补读|阅读|找|搜|读一下|对照|上限|下限|额定|最大|最小|允许|参数|规格|是多少|哪一份|哪些|多少|适用",q))


def _known(q,value):
    if not value:
        return False
    token=r"[a-zA-Z0-9_./+%-]"
    return bool(re.search(r"(?<!"+token+")"+re.escape(value)+"(?!"+token+")",q))


def placement_name(q,ref):
    # A file, revision or model code that embeds a placement is not a named occurrence.
    if not ref or not re.fullmatch(r"[A-Za-z]+\d[\w.-]*",ref):
        return
    token=r"[a-zA-Z0-9_./+%-]"
    return re.search(r"(?<!"+token+r")(?:位号\s*)?"+re.escape(ref)+"(?!"+token+")",q)


def _longest(matches):
    return {m for m in matches if not any(m!=other and m in other for other in matches)}


def _named(q,labels):
    values=set()
    for hit in re.finditer(r"(?:"+labels+r")\s*(?:为|是|叫|[:：=])?\s*(?:[“「《\x22]([^”」》\x22]{1,110})[”」》\x22]|("+ID+"))",q):
        values.add(hit[1] or hit[2])
    return values


def _one(values):
    require(len(values)<=1,"manual.ambiguous","specify one scope")
    return next(iter(values),None)


# Remove only complete conversational phrases. In particular an unrecognised
# Chinese model, mode, material or property must not default to the selected row.
CONVERSATION=(
    r"请问|麻烦你|帮我|帮忙|能否|能不能|想知道|我想|给我|告诉我|一下|分别|顺便|具体|分别列出|哪些|哪个|哪一份|哪几份|哪份|有没有|是否有|"
    r"读一读|翻一翻|看一看|找一找|查一查|查找|查阅|查看|核对|复核|复读|重读|检索|搜索|对照|比较|说明|列出|查到|查证|补读|补查|补齐|查缺少|缺少的|"
    r"批准的|授权的|当前的|所有的|这份|这本|该份|每份|文件|文档|资料|原件|参数表|声明|规定|限值|参数|数据|数值|厂家|制造商|厂商|品牌|型号|料号|"
    r"文档修订号?|手册修订号?|手册版本|文档版本|条件名|工况名|参数名称?|属性名|值为|给出|标注|写明|注明|提到|允许|范围内|条件下|工况下|限于|"
    r"条件|工况|多少|什么|怎么写|哪里|推荐的|工作条件|阅读|图中|列出|只想|"
    r"[请我可否查读翻找看再在搜先也只仅一用的得了说里从上中下为于是多少给有写呢吗吧呀和与及各最值]"
)


def _leftover(text):
    parts=(REFERENCE,SCOPE,*RAW_LABELS.values(),EXPLICIT,CONVERSATION)
    return re.sub(r"[\s\[\]，,。；;、：“”「」《》：:=?？!！‘’'()\x22（）]+","",
                  re.sub("|".join(parts),"",text,flags=re.I))


def filters(book,q):
    """Resolve labels only within a field. No similar strings, substrings of codes or newest-version ranking."""
    criteria={}
    consumed=[]
    # File names have already been removed. Do not treat a board revision as a manual revision.
    require(not re.search(r"(?<!文档)(?<!手册)(?:版本|板版|构型|实物修订)\s*[为是]?\s*"+ID,q),
            "manual.context","part version is not document revision")
    fields={k:{r[k] for r in book["rows"] if r.get(k)} for k in ("maker","model","revision","property","condition")}
    for key in ("maker","model","revision"):
        named=_named(q,RAW_LABELS[key])
        known={term for term in fields[key] if _known(q,term) and (len(term)>=2 or term in named)}
        if key=="revision" and not named:
            known={s for s in known if re.fullmatch(r"[A-Za-z]+\d+(?:\.\d+)?",s) and s not in fields["model"]}
        values=named|_longest(known)
        if not values and re.search(r"(?:"+RAW_LABELS[key]+r")\s*(?:是|为|叫|[:：=]|[「“《])",q):
            raise Problem("manual.unknown",key)
        if value:=_one(values):
            criteria[key]=value
            consumed.append(value)
    text=q
    for name in sorted(consumed,key=len,reverse=True):
        text=text.replace(name," ")
    for key in ("property","condition","bound","category"):
        options=fields.get(key,set())
        named=_named(q,RAW_LABELS[key]) if key in RAW_LABELS else set()
        matches={word:word for word in options if _known(text,word)}
        for eng,zh in ALIASES[key].items():
            for term in (zh,eng,*ALTERNATE.get(eng,())):
                if not _known(text,term):
                    continue
                alternatives={w for w in options if w.casefold() in (zh,eng.casefold())}
                if term in options:
                    match=term
                elif len(alternatives)>1:
                    raise Problem("manual.ambiguous",key)
                else:
                    match=next(iter(alternatives),eng)
                matches[term]=match
        words=_longest(matches)
        if value:=_one(named|{matches[w] for w in words}):
            criteria[key]=value
        for word in sorted(words|named,key=len,reverse=True):
            text=text.replace(word," ")
    require(not _leftover(text),"manual.unknown","unknown qualifier")
    return manuals.validate(criteria)


def identity(w,state,lib,key,uid):
    """Resolve a part or its port owner. A manufacturer and model must co-occur on a single source row."""
    item=state["items"].get(uid,{})
    if item.get("kind")=="port":
        uid=item["owner"]
        item=state["items"].get(uid,{})
    require(item.get("kind")=="part","manual.selection","no selected part")
    from .assembly import support_changes
    stale=support_changes(w,state,structural=True)
    readings={}
    declared=[]
    for doc,b in state["bindings"].items():
        for link in b["links"]:
            if link["id"]!=uid or link.get("origin") not in ("schedule","materials","layout_schedule"):
                continue
            require(link.get("subject")==subject_stamp(state["items"],uid),"manual.selection","subject")
            if doc not in readings:
                sha,data=refresh.read(lib,key,state,doc)
                parsed=registers.replay(data,b["ext"],doc)
                require(parsed==list(w.source_rows(state["sources"][doc])),"manual.snapshot",doc)
                readings[doc]=parsed
            i=link["index"]
            rows=readings[doc]
            require(type(i) is int and 0<=i<len(rows) and rows[i]["locator"]==link["locator"] and
                    link["quote"] in rows[i]["text"],"manual.selection","unavailable proof")
            if link["origin"]=="schedule":
                require(link["group"] not in stale and link.get("role")=="PartUsage"
                        and rows[i].get("table")=="equipment","manual.selection","revoked identity")
                for dep,pin in link["depends"].items():
                    require(refresh.read(lib,key,state,dep)[0]==pin,"source.stale",dep)
                record=rows[i]["fields"]
                model=link.get("model")
                require(record["object_id"]==link["externalId"],"manual.selection","scope")
            else:
                record=json.loads(rows[i]["text"])
                model=link.get("fields",{}).get("model")
                if link["origin"]=="layout_schedule":
                    require(refresh.read(lib,key,state,link["designSource"])[0]==link["designHash"],
                            "manual.selection","no design pin")
            if not model or not record.get("manufacturer"):
                continue
            require(model==record.get("model"),"manual.selection","model")
            extra={}
            if link["origin"]=="layout_schedule":
                from .manual_component import origin
                extra["layout"]=origin(w,state,lib,key,uid,link)
            declared.append(dict(doc=doc,sha256=b["sha256"],index=i,locator=link["locator"],part=uid,**extra,
                             name=item["name"],maker=record["manufacturer"],model=model,
                             reference=record.get("object_id") or record.get("ref"),
                             system=record.get("system") or record.get("board"),
                             systemRevision=record.get("revision") or record.get("version"),
                             componentRevision=record.get("component_revision")))
    require(len({(c["maker"],c["model"]) for c in declared})==1,"manual.selection","one complete source row required")
    require(len(declared)==1 or not any("layout" in e for e in declared),
            "manual.selection","multiple material identities")
    return declared[0]


def _sources(session,state,query):
    from .agent_sources import names_for
    names={d:n for d,n in names_for(session,state) if state["bindings"][d]["ext"] in manuals.TYPES}
    hits=file_hits(names,query)
    request=query.replace("\\","/")
    for d in sorted(hits,key=lambda d:-len(names[d])):
        for name in (names[d],names[d].rsplit("/",1)[-1]):
            request=re.sub(re.escape(name)," ",request,flags=re.I)
    require(not re.search(EXT,request,re.I),"manual.filename","unrecognized file")
    require(not hits or len(hits)==1,"manual.filename","multiple or ambiguous files")
    return {d:state["bindings"][d]["sha256"] for d in (hits or names)},request


def lookup(session,state,query):
    require(session.lib,"assistant.library","authorized project required")
    require(not re.search(BLOCK,query),"manual.cancelled","negative request")
    pins,text=_sources(session,state,query)
    require(pins,"manual.empty","no approved documents")
    direct=None
    uid=session.claim["target"]["id"]
    occurrence=None
    implicit=False
    if not re.search(REFERENCE,text) and not _named(text,RAW_LABELS["model"]):
        labels=(link["fields"]["ref"] for b in state["bindings"].values() for link in b["links"]
                if link["id"]==uid and link.get("origin")=="layout_schedule")
        for label in labels:
            implicit=bool(re.fullmatch(NARROW,text))
            if occurrence:=placement_name(text,label):
                break
    if re.search(SCOPE,text) or occurrence or implicit:
        with session.tool("manual_identity"):
            direct=identity(session.w,state,session.lib,session.key,uid)
            if occurrence:
                require(direct.get("layout") and direct["reference"]==label,
                        "manual.selection","named position")
                text=text[:occurrence.start()]+" "+text[occurrence.end():]
    with session.tool("manual_reopen"):
        book=manuals.catalog(session.w,state,pins,lib=session.lib,key=session.key,check=session.check)
    with session.tool("manual_compare"):
        requested=filters(book,text)
        if direct:
            for key in ("maker","model"):
                require(requested.get(key,direct[key])==direct[key],"manual.selection","mismatched target")
                requested[key]=direct[key]
        result=manuals.filtered(book,requested)
    _head(session.w,session.base)
    if not result:
        return dict(text="所问范围没有对应的可读声明。请核实型号、厂商、文档修订和工况。未用相邻型号代替。",outcome="unknown")
    descriptor=dict(pins=pins,fingerprint=book["fingerprint"],filters=requested,identity=direct,
                    records=book["records"],documents=book["documents"],matches=len(result))
    evidence=[]
    if direct:
        evidence.append({k:direct[k] for k in ("doc","index","locator","sha256")})
        if layout:=direct.get("layout"):
            evidence.append({k:layout[k] for k in ("doc","index","locator","sha256")})
    row=result[0]
    clear=len(result)==1 and row["result"]=="parsed"
    message=f"已回查 {len(pins)} 份资料，找到 {len(result)} 条手册声明。"
    if len(result)==1:
        for role,index in row["proof"].items():
            raw,=session.w.source_rows(state["sources"][row["doc"]],index)
            evidence.append(dict(doc=row["doc"],index=index,locator=raw["locator"],sha256=row["sha256"],role=role))
    if clear:
        message+=manuals.CATEGORIES[row["category"]]+"，"+row["property"]+" · "+row["condition"]+"。"
        message+="、".join(manuals.BOUNDS[k]+v+" "+row["unit"] for k,v in row["values"].items())+"。"
    else:
        message+="不能据此选定唯一限值。"
    return dict(text=message+"仅是文档声明，实物适用性未知。",outcome="suggestion" if clear else "unknown",
                work=dict(manual=descriptor,citations=evidence))
