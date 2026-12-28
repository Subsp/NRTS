"""Cross-check one compiled component, an exact placement, and its approved material row."""
from . import model_board,native_quote
from .kernel import require


def origin(w,state,lib,key,uid,link):
    # Catalog entries and a matching designator alone cannot authorize this lookup.
    doc=link["designSource"]
    sha=link["designHash"]
    item=state["items"][uid]
    designs=[m for m in model_board.catalog(state)
             if m["doc"]==doc and m["sha"]==sha and m["file"]==item["file"]]
    require(len(designs)==1 and item["owner"]==designs[0]["model"],
            "manual.selection","not a direct component of a known layout")
    entry=designs[0]
    from .layout_update import members,pending
    _,ids=members(state,doc,entry["member"])
    require(not pending(state,ids),"manual.selection","the material row needs reconfirmation")
    projection=model_board.project(w,state,doc,sha,entry["member"])
    rows=[v for v in projection["components"] if v["id"]==uid and v["record"]==link["component"]]
    require(len(rows)==1,"manual.selection","placement not in reconstructed layout")
    part=rows[0]
    material=link["fields"]
    require(material["model"]==part["scheduleModel"] and material["ref"]==part["label"]
            and material["design_sha256"]==sha and material["quantity"]=="1",
            "manual.selection","invalid material scope")
    binding=state["bindings"][doc]
    refs=[x for x in binding["links"] if x["id"]==uid and x.get("origin")=="layout" and
          x.get("role")=="Component" and x["record"]==link["component"]]
    require(len(refs)==1,"manual.selection","ambiguous placement")
    source=refs[0]
    pcb=[x["label"] for x in binding["links"] if x["id"]==entry["model"] and
         x.get("origin")=="layout" and x.get("role")=="NativeDesignMember" and x["record"]==entry["member"]]
    require(len(pcb)==1,"manual.selection","unknown owning member")
    require(binding["ext"]==".epro2","manual.selection","legacy placement not independently verified")
    rev=w.read()[0]
    place=(lib,key,w,rev,doc,sha,source["index"])
    ref=native_quote.original(*place,"designator")
    native_model=part["display"].get("model")
    if native_model:
        native_quote.original(*place,"model")
        require(native_model==material["model"],"manual.model_conflict","design and material differ")
    return dict(doc=doc,sha256=sha,member=entry["member"],component=part["record"],
                reference=part["label"],index=source["index"],locator=source["locator"],
                title=pcb[0] or "未命名版图",line=ref["line"],placementLine=part["line"],
                nativeModel=native_model,archive=ref["member"],physicalApplicability="unknown")
