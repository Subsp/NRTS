"""Speak to the existing host version service; never pass a user command to Git."""
import re
import time
from ..kernel import Problem,require
from .scenes import node,cards,compact
from .analysis import unit


def display(v):
    if not v:
        return "未知"
    return unit(v["value"]+(" ["+v["unit"]+"]" if v.get("unit") else ""))


def revision_numbers(q):
    from .turns import number
    return [number(x) for x in re.findall(r"(?:修订(?:号)?\s*|版本\s*|第\s*)([\d零一二三四五六七八九十两]+)(?:\s*(?:版|次修订|次))?",q)]


SAVE_ACTION=r"保存(?:当前|本次|现有|这份|这次)?(?:的)?版本"


LOCAL_VALUE=r"(?:保留|选用|采用|选)(?:当前|原方案|本地|原值|当前值)(?:的值|值)?"
INCOMING_VALUE=r"(?:使用|选用|采用|保留|选|用)(?:传入|新方案|对方|提议)(?:的值|值|方案|方案的值|的修改)?"
NAMED_VALUE=r"(?:使用|选用|采用|保留|选|用)(?:方案(.+?)|(.+?)方案)(?:的值|值|的修改)?"


class Versions:
    def __init__(self,d):
        self.d=d
        self.decision=None

    def request(self,action,**data):
        d=self.d
        require(d.lib and d.config.get("versions"),"access.release","disabled")
        return d.lib.request(d.key,"library_versions",dict(base=d.rev,action=action,client=d.channel,**data))

    def recognizes(self,q):
        # “采用某端口类型” is part of an engineering declaration, even inside
        # an alternative. Only complete choice utterances resolve a conflict.
        return bool(re.search(r"方案|版本|合并|合入|对比|保存|恢复|差异|原版",q) or
                    self.decision and (re.fullmatch(LOCAL_VALUE,q) or re.fullmatch(INCOMING_VALUE,q)))

    def ask(self,action,r,text,title,rows,note=""):
        d=self.d
        require("ticket" in r,"library.expired","fresh review required")
        d.review=None
        d.candidates=[]
        d.pending=dict(key=d.key,base=d.rev,service="version",operation=action,ticket=r["ticket"],
                       created=time.monotonic())
        d.offer_rows(title,rows,note)
        return d.say(text+"是否确认？")

    def approve(self,job):
        d=self.d
        op=job["operation"]
        r=self.request(op,ticket=job["ticket"])
        if d.live:
            d.live.reset()
        if op=="fork":
            d.connect(r["project"])
            d.overview()
            d.alternative=True
            d.task="I2"
            return d.say("已进入独立方案“"+r["name"]+"”。对这份草稿的编辑不会覆盖原版。")
        if op in ("recover","recover_bound"):
            origin=d.key
            d.connect(r["project"])
            d.recovery_origin=origin
            d.overview()
            d.task="I4"
            if op=="recover_bound":
                return d.say(f"已在只读副本恢复修订 {r['revision']}，含 {r['documents']} 份资料快照和 {r['citationCount']} 条引用。原草稿未变。回查时仍会核对原件。")
            return d.say(f"已在只读副本恢复修订 {r['revision']}。原方案未改动。原件留在原库，审计核对了 {r['citationCount']} 条引用。")
        if op=="merge":
            d.refresh()
            d.overview()
            d.alternative=True
            d.task="I4"
            return d.say(f"已合入当前草稿，形成修订 {r['revision']}，未自动发布。可以撤销本次变更。")
        d.task="I1"
        d.review=None
        d.alternative=True
        d.overview()
        return d.say(f"已在本机保存版本，修订 {r['revision']}，提交标识 {r['commit'][:10]}。未同步外部仓库。")

    def changes(self):
        d=self.d
        d.task="I1"
        try:
            r=self.request("review")
        except Problem as error:
            if error.code!="release.unresolved":
                raise
            from .gaps import Gaps
            d.discard()
            d.review=d.choice=d.sources=None
            d.gaps=Gaps(d,whole=True)
            d.gaps.home()
            count=len(d.state["issues"])
            visible=d.gaps.total
            msg=f"整份工程还有 {count} 条待查记录，未保存版本。"
            if visible<count:
                msg+=f"当前授权范围可查 {visible} 条。"
            if visible:
                msg+="可以告诉我想查哪一类。"
            return d.say(msg)
        return self.publication(r)

    def publication(self,r):
        d=self.d
        d.task="I1"
        if not r.get("ticket"):
            return d.say("这份草稿与最近保存的版本一致，没有重复写入。")
        changes=r["graph"]
        rows=[node("literal"+str(i),p["path"].split("::")[-1],
                   display(p["before"])+" → "+display(p["after"]),tag="声明值")
              for i,p in enumerate(r["literals"])]
        scope=[]
        if changes:
            scope.append(f"{len(changes)} 项结构声明")
        if rows:
            scope.append(f"{len(rows)} 项直接参数改动")
        if not scope:
            scope.append("文件或引用变化")
        if r["uncheckedLiterals"]:
            scope.append("另有参数不适用直接数值比较")
        for x in changes:
            e=x["after"] or x["before"]
            label="移除" if not x["after"] else "新增" if not x["before"] else "更新"
            rows.append(node(str(len(rows)),e["path"].split("::")[-1],
                             " / ".join(e["path"].split("::")[-3:-1]),tag=label))
        if not rows:
            rows=[node("sources","文件或引用有变化","模型索引未发生变化")]
        d.version_detail=r
        provenance=f"（导入 {r['modelSourceCount']} 份）" if r["modelSourceCount"] else ""
        evidence=f"引用 {r['sourceCount']} 份外部资料" if r["sourceCount"] else "无外部资料引用"
        response=self.ask("publish",r,f"修订 {d.rev} 通过保存检查。{'、'.join(scope)}。"
                          f"本机保存 {r['fileCount']} 份模型文本{provenance}，{evidence}。","版本差异",rows,
                          "保存模型文本及核验清单，不打包外部资料原件和对话")
        d.view["publication"]=dict(revision=d.rev,files=r["fileCount"],imported=r["modelSourceCount"],
                                   sourceCount=r["sourceCount"],citationCount=r["citationCount"],
                                   total=len(rows),verification=r["verification"])
        return response

    def compare(self,q,options):
        d=self.d
        d.task="I3"
        from .version_review import start
        return start(d,q,options)

    def reject_stale(self,r):
        # A conflict may have disappeared while the user was reading it. Even
        # a newly eligible result must not leave a live approval in that case.
        if r.get("ticket"):
            with self.d.lib.lock:
                self.d.lib.reviews.pop(r["ticket"],None)
        raise Problem("release.stale","peer changed during conflict resolution")

    def merge(self,peer,decision=None):
        d=self.d
        d.task="I4"
        latest=self.request("merge_review",peer=peer,choices={})
        choices={}
        if decision and self.decision:
            prior=self.decision
            if any(prior[k]!=latest[k] for k in ("source","revision","ancestor","base","conflicts")):
                self.reject_stale(latest)
            choices=dict(prior["choices"])
            choices[prior["target"]]=decision
        missing=[x for x in latest["conflicts"] if x["id"] not in choices]
        if missing:
            e=missing[0]
            self.decision=dict(latest,target=e["id"],peer=peer,choices=choices)
            d.review=None
            d.candidates=[]
            d.view=cards("合并分歧 · "+e["path"].split("::")[-1],
                       [node(k,n,display(e[k]),tone="warning" if k=="proposed" else "")
                        for k,n in (("base","共同起点"),("current","原方案"),("proposed","传入方案"))])
            d.view["mergeChoice"]=dict(remaining=len(missing),revision=latest["revision"])
            return d.say(f"还有 {len(missing)} 项分歧。原方案为 {display(e['current'])}，传入值为 {display(e['proposed'])}。要保留哪个？")
        self.decision=None
        r=self.request("merge_review",peer=peer,choices=choices) if choices else latest
        if any(r[k]!=latest[k] for k in ("source","revision","ancestor","base")):
            # If a second window updated the peer between the two calls the
            # earlier choice cannot be transferred to the new proposal.
            self.reject_stale(r)
        if "variant.identical" in r["blocked"]:
            d.overview()
            return d.say("已保留原值，没有其他修改可合并。")
        return self.merging(peer,r)

    def merging(self,peer,r):
        from . import edit_review
        d=self.d
        d.task="I4"
        name=d.lib.projects[peer]["name"]
        rows=edit_review.merge_rows(d,r)
        title="合并预览 · "+name
        d.candidates=[]
        if r.get("ticket"):
            self.ask("merge",r,"",title,rows)
        d.review=dict(job=dict(kind="merge",peer=peer),result=r,title=title,
                      editRows=rows,presented=set(),peerName=name)
        return edit_review.display(d)

    def restoring(self,r,bound):
        self.d.task="I4"
        if bound:
            return self.ask("recover_bound",r,
                f"将修订 {r['revision']} 和 {r['documents']} 份本地资料快照恢复为只读副本，不覆盖草稿。",
                "连同依据恢复",[node("model",str(r["elements"])+" 个元素",str(r["citationCount"])+" 条原行引用已审计")],
                "只复制核验过的本地记录，不复制对话和操作授权")
        return self.ask("recover",r,f"将修订 {r['revision']} 恢复为只读模型副本，不覆盖现有草稿。原始资料仍留在原库。"+("也可以要求带依据恢复。" if r["citationCount"] else ""),
                   "恢复预览",[node("model",str(r["elements"])+" 个元素",str(r["citationCount"])+" 条引用已审计")])

    def forking(self,r):
        self.d.task="I2"
        name=r["name"]
        v=r["audit"]
        return self.ask("fork",r,f"将从已保存的修订 {v['revision']} 派生“{name}”。两份草稿将独立保留。",
                        "建立独立方案",[node("model",name,f"{r['elements']} 个元素 · {r['documents']} 份资料快照")])

    def turn(self,q):
        d=self.d
        d.alternative=True
        has=lambda p:re.search(p,q)
        if has("回到原方案|切回原方案|切到主方案|回到主方案|回到原版|打开原方案"):
            root=d.config.get("parent")
            if not root:
                return d.say("当前已在原方案。")
            d.connect(root)
            d.alternative=True
            return d.welcome()
        if self.decision and d.view.get("mergeChoice"):
            if re.fullmatch(LOCAL_VALUE,q):
                return self.merge(self.decision["peer"],"current")
            if re.fullmatch(INCOMING_VALUE,q):
                return self.merge(self.decision["peer"],"proposed")
            if named:=re.fullmatch(NAMED_VALUE,q):
                peer=self.decision["peer"]
                if (named[1] or named[2]).strip()!=d.lib.projects[peer]["name"]:
                    return d.say("方案名与当前分歧不一致。未选用其他方案的值。")
                return self.merge(peer,"proposed")
        if has("对比|比较|查看差异|方案差异|版本差异|修订差异|比较功耗"):
            return self.compare(q,self.request("options")["projects"])
        if has("合并|合入"):
            if d.config.get("parent"):
                return d.say("请先回到原方案。合并只写入原方案的草稿，传入方案将独立保留。")
            options=self.request("options")["projects"]
            from .version_select import one_peer
            self.decision=None
            peer=one_peer(q,options,merge=True)
            if not peer:
                return d.say("请明确要合入的完整方案名。没有使用其他方案。")
            return self.merge(peer["key"])
        if has(SAVE_ACTION+r"|另存版本|固化|创建版本|保存为|发布|本地保存|^保存$"):
            return self.changes()
        if has("切换方案|切换到|打开方案|进入方案|换到"):
            from .version_select import one_peer
            peer=one_peer(q,self.request("options")["projects"],merge=False)
            if peer:
                d.connect(peer["key"])
                d.alternative=True
                return d.welcome()
            return d.say("请指定现有方案的完整名称。")
        history=self.request("history")
        ns=revision_numbers(q)
        points=[v for v in history["entries"] if not ns or v["revision"] in ns]
        if has("恢复|回到第"):
            d.task="I4"
            if len(points)!=1:
                return d.say("请指定一个已保存版本的修订号。")
            if has("依据|证据|引用|要资料|含资料|带资料|连同资料|附带资料") and not has("不要|不带|不用|排除|仅恢复|只恢复"):
                r=self.request("restore_bound",commit=points[0]["commit"])
                return self.restoring(r,True)
            return self.restoring(self.request("restore",commit=points[0]["commit"]),False)
        if has("新建|创建|另存|派生|分出|复制|低功耗方案|建立"):
            d.task="I2"
            m=re.search(r"(?:名为|取名|叫作|叫|新建方案|创建方案|另存为|建立方案|派生方案|创建独立方案|新建设计方案)[ ：“「]*(.+?)[”」]*$",q)
            name=m[1].strip() if m else "低功耗" if "低功耗" in q else ""
            if not name:
                return d.say("请说明新方案的独立名称。")
            if not points or ns and len(points)!=1:
                return d.say("请先保存要作为起点的版本，或提供已保存的修订号。")
            v=points[0]
            r=self.request("fork_review",commit=v["commit"],name=name)
            return self.forking(r)
        d.menu=[node(e["commit"],f"修订 {e['revision']}",e["commit"][:12]) for e in history["entries"]]
        d.paging=("menu",0,len(d.menu))
        d.view=cards("本地版本",d.menu,limit=d.limit)
        return d.say(f"本地已有 {len(d.menu)} 个可选版本。可以要求对比修订、恢复副本或创建独立方案。")
