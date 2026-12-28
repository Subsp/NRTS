"""Host-owned preview of a verified network or an additive extension of its local draft."""
from . import layout, model_board, net_scope, refresh
from .kernel import digest, packed, require


ADD = "Model selected layout nets from "


def fingerprint(value):
    return digest(packed(value).encode())


class NetworkDraft:
    kind = "network"

    def __init__(self, w, state, data, base, doc, sha, member, requested, review):
        from .layout_update import pending
        require(w.roots is None and not w.frozen, "access.native", doc)
        self.doc, self.sha, self.member = doc, sha, member
        self.base, self.actor, self.workspace = base, w.actor, str(w.path)
        self.requested = net_scope.selection(requested)
        self.request = dict(network=dict(base=base, doc=doc, sha=sha, member=member,
                                         nets=self.requested), review=review)
        self.before = {}
        self.previous = None
        self.existing = set()
        previous = [r for r in model_board.catalog(state) if r["doc"] == doc and r["member"] == member]
        inputs = state
        if previous:
            require(len(previous) == 1 and "netScope" in previous[0], "layout.exists", member)
            ref, self.before, checked, old = model_board._check(w, state, doc, sha, member)
            require(not pending(state, self.before), "network.stale", member)
            require(not any(link["id"] in self.before and link.get("origin") != "layout"
                            for binding in state["bindings"].values() for link in binding["links"]),
                    "network.external", member)
            self.existing = set(old["netScope"]["networks"])
            self.previous = old["fileHash"]
            # Only the exact generated file validated above may be replaced.
            inputs = dict(state, items={k:x for k,x in state["items"].items() if k not in self.before},
                          native={f:s for f,s in state["native"].items() if f != ref["file"]})
        union = sorted(self.existing | set(self.requested))
        self.edit, self.info, self.anchors = layout._prepare(w, inputs, doc, sha, member, net_ids=union)
        self.edit["sha256"] = self.previous
        if previous:
            require(ref["file"] == self.info["file"] and old["board"] == self.info["board"],
                    "network.stale", member)
        self.rows = net_scope.replay(w, state, doc, data, self.info)
        self.added = [x for x in self.rows if x["net"] not in self.existing]
        self.intact = fingerprint(state["issues"])
        self.source = fingerprint([state["sources"][doc], state["bindings"][doc]])
        self.identity = fingerprint([self.request["network"], self.previous, self.info, self.anchors,
                                     self.rows, self.source, self.intact])

    def stage(self, w, state):
        """Detach only reproducible generated links, and only in the transaction's staging state."""
        require(self.added and self.source == fingerprint([state["sources"][self.doc], state["bindings"][self.doc]])
                and self.intact == fingerprint(state["issues"]) and self.workspace == str(w.path)
                and self.actor == w.actor, "network.changed", self.member)
        if self.before:
            require(all(state["items"].get(k) == item for k,item in self.before.items()),
                    "network.stale", self.member)
            binding = state["bindings"][self.doc]
            binding["links"] = [link for link in binding["links"]
                                if link["id"] not in self.before or link.get("origin") != "layout"]

    def finish(self, w, state, checks, preview):
        """Reconstruct after native compilation, including the exact endpoints and full proof multiset."""
        _, units, _, projected = model_board._check(w, state, self.doc, self.sha, self.member)
        require(projected == self.info and all(units.get(k) == old for k,old in self.before.items()),
                "network.stale", self.member)
        eligible = (self.intact == fingerprint(state["issues"]) and not checks["evidenceImpact"]["requiresReview"]
                    and not checks["routeChanges"] and not checks["verification"]["violated"])
        token = fingerprint([self.identity, self.workspace, self.actor, checks["modelHash"], checks["verification"],
                             checks["evidenceImpact"], checks["routeChanges"], fingerprint(state["issues"])])
        if not preview:
            require(eligible, "network.blocked", self.member)
            require(token == self.request["review"], "network.changed", self.member)
        return dict(eligible=eligible, review=token if eligible and preview else None)


def run(lib, key, w, job, preview):
    from .native import patch
    base,state = w.read()
    require(type(job["base"]) is int and base == job["base"], "edit.conflict", base)
    doc,member = job["doc"],job["member"]
    require(all(type(k) is str and 0 < len(k) <= 256 for k in (doc,member)), "library.request", "network")
    sha,data = refresh.read(lib, key, state, doc)
    require(sha == job["sha"], "source.stale", doc)
    plan = NetworkDraft(w, state, data, base, doc, sha, member, job["nets"], job.get("review"))
    info = plan.info
    common = dict(sha=sha, fileHash=info["fileHash"], components=info["components"], pads=info["pads"],
                  nets=info["nets"], connections=info["connections"], citations=info["citations"],
                  connectors=info["netScope"]["connectors"], outside=info["netScope"]["outside"], previous=len(plan.existing), added=plan.added,
                  scope="selected_design_nets_only", physicalApplicability="unknown", systemPortsAdded=0)
    if not plan.added:
        require(preview, "network.changed", member)
        return dict(common, eligible=False, unchanged=True, saved=False, revision=base)
    if not preview:
        require(job.get("fileHash") == info["fileHash"] and job.get("review"), "network.changed", member)
    result = patch(w, base, [plan.edit], ADD + doc, preview=preview,
                   layout=(plan.info,plan.anchors), layout_change=plan)
    if preview:
        # There is no before_save hook during a preview. Discard stale offers here as well.
        refresh.read(lib, key, state, doc)
    return dict(common, unchanged=False, saved=result["saved"], revision=result["revision"], **result["network"])
