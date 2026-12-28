"""Local engineering account and policy regression tests. No network or stored credentials."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from unittest import TestCase
from unittest.mock import patch
import json
import secrets
import sqlite3

from nrts.engineering import access
from nrts.engineering.access import Access, allowed


def password():
    return secrets.token_urlsafe(27)


class PolicyTest(TestCase):
    def test_roles(self):
        everyone = ("read", "create", "branch", "edit", "submit", "review", "merge", "tag",
                    "undo", "attach", "manage", "export")
        for role, actions in (
            ("admin", everyone),
            ("engineer", ("read", "branch", "edit", "submit", "undo", "attach", "export")),
            ("reviewer", ("read", "review", "merge", "tag", "export")),
            ("reader", ("read",)),
        ):
            actor = dict(role=role, projects=["*"], areas=["*"])
            actual = {action for action in everyone if allowed(actor, action, "台架", ["采集::测力"])}
            self.assertEqual(actual, set(actions), role)
            self.assertFalse(allowed(actor, "unknown", "台架", ["A"]))
            self.assertFalse(allowed(dict(actor, enabled=False), "read", "台架"))

    def test_area_boundaries_and_full_project_reads(self):
        actor = dict(role="engineer", projects=["bench"], areas=["ReportedLogic::processing", "采集::测力"])
        self.assertTrue(allowed(actor, "read", "bench", ["other"]))
        self.assertTrue(allowed(actor, "export", "bench"))
        self.assertTrue(allowed(actor, "branch", "bench"))
        self.assertTrue(allowed(actor, "submit", "bench", ["采集::测力::R8 电阻", "ReportedLogic::processing"]))
        for area in [None, [], ["*"], ["ReportedLogic"], ["ReportedLogic::processingB"],
                     ["采集::测力::R8", "采集::泵控::R6"], ["采集::测力::::R8"], ["采集::测力::.."],
                     ["采集::测力::R8/../R6"], ["采集::测力::"], ["采集::测力::\x00"], [None], "采集::测力"]:
            self.assertFalse(allowed(actor, "edit", "bench", area), area)
        self.assertFalse(allowed(actor, "edit", "bench2", ["采集::测力"]))
        self.assertFalse(allowed(actor, "read", "Bench"))
        self.assertTrue(allowed(dict(actor, areas=[]), "read", "bench"))
        self.assertFalse(allowed(dict(actor, areas=[]), "branch", "bench"))
        self.assertFalse(allowed(dict(actor, projects=[]), "read", "bench"))
        self.assertFalse(allowed(dict(actor, projects=["*"]), "read", ""))
        reviewer = dict(actor, role="reviewer")
        self.assertTrue(allowed(reviewer, "merge", "bench", ["采集::测力"]))
        self.assertFalse(allowed(reviewer, "tag", "bench", ["采集::测力"]))
        self.assertTrue(allowed(dict(reviewer, areas=["*"]), "tag", "bench"))
        self.assertFalse(allowed(None, "read", "bench"))


class LocalTest(TestCase):
    def setUp(self):
        td = TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name) / "auth"
        self.a = Access(self.root)
        self.password = password()

    def initial(self):
        self.a.setup("负责人", self.password)
        self.token = self.a.login("负责人", self.password)
        self.admin = self.a.lookup(self.token)
        return self.admin

    def test_bootstrap_password_storage_and_restart(self):
        self.assertTrue(self.a.setup_required())
        for name, secret in [("", self.password), ("甲", "x" * 14), ("a", " " * 20),
                             ("甲", "口" * 257), ("谁?", self.password), ("a", None)]:
            with self.assertRaises(ValueError):
                self.a.setup(name, secret)
        self.initial()
        self.assertFalse(self.a.setup_required())
        with self.assertRaises(PermissionError):
            self.a.setup("乙", password())
        b = Access(self.root)
        self.assertEqual(b.lookup(self.token)["role"], "admin")
        self.assertTrue(b.allowed(self.admin, "manage"))
        b.set_user(self.admin, "甲.01", "reader", ["bench"], [], self.password)
        with sqlite3.connect(b.path) as con:
            pairs = con.execute("SELECT salt,verifier,iterations FROM accounts").fetchall()
            self.assertEqual(len(pairs), 2)
            self.assertNotEqual(pairs[0][0], pairs[1][0])
            self.assertNotEqual(pairs[0][1], pairs[1][1])
            self.assertGreaterEqual(pairs[0][2], 600000)
            self.assertGreaterEqual(len(pairs[0][0]), 16)
            self.assertEqual(len(pairs[0][1]), 32)
        con.close()
        view = json.dumps([self.admin, self.a.list_users(self.admin), self.a.list_events(self.admin)])
        self.assertEqual(set(self.admin), {"user", "role", "projects", "areas", "enabled"})
        for value in (self.password, self.token):
            self.assertNotIn(value, view)
            self.assertNotIn(value.encode(), b.path.read_bytes())
        other = self.a.login("负责人", self.password)
        self.assertNotEqual(other, self.token)
        self.a.logout(self.token)
        self.a.logout(self.token)
        self.assertIsNone(b.lookup(self.token))
        self.assertIsNotNone(b.lookup(other))
        self.assertFalse(allowed(self.admin, "manage"))
        for invalid in (None, "", {}, self.token + "x", "a" * 43):
            self.assertIsNone(self.a.lookup(invalid))

    def test_atomic_first_setup(self):
        gate = Barrier(2)
        def run(name):
            db = Access(self.root)
            gate.wait(10)
            try:
                db.setup(name, self.password)
                return True
            except PermissionError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(run, ("甲", "乙"))), [False, True])
        with sqlite3.connect(self.a.path) as con:
            rows = con.execute("SELECT role,enabled FROM accounts").fetchall()
        con.close()
        self.assertEqual(rows, [("admin", 1)])

    def test_admin_protection_and_concurrent_handover(self):
        self.initial()
        self.a.set_user(self.admin, "备用", "admin", [], [], password(), enabled=False)
        with self.assertRaises(ValueError):
            self.a.set_user(self.admin, "负责人", "admin", [], [], enabled=False)
        with self.assertRaises(ValueError):
            self.a.set_user(self.admin, "负责人", "reader", ["bench"], [])
        pw = password()
        self.a.set_user(self.admin, "备用", "admin", [], [], pw)
        actors = [self.admin, self.a.lookup(self.a.login("备用", pw))]
        gate = Barrier(2)
        def disable_self(actor):
            db = Access(self.root)
            gate.wait(10)
            try:
                db.set_user(actor, actor["user"], "admin", [], [], enabled=False)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(disable_self, actors)), [False, True])
        self.assertEqual(sum(allowed(actor, "manage") for actor in actors), 1)

    def test_permission_change_immediate_revocation_and_admin_validation(self):
        self.initial()
        pw = password()
        self.a.set_user(self.admin, "Alice", "engineer", ["bench"], ["测力"], pw)
        token = self.a.login("alice", pw)
        other = self.a.login("Alice", pw)
        engineer = self.a.lookup(token)
        self.assertEqual(engineer["user"], "Alice")
        self.assertTrue(self.a.allowed(engineer, "edit", "bench", ["测力::R8"]))
        fake = dict(self.admin)
        for who in (None, fake, engineer):
            self.assertFalse(self.a.allowed(who, "manage"))
            with self.assertRaises(PermissionError):
                self.a.list_users(who)
            with self.assertRaises(PermissionError):
                self.a.list_events(who)
            with self.assertRaises(PermissionError):
                self.a.set_user(who, "Alice", "admin", [], [])
        engineer["role"] = "admin"
        self.assertFalse(allowed(engineer, "manage"))
        with self.assertRaises(PermissionError):
            self.a.set_user(engineer, "Alice", "admin", [], [])
        engineer = self.a.lookup(token)
        b = Access(self.root)
        b.set_user(self.admin, "alice", "reader", ["bench"], [])
        self.assertIsNone(self.a.lookup(token))
        self.assertIsNone(self.a.lookup(other))
        self.assertFalse(self.a.allowed(engineer, "read", "bench"))
        self.assertFalse(allowed(engineer, "read", "bench"))
        reader = self.a.lookup(self.a.login("Alice", pw))
        self.assertTrue(self.a.allowed(reader, "read", "bench"))
        self.assertFalse(self.a.allowed(reader, "export", "bench"))
        b.set_user(self.admin, "alice", "reader", ["bench"], [], enabled=False)
        self.assertFalse(self.a.allowed(reader, "read", "bench"))
        with self.assertRaises(PermissionError):
            self.a.login("Alice", pw)
        self.assertEqual(len(self.a.list_users(self.admin)), 2)
        self.assertFalse(Access(self.root.parent / "other").allowed(self.admin, "manage"))

    def test_bad_updates_are_atomic(self):
        self.initial()
        for args in [
            ("新用户", "reader", [], []),
            ("负责人", "unknown", [], []),
            ("负责人", "admin", [], [], ""),
            ("负责人", "admin", [], ["坏::::区域"]),
            ("负责人", "admin", None, []),
            ("负责人", "admin", ["*", "bench"], []),
            ("负责人", "admin", [], [], None, "false"),
        ]:
            with self.assertRaises(ValueError):
                self.a.set_user(self.admin, *args)
        self.assertEqual(len(self.a.list_users(self.admin)), 1)
        self.assertTrue(self.a.allowed(self.admin, "manage"))

    def test_login_limit_resets_and_expires(self):
        with patch.object(access, "_now", return_value=1000) as clock:
            self.initial()
            wrong = password()
            for i in range(4):
                with self.assertRaises(PermissionError):
                    self.a.login("负责人", wrong)
            clock.return_value += access.FAILURE_WINDOW
            with self.assertRaises(PermissionError):
                self.a.login("负责人", wrong)
            self.a.login("负责人", self.password)
            for i in range(5):
                with self.assertRaises(PermissionError):
                    self.a.login("负责人", wrong)
            self.assertEqual(self.a.list_users(self.admin)[0]["locked_until"], clock.return_value + 300)
            with self.assertRaises(PermissionError):
                Access(self.root).login("负责人", self.password)
            clock.return_value += 300
            self.assertIsNotNone(self.a.lookup(self.a.login("负责人", self.password)))
            with self.assertRaises(PermissionError):
                self.a.login("陌生人", self.password)

    def test_idle_absolute_expiry_and_session_count(self):
        with patch.object(access, "_now", return_value=1000) as clock:
            self.initial()
            active = self.a.login("负责人", self.password)
            for i in range(1, 36):
                clock.return_value = 1000 + 1200 * i
                self.assertIsNotNone(self.a.lookup(active))
            self.assertIsNone(self.a.lookup(self.token))
            clock.return_value = 1000 + 12 * 3600
            self.assertIsNone(self.a.lookup(active))
            with patch.object(access, "SESSION_LIMIT", 2):
                tokens = [self.a.login("负责人", self.password) for _ in range(3)]
            self.assertEqual([self.a.lookup(t) is not None for t in tokens], [False, True, True])

    def test_password_change_during_login_invalidates_inflight_password(self):
        self.initial()
        old = password()
        new = password()
        self.a.set_user(self.admin, "w", "reader", ["bench"], [], old)
        derived, proceed = Event(), Event()
        original = access._derive
        def hold(password_bytes, salt, cost):
            result = original(password_bytes, salt, cost)
            if password_bytes == old.encode():
                derived.set()
                if not proceed.wait(12):
                    raise TimeoutError
            return result
        with patch.object(access, "_derive", side_effect=hold), ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(self.a.login, "w", old)
            try:
                self.assertTrue(derived.wait(10))
                self.a.set_user(self.admin, "w", "reader", ["bench"], [], new)
            finally:
                proceed.set()
            with self.assertRaises(PermissionError):
                future.result(10)
        self.assertIsNotNone(self.a.lookup(self.a.login("w", new)))
        with self.assertRaises(PermissionError):
            self.a.login("w", old)
        with self.assertRaises(PermissionError):
            self.a.login_oidc("not-enabled")

