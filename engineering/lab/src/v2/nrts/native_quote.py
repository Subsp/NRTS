"""Resolve a bounded, literal native design record from a host-approved snapshot.

Only the host chooses a source row. No archive path or arbitrary line number is
accepted from the user. The normalized design line can differ from its physical line.
"""
from collections import defaultdict
from io import BytesIO
import json
from zipfile import BadZipFile,ZipFile

from .board_view import _head
from .kernel import Problem,require
from .refresh import read


def _records(data,locations):
    todo=defaultdict(set)
    for member,line in locations:
        require(isinstance(member,str) and member.endswith(".epru") and
                type(line) is int and 0<line<=1_500_000,"source.locator","native coordinate")
        todo[member].add(line)
    result={}
    left=256*1024**2
    with ZipFile(BytesIO(data)) as z:
        for member,positions in todo.items():
            matches=[x for x in z.infolist() if x.filename==member]
            require(len(matches)==1 and matches[0].file_size<=left,"source.locator","ambiguous or oversized archive member")
            scope=None
            with z.open(matches[0]) as stream:
                top=max(positions)
                for i in range(1,top+1):
                    raw=stream.readline(min(left+1,1024**2+1))
                    require(raw and len(raw)<=min(left,1024**2),"source.locator","unreadable record")
                    left-=len(raw)
                    head,sep,body=raw.rstrip(b"\r\n").partition(b"||")
                    if i not in positions and b"DOCHEAD" not in head:
                        continue
                    require(sep,"source.locator","not a native row")
                    h=json.loads(head)
                    fields=json.loads(body.removesuffix(b"|"))
                    if h.get("type")=="DOCHEAD":
                        scope=(fields["docType"],fields["uuid"])
                    if i in positions:
                        result[member,i]=(scope,h,fields,raw.rstrip(b"\r\n").decode("utf-8"))
    return result


def _select(data,row,role):
    record=json.loads(row["text"])
    loc=row["locator"]
    kind=record.get("kind")
    require(kind in ("Component","Pad","Net") and record.get("id")==loc.get("entity")
            and record["nativeKey"]==loc["nativeKey"],"source.locator","missing source identity")
    key=record["nativeKey"]
    source=record["source"]
    require(source["archiveMember"]==loc["member"] and source["recordLine"]==loc["line"],
            "source.locator","record no longer matches its snapshot")
    scope=tuple(key[:2]) if kind=="Component" else ("PCB",key[0])
    place=loc["member"],loc["line"]
    wanted=[place]
    if role=="designator":
        names=record.get("designatorSources",[])
        require(kind=="Component" and len(names)==1,"source.locator","ambiguous designator")
        name=names[0]
        wanted.append((name["archiveMember"],name["recordLine"]))
    elif role in ("model","device"):
        label=row.get("display",{})
        require(kind=="Component" and label.get("model"),"source.locator","missing device binding")
        link=label["linkArchive"],label["linkLine"]
        model=label["archive"],label["line"]
        wanted.extend([link,model])
    else:
        require(role=="record","source.locator","unsupported record type")
    found=_records(data,wanted)
    actual,h,fields,_=found[place]
    require(actual==scope and h.get("id","")==source["recordId"] and
            ("editTicket" not in source or source["editTicket"]==h.get("ticket")),"source.locator","different source row")
    if role=="designator":
        place=wanted[-1]
        owner,h,fields,_=found[place]
        require(owner==scope and h["type"]=="ATTR" and h["id"]==name["recordId"] and
                fields["parentId"]==key[-1] and fields["key"]=="Designator" and fields["value"]==record["designator"],
                "source.locator","unverified part designation")
    if role in ("model","device"):
        parent,attr,info,_=found[link]
        owner,meta,item,_=found[model]
        require(parent==scope and attr["type"]=="ATTR" and info["key"]=="Device"
                and info["parentId"]==key[-1] and info["value"]==label["device"]
                and owner==("DEVICE",label["device"]) and meta["type"]=="META" and item["title"]==label["model"],
                "source.locator","unverified library attribution")
        place=model if role=="model" else link
    raw=found[place][3]
    return dict(member=place[0],line=place[1],text=raw,role=role)


def original(lib,key,w,base,doc,sha,index,role="record"):
    require(lib and lib.workspace(key).path==w.path and w.roots is None and not w.frozen,
            "investigation.scope","host source required")
    rev,state=w.read()
    require(type(base) is int and base==rev,"edit.conflict",rev)
    current,data=read(lib,key,state,doc)
    require(sha==current and state["bindings"][doc]["ext"]==".epro2" and
            type(index) is int and 0<=index<state["sources"][doc]["count"],"source.stale",doc)
    row,=w.source_rows(state["sources"][doc],index)
    try:
        result=_select(data,row,role)
    except (BadZipFile,ValueError,KeyError,IndexError,TypeError,AttributeError,RuntimeError) as e:
        raise Problem("source.locator","native record mismatch") from e
    _head(w,rev)
    return result
