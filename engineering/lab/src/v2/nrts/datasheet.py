"""Page-local operating limits, independent of assembly and component identity."""
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal

from .kernel import UNITS, digest, require
from .sources import material_name
from .store import record_issue, subject_stamp

SCOPES = {"manufacturer": "maker", "model": "model", "document revision": "revision",
          "制造商": "maker", "型号": "model", "文档修订": "revision"}
SECTIONS = {"recommended operating conditions": "operating", "推荐工作条件": "operating",
            "absolute maximum ratings": "absolute", "绝对最大额定值": "absolute"}
HEADERS = (["parameter", "conditions", "min", "typ", "max", "unit"],
           ["参数", "条件", "最小值", "典型值", "最大值", "单位"])
DIMENSIONS={
    "Voltage":("电压",("V",)),"Current":("电流",("A",)),"Power":("功率",("W",)),
    "Temperature":("温度",("K",)),"Frequency":("频率",("Hz",)),"Force":("力",("N",)),
    "Length":("长度",("m","mm")),"Diameter":("直径",("m","mm")),
    "Pressure":("压力",("Pa",)),"Mass":("质量",("kg",)),"Duration":("持续时间",("s",)),
    "Latency":("时延",("s",)),
    "Input voltage":("输入电压",("V",)),"Output voltage":("输出电压",("V",)),
    "Input current":("输入电流",("A",)),"Output current":("输出电流",("A",)),
    "Shaft diameter":("轴径",("m","mm")),"Beam diameter":("光束直径",("m","mm")),
    "Supply voltage":("供电电压",("V",)),"Supply current":("供电电流",("A",)),
}
DIM={k.casefold():units for key,(label,units) in DIMENSIONS.items() for k in (key,label)}
CONDITIONS={"steady":"稳态","startup":"启动","stall":"堵转","pulse":"脉冲","assembly":"装配",
            "idle":"待机","no_load":"空载","full_load":"满载"}
# Only compare explicit terms from the declared bilingual vocabulary.
# No stemming or normalization of names, identities, revisions, units or free text.
_TERMS={
    "property":{text.lower():term for term,(label,_) in DIMENSIONS.items() for text in (term,label)},
    "condition":{text:term for term,label in CONDITIONS.items() for text in (term,label)},
}


def concept(field,value):
    if field not in _TERMS or not isinstance(value,str):
        return value
    return _TERMS[field].get(value.lower() if value.isascii() else value,value)


def comparison_key(scope,row):
    return (scope["maker"],scope["model"],scope["revision"],row["category"],
            concept("property",row["property"]),concept("condition",row["condition"]))


BOUNDS = ("minimum", "typical", "maximum")
NUMBER = re.compile(r"-?(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,14})?")


def _declared(value):
    return material_name(value) and value.casefold() not in {
        "unknown", "unspecified", "tbd", "n/a", "none", "-", "—", "待定", "未知", "未指定", "无"}


def _cells(line):
    if "|" in line:
        return [c.strip() for c in line.removeprefix("|").removesuffix("|").split("|")]
    if "\t" in line:
        return [c.strip() for c in line.split("\t")]
    # Some text layers collapse column spaces. Only accept six explicit tokens.
    cells = re.split(r" {2,}", line)
    return cells if len(cells) == 6 else line.split()


def _positioned(entry):
    text = entry["quote"]
    runs = entry["runs"]
    return [text[r[0]:end].strip() for r, end in zip(runs, [s[0] for s in runs[1:]] + [len(text)])]


def _columns(entry, header):
    if "runs" not in header:
        return _cells(entry["quote"].strip()) if "runs" not in entry else []
    # Retain empty cells by x position. No nearest-neighbour or column shifts.
    axes = [r[1] for r in header["runs"]]
    runs = entry.get("runs", [])
    if not runs or runs[0][2] >= header["runs"][0][2] or any(r[1] not in axes for r in runs):
        return []
    result = [""] * 6
    for run, value in zip(runs, _positioned(entry)):
        result[axes.index(run[1])] = value
    return result


def _parse_page(rows):
    scope = defaultdict(list)
    for entry in rows:
        m = re.fullmatch(r"([^:：]+)[:：]\s*(.*)", entry["quote"].strip())
        if m and (key := SCOPES.get(m[1].strip().casefold())):
            scope[key].append((m[2], entry))
    fields, proof = {}, []
    for k in ("maker", "model", "revision"):
        if len(scope[k]) == 1:
            value, src = scope[k][0]
            if _declared(value) and len(src["quote"]) <= 320:
                fields[k] = value
                proof.append(src)
    section = heading = header = None
    previous = None
    for entry in rows:
        line = entry["quote"].strip()
        if not line:
            continue
        prior, previous = previous, entry
        folded = line.casefold()
        if folded in SECTIONS:
            section, heading, header = SECTIONS[folded], entry, None
            continue
        cells = _positioned(entry) if "runs" in entry else _cells(line)
        if [c.casefold() for c in cells] in HEADERS:
            # A previous table's classification never carries into another table.
            if prior is not heading:
                section = heading = None
            header = entry
            continue
        if heading and prior is heading:
            yield dict(**entry, status="unrecognized_header", scope=fields, category=section,
                       context=[*proof, heading])
            section = heading = None
        if not header or ("|" in line and re.fullmatch(r"[\s:|-]+", line) and "-" in line):
            continue
        data = dict(**entry, scope=fields, category=section, context=[*proof, heading, header])
        if (not heading or len(fields) != 3 or any(p["index"] > heading["index"] for p in proof)
                or any(len(p["quote"]) > 320 for p in (heading, header))):
            yield dict(data, status="missing_scope")
            continue
        if entry["locator"].get("table")!=header["locator"].get("table") or (
                "table" in entry["locator"] and (entry["locator"]["columns"]!=6 or header["locator"]["columns"]!=6)):
            yield dict(data,status="unparsed")
            continue
        cells = _columns(entry, header)
        if len(cells) != 6 or len(entry["quote"]) > 320:
            yield dict(data, status="unparsed")
            continue
        prop, condition, low, typical, high, unit = cells
        values = {k: v for k, v in zip(BOUNDS, (low, typical, high)) if v not in ("", "-", "—")}
        data.update(property=prop, condition=condition, unit=unit, values=values)
        if not _declared(prop) or not _declared(condition):
            status = "missing_context"
        elif unit not in UNITS:
            status = "unknown_unit"
        elif prop.casefold() in DIM and unit not in DIM[prop.casefold()]:
            status = "dimension_mismatch"
        elif not values or not all(NUMBER.fullmatch(v) for v in values.values()):
            status = "invalid_number"
        elif list(map(Decimal, values.values())) != sorted(map(Decimal, values.values())):
            status = "inverted_range"
        else:
            status = "parsed"
        yield dict(data, status=status)


def _read(w, state, source, sha256):
    binding = state["bindings"].get(source)
    require(binding and binding.get("snapshot") and binding["ext"] in (".txt", ".md", ".pdf", ".docx"),
            "sheet.snapshot", source)
    require(binding["sha256"] == sha256, "source.stale", source)
    from .documents import require_word_scope
    require_word_scope(state,source)
    pages = defaultdict(list)
    for idx, row in enumerate(w.source_rows(state["sources"][source])):
        entry = dict(index=idx, locator=row["locator"], quote=row["text"])
        if "runs" in row:
            entry["runs"] = row["runs"]
        loc=row["locator"]
        group=loc["section"] if binding["ext"]==".docx" else loc["page"]
        pages[group].append(entry)
    results, excluded = [], []
    for page, lines in pages.items():
        entries = list(_parse_page(lines))
        if not entries:
            excluded.append(page)
        results.extend(entries)
    conflicts = defaultdict(list)
    for row in results:
        if row.get("property") and len(row["scope"]) == 3:
            conflicts[comparison_key(row["scope"],row)].append(row)
    for group in conflicts.values():
        if len(group) > 1:
            for row in group:
                if row["status"] == "parsed":
                    row["status"] = "competing_rows"
    blank = sorted(i["detail"]["page"] for i in state["issues"].values()
                   if i["source"] == source and i["kind"] == "source.no_text")
    counts = Counter(r["status"] for r in results)
    return results, dict(source=source, sha256=sha256, counts=dict(counts), total=len(results),
                         pagesWithoutTable=[] if binding["ext"]==".docx" else excluded, pagesWithoutText=blank,
                         **(dict(sectionsWithoutTable=excluded) if binding["ext"]==".docx" else {}),
                         partial=bool(blank) or counts["parsed"] != len(results) or not results,
                         physicalApplicability="unknown")


def scan(w, base, source, sha256, offset=0, limit=12):
    require(w.roots is None and not w.frozen, "access.native", source)
    rev, state = w.read()
    require(base == rev, "edit.conflict", rev)
    require(offset >= 0 and 1 <= limit <= 40, "page.invalid", limit)
    rows, info = _read(w, state, source, sha256)
    entries = []
    for row in rows[offset:offset+limit]:
        entries.append(dict(row, quote=row["quote"][:320], truncated=len(row["quote"]) > 320,
                            context=[dict(e, quote=e["quote"][:320], truncated=len(e["quote"]) > 320)
                                     for e in row["context"] if e]))
    return dict(info, revision=rev, results=entries, offset=offset, more=offset+limit < len(rows))


def _names(row):
    scope = row["scope"]
    return (f"Model {scope['model']} | Maker {scope['maker']} | Document {scope['revision']}",
            f"{row['category']} | {row['property']} | {row['condition']}")


def _prepare(w, state, source, sha256):
    rows, info = _read(w, state, source, sha256)
    name = "sheet-" + (source if len(source) <= 84 else digest(source.encode())) + ".sysml"
    package = "Datasheet " + source
    groups = defaultdict(list)
    issues = []
    for row in rows:
        if row["status"] == "parsed":
            groups[_names(row)[0]].append(row)
        else:
            issues.append(dict(index=row["index"], locator=row["locator"], cause=row["status"]))
    require(groups, "sheet.no_usable_rows", info)
    require(len(rows) <= 512, "sheet.size", len(rows))
    lines = [f"package '{package}' {{"]
    anchors = []
    for model, group in groups.items():
        # Use namespaces so a document cannot add equipment to the engineering topology.
        lines.append(f"    package '{model}' {{")
        for row in group:
            scenario = _names(row)[1]
            lines.append(f"        package '{scenario}' {{")
            for bound, value in row["values"].items():
                unit = row["unit"]
                lines.append(f"            attribute '{bound}' : ISQ::{UNITS[unit]} = {value} [SI::{unit}];")
                path = "::".join((package, model, scenario, bound))
                anchors.append((path, row, bound))
            lines.append("        }")
        lines.append("    }")
    text = "\n".join(lines) + "\n}\n"
    info.update(file=name, fileHash=digest(text.encode()), attributes=len(anchors), skipped=issues[:12])
    return dict(file=name, sha256=None, text=text), (info, anchors, issues)


def _links(state, info, anchors):
    index = {e["path"]: e for e in state["items"].values() if e["file"] == info["file"]}
    for path, row, bound in anchors:
        attr = index.get(path)
        require(attr and attr["kind"] == "attribute" and not attr.get("anonymous"), "sheet.attribute", path)
        key = attr["id"]
        stamp = subject_stamp(state["items"], key)
        for part in [*row["context"], row]:
            yield dict(id=key, origin="datasheet", subject=stamp, status="quoted_not_verified",
                       fields=dict(bound=bound, value=row["values"][bound], unit=row["unit"],
                                   property=row["property"], condition=row["condition"],
                                   category=row["category"], **row["scope"]),
                       index=part["index"], locator=part["locator"], quote=part["quote"],
                       **({"runs": part["runs"]} if "runs" in part else {}))


def bind(state, prepared):
    info, anchors, issues = prepared
    binding = state["bindings"][info["source"]]
    require(binding["sha256"] == info["sha256"] and
            digest(state["native"][info["file"]].encode()) == info["fileHash"], "sheet.stale", info["file"])
    links = list(_links(state, info, anchors))
    binding["links"].extend(links)
    binding["generated"] = dict(sourceHash=info["sha256"], fileHash=info["fileHash"], file=info["file"])
    for issue in issues:
        record_issue(state, "sheet." + issue["cause"], info["source"], [], issue)
    return dict(info, citations=len(links))


def build(w, base, source, sha256, *, preview=True, token=None):
    from .native import patch
    require(w.roots is None and not w.frozen and (preview or not w.read_only), "access.native", source)
    _, state = w.read(base)
    edit, prepared = _prepare(w, state, source, sha256)
    require(not state["bindings"][source].get("generated")
            and edit["file"] not in state.get("native", {}), "sheet.already_exists", source)
    return patch(w, base, [edit], "Draft datasheet limits from " + source, preview=preview,
                 token=token, datasheet=prepared)


def _expression(path, *, document=False):
    # Paths come from regenerated, exact source anchors, never a user expression.
    parts = path.split("::")
    require(len(parts) == 4 and all(re.fullmatch(r"[\w .+()/#@%Ωµ=,·|-]+", p) for p in parts),
            "sheet.path", path)
    names = ["'" + p + "'" for p in parts]
    if document:
        return "::".join(names)
    return "::".join(names[:2]) + "." + ".".join(names[2:])


def _demand(w, state, key):
    item = state["items"].get(key)
    require(item and item["kind"] == "attribute", "sheet.demand", key)
    matches = [(doc, b, link) for doc, b in state["bindings"].items() for link in b["links"]
               if link["id"] == key and link.get("origin") == "materials"]
    require(len(matches) == 1, "sheet.demand_evidence", key)
    doc, binding, link = matches[0]
    generated = binding["generated"]
    require(generated["sourceHash"] == binding["sha256"] and generated["file"] == item["file"] and
            digest(state["native"][item["file"]].encode()) == generated["fileHash"] and
            subject_stamp(state["items"], key) == link["subject"], "sheet.demand_evidence", key)
    row = next(w.source_rows(state["sources"][doc], link["index"]))
    fields = json.loads(row["text"])
    require(row["locator"] == link["locator"] and link["quote"] in row["text"]
            and all(fields.get(k) == v for k, v in link["fields"].items())
            and item["name"] == fields["property"], "sheet.demand_evidence", key)
    return fields, dict(source=doc, sha256=binding["sha256"], index=link["index"],
                        locator=link["locator"], quote=link["quote"], id=key, path=item["path"],
                        fields={k: fields[k] for k in (*link["fields"], "role", "condition", "datasheet_sha256")
                                if k in fields})


def match_bounds(fields, prepared, report):
    """The single-demand probe and joint drafts must use identical applicability gates."""
    if fields.get("role") != "demand" or fields.get("quantity") != "1":
        report.update(reason="explicit_single_demand_required")
        return []
    return match_specification(fields, prepared, report)


def match_specification(fields, prepared, report):
    """Shared applicability gates once the caller validates the source role and cardinality."""
    info, anchors, issues = prepared
    sha256 = info["sha256"]

    def reject(**reason):
        report.update(reason)
        return []

    if fields.get("datasheet_sha256") != sha256:
        return reject(reason="unconfirmed_document")
    if not all(_declared(fields.get(k, "")) for k in ("condition", "manufacturer", "model", "property")):
        return reject(reason="missing_context")
    if info["partial"]:
        return reject(reason="incomplete_table", skipped=issues[:12], pagesWithoutText=info["pagesWithoutText"])
    candidates = [(path, row, bound) for path, row, bound in anchors
                  if row["scope"]["maker"] == fields["manufacturer"]
                  and row["scope"]["model"] == fields["model"] and row["property"] == fields["property"]]
    if not candidates:
        return reject(reason="no_matching_specification")
    records = {}
    for _, row, _ in candidates:
        if row["category"] != "operating":
            reason = "absolute_rating"
        elif row["condition"] != fields["condition"]:
            reason = "other_condition"
        elif set(row["values"]) == {"typical"}:
            reason = "typical_only"
        else:
            reason = "operating_bound"
        records[row["index"]] = dict(index=row["index"], locator=row["locator"], reason=reason,
                                     revision=row["scope"]["revision"], quote=row["quote"])
    report["investigation"] = dict(total=len(records), rows=list(records.values())[:12],
                                   truncated=len(records) > 12)
    applicable = [(p, r, b) for p, r, b in candidates
                  if records[r["index"]]["reason"] == "operating_bound" and b != "typical"]
    if not applicable:
        return reject(reason="no_operating_bound_for_condition")
    if len({r["index"] for _, r, _ in applicable}) != 1:
        return reject(reason="competing_revisions")
    row = applicable[0][1]
    report["limit"] = row
    if UNITS[row["unit"]] != UNITS[fields["unit"]]:
        return reject(reason="different_dimensions")
    return applicable


def expression(path, limit_path, bound):
    operator = ">=" if bound == "minimum" else "<="
    return _expression(path) + " " + operator + " " + _expression(limit_path, document=True)


def check(w, base, source, sha256, demand):
    """Only an explicitly pinned demand may be compared to recommended operating bounds."""
    from .native import patch
    require(w.roots is None and not w.frozen, "access.native", source)
    rev, state = w.read()
    require(rev == base, "edit.conflict", rev)
    fields, evidence = _demand(w, state, demand)
    edit, (info, anchors, issues) = _prepare(w, state, source, sha256)
    binding = state["bindings"][source]
    require(binding.get("generated") == dict(sourceHash=sha256, fileHash=info["fileHash"], file=info["file"])
            and state["native"].get(edit["file"]) == edit["text"], "sheet.stale", source)
    report = dict(revision=base, saved=False, physicalApplicability="unknown", source=source,
                  sha256=sha256, demand=evidence, status="undecided", rules=[])

    def finish(**result):
        with w.db() as db:
            head = db.execute("SELECT MAX(rev) FROM history").fetchone()[0]
        require(head == base, "edit.conflict", head)
        return dict(report, **result)

    applicable = match_bounds(fields, (info, anchors, issues), report)
    if not applicable:
        return finish()
    valid = {(link["id"], link["index"]): link for link in binding["links"]
             if link.get("origin") == "datasheet"}
    for link in _links(state, info, applicable):
        require(valid.get((link["id"], link["index"])) == link, "sheet.missing_evidence", link["id"])
    name = "OperatingCheck_" + digest((sha256 + demand).encode())[:20]
    file = name + ".sysml"
    expressions = {}
    lines = ["package " + name + " {"]
    for path, _, bound in applicable:
        expr = expression(evidence["path"], path, bound)
        expressions[bound] = expr
        lines.append("    assert constraint " + bound + " { " + expr + " }")
    text = "\n".join(lines) + "\n}\n"
    plan = patch(w, base, [dict(file=file, sha256=None, text=text)], "Check documented operating bounds")
    rules = [r for r in plan["checks"]["verification"]["rules"] if r["file"] == file]
    require(Counter(r["name"] for r in rules) == Counter(expressions.keys()), "sheet.verdict", file)
    statuses = {r["status"] for r in rules}
    status = "violated" if "violated" in statuses else "undecided" if "undecided" in statuses else "satisfied"
    return finish(status=status, rules=rules, expressions=expressions, previewHash=plan["checks"]["modelHash"],
                  coverage=sorted(expressions), basis="documented_operating_bounds")
