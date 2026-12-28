"""Bounded, typed authoring for a granted draft. Draft references never contain tickets."""
import re
from typing import Annotated,Literal

from pydantic import BaseModel,Field

from .. import authoring,refresh
from ..kernel import Problem,digest,packed,require
from ..store import Workspace
from .contract import Key,Offset,STRICT,Word,result,safe_word,tool

Symbol=Annotated[str,Field(pattern=r"^[A-Za-z][a-zA-Z0-9_]{0,30}$")]
Binding=Annotated[str,Field(pattern=r"^(?:[a-f0-9]{24}|@[A-Za-z][a-zA-Z0-9_]{0,30})$")]
KEYS=("parent","definition","target","payload","left","right")
TYPES={"part_def":"PartDefinition","item_def":"ItemDefinition","port_def":"PortDefinition",
       "interface_def":"InterfaceDefinition","package":"Package"}


class Edit(BaseModel):
    model_config=STRICT
    op: Literal["part","port","port_def","part_def","item_def","interface_def","quantity","set",
                "connect","bound","constraint","move","rename","delete"]
    bind: Symbol|None=None
    name: Word|None=None
    parent: Binding|None=None
    definition: Binding|None=None
    target: Binding|None=None
    payload: Binding|None=None
    left: Binding|None=None
    right: Binding|None=None
    conjugated: bool|None=None
    value: Word|None=None
    unit: Annotated[str,Field(max_length=32)]|None=None
    opSymbol: Literal["<=",">=","==","<",">"]|None=None


class Revision(BaseModel):
    model_config=STRICT
    number: Annotated[int,Field(ge=1,le=authoring.MAX_EDITS)]
    replacement: Edit|None


def change_scope(project,uid):
    obj=project.items[uid]
    file=obj["file"]
    if not project.draft or file not in project.granted or file in project.state.get("locked",[]):
        return "read_only"
    if obj.get("projectionOnly") or obj.get("anonymous") or uid in project.book.definition_members:
        return "protected"
    if file in project.additions and uid not in project.additions[file]:
        return "additive_only"
    return "requires_kernel_check"


def raw_literal(project,uid):
    item=project.items[uid]
    if item["metaclass"]=="AttributeUsage":
        try:
            source=authoring.locate(project.state["native"],item,"attribute")
            start,end,unit=source.literal()
        except Problem:
            return None
        value=source.text[start:end]
        if unit in {*authoring.UNITS,""} and re.fullmatch(authoring.NUMBER,value):
            return dict(value=value,unit=unit)


def command(project,edit):
    fields=edit.model_dump(exclude_none=True)
    if "bind" in fields:
        fields["as"]=fields.pop("bind")
    authoring._schema(fields)
    for key in KEYS:
        if key in fields and not fields[key].startswith("@"):
            fields[key]=project.resolve(fields[key])
    return fields


def key_of(plan):
    return digest(packed(plan).encode())


def effect_summary(project,review):
    defects=review["checks"]
    rules=[]
    for item in review["ruleInputs"][:3]:
        row=next((r for r in defects["rules"] if
             list((r["file"],r["line"],r["column"],r["kind"],r["name"]))==item["rule"]),None)
        if not row:
            continue
        operands=[]
        for param in item["inputs"][:6]:
            name=param["path"].split("::")[-1]
            value=param.get("value") or ""
            if not re.fullmatch(r"-?\d{1,24}(?:\.\d{1,24})?(?: \[[a-zA-Z]{1,10}\])?",value):
                value=None
            operands.append(dict(name=safe_word(name,project.shared),evaluated=value))
        rules.append(dict(status=row["status"],inputs=operands))
    return dict(changes=len(review["effects"]),blocked=review["blocked"],eligible=review["eligible"],
                created=sum(int(e.get("added",0)) for e in review["effects"]),
                removed=sum(int(e.get("removed",0)) for e in review["effects"]),
                constraintCounts={k:defects.get(k,0) for k in ("violated","satisfied","undecided","not_applicable")},
                constraints=len(defects["rules"]),ruleSamples=rules,affected=review["impact"]["dependent"],
                changedConnections=len(review["connectionChanges"]),
                reproducedFormalFields=review["evidence"].get("reproducedFormalFields",0),
                parameterChanges=[{k:r[k] for k in ("index","before","after","unit")}
                                  for r in review["parameterChanges"]])


class Editor:
    def setup_editor(self,d):
        self.granted=set(self.lib.author_files(self.key,self.state))
        self.additions={r["file"]:set(r.get("manual",())) for r in self.groups.values()}
        from .. import formal_edits
        self.recovered_file=formal_edits.FILE if formal_edits.active(self.state) else None
        if self.recovered_file:
            self.additions[self.recovered_file]=formal_edits.manual(self.state)
        self.editing=None
        if (d.pending and d.pending["service"]=="library" and d.pending["job"]["kind"]=="edit"
                and d.pending["base"]==self.rev and d.pending["key"]==self.key):
            self.editing=[dict(c) for c in d.pending["job"]["commands"]]

    @tool
    def definitions(self,kind:Literal["package","part_def","item_def","port_def","interface_def","all"]="all",
                    name:Word|None=None,owner:Key|None=None,offset:Offset=0):
        """列举已有包和可复用定义，与实际部件或端口分开。可按完整名称、所属包和类型精确筛选。
        新建定义的 parent 用 package 的 ref。read_only 不能写入，additive_only 仅允许补充。"""
        from .project import page
        parent=self.resolve(owner) if owner else None
        accepted=set(TYPES.values()) if kind=="all" else {TYPES[kind]}
        choices=[k for k,v in self.items.items() if v["metaclass"] in accepted
                 and self.book.includes(k) and k not in self.book.layout_ids
                 and not v.get("anonymous") and not v.get("projectionOnly")
                 and (not parent or v.get("owner")==parent)
                 and (not name or name in (v["name"],v["path"]))]
        info=page(sorted(choices,key=lambda k:(self.items[k]["path"],k)),offset,8)
        info["rows"]=[self.object_row(k) for k in info["rows"]]
        return result(info)

    def check_edit(self,job,follow=False):
        require(self.draft and self.granted,"author.disabled","no grant")
        w=Workspace(self.w.path,actor=authoring.ACTOR,read_only=True)
        req=dict(job,base=self.rev)
        review=authoring.run(w,sorted(self.granted),req,True)
        require(not review["saved"],"agent.preview","not a read")
        for group in self.groups.values():
            if group["file"] in review["files"]:
                require(not self.book.scope_file or group["file"]==self.book.scope_file,
                        "author.scope","another assembly")
                for doc,sha in group["inputs"].items():
                    self.touch(doc,sha)
                    refresh.read(self.lib,self.key,self.state,doc)
        facts=effect_summary(self,review)
        if self.recovered_file in review["files"]:
            from .. import formal_edits
            formal_edits.verify_files(self.lib,self.key,self.w,self.state)
            for doc,sha in formal_edits.inputs(self.state).items():
                self.touch(doc,sha)
            facts.update(additionsToRecoveredModel=True,rewritesSource=False,citationsInherited=False,
                         reproducedFormalFields=review["evidence"]["reproducedFormalFields"])
        if not review["eligible"]:
            return result(dict(facts,saved=False),"blocked_edit",review=review,job=req)
        return self.proposal(job,follow=follow,**facts)

    @tool
    def prepare_edits(self,edits:Annotated[list[Edit],Field(min_length=1,max_length=authoring.MAX_EDITS)],
                      continue_after_approval:bool=False):
        """用 objects 与 definitions 句柄按顺序预编译一次原生编辑。可选 bind="abc"，后续指向 "@abc"。
        part(parent,name,可选definition)、port(parent,name,definition,可选conjugated)、connect(left,right,name,可选definition)。
        包下 part_def、item_def、port_def(可选payload)、interface_def(端口类型definition) 都需 parent、name。
        quantity(parent,name,value,unit)、set(target,value,unit)、constraint(parent,name,left,opSymbol,right)、
        bound(parent,name,left,opSymbol,value,unit)、rename(target,name)、move(target,parent)、delete(target)。
        每批最多 64 项，value 为数字字符串。additive_only 部件只可追加。保留原始声明和原件。只预览明确获准的改动。
        外部同名电气网络建成同级部件，设独立接点并分别连接目标引脚。不得推断芯片内部短接。"""
        return self.check_edit(dict(kind="edit",commands=[command(self,e) for e in edits]),continue_after_approval)

    @tool
    def prepare_undo(self,continue_after_approval:bool=False):
        """预览撤销最新可逆的受管编辑。若无合格编辑会拒绝，不跳过其他人的修订。"""
        return self.check_edit(dict(kind="undo_edit"),continue_after_approval)

    @tool
    def inspect_proposal(self,offset:Offset=0):
        """核对本会话当前未确认的编辑批次。返回原次序、参数和不透明对象句柄，不能执行写入。
        number 从 1 开始，按此编号用 prepare_revision 替换、删减或追加。"""
        require(self.editing,"agent.no_proposal","no pending edits")
        draft=self.refs.bind("edit_proposal",key_of(self.editing))
        rows=[]
        for i,c in enumerate(self.editing):
            item=dict(number=i+1,op=c["op"])
            for k,v in c.items():
                if k in KEYS:
                    item[k]=v if v.startswith("@") else self.obj(v)
                elif k=="name":
                    item[k]=safe_word(v,self.shared)
                elif k in ("value","unit","opSymbol","conjugated"):
                    item[k]=v
                elif k=="as":
                    item["bind"]=v
            rows.append(item)
        require(offset<len(rows),"agent.revision","offset outside proposal")
        data=dict(proposal=draft,count=len(rows),rows=rows[offset:offset+16],saved=False)
        if offset+16<len(rows):
            data.update(next=offset+16)
        return result(data)

    @tool
    def prepare_revision(self,proposal:Key,
                         revisions:Annotated[list[Revision],Field(max_length=authoring.MAX_EDITS)]|None=None,
                         append:Annotated[list[Edit],Field(max_length=authoring.MAX_EDITS)]|None=None,
                         continue_after_approval:bool=False):
        """按 inspect_proposal 指定的待定批次重做整份预览。revisions 每项用原 number 和完整 replacement，
        replacement 为 null 表示删去该项。append 追加新操作。保留的依赖必须仍然成立。旧提议失效，须重新确认。"""
        require(self.editing,"agent.no_proposal","no pending edits")
        expected,=self.refs.get(proposal,"edit_proposal")
        require(expected==key_of(self.editing),"agent.reference","proposal expired")
        changes={}
        for item in revisions or ():
            require(item.number<=len(self.editing) and item.number not in changes,"agent.revision","unknown or duplicate")
            changes[item.number]=command(self,item.replacement) if item.replacement else None
        commands=[changes.get(i,c) for i,c in enumerate(self.editing,1)]
        commands=[c for c in commands if c]+[command(self,e) for e in append or ()]
        require(commands!=self.editing and 1<=len(commands)<=authoring.MAX_EDITS,"agent.revision","empty or unchanged")
        return self.check_edit(dict(kind="edit",commands=commands),continue_after_approval)
