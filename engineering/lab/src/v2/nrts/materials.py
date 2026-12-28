"""Generate scoped SysML draft usages from attached material schedules, never a physical assembly."""
from collections import defaultdict
import json

from .kernel import UNITS, digest, packed, require
from .sources import material_name
from .store import subject_stamp


def _prepare(w, state, source, sha256, *, recheck=False):
    binding = state["bindings"].get(source)
    require(binding and binding.get("snapshot") and binding["ext"] in (".csv", ".xlsx"),
            "materials.snapshot", source)
    require(binding["sha256"] == sha256, "source.stale", source)
    filename = source if len(source) <= 84 else digest(source.encode())
    name = "materials-" + filename + ".sysml"
    package = "Materials " + source
    prior = binding.get("generated")
    old = state.get("native", {}).get(name)
    if recheck:
        require(prior and prior["sourceHash"] == sha256, "materials.source_changed", source)
    if prior:
        require(old is not None and digest(old.encode()) == prior["fileHash"],
                "materials.local_edits", name)
        require(recheck or prior["sourceHash"] != sha256, "materials.already_applied", name)
    else:
        require(old is None, "materials.file_exists", name)
        require(not any(e["path"] == package for e in state["items"].values()),
                "materials.package_exists", package)

    groups = defaultdict(list)
    rejected, unresolved = [], []
    attributes = unknown_quantities = 0
    for idx, record in enumerate(w.source_rows(state["sources"][source])):
        row = json.loads(record["text"])
        key = tuple(row.get(k, "") for k in ("board", "version", "ref"))
        groups[key].append((idx, record, row))

    lines = [f"package '{package}' {{"]
    definitions, boards, anchors = set(), defaultdict(list), []
    for (board, version, ref), rows in sorted(groups.items()):
        if len(rows) != 1 or rows[0][1].get("invalid"):
            rejected.extend(dict(index=i, locator=r["locator"],
                                 cause="invalid_row" if r.get("invalid") else "identity.duplicate")
                            for i, r, _ in rows)
            continue
        idx, record, row = rows[0]
        model, maker = row["model"], row.get("manufacturer", "")
        qty = row.get("quantity", "")
        require(all(material_name(v) for v in (board, ref, model))
                and all(not v or material_name(v) for v in (maker, version))
                and (not qty or qty.isascii() and qty.isdigit() and 1 <= int(qty) <= 1000000),
                "materials.invalid", idx)
        scope = "Board " + board + (" | Version " + version if version else "")
        typ = "Model " + model + (" | Maker " + maker if maker else "")
        definitions.add(typ)
        # Omitting multiplicity can yield a scalar verdict for a nested item in
        # the pinned evaluator. Unknown amounts must stay explicitly unbounded.
        multiplicity = f"[{int(qty)}]" if qty else "[0..*]"
        if not qty:
            unknown_quantities += 1
        declaration = f"        part '{ref}'{multiplicity} : '{typ}'"
        fields = [([scope], "board"), ([typ], "model"), ([scope, ref], "ref")]
        if record.get("unresolvedProperty"):
            unresolved.append(dict(index=idx, locator=record["locator"], cause="materials.property_unknown"))
        elif row.get("property"):
            prop, value, unit = row["property"], row["value"], row["unit"]
            require(material_name(prop) and unit in UNITS, "materials.property_unknown", idx)
            declaration += (" {\n" + f"            attribute '{prop}' : ISQ::{UNITS[unit]} = {value} [SI::{unit}];"
                            + "\n        }")
            fields.append(([scope, ref, prop], "value"))
            attributes += 1
        boards[scope].append(declaration if declaration.endswith("}") else declaration + ";")
        for path, field in fields:
            quote = packed(field) + ":" + packed(row[field])
            require(quote in record["text"][:2400] and len(quote) <= 320, "materials.quote", idx)
            context = {k: row[k] for k in ("board", "version", "ref", "model", "manufacturer",
                                            "quantity", "property", "value", "unit") if row.get(k)}
            anchors.append(dict(path="::".join([package] + path), locator=record["locator"], fields=context,
                                index=idx, quote=quote,
                                definition=package + "::" + typ if field == "ref" else None))
    require(boards, "materials.no_usable_rows", dict(skipped=len(rejected), samples=rejected[:12]))
    # Never replace a previous good draft with a partial table on refresh.
    require(not prior or not (rejected or unresolved or unknown_quantities),
            "materials.partial_refresh", len(rejected) + len(unresolved) + unknown_quantities)
    lines.extend(f"    part def '{typ}';" for typ in sorted(definitions))
    for scope, uses in boards.items():
        # One logical table scope per (board, version), not a count of physical boards.
        lines.extend([f"    part '{scope}'[1] {{", *uses, "    }"])
    lines.append("}")
    text = "\n".join(lines) + "\n"
    info = dict(source=source, sha256=sha256, file=name, fileHash=digest(text.encode()),
                definitions=len(definitions), scopes=len(boards), usages=sum(map(len, boards.values())),
                attributes=attributes, skipped=len(rejected), unresolvedProperties=len(unresolved),
                unknownQuantities=unknown_quantities,
                samples=(rejected + unresolved)[:12], partial=bool(rejected or unresolved or unknown_quantities))
    return dict(file=name, sha256=prior["fileHash"] if prior else None, text=text), info, anchors


def _citations(state, prepared):
    """Resolve only exact declarations in the checked native index."""
    info, anchors = prepared
    binding = state["bindings"][info["source"]]
    name = info["file"]
    require(binding["sha256"] == info["sha256"] and digest(state["native"][name].encode()) == info["fileHash"],
            "materials.stale", name)
    items = state["items"]
    index = {e["path"]: e for e in items.values() if e["file"] == name}
    stamps = {}
    for anchor in anchors:
        element = index.get(anchor["path"])
        require(element and element["kind"] in ("part", "part_def", "attribute") and not element.get("anonymous"),
                "materials.unresolved", anchor["path"])
        if anchor["definition"]:
            target = index.get(anchor["definition"])
            require(target and target["kind"] == "part_def" and element.get("definition") == target["id"],
                    "materials.type", anchor["path"])
        key = element["id"]
        if key not in stamps:
            stamps[key] = subject_stamp(items, key)
        yield dict(id=key, locator=anchor["locator"], index=anchor["index"],
                   quote=anchor["quote"], fields=anchor["fields"], origin="materials",
                   status="quoted_not_verified", subject=stamps[key])


def bind(state, prepared):
    info, anchors = prepared
    binding = state["bindings"][info["source"]]
    name = info["file"]
    binding["links"].extend(_citations(state, prepared))
    binding["generated"] = dict(sourceHash=info["sha256"], fileHash=info["fileHash"], file=name)
    return dict(info, citations=len(anchors))


def build(w, base, source, sha256, *, preview=True, token=None):
    from .native import patch
    require(w.roots is None and not w.frozen and (preview or not w.read_only), "access.native", source)
    _, state = w.read(base)
    edit, info, anchors = _prepare(w, state, source, sha256)
    return patch(w, base, [edit], "Derive material draft from " + source, preview=preview,
                 token=token, materials=(info, anchors))


def compare(w, base, left, left_sha256, right, right_sha256, offset=0, limit=12):
    """Read-only candidates for investigation. Equal row keys are not object identity."""
    rev, state = w.read()
    require(rev == base, "edit.conflict", rev)
    require(left != right and offset >= 0 and 1 <= limit <= 40, "materials.compare", limit)
    groups = defaultdict(lambda: [defaultdict(list), defaultdict(list)])
    ignored = [0, 0]
    for side, (doc, sha) in enumerate(((left, left_sha256), (right, right_sha256))):
        b = state["bindings"].get(doc)
        require(b and b.get("snapshot") and b["ext"] in (".csv", ".xlsx"), "materials.snapshot", doc)
        require(b["sha256"] == sha, "source.stale", doc)
        for index, record in enumerate(w.source_rows(state["sources"][doc])):
            row = json.loads(record["text"])
            if not row.get("board") or not row.get("ref"):
                ignored[side] += 1
                continue
            token = row["board"], row["ref"]
            groups[token][side][row.get("version", "")].append(dict(
                index=index, locator=record["locator"], invalid=bool(record.get("invalid")),
                unresolved=bool(record.get("unresolvedProperty")),
                fields={k: row.get(k, "")[:110] for k in
                        ("model", "manufacturer", "quantity", "property", "value", "unit")}))

    result, counts = [], defaultdict(int)
    total = 0
    for (board, ref), (a, b) in sorted(groups.items()):
        for version in sorted(a.keys() | b.keys()):
            x, y = a.get(version, []), b.get(version, [])
            differences = []
            if len(x) > 1 or len(y) > 1:
                status = "duplicate"
            elif any(r["invalid"] for r in x + y):
                status = "invalid"
            elif not a or not b:
                status = "unpaired"
            elif not version or (not x and "" in a) or (not y and "" in b):
                status = "unknown_version"
            elif not x or not y:
                status = "different_version"
            else:
                first, second = x[0]["fields"], y[0]["fields"]
                differences = [k for k in first if first[k] != second[k]]
                if differences:
                    status = "fields_differ"
                elif x[0]["unresolved"] or y[0]["unresolved"]:
                    status = "unresolved_property"
                else:
                    status = "same_fields"
            counts[status] += 1
            if offset <= total < offset + limit:
                result.append(dict(board=board[:110], ref=ref[:110], version=version[:110], status=status,
                                   differences=differences, left=x[:4], right=y[:4],
                                   truncated=len(x) > 4 or len(y) > 4))
            total += 1
    return dict(revision=rev, sources=[left, right], hashes=[left_sha256, right_sha256], total=total,
                missingKeys=ignored, counts=dict(counts), results=result, identityVerified=False)


def recheck(w, base, source, sha256, *, preview=True):
    """Host action. Re-read original rows and restore only identical generated citations."""
    require(not w.read_only and w.roots is None and not w.frozen, "access.recheck", source)

    def change(state, before, rev):
        require(rev == base, "edit.conflict", rev)
        _, info, anchors = _prepare(w, state, source, sha256, recheck=True)
        links = state["bindings"][source]["links"]
        candidates = {}
        for link in _citations(state, (info, anchors)):
            key = (link["id"], packed(link["locator"]), digest(link["quote"].encode()), link["subject"])
            require(key not in candidates, "materials.ambiguous", link["id"])
            candidates[key] = link
        recovered = []
        for issue_id, issue in list(state["issues"].items()):
            detail = issue["detail"]
            if (issue["kind"] != "source.subject_changed" or issue["source"] != source
                    or detail.get("origin") != "materials" or detail.get("previous") != sha256
                    or len(issue["targets"]) != 1):
                continue
            key = (issue["targets"][0], packed(detail["locator"]), detail["quote_hash"], detail["subject"])
            if key in candidates:
                link = candidates.pop(key)
                if link not in links:
                    links.append(link)
                del state["issues"][issue_id]
                recovered.append(issue_id)
        return dict(source=source, sha256=sha256, recovered=len(recovered),
                    issueIds=recovered[:40], truncated=len(recovered) > 40)

    return w.transact(base, "Re-read material rows " + source, change, preview=preview)
