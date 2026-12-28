"""A pending behavior model and its citations share the same dialog, revision and compiler ticket."""
import re

from .. import procedure,refresh
from ..kernel import packed,require
from . import analysis
from .flow_input import PROBLEMS
from .readings import location
from .scenes import cards,edge,node,scene

VALUE={True:"真",False:"假",None:"未知"}
SOURCE=re.compile(r"出处|来源|依据|原文|原件|哪一行|引用|证据|哪来的|哪里写")
RULE=re.compile(r"(?:第\s*([一二三四五六七八九十两0-9]{1,3})\s*(?:个|项|行|条))")
BACK=re.compile(r"^(?:请|帮我)?(?:返回|回到|回去看|查看|重看|再看|看一下)(?:这次|刚才的|本次|流程|行为|状态机)*(?:预览|提议|流程图|状态图|状态机|迁移图|变动|修改|变更)$")


def stopped_paths(r):
    """Separate candidate event matches from the paths that explain this stop."""
    allowed={"undecided":None,"guard_false":False,"ambiguous":True,"limit":True}
    status=r["status"]
    if status in ("stable","unhandled"):
        return set()
    matches=set(r["candidates"])
    return {e["path"] for e in r["transitions"] if e["path"] in matches and
            (status not in allowed or e["enabled"] is allowed[status])}


def replay_page(r,groups):
    """Pick one consistent first page for the agent, browser and return navigation."""
    stops=stopped_paths(r)
    recent=r["trace"][-1]["path"] if r["trace"] else None
    def priority(i):
        paths={r["transitions"][idx]["path"] for idx in groups[i][1]}
        return len(paths & stops),recent in paths
    return max((i for i,(states,_) in enumerate(groups) if r["current"] in states),key=priority)


def _groups(flow,cap):
    groups=[]
    states=set()
    used=set()
    rows=[]
    for i,e in enumerate(flow["edges"]):
        pair={e["source"],e["target"]}
        if rows and (len(rows)>=cap or len(states|pair)>cap):
            groups.append((states,rows))
            states=set()
            rows=[]
        states.update(pair)
        used.update(pair)
        rows.append(i)
    for name in flow["states"]:
        if name in used:
            continue
        if len(states)>=cap:
            groups.append((states,rows))
            states=set()
            rows=[]
        states.add(name)
    if states:
        groups.append((states,rows))
    # An unused declaration is still a change in the executable model. Never
    # count a transition page as having shown an independent condition.
    guard_names={e.get("guard") for e in flow["edges"]}
    extra=[i for i,g in enumerate(flow.get("guards",[])) if g["name"] not in guard_names]
    for i in range(0,len(extra),cap):
        groups.append((None,extra[i:i+cap]))
    return groups


def _deltas(old,f):
    """Compare the compiler's identity (source, event). Never infer a rename by similarity."""
    if not old:
        return []
    rows=[]
    def row(kind,name,before,after):
        if before==after:
            return
        subject=kind+"“"+name+"”"
        verb="新增" if before is None else "移除" if after is None else "修改"
        label=(subject+" "+before+" → "+after if verb=="修改" else
               verb+subject+(" "+(before or after) if kind!="状态" else ""))
        rows.append(dict(kind=kind,name=name,verb=verb,before=before,after=after,label=label))
    def union(left,right):
        return dict.fromkeys([*left,*right])
    def detail(e,other):
        fields=(("target","到",""),("guard","条件","无条件"),("action","动作","无动作"))
        return " · ".join((prefix+" "+e[k] if e[k] else blank) for k,prefix,blank in fields
                          if other is None or other[k]!=e[k])
    left,right=({(e["source"],e["event"]):e for e in flow["edges"]} for flow in (old,f))
    for k in union(left,right):
        a,b=left.get(k),right.get(k)
        if a!=b:
            row("迁移"," · ".join(k),detail(a,b) if a else None,detail(b,a) if b else None)
    for k in union(old["states"],f["states"]):
        row("状态",k,"存在" if k in old["states"] else None,"存在" if k in f["states"] else None)
    a,b=({g["name"]:VALUE[g["value"]] for g in x["guards"]} for x in (old,f))
    for k in union(a,b):
        row("条件",k,a.get(k),b.get(k))
    # An order-only revision must not present as an unchanged model.
    keys=lambda seq:[k for k in seq if k in left and k in right]
    if keys(left)!=keys(right):
        for i,k in enumerate(keys(left)):
            j=keys(right).index(k)
            if i!=j:
                row("迁移顺序"," · ".join(k),str(list(left).index(k)+1),str(list(right).index(k)+1))
    return rows


def _pages(flow,limit,delta):
    """Keep the diagram and its changes together, with explicit pages for removed content."""
    groups=_groups(flow,min(limit,5))
    cap=min(limit,4)
    # The first graph has a global comparison. Additional comparison pages
    # never substitute for a real graph group or an unused declaration.
    return [(names,indices,delta[:cap] if i==0 else []) for i,(names,indices) in enumerate(groups)]+[
        (set(),[],delta[i:i+cap]) for i in range(cap,len(delta),cap)]


def _meta(d,r,mode):
    results=r["result"]
    f=r["job"]["flow"]
    delta=r["groups"][r["group"]][2] if mode=="graph" else []
    return dict(mode=mode,position=r["group"]+1,groups=len(r["groups"]),initial=f["initial"],
                unseen=len(r["groups"])-len(r["shown"]),states=len(f["states"]),edges=len(f["edges"]),
                problems=len(results["problems"]),citations=results["citations"],ignored=results["ignored"],
                records=results["sourceRecords"],
                unknown=sum(g["value"] is None for g in f["guards"]),
                unreachable=len(results["unreachable"]),
                unused=sum(len(index) for names,index,_ in r["groups"] if names is None),
                changes=[x["label"] for x in delta],difference=delta,changeCount=len(r["delta"]),
                manual=not r["job"]["docs"],eligible=bool(d.pending),
                nextUnseen=next((i+1 for i in range(len(r["groups"])) if i not in r["shown"]),None))


def _guard(flow,e):
    return next((g["value"] for g in flow["guards"] if g["name"]==e["guard"]),None) if e["guard"] else True


def start(d,job,result,message):
    r=d.review
    f=job["flow"]
    delta=_deltas(d.behavior.original,f)
    groups=_pages(f,d.limit,delta)
    r.update(flowReview=True,groups=groups,shown=set(),group=0,message=message,delta=delta)
    return display(d,0)


def display(d,pos,prefix=""):
    r=d.review
    if not 0<=pos<len(r["groups"]):
        return d.say("没有更多迁移组，仍是同一份预览。")
    r.update(group=pos,mode="graph")
    r["shown"].add(pos)
    f=r["job"]["flow"]
    names,indices,delta=r["groups"][pos]
    meta=_meta(d,r,"graph")
    if names==set():
        rows=[node(str(i),x["name"],x["verb"]+x["kind"],tag=x["verb"]) for i,x in enumerate(delta)]
        d.view=cards("其他变动 · "+f["name"],rows,note="下方逐项对照。确认范围仍为整份提议。")
        meta["deltaPage"]=True
        d.view["flowReview"]=meta
        return _explain(d,r,meta,prefix)
    if names is None:
        rows=[]
        for i in indices:
            g=f["guards"][i]
            rows.append(node(str(i),g["name"],"当前为"+VALUE[g["value"]],tag="尚未用于迁移",
                             tone="undecided" if g["value"] is None else ""))
        d.view=cards("尚未用于迁移的条件",rows,note="这些条件对当前迁移不生效。")
        meta["unusedPage"]=True
        d.view["flowReview"]=meta
        return _explain(d,r,meta,prefix+"这些条件尚未用于迁移。")
    nodes=[]
    for i,name in enumerate(f["states"]):
        if name in names:
            initial=name==f["initial"]
            unreachable=name in r["result"]["unreachable"]
            n=node(name,name,"初始" if initial else "缺少路径" if unreachable else "状态","state",focus=initial,
                   tone="undecided" if unreachable else "")
            n["order"]=i
            nodes.append(n)
    links=[]
    for i in indices:
        e=f["edges"][i]
        value=_guard(f,e)
        a=edge(e["source"],e["target"],"flow",e["event"],tone="undecided" if value is None else "disabled" if not value else "")
        a.update(id="transition-"+str(i),inquiry=f"查看第{i+1}条迁移的依据",ordinal=i+1,
                 condition=e["guard"]+" · "+VALUE[value] if e["guard"] else "无条件",action=e["action"])
        links.append(a)
    note="来自本次描述，不计作文献依据" if meta["manual"] else "可按事件核对原文，人工改动另行标明"
    d.view=scene("状态与迁移 · "+f["name"],nodes,links,note=note,omitted=meta["edges"]-len(links))
    d.view.update(stateMachine=True,flowReview=meta)
    return _explain(d,r,meta,prefix)


def _explain(d,r,meta,prefix):
    text=r["message"]
    if d.pending:
        text=text.split("还没写入。")[0]
        if meta["unseen"]:
            text+=f"还有 {meta['unseen']} 组未展示。可以继续看。尚未执行。"
        else:
            text+="还没写入。要按这份提议执行吗？"
    return d.say(prefix+text)


def unshown(d):
    if d.pending and d.review and d.review.get("flowReview"):
        r=d.review
        if missing:=sorted(set(range(len(r["groups"])))-r["shown"]):
            return display(d,missing[0],"还有未展示的模型内容，本次没有执行。")


def problems(d,pos=0):
    r=d.review
    pending=r["result"]["problems"]
    if not pending:
        return d.say("这份预览没有列出的待查项。仍需核对条件和实际适用性。")
    if not 0<=pos<len(pending):
        return d.say("没有更多待查项。")
    r.update(mode="problems",problem_offset=pos)
    rows=[node(str(i),PROBLEMS.get(p["reason"],"尚待核实"),location(p.get("locator") or {}) or "无文献原行",
               tag=f"第 {i+1} 项",tone="warning") for i,p in enumerate(pending)]
    d.view=cards("流程待查",rows,offset=pos,limit=min(4,d.limit),note="待查描述不作为已确认的迁移。")
    d.view["flowReview"]=_meta(d,r,"problems")
    return d.say(f"共有 {len(rows)} 项待查。可以按序号查看原文，或说“返回提议”。")


def _subject(q):
    # Keep the entire name. “再次启动” must not be cited as “启动”.
    s=re.sub(r"\s+","",q)
    s=re.sub(r"^(?:麻烦|请你|请)?(?:帮我|给我)?(?:查一下|看一下|看下|查看|看看|查询|核对|找出|解释|说说|说明|展开|看)?","",s)
    s=re.sub(r"(?:的|是|在|从)?(?:"+SOURCE.pattern+r")(?:在哪(?:里)?|是什么|是哪(?:一)?行|呢|吗)?$","",s)
    return RULE.sub("",s).strip("‘’“”\"'「」")


def _edge_subjects(e):
    a,b=e["source"],e["event"]
    core={b,a+"收到"+b,"从"+a+"收到"+b}
    labels={word+end for word in core for end in ("","事件","迁移","的迁移","信号")}
    labels.update(word+b for word in ("迁移","事件","迁移事件"))
    if action:=e["action"]:
        labels.update((action+"动作","动作"+action,"执行"+action+"的迁移"))
    return labels


def _scope_target(f,current,q):
    from .turns import number
    matches=list(RULE.finditer(q))
    if len(matches)>1 or (matches and matches[0][0].endswith("行")):
        return None,"请一次指定一项，迁移序号和文档原行不能混用。"
    term=_subject(q)
    which=number(matches[0][1])-1 if matches else None
    if "条件" in term and "迁移" not in term:
        generic=bool(re.fullmatch(r"(?:这个|当前|该)?条件(?:值)?",term))
        found=[g for g in f["guards"] if generic or term in (
                 "条件"+g["name"],g["name"]+"条件",g["name"]+"的条件",g["name"]+"条件值")]
        if which is not None or len(found)!=1:
            return None,"请明确要核对哪个条件。"
        return ("guard",found[0]),""
    if (("待查" in term or current=="problems" and term in ("","问题","待查项"))
            and re.fullmatch(r"(?:流程)?(?:待查)?(?:项|记录|问题|描述)?",term)):
        return ("problem",which),""
    if which is not None:
        return ("index",which),""
    if re.fullmatch(r"(?:这条|刚才|上次|最近|最后)(?:的)?(?:这条|一条)?(?:迁移|事件|动作)?",term):
        return ("last",None),""
    return ("name",term),""


def _sources(d,f,docs,q,*,pending):
    r=d.review if pending else None
    if not docs:
        return d.say("这份流程来自用户描述，没有可作为文献依据的原行。")
    current=r["mode"] if pending else ""
    if d.view.get("quote"):
        if pending and r["mode"]=="quote":
            display(d,r["group"])
        elif not pending:
            d.view=d.behavior.last_chart or cards("行为依据",[])
    d.proofs=[]
    d.original=""
    source,origins,issues,_=procedure.input_rows(d.lib,d.key,d.w,d.state,docs)
    require(source and source["name"]==f["name"],"procedure.identity","scope")
    target,error=_scope_target(f,current,q)
    if error:
        return d.say(error)
    kind,x=target
    pins=[]
    unresolved=False
    if kind=="problem":
        if not pending:
            return d.say("回放时没有待查列表，未引用迁移原文。")
        problems=r["result"]["problems"]
        x=x if x is not None else 0 if len(problems)==1 else -1
        if not 0<=x<len(problems):
            return d.say("请说明要核对第几项待查记录。")
        issue=problems[x]
        _,departures=procedure._support(f,source,origins)
        rows=issues+[dict(p,reason="manual_departure") for p in departures]
        require(procedure._summary(rows)==problems,"source.stale","problem changed")
        pins=[rows[x]]
        title=PROBLEMS.get(issue["reason"],"待查")
        detail="原文与人工改动不同。" if issue["reason"]=="manual_departure" else "该项未作为已证实的迁移。"
        unresolved=True
    elif kind=="guard":
        g=x
        if g in source["guards"]:
            pins=origins.get(("guard",g["name"]),[])
        title=g["name"]+" · "+VALUE[g["value"]]
    else:
        edges=f["edges"]
        if kind!="index":
            if kind=="last":
                if pending or not d.sim or not d.sim["trace"]:
                    return d.say("当前没有可唯一核对的最近回放迁移。")
                path=d.sim["trace"][-1]["path"]
                found=[i for i,e in enumerate(edges) if procedure.PKG+"::"+f["name"]+"::"+procedure.transition(e)==path]
            else:
                found=[i for i,e in enumerate(edges) if x in _edge_subjects(e)]
            if len(found)!=1:
                return d.say("请指定事件名或迁移序号，避免把别的迁移当作依据。")
            x=found[0]
        if not 0<=x<len(edges):
            return d.say("没有这条迁移。请按图中事件名或迁移序号核对。")
        if not pending and kind=="index":
            live=d.sim["transitions"]
            if x>=len(live):
                return d.say("当前回放没有这条迁移。")
            selected=[i for i,e in enumerate(edges) if procedure.PKG+"::"+f["name"]+"::"+procedure.transition(e)==live[x]["path"]]
            if len(selected)!=1:
                return d.say("不能把当前回放中的迁移唯一定位到原件。")
            x=selected[0]
        e=edges[x]
        if kind=="index" and _subject(q) not in {"","迁移","事件","流程迁移"}|_edge_subjects(e):
            return d.say("事件名和序号不一致，没有选用其他迁移的证据。")
        title=procedure.transition(e)+" → "+e["target"]
        if e in source["edges"]:
            pins=origins.get(("edge",packed(e)),[])
    if not pins:
        return d.say("当前声明没有完全一致的原文支持。人工修改或有分歧的描述不能充当证据。")
    d.proofs=[dict(doc=p["doc"],index=p["index"],sha=d.state["bindings"][p["doc"]]["sha256"],
                   procedureLine=p["quote"],procedureLocator=p["locator"]) for p in pins]
    d.proof_index=0
    analysis.reference(d)
    d.view["focusFact"]=title
    if pending:
        r["mode"]="quote"
        d.view["flowReview"]=_meta(d,r,"quote")
    return d.say(location(pins[0]["locator"])+"对应“"+title+"”。"+(detail if unresolved else "条件值和实物表现需分别核对。"))


def turn(d,q):
    r=d.review
    pending=bool(r and r.get("flowReview"))
    source=SOURCE.search(q)
    if not pending and d.sim:
        if answer:=d.behavior.page(q):
            return answer
    if not pending and (not source or not d.sim or not d.sim["machine"].startswith(procedure.PKG+"::") or
                        not re.search("事件|迁移|动作|条件|刚才|流程|最后",q) or d.pending):
        return
    if re.search("不想|不要|取消|别改|先别|同意|批准|确认|保存吧|不改|执行吧|撤销",q):
        return
    if not pending:
        f=d.behavior.current or d.behavior.source()["flow"]
        if f:
            return _sources(d,f,d.state.get("procedure",{}).get("docs",[]),q,pending=False)
        return
    for doc in r["job"]["docs"]:
        refresh.read(d.lib,d.key,d.state,doc)
    if q in ("查看差异","查看详情"):
        return display(d,0)
    if BACK.fullmatch(q):
        return display(d,0 if d.view.get("flowReview",{}).get("deltaPage") else r["group"])
    if q in ("图太密","精简","只讲重点","少一点","简单点","太复杂"):
        d.simple=True
        groups=_pages(r["job"]["flow"],d.limit,r["delta"])
        if groups!=r["groups"]:
            r.update(groups=groups,shown=set())
        return display(d,0)
    if q in ("下一组未看变动","下一组未看迁移","核对剩余迁移"):
        return unshown(d) or d.say("已经展示了所有组，没有执行修改。")
    if r["mode"]=="quote" and re.fullmatch("(上一页|下一页)(原文)?|上一个引用|下一个引用",q):
        title=d.view.get("focusFact","")
        analysis.more(d,q,1 if q.startswith("下") else -1)
        d.view.update(focusFact=title,flowReview=_meta(d,r,"quote"))
        return d.payload()
    if q in ("下一组","上一组","下一页","上一页","继续看","还有呢","看剩下的"):
        direction=-1 if q in ("上一组","上一页") else 1
        if r["mode"]=="problems":
            return problems(d,r["problem_offset"]+direction*min(d.limit,4))
        return display(d,r["group"]+direction)
    if source:
        return _sources(d,r["job"]["flow"],r["job"]["docs"],q,pending=True)
    if re.search("待查|哪些冲突|哪些分歧|为什么有问题|人工改动",q):
        return problems(d)
