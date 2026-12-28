"""Limit live discovery by the current revision and scope, never by words in a question.

Only hide actions that cannot qualify during this turn. Access checks in the
ledger and in the kernel still apply. Re-evaluate discovery after each approval.
"""
from .pending import permitted
from .. import manual_draft


SCOPE_TOOLS=frozenset("""
    project_status folder_inventory inspect_pending system_scopes open_system prepare_system sources
    model_sources prepare_handoff prepare_refresh prepare_import issues inspect_issue review_gaps view_picture
    investigate inspect_case find_text layouts compare_layouts compare_pad_groups show_layout plot_layout networks find_components
    design_path terminal prove_terminal focus_design design_evidence
    modeled_layouts search_design read_evidence
""".split())

DESIGN="""
    pad_memberships
    layouts compare_layouts compare_pad_groups find_components show_layout plot_layout networks terminal prove_terminal design_path
    search_design modeled_layouts focus_design design_evidence prepare_networks prepare_network_undo
    prepare_layout internal_routes internal_evidence
"""

TRAJECTORY="rewind_behavior survey_cases follow_case trajectory_requirements check_trajectory trajectory_evidence"


def relevant(p,actions):
    """Select a subset of the host/reader's already authorised operations."""
    names=set(actions)
    def omit(spec):
        names.difference_update(spec.split())

    if p.pending_info:
        names.intersection_update(permitted(p))
    else:
        omit("inspect_pending inspect_proposal prepare_revision")
    if p.requires_scope:
        names.intersection_update(SCOPE_TOOLS)
    if not p.draft:
        names={x for x in names if not x.startswith("prepare_")}
    if not p.versioned:
        omit("version_status compare_versions prepare_version prepare_merge")
        if not p.recovery:
            omit("open_design")
    if not p.folder or not p.draft:
        omit("prepare_import folder_inventory inspect_files prepare_system_import")
    if not p.state.get("modelSeed") or not p.folder:
        omit("prepare_model_refresh model_source_difference")
    if p.items or p.state.get("native") or p.documents:
        omit("prepare_system_import")
    if p.state.get("native"):
        from ..intake import STARTER
        if p.state["native"]!=STARTER or any(b.get("links") for b in p.documents.values()):
            omit("prepare_model")
    if p.state.get("modelSeed") or p.state.get("locked") or p.groups:
        omit("prepare_model")
    if not p.granted:
        omit("prepare_edits prepare_revision prepare_undo prepare_joint_edit prepare_relation_draft")
    if not p.behavior_enabled:
        omit("prepare_behavior")
    docs=p.documents.values()
    if not p.documents:
        omit("sources prepare_refresh find_text engineering_context prepare_relation_draft")
    if not any(b.get("ext")==".pptx" for b in docs):
        omit("view_picture")
    if not p.formal:
        omit("mapping")
        if not any(b.get("ext")==".epro2" for b in docs):
            omit("placement_matches placement_record")
    if not p.recovered_file:
        omit("recheck_import project_index")
    if not p.groups and not any(b.get("schedules") for b in docs):
        omit("system_scopes prepare_system open_system")
    if not p.groups:
        omit("trace_boards open_crossing crossing_evidence")
    if not any(b.get("ext") in (".epro",".epro2") for b in docs):
        omit(DESIGN)
    elif not any(b.get("ext")==".epro2" for b in docs):
        # These operations require the modern placement reader. Legacy archives
        # retain layouts, board projections, pad membership and whole-board import.
        omit("networks prepare_networks design_evidence terminal prove_terminal design_path "
             "internal_routes internal_evidence plot_layout")
    if not manual_draft.inputs(p.state):
        omit("declarations declaration_evidence prepare_declarations")
    if not any(b.get("ext") in (".csv",".xlsx") and not b.get("schedules") for b in docs):
        omit("material_rows material_evidence")
    if not p.state.get("native") or not any(p.items[k]["metaclass"]=="AssertConstraintUsage" for k in p.book.focusable):
        omit("inspect_rules try_rule")
    if not p.items:
        omit("native_declaration model_facets trace_model show_model check_interfaces examine_pair check_load compare_load_cases load_terminals estimate_load")
    if not p.requires_scope and not p.machines():
        omit("replay_behavior replay_group "+TRAJECTORY)
    return {k:action for k,action in actions.items() if k in names}
