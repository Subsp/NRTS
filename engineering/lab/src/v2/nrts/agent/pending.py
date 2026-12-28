"""Read a host review without giving the worker an approval, operation payload or source text."""
import time
from typing import Literal

from ..dialog import mutations
from ..kernel import digest, packed, require
from .contract import result, tool


# Use an explicit vocabulary. Never forward arbitrary keys of a parsed document.
FIGURES="""
    objects ports components nets networks pads connections padsWithoutNet links citations
    skippedSketches rechecked quarantined unresolved enrichedEquipment invalidated issues records
    changed removed added updated resolves parsedIssues remaining total satisfied violated
    undecided not_applicable errors warnings direct dependent matched unknown missing
    conflicts claims transitions states values actions choices terminals memberships affected
    citationCount revision sourceCount graphChanges stable unsupported skipped failures
    attached ready duplicate existing unchanged unreadable failed blocked rejected
    replaced retained converged ruleCountBefore ruleCountAfter requiresReview indexChanges
    fileCount modelSourceCount uncheckedLiterals citationsAdded citationsRemoved
""".split()
TABLES="units files editable removed changedEnds effects witnesses graph parameterChanges connectionChanges".split()
FLAGS="partial eligible emptyUnit concurrent unchanged complete".split()


def figures(record):
    if not isinstance(record,dict):
        return {}
    amounts={k:record[k] for k in FIGURES if type(record.get(k)) is int}
    amounts.update({k:len(record[k]) for k in TABLES if type(record.get(k)) in (dict,list,tuple,set)})
    amounts.update({k:record[k] for k in FLAGS if type(record.get(k)) is bool})
    return amounts


def valid(d,p):
    if not p or p.get("base")!=d.rev or p.get("key")!=d.key or time.monotonic()-p["created"]>600:
        return False
    token=p.get("ticket")
    with d.lib.lock:
        if p["service"]=="library":
            fresh=d.lib.tickets.get(token)
            return bool(fresh and fresh[0]==d.key and fresh[1]>time.monotonic() and
                        all(fresh[2].get(k)==v for k,v in p["job"].items()))
        if p["service"]=="version":
            fresh=d.lib.reviews.get(token)
            return bool(fresh and fresh["key"]==d.key and fresh["base"]==d.rev
                        and fresh["client"]==d.channel and fresh["action"]==p["operation"]
                        and fresh["expiry"]>time.monotonic())
    return False


def describe(d):
    p=d.pending
    require(valid(d,p),"dialog.expired","old review")
    op=mutations.operation(p)
    review=d.review or {}
    # Retain counts bound to THIS ticket only. Other views might have their own review.
    r=review.get("result") or {}
    if op=="publish" and p["service"]=="version":
        r=getattr(d,'version_detail',None) or {}
    if r.get("ticket")!=p["ticket"]:
        r={}
    checks=r.get("checks") or {}
    info=dict(operation=op,base=d.rev,committed=False,scope="version" if p["service"]=="version" else "draft",
              frozenPreview=True,approval="human_only",counts=figures(r))
    if p.get("service")=="library":
        info["continuesAfterConfirmation"]=bool(d.live and d.live.offer and d.live.offer.matches(d) and d.live.offer.follow)
    for k,data in (("scan",r.get("counts")),("impact",r.get("impact")),("mating",r.get("matingImpact")),
                   ("checks",checks),("verification",checks.get("verification") if isinstance(checks,dict) else None),
                   ("register",r.get("registerDelta")),("schedule",r.get("schedule"))):
        if values:=figures(data):
            info[k]=values
    evidence=r.get("evidence")
    count=evidence.get("reproducedFormalFields") if isinstance(evidence,dict) else None
    if op in ("edit","undo_edit") and type(count) is int and count>0:
        info.update(reproducedFormalFields=count,citationsInherited=False,rewritesSource=False)
    info["unseenChanges"]=max(0,len(review["editRows"])-len(review["presented"])) if "editRows" in review else 0
    for name in ("flowReview","manualReview"):
        count=d.view.get(name,{}).get("unseen")
        if type(count) is int:
            info["unseenChanges"]+=count
    if window:=mutations.review_window(d):
        info["window"]=window
        unseen=window["total"]-len(p.get("shownRows",range(window["visible"])))
        if window.get("unit")=="behavior_group":
            info.update(unseenGroups=window["total"]-len(review["shown"]),changeCount=len(review["delta"]))
            info.pop("unseenChanges",None)
        elif window.get("unit")=="topology_group":
            info.pop("unseenChanges",None)
            info["unseenGroups"]=unseen
        else:
            info["unseenChanges"]=unseen
    return info


def seal(d):
    # Host identity and expiration are checked separately. The seal is never a bearer token.
    info=describe(d)
    rows=d.pending.get("rows") if "window" in info else None
    groups=[d.pending.get(k) for k in ("planSummary","planPages","shownRows")]
    return digest(packed([d.channel,d.rev,d.active_group,d.pending.get("job"),info,rows,groups]).encode())


class PendingTools:
    def setup_pending(self,d):
        self.pending_info=self.pending_seal=None
        if d.pending and d.pending.get("service") in ("library","version"):
            self.pending_info=describe(d)
            self.pending_seal=seal(d)
            job=d.pending.get("job",{})
            if self.pending_info["operation"]=="publish" and self.state.get("modelSeed"):
                self.pin_units(self.state["modelSeed"]["units"])
            if job.get("kind") in ("model_seed","model_refresh"):
                reviewed=d.review["result"].get("units")
                require(reviewed,"dialog.expired","missing unit fingerprints")
                self.pin_units(reviewed)
            if job.get("kind") in ("first_build","first_records"):
                self.observed_directory=job["folder"]
            if self.pending_info.get("reproducedFormalFields"):
                from ..formal_edits import inputs
                for doc,sha in inputs(self.state).items():
                    self.touch(doc,sha)
            doc=job.get("doc")
            if doc and doc in self.documents and self.documents[doc].get("snapshot"):
                sha=self.documents[doc]["sha256"]
                self.pending_info["source"]=self.source_ref(doc,sha)
                self.pending_info["snapshot"]=sha[:12]
                if job["kind"] in ("refresh","revalidate_layout"):
                    new=d.review["result"].get("sha")
                    require(isinstance(new,str) and len(new)==64,"dialog.expired","missing replacement pin")
                    self.bound[doc]=new
                    self.pending_info["replacement"]=new[:12]
                else:
                    self.touch(doc,sha)

    @tool
    def inspect_pending(self,page:Literal["next","previous","first","last","current"]|None=None):
        """查正在等待本人确认的提议。只读原预览范围、数量、直接与间接影响及尚未展示的条数。
        有 window 的提议可指定 page 翻看，next 看随后一组，last 看末组。topology_group 表示按拓扑预览组计，
        behavior_group 为流程预览，first 是首张图及初始差异，next 继续核对。无需向模型发送原文或手工修改的名称。
        limited 为真时只预生成前若干组。确认范围仍为全部资料与完整结构。
        选其回执 display 才显示。确认范围仍为全部。未提供的字段代表未报告。预览不等于已写入，
        不代表外部文件未变。编辑明细可再用 inspect_proposal。"""
        require(self.pending_info,"agent.no_proposal","no pending preview")
        if page is None:
            return result(self.pending_info)
        window=self.pending_info.get("window")
        require(window,"agent.offset","no paged review")
        pos,limit,total=(window[k] for k in ("offset","limit","total"))
        pos={"next":pos+limit,"previous":pos-limit,"first":0,
             "last":((total-1)//limit)*limit,"current":pos}[page]
        require(0<=pos<total,"agent.offset","no more changes")
        target=dict(window,offset=pos,visible=min(total-pos,limit),remaining=max(0,total-pos-limit))
        return result(dict(self.pending_info,requestedWindow=target),"pending_page",offset=pos)


def permitted(project):
    if project.editing:
        return {"project_status","objects","definitions","inspect_pending","inspect_proposal",
                "prepare_revision","model_check","native_declaration","model_facets"}
    from .reviews import READS
    # Reading a proof cannot replace or mark pages of an approval as seen.
    return (READS-{"navigate","show_model"})|{"inspect_pending","model_sources","model_source_difference","version_status"}
