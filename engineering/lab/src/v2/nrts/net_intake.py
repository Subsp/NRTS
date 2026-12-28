"""Review complete native networks in one layout before projecting a draft.

Read only. Scopes are occurrence keys, never a guessed board, name or path.
The same placement reader and raw-row exclusions are used for the later
independent replay. A complete scope still needs a fresh compiler preview.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass

from . import layout, net_segments, placement
from .kernel import require
from .terminal_trace import _finish, _order

STATES = ("complete", "incomplete", "single", "empty")
MODES = ("all", "complete", "other") + STATES[1:]


@dataclass
class Review:
    summary: dict
    rows: list
    owners: dict

    def size(self, keys):
        """Exact deduplicated union of components, pads and nets, including folded connectors."""
        wanted = set(keys)
        components = set()
        pads = found = 0
        for row in self.rows:
            if row["net"] in wanted:
                require(row["state"] == "complete", "network.incomplete", row["net"])
                components.update(self.owners[row["net"]])
                pads += row["pads"]
                found += 1
        require(found == len(wanted), "network.selection", "network outside review")
        return dict(nets=found, components=len(components), pads=pads, items=found+len(components)+pads,
                    limit=layout.MAX_LAYOUT_ITEMS, withinBudget=layout.within_budget(len(components), pads, found))

    def page(self, mode="all", offset=0, limit=6):
        require(type(mode) is str and mode in MODES and type(offset) is int and offset >= 0
                and type(limit) is int and 1 <= limit <= 12, "network.page", "invalid filter or page")
        rows = [r for r in self.rows if mode == "all" or mode == r["state"]
                or (mode == "other" and r["state"] != "complete")]
        require(offset == 0 or offset < len(rows), "network.page", "invalid offset")
        end = min(offset+limit, len(rows))
        return dict(self.summary, mode=mode, offset=offset, total=len(rows),
                    next=end if end < len(rows) else None, rows=rows[offset:end])


def _review(raw, selected):
    # The occurrence filter selects candidate networks only. Every terminal,
    # including all other components, remains in their proof and size.
    owners = defaultdict(set)
    attached = defaultdict(set)
    loose = Counter()
    for part, ends in raw.contacts.items():
        for end in ends:
            if end["net"] is None:
                loose[part] += 1
            else:
                owners[end["net"]].add(part)
                if raw.refs[part]["ref"]:
                    attached[end["net"]].add(part)
    for key, gaps in raw.gaps.items():
        for e in gaps:
            if e["component"] is not None:
                owners[key].add(e["component"])
    names = Counter(v["name"] for v in raw.nets.values())
    rows = []
    for key, net in raw.nets.items():
        members = owners[key]
        if not selected.issubset(members):
            continue
        state = net["state"]
        gaps = raw.gaps.get(key, ())
        reason, line = (gaps[0]["reason"], gaps[0]["line"]) if gaps else (None, None)
        if names[net["name"]] != 1:
            state, reason, line = "incomplete", "duplicate_name", net["line"]
        elif net["name"] in raw.raw_vetoes:
            state = "incomplete"
            if not reason:
                reason, line = raw.raw_vetoes[net["name"]]
        elif state == "group":
            state = "complete"
        if state == "complete":
            require(len(members) == net["components"] >= 2 and not gaps and not net["issues"],
                    "network.incomplete", key)
        hidden = len(raw.connectors & members)
        rows.append(dict(net=key, name=net["name"], state=state, line=net["line"], index=net["index"],
                         pads=net["pads"], components=net["components"], connectors=hidden,
                         folded=len(members)-hidden < 2, reason=reason, gapLine=line,
                         # A gap may name a possible owner with no actual link to this net.
                         # Such a device is a search hit only, never a navigation anchor.
                         gapIndex=gaps[0]["index"] if gaps and gaps[0]["line"]==line else None,
                         occurrence=min(attached[key],default=None)))
    rows.sort(key=lambda r:(STATES.index(r["state"]), -r["components"], -r["pads"],
                            _order(r["name"]), r["line"], r["net"]))
    counts = Counter(r["state"] for r in rows)
    free = sum(loose[p] for p in selected) if selected else sum(loose.values())
    summary = dict(counts={s:counts[s] for s in STATES}, scoped=len(rows), layoutNets=len(raw.nets),
                   missingAssignments=free, unresolvedKeys=raw.issues["uncertainAssignments"],
                   parent=raw.parent, blockers=[] if raw.parent else ["layout.parent"],
                   components=[dict(id=k, ref=raw.refs[k]["ref"], line=raw.refs[k]["line"]) for k in sorted(selected)],
                   foldedComplete=sum(r["folded"] and r["state"]=="complete" for r in rows))
    # Counts are for the entire selected scope, independent of page and mode.
    # Keep the proof population separate from the default rendered population.
    summary["visibleComplete"] = counts["complete"] - summary["foldedComplete"]
    review = Review(summary, rows, owners)
    footprint = review.size(r["net"] for r in rows if r["state"] == "complete")
    summary["batch"] = footprint
    if not footprint["nets"]:
        summary["blockers"].append("network.incomplete")
    elif not footprint["withinBudget"]:
        summary["blockers"].append("layout.size")
    return review


def review(reader, w, base, doc, sha, member, *, components=None, cancelled=None, progress=None):
    """Resolve one layout or the intersection of up to two exact occurrences."""
    def step(i):
        require(cancelled is None or not cancelled.is_set(), "folder.cancelled", "revoked")
        if progress:
            progress(i, 3)

    step(0)
    ids = [] if components is None else components
    require(type(member) is str and member and type(ids) is list and len(ids) <= 2
            and all(type(p) is str and p for p in ids) and len(set(ids)) == len(ids),
            "network.selection", "zero, one or two distinct placement identifiers")
    state, data, index = reader._open(w, base, doc, sha)
    step(1)
    local = {k for k,v in index.items.items() if v["kind"] == placement.LAYOUT
             and v["member"] == member and v["ref"]}
    require(local and local.issuperset(ids), "placement.target", "identified components from one layout required")
    raw = net_segments._cached(reader, w, doc, member, min(local), state, data, index)
    step(2)
    reviewed = _review(raw, set(ids))
    reviewed.summary.update(base=base, source=doc, sha256=sha, member=member, readOnly=True,
                            compiled=False, originalReopened=True, scope="one_layout_complete_nets",
                            physicalContinuity="unknown", systemPortMapping="unknown", direction="unknown")
    _finish(reader, w, state, base, doc, sha)
    step(3)
    return reviewed


def inspect(reader, w, base, doc, sha, member, *, components=None, mode="all", offset=0, limit=6):
    """Structured public page. It confers no permission or model edit ticket."""
    return review(reader, w, base, doc, sha, member, components=components).page(mode, offset, limit)
