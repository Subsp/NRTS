"""Keep design identity and material assertions distinct in a single spoken investigation."""
import json
from pathlib import PurePosixPath
import re

from .. import layout, model_board, refresh
from ..kernel import require
from .board import Board, hit
from .scenes import cards, compact, node

REASONS={
    "matched":"身份一致",
    "matched_without_property":"型号可用，参数或单位待核",
    "different_snapshot":"设计文件快照不同",
    "different_scope":"不属于当前板或版图",
    "missing_key":"缺少原生身份或快照",
    "ambiguous_ref":"位号重名且身份不全",
    "unresolved_component":"无法在此图唯一定位",
    "mixed_configurations":"多个版本或构型混在一起",
    "competing_rows":"同一器件存在多条主张",
    "invalid_row":"该行字段不合法",
    "reference_mismatch":"位号与原件不符",
    "quantity_not_single":"数量不能对应单件",
}
USABLE={"matched","matched_without_property"}
OUTSIDE={"different_snapshot","different_scope"}
MATERIAL=r"物料|料表|用料|配料|(?<!端口)清单|标注型号|bom(?![A-Za-z0-9_])|按表|\.(?:csv|xlsx)(?![A-Za-z0-9_])"
RETAG=r"补全|补入|补上|重新匹配|重验|复核|复验|重新核验|更新型号|补充|合入|更新物料|同步物料|按新表|重新关联"
BUILD=r"建模|入模|建成|加入草稿|生成(?:模型|拓扑|设计)|构建|建立(?:拓扑|连接|模型)|写入|补充型号|补全型号|合入|融合|导入版图"
SKIP=r"先不|不要|不用|不想|别|只(?:看|查|核对)|暂缓|不写"
WHY=r"为什|为何|原因|还缺|没能|哪些|哪几|哪一|哪行|哪条|遗漏|详情|未解|待核|待查|待补|隔离|没对上|冲突|歧义|对不上|没入模|没采用|没匹配|范围外|范围不符|不属于|已匹配|可采用|通过的|看明细|逐行|没合入|^看.*行|哪项"
BACK=r"回到预览|返回预览|看提议|回到提议|回到摘要|返回摘要|回到汇总|返回汇总"
ROW=r"第?\s*(\d+)\s*行"


def tables(d):
    if not d.lib or not d.config.get("draft"):
        return {}
    return {doc:d.source_name(doc) for doc,b in d.state["bindings"].items()
            if b.get("snapshot") and b["ext"] in (".csv",".xlsx") and not b.get("schedules")}


def locate(d,doc,*,auto=True):
    names=tables(d)
    from ..source_choice import file_hits
    matches=file_hits(names,doc)
    if not matches and not re.search(r"\.(?:csv|xlsx)(?![a-zA-Z0-9_])",doc,re.I):
        matches=[k for k,t in names.items() if hit(PurePosixPath(t).stem,doc)]
        if auto and not matches and len(names)==1:
            matches=list(names)
    return matches


def line(entry):
    loc=entry["locator"]
    sheet=loc.get("sheet","")
    return (sheet+" " if sheet and sheet!="CSV" else "")+"第 "+str(loc["row"])+" 行"


def facts(summary):
    n=summary["typed"]
    excluded=sum(c for k,c in summary["counts"].items() if k in OUTSIDE)
    partial=summary["counts"].get("matched_without_property",0)
    skipped=summary["total"]-n-excluded
    return n,partial,skipped,excluded


def groups(summary):
    n,partial,skipped,excluded=facts(summary)
    rows=[node("usable","可采用型号",f"{n} 个器件"+(f" · 其中 {partial} 个参数待核" if partial else ""))]
    if skipped:
        rows.append(node("unresolved","身份或构型待核",f"{skipped} 行",tone="warning"))
    if excluded:
        rows.append(node("outside","其他快照或版图",f"{excluded} 行 · 不采用"))
    if summary["untyped"]:
        rows.append(node("untyped","版图上缺少型号依据",str(summary["untyped"])+" 个器件"))
    return rows


def headline(summary):
    n,partial,skipped,excluded=facts(summary)
    text=f"核对 {summary['total']} 行，可采用 {n} 个型号。"
    if partial:
        text+=f"其中 {partial} 项参数待核。"
    if skipped or excluded:
        text+=f"{skipped} 行待核，{excluded} 行范围不符。"
    return text


def overlay(board):
    """Only enrich via the exact compiled, reconstructed member and current authorized bytes."""
    d=board.d
    board.bound={}
    board.model_ids={}
    design=board.design
    entries=[e for e in model_board.catalog(d.state) if e["doc"]==design["doc"] and e["member"]==design["member"]]
    board.modeled=bool(entries)
    board.awaiting=False
    if not entries:
        return
    require(len(entries)==1,"model_board.identity","member")
    from ..layout_update import members,pending
    _,ids=members(d.state,design["doc"],design["member"])
    if pending(d.state,ids):
        board.awaiting=True
        return
    result=model_board.project(d.w,d.state,**design)
    board.pad_nets=pad_nets(d.state,design,result)
    # The diagram indexes component endpoints. A free pad still belongs to
    # its network, even when that network has no component endpoints at all.
    links=result["connections"]
    board.modeled_counts=dict(modeledMemberships=len(links),
                              modeledNetworksWithPads=len({r["net"] for r in links}),
                              modeledStandaloneMemberships=sum(r["part"] is None for r in links))
    ids={v["id"]:v["record"] for v in result["components"]}
    board.model_ids={record:uid for uid,record in ids.items()}
    if "netScope" in result:
        scope=result["netScope"]
        included=set(ids.values())
        use={e["part"] for n in board.pad_nets for e in n["ends"]}
        require(use==included and included<=board.source_parts.keys() and len(included)==len(ids)
                and len(included)+scope["outside"]["components"]==len(board.source_parts)
                and set(scope["networks"])=={n["id"] for n in board.pad_nets},
                "model_board.identity","selected network components")
        board.net_scope=scope
        board.model_parts={k:board.source_parts[k] for k in included}
    else:
        require(set(ids.values())==set(board.parts),"model_board.identity","components")
    for doc,b in d.state["bindings"].items():
        links=[x for x in b["links"] if x.get("origin")=="layout_schedule" and x["id"] in ids]
        if not links:
            continue
        refresh.read(d.lib,d.key,d.state,doc)
        for x in links:
            uid=ids[x["id"]]
            require(x["component"]==uid and uid not in board.bound,"model_board.identity","material")
            board.bound[uid]=dict(fields=x["fields"],doc=doc,sha=b["sha256"],index=x["index"])
            board.parts[uid]["scheduleModel"]=x["fields"]["model"]


def pad_nets(state,design,projection):
    """Compiled membership is independent of mapsPinToPad and cannot authorize pin claims."""
    index={link["record"]:link["index"] for link in state["bindings"][design["doc"]]["links"]
           if link.get("origin")=="layout" and link.get("role")=="Pad"}
    pads={p["id"]:p for p in projection["pads"]}
    parts={c["id"]:c["record"] for c in projection["components"]}
    nets={n["id"]:dict(id=n["record"],name=n["label"] or "未命名网络",line=n["line"],ends=[])
          for n in projection["nets"]}
    for record in projection["connections"]:
        pad=pads[record["pad"]]
        require(pad["record"] in index,"model_board.evidence","pad")
        if record["part"] is None:
            nets[record["net"]].setdefault("standalone",[]).append(
                dict(pad=pad["record"],number=pad["label"],line=pad["line"],index=index[pad["record"]]))
            continue
        nets[record["net"]]["ends"].append(dict(pad=pad["record"],part=parts[record["part"]],
            number=pad["label"] or "未标号",line=pad["line"],index=index[pad["record"]]))
    return [n for n in nets.values() if n["ends"]]


def model(part):
    label=part["label"].get("model")
    schedule=part.get("scheduleModel")
    if not schedule or schedule==label:
        return label
    if not label:
        return schedule
    return "图 "+label+" · 表 "+schedule


class Inquiry:
    def __init__(self,d,schedule,build=False):
        self.design=dict(d.pcb.design)
        self.schedule=schedule
        self.sha=d.state["bindings"][schedule]["sha256"]
        self.title=PurePosixPath(d.source_name(schedule)).name
        self.revision=d.rev
        self.offset=0
        self.filtered=None
        self.build=build
        self.check(d)
        self.report=layout.audit_rows(d.w,d.rev,self.design["doc"],self.design["sha"],self.design["member"],
                                      schedule,self.sha)
        self.entries=self.report.pop("results")
        for entry,rec in zip(self.entries,d.w.source_rows(d.state["sources"][schedule]),strict=True):
            fields=json.loads(rec["text"])
            entry["fields"]={k:fields.get(k,"") for k in ("model","board","version","property","value","unit")}
        self.check(d)

    def check(self,d):
        require(d.pcb and d.pcb.design==self.design and self.revision==d.rev,"edit.conflict",d.rev)
        d.pcb.check()
        refresh.read(d.lib,d.key,d.state,self.schedule)

    def summary(self,d):
        self.filtered=None
        d.proofs=[]
        d.original=""
        d.view=cards(self.title,groups(self.report),limit=d.limit,note="仅核对设计，不推定实装。")
        more=("可以让我解释任意位号或待核原因。" if self.report["typed"] else
              "没有可唯一对应的型号，不能按此表建模。")
        return d.say(headline(self.report)+more)

    def start(self,d):
        from .mutations import propose
        self.check(d)
        if not self.report["typed"] or not self.build:
            return self.summary(d)
        kind="retag" if d.pcb.modeled else "matched_layout"
        return propose(d,dict(kind=kind,schedule=self.schedule,**self.design))

    def details(self,d,q):
        self.check(d)
        find=lambda pat:re.search(pat,q,re.I)
        results=self.entries
        heading="全部物料行"
        if find(r"范围外|其他快照|范围不符|不属于|别的版图|别的版本"):
            results=[r for r in results if r["status"] in OUTSIDE]
            heading="范围不符"
        elif find("已匹配|可采用|通过的|有效行|成功的"):
            results=[r for r in results if r["status"] in USABLE]
            heading="可采用的型号"
        elif find("待核|待补|待查|问题|歧义|隔离|未解|冲突|不确定|有误"):
            results=[r for r in results if r["status"]!="matched" and r["status"] not in OUTSIDE]
            heading="需要继续核对"
        elif find("没入模|没采用|没(?:有)?匹配|拒绝|未匹配|不采用|没合入|没对上"):
            results=[r for r in results if r["status"] not in USABLE]
            heading="未采用"
        refs={r["ref"] for r in self.entries if r["ref"] and hit(r["ref"],q)}
        if refs:
            results=[r for r in results if r["ref"] in refs]
        elif find(r"(?<![a-z0-9_])[A-Z]{1,6}\d+(?![a-z0-9_])"):
            results=[]
        if m:=find(ROW):
            results=[r for r in results if r["locator"].get("row")==int(m[1])]
        if not results:
            self.filtered=None
            d.proofs=[]
            return d.say("此表在当前筛选范围内没有这样的记录。未改变工程或提议。")
        self.filtered=heading,results
        return self.page(d,0)

    def page(self,d,offset):
        self.check(d)
        heading,results=self.filtered
        if not 0<=offset<len(results):
            return d.say("这一侧没有更多物料行。")
        self.offset=offset
        display=[]
        for r in results[offset:offset+d.limit]:
            fields=r["fields"]
            title=(r["ref"] or "位号缺失")+" · "+(fields["model"] or "型号缺失")
            status=r["status"]
            label=REASONS[status]
            if status=="matched" and fields["property"]:
                label+=" · "+fields["property"]+" "+fields["value"]+" "+fields["unit"]
            ident=d.pcb.parts.get(r.get("component"))
            if ident:
                label+=f" · 图行 {ident['line']}"
            display.append(node(str(r["index"]),title,label,tag=line(r),
                                tone="warning" if status not in USABLE or status=="matched_without_property" else ""))
        d.proofs=[dict(doc=self.schedule,sha=self.sha,index=r["index"]) for r in results[offset:offset+d.limit]]
        d.steps=[]
        d.proof_index=0
        d.original=""
        d.view=cards(heading,display,limit=d.limit,note=f"{self.title}　{offset+1}–{offset+len(display)} / {len(results)}")
        d.view["omitted"]=len(results)-len(display)
        msg=(line(results[0])+"，"+REASONS[results[0]["status"]] if len(results)==1 else f"共 {len(results)} 行。可以指明表格行号查看原记录")
        if d.pending:
            msg+="。仍在预览，确认范围不随筛选改变"
        return d.say(msg+"。")


def audit_turn(d,q):
    """Investigating an existing review never changes its write set or confirms it."""
    from . import analysis
    from .turns import NEXT,PREV,SIMPLE
    i=d.material
    if not i or not d.pcb or i.design!=d.pcb.design:
        return
    if d.pending and d.pending.get("job",{}).get("kind") not in ("matched_layout","retag"):
        return
    has=lambda pattern:re.search(pattern,q,re.I)
    if has(r"取消|放弃|不要|先别|不批准|不确认|确认|同意|采纳|批准|执行吧|按这个|不执行|不写|不做|别做|不给|算了"):
        return
    if has(BACK):
        i.check(d)
        if d.pending:
            p=d.pending
            i.filtered=None
            d.proofs=[]
            d.original=""
            d.view=cards(p["title"],p["rows"],note=p["note"],limit=d.limit)
            p["offset"]=0
            return d.say(headline(i.report)+"仍是同一份提议，尚未写入。")
        return i.summary(d)
    if i.filtered and d.view["kind"]=="quote" and has(NEXT+"|"+PREV):
        i.check(d)
        return analysis.more(d,q,1 if has(NEXT) else -1)
    if i.filtered and has(NEXT+"|"+PREV+"|"+SIMPLE) and not has("原文|原件|引用"):
        if has(SIMPLE):
            d.simple=True
            return i.page(d,i.offset)
        return i.page(d,i.offset+(d.limit if has(NEXT) else -d.limit))
    if has("原文|原行|原件|原记录|依据|引用|出处") and (has("物料|表格|这行|该行") or i.filtered):
        i.check(d)
        if has(ROW) or any(hit(e["ref"],q) for e in i.entries if e["ref"]):
            r=i.details(d,q)
            if not i.filtered or len(i.filtered[1])!=1:
                return r
        if i.filtered:
            return analysis.reference(d,offset=d.proof_index+1 if has("下一个|下一条|下一份") else 0)
    if (has(WHY) or has(ROW) or has("物料表里的|物料表中|表里的|表上")) and not has("同网|端子|换版|刷新|正式端口|更换|切到|打开.*版图|回到.*图|版图第"):
        if has("物料|表格|本表|清单|匹配|行|待核|待查|待补|冲突|明细|隔离|采用|范围不符|入模|没合入|未解|歧义|理由|原因|补证|怎么回事") or d.pending:
            return i.details(d,q)


def route(d,q):
    from . import mutations
    from .designs import choose,design_files,identify
    from .turns import NEXT, PREV, page, number
    has=lambda p:re.search(p,q,re.I)
    if d.table_request and d.pcb:
        if has(NEXT+"|"+PREV):
            return page(d,1 if has(NEXT) else -1)
        mode_build=d.table_request["build"]
        d.table_request=None
        chosen=locate(d,q,auto=False)
        if m:=has(r"第\s*([零一二三四五六七八九十两\d]+)\s*(?:张|份|个|项)"):
            pos=number(m[1])-1
            if d.paging and d.paging[0]=="tables" and 0<=pos<len(d.view["nodes"]):
                chosen=[d.view["nodes"][pos]["id"]]
        if len(chosen)==1 and not has("取消|不用|只看版图|切换|回到|返回|换版"):
            d.paging=None
            d.material=Inquiry(d,chosen[0],mode_build)
            return d.material.start(d)
    wants_table=bool(has(MATERIAL))
    build=bool((has(BUILD) or (wants_table and has(RETAG))) and not has(SKIP))
    bare=bool(has(r"只(?:用|按|根据|导入|建立|生成|构建|做)?.{0,5}版图|不(?:用|含|要|加|考虑)物料|仅(?:按|用|根据|导入)?.{0,5}版图"))
    if d.material and d.pcb and build and not wants_table and not bare and not has("整机|流程|状态机|新建工程|系统"):
        if d.material.design==d.pcb.design and has("按.*(?:刚才|本次|结果|这些|匹配)|就用|对应|采用|可用|^建模|合入"):
            d.material.build=True
            return d.material.start(d)
    if (has("只问|先取消|取消|先不建|换个问题|不用了")):
        d.design_request=None
        return
    if not (wants_table or (build and (d.pcb or has("版图"))) or d.design_request):
        return
    if has("表格换版|刷新|更新资料|更换资料|替换资料|换版|换文件|重扫|扫描资料|重新扫描"):
        return
    if not d.pcb and not d.design_request and not design_files(d):
        return
    if not d.config.get("draft"):
        return d.say("这里只允许查看设计原件。没有修改工程，也没有推断实物型号。")
    if d.design_request:
        plan=d.design_request
        if has(NEXT+"|"+PREV):
            return page(d,1 if has(NEXT) else -1)
        d.design_request=None
        if has("取消|换成|不做|返回|回到|只看|先不|重新|不用|查看.*端口"):
            return
        if not d.member_doc:
            return
        result=choose(d,d.member_doc,q)
        if not d.pcb:
            d.design_request=plan
            return result
        q=plan
        wants_table=bool(has(MATERIAL))
        build=bool((has(BUILD) or (wants_table and has(RETAG))) and not has(SKIP))
        bare=bool(has("只.*版图|不(?:用|含|要|加|考虑)物料|仅.*版图"))
    else:
        docs=identify(d,q)
        if len(docs)>1:
            return d.say("有多份设计符合这个名称。请先说明完整文件名和版图。")
        if not docs and not d.pcb and len(design_files(d))==1:
            docs=list(design_files(d))
        if docs and (not d.pcb or d.pcb.design["doc"]!=docs[0] or has(r"PCB\w+|版图第\d+行")):
            result=choose(d,docs[0],q)
            if not d.pcb:
                d.design_request=q if d.member_doc else None
                return result
    if not d.pcb:
        return d.say("需要明确选择一张版图。请说出设计文件名称和图名，或让我列出设计文件。")
    d.pcb.check()
    if build and d.pcb.net_scope:
        return d.say("此处只建了局部网络。可以查原件或指定另一网络补入，不会覆盖整个版图或补入未核实的物料。")
    if build and d.pcb.modeled and not (wants_table and has(RETAG) and not bare):
        return d.say("此版图已经入模。可继续核对物料或查原件，不会自动覆盖已有模型。")
    names=tables(d)
    if build and not bare and not wants_table and has("网|端子|焊盘") and not has("整板|整张|整幅"):
        return d.say("局部请求不能扩大为整板建模。请先核对所选网络的端点和缺口。")
    if build and (bare or (not wants_table and not names)):
        return mutations.propose(d,dict(kind="layout",**d.pcb.design))
    if not names:
        return d.say("找不到已授权且含物料字段的表格。不能根据位号猜型号。可以仅按版图建模。")
    selected=locate(d,q)
    if not wants_table and not bare and len(names)==1:
        selected=list(names)
    if len(selected)!=1:
        d.menu=[node(doc,n,"已授权物料表") for doc,n in sorted(names.items(),key=lambda x:x[1])]
        d.paging=("tables",0,len(d.menu))
        d.view=cards("请指定物料表",d.menu,limit=d.limit)
        d.table_request=dict(build=build)
        return d.say(f"有 {len(names)} 份表格。请指定一份文件名，避免混入其他构型。")
    d.task="G1"
    d.material=Inquiry(d,selected[0],build)
    if not build and has(ROW+"|"+WHY):
        result=d.material.details(d,q)
        if has("原文|原件|引用|原记录") and d.material.filtered and len(d.material.filtered[1])==1:
            from . import analysis
            return analysis.reference(d)
        return result
    return d.material.start(d)


def updates(r):
    def describe(row):
        if not row:
            return "未绑定"
        x=row["fields"]
        return " ".join(filter(None,(x["model"],x.get("value"),x.get("unit"))))
    return [node(c["component"],c["after"]["fields"]["ref"],describe(c["before"])+" → "+describe(c["after"]),
                 tag=line(c["after"])) for c in r["changes"]]
