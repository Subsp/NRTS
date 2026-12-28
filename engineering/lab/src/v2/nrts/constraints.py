"""Compile connection contracts to SysML, then check the actual model with the pinned toolkit."""

import os
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from .kernel import UNITS, check, render, require, toolkit


def _dimension(attr):
    if "value" not in attr:
        return None
    if "unit" in attr:
        return UNITS[attr["unit"]]
    return "Boolean" if type(attr["value"]) is bool else "Number"


def _path(items, key):
    path = []
    while key:
        path.append(key)
        key = items[key].get("owner")
    return path[::-1]


def _name(link, rule):
    return "fit_" + link["name"] + "__" + rule["name"]


def assertions(items):
    """Place each assertion in its common assembly, never match features by similar names."""
    result = defaultdict(list)
    used = set()
    for key in sorted(k for k, e in items.items() if e.get("constraints")):
        link = items[key]
        for rule in link["constraints"]:
            name = _name(link, rule)
            require(name not in used, "constraint.duplicate", name)
            used.add(name)
            lhs, rhs = rule["lhs"], rule["rhs"]
            require(lhs != rhs, "constraint.self", name)
            for attr, end in ((lhs, link["left"]), (rhs, link["right"])):
                require(
                    items[attr]["kind"] == "attribute"
                    and items[attr].get("owner") in (end, items[end]["owner"]),
                    "constraint.endpoint",
                    dict(connection=key, attribute=attr, endpoint=end),
                )
            a, b = _dimension(items[lhs]), _dimension(items[rhs])
            require(not a or not b or a == b, "constraint.dimension", dict(rule=name, lhs=a, rhs=b))
            require("Boolean" not in (a, b) or rule["op"] in ("==", "!="), "constraint.boolean", name)
            left, right = _path(items, lhs), _path(items, rhs)
            scope = None
            while left[0] == right[0]:
                scope = left.pop(0)
                right.pop(0)
            l = ".".join(items[i]["name"] for i in left)
            r = ".".join(items[i]["name"] for i in right)
            # Metadata only recovers stable editor IDs. The executable rule is ordinary SysML.
            result[scope].append(
                f"assert constraint {name} {{ {l} {rule['op']} {r} }}"
                f" // nrts-rule: {key} {rule['name']} {lhs} {rhs}"
            )
    return result


_VERDICT = re.compile(
    r"^.+:(\d+):\d+\s+(\w+) \(AssertConstraintUsage\): "
    r"(satisfied|VIOLATED|undecided)(?: \((.*)\))?$"
)


def _evaluate(text, expected):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "workspace.sysml"
        path.write_bytes(text.encode())
        p = toolkit("verify", "--lib", os.environ["NRTS_LIB"], str(path))
    lines = p.stdout.strip().splitlines()
    require(
        p.returncode in (0, 1) and lines and not p.stderr.strip(),
        "verify.failed",
        (p.stderr or p.stdout)[-400:],
    )
    results = {}
    source = text.splitlines()
    counts = Counter()
    for row in lines[:-1]:
        match = _VERDICT.fullmatch(row)
        require(match, "verify.output", row[:300])
        line, name, state, reason = match.groups()
        require(name in expected and name not in results, "verify.unexpected", name)
        require(
            0 < int(line) <= len(source)
            and source[int(line) - 1].strip().startswith(f"assert constraint {name} {{ "),
            "verify.location",
            name,
        )
        state = state.lower()
        counts[state] += 1
        results[name] = dict(**expected[name], line=int(line), status=state, reason=reason)
    require(
        results.keys() == expected.keys(),
        "verify.missing",
        sorted(expected.keys() - results.keys())[:20],
    )
    summary = f"{counts['satisfied']} satisfied, {counts['violated']} violated, {counts['undecided']} undecided"
    require(
        lines[-1] == summary and p.returncode == int(bool(counts["violated"])),
        "verify.inconsistent",
        lines[-1][:300],
    )
    return results


def assess(items, *, mode="inspect"):
    """Inspect/preview reports all outcomes. Drafts may be incomplete. Publications must resolve declared rules."""
    require(mode in ("inspect", "draft", "publish"), "verify.mode", mode)
    text = render(items)
    summary = check(text)
    expected, uncovered = {}, []
    for key, link in sorted(items.items()):
        if link["kind"] != "connection":
            continue
        if not link.get("constraints"):
            uncovered.append(key)
        for rule in link.get("constraints", ()):
            operands = []
            for field in ("lhs", "rhs"):
                attr = items[rule[field]]
                operands.append({f: attr.get(f) for f in ("id", "value", "unit")})
            expected[_name(link, rule)] = dict(connection=key, **rule, operands=operands)
    results = _evaluate(text, expected) if expected else {}
    rows = list(results.values())
    counts = Counter(row["status"] for row in rows)
    # Distinguish the absence of evidence from a successful evaluation, including mixed coverage.
    if counts["violated"]:
        status = "violated"
    elif counts["undecided"]:
        status = "undecided"
    elif not rows:
        status = "unruled" if uncovered else "no_connections"
    else:
        status = "partial" if uncovered else "satisfied"
    summary["verification"] = dict(
        status=status,
        satisfied=counts["satisfied"],
        violated=counts["violated"],
        undecided=counts["undecided"],
        unruled=len(uncovered),
        unruled_ids=uncovered,
        rules=rows,
    )
    if mode != "inspect":
        for state in ("violated", "undecided") if mode == "publish" else ("violated",):
            require(
                not counts[state],
                "constraint." + state,
                [row for row in rows if row["status"] == state][:20],
            )
    return text, summary
