"""Only a source-authored, snapshot-scoped key may type a board component."""
from collections import Counter, defaultdict
import json
import re

from .kernel import UNITS, packed, require
from .sources import layout_record, material_name

KEYS = ("design_sha256", "board_key", "pcb_key", "component_key")


def reconcile(w, state, schedule, schedule_sha256, design_sha256, board, pcb, components):
    """Join exact keys before checking designators. Never select a version by row order."""
    binding = state["bindings"].get(schedule)
    require(binding and binding.get("snapshot") and binding["ext"] in (".csv", ".xlsx"),
            "layout.schedule", schedule)
    require(binding["sha256"] == schedule_sha256, "source.stale", schedule)
    board_key, pcb_key = board["nativeKey"][1], pcb["nativeKey"][1]
    identities = defaultdict(list)
    labels = Counter()
    for key, component in components.items():
        native = component["nativeKey"]
        require(len(native) == 3 and native[:2] == ["PCB", pcb_key], "layout.component_key", key)
        identities[native[2]].append(key)
        labels[component.get("designator")] += 1

    results, groups, scopes = [], defaultdict(list), set()
    for idx, record in enumerate(w.source_rows(state["sources"][schedule])):
        row = json.loads(record["text"])
        ref = row.get("ref", "")
        entry = dict(index=idx, locator=record["locator"], ref=ref[:110])
        results.append(entry)
        if not all(row.get(k) for k in KEYS):
            entry["status"] = "ambiguous_ref" if labels[ref] > 1 else "missing_key"
        elif row["design_sha256"] != design_sha256:
            entry["status"] = "different_snapshot"
        elif row["board_key"] != board_key or row["pcb_key"] != pcb_key:
            entry["status"] = "different_scope"
        elif len(identities.get(row["component_key"], ())) != 1:
            entry["status"] = "unresolved_component"
        else:
            component, = identities[row["component_key"]]
            entry["component"] = component
            groups[component].append((entry, row, record))
            if not record.get("invalid"):
                scopes.add((row.get("board"), row.get("version", "")))

    matches = {}
    for key, rows in groups.items():
        for entry, row, record in rows:
            if len(scopes) > 1:
                status = "mixed_configurations"
            elif len(rows) != 1:
                status = "competing_rows"
            elif record.get("invalid"):
                status = "invalid_row"
            elif row.get("ref") != components[key].get("designator"):
                status = "reference_mismatch"
            elif row.get("quantity") != "1":
                status = "quantity_not_single"
            else:
                require(material_name(row["model"]) and
                        (not row.get("manufacturer") or material_name(row["manufacturer"])),
                        "layout.model", entry["index"])
                status = "matched_without_property" if record.get("unresolvedProperty") else "matched"
                fields = {k: row[k] for k in (*KEYS, "board", "version", "ref", "quantity", "model",
                                              "manufacturer", "property", "value", "unit") if row.get(k)}
                if record.get("unresolvedProperty"):
                    for k in ("property", "value", "unit"):
                        fields.pop(k, None)
                model = "Model " + fields["model"]
                if fields.get("manufacturer"):
                    model += " | Maker " + fields["manufacturer"]
                matches[key] = dict(entry=entry, fields=fields, record=record, model=model)
            entry["status"] = status
    summary = dict(source=schedule, sha256=schedule_sha256, total=len(results), typed=len(matches),
                   untyped=len(components)-len(matches), counts=dict(Counter(r["status"] for r in results)),
                   physicalApplicability="unknown")
    return matches, summary, results


def citation(match, path, kind, field, definition=None):
    entry = match["entry"]
    quote = packed(field) + ":" + packed(match["fields"][field])
    require(quote in match["record"]["text"][:2400] and len(quote) <= 320,
            "layout.schedule_quote", entry["index"])
    return dict(path=path, kind=kind, index=entry["index"], locator=entry["locator"],
                quote=quote, fields=match["fields"], component=entry["component"], definition=definition)


def emit(match, package, obj, anchors, lines):
    fields, model = match["fields"], match["model"]
    definition = package + "::" + model
    anchors.append(citation(match, definition, "part_def", "model"))
    anchors.append(citation(match, obj, "part", "model", definition))
    if "property" in fields:
        prop, value, unit = (fields[k] for k in ("property", "value", "unit"))
        require(material_name(prop) and unit in UNITS and
                re.fullmatch(r"-?(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,14})?", value),
                "layout.schedule_property", obj)
        lines.append(f"                attribute '{prop}' : ISQ::{UNITS[unit]} = {value} [SI::{unit}];")
        anchors.append(citation(match, obj+"::"+prop, "attribute", "value"))


def compare(w, base, left, operator, right):
    """Evaluate a caller's explicit hypothesis against two live table citations, without saving it."""
    from .native import patch
    from .store import subject_stamp

    require(w.roots is None and not w.frozen, "access.native", "whole workspace only")
    require(operator in ("<", "<=", "==", ">=", ">") and left != right, "layout.comparison", operator)
    rev, state = w.read()
    require(rev == base, "edit.conflict", rev)
    items = state["items"]
    operands = []
    for key in (left, right):
        item = items.get(key)
        require(item and item["kind"] == "attribute" and item.get("file"), "layout.attribute", key)
        matches = [(doc, binding, link) for doc, binding in state["bindings"].items()
                   for link in binding["links"] if link["id"] == key and link.get("origin") == "layout_schedule"]
        require(len(matches) == 1, "layout.missing_evidence", key)
        doc, binding, link = matches[0]
        fields = link["fields"]
        owner = items[item["owner"]]
        design = state["bindings"][link["designSource"]]
        component = layout_record(w, state, link["designSource"], owner["id"])
        pcb = layout_record(w, state, link["designSource"], owner["owner"])
        board = layout_record(w, state, link["designSource"], items[owner["owner"]]["owner"])
        require(design["sha256"] == link["designHash"] == fields["design_sha256"] and
                link["subject"] == subject_stamp(items, key) and item["name"] == fields["property"] and
                component["id"] == link["component"] and component["designator"] == fields["ref"] and
                component["nativeKey"] == ["PCB", fields["pcb_key"], fields["component_key"]] and
                component["nativeMemberRef"] == pcb["id"] and pcb["nativeKey"] == ["PCB", fields["pcb_key"]]
                and board["nativeKey"] == ["BOARD", fields["board_key"]], "layout.missing_evidence", key)
        row = next(w.source_rows(state["sources"][doc], link["index"]))
        original = json.loads(row["text"])
        require(link["quote"] in row["text"] and row["locator"] == link["locator"]
                and all(original.get(k) == v for k, v in fields.items()), "layout.schedule_stale", key)
        parts = item["path"].split("::")
        require(len(parts) == 5 and all(re.fullmatch(r"[\w .+()/#@%Ωµ=,·-]{1,150}", p)
                                           for p in parts), "layout.path", key)
        expr = "::".join("'" + p + "'" for p in parts[:2]) + "." + ".".join("'" + p + "'" for p in parts[2:])
        operands.append(dict(id=key, expression=expr, designSource=link["designSource"], designHash=link["designHash"],
                             component=link["component"], schedule=doc, sha256=binding["sha256"],
                             locator=link["locator"], quote=link["quote"], fields=fields))
    a, b = operands
    require(items[left]["file"] == items[right]["file"] and a["sha256"] == b["sha256"]
            and a["designHash"] == b["designHash"], "layout.comparison_scope", [left, right])
    require(UNITS[a["fields"]["unit"]] == UNITS[b["fields"]["unit"]], "layout.dimension", [left, right])
    name = "LayoutComparison_" + left + "_" + right
    file = name + ".sysml"
    expression = a["expression"] + " " + operator + " " + b["expression"]
    text = "package " + name + " { assert constraint requested { " + expression + " } }"
    plan = patch(w, base, [dict(file=file, sha256=None, text=text)], "Compare table values", preview=True)
    rules = [r for r in plan["checks"]["verification"]["rules"] if r["file"] == file]
    require(len(rules) == 1 and rules[0]["name"] == "requested", "layout.verdict", file)
    with w.db() as db:
        head = db.execute("SELECT MAX(rev) FROM history").fetchone()[0]
    require(head == rev, "edit.conflict", head)
    return dict(revision=rev, operands=operands, operator=operator, expression=expression, rule=rules[0],
                status=rules[0]["status"], physicalApplicability="unknown", basis="requested_table_comparison",
                previewHash=plan["checks"]["modelHash"], saved=False)


def verify_sources(lib,key,w,state,doc,sheet):
    """Re-read the selected table, plus any other table claiming the same snapshot
    and occurrence, at the transaction boundary. No row is promoted by this check.
    """
    from . import refresh,registers
    claims={tuple(link["fields"][k] for k in KEYS) for link in state["bindings"][sheet]["links"]
            if link.get("origin")=="layout_schedule" and link.get("designSource")==doc}
    require(claims,"layout.schedule_stale",sheet)
    for source,binding in state["bindings"].items():
        if not binding.get("snapshot") or binding["ext"] not in (".csv",".xlsx") or binding.get("schedules"):
            continue
        if source!=sheet:
            def key_for(row):
                f=json.loads(row["text"])
                return tuple(f.get(k) for k in KEYS)
            if not any(key_for(row) in claims for row in w.source_rows(state["sources"][source])):
                continue
        sha,data=refresh.read(lib,key,state,source)
        require(sha==binding["sha256"] and registers.replay(data,binding["ext"],source)==
                list(w.source_rows(state["sources"][source])),"layout.schedule_stale",source)
