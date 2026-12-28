"""Human dialogue can approve exactly one fresh host-generated change. Workers never own tickets."""
import re
import time

from ..kernel import Problem,require
from ..intent import clean
from .scenes import cards,compact,node

_ENGINEERING_ACCEPT=r"(?:(?:好[的啊]?|可以)[，, ]*)?(?:我)?(?:确认|同意|批准|就按这个(?:来|做)|按这个(?:来|做)|采纳|执行吧|保存吧)(?:(?:这次|该|当前|上述|这个|这些|以上|刚才的|本次|这份)?(?:的)?(?:局部建模|网络建模|手册入模|手册声明入模|手册写入草稿|方案|修改|操作|建议|草稿|导入|建立|更新|换版|执行|应用|保存|写入|撤销|合并|新建|变更|附加|提交|恢复|建模|入模|补读|补全|重验|复核|补入|更新型号|创建|入库|归档|预览|接收|提议))*(?:吧|了)?[。！!]?"
DECLINE=re.compile(r"(?:我(?:们)?(?:想|决定|希望)?[，, ]*)?(?:还是|这次|暂时|先|请|就)?(?:放弃|取消|算了|先不用|先不要|不用了|不改了|不要|别|不接受|不同意|拒绝|不用|不批准|不确认|停下|停止|等一下|再想想)(?:这次|此次|当前|这个|刚才的|所有|全部)?(?:提议|操作|预览|建议|修改|任务|执行|变更|了|保存|写入|导入|建模|请求|改|方案|草案|草稿|更新|换版|吧)*[。！!]?")
OPS={"part":"新增部件","port":"新增端口","port_def":"定义端口类型","part_def":"定义部件类型",
     "item_def":"定义载荷类型","interface_def":"定义接口","quantity":"添加参数","delete":"删除",
     "set":"调整参数","move":"移动","rename":"改名","connect":"连接","bound":"增加限值","constraint":"增加约束","undo":"撤销修改"}
STATES={"ready":"待附加","duplicate":"重复","existing":"已有","unsupported":"不支持","failed":"读取失败",
        "blocked":"未授权","changed":"已变化","unreadable":"不可读","rejected":"已隔离","unchanged":"未变"}


# Only natural-language suggestions cross the browser boundary. The authoritative
# operation, ticket, revision and accessible files remain in the host.
TASK_APPROVALS={"task_keep":"确认暂存","task_resume":"确认续查","task_forget":"确认清除"}
_TASK_ACCEPT="(?:"+"|".join(map(re.escape,TASK_APPROVALS.values()))+")[。！!]?"
ACCEPT=re.compile(_TASK_ACCEPT+"|"+_ENGINEERING_ACCEPT)
APPROVALS={
    **TASK_APPROVALS,
    "first_build":"确认导入建模","first_records":"确认导入建模","model_seed":"确认导入","model_refresh":"确认换版","directory":"确认导入","attach":"确认附加","project":"确认建立","assembly":"确认建模",
    "network_undo":"确认撤销","network":"确认网络建模","layout":"确认建模","matched_layout":"确认建模","retag":"确认复核","refresh":"确认换版","revalidate_layout":"确认换版复核",
    "handbook":"确认手册入模","reconcile":"确认补读","edit":"确认修改","procedure":"确认修改",
    "undo_edit":"确认撤销","undo_wire":"确认撤销","publish":"确认保存","merge":"确认合并",
    "fork":"确认创建","recover":"确认恢复","recover_bound":"确认恢复",
}


def operation(p):
    return p.get("operation") or p.get("job",{}).get("kind")


def review_window(d):
    p=d.pending
    if d.review and d.review.get("flowReview") and operation(p)=="procedure":
        total=len(d.review["groups"])
        pos=d.review["group"]
        require(0<=pos<total,"dialog.expired","invalid behavior group")
        return dict(offset=pos,limit=1,total=total,visible=1,remaining=total-pos-1,approvalScope="all",
                    unit="behavior_group")
    if "planPages" in p:
        total=len(p["planPages"])
        pos=p["offset"]
        require(0<=pos<total,"dialog.expired","invalid review group")
        return dict(offset=pos,limit=1,total=total,visible=1,remaining=total-pos-1,approvalScope="all",
                    unit="topology_group",limited=p["planSummary"]["moreGroups"])
    if operation(p) not in ("publish","model_seed","model_refresh") or not p.get("rows"):
        return None
    total=len(p["rows"])
    offset=p["offset"]
    require(0<=offset<total,"dialog.expired","invalid review window")
    return dict(offset=offset,limit=d.limit,total=total,visible=min(total-offset,d.limit),
                remaining=max(0,total-offset-d.limit),approvalScope="all")


def show_page(d,pos):
    """Rebuild only from the host offer. Paging carries no authority to execute it."""
    p=d.pending
    if d.review and d.review.get("flowReview") and operation(p)=="procedure":
        from . import flow_review
        require(type(pos) is int and 0<=pos<len(d.review["groups"]),"agent.offset","no more groups")
        for doc in d.review["job"]["docs"]:
            from .. import refresh
            refresh.read(d.lib,d.key,d.state,doc)
        flow_review.display(d,pos)
        return
    if "planPages" in p:
        groups=p["planPages"]
        require(type(pos) is int and 0<=pos<len(groups),"agent.offset","no more groups")
        graph=groups[pos]
        p["offset"]=pos
        p["shownRows"]=sorted(set(p.get("shownRows",()))|{pos})
        note=f"本组 {len(graph['links'])} 条关系 · 预览未写入"
        if p["planSummary"]["moreGroups"]:
            note+=" · 仅列前 "+str(len(groups))+" 组"
        view=cards(p["title"],p["rows"],limit=d.limit)
        view.update(p["planSummary"],plannedTopology=graph,planPosition=pos,groupCount=len(groups),note=note)
        d.view=view
        return
    require(type(pos) is int and 0<=pos<len(p["rows"]),"agent.offset","no more rows")
    view=cards(p["title"],p["rows"],note=p["note"],offset=pos,limit=d.limit)
    if window:=review_window(d):
        known=set(p.get("shownRows",range(min(window["total"],d.limit))))
        known.update(range(pos,pos+len(view["nodes"])))
        p["shownRows"]=sorted(known)
        if operation(p)=="publish":
            view["publication"]=dict(d.view["publication"],offset=pos)
        if operation(p)=="model_refresh":
            for key in ("unitReview","sourceContrast"):
                if key in d.view:
                    view[key]=d.view[key]
    p["offset"]=pos
    d.view=view


def suggestion(p):
    return APPROVALS.get(operation(p)) if p else None


def consistent(p,text):
    kind=operation(p)
    # Notes have a distinct local lifetime and never authorise an engineering change.
    words=text.rstrip("。！!")
    if kind in TASK_APPROVALS or words in TASK_APPROVALS.values():
        return TASK_APPROVALS.get(kind)==words and bool(ACCEPT.fullmatch(text))
    if kind in ("first_build","first_records") and any(w in words for w in ("导入","附加","建模","建立","创建")):
        # Consent to just one portion is not consent to the combined proposal.
        return words in {"确认导入建模","同意导入建模","批准导入建模"} and bool(ACCEPT.fullmatch(text))
    labels={"手册":{"handbook"},"撤销":{"undo_edit","undo_wire","network_undo"},"恢复":{"recover","recover_bound"},"合并":{"merge"},
            "导入":{"directory","attach","model_seed"},"附加":{"directory","attach"},"换版":{"refresh","revalidate_layout","model_refresh"},
            "补读":{"reconcile"},"补全":{"retag","reconcile"},"复核":{"retag","reconcile","revalidate_layout"},"重验":{"retag","reconcile"},
            "局部建模":{"network"},"网络建模":{"network"},
            "建模":{"assembly","procedure","layout","project","matched_layout","retag","network"},"修改":{"edit","procedure"},
            "创建":{"fork","edit","procedure","assembly"},"保存":{"edit","publish","procedure","assembly"}}
    labels.update({"建立":labels["建模"] | {"edit"},"新建":labels["创建"],
                   "补入":{"reconcile"},"更新型号":{"retag"},"归档":{"publish"},
                   "入模":labels["建模"] | {"reconcile","handbook"}})
    return all(kind in types for word,types in labels.items() if word in text)


def wiring(d,q):
    """Bind each port to its explicit owner, and leave ambiguous ports unresolved."""
    d.task="E2"
    name=re.search(r"(?:命名为|名字叫|名为|取名为?|叫做|叫)\s*(.+)$",q)
    body=q[:name.start()] if name else q
    body=re.sub(r"(?:请你|请|你帮我|帮我|我想|麻烦|希望|想要|给我|把|将|连线|连接|接通|在|让)+\s*","",body,count=1) if re.match(r"^(?:请|你帮|帮我|我想|麻烦|希望|想要|给我|把|将|连线|连接|接通|在|让)",body) else body
    body=re.sub(r"(?:连接起来|连起来|相接|接起来|建立连接|相连|连接)?[，, ]*(?:这条)?(?:连接|连线|线)?$","",body)
    parts=re.split(r"\s*(?:连接到|接到|连到|接上|连上|接至|到|以及|和|与|跟|、)\s*",body)
    if len(parts)!=2:
        return d.say("需要明确的两个端口。请告诉我要把哪个部件的什么端口接到哪里。")
    pair=[]
    for raw in parts:
        text=clean(raw)
        matches=d.book.find(text,("part","port"))
        ports=[]
        for a,b,options in matches:
            ports.extend(i for i in options if d.book.items[i]["kind"]=="port")
        owners=[i for _,_,opts in matches for i in opts if d.book.items[i]["kind"]=="part"]
        if owners:
            ports=[x for x in ports if d.book.principal(x) in owners]
        residue=text
        for a,b,_ in reversed(matches):
            residue=residue[:a]+residue[b:]
        if len(ports)!=1 or not re.fullmatch(r"(?:的|[. :：/]|端口|接口|上)*",residue):
            return d.say("没能唯一确定“"+compact(text,30)+"”的端口和所属部件。请一并给出部件名和端口名，未执行连接。")
        pair.append(ports[0])
    if not name:
        d.wire=pair
        return d.say("要连接"+d.book.path(pair[0],2)+"和"+d.book.path(pair[1],2)+"。这条设计连接叫什么？")
    return connect(d,pair,name[1])


def connect(d,pair,name):
    if pair[0]==pair[1]:
        return d.say("两个端点是同一个端口，未建立连接。")
    d.task="E2"
    return propose(d,dict(kind="edit",commands=[dict(op="connect",left=pair[0],right=pair[1],name=clean(name))]))


def describe(d,job,r):
    kind=job["kind"]
    can=r.get("eligible",True)
    rows=[]
    note=""
    if kind=="model_refresh":
        from .model_update import describe
        return describe(r)
    if kind=="model_seed":
        title="导入原生模型副本"
        checks=r["checks"]
        message=f"拟导入 {len(r['units'])} 个原生模型单元，其中 {len(r['editable'])} 个副本可编辑。"
        if checks["undecided"]:
            message+=f"有 {checks['undecided']} 条约束待核，暂不能发布。"
        if checks["violated"]:
            message+=f"违反 {checks['violated']} 条约束，不能写入。"
        rows=[node(name,name,entry["sha256"][:12],tag="可编辑副本" if name in r["editable"] else "锁定副本")
              for name,entry in sorted(r["units"].items())]
        note="仅目录顶层 · 原件只读 · 已重新编译"
    elif kind in ("edit","undo_edit"):
        title="草稿修改" if kind=="edit" else "撤销最近的修改"
        from .edit_review import verb_row,message as explain
        aliases={}
        values={x["index"]:x for x in r.get("parameterChanges",[])}
        rows=[verb_row(d.book,c,i,aliases,values) for i,c in enumerate(job.get("commands",[]))]
        if not rows:
            rows=[node(str(i),f,"将按上次修改前的内容生成新修订") for i,f in enumerate(r["files"])]
        if kind=="undo_edit":
            from .edit_review import undo_rows
            rows.extend(undo_rows(d.book,r,len(rows)))
        message=explain(r,len(rows))
    elif kind=="retag":
        from .materials import updates
        title="复核板内物料"
        if r["unchanged"]:
            message="当前型号、参数和资料依据均未变化，没有重复写入。"
        else:
            rows=updates(r)
            message=f"拟更新 {len(rows)} 个器件。"+(f"重新核对 {r['resolves']} 条失效引用。" if r["resolves"] else "")
            note="不改变焊盘归属，不确认实装。"+("没有型号变化，仅重验引用。" if not rows else "")
            if not can:
                message+="会影响其他依据或已有约束，不能写入。"
    elif kind=="network_undo":
        title="撤销最近一次局部建模"
        message=f"拟从草稿中撤回 {len(r['removed'])} 个网，保留 {r['remaining']} 个已建网。历史和原件保留。"
        if r["emptyUnit"]:
            message+="保留空白模型文件。"
        if not can:
            message+="会影响其他证据或约束，不能撤销。"
        rows=[node(x["net"],x["name"],f"撤回 {x['pads']} 处焊盘入网",tag=f"原件第 {x['line']} 行") for x in r["removed"]]
        note="撤销最近的局部建模，不修改实际设计文件。"
    elif kind=="network":
        from .network_review import describe
        return describe(r)
    elif kind in ("matched_layout","layout"):
        from .materials import groups,headline
        title="内部设计拓扑"
        message=f"{r['components']} 件、{r['pads']} 个焊盘、{r['nets']} 个网。"
        rows=[node("design","板内归属",f"{r['connections']} 处焊盘入网 · {r['padsWithoutNet']} 处无网")]
        if r.get("standalonePads"):
            rows.append(node("standalone","版图独立焊盘",f"{r['standalonePads']} 处 · 不关联器件引脚"))
        note="只写入设计草稿。未推断板间配接或实物装配。"
        if r.get("schedule"):
            message+=headline(r["schedule"])
            rows+=groups(r["schedule"])
    elif kind in ("project","first_records"):
        title="原有工程结构"
        message=f"将恢复 {r['objects']} 个部件、{r['ports']} 个正式端口和 {r['connections']} 条正式关系。"
        if r["skippedSketches"]:
            message+=f"{r['skippedSketches']} 条示意关联只保留原记录。"
        rows=[node("objects","正式部件",str(r["objects"])),node("ports","正式端口",str(r["ports"])),
              node("edges","正式连接",str(r["connections"])),node("sketch","隔离示意",str(r["skippedSketches"]))]
        note="正式记录与版图同网分别核对，不建立推测配接。"
        if kind=="first_records":
            message=f"拟一并导入 {r['attached']} 份资料。"+message
            if r["issues"]:
                message+=f"另保留 {r['issues']} 条待查记录。"
    elif kind=="directory":
        title="工程资料"
        counts=r["counts"]
        n=counts.get("ready",0)
        can=n>0
        message=f"扫描清单共 {len(r['files'])} 项，{n} 份可附加到本地草稿。原件保持不变。"
        if counts.get("excluded"):
            message+=f"清单含 {counts['excluded']} 项排除记录。"
        if counts.get("deferred"):
            message+=f"另有 {counts['deferred']} 份待分批检查，确认后可继续导入。"
        rows=[node(status,"下批继续" if status=="deferred" else STATES.get(status,status),str(count)+" 份",tag="将加入" if status=="ready" else "不加入")
              for status,count in sorted(counts.items())]
        note="只导入可读取且未重复的文件。"
    elif kind in ("assembly","first_build"):
        title=r["title"]
        message=f"拟建立 {r['objects']} 个设备、{r['ports']} 个端口和 {r['links']} 条关系。"
        if kind=="first_build":
            message=f"一次导入 {r['attached']} 份资料并建模。"+message
            if r.get("verifiedPairs"):
                message+=f"已核对 {r['designs']} 份设计中 {r['verifiedPairs']} 处配接的两端，实物导通未知。"
        if r["partial"]:
            message+=f"{r['quarantined']} 行暂不建模。"
        if r.get("enrichedEquipment"):
            message+=f"{r['enrichedEquipment']} 个设备有跨资料补全。"
        if r.get("rechecked"):
            message+=f"复核 {r['rechecked']} 条待核记录。"
        kinds=r.get("topologyReview",{}).get("counts",{})
        risk=[]
        for count,label in ((len(r["removed"]),"撤下"),(len(r["changedEnds"]),"端点路径变化"),
                            (kinds.get("retyped"),"关系类型变化")):
            if count:
                risk.append(f"{label} {count} 条")
        rows=[node("types","可回查的声明",f"{r['files']} 份资料，{r['citations']} 条原行引用"),
              node("values","参数核验",f"{r.get('operatingParameters',0)} 项用途明确的参数，{r.get('series',0)} 段串联路径")]
        if r["partial"]:
            rows.append(node("issues","保留待查",f"{r['quarantined']} 行",tone="warning"))
        note="只建立设计草稿，未确认实物。"
        if risk:
            changes="，".join(risk)
            message=changes+"。"+message
            note="可问“哪些关系会变”。仅比较设计路径和关系类别。"
            rows.insert(0,node("affected","已有连接将改变",changes,tone="warning"))
        if not can:
            rows.insert(0,node("veto","暂不能写入","须先核对约束、路径或证据变化",tone="warning"))
            message="工程检查未通过，不能写入。"+message
    elif kind=="revalidate_layout":
        report=r["revalidation"]
        title="设计资料换版复核"
        message=f"压缩包内 {report['members']} 个文件内容一致。已逐条复核 {report['rechecked']} 处依据。拟更新引用，不改模型。"
        rows=[node("file",d.source_name(job["doc"]),r["previous"][:12]+" → "+r["sha"][:12]),
              node("scope","版图及依据",f"{len(report['files'])} 张版图 · {report['rechecked']} 处引用"),
              node("impact","已核范围",f"{r['impact']['total']} 个相关对象 · 模型内容未变")]
        note="仅限原生设计作用域，未确认实物适用性或方向。"
    elif kind=="refresh":
        title="资料换版"
        message=f"拟更换 {d.source_name(job['doc'])}。旧依据将失效，需要重新核验。"
        rows=[node("impact","依赖范围",f"直接 {r['impact']['direct']} 项，间接 {r['impact']['dependent']} 项"),
              node("hash","文件指纹",r["previous"][:12]+" → "+r["sha"][:12])]
        from .impacts import handbook_values
        values,count=handbook_values(d,job["doc"])
        if values:
            scopes=sorted({entry[0] for entry in values.values()})
            label=scopes[0] if len(scopes)==1 else f"{len(scopes)} 个厂商、型号和修订组合"
            desc=f"{len(values)} 个手册声明值、{count} 处引用待重核"
            rows.append(node("manual",label,desc,tag="旧版",tone="warning"))
            message+=desc+"。"
            note="可问“影响哪些声明”。旧值只用于核对换版，不能当作实物参数。"
        if mapped:=r.get("matingImpact"):
            rows.insert(0,node("mating","配接端点待查",f"{mapped['connections']} 条配接，{mapped['total']} 个端点",
                       tag="有其他资料变化" if mapped["concurrent"] else "引用须复验",tone="warning"))
            rows[1]["name"]="正式对象依赖"
            message=f"本次换版涉及 {mapped['total']} 个配接端点。"+message
            if mapped["concurrent"]:
                message+="相关资料也有变化或不可读。"
            note="可问“影响哪些板间配接”。接线表声明保留，设计映射需另核。"
        if meta:=r.get("registerDelta"):
            from .register_delta import counted
            rows.append(node("delta","登记表差异",counted(meta),tone="warning"))
            if meta.get("available"):
                note="可问“具体改了哪些行”。相同字段仍需重新核验。"
                message+=f"登记表共 {meta['groups']} 组，原行一致 {meta['counts'].get('unchanged',0)} 组。"
            else:
                note=counted(meta)
    elif kind=="handbook":
        title,message="手册声明","将按整份参数表预览。"
    elif kind=="reconcile":
        from .readings import prepare
        return prepare(d,job,r)
    elif kind=="procedure":
        flow=job["flow"]
        title="状态与迁移 · "+flow["name"]
        message=f"从{flow['initial']}开始，共 {len(flow['states'])} 个状态、{len(flow['edges'])} 条迁移。"
        if r["problems"]:
            message+=f"保留 {len(r['problems'])} 项待查，人工改动不计作原文。"
        if not job["docs"]:
            message+="按你的描述建模，不计作文献依据。"
        if unknown:=sum(g["value"] is None for g in flow["guards"]):
            message+=f"{unknown} 个条件值未知。"
        if r["unreachable"]:
            message+=f"{len(r['unreachable'])} 个状态缺少路径。"
        rows=[node(str(i),e["source"]+" → "+e["target"],e["event"]+
                   (" · 条件 "+e["guard"] if e["guard"] else "")+(" · "+e["action"] if e["action"] else ""))
              for i,e in enumerate(flow["edges"])]
        note=f"{r['citations']} 处直接依据，动作仅记录"
        if not can:
            message+="没有通过工程约束，不能保存。"

    else:
        title={"project":"原有工程结构","layout":"设计版图","matched_layout":"物料表与设计",
               "attach":"附加资料","connect":"端口连接","undo_wire":"撤销连接"}.get(kind,"工程建议")
        message="拟将"+title+"加入当前草稿。"
        rows=[node(k,label,str(r[k])) for k,label in (("objects","对象"),("ports","端口"),("relations","关系"),
              ("citations","引用"),("omitted","未归入"),("unresolved","待查")) if type(r.get(k)) is int]
    return title,message,rows,note,can


def propose(d,job,*,team_task=None):
    if not d.lib or not d.config.get("draft"):
        return d.say("当前工程是只读副本，我可以调查和展示依据，不能写入。")
    d.discard()
    d.team_task=team_task
    job=dict(job,base=d.rev)
    from .previews import start
    return start(d,job)


def offer(d,job,r):
    title,message,rows,note,can=describe(d,job,r)
    if not can and r.get("ticket"):
        with d.lib.lock:
            d.lib.tickets.pop(r["ticket"],None)
    if can:
        d.pending=dict(key=d.key,base=d.rev,job=job,build=d.auto_build,ticket=r["ticket"],created=time.monotonic(),service="library")
        message+="还没写入。要按这份提议执行吗？"
    if not can and "不能" not in message and "没有" not in message:
        message+="没有可直接写入的修改。"
    d.auto_build=False
    d.offer_rows(title,rows,note)
    if job["kind"]=="model_refresh":
        from .model_update import decorate
        decorate(d,r)
    if job["kind"] in ("first_build","first_records") and can:
        names=r["registerNames"] if job["kind"]=="first_build" else r["sourceNames"]
        totals={k:r[k] for k in ("objects","ports","attached","citations")}
        if job["kind"]=="first_records":
            totals.update(links=r["connections"],sketches=r["skippedSketches"],issues=r["issues"],formal=True)
        else:
            totals["links"]=r["links"]
            if r.get("verifiedPairs"):
                totals.update(verifiedPairs=r["verifiedPairs"],designs=r["designs"],designScope=r["title"])
                names=[*names[:3],*r["designNames"][:3]]
        d.pending["planPages"]=[r["plannedTopology"],*r["otherGroups"]]
        d.pending["planSummary"]=dict(registerNames=names,proposalTotals=totals,moreGroups=r["moreGroups"])
        show_page(d,0)
    if job["kind"]=="edit":
        d.candidates=job["commands"]
    d.review=dict(job=job,result=r)
    if job["kind"] in ("network","network_undo") and can:
        from .net_chart import proposal
        proposal(d)
    if job["kind"]=="handbook":
        from . import handbook_draft
        return handbook_draft.offer(d,job,r)
    if job["kind"]=="procedure":
        from .flow_review import start
        return start(d,job,r,message)
    if job["kind"] in ("edit","undo_edit"):
        from .edit_review import display
        d.review.update(editRows=rows,presented=set(),title=title)
        return display(d)
    return d.say(message)


def approve(d):
    p=d.pending
    if not p:
        return d.say("当前没有等待确认的提议。请先说出需要做的修改。")
    require(p["key"]==d.key and p["base"]==d.rev and time.monotonic()-p["created"]<=600,
            "dialog.expired","expired")
    d.pending=None
    if p["service"]!="library":
        return d.approve_special(p)
    r=d.lib.request(d.key,"library_confirm",dict(ticket=p["ticket"]))
    job=p["job"]
    kind=job["kind"]
    previous=d.pcb.design if d.pcb else None
    category=d.task
    previous_focus=d.focus
    d.refresh()
    d.task=category
    d.last_receipt=dict(kind=kind,rev=r.get("revision",d.rev))
    # A source can become unavailable while the view is being regenerated
    # *after* a successful transaction. Never disguise that receipt as a refusal.
    # Confirmation failures above still go through the ordinary error path.
    try:
        require(d.rev==d.last_receipt["rev"],"edit.conflict",d.rev)
        if r.get("saved") and d.rev==p["base"]+1 and job.get("doc"):
            d.receipt_sources=dict(scope=(d.key,d.channel,d.rev,d.active_group),receipt=dict(d.last_receipt),
                                   **{k:job[k] for k in ("doc","schedule","member","sha") if job.get(k)})
        return _feedback(d,p,r,category,previous,previous_focus)
    except (Problem,OSError) as err:
        if not r.get("saved") or r.get("revision")!=p["base"]+1:
            raise
        d.error(err if isinstance(err,Problem) else Problem("library.io","unavailable"))
        warning=d.answer
        d.desk=d.pcb=None
        d.view=cards("已保存 · 图面待复核",[node("revision","草稿修订",str(r["revision"]))],
                     note="没有沿用旧视图。请先核对变化的资料。")
        return d.say(f"草稿第 {r['revision']} 次修订已保存。图面更新未完成。"+warning)


def _feedback(d,p,r,category,previous,previous_focus):
    job=p["job"]
    kind=job["kind"]
    if kind=="model_refresh":
        d.task="G3"
        d.overview(focus=previous_focus if previous_focus in d.book.items else None)
        impact=r["impact"]
        return d.say(f"已将 {impact['updated']} 份原件的快照更新到草稿修订 {d.rev}。"
                     f"替换 {impact['replaced']} 个单元，保留 {impact['retained']} 个本地编辑单元。原件和正式版保持不变。")
    if kind=="model_seed":
        d.overview()
        return d.say(f"已将 {len(r['units'])} 个单元导入草稿修订 {d.rev}。原件保持不变。")
    if kind=="revalidate_layout":
        d.task="G4"
        report=r["revalidation"]
        if len(report["files"])==1:
            from .board import Board
            d.pcb=Board(d,dict(doc=job["doc"],sha=r["sha"],member=report["files"][0]["newMember"]))
            d.pcb.home()
        else:
            d.overview()
        return d.say(f"已保存第 {d.rev} 次修订，在新快照逐条重建 {report['rechecked']} 处引用。工程模型、连接和原有待核问题保持不变。")
    if kind=="handbook":
        d.overview(focus=previous_focus if previous_focus in d.book.items else None)
        return d.say(f"草稿第 {d.rev} 次修订已保存 {r['attributes']} 个声明值、{r['citations']} 处引用。没有把它们当作实物参数或连接。")
    if kind=="retag":
        from .board import Board
        d.pcb=Board(d,{k:job[k] for k in ("doc","member","sha")})
        d.pcb.home()
        d.task="G4"
        note=f"复核 {r['resolved']} 条旧引用。" if r["resolved"] else ""
        return d.say(f"已更新 {len(r['changes'])} 个器件。"+note+"板内拓扑保持不变，未确认实装。")
    if kind=="directory":
        if previous and not p.get("build"):
            from .board import Board
            d.pcb=Board(d,previous)
            d.pcb.home()
            return d.say("已附加新资料，保留当前版图。可以让我按物料表补全型号。")
        return d.after_import(p.get("build",False))
    if kind=="network_undo":
        from .board import Board
        d.pcb=Board(d,{k:job[k] for k in ("doc","member","sha")})
        if r["remaining"]:
            d.pcb.projection(True)
        d.pcb.home()
        d.task="E4"
        message=f"已撤销最近一次局部建模。保留 {r['remaining']} 个已建网。" if r["remaining"] else "已撤销最近一次局部建模，回到原件引脚。"
        return d.say(message+"以新修订保存，原件未改动。")
    if kind=="network":
        from .board import Board
        d.pcb=Board(d,{k:job[k] for k in ("doc","member","sha")})
        d.pcb.projection(True)
        if len(job["nets"])==1:
            d.pcb.net(job["nets"][0])
        else:
            d.pcb.home()
        d.task="A4"
        return d.say(f"局部草稿已保存，含 {r['nets']} 个网、{r['connections']} 处焊盘入网。没有新增系统端口。可说“回到原件引脚”。")
    if kind in ("matched_layout","layout"):
        from .board import Board
        d.pcb=Board(d,{k:job[k] for k in ("doc","member","sha")})
        d.pcb.home()
        d.task="G1" if r.get("schedule") else "A4"
        note=f"已绑定 {r['schedule']['typed']} 个型号。" if r.get("schedule") else ""
        return d.say(f"已保存 {r['components']} 个器件、{r['connections']} 处焊盘入网。"+note+"仅表示设计，不证明实际装配。")
    if kind in ("project","first_records"):
        d.overview()
        d.task="A4"
        prefix=f"已导入 {r['attached']} 份资料，保留 {r['issues']} 条待查记录。" if kind=="first_records" else ""
        return d.say(prefix+f"整机草稿有 {r['objects']} 个部件、{r['ports']} 个正式端口和 {r['connections']} 条正式关系。"+
                     (f"{r['skippedSketches']} 条示意未提升为正式连接。" if r["skippedSketches"] else ""))
    if kind=="procedure":
        d.behavior.current=job["flow"]
        answer=d.behavior.run(r["machine"],[],prefix="行为草稿已保存。")
        d.task=category
        return answer
    if kind=="refresh":
        if mapped:=r.get("matingImpact"):
            message=f"资料快照已更新。{mapped['total']} 个配接端点需要重查，接线表声明保留。"
            if mapped["concurrent"]:
                # The dependency was already out of sync at preview time. It is
                # not part of the approval and must never be rendered as current.
                name=d.source_name(mapped["changed"][0])
                label=name if mapped["concurrent"]==1 else name+" 等 "+str(mapped["concurrent"])+" 份"
                rows=[node("snapshot",d.source_name(job["doc"]),f"草稿第 {d.rev} 次修订已保存"),
                      node("other",label,"关联资料有变化或无法读取",tone="warning"),
                      node("mating","配接端点",f"{mapped['total']} 个待重查",tone="warning")]
                d.view=cards("设计换版已保存",rows,note="仅更新本次指定的文件。其他资料未换版，旧映射不能沿用。")
                return d.say(message+"关联资料尚未同步。可说“重新扫描资料”。")
            d.overview()
            return d.say(message+"可以说“核对板间配接”。")
        if previous and job["doc"]!=previous["doc"] and previous["doc"] in d.state["bindings"]:
            from .board import Board
            d.pcb=Board(d,previous)
            d.pcb.home()
            return d.say("资料快照已更新，旧引用已停用。可以让我按新的物料表复核。")
        d.overview()
        return d.say("资料快照已更新，依赖旧版的结论已暂停。可以让我复核受影响的工程。")
    if kind in ("assembly","first_build"):
        if len(d.state.get("assemblies",{}))>1:
            from .scopes import focus
            receipt=d.last_receipt
            focus(d,job["group"])
            require(receipt==dict(kind=kind,rev=d.rev) and d.rev==p["base"]+1 and
                    r.get("saved") and d.active_group==job["group"],"edit.conflict",d.rev)
            d.last_receipt=receipt
        else:
            d.overview()
        n=r["quarantined"]
        return d.say(f"已建立 {r['objects']} 个设备、{r['links']} 条关系。"+(f"仍有 {n} 行待查。" if n else "")+
                     ("可以直接问哪个工况超限。" if r.get("series") else "可以直接问两个对象怎么连。"))
    if kind in ("edit","undo_edit"):
        effects=r["effects"]
        target=next((e["new"] for e in reversed(effects) if e.get("new") in d.book.items),None)
        if target:
            d.focus=target
        d.overview(focus=d.focus,scope=d.book.principal(d.focus))
        return d.say(("已撤销上一批修改并保留历史。" if kind=="undo_edit" else f"已应用 {len(effects)} 项修改。")+
                     f"草稿现在是第 {d.rev} 次修订。")
    d.overview()
    return d.say(f"已重新核验并保存到本地草稿，第 {d.rev} 次修订。")
