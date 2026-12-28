"""Bind analysis to native values, named references and a separately proven structural path."""
from decimal import Decimal
import re

from .. import native
from ..kernel import Problem


def read_values(g, expected):
    units = {g.items[k]["path"]: (k,u) for k,u in expected.items() if k in g.items}
    results = {}
    def batch(names):
        if not names:
            return
        try:
            result = native.evaluate_snapshot(g.s, g.rev, names)
        except Problem:
            if len(names) > 1:
                # A single unbound expression must not hide the other independent values.
                cut = len(names)//2
                batch(names[:cut])
                batch(names[cut:])
            return
        if result["truncated"]:
            return
        for line in result["output"].splitlines():
            name, sep, raw = line.partition(" = ")
            if not sep or name not in names:
                continue
            uid, unit = units[name]
            value = re.fullmatch(r"([-+]?\d+(?:\.\d+)?(?:[eE][+-]?\d{1,2})?) \["+unit+r"\]", raw)
            if value:
                results[uid] = Decimal(value[1]) if uid not in results else None
    batch(list(units))
    return results


def _amount(v, dp=False):
    if v is None:
        return None
    if dp:
        # Never round a real shortfall into a zero or a positive difference.
        if v and abs(v) < Decimal(".005"):
            return format(v, "f")
        return format(v, ".2f")
    return format(v.normalize(), "f")


def _verdict(g, key, refs):
    if not key or not set(refs) <= set(g.items[key]["references"]):
        return None
    rule = g.items[key]
    found = [r for r in g.verification if r["kind"] == rule["metaclass"] and
             r["file"] == rule["file"] and r["name"] == rule["name"]]
    return found[0]["status"] if len(found) == 1 else None


def check(g):
    """Continuous operating conditions only. No real-world or start-up verdict."""
    voltage = g.example("powerUnit::voltage")
    power = g.example("driveBoard::motor::inputPower")
    demand = g.example("InstrumentBench::continuousDemand")
    gauges = [(g.example("protectionPanel::"+p), g.example("protectionPanel::"+p+"::ratedCurrent"),
               g.example("InstrumentBench::"+p+"Ampacity")) for p in ("fuse","shunt")]
    expected = {voltage:"V", power:"W", demand:"A", **{uid:"A" for _,uid,_ in gauges}}
    values = read_values(g, expected)
    v, watts, current = (values.get(uid) for uid in (voltage,power,demand))
    required = [voltage,power]
    missing = []
    if v is None or v <= 0:
        missing.append("有效供电电压")
    if watts is None or watts < 0:
        missing.append("电机输入功率")
    if not missing:
        if (current is None or not demand or not set(required) <= set(g.items[demand]["references"])
                or current < 0 or abs(watts/v - current) > max(Decimal("1e-9"), abs(current)*Decimal("1e-9"))):
            missing.append("可核对的连续电流公式")
    if missing:
        current = None
    source = g.example("powerUnit::supply")
    load = g.example("driveBoard::motor::feed")
    steps = g.path(source,load)
    through = {s[k]["owner"] for s in steps for k in ("start","end")}
    connected = bool(steps) and all(g.edges[s["id"]]["domain"]=="electrical" for s in steps)
    if connected and not all(part in through for part,_,_ in gauges):
        connected = False
    result = []
    for part, uid, key in gauges:
        rating = values.get(uid)
        verdict = _verdict(g, key, [demand,uid])
        delta = None
        if current is not None and rating is not None and verdict in ("satisfied","violated"):
            delta = rating - current
            if (delta >= 0) != (verdict == "satisfied"):
                delta = None
        result.append(dict(part=part, id=uid, rule=key, rated=_amount(rating), margin=_amount(delta,True),
            applied=connected and delta is not None, verdict=verdict if delta is not None else "unknown"))
    return dict(connected=connected, path=[x["id"] for x in steps], missing=missing,
        inputs=[dict(id=voltage, value=_amount(v), unit="伏", name="电源输出电压"),
                dict(id=power, value=_amount(watts), unit="瓦", name="电机输入功率")],
        demand=dict(id=demand, value=_amount(current,True), unit="安", name="连续电流"),
        ratings=result, scope="连续工况", startup="未知", measured=False)
