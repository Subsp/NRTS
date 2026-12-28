"""Small, reversible spoken views over the same two local design revisions."""
from dataclasses import dataclass
import re

from ..example_terms import EXAMPLE_NAMES
from ..kernel import require
from .analysis import unit
from .scenes import cards, node, scene, edge, compact
from .version_select import resolve

LABEL=dict(all="全部记录",structure="结构",links="连接与流",connections="结构连接",interfaces="配接",
           flows="有向流",parts="部件",ports="端口",declarations="其他声明",issues="待查问题",
           sources="资料与引用",values="参数",checks="约束核验")
CHANGE=dict(added="新增",removed="移除",changed="变更")
FILTER={
    "links":"接线|连线|连接|关系|接法|接线端点|接线图|连接与流",
    "connections":"结构连接|普通连接","interfaces":"接口|配接|接口配接","flows":"流|数据流|有向流",
    "parts":"部件|模块|零件|对象","ports":"端口|端子","structure":"结构|结构记录",
    "issues":"待查|待查问题|待决|待决项|待解决问题|问题|缺口",
    "sources":"依据|资料|文献|引用|证据|资料与引用|资料版本",
    "values":"数值|参数|功耗|功率","checks":"约束|核验|检查结果|核验结果|约束核验|约束核验结果|约束检查结果|风险",
    "declarations":"其他声明","all":"全部记录|所有记录"
}
LABELS={
    "native.pad_net_unresolved":"焊盘网络待核","native.parent_unresolved":"上级归属待核",
    "source.image_unread":"图面未读","source.no_text":"缺少可读正文","source.changed":"依据换版待核",
    "source.removed":"来源已移除","source.retired":"原来源已停用","manual_override":"人工值与来源不同",
    "schedule.unresolved":"表内声明待核","procedure.review":"行为声明待核"
}
CAUSE=dict(missing="缺少对应数值",lineage="对象沿革待核实",evidence="依据版本不同",
           context="用途或工况不一致",unit="单位不适用")


def _friendly(d, name):
    return EXAMPLE_NAMES.get(name,name) if d.demo else name


def _path(d, text, count=3):
    if not text:
        return "未具名声明"
    return " / ".join(_friendly(d,k) for k in text.split("::")[-count:])


def _end(d, point):
    return " / ".join(_friendly(d,k) for k in point["names"])


def _delta(p):
    if p["delta"] is not None:
        if p["before"]==p["after"]:
            return "稳态电输入均为 "+unit(p["before"]["value"])+"，变化 0 瓦"
        return "稳态电输入变化 "+p["delta"].replace(" W"," 瓦")
    return CAUSE.get(p["reason"],"条件或依据不同")+"，未作减法"


def _parameter(d,p,i):
    path=(p["after"] or p["before"])["path"]
    values=[unit(x and x["value"]) for x in (p["before"],p["after"])]
    return node("value"+str(i),_path(d,path,2)," → ".join(values),tag=_delta(p),
                tone="warning" if p["delta"] is None else "")


@dataclass(frozen=True)
class Pair:
    key: str
    base: int
    left: dict
    right: dict
    report: dict

    def labels(self):
        return [dict(name=r["name"],revision=r["point"]["revision"]) for r in (self.left,self.right)]

    def title(self):
        a,b=self.labels()
        if self.left["point"]["project"]==self.right["point"]["project"]:
            return f"{a['name']} · 修订 {a['revision']} 与 {b['revision']}"
        return " 与 ".join(compact(v["name"],21)+" · 修订 "+str(v["revision"]) for v in (a,b))

    def verify(self,d):
        require(self.key==d.key and self.base==d.rev,"release.stale","different host revision")
        for ref in (self.left,self.right):
            if ref["latest"]:
                p=ref["point"]
                w=d.lib.workspace(p["project"])
                with w.db() as db:
                    current=db.execute("SELECT MAX(rev) FROM history").fetchone()[0]
                require(current==p["revision"],"release.stale","peer has a newer revision")

    def values(self):
        return self.report["parameters"]+self.report["unchangedPower"]

    def total(self,area):
        if area=="values":
            return len(self.values())
        if area=="checks":
            return len(VERDICTS)
        return self.report["details"]["counts"][area]

    def fetch(self,d,area,offset,limit):
        self.verify(d)
        page=d.versions.request("compare_page",left=self.left["point"],right=self.right["point"],
            stamp=self.report["details"]["stamp"],category=area,offset=offset,limit=limit)
        self.verify(d)
        return page["rows"]


def _brief(d, row, i):
    old,new=row["before"],row["after"]
    side=new or old
    kind=row["category"]
    label=CHANGE[row["change"]]
    if kind=="sources":
        name=side["source"] or "资料"
        note="快照变化" if side["snapshotChanged"] else "同一快照"
        detail=note+" · 引用 "+str((old or {}).get("citations",0))+" → "+str((new or {}).get("citations",0))
    elif kind=="issues":
        name=LABELS.get(side["reason"],"待核问题")
        detail=side["source"] or (_path(d,side["firstTarget"]) if side["firstTarget"] else "未指定文献")
    else:
        name=_path(d,side["path"],2)
        if side["ends"]:
            link=" → " if kind=="flows" else " — "
            detail=link.join(_end(d,p) for p in side["ends"])
            if old and new and old["ends"]!=new["ends"]:
                detail="接点变化 · 分开核对两侧"
        else:
            detail=_path(d,side.get("definition")) if side.get("definition") else LABEL[kind]
    return node("difference"+str(i),name,detail,tag=label+" · "+LABEL[kind],
                tone="warning" if kind=="issues" or not new else "")


def _set(d, pair, area, offset, width, total, *, detail=False):
    pair.verify(d)
    d.task="I3"
    d.proofs=[]
    d.steps=[]
    d.paging=None
    d.menu=[]
    d.compare_view=pair
    d.view["versionReview"]=dict(area=area,sides=pair.labels(),label=LABEL.get(area,"差异总览"),offset=offset,width=width,total=total,
                                 detail=detail,readOnly=True)


def _width(d):
    return 2 if d.simple or d.small else 4


def overview(d,pair,offset=0,width=None):
    report=pair.report
    counts=report["details"]["counts"]
    rows=[]
    power=next((x for x in pair.values() if x["delta"] is not None),None)
    value=power or next(iter(pair.values()),None)
    if value:
        rows.append(_parameter(d,value,0))
    for category in ("links","parts","ports","issues","sources","declarations"):
        if counts[category]:
            rows.append(node(category,LABEL[category],str(counts[category])+" 条变动",
                            tone="warning" if category=="issues" else ""))
    if not rows:
        rows.append(node("none","当前核对范围","未见结构、问题或资料记录变动"))
    checks=report["checks"]
    if any(c["violated"] or c["undecided"] for c in checks):
        rows.insert(0,node("checks","约束待核","违反 "+str(checks[0]["violated"])+" → "+str(checks[1]["violated"])+
                         "，未定 "+str(checks[0]["undecided"])+" → "+str(checks[1]["undecided"]),tone="warning"))
    size=width or _width(d)
    d.view=cards(pair.title(),rows,limit=size,offset=offset,note="按两侧修订核对，可问接线、参数、问题或资料的变化。")
    _set(d,pair,"overview",offset,size,len(rows))
    msg=f"结构变更 {report['graphChanges']} 项，其中连接 {report['linkChanges']} 条。问题变更 {report['issueChanges']} 项。"
    if counts["sources"]:
        msg+=f"{counts['sources']} 份资料或引用有变化。"
    if value:
        msg+=_delta(value)+"。"
    if any(report["omittedAttributes"]):
        msg+="部分参数未求值。"
    elif report["truncated"]:
        msg+="可按类别查看完整变动。"
    if counts["links"]:
        msg+="可问“接线怎么变了”。"
    elif len(rows)>size:
        msg+="可说“下一组”。"
    return d.say(msg)


def start(d,q,options):
    both=resolve(q,options,d.key)
    if not both:
        d.compare_view=None
        d.versions.decision=None
        d.view=scene("待指定比较范围",note="没有沿用上次对比。")
        return d.say("请给出两个方案的完整名称，或同一工程的两个有效修订号。未改用其他方案。")
    left,right=both
    report=d.versions.request("compare",left=left["point"],right=right["point"])
    pair=Pair(d.key,d.rev,left,right,report)
    d.versions.decision=None
    d.remember()
    return overview(d,pair)


VERDICTS=(("violated","违反"),("undecided","未定"),("not_applicable","不适用"),("satisfied","满足"))


def _checks(pair):
    a,b=pair.report["checks"]
    return [node(k,label,f"{a[k]} → {b[k]}",tone="warning" if (a[k] or b[k]) and k!="satisfied" else "")
            for k,label in VERDICTS]


def listing(d, pair, area, offset=0, width=None):
    if area=="overview":
        return overview(d,pair,offset,width)
    n=pair.total(area)
    width=width or _width(d)
    require(0<=offset<max(1,n),"variant.page","out of range")
    if area=="values":
        rows=[_parameter(d,row,i) for i,row in enumerate(pair.values()[offset:offset+width])]
    elif area=="checks":
        rows=_checks(pair)[offset:offset+width]
    else:
        rows=[_brief(d,row,i) for i,row in enumerate(pair.fetch(d,area,offset,width))]
    span="共 1 项。" if n==1 else f"第 {offset+1}–{offset+len(rows)} 项，共 {n} 项。" if n else ""
    note=span+pair.title()
    d.view=scene(LABEL[area]+" · 两侧对照",rows,kind="list",omitted=n-len(rows),note=note)
    _set(d,pair,area,offset,width,n)
    if area=="checks":
        return d.say("按两侧各自适用的约束统计。数量相同也要核对具体条件。"+span)
    if area=="values" and any(pair.report["omittedAttributes"]):
        return d.say("参数超过单次求值范围。"+span+"未求值的部分不能判为相同。")
    if not n:
        return d.say("这两次修订没有"+LABEL[area]+("可列的差别。" if area!="values" else "可供此次对照。"))
    if area=="sources":
        return d.say(span+"只比较两侧存下的资料和引用。未用历史引用核准现有实物。")
    if area=="issues":
        return d.say(span+"问题移出记录不能单独证明已解决。可展开一项查看关联对象。")
    return d.say(span+"可以说“展开第一项”核对两侧，或说“回到对比总览”。")


def _feature(d,side):
    if not side:
        return "本侧无此记录",""
    if side["kind"]=="sources":
        label=side["source"] or "资料"
        suffix="快照不同" if side["snapshotChanged"] else "同一快照"
        text=f"{suffix} · {side['citations']} 条引用，{side['unmatched']} 条仅此侧有"
    elif side["kind"]=="issues":
        label=LABELS.get(side["reason"],"待核问题")
        text=(side["source"] or "没有关联文献")+f" · 关联 {side['targetCount']} 个可定位对象"
    else:
        label=_path(d,side["path"])
        fields=[LABEL[side["kind"]]]
        if side["definition"]:
            fields.append(_path(d,side["definition"],2))
        if side["direction"] in ("in","out","inout"):
            fields.append({"in":"输入","out":"输出","inout":"双向"}[side["direction"]])
        return label," · ".join(fields)
    if side.get("firstTarget"):
        text+=" · "+_path(d,side["firstTarget"],2)
    return label,text


def _graph(d,pair,row):
    nodes=[]
    links=[]
    for side,identity in zip(("before","after"),pair.labels(),strict=True):
        scope=identity["name"]+" · 修订 "+str(identity["revision"])
        item=row[side]
        if not item or not item.get("ends"):
            name,detail=_feature(d,item)
            nodes.append(node(side,name,detail,tag=scope))
            continue
        a,b=item["ends"]
        # Distinct local scene keys prevent a wire across the two versions,
        # even if both occurrences use the same port declaration.
        for slot,end in zip(("a","b"),(a,b),strict=True):
            chain=end["names"]
            text=" / ".join(_friendly(d,x) for x in chain[:-1]) or _path(d,end["path"].rsplit("::",1)[0],2)
            nodes.append(node(side+slot,_friendly(d,chain[-1]),text,kind="port",tag=scope))
        role={"interfaces":"interface","flows":"flow","connections":"connection"}[item["kind"]]
        links.append(edge(side+"a",side+"b",role,_path(d,item["path"],1)))
    return nodes,links


def detail(d,pair,area,pos,width):
    n=pair.total(area)
    if not 0<=pos<n:
        return d.say("当前范围没有这一项。")
    if area=="values":
        item=pair.values()[pos]
        name=_path(d,(item["after"] or item["before"])["path"])
        nodes=[]
        for slot,v,label in zip(("before","after"),(item["before"],item["after"]),pair.labels(),strict=True):
            nodes.append(node(slot,label["name"],unit(v and v["value"]),tag="修订 "+str(label["revision"])))
        answer=_delta(item)+"。"
        if basis:=item.get("basis"):
            answer+="两侧均按 "+unit(basis["supply"])+" 稳态电输入比较，未核验实物。"
        links=[]
    elif area=="checks":
        field,name=VERDICTS[pos]
        nodes=[node("side"+str(i),v["name"],str(pair.report["checks"][i][field])+" 项",tag="修订 "+str(v["revision"]))
               for i,v in enumerate(pair.labels())]
        answer="分别统计两侧的约束核验结果，没有把数量相同当成条件一致。"
        links=[]
    else:
        item,=pair.fetch(d,area,pos,1)
        nodes,links=_graph(d,pair,item)
        name=CHANGE[item["change"]]+" · "+LABEL[item["category"]]
        if links:
            if item["before"] and item["after"] and item["before"]["ends"]!=item["after"]["ends"]:
                answer="两侧端点不同。"
            else:
                answer="分开核对两次修订的端点。"
            answer+=("箭头只按模型声明的流向绘制。" if any(l["directed"] for l in links)
                     else "结构连接不表示传输方向。")
        elif area=="sources" or item["category"]=="sources":
            answer="只比较保存时的引用与快照，没有重新取用外部文件。"
        elif item["category"]=="issues":
            answer="只比较待查记录。问题不再列出也不能单独证明已解决。"
        else:
            answer="按编译记录分开列出。增加和移除不推断为同一对象改名。"
    d.view=scene(name,nodes,links,kind="graph" if links else "list",note=pair.title())
    _set(d,pair,area,pos,width,n,detail=True)
    return d.say(answer+"说“返回”可回到当前分组。")


def _filter(q):
    if len(q)>56:
        return
    for area,words in FILTER.items():
        if re.fullmatch(r"(?:请|那|帮我|只|显示|查看|核对|检查|看|展开|哪些|有什么|对比|两侧的|两个方案的|列出|比较|具体|再看|说说|换成|切到|改看|的|变动的|变化的|改变的|有变化的|改动的){0,7}"
                        r"(?:"+words+r")(?:的|具体|怎么|变了|改变了|改了|哪些|什么|有|变化|变动|改动|差别|差异|不同|对比|比较|呢|吗|详情|明细|区别|有什么变化|怎么样|情况|多少|一样|一样吗){0,7}",q):
            return area


def follow(d,q):
    v=d.view.get("versionReview")
    pair=d.compare_view
    if not v or not pair or d.pending:
        return
    pair.verify(d)
    from .turns import NEXT,PREV,SIMPLE,ORDINAL,number
    text=re.sub(r"\s+","",q)
    area=v["area"]
    if re.fullmatch(r"(?:返回|回到|退回|回去)(?:上一级|上一层|这组|刚才的图|列表|这一组|上一步)?",text):
        return d.back()
    if re.fullmatch(r"(?:回到|返回|查看|显示|看|重看|回看)(?:版本|方案|对比|比较|两侧|刚才的|差异|变化)*(?:总览|汇总|概览|对比图)",text):
        return overview(d,pair)
    category=_filter(text)
    if category:
        if area=="overview":
            d.remember()
        return listing(d,pair,category)
    if re.fullmatch(r"(?:请|看|核对|打开|展开|查看|比较|详细看|只看|本组|这组)*"+ORDINAL+
                    r"(?:变化|对照|差异|详情|明细|的端点|接线|连接|具体改了什么|具体变化)?",text):
        pos=number(re.search(ORDINAL,text)[1])-1
        if not 0<=pos<len(d.view["nodes"]) or v["detail"]:
            return d.say("请从当前组内选一项，或返回对比清单。")
        d.remember()
        if area=="overview":
            key=d.view["nodes"][pos]["id"]
            if key=="none":
                return d.say("当前没有这一类变动。")
            return listing(d,pair,"values" if key.startswith("value") else key)
        return detail(d,pair,area,v["offset"]+pos,v["width"])
    if re.fullmatch(r"(?:请|再|继续|看|换|显示|翻到)*(?:"+NEXT+"|"+PREV+r")",text):
        step=(1 if v["detail"] else v["width"])*(1 if re.search(NEXT,text) else -1)
        pos=v["offset"]+step
        if not 0<=pos<v["total"]:
            return d.say("这一侧没有更多记录。")
        if v["detail"]:
            return detail(d,pair,area,pos,v["width"])
        return listing(d,pair,area,pos,v["width"])
    if re.fullmatch(r"(?:请|这里|还是)*(?:"+SIMPLE+r")",text):
        d.simple=True
        return listing(d,pair,area,(v["offset"]//_width(d))*_width(d))
