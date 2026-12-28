"""A module-to-module design trace across one explicit InterfaceUsage.

Containment is not a conductor. The two pin/net subgraphs are joined only by
the checked scheduled mate. The requested order carries no direction claim.
"""
from . import board_pair,net_segments,layout_finder,native_quote,assembly
from .kernel import require
from .board_view import _head

POLICY="one-scheduled-mating-and-two-module-chains-v1"
MAX_DEPTH=32
MAX_CONTACTS=24


def lineage(state,connection,side):
    """List the containing parts, starting with the owner of this exact interface end."""
    items=state["items"]
    part=items[connection[side]]["owner"]
    seen=[]
    while part and items.get(part,{}).get("kind")=="part":
        require(part not in seen and len(seen)<MAX_DEPTH and items[part]["file"]==connection["file"],
                "pair.target","invalid containment")
        seen.append(part)
        part=items[part].get("owner")
    return seen


def _owners(state,connection,side,selected,retired):
    path=lineage(state,connection,side)
    opposite=lineage(state,connection,"right" if side=="left" else "left")
    require(selected in path and selected not in opposite,"pair.target","module does not identify that side")
    path=path[:path.index(selected)+1]
    records={k:[] for k in path}
    for doc,b in state["bindings"].items():
        for link in b["links"]:
            if (link["id"] in records and link.get("origin")==assembly.ORIGIN and
                    link.get("role")=="PartUsage" and link.get("group")==connection["group"]):
                ref=dict(doc=doc,sha=b["sha256"],index=link["index"],locator=link["locator"],code=link["externalId"])
                records[link["id"]].append(ref)
    owners=[]
    for k in reversed(path):
        refs=records[k]
        require(k not in retired and refs and len({x["code"] for x in refs})==1,
                "pair.stale","module missing equipment evidence")
        owners.append(dict(id=k,code=refs[0]["code"],name=state["items"][k]["name"],citations=refs))
    return owners


def _part(index,row):
    device=index.library.get(row["device"])
    model=device.get("model") if device and row["libraryPart"]==device["footprint"] else None
    return dict(id=row["id"],ref=row["ref"],model=model)


def _local(reader,w,base,end,query):
    """Resolve a chip only inside the already proven layout. Never choose by name across boards."""
    def gap(reason):
        return dict(qualified=False,reason=reason,peer=None,contacts=[])
    if end["status"]!="corroborated":
        return gap(end["reason"])
    if not end["localTrace"]:
        return gap("local_gap")
    doc,sha,member=end["doc"],end["sha"],end["member"]
    if not query and "peer" not in end:
        return dict(qualified=True,reason=None,peer=None,contacts=[])
    _,_,index=reader._open(w,base,doc,sha)
    if query:
        matches=[]
        for row in index.items.values():
            if row["member"]!=member:
                continue
            part=_part(index,row)
            if query in (part["ref"],part["model"],part["id"]):
                matches.append(part)
        if len(matches)!=1:
            return gap("peer_ambiguous" if matches else "peer_missing")
        peer=matches[0]
        if peer["id"]==end["component"]:
            return gap("peer_is_connector")
    else:
        peer=end["peer"]
    _,layout=net_segments._read(reader,w,base,doc,sha,member,end["component"],peer["id"])
    net=end["network"]["id"]
    contacts=[p for p in layout.contacts.get(peer["id"],[]) if p["net"]==net]
    if not contacts or any(not p["verified"] for p in contacts):
        return gap("peer_not_on_net")
    if len(contacts)>MAX_CONTACTS:
        return gap("peer_contact_limit")
    # The occurrence, schematic number if present, footprint and net were checked by
    # net_segments. Reference the exact pad allocation(s), including repeated numbers.
    return dict(qualified=True,reason=None,peer=peer,contacts=contacts)


def inspect(reader,w,base,connection,source,target,*,source_device="",target_device="",
            progress=None,cancelled=None):
    reader.check(w)
    require(all(type(k) is str and k for k in (source,target,connection)) and source!=target and
            all(type(m) is str and len(m)<=150 for m in (source_device,target_device)),
            "pair.target","two declared modules and optional exact local designations")
    def notify(n,total=5):
        if progress:
            progress(n,5)
        layout_finder._check(cancelled)
    pair=board_pair.inspect(reader,w,base,connection,progress=notify,cancelled=cancelled)
    rev,state=w.read()
    require(base==rev,"edit.conflict",rev)
    relation=pair["connection"]
    retired=assembly.outdated(state,w)
    order=[k for k in board_pair.SIDES if source in lineage(state,relation,k)]
    require(len(order)==1,"pair.target","one unique start required")
    order.append("right" if order[0]=="left" else "left")
    legs={}
    for i,(side,selected,device) in enumerate(zip(order,(source,target),(source_device,target_device))):
        chain=_owners(state,relation,side,selected,retired)
        end=pair["ends"][side]
        require(chain[-1]["id"]==end["owner"] and chain[-1]["code"]==end["deviceCode"]
                and end["terminal"] not in retired and all(pair["documents"].get(c["doc"])==c["sha"]
                      for a in chain for c in a["citations"]),"pair.stale","unbound module path")
        local=_local(reader,w,base,end,device)
        legs[side]=dict(modules=chain,device=device,**local)
        notify(i+4)
    supported=pair["status"]=="design_pair" and all(leg["qualified"] for leg in legs.values())
    request=dict(connection=connection,source=source,target=target,source_device=source_device,target_device=target_device)
    route=dict(policy=POLICY,order=order,request=request,legs=legs,
               status="documented_path" if supported else "stopped_at_boundary",
               crossing=connection if supported else None,physicalContinuity="unknown",
               direction="unknown",physicalApplicability="unknown",merged=False,readOnly=True)
    board_pair.verify(reader,w,pair,cancelled)
    return dict(pair=pair,route=route)


def quote(reader,w,pair,route,side,field,*,index=0,occurrence=0):
    """Reconstruct the complete path before disclosing one of its original binding rows."""
    base=pair["revision"]
    fresh=inspect(reader,w,base,**route["request"])
    require(fresh==dict(pair=pair,route=route),"pair.stale","trace changed")
    require(side in board_pair.SIDES and type(index) is int and index>=0 and
            type(occurrence) is int and occurrence>=0,"pair.proof","one path record")
    leg=route["legs"][side]
    if field=="module":
        require(index<len(leg["modules"]),"pair.proof","unknown owner")
        pins=leg["modules"][index]["citations"]
        require(occurrence<len(pins),"pair.proof","unknown declaration")
        pin=pins[occurrence]
        rev,state=w.read()
        require(rev==base,"edit.conflict",rev)
        row,=w.source_rows(state["sources"][pin["doc"]],pin["index"])
        require(row["locator"]==pin["locator"] and row["fields"]["object_id"]==pin["code"],
                "pair.proof","different equipment row")
        answer=dict(pin,text=row["text"],revision=base,columns=row.get("columns",{}),
                    format=state["bindings"][pin["doc"]]["ext"])
    else:
        require(field=="peer_pad" and occurrence==0 and index<len(leg["contacts"]),"pair.proof","no such peer pad")
        end=pair["ends"][side]
        pad=leg["contacts"][index]
        raw=native_quote.original(reader.lib,reader.key,w,base,end["doc"],end["sha"],pad["index"])
        require(raw["line"]==pad["line"],"pair.proof","different allocation")
        answer=dict(doc=end["doc"],sha=end["sha"],index=pad["index"],revision=base,archive=raw["member"],
                    text=raw["text"],line=raw["line"])
    board_pair.verify(reader,w,pair)
    _head(w,base)
    return answer
