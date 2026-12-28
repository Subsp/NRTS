"""One reviewed transaction per bounded folder. Paths come from the host and directory entries only."""
from collections import Counter
from itertools import islice
import csv
import os
from pathlib import Path
import stat
import time
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from .kernel import Problem, digest, packed, require
from .sources import MAX, prepare_import

MAX_ENTRIES = 4096
MAX_INDEX = 250000  # independent ceiling on the number of in-memory descriptors
MAX_DEPTH = 24
MAX_BYTES = 256 * 1024**2
MAX_NEW = 256
STARTER = {"Workshop.sysml": "package '自主设计' {\n}\n"}


def _plain(st):
    return not getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT


def root(lib, key, *, pinned=None):
    from .library import _child, _identity
    cfg = lib.projects[key]
    # A sealed board review can reopen its exact startup files. It cannot list or
    # attach the directory, accept arbitrary paths or follow a replacement.
    sealed = (pinned is not None and identity(pinned) in cfg.get("review_sources", {})
              and tuple(pinned) == cfg["review_sources"][identity(pinned)][0])
    require(cfg.get("inbox") and (cfg["draft"] or sealed), "folder.disabled", "no approved source directory")
    if "approved" in cfg:
        from .launcher import local_directory
        p = local_directory(cfg["approved"])
    else:
        p = _child(lib.root, cfg["inbox"], True)
    require(_plain(p.lstat()) and _identity(p) == cfg["inbox_id"], "folder.replaced", cfg["inbox"])
    return p


def identity(parts):
    return "doc_" + digest(packed(parts).encode())[:24]


def resolve(lib, key, parts):
    from .library import _child
    require(isinstance(parts, list) and 0 < len(parts) <= MAX_DEPTH, "folder.path", "depth")
    p = root(lib, key, pinned=parts)
    for i, name in enumerate(parts):
        p = _child(p, name, i + 1 != len(parts))
        require(_plain(p.lstat()), "folder.link", name)
    return p


def source(lib, key, state, doc):
    from .library import _child
    binding = state["bindings"].get(doc, {})
    parts = binding.get("inboxPath")
    if parts is None:
        require(doc in lib.sources, "library.source", "unlisted document")
        return _child(lib.root, lib.sources[doc])
    require(identity(parts) == doc and binding.get("inbox") == lib.projects[key].get("inbox"),
            "library.source", "unlisted document")
    cfg = lib.projects[key]
    if not cfg["draft"]:
        require(cfg.get("review_sources",{}).get(doc)==(tuple(parts),binding["sha256"]),
                "folder.disabled","not a pinned file")
    return resolve(lib, key, parts)


def entries(folder, progress=None):
    # Report rejected paths without traversing a junction, symlink or special file.
    left = MAX_INDEX

    def walk(p, prefix):
        nonlocal left
        try:
            with os.scandir(p) as it:
                children = []
                for e in it:
                    require(left > 0, "folder.limit", MAX_INDEX)
                    if progress and (MAX_INDEX-left)%MAX_ENTRIES==0 and left!=MAX_INDEX:
                        progress(MAX_INDEX-left,MAX_INDEX,"")
                    left -= 1
                    children.append(e.name)
        except OSError:
            yield prefix, "unreadable"
            return
        for name in sorted(children):
            parts = [*prefix, name]
            path = p / name
            try:
                st = path.lstat()
                if stat.S_ISLNK(st.st_mode) or not _plain(st) or path.resolve(strict=True) != path:
                    yield parts, "linked"
                elif stat.S_ISDIR(st.st_mode):
                    if len(parts) >= MAX_DEPTH:
                        yield parts, "depth"
                    elif name.casefold() in {".git", ".svn", ".hg"}:
                        yield parts, "excluded"
                    else:
                        yield from walk(path, parts)
                elif not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                    yield parts, "linked"
                else:
                    yield parts, None
            except OSError:
                yield parts, "unreadable"

    yield from walk(folder, [])


def listing(folder, progress=None):
    # Publish only a complete manifest. Counts and the approval fingerprint
    # must cover later batches, including rejected files and duplicates.
    stream = entries(folder, progress)
    rows = []
    while batch := list(islice(stream, MAX_ENTRIES)):
        rows.extend(batch)
    return rows


def _read(lib, key, parts, remaining):
    path = resolve(lib, key, parts)
    cap = 40 * 1024**2 if path.suffix.lower() in (".epro", ".epro2") else MAX
    st = path.lstat()
    require(st.st_size <= cap, "source.size", cap)
    require(st.st_size <= remaining, "folder.budget", MAX_BYTES)
    with path.open("rb") as stream:
        check = os.fstat(stream.fileno())
        require(os.path.samestat(st, check) and stat.S_ISREG(check.st_mode) and check.st_nlink == 1,
                "source.stale", parts[-1])
        data = stream.read(min(cap, remaining) + 1)
        after = os.fstat(stream.fileno())
    require(len(data) == st.st_size == after.st_size and st.st_mtime_ns == after.st_mtime_ns
            and os.path.samestat(after, resolve(lib, key, parts).lstat()), "source.stale", parts[-1])
    config=lib.projects[key]
    if not config["draft"]:
        require(config.get("review_sources",{}).get(identity(parts))==(tuple(parts),digest(data)),
                "source.stale",parts[-1])
    return data


def _read_rows(lib, key, listing, progress):
    """Share path checks and the total byte budget with acquisition and revalidation."""
    from .library import EXTENSIONS
    sizes = 0
    for number, (parts, reason) in enumerate(listing):
        if progress:
            progress(number, len(listing), "/".join(parts))
        path = "/".join(parts) or "."
        ext = Path(path).suffix.lower()
        row = dict(path=path, status=reason or "unsupported")
        data = None
        if not reason and ext in EXTENSIONS:
            try:
                data = _read(lib, key, parts, MAX_BYTES - sizes)
                sizes += len(data)
                row.update(sha=digest(data), bytes=len(data), doc=identity(parts))
            except Problem as error:
                row.update(status="rejected", error=error.code)
            except (OSError, UnicodeError, ValueError, RuntimeError, OverflowError) as error:
                row.update(status="unreadable" if isinstance(error, OSError) else "rejected",
                           error="source." + type(error).__name__)
        yield parts, row, data, ext


def fingerprints(lib,key,progress=None):
    """Pin recognised bytes without parsing or opening an excluded file."""
    rows=[r for _,r,_,_ in _read_rows(lib,key,listing(root(lib,key),progress),progress)]
    return rows,digest(packed([digest(packed(r).encode()) for r in rows]).encode())


def witness(lib, key, progress=None):
    """Only recognise unchanged supported bytes. Never open a skipped or unsupported file."""
    return fingerprints(lib,key,progress)[1]


def _plan(lib, key, base, state, preview, cache, progress):
    from pypdf.errors import PdfReadError
    folder = root(lib, key)
    blocks, pending, rows, pins = {}, [], [], []
    known = {b["sha256"]: doc for doc, b in state["bindings"].items()}
    old = {k: v for k, v in state["bindings"].items() if v.get("inbox") == folder.name}
    entries_list = listing(folder,progress)
    for parts, row, data, ext in _read_rows(lib,key,entries_list,progress):
        pins.append(digest(packed(row).encode()))
        rows.append(row)
        doc = identity(parts)
        old.pop(doc, None)
        if data is None:
            continue
        sha = row["sha"]
        try:
            previous = state["bindings"].get(doc)
            if previous:
                require(previous.get("inboxPath") == parts and previous.get("inbox") == folder.name,
                        "folder.collision", doc)
                row.update(status="unchanged" if previous["sha256"] == sha else "changed",
                           previous=previous["sha256"])
                continue
            require(doc not in lib.sources, "folder.collision", doc)
            if sha in known:
                row.update(status="duplicate", sameAs=known[sha])
                continue
            if len(pending) >= MAX_NEW:
                row.update(status="deferred",error="folder.count")
                continue
            # Cache only host-parsed, immutable inputs to this single-use ticket.
            # Approval reopens all paths, hashes the bytes and checks the inventory again.
            if cache is not None and (doc, sha) in cache:
                change, chunks, desc, issues = cache[doc, sha]
                require(all(digest(block) == h for h, block in chunks.items()), "source.block_integrity", doc)
            else:
                change, chunks, desc, issues = prepare_import(base, doc, data, ext, ext in (".epro", ".epro2"), True)
                if preview and cache is not None:
                    cache[doc, sha] = change, chunks, desc, issues
            blocks.update(chunks)
            pending.append((doc, parts, change))
            known[sha] = doc
            row.update(status="ready", records=desc["count"], issues=issues, content=digest(packed(desc).encode()))
        except Problem as error:
            row.update(status="rejected", error=error.code)
        except (OSError, UnicodeError, ValueError, TypeError, KeyError, IndexError, BadZipFile, ParseError,
                csv.Error, PdfReadError, RuntimeError, OverflowError) as error:
            row.update(status="unreadable" if isinstance(error, OSError) else "rejected",
                       error="source." + type(error).__name__)
    for doc, b in sorted(old.items()):
        rows.append(dict(path="/".join(b["inboxPath"]), doc=doc, status="missing", previous=b["sha256"]))
    require(sum(map(len, blocks.values())) <= MAX_BYTES, "folder.budget", MAX_BYTES)
    return folder, rows, digest(packed(pins).encode()), pending, blocks, len(entries_list)


def observe(lib,key,w,base,progress=None):
    """Return inventory data only. No workspace mutation, transaction or ticket."""
    rev,state=w.read()
    require(type(base) is int and rev==base, "edit.conflict", rev)
    require(w.read_only and w.roots is None and not w.frozen and lib.projects[key]["draft"]
            and w.path==lib.workspace(key).path, "access.ingest", "scoped read-only inspection")
    _, rows, observed, _, _, _ = _plan(lib,key,base,state,True,None,progress)
    return rows,observed


def batch(lib, key, w, job, preview, progress=None):
    base, state = w.read()
    require(type(job["base"]) is int and base == job["base"], "edit.conflict", base)
    require(not w.read_only and w.roots is None and not w.frozen, "access.ingest", "trusted host only")
    require("native" in state or not (state["items"] or state["retired"]), "native.separate_workspace", base)
    cache = {} if preview else job.get("_cache", {})
    # Keep at most one interrupted preview in this host. No path, parsed
    # block or prior approval can bypass the fresh walk and byte checks.
    scope=(key,base)
    if preview:
        with lib.lock:
            saved=lib.interrupted_scan
            if saved and saved[1]<=time.monotonic():
                lib.interrupted_scan=None
            elif saved and saved[0]==scope:
                cache=saved[2]
                lib.interrupted_scan=None
    try:
        folder,rows,_,pending,blocks,count = _plan(lib,key,base,state,preview,cache,progress)
    except Problem as error:
        if preview and error.code=="folder.cancelled" and cache and len(cache)<=MAX_NEW and sum(
                len(b) for _,chunks,_,_ in cache.values() for b in chunks.values())<=MAX_BYTES:
            with lib.lock:
                lib.interrupted_scan=(scope,time.monotonic()+600,cache)
        raise
    if preview:
        cache={(r["doc"],r["sha"]):cache[r["doc"],r["sha"]] for r in rows if r["status"]=="ready"}
    starter = (dict(STARTER) if pending and "approved" in lib.projects[key]
               and "native" not in state and not state["items"] and not state.get("retired") else {})
    fingerprint = digest(packed([rows,starter] if starter else rows).encode())
    if not preview:
        require(job.get("sha") == fingerprint, "source.stale", "folder inventory changed")
        require(pending, "folder.empty", "nothing to attach")

    def apply(target, before, current):
        require(current == base, "edit.conflict", current)
        for doc, parts, change in pending:
            require(doc not in target["bindings"], "library.exists", doc)
            change(target, before, current)
            target["bindings"][doc].update(inboxPath=parts, inbox=folder.name)
        if starter:
            target.update(native=starter, locked=[], pin_names=[])
        return dict(attached=len(pending))

    if progress:
        progress(count, count, "")
    result = w.transact(base, "Attach reviewed directory " + fingerprint[:16], apply,
                        blocks=blocks, preview=preview, native=bool(starter))
    return dict(**({"_cache": cache} if preview else {}), sha=fingerprint, counts=dict(Counter(r["status"] for r in rows)), files=rows,
                starter=bool(starter), records=sum(r.get("records", 0) for r in rows), revision=result["revision"],
                saved=result["saved"], issues=result["issues"], attached=result["attached"])
