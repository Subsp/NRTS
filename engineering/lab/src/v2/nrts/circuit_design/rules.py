"""Bind actual geometry, electrical measurements and native editor reports to SysML usages."""
from __future__ import annotations
from pathlib import Path
import json,hashlib
from .input import check
from ..unified_drc.model import Model,evaluate,LAW
from ..electronics.runtime import Runtime
from ..kernel import digest

EXTENSIONS="""
    constraint def WithinReal {
        in measured : Real;
        in lowerBound : Real;
        in upperBound : Real;
        measured >= lowerBound and measured <= upperBound
    }
    constraint def WithinVoltage {
        in measured : ElectricPotentialValue;
        in lowerBound : ElectricPotentialValue;
        in upperBound : ElectricPotentialValue;
        measured >= lowerBound and measured <= upperBound
    }
    constraint def WithinTime {
        in measured : TimeValue;
        in lowerBound : TimeValue;
        in upperBound : TimeValue;
        measured >= lowerBound and measured <= upperBound
    }
"""
def library():return LAW.read_text('utf8').rstrip()[:-1]+EXTENSIONS+'}\n'
def rulebook(d,b,geometry,simulation,native,src,rt=None):
    rt=rt or Runtime()
    plan=Model('CircuitEvidence',digest(src.encode()),'circuit-design')
    def no(label,name,value,kind,gate=True):
        plan.part(name+'Readout',{'findingCount':int(value)})
        plan.check(name,'NoFinding',{'reported':name+'Readout.findingCount'},int(value)==0,
          label=label,stage=kind,measured=value,unit='条',limit='= 0',blocking=gate)
    def exact(label,name,value,want,kind):
        plan.part(name+'Readout',{'actualCount':int(value),'requiredCount':int(want)})
        plan.check(name,'ExactCount',{'observed':name+'Readout.actualCount','expected':name+'Readout.requiredCount'},
           value==want,label=label,stage=kind,measured=value,unit='项',limit='= '+str(want),blocking=True)
    if geometry:
        no('几何与连通性违规','geometryClear',geometry['errors'],'routing')
        exact('放置覆盖','placementComplete',geometry['components'],len(d['parts']),'layout')
        exact('铜连接的完整网络','netsComplete',geometry['connected'],geometry['totalNets'],'routing')
        exact('已建模的接点','contactComplete',geometry['ends'],sum(bool(n)for p in d['parts']for n in p['pins']),'model')
        no('求解器未布通网络','mazeComplete',len(b['routing']['failed']),'routing')
        for k,mn,label in [('edge',.50,'铜到板边'),('gap',d['gap'],'异网铜间距'),('viaToPad',.15,'过孔到焊盘'),
                            ('trackWidth',min([d['trace']]+[q['mm'] for q in d['widths']]),'最窄线宽')]:
            item=geometry['minimum'][k]
            if item is None:continue
            key=k+'Value';v=item['mm']
            plan.part(key,{'actualLength':(v,'mm'),'requiredLength':(mn,'mm')})
            plan.check(k+'Holds','Clearance',dict(observed=key+'.actualLength',minimum=key+'.requiredLength'),
                v>=mn,label=label,stage='routing',measured=v,unit='mm',limit='≥ '+str(mn),blocking=True,detail=' / '.join(filter(None,[item['a'],item['b']])))
    if simulation:
        for i,q in enumerate(simulation['checks'],1):
            key='reading'+str(i)
            unit=q['unit'];values=[q['measured'],q['low'],q['high']]
            kind,ty,factor={'V':('WithinVoltage','V',1),'mV':('WithinVoltage','V',.001),
                 'ns':('WithinTime','s',1e-9)}.get(unit,('WithinReal','Real',1))
            fields=['measured','lowerBound','upperBound']
            props={n:(round(y*factor,18),ty)for n,y in zip(fields,values)}
            props.update(testName=q['label'],reportedUnit=unit)
            plan.part(key,props)
            plan.check('observed'+str(i),kind,{s:key+'.'+s for s in fields},q['ok'],label=q['label'],stage='electrical',
                measured=q['measured'],unit=unit,limit=str(q['low'])+' ～ '+str(q['high']),blocking=True,
                detail=q.get('detail',''))
        if simulation['goals']:
            exact('电气目标覆盖','goalsTested',simulation['evaluatedGoals'],simulation['goals'],'electrical')
    if native:
        for k,label in [('board','原生板图违规'),('schematic','原生原理图报告'),('unconnected','原生未布通'),
                     ('unverified','原生未完成检查'),('mismatches','三方逐脚差异'),('importDifferences','导入前后几何差异'),
                     ('importGeometry','回读几何违规')]:
            no(label,'native'+k.title(),native['summary'][k],'native')
        exact('含留空脚的原生引脚覆盖','pinsRead',native['pins'],sum(len(p['pins'])for p in d['parts']),'native')
        count=sum(bool(n)for p in d['parts']for n in p['pins'])
        for kind,title in (('sch','原理图'),('pcb','板图')):
            exact(title+'独立分组归网数','blocks'+kind.title(),native['grouped'][kind]['assignments'],count,'native')
        if native['comparisonRows'] is not None:
            no('跨图比较试验接口差异','comparisonDiagnostic',native['comparisonRows'],'diagnostic',False)
        else:
            no('跨图比较试验接口未返回结果','comparisonMissing',1,'diagnostic',False)
    law=library();body=plan.emit()
    result=evaluate(rt,plan.name,body,plan.expected,law)
    for row in result['verdicts']:row.update(plan.expected[row['key']])
    result['blockingFailed']=sum(1 for row in result['verdicts'] if row['blocking'] and not row['ok'])
    result['diagnosticFailed']=sum(1 for row in result['verdicts'] if not row['blocking'] and not row['ok'])
    result.update(library=digest(law.encode()),design=plan.source,evidence=digest(body.encode()))
    return result,body,law
