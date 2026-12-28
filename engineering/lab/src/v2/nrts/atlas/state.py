"""Small reversible viewport state. It contains no editable model or approval capability."""
from dataclasses import dataclass, replace
import re


@dataclass(frozen=True)
class Focus:
    view: str
    key: str = ""
    group: str = ""
    net: str = ""
    all_parts: bool = False
    folded: tuple = ()
    pair: tuple = ()
    page: int = 0
    scope: str = ""
    source: bool = False
    details: bool = False
    full_name: bool = False
    # The containing part, selected entity and filter are independent. Navigation
    # can then restore a sibling group after the user inspects a port or source.
    facet: str = "structure"
    anchor: str = ""
    section: str = ""
    slice: int = 0
    citation: int = 0
    explicit: bool = False
    chunk: int = 0

    def select(self, key):
        return replace(self, key=key, source=False, details=False, full_name=False, citation=0, explicit=bool(key))


def words(text):
    return re.sub(r"[\s，。！？,.、?！!·：:「」“”《》/]+", "", text).casefold()


def action(title, say=None, **kw):
    return dict(title=title, say=say or title, **kw)


def target(uid, title, **kw):
    return dict(id=uid, title=title, say="定位"+title, **kw)


def row(uid, title, cells, **kw):
    kw.setdefault("say","定位"+title)
    return dict(id=uid, title=title, cells=cells, **kw)


def page(title, view, subtitle="", **kwargs):
    return dict(kind="atlas", view=view, title=title, subtitle=subtitle, nodes=[], links=[], groups=[],
                rows=[], nav=[], tools=[], choices=[], columns=[], evidence=[], headers=[], filters=[],
                hidden=[], selection=None, note="", **kwargs)


def finish(result, focus, candidates, default=None, *, first=True):
    """A single selection shared by every panel. Disallow stale or invisible keys."""
    lookup = {x["id"]: x for x in candidates}
    choice = lookup.get(focus.key) or lookup.get(default)
    if not choice and lookup and first:
        choice = next(iter(lookup.values()))
    if choice:
        result["selection"] = {k:v for k,v in choice.items() if k in (
            "id", "title", "say", "detail", "domain", "left", "right", "owner", "net", "where", "current",
            "group", "part", "kind", "location", "witnesses", "directionSources", "role", "refName", "status", "localDesign")}
    result["selectable"] = list(lookup.values())
    result["showSource"] = bool(focus.source and choice)
    result["details"] = focus.details
    return result


def unique_targets(candidates):
    opts = []
    seen = set()
    for item in candidates:
        if item["id"] not in seen:
            seen.add(item["id"])
            opts.append(item)
    return opts
