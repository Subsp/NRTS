"""Compact, closed live tool families over the existing typed operations.

The ledger still validates every concrete request and owns every receipt.
A family cannot call a sibling's operation, discover a hidden capability, or
turn a request for help into evidence. No natural-language routing.
"""
from .catalog import relevant
from .contract import describe

DIRECT=("project_status","prepare_edits")
FAMILIES={
    "inspect_sources":("找资料。目录含未入库项，快照是已登记资料，原生单元独立管理。",{
        "folder_inventory":"盘点原目录","sources":"已登记快照，shared_only 筛授权","model_sources":"原生模型文件",
        "inspect_files":"机械、构建或源码。shared_only 筛授权，传 file 查带行号的摘录","model_source_difference":"模型来源差异"}),
    "read_documents":("文档取证。关系候选、表格行和原文回查。",{
        "engineering_context":"headings 查关系标题，messages 查含方向的表格行，excerpt 需授权 source","find_text":"字面检索","read_evidence":"回查命中或对象",
        "view_picture":"本机打开原图","declarations":"手册声明","declaration_evidence":"手册依据"}),
    "inspect_model":("浏览已建模型。视图不创建对象。",{
        "objects":"查实例和归属","definitions":"包与类型","native_declaration":"模型声明",
        "project_index":"正式层级与设计引用","show_model":"显示结构与维度","model_facets":"多维对照",
        "navigate":"下钻、端口、分页、返回","adjust_view":"缩放和平移","trace_model":"模型路径"}),
    "import_project":("已有资料或模型的导入与换版预览。",{
        "prepare_import":"附加资料或恢复正式记录","prepare_model":"空草稿导入原生单元",
        "prepare_model_refresh":"复核原生换版","prepare_refresh":"单份资料换版",
        "system_scopes":"登记表范围","open_system":"切换已建整机",
        "prepare_system_import":"完整登记表联合导入","prepare_system":"按登记组建整机",
        "recheck_import":"复核已恢复记录"}),
    "inspect_board":("查板和器件。原件引脚与模型焊盘分层，查无引脚不代表无网络。",{
        "layouts":"原件版图目录","modeled_layouts":"已建版图目录","find_components":"跨版图查位号",
        "search_design":"按原文查位号、型号、值或网名","focus_design":"器件、邻居或单网，network 可用句柄或唯一网名，networkContacts 含独立焊盘",
        "show_layout":"原件引脚视图","plot_layout":"布局几何","design_evidence":"回查图中接点",
        "compare_layouts":"版图对照","compare_pad_groups":"焊盘组对照"}),
    "trace_circuit":("板内设计通路。焊盘同网、引脚映射、内部导通分别核对。",{
        "networks":"原件网络和完整性","pad_memberships":"原件焊盘。按 network_name 一次汇总器件和独立焊盘，翻页只看明细",
        "terminal":"端子","prove_terminal":"端子依据","design_path":"引脚路径",
        "internal_routes":"器件内通路","internal_evidence":"通路依据"}),
    "link_domains":("跨板或跨资料关联。身份、装配和配接需依据。",{
        "mapping":"直接提及","placement_matches":"图页与版图互证","placement_record":"位置原行",
        "board_links":"接线表声明","trace_boards":"追踪跨板","open_crossing":"打开配接",
        "crossing_evidence":"配接依据","material_options":"物料候选","material_rows":"物料行",
        "material_evidence":"物料原文"}),
    "assess_design":("核查接口、约束和工况。",{
        "check_interfaces":"接口核验","examine_pair":"指定端点","load_terminals":"负载端子",
        "check_load":"核查负载","estimate_load":"估算负载","compare_load_cases":"多工况",
        "inspect_rules":"模型约束","try_rule":"参数试算"}),
    "study_behavior":("状态、事件、回放及轨迹验证。",{
        "processes":"流程清单","replay_behavior":"回放","replay_group":"分组回放",
        "rewind_behavior":"撤回事件","survey_cases":"条件调查","follow_case":"路径见证",
        "trajectory_requirements":"轨迹输入要求","check_trajectory":"轨迹核验","trajectory_evidence":"轨迹证据"}),
    "propose_model":("专项预览。通用层级、端口、连接与参数可用独立的组合编辑入口。",{
        "prepare_relation_draft":"单文档明确箭头的待核关系","prepare_layout":"整板或物料匹配",
        "prepare_networks":"选网局部建模","prepare_network_undo":"撤销局部建模",
        "prepare_behavior":"流程与状态","prepare_declarations":"手册参数"}),
    "check_project":("核对覆盖范围与缺口。",{
        "model_check":"重新编译与检查","issues":"未决问题","inspect_issue":"单项问题",
        "review_gaps":"缺口分布","investigate":"原件调查","inspect_case":"查看案例"}),
    "review_changes":("预览及修订。所有修改由宿主校验和确认。",{
        "inspect_pending":"待确认范围与翻页","inspect_proposal":"提案细节","prepare_revision":"修订提议",
        "prepare_undo":"预览撤销"}),
    "collaborate":("两个角色独立调查，可复查引用或合稿。分工会额外调用模型。",{
        "parallel_review":"双角色核查","retry_reader":"重试失败角色","review_evidence":"读角色证据",
        "prepare_joint_edit":"组合双方建议"}),
    "manage_versions":("版本与任务交接。",{
        "version_status":"本地版本","compare_versions":"对比","open_design":"切换方案",
        "prepare_version":"保存、派生或恢复","prepare_merge":"合并","prepare_handoff":"暂存或续查目标"})
}


def signature(fn):
    """Show required fields and finite choices without repeating entire schemas."""
    parts=[]
    for k,v in fn.tool_args.model_fields.items():
        hint=k if v.is_required() else k+"?"
        annotation=v.annotation
        if getattr(annotation,"__origin__",None) is list:
            hint+="[]"
        elif str(annotation).startswith("typing.Literal"):
            hint+="="+"/".join(str(x) for x in annotation.__args__)
        elif annotation is bool:
            hint+=":bool"
        parts.append(hint)
    return "("+",".join(parts)+")"


def entries(actions):
    specs=describe({k:actions[k] for k in DIRECT if k in actions})
    for name,(intro,labels) in FAMILIES.items():
        available=[k for k in labels if k in actions]
        if not available:
            continue
        usage="\n".join(k+signature(actions[k])+" "+labels[k] for k in available)
        params=dict(action=dict(type="string",enum=available),
                    args=dict(type="object",additionalProperties=True,description="该操作参数，空参数可省略"),
                    help=dict(type="boolean",description="true 只查完整签名和说明，省略 args"))
        specs.append(dict(name=name,description=intro+"\n"+usage,inputSchema=dict(
            type="object",additionalProperties=False,properties=params,required=["action"])))
    return specs


class Toolbox:
    def __init__(self,ledger):
        self.ledger=ledger
        self.actions=relevant(ledger.project,ledger.actions)
        self.specs=entries(self.actions)
        self.names={s["name"] for s in self.specs}

    def dispatch(self,entry,params):
        ledger=self.ledger
        if type(entry) is not str or entry not in self.names:
            return ledger.call(None,{},entry="unknown")
        if entry in DIRECT:
            return ledger.call(entry,params,entry=entry)
        if type(params) is dict and set(params)<={"action","args","help"}:
            action=params.get("action")
            args=params.get("args",{})
            help_only=params.get("help",False)
            if (type(action) is str and action in self.actions and action in FAMILIES[entry][1]
                    and type(help_only) is bool and type(args) is dict and not (help_only and args)):
                return ledger.call(action,args,entry=entry,guide=help_only)
        return ledger.call(None,{},entry=entry)
