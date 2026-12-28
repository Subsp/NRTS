"""Review existing gaps from the current revision, with exact design records and byte checks."""
from collections import defaultdict
import json
from pathlib import PurePosixPath
import re

from .. import refresh
from ..source_choice import file_hits
from ..kernel import packed,require
from . import analysis,parent_proof
from .scenes import node,cards
from .readings import location

REGISTER="schedule.unresolved"
WHY={
    "conflict":"同一编码的声明不一致", "parent":"缺少可用的上级设备", "cycle":"设备归属成环", "depth":"归属层数超限",
    "context":"适用范围不全","literal":"字段格式不合法","identity":"缺少明确身份","quantity":"数量不能对应唯一对象",
    "quantity_value":"参数数值或量纲不明确","endpoint":"连接端点未能定位","domain":"领域未确认","relation":"关系类型或载荷不清",
    "internal":"器件内部与外部连接混淆","terminal_type":"端口类型冲突","circuit":"未能确认通路",
    "operating_scope":"缺少必要的工况与依据","terminal_circuit":"同一端口承担矛盾角色",
    "parameter_target":"参数目标不唯一","parameter_role":"没有确认参数用途","parameter_unit":"单位不适用",
    "parameter_value":"参数值不可用","parameter_owner":"参数不能归到该对象","parameter_conflict":"同一用途的数值证据冲突",
}
REGISTER_ASK=r"没(?:有)?(?:加入|建模|计入|入模)|哪些行|哪些.{0,6}(?:未纳入|没建|没进|跳过|排除|没用)|未加入|暂不建模|跳过的|归属缺失|为什么不建|隔离了|不建模的|冲突行"


def register_rows(d,doc,entries):
    """Recover an exact rejected row, never an old index against a new spreadsheet."""
    from .. import assembly
    sha,_=refresh.read(d.lib,d.key,d.state,doc)
    rows=list(d.w.source_rows(d.state["sources"][doc]))
    result=[]
    for item in sorted(entries,key=lambda e:e["detail"].get("index",-1)):
        detail=item["detail"]
        group=detail["group"]
        stored=d.state.get("assemblies",{}).get(group,{})
        original=item.get("preview_sha",stored.get("inputs",{}).get(doc))
        label=detail.get("key") or "未署名记录"
        if sha!=original:
            result.append((item,label,"换版前的记录，需先重新核对",None))
            continue
        idx=detail["index"]
        require(type(idx) is int and 0<=idx<len(rows),"source.locator",doc)
        row=rows[idx]
        require(row["locator"]==detail["locator"] and row.get("table")==detail["table"]
                and assembly.fingerprint(assembly.context(row))==group,
                "source.locator",doc)
        why=WHY.get(detail["reason"],"尚未确认")
        result.append((item,label+" · "+location(row["locator"]),why,dict(doc=doc,index=idx,sha=sha)))
    return result


def preview_rows(d,review):
    """Resolve larger selections as needed without truncating the preview at its sample size."""
    from .. import assembly
    group=review["job"]["group"]
    result=review["result"]
    skipped=result["samples"]
    if len(skipped)<result["quarantined"]:
        plan=assembly.assemble(*assembly.records(d.lib,d.key,d.w,d.state,group))
        require(len(plan.rejected)==result["quarantined"] and plan.rejected[:len(skipped)]==skipped,
                "schedule.changed",group)
        skipped=plan.rejected
    for detail in skipped:
        doc=detail["doc"]
        yield dict(id=doc+"-"+str(detail["index"]),kind=REGISTER,source=doc,
                   preview_sha=d.state["bindings"][doc]["sha256"],detail=dict(detail,group=group))


CATEGORIES={
 REGISTER:("设备或接线待查","没有使用未核对的记录","清单|设备待查|接线待查|未入模|没入模|参数冲突|编码冲突"),
 "native.pad_net_unresolved":("焊盘网络待查","不能据此推断断路或跨板连接","焊盘|未定网络|网络待查|没有网络"),
 "native.parent_ambiguous":("上级归属歧义","归属声明不唯一，未代选上级板","归属歧义|上级歧义|上级冲突|多个上级|父级歧义"),
 "native.parent_unresolved":("设计上级待查","未确认上级板，不能借用同名板","归属|上级|父级"),
 "source.image_unread":("图片未读","缺少图面证据，文字不能代替图片","图片|图像|图面"),
 "source.no_text":("缺可读正文","没有可核验的文字内容","没有文字|无文字|无文本|没有文本|正文"),
 "source.revision_unresolved":("未决修订","需要先核实有效文本","修订痕迹|未决修订"),
 "source.inline_unread":("未读行内对象","存在尚未读取的字段或对象","行内|未读字段"),
 "source.story_unread":("附属内容未读","页眉、页脚或批注未读","附属|页脚|页眉|批注"),
 "source.register_example":("示例表格","标注为示例或草稿，未从这张表建立工程对象","示例表格|范例|示例表|草稿表"),
 "source.register_unresolved":("表格待核对","该文档的工程表缺少可靠的表头、完整的行列或适用范围，没有用于建模","表格待核对|表头|工程表"),
 "source.table_unread":("表格未读","本表没有可追溯的文字","表格未读|空表格"),
 "source.cell_partial":("单元格待查","表格含动态字段、链接或未读内容，不能当作完整读数","单元格|表格缺口"),
 "source.table_layout":("复杂表格","存在合并、嵌套或边界不明的单元格","复杂表格|合并单元格"),
 "source.link_unread":("外部引用未读","未跟随外部链接","外链|外部引用"),
 "source.style_unread":("文字可见性待核","样式可能隐藏内容","样式|隐藏文字"),
 "source.changed":("来源换版","旧引用已停用，需重新核验","旧引用|来源换版|资料失效"),
 "source.subject_changed":("引用对象变化","原有引用不再直接适用","对象变化|对象失效"),
}
MISC=("其他待查","尚不能按已确认结论采用","其他待查")
ASK=r"还有(?:什么|哪些|多少).{0,6}(?:待|问题|遗漏|缺口|没读|未读)|(?:未读|待核|待查|缺证|未解决|有问题|未处理|遗留问题|资料缺口|资料问题|待补证|未定焊盘|未定网络|缺少归属|没有读到|没有识别|没读到|没读懂|没读完|没看懂|没解析|没提取|没入模|有疑问|无法确认|无法读取|缺少依据|哪些资料有问题)|(?:哪里|哪些).{0,6}(?:缺失|不完整|有问题)"
CLOSE=r"^(?:退出|结束|收起|关闭)(?:调查|核对|问题|待查|查看|列表|待核|清单)*$|^(?:返回|回到|回去)(?:原图|原来|之前|刚才|总图|拓扑|工程|版图)(?:的图|视图)?$"


def resolve_pads(d,doc,entries,member=None):
    """Resolve the literal native key, retaining repeated pad labels and their original line."""
    wanted={packed(e["detail"].get("record")) for e in entries}
    indexed=defaultdict(list)
    components={}
    ownership=defaultdict(list)
    b=d.state["bindings"][doc]
    refresh.read(d.lib,d.key,d.state,doc)
    for idx,row in enumerate(d.w.source_rows(d.state["sources"][doc])):
        loc=row["locator"]
        if "nativeKey" in loc:
            key=packed(loc["nativeKey"])
            if key not in wanted and '"kind":"Component"' not in row["text"]:
                continue
            data=json.loads(row["text"])
            if data["kind"]=="Component":
                components[data["id"]]=data
            if key in wanted and data["kind"]=="Pad":
                indexed[key].append((data,idx,loc))
        elif '"predicate":"componentOwnsPad"' in row["text"]:
            fact=json.loads(row["text"])
            if (fact.get("documentId")==doc and fact.get("sha256")==b["sha256"] and
                    fact.get("validationStatus")=="verified"):
                ownership[fact["objectRef"]].append(fact["subjectRef"])
    resolved=[]
    for item in entries:
        options=indexed.get(packed(item["detail"].get("record")),[])
        if len(options)!=1:
            if not member:
                resolved.append((item,"定位待核","不能唯一定位到原件",None))
            continue
        pad,index,loc=options[0]
        if member and member!=pad.get("nativeMemberRef"):
            continue
        parents=ownership[pad["id"]]
        comp=components.get(parents[0]) if len(parents)==1 else None
        valid=comp and comp["nativeMemberRef"]==pad["nativeMemberRef"]
        label=((comp.get("designator") or "未标位号") if valid else "器件待核")
        label+=" · 焊盘 "+(pad.get("terminalLabel") or "未标号")
        pin=dict(doc=doc,sha=b["sha256"],index=index,nativeRole="record") if loc.get("line") else None
        resolved.append((item,label,location(loc) or "原行待核",pin))
    refresh.read(d.lib,d.key,d.state,doc)
    return resolved


class Gaps:
    def __init__(self,d,proposal=None,*,whole=False):
        self.d=d
        self.proposal=proposal
        self.revision=d.rev
        self.saved=d.view,d.proofs,d.original,d.original_pos,d.original_note,d.original_title,d.proof_index
        self.groups=defaultdict(lambda:defaultdict(list))
        self.stack=[]
        self.level=self.code=self.doc=None
        self.offset=0
        allowed=d.config.get("review_sources",{})
        for item in (preview_rows(d,proposal) if proposal else d.state["issues"].values()):
            if not whole and not proposal and d.active_group and item["kind"]==REGISTER and item["detail"].get("group")!=d.active_group:
                continue
            src=item.get("source")
            b=d.state["bindings"].get(src)
            if not b or not b.get("snapshot") or (b.get("inboxPath") and not d.config.get("draft") and src not in allowed):
                continue
            k=item["kind"] if item["kind"] in CATEGORIES else "other"
            self.groups[k][src].append(item)
        self.total=sum(len(rows) for group in self.groups.values() for rows in group.values())

    def home(self):
        if self.proposal:
            if not self.total:
                return self.d.say("这组没有因校验失败而排除的记录。其他范围各自保留。")
            self.stack=[]
            self.level=self.code=self.doc=None
            return self.documents(REGISTER)
        text="当前授权范围有 "+str(self.total)+" 条资料待核记录。" if self.total else "当前授权范围内未记录资料缺口。这不证明工程完整。"
        self.stack=[]
        self.code=self.doc=None
        order=sorted(self.groups,key=lambda k:-sum(map(len,self.groups[k].values())))
        rows=[(k,node(k,CATEGORIES.get(k,MISC)[0],CATEGORIES.get(k,MISC)[1],
                      tag=str(sum(map(len,self.groups[k].values())))+" 条",tone="warning")) for k in order]
        return self.render("types","资料缺口",rows,text)

    def render(self,level,title,rows,msg):
        if self.level and level!="types" and len(self.stack)<10:
            self.stack.append((self.level,self.title,self.rows,self.msg,self.offset,self.code,self.doc))
        self.level,self.title,self.rows,self.msg=level,title,rows,msg
        return self.page(0)

    def page(self,pos):
        d=self.d
        require(self.revision==d.rev,"edit.conflict",d.rev)
        if self.doc:
            refresh.read(d.lib,d.key,d.state,self.doc)
        if pos<0 or (pos and pos>=len(self.rows)):
            return d.say("这一侧没有更多待核记录。")
        self.offset=pos
        d.proofs=[]
        d.original=""
        if self.level=="rows" and self.code in parent_proof.PARENTS:
            parent_proof.page(self,pos)
        d.view=cards(self.title,[r for _,r in self.rows],offset=pos,limit=d.limit,
                     note="仅列已记录的缺口。未改变证据和工程。")
        if not self.proposal:
            d.view["unresolved"]=dict(level=self.level,total=len(self.rows),offset=pos,
                count=len(d.view["nodes"]),subtitle="按类型和资料逐级查看",
                explanation="仅显示已记录的缺口。资料和工程都没有修改。" if not self.code else
                            CATEGORIES.get(self.code,MISC)[1]+"。")
        return d.say(self.msg)

    def documents(self,code):
        d=self.d
        title,reason,_=CATEGORIES.get(code,MISC)
        group=self.groups.get(code,{})
        if not group:
            return d.say("当前授权范围没有这一类记录。")
        rows=[]
        for doc,entries in sorted(group.items(),key=lambda pair:-len(pair[1])):
            path=PurePosixPath(d.source_name(doc))
            rows.append((doc,node(doc,path.name,path.parent.as_posix() if len(path.parts)>1 else title,tag=f"{len(entries)} 条")))
        hint="可以让我按同标注分组，或看本组第几份。" if code=="native.pad_net_unresolved" else "可以说出文件名，或要看这一组里的第几份。"
        result=self.render("docs",title,rows,reason+"。共涉及 "+str(len(group))+" 份资料。"+hint)
        self.code=code
        self.doc=None
        if self.d.view.get("unresolved"):
            self.d.view["unresolved"]["explanation"]=reason+"。"
            self.d.view["unresolved"]["canGroup"]=code=="native.pad_net_unresolved"
        return result

    def records(self,doc,member=None):
        d=self.d
        title,reason,_=CATEGORIES.get(self.code,MISC)
        entries=self.groups.get(self.code,{}).get(doc,[])
        if not entries:
            return d.say("当前文件没有这一类待核记录。")
        if self.code==REGISTER:
            mapped=register_rows(d,doc,entries)
        elif self.code=="native.pad_net_unresolved":
            mapped=resolve_pads(d,doc,entries,member)
        elif self.code in parent_proof.PARENTS:
            refresh.read(d.lib,d.key,d.state,doc)
            mapped=[(item,title,"待核对",dict(doc=doc,kind=self.code,key=item["id"])) for item in entries]
        else:
            refresh.read(d.lib,d.key,d.state,doc)
            mapped=[]
            for item in entries:
                loc=item["detail"].get("locator") or item["detail"]
                place=location(loc) or loc.get("member") or "尚无可复核的原行"
                mapped.append((item,title,place,None))
        rows=[(pin,node(item["id"],label,where,tag="可查原行" if pin else "待查",tone="warning"))
              for item,label,where,pin in mapped]
        text=f"{'当前版图' if member else '当前文件'}有 {len(rows)} 条已定位记录。" if member else f"该文件有 {len(rows)} 条记录。"
        result=self.render("rows",PurePosixPath(d.source_name(doc)).name,rows,text+reason+"。")
        self.doc=doc
        return result

    def check_parent(self):
        if self.saved[0].get("matingReview"):
            from .board_pairs import verify
            verify(self.d,self.d.board_pair)

    def turn(self,q):
        from .turns import NEXT,PREV,SIMPLE,number
        d=self.d
        self.check_parent()
        has=lambda p:re.search(p,q,re.I)
        if has(CLOSE) or self.proposal and has(r"回到预览|返回预览|回到提议|再看提议|继续建模"):
            if d.pcb:
                d.pcb.check()
            for proof in self.saved[1]:
                refresh.read(d.lib,d.key,d.state,proof["doc"])
            d.view,d.proofs,d.original,d.original_pos,d.original_note,d.original_title,d.proof_index=self.saved
            d.gaps=None
            return d.say("已回到建模提议，待查记录不会写入拓扑。" if self.proposal else "已回到原来的图，待查内容仍保留。")
        if has("回到总览|回到分类|全部问题|全部待核|所有待核|整个工程|各类问题|问题概览"):
            return self.home()
        if has("返回|上一级|上一层|退回|^回去$"):
            if d.view["kind"]=="quote":
                return self.page(self.offset)
            if self.stack:
                self.level,self.title,self.rows,self.msg,pos,self.code,self.doc=self.stack.pop()
                return self.page(pos)
            return self.turn("回到原图")
        if answer:=parent_proof.turn(self,q):
            return answer
        if d.view["kind"]=="quote" and has("下一页|上一页|继续看原文"):
            return analysis.more(d,q,-1 if has(PREV) else 1)
        if has(SIMPLE):
            d.simple=True
            return self.page(self.offset)
        if has(NEXT+"|"+PREV):
            return self.page(self.offset+(d.limit if has(NEXT) else -d.limit))
        if self.level=="docs":
            names={doc:d.source_name(doc) for doc,_ in self.rows}
            hits=file_hits(names,q)
            if len(hits)==1:
                return self.records(hits[0])
            if hits:
                return d.say("涉及多份同名资料，请说明当前一组的第几份。")
        m=has(r"第\s*([零一二三四五六七八九十两\d]+)\s*(?:项|类|条|个|处|张|份)")
        if m or self.level=="rows" and has("原文|原行|原件|证据|查看依据"):
            pos=number(m[1])-1 if m else 0
            if not 0<=pos<d.limit or self.offset+pos>=len(self.rows):
                return d.say("这一组没有这一项。")
            value,_=self.rows[self.offset+pos]
            if self.level=="types":
                return self.documents(value)
            if self.level=="docs":
                return self.records(value)
            if not value:
                return d.say("这条缺口没有可独立复查的原文。保留待查，不推断图面或未知内容。")
            if self.code in parent_proof.PARENTS:
                return parent_proof.quote(self,value)
            d.proofs=[value]
            return analysis.reference(d)
        if self.proposal and has(ASK+"|"+REGISTER_ASK):
            return self.home()
        for code,(_,_,pattern) in CATEGORIES.items():
            if has(pattern):
                if d.pcb and code=="native.pad_net_unresolved" and has("当前图|本图|这张|当前板|当前版图|这块|当前设计"):
                    self.code=code
                    return self.records(d.pcb.design["doc"],d.pcb.design["member"])
                return self.documents(code)
        if has(ASK):
            return self.home()


def turn(d,q,*,raw=None):
    if not d.lib or d.job or d.sources:
        return
    if d.pending:
        if d.pending.get("job",{}).get("kind")!="assembly" or not d.review:
            return
        if not d.gaps:
            if not re.search(ASK+"|"+REGISTER_ASK,q):
                return
            d.gaps=Gaps(d,d.review)
            return d.gaps.home()
    from .labels import dispatch
    # Generic cleanup removes trailing quotes. A literal net name may end in a space.
    literal=(raw or q).strip().rstrip("。！!？?")
    if matched:=dispatch(d,literal,Gaps):
        return matched
    if d.gaps:
        action=d.gaps.turn(q)
        if action:
            return action
        d.gaps=None
    if re.search(ASK+"|"+REGISTER_ASK,q,re.I) and not re.search("建模|补读|重算|核验工况|换版|扫描资料|能否|^搜索",q):
        d.scope_menu=None
        d.gaps=Gaps(d)
        d.task="C4"
        initial=d.gaps.home()
        if re.search(REGISTER_ASK,q) and d.gaps.groups.get(REGISTER):
            return d.gaps.documents(REGISTER)
        if any(re.search(words,q) for _,_,words in CATEGORIES.values()):
            return d.gaps.turn(q) or initial
        return initial
