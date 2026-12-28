"""Local review of a source change. Raw excerpts never enter model receipts."""
from .scenes import cards,node


ACTIONS={"replace":"更新副本","converged":"双方内容已一致","snapshot":"仅快照更新",
         "snapshot_local":"保留本地编辑"}
BLOCK={"seed.rule":"原有约束或需求被改写，需另行审查设计意图",
       "constraint.violated":"存在违反的约束","native.intent_mismatch":"受保护路径变化",
       "seed.evidence":"原有证据或待核项会发生变化"}


def interval(span,side):
    start=span["first"]
    n=span[side]
    if not n:
        return "此处无对应行"
    return f"第 {start} 行" if n==1 else f"第 {start} 至 {start+n-1} 行"


def line(value):
    text=" ".join(value.split())
    if len(text)>64:
        text=text[:28]+"…"+text[-35:]
    return text or "空行"


def describe(r):
    impact=r["impact"]
    checks=r["checks"]
    rows=[]
    for i,change in enumerate(impact["changes"]):
        sample=change["sample"]
        prefix=str(i)+"/"
        rows.append(node(prefix+"unit",change["name"],change["previous"]+" → "+change["incoming"],
                         tag=ACTIONS[change["action"]]))
        if sample:
            span=sample["span"]
            for side,attr,title in (("local","left","本地"),("incoming","right","新版")):
                n=span[side]
                rows.append(node(prefix+side,title+" · "+interval(span,side),
                             line(sample[attr]) if n else "无",tag="首行节选" if n>1 else ""))
    for name in impact["retainedUnits"]:
        if not any(change["name"]==name for change in impact["changes"]):
            rows.append(node("keep/"+name,name,"原件未改，不覆盖本地副本",tag="保留本地编辑"))
    for name in impact["dependentUnits"]:
        rows.append(node("related/"+name,name,"依赖范围内，已重新编译",tag="关联复核"))
    msg=(f"拟更新 {impact['updated']} 份来源快照，替换 {impact['replaced']} 个单元。"
         f"关联复核 {impact['dependent']} 个，保留 {impact['retained']} 个本地编辑单元。")
    if checks["undecided"] or checks["not_applicable"]:
        msg+=f"约束待核 {checks['undecided']} 条，不适用 {checks['not_applicable']} 条。"
    if r["blocked"]:
        msg+="、".join(BLOCK[c] for c in r["blocked"])+"，不能写入。"
    note=f"原件只读 · 约束满足 {checks['satisfied']} 条 · 差异范围可包含未变行"
    return "原生模型换版",msg,rows,note,r["eligible"]


def show(d,a):
    rows=[]
    for k,label in (("local","本地草稿"),("incoming","当前原件")):
        side=a[k]
        for i,text in enumerate(side["lines"]):
            rows.append(node(k+str(i),label+" · 第 "+str(side["first"]+i)+" 行",line(text),
                             tag="节选" if len(text)>64 else ""))
        if not side["lines"]:
            rows.append(node(k,label,"这一段没有对应行"))
    d.task="G3"
    d.view=cards(a["name"]+" · 变动范围",rows,limit=len(rows),
                 note="本地与当前原件 · 行范围可能包含未改内容 · 不推断语义等价")
    if a.get("literal"):
        info=a["info"]
        d.view["sourceContrast"]=contrast(a["name"],info["policy"],info["span"],a["literal"],
                                          a["local"]["lines"][0],a["incoming"]["lines"][0])
        d.view["note"]="同一参数的设计声明 · 未改动草稿或原件"


def contrast(name,op,span,change,left,right,*,pending=False,blocked=False):
    """Prioritize typed declarations in the canvas. Keep the source excerpts for review."""
    from .versions import display
    def side(key,text):
        return dict(value=display(dict(value=change[key],unit=change["unit"])),text=text)
    return dict(name=name,line=span["first"],path=change["path"],conflict=op=="conflict",
                pending=pending,blocked=blocked,
                local=side("before",left),incoming=side("after",right))


def decorate(d,result):
    impact=result["impact"]
    d.view["unitReview"]=dict(updated=impact["updated"],direct=impact["direct"],retained=impact["retained"],
                              dependent=impact["dependent"],checks=result["checks"],blocked=result["blocked"])
    if impact["updated"]!=1 or impact["retained"] or impact["dependent"]:
        return
    entry=impact["changes"][0]
    if entry.get("literal"):
        sample=entry["sample"]
        d.view["sourceContrast"]=contrast(entry["name"],entry["action"],sample["span"],entry["literal"],
                                           sample["left"],sample["right"],pending=result["eligible"],
                                           blocked=bool(result["blocked"]))
