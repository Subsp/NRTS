"""Generate and execute deterministic ngspice circuits. Every trace is taken from simulator output."""
from __future__ import annotations
from pathlib import Path
import itertools,math,re,subprocess as sp,os,gzip,bisect
from ..kernel import require,digest,packed
from ..electronics.evidence import fingerprint
from .model import write,read
RESISTORS=(470,820,1000,1200,1500,2200,3300)
# signed sensor voltage, common mode, data clocks, high, low, ready to clock, sample delay (ns)
FRAMES=[
    ('load',.0033,1.65,25,1000,1000,500,500),
    ('reverse',-.0033,1.65,25,1000,1000,500,500),
    ('zero',0,1.65,25,1000,1000,500,500),
    ('lowerSensitivity',.00297,1.65,25,1000,1000,500,500),
    ('upperSensitivity',.00363,1.65,25,1000,1000,500,500),
    ('nearLimit',.0128,1.65,25,200,200,100,100),
    ('negativeLimit',-.0128,1.65,25,50000,200,100,100),
    ('overload',.014,1.65,25,1000,1000,500,500),
    ('negativeOverload',-.014,1.65,25,1000,1000,500,500),
    ('commonLow',.0033,1.10,25,1000,1000,500,500),
    ('commonHigh',.0033,2.10,25,1000,1000,500,500),
    ('shortFrame',.0033,1.65,24,1000,1000,500,500),
    ('nextB32',.0033,1.65,26,1000,1000,500,500),
    ('nextA64',.0033,1.65,27,1000,1000,500,500),
    ('longFrame',.0033,1.65,28,1000,1000,500,500),
    ('clockTooLong',.0033,1.65,25,55000,1000,500,500),
    ('clockTooShort',.0033,1.65,25,199,1000,500,120),
    ('lowTooShort',.0033,1.65,25,1000,199,500,500),
    ('earlyClock',.0033,1.65,25,1000,1000,99,500),
    ('earlySample',.0033,1.65,25,1000,1000,500,50),
]
def make_deck(base):
    parts=base['values'];supply=3.3
    require(parts['R10']in RESISTORS,'spice.design','series')
    scenarios=[];bridges=[]
    net=['Rainlily soil inputs and HX711 bridge input, independent parallel test fixtures',
       '* Volts, ohms, farads. Ideal drive and unloaded inputs. Power-up IC=0 across each capacitor.',
       '.options reltol=1e-8 abstol=1e-14 vntol=1e-11 method=trap',
       'Vsoil soil 0 DC 3.3 AC 1']
    for val in RESISTORS:
        for j,(s,h,c)in enumerate([(1,1,1),*itertools.product((.99,1.01),(.99,1.01),(.8,1.2))]):
            k=f'a{len(scenarios):02}';rs=round(val*s,6);rp=round(parts['R11']*h,6);cap=round(parts['C13']*c,14)
            net.extend([f'* {k} R10={val} dividers {s:g}, {h:g}, {c:g}',
                 f'R10{k} soil {k} {rs:g}',f'R11{k} {k} 0 {rp:.10g}',f'C13{k} {k} 0 {cap:.12g} IC=0'])
            scenarios.append(dict(id=k,nominal=val,corner=j,series=rs,shunt=rp,cap=cap))
    for dv,cm in dict.fromkeys((f[1],f[2])for f in FRAMES):
        k='b%02d'%len(bridges)
        # 1090 ohm differential sensor resistance split symmetrically.
        net.extend([f'* {k} balanced bridge. Differential AC drive 1 V.',
           f'V{k}p {k}p0 0 DC {cm+dv/2:.12g} AC 0.5 0',f'V{k}n {k}n0 0 DC {cm-dv/2:.12g} AC 0.5 180',
           f'R{k}sp {k}p0 {k}p1 545',f'R{k}sn {k}n0 {k}n1 545',
           f"R9{k} {k}p1 {k}p {parts['R9']}",f"R8{k} {k}n1 {k}n {parts['R8']}",
           f"C12{k} {k}p {k}n {parts['C12']:.12g} IC=0"])
        bridges.append(dict(id=k,drive=dv,common=cm))
    terms=[r['id']for r in scenarios]+[b['id']+suffix for b in bridges for suffix in ('p','n')]
    selected=[r['id']for r in scenarios if not r['corner']]
    args=' '.join('v('+t+')'for t in terms)
    # Multiple wrdata vectors share one scale. Use OP for DC and TRAN for settling.
    net.extend(['.control','set noaskquit','set wr_singlescale','set wr_vecnames','set numdgt=14','op',
       'wrdata operating.dat '+args,
       'tran 100n 1200u 0 100n uic','wrdata step.dat '+args,
       'ac dec 50 100 2meg','wrdata ac.dat '+' '.join('vdb('+t+')'for t in selected)+' db(v(b00p)-v(b00n))',
       'quit','.endc','.end'])
    return '\n'.join(net)+'\n',scenarios,bridges,terms,selected

def invoke(args,root,timeout=120):
    p=sp.run([str(v)for v in args],cwd=root,stdin=sp.DEVNULL,capture_output=True,
       timeout=timeout,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
    log=(p.stdout+b'\n'+p.stderr).decode('utf8','replace')
    require(p.returncode==0,'simulator.exit',[p.returncode,log[-750:]])
    return log

def table(p,n):
    with p.open('r',encoding='ascii')as f:
        header=next(f).split()
        cols=[[]for i in range(n+1)]
        for row in f:
            if not row.strip():continue
            values=list(map(float,row.strip().split()))
            require(len(values)==n+1 and all(math.isfinite(x)for x in values),'spice.row',p.name)
            for col,v in zip(cols,values):col.append(v)
    require(cols[0] and all(a<b for a,b in zip(cols[0],cols[0][1:])),'spice.samples',p.name)
    return header,cols

def crossing(t,vs,threshold):
    idx=next((i for i,x in enumerate(vs)if x>=threshold),None)
    require(idx is not None and idx>0,'spice.crossing',threshold)
    lo,hi=vs[idx-1:idx+1]
    return t[idx-1]+(threshold-lo)*(t[idx]-t[idx-1])/(hi-lo)

def sample(t,v):
    # Preserve actual sample points, including dense early-time measurements.
    targets=[i*4e-7 for i in range(0,301)]+[i*4e-6 for i in range(31,151)]+[t[-1]]
    ids=sorted({min(len(t)-1,bisect.bisect_left(t,x))for x in targets})
    return [[round(t[i]*1e6,8),round(v[i],12)]for i in ids]

def measure(exe,scratch,out,base):
    exe=exe.resolve(strict=True)
    scratch.mkdir(parents=True,exist_ok=False)
    raw=out/'raw/spice'
    deck,scenarios,bridges,terms,selected=make_deck(base)
    write(scratch/'rain.cir',deck);write(raw/'rain.cir',deck)
    version=invoke([exe,'-v'],scratch)
    require('ngspice-47' in version,'spice.version',version[:180])
    console=invoke([exe,'-n','-b','-o','sim.log','rain.cir'],scratch)
    log=(scratch/'sim.log').read_text('utf8',errors='replace')
    require(not re.search(r'(?mi)^\s*(fatal|error|warning)\b',log) and 'ngspice-47' in log,'spice.log',log[-650:])
    files={}
    for name in ('operating.dat','step.dat','ac.dat','sim.log'):
        data=(scratch/name).read_bytes()
        files[name]=dict(bytes=len(data),sha256=digest(data))
        write(raw/(name+'.gz'),gzip.compress(data,compresslevel=6,mtime=0))
    h1,op=table(scratch/'operating.dat',len(terms));h2,tran=table(scratch/'step.dat',len(terms))
    h3,ac=table(scratch/'ac.dat',len(selected)+1)
    require(h1[1:]==h2[1:]==['v('+k+')'for k in terms] and len(op[0])==1 and
       len(tran[0])>10000 and len(ac[0])>200 and h3[0]=='frequency','spice.columns',[h2[:2],h3[:2]])
    dc=dict(zip(terms,[x[0]for x in op[1:]]));series=dict(zip(terms,tran[1:]));t=tran[0]
    for s in scenarios:
        k=s['id'];p=dc[k]
        rs,rp,c=s['series'],s['shunt'],s['cap'];gain=rp/(rs+rp);tau=rs*gain*c
        measured=crossing(t,series[k],p*(1-math.exp(-1)))
        bound=rs*c
        require(abs(p/3.3-gain)<1e-9 and abs(measured/tau-1)<.0003 and
             abs(series[k][-1]-p)<1e-8,'spice.analytic',k)
        s.update(voltage=p,loss=1-p/3.3,tau=measured,analytic=tau,bound=bound)
        if k in selected:
            vec=ac[selected.index(k)+1]
            expected=[20*math.log10(gain/math.hypot(1,2*math.pi*f*tau))for f in ac[0]]
            require(max(abs(x-y)for x,y in zip(expected,vec))<1e-6,'spice.ac',k)
            s.update(trace=sample(t,series[k]),ac=list(zip(ac[0],vec)),pole=1/(2*math.pi*tau))
    tau=(1090+base['values']['R9']+base['values']['R8'])*base['values']['C12']
    for b in bridges:
        k=b['id'];p=dc[k+'p'];n=dc[k+'n']
        diff=[x-y for x,y in zip(series[k+'p'],series[k+'n'])]
        tau_observed=crossing(t,[abs(x)for x in diff],abs(p-n)*(1-math.exp(-1))) if b['drive'] else None
        require(abs((p+n)/2-b['common'])<1e-8 and abs(p-n-b['drive'])<1e-8 and
            abs(diff[-1]-b['drive'])<1e-8 and (tau_observed is None or abs(tau_observed/tau-1)<.0003),'spice.bridge',k)
        b.update(positive=p,negative=n,dc=p-n,simulated=diff[-1],tau=tau_observed,trace=sample(t,diff))
    bridge_db=ac[-1]
    require(max(abs(y+20*math.log10(math.hypot(1,2*math.pi*f*tau)))for f,y in zip(ac[0],bridge_db))<1e-6,
            'spice.bridge','frequency')
    rec=dict(engine='ngspice-47',executable=digest(exe.read_bytes()),deck=digest(deck.encode()),origin=base['origin'],
        raw=files,timePoints=len(t),frequencyPoints=len(ac[0]),soil=scenarios,bridge=bridges,bridgeAC=list(zip(ac[0],bridge_db)),
        bridgeTau=tau,run=['-n','-b','-o','sim.log','rain.cir'])
    write(out/'data/circuit/spice.json',rec)
    return rec
