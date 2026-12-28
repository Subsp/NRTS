"""Lift formal legacy records into one native model. No promotion of sketches or mentions."""
from bisect import bisect_right
from collections import Counter, defaultdict
import json
import re

from .intake import entries, identity, root, _read
from .kernel import digest, packed, require
from .store import subject_stamp

FILE = "System.sysml"
PACKAGE = "ImportedSystem"
# The legacy registry also has a sketch dimension. Sketches are never engineering connections.
DIMENSIONS = {"电子", "机械", "数据流"}


def records(raw):
    """Retain exact JSON scalar spans for the small set of formal fields, including escapes."""
    decoder = json.JSONDecoder()
    space = re.compile(r"\s*")
    indices = [0] + [m.end() for m in re.finditer("\n", raw)]
    tokens = {}

    def value(i, path):
        i = space.match(raw, i).end()
        if raw[i] not in "{[":
            obj, stop = decoder.raw_decode(raw, i)
            if isinstance(obj, str):
                line = bisect_right(indices, i)
                tokens[path] = dict(index=line-1, locator=dict(line=line), quote=raw[i:stop],
                                    field=list(path), column=i-indices[line-1]+1)
            return stop
        mapping = raw[i] == "{"
        i = space.match(raw, i+1).end()
        n = 0
        while raw[i] not in "}]":
            if mapping:
                name, i = decoder.raw_decode(raw, i)
                i = space.match(raw, i).end() + 1
            else:
                name = n
            i = space.match(raw, value(i, (*path, name))).end()
            n += 1
            if raw[i] == ",":
                i = space.match(raw, i+1).end()
        return i+1

    obj = json.loads(raw)
    require(isinstance(obj, dict), "project.schema", "expected object")
    value(0, ())
    return obj, tokens


def _inputs(lib, key, w, state):
    objects, relations = {}, None
    for parts, status in entries(root(lib, key)):
        if not parts or any(p.startswith(".") for p in parts[:-1]):
            continue
        if parts[-1] != "对象.json" and parts != ["关系.json"]:
            continue
        doc = identity(parts)
        b = state["bindings"].get(doc)
        if not status and not b and parts[-1] == "对象.json":
            sha = digest(_read(lib, key, parts, 24 * 1024**2))
            require(not any(old.get("sha256") == sha and old.get("inboxPath", [])[-1:] == ["对象.json"]
                            for old in state["bindings"].values()), "project.identity", "/".join(parts))
        require(not status and b and b.get("snapshot") and b.get("inboxPath") == parts
                and b.get("inbox") == lib.projects[key]["inbox"], "project.missing", "/".join(parts))
        data = _read(lib, key, parts, 24 * 1024**2)
        require(digest(data) == b["sha256"], "source.stale", doc)
        raw = data.decode("utf-8-sig")
        rows = list(w.source_rows(state["sources"][doc]))
        require([r["text"] for r in rows] == raw.split("\n")
                and all(r["locator"] == {"line": i} for i, r in enumerate(rows, 1)),
                "project.snapshot", doc)
        obj, fields = records(raw)
        if parts[-1] == "对象.json":
            objects[tuple(parts[:-1])] = (doc, obj, fields)
        else:
            relations = (doc, obj, fields)
    expected = {tuple(b["inboxPath"]) for b in state["bindings"].values()
                if b.get("inbox") == lib.projects[key]["inbox"] and b.get("inboxPath")
                and not any(p.startswith(".") for p in b["inboxPath"][:-1])
                and (b["inboxPath"][-1] == "对象.json" or b["inboxPath"] == ["关系.json"])}
    found = {(*k, "对象.json") for k in objects}
    if relations:
        found.add(("关系.json",))
    require(() in objects and found == expected, "project.incomplete", "missing or moved records")
    return objects, relations


def _name(text, key, fallback):
    if isinstance(text, str) and re.fullmatch(r"[\w \-+()./#@%Ωµ=,·]{1,96}", text.strip()):
        return text.strip()
    return fallback + " " + digest(packed(key).encode())[:16]


def _valid(row):
    return isinstance(row, dict) and all(isinstance(row.get(f), str) and row[f].strip() for f in ("id", "name"))


def prepare(objects, relations):
    require(0 < len(objects) <= 2000, "project.size", len(objects))
    parts, ports, members, children, edges = {}, {}, {}, defaultdict(list), []
    for folder, (doc, part, fields) in sorted(objects.items()):
        require(_valid(part) and part["id"] not in parts, "project.identity", doc)
        node = part["id"]
        parent = None
        if folder:
            for i in reversed(range(len(folder))):
                if folder[:i] in members:
                    parent = members[folder[:i]]
                    break
            require(parent, "project.parent", doc)
        children[parent].append(node)
        members[folder] = node
        parts[node] = (doc, part, fields)
        terminals = part.get("ports")
        require(terminals is None or isinstance(terminals, list), "project.ports", doc)
        for n, port in enumerate(terminals or []):
            require(_valid(port) and (node, port["id"]) not in ports
                    and isinstance(port.get("dimension"), str) and port["dimension"] in DIMENSIONS,
                    "project.port", [doc, n])
            ports[node, port["id"]] = (port, n)
    skipped = 0
    if relations:
        doc, data, fields = relations
        require(isinstance(data.get("edges"), list) and isinstance(data.get("layerSketches") or [], list),
                "project.relations", doc)
        skipped = len(data.get("layerSketches") or [])
        seen = set()
        for n, e in enumerate(data["edges"]):
            require(isinstance(e, dict) and isinstance(e.get("id"), str) and e["id"].strip()
                    and e["id"] not in seen, "project.edge", n)
            seen.add(e["id"])
            if e.get("dimension") == "示意图":
                skipped += 1
                continue
            ends = []
            for side in ("from", "to"):
                ref = e.get(side)
                require(isinstance(ref, dict) and all(isinstance(ref.get(k), str) for k in ("node", "port")),
                        "project.end", n)
                pair = ref["node"], ref["port"]
                require(pair in ports and ports[pair][0]["dimension"] == e.get("dimension"),
                        "project.end", [n, side])
                ends.append(pair)
            require(ends[0] != ends[1], "project.self", n)
            edges.append((e, n, ends))
    require(len(parts)+len(ports)+len(edges) <= 5000, "project.size", "formal model")
    root_id, = children[None]
    lines, citations, paths = [f"package {PACKAGE} {{"], [], {}
    terms = defaultdict(list)
    for (owner, pid), (p, i) in ports.items():
        terms[owner].append((pid, p, i))

    def emit(node, name, parent_path, indent):
        doc, part, fields = parts[node]
        path = [*parent_path, name]
        lines.append(f"{indent}part '{name}'[1] {{")
        citations.append((doc, path, "part", node, part["name"], part.get("preferredDimension"),
                          [fields[("id",)], fields[("name",)]], None))
        labels = {}
        for pid, p, _ in terms[node]:
            labels["port", pid] = _name(p["name"], [node, pid], "Terminal")
        for sub in children[node]:
            labels["part", sub] = _name(parts[sub][1]["name"], sub, "Object")
        if node == root_id:
            for e, _, _ in edges:
                labels["connection", e["id"]] = _name(e.get("name"), e["id"], "Design link")
        counts = Counter(labels.values())
        for k, label in labels.items():
            if counts[label] > 1:
                labels[k] = label+" "+digest(packed(k).encode())[:12]
        require(len(set(labels.values())) == len(labels), "project.collision", node)
        for pid, p, i in terms[node]:
            label = labels["port", pid]
            lines.append(f"{indent}    port '{label}';")
            path_to_port = [*path, label]
            paths[node, pid] = path_to_port
            citations.append((doc, path_to_port, "port", pid, p["name"], p["dimension"],
                              [fields["ports", i, k] for k in ("id", "name", "dimension")], None))
        for sub in children[node]:
            emit(sub, labels["part", sub], path, indent+"    ")
        if node == root_id:
            for e, n, ends in edges:
                name = labels["connection", e["id"]]
                pair = [paths[x] for x in ends]
                a, b = [".".join(f"'{x}'" for x in p[1:]) for p in pair]
                lines.append(f"{indent}    connection '{name}' connect {a} to {b};")
                refs = [relations[2]["edges", n, side, k] for side in ("from", "to") for k in ("node", "port")]
                refs.extend(relations[2]["edges", n, k] for k in ("id", "dimension"))
                citations.append((relations[0], [*path, name], "connection", e["id"], e.get("name") or name,
                                  e["dimension"], refs, pair))
        lines.append(indent+"}")

    emit(root_id, _name(parts[root_id][1]["name"], root_id, "System"), [], "    ")
    text = "\n".join([*lines, "}", ""])
    return text, citations, dict(objects=len(parts), ports=len(ports), connections=len(edges),
                                 skippedSketches=skipped, physicalApplicability="unknown")


def bind(state, prepared):
    info, citations = prepared
    require(digest(state["native"][FILE].encode()) == info["fileHash"], "project.stale", FILE)
    index = {e["path"]: e for e in state["items"].values() if e["file"] == FILE}

    def lookup(path):
        return index.get("::".join([PACKAGE, *path]))

    for doc, path, kind, ext_id, label, dim, fields, ends in citations:
        item = lookup(path)
        require(item and item["kind"] == kind, "project.compiler", path)
        if ends:
            require([item["left"], item["right"]] == [lookup(p)["id"] for p in ends],
                    "project.endpoints", path)
        stamp = subject_stamp(state["items"], item["id"])
        for field in fields:
            state["bindings"][doc]["links"].append(dict(origin="project", id=item["id"], subject=stamp,
                status="quoted_not_verified", externalId=ext_id, label=label, dimension=dim, **field))
    return info


def run(lib, key, w, job, preview):
    from .native import patch
    base, state = w.read()
    require(type(job["base"]) is int and job["base"] == base, "edit.conflict", base)
    require(FILE not in state.get("native", {}), "project.exists", FILE)
    text, citations, info = prepare(*_inputs(lib, key, w, state))
    info["fileHash"] = digest(text.encode())
    signature = digest(packed([info, citations]).encode())
    require(preview or signature == job["sha"], "project.stale", FILE)
    result = patch(w, base, [dict(file=FILE, sha256=None, text=text)], "Import formal project records",
                   preview=preview, project=(info, citations))
    return dict(revision=result["revision"], saved=result["saved"], sha=signature, **result["project"])
