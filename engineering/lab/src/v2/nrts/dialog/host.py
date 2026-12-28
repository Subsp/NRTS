"""One browser capability, one local dialogue, one current proposal and a bounded projection."""
from collections import OrderedDict
import re
import secrets
import threading
import time

from .. import assistant, investigations, intent, views
from ..kernel import Problem,digest,require
from . import workers, mutations
from .scenes import Book, cards, compact, node, scene

ERRORS={
    "folder.limit":"目录达到本机索引容量上限，清单不完整。请选择较小的资料范围重新盘点。",
    "folder.count":"本批新增资料已满。确认当前批次后可继续导入剩余资料。",
    "folder.budget":"资料大小超过本次读取预算。请按目录分批核对。",
    "pair.stale":"配接记录与当前模型或依据不一致，已停止追踪。请先复查接线表。",
    "pair.proof":"这条配接没有对应的原行，请明确是哪一端、哪一个焊盘。",
    "pair.target":"请指定当前范围内由接线表声明的一条配接。",
    "pair.page":"超出了本次配接核查范围，请重新说明范围。",
    "finder.source":"没有找到已核对快照的设计文件，请明确文件名和版本。",
    "finder.query":"请给出一个或两个不同的确切位号。",
    "finder.filter":"请说明要看有连线、没有可见连线，还是尚缺所属板的版图。",
    "finder.mismatch":"这张版图与刚才统计的范围不一致，已停用旧结果。请重新核对版图。",
    "finder.limit":"涉及的图纸过多，未返回不完整的结果。请补充文件名缩小范围。",
    "manual.selection":"器件的原始标识已不能唯一核实。未采用旧的手册结果。",
    "manual.snapshot":"当前原件无法复现先前的手册声明。请重新核对来源。",
    "manual.stale":"手册调查的适用范围已改变。旧结果已停用，请重新查证。",
    "operating.scope_loss":"新资料缺少原有厂商、型号、工况或边界。没有丢弃原来的声明，请先查证换版范围。",
    "operating.local_edits":"生成文件后来经过编辑，本次没有覆盖已改动的内容。",
    "operating.history":"旧引用的修订记录无法完整复现，没有归还过期依据。",
    "operating.evidence":"自动引用不能逐条复现。没有改动手册声明。",
    "operating.ambiguous":"一份文件中有多条同范围、不同修订的声明。不能按行序替代。",
    "manual.paired":"这份手册已有配套工况表。请按工况表补读并联合复验，不能单独改写限值。",
    "manual.competing":"同一厂商、型号、修订和工况的声明不一致。请先核对各份原件，不能择一入模。",
    "manual.incomplete":"这份参数表的范围、行或单位未能全部核实。没有写入部分声明。",
    "manual.too_many":"手册超过一次可完整展示的 32 行。仍可逐项查证，没有截取部分行写入。",
    "manual.generated":"原有声明与生成文件不一致，未覆盖已有编辑。",
    "manual.budget":"这组资料超出单次补读范围，请明确手册文件名。",
    "merge.stale":"参考资料或本地草稿已更新。旧预览已停用，请重新比较。",
    "merge.endpoint":"端点与参考关系不符。候选没有写入。",
    "merge.duplicate":"存在相同关系或失效的候选，未重复写入。",
    "merge.identity":"工程对象与参考版本不一致，未写入。",
    "merge.undo":"最近一次修改不是可撤销的建立操作。已有关系保持原样。",
    "merge.scope":"当前工程没有可用的参考范围。",
    "merge.validation":"工程约束未通过，未应用候选。",
    **assistant.REASONS, "edit.conflict":"工程已由另一窗口更新。旧提议已失效，请核对当前版本。",
    "library.expired":"上次提议已过期。请重新提出修改。",
    "dialog.expired":"这次确认已失效。请在当前工程重新提出修改。",
    "finder.mismatch":"版图重开后的网络与本次统计不符。已停用这组结果，请重新核对资料。",
    "finder.source":"文件范围或版本已改变。请重新指定设计文件。",
    "finder.limit":"设计范围超出单次调查上限。请限定到一个文件。",
    "network.undo":"最近的修订与要撤回的局部建模不一致。请核对所选版图与版本差异，未撤销其他改动。",
    "network.selection":"所选网络不在当前版图内，或缺少唯一定位。请重新查看原件。",
    "network.incomplete":"这个网络有缺失、歧义或无法复核的端点。未截取部分焊盘建模。",
    "network.split_pin":"同一引脚的焊盘归属不一致，未建模。",
    "network.ambiguous":"原件中有重名网络，不能按名称选择。",
    "network.changed":"网络、原件或草稿已更改。旧提议已失效。",
    "network.stale":"已建网络的来源或模型发生变化，请先复核。",
    "network.external":"已有独立依据使用该局部模型，未覆盖。",
    "network.scope":"局部网络草稿不能直接替代整板物料归属。",
    "network.evidence":"原件端点与草稿依据不一致，已停用旧选择。",
    "network.blocked":"会影响其他证据、路径或约束，未补入。",
    "layout.incomplete":"部分器件或焊盘缺少归属证据。整板没有写入。",
    "placement.snapshot":"设计记录与当前快照不一致，未使用旧的实例对照。",
    "placement.target":"所选器件不属于本次设计范围，未使用旧的实例对照。",
    "placement.format":"当前文件没有可直接核对的实例标识。",
    "terminal.placement":"实例对应关系未核实，不延伸至引脚和焊盘。",
    "terminal.proof":"这条路径没有所问的对应记录，请重新核对引脚。",
    "terminal.page":"没有找到该组引脚。可以先查看全部引脚。",
    "segments.page":"这组端点超出当前调查范围，请重新说明要核对的器件。",
    "segments.target":"请重新指定同一张版图内的端点或两个不同的器件。",
    "terminal.number":"请给出完整的引脚编号和器件名。",
    "task.none":"这条本地调查目标已被清除，不能继续执行。",
    "task.occupied":"本地调查目标已变化，未覆盖已有内容。",
    "task.stale":"暂存目标或工程已变化，不能沿用先前确认。请重新核对当前范围。",
    "task.expired":"这个目标已经过期，可以重新说明本次要调查的内容。",
    "task.storage":"本地目标暂时不可用，未改工程。",
    "seed.empty":"目录顶层没有可导入的原生模型。请核对所选目录。",
    "seed.occupied":"已有工程模型，不能覆盖。可以检查当前模型或在独立草稿导入。",
    "seed.policy":"可编辑单元与原件清单不一致，未获得额外权限。",
    "seed.missing":"这个工程还没有导入过原生模型，无法换版。",
    "seed.unchanged":"原生模型原件与上次快照一致，没有需要换版的内容。",
    "seed.conflict":"同一单元的原件和本地副本分别改过，不能直接覆盖。可先看两边的变化。",
    "seed.inventory":"原生模型文件有新增、缺失或改名。原包范围不一致，保留当前草稿。",
    "seed.protected":"该副本已被锁定或编辑权限已改变，不能直接替换。",
    "seed.evidence":"换版会影响已有引用或待核问题。需先复核受影响的依据，原草稿未变。",
    "seed.rule":"原有需求或约束有变动，不能按普通换版处理。请先核对设计意图。",
    "seed.encoding":"原生文件编码无法读取，未导入任何单元。",
    "source.stale":"原件与当前资料快照不一致，旧引用已停用。请先核对换版。",
    "archive.contents":"设计包中有内容变化或缺少旧文件依据。没有沿用旧引用，可以先检查换版影响。",
    "archive.scope":"已有引用涉及其他来源或待核问题，不能按相同设计包换版。",
    "archive.evidence":"旧证据与新记录不能逐条对应，已停止换版。",
    "archive.identity":"设计记录身份不唯一或不一致，已停止换版。",
    "archive.model":"重新生成的版图或端点不一致，已停止换版。",
    "library.unchanged":"原件没有变化，不必更新。",
    "library.read_only":"这份工程只允许调查。",
    "author.undo":"最近的修订不能通过此操作撤销。可以先查看版本差异。",
    "author.in_use":"其他声明还在引用这个对象，不能直接删除、移动或改名。",
    "route.overlap":"两个端点重叠。请明确要追踪的两个不同端点。",
    "schedule.changed":"本次建模提议与重新检查的资料或模型不同，旧提议已经停用。",
    "schedule.size":"这次核对的资料过多，未把部分结果当成全部。请按资料范围分开核对。",
    "schedule.empty":"只发现部分记录，缺少可绑定的设备归属。",
    "investigation.stale":"调查引用的版本已变更，旧任务已停用。",
    "investigation.closed":"此任务已结束，先前的控制请求不会执行。",
    "assistant.superseded":"任务目标已变更，旧结果不会使用。",
    "library.unavailable":"资料已移走或不可读取，先前结果已停用。",
    "folder.replaced":"资料目录已更换，旧结果已停用。",
    "library.io":"授权路径不可读，请检查工程资料是否仍在原位置。",
    "dialog.unsupported":"这个问题还没有可用工具，我没有修改工程。",
    "folder.busy":"已有两份目录在核对，暂时无法再开始扫描。",
    "first.incomplete":"有资料无法纳入联合预览，或缺少根对象记录。未附加资料，可以先盘点目录。",
    "first.occupied":"只有空白草稿能整批导入并建模。可以先调查现有结构。",
    "project.identity":"部件身份缺失、无效或重复，无法唯一恢复。未合并同名部件。",
    "project.end":"某条正式关系缺少有效端点，或端口维度不符。没有猜测配接。",
    "project.self":"正式关系的两个端点指向了同一端口，暂不建模。",
    "project.port":"正式端口标识或维度无效，暂不建模。",
    "project.ports":"部件的端口清单格式无效，暂不建模。",
    "project.parent":"正式记录缺少可验证的上级归属，暂不建模。",
    "project.incomplete":"正式记录不完整或位置已改变，需要重新核对目录。",
    "project.schema":"正式记录的字段格式或唯一性检查未通过，暂不建模。",
    "project.edge":"正式关系记录的标识缺失、无效或重复，暂不建模。",
    "project.relations":"正式关系清单格式无效，暂不建模。",
    "project.stale":"正式模型与已核对记录不一致，已停止当前操作。",
    "project.exists":"正式模型已经导入，不重复导入。你可以要求扫描资料变化。",
    "project.protected":"原有工程声明受保护。可单独追加设计，或修改此前追加的对象。",
    "project.extension_size":"追加设计的核验量已达上限。当前批次没有写入。",
    "retag.history":"旧关联证据不完整或无法从历史重建，不更新现有模型。",
    "retag.member":"旧版图的身份已变化。请先重新核对原件，没有覆盖本地改动。",
    "retag.local_edits":"已有本地改动，不能用自动生成结果覆盖。",
    "retag.loss":"新资料缺少原有型号、属性或量纲不一致。先保留待核，不删除原有主张。",
    "retag.identity":"板或器件身份与原来不一致，不能替换。",
    "retag.other_evidence":"存在其他来源的独立依据，不能在复核时替换。",
    "retag.schedule":"原模型的物料来自另一张表。请先核对原表版本。",
    "retag.changed":"重验时原模型、证据或依赖已变化。旧提议失效。",
    "retag.blocked":"补全将影响其他依据或违反已有约束，没有写入。",
    "layout.no_matches":"没有物料行唯一对应此版图，不能赋予型号。",
    "layout.exists":"此版图已有草稿，不会覆盖。可以让我核对资料差异。",
    "layout.size":"当前版图为空或超出单次编译范围。保留原件视图，未写入。",
    "layout.parent":"此版图没有唯一的上级设计，不能将它归入某块板。",
    "layout.stale":"设计草稿与原有资料已不一致，请重新核对。",
    "layout.schedule_stale":"物料表对应的快照已失效，需要重新核对。",
    "model_board.identity":"模型和原始版图的身份不一致，不能显示合并结果。",
    "model_board.evidence":"模型与引用已不一致，暂停展示合并结果。",
    "folder.cancelled":"扫描已取消，没有导入资料。",
    "procedure.states":"状态名重复或无效，流程未修改。",
    "procedure.referenced":"该状态仍是起点或被迁移引用。请先处理引用，流程未修改。",
    "procedure.unknown_guard":"条件尚未声明或无法唯一确定。",
    "procedure.competition":"同一状态和事件已经有迁移，不能同时指向另一状态。",
    "procedure.endpoint":"起点或终点不存在，请先明确添加状态。",
    "procedure.edge":"没有找到唯一的有效迁移。",
    "procedure.source":"文档中没有可单独识别的完整流程。",
    "procedure.unchanged":"当前行为与这份描述一致，不重复写入。",
    "procedure.initial":"缺少唯一初始状态。请先核对初始状态声明。",
    "procedure.guard":"存在无效或重复的条件，尚未修改流程。",
    "procedure.name":"缺少唯一的流程名，未生成提议。",
    "procedure.identity":"流程名或初始状态存在分歧，未自动选择。",
    "procedure.scope":"请为一个流程明确一份已授权的依据。",
    "procedure.budget":"流程超出本次核对范围，请分开核对。",
    "state.path_budget":"本次搜索预算必须在 1 到 256 之间。",
    "state.unsupported":"这台状态机超出了可复查的执行范围。",
    "access.release":"当前工程只允许查看，或没有启用版本管理。",
    "release.stale":"版本已变化，原来的确认已失效。请重新核对。",
    "variant.point":"所选方案或修订不在当前工程内。请重新指定两侧。",
    "variant.page":"没有对应的对照分组。请重新核对两侧版本。",
    "variant.unpublished":"请先把要合并的方案保存为独立版本，再回到原方案核对差异。",
    "variant.disabled":"当前工程尚未开放独立方案编辑。",
    "variant.name":"请给方案起一个不含路径符号的独立名称。",
    "variant.add_collision":"两个方案独立新增了同名对象。未把它们合并，请先澄清归属。",
    "variant.structural":"方案中有移动、改名或移除。当前只可自动重放新增和明确参数调整，未替换对象。",
    "variant.untracked":"无法从共同起点完整重放此次修改。没有合并。",
    "variant.limit":"实际修改超过单次 12 项上限。请拆分后重新核对。",
    "variant.protected":"两个方案的依据、待查记录或保护范围不一致。不允许覆盖。",
    "variant.identity":"无法确认两侧对象身份，已中止合并。",
    "variant.identical":"两个方案没有可合入的变化。",
    "word.partial":"文档里有未读图像、修订或复杂表格。可查原段落，不能据此生成完整模型。",
    "table.size":"这份表超过此次核对范围，请按原件拆分后重新导入。",
    "table.format":"仅能回看已授权的文档表格，请核对文件类型和资料权限。",
    "table.position":"没有这个行列位置。请按当前表格的范围指定。",
    "table.layout":"单元格边界不明确。请回到资料原行核对。",
    "table.part":"该位置没有这一段文字。没有引用相邻单元格。",
    "table.unknown":"当前版本没有唯一对应的表格。请先指定文档、页和表。",
    "schedule.snapshot":"登记表与原文件无法逐行对应，旧依据已停用。",
    "source.locator":"原文件中的记录和定位未能唯一对应。没有用提取摘要冒充原文。",
    "correspondence.binding":"没有可验证的端口原件记录，不按名称跳转到版图。",
    "correspondence.stale":"关联的端口记录已变化，暂不使用原来的版图定位。",
    "view.entity":"对应原件里的器件未获唯一确认。",
    "folder.disabled":"这份资料未获授权或没有可核验的固定快照。",
    "library.duplicate":"这个名称已经存在，请另取一个名称。",
    "release.schedule":"接线或设备的依据尚未全部复核，不能固化版本。",
    "release.subject":"部分引用和当前对象不一致，请先核对资料。",
    "issue.snapshot":"待核记录与原始资料不一致。已停止显示旧依据。",
    "issue.archive":"无法重新读取当前获准的设计原件，已停止显示旧依据。",
    "issue.stale":"待核记录已变化，已停止显示旧依据。",
    "release.unresolved":"当前修订还有未解决的资料问题，不能保存版本。可以查哪些资料还有问题。",
    "release.issues":"仍有待查项，需要复核后才能固化。",
}
EXAMPLE_TERMS={
    "instrument":["整机","多域采集台","采集台","多域仪器台","整机样本"],
    "comparison":["待建立副本"],
    "plant":["机电","电机联调","电机与七类接口","七类接口"],
    "edit":["控制","控制单元","编辑示例","驱动与负载"],
    "optics":["光学","光学示例","光源与接收器"],
    "imager":["方案","采集样机","功耗方案"],
    "register":["驱动联调架","驱动联调","联调架","从资料开始","原始资料","设备接线表"],
    "sequence":["行为","相机采集与电机","行为样例","状态机示例"],
}
MEMORY=("view","design_port","compare_view","board_pair","layout_search","placement","handbook","grid_scope","comparison_rows","scope","focus","facet","steps","study","proofs","proof_index","pair","last_route",
        "paging","overview_anchor","simple","menu","task","original","original_pos","original_title","original_note")


class Dialog:
    def __init__(self,home,lib,runner,trial,secret,small=False,entry=None,*,launch=None,live=None):
        self.home,self.lib,self.runner,self.trial=home,lib,runner,trial
        self.entry=entry
        self.live=live
        self.secret=secret
        self.launch=launch
        self.small=self.viewport_small=small
        self.simple=False
        self.serial=0
        self.directory_slots={}
        self.guard=threading.Lock()
        self.touched=time.monotonic()
        self.connect(lib.default if lib else None)

    def connect(self,key):
        self.recovery_origin=None
        self.layout="normal"
        self.active_group=None
        self.key=key
        self.w=self.lib.workspace(key) if self.lib else self.home
        self.channel=digest((self.secret+"|"+str(key)).encode())[:32]
        self.config=self.lib.projects[key] if self.lib else {"name":"工程","draft":False}
        self.started=time.monotonic()
        self.turns=self.approvals=0
        self.refresh()
        self.began=self.rev
        # Live sessions share the preview pool, never the offline question queue.
        if not self.live:
            workers.restore(self)

    def discard(self):
        """Revoke only the exact host ticket owned by this turn, including cached source blocks."""
        p=getattr(self,"pending",None)
        self.pending=None
        if getattr(self,"_versions",None):
            self._versions.decision=None
        self.team_task=None
        self.flow_input=None
        if p and p.get("ticket"):
            with self.lib.lock:
                table=self.lib.reviews if p["service"]=="version" else self.lib.tickets
                table.pop(p["ticket"],None)

    def close(self):
        if self.live:
            self.live.reset()
        self.discard()
        if getattr(self,"scan",None):
            self.scan.cancel()
            self.scan=None

    def refresh(self):
        self.close()
        self.observation=None
        self.paused_preview=None
        self.flow_input=None
        self.rev,self.state=self.w.read()
        self.demo=bool(self.lib and getattr(self.lib,"is_example",False))
        self.scope_menu=self.grid_scope=self.comparison_rows=None
        self.placement=self.placement_reader=self.placement_citations=None
        focused=self.state.get("assemblies",{}).get(self.active_group)
        if not focused:
            self.active_group=None
        self.book=Book(self.state,self.demo,focused and focused["file"])
        self.focus=self.book.default
        self.scope=self.book.home
        self.facet="structure"
        self.team_task=None
        self.overview_anchor=(0,None)
        self.pending=self.job=self.review=self.previous=self.study=self.paging=self.sources=self.gaps=None
        self.alternative=bool(self.config.get("parent"))
        self.menu=[]
        self.stored={}
        self.receipt_sources=None
        self.last_receipt=self.last_route=self.chart=self.sim=self.choice=self.missing=self.pcb=self.wire=None
        self.original=self.original_note=self.original_title=self.ask_text=self.answer=self.detail=""
        self.original_pos=self.proof_index=self.detail_index=0
        self.board_pair=self.layout_search=self.design_port=self.last_design=self.member_doc=None
        self.material=self.handbook=self.design_request=self.table_request=None
        self.scan=None
        self.waiting=False
        self.auto_build=False
        self.pair=[]
        self.proofs=[]
        self.candidates=[]
        self.history=[]
        self.steps=[]
        self.view=scene("工程概览")
        self.task="B1"
        self._behavior=None
        self._versions=self.compare_view=None
        self.desk=None

    @property
    def behavior(self):
        if self._behavior is None:
            from .behavior import Behavior
            self._behavior=Behavior(self)
        return self._behavior

    @property
    def versions(self):
        if self._versions is None:
            from .versions import Versions
            self._versions=Versions(self)
        return self._versions

    @property
    def limit(self):
        return 3 if self.simple else 4 if self.small else 7

    @property
    def step_limit(self):
        return 3 if self.simple else 5 if self.small else 8

    def source_name(self,doc):
        b=self.state["bindings"].get(doc,{})
        return "/".join(b.get("inboxPath",[])) or getattr(self.lib,"sources",{}).get(doc,doc)

    def head(self):
        with self.w.db() as db:
            return db.execute("SELECT MAX(rev) FROM history").fetchone()[0]

    def current(self):
        if self.head()!=self.rev:
            self.refresh()
            self.overview()
            raise Problem("edit.conflict",self.rev)

    def remember(self,force=False):
        if self.view.get("manualReview",{}).get("draft"):
            return
        if force or self.view["nodes"] or self.view.get("quote") or self.view.get("gridReview"):
            self.history.append({k:getattr(self,k) for k in MEMORY})
            self.history=self.history[-16:]

    def back(self):
        self.discard()
        if self.history:
            restored=self.history.pop()
            if restored["view"].get("formalReview"):
                from .formal import reopen
                return reopen(self,restored)
            if restored["view"].get("versionReview"):
                require(restored["compare_view"],"release.stale","missing comparison")
                restored["compare_view"].verify(self)
            if restored["view"].get("matingReview"):
                from .board_pairs import verify
                verify(self,restored["board_pair"])
            if restored["view"].get("layoutChoice"):
                from .layout_search import verify
                verify(self,restored["layout_search"])
            if restored["view"].get("placementReview"):
                from .placements import verify
                verify(self,restored["placement"])
            if restored["view"].get("frameReview"):
                from .frame_review import verify
                verify(self,restored["view"])
            if restored["view"].get("manualReview"):
                from .handbook import _verify
                _verify(self,restored["handbook"])
            if restored["view"].get("registerReview"):
                from .registers import verify
                verify(self,restored["comparison_rows"])
            if restored["view"].get("gridReview"):
                from .grids import restore
                restore(self,restored["grid_scope"])
            if restored["view"].get("interfaceReview") or restored["view"].get("loadReview"):
                from .interface_review import check
                check(self,restored["study"])
            for proof in restored["proofs"]:
                if self.lib:
                    from ..refresh import read
                    sha,_=read(self.lib,self.key,self.state,proof["doc"])
                    require(sha==(proof.get("sha") or proof["sha256"]),"source.stale",proof["doc"])
            for k,v in restored.items():
                setattr(self,k,v)
            return self.say("已回到"+self.view["title"]+"。")
        return self.welcome()

    def say(self,message):
        text=" ".join(str(message).split())
        limit=80 if self.simple or self.small else 135
        if len(text)>limit:
            stop=max(text.rfind(end,0,limit-6) for end in "。？！")
            if stop<18:
                stop=limit-8
            self.detail=text
            self.detail_index=stop+1
            text=text[:stop+1]+("…" if text[stop] not in "。？！" else "")+"可继续问。"
        else:
            self.detail=""
            self.detail_index=0
        self.answer=text
        return self.payload()

    def payload(self):
        from .mutations import suggestion
        project=self.config.get("name")
        record=self.state.get("assemblies",{}).get(self.active_group)
        if record:
            from .scopes import badge
            project="当前 "+record["scope"]["system"]+" · "+badge(record["scope"])
        # A declined, superseded or expired offer must not retain an actionable
        # projection, including when an older view is restored from history.
        if ((not self.pending and (self.view.get("plannedTopology") or self.view.get("publication")
                                  or self.view.get("sourceContrast",{}).get("pending"))) or
                (self.view.get("netChart",{}).get("mode") in ("add","remove") and not self.pending) or
                (self.view.get("deltaReview") and not self.pending) or
                (self.view.get("renewal",{}).get("eligible") and not self.pending) or
                (self.view.get("changeReview",{}).get("eligible") and not self.pending) or
                (self.view.get("flowReview",{}).get("eligible") and not self.pending) or
                (self.view.get("manualReview",{}).get("eligible") and not self.pending) or
                (self.view.get("flowInput") and not self.flow_input) or
                ("teamReview" in self.view and (not self.team_task or self.view["teamReview"]["pending"]!=bool(self.pending)))):
            self.view=scene("预览已结束",note="这份提议已失效。可以返回图面继续核对。")
        shown=self.view
        if self.pcb and self.pcb.from_port and (shown.get("designReview") or shown.get("designProof")):
            shown=dict(shown,portTrail=dict(self.pcb.from_port["anchor"]))
        result=dict(answer=self.answer,scene=shown,project=compact(project,54),
                    revision=self.rev,readOnly=not self.config.get("draft"),pending=bool(self.pending),
                    busy=bool(self.waiting or self.scan),serial=self.serial,more=bool(self.detail),
                    humanInput="language",condensed=self.simple,layout=self.layout,
                    confirmation=None if (self.view.get("flowReview",{}).get("unseen") or
                        (self.pending and self.review and
                         len(self.review.get("presented",()))<len(self.review.get("editRows",()))) or
                        self.view.get("manualReview",{}).get("unseen") or
                        self.view.get("manualReview",{}).get("mode")=="quote") else suggestion(self.pending))
        if self.live:
            result["agent"]=self.live.status()
            if active:=self.live.cursor or self.live.reading:
                result["zoomPercent"]=active.zoom
            result["busy"]|=bool(self.live.job)
        return result

    def open_graph(self):
        return (self.entry and self.entry.get("atlas") and self.entry.get("generic") and
                not self.pending and self.book.parts and "native" in self.state and
                (len(self.state.get("assemblies",{}))<=1 or self.active_group))

    def overview(self,scope=None,facet="structure",focus=None,offset=0,full=False):
        if self.chart is None and "native" in self.state and self.book.parts:
            self.chart=views.view(self.w,self.rev)
        if self.chart is None:
            options=[n for n in self.book.focusable if self.book.items[n]["metaclass"]=="StateDefinition"]
            if options:
                self.focus=options[0]
                self.view=cards("行为模型",[self.book.caption(i) for i in options],note="可以直接描述要回放的事件")
            else:
                self.view=scene("工程资料",note="原件保持只读，建模结果保存到独立草稿")
            return
        scope=scope if scope is not None else self.book.home
        self.scope,self.facet=scope,facet
        if focus:
            self.focus=focus
        if self.open_graph() and not self.job and not (
                self.demo and self.config.get("folder") in ("instrument","comparison")):
            from ..atlas.desk import Desk
            from ..atlas.state import Focus
            from ..atlas.graph import Graph
            self.desk=Desk(self)
            self.desk.g=g=Graph(self)
            if focus in g.ports or focus in g.nodes and (facet!="structure" or not g.children_of(focus)):
                from ..atlas.explore import point_key
                from dataclasses import replace
                state=replace(point_key(g,focus,near=True),facet=facet)
            else:
                state=Focus("generic",scope=scope if scope in g.nodes else "",facet=facet)
            self.desk.show(state,remember=False)
            return
        limit=(10 if self.small else 18) if full else self.limit
        self.view=self.book.project(self.chart,scope,facet,limit=limit,offset=offset,focus=focus)
        self.overview_anchor=(offset,focus)
        self.paging=("overview",offset,len(self.view["nodes"])+self.view["omitted"])
        self.view["expanded"]=full

    def welcome(self):
        response=self._welcome()
        if not self.live and self.launch and self.lib and not self.pending and not self.scan:
            from .restart import offered
            if offered(self):
                return self.say("上次有一项本地调查按你的要求暂停了。可以说“继续上次调查”或“放弃上次调查”。")
        return response

    def _welcome(self):
        start=self.entry if not self.lib or self.key==self.lib.default else None
        if self.entry and self.entry.get("atlas") and not self.job and (
                (start and start.get("kind")=="board") or
                (self.demo and self.config.get("folder") in ("instrument","comparison")) or
                self.open_graph()):
            from ..atlas.desk import Desk
            self.desk=Desk(self)
            return self.desk.open()
        if start and start.get("kind")=="board":
            from .board import Board
            self.pcb=Board(self,start["design"])
            return self.pcb.home()
        if self.lib and self.book.layout_ids and not self.book.parts and not self.job:
            from .designs import stored
            return stored(self)
        self.overview()
        if self.job:
            return self.say("本工程还有未完成的调查。可以让我继续或改变目标。")
        if not self.book.parts:
            if self.demo and self.config["folder"]=="register" and not self.state["bindings"]:
                return self.say("这里有设备、接线和额定参数等资料，还没有整机模型。你可以直接让我从资料建立工程。")
            if self.view["nodes"]:
                return self.say("这里可以回放事件、调查异常或从流程文档建立状态机。想先看哪一步？")
            if self.state["bindings"]:
                return self.say(f"已载入 {len(self.state['bindings'])} 份资料。可以直接告诉我要核对的对象或建立整机拓扑。")
            return self.say("已连接你选定的资料目录。你可以让我从这些资料建立工程，或先查有哪些文件。")
        if len(self.state.get("assemblies",{}))>1 and not self.active_group:
            from . import scopes
            return scopes.start(self,scopes.generated(self),"open",reason="有多组独立的整机。想看哪个版本、构型或工况？")
        hidden=self.view["omitted"]
        n=sum(e["role"] in ("connection","interface","flow") for e in self.chart["links"])
        if not n:
            return self.say("工程中没有已确认的连接。我可以继续向下查看端口或回查设计资料。")
        hint=("先看最相关的一组，其余 "+str(hidden)+" 项按需展开。" if hidden else "")
        if self.demo and self.config["folder"]=="instrument":
            hint+="例如，问我从传感器到记录器经过哪里。"
        else:
            hint+="你想先查哪两个对象的联系？"
        assemblies=self.state.get("assemblies",{})
        if len(assemblies)==1 and self.book.home:
            root=self.book.items[self.book.home]
            record=next(iter(assemblies.values()))
            if record["file"]==root["file"] and record["scope"]["system"]==root["name"]:
                return self.say(f"整机下有 {len(self.book.parts)-1} 个部件，{n} 条模型关系。"+hint)
        return self.say(f"工程共 {len(self.book.parts)} 个部件，{n} 条模型关系。"+hint)

    def project_names(self):
        if self.lib:
            for k,p in self.lib.projects.items():
                aliases=[p["name"]]
                if self.demo:
                    aliases+=EXAMPLE_TERMS.get(p["folder"],[])
                yield k,aliases

    def projects(self):
        rows=[node(k,aliases[0],"当前工程" if k==self.key else "") for k,aliases in self.project_names()]
        if not rows:
            return self.say("当前只打开了这一份工程。")
        self.view=cards("已授权工程",rows,limit=self.limit)
        self.menu=rows
        self.paging=("menu",0,len(rows))
        return self.say("说出想查看的工程名称就能切换。各工程的调查和修改独立保留。")

    def offer_rows(self,title,rows,note=""):
        self.view=cards(title,rows,note=note,limit=self.limit)
        self.paging=None
        self.steps=[]
        self.study=None
        if self.pending:
            self.pending.update(title=title,rows=rows,note=note,offset=0)

    def after_import(self,build=False):
        from ..assembly import choices
        result=choices(self.w,self.rev)
        scopes=result["choices"]
        self.overview()
        n=len(self.state["bindings"])
        if build and not scopes and any(b.get("inboxPath",[])[-1:]==["对象.json"]
                                       for b in self.state["bindings"].values()):
            self.task="A4"
            return mutations.propose(self,dict(kind="project"))
        if build and scopes:
            self.task="A4"
            return workers.submit(self,(build if isinstance(build,str) else "")+"，建立整机拓扑",self.book.default)
        if len(scopes)>1:
            from .scopes import start
            return start(self,scopes,"browse",reason=f"已接收 {n} 份资料，共 {len(scopes)} 组。可以逐组核对或指定范围建模。",unknown=result["unknown"])
        if scopes:
            self.view=cards("资料已附加",[node(x["key"],x["title"],f"{x['equipment']} 台设备 · {x['connection']} 行接线 · {x['parameter']} 行参数")
                       for x in scopes],limit=self.limit)
            return self.say(f"已接收 {n} 份资料。"+("可以继续建立整机拓扑。" if len(scopes)==1 else "请指定要建模的版本、构型或工况。"))
        return self.say(f"已接收 {n} 份可读取的资料，原件未修改。可以让我查找资料或核对已有工程结构。")

    def approve_special(self,proposal):
        if proposal["service"]=="version":
            return self.versions.approve(proposal)
        raise Problem("dialog.expired","invalid proposal")

    def error(self,err):
        self.discard()
        if self.view.get("taskNote"):
            self.view=scene("本地目标需要重新核对",note="旧目标已停用")
        if self.view.get("previewProgress"):
            self.view=scene("核对已停止",note=ERRORS.get(err.code,"未完成本次核对。"))
        self.review=self.choice=self.wire=self.sources=self.gaps=self.scope_menu=None
        self.material=self.handbook=self.design_request=self.table_request=None
        self.auto_build=False
        self.candidates=[]
        self.waiting=False
        if self.scan:
            self.scan.cancel()
        self.scan=None
        if self.desk and (self.desk.proposal or err.code in ("source.stale","edit.conflict","investigation.stale","source.locator")):
            self.desk=None
            self.view=scene("需要复核",note="旧结果已停用")
        if err.code in ("issue.snapshot","issue.archive","issue.stale","issue.unknown","issue.unlisted","release.stale","variant.point","variant.page","pair.stale","pair.target","pair.proof","terminal.placement","terminal.proof","placement.snapshot","placement.format","placement.target",
                        "network.changed","network.stale","network.evidence","model_board.evidence","layout.stale",
                        "finder.mismatch","finder.source","view.unverified","view.duplicate","view.scope","view.member","view.conflict",
                        "correspondence.stale","correspondence.binding",
                        "source.stale","edit.conflict","investigation.stale","source.locator","schedule.snapshot","schedule.changed","manual.snapshot","manual.stale","manual.selection",
                        "library.io","library.source","library.path","library.unavailable","folder.replaced","folder.disabled","source.format_changed",
                        "source.size","source.block_integrity","folder.path","folder.link"):
            self.proofs=[]
            self.steps=[]
            self.study=self.grid_scope=self.comparison_rows=None
            self.board_pair=self.layout_search=self.placement=self.placement_reader=self.placement_citations=None
            self.original=""
            self.history=[]
            if self.pcb:
                self.pcb.history=[]
                self.pcb.from_search=self.pcb.from_placement=None
                if self.pcb.from_board_pair or self.pcb.from_port:
                    self.design_port=self.last_design=None
                    self.pcb=None
            if self.pcb:
                self.pcb.part=self.pcb.net_id=None
            self.view=scene("需要复核",note="旧结果已停用")
        return self.say(ERRORS.get(err.code,"工程检查未完成，未把未知状态当成成功。请补充具体对象或换一种说法。"))

    def run(self,kind,q):
        from .turns import clarify, respond
        try:
            if kind=="open":
                initial=self.welcome()
                if self.live:
                    if self.live.service.provider.identity=="simulation":
                        from ..agent.handoff import status
                        available=status(self.lib,self.key,self.w,self.rev,self.active_group)=="available"
                        return self.say("本机验收 · 按预设步骤调用工程工具，未接入实时模型。"
                                        +("有目标可续查。" if available else ""))
                    # Keep the initial graph, never echo a saved goal or speak for the provider.
                    return self.say("")
                return initial
            self.current()
            if self.live:
                reply=self.live.turn(self,kind,q)
                if reply is not None:
                    return reply
            # Reports are never service tickets. Handle them before the graph,
            # investigation and approval grammars can interpret an example as an order.
            if kind=="say":
                from . import experience
                self.turns+=1
                if reply:=experience.turn(self,q):
                    return reply
                from . import layout
                if reply:=layout.turn(self,q):
                    return reply
            # Help is independent of the selected model item, pending question or preview.
            if kind=="say" and intent.is_help(q):
                return clarify(self)
            if self.scan:
                from .previews import check
                return check(self,q)
            if kind=="poll":
                return workers.progress(self) if self.waiting else self.payload()
            from .restart import turn as deferred_turn
            if reply:=deferred_turn(self,q):
                return reply
            result=None
            atlas=bool(self.entry and self.entry.get("atlas"))
            if atlas and not self.waiting and not self.job:
                if (q.strip() in ("重新打开图面","重新载入视图","回到图面","返回图面") or (
                    self.open_graph() and not self.scope_menu and self.view.get("kind")!="atlas" and
                    q.strip() in ("工程拓扑","整机总图","整机拓扑","回到整机","显示整机拓扑","显示工程拓扑","回到总图","打开整机总图"))) and not self.pending:
                    reader=self.placement_reader
                    base=self.rev
                    self.refresh()
                    if (reader is not None and reader.lib is self.lib and reader.key==self.key and
                            self.rev==base):
                        # Only a return within this session can take this path.
                        # Project switches, edits and stale-source recovery still start clean.
                        self.placement_reader=reader.navigation_reader(base)
                    return self.welcome()
                if self.desk and self.view.get("kind")=="atlas":
                    result=self.desk.send(q)
                    if not result and self.desk.is_board:
                        if self.desk.start.get("network"):
                            return self.say("当前会话限定在所选网络内。请直接核对该网络上的器件或接点。")
                        from .board import Board
                        self.pcb=Board(self,self.desk.start["design"])
                        self.pcb.parent_desk=self.desk
            if result is None:
                result=respond(self,q)
            self.current()
            return result
        except Problem as err:
            return self.error(err)
        except OSError:
            return self.error(Problem("library.io","unavailable"))


class Hub:
    """The public page can send text, never model IDs, file paths, worker replies or approval tickets."""
    def __init__(self,home,library,runner,trial,entry=None,*,agent=None):
        self.agent=agent
        self.params=home,library,runner,trial
        self.entry=entry or (trial.entry if trial else None)
        self.sessions=OrderedDict()
        self.launch=time.time()
        self.primary=None
        self.guard=threading.Lock()

    def close(self):
        with self.guard:
            sessions=list(self.sessions.values())
            self.sessions.clear()
        for d in sessions:
            with d.guard:
                d.close()
        if self.agent:
            self.agent.close()

    def request(self,args):
        now=time.monotonic()
        kind=args.get("action")
        fields={"op","action","session"}
        required=fields|({"small"} if kind=="open" else {"serial","text"} if kind=="say" else {"serial"})
        if kind=="navigate":
            required=fields|{"serial","gesture","target","revision"}
            require(args.get("gesture") in ("pick","open","source","view") and
                    type(args.get("target")) is str and 1<=len(args["target"])<=256 and
                    type(args.get("revision")) is int,"dialog.request","diagram gesture")
        require(kind in ("open","poll","say","navigate") and args.get("op")=="dialogue"
                and required<=set(args)<=required|{"small"} and type(args.get("small",False)) is bool,
                "dialog.request","invalid conversation or navigation fields")
        sid=args["session"]
        require(type(sid) is str and re.fullmatch("[a-f0-9]{32}",sid),"dialog.session","browser session")
        q=args.get("text","")
        require(type(q) is str and len(q)<=1400 and (kind!="say" or q.strip()) and
                all(c in "\r\n\t" or ord(c)>=32 for c in q),"dialog.text","text required")
        with self.guard:
            if kind=="open":
                require(type(args["small"]) is bool,"dialog.request","viewport")
                for key,d in list(self.sessions.items()):
                    if d.touched+3600<now and not d.guard.locked():
                        d.close()
                        del self.sessions[key]
                require(len(self.sessions)<12 or sid in self.sessions,"dialog.busy","too many workbenches")
                if sid not in self.sessions:
                    if self.primary is None:
                        self.primary=sid
                    live=None
                    if self.agent:
                        from ..agent.session import Session
                        live=Session(self.agent)
                    self.sessions[sid]=Dialog(*self.params,sid,args["small"],self.entry,live=live,
                                              launch=self.launch if self.primary==sid else None)
            require(sid in self.sessions,"dialog.session","reopen this workbench")
            d=self.sessions[sid]
        with d.guard:
            if kind=="open" and d.serial:
                # Refresh does not reapprove a pending offer or replay an edit.
                d.observation=None
                interrupted=bool(d.live and (d.live.job or d.live.paused or d.scan or d.paused_preview))
                if d.live:
                    d.live.interrupt_for_reload(d)
                    if d.scan:
                        d.scan.cancel()
                        d.scan=None
                    d.paused_preview=None
                previous=bool(d.pending or d.flow_input)
                d.discard()
                d.candidates=[]
                clarification=bool(d.scope_menu)
                d.scope_menu=None
                d.small=d.viewport_small=args["small"]
                d.serial+=1
                try:
                    d.current()
                    if d.gaps:
                        from .gaps import Gaps
                        if isinstance(d.gaps,Gaps):
                            d.gaps.check_parent()
                    if d.view.get("matingReview"):
                        from .board_pairs import verify
                        verify(d,d.board_pair)
                    if d.view.get("layoutChoice"):
                        from .layout_search import verify
                        verify(d,d.layout_search)
                    if d.pcb and (d.pcb.from_search or d.pcb.from_board_pair or d.pcb.from_port):
                        d.pcb.check()
                    if d.view.get("segmentReview") and d.pcb:
                        from .net_review import verify
                        verify(d.pcb)
                    if d.view.get("placementReview"):
                        from .placements import verify
                        verify(d,d.placement)
                    if d.view.get("frameReview"):
                        from .frame_review import verify
                        verify(d,d.view)
                    if d.view.get("manualReview") and not d.view["manualReview"].get("draft"):
                        from .handbook import _verify
                        _verify(d,d.handbook)
                    if d.view.get("registerReview"):
                        from .registers import verify
                        verify(d,d.comparison_rows)
                    if d.view.get("gridReview"):
                        from .grids import restore
                        restore(d,d.grid_scope)
                except Problem as e:
                    return d.error(e)
                except OSError:
                    return d.error(Problem("library.io","unavailable"))
                if interrupted:
                    if d.live.paused:
                        return d.say("已停止旧请求。可以说继续，按原目标重新核对，或直接提出新目标。")
                    return d.say("重新载入后已停止之前的实时调查，没有重放请求。")
                if d.desk and d.desk.proposal:
                    d.desk.proposal=None
                    d.welcome()
                    return d.say("已重新载入，预览已取消。没有重复执行任何修改。")
                if clarification:
                    d.review=None
                    d.overview()
                    return d.say("已重新载入，未确定的范围已清除。可以重新指定适用范围。")
                if d.review and d.review.get("job",{}).get("kind")=="query_rules":
                    return d.payload()
                if previous or d.review:
                    d.review=None
                    d.overview()
                    return d.say("已重新载入，未确认的提议已取消。可以重新提出修改。")
                return d.payload()
            if kind!="open":
                require(type(args["serial"]) is int and args["serial"]==d.serial,"dialog.sequence","stale turn")
                # Existing indexed pages keep their original geometry. New views
                # may opt into the current viewport and preserve their own cursor.
                d.viewport_small=args.get("small",d.viewport_small)
            d.serial+=1
            d.touched=now
            if kind=="navigate":
                from .direct import navigate
                return navigate(d,args["gesture"],args["target"],args["revision"])
            if not d.live:
                return d.run(kind,q.strip())
            from ..agent.mission import after
            captured=d.live.offer.capture(d,kind,q.strip()) if d.live.offer else None
            return after(d.live,d,d.run(kind,q.strip()),captured)
