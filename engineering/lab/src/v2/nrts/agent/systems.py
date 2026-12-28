"""Source-driven system construction and explicit configuration boundaries."""
from collections import Counter

from .. import assembly,register_review,refresh
from ..kernel import require
from .contract import Key,Offset,Word,ScopeMismatch,result,safe_word,tool


class Systems:
    def scopes_in_source(self):
        if hasattr(self,"_scopes"):
            return self._scopes
        # Every row used for choosing a build comes from an authorised file.
        # The compiler independently re-opens and replays relevant documents.
        docs=set(register_review.authorized(self.lib,self.key,self.state))
        expected={d for d,b in self.documents.items() if b.get("schedules")}
        require(docs==expected,"investigation.scope","inaccessible register")
        for doc in docs:
            self.check()
            sha,_=refresh.read(self.lib,self.key,self.state,doc)
            self.touch(doc,sha)
        found=assembly.choices(self.w,self.rev)
        self._scopes=found["choices"],found["unknown"]
        return self._scopes

    @tool
    def system_scopes(self,system:Word|None=None,revision:Word|None=None,
                      configuration:Word|None=None,condition:Word|None=None,basis:Word|None=None,
                      built_only:bool=False,offset:Offset=0):
        """枚举已导入设备、接线、参数登记表的整机范围。按系统、设计版本、构型、工况、依据逐字段精确筛选。
        返回每组输入行数及是否已有模型。图面上显示本机真实范围名。不同范围不推定为冲突或同一个实物。
        多组时先让人核对，用明确条件再次筛选至唯一再打开或预览。旧式正式工程记录使用 prepare_import。"""
        from .project import page
        choices,missing=self.scopes_in_source()
        filters=dict(system=system,revision=revision,configuration=configuration,condition=condition,basis=basis)
        selected=[s for s in choices if (not built_only or s["generated"]) and all(
                v is None or s["scope"][k]==v for k,v in filters.items())]
        data=page(selected,offset,5)
        raw=data["rows"]
        rows=[]
        for c in raw:
            target=self.refs.bind("operating_scope",c["key"],len(selected)==1)
            supplied={k:safe_word(v,self.shared) for k,v in c["scope"].items()}
            missing_axes=[k for k,v in c["scope"].items() if not v]
            rows.append(dict(scope=target,knownNames=supplied,missing=missing_axes,
                             active=self.scope[2]==c["key"],built=c["generated"],
                             equipmentRows=c["equipment"],connectionRows=c["connection"],
                             parameterRows=c["parameter"],invalidRows=c["invalid"]))
        data.update(rows=rows,unassignedRows=missing,allGroups=len(choices),uniqueSelection=len(selected)==1,
                    physicalApplicability="unknown",countsAreInputRows=True)
        return result(data,"scopes",rows=raw,missing=missing,total=len(selected),offset=offset)

    def scope_choice(self,scope):
        group,unique=self.refs.get(scope,"operating_scope")
        require(unique,"schedule.ambiguous","filter to one scope")
        choices,missing=self.scopes_in_source()
        found=next((r for r in choices if r["key"]==group),None)
        require(found,"schedule.scope","source group changed")
        return found

    @tool
    def prepare_system_import(self,system:Word|None=None,continue_after_approval:bool=False,
                              revision:Word|None=None,configuration:Word|None=None,
                              condition:Word|None=None,basis:Word|None=None):
        """用户要求从目录资料建整机时，在空白草稿将登记表导入和建模合成一份待确认的预览。
        仅支持一个明确范围的完整登记表，可含接线表明确引用并能逐端复核的 .epro2 设计。全目录须无例外。
        按明确条件逐列传入。system 仅系统名，revision 为版本，configuration 为构型，condition 为工况，basis 为依据类型。不得把版本拼入系统名。
        不适用于分步、仅扫描、导入已有模型或正式记录恢复。后续要调查则传 continue_after_approval=true。
        失败时不要猜选范围或丢弃记录，可先单独预览导入。确认前不会保存。"""
        from ..first_build import job_for,prepare
        require(self.folder and self.draft,"author.disabled","approved folder required")
        require("first_build" not in self.completed,"agent.step_completed","already created")
        files,plan=prepare(self.lib,self.key,self.w,self.rev,self.progress_directory,self.observed_directory)
        self.observed_directory=files.folder
        filters=dict(system=system,revision=revision,configuration=configuration,condition=condition,basis=basis)
        mismatches={k for k,v in filters.items() if v is not None and v!=plan.scope[k]}
        # Keep explicit user-supplied dimensions on retries. A model may repair
        # its field assignment, but cannot drop a bound or substitute a value
        # that the user did not share. Never export the rest of the source row.
        required=getattr(self,"_required_scope_fields",{})
        for key,previous in required.items():
            if previous==filters[key]:
                continue
            # An engineer-supplied combined label may be split into explicit
            # columns only if those exact values reproduce the entire label.
            # An unknown revision or extra suffix cannot simply disappear.
            if key=="system" and filters[key]:
                from itertools import combinations
                parts=[v for k,v in filters.items() if k!=key and v]
                if any(previous==sep.join((filters[key],*tail))
                       for size in range(1,len(parts)+1) for tail in combinations(parts,size)
                       for sep in (" ",""," · ")):
                    continue
            mismatches.add(key)
        if mismatches:
            for k,v in filters.items():
                if safe_word(v,self.shared):
                    required.setdefault(k,v)
            self._required_scope_fields=required
            raise ScopeMismatch(plan.scope,self.shared,mismatches)
        stats={k:plan.summary[k] for k in ("objects","ports","links","series","citations","operatingParameters")
               if k in plan.summary}
        return self.proposal(job_for(files,plan),follow=continue_after_approval,
                             attachments=len(files.state["bindings"]),registers=len(plan.inputs),
                             designs=len(files.design_inputs),verifiedPairs=files.verified_pairs,
                             uniqueScope=True,physicalApplicability="unknown",
                             knownScope={k:safe_word(v,self.shared) for k,v in plan.scope.items()},
                             pendingCompilation=True,**stats)

    @tool
    def prepare_system(self,scope:Key,continue_after_approval:bool=False):
        """从 system_scopes 的唯一指定组预编译原生整机结构、端口、接口、参数和流。返回保留量与隔离原因。
        不补造方向、失踪端点或实装。已有范围若资料未变，不重复构建。确认前不写入。
        需在确认后复核新模型时设置 continue_after_approval，后续修改仍需确认。"""
        choice=self.scope_choice(scope)
        group=choice["key"]
        require(self.draft,"author.disabled","read only")
        if choice["generated"]:
            require(group in assembly.support_changes(self.w,self.state),"agent.unchanged","already built")
        self.check()
        job=dict(kind="assembly",group=group)
        r=assembly.run(self.lib,self.key,self.w,dict(job,base=self.rev),True)
        require(not r["saved"],"agent.preview","read only")
        summary={k:r.get(k) for k in ("objects","ports","links","relations","attributes","series","citations",
                                       "files","quarantined","partial","eligible","evidenceReview","violated",
                                       "physicalApplicability","retainedManual","enrichedEquipment")}
        summary.update(enrichedEquipment=r.get("enrichedEquipment",0),removals=len(r["removed"]),changedEndpoints=len(r["changedEnds"]),
                       exampleBlockers=dict(Counter(row["reason"] for row in r["samples"])),
                       samplesComplete=len(r["samples"])==r["quarantined"])
        if not r["eligible"]:
            return result(dict(summary,saved=False))
        return self.proposal(job,follow=continue_after_approval,**summary)

    @tool
    def open_system(self,scope:Key):
        """打开已建模的一个特定整机范围。不同构型切换时旧对象句柄、旧调查游标和历史选区都会失效。"""
        choice=self.scope_choice(scope)
        require(choice["generated"],"schedule.empty","not built")
        group=choice["key"]
        require(group not in assembly.support_changes(self.w,self.state),
                "schedule.changed","refresh or rebuild first")
        stored=self.state["assemblies"][group]
        return result(dict(relations=len(stored["relations"]),quarantined=stored["unresolved"],
                           opensNewScope=True,physicalApplicability="unknown"),"open_scope",group=group)


def present(d,kind,a):
    from ..dialog import scopes
    from ..dialog.scenes import cards
    if kind=="open_scope":
        scopes.focus(d,a["group"])
        return
    d.view=cards("资料中的整机范围",[scopes.describe(r) for r in a["rows"]],limit=d.limit,
                 note=f'匹配 {a["total"]} 组 · 另有 {a["missing"]} 行缺少必要信息')
