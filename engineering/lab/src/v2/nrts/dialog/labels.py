"""Inspect unresolved pad labels without declaring circuits or extending access."""
import re

from .. import refresh
from ..issue_groups import CODE, Comparisons
from ..kernel import Problem, require
from .scenes import cards, node, scene


ASK=r"同标注|按(?:网络|原始|相同|同名)*(?:标注|网名)分组|(?:待查|未定|待核)(?:网络|焊盘).{0,12}(?:最多|重复|分组|汇总|合在一起看)|哪些网络标注.{0,6}重复"
WHERE=r"(?:只看|只查|查找|查|看看|查看|只列|筛出|筛选)(?:标注为|同标注|标注|网名)?\s*(.+?)(?:的同标注|的待查焊盘|的待查网络)?"
ORDINAL=r"(?:查看|打开|看|核对|展开|检查|查|复查|再看)?(?:本组|这组|当前组|本页)?第\s*([零一二三四五六七八九十两0-9]+)\s*(?:项|条|个|组|处|份)(?:记录|标注|原件|焊盘|的依据|的原文|原文|引用|的出处|的来源)?"
NOTE="按原始标注逐版图核对。未建立连接。"


def literal(value):
    if len(value)>1 and (value[0],value[-1]) in (("“","”"),('"','"'),("'","'"),("「","」")):
        return value[1:-1]
    return value.strip()


def caption(label):
    return "“"+label.replace("\t","⇥").replace("\n","↵").replace(" ","␣")+"”"


def reason(entry):
    return "网络定义有歧义" if entry["definition"]=="ambiguous" else "缺少可核对的网络定义"


class Review:
    def __init__(self,gaps):
        self.parent=gaps
        self.d=d=gaps.d
        self.key,self.rev=d.key,d.rev
        self.reader=d.lib.issue_reader(d.key)
        self.docs={}
        self.all=[]
        self.selection=None
        self.index=None
        self.groups=[]
        self.offset=self.pos=self.original=self.lines_idx=0
        self.traces=[]
        self.level="groups"
        self.resume_parent=bool(gaps.level)
        self.member=None

    @property
    def limit(self):
        return min(self.d.limit,5)

    def check(self):
        d=self.d
        require(d.key==self.key and d.rev==self.rev,"investigation.stale",self.rev)
        self.reader._current(d.w,self.rev)
        for doc,sha in self.docs.items():
            observed,_=refresh.read(d.lib,d.key,d.state,doc)
            require(observed==sha,"source.stale",doc)

    def start(self,q):
        d=self.d
        if re.search("当前版图|这张版图|当前图|本图|这块板|当前板",q):
            if not d.pcb:
                return d.say("还没有定位到具体版图。可以先指定版图，或查看整个工程的同标注记录。")
            self.member=d.pcb.design["member"]
            only=d.pcb.design["doc"]
        else:
            only=self.parent.doc if self.parent.code==CODE and not re.search("所有|整个工程|全部文件|全部资料",q) else None
        for doc,items in self.parent.groups.get(CODE,{}).items():
            if only and doc!=only:
                continue
            batch=Comparisons(self.reader,d.w,d.rev,doc)
            require(set(batch.by_id)=={r["id"] for r in items},"issue.snapshot",doc)
            self.docs[doc]=batch.sha
            self.all.extend(x for x in batch.summaries() if not self.member or x["member"]==self.member)
        self.check()
        if not self.all:
            return d.say("当前范围没有可按同标注比较的待查焊盘。这不证明网络完整。")
        self.all.sort(key=lambda x:(-x["total"],x["label"],d.source_name(x["doc"]),x["archive"],
                                    x["memberLine"] or 0,x["member"]))
        d.task="G2"
        d.gaps=self
        self.groups=self.all
        if match:=re.fullmatch(r"(?:只看|只查|查找|查看|看看|查)(?:标注为|同标注|标注|网名)?\s*(.+?)的(?:同标注|待查焊盘|待查网络)",q):
            value=literal(match[1])
            if value not in ("同标注","待查焊盘","同标注问题","待查网络","重复最多的同标注"):
                return self.filter(value)
        return self.listing(0)

    def reset(self):
        d=self.d
        d.proofs=[]
        d.original=d.original_title=d.original_note=""
        d.proof_index=d.original_pos=0

    def present(self,title,rows,subtitle,total,offset,answer,extra=None):
        d=self.d
        self.check()
        self.reset()
        d.view=cards(title,rows,limit=self.limit,note=NOTE)
        d.view["omitted"]=total-len(rows)
        d.view["unresolved"]=dict(level=self.level,total=total,offset=offset,count=len(rows),
                                  subtitle=subtitle,**(extra or {}))
        return d.say(answer)

    def listing(self,pos):
        if pos<0 or pos>=len(self.groups):
            return self.d.say("这一侧没有其他标注组。")
        self.offset=pos
        self.level="groups"
        self.selection=self.index=None
        self.traces=[]
        n=sum(x["total"] for x in self.groups)
        nbd=len({(x["doc"],x["member"]) for x in self.groups})
        docs=len({x["doc"] for x in self.groups})
        rows=[]
        part=self.groups[pos:pos+self.limit]
        sources={x["doc"] for x in part}
        shared=self.d.source_name(part[0]["doc"]) if len(sources)==1 else ""
        for x in part:
            title=caption(x["label"])
            target=node(x["token"],title,x["title"],tag=f'{x["total"]} 项',kind="unresolved",tone="warning")
            target.update(name=title,detail=x["title"],location=place(x),explanation=reason(x),
                          source=self.d.source_name(x["doc"]))
            rows.append(target)
        info=f"{docs} 份资料 · {nbd} 张版图 · {n} 项"
        msg=f"{n} 项待查焊盘分为 {len(self.groups)} 组，涉及 {nbd} 张版图。同名标注按文件和版图分开，不能证明连通。"
        if pos:
            msg=f"当前从第 {pos+1} 组开始。跨文件、跨版图的同名标注仍然分开。"
        return self.present("待查焊盘 · 按标注分组",rows,info,len(self.groups),pos,msg,dict(file=shared))

    def filter(self,value):
        hits=[x for x in self.all if x["label"]==value]
        if not hits:
            self.level="groups"
            self.selection=self.index=None
            self.traces=self.groups=[]
            return self.present("没有完全相同的标注",[],"保留大小写和空格",0,0,
                                "没有完全相同的待查标注。未借用上一条记录。可以说“全部标注”。")
        self.groups=hits
        return self.listing(0)

    def details(self,pos):
        x=self.selection
        if pos<0 or pos>=x["total"]:
            return self.d.say("这一组没有更多记录。")
        self.check()
        if not self.index:
            self.index=Comparisons(self.reader,self.d.w,self.rev,x["doc"])
        self.traces=self.index.section(x["token"],pos,self.limit)
        self.pos=pos
        self.level="pads"
        rows=[]
        for trace in self.traces:
            c=trace["context"]
            target=trace["target"]
            require(c["member"]==x["member"] and target["issue"]["sha"]==x["sha"],"issue.snapshot",x["doc"])
            name=(c.get("designator") or "器件待查")+" · 焊盘 "+(c.get("terminal") or "未标号")
            row=node(target["id"],name,caption(x["label"]),kind="pad",tone="warning",tag="待核")
            row.update(name=name,detail=caption(x["label"]),source=x["title"],
                       location=f'原件第 {target["line"]} 行',occurrence=c["pad"],explanation=reason(x))
            rows.append(row)
        text=reason(x)+f'。这里只核对 {x["title"]} 的 {x["total"]} 项，不能据此判断同网或断路。'
        return self.present(caption(x["label"])+" · "+x["title"],rows,place(x),x["total"],pos,text,
                            dict(file=self.d.source_name(x["doc"]),label=x["label"],definition=x["definition"],
                                 member=x["member"],reason=reason(x)))

    def quote(self,i,j=0,start=0):
        self.check()
        x=self.selection
        trace=self.traces[i]
        target=trace["target"]
        r=self.reader.read(self.d.w,self.rev,target["id"],target["issue"])
        require(r["context"]["member"]==x["member"] and r["code"]==CODE,"issue.snapshot",target["id"])
        if not 0<=j<len(r["records"]):
            return self.d.say("这项记录没有更多原行。")
        source=r["records"][j]
        text=source["excerpt"]
        if not 0<=start<len(text):
            return self.d.say("这一行的可核对片段已到边界。")
        self.selected=i
        self.original=start
        self.lines_idx=j
        self.level="original"
        self.reset()
        title=x["title"]+" · 原件第 "+str(source["line"])+" 行"
        v=scene(title,kind="quote",note=NOTE)
        v["quote"]=text[start:start+185]
        v["unresolved"]=dict(level=self.level,subtitle=caption(x["label"]),count=len(v["quote"]),offset=start,
                              total=len(text),truncated=source["truncated"],moreLines=len(r["records"]),
                              occurrence=r["context"]["pad"],lineIdx=j,archive=source["archive"],
                              line=source["line"],file=self.d.source_name(x["doc"]),sha=x["sha"],
                              member=x["member"],label=x["label"],reason=reason(x))
        self.d.view=v
        suffix="仅展示原行前段，后段未纳入摘录。" if source["truncated"] else ""
        return self.d.say(f'已按原件、版图和焊盘核对第 {source["line"]} 行。'+suffix+"这条标注没有补成连接。")

    def back(self):
        if self.level=="original":
            return self.details(self.pos)
        if self.level=="pads":
            return self.listing(self.offset)
        self.d.gaps=self.parent
        if self.resume_parent:
            return self.parent.page(self.parent.offset)
        return self.parent.turn("回到原图")

    def turn(self,q):
        from .gaps import CLOSE
        from .turns import PREV,NEXT,SIMPLE,number
        self.check()
        if re.fullmatch("还有哪些资料问题|问题总览|问题概览|全部问题|所有问题|回到分类|回到资料缺口",q):
            self.d.gaps=self.parent
            return self.parent.home()
        if re.fullmatch(CLOSE,q):
            self.d.gaps=self.parent
            return self.parent.turn("回到原图")
        if re.fullmatch(r"返回|上一级|上一层|退回|回去|返回分组|回到标注列表|回到焊盘记录",q):
            return self.back()
        if re.fullmatch(r"全部标注|所有标注|回到总览|显示全部标注|回到同标注分组",q):
            self.groups=self.all
            return self.listing(0)
        if re.search(r"为什么|能不能连|(?:判断|证明|合并|连起来|补线|连上|连通|接通|确认同网|建立连接|创建连接|接起来|是否同网|同一个网|是同网|能连吗)",q):
            why=reason(self.selection)+"。" if self.selection else ""
            return self.d.say(why+"同名只说明标注相同。需要同一版图的唯一网络定义和可核对的归属。没有合并、补线或改写工程。")
        if re.fullmatch(SIMPLE,q) or q=="只讲重点":
            self.d.simple=True
            if self.level=="pads":
                return self.details(self.pos//self.limit*self.limit)
            if self.level=="groups" and self.groups:
                return self.listing(self.offset//self.limit*self.limit)
            return self.d.say("目前只看这一条原文。")
        if self.level=="original" and re.fullmatch("下一行|上一行|另一行",q):
            return self.quote(self.selected,self.lines_idx+(-1 if q=="上一行" else 1))
        if re.fullmatch(r"(?:(?:请|看|查看|翻到|换到)?(?:"+NEXT+"|"+PREV+"))(?:记录|标注|原文|焊盘)?",q):
            step=-1 if re.search(PREV,q) else 1
            if self.level=="original":
                return self.quote(self.selected,self.lines_idx,self.original+185*step)
            if self.level=="pads":
                return self.details(self.pos+self.limit*step)
            return self.listing(self.offset+self.limit*step)
        m=re.fullmatch(ORDINAL,q)
        if self.level=="pads" and (m or re.fullmatch("查看原文|查看依据|原行|原文",q)):
            i=number(m[1])-1 if m else 0
            if 0<=i<len(self.traces):
                return self.quote(i)
            return self.d.say("这一组没有这条记录。")
        if self.level=="groups" and m:
            i=number(m[1])-1
            if not 0<=i<min(self.limit,len(self.groups)-self.offset):
                return self.d.say("当前没有这个标注组。")
            self.selection=self.groups[self.offset+i]
            return self.details(0)
        if q in ("查看同标注","查看同标注分组","同标注","查看分组","看看同标注","按同标注分组"):
            self.groups=self.all
            return self.listing(0)
        if literal(q) in {x["label"] for x in self.all}:
            return self.filter(literal(q))
        if re.search("端口|端子|型号|切换|调查|返回主图|当前对象|查看整机",q):
            return None
        if found:=re.fullmatch(WHERE,q):
            return self.filter(literal(found[1]))
        return None


def place(item):
    return ("版图第 "+str(item["memberLine"])+" 行" if item["memberLine"] else item["archive"])


def dispatch(d,q,gaps):
    try:
        if isinstance(d.gaps,Review):
            review=d.gaps
            result=review.turn(q)
            if not result:
                # A new task must not inherit a source drill-down without its scope.
                d.gaps=review.parent
                review.parent.turn("回到原图")
            return result
        if not d.pending and re.search(ASK,q) and not re.search("调查汇报|扫描资料|换版|补读|重新建模",q):
            return Review(d.gaps or gaps(d)).start(q)
    except (Problem,OSError):
        d.gaps=None
        d.proofs=[]
        d.original=""
        d.view=scene("标注需要重新核对",note="已停用旧结果。")
        raise
