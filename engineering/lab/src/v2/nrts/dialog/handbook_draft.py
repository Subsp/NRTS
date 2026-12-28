"""Review one complete document in bounded groups, with a separate human decision."""
import re
from .. import manuals,manual_draft,manual_query
from ..kernel import require
from ..source_choice import file_hits
from . import handbook,analysis,mutations
from .scenes import cards

PROPOSE=r"(?:预览|入模|加到|放进|录入|加入|写入|保存到|建模|生成草稿|纳入|存入)"
OBJECT=r"(?:手册|数据表|规格书|参数表|文档声明|手册声明|这份资料|整份声明)"
CONTENTS=r"(?:(?:全部|所有|整份|识别出的|已识别的|参数表|参数|限值|数值|声明|资料|的)*)"
PATTERN=(r"(?:请|先|帮我|给我|我想|麻烦|把|将|重新|再|复验|并|核对后|现在)*"
         r"(?:"+PROPOSE+r"(?:一下)?(?:把|将)?(?:整份|整本|这本|该|当前|当前这份|这份)?"+OBJECT+CONTENTS+
         r"(?:的)?(?:入模|加入草稿|写入草稿|建模|入模预览|建模预览|草稿|提议)?|"
         r"(?:整份|整本|这本|该|当前|当前这份|这份)?"+OBJECT+CONTENTS+PROPOSE+r"(?:本地|模型|工程|的)*(?:草稿|预览|提议)?)")
BACK=r"(?:回到|返回|再看|查看|重新看|显示|重看)?(?:草稿|本次|手册|声明|刚才的)*(?:预览|提议|变动|变更|本组|预览列表|列表)|返回|退回|上一层|回到查证结果|返回这条声明"
APPROVE="确认手册入模"


def request(d,q):
    if d.pending or not re.search(PROPOSE,q) or not (re.search(OBJECT,q) or re.search(r"\.(?:txt|md|pdf|docx)\b",q,re.I|re.A)):
        return
    if re.search("替换资料|换版|重新导入|从资料建|整机|资料目录",q):
        return
    if not d.lib or not d.config.get("draft"):
        return d.say("这里仅可查证，不能写入手册声明。")
    names={doc:d.source_name(doc) for doc in manual_draft.inputs(d.state)}
    chosen=file_hits(names,re.sub("预览","预览 ",q.replace("\\","/")))
    if len(chosen)>1:
        return d.say("这组资料未唯一定位。请说出一份手册的完整相对名称。")
    text=q.replace("\\","/")
    doc=chosen[0] if chosen else None
    if doc:
        for name in (names[doc],names[doc].rsplit("/",1)[-1]):
            text=re.sub(re.escape(name),"文档声明",text,flags=re.I)
    if re.search(manual_query.EXT,text,re.I):
        return d.say("无法唯一定位提到的手册，未改用上一份。")
    text=re.sub(r"[\s，,]","",text)
    if len(text)>96 or not re.fullmatch(PATTERN,text):
        if re.search(r"拒绝|别|不|取消|停止|放弃",text):
            return d.say("没有写入手册声明。")
        return d.say("手册按一份文件中可复核的整组参数表预览。不会自动绑定实物或只写其中一行。")
    if not doc:
        ctx=d.handbook if d.view.get("manualReview") else None
        if ctx:
            handbook._verify(d,ctx)
            if ctx["item"]:
                doc=ctx["item"]["doc"]
            else:
                docs={r["doc"] for r in manuals.filtered(ctx["book"],ctx["filters"])}
                if len(docs)==1:
                    doc=docs.pop()
    if not doc:
        return d.say("请先查手册并选定一份原件，也可直接说出文件名。没有默认选择第一份。")
    d.task="C4"
    return mutations.propose(d,dict(kind="handbook",doc=doc))


def offer(d,job,r):
    d.handbook=None
    d.proofs=d.steps=[]
    d.original=""
    d.paging=None
    d.review.update(presented=set(),position=0,canApprove=bool(d.pending))
    return show(d,0)


def active(d):
    return d.pending and mutations.operation(d.pending)=="handbook"


def _verify(d):
    r=d.review["result"]
    require(d.review["job"]["base"]==d.rev and r["pins"]==manual_draft.inputs(d.state),"manual.stale","review")
    manual_draft.reopen(d.lib,d.key,d.state)


def show(d,pos,prefix=""):
    _verify(d)
    review=d.review
    r=review["result"]
    rows=r["rows"]
    if pos<0 or pos>=len(rows):
        return d.say("这侧没有更多声明。")
    size=1 if d.viewport_small or d.simple else 2
    page=rows[pos:pos+size]
    review.update(position=pos,page=page)
    review["presented"].update(range(pos,pos+len(page)))
    entries=[]
    nodes=[]
    for row in page:
        entry,n=handbook._entry(d,row)
        for field,bound in zip(entry["values"],manuals.BOUNDS):
            if bound in row["previous"]:
                old=row["previous"][bound]
                field["before"]=(old["value"]+" "+old["unit"]+" · "+old["revision"]) if old else "新增"
        entries.append(entry)
        nodes.append(n)
    remaining=len(rows)-len(review["presented"])
    scope=f"整份参数表 · {len(rows)} 行，{r['attributes']} 个数值，{r['citations']} 处引用"
    note=f"第 {pos+1}–{pos+len(page)} 行，共 {len(rows)} 行"
    d.proofs=[]
    d.original=""
    eligible=bool(active(d))
    options=[]
    if pos:
        options.append("上一组")
    if pos+len(page)<len(rows):
        options.append("下一组")
    if r["unchanged"]:
        title="声明已在草稿中"
        answer="整组声明和原始引用均未改变，没有重复写入。"
    elif not eligible:
        title="暂不能入模"
        answer="工程校验发现违规、路径变化或引用失效。不能写入这组声明。"
    else:
        title="手册声明预览"
        message=f"共 {len(rows)} 行、{r['attributes']} 个数值。只写文档声明，不绑定实物。"
        if r["replacements"]:
            message+=f"将重核 {r['replacements']} 处旧引用。"
        if remaining:
            message+=f"还有 {remaining} 行未展示。请看下一组。"
        else:
            message+="要将整组写入草稿吗？"
            options.insert(0,APPROVE)
        answer=prefix+message
        options.append("取消")
    d.view=cards(title,nodes,note=note)
    d.view["omitted"]=len(rows)-len(page)
    d.view["manualReview"]=dict(mode="records",draft=True,eligible=eligible,unseen=remaining,
       declarations=entries,summary=scope,subject=d.source_name(review["job"]["doc"]),unresolved=r.get("issues",0))
    d.view["choices"]=[dict(title=say,say=say) for say in options]
    return d.say(answer)


def _resize(d):
    review=d.review
    if d.viewport_small and len(review["page"])>1:
        pos=review["position"]
        review["presented"].difference_update(range(pos,pos+len(review["page"])))
        return show(d,pos,"窗口变窄，逐行复核。")


def unshown(d):
    if not active(d):
        return
    _verify(d)
    review=d.review
    if resized:=_resize(d):
        return resized
    for n in range(len(review["result"]["rows"])):
        if n not in review["presented"]:
            return show(d,n,"还没写入。")
    current=d.view.get("manualReview",{})
    if not current.get("eligible") or current["mode"]=="quote":
        return show(d,review["position"],"已回到预览。尚未写入。")


def turn(d,q):
    browsing=(not d.pending and d.review and d.review.get("job",{}).get("kind")=="handbook"
              and not d.review.get("canApprove") and d.view.get("manualReview",{}).get("draft"))
    if not active(d) and not browsing:
        return request(d,q)
    if browsing and (re.search(PROPOSE,q) or manual_query.recognizes(q)):
        return request(d,q)
    from .turns import NEXT,PREV,SIMPLE,number
    review=d.review
    _verify(d)
    pos=review["position"]
    if re.fullmatch(BACK,q):
        return show(d,pos)
    if re.fullmatch(NEXT+"|"+PREV,q):
        if d.view.get("manualReview",{}).get("mode")=="quote" and q in ("上一页","下一页"):
            old=d.view
            analysis.more(d,q,-1 if "上" in q else 1)
            d.view.update(manualReview=old["manualReview"],choices=old["choices"])
            return d.payload()
        if resized:=_resize(d):
            return resized
        step=-min(pos,1 if d.simple or d.viewport_small else 2) if re.search(PREV,q) else len(review["page"])
        return show(d,pos+step) if step else d.say("已是第一组。")
    if re.fullmatch(SIMPLE,q):
        d.simple=True
        return show(d,pos)
    if re.search(handbook.SOURCE,q) or re.search(handbook.RANK,q):
        pick=re.findall(handbook.RANK,q)
        if not pick and len(review["page"])==1:
            idx=0
        elif not pick and d.view.get("manualReview",{}).get("mode")=="quote":
            idx=review["quoted"]
        elif len(pick)==1 and len(pick[0])<5 and 1<=number(pick[0])<=len(review["page"]):
            idx=number(pick[0])-1
        else:
            return d.say("请指明本组第几条的依据。")
        row=review["page"][idx]
        ctx=dict(book=dict(rows=[row]),request=dict(identity=None),filters={})
        if not handbook._same_subject(ctx,q,row):
            d.discard()
            return d.say("指明的范围与声明没有对应。预览已关闭，未写入。")
        role=next((role for role,pat in handbook.PROOF_WORDS.items() if re.search(pat,q)),"data")
        if role not in row["proof"]:
            return d.say("这组只有手册声明，没有实物身份依据。")
        old=d.view["manualReview"]
        review["quoted"]=idx
        d.proofs=[dict(doc=row["doc"],sha256=row["sha256"],index=row["proof"][role])]
        analysis.reference(d)
        d.view.update(manualReview=dict(old,mode="quote",position=d.view["note"],declarations=[]),
                      choices=[dict(title=label,say=label) for label in ("返回预览","取消" if active(d) else "返回图面")])
        return d.say("已回查本组第 "+str(idx+1)+" 行的"+handbook.PROOFS[role]+"。仍未写入。")
    if browsing:
        return
    # A new question or narrowed request must not fall through to generic
    # pagination or leave a previous whole-document approval live.
    d.discard()
    d.review=None
    return d.say("已放弃整份参数表预览。没有写入，可重新指定要查的资料。")
