"""Physical nets in one authorised design. Identity is never reconstructed from a display name."""
from collections import Counter, defaultdict
from io import BytesIO
from math import isfinite
from zipfile import ZipFile, BadZipFile
import json

from .. import board_view, native_quote, refresh
from ..kernel import require, Problem
from .pins import lookup, CODES


def _layers(data, scope):
    # Be conservative when there are multiple declarations for the same layer.
    seen = defaultdict(set)
    sources = defaultdict(list)
    with ZipFile(BytesIO(data)) as z:
        members = [m for m in z.infolist() if m.filename.endswith(".epru")]
        require(len({m.filename for m in members}) == len(members) and
                sum(m.file_size for m in members) <= 256 * 1024**2, "source.locator", "archive")
        for member in members:
            current = None
            with z.open(member) as rows:
                for line, raw in enumerate(rows, 1):
                    head, _, body = raw.rstrip(b"\r\n").partition(b"||")
                    if b"DOCHEAD" in head:
                        doc = json.loads(body.removesuffix(b"|"))
                        current = doc.get("docType"), doc.get("uuid")
                    elif current == scope and b"LAYER" in head:
                        h = json.loads(head)
                        if h.get("type") != "LAYER":
                            continue
                        typ, number = json.loads(h["id"])
                        require(typ == "LAYER" and type(number) is int, "source.locator", "layer")
                        record = json.loads(body.removesuffix(b"|"))
                        seen[number].add(record.get("layerType") if record else None)
                        sources[number].append((member.filename, line))
    return {i: ({"TOP":"顶层", "BOTTOM":"底层"}[next(iter(tags))], sources[i])
            for i, tags in seen.items() if len(tags) == 1 and tags <= {"TOP", "BOTTOM"}}


def _placement(x, y):
    if x is None or y is None:
        return "位置待核实"
    if y < .25:
        if x < .35:
            return "左上靠边" if x < .17 else "左上偏内"
        return "上方居中" if x < .65 else "右上方"
    if y > .75:
        return "左下方" if x < .35 else "下方居中" if x < .65 else "右下方"
    return "左侧中部" if x < .35 else "板面中部" if x < .65 else "右侧中部"


def _coordinate(value):
    return type(value) in (float, int) and abs(value) < 1e12 and isfinite(value)


def _ratio(value, values, invert=False):
    low, high = min(values), max(values)
    if high == low:
        return None
    v = (value - low) / (high - low)
    return round(1-v if invert else v, 6)


def positions(devices):
    """Describe relative placement in component extent, never an inferred PCB outline."""
    valid = [d for d in devices.values() if _coordinate(d["x"]) and _coordinate(d["y"])]
    xs, ys = [d["x"] for d in valid], [d["y"] for d in valid]
    for d in devices.values():
        x = y = None
        if _coordinate(d["x"]) and _coordinate(d["y"]):
            x, y = _ratio(d["x"], xs), _ratio(d["y"], ys, True)
        d.update(rx=x, ry=y, position=_placement(x, y))


def labels(group):
    """Keep the legend concise; coincident parts stay ambiguous for text selection."""
    counts = Counter((p["title"], p["side"], p["position"]) for p in group)
    for p in group:
        label = p["position"]
        if counts[p["title"],p["side"],label] > 1 and p["rx"] is not None and p["ry"] is not None:
            label += f' · 横 {p["rx"]:.1%} 纵 {p["ry"]:.1%}'
        p["where"] = p["side"] + " · " + label


class Copper:
    def __init__(self, d, design, *, catalog=CODES):
        self.d, self.design, self.catalog = d, dict(design), catalog
        self.doc = design["doc"]
        self.keys = {}
        self.groups = {}
        rows = board_view._read(d.w, d.rev, self.doc, design["sha"])
        v = board_view.project(rows, **design, identities=self.keys)
        self.board = v
        self.parts = {p["id"]: p for p in v["components"]}
        self.nets = {n["id"]: n for n in v["nets"]}
        self.scope = self.keys[design["member"]]
        self.archive = v["archive"]
        require(d.state["bindings"][self.doc]["ext"] == ".epro2" and self.scope[0] == "PCB",
                "view.member", "native modern layout required")
        data = self.check()
        try:
            self._read(data)
        except (BadZipFile, KeyError, IndexError, ValueError, TypeError, AttributeError, RuntimeError) as exc:
            raise Problem("source.locator", "native contacts") from exc
        board_view._head(d.w, d.rev)

    def check(self):
        d = self.d
        sha, data = refresh.read(d.lib, d.key, d.state, self.doc)
        require(sha == self.design["sha"], "source.stale", self.doc)
        return data

    def _read(self, data):
        layers = _layers(data, self.scope)
        wanted = set()
        for p in self.parts.values():
            label = p["label"]
            wanted.add((self.archive, p["line"]))
            if label.get("model"):
                wanted.update([(label["linkArchive"], label["linkLine"]), (label["archive"], label["line"])])
        for net in self.nets.values():
            wanted.add((self.archive, net["line"]))
            wanted.update((self.archive, e["line"]) for e in net["ends"])
        require(0 < len(wanted) <= 60000, "view.size", "physical span")
        found = native_quote._records(data, wanted)
        self.devices = {}
        for uid, p in self.parts.items():
            native = self.keys[uid]
            own, head, loc, _ = found[self.archive, p["line"]]
            require(own == self.scope == native[:2] and head["type"] == "COMPONENT"
                    and head["id"] == native[2], "source.locator", "component placement")
            side, records = layers.get(loc.get("layerId"), ("板层待核实", []))
            label = p["label"]
            model = label.get("model", "")
            if model:
                a, link, item, _ = found[label["linkArchive"], label["linkLine"]]
                b, meta, fields, _ = found[label["archive"], label["line"]]
                require(a == own and link["type"] == "ATTR" and item["parentId"] == native[2]
                        and item["key"] == "Device" and item["value"] == label["device"]
                        and b == ("DEVICE", label["device"]) and meta["type"] == "META"
                        and fields["title"][:160] == model, "source.locator", "device binding")
                if fields["title"] != model:
                    model = ""
            self.devices[uid] = dict(id=uid, original=native[2], side=side, layerRecords=records,
                model=model, connector=bool(label.get("connector")), ref=p["ref"], line=p["line"],
                x=loc.get("x"), y=loc.get("y"), index=p["index"], label=label)
        # Local presentation aliases belong to a single snapshot. They never affect lookups.
        aliases = getattr(self.d.lib, "view_aliases", {})
        for uid, device in self.devices.items():
            name = aliases.get((self.design["sha"], self.design["member"], uid))
            if type(name) is str and 0 < len(name) <= 140:
                device["alias"] = name
        positions(self.devices)
        self.contacts = {}
        for nid, n in self.nets.items():
            owner, head, _, _ = found[self.archive, n["line"]]
            require(owner == self.scope and head["type"] == "NET" and
                    json.loads(head["id"]) == ["NET", n["name"]] and
                    self.keys[nid] == (owner[1], n["name"]), "source.locator", "net")
            for e in n["ends"]:
                device = self.devices[e["part"]]
                owner, head, fields, _ = found[self.archive, e["line"]]
                key = self.keys[e["pad"]]
                require(owner == self.scope and head["type"] == "PAD_NET" and fields["padNet"] == n["name"]
                        and len(key) == 3 and key[:2] == (owner[1], device["original"])
                        and json.loads(head["id"]) == ["PAD_NET", key[1], e["number"], key[2]]
                        and e["pad"] not in self.contacts, "source.locator", "pad ownership")
                info = lookup(device["model"], e["number"], self.catalog)
                self.contacts[e["pad"]] = {**info, **e, "net":nid, "direction":None}
                self.groups.setdefault(info["group"], set()).add(nid)

    def on(self, net):
        require(net in self.nets, "view.entity", "network")
        devices = {}
        for row in self.nets[net]["ends"]:
            p = self.contacts[row["pad"]]
            actor = devices.setdefault(p["part"], dict(self.devices[p["part"]], title=p["title"],
                group=p["group"], contacts=[]))
            actor["contacts"].append(p)
        labels(devices.values())
        for d in devices.values():
            d["contacts"].sort(key=lambda p:(p["role"], p["number"], p["pad"]))
        return sorted(devices.values(), key=lambda x: (x["group"], x["side"], x["where"], x["id"]))

    def proof(self, pad):
        self.check()
        c = self.contacts[pad]
        d = self.devices[c["part"]]
        n = self.nets[c["net"]]
        return dict(**self.design, archive=self.archive, component=d["id"], network=n["id"],
                    netLine=n["line"], pad=pad, pin=c["pin"], pinLine=c["pinLine"], padLine=c["line"],
                    placement=d["line"], layers=d["layerRecords"], original=d["original"], model=d["model"],
                    deviceLink=d["label"].get("linkLine"), modelLine=d["label"].get("line"), contact=c["number"],
                    citation=c["citation"], role=c["role"], reference=d["ref"], title=n["name"], signal=c.get("signal"))

    def tagged(self, roles):
        # A question about the exposed functions is an intersection of reviewed
        # (group, role) sets. Multiple qualifying nets are a question for the user.
        matches = defaultdict(set)
        for c in self.contacts.values():
            matches[c["group"], c["role"]].add(c["net"])
        return set.intersection(*(matches[key] for key in roles)) if roles else set()

    def common(self, groups):
        sets = [self.groups.get(name, set()) for name in groups]
        return set.intersection(*sets) if sets else set()
