"""Navigate actual document tables by speech or the same coordinate-based intents."""
import re

from .. import agent_sources, document_tables as tables, refresh
from ..kernel import require
from ..source_choice import file_hits
from .scenes import cards, compact, node, scene

WARNING={"hidden":"隐藏页","merged":"合并位置不补值","partial":"有内容未读","link":"链接未打开",
         "layout":"列数不一致","markup":"列边界不确定","illustrative":"示例或草稿",
         "header_missing":"缺少首行","values_only":"仅工作表值","formula":"公式未求值","unavailable":"只可查原行"}
STATUS={"text":"原件文字","empty":"空白","partial":"内容不全","merged":"合并位置",
        "unread":"未读位置","link":"链接文字","formula":"公式原文"}
NUM=r"([零一二三四五六七八九十两\d]+)"
FILE=r"\.(?:pptx|docx|md|csv|xlsx)(?![a-zA-Z0-9_./-])"
REFERENCE=r"表头|同一张表|所在的?表格|原表(?:中|格|$)|引用对应的表"
ROOT=r"(?:演示文稿|幻灯片|演示文件|文档|资料|手册|文稿|文件|演示稿|文档目录|word|pptx?|markdown|工作簿|表格文档).{0,22}(?:表格|哪些表|几张表|张表|所有表|表头)|(?:表格|表头).{0,12}(?:目录|清单|哪些|几个|有多少|列表)|^(?:请|帮我|请帮我)?(?:列出|看看|看|查看|浏览|查询|展开|打开|读|显示|读一下)?(?:全部|所有|当前|所有的|可读的|有哪些|还有哪些)?表格$"
WRITE=r"写入|更新|修改|改成|改为|覆盖|替换|换版|删除|创建|加入|批准|应用到|补读|建模|导入|建立|提取成|移除|插入|合并到"
PAGE=r"第\s*"+NUM+r"\s*页"
EXACT_TABLE=r"(?:^|[页的中\s，,]|查|看|开)表\s*"+NUM+r"(?![\d一二三四五六七八九十])"
PICK=r"第\s*"+NUM+r"\s*(?:个|张|份|项|条|处|本|个文件|个结果)"
ROW=r"第?\s*"+NUM+r"\s*行"
COL=r"第?\s*"+NUM+r"\s*列"
MAX_DOCS=48
MAX_TABLES=1024
READ_PAGE=180


def trigger(q):
    return (not re.search(WRITE,q) and
            (re.search(ROOT,q,re.I) or re.search(REFERENCE,q) or
             re.search(FILE,q,re.I) and re.search("表格|张表|表头|第.{1,5}页|第.{1,5}行|表 *[1-9]",q)))


def ordinal(pattern,q):
    from .turns import number
    if match:=re.search(pattern,q):
        s=match[1]
        require(len(s)<8 and s.count("十")<=1,"table.position","index")
        value=number(s)
        require(value>0,"table.position","one-based number")
        return value


def place(loc):
    if "page" in loc:
        return f"第 {loc['page']} 页 · 表 {loc['table']}"+(" · 隐藏页" if loc.get("hidden") else "")
    if "line" in loc:
        return f"起始第 {loc['line']} 行"
    if "sheet" in loc:
        return loc["sheet"] if loc["sheet"]!="CSV" else "原表"
    return f"表 {loc['table']}"


def warning(group):
    return " · ".join(WARNING[k] for k in group if k in WARNING)


def _limit(d):
    return min(4,d.limit)


def _fresh(d,file):
    b=d.state["bindings"].get(file["doc"])
    require(b and b.get("sha256")==file["sha"],"source.stale",file["doc"])
    sha,_=refresh.read(d.lib,d.key,d.state,file["doc"])
    require(sha==file["sha"],"source.stale",file["doc"])


def _read(d,file):
    return tables.load(d.w,d.state,file["doc"],file["sha"],lib=d.lib,key=d.key)


def _grid(d,scope):
    file=scope["file"]
    bound=scope["entry"]
    loc=bound["locator"]
    grid=tables.pick(_read(d,file),loc["table"],loc.get("page",0))
    require(bound==grid.summary(),"source.locator","table changed")
    return grid


def restore(d,scope):
    if scope["mode"]=="files":
        for f in scope["files"][scope["offset"]:scope["offset"]+scope["shown"]]:
            _fresh(d,f)
    else:
        _fresh(d,scope["file"])


def _show(d,scope,view,panel,message):
    d.grid_scope=scope
    d.task="C3"
    d.view=view
    d.view["gridReview"]=dict(mode=scope["mode"],**panel)
    d.paging=None
    d.proofs=[]
    d.steps=[]
    d.original=""
    d.menu=[]
    d.sources=d.scope_menu=d.choice=d.gaps=None
    return d.say(message)


def _list(d,scope,mode,values,offset=0):
    if offset<0 or (offset and offset>=len(values)):
        return d.say("这侧没有其他分组。")
    shown=values[offset:offset+_limit(d)]
    s=dict(scope,mode=mode,offset=offset,shown=len(shown))
    panel=dict(total=len(values),offset=offset,shown=len(shown))
    if mode=="files":
        for f in shown:
            _fresh(d,f)
        rows=[node(f["doc"],f["name"],f"{len(f['tables'])} 张可定位表格",
                   tag="含待查" if f["flags"] else "") for f in shown]
        title="含表格的资料" if all(f["tables"] for f in values) else "资料表格目录"
        count=sum(len(f["tables"]) for f in values)
        message=f"已核对 {len(values)} 份资料，定位到 {count} 张表。请按文件名或当前组的顺序选资料。"
    elif mode=="tables":
        file=s["file"]
        _fresh(d,file)
        rows=[node(str(i),place(x["locator"]),f"{x['rows']} 行 · {x['columns']} 列",
                   tag=warning(x["warnings"]) or ("有表头" if x["explicitHeader"] else "原始行列"))
              for i,x in enumerate(shown)]
        title=file["name"]
        message=f"当前范围有 {len(values)} 张表。可指定本组第几张，或说页码和表号。"
        panel.update(name=title,hash=file["sha"][:12])
    else:
        grid=_grid(d,s)
        rows=[]
        for r,c in shown:
            val=grid.read(r,c)
            rows.append(node(f"{r}/{c}",f"第 {r} 行 · 第 {c} 列",val["text"],tag=STATUS[val["status"]]))
        title=f"表内查找 · {scope['term']}"
        message=f"本表有 {len(values)} 处包含这段文字。请指定本组第几处查看原文。"
        panel.update(name=s["file"]["name"],hash=s["file"]["sha"][:12])
    if not values:
        message="这张表中没有找到这段原文。" if mode=="matches" else "本次没有定位到可读表格。不会按附近文字推断行列。"
    view=cards(title,rows,note="只读 · 不代表适用性",limit=_limit(d))
    view["omitted"]=len(values)-len(rows)
    view["note"]=f"第 {offset+1}–{offset+len(shown)} 项，共 {len(values)} 项" if values else "没有可显示的记录"
    return _show(d,s,view,panel,message)


def _entries(d,s,f,page=None):
    _fresh(d,f)
    data=[g for g in f["tables"] if page is None or g["locator"].get("page")==page]
    return dict(s,file=f,entries=data,table_offset=0,page=page)


def _sizes(d):
    return (3,2) if d.simple else (4,3) if d.small else (5,4)


def _screen(d,s,r,c,*,grid=None,mark=None,one=False,single=False):
    grid=grid or _grid(d,s)
    if "unavailable" in grid.warnings:
        return d.say("这张表的行列边界有歧义。请直接搜索原文，未把错位片段当作单元格。")
    height,width=_sizes(d)
    if one:
        height=1
    if single:
        width=1
    if not 1<=r<=grid.rows or not 1<=c<=grid.columns:
        return d.say("这侧没有其他行或列。当前表格保持不变。")
    data=grid.window(r,c,height,width)
    panel=dict(name=s["file"]["name"],hash=s["file"]["sha"][:12],
               position=place(grid.locator),rows=grid.rows,columns=grid.columns,
               warning=warning(sorted(grid.warnings)),row=r,column=c,height=len(data["values"]),
               width=len(data["values"][0]),mark=mark,header=grid.heading)
    panel["target"]=s.get("target")
    row_label=grid.row_label()
    indices=list(range(c,c+panel["width"]))
    if row_label and row_label not in indices:
        # A narrow reference field stays visible while the user pages values.
        panel["anchor"]=row_label
        indices.insert(0,row_label)
        for n,line in enumerate(data["values"],r):
            line.insert(0,grid.read(n,row_label))
    if grid.heading and r>1:
        panel["headers"]=[compact(grid.read(1,j)["text"],24) for j in indices]
    # Do not send hidden rows, raw XML identifiers or original source paths to the canvas.
    panel["cells"]=[[dict(row=x["row"],column=x["column"],status=x["status"],
                    text=compact(x["text"].split("\n",1)[0],30),parts=x["parts"],
                    more=x["parts"]>1 or x["truncated"] or len(x["text"])>30 or "\n" in x["text"],
                    label=STATUS[x["status"]]) for x in line] for line in data["values"]]
    endr=r+panel["height"]-1
    endc=c+panel["width"]-1
    context=f"行 {r}–{endr} / {grid.rows} · 列 {c}–{endc} / {grid.columns}"
    view=scene(place(grid.locator),kind="grid",note=context)
    headings=grid.headings()
    caption="、".join(compact(headings[j],14) for j in range(c,endc+1) if headings.get(j))
    info=(f"正在看{caption}。" if caption else f"当前是{context}。")
    if caption and r==c==1:
        info=f"共 {grid.rows} 行、{grid.columns} 列。"+info
    if mark and r<=mark<=endr and row_label and mark>1:
        label=grid.read(mark,row_label)["text"]
        if label:
            info+=f"第 {mark} 行是{compact(label,22)}。"
    if endc==grid.columns and width>1 and not caption:
        info+="已到最右列。"
    if panel["warning"]:
        info+=panel["warning"]+"。"
    if not grid.heading:
        info+="首行按原文显示，未推断表头。"
    info+="可指定行和列查看原文。"
    state=dict(s,mode="grid",row=r,col=c,mark=mark,one=one,height=height,width=width,single=single)
    return _show(d,state,view,panel,info)


def _open(d,s,entry,q="",target=None):
    if "unavailable" in entry["warnings"]:
        _list(d,s,"tables",s["entries"])
        return d.say("这张表的行列边界不明确。请直接搜索原文，没有把错位片段当作单元格。")
    current=dict(s,entry=entry,term=None,matches=[],target=target)
    grid=_grid(d,current)
    row=ordinal(ROW,q)
    col=ordinal(COL,q)
    r,c=(row or 1,col or 1)
    if r>grid.rows or c>grid.columns:
        _screen(d,current,1,1,grid=grid)
        return d.say("这张表没有这个位置。请先核对行列范围。")
    if row and col:
        return _cell(d,dict(current,row=row,col=col,mark=row,one=False),row,col,grid=grid)
    return _screen(d,current,r,c,grid=grid,mark=row,one=bool(row))


def _cell(d,s,r,c,part=1,offset=0,grid=None):
    grid=grid or _grid(d,s)
    if not 1<=r<=grid.rows or not 1<=c<=grid.columns:
        _screen(d,s,1,1,grid=grid)
        return d.say("指定的行或列超出了这张表的范围。没有引用其他位置。")
    val=grid.read(r,c)
    pos=f"第 {r} 行 · 第 {c} 列"
    label=STATUS[val["status"]]
    file=s["file"]
    note=place(grid.locator)
    count=val["parts"]
    loc={}
    if count:
        if not 1<=part<=count:
            return d.say(f"这里只读到 {count} 段非空文字。")
        text,idx,loc,ordinal_no=grid.part(r,c,part)
        if loc.get("line"):
            note+=f" · 文件第 {loc['line']} 行"
        if loc.get("paragraph"):
            note+=f" · 原件第 {loc['paragraph']} 段"
        if not 0<=offset<len(text):
            return d.say("这段原文已到边界。")
        quote=text[offset:offset+READ_PAGE]
        message=f"{pos}，已重读同一份原件。"
        if count>1:
            message+=f"本格共 {count} 段非空文字，当前第 {part} 段。"
        if val["status"]!="text":
            message+=label+"。"
    else:
        if part!=1 or offset:
            return d.say("此格没有可翻阅的文字。")
        quote=text=""
        message=f"{pos}是{label}，没有借用相邻值。"
    if grid.locator.get("hidden"):
        message+="这是隐藏页。"
    view=scene(pos,kind="quote",note=note)
    view["quote"]=quote
    panel=dict(name=file["name"],hash=file["sha"][:12],position=note,
               warning=warning(sorted(grid.warnings)),row=r,column=c,status=val["status"],
               label=label,part=part,parts=count,previous=offset>0,more=offset+len(quote)<len(text))
    return _show(d,dict(s,mode="cell",selected=(r,c),part=part,quoteOffset=offset),view,panel,message)


def _select_table(d,s,q,*,file=None,page=None,absolute=None):
    target=file or s.get("file")
    if not target:
        return d.say("当前有多份资料。请先说明文件名或本组第几份，不按同名表格代选。")
    current=_entries(d,s,target,page)
    values=current["entries"]
    if not values:
        _list(d,current,"tables",values)
        return d.say("这一页没有可追溯的表格。" if page else "这份资料中没有可定位的表格。")
    if absolute is not None:
        found=[g for g in values if g["locator"]["table"]==absolute]
        if len(found)!=1:
            _list(d,current,"tables",values)
            return d.say("这个页码、表号没有唯一对应的表格。请同时说明页码和表号。")
        return _open(d,current,found[0],q)
    if len(values)==1:
        return _open(d,current,values[0],q)
    return _list(d,current,"tables",values)


def _file(d,doc,name):
    file=dict(doc=doc,name=name,sha=d.state["bindings"][doc]["sha256"])
    grids=_read(d,file)
    file["tables"]=[g.summary() for g in grids]
    file["flags"]=any(g.warnings for g in grids) or any(
        x["source"]==doc and x["kind"].startswith("source.") for x in d.state["issues"].values())
    return file


def _reference(d,names,q):
    i=d.proof_index
    if d.view.get("kind")!="quote" or not 0<=i<len(d.proofs):
        return d.say("请先打开具体资料行。我不会从未选中的对象推断表头。")
    proof=d.proofs[i]
    doc=proof["doc"]
    if doc not in names:
        return d.say("这一条引用没有可回查的原表。")
    sha=proof.get("sha") or proof.get("sha256")
    require(d.state["bindings"][doc]["sha256"]==sha,"source.stale",doc)
    file=_file(d,doc,names[doc])
    grids=_read(d,file)
    found=[g for g in grids if proof["index"] in g.indices]
    if len(found)!=1:
        return d.say("当前引用不在可唯一定位的表格内，没有沿用附近的表头。")
    grid=found[0]
    target=grid.indices[proof["index"]]
    s=_entries(d,dict(files=[file],file_offset=0),file)
    s.update(entry=grid.summary(),target=target,term=None,matches=[])
    d.remember(force=True)
    return _screen(d,s,1 if "表头" in q else target,1,grid=grid,mark=target)


def _unbound(d,message):
    """A failed filename must not leave a previous cell active for a follow-up."""
    if not d.view.get("gridReview"):
        return d.say(message)
    scope=dict(files=[],mode="files",file_offset=0,offset=0,shown=0)
    return _show(d,scope,cards("请指定资料",[],note="未选取文档"),
                 dict(total=0,shown=0,offset=0),message)


def _start(d,q):
    if not d.lib:
        return d.say("需要先打开有读取授权的资料目录。")
    names={doc:name for doc,name in agent_sources.names_for(d,d.state)
           if d.state["bindings"][doc]["ext"] in tables.FORMATS}
    hits=file_hits(names,q)
    if hits:
        # A bare filename at the root may also be the basename of another
        # authorized document. Do not treat short names as globally unique.
        bare={names[doc].casefold() for doc in hits if "/" not in names[doc]}
        hits.extend(doc for doc,name in names.items() if doc not in hits and name.rsplit("/",1)[-1].casefold() in bare)
    if not hits and re.search(FILE,q,re.I):
        return _unbound(d,"没有找到这个完整文件名。请核对名称和读取范围。")
    if not hits and re.search(REFERENCE,q):
        return _reference(d,names,q)
    if hits:
        wanted=hits
    else:
        kinds=set()
        for phrase,ext in ((r"演示|幻灯|ppt",".pptx"),(r"字处理|word",".docx"),
                           (r"轻量标记|markdown",".md"),(r"工作簿|excel",".xlsx"),(r"csv|逗号分隔",".csv")):
            if re.search(phrase,q,re.I):
                kinds.add(ext)
        wanted=[doc for doc in names if not kinds or d.state["bindings"][doc]["ext"] in kinds]
    if len(wanted)>MAX_DOCS:
        return d.say(f"范围包含 {len(wanted)} 份资料。请指定文件名或格式，我会按原文件逐份核对。")
    files=[]
    for doc in sorted(wanted,key=lambda x:names[x].casefold()):
        f=_file(d,doc,names[doc])
        files.append(f)
        if sum(len(x["tables"]) for x in files)>MAX_TABLES:
            return d.say("本次目录包含的表格过多。请指明文件或格式，未把部分结果当作全部表格。")
    if not files:
        return _unbound(d,"当前授权范围没有相应的表格资料。先同步资料，或指明原文件名。")
    if not d.view.get("gridReview"):
        d.remember(force=True)
    s=dict(files=files,file_offset=0)
    if len(files)!=1:
        result=_list(d,s,"files",files)
        if re.search(PAGE,q) or re.search(EXACT_TABLE,q):
            return d.say("有多份资料。请说明完整路径或当前组第几份，我没有按页码跨文件代选。")
        return result
    page=ordinal(PAGE,q)
    table=ordinal(EXACT_TABLE,q)
    if table is None and "张表" in q:
        table=ordinal(PICK,q)
    return _select_table(d,s,q,file=files[0],page=page,absolute=table)


def _find(d,s,term):
    grid=_grid(d,s)
    text=term.strip(" ：:「」‘’“”\"'")
    if not 1<=len(text)<=90:
        return d.say("请给出要在本表中逐字查找的短语。")
    hits=sorted(k for k,refs in grid.cells.items() if any(text.casefold() in x[0].casefold() for x in refs))
    return _list(d,dict(s,term=text,matches=hits,match_offset=0),"matches",hits)


def _by_caption(d,s,q):
    # An explicit row key and exact column name are a lookup within this
    # table. Never pool apparent matches across documents or configurations.
    match=re.fullmatch(r"(?:请|帮我|请帮我)?(?:看|查看|只看|查|显示|给我看|核对)?\s*"
                       r"(.{1,45}?)\s*(?:等于|为|=)\s*(.{1,90}?)\s*(?:这行|这一行|时)?的\s*"
                       r"(.{1,50}?)(?:一列|列|原文|是什么|多少)?",q)
    want=re.fullmatch(r"(?:请|帮我|请帮我)?(?:查看|只看|显示|给我看|看|定位|查|核对)?\s*"
                      r"(?:第\s*"+NUM+r"\s*行的?)?\s*(.{1,42}?)(?:这一列|那一列|一列|列)(?:的原文|原文)?",q)
    if not match and not want:
        return
    if not match and (re.search(COL,q.replace("这一列","").replace("那一列",""))
                      or re.search(r"^(?:看|查看|往|再看)?[上下一前后]|组列|批列",q)):
        return
    grid=_grid(d,s)
    headings=grid.headings()
    def clarify(message):
        _screen(d,dict(s,target=None),1,1,grid=grid)
        return d.say(message)
    if not headings:
        return clarify("原件没有明确表头。请用行号和列号定位，没有将第一行当作列名。")

    def columns(value):
        literal=value.strip(" 「」“”‘’").casefold()
        return [k for k,v in headings.items() if v.casefold()==literal]

    chosen=columns(match[3] if match else want[2])
    if len(chosen)!=1:
        return clarify("这张表没有唯一匹配的列名。请给出原表中的完整列名。")
    col=chosen[0]
    if want and not match:
        row=ordinal(ROW,q)
        if not row:
            return _screen(d,s,s["row"],col,grid=grid,mark=s.get("mark"),one=s.get("one",False),single=True)
    else:
        keys=columns(match[1])
        if len(keys)!=1:
            return clarify("查找条件没有对应的唯一列名。没有代选同名行。")
        value=match[2].strip(" 「」“”‘’")
        rows=[r for (r,k),parts in grid.cells.items() if k==keys[0] and r>1 and
              len(parts)==1 and parts[0][0].strip()==value and (r,k) not in grid.flags]
        if len(rows)!=1:
            return clarify(f"在本表中精确命中 {len(rows)} 行。请给出更明确的条件或行号，未代选。")
        row=rows[0]
    return _cell(d,dict(s,row=row,col=col,mark=row,one=True,single=True),row,col,grid=grid)


def _browse(d,s,q):
    from .turns import NEXT,PREV,SIMPLE
    mode=s["mode"]
    has=lambda expr:re.search(expr,q,re.I)
    if has(r"^(?:返回|回到)(?:原图|工程图|之前的图)$"):
        if d.history and d.history[-1]["view"].get("kind") not in ("quote","grid","list"):
            return d.back()
        while d.history and d.history[-1]["view"].get("kind") in ("list","quote","grid"):
            d.history.pop()
        if d.history:
            return d.back()
        d.grid_scope=None
        d.overview()
        return d.say("已回到工程图。")
    if has(r"^(?:退出|关闭|结束)(?:表格|读表|表格核对|表格浏览)$|^(?:回到|返回)(?:原图|原来|工程|原来的图|刚才的对象|上次引用|之前的引用|原来的引用|刚才的引用|上次的图)$"):
        return d.back()
    if has(r"(?:返回|回到|重看|打开|显示|看)(?:资料目录|文件列表|资料列表|资料表格目录|全部文件)"):
        return _list(d,s,"files",s["files"],s["file_offset"])
    if has(r"(?:回到|返回|查看|看|打开|显示)(?:本文件的?|这份资料的?)?(?:表格目录|表格列表|所有表格|全部表格|本文件全部表格)") and s.get("file"):
        scope=_entries(d,s,s["file"])
        return _list(d,scope,"tables",scope["entries"])
    if mode!="matches" and s.get("term") and has("返回搜索|返回查找|回到搜索|回到查找"):
        return _list(d,s,"matches",s["matches"],s.get("match_offset",0))
    back=has(r"^(?:返回|回去|退回|上一级|返回上层|上一层|回到上层|返回上一层)$")
    if mode=="cell" and (back or has("回到表格|返回表格|回到这张表|返回原表")):
        r,c=s["selected"]
        top=s["row"] if 0<=r-s["row"]<s.get("height",1) else r
        left=s["col"] if 0<=c-s["col"]<s.get("width",1) else c
        return _screen(d,s,top,left,mark=r,one=s.get("one",False),single=s.get("single",False))
    if mode in ("grid","matches") and back:
        if mode=="matches":
            return _screen(d,s,s["row"],s["col"],mark=s.get("mark"),one=s.get("one",False))
        if len(s["entries"])>1:
            return _list(d,s,"tables",s["entries"],s["table_offset"])
    if back:
        if mode!="files" and len(s["files"])>1:
            return _list(d,s,"files",s["files"],s["file_offset"])
        return d.back()
    if mode in ("grid","cell","matches"):
        if m:=has(r"^(?:请|帮我|在|请在)*(?:本表|表格|这个表格|这张表|表)(?:格|内|里|中|里边)?(?:查找|搜索|找一下|找|搜|查)\s*(.+)"):
            return _find(d,s,m[1])
    if has(FILE):
        return _start(d,q)
    if has(SIMPLE) or has("只讲重点|只看重点|少显示|再精简"):
        d.simple=True
        if mode in ("grid","cell"):
            return _screen(d,s,s["row"],s["col"],mark=s["mark"],one=s.get("one",False))
        return _list(d,s,mode,s[{"tables":"entries","files":"files","matches":"matches"}[mode]],s["offset"])
    if mode=="cell" and has("下一段|上一段|上段|下段|下一页|上一页|第.{1,4}段"):
        r,c=s["selected"]
        delta=-1 if has("上") else 1
        if has("段"):
            return _cell(d,s,r,c,ordinal(r"第\s*"+NUM+r"\s*段",q) or s["part"]+delta)
        return _cell(d,s,r,c,s["part"],s["quoteOffset"]+delta*READ_PAGE)
    page=ordinal(PAGE,q)
    absolute=ordinal(EXACT_TABLE,q)
    if page is not None and not absolute and "张表" in q:
        absolute=ordinal(PICK,q)
    if page or absolute:
        return _select_table(d,s,q,page=page,absolute=absolute)
    index=ordinal(PICK,q)
    if mode in ("files","tables","matches"):
        key={"files":"files","tables":"entries","matches":"matches"}[mode]
        if index is not None:
            if mode=="files" and has("张表"):
                return d.say("当前按文件分组。请先说本组第几份，或给出完整文件名。")
            if index>s["shown"]:
                return d.say("当前组没有这一项。可先看下一组。")
            selected=s[key][s["offset"]+index-1]
            if mode=="files":
                return _select_table(d,dict(s,file_offset=s["offset"]),q,file=selected)
            if mode=="tables":
                return _open(d,dict(s,table_offset=s["offset"]),selected,q)
            r,c=selected
            return _cell(d,dict(s,match_offset=s["offset"],row=r,col=c,mark=r),r,c)
        if has(NEXT) or has(PREV):
            return _list(d,s,mode,s[key],s["offset"]+(-1 if has(PREV) else 1)*_limit(d))
        if has(ROW) or has(COL) or has("表头|原文|依据"):
            return d.say("请先指定当前组的哪一项，未引用其他文件或先前的单元格。")
        return
    if has(r"上一张表|下一张表"):
        pos=s["entries"].index(s["entry"])+(-1 if "上一张" in q else 1)
        if not 0<=pos<len(s["entries"]):
            return d.say("当前文件范围内没有另一张表了。")
        return _open(d,dict(s,table_offset=pos//_limit(d)*_limit(d)),s["entries"][pos])
    r,c=s["row"],s["col"]
    if has("表头|表格开头|回到第一行"):
        return _screen(d,s,1,c,mark=s.get("target"))
    if has("定位原行|回到原行|引用行|回到引用这行"):
        if not s.get("target"):
            return d.say("当前从表格目录进入，没有预先选定的工程引用。")
        return _screen(d,s,s["target"],c,mark=s["target"])
    if response:=_by_caption(d,s,q):
        return response
    if len(re.findall(ROW,q))>1 or len(re.findall(COL,q))>1:
        return d.say("请先指定一个行列位置，或给出完整列名。没有代选其中一格。")
    row,col=ordinal(ROW,q),ordinal(COL,q)
    if row and col:
        return _cell(d,s,row,col)
    if row or col:
        if has("原文|数值|内容|值是多少") and not (row and col):
            if col and s.get("one"):
                return _cell(d,s,r,col)
            return d.say("请同时指定行和列，以免引用旁边的值。")
        return _screen(d,s,row or r,col or c,mark=row or s.get("mark"),one=bool(row or s.get("one")))
    if has("下一组列|上一组列|往右|往左|右边几列|左边几列|下一列|上一列|下一批列|上一批列"):
        delta=1 if has("下一列|上一列") else s["width"]
        c+=(-1 if has("上|左") else 1)*delta
        return _screen(d,s,r,c,mark=s.get("mark"),one=s.get("one",False))
    if has("显示多行|同一行附近|恢复多行|返回多行"):
        return _screen(d,s,r,c,mark=s.get("mark"))
    if has(NEXT) or has(PREV) or has("下一行|上一行|前几行|后几行"):
        r+=(-1 if has(PREV+"|上一行|前几行") else 1)*(1 if has("下一行|上一行") else s["height"])
        return _screen(d,s,r,c,mark=None,one=s.get("one",False))
    if has("原文|证据|引用|第几行|在哪一页|出处|依据"):
        if mode=="cell":
            return _cell(d,s,*s["selected"],s["part"],s["quoteOffset"])
        return d.say("请说出要核对的行和列。我不会用上一处引用代替。")


def turn(d,q):
    if re.search(WRITE,q):
        return
    if d.view.get("gridReview") and d.grid_scope:
        if reply:=_browse(d,d.grid_scope,q):
            return reply
    if trigger(q):
        return _start(d,q)
