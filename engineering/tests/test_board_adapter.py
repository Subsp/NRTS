"""Offline D00 adapter checks. Optional full fixture uses two explicitly configured read-only files."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import unittest
import zipfile

from nrts.engineering.board import compare_board, inspect_board, preview_board


def _hash(data):
    return sha256(data).hexdigest()


def _packed(stream, extra=b"sample artwork"):
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("project2.json", b"{}")
        z.writestr("sample.epru", stream)
        z.writestr("IMAGE/readme.txt", extra)
        z.comment = b"fixture"
    return buf.getvalue()


def _contents(archive):
    with zipfile.ZipFile(BytesIO(archive)) as z:
        return {name: z.read(name) for name in z.namelist()}


def _fixture():
    """Two distinct layouts with the same local identifiers, signal names, and three-way bus."""
    lines = []
    model = ["package D00_Review {"]
    edges = []

    def emit(kind, record, **fields):
        if isinstance(record, list):
            record = json.dumps(record)
        header = {"type": kind, "ticket": len(lines) + 1, "id": record}
        lines.append(json.dumps(header) + "||" + json.dumps(fields, indent=None) + "|")
        return len(lines)

    for name in ("Type_Connector", "UnplacedScope", "SharedElectricalNet", "DesignTerminal"):
        kind = "port" if name == "DesignTerminal" else "part"
        model.extend([f"    // nrts-id: {name}", f"    {kind} def {name};"])
    for zone in ("A", "B"):
        uid = zone.lower() * 32
        emit("DOCHEAD", "", docType="PCB", uuid=uid)
        emit("META", "META", title=zone, board="")
        nets = ["TEST_TX", "TEST_RX", "BUS"]
        net_rows = [emit("NET", ["NET", s]) for s in nets]
        scope = f"Scope_{zone}_g{zone}"
        model.extend([f"    // nrts-id: g{zone} | PCB {uid}",
                      f"    part {scope} : D00_Review::UnplacedScope {{"])
        mapping = (("J1", [0, 1]), ("U1", [0, 1, 2]), ("Q1", [2]), ("Q2", [2]))
        pin_lists = [[], [], []]
        for i, (ref, assignments) in enumerate(mapping):
            component = f"x{i}"
            comp_row = emit("COMPONENT", component)
            emit("ATTR", "ref" + component, key="Designator", parentId=component, value=ref)
            part = f"Ref_{ref}_c{zone}{i}"
            model.extend([f"        // nrts-id: c{zone}{i} | PCB {uid} record {component} @{comp_row}",
                          f"        part {part} : D00_Review::Type_Connector {{"])
            for j, group in enumerate(assignments, 1):
                row = emit("PAD_NET", ["PAD_NET", component, str(j), f"p{j}"], padNet=nets[group], untouched=123)
                pin_id = f"P{zone}{i}{j}"
                pin = f"Pin_{j}_{pin_id}"
                model.extend([f"            // nrts-id: {pin_id} | PAD_NET @{row}",
                              f"            port {pin} : D00_Review::DesignTerminal;"])
                pin_lists[group].append((row, pin_id, f"{scope}.{part}.{pin}"))
            model.append("        }")
        for j, name in enumerate(nets[:2]):
            left, right = (p[2] for p in pin_lists[j])
            edges.extend([f"    // nrts-id: N{zone}{j} | NET @{net_rows[j]} | same layout only",
                          f"    connection Net_{name}_N{zone}{j} connect {left} to {right};"])
        shared = f"Net_BUS_N{zone}2"
        model.extend([f"        // nrts-id: N{zone}2 | NET @{net_rows[2]} | multi-terminal same layout only",
                      f"        part {shared} : D00_Review::SharedElectricalNet {{"])
        for row, pin_id, path in pin_lists[2]:
            model.extend([f"            // nrts-id: TAP{pin_id}",
                          f"            port Tap_{pin_id} : D00_Review::DesignTerminal;"])
            edges.extend([f"    // nrts-id: L{pin_id} | NET @{net_rows[2]} | PAD_NET @{row}",
                          f"    connection Attach_{pin_id} connect {path} to {scope}.{shared}.Tap_{pin_id};"])
        model.extend(["        }", "    }"])
    archive = _packed(("\r\n".join(lines)+"\r\n").encode())
    header = f"// sample.epro2 | SHA256 {_hash(archive)}"
    text = "\r\n".join([header, *model, *edges, "}", ""])
    return archive, text.encode()


def _reissue(pair, key):
    return next(opt["operation"] for opt in inspect_board(*pair)["options"] if opt["key"] == key)


class SampleBoardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = _fixture()
        cls.result = inspect_board(*cls.original)
        cls.x, cls.y = cls.result["options"]
        cls.first = preview_board(*cls.original, cls.x["operation"])

    def test_trace_terminals_preserve_record_order_and_layout(self):
        rows = self.result["traces"]
        direct = [r for r in rows if r["net"] == "TEST_TX"]
        self.assertEqual(len(direct), 2)
        self.assertNotEqual(direct[0]["board"], direct[1]["board"])
        self.assertTrue(set(direct[0]["records"]).isdisjoint(direct[1]["records"]))
        for row in direct:
            self.assertEqual(row["terminals"], ["J1.1", "U1.1"])
            self.assertEqual(row["endpoints"], "J1.1 ↔ U1.1")
        for row in rows:
            self.assertEqual(len(row["terminals"]), len(row["records"]))
            if row["kind"] == "branch":
                self.assertEqual(len(row["terminals"]), 1)
                self.assertEqual(row["endpoints"], row["terminals"][0] + " ↔ " + row["net"])

    def test_structure_and_coverage(self):
        p = self.result
        self.assertEqual((p["connections"], len(p["traces"])), (10, 10))
        self.assertEqual(p["coverage"], dict(nets=6, total_nets=6, pads=14, total_assigned=14,
                                              total_pads=14, direct=4, branches=6))
        self.assertEqual(p["profile"], "d00")
        self.assertEqual(p["rules"][0]["status"], "unverified")
        self.assertFalse(p["publishable"])
        self.assertNotEqual(self.x["key"], self.y["key"])
        self.assertEqual(self.x["component"], "J1")
        self.assertEqual(self.x["nets"], self.y["nets"])
        json.dumps(p, allow_nan=False)

    def test_local_delta_and_exact_members(self):
        original, text = self.original
        updated, model, delta = self.first
        self.assertEqual(delta["changed_boards"], [self.x["board"]])
        self.assertEqual(delta["changed_connections"], 2)
        self.assertEqual(delta["unchanged_connections"], 8)
        self.assertEqual(delta["status"], "pending_review")
        self.assertFalse(delta["publishable"])
        self.assertEqual(set(delta["changed_records"]), set(self.x["records"]))
        self.assertEqual(sorted(delta["unverified_lines"]), sorted(self.x["lines"]))
        self.assertEqual({q["net"] for q in delta["changes"]}, {"TEST_TX", "TEST_RX"})
        self.assertEqual({q["record_after"] for q in delta["changes"]}, set(self.x["records"]))
        old = _contents(original)
        new = _contents(updated)
        self.assertEqual(old.keys(), new.keys())
        self.assertEqual([k for k in old if old[k] != new[k]], ["sample.epru"])
        records = old["sample.epru"].splitlines(keepends=True)
        expected = records.copy()
        a, b = self.x["records"]
        expected[a-1] = records[a-1].replace(b"TEST_TX", b"TEST_RX")
        expected[b-1] = records[b-1].replace(b"TEST_RX", b"TEST_TX")
        self.assertEqual(b"".join(expected), new["sample.epru"])
        edits = [i+1 for i, (a, b) in enumerate(zip(text.splitlines(True), model.splitlines(True), strict=True)) if a != b]
        self.assertEqual(edits, sorted([1, *self.x["lines"]]))
        self.assertEqual(_hash(updated), delta["archive_sha256"])
        self.assertEqual(_hash(model), delta["model_sha256"])
        self.assertEqual(inspect_board(*self.original), self.result)

    def test_inverse_and_replay(self):
        archive, model, delta = self.first
        inverse = delta["inverse_operation"]
        self.assertEqual(inverse, _reissue((archive, model), self.x["key"]))
        undo = preview_board(archive, model, inverse)
        self.assertEqual(_contents(undo[0]), _contents(self.original[0]))
        self.assertEqual(compare_board(*self.original, *undo[:2])["changed_connections"], 0)
        replay = preview_board(*undo[:2], undo[2]["inverse_operation"])
        self.assertEqual(replay[:2], self.first[:2])

    def test_disjoint_changes_and_selective_undo(self):
        only_x = self.first[:2]
        only_y = preview_board(*self.original, self.y["operation"])[:2]
        xy = preview_board(*only_x, _reissue(only_x, self.y["key"]))[:2]
        yx = preview_board(*only_y, _reissue(only_y, self.x["key"]))[:2]
        self.assertEqual(xy, yx)
        self.assertEqual(compare_board(*self.original, *xy)["changed_connections"], 4)
        self.assertEqual(compare_board(*only_y, *xy)["changed_boards"], [self.x["board"]])
        restored_y = preview_board(*xy, _reissue(xy, self.x["key"]))
        self.assertEqual(restored_y[:2], only_y)

    def test_operation_validation(self):
        op = self.x["operation"]
        a, b = op["records"]
        branch = next(t for t in self.result["traces"] if t["kind"] == "branch")
        invalid = [None, {}, {**op, "kind": "unsupported"}, {**op, "records": [a, a]},
                   {**op, "records": [True, b]}, {**op, "records": [a, branch["records"][0]]},
                   {**op, "board": self.y["board"]}, {**op, "records": [a, self.y["records"][1]]},
                   {**op, "model_sha256": "changed"}, {**op, "archive_sha256": "changed"}]
        for item in invalid:
            with self.subTest(item=item), self.assertRaises(ValueError):
                preview_board(*self.original, item)
        with self.assertRaisesRegex(ValueError, "刷新"):
            preview_board(*self.first[:2], op)
        self.assertEqual(preview_board(*self.original, {**op, "records": [b, a]})[:2], self.first[:2])

    def test_missing_or_wrong_evidence(self):
        b, m = self.original
        wrong = [
            m.replace(b"D00_Review", b"WrongPackage", 1),
            m.replace(b"port def DesignTerminal", b"part def DesignTerminal", 1),
            m.replace(b".Pin_1_PA01 to", b".Pin_2_PA02 to", 1),
            m.replace(b"Tap_PA13", b"Tap_PA12", 1),
            m.replace(b"Scope_A_gA.Ref_J1_cA0", b"Scope_B_gB.Ref_J1_cB0", 1),
            m.replace(b"record x0", b"record x1", 1),
            m.replace(b"NET @3 ", b"NET @4 ", 1),
            m.replace(b"port Pin_1_PA01", b"port Pin_1_PA02", 1),
            m.replace(b"// nrts-id: PA01", b"// missing: PA01", 1),
            m.replace(b"SHA256 ", b"SHA256 0", 1), m[:-4], b"\xff",
        ]
        for i, body in enumerate(wrong):
            self.assertNotEqual(body, m)
            with self.subTest(i=i), self.assertRaises(ValueError):
                inspect_board(b, body)
        with self.assertRaisesRegex(ValueError, "摘要"):
            inspect_board(self.first[0], m)
        with self.assertRaisesRegex(ValueError, "归网"):
            inspect_board(self.first[0], m.replace(_hash(b).encode(), _hash(self.first[0]).encode()))

    def test_unknown_changes_and_invalid_archive(self):
        b, m = self.original
        for damaged in (b"", b"plain text", b[:-120]):
            with self.assertRaises(ValueError):
                inspect_board(damaged, m)
        data = _contents(b)["sample.epru"]
        extra = _packed(data, b"new art")
        revised = m.replace(_hash(b).encode(), _hash(extra).encode())
        self.assertEqual(inspect_board(extra, revised)["connections"], 10)
        with self.assertRaisesRegex(ValueError, "结构"):
            compare_board(b, m, extra, revised)
        repeated = _packed(data + data)
        with self.assertRaisesRegex(ValueError, "多段"):
            inspect_board(repeated, m.replace(_hash(b).encode(), _hash(repeated).encode()))


@unittest.skipUnless(os.environ.get("NRTS_TEST_BOARD") and os.environ.get("NRTS_TEST_D00"),
                     "An explicitly supplied local camera fixture is required")
class CameraBoardTest(unittest.TestCase):
    def test_camera_roundtrip(self):
        archive = Path(os.environ["NRTS_TEST_BOARD"])
        model = Path(os.environ["NRTS_TEST_D00"])
        base = archive.read_bytes(), model.read_bytes()
        overview = inspect_board(*base)
        self.assertEqual(overview["profile"], "camera-d00")
        self.assertEqual(overview["connections"], 714)
        self.assertEqual(overview["coverage"], dict(nets=431, total_nets=1179, pads=1059, total_assigned=3239,
                                                    total_pads=4080, direct=345, branches=369))
        self.assertEqual(len(overview["options"]), 126)
        a, b, c = overview["options"][:3]
        self.assertEqual([o["records"] for o in (a, b, c)], [[30043,30042],[39680,39681],[45381,45382]])
        one = preview_board(*base, a["operation"])
        both = preview_board(*one[:2], _reissue(one[:2], b["key"]))
        back = preview_board(*both[:2], _reissue(both[:2], a["key"]))
        undo = preview_board(*back[:2], _reissue(back[:2], b["key"]))
        self.assertEqual([q[2]["failed_rules"] for q in (one, both, back, undo)], [3, 6, 3, 0])
        self.assertEqual([q[2]["changed_connections"] for q in (one, both, back, undo)], [2]*4)
        self.assertEqual(back[:2], preview_board(*base, b["operation"])[:2])
        diff = compare_board(*base, *both[:2])
        self.assertEqual([x["line"] for x in diff["changes"]], [5131, 5235, 5265, 5585])
        self.assertEqual(diff["unchanged_connections"], 710)
        self.assertEqual(diff["unverified_lines"], [])
        differential = preview_board(*base, overview["options"][3]["operation"])[2]
        self.assertEqual(differential["failed_rules"], 0)
        self.assertEqual(len(differential["unverified_lines"]), 2)
        self.assertFalse(differential["publishable"])
        self.assertEqual(compare_board(*base, *undo[:2])["changed_connections"], 0)
        self.assertEqual(_contents(undo[0]), _contents(base[0]))
        self.assertEqual(base, (archive.read_bytes(), model.read_bytes()))
        self.assertFalse(any(q[2]["publishable"] for q in (one, both, back, undo)))

    def test_peer_pin_still_matters(self):
        """A separately imported, matching model may move only the controller end."""
        from nrts.engineering.board_projection import Projection
        from nrts.engineering.board_records import read_native
        archive = Path(os.environ["NRTS_TEST_BOARD"]).read_bytes()
        model = Path(os.environ["NRTS_TEST_D00"]).read_bytes()
        native = read_native(archive)
        candidate = native.changed((29864, 29866))
        text = Projection(model, native).exchange(29864, 29866, _hash(candidate))
        checks = inspect_board(candidate, text)["rules"]
        self.assertEqual([q["key"] for q in checks if q["status"] == "fails"],
                         ["aSend", "aReceive", "combined"])
        with self.assertRaises(ValueError):
            compare_board(archive, model, candidate, text)
