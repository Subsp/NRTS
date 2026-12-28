"""Guarded, unit-explicit engineering observations. No hardware commands or firmware execution."""
from __future__ import annotations
import math
import re
from .evidence import decode, fingerprint
from ..kernel import require
from .route import gap,point,MM

SAMPLE_R=(470,820,1000,1200,1500,2200,3300)
SCENARIO=dict(lossMax=0.0015,tauMaxUs=15,capPlus=0.20,seriesTolerance=0.01,shuntTolerance=0.01,
              idealSource=True,nominalSupplyV=3.3,approved=False)
ROUTE_NETS=('USB_5V','USB_CC1')


def trace(evidence,labels):
    groups={x['name']:x for x in evidence['links']}
    rows=[groups[k] for k in labels]
    require(all(x["matches"] and x["ordered"] and x["board"] is not False for x in rows),
            'eda.binding','unconfirmed path')
    return [dict(name=x['name'],element=x['element'],file=x['file'],line=x['modelLine'],
                 tableLine=x['tableLine'],endpoints=x['expected']) for x in rows]


def component_parameters(e):
    chains=trace(e,['探头信号 SOIL_AO','R10 阻性通路','湿度电压 SOIL_ADC','电压滤波 SOIL_ADC','电压下拉 SOIL_ADC'])
    require(e['networks']['SOIL_AO']==['J8.3','R10.1']
            and e['networks']['SOIL_ADC']==['C13.1','R10.2','R11.1','U1.7']
            and {'R11.2','C13.2','J8.1'}.issubset(e['networks']['GND']),
            'eda.input_network','inapplicable input circuit')
    values={name:e['parts'][name]['value'] for name in ('R10','R11','C13')}
    def ohms(value):
        m=re.fullmatch(r'(\d+(?:\.\d+)?)([RkM]) 1%',value)
        require(m is not None,'eda.resistor','unverified tolerance or unit')
        return float(m[1])*{'R':1,'k':1000,'M':1000000}[m[2]]
    m=re.fullmatch(r'(\d+(?:\.\d+)?)n X7R',values['C13'])
    require(m is not None,'eda.capacitor','unverified dielectric or unit')
    r,shunt,cap=ohms(values["R10"]),ohms(values["R11"]),float(m[1])*1e-9
    require(0<r<1e7 and 0<shunt<1e9 and 0<cap<=.001,'eda.parameters','out of scope')
    return dict(seriesOhm=r,shuntOhm=shunt,capF=cap,parts=values,
                valueLines={k:e['parts'][k]['valueLine'] for k in values},modelLinks=chains)


def filter_case(measured,series,scenario=SCENARIO):
    require(type(series) in (int,float) and 1<=series<=1e6,'eda.study_parameter','series resistance')
    high=series*(1+scenario['seriesTolerance'])
    lo=measured['shuntOhm']*(1-scenario['shuntTolerance'])
    hi=measured['shuntOhm']*(1+scenario['shuntTolerance'])
    cap=measured['capF']*(1+scenario['capPlus'])
    # Independent calculation: ideal source, negligible ADC load, capacitor at the sampling node.
    loss=high/(high+lo)
    upper=high*cap*1e6
    exact=upper*hi/(high+hi)
    return dict(seriesOhm=series,original=series==measured['seriesOhm'],loss=loss,
                fullScaleLossMv=1000*scenario['nominalSupplyV']*loss,
                upperUs=upper,parallelUs=exact,lossMargin=scenario['lossMax']-loss,
                tauMarginUs=scenario['tauMaxUs']-upper,lossOk=loss<=scenario['lossMax'],
                timeOk=upper<=scenario["tauMaxUs"])


def ordered_events(row):
    events=row["泵动作记录"]
    require(len(events)>=3 and all(isinstance(e,list) and len(e)==3 and type(e[0]) is int
            and e[0]>=0 and e[1] in ('pump','motor_enabled') and type(e[2]) is int and e[2] in (0,1)
            for e in events) and all(a[0]<=b[0] for a,b in zip(events,events[1:])),
            'eda.events','unknown input or non-monotonic time')
    require(row["检查数"]==row["通过数"]+len(row["未通过"]) and row["检查数"]>0 and
            re.fullmatch('[a-f0-9]{64}',row['镜像指纹']),"eda.bench","invalid evidence")
    state={"motor_enabled":0,"pump":0}
    frames=[]
    overlap=[]
    collapsed={}
    for n,(ms,signal,value) in enumerate(events,1):
        old=state[signal]
        require(old!=value,'eda.event_shape','expected transitions with both outputs initially off')
        state[signal]=value
        danger=state['motor_enabled']==state['pump']==1
        if danger:
            overlap.append(ms)
        frames.append(dict(index=n,ms=ms,signal=signal,value=value,motor=state['motor_enabled'],pump=state['pump'],both=danger))
        collapsed[ms]=danger
    enable,=[v['index'] for v in frames if v['signal']=='motor_enabled' and v['value']==1]
    stop,=[v['index'] for v in frames if v['signal']=='motor_enabled' and v['value']==0]
    start=next(v['index'] for v in frames if v['signal']=='pump' and v['value']==1)
    require(enable<min(stop,start) and overlap==row["互锁重叠"] and
            bool(overlap)==('pump_from_hold.pin_interlock' in row['未通过']),
            'eda.trace_disagreement','historical record inconsistent')
    return dict(image=row['镜像指纹'],checks=row['检查数'],passed=row['通过数'],failed=row["未通过"],
                events=frames,motorStop=stop,pumpStart=start,overlap=overlap,
                endOfMillisecond=[t for t,v in collapsed.items() if v])


def historical(basis,e):
    hist=decode(basis.data['机器码台架历史核对.json'])
    events={label:ordered_events(hist['结果'][label]) for label in ('原版','修订版')}
    require(events['原版']['image']!=events['修订版']['image'],'eda.same_image','comparison')
    links=trace(e,['定时泵指令','水泵开关 PUMP_CMD','R6 阻性通路','栅极 PGATE','驱动使能 nEN'])
    require({'U1.14','R6.1'}<=set(e['networks']['PUMP_CMD']) and {'Q1.1','R6.2'}<=set(e['networks']['PGATE'])
            and {'U1.15','U4.1'}<=set(e['networks']['nEN']),'eda.chain','pump / stepper circuit')
    src={}
    for name,keys in [('control.c.txt',["if(cmd=='P')","if(c->state==PUMP)"]),
                      ('target.c.txt',['if(out.pump){','pin(GPIOB,0,true);','pin(GPIOA,7,true);']),
                      ('电脑直连、烧录与联合数据.txt',['JP1 短接 1–2 选择电脑下发命令']),
                      ('Procedure.sysml',["transition '待机 收到 开泵'","transition '定时泵送 收到 一秒到时'",
                                           "transition '定时泵送 收到 急停'"])]:
        code=basis.data[name].decode('utf-8-sig').splitlines()
        src[name]=[]
        for token in keys:
            index,=[i for i,v in enumerate(code,1)if (token==v.strip() if token.startswith('pin(') else token in v)]
            src[name].append(index)
    when,off,on=src['target.c.txt']
    require((off,on)==(when+1,when+2),'eda.pin_write_order','source snippet changed')
    return dict(archive=hist['来源压缩包'],sha256=hist['包指纹'],freshRun=False,versions=events,
                modelLinks=links,sourceLines=src,associationWithCurrentBoard=None,
                scope="按存档数组原顺序重算。台架镜像未重跑，当前板未指定固件，未确定真实重叠时长。")


def profile(basis,e):
    sample=component_parameters(e)
    return dict(history=historical(basis,e),filter=dict(measured=sample,assumptions=SCENARIO,
        rows=[filter_case(sample,r) for r in sorted({*SAMPLE_R,sample["seriesOhm"]})]))


def loaded_segments(board,receipt):
    pcb=receipt['results'][0]
    ids=pcb['lineIds']
    require(sorted(ids)==sorted(pcb['listedIds']) and len(ids)==pcb['lines']==len(set(ids))
            and set(ids)<=board.lines.keys(),'eda.line_ids','native enumeration')
    missing=[]
    for k in sorted(board.lines.keys()-set(ids)):
        l=board.lines[k]
        missing.append(dict(key=k,net=l.get("netName"),layer=l['layerId'],
                    lengthMm=math.dist(*point(l))*MM,widthMm=l['width']*MM,
                    endpoints=point(l),record=board.rows['LINE',k][0]))
    return dict(loaded=len(ids),stored=len(board.lines),idSetHash=fingerprint(sorted(ids)),missing=missing)


def copper(board):
    ((kind,key),(_,v)),=[(a,b)for a,b in board.rows.items() if a[0]=='POURED']
    paths=v["pourFill"]
    require(paths and all(x.get("fill") is True and x.get("path") for x in paths),'eda.empty_fill','fill')
    return dict(key=key,hash=fingerprint(paths),
                geometry=fingerprint([{k:v for k,v in p.items()if k!='id'}for p in paths]))


def frozen(board):
    """Immutable projection, calculated again after a fresh import, before any editor save."""
    def immutable(k,v):
        if k=='COMPONENT':
            return dict(v,attrs={name:value for name,value in v['attrs'].items() if name!='Channel ID'})
        if k=='LINE':
            return {k:x for k,x in v.items() if k not in ('startX','startY','endX','endY')}
        return v
    return {title:fingerprint(sorted(((kind,key,immutable(kind,v))for (kind,key),(_,v)in board.rows.items()
        if kind in names),key=str)) for title,names in (
        ('ruleSet',('RULE','RULE_SELECTOR')),('layout',('LINE','ATTR','NET','COMPONENT','PAD_NET','PAD','VIA','POUR','POLY',
                                              'REGION','LAYER','LAYER_PHYS','RULE','RULE_SELECTOR')))}


def measurements(board,initial,report,cases,e):
    values={}
    require([c['net']for c in cases]==list(ROUTE_NETS),'eda.case','incorrect connector pair')
    for c in cases:
        slot=board.slots[c['slot']]
        # Re-evaluate every stored segment of that net, not just the local trial chain.
        d,key=min((gap(l,slot),k)for k,l in board.lines.items() if l.get("netName")==c["net"])
        values[c["net"]]=dict(primitive=key,slot=c['slot'],limitMm=c['requiredMm'],
                              gapMm=round(d,9),marginMm=round(d-c['requiredMm'],9))
    return dict(checks=report['count'],failedItems=report['failedItems'],
            disconnected=report['categories'].get('No Connection',0),channels=report['channelDelta'],
            pinDelta=report['pinDelta'],schematicErrors=report["schematic"]["errors"],
            schematicWarnings=report["schematic"]["warnings"],geometry=values,signatures=frozen(board),
            signatureChanges=sum(frozen(initial)[k]!=v for k,v in frozen(board).items()),
            membershipErrors=(len(e['membership']['missing'])+len(e['membership']['extra'])+
               abs(e['membership']['expected']-e['membership']['keyMatches'])),
            linkErrors=sum(not x['matches'] or x.get("board") is False for x in e['links'])+
                       sum(not x['matches'] for x in e['tableParts']))
