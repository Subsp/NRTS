"""Map exact register terms to declared native feature specializations. Never derive role from magnitude."""
from collections import defaultdict
from decimal import Decimal
import re

from .kernel import UNITS

# Canonical role -> (displayed source vocabulary, admissible units, applicable owner).
SCHEMA = {
    "steadyElectricalInputPower": ("稳态电输入功率", ("W",), "DirectLoad"),
    "steadyLoadVoltage": ("负载端稳态电压", ("V",), "DirectLoad"),
    "shaftOutputPower": ("轴端输出功率", ("W",), "DirectLoad"),
    "startupCurrent": ("启动电流", ("A",), "DirectLoad"),
    "startupDuration": ("启动持续时间", ("s",), "DirectLoad"),
    "stallCurrent": ("堵转电流", ("A",), "DirectLoad"),
    "stallDuration": ("堵转持续时间", ("s",), "DirectLoad"),
    "steadyCurrentLimit": ("稳态电流上限", ("A",), "SeriesPath"),
    "startupCurrentLimit": ("启动电流上限", ("A",), "SeriesPath"),
    "startupDurationLimit": ("启动允许持续时间", ("s",), "SeriesPath"),
    "stallCurrentLimit": ("堵转电流上限", ("A",), "SeriesPath"),
    "stallDurationLimit": ("堵转允许持续时间", ("s",), "SeriesPath"),
    "shaftDiameter": ("轴直径", ("mm", "m"), "Mechanical"),
    "requiredBore": ("要求孔径", ("mm", "m"), "Mechanical"),
    "beamDiameter": ("光束直径", ("mm", "m"), "Optical"),
    "specifiedBeamDiameter": ("指定光束直径", ("mm", "m"), "Optical"),
    "voltageDelivered": ("供给电压", ("V",), "Electrical"),
    "voltageLimit": ("输入电压上限", ("V",), "Electrical"),
    "pressureDelivered": ("供给压力", ("Pa",), "Fluid"),
    "pressureLimit": ("压力上限", ("Pa",), "Fluid"),
    "dataBits": ("发送位宽", ("bit", "位"), "Software"),
    "acceptedBits": ("接收位宽上限", ("bit", "位"), "Software"),
    "temperature": ("工作温度", ("K",), "Thermal"),
    "minimumTemperature": ("最低温度", ("K",), "Thermal"),
}
TERMS = {term: k for k, (cn, units, target) in SCHEMA.items() for term in (cn, k)}
ENDS = {k:v for v,cn in (("DirectSource","直流电源"), ("Terminal","中间端子"),
                          ("DirectLoad","直流负载")) for k in (v, cn)}
SERIES = ("直流串联", "SeriesPath")


def circuit_error(values, relation, domain):
    if not any(values.get(k) for k in ("circuit","from_role","to_role")):
        return ""
    if (values.get("circuit") not in SERIES or domain != "Electrical" or relation == "flow"
            or not all(values.get(k) in ENDS for k in ("from_role","to_role"))):
        return "circuit"
    if not values.get("condition") or not values.get("basis"):
        return "operating_scope"
    return ""


def target(values):
    owner = values.get("object_id") or ""
    terminal = values.get("terminal") or ""
    edge = values.get("connection_id") or ""
    if edge and not owner and not terminal:
        return (edge,)
    if owner and terminal and not edge:
        return owner, terminal


def parameter_error(values):
    if not values.get("condition") or not values.get("basis"):
        return "operating_scope"
    key = target(values)
    if not key:
        return "parameter_target"
    term = TERMS.get(values.get("property"))
    if not term:
        return "parameter_role"
    name, units, kind = SCHEMA[term]
    if (len(key) == 1) != (kind == "SeriesPath"):
        return "parameter_target"
    return quantity_error(term,values.get("value"),values.get("unit"))


def quantity_error(term, value, unit):
    _, units, kind = SCHEMA[term]
    if unit not in units:
        return "parameter_unit"
    if type(value) is not str:
        return "parameter_value"
    pattern = r"[1-9][0-9]{0,8}" if kind == "Software" else r"(?:0|[1-9][0-9]{0,13})(?:\.[0-9]{1,14})?"
    if not re.fullmatch(pattern, value) or Decimal(value) <= 0:
        return "parameter_value"
    return ""


def declaration(term, value, unit):
    """Render one bounded, checked native quantity. No source expressions from the caller."""
    from .kernel import require
    require(term in SCHEMA and not quantity_error(term,value,unit),"study.quantity",term)
    if SCHEMA[term][2]=="Software":
        return "ScalarValues::Integer", value
    return "ISQ::"+UNITS[unit], value+" [SI::"+unit+"]"


def circuit_types(links, endpoints, wires, skip):
    """Reject all links at a contradictory terminal. No guessed source role or direction."""
    roles = defaultdict(set)
    for key, link in links.items():
        if not link.get("circuit"):
            continue
        for side in ("from","to"):
            roles[link[side+"_id"],link[side+"_port"]].add(ENDS[link[side+"_role"]])
    conflicts = {key for end,values in roles.items() if len(values) > 1 or
                 any(item for _,_,item in endpoints[end]) for key,_,_ in endpoints[end]}
    for key in sorted(conflicts):
        skip(wires[key],"terminal_circuit")
        del links[key]
    return {end:next(iter(opts)) for end,opts in roles.items() if len(opts) == 1
            and any(k in links and links[k].get("circuit") for k,_,_ in endpoints[end])}


def parameters(entries, terminals, links, endpoints, skip):
    """Only bind a quantity at its exact in-scope target; never combine different owners."""
    buckets = defaultdict(list)
    invalid = set()
    for doc, idx, row in entries:
        fields = row["fields"]
        key = target(fields)
        term = TERMS.get(fields.get("property"))
        rec = [(doc,idx,row)]
        if row.get("invalid"):
            # A contradictory or malformed cell cannot silently leave a positive result
            # from another record for the same target and property.
            if key and term:
                invalid.add((key,term))
            skip(rec,row["invalid"])
            continue
        _, units, kind = SCHEMA[term]
        if len(key) == 1:
            match = links.get(key[0],{}).get("circuit") in SERIES
        elif kind == "DirectLoad":
            match = terminals.get(key) == kind
        else:
            domain = endpoints[key][0][1] if key in endpoints else None
            match = domain == kind or (domain == "Data" and kind == "Software")
        if not match:
            skip(rec,"parameter_owner")
            continue
        buckets[key,term].extend(rec)
    result = defaultdict(list)
    for (key,term),rows in sorted(buckets.items()):
        # Preserve precision and units. Even possible unit conversions need a separate proof.
        if (key,term) in invalid or len({(r["fields"]["value"],r["fields"]["unit"]) for _,_,r in rows}) != 1:
            skip(rows,"parameter_conflict")
            continue
        values = rows[0][2]["fields"]
        unit = values["unit"]
        value = values["value"]
        label = SCHEMA[term][0]
        dtype,literal = declaration(term,value,unit)
        code = f"attribute '{label}' : {dtype} :> NRTSOperating::{term} = {literal};"
        result[key].append((label, code, value+" "+unit, rows))
    return result
