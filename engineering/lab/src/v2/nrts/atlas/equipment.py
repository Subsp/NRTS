"""Question-specific projections over one graph. Layout slots express ordering, never connectivity."""
from collections import defaultdict

from . import power
from .state import action, finish, page, row, target, unique_targets
from .vocabulary import DOMAINS

TITLES = {
    "system":"整机拓扑", "inside":"保护板与对象属性", "trace":"跨板路径追踪",
    "overview":"整机功能总览", "power":"电机供电主路", "protection":"保护板内部通路",
    "current":"供电电流核对", "adjacent":"电机与相邻通路", "imaging":"图像采集与记录",
    "build":"一键建立候选预览", "generic":"工程拓扑", "route":"路径追踪",
}
NAV = {k:TITLES[k] for k in ("system","overview","power","protection","current","adjacent","imaging","trace")}
CABINET = ["powerUnit","protectionPanel","driveBoard","turntable"]
VIDEO = ["lens","sensorBoard","processorBoard"]
COOLING = ["pump","heatSink"]
MOTOR = "driveBoard::motor"
CHIP = "sensorBoard::camera"
MEMORY = "processorBoard::recorder"
FUSE = "protectionPanel::fuse"
SHUNT = "protectionPanel::shunt"
POWER = ["powerUnit","protectionPanel","driveBoard",MOTOR]
START, END = "sensorBoard::camera::pixels","processorBoard::recorder::inputPort"


def actor(g, uid):
    n = g.nodes[uid]
    parent = n["parent"]
    return target(uid, n["title"], note=n["note"], owner=parent,
        detail=g.title(parent) if parent else "", kind="part", children=g.children_of(uid),
        ports=[g.ports[k] for k in g.by_owner[uid]])


def link(g, e):
    src, dst = e["left"], e["right"]
    return dict(e, kind="link", say="定位"+e["title"], sourceName=g.part_port(src), targetName=g.part_port(dst),
                detail=g.part_port(src)+" — "+g.part_port(dst))


def _rows(elements):
    return [row(e["id"],e["title"],[e["title"],e["sourceName"],e["targetName"],
        ("待确认" if e.get("candidate") else "方向有据" if e["direction"] else
         "方向待核实" if e["role"]=="interface" else DOMAINS[e["domain"]])], domain=e["domain"])
        for e in elements]


def _trace(g, pair):
    if len(pair)!=2:
        return [], None
    result = g.walk(*pair)
    return g.path(*pair), result


def _trouble(g, pair):
    if not all(pair):
        return "端点未完整声明", []
    r = g.walk(*pair)
    if r["omitted"] or r["stale"] or r["truncated"]:
        return "依据不完整，暂不能确认连续路径", []
    if len(r["paths"])>1:
        return "存在多条路径，需要明确范围", []
    if r["paths"]:
        return "", []
    ends = []
    for a,b in (pair,pair[::-1]):
        for item in g.walk(a,b)["stops"]:
            if item["port"] in g.ports:
                ends.append(target(item["port"],g.part_port(item["port"]),kind="port",
                                   owner=g.ports[item["port"]]["owner"]))
    return "模型未连通", unique_targets(ends)


def _collapsed(g, ids, allowed):
    """A link can end at a group only through its actual contained port."""
    def visible(owner):
        seen=set()
        while owner in g.nodes and owner not in seen:
            if owner in ids:
                return owner
            seen.add(owner)
            owner=g.nodes[owner]["parent"]
        return None
    links = []
    for e in g.bonds.values():
        if allowed and e["domain"] not in allowed:
            continue
        if e["role"]=="internal":
            continue
        a,b = visible(e["a"]), visible(e["b"])
        if not a or not b or a==b:
            continue
        v = link(g,g.combined(e))
        v.update(drawA=a, drawB=b, endpoints=[e["left"],e["right"]])
        links.append(v)
    return links


def _inside(g, uid):
    return [g.edges[k] for k in g.bonds if g.edges[k]["owner"]==uid]


def _power(g):
    if not hasattr(g, "continuous"):
        g.continuous = power.check(g)
    return g.continuous


def _scope_labels(g, elements):
    # Only disambiguate when a single name is insufficient on this projection.
    names = defaultdict(list)
    for t in elements:
        names[t["title"]].append(t)
    for title, entries in names.items():
        if len(entries) < 2:
            continue
        for t in entries:
            if t.get("owner") in g.nodes:
                t.update(say="定位"+g.title(t["owner"])+"的"+title)
            if t.get("kind")=="link":
                t.update(say="定位"+title+"从"+t["sourceName"]+"到"+t["targetName"])


def evidence(g, view, selection):
    keys = selection.get("witnesses") or [selection["id"]]
    if selection.get("kind")=="part" and view in ("inside","protection"):
        values = [k for k,v in g.items.items() if v.get("owner")==selection["id"] and
                  v["kind"]=="attribute" and v["name"]=="ratedCurrent"]
        keys = values + keys
    out = []
    for k in dict.fromkeys(keys):
        if k not in g.items:
            continue
        e = g.source(k)
        text = e.get("text","声明无法唯一定位")
        out.append(dict(title=g.title(k), id=k, text=text, origin=e,
                        source=e["file"]+(f' · 第 {e["line"]} 行' if e.get("line") else "")))
    return out


def _project(g, f, mode):
    parts,allowed = [],set()
    if mode in ("system","build"):
        parts = CABINET+[MOTOR]+VIDEO
        allowed = {"electrical","mechanical","data","software","optical"}
    elif mode=="overview":
        parts = CABINET+COOLING+VIDEO
    elif mode=="power":
        parts = POWER
        allowed = {"electrical"}
    elif mode=="adjacent":
        parts = ["powerUnit","protectionPanel",MOTOR,"turntable",*COOLING,CHIP]
        allowed = {"electrical","mechanical","thermal","fluid"}
    elif mode in ("protection","inside"):
        parts = ["powerUnit","protectionPanel",FUSE,SHUNT,"driveBoard"]
        allowed = {"electrical"}
    elif mode=="imaging":
        parts = [*VIDEO,CHIP,MEMORY]
        allowed = {"data","optical","software"}
    elif mode=="trace":
        parts = ["sensorBoard","processorBoard",CHIP,MEMORY]
        allowed = {"data"}
    slots = {key:g.example(key) for key in parts if g.example(key) in g.nodes}
    ids = set(slots.values())
    elements = _collapsed(g,ids,allowed)
    if mode=="adjacent":
        # Motor feed is on the drive board. Do not draw a direct harness to it.
        board = g.example("driveBoard")
        motor = g.example(MOTOR)
        if board and motor:
            for e in _collapsed(g,ids|{board}, {"electrical"}):
                if board not in (e["drawA"],e["drawB"]) or e["owner"]==board:
                    continue
                inlet = e["left"] if e["a"]==board else e["right"]
                end = g.example(MOTOR+"::feed")
                compact = g.compact(board,(inlet,end)) if end else None
                if compact:
                    side = "drawA" if e["a"]==board else "drawB"
                    e[side] = motor
                    e.update(summary=compact, witnesses=e["witnesses"]+compact["witnesses"])
                    elements.append(e)
    nodes = [dict(actor(g,uid), slot=path) for path,uid in slots.items()]
    return nodes,elements,slots


def _current(g, result):
    check = _power(g)
    result["analysis"] = check
    rows, choices = [], []
    for x in check["inputs"]+[check["demand"]]:
        if not x["id"]:
            continue
        value = x["value"]+" "+x["unit"] if x["value"] is not None else "未知"
        keys = [x["id"]]
        if x is check["demand"]:
            keys.extend(t["id"] for t in check["inputs"] if t["id"])
        choices.append(target(x["id"], x["name"], detail=value, kind="value", witnesses=keys))
        rows.append(row(x["id"],x["name"],[x["name"],value,"计算输入" if x in check["inputs"] else "模型估算","查看来源"]))
    for x in check["ratings"]:
        if not x["id"]:
            continue
        title = g.title(x["id"])
        val = x["rated"]+" 安" if x["rated"] is not None else "未知"
        label = "差值 "+x["margin"]+" 安" if x["margin"] is not None else "无法比较"
        choices.append(target(x["id"],title,detail=val+" · "+label,kind="value",
                              witnesses=[i for i in (x["id"],x["rule"]) if i]))
        rows.append(row(x["id"],title,[title,val,label,"查看来源"]))
    result["columns"] = ["核对项","模型值","用途与差值","依据"]
    result["rows"] = rows
    result["note"] = ("缺少"+"、".join(check["missing"])+"，无法计算" if check["missing"] else
                      "模型连续工况估算" if check["connected"] else "通路未确认，仅作假设估算")
    result["legend"] = ["dependency"]
    return choices,check["demand"]["id"]


def project(g, f):
    mode = f.view
    if not g.instrument or mode in ("generic","route"):
        return general(g,f)
    result = page(TITLES[mode],mode,slots={},summaries=[],breaks=[],path=[],wiring=[],parts={})
    result["nav"] = [action(v) for v in NAV.values()]
    result["tools"] = [action("只看主路","只看电机供电"),action("展开保护板"),action("核对电流"),action("相邻通路","电机与相邻通路")]
    extras = []
    panel = g.example("protectionPanel")
    default = None
    if mode in ("system","build","overview"):
        result["tools"] = [action("电机供电"),action("图像采集"),action("追踪路径"),action("展开保护板")]
        if mode!="overview":
            result["hidden"] = ["已收起散热和冷却"]
            result["tools"].append(action("展开散热","整机功能总览"))
        default = g.example("driveBoard" if mode=="overview" else "boardHarness")
    if mode in ("power","protection","inside","current","adjacent","system","overview","build"):
        pair = (g.example("powerUnit::supply"),g.example(MOTOR+"::feed"))
        path = g.path(*pair)
        result["path"] = [e["id"] for e in path]
        status, breaks = _trouble(g, pair)
        result.update(continuity="connected" if path else status,breaks=breaks)
        if panel and mode not in ("inside","protection","current"):
            ends = g.example("protectionPanel::inlet"),g.example("protectionPanel::outlet")
            summary = g.compact(panel,ends)
            if summary:
                result["summaries"].append(summary)
        if mode in ("power","protection","inside","adjacent"):
            if status:
                result["note"] = status
                if breaks:
                    result["note"] += " · "+" 与 ".join(t["title"] for t in breaks[:2])+" 之间待查"
            else:
                result["note"] = "模型路径连续 · 未验证实物"
    if mode == "current":
        choices,default = _current(g,result)
    else:
        nodes,elements,slots = _project(g,f,mode)
        result.update(slots=slots,nodes=nodes,links=elements)
        if mode in ("protection","inside"):
            default = g.example("protectionPanel::intermediate" if mode=="protection" else FUSE)
            checks = _power(g)
            result["ratings"] = checks["ratings"]
            wires = sorted([e for e in elements if e["owner"]==panel],
                           key=lambda e:(0 if e["a"]==panel else 2 if e["b"]==panel else 1,e["id"]))
            result["wiring"] = [e["id"] for e in wires]
            result["internal"] = [link(g,e) for e in g.edges.values() if e["role"]=="internal"
                                  and e["a"] in {g.example(FUSE),g.example(SHUNT)}]
            extras.extend(result["internal"])
            elements = wires+[e for e in elements if e["owner"]!=panel]
        if mode in ("imaging","trace"):
            result["tools"] = [action("追踪图像帧","跨板路径追踪"),action("查看方向依据"),action("返回整机","整机拓扑")]
            pair = g.example(START),g.example(END)
            path = g.path(*pair)
            direction = []
            result["path"] = [step["id"] for step in path]
            for e in elements:
                if e["role"]=="interface":
                    direction.extend(e["directionSources"])
            result["directionSources"] = direction
            status,breaks = _trouble(g,pair)
            result["note"] = status or ("帧传输方向有声明" if direction else "接口有配接 · 帧方向待核实")
            result["breaks"] = breaks
            default = g.example("cable")
            if path:
                rank = {s["id"]:i for i,s in enumerate(path)}
                elements.sort(key=lambda e:rank.get(e["id"],99))
        if mode=="power":
            default = panel
            result["hidden"] = ["机械、散热与采集已收起"]
            result["tools"].append(action("图像采集"))
        if mode=="adjacent":
            default = g.example(MOTOR)
        result["legend"] = list(dict.fromkeys(e["domain"] for e in elements))
        _scope_labels(g,nodes+elements)
        result["columns"] = ["关系","端点一","端点二","类别"]
        result["rows"] = _rows(elements)
        if mode=="trace":
            result["rows"] = [r for r in result["rows"] if r["id"] in result["path"]]
        choices = nodes+elements+extras
        for n in nodes:
            for p in n["ports"]:
                if any(p["id"] in e["endpoints"] for e in elements):
                    choices.append(target(p["id"],g.part_port(p["id"]),kind="port",owner=n["id"],domain=p["domain"]))
    finish(result,f,unique_targets(choices),default)
    sel = result["selection"]
    if mode in ("inside","protection") and sel:
        rating = next((x for x in result["ratings"] if x["part"]==sel["id"]),None)
        if rating:
            source = g.title(rating["id"]) if rating["id"] else "额定电流未声明"
            result["properties"] = [dict(title="所属组件",value=g.title(panel),origin=panel),
                dict(title="额定电流", value=rating["rated"]+" 安" if rating["rated"] is not None else "未知",
                     origin=rating["id"], label=source)]
    if result["showSource"]:
        result["evidence"] = evidence(g,mode,sel)
    return result


def _segments(steps):
    """Cut only between two uses of the same endpoint. Keep each step and its real order."""
    from ..kernel import require
    sections=[]
    chunk=[]
    parts=set()
    internal=set()
    end=None
    for step in steps:
        first,last=step["start"],step["end"]
        require(end is None or end==first["id"],"route.discontinuous","path segment")
        owners={first["owner"],last["owner"]}
        if chunk and (len(chunk)==6 or len(parts|owners)>5 or
                      (step["role"]=="internal" and first["owner"] in internal)):
            sections.append(chunk)
            parts=set()
            internal=set()
            chunk=[]
        chunk.append(step)
        parts.update(owners)
        if step["role"]=="internal":
            internal.add(first["owner"])
        end=last["id"]
    if chunk:
        sections.append(chunk)
    return sections


def general(g, f):
    """Port-level search, independent of shipped examples and names."""
    from .explore import projection, sources, port
    if f.view!="route" or len(f.pair)!=2:
        return projection(g,f)
    result=page(TITLES["route"],"route","用途待定 · 按显式连接查看",slots={},path=[],breaks=[],summaries=[])
    result["nav"]=[action("工程拓扑")]
    result["tools"]=[action("选择起点"),action("选择终点"),action("查看内部通路")]
    result["scope"]=f.scope or (g.root if g.root and g.children_of(g.root) else None)
    steps=g.path(*f.pair)
    status,stops=_trouble(g,f.pair) if not steps else ("",[])
    if not steps and not status:
        status="路径超出当前模型范围，暂不能确认"
    segments=_segments(steps)
    i=max(0,min(f.page,len(segments)-1))
    section=segments[i] if segments else []
    prior=sum(map(len,segments[:i]))
    result.update(path=[e["id"] for e in steps],breaks=stops,continuity=status or "connected",
                  note=status or f"{len(steps)} 段显式连接 · 实物流向未知",partPage=i,
                  sectionCount=len(segments),visiblePath=[e["id"] for e in section])
    if steps:
        result["summaries"]=[dict(witnesses=result["path"],left=steps[0]["start"]["id"],
                                  right=steps[-1]["end"]["id"])]
        result["bounds"]=[section[0]["start"]["id"],section[-1]["end"]["id"]]
        if len(segments)>1:
            result["note"]=f"第 {prior+1}–{prior+len(section)} 段，共 {len(steps)} 段 · 未推断流向"
            result["hidden"]=[f'第 {i+1} / {len(segments)} 组 · 共享端口衔接']
            result["tools"]=[action("查看内部通路")]
            if i:
                result["tools"].append(action("上一组"))
            if i+1<len(segments):
                result["tools"].append(action("下一组"))
    ids=list(dict.fromkeys(e[k]["owner"] for e in section for k in ("start","end")))
    if not ids:
        ids=list(dict.fromkeys(g.ports.get(uid,{}).get("owner",uid) for uid in f.pair))
    elements=[]
    for step in section:
        e=link(g,g.combined(g.bonds[step["id"]]))
        e.update(drawA=e["a"],drawB=e["b"],endpoints=[e["left"],e["right"]],
                 traversal=[step["start"]["id"],step["end"]["id"]],proofCount=step["evidenceCount"])
        elements.append(e)
    used=set(result.get("bounds",()))|{k for e in elements for k in e["endpoints"]}
    nodes=[actor(g,k) for k in ids if k in g.nodes]
    for n in nodes:
        n["label"]=g.book.name(n["id"]) if not g.instrument else n["title"]
        n["ports"]=[p for p in n["ports"] if p["id"] in used]
    ports=[port(g,p["id"]) for n in nodes for p in n["ports"]]
    _scope_labels(g,nodes+elements)
    result.update(nodes=nodes,links=elements,legend=list(dict.fromkeys(e["domain"] for e in elements)),
                  columns=["关系","声明端点一","声明端点二","类别"],rows=_rows(elements))
    if not f.details:
        for edge,entry in zip(elements,result["rows"]):
            if edge["role"]=="internal":
                entry.update(title="内部通路",say="查看内部通路")
                entry["cells"][0]="内部通路"
                entry["cells"][3]="展开核对"
    finish(result,f,unique_targets(nodes+elements+ports),section[0]["start"]["id"] if section and i else None)
    if result["showSource"]:
        sources(g,result,f)
    return result
