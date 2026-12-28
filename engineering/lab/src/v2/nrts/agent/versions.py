"""Typed local design operations. Read-only review in workers, single-use host approval on presentation."""
from typing import Annotated,Literal
from pydantic import BaseModel,Field

from .. import version_desk,variants
from ..kernel import Problem,digest,packed,require
from .contract import Key,Offset,STRICT,Word,result,safe_word,tool

Number=Annotated[int,Field(gt=0,le=2**53-1)]
Category=Literal["overview","values","checks","links","connections","flows","interfaces","parts",
                 "ports","declarations","issues","sources"]


class Point(BaseModel):
    model_config=STRICT
    design:Key|None=None
    revision:Number|None=None


class Choice(BaseModel):
    model_config=STRICT
    conflict:Key
    use:Literal["current","proposed"]


def stamp(r):
    return digest(packed({k:v for k,v in r.items() if k!="ticket"}).encode())


def labels(row):
    return dict(revision=row["revision"],main=row["main"],savedRevisions=[k["revision"] for k in row["saved"][:12]],
                moreSaved=len(row["saved"])>12,historyLimit=250,
                latestSaved=row["saved"][0]["revision"] if row["saved"] else None)


def text_value(p,item):
    if item is None:
        return None
    return dict(name=safe_word(item["path"].split("::")[-1],p.shared),
                value=item["value"],role=item["role"])


def difference(p,row):
    info=dict(category=row["category"],change=row["change"])
    if row["category"] in ("parts","ports","connections","interfaces","flows","declarations"):
        for key in ("before","after"):
            if side:=row[key]:
                info[key]=dict(name=safe_word(side["path"].split("::")[-1],p.shared),
                               ends=[safe_word(v["path"].split("::")[-1],p.shared) for v in side.get("ends",[])])
    return info


class DesignVersions:
    def setup_versions(self,d):
        self.versioned=bool(self.draft and d.config.get("versions"))
        self.recovery=getattr(d,"recovery_origin",None) if d.config.get("recovered") and not self.draft else None
        self.version_pins={}
        self.comparisons={}
        self.known_conflicts=frozenset(getattr(getattr(d,"live",None),"merge_shown",()))

    def version_probe(self,action,**kw):
        require(self.versioned,"access.release","versions disabled")
        r=version_desk.inspect_version(self.lib,self.key,dict(base=self.rev,client=self.scope[0],action=action,**kw))
        require("ticket" not in r and "token" not in r,"agent.preview","read only")
        return r

    def version_rows(self):
        r=self.version_probe("options")
        for row in r["projects"]:
            version=row["revision"],row["head"]
            require(self.version_pins.setdefault(row["key"],version)==version,
                    "release.stale","version changed during investigation")
        return r["projects"],len(r["warnings"])

    def verify_version_pins(self):
        for key,(rev,head) in self.version_pins.items():
            self.check()
            v=version_desk._Inspection(self.lib,key)
            with v.w.db() as db:
                actual=db.execute("SELECT MAX(rev) FROM history").fetchone()[0]
            require(rev==actual and head==v.head(),"release.stale","design changed")

    def design_id(self,row):
        return self.refs.bind("alternative",row["key"],row["revision"],row["head"])

    def version_row(self,rows,ref=None):
        if not ref:
            return next(row for row in rows if row["key"]==self.key)
        key,rev,head=self.refs.get(ref,"alternative")
        item=next((row for row in rows if row["key"]==key),None)
        require(item and rev==item["revision"] and head==item["head"],"release.stale","select design again")
        return item

    @tool
    def version_status(self,match:Word|None=None,offset:Offset=0):
        """只读查询当前同一工程的原方案、独立方案、草稿修订号、已保存的本机版本。match 为完整方案名。
        当前为只读恢复副本时，仅说明如何返回。没有同步远程仓库。"""
        from .project import page
        if self.recovery:
            return result(dict(recovered=True,canReturnToOrigin=True,editable=False))
        options,warnings=self.version_rows()
        rows=[x for x in options if not match or match.casefold()==x["name"].casefold()]
        data=page(rows,offset,min(self.view_limit,5))
        chosen=data["rows"]
        data.update(rows=[dict(labels(v),design=self.design_id(v),current=v["key"]==self.key,
                               name=safe_word(v["name"],self.shared)) for v in chosen],
                    expectedDesigns=len(options),warnings=warnings,localOnly=True)
        return result(data,"versions",selected=chosen,offset=offset,total=len(rows))

    @tool
    def open_design(self,design:Key|None=None,return_from_recovery:bool=False):
        """在用户要求切换时打开 version_status 列出的同工程另一个设计，切换清除原会话选择和历史。
        从恢复副本返回须只传 return_from_recovery=true。切换本身不修改或合并任何设计。"""
        if return_from_recovery:
            require(self.recovery and design is None,"variant.family","not a recovery copy")
            key=self.recovery
            rev=self.lib.workspace(key).read()[0]
        else:
            require(design and not self.recovery,"variant.family","select design")
            row=self.version_row(self.version_rows()[0],design)
            key,rev=row["key"],row["revision"]
        require(key!=self.key,"agent.unchanged","already selected")
        return result(dict(revision=rev,switchOnlyIfDisplayed=True),"open_design",key=key,rev=rev)

    def point(self,rows,x):
        row=self.version_row(rows,x.design)
        rev=x.revision or row["revision"]
        require(rev<=row["revision"],"variant.point","unknown revision")
        return dict(point=dict(project=row["key"],revision=rev),latest=x.revision is None,
                    name=row["name"])

    @tool
    def compare_versions(self,left:Point,right:Point,area:Category="overview",offset:Offset=0,detail:bool=False):
        """分别给出 left、right。未给 design 指当前方案，未给 revision 指该方案当前草稿。
        概览不接受 detail 或分页。values 只列可对照的行，basis 给出可相减的工况依据。links 列出连接。
        按 next 续页，为空不得续查。detail 只展开有效项，offset 从 0 起。核对的是两侧保存的模型，不能推断实测。
        无相同工况和直接可比依据时不得由数值差猜测节能、性能或因果。仅比较保存的资料记录。"""
        from ..dialog.version_review import Pair
        rows,_=self.version_rows()
        a,b=self.point(rows,left),self.point(rows,right)
        require(a["point"]!=b["point"],"variant.point","two different revisions")
        lookup=packed([a["point"],b["point"]])
        if lookup not in self.comparisons:
            self.comparisons[lookup]=self.version_probe("compare",left=a["point"],right=b["point"])
        else:
            self.verify_version_pins()
        report=self.comparisons[lookup]
        pair=Pair(self.key,self.rev,a,b,report)
        info={k:report[k] for k in ("graphChanges","linkChanges","issueChanges","checks","omittedAttributes","truncated")}
        info.update(leftRevision=a["point"]["revision"],rightRevision=b["point"]["revision"],area=area,
                    counts=report["details"]["counts"],changedFiles=len(report["files"]),
                    comparedStoredSnapshots=True,values=len(pair.values()),declaredDeltaOnly=True,
                    noPhysicalMeasurement=True,detailIndexBase=0)
        count=pair.total(area) if area!="overview" else 0
        width=1 if detail else (2 if self.frame["condensed"] or self.view_limit<=4 else 4)
        require((area!="overview" or not detail) and (0<=offset<count or (not count and not offset and not detail)),
                "variant.page","select a valid item")
        if area in ("overview","values"):
            info["rows"]=[dict(before=text_value(self,x["before"]),after=text_value(self,x["after"]),
                              delta=x["delta"],reason=x["reason"],basis=x["basis"]) for x in pair.values()[offset:offset+width]]
        elif area!="checks" and count:
            details=self.version_probe("compare_page",left=a["point"],right=b["point"],
                                       stamp=report["details"]["stamp"],category=area,offset=offset,limit=width)
            info["rows"]=[difference(self,row) for row in details["rows"]]
        info.update(totalInArea=count if area!="overview" else None,offset=offset,
                    lastValidOffset=count-1 if count else None,
                    next=offset+width if offset+width<count else None)
        return result(info,"compare_versions",pair=pair,area=area,offset=offset,detail=detail)

    def version_proposal(self,op,args,review,**info):
        return result(dict(operation=op,saved=False,localOnly=True,requiresHumanApproval=True,**info),
                      "version_preview",operation=op,request=args,seal=stamp(review))

    @tool
    def prepare_version(self,operation:Literal["save","fork","restore","restore_with_evidence"],
                        revision:Number|None=None,name:Word|None=None):
        """申请本机 Git 版本预览。save 只保存当前工程修订。fork 须给已保存的修订号和明确的新方案名。
        restore 在独立只读副本恢复，restore_with_evidence 还核查并附带本地依据。均须人确认。
        不能跳过问题、规则或来源核验，不能同步外部仓库。"""
        current=self.version_row(self.version_rows()[0])
        if operation=="save":
            require(name is None and revision in (None,self.rev),"variant.point","save current only")
            try:
                r=self.version_probe("review")
            except Problem as e:
                if e.code!="release.unresolved":
                    raise
                return result(dict(eligible=False,saved=False,blocked=e.code,issues=len(self.state["issues"])),
                              "release_issues")
            if not r["changed"]:
                return result(dict(saved=False,changed=False,alreadySaved=True))
            return self.version_proposal("review",{},r,eligible=True,revision=self.rev,graphChanges=len(r["graph"]),
                        parameters=len(r["literals"]),uncompared=r["uncheckedLiterals"],verification=r["verification"],
                        changedFiles=len(r["files"]),citations=r["citationCount"],sources=r["sourceCount"],
                        modelFiles=r["fileCount"],importedModelUnits=r["modelSourceCount"])
        points=[o for o in current["saved"] if o["revision"]==revision]
        require(len(points)==1,"variant.point","select a saved revision")
        args=dict(commit=points[0]["commit"])
        if operation=="fork":
            require(name and name in self.question,"variant.name","user must give the new name")
            r=self.version_probe("fork_review",**args,name=name)
            return self.version_proposal("fork_review",dict(args,name=name),r,fromRevision=revision,
                                         independent=True,elements=r["elements"],documents=r["documents"])
        require(name is None,"agent.arguments","no name for restoration")
        op="restore_bound" if operation=="restore_with_evidence" else "restore"
        r=self.version_probe(op,**args)
        return self.version_proposal(op,args,r,readOnlyCopy=True,verifiedRevision=r["revision"],
                            citationsAudited=r["citationCount"],documentsIncluded=r.get("documents",0))

    @tool
    def prepare_merge(self,design:Key,choices:Annotated[list[Choice],Field(max_length=12)]|None=None,
                      offset:Offset=0):
        """在原方案核对一个已保存的独立方案。无分歧时预览合入原草稿，有分歧时先展示给用户，
        仅在后续轮按用户指明的值传入 choices。position 是分歧表序号，owners 是已共享的所属路径片段。
        同名先问所属对象或序号，不可猜测。current 保留原方案，proposed 采用传入值。
        原方案、来源或共同起点变动后必须重新核对。合并不自动保存正式版本。"""
        from .editor import effect_summary
        rows,_=self.version_rows()
        peer=self.version_row(rows,design)["key"]
        require(peer!=self.key and self.version_row(rows)["main"],"variant.family","primary workspace only")
        initial=self.version_probe("merge_review",peer=peer,choices={})
        signature=stamp(initial)
        available={}
        summary=[]
        for position,item in enumerate(initial["conflicts"],1):
            ref=self.refs.bind("divergence",design,signature,item["id"])
            available[ref]=item["id"]
            segments=item["path"].split("::")
            summary.append(dict(conflict=ref,position=position,name=safe_word(segments[-1],self.shared),
                                owners=[safe_word(s,self.shared) for s in segments[:-1]],
                                **{k:item[k] for k in ("base","current","proposed")}))
        resolved={}
        for choice in choices or ():
            require(choice.conflict in available and choice.conflict in self.known_conflicts and
                    available[choice.conflict] not in resolved,"variant.resolution","show the current conflict first")
            resolved[available[choice.conflict]]=choice.use
        if len(resolved)<len(available):
            require(offset<len(summary),"agent.offset","conflict group")
            end=offset+min(3,self.view_limit)
            page=summary[offset:end]
            revisions=dict(base=initial["ancestorRevision"],current=initial["base"],proposed=initial["revision"])
            return result(dict(eligible=False,saved=False,blocked="variant.conflict",rows=page,total=len(summary),
                               next=end if end<len(summary) else None,alreadyChosen=len(resolved),revisions=revisions),
                          "merge_conflicts",rows=initial["conflicts"][offset:end],peer=peer,total=len(summary),
                          offset=offset,revisions=revisions,shown=[v["conflict"] for v in page])
        args=dict(peer=peer,choices=resolved)
        r=self.version_probe("merge_review",**args) if resolved else initial
        require(all(r[k]==initial[k] for k in ("ancestor","source","revision","base")),
                "release.stale","merge changed")
        if not r["eligible"]:
            return result(dict(saved=False,eligible=False,blocked=r["blocked"],skipped=r["skipped"]))
        return self.version_proposal("merge_review",args,r,resolved=len(resolved),
                                     incoming=r["revision"],**effect_summary(self,r))


def show(d,project,kind,a):
    from ..dialog import version_review
    project.verify_version_pins()
    from ..dialog.scenes import cards,node
    from ..dialog.versions import display
    if kind=="open_design":
        require(d.lib.workspace(a["key"]).read()[0]==a["rev"],"release.stale","destination changed")
        d.connect(a["key"])
        d.alternative=True
        d.overview()
        d.task="I2"
        return
    if kind=="versions":
        tiles=[]
        for v in a["selected"]:
            latest=v["saved"][0]["revision"] if v["saved"] else None
            tiles.append(node(v["key"],v["name"],f"草稿 {v['revision']} · "+
                              (f"已保存 {latest}" if latest else "尚未保存版本"),
                              tag=("原方案" if v["main"] else "独立方案")+(" · 当前" if d.key==v["key"] else "")))
        d.view=cards("本机方案",tiles,limit=d.limit,note=f"本次查询共 {a['total']} 个方案 · 未同步外部仓库")
        d.task="I1"
        return
    if kind=="release_issues":
        from ..dialog.gaps import Gaps
        d.gaps=Gaps(d,whole=True)
        d.gaps.home()
        d.task="I1"
        return
    if kind=="compare_versions":
        pair=a["pair"]
        pair.verify(d)
        args=d,pair,a["area"],a["offset"],version_review._width(d)
        if a["detail"]:
            version_review.detail(*args)
        else:
            version_review.listing(*args)
        return
    if kind=="merge_conflicts":
        rows=[node(x["id"],x["path"].split("::")[-1],
                   "原方案 "+display(x["current"])+" · 传入 "+display(x["proposed"]),
                   tag="共同起点 "+display(x["base"]),tone="warning") for x in a["rows"]]
        d.view=cards("合并分歧 · "+d.lib.projects[a["peer"]]["name"],rows,
                     note=f"共 {a['total']} 项分歧 · 未合并",limit=d.limit)
        # Keep long and sensitive qualified paths in the host. The provider
        # only receives shared names and positions in this checked list.
        d.view["divergence"]=dict(
            current=d.config["name"],proposed=d.lib.projects[a["peer"]]["name"],
            revisions=a["revisions"],total=a["total"],offset=a["offset"],
            rows=[dict(position=a["offset"]+i,path=x["path"].split("::"),
                       **{k:display(x[k]) for k in ("base","current","proposed")})
                  for i,x in enumerate(a["rows"],1)])
        d.task="I4"
        d.live.merge_shown.update(a["shown"])
        return
    require(kind=="version_preview","agent.display","unknown version view")
    op=a["operation"]
    require(op in ("review","restore","restore_bound","fork_review","merge_review"),
            "agent.preview","unsupported version operation")
    r=d.versions.request(op,**a["request"])
    try:
        require(r.get("ticket") and stamp(r)==a["seal"],"release.stale","new review required")
        d.alternative=True
        if op=="review":
            return d.versions.publication(r)
        if op=="fork_review":
            return d.versions.forking(r)
        if op=="merge_review":
            return d.versions.merging(a["request"]["peer"],r)
        return d.versions.restoring(r,op=="restore_bound")
    except Exception:
        with d.lib.lock:
            d.lib.reviews.pop(r.get("ticket"),None)
        raise
