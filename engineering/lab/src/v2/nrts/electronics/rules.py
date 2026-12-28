"""Generate executable SysML v2 overlays from measured values. Input sources stay untouched."""
from __future__ import annotations
from .evidence import fingerprint
from ..kernel import require
import math
import re


class Overlay:
    def __init__(self,name,binding):
        require(re.fullmatch('[A-Za-z][A-Za-z0-9]*',name),'eda.package','package')
        self.name=name
        self.binding=binding
        self.values={}
        self.checks={}
        self.rules={}
    def value(self,key,value,unit=None):
        require(type(value) in (int,float) and math.isfinite(value) and key not in self.values,
                'eda.model_value',key)
        unit_map={'mm':'LengthValue','ohm':'ResistanceValue','F':'CapacitanceValue','s':'TimeValue'}
        qty=unit_map[unit] if unit else 'Integer' if type(value)==int else 'Real'
        number=str(value) if type(value)==int else format(value,'.13g')
        self.values[key]=f': {qty} = {number}'+(f' [{unit}]' if unit else '')
    def check(self,key,expression,title,group,value,limit,ok,unit,*,relation='==',note=''):
        require(type(ok)==bool and key not in self.checks,'eda.model_check',key)
        self.checks[key]=expression
        self.rules[key]=dict(title=title,group=group,actual=value,limit=limit,ok=ok,unit=unit,relation=relation,note=note)
    def emit(self):
        lines=['// Derived study only. Source binding '+fingerprint(self.binding),
            'package '+self.name+' {','    private import ScalarValues::*;']
        if any('[' in v for v in self.values.values()):
            lines+=['    private import ISQ::*;','    private import SI::*;']
        lines+=['    part sample[1] {']
        lines+=['        attribute '+k+' '+v+';' for k,v in self.values.items()]
        lines+=['    }']
        lines+=['    assert constraint '+k+' { '+v+' }' for k,v in self.checks.items()]
        return '\n'.join(lines+['}',''])


def board_rules(stage,m,bind):
    model=Overlay('Review'+stage,bind)
    for k,title,group in (
        ('checks','板级违规','板级检查'),('failedItems','执行失败项','板级检查'),
        ('disconnected','未连接项','板级检查'),('channels','图板通道差异','图板一致性'),
        ('pinDelta','两份网表相对原件的引脚差异','图板一致性'),
        ('signatureChanges','冻结字段与规则变化','变更范围'),
        ('linkErrors','系统关系及器件型号差异','系统追踪'),
        ('membershipErrors','焊盘归网及原生键差异','系统追踪'),
        ('schematicErrors','原理图错误','原理图'),('schematicWarnings','原理图警告待评审','评审提醒')):
        model.value(k,m[k])
        model.check(k+'Clear','sample.'+k+' == 0',title,group,m[k],0,m[k]==0,'项',
            note='零警告仅作提示条件，不代替人工裁决。' if k=='schematicWarnings'else '')
    for k,net,title in [('power','USB_5V','接口供电线至定位孔'),('channel','USB_CC1','通道配置线至定位孔')]:
        item=m['geometry'][net]
        model.value(k+'Gap',item['gapMm'],'mm')
        model.value(k+'Limit',item['limitMm'],'mm')
        model.check(k+'Clearance','sample.'+k+'Gap >= sample.'+k+'Limit',title,'几何复算',
                    item['gapMm'],item['limitMm'],item['gapMm']>=item['limitMm'],'毫米',relation='>=',
                    note='按实际线宽、孔半径及线段最近点计算，遍历该网络的全部存档直线。')
    return model


def history_rules(history,bind):
    model=Overlay('InterlockStudy',bind)
    for version,key in (('原版','original'),('修订版','revision')):
        x=history["versions"][version]
        model.value(key+'DisableIndex',x['motorStop'])
        model.value(key+'StartIndex',x['pumpStart'])
        model.check(key+'Sequence',f'sample.{key}DisableIndex < sample.{key}StartIndex',
            version+'先关电机再开泵','历史互锁',x['motorStop'],x['pumpStart'],
            x['motorStop']<x['pumpStart'],'事件序号',relation='<',note='同一毫秒内按记录顺序逐项回放，不估计间隔。')
        conditions=[]
        for frame in x['events']:
            prefix=key+str(frame['index'])
            model.value(prefix+'Motor',frame['motor'])
            model.value(prefix+'Pump',frame['pump'])
            conditions.append('(sample.'+prefix+'Motor + sample.'+prefix+'Pump <= 1)')
        model.check(key+'Exclusive',' and '.join(conditions),version+'无电机与泵并发','历史互锁',
                    len(x['overlap']),0,not x["overlap"],'次',note='逐事件检查两个使能量之和。仅覆盖存档内的启停序列。')
    return model


def filter_rules(data,bind):
    model=Overlay('InputStudy',bind)
    sample=data['measured']
    a=data['assumptions']
    model.value('loadResistance',sample['shuntOhm'],'ohm')
    model.value('inputCapacitance',sample['capF'],'F')
    model.value('lossLimit',a['lossMax'])
    model.value('timeLimit',a['tauMaxUs']*1e-6,'s')
    model.value('seriesUpperFactor',1+a["seriesTolerance"])
    model.value('shuntLowerFactor',1-a["shuntTolerance"])
    model.value('capUpperFactor',1+a["capPlus"])
    model.values["shuntLow"]="= loadResistance * shuntLowerFactor"
    for i,x in enumerate(data['rows'],1):
        key='candidate'+str(i)
        title=str(int(x['seriesOhm']))+' 欧姆'
        model.value(key+'Resistance',x['seriesOhm'],'ohm')
        model.values[key+'High']='= '+key+'Resistance * seriesUpperFactor'
        high='sample.'+key+'High'
        model.check(key+'Loss',high+' <= sample.lossLimit * ('+high+' + sample.shuntLow)',
            title+'直流衰减','输入试算',x['loss']*100,a['lossMax']*100,x['lossOk'],'%',relation='<=',
            note='理想电压源，取串阻上限与并阻下限。限值为研究假设。')
        model.check(key+'Time',high+' * sample.inputCapacitance * sample.capUpperFactor <= sample.timeLimit',
            title+'时间常数保守上界','输入试算',x['upperUs'],a['tauMaxUs'],x['timeOk'],'微秒',relation='<=',
            note='忽略并阻缩短时间常数的作用，电容上浮为假设。')
    return model


def uncertain_probe(runtime):
    """Counterexample, outside the qualified check set. Never pick the more favorable answer."""
    model=Overlay('InstanceProbe',{})
    model.value("openCount",1)
    model.check('noOpen','sample.openCount == 0','未定实例对照','反例',1,0,False,'项')
    text=model.emit().replace('part sample[1]','part sample')
    tested=runtime.evaluate(model.name,text,model.rules,strict=False)
    return text,tested
