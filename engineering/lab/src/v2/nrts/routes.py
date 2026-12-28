"""Trace explicit native endpoints only. No same-name, part-internal or board-to-board shortcuts."""
from collections import defaultdict, deque
from functools import lru_cache
from .board_view import _head
from .kernel import require
from .store import subject_stamp


def ancestors(items, key):
    chain = []
    while key is not None:
        require(key in items and key not in chain, "route.ownership", key)
        if items[key]["kind"] == "part":
            chain.append(key)
        key = items[key].get("owner")
    return chain


def _ports(items, key):
    item = items.get(key) if isinstance(key, str) else None
    require(item and item["kind"] in ("part", "port"), "route.target", key)
    if item["kind"] == "part":
        return {e["id"] for e in items.values() if e["kind"] == "port" and e["owner"] == key}
    return {key}


def _proofs(w, state, edges):
    """Re-read only sources actually traversed. A quotation does not certify applicability."""
    found, verified = defaultdict(list), defaultdict(list)
    for doc, b in state["bindings"].items():
        for link in b["links"]:
            if link["id"] in edges and link.get("quote"):
                found[link["id"]].append((doc, link))
    for uid, links in found.items():
        stamp = subject_stamp(state["items"], uid)
        for doc, link in links:
            index = link.get("index")
            if type(index) is not int or index < 0 or link.get("subject") != stamp:
                continue
            row = next(w.source_rows(state["sources"][doc], index), None)
            require(row and row["locator"] == link["locator"] and link["quote"] in row["text"],
                    "route.evidence", uid)
            verified[uid].append(dict(doc=doc, sha=state["bindings"][doc]["sha256"],
                                      origin=link.get("origin"), index=index, locator=link["locator"]))
    return verified


def search(w, base, start, end, mode="structure", max_hops=24, limit=4, *, require_quotes=False, only_flow=None,
           transfer_scope=None):
    require(w.roots is None and not w.frozen, "access.native", "whole workspace required")
    rev, state = w.read()
    require(type(base) is int and base == rev, "edit.conflict", rev)
    require("native" in state, "route.native", rev)
    require(type(max_hops) is int and 1 <= max_hops <= 64 and type(limit) is int and 1 <= limit <= 8
            and mode in ("structure", "interface", "flow") and type(require_quotes) is bool, "route.options", base)
    items = state["items"]
    if only_flow is not None:
        require(mode=="flow" and type(only_flow) is str and only_flow in items
                and items[only_flow]["metaclass"]=="FlowUsage" and items[only_flow]["kind"]=="connection"
                and (items[only_flow]["left"],items[only_flow]["right"])==(start,end),"route.options","flow selection")
    sources, targets = _ports(items, start), _ports(items, end)
    require(start != end and not (sources & targets), "route.overlap", base)
    links, citations, incidence = {}, set(), set()
    for binding in state["bindings"].values():
        for link in binding["links"]:
            if link.get("quote"):
                citations.add(link["id"])
            if link.get("origin") == "layout" and link.get("role") == "padOnNet":
                incidence.add(link["id"])
    from .assembly import outdated
    stale = outdated(state,w)
    blocked = set()
    omitted = []
    graph = defaultdict(list)
    for uid, e in sorted(items.items()):
        if only_flow is not None and uid!=only_flow:
            continue
        meta = e.get("metaclass")
        if meta not in ("ConnectionUsage", "FlowUsage", "InterfaceUsage"):
            continue
        if (meta == "FlowUsage") != (mode == "flow") or (mode == "interface" and meta != "InterfaceUsage"):
            continue
        if e["kind"] != "connection":
            omitted.append(uid)
            continue
        if uid in stale or (require_quotes and uid not in citations):
            blocked.add(uid)
            continue
        a, b = e["left"], e["right"]
        require(items[a]["kind"] == items[b]["kind"] == "port", "route.endpoints", uid)
        cargo = tuple(k for k in e.get("references", []) if items[k]["metaclass"] == "ItemDefinition")
        links[uid] = e, cargo
        graph[a].append((b, uid))
        if mode != "flow":
            graph[b].append((a, uid))

    # A bounded breadth-first search enumerates alternatives without revisiting a port on one path.
    # Never continue an untyped flow through a port with another payload.
    paths, ends, branches = [], {}, {}
    budget, expanded = 12000, 0
    queue = deque((key, (key,), (), None) for key in sorted(sources))
    limited = len(queue) > budget
    while queue and len(paths) < limit and expanded < budget:
        key, chain, used, cargo = queue.popleft()
        expanded += 1
        if key in targets:
            paths.append((chain, used))
            continue
        options = []
        for other, uid in graph.get(key, []):
            if other in chain:
                continue
            payload = links[uid][1]
            if mode == "flow" and used and (len(payload) != 1 or payload != cargo):
                ends.setdefault(key, "payload_not_proven")
                continue
            options.append((other, uid, payload))
        if not options:
            ends.setdefault(key, "no_explicit_continuation")
        if len(options) > 1:
            branches[key] = max(len(options), branches.get(key, 0))
        if len(used) == max_hops and options:
            limited = True
            ends[key] = "hop_limit"
            continue
        for other, uid, payload in options:
            if expanded + len(queue) >= budget:
                limited = True
                break
            queue.append((other, chain+(other,), used+(uid,), payload))

    proof = _proofs(w, state, {k for _, edges in paths for k in edges})
    @lru_cache(maxsize=2048)
    def endpoint(k):
        item = items[k]
        return dict(id=k, path=item["path"], owner=item["owner"], scopes=ancestors(items, k))

    answer = []
    for chain, edges in paths:
        steps = []
        for a, b, uid in zip(chain, chain[1:], edges):
            link, payload = links[uid]
            left, right = endpoint(a), endpoint(b)
            same = left["owner"] == right["owner"]
            boundary = left["owner"] in right["scopes"] or right["owner"] in left["scopes"]
            role = ("membership" if uid in incidence else "flow" if mode == "flow" else
                    "interface" if link["metaclass"] == "InterfaceUsage" else
                    "internal" if same else "boundary" if boundary else "connection")
            citations = proof[uid]
            require(not require_quotes or citations, "route.evidence", uid)
            steps.append(dict(id=uid, path=link["path"], role=role, file=link["file"], start=left, end=right,
                              direction="declared" if mode == "flow" else "unknown",
                              payload=list(payload) if mode == "flow" else [], evidence=citations[:8],
                              evidenceCount=len(citations)))
        answer.append(steps)
    if transfer_scope is not None and mode!="flow":
        _annotate_interfaces(w,state,answer,transfer_scope,stale,require_quotes)
    _head(w, rev)
    return dict(revision=rev, mode=mode, start=start, end=end, paths=answer, requireQuotes=require_quotes,
                scope="model_only", assembly="unknown", feasibility="unknown",
                status="found" if paths else "inconclusive" if limited or omitted else "no_explicit_path",
                missingPorts=[k for k, ps in ((start, sources), (end, targets)) if not ps],
                truncated=bool(queue) or limited, expanded=expanded, omitted=len(omitted), withoutQuotes=len(blocked), stale=len(stale),
                branches=[dict(port=k, choices=v) for k, v in list(branches.items())[:16]],
                stops=[dict(port=k, reason=v) for k, v in list(ends.items())[:16]])


def _annotate_interfaces(w,state,paths,scope,stale,quoted):
    """Overlay independent transfer declarations AFTER path selection. Never add a hop.

    Pair only exact port occurrences. Wires, net membership, path order, port
    conjugation and the spelling of labels cannot give an interface direction.
    """
    steps=[s for path in paths for s in path if s["role"]=="interface"]
    if not steps:
        return
    wanted={frozenset((s["start"]["id"],s["end"]["id"])) for s in steps}
    found=defaultdict(list)
    items=state["items"]
    for uid,e in items.items():
        if e.get("metaclass")!="FlowUsage" or e["kind"]!="connection" or e.get("projectionOnly"):
            continue
        a,b=e["left"],e["right"]
        pair=frozenset((a,b))
        if pair not in wanted or uid in stale:
            continue
        if any(not scope.includes(k) or k in scope.layout_ids or items[k].get("projectionOnly")
               for k in (uid,a,b)):
            continue
        if not any(items[k].get("anonymous") for k in (a,b)):
            found[pair].append(uid)
    proof=_proofs(w,state,{k for ids in found.values() for k in ids})
    for s in steps:
        a,b=s["start"]["id"],s["end"]["id"]
        ids=sorted(k for k in found[frozenset((a,b))] if not quoted or proof[k])
        if not ids:
            continue
        grouped=defaultdict(list)
        for key in ids:
            grouped["along" if items[key]["left"]==a else "against"].append(key)
        s.update(transfer="multiple" if len(grouped)>1 else next(iter(grouped)),
                 directionSources=ids,transferSources=dict(grouped))


def visited_items(result):
    return {uid for path in result["paths"] for step in path
            for uid in (step["id"],*step.get("directionSources",()))}


def check_sources(w,lib,key,result):
    """Check all actual files cited by a path before a host displays it."""
    if lib is None:
        return result
    visited=visited_items(result)
    checked=check_documents(w,lib,key,result["revision"],visited)
    return dict(result,checkedDocuments=checked)


def check_documents(w,lib,key,revision,visited):
    """Verify cited sources (including schedule dependencies) without inventing a path."""
    from .refresh import read
    rev,state=w.read()
    require(rev==revision,"edit.conflict",rev)
    docs=set()
    for doc,binding in state["bindings"].items():
        for link in binding["links"]:
            if link["id"] in visited and link.get("quote"):
                docs.add(doc)
                if link.get("origin")=="schedule":
                    docs.update(link["depends"])
                if link.get("origin")=="layout_schedule":
                    docs.add(link["designSource"])
    for doc in sorted(docs):
        read(lib,key,state,doc)
    _head(w,rev)
    return len(docs)
