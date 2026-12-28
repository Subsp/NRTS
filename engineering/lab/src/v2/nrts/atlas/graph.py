"""One version of the compiled model. Presentations refer back to real item keys and port pairs."""
from collections import defaultdict
from functools import cached_property

from .. import board_view, native, notation, routes, views
from ..kernel import Problem, digest, require
from .vocabulary import BASE, NOTES, domain, label


class Graph:
    def __init__(self, d, instrument=False):
        self.d = d
        self.rev = d.rev
        self.s = d.state
        self.files = self.s["native"]
        self.hashes = {k:digest(t.encode()) for k,t in self.files.items()}
        self.items = self.s["items"]
        self.instrument = instrument
        checks = {}
        if d.chart is None:
            d.chart = views.view(d.w, d.rev, checks=checks)
        if "verification" in checks:
            self.verification = checks["verification"]["rules"]
        require(self.rev == d.chart["revision"], "edit.conflict", self.rev)
        self.lookups = defaultdict(list)
        self.nodes, self.ports, self.edges = {}, {}, {}
        self.sources, self.paths = {}, {}
        self.types = d.chart["domains"]
        self.omitted = d.chart["omitted"]
        self.by_ports = defaultdict(list)
        self.children = defaultdict(list)
        # Only project real, in-scope host parts. Imported layout contacts and
        # registers for a different configuration do not become system ports.
        from ..dialog.scenes import Book,natural
        self.book = getattr(d,"book",None) or Book(self.s)
        parts=set(self.book.parts)
        self.aliases={}
        self.by_owner=defaultdict(list)
        self.outside=0
        for uid, e in sorted(self.items.items(), key=lambda row:row[1]["path"]):
            if not self.book.includes(uid) or uid in self.book.layout_ids or e.get("projectionOnly"):
                continue
            self.lookups[e["path"]].append(uid)
            if uid not in parts:
                continue
            p = e.get("owner")
            parent = p if p in parts else None
            note = NOTES.get(e["name"],"") if instrument and e["file"]=="instrument.sysml" else ""
            self.nodes[uid] = dict(id=uid, title=self.title(uid), parent=parent, note=note)
            self.children[parent].append(uid)
        self.root = next(iter(self.children[None])) if len(self.children[None]) == 1 else None
        if not self.instrument:
            from .explore import qualify
            self.aliases=qualify(self)
            for uid,n in self.nodes.items():
                n["title"]=self.title(uid)
                n["note"]=" · ".join(self.book.details[uid][:2]) or self.book.types.get(uid,"")
        for uid, e in self.items.items():
            if (e["kind"] == "port" and e.get("owner") in self.nodes and not e.get("anonymous")
                    and not e.get("projectionOnly") and self.book.includes(uid) and uid not in self.book.layout_ids):
                self.by_owner[e["owner"]].append(uid)
                self.ports[uid] = dict(id=uid, owner=e["owner"], title=self.title(uid),
                                       domain=domain(self.types.get(uid, [])))
        # The panel, its contact list and the agent must page through the
        # same ordered ids, independently of storage enumeration order.
        for keys in self.by_owner.values():
            keys.sort(key=lambda k:(natural(self.ports[k]["title"]),self.items[k]["path"],k))
        for e in d.chart["links"]:
            uid = e["id"]
            item = self.items[uid]
            if item["kind"] != "connection" or e["role"] not in ("connection","interface","flow","membership"):
                continue
            a,b = item["left"], item["right"]
            if (a not in self.ports or b not in self.ports or not self.book.includes(uid)
                    or uid in self.book.layout_ids or item.get("projectionOnly")):
                if (self.book.includes(uid) and uid not in self.book.layout_ids and
                        (a in self.ports or b in self.ports)):
                    self.outside+=1
                continue
            require(uid not in self.edges, "view.duplicate", uid)
            x, y = self.ports[a]["owner"], self.ports[b]["owner"]
            directional = e["role"] == "flow"
            role = "internal" if e["role"]=="connection" and x==y else e["role"]
            self.edges[uid] = dict(id=uid, title=self.title(uid), owner=item["owner"], role=role, left=a,
                right=b, a=x, b=y, domain=domain(e["facets"]), facets=e["facets"],
                direction=[a,b] if directional else None, witnesses=[uid], directionSources=[uid] if directional else [])
            self.by_ports[frozenset((a,b))].append(uid)
        self.bonds = {k:e for k,e in self.edges.items() if e["role"] != "flow"}

    def title(self, uid):
        if not self.instrument:
            return self.aliases.get(uid) or self.book.name(uid)
        return label(self.items[uid], self.instrument)

    def part_port(self, uid):
        p = self.ports[uid]
        return self.title(p["owner"]) + " · " + p["title"]

    def find(self, path):
        keys = self.lookups.get(path, ())
        return keys[0] if len(keys) == 1 else None

    def example(self, path):
        if self.instrument:
            return self.find((BASE if not path.startswith("InstrumentBench::") else "") + path)
        return None

    def paired_flows(self, edge):
        return [self.edges[k] for k in self.by_ports[frozenset((edge["left"],edge["right"]))]
                if self.edges[k]["role"]=="flow"]

    def combined(self, edge):
        """Summarise an interface and its transfer without inventing a direction for wiring."""
        if edge["role"] != "interface":
            return edge
        transfers = self.paired_flows(edge)
        if not transfers:
            return edge
        flow_keys = [x["id"] for x in transfers]
        ds = {tuple(x["direction"]) for x in transfers}
        return dict(edge, witnesses=[edge["id"],*flow_keys], directionSources=flow_keys,
                    direction=list(next(iter(ds))) if len(ds)==1 else None)

    def walk(self, a, b):
        if not a or not b:
            return dict(status="unknown", paths=[], stops=[], omitted=0, truncated=False, stale=0)
        board_view._head(self.d.w, self.rev)
        if (a,b) not in self.paths:
            result = routes.search(self.d.w, self.rev, a, b, max_hops=64)
            self.paths[a,b] = result
        # A file can be replaced without a workspace revision. Only the structural
        # search is cached; referenced material must still match at display time.
        result=self.paths[a,b]
        if self.d.lib and self.s["bindings"]:
            return routes.check_sources(self.d.w,self.d.lib,self.d.key,result)
        return result

    def check_visible(self, links):
        if self.d.lib and links:
            ids={uid for edge in links for uid in edge["witnesses"]}
            routes.check_documents(self.d.w,self.d.lib,self.d.key,self.rev,ids)

    def path(self, a, b):
        r = self.walk(a,b)
        if len(r["paths"]) != 1 or r["truncated"] or r["omitted"] or r["stale"]:
            return []
        steps = r["paths"][0]
        if any(x["id"] not in self.bonds for x in steps):
            return []
        return steps

    def children_of(self, uid):
        return self.children.get(uid, [])

    def compact(self, outer, ends):
        """Collapse only a proven, contiguous path within an ownership boundary."""
        start,end = ends
        steps = self.path(start,end)
        if not steps or any(outer not in step[k]["scopes"] for step in steps for k in ("start","end")):
            return None
        return dict(owner=outer, left=start, right=end, witnesses=[s["id"] for s in steps],
                    external=[s["id"] for s in steps if s["role"]!="internal"],
                    internal=[s["id"] for s in steps if s["role"]=="internal"])

    def origin(self, key):
        e = self.items[key]
        return dict(id=key, path=e["path"], file=e["file"], sha=self.hashes[e["file"]],
                    revision=self.rev, metaclass=e["metaclass"])

    def source(self, key):
        """Obtain literal declarations on demand, with toolkit-resolved name locations."""
        if key in self.sources:
            return self.sources[key]
        e = self.items[key]
        src = self.origin(key)
        keyword = dict(InterfaceUsage="interface", FlowUsage="flow", ConnectionUsage="connection",
                       AttributeUsage="attribute", AssertConstraintUsage="assert constraint",
                       PartUsage="part", PortUsage="port").get(e["metaclass"])
        if not keyword or e.get("projectionOnly") or e.get("anonymous"):
            return dict(src, available=False)
        try:
            loc = notation.locate(self.files, e, keyword)
        except Problem:
            return dict(src, available=False)
        end = loc.brace+1 if loc.brace and e["kind"] in ("part","port") else loc.end
        self.sources[key] = dict(src, available=True, line=loc.text.count("\n",0,loc.start)+1,
            text=loc.text[loc.start:end][:2048], truncated=end-loc.start>2048)
        return self.sources[key]

    @cached_property
    def verification(self):
        return native.check_state(self.s)["verification"]["rules"]
