"""Scope one *trial* over repeated image workloads on one budget.

The number of workloads is supplied by the caller. It is never inferred from
ports, names, the drawing, or the number of FlowUsages in the selected model.
"""
import re

from .kernel import require

FIELD="sharedStreams"
YES=re.compile(r"(?:是|对|是的|没错|对的|(?:三项|三个条件|以上|这三项|上述|条件)?(?:全都|全部|都)(?:成立|满足|是|符合|对))[。！!]?")
NO=re.compile(r"(?:不|不是|不对|不是的|不全是|不满足|不符合|不全对|并非如此|条件不符|不是同时|不共用|不一样|不是同工况)[。！!]?")
LIMIT=r"(?:最多|最大|上限|能带|能跑|能传|可带|可跑|支持|容纳|承载).{0,12}(?:几|多少)\s*路|(?:最多|最大|上限).{0,5}路数|路数上限"
SAME=(r"(?:分辨率[、和，, ]*位(?:宽|深)[、和，, ]*帧率|参数|工况|图像规格和帧率)(?:都|全都|完全|均|是|也)*(?:相同|一样|一致)|"
      r"同工况|同一工况|相同工况|同样(?:的)?工况|同样(?:的)?参数|条件完全相同|相同(?:的)?参数|每路(?:都|完全)?(?:相同|一样)")
TOGETHER=r"同时|并发|同步发送|一起(?:发|传|跑)|并行发送"
SHARE=r"共享|共用|共走|同一条链路|合用|共用一条"
FOLLOW=LIMIT+r"|分时|轮流|错峰|不同时|不并发|不(?:再)?共用|不(?:再)?共享|不一样|不同工况|非同工况|(?:几|多少|双|多|单|[零一二三四五六七八九十百两0-9])\s*路(?!径|由)|路数|"+SAME+"|"+TOGETHER+"(?:发送|共用|共享)|"+SHARE+r"(?:净带宽|这条|一条|同一)"
COUNT=re.compile(r"(?<![0-9a-zA-Z.第同每])([0-9]{1,6}|单|双)\s*路(?!径|由)")
REPLACE=re.compile(r"(?:总)?路数\s*从\s*([0-9]{1,6})\s*路?\s*"
                   r"(?:调到|调整为|改(?:成|到|为)|调为|降至|升至|提高到|降到|增至)\s*([0-9]{1,6})(?![a-zA-Z0-9.])(?:\s*路)?")
ASSIGN=re.compile(r"(?:总)?路数\s*(?:调整为|改为|调到|改到|改成|换成|设成|设为|为|是|[:：=])?\s*([0-9]{1,6})(?![a-zA-Z0-9.])(?:\s*路)?")
UNKNOWN=r"(?:路数(?:还|暂时|现在|改成|改为|也|是|为|仍|都|[:：= ]|目前)*(?:不确定|不清楚|未定|不知道|未知|待定|未测|没定|待确认|不明|没确定)|(?:撤回|清空|不再沿用|取消|删除)(?:先前|上次|原来|刚才|这个|的)*路数)"
CONFLICT=(r"(?:不|非|并非|没有|无法|未必|不能|不再|不一定|不是|未确认|不确定|不知道)(?:能|会|是|都|完全|否|是否|能否)*"
          r"(?:同时|并发|共享|共用|合用|同步|并行|同一|同工况|相同|一样|一致)|不同|"
          r"(?:同时|并发|共享|共用|同工况|相同|一样|一致)(?:与否|还没确定|未知|不确定|待定)|"
          r"(?:非|不|不是|并非|不用|不要|不止|不是只有|超过|少于|小于|大于|最多|多于)\s*(?:单|双|[0-9]+)\s*路|"
          r"(?:有没有|是否|是不是|能否)(?:都|完全|用的|为|是|按|算)*(?:同工况|相同|一致|同时|并发|共享|共用)|"
          r"各不相同|分别|各自|(?:净带宽|带宽|容量)(?:每路|各)|各(?:有|为|用|占)|单独(?:占用|使用|传输)|独享|分时|轮流|交替|错峰|错开|不并发|"
          r"(?:各路|每路|每一路|每条)(?:可用|各有|都有|的)?(?:净|总|有效)?(?:带宽|容量)|"
          r"(?:另|再)(?:加|增加)|至少|不超过|不低于|大约|约为|左右|差不多|去掉[0-9]+路|(?:多|少|增|减|加|删)[0-9]+\s*路")
LABELS={"单":"1","双":"2"}


def valid_count(s):
    require(type(s) is str and re.fullmatch(r"[1-9][0-9]{0,5}",s),
            "assistant.scenario","positive identical stream count")


def split(q,prior,offered):
    """Return the remaining numeric question, confirmed multiplicity and an optional clarification."""
    old=prior.get(FIELD)
    def replace(match):
        require(old==match[1],"assistant.scenario","previous stream count")
        return "路数改为"+match[2]+"路"
    q=REPLACE.sub(replace,q)
    values=COUNT.findall(ASSIGN.sub(" ",q)) + ASSIGN.findall(q)
    limit=bool(re.search(LIMIT,q))
    unknown=bool(re.search(UNKNOWN,q))
    if not (values or limit or old or offered or re.search(r"多路|路数|[0-9]+\s*路",q)):
        return q,None,None
    require(not ((offered or old) and NO.fullmatch(q)),"assistant.scenario","sharing denied")
    require(not re.search(CONFLICT,q) and not re.search(
            r"第\s*[0-9零一二三四五六七八九十百两]+\s*路|[.负\-−]\s*[0-9]+\s*路|[0-9]\s*(?:或|或者|到|至|/|～|~)\s*[0-9]+|[0-9]\s*、\s*[0-9]+\s*路",q),
            "assistant.scenario","incompatible or ambiguous workloads")
    leftover=COUNT.sub(" ",ASSIGN.sub(" ",re.sub(UNKNOWN," ",q)))
    require(not re.search(r"路数|[0-9]+\s*路(?!径|由)",re.sub(LIMIT," ",leftover)),
            "assistant.scenario","unrecognised stream count")
    require(len(values)<=1 and not (values and unknown),"assistant.scenario","competing stream counts")
    token=values[0] if values else None
    n=LABELS.get(token,token)
    if n:
        valid_count(n)
    if n=="1":
        return COUNT.sub(" ",ASSIGN.sub(" ",q)),None,None
    if unknown:
        return re.sub(UNKNOWN," ",q),None,dict(count=None)
    if not n and old and not re.search("多路",q):
        n=old
    if not n and offered and not re.search("多路",q):
        n=offered.get("count")
    if n:
        valid_count(n)
    # A ceiling query is always hypothetical. It cannot settle a previously
    # unanswered question about the actual number of concurrent sources.
    if not n and not offered and limit:
        return re.sub("多路", " ", q),None,None
    assured=all(re.search(p,q) for p in (SAME,TOGETHER,SHARE))
    if offered and offered.get("count") and YES.fullmatch(q):
        assured=True
    explicit_change=bool(values and re.search("路数|换成|改成|改为|调为|改到|变为|切到|改回|换回",q))
    carry=old and (not values or explicit_change) and not re.search("多路",q)
    pending=None if n and (assured or carry) else dict(count=n)
    # Strip only explicit count terms and declarations that specifications
    # are identical. Numerical inputs and unsupported operators stay visible.
    rest=re.sub(SAME," ",q)
    rest=COUNT.sub(" ",ASSIGN.sub(" ",rest))
    rest=re.sub(r"多路", " ",rest)
    rest=re.sub(r"(?:共享|共用|合用)(?:同一条链路的|同一份|这份|上述|之前的|当前的|同一|相同的)?(?:可用)?(?:净|总|有效)?带宽(?=\s*(?:[，,。!！?？]|$|吗|呢|够|一起))",
                " ",rest)
    return rest,n if not pending else None,pending


def clarify(pending):
    if not pending.get("count"):
        return "还缺路数。请说明同时传几路，各路的分辨率、位深和帧率是否相同，是否共用一个净带宽。"
    return (f"这 {pending['count']} 路分辨率、位深和帧率都一样，且同时共用这份净带宽吗？"
            "我会等你说明后再合计。")
