"""Read the independent source rows of an unresolved native parent without assigning it."""
import re

from ..kernel import Problem,require
from .scenes import node,scene

PARENTS={"native.parent_ambiguous","native.parent_unresolved"}
MISSING={"issue.ambiguous","issue.missing","issue.no_line","issue.member","issue.range"}


def _load(d,spec):
    row=d.lib.issue_reader(d.key).read(d.w,d.rev,spec["key"],spec.get("scope"))
    scope=row["target"]["issue"]
    require(row["code"]==spec["kind"] and scope["doc"]==spec["doc"] and row["status"]=="unresolved",
            "issue.stale","unrelated document")
    return row


def page(g,pos):
    """Resolve only the visible page, preserving any failed row as a gap."""
    for i in range(pos,min(pos+g.d.limit,len(g.rows))):
        spec,_=g.rows[i]
        try:
            r=_load(g.d,spec)
        except Problem as exc:
            if exc.code not in MISSING:
                raise
            spec["unlocated"]=True
            g.rows[i]=(spec,node(spec["key"],"归属待核","无法唯一回查原行",tag="保留待查",tone="warning"))
            continue
        spec["scope"]=r["target"]["issue"]
        label=r["context"]["title"] or "未命名设计"
        refs=r["records"]
        loc="、".join(str(x["line"]) for x in refs[:3])
        name="原件第 "+loc+" 行"+("等" if len(refs)>3 else "")
        g.rows[i]=(spec,node(spec["key"],label,name,tag=f"{len(refs)} 条依据",tone="warning"))


def quote(g,spec,j=0,start=0):
    d=g.d
    if spec.get("unlocated") or not spec.get("scope"):
        return d.say("这条归属记录没有唯一可复核的原行。保留待查。")
    r=_load(d,spec)
    n=len(r["records"])
    if not 0<=j<n:
        return d.say("这条归属问题没有更多原行。可以返回查看其他记录。")
    src=r["records"][j]
    text=src["excerpt"]
    if not 0<=start<len(text):
        return d.say("已到这条原行的摘录边界。未替换为其他记录。")
    title=r["context"]["title"] or "未命名设计"
    explanation=("原件中有多条归属声明，未代选上级。" if r["code"]=="native.parent_ambiguous" else
                 "未能核实唯一上级，不能借用同名板。")
    scope=spec["scope"]
    v=scene(f"{title} · 原件第 {src['line']} 行",kind="quote",note=explanation)
    v["quote"]=text[start:start+185]
    v["unresolved"]=dict(level="original",subtitle=f"归属待查 · 依据 {j+1} / {n}",
        count=len(v["quote"]),offset=start,total=len(text),truncated=src["truncated"],moreLines=n,
        occurrence=r["context"]["member"],lineIdx=j,archive=src["archive"],line=src["line"],
        file=d.source_name(scope["doc"]),sha=scope["sha"],member=scope["member"],
        label=title,explanation=explanation,parent=True)
    g.origin=spec
    d.view=v
    d.proofs=[]
    d.original=""
    hint="还可看下一行。" if j+1<n else ""
    if src["truncated"]:
        hint+="仅展示原行前段。"
    return d.say(f"已核对第 {src['line']} 行。"+explanation+hint)


def turn(g,q):
    info=g.d.view.get("unresolved",{})
    if not info.get("parent"):
        return
    row=info["lineIdx"]
    start=info["offset"]
    if re.fullmatch(r"(?:请|查看|看|打开|查)?(上一行|下一行|另一条归属声明|下一条依据|上一条依据)",q):
        return quote(g,g.origin,row+(-1 if "上" in q else 1))
    if re.fullmatch(r"(?:请|查看|看)?(?:上一页|下一页|继续看原文)(?:原文)?",q):
        return quote(g,g.origin,row,start+(-185 if "上一页" in q else 185))
    if re.fullmatch(r"(?:复查|查看|看|重新看)?(?:这条|该条)?(?:原文|原件|原行|依据)",q):
        return quote(g,g.origin,row,start)
