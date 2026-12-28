"""Resolve a board question from the project without assuming a unique reference.

Only the local session keeps the question and the lookup results. A choice narrows
the current scope. It cannot grant access to a file or choose an edit target.
"""
from collections import Counter
from pathlib import PurePosixPath
import re

from .. import layout_finder
from ..kernel import require
from . import board_review as review,designs,net_review
from .board import Board
from .placements import _reader
from .scenes import cards,node

LIST=(r"(?:哪(?:一|几|些)?(?:张|个|块|份)?|什么)(?:版图|电路板|板上|板子|设计文件)|哪(?:一|几)?块板|"
      r"位号.{1,24}在哪些图|(?:查找|找出|列出|查看).{1,28}(?:所在|含有|带有|包含|含).{0,20}版图")
BLOCK=net_review.IGNORE+r"|别查|切勿|不查|不用|取消|怎么办|怎么查|示例|原理图|接线表|线束|物料表|正式端口|系统端口|手册|跨板|跨图|不同版图|不同板|方案|工况|功率|电压上限"
AGAIN=r"(?:请|帮我)?(?:返回|回到|退回|重选|重新选|再选|换|回看)(?:刚才的|之前的|其他|另一个)?(?:选图|版图列表|图纸列表|图纸选择|版图选择|选版图|位号结果|查找结果|设计文件列表)"
ORDINAL=r"(?:这组|本组)?第\s*([一二三四五六七八九十两0-9]{1,4})\s*(份|项|张|幅|个)"
LINE=r"(?:原件)?第?\s*(\d{1,9})\s*行"
# Require an identifiable designator for project-wide lookup. Other disciplines
# retain their own route grammar, even in a mixed project.
REF=r"[a-zA-Z]+[0-9]+[a-zA-Z0-9_-]*"
MEMBER=r"PCB[0-9][a-zA-Z0-9_.-]*"


def _aliases(d,doc):
    path=d.source_name(doc)
    base=PurePosixPath(path).name
    stem=PurePosixPath(base).stem
    alias=re.sub(r"_\d{4}-\d{2}-\d{2}(?:[ _].*)?$","",stem).removeprefix("ProPrj_")
    return sorted({v for v in (path,base,stem,alias) if v},key=len,reverse=True)


def _pattern(term):
    return review.WORD+re.escape(term)+r"(?![a-zA-Z0-9_$#+.μµΩ/-])"


def _documents(d,text):
    # Match whole names only. Ignore short names contained solely in a longer match.
    matches=[]
    for doc in designs.design_files(d):
        for name in _aliases(d,doc):
            if re.fullmatch(REF,name) and not re.search(
                    r"(?:设计文件|文件)\s*"+_pattern(name)+"|"+_pattern(name)+r"\s*(?:文件|的版图)",text,re.I):
                continue
            for m in re.finditer(_pattern(name),text,re.I):
                matches.append((m.start(),m.end(),doc))
    if not matches:
        return [],text
    kept=[x for x in matches if not any(a<=x[0] and b>=x[1] and b-a>x[1]-x[0] for a,b,_ in matches)]
    for a,b in sorted({(a,b) for a,b,_ in kept},reverse=True):
        text=text[:a]+" "+text[b:]
    return sorted({v[2] for v in kept}),text


def _start(d,q,listing):
    from . import previews
    docs,question=_documents(d,q)
    if len(docs)>1:
        return d.say("设计名称对应多份文件。请带上含版本的完整文件名再问，未自动选择。")
    doc=docs[0] if docs else None
    names=[word for word in re.findall(review.TOKEN,question) if re.fullmatch(MEMBER,word,re.I)]
    if len(names)>1:
        return d.say("一次只能逐段核对同一张版图。请指定一个图名。")
    name=names[0] if names else None
    if name:
        question=re.sub(_pattern(name)," ",question,flags=re.I)
    bare=net_review.QUALIFIED.sub(lambda m:m[1]+" ",question)
    # Unknown file qualifiers must not silently broaden a question. In
    # particular a Chinese file/board name need not contain a Latin token.
    region=re.search(r"(?:^|在|按|从|只查|使用|核对|限定在|限定到)\s*([\u4e00-\u9fff]{1,28}?)(?:的版图|的文件|文件里|版图中|中查|上查|里查|里面查)",bare)
    if region and not re.fullmatch(r"(?:在|从|请|请问|帮我|查找|所有|全部|哪一张|哪几张|哪些|哪个|工程|当前工程|整个工程|工程目录|资料|整个|授权|已附加|已经附加|已读取|现有|设计|已导入|里|中|的)+",region[1]):
        return d.say("没有核实指定的文件或图名。请使用含版本的文件名，未扩大查找范围。")
    words=re.findall(review.TOKEN,bare)
    if not words:
        return
    if not any(re.fullmatch(REF,t) for t in words):
        return
    if not all(re.fullmatch(REF,t) for t in words):
        return d.say("文件、版图或位号没有完整匹配。请给出准确的名称，未在其他文件中代查。")
    if len(words)>2 or len({w.casefold() for w in words})!=len(words):
        return d.say("请给出一个或两个不同的器件位号。未按先后次序猜测端点。")
    if not listing:
        if not doc and not name and not net_review.QUALIFIED.search(question) and not re.search(
                net_review.SIDES+"|"+net_review.INTERNAL+"|位号|版图|板内|焊盘|引脚|管脚|电路板",question):
            # An existing system route keeps its identity in a mixed project.
            if any(d.book.find(question,("part","port"))):
                return
        if len(words)==1 and not re.search(net_review.SIDES+"|"+net_review.INTERNAL,question):
            return
        if len(words)==2 and re.search(net_review.SIDES,question) and not re.search(net_review.ROUTE,question):
            return d.say("要分别看两个器件的两端，请先说一个位号。要查它们之间的路径，可以说“逐段核对”。")
    if d.pcb:
        d.last_design=d.pcb.design
        d.pcb=None
    else:
        d.remember()
    d.layout_search=d.member_doc=d.design_port=d.placement=d.paging=d.last_route=d.study=None
    d.menu,d.steps=[],[]
    review.clear(d)
    d.task="C1"
    return previews.start(d,dict(kind="layout_find",base=d.rev,refs=words,source=doc,
                          sha=d.state["bindings"][doc]["sha256"] if doc else None,
                          member_name=name,question=question,listing=listing))


def run(reader,w,job,cancelled=None,progress=None):
    if job.get("inventory"):
        from .inventory_review import run as inspect
        return inspect(reader,w,job,cancelled,progress)
    return layout_finder.find(reader,w,job["base"],job["refs"],source=job["source"],sha=job["sha"],
                              member_name=job["member_name"],cancelled=cancelled,
                              progress=progress,all_results=True)


def verify(d,ctx):
    require(ctx and ctx["job"]["base"]==d.rev,"edit.conflict",d.rev)
    layout_finder.verify(_reader(d),d.w,ctx["result"])


def _options(ctx):
    rows=ctx["result"]["rows"]
    if ctx["doc"]:
        return [x for x in rows if x["doc"]==ctx["doc"]]
    return list(dict.fromkeys(x["doc"] for x in rows))


def _label(d,doc):
    path=PurePosixPath(d.source_name(doc))
    name=path.name
    if sum(1 for s in designs.design_files(d).values() if s.casefold()==name.casefold())>1:
        name=path.as_posix()
    return name if len(name)<68 else name[:30]+"…"+name[-31:]


def _show(d,ctx,message=None):
    opt=_options(ctx)
    data=ctx["result"]
    refs="、".join(data["refs"])
    off=ctx["offset"]
    size=ctx["size"]
    docs=Counter(r["doc"] for r in data["rows"])
    if ctx["doc"]:
        rows=[]
        for v in opt:
            scope=("归属 "+v["parentName"] if v["parentName"] else "所属板待查")
            place=f" · 原件第 {v['line']} 行" if v["line"] else " · 旧格式"
            mark="位号重复" if not v["uniqueWithinLayout"] else ""
            rows.append(node(v["member"],v["name"],scope+place,tag=mark,
                             tone="warning" if mark or not v["parent"] else ""))
        title=refs+" · "+_label(d,ctx["doc"])
        ask=f"找到 {len(opt)} 张版图。请说图名或这组的第几张。"
    else:
        rows=[]
        for doc in opt:
            missing=any(not x["uniqueWithinLayout"] for x in data["rows"] if x["doc"]==doc)
            legacy=d.state["bindings"][doc]["ext"]==".epro"
            tags=[text for on,text in ((missing,"含重名位号"),(legacy,"旧格式")) if on]
            rows.append(node(doc,_label(d,doc),f"{docs[doc]} 张版图",tag=" · ".join(tags),
                             tone="warning" if tags else ""))
        title=refs+" · 先选设计文件"
        ask=f"在 {len(opt)} 份文件的 {data['total']} 张版图中找到。请说文件名或这组的第几份。"
    if not rows:
        rows=[node(term,term,f"{count} 张版图有该位号") for term,count in zip(data["refs"],data["counts"])]
        scanned=data["layouts"]
        title="没有找到匹配的版图"
        ask=(f"已核对 {scanned} 张版图，未在同一张图上找到这两个位号。没有跨板拼接。"
             if len(data["refs"])==2 else f"核对了 {scanned} 张版图，没有这个确切位号。")
        if not scanned:
            ask="没有符合范围的版图，请核对图名或已附加的设计文件。"
    d.layout_search=ctx
    d.task="C1"
    review.clear(d)
    d.view=cards(title,rows,limit=size,offset=off,note="位号仅用于定位")
    d.view["layoutChoice"]=dict(level="empty" if not opt else ("members" if ctx["doc"] else "files"),
                                total=data["total"],files=len(docs),offset=off,options=len(opt),size=size,
                                scanned=data["layouts"],refs=data["refs"],
                                source=_label(d,ctx["doc"]) if ctx["doc"] else None,
                                scope="同图查找" if len(data["refs"])==2 else "位号查找")
    d.view["choices"]=[dict(title=text,say=text) for usable,text in (
        (off>0,"上一组"),(off+size<len(opt),"下一组"),(True,"返回")) if usable]
    return d.say(message or ask+("也可以说“下一组”。" if off+size<len(opt) else ""))


def restore(d,ctx):
    if ctx["job"].get("inventory"):
        from .inventory_review import restore as inventory_restore
        return inventory_restore(d,ctx)
    verify(d,ctx)
    d.pcb=d.member_doc=d.design_port=d.paging=d.placement=None
    return _show(d,ctx)


def _open(d,ctx,row):
    # Re-open exactly the chosen snapshot, then check all selected identities
    # against the independently derived board projection before answering.
    board=Board(d,{k:row[k] for k in ("doc","sha","member")})
    refs=[]
    for item in row["occurrences"]:
        matches=board.refs.get(item["query"].casefold(),[])
        require(len(matches)==item["count"] and (not item["unique"] or matches==[item["unique"]["id"]]),
                "placement.snapshot","board no longer matches the locator")
        refs.append(matches)
    board.check()
    board.from_search=ctx
    d.pcb=board
    d.layout_search=d.design_port=d.member_doc=d.placement=None
    for matches in refs:
        if len(matches)!=1:
            return board.duplicates(matches,ctx["job"]["question"])
    if not ctx["job"]["listing"]:
        response=net_review.turn(board,ctx["job"]["question"])
        board.history.clear()
        if response:
            return response
    if len(refs)==1:
        return board.component(refs[0][0])
    return board.pair(refs[0][0],refs[1][0])


def present(d,job,result):
    if job.get("inventory"):
        from .inventory_review import present as inventory_present
        return inventory_present(d,job,result)
    docs={v["doc"] for v in result["rows"]}
    result["rows"].sort(key=lambda r:(d.source_name(r["doc"]).casefold(),r["archive"],r["line"] or 0,r["member"]))
    ctx=dict(job=job,result=result,doc=next(iter(docs)) if len(docs)==1 else None,
             offset=0,size=2 if d.viewport_small or d.simple else 3)
    verify(d,ctx)
    if result["total"]==1 and not job["listing"] and result["rows"][0]["uniqueWithinLayout"]:
        return _open(d,ctx,result["rows"][0])
    return _show(d,ctx)


def _choose(d,ctx,q):
    from .turns import number
    opt=_options(ctx)
    if not opt:
        return
    docs,text=_documents(d,q)
    ordinal=re.search(ORDINAL,text)
    line=re.search(LINE,text)
    if ordinal:
        text=re.sub(ORDINAL," ",text)
    if line:
        text=re.sub(LINE," ",text)
    selected=[r for r in ctx["result"]["rows"] if not ctx["doc"] or r["doc"]==ctx["doc"]]
    names={r["name"] for r in selected if re.search(_pattern(r["name"]),text,re.I)}
    for name in sorted(names,key=len,reverse=True):
        text=re.sub(_pattern(name)," ",text,flags=re.I)
    rest=re.sub(r"(?:请|就|先|帮我|麻烦|选择|打开|我要|我想|切到|换成|核对|检查|查询|查看|用|看|选|继续|查|对照|那个|里面|那张|这张|那份|文件|设计|版图|图纸|里的|上|在|的|吧|里|中|[，,：:“”\s])+","",text)
    if rest:
        if not (ordinal or line or re.fullmatch(review.TOKEN,rest)):
            return
        return _show(d,ctx,"没有完整匹配，请说这组里的文件名、图名或序号。")
    if not (docs or names or ordinal or line):
        return
    if len(docs)>1 or len(names)>1 or len(re.findall(ORDINAL,q))>1 or len(re.findall(LINE,q))>1:
        return _show(d,ctx,"这些条件对应多项，请指定一份文件和一张图。")
    if docs:
        selected=[r for r in selected if r["doc"] in docs]
    if names:
        selected=[r for r in selected if r["name"] in names]
    if line:
        selected=[r for r in selected if r["line"]==int(line[1])]
    if ordinal:
        pos=number(ordinal[1])-1
        if (not 0<=pos<len(d.view["nodes"]) or
                (ordinal[2] in ("张","幅") and not ctx["doc"]) or (ordinal[2]=="份" and ctx["doc"])):
            return _show(d,ctx,"请按当前这组的文件或版图选择。没有自动打开其他项。")
        uid=d.view["nodes"][pos]["id"]
        selected=[r for r in selected if r["member" if ctx["doc"] else "doc"]==uid]
    if not selected:
        return _show(d,ctx,"名称、所属文件、行号或位置不符，未换到其他版图。")
    if len(selected)==1:
        return _open(d,ctx,selected[0])
    if not ctx["doc"] and len({r["doc"] for r in selected})==1:
        return _show(d,dict(ctx,doc=selected[0]["doc"],offset=0,file_offset=ctx["offset"]))
    return _show(d,ctx,"仍有多张匹配的版图，请说明文件名、原件行号或这一组的序号。")


def turn(d,q):
    if d.pcb and d.pcb.from_search and re.fullmatch(AGAIN,q):
        return restore(d,d.pcb.from_search)
    listing=bool(re.search(LIST,q))
    if ((listing or (not d.pcb and net_review.starts(q))) and not re.search(BLOCK,q)
            and designs.design_files(d)):
        if response:=_start(d,q,listing):
            return response
    if d.pcb or not d.view.get("layoutChoice") or d.view["layoutChoice"]["level"]=="inventory":
        return
    ctx=d.layout_search
    verify(d,ctx)
    if re.fullmatch(r"(?:请|再|看|查看|翻到|换到|回到|继续看|还有)*(下|上)(?:一)?(?:页|组)|继续|还有呢|更多",q):
        pos=ctx["offset"]+(-1 if "上" in q else 1)*ctx["size"]
        if not 0<=pos<len(_options(ctx)):
            return _show(d,ctx,"这个方向没有其他分组。")
        return _show(d,dict(ctx,offset=pos))
    from .turns import SIMPLE
    if re.search(SIMPLE+r"|简化|简单一点",q):
        d.simple=True
        return _show(d,dict(ctx,offset=0,size=max(1,ctx["size"]-1)))
    if re.fullmatch(r"恢复信息量|多一点|恢复正常|恢复默认",q):
        d.simple=False
        return _show(d,dict(ctx,offset=0,size=2 if d.viewport_small else 3))
    if re.fullmatch(AGAIN+r"|返回|上一层|返回上层|回到上层|回到文件列表|退回|上一级",q):
        if ctx["doc"] and len({r["doc"] for r in ctx["result"]["rows"]})>1:
            return _show(d,dict(ctx,doc=None,offset=ctx.get("file_offset",0)))
        return d.back()
    return _choose(d,ctx,q)
