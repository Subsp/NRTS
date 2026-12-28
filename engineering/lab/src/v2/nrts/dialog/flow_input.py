"""Let a user describe a bounded procedure and repair individual ambiguous sentences."""
import re

from .. import procedure
from ..kernel import Problem
from .scenes import cards,node

START=re.compile(r"^(?:请你|请|帮我|我想|给我|麻烦|想要|现在)?\s*"
                 r"(?:(?:根据|照着|按|按照|用)(?:这段|以下|下面的?|我的|这份)?(?:话|描述|说明|内容|文字|流程))?"
                 r"(?:创建|建立|定义|新建|添加|生成|拟定|构建)(?:一份|一套|一个|个)?(?:行为流程|流程|状态机)"
                 r"(?:草稿|模型)?(?:，|,|为|如下|叫做|名叫|叫|命名为|名为|[：:\n ])+\s*(.+)$",re.S)
FIX=re.compile(r"^(?:请|帮我)?(?:只|就)?(?:把|将)?第\s*([一二三四五六七八九十两0-9]{1,3})\s*(?:行|句|条)"
               r"(?:改成|改为|换成|换为|应为|更正为|是|[：:])\s*(.+)$",re.S)
RELATIVE=re.compile(r"^(?:请|帮我)?(?:只|就)?(?:把|将)?(前|后|上|下|最后)(?:面|边|一|面那|边那|那)?(?:句|条)"
                    r"(?:改成|改为|换成|换为|应为|更正为|是|[：:])\s*(.+)$",re.S)
PROBLEMS={
    "competing_transition":"同一状态和事件有不同去向或动作",
    "guard_disagreement":"同一条件给了不同取值",
    "unparsed":"这句不能确定唯一含义",
    "identifier":"名称不符合受管模型要求",
    "transition":"迁移的起点、事件或终点不完整",
    "conflicting_initial":"写了不同的初始状态",
    "conflicting_name":"出现多个流程名",
    "manual_departure":"人工改动与原文不同",
    "partial":"这句没有可核对的状态变化"
}
SEPARATORS=r"[。；;\n\r]+"
AMBIGUOUS=r"取消|批准|同意写入|确认(?:提交|修改|保存|应用|执行|创建)|不要(?:创建|生成|建立)|[?？]"


def make_lines(body):
    # Split on sentence boundaries only, not on commas inside a transition.
    lines=[x.strip() for x in re.split(SEPARATORS,body) if x.strip()]
    if not lines:
        return []
    header=re.fullmatch(r"("+procedure.IDENT+r")[,，]\s*((?:初始状态|初始|状态|条件).+)",lines[0])
    if header:
        lines[:1]=[header[1],header[2]]
    if re.fullmatch(procedure.IDENT,lines[0]) and not procedure._parse(lines[0],False) and not re.search(
            r"初始|条件|收到|进入|接到|状态|停止执行",lines[0]):
        lines[0]="流程："+lines[0]
    return lines


def show(d,offset=0):
    draft=d.flow_input
    rows=draft["problems"]
    if not 0<=offset<len(rows):
        return d.say("没有更多待查句子。")
    draft["offset"]=offset
    d.task="H1"
    d.view=cards("需要确认的流程描述",
                 [node(str(number),f"第 {number} 句",draft["lines"][number-1],tag=PROBLEMS.get(reason,"待核对"),tone="warning")
                  for number,reason in rows],offset=offset,limit=d.limit,
                 note="只保留在当前对话。没有生成可确认的修改。")
    d.view["flowInput"]=dict(total=len(rows),first=offset+1,last=min(len(rows),offset+d.limit))
    n=rows[offset][0]
    return d.say(f"{len(rows)} 句待核对。{PROBLEMS.get(rows[offset][1],'有歧义')}。"
                 f"可说“第{n}句改为……”并重述这一句。没有写入。")


def prepare(d,lines):
    if not lines or len(lines)>80 or len("\n".join(lines))>1400 or any(len(line)>350 for line in lines):
        return d.say("请一次描述一个简短流程，每句说明一次状态变化。没有发起修改。")
    if any(re.search(AMBIGUOUS,line) for line in lines):
        return d.say("没有建立流程。请把流程描述与提问、批准分开发送。")
    if not d.lib or not d.config.get("behavior") or not d.config.get("draft"):
        return d.say("这个工程没有授权编辑行为模型。")
    if procedure.FILE in d.state.get("native",{}) or d.state.get("procedure"):
        return d.say("已有受管流程。可以修改状态、事件、条件或动作，不会用新描述覆盖已有流程。")
    d.task="H1"
    raw=d.lib.request(d.key,"library_procedure",dict(base=d.rev,text="\n".join(lines)))
    unresolved={p["index"]+1:p["reason"] for p in raw["problems"]}
    for i,line in enumerate(lines,1):
        if not procedure._parse(line,False):
            unresolved.setdefault(i,"partial")
    if unresolved:
        d.flow_input=dict(lines=lines,problems=sorted(unresolved.items()),key=d.key,base=d.rev)
        return show(d)
    flow=raw["flow"]
    if not flow["name"] or not flow["initial"] or not flow["edges"]:
        return d.say("请给出流程名、初始状态和至少一条事件迁移。没有用猜测补全流程。")
    try:
        procedure.validate(flow)
    except Problem:
        return d.say("状态、事件或条件不能唯一核实。请检查重复名称、起点和终点。")
    d.flow_input=None
    return d.behavior.preview(flow,[])


def turn(d,raw):
    text=raw.strip().rstrip("！!。")
    draft=d.flow_input
    if match:=START.fullmatch(text):
        d.discard()
        d.review=d.choice=d.wire=None
        d.candidates=[]
        d.flow_input=None
        return prepare(d,make_lines(match[1]))
    if not draft:
        return
    if draft["key"]!=d.key or draft["base"]!=d.rev:
        d.flow_input=None
        return d.say("流程描述对应的工程已改变，请重新说明。")
    fixed=FIX.fullmatch(text)
    relative=RELATIVE.fullmatch(text)
    if match:=fixed or relative:
        from .turns import number
        candidates=[n-1 for n,_ in draft["problems"]]
        if relative and len(candidates)!=2:
            return d.say("请说明要改第几句，以免替换别的内容。")
        idx=(candidates[0 if match[1] in ("前","上") else 1] if relative else number(match[1])-1)
        if idx not in candidates:
            return d.say("这句不在待查的描述中。请按待查句子更正，或重新提出整份要求。")
        if idx not in range(len(draft["lines"])) or re.search(SEPARATORS,match[2]):
            return d.say("请指定已有的一句，每次完整替换这一句。")
        lines=draft["lines"].copy()
        lines[idx]=match[2].strip()
        return prepare(d,lines)
    if re.search("原文|依据|来源|什么问题|哪里不对",text):
        return d.say("这是你在本次对话里给出的描述。图中列出需要澄清的原句，没有引用外部资料。")
    if text in ("上一组","下一组","还有哪些","查看待查句子","哪些句子有问题"):
        return show(d,draft["offset"]+({"上一组":-1,"下一组":1}.get(text,0)*d.limit))
    d.flow_input=None
