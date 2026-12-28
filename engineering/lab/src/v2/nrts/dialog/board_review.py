"""Bounded views of a single native board. Only positions in a pinned response are actionable."""
import re

from .scenes import cards
from . import analysis

SOURCE=r"出处|依据|证据|哪一行|原文|原行|引用|哪里来的|来源"
POS=r"(?:请|帮我)?(?:查看|打开|只看|看|查|核对|显示|追踪|展开)?(?:本组|这组|当前组)?第\s*([零一二三四五六七八九十两\d]+)\s*"


def clear(d):
    d.proofs=[]
    d.original=d.original_title=d.original_note=""
    d.original_pos=d.proof_index=0


def identity(board):
    partial=board.net_scope
    return dict(board.design,name=board.data["name"],parent=board.data.get("parent"),
                **(dict(partial=True,modeledNets=len(partial["networks"]),outside=partial["outside"]) if partial else {}),
                file=board.d.source_name(board.design["doc"]),pads=board.pad_mode,returnable=bool(board.parent_desk))


def component(board,uid):
    from .board import model, description
    p=board.parts[uid]
    label=p["label"]
    return dict(id=uid,ref=p["ref"],model=model(p) or "型号待查",label=description(p),
                line=p["line"],value=label.get("value") or "",connector=bool(label.get("connector")),
                networks=len(board.on[uid]))


def contact(board,net,e):
    row=board.nets[net]
    part=board.parts[e["part"]]
    return dict(part=e["part"],ref=part["ref"],number=e["number"],id=e["pad"],
                line=e["line"],pin=e.get("pin"),pinLine=e.get("pinLine"),
                net=net,name=row["name"],netLine=row["line"],total=len(row["ends"]))


def render(board,*,folded=0,other=0):
    """Nothing here infers pin identity, signal flow, or an internal device path."""
    view=board.d.view
    selection=board.selected
    scope=identity(board)
    mode=board.mode
    contacts=[]
    shared=[]
    ids=[]
    if mode in ("home","group"):
        ids=selection
    elif mode=="component":
        ids=[board.part]
        contacts=[contact(board,k,e) for k,e in selection]
    elif mode=="net":
        ids=list(dict.fromkeys(e["part"] for e in selection))
        contacts=[contact(board,board.net_id,e) for e in selection]
    elif mode=="pair":
        ids=[board.args["a"],board.args["b"]]
        for n in selection:
            # One representative per side on the comparison chart. A network view
            # enumerates every contact and preserves duplicates by exact pad key.
            shared.append(dict(id=n["id"],name=n["name"],line=n["line"],total=n["total"],
                               left=contact(board,n["id"],n["left"][0]),leftCount=len(n["left"]),
                               right=contact(board,n["id"],n["right"][0]),rightCount=len(n["right"])))
    view["designReview"]=dict(scope,mode=mode,parts=[component(board,k) for k in ids],
        contacts=contacts,shared=shared,origin=board.args.get("origin"),network=board.net_id,
        include=board.include,folded=folded,other=other,offset=board.offset,
        available=board.available,shown=len(selection),previous=board.offset>0,
        next=board.offset+len(selection)<board.available)


def hold(board,reason,*,pending=None,title="需明确范围",rows=()):
    """A failed new lookup cannot inherit previous references or an actionable selection."""
    d=board.d
    clear(d)
    board.selected=[]
    board.pending=pending
    board.part=board.net_id=None
    board.mode,board.args="home",{}
    board.width=board.offset=board.available=0
    d.view=cards(title,list(rows),limit=d.limit,note="没有沿用前一个对象的原文。")
    return d.say(reason)


def endpoint_proof(board,net,end):
    return dict(board.proof(end["index"]),
                designContext=dict(identity(board),part=component(board,end["part"]),
                                   contact=contact(board,net,end)))


def source(board,net,end):
    d=board.d
    clear(d)
    d.proofs=[endpoint_proof(board,net,end)]
    return analysis.reference(d)


def order(board,q):
    """Ordinal actions always refer to the current bounded page, never global positions."""
    from .turns import number
    match=re.fullmatch(POS+r"(对器件|个器件|个部件|个网络|条网络|个端点|个端子|个焊盘|个引脚|对|个|条|项)"
                       r"(?:的)?(共同网络|器件|网络|原文|依据|来源|位号原文|型号原文|型号依据)?",q)
    if not match:
        return None
    d=board.d
    if "designReview" not in d.view:
        return hold(board,"当前没有打开可定位的版图分组。请先返回相应图面。")
    i=number(match[1])-1
    target,what=match[2],match[3] or ""
    quote=bool(re.search(SOURCE,what))
    mode=board.mode
    active=board.selected
    board.remember()
    if target.startswith("对") and mode=="home" and what in ("","共同网络"):
        if 0<=i<len(d.view["links"]):
            item=d.view["links"][i]
            return board.pair(item["a"],item["b"])
    elif target in ("个器件","个部件") or (target in ("个","条","项") and mode in ("home","group")):
        parts=d.view["designReview"]["parts"]
        if 0<=i<len(parts) and what in ("","原文","依据","来源","位号原文","型号原文","型号依据"):
            uid=parts[i]["id"]
            if quote:
                return board.part_reference(uid,what)
            return board.component(uid)
    elif target in ("个","条","项","个网络","条网络") and mode=="pair":
        if 0<=i<len(active) and what in ("","网络"):
            return board.net(active[i]["id"])
    elif (mode in ("component","net") and target in ("个","条","项","个端子","个端点","个焊盘","个引脚")
          and 0<=i<len(active)):
        if board.pad_mode and target in ("个端子","个引脚"):
            return hold(board,"当前仅有焊盘归属，未核对引脚。可返回后按焊盘查原文。")
        net,end=active[i] if mode=="component" else (board.net_id,active[i])
        if what in ("原文","依据","来源"):
            return source(board,net,end)
        if what=="器件" or (mode=="net" and not what):
            return board.component(end["part"])
        if what in ("","网络"):
            return board.net(net,end["pad"])
    return hold(board,"本组没有可唯一对应的这一项。请返回后按当前图中的顺序指定。")

# Stop at Chinese delimiters, but keep the entire reference inside each Latin token.
# "U1-A" must not silently be read as U1. An endpoint like AN34 belongs to its own
# role even if the board also contains a component called AN34.
TOKEN=r"[a-zA-Z0-9_$+#.Ωµμ%][-a-zA-Z0-9_$+#.Ωµμ%/]*"
NUM=r"(?:编号|号|为|是|叫)?\s*[#＃]?\s*"
WORD=r"(?<![a-zA-Z0-9_$#+.μµΩ/-])"
EXPLICIT=r"(?:引脚|焊盘|管脚|端子|脚位|端口)"
PAIR=r"和|与|共同|同网|对比|比较|之间|相连|怎么连|关系|共用"


def index(board):
    """Use a reverse name index within this design projection, not across files."""
    from collections import defaultdict
    board.terms=defaultdict(list)
    board.refs=defaultdict(list)
    board.networks=defaultdict(list)
    board.keys=set()
    for u,p in board.parts.items():
        board.refs[p["ref"].casefold()].append(u)
        for term in dict.fromkeys([p.get("scheduleModel"),*(p["label"].get(k) for k in
                                  ("model","value","libraryPart","libraryTitle","libraryValue"))]):
            if term and term not in ("*","-"):
                board.terms[term.casefold()].append(u)
    for u,n in board.nets.items():
        board.networks[n["name"].casefold()].append(u)
    board.keys.update((*board.refs,*board.terms,*board.networks))
    board.complex=sorted((k for k in board.keys if not re.fullmatch(TOKEN,k)),key=len,reverse=True)


def identifiers(board,text):
    taken=[]
    folded=text.casefold()
    for name in board.complex:
        if len(name)<2 or name not in folded:
            continue
        for m in re.finditer(WORD+re.escape(name)+r"(?![a-zA-Z0-9_])",text,re.I):
            if any(i<m.end() and j>m.start() for i,j,_ in taken):
                continue
            taken.append((m.start(),m.end(),m[0]))
    for m in re.finditer(TOKEN,text):
        if any(i<m.end() and j>m.start() for i,j,_ in taken):
            continue
        taken.append((m.start(),m.end(),m[0]))
    return [s for _,_,s in sorted(taken)]


def split(board,q):
    """Tag explicit contact positions before resolving other designations or net names."""
    marks=[]
    text=q
    for m in re.finditer(EXPLICIT+r"\s*"+NUM+"("+TOKEN+")",text):
        marks.append((m.start(1),m.end(1),m[1]))
    if not marks:
        for m in re.finditer(WORD+"("+TOKEN+r")\s*(?:号)?"+EXPLICIT,text):
            word=m[1]
            if word.casefold() in board.refs and not any(
                    s.casefold() in board.refs for s in identifiers(board,q[:m.start()])):
                continue
            marks.append((m.start(1),m.end(1),word))
    for a,b,word in reversed(marks):
        text=text[:a]+" "+text[b:]
    return text,[s for _,_,s in marks]


def lookup(board,q):
    """Resolve only identities within the current board; unmatched names are not ellipses."""
    text,contacts=split(board,q)
    text=re.sub(r"(?:第|原件|原行)\s*\d+\s*行"," ",text)
    refs=[]
    terms=[]
    nets=[]
    missing=[]
    for token in identifiers(board,text):
        k=token.casefold()
        roles=sum(k in group for group in (board.refs,board.terms,board.networks))
        if roles>1 and k in board.networks and re.search(r"(?:网络|网名)\s*"+re.escape(token),text,re.I):
            nets.extend(board.networks[k])
        elif (roles>1 and k in board.networks and not re.search(
                r"(?:器件|位号|芯片|型号|部件)\s*"+re.escape(token),text,re.I)):
            missing.append(token)
        elif k in board.refs:
            refs.extend(board.refs[k])
        elif k in board.terms:
            terms.extend(board.terms[k])
        elif k in board.networks:
            nets.extend(board.networks[k])
        else:
            missing.append(token)
    unique=lambda xs:list(dict.fromkeys(xs))
    return unique(refs),unique(terms),unique(nets),contacts,missing


def resolve(board,q,quote):
    """Location, comparison, source and drill-down use the same single-scope resolver."""
    d=board.d
    refs,terms,nets,contacts,missing=lookup(board,q)
    match=re.search(r"(\d+)\s*行",q)
    line=int(match[1]) if match else None
    has=lambda pat:re.search(pat,q,re.I)
    if missing and not contacts and (has(EXPLICIT) or (board.part and
            (has("连到|接到|高亮|只看") or len(missing)==1 and q.strip()==missing[0]))):
        # A pin given without a prefix may be used only when bound to the named
        # component. Never substitute an unknown participant of a comparison.
        owner=refs[0] if len(refs)==1 else (board.part if not refs else None)
        if len(missing)==1 and not has(PAIR) and owner and any(
                e["number"].casefold()==missing[0].casefold() for _,e in board.pins[owner]):
            contacts,missing=missing,[]
    if missing:
        return hold(board,"当前版图未找到“"+missing[0][:50]+"”的确切记录。请核对位号、端子或完整网名，没有使用上一个对象。")
    if refs and terms:
        qualified=[u for u in refs if u in terms]
        if not qualified:
            return hold(board,"位号和型号没有指向同一器件。请核对这张版图的原件。")
        if len({board.parts[u]["ref"] for u in refs})>1:
            return hold(board,"请分别确认每个位号对应的型号，再比较两个器件。")
        refs=qualified
    elif terms:
        if len(terms)>1 and not (quote or contacts or line or has(PAIR)):
            matches=[u for u in board.ranking() if u in terms]
            if matches:
                return board.group(matches,"型号或数值匹配")
            return hold(board,"匹配的器件均已折叠。可以明确要求显示连接器。")
        refs=terms
    if line is not None and refs and not contacts:
        refs=[u for u in refs if board.parts[u]["line"]==line]
        if not refs:
            return hold(board,"这个位号与所给的原件行号不一致。")
    if len({board.parts[u]["ref"].casefold() for u in refs})<len(refs):
        return board.duplicates(refs,q)
    if len(nets)>1:
        return hold(board,"这句话对应多个网络。请一次指定一个完整网络名。")
    if len(contacts)>1:
        return hold(board,"请一次指定一个端子编号。")
    if quote and len(refs)==1 and not contacts and not nets and has(PAIR):
        return hold(board,"请为这次引用指定一个器件和字段。没有从两个对象里代选。")
    if len(refs)>2 or (len(refs)>1 and (contacts or quote or nets or terms)):
        return hold(board,"请一次核对一个器件的原文或端点，也可以只指定两个位号比较共同网络。")
    if len(refs)==2:
        return board.pair(*refs)
    owner=refs[0] if refs else board.part
    if contacts:
        if not owner:
            return hold(board,"这个端点没有唯一的所属器件。请同时说明位号和编号。")
        return board.pin(owner,contacts[0],line,quote=quote,network=nets[0] if nets else None)
    if nets:
        uid=nets[0]
        ends=[e for e in board.nets[uid]["ends"] if not refs or e["part"]==owner]
        if not ends:
            return hold(board,"当前资料不能证明这个器件接入所指网络。未展开其他器件。")
        if quote:
            if len(ends)!=1:
                return hold(board,"这个网络有多处端点。请提供位号与端子编号，或在网络里指定一项核对。")
            return source(board,uid,ends[0])
        if refs and len(ends)>1:
            return hold(board,"该器件有多个端点在这个网络上。请说明具体编号，可先查看此网的端点。")
        return board.net(uid,ends[0]["pad"] if refs else None)
    if quote:
        if has(EXPLICIT):
            return hold(board,"请说明具体的端子编号。未沿用先前的原文。")
        if refs or owner and has("型号|位号|器件库|料号|本体"):
            return board.part_reference(owner,q)
        if has("的(?:原文|原行|证据|出处|来源|依据)") and not has(
                "当前|上面|这个|它|该|型号|位号|器件库|物料|这个|这条|本体|刚才"):
            return hold(board,"没有在当前版图定位到唯一器件。请说明位号。")
        return analysis.reference(d)
    if refs and has(PAIR):
        if board.part and owner!=board.part and (has(r"^(?:请|帮我)?(?:再|也|那)?(?:看看?|查|核对)?(?:它|这个|当前)?(?:和|与|跟)") or
                has("和它|与它|与当前|和当前|跟它|跟当前|和这个|与这个")):
            return board.pair(board.part,owner)
        return hold(board,"请说明要比较的两个不同器件。没有用上一个位号补齐。")
    if owner and (refs or has("它的|这个器件|当前器件|端子|型号|焊盘")):
        return board.component(owner)
    return None


def from_atlas(desk,q):
    """An explicit native inspection retains the original contact, never a translated label."""
    from .board import Board
    from ..kernel import require
    mode=None
    if re.fullmatch(r"(?:请|帮我)?(?:打开|看看|查|看|查看|核对|回查|显示|进入|切到)?(?:原始版图|版图原件|设计原件|原件版图|原生版图|版图全景)",q):
        mode="home"
    elif re.fullmatch(r"(?:请|帮我)?(?:从|在)?(?:原件|版图上|原始版图中)?(?:核对|追查|查|看|查看|定位|回查|展开)?"
                      r"(?:当前|这个|选中|选中的)(?:接点|端点|引脚|端子|焊盘)(?:的|所在的?)?(?:版图原件|原件|原始版图|设计原件|版图|网络|全部端点)",q):
        mode="contact"
    elif re.fullmatch(r"(?:查看|核对|查|看|打开|展开)?(?:这个|当前|选中的)(?:器件|芯片)(?:的)?(?:原件|版图|全部接点|全部引脚)",q):
        mode="component"
    if not mode:
        return None
    d=desk.d
    if desk.start.get("network"):
        return d.say("这个会话已限定在指定网络，不能扩展到整块版图。")
    chosen=d.view.get("selection") or {}
    pad=chosen.get("id")
    c=desk.c
    e=c.contacts.get(pad)
    if mode!="home":
        if d.view.get("contactHold") or not e or chosen.get("kind")!="contact" or d.view.get("selectionHidden"):
            return d.say("请先明确图中可见的接点。没有按同名器件代选。")
        require(e["part"]==chosen["part"] and e["net"]==desk.f.net,"view.entity","contact")
    board=Board(d,desk.start["design"])
    board.parent_desk=desk
    if mode=="home":
        d.pcb=board
        return board.home()
    if board.pad_mode:
        board.projection(False)
    candidates=[(k,x) for k,x in board.pins[e["part"]] if x["pad"]==pad and k==e["net"]]
    require(len(candidates)==1 and candidates[0][1]["line"]==e["line"],"view.entity","pinned contact")
    d.pcb=board
    if mode=="component":
        return board.component(e["part"])
    return board.net(e["net"],origin=pad)
