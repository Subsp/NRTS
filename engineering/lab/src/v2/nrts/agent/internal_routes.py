"""Verify the gap between two networks. An internal design statement is not a short circuit."""
from typing import Literal

from .. import passages
from ..kernel import digest,packed,require
from .contract import Key,Offset,Word,result,safe_word,tool

Side=Literal["schedule","left","right"]
Field=Literal["row","pin","number","footprint","pad","net"]


def stamp(trace):
    return digest(packed(trace).encode())


def lookup(p,request):
    require(request["group"]==p.scope[2],"passage.scope","wrong assembly")
    r=passages.inspect(p.reader,p.w,p.rev,cancelled=p.stop,**request)
    require(not r["merged"] and r["direction"]==r["physicalContinuity"]=="unknown",
            "pair.stale","only structural evidence")
    for doc,sha in r["documents"].items():
        p.touch(doc,sha)
    return r


def describe(p,layout,i,claim):
    connection=claim.get("connection")
    available={}
    if claim.get("citations"):
        available["schedule"]=dict(field="row",records=len(claim["citations"]))
        if claim["status"]=="declared_internal":
            for side in ("left","right"):
                paths=claim["ends"][side]["paths"]
                available[side]=dict(records=len(paths),firstFields=sorted(paths[0]["proofs"]) if paths else [])
    return dict(proofOptions=available,inspectPinSeparately=not available.get("left"),
                index=i,component=p.refs.bind("component",layout,claim["component"]),
                designator=safe_word(claim["ref"],p.shared,designator=True),
                numbers=[safe_word(x,p.shared,designator=True) for x in claim["numbers"]],
                networks=[p.refs.bind("net",layout,x) for x in claim["nets"]],
                status=claim["status"],scopeCandidates=claim["matchingCodes"],reason=claim["reason"],
                connection=p.obj(connection["id"]) if connection else None,
                code=safe_word(connection["key"],p.shared,designator=True) if connection else None,
                citations=len(claim.get("citations",())),direction="unknown",physicalContinuity="unknown")


def evidence(p,trace,boundary,side,field,record):
    require((side=="schedule")==(field=="row"),"pair.proof","schedule or original terminal")
    raw=passages.quote(p.reader,p.w,trace,boundary,side,field=field,index=record)
    p.touch(raw["doc"],raw["sha"])
    return raw


class InternalRoutes:
    @tool
    def internal_routes(self,layout:Key,start:Key,end:Key|None=None,start_number:Word|None=None,
                        end_number:Word|None=None,option:Offset=0):
        """检查一个两端器件，或两个器件间指定分段路径的各中介通路。用确切的版图及 component 句柄。
        option 从 0 起，每个方案单独调查。只承认当前已建范围内按两端原生键与引脚复核的内部设计声明。
        no_assembly 的 rows 仅表示两侧端点，可用 focus_design 逐网查看，无内部声明可引。
        不合并网络，不判电流方向、额定值或实物导通。无已建接线表、证据不足或搜索受限均须说明。"""
        request=dict(**self.design(layout),left=self.occurrence(layout,start),
                     right=self.occurrence(layout,end) if end else None,left_number=start_number,
                     right_number=end_number,group=self.scope[2],option=option,scope_offset=0,max_gaps=3)
        require(not end or start!=end,"segments.selection","use one device")
        trace=lookup(self,request)
        selection=self.refs.bind("passage",layout,start,end,start_number,end_number,option,stamp(trace))
        ends=trace.get("openEnds",trace["boundaries"])
        rows=[describe(self,layout,i,row) for i,row in enumerate(ends)]
        data={k:trace[k] for k in ("required","declared","merged","direction","physicalContinuity",
                                  "physicalApplicability","status","reason")}
        options=trace.get("options")
        data.update(route=selection,layout=layout,rows=rows,option=option,options=options,
                    next=option+1 if options and option+1<options else None,
                    checkedSources=len(trace["documents"]),hasBuiltScope=bool(trace.get("group")),
                    limited=trace.get("searchLimited",False),originalReopened=True)
        return result(data,"internal_route",trace=trace)

    @tool
    def internal_evidence(self,route:Key,boundary:Offset,side:Side="schedule",field:Field="row",
                          record:Offset=0,offset:Offset=0):
        """重建 internal_routes 的路径，按 rows 中的 index 选择中介。schedule 查声明原行，left/right 为声明两端。
        只用 proofOptions 列出的 side 和 field。没有内部依据时请改用 terminal 分别核对两脚，不要用此工具。
        引脚、焊盘、网络须用各自的 field。record 从 0 起选择多份证据，offset 按 next 翻页。原文只在本机显示。"""
        from ..dialog.board_pairs import _cells
        layout,left,right,a,b,option,signature=self.refs.get(route,"passage")
        trace=lookup(self,dict(**self.design(layout),left=self.occurrence(layout,left),
                     right=self.occurrence(layout,right) if right else None,left_number=a,right_number=b,
                     group=self.scope[2],option=option,scope_offset=0,max_gaps=3))
        require(stamp(trace)==signature,"pair.stale","path changed")
        raw=evidence(self,trace,boundary,side,field,record)
        cells=_cells(raw)
        size=(4 if self.narrow or self.simple else 5) if cells else 185
        total=len(cells or raw["text"])
        require(offset<total,"agent.offset","outside reference")
        loc=raw.get("locator",{})
        line=loc.get("row") or loc.get("line") or raw.get("line")
        return result(dict(route=route,boundary=boundary,side=side,record=record,field=field,
                           line=line,source=self.source_ref(raw["doc"],raw["sha"]),snapshot=raw["sha"][:12],
                           originalReopened=True,offset=offset,total=total,units="columns" if cells else "characters",
                           next=offset+size if offset+size<total else None,physicalContinuity="unknown"),
                      "internal_quote",trace=trace,raw=raw,line=line,boundary=boundary,side=side,
                      field=field,offset=offset,size=size)


def present(d,kind,a):
    from ..dialog import net_review,passage_review,board_review,scopes
    from ..dialog.board_pairs import _cells
    from .present import board
    trace=a["trace"]
    params=trace["request"]
    b=board(d,{k:params[k] for k in ("doc","sha","member")},True)
    args={k:params[k] for k in ("left","right","left_number","right_number")}
    reply=net_review.show(b,**args,offset=params["option"],passage=trace)
    d.task="D4"
    require(b.args.get("passage")==trace,"pair.stale","missing verified route")
    if kind=="internal_route":
        return reply
    raw=a["raw"]
    b.remember()
    board_review.clear(d)
    fields=dict(row="内部声明",pin="符号引脚",number="引脚编号",footprint="封装焊盘",pad="版图焊盘",net="网络")
    selected=trace["boundaries"][a["boundary"]]
    name=selected["connection"]["key"]
    d.original=raw["text"]
    d.original_title=name+" · "+fields[a["field"]]+(f' · 第 {a["line"]} 行' if a["line"] else "")
    d.original_note=d.source_name(raw["doc"])+" · "+raw["sha"][:12]+" · 入网和实物导通分开核查"
    b.args=dict(b.args,passage_cells=_cells(raw))
    info={k:d.view["segmentReview"][k] for k in ("stamp","member","board","parent")}
    info.update(mode="quote",passageProof=True,doc=raw["doc"],sha=raw["sha"],file=d.source_name(raw["doc"]),
                line=a["line"],locator=raw.get("locator",{}),label=scopes.badge(trace["scope"]),
                key=name,size=a["size"])
    return passage_review._page(b,info,a["offset"])
