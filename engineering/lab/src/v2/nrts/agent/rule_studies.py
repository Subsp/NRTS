"""Expose scoped, verifier-backed assertions without giving the model any writable source."""
from typing import Annotated

from pydantic import BaseModel,Field

from .. import model_seed,routes,rule_study
from ..kernel import require
from .contract import Key,Offset,STRICT,result,safe_word,tool


class Input(BaseModel):
    model_config=STRICT
    parameter: Key
    value: Annotated[str,Field(min_length=1,max_length=24)]
    unit: Annotated[str,Field(max_length=8)]


def in_scope(p,record):
    return all(p.book.includes(uid) and uid not in p.book.layout_ids and uid not in p.book.definition_members
               for uid in record["refs"])


def witnesses(p,visited):
    p.check()
    p.pin_claims(visited)
    count=routes.check_documents(p.w,p.lib,p.key,p.rev,visited)
    origins=p.state.get("modelSeed",{}).get("units",{})
    if origins:
        _,units=model_seed.read(p.lib,p.key)
        require(all(units.get(name)==before for name,before in origins.items()),
                "source.stale","an imported native source has changed")
        p.pin_units(units)
    return count


def values(p,uid,record,inputs,trial):
    original=trial["previousValues"] if trial else rule_study.calculated(p.state,inputs)
    changes=trial["changes"] if trial else {}
    sides=record["comparison"] or {}
    for key,r in inputs.items():
        owner=p.items[key].get("owner")
        if owner not in p.items or not p.book.includes(owner) or owner in p.book.layout_ids:
            owner=None
        side=[s for s in ("left","right") if key in sides.get(s,[])]
        data=dict(target=p.obj(key),name=safe_word(p.book.name(key),p.shared),owner=p.obj(owner),
                  ownerName=safe_word(p.book.name(owner),p.shared) if owner else None,
                  directOperandReferences=side,parameter=None)
        if r:
            data.update(value=r["value"],unit=r["unit"],line=r["line"],
                        parameter=p.refs.bind("rule_parameter",uid,key,r["value"],r["unit"]))
            if key in changes:
                data["assumed"]=changes[key]
        elif key in original:
            data["evaluated"]=original[key]
            if trial and key in trial["trialValues"]:
                data["evaluatedUnderAssumptions"]=trial["trialValues"][key]
        yield data


def row(p,baseline,uid,inputs,trial=None):
    rec=baseline["records"][uid]
    rule=baseline["verdicts"][rec["index"]]
    yes=trial is not None
    after=trial["result"] if yes else rule["status"]
    return dict(rule=p.obj(uid),name=safe_word(p.book.name(uid),p.shared),
                line=rule["line"],operator=(rec["comparison"] or {}).get("operator"),
                current=rule["status"],underAssumptions=after if yes else None,
                inputs=list(values(p,uid,rec,inputs,trial)))


def evaluate_for(p,rule,assumptions):
    uid=p.resolve(rule,{rule_study.ASSERT})
    changes=[]
    for item in assumptions:
        parent,key,before,unit=p.refs.get(item.parameter,"rule_parameter")
        require(parent==uid,"rule.input","assumption belongs to another rule")
        require(unit==item.unit,"rule.unit","do not change the unit")
        changes.append(dict(id=key,before=before,value=item.value,unit=item.unit))
    run=rule_study.evaluate(p.state,uid,changes)
    base=run["working"]
    rec=base["records"][uid]
    require(in_scope(p,rec),"rule.scope","outside selected system")
    visited=rec["refs"].copy()
    readable={r["index"]:k for k,r in base["records"].items() if in_scope(p,r)}
    related=[]
    for i in run["otherChanges"]:
        if i in readable:
            other=readable[i]
            visited.update(base["records"][other]["refs"])
            related.append(dict(rule=p.obj(other),name=safe_word(p.book.name(other),p.shared),
                                line=base["verdicts"][i]["line"],current=base["verdicts"][i]["status"],
                                underAssumptions=run["trial"]["verdicts"][i]["status"]))
    primary=row(p,base,uid,run["inputs"],run)
    data=dict(revision=p.rev,scope="conditional_only",saved=False,physicalApplicability="unknown",
              currentModel=base["hash"][:12],trialModel=run["trial"]["hash"][:12],
              nativeRecompiled=True,sourceDocuments=witnesses(p,visited),rows=[primary],
              additionalChanged=len(related),additional=related[:4],
              incompleteImpact=len(related)!=len(run["otherChanges"]) or len(related)>4)
    return result(data,"rule_study",data=data)


class RuleStudies:
    @tool
    def inspect_rules(self,subject:Key|None=None,rule:Key|None=None,offset:Offset=0):
        """原生重算具名断言，列出操作数、关联属性、所属部件句柄、当前值和可假设的 parameter。无需先调用 model_check。
        subject 可传部件或属性句柄，rule 可传具体断言句柄。二选一。rule、inputs[].target 可用 native_declaration 定位。
        directOperandReferences 是编译器绑定的左右表达式引用，未给出时不可猜顺序。parameter 为空的表达式不能代值。
        只覆盖显式断言。next 续页。未知、未列出和未声明不表示满足。"""
        require(not (subject and rule),"agent.arguments","one filter")
        target=self.resolve(subject,{"part","attribute"}) if subject else None
        requested=self.resolve(rule,{rule_study.ASSERT}) if rule else None
        base=rule_study.inspect(self.state)
        records=base["records"]
        selected=[]
        oversized=0
        for uid,rec in records.items():
            if not in_scope(self,rec) or target and target not in rec["refs"] or requested and requested!=uid:
                continue
            if sum(self.items[k]["metaclass"]==rule_study.ATTR for k in rec["refs"])>rule_study.MAX_INPUTS:
                oversized+=1
                continue
            selected.append(uid)
        require(not requested or selected,"rule.unbound","not uniquely available for trial")
        require(not offset or offset<len(selected),"agent.offset","rule page")
        # Bound both page size and the number of compiler location lookups.
        reviewed=[]
        visited=set()
        count=0
        for uid in selected[offset:offset+min(4,self.view_limit)]:
            self.check()
            rec=records[uid]
            count+=sum(self.items[k]["metaclass"]==rule_study.ATTR for k in rec["refs"])
            if count>12:
                break
            reviewed.append(row(self,base,uid,rule_study.inputs(self.state,rec)))
            visited.update(rec["refs"])
        end=offset+len(reviewed)
        data=dict(revision=self.rev,scope="working_model",saved=False,currentModel=base["hash"][:12],
                  nativeRecompiled=True,physicalApplicability="unknown",sourceDocuments=witnesses(self,visited),
                  total=len(selected),offset=offset,next=end if end<len(selected) else None,
                  omittedLarge=oversized,coverage="unique_named_assertions_only",rows=reviewed)
        return result(data,"rule_study",data=data)

    @tool
    def try_rule(self,rule:Key,assumptions:Annotated[list[Input],Field(min_length=1,max_length=4)]):
        """按同一原生断言做只读假设试算。先 inspect_rules，rule 取返回的 rule，parameter 严格取该行 inputs 的 parameter。
        value 用十进制数字字符串，unit 原样照抄（无单位传空字符串）。禁止改写表达式、规则、单位和无关参数。
        返回 current 原结果、underAssumptions 假设结果、另受影响的断言。未写入。试算不证明实装。"""
        return evaluate_for(self,rule,assumptions)


LABEL={"satisfied":"满足","violated":"违反","undecided":"待查","not_applicable":"不适用"}


def display(d,p,data):
    from ..dialog.scenes import cards,node
    trial=data["scope"]=="conditional_only"
    entries=[]
    for r in data["rows"]:
        uid=p.resolve(r["rule"])
        inputs=[]
        for item in r["inputs"]:
            key=p.resolve(item["target"])
            inputs.append(dict(id=key,name=p.book.path(key),value=item.get("value"),
                unit=item.get("unit"),assumed=item.get("assumed"),sides=item["directOperandReferences"],
                calculated=item.get("evaluated"),trialValue=item.get("evaluatedUnderAssumptions"),
                derived=item["parameter"] is None))
        status=r["underAssumptions"] if trial else r["current"]
        entries.append(dict(id=uid,name=p.book.name(uid),line=r["line"],operator=r["operator"],inputs=inputs,
                            original=LABEL[r["current"]],verdict=LABEL[status],tone=status))
    note="只核对可唯一定位的具名断言 · 实物适用性未知"
    if trial:
        note="临时假设 · 未改工程 · 实物适用性未知"
        if data["additionalChanged"]:
            note+=f' · 另有 {data["additionalChanged"]} 条断言变化'
        if data["incompleteImpact"]:
            note+=" · 影响未列全"
    elif data["next"] or data["offset"]:
        note=f'第 {data["offset"]+1}–{data["offset"]+len(entries)} 项，共 {data["total"]} 项 · '+note
    nodes=[node(r["id"],r["name"],r["verdict"],tone=r["tone"]) for r in entries]
    d.view=cards("原生约束试算" if trial else "模型中的具名断言",nodes,note=note)
    d.view["ruleReview"]=dict(trial=trial,entries=entries,other=[
        dict(name=p.book.name(p.resolve(r["rule"])),line=r["line"],original=LABEL[r["current"]],
             verdict=LABEL[r["underAssumptions"]]) for r in data.get("additional",())])
