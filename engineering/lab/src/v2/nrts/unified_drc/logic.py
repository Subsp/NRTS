"""Use edge events from AMD Vivado Simulator. Vector values are stimulus, never substituted for observations."""
from __future__ import annotations
import math,re,shutil,subprocess as sp
from pathlib import Path
from collections import defaultdict
from ..kernel import require,digest
from ..electronics.evidence import fingerprint
from .model import limits,write
from .spice import FRAMES,invoke
HDL=Path(__file__).with_name('workbench.sv')
# Times in ns: high, low, command setup, hold, enable setup, wake guard.
BASE=[3000,3000,2000,2000,2000,2500000]
DIGITAL=[
    ('intent',*BASE),('boundary',1900,2100,650,650,650,1700000),
    ('frequency',1900,1900,650,650,650,1700000),
    ('high',1899,3000,*BASE[2:]),('low',3000,1899,*BASE[2:]),
    ('setup',3000,3000,649,2000,2000,2500000),('hold',3000,3000,2000,649,2000,2500000),
    ('enable',3000,3000,2000,2000,649,2500000),('wake',3000,3000,2000,2000,2000,1699999),
    ('lowBoundary',2100,1900,650,650,650,1700000),('relaxed',10000,30000,5000,10000,10000,2600000)]
def vectors(sim):
    tests=[];directives=[]
    for i,row in enumerate(DIGITAL):
        directives.append(f'    digital({i},'+','.join(map(str,row[1:]))+');')
    bits=limits()['conversionBits']['value']
    require(bits==24,'logic.format','HX711 frame requires 24 bits')
    scale=2**(bits-1);full=.5*3.3/128
    for i,(name,dv,cm,n,h,l,w,d)in enumerate(FRAMES):
        bridge,=[q for q in sim['bridge']if q['common']==cm and q['drive']==dv]
        code=round(bridge['simulated']/full*scale)
        expected=max(-scale,min(scale-1,code))
        word=expected%(2*scale)
        tests.append(dict(name=name,channel=bridge['id'],requested=n,word=word,signed=expected,clamped=code!=expected,
                 input=bridge['simulated'],common=(bridge['positive']+bridge['negative'])/2,fullScale=full,
                 gain=128,supply=3.3))
        directives.append(f"    conversion({i},24'h{word:06x},{n},{h},{l},{w},{d});")
    return '\n'.join(directives)+'\n',tests

def decode_events(events,tests):
    groups=defaultdict(list)
    for line in events.splitlines():
        kind,i,t,signal,value=line.split();t=int(t)
        sub=groups[int(kind),int(i)]
        if not sub:require(signal=='BEGIN','logic.start',line)
        sub.append((t,signal,int(value)))
    require(len(groups)==len(tests)+len(DIGITAL),'logic.count','frames')
    def own(kind,i):
        raw=groups[kind,i]
        require(raw and all(a[0]<=b[0]for a,b in zip(raw,raw[1:])),'logic.wave',i)
        t0=raw[0][0]
        return [(t-t0,k,v)for t,k,v in raw]
    def times(k,v=None):
        return [t for t,a,b in rows if a==k and (v is None or v==b)]
    digital=[];mixed=[]
    for i,(name,h,l,setup,hold,en,wake) in enumerate(DIGITAL):
        rows=own(1,i)
        ups=times('STEP',1);downs=times('STEP',0);direction=times('DIR');first=ups[0]
        require(len(ups)==len(downs)==len(direction)==2 and first==3000000 and
             first<downs[0]<ups[1]<downs[1] and direction[0]<first<direction[1]<ups[1],
             'logic.edges',name)
        obs=dict(high=min(d-u for u,d in zip(ups,downs)),low=ups[1]-downs[0],period=ups[1]-first,
            setup=min(r-c for r in ups for c in direction if c<r),hold=min(c-r for r in ups for c in direction if c>r),
            enable=first-times('nEN',0)[0],wake=first-times('WAKE',1)[0])
        require(list(obs.values())==[h,l,h+l,setup,hold,en,wake],'logic.stimulus',name)
        digital.append(dict(name=name,events=rows,observed=obs))
    for i,v in enumerate(tests):
        name,dv,cm,n,h,l,w,d=FRAMES[i];rows=own(2,i)
        ups=times('SCK',1);downs=times('SCK',0);samples=times('SAMPLE')
        readback,=[q[-1]for q in rows if q[1]=='WORD']
        count,=[q[-1]for q in rows if q[1]=='COUNT']
        bits=''.join(str(q[-1])for q in rows if q[1]=='SAMPLE')
        require(len(ups)==len(downs)==count==n and len(samples)==len(bits)==24,'logic.frame',name)
        obs=dict(clocks=count,highMin=min(y-x for x,y in zip(ups,downs)),highMax=max(y-x for x,y in zip(ups,downs)),
            low=min(x-y for x,y in zip(ups[1:],downs)),ready=ups[0]-times('DOUT',0)[0],
            sample=min(x-y for x,y in zip(samples,ups)),readback=readback)
        require(list(obs.values())[:-1]==[n,h,h,l,w,d] and readback==int(bits,2)-int(bits[0])*2**24,
              'logic.reader',name)
        mixed.append(dict(**v,observed=obs,bits=bits,events=rows))
    return digital,mixed

def simulate(bin_folder,root,out,sim):
    root=root.resolve()
    root.mkdir(parents=True,exist_ok=False)
    dest=out/'raw/logic'
    vector_text,tests=vectors(sim)
    for d in (root,dest):
        write(d/'vectors.svh',vector_text);write(d/HDL.name,HDL.read_bytes())
    programs=[('xvlog',['-sv',HDL.name]),('xelab',['workbench','-s','nrts_fixture','-mt','off']),
              ('xsim',['nrts_fixture','-runall'])]
    report=[]
    for name,args in programs:
        exe=(bin_folder/(name+'.bat')).resolve(strict=True)
        log=invoke([exe,*args],root,timeout=200)
        write(dest/(name+'.log'),log)
        require(not re.search(r'(?mi)^\s*(?:fatal|error)\b',log) and (name!='xsim'or 'NRTS_FINISHED'in log),
              'logic.run',[name,log[-300:]])
        report.append(dict(tool=name,args=args,digest=digest(exe.read_bytes()),log=digest(log.encode())))
    text=(root/'edges.txt').read_text('ascii')
    write(dest/'edges.txt',text)
    digital,mixed=decode_events(text,tests)
    log=(dest/'xsim.log').read_text('utf8')
    version=re.search(r'(?i)(?:Vivado(?: Simulator)?|xsim)\s+v?(\d{4}\.\d+)',log)
    require(version,'logic.version',log[:210])
    record=dict(tool='AMD Vivado Simulator',version=version.group(1),commands=report,origin=sim['origin'],
         spice=fingerprint(sim),edges=digest(text.encode()),vectors=digest(vector_text.encode()),
         source=digest(HDL.read_bytes()),digital=digital,mixed=mixed)
    write(out/'data/circuit/logic.json',record)
    return record
