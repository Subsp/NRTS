"""Proposal builders. A provider can never obtain or spend a library ticket."""
from collections import Counter
from typing import Annotated, Literal

from pydantic import Field

from .. import native, net_intake, refresh
from ..kernel import require
from .contract import Key, Offset, Word, result, tool


class Changes:
    def proposal(self,job,*,follow=False,**stats):
        require(self.draft,"author.disabled","read only")
        from .mission import MAX_FOLLOW_UPS
        follow=bool(follow and self.stage<MAX_FOLLOW_UPS)
        return result(dict(operation=job["kind"],saved=False,requiresHumanApproval=True,
                           remainingFollowUps=max(0,MAX_FOLLOW_UPS-self.stage),
                           continueAfterApproval=follow,**stats),"preview",job=job,follow=follow)

    @tool
    def sources(self,match:Word|None=None,changed_only:bool=False,offset:Offset=0,shared_only:bool=False):
        """按已授权相对文件名片段查资料并重算文件散列。返回脱敏句柄、类型、当前与快照指纹、直接引用数和异常。
        shared_only 只列本次授权的文档和设计。changed_only 可查看换版或失联项。"""
        from ..kernel import Problem
        from .project import page
        rows=[]
        for doc,b in sorted(self.documents.items()):
            if not b.get("snapshot"):
                continue
            if shared_only and doc not in self.excerpt_grants and doc not in self.design_grants:
                continue
            name="/".join(b.get("inboxPath",[])) or self.lib.sources.get(doc,doc)
            if match and match.casefold() not in str(name).casefold():
                continue
            self.check()
            old=b["sha256"]
            current=error=None
            try:
                current,_=refresh.read(self.lib,self.key,self.state,doc,current=False)
                self.bound[doc]=current
            except (Problem,OSError) as e:
                error=getattr(e,"code","source.unavailable")
            if changed_only and current==old:
                continue
            rows.append(dict(source=self.source_ref(doc,old),extension=b["ext"],snapshot=old[:12],
                             excerptAllowed=self.excerpt_grants.get(doc)==old==current,
                             designLabelsAllowed=self.design_grants.get(doc)==old==current,
                             current=current[:12] if current else None,links=len(b["links"]),
                             status="unknown" if not current else "changed" if current!=old else "same",
                             error=error))
        info=page(rows,offset,8)
        info["counts"]=dict(Counter(r["status"] for r in rows))
        return result(info,"sources",data=info)

    @tool
    def model_check(self):
        """原生重新编译，核对模型索引、约束和验证结果。零条断言不是设计满足要求的证据。"""
        checked=native.check_state(self.state)
        verification=checked.get("verification",{})
        facts={k:checked.get(k) for k in ("errors","warnings")}
        facts.update({k:verification.get(k) for k in ("satisfied","violated","undecided","status")})
        facts["rules"]=len(verification.get("rules",()))
        return result(facts,"checks",data=facts)

    @tool
    def prepare_import(self,step:Literal["scan","recover","scan_and_recover"],continue_after_approval:bool=False):
        """请求本机准备一项预览。scan 仅扫描当前授权目录并预览附加。
        recover 从已导入的正式对象和关系记录恢复工程，不将示意提升为正式连接。
        空草稿明确要整目录建模时，scan_and_recover 在一份预览里完成全目录附加与正式结构恢复。
        可直接请求，不必先查目录。仅当所有文件均可附加且有根对象记录可用。
        pendingParsing 表示只确认了文件范围，具体结果等宿主完整解析。用户要求分步时分别用 scan、recover。
        多步骤目标请设 continue_after_approval=true。确认后在新修订上继续调查、复核结果或准备下一步，仍无写入权。"""
        require(self.folder,"launch.folder","no approved source")
        if step in ("scan","scan_and_recover"):
            require(not {"directory","first_build","first_records"}.intersection(self.completed)
                    or (step=="scan" and "directory" in self.completed
                        and any(r["status"]=="ready" for r in self.inventory_rows())),
                    "agent.step_completed","scan already confirmed")
            if step=="scan":
                return self.proposal(dict(kind="directory"),follow=continue_after_approval)
            from ..first_records import complete,preflight
            require(self.rev==0 and "approved" in self.lib.projects[self.key],
                    "first.occupied","requires an empty draft and an approved folder")
            if hasattr(self,"_directory_rows"):
                rows=self.inventory_rows()
                require(complete(rows),"first.incomplete","check the full set and root record")
                scope=dict(attachments=len(rows),reportedIssues=sum(r.get("issues",0) for r in rows),
                           pendingParsing=False)
            else:
                count,pin=preflight(self.lib,self.key,self.progress_directory)
                require(self.observed_directory in (None,pin),"source.stale","folder changed")
                self.observed_directory=pin
                scope=dict(filesToCheck=count,pendingParsing=True)
            return self.proposal(dict(kind="first_records",folder=self.observed_directory),
                                 follow=continue_after_approval,pendingCompilation=True,
                                 sketchesAreNotConnections=True,**scope)
        from ..project_model import FILE
        require(FILE not in self.state.get("native",{}),"project.exists","already recovered")
        require(any(b.get("inboxPath",[])[-1:]==["对象.json"] for b in self.documents.values()),
                "agent.no_records","no formal records")
        return self.proposal(dict(kind="project"),follow=continue_after_approval)

    @tool
    def recheck_import(self):
        """重读获准目录中的正式对象和关系记录，逐项比较已恢复模型、两端身份和字段引用。
        返回部件、端口、连接、保留示意等计数，可直接显示整机。只证明记录一致，不确认实际装配。"""
        from .. import formal_edits as edits
        require(edits.active(self.state) and not self.book.scope_file,
                "project.missing","no imported project in view")
        self.check()
        counts=edits.verify_files(self.lib,self.key,self.w,self.state)
        if edits.FIELD in self.state:
            edits.validate(self.w,self.state)
        for doc,sha in edits.inputs(self.state).items():
            self.touch(doc,sha)
        additions=edits.manual(self.state)
        facts=dict(counts,modelReproduced=True,semanticDecision=False,
                   additionalDeclarations=len(additions),
                   additionalConnections=sum(self.state["items"][k]["kind"]=="connection" for k in additions))
        if self.has_atlas:
            frame,view=self.model(None,"structure","keep",0)
            return dict(facts,viewport=frame),view
        return result(facts,"model",uid=None,offset=0,density="keep",facet="structure")

    @tool
    def prepare_refresh(self,source:Key,mode:Literal["auto","exact","invalidate"]="auto",
                        continue_after_approval:bool=False):
        """针对一个已变化快照分析依赖。auto 有逐字节同包证明时先执行只读复验，返回已独立重建的引用数，
        其他情况返回失效影响。exact 强制复验，失败不降级。invalidate 只预估失效。展示预览后由用户决定是否换版。"""
        doc,prior=self.refs.get(source,"source")
        binding=self.documents[doc]
        require(binding["sha256"]==prior,"source.stale","wrong source")
        sha,data=refresh.read(self.lib,self.key,self.state,doc,current=False)
        require(prior!=sha,"agent.unchanged","unchanged")
        self.bound[doc]=sha
        from .. import archive_witness,design_revalidation
        eligible=None
        if mode!="invalidate" and design_revalidation.supports(self.state,doc):
            eligible=archive_witness.same_payload(binding,data,archive_witness.contents(data))
        require(mode!="exact" or eligible,"archive.contents","cannot prove equality")
        impacted=refresh.affected(self.state,doc)
        stats=dict(prior=prior[:12],observed=sha[:12],matchingContents=eligible,
                   direct=sum(x is None for x in impacted.values()),dependentClosure=len(impacted),
                   rechecked=0,linksToRecheck=len(binding["links"]))
        if eligible:
            # The model must be able to distinguish permission to attempt a proof
            # from a successful proof. A read-only preview never issues a ticket.
            trial=design_revalidation.run(self.lib,self.key,self.w,
                                          dict(base=self.rev,doc=doc),True)
            proof=trial["revalidation"]
            require(trial["sha"]==sha and not trial["saved"],"source.stale","snapshot expired")
            require(proof["rechecked"]==len(binding["links"]) and not trial["invalidated"],
                    "archive.evidence","incomplete proof")
            stats.update(rechecked=proof["rechecked"],verifiedFiles=len(proof["files"]),
                         sameNativeModel=True,invalidated=0,linksToRecheck=0)
        return self.proposal(dict(kind="revalidate_layout" if eligible else "refresh",doc=doc),
                             follow=continue_after_approval,**stats)

    @tool
    def prepare_networks(self,layout:Key,complete_set:Key|None=None,
                         networks:Annotated[list[Key],Field(min_length=1,max_length=30)]|None=None,
                         continue_after_approval:bool=False):
        """根据 networks 回执内的完整集或逐网句柄二选一，重新校验同一版图后请求局部建模预览。
        永远包含所选网络全部焊盘；不跳过不完整的指定网，不宣称已写入。"""
        require(bool(complete_set)!=bool(networks),"network.selection","choose one")
        design=self.design(layout)
        ids=[]
        if complete_set:
            owner,occurrences=self.refs.get(complete_set,"network_set")
            require(owner==layout,"agent.layout","wrong scope")
            ids=list(occurrences)
        review=net_intake.review(self.reader,self.w,self.rev,**design,components=ids,cancelled=self.stop)
        require(review.summary["parent"],"layout.parent","missing parent")
        keys=([r["net"] for r in review.rows if r["state"]=="complete"] if complete_set else
              [self.net(layout,h) for h in networks])
        require(keys and len(set(keys))==len(keys),"network.selection","empty or duplicate")
        footprint=review.size(keys)
        require(footprint["withinBudget"],"layout.size","too large")
        # Reconstruct both the previous subgraph and the proposed union on a read-only
        # workspace. A complete source network may already be saved or now be stale.
        require(self.draft,"author.disabled","read only")
        from .. import network_draft
        job=dict(kind="network",nets=sorted(keys),**design)
        trial=network_draft.run(self.lib,self.key,self.w,dict(job,base=self.rev),True)
        require(not trial["saved"],"agent.preview","dry run")
        data=dict(scope=footprint,unselectedInScope=review.summary["scoped"]-len(keys),
                  countsInScope=review.summary["counts"],previouslyModeled=trial["previous"],
                  resultingModel={k:trial[k] for k in ("components","pads","nets","connections","citations")},
                  eligible=trial["eligible"],unchanged=trial["unchanged"],newNetworks=len(trial["added"]))
        if not trial["eligible"]:
            return result(dict(data,saved=False))
        return self.proposal(job,follow=continue_after_approval,**data)
