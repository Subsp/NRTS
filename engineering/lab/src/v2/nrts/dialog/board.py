"""Progressive read-only board navigation, always inside one pinned design member."""
from collections import defaultdict
import re
from .. import board_view,board_evidence,refresh
from ..kernel import require
from . import analysis,board_review as review
from .scenes import cards,edge,node,scene,natural


def hit(label,text):
    return bool(label and re.search(r"(?<![a-zA-Z0-9_])"+re.escape(label)+r"(?![a-zA-Z0-9_])",text,re.I))


def model(p):
    from .materials import model as resolve
    return resolve(p)


def description(p):
    x=p["label"]
    category=re.split(r"[(（]",x.get("category") or "")[0]
    if "DC-DC" in category:
        category="直流变换模块"
    # Library tags can be imprecise even when the package code is exact.
    # Keep the rating visible on compact cards; never infer a function from it.
    tag="库分类 "+category if category and category!="*" else ""
    library=x.get("libraryPart") or x.get("libraryTitle")
    return " · ".join(e for e in (x.get("value"),tag,"库 "+library if library else "",x.get("libraryValue"))
                      if e and e!="*")


class Board:
    def __init__(self,d,design):
        self.d=d
        self.from_port=self.from_board_pair=self.from_search=self.parent_desk=self.from_placement=None
        self.history=[]
        self.include=False
        self.net_id=self.part=self.mode=None
        self.selected=[]
        self.pending=None
        self.width=self.available=self.offset=0
        self.args={}
        self.load(design)

    def load(self,design):
        d=self.d
        _,data=refresh.read(d.lib,d.key,d.state,design["doc"])
        legacy=d.state["bindings"][design["doc"]]["ext"]==".epro"
        self.data=board_view.view(d.w,d.rev,**design,legacy_data=data if legacy else None)
        self.design=design
        self.pin_nets=self.data["nets"]
        self.parts=self.source_parts={p["id"]:p for p in self.data["components"]}
        self.net_scope=self.model_parts=None
        from .materials import overlay
        d.material=d.table_request=None
        overlay(self)
        self.projection(self.modeled and not self.awaiting and not self.net_scope)

    def projection(self,pads,*,keep_history=False):
        self.pad_mode=bool(pads and self.modeled and not self.awaiting)
        self.parts=self.model_parts if self.pad_mode and self.net_scope else self.source_parts
        self.data["nets"]=self.pad_nets if self.pad_mode else self.pin_nets
        self.nets={n["id"]:n for n in self.data["nets"]}
        self.pins=defaultdict(list)
        self.on=defaultdict(set)
        for uid,net in self.nets.items():
            for end in net["ends"]:
                self.pins[end["part"]].append((uid,end))
                self.on[end["part"]].add(uid)
        self.pending=None
        self.part=self.net_id=None
        self.selected=[]
        if not keep_history:
            self.history=[]
        review.clear(self.d)
        review.index(self)

    def check(self):
        if self.from_port:
            from .port_path import verify
            verify(self)
        if self.from_board_pair:
            from .board_pairs import verify
            verify(self.d,self.from_board_pair[0])
        doc=self.design["doc"]
        sha,_=refresh.read(self.d.lib,self.d.key,self.d.state,doc)
        require(sha==self.design["sha"],"source.stale",doc)
        for sheet in {p["doc"] for p in self.bound.values()}:
            refresh.read(self.d.lib,self.d.key,self.d.state,sheet)

    def proof(self,index,role="record"):
        return dict(doc=self.design["doc"],sha=self.design["sha"],index=index,nativeRole=role)

    def visible(self,uid):
        return self.include or not self.parts[uid]["label"].get("connector")

    def chip(self,uid,*,focus=False,tag=None):
        p=self.parts[uid]
        detail=model(p) or "型号待查"
        category=description(p)
        return node(uid,p["ref"]+(" · "+category if category else ""),detail,"chip",focus=focus,
                    tag=tag or f"{len(self.on[uid])} 个网")

    def ranking(self):
        if (self.pad_mode and self.net_scope) or (self.from_search and self.from_search["job"].get("inventory") and not self.pad_mode):
            from .inventory_review import ranked_parts
            return ranked_parts(self)
        return sorted((u for u in self.parts if self.visible(u)),
                       key=lambda u:(-len(self.on[u]),natural(self.parts[u]["ref"]),u))

    def remember(self):
        self.history.append((self.mode,self.part,self.net_id,self.selected,self.offset,self.include,
                             self.d.view,self.d.proofs,self.d.proof_index,self.d.task,self.args,
                             self.width,self.available,self.d.original,self.d.original_note,
                             self.d.original_title,self.d.original_pos,self.pending,self.pad_mode,
                             self.d.placement if self.d.view.get("placementReview") else None))
        self.history=self.history[-14:]

    def return_to_pins(self):
        for i in range(len(self.history)-1,-1,-1):
            comparison=self.history[i][-1]
            if comparison and comparison.get("terminal"):
                self.history=self.history[:i+1]
                return self.back()

    def back(self):
        self.check()
        self.pending=None
        if self.history:
            if self.history[-1][-2]!=self.pad_mode:
                self.projection(self.history[-1][-2],keep_history=True)
            (self.mode,self.part,self.net_id,self.selected,self.offset,self.include,self.d.view,
             self.d.proofs,self.d.proof_index,self.d.task,self.args,
             self.width,self.available,self.d.original,self.d.original_note,
             self.d.original_title,self.d.original_pos,self.pending,_,self.d.placement)=self.history.pop()
            if self.d.view.get("placementReview"):
                from .placements import verify
                verify(self.d,self.d.placement)
            if self.d.view.get("segmentReview"):
                from .net_review import verify
                verify(self)
            return self.d.say("已回到"+self.d.view["title"]+"。")
        if self.from_placement and not self.d.view.get("placementReview"):
            from .placements import verify,_show
            ctx=self.from_placement
            verify(self.d,ctx)
            if not ctx["request"].get("design"):
                self.d.pcb=None
            return _show(self.d,ctx)
        if self.from_board_pair:
            from .board_pairs import restore
            return restore(self.d,self.from_board_pair[0])
        if self.from_search:
            from .layout_search import restore
            return restore(self.d,self.from_search)
        if self.from_port:
            d=self.d
            d.last_design=self.design
            d.pcb=None
            return d.back()
        if self.parent_desk:
            return self.restore_desk()
        return self.home()

    def restore_desk(self):
        desk=self.parent_desk
        require(desk is self.d.desk and desk.is_board and desk.start["design"]==self.design,
                "view.entity","board return")
        desk.c.check()
        self.d.pcb=None
        review.clear(self.d)
        return desk.show(desk.f,remember=False) if desk.f.net else desk.open()

    def show(self,mode,args,offset=0):
        self.mode,self.args,self.offset=mode,args,offset
        self.pending=None
        review.clear(self.d)
        self.d.task="B4"

    def home(self,offset=0,full=False):
        d=self.d
        self.show("home",dict(full=full),offset)
        self.part=self.net_id=None
        ranked=self.ranking()
        limit=(9 if d.small else 17) if full and not d.simple else d.limit
        visible=ranked[offset:offset+limit]
        self.selected=visible
        self.available=len(ranked)
        self.width=limit
        nodes=[self.chip(i) for i in visible]
        groups=[]
        for idx,first in enumerate(visible):
            for second in visible[idx+1:]:
                shared=self.on[first]&self.on[second]
                if shared:
                    groups.append(edge(first,second,"peer",f"共同网络 {len(shared)}",count=len(shared)))
        groups.sort(key=lambda e:-e["count"])
        n=sum(self.visible(u) for u in self.parts)
        links=groups[:len(nodes)+(6 if full else 2)]
        omitted=len(groups)-len(links)
        note=("含连接器" if self.include else "连接器已折叠")+f"　当前 {len(visible)} / {n} 件　连线只表示共同网络"
        if omitted:
            note+=f"　另有 {omitted} 对未展开"
        if self.pad_mode:
            note="焊盘入网 · 引脚映射另核　"+note
        title=self.data["name"]
        parent=self.data.get("parent")
        if parent and parent!=title and re.fullmatch(r"[A-Za-z]+[ _-]?\d+",title):
            title=parent+" · "+title
        d.view=scene(title,nodes,links,note=note,omitted=n-len(nodes))
        review.render(self,other=omitted,folded=len(self.parts)-n)
        if self.awaiting:
            return d.say("旧物料依据需要重验。只显示设计原件中已核对的引脚，旧型号和归属草稿已暂停。可以让我按新物料表复核。")
        if self.net_scope and not offset:
            n=len(self.net_scope["networks"])
            if self.pad_mode:
                return d.say(f"局部草稿只含 {n} 个网络、{len(self.parts)} 个器件。另有 {self.net_scope['outside']['nets']} 个原件网络未入模。可以说“回到原件引脚”。")
            return d.say(f"这里是设计原件。局部草稿只含 {n} 个网络，可以说“看已建模型”。")
        if self.pad_mode and not offset:
            return d.say(f"设计草稿中有 {len(self.parts)} 个器件，{len(self.nets)} 个网络有焊盘。连线只表示共享网络。可以让我单独核对引脚映射。")
        if self.modeled and not self.pad_mode and not self.nets:
            return d.say("没有完整通过引脚核对的多器件网络。可切回焊盘入网图，不能据此断言断路。")
        if not offset:
            return d.say(f"这张版图有 {len(self.parts)} 个器件。先按已核对的网络数展开，"+
                         ("可以告诉我要比较哪两个位号。" if visible else "当前没有可展示的器件。"))
        return d.say(f"按网络数排序，当前从第 {offset+1} 个器件开始。可以直接问任一型号、位号或端子。")

    def network_sets(self,checked,mode="all",offset=0):
        from .network_sets import show
        return show(self,checked,mode,offset)

    def group(self,ids,title,offset=0):
        self.show("group",dict(ids=ids,title=title),offset)
        self.part=self.net_id=None
        self.width=self.d.limit
        self.available=len(ids)
        self.selected=ids[offset:offset+self.width]
        nodes=[self.chip(i) for i in self.selected]
        self.d.view=cards(title,nodes,limit=self.width,note=f"当前 {offset+1}–{offset+len(nodes)} / {len(ids)}")
        review.render(self)
        return self.d.say(f"按当前资料找到 {len(ids)} 个器件。可以按位号继续查端子，也能看下一组。")

    def detail_size(self,offset,headers):
        # Start a compact group on narrow screens. Retain its stride while
        # paging, even if the window width changes between questions.
        if offset and self.width:
            return self.width
        return max(1,min(self.d.limit,4 if self.d.viewport_small else 7)-headers)

    def component(self,uid,offset=0):
        d=self.d
        self.show("component",dict(uid=uid),offset)
        self.part=uid
        self.net_id=None
        p=self.parts[uid]
        visible=sorted(self.pins[uid],key=lambda x:(natural(x[1]["number"]),x[1]["line"]))
        self.width=self.detail_size(offset,1)
        self.available=len(visible)
        current=visible[offset:offset+self.width]
        self.selected=current
        nodes=[self.chip(uid,focus=True)]
        links=[]
        d.proofs=[self.proof(p["index"])]
        if d.state["bindings"][self.design["doc"]]["ext"]==".epro2":
            d.proofs.append(self.proof(p["index"],"designator"))
            if p["label"].get("model"):
                d.proofs.extend(self.proof(p["index"],role) for role in ("model","device"))
        if uid in self.bound:
            d.proofs.append({k:v for k,v in self.bound[uid].items() if k!="fields"})
        for net,e in current:
            nodes.append(node(e["pad"],("焊盘 " if self.pad_mode else "端子 ")+e["number"],self.nets[net]["name"],"pad",tag="第 "+str(e["line"])+" 行"))
            links.append(edge(uid,e["pad"],"owns"))
            d.proofs.append(review.endpoint_proof(self,net,e))
        n=len(visible)
        desc=description(p)
        d.view=scene(p["ref"]+" · "+(model(p) or "型号待查"),nodes,links,
                     note=("焊盘入网，未推定引脚" if self.pad_mode else "核对到引脚的多器件网络")+f"　{len(current)} / {n}　同号焊盘按原行区分",omitted=n-len(current))
        review.render(self)
        d.task="C1"
        fact=p["ref"]+" "+(desc+"，" if desc else "")+("物料表型号" if uid in self.bound and not p["label"].get("model") else "型号")+(model(p) or "未确认")+"。"
        if self.pad_mode:
            return d.say(fact+f"有 {n} 处焊盘入网。可以继续查型号原行、焊盘或引脚映射。")
        return d.say(fact+(f"关联 {len(self.on[uid])} 个已核对的网络，可以只看一个端子。" if n else
                          "没有查到可追溯的多器件网络端点，不能推断实物断开。"))

    def pair(self,a,b,offset=0):
        d=self.d
        self.show("pair",dict(a=a,b=b),offset)
        self.part=a
        self.net_id=None
        shared=board_evidence.common(self.data,a,b)
        self.width=self.detail_size(offset,2)
        self.available=len(shared)
        current=shared[offset:offset+self.width]
        self.selected=current
        d.task="C2"
        nodes=[self.chip(a),self.chip(b)]
        links=[]
        for net in current:
            def short(side):
                ends=net[side]
                return "、".join(e["number"] for e in ends[:2])+("…" if len(ends)>2 else "")
            nodes.append(node(net["id"],net["name"],short("left")+" · "+short("right"),"net",
                              tag=f"{net['total']} 个端点"))
            links.extend([edge(a,net["id"],"peer"),edge(net["id"],b,"peer")])
            d.proofs.extend(review.endpoint_proof(self,net["id"],e) for e in [*net["left"],*net["right"]])
        title=self.parts[a]["ref"]+" 与 "+self.parts[b]["ref"]
        note=f"当前 {len(current)} / {len(shared)} 个网　"+("焊盘同网，引脚另核" if self.pad_mode else "限已核对引脚")+"，不能确定方向与实物配接"
        d.view=scene(title,nodes,links,note=note,omitted=len(shared)-len(current))
        review.render(self)
        if not shared:
            return d.say("已核对的共同网络为 0 个。缺少同网依据不能证明断开，器件内部和跨板通路仍待查。")
        return d.say(title+f" 有 {len(shared)} 个已核对的共同网络。说一个网络名，我可以只展开它的端点。")

    def net(self,uid,origin=None,offset=0):
        d=self.d
        self.show("net",dict(uid=uid,origin=origin),offset)
        self.net_id=uid
        net=self.nets[uid]
        # A declared interface pin can land on multiple pads. Keep its exact
        # contacts visible without silently picking one or unfolding other sockets.
        anchored=set()
        if self.from_board_pair:
            ctx,side=self.from_board_pair
            end=ctx["result"]["ends"][side]
            if uid==end["network"]["id"]:
                anchored={p["pad"] for p in end["paths"]}
        ends=sorted(net["ends"],key=lambda e:(e["pad"]!=origin,e["pad"] not in anchored,natural(self.parts[e["part"]]["ref"]),
                                              natural(e["number"]),e["line"]))
        visible=[e for e in ends if self.visible(e["part"]) or e["pad"]==origin or e["pad"] in anchored]
        self.width=self.detail_size(offset,1)
        self.available=len(visible)
        current=visible[offset:offset+self.width]
        self.selected=current
        nodes=[node(uid,net["name"],f"原行 {net['line']}","net",tag="单一网络")]
        links=[]
        for e in current:
            p=self.parts[e["part"]]
            nodes.append(node(e["pad"],p["ref"]+" · "+e["number"],model(p) or "型号待查","pad",
                              focus=e["pad"]==origin,tag=(p["label"].get("value") or "")+" 原行 "+str(e["line"])))
            links.append(edge(uid,e["pad"],"terminal"))
            d.proofs.append(review.endpoint_proof(self,uid,e))
        folded=len(ends)-len(visible)
        note=f"当前 {len(current)} / {len(ends)} 个端点"+(f"　折叠 {folded} 个连接器端点" if folded else "")
        if self.pad_mode:
            note="焊盘归属，未推定引脚　"+note
            if net.get("standalone"):
                note+=f"　另有 {len(net['standalone'])} 个独立焊盘，合计 {len(ends)+len(net['standalone'])} 个"
        d.view=scene(net["name"],nodes,links,note=note,omitted=len(ends)-len(current))
        d.task="D1"
        self.part=ends[0]["part"] if origin else None
        review.render(self,folded=folded)
        label=(self.parts[ends[0]["part"]]["ref"]+(" 的焊盘 " if self.pad_mode else " 的端子 ")+ends[0]["number"]+" 接入 ") if origin else ""
        return d.say(label+net["name"]+"。仅显示这个网络，涉及 "+str(len({e["part"] for e in ends}))+" 个器件。"+
                     ("当前只剩折叠的连接器，可以要求显示连接器。" if not current else ""))

    def pin(self,owner,number,line=None,*,quote=False,network=None):
        matches=[(net,e) for net,e in self.pins[owner] if e["number"].casefold()==number.casefold()
                 and (line is None or e["line"]==line) and (network is None or net==network)]
        if len(matches)==1:
            uid,e=matches[0]
            self.net(uid,e["pad"])
            if quote:
                return review.source(self,uid,e)
            return self.d.payload()
        if not matches:
            reason=self.parts[owner]["ref"]+" 的 "+number+" 在指定范围内没有可唯一核对的网络。"
            return review.hold(self,reason+"没有展开其他端点，也不能据此推断断路。")
        rows=[node(e["pad"],"第 "+str(e["line"])+" 行",self.nets[k]["name"],"pad") for k,e in matches]
        return review.hold(self,f"有 {len(matches)} 个同号焊盘。请用原件行号或网络名称指定一个。",
                           title="同号焊盘",rows=rows,pending=("pad",owner,number,matches,quote))

    def duplicates(self,ids,q):
        rows=[node(i,self.parts[i]["ref"],model(self.parts[i]) or "型号待查",
                   tag="原件行 "+str(self.parts[i]["line"])) for i in ids]
        return review.hold(self,"位号重复，请附上原件行号。没有把它们合并。",
                           title="同名器件",rows=rows,pending=("duplicate",ids,q))

    def qualify(self,q):
        """A follow-up may narrow a prior choice, never replace one of its conditions."""
        if not self.pending:
            return
        match=re.search(r"(\d+)\s*行",q)
        line=int(match[1]) if match else None
        refs,terms,nets,contacts,missing=review.lookup(self,q)
        if self.pending[0]=="duplicate" and line is not None:
            _,ids,original=self.pending
            found=[u for u in ids if self.parts[u]["line"]==line and (not refs or u in refs)
                   and (not terms or u in terms)]
            if len(found)!=1 or missing or nets or contacts:
                return review.hold(self,"行号和所选器件不能唯一对应。请重新指定器件。")
            self.pending=None
            if re.search(review.EXPLICIT,original):
                return review.hold(self,"请先用位号和行号确定器件，再单独指定端点。")
            target=found[0]
            return (self.part_reference(target,original+" "+q) if re.search(review.SOURCE,original+" "+q)
                    else self.component(target))
        if self.pending[0]=="pad" and (line is not None or nets):
            _,owner,number,matches,quote=self.pending
            selected=[(k,e) for k,e in matches if (line is None or line==e["line"]) and (not nets or k in nets)]
            if (len(selected)!=1 or missing or terms or len(nets)>1 or refs and refs!=[owner] or
                    contacts and contacts!=[number]):
                return review.hold(self,"没有唯一确定焊盘，未展开其他端点。")
            uid,end=selected[0]
            return self.pin(owner,number,end["line"],network=uid,quote=quote or bool(re.search(review.SOURCE,q)))
        self.pending=None

    def segments(self,**args):
        from .net_review import show
        return show(self,**args)

    def page(self,sign):
        offset=self.offset+self.width*sign
        if not 0<=offset<self.available:
            return self.d.say("这一侧没有其他分组了。")
        return getattr(self,self.mode)(**self.args,offset=offset)

    def simplify(self):
        self.check()
        if not self.mode:
            return self.home()
        if self.mode=="segments":
            args=dict(self.args,size=1)
            args.pop("passage_cells",None)
            return self.segments(**args,offset=self.offset)
        return getattr(self,self.mode)(**self.args,offset=self.offset)

    def select_member(self,q):
        from .designs import identify
        docs=identify(self.d,q)
        if len(docs)>1:
            return self.d.say("文件名对应多个版本。请说明完整的设计文件名。")
        if not docs and self.pending and self.pending[0]=="member":
            docs=[self.pending[1]]
        if not docs and not re.search("版图列表|哪些版图|这份文件的板|同文件|切换版图|切换到.*PCB",q,re.I):
            return None
        doc=docs[0] if docs else self.design["doc"]
        from .designs import choose
        return choose(self.d,doc,q)

    def part_reference(self,uid,q):
        d=self.d
        self.component(uid)
        p=self.parts[uid]
        if re.search("型号|料号",q) and uid in self.bound:
            proof={k:v for k,v in self.bound[uid].items() if k!="fields"}
        else:
            role=("model" if re.search("型号|料号",q) else "device" if "器件库" in q else
                  "record" if "本体" in q else "designator")
            if role=="designator" and d.state["bindings"][self.design["doc"]]["ext"]==".epro":
                role="record"
            proof=next((x for x in d.proofs if x.get("index")==p["index"]
                        and x.get("nativeRole")==role),None)
            if not proof:
                return review.hold(self,"此器件没有可直接回查的对应字段，未改用其他器件的原文。")
        d.proofs=[dict(proof,designContext=dict(review.identity(self),part=review.component(self,uid)))]
        return analysis.reference(d)

    def turn(self,q):
        from .turns import NEXT, PREV
        d=self.d
        has=lambda pat:re.search(pat,q,re.I)
        self.check()
        q=re.sub(r"原件行\s*(\d+)(?![\d行])",r"原件第\1行",q)
        if self.parent_desk and re.fullmatch(r"(?:回到|返回|回去|切回)(?:最初的?|刚才的?)?(?:接点图|功能图|位置图|单网图|扫描板|接点核对)",q):
            return self.restore_desk()
        if ordered:=review.order(self,q):
            return ordered
        if self.modeled and not review.split(self,q)[1] and has("引脚映射|核对引脚|原始引脚|引脚视图|引脚拓扑|只看引脚|回到引脚|切回引脚|焊盘入网|焊盘归属|焊盘视图|板内网络图|切回焊盘|已建模型"):
            self.projection(not has("引脚"))
            return self.home()
        if self.pad_mode and has("引脚|管脚|端子"):
            previous=self.part
            self.projection(False)
            self.part=previous
            if not self.nets:
                return self.home()
        if self.modeled and not self.net_scope and not self.pad_mode and has("焊盘"):
            previous=self.part
            self.projection(True)
            self.part=previous
        if has("新增|删除|改名|建立映射|修改|创建|写入|改为|替换"):
            if d.config.get("draft"):
                return d.say("原件只读。可让我根据当前版图和物料表建模，不直接修改设计原件。")
            return d.say("此工程只允许查阅。可以比较同网端点，不能写入或建立推测的映射。")
        if has("全图|总图|大图|全景|回到版图|复位|重置|全局"):
            self.remember()
            return self.home(full=bool(has("全图|全景|大图")))
        if has("连接器|插座|器件座") and has("折叠|隐藏|忽略|不要|显示|加入|包含|带上|展开|打开|去掉|滤掉"):
            self.remember()
            self.include=not bool(has("隐藏|忽略|不要|折叠|去掉|滤掉"))
            if self.mode=="net":
                return self.net(self.net_id,self.args.get("origin"))
            return self.home()
        if has(r"版图|切换|打开|转到|换到|设计文件|看.*板|平台板|\.epro2?(?![a-zA-Z0-9_])") or self.pending and self.pending[0]=="member":
            result=self.select_member(q)
            if result:
                return result
        if has(NEXT) or has(PREV):
            if any(review.lookup(self,q)):
                self.remember()
                return review.hold(self,"请先指定要核对的对象，再翻到该对象的下一组或下一页。")
            sign=1 if has(NEXT) else -1
            if d.view["kind"]=="quote":
                return analysis.more(d,q,sign)
            self.remember()
            return self.page(sign)
        if ((d.view["kind"]!="quote" or not has(review.SOURCE)) and
                not (has(review.SOURCE) and not d.proofs and not d.view.get("nodes"))):
            self.remember()
        if result:=self.qualify(q):
            return result
        if result:=review.resolve(self,q,bool(has(review.SOURCE))):
            return result
        if has(r"未连接|没有连线|落单|孤立|没有网络"):
            ids=[i for i in self.ranking() if not self.on[i]]
            if ids:
                return self.group(ids,"没有已核对的多器件网络")
            return d.say("所有当前可见的器件均有至少一个可核对的网络。")
        for word in ("电容","电阻","电感","磁珠","温度传感器","有源晶振","稳压器","存储器","二极管","连接器"):
            if word in q:
                ids=[i for i in self.ranking() if word in self.parts[i]["label"].get("category","")]
                if ids:
                    return self.group(ids,word)
                return d.say("当前范围内没有对应类别。"+("可以明确要求显示连接器。" if not self.include else ""))
        return review.hold(self,"在这张版图内没能唯一定位。可以给我一个位号、完整网络名或器件型号。")
