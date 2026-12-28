"""Read-only native requirement trials over explicit measurements of one replay."""
import json
import re
import tempfile
from pathlib import Path

from .kernel import Problem, digest, packed, require
from .native import compile_model, materialize, run

TARGETS = {"entries": "states", "final": "states", "first_entry": "states", "events": "events",
           "transitions": "transitions", "steps": None, "consumed": None}


def _supported(ok, detail):
    require(ok, "trace.contract", detail)


def _scalar_types():
    # Resolve library identities through this installation. The trial also
    # checks witnesses in the actual model, independent of this discovery pass.
    files = {"metrics.sysml": "package Measure { attribute flag : ScalarValues::Boolean; "
             "attribute countValue : ScalarValues::Integer; }"}
    with tempfile.TemporaryDirectory() as tmp:
        materialize(Path(tmp), files)
        proc = run(Path(tmp), files, "convert", "--to", "compact-json")
    require(not proc.returncode, "trace.library", proc.stderr[-240:])
    try:
        rows = json.loads(proc.stdout)
        names = {r["@id"]: r["declaredName"] for r in rows if r["@type"] == "AttributeUsage"}
        types = {r["type"]["@id"]: names[r["typedFeature"]["@id"]] for r in rows if r["@type"] == "FeatureTyping"}
    except (ValueError, TypeError, KeyError) as exc:
        raise Problem("trace.library", "unresolved scalar references") from exc
    require(set(types.values()) == {"countValue", "flag"}, "trace.library", "scalar types")
    return {key: "Boolean" if name == "flag" else "Integer" for key, name in types.items()}


def _contract(graph, node, scalars):
    """Accept simple requirement definitions whose constraints reference their subject."""
    name = graph.name(node, package=True)
    members = graph.children(node)
    _supported(len(members) >= 2 and members[0]["@type"] == "SubjectMembership", name)
    ref = graph.one(members[0], "ReferenceUsage")
    typ = graph.ref(graph.one(ref, "FeatureTyping"), "type", "AttributeDefinition")
    scope = graph.name(typ, package=True)
    attributes = graph.children(typ)
    _supported(1 <= len(attributes) <= 16, scope)
    fields, kinds = {}, {}
    for member in attributes:
        _supported(member["@type"] == "FeatureMembership", scope)
        attr = graph.one(member, "AttributeUsage")
        field = attr.get("declaredName", "")
        _supported(re.fullmatch(r"\w{1,80}", field) and field not in fields, scope)
        features = graph.children(attr)
        _supported([e["@type"] for e in features] == ["FeatureTyping", "OwningMembership"] and
                   not graph.children(graph.one(features[1], "Multiplicity")), field)
        scalar = scalars.get(features[0].get("type", {}).get("@id"))
        _supported(scalar, "only integer and boolean observations")
        fields[field] = attr["@id"]
        kinds[field] = scalar

    requires, used = 0, set()
    for member in members[1:]:
        _supported(member["@type"] == "RequirementConstraintMembership" and
                   member.get("kind") in ("assumption", "requirement"), name)
        requires += member["kind"] == "requirement"
        todo = [graph.one(member, "ConstraintUsage", "ResultExpressionMembership")]
        referenced = set()
        while todo:
            element = todo.pop()
            if element["@type"] == "Membership":
                referenced.add(element.get("memberElement", {}).get("@id"))
            todo.extend(graph.children(element))
        _supported(ref["@id"] in referenced and len(referenced) > 1
                   and referenced <= {ref["@id"], *fields.values()}, "unbound or unrelated constraint")
        used.update(referenced)
    _supported(requires and set(fields.values()) <= used, "unused observation")
    for path in (scope, name):
        _supported(re.fullmatch(r"\w+(?:::\w+)+", path), path)
    return dict(requirement=name, subject=scope, fields=list(fields), types=kinds,
                file=graph.index[node["@id"]]["file"], subjectFile=graph.index[typ["@id"]]["file"])


def discover(graph, selected):
    if selected is not None:
        require(isinstance(selected, str) and 0 < len(selected) <= 512, "trace.requirement", "qualified path")
    choices, skipped, chosen = [], 0, None
    scalars = None
    for key, element in graph.index.items():
        if element["metaclass"] != "RequirementDefinition":
            continue
        if scalars is None:
            scalars = _scalar_types()
        try:
            contract = _contract(graph, graph.raw[key], scalars)
        except Problem as error:
            if element["path"] == selected:
                raise Problem("trace.contract", error.details) from error
            skipped += 1
            continue
        if contract["requirement"] == selected:
            chosen = contract
        if len(choices) < 32:
            choices.append(contract)
        else:
            skipped += 1
    require(selected is None or chosen, "trace.requirement", selected)
    return choices, skipped, chosen


def _observe(model, result, contract, bindings):
    require(isinstance(bindings, dict) and set(bindings) == set(contract["fields"]),
            "trace.bindings", contract["fields"])
    states = [model["initial"]] + [t["target"] for t in result["trace"]]
    transitions = [t["path"] for t in result["trace"]]
    events = [t["event"] for t in result["trace"] if t["event"] is not None]
    readings = {}
    for field in contract["fields"]:
        spec = bindings[field]
        require(isinstance(spec, dict) and set(spec) <= {"metric", "target"}, "trace.binding", field)
        metric, target = spec.get("metric"), spec.get("target")
        require(isinstance(metric, str) and metric in TARGETS, "trace.metric", field)
        require(contract["types"][field] == ("Boolean" if metric == "final" else "Integer"),
                "trace.type", field)
        space = TARGETS[metric]
        names = ([t["path"] for t in model[space]] if space == "transitions"
                 else model[space] if space else [None])
        require(target in names, "trace.target", field)
        if metric == "first_entry":
            value = states.index(target) if target in states else None
        elif metric == "final":
            value = states[-1] == target
        elif metric == "entries":
            value = states.count(target)
        elif metric == "events":
            value = events.count(target)
        elif metric == "transitions":
            value = transitions.count(target)
        else:
            value = len(transitions) if metric == "steps" else len(events)
        readings[field] = dict(metric=metric, target=target, value=value)
    return readings


def _qualified(path):
    # Both definition paths and measurement names come from the checked graph.
    return "::".join("'" + name + "'" for name in path.split("::"))


def _probe(state, contract, readings, name):
    filename = name + ".sysml"
    files = state["native"]
    require(len(files) < 64 and filename not in files and
            all(e["path"] != name for e in state["items"].values()), "trace.probe", filename)
    lines = ["package " + name + " {",
             "    attribute booleanWitness : ScalarValues::Boolean;",
             "    attribute integerWitness : ScalarValues::Integer;",
             "    attribute observed[1] : " + _qualified(contract["subject"]) + " {"]
    for field, reading in readings.items():
        lines.append(f"        attribute redefines '{field}' = {str(reading['value']).lower()};")
    lines.extend(["    }", "    requirement trial : " + _qualified(contract["requirement"]) + ";",
                  "    satisfy trial by observed;", "}"])
    source = "\n".join(lines) + "\n"

    def inspect(folder, files, rows, items, origins):
        # Compare resolved native types in the same compilation, never hard-code library identifiers.
        types = {r["typedFeature"]["@id"]: r["type"]["@id"] for r in rows
                 if r["@type"] == "FeatureTyping" and r.get("typedFeature") and r.get("type")}
        by_path = {item["path"]: origins[key] for key, item in items.items() if key in origins}
        def scalar(path):
            value = types.get(by_path.get(path))
            require(value, "trace.type", path)
            return value
        for field, reading in readings.items():
            witness = "booleanWitness" if type(reading["value"]) is bool else "integerWitness"
            require(scalar(contract["subject"] + "::" + field) == scalar(name + "::" + witness),
                    "trace.type", field)

    items, checks = compile_model({**files, filename: source}, inspect_graph=inspect,
                                  instance_ports=state.get("nativeView", 1) == 2)
    require(all(items.get(key) == e for key, e in state["items"].items()), "trace.index", filename)
    rules = [r for r in checks["verification"]["rules"] if r["file"] == filename]
    require(len(rules) == 1 and rules[0]["kind"] == "SatisfyRequirementUsage"
            and rules[0]["claim"] == "satisfies " + name + "::trial by observed", "trace.verdict", name)
    return dict(status=rules[0]["status"], rule=rules[0], probeHash=checks["modelHash"], probe=source)


def evaluate(state, model, result, contract, bindings, trace_hash):
    require(contract is not None or bindings is None, "trace.requirement", "select a requirement")
    if not contract:
        return None
    readings = _observe(model, result, contract, bindings)
    key = digest(packed([trace_hash, contract, readings]).encode())
    record = dict(**contract, traceHash=trace_hash, trialHash=key, observations=readings,
                  status="undecided", basis="caller_selected_metrics", physicalApplicability="unknown")
    if result["status"] != "stable":
        return dict(record, reason="incomplete_trace")
    if any(r["value"] is None for r in readings.values()):
        return dict(record, reason="missing_observation")
    return dict(record, **_probe(state, contract, readings, "Replay_" + key[:20]))
