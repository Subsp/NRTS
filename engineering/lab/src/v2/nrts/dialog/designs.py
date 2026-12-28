"""Dialogue bridge from a declared model port to its cited occurrence, never by name alone."""
from pathlib import PurePosixPath
import re

from .. import correspondence, refresh, board_view
from ..kernel import require
from .board import Board, hit
from .scenes import cards, node

FORMAL=r"正式端口|系统端口|工程端口|正式对象|系统对象|工程对象|端口映射|端口出处|端口来源|正式记录"
GO=r"追查|调查|检查|核对|对应|追到|追溯|跳到|跳转|回查|下钻|定位|进入|关联|映射|转到|打开|展开|找到"
DESIGN=r"版图|原理图|设计记录|原生设计|设计器件|设计图|设计文件"
UP=r"^(?:(?:请|帮我|我想)?(?:看一下|看看|回到|查看|看|切到|返回|回|切回|展开|只看|打开|退回|显示|进入|回去|去|从))?(?:相机的?)?(?:整机|系统|正式工程|工程)(?:层|图|总览|结构|拓扑|总图|视图|工程|层级|概览|层次|开始)?$"


def real_parts(d):
    return any(l.get("origin")=="project" for b in d.state["bindings"].values() for l in b["links"])


def system(d):
    if not d.book.parts:
        return d.say("当前资料里没有已建模的整机。版图不能自动代表整机连接。")
    if d.pcb:
        d.pcb.check()
        d.last_design=d.pcb.design
        d.pcb=None
    if not d.last_design:
        d.remember()
    d.scope=d.book.home
    d.focus=d.book.default
    d.proofs=[]
    d.steps=[]
    d.pair=[]
    d.choice=d.study=d.design_port=d.last_route=None
    d.task="B1"
    d.overview()
    n=sum(e["role"] in ("connection","interface","flow") for e in d.chart["links"])
    ports=sum(1 for uid,e in d.book.items.items() if e["kind"]=="port" and uid not in d.book.layout_ids)
    return d.say(f"正式工程有 {len(d.book.parts)} 个部件、{ports} 个端口、{n} 条模型关系。"+
                 ("版图上的同网没有补进整机。" if not n else "只显示已声明关系。")+
                 "可以说出某个部件，或让我追查一个正式端口。")


def port_read(d,q,ids):
    owners=[i for i in ids if d.book.items[i]["kind"]=="part"]
    ids=[i for i in ids if d.book.items[i]["kind"]=="port"]
    if owners and (len(owners)!=1 or len(ids)!=1 or d.book.items[ids[0]]["owner"]!=owners[0]):
        return d.say("部件与端口归属不一致或名称不完整。没有沿用上次的端口。")
    if (not ids and d.focus and d.book.items[d.focus]["kind"]=="port" and
            re.search("当前端口|这个端口|该端口|对应的版图|它的版图",q) and
            re.fullmatch(r"(?:请|帮我|调查|检查|核对|追查|查看|看|打开|展开|跳到|定位|找到|"
                         r"该端口|这个端口|当前端口|它|的|对应|来自|引用|版图|原理图|器件|记录|位置|"
                         r"设计|哪一张|图页|哪里|哪个|哪件|哪|在|呢|吗|\s)+",q)):
        ids=[d.focus]
    if len(ids)!=1:
        return d.say("请说明要追溯的一个正式端口及所属部件。")
    uid=ids[0]
    result=correspondence.inspect(d.w,d.rev,uid,library=d.lib,key=d.key,limit=48)
    require(result["target"]==uid and result["terminalMapping"]=="unknown","correspondence.binding",uid)
    d.remember()
    d.focus=d.design_port=uid
    d.scope=d.book.principal(uid)
    d.study=d.last_route=None
    d.steps=[]
    d.proof_index=0
    d.original=d.original_title=d.original_note=""
    d.original_pos=0
    d.proofs=list(d.book.proofs[uid])
    d.task="C3"
    rows=[]
    jumps={}
    for x in result["rows"]:
        record=x.get("component") or {}
        kind=record.get("kind")
        label={"PCB":"版图器件","SCH_PAGE":"原理图提及","SCH":"原理图"}.get(kind,"资料提及")
        located=x["status"]=="located"
        if located and record:
            proof=dict(doc=x["doc"],sha=x["sha"],index=record["index"],nativeRole="designator",
                       designator=record["ref"],occurrence=record["id"],medium=label)
            d.proofs.insert(0,proof)
        trace=" / ".join((s.get("name") or s["kind"]) for s in reversed(record.get("chain",[])))
        detail=(trace+"　原件第 "+str(record["rawLine"])+" 行" if located and record else
                "尚未定位到器件")
        if x.get("target") and located:
            t=x["target"]
            jumps[(x["doc"],x["sha"],t["design"]["member"],t["id"])]=t
        rows.append(node(str(x["index"]),label+" "+record.get("ref",""),detail,
                         tag="可定位器件" if x.get("target") else "仅作线索",
                         tone="" if x.get("target") else "undecided"))
    d.menu=rows
    d.paging=("menu",0,len(rows))
    count=len(jumps)
    title=d.book.path(uid,2)
    d.view=cards(title,rows,limit=d.limit,note="正式端口指向资料中的提及。端子、实物连接和方向仍待查。")
    if d.pcb:
        d.last_design=d.pcb.design
        d.pcb=None
    if result["next"] is not None:
        return d.say("引用数量超过本次核对范围，不能确定唯一归属。未跳转到器件。")
    if count==1 and any(x.get("error") or x["status"]=="unresolved" for x in result["rows"]):
        return d.say("仍有未核实的引用。不能确定唯一器件，没有跳转或绑定端子。")
    if count==1:
        target=next(iter(jumps.values()))
        if any(x.get("component") and (x.get("doc"),x["component"]["id"])!=
               (target["design"]["doc"],target["id"]) for x in result["rows"]):
            # A direct layout occurrence cannot overrule a different sheet or library occurrence.
            from . import placements
            row,=placements._investigate(d,dict(ids=[uid]))
            aligned=placements._layout(row)
            if row.get("reason") or not aligned or aligned["id"]!=target["id"]:
                return d.say("不同资料提及无法核对为同一设计实例。未选择版图器件，也未绑定端子。")
        if not re.search("只看依据|只查来源|不跳转|别切换|不要跳转|不展开",q):
            board=Board(d,target["design"])
            require(target["id"] in board.parts,"view.entity","cited component missing")
            from .port_path import bind
            bind(board,uid,target["id"],"版图引用")
            d.pcb=board
            board.component(target["id"])
            d.task="B2"
            model=board.parts[target["id"]]["label"].get("model")
            return d.say(title+" 的引用唯一定位到 "+board.data["name"]+" 内的器件。"+
                         ("型号 "+model+"。" if model else "")+"未把它绑定为具体焊盘，也未推断实物。")
        return d.say(title+" 的引用可以定位到一件版图器件。尚未证明端子映射。")
    if count>1:
        return d.say(title+f" 的记录指向 {count} 件不同版图器件，暂时保留分歧。未指定具体焊盘。")
    if any(x.get("component",{}).get("kind")=="SCH_PAGE" for x in result["rows"]):
        return d.say("只定位到原理图提及，没有足够依据选定版图器件。相同位号不能证明端子映射。")
    return d.say(f"已检查 {result['total']} 处资料提及。没有可唯一定位的版图器件。未自动匹配。")


def design_files(d):
    """Only present snapshot names. Source metadata is never guessed from the filename."""
    if not d.lib:
        return {}
    allowed=d.config.get("review_sources",{})
    return {doc:PurePosixPath(d.source_name(doc)).name for doc,b in d.state["bindings"].items()
            if b.get("snapshot") and b.get("ext") in (".epro",".epro2")
            and (d.config.get("draft") or doc in allowed)}


def identify(d,q):
    docs=design_files(d)
    from ..source_choice import file_hits
    paths={doc:d.source_name(doc) for doc in docs}
    exact=file_hits(paths,q)
    if exact or re.search(r"\.epro2?(?![a-zA-Z0-9_])",q,re.I):
        return exact
    terms=[]
    for doc,title in docs.items():
        label=re.sub(r"_\d{4}-\d{2}-\d{2}(?:[ _].*)?$","",PurePosixPath(title).stem)
        label=label.removeprefix("ProPrj_")
        if label and (file_hits({doc:label},q) if len(label)>2 else re.fullmatch(
                r"(?:请|帮我)?(?:打开|查看|切换到|看|进入|核对|定位|去)?\s*"+re.escape(label)+
                r"\s*(?:的)?(?:设计文件|设计图|版图)",q,re.I)):
            terms.append((doc,label))
    # Keep every same-name revision. A longer exact mention can qualify a shorter prefix.
    return [doc for doc,s in terms if not any(s.casefold() in longer.casefold() and len(s)<len(longer) and
            not hit(s,q.replace(longer," ")) for _,longer in terms)]


def stored(d):
    from ..model_board import catalog
    saved=[e for e in catalog(d.state) if e["doc"] in design_files(d)]
    if not saved:
        if d.book.layout_ids:
            d.view=cards("内部设计待复核",[])
            return d.say("设计依据已失效，未将旧焊盘和端子显示为正式工程对象。可以先核对资料换版。")
        return d.say("未找到已经入模的版图。请先打开一份设计原件。")
    if len(saved)==1:
        e=saved[0]
        d.pcb=Board(d,{k:e[k] for k in ("doc","member","sha")})
        if d.pcb.net_scope:
            d.pcb.projection(True)
        return d.pcb.home()
    if d.pcb:
        d.last_design=d.pcb.design
        d.pcb=None
    d.menu=[]
    d.stored={}
    for e in saved:
        b=d.state["bindings"][e["doc"]]
        link=next(l for l in b["links"] if l["id"]==e["model"] and l["role"]=="NativeDesignMember")
        d.stored[e["model"]]={k:e[k] for k in ("doc","member","sha")}
        line=link["locator"].get("line")
        d.menu.append(node(e["model"],link["label"] or "未命名版图",
                           PurePosixPath(d.source_name(e["doc"])).name,tag=("局部 · " if "netScope" in e else "")+
                           (f"第 {line} 行" if line else "打开版图")))
    d.paging=("stored",0,len(d.menu))
    d.view=cards("已建版图",d.menu,limit=d.limit)
    d.view["storedLayouts"]=True
    return d.say(f"已保存 {len(d.menu)} 张版图。可以说名称或当前组的第几张，不把板内归属当作整机连接。")


def navigate(d,q):
    from .turns import targets
    if not d.lib:
        return
    has=lambda p:re.search(p,q,re.I)
    if has(r"已建(?:模的|好的|的)?版图|保存的版图|入模的版图|设计草稿列表"):
        return stored(d)
    if not d.pcb and d.paging and d.paging[0]=="stored" and not has("下一组|上一组"):
        from .turns import number
        candidates=[n for n in d.menu if hit(n["name"],q)]
        if m:=has(r"第\s*([零一二三四五六七八九十两\d]+)\s*(?:张|项|个|幅)"):
            pos=number(m[1])-1
            if not 0<=pos<len(d.view["nodes"]):
                return d.say("这一组没有这一张版图。")
            selected=d.view["nodes"][pos]
            if candidates and selected not in candidates:
                return d.say("版图名称与当前组的位置不一致，未切换。")
            candidates=[selected]
        if len(candidates)>1:
            return d.say("有多张同名版图。请说明这一组的第几张。")
        if len(candidates)==1:
            d.pcb=Board(d,d.stored[candidates[0]["id"]])
            if d.pcb.net_scope:
                d.pcb.projection(True)
            d.paging=None
            return d.pcb.home()
    if has(UP) and (d.pcb or real_parts(d)):
        return system(d)
    if d.pcb and d.pcb.from_port and has(r"^(回到|返回|退回|回)(?:正式|系统|工程)?端口$"):
        d.design_port=d.pcb.from_port["anchor"]["port"]
        d.pcb.check()
        d.last_design=d.pcb.design
        d.pcb=None
        from .analysis import neighbors
        return neighbors(d,d.design_port)
    if has("回到.*版图|返回.*版图|回到.*大图|原来的版图|初始版图|最初的版图|回到扫描板") and not d.pcb:
        selected=d.last_design
        if d.entry and d.key==d.lib.default and (not selected or has("初始|最初|扫描板")):
            selected=d.entry.get("design")
        if selected:
            d.pcb=Board(d,selected)
            d.design_port=None
            return d.pcb.home()
    if real_parts(d):
        from . import formal
        if reply:=formal.turn(d,q):
            return reply
    if has(FORMAL) and (has(GO) or has(DESIGN) or "端口映射" in q) or (
            not d.pcb and has(DESIGN) and has(GO) and (d.book.find(q,("port",)) or
                d.design_port and has("对应|引用|这个端口|它的|其.*版图|该端口") and not identify(d,q))):
        if not real_parts(d):
            return d.say("未找到有原工程记录的正式端口，不能用器件名称代替。")
        rest=q
        for a,b,_ in reversed(d.book.find(q,("part","port"))):
            rest=rest[:a]+" "+rest[b:]
        if re.search("[A-Za-z0-9_]",rest):
            return d.say("没有完整识别端口或部件名。未使用上次的端口代替。")
        ids=targets(d,q,("part","port"))
        if isinstance(ids,dict):
            return ids
        return port_read(d,q,ids)
    if has(r"(?:列出|有哪些|哪些|查看|所有|全部|可用的).*(?:设计文件|版图文件|板卡文件)|(?:设计文件|版图文件)列表"):
        docs=design_files(d)
        if not docs:
            return d.say("这里还没有可核对的原生设计文件。")
        if d.pcb:
            d.last_design=d.pcb.design
            d.pcb=None
        d.member_doc=d.design_port=None
        d.menu=[node(doc,title,"设计原件 · 快照 "+d.state["bindings"][doc]["sha256"][:10])
                for doc,title in sorted(docs.items(),key=lambda pair:pair[1])]
        d.proofs=[]
        d.steps=[]
        d.study=d.last_route=None
        d.view=cards("已授权设计文件",d.menu,limit=d.limit)
        d.paging=("design",0,len(d.menu))
        return d.say(f"有 {len(d.menu)} 份设计文件。告诉我文件名或想看当前组的哪一份。")
    if not d.pcb:
        if d.paging and d.paging[0]=="design":
            from .turns import ORDINAL,number
            m=re.search(ORDINAL,q)
            if m and 0<number(m[1])<=len(d.view["nodes"]):
                return choose(d,d.view["nodes"][number(m[1])-1]["id"],q)
        if d.member_doc:
            if not has("下一组|上一组|返回|回到|取消|只看工程|工程总图") and (any(hit(n["name"],q) for n in d.menu) or re.search(r"\d+\s*行|第.+(?:张|项|个|幅)",q)):
                return choose(d,d.member_doc,q)
            if not has("下一组|上一组"):
                d.member_doc=None
        if has(r"版图|设计文件|设计图|\.epro2?(?![a-zA-Z0-9_])"):
            docs=identify(d,q)
            if len(docs)==1:
                return choose(d,docs[0],q)
            if len(docs)>1:
                return d.say("设计名称对应多份文件或版本。请使用含版本的完整文件名。")
    return None


def member_selection(d,doc,members,q):
    """Names can repeat inside a design. Apply every spoken qualifier, using the visible group only."""
    from .turns import number
    line=re.search(r"第?\s*([0-9]+)\s*行",q)
    ordinal=re.search(r"第\s*([零一二三四五六七八九十两\d]+)\s*(?:张|项|个|幅)",q)
    names=[m for m in members if hit(m["name"],q)]
    choices=names or members
    if not names and re.search(r"PCB\w+",q,re.I):
        return []
    if line:
        choices=[m for m in choices if m["line"]==int(line[1])]
    if ordinal:
        current=bool(d.member_doc==doc and d.paging and d.paging[0]=="members")
        pos=number(ordinal[1])-1
        if not current or not 0<=pos<len(d.view["nodes"]):
            return []
        member=d.view["nodes"][pos]["id"]
        choices=[m for m in choices if m["id"]==member]
    if line or ordinal or names:
        return choices
    return members if len(members)==1 and not re.search("列表|哪些",q) else []


def choose(d,doc,q):
    sha,_=refresh.read(d.lib,d.key,d.state,doc)
    members=board_view.boards(d.w,d.rev,doc,sha)["members"]
    if not members:
        return d.say("该文件没有可独立核对的版图。我没有用原理图冒充版图。")
    matches=member_selection(d,doc,members,q)
    if len(matches)==1:
        d.pcb=Board(d,dict(doc=doc,sha=sha,member=matches[0]["id"]))
        d.member_doc=d.design_port=d.paging=None
        return d.pcb.home()
    if d.pcb:
        d.last_design=d.pcb.design
        d.pcb=None
    d.member_doc=doc
    shown=matches or members
    d.menu=[node(x["id"],x["name"],"原件第 "+str(x["line"])+" 行") for x in shown]
    d.paging=("members",0,len(d.menu))
    d.view=cards("文件中的独立版图",d.menu,limit=d.limit)
    if len(matches)>1:
        return d.say(f"有 {len(matches)} 张同名或同时选中的版图。请说原件行号或这一组里的第几张。")
    return d.say(f"文件中有 {len(members)} 张独立版图。请说明图名、原件行号或这一组里的第几张。")
