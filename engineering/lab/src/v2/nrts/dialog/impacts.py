"""Focused questions about one directory preview or one proposed source change."""
from pathlib import PurePosixPath
import re

from .. import refresh
from ..kernel import require
from .board import hit
from .scenes import cards, node

FILTERS=[
    (r"不支持|不识别|不认识|未知格式",{"unsupported"}),
    (r"未变化|没有变化|无变化|未改变|已有资料",{"unchanged"}),
    (r"有变化|变过|改变|变更|已变化|已更新|换过版",{"changed"}),
    (r"丢失|不见|缺失|已移除",{"missing"}),
    (r"重复|相同文件",{"duplicate"}),
    (r"读不了|读取失败|不可读|无法读取|打不开",{"unreadable","rejected"}),
    (r"未授权|越界|拒绝访问|无权|受限",{"blocked"}),
    (r"隔离|跳过|没导入|没加入|没有导入|不能导入|无法导入|不能用|失败|被拒绝|有问题|未纳入|漏了",{"missing","rejected","unreadable","blocked","unsupported"}),
    (r"将加入|可导入|可以导入|能加入|准备导入|要导入|本次导入|可附加|可读取",{"ready"}),
]
STATUS={"ready":"可附加","rejected":"读取被拒","unsupported":"格式不支持","changed":"需另行换版",
        "duplicate":"内容重复","unchanged":"已导入且未变","missing":"不在原位置","unreadable":"无法读取",
        "blocked":"未授权","symlink":"链接已隔离","depth":"层级超限","special":"特殊文件"}
LABELS={"Component":"器件","Pad":"焊盘","Net":"网络","padOnNet":"入网关系",
        "Board":"设计板","NativeDesignMember":"版图"}
KIND={"part":"部件","port":"端口","part_def":"型号定义","attribute":"参数","connection":"关系",
      "constraint":"约束","interface":"接口","package":"范围"}
ERRORS={"source.columns":"表头缺少必要字段","source.size":"超过单文件限制","source.duplicate_key":"字段重复",
        "source.BadZipFile":"文件结构损坏","source.UnicodeDecodeError":"文本编码不能读取",
        "folder.count":"本次新增文件超过上限","source.format":"暂不支持此格式"}


def survey(d,result,q):
    files=result["files"]
    named=[f for f in files if hit(f["path"],q) or hit(PurePosixPath(f["path"]).name,q)]
    filters=[codes for pattern,codes in FILTERS if re.search(pattern,q)]
    if not (named or filters or re.search("哪几份|哪些|明细|文件列表|文件名|资料列表|扫描结果|导入清单|文件清单",q)):
        return
    if not named and re.search(r"\.[a-zA-Z0-9]{2,7}(?![a-zA-Z0-9_])",q):
        return "未在清单中找到该文件",[]
    by_doc={f["doc"]:f["path"] for f in files if f.get("doc")}
    rows=[]
    for i,f in enumerate(named or files):
        s=f["status"]
        if filters and not named and not any(s in codes for codes in filters):
            continue
        p=PurePosixPath(f["path"])
        detail=STATUS.get(s,"当前不可用")
        if s=="duplicate":
            other=by_doc.get(f["sameAs"]) or d.source_name(f["sameAs"])
            detail+=" · 同 "+PurePosixPath(other).name
        elif s=="ready":
            detail+=f" · {f['records']} 条记录"+(f" · {f['issues']} 项待核" if f.get("issues") else "")
        elif f.get("error"):
            detail+=" · "+ERRORS.get(f["error"],"无法验证资料结构")
        rows.append(node(str(i),p.name,detail,tag="" if p.parent.as_posix()=="." else p.parent.as_posix(),
                         tone="warning" if s not in ("ready","unchanged","duplicate") else ""))
    return "本次扫描",rows


def _references(d,job,result,q):
    from ..mating_change import inspect
    from .readings import location
    from .turns import number,ORDINAL
    from .scopes import badge
    from .scenes import scene
    from .board_pairs import SIDES
    if not result.get("matingImpact"):
        return
    active=d.review.get("mating")
    if not re.search("配接|板间|跨板|引脚映射|设计映射|端口对应",q):
        if not active or re.search("正式|对象|直接|间接|依赖|哪些器件|影响范围|换版影响|哪些.*影响",q):
            return
    if re.search("返回汇总|回到汇总|回到预览|返回预览|回到摘要|返回摘要|查看摘要|重新看预览",q):
        d.review.pop("mating",None)
        return
    restored=inspect(d.lib,d.key,d.w,d.state,d.rev,job["doc"],result)
    items=restored["rows"]
    d.review.pop("drill",None)
    page_size=min(3,d.limit)
    offset=0
    if active:
        offset=active["offset"]
        page_size=active["size"]
        if re.search("简单|太多|太复杂|少一点",q):
            page_size=1
        elif re.fullmatch("下一组|上一组|下一页|上一页|继续看|还有呢",q):
            offset+=-page_size if q.startswith("上") else page_size
            if not 0<=offset<len(items):
                return d.say("这个方向没有其他配接端点。仍在换版预览。")
        elif q in ("返回","退回","回到列表","返回列表","返回配接列表"):
            if active["mode"]=="list":
                return turn(d,"返回预览")
        elif not re.search("配接|板间|影响|哪一端|哪端|哪一侧|依据|原行|出处|证据|接线表|为什么|为何|引用|端口|"+ORDINAL,q):
            return
    # A displayed position is local to the group. Never allow an ordinal or
    # a reused connection number to jump to an unrelated scope.
    positions=re.findall(ORDINAL,q)
    requested=re.findall(r"(?<![A-Za-z0-9_-])[a-zA-Z]+[-_]?[0-9]+(?![A-Za-z0-9_-])",q)
    if len(positions)>1 or len(requested)>1:
        return d.say("请一次指定一条配接的一个端点。仍在预览。")
    if positions or requested or re.search("证据|原行|出处|依据|哪一端|哪一侧|哪端",q):
        shown=items[offset:offset+page_size]
        if positions:
            index=number(positions[0])-1
            exact=shown[index:index+1] if 0<=index<len(shown) else []
        elif requested:
            exact=items
        elif active and active.get("item") is not None:
            exact=[items[active["item"]]]
        else:
            exact=shown
        if requested:
            exact=[m for m in exact if m["code"].casefold()==requested[0].casefold()]
        ends={s for s,label in SIDES.items() if label in q}
        if ends:
            exact=[m for m in exact if m["side"] in ends]
        if len(exact)!=1:
            return d.say("没有唯一匹配的端点。请说本组第几项，或说明连接编号和起点、终点。")
        x=exact[0]
        end=SIDES[x["side"]]
        old=x["stage"]=="previous"
        refs=x["citations"]
        pin=x["ref"]["pin_number"] or "待核"
        label=x["ref"]["ref"] or "位号待核"
        rows=[node(x["connection"],x["code"]+" · "+end,x["ownerName"]+" · "+x["portName"],"port"),
              node(x["port"],label+" · "+pin+" 脚","引用"+("旧" if old else "新")+"指纹 "+
                   x["ref"]["design_sha256"][:12],"port",tone="warning")]
        link=refs[0]
        rows.append(node(link["doc"],d.source_name(link["doc"]),location(link["locator"]),
                         tag=str(len(refs))+" 条记录" if len(refs)>1 else "已存引用"))
        d.view=scene(x["code"]+" · 换版涉及的配接",rows,kind="list",
                     note="接线表快照 · "+badge(x["scope"])+" · 整份设计文件仍在预览")
        d.review["mating"]=dict(mode="detail",offset=offset,size=page_size,item=items.index(x))
        status="仍指向旧文件。换版后，不能把该脚的对应沿用到新文件。" if old else "引用新指纹。换版后仍需逐端核对，不能直接判定成立。"
        risk="其他依赖已变化或不可读。" if restored["summary"]["concurrent"] else ""
        return d.say(x["code"]+" 的"+end+status+"配接声明本身保留。"+risk)
    displayed=items[offset:offset+page_size]
    d.review["mating"]=dict(mode="list",offset=offset,size=page_size)
    rows=[]
    for r in displayed:
        detail=r["ownerName"]+" · "+r["portName"]+" · "+badge(r["scope"])
        rows.append(node(r["connection"]+r["side"],r["code"]+" · "+SIDES[r["side"]],detail,"port",
                         tag="指向旧版" if r["stage"]=="previous" else "新版待核",tone="warning"))
    d.view=scene("设计换版涉及的配接",rows,kind="list",omitted=len(items)-len(rows),
                 note=f"第 {offset+1}–{offset+len(rows)} 项，共 {len(items)} 项。接线表快照仍保留。")
    extra="另有依赖文件已变化或无法读取。" if restored["summary"]["concurrent"] else ""
    return d.say(f"{len(items)} 个配接端点需要重查。"+extra+"可问“第一项的依据”或说“返回预览”。整份设计文件尚未换版。")


def handbook_values(d,doc):
    """Use only reconstituted pre-change declarations. They are not installed component ratings."""
    from .. import operating,manuals
    from .handbook import _unit
    b=d.state["bindings"][doc]
    links=[l for l in b["links"] if l.get("origin")=="datasheet"]
    if not links:
        return {},0
    edit,prepared=operating._generated(d.w,d.state,doc,b["sha256"],"datasheet")
    require(d.state["native"].get(edit["file"])==edit["text"],"manual.generated",doc)
    operating._link_hashes(d.state,doc,"datasheet",prepared)
    values={}
    for link in links:
        row=link["fields"]
        scope=" · ".join((row["maker"],row["model"],row["revision"]))
        title=_unit(row)+" · "+manuals.BOUNDS[row["bound"]]+" "+row["value"]+" "+row["unit"]
        values[link["id"]]=(scope,title,manuals.CATEGORIES[row["category"]])
    return values,len(links)


def impacted(d,job,result,q):
    if not re.search("影响|关联|涉及|受牵连|依赖|失效|波及|直[接达]|间接|待复核|待重新核验|哪些对象|哪些器件",q):
        return
    doc=job["doc"]
    require(refresh.read(d.lib,d.key,d.state,doc,current=False)[0]==result["sha"],"source.stale",doc)
    values,_=handbook_values(d,doc)
    paths=refresh.affected(d.state,doc)
    require(len(paths)==result["impact"]["total"],"edit.conflict",d.rev)
    named={}
    for b in d.state["bindings"].values():
        for link in b["links"]:
            uid=link["id"]
            if uid not in paths:
                continue
            if link.get("origin")=="layout" and link["role"] in LABELS:
                name=link["label"] if link["role"]!="padOnNet" else ""
                named[uid]=LABELS[link["role"]]+(" "+name if name else "")
    def title(k):
        e=d.state["items"][k]
        return named.get(k) or (KIND.get(e["kind"],"设计项") if k in d.book.layout_ids else d.book.name(k))
    refs=re.findall(r"(?<![a-z0-9_])([a-zA-Z]{1,6}\d+)(?![a-z0-9_])",q,re.I)
    rows=[]
    for k,via in paths.items():
        if via and "直接" in q and "间接" not in q or not via and "间接" in q and "直接" not in q:
            continue
        if k in values:
            scope,label,kind=values[k]
            if refs and not any(hit(ref,scope+" "+label) for ref in refs):
                continue
            rows.append(node(k,label,scope,tag="旧版 · "+kind,tone="warning"))
            continue
        e=d.state["items"][k]
        name=title(k)
        desc="来自这份资料" if not via else "依赖 "+title(via)
        if via is None and e.get("owner") in paths:
            desc+=" · "+title(e["owner"])
        if refs and not any(hit(ref,name+" "+desc) for ref in refs):
            continue
        rows.append(node(k,name,desc,tag="间接" if via else "直接",tone="warning"))
    return "换版影响",rows


def turn(d,q):
    from .turns import NEXT,PREV,SIMPLE
    if not d.review or re.search("我不|不要|取消|先别|不确认|确认|同意|执行吧|批准|放弃",q):
        return
    job,result=d.review["job"],d.review["result"]
    if job["kind"] not in ("directory","refresh"):
        return
    has=lambda pat:re.search(pat,q,re.I)
    if job["kind"]=="refresh":
        require(refresh.read(d.lib,d.key,d.state,job["doc"],current=False)[0]==result["sha"],"source.stale",job["doc"])
        if reply:=_references(d,job,result,q):
            return reply
        from .register_delta import turn as differences
        if r:=differences(d,q):
            return r
    if has("返回汇总|回到汇总|回到预览|返回预览|回到摘要|返回摘要|查看摘要|重新看预览"):
        from .mutations import describe
        d.review.pop("drill",None)
        title,msg,rows,note,_=describe(d,job,result)
        d.view=cards(title,rows,note=note,limit=d.limit)
        if d.pending:
            d.pending["offset"]=0
        return d.say(msg+("尚未写入。" if d.pending else ""))
    if d.review.get("drill") and (has(NEXT+"|"+PREV+"|"+SIMPLE)):
        title,rows,offset=d.review["drill"]
        if has(SIMPLE):
            d.simple=True
        else:
            offset+=d.limit if has(NEXT) else -d.limit
            if not 0<=offset<len(rows):
                return d.say("这一侧没有更多记录。")
    else:
        group=survey(d,result,q) if job["kind"]=="directory" else impacted(d,job,result,q)
        if not group:
            return
        title,rows=group
        offset=0
    d.review["drill"]=title,rows,offset
    d.review.pop("mating",None)
    if mapped:=result.get("matingImpact"):
        extra=f"另有 {mapped['total']} 个配接端点需要重查。"
        if mapped["concurrent"]:
            extra+="其他依赖已变化或不可读。"
        note=extra+"可问“影响哪些配接”。"
        d.view=cards("正式对象的换版影响",rows,offset=offset,limit=d.limit,note=note)
        return d.say(f"正式对象中有 {len(rows)} 项符合条件。"+note+"仍在预览。")
    d.view=cards(title,rows,offset=offset,limit=d.limit,note="仅筛选展示，原提议未变。" if d.pending else "")
    return d.say(f"{title}中有 {len(rows)} 项符合条件。"+("仍在预览。可继续追问或回到汇总。" if d.pending else ""))
