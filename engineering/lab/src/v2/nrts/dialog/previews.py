"""Host-only previews run off the dialogue thread. They cannot approve or write a draft."""
from concurrent.futures import CancelledError
import re
import secrets
import threading

from ..kernel import Problem,require
from .scenes import cards,node

READ_CHECKS=("disagreements","network_sets","passages","board_audit","board_pair","layout_find","register_review")
LABELS={"first_build":"核对原件与整机草稿","first_records":"核对目录、正式记录与引用","model_seed":"核对原件并编译原生模型","model_refresh":"比对原件与草稿，复核依赖和约束","disagreements":"按原件、对象、版本和工况调查分歧","network_sets":"复查这张版图上的网络与全部端点","passages":"查证器件内部通路","board_audit":"逐端核对配接与设计依据","board_pair":"核对接线表和两端原件","layout_find":"在设计文件中定位位号","register_review":"交叉核对设备和接线资料","directory":"核对工程目录","assembly":"编译整机结构","project":"核对正式工程",
        "edit":"检查变更影响","undo_edit":"验证撤销范围","refresh":"复查资料影响","revalidate_layout":"逐项重查设计依据",
        "procedure":"核对行为和迁移","reconcile":"核验工况资料","matched_layout":"核对物料表与版图",
        "network_undo":"核对前一版网络与证据",
        "network":"复查原件上的全部端点并编译局部模型",
        "handbook":"复读原件并编译手册声明","retag":"重新核对版图和物料依据","layout":"核对设计拓扑"}


# Full messages only. Do not turn a quote, a question, or a negative into a stop.
CONTROL=re.compile(r"(?:请|帮我|麻烦|现在|马上|立即|先|我要|赶快|暂时|还是)*"
                   r"(暂停|等一下|先等|稍后|等等|先停|取消|停下|终止|叫停|停止|停掉|放弃|算了|别查了?|别再查了?|"
                   r"不要再查了?|不用再查了?|不用查了?|不做了?|不要了|不用了)"
                   r"(?:这次|当前|这个|本次|刚才的|正在进行的)?"
                   r"(?:扫描|目录扫描|资料扫描|扫描任务|调查任务|任务|操作|调查|导入|预览|核对|建模|工作|请求)?"
                   r"(?:一下|吧|了)?[。！!]?")


def control(text):
    m=CONTROL.fullmatch(re.sub("[ \t　]+","",text.strip()))
    if m:
        return "pause" if m[1] in ("暂停","等一下","先等","稍后","等等","先停") else "cancel"


class Preview:
    def __init__(self,d,job):
        self.job=dict(job)
        self.build=d.auto_build
        self.key,self.lib=d.key,d.lib
        self.id=secrets.token_hex(16)
        self.directory=self.job["kind"] in ("directory","first_build","first_records")
        if self.job["kind"] in ("network_sets","passages","board_audit","board_pair","layout_find"):
            from .placements import _reader
            self.finder=_reader(d)
        self.name="核对版图中的多器件同网" if job.get("inventory") else LABELS.get(job["kind"],"核对这份提议")
        self.cancelled=threading.Event()
        self.progress=(0,0)
        self.future=None
        self.begin(d)

    def begin(self,d):
        """Wait for our own cancelled scan to drain. Do not occupy a worker while waiting."""
        if self.future is not None or self.cancelled.is_set():
            return
        if self.directory:
            d.directory_slots={k:v for k,v in d.directory_slots.items() if not v.future.done()}
            prior=d.directory_slots.get(self.key)
            if prior:
                require(prior.cancelled.is_set(),"folder.busy","active scan for this session")
                # Cancellation can precede registration in the library. Revoke
                # the same scan key on the next poll, never another window's.
                prior.cancel()
                return
        self.future=d.runner.pool.submit(self._request)
        if self.directory:
            d.directory_slots[self.key]=self
        self.future.add_done_callback(self._release_if_cancelled)

    def _request(self):
        require(not self.cancelled.is_set(),"folder.cancelled","revoked")
        def progress(done,total):
            self.progress=(done,total)
        if self.job["kind"]=="network_sets":
            from .network_sets import run
            return run(self.finder,self.lib.workspace(self.key),self.job,self.cancelled,progress)
        if self.job["kind"]=="passages":
            from ..passages import inspect
            return inspect(self.finder,self.lib.workspace(self.key),self.job["base"],**self.job["request"],
                           cancelled=self.cancelled,progress=progress)
        if self.job["kind"]=="board_audit":
            from .pair_audit import run
            return run(self.finder,self.lib.workspace(self.key),self.job,self.cancelled,progress)
        if self.job["kind"]=="board_pair":
            from .board_route import run
            return run(self.finder,self.lib.workspace(self.key),self.job,cancelled=self.cancelled,progress=progress)
        if self.job["kind"]=="layout_find":
            from .layout_search import run
            return run(self.finder,self.lib.workspace(self.key),self.job,self.cancelled,progress)
        if self.job["kind"]=="disagreements":
            from ..disagreements import scan
            return scan(self.lib.issue_reader(self.key),self.lib.workspace(self.key),self.job["base"],
                        cancelled=self.cancelled,progress=progress)
        if self.job["kind"]=="register_review":
            from ..register_review import scan
            return scan(self.lib.workspace(self.key),self.job["base"],lib=self.lib,key=self.key,
                        cancelled=self.cancelled,progress=progress)
        args=dict(self.job,scan=self.id) if self.directory else self.job
        return self.lib.request(self.key,"library_preview",args)

    def _release_if_cancelled(self,future):
        if not self.cancelled.is_set() or future.cancelled() or future.exception() is not None:
            return
        ticket=future.result().get("ticket")
        if ticket:
            with self.lib.lock:
                self.lib.tickets.pop(ticket,None)

    def cancel(self):
        self.cancelled.set()
        if self.future is None:
            return
        if self.directory:
            try:
                self.lib.request(self.key,"library_cancel",dict(scan=self.id))
            except Problem as err:
                if err.code!="folder.unknown":
                    raise
        self.future.cancel()
        if self.future.done():
            self._release_if_cancelled(self.future)

    def status(self,d):
        if self.future is None:
            d.view=cards(self.name,[node("status","等待上次扫描结束","尚未写入")])
            return d.say("上次扫描已取消，正在收尾。稍后会自动开始本次核对，随时可以叫停。")
        text="正在"+self.name+"。"
        if self.job.get("prior") and self.job["kind"]=="register_review":
            text+="此前提议已撤下，查完可说“返回预览”。"
        counter=""
        if self.job["kind"] in READ_CHECKS:
            done,total=self.progress
            if total:
                unit="步" if self.job["kind"]=="network_sets" else "项" if self.job["kind"] in ("passages","board_audit","board_pair") else "份"
                counter=f"已核对 {done} / {total} {unit}"
                text+=counter+"。"
        if self.directory:
            try:
                r=self.lib.request(self.key,"library_progress",dict(scan=self.id))
                if r["total"]:
                    counter=f"已核对 {r['done']} / {r['total']} 份"
                    text+=counter+"。"
            except Problem as err:
                if err.code!="folder.unknown":
                    raise
        d.view=cards(self.name,[node("status",counter or "正在检查","尚未写入")])
        d.view["previewProgress"]=True
        return d.say(text+"可以随时叫停。")


def start(d,job):
    require(not d.scan,"folder.busy","preview already in progress")
    if not d.runner:
        if job["kind"]=="network_sets":
            from .network_sets import present,run
            from .placements import _reader
            return present(d,job,run(_reader(d),d.w,job))
        if job["kind"]=="passages":
            from ..passages import inspect
            from .passage_review import present
            from .placements import _reader
            return present(d,job,inspect(_reader(d),d.w,job["base"],**job["request"]))
        if job["kind"]=="board_audit":
            from .pair_audit import present,run
            from .placements import _reader
            return present(d,job,run(_reader(d),d.w,job))
        if job["kind"]=="board_pair":
            from .board_route import run
            from .board_pairs import present
            from .placements import _reader
            return present(d,job,run(_reader(d),d.w,job))
        if job["kind"]=="layout_find":
            from .layout_search import run,present
            from .placements import _reader
            return present(d,job,run(_reader(d),d.w,job))
        if job["kind"]=="disagreements":
            from ..disagreements import scan
            from .disagreements import present
            return present(d,job,scan(d.lib.issue_reader(d.key),d.w,d.rev))
        if job["kind"]=="register_review":
            from ..register_review import scan
            from .registers import present
            return present(d,job,scan(d.w,d.rev,lib=d.lib,key=d.key))
        from .mutations import offer
        return offer(d,job,d.lib.request(d.key,"library_preview",job))
    d.review=None
    d.candidates=[]
    d.paused_preview=None
    d.scan=Preview(d,job)
    return d.scan.status(d)


def check(d,q=""):
    scan=d.scan
    require(scan and scan.key==d.key and scan.job["base"]==d.rev,"edit.conflict",d.rev)
    action=control(q)
    if action:
        scan.cancel()
        d.scan=None
        d.auto_build=False
        d.overview()
        label="核对" if scan.job["kind"] in READ_CHECKS else "预览"
        if action=="pause":
            d.paused_preview=(scan.job,scan.build)
            return d.say("已暂停"+label+"，未写入。继续时会重新核对原件。")
        return d.say("已取消"+label+"。未写入，迟到的结果也不会生效。")
    scan.begin(d)
    if scan.future is not None and scan.future.done():
        if scan.directory and d.directory_slots.get(d.key) is scan:
            del d.directory_slots[d.key]
        from .mutations import offer
        d.scan=None
        try:
            r=scan.future.result()
        except CancelledError as error:
            raise Problem("folder.cancelled","revoked") from error
        try:
            d.current()
            if scan.job["kind"]=="network_sets":
                from .network_sets import present
                return present(d,scan.job,r)
            if scan.job["kind"]=="passages":
                from .passage_review import present
                return present(d,scan.job,r)
            if scan.job["kind"]=="board_audit":
                from .pair_audit import present
                return present(d,scan.job,r)
            if scan.job["kind"]=="board_pair":
                from .board_pairs import present
                return present(d,scan.job,r)
            if scan.job["kind"]=="layout_find":
                from .layout_search import present
                return present(d,scan.job,r)
            if scan.job["kind"]=="disagreements":
                from .disagreements import present
                return present(d,scan.job,r)
            if scan.job["kind"]=="register_review":
                from .registers import present
                return present(d,scan.job,r)
            return offer(d,scan.job,r)
        except Exception:
            scan.cancel()
            raise
    return scan.status(d)
