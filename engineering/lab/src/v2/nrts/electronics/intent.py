"""Pre-layout model check. All numbers and endpoints come from the host-side finite search.
Both solvers must agree on the predicted *whole-net* gap and additional requested clearance.
"""
from __future__ import annotations
from pathlib import Path
from ..kernel import require,digest
from .evidence import fingerprint,decode
from .route import shifted,gap,point
from .rules import Overlay


def preflight(board,groups,ranks,snapshot):
    require(len(ranks)==len(groups)==2 and all(c['exhaustive']for c in groups)
            and all(type(r)is int and 0<=r<(c['feasible']or 1)for c,r in zip(groups,ranks)),
            'eda.no_candidate','ranks or incomplete search')
    extra=groups[0]['extraMm']
    require(all(c['extraMm']==extra for c in groups),'eda.margin','inconsistent targets')
    frozen=dict(source=snapshot,board=board.checksum,search=fingerprint(groups),selection=list(ranks))
    model=Overlay('RoutingIntent',frozen)
    model.value('requestedExtra',extra,'mm')
    model.value('maximumSlide',0.250,'mm')
    for label,prefix,c,rank in zip(('接口供电','通道配置'),('power','channel'),groups,ranks):
        count=c['feasible']
        model.value(prefix+'Available',count)
        model.check(prefix+'HasChoice','sample.'+prefix+'Available >= 1',label+'至少有一个候选',
            '试改前约束',count,1,count>=1,'个',relation='>=')
        if not count:
            continue
        item=c['options'][rank]
        change=shifted(board.lines,item['keys'],item['offsetMm'])
        require(change and len(change)==3,'eda.plan','degenerate line chain')
        projected=dict(board.lines,**change)
        lowest=round(min(gap(v,board.slots[c['slot']])for v in projected.values()if v.get('netName')==c['net']),9)
        model.value(prefix+'Predicted',lowest,'mm')
        model.value(prefix+'Minimum',c['requiredMm'],'mm')
        limit=round(c['requiredMm']+extra,9)
        model.check(prefix+'KeepClear','sample.'+prefix+'Predicted >= sample.'+prefix+
            'Minimum + sample.requestedExtra',label+'全网预计净距', '试改前约束',lowest,
            limit,lowest>=limit,'毫米',relation='>=',note='在原生下限上叠加指定试验留量，检查整条网络的最近线段。')
        move=abs(item['offsetMm'])
        model.value(prefix+'Slide',move,'mm')
        model.check(prefix+'Bounded','sample.'+prefix+'Slide <= sample.maximumSlide',
                    label+'法向位移上限','试改前约束',move,.25,move<=.25,'毫米',relation='<=')
    return model


def run_screen(rt,basis,board,groups,ranks,snapshot):
    model=preflight(board,groups,ranks,snapshot)
    text=model.emit()
    result=rt.evaluate(model.name,text,model.rules,basis.model)
    result.update(binding=model.binding,eligible=bool(result['passed']==result['agreed']==result['verified']))
    return text,result


def verify_screen(root,d,rt=None,basis=None):
    from .route import Board
    tag=d['study'].get('intent')
    if tag is None:
        require(not (root/'intent').exists(),'eda.intent','unbound intent')
        return None
    b=Board.open(root/'boards/Repour.epcb2')
    model=preflight(b,d['cases'],d['study']['ranks'],d['study']['source'])
    text=model.emit()
    file=root/'intent/RoutingIntent.sysml'
    proof=decode((root/'intent/RoutingIntent.json').read_bytes())
    require(tag==fingerprint(proof)and proof['hash']==digest(file.read_bytes())and text.encode()==file.read_bytes()
        and proof['binding']==model.binding and proof['eligible']is True and
        proof['engines']==d['study']['identity']and
        len(model.rules)==proof['verified']==proof['passed']==proof['agreed']==len(proof['rules'])==6
        and {r['id']for r in proof['rules']}==set(model.rules),'eda.intent','stale model preflight')
    for row in proof['rules']:
        check=model.rules[row['id']]
        require(all(row[k]==v for k,v in check.items())and row['ok']and row['agreed'] and
            row['toolkit']=='satisfied' and row['receiver']=='holds','eda.intent','preflight verdict')
    if rt is not None:
        actual=rt.evaluate(model.name,text,model.rules,basis.model)
        require(actual['rules']==proof['rules']and actual['inputs']==proof['inputs']
                and actual['modelHash']==proof['modelHash'],'eda.intent','preflight rerun changed')
    return proof
