"""A bounded contact-level view of one component and its visible neighbours.

Only the active board projection supplies edges. Sorting chooses what fits
on the screen, never a representative identity for the project.
"""
from collections import defaultdict

from ..kernel import require
from . import board_review as review
from .scenes import edge, natural, scene


def candidates(board, anchor):
    """One lane per native network, not one inferred wire per pair.

    Take different counterpart instances first, then return to their other
    nets. Prefer well-connected components, and low fan-out examples on
    each. All ranking and counts use occurrence keys, not names or models.
    """
    visible = {u for u in board.parts if board.visible(u)}
    incidence = defaultdict(set)
    contacts = {}
    for key, net in board.nets.items():
        groups = defaultdict(list)
        for end in net["ends"]:
            if end["part"] in visible:
                groups[end["part"]].append(end)
        if len(groups) >= 2:
            contacts[key] = groups
            for u in groups:
                incidence[u].add(key)

    def rank(u):
        return -len(incidence[u]), natural(board.parts[u]["ref"]), u

    if anchor is None:
        require(bool(contacts), "view.no_neighbors", "no visible shared networks")
        anchor = min(incidence, key=rank)
    require(anchor in visible, "view.scope", "choose a visible part")
    by_peer = defaultdict(list)
    for key in incidence[anchor]:
        for peer in contacts[key]:
            if peer != anchor:
                by_peer[peer].append(key)

    def priority(key):
        net = board.nets[key]
        return len(net["ends"]), natural(net["name"]), key

    def first(ends):
        return min(ends, key=lambda e: (natural(e["number"]), e["line"], e["pad"]))

    peers = sorted(by_peer, key=lambda u: (-len(incidence[u]), -len(by_peer[u]), *rank(u)[1:]))
    for keys in by_peer.values():
        keys.sort(key=priority, reverse=True)
    used, rows = set(), []
    while peers:
        again = []
        for peer in peers:
            keys = by_peer[peer]
            while keys and keys[-1] in used:
                keys.pop()
            if not keys:
                continue
            key = keys.pop()
            used.add(key)
            if keys:
                again.append(peer)
            groups = contacts[key]
            left, right = groups[anchor], groups[peer]
            total = len(board.nets[key]["ends"])
            rows.append(dict(net=key, left=first(left), right=first(right),
                             leftCount=len(left), rightCount=len(right),
                             participants=len(groups), total=total,
                             hidden=total-sum(map(len,groups.values()))))
        peers = again
    return anchor, len(by_peer), rows


def draw(board, uid=None, offset=0):
    d = board.d
    auto = uid is None
    uid, peers, rows = candidates(board, uid)
    require(not offset or offset < len(rows), "agent.offset", "outside visible networks")
    board.show("neighbors", dict(uid=uid), offset)
    board.part, board.net_id = uid, None
    board.width = max(1, min(d.limit-1, 3 if d.viewport_small else 6))
    board.available = len(rows)
    current = board.selected = rows[offset:offset+board.width]
    ids = list(dict.fromkeys([uid]+[r["right"]["part"] for r in current]))
    links, contacts, lanes = [], [], []
    for r in current:
        key = r["net"]
        other = r["right"]["part"]
        net = board.nets[key]
        links.append(edge(uid, other, "peer", net["name"]))
        lane = {k:r[k] for k in ("total","leftCount","rightCount","participants","hidden")}
        for side in ("left","right"):
            item = r[side]
            lane[side] = len(contacts)
            contacts.append(review.contact(board,key,item))
            d.proofs.append(review.endpoint_proof(board,key,item))
        lanes.append(lane)
    folded = len(board.on[uid])-len(rows)
    title = board.parts[uid]["ref"]+" · 同网器件"
    note = "每网展开两处"+("焊盘" if board.pad_mode else "端子")+"，其余端点可在单网中回查"
    if not rows:
        note = "对端连接器已收起" if folded else "没有已核对的多器件网络，不能据此判定断开"
    d.view = scene(title, [board.chip(u,focus=u==uid) for u in ids], links,
                   note=note, omitted=len(rows)-len(current))
    d.view["designReview"] = dict(review.identity(board), mode="neighbors",
        parts=[review.component(board,u) for u in ids], contacts=contacts, shared=[],
        lanes=lanes, peers=peers, auto=auto, origin=None, network=None, include=board.include,
        folded=folded, other=0, offset=offset, available=len(rows), shown=len(current),
        previous=offset>0, next=offset+len(current)<len(rows))
    d.task = "C2"
