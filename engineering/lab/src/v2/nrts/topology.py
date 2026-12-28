"""Read projections of a single revision. A boundary is a view of a real port, never a new wire."""

from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
from .constraints import assess
from .kernel import Problem, require, digest, packed, validate_graph, closure
from .store import lineage


def index(items, *, native=False):
    if not native:
        validate_graph(items)
    views = defaultdict(list)
    for key, e in sorted(items.items()):
        if e["kind"] != "connection":
            continue
        a, b = e["left"], e["right"]

        # Paths include the package root. Show a wire at the nearest common
        # assembly, plus one portal for every intermediate boundary crossed.
        def path(port):
            return [None] + list(reversed(lineage(items, items[port]["owner"])))

        l, r = path(a), path(b)
        shared = 0
        while shared + 1 < min(len(l), len(r)) and l[shared + 1] == r[shared + 1]:
            shared += 1
        # Sibling ports on the very same part are a loop in its parent.
        if l == r:
            shared -= 1
        crossing = l[:-1] != r[:-1]
        for scope in dict.fromkeys(l[shared:-1] + r[shared:-1]):

            def node(chain):
                if scope not in chain or scope == chain[-1]:
                    return None
                return chain[chain.index(scope) + 1]

            left, right = node(l), node(r)
            views[scope].append(
                dict(
                    id=key,
                    left=left,
                    right=right,
                    ports=[a, b],
                    crossing=crossing,
                    boundary=left is None or right is None,
                )
            )
    return [dict(scope=k, links=v) for k, v in views.items()]


def continuity(items):
    """Account for each exact connection once and report isolated components without bridging gaps."""
    views = index(items)
    ports = {k for k, e in items.items() if e["kind"] == "port"}
    links = {k: e for k, e in items.items() if e["kind"] == "connection"}
    touched = set()
    graph = defaultdict(set)
    projected = set()
    for v in views:
        for row in v["links"]:
            e = links[row["id"]]
            require(row["ports"] == [e["left"], e["right"]], "projection.endpoints", row["id"])
            projected.add(row["id"])
    require(projected == links.keys(), "projection.gap", sorted(links.keys() - projected))
    for e in links.values():
        a, b = e["left"], e["right"]
        touched.update((a, b))
        x, y = items[a]["owner"], items[b]["owner"]
        graph[x].add(y)
        graph[y].add(x)
    components = []
    seen = set()
    for key in sorted(graph):
        if key in seen:
            continue
        pending = [key]
        group = set()
        while pending:
            x = pending.pop()
            if x in group:
                continue
            group.add(x)
            pending.extend(graph[x] - group)
        seen.update(group)
        components.append(sorted(group))
    return dict(
        connections=len(links),
        crossings=len({r["id"] for v in views for r in v["links"] if r["crossing"]}),
        unused_ports=sorted(ports - touched),
        incident_part_groups=components,
    )


def project(w, scope=None, base=None, offset=0, limit=100):
    rev, s = w.read()
    require(base is None or base == rev, "projection.stale", rev)
    items = s["items"]
    require(scope is None or items.get(scope, {}).get("kind") == "part", "projection.scope", scope)
    require(offset >= 0 and 1 <= limit <= 200, "page.invalid", limit)
    if "native" in s:
        from .native_graph import canvas
        nodes, views = canvas(items)
        items = {e["id"]: e for e in nodes}
    else:
        views = index(items)
    links = next((r["links"] for r in views if r["scope"] == scope), [])
    page = links[offset : offset + limit]
    for row in page:
        if "native" in s:
            row["metaclass"] = items[row["id"]]["metaclass"]
        row["paths"] = [lineage(items, p)[::-1] for p in row["ports"]]
    return dict(
        revision=rev,
        scope=scope,
        total=len(links),
        links=page,
        members=sorted(k for k, e in items.items() if e["kind"] == "part" and e.get("owner") == scope),
    )


def feasibility(w, connection, base=None, edits=None):
    rev, s = w.read()
    require(base is None or rev == base, "projection.stale", rev)
    items = s["items"]
    changed = set()
    if edits:
        require(base is not None, "revision.required", rev)
        preview = w.patch(base, edits, "feasibility", preview=True, strict_base=True)
        changed = set(preview["changed"])
        for row in preview["preview"]:
            if row["new"] is None:
                del items[row["id"]]
            else:
                items[row["id"]] = row["new"]
    link = items.get(connection, {})
    require(link.get("kind") == "connection", "connection.unknown", connection)
    verification = (preview["checks"] if edits else assess(items)[1])["verification"]
    rules = [r for r in verification["rules"] if r["connection"] == connection]
    deps = closure(items, [connection])
    evidence = [
        dict(
            id=b["id"],
            source=doc,
            sha256=d["sha256"],
            locator=b["locator"],
            status="needs_recheck" if changed & deps else b.get("status", "extracted"),
        )
        for doc, d in s["bindings"].items()
        for b in d["links"]
        if b["id"] in deps
    ]
    issues = [
        i["id"] for i in s["issues"].values() if not i["targets"] or deps.intersection(i["targets"])
    ]
    status = next(
        (
            state
            for state in ("violated", "undecided", "satisfied")
            if any(r["status"] == state for r in rules)
        ),
        "unruled",
    )
    questions = []
    if status == "unruled":
        questions.append("请查找实际配接条件和允许范围，不能凭同名或同类型认定兼容。")
    for r in rules:
        if r["status"] == "undecided":
            missing = [i["id"] for i in r["operands"] if i["value"] is None]
            questions.append(
                "请补充属性 " + ", ".join(missing) if missing else "请核对实例数量与规则适用范围。"
            )
        elif r["status"] == "violated":
            questions.append("请调查规则 " + r["name"] + " 涉及的工况、替代件或适配器，保留原校验结论。")
    if not any(x["id"] == connection and x["status"] != "needs_recheck" for x in evidence):
        questions.append("请提供这条连接的直接依据。")
    if issues:
        questions.append("请先核对相关的未决资料问题。")
    return dict(
        revision=rev,
        connection=link,
        status=status,
        rules=rules,
        evidence=evidence,
        issues=issues,
        questions=questions,
        physical_fit="not_certified",
    )


def integration_token(base, ops):
    return digest(packed([base, ops]).encode())


def integrate(w, base, batches, joins, workers=4):
    """Parallel read-only branch checks, deterministic fan-in, one authoritative preview."""
    require(1 <= len(batches) <= 16 and 1 <= workers <= 4, "integration.budget", len(batches))
    require(
        all(isinstance(k, str) and 1 <= len(k) <= 80 and rows for k, rows in batches.items()),
        "integration.batch",
        "named, nonempty batches required",
    )
    require(sum(map(len, batches.values())) + len(joins) <= 5000, "patch.size", "1..5000")
    require(w.read()[0] == base, "edit.conflict", base)
    merged = {}
    sources = defaultdict(list)
    conflicts = set()
    for role, rows in [*sorted(batches.items()), (None, joins)]:
        for op in rows:
            key = op["id"]
            require(role not in sources[key], "patch.repeated_id", key)
            sources[key].append(role)
            if key in merged and packed(merged[key]) != packed(op):
                conflicts.add(key)
            merged[key] = op
    if conflicts:
        return dict(base=base, ready=False, conflicts={k: sources[k] for k in sorted(conflicts)})

    def preview(pair):
        role, rows = pair
        try:
            result = w.patch(base, rows, "independent preparation", preview=True, strict_base=True)
            return dict(
                batch=role, changed=result["changed"], status=result["checks"]["verification"]["status"]
            )
        except Problem as exc:
            return dict(batch=role, error=exc.code, details=exc.details)

    with ThreadPoolExecutor(max_workers=min(workers, len(batches))) as pool:
        reports = list(pool.map(preview, sorted(batches.items())))
    if any("error" in row for row in reports):
        return dict(base=base, ready=False, batches=reports)
    ops = list(merged.values())
    result = w.patch(base, ops, "integrated preview", preview=True, strict_base=True)
    rev, state = w.read()
    require(rev == base, "edit.conflict", rev)
    graph = state["items"]
    for diff in result["preview"]:
        if diff["new"] is None:
            graph.pop(diff["id"])
        else:
            graph[diff["id"]] = diff["new"]
    ready = not result["checks"]["verification"]["violated"]
    return dict(
        base=base,
        ready=ready,
        batches=reports,
        checks=result["checks"],
        continuity=continuity(graph),
        edits=ops,
        integration_token=integration_token(base, ops) if ready else None,
    )
