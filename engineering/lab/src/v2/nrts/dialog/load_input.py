"""Separate what the person supplied from what a particular load actually declares."""
import re

from .. import feasibility, ratings
from ..kernel import require
from . import conditions as c
from . import analysis
from .scenes import cards, node, scene

POWER="steadyElectricalInputPower"
VOLTAGE="steadyLoadVoltage"
STEADY=("稳态","稳定工作","正常连续","连续工况","连续工作")
START=("启动","起动","开机")
STALL=("堵转","堵住")
PHASE_WORDS={"steady":STEADY,"startup":START,"stall":STALL}
SHAFT=r"轴(?:上|端)?(?:机械)?(?:输出|功率)|机械(?:输出|功率)|输出(?:轴|功率)|非电输入|不是电输入"
STRONG=r"电输入|输入电功率|电功率输入|电气输入"
AT_LOAD=r"负载端|负载两端|负载电压|用电端|电机端|端电压|电机两端"
NAMEPLATE=r"额定功率|铭牌功率|功率|铭牌|额定"
SUPPLY=r"直流电源|电源|供电|标称|额定电压"
PROMPT=re.compile(r"(?:试算|电流|负载|额定|电机|铭牌|输入功率|供电|启动|起动|堵转|稳态|电压|瓦|[0-9]W)")
MEASURE=re.compile(r"(?<![a-zA-Z0-9_.])[+-]?\s*\d+(?:\.\d+)?\s*(?:[VAWs]|伏特?|瓦特?|安培?|秒钟?)")
VALUE=re.compile(r"(?:"+c.UNKNOWN+r"|[0-9]+(?:\.[0-9]+)?\s*(?:伏特?|瓦特?|秒钟?|安培?|[VAWs]))")
LIMITS={cn:role for role,(cn,_,kind) in ratings.SCHEMA.items() if kind=="SeriesPath"}
LIMITS.update({"允许电流":"current","电流限制":"current","额定电流":"current","电流上限":"current",
               "最大电流":"current","允许值":"current","持续时间上限":"duration",
               "允许持续时间":"duration","时长上限":"duration","时间上限":"duration"})
PROOFS=r"原文|来源|出处|证据|依据|引用|原行|哪一行|怎么知道的"
PHASE_ONLY=r"^(?>请|那|看看|再看|再算|算一下|换成|切换到|改看|改查|核对|检查|原设计的|返回|回到|恢复|按|实际|设计|改为|现在|还是|看|[ ，,])*(?:启动|起动|堵转|稳态)(?:时|工况|电流|的|要求|需求|怎么|怎样|是多少|多少安|呢|吗|怎么样|如何|有问题|风险|情况|路径|通路|再算|超限|会不会|能否|满足|通过|限值)*$"
ALONE=r"只算(?:负载|电机|电流|需求)?|只计算(?:电流|负载|电机|需求)?|不检查通路|不核对通路|不核对路径|仅计算|仅算"
AMBIGUOUS="请分别说明功率是不是稳态电输入、所给电压是不是同一工况下的负载端电压。"
SHAFT_NOTE="轴端输出不能直接当成电输入。缺少同工况的电输入功率或效率依据，电流未知。"
INVALID="这组条件不能唯一解析。请逐项说明工况、参数与数值，带上单位。未用设计值替代。"
REJECT=r"不是|并非|不再|没有确认|并不|不要算|不要用|不确定是|不是说|只是假设不是|排除|除非"
NEW_INPUT=r"改为|改成|调为|换为|换成|设为|调整|修改|写入|保存|删除|更换|创建|新增|添加|改名|重命名|撤销|补读"
OUTPUTS=r"原文|证据|来源|资料|手册|依据|数据表|文档|换版|来源|引文|搜寻|查找|草稿|流程|状态机|回放|迁移|事件|动作|守卫|仿真|多角色|交叉复核|瓶颈|带宽|帧率"
LOAD_HELP="可以说“稳态电输入30瓦，负载端24伏，需要多少电流”。"
PHASE_HELP="请分开说明稳态、启动或堵转。没有把一类工况的值用于另一类。"


def trigger(q):
    if re.search(OUTPUTS,q) or not PROMPT.search(q) or re.search("拒绝|浏览|建立|提取|盘点",q):
        return False
    assume=re.search(c.WORDS,q)
    if re.search(NEW_INPUT,q) and not assume:
        return False
    if re.search(SHAFT,q):
        return bool(re.search(r"功率|瓦|电流|输入|[0-9]W",q))
    # A unit, phase or inferred intent alone is never enough. Exact ordinary
    # workbench requests for an edit, route or cited parameter remain eligible.
    evidence=MEASURE.search(q) or (re.search(r"[0-9]",q) and re.search("功率|电流|瓦|电压|持续时间",q)
                                  and re.search("计算|电流|求|试算|多少|能否|超限|可行",q) and
                                  not re.search("第.{1,5}(?:段|项|条|个|组)|采样电阻|保险丝|路径段",q)) or (re.search(c.UNKNOWN,q) and re.search(r"电流|功率|持续时间|负载端",q))
    if not evidence:
        return bool(assume and re.search(r"输入|功率|电流|电机|负载|电压|持续时间",q))
    return bool(re.search(r"电流|稳态|堵转|启动|起动|电机|铭牌|功率|负载|[瓦W]",q))


def _words(text,words):
    return any(k in text for k in words)


def _parse_transient(body,phase):
    tag=analysis.PHASES[phase]
    title=phase+"Current"
    duration=phase+"Duration"
    aliases={tag+"电流":title,tag+"时电流":title,tag+"时的电流":title,"电流":title,
             tag+"持续时间":duration,tag+"持续":duration,tag+"时间":duration,
             "持续时间":duration,"持续":duration,"时长":duration,"时间":duration,"保持":duration}
    text=body.replace("起动","启动").replace("开机","启动")
    text=re.sub(r"^"+tag+r"(?:时|工况|阶段)?[，,\s]*","",text)
    text=text.removeprefix("的").strip()
    if re.match(r"[0-9]",text):
        text="电流"+text
    text=re.sub(r"(?<=[安A])(?=持续|保持|时长)", "，",text)
    suffix=re.compile(r"(?:的情况(?:下)?|的话|时|下)?[，,\s]*(?:这条)?(?:线路|通路|路径|整条线路|各段)?"
                      r"(?:能否|可以|是否|会不会|能不能|会|能|有没有|哪些地方|哪几段|哪一段|有)?(?:通过|满足(?:要求)?|"
                      r"可行|超限|过载|承受|够用|安全吗|风险|有问题|有什么风险|怎么样|重算|重新核对)?(?:呢|吗|吧)?$")
    return c.read_values(text,aliases,suffix=suffix,allow_reversed=True)


def _clean(text):
    return re.sub(r"[\s，,、。；;：:\u3000]+","",text)


def _bound_terms(text,matches):
    # Qualifiers must be adjacent to the number they qualify. Having one W
    # and one V somewhere in the same sentence cannot repair swapped fields.
    hints={}
    active=set()
    before=r"(?:的)?(?:数值|值)?"+c.ACTION+r"?"
    for i,m in enumerate(matches):
        sep=r"[，,、。；;]"
        left=_clean(re.split(sep,text[matches[i-1].end() if i else 0:m.start()])[-1])
        right=_clean(re.split(sep,text[m.end():matches[i+1].start() if i+1<len(matches) else len(text)])[0])
        role=POWER if m[0].endswith(("瓦","瓦特","W")) else VOLTAGE
        for target,strong,weak in ((POWER,STRONG,r"功率|铭牌|输入功率"),
                                   (VOLTAGE,AT_LOAD,r"供电|电源|电压")):
            lead=r"(?:"+strong+r")(?:稳态|下|时|的|电压|功率|值|输入电压|工作电压)*"
            typed=bool(re.search(lead+before+r"$",left) or
                       re.match(r"^(?:(?:就是|是|作为|为|的|指的是)(?:同一工况|同工况|下的|下|稳态|的|直流)*)"+lead,right))
            generic=re.search(r"(?:"+weak+r")"+before+r"$",left)
            if (typed or generic) and target!=role:
                return None
            if typed:
                active.add(role)
        hints[role]=role in active
    return hints


def _power_terms(text,previous=None):
    """Classify every value with its own unit. Keep unassigned nameplate readings pending."""
    values=dict(previous or {})
    seen=set()
    matches=list(VALUE.finditer(text))
    if len(matches)>2 or (bound:=_bound_terms(text,matches)) is None:
        return
    if re.search(r"(?<![a-zA-Z])[+−\-±~≈<>≤≥%]|不超过|至少|约|最大|最小|不低于|范围|或者|还是|以及|波动|交流|三相|脉冲|峰值|占空比|效率|单相|相电压",text):
        return
    for m in matches:
        amount=c.QTY.fullmatch(m[0])
        if amount[1]:
            return
        value,unit=amount[2],c.UNITS[amount[3]]
        role={"W":POWER,"V":VOLTAGE}.get(unit)
        if not role or role in seen or ratings.quantity_error(role,value,unit):
            return
        seen.add(role)
        values[role]=dict(role=role,value=value,unit=unit)
    # Only positive, affirmative, complete statements may qualify the pending values.
    if re.search(REJECT,text):
        return
    residue=_clean(VALUE.sub(" ",text))
    if re.search(r"[0-9]|[a-zA-Z]",residue):
        return
    # Avoid accepting qualifiers with no corresponding number or stray objects.
    stop={0}
    tokens=("电输入功率","电输入","输入电功率","输入功率","输入","电功率输入","电气输入",
            "额定","铭牌","功率","负载端","负载两端","负载电压","用电端","端电压","电机端","电机两端",
            "直流电源","电源","供电","标称","电压","直流","工作电压","负载","同一工况","同工况",
            "下","在","时","的","是","为","有","按","如果","假设","用","取","只有","就","两端","电机","电流",
            "改为","改成","变成","调到","改到","设为","设置为","换成","到","提高到","降到","等于","=","＝",
            "算","计算","请问","请","再算","重算","能否","能不能","可否","能","可以","需","需要","需求",
            "多少","安","几安","多大","多高","通过","工况","风险","怎么","如何","超限","是否","会","能带动","吗",
            "能带动吗","呢","吧","怎样","的话","能算出","得到","求","核对","检查","下的","电机需要","对应","那么",
            "确认","工作","连续","正常","我说的","指","指的是","就是","情况","还","各段","路径","通路","哪一段",
            "有没有","问题","负载端子","负载端子电压","两项","分别","和","与","并且","那","实际","此时",
            "输入端","电源端","也是","这个","上","能否通过","满足","要求","要","不会","多大电流","端","耗电","多大",
            *STEADY)
    for pos in range(len(residue)):
        if pos in stop:
            stop.update(pos+len(t) for t in tokens if residue.startswith(t,pos))
    if len(residue) not in stop:
        return
    for role,ambiguity,keyword in ((POWER,NAMEPLATE,STRONG),(VOLTAGE,SUPPLY,AT_LOAD)):
        value=values.get(role)
        strong=bool(re.search(keyword,residue))
        if strong and role in seen and not bound.get(role):
            return
        if role==POWER:
            strong=strong and _words(residue,STEADY)
        if strong:
            if not value:
                return
            values[role]=dict(value,qualified=True)
        elif role in seen or re.search(ambiguity,residue):
            if not value:
                return
            values[role]=dict(value,qualified=False)
    return values if values and (matches or previous) else None


def _context(d):
    return dict(revision=d.rev,key=d.key,file=d.book.scope_file)


def _scope(d,text):
    """Only remove exact subjects at the head. Do not match a port named '输入' in 电输入功率."""
    body=c.PREFIX.sub("",text,count=1).strip()
    targets=[]
    while len(targets)<2 and body:
        line=re.sub(r"^(?:沿着|沿|从|到|至|给|对于|对|检查|核对|[ ，,])+","",body).strip()
        if re.match(r"电机端|电机两端|电机的?端电压|电源电压|直流电源电压|电源[为是]?\s*\d",line):
            break
        match=d.book.find(line,("part",))
        if not match or match[0][0]!=0:
            break
        _,end,options=match[0]
        if len(options)!=1 or options[0] in targets:
            return None,None
        targets.append(options[0])
        body=line[end:].removeprefix("的").strip().strip("，,：:").strip()
        body=c.PREFIX.sub("",body,count=1).strip()
    return targets,body


def _clear(d):
    d.proofs=[]
    d.original=d.original_title=d.original_note=""
    d.proof_index=d.original_pos=0
    d.steps=[]
    d.pair=[]
    d.paging=d.last_route=d.study=None
    d.task="F2"


def hold(d,reason,values=None,ids=(),alone=False):
    if not d.view.get("loadQuestion"):
        d.remember()
    _clear(d)
    rows=[]
    entries={}
    for role,a in (values or {}).items():
        title=ratings.SCHEMA[role][0] if a.get("qualified") else ("给出的功率" if role==POWER else "给出的电压")
        rows.append(node(role,title,c.display(a),kind="parameter",tag="已说明" if a.get("qualified") else "用途待确认",
                         tone="" if a.get("qualified") else "undecided"))
        entries[role]=a
    if entries:
        d.study=dict(**_context(d),phase="load_question",values=entries,targets=list(ids),alone=alone)
    d.view=cards("电流未知",rows,note="只按本次问题核实条件，未修改设计。")
    d.view["loadQuestion"]=dict(pendingRoles=[k for k,v in entries.items() if not v.get("qualified")],
                                calculated=False)
    return d.say(reason)


def _request(d,question,previous):
    alone=bool(re.search(ALONE,question)) or bool(previous and previous["alone"])
    q=re.sub(ALONE,"",question)
    if re.search(SHAFT,question):
        return hold(d,SHAFT_NOTE)
    phases={key for key,words in PHASE_WORDS.items() if _words(q,words)}
    if len(phases)>1 or re.search(r"瞬态|浪涌|峰值|启动时的稳态|脉冲",q):
        return hold(d,PHASE_HELP)
    targets,body=_scope(d,q)
    if targets is None:
        return hold(d,"所指部件有重名或重复，未套用上一个对象。请说明设备编码与工况。")
    if previous:
        if targets and targets!=previous["targets"]:
            return hold(d,"对象改变后不能沿用上次铭牌信息，请完整说明新条件。")
        targets=previous["targets"]
    phase=next(iter(phases),"steady")
    if phase!="steady":
        if alone:
            return hold(d,"启动和堵转需要分别声明电流和持续时间，不能用稳态功率代算。")
        changes=_parse_transient(body,phase)
        if not changes:
            return hold(d,"启动与堵转需各自的电流和持续时间。功率不能代替瞬态电流。请逐项给出数值与单位。")
    else:
        values=_power_terms(body,previous.get("values") if previous else None)
        if not values:
            return hold(d,INVALID+LOAD_HELP)
        missing=[r for r,v in values.items() if not v.get("qualified")]
        if missing or (alone and len(values)<2):
            if len(missing)==2:
                request=AMBIGUOUS
            elif missing==[POWER] or POWER not in values:
                request="需要说明功率是稳态电输入还是轴端输出。只有额定功率不能确定电流。"
            else:
                request="需要同一工况下的负载端电压。不能把电源标称值直接当作负载端电压。"
            return hold(d,request,values,targets,alone)
        changes=[{k:v for k,v in entry.items() if k!="qualified"} for entry in values.values()]
    if alone:
        return isolated(d,changes)
    if not targets and d.view.get("loadReview") and d.pair:
        pair=d.pair
    else:
        pair=analysis.power_pair(d,targets,use_selection=False)
    if not pair:
        if phase=="steady" and len(changes)==2 and not targets:
            return isolated(d,changes)
        return hold(d,"还不能唯一找到直流电源和负载。请给出设备名称或编码，或只算稳态负载电流。")
    d.remember()
    return analysis.limits(d,*pair,phase,changes=changes)


def isolated(d,changes):
    result=feasibility.input_case(d.w,d.rev,changes)
    if not result["demand"]:
        return hold(d,INVALID)
    d.remember()
    _clear(d)
    entries={a["role"]:a for a in changes}
    details=[node(role,ratings.SCHEMA[role][0],c.display(entries[role]),kind="parameter",tag="假设")
             for role in (POWER,VOLTAGE)]
    details.append(node("current","稳态电流",analysis.unit(result["demand"]),kind="parameter",tag="试算"))
    d.view=cards("负载试算",details,note="只算负载需求，未核对供电路径及实物。")
    d.view["loadOnly"]=dict(status=result["status"],pathChecked=False)
    return d.say("按假设试算，"+c.display(entries[POWER])+" ÷ "+c.display(entries[VOLTAGE])+" = "+
                 analysis.unit(result["demand"])+"。仅限直流稳态负载，未核对通路或实物。")


def turn(d,q):
    if d.pcb or d.waiting or d.job or d.pending or "native" not in d.state:
        return
    previous=d.study if d.view.get("loadQuestion") and (d.study or {}).get("phase")=="load_question" else None
    if previous:
        require(all(previous.get(k)==v for k,v in _context(d).items()),"investigation.stale","load")
        if q in ("不知道","不确定","未知","不清楚","都不清楚","算了","先不算","取消试算","取消"):
            return hold(d,"条件没有确定。电流和通路适用性仍未知。")
        if not re.search(OUTPUTS,q) and re.search(SHAFT+"|"+AT_LOAD+"|"+STRONG+"|稳态",q):
            return _request(d,q,previous)
    if trigger(q):
        return _request(d,q,None)
    if d.view.get("loadReview") and d.study and d.study.get("phase") in analysis.PHASES:
        from . import load_review
        return load_review.turn(d,q)
    if d.view.get("loadOnly") and re.search(PROOFS,q):
        return d.say("两个值均来自问题中的假设，没有文献或测量行。")
