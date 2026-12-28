"""Derive checks from explicit native feature specializations. No inference from part names."""
from collections import Counter, defaultdict
from pathlib import Path
import re

from . import native, ratings
from .board_view import _head
from .kernel import closure, digest, packed, require
from .refresh import pending
from .routes import search

PROFILE = Path(__file__).with_name("operating_profile.sysml")
CHANNELS = (
    ("mechanical", "shaftDiameter", "==", "requiredBore"),
    ("optical", "beamDiameter", "==", "specifiedBeamDiameter"),
    ("electrical", "voltageDelivered", "<=", "voltageLimit"),
    ("fluid", "pressureDelivered", "<=", "pressureLimit"),
    ("software", "dataBits", "<=", "acceptedBits"),
    ("thermal", "temperature", ">=", "minimumTemperature"),
)
PHASES = ("steady", "startup", "stall")
BOOK = "NRTSOperating"
FILE = "nrts-path-study.sysml"
STUDY = "NRTSPathStudy"


def profile_types(state):
    """Discover exact bundled definitions, never accept a same-named lookalike."""
    if not state.get("native"):
        return None,{}
    source = PROFILE.read_text("utf-8")
    approved = [n for n, text in state["native"].items() if text.replace("\r\n", "\n") == source]
    if not approved:
        return None,{}
    require(len(approved) == 1, "study.profile", "duplicate")
    return approved[0],{u:e["name"] for u,e in state["items"].items()
                        if e["file"]==approved[0] and e["path"]==BOOK+"::"+e["name"]}


def _roles(state):
    """Follow actual Subsetting relations to the bundled definitions. A reference alone is insufficient."""
    profile,types=profile_types(state)
    if not profile:
        return {},{}
    roles = defaultdict(lambda: defaultdict(list))

    def probe(folder, files, rows, index, origins):
        ids = {v: uid for uid, v in origins.items()}
        for row in rows:
            # Only direct, explicit interface specialization of the trusted path definition counts.
            if row["@type"] == "Subclassification" and not row.get("isImplied"):
                src = ids.get(row["subclassifier"]["@id"])
                dst = ids.get(row["superclassifier"]["@id"])
                if (src in index and index[src]["metaclass"] == "InterfaceDefinition"
                        and types.get(dst) == "SeriesPath" and index[dst]["file"] == profile):
                    types[src] = "SeriesPath"
            if row["@type"] != "Subsetting" or row.get("isImplied"):
                continue
            src = ids.get(row["subsettingFeature"]["@id"])
            dst = ids.get(row["subsettedFeature"]["@id"])
            if src not in index or dst not in types or index[src]["kind"] != "attribute":
                continue
            item = index[src]
            if not item.get("projectionOnly") and item.get("owner"):
                roles[item["owner"]][types[dst]].append(src)

    native.check_state(state, inspect_graph=probe)
    return roles, types


def _expr(items, uid):
    parts, cursor = [], uid
    while cursor:
        item = items[cursor]
        name = item["name"]
        require(not item.get("anonymous") and not item.get("projectionOnly")
                and re.fullmatch(r"[\w .+()/#@%Ωµ=,·|\-]+", name), "study.name", uid)
        parts.append((item["metaclass"] == "Package", name))
        cursor = item.get("owner")
    parts.reverse()
    require("::".join(p[1] for p in parts) == items[uid]["path"], "study.name", uid)
    return "".join(("" if not i else "::" if parts[i-1][0] else ".") + "'" + n + "'"
                   for i, (_, n) in enumerate(parts))


class _Study:
    def __init__(self, state):
        self.state = state
        self.items = state["items"]
        self.lines = ["package " + STUDY + " {"]
        self.rules = {}
        self.values = {}
        self.required = set()

    def value(self, element):
        item = self.items[element]
        self.required.add(element)
        self.values.setdefault(item["path"], None)
        return _expr(self.items, element)

    def assume(self, entry, *, profile=True):
        # Names and types are selected by the fixed operating profile. A temporary
        # expression is never an item, a document citation or an editable parameter.
        role=entry["role"]
        name="assume_"+role
        dtype,literal=ratings.declaration(role,entry["value"],entry["unit"])
        subtype=f" :> {BOOK}::{role}" if profile else ""
        self.lines.append(f"    attribute {name} : {dtype}{subtype} = {literal};")
        return name

    def rule(self, expression, bindings, assumed=()):
        name = f"criterion{len(self.rules)+1}"
        self.lines.append(f"    assert constraint {name} {{ {expression} }}")
        row = dict(rule=name, expression=expression, inputs=list(bindings))
        if assumed:
            row["assumptions"] = list(assumed)
        self.rules[name] = row
        return row

    def run(self):
        if not self.rules and not self.values:
            return
        files = dict(self.state["native"])
        require(FILE.casefold() not in {n.casefold() for n in files}
                and not any(e["path"] == STUDY for e in self.items.values()), "study.collision", FILE)
        files[FILE] = "\n".join([*self.lines, "}", ""])
        names = list(self.values)

        def graph(folder, files, rows, index, origins):
            # Re-resolve all generated expressions. Even a well-typed rule must refer to the intended operands.
            checks = {e["name"]: e for e in index.values() if e["file"] == FILE}
            for name, row in self.rules.items():
                referenced = closure(index, [checks[name]["id"]])
                required=set(row["inputs"])
                for role in row.get("assumptions",[]):
                    scratch=checks.get("assume_"+role)
                    require(scratch and scratch["kind"]=="attribute" and scratch["file"]==FILE,
                            "study.assumption_binding",role)
                    required.add(scratch["id"])
                require(required <= referenced, "study.binding", name)
            for i in range(0, len(names), 20):
                wanted = names[i:i+20]
                args = ["::".join("'" + p + "'" for p in path.split("::")) for path in wanted]
                labels = dict(zip(args, wanted))
                result = native.run(folder, files, "eval", names=args)
                if result.returncode or result.stderr.strip():
                    continue
                for line in result.stdout.splitlines():
                    path, sep, output = line.partition(" = ")
                    if sep and path in labels and re.fullmatch(r"-?[\d.]+(?:[eE][+-]?\d+)?(?: \[[^]\r\n]{1,40}\])?", output):
                        self.values[labels[path]] = output

        _, checks = native.compile_model(files, inspect_graph=graph)
        rules = [r for r in checks["verification"]["rules"] if r["file"] == FILE]
        require(len(rules) == len(self.rules) and {r["name"] for r in rules} == self.rules.keys(),
                "study.rules", FILE)
        for result in rules:
            self.rules[result["name"]].update(status=result["status"], reason=result["reason"])


def _items(items, roles, owner, name):
    return [dict(id=i, path=items[i]["path"], role=name, file=items[i]["file"])
            for i in roles.get(owner, {}).get(name, [])]


def _status(rows):
    if any(r["status"] == "violated" for r in rows):
        return "violated"
    return "satisfied" if rows and all(r["status"] == "satisfied" for r in rows) else "undecided"


def _finish(w, rev, study, result, library, key):
    rows = result["rows"]
    items = study.items
    used = set(study.required)
    for row in rows:
        used.update([row["id"], row["left"], row["right"]])
        if "status" not in row:
            row["status"] = _status(row.get("checks", []))
        for param in row["parameters"]:
            param["value"] = study.values.get(param["path"])
            used.add(param["id"])
        if row["status"] == "satisfied" and any(p["value"] is None for p in row["parameters"]):
            row["status"] = "undecided"
        if row["status"] == "undecided" and not row.get("reason"):
            row["reason"] = "unbound_or_indeterminate"
    for param in result.get("inputs", []):
        param["value"] = study.values.get(param["path"])
        used.add(param["id"])
    impacted = closure(items, used)
    stale = set(pending(study.state)) & impacted
    from .assembly import support_changes
    grouped = study.state.get("assemblies", {})
    sources = {group["file"]:key_ for key_,group in grouped.items()}
    relevant = {sources[items[u]["file"]] for u in impacted if items[u]["file"] in sources}
    changed = relevant & support_changes(w,study.state)
    required = {doc for scope in relevant for doc in grouped[scope]["inputs"]}
    # An unprocessed wire or endpoint may hide a branch. Never certify a complete current path then.
    gap = result["phase"] != "design" and any(
        i["kind"] == "schedule.unresolved" and i["detail"].get("group") in relevant
        and i["detail"].get("table") != "parameter" for i in study.state["issues"].values())
    documents = []
    citations = defaultdict(list)
    for doc, binding in study.state["bindings"].items():
        for link in binding["links"]:
            uid = link["id"]
            if (uid in impacted and link.get("quote") and "index" in link and len(citations[uid]) < 12):
                citations[uid].append(dict(doc=doc,sha=binding["sha256"],index=link["index"],locator=link["locator"]))
        if doc in required or any(link["id"] in impacted for link in binding["links"]):
            if library is not None:
                from .refresh import read
                read(library, key, study.state, doc)
            documents.append(dict(doc=doc, sha256=binding["sha256"], reopened=library is not None))
    for param in result.get("inputs", []) + [p for r in rows for p in r["parameters"]]:
        param["evidence"] = citations[param["id"]]
    suspended = bool(stale or changed or gap)
    if suspended:
        result["reason"] = "source_changed" if stale or changed else "incomplete_circuit"
        result["pendingRegisters"] = sorted(changed)
        if "demand" in result:
            result["demand"] = None
        result.pop("conditions", None)
        result.pop("expression", None)
        for param in result.get("inputs", []) + [p for r in rows for p in r["parameters"]]:
            param["value"] = None
            param["evidence"] = []
        for row in rows:
            row["status"] = "undecided"
            row["reason"] = result["reason"]
            row["checks"] = []
    result.update(revision=rev, scope="explicit_model_only", physicalApplicability="unknown",
                  documents=documents, invalidated=sorted(stale)[:32], counts=dict(Counter(r["status"] for r in rows)),
                  modelHash=digest(packed(study.state["native"]).encode()))
    if "status" not in result or suspended:
        result["status"] = _status(rows) if not suspended else "undecided"
    result["complete"] = bool(rows and not result.get("reason") and
                              all(r["status"] in {"satisfied", "violated"} for r in rows))
    _head(w, rev)
    return result


def _model(w, base):
    require(w.roots is None and not w.frozen, "access.native", "whole workspace required")
    rev, state = w.read()
    require(type(base) is int and rev == base, "edit.conflict", rev)
    require("native" in state, "study.native", rev)
    roles, types = _roles(state)
    return _Study(state), roles, types


def interfaces(w, base, offset=0, *, library=None, key=None, scope_file=None, connection=None,
               domain=None, endpoint=None):
    """Check only directly joined complementary parameter roles. No propagation through an entire net."""
    return _interfaces(w,base,offset,library,key,scope_file,connection,domain,endpoint)


def _assumptions(changes, allowed):
    require(type(changes) is list and 1<=len(changes)<=len(allowed),"study.assumptions","one or two")
    by_role={}
    for item in changes:
        require(type(item) is dict and set(item)=={"role","value","unit"},"study.assumptions","fields")
        role=item["role"]
        require(type(role) is str and role in allowed and role not in by_role,"study.role","unknown or repeated")
        val,u=item["value"],item["unit"]
        if val is None:
            require(u is None,"study.quantity",role)
        else:
            require(not ratings.quantity_error(role,val,u),"study.quantity",role)
        by_role[role]=dict(item)
    return by_role


def interface_case(w,base,connection,domain,left,right,changes,*,library=None,key=None,scope_file=None):
    """Check the observed and temporary pair in the same graph. Never persist or cite a trial input."""
    specs={d:(x,y) for d,x,_,y in CHANNELS}
    require(type(domain) is str and domain in specs,"study.role","domain")
    require(all(type(x) is str and x for x in (connection,left,right)) and left!=right,
            "study.pair","connection and ordered endpoint identities required")
    values=_assumptions(changes,specs[domain])
    result=_interfaces(w,base,0,library,key,scope_file,connection,domain,None,(left,right,values))
    observed,hypothesis=result["rows"]
    return dict(revision=base,modelHash=result["modelHash"],documents=result["documents"],
                invalidated=result["invalidated"],scope="conditional_only",physicalApplicability="unknown",
                baseline=observed,trial=hypothesis,status=hypothesis["status"],
                complete=hypothesis["status"] in ("violated","satisfied"))


def _compare(study,roles,spec,trial=None):
    uid,left,right,domain,prop,op,bound=spec
    items=study.items
    row=dict(id=uid,path=items[uid]["path"],domain=domain,left=left,right=right,op=op,
             parameters=[],roles=[prop,bound])
    if trial:
        row["assumptions"]=list(trial.values())
    refs,terms=[],[]
    for owner,role in ((left,prop),(right,bound)):
        group=_items(items,roles,owner,role)
        if len(group)>1:
            # Replacing an ambiguous operand would silently choose its identity.
            row["parameters"].extend(group)
            row["reason"]="ambiguous_role"
        elif trial and role in trial:
            if trial[role]["value"] is None:
                row.setdefault("reason","unknown_assumption")
            else:
                terms.append(study.assume(trial[role]))
        elif group:
            row["parameters"].extend(group)
            refs.append(group[0]["id"])
            terms.append(study.value(group[0]["id"]))
        else:
            row.setdefault("reason","missing_role")
    if not row.get("reason"):
        row["checks"]=[study.rule((" "+op+" ").join(terms), refs, trial or ())]
    return row


def _interfaces(w,base,offset,library,key,scope_file,connection,domain,endpoint,trial=None):
    require(type(offset) is int and offset >= 0, "page.invalid", offset)
    study, roles, types = _model(w, base)
    items = study.items
    candidates = []
    omitted = 0
    require(domain is None or domain in {c[0] for c in CHANNELS},"view.entity","unknown domain")
    if endpoint is not None:
        port=items.get(endpoint,{})
        require(port.get("kind")=="port" and (not scope_file or port["file"]==scope_file),
                "view.entity","invalid endpoint")
    if connection is not None:
        selected=items.get(connection,{})
        require(selected.get("kind")=="connection" and selected["metaclass"] in ("ConnectionUsage","InterfaceUsage")
                and (not scope_file or selected["file"]==scope_file), "view.entity", "invalid connection")
    for uid, edge in sorted(items.items(), key=lambda pair: pair[1]["path"]):
        if connection is not None and uid!=connection:
            continue
        if scope_file and edge["file"] != scope_file:
            continue
        if edge["kind"] != "connection" or edge["metaclass"] not in ("ConnectionUsage", "InterfaceUsage"):
            continue
        a, b = edge["left"], edge["right"]
        if endpoint is not None and endpoint not in (a,b):
            continue
        has_rule = False
        for field, prop, op, bound in CHANNELS:
            for left, right in ((a,b), (b,a)):
                if prop in roles.get(left, {}) or bound in roles.get(right, {}):
                    has_rule = True
                    if domain is None or domain==field:
                        candidates.append((uid, left, right, field, prop, op, bound))
        if not has_rule:
            omitted += 1
    if trial:
        first,second,changes=trial
        selected=[c for c in candidates if (c[1],c[2])==(first,second)]
        require(len(selected)==1,"study.pair","no single matching operating pair")
        rows=[_compare(study,roles,selected[0]), _compare(study,roles,selected[0],changes)]
    else:
        rows=[_compare(study,roles,spec) for spec in candidates[offset:offset+16]]
    study.run()
    result = dict(phase="design", rows=rows, total=len(candidates), unassessed=omitted,
                  next=offset+16 if offset+16 < len(candidates) else None)
    if not rows:
        result["reason"] = "no_complementary_roles" if types else "no_profile"
    checked = _finish(w, base, study, result, library, key)
    checked["complete"] = bool(checked["complete"] and len(rows)==len(candidates) and not omitted)
    return checked


def series(w, base, start, end, phase="steady", *, library=None, key=None):
    """Compute a single explicitly series-connected load path, with phase-specific limits."""
    return _series(w,base,start,end,phase,library,key)


def _demand_roles(phase):
    if phase=="steady":
        return ["steadyElectricalInputPower","steadyLoadVoltage"],["W","V"]
    return [phase+"Current",phase+"Duration"],["A","s"]


def input_case(w,base,changes):
    """Isolated steady direct-current demand only. No component, wiring or rating conclusion."""
    keys,units=_demand_roles("steady")
    assumptions=_assumptions(changes,keys)
    require(w.roots is None and not w.frozen,"access.native","whole workspace required")
    rev,state=w.read()
    require(type(base) is int and rev==base,"edit.conflict",rev)
    require("native" in state,"study.native",rev)
    # This deliberately has no reference to the active model. Model compiler checks still
    # run, including the reserved study name collision and each assumption binding.
    result=dict(revision=base,phase="steady",scope="load_only",demand=None,requires=keys,
                assumptions=list(assumptions.values()),physicalApplicability="unknown",pathChecked=False,
                status="undecided",reason="missing_input")
    if len(assumptions)==2 and all(a["value"] is not None for a in assumptions.values()):
        study=_Study(state)
        x,y=[study.assume(assumptions[role],profile=False) for role in keys]
        for role,term,unit in zip(keys,(x,y),units):
            study.rule(term+" > 0 [SI::"+unit+"]",[],[role])
        study.lines.append(f"    attribute requiredCurrent : ISQ::ElectricCurrentValue = {x} / {y};")
        study.rule("requiredCurrent > 0 [SI::A]",[],keys)
        path=STUDY+"::requiredCurrent"
        study.values[path]=None
        study.run()
        checks=list(study.rules.values())
        result.update(conditions=checks,reason="demand_not_evaluated")
        if _status(checks)=="satisfied" and study.values[path] is not None:
            result.update(status="evaluated",demand=study.values[path],reason=None)
    _head(w,base)
    return result


def series_case(w,base,start,end,phase,changes,*,library=None,key=None):
    """Test load inputs only. Wiring, nominal ratings and operating roles come from the unchanged model."""
    require(phase in PHASES,"study.phase",phase)
    changes=_assumptions(changes,_demand_roles(phase)[0])
    r=_series(w,base,start,end,phase,library,key,changes)
    r.update(scope="conditional_only",assumptions=list(changes.values()))
    return r


def _series(w,base,start,end,phase,library,key,trial=None):
    require(phase in PHASES, "study.phase", phase)
    route = search(w, base, start, end, max_hops=24, limit=2)
    study, roles, types = _model(w, base)
    items = study.items
    rows = []
    result = dict(phase=phase, start=start, end=end, rows=rows, inputs=[], demand=None, stops=route["stops"])

    def finish(reason=None, status=None):
        if reason:
            result["reason"] = reason
        if status:
            result["status"] = status
        return _finish(w, base, study, result, library, key)

    if not route["paths"]:
        return finish(route["status"])
    if len(route["paths"]) != 1 or route["truncated"]:
        return finish("ambiguous_path")
    path = route["paths"][0]
    source, load = path[0]["start"]["id"], path[-1]["end"]["id"]
    study.required.update([source, load])
    if not types:
        return finish("no_profile")
    if (types.get(items[source].get("definition")), types.get(items[load].get("definition"))) != (
            "DirectSource", "DirectLoad"):
        return finish("not_dc_source_to_load", "not_applicable")
    chain = {source} | {p["end"]["id"] for p in path}
    if any(types.get(items[p].get("definition")) != "Terminal" for p in chain - {source,load}):
        return finish("non_terminal")
    edges = {p["id"] for p in path}
    for uid, edge in items.items():
        if edge["metaclass"] not in ("ConnectionUsage", "InterfaceUsage") or uid in edges:
            continue
        if {edge.get("left"), edge.get("right")} & chain:
            return finish("branch_current_unknown")
        if edge["kind"] != "connection" and set(edge.get("references", [])) & chain:
            return finish("unprojected_endpoint")
    if any(types.get(items[p["id"]].get("definition")) != "SeriesPath" for p in path):
        return finish("series_not_declared")
    study.required.update(edges)
    demand,units=_demand_roles(phase)
    assumed=trial or {}
    groups = [_items(items, roles, load, role) for role in demand]
    # Keep substituted model parameters in the invalidation closure. They must
    # never be cited as evidence for values supplied by the question.
    study.required.update(e["id"] for group in groups for e in group)
    result["inputs"] = [e for group in groups for e in group if e["role"] not in assumed]
    result["load"] = load
    result["requires"] = demand
    if any(len(group) > 1 for group in groups):
        return finish("ambiguous_input")
    if any(item["value"] is None for item in assumed.values()):
        return finish("unknown_assumption")
    if any(not g and role not in assumed for role,g in zip(demand,groups)):
        if (phase == "steady" and not groups[0] and demand[0] not in assumed
                and (shaft := _items(items, roles, load, "shaftOutputPower"))):
            result["inputs"].extend(shaft)
            return finish("shaft_power_is_not_input", "not_applicable")
        return finish("missing_input")

    def operand(context,i):
        role=demand[i]
        if role in assumed:
            return context.assume(assumed[role])
        return context.value(groups[i][0]["id"])

    def compare(context,expr,indices,*extra):
        refs=[groups[i][0]["id"] for i in indices if demand[i] not in assumed]
        trials=[demand[i] for i in indices if demand[i] in assumed]
        return context.rule(expr,[*refs,*extra],trials)

    guard = _Study(study.state)
    for i,unit in enumerate(units):
        compare(guard,operand(guard,i)+" > 0 [SI::"+unit+"]",[i])
    guard.run()
    result["conditions"] = list(guard.rules.values())
    if _status(result["conditions"]) != "satisfied":
        study.values.update(guard.values)
        return finish("nonpositive_or_unbound")
    x,y=operand(study,0),operand(study,1)
    expr = x+" / "+y if phase == "steady" else x
    result["expression"] = expr
    study.lines.append("    attribute requiredCurrent : ISQ::ElectricCurrentValue = " + expr + ";")
    name = STUDY + "::requiredCurrent"
    study.values[name] = None
    current=[0,1] if phase=="steady" else [0]
    compare(study,"requiredCurrent > 0 [SI::A]",current)
    properties = [phase+"CurrentLimit"] + ([] if phase == "steady" else [phase+"DurationLimit"])
    for index, step in enumerate(path):
        uid = step["id"]
        row = dict(id=uid, path=step["path"], left=step["start"]["id"], right=step["end"]["id"],
                   role=step["role"], number=index+1, parameters=[], roles=properties, checks=[])
        rows.append(row)
        for j, prop in enumerate(properties):
            candidates = _items(items, roles, uid, prop)
            row["parameters"].extend(candidates)
            if len(candidates) != 1:
                row["reason"] = "missing_rating" if not candidates else "ambiguous_rating"
                row["checks"].append(dict(status="undecided", reason=row["reason"], property=prop))
                continue
            target = candidates[0]["id"]
            expr = ("requiredCurrent" if not j else y) + " <= " + study.value(target)
            row["checks"].append(compare(study,expr,[1] if j else current,target))
    study.run()
    result["demand"] = study.values[name]
    if study.rules["criterion1"]["status"] != "satisfied" or result["demand"] is None:
        for row in rows:
            row["status"] = "undecided"
        return finish("demand_not_evaluated")
    return finish()
