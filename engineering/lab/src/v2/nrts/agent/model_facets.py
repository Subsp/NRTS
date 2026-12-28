"""Cross-domain statements and direct topology for the same, explicitly selected occurrence."""
from collections import Counter
from dataclasses import replace
from typing import Annotated,Literal,get_args

from pydantic import Field
from .. import routes
from ..atlas import explore
from ..kernel import require
from .contract import Key,Word,result,tool

Facet=Literal["structure","electrical","mechanical","optical","data","fluid","thermal","software",
              "communication","physical","interface","behavior","function","energy","flow","requirement"]


def subjects(z):
    return {uid for item in (*z["links"],*z.get("statements",())) for uid in item["witnesses"]}


def describe(p,z):
    # Do not make an empty connection layer stand for an empty requirement list.
    return dict(visibleStatements=len(z.get("statements",())),statementsInScope=z.get("totalStatements",0),
                missingProjection=z["missingModel"],
                statements=[dict(ref=p.obj(s["id"]),role=s["role"],left=p.obj(s["left"]),right=p.obj(s["right"]),
                                 metaclass=p.items[s["id"]]["metaclass"])
                            for s in z.get("statements",())],
                relations=[dict(ref=p.obj(v["id"]),role=v["role"],metaclass=p.items[v["id"]]["metaclass"],
                                endpoints=[p.obj(k) for k in v["endpoints"]],
                                witnesses=[p.obj(k) for k in v["witnesses"]],
                                direction=[p.obj(k) for k in v["direction"]] if v["direction"] else None,
                                directionSources=[p.obj(k) for k in v["directionSources"]],
                                directionMetaclasses=[p.items[k]["metaclass"] for k in v["directionSources"]])
                           for v in z["links"]])


class FacetTools:
    def exact_part(self,name):
        require(self.has_atlas,"agent.no_view","use the panel workbench")
        found,_=self.match_objects([name],kind="part")
        require(len(found)<=1,"agent.ambiguous_target","inspect all candidates with objects")
        require(found,"agent.no_selection","check the part name with objects")
        return self.obj(found[0][0])

    def explicit_selection(self):
        return (self.frame.get("viewport",{}).get("selection")
                or self.frame.get("facetComparison",{}).get("selection"))

    @tool
    def model_facets(self,target:Key|None=None,
                     facets:Annotated[list[Facet],Field(min_length=1,max_length=16)]|None=None,
                     name:Word|None=None):
        """在同一部件实例上分维度统计其直接关系和显式声明，严格排除仅属于子部件的关系。
        多个维度一次传 facets 并展示对照，省略 facets 则覆盖全部维度。维度可重叠，不能加总，缺记录不代表实物不存在。
        statements 是分组声明数，按 statementKinds 区分需求和断言，不能把约束计为需求。
        用 name 精确部件名、编码或完整路径，或 target 部件句柄。都省略则用图上已选部件。单维度用 show_model。"""
        if name is not None:
            require(target is None,"agent.arguments","choose target or name")
            target=self.exact_part(name)
        if target is None:
            target=self.explicit_selection()
        require(target,"agent.no_selection","specify a part")
        uid=self.resolve(target,{"part"})
        g=self.graph(self.simple)
        require(uid in g.nodes,"view.entity","model part")
        selected=facets or get_args(Facet)
        require(len(selected)==len(set(selected)),"agent.arguments","repeated facet")
        base=explore.point_key(g,uid,near=True)
        evidence={uid}
        data=[]
        for facet in selected:
            self.check()
            f=replace(base,facet=facet,explicit=True)
            links=[] if facet in explore.FACTS else explore.projected(g,base.scope,f)
            statements=explore._facts(g,f,[uid],uid) if facet in explore.FACTS else []
            evidence.update(k for item in (*links,*statements) for k in item["witnesses"])
            roles=Counter(row["role"] for row in links)
            kinds=Counter(self.items[s["id"]]["metaclass"] for s in statements)
            data.append(dict(facet=facet,links=len(links),roles=dict(roles),statementKinds=dict(kinds),
                             statements=len(statements),arrows=sum(bool(v["direction"]) for v in links),
                             available=bool(links or statements)))
        self.pin_claims(evidence)
        docs=routes.check_documents(self.w,self.lib,self.key,self.rev,evidence)
        summary=dict(target=target,revision=self.rev,rows=data,scope="direct_only",
                     childCount=len(g.children_of(uid)),linkedSourcesReopened=docs,
                     missingProjection=g.outside+sum(g.book.includes(k) and k not in g.book.layout_ids for k in g.omitted),
                     physicalApplicability="unknown",overlappingFacets=True)
        return result(summary,"facets",data=summary)


def display(d,p,data):
    from ..dialog.scenes import TITLES,cards,node
    from ..atlas.explore import DECLARATION_TYPES
    key=p.resolve(data["target"],{"part"})
    label=p.book.path(key)
    note="仅此部件的直接记录 · 各维度可能重叠 · 实物适用性未知"
    if data["missingProjection"]:
        note+=f' · 另有 {data["missingProjection"]} 项未投影'
    d.focus=key
    d.task="B3"
    d.view=cards(label,[node(key,p.book.name(key),focus=True)],note=note)
    d.view["facetComparison"]=dict(id=key,subject=label,children=data["childCount"],
        omitted=data["missingProjection"],rows=[dict(r,title=TITLES[r["facet"]],
            kinds=[dict(label=DECLARATION_TYPES.get(k,"其他"),count=n) for k,n in r["statementKinds"].items()])
            for r in data["rows"]])
