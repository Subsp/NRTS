"""Local, opt-in repair of a directly pulled-up serial bus. No circuit template is selected.
Never weaken an existing electrical target, reroute an original archive or change other parts.
"""
from __future__ import annotations
import math,copy,hashlib
from .parts import spec
from .input import validate,check,amount,Halt
from .system import parse,emit

SERIES=(10,11,12,13,15,16,18,20,22,24,27,30,33,36,39,43,47,51,56,62,68,75,82,91)
VALUES=tuple(v*10**exp for exp in range(1,5) for v in SERIES)
TOL=.05
def mark(resistance):
    if resistance<1000:return str(resistance)
    whole,rest=divmod(resistance,1000)
    return str(whole)+'k'+(str(rest).zfill(3).rstrip('0')if rest else '')
def hashtext(s):return hashlib.sha256(s.encode()).hexdigest()
def plan_repair(view):
    if view.get('host',{}).get('eligible') or view.get('design',{}).get('origin'):return None
    old=view['design'];fixtures={b['ref']:b for b in old.get('buses',[])}
    if not fixtures:return None
    if not any(not c['ok']for c in view['simulate']['checks']):return None
    check(hashtext(view['source'])==view['revision'] and parse(view['source'])==old,
            'revision','用于调阻的模型版本已经变化。')
    d=copy.deepcopy(old);rails={r['net']:r['volts']for r in d['rails']}
    changes=[];seen=set()
    for chip in d['parts']:
        if chip['ref']not in fixtures:continue
        roles=spec(chip)['roles'];supply=chip['pins'][roles.index('v')]
        v=rails[supply];fixture=fixtures[chip['ref']]
        hz=fixture['hertz'];pf=fixture['loadPf'];limit={100000:1000,400000:300}[hz]
        factor=math.log(7/3)*pf*.001
        for n,role in zip(chip['pins'],roles):
            if role!='b'or n in seen:continue
            seen.add(n)
            candidates=[p for p in d['parts'] if spec(p)['symbol']=='resistor' and set(p['pins'])=={n,supply}]
            # Parallel banks or a multi-domain line need an explicit design decision.
            if len(candidates)!=1:continue
            r=candidates[0];before=amount(r['value'],'resistor')
            rise=before*factor;current=1000*(v-.4)/before
            if rise<=limit and current<=3:continue
            low=1000*(v-.4)/(3*(1-TOL));high=limit/((1+TOL)*factor)
            ok=[x for x in VALUES if low<=x<=high]
            if not ok:return None
            best=min(ok,key=lambda x:(abs(math.log(x/before)),-x))
            change=dict(ref=r['ref'],signal=n,old=r['value'],new=mark(best),oldOhms=before,ohms=best,
                loadPf=pf,hertz=hz,limitNs=limit,limitMa=3.0,lowVolts=.4,supplyVolts=v,eligibleValues=len(ok),
                minOhms=round(low,6),maxOhms=round(high,6),tolerancePct=100*TOL,nominalNs=round(best*factor,6),
                worstNs=round((1+TOL)*best*factor,6),worstMa=round(1000*(v-.4)/((1-TOL)*best),6))
            check(amount(change['new'],'resistor')==best,'value','阻值换算不一致。')
            r['value']=change['new'];changes.append(change)
    if not changes:return None
    proposal=emit(validate(d))
    check(parse(proposal)==d,'revision','调阻提案回读不一致。')
    return dict(kind='bus-pullup',predecessor=view['revision'],changes=changes,modelHash=hashtext(proposal),
                series='E24',method='closest-feasible-log-distance',source=proposal)

def recheck(parent):
    """Recreate from the parent, then execute independent checks at nominal and corner values."""
    from .bench import simulation
    plan=plan_repair(parent)
    check(plan,'unsupported','当前版本没有可自动复核的独立上拉调阻方案。')
    d=parse(plan['source']);edited={q['ref']:q for q in plan['changes']}
    points=[]
    for corner in (0.,-TOL,TOL):
        trial=copy.deepcopy(d)
        for p in trial['parts']:
            if p['ref']in edited:p['value']=format(edited[p['ref']]['ohms']*(1+corner),'.10g')
        z,_=simulation(validate(trial))
        check(z['status']=='passed'and z['goals']==z['evaluatedGoals'],'failedTest','调阻后仍有电气目标不满足，未生成修改工程。')
        points.append(dict(resistanceDeltaPct=corner*100,measurements=len(z['checks']),runs=z['runs'],
                           statuses=[q for q in z['checks']if any(q['label'].startswith(e['signal']+' ')for e in edited.values())]))
    return plan,points
