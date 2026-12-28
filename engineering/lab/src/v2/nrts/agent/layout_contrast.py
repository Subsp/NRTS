"""Compare the labels of two explicit occurrences. No joining of object identities."""
from collections import Counter,defaultdict
import re

from ..kernel import require
from .contract import safe_word,result


ORDER=("network_and_peers","peers","network","left_only","right_only","ambiguous","same")
VIEWS={"all":ORDER,"changes":ORDER[:3],"one_side":ORDER[3:5],"ambiguous":("ambiguous",),"shared":("same",)}


def natural(number):
    return tuple((1,int(k),len(k)) if len(k)<18 and k.isascii() and k.isdigit()
                 else (0,k.casefold(),k) for k in re.split(r"([0-9]+)",number))


def side(board,ref):
    """Never pair by title, a partial designator, or a preferred duplicate."""
    matches=[part for part in board.parts.values() if part["ref"]==ref and ref!="未标位号"]
    require(len(matches)<=1,"agent.ambiguous_target","multiple exact designators in layout")
    require(matches,"view.scope","exact designator missing on this layout")
    part=matches[0]
    counts=Counter(r["ref"] for r in board.parts.values())
    nets=set()
    rows=defaultdict(list)
    for uid,end in board.pins[part["id"]]:
        nets.add(uid)
        n=board.nets[uid]
        rows[end["number"]].append(dict(network=uid,name=n["name"],netLine=n["line"],
                                          line=end["line"],pinLine=end["pinLine"],pad=end["pad"]))
    peers={}
    witnesses={}
    for uid in nets:
        peer=[]
        witness=defaultdict(list)
        for r in board.nets[uid]["ends"]:
            if r["part"]==part["id"]:
                continue
            name=board.parts[r["part"]]["ref"]
            if counts[name]!=1 or name=="未标位号":
                peer=None
                break
            peer.append((name,r["number"]))
            witness[name,r["number"]].append(dict(ref=name,number=r["number"],line=r["line"],
                                                  connector=bool(board.parts[r["part"]]["label"].get("connector"))))
        witnesses[uid]=witness
        peers[uid]=tuple(sorted(peer)) if peer else None
    record=dict(board.design,title=board.data["name"],parent=board.data["parent"],
                parentKnown=bool(board.data["boardRef"]),component=part["id"],line=part["line"],
                ref=ref,model=part["label"].get("model"),networks=len(nets),terminals=len(rows),
                mappedPads=sum(map(len,rows.values())),incomplete=board.data["reasons"].get("incomplete",0))
    return record,rows,peers,witnesses


def compare(l,r,*,offset,limit,view,terminal):
    left,a,lp,lw=l
    right,b,rp,rw=r
    require((left["doc"],left["sha"],left["member"])!=(right["doc"],right["sha"],right["member"]),
            "agent.layout","two distinct design members required")
    def describe(group,peers):
        if not group:
            return None
        if len(group)>1:
            return dict(multiplicity=len(group))
        row=group[0]
        siblings=peers[row["network"]]
        return dict(row,multiplicity=1,peerCount=len(siblings) if siblings else None)
    def compare_one(number):
        x=describe(a.get(number),lp)
        y=describe(b.get(number),rp)
        reason="ambiguous"
        same_name=same_peers=None
        if max(len(a.get(number,())),len(b.get(number,())))==1:
            if not y:
                reason="left_only"
            elif not x:
                reason="right_only"
            elif x["name"]!="未命名网络" and y["name"]!="未命名网络":
                same_name=x["name"]==y["name"]
                if x["peerCount"] is not None and y["peerCount"] is not None:
                    same_peers=lp[x["network"]]==rp[y["network"]]
                    if same_name:
                        reason="same" if same_peers else "peers"
                    else:
                        reason="network" if same_peers else "network_and_peers"
        return dict(number=number,left=x,right=y,kind=reason,sameName=same_name,samePeerLabels=same_peers)
    rows=[compare_one(n) for n in set(a)|set(b)]
    rows.sort(key=lambda r:(ORDER.index(r["kind"]),natural(r["number"])))
    counts=Counter(row["kind"] for row in rows)
    wanted=[r for r in rows if r["kind"] in VIEWS[view] and (terminal is None or r["number"]==terminal)]
    require(not offset or offset<len(wanted),"agent.offset","no such comparison page")
    def evidence(slot,other,peers,others,source):
        if not slot or not slot.get("peerCount"):
            return
        uid=slot["network"]
        labels=Counter(peers[uid])
        delta=None
        if other and other.get("peerCount"):
            delta=labels-Counter(others[other["network"]])
        sample=[]
        for pair in sorted(delta or labels,key=lambda pair:(natural(pair[0]),natural(pair[1]))):
            for loc in source[uid][pair][:(delta or labels)[pair]]:
                if not loc["connector"]:
                    sample.append(loc)
                if len(sample)>=2:
                    break
            if len(sample)>=2:
                break
        slot.update(sample=sample,additionalLabels=sum(delta.values()) if delta is not None else None)
    for row in wanted[offset:offset+limit]:
        x,y=row["left"],row["right"]
        evidence(x,y,lp,rp,lw)
        evidence(y,x,rp,lp,rw)
    return dict(left=left,right=right,counts={k:counts[k] for k in ORDER},allTerminals=len(rows),
                both=sum(1 for r in rows if r["left"] and r["right"]),
                changed=sum(counts[k] for k in VIEWS["changes"]),sameListedModel=(
                left["model"]==right["model"] if left["model"] and right["model"] else None),
                view=view,terminal=terminal,offset=offset,stride=limit,total=len(wanted),
                next=offset+limit if offset+limit<len(wanted) else None,rows=wanted[offset:offset+limit])


def public(p,data):
    """Expose only bounded counts and re-openable same-session references."""
    def scope(info):
        layout=p.design_ref(info["doc"],info["sha"],info["member"])
        return dict(layout=layout,source=p.source_ref(info["doc"],info["sha"]),snapshot=info["sha"][:12],
                    component=p.refs.bind("component",layout,info["component"]),line=info["line"],
                    model=safe_word(info["model"],p.shared),parentKnown=info["parentKnown"],
                    verifiedNetworks=info["networks"],terminalNumbers=info["terminals"],pads=info["mappedPads"],
                    incompleteInLayout=info["incomplete"])
    left,right=scope(data["left"]),scope(data["right"])
    def slot(position,info):
        if not info or info["multiplicity"]>1:
            return info
        return dict(network=p.refs.bind("net",position["layout"],info["network"]),
                    name=safe_word(info["name"],p.shared),line=info["line"],
                    networkLine=info["netLine"],peerLabels=info["peerCount"],extra=info.get("additionalLabels"),
                    peerExamples=[dict(designator=safe_word(t["ref"],p.shared,designator=True),
                                       number=safe_word(t["number"],p.shared,designator=True),line=t["line"])
                                  for t in info.get("sample",[])])
    rows=[dict(number=safe_word(r["number"],p.shared,designator=True),kind=r["kind"],
               left=slot(left,r["left"]),right=slot(right,r["right"])) for r in data["rows"]]
    return dict(left=left,right=right,rows=rows,scope="verified_multi_component_pins_including_connectors",
                identity="not_established",order="unspecified",physicalApplicability="unknown",
                pairing="exact_terminal_labels_only",missingDoesNotMeanDisconnected=True,readOnly=True,
                **{k:data[k] for k in ("counts","changed","allTerminals","both","sameListedModel","total","offset","next","view")})


def inspect(p,left,right,designator,offset,view,terminal):
    require(left!=right,"agent.layout","select two different layouts")
    a=side(p.board_data(left,"pins",True),designator)
    p.check()
    b=side(p.board_data(right,"pins",True),designator)
    p.check()
    report=compare(a,b,offset=offset,limit=min(5,p.view_limit),view=view,terminal=terminal)
    return result(public(p,report),"layout_contrast",report=report)
