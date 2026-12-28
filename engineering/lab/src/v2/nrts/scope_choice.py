"""Resolve operating scopes only against exact fields of authorized registers."""
import re
from collections import defaultdict

from .schedule import CONTEXT


NAMES = dict(system="系统", revision="版本", configuration="构型", condition="工况", basis="依据")
# This representation also preserves optional, empty cells. It is only a selector,
# never an authorization token. The worker resolves it again from its own snapshot.
PREFIX = "建立整机拓扑，指定范围为"
EXACT = PREFIX + "，".join(NAMES[k]+r"“([^”]*)”" for k in CONTEXT)
UNSURE = "未能唯一核对这些条件。请按资料中的名称说明版本、构型或工况。"
MULTIPLE = "存在多个可能范围，不能把它们合成一台整机。"
MISSING = "没有同时符合这些条件的记录。不会改用其他版本或工况。"


def command(row):
    return PREFIX+"，".join(NAMES[k]+"“"+row["scope"][k]+"”" for k in CONTEXT)


def subset(rows, fields):
    return [r for r in rows if all(r["scope"][k]==v for k,v in fields.items())]


# Remove whole task phrases, never arbitrary digits or unknown names.
LABEL = r"设计版本|部件修订|依据类型|工程版本|系统编号|资料类型"
REQUEST = re.compile(
    r"帮(?:我|忙)|麻烦|能不能|我(?:想要|希望|想|要)|请|能否|能|再|先|就|只|仍然|继续|还是|直接|按(?:照)?|根据|依照|基于|从|用|以|采用|选(?:择)?|"
    r"生成|建立|构建|更新|还原|创建|重建|重新检查|重新|复核|核对|重算|建模|建$|设计资料|一键|受影响|"
    r"当前|已有|现有|已导入|已授权|目录|这一批|这些|这份|这组|这个|同一|这批|所有|全部|刚才|"
    r"系统结构|系统|工程|整机|拓扑|连接|设备清单|接线表|接线|设备|资料|结构|关系|模型|草稿|"
    r"查看|看一下|看看|看|显示|打开|转到|改成|改用|换到|换成|切换到|切到|版本|构型|配置|工况|依据|条件|阶段|情况|记录|数据|"
    r"里面|中的|对应|一下|以及|哪个|是|和|与|下|的|来|为|在|而|那|个|吧|呢|吗|时|组|中|图|这|页|本|"
    r"[\s,，:：。；;、“”「」'‘’\x22·/？！!?]+"
)


def fields(rows, text):
    """Only accept a complete selection. A partial match never authorizes a fallback."""
    q=text.strip()
    if m:=re.fullmatch(EXACT,q):
        return dict(zip(CONTEXT,m.groups())), ""
    if q.startswith(PREFIX) or re.search(r"不要|不许|未用|不含|除了|排除|取消|别用|不能|不要用|暂不|无须|禁止",q):
        return {}, UNSURE
    # Words in the verb phrase are not assignments. In particular ‘设计版本’
    # cannot select the design records over observed ones.
    q=re.sub(r"建立整机拓扑|一键建立|建立整机|生成整机|构建整机|重建整机|建立工程|从设备清单建模|"+LABEL," ",q)
    options=defaultdict(set)
    for row in rows:
        for k,word in row["scope"].items():
            if word:
                options[word].add(k)
    matches=[]
    for word,ks in options.items():
        pattern=re.escape(word)
        if re.match(r"[A-Za-z0-9_]",word):
            pattern=r"(?<![a-zA-Z0-9_])"+pattern
        if re.search(r"[A-Za-z0-9_]$",word):
            pattern+=r"(?![a-zA-Z0-9_])"
        for hit in re.finditer(pattern,q,re.I):
            matches.append((hit.start(),hit.end(),word,ks))
    selected={}
    start=0
    rest=[]
    # Never silently prefer one field or spelling in a case-insensitive collision.
    for a,b,word,keys in sorted(matches,key=lambda r:(r[0],-r[1])):
        if a<start:
            if b>start or b==start and any(q[a:b].casefold()==v.casefold() and word!=v
                                           for v in selected.values()):
                return {},UNSURE
            continue
        if len(keys)!=1:
            return {},UNSURE
        key=next(iter(keys))
        if key in selected and selected[key]!=word:
            return {},MULTIPLE
        selected[key]=word
        rest.append(q[start:a])
        start=b
    rest.append(q[start:])
    if REQUEST.sub("", " ".join(rest)).strip():
        return {},UNSURE
    return selected,""


def resolve(rows, text, previous=None, *, replace=False):
    filters,error=fields(rows,text)
    prior=previous or {}
    if not error and not replace and any(k in prior and prior[k]!=v for k,v in filters.items()):
        error="新条件和刚才的选择不同。可以说改用哪一版，或重新查看全部范围。"
    if error:
        return prior,subset(rows,prior),error
    selected=dict(prior,**filters)
    available=subset(rows,selected)
    if not available:
        return prior,subset(rows,prior),MISSING
    return selected,available,""
