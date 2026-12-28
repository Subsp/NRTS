"""Bounded views of an authorised compiled system, independent of the example vocabulary."""
from collections import Counter, defaultdict, deque
from dataclasses import replace
import re

from ..dialog.scenes import FACET_WORDS, TITLES, ROLES
from ..kernel import require
from .state import Focus, action, finish, page, row, target, unique_targets, words


PART_LIMIT=5
LINK_LIMIT=6
PORT_LIMIT=6
FACTS={"behavior","function","requirement"}
DECLARATION_TYPES={
    "ActionUsage":"动作","ActionDefinition":"动作定义","PerformActionUsage":"执行动作","AllocationUsage":"分配",
    "RequirementUsage":"需求","RequirementDefinition":"需求定义","AssertConstraintUsage":"断言约束",
    "SatisfyRequirementUsage":"满足关系","VerificationCaseUsage":"验证用例","VerificationCaseDefinition":"验证用例定义",
    "StateDefinition":"状态定义","StateUsage":"状态","TransitionUsage":"迁移",
}
LENSES=dict(FACET_WORDS,数据流="data",电路="electrical",传输="flow",功耗="energy",热="thermal")


def qualify(g):
    """Use the shortest distinguishing ownership suffix. No ordinal or temporary alias."""
    chains={}
    for key in g.nodes:
        names=[]
        u=key
        while u and len(names)<=64:
            names.append(g.book.name(u))
            u=g.items[u].get("owner")
        chains[key]=names
    from collections import Counter
    labels={}
    remaining=set(chains)
    for size in range(1,max(map(len,chains.values()),default=0)+1):
        suffixes={k:" / ".join(reversed(names[:size])) for k,names in chains.items()}
        counts=Counter(map(words,suffixes.values()))
        for key in tuple(remaining):
            if counts[words(suffixes[key])]==1:
                labels[key]=suffixes[key]
                remaining.remove(key)
        if not remaining:
            break
    # Identical hierarchy in different documents still needs the actual document.
    for key in remaining:
        labels[key]=g.items[key]["file"]+" / "+suffixes[key]
    return labels


def trail(g, scope):
    path=[]
    while scope and scope not in path:
        path.append(scope)
        scope=g.nodes[scope]["parent"]
    return list(reversed(path))


def container(g, scope, uid):
    """The child boundary at this level. This does not translate the actual terminal."""
    path=trail(g,uid)
    if scope is None:
        return path[0] if path else None
    if uid==scope:
        return uid
    return path[path.index(scope)+1] if scope in path else None


def owner(g,key):
    if key in g.nodes:
        return key
    if key in g.ports:
        return g.ports[key]["owner"]
    if key in g.edges:
        return g.edges[key]["a"]
    return None


def port(g,uid):
    p=g.ports[uid]
    return target(uid,g.part_port(uid),kind="port",owner=p["owner"],domain=p["domain"],
                  detail=p["title"],witnesses=[uid])


def matching(g, raw, *, terminals=True):
    """Only exact model spellings, explicit source aliases, or a qualified ownership path."""
    name=words(raw)
    if not name:
        return []
    options=set()
    for key in g.nodes:
        ext=g.book.external.get(key)
        original=g.book.name(key)
        if ext and original.endswith(" | "+ext) and name==words(original.removesuffix(" | "+ext)):
            options.add(key)
        if name in (words(g.title(key)),words(original),words(g.items[key]["path"]),
                    words(g.book.path(key,64))):
            options.add(key)
    if terminals:
        for key,p in g.ports.items():
            if name in (words(g.part_port(key)),words(g.title(p["owner"])+"的"+p["title"]),
                        words(g.items[key]["path"]),words(g.book.path(key,64))):
                options.add(key)
    for term,keys in g.book.labels.items():
        if words(term)==name:
            options.update(k for k in keys if k in g.nodes or terminals and k in g.ports)
    return sorted(options,key=lambda k:(g.items[k]["path"],g.items[k]["file"]))


def projected(g, scope, f):
    """Separate directed transfer from the physical graph and retain boundary witnesses."""
    from .equipment import link
    allowed=set(g.children_of(scope))
    if scope:
        allowed.add(scope)
    direct=f.section in ("near","ports","common","direct") or f.anchor in g.ports
    first={} if direct else {k:container(g,scope,k) for k in g.nodes}
    result=[]
    for key,e in g.edges.items():
        x,y=(e["a"],e["b"]) if direct else (first.get(e["a"]),first.get(e["b"]))
        if not direct and (x not in allowed or y not in allowed):
            continue
        if f.facet!="structure" and f.facet not in e["facets"]:
            continue
        if x==y and not (e["role"]=="internal" and e["a"]==x and
                          (f.details or f.section=="ports" or f.section=="near")):
            continue
        if e["role"]=="flow" and f.facet not in ("data","flow","communication","software","energy"):
            siblings=g.by_ports[frozenset((e["left"],e["right"]))]
            if not direct or any(g.edges[i]["role"]=="interface" for i in siblings):
                continue
        if f.facet in ("data","communication","software","energy") and e["role"]=="interface" and any(f.facet in t["facets"] for t in g.paired_flows(e)):
            continue
        if f.anchor:
            if f.anchor in g.ports and f.anchor not in (e["left"],e["right"]):
                continue
            if f.anchor in g.nodes and f.anchor not in (x,y):
                continue
        edge=link(g,g.combined(e))
        edge.update(drawA=x,drawB=y,endpoints=[e["left"],e["right"]],
                    boundary=x!=e["a"] or y!=e["b"])
        result.append(edge)
    return sorted(result,key=lambda e:(g.items[e["id"]]["path"],g.items[e["id"]]["file"]))


def order_parts(g, uids, links, seed=None):
    """Group nearby parts while visiting each part exactly once. Keep sparse groups stable."""
    adj=defaultdict(set)
    for e in links:
        a,b=e["drawA"],e["drawB"]
        if a!=b:
            adj[a].add(b)
            adj[b].add(a)
    def rank(k):
        return (len(adj[k]),g.items[k]["path"],g.items[k]["file"])
    pool=set(uids)
    ordered=[]
    stack=deque()
    if seed in pool:
        stack.append(seed)
    left=iter(sorted(pool,key=rank))
    while pool:
        if not stack:
            stack.append(next(k for k in left if k in pool))
        here=stack.popleft()
        if here not in pool:
            continue
        pool.remove(here)
        ordered.append(here)
        stack.extend(sorted(adj[here]&pool,key=rank))
    return ordered


def connected_pages(ordered, links, size):
    """Use spare space on the last page to keep connected neighbours together.

    The traversal and number of groups stay fixed. Minimise the number of
    boundary crossings, then prefer the original page breaks for equal costs.
    Only size-1 unused slots can move across the entire projection.
    """
    total=len(ordered)
    count=max(1,(total+size-1)//size)
    if count==1:
        return [ordered]
    slack=count*size-total
    if not links or not slack:
        return [ordered[i:i+size] for i in range(0,total,size)]
    index={k:i for i,k in enumerate(ordered)}
    cuts=[0]*(total+1)
    for edge in links:
        a=index.get(edge["drawA"])
        b=index.get(edge["drawB"])
        if a is None or b is None or a==b:
            continue
        lo,hi=sorted((a,b))
        cuts[lo+1]+=1
        cuts[hi+1]-=1
    for pos in range(1,total+1):
        cuts[pos]+=cuts[pos-1]
    costs={0:(0,0)}
    trail=[]
    for page in range(1,count):
        step={}
        for used in range(slack+1):
            score,prior=min((v,k) for k,v in costs.items() if k<=used)
            step[used]=((score[0]+cuts[page*size-used],score[1]+used),prior)
        trail.append([step[k][1] for k in range(slack+1)])
        costs={k:v[0] for k,v in step.items()}
    used=min(costs,key=costs.get)
    end=total
    pages=[]
    for page in range(count-1,0,-1):
        start=page*size-used
        pages.append(ordered[start:end])
        end=start
        used=trail[page-1][used]
    pages.append(ordered[:end])
    return list(reversed(pages))


def _context_counts(g,scope,nodes,links,elements):
    """Count hidden neighbours by endpoint. Never replace an internal segment by an edge."""
    visible={r["id"] for r in elements}
    suppressed=Counter(k for e in links if e["id"] not in visible for k in {e["drawA"],e["drawB"]})
    owners={n["id"] for n in nodes if n["childCount"] and n["id"]!=scope}
    folded=Counter()
    if owners:
        lookup={k:container(g,scope,k) for k in g.nodes}
        for e in g.edges.values():
            owner=lookup.get(e["a"])
            if owner in owners and owner==lookup.get(e["b"]) and e["role"]!="flow":
                folded[owner]+=1
    for n in nodes:
        key=n["id"]
        if suppressed[key]:
            n["otherLinks"]=suppressed[key]
        if folded[key]:
            n["nestedLinks"]=folded[key]


def _facts(g, f, ids, focus):
    """A declaration or a reference is never drawn as a material connection."""
    chart=g.d.chart
    local=set(ids)
    matched=[]
    seen=set()
    for e in chart["links"]:
        if f.facet not in e["facets"] or e["role"] not in ("references","owns"):
            continue
        a,b=e["left"],e["right"]
        if not all(g.book.includes(k) and k not in g.book.layout_ids for k in (a,b,e["id"])):
            continue
        principals={g.book.principal(k) for k in (a,b)}
        if focus and focus not in principals or not principals.intersection(local):
            continue
        ref=e["id"]
        # A part can perform several distinct actions. Its identity alone
        # cannot stand in for every action it references.
        if f.facet=="function" and e["role"]=="references" and ref==a and a in g.nodes:
            ref=b
        if ref in seen or g.items[ref].get("anonymous"):
            continue
        seen.add(ref)
        perspective=ROLES[e["role"]]
        if focus and focus in (a,b):
            if e["role"]=="owns":
                perspective="部件内声明" if a==focus else "所属声明"
            else:
                perspective="部件引用" if a==focus else "引用此部件"
        matched.append(target(ref,g.title(ref),kind="fact",role=e["role"],
                              declarationKind=DECLARATION_TYPES.get(g.items[ref]["metaclass"],"声明"),
                              perspective=perspective,witnesses=list(dict.fromkeys((e["id"],a,b))),
                              left=a,right=b,detail=ROLES[e["role"]]))
    return matched


def take(values, n, limit):
    index=min(max(0,n),max(0,(len(values)-1)//limit))
    return values[index*limit:(index+1)*limit], index


def _titles(g, f, scope):
    label=TITLES.get(f.facet,f.facet)
    trail_keys=trail(g,scope)
    title="工程拓扑" if not scope else g.title(scope)
    if f.section=="ports":
        title=g.title(owner(g,f.anchor))+" · 端口"
    elif f.section=="near":
        title=(g.part_port(f.anchor) if f.anchor in g.ports else g.title(f.anchor))+" · 相邻关系"
    return page(title,"generic",label+" · 按模型声明查看",slots={},path=[],summaries=[],breaks=[],
                scope=scope,facet=f.facet,section=f.section,anchor=f.anchor,
                trail=[dict(id=k,title=g.title(k)) for k in trail_keys])


def _nav(g, z, f):
    selected=z.get("selection") or {}
    key=selected.get("id")
    z["nav"]=[action("工程拓扑")]
    if f.section or f.scope or f.facet!="structure":
        z["nav"].append(action("回到上层"))
    z["tools"]=[]
    if key in g.nodes:
        if g.children_of(key):
            z["tools"].append(action("展开子件","展开当前部件"))
        if g.by_owner[key] and f.section!="ports":
            z["tools"].append(action("端口","查看当前部件的端口"))
    if key in g.ports or key in g.nodes:
        if f.section!="near":
            z["tools"].append(action("相邻关系","只看当前对象的相邻关系"))
        z["tools"].extend([action("选择起点"),action("选择终点")])
    if key in g.edges:
        z["tools"].extend([action("定位端点一"),action("定位端点二")])
    if z["partPage"] or z["detailPage"]:
        z["tools"].append(action("上一组"))
    if z["moreParts"] or z["moreDetails"]:
        z["tools"].append(action("下一组"))
    z["choices"]=[q for q in z["tools"] if q["title"] in ("端口","展开子件","相邻关系","定位端点一","定位端点二")][:2]


def ownership(g,scope,nodes):
    """Only direct, visible owners may create a containment tree. Never add a model connection."""
    if not scope or not nodes or any(g.items[n["id"]].get("owner")!=scope for n in nodes):
        return None
    children=g.children_of(scope)
    if any(g.items[k].get("owner")!=scope for k in children):
        return None
    for n in nodes:
        keys=g.by_owner[n["id"]]
        n["portSample"]=[dict(id=k,owner=n["id"],name=g.book.name(k)) for k in keys[:3]]
    return dict(parent=scope,name=g.title(scope),directChildren=len(children),
                childPorts=sum(len(g.by_owner[k]) for k in children),
                groupPorts=sum(n["portCount"] for n in nodes),
                parentPorts=len(g.by_owner[scope]))


def projection(g,f):
    from .equipment import actor, _rows, _scope_labels
    scope=f.scope or (g.root if g.root and g.children_of(g.root) else None)
    require(not scope or scope in g.nodes,"view.entity","unknown parent")
    z=_titles(g,f,scope)
    simple=getattr(g.d,"simple",False)
    part_limit,link_limit,port_limit=(3,3,3) if simple else (PART_LIMIT,LINK_LIMIT,PORT_LIMIT)
    # A compact group is a subset of the normal group, never a new mix of
    # members from earlier pages. Keep the ordinary offline projection intact.
    compact=bool(simple and getattr(g.d,"live",None))
    z.update(chunk=0,chunks=1,moreInGroup=False)
    def group(values,size,normal):
        full=normal if compact else size
        rows,i=take(values,f.page,full)
        shown,sub=take(rows,f.chunk,size)
        z.update(chunk=sub,chunks=max(1,(len(rows)+size-1)//size),moreInGroup=(sub+1)*size<len(rows))
        return shown,i,z["moreInGroup"] or (i+1)*full<len(values)
    focus=owner(g,f.anchor)
    links=[] if f.facet in FACTS else projected(g,scope,f)
    ids=list(g.children_of(scope))
    if scope and (any(scope in (e["drawA"],e["drawB"]) for e in links) or not ids or focus==scope):
        ids.insert(0,scope)
    if f.anchor:
        nearby=set(k for e in links for k in (e["drawA"],e["drawB"]))
        nearby.add(focus)
        ids=sorted((key for key in nearby if key in g.nodes),key=lambda k:g.items[k]["path"])
    elif f.facet!="structure" and f.facet not in FACTS:
        active={k for e in links for k in (e["drawA"],e["drawB"])}
        ids=[k for k in ids if k in active or f.facet in g.types.get(k,())]
    actual_ports=[]
    if f.section in ("common","direct"):
        from . import relations
        require(len(f.pair)==2,"view.entity","two endpoints required")
        if f.section=="common":
            links,part_index=relations.common(g,f,links,z)
            more_parts=part_index+1<z["sharedCount"]
        else:
            direct,_=relations.describe(g,*f.pair)
            links=[e for e in links if e["id"] in direct]
            require(links,"view.entity","no direct relation")
            z.update(title="直接结构连接",pair=list(f.pair),summary=f'找到 {len(links)} 条直接结构连接。')
            part_index,more_parts=0,False
        ids=shown=list(dict.fromkeys(uid for e in links for uid in (e["drawA"],e["drawB"])))
        visible_ports=[]
    elif f.section=="ports":
        require(focus in g.nodes,"view.entity","unresolved device")
        actual_ports=g.by_owner[focus]
        if f.facet!="structure":
            actual_ports=[k for k in actual_ports if f.facet in g.types.get(k,())]
        visible_ports,part_index,more_parts=group(actual_ports,port_limit,PORT_LIMIT)
        links=[e for e in links if set(e["endpoints"]).intersection(visible_ports)]
        ids=[focus]
        for e in links:
            for k in (e["drawA"],e["drawB"]):
                if k not in ids:
                    ids.append(k)
        shown=ids[:part_limit]
    else:
        ordered=order_parts(g,ids,links,focus)
        if focus in ordered:
            ordered.remove(focus)
            chunk,part_index,more_parts=group(ordered,part_limit-1,PART_LIMIT-1)
            shown=[focus]+chunk
        elif getattr(g.d,"live",None) and links and f.section not in ("near","ports"):
            pages=connected_pages(ordered,links,PART_LIMIT)
            part_index=min(max(f.page,0),len(pages)-1)
            shown,sub=take(pages[part_index],f.chunk,part_limit)
            z.update(chunk=sub,chunks=(len(pages[part_index])+part_limit-1)//part_limit,
                     moreInGroup=(sub+1)*part_limit<len(pages[part_index]),partGroups=len(pages))
            more_parts=z["moreInGroup"] or part_index+1<len(pages)
        else:
            shown,part_index,more_parts=group(ordered,part_limit,PART_LIMIT)
        visible_ports=[]
    inside=[e for e in links if e["drawA"] in shown and e["drawB"] in shown]
    crossing=sum((e["drawA"] in shown)!=(e["drawB"] in shown) for e in links)
    facts=_facts(g,f,shown,focus) if f.facet in FACTS else []
    portion,detail_index=take(facts or inside, f.slice,link_limit)
    elements=[] if facts else portion
    details=portion if facts else []
    # Only transmit the endpoint rows this screen needs. Drawn endpoint IDs always
    # refer to the original port, even on an aggregated parent card.
    used=set(visible_ports)|{k for e in elements for k in e["endpoints"]}
    if f.anchor in g.ports:
        used.add(f.anchor)
    nodes=[]
    for key in shown:
        n=actor(g,key)
        n.update(childCount=len(n["children"]),portCount=len(n["ports"]),label=g.book.name(key),
                 expand=("展开"+n["title"]) if n["children"] else "",
                 ports=[p for p in n["ports"] if p["id"] in used])
        n.pop("children")
        nodes.append(n)
    if getattr(g.d,"live",None) and not f.anchor and f.facet=="structure":
        _context_counts(g,scope,nodes,links,elements)
    ports=[port(g,k) for k in sorted(used,key=lambda k:g.items[k]["path"])]
    # Keep display badges separate from titles, aliases, direction and proof labels.
    # A new local element never inherits the origin of a parent or an endpoint.
    local=set()
    for item in nodes+elements+ports+details:
        if item["id"] in g.book.local_design:
            local.add(item["id"])
            item["localDesign"]=True
    if local:
        z["visibleLocalDesigns"]=len(local)
    _scope_labels(g,nodes+elements)
    z.update(nodes=nodes,links=elements,rows=_rows(elements),statements=details,totalStatements=len(facts),
             columns=["关系","端点一","端点二","类别"],legend=list(dict.fromkeys(e["domain"] for e in elements)),
             partPage=part_index,detailPage=detail_index,moreParts=more_parts,
             moreDetails=(detail_index+1)*link_limit<len(facts or inside),
             hiddenLinks=len(links)-len(elements),crossing=crossing,missingModel=g.outside+
             sum(g.book.includes(k) and k not in g.book.layout_ids for k in g.omitted),
             totalParts=len(ids),totalPorts=len(actual_ports),totalLinks=len(links),scopePartIncluded=scope in ids)
    preferred=elements[0]["id"] if f.section in ("common","direct") and elements else f.anchor
    if f.section=="ports":
        z["columns"]=["端口","所属部件","声明类型","当前图中"]
        z["rows"]=[row(k,g.title(k),[g.title(k),g.title(focus),g.book.types.get(k,"未声明"),
                       str(sum(k in e["endpoints"] for e in elements))+" 条关系"+
                        (" · 本地设计" if k in local else "")],
                       domain=g.ports[k]["domain"],say=port(g,k)["say"]) for k in visible_ports]
        preferred=visible_ports[0] if visible_ports else focus
    elif f.facet in FACTS:
        z["columns"]=["声明","关联一","关联二","关系性质"]
        z["rows"]=[row(e["id"],e["title"],[e["title"],g.title(e["left"]),g.title(e["right"]),e["detail"]])
                   for e in details]
    hidden=[]
    if f.section=="ports" and len(actual_ports)>len(visible_ports):
        hidden.append(f'本组 {len(visible_ports)} / {len(actual_ports)} 个端口')
    if f.section=="common" and z["sharedCount"]>1:
        hidden.append(f'第 {part_index+1} / {z["sharedCount"]} 个共同部件')
    if len(ids)>len(shown):
        hidden.append(f'另有 {len(ids)-len(shown)} 个部件')
    if crossing:
        hidden.append(f'{crossing} 条跨组关系')
    if "partGroups" in z and (others:=len(links)-len(inside)-crossing):
        hidden.append(f'其他组内有 {others} 条关系')
    if z["missingModel"]:
        hidden.append(f'{z["missingModel"]} 项尚未投影')
    if (facts or inside) and len(portion)<len(facts or inside):
        hidden.append(f'本组显示 {len(portion)} / {len(facts or inside)} 条')
    z["hidden"]=hidden
    z["offPage"]=crossing+max(0,len(inside)-len(elements))
    z["note"]=f"本组 {len(nodes)} 个部件 · {len(elements)} 条关系"
    if f.section=="ports":
        z["note"]=f"共 {len(actual_ports)} 个直接端口 · 本组 {len(visible_ports)} 个"
    elif f.facet in FACTS:
        z["note"]=f"{len(facts)} 条明确归属或引用 · 不代表实物连接" if facts else "当前范围没有明确的"+TITLES[f.facet]+"记录"
    elif not links and f.facet!="structure":
        z["note"]="当前范围没有已确认的"+TITLES.get(f.facet,f.facet)+"关系"
    elif not elements:
        z["note"]="本组没有可显示的直接关系" if not f.anchor else "当前范围没有可核实的相邻关系"
    if f.section in ("common","direct"):
        z["note"]=z["summary"]
    if crossing:
        z["note"]+=" · 可按部件展开相邻关系"
    # The first visible candidate is not a human selection. A production live
    # conversation must not accidentally turn a page change into a new referent.
    live=bool(getattr(g.d,"live",None))
    if live and f.section=="ports" and not f.explicit:
        preferred=None
    finish(z,f,unique_targets(nodes+elements+ports+details),preferred,first=not live)
    if (live and f.section=="ports" and visible_ports and not links and not z["showSource"]
            and not z["selection"] and f.facet=="structure"
            and all(k not in g.book.types and k not in local for k in visible_ports)):
        from ..project_model import DIMENSIONS
        # A quoted dimension is not a port type, mate or signal direction.
        values=[g.book.formal_port_dimensions.get(k) for k in visible_ports]
        if values[0] and len(values[0])==1 and values[0]<=DIMENSIONS and all(v==values[0] for v in values):
            z["formalPorts"]=dict(dimension=next(iter(values[0])),count=len(visible_ports))
    if (live and f.facet=="structure" and not links and not f.section and not f.anchor
            and not z["selection"] and not z["showSource"]):
        if tree:=ownership(g,scope,nodes):
            z["ownership"]=tree
            z["subtitle"]="部件归属"
            z["note"]="灰色支线表示部件归属 · 本组 "+str(tree["groupPorts"])+" 个子件端口"
    _nav(g,z,f)
    if z["showSource"]:
        sources(g,z,f)
    return z


def sources(g,z,f):
    """Show a single exact, re-read row next to the model declaration. Do not select by name."""
    from ..agent_sources import citation
    from .equipment import evidence
    chosen=z["selection"]
    refs=list(dict.fromkeys(chosen.get("witnesses") or [chosen["id"]]))
    rows=[(uid,p) for uid in refs for p in g.book.proofs.get(uid,())]
    z["evidence"]=evidence(g,f.view,chosen)
    if not rows and g.d.lib and chosen["id"] in g.items:
        from ..relation_draft import archived
        from ..agent.proofs import fingerprint
        uid=chosen["id"]
        for item in archived(g.d.w,g.s,uid):
            doc=item["doc"]
            require(doc in g.s["bindings"] and g.s["bindings"][doc]["sha256"]==item["sha"],
                    "source.stale","candidate snapshot")
            row,=g.d.w.source_rows(g.s["sources"][doc],item["index"])
            require(fingerprint(row)==item["mark"] and item["cell"] in row["text"],
                    "source.stale","candidate locator")
            rows.append((uid,dict(item,locator=row["locator"])))
    if not rows or g.d.lib is None:
        return
    index=max(0,min(f.citation,len(rows)-1))
    uid,p=rows[index]
    record=citation(g.d.lib,g.d.key,g.d.w,g.rev,p["doc"],p["sha"],p["index"])
    require(p["locator"]==record["locator"],"source.locator",p["doc"])
    loc=record["locator"]
    where=next((prefix+str(loc[k])+end for k,prefix,end in [
        ("row","第 "," 行"),("line","第 "," 行"),("page","第 "," 页"),("paragraph","第 "," 段")
    ] if k in loc),"已定位记录")
    if "table" in loc:
        where="表 "+str(loc["table"])+" "+where
    elif loc.get("sheet") and loc.get("sheet")!="CSV":
        where=str(loc["sheet"])+" "+where
    z.update(citation=index,citations=len(rows))
    z["evidence"].insert(0,dict(id=uid,title="待核方案依据" if "mark" in p else "资料原文",source=g.d.source_name(p["doc"])+" · "+where,
                                text=record["text"],origin=dict(record,id=uid)))
    z["choices"]=[]
    if index:
        z["choices"].append(action("上一条资料依据"))
    if index+1<len(rows):
        z["choices"].append(action("下一条资料依据"))


def point_key(g,k,*,near=False,section=""):
    obj=owner(g,k)
    require(obj is not None,"view.entity","target is outside scope")
    return Focus("generic",key="" if section=="ports" else k,scope=g.nodes[obj]["parent"] or "",
                 anchor=k,section=section or ("near" if near else ""))


def detail_step(desk, direction):
    z=desk.d.view
    f=desk.f
    if direction>0:
        if z["moreDetails"]:
            target=replace(f,slice=z["detailPage"]+1)
        elif z["moreParts"]:
            target=replace(f,page=z["partPage"]+1,slice=0)
        else:
            return desk.d.say("已经是最后一组。当前选择保留。")
    elif z["detailPage"]:
        target=replace(f,slice=z["detailPage"]-1)
    elif z["partPage"]:
        previous=replace(f,page=z["partPage"]-1,slice=0)
        # Restore the last slice, not just its first set of relations.
        count=projection(desk.g,replace(previous,source=False,slice=10**8))["detailPage"]
        target=replace(previous,slice=count)
    else:
        return desk.d.say("现在是第一组。当前选择保留。")
    return desk.show(target.select(""))


def view_request(q):
    """Only consume actual view requests. Keep edits, constraints and artifact queries available."""
    q=re.sub(r"^(?:请|帮我|给我|我想|再|现在|回到|返回|换成|换到|切换成|切换到|切到|显示|看一下|只看|打开|查看|看看|看|转到|这个部件的|当前部件的)+","",q)
    for term in sorted(LENSES,key=len,reverse=True):
        if q.startswith(term) and q[len(term):] in ("","图","维度","视图","关系","层","拓扑","通路"):
            return LENSES[term]
    return None


def navigate(desk, q):
    d,g,f,z=desk.d,desk.g,desk.f,desk.d.view
    selected=z.get("selection") or {}
    k=selected.get("id")
    obj=owner(g,k)
    def ask(matches,mode):
        from .equipment import actor
        return desk.ask([actor(g,k) if k in g.nodes else port(g,k) for k in matches],
                        "这个名称有多处声明。请告诉我所属部件和名称。",action_name="resolve:"+mode)
    def resolve(text):
        if text in ("","它","这个","此处","这里","当前","当前对象","当前部件","当前选中","这个部件","选中的对象"):
            return [k] if obj else []
        matches=matching(g,text)
        if f.scope and len(matches)>1:
            local=[i for i in matches if f.scope in trail(g,owner(g,i))]
            if local:
                return local
        return matches
    if f.source and q in ("下一条资料依据","上一条资料依据","下一条依据","上一条依据"):
        i=z.get("citation",0)+(1 if q.startswith("下") else -1)
        if not 0<=i<z.get("citations",0):
            return d.say("当前没有更多的资料引用。")
        return desk.show(replace(f,citation=i),remember=False)
    if q in ("显示工程拓扑","打开整机总图","工程拓扑","工程总图","回到总图","整机总图","整机拓扑","打开总图","全局","恢复总览","完整总图","回到整机","显示整机拓扑","回到工程拓扑"):
        desk.picking=None
        return desk.show(Focus("generic"))
    if q in ("回到上层","上层","上一层","返回上层","回到上一级"):
        if f.section or f.anchor or f.facet!="structure":
            parent=owner(g,f.anchor)
            return desk.show(Focus("generic",key=parent or "",scope=f.scope,explicit=bool(parent)))
        if f.scope:
            parent=g.nodes[f.scope]["parent"]
            return desk.show(Focus("generic",key=f.scope,scope=parent or ""))
        return d.say("已经在工程顶层。")
    if q in ("下一组","上一组","下一页","上一页","再看一组","还有呢"):
        return detail_step(desk,1 if q.startswith(("下","再","还")) else -1)
    if q in ("定位端点一","定位端点二","查看起点端口","查看终点端口") and k in g.edges:
        key=g.edges[k]["left" if q in ("定位端点一","查看起点端口") else "right"]
        return desk.show(point_key(g,key,near=True))
    if desk.choices and (desk.choices_action or "").startswith("resolve:"):
        answer=q.removeprefix("定位")
        named=[x for x in desk.choices if answer==words(x["title"]) or
               answer==words(g.book.external.get(x["id"],""))]
        if len(named)==1:
            action_type=desk.choices_action.split(":")[1]
            verb={"near":"查看","locate":"定位","descend":"展开","ports":"列出"}[action_type]
            q=verb+words(named[0]["title"])+{"near":"的相邻关系","ports":"的端口"}.get(action_type,"")
    if term:=view_request(q):
        anchor=f.anchor
        if f.explicit and (k in g.nodes or k in g.ports):
            anchor=k
        if f.section=="ports" and not f.explicit:
            anchor=f.anchor
        if q.startswith(("全部","全图")):
            anchor=""
        if anchor in g.nodes or anchor in g.ports:
            return desk.show(replace(point_key(g,anchor,near=True),facet=term))
        return desk.show(Focus("generic",facet=term,scope=f.scope))
    if re.search(r"新建|添加|建立|修改|移除|删除|调整|替换|取消|申请|批准|确认|设置|保存|版本|方案|写入|运行|生成|资料目录",q):
        return None
    normalized=re.sub(r"^(?:能否|麻烦|请|帮我|给我|带我|我想|我想要|继续|只看|我想看看)+","",q)
    if normalized in ("相邻关系","相邻通路","相邻设备","看它的相邻关系","当前对象的相邻关系",
                       "它还连着什么","它接到了哪里","看它的连接","信息太多","太复杂了","精简","简单点","少显示一些"):
        return desk.show(point_key(g,k,near=True)) if obj else d.say("请先指明部件或端口。")
    query=None
    if m:=re.fullmatch(r"(?:(?:列出|展开|显示|查看|打开|看看|看|查)?)(.*?)(?:的|有哪些|有多少)?(?:直接)?端口(?:列表|清单|有哪些)?",normalized):
        query,mode=m[1],"ports"
    elif m:=re.fullmatch(r"(?:展开|下钻到|进入|深入|打开)(.*?)(?:的内部|的子件|的下层|内部|子件)?",normalized):
        query,mode=m[1],"descend"
        if query in ("通路","路径","内部通路","来源","资料","对话",""):
            return None
    elif m:=re.fullmatch(r"(?:看看|看|查看|显示|查)?(.+?)(?:的相邻关系|的相邻通路|连着什么|与谁相连|接到了哪里|接了什么|的直接连接)",normalized):
        query,mode=m[1],"near"
    elif m:=re.fullmatch(r"(?:定位|选中|聚焦|找到|找一下)(.+)",normalized):
        query,mode=m[1],"locate"
    if query is not None:
        matches=resolve(query)
        if not matches:
            return None
        if len(matches)>1:
            return ask(matches,mode)
        uid=matches[0]
        main=owner(g,uid)
        if mode=="descend" and g.children_of(main):
            return desk.show(Focus("generic",scope=main))
        if mode in ("ports","descend"):
            return desk.show(point_key(g,main,section="ports"))
        if desk.picking=="end" and desk.return_to and uid!=desk.return_to:
            start=desk.return_to
            desk.picking=None
            return desk.route(start,uid)
        return desk.show(point_key(g,uid,near=True))
    return None
