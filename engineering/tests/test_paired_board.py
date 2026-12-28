"""Local evidence for atomic D00 changes and scope isolation. No caller data is ever written."""
from __future__ import annotations

import json
import os
from pathlib import Path
import unittest

from nrts.engineering.access import allowed
from nrts.engineering.board import compare_board, inspect_board, operation_areas, preview_board, replay_board
from nrts.engineering.board_projection import Projection
from nrts.engineering.board_records import read_native
if __package__:
    from .test_board_adapter import _contents, _fixture, _hash, _packed
else:
    from test_board_adapter import _contents, _fixture, _hash, _packed


def batch(*choices):
    return {"kind": "swap_batch", "operations": [c["operation"] for c in choices]}


class AtomicBoardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = _fixture()
        cls.info = inspect_board(*cls.inputs)
        cls.x, cls.y = cls.info["options"]
        cls.action = batch(cls.x, cls.y)
        cls.candidate = preview_board(*cls.inputs, cls.action)

    def changed_fixture(self, records):
        archive = _packed(records)
        model = self.inputs[1].replace(_hash(self.inputs[0]).encode(), _hash(archive).encode(), 1)
        return archive, model

    def test_routing_evidence_scoped_to_native_layout(self):
        # This stream ends inside layout B. The same net names in A must stay separate.
        records = _contents(self.inputs[0])["sample.epru"]
        additions = [("LINE","TEST_TX"),("ARC","TEST_RX"),("VIA","TEST_RX"),("VIA","BUS")]
        for i,(kind,net) in enumerate(additions):
            head = json.dumps(dict(type=kind,id="route-"+str(i))).encode()
            body = json.dumps(dict(netName=net)).encode()
            records += head + b"||" + body + b"|\r\n"
        edited = self.changed_fixture(records)
        info = inspect_board(*edited)
        self.assertEqual(sum(t["routing"]["total"] for t in info["traces"] if t["board_name"]=="A"), 0)
        x,y = info["options"]
        before = {t["net"]:t["routing"] for t in info["traces"] if t["board_name"]=="B"}
        self.assertEqual(before["TEST_TX"]["line_count"],1)
        self.assertEqual(before["TEST_RX"]["arc_count"],1)
        self.assertEqual(before["TEST_RX"]["via_count"],1)
        archive,model,report = preview_board(*edited, batch(x,y))
        self.assertEqual(report["routing"],dict(line_count=1,arc_count=1,via_count=1,total=3,
                                                nets_with_records=2,affected_nets=4))
        readback = inspect_board(archive,model)
        self.assertEqual(before,{t["net"]:t["routing"] for t in readback["traces"] if t["board_name"]=="B"})
        self.assertFalse(report["publishable"])

    def test_identical_labels_on_different_pads_are_not_swappable(self):
        # The physical pad identifiers stay unique even though both peer pins now say U1.1.
        lines = _contents(self.inputs[0])["sample.epru"].splitlines(True)
        i = self.y["peer_records"][1]-1
        head, sep, tail = lines[i].partition(b"||")
        h=json.loads(head)
        identity = json.loads(h["id"])
        self.assertEqual(identity[:3],["PAD_NET","x1","2"])
        identity[2] = "1"
        h["id"] = json.dumps(identity)
        lines[i] = json.dumps(h).encode()+sep+tail
        archive,model = self.changed_fixture(b"".join(lines))
        model = model.replace(b"Pin_2_PB12",b"Pin_1_PB12")
        info = inspect_board(archive,model)
        self.assertEqual([o["board_name"] for o in info["options"]],["A"])
        ambiguous = [r for v in info["traces"] for r in v["ambiguous_records"]]
        self.assertEqual(sorted(ambiguous),sorted(self.y["peer_records"]))
        forced = dict(self.y["operation"], archive_sha256=info["archive_sha256"], model_sha256=info["model_sha256"])
        with self.assertRaisesRegex(ValueError,"仅支持"):
            preview_board(archive, model, forced)

    def test_areas_checked_for_all_layouts(self):
        areas = operation_areas(self.info, self.action)
        self.assertEqual(areas, ["D00_Review::A", "D00_Review::B"])
        self.assertEqual(areas, operation_areas(self.info, batch(self.y, self.x)))
        one = operation_areas(self.info, self.x["operation"])
        actor = dict(role="engineer", projects=["P"], areas=one)
        for mode in ("edit", "attach", "undo"):
            self.assertTrue(allowed(actor, mode, "P", one))
            self.assertFalse(allowed(actor, mode, "P", areas))
        for names in [("A", "A"), ("A::mask", "B"), ("A*", "B")]:
            info = dict(self.info, boards=[dict(b,name=n) for b,n in zip(self.info["boards"], names, strict=True)])
            restricted = operation_areas(info, self.action)
            self.assertEqual(restricted, ["*"])
            self.assertFalse(allowed(actor, "edit", "P", restricted))

    def test_disjoint_reversible_all_or_none(self):
        archive, model, report = self.candidate
        reverse = preview_board(*self.inputs, batch(self.y,self.x))
        self.assertEqual(reverse[:2], (archive,model))
        self.assertEqual(report["changed_connections"],4)
        self.assertEqual(report["unchanged_connections"],6)
        self.assertEqual([x["status"] for x in report["groups"]],["unverified","unverified"])
        self.assertEqual([x["board_name"] for x in report["groups"]],["A","B"])
        self.assertEqual(report["same_name_nets"],3)
        self.assertFalse(report["publishable"])
        self.assertEqual(report["pending_rules"],1)
        self.assertEqual([c["status"] for c in report["checks"] if c["key"]=="electrical"],["unverified"])
        for group in report["groups"]:
            self.assertEqual(group["same_name_boards"], [2,2])
            self.assertEqual(group["peers"],["U1.1","U1.2"])
            self.assertEqual(len(group["changes"]),2)
            a,b = group["pins"]
            self.assertEqual(a["record"],group["records"][0])
            self.assertEqual(a["before"],b["after"])
            self.assertEqual(a["peer_before"],b["peer_after"])
            self.assertEqual(a["peer_record_before"],b["peer_record_after"])
            self.assertEqual(a["line_before"],b["line_after"])
            self.assertNotEqual(a["line_before"],a["line_after"])
        after = inspect_board(archive,model)
        self.assertEqual([v["same_name_boards"] for v in after["traces"]], [2]*10)
        self.assertEqual(4,len({v["net_record"] for v in after["traces"] if v["kind"]=="direct"}))
        self.assertEqual(report["groups"],compare_board(*self.inputs,archive,model)["groups"])
        undo = preview_board(archive,model,report["inverse_operation"])
        self.assertEqual(_contents(undo[0]),_contents(self.inputs[0]))
        self.assertEqual(compare_board(*self.inputs,*undo[:2])["changed_connections"],0)
        self.assertEqual(json.loads(json.dumps(report)), report)

    def test_unsafe_mixed_requests_leave_base_unmodified(self):
        x, y = self.x["operation"], self.y["operation"]
        stale = self.candidate[2]["inverse_operation"]["operations"][1]
        invalid = [
            {"kind":"swap_batch","operations":[]}, {"kind":"swap_batch","operations":{}},
            {"kind":"swap_batch","operations":[x,None]}, {"kind":"swap_batch","operations":[x]*33},
            dict(self.action, board=x["board"]), dict(self.action, operations=[x,stale]),
            dict(self.action, operations=[x,dict(y,model_sha256="wrong")]),
            dict(self.action, operations=[x,dict(y,archive_sha256="wrong")]),
            dict(self.action, operations=[x,dict(y,records=[False,1])]),
            dict(self.action, operations=[x,dict(y,records=[x["records"][1],y["records"][1]])]),
            dict(self.action, operations=[x,dict(x,records=list(reversed(x["records"])))]),
            dict(self.action, operations=[x,self.action]), dict(x,operations=[y]),
            dict(self.action, operations=[x,dict(y,board="missing")]),
        ]
        for i, action in enumerate(invalid):
            with self.subTest(case=i):
                with self.assertRaises(ValueError):
                    operation_areas(self.info, action)
                with self.assertRaises(ValueError):
                    preview_board(*self.inputs,action)
        with self.assertRaisesRegex(ValueError,"同一选定版图"):
            preview_board(*self.inputs,dict(self.action,operations=[x,dict(y,board=x["board"])]))
        self.assertEqual(inspect_board(*self.inputs),self.info)

    def test_checked_replay_rejects_incomplete_or_unexplained_records(self):
        _,_,report = self.candidate
        full = set(report["changed_records"])
        self.assertEqual(replay_board(*self.inputs, full)[:2], self.candidate[:2])
        self.assertEqual(replay_board(*self.inputs,set(self.x["records"]))[:2],
                         preview_board(*self.inputs,self.x["operation"])[:2])
        for changes in ([],set(),{True},full|{999999},{self.x["records"][0]},full-{self.y["records"][0]}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replay_board(*self.inputs, changes)

    def test_native_and_projection_each_reject_repeat_edits(self):
        native = read_native(self.inputs[0])
        projection = Projection(self.inputs[1], native)
        pair = tuple(self.x["records"])
        with self.assertRaises(ValueError):
            native.changed_pairs([pair,pair])
        with self.assertRaises(ValueError):
            projection.exchange_many([pair,pair],"1"*64)


@unittest.skipUnless(os.environ.get("NRTS_TEST_BOARD") and os.environ.get("NRTS_TEST_D00"),
                     "Supply a local paired camera fixture to verify the real workbench profile")
class CameraBatchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = [Path(os.environ["NRTS_TEST_"+key]) for key in ("BOARD","D00")]
        cls.inputs = tuple(p.read_bytes() for p in cls.paths)
        cls.info = inspect_board(*cls.inputs)

    def test_limit_and_nonadjacent_selection_across_three_layouts(self):
        options = self.info["options"]
        selected = options[3::4]
        self.assertEqual(len(selected),31)
        selected = [options[2], *selected]
        self.assertEqual(len(selected),self.info["max_pairs"])
        draft = preview_board(*self.inputs,batch(*selected))
        r = draft[2]
        self.assertEqual(len(r["changed_boards"]),3)
        self.assertEqual((r["changed_connections"],r["unchanged_connections"]),(64,650))
        self.assertEqual(len(r["unverified_lines"]),62)
        self.assertEqual({v["key"] for v in selected},set(r["option_keys"]))
        self.assertEqual(r["changed_records"],sorted(k for item in selected for k in item["records"]))
        self.assertFalse(r["publishable"])
        with self.assertRaisesRegex(ValueError,"32"):
            preview_board(*self.inputs,batch(*selected,options[1]))

    def test_multi_layout_and_same_layout_pin_audit(self):
        info = self.info
        self.assertEqual(info["same_name_nets"],382)
        self.assertEqual(info["pending_rules"],0)
        self.assertEqual(len(info["unmapped"]),748)
        self.assertEqual(sum(len(v["terminals"]) for v in info["unmapped"]),2180)
        self.assertTrue(all(len(v["terminals"]) == len(v["records"]) for v in info["unmapped"]))
        ambiguous = [v for v in info["traces"] if v["ambiguous_records"]]
        self.assertEqual(len(ambiguous),6)
        self.assertEqual(len({i for v in ambiguous for i in v["ambiguous_records"]}),6)
        self.assertTrue(all(v["endpoints"].startswith("DC1.1 ") for v in ambiguous))
        a,b,c,d,e = info["options"][:5]
        self.assertEqual(a["same_name_boards"], [3,3])
        self.assertEqual([x["status"] for x in (a,b,c,d,e)],["holds"]*3+["unverified"]*2)
        combo = batch(a,b,d,e)
        places = operation_areas(info,combo)
        self.assertEqual(places, ["D00_Review::Board1","D00_Review::PCB1"])
        archive,model,r = preview_board(*self.inputs, combo)
        self.assertEqual((r["changed_connections"],r["unchanged_connections"]), (8,706))
        self.assertEqual((r["failed_rules"],r["pending_rules"]), (6,1))
        self.assertEqual([g["status"] for g in r["groups"]], ["fails"]*2+["unverified"]*2)
        self.assertEqual(sorted(r["unverified_lines"]),sorted(d["lines"]+e["lines"]))
        self.assertEqual(r["groups"][0]["pins"][0]["peer_after"],"U1.18")
        self.assertEqual(len(r["changes"]),len(r["changed_records"]))
        snapshot = inspect_board(archive,model)
        self.assertEqual(snapshot["options"][2],dict(c,operation=snapshot["options"][2]["operation"]))
        self.assertEqual(snapshot["checks"], [v for v in r["checks"] if v["key"] not in {"locality","routing"}])
        self.assertEqual(r["routing"], dict(line_count=51,arc_count=5,via_count=0,total=56,
                                            nets_with_records=6,affected_nets=8))
        self.assertEqual([x["routing"]["line_count"] for x in r["groups"][0]["changes"]], [5,5])
        self.assertEqual([x["routing"]["total"] for x in r["groups"][1]["changes"]], [0,0])
        self.assertTrue(any(x["routing"]["partial"] for x in r["changes"]))
        self.assertTrue(all(len(x["routing"]["sample_records"])<=12 for x in r["changes"]))
        self.assertEqual(next(x["status"] for x in r["checks"] if x["key"]=="routing"), "unverified")
        restored = preview_board(archive,model,r["inverse_operation"])
        self.assertEqual(_contents(restored[0]), _contents(self.inputs[0]))
        self.assertEqual((restored[2]["failed_rules"],restored[2]["pending_rules"]),(0,0))
        self.assertEqual(self.inputs, tuple(p.read_bytes() for p in self.paths))

    def test_fresh_import_does_not_erase_unchecked_change(self):
        opt = self.info["options"][3]
        archive,model,report = preview_board(*self.inputs, opt["operation"])
        self.assertEqual((report["failed_rules"],report["pending_rules"]), (0,1))
        self.assertFalse(report["groups"][0]["verified"])
        fresh = inspect_board(archive,model)
        pending = [r["key"] for r in fresh["rules"] if r["status"]=="unverified"]
        self.assertEqual(pending, ["assignmentBaseline"])
        self.assertEqual(report["rule_changes"][0]["after"], "unverified")
        undo = preview_board(archive,model,report["inverse_operation"])
        self.assertEqual(undo[2]["rule_changes"][0]["after"], "holds")
        self.assertFalse(undo[2]["publishable"])
        self.assertEqual(self.inputs, tuple(p.read_bytes() for p in self.paths))
