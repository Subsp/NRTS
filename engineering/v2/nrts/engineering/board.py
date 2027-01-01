"""Candidate-only adapter for a bound EasyEDA Pro snapshot and D00_Review model.

Public methods accept bytes, perform no filesystem or network I/O, and never
approve fabrication. The operation dictionary returned in each inspection
option binds a pair of physical records to both current input digests. Use a
fresh option with the same key when replaying on a *different* candidate.

Batch changes are a list of unmodified options against one input version, e.g.
{"kind": "swap_batch", "operations": [option1["operation"], option2["operation"]]}.
The original stream is repacked once and all model links are independently read back.

Each change describes one two-terminal net: board key/name, native NET record,
D00 source line, ordered endpoint display text before and after, and the old
and new PAD_NET record at the moving end. Display order is not signal direction.
"""
from __future__ import annotations

from collections import Counter
import json
import re

from .board_projection import Link, Projection
from .board_records import Native, digest, read_native, require


# These fingerprints identify the *reviewed topology*, not a file location.
# Changing the file structure or the unprojected assignments disables the
# camera-only hypothetical rules. Other conforming D00 models remain readable.
_CAMERA = (
    "c1ec0edcbee66d90f44c76169697491ac91143a30a644574e45bbc7397119ef5",
    "cccd00cfcd83d3a6768c0d25914c81d976d0829b738edc96253084bdbfda67f2",
    "c7c2921c08871013d05318477a0c2a1a33241a2dec8eb93f2bfffc195f3f69cb",
)
_LIMIT = "仅作候选审阅。未更新原理图、实际布线或制造文件，未执行电气校验。"
# (local PAD_NET record, fixed U1 peer record). Applied only to the pinned
# structural profile above. These facts are never inferred from signal names.
_CAMERA_INTERFACES = {
    "A": ((30043, 29864), (30042, 29866)),
    "B": ((39680, 39654), (39681, 39656)),
    "C": ((45381, 45366), (45382, 45368)),
}

_MAX_PAIRS = 32
# Reviewed camera snapshot: all 4,068 pad memberships outside the 12 fixed
# local/peer records. This catches re-imports of an isolated, modified pair
# even when no project history survives and all six interface checks hold.
_CAMERA_REMAINDER = "e96cf57dae767902eddb39be359d4f15b864279afcd62ae14f285e5d1a9d4de4"


def _load(archive: bytes, model: bytes) -> Projection:
    return Projection(model, read_native(archive))


def _terminal(source: Native, row: int) -> str:
    pad = source.pads[row]
    layout = source.layouts[pad.board]
    if not pad.component:
        return f"独立焊盘 @{row}" + (f" · {pad.terminal}" if pad.terminal else "")
    name = layout.designators.get(pad.component) or f"未标注器件 @{layout.component_lines[pad.component]}"
    return name + "." + (pad.terminal or f"未标注端点 @{row}")


def _ambiguous_records(source: Native) -> set[int]:
    """Do not collapse two physical pads bearing the same visible local label."""
    visible = {k: (p.board, _terminal(source,k).casefold()) for k,p in source.pads.items() if p.component}
    seen = Counter(visible.values())
    return {k for k, name in visible.items() if seen[name] > 1}


def _display(source: Native, link: Link) -> str:
    value = " ↔ ".join(_terminal(source, row) for row in link.records)
    return value if len(link.records) == 2 else value + " ↔ " + link.net


def _coverage(p: Projection) -> dict:
    return {
        "nets": len({v.net_record for v in p.links.values()}),
        "total_nets": len(p.source.nets),
        "pads": len(p.paths),
        "total_assigned": sum(1 for row in p.source.pads.values() if row.net),
        "total_pads": len(p.source.pads),
        "direct": sum(len(v.records) == 2 for v in p.links.values()),
        "branches": sum(len(v.records) == 1 for v in p.links.values()),
    }


def _routing(source: Native, board: str, net: str) -> dict:
    """Original records on exactly this layout and net, not inferred copper continuity."""
    items = source.layouts[board].routes.get(net, {})
    lines = len(items.get("LINE", ()))
    arcs = len(items.get("ARC", ()))
    vias = len(items.get("VIA", ()))
    total = lines + arcs + vias
    # The lists are already in source order. Keep examples bounded even for
    # large power planes or repeated branches on the same net.
    sample = sorted(record for rows in items.values() for record in rows[:12])[:12]
    return {"line_count": lines, "arc_count": arcs, "via_count": vias,
            "total": total, "sample_records": sample, "partial": len(sample) < total}


def _layouts(p: Projection) -> list[dict]:
    boards = []
    for b in p.source.layouts.values():
        links = [v for v in p.links.values() if v.board == b.key]
        boards.append({
            "key": b.key, "name": b.name, "layout": b.title, "assigned": bool(b.parent),
            "connections": len(links), "networks": len({v.net_record for v in links}),
            "pads": sum(len(v.records) for v in links), "total_nets": len(b.nets),
            "total_assigned": sum(len(g) for g in b.members.values()),
        })
    return sorted(boards, key=lambda b: (not b["assigned"], b["name"], b["key"]))


def _operation(p: Projection, board: str, records: list[int]) -> dict:
    return {"kind": "swap_endpoints", "board": board, "records": list(records),
            "archive_sha256": p.source.sha, "model_sha256": p.sha}


def _operations(operation: dict, archive_sha: str, model_sha: str) -> list[dict]:
    """Validate the same flat request for authorization and execution."""
    require(isinstance(operation, dict), "请选择待交换的端子")
    if operation.get("kind") == "swap_batch":
        items = operation.get("operations")
        require(set(operation) == {"kind", "operations"} and isinstance(items, list)
                and 1 <= len(items) <= _MAX_PAIRS, f"一次请选择 1 至 {_MAX_PAIRS} 组端子")
    else:
        items = [operation]
    seen = set()
    for item in items:
        require(isinstance(item, dict) and item.get("kind") == "swap_endpoints"
                and set(item) == {"kind", "board", "records", "archive_sha256", "model_sha256"},
                "每组必须是当前版本的一对可互换端子，请重新选择")
        require(type(item["board"]) is str and item["board"], "请选择待修改的版图")
        records = item["records"]
        require(isinstance(records, (tuple, list)) and len(records) == 2 and
                all(type(v) is int and v > 0 for v in records) and records[0] != records[1],
                "需要两个不同的原生归网记录号")
        require(archive_sha and model_sha and item["archive_sha256"] == archive_sha and
                item["model_sha256"] == model_sha, "操作依据的原件或模型版本已经变化，请刷新候选")
        require(not seen.intersection(records), "同一次预演包含重复或重叠的端子，没有执行任何交换")
        seen.update(records)
    return items


def operation_areas(info: dict, operation: dict) -> list[str]:
    """Enumerate every target for the authorization checks before any edits.

    A display title cannot safely narrow access if it is duplicated or would
    introduce a permission-namespace separator. Require full access then.
    """
    require(isinstance(info, dict) and isinstance(info.get("boards"), list), "当前版本没有可核验的版图")
    items = _operations(operation, info.get("archive_sha256"), info.get("model_sha256"))
    layouts = info["boards"]
    names = Counter(b["name"] for b in layouts)
    targets = set()
    for item in items:
        selected = [b for b in layouts if b["key"] == item["board"]]
        require(len(selected) == 1, "没有唯一定位到所选版图")
        targets.add(selected[0]["name"])
    require(targets, "没有待修改的区域")
    if any(names[v] != 1 or not v or v != v.strip() or v in {".", ".."} or
           any(c in v for c in ":/\\*") for v in targets):
        return ["*"]
    return sorted("D00_Review::" + v for v in targets)


def _pin_order(value: str) -> tuple:
    return (0, int(value)) if re.fullmatch(r"[0-9]{1,8}", value) else (1, value)


def _options(p: Projection) -> list[dict]:
    """Suggest paired signal names only. Names never establish physical membership.

    Both networks must connect the exact same two component occurrences. Pick
    one reproducible end (the smaller occurrence first), so a subsequent swap
    rebuilds precisely the same set of options, even for equal pin counts.
    """
    n = p.source
    rank = {item["key"]: i for i, item in enumerate(_layouts(p))}
    counts = Counter((v.board, v.component) for v in n.pads.values())
    repeated = _ambiguous_records(n)
    designators = Counter((board.key, name.casefold()) for board in n.layouts.values()
                          for name in board.designators.values())
    same_name = Counter(name for _, name in n.nets.values())
    direct = {(v.board, v.net): v for v in p.links.values() if len(v.records) == 2}
    choices = []
    for (scope, name), a in direct.items():
        suffix = "_TX" if name.endswith("_TX") else "_P" if name.endswith("_P") else None
        if suffix is None:
            continue
        companion = name.removesuffix(suffix) + ("_RX" if suffix == "_TX" else "_N")
        b = direct.get((scope, companion))
        if b is None:
            continue
        left, right = ({n.pads[row].component: row for row in v.records} for v in (a, b))
        if len(left) != 2 or left.keys() != right.keys():
            continue
        board = n.layouts[scope]
        if any(designators[scope,board.designators[c].casefold()] != 1 for c in left):
            continue
        if any(not n.pads[x].terminal or x in repeated for x in a.records + b.records):
            continue
        owner = min(left, key=lambda c: (counts[scope, c], board.designators[c], c))
        pads = sorted([n.pads[left[owner]], n.pads[right[owner]]],
                      key=lambda v: (_pin_order(v.terminal), v.line))
        records = [v.line for v in pads]
        nets = [v.net for v in pads]
        before = [_terminal(n, i) for i in records]
        peers = [next(x for x in p.by_record[i].records if x != i) for i in records]
        # Stable per physical occurrence, independent of net names and revisions.
        marker = digest(json.dumps([v.identity for v in pads], ensure_ascii=True).encode())
        choice = {
            "key": marker, "board": scope, "board_name": board.name, "component": board.designators[owner],
            "records": records, "nets": nets, "terminals": before,
            "peer_records": peers, "peers": [_terminal(n, i) for i in peers],
            "same_name_boards": [same_name[net] for net in nets],
            "lines": [p.by_record[i].line for i in records],
            "label": f"{board.name} · {before[0]} ⇄ {before[1]} · {nets[0]} / {nets[1]}",
            "operation": _operation(p, scope, records),
        }
        choices.append(((suffix != "_TX", rank[scope], name, records), choice))
    return [value for _, value in sorted(choices)]


def _camera_profile(p: Projection) -> bool:
    if (p.source.signature, p.signature) != _CAMERA[:2]:
        return False
    other = [(k, v.net) for k, v in p.source.pads.items()
             if k not in p.by_record or len(p.by_record[k].records) != 2]
    return digest(json.dumps(other, ensure_ascii=True, separators=(",", ":")).encode()) == _CAMERA[2]


def _rules(p: Projection) -> list[dict]:
    if not _camera_profile(p):
        return [{"key": "unbound", "label": "接口要求未绑定", "status": "unverified",
                 "detail": "已核对模型中的连接与归网依据。当前结构没有已识别的接口验收合同。"}]
    # Mirror the separately tested ReviewRules.sysml scenario using the
    # *current* graph. No cached attributes and no electrical inference.
    rules = []
    ok = {}
    for z, rows in _CAMERA_INTERFACES.items():
        layout = p.source.layouts[p.source.pads[rows[0][0]].board]
        ok[z] = True
        for (row, peer), role, suffix, label in zip(rows, ("Send", "Receive"), ("TX", "RX"), ("发送", "接收")):
            link = p.by_record[row]
            expected = "3V3_PS_UART0_" + suffix
            active = link.net == expected and peer in link.records
            ok[z] &= active
            target = _terminal(p.source, row) + " ↔ " + _terminal(p.source, peer)
            rules.append({
                "key": z.lower() + role, "label": layout.name + " · " + label + "端子与基线一致",
                "status": "holds" if active else "fails", "board": layout.key,
                "record": row, "line": link.line, "expected_peer": peer, "expected_net": expected,
                "detail": f"基线 {expected}（{target}），当前 {link.net}（{_display(p.source, link)}），记录 {row}。",
            })
    rules.extend([
        {"key": "combined", "label": "三个版图的收发端子全部与基线一致",
         "status": "holds" if all(ok.values()) else "fails", "detail": "汇总六项端子对照，未检查信号方向或固件。"},
        {"key": "keepOneReference", "label": "同一窗口保留一个原接口作对照",
         "status": "holds" if ok["A"] or ok["B"] else "fails",
         "detail": "试验假设要求 Board1 和 PCB1 至少一个维持原收发接口。"},
    ])
    covered = {r for pairs in _CAMERA_INTERFACES.values() for pair in pairs for r in pair}
    other = [(k, v.net) for k, v in p.source.pads.items() if k not in covered]
    stable = digest(json.dumps(other, ensure_ascii=True, separators=(",", ":")).encode()) == _CAMERA_REMAINDER
    rules.append({
        "key": "assignmentBaseline", "label": "接口对照范围外的焊盘归属与基线一致",
        "status": "holds" if stable else "unverified",
        "detail": (f"其余 {len(other)} 个焊盘的归属与初始审阅快照相同，未检查电气性能。" if stable else
                   "存在与初始审阅快照不同的其他焊盘归属。六项端子对照无法验证这些变更，需补充专项核验。"),
    })
    return rules


def _checks(p: Projection, rules: list[dict], cv: dict, same_names: int) -> list[dict]:
    """A fresh projection has already reconciled every represented member.

    Report the boundary separately: neither a gap nor a same-name occurrence
    means a missing connection, electrical equivalence, or physical failure.
    """
    gaps = cv["total_nets"] - cv["nets"]
    unmatched = cv["total_assigned"] - cv["pads"]
    covered = [r for r in rules if "record" in r]
    failed = sum(r["status"] == "fails" for r in rules)
    pending = sum(r["status"] == "unverified" for r in rules)
    return [
        {"key": "identity", "label": "原件与模型配对", "status": "holds",
         "detail": "重新读取电路归档，内容摘要与系统模型首行一致。"},
        {"key": "membership", "label": "模型端点与原件归网", "status": "holds",
         "detail": f"逐条核对 {len(p.links)} 条模型连接、{cv['pads']} 个焊盘。已映射的 {cv['nets']} 个网络成员完整。"},
        {"key": "scope", "label": "同名网络按版图区分", "status": "holds",
         "detail": f"共 {same_names} 个网络名出现在多个版图。按版图标识和原件记录分别核对，不推断跨板相连。"},
        {"key": "coverage", "label": "未映射范围", "status": "unverified" if gaps or unmatched else "holds",
         "detail": f"原件中 {gaps} 个网络、{unmatched} 个已归网焊盘没有对应模型连接，不据此判为断路。"},
        {"key": "interfaces", "label": "接口基线对照",
         "status": "fails" if failed else "unverified" if pending else "holds",
         "detail": f"对照 {len(covered)} 个指定端子。含汇总判据共 {failed} 项不符、{pending} 项待核。"},
        {"key": "electrical", "label": "真实布线与电气性能", "status": "unverified",
         "detail": "仅核对归网和接口。未重新布线，未完成几何、电气、时序或实物复验。"},
    ]


def _summary(p: Projection) -> dict:
    rules = _rules(p)
    cv = _coverage(p)
    same_names = sum(n > 1 for n in Counter(name for _, name in p.source.nets.values()).values())
    return {
        "archive_sha256": p.source.sha, "model_sha256": p.sha, "member": p.source.member,
        "connections": len(p.links), "coverage": cv, "boards": _layouts(p),
        "checks": _checks(p, rules, cv, same_names), "same_name_nets": same_names, "max_pairs": _MAX_PAIRS,
        "profile": "camera-d00" if rules[0]["key"] != "unbound" else "d00",
        "status": "pending_review", "publishable": False, "notice": _LIMIT,
        "rules": rules, "failed_rules": sum(r["status"] == "fails" for r in rules),
        "pending_rules": sum(r["status"] == "unverified" for r in rules),
        "rules_note": "接口规则是人工设定的基线对照，仅覆盖所列信号。结构核对不代替系统模型求值和实物验证。",
    }


def inspect_board(archive: bytes, model: bytes) -> dict:
    """Read one bound .epro2 / D00.sysml pair. Includes per-connection traces and reversible options."""
    p = _load(archive, model)
    same_name = Counter(name for _, name in p.source.nets.values())
    repeated = _ambiguous_records(p.source)
    traces = [{
        "line": v.line, "board": v.board, "net": v.net, "net_record": v.net_record,
        "board_name": p.source.layouts[v.board].name, "same_name_boards": same_name[v.net],
        "ambiguous_records": [r for r in v.records if r in repeated],
        "routing": _routing(p.source, v.board, v.net),
        "records": list(v.records), "endpoints": _display(p.source, v),
        # Preserve the position of every original PAD_NET, even for duplicate
        # display names. A branch's net label is not a second physical pad.
        "terminals": [_terminal(p.source, record) for record in v.records],
        "kind": "direct" if len(v.records) == 2 else "branch",
    } for v in p.links.values()]
    projected={row["net_record"] for row in traces}
    gaps = []
    for record, (part, name) in sorted(p.source.nets.items()):
        if record in projected:
            continue
        layout=p.source.layouts[part]
        members=sorted(layout.members.get(name, ()))
        gaps.append(dict(board=part,board_name=layout.name,net=name,net_record=record,records=members,
                         same_name_boards=same_name[name],
                         terminals=[_terminal(p.source,row) for row in members],
                         ambiguous_records=[r for r in members if r in repeated],
                         routing=_routing(p.source, part, name),
                         reason="无已分配焊盘" if not members else "该网络尚无模型连接",
                         pads=len(members)))
    summary = _summary(p)
    options = _options(p)
    checked = {v["record"]: v for v in summary["rules"] if "record" in v}
    for option in options:
        option["verified"] = all(r in checked for r in option["records"])
        option["status"] = ("unverified" if not option["verified"] else
                            "fails" if any(checked[r]["status"] == "fails" for r in option["records"]) else "holds")
    return {**summary, "options": options, "traces": traces, "unmapped":gaps}


def _select(p: Projection, operation: dict) -> list[dict]:
    items = _operations(operation, p.source.sha, p.sha)
    available = _options(p)
    selected = []
    for item in items:
        board, records = item["board"], item["records"]
        require(board in p.source.layouts and all(k in p.source.layouts[board].pads for k in records),
                "记录不存在或不属于同一选定版图")
        match = [x for x in available if x["board"] == board and set(x["records"]) == set(records)]
        require(len(match) == 1, "仅支持同一器件与同一对端之间、已完整追溯的双端成对线路")
        selected.append(match[0])
    return selected


def _group(before: Projection, after: Projection, option: dict, changes: dict, rules: dict) -> dict:
    pins = []
    for record in option["records"]:
        old, new = before.by_record[record], after.by_record[record]
        previous = next(v for v in old.records if v != record)
        current = next(v for v in new.records if v != record)
        pins.append({
            "record": record, "terminal": _terminal(before.source, record),
            "before": old.net, "after": new.net,
            "peer_before": _terminal(before.source, previous), "peer_after": _terminal(after.source, current),
            "peer_record_before": previous, "peer_record_after": current,
            "line_before": old.line, "line_after": new.line,
            "net_record_before": old.net_record, "net_record_after": new.net_record,
        })
    matched = [rules[r] for r in option["records"] if r in rules]
    verified = len(matched) == len(pins)
    status = "unverified" if not verified else "fails" if any(r["status"] == "fails" for r in matched) else "holds"
    return {
        **{k: v for k, v in option.items() if k != "operation"}, "pins": pins,
        "changes": [changes[r] for r in option["records"]],
        "verified": verified, "status": status, "rule_keys": [r["key"] for r in matched],
    }


def _compare(before: Projection, after: Projection) -> dict:
    old, new = before.source, after.source
    require(old.signature == new.signature and before.signature == after.signature
            and old.pads.keys() == new.pads.keys() and before.links.keys() == after.links.keys(),
            "两个版本的结构、原件其它内容或证据布局不同，无法按局部对调比较")
    changed = {k for k, pad in old.pads.items() if pad.net != new.pads[k].net}
    covered = set()
    selected = []
    for option in _options(before):
        a, b = option["records"]
        if a in changed or b in changed:
            require(not covered.intersection((a, b)), "端子归网变化无法唯一对应一组交换")
            require({a, b} <= changed and (old.pads[a].net, old.pads[b].net) ==
                    (new.pads[b].net, new.pads[a].net), "比较中发现不完整的归网互换")
            covered.update((a, b))
            selected.append(option)
    require(changed == covered, "版本差异涉及当前选项以外的焊盘归属，不能按局部对调比较")
    changes, touched = [], set()
    for line, previous in before.links.items():
        current = after.links[line]
        if previous == current:
            continue
        removed = set(previous.records) - set(current.records)
        added = set(current.records) - set(previous.records)
        require(len(removed) == len(added) == 1 and (removed | added) <= changed,
                "存在未被原件变化解释的模型连接差异")
        a, b = next(iter(removed)), next(iter(added))
        require((old.pads[a].board, old.pads[a].component) ==
                (new.pads[b].board, new.pads[b].component), "不同器件之间的改接超出支持范围")
        require(old.layouts[previous.board].routes.get(previous.net) ==
                new.layouts[current.board].routes.get(current.net), "改动涉及布线记录，无法只按端点交换核对")
        changes.append({
            "board": previous.board, "board_name": old.layouts[previous.board].name, "net": previous.net,
            "line": line, "net_record": previous.net_record, "before": _display(old, previous),
            "after": _display(new, current), "record_before": a, "record_after": b,
            "routing": _routing(new, current.board, current.net),
        })
        touched.update((a, b))
    require(changed == touched and len(changes) == len(changed), "端点变动与原件记录数量不一致")
    affected = sorted({v["board"] for v in changes})
    total = len(changes)
    stable = len(after.links) - total
    report = _summary(after)
    checked = {r["record"]: r for r in report["rules"] if "record" in r}
    unchecked = [v["line"] for v in changes if v["record_after"] not in checked]
    by_record = {v["record_before"]: v for v in changes}
    require(set(by_record) == covered, "无法按原件记录完整重建变更组")
    groups = [_group(before, after, option, by_record, checked) for option in selected]
    notice = f"其中 {len(unchecked)} 条变化没有对应的接口判据。" if unchecked else ""
    previous_rules = {r["key"]: r["status"] for r in _rules(before)}
    transitions = [{"key": r["key"], "label": r["label"], "before": previous_rules[r["key"]], "after": r["status"]}
                   for r in report["rules"] if previous_rules.get(r["key"]) != r["status"]]
    report["checks"].insert(1, {
        "key": "locality", "label": "变化范围复核", "status": "holds",
        "detail": f"核对 {len(groups)} 组端点，{total} 条连接改变，{stable} 条保持不变。未发现其他归网或结构变更。",
    })
    if changes:
        routes = [line["routing"] for line in changes]
        with_records = sum(v["total"] > 0 for v in routes)
        lines, arcs, vias = (sum(v[k] for v in routes) for k in ("line_count", "arc_count", "via_count"))
        report["routing"] = dict(line_count=lines, arc_count=arcs, via_count=vias, total=lines + arcs + vias,
                                 nets_with_records=with_records, affected_nets=len(changes))
        report["checks"].insert(-1, {
            "key": "routing", "label": "改线后的布线复核", "status": "unverified",
            "detail": (f"{with_records} / {len(changes)} 个变更网络有对应的布线记录。"
                       f"{lines} 条直线、{arcs} 条圆弧和 {vias} 个过孔仍保持原样，需复核端点与铜线。"
                       "未找到这三类记录也不能断定没有布线。"),
        })
    return {
        **report, "before_archive_sha256": old.sha, "before_model_sha256": before.sha,
        "changed_connections": total, "unchanged_connections": stable, "changed_boards": affected,
        "changed_records": sorted(changed), "changes": changes, "rule_changes": transitions,
        "same_archive_bytes": old.data == new.data, "same_model_bytes": before.lines == after.lines,
        "unverified_lines": unchecked, "groups": groups,
        "option_keys": [v["key"] for v in groups],
        "summary": f"{len(affected)} 个版图的 {total} 条连接变化，{stable} 条保持原状。{notice}候选待审。",
    }


def compare_board(before_archive: bytes, before_model: bytes, after_archive: bytes, after_model: bytes) -> dict:
    """Compare two fully checked, compatible D00 candidates. Reject any unexplained source change."""
    return _compare(_load(before_archive, before_model), _load(after_archive, after_model))


def _preview(before: Projection, operation: dict) -> tuple[bytes, bytes, dict]:
    options = _select(before, operation)
    pairs = [tuple(x["records"]) for x in options]
    candidate = before.source.changed_pairs(pairs)
    projection = before.exchange_many(pairs, digest(candidate))
    after = _load(candidate, projection)
    report = _compare(before, after)
    require(report["changed_records"] == sorted(r for pair in pairs for r in pair)
            and report["changed_boards"] == sorted({x["board"] for x in options})
            and set(report["option_keys"]) == {x["key"] for x in options},
            "出现了选定端子以外的变化，已停止预览")
    inverse = [_operation(after, item["board"], item["records"]) for item in options]
    if operation["kind"] == "swap_endpoints":
        report.update(option_key=options[0]["key"], inverse_operation=inverse[0])
    else:
        report["inverse_operation"] = {"kind": "swap_batch", "operations": inverse}
    return candidate, projection, report


def preview_board(archive: bytes, model: bytes, operation: dict) -> tuple[bytes, bytes, dict]:
    """Apply disjoint inspection options to copies, read back all evidence, and return an inverse.

    Reversing restores member contents and endpoint assignments. A ZIP re-pack
    can change the archive digest; restore the stored original for exact bytes.
    """
    return _preview(_load(archive, model), operation)


def replay_board(archive: bytes, model: bytes, changed: set[int]) -> tuple[bytes, bytes, dict]:
    """Replay a proven disjoint comparison on the new head, with fresh bindings.

    Used only by the three-way overlay after it has checked that the compared
    records do not intersect edits already present in the target.
    """
    require(isinstance(changed, (set, frozenset)) and changed and all(type(v) is int and v > 0 for v in changed),
            "请提供已核验的完整归网差异")
    before = _load(archive, model)
    actions = [v["operation"] for v in _options(before) if changed.intersection(v["records"])]
    require(len(actions) * 2 == len(changed) and {r for x in actions for r in x["records"]} == changed,
            "不能完整对应所有改线记录，请核对两组端点后重建方案")
    return _preview(before, {"kind": "swap_batch", "operations": actions})
