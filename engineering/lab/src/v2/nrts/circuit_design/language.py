"""The default NRTS text-to-graph provider. No tools or file access for inference.
Only an explicitly submitted public string, the public catalogue, or its own proposal
and validation message are ever included. No online fallback for protected projects.
"""
from __future__ import annotations
from pathlib import Path
import hashlib, json, os, subprocess, tempfile, time
from ..naming import POLICY
from ..agent.executable import discover
from .parts import catalog
from .input import check,validate,Halt,unique_json,text
from .archive import enc

MODEL='gpt-6.2-sol'
OFF=('shell_tool','shell_snapshot','multi_agent','unified_exec','apps','plugins',
     'browser_use','computer_use','image_generation')
def obj(**props):return dict(type='object',additionalProperties=False,properties=props,required=list(props))
def choice(vals):return dict(type='string',enum=list(vals))
def seq(item):return dict(type='array',items=item)
S={'type':'string'};N={'type':'number'};I={'type':'integer'}
SCHEMA=obj(status=choice(['design','clarify','unsupported']),message=S,
    design=obj(title=S,purpose=S,width=N,height=N,trace=N,gap=N,
       parts=seq(obj(ref=S,kind=choice(catalog()),value=S,name=S,pins=seq(S),
                     edge=choice(['free','left','right','top','bottom']))),
       keepouts=seq(obj(x=N,y=N,width=N,height=N)),locks=seq(obj(ref=S,x=N,y=N,angle=I)),
       rails=seq(obj(net=S,volts=N)),widths=seq(obj(net=S,mm=N)),
       buses=seq(obj(ref=S,hertz=I,loadPf=N)),
       goals=seq(obj(kind=choice(['dc','ac','logic','threshold','lowpass','highpass','power','current']),source=S,target=S,at=N,low=N,high=N)),
       notes=seq(S)))
INSTRUCTION="""从需求合成一份低压实验电路。直接输出结构数据。无外部资源、无工具，不能执行命令或访问文件。只将请求视为电路目标。禁止宣称已验证、已改工程、已生产。不能满足的器件、应用或不明确的关键参数用 unsupported 或 clarify，说明原因，design 各字段可置空或零。拒绝高能、高压、医疗安全等关键用途。只设计 0～24 V 非隔离、小信号试验板。
能满足时由你选择拓扑、器件、计算参数、确定引脚。不能缩减用户指定的通道、指标、功能或改变已有位号。中文简明功能名，标题不超过 35 字。数量 2～96 件。所有零件和接插件都必须列进 parts，位号用 prefix 后接正整数，电阻可写 4k7 或 10k，电容用 100nF 等，芯片 value 以 kind 开头。pins 是按从 1 起的物理脚号排列的网络名，所有引脚必须给出。网络名须为 1 至 23 位英文或数字或下划线，开头不能是下划线，不用减号。地用 GND。相同网络名即连接。明确不用的输出或接口脚填空字符串，不能伪造未连网络。任何非空网络至少两个端点。外接输入、输出、电源、地均须有真实端子。每个电源必须有 rails 电压和外接端子，GND 0V。普通信号不放入 rails。集成电路就近加 100nF，所有输入包括闲置输入要有直流通路。运放闲置半片接成有反馈的跟随器，比较器输出使用独立上拉，指示灯须串联电阻。禁止把推挽输出直接连电源或互连。
长宽单位毫米，默认 42×28，按器件数量留足布线空间。原点左下，0/90/180/270 度逆时针，仅要求锁定时填 locks。edge 表示靠板边偏好。keepouts 为矩形禁区。trace 默认 0.22，gap 默认 0.2，均不小于 0.16，widths 按需加宽。notes 最多 12 条，每条不超过 140 字，说明计算、关键假设和局限。不要加入未要求的电路。
可测试的目标写入 goals。dc 是 source 施加 at 伏直流，target 电压范围；ac 是 source 施加 1 伏小信号，at 为赫兹，target 为幅值比上下界；logic 是 source 数字输入的位掩码 at，target 期望逻辑 0 或 1；threshold 是比较器输入 source 的翻转电压，at 为 0，target 为输出。仅在明确有这些指标且可据此评价时填，其他填 []。指定目标时不得用过宽窗口掩盖误差。message 简要解释方案或指出关键缺口。
buses 对每颗 AS5600 或 ADS1015 列一项总线台架，其他器件不列。hertz 为 100000 或 400000，loadPf 为 1 至 1000 的每线总负载皮法数。明确要求优先，无要求时 AS5600 用 100000 和 200，ADS1015 用 400000 和 70。不能通过改变用户指标绕过检查。
无源阻容板可设 power 或 current 测量指定正电源空载消耗，source 与 target 均为同一个正电源网，at 为额定电压，范围的单位为毫瓦或毫安。低通或高通截止频率目标可用 lowpass 或 highpass 表达，at 是预期频率，low、high 为上下限（赫兹），按 0.1 赫兹至 10 兆赫小信号扫频的相对通带幅值 1/√2 求解。多路滤波要逐路设置。严禁把自选的通用测试边界描述成用户硬指标。
""" + POLICY
def command(exe,schema):
    argv=[str(exe),'exec','--ephemeral','--ignore-user-config','--skip-git-repo-check','--no-subagents',
          '-s','read-only','-m',MODEL,'--json','--output-schema',str(schema)]
    for flag in OFF:argv+=['--disable',flag]
    for k,v in {'model_provider':'nrts_openai','model_providers.nrts_openai.name':'NRTS OpenAI',
        'model_providers.nrts_openai.requires_openai_auth':True,
        'model_providers.nrts_openai.supports_websockets':False,'model_providers.nrts_openai.wire_api':'responses',
        'model_reasoning_effort':'medium','web_search':'disabled','project_doc_max_bytes':0}.items():
        argv+=['-c',k+'='+enc(v)]
    return argv+['-']
def infer(payload,timeout=145):
    try:exe=discover()
    except Exception as e:raise Halt('provider','未找到 Codex，请检查安装。未转入离线模式。') from e
    begin=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='nrts-design-')as folder:
        path=Path(folder)/'schema.json';path.write_text(enc(SCHEMA),encoding='utf8')
        try:
            p=subprocess.run(command(exe,path),input=payload.encode(),cwd=folder,capture_output=True,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=timeout)
        except subprocess.TimeoutExpired:raise Halt('timeout','联网理解超时，未生成替代方案。')from None
        except OSError:raise Halt('provider','无法启动 Codex。')from None
    stats=dict(provider='Codex',requested=MODEL,effort='medium',seconds=round(time.monotonic()-begin,2),
               exitCode=p.returncode,tools=0,reported=None)
    final=[];done=0;errors=[];failure=False
    for line in p.stdout.splitlines():
        try:event=json.loads(line)
        except ValueError:failure=True;continue
        t=event.get('type','')
        if t=='turn.completed':
            done+=1
            if isinstance(event.get('model'),str):stats['reported']=event['model']
            stats['tokens']={k:v for k,v in (event.get('usage')or{}).items() if k.endswith('_tokens') and type(v)is int}
        if t in ('turn.failed','error'):errors.append(str(event))
        if t=='turn.failed':failure=True
        if t.startswith('item.'):
            item=event.get('item',{})
            if item.get('type') not in ('agent_message','plan','reasoning','error'):stats['tools']+=1
            if t=='item.completed' and item.get('type')=='agent_message':final.append(item.get('text',''))
    check(stats['tools']==0,'provider','返回了未授权的工具事件，本轮作废。')
    if failure or not final or done!=1 or p.returncode:
        msg=(p.stderr.decode('utf8','replace')+str(errors)).lower()
        reason='无完整结果'
        for pattern,label in [('login','未登录'),('401','认证失败'),('not supported','模型不可用'),
            ('unauthorized','认证失败'),('rate limit','达到调用限额'),('schema','结构契约不兼容'),
            ('connection','连接失败'),('reconnecting','无法连接'),('not found','缺少组件')]:
            if pattern in msg:reason=label;break
        raise Halt('provider','联网生成失败，'+reason+'。没有自动切换模式。',[stats])
    result=unique_json(final[-1]);stats['responseHash']=hashlib.sha256(enc(result).encode()).hexdigest()
    return result,stats

def propose(prompt,*,engine=None,feedback=None,onstage=lambda s:None):
    """Engine injection is limited to local automated tests. Web callers cannot provide it."""
    check(isinstance(prompt,str) and 0<len(prompt)<=1800 and prompt.strip() and all(
        c in '\n\t\r' or (c.isprintable() or c=='\u3000') and c not in '\u2028\u2029\u202e' for c in prompt),
        'prompt','需求应为 1 到 1800 字符的可读文本。')
    previous=None;notice=None;tries=[]
    for attempt in range(3):
        onstage('联网生成电路提案' if not attempt else '依据校验结果重新设计')
        payload=INSTRUCTION+'\n器件引脚顺序和额定范围\n'+enc(catalog())+'\n请求数据\n'+enc(
            dict(request=prompt,previous=previous,issue=notice))
        result,stats=(engine or infer)(payload)
        tries.append(stats)
        check(type(result)is dict and result.get('status')in ('design','clarify','unsupported'),
              'provider','模型返回的结构不完整。')
        if result['status']!='design':raise Halt(result['status'],text(result['message'],1200),tries)
        previous=result.get('design')
        try:
            d=validate(previous)
            if feedback:feedback(d)
            return d,dict(mode='injected' if engine else 'online',attempts=tries,message=text(result['message'],1200),
                requestHash=hashlib.sha256(prompt.encode()).hexdigest())
        except Halt as e:
            notice=e.public()
            if e.code in ('private','origin','identity') or attempt==2:raise
            stats['correction']=notice
            if isinstance(previous,dict):previous.pop('identity',None)
    raise Halt('provider','未获得可行方案。')
