"""Read-only, source-declared load budgets. Never infer wiring or assembly from a row."""
import json
import re
from fractions import Fraction

from . import datasheet, materials, native
from .kernel import Problem, UNITS, digest, packed, require
from .operating import _generated, _link_hashes
from .store import row_count

CONTEXT = ("budget", "board", "version", "condition", "calculation", "terms", "stages")
PIN = ("datasheet", "datasheet_sha256", "limit_property", "limit_unit", "stage")
MEASURE = ("property", "value", "unit")
SUM_UNITS = {"W", "A", "kg", "s", "m", "mm"}


def _number(raw, maximum, field):
    require(re.fullmatch(r"[1-9][0-9]?", raw) and int(raw) <= maximum, "budget.count", field)
    return int(raw)


def _amount(value, unit):
    return Fraction(value) / (1000 if unit == "mm" else 1)


def _load(w, state, doc, sha, kind):
    edit, prepared = _generated(w, state, doc, sha, kind)
    if state["bindings"][doc].get("generated"):
        require(state["native"].get(edit["file"]) == edit["text"], "budget.stale_draft", doc)
        _link_hashes(state, doc, kind, prepared)
    return edit, prepared


def _schedule(w, state, name, sha):
    require(name in state["sources"] and 2 <= row_count(state["sources"][name]) <= 25,
            "budget.schedule_size", name)
    edit, table = _load(w, state, name, sha, "materials")
    paths = {a["index"]: a["path"] for a in table[1] if a["path"].count("::") == 3}
    terms, voltage, limits = [], [], {}
    context = None
    for index, record in enumerate(w.source_rows(state["sources"][name])):
        row = json.loads(record["text"])
        where = dict(index=index, locator=record["locator"])
        scope = {k: row.get(k, "") for k in CONTEXT}
        if context is None:
            context = scope
            require(all(datasheet._declared(v) for v in scope.values()), "budget.missing_context", where)
            require(context["calculation"] in ("dc_input_current", "sum"), "budget.calculation", where)
            count = _number(scope["terms"], 16, "terms")
            stages = _number(scope["stages"], 8, "stages")
            dc = context["calculation"] == "dc_input_current"
            require(not dc or context["condition"] == "steady", "budget.steady_only", where)
        require(scope == context, "budget.mixed_context", where)
        require(row.get("quantity") == "1" and all(datasheet._declared(row.get(k, ""))
                for k in ("manufacturer", "model", "ref")), "budget.identity", where)
        role = row.get("role")
        data = dict(**where, ref=row["ref"], model=row["model"], manufacturer=row["manufacturer"], role=role)
        if role == "limit":
            require(not any(row.get(k) for k in MEASURE) and all(row.get(k) for k in PIN),
                    "budget.limit_fields", where)
            position = _number(row["stage"], stages, "stage")
            require(position not in limits, "budget.duplicate_stage", where)
            limits[position] = dict(data, **{k: row[k] for k in PIN})
            continue
        require(index in paths and not any(row.get(k) for k in PIN), "budget.operand", where)
        prop, value, unit = (row[k] for k in MEASURE)
        require(_amount(value, unit) >= 0, "budget.negative", where)
        value_row = dict(data, property=prop, value=value, unit=unit, path=paths[index])
        if dc and role == "dc_load_voltage":
            require(prop == "loadVoltage" and unit == "V" and Fraction(value) > 0, "budget.voltage", where)
            voltage.append(value_row)
        elif dc:
            require(role == "dc_input_power" and prop == "electricalInputPower" and unit == "W",
                    "budget.input_power", where)
            terms.append(value_row)
        else:
            require(role == "contribution" and unit in SUM_UNITS and datasheet._declared(prop),
                    "budget.additivity", where)
            terms.append(value_row)
    require(len(voltage) == int(dc) and len(terms) == count and len(limits) == stages,
            "budget.incomplete", dict(expected=context, terms=len(terms), voltages=len(voltage),
                                      missingStages=sorted(set(range(1, stages+1)) - limits.keys())))
    terms.sort(key=lambda r: r["ref"])
    require(len({(r["property"], UNITS[r["unit"]]) for r in terms}) == 1,
            "budget.mixed_quantity", name)
    prop = "Current" if dc else terms[0]["property"]
    unit = "A" if dc else terms[0]["unit"]
    return edit, table, context, terms, voltage, [limits[i] for i in sorted(limits)], prop, unit


def _limit(w, state, cache, entry, condition, prop, unit):
    doc, sha = entry["datasheet"], entry["datasheet_sha256"]
    require(entry["limit_property"] == prop and UNITS.get(entry["limit_unit"]) == UNITS[unit],
            "budget.limit_quantity", entry["locator"])
    require(re.fullmatch("[a-f0-9]{64}", sha), "budget.invalid_pin", doc)
    binding = state["bindings"].get(doc)
    require(binding and binding.get("snapshot") and binding["sha256"] == sha, "budget.unconfirmed_document", doc)
    if doc not in cache:
        cache[doc] = _load(w, state, doc, sha, "datasheet")
    sheet = cache[doc][1]
    report = {}
    matches = datasheet.match_specification(dict(entry, property=prop, condition=condition, unit=unit), sheet, report)
    require(matches, "budget." + report.get("reason", "unresolved"), report.get("investigation", {}))
    require(any(bound == "maximum" for _, _, bound in matches), "budget.missing_maximum", entry["ref"])
    return matches


def _compute(terms, voltage, unit):
    # All operands refer to regenerated native declarations. Only the two declared
    # operations are allowed. The independent rational check cannot turn a verdict green.
    expr = " + ".join(datasheet._expression(t["path"]) for t in terms)
    exact = sum(_amount(t["value"], t["unit"]) for t in terms)
    lines = ["package BudgetStudy {"]
    if voltage:
        lines += ["    calc def Demand {", "        in p : ISQ::PowerValue;",
                  "        in v : ISQ::ElectricPotentialDifferenceValue;",
                  "        return : ISQ::ElectricCurrentValue;", "        p / v", "    }"]
        expr = "Demand(" + expr + ", " + datasheet._expression(voltage[0]["path"]) + ")"
        exact /= Fraction(voltage[0]["value"])
    lines.append(f"    attribute requiredLoad : ISQ::{UNITS[unit]} = {expr};")
    return lines, exact


def _evaluate(files):
    raw = {}

    def probe(folder, drafts, rows, items, origins):
        result = native.run(folder, drafts, "eval", names=["BudgetStudy::requiredLoad"])
        require(not result.returncode and not result.stderr.strip() and result.stdout.strip(),
                "budget.evaluation", "requiredLoad")
        raw["output"] = result.stdout.strip()[:500]

    items, checks = native.compile_model(files, inspect_graph=probe)
    return items, checks, raw["output"]


def _follow_up(w, state, schedule, sha, entry, condition, reason, cache):
    """Read candidate lines as leads only. Never promote the currently installed document."""
    doc = entry["datasheet"]
    binding = state["bindings"].get(doc, {})
    observed = binding.get("sha256")
    pin = entry["datasheet_sha256"]
    issue = dict(reason=reason, observed=observed, expected=pin, reads=[], truncated=False,
                 externalRead=False, autoCorrected=False)

    def finish():
        issue["key"] = digest(packed([schedule, sha, entry, observed, issue["reason"]]).encode())
        return issue

    if not binding.get("snapshot") or binding.get("ext") not in (".txt", ".md", ".pdf", ".docx"):
        return finish()
    if doc not in cache:
        try:
            cache[doc] = datasheet._read(w, state, doc, observed)
        except Problem as exc:
            if exc.code != "word.partial":
                raise
            issue["readFailure"] = exc.code
            return finish()
    rows, info = cache[doc]
    issue["pagesWithoutText"] = info["pagesWithoutText"][:8]
    relevant = [r for r in rows if r["scope"].get("maker") == entry["manufacturer"]
                and r["scope"].get("model") == entry["model"] and r.get("property") == entry["limit_property"]]
    # A rejected row can explain a failure but must never become a usable limit. Check all
    # relevant records before clipping the displayed evidence and keep the parser's finding.
    limits = [r for r in relevant if r.get("category") == "operating" and r.get("condition") == condition
              and "maximum" in r.get("values", {})]
    if (pin == observed and reason in ("sheet.no_usable_rows", "operating.partial") and limits
            and all(r["status"] == "dimension_mismatch" and UNITS.get(r.get("unit")) != UNITS[entry["limit_unit"]]
                    for r in limits)):
        issue.update(parseFailure=reason, reason="budget.different_dimensions")
    for row in relevant:
        scope = row["scope"]
        if len(issue["reads"]) == 4:
            issue["truncated"] = True
            break
        flags = []
        if pin != observed:
            flags.append("unconfirmed_document")
        if row["status"] != "parsed":
            flags.append(row["status"])
        if row.get("category") != "operating":
            flags.append("not_operating")
        if row.get("condition") != condition:
            flags.append("other_condition")
        if "maximum" not in row.get("values", {}):
            flags.append("missing_maximum")
        if UNITS.get(row.get("unit")) != UNITS.get(entry["limit_unit"]):
            flags.append("different_dimensions")
        issue["reads"].append(dict(index=row["index"], locator=row["locator"], revision=scope.get("revision"),
                                   text=row["quote"][:320], truncated=len(row["quote"]) > 320, flags=flags))
    return finish()


def _study(w, state, schedule, sha, result):
    edit, table, scope, terms, voltage, limits, prop, unit = _schedule(w, state, schedule, sha)
    cache, reads, assertions = {}, {}, {}
    lines, exact = _compute(terms, voltage, unit)
    result.update(context=scope, inputs=terms + voltage, stages=limits, quantity=prop)
    files = {edit["file"]: edit["text"]}
    for entry in limits:
        try:
            matches = _limit(w, state, cache, entry, scope["condition"], prop, unit)
        except Problem as exc:
            if not exc.code.startswith(("budget.", "sheet.", "operating.partial", "word.partial")):
                raise
            issue = _follow_up(w, state, schedule, sha, entry, scope["condition"], exc.code, reads)
            entry.update(status="undecided", issue=dict(issue, detail=exc.details))
            continue
        source, _ = cache[entry["datasheet"]]
        files[source["file"]] = source["text"]
        entry.update(bounds=[], documentRevision=matches[0][1]["scope"]["revision"])
        for path, row, bound in matches:
            rule = f"stage{entry['stage']}_{bound}"
            op = ">=" if bound == "minimum" else "<="
            expr = "requiredLoad " + op + " " + datasheet._expression(path, document=True)
            lines.append(f"    assert constraint {rule} {{ {expr} }}")
            evidence = [dict(index=e["index"], locator=e["locator"], quote=e["quote"])
                        for e in [*row["context"], row]]
            require(len(evidence) == 6, "budget.evidence", rule)
            entry["bounds"].append(dict(rule=rule, expression=expr, bound=bound, value=row["values"][bound],
                                        unit=row["unit"], evidence=evidence))
            assertions[rule] = (path, row, bound)
    lines.append("}")
    result["study"] = files["budget-study.sysml"] = "\n".join(lines) + "\n"
    items, checks, output = _evaluate(files)
    # Resolve declarations against the compiled index, never by a display label.
    transient = dict(state, native=files, items=items)
    links = list(materials._citations(transient, table))
    require(len(links) == len(table[1]), "budget.citations", schedule)
    rules = checks["verification"]["rules"]
    require(len(rules) == len(assertions) and {r["name"] for r in rules} == assertions.keys()
            and all(r["kind"] == "AssertConstraintUsage" and r["file"] == "budget-study.sysml" for r in rules),
            "budget.verification", schedule)
    outcomes = {r["name"]: r["status"] for r in rules}
    for entry in limits:
        if "issue" in entry:
            continue
        sheet = cache[entry["datasheet"]][1]
        for check in entry["bounds"]:
            key = check["rule"]
            anchors = list(datasheet._links(transient, sheet[0], [assertions[key]]))
            require(len(anchors) == 6, "budget.citations", key)
            limit = _amount(check["value"], check["unit"])
            ok = exact >= limit if check["bound"] == "minimum" else exact <= limit
            check["nativeStatus"] = outcomes[key]
            expected = "satisfied" if ok else "violated"
            check["status"] = expected if outcomes[key] == expected else "undecided"
            if expected != outcomes[key]:
                check["reason"] = "budget.numeric_disagreement"
        entry["status"] = _summary(entry["bounds"])
    result.update(output=output, previewHash=checks["modelHash"], status=_summary(limits),
                  complete=all("bounds" in e and all(b["status"] != "undecided" for b in e["bounds"]) for e in limits))


def _summary(rows):
    statuses = {e["status"] for e in rows}
    return "violated" if "violated" in statuses else "satisfied" if statuses == {"satisfied"} else "undecided"


def _run(w, state, base, schedule, sha256):
    binding = state["bindings"].get(schedule)
    require(binding and binding.get("snapshot") and binding["sha256"] == sha256, "source.stale", schedule)
    result = dict(revision=base, schedule=schedule, sha256=sha256, saved=False, status="undecided",
                  complete=False, physicalApplicability="unknown", basis="declared_budget_only")
    try:
        _study(w, state, schedule, sha256, result)
    except Problem as exc:
        if not exc.code.startswith(("budget.", "materials.", "operating.partial")):
            raise
        result.update(blocked=exc.code, detail=exc.details)
    return result


def _compare(previous, current):
    def identity(r):
        keys = ("stage", "ref", "model", "manufacturer", "role", "property", "unit", "limit_property",
                "limit_unit", "datasheet")
        return [tuple(item.get(k) for k in keys) for item in r["inputs"] + r["stages"]]

    summary = dict(previous=previous["revision"], sha256=previous["sha256"], status=previous["status"],
                   comparable=False)
    if "blocked" in previous or "blocked" in current:
        return dict(summary, reason="incomplete_context")
    if previous["context"] != current["context"] or identity(previous) != identity(current):
        return dict(summary, reason="different_scope_or_members")
    changes = []
    for before, after in zip(previous["inputs"], current["inputs"]):
        if before["value"] != after["value"]:
            changes.append(dict(ref=before["ref"], before=before["value"], after=after["value"],
                                unit=before["unit"], previousRow=before["locator"], currentRow=after["locator"]))

    def snapshot(e):
        return dict(status=e["status"], pin=e["datasheet_sha256"], documentRevision=e.get("documentRevision"),
                    issue=e.get("issue", {}).get("key"), row=e["locator"],
                    bounds=[dict(bound=b["bound"], value=b["value"], unit=b["unit"],
                                 locator=b["evidence"][-1]["locator"]) for b in e.get("bounds", [])])

    stages = []
    for before, after in zip(previous["stages"], current["stages"]):
        old, new = snapshot(before), snapshot(after)
        stages.append(dict(stage=before["stage"], ref=before["ref"], before=old, after=new,
                           resolved=bool(old["issue"] and not new["issue"] and new["status"] != "undecided")))
    return dict(summary, comparable=True, inputChanges=changes, stages=stages, previousOutput=previous["output"],
                previousHash=previous["previewHash"])


def check(w, base, schedule, sha256, *, previous_base=None, previous_sha256=None):
    """Rebuild detached native studies. Never edit the working model or rebind an earlier stage."""
    require(w.roots is None and not w.frozen, "access.native", schedule)
    rev, state = w.read()
    require(type(base) is int and base == rev, "edit.conflict", rev)
    require((previous_base is None and previous_sha256 is None) or
            (type(previous_base) is int and 0 <= previous_base < base and previous_sha256),
            "budget.previous", previous_base)
    result = _run(w, state, base, schedule, sha256)
    if previous_base is not None:
        _, older = w.read(previous_base)
        previous = _run(w, older, previous_base, schedule, previous_sha256)
        result["comparison"] = _compare(previous, result)
    with w.db() as db:
        head = db.execute("SELECT max(rev) FROM history").fetchone()[0]
    require(head == base, "edit.conflict", head)
    return result
