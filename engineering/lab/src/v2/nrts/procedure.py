"""Extract explicit event, guard and action statements from scoped local procedures.

No path or script is supplied by the browser. The editable projection is decoded from
the compiler's graph. Only source statements re-read under the same grant earn a link.
"""
from collections import defaultdict
import json
import re

from . import native, refresh, state_machine
from .kernel import digest, packed, require, Problem
from .store import record_issue, review_digest, subject_stamp

FILE = "Procedure.sysml"
PKG = "运行流程"
EXTENSIONS = (".txt",".md",".pdf",".pptx",".docx",".csv",".xlsx")
IDENT = r"[\w\-\u00b7]{1,32}"
FIELDS = ("source","event","target","guard","action")
ROLE = "procedure"
VALUE = {"是":True,"否":False,"真":True,"假":False,"满足":True,"不满足":False,
         "true":True,"false":False,"未知":None,"unknown":None,"待定":None}
EXPLICIT = re.compile(
    rf"(?:从|在|当处于|处于)?(?P<source>{IDENT}?)(?:状态下|状态|时)?[，, ]*(?:收到|接到|遇到|发生)"
    rf"(?P<event>{IDENT}?)(?:事件|信号|指令)?(?:后|时)?[，, ]*(?:若(?P<guard>{IDENT}?)(?:则|[，, ]+))?"
    rf"(?:执行(?P<action>{IDENT}?)[，, ]*(?:并|后)?[，, ]*)?(?:进入|切换到|转到|转为|返回)"
    rf"(?P<target>{IDENT}?)(?:状态)?")
ARROW = re.compile(rf"(?P<source>{IDENT})\s*--\s*(?P<event>{IDENT})\s*"
                   rf"(?:\[(?P<guard>{IDENT})\]\s*)?(?:/\s*(?P<action>{IDENT}?)\s*)?-->\s*(?P<target>{IDENT})")


def _valid(name):
    return isinstance(name,str) and re.fullmatch(IDENT,name) and name not in ("信号","动作","条件")


def _edge(data):
    return {k:data.get(k) or "" for k in FIELDS}


def _parse(text, table):
    if table:
        row=json.loads(text)
        if not isinstance(row,dict):
            return None
        def get(key,cn):
            return str(row.get(key,row.get(cn,"")) or "").strip()
        if not (("event" in row or "事件" in row) and ("source" in row or "起始状态" in row)):
            return None
        edge=dict(source=get("source","起始状态"),event=get("event","事件"),target=get("target","目标状态"),
                  guard=get("guard","条件"),action=get("action","动作"))
        return dict(edge=edge,name=get("process","流程"),initial=get("initial","初始状态"))
    s=text.strip().lstrip("#-＊* ").strip().rstrip("；;。.")
    if not s:
        return {}
    header=re.fullmatch(r"(流程(?:名称)?|初始(?:状态)?|状态|条件)\s*(?:[:：]|为|是)\s*(.*)",s)
    if header:
        a,b=header.groups()
        if a=="条件":
            m=re.fullmatch(rf"({IDENT})\s*(?:=|为|是)\s*(\w+)",b)
            return dict(guard=(m[1],VALUE[m[2].lower()])) if m and m[2].lower() in VALUE else None
        return {("name" if a.startswith("流程") else "initial" if a.startswith("初始") else "state"):b}
    m=ARROW.fullmatch(s)
    if not m:
        # A negation, alternative, second operation or counterfactual needs analysis, not a guessed state.
        if re.search(r"如果|假如|否则|或者|可能|暂不|不可|不应|禁止|未(?:能)?收到|没(?:有)?收到|"
                     r"不(?:接到|接收|允许|执行|进入|转到|转为)|(?:或|且|再|同时)(?:执行|进入|转到|转为)|"
                     r"另一个|不再|非预期|不得|未接到|不发生",s):
            return None
        m=EXPLICIT.fullmatch(s)
        if m and any(re.search("收到|接到|转到|执行|进入|转为|发生|切换到|或|若|则",name)
                     for name in m.groupdict().values() if name):
            return None
    return dict(edge=_edge(m.groupdict())) if m else None


def _records(lib,key,w,state,docs):
    require(isinstance(docs,list) and len(docs)<=6 and all(isinstance(k,str) for k in docs)
            and len(set(docs))==len(docs),"procedure.sources","up to six distinct documents")
    count=0
    for doc in docs:
        b=state["bindings"].get(doc)
        require(b and b.get("snapshot") and b["ext"] in EXTENSIONS,"procedure.source",doc)
        refresh.read(lib,key,state,doc)
        from .documents import require_word_scope
        require_word_scope(state,doc)
        count+=state["sources"][doc]["count"]
        require(count<=4096,"procedure.budget","4096 source records")
        for n,row in enumerate(w.source_rows(state["sources"][doc])):
            table=b["ext"] in (".csv",".xlsx")
            for line in [row["text"]] if table else row["text"].splitlines():
                if not line.strip():
                    continue
                yield line,table,dict(doc=doc,index=n,locator=row["locator"],quote=line.strip())


def extract(records):
    names,initials,states,guard_values,edges=({} for _ in range(5))
    origin=defaultdict(list)
    problems=[]
    ignored=0
    def problem(reason,pin):
        problems.append(dict(reason=reason,**pin))
    for line,table,pin in records:
        data=_parse(line,table) if len(line)<=900 else None
        if data is None:
            if table or re.search("收到|接到|初始|执行|进入|转到|-->|事件|条件|状态|流程",line):
                problem("unparsed",pin)
            else:
                ignored+=1
            continue
        if any(not _valid(data[k]) for k in ("name","initial","state") if k in data and (data[k] or not table)):
            problem("identifier",pin)
            continue
        if e:=data.get("edge"):
            if not all(_valid(e[k]) for k in FIELDS if e[k] or k in FIELDS[:3]):
                problem("transition",pin)
                continue
        for field,bag in (("name",names),("initial",initials),("state",states)):
            if name:=data.get(field):
                bag[name]=None
                origin[field,name].append(pin)
                if field=="initial":
                    states[name]=None
                    origin["state",name].append(pin)
        if "guard" in data:
            g,value=data["guard"]
            guard_values.setdefault(g,set()).add(value)
            origin["guard",g].append(pin)
        if e:=data.get("edge"):
            pair=(e["source"],e["event"])
            edges.setdefault(pair,{})[packed(e)]=e
            origin["edge",packed(e)].append(pin)
            for field in ("source","target"):
                states[e[field]]=None
                origin["state",e[field]].append(pin)
            if e["guard"]:
                guard_values.setdefault(e["guard"],set())
    accepted=[]
    for choices in edges.values():
        if len(choices)==1:
            accepted.append(next(iter(choices.values())))
        else:
            for h in choices:
                for pin in origin.pop(("edge",h)):
                    problem("competing_transition",pin)
    guards=[]
    for name,values in sorted(guard_values.items()):
        if len(values)>1:
            for pin in origin.pop(("guard",name)):
                problem("guard_disagreement",pin)
        guards.append(dict(name=name,value=next(iter(values)) if len(values)==1 else None))
    for kind,labels in (("name",names),("initial",initials)):
        if len(labels)>1:
            for label in labels:
                for pin in origin.pop((kind,label)):
                    problem("conflicting_"+kind,pin)
    flow=dict(name=next(iter(names)) if len(names)==1 else "",
              initial=next(iter(initials)) if len(initials)==1 else "",states=list(states),
              edges=accepted,guards=guards)
    require(len(states)<=64 and len(edges)<=96 and len(guards)<=32 and len(problems)<=180,
            "procedure.budget","narrow source scope")
    return flow,origin,problems,ignored


def validate(flow):
    require(isinstance(flow,dict) and set(flow)=={"name","initial","states","edges","guards"}
            and _valid(flow["name"]),"procedure.name","name")
    for key,cap in (("states",64),("edges",96),("guards",32)):
        require(isinstance(flow[key],list) and len(flow[key])<=cap,"procedure.budget",key)
    states=flow["states"]
    require(states and all(_valid(s) for s in states) and len(set(states))==len(states),
            "procedure.states","distinct states")
    require(flow["initial"] in states,"procedure.initial","initial state required")
    guards=set()
    for g in flow["guards"]:
        require(isinstance(g,dict) and set(g)=={"name","value"} and _valid(g["name"])
                and g["name"] not in guards and re.fullmatch(r"\w+",g["name"])
                and (type(g["value"]) is bool or g["value"] is None),"procedure.guard","unique boolean guard")
        guards.add(g["name"])
    seen=set()
    for i,e in enumerate(flow["edges"]):
        require(isinstance(e,dict) and set(e)==set(FIELDS) and all(_valid(e[k]) or k in FIELDS[3:] and e[k]==""
                for k in FIELDS),"procedure.edge",i+1)
        require(e["source"] in states and e["target"] in states,"procedure.endpoint",i+1)
        require(not e["guard"] or e["guard"] in guards,"procedure.unknown_guard",i+1)
        k=e["source"],e["event"]
        require(k not in seen,"procedure.competition",i+1)
        seen.add(k)
    reachable={flow["initial"]}
    for _ in states:
        reachable.update(e["target"] for e in flow["edges"] if e["source"] in reachable)
    return sorted(set(states)-reachable)


def transition(e):
    return e["source"]+" 收到 "+e["event"]


def render(flow):
    validate(flow)
    text=["package '"+PKG+"' {"]
    for field,group,kind in (("event","信号","item def"),("action","动作","action def")):
        text.append(f"    package '{group}' {{")
        for name in sorted({e[field] for e in flow["edges"] if e[field]}):
            text.append(f"        {kind} '{name}';")
        text.append("    }")
    text.append("    package '条件' {")
    for g in flow["guards"]:
        value="" if g["value"] is None else " = "+str(g["value"]).lower()
        text.append(f"        attribute '{g['name']}' : ScalarValues::Boolean{value};")
    text.extend(["    }",f"    state def '{flow['name']}' {{",f"        entry; then '{flow['initial']}';"])
    for state in flow["states"]:
        text.append(f"        state '{state}';")
    for e in flow["edges"]:
        guard=f" if '条件'::'{e['guard']}'" if e["guard"] else ""
        action=f" do action : '动作'::'{e['action']}'" if e["action"] else ""
        text.append(f"        transition '{transition(e)}' first '{e['source']}' accept '信号'::'{e['event']}'"
                    +guard+action+f" then '{e['target']}';")
    return "\n".join([*text,"    }","}",""])


def decode(folder,files,rows,items,origins):
    """Recover the form from the compiled machine and prove it renders to the exact managed file."""
    g=state_machine.Machine(rows,items,origins)
    candidates=[e["path"] for e in items.values() if e["file"]==FILE and e["metaclass"]=="StateDefinition"]
    require(len(candidates)==1,"procedure.structure","one controlled state definition")
    graph=g.decode(candidates[0])
    def last(name):
        return name.split("::")[-1] if isinstance(name,str) else ""
    raw=files[FILE]
    guards=[]
    for line in raw.splitlines():
        if m:=re.fullmatch(r"\s*attribute '(\w+)' : ScalarValues::Boolean(?: = (true|false))?;",line):
            guards.append(dict(name=m[1],value=VALUE.get(m[2])))
    flow=dict(name=last(graph["definition"]),initial=last(graph["initial"]),
              states=[last(s) for s in graph["states"]],guards=guards,
              edges=[{field:last(e.get(field)) for field in FIELDS} for e in graph["transitions"]])
    require(render(flow)==raw,"procedure.structure","unknown declaration in managed file")
    state_machine._guards(folder,files,graph["transitions"])
    expected={v["name"]:v["value"] for v in flow["guards"]}
    for t in graph["transitions"]:
        require(t["enabled"] is expected.get(last(t["guard"]),True),"procedure.guard_eval",t["path"])
    return flow


def load(state):
    if FILE not in state.get("native",{}):
        return None
    _owner(state)
    result={}
    def inspect(*args):
        result.update(decode(*args))
    native.check_state(state,inspect_graph=inspect)
    return result


def _owner(state):
    entry=state.get("procedure",{})
    raw=state.get("native",{}).get(FILE)
    if entry or raw is not None:
        require(raw is not None and digest(raw.encode())==entry.get("hash"),"procedure.foreign",FILE)
    return entry


def input_rows(lib,key,w,state,docs):
    require(type(docs) is list and len(docs)<=1,"procedure.scope","select one authoritative process")
    if docs:
        return extract(_records(lib,key,w,state,docs))
    return None,{},[],0


def _summary(problems):
    return [dict(reason=item["reason"],index=item.get("index"),locator=item.get("locator")) for item in problems]


def read(lib,key,args):
    require(lib.projects[key].get("behavior"),"procedure.disabled",FILE)
    w=lib.workspace(key)
    rev,state=w.read()
    require(type(args.get("base")) is int and args["base"]==rev,"edit.conflict",rev)
    if set(args)=={"base"}:
        entry=_owner(state)
        documents=[k for k,b in state["bindings"].items() if b.get("snapshot") and b["ext"] in EXTENSIONS
                   and (b.get("inboxPath") or k in lib.sources)]
        return dict(revision=rev,flow=load(state),docs=entry.get("docs",[]),candidates=documents)
    if set(args)=={"base","docs"}:
        flow,_,problems,ignored=input_rows(lib,key,w,state,args["docs"])
        require(flow is not None,"procedure.source","select a process")
    else:
        require(set(args)=={"base","text"} and isinstance(args["text"],str)
                and 0<len(args["text"])<=10000,"procedure.input","process text")
        flow,_,problems,ignored=extract((s,False,dict(index=i)) for i,s in enumerate(args["text"].splitlines()))
    require(w.read()[0]==rev,"edit.conflict",rev)
    return dict(revision=rev,flow=flow,problems=_summary(problems),ignored=ignored,
                manual="text" in args)


def _support(flow,source,origins):
    if not source:
        return [],[]
    name=PKG+"::"+flow["name"]
    supported=[]
    deviations=[]
    def bind(path,field,pin):
        supported.append((path,field,pin))
    guards={g["name"]:g["value"] for g in source["guards"]}
    for (kind,value),pins in origins.items():
        for pin in pins:
            if source["name"]!=flow["name"]:
                deviations.append(pin)
            elif kind=="name":
                bind(name,"name",pin)
            elif kind=="initial" and flow["initial"]==value:
                bind(name,"initial",pin)
            elif kind=="state" and value in flow["states"]:
                bind(name+"::"+value,"state",pin)
            elif kind=="guard" and dict(name=value,value=guards[value]) in flow["guards"]:
                bind(PKG+"::条件::"+value,"guard",pin)
            elif kind=="edge" and json.loads(value) in flow["edges"]:
                edge=json.loads(value)
                bind(name+"::"+transition(edge),"edge",pin)
                bind(PKG+"::信号::"+edge["event"],"event",pin)
                if edge["action"]:
                    bind(PKG+"::动作::"+edge["action"],"action",pin)
            else:
                deviations.append(pin)
    return supported,deviations


class _Projection:
    """Only the current projection's links can be replaced. Other source evidence stays protected."""
    def __init__(self,lib,key,w,state,docs,flow):
        validate(flow)
        self.lib,self.key,self.w=lib,key,w
        previous=_owner(state)
        require(not previous.get("docs") or docs==previous["docs"],
                "procedure.scope","cannot unlink or swap an approved process")
        source,origins,problems,self.ignored=input_rows(lib,key,w,state,docs)
        if source:
            require(source["name"] and source["name"]==flow["name"] and source["initial"]
                    and not any(p["reason"] in ("conflicting_name","conflicting_initial") for p in problems),
                    "procedure.identity","one named process and explicit initial state required")
        self.flow,self.docs=flow,docs
        self.text=render(flow)
        self.links,deviations=_support(flow,source,origins)
        self.problems=problems+[dict(reason="manual_departure",**pin) for pin in deviations]
        self.hashes={k:state["bindings"][k]["sha256"] for k in docs}
        self.signature=digest(packed([self.text,self.hashes,self.links,self.problems]).encode())
        self.request=dict(procedure=self.signature)
        self.links_count=0

    def stage(self,w,state):
        require(w.path==self.w.path and _Projection(self.lib,self.key,w,state,self.docs,self.flow).signature==self.signature,
                "procedure.stale","re-read the process")
        for doc in self.docs:
            b=state["bindings"][doc]
            keep=[]
            for link in b["links"]:
                if link.get("origin")!=ROLE:
                    keep.append(link)
                    continue
                require(state["items"].get(link["id"],{}).get("file")==FILE
                        and subject_stamp(state["items"],link["id"])==link["subject"],
                        "procedure.binding",link["id"])
            b["links"]=keep
        for key,issue in list(state["issues"].items()):
            if issue["kind"]=="procedure.review" and issue["source"] in self.docs and issue["detail"].get("file")==FILE:
                # Replaced one for one if unresolved, preserving the previous revision for comparison.
                del state["issues"][key]

    def inspect(self,*args):
        require(decode(*args)==self.flow,"procedure.projection","round-trip mismatch")

    def finish(self,state,checks,preview):
        require(state["native"][FILE]==self.text,"procedure.projection","file")
        by_path={e["path"]:uid for uid,e in state["items"].items() if e["file"]==FILE}
        state["procedure"]=dict(hash=digest(self.text.encode()),docs=self.docs,hashes=self.hashes)
        seen=set()
        for path,field,pin in self.links:
            uid=by_path[path]
            k=(uid,pin["doc"],pin["index"],field,pin["quote"])
            if k in seen:
                continue
            seen.add(k)
            link=dict(origin=ROLE,field=field,id=uid,subject=subject_stamp(state["items"],uid),
                      status="quoted_not_verified",index=pin["index"],locator=pin["locator"],quote=pin["quote"])
            state["bindings"][pin["doc"]]["links"].append(link)
        for p in self.problems:
            record_issue(state,"procedure.review",p["doc"],[by_path[PKG+"::"+self.flow["name"]]],
                         dict(file=FILE,reason=p["reason"],locator=p["locator"],index=p["index"],
                              hash=digest(p["quote"].encode()),snapshot=self.hashes[p["doc"]]))
        self.links_count=len(seen)
        if not preview:
            require(not checks["evidenceImpact"]["requiresReview"],"procedure.evidence","unrelated links invalidated")


def run(lib,key,w,job,preview):
    require(lib.projects[key].get("behavior"),"procedure.disabled",FILE)
    base,state=w.read()
    require(type(job["base"]) is int and base==job["base"],"edit.conflict",base)
    prepared=_Projection(lib,key,w,state,job["docs"],job["flow"])
    require(preview or job.get("sha")==prepared.signature,"procedure.stale","preview again")
    old=state.get("native",{}).get(FILE)
    r=native.patch(w,base,[dict(file=FILE,text=prepared.text,sha256=digest(old.encode()) if old is not None else None)],
                   "Compile and check behavior",preview=preview,procedure=prepared,inspect_graph=prepared.inspect,
                   expected_review=None if preview else job["review"])
    if preview:
        for doc in prepared.docs:
            refresh.read(lib,key,state,doc)
    checks=r["checks"]
    eligible=not (checks["verification"]["violated"] or checks["routeChanges"]
                  or checks["evidenceImpact"]["requiresReview"] or r["truncated"])
    require(preview or eligible,"procedure.blocked","no complete preview")
    return dict(sha=prepared.signature,revision=r["revision"],saved=r["saved"],eligible=eligible,diff=r["diff"],
                citations=prepared.links_count,
                sourceRecords=len({(pin["doc"],pin["index"]) for _,_,pin in prepared.links}),
                issues=r["issues"],problems=_summary(prepared.problems),
                ignored=prepared.ignored,review=review_digest(checks,r["issues"]),unreachable=validate(prepared.flow),
                machine=PKG+"::"+prepared.flow["name"],verification=checks["verification"])
