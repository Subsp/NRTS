"""Apply one host-created presentation only after the worker and receipt check finish."""
from .. import terminal_trace
from ..dialog import analysis, formal, mutations, network_sets
from ..dialog.board import Board
from ..dialog.scenes import cards, node, edge, scene
from ..kernel import Problem, require


def board(d,design,include=False):
    b=Board(d,design)
    b.projection(False)
    b.include=include
    d.pcb=b
    return b


def reset_view(d):
    if not d.pcb and not d.pending and d.view.get("kind")=="graph":
        d.remember()
    d.pcb=d.desk=d.placement=d.design_port=d.board_pair=d.layout_search=None
    d.paging=d.review=d.choice=d.handbook=None
    d.menu=[]
    d.candidates=[]
    formal.clear_proof(d)


def show_terminal(d,data):
    """Prefer the one verified chain, never turn partial evidence into a connection."""
    rows=data["rows"]
    count=data["total"]
    if len(rows)!=1 or rows[0]["status"]!="verified":
        from ..dialog.terminal_paths import _detail
        tiles=[]
        for idx,r in enumerate(rows):
            v=_detail(r)
            text=v["reason"] or ("焊盘 "+str(v["padKey"])+" · "+str(v["name"]))
            tiles.append(node(str(idx),f'{data["ref"]} · {v["number"]} 脚',text,"port",
                              tone="warning" if v["status"]!="verified" else ""))
        d.view=cards("引脚与焊盘对照",tiles,limit=d.limit,note=f"当前范围 {count} 条 · 没有合并重复端号")
        return
    r=rows[0]
    proof=r["proofs"]
    # PIN lives in the symbol library, not the drawing page. FOOTPRINT/PAD is a
    # reusable land pattern, distinct from this instance's actual PAD_NET record.
    pin=node("pin",data["ref"]+" · "+r["number"]+" 脚","符号库 · 第 "+str(proof["pin"]["line"])+" 行","port")
    foot=node("footprint","封装焊盘 "+r["padKey"],"封装库 · 第 "+str(proof["footprint"]["line"])+" 行","pad")
    pad=node("pad",data["ref"]+" · 焊盘 "+r["padKey"],"版图 · 第 "+str(proof["pad"]["line"])+" 行","pad",focus=True)
    net=node("net",r["netName"],"网络 · 第 "+str(proof["net"]["line"])+" 行","net")
    d.view=scene("引脚与焊盘对照",[pin,foot,pad,net],
                 [edge("pin","footprint","terminal","脚号对应"),
                  edge("footprint","pad","instantiation","实例化"),edge("pad","net","membership","入网")],
                 note="仅核对原生设计，未确认实装、系统端口或方向")
    d.view["evidenceChain"]=dict(layout=d.pcb.data["name"],component=data["ref"],
                                 pinNumber=r["number"],source=d.source_name(data["doc"]),
                                 numberLine=proof["number"]["line"],snapshot=data["sha"][:12])
    d.task="D1"


def present(d,project,plan):
    if not plan:
        return
    require(not d.scan and not d.job and not d.pending and not d.waiting,"agent.busy","host conflict")
    kind,a=plan.kind,plan.args
    reset_view(d)
    if kind in ("versions","release_issues","compare_versions","version_preview","open_design","merge_conflicts"):
        from .versions import show as version
        return version(d,project,kind,a)
    if kind in ("placements","placement_record"):
        from .placements import present as show_placement
        return show_placement(d,kind,a)
    if kind=="handoff":
        from .handoff import present as show_note
        return show_note(d,a)
    if kind=="blocked_edit":
        require(not a["review"]["saved"] and not a["review"]["eligible"] and "ticket" not in a["review"],
                "agent.preview","unexpected grant")
        return mutations.offer(d,a["job"],a["review"])
    if kind=="preview":
        job=a["job"]
        if job["kind"] in ("network","network_undo"):
            design={k:job[k] for k in ("doc","sha","member")}
            b=board(d,design)
            require(not b.awaiting and (not b.modeled or b.net_scope),"network.changed","stored layout")
            d.task="A4"
        if job["kind"] in ("layout","matched_layout","retag"):
            design={k:job[k] for k in ("doc","sha","member")}
            board(d,design)
            if "schedule" in job:
                from ..dialog.materials import Inquiry
                d.material=Inquiry(d,job["schedule"],True)
            d.task="G4" if job["kind"]=="retag" else "G1" if "schedule" in job else "A4"
        if job["kind"] in ("first_build","first_records"):
            d.task="A4"
        if job["kind"]=="model_refresh":
            d.task="G3"
        if job["kind"]=="model_seed":
            d.task="A1"
        if job["kind"]=="procedure":
            from .. import procedure
            d.behavior.original=procedure.load(d.state)
            d.task="H2" if d.behavior.original else "H1"
        d.auto_build=False
        return mutations.propose(d,job)
    if kind in ("observation_page","trajectory_quote"):
        from ..dialog.behavior import trial_view
        r=a["simulation"]
        trial=r["traceCheck"]
        require(r["revision"]==d.rev and trial["traceHash"]==r["traceHash"],"edit.conflict",d.rev)
        d.task="H4"
        d.sim=r
        if kind=="observation_page":
            d.behavior.chart()
            d.view["trajectoryCheck"]=trial_view(trial,a["offset"])
        else:
            d.view=scene(f"{trial['file']} · 第 {a['line']} 行",kind="quote",note="当前草稿中的需求约束 · 仅适用于本次轨迹试算")
            d.view.update(quote=a["quote"],trajectoryProof=dict(unitHash=a["sha"],line=a["line"],traceHash=r["traceHash"]))
        return
    if kind=="replay":
        d.sim=a["simulation"]
        d.task="H4" if d.sim.get("pathSurvey") or d.sim.get("traceCheck") else "H3"
        return d.behavior.chart(a["position"])
    if kind=="load_cases":
        from .load_cases import present as compare
        return compare(d,a)
    if kind in ("load_study","load_trial","interface_study"):
        from .studies import present as show_study
        return show_study(d,kind,a)
    if kind in ("scopes","open_scope"):
        from .systems import present as show_system
        return show_system(d,kind,a)
    if kind=="atlas":
        from .navigation import show
        return show(d,a)
    if kind=="model":
        if a["density"]!="keep":
            d.simple=a["density"]=="less"
        uid=a["uid"]
        d.focus=uid or d.book.home or d.book.default
        d.proofs=d.book.proofs.get(uid,[])
        d.task="B3" if a["facet"]!="structure" else "B2" if uid else "B1"
        if uid and d.book.items[uid]["kind"]=="port":
            return analysis.neighbors(d,uid)
        scope=d.book.principal(uid) or d.book.home
        return d.overview(scope,a["facet"],uid,a["offset"])
    if kind=="trace":
        return analysis.trace(d,**a)
    if kind=="folder_inventory":
        from .inventory import display
        return display(d,a)
    if kind=="mapping":
        return formal.report(d,a["ports"],a["owner"],offset=a["offset"],remember=False)
    if kind=="mark_plot":
        from .. import refresh
        from ..kernel import digest,packed
        r=a["data"]
        sha,_=refresh.read(d.lib,d.key,d.state,r["doc"])
        require(r["sha"]==sha and digest(packed(r).encode())==a["expected"],"source.locator","changed drawing")
        title="版图图元" if r["reason"]=="layout" else "网络标记" if r["reason"]=="declared" else "焊盘标注待核"
        d.view=scene(title,kind="list",note="按原坐标叠放线段和过孔 · 不推断导通或层间连接")
        d.view["markPlot"]=dict(r,file=d.source_name(r["doc"]))
        d.task="C3"
        return
    if kind=="project_index":
        report=a["report"]
        owners=report["view"]=="children"
        d.view=scene("整机层次" if owners else "端口与设计",kind="list",
                     note="按正式归属和直接引用展开 · 连线不表示实际接线" if owners else "仅核对设计实例 · 未建立系统端口到物理端子的映射")
        rows=([dict(row,files=[dict(v,file=d.source_name(v["doc"])) for v in row["files"]])
                for row in report["rows"]] if owners else
              [dict(row,file=d.source_name(row["doc"]) if row.get("doc") else None) for row in report["rows"]])
        d.view["projectIndex"]=dict(report,rows=rows)
        d.task="C3"
        return
    if kind=="pad_contrast":
        report=a["report"]
        d.view=scene("双焊盘对照",kind="list",note="仅显示设计内的网络归属 · 不推断内部通路、短接、实际装配或改版顺序")
        d.view["padContrast"]=dict(report,files=[d.source_name(r["doc"]) for r in report["documents"]])
        d.task="C3"
        return
    if kind=="layout_contrast":
        report=a["report"]
        d.view=scene("版图对照",kind="list",note="按端号对照已核多器件网，含连接器 · 不推断实物等同、改线或版本先后")
        d.view["layoutContrast"]=dict(report,files=[d.source_name(report[side]["doc"]) for side in ("left","right")])
        d.task="C3"
        return
    if kind=="layouts":
        report=a["report"]
        rows=[dict(r,file=d.source_name(r["doc"])) for r in report["rows"]]
        title="同名版图" if report["collisions"] or report["exact"] and any(r["titleCount"]>1 for r in rows) else "版图索引"
        d.view=scene(title,kind="list",note="各文件和版图独立核对 · 不按图名合并，不据此确认实物版本")
        d.view["layoutAtlas"]=dict(report,rows=rows)
        d.task="C3"
        return
    if kind=="layout":
        b=board(d,a["design"],a["include"])
        return b.component(a["component"]) if a["component"] else b.home()
    if kind=="networks":
        return network_sets.show(board(d,a["design"]),a["review"],a["mode"],a["offset"])
    if kind in ("board_projection","design_quote"):
        from .projections import present as project_design
        return project_design(d,kind,a)
    if kind=="crossing":
        from .crossings import present as cross
        return cross(d,a)
    if kind in ("internal_route","internal_quote"):
        from .internal_routes import present as internal
        return internal(d,kind,a)
    if kind=="design_path":
        return board(d,a["design"],True).segments(**a["args"])
    if kind=="terminal":
        board(d,a["design"],True)
        return show_terminal(d,a["data"])
    if kind=="terminal_proof":
        r=terminal_trace.quote(project.reader,project.w,d.rev,**a["request"])
        d.original=r["text"]
        d.original_title=f'{d.source_name(r["doc"])} · 第 {r["line"]} 行'
        d.original_note=f'原件复查 · {r["sha"][:12]}'
        return analysis.raw_page(d,0)
    if kind in ("mentions","original"):
        from .proofs import show
        return show(d,project,kind,a)
    if kind in ("survey","issues","issue_quote","gap_overview","slide_picture"):
        from .surveys import show
        return show(d,project,kind,a)
    if kind in ("declarations","declaration_quote"):
        from .declarations import display
        return display(d,kind,a)
    if kind in ("material_options","material_rows"):
        from .material_joins import presentation
        return presentation(d,kind,a)
    if kind=="team":
        from .reviews import show
        return show(d,a["readers"])
    if kind=="declaration_line":
        from .model_sources import show_declaration
        return show_declaration(d,a)
    if kind=="model_delta":
        from ..dialog.model_update import show
        return show(d,a)
    if kind=="model_sources":
        from .model_sources import show
        return show(d,project,a["data"])
    if kind=="sources":
        rows=[]
        for r in a["data"]["rows"]:
            doc,_=project.refs.get(r["source"],"source")
            tag={"changed":"有变化","unknown":"待核","same":"一致"}[r["status"]]
            rows.append(node(doc,d.source_name(doc),r["snapshot"],tag=tag,tone="warning" if r["status"]!="same" else ""))
        d.view=cards("资料快照",rows,limit=d.limit,note=f'核对范围 {a["data"]["total"]} 份 · 只读')
        return
    if kind=="facets":
        from .model_facets import display
        return display(d,project,a["data"])
    if kind=="rule_study":
        from .rule_studies import display
        return display(d,project,a["data"])
    if kind=="checks":
        v=a["data"]
        rows=[node(k,label,str(v[k]) if v[k] is not None else "待查",
                   tone="warning" if k in ("violated","undecided") and v[k] else "")
              for k,label in (("rules","工程断言"),("satisfied","满足"),("violated","违反"),("undecided","待查"))]
        d.view=cards("原生约束复核",rows,note="只核对明确建模的条件")
        return
    raise Problem("agent.display","unsupported presentation")
