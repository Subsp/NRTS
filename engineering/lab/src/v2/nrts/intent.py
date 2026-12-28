"""Conservative local instruction parser. Never use a partial name to edit an element."""
from collections import defaultdict
import re

from .kernel import Problem, require

UNITS = {"伏":"V","伏特":"V","瓦":"W","瓦特":"W","安":"A","安培":"A","毫米":"mm","米":"m",
         "开尔文":"K","秒":"s","千克":"kg","赫兹":"Hz","帕":"Pa","牛":"N"}
FACETS = {"电气":"electrical","电子":"electrical","机械":"mechanical","光学":"optical",
          "数据":"data","流体":"fluid","热学":"thermal","软件":"software","通信":"communication",
          "物理":"physical","结构":"structure","接口":"interface","行为":"behavior",
          "功能":"function","能量":"energy","有向流":"flow","需求":"requirement"}
EDIT_WORDS = r"定义(?:一(?:个|组|种|条))?(?:部件|模块|器件|载荷|传输类型|数据类型|端口类型|接口|规则|约束)|增设|删掉|调到|设成|设置为|调整到|迁移到|新建|新增|创建|添加|增加|移除|删除|移到|移入|移动到|命名为|更名为|改名|改成|改为|调为|调整为|修改为|设为|改至"
DONT = r"不要|不许|禁止|取消|暂不|不修改|如果|假如|能否|可以吗|是否|怎么|如何|为什么"


def clean(text):
    return text.strip().strip("。 ，：；;、,？?!！\t\r\n").strip("‘’“”\"'「」\x60").strip()


def is_help(text):
    """Match the whole greeting/capability question, never an operation on an object."""
    q=re.sub(r"[\s，,、。！!？?]+","",text).casefold()
    greeting=r"(?:你好呀?|您好|嗨|哈喽|hello|hi|在吗|在不在)"
    if re.fullmatch(greeting,q):
        return True
    q=re.sub(r"^(?:"+greeting+r")?(?:请问|麻烦|我想知道|请|想了解)?","",q)
    q=re.sub(r"(?:呢|吗|呀|啊|吧|(?<!什)么)$","",q)
    return bool(re.fullmatch(
        r"(?:帮助|使用说明|使用方法|你是谁|你是(?:干|做)(?:什么|啥)的|"
        r"(?:怎么|怎样|如何)(?:使用|用)(?:这个|这位)?(?:助手|软件|系统|工具|你|本软件)?|"
        r"(?:你|您|助手|这里|我(?:在这里)?)?(?:都)?(?:可以|能|会|能够|还能|还可以)?(?:让我|让你|帮我|帮忙|为我)?"
        r"(?:都)?(?:做|干|查|查看|看|提供|处理|帮忙做|操作|帮|支持)(?:些|点|点儿|一些)?(?:什么|哪些|啥|什么样的|哪类)"
        r"(?:事|事情|工作|工程操作|任务|功能|操作|问题|帮助|忙|内容|服务)?|"
        r"(?:你|这里|系统|助手|您)?(?:都)?(?:有|支持|具备)(?:哪些|什么|哪些可用的|啥)(?:功能|用途|本事|能力|用|作用)|"
        r"(?:可以|能|请|给我|帮我|自我)?(?:介绍|说|讲)(?:一下|下|说|讲)?(?:你|你自己|自己|你的功能|你的能力|功能|能做什么))",q))


class Index:
    def __init__(self, state, target):
        self.items = state["items"]
        self.target = target
        origin=self.items.get(target,{}).get("file")
        self.scope_file=origin if origin and any(a["file"]==origin for a in state.get("assemblies",{}).values()) else None
        self.labels = defaultdict(set)
        for uid,e in self.items.items():
            if not e.get("anonymous"):
                for key in (e["name"],e["path"],e["path"].replace("::",".")):
                    self.labels[key].add(uid)
        for b in state["bindings"].values():
            for link in b["links"]:
                if link.get("origin")=="project" and link.get("label") and link["id"] in self.items:
                    self.labels[link["label"]].add(link["id"])
                if (link.get("origin")=="schedule" and link.get("role")=="PartUsage"
                        and link.get("externalId") and link["id"] in self.items):
                    self.labels[link["externalId"]].add(link["id"])

    def resolve(self, label, kinds=()):
        label=clean(label)
        if label in ("","选区","当前选区","当前","当前对象","当前模块","这里","此处","当前参数","它","该对象"):
            found = {self.target}
        elif label in self.items:
            found = {label}
        else:
            found = self.labels.get(label, set())
        options = sorted(i for i in found if i in self.items and (not self.scope_file or self.items[i]["file"]==self.scope_file) and (not kinds or self.items[i]["kind"] in kinds))
        require(options, "assistant.missing", label)
        require(len(options)==1, "assistant.ambiguous", [self.items[i]["path"] for i in options[:6]])
        return options[0]

    def mentions(self, q, kinds):
        candidates = []
        for label, ids in self.labels.items():
            if not label or label not in q or not any(self.items[i]["kind"] in kinds for i in ids):
                continue
            for m in re.finditer(re.escape(label),q):
                if re.fullmatch(r"[A-Za-z0-9_]",label[0]) and m.start() and re.match(r"[A-Za-z0-9_]",q[m.start()-1]):
                    continue
                if re.fullmatch(r"[A-Za-z0-9_]",label[-1]) and m.end()<len(q) and re.match(r"[A-Za-z0-9_]",q[m.end()]):
                    continue
                candidates.append((m.start(),-len(label),label))
        result, until = [], 0
        for pos,size,label in sorted(candidates):
            if pos>=until:
                uid = self.resolve(label,kinds)
                if uid not in result:
                    result.append(uid)
                until=pos-size
        return result

    def pair(self,q,prior=None,ports=False):
        kinds=("port",) if ports else ("part","port")
        found=self.mentions(q,kinds)
        if not found and prior and len(prior)==2 and set(prior)<=self.items.keys():
            return prior
        if len(found)==1 and self.target!=found[0] and self.items[self.target]["kind"] in kinds:
            found.insert(0,self.target)
        require(len(found)==2,"assistant.endpoints",len(found))
        return found

    def commands(self,q,names=None):
        from .edit_request import Request
        return Request(self,names).commands(q)


def plan(state, claim, *, names=None):
    q=clean(claim["question"])
    target=claim["target"]
    if "issue" in target:
        return dict(intent="issue")
    if "design" in target:
        return dict(intent="board")
    previous=claim.get("previous") or {}
    earlier=previous.get("reply",{}).get("work",{})
    prior=earlier.get("plan",{})
    index=Index(state,target["id"])
    def has(pattern):
        return re.search(pattern,q,re.I)
    if is_help(q):
        return dict(intent="help")
    if (has(r"一键建立|(?:生成|建立|构建|还原|创建|重建|更新|复核).{0,18}(?:整机|系统结构|接线|拓扑)|从设备清单建模")
            or prior.get("intent")=="assembly" and has(r"构型|工况|版本|[RrVv][0-9]")) and not has(DONT):
        return dict(intent="assembly")
    if has("生成状态机|建立状态机|提取流程|构建状态机|生成流程|解析流程|流程建模|提取状态机"):
        return dict(intent="procedure")
    from .manual_query import recognizes
    if recognizes(q):
        return dict(intent="manual")
    if has("补读|补齐|核对手册|匹配手册|查找缺少|补查|补全|查验工况"):
        return dict(intent="followup",query=q)
    from . import frame_input
    update_scenario=prior.get("intent")=="capacity" and (has(frame_input.FOLLOW+"|"+frame_input.WHY)
                                                        or frame_input.reply_to_choice(q,earlier))
    if update_scenario or has("瓶颈|吞吐|采集链") or has("帧率|码率|带宽") and not has(EDIT_WORDS):
        return frame_input.choose(index,q,prior,names,earlier if prior.get("intent")=="capacity" else {})
    if (has(EDIT_WORDS) or has(r"^(?:(?:帮我|请|我想|你帮我)\s*)*(?:用|通过|使用|采用).+?连接.+?(?:叫|命名|取名|名为)")) and not has(DONT):
        return dict(intent="edit",commands=index.commands(q,names))
    if has("接口核验|核验接口|接口参数|配合公差|兼容性|是否适配"):
        return dict(intent="channels")
    if has("电流|电功率|额定|稳态|堵转|启动|过载|瞬态"):
        phase="stall" if has("堵转") else "startup" if has("启动|瞬态") else "steady"
        return dict(intent="series",phase=phase,pair=index.pair(q,prior.get("pair")))
    if has("路径|追踪|追溯连接|怎么连|关系|之间|相连|直连|连通|共同网络|中间经过|同网|通路|从.*到|到.*的连接"):
        return dict(intent="route",mode="flow" if has("流向|有向|数据流") else "structure",pair=index.pair(q,prior.get("pair")))
    if has("切换|打开|视图|高亮|聚焦|放大|定位|显示"):
        ids=index.mentions(q,("part","port","connection"))
        require(len(ids)<=1,"assistant.endpoints",len(ids))
        return dict(intent="focus",focus=ids[0] if ids else target["id"],
                    facet=next((v for k,v in FACETS.items() if k in q),"structure"))
    if has("约束|违反|不满足|风险|合规|可行|检查模型"):
        return dict(intent="rules")
    if has("原文|资料|检索|搜索|查找|出处|依据|文献"):
        query=re.sub("^.*?(?:检索|搜索|查找原文|查找|查原文|原文中查)","",q)
        return dict(intent="search",query=clean(query) if query!=q else state["items"][target["id"]]["name"])
    if has("连接|端口") and state["items"][target["id"]]["kind"]=="port":
        return dict(intent="peers")
    ids=index.mentions(q,("part","port","attribute"))
    require(len(ids)<=1,"assistant.endpoints",len(ids))
    if not ids and not has("选择|当前|选区|调查|分析|检查|型号|什么|参数|核对|结构|适用|来源|端口|电压|温度|规格|对象|名称|功能|描述|解释|未知|器件|特性|情况"):
        return dict(intent="clarify")
    return dict(intent="inspect",focus=ids[0] if ids else target["id"])
