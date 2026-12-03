"""Build individually selectable changes from grounded candidates and scoped object identities."""
import re
from collections import Counter


def selection_rows(result, catalog):
    rows = []
    existing = {"@id:" + n["id"] for n in catalog["objects"]}
    owners = existing | {"@module"}
    waiting = list(result["objects"])
    keys = Counter(obj["key"] for obj in waiting)
    for entry in result["deferred"]:
        rejected = entry.get("candidate", {})
        if "parent" in rejected and "key" in rejected:
            keys[rejected["key"]] += 1
    siblings = Counter((obj["parent"], obj["name"].strip().casefold()) for obj in waiting)
    while waiting:
        remaining = []
        for obj in waiting:
            key = obj["key"]
            sibling = (obj["parent"], obj["name"].strip().casefold())
            if not re.fullmatch(r"@new:[\w-]{1,64}", key) or keys[key] != 1 or siblings[sibling] != 1:
                result["deferred"].append({"candidate": obj,"issueCode":"object.identity","category":"unresolved", "issues": ["新对象的 @new: 标识无效或重复，或同一父对象下存在重名候选"]})
            elif obj["parent"] not in owners:
                remaining.append(obj)
            else:
                rows.append({**obj, "kind": "object"})
                owners.add(key)
        if len(remaining) == len(waiting):
            result["deferred"].extend({"candidate": o,"issueCode":"object.parent_invalid","category":"unresolved", "issues": ["父对象缺失、未通过取证或形成循环"]} for o in remaining)
            break
        waiting = remaining

    ports = {}
    def port(owner, name, proofs, side):
        identity = (owner, name)
        if identity not in ports:
            row = dict(kind="port", key=f"port-{len(ports)}", owner=owner, name=name, evidence=[], side=side)
            ports[identity] = row
            rows.append(row)
        row = ports[identity]
        for proof in proofs:
            if proof not in row["evidence"]:
                row["evidence"].append(proof)
        return row

    for item in result["ports"]:
        if item["owner"] in owners:
            row = port(item["owner"], item["name"], item["evidence"], "left")
            if "terminalKind" in item:
                row.update(terminalKind=item["terminalKind"],members=item["members"])
        else:
            result["deferred"].append({"candidate": item,"issueCode":"port.owner_missing","category":"unresolved", "issues": ["端口所属对象未识别"]})
    explicit = set(ports)
    def endpoint(owner, name, edge, side):
        if (owner, name) in explicit:
            return ports[owner, name]
        return port(owner, name, edge["evidence"], side)

    for index, edge in enumerate(result["edges"]):
        if edge["a"] not in owners or edge["b"] not in owners:
            result["deferred"].append({"candidate": edge,"issueCode":"edge.owner_missing","category":"unresolved", "issues": ["连线端点所属对象未识别"]})
            continue
        source = endpoint(edge["a"], edge["ap"], edge, "right")
        target = endpoint(edge["b"], edge["bp"], edge, "left")
        rows.append({**edge, "kind": "edge", "key": f"edge-{index}", "source": source["key"], "target": target["key"]})
    # Side is a drawing hint. Only an explicitly directed relationship establishes an output.
    if result.get("dimension")=="电子":
        directed=[row for row in rows if row["kind"]=="edge" and row["direction"]=="单向"]
        outputs={row["source"] for row in directed}-{row["target"] for row in directed}
        for row in ports.values():
            if row["key"] in outputs:
                row["side"]="right"
    return rows
