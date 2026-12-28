"""Natural-language control of one task. Never use ambiguous matches for an edit."""
import re

from .. import intent, native, refresh
from ..kernel import Problem, require
from . import analysis,mutations,workers
from .scenes import FACET_WORDS, TITLES, node, cards, compact, scene,VERDICT

NAV=r"看|展示|显示|聚焦|定位|高亮|展开|进入|打开|下钻|放大|单独|放到|拆开|切到|切换|查看|只要"
TRACE=r"路径|哪些连接|相连|怎么连|如何连|怎么走|之间|有没有连|通路|去向|哪几段|经过|怎么到|追踪|连通|信号流向|哪条线|关系|连到|通到|从.+到"
PHASE=r"稳态|启动|堵转|起动|瞬态|过流|电流|超限|过载|额定"
BUILD=r"一键建立|建模|从资料建|(?:建立|生成|创建|还原|构建|重建|复核|重新核对|重新检查|重算|更新).{0,18}(?:整机|系统结构|工程|拓扑|接线|受影响)"
STUDY=r"瓶颈|帧率|位宽|吞吐|带宽|码率|采集链"
CONFIRM=r"确认|按这个|批准|没问题|同意|执行吧|保存吧|采纳"
SIMPLE=r"简洁|简单点|再少|信息太多|太复杂|太挤|太乱|看不懂|少一点|精简|图太密|少点|缩小范围"
DETAIL=r"详细些|详细一点|展开说明|说详细|继续说|补充说明|完整回答|后面呢"
NEXT=r"下一(?:组|批|页|段|条|个)|换一组|另外一组|还有呢|其余的|往后|继续看|看剩下"
PREV=r"上一(?:组|批|页|段|条|个)|往前"
ORDINAL=r"第\s*([零一二三四五六七八九十两\d]+)\s*(?:段|项|条|个|步|处|组|份)"


def number(word):
    if word.isdecimal():
        return int(word)
    if not word:
        return 0
    if "十" in word:
        a,b=word.split("十",1)
        return number(a or "一")*10+number(b)
    return "零一二三四五六七八九".find(word.replace("两","二"))


def targets(d,q,kinds):
    found=[]
    previous_end=None
    for start,end,options in d.book.find(q,kinds):
        if found:
            # Only pair an immediately preceding owner with its own port. A component may also
            # be one endpoint of a route, so a distant mention is never a scope hint.
            scoped=[u for u in options if d.book.items[u].get("owner")==found[-1]]
            if len(scoped)==1 and previous_end is not None and re.fullmatch(r"(?:的|中|上|内|正式端口|系统端口|工程端口|端口|[ /:：.])*",q[previous_end:start]):
                options=scoped
                found.pop()
        if len(options)>1:
            d.choice=(q,start,end,options)
            rows=[node(i,d.book.path(i,3),d.book.external.get(i,d.book.items[i]["file"])) for i in options]
            d.view=cards("有同名对象",rows,limit=d.limit)
            d.task="J4"
            return d.say(f"找到了 {len(options)} 个“{q[start:end]}”。请告诉我上级部件、设备编码或所指的那一项。")
        uid=options[0]
        previous_end=end
        if uid not in found:
            found.append(uid)
    return found


def disambiguate(d,q):
    original,start,end,options=d.choice
    ordinal=re.search(ORDINAL,q)
    if ordinal and 0<number(ordinal[1])<=min(len(options),d.limit):
        match=[options[number(ordinal[1])-1]]
    else:
        match=[i for i in options if any(x and x in q for x in
              [d.book.external.get(i,""),d.book.name(d.book.items[i].get("owner")),d.book.items[i]["file"]])]
    d.choice=None
    if len(match)!=1:
        return d.say("仍无法唯一定位，我没有代选。请在问题里附上上级和完整对象名。")
    return respond(d,original[:start]+d.book.items[match[0]]["path"]+original[end:])


def resize(d,simple):
    """Resize the ordinary graph in place without treating a hidden node as a new focus."""
    d.simple=simple
    if d.pcb:
        if simple:
            return d.pcb.simplify()
        return
    if d.paging and d.paging[0]=="port":
        width=d.limit-1
        return analysis.neighbors(d,d.focus,d.paging[1]//width*width)
    if d.steps and d.study and d.study.get("phase") in analysis.PHASES:
        from .load_review import render
        return render(d)
    if d.steps and d.last_route:
        a,b,mode,quoted,choice=d.last_route
        return analysis.trace(d,a,b,mode,quoted=quoted,choice=choice)
    if d.paging and d.paging[0]=="overview" and d.view.get("kind")=="graph":
        anchor,focus=d.overview_anchor
        d.overview(d.scope,d.facet,focus,(anchor//d.limit)*d.limit)
        d.overview_anchor=anchor,focus
    elif simple:
        d.overview(d.scope,d.facet,d.focus)
    else:
        return
    return d.say("已精简到一组，先看当前对象附近。" if simple else "已恢复默认信息量，保留当前层和查看位置。")


def page(d,forward):
    if not d.paging:
        return d.say("这一层没有分组。可以说出关心的对象，或返回上层。")
    mode,offset,total=d.paging
    size=d.step_limit if mode in ("trace","limits") else d.limit-1 if mode=="port" else d.limit
    shift=offset+forward*size
    if not 0<=shift<total:
        return d.say("这一侧没有其他分组了。")
    if mode=="formal":
        from .formal import group_view
        group_view(d,d.view.get("reviewOwner"),shift)
    elif mode=="overview":
        d.overview(d.scope,d.facet,d.overview_anchor[1],shift)
    elif mode=="port":
        return analysis.neighbors(d,d.focus,shift)
    elif mode=="trace":
        a,b,m,quoted,choice=d.last_route
        return analysis.trace(d,a,b,m,quoted=quoted,choice=choice,offset=shift)
    elif mode=="limits":
        from .load_review import render
        return render(d,shift)
    else:
        rows=d.menu
        prior=d.view
        d.view=cards(prior["title"],rows,offset=shift,limit=d.limit)
        if "reviewOwner" in prior:
            d.view["reviewOwner"]=prior["reviewOwner"]
    d.paging=(mode,shift,total)
    return d.say(f"这一组从第 {shift+1} 项开始，共 {total} 项。")


def browse(d,q,ids):
    if not d.book.parts:
        return d.say("这里还没有整机部件，无法显示对应的工程视图。"+("可以回放行为或查询状态。" if d.config.get("behavior") else "可以先核对资料并建模。"))
    word=next((x for x in sorted(FACET_WORDS,key=len,reverse=True) if x in q),None)
    facet=FACET_WORDS.get(word,"structure")
    if len(ids)>1:
        return d.say("你想看这两个对象之间的路径，还是只展开其中一个？")
    uid=ids[0] if ids else d.focus
    if "总图" in q or "全图" in q or "全景" in q or "概览" in q or "全局" in q:
        uid=None
    if facet=="structure":
        if uid and d.book.items[uid]["kind"]=="port":
            return analysis.neighbors(d,uid)
        scope=d.book.principal(uid) or d.book.home
    else:
        scope=d.scope
        if uid==d.book.home or not ids and not d.book.principal(uid):
            uid=None
    if uid:
        d.focus=uid
    elif facet=="structure":
        d.focus=d.book.home or d.book.default
    d.proofs=d.book.proofs[uid] if uid else []
    d.proof_index=0
    d.task="B3" if facet!="structure" else "B2" if uid else "B1"
    d.steps=[]
    d.study=None
    d.overview(scope,facet,uid,full=bool(re.search("完整总图|全景|大图|全图|尽量多",q)))
    if not d.view["nodes"]:
        return d.say("当前选区没有明确的"+TITLES[facet]+"记录。没有把别处的关系移到这里。")
    title=d.book.path(uid,2) if uid else "整机"
    message=title+" · "+TITLES[facet]+"。"
    if uid and facet=="structure":
        message+="有 "+str(sum(d.book.items[k]["kind"]=="port" for k in d.book.children[uid]))+" 个直接端口。"
    if d.view["omitted"]:
        message+=f"另有 {d.view['omitted']} 项分组显示。"
    return d.say(message)


def parameter_values(d,uid):
    items=d.book.items
    ids=[uid] if items[uid]["kind"]=="attribute" else [i for i in d.book.children[uid] if items[i]["kind"]=="attribute"]
    if not ids:
        return workers.submit(d,"当前对象有哪些参数",uid)
    rows=[]
    d.proofs=[]
    stale=refresh.pending(d.state)
    for i in ids[:d.limit]:
        for proof in d.book.proofs[i]:
            if d.lib:
                refresh.read(d.lib,d.key,d.state,proof["doc"])
            d.proofs.append(proof)
        value="依据已失效" if i in stale else "待求值"
        if i not in stale:
            if d.book.details[i]:
                value=d.book.details[i][0]
            else:
                try:
                    output=native.evaluate(d.w,d.rev,[items[i]["path"]])["output"].strip()
                    if " = " in output:
                        value=analysis.unit(output.split(" = ",1)[1])
                except Problem:
                    pass
        rows.append(node(i,d.book.name(i),value,kind="attribute"))
    d.proof_index=0
    d.focus=uid
    d.view=cards(d.book.path(uid,2)+" · 参数",rows,limit=d.limit)
    d.task="C1"
    return d.say(("共有 "+str(len(ids))+" 项参数，当前显示 "+str(len(rows))+" 项。" if len(ids)>1
                  else rows[0]["name"]+"为 "+rows[0]["detail"]+"。")+"只反映当前修订的声明。")


def project_request(d,q):
    if re.fullmatch(r"(?:让我|我想|我能|帮我|可以|能)?(?:都)?(?:选|看看|看|列出|打开|切换|切换到|换个|还有|有|能用|查看|显示)?(?:哪些|什么|其他|别的|其它|可用的|已有|所有|几个)?(?:工程|项目|示例|例子|项目列表|案例|工程列表|样例)(?:可用|可以试|可以看|可以打开|可选|呢|吗)?",q):
        return d.projects()
    m=re.fullmatch(r"(?:请|麻烦|帮我|我想|我想要|请帮我)?(?:切换到|切到|换成|换到|进入|打开|开一下|开|换个|看看|转到|回到|我想看|我想试试)(?:另一个|工程|项目|示例)?\s*(.+?)(?:工程|项目|示例|例子|案例|样例)?",q)
    if m:
        name=m[1].strip()
        hits=[k for k,titles in d.project_names() if name in titles]
        if len(hits)==1:
            d.connect(hits[0])
            return d.welcome()


def clarify(d):
    lead="我是本地工程助手。"
    if d.pending or d.desk and d.desk.proposal:
        return d.say(lead+"正在预览，未写入。可以询问影响、核对来源或取消。只有明确确认后才能写入。")
    if d.scan or d.waiting:
        return d.say(lead+"当前任务仍在执行，可以让我报告进度、暂停或取消。")
    if d.pcb or d.desk and d.desk.is_board:
        return d.say(lead+"可以按器件、端子或网络追踪连接，回查来源。直接告诉我想查谁。当前版图只读。")
    if d.config.get("behavior") and not d.book.parts:
        return d.say(lead+"可以看状态、模拟事件、检查可达性，或解释运行轨迹。")
    if not d.book.parts:
        return d.say(lead+("可以扫描授权目录、说明缺口并拟定建模建议。写入草稿前由你确认。"
                           if d.config.get("inbox") and d.config.get("draft") else "可以核对已授权的资料，说明还缺哪些建模条件。"))
    return d.say(lead+"可以查端口、追踪连接、看来源、核对约束。"+(
        "也能拟定修改或比较版本。写入草稿前由你确认。" if d.config.get("draft") else "当前工程只读。"))


REFRESH=r"(?<!切)换版(?!图|本)|资料更新|更换手册|重新读取文件|替换资料|手册更新"


def _replacement(d,q):
    from . import materials
    has=lambda pattern: re.search(pattern,q,re.I)
    if has(r"不(?:要|用|能|想|许|允许|能给|准备)?(?:再|现在)?(?:换版|替换|更新)|别换|取消|放弃|禁止|先别|暂停|拒绝|不确认|不同意"):
        return d.say("没有更换资料，也没有提交换版提议。")
    if not d.lib or not d.config.get("draft"):
        return d.say("这里仅能查看授权快照，不能更换原件或写入。")
    from ..source_choice import file_hits
    hits=file_hits({doc:d.source_name(doc) for doc in d.state["bindings"]},q)
    if not hits and has(r"\.[a-zA-Z0-9]{2,7}(?![a-zA-Z0-9_])"):
        return d.say("未在当前工程找到指定文件，不会改用另一份资料。")
    if not hits:
        for doc in d.state["bindings"]:
            if has("物料表|物料清单") and doc not in materials.tables(d):
                continue
            if d.state["bindings"][doc].get("snapshot"):
                sha,_=refresh.read(d.lib,d.key,d.state,doc,current=False)
                if sha!=d.state["bindings"][doc]["sha256"]:
                    hits.append(doc)
    if len(hits)!=1:
        return d.say(f"发现 {len(hits)} 份可换版的资料。请明确说出一份文件名。")
    d.task="G3"
    return mutations.propose(d,dict(kind="refresh",doc=hits[0]))


def respond(d,raw):
    q=intent.clean(raw)
    has=lambda pattern: re.search(pattern,q,re.I)
    from .previews import control,READ_CHECKS
    signal=control(raw)
    if d.paused_preview:
        if re.fullmatch(r"(?:请|现在|可以|接着)*(?:继续|恢复|重新开始|接着)(?:任务|扫描|调查|执行|建模|核对|工作|导入|预览|吧|做|查)*[。！!]?",raw.strip()):
            job,d.auto_build=d.paused_preview
            d.paused_preview=None
            if job["kind"] in READ_CHECKS:
                from .previews import start
                return start(d,job)
            return mutations.propose(d,job)
        if signal=="cancel":
            d.paused_preview=None
            return d.say("已放弃暂停的任务，没有写入。")
    if d.waiting or d.job:
        if signal:
            return workers.control(d,signal)
        text=raw.strip()
        prefix=workers.MODEL_PREFIX.match(text)
        action=text[prefix.end():] if prefix else text
        if re.fullmatch(r"(?:请|现在)*(?:继续|恢复|重新接手|重试|接着|重新执行)(?:当前|这项|任务|调查|执行|核对|工作|吧|之前的|刚才的|上次的|做|查)*[。！!]?",action):
            return workers.control(d,"resume",external=bool(prefix))
        if m:=re.fullmatch(r"(?:改成查|改为查|改为|换个目标|换成|改查|转为|改成|替换为|这次查)[，, ：:]*(.+)",action,re.S):
            return workers.control(d,"retarget",m[1].strip(),external=bool(prefix))
        if d.waiting:
            return workers.progress(d)
    from . import materials,edit_review,flow_input,flow_review,handbook_draft
    if mutations.DECLINE.fullmatch(raw.strip()) or has("^先不(?:做|执行|写入|改|导入|建立|保存|确认|要)"):
        # A cancelled reference import does not select the first object on the
        # overview. Preserve the actual item for a subsequent deictic question.
        prior=d.focus if handbook_draft.active(d) or d.view.get("manualReview") else None
        d.candidates=[]
        d.team_task=None
        d.discard()
        d.review=None
        d.choice=d.wire=d.scope_menu=None
        d.material=d.table_request=d.design_request=d.sources=d.gaps=None
        if d.pcb:
            d.pcb.home()
        if not d.pcb:
            d.overview(focus=prior)
        return d.say("已取消这次提议，工程没有改动。")
    if len(raw)<45 and mutations.ACCEPT.fullmatch(raw.strip()):
        if d.pending and not mutations.consistent(d.pending,raw):
            d.discard()
            d.review=None
            d.candidates=[]
            return d.say("确认内容与当前提议不一致。此次没有执行，请重新说明目标。")
        if d.pending:
            if d.view.get("renewal") and not re.search("建模|入模",raw):
                from . import renewal
                renewal.turn(d,"返回预览")
                return d.say("这里确认会应用整份建模提议，不会只处理正在看的连接。已回到汇总，请核对整组范围后再决定。")
            if next_group:=edit_review.unshown(d) or flow_review.unshown(d) or handbook_draft.unshown(d):
                return next_group
            d.approvals+=1
        return mutations.approve(d)
    if d.view.get("versionReview") and not d.pending:
        from .version_review import follow
        if response:=follow(d,q):
            return response
    if d.pending:
        from .network_sets import refine
        if reply:=refine(d,q):
            return reply
    # An explicit replacement request must not first re-open the superseded
    # quote/analysis it is meant to replace. Verification is done by refresh
    # against the approved previous snapshot and the proposed current bytes.
    if has(REFRESH) and not (d.job or d.pending or d.waiting) and not has(CONFIRM):
        return _replacement(d,q)
    from . import frame_review,board_pairs,disagreements
    if response:=disagreements.turn(d,q):
        return response
    if response:=board_pairs.turn(d,q):
        return response
    if response:=frame_review.route(d,q):
        return response
    from . import handbook
    if response:=handbook_draft.turn(d,q):
        return response
    if response:=handbook.turn(d,q):
        return response
    if response:=flow_input.turn(d,raw):
        return response
    if response:=flow_review.turn(d,q):
        return response
    if response:=workers.team_turn(d,raw):
        return response
    if response:=edit_review.turn(d,q):
        return response
    from . import impacts,readings,grids,registers
    if r:=registers.turn(d,q):
        return r
    if not d.pending:
        if r:=grids.turn(d,q):
            return r
    if r:=readings.turn(d,q):
        return r
    if r:=impacts.turn(d,q):
        return r
    if r:=materials.audit_turn(d,q):
        return r
    from . import gaps,renewal
    if r:=renewal.turn(d,q):
        return r
    if d.lib and not (d.pending or d.waiting or d.scan or d.job or d.wire or d.sources):
        from . import inventory_review,network_sets
        if d.pcb and (r:=network_sets.turn(d,q)):
            return r
        if r:=inventory_review.turn(d,q):
            return r
    if r:=gaps.turn(d,q,raw=raw):
        return r
    if d.pending and (has(NEXT) or has(PREV) or has(SIMPLE)):
        offer=d.pending
        if "planPages" in offer:
            pos=offer["offset"]+(1 if has(NEXT) else -1)
            if has(SIMPLE):
                return d.say("这里按部件分组核对。预览仍未写入。")
            if not 0<=pos<len(offer["planPages"]):
                return d.say("这边没有更多预览组。整份提议仍未写入。")
            mutations.show_page(d,pos)
            return d.say(f"预览第 {pos+1} 组。确认范围仍为整份提议，尚未写入。")
        if "netCount" in offer:
            from .net_chart import proposal
            if has(SIMPLE):
                d.simple=True
                pos=0
            else:
                pos=offer["offset"]+(offer["width"] if has(NEXT) else -offer["width"])
            if not 0<=pos<offer["netCount"]:
                return d.say("这一侧没有其他网络。预览仍未写入。")
            proposal(d,pos)
            return d.say(f"预览第 {pos+1}–{pos+len(d.view['nodes'])} 项。确认作用于全部 {offer['netCount']} 个网。")
        if has(SIMPLE):
            d.simple=True
            pos=0
        else:
            pos=offer["offset"]+(d.limit if has(NEXT) else -d.limit)
        if not 0<=pos<len(offer["rows"]):
            return d.say("这侧没有更多变动。仍在预览，尚未执行。")
        mutations.show_page(d,pos)
        return d.say("仍在查看同一份提议。确认会作用于全部列出的变动，尚未执行。")
    if d.pending and has("改什么|有何影响|什么影响|影响哪些|准备改|差异|预览|再看一次"):
        r=d.review or {}
        if r.get("job",{}).get("kind") in ("edit","undo_edit"):
            return mutations.offer(d,r["job"],r["result"])
        return d.say("当前只会应用图面列出的这份提议，未确认前不会写入。")
    if d.pending:
        d.discard()
        d.candidates=[]
        d.review=None
        if has(CONFIRM) or re.search("不|先别|不要|[？?]",raw):
            return d.say("我没有执行刚才的提议。若需要修改，请明确提出新的目标。")
    if has(REFRESH) and not (d.job or d.waiting) and not has(CONFIRM):
        return _replacement(d,q)
    if d.wire:
        pair,d.wire=d.wire,None
        if name:=re.fullmatch(r"(?:这条(?:连接|线)?)?(?:就)?(?:命名为|取名|叫做|叫|名字是|名称为)\s*(.+)",q):
            return mutations.connect(d,pair,name[1])
    from . import interface_review,load_input
    if response:=interface_review.turn(d,q):
        return response
    if response:=load_input.turn(d,q):
        return response
    if p:=project_request(d,q):
        return p
    if d.choice and not has(r"返回|回到|取消|上一层|打开.*版图|查看.*设计|列出|显示|我要改查|换个问题|^切到|^查看|^调整|^改查"):
        return disambiguate(d,q)
    d.choice=None
    from . import scopes
    if response:=scopes.turn(d,q):
        return response
    if has(r"重新扫描|扫描(?:资料|文件|目录|一次|工程|一下|$)|查有哪些文件|看看资料目录|有哪些资料|导入.*(?:资料|文件|目录|工程)|附加.*(?:资料|文件|目录)"):
        if not d.config.get("inbox"):
            return d.say("这个工程没有获准读取的资料目录，不能通过消息指定任意本机路径。")
        d.task="A1"
        return mutations.propose(d,dict(kind="directory"))
    from ..manual_query import recognizes as manual
    if manual(q):
        from .component_handbook import submit
        return submit(d,q)
    if has("补读|核对手册|匹配手册|查找缺少|补查|查验工况|查找原文|搜索资料|检索") and not has("物料表|板内物料"):
        return workers.submit(d,q)
    from . import network_review
    if d.lib and (r:=network_review.turn(d,q)):
        return r
    if r:=materials.route(d,q):
        return r
    from . import placements,net_review,layout_search
    if d.lib and not (d.pending or d.waiting or d.scan):
        if found:=layout_search.turn(d,q):
            return found
    if d.pcb and not (d.pending or d.waiting or d.scan):
        if found:=net_review.turn(d.pcb,q):
            return found
    if found:=placements.turn(d,q):
        return found
    from .designs import navigate
    if found:=navigate(d,q):
        return found
    if not d.pcb and d.book.parts and has(r"^(?:请|帮我)?(?:回到|返回|退回|回|去)?(?:上层|上一层|上一级|上级|父级|上级部件)$"):
        base=d.scope
        if d.paging and d.paging[0]=="port" and base:
            d.remember()
            return browse(d,"结构",[base])
        if not base or base==d.book.home:
            if d.facet!="structure":
                return browse(d,"整机总图",[])
            return d.say("当前已经在整机层。")
        parent=d.book.principal(d.book.items[base].get("owner"))
        d.remember()
        d.focus=parent or d.book.default
        return browse(d,"结构",[parent] if parent else [])
    if has(r"^(?:请|帮我)?(?:回去|返回|回到刚才|回到上一步|回到上一个|退回|回到刚才的图|回到原图|返回对象|回到刚才那张图|回到上层|回到上一层|返回上层|上一级|上一层|退回上层|上一个视图)$"):
        if d.pcb:
            return d.pcb.back()
        return d.back()
    if has(DETAIL) and d.detail:
        return d.say(d.detail[d.detail_index:])
    if has("怎么查的|做了哪些检查|做了什么|调用了什么|执行记录|查了哪些|调查步骤|调查过程"):
        return workers.summarize(d)
    if has(SIMPLE):
        if not has(r"只看|只展示|只保留") or d.pcb or d.steps or (d.paging and d.paging[0]=="port"):
            if reply:=resize(d,True):
                return reply
        d.simple=True
    if has(r"多一点|恢复默认|恢复正常|恢复显示|恢复信息量"):
        d.simple=False
        if re.fullmatch(r"(?:请|帮我)?(?:多一点|恢复默认|恢复正常|恢复显示|恢复信息量|恢复默认信息量)",q):
            if reply:=resize(d,False):
                return reply
    if d.pcb:
        return d.pcb.turn(q)
    ordinal=re.search(ORDINAL,q)
    step=number(ordinal[1])-1 if ordinal else None
    if has(NEXT) or has(PREV):
        sign=1 if has(NEXT) else -1
        if d.view["kind"]=="quote":
            return analysis.more(d,q,sign)
        return page(d,sign)
    if d.steps and step is not None:
        d.remember()
        if has("依据|证据|出处|资料|原文|原行|引用|来源|哪一行"):
            return analysis.reference(d,step=step)
        return analysis.explain(d,step)
    if d.steps and d.study and has("为什么|怎么算的|怎么判断|具体限值|细看|哪一段|哪个超限|详细|什么原因"):
        main=next((i for i,r in enumerate(d.steps) if r.get("status")=="violated"),0)
        d.remember()
        return analysis.explain(d,main)
    if has("再看一条依据|其他依据|下一条引用|下一处引用|另一条证据|还有哪些依据"):
        return analysis.reference(d,offset=d.proof_index+1)
    if has("原文|依据|证据|出处|哪一行|引用|来源|根据什么|怎么知道的") and not has(
            "查找|搜索|检索|补读|无依据|缺少|只沿|只查|只走|只要有|有证据的|恢复版本|恢复修订|恢复第"):
        d.remember()
        return analysis.named_reference(d,q)
    if has("^再一条|另一路|另一条路|其他路径") and d.last_route:
        a,b,mode,quoted,choice=d.last_route
        return analysis.trace(d,a,b,mode,quoted=quoted,choice=choice+1)
    if has("取消|不确认|不要执行|拒绝|不同意|先不要|先别|别修改"):
        return d.say("没有执行修改。")
    if has("撤销|撤回刚才|撤回上次|撤回上一步|撤回修改|回退上次修改") and not has("版本|方案|状态机|事件|仿真"):
        d.task="E4"
        return mutations.propose(d,dict(kind="undo_edit"))
    if has("状态机|(?:回放|仿真|模拟|发送|触发).*(?:流程|事件|启动|停止|采集|电机|分支)|提取流程|生成流程|修改迁移|检查可达|不可达|回退一步|开始仿真|行为建模|验证轨迹|检查轨迹|如何到达") or (
            d.sim and (d.behavior.recognizes(q) or has("动作|事件|条件.+(?:改|设)"))):
        return d.behavior.turn(q)
    from .versions import SAVE_ACTION
    if has(SAVE_ACTION+r"|发布|版本历史|保存为版本|创建版本|另存|低功耗方案|新建方案|设计方案|方案差异|方案对比|对比方案|比较修订|对比修订|创建独立方案|合并方案|版本差异|修订差异|恢复版本|恢复修订|恢复第|版本对比|对比版本|比较方案|切换方案|比较版本|(?:比较|对比).{0,65}(?:修订|版本|方案)|回到原方案|回到主方案|固化") or d.alternative and d.versions.recognizes(q):
        return d.versions.turn(q)
    if has(BUILD):
        if not d.state["bindings"] and d.config.get("inbox"):
            d.auto_build=q
            return mutations.propose(d,dict(kind="directory"))
        d.task="A4"
        if not any(b.get("schedules") for b in d.state["bindings"].values()) and any(
                b.get("inboxPath",[])[-1:]==["对象.json"] for b in d.state["bindings"].values()):
            return mutations.propose(d,dict(kind="project"))
        return workers.submit(d,q+"，建立整机拓扑",d.book.default)
    if has("补读|补齐|核对手册|匹配手册|查找缺少|补查|补全|查验工况|查找原文|搜索|检索"):
        return workers.submit(d,q)
    if (prefix:=workers.MODEL_PREFIX.match(raw.strip())) and not workers.NO_SEND.search(raw):
        goal=raw.strip()[prefix.end():].strip()
        if not goal:
            return d.say("请说明希望模型调查的具体问题。没有发送消息。")
        return workers.submit(d,goal,mode="model")
    if has("请模型|使用模型|让模型|并行提案|多智能体|交叉复核|多角色"):
        return d.say("没有发送外部请求。可直接告诉我需要核对的对象，或在本地分工核对两到三项独立要求。")
    if has(STUDY):
        return workers.submit(d,q,d.focus,reset=True)
    if not has(intent.DONT):
        wire=has(r"连接|接到|连到|连线|接通|相接|连起来")
        compound=has(r"[；;\n]|(?:通过|采用|使用|用).+?连接|(?:新增|增加|添加|定义|新建).*(?:类型|端口|接口|参数|约束|规则)")
        if wire and not compound and (has(r"叫|名为|取名|命名") or
                re.match(r"^(?:请|帮我|想要|我想|麻烦)*(?:把|将|连接|接通|连线)",q)
                and not re.search(r"吗|什么|怎样|哪里|哪些|谁|[？?]",raw)):
            return mutations.wiring(d,q)
        if has(intent.EDIT_WORDS+r"|(?:连接|连线).*(?:命名为|叫|取名|名为)"):
            d.task="E1"
            return workers.submit(d,q)
    if has(PHASE) and not has("参数|原文|资料|约束|手册"):
        ids=targets(d,q,("part","port"))
        if isinstance(ids,dict):
            return ids
        pair=analysis.power_pair(d,ids)
        if not pair:
            return d.say("我还无法确定唯一的直流电源和用电端。请告诉我两端及要核验的工况。")
        d.remember()
        phase="stall" if has("堵转") else "startup" if has("启动|起动|瞬态") else "steady"
        return analysis.limits(d,*pair,phase)
    if has(TRACE):
        ids=targets(d,q,("part","port"))
        if isinstance(ids,dict):
            return ids
        if len(ids)==1 and d.focus and d.focus not in (ids[0],d.book.home) and d.book.items[d.focus]["kind"] in ("part","port"):
            ids.insert(0,d.focus)
        if not ids and d.pair:
            ids=d.pair
        if len(ids)==2:
            d.remember()
            d.study=None
            mode="flow" if has("有向|流向|数据流|传输方向|方向") else "structure"
            return analysis.trace(d,*ids,mode,quoted=bool(has("有引文|有原文|有证据|有依据|带引用")))
        if has(r"从.+到|路径|追踪|之间|通路|相连|连通|怎么连"):
            return d.say("还需要能唯一定位的两个端点。你想从哪里追踪到哪里？")
    if has("约束检查|违反|不满足|风险|合规|可行|检查模型|检查约束|检查工程") and not has("视图"):
        return workers.submit(d,q)
    ids=targets(d,q,("part","port","attribute","connection"))
    if isinstance(ids,dict):
        return ids
    if len(ids)==2 and has("连接|相接"):
        return analysis.trace(d,*ids)
    if len(ids)==1 and has("参数|额定值|多少|数值|规格|电压|温度|功率") and not has("视图"):
        d.remember()
        return parameter_values(d,ids[0])
    if has("型号|适用|工况|什么器件|部件版本|名称|有哪些参数|什么东西|检查当前对象|核对当前对象"):
        if len(ids)>1:
            return d.say("请说明一个所属部件或具体对象。我不会合并不同对象的型号。")
        if not ids and has(r"[A-Za-z]+[\d_-]"):
            return d.say("未识别指定名称。请告诉我完整的部件名或设备编码，没有使用当前选择代替。")
        uid=ids[0] if ids else None
        if not uid and (has("当前对象|当前部件|型号.*端口|端口.*型号") or d.view.get("reviewOwner")):
            from .formal import scope
            uid=scope(d)
        return workers.submit(d,q,uid)
    if has(NAV+"|视图|总图|拓扑|全图|全景|概览|结构|端口|下一级|子模块|子部件|换成|换到|在哪") or len(ids)==1 or q in FACET_WORDS:
        d.remember()
        return browse(d,q,ids)
    return workers.submit(d,q)
