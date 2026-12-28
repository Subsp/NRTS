"""Discover, compare and request a review of complete model units. No raw content leaves the host."""
from .. import model_refresh,model_seed
from ..kernel import Problem, digest, require
from .contract import Key, Offset, result, safe_word, tool


def summary(p):
    if not model_seed.authorized(p.lib,p.key):
        return None
    try:
        count=len(model_seed.names(p.lib,p.key))
        return dict(topLevelUnits=count,imported=len(p.state.get("modelSeed",{}).get("units",{})),
                    hasDraft=bool(p.state.get("native")),onlyCopies=True)
    except (Problem,OSError) as e:
        return dict(error=getattr(e,"code","source.unavailable"))


class ModelSources:
    observed_units=None

    def verify_model_sources(self):
        if self.observed_units is not None:
            _,units=model_seed.read(self.lib,self.key)
            require(self.observed_units==units,"source.stale","native sources changed during review")

    def pin_units(self,units):
        require(self.observed_units is None or self.observed_units==units,"source.stale","native sources changed")
        self.observed_units=units

    @tool
    def native_declaration(self,target:Key,original:bool=False,offset:Offset|None=None):
        """用编译器复查部件、端口、关系、需求等具名声明的位置，在本机展示该行。offset 为字符起点。
        默认查当前草稿。original 仅适合导入的未改模型单元，需重读原件。不可当作外部资料或实测证据。"""
        return locate_unit(self,self.resolve(target),offset,original)

    @tool
    def model_sources(self,offset:Offset=0):
        """复查已授权目录顶层的原生 SysML 文件，区分源文件变更、草稿编辑、锁定和未导入。
        首次导入用 prepare_model。已导入换版看 policy，conflict 表示同一文件两边分别改过，禁止覆盖。
        仅当原包文件齐全且无冲突时用 prepare_model_refresh。不递归，不向外发送原文。"""
        from .project import page
        _,units=model_seed.read(self.lib,self.key)
        self.pin_units(units)
        origin=self.state.get("modelSeed")
        baseline=(origin or {}).get("units",{})
        grants=set(self.lib.projects[self.key].get("model_editable",()))
        if origin:
            grants&=self.granted
        result_rows=[]
        for name in sorted(units.keys() | baseline.keys()):
            current=units.get(name)
            before=baseline.get(name)
            actual=self.state.get("native",{}).get(name)
            status=("missing" if not current else "new" if not before else
                    "current" if before==current else "changed")
            result_rows.append(dict(unit=self.refs.bind("model_source",name,(current or {}).get("sha256")),name=safe_word(name,self.shared),
                                    current=current["sha256"][:12] if current else None,
                                    original=before["sha256"][:12] if before else None,
                                    policy=model_refresh.disposition(self.state,name,current,grants),
                                    status=status,editableCopy=name in grants and name not in self.state.get("locked",[]),
                                    edited=bool(before and actual is not None and
                                                before["textHash"]!=digest(actual.encode()))))
        data=page(result_rows,offset,min(self.view_limit,6))
        data.update(imported=bool(origin),changed=sum(row["status"]!="current" for row in result_rows) if origin else None,
                    conflicts=sum(r["policy"]=="conflict" for r in result_rows),
                    blocked=sum(r["policy"] in ("missing","added","protected","conflict") for r in result_rows),
                    onlyCopies=True,topLevelOnly=True,entirePackageRequired=True)
        return result(data,"model_sources",data=data)

    @tool
    def model_source_difference(self,unit:Key,offset:Offset=0):
        """用 model_sources 给出的 unit 对照本地副本与已授权原件的文本差异范围。每页各至多两行。
        原文片段仅在本机展示。literalChange 是编译器定位的唯一数值变化，前者为草稿、后者为原件。
        无此项不可根据行号猜测值。区域可能包含未改行，不表示改动条数，不自动解释语义或裁决冲突。"""
        name,observed=self.refs.get(unit,"model_source")
        files,units=model_seed.read(self.lib,self.key)
        self.pin_units(units)
        require(observed==(units.get(name) or {}).get("sha256"),"source.stale","selected unit changed")
        local=self.state.get("native",{}).get(name)
        require(name in self.state.get("modelSeed",{}).get("units",{}) and name in units and local is not None,
                "seed.inventory","both files required")
        span=model_refresh.changed_range(local,files[name])
        require(span,"seed.same_text","no text difference")
        length=max(span["local"],span["incoming"])
        require(offset<length,"agent.offset","outside difference range")
        info=dict(span=span,offset=offset,next=offset+2 if offset+2<length else None,
                  copyHash=digest(local.encode())[:12],incomingHash=units[name]["sha256"][:12],
                  policy=model_refresh.disposition(self.state,name,units[name],self.granted),
                  localDisplayOnly=True,semanticDecision=False)
        change=model_refresh.literal_change(self.state,name,files[name],span) if not offset else None
        if change and not self.book.includes(change["key"]):
            change=None
        if change:
            info["literalChange"]={k:change[k] for k in ("before","after","unit")}
            info["literalChange"].update(target=self.obj(change["key"]),scope="declared_only")
        def lines(text,key):
            return dict(first=span["first"]+offset,lines=[model_refresh.excerpt(text,span,key,i)
                        for i in range(offset,min(span[key],offset+2))])
        return result(info,"model_delta",name=name,info=info,literal=change,local=lines(local,"local"),incoming=lines(files[name],"incoming"))

    @tool
    def prepare_model_refresh(self,continue_after_approval:bool=False):
        """仅给已导入的原生模型换版。用相同目录顶层的同一批原件复查，不接收模型文本、文件名或新权限。
        保留未受影响的本地改动。新增、缺失、双改冲突、撤销权限、丢失证据或破坏既有规则会阻止写入。
        用户同意后才更新副本。成功后需要继续核验时设 continue_after_approval。"""
        require("model_refresh" not in self.completed,"agent.step_completed","already refreshed")
        _,seed,actions=model_refresh.plan(self.lib,self.key,self.state)
        self.pin_units(seed["units"])
        return self.proposal(dict(kind="model_refresh",package=model_seed.stamp(seed)),
                             follow=continue_after_approval,units=len(actions),
                             updated=sum(a not in ("local","same") for a in actions.values()),
                             replaced=sum(a=="replace" for a in actions.values()),
                             retained=sum(a in ("snapshot_local","local") for a in actions.values()),
                             converged=sum(a=="converged" for a in actions.values()),
                             originalsReadOnly=True,requiresCompilation=True)

    @tool
    def prepare_model(self,continue_after_approval:bool=False):
        """将当前授权目录顶层全部原生 SysML 单元编译为独立草稿副本，先预览。不能覆盖或重建已有工程。
        宿主决定可编辑副本，所有原件只读。后续建模、仿真或调查可等用户确认后继续。"""
        require("model_seed" not in self.completed,"agent.step_completed","native model already imported")
        _,seed=model_seed.plan(self.lib,self.key,self.state)
        self.pin_units(seed["units"])
        return self.proposal(dict(kind="model_seed",package=model_seed.stamp(seed)),
                             follow=continue_after_approval,units=len(seed["units"]),editable=len(seed["editable"]),
                             originalsReadOnly=True)


def show(d,p,data):
    from ..dialog.scenes import cards,node
    rows=[]
    for item in data["rows"]:
        name,_=p.refs.get(item["unit"],"model_source")
        label={"new":"未导入","changed":"源文件已变","missing":"源文件缺失","current":"原件一致"}[item["status"]]
        tag=("副本已编辑" if item["edited"] else "可编辑副本" if item["editableCopy"] else "锁定副本")
        tag={"local":"保留本地修改","snapshot_local":"保留本地修改","converged":"内容已一致",
             "protected":"副本不可替换","conflict":"原件和副本分别改过","snapshot":"仅快照变化",
             "added":"本次新增","replace":"可核对新版"}.get(item["policy"],tag)
        rows.append(node(item["unit"],name,label+" · "+(item["current"] or item["original"]),tag=tag,
                         tone="warning" if item["status"] in ("changed","missing") else ""))
    d.view=cards("原生模型单元",rows,limit=d.limit,note=f'仅所选目录顶层 · 共 {data["total"]} 个单元 · 原件只读')


def locate_unit(p,uid,offset,original):
    from .. import native,notation
    from ..kernel import digest
    declaration=p.items[uid]
    files=p.state["native"]
    file=declaration.get("file")
    require(file in files and not declaration.get("projectionOnly") and not declaration.get("anonymous"),
            "author.declaration","named source declaration required")
    native.check_state(p.state)
    text=files[file]
    token=notation._start(files,declaration)
    name=declaration["name"]
    quoted=notation.quote(name) if text[token:token+1]=="'" else name
    require(text.startswith(quoted,token),"author.location","compiler token mismatch")
    start=text.rfind("\n",0,token)+1
    line=text.count("\n",0,token)+1
    end=text.find("\n",token+len(quoted))
    raw=text[start:end if end>=0 else None].rstrip("\r")
    position=token-start
    begin=max(0,position-36) if offset is None else offset
    require(0<=begin<len(raw),"agent.offset","outside declaration line")
    sha=digest(text.encode())
    origin=p.state.get("modelSeed",{}).get("units",{}).get(file)
    source=None
    if original:
        require(origin,"seed.missing","not an imported unit")
        _,units=model_seed.read(p.lib,p.key)
        p.pin_units(units)
        require(units.get(file)==origin,"source.stale","model source changed")
        require(origin["textHash"]==sha,"seed.diverged","edited copy")
        source=origin["sha256"]
    count=p.direct_citations({uid}).get(uid,0)
    from .. import procedure
    generated=file==procedure.FILE and not origin and bool(p.state.get("procedure"))
    data=dict(revision=p.rev,metaclass=declaration["metaclass"],line=line,column=position+1,
              generatedProcedure=generated,directCitations=count,
              byteColumn=len(raw[:position].encode())+1,offset=begin,total=len(raw),unitHash=sha[:12],
              next=begin+185 if begin+185<len(raw) else None,sourceHash=source[:12] if source else None,
              scope="checked_source_unit" if source else "draft_unit",sourceReopened=bool(source),
              imported=bool(origin),localChanges=bool(origin and origin["textHash"]!=sha),
              semanticDecision=False,physicalApplicability="unknown")
    return result(dict(data,target=p.obj(uid),evidenceTarget=p.obj(uid) if count else None),"declaration_line",
                  data=data,file=file,quote=raw[begin:begin+185],sha=sha,source=source)


def show_declaration(d,a):
    from ..dialog.scenes import scene
    from ..kernel import digest
    meta=a["data"]
    require(meta["revision"]==d.rev and digest(d.state["native"][a["file"]].encode())==a["sha"],
            "edit.conflict","declaration changed")
    origin="原生模型原件" if a["source"] else "当前草稿"
    if meta["generatedProcedure"]:
        origin="由流程生成的草稿 · 不作原文引用"
    d.view=scene(f'{a["file"]} · 第 {meta["line"]} 行',kind="quote",
                 note=f'{origin} · 名称从第 {meta["column"]} 列开始 · 声明不等于实测')
    d.view.update(quote=a["quote"],modelLocation=dict(meta,unitHash=a["sha"],sourceHash=a["source"]))
    d.task="C3"
