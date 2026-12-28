"""Explain the selected interface, never a verdict borrowed from another connection."""
from dataclasses import replace
import re

from .. import feasibility
from ..dialog.analysis import unit
from .state import Focus, words

WORDS=frozenset("""为什么 为啥 怎么 哪条 哪些 根据什么 凭什么 能否 有没有 是否 哪里 为何
还能 重新 请 帮我 给我 这个 这条 它 这 当前 所选 选中 选中的 该
连接 关系 接口 端口 线 会 可以 能 的 有 算 判断
确定 是 没 未 不 已 通过 符合 满足 违反 核验 检查
校验 检验 验证 约束 规则 要求 兼容 适配 可用 可行 可行性 适用
冲突 超限 通过了 通过的 起作用 了 吗 呢 呀 结果 是什么 依据
是否满足 的原因 原因 数值 参数 问题 如何 这样 不了 有效 能不能 怎么回事
算是 不满足 为什么是 说 判定 给出 不过 有问题""".split())
LABELS={"==":"应等于","<=":"不应超过",">=":"不应低于"}
PARAMETERS={"shaftDiameter":"轴径","requiredBore":"孔径","beamDiameter":"光束直径",
            "specifiedBeamDiameter":"要求直径","voltageDelivered":"输出电压","voltageLimit":"允许电压",
            "pressureDelivered":"供压","pressureLimit":"允许压力","dataBits":"数据位宽",
            "acceptedBits":"接收位宽","temperature":"温度","minimumTemperature":"温度下限"}
RESULT={"satisfied":"满足","violated":"违反","undecided":"未知","not_applicable":"不适用"}


def current(desk,q):
    """Never use the default item to interpret a question about a different named relation."""
    g,d=desk.g,desk.d
    if not re.search("核验|校验|检验|验证|通过|兼容|适用|适配|可行|满足|违反|超限|冲突|检查.*参数",q):
        return
    if len(q)>108:
        return
    # Anchor only exact named checks; generic model-wide questions remain with the worker.
    name=re.fullmatch(r"(?:请|帮我)?(?:核验|校验|检查|验证|分析)(.+?)(?:的接口|的参数|的可行性|的约束|是否兼容|是否可行|能否通过校验)?",q)
    key=(d.view.get("selection") or {}).get("id")
    if name:
        hits=[k for k in g.bonds if words(name[1]) in (words(g.title(k)),words(g.items[k]["path"]),words(g.items[k]["name"]))]
        if len(hits)>1:
            return d.say("存在多条同名关系，请先指定所属部件和端口。")
        if hits:
            key=hits[0]
        elif not _selected_question(q):
            return
    elif not _selected_question(q):
        return
    if key not in g.bonds:
        if re.search("校验|核验|检验|验证|通过|违反",q):
            return d.say("请说出要核对的具体连线，或让我检查整个模型。结构成立无法单独证明参数兼容。")
        return
    edge=g.bonds[key]
    left,right=edge["left"],edge["right"]
    a,b=(g.items[k].get("definition") for k in (left,right))
    text=g.title(key)+"。"
    if a and a==b and a in g.items:
        text+="两端同为"+g.title(a)+"。"
    else:
        text+="两端的连接已声明。"
    check=feasibility.interfaces(d.w,d.rev,library=d.lib,key=d.key,scope_file=g.book.scope_file,connection=key)
    record=dict(connection=key,endpoints=[left,right],portTypes=[a,b],scope="model",
                physicalApplicability="unknown",status=check["status"],rows=[])
    if not check["rows"]:
        text+="未声明可核对的成对参数，兼容性未知。"
        record["status"]="undecided"
    else:
        lines=[]
        for r in check["rows"]:
            params=r["parameters"]
            first,second=(PARAMETERS.get(k,k) for k in r["roles"])
            line=first+LABELS[r["op"]]+second+"。"
            if len(params)==2 and r.get("reason") not in ("missing_role","ambiguous_role"):
                for p,title in zip(params,(first,second)):
                    value=unit(p.get("value"))
                    if value!="未知" and r["domain"]=="software":
                        value+=" 位"
                    line+=title+" "+value+"，"
            else:
                line+="参数未唯一确定，"
            line+="结论"+RESULT.get(r["status"],"未知")+"。"
            lines.append(line)
            record["rows"].append(dict(domain=r["domain"],status=r["status"],reason=r.get("reason"),op=r["op"],
                values=[p.get("value") for p in params],references=[p["id"] for p in params],statement=line))
        text+="".join(lines)
    text+="实物适用性未核实。"
    focus=(replace(desk.f,key=key,source=True,citation=0) if key in [e["id"] for e in d.view["links"]]
           else Focus("generic",section="direct",key=key,pair=(left,right),source=True))
    if (d.view.get("selection") or {}).get("id")!=key and not any(e["id"]==key for e in d.view["links"]):
        idx=next(i for i,k in enumerate(sorted((k for k,e in g.bonds.items()
              if {e["left"],e["right"]}=={left,right}),key=lambda k:(g.items[k]["path"],g.items[k]["file"]))) if k==key)
        focus=replace(focus,slice=idx//(3 if d.simple else 6))
    result=desk.show(focus,text)
    if (result["scene"].get("selection") or {}).get("id")!=key:
        return d.say("当前组里未能唯一定位这条连接，请指定两端后再查。")
    # Values are usable only after the operating-profile check has re-opened its
    # source dependencies. Keep declarations separate from executed results.
    d.view["inspection"]=record
    if check.get("reason") not in ("source_changed","incomplete_circuit"):
        for key in dict.fromkeys(ref for row in record["rows"] for ref in row["references"]):
            loc=g.source(key)
            if loc.get("available"):
                d.view["evidence"].append(dict(id=key,title=g.book.path(key,3),origin=loc,text=loc["text"],
                                               source=f'{loc["file"]} · 第 {loc["line"]} 行'))
    d.task="F1"
    return result


def _selected_question(q):
    # Match a sequence of complete tokens without nested regular-expression backtracking.
    if not re.search("这|当前|它|该|所选|选中|为什么|为啥|凭什么|为何|如何|通过|什么|能否|有没有|是否",q):
        return False
    stop={0}
    for pos in range(len(q)):
        if pos in stop:
            stop.update(pos+len(token) for token in WORDS if q.startswith(token,pos))
    return len(q) in stop
