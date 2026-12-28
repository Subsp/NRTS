"""Editable SysML structural subset. All writes pass the real language checker."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import time
from contextvars import ContextVar
from collections import defaultdict
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt

Kind = Literal["part_def", "port_def", "part", "port", "attribute", "connection"]
NAME = r"^[A-Za-z_][A-Za-z_0-9]{0,79}$"
KEY = r"^[A-Za-z][A-Za-z0-9_-]{0,99}$"
KINDS = {
    "part_def": "part def",
    "port_def": "port def",
    "part": "part",
    "port": "port",
    "attribute": "attribute",
    "connection": "connection",
}


class Problem(Exception):
    def __init__(self, code, details):
        self.code = code
        self.details = details
        super().__init__(f"{code}: {details}")


def require(ok, code, details):
    if not ok:
        raise Problem(code, details)


def packed(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


# Only quantity types and symbols verified against the pinned SysML 2.0 libraries.
UNITS = {
    "A": "ElectricCurrentValue",
    "V": "ElectricPotentialDifferenceValue",
    "W": "PowerValue",
    "Hz": "FrequencyValue",
    "K": "ThermodynamicTemperatureValue",
    "m": "LengthValue",
    "mm": "LengthValue",
    "s": "DurationValue",
    "kg": "MassValue",
    "N": "ForceValue",
    "Pa": "PressureValue",
}


class Comparison(BaseModel):
    """A bounded, typed edit to a native SysML assertion, never source text."""
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(pattern=NAME)
    lhs: str = Field(pattern=KEY)
    op: Literal["==", "!=", "<", "<=", ">", ">="]
    rhs: str = Field(pattern=KEY)


class Element(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    id: str = Field(pattern=KEY)
    kind: Kind
    name: str = Field(pattern=NAME)
    owner: str | None = Field(default=None, pattern=KEY)
    definition: str | None = Field(default=None, pattern=KEY)
    left: str | None = Field(default=None, pattern=KEY)
    right: str | None = Field(default=None, pattern=KEY)
    value: StrictBool | StrictInt | StrictFloat | None = None
    unit: str | None = Field(default=None, max_length=8)
    quantity: int | None = Field(default=None, ge=1, le=1000000)
    constraints: list[Comparison] | None = Field(default=None, min_length=1, max_length=64)
    note: str = Field(default="", max_length=300)


def refs(e):
    targets = {e.get(k) for k in ("owner", "definition", "left", "right") if e.get(k)}
    targets.update(e.get('references', ()))
    for rule in e.get("constraints", ()):
        targets.update((rule["lhs"], rule["rhs"]))
    return targets


def closure(items, seeds, dependents=False):
    result = set(seeds)
    adjacent = defaultdict(set)
    for key, e in items.items():
        for parent in refs(e):
            if dependents:
                adjacent[parent].add(key)
            else:
                adjacent[key].add(parent)
    pending = list(result)
    while pending:
        for k in adjacent[pending.pop()] - result:
            result.add(k)
            pending.append(k)
    return result


def validate_graph(items):
    names, links = {}, set()
    for key, e in items.items():
        require(key == e["id"], "id.invalid", key)
        missing = [target for target in refs(e) if target not in items]
        require(not missing, "reference.missing", sorted(missing))
        k = e["kind"]
        parent = e.get("owner")
        scope = (parent, e["name"])
        require(scope not in names, "name.collision", [names.get(scope), key])
        names[scope] = key
        if k in ("part_def", "port_def", "connection"):
            require(not parent, "owner.root", key)
        if k == "port":
            require(parent and items[parent]["kind"] in ("part", "part_def"), "port.owner", key)
        if parent:
            valid = {"part", "part_def"} | ({"port_def", "port"} if k == "attribute" else set())
            require(items[parent]["kind"] in valid, "owner.kind", key)
        chain = set()
        current = key
        while current:
            require(current not in chain and len(chain) < 32, "owner.cycle_or_depth", key)
            chain.add(current)
            current = items.get(current, {}).get("owner")
        if e.get("definition"):
            require(
                k in ("part", "port") and items[e["definition"]]["kind"] == k + "_def",
                "type.invalid",
                key,
            )
        require(e.get("value") is None or k == "attribute", "value.kind", key)
        if "unit" in e:
            require(
                e["unit"] in UNITS and k == "attribute" and type(e.get("value")) in (int, float),
                "unit.invalid",
                key,
            )
        require(e.get("quantity") is None or k == "part", "quantity.kind", key)
        if k != "connection":
            require("constraints" not in e, "constraint.owner", key)
            require(not (e.get("left") or e.get("right")), "end.unexpected", key)
            continue
    # Validate every owner chain before traversing endpoints, regardless of edit order.
    for key, e in items.items():
        if e["kind"] != "connection":
            continue
        a, b = e.get("left"), e.get("right")
        require(a and b and a != b, "end.invalid", key)
        for ref in (a, b):
            p = items[ref]
            require(p["kind"] == "port", "end.not_port", ref)
            while p.get("owner"):
                p = items[p["owner"]]
                require(p["kind"] == "part" and p.get("quantity", 1) == 1, "end.needs_single_usage", ref)
        require(items[a].get("definition") == items[b].get("definition"), "port.type_mismatch", [a, b])
        pair = frozenset([a, b])
        require(pair not in links, "connection.duplicate", key)
        links.add(pair)
    # A definition may not contain itself, directly or via another typed part.
    graph = defaultdict(set)
    for e in items.values():
        if e["kind"] == "part" and e.get("definition"):
            owner = e.get("owner")
            while owner and items[owner].get("owner"):
                owner = items[owner]["owner"]
            if owner and items[owner]["kind"] == "part_def":
                graph[owner].add(e["definition"])
    done = set()

    def visit(n, path):
        require(n not in path and len(path) < 64, "definition.recursive", n)
        if n not in done:
            for dep in graph.get(n, ()):
                visit(dep, path | {n})
            done.add(n)

    for n in graph:
        visit(n, set())


def render(items):
    from .constraints import assertions

    validate_graph(items)
    rules = assertions(items)
    children = defaultdict(list)
    for key in sorted(items):
        children[items[key].get("owner")].append(key)

    def endpoint(ref):
        names = []
        while ref:
            names.append(items[ref]["name"])
            ref = items[ref].get("owner")
        return ".".join(reversed(names))

    lines = ["package Workspace {"]
    if any(i["kind"] == "attribute" and "unit" not in i and "value" in i for i in items.values()):
        lines.append("    private import ScalarValues::*;")

    def write(key, indent):
        e = items[key]
        k = e["kind"]
        lines.append(indent + "// nrts-id: " + key)
        line = indent + KINDS[k] + " " + e["name"]
        if e.get("definition"):
            line += " : Workspace::" + items[e["definition"]]["name"]
        if e.get("quantity"):
            line += f" [{e['quantity']}]"
        if k == "attribute":
            if e.get("value") is not None:
                v = e["value"]
                if "unit" in e:
                    u = e["unit"]
                    line += f" : ISQ::{UNITS[u]} = {json.dumps(v)} [SI::{u}]"
                else:
                    line += (
                        " : Boolean"
                        if type(v) == bool
                        else " : Integer"
                        if type(v) == int
                        else " : Real"
                    )
                    line += " = " + json.dumps(v)
        if k == "connection":
            line += " connect " + endpoint(e["left"]) + " to " + endpoint(e["right"])
        if not children[key] and not rules.get(key):
            lines.append(line + ";")
        else:
            lines.append(line + " {")
            for child in children[key]:
                write(child, indent + "    ")
            for assertion in rules.get(key, ()):
                lines.append(indent + "    " + assertion)
            lines.append(indent + "}")

    for key in sorted(children[None], key=lambda x: (items[x]["kind"] == "connection", x)):
        write(key, "    ")
    for assertion in rules.get(None, ()):
        lines.append("    " + assertion)
    return "\n".join(lines + ["}", ""])


# Set only by isolated, read-only batch workers. A cancelled preview must
# never interrupt a concurrent editor's validation or a publication.
preview_cancel = ContextVar("preview_cancel", default=None)


def _preview_process(command, env, timeout, stop):
    require(not stop.is_set(), "integration.cancelled", "before compile")
    deadline = time.monotonic() + timeout
    with subprocess.Popen(command, encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        try:
            while True:
                require(not stop.is_set(), "integration.cancelled", "compile")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
                try:
                    stdout, stderr = proc.communicate(timeout=min(0.1, remaining))
                    return subprocess.CompletedProcess(command, proc.returncode, stdout, stderr)
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()


def toolkit(*args, timeout=45):
    exe = os.environ.get("NRTS_SYSML", "sysmlv2")
    env = {k: v for k, v in os.environ.items() if k not in ("SYSMLV2_MODEL_DIR", "SYSMLV2_LIB_DIR")}
    try:
        stop = preview_cancel.get()
        if stop is not None:
            return _preview_process([exe, *args], env, timeout, stop)
        return subprocess.run(
            [exe, *args],
            encoding="utf-8",
            capture_output=True,
            timeout=timeout,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Problem("kernel.unavailable", str(e)) from e


def check(text, compact=False):
    lib = os.environ.get("NRTS_LIB", "")
    require(
        lib and Path(lib).is_dir() and any(Path(lib).rglob("ScalarValues.kerml")),
        "kernel.library_missing",
        "Set NRTS_LIB to the SysML 2.0 library directory",
    )
    with tempfile.TemporaryDirectory() as temp:
        f = Path(temp) / "workspace.sysml"
        f.write_bytes(text.encode())
        p = toolkit("check", "--format", "json", "--strict", "--lib", lib, str(f))
        try:
            result = json.loads(p.stdout)
        except ValueError as error:
            raise Problem("kernel.failed", p.stderr[-400:]) from error
        require(
            p.returncode == 0 and not result["findings"],
            "sysml.invalid",
            [
                {k: i.get(k) for k in ("severity", "line", "col", "message")}
                for i in result["findings"][:12]
            ],
        )
        if compact:
            c = toolkit("convert", "--to", "compact-json", str(f))
            require(c.returncode == 0, "kernel.convert", c.stderr[-300:])
            return json.loads(c.stdout)
        return result["summary"]
