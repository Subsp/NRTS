"""Re-read narrowly scoped native issues from an explicitly authorized local archive."""
from collections import defaultdict
import io
from threading import Lock
from zipfile import BadZipFile, ZipFile

from .kernel import Problem, digest, packed, require
from .intake import source
from .sources import parse_design

KINDS = {"native.parent_unresolved": "父级归属待查", "native.parent_ambiguous": "父级归属歧义",
         "native.pad_net_unresolved": "焊盘归网待查", "native.pad_assignment_ambiguous": "焊盘分配歧义",
         "native.pad_owner_unresolved": "焊盘归属待查", "native.net_ambiguous": "网络定义歧义"}


def _index(raw, doc, sha):
    package = parse_design(raw, doc, large=True)
    require(package["sha256"] == sha and package["documentId"] == doc, "issue.snapshot", doc)
    issues, wanted, lines = defaultdict(list), defaultdict(set), {}
    for issue in package["issues"]:
        if issue["code"] not in KINDS:
            continue
        issues[issue["code"], packed(issue["recordKey"])].append(issue)
        for s in issue["sources"]:
            if s.get("recordLine"):
                wanted[s["archiveMember"]].add(s["recordLine"])
    with ZipFile(io.BytesIO(raw)) as z:
        for member, numbers in wanted.items():
            with io.BufferedReader(z.open(member),buffer_size=512*1024) as stream:
                for line, row in enumerate(stream, 1):
                    if line in numbers and row.strip():
                        text = row.decode("utf8").rstrip("\r\n")
                        lines[member, line] = dict(sha256=digest(row), excerpt=text[:1200], truncated=len(text) > 1200)
    entities, pads, owners = {}, defaultdict(list), defaultdict(list)
    for i, e in enumerate(package["entities"]):
        require(e["id"] not in entities, "issue.ambiguous", doc)
        entities[e["id"]] = (i, e)
        if e["kind"] == "Pad":
            pads[e["nativeMemberRef"], packed(e["nativeKey"])].append(e["id"])
    for i, f in enumerate(package["facts"], len(entities)):
        if f["predicate"] == "componentOwnsPad" and f["validationStatus"] == "verified":
            owners[f["nativeMemberRef"], f["objectRef"]].append((i, f))
    return issues, entities, pads, owners, lines, package["parserVersion"]


class IssueReader:
    """Cache one derived index. Verify archive bytes, database identity and snapshot rows on every access."""
    def __init__(self, library, key):
        self.library, self.key = library, key
        self.lock = Lock()
        self.cache = (None, None)

    def check(self, w):
        require(w.roots is None and not w.frozen and w.read_only
                and self.library.workspace(self.key).path == w.path, "investigation.scope", "catalog mismatch")

    def page(self, w, base, doc, offset):
        """Never guess record identities in the browser. Reparse once for a bounded page."""
        self.check(w)
        rev, state = w.read()
        require(type(base) is int and base == rev, "investigation.stale", rev)
        require(isinstance(doc, str) and type(offset) is int and offset >= 0, "page.invalid", base)
        keys = sorted(k for k, v in state["issues"].items() if v["source"] == doc and v["kind"] in KINDS)
        require(offset < len(keys), "page.invalid", offset)
        index = self._archive(state, doc)
        results = []
        for key in keys[offset:offset+40]:
            try:
                record = self._resolve(w, base, state, key, index, None)
            except Problem as error:
                if error.code not in {"issue.ambiguous", "issue.missing", "issue.pad", "issue.no_line",
                                     "issue.range", "issue.member"}:
                    raise
                results.append(dict(id=key, error=error.code))
                continue
            context, target = record["context"], record["target"]
            results.append(dict(**target, code=record["code"], designator=context.get("designator"),
                                terminal=context.get("terminal"), title=context["title"]))
        self._current(w, base)
        end = offset + len(results)
        return dict(revision=base, doc=doc, results=results, total=len(keys), next=end if end < len(keys) else None)

    def _current(self, w, base):
        self.check(w)
        with w.db() as db:
            require(db.execute("SELECT max(rev) FROM history").fetchone()[0] == base, "investigation.stale", base)

    def read(self, w, base, key, expected=None):
        self.check(w)
        rev, state = w.read()
        require(type(base) is int and base == rev, "investigation.stale", rev)
        issue = state["issues"].get(key) if isinstance(key, str) else None
        require(issue and issue["kind"] in KINDS and issue["id"] == key, "issue.unknown", base)
        index = self._archive(state, issue["source"])
        result = self._resolve(w, base, state, key, index, expected)
        self._current(w, base)
        return result

    def _archive(self, state, doc):
        b = state["bindings"].get(doc)
        require(b and b.get("snapshot") and b["ext"] in (".epro2", ".epro")
                and (doc in self.library.sources or b.get("inboxPath")) and doc in state["sources"], "issue.unlisted", doc)
        sha = b["sha256"]
        try:
            file = source(self.library, self.key, state, doc)
            require(file.suffix.lower() == b["ext"] and file.stat().st_size <= 40*1024**2, "source.stale", doc)
            raw = file.read_bytes()
            require(digest(raw) == sha, "source.stale", doc)
            with self.lock:
                if self.cache[0] != (doc, sha):
                    self.cache = ((doc, sha), _index(raw, doc, sha))
                return self.cache[1]
        except (OSError, BadZipFile, KeyError, ValueError, TypeError) as exc:
            raise Problem("issue.archive", doc) from exc

    def _resolve(self, w, base, state, key, index, expected, *, cache=None):
        issue = state["issues"][key]
        require(issue["id"] == key and digest(packed({k: v for k, v in issue.items() if k != "id"}).encode())[:24] == key,
                "issue.snapshot", key)
        doc, code = issue["source"], issue["kind"]
        sha = state["bindings"][doc]["sha256"]
        issues, entities, pads, owners, lines, parser = index
        native_key = packed(issue["detail"]["record"])
        found = issues.get((code, native_key), [])
        require(len(found) == 1, "issue.ambiguous" if found else "issue.missing", key)
        hit = found[0]
        member = hit["memberRef"]

        def saved(i, obj, field, ref):
            if cache is not None and i in cache:
                entry = cache[i]
            else:
                entry = next(w.source_rows(state["sources"][doc], i), None)
                if cache is not None:
                    cache[i] = entry
            require(entry and entry["locator"].get(field) == ref and entry["text"] == packed(obj),
                    "issue.snapshot", key)
            return obj

        def entity(uid):
            require(uid in entities, "issue.snapshot", key)
            i, obj = entities[uid]
            return saved(i, obj, "entity", uid)

        unit = entity(member)
        require(unit["kind"] == "NativeDesignMember", "issue.member", key)
        context = dict(member=member, nativeKind=unit["nativeKind"], nativeKey=unit["nativeKey"],
                       title=unit.get("title", ""), recordKey=hit["recordKey"])
        if code.startswith("native.pad_"):
            matches = pads.get((member, native_key), [])
            require(len(matches) == 1, "issue.pad", key)
            pad = entity(matches[0])
            context.update(pad=pad["id"], terminal=pad.get("terminalLabel", ""))
            ownership = owners.get((member, pad["id"]), [])
            if len(ownership) == 1:
                i, fact = ownership[0]
                saved(i, fact, "fact", fact["factId"])
                component = entity(fact["subjectRef"])
                require(component["kind"] == "Component" and component["nativeMemberRef"] == member,
                        "issue.member", key)
                context.update(component=component["id"], designator=component.get("designator", ""))
        records = []
        require(0 < len(hit["sources"]) <= 32, "issue.range", key)
        for s in hit["sources"]:
            loc = s["archiveMember"], s.get("recordLine")
            require(loc in lines, "issue.no_line", key)
            records.append(dict(archive=loc[0], line=loc[1], record=s["recordId"], fields=s["rawFields"],
                                **lines[loc]))
        proof = digest(packed([key, doc, sha, parser, hit["issueId"], context, records]).encode())
        scope = dict(doc=doc, sha=sha, member=member, proof=proof)
        require(expected is None or expected == scope, "issue.stale", key)
        label = " · ".join(str(x) for x in (doc, KINDS[code], context.get("designator"), context.get("terminal"),
                                          "行 " + str(records[0]["line"])) if x)
        target = dict(id=key, type="NativeIssue", file=doc, path=label, issue=scope, line=records[0]["line"])
        return dict(revision=base, target=target, code=code, context=context, records=records,
                    parserIssue=hit["issueId"], parser=parser, status="unresolved")
