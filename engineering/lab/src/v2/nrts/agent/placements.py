"""Host-checked sheet <-> layout matches. A design occurrence never assigns a system terminal."""
from collections import Counter
from typing import Annotated, Literal

from pydantic import Field

from .. import correspondence, placement
from ..dialog import placements
from ..dialog.scenes import cards, node
from ..kernel import require
from .contract import Key, Offset, result, safe_word, tool
from .proofs import fingerprint


Pair=Annotated[list[Key],Field(min_length=1,max_length=2)]
Side=Literal["sheet","layout","library"]
Record=Literal["key","placement","device","designation","libraryPart","parent","schematicParent","board","model"]
UNKNOWN=dict(portMapping="unknown",terminalMapping="unknown",physicalApplicability="unknown",
             connection="unknown",direction="unknown",merged=False)


def describe(row,part):
    fields=sorted(part["proofs"])
    if part["board"]:
        fields.extend(["parent","board"])
        if part["kind"]==placement.SHEET:
            fields.append("schematicParent")
    return dict(recordLine=part["proofs"]["placement"]["line"],keyLine=part["proofs"].get("key",{}).get("line"),
                fields=fields,anchor=part is row["selected"])


class PlacementTools:
    def capture_placements(self,d):
        ctx=d.placement
        if not ctx or not d.view.get("placementReview") or self.requires_scope:
            return
        if (ctx.get("key"),ctx.get("base"))!=(self.key,self.rev):
            return
        req=ctx["request"]
        if not req.get("design") and not set(req["ids"])<=self.formal:
            return
        rows=[self.match_projection(row,req,i) for i,row in enumerate(ctx["rows"])]
        self.frame["previousPlacementView"]=[{k:r[k] for k in ("placement","port","ref","layout","component") if k in r}
                                            for r in rows]

    def inspect_matches(self,req):
        design=req.get("design")
        ids=req["ids"]
        require(ids and len(ids)<=64 and len(set(ids))==len(ids),"correspondence.targets","one to 64 distinct")
        if design:
            self.touch(design["doc"],design["sha"])
            if self.documents[design["doc"]]["ext"]!=".epro2":
                b=self.board_data(self.design_ref(**design),"pins",True)
                require(all(uid in b.parts for uid in ids),"placement.target","member")
                return [dict(title=b.parts[uid]["ref"],reason="legacy") for uid in ids]
            rows=self.reader.inspect_many(self.w,self.rev,design["doc"],design["sha"],
                                          [(design["member"],uid) for uid in ids])
            return [dict(r,title=r["selected"]["ref"] or "无位号器件") for r in rows]
        require(set(ids)<=self.formal,"correspondence.target","formal port required")
        self.pin_claims(set(ids))
        for doc,binding in self.documents.items():
            if any(l.get("origin")=="project" and l["id"] in ids for l in binding["links"]):
                self.touch(doc,binding["sha256"])
        # At most one batch per worker, never in Session, another reader or another turn.
        # Paging may reuse the checked rows only after re-opening all witnesses,
        # checking the block store as well as the files and pinning the same revision.
        cached=getattr(self,"_match_batch",None)
        if cached and cached[0]==tuple(ids):
            self.verify()
            _,state=self.w.read(self.rev)
            for doc,stamp in cached[1].items():
                self.check()
                current=state["sources"][doc]
                require(fingerprint(current)==stamp,"source.stale","changed placement index")
                self.w.verify_source_blocks(current)
            self.check()
            return cached[2]
        if not hasattr(self,"_placement_citations"):
            self._placement_citations=correspondence.CitationIndex()
        rows=placement.inspect_references(self.reader,self.w,self.rev,self.documents,self.book,ids,
            citations=self._placement_citations,check=self.check,touch=self.touch)
        if len(ids)>2 and all(r["reason"]!="source_limit" for r in rows):
            docs={doc:fingerprint(self.state["sources"][doc]) for doc in self.pins if doc in self.state["sources"]}
            self._match_batch=(tuple(ids),docs,rows)
        return rows

    def match_projection(self,row,request,index):
        design=request.get("design")
        origin=self.design_ref(**design) if design else None
        uid=request["ids"][index]
        port=row.get("port")
        out=dict(port=self.obj(port),owner=self.obj(self.items[port]["owner"]) if port else None,
                 ref=safe_word(self.items[port]["name"] if port else row["title"],self.shared,designator=True),
                 status=row["reason"] or row["alignment"],counts=row.get("counts"))
        if row.get("selected"):
            out.update(placement=self.refs.bind("placement",origin,uid,fingerprint(row)),
                       snapshot=row["sha"][:12])
            for part in (row["selected"],row.get("peer")):
                if part:
                    side="sheet" if part["kind"]==placement.SHEET else "layoutSide"
                    out[side]=describe(row,part)
        if not row["reason"] and row.get("alignment")=="corroborated":
            pcb=placements._layout(row)
            layout=self.design_ref(row["doc"],row["sha"],pcb["member"])
            out.update(layout=layout,component=self.refs.bind("component",layout,pcb["id"]),
                       libraryFields=["model"],matchedBy=placement.POLICY)
        return out

    @tool
    def placement_matches(self,ports:Pair|None=None,owner:Key|None=None,
                          layout:Key|None=None,components:Pair|None=None,offset:Offset=0):
        """沿正式端口实引，跨原理图与版图核对设计实例，可批查全部或 owner 下的端口。比较请传 ports 一到两个。
        或传 layout 和 components 从版图器件反查。只在同快照、同板、实例唯一且器件库一致时返回可下钻的 layout/component。
        distinct 表示同板不同实例。counts 已覆盖整个请求范围，统计时无需翻页。互证不等于系统端子映射、同网、导通或实装。原行用 placement_record。"""
        from .project import page
        if layout or components:
            require(layout and components and not ports and not owner,"agent.arguments","layout and components only")
            req=dict(ids=[self.occurrence(layout,x) for x in components],design=self.design(layout))
        else:
            parent=self.resolve(owner,{"part"}) if owner else None
            ids=([self.resolve(x,{"port"}) for x in ports] if ports else
                 sorted((uid for uid in self.formal if not parent or self.items[uid]["owner"]==parent),
                        key=lambda uid:(self.items[uid]["path"],uid)))
            require(all(not parent or self.items[uid]["owner"]==parent for uid in ids),"agent.owner","port")
            if not ids:
                return result(dict(total=0,rows=[],counts={},next=None,**UNKNOWN))
            req=dict(ids=ids)
        rows=self.inspect_matches(req)
        pair=len(rows)<=2
        require(not pair or offset==0,"agent.offset","comparison")
        out=page(rows,offset,min(self.view_limit,6))
        visible=out["rows"]
        out.update(counts=dict(Counter(r["reason"] or r["alignment"] for r in rows)),
                   comparison=placements._compare(rows) if pair else None,
                   rows=[self.match_projection(r,req,offset+i) for i,r in enumerate(visible)],**UNKNOWN)
        context=dict(base=self.rev,key=self.key,request=req,rows=rows)
        return result(out,"placements",ctx=context,offset=offset,count=len(visible))

    @tool
    def placement_record(self,placement:Key,side:Side,field:Record="key",offset:Offset|None=None):
        """重开 placement_matches 的原件。sheet 为图页，layout 为版图，key 为实例标识。
        library 仅可查 model。原始字段只在本机展示，首屏默认定位标识。"""
        origin,uid,stamp=self.refs.get(placement,"placement")
        req=dict(ids=[uid])
        if origin:
            req["design"]=self.design(origin)
        row,=self.inspect_matches(req)
        require(row.get("selected") and fingerprint(row)==stamp,"source.stale","placement changed")
        a=row["selected"]
        slot=("library" if side=="library" else
              "selected" if (side=="sheet")==(a["kind"]=="SCH_PAGE") else "peer")
        require(row.get(slot),"placement.target","no verified side")
        proof=self.reader.quote(self.w,self.rev,row["doc"],row["sha"],a["member"],a["id"],slot,field)
        length=len(proof["text"])
        if offset is None:
            token=row[slot].get("placementKey") if field=="key" else None
            pos=proof["text"].find(token) if token else -1
            offset=min(max(0,pos-70),max(0,length-185))
        require(offset<length,"agent.offset","placement record")
        ctx=dict(base=self.rev,key=self.key,request=req,rows=[row])
        out=dict(placement=placement,side=side,field=field,snapshot=row["sha"][:12],line=proof["line"],
                 originalReopened=True,offset=offset,next=offset+185 if offset+185<length else None,
                 previous=max(0,offset-185) if offset else None,**UNKNOWN)
        return result(out,"placement_record",ctx=ctx,proof=proof,offset=offset)


def present(d,kind,a):
    ctx=a["ctx"]
    require((d.key,d.rev)==(ctx["key"],ctx["base"]),"source.stale","previous placement")
    d.task="A3"
    if kind=="placement_record":
        proof=a["proof"]
        return placements.show_proof(d,ctx,0,(proof["side"],proof["field"]),proof,offset=a["offset"])
    rows=ctx["rows"]
    if len(rows)<=2:
        return placements._show(d,ctx)
    n=sum(not r["reason"] for r in rows)
    start=a["offset"]
    visible=rows[start:start+a["count"]]
    cards_data=[node(r["port"],r["title"],placements.REASONS.get(r["reason"],"图页和版图互证"),
                     tone="warning" if r["reason"] else "") for r in visible]
    d.view=cards("端口引用与设计实例",cards_data,limit=d.limit,
                 note=f"设计互证 {n}/{len(rows)} · 显示 {start+1}–{start+len(visible)} · 系统端子未指派")
    d.view.update(placementSummary=dict(total=len(rows),corroborated=n,offset=start,
                                       unresolved=len(rows)-n,terminalMapping="unknown"))
