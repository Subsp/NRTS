"""Choose a layout by what can actually be traced, without deleting quiet designs."""
import re

from .. import layout_inventory as inventory
from ..kernel import require
from . import board_review,designs,layout_search as search
from .board import Board,natural
from .scenes import cards,node


LAYOUT=r"版图|设计文件|电路板|设计图|图纸"
WHAT=r"连线|同网|连接|网络|拓扑|多器件网|共同网络"
RANK=r"最多|较多|多一些|比较多|丰富|最复杂|复杂的|排[序名]|多少|最密|最有价值|有价值"
FILTERS={"all":"全部版图","linked":"有可见同网","other":"暂无可见同网","unassigned":"所属板待查",
         "eligible":"整板预检通过","blocked":"整板预检受阻"}
READY=r"(?:可以|能够|能|可|已通过|通过)(?:做|进行|直接|尝试|去|先|整板)*(?:预览|建模|建立模型|预检)"
BLOCKED=r"(?:不可以|不能|不可|无法|不能够|未通过|没通过)(?:做|进行|直接|去|先|整板)*(?:预览|建模|建立模型|预检)|整板(?:预检|建模)(?:受阻|失败)"
GATE=r"(?:哪些|哪几张|哪张|哪些是|只看|只显示|查看|显示|筛出|列出|看看)(?:版图|图纸|电路板)?(?:"+BLOCKED+"|"+READY+r")(?:的|版图|图纸|电路板|呢)*"
WHY=r"(?:为什么|为何|怎么|能不能|可不可以|是否|能否)(?:不可以|不能|无法|可以|能|可|会|没法|直接|对|给|把|这张|这块|当前的|当前|版图|电路板|做|整板)*(?:建模|预览|建立模型|通过预检|建成模型)|整板预检(?:结果|详情|原因)?|整板建模有什么问题"
EMPTY=r"(?:未见|缺少|无|没有|没|零|不含|看不到|暂时没有|暂无)(?:可见|有效|有用|可核验|已核对|多器件|跨器件|的)*(?:网络|同网|连线|连接|拓扑)|空(?:白)?(?:版图|图纸|图)"
FOLD=r"隐藏|折叠|暂时忽略|忽略|过滤(?:掉)?|排除|不(?:看|显示|展示)"
DELETE=r"删除|删掉|移除|清理|清除|清掉|清空|扔掉|丢弃|去掉文件"
DENY=r"不要|别给|先别|别再|不想|不用|不需要|拒绝|不查|不要查|切勿"
EXPAND=r"(?:显示|展开|恢复|算上|包括|包含|带上|加上|含|计入|计上|加回|算入)(?:所有|全部|上|被隐藏的)?连接器|连接器也(?:算|计入|显示)"
HIDE=r"(?:"+FOLD+r"|不计入|不算|去掉|不含)(?:全部|所有)?连接器"
RETURN=r"(?:退回|返回|回到|切回|再看)(?:刚才的|之前的)?(?:版图对比|版图比较|版图筛选|选图|版图排名|版图清单|版图列表|连线排名|拓扑排名|筛选结果)"
ORDER=r"(?:(?:这|本)组)?第\s*([一二三四五六七八九十两0-9]{1,4})\s*(?:张|幅|项|个|名)"
BEST=r"(?:打开|带我去|进到|进入|直接看|就看|切到).{0,20}(?:最多|最丰富|最复杂|最密|第一名)"


# Every word of an unscoped question must be accounted for. Parse longer
# phrases first so e.g. "比较多" is not split into the verb "比较" and "多".
WORDS="""请问 麻烦 请 给我 帮我 我想 我要 我想要 先 看 看看 看一下 查看 查 查查 核对 找 找出 找一下 比较 筛选 筛出
带我去 打开 开个 给我打开 显示 进入 展开 恢复 直接看 列出 列一下 检查 查找 分析 告诉我 只看 只要 只保留 对比 统计
最多 最丰富 最有价值 有价值 最密 最复杂 计入 包含 包括 算上 含 连接器 折叠 隐藏 隐藏起来 过滤掉 暂时忽略 忽略 排除 不看 不显示
哪些 哪几张 哪几个 哪个 哪一张 哪份 哪一份 哪张 哪块 哪一块 多少 所有 全部 各张 各个 每张 每个
工程资料 项目中 已导入 已附加 授权 当前 整个 全工程 工程 项目 里面 里 对于 在 从 中 按 对 把 那 第一名
可以 可 直接 只看 尝试 进行 做 不能 不可 不可以 无法 没通过 未通过 整板 预检 通过 已通过 预览 建立模型 建模 失败 受阻 列出
清单 列表 排一下 排名 排序 排行 从多到少 由多到少 降序 丰富 较多 比较多 多一些 很多 复杂 数量
暂时没有 暂时 不显示 不看 没有 有效 有用 能够 可见 已核对 跨器件 所属板待查 缺少 父级 归属不明 未确认归属
有 无 只 还 很 没 的 图上 上 各 图 板 个 是 哪 几 张 份 数 更 呢 能 吗 吧 呀 啊 多 主要 起来 条
版图 设计文件 电路板 设计图 图纸 连线 同网 连接 网络 拓扑 多器件网 共同网络"""
TERMS=re.compile("|".join(sorted(set(WORDS.split()),key=lambda x:(-len(x),x))))
GLOBAL=r"全工程|整个工程|所有设计文件|全部设计文件|整个项目|所有文件|全部文件"
PICK_BEST=re.compile(r"(?:请|帮我|直接|先)*(?:打开|带我去|进入|看|选|就看)(?:拓扑|连线|同网|网络)?"
                     r"(?:最多|最丰富|最复杂|最密)(?:的|那张|的那张)?(?:版图|图纸)?")


def _gate(q):
    if re.search(READY+"|"+BLOCKED,q) and re.search(r"哪些|哪张|哪几张|只看|只显示|查看|筛出|列出|看看|显示",q):
        return "blocked" if re.search(BLOCKED,q) else "eligible"


def _filter(q):
    if gate:=_gate(q):
        return gate
    if re.search("所属板待查|缺(?:少)?(?:父级|所属板|板归属)|无法确定归属|没(?:有)?(?:父级|归属)|归属不明|未确认归属",q):
        return "unassigned"
    if re.search(EMPTY,q):
        return "linked" if re.search(FOLD,q) else "other"
    if re.search(r"(?:只看|只要|只显示|只保留|都有|哪些|筛出|找出).{0,10}(?:有|带)(?:可见|有效|多器件|跨器件|的)*(?:"+WHAT+")",q):
        return "linked"
    if re.fullmatch(r"(?:恢复|显示|查看|看|重新显示|展开)?(?:全部|所有|全体)(?:的)?(?:版图|图纸|结果)?|取消筛选|清除筛选|恢复全部版图",q):
        return "all"


def _reject(d,message):
    # A follow-up such as "open the first one" must never act on an older
    # file set after a new named scope failed to resolve.
    if d.view.get("layoutChoice"):
        d.remember()
        d.layout_search=d.paging=None
        d.menu=[]
        board_review.clear(d)
        d.view=cards("版图范围待核对",[],note="没有沿用上一组。")
    return d.say(message)


def _begin(d,q):
    if not re.search(LAYOUT,q):
        return
    if re.search(DELETE,q) and not re.search("建模|建图|改名|工程对象",q):
        return d.say("没有可见同网不代表资料无用。这里不会删除文件，可以说“隐藏没有连线的版图”。")
    matched=(re.search(WHAT,q) and re.search(RANK,q) or re.search(
        "对比版图|版图对比|筛选版图|比较版图|版图排名|版图排行|最复杂|最丰富|最密",q)
             or _filter(q) in ("linked","other","unassigned","eligible","blocked") or _filter(q)=="all" and not d.pcb)
    if not matched:
        return
    if re.search(DENY,q):
        return d.say("未切换版图，文件没有改动。")
    if not designs.design_files(d):
        return d.say("当前范围没有已附加的原生设计文件。请先在授权资料中核对导入。")
    docs,text=search._documents(d,q)
    if len(docs)>1:
        return _reject(d,"有多份同名设计。请说明带版本的完整文件名，没有替你选一份。")
    if re.search(r"[a-zA-Z0-9._]|(?:某|未知|不存在|找不到|其他|另一)(?:个|份|张|的)?(?:板|文件|版图)|"
                 r"原理图|端口|手册|跨板|板间|芯片之间|实物|配接|信号方向",text):
        return _reject(d,"未识别指定范围或统计条件。这里只按版图内已核对的同网数比较。请说明准确的文件名。")
    words=re.sub(r"[\s，,。?？、：:]+","",text)
    # An unrecognised source or a stricter criterion must never become an
    # unqualified project-wide query.
    residue=TERMS.sub("",words)
    if _gate(q):
        scoped=re.sub(GLOBAL+"|[里的中]","",words)
        if not re.fullmatch(r"(?:请|帮我|先|请问|看|给我)*"+GATE,scoped):
            return _reject(d,"请单独问“哪些版图可以整板建模”。预检不会写入模型。")
    if residue:
        return _reject(d,"未识别完整的版图范围或统计条件。可以问“哪些版图连线最多”，也可以带上设计文件名。")
    prior=d.pcb.from_search if d.pcb else d.layout_search if d.view.get("layoutChoice") else None
    source=docs[0] if docs else None
    if prior and prior["job"].get("inventory") and not source and not re.search(GLOBAL,q):
        source=prior["job"]["source"]
    if d.pcb:
        d.last_design=d.pcb.design
        d.pcb=None
    else:
        d.remember()
    d.layout_search=d.member_doc=d.design_port=d.placement=d.paging=d.last_route=d.study=None
    d.menu,d.steps=[],[]
    board_review.clear(d)
    d.task="B4"
    from . import previews
    d.gaps=None
    return previews.start(d,dict(kind="layout_find",inventory=True,source=source,
                          sha=d.state["bindings"][source]["sha256"] if source else None,base=d.rev,
                          include=bool(re.search(EXPAND,q)),mode=_filter(q) or "all",best=bool(re.search(BEST,q))))


def run(reader,w,job,cancelled,progress):
    return inventory.scan(reader,w,job["base"],source=job["source"],sha=job["sha"],
                          cancelled=cancelled,progress=progress,all_results=True)


def options(ctx):
    return inventory.select(ctx["result"]["rows"],ctx["include"],ctx["mode"])


def _caption(row,include):
    n,joined=inventory.metric(row,include)
    if not n:
        return ("仅展开连接器后可见" if row["verified"] else
                "引脚或归属缺证" if row["incomplete"] else "未见多器件同网")
    return f"{n} 个网 · {joined} 件"


def _identity(d,row,rows):
    label=search._label(d,row["doc"])
    if sum(r["name"]==row["name"] and r["doc"]==row["doc"] for r in rows)>1:
        label+=f" · 原件第 {row['line']} 行" if row["line"] else " · "+row["archive"]
    return label


def _reasons(row):
    w=row["whole"]
    labels={"layout.parent":"所属板未确定","layout.exists":"已有同名草稿",
            "layout.size":f"{w['items']} 项超过 {w['limit']} 项上限" if w["items"] else "没有可建模的记录",
            "layout.incomplete":"、".join(f"{n} 个{kind}缺归属" for n,kind in
                ((row["orphanPads"],"焊盘"),(row["unassignedComponents"],"器件")) if n)}
    return [labels[key] for key in w["blockers"]]


def _explain(d,ctx,q):
    if not re.fullmatch(WHY,q):
        return
    if d.pcb:
        search.verify(d,ctx)
        d.pcb.check()
        which=d.pcb.design
        row=next((r for r in ctx["result"]["rows"] if all(r[k]==which[k] for k in ("doc","sha","member"))),None)
        require(row is not None,"finder.mismatch","wrong member")
        fail=_reasons(row)
        if fail:
            return d.say("整板预检未通过。" + "，".join(fail)+"。可继续查原件同网，未建模。")
        return d.say(f"整板共 {row['whole']['items']} 项，归属与规模预检通过。预览仍需编译和复核原件。未写入。")
    if "这张" in q or "这块" in q or "当前" in q:
        return d.say("请先打开一张版图，再问“能否整板建模”。")
    data=ctx["result"]
    labels={"layout.parent":"缺所属板","layout.exists":"已有草稿","layout.size":"为空或过大","layout.incomplete":"缺器件或焊盘归属"}
    blocked="，".join(f"{n} 张{labels[k]}" for k,n in data["wholeBlocked"].items())
    result=f"在所查 {data['layouts']} 张中，{data['wholeEligible']} 张通过整板预检。"
    if blocked:
        result+="按首个阻碍分组，"+blocked+"。"
    return d.say(result+"未编译或写入。")


def show(d,ctx,message=None):
    selected=options(ctx)
    start,size=ctx["offset"],ctx["size"]
    data=ctx["result"]
    filtered=data["layouts"]-len(selected)
    include=ctx["include"]
    scope=FILTERS[ctx["mode"]]
    rows=[]
    for r in selected:
        warnings=[]
        if not r["parent"]:
            warnings.append("所属板待查")
        if r["incomplete"]:
            warnings.append(f"{r['incomplete']} 网缺证")
        if not include and r["folded"]:
            warnings.append(f"{r['folded']} 网折叠")
        if ctx["mode"]=="blocked" and r["whole"]["first"]!="layout.parent":
            warnings.insert(0,_reasons(r)[0])
        title=r["name"]+" · "+_identity(d,r,selected)
        item=node(r["member"],title,_caption(r,include),
                  tone="warning" if warnings or not inventory.metric(r,include)[0] else "")
        # Generic badges are clipped at 18 characters. Never truncate a risk.
        item["tag"]=" · ".join(warnings)
        rows.append(item)
    d.task="B4"
    d.layout_search=ctx
    board_review.clear(d)
    d.view=cards(scope,rows,limit=size,offset=start,note="按同网数排序。每个网络只计一次。")
    d.view["layoutChoice"]=dict(level="inventory",scope="版图对比",refs=[scope],options=len(rows),
        source=("含连接器" if include else "折叠连接器")+" · 多器件同网",offset=start,size=size,
        scanned=data["layouts"],files=len(data["documents"]),total=len(rows),
        include=include,mode=ctx["mode"],filtered=filtered,withoutParent=data["missingParents"],
        eligible=data["wholeEligible"],eligibleLinked=sum(not r["whole"]["first"] and
            bool(inventory.metric(r,include)[0]) for r in data["rows"]),
        withIncomplete=data["withIncompleteNets"],foldedOnly=data["connectorOnly"],
        emptyFiles=data["filesWithoutLayouts"])
    d.view["choices"]=[dict(title=text,say=text) for usable,text in (
        (start>0,"上一组"),(start+size<len(rows),"下一组"),(True,"返回")) if usable]
    if not message:
        if not data["layouts"]:
            message="所选资料中没有可定位的版图。文件已保留。"
        elif ctx["mode"] in ("eligible","blocked"):
            passed=ctx["mode"]=="eligible"
            count=sum(bool(inventory.metric(r,include)[0]) for r in selected)
            message=f"{len(selected)} / {data['layouts']} 张整板预检"+("通过" if passed else "受阻")+f"，其中 {count} 张有可见同网。"
            message+="未编译或写入。可问“整板预检结果”。"
        elif not rows:
            message="筛选后没有符合条件的版图。可说“恢复全部版图”。没有删除文件。"
        else:
            n=data["withNetsInView"]
            label="所选文件" if ctx["job"]["source"] else ""
            message=label+f"共 {data['layouts']} 张版图，{n} 张有可见的多器件同网。"
            if filtered:
                message+=f"暂未显示 {filtered} 张。"
            if data["filesWithoutLayouts"]:
                message+=f"另有 {data['filesWithoutLayouts']} 份文件不含版图。"
            message+="可以说“打开本组第一张”或“为什么这样排”。"
    return d.say(message)


def restore(d,ctx):
    search.verify(d,ctx)
    d.pcb=d.member_doc=d.design_port=d.paging=d.placement=None
    return show(d,ctx)


def _open(d,ctx,row):
    board=Board(d,{k:row[k] for k in ("doc","member","sha")})
    # A compiled pad-membership projection and a verified pin projection have
    # different proof requirements. Open the exact view the count described.
    if board.pad_mode:
        board.projection(False)
    expected=inventory.summary(board.data)
    require(board.data["name"]==row["name"] and board.data["archive"]==row["archive"]
            and board.data["boardRef"]==row["parent"] and board.data.get("parent")==row["parentName"] and expected.items()<=row.items(),
            "finder.mismatch","pin projection changed")
    board.include=ctx["include"]
    board.check()
    search.verify(d,ctx)
    board.from_search=ctx
    d.pcb=board
    d.layout_search=d.design_port=d.member_doc=d.placement=None
    board.home()
    count,joined=inventory.metric(row,board.include)
    note=(f"{count} 个网连接了 {joined} 个器件。" if count else _caption(row,board.include)+"。")
    if not row["parent"]:
        note+="所属板待查。"
    if row["incomplete"]:
        note+=f"另有 {row['incomplete']} 个网因缺证未计。"
    if board.awaiting:
        note+="物料待重验。"
    note+="同网不证明实物导通。可说“返回版图对比”。"
    return d.say(note)


def _best(d,ctx):
    rows=options(ctx)
    if not rows or not inventory.metric(rows[0],ctx["include"])[0]:
        return show(d,ctx,"所选范围没有可见的多器件同网。可以说“显示连接器”或“恢复全部版图”。")
    top=inventory.metric(rows[0],ctx["include"])[0]
    ties=sum(inventory.metric(x,ctx["include"])[0]==top for x in rows)
    if ties>1:
        return show(d,dict(ctx,offset=0),f"{ties} 张版图并列，都是 {top} 个网。请说明要打开哪一张。")
    return _open(d,ctx,rows[0])


def present(d,job,result):
    ctx=dict(job=job,result=result,mode=job["mode"],include=job["include"],
             offset=0,size=2 if d.simple or d.viewport_small else 3)
    search.verify(d,ctx)
    return _best(d,ctx) if job["best"] else show(d,ctx)


def _choose(d,ctx,q):
    from .turns import number
    selected=options(ctx)
    docs,text=search._documents(d,q)
    ordinals=re.findall(ORDER,text)
    lines=re.findall(search.LINE,text)
    text=re.sub(search.LINE," ",re.sub(ORDER," ",text))
    names={r["name"] for r in selected if re.search(search._pattern(r["name"]),text,re.I)}
    for name in sorted(names,key=len,reverse=True):
        text=re.sub(search._pattern(name)," ",text,flags=re.I)
    if not (ordinals or docs or names or lines):
        return
    extra=re.sub(r"(?:请|帮我|带我去|就|先|我想|我要|选择|选|查|打开|看看|查看|看一下|显示|展开|进入|切到|看|用|选择|"
                 r"设计文件|文件|版图|图纸|里面|这组|这个|里面|中的|里的|中|里|的|吧|[，,：:“”\s])+","",text)
    if extra or len(ordinals)>1 or len(names)>1 or len(lines)>1:
        return d.say("请用本组里的位置或确切名称选择一张版图。没有切换。")
    if ordinals:
        rank=number(ordinals[0])-1
        if not 0<=rank<len(d.view["nodes"]):
            return d.say("当前组没有这一项。请先告诉我要看哪一组。")
        selected=[selected[ctx["offset"]+rank]]
    if docs:
        selected=[r for r in selected if r["doc"] in docs]
    if names:
        selected=[r for r in selected if r["name"] in names]
    if lines:
        selected=[r for r in selected if r["line"]==int(lines[0])]
    if len(selected)==1:
        return _open(d,ctx,selected[0])
    if not selected:
        return d.say("没有符合这些条件的版图。没有选到其他文件。")
    return d.say(f"仍有 {len(selected)} 张符合条件的版图。请指定设计文件和图名或本组里的位置。")


def turn(d,q):
    if d.pcb and d.pcb.from_search and d.pcb.from_search["job"].get("inventory"):
        if re.fullmatch(RETURN,q):
            return restore(d,d.pcb.from_search)
        if response:=_explain(d,d.pcb.from_search,q):
            return response
    if d.pcb or d.view.get("layoutChoice",{}).get("level")!="inventory":
        return _begin(d,q)
    ctx=d.layout_search
    search.verify(d,ctx)
    if re.fullmatch(RETURN,q):
        return show(d,ctx)
    if re.fullmatch("返回|退回|上一层|返回上层|上一级|退出筛选",q):
        return d.back()
    if re.search(DELETE,q) and re.search(LAYOUT+r"|原件|资料|没连线|没用的",q):
        return d.say("不会删除文件。可以说“隐藏没有连线的版图”。")
    if re.search(DENY,q):
        return d.say("当前筛选保留，没有打开其他版图。")
    if response:=_explain(d,ctx,q):
        return response
    if re.fullmatch(GATE,q):
        return show(d,dict(ctx,offset=0,mode=_gate(q)))
    if re.fullmatch("为什么这样排|怎么排的|排序依据|依据是什么|怎么算的|怎么统计的|怎么算同网|为什么没有连线|为什么不算",q):
        return d.say("只计引脚和焊盘已核实、连接至少两个可见器件的网络。每个网算一次，同数再看涉及的器件数。零个不代表没有设计价值。")
    if re.fullmatch(r"(?:请|再|换到|看|查看|翻到|回到|继续看)*(下|上)一?(?:组|页)|更多|继续|还有呢",q):
        start=ctx["offset"]+(-1 if "上" in q else 1)*ctx["size"]
        if not 0<=start<len(options(ctx)):
            return d.say("这个方向没有其他分组。")
        return show(d,dict(ctx,offset=start))
    from .turns import SIMPLE
    if re.search(SIMPLE+r"|简化|简单一点",q):
        d.simple=True
        return show(d,dict(ctx,offset=0,size=max(1,ctx["size"]-1)))
    if re.fullmatch("恢复信息量|恢复正常|恢复默认|多一点",q):
        d.simple=False
        return show(d,dict(ctx,offset=0,size=2 if d.viewport_small else 3))
    if re.fullmatch(r"(?:请|帮我|重新|也|先)*(?:"+EXPAND+"|"+HIDE+r")(?:一起算|看看|吧|呢)?",q):
        return show(d,dict(ctx,offset=0,include=bool(re.search(EXPAND,q) and not re.search(HIDE,q))))
    if PICK_BEST.fullmatch(q):
        return _best(d,ctx)
    if _filter(q)=="all":
        return show(d,dict(ctx,offset=0,mode="all"))
    if re.fullmatch(r"(?:请|先|帮我|再)*(?:看|显示|查看|只看|只显示|只保留|隐藏|折叠|暂时忽略|筛出)(?:有|无|没有|没|暂无)?"
                    r"(?:可见|有效|多器件|跨器件)?(?:网络|同网|连线|连接|拓扑|所属板待查|缺少父级|未确认归属)(?:的|版图|图纸)*",q):
        mode=_filter(q)
        if mode:
            return show(d,dict(ctx,offset=0,mode=mode))
    if re.search(LAYOUT,q) and _gate(q):
        return _begin(d,q)
    if re.search(r"位号|端子|引脚|逐段|原文|物料|模型|(?<!已)导入|建立|建模|查证|换版|原理图",q):
        return
    if re.search(LAYOUT,q) and (re.search(RANK,q) or _filter(q)):
        if response:=_begin(d,q):
            return response
    return _choose(d,ctx,q)


def ranked_parts(board):
    """Expose a first connected pair when one exists, while retaining every device."""
    from collections import defaultdict
    visible={k for k in board.parts if board.visible(k)}
    on=defaultdict(set)
    by_net={}
    for key,net in board.nets.items():
        owners={end["part"] for end in net["ends"] if end["part"] in visible}
        if len(owners)>1:
            by_net[key]=owners
            for owner in owners:
                on[owner].add(key)
    def order(k):
        return (-len(on[k]),natural(board.parts[k]["ref"]),k)
    items=sorted(visible,key=order)
    if not items or not on[items[0]]:
        return items
    first=items[0]
    adjacent=set().union(*(by_net[n] for n in on[first]))-{first}
    near=min(adjacent,key=lambda k:(-len(on[k]&on[first]),order(k)))
    return [first,near]+[k for k in items if k not in (first,near)]
