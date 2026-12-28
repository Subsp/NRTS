"""Spoken review of individual pad assignments and separated board-net fragments."""
import re

from .. import net_segments
from ..kernel import Problem,digest,packed,require
from . import analysis,board_review as review
from .scenes import scene
from .terminal_paths import SPOKEN

SIDES=r"两端|两头|两侧|各引脚分别|分属哪些网|两脚|两只脚|两个脚|两个引脚|哪几个网|两边的网"
INTERNAL=r"(?:器件|元件)?内部(?:连接|接线|通路|路径|依据|证据|声明|设计)|中间器件|中介(?:通路|器件)|通路(?:依据|声明|证据)|查证断点"
ROUTE=r"从.{1,50}(?:脚|引脚|端子).{0,12}到.{1,50}(?:脚|引脚|端子)|逐段|分段|多跳|经由|经过哪些|中间.{0,10}(?:器件|元件|隔着|接了|经过|有谁)|器件内部|中介器件|隔着|(?:之间|(?:和|与).{1,36})的路径|到.+的路径|沿途|通过哪些|经过什么"
IGNORE=r"不要|取消|新建|建设|新增|创建|生成|改为|修改|替换|删除|写入|提交|合并|映射到|强制"
ORDER=r"(?:本组|这组)?第\s*([一二三四五六七八九十两0-9]{1,4})\s*(段|项|处|个焊盘|个端点|个|条|脚)"
BACK=r"(?:回到|返回|回看|退回)(?:刚才的|同一个)?(?:分段图|分段|两端|上一步|对照图|上层|缺口|原图|上一层|焊盘|端点|原来的图|刚才的图)?"
NEXT=r"(?:请|再|查看|看|显示|翻到|接着看|换到|换|回到)*(?:下一组|下一页|上组|下组|上一组|上一页|接着看|继续|还有呢|更多)"
OTHER=r"(?:请|再|查看|看|试试|看看|换|换到|回到|返回|对比|核对)*(?:另|下|上|其余|其他)(?:一|种|一个)?(?:条|个|种|组)?(?:分支|可能|组合|线索|排列|走法|方案|路径|路线|支路|途径)(?:呢|吗)?"
ASK_GAP=r"(?:查看|看|核对|哪个|哪里|显示|找出|检查|解释|具体|展开|这个|这些|所有|追查|查|为什么|为啥|为何|还有|有哪些|有何|那个|哪处|哪些|阻塞|原因|待查|未核实|没有核实|未对应|缺口|缺失|停在这里|停下|中断|不能继续|断在这里|缺在哪|的|端点|焊盘|呢|是|吗|哪里|在哪|处|项|还缺什么|\s)+"
WHY_GAP=r"缺口|缺失|阻塞|待查|未核实|未对应|为什么停|中断|断在|不能继续|哪处|缺在哪|还缺什么"
HINTS={
    "standalone":"独立焊盘，未声明器件归属",
    "owner":"器件归属或位号待核",
    "pin":"缺少可核实的引脚映射",
    "undeclared":"缺少唯一网络声明",
    "unassigned":"未分配网络",
    "pin_split":"同一引脚的焊盘分配不一致",
    "invalid_key":"焊盘记录的归属不明",
    "competing_assignments":"同一焊盘存在多条分配记录",
}


def starts(q):
    return bool(re.search(SIDES+"|"+ROUTE+"|"+INTERNAL,q) and
                not re.search(IGNORE+"|别查|不用|不查|禁止|假设|如果|原理图|手册|工况|核验额定",q))


def _request(board,params,offset):
    from .placements import _reader
    d=board.d
    design=board.design
    return net_segments.inspect(_reader(d),d.w,d.rev,design["doc"],design["sha"],design["member"],
             params["left"],params["right"],net=params["net"],gaps_only=params["gaps_only"],
             left_number=params["left_number"],right_number=params["right_number"],
             offset=offset,limit=1 if params["right"] else params["size"])


def _stamp(data):
    return digest(packed(data).encode())


def verify(board):
    board.check()
    info=board.d.view["segmentReview"]
    require(board.mode=="segments" and info["member"]==board.design["member"],
            "placement.target","different layout")
    page=_request(board,board.args,board.offset)
    require(_stamp(page)==info["stamp"],"placement.snapshot","different layout review")
    if board.args.get("passage"):
        from .passage_review import verify as check_passage
        check_passage(board,board.args["passage"],page)
    return page


def _endpoint(board,side):
    first=side["first"]
    part=review.component(board,first["component"])
    # Never make one of a repeated set of pads look like the selected endpoint.
    return dict(component=part,count=side["count"],one=first if side["count"]==1 else None)


def _contact(board,row):
    net=row.get("network")
    status=HINTS.get(row["reason"])
    if not status and net and net["state"]=="incomplete":
        status=f"还有 {net['issues']} 处未核实"
    if not status and net and net["state"]=="single":
        status="该网只核到一个器件"
    component=review.component(board,row["component"]) if row["component"] else None
    return dict(component=component,point=row,warning=status)


def _single(board,data,view):
    focus=data["left"]
    part=review.component(board,focus["id"])
    gaps=data["kind"]=="gaps"
    selected=data["selectedNet"]
    opts=[]
    offset,n=data["offset"],data["total"]
    rows=[_contact(board,row) for row in data["rows"]]
    view.update(part=part,contacts=rows,network=selected,overview=focus,
                label=f"{offset+1}–{offset+len(rows)} / {n} 处" if n else "没有接点记录")
    scope=part["ref"]+(f" · {data['leftNumber']} 脚" if data["leftNumber"] else "")
    title=scope+" · 焊盘分配"
    if gaps:
        title=selected["name"]+" · 未核实端点"
        text=(f"该网有 {n} 处未核实。" if n else "该网没有已记录的端点缺口。")
        if rows:
            item=rows[0]
            text+=f"第 {item['point']['line']} 行，{item['warning']}。"
            view["warning"]="保留缺口 · 未向其他器件延伸"
    elif selected:
        text=f"{scope} 有 {n} 个焊盘在 {selected['name']}。"
    elif not rows:
        text=part["ref"]+" 没有可复查的焊盘分配。不能据此判断断开。"
    elif focus["pads"]==2 and len(rows)==2 and all(r["point"]["verified"] for r in rows):
        a,b=[r["point"] for r in rows]
        names=a["network"]["name"]+" 和 "+b["network"]["name"]
        text=(f"{part['ref']} 的两处焊盘都属于 {a['network']['name']}。" if a["net"]==b["net"] else
              f"{part['ref']} 的 {a['number']} 脚和 {b['number']} 脚分属 {names}。")
    else:
        text=f"{scope} 有 {focus['pads']} 处焊盘，核到 {focus['verifiedNets']} 个网络。"
    if not gaps:
        if focus["incompleteNets"] or focus["unresolved"]:
            problems=[]
            if focus["incompleteNets"]:
                problems.append(f"{focus['incompleteNets']} 个网有缺口")
            if focus["unresolved"]:
                problems.append(f"本件 {focus['unresolved']} 处待查")
            view["warning"]=("其他接点 · " if selected and not selected["issues"] else "")+" · ".join(problems)
            text+=view["warning"]+"。"
        text+="不能据此判定器件内部导通。"
    if any((r["point"]["network"] or {}).get("issues") for r in rows) and not gaps:
        opts.append("看缺口")
    if rows:
        if rows[0]["point"]["index"] is not None:
            opts.append("第一项焊盘原行")
        if not gaps and rows[0]["point"]["verified"] and rows[0]["point"]["network"]["state"]=="group":
            opts.append("沿第一项追踪")
    return title,text,opts


def _pair(board,data,view,args):
    left,right=data["left"],data["right"]
    search=data["search"]
    opts=[]
    def label_for(side):
        return data[side]["ref"]+(f" 的 {data[side+'Number']} 脚" if data[side+"Number"] else "")
    title=label_for("left")+" 与 "+label_for("right")+" · 分段核对"
    view.update(left=review.component(board,left["id"]),right=review.component(board,right["id"]),
                stops=search["stops"],moreStops=search["moreStops"],search=search)
    limited=search["limited"] or search["depthLimited"]
    if not data["rows"]:
        stops=search["stops"]
        begin=args["begin"]
        shown=stops[begin:begin+args["size"]]
        label="没有可展开的完整组合"
        if shown:
            label=f"待查网络 {begin+1}–{begin+len(shown)} / {len(stops)}"+("+" if search["moreStops"] else "")
        view.update(label=label,warning="调查达到上限" if limited else "未证实 · 不代表断开",
                    sections=len(stops),stops=shown,begin=begin,remaining=len(stops)-begin-len(shown))
        if shown:
            first=shown[0]
            text=(f"从 {left['ref']} 一侧核对时，{first['ref']} 的 {first['network']['name']}"
                  f" 有 {first['network']['issues']} 处未核实。未证明与 {right['ref']} 连通。")
            if len(stops)>1:
                text+=f"共列出 {len(stops)} 个有缺口的网。"
            opts.append("查看缺口" if len(shown)==1 else "第一项的缺口")
            if view["remaining"]:
                opts.append("下一组")
            if begin:
                opts.append("上一组")
        else:
            text=("已到本次搜索上限。" if limited else "未找到由完整网络和可核对的两脚器件组成的排列。")
            text+="没有推断内部通路，也不能据此判断断开。"
        return title,text,opts
    result,=data["rows"]
    gaps=result["gaps"]
    begin=args["begin"]
    all_rows=result["segments"]
    require(0<=begin<len(all_rows),"segments.page","section outside selection")
    rows=all_rows[begin:begin+args["size"]]
    total=len(all_rows)
    parts=[]
    for i,r in enumerate(rows,begin):
        parts.append(dict(number=i+1,network=r["network"],left=_endpoint(board,r["left"]),
                          right=_endpoint(board,r["right"]),others=r["otherComponents"],
                          before=gaps[i-1] if i else None,after=gaps[i] if i<len(gaps) else None))
    label=f"第 {begin+1}–{begin+len(rows)} / {total} 段"
    if data["total"]>1:
        label+=f" · 组合 {data['offset']+1}/{data['total']}"
    view.update(segments=parts,label=label,gaps=len(gaps),sections=total,begin=begin,
                remaining=total-begin-len(rows))
    if gaps:
        names="、".join(g["ref"] for g in gaps[:3])
        text=f"{total} 段各自同网。{names} 的内部通路待证，不能判定导通。"
        view["warning"]=f"{len(gaps)} 处内部通路待证"
    else:
        text=f"两个器件有共同网络 {rows[0]['network']['name']}。方向与实物接线待查。"
    if data["total"]>1:
        text+=f"找到 {data['total']} 种同样短的排列。"
        opts.append("下一种组合" if data["next"] is not None else "上一种组合")
    if limited:
        view["warning"]=(view["warning"]+" · " if view["warning"] else "")+"搜索受限"
        text+="搜索受限，可能还有其他排列。"
    if view["remaining"]:
        opts.append("下一组")
    if begin:
        opts.append("上一组")
    if parts:
        opts.append(f"第{begin+1}段左端焊盘")
        opts.append(f"第{begin+1}段网络原行")
    return title,text,opts


def show(board,left,right=None,*,net=None,gaps_only=False,offset=0,begin=0,size=None,
         left_number=None,right_number=None,passage=None):
    d=board.d
    size=size or (1 if d.simple else (2 if d.viewport_small else 3))
    args=dict(left=left,right=right,net=net,gaps_only=gaps_only,begin=begin,size=size,
              left_number=left_number,right_number=right_number)
    try:
        data=_request(board,args,offset)
    except Problem as err:
        if err.code!="segments.number":
            raise
        return review.hold(board,"没有这个完整的端点编号。请核对所属器件、大小写及前导零，未使用其他引脚。")
    board.show("segments",args,offset)
    board.part=left if not right and not gaps_only else None
    board.net_id=None
    board.selected=[]
    board.width=1 if right else size
    board.available=data["total"]
    view=dict(mode=data["kind"],stamp=_stamp(data),board=board.data["name"],member=data["member"],
              sha=data["sha"],doc=data["doc"],parent=board.data.get("parent"),file=d.source_name(data["doc"]),
              issues=data["issues"],offset=offset,total=data["total"],next=data["next"],warning="",
              leftNumber=left_number,rightNumber=right_number)
    if right:
        title,text,opts=_pair(board,data,view,args)
    else:
        title,text,opts=_single(board,data,view)
        if data["next"] is not None:
            opts.insert(0,"下一组")
        if offset:
            opts.insert(0,"上一组")
    d.task="D2" if right else "D4"
    note="逐段同网 · 器件内部、方向与实物连接待证"
    if passage:
        from .passage_review import annotate
        text,opts,note=annotate(board,passage,data,view,text,opts)
        board.args=dict(board.args,passage=passage)
    d.view=scene(title,kind="list",note=note)
    d.view["segmentReview"]=view
    d.view["choices"]=[dict(say=q,title=q) for q in (opts+["返回"])[:3]]
    return d.say(text)


def _remind(board,text):
    # Do not leave a prior raw row visible as an answer to a failed lookup.
    if board.d.view.get("quote"):
        board.back()
    return board.d.say(text)


def _visit(board,offset=None,**options):
    args=dict(board.args,**options)
    args.pop("passage_cells",None)
    prior=args.get("passage")
    if prior and offset is not None and board.args["right"] and offset!=board.offset:
        from .passage_review import begin
        return begin(board,option=offset,group=prior["group"])
    board.remember()
    return show(board,**args,offset=board.offset if offset is None else offset)


def _quote(board,point,*,net=False):
    from ..native_quote import original
    d=board.d
    if not point or point["index"] is None:
        return _remind(board,"缺少可复核的这项原行，未采用其他记录。")
    info=d.view["segmentReview"]
    record=original(d.lib,d.key,d.w,d.rev,info["doc"],info["sha"],point["index"])
    require(record["line"]==point["line"],"source.locator","layout evidence changed")
    board.remember()
    review.clear(d)
    d.original=record["text"]
    name="网络声明" if net else "焊盘记录"
    d.original_title=f"{name} · 第 {point['line']} 行"
    d.original_note=info["board"]+" · "+info["sha"][:12]
    evidence={k:info[k] for k in ("sha","member","doc","file","board","parent","stamp")}
    token=point["name"] if net else point["padKey"]
    start=d.original.find(token) if token else 0
    offset=min(max(0,start-50),max(0,len(d.original)-185))
    evidence.update(mode="quote",line=point["line"],label=name,archive=record["member"],
                    key=point["id"] if net else point["pad"],field="net" if net else "pad")
    return _raw(board,evidence,offset)


def _raw(board,evidence,offset):
    d=board.d
    if offset<0 and d.original_pos>0:
        offset=0
    if not 0<=offset<len(d.original):
        return d.say("这一行已到头。可说“返回”。")
    analysis.raw_page(d,offset)
    d.view["segmentReview"]=evidence
    d.view["choices"]=[dict(say="返回",title="返回")]
    return d.say(f"已重读{evidence['label']}第 {evidence['line']} 行。")


def _follow(board,network,point=None):
    if not network or network["state"]!="group" or point and not point["verified"]:
        return _remind(board,"网络或端点核验不完整，未延伸到其他器件。")
    if board.pad_mode:
        return _remind(board,"这里核对的是原件引脚。请先切回引脚视图，避免混用焊盘投影。")
    net=board.nets.get(network["id"])
    require(net and (net["name"],net["line"],len(net["ends"]))==
            (network["name"],network["line"],network["pads"]),"placement.snapshot","net no longer matches")
    if point:
        count=sum(e["part"]==point["component"] and e["pad"]==point["pad"] and e["pin"]==point["pin"]
                  and e["number"]==point["number"] for e in net["ends"])
        require(count==1,"placement.snapshot","wrong contact")
    board.remember()
    return board.net(net["id"],point["pad"] if point else None)


def _problems(board,view,i):
    if view["mode"]=="comparison":
        if view.get("segments") and i is not None:
            return _remind(board,"段号只对应完整网络。要调查未展开的缺口，请先说具体器件的两端。")
        choices=[(s["network"]["id"],s["component"]) for s in view["stops"]]
    else:
        # Positions are page-relative. Do not compress the list before resolving
        # a spoken ordinal: its first good contact can precede a blocked one.
        choices=[]
        for row in view["contacts"]:
            e=row["point"]
            found=e["network"] and e["network"]["issues"] and e["verified"]
            choices.append((e["net"],e["component"]) if found else None)
    if i is not None:
        if not 0<=i<len(choices) or not choices[i]:
            return _remind(board,"本组所指项没有可展开的整网缺口。未代选其他项。")
        net,left=choices[i]
    else:
        pairs=set(choices)-{None}
        if not pairs:
            return _remind(board,"本组没有其他已定位的整网缺口。器件内部通路仍需独立依据。")
        if len(pairs)>1:
            return _remind(board,"请指明有缺口的一项，例如“第二项的缺口”。")
        (net,left),=pairs
    board.remember()
    return show(board,left,net=net,gaps_only=True)


def _act(board,q,view):
    from .turns import number
    if re.fullmatch(BACK,q):
        return board.back()
    if view["mode"]=="quote":
        if re.fullmatch(r"(?:查看|看)?[上下]一页(?:原文)?",q):
            return _raw(board,view,board.d.original_pos+(-185 if "上" in q else 185))
        if re.search(review.SOURCE,q):
            return _remind(board,"请回到分段结果，再指定一项原行。")
        return
    pair=view["mode"]=="comparison"
    if pair and re.fullmatch(OTHER,q):
        target=board.offset+(-1 if "上" in q else 1)
        if not 0<=target<board.available:
            return _remind(board,"这个方向没有其他组合。没有把未知通路当成可用路线。")
        return _visit(board,offset=target,begin=0)
    if re.fullmatch(NEXT,q):
        step=board.args["size"]*(-1 if "上" in q else 1)
        target=(board.args["begin"] if pair else board.offset)+step
        if not 0<=target<(view.get("sections",0) if pair else view["total"]):
            return _remind(board,"本组已到头。"+("可说“下一种组合”。" if pair and view["next"] is not None else "可说“返回”。"))
        return _visit(board,begin=target) if pair else _visit(board,offset=target)
    if not re.sub(r"(?:能否|是不是|这|那|现在|可不可以|可以|是否|说明|就|怎么|能|不能|有|方向|导通|走通|通电|接通|连通|连接|信号|电流|流向|通路|实际|实物|接线|系统|板间|能用|哪边|吗|呢|的|了|吗|内部|器件|通过|代表|证明|确定|怎么判断|判断|已经|通|同网|直连|等于|安全)+","",q) and re.search("通|流向|方向|能用|实际|实物|直连|同网|安全",q):
        return _remind(board,"这里只能核对焊盘所属网络。内部通路和方向要查器件定义及工况，实物连通还要查装配或测试记录。")
    orders=list(re.finditer(ORDER,q))
    if "左" in q and "右" in q:
        return _remind(board,"请一次指定一端。未代选。")
    if len(orders)>1 or re.search(r"(?:及|与|还有|和|、).*(?:原行|原文)",q):
        return _remind(board,"请一次指定一处依据。没有替你选择端点。")
    pos=number(orders[0][1])-1 if orders else None
    kind=orders[0][2] if orders else None
    text=re.sub(ORDER,"",q).strip()
    if re.search(WHY_GAP,text) and not re.sub(ASK_GAP,"",text) and view["mode"]!="gaps":
        if kind in ("段","脚"):
            return _remind(board,"请先按本组的项次指定有缺口的网络。")
        return _problems(board,view,pos)
    original=re.search(review.SOURCE,q)
    net=bool(re.search("网络|网名|网的|整网",text))
    pad=bool(re.search("焊盘|接点|端点|端子",text))
    follow=bool(re.search("追踪|追查|展开.*网|沿网|跟踪|同网器件|接着查网",text))
    if not (orders or original or follow or pad and re.search("左|右",text)):
        return
    # A different ref, an unsupported qualifier or a second role must not silently
    # resolve to the last visible endpoint.
    if re.sub(r"(?:查看|看看|查|看|核对|显示|展开|打开|只看|只要|请|帮我|可以|把|给我|继续|原行|原文|依据|来源|出处|证据|网络|网名|网|声明|焊盘|分配|这|这个|该|当前|它|段|端点|端子|接点|接入|接的|接到|左|右|边|端|侧|上的|上|的|那|追踪|追查|沿|跟踪|同网器件|接着查网|整网|具体|是|有哪些|呢|吗|[，、,\s])+","",text):
        if original:
            return _remind(board,"请明确当前组的一项及字段。没有沿用别处原行。")
        return
    if net and pad and original:
        return _remind(board,"网络和焊盘是不同的记录，请一次只问一个字段。")
    if pair:
        rows=view.get("segments",[])
        if kind and kind!="段":
            return _remind(board,"请说段号，再说明要看左端、右端还是网络。")
        row=next((r for r in rows if r["number"]==pos+1),None) if pos is not None else (rows[0] if len(rows)==1 else None)
        if not row:
            return _remind(board,"当前未唯一指定一段。请按图中段号提问。")
        left,right="左" in text,"右" in text
        wire=row["network"]
        if net and original:
            return _quote(board,wire,net=True)
        if left or right:
            side=row["left" if left else "right"]
            if original and side["one"]:
                return _quote(board,side["one"])
            if follow and side["one"]:
                return _follow(board,wire,side["one"])
            board.remember()
            target=side["component"]["id"]
            number=next((board.args[k+"_number"] for k in ("left","right") if target==board.args[k]),None)
            return show(board,target,net=wire["id"],left_number=number)
        if original or pad:
            return _remind(board,"请说这一段的左端焊盘、右端焊盘或网络原行。")
        if follow or net:
            return _follow(board,wire)
        return _visit(board,begin=row["number"]-1,size=1)
    rows=view["contacts"]
    if kind=="段":
        return _remind(board,"当前是焊盘列表，请按本组序号查看。")
    if kind=="脚":
        actual=[i for i,r in enumerate(rows) if r["point"]["number"]==str(pos+1)
                and r["point"]["numberCount"]==1 and r["point"]["pin"]]
        pos=actual[0] if len(actual)==1 else -1
    if pos is None and len(rows)==1:
        pos=0
    if pos is None or not 0<=pos<len(rows):
        return _remind(board,"请指定本组的一个焊盘，不按同号或位置猜测。")
    e=rows[pos]["point"]
    if original:
        if view["mode"]=="gaps" and net and not e["network"]:
            return _remind(board,"这处未核实记录不能作为网络声明。")
        return _quote(board,e["network"] if net else e,net=net)
    if follow:
        return _follow(board,e["network"],e)
    return _visit(board,offset=board.offset+pos,size=1)



NUM_KEY="(?:"+review.TOKEN+"|"+SPOKEN+")"
QUALIFIED=re.compile(
    review.WORD+"("+review.TOKEN+r")(?![a-zA-Z0-9_$+#.Ωµμ%/-])\s*的?\s*"
    r"(?:(?:引脚|管脚|端子|脚号)\s*(?:编号|号|#|第)?\s*("+NUM_KEY+r")|"
    r"(?:第\s*)?("+NUM_KEY+r")\s*号?(?:引脚|管脚|端子|脚))"
)


def _targets(board,q):
    positions={}
    ambiguous=False
    def omit(m):
        nonlocal ambiguous
        from .turns import number as as_number
        label,number=m[1],m[2] or m[3]
        if re.fullmatch(SPOKEN,number):
            number=str(as_number(number))
        options=board.refs.get(label.casefold(),())
        if len(options)!=1 or options[0] in positions:
            ambiguous=True
        else:
            positions[options[0]]=number
        return label+" "
    text=QUALIFIED.sub(omit,q)
    refs,terms,nets,contacts,missing=review.lookup(board,text)
    return refs,positions,bool(ambiguous or terms or nets or contacts or missing or set(positions)-set(refs))


def turn(board,q):
    d=board.d
    info=d.view.get("segmentReview")
    if info:
        verify(board)
    if re.search(r"不要|不用|不必|别查|不查|禁止|先别|别看|不想查",q) and re.search(
            SIDES+"|"+ROUTE+"|"+INTERNAL+"|通路|声明|工况|原行|证据",q):
        return d.say("未发起新的核对，仍保留当前选区。")
    if info:
        from .passage_review import respond
        if reply:=respond(board,q,info):
            return reply
        if not starts(q) or not review.identifiers(board,q):
            if reply:=_act(board,q,info):
                return reply
    if not starts(q):
        return
    board.check()
    refs,positions,unknown=_targets(board,q)
    board.remember()
    if d.state["bindings"][board.design["doc"]]["ext"]!=".epro2":
        return review.hold(board,"这份设计缺少可逐项重放的版图记录。可以继续核对已知网络。")
    if unknown or len(refs)>2 or re.search("跨板|跨图|同名|不同板|不同版图",q):
        return review.hold(board,"请在同一版图指定确切的一到两个位号。没有用别的器件或版图补齐。")
    if len(refs)>1 and len({board.parts[k]["ref"].casefold() for k in refs})<len(refs):
        return board.duplicates(refs,q)
    if not refs and board.mode=="pair" and not re.search(SIDES,q):
        refs=[board.args["a"],board.args["b"]]
    if not refs and info and info["mode"]=="comparison" and not re.search(SIDES,q):
        refs=[board.args["left"],board.args["right"]]
    investigate=bool(re.search(INTERNAL,q))
    if not refs and board.part and (re.search(SIDES,q) or investigate):
        refs=[board.part]
    if len(refs)==1 and (re.search(SIDES,q) or investigate) or len(refs)==2:
        if investigate and len(refs)==2 and not re.search("从|之间|到|逐段|路径|经过|经由",q):
            return review.hold(board,"请先指定一件器件，或说从哪个端点到哪个端点逐段核对。")
        if investigate:
            from .passage_review import _context,begin
            group,problem=_context(board,q,[board.parts[k]["ref"] for k in refs])
            if problem:
                return review.hold(board,problem)
        answer=show(board,*refs,left_number=positions.get(refs[0]),
                    right_number=positions.get(refs[1]) if len(refs)==2 else None)
        if investigate and d.view.get("segmentReview"):
            return begin(board,group=group)
        return answer
    return review.hold(board,"请明确两个器件的位号，或问一个器件两端接入的网络。")
