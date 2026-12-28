"""Task-specific projections. A grouping is display-only and cannot become a model assertion."""
from collections import Counter, defaultdict
import re

from ..intent import FACETS
from ..example_terms import EXAMPLE_NAMES

TITLES = {**{v:k for k,v in FACETS.items()},"structure":"结构","electrical":"电气",
          "physical":"物理","requirement":"需求与约束","flow":"有向流"}
VERDICT = dict(satisfied="满足", violated="违反", undecided="缺依据", not_applicable="不适用")
ROLES = dict(connection="连接",internal="器件内通路",boundary="跨层",interface="配接",flow="有向流",
             membership="同网",owns="归属",contains="包含",references="引用",peer="同网",terminal="端点")
FACET_WORDS = {**FACETS, "热学":"thermal","热设计":"thermal","电路":"electrical","光路":"optical",
               "液路":"fluid","传输方向":"flow","约束视图":"requirement","功率":"energy"}


def compact(value, limit=48):
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[:limit-1]+"…"


def node(uid, name, detail="", kind="part", *, tone="", focus=False, tag=""):
    return dict(id=uid, name=compact(name,80), detail=compact(detail,80), kind=kind, tone=tone,
                focus=bool(focus), tag=compact(tag,18))


def edge(a,b,role="connection",label="",*,tone="",count=1):
    return dict(a=a,b=b,role=role,label=compact(label or ROLES.get(role,role),28),
                directed=role=="flow",tone=tone,count=count)


def scene(title,nodes=(),links=(),*,note="",kind="graph",omitted=0):
    ids={n["id"] for n in nodes}
    assert len(ids)==len(nodes) and all(e["a"] in ids and e["b"] in ids for e in links)
    return dict(title=compact(title,72),nodes=list(nodes),links=list(links),
                note=compact(note,100),kind=kind,omitted=omitted)


def cards(title, rows, *, note="", offset=0, limit=5):
    current=rows[offset:offset+limit]
    if len(rows)>len(current):
        note=f"第 {offset+1}–{offset+len(current)} 项，共 {len(rows)} 项。"+note
    return scene(title,current,kind="list",note=note,omitted=len(rows)-len(current))


def natural(text):
    """Order visible designators by numeric runs without converting numbers into identities."""
    # Preserve case and leading-zero distinctions in the tie breaker. Avoid
    # parsing arbitrary input as an unbounded decimal integer.
    return tuple((len(s.lstrip("0")),s.lstrip("0"),len(s)) if i%2 else s.casefold()
                 for i,s in enumerate(re.split(r"([0-9]+)",text)))


def connected(ids,links,first=None):
    """Keep neighbors together without inventing a link at the edge of each page."""
    neighbors=defaultdict(set)
    for a,b in links:
        neighbors[a].add(b)
        neighbors[b].add(a)
    ranked={x:i for i,x in enumerate(ids)}
    weight=lambda uid:(-len(neighbors[uid]),ranked[uid])
    selected=[]
    rest=set(ids)
    while rest:
        if not selected and first in rest:
            chosen=first
        else:
            chosen=min(rest,key=lambda u:(-sum(n in neighbors[u] for n in selected[-5:]),*weight(u)))
        selected.append(chosen)
        rest.remove(chosen)
    return selected


def definition_members(items):
    """Explicit features of reusable definitions are not installed objects.

    Keep them addressable for type inspection, without putting interface ends,
    item payloads or abstract children in the instance namespace.
    """
    known={}
    definitions={"PartDefinition","PortDefinition","ConjugatedPortDefinition","InterfaceDefinition","ItemDefinition"}
    for uid in items:
        trail=[]
        current=uid
        while current not in known:
            owner=items[current].get("owner")
            if owner not in items:
                known[current]=False
            elif items[owner]["metaclass"] in definitions:
                known[current]=True
            else:
                trail.append(current)
                if len(trail)>len(items):
                    raise ValueError("cyclic ownership")
                current=owner
        for k in trail:
            known[k]=known[current]
    return {k for k,v in known.items() if v}


def display_names(items,records):
    """Readable names in the local projection only. Keep native names and record IDs intact."""
    groups=defaultdict(list)
    for uid,sources in records.items():
        if len(sources)!=1:
            continue
        label,external,folders=next(iter(sources))
        if not label or not label.isprintable():
            continue
        groups[items[uid].get("owner"),label.casefold()].append((uid,label,external,folders))
    names={}
    for rows in groups.values():
        if len(rows)==1:
            uid,label,_,_=rows[0]
            names[uid]=label
            continue
        # Qualify siblings with their actual source codes. Use a shortest
        # distinguishing directory suffix for opaque IDs, local display only.
        codes=[r[2] for r in rows]
        if all(r[3] for r in rows) and (len(set(s.casefold() for s in codes))<len(rows)
                or any(len(s)>18 or re.fullmatch(r"[a-fA-F0-9]{12,}",s) for s in codes)):
            for depth in range(1,max(len(r[3]) for r in rows)+1):
                tails=[" / ".join(r[3][-depth:]) for r in rows]
                if len(set(s.casefold() for s in tails))==len(rows):
                    codes=tails
                    break
        for (uid,label,_,_),code in zip(rows,codes):
            if code and code.isprintable():
                names[uid]=label+" · "+code
    return names


class Book:
    def __init__(self,state,example=False,scope_file=None):
        self.state=state
        self.items=state["items"]
        self.example=example
        self.scope_file=scope_file
        # Internal incidence is a separate projection. Its synthetic contacts aren't system ports.
        self.layout_ids={uid for uid,e in self.items.items()
                         if re.fullmatch(r"layout-[0-9a-f]{64}\.sysml",e.get("file",""))}
        self.definition_members=definition_members(self.items)
        self.labels=defaultdict(set)
        self.types={}
        self.details=defaultdict(list)
        self.external={}
        self.formal_names={}
        self.formal_port_dimensions=defaultdict(set)
        records=defaultdict(set)
        from ..formal_edits import manual
        self.local_design=manual(state)
        self.children=defaultdict(list)
        self.parts=[]
        self.focusable=[]
        self.proofs=defaultdict(list)
        for uid,e in self.items.items():
            if (scope_file and e["file"]!=scope_file) or uid in self.layout_ids or e.get("anonymous") or e.get("projectionOnly"):
                continue
            self.children[e.get("owner")].append(uid)
            if uid in self.definition_members:
                continue
            if e["kind"]=="part":
                self.parts.append(uid)
            if e["kind"] in ("part","port","attribute","connection") or e["metaclass"] in (
                    "StateDefinition","StateUsage","ActionUsage","Package","AssertConstraintUsage"):
                self.focusable.append(uid)
                for key in (self.name(uid),e["name"],e["path"],e["path"].replace("::",".")):
                    self.alias(uid,key)
                if self.example and e["name"]=="camera":
                    self.alias(uid,"传感器")
                    self.alias(uid,"相机")
                if self.example and e["name"]=="dcUnit":
                    self.alias(uid,"电源")
            if e.get("definition") in self.items:
                self.types[uid]=self.items[e["definition"]]["name"]
        for doc,b in state["bindings"].items():
            for l in b["links"]:
                uid=l["id"]
                if uid in self.layout_ids or uid not in self.items or not self.includes(uid):
                    continue
                if l.get("quote") and "index" in l:
                    self.proofs[uid].append(dict(doc=doc,sha=b["sha256"],index=l["index"],locator=l["locator"]))
                if l.get("origin")=="schedule" and l.get("role") in (
                        "PartUsage","ConnectionUsage","InterfaceUsage","FlowUsage"):
                    self.external[uid]=l["externalId"]
                    self.alias(uid,l["externalId"])
                if l.get("origin")=="project" and l.get("label"):
                    self.alias(uid,l["label"])
                    if (self.items[uid]["kind"] in ("part","port") and l.get("externalId")
                            and l.get("status")=="quoted_not_verified"):
                        parts=tuple(b.get("inboxPath",())[:-1]) if self.items[uid]["kind"]=="part" else ()
                        records[uid].add((l["label"].strip(),l["externalId"],parts))
                        field=l.get("field") or []
                        if (self.items[uid]["kind"]=="port" and len(field)==3 and field[0]=="ports"
                                and field[2]=="dimension" and l.get("quote")):
                            self.formal_port_dimensions[uid].add(l.get("dimension"))
                value=l.get("model") or l.get("value")
                if value and value not in self.details[uid]:
                    self.details[uid].append(value)
                if l.get("model"):
                    self.alias(uid,l["model"])
        self.formal_names=display_names(self.items,records)
        for uid,label in self.formal_names.items():
            self.alias(uid,label)
        self.top=[p for p in self.parts if self.items[p].get("owner") not in self.parts]
        self.home=(self.top[0] if len(self.top)==1 else None)
        self.default=(self.home or next((i for i in self.focusable if self.items[i]["metaclass"]=="Package"
                     and self.items[i]["name"] not in ("NRTSViews","NRTSOperating")),None)
                     or next(iter(self.focusable),None))

    def includes(self,uid):
        return not self.scope_file or self.items.get(uid,{}).get("file")==self.scope_file

    def alias(self,uid,key):
        if key:
            self.labels[key.casefold()].add(uid)

    def name(self,uid):
        if not uid:
            return "整机"
        if uid in self.formal_names:
            return self.formal_names[uid]
        name=self.items[uid]["name"]
        return EXAMPLE_NAMES.get(name,name) if self.example else name

    def path(self,uid,levels=3):
        chain=[]
        while uid and len(chain)<levels:
            if self.items[uid]["metaclass"]=="Package" and chain:
                break
            chain.append(self.name(uid))
            uid=self.items[uid].get("owner")
        return " / ".join(reversed(chain))

    def find(self,text,kinds=None):
        """Ground non-overlapping references. Every hit retains all same-name alternatives."""
        q=text.casefold()
        matches=[]
        for word,ids in self.labels.items():
            if word not in q:
                continue
            keep={i for i in ids if not kinds or self.items[i]["kind"] in kinds}
            if not keep:
                continue
            for m in re.finditer(re.escape(word),q):
                if (m.start() and re.match(r"[a-z0-9_]",word[0]) and re.match(r"[a-z0-9_]",q[m.start()-1])
                        or m.end()<len(q) and re.match(r"[a-z0-9_]",word[-1]) and re.match(r"[a-z0-9_]",q[m.end()])):
                    continue
                matches.append((m.start(),m.end(),sorted(keep)))
        result=[]
        pos=0
        for begin,end,ids in sorted(matches,key=lambda x:(x[0],-x[1])):
            if begin>=pos:
                result.append((begin,end,ids))
                pos=end
        return result

    def caption(self,uid,focus=None):
        e=self.items[uid]
        extra=" / ".join(self.details[uid][:2])
        if not extra and uid not in self.formal_names and self.name(uid)!=e["name"]:
            extra=e["name"]
        if not extra and uid in self.types:
            extra=self.types[uid]
        parts=sum(self.items[c]["kind"]=="part" for c in self.children[uid])
        ports=sum(self.items[c]["kind"]=="port" for c in self.children[uid])
        tag="端口" if e["kind"]=="port" else f"{parts} 个子件" if parts else f"{ports} 个端口" if ports else ""
        if uid in self.local_design:
            tag="本地设计"+(" · "+tag if tag else "")
        return node(uid,self.name(uid),extra,e["kind"],tag=tag,focus=uid==focus)

    def principal(self,uid):
        while uid and self.items[uid]["kind"]!="part":
            uid=self.items[uid].get("owner")
        return uid

    def below(self,uid,scope):
        last=None
        while uid and uid!=scope:
            if self.items[uid]["kind"]=="part":
                last=uid
            uid=self.items[uid].get("owner")
        return last if uid==scope else None

    def project(self,facets,scope=None,facet="structure",*,limit=7,offset=0,focus=None):
        ids=[c for c in self.children.get(scope,[]) if self.items[c]["kind"]=="part"] if scope else self.top
        grouped=defaultdict(list)
        tags=facets["domains"]
        if facet!="structure":
            switched={x for x,categories in tags.items() if facet in categories and self.includes(x) and x not in self.layout_ids}
            lines=[e for e in facets["links"] if facet in e["facets"] and self.includes(e["id"]) and self.includes(e["left"]) and self.includes(e["right"]) and not self.layout_ids.intersection((e["id"],e["left"],e["right"]))]
            switched.update(e[k] for e in lines for k in ("left","right"))
            by_focus={focus} if focus else set()
            if focus:
                by_focus.update(i for i in switched if self.principal(i)==focus)
                lines=[e for e in lines if e["left"] in by_focus or e["right"] in by_focus or e["id"]==focus]
                switched={i for i in switched if i in by_focus}
                switched.update(e[k] for e in lines for k in ("left","right"))
            ids=sorted((x for x in switched if x in self.items and self.items[x]["kind"] not in
                         ("connection","port","port_def")), key=lambda i:self.items[i]["path"])
            for e in lines:
                if e["left"] in ids and e["right"] in ids:
                    grouped[e["left"],e["right"],e["role"]].append(e)
        elif not ids and scope:
            ids=[c for c in self.children[scope] if self.items[c]["kind"] in ("port","attribute","part")]
            ids=[scope]+ids
            for x in ids[1:]:
                grouped[scope,x,"owns"].append({})
        else:
            boundary={i for i in self.children[scope] if self.items[i]["kind"]=="port"} if scope else set()
            ids.extend(sorted(boundary,key=lambda i:self.items[i]["path"]))
            available=set(ids)
            for e in facets["links"]:
                if "structure" not in e["facets"] or e["role"]=="contains":
                    continue
                original=self.items[e["id"]]
                a,b=(original[k] if original.get(k) in boundary else self.below(e[k],scope)
                     for k in ("left","right"))
                if a!=b and a in available and b in available:
                    grouped[a,b,e["role"]].append(e)
        ordered=connected(ids,[(a,b) for a,b,_ in grouped],focus) if len(ids)<180 else ids
        visible=ordered[offset:offset+limit]
        nodes=[self.caption(i,focus) for i in visible]
        links=[edge(a,b,kind,count=len(rows)) for (a,b,kind),rows in grouped.items()
               if a in visible and b in visible]
        title=(self.name(focus or scope)+" · " if focus or scope else "")+TITLES.get(facet,facet)
        omitted=len(ids)-len(visible)
        note=f"当前 {len(visible)} / {len(ids)} 个对象"
        if len(links)>limit+3:
            note+=f"　展示 {limit+3} / {len(links)} 组连接"
        if facet=="structure" and any(e["role"] in ("connection","interface") for e in links):
            note+="　按所属模块汇总，未推断方向"
        if facets["omitted"]:
            note+=f"　{len(facets['omitted'])} 项关系未投影"
        return scene(title,nodes,links[:limit+3],note=note,omitted=omitted)

    def steps(self,steps,title,*,limit=8,offset=0,chart=None,profile=None):
        from ..atlas.vocabulary import domain
        dimensions={e["id"]:domain(e["facets"]) for e in (chart or {}).get("links",())
                    if e["role"] in ("connection","interface","flow","membership")}
        part=steps[offset:offset+limit]
        if not part:
            return scene(title)
        nodes=[]
        links=[]
        ordered=[part[0]["left"]]+[row["right"] for row in part]
        assert all(row["left"]==ordered[i] for i,row in enumerate(part))
        for i,uid in enumerate(ordered):
            owner=self.principal(uid)
            nodes.append(node(uid,self.name(owner),self.name(uid),"port",
                              tag="起点" if not offset and not i else
                              "终点" if offset+i==len(steps) else "端口"))
        for idx,row in enumerate(part,offset+1):
            role=row.get("role","connection")
            status=row.get("status","")
            label=str(idx)+" · "+(VERDICT.get(status) or ROLES.get(role,role))
            link=edge(row["left"],row["right"],role,label,tone=status)
            layer=dimensions.get(row["id"],"unclassified")
            link.update(id=row["id"],step=idx,
                        domain=profile if layer=="unclassified" and profile else layer)
            if role=="interface" and row.get("directionSources"):
                link.update(transfer=row["transfer"],directionSources=row["directionSources"],
                            transferSources=row["transferSources"])
            links.append(link)
            if status in ("undecided","violated"):
                for item in nodes[idx-offset-1:idx-offset+1]:
                    if item["tone"]!="violated":
                        item["tone"]=status
        note=f"第 {offset+1}–{offset+len(part)} 段，共 {len(steps)} 段"
        if any(l.get("transfer") for l in links):
            note+=" · 箭头仅表示传输声明"
        result=scene(title,nodes,links,kind="route",note=note,omitted=len(steps)-len(part))
        result["legend"]=list(dict.fromkeys(e["domain"] for e in links))
        return result
