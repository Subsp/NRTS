"""Find documented reference values. An index match never establishes use on a physical assembly."""
from collections import Counter
import re
from typing import Literal

from .. import datasheet,manual_draft,manual_query,manuals
from ..kernel import require
from .contract import Key,Offset,Word,result,safe_word,tool
from .surveys import position

Role=Literal["maker","model","revision","category","columns","data","identity","placement"]
Bound=Literal["minimum","typical","maximum"]
Category=Literal["operating","absolute"]
UNITS={unit for label,units in manuals.DIMENSIONS.values() for unit in units}


def catalog(p):
    if not hasattr(p,"_declarations"):
        pins=manual_draft.inputs(p.state)
        require(pins,"manual.empty","no searchable handbooks")
        # All documents in the workspace take part in the comparison, even when
        # the engineer asks to see just one. A result filter is not a read scope.
        p._declarations=manuals.catalog(p.w,p.state,pins,lib=p.lib,key=p.key,check=p.check)
        for doc,sha in pins.items():
            p.touch(doc,sha)
    return p._declarations


def target(p,subject):
    if not subject:
        return None
    known=p.refs.table.get(subject,())
    if known[:1]==("component",):
        layout,instance=p.refs.get(subject,"component")
        board=p.board_data(layout,"pins",True)
        require(board.modeled and not board.awaiting and instance in board.bound and instance in board.model_ids,
                "manual.selection","match the layout and bill first")
        uid=board.model_ids[instance]
    else:
        uid=p.resolve(subject,{"part","port"})
    identity=manual_query.identity(p.w,p.state,p.lib,p.key,uid)
    p.pin_claims({identity["part"]})
    return identity


def summarize(p,subject,book,r,bound):
    values=r.get("values",{}) if r["status"]=="parsed" else {}
    doc=r["doc"]
    ref=p.refs.bind("declaration",subject,book["fingerprint"],doc,r["index"],bound)
    quantity=datasheet.concept("property",r.get("property"))
    data=dict(declaration=ref,source=p.source_ref(doc,r["sha256"]),snapshot=r["sha256"][:12],
              position=position(r["locator"]),evidenceRoles=list(r["proof"]),status=r["result"],
              comparison=r.get("comparison"),otherRows=r.get("coinciding",1)-1,
              category=r["category"] if r["category"] in manuals.CATEGORIES else None,
              property=quantity if quantity in manuals.DIMENSIONS else None,values=values,
              unit=r["unit"] if r.get("unit") in UNITS else None)
    for key in ("maker","model","revision","condition"):
        if value:=r.get(key):
            term=datasheet.concept(key,value)
            data[key]=term if key=="condition" and term in manuals.CONDITIONS else safe_word(value,p.shared)
            data[key+"Tag"]=p.refs.bind("declared_"+key,value)
            if key=="revision" and "revision" in r["proof"] and re.fullmatch(r"[RV][0-9]{1,3}(?:\.[0-9]{1,2}){0,2}",value):
                data[key]=value
    return data


def display(d,kind,a):
    from ..dialog import handbook
    ctx=dict(rev=d.rev,narrow=d.viewport_small,book=a["book"],request=a["request"],
             filters=a["request"]["filters"],offset=a["offset"],mode="records")
    handbook._verify(d,ctx)
    if kind=="declarations":
        return handbook._show(d,ctx,a["offset"])
    return handbook._quote(d,ctx,a["row"],a["role"])


def base_request(book,filters,direct):
    return dict(pins=book["pins"],fingerprint=book["fingerprint"],identity=direct,filters=filters)


class Declarations:
    @tool
    def declarations(self,subject:Key|None=None,source:Key|None=None,model:Word|None=None,maker:Word|None=None,
                     revision:Word|None=None,property:Word|None=None,condition:Word|None=None,
                     category:Category|None=None,bound:Bound|None=None,offset:Offset=0):
        """复读已授权手册，与同范围其他文档比对。按受管物理量和工况的中英文对照筛选，如 property=Voltage、condition=steady。型号、修订和非词表字段须原文全等。
        subject 用已核对清单的部件或端口 ref，或已匹配物料的版图 component。独立文档查询省略 subject。
        operating 为推荐工作条件，absolute 为绝对额定。revision 指文档修订。不同值或工况不可混用。
        标签只指相同字段值，不代表实物。即使限定 source 也核对全组冲突。用 declaration_evidence 展开原行。"""
        identity=target(self,subject)
        fields={k:v for k,v in dict(maker=maker,model=model,revision=revision,property=property,
                                    category=category,condition=condition,bound=bound).items() if v}
        linked=None
        if identity:
            for k in ("maker","model"):
                require(fields.get(k,identity[k])==identity[k],"manual.selection","different declared identity")
                fields[k]=identity[k]
            linked=dict(subject=subject,source=self.source_ref(identity["doc"],identity["sha256"]),
                        line=position(identity["locator"]),placementLine=identity.get("layout",{}).get("line"),
                        componentRevisionDeclared=bool(identity.get("componentRevision")))
        book=catalog(self)
        if source:
            doc=self.source_scope(source)["source"]
            require(doc in book["pins"],"sheet.snapshot","expected a handbook")
            book=dict(book,rows=[r for r in book["rows"] if r["doc"]==doc])
        matches=manuals.filtered(book,fields)
        size=2 if self.narrow or self.simple else 3
        require(not offset or offset<len(matches),"agent.offset","declaration group")
        reports=book["reports"].values()
        rows=[summarize(self,subject,book,r,bound) for r in matches[offset:offset+size]]
        data=dict(rows=rows,offset=offset,next=offset+size if offset+size<len(matches) else None,
                  total=len(matches),counts=dict(Counter(r["result"] for r in matches)),
                  partialDocuments=sum(bool(v["partial"]) for v in reports),checkedDocuments=book["documents"],
                  documentsWithRecognizedRows=sum(bool(v["counts"]) for v in reports),
                  sourceFilterOnly=bool(source),matchedBy=linked,physicalApplicability="unknown",
                  declarationsOnly=True,snapshotRows=book["records"])
        return result(data,"declarations",request=base_request(book,fields,identity),book=book,offset=offset)

    @tool
    def declaration_evidence(self,declaration:Key,role:Role="data"):
        """按声明句柄复核指定原件。data 为参数行，columns 为表头，revision 为文档修订，category 为栏目。
        有 subject 时可查 identity 清单行，有版图匹配时可查 placement 位号行。原文只在本机显示。"""
        subject,fingerprint,doc,index,bound=self.refs.get(declaration,"declaration")
        book=catalog(self)
        require(book["fingerprint"]==fingerprint,"manual.stale","declaration changed")
        identity=target(self,subject)
        fields={"bound":bound} if bound else {}
        rows=[r for r in manuals.filtered(book,fields) if r["doc"]==doc and r["index"]==index]
        require(len(rows)==1,"manual.stale","row not unique")
        row=rows[0]
        if identity:
            require(all(identity[k]==row.get(k) for k in ("maker","model")),"manual.selection","subject")
        if role in ("identity","placement"):
            require(identity and (role!="placement" or identity.get("layout")),"manual.selection","no subject")
            link=identity if role=="identity" else identity["layout"]
            doc=link["doc"]
            pos=position(link["locator"])
            if role=="placement":
                pos=dict(line=link["line"])
        else:
            require(role in row["proof"],"manual.proof","missing reference")
            source_row,=self.w.source_rows(self.state["sources"][doc],row["proof"][role])
            pos=position(source_row["locator"])
        sha=book["pins"].get(doc) or self.documents[doc]["sha256"]
        self.touch(doc,sha)
        data=dict(declaration=declaration,role=role,source=self.source_ref(doc,sha),
                  snapshot=sha[:12],position=pos,reopened=True,physicalApplicability="unknown")
        return result(data,"declaration_quote",request=base_request(book,fields,identity),
                      book=book,offset=0,row=row,role=role)

    @tool
    def prepare_declarations(self,source:Key,continue_after_approval:bool=False):
        """对一份手册整组可核验的声明做只读预检，合格才申请草稿预览。每个值要有六个依据。
        不推断装配适用性，不自动绑定器件，不把推荐值或绝对最大值变为约束。遇同版冲突须查证，不能选一条绕过。"""
        doc=self.source_scope(source)["source"]
        book=catalog(self)
        require(doc in book["pins"],"sheet.snapshot","expected a handbook")
        job=dict(kind="handbook",doc=doc)
        review=manual_draft.run(self.lib,self.key,self.w,dict(job,base=self.rev),True)
        require(review["pins"]==book["pins"] and not review["saved"],"manual.stale","preflight")
        data={k:review[k] for k in ("eligible","unchanged","attributes","citations","replacements",
                                   "changes","documents","physicalApplicability")}
        data.update(source=source,rows=len(review["rows"]),declarationsOnly=True)
        if not review["eligible"]:
            return result(dict(data,saved=False))
        return self.proposal(job,follow=continue_after_approval,**data)
