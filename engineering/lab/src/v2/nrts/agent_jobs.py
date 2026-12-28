"""Durable, revision-pinned work in the existing investigation channel.
Only the owning window can transfer, resume or supersede a lease. No project write tool is installed.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import secrets
import threading
import time

from . import investigations as desk
from .kernel import Problem, digest, packed, require
from .store import Workspace

MAX_EVENTS = 48


def _exists(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_jobs'").fetchone()


def provision(db, task, mode):
    require(mode in ("local","model","team"), "assistant.mode", mode)
    db.execute("""CREATE TABLE IF NOT EXISTS local_jobs(
        task TEXT PRIMARY KEY, mode TEXT, generation INTEGER, events TEXT, retries INTEGER DEFAULT 0,
        started REAL, finished REAL)""")
    db.execute("INSERT INTO local_jobs(task,mode,generation,events,started) VALUES(?,?,1,'[]',?)",
               (task,mode,time.time()))


def mode_of(db, task):
    if _exists(db):
        row = db.execute("SELECT mode FROM local_jobs WHERE task=?", (task,)).fetchone()
        if row:
            return row[0]


def decorate(db, data):
    if not _exists(db):
        return
    for entry in data:
        rec = db.execute("SELECT * FROM local_jobs WHERE task=?", (entry["task"],)).fetchone()
        if rec:
            entry["work"] = dict(mode=rec["mode"], generation=rec["generation"], events=json.loads(rec["events"]),
                                 started=rec["started"], finished=rec["finished"])


def _event(db, task, step, state, detail, *, end=False):
    row = db.execute("SELECT * FROM local_jobs WHERE task=?", (task,)).fetchone()
    require(row, "assistant.unknown", task)
    events = json.loads(row["events"])
    now = time.time()
    events.append(dict(step=step, state=state, detail=str(detail)[:280], time=now, generation=row["generation"]))
    db.execute("UPDATE local_jobs SET events=?,finished=? WHERE task=?",
               (packed(events[-MAX_EVENTS:]),now if end else None,task))


def control(w, args):
    desk._whole(w)
    owner = digest((desk._space(w)+desk._key(args["channel"])).encode())
    task, action = args["task"], args["action"]
    require(action in ("pause","resume","retarget"), "assistant.control", action)
    with w.db(True) as db:
        rev = desk._head(db)
        require(desk._exists(db) and _exists(db), "assistant.unknown", rev)
        record = db.execute("SELECT * FROM investigations WHERE owner=? AND task=?", (owner,task)).fetchone()
        job = db.execute("SELECT * FROM local_jobs WHERE task=?", (task,)).fetchone()
        require(record and job, "assistant.unknown", rev)
        require(record["base"]==rev and type(args["base"]) is int and args["base"]==rev, "edit.conflict", rev)
        require(type(args["generation"]) is int and job["generation"]==args["generation"],
                "assistant.superseded", task)
        state = desk._status(record,rev,time.time())
        require(state in ("waiting","working","failed","paused","exhausted"), "investigation.closed", state)
        if action == "pause":
            require(state in ("waiting","working"), "investigation.closed", state)
            db.execute("UPDATE investigations SET state='paused',secret=NULL WHERE task=?", (task,))
            db.execute("UPDATE local_jobs SET generation=generation+1 WHERE task=?", (task,))
            _event(db,task,"control","paused","已停止派发，原执行结果失效。")
        else:
            require(job["retries"] < 12, "assistant.budget", "start a new question")
            q = desk._message(args["question"],1500) if action=="retarget" else record["question"]
            require(action!="retarget" or q!=record["question"], "assistant.unchanged", rev)
            count = db.execute("""SELECT count(*) FROM investigations WHERE owner=? AND task!=? AND base=?
                AND state IN ('waiting','working') AND created>?""", (owner,task,rev,time.time()-desk.AGE)).fetchone()[0]
            require(count < 4, "investigation.busy", 4)
            db.execute("""UPDATE investigations SET state='waiting',secret=NULL,attempt=0,
                       inspected='{}',actor=NULL,reply=NULL,question=?,
                       parent=CASE WHEN ? THEN NULL ELSE parent END WHERE task=?""",
                       (q,action=="retarget",task))
            db.execute("UPDATE local_jobs SET generation=generation+1,retries=retries+1 WHERE task=?", (task,))
            _event(db,task,"control","changed" if action=="retarget" else "resumed",
                   "此前目标 · "+record["question"] if action=="retarget" else "重新核验已固定的选区、修订及来源。")
        return dict(revision=rev,task=task,generation=job["generation"]+1,mode=job["mode"])


class Session:
    def __init__(self,w,claim,lib,key,reader,provider):
        self.w,self.claim,self.lib,self.key,self.reader,self.provider=w,claim,lib,key,reader,provider
        self.base,self.task,self.lease=claim["revision"],claim["task"],claim["lease"]
        self._lock=threading.Lock()
        self.references=[]
        self.team=False
        self.count=0

    def check(self):
        return desk.check(self.w,self.task,self.lease)

    def event(self,step,detail,state="done"):
        with self.w.db(True) as db:
            desk._active(self.w,db,self.task,self.lease)
            _event(db,self.task,step,state,detail)

    @contextmanager
    def tool(self,name):
        with self._lock:
            require(self.count < 32, "assistant.budget", "32 local operations")
            self.count+=1
        self.event(name,"正在核对","running")
        try:
            yield
        except Exception as exc:
            self.event(name,getattr(exc,"code","assistant.tool"),"failed")
            raise
        self.event(name,"已返回")

    def inspect(self,uid,*,cite=True):
        with self.tool("inspect"):
            result=desk.inspect_target(self.w,self.task,self.lease,uid,reader=self.reader)
            if cite:
                with self._lock:
                    if uid not in self.references and len(self.references)<8:
                        self.references.append(uid)
            return result

    def finish(self,reply):
        self.check()
        refs = reply.get("references",self.references)
        desk.answer(self.w,self.task,self.lease,reply["text"],refs,reply.get("outcome","suggestion"),
                    connection=reply.get("connection"), reader=self.reader, work=reply.get("work",{}))


class Runner:
    """One pool per listening workbench. In-flight workers use DB leases, never UI state."""
    def __init__(self, engine=None, provider=None):
        if engine is None:
            from .assistant import investigate
            engine=investigate
        self.engine=engine
        self.provider=provider
        self.pool=ThreadPoolExecutor(max_workers=4,thread_name_prefix="nrts-assistant")
        self.tasks=set()
        self.lock=threading.Lock()

    def close(self):
        self.pool.shutdown(wait=False,cancel_futures=True)

    def dispatch(self,w,lib,key,args,*,control_action=False):
        reader=lib.issue_reader(key) if lib else None
        if control_action:
            job=control(w,args)
            task, mode = job["task"], job["mode"]
            if args["action"]=="pause":
                return job
        else:
            mode=args.get("mode","local")
            require(mode=="local" or mode in ("model","team") and self.provider, "assistant.mode", "not enabled")
            job=desk.browser(w,"ask",args,reader=reader,managed=mode)
            task=job["entry"]["task"]
            if job["entry"]["status"]!="waiting":
                return job
        with self.lock:
            if len(self.tasks)>=24:
                # The persistent waiting record can be explicitly resumed. Do not drop or answer it.
                raise Problem("assistant.queued",task)
            self.tasks.add(token:=secrets.token_hex(16))
        try:
            f=self.pool.submit(self._run,w,lib,key,reader,task,mode)
            f.add_done_callback(lambda _: self._done(token))
        except BaseException:
            self._done(token)
            raise
        return job

    def _done(self,token):
        with self.lock:
            self.tasks.discard(token)

    def _run(self,host,lib,key,reader,task,mode):
        w=Workspace(host.path,actor="本地工程助手" if mode=="local" else "模型辅助调查",read_only=True)
        claim=desk.claim(w,task=task,reader=reader,managed=True)
        if not claim["task"]:
            return
        s=Session(w,claim,lib,key,reader,self.provider if mode!="local" else None)
        s.team=mode=="team"
        try:
            require(mode=="local" or self.provider, "assistant.mode", "provider not enabled")
            s.event("scope",s.claim["target"]["path"])
            reply=self.engine(s)
            s.finish(reply)
        except Exception as exc:
            # No stale response, exception text or process diagnostics enter the conversation.
            try:
                with w.db(True) as db:
                    desk._active(w,db,s.task,s.lease)
                    _event(db,s.task,"stop","failed",getattr(exc,"code","assistant."+type(exc).__name__),end=True)
                    db.execute("UPDATE investigations SET state='failed',secret=NULL WHERE task=?", (s.task,))
            except Problem:
                pass
