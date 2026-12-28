"""Direct port compatibility in a single revision, from each operand to its own proof."""
import re

from .. import feasibility, ratings, refresh
from ..kernel import require
from . import analysis, conditions
from .scenes import cards, node, edge, scene

DOMAINS={"机械":"mechanical","光学":"optical","电气":"electrical","流体":"fluid",
         "软件":"software","热学":"thermal"}
TITLES={value:key for key,value in DOMAINS.items()}
VERDICTS={"satisfied":"满足","violated":"违反","undecided":"未知"}
SYMBOLS={"==":"＝","<=":"≤",">=":"≥"}
RELATIONS={"==":"两者应相等","<=":"左端值不得超过右端上限",">=":"左端值不得低于右端下限"}
PARAMS={ratings.SCHEMA[k][0]:(field,i) for field,a,_,b in feasibility.CHANNELS for i,k in enumerate((a,b))}
PARAMS.update({"轴径":PARAMS["轴直径"],"孔径":PARAMS["要求孔径"]})
TRIAL_LABELS={term:next(c[i*2+1] for c in feasibility.CHANNELS if c[0]==domain)
              for term,(domain,i) in PARAMS.items()}
TRIAL_LABELS.update({"接收位宽":"acceptedBits","发送端位宽":"dataBits","接收端位宽上限":"acceptedBits",
                     "输入电压限制":"voltageLimit","最高输入电压":"voltageLimit","供电电压":"voltageDelivered"})
TRIAL_NAME=conditions.labelled(TRIAL_LABELS)
TRIAL_ROLE={role:domain for domain,a,_,b in feasibility.CHANNELS for role in (a,b)}
SIDES={"左端":0,"左侧":0,"左边":0,"第一端":0,"第一侧":0,"右端":1,"右侧":1,"右边":1,
       "第二端":1,"第二侧":1,"另一端":3,"另一侧":3,"两端":None,"两侧":None,"两边":None,
       "这两个数":None,"两个数":None,"参数":None,"连线":2,"连接":2,"接线":2,"配接":2,"连接关系":2}
CITE=re.compile(r"(?:的|分别)?(?:原始资料|原文|依据|证据|引用|来源|出处|原行|从哪(?:里)?来(?:的)?|在哪(?:一)?行|根据什么)(?:是什么|在哪里|在哪|呢|吗)?$")
ORDINAL=re.compile(r"(本组|这一组|当前组|本页)?第\s*([零一二三四五六七八九十两\d]{1,4})\s*(?:条|项|个)(?:接口|核验结果|连线)?")
INTRO=re.compile(r"^(?:请你|请|麻烦|我想知道|我想)?(?:帮我|给我|替我)?"
                 r"(?:再看看|再看|只核对|只检查|只查看|只看|只查|看一下|看下|查看|检查一下|检查|查一下|查查|核对一下|"
                 r"核对|核验|验证|检验|看看|解释一下|解释|告诉我|展开|追溯|比较|显示|看|查)?\s*")
ENDING=re.compile(r"(?:的)?(?:是不是兼容|能不能通过|能否通过|是否兼容|是否适配|是否满足要求|是否满足|"
                  r"是否可行|是否合格|兼容性|兼容|适配|核验结果|核验|冲突|有没有问题|有没有风险|"
                  r"参数|匹配|分别是多少|各是多少|是多少|为什么不满足|为什么违反|为什么通过|怎么判断的)(?:吗|呢)?$")
GLOBAL={"","各","所有","全体","全部","所有的","全部的","本工程","整机","整机的","当前工程","整个工程","哪些"}
PROOF_ERROR="没有唯一定位到所问的接口参数，未引用上一项的依据。"
NOTE="仅核对设计声明。实物适用性未知。"
MAX_BATCH=16


def check(d,r):
    require(r and r["revision"]==d.rev and r.get("key")==d.key and r.get("file")==d.book.scope_file,
            "investigation.stale","interfaces")
    if d.lib:
        for pin in r["documents"]:
            observed,_=refresh.read(d.lib,d.key,d.state,pin["doc"])
            require(observed==pin["sha256"],"source.stale",pin["doc"])


def _clear(d):
    d.proofs=[]
    d.original=d.original_title=d.original_note=""
    d.proof_index=d.original_pos=0
    d.steps=[]
    d.pair=[]
    d.last_route=d.paging=None
    d.task="F1"


def deny(d,message=PROOF_ERROR):
    _clear(d)
    d.study=None
    d.view=scene("需要明确接口",note="没有切换到相似名称，也没有据此得出结论。")
    d.view["choices"]=[dict(title="检查全部接口",say="检查全部接口")]
    return d.say(message)


def _operand(d,row,i):
    uid=row["right" if i else "left"]
    role=row["roles"][i]
    values=[p for p in row["parameters"] if p["role"]==role]
    entry=values[0] if len(values)==1 else None
    value=analysis.unit(entry.get("value")) if entry else "有歧义" if values else "未知"
    if value!="未知" and entry and row["domain"]=="software":
        value+=" 位"
    return dict(port=uid,owner=d.book.name(d.book.principal(uid)),name=d.book.name(uid),
                label=ratings.SCHEMA[role][0],role=role,value=value,
                parameter=entry["id"] if entry else None,
                citations=len(entry.get("evidence",[])) if entry else 0)


def _project(d,r,index):
    row=r["rows"][index]
    values=[_operand(d,row,i) for i in range(2)]
    baseline={}
    case=r.get("case")
    if case and case["index"]==index:
        baseline=dict(temporary=True,baselineStatus=row["status"],baselineResult=VERDICTS[row["status"]])
        row=case["trial"]
        assumptions={entry["role"]:entry for entry in row["assumptions"]}
        for operand in values:
            if entry:=assumptions.get(operand["role"]):
                operand.update(assumed=True,original=operand["value"],value=conditions.display(entry),
                               parameter=None,citations=0)
    types=[d.book.items[t["port"]].get("definition") for t in values]
    label=d.book.external.get(row["id"]) or d.book.name(row["id"])
    return dict(ordinal=r["offset"]+index+1,connection=row["id"],name=label,
                domain=TITLES[row["domain"]],op=SYMBOLS[row["op"]],comparison=RELATIONS[row["op"]],
                status=row["status"],result=VERDICTS[row["status"]],reason=row.get("reason"),
                sameType=bool(types[0] and types[0]==types[1]),ends=values,**baseline)


def _metadata(r,pos,mode,rows,selected=None):
    counts=r["counts"]
    return dict(mode=mode,offset=pos,total=r["total"],batch=len(r["rows"]),first=r["offset"],
                satisfied=counts.get("satisfied",0),violated=counts.get("violated",0),
                unknown=counts.get("undecided",0),unassessed=r["unassessed"],
                selected=selected,rows=rows,scope=r["scope"],physical=r["physicalApplicability"],
                complete=r["complete"],revision=r["revision"])


def _summary(r):
    n=len(r["rows"])
    counts=r["counts"]
    text=analysis.REASONS.get(r.get("reason"),"")
    if not n:
        return text+"未得出兼容结论。"
    body=f"{counts.get('satisfied',0)} 项满足，{counts.get('violated',0)} 项违反，{counts.get('undecided',0)} 项缺依据。"
    if n!=r["total"]:
        body=f"本批 {n} 项，共 {r['total']} 项。"+body+"其他批次需另查。"
    if r["unassessed"] and not r["filters"].get("domain"):
        body+=f"另有 {r['unassessed']} 条连接未声明配对规则。"
    return text+body+NOTE


def _observed(r):
    return {k:v for k,v in r.items() if k!="case"}


def _list(d,r,pos=0,prefix=""):
    r=_observed(r)
    _clear(d)
    d.study=r
    n=min(5,d.limit)
    start=pos-r["offset"]
    shown=[_project(d,r,i) for i in range(start,min(start+n,len(r["rows"])))]
    rows=[]
    for item in shown:
        a,b=item["ends"]
        detail=a["label"]+" "+a["value"]+"　"+item["op"]+"　"+b["label"]+" "+b["value"]
        rows.append(node(str(item["ordinal"]),item["domain"]+" · "+item["name"],detail,
                         tag=item["result"],tone=item["status"]))
    d.view=cards("接口核验",rows,limit=n,note=NOTE)
    d.view["interfaceReview"]=_metadata(r,pos,"list",shown)
    d.view["omitted"]=r["total"]-len(rows)
    return d.say(prefix+_summary(r))


def _one(d,r,idx):
    if r.get("case") and r["case"]["index"]!=idx:
        r=_observed(r)
    _clear(d)
    d.study=r
    row=r["rows"][idx]
    data=_project(d,r,idx)
    a,b=data["ends"]
    nodes=[node(e["port"],e["name"],e["owner"],kind="port") for e in data["ends"]]
    bond=edge(a["port"],b["port"],"interface",data["name"],tone=data["status"])
    bond.update(id=data["connection"],domain=row["domain"])
    d.view=scene(data["domain"]+"接口 · "+data["name"],list({n["id"]:n for n in nodes}.values()),[bond],note=NOTE)
    d.view["interfaceReview"]=_metadata(r,r["offset"]+idx,"pair",[data],data["ordinal"])
    detail=a["label"]+" "+a["value"]+"，"+b["label"]+" "+b["value"]+"。"
    if data["sameType"]:
        detail="两端端口同型。"+detail
    reason=analysis.REASONS.get(data["reason"],"")
    if data.get("temporary"):
        d.view["title"]="试算 · "+data["name"]
        d.view["note"]="临时假设 · 设计值未修改 · 实物未核实"
        fields="，".join(("假设" if e.get("assumed") else "设计")+e["label"]+" "+e["value"] for e in (a,b))
        return d.say(f"{data['name']} 试算{data['result']}，原设计{data['baselineResult']}，未改工程。"+
                     fields+"。"+data["comparison"]+"。"+reason+"实物未核实。")
    return d.say(f"{data['domain']}接口 {data['name']} · {data['result']}。"+detail+data["comparison"]+"。"+reason+NOTE)


def _batch(d,filters,offset):
    r=feasibility.interfaces(d.w,d.rev,offset,library=d.lib,key=d.key,scope_file=d.book.scope_file,**filters)
    return dict(r,key=d.key,file=d.book.scope_file,filters=filters,offset=offset)


def inspect(d,filters=None,offset=0,*,detail=False):
    d.remember()
    r=_batch(d,filters or {},offset)
    if detail and r["total"]==len(r["rows"])==1:
        return _one(d,r,0)
    return _list(d,r,offset)


def _at(d,r,ordinal):
    if ordinal<1 or ordinal>r["total"]:
        return None
    i=ordinal-1
    if not r["offset"]<=i<r["offset"]+len(r["rows"]):
        r=_batch(d,r["filters"],i//MAX_BATCH*MAX_BATCH)
    return r,i-r["offset"]


def _quote(d,r,index,side):
    current=r["rows"][index]
    data=_project(d,r,index)
    if side==3:
        before=d.view.get("interfaceReview",{})
        if before.get("selected")!=data["ordinal"] or before.get("side") not in (0,1):
            return deny(d,"没有正在核对的单侧原行，请指明左端或右端。")
        side=1-before["side"]
    if side==2:
        name="配接关系"
        proofs=d.book.proofs[current["id"]] if r.get("reason")!="source_changed" else []
    else:
        ends=data["ends"]
        selected=ends if side is None else [ends[side]]
        if any(e.get("assumed") for e in selected):
            _one(d,r,index)
            return d.say("试算值来自本次假设，没有对应的原文。可以问“原设计的"+next(
                         e["label"] for e in selected if e.get("assumed"))+"的原文”。")
        ids={e["parameter"] for e in selected if e["parameter"]}
        name="和".join(e["label"] for e in selected)
        proofs=analysis.pins([p for p in current["parameters"] if p["id"] in ids])
    if not proofs:
        _one(d,r,index)
        return d.say(name+"没有可核对的独立原行。没有采用另一端或接线表的记录。")
    d.remember()
    _clear(d)
    d.study=r
    d.proofs=proofs.copy()
    analysis.reference(d)
    proof=_metadata(r,r["offset"]+index,"quote",[data],data["ordinal"])
    _bind_quote(d,r,proof,side)
    text=d.view["interfaceReview"]["subject"]+"。"+d.answer
    if side is None and any(not x["citations"] for x in data["ends"]):
        text+="只有一端有资料行。"
    return d.say(text)


def _bind_quote(d,r,v,side):
    data=v["rows"][0]
    # A conversation can advance through the citations of *both* operands.
    # Compute the visible side again on each step from the real document and row.
    if side is None:
        row=r["rows"][v["selected"]-1-r["offset"]]
        pin=d.proofs[d.proof_index]
        owners={p["role"] for p in row["parameters"] for e in p.get("evidence",[])
                if (e["doc"],e["index"])==(pin["doc"],pin["index"])}
        sides=[i for i,e in enumerate(data["ends"]) if e["role"] in owners]
        if len(sides)==1:
            side=sides[0]
    name="配接关系" if side==2 else data["ends"][side]["label"] if side is not None else "两端参数"
    d.view["interfaceReview"]=dict(v,side=side,subject=data["name"]+" · "+name)


def _filters(d,term):
    if term in DOMAINS:
        return {"domain":DOMAINS[term]}
    labels=set(d.book.labels.get(term.casefold(),()))
    if "/" in term:
        labels.update(k for k in d.book.focusable if d.book.path(k,2)==term or d.book.path(k,3)==term)
    keep=[k for k in labels if d.book.includes(k) and d.book.items[k]["metaclass"] in
          ("PortUsage","ConnectionUsage","InterfaceUsage")]
    if len(keep)!=1:
        return None
    key=keep[0]
    return {"endpoint" if d.book.items[key]["kind"]=="port" else "connection":key}


def _page(d,r,v,q):
    total=r["total"]
    slots=min(5,d.limit)
    pos=v["offset"]
    if q in ("上一组","上一批","往前","上一页","下一组","下一批","下一页","还有呢","继续看","看剩下的","换一组"):
        back=q.startswith(("上","往前"))
        if v["mode"]=="quote" and q in ("上一页","下一页"):
            analysis.more(d,q,-1 if back else 1)
            d.view["interfaceReview"]=v
            return d.payload()
        pos=(r["offset"]+((pos-r["offset"])//slots)*slots)
        if back:
            pos=pos-slots if pos>r["offset"] else r["offset"]-1
            if pos>=0:
                pos=(pos//MAX_BATCH)*MAX_BATCH+((pos%MAX_BATCH)//slots)*slots
        else:
            pos=min(pos+slots,r["offset"]+MAX_BATCH)
        if not 0<=pos<total:
            return d.say("这一侧没有更多接口。")
    elif q in ("只讲重点","少一点","简单点","精简","信息太多","图太密","太复杂","看不懂","恢复默认","恢复信息量"):
        d.simple=not q.startswith("恢复")
        if v.get("selected"):
            return _one(d,r,v["selected"]-1-r["offset"])
        slots=min(d.limit,5)
        pos=r["offset"]+((pos-r["offset"])//slots)*slots
    elif q in ("回到接口列表","返回核验列表","返回接口列表","回到核验列表","回到接口核验","查看本组","返回本组"):
        pos=r["offset"]+((pos-r["offset"])//slots)*slots
    elif q in ("回到接口","返回接口","返回对比","回到对比","回到接口对比") and v.get("selected"):
        return _one(d,r,v["selected"]-1-r["offset"])
    elif v["mode"]=="quote" and re.fullmatch("(?:上|下)一(?:页原文|条引用|条依据|处引用)|其他依据|另一条证据",q):
        analysis.more(d,q,-1 if q.startswith("上") else 1)
        _bind_quote(d,r,v,2 if v["side"]==2 else None)
        return d.payload()
    else:
        return
    if pos>=0 and pos<total and not r["offset"]<=pos<r["offset"]+len(r["rows"]):
        r=_batch(d,r["filters"],pos//MAX_BATCH*MAX_BATCH)
    return _list(d,r,pos)


def _parameters(term):
    pair=re.split(r"和|与|、|及",term)
    if len(pair)==2 and all(e in PARAMS for e in pair):
        a,b=(PARAMS[e] for e in pair)
        if a[0]==b[0] and a[1]!=b[1]:
            return a[0],None
    return PARAMS.get(term)


def _subject(text):
    """Strip only whole instructions. An unknown qualifier must survive normalization."""
    term=INTRO.sub("",text,count=1).strip()
    proof=CITE.search(term)
    if proof:
        term=term[:proof.start()].strip()
    else:
        term=ENDING.sub("",term,count=1).strip()
    term=re.sub(r"(?:呢|吗|吧)$","",term).strip()
    side=None
    role=None
    if pair:=_parameters(term):
        role,side=pair
        term=""
    else:
        for label in sorted((*SIDES,*PARAMS),key=len,reverse=True):
            if not term.endswith(label):
                continue
            if label in PARAMS:
                role,side=PARAMS[label]
            else:
                side=SIDES[label]
            term=term[:-len(label)].removesuffix("的").strip()
            break
    return term,side,role,bool(proof)


def _trial(d,q,r,view):
    """Bind up to two explicitly assumed quantities to one oriented, typed port pair."""
    selected=view and view.get("selected")
    if r and selected and conditions.RESET.fullmatch(q):
        return _one(d,_observed(r),selected-1-r["offset"])
    if r and r.get("case") and selected and CITE.search(q) and re.search("原设计|设计值|原来|原始值|原参数",q):
        term=re.sub(r"(?:原设计|设计值|原来|原始值|原参数)(?:中|里)?的?","",q,count=1)
        term,side,role,cited=_subject(term)
        idx=selected-1-r["offset"]
        if not term and cited and (not role or r["rows"][idx]["domain"]==role):
            return _quote(d,_observed(r),idx,side)
        return deny(d)
    first=TRIAL_NAME.search(q)
    marker=re.search(conditions.WORDS,q)
    value=re.search(r"[0-9]|"+conditions.UNKNOWN,q)
    if not first:
        if selected and marker and value and not re.search("瓦|功率|负载|电流|安培|启动|堵转|稳态|帧率|带宽",q):
            return deny(d,"请明确试算哪个参数、数值和单位。我没有沿用上一次的数值。")
        return
    if not marker and not (value and re.search("兼容|匹配|适配|满足吗|可行吗|会超限|能通过",q)):
        return
    if not value:
        return deny(d,"试算需要具体数值和单位，缺值时也可以明确说未知。")
    subject=conditions.PREFIX.sub("",q[:first.start()]).strip()
    subject=re.sub(r"(?:的|中|上|如果|假如|假设|按|将|把|[，,：:\s])+$","",subject)
    body=q[first.start():]
    changes=conditions.read_values(body,TRIAL_LABELS)
    if not changes:
        return deny(d,"本次没有试算。请逐项给出参数名、一个正数和对应单位，或者说明未知。")
    fields={TRIAL_ROLE[c["role"]] for c in changes}
    if len(fields)!=1:
        return deny(d,"两个参数来自不同的接口类型，需要分开核对。")
    domain=fields.pop()
    if subject in ("该接口","这个接口","当前接口","这条","当前","这里","它"):
        if not selected:
            return deny(d,"还没有选中一个具体接口。")
        subject=""
    if subject and (m:=ORDINAL.fullmatch(subject)):
        from .turns import number
        n=number(m[2])
        if not r or not n or (m[1] and (view["mode"]!="list" or n>len(view["rows"]))):
            return deny(d)
        hit=_at(d,r,n+(view["offset"] if m[1] else 0))
        if not hit:
            return deny(d)
        r,idx=hit
    elif subject or not selected:
        term=subject.removesuffix("接口").removesuffix("的").strip()
        filters=_filters(d,term) if term else {}
        if filters is None or filters.get("domain",domain)!=domain:
            return deny(d,"没有找到与该名称和参数唯一对应的接口。")
        if not term and r:
            filters=dict(r["filters"])
        if filters.get("domain",domain)!=domain:
            return deny(d,"当前核验范围不含所问类型，请先明确接口。")
        r=_batch(d,dict(filters,domain=domain),0)
        if r["total"]!=1:
            if not r["total"]:
                return deny(d,"没有找到与这些参数配对的接口。没有创建连接。")
            d.remember()
            return _list(d,r,prefix="有多个匹配项，未试算。请在问题里指定接口。")
        idx=0
    else:
        idx=selected-1-r["offset"]
    row=r["rows"][idx]
    if domain!=row["domain"]:
        return deny(d,"所选接口没有这一组参数，未借用其他接口。")
    result=feasibility.interface_case(d.w,d.rev,row["id"],domain,row["left"],row["right"],changes,
                                      library=d.lib,key=d.key,scope_file=d.book.scope_file)
    require(r["modelHash"]==result["modelHash"],"investigation.stale","trial pair")
    d.remember()
    return _one(d,dict(r,case=dict(index=idx,trial=result["trial"])),idx)


def turn(d,q):
    if d.pcb or d.pending or d.waiting or d.job or re.search(
            "切换|换版|更换手册|资料更新|重新读取|替换资料|手册更新|重新扫描|查看工程|整机总图|返回工程|"
            "正式端口|工程端口|系统端口|设计文件|原生映射|版图|原理图|端子映射|焊盘|端口映射|实例标识|实例编号|跨图对照|图页对照",q):
        return
    view=d.view.get("interfaceReview")
    r=d.study if view else None
    if r:
        check(d,r)
        if answer:=_page(d,r,view,q):
            return answer
    if answer:=_trial(d,q,r,view):
        return answer
    if re.search("删除|修改|重新建立|建立接口|添加|调为|改为|设为|增加|资料换版|取消|撤销|切换工程|打开工程|接口视图|定义接口",q):
        return
    explicit=bool(re.search("接口核验|核验接口|接口参数|接口兼容|兼容性|是否适配|接口有没有问题|哪些接口|检查接口|"
                            "接口冲突|核对接口|接口适配|(?:核对|检查|验证|核验|校验|再看|看看|只看|只查|看一下|查看|显示).{1,40}接口|"
                            "接口.{0,42}(?:兼容|适配|是否满足|超限|违反|原文|依据|证据)|"
                            "(?:机械|光学|电气|流体|软件|热学)接口(?:呢|吗)?$|是否兼容|兼容吗",q))
    if not r and not explicit:
        return
    term,side,role,cited=_subject(q)
    term=term.removeprefix("那").strip() if term.startswith("那") and term[1:] in DOMAINS else term
    selected=view.get("selected") if view else None
    # A follow-up can introduce a side with a conversational transition.
    # Preserve a matching named endpoint rather than redirect its citation.
    if selected and re.fullmatch(r"那(?:么)?[，,\s]*",term) and (side is not None or role) and not _filters(d,term):
        term=""
    if r and re.fullmatch(r"(?:请|帮我)?(?:为什么|为何|哪里|怎么|如何)(?:说|会|算)?(?:没有|不能|不)?(?:违反|兼容|通过|满足|未知|判断|核对|超限|得出的|判定的|得出这个结论|满足要求|符合要求)?(?:呢|的)?",q):
        if not selected:
            return d.say("请指明要解释的核验项或接口名。不同接口的条件可能不同。")
        return _one(d,r,selected-1-r["offset"])
    if r and (m:=ORDINAL.fullmatch(term)):
        from .turns import number
        ordinal=number(m[2])
        if m[1]:
            if view["mode"]!="list" or ordinal<1 or ordinal>len(view["rows"]):
                return deny(d,"本组没有这条核验记录。")
            ordinal+=view["offset"]
        hit=_at(d,r,ordinal)
        if not hit:
            return deny(d,"当前范围没有这个接口序号。")
        r,idx=hit
        if role and r["rows"][idx]["domain"]!=role:
            return deny(d)
        if cited:
            return _quote(d,r,idx,side)
        d.remember()
        return _one(d,r,idx)
    if term in ("这个接口","这个","当前接口","这项","该接口","当前项","这条接口","这个参数","当前","这条","它","这里","这个结论"):
        if not selected:
            return deny(d,"没有选定唯一接口。请说出名称或本组序号。")
        term=""
    if not term and selected and (not explicit or cited or role or side is not None):
        idx=selected-1-r["offset"]
        if role and r["rows"][idx]["domain"]!=role:
            return deny(d,"当前接口没有这项参数，未采用别的接口作为依据。")
        if cited or side is not None and view["mode"]=="quote":
            return _quote(d,r,idx,side)
        return _one(d,r,idx)
    if term.startswith("接口"):
        term=term[2:].strip()
    elif term.endswith("接口"):
        term=term[:-2].strip().removesuffix("的").strip()
    if not term and role:
        filters={"domain":role}
    elif term in GLOBAL:
        if cited or (side is not None and not explicit):
            if not r:
                return deny(d)
            return d.say("请先说出所指的接口名称或序号。")
        if not explicit:
            return
        return inspect(d)
    else:
        filters=_filters(d,term)
        if not filters:
            if explicit or (r and (cited or ORDINAL.search(term) or re.search("接口|是否满足|原文|引用|依据|证据|端呢|口呢|不存在的",q))):
                return deny(d,PROOF_ERROR if cited else "没有唯一匹配的接口、端口或核验项。请给出完整名称，不会用其他连接代替。")
            return
        if not explicit and not (cited or r and (term in DOMAINS or q.endswith("呢") or "接口" in q
                                     or re.search("核对|核验|解释|查看|只看|展开|满足|兼容|适配|检查",q))):
            return
        if role:
            if filters.get("domain",role)!=role:
                return deny(d)
            filters["domain"]=role
    if not cited:
        return inspect(d,filters,detail=True)
    check_result=_batch(d,filters,0)
    if check_result["total"]!=1:
        if not check_result["total"]:
            return deny(d)
        d.remember()
        return _list(d,check_result,prefix="有多个接口，需指明其中一项。")
    if filters.get("endpoint"):
        row=check_result["rows"][0]
        roles=[i for i,key in enumerate(("left","right")) if row[key]==filters["endpoint"]]
        if len(roles)!=1 or (side in (0,1) and roles[0]!=side):
            return deny(d)
        if side is None:
            side=roles[0]
    if r and r.get("case") and selected:
        idx=selected-1-r["offset"]
        orig=r["rows"][idx]
        if all(orig[k]==check_result["rows"][0][k] for k in ("id","domain","left","right")):
            return _quote(d,r,idx,side)
    return _quote(d,check_result,0,side)
