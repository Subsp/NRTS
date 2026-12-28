"""工程管理的本机认证与权限。

Access 实例方法使用 lookup 返回的原始会话对象，每次复核实时账户。
模块级 allowed 也可对普通字典做纯策略计算，不能代替登录或验证来访请求。
调用者从已解析差异生成全部受影响的对象名，并检查审查人与提交人不同。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from contextlib import contextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .access_oidc import OIDCProvider


MIN_PASSWORD = 15
MAX_PASSWORD = 256
IDLE_SECONDS = 30 * 60
SESSION_SECONDS = 12 * 3600
SESSION_LIMIT = 8
FAILURE_WINDOW = 15 * 60
FAILURE_LIMIT = 5
LOCK_SECONDS = 5 * 60
_PASSWORD_COST = 800_000
_PASSWORD_SLOTS = threading.BoundedSemaphore(2)
_DUMMY_SALT = secrets.token_bytes(16)
_BAD_LOGIN = "用户名或口令错误，或账号已停用或暂时锁定"
_ROLES = {
    "engineer": frozenset({"read", "branch", "edit", "submit", "undo", "attach", "export"}),
    "reviewer": frozenset({"read", "review", "merge", "tag", "export"}),
    "reader": frozenset({"read"}),
}
_ACTIONS = frozenset({"create", "manage"}).union(*_ROLES.values())


def _now() -> int:
    return int(time.time())


def _name(raw: str) -> tuple[str, str]:
    if not isinstance(raw, str) or len(raw) > 256:
        raise ValueError("请填写用户名")
    name = unicodedata.normalize("NFKC", raw)
    if not re.fullmatch(r"[\w][\w@.+-]{0,63}", name):
        raise ValueError("用户名需为 1 至 64 个字母、汉字、数字或下划线，后续可含 . @ + -")
    return name.casefold(), name


def _password(raw: str) -> bytes:
    if not isinstance(raw, str) or len(raw) > MAX_PASSWORD * 2:
        raise ValueError("口令长度应为 15 至 256 个字符")
    value = unicodedata.normalize("NFC", raw)
    if not MIN_PASSWORD <= len(value) <= MAX_PASSWORD or not value.strip() or "\x00" in value:
        raise ValueError("口令长度应为 15 至 256 个字符，不能全为空白")
    try:
        return value.encode("utf-8")
    except UnicodeError:
        raise ValueError("口令含无效字符") from None


def _derive(password: bytes, salt: bytes, iterations: int) -> bytes:
    with _PASSWORD_SLOTS:
        return hashlib.pbkdf2_hmac("sha256", password, salt, iterations, dklen=32)


def _credential(password: str) -> tuple[bytes, bytes, int]:
    salt = secrets.token_bytes(16)
    return salt, _derive(_password(password), salt, _PASSWORD_COST), _PASSWORD_COST


def _scope_name(value: object, area: bool) -> bool:
    if not isinstance(value, str) or not value or len(value) > 1024 or "*" in value:
        return False
    if any(unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in value):
        return False
    if not area:
        return value == value.strip() and value not in {".", ".."}
    return all(part and part == part.strip() and part not in {".", ".."}
               and ":" not in part and "/" not in part and "\\" not in part
               for part in value.split("::"))


def _grants(raw: list[str], area: bool) -> list[str]:
    if not isinstance(raw, list) or len(raw) > 4096:
        raise ValueError("授权范围需要使用列表，最多 4096 项")
    if raw == ["*"]:
        return ["*"]
    if not all(_scope_name(x, area) for x in raw):
        what = "区域" if area else "项目"
        raise ValueError(what + "授权范围无效，全部授权仅可单独填写 *")
    return list(dict.fromkeys(raw))


def _policy(actor: dict, action: str, project: str, areas: list[str] | None) -> bool:
    if not isinstance(actor, dict) or actor.get("enabled", True) is not True:
        return False
    if not isinstance(action, str) or action not in _ACTIONS:
        return False
    role = actor.get("role")
    if role == "admin":
        return True
    if not isinstance(role, str) or action not in _ROLES.get(role, ()):
        return False
    projects = actor.get("projects", [])
    if not _scope_name(project, False) or not isinstance(projects, list):
        return False
    if projects != ["*"] and project not in projects:
        return False
    if action in {"read", "export"}:
        return True
    grants = actor.get("areas", [])
    if not isinstance(grants, list) or not grants:
        return False
    if action == "tag":
        return grants == ["*"]
    if areas is not None and not isinstance(areas, list):
        return False
    if grants != ["*"] and not all(_scope_name(g, True) for g in grants):
        return False
    if not areas:
        return action == "branch" or grants == ["*"]
    if areas == ["*"]:
        return grants == ["*"]
    if not all(_scope_name(target, True) for target in areas):
        return False
    if grants == ["*"]:
        return True
    # Match whole qualified name segments. Every reference touched must be authorized.
    permitted = set(grants)
    for target in areas:
        parts = target.split("::")
        if not any("::".join(parts[:i]) in permitted for i in range(1, len(parts) + 1)):
            return False
    return True


class _Actor(dict):
    """Session state is held out of band and is never included by a JSON encoder."""

    __slots__ = ("_owner", "_digest")

    def __init__(self, owner: Access, digest: bytes, record: dict):
        super().__init__(record)
        self._owner = owner
        self._digest = digest


def allowed(actor: dict, action: str, project: str = "", areas: list[str] | None = None) -> bool:
    """Check a policy snapshot, or revalidate a live actor when supplied by Access.lookup."""
    if isinstance(actor, _Actor):
        return actor._owner.allowed(actor, action, project, areas)
    return _policy(actor, action, project, areas)


def _digest(token: str) -> bytes | None:
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return None
    return hashlib.sha256(token.encode("ascii")).digest()


_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS accounts (
         uid TEXT PRIMARY KEY, username TEXT NOT NULL, role TEXT NOT NULL
            CHECK(role IN ('admin','engineer','reviewer','reader')),
         projects TEXT NOT NULL, areas TEXT NOT NULL,
         enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
         salt BLOB NOT NULL, verifier BLOB NOT NULL, iterations INTEGER NOT NULL,
         revision INTEGER NOT NULL DEFAULT 1, locked_until INTEGER NOT NULL DEFAULT 0
       )""",
    """CREATE TABLE IF NOT EXISTS sessions (
         digest BLOB PRIMARY KEY, uid TEXT NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE,
         revision INTEGER NOT NULL, issued INTEGER NOT NULL, seen INTEGER NOT NULL,
         expires INTEGER NOT NULL, provider TEXT NOT NULL
       )""",
    "CREATE INDEX IF NOT EXISTS sessions_uid ON sessions(uid, issued)",
    """CREATE TABLE IF NOT EXISTS attempts (
         uid TEXT NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE, at INTEGER NOT NULL
       )""",
    "CREATE INDEX IF NOT EXISTS attempts_uid ON attempts(uid, at)",
    """CREATE TABLE IF NOT EXISTS access_events (
         id INTEGER PRIMARY KEY, at INTEGER NOT NULL, actor TEXT NOT NULL,
         action TEXT NOT NULL, target TEXT NOT NULL, detail TEXT NOT NULL
       )""",
)


class Access:
    """Local account database. Optional OIDC support is inactive unless explicitly configured."""

    def __init__(self, root: Path, *, oidc: OIDCProvider | None = None):
        self._oidc = oidc
        base = Path(root)
        self.path = base / "access.sqlite3"
        try:
            base.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                if self.path.is_symlink() or not self.path.is_file():
                    raise ValueError("认证数据库路径无效")
            else:
                os.close(fd)
        except OSError:
            raise ValueError("无法创建认证数据库") from None
        with self._db(write=True) as db:
            for statement in _SCHEMA:
                db.execute(statement)

    @contextmanager
    def _db(self, *, write: bool = False):
        db = None
        try:
            db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except sqlite3.Error:
            raise ValueError("认证数据库暂时不可用") from None
        finally:
            if db is not None:
                db.close()  # An uncommitted transaction is rolled back on close.

    @staticmethod
    def _event(db, actor: str, action: str, target: str, **detail) -> None:
        db.execute("INSERT INTO access_events(at,actor,action,target,detail) VALUES(?,?,?,?,?)",
                   (_now(), actor, action, target, json.dumps(detail, ensure_ascii=False)))
        # Keep a bounded local activity log. Long-term audit belongs in a separate protected store.
        db.execute("DELETE FROM access_events WHERE id <= last_insert_rowid() - 10000")

    @staticmethod
    def _public(row) -> dict:
        return dict(user=row["username"], role=row["role"], enabled=bool(row["enabled"]),
                    projects=json.loads(row["projects"]), areas=json.loads(row["areas"]))

    def setup_required(self) -> bool:
        with self._db() as db:
            return db.execute("SELECT 1 FROM accounts LIMIT 1").fetchone() is None

    def setup(self, username: str, password: str) -> None:
        if not self.setup_required():
            raise PermissionError("已完成首次设置")
        uid, name = _name(username)
        auth = _credential(password)
        with self._db(write=True) as db:
            if db.execute("SELECT 1 FROM accounts LIMIT 1").fetchone():
                raise PermissionError("已完成首次设置")
            db.execute("""INSERT INTO accounts(uid,username,role,projects,areas,enabled,salt,verifier,iterations)
                          VALUES(?,?,'admin','["*"]','["*"]',1,?,?,?)""", (uid, name, *auth))
            self._event(db, name, "setup", name)

    def _issue(self, db, row, *, provider: str = "", valid_until: int | None = None) -> str:
        now = _now()
        end = min(now + SESSION_SECONDS, valid_until) if valid_until is not None else now + SESSION_SECONDS
        if end <= now:
            raise PermissionError("身份凭据已过期")
        db.execute("DELETE FROM sessions WHERE expires<=? OR seen<=?", (now, now - IDLE_SECONDS))
        db.execute("""DELETE FROM sessions WHERE digest IN (
                      SELECT digest FROM sessions WHERE uid=? ORDER BY issued DESC,rowid DESC LIMIT -1 OFFSET ?
                   )""", (row["uid"], SESSION_LIMIT - 1))
        token = secrets.token_urlsafe(32)
        db.execute("""INSERT INTO sessions(digest,uid,revision,issued,seen,expires,provider)
                      VALUES(?,?,?,?,?,?,?)""", (_digest(token), row["uid"], row["revision"], now, now, end, provider))
        self._event(db, row["username"], "login", row["username"], method="oidc" if provider else "local")
        return token

    @staticmethod
    def _failure(db, row, now: int) -> None:
        uid, name = row["uid"], row["username"]
        db.execute("DELETE FROM attempts WHERE uid=? AND at<=?", (uid, now - FAILURE_WINDOW))
        db.execute("INSERT INTO attempts(uid,at) VALUES(?,?)", (uid, now))
        count = db.execute("SELECT count(*) FROM attempts WHERE uid=?", (uid,)).fetchone()[0]
        if count >= FAILURE_LIMIT:
            db.execute("UPDATE accounts SET locked_until=? WHERE uid=?", (now + LOCK_SECONDS, uid))
            db.execute("DELETE FROM attempts WHERE uid=?", (uid,))
            Access._event(db, name, "locked", name, until=now + LOCK_SECONDS)
        else:
            Access._event(db, name, "login_denied", name)

    def login(self, username: str, password: str) -> str:
        try:
            uid, _ = _name(username)
        except ValueError:
            uid = ""
        try:
            value = _password(password)
        except ValueError:
            value = b""
        with self._db() as db:
            prior = db.execute("SELECT * FROM accounts WHERE uid=?", (uid,)).fetchone()
        # Keep costly password processing outside of the writer lock.
        derived = _derive(value, prior["salt"] if prior else _DUMMY_SALT,
                          prior["iterations"] if prior else _PASSWORD_COST)
        valid = hmac.compare_digest(derived, prior["verifier"] if prior else bytes(32))
        if not prior:
            raise PermissionError(_BAD_LOGIN)
        with self._db(write=True) as db:
            row = db.execute("SELECT * FROM accounts WHERE uid=?", (uid,)).fetchone()
            now = _now()
            if (not row or not row["enabled"] or row["revision"] != prior["revision"]
                    or row["locked_until"] > now):
                raise PermissionError(_BAD_LOGIN)
            if valid and value:
                db.execute("DELETE FROM attempts WHERE uid=?", (uid,))
                db.execute("UPDATE accounts SET locked_until=0 WHERE uid=?", (uid,))
                return self._issue(db, row)
            self._failure(db, row, now)
        # Persist the failed attempt before raising.
        raise PermissionError(_BAD_LOGIN)

    def login_oidc(self, token: str) -> str:
        """Exchange a verified, explicitly bound provider access token for a short local session."""
        if self._oidc is None:
            raise PermissionError("未配置外部身份提供方")
        name, expires = self._oidc.verify(token)
        uid, _ = _name(name)
        with self._db(write=True) as db:
            row = db.execute("SELECT * FROM accounts WHERE uid=?", (uid,)).fetchone()
            if (not row or not row["enabled"] or row["role"] == "admin"
                    or row["locked_until"] > _now()):
                raise PermissionError("外部身份未获授权")
            return self._issue(db, row, provider=self._oidc.stamp, valid_until=expires)

    def _active(self, db, digest: bytes, now: int):
        row = db.execute("""SELECT a.uid,a.username,a.role,a.projects,a.areas,a.enabled,
                            s.seen,s.expires,s.provider FROM sessions s JOIN accounts a ON s.uid=a.uid
                            WHERE s.digest=? AND s.revision=a.revision AND a.enabled=1
                              AND s.issued<=? AND s.expires>? AND s.seen>?""",
                         (digest, now, now, now - IDLE_SECONDS)).fetchone()
        if row and row["provider"] and (self._oidc is None or self._oidc.stamp != row["provider"]):
            return None
        return row

    def lookup(self, token: str) -> dict | None:
        key = _digest(token)
        if key is None:
            return None
        with self._db(write=True) as db:
            now = _now()
            row = self._active(db, key, now)
            if not row:
                db.execute("DELETE FROM sessions WHERE digest=?", (key,))
                return None
            if row["seen"] < now:
                db.execute("UPDATE sessions SET seen=? WHERE digest=?", (now, key))
            return _Actor(self, key, self._public(row))

    def logout(self, token: str) -> None:
        key = _digest(token)
        if key is None:
            return
        with self._db(write=True) as db:
            row = self._active(db, key, _now())
            db.execute("DELETE FROM sessions WHERE digest=?", (key,))
            if row:
                self._event(db, row["username"], "logout", row["username"])

    def _authenticated(self, db, actor: dict) -> dict | None:
        if not isinstance(actor, _Actor):
            return None
        row = self._active(db, actor._digest, _now())
        if row:
            current = self._public(row)
            if all(actor.get(key) == value for key, value in current.items()):
                return current
        return None

    def _admin(self, db, actor: dict) -> str:
        current = self._authenticated(db, actor)
        if not current or current["role"] != "admin":
            raise PermissionError("需要管理员权限，请重新登录")
        return current["user"]

    def allowed(self, actor: dict, action: str, project: str = "",
                areas: list[str] | None = None) -> bool:
        """Authorization boundary for request handlers. Only a live session is accepted."""
        with self._db() as db:
            current = self._authenticated(db, actor)
            return bool(current and _policy(current, action, project, areas))

    def list_users(self, actor: dict) -> list[dict]:
        with self._db() as db:
            self._admin(db, actor)
            rows = db.execute("""SELECT username,role,projects,areas,enabled,locked_until
                                 FROM accounts ORDER BY uid""")
            now = _now()
            return [dict(self._public(row), locked_until=row["locked_until"] if row["locked_until"] > now else 0)
                    for row in rows]

    def list_events(self, actor: dict, limit: int = 100) -> list[dict]:
        """Recent account changes and logins, newest first. Never includes credentials."""
        with self._db() as db:
            self._admin(db, actor)
            if type(limit) is not int or not 1 <= limit <= 1000:
                raise ValueError("记录数量应为 1 至 1000")
            rows = db.execute("SELECT * FROM access_events ORDER BY id DESC LIMIT ?", (limit,))
            return [dict(row, detail=json.loads(row["detail"])) for row in rows]

    def set_user(self, actor: dict, user: str, role: str, projects: list[str], areas: list[str],
                 password: str | None = None, enabled: bool = True, *, create_only: bool = False) -> None:
        with self._db() as db:
            self._admin(db, actor)
        uid, name = _name(user)
        if not isinstance(role, str) or (role != "admin" and role not in _ROLES):
            raise ValueError("账号角色无效")
        if type(enabled) is not bool:
            raise ValueError("启用状态无效")
        projects = _grants(projects, False)
        areas = _grants(areas, True)
        if role == "admin":
            projects, areas = ["*"], ["*"]
        project_data = json.dumps(projects, ensure_ascii=False)
        area_data = json.dumps(areas, ensure_ascii=False)
        auth = _credential(password) if password is not None else None
        with self._db(write=True) as db:
            operator = self._admin(db, actor)
            old = db.execute("SELECT * FROM accounts WHERE uid=?", (uid,)).fetchone()
            if old and create_only:
                raise ValueError("已经存在同名账号，请从成员列表进入编辑。")
            if old:
                name = old["username"]
                if old["enabled"] and old["role"] == "admin" and (not enabled or role != "admin"):
                    if not db.execute("""SELECT 1 FROM accounts
                                         WHERE uid<>? AND role='admin' AND enabled=1 LIMIT 1""",
                                      (uid,)).fetchone():
                        raise ValueError("必须保留至少一个已启用的管理员")
                if auth is None:
                    auth = old["salt"], old["verifier"], old["iterations"]
                db.execute("""UPDATE accounts SET role=?,projects=?,areas=?,enabled=?,
                              salt=?,verifier=?,iterations=?,revision=revision+1,locked_until=0
                              WHERE uid=?""", (role, project_data, area_data, enabled, *auth, uid))
                db.execute("DELETE FROM attempts WHERE uid=?", (uid,))
                db.execute("DELETE FROM sessions WHERE uid=?", (uid,))
            else:
                if auth is None:
                    raise ValueError("新账号需要设置口令")
                db.execute("""INSERT INTO accounts(uid,username,role,projects,areas,enabled,salt,verifier,iterations)
                              VALUES(?,?,?,?,?,?,?,?,?)""", (uid, name, role, project_data, area_data, enabled, *auth))
            self._event(db, operator, "update_user" if old else "create_user", name,
                        role=role, enabled=enabled, projects=projects, areas=areas,
                        password_changed=password is not None)

