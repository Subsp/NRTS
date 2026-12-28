"""Separate design snapshots, occurrences, terminal proofs and physical unknowns."""
from typing import Annotated, Literal

from pydantic import Field
from .. import board_view, layout_finder, layout_inventory, net_intake, net_segments, placement, refresh, terminal_trace
from ..kernel import require
from .contract import Key, Offset, Word, result, safe_word, tool


def pick(obj,*names):
    return {k:obj[k] for k in names}


class Designs:
    @property
    def reader(self):
        if not hasattr(self,"_reader"):
            self._reader=placement.Reader(self.lib,self.key)
        return self._reader

    def source_ref(self,doc,sha):
        return self.refs.bind("source",doc,sha)

    def design_ref(self,doc,sha,member):
        return self.refs.bind("layout",doc,sha,member)

    def design(self,ref):
        doc,sha,member=self.refs.get(ref,"layout")
        self.touch(doc,sha)
        return dict(doc=doc,sha=sha,member=member)

    def occurrence(self,layout,ref):
        owner,uid=self.refs.get(ref,"component")
        require(owner==layout,"agent.layout","different layout")
        return uid

    def net(self,layout,ref):
        owner,uid=self.refs.get(ref,"net")
        require(owner==layout,"agent.layout","different layout")
        return uid

    def source_scope(self,source):
        if not source:
            return {}
        doc,sha=self.refs.get(source,"source")
        self.touch(doc,sha)
        return dict(source=doc,sha=sha)

    def member_row(self,row):
        doc,sha,member=row["doc"],row["sha"],row["member"]
        ref=self.design_ref(doc,sha,member)
        return dict(layout=ref,source=self.source_ref(doc,sha),snapshot=sha[:12],
                    title=self.design_word(row,row["name"],designator=True),line=row["line"],
                    boardName=self.design_word(row,row.get("parentName")),
                    parent=self.refs.bind("board",doc,sha,row["parent"]) if row["parent"] else None)

    @tool
    def project_index(self,owner:Key|None=None,name:Word|None=None,view:Literal["children","ports"]="children",
                      offset:Offset=0,port:Word|None=None):
        """沿已导入的正式工程层次，从整机查部件与直接引用文件，或只查某一对象的正式端口和跨图设计实例。
        默认根层。owner 或完整对象名 name 二选一。view=ports 可给精确端口名 port。仅互证成功才返回可下钻的 layout 和 component。
        文件仅按直接文献记录核对快照，不按文件名猜测。非电气接线图，不能确认物理映射、方向或接线。
        """
        from .project_index import inspect
        return inspect(self,owner,name,view,offset,port)

    @tool
    def layouts(self,source:Key|None=None,include_connectors:bool=False,
                mode:Literal["all","linked","other","unassigned","eligible","blocked"]="all",
                offset:Offset=0,layout_title:Word|None=None,same_titles_only:bool=False):
        """比较可核对的原生版图。全范围默认可见、有连接器才可见、无多器件网三类互斥。
        可给完整图名 layout_title 精确匹配或用 same_titles_only 找同名组，范围为指定资料或全目录。结果按文件和内部版图分别列出。
        每张版图 verified 是已核引脚投影网络，visible 为默认可见，folded 为收起连接器后隐藏。
        catalogFolds 是凭本文件中厂商、供货及封装编号等完全一致的唯一已分类记录折叠显示的数量，可展开。不证明身份相同。
        新建整图预检不等于编译，焊盘入网另查 networks。没有拓扑也不能删除原件。"""
        info=layout_inventory.scan(self.reader,self.w,self.rev,**self.source_scope(source),
                                   include=include_connectors,mode=mode,offset=offset,cancelled=self.stop,
                                   layout_title=layout_title,same_titles_only=same_titles_only,limit=min(self.view_limit,6))
        for doc,sha in info["documents"].items():
            self.touch(doc,sha)
        data=pick(info,"layouts","repeatedTitleGroups","repeatedTitleMembers","wholeEligible","wholeBlocked","missingParents","withoutVerifiedNets",
                  "withIncompleteNets","includeConnectors","filter","offset","total","next")
        data.update(defaultVisibleLayouts=info["withVisibleNets"],additionalWithConnectors=info["connectorOnly"],
                    visibleLayoutsBeforeFilter=info["withNetsInView"],designFiles=len(info["documents"]))
        rows=data["rows"]=[]
        for row in info["rows"]:
            rows.append(dict(self.member_row(row),**pick(row,"verified","visible","folded","components",
                             "connectors","incomplete","catalogFolds","titleCount","standalonePads","orphanPads",
                             "pads","unconnected"),wholeBlockers=row["whole"]["blockers"],
                             pinReview=self.documents[row["doc"]]["ext"]==".epro2"))
        report=pick(data,"layouts","designFiles","defaultVisibleLayouts","additionalWithConnectors",
                    "withoutVerifiedNets","repeatedTitleGroups","repeatedTitleMembers","offset","total","next","filter")
        report.update(include=include_connectors,exact=layout_title,collisions=same_titles_only,
                      stride=min(self.view_limit,6),rows=info["rows"])
        return result(data,"layouts",report=report)

    @tool
    def find_components(self,designators:Annotated[list[Word],Field(min_length=1,max_length=2)],
                        source:Key|None=None,layout_title:Word|None=None,offset:Offset=0):
        """检索同时含一个或两个精确位号的版图。可限定资料和完整图名。仅返回该版图内唯一实例句柄。
        相同位号或原生记录号跨文件、跨版图绝不合并；多个结果请逐个查证。
        internalRouteFormat 为 false 时，旧版格式不支持 design_path 或 internal_routes。"""
        info=layout_finder.find(self.reader,self.w,self.rev,designators,**self.source_scope(source),
                                member_name=layout_title,offset=offset,cancelled=self.stop)
        for doc,sha in info["documents"].items():
            self.touch(doc,sha)
        rows=[]
        for row in info["rows"]:
            m=self.member_row(row)
            hits=[]
            for h in row["occurrences"]:
                item=h["unique"]
                hits.append(dict(query=h["query"],count=h["count"],line=item["line"] if item else None,
                                 component=self.refs.bind("component",m["layout"],item["id"]) if item else None))
            rows.append(dict(m,hits=hits,internalRouteFormat=self.documents[row["doc"]]["ext"]==".epro2"))
        return result(dict(pick(info,"layouts","offset","total","next"),rows=rows,identity="unresolved"))

    @tool
    def show_layout(self,layout:Key,component:Key|None=None,include_connectors:bool=False):
        """在图面打开指定的原生设计快照或其中的器件，不切到正式结构。默认收起连接器；
        显示指定连接器时请主动展开。返回全版图统计和选中器件直接加入的已核网络数。"""
        design=self.design(layout)
        refresh.read(self.lib,self.key,self.state,design["doc"])
        view=board_view.view(self.w,self.rev,**design)
        data=layout_inventory.summary(view)
        uid=None
        if component:
            uid=self.occurrence(layout,component)
            part=next((p for p in view["components"] if p["id"]==uid),None)
            require(part,"placement.target","unknown component")
            require(include_connectors or not part["label"].get("connector"),
                    "agent.connector_hidden","expand connectors")
            data.update(selected=component,incidentVerified=sum(any(e["part"]==uid for e in net["ends"])
                                                                for net in view["nets"]))
        data.update(layout=layout,projection="native_design",includeConnectors=include_connectors,
                    visibleInSetting=data["verified" if include_connectors else "visible"],
                    systemWiring="unknown",direction="unknown")
        if not data["verified"]:
            data["hint"]="无已核验的引脚网。可查 pad_memberships，已建板可用 focus_design 查询焊盘网。"
        return result(data,"layout",design=design,component=uid,include=include_connectors)

    @tool
    def compare_pad_groups(self,left:Key,right:Key,designator:Word|None=None,offset:Offset=0):
        """核对两份版图中双焊盘器件的两端分网方式。默认逐个显示一侧同网、另一侧分网的位号。
        指定位号时也能查看两侧分组相同的情形。只按唯一位号和两个相同端号比较，各自两个焊盘均须有已核网络。
        不推断器件内部通路、物理短接、实装、身份相同或版本先后。可用 navigate 查看下一项。"""
        from .pad_contrast import inspect
        return inspect(self,left,right,designator,offset)

    @tool
    def compare_layouts(self,left:Key,right:Key,designator:Word,offset:Offset=0,
                        view:Literal["all","changes","one_side","ambiguous","shared"]="all",terminal:Word|None=None):
        """只读对比两张已指定版图的同位号器件，在每张版图内要求精确唯一。按端号逐项对照已核多器件网，包含连接器。
        changes 为网络名或其余端标注集合不同。one_side 仅一侧进入已核投影，不表示断路或删除。shared 仅为标注相同。
        可按 terminal 精确查端号。不能据此断言身份相同、实际改线或版本顺序。选定一侧的 layout 和 network 后可用 plot_layout。
        """
        from .layout_contrast import inspect
        return inspect(self,left,right,designator,offset,view,terminal)

    @tool
    def plot_layout(self,layout:Key|None=None,network:Key|None=None,component:Key|None=None,
                    case:Key|None=None,record:Offset=0):
        """按原件坐标投影同一版图的线段、过孔和器件定位。仅现代设计文件。可给 layout、network、优先显示的 component，
        或单独给 review_gaps 的焊盘 example 及 record 序号。按 netName 精确筛选。几何标记不证明入网、导通或实装。
        返回各类图元数量和示例行。网络下可核对所列器件的正面正交封装焊盘标称中心与同层线端精确重合数，缺失不判断路。绝不以同名、近名、重叠或相邻作为接线依据。"""
        from .. import mark_evidence
        from ..kernel import digest,packed
        if case:
            require(not (layout or network or component),"agent.arguments","choose a label or layout")
            data=mark_evidence.by_case(self,case,record)
            layout=self.design_ref(data["doc"],data["sha"],data["member"])
        else:
            require(not record,"agent.arguments","record requires a case")
            layout=self.chosen_layout(layout)
            data=mark_evidence.by_layout(self,layout,network,component)
        origin=network or case
        plot=data["plot"]
        info=dict(layout=layout,snapshot=data["sha"][:12],source=self.source_ref(data["doc"],data["sha"]),
                  network=network,case=case,focus="unresolved_label" if case else "network" if origin else "layout",
                  line=data["line"],label=safe_word(data["name"],self.shared),reason=data["reason"],
                  sameMember=True,drawnRecords=len(plot["focus"]),backgroundRecords=len(plot["context"]),
                  examples=[dict(kind=r["kind"],line=r["line"]) for r in data["examples"]],
                  types=data["types"],matchedRecords=data["matches"],notDrawnByType=plot["notPlotted"],
                  unkeyedInMember=data["unkeyed"],tiesInMember=data["ambiguous"],omitted=plot["omitted"],
                  distinctCaseVariants=data["variants"],groupPads=data.get("pads"),
                  selected=[dict(component=self.refs.bind("component",layout,x["id"]),positionKnown=bool(x["xy"]),
                                 designator=safe_word(x["ref"],self.shared,designator=True),line=x["line"]) for x in data["parts"]],
                  readOnly=True,originalReopened=True,establishesNet=False,continuity="unknown",
                  physicalApplicability="unknown",resolved=False)
        if landing:=data.get("landings"):
            info["nominalPads"]=dict(checked=landing["checked"],exact=landing["exact"],pending=landing["pending"],
                scope="listed_components_only",connectionProof=False,
                examples=[dict(component=self.refs.bind("component",layout,l["id"]),padLine=l["line"],
                               footprintLine=l["footprintLine"],traceLine=l["traceLine"]) for l in landing["shown"]])
        return result(info,"mark_plot",data=data,expected=digest(packed(data).encode()))

    @tool
    def networks(self,layout:Key,components:Annotated[list[Key],Field(max_length=2)]|None=None,
                 mode:Literal["all","complete","other","incomplete","single","empty"]="all",offset:Offset=0):
        """重开原件，按整版、单器件或两个器件的交集核对完整焊盘网络。
        counts.complete = visibleComplete 默认可见 + foldedComplete 默认隐藏。整网始终含连接器。
        不完整网返回阻塞代码和行号。batch 是全部完整网的去重规模，不代表可写或电流可通过。"""
        design=self.design(layout)
        ids=[self.occurrence(layout,h) for h in components or ()]
        review=net_intake.review(self.reader,self.w,self.rev,**design,components=ids,cancelled=self.stop)
        info=review.page(mode,offset)
        data=pick(info,"counts","scoped","layoutNets","missingAssignments","unresolvedKeys","blockers",
                  "visibleComplete","foldedComplete","batch","mode","total","next","offset","direction",
                  "physicalContinuity","systemPortMapping","originalReopened")
        data["parentPresent"]=bool(info["parent"])
        data["rows"]=[dict(pick(v,"state","line","pads","components","connectors","folded","reason","gapLine"),
                           network=self.refs.bind("net",layout,v["net"]),
                           label=self.design_word(design,v["name"])) for v in info["rows"]]
        if info["counts"]["complete"]:
            data["completeSet"]=self.refs.bind("network_set",layout,tuple(ids))
        return result(data,"networks",design=design,review=review,mode=mode,offset=offset)

    @tool
    def terminal(self,layout:Key,component:Key,number:Word|None=None,offset:Offset=0):
        """回查原理图引脚、封装焊盘和版图网络。保留完整编号、各字段原件行号和缺口。
        仅当原生实例归属吻合后才返回路径。不推断系统端口、导通方向或实装。"""
        design=self.design(layout)
        uid=self.occurrence(layout,component)
        data=terminal_trace.inspect(self.reader,self.w,self.rev,**design,component=uid,number=number,offset=offset)
        reply=pick(data,"total","next","offset","originalReopened","portMapping","direction","physicalApplicability","summary")
        reply["snapshot"]=design["sha"][:12]
        reply["rows"]=[]
        for row in data["rows"]:
            path=self.refs.bind("terminal",layout,uid,row["sheetPin"],row.get("pad"))
            reply["rows"].append(dict(number=safe_word(row["number"],self.shared,designator=True),
                status=row["status"],reason=row.get("reason"),proof=path,
                lines={k:v["line"] for k,v in row["proofs"].items()},
                network=self.refs.bind("net",layout,row["net"]) if row.get("net") else None))
        return result(reply,"terminal",design=design,uid=uid,number=number,offset=offset,data=data)

    @tool
    def prove_terminal(self,proof:Key,field:Literal["pin","number","footprint","pad","net"]):
        """在上一条引脚路径内按字段重开并逐项比对原件，结果含真实行号。原文仅能在本机图面查看。"""
        layout,uid,pin,pad=self.refs.get(proof,"terminal")
        design=self.design(layout)
        req=dict(**design,component=uid,sheet_pin=pin,pad=pad,field=field)
        raw=terminal_trace.quote(self.reader,self.w,self.rev,**req)
        return result(dict(pick(raw,"kind","scope","line","field"),snapshot=raw["sha"][:12],
                           hostRechecked=True,rawTextSent=False),"terminal_proof",request=req)

    @tool
    def design_path(self,layout:Key,start:Key,end:Key|None=None,start_number:Word|None=None,
                    end_number:Word|None=None,offset:Offset=0):
        """查指定器件的单端焊盘或两个器件间的同网与分段路径。可以限定精确端号。
        separate_segments 缺器件内部通路依据，禁止合并不同网络。方向、实物导通均未知。"""
        design=self.design(layout)
        args=dict(left=self.occurrence(layout,start),right=self.occurrence(layout,end) if end else None,
                  left_number=start_number,right_number=end_number,offset=offset)
        info=net_segments.inspect(self.reader,self.w,self.rev,**design,**args,limit=1 if end else 3)
        data=pick(info,"total","offset","next","kind","direction","physicalContinuity","portMapping","originalReopened")
        data["rows"]=[]
        for row in info["rows"]:
            if end:
                gaps=[dict(ref=safe_word(g["ref"],self.shared,designator=True),internalConnection="unknown",
                           component=self.refs.bind("component",layout,g["component"]))
                      for g in row["gaps"]]
                sections=[dict(network=self.refs.bind("net",layout,s["network"]["id"]),
                               line=s["network"]["line"],state=s["network"]["state"],
                               otherComponents=s["otherComponents"]) for s in row["segments"]]
                data["rows"].append(dict(kind=row["kind"],gaps=gaps,segments=sections))
            else:
                data["rows"].append(dict(number=safe_word(row["number"],self.shared,designator=True),
                    verified=row["verified"],line=row["line"],numberCount=row["numberCount"],
                    network=self.refs.bind("net",layout,row["net"]) if row["net"] else None))
        return result(data,"design_path",design=design,args=args)
