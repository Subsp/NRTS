"""A cross-board investigation must have an explicit scoped mate and two separate local proofs."""
from typing import Literal

from .. import board_pair,board_route
from ..kernel import digest,packed,require
from .contract import Key,Offset,Word,result,safe_word,tool

End=Literal["start","end"]
Proof=Literal["schedule","module","board","peer_pad","pin","number","footprint","pad","net"]


def route_spec(trace):
    q=trace["route"]["request"]
    return (q["connection"],q["source"],q["target"],q["source_device"],q["target_device"],
            digest(packed(trace).encode()))


def ref_info(p,uid):
    x=p.items[uid]
    return dict(ref=p.obj(uid),name=safe_word(x["name"],p.shared))


def chain(p,row,side):
    return board_route.lineage(p.state,row,side)


def ends(p,row):
    a,b=chain(p,row,"left"),chain(p,row,"right")
    return [k for k in a if k not in b],[k for k in b if k not in a]


def catalog(p):
    return {x["id"]:x for x in board_pair.catalog(p.state)
            if p.book.includes(x["id"]) and (not p.scope[2] or x["group"]==p.scope[2])}


def lookup(p,rel,source,target,a,b):
    row=catalog(p).get(rel)
    require(row,"pair.target","registered interface required")
    ids=ends(p,row)
    require(any(source in left and target in right for left,right in (ids,ids[::-1])),
            "pair.target","one owner on each side")
    trace=board_route.inspect(p.reader,p.w,p.rev,rel,source,target,
                              source_device=a,target_device=b,cancelled=p.stop)
    for doc,sha in trace["pair"]["documents"].items():
        p.touch(doc,sha)
    return trace


def summary(p,trace,handle):
    pair,route=trace["pair"],trace["route"]
    data=dict(path=handle,status=route["status"],crossed=bool(route["crossing"]),
              interfaceSupport=pair["status"],reason=pair["reason"],
              scheduledMate=p.obj(pair["connection"]["id"]),scheduleCitations=len(pair["citations"]),
              documentsChecked=len(pair["documents"]),boardNetsMerged=False,direction="unknown",
              physicalContinuity="unknown",physicalApplicability="unknown")
    for tag,side in zip(("start","end"),route["order"]):
        leg=route["legs"][side]
        end=pair["ends"][side]
        chain=leg["modules"]
        e=dict(owners=len(chain),terminal=p.obj(end["terminal"]),
               module=ref_info(p,chain[0]["id"]),board=ref_info(p,chain[-1]["id"]),
               localTrace=bool(end["localTrace"] and leg["qualified"]),
               evidence=end["status"],stopReason=leg["reason"] or end["reason"],
               boardEvidence=end.get("boardEvidence"),
               repeatedContacts=len(end.get("paths",())),peerPads=len(leg["contacts"]))
        if end["status"]=="corroborated":
            layout=p.design_ref(end["doc"],end["sha"],end["member"])
            e.update(layout=layout,snapshot=end["sha"][:12],
                     connector=p.refs.bind("component",layout,end["component"]),
                     designator=safe_word(end["reference"]["ref"],p.shared,designator=True),
                     terminalNumber=safe_word(end["reference"]["pin_number"],p.shared,designator=True),
                     network=p.refs.bind("net",layout,end["network"]["id"]),
                     networkLine=end["network"]["line"],participants=end["network"]["components"])
            if peer:=leg["peer"]:
                e.update(peer=p.refs.bind("component",layout,peer["id"]),
                         peerDesignator=safe_word(peer["ref"],p.shared,designator=True),
                         peerModel=safe_word(peer.get("model"),p.shared))
        data[tag]=e
    return data


class Crossings:
    def setup_crossing(self,d):
        self.current_crossing=None
        ctx=getattr(d,"board_pair",None)
        if d.pcb and getattr(d.pcb,"from_board_pair",None):
            ctx=d.pcb.from_board_pair[0]
        if ctx and ctx.get("route") and (ctx.get("key"),ctx.get("group"),ctx.get("base"))==(d.key,d.active_group,d.rev):
            trace=dict(pair=ctx["result"],route=ctx["route"])
            self.current_crossing=self.refs.bind("crossing",*route_spec(trace))

    @tool
    def board_links(self,start:Key|None=None,end:Key|None=None,code:Word|None=None,offset:Offset=0):
        """仅查已入模接线表的显式配接。start、end 可用 objects 查到的模块或板卡句柄，不区分方向。
        code 为接线表连接编号。候选不等于实物或已核实路径。每侧从板到模块列出可追溯对象，不含共同上级。
        有多个候选时必须区分，不以同名网络补线。"""
        from .project import page
        a,b=(self.resolve(x,{"part"}) if x else None for x in (start,end))
        options=[]
        for row in catalog(self).values():
            if code and code!=row["key"]:
                continue
            left,right=ends(self,row)
            if not left or not right:
                continue
            if not any((not a or a in x) and (not b or b in y) for x,y in ((left,right),(right,left))):
                continue
            def side(ids):
                return dict(depth=len(ids),owners=[ref_info(self,k) for k in ids[:5]],
                            outer=ref_info(self,ids[-1]))
            options.append(dict(mate=self.obj(row["id"]),code=safe_word(row["key"],self.shared,designator=True),
                                left=side(left),right=side(right)))
        return result(dict(page(options,offset,4),declarationsOnly=True,physicalContinuity="unknown"))

    @tool
    def trace_boards(self,mate:Key,start:Key,end:Key,start_device:Word|None=None,end_device:Word|None=None):
        """从 board_links 的一个 mate 与两侧模块或板卡句柄，按提问顺序核对两条归属链、端口、配接表和两个板内网络。
        ownership_unverified 表示缺少可核对的版图归属链，不能称为矛盾。declared_board_mismatch 表示已有归属和接线表冲突。
        可分别用 start_device 和 end_device 给出准确位号或器件型号。缺依据停在板边界，不接替代器件。
        设计配接不证明实物导通或方向，两侧的同名网络永不合并。"""
        rel=self.resolve(mate)
        a,b=(self.resolve(key,{"part"}) for key in (start,end))
        trace=lookup(self,rel,a,b,start_device or "",end_device or "")
        handle=self.refs.bind("crossing",*route_spec(trace))
        return result(summary(self,trace,handle),"crossing",trace=trace,mode="path")

    def crossing(self,path):
        uid=path or self.current_crossing
        require(uid,"pair.target","no active path")
        *args,expected=self.refs.get(uid,"crossing")
        trace=lookup(self,*args)
        require(route_spec(trace)[-1]==expected,"pair.stale","crossing no longer matches")
        return uid,trace

    @tool
    def open_crossing(self,path:Key|None=None,network:End|None=None):
        """回到完整跨板路径，或者展开其中一端板内网。network 为 start 或 end，按提问顺序。path 省略时用当前路径。
        不完整端点不能展开。始终重新核对两端原件。"""
        handle,trace=self.crossing(path)
        data=summary(self,trace,handle)
        if not network:
            return result(data,"crossing",trace=trace,mode="path")
        require(data[network]["localTrace"],"pair.boundary","local route unavailable")
        side=trace["route"]["order"][network=="end"]
        return result(dict(data,localOnly=network),"crossing",trace=trace,mode="net",side=side)

    @tool
    def crossing_evidence(self,field:Proof,side:End|None=None,path:Key|None=None,record:Offset=0):
        """重新核验跨板路径的指定依据。schedule 为配接表，其他项要给 start 或 end。
        module 或 board 为模块或板卡的原行，peer_pad 为该端芯片焊盘，pad 为连接件焊盘。
        record 从 0 起区分同号焊盘或多处引用。原文只在本机显示。"""
        handle,trace=self.crossing(path)
        pair,route=trace["pair"],trace["route"]
        require((field=="schedule")==(side is None),"agent.arguments","side required except for schedule")
        key="schedule" if not side else route["order"][side=="end"]
        if field in ("module","board","peer_pad"):
            leg=route["legs"][key]
            if field=="peer_pad":
                count=len(leg["contacts"])
                option=dict(field=field,index=record)
            else:
                i=0 if field=="module" else len(leg["modules"])-1
                count=len(leg["modules"][i]["citations"])
                option=dict(field="module",index=i,occurrence=record)
            raw=board_route.quote(self.reader,self.w,pair,route,key,**option)
        else:
            count=len(pair["citations"] if key=="schedule" else pair["ends"][key].get("paths",[]))
            raw=board_pair.quote(self.reader,self.w,pair,key,field="row" if key=="schedule" else field,index=record)
        loc=raw.get("locator",{})
        line=loc.get("row") or raw.get("line") or loc.get("line")
        self.touch(raw["doc"],raw["sha"])
        data=dict(path=handle,record=record,available=count,side=side,field=field,line=line,
                  source=self.source_ref(raw["doc"],raw["sha"]),snapshot=raw["sha"][:12],
                  originalReopened=True,physicalContinuity="unknown")
        return result(data,"crossing",trace=trace,mode="quote",raw=raw,line=line,field=field,
                      side=key,position=side,record=record)

def present(d,a):
    from ..dialog import board_pairs as ui,board_review
    tr=a["trace"]
    ctx=dict(ui._context(d),result=tr["pair"],route=tr["route"],proofChoice=None,cells=())
    ui.verify(d,ctx)
    if a["mode"]=="path":
        return ui.restore(d,ctx)
    if a["mode"]=="net":
        return ui._net(d,ctx,a["side"])
    board_review.clear(d)
    raw=a["raw"]
    d.board_pair=dict(ctx,cells=ui._cells(raw))
    name={"module":"模块","board":"板卡","peer_pad":"器件焊盘","schedule":"配接表","pad":"配接端焊盘",
          "footprint":"封装焊盘","pin":"符号引脚","number":"引脚编号","net":"网络"}[a["field"]]
    label={"start":"起点","end":"终点",None:""}[a["position"]]+name
    d.original_title=label+(" · 第 "+str(a["line"])+" 行" if a["line"] else "")
    d.original=raw["text"]
    d.original_note=d.source_name(raw["doc"])+" · "+raw["sha"][:12]
    d.task="D3"
    return ui._page(d,dict(mode="quote",side=a["side"],field=a["field"],index=a["record"],line=a["line"],
                     doc=raw["doc"],locator=raw.get("locator",{}),sha=raw["sha"],archive=raw.get("archive"),
                     size=(4 if d.viewport_small or d.simple else 5) if d.board_pair["cells"] else 185),0)
