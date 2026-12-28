"""Projection of a single real copper net; grouping never rewrites its endpoint set."""
from collections import Counter, defaultdict

from .state import action, finish, page, row, target

ORDER = ["温度采集","电流监测","时钟通信","板间连接","通道切换","电阻支路","用途待核实"]
FOCUS = (("温度采集","数据端"), ("电流监测","地址选择端"),
         ("电流监测","数据端"), ("时钟通信","数据端"))


def networks(c):
    return c.tagged(FOCUS)


def _key(uid, name):
    # Display group identity only. Every contact keeps its own independent key.
    return "group/"+uid+"/"+name


def _members(c, state):
    devices = c.on(state.net)
    grouped = defaultdict(list)
    for d in devices:
        grouped[d["group"]].append(d)
    return devices, grouped


def _roles(p):
    roles = Counter(e["role"] for e in p["contacts"])
    for i, pad in enumerate(p["contacts"]):
        title = pad["role"]
        if roles[title]>1 and len(p["contacts"])==2:
            title = ("图中上端" if not i else "图中下端")+" · 待核实"
        yield pad, title


def _display(p):
    # The short type, native position and role remain legible even for very long aliases.
    alias = p.get("alias")
    return alias if alias and len(alias)<=6 else p["title"]


def _contact(p, e, role):
    uid = e["pad"]
    title = _display(p)
    summary = p["where"]+" · "+title+" · "+role
    return target(uid,summary, current=summary, refName=title, where=p["where"], owner=p["id"], part=p["id"],
                  kind="contact", net=e["net"], role=role, group=p["group"], domain="electrical",
                  detail=role, location=[p["rx"],p["ry"]], witnesses=[uid,e["pin"],p["id"],e["net"]])


def _pinlist(devices):
    return [_contact(p,e,role) for p in devices for e,role in _roles(p)]


def _group(nid, name, members):
    refs = [e for p in members for e in p["contacts"]]
    roles = sorted({x["role"] for x in refs})
    return dict(id=_key(nid,name), title=name, say="展开"+name, kind="bundle", domain="electrical",
                detail="、".join(roles), device=members[0]["title"], count=len(members),
                contacts=len(refs), net=nid, owners=[m["id"] for m in members],
                witnesses=[e["pad"] for e in refs])


def _label(c, net):
    contacts = [c.contacts[e["pad"]] for e in c.nets[net]["ends"]]
    if len({x["part"] for x in contacts if x["role"]=="数据端"})>1:
        return "共用数据线"
    return "共用网络"


def _evidence(c, selection, state):
    if selection["kind"]=="bundle":
        return [dict(title="网络原始接点", text=f'可展开核对 {selection["contacts"]} 个接点的器件归属。')]
    proof = c.proof(selection["id"])
    p = c.devices[selection["part"]]
    rows = [dict(title="版图接点", text=f'{proof["reference"]} · {proof["contact"]} 接入 {proof["title"]}',
                 source=f'{proof["archive"]} · 第 {proof["padLine"]} 行', origin=proof),
            dict(title="器件位置", text=f'{selection["where"]}　原坐标 {p["x"]}，{p["y"]}',
                 source=f'器件放置记录 · 第 {proof["placement"]} 行')]
    article = proof.get("citation")
    if article:
        symbol = " · "+proof["signal"] if proof.get("signal") else ""
        rows.append(dict(title=proof["model"]+symbol, text=proof["role"],
                         source=article["title"], url=article["url"]))
    else:
        rows.append(dict(title="缺少对应引脚资料", text="接点归属可核对，具体用途待核实。"))
    return rows


def project(c, state):
    c.check()
    nid = state.net
    title = _label(c,nid)
    devices, by_group = _members(c,state)
    groups = [_group(nid, name, by_group[name]) for name in ORDER if by_group.get(name)]
    group = state.group if state.group in by_group else ""
    grouped = state.view == "bus"
    detail = state.view == "group" and bool(group)
    full = state.view == "board"
    page_title = group if detail else title if grouped else "单网核查"
    description = "只展开当前组" if detail else "按功能分组" if grouped else title+" · 按器件位置"
    out = page(page_title,state.view,description,net=nid,netTitle=title)
    out["groups"] = groups
    out["tools"] = [action("按位置查看","按位置查看单网"),action("按功能查看","总线功能总览")]
    out["nav"] = [action("总线功能总览"),action("单网按位置识别")]
    out["nav"].extend(action(g["title"],g["say"],id=g["id"]) for g in groups)
    out["tools"].extend(action(g["title"], g["say"]) for g in groups if g["title"] in ("温度采集","电流监测"))
    out["allDevices"] = len(devices)
    out["allContacts"] = sum(len(p["contacts"]) for p in devices)
    out["legend"] = ["electrical"]
    out["points"] = [dict(id=p["id"],x=p["rx"],y=p["ry"],side=p["side"]) for p in devices]
    selectable = []
    if grouped:
        selectable = groups
        out["columns"] = ["功能","器件","接点","端口职责"]
        out["rows"] = [row(g["id"],g["title"],[g["title"],f'{g["count"]} 个',f'{g["contacts"]} 个',g["detail"]])
                       for g in groups]
        for entry,g in zip(out["rows"],groups):
            entry["say"] = g["say"]
        out["note"] = "绿色表示物理共线，分组依据是器件与接点。"
    else:
        visible = []
        connectors = []
        for p in devices:
            if (detail and p["group"] != group) or (full and p["group"] in state.folded):
                continue
            if full and p["connector"] and not state.all_parts:
                connectors.append(p["id"])
                continue
            visible.append(p)
        if connectors:
            out["hidden"].append(f'连接器已折叠 · {len(connectors)} 个')
            out["tools"].append(action("显示连接器","展开连接器"))
        elif full and any(p["connector"] for p in devices):
            out["tools"].append(action("折叠连接器"))
        for name in state.folded if full else []:
            out["hidden"].append(name+"已折叠")
            out["tools"].append(action("恢复"+name))
        out["group"] = group if detail else None
        out["columns"] = ["器件","所在板层","位置","接点职责"]
        for p in visible:
            contacts = _pinlist([p])
            selectable.extend(contacts)
            out["nodes"].append(dict(id=p["id"], title=_display(p), where=p["where"], side=p["side"],
                position=p["position"], group=p["group"], contacts=contacts, connector=p["connector"],
                model=p["model"] if state.details else ""))
            for pin in contacts:
                r = row(pin["id"],pin["title"], [pin["refName"],p["side"],p["where"].split(" · ",1)[1],pin["role"]])
                out["rows"].append(r)
        out["links"] = [dict(id=x["id"],a=x["owner"],b=nid,left=x["id"],right=nid,domain="electrical",
                             witnesses=x["witnesses"],direction=None) for x in selectable]
        out["visibleDevices"],out["visibleContacts"] = len(visible),len(selectable)
        if detail:
            out["neighborGroups"] = [x for x in groups if x["title"] != group]
        out["note"] = f'{len(visible)} 个器件 · {len(selectable)} 个接点' + (" · 其他组已收起" if detail else "")
    finish(out,state,selectable)
    if full and state.key in c.contacts and c.contacts[state.key]["net"]==nid and state.key not in {x["id"] for x in selectable}:
        concealed = next((x for x in _pinlist(devices) if x["id"]==state.key),None)
        if concealed:
            out["selectionHidden"] = True
            out["selection"] = concealed
            out["showSource"] = False
            return out
    selection = out["selection"]
    if selection and selection.get("kind")=="contact":
        same = [x for x in selectable if x["owner"]==selection["owner"]]
        out["peers"] = same
        if full:
            out["tools"].append(action("收起"+selection["group"]))
        active = next(p for p in devices if p["id"] == selection["owner"])
        out["deviceFunction"] = c.contacts[selection["id"]]["function"]
        out["hasFullName"] = bool(active.get("alias"))
        if state.full_name and out["hasFullName"] and not state.source:
            out["fullName"] = active["alias"]
        if state.details:
            out["model"] = active["model"] or "型号待核实"
    if out["showSource"]:
        out["evidence"] = _evidence(c, selection, state)
    return out
