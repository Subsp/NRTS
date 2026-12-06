"""Offline native archive vectors using both independent product entry points."""
import argparse
from collections import Counter
import copy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "智能体"))
from easyeda import design_lines
from native_facts import canonical, design_path, fingerprint, parse, same_net

BOARD, OTHER = "0" * 16, "1" * 16
PCB, OLD, ORPHAN, AMBIGUOUS, DELETED = (c * 32 for c in "23456")
SCH, PAGE = "7" * 32, "8" * 32


def zip_bytes(files):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, contents in files.items():
            archive.writestr(zipfile.ZipInfo(name), contents)
    return output.getvalue()


def line(kind, value, key="", ticket=0):
    return canonical({"type": kind, "ticket": ticket, "id": key}) + "||" + canonical(value) + "|\n"


def modern(title="布局 🧪", broken=None):
    def header(kind, uid, **meta):
        return line("DOCHEAD", {"docType": kind, "uuid": uid, "client": "a", "version": "102"}) + line("META", meta, "meta")

    def attr(parent, name, value, key, **extra):
        return line("ATTR", dict(parentId=parent, key=name, value=value, **extra), key)

    def component(key, name):
        return line("COMPONENT", {}, key) + attr(key, "Designator", name, "ref-" + key)

    def pad(component, term, key, net, ticket=1):
        return line("PAD_NET", {"padNet": net} if net is not None else "", canonical(["PAD_NET", component, term, key]), ticket)

    def net(name):
        return line("NET", {}, canonical(["NET", name]))

    data = header("BOARD", BOARD, title="V2.1") + header("BOARD", OTHER, title="V2.1")
    data += header("SCH", SCH, board=BOARD) + header("SCH_PAGE", PAGE, schematic=SCH, title="drawing")
    data += attr("box", "@Page Name", "P", "name") + attr("box", "Version", "Rev.A", "v")
    data += attr("c", "Version", "library only", "v2")
    data += line("COMPONENT", {"partId": "logical"}, "schematic-device") + attr("schematic-device", "Symbol", "sym", "sym-ref")
    data += header("PCB", PCB, board=BOARD, title=title)
    data += "".join(component(k, name) for k, name in (("j", "J1"), ("u", "U1"), ("c", "C1"), ("f", "F1"), ("j2", "J1")))
    data += "".join(net(name) for name in ("A", "B", "C"))
    data += "".join([pad("j", "J18", "ja", "A"), pad("j", "C14", "jb", "A"),
                     pad("c", "1", "c1", "A"), pad("c", "2", "c2", "B"),
                     pad("u", "V", "u1", "B"), pad("f", "1", "f1", "B"), pad("f", "2", "f2", "C"),
                     pad("u", "OUT", "u2", "C"), pad("j", "J18", "ja2", "A"),
                     pad("j", "DROP", "old", "A"), pad("j", "DROP", "old", None, 2),
                     pad("j", "J18", "ja", "B", 0)])
    data += attr("j", "Device", "dev", "device") + attr("j", "Footprint", "foot", "footprint")
    data += header("SYMBOL", "sym") + line("PIN", {"partId": "logical"}, "pin")
    data += attr("pin", "Pin Number", "J18", "number", partId="logical")
    data += header("DEVICE", "dev", attributes={"Symbol": "sym", "Footprint": "foot"})
    data += header("FOOTPRINT", "foot") + line("PAD", {"num": "J18"}, "ja") + line("PAD", {"num": "J18"}, "ja2")
    data += header("PCB", OLD, board=BOARD, title="PCB1") + component("j", "J1") + net("A") + pad("j", "H12", "ja", "A")
    data += header("PCB", ORPHAN, board="", title="PCB1") + component("x", "J1") + net("A") + pad("x", "1", "x", "A")
    data += header("PCB", AMBIGUOUS, board=BOARD) + line("META", {"board": OTHER}, "other-parent")
    data += header("PCB", DELETED, board=BOARD) + line("DELETE_DOC", {"isDelete": True}, "delete", ticket=9)
    if broken == "invalid-uuid":
        data += header("PCB", "not-a-uuid", board=BOARD)
    elif broken == "missing-doc-id":
        data += line("DOCHEAD", {"docType": "PCB"})
    elif broken == "duplicate-property":
        data += '{"type":"META","type":"ATTR"}||{}|\n'
    elif broken == "truncated":
        data += '{"type":"META","id":"broken"}||{"title":'
    elif broken == "duplicate-net":
        data += line("DOCHEAD", {"docType": "PCB", "uuid": PCB, "client": "a"})
        data += line("NET", {}, '[ "NET", "A" ]')
    elif broken == "contradictory-pad":
        data += line("DOCHEAD", {"docType": "PCB", "uuid": PCB, "client": "a"})
        data += pad("j", "DIFFERENT", "ja", "B")
    elif broken == "tied-parent":
        data += line("DOCHEAD", {"docType": "PCB", "uuid": PCB, "client": "a"})
        data += line("META", {"title": title, "board": OTHER}, "meta")
    elif broken == "deleted-parent-repeated-meta":
        data += line("DOCHEAD", {"docType": "BOARD", "uuid": BOARD, "client": "a"})
        data += line("DELETE_DOC", {"isDelete": True}, "delete", ticket=9)
        data += line("DOCHEAD", {"docType": "PCB", "uuid": PCB, "client": "a"})
        data += line("META", {"title": title, "board": BOARD}, "duplicate")
    return zip_bytes({"project2.json": "{}", "archive.epru": data})


def legacy():
    manifest = {"boards": {"first": {"schematic": SCH, "pcb": PCB}}, "schematics": {
        SCH: {"name": "diagram", "sheets": [{"name": "legacy", "id": 2, "uuid": PAGE, "version": "editor-1"}]}},
        "pcbs": {PCB: {"title": "board"}}}
    pcb = [["COMPONENT", "c"], ["ATTR", "label", 0, "c", 0, 0, 0, "Designator", "J1"],
           ["NET", "local"], ["PAD_NET", "c", "1", "local", "p1"], ["PAD_NET", "c", "1", "local", "p2"]]
    page = [["ATTR", "a", "box", "@Page Name", "page"], ["ATTR", "b", "box", "Version", "Rev.A"]]
    return zip_bytes({"project.json": json.dumps(manifest), f"PCB/{PCB}.epcb": "\n".join(map(canonical, pcb)),
                      f"SHEET/{SCH}/2.esch": "\n".join(map(canonical, page))})


def command(args, output, code=0):
    proc = subprocess.run([str(ROOT / "NRTS.exe"), *map(str, args), str(output)], timeout=120)
    data = json.loads(output.read_text(encoding="ascii"))
    assert proc.returncode == code, (args[0], proc.returncode, data.get("message"))
    return data


class Index:
    def __init__(self, package):
        self.package = package
        self.entities = {e["id"]: e for e in package["entities"]}
        self.keys = {(e["kind"], *e["nativeKey"]): e for e in package["entities"]}
        self.facts = {(f["predicate"], f["subjectRef"], f["objectRef"]): f for f in package["facts"]}

    def ref(self, kind, *key):
        return self.keys[kind, *key]["id"]

    def has(self, predicate, subject, target):
        return (predicate, subject, target) in self.facts

    def check_lines(self, raw):
        lines = list(design_lines(raw))
        for f in self.package["facts"]:
            for loc in f["sources"]:
                if loc.get("recordLine") is None or "normalizedLineStart" not in loc or loc["recordId"] == "DOCHEAD":
                    continue
                number = loc["normalizedLineStart"]
                assert number == loc["normalizedLineEnd"]
                assert lines[number - 1].startswith(f'{loc["archiveMember"]}:{loc["recordLine"]} | '), loc
                if self.package["format"] == "epro2":
                    assert " " + loc["recordId"] + " " in lines[number - 1], loc


def both(base, raw, suffix, label):
    source = base / (label + suffix)
    source.write_bytes(raw)
    py = parse(raw, "fixture", "F")
    expected = base / (label + "-python.json")
    expected.write_bytes((canonical(py) + "\n").encode("ascii"))
    cs = base / (label + "-csharp.json")
    command(["--native-facts-export", source, "fixture", "F"], cs)
    assert cs.read_bytes() == expected.read_bytes(), label
    receipt = command(["--native-facts-verify", source, "fixture", "F", expected], base / (label + "-verify.json"))
    assert receipt == {"ok": True, "fingerprint": py["fingerprint"]}
    return source, expected, py


def run(base):
    vector = json.loads((Path(__file__).parent / "fixtures/native-facts-vectors.json").read_text(encoding="utf-8"))
    schema = json.loads((ROOT/"智能体/native-facts.schema.json").read_text(encoding="utf-8"))
    assert canonical(vector["canonicalValue"]) == vector["canonicalText"]
    assert fingerprint(vector["canonicalValue"]) == vector["canonicalHash"]
    src, expected, result = both(base, modern(), ".epro2", "modern")
    assert set(schema["$defs"]["package"]["required"]) == result.keys()
    assert {f["predicate"] for f in result["facts"]} == set(schema["$defs"]["fact"]["properties"]["predicate"]["enum"])
    assert result == parse(src.read_bytes(), "fixture", "F")
    assert result["fingerprint"] == vector["modernFingerprint"]
    old_src, _, old = both(base, legacy(), ".epro", "legacy")
    assert old["fingerprint"] == vector["legacyFingerprint"]
    idx, older = Index(result), Index(old)
    for source, index in ((src, idx), (old_src, older)):
        index.check_lines(source.read_bytes())  # T11 and fixed vector T12
    pad = lambda owner, ref, board=PCB: idx.ref("Pad", board, owner, ref)
    component = lambda ref: idx.ref("Component", "PCB", PCB, ref)
    board = idx.ref("Board", "BOARD", BOARD)
    layout = idx.ref("NativeDesignMember", "PCB", PCB)
    schematic = idx.ref("NativeDesignMember", "SCH", SCH)
    page = idx.ref("NativeDesignMember", "SCH_PAGE", PAGE)
    p, q, alternative = pad("j", "ja"), pad("j", "jb"), pad("j", "ja", OLD)
    assert same_net(result, p, q)["netRef"] == idx.ref("Net", PCB, "A")  # T01
    assert same_net(result, p, alternative) is None  # T02
    assert command(["--native-facts-same-net", src, "fixture", "F", p, q], base/"same.json")["result"] == same_net(result, p, q)
    assert command(["--native-facts-same-net", src, "fixture", "F", p, alternative], base/"different.json")["result"] is None
    for n, before, after, ends in (("c", p, pad("u", "u1"), ("c1", "c2")),
                                    ("f", pad("u", "u1"), pad("u", "u2"), ("f1", "f2"))):
        path = design_path(result, before, [(component(n), pad(n, ends[0]), pad(n, ends[1]))], after)
        first, middle, last = path["steps"]
        assert middle["componentRef"] == component(n) and first["netRef"] != last["netRef"]  # T03 and T04
        assert same_net(result, before, after) is None
    assert all(idx.has("componentOwnsPad", component("j"), pad("j", key)) for key in ("ja", "ja2", "jb"))  # T05
    assert not any(e.get("designator") in ("J18", "C14") for e in idx.entities.values())  # T06
    other = parse(modern("layout 2"), "fixture", "F")
    assert not (idx.entities.keys() & Index(other).entities.keys())  # T07
    assert not (idx.entities.keys() & Index(parse(src.read_bytes(), "fixture", "F2")).entities.keys())
    for target, code in ((ORPHAN, "native.parent_unresolved"), (AMBIGUOUS, "native.parent_ambiguous")):
        ref = idx.ref("NativeDesignMember", "PCB", target)
        assert any(i["memberRef"] == ref and i["code"] == code for i in result["issues"])  # T08/T09
        assert not any(pred == "nativeMemberParent" and left == ref for pred, left, _ in idx.facts)
    assert ("NativeDesignMember", "PCB", DELETED) not in idx.keys
    assert not any(e.get("terminalLabel") == "DROP" for e in idx.entities.values())
    assert idx.has("nativeMemberParent", page, schematic) and idx.has("nativeMemberParent", schematic, board)  # T13
    assert idx.has("nativeMemberParent", layout, board)  # T14
    assert older.has("nativeMemberParent", older.ref("NativeDesignMember", "SCH_PAGE", PAGE), older.ref("NativeDesignMember", "SCH", SCH))
    assert [r["rawFields"]["value"] for r in idx.entities[page]["declaredRevisions"]] == ["Rev.A"]
    assert idx.entities[page]["editVersions"] == ["102"]
    mapping = [f for f in result["facts"] if f["predicate"] == "mapsPinToPad"]
    assert {f["objectRef"] for f in mapping} == {p, pad("j", "ja2")}
    assert len({f["subjectRef"] for f in mapping}) == 1
    assert all(len(f["sources"]) == 7 for f in mapping)
    assert any(f["predicate"] == "componentHasPin" and f["nativeMemberRef"] == page for f in result["facts"])
    assert not any(f["predicate"] in ("sameNet", "specifiedMate", "hasDesignPath") for f in result["facts"])

    changed = base / "changed.epro2"
    changed.write_bytes(modern("after-change"))
    targets = [(changed, expected, "snapshot"), (src, expected, "identity")]
    for bad, proof, label in targets:
        assert not command(["--native-facts-verify", bad, "fixture", "wrong" if label=="identity" else "F", proof],
                           base/(label+"-error.json"), code=1)["ok"]  # T10
    for key in ("parserVersion", "facts", "classification"):
        forged = copy.deepcopy(result)
        if key == "parserVersion":
            forged[key] += ".retired"
        elif key == "facts":
            next(f for f in forged[key] if f["predicate"] == "padOnNet")["objectRef"] = "forged"
        else:
            forged["facts"][0]["validationStatus"] = "inferred by model"
        del forged["fingerprint"]
        forged["fingerprint"] = fingerprint(forged)
        proof = base / ("forged-" + key + ".json")
        proof.write_bytes((canonical(forged)+"\n").encode("ascii"))
        assert not command(["--native-facts-verify", src, "fixture", "F", proof], base/(key+"-refused.json"), code=1)["ok"]
    for variant in ("invalid-uuid", "missing-doc-id", "duplicate-property", "truncated"):
        raw = modern(broken=variant)
        try:
            parse(raw, "fixture", "F")
        except ValueError:
            pass
        else:
            raise AssertionError("invalid input accepted: " + variant)
        bad = base / (variant + ".epro2")
        bad.write_bytes(raw)
        assert not command(["--native-facts-export", bad, "fixture", "F"], base/(variant+".json"), code=1)["ok"]
    for variant, issue in (("duplicate-net", "native.net_ambiguous"), ("contradictory-pad", "native.pad_assignment_ambiguous")):
        _, _, package = both(base, modern(broken=variant), ".epro2", variant)
        v = Index(package)
        assert any(i["code"] == issue for i in package["issues"])
        assert same_net(package, v.ref("Pad", PCB, "j", "ja"), v.ref("Pad", PCB, "j", "jb")) is None
    _, _, conflict = both(base, modern(broken="tied-parent"), ".epro2", "tied-parent")
    layout = Index(conflict).ref("NativeDesignMember", "PCB", PCB)
    problem = next(i for i in conflict["issues"] if i["memberRef"]==layout)
    assert problem["code"]=="native.parent_ambiguous" and len(problem["sources"])==2
    assert all("normalizedLineStart" not in s for s in problem["sources"])
    assert not any(f["predicate"]=="nativeMemberParent" and f["subjectRef"]==layout for f in conflict["facts"])
    raw = modern(broken="deleted-parent-repeated-meta")
    _, _, removed = both(base, raw, ".epro2", "deleted-parent-repeated-meta")
    remaining = Index(removed)
    assert ("NativeDesignMember", "PCB", PCB) not in remaining.keys
    remaining.check_lines(raw)
    print(json.dumps({"status": "PASS", "coverage": "T01–T14 and extended native format vectors",
                      "fingerprints": {"modern": result["fingerprint"], "legacy": old["fingerprint"]},
                      "facts": dict(Counter(f["predicate"] for f in result["facts"]))}, ensure_ascii=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--work", type=Path)
    args = cli.parse_args()
    if args.work:
        args.work.mkdir(parents=True)
        run(args.work)
    else:
        with tempfile.TemporaryDirectory(prefix="nrts-native-facts-") as temp:
            run(Path(temp))
