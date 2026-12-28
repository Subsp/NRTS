"""Short descriptions of completed reads, never a running engineering verdict."""
from dataclasses import dataclass, replace


PHASES={"steady":"稳态","startup":"启动","stall":"堵转"}
ACTIONS={
    "核对工程和当前范围":"project_status system_scopes definitions model_sources",
    "定位相关部件和端口":"objects show_model model_facets mapping find_components placement_matches navigate",
    "核对目录和资料变化":"sources folder_inventory inspect_files model_source_difference prepare_model_refresh",
    "检查资料中的问题":"investigate inspect_case issues inspect_issue review_gaps view_picture find_text engineering_context pad_memberships",
    "核对原件和引用位置":"read_evidence design_evidence declaration_evidence material_evidence native_declaration "
                        "trajectory_evidence crossing_evidence internal_evidence placement_record",
    "追踪连接和内部通路":"trace_model networks trace_boards open_crossing board_links internal_routes design_path terminal prove_terminal",
    "核对设计文件":"project_index layouts compare_layouts compare_pad_groups show_layout plot_layout focus_design search_design modeled_layouts",
    "核对需求与接口":"check_interfaces examine_pair model_check inspect_rules try_rule trajectory_requirements",
    "按路径逐段验算":"check_load compare_load_cases",
    "复查行为和轨迹":"replay_behavior replay_group follow_case check_trajectory survey_cases",
    "交叉核对资料":"parallel_review review_evidence retry_reader declarations material_rows",
    "核对方案差异":"compare_versions version_status",
    "回看待确认的内容":"inspect_pending inspect_proposal",
}
LABELS={name:label for label,names in ACTIONS.items() for name in names.split()}
CONFIRMED={"directory":"资料已导入","assembly":"已完成建模","project":"已建立结构",
           "first_build":"资料和模型已就绪","first_records":"已导入并恢复原有结构","model_seed":"模型副本已导入","model_refresh":"已更新模型副本",
           "edit":"草稿已修改","refresh":"已完成换版","network":"已建立局部网络"}


@dataclass(frozen=True)
class Activity:
    last:str=""
    phases:tuple=()
    located:bool=False

    def seen(self,name,data):
        # Only the host's successful, bounded receipts can provide progress.
        # Never forward model arguments, source fields, unverified values or paths.
        if not isinstance(data,dict):
            return self
        phases=self.phases
        if name in ("check_load","compare_load_cases"):
            checked=[data] if name=="check_load" else data.get("cases",[])
            for row in checked:
                phase=row.get("phase")
                if phase in PHASES and phase not in phases and row.get("steps"):
                    phases=(*phases,phase)
        proof=name=="read_evidence" and data.get("locatorReplayed") is True
        if name=="compare_load_cases":
            proof=data.get("replayedLocations",0)>0
        return replace(self,last=name,phases=phases,located=self.located or proof)


def progress(ledger,completed,stats):
    info=ledger.summary()
    note=ledger.activity
    prefix=CONFIRMED.get(completed[-1]) if completed else None
    active=info["active"]
    if active:
        verb=LABELS.get(active,"准备变更预览" if active.startswith("prepare_") else "核对工程记录")
        text="正在"+verb
    elif not info["calls"]:
        if stats.get("transportRetry") or stats.get("reconnects"):
            text="正在重试连接实时模型"
        else:
            text="等待实时模型响应"
    elif ledger.sealed:
        text="正在复核工程修订和引用来源"
    elif not info["successful"]:
        text="尚未获得有效结果，等待模型处理"
    elif info["calls"]>=ledger.limit:
        text="本轮查询已到上限，等待模型答复"
    elif note.last.startswith("prepare_"):
        text="已收到预览请求，尚未写入"
    elif note.phases or note.located:
        text="正在整理结果"
    else:
        what=LABELS.get(note.last)
        text=("刚完成"+what+"，" if what else "")+"等待模型继续"
    if note.phases:
        prefix="已逐段检查"+"、".join(PHASES[k] for k in note.phases)
    if note.located:
        prefix=(prefix+"，" if prefix else "")+"已定位原文"
    lead=prefix+"。" if prefix else ""
    return lead+text+"。可以说“停止”。"
