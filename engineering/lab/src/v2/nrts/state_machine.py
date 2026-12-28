"""Bounded, read-only replay of flat native state machines with immutable inputs."""
import re
from collections import Counter, deque

from . import trace_check
from .kernel import digest, packed, require
from .native import check_state, run


def _supported(condition, detail):
    require(condition, "state.unsupported", detail)


class Machine:
    """Decode only explicit relationships in this compilation's interchange graph."""

    def __init__(self, rows, items, origins):
        self.raw = {r["@id"]: r for r in rows}
        self.index = {key: items[uid] for uid, key in origins.items()}
        self.paths = Counter(e["path"] for e in self.index.values())
        self.items = items

    def children(self, node):
        return [self.raw[e["@id"]] for field in ("ownedRelationship", "ownedRelatedElement")
                for e in node.get(field, [])]

    def one(self, node, *types):
        for expected in types:
            kids = self.children(node)
            _supported(len(kids) == 1 and kids[0]["@type"] == expected, [node["@type"], expected])
            node = kids[0]
        return node

    def ref(self, node, field, expected):
        other = self.raw.get(node.get(field, {}).get("@id"))
        _supported(other and other["@type"] == expected, [field, expected])
        return other

    def name(self, obj, *, package=False):
        e = self.index.get(obj["@id"])
        _supported(e and self.paths[e["path"]] == 1 and len(e["path"]) <= 512, obj["@type"])
        parent = e
        while True:
            _supported("::" not in parent["name"], "ambiguous qualified name")
            if not parent["owner"]:
                break
            parent = self.items[parent["owner"]]
            if package:
                _supported(parent["metaclass"] == "Package", e["path"])
        return e["path"]

    def destination(self, succession):
        ends = self.children(succession)
        _supported([k["@type"] for k in ends] == ["EndFeatureMembership"] * 2, "succession ends")
        left, right = [self.children(self.one(k, "ReferenceUsage")) for k in ends]
        _supported([k["@type"] for k in left] == ["OwningMembership"] and
                   [k["@type"] for k in right] == ["ReferenceSubsetting", "OwningMembership"],
                   "implicit source and explicit destination required")
        for end in (left, right):
            _supported(not self.children(self.one(end[-1], "Multiplicity")), "end multiplicity")
        return self.name(self.ref(right[0], "referencedFeature", "StateUsage"))

    def transition(self, obj):
        name = self.name(obj)
        edge = dict(path=name, event=None, guard=None, enabled=True)
        params = 0
        for rel in self.children(obj):
            kind = rel["@type"]
            if kind == "Membership" and "source" not in edge:
                edge["source"] = self.name(self.ref(rel, "memberElement", "StateUsage"))
            elif kind == "ParameterMembership":
                param = self.one(rel, "ReferenceUsage")
                _supported(not self.children(param) and not param.get("declaredName"), "parameter")
                params += 1
            elif kind == "OwningMembership" and "target" not in edge:
                edge["target"] = self.destination(self.one(rel, "SuccessionAsUsage"))
            elif kind == "TransitionFeatureMembership" and rel.get("kind") == "trigger" and not edge["event"]:
                param = self.one(rel, "AcceptActionUsage", "ParameterMembership", "ReferenceUsage")
                _supported(not param.get("declaredName"), "event payload")
                signal = self.ref(self.one(param, "FeatureTyping"), "type", "ItemDefinition")
                _supported(not self.children(signal), "only empty signal definitions")
                edge["event"] = self.name(signal, package=True)
            elif kind == "TransitionFeatureMembership" and rel.get("kind") == "effect" and "action" not in edge:
                # A typed, empty declaration is a recorded step, never an external device command.
                effect = self.one(rel,"PerformActionUsage")
                _supported(not effect.get("declaredName"),"named action usage")
                action = self.ref(self.one(effect,"FeatureTyping"), "type", "ActionDefinition")
                _supported(not self.children(action), "effect body not executable")
                edge["action"] = self.name(action,package=True)
            elif kind == "TransitionFeatureMembership" and rel.get("kind") == "guard" and edge["guard"] is None:
                features = self.children(rel)
                _supported(len(features) == 1, "guard")
                expr = features[0]
                if expr["@type"] == "LiteralBoolean" and type(expr.get("value")) is bool:
                    edge.update(guard=expr["value"], enabled=expr["value"])
                else:
                    _supported(expr["@type"] == "FeatureReferenceExpression", "use a named Boolean guard")
                    attr = self.ref(self.one(expr, "Membership"), "memberElement", "AttributeUsage")
                    path = self.name(attr, package=True)
                    _supported(re.fullmatch(r"\w+(?:::\w+)*", path), "guard path")
                    edge.update(guard=path, enabled=None)
            else:
                _supported(False, [name, rel.get("kind", kind)])
        _supported("source" in edge and "target" in edge and params == 1 + bool(edge["event"]), name)
        return edge

    def decode(self, machine):
        require(self.paths[machine] == 1, "state.machine", machine)
        key = next(k for k, e in self.index.items() if e["path"] == machine)
        root = self.raw[key]
        self.name(root, package=True)
        if root["@type"] == "StateUsage":
            root = self.ref(self.one(root, "FeatureTyping"), "type", "StateDefinition")
        require(root["@type"] == "StateDefinition", "state.machine", machine)
        path = self.name(root, package=True)
        children = self.children(root)
        _supported(not root.get("isParallel") and 3 <= len(children) <= 258, path)
        entry = children[0]
        _supported(entry["@type"] == "StateSubactionMembership" and entry.get("kind") == "entry",
                   "entry; then initial; required")
        action = self.one(entry, "ActionUsage")
        _supported(not action.get("declaredName") and not self.children(action), "entry action")
        _supported(all(c["@type"] == "FeatureMembership" for c in children[1:]), path)
        initial = self.destination(self.one(children[1], "SuccessionAsUsage"))
        states, edges = [], []
        for rel in children[2:]:
            features = self.children(rel)
            _supported(len(features) == 1, path)
            node = features[0]
            if node["@type"] == "StateUsage":
                _supported(not node.get("isParallel") and not self.children(node), "nested state or behavior")
                states.append(self.name(node))
            else:
                _supported(node["@type"] == "TransitionUsage", node["@type"])
                edges.append(self.transition(node))
        _supported(initial in states and all(e["source"] in states and e["target"] in states for e in edges),
                   "state outside machine")
        return dict(machine=machine, definition=path, file=self.index[root["@id"]]["file"],
                    initial=initial, states=states, transitions=edges,
                    events=sorted({e["event"] for e in edges if e["event"]}))


def _guards(folder, files, edges):
    names = sorted({e["guard"] for e in edges if isinstance(e["guard"], str)})
    if not names:
        return
    _supported(len(names) <= 32 and sum(map(len, names)) <= 8000, "guard budget")
    p = run(folder, files, "eval", names=names)
    require(not p.returncode and not p.stderr.strip(), "native.eval", (p.stderr or p.stdout)[-500:])
    lines = p.stdout.strip().splitlines()
    require(len(lines) == len(names), "state.eval", names)
    values = {}
    for line in lines:
        key, sep, value = line.partition(" = ")
        require(sep and key in names and key not in values, "state.eval", line[:200])
        values[key] = {"true": True, "false": False}.get(value)
    for edge in edges:
        if edge["guard"] in values:
            edge["enabled"] = values[edge["guard"]]


def _replay(model, events, limit):
    for event in events:
        require(event in model["events"], "state.event", event)
    current, consumed, trace, visited = model["initial"], 0, [], set()
    while True:
        outgoing = [e for e in model["transitions"] if e["source"] == current]
        event = None
        if not any(e["event"] is None and e["enabled"] is not False for e in outgoing):
            if consumed == len(events):
                return dict(current=current, consumed=consumed, trace=trace, status="stable")
            event = events[consumed]
        matches = [e for e in outgoing if e["event"] == event]
        eligible = [e for e in matches if e["enabled"] is True]
        if current in visited:
            status = "cycle"
        elif len(eligible) > 1:
            status = "ambiguous"
        elif any(e["enabled"] is None for e in matches):
            status = "undecided"
        elif not eligible:
            status = "guard_false" if matches else "unhandled"
        elif len(trace) >= limit:
            status = "limit"
        else:
            if event is not None:
                consumed += 1
                visited.clear()
            else:
                visited.add(current)
            edge = eligible[0]
            current = edge["target"]
            trace.append(edge)
            continue
        return dict(current=current, consumed=consumed, trace=trace, status=status,
                    blockedEvent=event, candidates=[e["path"] for e in matches])


def _trace_hash(rev, model_hash, machine, events, result):
    return digest(packed([rev, model_hash, machine, events, result]).encode())


def _survey(model, budget, limit, revision, model_hash):
    """One shortest input prefix per stable state, with fixed guards and no actions."""
    pending, expanded = deque([[]]), set()
    visited, taken, cases, limits = set(), set(), [], set()
    chars = 0
    while pending and len(cases) < budget:
        signals = pending[0]
        size = sum(map(len, signals))
        if chars + size > 64000:
            limits.add("input_chars")
            break
        pending.popleft()
        chars += size
        result = _replay(model, signals, limit)
        current = result["current"]
        visited.add(model["initial"])
        visited.update(t["target"] for t in result["trace"])
        taken.update(t["path"] for t in result["trace"])
        cases.append(dict(inputs=signals, current=current, status=result["status"],
                          consumed=result["consumed"], steps=len(result["trace"]),
                          traceHash=_trace_hash(revision, model_hash, model["machine"], signals, result)))
        if result["status"] == "limit":
            limits.add("steps")
        if result["status"] != "stable" or current in expanded:
            continue
        expanded.add(current)
        outgoing = sorted({t["event"] for t in model["transitions"] if t["source"] == current and t["event"]})
        if outgoing and len(signals) == 128:
            limits.add("events")
            continue
        pending.extend([*signals, signal] for signal in outgoing)
    if pending and len(cases) == budget:
        limits.add("cases")
    inconclusive = sorted({r["status"] for r in cases if r["status"] in
                           ("cycle","ambiguous","undecided","limit")})
    complete = not pending and not limits and not inconclusive
    # Completeness concerns reachability at these fixed guards only. A shortest
    # prefix per stable state cannot establish arbitrary temporal requirements.
    return dict(budget=budget, cases=cases, pending=len(pending), limits=sorted(limits),
                reachabilityComplete=complete, inconclusive=inconclusive,
                unreachable=[s for s in model["states"] if s not in visited] if complete else [],
                statesVisited=len(visited), transitionsTaken=len(taken),
                unvisited=[s for s in model["states"] if s not in visited],
                untaken=[t["path"] for t in model["transitions"] if t["path"] not in taken],
                policy="fixed_guards_one_prefix_per_stable_state")


def simulate(w, base, machine, events, max_steps=64, *, requirement=None, bindings=None, path_budget=0):
    return _simulate(w,base,machine,events,max_steps,requirement,bindings,path_budget,None)


def simulate_case(w,base,machine,events,guards,max_steps=64,*,path_budget=0):
    """Recompile named Boolean guard assumptions in memory. No effect or trace claim is written."""
    require(type(guards) is dict and 1<=len(guards)<=32 and
            all(type(k) is str and type(v) is bool for k,v in guards.items()),
            "state.assumptions","one or more Boolean assumptions")
    return _simulate(w,base,machine,events,max_steps,None,None,path_budget,dict(guards))


def _trial(state,machine,guards,inspect):
    from . import native,procedure
    # load verifies the stored index, original declaration and round-trip.
    flow=procedure.load(state)
    require(flow and machine==procedure.PKG+"::"+flow["name"],"state.assumptions","managed process only")
    applicable={e["guard"] for e in flow["edges"] if e["guard"]}
    require(guards.keys()<=applicable,"state.assumptions","unused or unknown guard")
    for g in flow["guards"]:
        if g["name"] in guards:
            g["value"]=guards[g["name"]]
    files={**state["native"],procedure.FILE:procedure.render(flow)}
    def verify(*args):
        require(procedure.decode(*args)==flow,"procedure.projection","trial round-trip")
        inspect(*args)
    items,checks=native.compile_model(files,instance_ports=state.get("nativeView",1)==2,inspect_graph=verify)
    require(native.routes(items,state.get("pin_names",[]))==state.get("pinned",{}),
            "native.intent_mismatch","trial changed a protected route")
    return checks


def _simulate(w,base,machine,events,max_steps,requirement,bindings,path_budget,guards):
    require(w.roots is None and not w.frozen, "access.native", "whole workspace only")
    rev, state = w.read()
    require(type(base) is int and base == rev and "native" in state, "native.revision", rev)
    require(isinstance(machine, str) and 0 < len(machine) <= 512, "state.machine", "qualified path")
    require(isinstance(events, list) and len(events) <= 128 and
            all(isinstance(x, str) and 0 < len(x) <= 512 for x in events), "state.inputs", "0..128 events")
    require(type(max_steps) is int and 1 <= max_steps <= 256, "state.limit", "1..256")
    require(type(path_budget) is int and 0 <= path_budget <= 256, "state.path_budget", "0..256")
    model = {}
    selected = None

    def inspect(folder, files, rows, items, origins):
        nonlocal selected
        graph = Machine(rows, items, origins)
        model.update(graph.decode(machine))
        options, omitted, selected = trace_check.discover(graph, requirement)
        model.update(requirements=options, omittedRequirements=omitted)
        _guards(folder, files, model["transitions"])

    checks = _trial(state,machine,guards,inspect) if guards else check_state(state, inspect_graph=inspect)
    result = _replay(model, events, max_steps)
    trace_hash = _trace_hash(rev, checks["modelHash"], machine, events, result)
    survey = _survey(model, path_budget, max_steps, rev, checks["modelHash"]) if path_budget else None
    trial = trace_check.evaluate(state, model, result, selected, bindings, trace_hash) if not guards else None
    if guards:
        model.update(guardAssumptions=guards,scope="conditional_only",
                     baseModelHash=digest(packed(state["native"]).encode()))
    with w.db() as db:
        head = db.execute("SELECT MAX(rev) FROM history").fetchone()[0]
    require(head == rev, "native.revision", head)
    return dict(revision=rev, modelHash=checks["modelHash"], verification=checks["verification"]["status"],
                readOnly=True, inputs=events, traceHash=trace_hash, traceCheck=trial, pathSurvey=survey,
                **model, **result)
