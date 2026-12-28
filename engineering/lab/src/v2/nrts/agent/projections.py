"""Bind searches, projections and citations to one native design member and one exact model revision."""
import re
from types import SimpleNamespace
from typing import Literal

from .. import model_board,native_quote,network_undo
from ..dialog.board import Board
from ..kernel import digest,packed,require
from .contract import Key,Offset,Word,result,safe_word,tool

Layer=Literal["auto","pins","modeled_pads"]
RATING=re.compile(r"[+~\-±]?\d{1,12}(?:\.\d{1,10})?\s*(?:[pnumkKMGµμΩFHVWRAohmΩ%]{0,9})(?:\s?±\s?\d{1,4}%)?")


def model_scope(b):
    counts=b.modeled_counts if b.modeled and not b.awaiting else {}
    return dict(modeled=b.modeled,requiresRefresh=b.awaiting,partial=bool(b.net_scope),
                pinNetworks=len(b.pin_nets),
                modeledComponents=len(b.model_ids) if b.modeled and not b.awaiting else None,
                modeledNetworksWithPads=counts.get("modeledNetworksWithPads"),
                modeledMemberships=counts.get("modeledMemberships"),
                modeledStandaloneMemberships=counts.get("modeledStandaloneMemberships"),
                outOfScope=dict(b.net_scope["outside"]) if b.net_scope else None)


def totals(net):
    free=len(net.get("standalone",()))
    return dict(contacts=len(net["ends"])+free,componentContacts=len(net["ends"]),standaloneContacts=free,
                components=len({e["part"] for e in net["ends"]}))


def fingerprint(view):
    r=dict(view["designReview"])
    r.pop("file",None)
    return digest(packed([r,view["links"]]).encode())


def draw(b,mode,args):
    if mode=="home":
        b.home(**args)
    elif mode=="component":
        b.component(**args)
    elif mode=="neighbors":
        from ..dialog import neighbourhood
        neighbourhood.draw(b,**args)
    elif mode=="net":
        b.net(**args)
    else:
        b.pair(**args)
    return b.d.view


def selected_layer(b,layer,include):
    if layer=="auto":
        layer="modeled_pads" if b.modeled and not b.awaiting and not b.pin_nets and b.pad_nets else "pins"
    if layer=="modeled_pads":
        require(b.modeled and not b.awaiting,"model_board.binding","no current model")
    b.projection(layer=="modeled_pads")
    b.include=include


def meta(p,layout,b,uid):
    part=b.parts[uid]
    label=part["label"]
    scheduled=part.get("scheduleModel")
    model=label.get("model")
    raw=label.get("value","")
    catalogue={k:p.design_word(b.design,label[k]) for k in ("libraryTitle","libraryPart","libraryValue") if k in label}
    extra=dict(catalogue=catalogue,catalogueLinkLine=label["libraryLinkLine"],fittedPartVerified=False) if catalogue else {}
    return dict(component=p.refs.bind("component",layout,uid),designator=safe_word(part["ref"],p.shared,designator=True),
                line=part["line"],connectedNetworks=len(b.on[uid]),connector=bool(label.get("connector")),
                foldedByCatalog=label.get("foldBasis")=="same_file_catalog",foldReferenceLine=label.get("foldLine"),
                model=p.design_word(b.design,model),modelListed=bool(model),rated=raw if raw and RATING.fullmatch(raw) else None,
                scheduleModel=safe_word(scheduled,p.shared),scheduleModelListed=bool(scheduled),
                disagreement=bool(model and scheduled and model!=scheduled),modelMember=uid in b.model_ids,**extra)


def contact(p,layout,layer,b,r):
    key=r["part"]
    pad=p.refs.bind("contact",layout,layer,key,r["id"],r["net"])
    return dict(contact=pad,component=p.refs.bind("component",layout,key),network=p.refs.bind("net",layout,r["net"]),
                number=safe_word(r["number"],p.shared,designator=True),line=r["line"],networkLine=r["netLine"],
                networkName=p.design_word(b.design,r["name"]),
                totalOnNetwork=r["total"]+len(b.nets[r["net"]].get("standalone",())),
                standaloneOnNetwork=len(b.nets[r["net"]].get("standalone",())),
                verifiedPin=bool(r["pin"]) and layer=="pins")


class Projections:
    def setup_board(self,d):
        self.narrow=d.viewport_small
        self.compact=d.small
        self.cached_boards={}
        self.active_layout=None
        self.board_page=None
        if d.view.get("markPlot") and self.reading and self.reading.kind=="mark_plot":
            plot=d.view["markPlot"]
            ref=self.design_ref(plot["doc"],plot["sha"],plot["member"])
            self.active_layout=ref
            self.frame.update(layout=ref,designView="mark_plot",projection="source_positions",
                              visibleComponents=[self.refs.bind("component",ref,r["id"]) for r in plot["parts"]])
        if d.pcb:
            b=d.pcb
            layout=self.design_ref(**b.design)
            self.active_layout=layout
            self.frame.update(layout=layout,includeConnectors=b.include,projection="modeled_pads" if b.pad_mode else "pins",
                              partialProjection=bool(b.net_scope),modeled=b.modeled,requiresRefresh=b.awaiting)
            split=d.view.get("segmentReview")
            if (split and self.reading and self.reading.operation in ("internal_routes","design_path")
                    and not split.get("quote") and not split.get("passageProof")
                    and all(split.get(k)==b.design[k] for k in ("doc","sha","member"))):
                # Keep exactly the visible, verified groups in display order.
                # The next turn can reopen a group, never join across a device.
                rows=split.get("segments") or ()
                networks=[r["network"] for r in rows]
                if not rows:
                    networks=[c["point"]["network"] for c in split.get("contacts",())
                              if c["point"].get("verified") and c["point"].get("network")]
                if networks and all(n["state"]=="group" for n in networks):
                    self.frame.update(designView="segments" if rows else "contacts",
                        visibleNetworks=[self.refs.bind("net",layout,n["id"]) for n in networks])
            current=d.view.get("designReview")
            if current:
                if self.reading and self.reading.operation in ("focus_design","show_layout"):
                    self.board_page=dict(offset=current["offset"],stride=b.width,
                                         next=current["offset"]+current["shown"] if current["next"] else None)
                    self.frame.update(nextOffset=self.board_page["next"],canPageBack=current["previous"])
                self.frame.update(designView=current["mode"],offset=current["offset"],
                                  visibleComponents=[self.refs.bind("component",layout,e["id"]) for e in current["parts"]],
                                  selectedComponent=self.refs.bind("component",layout,b.part)
                                      if current["mode"] in ("component","neighbors") and b.part else None,
                                  selectedNetwork=self.refs.bind("net",layout,b.net_id)
                                      if current["mode"]=="net" and b.net_id else None)
                if current["mode"]=="neighbors":
                    self.frame.update(visibleNetworks=[self.refs.bind("net",layout,e["net"])
                                                       for e in current["contacts"][::2]],
                                      visibleContactPairs=[[self.refs.bind("contact",layout,self.frame["projection"],
                                                             e["part"],e["id"],e["net"]) for e in current["contacts"][j:j+2]]
                                                             for j in range(0,len(current["contacts"]),2)],
                                      nextNetworkOffset=current["offset"]+current["shown"] if current["next"] else None)

    def chosen_layout(self,layout):
        value=layout or self.active_layout
        require(value,"agent.layout","select one layout")
        return value

    def board_data(self,layout,projection,include):
        design=self.design(layout)
        if layout not in self.cached_boards:
            d=SimpleNamespace(lib=self.lib,key=self.key,state=self.state,w=self.w,rev=self.rev,source_name=lambda x:"",
                              viewport_small=self.narrow,small=self.compact,simple=self.simple,limit=self.view_limit,
                              say=lambda *_:None)
            b=Board(d,design)
            for link in b.bound.values():
                self.touch(link["doc"],link["sha"])
            # Keep at most two checked layouts per turn. Never reuse another turn's object.
            if len(self.cached_boards)>=2:
                self.cached_boards.pop(next(iter(self.cached_boards)))
            self.cached_boards[layout]=b
        b=self.cached_boards[layout]
        selected_layer(b,projection,include)
        return b

    @tool
    def modeled_layouts(self,offset:Offset=0):
        """核对已有原生模型的版图、焊盘与网络归属量。partial 表示只建立了选定网络。未复核的旧数据不计入已建数。
        modeledMemberships 包括已入网的独立焊盘 modeledStandaloneMemberships，不计跨板或系统连线。"""
        from .project import page
        rows=model_board.catalog(self.state)
        info=page(rows,offset,4)
        results=[]
        for r in info["rows"]:
            layout=self.design_ref(r["doc"],r["sha"],r["member"])
            b=self.board_data(layout,"pins",True)
            results.append(dict(layout=layout,source=self.source_ref(r["doc"],r["sha"]),snapshot=r["sha"][:12],
                                title=self.design_word(b.design,b.data["name"]),
                                boardName=self.design_word(b.design,b.data.get("parent")),**model_scope(b)))
        return result(dict(info,rows=results,systemWiring="unknown",physicalApplicability="unknown"))

    @tool
    def search_design(self,term:Word,layout:Key|None=None,projection:Layer="auto",
                      field:Literal["all","designator","model","value","network"]="all",offset:Offset=0):
        """在一张版图内按位号、型号、器件值、网络名做不分大小写的完整字面搜索。包含折叠器件，返回所有同名结果。
        auto 优先引脚网，缺失时可选当前已建焊盘网。pins 只查核验引脚，modeled_pads 只查已建焊盘。"""
        from .project import page
        layout=self.chosen_layout(layout)
        b=self.board_data(layout,projection,True)
        projection="modeled_pads" if b.pad_mode else "pins"
        key=term.casefold()
        rows=[]
        for uid in sorted(set(b.refs.get(key,[])+b.terms.get(key,[]))):
            r=b.parts[uid]
            label=r["label"]
            names={"designator":(r["ref"],),"value":(label.get("value"),label.get("libraryValue")),
                   "model":(label.get("model"),r.get("scheduleModel"),label.get("libraryPart"),label.get("libraryTitle"))}
            matches=[k for k,values in names.items() if any(x and x.casefold()==key for x in values)]
            if matches and (field=="all" or field in matches):
                rows.append(dict(meta(self,layout,b,uid),matched=matches))
        if field in ("all","network"):
            for uid in b.networks.get(key,[]):
                n=b.nets[uid]
                rows.append(dict(network=self.refs.bind("net",layout,uid),matched=["network"],line=n["line"],**totals(n)))
        return result(dict(page(rows,offset,6),layout=layout,projection=projection,**model_scope(b)))

    @tool
    def focus_design(self,layout:Key|None=None,projection:Layer="auto",component:Key|None=None,
                     other:Key|None=None,network:Word|None=None,contact_ref:Key|None=None,
                     include_connectors:bool=False,offset:Offset=0,neighbors:bool=False):
        """展开指定的版图、一个器件、两个器件的共同网络、单个网络或从确切 contact_ref 追踪单网。返回与图面相同的一组。
        network 接受本图网络句柄或唯一完整网名，同名或疑似句柄的网名可通过 search_design 消歧。
        networkContacts 含器件接点及独立焊盘。total 仅用于可见器件接点分页。
        neighbors=true 看多网对端器件，给 component 或自动选可见同网最多的器件。每网示例两端。
        不给选择就看版图总览。auto 优先引脚、缺失时用已建焊盘。pins 是原件引脚，modeled_pads 是已建焊盘入网。
        按 next 续查。仅限本板设计，不等同于运行时数据流、实物或跨板配接。"""
        layout=self.chosen_layout(layout)
        if projection=="auto" and contact_ref:
            projection=self.refs.get(contact_ref,"contact")[1]
        b=self.board_data(layout,projection,include_connectors)
        projection="modeled_pads" if b.pad_mode else "pins"
        require(sum(bool(k) for k in (component,network,contact_ref))<=1 and (not other or component),
                "agent.arguments","choose one focus")
        require(not neighbors or not (other or network or contact_ref),"agent.arguments","choose one neighborhood")
        mode="neighbors" if neighbors else "home"
        args=dict(offset=offset)
        if component:
            uid=self.occurrence(layout,component)
            require(uid in b.parts,"view.scope","not in chosen projection")
            require(b.visible(uid),"agent.connector_hidden","include connectors")
            if other:
                peer=self.occurrence(layout,other)
                require(peer!=uid and peer in b.parts,"view.scope","two different selected occurrences")
                require(b.visible(peer),"agent.connector_hidden","include connectors")
                mode="pair"
                args.update(a=uid,b=peer)
            else:
                mode="neighbors" if neighbors else "component"
                args.update(uid=uid)
        elif network or contact_ref:
            mode="net"
            if contact_ref:
                ref,layer,uid,pad,key=self.refs.get(contact_ref,"contact")
                require((ref,layer)==(layout,projection) and key in b.nets and any(
                        u["part"]==uid and u["pad"]==pad for u in b.nets[key]["ends"]),
                        "agent.layout","different projection or pad")
                args.update(uid=key,origin=pad)
            else:
                if re.fullmatch(r"[0-9a-fA-F]{24}",network):
                    uid=self.net(layout,network)
                else:
                    matches=b.networks.get(network.casefold(),())
                    require(len(matches)==1,"view.network_name","need one unambiguous network")
                    uid=matches[0]
                require(uid in b.nets,"view.scope","not in chosen projection")
                args.update(uid=uid)
        view=draw(b,mode,args)
        x=view["designReview"]
        require(not offset or offset<x["available"],"agent.offset","outside view")
        parts=[meta(self,layout,b,q["id"]) for q in x["parts"]]
        contacts=[contact(self,layout,projection,b,q) for q in x["contacts"]]
        shared=[dict(network=self.refs.bind("net",layout,q["id"]),name=self.design_word(b.design,q["name"]),
                     total=q["total"]+len(b.nets[q["id"]].get("standalone",())),
                     standaloneContacts=len(b.nets[q["id"]].get("standalone",())),
                     line=q["line"],leftPads=q["leftCount"],rightPads=q["rightCount"])
                for q in x["shared"]]
        info=dict(layout=layout,projection=projection,mode=mode,snapshot=b.design["sha"][:12],
                  totalComponents=len(b.parts),totalNetworksInProjection=len(b.nets),
                  components=parts,contacts=contacts,shared=shared,folded=x["folded"],offset=offset,
                  total=x["available"],shown=x["shown"],next=offset+x["shown"] if x["next"] else None,
                  includeConnectors=include_connectors,direction="unknown",systemPortMapping="unknown",
                  physicalContinuity="unknown",**model_scope(b))
        if mode=="net":
            n=b.nets[args["uid"]]
            counts=totals(n)
            info.update(network=self.refs.bind("net",layout,n["id"]),networkContacts=counts["contacts"],
                        networkComponents=counts["components"],componentContacts=counts["componentContacts"],
                        standaloneContacts=counts["standaloneContacts"],totalUnit="visible_component_contacts",
                        standaloneLines=[row["line"] for row in n.get("standalone",())[:12]])
        if neighbors:
            info.update(center=parts[0]["component"],automaticCenter=x["auto"],lanes=x["lanes"],
                        visibleDistinctPeers=x["peers"],totalUnit="visible_networks",
                        foldedUnit="networks_with_only_hidden_peers",oneExamplePairPerNetwork=True)
        return result(info,"board_projection",design=b.design,layer=projection,mode=mode,args=args,
                      include=include_connectors,signature=fingerprint(view))

    @tool
    def design_evidence(self,layout:Key|None=None,component:Key|None=None,contact_ref:Key|None=None,
                        field:Literal["record","designator","model","device"]="record"):
        """从 focus_design 的 contact_ref 回查这个焊盘的原始行，或从 component 复核器件、位号、型号或器件库引用。
        只支持可回读的原生结构，原行在本机展示。不能用封装定义替代焊盘分配或实物。"""
        require(bool(component)!=bool(contact_ref),"agent.arguments","exactly one selection")
        layout=self.chosen_layout(layout)
        if contact_ref:
            ref,layer,part,pad,net=self.refs.get(contact_ref,"contact")
            require(layout==ref and field=="record","agent.layout","one contact")
            b=self.board_data(layout,layer,True)
            rows=[q for key,q in b.pins.get(part,[]) if key==net and q["pad"]==pad]
            require(len(rows)==1,"view.entity","unique contact required")
            loc=rows[0]
        else:
            b=self.board_data(layout,"pins",True)
            part=self.occurrence(layout,component)
            require(part in b.parts,"view.scope","component not in layout")
            loc=b.parts[part]
            require(field not in ("model","device") or loc["label"].get("model"),
                    "placement.target","no linked library declaration")
        doc,sha=b.design["doc"],b.design["sha"]
        require(self.documents[doc]["ext"]==".epro2","placement.format","current archive format required")
        raw=native_quote.original(self.lib,self.key,self.w,self.rev,doc,sha,loc["index"],field)
        require(field!="record" or raw["line"]==loc["line"],"source.locator","different origin")
        return result(dict(source=self.source_ref(doc,sha),layout=layout,component=component,
                           contact=contact_ref,line=raw["line"],snapshot=sha[:12],reopened=True,
                           field=field,physicalApplicability="unknown"),
                      "design_quote",design=b.design,index=loc["index"],field=field,expected=digest(packed(raw).encode()))

    @tool
    def prepare_network_undo(self,layout:Key|None=None):
        """申请撤销当前版图最近一次已批准的局部网络建模。只预览新修订，保留原资料和历史。"""
        layout=self.chosen_layout(layout)
        job=dict(kind="network_undo",**self.design(layout))
        require(self.draft,"author.disabled","read only")
        r=network_undo.run(self.lib,self.key,self.w,dict(job,base=self.rev),True)
        require(not r["saved"] and r["eligible"],"network.undo","no verified undo")
        return self.proposal(job,removed=len(r["removed"]),remaining=r["remaining"],
                             backTo=r["target"],emptyUnit=r["emptyUnit"])


def present(d,kind,a):
    from ..dialog import analysis
    design=a["design"]
    if kind=="design_quote":
        raw=native_quote.original(d.lib,d.key,d.w,d.rev,design["doc"],design["sha"],a["index"],a["field"])
        require(digest(packed(raw).encode())==a["expected"],"source.locator","native row changed")
        d.original=raw["text"]
        title={"model":"器件库型号","record":"设计记录","device":"器件库关联","designator":"位号"}[a["field"]]
        d.original_title=f"{title} · 第 {raw['line']} 行"
        d.original_note=f"{d.source_name(design['doc'])} · {design['sha'][:12]}"
        d.task="C3"
        return analysis.raw_page(d,0)
    board=Board(d,design)
    selected_layer(board,a["layer"],a["include"])
    view=draw(board,a["mode"],a["args"])
    require(fingerprint(view)==a["signature"],"agent.display","projection changed")
    d.pcb=board
