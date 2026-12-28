"""Explain identity candidates. Only explicit decisions can merge published identities."""

from collections import defaultdict

from .kernel import require
from .store import lineage


def analyze(w):
    rev, s = w.read()
    items = s["items"]
    by_name = defaultdict(list)
    by_label = defaultdict(list)
    used = set()
    for k, e in items.items():
        by_name[(e["kind"], e["name"])].append(k)
        if e["note"]:
            by_label[(e["kind"], e["note"])].append(k)
        if e["kind"] == "connection":
            used.update([e["left"], e["right"]])
    groups = []
    for mode, table in [("name", by_name), ("label", by_label)]:
        for (kind, label), keys in table.items():
            if len(keys) > 1:
                groups.append(
                    dict(
                        match=mode,
                        kind=kind,
                        label=label,
                        scopes=[lineage(items, k) for k in keys],
                        disposition="investigate_only",
                    )
                )
    return dict(
        revision=rev,
        groups=groups[:50],
        total_groups=len(groups),
        unruled_connections=[
            k for k, e in items.items() if e["kind"] == "connection" and not e.get("constraints")
        ],
        unused_ports=[k for k, e in items.items() if e["kind"] == "port" and k not in used],
        unset_values=[k for k, e in items.items() if e["kind"] == "attribute" and "value" not in e],
        issues=len(s["issues"]),
    )


def merge_plan(w, base, keep, retire):
    rev, s = w.read()
    require(rev == base, "edit.conflict", rev)
    items = s["items"]
    require(keep in items and retire in items and keep != retire, "identity.invalid", [keep, retire])
    x, y = items[keep], items[retire]
    require(
        x["kind"] == y["kind"] and x["kind"] in ("part", "part_def", "port_def", "port"),
        "identity.kind",
        retire,
    )
    require(
        all(x.get(f) == y.get(f) for f in ("owner", "definition", "quantity", "note")),
        "identity.different_context",
        retire,
    )
    require(
        not any(b["id"] == retire for d in s["bindings"].values() for b in d["links"]),
        "identity.source_bound",
        retire,
    )
    changes = []
    for key, e in items.items():
        update = {k: keep for k in ("owner", "definition", "left", "right") if e.get(k) == retire}
        if update:
            changes.append(dict(op="update", id=key, fields=update))
    changes.append(dict(op="delete", id=retire))
    preview = w.patch(rev, changes, "check proposed identity", preview=True)
    return dict(
        revision=rev, edits=changes, affected=preview["changed"], requires_explicit_decision=True
    )


def adopt_baseline(w, base, issue_id, reason):
    """Reconcile a manual override by restoring the checked, current source value."""
    require(not w.frozen and w.roots is None, "access.review", "unscoped host only")

    def change(s, _, rev):
        require(base == rev, "edit.conflict", rev)
        i = s["issues"].get(issue_id)
        require(
            i and i["kind"] == "manual_override" and len(i["targets"]) == 1,
            "issue.not_recoverable",
            issue_id,
        )
        doc, key = i["source"], i["targets"][0]
        original = s["bindings"][doc]["baseline"].get(key)
        require(original and key in s["items"], "issue.no_baseline", key)
        s["items"][key] = original
        del s["issues"][issue_id]
        return dict(resolved=issue_id)

    return w.transact(base, reason, change)
