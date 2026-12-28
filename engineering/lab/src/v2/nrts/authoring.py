"""Typed native draft edits, replayed under the host's file allowlist at confirmation."""
from collections import defaultdict
import re

from . import native
from .kernel import Problem, digest, packed, refs, require, UNITS
from .notation import locate, standalone, quote, qualified, NUMBER
from .refresh import impact, page
from .store import changed, review_digest, lineage
from .wiring import _prove_singletons,peer_roles


ACTOR = "workbench-author"
MAX_EDITS = 64
UNDO = "Undo typed edit "
ADD = "Typed edit "
SCHEMA = {
    "package": ("file name", ""), "part": ("parent name", "definition"),
    "part_def": ("parent name", ""), "item_def": ("parent name", ""), "port_def": ("parent name", "payload"),
    "interface_def": ("parent name definition", ""),
    "port": ("parent name definition", "conjugated"),
    "quantity": ("parent name value unit", ""), "set": ("target value unit", ""),
    "connect": ("left right name", "definition"),
    "constraint": ("parent name left opSymbol right", ""),
    "bound": ("parent name left opSymbol value unit", ""),
    "move": ("target parent", ""), "rename": ("target name", ""), "delete": ("target", ""),
}
KEYWORD = {"Package":"package", "PartUsage":"part", "PortUsage":"port", "AttributeUsage":"attribute",
           "ConnectionUsage":"connection", "InterfaceUsage":"interface"}
EDITABLE = set(KEYWORD) - {"Package"}


def _schema(raw):
    require(isinstance(raw, dict) and isinstance(raw.get("op"), str) and raw["op"] in SCHEMA,
            "author.operation", "expected typed operation")
    required, optional = (set(s.split()) for s in SCHEMA[raw["op"]])
    require(required <= raw.keys() and not raw.keys() - required - optional - {"op","as"}
            and all(type(v) is bool if k == "conjugated" else isinstance(v, str) and 0 < len(v) <= 120
                    for k,v in raw.items() if k != "unit")
            and isinstance(raw.get("unit", ""), str), "author.fields", raw["op"])
    if "as" in raw:
        require(raw["op"] != "delete" and re.fullmatch(r"[A-Za-z][a-zA-Z0-9_]{0,30}", raw["as"]),
                "author.alias", raw["as"])
    if "name" in raw:
        quote(raw["name"])
    if "value" in raw:
        require(re.fullmatch(NUMBER,raw["value"]) and raw["unit"] in {*UNITS, ""}, "author.value", "number and unit")
    if "opSymbol" in raw:
        require(raw["opSymbol"] in ("<=", ">=", "==", "<", ">"), "author.operator", raw["opSymbol"])


def _tree(items, uid):
    children = defaultdict(list)
    for key, e in items.items():
        children[e.get("owner")].append(key)
    found = set()
    queue = [uid]
    while queue:
        key = queue.pop()
        if key not in found:
            found.add(key)
            queue.extend(children[key])
    return found


def _guard(items, group):
    blocked = [e["path"] for key,e in items.items() if key not in group and group & refs(e)]
    require(not blocked, "author.in_use", blocked[:12])
    require(all(items[k]["metaclass"] in EDITABLE and not items[k].get("projectionOnly") for k in group),
            "author.protected", "contains behavior, a rule, inherited member or protected declaration")


def _check_relocation(before, after, group, root, new_root):
    start, end = before[root]["path"], after[new_root]["path"]
    lookup = {(e["path"], e["metaclass"]): uid for uid,e in after.items()}
    mapping = {}
    for uid in group:
        element = before[uid]
        mapped = lookup.get((end+element["path"][len(start):], element["metaclass"]))
        require(mapped is not None, "author.relocation", element["path"])
        mapping[uid] = mapped
    require(set(mapping.values()) == after.keys() - (before.keys() - group), "author.relocation", start)
    for uid, dst in mapping.items():
        left, right = before[uid], after[dst]
        require(left["file"] == right["file"] and left.get("direction") == right.get("direction")
                and left.get("value") == right.get("value")
                and {mapping.get(r,r) for r in left["references"]} == set(right["references"])
                and all(mapping.get(left.get(k),left.get(k)) == right.get(k)
                        for k in ("left","right","definition")), "author.relocation", right["path"])


def _terminal(items, uid):
    p = items[uid]
    parent = items.get(p.get("owner"))
    t = items.get(p.get("definition"))
    require(p["metaclass"] == "PortUsage" and not p.get("projectionOnly") and parent and
            parent["metaclass"] == "PartUsage" and t and t["metaclass"] in
            ("PortDefinition", "ConjugatedPortDefinition"), "wire.port", p["path"])
    typ = t["owner"] if t["metaclass"] == "ConjugatedPortDefinition" else t["id"]
    return parent, typ


def _connect(items, left, right, definition):
    a, b = items[left], items[right]
    x, tx = _terminal(items, left)
    y, ty = _terminal(items, right)
    require(x["id"] != y["id"] and x["file"] == y["file"], "wire.scope", "different direct owners in one file")
    require(tx == ty, "wire.incompatible", [a["path"],b["path"]])
    dirs = [(p.get("direction") or "").lower() for p in (a,b)]
    require(dirs[0] != dirs[1] or dirs[0] not in ("in","out"), "wire.direction", dirs)
    if x["owner"] == y["owner"]:
        peer_roles(items,left,right,tx)
        owner = x["owner"]
    elif x["id"] == y["owner"]:
        owner = x["id"]
    elif y["id"] == x["owner"]:
        owner = y["id"]
    else:
        require(False, "wire.scope", "expose a boundary port first")
    require(owner in items and items[owner]["metaclass"] in ("Package","PartUsage"), "wire.scope", "owner")
    if definition:
        require(items[definition]["metaclass"] == "InterfaceDefinition", "wire.type", definition)
        ends = [e for e in items.values() if e["owner"] == definition and e["metaclass"] == "PortUsage"]
        # Order is not persisted in the index. Resolve both distinct, declared end types explicitly.
        require(len(ends) == 2 and len({e.get("definition") for e in ends}) == 2
                and {a["definition"],b["definition"]} == {e.get("definition") for e in ends},
                "wire.incompatible", "complementary interface ends required")
    require(not any(e["metaclass"] in ("InterfaceUsage","ConnectionUsage") and
                    {e.get("left"),e.get("right")} == {left,right} for e in items.values()),
            "wire.duplicate", [a["path"],b["path"]])
    chain = [[p["id"]] if obj["id"] == owner else [obj["id"],p["id"]] for obj,p in [(x,a),(y,b)]]
    paths = [".".join(quote(items[k]["name"]) for k in c) for c in chain]
    return owner, paths, chain


def _descendant(items, key, parent):
    item = items[key]
    require(item["metaclass"] == "AttributeUsage" and parent in lineage(items, key), "author.scope", item["path"])
    steps = []
    while key != parent:
        steps.append(quote(items[key]["name"]))
        key = items[key]["owner"]
    return ".".join(reversed(steps))


class Composer:
    def __init__(self, state, allowed):
        self.original = state
        self.files = dict(state.get("native", {}))
        self.items = state["items"]
        self.allowed = set(allowed) - set(state.get("locked", []))
        self.cited = {link["id"] for b in state["bindings"].values() for link in b["links"]}
        self.assemblies = {p["file"]:set(p.get("manual",[])) for p in state.get("assemblies",{}).values()}
        self.extra = {link["id"] for b in state["bindings"].values() for link in b["links"]
                      if link.get("origin")!="schedule"}
        from . import formal_edits
        self.formal = formal_edits.FILE if formal_edits.active(state) else None
        self.added = formal_edits.manual(state)
        self.outside = {l["id"] for b in state["bindings"].values() for l in b["links"] if l.get("origin")!="project"}
        self.aliases, self.effects, self.touched = {}, [], set()

    def _file(self, file):
        require(file in self.allowed, "author.file", file)
        restricted=self.extra if file in self.assemblies else self.outside if file==self.formal else self.cited
        require(not any(e["file"] == file and i in restricted for i,e in self.items.items()),
                "author.generated", file)
        self.touched.add(file)

    def step(self, raw):
        _schema(raw)
        before = self.items
        op = raw["op"]
        def key(field):
            uid = raw[field]
            if uid.startswith("@"):
                uid = self.aliases.get(uid[1:])
            require(uid in before, "author.target", raw[field])
            return uid
        uid = key("target") if "target" in raw else None
        parent = key("parent") if "parent" in raw else None
        typ = key("definition") if "definition" in raw else None
        label = raw.get("name")
        qname = quote(label) if label else None
        statement = meta = chain = ends = None
        group, permitted = set(), set()

        if op == "package":
            file = raw["file"]
            self._file(file)
            require(self.files, "author.initial", "create a native draft first")
            require(file not in self.files, "author.exists", file)
            meta = "Package"
            self.files[file] = f"package {qname} {{\n}}\n"
        elif uid:
            item = before[uid]
            file = item["file"]
            self._file(file)
            if file==self.formal:
                require(uid in self.added or uid not in self.original["items"],"project.protected",item["path"])
            if file in self.assemblies:
                require(uid in self.assemblies[file] or uid not in self.original["items"],
                        "schedule.generated",item["path"])
            meta = item["metaclass"]
            require(meta in EDITABLE and not item.get("projectionOnly"), "author.protected", item["path"])
            d = locate(self.files, item, KEYWORD[meta])
            if op == "set":
                require(meta == "AttributeUsage", "author.attribute", item["path"])
                start, stop, unit = d.literal()
                require(raw["unit"] == unit, "author.unit", unit)
                text = d.text[:start]+raw["value"]+d.text[stop:]
                label, parent = item["name"], item["owner"]
                permitted.add(uid)
            else:
                group = _tree(before, uid)
                _guard(before, group)
                if op == "delete":
                    standalone(d)
                    text = d.replace("")
                elif op == "rename":
                    parent = item["owner"]
                    text = d.text[:d.token] + qname + d.text[d.after:]
                else:
                    dest = before[parent]
                    require(parent not in group and parent != item["owner"] and dest["file"] == file
                            and dest["metaclass"] in ("Package","PartUsage") and meta == "PartUsage",
                            "author.scope", "move a part under a different container in this file")
                    label = item["name"]
                    target = locate(self.files,dest,KEYWORD[dest["metaclass"]])
                    updated = target.insert(standalone(d))
                    offset = len(updated)-len(d.text) if target.end <= d.start else 0
                    text = updated[:d.start+offset]+updated[d.end+offset:]
            require(text != d.text, "author.unchanged", item["path"])
            self.files[file] = text
        else:
            if op == "connect":
                ends = (key("left"), key("right"))
                parent, paths, chain = _connect(before,*ends,typ)
                meta = "InterfaceUsage" if typ else "ConnectionUsage"
                word = "interface" if typ else "connection"
                definition = " : "+qualified(before[typ]["path"]) if typ else ""
                statement = f"{word} {qname}{definition} connect {paths[0]} to {paths[1]};"
            container = before[parent]
            file = container["file"]
            self._file(file)
            require(container["metaclass"] in ("Package","PartUsage")
                    or (container["metaclass"]=="PortUsage" and op=="quantity"),
                    "author.scope", container["path"])
            if op in ("part_def","port_def","interface_def","item_def"):
                require(container["metaclass"]=="Package", "author.scope", container["path"])
            if op == "part":
                require(not typ or before[typ]["metaclass"]=="PartDefinition", "author.type", typ)
                definition = " : "+qualified(before[typ]["path"]) if typ else ""
                meta, statement = "PartUsage", f"part {qname}[1]{definition};"
            elif op == "part_def":
                meta, statement = "PartDefinition", f"part def {qname};"
            elif op == "item_def":
                meta, statement = "ItemDefinition", f"item def {qname};"
            elif op == "port_def":
                meta, statement = "PortDefinition", f"port def {qname};"
                if "payload" in raw:
                    payload = before[key("payload")]
                    require(payload["metaclass"]=="ItemDefinition", "author.type", payload["path"])
                    statement = f"port def {qname} {{ out item content : {qualified(payload['path'])}; }}"
            elif op == "interface_def":
                require(before[typ]["metaclass"]=="PortDefinition", "author.type", typ)
                t = qualified(before[typ]["path"])
                meta = "InterfaceDefinition"
                statement = f"interface def {qname} {{ end port tx : {t}; end port rx : ~{t}; }}"
            elif op == "port":
                require(before[typ]["metaclass"]=="PortDefinition" and container["metaclass"]=="PartUsage",
                        "author.type", typ)
                t = ("~" if raw.get("conjugated") else "") + qualified(before[typ]["path"])
                meta, statement = "PortUsage", f"port {qname}[1] : {t};"
            elif op == "quantity":
                unit = raw["unit"]
                t = "ISQ::"+UNITS[unit] if unit else "ScalarValues::Real"
                v = raw["value"] + (" [SI::"+unit+"]" if unit else "")
                meta, statement = "AttributeUsage", f"attribute {qname} : {t} = {v};"
            elif op in ("constraint","bound"):
                lhs=key("left")
                x = _descendant(before,lhs,parent)
                if op=="bound":
                    # Exact, explicitly stated physical quantity. The toolkit performs
                    # conversion and calculation; never compare two naked magnitudes.
                    _,_,unit=locate(self.files,before[lhs],"attribute").literal()
                    bound_unit=raw["unit"]
                    require(unit in UNITS and bound_unit in UNITS and UNITS[unit]==UNITS[bound_unit]
                            or unit==bound_unit=="","author.unit",unit)
                    y=raw["value"]+(" [SI::"+bound_unit+"]" if bound_unit else "")
                else:
                    y = _descendant(before,key("right"),parent)
                    require(x != y, "author.constraint", "two different features")
                meta = "AssertConstraintUsage"
                statement = f"assert constraint {qname} {{ {x} {raw['opSymbol']} {y} }}"
            require(statement, "author.operation", op)
            self.files[file] = locate(self.files,container,KEYWORD[container["metaclass"]]).insert(statement)

        if op not in ("set","delete"):
            require(not any(e["owner"] == parent and e["name"] == label for e in before.values()),
                    "author.exists", label)
        def probe(folder, files, rows, items, origins):
            if not chain:
                return
            ports = [before[k] for k in ends]
            _prove_singletons(rows, origins, [(parent, e["owner"],e["id"]) for e in ports])
            if typ:
                # The graph projection in this callback is still in native declaration order.
                decl = [e.get("definition") for e in items.values()
                        if e["owner"] == typ and e["metaclass"] == "PortUsage"]
                require(decl == [p.get("definition") for p in ports], "wire.direction", "interface end order")

        after, checks = native.compile_model(self.files, inspect_graph=probe)
        for old in before.keys()-group:
            if old in permitted:
                strip = lambda v: {k:t for k,t in v.items() if k!="value"}
                require(old in after and strip(before[old]) == strip(after[old]), "author.delta", before[old]["path"])
            else:
                require(before[old] == after.get(old), "author.delta", before[old]["path"])
        if op == "delete":
            require(before.keys()-group == after.keys(), "author.delta", op)
            result = None
        else:
            found = [u for u,e in after.items() if e["file"] == file and e["owner"] == parent
                     and e["name"] == label and e["metaclass"] == meta]
            require(len(found) == 1, "author.delta", label)
            result = found[0]
            if group:
                _check_relocation(before, after, group, uid, result)
            elif op == "set":
                require(uid == result and after.keys() == before.keys(), "author.delta", label)
            else:
                require(after.keys()-before.keys() == _tree(after,result), "author.delta", label)
            created = after[result]
            if op in ("port","part","connect") and typ:
                dest = after.get(created.get("definition"),{})
                actual = dest.get("owner") if raw.get("conjugated") else dest.get("id")
                require(actual == typ, "author.type", label)
            if chain:
                require(created.get("endPaths")==chain and
                        [created.get("left"),created.get("right")]==list(ends), "wire.delta", label)
            if op in ("constraint","bound"):
                expected={key("left")} | ({key("right")} if op=="constraint" else set())
                require(expected <= set(created["references"]), "author.binding", label)
        if "as" in raw:
            require(raw["as"] not in self.aliases, "author.alias", raw["as"])
            self.aliases[raw["as"]] = result
        self.effects.append(dict(op=op, file=file, old=uid, new=result, before=before[uid]["path"] if uid else None,
                                 after=after[result]["path"] if result else None,
                                 removed=len(before.keys()-after.keys()), added=len(after.keys()-before.keys()),
                                 violated=checks["verification"]["violated"]))
        self.items = after

    def build(self, commands):
        require(isinstance(commands, list) and 1 <= len(commands) <= MAX_EDITS, "author.batch", f"1..{MAX_EDITS}")
        for raw in commands:
            self.step(raw)
        return self.files, self.items, self.effects


def _inverse(w, current, base, allowed):
    with w.db() as db:
        entry = db.execute("SELECT actor,reason FROM history WHERE rev=?", (base,)).fetchone()
    require(base > 0 and entry and entry[0] == ACTOR and entry[1].startswith(ADD), "author.undo", base)
    _, previous = w.read(base-1)
    for field in ("bindings","sources","issues","locked","pin_names","pinned","retired","modelSeed"):
        require(previous.get(field) == current.get(field), "author.undo", field)
    files = previous.get("native",{})
    names = changed(current["native"], files)
    require(files and names and set(names) <= set(allowed), "author.undo", "no earlier native files or access")
    return files, previous["items"], [dict(op="undo",file=f) for f in names]


def _literal_changes(w,base,before,files,items,effects,undo):
    """Use history only to bound the search. Read both numbers from the actual compiled revisions."""
    import json
    if undo:
        with w.db() as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='typed_history'").fetchone():
                return []
            row=db.execute("SELECT operations FROM typed_history WHERE rev=?",(base,)).fetchone()
        if not row:
            return []
        effects=json.loads(row[0])["effects"]
    deltas=[]
    for i,e in enumerate(effects):
        uid=e.get("old")
        if e["op"]!="set" or not uid or uid!=e.get("new") or uid not in items or uid not in before["items"]:
            continue
        prior,next_item=before["items"][uid],items[uid]
        if (prior["metaclass"]!="AttributeUsage" or prior["file"]!=e["file"] or
                any(prior[k]!=next_item[k] for k in ("file","path","metaclass","owner"))):
            continue
        try:
            a=locate(before["native"],prior,"attribute")
            b=locate(files,next_item,"attribute")
            start,end,unit=a.literal()
            left,right,other=b.literal()
        except Problem:
            continue
        if unit==other and a.text[start:end]!=b.text[left:right]:
            deltas.append(dict(index=i,target=uid,unit=unit,before=a.text[start:end],after=b.text[left:right]))
    return deltas


def _connection_changes(before,after):
    """Project only compiler-resolved ports. A connection is not a directed flow."""
    result=[]
    for side,index in (("remove",before),("add",after)):
        for key in changed(before,after):
            edge=index.get(key,{})
            if edge.get("metaclass") not in ("ConnectionUsage","InterfaceUsage") or edge.get("projectionOnly"):
                continue
            terminals=[]
            for which in ("left","right"):
                port=index.get(edge.get(which),{})
                owner=index.get(port.get("owner"),{})
                if (port.get("metaclass")!="PortUsage" or port.get("projectionOnly") or
                        owner.get("metaclass")!="PartUsage" or owner.get("projectionOnly")):
                    break
                terminals.append(dict(id=port["id"],name=port["name"],owner=owner["id"],
                                      parent=owner["path"],path=port["path"]))
            if len(terminals)==2:
                result.append(dict(id=key,file=edge["file"],name=edge["name"],kind=edge["metaclass"],
                                   side=side,ends=terminals))
    return result


def run(w, allowed, job, preview):
    require(w.actor == ACTOR and (preview or not w.read_only) and w.roots is None and not w.frozen and allowed,
            "author.disabled", "host grant required")
    base, state = w.read()
    require(type(job["base"]) is int and job["base"] == base, "edit.conflict", base)
    require(preview or isinstance(job.get("review"),str) and len(job["review"]) == 64,
            "author.review", "review is required")
    undo = job["kind"] == "undo_edit"
    if undo:
        files, items, effects = _inverse(w,state,base,allowed)
    else:
        files, items, effects = Composer(state,allowed).build(job["commands"])
    previous = state.get("native",{})
    names = changed(previous, files)
    require(names and set(names) <= set(allowed), "author.unchanged", base)
    edits = [dict(file=f, text=files.get(f), sha256=digest(previous[f].encode()) if f in previous else None)
             for f in names]
    basis=job.get("relationBasis")
    signature = digest(packed([base, edits, effects]+([basis] if basis else [])).encode())
    require(preview or job.get("sha") == signature, "author.changed", base)
    def verify(folder, compiled, rows, index, origins):
        require(files == compiled and items == index, "author.changed", base)

    from .assembly import extend
    supplemental=extend(w,state,files,names,job.get("commands",[]),undo)
    from . import formal_edits
    extension=formal_edits.extend(w,state,files,items,names,job.get("commands",[]),undo)
    reason = (UNDO if undo else ADD) + str(base) + " / " + ", ".join(e["op"] for e in effects)
    result = native.patch(w,base,edits,reason,preview=preview,inspect_graph=verify,assembly=supplemental,formal_edit=extension,
                          expected_review=None if preview else job["review"],
                          operations=dict(undo=undo,commands=job.get("commands",[]),effects=effects,
                                          **({"candidateEvidence":basis} if basis else {})))
    checks = result["checks"]
    blocked = []
    if checks["verification"]["violated"]:
        blocked.append("constraint.violated")
    if checks["routeChanges"]:
        blocked.append("native.intent_mismatch")
    if checks["evidenceImpact"]["requiresReview"]:
        blocked.append("author.evidence")
    if result["truncated"]:
        blocked.append("author.large_diff")
    seeds = {e["old"] for e in effects if e.get("old") in state["items"]}
    if undo:
        seeds.update(changed(items,state["items"]))
    affected = page(state,impact(state,seeds))
    proof=[]
    if preview and checks["verification"]["rules"] and any(
            c.get("op") in ("bound","constraint","quantity","set") for c in job.get("commands",[])):
        from .rule_trace import inputs
        proof=inputs(dict(items=items,native=files),base,checks["verification"],names)
    return dict(revision=result["revision"], saved=result["saved"], sha=signature,ruleInputs=proof,
                parameterChanges=_literal_changes(w,base,state,files,items,effects,undo) if preview else [],
                connectionChanges=_connection_changes(state["items"],items) if preview else [],
                review=review_digest(checks, result["issues"]), effects=effects, eligible=not blocked,
                blocked=blocked, checks=checks["verification"], impact=affected,
                evidence=checks["evidenceImpact"], routeChanges=checks["routeChanges"],
                files=names, diff=result["diff"], issues=result["issues"])
