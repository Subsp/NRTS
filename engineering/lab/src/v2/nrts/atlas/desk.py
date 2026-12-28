"""The local conversational controller. The graph can only offer ordinary text utterances."""
from dataclasses import replace
import re

from . import bus, equipment
from .contacts import Copper
from .graph import Graph
from .proposal import Proposal
from .state import Focus, action, page, target, words
from ..kernel import Problem, require

TASKS = dict(system="B1",overview="B3",inside="B2",protection="D4",power="D2",current="F2",
             trace="D3",imaging="B3",route="D2",adjacent="B3",board="D1",group="B4",bus="B4",build="E4")
REQUESTS = {
    "整机拓扑":"system","整机与工程对话":"system","返回整机":"system","整机图":"system","整机总图":"system",
    "整机功能总览":"overview","功能总览":"overview","显示全部领域":"overview","展开散热":"overview",
    "保护板与对象属性":"inside","保护板内部通路":"protection","只看主路":"power","电机供电":"power",
    "电机供电主路":"power","只看电机供电":"power","电机与相邻通路":"adjacent","相邻通路":"adjacent",
    "电机相邻通路":"adjacent","查看电机关联":"adjacent","供电电流核对":"current","核对电流":"current",
    "图像采集":"imaging","图像采集与记录":"imaging","跨板路径追踪":"trace","追踪图像帧":"trace",
    "工程拓扑":"generic","整机":"system",
}


def _options(items):
    return [action(p["title"],p["say"],id=p["id"]) for p in items[:8]]


def _speak(item):
    return item.get("current") or item.get("title","")


def _query(q):
    return re.sub(r"^(?:麻烦|可以|能否|帮我|请|想要|我要|我想|给我|再|直接|带我|一下|看看|看一下|看下|看|查一下|显示|查看|打开)+","",q)


class Desk:
    def __init__(self,d):
        self.d=d
        self.g=self.c=self.proposal=self.prebuild=self.f=self.return_to=None
        self.stack=[]
        self.memories={}
        self.wide=d.layout=="chat"
        self.picking=None
        self.choices=[]
        self.choices_action=None
        self.start=d.entry if not d.lib or d.lib.default==d.key else None
        self.is_board=bool(self.start and self.start.get("kind")=="board")
        self.instrument=bool(d.demo and d.config.get("folder") in ("instrument","comparison"))

    def open(self):
        if self.is_board:
            from .pins import CODES
            self.c=Copper(self.d,self.start["design"],catalog=getattr(self.d.lib,"reviewed_pins",CODES))
            # The incoming design is host-pinned. An optional explicit net may only narrow that design.
            pinned=self.start.get("network")
            if pinned:
                require(pinned in self.c.nets,"view.entity","pinned network")
                nets={pinned}
            else:
                nets=bus.networks(self.c)
            if len(nets)!=1:
                return self.network_menu(nets)
            uid,=nets
            return self.show(Focus("bus",net=uid),remember=False)
        self.g=Graph(self.d,self.instrument)
        return self.show(Focus("system" if self.instrument else "generic"),remember=False)

    def network_menu(self, nets):
        self.f=Focus("networks")
        self.d.view=page("选择网络","networks","可直接告诉我网络原名")
        self.d.view["choices"]=[action(self.c.nets[k]["name"],"查看网络"+self.c.nets[k]["name"])
                                for k in sorted(nets)[:8]]
        return self.d.say("有多个网络符合条件，请指明一个。" if nets else
                          "没有唯一可核实的共用数据线。可以按原名指定网络，或查看原始版图。")

    def show(self, f, message="", *, remember=True):
        if f.view=="build":
            result=self.proposal.render(f)
        elif self.c:
            result=bus.project(self.c,f)
        else:
            result=equipment.project(self.g,f)
        if self.g and f.view=="generic" and self.g.s.get("bindings"):
            self.g.check_visible([*result["links"],*result.get("statements",())])
        selection=result.get("selection")
        f=replace(f,key=selection["id"] if selection else "")
        if remember and self.f and self.f.select(f.key)!=f.select(f.key) and self.f.view not in ("build","networks"):
            self.stack.append(self.f)
            self.stack=self.stack[-48:]
        elif remember and self.f:
            # Closing an inspector consumes its matching history entry. A later back
            # goes to the parent view, not to the last detail of the same device.
            if (self.stack and (self.f.source or self.f.details or self.f.full_name)
                    and replace(self.stack[-1],key=f.key)==f):
                self.stack.pop()
            elif (f.source and not self.f.source or f.details and not self.f.details
                  or f.full_name and not self.f.full_name):
                self.stack=(self.stack+[self.f])[-48:]
        result["back"]=bool(self.stack)
        result["wide"]=self.wide
        if self.c:
            result["canInspectLayout"]=not bool(self.start.get("network"))
        self.f=f
        if f.view=="group":
            self.memories[(f.net,f.group)]=f
        if f.view=="board" and not f.folded:
            self.memories[(f.net,"")]=f
        self.choices=[]
        self.choices_action=None
        self.d.view=result
        self.d.task=TASKS.get(f.view,"B1")
        if f.view=="generic":
            self.d.scope=result.get("scope")
            self.d.facet=f.facet
            self.d.task="B3" if f.facet!="structure" else "B2" if f.scope or f.section else "B1"
            result["omitted"]=sum((max(0,result["totalParts"]-len(result["nodes"])),
                                   result["hiddenLinks"],result["missingModel"]))
        if not selection and self.g and f.view=="generic" and getattr(self.d,"live",None):
            self.d.focus=f.anchor or result.get("scope")
            self.d.proofs=[]
            self.d.proof_index=0
        if selection and self.g and selection["id"] in self.g.items:
            self.d.focus=selection["id"]
            if f.view in ("generic","route"):
                self.d.proofs=list(self.g.book.proofs.get(selection["id"],()))
                self.d.proof_index=0
        if self.instrument:
            if self.d.config.get("comparison"):
                result["alternate"]=action("返回整机样本","打开整机样本")
                result["buildAllowed"]=bool(self.d.config["draft"])
            elif any(x.get("comparison") for x in self.d.lib.projects.values()):
                result["alternate"]=action("待建立副本","打开待建立副本")
                result["buildAllowed"]=False
                result["buildSeparate"]=True
        if f.view=="build":
            result["buildAllowed"]=False
        if not message:
            message=self.describe(result)
        return self.d.say(message)

    def describe(self, scene):
        f=self.f
        sel=scene.get("selection") or {}
        role=sel.get("kind")
        if f.source:
            if scene.get("citations"):
                return f"已核对原文件，第 {scene['citation']+1} / {scene['citations']} 条资料依据。模型中的声明单独列出。"
            if f.view in ("generic","route"):
                return ("这是模型中的声明。当前选择没有可回查的原始资料行。" if any(
                    e["origin"].get("available") for e in scene["evidence"]) else "没有可以唯一定位的来源。")
            return "下方已定位当前选择的来源。"+("帧方向来自单独的传输声明。" if sel.get("directionSources") else "")
        if (f.view=="generic" and not f.explicit and not f.section and f.facet=="structure"
                and not f.anchor and (not f.scope or f.scope==self.d.book.home)):
            from ..dialog.designs import real_parts
            if real_parts(self.d):
                from ..dialog.formal import inventory
                return inventory(self.d)+f"本层显示 {len(scene['nodes'])} / {scene['totalParts']} 个部件。"+"可按部件名核对端口映射。"
        if f.view=="generic" and f.section=="common":
            return scene["summary"]+("还有其他共同部件，可看下一组。" if scene["moreParts"] else "")
        if f.view=="generic" and f.section=="direct" and role=="link":
            return scene["summary"]+sel["title"]+"连接"+sel["detail"]+"。"
        if f.view=="generic" and f.section=="ports" and not f.explicit:
            return scene["note"]+"。"+("可继续看下一组。" if scene["moreParts"] else "")
        if f.view=="generic" and f.section=="near" and f.anchor in self.g.nodes and f.anchor==f.key and scene["links"]:
            ends=list(dict.fromkeys(self.g.title(k) for edge in scene["links"] for k in (edge["a"],edge["b"]) if k!=f.key))
            if ends:
                return self.g.title(f.key)+"在本组直接关联"+"、".join(ends[:3])+"。"+("还有其他关系可分组查看。" if scene["hidden"] else "")
        if f.view=="build":
            n=scene["selectedCount"]
            if scene.get("undo"):
                names="、".join(r["title"] for r in scene["rows"])
                return f"将撤销上一批的{names}。未改动其他关系。需要我撤销时，请说“确认撤销”。"
            return f'有 {len(scene["rows"])} 条候选，已勾选 {n} 条。确认之前不会写入。'
        if f.view=="current":
            info=scene["analysis"]
            result=info["demand"]["value"]
            if not result:
                return scene["note"]+"。启动工况未知。"
            conclusion="按连续工况估算" if info["connected"] else "供电通路未确认，仅作假设估算"
            text=conclusion+"，电流 "+result+" 安。"
            for r in info["ratings"]:
                if r["id"]==f.key and r["margin"]:
                    text+=self.g.title(r["part"])+"与额定值相差 "+r["margin"]+" 安。"
            return text+"启动工况未知。"
        if f.view=="bus":
            return f'按器件资料分为 {len(scene["groups"])} 组。可直接说想看哪组，物理共线不能证明信号方向。'
        if scene.get("selectionHidden"):
            return "原接点保留在已收起的组内，恢复后可回到原处。"
        if role=="contact":
            if scene.get("fullName"):
                return "下方已展开此器件的完整显示名，接点与位置不变。"
            if f.details:
                return "当前器件型号为 "+scene["model"]+"。位置按本板器件分布标注。"
            return _speak(sel)+"。"+("还有另一个接点在同一条线上，两个接点属于同一颗器件。"
                      if len(scene.get("peers",[]))>1 else "位置按版图中器件的分布标注。")
        if scene.get("properties"):
            rating=scene["properties"][-1]
            return f'{sel["title"]}属于{scene["properties"][0]["value"]}，额定电流为 {rating["value"]}。'
        if scene.get("breaks") or f.view in ("trace","imaging","route"):
            msg=(scene["note"] or "供电路径未连通，建议先核对断点。").rstrip("。")+"。"
            if f.view in ("trace","imaging") and scene.get("path"):
                msg+=f'结构路径共 {len(scene["path"])} 段。'
            if role=="link":
                msg+=sel["title"]+" · "+sel["detail"]+"。"
            return msg
        if role=="link":
            return sel["title"]+"连接"+sel["detail"]+"。"+("可展开核对每一段。" if sel.get("witnesses") and len(sel["witnesses"])>1 else "")
        if f.view=="power":
            return scene["note"]+"。可以展开保护板或补回电机的相邻通路。"
        if f.view=="generic":
            if role=="port":
                count=sum(sel["id"] in e["endpoints"] for e in scene["links"])
                return sel["title"]+f"。本组有 {count} 条相邻关系。"+("还有其他组可查看。" if scene["hidden"] else "")
            if role=="part" and f.explicit and not f.section and f.facet=="structure" and sel["id"] in self.g.nodes:
                ports=len(self.g.by_owner.get(sel["id"],()))
                name=sel["title"]
                text=f"选中{name}，模型中有 {ports} 个直接端口。"
                if scene["hidden"]:
                    text+="、".join(scene["hidden"])+"。"
                return text
            return scene["note"]+"。"+("、".join(scene["hidden"])+"。" if scene["hidden"] else "")
        if f.view=="overview":
            n=sum(e["domain"]=="thermal" for e in scene["links"])
            return f'当前展开 {len(scene["legend"])} 类关系，含 {n} 条热连接。可从任一部件继续看。'
        return ("当前选择"+_speak(sel)+"。可以直接问我它的端口、通路或来源。" if sel else "当前范围没有可核实的连接。")

    def back(self):
        self.picking=None
        if self.stack:
            return self.show(self.stack.pop(),remember=False)
        return self.show(self.f,"已经回到最初的视图。",remember=False)

    def ask(self,items,message, *, action_name="select"):
        self.choices=items
        self.choices_action=action_name
        self.d.view=dict(self.d.view,choices=_options(items),clarification=True)
        if self.c:
            # Preserve the visual selection for orientation, without authorizing
            # evidence for that previous selection as a response to a new query.
            self.d.view.update(contactHold=True,showSource=False,evidence=[],peers=[],
                               details=False,fullName="",model="")
        return self.d.say(message)

    def select(self,item):
        if self.picking:
            if item.get("kind") not in ("part","port"):
                return self.d.say("请选择实际部件或端口。")
            if self.picking=="start":
                self.return_to = item["id"]
                self.picking="end"
                state=self.f
                if self.instrument and item["id"]==self.g.example(equipment.CHIP):
                    state=Focus("imaging")
                return self.show(state.select(item["id"]),"起点为"+item["title"]+"。接下来选终点。")
            start=self.return_to
            if not start or start==item["id"]:
                return self.d.say("请选择另一个终点。")
            self.picking=None
            return self.route(start,item["id"])
        target=self.f.select(item["id"])
        if self.f.view in ("generic","route") and self.f.details:
            target=replace(target,details=True)
        return self.show(target)

    def route(self,a,b):
        g=self.g
        if self.instrument:
            video=(g.example(equipment.CHIP),g.example(equipment.START))
            record=(g.example(equipment.MEMORY),g.example(equipment.END))
            if a in video and b in record:
                return self.show(Focus("trace",pair=(a,b)))
        return self.show(Focus("route",pair=(a,b)))

    def start_proposal(self, suggestions=None):
        if not self.d.config.get("comparison"):
            keys=[k for k,x in self.d.lib.projects.items() if x.get("comparison")]
            if len(keys)!=1 or not self.d.config["draft"]:
                return self.d.say("当前工程没有授权的参考关系，无法建立候选。")
            return self.d.say("整机样本已包含参考关系。请在待建立副本上预览，样本会保持原样。")
        self.prebuild=self.f
        suggestions = suggestions if suggestions is not None else self.d.config.get("suggestions")
        self.proposal=Proposal(self,suggestions)
        if not self.proposal.missing:
            self.proposal=None
            return self.d.say("参考关系已经全部存在，不会重复建立。")
        return self.show(Focus("build"),remember=False)

    def change_example(self, name, build=False):
        d=self.d
        keys=[k for k,x in d.lib.projects.items() if x.get("folder")==name]
        if len(keys)!=1:
            return d.say("没有获准打开的对应副本。")
        d.connect(keys[0])
        result=d.welcome()
        return d.desk.start_proposal() if build and d.desk else result

    def choose_target(self,q):
        candidates=self.d.view.get("selectable",[])
        if not candidates:
            return None
        exact=[c for c in candidates if words(c["say"])==q]
        if not exact:
            exact=[c for c in candidates if words(c["title"])==q.removeprefix("定位")]
        if not exact and q.startswith(("定位","选中","查看","选","看","点")):
            text=re.sub(r"^(?:定位|选中|查看|选择|选|看看|看|点一下|点击|点)","",q)
            exact=[c for c in candidates if words(c["title"])==text]
        if len(exact)==1:
            if exact[0].get("kind")=="bundle":
                return self.group(exact[0]["title"])
            return self.select(exact[0])
        if len(exact)>1:
            return self.ask(exact,"有同名项，请用所属部件或位置区分。")

    def group(self,name):
        f=self.f
        next_view=self.memories.get((f.net,name), Focus("group",net=f.net,group=name))
        return self.show(replace(next_view,source=False))

    def copper(self,q):
        f=self.f
        if q.startswith(("查看网络","切换到网络","打开网络")):
            matches=[k for k,n in self.c.nets.items() if q in {w+words(n["name"]) for w in ("查看网络","切换到网络","打开网络")}]
            if len(matches)!=1:
                return self.d.say("没有唯一匹配的网络。请核对原始名称。")
            return self.show(Focus("bus",net=matches[0]))
        if not f.net:
            return None
        if re.search("按功能|总线功能总览|总线总览|功能分组|收起全部|收起各组|恢复总览|回到总览",q):
            return self.show(Focus("bus",net=f.net))
        if re.search("单网|按位置|看所有器件|看全部器件|显示全部|全展开",q):
            show=self.memories.get((f.net,""),Focus("board",net=f.net))
            return self.show(replace(show,source=False,all_parts=show.all_parts or "全部" in q or "全展开" in q))
        if "连接器" in q and re.search("展开|显示|折叠|隐藏|收起|恢复",q):
            expand=not re.search("折叠|隐藏|收起",q)
            return self.show(replace(f,view="board",group="",all_parts=expand,source=False))
        groups=[g["title"] for g in self.d.view.get("groups",[])]
        current=self.d.view.get("selection") or {}
        specified=[n for n in groups if n in q]
        active=specified[0] if len(specified)==1 else current.get("group")
        if q in ("查看全名","查看完整名称","显示全名","全名","叫什么","收起全名","隐藏全名"):
            if not self.d.view.get("hasFullName"):
                return self.d.say("当前名称已完整显示。")
            return self.show(replace(f,full_name=not q.startswith(("收起","隐藏")),details=False,source=False))
        if q in ("隐藏型号","收起型号"):
            return self.show(replace(f,details=False))
        if re.search("收起|折叠|临时隐藏",q) and active:
            if f.view=="board":
                return self.show(replace(f,folded=tuple(sorted(set(f.folded)|{active})),source=False))
            return self.show(Focus("bus",net=f.net))
        if q.startswith(("恢复","重新展开","展开")) and f.folded:
            name=active if active in f.folded else f.folded[0] if len(f.folded)==1 else ""
            if name:
                folded=tuple(n for n in f.folded if n!=name)
                old=self.memories.get((f.net,""))
                return self.show(old if not folded and old else replace(f,folded=folded))
        if q in ("查看型号","显示型号","这个器件的型号","器件型号","型号","型号是什么"):
            return self.show(replace(f,details=True,source=False,full_name=False))
        if f.view!="bus" and current.get("kind")=="contact" and re.search("另一个接点|另一个端|另外一个|切换接点",q):
            others=[x for x in self.d.view.get("peers",[]) if x["id"]!=current["id"]]
            if len(others)==1:
                return self.select(others[0])
            return self.ask([],"当前器件在这条线上没有另一个可唯一定位的接点。")
        if len(specified)==1 and not any(k in q for k in ("顶层","底层","位置","端","传感器","监测器")):
            return self.group(specified[0])
        if re.search(r"端|温度|电流|监测器|传感器|开关|电阻|时钟|左上|靠边|偏内|右侧|居中|右下|顶层|底层|相邻",q):
            return self.match_contact(q)

    def match_contact(self,q):
        f=self.f
        all_contacts=bus._pinlist(self.c.on(f.net))
        tokens=("顶层","底层","左上","靠边","偏内","居中","右侧","右下","中部","上方","温度","电流","监测器",
                "传感器","开关","时钟","电阻","连接器","地址","数据端","图中上端","图中下端")
        filters=[term for term in tokens if term in q]
        if not filters:
            return None
        opts=[x for x in all_contacts if all(t in x["title"]+x["group"] for t in filters)]
        if f.view=="group":
            scoped=[x for x in opts if x["group"]==f.group]
            if scoped:
                opts=scoped
        if self.choices:
            seen={x["id"] for x in self.choices}
            narrowed=[x for x in opts if x["id"] in seen]
            if narrowed:
                opts=narrowed
        if len(opts)>1 and f.view!="bus" and not any(x in q for x in tokens[:-4]):
            nearby=[x for x in opts if x["part"]==(self.d.view.get("selection") or {}).get("part")]
            if nearby:
                opts=nearby
        if len(opts)>1:
            return self.ask(opts,"有多个符合条件的接点。请用板层、位置或接点职责区分。")
        if not opts:
            return self.ask([],"当前网络没有可唯一核实的相符接点，未改变选择。")
        item=opts[0]
        if f.view=="board" and item["group"] not in f.folded and (f.all_parts or not self.c.devices[item["part"]]["connector"]):
            return self.select(item)
        return self.show(Focus("group",net=f.net,group=item["group"],key=item["id"]))

    def send(self,raw):
        q=words(raw)
        if self.proposal:
            return self.proposal.send(raw)
        # Generated point commands are also valid spoken selections. Resolve
        # exact, currently visible labels before reading words in a component
        # title as a cross-board, rate, manual or investigation request.
        if not self.d.pending and not (self.choices_action or "").startswith("resolve:") and (
                q.startswith(("定位","选中","选择","点击","点一下")) or
                any(words(r["say"])==q for r in self.d.view.get("selectable",[]))):
            if self.c:
                self.c.check()
            if (selected:=self.choose_target(q)) is not None:
                return selected
        from ..dialog import board_pairs
        if board_pairs.starts(raw) and not self.d.pending:
            return None
        from ..dialog.placements import starts
        from ..dialog.net_review import starts as segments
        if (starts(raw) or self.is_board and segments(raw)) and not self.d.pending:
            return None
        if not self.c and not self.d.pending:
            # Preserve the original spaces, units and punctuation and let the
            # shared dialogue bind the new conditions before describing a baseline.
            from ..dialog import load_input,conditions,interface_review,grids,registers
            from ..manual_query import recognizes as manual
            if re.search("瓶颈|吞吐|采集链|净带宽|帧率",raw):
                return None
            # Preserve pin numbers and file qualifiers before generic route
            # lookup loses the spaces in a native design question.
            if self.d.lib:
                from ..dialog import layout_search
                from ..intent import clean
                if reply:=layout_search.turn(self.d,clean(raw)):
                    return reply
            if manual(raw) or registers.trigger(raw) or grids.trigger(raw) or load_input.trigger(raw) or (re.search(conditions.WORDS,raw)
                                            and interface_review.TRIAL_NAME.search(raw)):
                return None
        if self.d.config.get("comparison") and re.fullmatch(
                r"(?:请|帮我|请帮我)?(?:撤销|撤回|回退)(?:(?:刚才|刚刚|上次|上一步|上一次|上一批|最后一次)的?)?"
                r"(?:(?:建立|创建|添加|写入|新增)的?)?(?:这批|这些)?(?:关系|连线|修改|操作|建立操作)?",q):
            self.prebuild=self.f
            try:
                self.proposal=Proposal(self,undo=True)
            except Problem as exc:
                if exc.code=="merge.undo":
                    return self.d.say("最近没有可撤销的建立操作。已有关系保持原样。")
                raise
            return self.show(Focus("build"),remember=False)
        if self.c:
            self.c.check()
            if self.d.view.get("contactHold") and re.fullmatch(
                    r"(?:查看|查|看|核对|展开|切换|显示|看看|另外|打开)?(?:当前|这个|它的|所选)?"
                    r"(?:接点的?|端点的?|器件的?)?(?:型号|来源|原文|出处|依据|另一个接点|另外一个|另一个端|接点|为什么|从哪来的)(?:呢|是什么)?",q):
                return self.d.say("尚未确定这次要查的接点，未沿用之前的选择。请按位置、器件或接点职责指定。")
            from ..dialog.board_review import from_atlas
            if reply:=from_atlas(self,q):
                return reply
        if q in ("返回","返回上一层","退回","回到上一步","上一步","回去","收起","返回上一页","回到之前"):
            return self.back()
        # Formal port names are interpreted before the generic graph can
        # attach a prior selection or a model declaration to a source question.
        if not self.c and self.d.lib:
            from ..dialog.designs import real_parts
            from ..dialog import formal
            from ..intent import clean
            if real_parts(self.d) and (reply:=formal.turn(self.d,clean(raw))):
                return reply
        if raw.startswith("查看") and raw.endswith("的来源"):
            target_query=words(raw[2:-3])
            hits=[x for x in self.d.view.get("selectable",[]) if words(x["title"])==target_query]
            if len(hits)==1:
                return self.show(replace(self.f,key=hits[0]["id"],source=True))
        if q in ("查看来源","核对来源","查看依据","查看这条关系的来源","查看原文","依据是什么","来源","展开来源","出处","从哪来的","为什么","依据","依据呢","来源呢","依据是什么呢","看看依据","原文呢"):
            return self.show(replace(self.f,source=True))
        if q in ("收起来源","隐藏来源","回到详情"):
            return self.show(replace(self.f,source=False,citation=0))
        if self.f.view=="generic" and (self.choices_action or "").startswith("resolve:"):
            from .explore import navigate
            if answer:=navigate(self,q):
                return answer
        # Clicking an exact visible target and asking for it by name must share
        # the selection, even if the label contains a concept (e.g. input power).
        selected=self.choose_target(q)
        if selected is not None:
            return selected
        # Exact names of registered read-only views take precedence over parsing
        # two operands. "电机与相邻通路" is a view, not a part named "相邻".
        mode=(REQUESTS.get(q) or REQUESTS.get(_query(q))) if self.instrument else None
        from .questions import question
        if not mode and not self.picking and (reply:=question(self,q)):
            return reply
        if self.c and q in ("信息太多","太复杂了","简单点","精简","少显示一些"):
            return self.show(Focus("bus",net=self.f.net))
        if self.c:
            return self.copper(q)
        if q in ("一键建立","预览候选","预览待建立关系","建立候选"):
            if self.instrument:
                return self.start_proposal()
        if self.instrument:
            if q in ("打开待建立副本","打开待建立副本并一键建立","在待建立副本一键建立","打开整机样本"):
                return self.change_example("instrument" if "整机样本" in q else "comparison", "一键建立" in q)
            if q in ("查看方向依据","方向依据","帧传输方向","哪一段有方向","传输方向","查看帧传输依据"):
                state=self.f if self.f.view in ("trace","imaging","system","overview") else Focus("trace")
                cable=self.g.example("cable")
                if cable not in self.g.edges:
                    return self.d.say("未找到视频接口，不能确认结构路径。")
                return self.show(replace(state,key=cable,source=True),
                    "接口配接和帧传输各有一条声明，只有帧传输声明给出方向。" if self.g.paired_flows(self.g.edges[cable])
                    else "保留接口配接，缺少帧传输声明。方向待核实。")
            if q in ("追踪路径","选择起点","从这里追踪"):
                if self.f.view=="system":
                    self.picking="start"
                    return self.ask([action_for(self.g,self.g.example(k)) for k in (equipment.CHIP,equipment.MEMORY,equipment.MOTOR, "powerUnit")
                                     if self.g.example(k)],"请选择起点，或直接说出路径的两端。")
            if self.picking:
                matches=[x for x in self.g.nodes.values() if q in (words(x["title"]),"定位"+words(x["title"]),"选择"+words(x["title"]))]
                if len(matches)==1:
                    return self.select(action_for(self.g,matches[0]["id"]))
            if q in ("展开保护板","查看保护板内部","保护板内部","看看保护板里有什么","保护板是怎么接的","保护板里面是怎么接的") or _query(q) in ("展开保护板","保护板内部","保护板里面","保护板里有什么"):
                return self.show(Focus("inside" if self.f.view=="system" else "protection"))
            if not mode and re.search("传感器.*记录器|从相机.*记录|图像帧.*经过|帧.*路径",q):
                mode="trace"
            if not mode and re.search("供电.*电流|电机.*多少安|多少安.*电机|核对.*电流|电流.*核对|额定.*够",q):
                mode="current"
            if not mode and re.search("电机.*邻|电机.*还.*[连接通]|电机.*[连接通]着什么|电机.*除.*供电|补回.*支路|共用散热",q):
                mode="adjacent"
            if not mode and re.search("电机.*供电|供电.*电机|电源.*电机|只看供电|供电主路|回到主路",q):
                mode="power"
            if not mode and re.search("图像采集|图像.*记录|镜头.*记录|镜头.*传感",q):
                mode="imaging"
            if mode:
                self.picking=None
                return self.show(Focus(mode))
        if self.f.view in ("route","generic"):
            result=self.generic(q)
            if result:
                return result
        return self.match_part(q)

    def generic(self,q):
        if q=="工程拓扑":
            self.picking=None
            return self.show(Focus("generic"))
        if q in ("选择起点","选择终点"):
            if q=="选择终点":
                current=self.d.view.get("selection")
                if current and current.get("kind") in ("part","port"):
                    self.return_to=current["id"]
                    self.picking="end"
                    return self.d.say("当前部件作为起点，请选择终点。")
            self.picking="start"
            return self.d.say("请选择起点。")
        if q in ("查看内部通路","展开通路","展开路径","展开"):
            return self.show(replace(self.f,details=True), "内部通路单独列出。可选择任一段核对来源。")
        if self.f.view=="route" and q in ("下一组","上一组","继续追踪","继续追踪路径","下一段","上一段","继续沿线查看"):
            step=-1 if q.startswith("上") else 1
            j=self.f.page+step
            if not 0<=j<self.d.view.get("sectionCount",0):
                return self.d.say("这一侧没有其他路径段。")
            return self.show(replace(self.f,key="",source=False,citation=0,page=j))
        if self.f.view=="generic" or self.f.source and q in ("下一条资料依据","上一条资料依据","下一条依据","上一条依据"):
            from .explore import navigate
            if answer:=navigate(self,q):
                return answer
        if m:=re.fullmatch(r"(?:查看|追踪|查|看)?从(.+?)(?:到|至)(.+?)(?:的)?(?:通路|路径|怎么走|经过哪里)?",q):
            keys=[]
            for name in m.groups():
                from .explore import matching
                matches=matching(self.g,name)
                if len(matches)!=1:
                    return self.d.say("请分别指出起点和终点，当前名称无法唯一定位。")
                keys.append(matches[0])
            return self.route(*keys)

    def match_part(self,q):
        # A mention inside an investigation, update, or operating-condition
        # question is not a request to select a similarly named card. Exact
        # navigation, including aliases, is handled before this fallback.
        if self.f.view in ("generic","route") and not self.instrument:
            return None
        if re.search("创建|新建|编辑|撤销|删除|增加|修改|添加|确认|改为|替换|提交|取消|保存|建立|导入|更换",q):
            return None
        options=self.d.view.get("selectable",[])
        lookup=re.sub(r"^(?:选择|定位|选中|看一下|查一下|看看|查看|帮我|麻烦|请|查|点|我想看)+","",q)
        lookup=re.sub(r"(?:的)?(?:属性|信息|来源|证据|原文|出处|依据|详情|位置|的参数)$","",lookup)
        matches=[x for x in options if words(x["title"])==lookup]
        if not matches and self.instrument:
            for word,alias in (("保险丝","熔断器"),("采样电阻","分流器"),("机械连接","机械联接"),("图像接口","视频接口")):
                if word in q:
                    return self.match_part(q.replace(word,alias))
            if re.fullmatch(r"(?:保护板的?)?(?:熔断器|分流器)(?:的?(?:额定电流|额定值|电流上限)(?:是多少|多少安|有多大)?)?",lookup):
                key=self.g.example(equipment.FUSE if "熔断器" in q else equipment.SHUNT)
                if key and not ("熔断器" in q and "分流器" in q):
                    return self.show(Focus("inside",key=key,source="来源" in q))
        if not matches:
            return None
        best=[x for x in matches if len(words(x["title"]))==max(len(words(y["title"])) for y in matches)]
        if len(best)==1:
            return self.show(replace(self.f,key=best[0]["id"],source=bool(re.search("来源|依据|出处",q))))
        return self.ask(best,"当前有多个匹配对象，请明确其中一项。")


def action_for(g,uid):
    return target(uid,g.title(uid),kind="part")
