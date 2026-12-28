"""Local conversation channel. No model mutation, publication or embedded inference."""

import json
import os
import re
import secrets
import sqlite3
import time

from .kernel import digest, packed, require
from .store import native_workspace

LEASE = 300
AGE = 86400
MAX_ATTEMPTS = 3


def _head(db):
    db.row_factory = sqlite3.Row
    return db.execute("SELECT max(rev) FROM history").fetchone()[0]


def _exists(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='investigations'").fetchone()


def _message(text, limit):
    require(isinstance(text, str) and 0 < len(text.strip()) <= limit and "\0" not in text,
            "investigation.text", limit)
    return text.strip()


def _key(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{32}", value),
            "investigation.key", "expected 128-bit key")
    return digest(value.encode())


def _space(w):
    # A copied working database must not dispatch the original project's requests.
    return digest(os.fsencode(os.path.normcase(w.path)))


def _status(row, rev, now):
    if row["state"] in ("answered", "cancelled"):
        return row["state"]
    if row["base"] != rev:
        return "stale"
    if now >= row["created"] + AGE:
        return "expired"
    if row["state"] == "working" and now >= row["until"]:
        return "exhausted" if row["attempt"] >= MAX_ATTEMPTS else "waiting"
    return row["state"]


def _public(row, rev, now):
    status = _status(row, rev, now)
    return dict(task=row["task"], base=row["base"], current=row["base"] == rev,
                target=json.loads(row["target"]), question=row["question"], status=status, parent=row["parent"],
                actor=row["actor"] if status in ("working", "answered") else None,
                attempt=row["attempt"], reply=json.loads(row["reply"]) if row["reply"] else None)


def _target(item):
    return dict(id=item["id"], path=item["path"], file=item["file"], type=item["metaclass"])


def _whole(w):
    require(w.roots is None and not w.frozen, "investigation.scope", "whole workspace required")


def browser(w, op, args, *, reader=None, managed=None):
    """The browser capability owns one conversation. Never expose it to workers."""
    _whole(w)
    from . import agent_jobs as jobs
    owner = digest((_space(w) + _key(args["channel"])).encode())
    pinned = args.get("issue") if op == "ask" else None
    if pinned is not None:
        require(reader and args.get("design") is None, "investigation.scope", "issue catalog required")
        if isinstance(pinned, dict) and "group" in pinned:
            from .issue_groups import selection
            issue_target = selection(reader, w, args["base"], args["id"], pinned)[0]
        else:
            issue_target = reader.read(w, args["base"], args["id"], pinned)["target"]
    with w.db(op != "conversation") as db:
        if op == "conversation":
            db.execute("BEGIN")
        rev = _head(db)
        now = time.time()
        if op == "ask":
            nonce = _key(args["request"])
            question = _message(args["question"], 1500)
            base, key = args["base"], args["id"]
            parent = args.get("parent")
            design = args.get("design")

            def matches(stored):
                target = json.loads(stored)
                return target["id"] == key and target.get("design") == design and target.get("issue") == pinned
            require(type(base) is int and base == rev, "investigation.stale", rev)
            db.execute("""CREATE TABLE IF NOT EXISTS investigations(
                seq INTEGER PRIMARY KEY, task TEXT UNIQUE, space TEXT, owner TEXT, nonce TEXT, base INTEGER,
                target TEXT, question TEXT, parent TEXT, created REAL, state TEXT, attempt INTEGER DEFAULT 0,
                actor TEXT, secret TEXT, until REAL, inspected TEXT DEFAULT '{}', reply TEXT,
                UNIQUE(owner,nonce))""")
            db.execute("CREATE INDEX IF NOT EXISTS active_questions ON investigations(space,base,state,seq)")
            old = db.execute("SELECT * FROM investigations WHERE owner=? AND nonce=?", (owner, nonce)).fetchone()
            if old:
                require(old["base"] == base and old["parent"] == parent and old["question"] == question
                        and matches(old["target"]) and jobs.mode_of(db,old["task"]) == managed,
                        "investigation.reused", "request already used")
                return dict(revision=rev, entry=_public(old, rev, now))
            if parent is not None:
                prior = db.execute("""SELECT target FROM investigations
                    WHERE task=? AND owner=? AND base=? AND state='answered'""", (parent, owner, base)).fetchone()
                require(prior and matches(prior["target"]), "investigation.parent", rev)
            _, state = w.at(db)
            require(native_workspace(state) and isinstance(key, str), "investigation.target", rev)
            if pinned is not None:
                target = issue_target
            elif design is not None:
                from .board_evidence import resolve
                target = resolve(w, state, design, key)
            else:
                require(key in state["items"], "investigation.target", rev)
                target = _target(state["items"][key])
            rows = db.execute("SELECT * FROM investigations WHERE owner=? AND base=? AND state IN ('waiting','working')",
                              (owner, rev))
            require(sum(_status(r, rev, now) in ("waiting", "working") for r in rows) < 4,
                    "investigation.busy", 4)
            task = secrets.token_hex(16)
            db.execute("""INSERT INTO investigations(task,space,owner,nonce,base,target,question,parent,created,state)
                          VALUES(?,?,?,?,?,?,?,?,?,'waiting')""",
                       (task, _space(w), owner, nonce, base, packed(target), question, parent, now))
            if managed is not None:
                jobs.provision(db, task, managed)
        elif op == "conversation":
            if not _exists(db):
                return dict(revision=rev, entries=[])
            # Keep active tasks visible even under heavy completed traffic.
            rows = db.execute("""SELECT * FROM investigations WHERE owner=?
                ORDER BY (base=? AND state IN ('waiting','working') AND created>?
                    AND (attempt<? OR until>?)) DESC, seq DESC LIMIT 16""",
                              (owner, rev, now - AGE, MAX_ATTEMPTS, now))
            entries = [_public(r, rev, now) for r in sorted(rows, key=lambda r: -r["seq"])]
            jobs.decorate(db, entries)
            return dict(revision=rev, entries=entries)
        else:
            task = args["task"]
            require(op == "cancel_question" and _exists(db), "investigation.unknown", rev)
            row = db.execute("SELECT * FROM investigations WHERE owner=? AND task=?", (owner, task)).fetchone()
            require(row, "investigation.unknown", rev)
            if jobs.mode_of(db, task) and row["state"] != "cancelled":
                jobs._event(db,task,"control","cancelled","用户取消",end=True)
            require(_status(row, rev, now) in ("waiting", "working", "cancelled","paused","failed"),
                    "investigation.closed", rev)
            db.execute("UPDATE investigations SET state='cancelled',secret=NULL WHERE task=?", (task,))
        row = db.execute("SELECT * FROM investigations WHERE task=?", (task,)).fetchone()
        return dict(revision=rev, entry=_public(row, rev, now))


def claim(w, *, reader=None, task=None, managed=False):
    from .agent_jobs import mode_of
    _whole(w)
    if reader:
        reader.check(w)
    if task is not None:
        _key(task)
    with w.db(True) as db:
        rev = _head(db)
        now = time.time()
        if not _exists(db):
            return dict(revision=rev, task=None)
        pending = db.execute("""SELECT * FROM investigations WHERE space=? AND base=? AND created>? AND attempt<?
            AND (state='waiting' OR (state='working' AND until<=?))
            AND (? IS NULL OR task=?) ORDER BY seq""",
                             (_space(w), rev, now - AGE, MAX_ATTEMPTS, now, task, task))
        row = next((r for r in pending if (reader or "issue" not in json.loads(r["target"]))
                    and bool(mode_of(db,r["task"])) == managed), None)
        pending.close()
        if not row:
            return dict(revision=rev, task=None)
        token = secrets.token_hex(16)
        until = min(now + LEASE, row["created"] + AGE)
        db.execute("""UPDATE investigations SET actor=?,secret=?,until=?,attempt=attempt+1,
                   state='working',inspected='{}' WHERE task=?""",
                   (w.actor, _key(token), until, row["task"]))
        previous = None
        if row["parent"]:
            prior = db.execute("""SELECT task,question,reply FROM investigations
                WHERE task=? AND owner=? AND base=? AND state='answered'""",
                               (row["parent"], row["owner"], rev)).fetchone()
            require(prior, "investigation.parent", rev)
            previous = dict(task=prior["task"], question=prior["question"], reply=json.loads(prior["reply"]))
        return dict(revision=rev, task=row["task"], question=row["question"], previous=previous,
                    target=json.loads(row["target"]), lease=token, expires=until)


def _active(w, db, task, lease):
    _whole(w)
    rev = _head(db)
    require(_exists(db), "investigation.unknown", rev)
    row = db.execute("SELECT * FROM investigations WHERE task=?", (task,)).fetchone()
    require(row and row["space"] == _space(w) and row["actor"] == w.actor, "investigation.unknown", rev)
    status = _status(row, rev, time.time())
    require(status == "working", "investigation.closed", status)
    require(secrets.compare_digest(row["secret"], _key(lease)), "investigation.lease", rev)
    return row


def check(w, task, lease):
    with w.db() as db:
        db.execute("BEGIN")
        row = _active(w, db, task, lease)
        return dict(revision=row["base"], status="working", expires=row["until"])


def port_options(w, task, lease, name, offset=0, limit=8):
    """Same-file structural preflight using the production planner, never a verification."""
    from .wiring import options
    with w.db() as db:
        db.execute("BEGIN")
        row = _active(w, db, task, lease)
        target = json.loads(row["target"])
        anchor = target["id"]
        require("issue" not in target and "design" not in target and target["type"] == "PortUsage",
                "investigation.scope", "model port required")
        require(anchor in json.loads(row["inspected"]), "investigation.unread", anchor)
        revision, state = w.at(db)
    result = options(state, anchor, name, offset, limit)
    check(w, task, lease)
    return dict(revision=revision, **result)


def inspect_target(w, task, lease, id, offset=0, limit=16, *, reader=None):
    # Traverse outside the write transaction. Recheck authority and revision before recording.
    with w.db() as db:
        db.execute("BEGIN")
        active = _active(w, db, task, lease)
        target = json.loads(active["target"])
        design = target.get("design")
    if "issue" in target:
        require(reader and offset == 0 and limit == 16 and id in target.get("members", [target["id"]]),
                "investigation.scope", "inspect an issue in the selected scope")
        if "group" in target["issue"]:
            from .issue_groups import selection
            pinned, rows, definition = selection(reader, w, active["base"], target["id"], target["issue"])
            require(pinned == target and id in rows, "issue.stale", id)
            trace = rows[id]
            trace["comparison"] = dict(size=len(rows), definition=definition, connectivity="not_established")
        else:
            trace = reader.read(w, active["base"], id, target["issue"])
            require(trace["target"] == target, "issue.stale", id)
        # Workers receive the parser's scoped fields and line hashes, not the raw archive payload.
        for record in trace["records"]:
            record.pop("excerpt")
            record.pop("truncated")
        reference = dict(trace["target"], sources=len(trace["records"]), issues=1)
    elif design:
        from .board_evidence import investigate
        trace = investigate(w, active["base"], design, id, offset, limit)
        reference = dict(trace["target"], sources=1, factCount=trace["total"])
    else:
        require(offset == 0 and limit == 16, "page.invalid", "pagination requires a design selection")
        trace = w.trace(id)
        reference = dict(_target(trace["element"]), sources=len(trace["sources"]), issues=len(trace["issues"]))
    with w.db(True) as db:
        row = _active(w, db, task, lease)
        require(trace["revision"] == row["base"], "investigation.stale", row["base"])
        inspected = json.loads(row["inspected"])
        inspected[id] = reference
        require(len(inspected) <= 32, "investigation.limit", 32)
        db.execute("UPDATE investigations SET inspected=? WHERE task=?", (packed(inspected), task))
    return trace


def answer(w, task, lease, text, references, outcome, connection=None, *, reader=None, work=None, commands=None):
    text = _message(text, 5000)
    require(outcome in ("suggestion", "unknown"), "investigation.outcome", outcome)
    with w.db() as db:
        db.execute("BEGIN")
        active = _active(w, db, task, lease)
        target = json.loads(active["target"])
    if "issue" in target:
        require(reader and connection is None, "investigation.scope", "read-only issue")
        if references or outcome == "suggestion":
            if "group" in target["issue"]:
                from .issue_groups import selection
                pinned, rows, _ = selection(reader, w, active["base"], target["id"], target["issue"])
                require(pinned == target, "issue.stale", target["id"])
                require(len(references) == len(rows) and set(references) == set(rows),
                        "investigation.incomplete_group", "cite every member or return unknown with no claims")
            else:
                trace = reader.read(w, active["base"], target["id"], target["issue"])
                require(trace["target"] == target, "issue.stale", target["id"])
    with w.db(True) as db:
        row = _active(w, db, task, lease)
        inspected = json.loads(row["inspected"])
        require(len(references) <= 8 and len(set(references)) == len(references)
                and all(key in inspected for key in references), "investigation.unread", "inspect before citing")
        require(outcome == "unknown" or json.loads(row["target"])["id"] in references,
                "investigation.missing_target", "cite selected element")
        reply = dict(text=text, outcome=outcome, references=[inspected[key] for key in references])
        if commands is not None:
            require(work is None and connection is None and reader and outcome=="suggestion"
                    and "issue" not in target and "design" not in target,
                    "investigation.draft","typed draft only")
            reply["work"]=dict(commands=commands)
        if work is not None:
            from .agent_jobs import mode_of, _event
            require(mode_of(db,task) and isinstance(work,dict) and len(packed(work).encode())<=24000,
                    "assistant.output", "invalid work receipt")
            reply["work"] = work
            _event(db,task,"report","done","已结束本轮，未写入工程。",end=True)
        if connection is not None:
            from .wiring import plan
            target = json.loads(row["target"])
            require(outcome == "suggestion" and "design" not in target and isinstance(connection, dict)
                    and target["id"] == connection.get("left")
                    and connection.get("right") in references, "investigation.ports", "cite both inspected ports")
            plan(w.at(db)[1], connection)
            reply["connection"] = connection
        db.execute("UPDATE investigations SET state='answered',reply=?,secret=NULL WHERE task=?",
                   (packed(reply), task))
        return dict(revision=row["base"], task=task, status="answered")


def advice(w,task,lease,commands,reader,send=False):
    '''Compile a typed proposal. No confirmation ticket or mutation API is available to this client.'''
    from .authoring import ACTOR, run, _schema
    from .store import Workspace
    from .agent_jobs import mode_of
    reader.check(w)
    grants=reader.library.projects[reader.key].get("authoring",[])
    require(grants and isinstance(commands,list) and 1<=len(commands)<=6,
            "investigation.draft","one to six authorized commands")
    with w.db() as db:
        db.execute("BEGIN")
        row=_active(w,db,task,lease)
        target=json.loads(row["target"])
        require(not mode_of(db,task) and "issue" not in target and "design" not in target,
                "investigation.scope","external model task required")
        keys=[target["id"]]
        for c in commands:
            _schema(c)
            require(c["op"]!="package","investigation.draft","use an existing package")
            for field in ("target","parent","definition","left","right","payload"):
                uid=c.get(field)
                if uid and not uid.startswith("@") and uid not in keys:
                    keys.append(uid)
        require(len(keys)<=8 and set(keys)<=json.loads(row["inspected"]).keys(),
                "investigation.unread","inspect all referenced IDs including the selection")
    job=dict(base=row["base"],kind="edit",commands=commands)
    plan=run(Workspace(w.path,actor=ACTOR,read_only=True),grants,job,True)
    check(w,task,lease)
    if not send:
        return {k:plan[k] for k in ("revision","effects","eligible","blocked","checks","impact","files","diff")}
    require(plan["eligible"],"investigation.blocked",plan["blocked"])
    return answer(w,task,lease,
                  f"已编译 {len(commands)} 项修改建议，间接影响 {plan['impact']['dependent']} 个声明。请在工作台审阅，尚未写入工程。",
                  keys,"suggestion",reader=reader,commands=commands)
