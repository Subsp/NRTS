"""Selection-based preview on a host-authorized comparison. Never infer consent from navigation."""
from dataclasses import replace
import re

from ..kernel import Problem, require
from .equipment import project, link
from .state import Focus, action, finish, row, words
from .vocabulary import label


class Proposal:
    def __init__(self, desk, suggestions=None, *, undo=False):
        self.desk = desk
        self.d,self.g = desk.d,desk.g
        self.ref = self.d.config.get("comparison")
        require(self.ref and self.d.config["draft"],"library.read_only","comparison")
        self.missing = self.ref.missing(self.g.s)
        self.values = {}
        self.repeats = []
        self.incorrect = {}
        self.editing = None
        self.selected = set()
        self.result = None
        self.undo=undo
        if undo:
            require(suggestions is None,"merge.undo","cannot choose removals")
            self.d.discard()
            op=dict(kind="reference_revert",base=self.d.rev)
            receipt=self.d.lib.request(self.d.key,"library_preview",op)
            require(not receipt["saved"] and receipt["undo"] and receipt["reference"]==self.ref.hash
                    and set(receipt["chosen"])<=self.g.edges.keys(),"merge.undo","last batch")
            self.missing=receipt["chosen"]
            self.selected=set(self.missing)
            self.track(receipt)
        for uid in self.missing:
            e = self.ref.relations[uid]
            self.values[uid] = dict(id=uid, left=e["left"], right=e["right"])
        if undo:
            return
        # Suggestions can identify only admitted reference statements. Untrusted endpoints
        # must be explicitly corrected; the reference cannot silently replace them.
        for value in suggestions or ():
            key = value.get("id")
            if key not in self.values:
                if key in self.ref.relations and key in self.g.edges:
                    self.repeats.append(key)
                continue
            if any(value.get(k) not in self.g.ports for k in ("left","right")):
                raise Problem("merge.endpoint","unknown endpoint")
            self.values[key] = {k:value[k] for k in ("id","left","right")}
        self.review()

    def title(self,key):
        return label(self.ref.relations[key],self.g.instrument)

    def review(self):
        self.d.discard()
        self.result = None
        self.incorrect = {key:[k for k in ("left","right") if v[k]!=self.ref.relations[key][k]]
                          for key,v in self.values.items()}
        self.incorrect = {k:v for k,v in self.incorrect.items() if v}
        self.selected.difference_update(self.incorrect)
        if not self.missing:
            return
        # Validate a possible set on entry, and the exact selected subset after every change.
        eligible = self.selected or (set(self.missing)-set(self.incorrect))
        if not eligible:
            return
        values = [v for k,v in self.values.items() if k in eligible]
        op = dict(kind="reference_delta",base=self.d.rev,chosen=values)
        receipt = self.d.lib.request(self.d.key,"library_preview",op)
        require(not receipt["saved"] and receipt["chosen"]==[v["id"] for v in values]
                and receipt["reference"]==self.ref.hash,"merge.delta","preview")
        self.track(receipt)
        if not self.selected:
            # An unselected preview is visible but cannot be confirmed.
            self.d.discard()

    def track(self,receipt):
        self.result=receipt
        self.d.pending = dict(ticket=receipt["ticket"], service="comparison", keys=tuple(receipt["chosen"]),
                              rev=self.d.rev, channel=self.d.channel)

    def render(self, f):
        z = project(self.g, replace(f,source=False))
        z.update(rows=[], tools=[action("取消预览"),action("确认应用")], nav=[],
                 columns=["待建立关系","端点一","端点二","选择"], comparison=True,
                 canApply=bool(self.d.pending and self.selected and not self.editing), selectedCount=len(self.selected),
                 editing=bool(self.editing),duplicates=[self.title(uid) for uid in self.repeats])
        if self.undo:
            z.update(title="撤销上一次建立",undo=True,columns=["待撤销关系","端点一","端点二","当前状态"],
                     tools=[action("取消预览"),action("确认撤销")],canApply=bool(self.d.pending and not f.source))
            z["links"]=[e for e in z["links"] if e["id"] not in self.selected]
            # A transmission can be withdrawn while its physical interface stays.
            for e in z["links"]:
                if self.selected.intersection(e.get("directionSources",())):
                    e.update(direction=None,directionSources=[],
                             witnesses=[k for k in e["witnesses"] if k not in self.selected])
        slots = set(z["slots"].values())
        def owner(k):
            current = self.g.ports[k]["owner"]
            while current in self.g.nodes and current not in slots:
                current = self.g.nodes[current]["parent"]
            return current
        options = []
        for key,v in self.values.items():
            origin = self.ref.relations[key]
            a,b = v["left"],v["right"]
            role = "flow" if origin["metaclass"]=="FlowUsage" else "connection"
            name = self.title(key)
            status = ("端点需纠正" if key in self.incorrect else "已勾选" if key in self.selected else "未勾选")
            if self.undo:
                status="已建立 · 待撤销"
            e = link(self.g,dict(v, title=name, domain=self.g.ports[a]["domain"],
                    a=self.g.ports[a]["owner"], b=self.g.ports[b]["owner"],
                    drawA=owner(a), drawB=owner(b), endpoints=[a,b], candidate=True,
                    witnesses=[key], direction=[a,b] if role=="flow" and key not in self.incorrect else None,
                    directionSources=[key] if role=="flow" and key not in self.incorrect else [],
                    role=role, selected=key in self.selected, invalid=key in self.incorrect, status=status,
                    invalidEndpoints=[v[k] for k in self.incorrect.get(key,())],
                    endpointDomains=[self.g.ports[p]["domain"] for p in (a,b)]))
            e.update(toggle=("修正" if e["invalid"] else "取消勾选" if e["selected"] else "勾选")+name)
            if self.undo:
                e.update(toggle=None,removing=True)
            if e["drawA"] in slots and e["drawB"] in slots:
                z["links"].append(e)
            options.append(e)
            z["rows"].append(row(key,name,[name,e["sourceName"],e["targetName"],status],
                                 checked=e["selected"],invalid=e["invalid"],domain=e["domain"], toggle=e["toggle"]))
        z["legend"] = list(dict.fromkeys(e["domain"] for e in z["links"]))
        z["note"] = f"已勾选 {len(self.selected)} / {len(options)} · 待确认，尚未写入"
        if self.undo:
            z["note"]=f"将撤销上一批 {len(options)} 条 · 其他关系保留 · 尚未撤销"
        z["nav"] = [action(e["title"],e["say"],id=e["id"]) for e in options]
        finish(z,f,options)
        if self.editing:
            key, side = self.editing
            k = self.ref.relations[key][side]
            z["correction"] = dict(title=self.title(key),id=key,port=k,side=side,
                say="改接到"+self.g.part_port(k),owner=self.g.ports[k]["owner"])
            z["choices"].append(action(z["correction"]["say"]))
        if z["showSource"] and z["selection"]:
            key = z["selection"]["id"]
            src = self.ref.source(key)
            z["evidence"] = [dict(title="参考模型 · "+self.title(key),text=src["text"],origin=src,
                                  source=f'{src["file"]} · 第 {src["line"]} 行')]
        return z

    def cancel(self, message):
        self.d.discard()
        self.desk.proposal = None
        return self.desk.show(self.desk.prebuild or Focus("system"), message, remember=False)

    def send(self, text):
        q = words(text)
        key = self.desk.f.key
        if q in ("取消","放弃","撤销预览","取消预览","返回","不要写入","暂不应用","先不做","取消撤销","不撤销","保留原样"):
            return self.cancel("预览已取消，副本没有变化。")
        confirmations=("确认撤销","确认撤回","确认撤销这批关系","确认撤销上一次建立") if self.undo else (
            "确认应用","确认写入","应用已勾选的关系","确认","确认修改","确认建立")
        if q in confirmations:
            # Normalization for finding labels also erases question marks, quotes
            # and separators. It must never grant consent to a write.
            if not re.fullmatch("(?:"+"|".join(map(re.escape,confirmations))+")[。！!]?",text.strip()):
                return self.d.say("仍在预览，未写入。请直接说明是否要"+("撤销上一次建立。" if self.undo else "应用已选关系。"))
            if self.undo and self.d.view.get("showSource"):
                return self.d.say("请先收起来源，核对将撤销的整批关系后再确认。")
            if self.editing or not self.selected or not self.d.pending:
                return self.d.say("请先纠正端点并勾选要建立的关系。尚未写入。")
            d=self.d
            p=d.pending
            require(p["service"]=="comparison" and p["channel"]==d.channel and p["rev"]==d.rev and
                    set(p["keys"])==self.selected and p["ticket"]==self.result["ticket"] and
                    d.view.get("canApply") and set(x["id"] for x in d.view["rows"] if x["checked"])==self.selected,
                    "dialog.expired","preview changed")
            d.pending = None
            receipt = d.lib.request(d.key,"library_confirm",dict(ticket=p["ticket"]))
            require(receipt["saved"] and receipt["undo"]==self.undo and receipt["sha"]==self.result["sha"],"merge.delta","receipt")
            names = "、".join(self.title(k) for k in receipt["chosen"])
            d.approvals += 1
            d.refresh()
            d.welcome()
            d.view["receipt"] = dict(status="已撤销" if self.undo else "已应用",
                                    count=len(receipt["chosen"]),keys=receipt["chosen"])
            if self.undo:
                return d.say(f"已撤销上一批的{names}。其他关系未改变，可从历史修订中查看原记录。")
            d.view.setdefault("choices",[]).append(action("撤销刚才的建立"))
            return d.say(f"已在副本建立{names}。共 {len(receipt['chosen'])} 条，未勾选项没有写入。")
        keys = [k for k in self.values if words(self.title(k)) in q]
        if not self.undo and keys and q.startswith(("勾选","只选","选择","取消勾选","不选","拒绝","去掉","保留","去除","取消选择")):
            if any(k in self.incorrect for k in keys):
                return self.d.say("候选端点和参考资料不符。请先修正，或者跳过这条。")
            if q.startswith(("取消","不选","拒绝","去")):
                self.selected.difference_update(keys)
            elif q.startswith(("只选","保留")):
                self.selected=set(keys)
            else:
                self.selected.update(keys)
            self.editing=None
            self.review()
            return self.desk.show(self.desk.f.select(keys[-1]),"已更新选择，尚未应用。",remember=False)
        if len(keys)==1:
            key=keys[0]
        if key in self.incorrect and q.startswith(("修正","纠正","修改端点","点错","更正")):
            self.editing=(key,self.incorrect[key][0])
            return self.desk.show(self.desk.f.select(key),"请核对资料指向的端口，确认要改接的位置。",remember=False)
        if self.editing and q.startswith(("改接","改成","改为","接到","选择端点")):
            key,side=self.editing
            correct=self.ref.relations[key][side]
            if not any(q==v+words(self.g.part_port(correct)).replace("的","") for v in ("改接到","改成","改为","接到","选择端点")):
                return self.d.say("这个端点缺乏当前参考关系的支持。没有更改候选。")
            self.values[key][side]=correct
            self.editing=None
            self.review()
            return self.desk.show(self.desk.f.select(key),"已按参考资料修正预览。请重新核对并勾选，尚未写入。",remember=False)
        if q=="收起来源":
            return self.desk.show(replace(self.desk.f,source=False),remember=False)
        if key in self.values and ("来源" in q or "依据" in q or q.startswith("定位")):
            return self.desk.show(replace(self.desk.f,key=key,source="来源" in q or "依据" in q),remember=False)
        if self.undo:
            return self.d.say("这里只能撤销刚才建立的整批关系。可以核对来源、确认撤销或取消预览。")
        return self.d.say("正在预览。可告诉我勾选哪些关系、纠正端点、确认应用或取消预览。")
