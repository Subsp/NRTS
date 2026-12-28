"""Coverage-aware, read-only investigations over the host's actual engineering records."""
from collections import Counter
from typing import Literal

from .. import disagreements, issue_sources
from ..kernel import digest, packed, require
from .contract import Key, Offset, Word, result, safe_word, tool


def position(locator):
    """Sheets, filenames and literal labels stay on the workstation."""
    return {k:v for k,v in locator.items()
            if k in ("line","row","page","column","recordLine","block","section","table","paragraph") and type(v) is int}


class Surveys:
    def _survey(self):
        reader=self.lib.issue_reader(self.key)
        if not hasattr(self,"_audit"):
            self._audit=disagreements.scan(reader,self.w,self.rev,cancelled=self.stop)
            for doc,sha in self._audit["inputs"].items():
                self.touch(doc,sha)
        else:
            disagreements.verify(reader,self.w,self._audit,cancelled=self.stop)
        return self._audit

    @tool
    def investigate(self,category:Literal["auto","questions","missing","labels","contexts",
                    "namesakes","aligned"]="auto",offset:Offset=0):
        """重新核对全工程获准的登记表原行、焊盘未决标注。区分同范围冲突、缺证、待核标注、跨工况与同名异物。
        labels 按版图与原标注分组，不证明同网。各视角有重叠，不能相加。没登记表不代表没有冲突。
        inspect_case 可逐项回查。图像和归属问题另用 issues 和 inspect_issue。"""
        from .project import page
        a=self._survey()
        if category=="auto":
            category=next((k for k in ("questions","missing","labels","contexts","namesakes","aligned")
                           if a["counts"][k]),"questions")
        shown=page(a["bins"][category],offset,5)
        records=[]
        for c in shown["rows"]:
            group=self.refs.bind("case",a["coverage"],category,c["id"])
            row=dict(case=group,kind=c["kind"],reason=c["reason"],records=len(c["citations"]),
                     name=safe_word(c["name"],self.shared),fields=c.get("fields",[]),
                     axes=c.get("axes",[]),pending=c.get("pending"))
            if c["kind"]=="native":
                doc=c["doc"]
                sha=a["inputs"][doc]
                row.update(pads=c["pads"],memberLine=c["memberLine"],source=self.source_ref(doc,sha),
                           layout=self.design_ref(doc,sha,c["member"]))
            records.append(row)
        shown.update(rows=records,category=category,groupsCanOverlap=True,
                     **{k:a[k] for k in ("documents","registerRows","declarations","counts","padIssues",
                                         "padsVerified","otherIssues","connectivity","physicalApplicability")})
        shown.update(verifiedCoverage=a["complete"],statementComparisonAvailable=bool(a["registerRows"]),
                     unlocatedPads=sum(v["pads"] for v in a["unlocated"]),remainingUnresolved=True
                     if a["padIssues"] or a["counts"]["questions"] or a["counts"]["missing"] else None)
        return result(shown,"survey",audit=a,category=category,offset=offset)

    @tool
    def inspect_case(self,case:Key,record:Offset=0,original:bool=False):
        """回读调查组的指定原件记录，record 从 0 开始，original 控制图面显示原行还是并排对照。
        返回已复查定位、争议字段是否缺失和本组等值记号。原文只在本机展示，不由工具推断应取哪个值。"""
        coverage,category,uid=self.refs.get(case,"case")
        a=self._survey()
        require(coverage==a["coverage"],"issue.stale","different survey")
        c=next((c for c in a["bins"][category] if c["id"]==uid),None)
        require(c and record<len(c["citations"]),"issue.stale","record outside case")
        citation=c["citations"][record]
        q=disagreements.quote(self.lib.issue_reader(self.key),self.w,a,c,record)
        equivalence={}
        for field in c.get("fields",[]):
            v=citation["fields"].get(field)
            equivalence[field]=self.refs.bind("value",case,field,v) if v else None
        facts=dict(case=case,category=category,record=record,total=len(c["citations"]),kind=c["kind"],
                   reason=c["reason"],source=self.source_ref(q["doc"],q["sha"]),snapshot=q["sha"][:12],
                   position=position(q["locator"]),locatorReplayed=True,semanticDecision=False,
                   excerptTruncated=q["truncated"],fieldEquality=equivalence,
                   canInferNet=False,canInferInstalled=False)
        if c["kind"]=="native":
            facts.update(designator=safe_word(citation.get("ref"),self.shared,designator=True),
                         pin=safe_word(citation.get("pin"),self.shared,designator=True))
        else:
            facts["invalid"]=bool(citation.get("invalid"))
            facts["context"]={k:self.refs.bind("scopeField",case,k,v) if v else None
                              for k,v in citation["scope"].items()}
        return result(facts,"survey",audit=a,category=category,case=c,record=record,original=original)

    @tool
    def review_gaps(self,view:Literal["overview","documents","pages","pads","labels"]="overview",
                    source:Key|None=None,layout:Key|None=None,offset:Offset=0,case_hints_only:bool=False):
        """按类型、资料、图文页、版图或焊盘标注查待核量。前三种仅统计快照，按文献、版本、页和内部文件去重。
        pads 和 labels 重读原件，每张版图独立。example 用 inspect_case 回查。大小写相近只是线索，用 labels
        和 case_hints_only 限定；不能入网。records 为范围内问题数，total 为本视图分组数，按 next 翻页。"""
        from .coverage import overview
        return overview(self,view,source,layout,offset,case_hints_only)

    @tool
    def view_picture(self,issue:Key|None=None,source:Key|None=None,page:Offset|None=None,index:Offset=0):
        """在本机查看演示文稿里的一张嵌入原图。给 review_gaps 的图片页 exampleIssue 或指定 source 和页码（从 1 开始）。
        index 从 0 开始。只回传尺寸、数量和位置，不回传图片、文稿或图意。独立图片不等于图页渲染或读懂。"""
        from ..slide_picture import reopen
        if issue:
            require(not source and page is None,"agent.arguments","issue or page")
            uid,=self.refs.get(issue,"issue")
        else:
            require(source and page,"agent.arguments","source and page")
            doc,sha=self.refs.get(source,"source")
            self.touch(doc,sha)
            choices=[k for k,i in self.state["issues"].items() if i["source"]==doc and
                     i["kind"]=="source.image_unread" and i["detail"].get("page")==page]
            require(len(choices)==1,"picture.page","no unique image page")
            uid=choices[0]
        proof,_=reopen(self.lib,self.key,self.state,uid,index)
        doc,sha=proof["doc"],proof["snapshot"]
        self.touch(doc,sha)
        count=proof["count"]
        info=dict(source=self.source_ref(doc,sha),snapshot=sha[:12],issue=self.refs.bind("issue",uid),
                  imageIndex=index,next=index+1 if index+1<count else None,
                  page=proof["page"],pictures=count,hidden=proof["hidden"],
                  width=proof["width"],height=proof["height"],reopened=True,
                  renderedSlide=False,semanticReview=False,resolved=False,imageSent=False)
        return result(info,"slide_picture",uid=uid,index=index,expected=digest(packed(proof).encode()))

    @tool
    def issues(self,kind:Word|None=None,source:Key|None=None,offset:Offset=0):
        """按全工程快照中尚未解决的问题代码和来源列举。返回的是问题记录数，非冲突组数或独立缺陷数。
        不核实当前文件内容。原生设计问题可用 inspect_issue 回读。图片未读和缺少可提取文本可出现在同一页。"""
        from .project import page
        doc=None
        if source:
            doc,sha=self.refs.get(source,"source")
            self.touch(doc,sha)
        docs=self.documents
        rows=[]
        for key,i in sorted(self.state["issues"].items()):
            code=i["kind"]
            if (kind and code!=kind) or (doc and doc!=i["source"]):
                continue
            b=docs.get(i["source"])
            src=self.source_ref(i["source"],b["sha256"]) if b and b.get("snapshot") else None
            rows.append(dict(issue=self.refs.bind("issue",key),kind=code,source=src,
                             targets=len(i["targets"]),location=position(i.get("detail",{})),
                             canRereadDesign=bool(src and code in issue_sources.KINDS)))
        data=page(rows,offset,7)
        data.update(snapshotOnly=True,counts=dict(Counter(i["kind"] for i in rows).most_common(24)))
        return result(data,"issues",data=data)

    @tool
    def inspect_issue(self,issue:Key,record:Offset=0):
        """重读一条原生设计归属或焊盘问题。逐次核对源文件、解析记录和快照，record 从 0 开始。
        只证明定位。未确认的父板、网络或实物信息仍待核。未读图片不伪装为已看图。"""
        uid,=self.refs.get(issue,"issue")
        i=self.state["issues"].get(uid)
        require(i and i["kind"] in issue_sources.KINDS,"issue.unsupported","requires a different reader")
        ident=self.lib.issue_reader(self.key).read(self.w,self.rev,uid)
        doc=i["source"]
        sha=self.documents[doc]["sha256"]
        self.touch(doc,sha)
        require(record<len(ident["records"]),"issue.range","record")
        raw=ident["records"][record]
        ctx=ident["context"]
        data=dict(kind=i["kind"],source=self.source_ref(doc,sha),snapshot=sha[:12],record=record,
                  count=len(ident["records"]),nativeKind=ctx["nativeKind"],line=raw["line"],
                  locatorReplayed=True,truncated=raw["truncated"],resolved=False,
                  designator=safe_word(ctx.get("designator"),self.shared,designator=True),
                  terminal=safe_word(ctx.get("terminal"),self.shared,designator=True))
        if ctx["nativeKind"]=="PCB":
            data["layout"]=self.design_ref(doc,sha,ctx["member"])
        return result(data,"issue_quote",uid=uid,doc=doc,sha=sha,record=record,
                      expected=digest(packed(ident).encode()))


def show(d,project,kind,a):
    from ..dialog import analysis,disagreements as survey,gaps
    from ..dialog.scenes import cards,node
    if kind=="slide_picture":
        from base64 import b64encode
        from ..slide_picture import reopen
        from ..dialog.scenes import scene
        proof,pixels=reopen(d.lib,d.key,d.state,a["uid"],a["index"])
        require(digest(packed(proof).encode())==a["expected"],"source.locator","changed picture")
        d.view=scene(f'第 {proof["page"]} 页 · 嵌入原图',note="原图可能包含图页上裁去的部分 · 内容尚待核对",kind="list")
        d.view["slidePicture"]=dict(proof,filename=d.source_name(proof["doc"]),content=b64encode(pixels).decode("ascii"))
        d.task="C3"
        return
    if kind=="gap_overview":
        from .coverage import present
        return present(d,project,a)
    if kind=="issues":
        data=a["data"]
        rows=[]
        for r in data["rows"]:
            doc=project.refs.get(r["source"],"source")[0] if r["source"] else None
            label=gaps.CATEGORIES.get(r["kind"],gaps.MISC)[0]
            p=r["location"].get("page")
            rows.append(node(r["issue"],label,d.source_name(doc) if doc else "来源待查",
                             tag=f"第 {p} 页" if p else "待核",tone="warning"))
        d.view=cards("待核记录",rows,limit=d.limit,note=f'共 {data["total"]} 条 · 当前修订的记录，未回读原件')
        return
    if kind=="issue_quote":
        fresh=d.lib.issue_reader(d.key).read(d.w,d.rev,a["uid"])
        require(digest(packed(fresh).encode())==a["expected"],"issue.stale","changed original")
        raw=fresh["records"][a["record"]]
        d.original=raw["excerpt"]
        d.original_title=f'{d.source_name(a["doc"])} · 第 {raw["line"]} 行'
        d.original_note=f'已定位 · {a["sha"][:12]} · 问题未解决'+(" · 节选" if raw["truncated"] else "")
        return analysis.raw_page(d,0)
    s=dict(result=a["audit"],key=d.key,deferred=(),survey=True,category=a["category"])
    survey.verify(d,s)
    if "case" not in a:
        return survey._list(d,s,a["category"],a["offset"])
    s.update(case=a["case"],index=a["record"],recordSize=1,mode="records")
    if a["original"]:
        return survey._quote(d,s,a["record"])
    return survey._records(d,s,a["case"],a["record"])
