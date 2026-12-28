"""Spoken requests for one explicitly identified, complete design net."""
import re

from . import board_review, mutations
from .scenes import node

NOUN=r"(?:网络|同网|电气网|信号网|网)"
CURRENT=r"(?:当前(?:选中)?的?|选中的?|这一?(?:个|条)|刚才(?:选中)?的?|这个|本)(?:单一?)?"+NOUN
ACTION=r"(?:建模|建立模型|建立局部模型|生成局部模型|加入(?:局部)?(?:草稿|模型)|入模|补入(?:局部)?(?:草稿|模型))"
PREFIX=r"(?:请你|请|帮我|给我|先|单独|仅|只|想|我要|我想|能否|可以|试着|尝试|让|预览|一下|按|对|给|把|将|为|给出|依据)*"
SUFFIX=r"(?:的|做|局部|单独|进行|建立|建模|模型|预览|一下|试试|吗|吧|呢)*"
NEGATE=r"不要|先别|不用|拒绝|不想|暂不|不许|不建|别给|别把|不要再|取消|不允许|请勿|不需要|不做|假如|假设|比如|举例"
WANT=r"建模|入模|建立.*模型|加[入到].*(?:草稿|模型)|补入|写入|生成(?:.*模型|拓扑|设计)|建立(?:拓扑|连接)|局部.*预览"


def _select(board,text):
    """The selection must still be on screen. A stale net_id is not a deictic reference."""
    scene=board.d.view.get("designReview") or {}
    q=re.sub(r"\s+","",text)
    if re.fullmatch(PREFIX+r"(?:"+CURRENT+SUFFIX+"|"+ACTION+CURRENT+r"(?:吧|吗|呢)?)",q):
        key=board.net_id
        if scene.get("mode")=="net" and scene.get("network")==key and key in board.nets:
            return key
        return None
    # Keep the literal name intact, including punctuation and internal spaces.
    matches=set()
    for net in board.pin_nets+board.data["excluded"]:
        name=net["name"]
        if name=="未命名网络":
            continue
        label=r"\s*(?:网络|网)\s*"+re.escape(name)+r"\s*"
        if (re.fullmatch(PREFIX+label+SUFFIX,text) or
                re.fullmatch(PREFIX+ACTION+label+r"(?:吧|吗|呢)?",text)):
            matches.add(net["id"])
    if len(matches)==1:
        return next(iter(matches))


UNDO=r"(?:请|帮我|给我|先|我要|我想)*(?:撤销|撤回|回退)(?:刚才|上次|上一次|先前|最新|刚刚|最近一次|最后一次|这次|的)*(?:局部网络建模|网络建模|局部建模|网络补入|补入的网络|补入网络|加入的网络|已建网络|网络修改|添加的网络|新增的网络)(?:吧|操作|修改)?"
GENERIC_UNDO=r"(?:请|帮我|先)*(?:撤销|撤回|回退)(?:刚才|上次|上一步|上一次|这次|最近一次|的|修改|操作)*"


def undo(d,q):
    if not re.search(r"撤销|撤回|回退",q):
        return
    explicit=bool(re.fullmatch(UNDO,q))
    if not explicit and not (d.pcb and d.pcb.net_scope and re.fullmatch(GENERIC_UNDO,q)):
        if re.search("建模|局部网|补入.*网|网络",q):
            return d.say("没有撤销操作。要撤回最近一次局部网络建模，请说明要撤销局部建模。")
        return
    from ..network_undo import identify
    design,_,_=identify(d.w,d.rev,d.state)
    if d.pcb and d.pcb.design!=design:
        return d.say("最近一次局部建模在另一张版图上，未撤回。请先核对已建版图。")
    d.task="E4"
    return mutations.propose(d,dict(kind="network_undo",**design))


def _extra_target(d,q):
    """An unconsumed part identifier cannot widen a request to the whole board."""
    if not re.search(board_review.TOKEN,q):
        return False
    if not re.search(r"版图|整板",q):
        return True
    from pathlib import PurePosixPath
    from .designs import identify
    permitted=set()
    if d.pcb:
        permitted.add(d.pcb.data["name"])
    for doc in identify(d,q):
        src=PurePosixPath(d.source_name(doc))
        name=re.sub(r"_\d{4}-\d{2}-\d{2}(?:[ _].*)?$","",src.stem)
        permitted.update((str(src),src.name,src.stem,name,name.removeprefix("ProPrj_")))
    for label in sorted(filter(None,permitted),key=len,reverse=True):
        q=re.sub(r"(?<![a-zA-Z0-9_$])"+re.escape(label)+r"(?![a-zA-Z0-9_$])"," ",q,flags=re.I)
    return bool(re.search(board_review.TOKEN,q))


def turn(d,q):
    board=d.pcb
    if response:=undo(d,q):
        return response
    if board and board.net_scope:
        if re.fullmatch(r"(?:回到|切到|返回|查看|展开|显示|看)(?:当前|这张|版图的)?(?:完整|全部)?(?:原件|原始)(?:引脚|版图|引脚图|网络|网络图)?",q):
            board.check()
            board.projection(False)
            return board.home()
        if re.fullmatch(r"(?:回到|切到|返回|查看|展开|显示|看)(?:当前|这张|版图的)?(?:已建|已存|保存的|局部|已建的局部)(?:模型|草稿|网络|网络图)",q):
            board.check()
            board.projection(True)
            return board.home()
        if re.fullmatch(r"(?:现在|当前|这张版图|局部|设计|这个|已建)*(?:模型|草稿|建模)(?:里|中|的)?(?:已建|有多少|包含哪些|包括哪些|覆盖多少|覆盖范围|范围|还缺什么|还有多少)(?:个网|网|网络)?",q):
            board.check()
            outside=board.net_scope["outside"]
            n=len(board.net_scope["networks"])
            return d.say(f"局部草稿含 {n} 个网、{len(board.model_parts)} 个器件。另有 {outside['nets']} 个网和 {outside['pads']} 个焊盘未入模。未判断实物导通。")
    from . import network_sets
    if response:=network_sets.turn(d,q):
        return response
    if not re.search(WANT,q):
        return
    if not re.search(r"网络|同网|信号网|电气网|这条网|当前网|局部网|单网",q):
        # A part, net label, ordinal or a qualified fragment is not permission
        # to fall through to a whole-board proposal on an unrelated default.
        if board and not re.search(r"整机|物料|料表|工程|流程|系统|状态机|手册|BOM",q,re.I):
            narrow=re.search(r"器件|元件|位号|端点|焊盘|芯片|两端|引脚|部分|局部|这组|本组|第.{1,4}项",q)
            name=_extra_target(d,q)
            if narrow or name or re.search(NEGATE,q):
                return board_review.hold(board,"未按整板建模。请明确网络名，或指定器件并说明要核对哪些网络。")
        return
    if re.search(NEGATE,q):
        return d.say("未发起网络建模，也没有改动草稿。")
    if not board:
        return d.say("请先打开一张版图和具体网络，避免把不同版图的同名网络合并。")
    board.check()
    if not d.config.get("draft"):
        return d.say("当前副本仅用于调查，不能写入设计模型。")
    if board.modeled and not board.net_scope:
        return d.say("当前已有整板草稿，不会用局部网络覆盖它。")
    if board.awaiting:
        return d.say("旧模型依据尚未复验，未发起补入。")
    key=_select(board,q)
    if key is None:
        return board_review.hold(board,"没有唯一选定一个完整网络。请先查看一个网络，再说“预览当前网络建模”。不会改为整板建模。")
    gap=next((row for row in board.data["excluded"] if row["id"]==key),None)
    if gap:
        anchor=gap.get("investigationPart")
        if anchor and d.state["bindings"][board.design["doc"]]["ext"]==".epro2":
            from . import net_review
            board.remember()
            if board.pad_mode:
                board.projection(False,keep_history=True)
            net_review.show(board,anchor,net=key,gaps_only=True)
            return d.say("未建模。"+d.answer)
        if gap["reason"]=="incomplete":
            return board_review.hold(board,"网络有未核实的器件、引脚或焊盘归属，未建模。")
        return board_review.hold(board,"这个网络没有两个已核实的不同器件，未建模。")
    if board.net_scope and key in board.net_scope["networks"]:
        return d.say("该网络已在当前局部草稿中，未重复写入。")
    d.task="A4"
    return mutations.propose(d,dict(kind="network",nets=[key],**board.design))


def describe(r):
    if r["unchanged"]:
        return "局部网络","网络已在草稿内，未重复写入。",[],"",False
    old=r["previous"]
    outer=r["outside"]
    title="补入板内网络" if old else "局部网络建模"
    note="只记录焊盘入网，不新增系统端口或板间连线。"
    rows=[node(row["net"],row["name"],f"{row['components']} 件 · {row['pads']} 个焊盘",tag=f"原件第 {row['line']} 行")
          for row in r["added"]]
    rows.append(node("outside","保留在原件",f"{outer['nets']} 个其他网络 · {outer['pads']} 个其他焊盘",tone="warning"))
    if old:
        rows.append(node("existing","已建网络",f"保留原有 {old} 个网络"))
    message=f"只补入 {len(r['added'])} 个网，保留已有范围。" if old else f"只建 {r['nets']} 个网的局部草稿。"
    message+=f"合计 {r['components']} 个器件、{r['pads']} 个焊盘。"
    if len(r["added"])>1:
        message+=f"另有 {outer['nets']} 个网未入模。"
        note="确认作用于整批。说“只保留本组第一项”可重新预览。只记录板内焊盘入网。"
    if r["connectors"]:
        message+=f"含 {r['connectors']} 个连接器。"
    if not r["eligible"]:
        message+="会影响其他证据、路径或约束，不能写入。"
    return title,message,rows,note,r["eligible"]
