"""Choose a grounded set of whole board nets by asking about an occurrence or a pair."""
import re

from .. import net_intake
from ..kernel import require
from . import board_review, mutations, net_chart
from .scenes import node, scene

COMPLETE = r"(?:已(?:经)?(?:核实|核对|验证|确认|查清)|可(?:以)?(?:验证|核实|建模|入模)|(?:证据|依据|端点|归属)?(?:完整|齐全))"
DESIGN = r"(?:(?:这张|这个|本张|当前的?|该张|这块|本|该)?(?:版图|板上|板内)|整张(?:版图|板)|全板)"
REF = r"[a-zA-Z_$][a-zA-Z0-9_$+#./-]{0,69}"
TARGET = re.compile(
    rf"(?P<board>{DESIGN})|(?P<current>(?:当前|选中|这个|这颗|这两个|选中的两个|当前两个)(?:的)?(?:器件|元件|芯片))|"
    rf"(?:位号|器件|元件|芯片)?(?P<left>{REF})(?:(?:和|与|跟|及|、|到)(?P<right>{REF}))?")
ACTION = r"(?:建模|入模|建立(?:局部)?模型|生成(?:局部)?模型|(?:补入|加入|加到)(?:局部)?(?:模型|草稿))"
NET = r"(?:网络|同网|信号网|电气网|网)"
ASK = r"(?:哪些|哪几(?:个|条)?|多少(?:个|条)?|几(?:个|条)|能否|可否|能不能|可以吗|能建吗|是否|情况|吗|有什么|有何|有什么问题)"
ISSUE = r"(?:有缺口|有问题|不完整|未核实|不能建模|无法建模|无法入模|缺证|待核对|还缺证据)"
FILTER = {"complete":"端点完整","incomplete":"端点待查","other":"未纳入","single":"仅单个器件","empty":"空网","all":"核对范围"}
LABEL = {"complete":"完整","incomplete":"待核","single":"单件","empty":"空网"}
ORD = r"[一二两三四五六七八九十0-9]{1,3}"
LIST = rf"(?:第)?{ORD}(?:项|个|条)?(?:(?:和|与|、|,|，)(?:第)?{ORD}(?:项|个|条)?){{0,11}}"
PICK = re.compile(rf"(?:请|帮我)?(?:只|仅)?(?:保留|预览|建|加入|建模|把|给|对|选择|去掉|去除|排除|移除)(?:本组|这组|当前页)?(?P<list>{LIST})(?:网络|网)?(?:建模|入模|加入草稿|加入模型)?")

def _intent(text):
    """A request outside the recognized scope must never turn into a whole-layout edit."""
    if re.search(r"[A-Za-z0-9_$]\s+[A-Za-z0-9_$]", text):
        return
    q = re.sub(r"\s+", "", text)
    q = re.sub(r"^(?:请你|请问|请|麻烦|帮我|给我|先|我想|我要|能否帮我){0,4}", "", q)
    asked = bool(re.search(ASK, q) or re.match(r"可以|列出|核对|查查|查一下|看看|查看|检查|显示|盘点|找出|只看", q))
    q = re.sub(r"^(?:能否|是否|可以|能不能|列出|核对|查查|查一下|看看|查看|检查|显示|盘点|找出|只看|预览|只|仅|把|给|为|对|按|在){0,5}", "", q)
    front = re.match(ACTION+r"|建(?=已|端点|完整|所有|可验证)", q)
    if front:
        q = q[front.end():]
    target = TARGET.match(q)
    if target:
        q = q[target.end():]
        q = re.sub(r"^(?:之间|附近|周围|上|内|中|的|直接|所接|连接|接入|所在|涉及|关联|相关|能建模|可建模){0,5}", "", q)
    shared = bool(re.search(r"共同|共有|共用|共享|同网",q) or "之间" in text)
    selected = bool(re.search(COMPLETE,q)) and not re.search(ISSUE,q)
    issue = bool(re.search(ISSUE,q))
    pair = target and target["right"]
    sides = target and not target["board"] and re.match(r"两端|两侧|两脚",q)
    if not sides and not re.search(NET,q):
        return
    if pair and not shared:
        return
    if not pair and shared and not (target and target["current"]):
        return
    # Only the explicit prefix or suffix names an operation. Text inside
    # “可以建模的网络” or “哪些还不能建模” cannot trigger an edit.
    ending = re.search(ACTION+r"(?:吧|一下|试试)?$",q)
    if not (asked or front or ending):
        return
    if ending:
        q = q[:ending.start()]
    if asked:
        q = re.sub(ACTION+r"(?=吗$)","",q)
    words = rf"{ISSUE}|{COMPLETE}|{ASK}|{NET}|两端|两侧|两脚|共同|共有|共用|共享|一起|批量|都|全部|所有|的|有|能|可以|可|做|还|只|中|里|给|进行|预览|，"
    if re.sub(words, "", q):
        return
    if not target and not (asked or selected or issue or re.search(r"所有|全部",q)):
        return
    return dict(target=target.groupdict() if target else {}, build=not (asked or issue),
                qualified=selected, mode="incomplete" if issue else "all", shared=shared)


def _active(board):
    meta = board.d.view.get("intakeReview")
    return (meta and board.mode=="network_sets" and meta.get("member")==board.design["member"]
            and meta.get("base")==board.d.rev and meta.get("sha256")==board.design["sha"])


def _scope(board, plan):
    t = plan["target"]
    if t.get("board"):
        return []
    if t.get("current"):
        view = board.d.view.get("designReview") or {}
        pair = plan["shared"] or "两个" in t["current"]
        if view.get("mode") == ("pair" if pair else "component"):
            ids = [p["id"] for p in view["parts"]]
            if len(ids)==(2 if pair else 1):
                return ids
        return
    if not t.get("left"):
        if _active(board):
            return [p["id"] for p in board.d.view["intakeReview"]["components"]]
        return None if plan["build"] else []
    selected = []
    for ref in (t["left"],t["right"]):
        if not ref:
            continue
        options = [k for k,p in board.source_parts.items() if p["ref"].casefold()==ref.casefold()]
        if len(options)!=1 or options[0] in selected:
            return
        selected.append(options[0])
    return selected


def run(reader,w,job,cancelled=None,progress=None):
    return net_intake.review(reader,w,job["base"],job["doc"],job["sha"],job["member"],
                             components=job["components"],cancelled=cancelled,progress=progress)


def _verified(board, checked):
    d = board.d
    summary = checked.summary
    require(d.rev==summary["base"] and board.design==dict(doc=summary["source"], sha=summary["sha256"],
            member=summary["member"]), "network.changed", d.rev)
    board.check()
    d.w.verify_source_blocks(d.state["sources"][board.design["doc"]])


def _warning(summary):
    if not summary["parent"]:
        return "未核实上级板卡，不能建模。"
    if "layout.size" in summary["blockers"]:
        return f"全选共 {summary['batch']['items']} 项，超过 {summary['batch']['limit']} 项，请按器件缩小范围。"
    return ""


def show(board, checked, mode="all", offset=0, *, message=""):
    _verified(board,checked)
    d = board.d
    size = board.width if offset and board.width else net_chart.width_for(d)
    page = checked.page(mode,offset,size)
    board.show("network_sets",dict(checked=checked,mode=mode),offset)
    board.width,board.available = size,page["total"]
    board.net_id=board.part=None
    board.selected=page["rows"]
    d.task="A4"
    names=" 与 ".join(p["ref"] for p in page["components"]) or board.data["name"]
    title=names+" · "+FILTER[mode]
    rows=[]
    for row in board.selected:
        k=row["state"]
        note=f"{row['components']} 个器件 · {row['pads']} 处焊盘入网"
        if k=="incomplete" and row["gapLine"]:
            note=f"待核对原件第 {row['gapLine']} 行"
        elif row["connectors"]:
            note+=f" · 含 {row['connectors']} 个连接器"
        rows.append(node(row["net"],row["name"],note,tag=LABEL[k]+" · 第 "+str(row["line"])+" 行",
                         tone="warning" if k=="incomplete" else ""))
        d.proofs.append(board.proof(row["index"]))
    page_note=(f"第 {offset+1}–{offset+len(rows)} 项，共 {page['total']} 项。" if rows else "当前筛选没有结果。")
    page_note+=_warning(page) or "计入全部连接器。只核对设计归属，尚未编译。"
    d.view=scene(title,rows,kind="list",note=page_note,omitted=page["total"]-len(rows))
    d.view["intakeReview"]=page
    net_chart.apply(board,board.selected,"read",page["total"],offset,focus=[p["id"] for p in page["components"]])
    c=page["counts"]
    count=f"端点完整 {c['complete']} 个网，待核 {c['incomplete']} 个，单件或空网 {c['single']+c['empty']} 个。"
    if page["missingAssignments"]:
        count+=f"另有 {page['missingAssignments']} 处焊盘未定网。"
    if page["unresolvedKeys"]:
        count+=f"原件有 {page['unresolvedKeys']} 个未定位的键。"
    hint=_warning(page)
    if not hint:
        if not c["complete"]:
            hint="没有满足条件的多器件网络。"
        elif not d.config.get("draft"):
            hint="当前工程只读。"
        elif board.awaiting:
            hint="旧模型依据待查，不能追加。"
        elif board.modeled and not board.net_scope:
            hint="整板已有模型，不会被局部结果覆盖。"
        else:
            hint="可说“只建已核实的网络”。"
    if not message and mode!="all":
        n=page["total"]
        if not n:
            return d.say(f"当前范围没有“{FILTER[mode]}”项。"+_warning(page)+"可说“恢复全部网络”。")
        if mode=="incomplete":
            return d.say(f"有 {n} 个网的端点待核，未画成连线。"+_warning(page)+"可说“展开第一项缺口”。")
        if mode=="other":
            return d.say(f"有 {n} 个网未纳入，含端点待核、单件或空网。"+_warning(page))
        count=f"本次有 {n} 个网端点完整，含 {page['batch']['pads']} 个焊盘。"
    if offset:
        return d.say(f"当前是第 {offset+1}–{offset+len(rows)} 项，共 {page['total']} 项。"+_warning(page)
                     +"说“第一项原文”可核对本组第一项。")
    if mode=="all" and c["complete"] and page["foldedComplete"] and not board.include:
        count+=f"完整网中 {page['foldedComplete']} 个需展开连接器才见两端。"
    return d.say(message+count+hint)


def _propose(board,checked,keys):
    _verified(board,checked)
    d=board.d
    if not d.config.get("draft"):
        return d.say("当前工程只读，可以核对网络，不能写入草稿。")
    if board.modeled and not board.net_scope:
        return show(board,checked,message="未覆盖已有整板草稿。")
    if board.awaiting or not checked.summary["parent"]:
        return show(board,checked,message="上级板卡或已有模型依据仍待核对，未发起建模。")
    if not keys:
        return d.say("未选中有完整端点的网络，未发起建模。")
    if not checked.size(keys)["withinBudget"]:
        return d.say("所选网络合计超出单次规模。请指定器件或选择较少网络，未截取部分端点。")
    previous=set(board.net_scope["networks"]) if board.net_scope else set()
    keys=sorted(set(keys)-previous)
    if not keys:
        board.projection(True,keep_history=True)
        board.home()
        return d.say("所选网络都已在局部草稿中，未重复写入。已回到局部草稿。")
    d.task="A4"
    return mutations.propose(d,dict(kind="network",nets=keys,**board.design))


def present(d,job,checked):
    board=d.pcb
    require(board and job["base"]==d.rev and all(board.design[k]==job[k] for k in board.design),
            "network.changed", d.rev)
    s=checked.summary
    if not job["build"]:
        return show(board,checked,job["mode"])
    if s["blockers"]:
        return show(board,checked,message="未建模。")
    if not job["qualified"] and (s["counts"]["complete"]!=s["scoped"] or
            s["missingAssignments"] or s["unresolvedKeys"]):
        return show(board,checked,message="还有缺口，未替你取舍。")
    return _propose(board,checked,[x["net"] for x in checked.rows if x["state"]=="complete"])


def _positions(match,rows):
    from .turns import number
    positions = [number(x)-1 for x in re.findall(ORD,match["list"])]
    if len(set(positions))==len(positions) and all(0<=i<len(rows) for i in positions):
        return [rows[i] for i in positions]


def refine(d,q):
    """Changing a proposed batch always revokes the original ticket, including on ambiguity."""
    p=d.pending
    if not p or p.get("job",{}).get("kind")!="network":
        return
    text=re.sub(r"\s+","",q)
    if m:=re.fullmatch(r"(?:核对|查看|看|追踪|展开)(?:待建|拟建|提议中|预览中|本组)?第("+ORD+
                       r")(?:个|项|条)(?:网络|网)?(?:的)?(?:端点|依据|接点|引脚)?",text):
        from .turns import number
        job=p["job"]
        pos=number(m[1])-1
        visible=d.view.get("netChart",{}).get("rows",[])
        receipt={k:v for k,v in d.review["result"].items() if k!="ticket"}
        d.discard()
        d.review=None
        if not d.pcb or not 0<=pos<len(visible) or visible[pos]["net"] not in job["nets"]:
            return d.say("未选中当前页中的网络。原提议已撤下，没有写入。")
        d.pcb.check()
        require(d.rev==job["base"] and p["key"]==d.key and all(job[k]==v for k,v in d.pcb.design.items()),
                "network.changed",d.rev)
        if d.pcb.pad_mode:
            d.pcb.projection(False,keep_history=True)
        d.pcb.net(visible[pos]["net"])
        d.review=dict(job=job,key=d.key,result=receipt,networkDetail=True)
        return d.say(d.answer+"已暂停整组确认，核对后可说“返回批量预览”。")
    match=PICK.fullmatch(text)
    if not match and not re.search(r"保留|取舍|去掉|去除|排除|移除|第.+(?:建模|入模)",text):
        return
    d.discard()
    d.review=None
    d.candidates=[]
    rows=d.view.get("nodes",[])
    choices=_positions(match,rows) if match else []
    job=p["job"]
    keys=set(job["nets"])
    keep={row["id"] for row in choices or ()}
    if (not keep or not keep<=keys or not d.pcb or p["base"]!=d.rev or p["key"]!=d.key or
            any(job.get(k)!=v for k,v in d.pcb.design.items()) or d.view.get("title")!=p["title"]):
        if d.pcb:
            d.pcb.home()
        return d.say("这些序号不能唯一对应当前页的拟建网络。原提议已撤下，未写入。")
    if re.search("去掉|去除|排除|移除",text):
        keep=keys-keep
    if not keep:
        d.pcb.home()
        return d.say("已撤下全部拟建网络，未写入。")
    d.pcb.check()
    return mutations.propose(d,dict(kind="network",nets=sorted(keep),**d.pcb.design))


def _follow(board,q):
    from .turns import number,NEXT,PREV,SIMPLE
    from . import analysis, net_review
    checked=board.args["checked"]
    d=board.d
    text=re.sub(r"\s+","",q)
    if re.fullmatch(r"(?:显示|展开|包含|带上|折叠|隐藏|收起)(?:全部|所有|这些)?(?:连接器|插座)",text):
        board.include=not bool(re.search("折叠|隐藏|收起",text))
        return show(board,checked,board.args["mode"],board.offset,
                    message="已展开连接器，核对范围不变。" if board.include else "已折叠连接器，仍计入全部接点。")
    if re.fullmatch(r"(?:只看|查看|显示|看|列出|切到|换成)?(?:有缺口|不完整|未核实|缺证|待核|待核对|有问题|被挡住|被拦下)的?(?:网|网络|那些|部分)?",text):
        return show(board,checked,"incomplete")
    if re.fullmatch(r"(?:只看|查看|显示|看|列出|切到|恢复)(?:全部|所有|完整列表|核对范围|原范围)(?:网络|网)?",text):
        return show(board,checked,"all")
    if re.fullmatch(r"(?:只看|查看|显示|看|列出|切到)(?:"+COMPLETE+r")的?(?:网络|网|部分|那些)?",text):
        return show(board,checked,"complete")
    if re.fullmatch(r"(?:只看|查看|显示|看|列出|切到)(?:未纳入|其余|其他|剩余|被排除)的?(?:网络|网|那些|部分)?",text):
        return show(board,checked,"other")
    if re.fullmatch(r"(?:请|看|继续)?(?:"+NEXT+"|"+PREV+r")",text):
        _verified(board,checked)
        return board.page(1 if re.search(NEXT,text) else -1)
    if re.fullmatch(SIMPLE,text):
        d.simple=True
        return show(board,checked,board.args["mode"])
    if re.fullmatch(r"(?:返回|回到|退回)(?:上一步|上级|上一层|上层|原图|原来那张图|原来的图)?",text):
        return board.back()
    pick=PICK.fullmatch(text)
    if pick and not re.search("去掉|去除|排除|移除",text):
        chosen=_positions(pick,board.selected)
        if not chosen or not all(r["state"]=="complete" for r in chosen):
            return d.say("所选项超出当前页或端点不完整，没有删减后建模。")
        return _propose(board,checked,[r["net"] for r in chosen])
    m=re.fullmatch(r"(?:看|查看|查|核对|展开|打开|追踪|看看|为什么)?(?:本组|这组)?第("+ORD+
                   r")(?:个|项|条)(?:网络|网)?(?:的)?(原行|原文|依据|证据|缺口|端点|问题|不能建模)?",text)
    if not m:
        return
    pos=number(m[1])-1
    _verified(board,checked)
    if not 0<=pos<len(board.selected):
        return d.say("本页没有这一项，没有沿用上一次选择。")
    row=board.selected[pos]
    key=row["net"]
    if m[2] in ("原行","原文","依据","证据"):
        board.remember()
        return analysis.reference(d,offset=pos)
    if row["state"]=="complete" and key in board.nets:
        board.remember()
        return board.net(key)
    if row["state"]=="incomplete":
        anchor=row["occurrence"]
        if anchor and row["reason"] in net_review.HINTS:
            board.remember()
            return net_review.show(board,anchor,net=key,gaps_only=True)
        reason=net_review.HINTS.get(row["reason"],"原件归属或网络声明待核对")
        if row["gapIndex"] is not None:
            board.remember()
            d.proofs=[board.proof(row["gapIndex"])]
            analysis.reference(d)
            return d.say(reason+"。"+d.answer)
        position=f"第 {row['gapLine']} 行，" if row["gapLine"] else ""
        return d.say(position+reason+"。没有可独立定位的焊盘记录。可查看本项的网络原行。")
    return d.say("该网没有两个能核实的不同器件。未画出器件间连线。")


def turn(d,text):
    from .network_review import NEGATE
    from . import previews
    board=d.pcb
    if (d.review or {}).get("networkDetail") and re.fullmatch(r"(?:回到|返回|重新|恢复)(?:原来|刚才|整组|网络|局部|建模|批量|的)*(?:预览|提议)",text):
        last,d.review=d.review,None
        job=last["job"]
        require(board and last["key"]==d.key and d.rev==job["base"]
                and all(job[k]==v for k,v in board.design.items()), "network.changed",d.rev)
        board.check()
        return mutations.propose(d,job)
    if board and _active(board):
        if r:=_follow(board,text):
            return r
    if not re.search(r"建模|模型|入模|草稿|已核实|端点完整|可验证|网络缺口|有缺口的网|核实的网",text):
        return
    plan=_intent(text)
    if not plan:
        return
    if re.search(NEGATE,text):
        return d.say("未发起新的建模请求。")
    if not board:
        return d.say("请先定位一张版图，避免把不同板卡的网络混在一起。")
    parts=_scope(board,plan)
    if parts is None:
        return board_review.hold(board,"需要能唯一对应的位号或当前屏幕上的器件。可以问“这张版图哪些网络可以建模”。")
    board.check()
    if d.state["bindings"][board.design["doc"]]["ext"]!=".epro2":
        return d.say("该格式没有可逐行复核的原生焊盘记录，不能按网络批量建模。")
    if plan["build"] and not d.config.get("draft"):
        return d.say("当前工程只读，可以核对网络，不能写入草稿。")
    board.remember()
    if board.pad_mode:
        board.projection(False,keep_history=True)
    job=dict(kind="network_sets",base=d.rev,components=parts,build=plan["build"],
             qualified=plan["qualified"],mode=plan["mode"],**board.design)
    return previews.start(d,job)
