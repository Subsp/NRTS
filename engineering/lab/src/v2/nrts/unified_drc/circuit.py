"""Simulation, canonical assertions and reference classification for three circuit paths."""
from __future__ import annotations
import argparse,math,sys
from pathlib import Path
from collections import Counter
from ..kernel import require,digest,packed
from ..electronics.evidence import fingerprint,Basis
from ..electronics.runtime import Runtime
from .model import limits,Model,read,write
from .batch import check_all,init
from .sources import source
from .spice import measure,RESISTORS
from .logic import simulate

def assertion(m,k,metric,law,args,ok,case):
    m.check(k+metric,law,args,bool(ok),domain='circuit',metric=metric,case=case)

def sec(ns):
    return (ns/1000000000,'s')

def term(k):
    return 'envelope.'+k

def timed(m,p,case,record,mapping):
    L=limits()
    for key,measure,bound,at_least in mapping:
        left=record[measure]/1e9;right=L[bound]['value']
        assertion(m,p,key,'MinimumTime'if at_least else 'MaximumTime',
          {'observed':p+'.'+measure,('minimum'if at_least else'maximum'):term(bound)},
          left>=right if at_least else left<=right,case)

def results(m,case):
    tests=[dict(k=k,metric=t['metric'],ok=t['ok'])for k,t in m.expected.items()if t['case']==case]
    return dict(name=case,ok=all(t['ok']for t in tests),failed=[t['metric']for t in tests if not t['ok']],assertions=tests)

def design(m,origin):
    m.part('experiment',dict(sourceDigest=origin['origin'],archiveDigest=origin['archive'],
       designModelDigest=origin['model']['hash'],simulationDigest=m.source))

def digital(base,wave,out):
    m=Model('StepInterface',fingerprint(wave),'digital')
    design(m,base)
    rows=[]
    time=[('High','high','stepHighMin',True),('Low','low','stepLowMin',True),('Period','period','stepPeriodMin',True),
       ('Setup','setup','commandSetupMin',True),('Hold','hold','commandHoldMin',True),
       ('Enable','enable','enableSetupMin',True),('Wake','wake','wakeGuard',True)]
    for ix,t in enumerate(wave['digital']):
        key='vector%02d'%ix;case=t['name']
        m.part(key,dict(stimulus=case,**{k:sec(v)for k,v in t['observed'].items()}))
        timed(m,key,case,t['observed'],time)
        rows.append({**t,**results(m,case)})
    return rows,[m.freeze(out,sub='circuit')]

def soil(base,spice,out):
    vals=limits()
    bound=vals['rcLimit']['value'];loss_limit=vals['lossLimit']['value']
    m=Model('ProbeInput',fingerprint(spice),'analog')
    design(m,base)
    rows=[]
    for r in RESISTORS:
        p='resistor'+str(r);case=str(r)
        choices=[q for q in spice['soil']if q['nominal']==r]
        nominal,=[q for q in choices if q['corner']==0]
        require(len(choices)==9,'bench.corners',case)
        Rs=max(q['series'] for q in choices);Rp=min(q['shunt']for q in choices);C=max(q['cap']for q in choices)
        worstloss=max(q['loss']for q in choices);worsttau=max(q['tau']for q in choices);upper=max(q['bound']for q in choices)
        require(abs(worstloss-Rs/(Rs+Rp))<1e-9 and abs(upper-Rs*C)<1e-14,'bench.extreme',case)
        m.part(p,dict(nominalSeries=(r,'ohm'),seriesHigh=(Rs,'ohm'),shuntLow=(Rp,'ohm'),capacitorHigh=(C,'F'),
                 measuredMax=(worsttau,'s'),sampleCount=len(choices)))
        assertion(m,p,'Loss','MaximumLoss',dict(seriesHigh=p+'.seriesHigh',shuntLow=p+'.shuntLow',
                      allowed=term('lossLimit')),worstloss<=loss_limit,case)
        assertion(m,p,'Upper','TimeConstantBound',dict(seriesHigh=p+'.seriesHigh',capacitorHigh=p+'.capacitorHigh',
                      maximum=term('rcLimit')),upper<=bound,case)
        assertion(m,p,'Simulated','MaximumTime',dict(observed=p+'.measuredMax',maximum=term('rcLimit')),worsttau<=bound,case)
        for j,q in enumerate(choices):
            key=p+'s'+str(j)
            m.part(key,dict(seriesR=(q['series'],'ohm'),shuntR=(q['shunt'],'ohm'),shuntC=(q['cap'],'F'),
                measuredTime=(q['tau'],'s'),settled=(q['voltage'],'V')))
            assertion(m,key,'PointLoss','MaximumLoss',dict(seriesHigh=key+'.seriesR',shuntLow=key+'.shuntR',
                allowed=term('lossLimit')),q['loss']<=loss_limit,case)
            assertion(m,key,'PointTime','MaximumTime',dict(observed=key+'.measuredTime',maximum=term('rcLimit')),
                q['tau']<=bound,case)
        rows.append(dict(**results(m,case),nominal=r,actual=r==base['values']['R10'],typical=nominal,
                        loss=worstloss,tau=worsttau,upper=upper))
    return rows,[m.freeze(out,sub='circuit')]

def mixed(base,wave,out):
    vals=limits()
    def val(k):return vals[k]['value']
    clocks=[('HighMin','highMin','clockHighMin',True),('HighMax','highMax','clockHighMax',False),
      ('Low','low','clockLowMin',True),('Ready','ready','dataReadySetup',True),('Sample','sample','dataSampleGuard',True)]
    refs=[];rows=[]
    for i,t in enumerate(wave['mixed']):
        if i%10==0:
            m=Model('BridgeReadout%02d'%(1+i//10),fingerprint(wave),'mixed')
            design(m,base)
        k='frame%02d'%i;case=t['name'];o=t['observed']
        m.part(k,dict(stimulus=case,gainSetting=t['gain'],supplyVoltage=(t['supply'],'V'),
                      inputAbs=(abs(t['input']),'V'),inputCommon=(t['common'],'V'),expectedCode=t['signed'],
                      **{name:value if name in ('clocks','readback')else sec(value)for name,value in o.items()}))
        timed(m,k,case,o,clocks)
        n=o['clocks']
        assertion(m,k,'ClockMin','MinimumCount',dict(observed=k+'.clocks',minimum=term('minimumClocks')),n>=val('minimumClocks'),case)
        assertion(m,k,'ClockMax','MaximumCount',dict(observed=k+'.clocks',maximum=term('maximumClocks')),n<=val('maximumClocks'),case)
        assertion(m,k,'NextGain','ExactCount',dict(observed=k+'.clocks',expected=term('selectA128')),n==val('selectA128'),case)
        assertion(m,k,'Code','ExactCount',dict(observed=k+'.readback',expected=k+'.expectedCode'),o['readback']==t['signed'],case)
        assertion(m,k,'Range','DifferentialRange',dict(magnitude=k+'.inputAbs',gain=k+'.gainSetting',supply=k+'.supplyVoltage'),
                      abs(t['input'])<=t['fullScale'],case)
        assertion(m,k,'CommonLow','CommonModeLow',dict(commonMode=k+'.inputCommon',minimum=term('commonLow')),
             t['common']>=val('commonLow'),case)
        assertion(m,k,'CommonHigh','CommonModeHigh',dict(commonMode=k+'.inputCommon',supply=k+'.supplyVoltage',reserve=term('commonHeadroom')),
             t['common']<=t['supply']-val('commonHeadroom'),case)
        rows.append(dict(**t,**{q:v for q,v in results(m,case).items()if q!='name'}))
        if (i+1)%10==0 or i+1==len(wave['mixed']):refs.append(m.freeze(out,sub='circuit'))
    return rows,refs

def expected_cases(records):
    expected={'digital':{'intent','boundary','lowBoundary','relaxed'},'analog':{'470','820','1000','1200'},
       'mixed':{'load','reverse','zero','lowerSensitivity','upperSensitivity','nearLimit','negativeLimit'}}
    for name,accepted in expected.items():
        require({v['name']for v in records[name]if v['ok']}==accepted,'bench.reference',name)
    for name,failed in [('nextB32',['NextGain']),('nextA64',['NextGain']),('overload',['Range']),('earlySample',['Sample','Code'])]:
        r,=[q for q in records['mixed'] if q['name']==name]
        require(set(r['failed'])==set(failed),'bench.protocol',r['failed'])

def compile_models(out,base,spice,wave,refs,rt):
    require(base['origin']==spice['origin']==wave['origin']and fingerprint(spice)==wave['spice'],
            'bench.provenance','waveform binding')
    rows={}
    for f,data,group in [(digital,wave,'digital'),(soil,spice,'analog'),(mixed,wave,'mixed')]:
        result,items=f(base,data,out)
        rows[group]=result;refs+=items
    expected_cases(rows)
    score=check_all(out,refs,rt,resume=True)
    result=dict(origin=base['origin'],models=refs,verification=score,records=rows,
      groups={k:dict(total=len(v),passing=sum(q['ok']for q in v),failing=sum(not q['ok']for q in v))for k,v in rows.items()},
      primary=dict(digital='intent',analog='1000',mixed='load'),limits=limits())
    write(out/'indices/circuits.json',result)
    print('circuits',result['groups'],score,flush=True)
    return result

def run(folder,scratch,spice_exe,vivado):
    rt=Runtime();init(folder,rt)
    basis=Basis.read()
    base,refs=source(basis,folder)
    spice=measure(spice_exe,scratch/'spice',folder,base)
    print('ngspice',spice['timePoints'],spice['frequencyPoints'],flush=True)
    wave=simulate(vivado,scratch/'digital',folder,spice)
    print('Vivado',wave['version'],flush=True)
    basis.recheck()
    return compile_models(folder,base,spice,wave,refs,rt)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('folder','scratch','spice','vivado'):p.add_argument(key,type=Path)
    a=p.parse_args()
    run(a.folder,a.scratch,a.spice,a.vivado)
