"""Compare exact unresolved pad labels, without creating a Net or a connectivity claim."""
from collections import defaultdict

from .kernel import digest, packed, require

CODE = "native.pad_net_unresolved"
PAGE = 20
REFERENCES = 8
_CASE = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz")


def spelling_index(entities):
    """Only live, line-addressable declarations from this exact archive parse."""
    result = defaultdict(list)
    for _,e in entities.values():
        name = e.get("name")
        if e["kind"]!="Net" or not name:
            continue
        source=e["source"]
        line=source.get("recordLine")
        if type(line) is int and line>0:
            result[e["nativeMemberRef"],name.translate(_CASE)].append(dict(name=name,line=line,
                    archive=source["archiveMember"]))
    return result


def _label(fields_list, key):
    names = set()
    for fields in fields_list:
        values = [fields[name] for name in ("padNet", "netName") if name in fields]
        require(len(values) == 1 and isinstance(values[0], str) and values[0].strip(),
                "issue.label", key)
        names.add(values[0])
    require(len(names) == 1, "issue.label", key)
    return names.pop()


class Comparisons:
    """One request, one verified archive and one model revision. Never persist group membership."""
    def __init__(self, reader, w, base, doc):
        reader.check(w)
        rev, state = w.read()
        require(type(base) is int and base == rev, "investigation.stale", rev)
        require(isinstance(doc, str) and doc in state["bindings"], "issue.unlisted", base)
        self.reader, self.w, self.state, self.base, self.doc = reader, w, state, base, doc
        self.index = reader._archive(state, doc)
        self.cache = {}
        hits, entities, _, _, _, parser = self.index
        self.sha = state["bindings"][doc]["sha256"]
        active = {(e.get("nativeMemberRef"), e.get("name")) for _, e in entities.values() if e["kind"] == "Net"}
        self.spelling = spelling_index(entities)
        self.buckets = defaultdict(list)
        self.by_id = {}
        self.conflicting = set()
        self.tokens = {}
        for key, issue in state["issues"].items():
            if issue["source"] != doc or issue["kind"] != CODE:
                continue
            matches = hits.get((CODE, packed(issue["detail"]["record"])), ())
            require(len(matches) == 1, "issue.ambiguous" if matches else "issue.missing", key)
            hit = matches[0]
            unit, name = bucket = hit["memberRef"], _label((r["rawFields"] for r in hit["sources"]), key)
            require(bucket not in active, "issue.snapshot", key)
            self.by_id[key] = bucket
            self.buckets[bucket].append((key, hit["issueId"]))
        # A repeated definition has a different meaning from a missing definition.
        # Do not silently omit unresolved peers missing from the saved issue list.
        parsed = set()
        for (kind, _), entries in hits.items():
            if kind == CODE:
                parsed.update(e["issueId"] for e in entries)
            elif kind == "native.net_ambiguous":
                self.conflicting.update((e["memberRef"], e["recordKey"]) for e in entries)
        require(parsed == {ref for entries in self.buckets.values() for _, ref in entries}
                and len(parsed) == len(self.by_id), "issue.snapshot", doc)
        for bucket, entries in self.buckets.items():
            entries.sort()
            self.tokens[bucket] = digest(packed([doc, self.sha, parser, bucket, entries]).encode())

    def summaries(self):
        """All exact buckets in this document. Validate a real context for every member."""
        refs={}
        rows=[]
        for bucket,entries in self.buckets.items():
            member,label=bucket
            if member not in refs:
                item=self.reader._resolve(self.w,self.base,self.state,entries[0][0],self.index,None,cache=self.cache)
                unit=item["context"]
                require(unit["member"]==member and unit["nativeKind"]=="PCB","issue.member",member)
                raw=self.index[1][member][1]["source"]
                refs[member]=dict(title=unit.get("title") or "未题名版图",member=member,
                                  memberLine=raw.get("recordLine"),archive=raw["archiveMember"])
            rows.append(dict(**refs[member],label=label,token=self.tokens[bucket],total=len(entries),
                             doc=self.doc,sha=self.sha,definition=self._definition(bucket)))
        self.reader._current(self.w,self.base)
        return rows

    def section(self,token,offset,size):
        """Bound the displayed evidence and sort by literal source position, even for large groups."""
        matches=[b for b,t in self.tokens.items() if t==token]
        require(len(matches)==1,"issue.stale",self.base)
        bucket=matches[0]
        entries=self.buckets[bucket]
        require(type(offset) is int and type(size) is int and 0<=offset<len(entries)
                and 1<=size<=REFERENCES,"page.invalid",offset)
        def position(entry):
            key=entry[0]
            detail=self.state["issues"][key]["detail"]
            hit,=self.index[0][CODE,packed(detail["record"])]
            source=hit["sources"][0]
            return source["archiveMember"],source.get("recordLine") or 0,key
        ordered=sorted(entries,key=position)
        selected=self._verified(bucket,ordered[offset:offset+size])
        self.reader._current(self.w,self.base)
        return selected

    def _rows(self, bucket, offset=0):
        rows=self._verified(bucket,self.buckets[bucket][offset:offset+REFERENCES])
        return sorted(rows, key=lambda r: (r["target"]["line"], r["target"]["id"]))

    def _verified(self,bucket,entries):
        rows = []
        member, label = bucket
        for key, _ in entries:
            record = self.reader._resolve(self.w, self.base, self.state, key, self.index, None, cache=self.cache)
            c = record["context"]
            require(c["nativeKind"] == "PCB" and c["member"] == member
                    and _label((r["fields"] for r in record["records"]), key) == label, "issue.snapshot", key)
            rows.append(record)
        return rows

    def case_hints(self,bucket):
        # Never promote this list to a net assignment, even if it has one hit.
        member,label=bucket
        if bucket in self.conflicting:
            return []
        choices=self.spelling.get((member,label.translate(_CASE)),())
        return sorted((c for c in choices if c["name"]!=label),
                      key=lambda c:(c["archive"],c["line"],c["name"]))

    def _definition(self, bucket):
        return "ambiguous" if bucket in self.conflicting else "missing"

    def _target(self, bucket, traces):
        member, label = bucket
        ids = [r["target"]["id"] for r in traces]
        require(1 < len(ids) == len(self.buckets[bucket]) <= REFERENCES, "issue.group_size", len(ids))
        proof = digest(packed([self.tokens[bucket], [r["target"]["issue"] for r in traces],
                               self._definition(bucket)]).encode())
        scope = dict(doc=self.doc, sha=self.sha, member=member, group=proof)
        return dict(id=ids[0], issue=scope, file=self.doc, type="NativeIssueGroup", members=ids,
                    lookup=self.tokens[bucket],
                    path=f"{self.doc} · 同标注待查 · {label} · {len(ids)} 项")

    def selected(self, anchor, expected):
        require(isinstance(anchor, str) and anchor in self.by_id, "issue.stale", self.base)
        bucket = self.by_id[anchor]
        rows = self._rows(bucket)
        target = self._target(bucket, rows)
        require(target["id"] == anchor and expected == target["issue"], "issue.stale", anchor)
        self.reader._current(self.w, self.base)
        return target, {r["target"]["id"]: r for r in rows}, self._definition(bucket)

    def page(self, offset=0, focus=None):
        require(type(offset) is int and offset >= 0, "page.invalid", offset)
        if focus is not None:
            matches = [b for b in self.buckets if self.tokens[b] == focus]
            require(len(matches) == 1, "issue.stale", self.base)
            keys = matches
            size = len(self.buckets[keys[0]])
            start, step = offset, REFERENCES
        else:
            all_keys = sorted(self.buckets)
            size, start, step = len(all_keys), 0, PAGE
            keys = all_keys[offset:offset+PAGE]
        require(offset == 0 or offset < size, "page.invalid", offset)
        result = []
        for bucket in keys:
            records = self._rows(bucket, start)
            rows = [dict(**r["target"], designator=r["context"].get("designator"),
                         terminal=r["context"].get("terminal"), component=r["context"].get("component"),
                         pad=r["context"]["pad"]) for r in records]
            total = len(self.buckets[bucket])
            group = dict(label=bucket[1], member=bucket[0], token=self.tokens[bucket], total=total,
                         title=records[0]["context"]["title"], nativeKey=records[0]["context"]["nativeKey"],
                         definition=self._definition(bucket), rows=rows)
            if 1 < total <= REFERENCES:
                group["target"] = self._target(bucket, records)
            result.append(group)
        self.reader._current(self.w, self.base)
        return dict(revision=self.base, doc=self.doc, sha=self.sha, groups=result, total=len(self.buckets),
                    issues=len(self.by_id), next=offset+step if offset+step < size else None,
                    status="unresolved", connectivity="not_established")


def selection(reader, w, base, anchor, scope):
    return Comparisons(reader, w, base, scope.get("doc")).selected(anchor, scope)
