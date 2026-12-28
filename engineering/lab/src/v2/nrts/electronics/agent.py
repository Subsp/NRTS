"""Closed NRTS tool surface. Only bounded measurements are returned. No choice of file, shell,
network, session, application or permission is available to the model.
"""
import threading
from typing import Annotated,Literal
import time
from pydantic import Field

from ..agent.contract import Ledger,tool,result
from ..agent.gateway import Gateway
from ..agent.provider import CodexProvider
from ..kernel import require,Problem
from .experiments import filter_case
from .study import NAMES

Phase=Literal['Source','Repour','Route','Candidate']
Margin=Annotated[int,Field(ge=0,le=50)]
Rank=Annotated[int,Field(ge=1,le=100)]
Ohms=Annotated[int,Field(ge=1,le=1000000)]
CHANNEL_LABELS=('接口供电','通道配置')
CATEGORIES={'Netlist Error':'网表','No Connection':'未连接','Safe Spacing':'间距'}


def report_card(r):
    c=r['comparator'].get('loaded',{})
    return dict(板级违规=r['count'],执行失败=r['failedItems'],
        分组={CATEGORIES.get(k,'其他'):v for k,v in r["categories"].items()},
        地覆铜间距=r['rules'].get('Ground pour clearance',0),
        飞线=r['ratlines']['count'],图板通道差异=r['channelDelta'],器件引脚数=r['pinCount'],逐脚差异=r['pinDelta'],
        双侧独立导出归网数=[x["assignments"]for x in r['grouped']],原理图错误=r['schematic']['errors'],
        原理图警告=r['schematic']['warnings'],交叉比较异常数=c.get('count'),比较中版图侧为空=c.get('missingSecond'),
        范围='独立副本。交叉比较冲突未裁决，板级通过不能批准发布。')


def options_card(cases,*,ranks=(0,0)):
    rows=[]
    for i,c in enumerate(cases):
        row=dict(位置=CHANNEL_LABELS[i],已试算=c['tested'],通过局部筛选=c['feasible'],单位='毫米',
                 原始=c['initialMm'],规则=c['requiredMm'],留量=c['extraMm'])
        if ranks[i]<len(c['options']):
            chosen=c['options'][ranks[i]]
            row.update(序号=ranks[i]+1,间距=chosen['clearanceMm'],位移和=chosen['travelMm'],
                       平移量=chosen['offsetMm'],段数=len(chosen['keys']))
        rows.append(row)
    return rows


def risk_card(rules,mapping,warning_unread):
    return dict(逐端核对的连接条数=mapping['edges'],两端合计含复用=2*mapping['edges'],状态转换数=len(mapping["transitions"]),
        独立约束求值=[dict(检查组=k,核验数=r['verified'],两引擎及独立复算相符=r['agreed'],满足=r['passed'])
                  for k,r in rules.items()],
        审阅状态="待人工评审，未发布，未接到远端工程",
        未决=['原理图警告','跨图比较异常','固件与板卡未绑定','无硬件实测','输入试算的限值未经批准']+
              (['原始归档有直线未被编辑器枚举'] if warning_unread else []))


class CircuitProvider(CodexProvider):
    def channel(self,ledger):
        # The base workbench keeps its existing grouped gateway. This entry advertises
        # exactly a frozen electronics registry, never the generic workspace toolbox.
        require(type(ledger.project) in (TrialProject,ReviewProject),'eda.registry','unknown ledger')
        return Gateway(ledger,scoped=False,grouped=False)


class Project:
    rev=1
    completed=()
    share_names=False
    excerpt_grants=design_grants=probe_grants=()
    documents=groups={}
    granted=draft=False
    pending_info=None
    previous_work=()
    def __init__(self,e,analysis,verify):
        self.e=e
        self.analysis=analysis
        self.verify=verify
    def check(self):
        self.verify()
    @tool
    def coverage(self):
        """核对资料范围、原始模型的可执行规则数、图板关系、系统端点和未归网覆盖。只回传计数。"""
        e=self.e
        m=e['membership']
        s=e['summary']
        return result(dict(电路板=s["layouts"],原理图页=s["sheets"],器件=s["placed"],原有模型文件=len(e['modelFiles']),
             既有可执行断言=e['modelSummary']['rules'],同网关系=e["connectionMatches"],阻性通路不合网=e["pathMatches"],
             有向流=sum(x["kind"]=="有向流" for x in e["links"]),系统有序关系匹配=e['orderedMatches'],
             已核器件型号=e['typeMatches'],具名网络=s["nets"],模型归网=m['actual'],归网原生键匹配=m['keyMatches'],
             器件焊盘=s["owned"],无网器件焊盘=s["owned"]-s["assigned"],独立焊盘=s["pads"]-s["owned"],
             范围="资料是虚拟台架，仅在隔离副本验证，未授权正式写入。"),"circuit",panel='mapping')
    @tool
    def event_order(self):
        """按每次输出写入而非毫秒快照复核泵与电机互锁，分开原版与修订版历史台架记录。"""
        h=self.analysis["history"]["versions"]
        return result(dict(对象="历史存档，未重跑机器码，未绑定当前板，未实测，无法确定重叠时长",
            版本=[dict(版本=k,关电机事件序号=v['motorStop'],开泵事件序号=v['pumpStart'],逐项重叠毫秒=v['overlap'],
                     仅看毫秒末重叠=v["endOfMillisecond"],整组历史通过=v['passed'],总检查=v['checks'])for k,v in h.items()]),
            'circuit',panel='events')
    @tool
    def input_response(self,ohms:Ohms=1000):
        """试算探头输入滤波的直流衰减和时间常数上界。串联电阻单位为欧姆，限值和电容偏差是试验假设。"""
        data=self.analysis['filter']
        row=filter_case(data["measured"],ohms)
        a=data["assumptions"]
        return result(dict(研究条件="理想电压源，忽略采样负载，电阻偏差取资料值，电容假设上浮百分之二十。非验收或换料依据。",
            试算欧姆=ohms,原设计欧姆=data['measured']['seriesOhm'],衰减百分数=round(row['loss']*100,6),
            衰减限值百分数=a['lossMax']*100,时间常数上界微秒=round(row['upperUs'],5),上界限值微秒=a['tauMaxUs'],
            两项都满足=row['timeOk'] and row['lossOk'],仅计算未修改=True),'circuit',panel='input',ohms=ohms)


class TrialProject(Project):
    stage="空白隔离试验。可核查、重算覆铜、试算局部避让、核对空通道并重开验证。宿主仅允许本次试验副本，回复用 finding。"
    def __init__(self,study):
        super().__init__(study.e,study.analysis,study.recheck)
        self.s=study
        self.queries=0
    @tool
    def native_baseline(self):
        """在一次性目录导入原归档并运行板级检查、原理图检查和独立双格式网表检查。全程保持原件只读。"""
        r=self.s.reports.get("Source") or self.s.start()
        return result(report_card(r),'circuit',panel='board',stage='Source')
    @tool
    def rebuild_ground(self):
        """已有原始检查后，在新副本重算接地覆铜并保存该试验副本，关闭后复查。不会修改规则。"""
        r=self.s.reports.get('Repour') or self.s.repour()
        return result(report_card(r),'circuit',panel='board',stage='Repour')
    @tool
    def explore_clearance(self,extra_micrometres:Margin=10):
        """重算覆铜后针对剩余间距项搜索两组三线段小幅平移，按总位移升序。留量为微米，默认十微米。最多六轮。"""
        require(self.queries<6,'eda.budget','search limit')
        self.queries+=1
        cases=self.s.search(extra_micrometres)
        proof=self.s.precheck[1]
        return result(dict(局部试算=options_card(cases),首选项模型预检=dict(两工具一致=proof['agreed'],
            符合=proof['passed'],检查=proof['verified'],可试改=proof['eligible'],
            拒绝原因=[v['title']+'不满足' for v in proof['rules'] if not v['ok']]),
            限制='两组独立筛选，序号从一开始。按所指定留量，无组合时不可降低要求。首选位移最小，仍须原生复查。'),
                      'circuit',panel='routes',stage='Repour',extra=extra_micrometres)
    @tool
    def try_spacing(self,power_rank:Rank=1,config_rank:Rank=1):
        """选择最近搜索里的供电组、通道配置组各一个序号。在独立副本试改走线端点并做原生复查，仅一次。"""
        rows=[power_rank-1,config_rank-1]
        r=self.s.trial(rows)
        return result(dict(实测=report_card(r),局部几何=options_card(self.s.cases,ranks=rows),
            试改前两种建模工具一致通过的门槛数=self.s.precheck[1]['passed'],
            坐标字段变化=len(self.s.plan['operations']),改线段数=self.s.plan['delta']['counts']['PCB.LINE']),
            'circuit',panel='routes',stage='Route')
    @tool
    def try_empty_channels(self):
        """仅剩一项网表错误且逐脚一致时，按实例回填空白通道字段，生成隔离副本并从归档全新导入验收。"""
        r=self.s.propose()
        d=self.s.delta
        return result(dict(结果=report_card(r),更改记录数=len(d['changed']),覆铜=d['counts']['POURED'],
            线段=d["counts"]["LINE"],空白通道=d['counts']['COMPONENT'],不变记录=d['unchanged'],
            可逆已复查=self.s.roundtrip['recordStreamRestored'],正式写入=False),
            'circuit',panel='diff',stage='Candidate')
    @tool
    def recheck_candidate(self):
        """候选归档再次重开，另建干净工程重算覆铜、保存后重开，确认计数、网表和覆铜轮廓。"""
        r=self.s.repeat()
        return result(dict(含首次的四次违规数=r["counts"],独立导入次数=r['copies'],覆铜轮廓不变=r["contourUnchanged"],
            原生直线已存=self.s.enumeration['Candidate']['stored'],原生直线已读=self.s.enumeration['Candidate']['loaded']),
            'circuit',panel='board',stage='Candidate')
    @tool
    def verify_models(self):
        """归档重开复核后执行系统约束，比较两种运行时和独立复算，形成只供工程管理评审的本地证据。"""
        r=self.s.evaluate()
        self.s.save()
        return result(risk_card(r,self.s.xref,self.s.enumeration['Candidate']['missing']),
            'circuit',panel='rules',stage='Candidate')


class ReviewProject(Project):
    stage="本机隔离试验的复核。仅有冻结回执和参数计算，无保存或批准权。不要声称本轮重新打开了编辑器。"
    def __init__(self,data,verify):
        super().__init__(data['source'],data['profile'],verify)
        self.d=data
    @tool
    def audit_board(self,phase:Phase='Candidate'):
        """读特定阶段的原生检查、飞线和网表回执。Source 原始、Repour 重算、Route 避让、Candidate 交付副本。"""
        return result(dict(阶段=phase,隔离试验存档=report_card(self.d['reports'][phase])),
                      'circuit',panel='board',stage=phase)
    @tool
    def compare_changes(self):
        """比较各步原生检查、走线位移、规则、试验归档复开和精确逆操作，定位候选变动。"""
        d=self.d
        return result(dict(四阶段依次为="原始、覆铜、避让、通道核对",
            违规数=[d["reports"][k]['count']for k in NAMES],复开含重新覆铜=d['confirmation']['counts'],
            局部试算=options_card(d['cases'],ranks=d['study']['ranks']),原件总记录=d['delta']['sourceRows'],
            原样保留=d['delta']['unchanged'],覆铜记录=d['delta']['counts']['POURED'],
            空白通道=d['delta']['counts']['COMPONENT'],线段=d['delta']['counts']['LINE'],
            规则或冻结字段变化=d['metrics']['Candidate']['signatureChanges'],
            逆变更还原记录流=d['roundtrip']['recordStreamRestored'],正式写入=False),
            'circuit',panel='diff',stage='Candidate')
    @tool
    def review_gate(self):
        """检查系统模型、板图警告和工程管理移交条件，区别已通过、冲突、未覆盖和待批准。"""
        d=self.d
        card=risk_card(d['rules'],d['mapping'],d['enumeration']['Candidate']['missing'])
        card.update(接收对象数=5,板级复核=report_card(d["reports"]["Candidate"]),
                    归档未枚举短线数=len(d["enumeration"]["Candidate"]["missing"]),
                    反例='未指定部件实例数时，一个工具未定，另一工具判失败。试验正式检查均使用显式单实例。')
        return result(card,'circuit',panel='handoff',stage='Candidate')


def ask(project,question,*,history=(),stop=None,feedback=None,provider=None):
    require(isinstance(question,str) and 1<=len(question.strip())<=1500,'agent.input','question')
    require(type(project)in (TrialProject,ReviewProject),'eda.registry','invalid project')
    start=time.monotonic()
    ledger=Ledger(project,limit=18,timeout=640 if isinstance(project,TrialProject) else 220,stop=stop)
    ledger.observations={}
    if feedback:
        feedback(ledger)
    engine=provider or CircuitProvider()
    stats={}
    try:
        answer=engine.run(ledger,question,list(history),stats)
        require(answer.type!='preview','eda.review_only','no approval endpoint')
        view=ledger.finish(answer)
        require(not view or view.kind=='circuit','eda.presentation','invalid view')
        return dict(provider=engine.identity,stats=stats,seconds=round(time.monotonic()-start,2),
                answer=answer.model_dump(),events=ledger.events,receipts=ledger.observations,
                display=view.args if view else None,summary=ledger.summary())
    finally:
        ledger.stop.set()
