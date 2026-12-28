"""Parse one frame scenario. A replaced or withdrawn field never inherits its previous value."""
from fractions import Fraction
import re

from .kernel import require
from . import frame_sharing as sharing

MISSING={"width":"宽度","height":"高度","bits":"每像素位数","fps":"每秒帧数","capacity":"可用净带宽"}
MAXIMUM=r"最高帧率|最大帧率|最多.{0,8}帧|每秒.{0,4}最多|最多能跑|整帧上限|帧率上限|能到多少帧|极限帧率|每秒(?:支持|能达到|可以跑|能跑)?多少帧|最高.{0,8}多少帧"
MARGIN=r"余量|裕量|带宽差|缺多少|相差多少|还差|还能多|超出多少|多大缺口|剩多少|剩余带宽"
WHY=r"怎么(?:算|得|计算)|如何(?:算|计算)|怎么算的|计算(?:依据|过程|细节|原理|式|公式)|公式|算式|依据是什么|用了哪些数值|每帧.{0,4}多少(?:位|比特)"
FRESH=r"换一组|另一组|换个场景|新工况|(?:重置|清空)(?:所有|全部|刚才|工况|条件|输入|上次|$)|不再沿用|重新开始|重新调查|从头调查"
FOLLOW=r"(?<![a-zA-Z0-9])[248][kK](?![a-zA-Z0-9])|压缩|多路|双路|通道|打包|拼接|降采样|帧|位深|位宽|带宽|换(?:个|成其他|个新)设备|码率|吞吐|吞吐量|像素|分辨率|[0-9]\s*(?:[xX×*]|位|比特|[bB]it)|吉比特|兆比特|[GM][bB](?:ps|it/s)|fps|宽度|高度|"+MARGIN+"|"+MAXIMUM+"|"+FRESH+"|"+sharing.FOLLOW
POS=r"(?:只有|仅有|只剩|仅剩|修改为|调为|调整为|换成|改为|改到|改成|调整到|变为|变成|设为|设置成|调到|提高至|提到|提高到|降到|降低至|降至|改回|设成|为|是|等于|达|到|用|[=：:])?"
LENGTH=r"[0-9]{1,6}"
RATE=r"[0-9]{1,5}(?:\.[0-9]{1,4})?"
SIZE=re.compile(r"(?<![\d.])("+LENGTH+r")\s*(?:[xX×*]|乘以|乘)\s*("+LENGTH+r")(?![\d.])")
NET=r"(?:可用净带宽|有效带宽|净带宽|净容量|净传输速率)"
BANDUNIT=r"(Gbit/s|Gbps|吉比特每秒|吉比特/秒|兆比特每秒|兆比特/秒|Mbit/s|Mbps)"
CAPACITY=re.compile(NET+r"\s*"+POS+r"\s*([0-9]{1,7}(?:\.[0-9]{1,6})?)\s*"+BANDUNIT+r"(?![a-zA-Z0-9/])")
BAD=r"无法确定|没确定|未确定|还不知道|未测|不详|未知|不确定|未定|不清楚|没有给|待定|待确认|不采用|不能用|不再|撤回|取消|清空|重置|清除|没给|去掉|留空|删除|不记得|暂缺|暂时不知|待测|没有测|拿掉"
FIELDS={
    "width":r"图像宽度|图像宽|横向像素|宽度|(?<![带位])宽(?!带|度|比)",
    "height":r"图像高度|图像高|纵向像素|高度|高(?=\s*[为是=:：0-9])",
    "size":r"分辨率|画幅|图像尺寸|宽高|[0-9]\s*[xX×*]\s*[0-9]|(?<![0-9A-Za-z])(?:2|4|8)[kK](?![0-9A-Za-z])",
    "bits":r"每像素(?:的)?(?:位数|比特数)?|位宽|位深|量化位|采样位数|(?:\d|[零一二三四五六七八九十])\s*(?:位|比特|bits?)",
    "fps":r"帧率|帧频|每秒.{0,10}帧|帧数|(?<!每)帧(?!数据|大小|载荷|图像)|fps",
    "capacity":r"带宽|净容量|净传输速率|(?:[GM]([bB]ps|[bB]it/s)|吉比特|兆比特|吉字节|兆字节)",
}
NUMBER={"width":LENGTH,"height":LENGTH,"bits":r"[0-9]{1,3}","fps":RATE}
LABEL={"width":FIELDS["width"],"height":FIELDS["height"],
       "bits":r"位宽|位深|每像素位数|每像素比特数","fps":r"帧率|帧频|每秒帧数"}
EXPLICIT={"fps":r"(?<![\d.])("+RATE+r")\s*(?:fps(?![a-zA-Z0-9/])|帧(?:/秒|每秒)?)",
          "bits":r"(?<![\d.])([0-9]{1,3})\s*(?:位(?!数|宽)|比特(?!每秒|/秒)|bits?(?:/pixel)?(?![a-zA-Z0-9/]))"}


def validate(values):
    require(type(values) is dict and values.keys()<=MISSING.keys()|{"scale",sharing.FIELD}
            and ("capacity" in values)==("scale" in values),"assistant.scenario","invalid fields")
    for k,s in values.items():
        if k==sharing.FIELD:
            sharing.valid_count(s)
        elif k=="scale":
            require(type(s) is int and s in (10**6,10**9),"assistant.scenario","network units")
        else:
            p=NUMBER.get(k,r"[0-9]{1,7}(?:\.[0-9]{1,6})?")
            require(type(s) is str and re.fullmatch(p,s) and Fraction(s)>0,"assistant.scenario",k)


def _unknown(q):
    cleared=set()
    for seg in re.split(r"[,，。;；、\n]|但是|不过|而且",q):
        if re.search(BAD,seg):
            cleared.update(k for k,pat in FIELDS.items() if re.search(pat,seg))
    return cleared


def _counts(q):
    """Read ordinary spoken counts up to 999 only immediately before explicit units."""
    digits="零一二三四五六七八九"
    def exact(match):
        num=match[0].replace("两","二").replace("〇","零")
        def below(v):
            if len(v)==1 and v in digits:
                return digits.index(v)
            m=re.fullmatch("([一二三四五六七八九]?)十([一二三四五六七八九]?)",v)
            if m:
                return (digits.index(m[1]) if m[1] else 1)*10+(digits.index(m[2]) if m[2] else 0)
        if "百" in num:
            m=re.fullmatch("([一二三四五六七八九])百(零[一二三四五六七八九]|[一二三四五六七八九]十[一二三四五六七八九]?)?",num)
            if m:
                return str(digits.index(m[1])*100+(below(m[2].lstrip("零")) if m[2] else 0))
        elif (v:=below(num)) is not None:
            return str(v)
        return match[0]
    return re.sub(r"(?<![0-9第点零一二三四五六七八九十百千万〇两])"
                  r"[零〇一二三四五六七八九十百两]+(?=\s*(?:帧|位(?!数|宽)|吉比特|兆比特|比特|像素|路(?!径|由)))",exact,q)


def _replace(q,prior):
    """In an explicit 'from X to Y', X must agree with the preceding dialog."""
    for k,unit in (("fps",r"帧/秒|帧每秒|帧|fps"),("bits",r"位|比特|bits?"),
                   ("width","像素"),("height","像素")):
        pattern=(r"("+LABEL[k]+r")\s*从\s*("+NUMBER[k]+r")\s*(?:"+unit+r")?\s*"
                 r"(?:调到|调整为|改(?:成|到|为)|调为|降至|升至|提高到|降到|增至)\s*(?=\d)")
        def change(m):
            require(k in prior and Fraction(prior[k])==Fraction(m[2]),"assistant.scenario","previous "+k)
            return m[1]+"改成"
        q=re.sub(pattern,change,q)
    return q


def parse(q,prior):
    values,pending=request(q,prior)
    require(not pending,"assistant.scenario","unconfirmed stream assumptions")
    return values


def request(q,prior,offered=None):
    """Keep incomplete sharing assumptions separate from usable numeric input."""
    validate(prior)
    require(type(q) is str and len(q)<=1500,"assistant.scenario","input")
    q=_replace(_counts(q),prior)
    require(not re.search(r"(?<![A-Za-z0-9])[-−]\s*\d",q),"assistant.scenario","negative input")
    fresh=re.search(FRESH+"|^(?:请|帮我)?调查",q)
    values={} if fresh else prior.copy()
    q,n,pending=sharing.split(q,values,None if fresh else offered)
    values.pop(sharing.FIELD,None)
    if n:
        values[sharing.FIELD]=n
    assumptions=re.sub(r"不压缩|无压缩|未压缩|非压缩|单通道|单路|一路|(?<![0-9])1\s*(?:路|通道)","",q)
    require(not re.search(r"压缩|打包|通道|多路|[二两三四五六七八九十0-9]\s*路|并发相机|降采样|双路|交织|拼接|多相机|[0-9]\s*台相机",assumptions),
            "assistant.scenario","compressed or multiplexed input")
    clear=_unknown(q)
    found={k:set() for k in MISSING}
    require(not re.search(r"\d\s*[xX×*]\s*\d+\s*[xX×*]\s*\d",q),"assistant.scenario","unlabelled third factor")
    size=set(SIZE.findall(q))
    require(len(size)<=1,"assistant.scenario","competing sizes")
    if size:
        x,y=size.pop()
        found["width"].add(x)
        found["height"].add(y)
    for k,pattern in EXPLICIT.items():
        found[k].update(re.findall(pattern,q))
    for k,label in LABEL.items():
        # A labelled count may omit its unit but must end at a complete token.
        pattern=r"(?:"+label+r")\s*"+POS+r"\s*("+NUMBER[k]+r")(?![a-zA-Z0-9./×*]|字节|兆|万|千|倍|左右|到)"
        found[k].update(re.findall(pattern,q))
    net=set(CAPACITY.findall(q))
    require(len(net)<=1,"assistant.scenario","competing bandwidths")
    if net:
        value,unit=net.pop()
        require(len(re.findall(r"[0-9]\s*(?:[GM][bB](?:ps|[iI]?[tT]/s)|吉比特|兆比特|吉字节|兆字节)",q))<=1,
                "assistant.scenario","competing units")
        found["capacity"].add(value)
        values["scale"]=10**6 if unit.startswith(("M","兆")) else 10**9
    # A question about the limit does not replace the requested operating fps.
    mentions={k for k,pattern in FIELDS.items() if re.search(pattern,q)}
    if re.search(MAXIMUM,q) and not re.search(r"(?:改|调|设|换|变|降|提高)[至成为到]?\s*\d",q):
        mentions.discard("fps")
    if (re.search(r"够不够|够吗|够用|是否足够|是否满|能否满足|还有多少|有多大|是多少|怎么样|怎么算|合适吗|多大|上限是多少",q)
            and not re.search(r"\d|改变|调整|改为|改成|修改|提高|降至|翻倍|减半|换成|标称|理论",q)):
        mentions.difference_update({"capacity","fps","bits","height","width"})
    if re.search(MARGIN+"|"+sharing.LIMIT,q) and not re.search(NET+r"\s*"+POS+r"\s*\d|[GgMm][Bb]ps",q):
        mentions.discard("capacity")
    if re.search(r"(?:GB|MB|KB|字节)(?:ps|/s|每秒|/秒)?",q) and "capacity" not in mentions:
        require(False,"assistant.scenario","unlabelled byte count")
    if re.search("宽高",q):
        mentions.discard("width")
    if "size" in mentions or "size" in clear:
        mentions.update(("width","height"))
        if "size" in clear:
            clear.update(("width","height"))
    require(not re.search(r"\d\s*(?:或(?:者)?|至|到|~|～|/|-)\s*\d",q),"assistant.scenario","range")
    for k,options in found.items():
        require(len(options)<=1,"assistant.scenario",k)
        if k in clear or k in mentions and not options:
            values.pop(k,None)
            if k=="capacity":
                values.pop("scale",None)
        elif options:
            v=options.pop()
            values[k]=str(int(v)) if "." not in v else v
    validate(values)
    return values,pending


def question(q):
    if re.search(sharing.LIMIT,q):
        return "streams"
    if re.search(MAXIMUM,q):
        return "ceiling"
    if re.search(MARGIN,q):
        return "margin"
    if re.search(WHY,q):
        return "formula"
    return "evaluate"


PICK=re.compile(r"(?:先|我想|我要|选择|看看|看|选|查|分析|调查|请|就|是|用|选中)*(?:本组)?第\s*([一二三四1-4])\s*(?:项|条|个)(?:流|数据流|传输)?(?:吧|呢)?$")


PAGE=re.compile(r"(?:(?:查看|看|请|再|返回|给我|翻到|看看))*(上|下|前|后)一?(?:批|组|页)(?:数据流|流|呢|吧)?$")


def reply_to_choice(q,work):
    if not work.get("options"):
        if work.get("sharingQuestion"):
            return bool(sharing.YES.fullmatch(q) or sharing.NO.fullmatch(q))
        if work.get("scenario",{}).get(sharing.FIELD) and sharing.NO.fullmatch(q):
            return True
        return False
    return PAGE.fullmatch(q) or PICK.fullmatch(q) or any(q in (s,s.split("::")[-1]) for s in work["options"])


def choose(index,q,prior,names,earlier):
    """Scope a local inquiry. An explicit endpoint must never be discarded in favor of a previous pair."""
    from .store import lineage
    for uid,item in index.items.items():
        if names and not item.get("anonymous") and item["name"] in names:
            index.labels[names[item["name"]]].add(uid)
    kinds=("part","port","connection")
    if (page:=PAGE.fullmatch(q)) and earlier.get("options"):
        start=earlier.get("offset",0)
        offset=start+(-4 if page[1] in ("前","上") else 4)
        return dict(intent="capacity",pair=prior.get("pair",[]),query="evaluate",offset=max(0,offset),fromOptions=True)
    chosen=reply_to_choice(q,earlier)
    if pick:=PICK.fullmatch(q):
        options=earlier.get("options",[])
        rank=int(pick[1]) if pick[1].isdigit() else "一二三四".index(pick[1])+1
        require(rank<=len(options),"assistant.frame_scope","not a visible option")
        q=options[rank-1]
    seen=index.mentions(q,kinds)
    if earlier.get("blocked") in ("assistant.frame_scope","assistant.ambiguous") or "options" in earlier:
        require(seen or re.search(r"重新调查|调查采集链|查整机|调查当前|整个系统",q),
                "assistant.frame_scope","select a stream before supplying a new scenario")
    explicit=[uid for uid in seen if index.items[uid]["kind"]=="connection"]
    require(len(explicit)<=1 and all(index.items[k]["metaclass"]=="FlowUsage" for k in explicit),
            "assistant.frame_scope","not one declared flow")
    ids=[x for x in seen if x not in explicit]
    residual=q
    for label,keys in sorted(index.labels.items(),key=lambda entry:-len(entry[0])):
        if label and keys.intersection(seen):
            residual=residual.replace(label," ")
    # Unit spellings are not object names. Unknown codes or an unmatched
    # endpoint must not turn a question about a new target into the old result.
    residual=re.sub(r"[GM](?:[bB]ps|[bB]it/s)|bits?(?:/pixel)?|fps|[0-9]\s*[xX]\s*(?=[0-9])|[248][kK](?![a-zA-Z0-9])"," ",residual)
    require(not re.search(r"[a-zA-Z_]|不存在|找不到|别的板|板卡|主板|驱动板|处理板|传感板|转接板|控制器|接收器|摄像头|传感器|"
                          r"记录器|换(?:个|成其他|个新)设备|(?:另一|其他|其他的|别的)(?:系统|设备|对象)|[一-龥]{1,8}(?:板|模块|芯片|端口|相机)(?!间|层)|其他(?:流|设备)|另一(?:条流|端|台|个设备)",residual),
            "assistant.frame_scope","unmatched object")
    # A qualified port is one end. Keep a separate owner when the question
    # explicitly asks about a path between parent and child.
    if not re.search(r"之间|连接到",q):
        merged=[]
        for uid in ids:
            if merged and merged[-1] in lineage(index.items,uid)[1:]:
                merged.pop()
            merged.append(uid)
        ids=merged
    require(len(ids)<=2,"assistant.frame_scope","too many endpoints")
    if len(ids)<=1 and re.search(r"从.{0,60}(?:传到|送到|发送到|到|至)|到.{1,30}(?:板|端口|模块|之间)",q):
        require(False,"assistant.frame_scope","one endpoint missing")
    scope=dict(intent="capacity",pair=ids,query=question(q))
    if explicit:
        scope["flow"]=explicit[0]
        if chosen and index.items[explicit[0]]["path"] in earlier.get("options",()):
            scope["fromOptions"]=True
    if not seen and prior.get("intent")=="capacity" and not re.search(FRESH+r"|改查|调查采集链|^(?:请|帮我)?调查",q):
        if prior.get("flow"):
            scope["flow"]=prior["flow"]
        scope["pair"]=prior.get("pair",[])
        scope["continueScenario"]=True
    return scope
