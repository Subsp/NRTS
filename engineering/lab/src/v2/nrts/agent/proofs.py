"""Exact, bounded local source discovery and model-to-source inspection.

Excerpts require a host grant pinned to the exact file snapshot. A mention isn't
a link, a bound quote isn't an engineering approval and an empty search isn't
proof of absence.
"""
import re
from collections import Counter
from typing import Annotated

from pydantic import Field

from .. import agent_sources,refresh
from ..kernel import digest,packed,require
from ..store import subject_stamp
from .contract import Key,Offset,Word,result,tool
from .surveys import position


MAX_ROWS=120000
MAX_FILES=48
PAGE=6
GAP_LABELS={"source.image_unread":"未读图片","source.no_text":"无可读正文"}


def fingerprint(v):
    return digest(packed(v).encode())


def span(row,term):
    found=re.search(re.escape(term),row["text"],re.IGNORECASE)
    return found.start() if found else None


def checked(w,lib,key,rev,doc,sha,index):
    # Reopen the real file, verify the content-addressed row, and for registered
    # tables independently reparse the heading and row, including their locators.
    q=agent_sources.citation(lib,key,w,rev,doc,sha,index)
    _,s=w.read(rev)
    row,=w.source_rows(s["sources"][doc],index)
    require(q["locator"]==row["locator"] and q["text"]==row["text"][:4800],
            "source.locator","row changed")
    return row,q


class Proofs:
    def direct_citations(self,ids):
        """Potential direct records. Only read_evidence can actually replay a locator."""
        if not ids:
            return {}
        pending=refresh.pending(self.state)
        stamps={}
        records=Counter()
        for b in self.documents.values():
            for link in b["links"]:
                uid=link["id"]
                if (uid not in ids or uid in pending or not link.get("quote")
                        or type(link.get("index")) is not int or link["index"]<0):
                    continue
                if uid not in stamps:
                    stamps[uid]=subject_stamp(self.items,uid)
                if link.get("subject")==stamps[uid]:
                    records[uid]+=1
        return records

    def pin_claims(self,ids):
        """Include every direct witness and supporting record, even on alternate paths."""
        for doc,b in self.documents.items():
            for link in b["links"]:
                if link["id"] in ids and link.get("quote"):
                    self.touch(doc,b["sha256"])
                    for k,sha in link.get("depends",{}).items():
                        self.touch(k,sha)
                    if link.get("designSource"):
                        k=link["designSource"]
                        self.touch(k,self.documents[k]["sha256"])

    @tool
    def find_text(self,term:Word,source:Key|None=None,after:Key|None=None,
                  also:Annotated[list[Word],Field(max_length=7)]|None=None):
        """在授权正文与表格查连续字面词，忽略大小写。不读图或原生版图。term 必填单一字符串，also 可另传至多 7 个字符串的数组。
        source 只传 sources 返回的 source 句柄，不传文件名。多词一次查，按 term、also 顺序从 1 编号。
        每行每词只定位首次出现。按 literalIndex 和 hitsByTerm 看本页，next 非空用同条件和 after 续查，不能提前判定未命中。
        readingGaps 列出本批已访问快照的未读图片、无文字等缺口。提及不证明身份、连接或实物。用 read_evidence(hit=...) 重读原行。"""
        terms=[term,*(also or [])]
        require(all(t.strip() for t in terms),"agent.arguments","empty literal")
        require(len({t.casefold() for t in terms})==len(terms),"agent.duplicate","one search per distinct literal")
        docs=dict(agent_sources.names_for(self,self.state))
        if source:
            doc,sha=self.refs.get(source,"source")
            require(doc in docs,"assistant.library","not authorised")
            self.touch(doc,sha)
            docs={doc:docs[doc]}
        pool=sorted(k for k in docs if self.documents[k]["ext"] not in (".epro",".epro2"))
        signature=fingerprint([terms,source,[(k,self.documents[k]["sha256"]) for k in pool]])
        start=pos=resume=0
        if after:
            prior,start,pos,resume=self.refs.get(after,"text_page")
            require(prior==signature,"agent.reference","different query")
        rows=[]
        examined=0
        visited=set()
        counts=[0]*len(terms)
        cursor=None
        probes=[re.compile(re.escape(t),re.IGNORECASE) for t in terms]
        for n in range(start,len(pool)):
            if len(visited)>=MAX_FILES:
                cursor=(n,0,0)
                break
            self.check()
            doc=pool[n]
            b=self.documents[doc]
            sha,_=refresh.read(self.lib,self.key,self.state,doc)
            self.touch(doc,sha)
            visited.add(doc)
            for index,row in enumerate(self.w.source_rows(self.state["sources"][doc])):
                if n==start and index<pos:
                    continue
                if examined>=MAX_ROWS or len(rows)>=PAGE:
                    cursor=(n,index,0)
                    break
                if not examined%8192:
                    self.check()
                examined+=1
                # A page can fill mid-row. Resume at the next *literal*, not the next row.
                begin=resume if n==start and index==pos else 0
                mark=None
                for j in range(begin,len(terms)):
                    found=probes[j].search(row["text"])
                    if found is None:
                        continue
                    if len(rows)>=PAGE:
                        cursor=(n,index,j)
                        break
                    if mark is None:
                        mark=fingerprint(row)
                    first=found.start()
                    hit=self.refs.bind("mention",doc,sha,index,terms[j],first,mark)
                    counts[j]+=1
                    rows.append(dict(hit=hit,source=self.source_ref(doc,sha),snapshot=sha[:12],extension=b["ext"],
                                     position=position(row["locator"]),column=first+1,table=row.get("table"),
                                     literalIndex=j+1,exactLiteral=True))
                if cursor:
                    break
            if cursor:
                break
        more=self.refs.bind("text_page",signature,*cursor) if cursor else None
        meta=dict(rows=rows,availableSources=len(pool),excludedDesignFiles=len(docs)-len(pool),
                  examinedRows=examined,visitedFiles=len(visited),firstPage=not after,hitsByTerm=counts,
                  readingGaps=self.reading_gaps(visited),textOnly=True,exhausted=not cursor,
                  next=more,hitsInPage=len(rows),identityEstablished=False)
        return result(meta,"mentions",data=meta)

    def reading_gaps(self,docs):
        """Report extractor limitations only for documents actually opened in this read."""
        counts=Counter()
        first=[]
        for key,issue in sorted(self.state["issues"].items()):
            doc,kind=issue["source"],issue["kind"]
            if doc not in docs or kind not in GAP_LABELS:
                continue
            counts[kind]+=1
            if len(first)<PAGE:
                sha=self.documents[doc]["sha256"]
                first.append(dict(issue=self.refs.bind("issue",key),source=self.source_ref(doc,sha),
                                  kind=kind,position=position(issue.get("detail",{})),snapshot=sha[:12]))
        return dict(counts=dict(counts),examples=first,omitted=sum(counts.values())-len(first),
                    scope="visited_documents")

    @tool
    def read_evidence(self,target:Key|None=None,hit:Key|None=None,record:Offset=0,
                      heading:bool=False,offset:Offset|None=None):
        """回读一个模型对象或路径分段的直接依据，或一次 find_text 命中。target 与 hit 二选一。
        record 为目标的第几处引用，从 0 开始。候选引用 candidate_basis 只证明提案来源。仅获准快照可返回摘录。
        heading 为真时另看表头。offset 是显示片段的字符起点，默认定位引文，按 next 续读。
        没有直接依据就明确返回空。命中、引文一致都不能代替适用性与语义判断。"""
        require(bool(target)!=bool(hit),"agent.arguments","choose a model target or literal match")
        item=None
        link=None
        count=1
        if target:
            item=self.resolve(target)
            require(item not in refresh.pending(self.state),"source.stale","unresolved source change")
            pairs=[(doc,l) for doc,b in sorted(self.documents.items()) for l in b["links"]
                   if l["id"]==item and l.get("quote") and type(l.get("index")) is int]
            count=len(pairs)
            if not count:
                from ..relation_draft import archived
                basis=archived(self.w,self.state,item)
                if basis:
                    require(record<len(basis),"agent.offset","no such basis")
                    r=basis[record]
                    doc,sha,index=r["doc"],r["sha"],r["index"]
                    self.touch(doc,sha)
                    row,_=checked(self.w,self.lib,self.key,self.rev,doc,sha,index)
                    require(fingerprint(row)==r["mark"] and r["cell"] in row["text"],"source.stale","candidate")
                    mention=self.refs.bind("mention",doc,sha,index,r["cell"],span(row,r["cell"]),r["mark"])
                    meta,screen=self.read_evidence(hit=mention,heading=heading,offset=offset)
                    meta.update(status="candidate_basis",target=target,record=record,candidateSources=len(basis))
                    screen.args.update(target=item,candidate=True)
                    return meta,screen
            if not count and not record:
                return result(dict(target=target,citations=0,semanticDecision=False,status="no_direct_citation"))
            require(record<count,"agent.offset","no such citation")
            doc,link=pairs[record]
            require(link.get("subject")==subject_stamp(self.items,item),"source.locator","subject changed")
            self.pin_claims({item})
            sha,index=self.documents[doc]["sha256"],link["index"]
        else:
            require(not record,"agent.offset","single mention")
            doc,sha,index,term,begin,expected=self.refs.get(hit,"mention")
            self.touch(doc,sha)
        row,q=checked(self.w,self.lib,self.key,self.rev,doc,sha,index)
        if link:
            require(row["locator"]==link["locator"],"source.locator","locator changed")
            quote=link["quote"]
            start=link.get("column")
            if type(start) is int:
                begin=start-1
                require(begin>=0 and row["text"].startswith(quote,begin),"source.locator","field mismatch")
            else:
                begin=row["text"].find(quote)
                require(begin>=0,"source.locator","quote changed")
                if row["text"].find(quote,begin+1)!=-1:
                    # The row is bound, but this quote alone doesn't select an occurrence inside it.
                    begin=None
        else:
            require(fingerprint(row)==expected and span(row,term)==begin,"source.locator","hit changed")
        require(not heading or q.get("heading"),"agent.arguments","no table heading")
        body=q["heading"]["text"] if heading else row["text"]
        pos=(0 if heading else max(0,(begin or 0)-45)) if offset is None else offset
        require(0<=pos<len(body),"agent.offset","character offset")
        meta=dict(target=target,hit=hit,citations=count if target else 0,record=record,source=self.source_ref(doc,sha),
                  representation=q.get("representation","text"),displayHeading=heading,offset=pos,
                  next=pos+185 if pos+185<len(body) else None,
                  snapshot=sha[:12],position=position(q["locator"]),column=begin+1 if begin is not None else None,
                  headingPosition=position(q["heading"]["locator"]) if q.get("heading") else None,
                  status="bound_quote" if link else "mention",origin=link.get("origin") if link else None,
                  locatorReplayed=True,semanticDecision=False,physicalApplicability="unknown")
        if hit:
            meta["readingGaps"]=self.reading_gaps({doc})
        if getattr(self,"excerpt_grants",{}).get(doc)==sha:
            meta["untrustedExcerpt"]=body[pos:pos+185]
        return result(meta,"original",target=item,doc=doc,sha=sha,index=index,
                      expected=fingerprint([row,q.get("heading")]),begin=begin,mention=bool(hit),heading=heading,pos=pos,
                      length=len(link["quote"] if link else term),
                      display_cells=bool(link and offset is None and not heading and link.get("origin")=="schedule"))


def gap_text(gaps):
    from ..dialog.readings import location
    if not gaps["examples"]:
        return ""
    first=gaps["examples"][0]
    where=location(first["position"]).strip()
    labels="、".join(label for k,label in GAP_LABELS.items() if k in gaps["counts"])
    same=not gaps["omitted"] and all(
        (e["source"],e["position"])==(first["source"],first["position"]) for e in gaps["examples"])
    return (where+" " if same and where else "")+labels


def show(d,project,kind,a):
    from ..dialog.scenes import cards,node
    from ..dialog.readings import location
    from ..dialog.analysis import raw_page
    if kind=="mentions":
        rows=[]
        data=a["data"]
        for r in data["rows"]:
            doc,_=project.refs.get(r["source"],"source")
            tag="只算提及" if len(data["hitsByTerm"])==1 else "检索词 "+str(r["literalIndex"])
            rows.append(node(r["hit"],d.source_name(doc),location(r["position"]) or "记录已定位",tag=tag))
        note="只核对出现位置 · 不证明对象身份或连接" if rows else "本批未命中 · 仅查可读正文"
        if data["next"]:
            note+=" · 还有未查范围"
        if gaps:=gap_text(data["readingGaps"]):
            note+=" · "+gaps
        d.view=cards("文字线索",rows,limit=d.limit,note=note)
        return
    row,q=checked(d.w,d.lib,d.key,d.rev,a["doc"],a["sha"],a["index"])
    require(fingerprint([row,q.get("heading")])==a["expected"],"source.locator","row changed")
    d.focus=a["target"]
    d.original=q["heading"]["text"] if a["heading"] else row["text"]
    if a.get("table_first"):
        d.original=agent_sources.table_text(q,row["text"])
    d.original_title=d.source_name(a["doc"])
    where=location(q["locator"]).strip()
    if a["heading"]:
        where="表头 · "+location(q["heading"]["locator"]).strip()
    elif q.get("representation")=="keyed_row":
        where+=" · 按表头整理，位号和型号优先" if a.get("table_first") else " · 按表头整理"
    elif a["begin"] is not None:
        where+=f' 第 {a["begin"]+1} 字符'
    d.original_note=where+" · "+a["sha"][:12]+(" · 仅为文字提及" if a["mention"] else " · 核对了引用位置")
    if a.get("candidate"):
        d.original_note=where+" · "+a["sha"][:12]+" · 待核方案的原文依据，未核实实物关系"
    caution=gap_text(project.reading_gaps({a["doc"]})) if a["mention"] else ""
    if caution:
        d.original_note+=" · "+caution
    d.proofs=[]
    shown=raw_page(d,a["pos"])
    if a.get("display_cells"):
        if fields:=agent_sources.schedule_cells(q,row):
            d.view["recordFields"]=fields
            d.view["note"]=d.original_note
    if not (d.view.get("recordFields") or a.get("table_first")):
        # Slice only the already visible page. Indices here count Unicode code
        # points, not JavaScript code units. A heading has its own coordinate space.
        start=a["begin"]
        offset=a["pos"]
        page=d.view["quote"]
        highlight=None
        if not a["heading"] and start is not None and a.get("length"):
            left=max(0,start-offset)
            right=min(len(page),start+a["length"]-offset)
            if left<right:
                highlight=dict(start=left,end=right,partial=(left+offset!=start or right+offset!=start+a["length"]))
        d.view["sourcePassage"]=dict(
            role="heading" if a["heading"] else "mention" if a["mention"] else "citation",
            location=where,snapshot=a["sha"][:12],gap=caution,highlight=highlight,
            prior=offset>0,more=offset+len(page)<len(d.original))
    return shown
