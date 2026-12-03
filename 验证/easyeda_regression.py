"""Check final EasyEDA records; optionally compare an official board PADS export."""
import argparse
import collections
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "智能体"))
from easyeda import design_lines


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
    report={"synthetic":compact_history(),"official":[compare(a,o) for a,o in args.compare]}
    text=json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text,encoding="utf-8")
    print(text)
    sys.exit(int(any(b["missing"] or b["extra"] for x in report["official"] for b in x["boards"])))
