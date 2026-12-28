"""Trusted host imports data. Agents see only imported snapshots, never arbitrary paths."""

import csv
import io
import json
import re
import sys
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path

from .kernel import KEY, UNITS, digest, packed, require
from .store import element, native_workspace, record_issue, row_count, subject_stamp

MAX = 24 * 1024 * 1024


def ident(*keys):
    return "e" + digest(packed(keys).encode())[:20]


def label(prefix, name, key):
    return prefix + "_" + re.sub("[^a-zA-Z0-9_]", "_", name)[:36] + "_" + key[-10:]


def guard_archive(data, expanded=MAX * 4):
    with zipfile.ZipFile(io.BytesIO(data)) as file:
        require(
            len(file.infolist()) < 10000 and sum(i.file_size for i in file.infolist()) <= expanded,
            "source.archive_limit",
            "uncompressed bytes or members",
        )


def tabular(data, ext):
    if ext == ".csv":
        return [("CSV", list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""))))]
    from openpyxl import load_workbook

    guard_archive(data)
    wb = load_workbook(io.BytesIO(data), data_only=False, read_only=True, keep_links=False)
    try:
        require(len(wb.worksheets) <= 32, "source.sheets", len(wb.worksheets))
        sheets = []
        for ws in wb:
            require(
                (ws.max_row or 1) <= 20000 and (ws.max_column or 1) <= 100, "source.sheet_size", ws.title
            )
            rows = []
            for row in ws.values:
                require(len(rows) < 20000 and len(row) <= 100, "source.sheet_size", ws.title)
                rows.append(["" if c is None else str(c) for c in row])
            sheets.append((ws.title, rows))
        return sheets
    finally:
        wb.close()


def material_name(value):
    # Never interpolate syntax or escape sequences from a document.
    return bool(re.fullmatch(r"[\w .+()/#@%Ωµ=,·-]{1,110}", value)) and not value.startswith("=")


def load_bom(data, ext, doc, *, snapshot=False, headings=None):
    objects, links, issues, rows = {}, {}, [], []
    # The producer must provide scope and reference. Never infer identity by fuzzy matching.
    uses = defaultdict(list)
    for sheet, table in tabular(data, ext):
        if headings is not None and table:
            require(sheet not in headings, "schedule.snapshot", "duplicate sheet")
            headings[sheet]=list(table[0])
        if snapshot:
            from .schedule import extract
            structured = extract(sheet, table)
            if structured is not None:
                entries, problems = structured
                rows.extend(entries)
                issues.extend(problems)
                continue
        header = [v.strip().casefold() for v in table[0]] if table else []
        if snapshot and ext==".xlsx" and table and not {"board","ref","model"}.intersection(header):
            # Ordinary worksheets remain literal row evidence. No inferred keys,
            # identities or formal engineering declarations. Never execute formulas.
            for n,cells in enumerate(table,1):
                if any(cells):
                    rows.append(dict(locator=dict(sheet=sheet,row=n), text="\t".join(cells),
                                     representation="worksheet"))
            continue
        require(
            len(header) == len(set(header)) and {"board", "ref", "model"} <= set(header),
            "source.columns",
            "Expected board,ref,model[,version,quantity]",
        )
        for n, cells in enumerate(table[1:], 2):
            if not any(cells):
                continue
            locator = dict(sheet=sheet, row=n)
            row = {k: v.strip() for k, v in zip(header, cells)}
            scope, ref, model = (row.get(k, "") for k in ("board", "ref", "model"))
            version = row.get("version", "")
            qty = row.get("quantity") or "1"
            rows.append(dict(locator=locator, text=packed(row)))
            if (
                (snapshot and (len(cells) > len(header) or any(
                    v and not material_name(v) for v in (scope, ref, model, version, row.get("manufacturer")))))
                or not all((scope, ref, model))
                or not qty.isascii()
                or not qty.isdigit()
                or len(qty) > 7
                or not 1 <= int(qty) <= 1000000
                or any(v.startswith("=") or len(v) > 110 for v in row.values())
            ):
                if snapshot:
                    rows[-1]["invalid"] = True
                issues.append(("invalid_row", [], locator))
                continue
            if snapshot and not row.get("quantity"):
                issues.append(("materials.quantity_unknown", [], locator))
            if snapshot and any(row.get(k) for k in ("property", "value", "unit")):
                prop, value, unit = (row.get(k, "") for k in ("property", "value", "unit"))
                if (not material_name(prop) or unit not in UNITS
                        or not re.fullmatch(r"-?(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,14})?", value)):
                    rows[-1]["unresolvedProperty"] = True
                    issues.append(("materials.property_unknown", [], locator))
            uses[(scope, version, ref)].append((model, int(qty), locator))
    for (scope, version, ref), group in uses.items():
        if snapshot:
            if len(group) > 1:
                issues.append(("identity.duplicate", [], dict(board=scope, version=version, ref=ref,
                                                               locations=[r[2] for r in group])))
            continue
        board = ident(doc, "board", scope, version)
        use = ident(doc, "usage", scope, version, ref)
        objects[board] = element(
            dict(
                id=board,
                kind="part",
                name=label("Board", scope, board),
                note=(scope + " " + version).strip(),
            )
        )
        links.setdefault(board, group[0][2])
        if len(group) > 1:
            issues.append(
                ("identity.duplicate", [board], dict(ref=ref, locations=[r[2] for r in group]))
            )
            continue
        model, quantity, location = group[0]
        definition = ident(doc, "definition", model)
        objects[definition] = element(
            dict(id=definition, kind="part_def", name=label("Type", model, definition), note=model)
        )
        objects[use] = element(
            dict(
                id=use,
                kind="part",
                name=label("Ref", ref, use),
                note=ref,
                owner=board,
                definition=definition,
                quantity=quantity,
            )
        )
        links[definition] = links[use] = location
    return objects, links, issues, rows


def native_reader():
    legacy = str(Path(__file__).resolve().parents[2] / "智能体")
    if legacy not in sys.path:
        sys.path.insert(0, legacy)
    import native_facts
    return native_facts


def _design_snapshot(data, doc, large):
    guard_archive(data, 240 * 1024**2 if large else MAX * 4)
    return native_reader().parse_with_members(data, "local", doc)


def parse_design(data, doc, large=False):
    return _design_snapshot(data, doc, large)[0]


def load_design(data, doc, large=False, *, snapshot=False):
    from .board_view import _member_labels
    package, members = _design_snapshot(data, doc, large)
    labels = _member_labels(members) if snapshot else {}
    del members
    entities = {e["id"]: e for e in package["entities"]}
    parents = {
        f["subjectRef"]: f["objectRef"]
        for f in package["facts"]
        if f["predicate"] == "nativeMemberParent" and f["validationStatus"] == "verified"
    }
    stable = {k: ident(doc, e["kind"], e["nativeKey"]) for k, e in entities.items()}
    objects, links, issues, rows = {}, {}, [], []
    for k, e in entities.items():
        loc = {
            "member": e["source"]["archiveMember"],
            "line": e["source"].get("recordLine"),
            "nativeKey": e["nativeKey"],
            "entity": k,
        }
        row = dict(locator=loc, text=packed(e))
        if e["kind"] == "Component" and tuple(e["nativeKey"]) in labels:
            row["display"] = labels[tuple(e["nativeKey"])]
        rows.append(row)
        if snapshot or e["kind"] not in ("Board", "NativeDesignMember", "Component"):
            continue
        target = stable[k]
        prefix = e.get("nativeKind", "Component")
        text = e.get("title") or e.get("designator") or ""
        parent = stable.get(parents.get(k, e.get("nativeMemberRef")))
        links[target] = loc
        objects[target] = element(
            dict(id=target, name=label(prefix, text, target), kind="part", owner=parent, note=text[:300])
        )
    for f in package["facts"]:
        rows.append(dict(locator={"fact": f["factId"]}, text=packed(f)))
    for issue in package["issues"]:
        k = stable.get(issue.get("memberRef"))
        issues.append((issue["code"], [k] if k in objects else [], dict(record=issue["recordKey"])))
    return objects, links, issues, rows


def _page_text(page):
    """Keep literal lines unchanged. Add coordinates only for exact aligned text runs."""
    from math import isfinite
    fragments = []
    overflow = False

    def visit(text, cm, tm, font, size):
        nonlocal overflow
        if not text or overflow:
            return
        if len(fragments) >= 30000:
            overflow = True
            return
        position = None
        if (cm[:4] == tm[:4] == [1, 0, 0, 1] and not page.rotation
                and all(isfinite(n) and abs(n) < 1e6 for n in (*cm[4:], *tm[4:]))):
            position = (cm[4] + tm[4], cm[5] + tm[5])
        fragments.append((text, position))

    raw = page.extract_text(visitor_text=visit) or ""
    if overflow or "".join(t for t, _ in fragments) != raw or raw.splitlines() != raw.rstrip("\n").split("\n"):
        return raw, {}
    columns, runs, line, offset = {}, [], 1, 0
    for text, pos in [*fragments, ("\n", None)]:
        for i, part in enumerate(text.split("\n")):
            if i:
                if len(runs) > 1:
                    # Never guess missing cells by distributing a flat string.
                    columns[line] = []
                    if (len(runs) <= 6 and offset <= 320 and all(p for _, p in runs)
                            and len({p[1] for _, p in runs}) == 1
                            and all(a[1][0] < b[1][0] for a, b in zip(runs, runs[1:]))):
                        columns[line] = [[start, *p] for start, p in runs]
                runs, line, offset = [], line + 1, 0
            if part.strip():
                runs.append((offset, pos if i == 0 else None))
            offset += len(part)
    return raw, columns


def decode_text(data):
    """Keep byte identity. Do not silently replace undecodable or binary bytes."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "utf-16"
    try:
        return data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        if b"\x00" in data or data.startswith(b"\xef\xbb\xbf"):
            raise
        text = data.decode("gb18030")
        if (text.encode("gb18030") != data or not re.search(r"[\u3400-\u9fff]",text)
                or any(ord(c)<32 and c not in "\r\n\t" for c in text)):
            raise
        return text, "gb18030"


def load_text(data, ext, *, snapshot=False):
    encoding=None
    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        require(
            not reader.is_encrypted and len(reader.pages) <= 500, "source.pdf", "encrypted or oversized"
        )
        pages = [_page_text(p) if snapshot else (p.extract_text() or "", {}) for p in reader.pages]
    else:
        text,encoding=decode_text(data)
        pages = [(text, {})]
    rows = []
    issues = []
    for p, (text, columns) in enumerate(pages, 1):
        if not text.strip():
            issues.append(("source.no_text", [], {"page": p}))
        for n, line in enumerate(text.splitlines(), 1):
            rows.append(dict(locator=dict(page=p, line=n), text=line))
            if encoding and encoding!="utf-8":
                rows[-1]["locator"]["encoding"]=encoding
            if n in columns:
                rows[-1]["runs"] = columns[n]
    if snapshot and ext==".md":
        from .registers import attach
        attach(rows,issues,ext)
    return {}, {}, issues, rows


def ingest(w, base, doc, file, *, large_design=False, snapshot=False, preview=False,
           expected_sha=None, new_only=False):
    require(not w.read_only and w.roots is None and not w.frozen, "access.ingest", "trusted host only")
    require(re.fullmatch(KEY, doc), "source.id", doc)
    file = Path(file)
    ext = file.suffix.lower()
    require(not large_design or ext in (".epro", ".epro2"), "source.large_design_only", ext)
    cap = 40 * 1024**2 if large_design else MAX
    require(file.is_file() and file.stat().st_size <= cap, "source.size", cap)
    data = file.read_bytes()
    require(len(data) <= cap, "source.size", cap)
    sha = digest(data)
    require(expected_sha is None or sha == expected_sha, "source.stale", doc)
    rev, s = w.read()
    if new_only:
        require(doc not in s["bindings"], "library.exists", doc)
        require(not any(b.get("sha256") == sha for b in s["bindings"].values()),
                "library.duplicate_source", doc)
    prev = s["bindings"].get(doc)
    require(not prev or prev["ext"] == ext, "source.format_changed", doc)
    require(base == rev, "edit.conflict", rev)
    snapshot = snapshot or native_workspace(s)
    if snapshot:
        require("native" in s or not (s["items"] or s["retired"]), "native.separate_workspace", rev)
        require(not prev or not prev.get("baseline"), "native.source_mode", doc)
        require(ext != ".sysml", "native.use_native_load", doc)
    if prev and prev["sha256"] == sha:

        def unchanged(state, _, current):
            require(base == current, "edit.conflict", current)
            return dict(source=doc, sha256=sha, unchanged=True)

        return w.transact(base, "Import " + doc, unchanged, preview=preview)
    change, blocks, _, _ = prepare_import(base, doc, data, ext, large_design, snapshot)
    return w.transact(base, "Import " + doc, change, blocks=blocks, preview=preview)


def _source_blocks(rows, max_bytes):
    """Bound both bytes and outstanding jobs. Hash and assemble blocks in source order."""
    blocks = {}
    descriptor = dict(size=256, count=len(rows), blocks=[])
    total = 0

    def chunks():
        nonlocal total
        for pos in range(0, len(rows), descriptor["size"]):
            chunk = packed(rows[pos : pos + descriptor["size"]]).encode()
            total += len(chunk)
            require(total <= max_bytes, "source.too_large", "record bytes")
            yield chunk

    def accept(block):
        h = digest(block)
        blocks[h] = block
        descriptor["blocks"].append(h)

    if len(rows) < 4096:
        for chunk in chunks():
            accept(zlib.compress(chunk, 3))
    else:
        # Only immutable, already validated bytes leave the preparing thread.
        # No worker has a workspace, source path, ticket or database connection.
        from concurrent.futures import ThreadPoolExecutor
        from collections import deque
        queue = deque()
        pending = 0
        capacity = 8 * 1024**2
        with ThreadPoolExecutor(max_workers=3, thread_name_prefix="nrts-block") as pool:
            for chunk in chunks():
                size = len(chunk)
                while queue and (len(queue) >= 4 or pending + size > capacity):
                    count, work = queue.popleft()
                    pending -= count
                    accept(work.result())
                if size > capacity:
                    accept(zlib.compress(chunk, 3))
                else:
                    queue.append((size, pool.submit(zlib.compress, chunk, 3)))
                    pending += size
            for _, work in queue:
                accept(work.result())
    return descriptor, blocks


def prepare_import(base, doc, data, ext, large_design, snapshot):
    """Side-effect free parsing shared by individual import and atomic folder ingestion."""
    require(re.fullmatch(KEY, doc), "source.id", doc)
    require(not large_design or ext in (".epro", ".epro2"), "source.large_design_only", ext)
    require(len(data) <= (40 * 1024**2 if large_design else MAX), "source.size", doc)
    sha = digest(data)
    if ext == ".sysml":
        require(not snapshot, "native.use_native_load", doc)
        from .interchange import import_model

        parsed = import_model(data.decode("utf-8-sig"), doc)
    elif ext in (".epro", ".epro2"):
        parsed = load_design(data, doc, large_design, snapshot=snapshot)
    elif snapshot and ext in (".json", ".pptx", ".docx"):
        from .documents import json_document, slides, word
        parsed = {".docx":word, ".pptx":slides, ".json":json_document}[ext](data)
    elif ext in (".csv", ".xlsx"):
        parsed = load_bom(data, ext, doc, snapshot=snapshot)
    else:
        require(ext in (".pdf", ".txt", ".md"), "source.unsupported", ext)
        parsed = load_text(data, ext, snapshot=snapshot)
    objects, links, issues, rows = parsed
    witness=None
    if snapshot and ext in (".epro",".epro2"):
        from .archive_witness import contents
        witness=contents(data)
    max_items, max_rows, max_bytes = (
        (20000, 400000, 512 * 1024**2) if large_design else (5000, 50000, MAX * 2)
    )
    require(
        len(objects) <= max_items and len(rows) <= max_rows,
        "source.too_large",
        dict(mapped=len(objects), records=len(rows)),
    )
    descriptor, blocks = _source_blocks(rows, max_bytes)

    def change(state, _, rev):
        require(base == rev, "edit.conflict", rev)
        existing = state["bindings"].get(doc, {})
        if existing.get("sha256") == sha:
            return dict(source=doc, sha256=sha, unchanged=True)
        current = state["items"]
        was = existing.get("baseline", {})
        # Persistent evidence loss cannot disappear on a later, unrelated document revision.
        state["issues"] = {
            k: i
            for k, i in state["issues"].items()
            if i["source"] != doc
            or i["kind"] in ("source.changed", "source.subject_changed")
            or (i["kind"] == "source.removed" and not set(i["targets"]) & objects.keys())
        }
        for k in was.keys() - objects.keys():
            if k in current:
                record_issue(state, "source.removed", doc, [k], dict(previous=existing["sha256"]))
        for k, obj in objects.items():
            old = was.get(k)
            if k in state["retired"]:
                record_issue(state, "source.retired", doc, [k], links[k])
            elif k not in current or current[k] == old:
                current[k] = obj
            elif current[k] != obj:
                record_issue(state, "manual_override", doc, [k], dict(incoming=obj, locator=links[k]))
        for code, targets, detail in issues:
            record_issue(state, code, doc, targets, detail)
        # Annotation links are tied to an exact document hash, not the last text seen.
        for citation in existing.get("links", []):
            if "quote" in citation:
                record_issue(
                    state,
                    "source.changed",
                    doc,
                    [citation["id"]],
                    dict(
                        previous=existing["sha256"],
                        locator=citation["locator"],
                        quote_hash=digest(citation["quote"].encode()),
                        **(dict(origin=citation["origin"], priorRevision=rev, linkHash=digest(packed(citation).encode()))
                           if citation.get("origin") in ("materials", "datasheet", "layout_schedule") else
                           dict(origin="schedule",group=citation["group"])
                           if citation.get("origin")=="schedule" else {}),
                    ),
                )
        # Schedule evidence depends on both source snapshots. Never let the
        # unchanged table continue to type a component after the layout changed.
        if existing:
            if state.get("assemblies"):
                from .assembly import invalidate
                invalidate(state,doc,existing)
            for other, bound in state["bindings"].items():
                dependent = [link for link in bound["links"] if link.get("origin") == "layout_schedule"
                             and link["designSource"] == doc]
                if not dependent:
                    continue
                for link in dependent:
                    record_issue(state, "source.changed", doc, [link["id"]],
                                 dict(previous=existing["sha256"], schedule=other, locator=link["locator"],
                                      quote_hash=digest(link["quote"].encode()), origin="layout_schedule"))
                bound["links"] = [link for link in bound["links"]
                                  if not (link.get("origin") == "layout_schedule" and link["designSource"] == doc)]
        state["bindings"][doc] = dict(
            sha256=sha,
            ext=ext,
            baseline=objects,
            links=[dict(id=k, locator=v) for k, v in links.items()],
        )
        if snapshot:
            state["bindings"][doc]["snapshot"] = True
            if witness:
                state["bindings"][doc]["designContents"]=witness
            sheets = sorted({row["table"] for row in rows if "table" in row})
            if sheets:
                state["bindings"][doc]["schedules"] = sheets
            for key in ("inbox", "inboxPath"):
                if key in existing:
                    state["bindings"][doc][key] = existing[key]
            if "generated" in existing:
                state["bindings"][doc]["generated"] = existing["generated"]
            if "operating" in existing:
                state["bindings"][doc]["operating"] = existing["operating"]
        state["sources"][doc] = descriptor
        return dict(source=doc, sha256=sha, extracted=descriptor["count"], mapped=len(objects))

    return change, blocks, descriptor, len(issues)


def search(w, source, keyword="", offset=0, limit=12):
    rev, s = w.read()
    require(source in s["sources"], "source.unknown", source)
    require(0 <= offset and 1 <= limit <= 40, "page.invalid", limit)
    page = []
    total = 0
    for n, row in enumerate(w.source_rows(s["sources"][source])):
        if keyword.casefold() in row["text"].casefold():
            if offset <= total < offset + limit:
                page.append(
                    dict(
                        index=n,
                        **{**row, "text": row["text"][:2400], "truncated": len(row["text"]) > 2400},
                    )
                )
            total += 1
    return dict(
        revision=rev, source=source, sha256=s["bindings"][source]["sha256"], total=total, results=page
    )


def layout_record(w, state, doc, key):
    """Resolve a generated part to one direct parsed record, never a user quote or a contact."""
    item = state["items"].get(key)
    links = [t for t in state["bindings"][doc]["links"] if t["id"] == key and
             t.get("origin") == "layout" and "entity" in t["locator"]]
    require(item and item["kind"] == "part" and len(links) == 1, "source.no_native_binding", key)
    link, = links
    require(link["subject"] == subject_stamp(state["items"], key), "layout.missing_evidence", key)
    row = next(w.source_rows(state["sources"][doc], link["index"]))
    data = json.loads(row["text"])
    require(data["id"] == link["locator"]["entity"] == link["record"] and data["kind"] == link["role"]
            and link["quote"] in row["text"] and row["locator"] == link["locator"],
            "layout.missing_evidence", key)
    return data


def design_trace(w, key, offset=0, limit=12):
    rev, s = w.read()
    require(0 <= offset and 1 <= limit <= 40, "page.invalid", limit)
    require(key in s["items"], "element.unknown", key)
    matches = [
        (doc, b, t)
        for doc, b in s["bindings"].items()
        if b["ext"] in (".epro", ".epro2")
        for t in b["links"]
        if t["id"] == key and "entity" in t["locator"] and
        ("quote" not in t or t.get("origin") == "layout" and s["items"][key]["kind"] == "part")
    ]
    require(len(matches) == 1, "source.no_native_binding", key)
    doc, b, t = matches[0]
    native = t["locator"]["entity"]
    if t.get("origin") == "layout":
        layout_record(w, s, doc, key)
        return dict(_design_rows(w, s, rev, doc, native, offset, limit),
                    matches_imported_element=False, binding="generated_layout",
                    recordMatched=True, status="quoted_not_verified")
    return dict(_design_rows(w, s, rev, doc, native, offset, limit),
                matches_imported_element=b["baseline"].get(key) == s["items"][key])


def design_records(w, base, doc, sha256, native, offset=0, limit=12):
    rev, s = w.read()
    require(base == rev, "edit.conflict", rev)
    b = s["bindings"].get(doc)
    require(b and b["ext"] in (".epro", ".epro2"), "source.design", doc)
    require(b["sha256"] == sha256, "source.stale", doc)
    require(0 < len(native) <= 512 and offset >= 0 and 1 <= limit <= 40, "page.invalid", limit)
    return _design_rows(w, s, rev, doc, native, offset, limit)


def _design_rows(w, s, rev, doc, native, offset, limit):
    b = s["bindings"][doc]
    results = []
    total = 0
    for index, row in enumerate(w.source_rows(s["sources"][doc])):
        if native not in row["text"]:
            continue
        value = json.loads(row["text"])
        if native not in (value.get("subjectRef"), value.get("objectRef"), value.get("id")):
            continue
        if offset <= total < offset + limit:
            results.append(dict(index=index, locator=row["locator"], record=value))
        total += 1
    return dict(
        revision=rev,
        source=doc,
        sha256=b["sha256"],
        entity=native,
        total=total,
        results=results,
    )


def annotate(w, base, key, source, sha, index, quote, reason, *, review=None):
    def change(s, before, rev):
        require(base == rev, "edit.conflict", rev)
        require(key in s["items"], "element.unknown", key)
        require(not s["items"][key].get("anonymous") and not s["items"][key].get("projectionOnly"),
                "native.named_subject_required", key)
        require(not w.frozen and w.roots is None, "access.annotate", "unscoped editor required")
        z = s["bindings"].get(source)
        require(z and z["sha256"] == sha, "source.stale", source)
        rows = s["sources"][source]
        require(type(index) is int and 0 <= index < row_count(rows), "source.index", index)
        row = next(w.source_rows(rows, index))
        require(4 <= len(quote) <= 320 and quote in row["text"][:2400], "quote.invalid", index)
        if review is not None:
            issue = s["issues"].get(review)
            require(
                issue
                and issue["kind"] in ("source.subject_changed", "source.changed")
                and issue["source"] == source
                and issue["targets"] == [key],
                "issue.mismatch",
                review,
            )
            # Explicit host re-read, never an implicit consequence of a similar string.
            del s["issues"][review]
        record = dict(
            id=key,
            locator=row["locator"],
            quote=quote,
            status="quoted_not_verified",
            subject=subject_stamp(s["items"], key),
        )
        # A different quotation is not evidence that the previous claim is true.
        if record not in z["links"]:
            z["links"].append(record)
        return dict(link=record)

    return w.transact(base, reason, change)
