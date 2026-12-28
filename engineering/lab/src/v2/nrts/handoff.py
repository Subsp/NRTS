"""One explicitly deferred local question, for the first window of a later launch.

No browser channel, authority to edit, old answers, model request, or approval
is handed over. Only a paused, self-contained question can be claimed. The
target and revision are rebound by the ordinary investigation worker.
"""
import ctypes as ct
import json
import os
import secrets
import time

from . import agent_jobs as jobs,investigations as desk,intent
from .kernel import Problem,digest,packed,require

READ_ONLY=frozenset(("inspect","capacity","route","series","channels","rules","search","peers","focus"))
STALE="handoff.stale"


def _seal(data,*,opening=False):
    """Protect a fingerprint under the Windows user profile. No portable bearer code."""
    require(os.name=="nt","handoff.unavailable","Windows profile required")

    class Blob(ct.Structure):
        _fields_=[("length",ct.c_uint32),("address",ct.c_void_p)]

    raw=ct.create_string_buffer(data)
    source=Blob(len(data),ct.addressof(raw))
    dest=Blob()
    function=ct.windll.crypt32.CryptUnprotectData if opening else ct.windll.crypt32.CryptProtectData
    # The flag disallows interactive prompts on the server thread.
    require(function(ct.byref(source),None,None,None,None,1,ct.byref(dest)),STALE if opening else "handoff.unavailable","profile")
    try:
        return ct.string_at(dest.address,dest.length)
    finally:
        ct.windll.kernel32.LocalFree(ct.c_void_p(dest.address))


def scope(lib,key,w):
    """Library keys are process capabilities. Pin the validated project and file identity instead."""
    require(lib.workspace(key) is w,STALE,"workspace changed")
    config=lib.projects[key]
    return digest(packed([desk._space(w),config["folder"],config["identity"],config["draft"],
                          config.get("inbox_id"),sorted(config.get("authoring",[]))]).encode())


def _owner(w,channel):
    return digest((desk._space(w)+desk._key(channel)).encode())


def _eligible(w,project,row,rev,now):
    return (row["mode"]=="local" and row["space"]==desk._space(w) and row["base"]==rev
            and desk._status(row,rev,now)=="paused" and row["parent"] is None and row["retries"]<12
            and row["project"]==project and row["generation"]==row["fixed"])


def _verify_plan(state,row):
    target=json.loads(row["target"])
    key=target.get("id")
    require(key in state["items"] and target==desk._target(state["items"][key]),"handoff.scope","native element required")
    claim=dict(question=row["question"],target=target)
    require(intent.plan(state,claim)["intent"] in READ_ONLY,"handoff.scope","independent local lookup")
    return target


def _fingerprint(db,row):
    blob=db.execute("SELECT state FROM history WHERE rev=?",(row["base"],)).fetchone()[0]
    fields=("space","owner","project","task","base","created","generation","target","question","offered","mode")
    return bytes.fromhex(digest(packed(["nrts:deferred:1",digest(blob)]+[row[k] for k in fields]).encode()))


def _row(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='deferred_lookup'").fetchone():
        return
    return db.execute("""SELECT i.*,j.generation,j.mode,j.retries,d.offered,d.fixed,d.seal,d.project
                     FROM deferred_lookup d JOIN investigations i ON d.task=i.task
                     JOIN local_jobs j ON i.task=j.task WHERE d.slot=1""").fetchone()


def keep(w,project,channel,task,base):
    """Grant exactly the next local launch a chance to recheck the question."""
    desk._whole(w)
    require(os.name=="nt","handoff.unavailable","Windows profile required")
    with w.db(True) as db:
        now=time.time()
        require(project and desk._exists(db) and jobs._exists(db) and desk._head(db)==base,STALE,base)
        before=_row(db)
        if before and _eligible(w,project,before,base,now):
            require(before["task"]==task and before["owner"]==_owner(w,channel),"handoff.occupied",base)
        db.execute("""CREATE TABLE IF NOT EXISTS deferred_lookup(
                     slot INTEGER PRIMARY KEY CHECK(slot=1), task TEXT, project TEXT, fixed INTEGER,
                     offered REAL, seal BLOB)""")
        db.execute("""INSERT OR REPLACE INTO deferred_lookup(slot,task,project,fixed,offered,seal)
                     SELECT 1,task,?,generation,?,NULL FROM local_jobs WHERE task=?""",(project,now,task))
        row=_row(db)
        require(row and row["task"]==task and row["owner"]==_owner(w,channel) and
                _eligible(w,project,row,base,now),"handoff.scope","not a private paused query")
        _verify_plan(w.at(db)[1],row)
        stamp=_seal(_fingerprint(db,row))
        db.execute("UPDATE deferred_lookup SET seal=? WHERE slot=1",(stamp,))
        jobs._event(db,task,"control","deferred","已允许下次启动后重新调查这一个目标。")


def _check(w,db,project,launch,base):
    now=time.time()
    head=desk._head(db)
    row=_row(db)
    require(row and launch and row["offered"]<launch<=now and
            _eligible(w,project,row,base,now) and head==base,STALE,"not available")
    stamp=row["seal"]
    require(isinstance(stamp,bytes) and 0<len(stamp)<4096 and
            secrets.compare_digest(_seal(stamp,opening=True),_fingerprint(db,row)),STALE,"different context")
    return row


def offered(w,project,launch,base):
    if not (launch and project and os.name=="nt"):
        return False
    try:
        desk._whole(w)
        with w.db() as db:
            db.execute("BEGIN")
            return bool(_check(w,db,project,launch,base))
    except Problem:
        return False


def take(w,project,launch,base,channel,*,discard=False):
    """Single transactional consumption, even if two new servers race.

    Keep the original private investigation in its original owner's history.
    A new paused job has none of that conversation's prior events or parents.
    """
    desk._whole(w)
    with w.db(True) as db:
        row=_check(w,db,project,launch,base)
        target=_verify_plan(w.at(db)[1],row)
        now=time.time()
        db.execute("DELETE FROM deferred_lookup WHERE slot=1")
        db.execute("UPDATE investigations SET state='cancelled',secret=NULL WHERE task=?",(row["task"],))
        jobs._event(db,row["task"],"control","closed","已放弃续查。" if discard else "已交接本地只读问题。",end=True)
        if discard:
            return
        new=secrets.token_hex(16)
        owner=_owner(w,channel)
        require(owner!=row["owner"],STALE,"already owns original")
        db.execute("""INSERT INTO investigations(task,space,owner,nonce,base,target,question,created,state)
                      VALUES(?,?,?,?,?,?,?,?,'paused')""",
                   (new,row["space"],owner,desk._key(secrets.token_hex(16)),base,row["target"],row["question"],row["created"]))
        jobs.provision(db,new,"local")
        db.execute("UPDATE local_jobs SET retries=? WHERE task=?",(row["retries"],new))
        jobs._event(db,new,"control","reopened","只接续已保留的本地问题。将按当前授权重新读取。")
        return dict(task=new,target=target["id"],question=row["question"])
