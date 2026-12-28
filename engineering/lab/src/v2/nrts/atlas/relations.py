"""Explain adjacency separately from end-to-end continuity.

Only literal model port references may justify a line. Two different ports on
one component, with no declared internal relation, are not a traversal.
"""
from collections import defaultdict

from .state import Focus
from .explore import owner
from ..kernel import require


def describe(g, a, b):
    """Index the selected endpoints' immediate structural neighbours, without a transitive join."""
    aa,bb = owner(g,a),owner(g,b)
    require(aa and bb and a!=b, "route.overlap","choose distinct endpoints")
    sides = [defaultdict(list),defaultdict(list)]
    direct=[]
    for uid,edge in g.bonds.items():
        for first,second,left,right in (("a","b","left","right"),("b","a","right","left")):
            if edge[first]==aa and (a==aa or a==edge[left]):
                if edge[second]==bb and (b==bb or b==edge[right]):
                    direct.append(uid)
                if edge[second] not in (aa,bb):
                    sides[0][edge[second]].append((uid,edge[right]))
            if edge[first]==bb and (b==bb or b==edge[left]) and edge[second] not in (aa,bb):
                sides[1][edge[second]].append((uid,edge[right]))
    shared=[]
    if aa!=bb:
        for hub in sorted(sides[0].keys() & sides[1].keys(), key=lambda k:(g.items[k]["path"],g.items[k]["file"])):
            first,second=[s[hub] for s in sides]
            overlap=set(p for _,p in first)&set(p for _,p in second)
            # Alternate the two sides so even the first page tells the full story.
            ids=[]
            for i in range(max(len(first),len(second))):
                for hits in (first,second):
                    if len(hits)>i:
                        ids.append(hits[i][0])
            shared.append(dict(id=hub,commonPorts=sorted(overlap),relations=ids))
    return list(dict.fromkeys(direct)),shared


def common(g, f, links, z):
    """One common component per page. Never draw a line between unrelated terminals."""
    _,items=describe(g,*f.pair)
    require(items, "view.entity","no common neighbour")
    index=min(max(f.page,0),len(items)-1)
    hub=items[index]
    edges={e["id"]:e for e in links}
    require(set(hub["relations"])<=edges.keys(),"view.entity","missing neighbour")
    via=g.title(hub["id"])
    z.update(title="共同部件 · "+via,shared=[hub],sharedCount=len(items),pair=list(f.pair))
    z["summary"]=("两端都接到"+via+("的同一端口。方向和实际传输仍需依据。" if hub["commonPorts"] else
                                     "，落在不同端口。仅凭共同部件无法确认内部连通。"))
    return [edges[k] for k in hub["relations"]],index


def answer(desk, a, b, *, shared=False, direct=False, relationship=False):
    d,g=desk.d,desk.g
    if a==b or owner(g,a)==owner(g,b) and (a in g.nodes or b in g.nodes):
        return d.say("这两个名称指向同一部件或它自己的端口。请给出两个不同的端口或部件。")
    links,hubs=describe(g,a,b)
    if shared or relationship and not direct and not links and hubs:
        if not hubs:
            return d.say("没有找到两端都直接接入的其他部件。不能据此判断是否存在更长的路径。")
        return desk.show(Focus("generic",section="common",pair=(a,b),key=hubs[0]["relations"][0]))
    if (direct or relationship) and links:
        return desk.show(Focus("generic",section="direct",pair=(a,b),key=links[0]))
    response=desk.route(a,b)
    if direct and not links:
        return d.say("没有直接结构连接。"+response["answer"])
    return response
