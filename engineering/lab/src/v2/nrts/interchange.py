"""Project a checked, single-package SysML structural model via the toolkit interchange graph.
Unsupported semantics are refused, not silently flattened into apparently editable elements.
"""

import re

from .kernel import UNITS, Problem, check, digest, render, require
from .store import element

KINDS = dict(
    PartUsage="part",
    PartDefinition="part_def",
    PortDefinition="port_def",
    PortUsage="port",
    AttributeUsage="attribute",
    ConnectionUsage="connection",
)
SUPPORT = set(KINDS) | {
    "Namespace",
    "Package",
    "FeatureMembership",
    "OwningMembership",
    "NamespaceImport",
    "FeatureTyping",
    "FeatureValue",
    "LiteralInteger",
    "LiteralBoolean",
    "LiteralRational",
    "EndFeatureMembership",
    "ReferenceUsage",
    "ReferenceSubsetting",
    "FeatureChaining",
    "OperatorExpression",
    "ParameterMembership",
    "Membership",
    "FeatureReferenceExpression",
    "Multiplicity",
    "MultiplicityRange",
    "Feature",
    "ConjugatedPortDefinition",
    "PortConjugation",
}


def project(text, doc, trust_ids=False):
    rows = check(text, compact=True)
    by_id = {e["@id"]: e for e in rows}
    packages = [e for e in rows if e["@type"] == "Package"]
    require(
        len(packages) == 1 and packages[0].get("declaredName"),
        "sysml.package",
        "one named package required",
    )
    package = packages[0]
    named = [e for e in rows if e["@type"] in KINDS]
    require(len(named) <= 5000, "sysml.size", len(named))
    for e in rows:
        require(e["@type"] in SUPPORT, "sysml.unsupported", e["@type"])
        if e["@type"] == "NamespaceImport":
            require(
                e["importedNamespace"].get("@ref") == "ScalarValues",
                "sysml.import",
                e["importedNamespace"],
            )
        if e["@type"] in KINDS:
            require(
                e.get("declaredName")
                and not e.get("declaredShortName")
                and not any(
                    e.get(f)
                    for f in (
                        "isReference",
                        "isAbstract",
                        "isConjugated",
                        "isVariation",
                        "isEnd",
                        "isDerived",
                        "isConstant",
                        "isOrdered",
                        "direction",
                    )
                ),
                "sysml.modifier",
                e.get("declaredName"),
            )
        require(
            e.get("visibility", "public") == "public"
            or e["@type"] in ("NamespaceImport", "ParameterMembership"),
            "sysml.visibility",
            e["@type"],
        )

    def lookup(ref):
        require(isinstance(ref, dict) and ref.get("@id") in by_id, "sysml.external", ref)
        return by_id[ref["@id"]]

    def owner(e):
        return lookup(lookup(e["owningRelationship"])["owningRelatedElement"])

    def children(e):
        for link in e.get("ownedRelationship", []):
            r = lookup(link)
            yield r
            for child in r.get("ownedRelatedElement", []):
                yield lookup(child)

    def underneath(e):
        for c in children(e):
            yield c
            yield from underneath(c)

    stable = {}
    if trust_ids:
        ids = re.findall(r"^\s*// nrts-id: ([A-Za-z][A-Za-z0-9_-]{0,99})\s*$", text, re.MULTILINE)
        require(
            len(ids) == len(named) == len(set(ids)),
            "sysml.ids",
            "expected one unique ID for every declaration",
        )
        stable = dict(zip([e["@id"] for e in named], ids))
    else:
        for e in named:
            path = []
            c = e
            while c["@type"] != "Package":
                require(len(path) < 32, "sysml.depth", path)
                path.append(c.get("declaredName"))
                c = owner(c)
            stable[e["@id"]] = "s" + digest(repr((doc, package["declaredName"], path)).encode())[:24]
    items, links, records = {}, {}, []
    for e in named:
        key = stable[e["@id"]]
        item = dict(id=key, name=e["declaredName"], kind=KINDS[e["@type"]])
        parent = owner(e)
        if parent != package:
            item["owner"] = stable[parent["@id"]]
        ends = []
        scalar = None
        for rel in children(e):
            t = rel["@type"]
            if t == "FeatureTyping":
                if item["kind"] == "attribute":
                    scalar = rel["type"].get("@ref")
                    require(
                        scalar in ("Real", "Integer", "Boolean")
                        or scalar in {"ISQ::" + v for v in UNITS.values()},
                        "sysml.attribute_type",
                        scalar,
                    )
                else:
                    item["definition"] = stable[lookup(rel["type"])["@id"]]
            elif t == "FeatureValue":
                value = lookup(rel["ownedRelatedElement"][0])
                if value["@type"] == "OperatorExpression":
                    require(
                        value.get("operator") == "[" and len(value["ownedRelationship"]) == 2,
                        "sysml.expression",
                        key,
                    )
                    children_of_value = list(underneath(value))
                    symbols = [
                        v["memberElement"].get("@ref")
                        for v in children_of_value
                        if v["@type"] == "Membership"
                    ]
                    nums = [
                        v
                        for v in children_of_value
                        if v["@type"] in ("LiteralInteger", "LiteralRational")
                    ]
                    require(
                        len(symbols) == len(nums) == 1
                        and symbols[0] in {"SI::" + u for u in UNITS}
                        and not any(v["@type"] == "OperatorExpression" for v in children_of_value),
                        "sysml.unit",
                        key,
                    )
                    item["unit"] = symbols[0].split("::")[1]
                    value = nums[0]
                require(
                    value["@type"].startswith("Literal")
                    and "value" in value
                    and not rel.get("isDefault"),
                    "sysml.literal",
                    key,
                )
                item["value"] = value["value"]
            elif t == "MultiplicityRange":
                bounds = [v["value"] for v in underneath(rel) if v["@type"] == "LiteralInteger"]
                require(len(bounds) == 1, "sysml.multiplicity", key)
                item["quantity"] = bounds[0]
            elif t == "ReferenceUsage" and rel.get("isEnd"):
                chain = [
                    lookup(c["chainingFeature"])
                    for c in underneath(rel)
                    if c["@type"] == "FeatureChaining"
                ]
                require(len(chain) >= 2 and chain[-1]["@type"] == "PortUsage", "sysml.endpoint", key)
                for a, b in zip(chain, chain[1:]):
                    require(owner(b) == a, "sysml.inherited_endpoint", key)
                ends.append(stable[chain[-1]["@id"]])
        if "unit" in item:
            require(scalar == "ISQ::" + UNITS[item["unit"]], "sysml.unit_type", key)
        elif scalar:
            require(
                scalar == {float: "Real", bool: "Boolean", int: "Integer"}.get(type(item.get("value"))),
                "sysml.scalar",
                key,
            )
        if item["kind"] == "connection":
            require(len(ends) == 2, "sysml.ends", key)
            item.update(left=ends[0], right=ends[1])
        items[key] = element(item)
        links[key] = {"element": e["@id"], "package": package["declaredName"]}
        records.append(dict(locator=links[key], text=e["declaredName"] + " " + e["@type"]))
    out = render(items)
    if trust_ids:
        require(
            out == text.replace("\r\n", "\n"),
            "sysml.noncanonical",
            "trusted restore requires an exact round trip",
        )
    return items, links, [], records


# Only the canonical, round-trippable assertion subset is editable. Never infer
# rules from display names or flatten a foreign assertion into a bare connection.
_RULE_LINE = re.compile(
    r"^ +assert constraint \w+ \{ [\w.]+ (==|!=|<=|>=|<|>) [\w.]+ \}"
    r" // nrts-rule: ([\w-]+) (\w+) ([\w-]+) ([\w-]+)\n", re.MULTILINE
)


def _with_rules(text, doc, trust_ids):
    from .constraints import assess

    text = text.replace("\r\n", "\n")
    rules = _RULE_LINE.findall(text)
    require(rules, "sysml.rule_format", doc)
    structural = _RULE_LINE.sub("", text)
    original = project(structural, doc, True)
    items = original[0]
    for op, link, name, lhs, rhs in rules:
        require(link in items and items[link]["kind"] == "connection", "sysml.rule_target", link)
        items[link].setdefault("constraints", []).append(dict(name=name, lhs=lhs, op=op, rhs=rhs))
    for key in {rule[1] for rule in rules}:
        items[key] = element(items[key])
    require(render(items) == text, "sysml.noncanonical", "rule and ID metadata disagree")
    assess(items, mode="draft")
    if trust_ids:
        return original
    # Re-key by exact ownership path, independently of iteration order and tool-generated IDs.
    imported = project(structural, doc, False)

    def path(index, key):
        names = []
        while key:
            names.append(index[key]["name"])
            key = index[key].get("owner")
        return tuple(names)

    targets = {path(imported[0], key): key for key in imported[0]}
    remap = {key: targets[path(items, key)] for key in items}
    for op, link, name, lhs, rhs in rules:
        imported[0][remap[link]].setdefault("constraints", []).append(
            dict(name=name, lhs=remap[lhs], op=op, rhs=remap[rhs])
        )
    return imported


def import_model(text, doc, trust_ids=False):
    try:
        if "// nrts-rule:" in text:
            return _with_rules(text, doc, trust_ids)
        return project(text, doc, trust_ids)
    except (KeyError, IndexError, TypeError, RecursionError) as e:
        raise Problem("sysml.unsupported", str(e)) from e
