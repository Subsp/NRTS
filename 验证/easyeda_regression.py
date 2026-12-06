"""Check final EasyEDA records; optionally compare an official board PADS export."""
import argparse
import collections
import copy
import hashlib
import io
import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "智能体"))
from easyeda import design_lines, design_snapshot
from generate import checked_evidence, validate, version_anchor
from reader import Reader


def compact_history():
    file = io.BytesIO()
    def event(kind, data, **meta):
        return json.dumps(dict(type=kind, **meta)) + "||" + json.dumps(data) + "|\n"
    def section(uid, client):
        return event("DOCHEAD", dict(docType="PCB", uuid=uid, client=client))
    def net(value, ticket):
        return event("PAD_NET", {"padNet": value} if value else "", ticket=ticket, id='["PAD_NET","c","1","p"]')
    with zipfile.ZipFile(file,"w") as z:
        z.writestr("project2.json", "{}")
        z.writestr("a.epru", section("board","a")+
                   event("ATTR",dict(key="Designator",parentId="c",value="U1"),ticket=4,id="ref")+
                   net("FINAL", 9)+section("removed","a")+net("GHOST", 1)+
                   event("DELETE_DOC", {"isDelete": True}, ticket=2,id="deleted"))
        z.writestr("b.epru", section("board","z")+net("LOSE-TIE",9)+net("OLDER",3)+
                   section("other","a")+net("REMOVED-PIN",1)+net(None,3))
        for page in ("page-A","page-B"):
            data=event("DOCHEAD",dict(docType="SCH_PAGE",uuid=page,client="a"))
            data+=event("ATTR",dict(parentId="u",key="Designator",value="U1"),ticket=1,id="name")
            data+=event("ATTR",dict(parentId="w",key="Net Name",value="LOCAL"),ticket=2,id="label")
            z.writestr(page+".epru",data)
    output = "\n".join(design_lines(file.getvalue()))
    assert '"FINAL"' in output and '="U1" pin="1"' in output
    for page in ("page-A","page-B"):
        assert f'| {page} | ATTR label ' in output and f'| {page} | ATTR name ' in output
    assert not any(label in output for label in ["GHOST","LOSE-TIE","OLDER","REMOVED-PIN"])
    return "Cross-member FIFO reversal, client tie, pin deletion, document deletion, designator projection passed"


def native_modern():
    file = io.BytesIO()
    def section(kind, uid, **meta):
        return (f'{json.dumps({"type":"DOCHEAD"})}||{json.dumps({"docType":kind,"uuid":uid,"version":"892"})}|\n'
                f'{json.dumps({"type":"META","id":"meta"})}||{json.dumps(meta)}|\n')
    def attr(parent, label, value, uid):
        return (f'{json.dumps({"type":"ATTR","id":uid})}||'
                f'{json.dumps({"parentId":parent,"key":label,"value":value})}|\n')
    with zipfile.ZipFile(file,"w") as z:
        z.writestr("project2.json", '{"config":{"title":"Native Fixture"}}')
        z.writestr("native.epru",
            section("BOARD","main-board", title="Main Board") +
            section("SCH","main-sch", title="Main schematic", board="main-board") +
            section("SCH_PAGE","page-A", title="TitleOnlyV99", schematic="main-sch") +
            attr("box","@Page Name","First page","title") +
            attr("box","Version","R2","sheet-revision") +
            attr("part","Version","IC-7","component-revision") +
            attr("part","Designator","Module","identity-a") +
            section("SCH_PAGE","page-B", title="TitleOnlyV99", schematic="main-sch") +
            attr("part","Designator","Module","identity-b") +
            section("PCB","pcb-A", title="Main layout", board="main-board") +
            attr("h","Designator","Module","layout-pin") +
            section("SCH_PAGE","broken", title="Detached", schematic="wrong-sch") +
            attr("p","Designator","Module","unscoped"))
    return file.getvalue()


def native_legacy():
    file = io.BytesIO()
    manifest = {"boards":{"board-name":{"schematic":"schematic-id","pcb":"layout-id"}},
                "schematics":{"schematic-id":{"name":"Sheet collection","version":"editor rev",
                    "sheets":[{"name":"legacy page","id":3,"uuid":"sheet-id","version":"editor rev"}]}},
                "pcbs":{"layout-id":{"title":"legacy PCB"}}}
    with zipfile.ZipFile(file,"w") as z:
        z.writestr("project.json",json.dumps(manifest))
        rows = [["ATTR","loc","box","@Page Name","legacy sheet"],
                ["ATTR","rev","box","Version","rev.A"],
                ["ATTR","wrong","r","Version","wrong"]]
        z.writestr("SHEET/schematic-id/3.esch","\n".join(json.dumps(row) for row in rows))
        z.writestr("PCB/layout-id.epcb",'["COMPONENT","local-1"]\n')
    lines, scopes = design_snapshot(file.getvalue())
    sheet = next(s for s in scopes if s["scope"]["chain"][-1]["id"]=="sheet-id" and s["end"]>s["start"])
    chain = sheet["scope"]["chain"]
    assert [(node["kind"],node["id"],node["ownedBy"]) for node in chain] == [
        ("PROJECT","project.json",""),("BOARD","board-name","archive-member"),
        ("SCH","schematic-id","boards.schematic"),("SCH_PAGE","sheet-id","schematics.sheets")]
    assert chain[-1]["revisions"] == [
        {"value":"rev.A","member":"SHEET/schematic-id/3.esch","recordLine":2,"field":"title-block.Version"}]
    pcb = next(s["scope"]["chain"] for s in scopes if s["scope"]["chain"][-1]["id"]=="layout-id")
    assert pcb[-1]["ownedBy"]=="boards.pcb" and pcb[-2]["id"]=="board-name"
    assert lines == list(design_lines(file.getvalue()))


def fail_scope(action):
    try:
        action()
    except ValueError as exc:
        assert getattr(exc,"code",None)=="evidence.design_scope_invalid", exc
    else:
        raise AssertionError("invalid design scope accepted")


def scoped_evidence(work):
    project = work/"project"
    project.mkdir()
    (project/"对象.json").write_text('{"id":"rack","name":"Rack","ports":[],"documentIds":{"fixture.epro2":"doc-fixture"}}',encoding="utf-8")
    (project/"关系.json").write_text('{"edges":[]}',encoding="utf-8")
    archive = project/"fixture.epro2"
    archive.write_bytes(native_modern())
    # Project.DocumentId has a separate identity namespace and is not the native UUID or file hash.
    doc = {"id":"N1","path":str(archive),"file":archive.name,"owner":"rack","documentId":"doc-fixture"}
    reader = Reader({"documents":[doc]},work)
    lines, spans = design_snapshot(archive.read_bytes())
    assert list(design_lines(archive.read_bytes())) == lines
    row = next(i for i,line in enumerate(lines,1) if "identity-a" in line)
    other = next(i for i,line in enumerate(lines,1) if "identity-b" in line)
    broken = next(i for i,line in enumerate(lines,1) if "unscoped" in line)

    def from_read(start,end):
        log = json.loads(reader.call("read_text",{"doc":"N1","start":start,"end":end})[0]["text"])
        proof = {"id":"proof","read_id":log["read_id"],"start":start,"end":end,"text":"Module",
                 "observation":"具名记录","roles":[],"versionScope":None}
        return log, proof

    log, proof = from_read(row,row)
    docs = {"N1":doc}
    accepted = checked_evidence(proof,{log["read_id"]:log},docs)
    assert accepted["documentId"] == doc["documentId"] and accepted["sha256"] != accepted["documentId"]
    chain = accepted["designScope"]["chain"]
    assert [(n["kind"],n["id"],n["ownedBy"]) for n in chain] == [
        ("PROJECT","project2.json",""),("BOARD","main-board","archive-member"),
        ("SCH","main-sch","META.board"),("SCH_PAGE","page-A","META.schematic")]
    assert chain[-1]["title"] == "TitleOnlyV99"
    assert [r["value"] for r in chain[-1]["revisions"]] == ["R2"]
    assert not version_anchor("Module","V99","TitleOnlyV99")
    assert not version_anchor("Module","R2","R2")
    assert version_anchor("Module","R2","Module revision R2")
    assert "versionScope" in accepted and accepted["versionScope"] is None
    title_line = next(i for i,line in enumerate(lines,1) if "SCH_PAGE page-A" in line)
    title_log, title_fact = from_read(title_line,title_line)
    title_fact.update(id="title",text="TitleOnlyV99")
    bad_version = {**proof,"versionScope":{"component":"Module","revision":"V99","anchor":"title"}}
    checked = validate({"evidence":[title_fact,bad_version],"objects":[],"ports":[],"edges":[],"deferred":[]},
                       [log,title_log],{"scope":"rack","documents":[doc]},
                       {"version":"1","dimensions":{"机械":{"types":[],"basis":[]}}})
    assert len(checked["invalidEvidence"]) == 1 and checked["invalidEvidence"][0]["issueCode"] == "version.anchor_missing"
    detached_log, detached_proof = from_read(broken,broken)
    fail_scope(lambda:checked_evidence(detached_proof,{detached_log["read_id"]:detached_log},docs))
    cross_log, cross_proof = from_read(row,other)
    assert len(cross_log["designContexts"])>=2
    fail_scope(lambda:checked_evidence(cross_proof,{cross_log["read_id"]:cross_log},docs))
    forged_read = copy.deepcopy(log)
    forged_read["designContexts"][0]["scope"]["chain"][-1]["id"]="invented"
    fail_scope(lambda:checked_evidence(proof,{log["read_id"]:forged_read},docs))
    invented = copy.deepcopy(accepted)
    invented["designScope"]["chain"][-1]["id"]="invented"
    fail_scope(lambda:checked_evidence(invented,{log["read_id"]:log},docs))

    definition = json.loads((ROOT/"建模规范/拓扑语义.json").read_text(encoding="utf-8"))["dimensions"]["机械"]
    plan = {"refinementVersion":1,"layerVersion":1,"scope":"rack","dimension":"机械","definition":definition,
            "selectionRows":[{"kind":"object","key":"@new:module","name":"Module","parent":"@module","evidence":[accepted]}]}
    fixtures = work/"fixtures"
    fixtures.mkdir()
    def scenario(label, change):
        proposal = copy.deepcopy(plan)
        change(proposal["selectionRows"][0]["evidence"][0])
        (fixtures/(label+".json")).write_text(json.dumps(proposal,ensure_ascii=False),encoding="utf-8")
    scenario("good",lambda p:None)
    scenario("wrong-page",lambda p:p["designScope"]["chain"][-1].update(id="page-B"))
    scenario("cross-owner",lambda p:p["designScope"]["chain"][1].update(id="forged-board"))
    scenario("missing-scope",lambda p:p.pop("designScope"))
    scenario("revision-label",lambda p:p["designScope"]["chain"][-1]["revisions"][0].update(value="V99"))
    scenario("changed-sha",lambda p:p.update(sha256="0"*64))
    scenario("wrong-document",lambda p:p.update(documentId="doc-invented"))
    scenario("title-as-version",lambda p:p.update(versionScope={
        "component":"Module","revision":"V99","anchor":"title","file":p["doc"],"owner":p["owner"],
        "location":f"第{title_line}-{title_line}行","start":title_line,"end":title_line,"excerpt":"TitleOnlyV99",
        "sha256":p["sha256"],"documentId":p["documentId"],"designScope":p["designScope"]}))
    return project,fixtures


def desktop_native(work, project, fixtures):
    csc = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    exe = work/"NativeDesignProbe.exe"
    (work/"智能体").mkdir()
    shutil.copy2(ROOT/"智能体/easyeda.py",work/"智能体/easyeda.py")
    shutil.copytree(ROOT/"建模规范",work/"建模规范")
    subprocess.run([str(csc),"/nologo","/nowarn:0649","/codepage:65001","/target:exe","/platform:x64",
                    "/main:NativeDesignProbe","/out:"+str(exe),"/reference:System.Windows.Forms.dll",
                    "/reference:System.Drawing.dll","/reference:System.Web.Extensions.dll","/reference:System.IO.Compression.dll","/reference:System.Runtime.Serialization.dll","/reference:Microsoft.CSharp.dll",
                    str(Path(__file__).with_name("NativeDesignProbe.cs")),*map(str,sorted((ROOT/"源码").glob("*.cs")))],check=True)
    subprocess.run([str(exe),str(project),str(fixtures)],check=True,
                   env={**os.environ,"LAYERDESK_PYTHON":sys.executable})


def scoped_regression():
    native_legacy()
    with tempfile.TemporaryDirectory(prefix="nrts-native-design-") as folder:
        work=Path(folder)
        project,fixtures=scoped_evidence(work)
        if os.name=="nt":
            desktop_native(work,project,fixtures)
    return "Native design scope, document identity, original snapshot, and independent revalidation passed"


def compare(archive, official):
    envelope = json.loads(official.read_text(encoding="utf-8-sig"))
    assert envelope["ok"] and envelope["value"]
    by_board = collections.defaultdict(set)
    for line in design_lines(archive.read_bytes()):
        if " | Designator@" not in line:
            continue
        record, _, marker = line.rpartition(" | Designator@")
        label, pin = marker.split("=", 1)[1].rsplit(" pin=", 1)
        if " | PAD_NET " in record:
            _, board, data = record.split(" | ", 2)
            _, net = json.JSONDecoder().raw_decode(data[len("PAD_NET "):])
            attr = json.loads(data[len("PAD_NET ")+net:].strip())
            name = attr.get("padNet")
        else:
            member, raw = record.split(" | ", 1)
            data = json.loads(raw)
            if data[0] != "PAD_NET":
                continue
            board = Path(member.rsplit(":",1)[0]).stem
            name = data[3]
        if name:
            by_board[board].add((json.loads(label)+"."+str(json.loads(pin)), name))
    result=[]
    for row in envelope["value"]:
        exported = row["netlist"]
        assert isinstance(exported,str) and exported.startswith("!PADS-POWERPCB")
        pins=set()
        net=None
        for line in exported.splitlines():
            if line.startswith("*SIGNAL* "):
                net=line[9:].strip()
            elif line.startswith("*"):
                net=None
            elif net:
                pins.update((endpoint,net) for endpoint in line.split())
        projected = by_board[row["pcb"]]
        result.append(dict(board=row["board"], pcb=row["pcb"], official=len(pins), projected=len(projected),
                           missing=sorted(pins-projected), extra=sorted(projected-pins)))
    return dict(archive=archive.name,sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),boards=result)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", nargs=2, metavar=("ARCHIVE","OFFICIAL_JSON"),type=Path,action="append",default=[])
    parser.add_argument("--output", type=Path)
    args=parser.parse_args()
    report={"synthetic":compact_history(),"scope":scoped_regression(),"official":[compare(a,o) for a,o in args.compare]}
    text=json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text,encoding="utf-8")
    print(text)
    sys.exit(int(any(b["missing"] or b["extra"] for x in report["official"] for b in x["boards"])))
