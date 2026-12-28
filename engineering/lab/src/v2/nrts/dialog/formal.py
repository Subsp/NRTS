"""Formal ports and design occurrences. Nothing on this route creates a relationship."""
from collections import Counter
import re

from .. import correspondence
from . import analysis
from .scenes import cards, node

PROOF=r"依据|原文|出处|证据|引用|来源|原行|哪一行"
NEW=r"(?:创建|新建|建立|添加|新增)(?:哪些|什么|几个|多少|新的|新|的)*(?:正式|系统|工程)?端口|(?:哪些|什么|几个|多少)(?:新)?端口.*(?:可|能).*建"
MAP=r"(?:端口|端子|接点|引脚|焊盘).*(?:映射|关联情况|匹配情况|对应关系)|映射"
BUILD=r"^(?:能否|能不能|是否(?:可以)?|可不可以|可以|请|帮我|想|我想|核对|检查|先|一下|当前|这|个|对象|板卡|的|从资料|用现有资料|现在)*(?:建立|创建|生成|构建|补充|补全|形成)(?:新增|新|一张|新的|整机|系统|正式|跨板|连接|的)*(?:拓扑|拓扑图)(?:吗|呢)?$"
STATUS={"one_component":"一件版图器件","multiple_components":"多件版图器件","no_component":"未定位到器件",
        "mention_only":"有提及","partial":"引用不完整","unverified":"依据待复查","snapshot_only":"仅快照"}
# After removing *exact* model labels, do not silently discard any other name.
FILLER=re.compile(r"(?:请问|请|麻烦|帮我|给我|我想|我想知道|能否|想|能不能|可以|可|能|哪些|什么|多少|几个|"
                  r"检查|核对|核实|确认|建立|构建|创建|新增|添加|新建|做|尝试|生成|显示|列出|查看|看看|看|打开|"
                  r"查询|追溯|追查|调查|检查一下|了解|复查|给出|只看|回查|检验|展开|说说|解释|告诉我|指出|"
                  r"当前对象|当前部件|当前板卡|当前选区|当前|选中|这个|它们|它|该|这|本|个|一共|整个|整机|"
                  r"对象|部件|模块|板卡|板上|板子|这块板|全板|全部|所有|直接|现有|是否|有无|没有|有|"
                  r"正式|系统|工程|端口|端子|接点|引脚|焊盘|映射|位号|引用|出处|证据|来源|原文|原行|依据|哪一行|"
                  r"的|与|和|跟|以及|到|从|和它|对应关系|对应|关联情况|匹配情况|情况|在哪里|在哪|来自|哪里|"
                  r"是什么|是|新|还有|呢|吗|吧|呀|啊|一下|[ ：:、，,。；;及/·\s])")


def scope(d):
    """Only an explicit part, a visible port group or a reviewed owner can qualify a short name."""
    v=d.view
    if v.get("reviewOwner") in d.book.parts:
        return v["reviewOwner"]
    if v.get("kind")=="atlas" and d.desk:
        f=d.desk.f
        anchor=f.key if f.explicit else f.anchor or f.scope
        if anchor in d.book.items:
            return d.book.principal(anchor)
    if not d.desk and d.scope in d.book.parts:
        return d.scope


def ports(d):
    return {x["id"] for b in d.state["bindings"].values() for x in b["links"]
            if x.get("origin")=="project" and x.get("field",[])[-1:]==["id"]
            and d.book.items.get(x["id"],{}).get("kind")=="port" and d.book.includes(x["id"])}


def clear_proof(d):
    d.proofs=[]
    d.original=d.original_title=d.original_note=""
    d.proof_index=d.original_pos=0
    d.steps=[]
    d.study=d.last_route=d.design_port=None
    d.pair=[]


def hold(d,message,owner=None):
    clear_proof(d)
    d.paging=None
    d.menu=[]
    d.view=cards("需要明确端口",[],note="未沿用上次选择的引用。")
    if owner:
        d.view["reviewOwner"]=owner
    return d.say(message)


def group_view(d,owner,offset):
    label=d.book.path(owner,2) if owner else "整机"
    d.view=cards(label+" · 正式端口",d.menu,limit=d.limit,offset=offset,
                 note="虚线表示资料引用。端子映射、连接方向和实物适用性待核实。")
    current=d.view["nodes"]
    d.view.update(reviewOwner=owner,formalReview=dict(owner=label,offset=offset,total=len(d.menu),
                  shown=len(current),unique=sum(x["status"]=="one_component" for x in current),
                  mentions=sum(x["status"]=="mention_only" for x in current)))
    d.paging=("formal",offset,len(d.menu))


def reopen(d,frame):
    prior=frame["view"]
    ids=[n["id"] for n in frame["menu"]]
    offset=prior["formalReview"]["offset"]//d.limit*d.limit
    return report(d,ids,prior.get("reviewOwner"),offset=offset,remember=False)


def report(d,ids,owner,*,creating=False,link=False,offset=0,remember=True):
    if not ids:
        return hold(d,"这个范围下没有直接声明的正式端口。需要对应接口表或端子定义，不能从器件名称推断。",owner)
    if len(ids)>64:
        return hold(d,f"范围内有 {len(ids)} 个正式端口。先告诉我一块板或一组端口名，我会按归属分别查证。",owner)
    result=correspondence.inspect_ports(d.w,d.rev,ids,library=d.lib,key=d.key)
    if remember:
        d.remember()
    clear_proof(d)
    if d.pcb:
        d.last_design=d.pcb.design
        d.pcb=None
    d.menu=[]
    count=Counter()
    for item in result["ports"]:
        uid=item["port"]
        count[item["status"]]+=1
        labels={"PCB":"版图","SCH_PAGE":"图页","SCH":"原理图"}
        seen=item["occurrences"]
        places=["{}第 {} 行".format(labels.get(o["kind"],"原件"),o["rawLine"]) for o in seen[:2]]
        detail="、".join(places) or ("需重新核对原件" if item["error"] or item["errors"] else "缺少可定位的直接引用")
        if len(seen)>2:
            detail+=f" 等 {len(seen)} 处"
        if seen and not item["layoutCount"] and item["status"]=="mention_only":
            detail+=" · 仅作线索"
        n=node(uid,d.book.name(uid) if owner else d.book.path(uid,2),
               detail,kind="port",tone="undecided",tag=STATUS[item["status"]])
        types=list(dict.fromkeys(labels.get(o["kind"],"资料") for o in seen))
        n.update(status=item["status"],occurrences=len(seen),kinds=types,mentions=item["total"])
        d.menu.append(n)
    d.task="C3"
    d.focus=owner or d.book.home or d.book.default
    d.scope=owner or d.book.home
    group_view(d,owner,offset if 0<=offset<len(ids) else 0)
    if owner:
        name=d.book.name(owner)
    else:
        name="所选范围"
    notes="，".join(f"{count[s]} 个{label}" for s,label in (
        ("one_component","可定位到单一版图器件"),("multiple_components","有多件版图器件"),
        ("mention_only","仅有提及"),("no_component","未定位"),("partial","引用不全"),
        ("unverified","待复查")) if count[s])
    if creating:
        return d.say(f"{name}已有 {len(ids)} 个正式端口。{notes}。没有可据此新建的端口，还需要明确的接口定义。")
    if link:
        tip="可问“对照原理图和版图”。" if len(ids)<=2 and count["mention_only"] else ""
        return d.say(f"没有写入。{name}的 {len(ids)} 个端口中，{notes}。缺少具体端子和对应关系，不能把位号当成映射。"+tip)
    return d.say(f"{name}共核对 {len(ids)} 个正式端口。{notes}。具体端子映射仍未知。")


def proof(d,uid):
    """Never fall back to d.proofs when the request names a different port."""
    from .designs import port_read
    port_read(d,"只看依据",[uid])
    direct=list({(x["doc"],x["sha"],x["index"]):x for x in d.proofs
                 if x.get("nativeRole")=="designator"}.values())
    owner=d.book.items[uid]["owner"]
    d.view["reviewOwner"]=owner
    path=d.book.path(uid,2)
    if not direct:
        d.proofs=[]
        return d.say(path+" 没有可核实的器件位号原行。没有借用其他端口的出处。")
    for p in direct:
        p["portContext"]=dict(owner=owner,id=uid,part=d.book.name(owner),port=d.book.name(uid),
                              name=d.source_name(p["doc"]),sha=p["sha"],medium=p["medium"],
                              designator=p["designator"],occurrence=p["occurrence"])
    d.proofs=direct
    d.original=""
    d.original_pos=0
    d.paging=None
    analysis.reference(d)
    if len(direct)>1:
        return d.say(f"{path} 有 {len(direct)} 处不同的位号原文。先看第一处，可继续查下一条依据。端子映射待查。")
    return d.say(path+" 的资料提及已定位到原件。这里只核对位号，端子映射待查。")


def collection(d,uid):
    for frame in reversed(d.history):
        if frame["view"].get("formalReview") and (not uid or any(n["id"]==uid for n in frame["menu"])):
            return frame


def attach(d,ref,more):
    """Origin travels with the specific proof, including after paging inside a long line."""
    v=d.view
    meta=dict(ref,location=d.original_title,index=d.proof_index,count=len(d.proofs),
              previous=d.original_pos>0,next=more,returnable=collection(d,ref["id"]) is not None)
    v.update(reviewOwner=ref["owner"],proofPort=ref["id"],formalProof=meta)
    v["title"]=ref["part"]+" / "+ref["port"]+" · "+d.original_title


def inventory(d):
    from ..project_model import FILE
    data=[e for e in d.book.items.values() if e["file"]==FILE]
    counts=Counter(e["kind"] for e in data)
    return f"正式工程有 {counts['part']} 个部件、{counts['port']} 个端口、{counts['connection']} 条模型关系。"


def turn(d,q):
    """Part-level requests examine every declared port. A previous auto-selection is not scope."""
    if d.view.get("formalReview"):
        if m:=re.fullmatch(r"(?:查看|打开|核对|看)?(?:本组|这组)?第([一二三四五六七八九十两0-9]+)个端口(?:的)?(?:原文|出处|证据|来源|依据)",q):
            from .turns import number
            i=number(m[1])-1
            if not 0<=i<len(d.view["nodes"]):
                return d.say("这一组没有这个端口。可以直接告诉我名称。")
            return proof(d,d.view["nodes"][i]["id"])
        if re.fullmatch("简单点|信息太多|精简|少显示一些|只讲重点|恢复正常|恢复默认|恢复信息量",q):
            d.simple=not q.startswith("恢复")
            offset=d.view["formalReview"]["offset"]//d.limit*d.limit
            group_view(d,d.view.get("reviewOwner"),offset)
            return d.say(f"每组最多 {d.limit} 个端口，按所属部件核对。")
    if d.view.get("formalProof"):
        if m:=re.fullmatch(r"(?:查看|打开|核对|看)?第([一二三四五六七八九十两0-9]+)(?:条|处)(?:原文|出处|证据|来源|依据)",q):
            from .turns import number
            return analysis.reference(d,offset=number(m[1])-1)
    from . import port_path
    if re.fullmatch(port_path.GROUP,q):
        if d.view.get("formalReview"):
            return d.say("当前已经在端口核对清单。")
        return port_path.return_group(d)
    if not d.pcb and (reply:=port_path.descend(d,q)):
        return reply
    if d.pcb and not re.search("正式端口|工程端口|系统端口",q):
        return
    if re.search(r"下一条|另一条|上一条|再一条|查找原文|检索|补读|搜索|^第.+(?:组|段|步|项)|^(回到|返回|退回)",q):
        return
    building=re.fullmatch(BUILD,q)
    mapping=re.search(MAP,q)
    creating=re.search(NEW,q)
    citation=re.search(PROOF,q)
    inspection=bool(re.match(r"^(?:请|帮我|请帮我)?(?:查看|调查|核查|核对|检查|定位|展开|只看|看看)",q)
                    and re.search(r"[a-zA-Z][a-zA-Z0-9_-]*[0-9]",q)
                    and not re.search(r"设计|资料|文件|原件|文档|版图|图纸|换版|手册|数据表|版本|仿真|预算|物料|改为|修改|新建|删除|参数|约束",q))
    if not (building or mapping or creating or citation or inspection):
        return
    valid=ports(d)
    if building:
        return d.say(inventory(d)+"新增拓扑需要可核对的两端和连接依据。可先核对端口映射，不能把示意线或板内同网当作跨板连接。")
    matches=d.book.find(q,("part","port"))
    port_hits=[(a,b,[k for k in ks if k in valid]) for a,b,ks in matches if any(k in valid for k in ks)]
    if inspection:
        unmatched=q
        for start,end,_ in reversed(matches):
            unmatched=unmatched[:start]+" "+unmatched[end:]
        if re.search(r"[a-zA-Z]+[0-9]+",unmatched):
            return hold(d,"没有找到这个名称。请核对所属部件和正式端口名，没有使用上次的选择。",scope(d))
    if not (mapping or creating or citation):
        return
    if citation and not port_hits and re.search(r"(?i)[a-z]+[0-9]+",q) and not matches:
        return hold(d,"没有找到这个名称。请核对所属部件和正式端口名，没有沿用上一处依据。",scope(d))
    if not (mapping or creating or port_hits or "端口" in q):
        return
    if not (mapping or creating) and re.search("跳转|追到|对应的版图|到版图|追溯到|回到",q):
        return
    selected=scope(d)
    residue=q
    for a,b,_ in reversed(matches):
        residue=residue[:a]+" "+residue[b:]
    residue=FILLER.sub("",residue)
    if residue:
        return hold(d,"没有完整识别本次问题中的对象。请说明所属部件和端口名，没有沿用上一处依据。",selected)
    # An explicit owner always takes priority over retained navigation context.
    names=[]
    for a,b,keys in matches:
        part_keys=[k for k in keys if d.book.items[k]["kind"]=="part"]
        if part_keys and not any(k in valid for k in keys):
            if len(part_keys)!=1:
                return hold(d,"有多个同名部件。请给出完整上级路径，再核对其端口。")
            names.append(part_keys[0])
    if len(set(names))>1:
        return hold(d,"请先指定一个所属部件。不同板上的同名端口不会合并。")
    explicit=names[0] if names else None
    selected=explicit or selected
    ids=[]
    for start,end,options in port_hits:
        local=[k for k in options if d.book.items[k]["owner"]==selected]
        if explicit and not local:
            return hold(d,"这个端口不属于指定部件。没有使用其他部件的同名记录。",explicit)
        if local and selected!=d.book.home:
            options=local
        if len(options)!=1:
            clear_proof(d)
            d.choice=(q,start,end,options)
            rows=[node(k,d.book.path(k,3),kind="port") for k in options]
            d.view=cards("端口同名，先核对所属部件",rows,limit=d.limit)
            d.task="J4"
            return d.say(f"找到了 {len(options)} 个“{q[start:end]}”。请告诉我所属部件，暂时没有选定依据。")
        if options[0] not in ids:
            ids.append(options[0])
    if not ids:
        if not (mapping or creating):
            if d.focus in valid and re.search("当前端口|这个端口|该端口",q):
                ids=[d.focus]
            else:
                return hold(d,"请明确一个正式端口和所属部件。没有沿用刚才的原文。",selected)
        else:
            if re.search("所有|全部|整机",q):
                selected=explicit
            whole=not selected or selected==d.book.home and not explicit
            ids=sorted((k for k in valid if whole or d.book.items[k]["owner"]==selected),key=d.book.path)
    if citation and not mapping and not creating and len(ids)==1:
        return proof(d,ids[0])
    owners={d.book.items[k]["owner"] for k in ids}
    return report(d,ids,next(iter(owners)) if len(owners)==1 else None,creating=bool(creating),
                  link=bool(mapping and re.search("建立|创建|添加|新增|修改|绑定",q)))
