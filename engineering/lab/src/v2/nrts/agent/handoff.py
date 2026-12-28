"""Opt-in local investigation notes. No transcript, capability, prior claim or pending action survives."""
import secrets
import sqlite3
import time
from typing import Literal

from ..kernel import Problem,digest,packed,require
from .contract import Word,result,tool

LIFETIME=24*60*60


def available(lib,key):
    if not lib or key not in lib.projects:
        return False
    p=lib.projects[key]
    return bool(p["draft"] and "approved" in p and getattr(lib,"project_workbench",False))


def identity(lib,key):
    p=lib.projects[key]
    return digest(packed([p["identity"],p["inbox_id"]]).encode())


def normalize(text):
    require(isinstance(text,str) and text.isprintable() and 1<=len(text)<=100
            and not any(x in text for x in ("\\","/","\u202e","\u202d")),
            "task.text","one short plain note without paths")
    clean=" ".join(text.split())
    require(clean and clean==text,"task.text","use unambiguous spaces")
    return clean


def entry(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_investigation'").fetchone():
        return None
    v=db.execute("SELECT id,scope,rev,stamp,cohort,goal,created FROM local_investigation WHERE slot=1").fetchone()
    if v:
        token,owner,base,fingerprint,group,text,created=v
        require(isinstance(token,str) and len(token)==32 and isinstance(owner,str)
                and type(base) is int and isinstance(fingerprint,str) and type(created) is int
                and (group is None or isinstance(group,str)),"task.invalid","invalid record")
        return dict(id=token,scope=owner,revision=base,stamp=fingerprint,group=group,text=normalize(text),created=created)


def inspect(db,lib,key,rev,group):
    record=entry(db)
    if record is None:
        return "none",None
    owner=identity(lib,key)
    if record["scope"]!=owner:
        return "foreign",None
    if not 0<=time.time()-record["created"]<LIFETIME:
        return "expired",record
    if record["revision"]!=rev:
        return "stale",record
    if record["group"]!=group:
        return "other_scope",record
    return "available",record


def stamp(db,rev):
    row=db.execute("SELECT rev,state FROM history ORDER BY rev DESC LIMIT 1").fetchone()
    require(row and row[0]==rev,"edit.conflict","changed draft")
    return digest(row[1])


def status(lib,key,w,rev,group):
    if not available(lib,key):
        return "disabled"
    try:
        with w.db() as db:
            return inspect(db,lib,key,rev,group)[0]
    except (sqlite3.Error,Problem):
        return "unavailable"


def check(db,lib,key,w,rev,group,action,expected=None):
    require(available(lib,key) and lib.workspace(key).path==w.path,"task.disabled","host draft required")
    state,old=inspect(db,lib,key,rev,group)
    require(state!="foreign","task.foreign","workspace identity mismatch")
    if action=="resume":
        require(state=="available","task."+state,"no matching note")
    elif action=="forget":
        require(old,"task.none","nothing to clear")
    else:
        require(action=="keep" and state in ("none","expired"),"task.occupied","clear existing note first")
    fingerprint=stamp(db,rev)
    if action=="resume":
        require(fingerprint==old["stamp"],"task.stale","draft changed")
    key_hash=digest(packed([identity(lib,key),group,rev,fingerprint,action,old]).encode())
    require(expected is None or expected==key_hash,"task.stale","note changed")
    return key_hash,fingerprint,old


class Handoffs:
    def task_status(self):
        return status(self.lib,self.key,self.w,self.rev,self.scope[2])

    def verify_handoff(self):
        if getattr(self,"resuming",None):
            with self.w.db() as db:
                check(db,self.lib,self.key,self.w,self.rev,self.scope[2],"resume",self.resuming)

    @tool
    def prepare_handoff(self,action:Literal["keep","resume","forget"],goal:Word|None=None):
        """用户明确希望跨重启保留调查时，keep 预览一条简短目标。goal 仅含要查什么，不含结论、路径、原文或写入指令。
        resume 预览本机暂存目标，forget 预览清除。两者不要填 goal。旧内容不发给你。三者均需用户另行确认。
        只保存一条，24 小时内同修订同范围可用。已有目标要替换时先经用户确认清除。"""
        require((action=="keep")==bool(goal),"task.text","keep requires a goal")
        if goal is not None:
            normalize(goal)
        with self.w.db() as db:
            current,_,_=check(db,self.lib,self.key,self.w,self.rev,self.scope[2],action)
        return result(dict(operation=action,localOnly=True,saved=False,requiresHumanApproval=True,
                           resumeReadOnly=True,validHours=24),"handoff",action=action,goal=goal,expected=current)


def present(d,plan):
    from ..dialog.scenes import scene
    action=plan["action"]
    with d.w.db() as db:
        _,_,old=check(db,d.lib,d.key,d.w,d.rev,d.active_group,action,plan["expected"])
    d.discard()
    d.pending=dict(service="task",operation="task_"+action,created=time.monotonic(),key=d.key,
                   base=d.rev,group=d.active_group,plan=plan)
    d.view=scene({"keep":"暂存调查目标","resume":"重新调查","forget":"清除本地目标"}[action],
                 kind="quote",note="只保留这一句 · 不含对话记录、旧结论或修改权限")
    d.view.update(quote=plan["goal"] if action=="keep" else old["text"],taskNote=True)
    d.task="J3"
    return d.say({"keep":"只在本机这个草稿中暂存图上这句目标，24 小时内可续查。要保留请说“确认暂存”。",
                  "resume":"确认后会把图中这句目标交给实时模型，在当前工程重新只读调查。要继续请说“确认续查”。",
                  "forget":"只清除图中的本地目标，不改工程。要清除请说“确认清除”。"}[action])


def confirm(session,d,text):
    """A fresh, explicit human choice, scoped to this browser's exact local review."""
    from ..dialog import mutations
    plan=d.pending["plan"]
    action=plan["action"]
    label=mutations.TASK_APPROVALS['task_'+action]
    if mutations.DECLINE.fullmatch(text):
        d.discard()
        session.phase="cancelled"
        d.overview()
        return d.say("已取消，没有变更本地目标。")
    if not mutations.consistent(d.pending,text) or text.rstrip("。！!")!=label:
        return d.say(f"确认这项操作请说“{label}”，也可以取消。")
    pending=d.pending
    require((pending["key"],pending["base"],pending["group"])==(d.key,d.rev,d.active_group) and
            time.monotonic()-pending["created"]<=600,"task.stale","expired note preview")
    d.discard()
    d.overview()
    session.phase="ready"
    try:
        from ..store import Workspace
        require(available(d.lib,d.key) and d.lib.workspace(d.key).path==d.w.path,"task.disabled","local draft only")
        local=Workspace(d.w.path,actor="workbench-task")
        with local.db(True) as db:
            _,fingerprint,old=check(db,d.lib,d.key,d.w,d.rev,d.active_group,action,plan["expected"])
            if action=="keep":
                db.execute("CREATE TABLE IF NOT EXISTS local_investigation("
                           "slot INTEGER PRIMARY KEY CHECK(slot=1),id TEXT,scope TEXT,rev INTEGER,"
                           "stamp TEXT,cohort TEXT,goal TEXT,created INTEGER)")
                db.execute("INSERT OR REPLACE INTO local_investigation VALUES(1,?,?,?,?,?,?,?)",
                           (secrets.token_hex(16),identity(d.lib,d.key),d.rev,fingerprint,d.active_group,
                            normalize(plan["goal"]),int(time.time())))
            elif action=="forget":
                db.execute("DELETE FROM local_investigation WHERE slot=1 AND id=?",(old["id"],))
    except sqlite3.Error as exc:
        raise Problem("task.storage","failed to access local note") from exc
    session.reset()
    if action=="resume":
        session.resuming=plan["expected"]
        return session.launch(d,old["text"])
    return d.say("已在当前草稿暂存调查目标。重新打开后可以让我继续调查。" if action=="keep" else "已清除本地目标。")
