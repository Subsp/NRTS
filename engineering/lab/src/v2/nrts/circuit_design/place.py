"""Deterministic multi-start placement. Rectangular courtyards, locked poses, edge bias,
pad-to-pad weighted wire length, short decoupling loops and legal annealing moves."""
from __future__ import annotations
import random,math,time
from collections import defaultdict,Counter
from .parts import spec,geometry,bounds,networks,actual_pads
from .input import Halt,check
from itertools import combinations

def overlap(a,b,pad=0):
    return not (a[0]>=b[2]+pad or a[2]+pad<=b[0] or a[1]>=b[3]+pad or a[3]+pad<=b[1])
def obstacles(d):
    return [(q['x'],q['y'],q['x']+q['width'],q['y']+q['height'])for q in d['keepouts']]
def boxat(c,x,y):
    return (c[0]+x,c[1]+y,c[2]+x,c[3]+y)
def legend(d,placed):
    """Find a clear, in-board silkscreen position for each designator."""
    boxes={p['ref']:bounds(p,placed[p['ref']])for p in d['parts']}
    occ=list(boxes.values())+obstacles(d)
    out={};w=d['width'];h=d['height']
    for ref in sorted(boxes,key=lambda k:(not k.startswith(('J','U','Q')),-len(k),k)):
        a,b,c,e=boxes[ref];sw=.85*len(ref)+.32
        for step in [.46,.85,1.3,1.9,2.55,3.25,4,5.2]:
            choices=[((a+c-sw)/2,e+step),((a+c-sw)/2,b-1.02-step),
                     (c+step,(b+e)/2-.51),(a-sw-step,(b+e)/2-.51)]
            for drift in (.8,-.8,1.6,-1.6,2.4,-2.4,3.2,-3.2):
                if abs(drift)<(c-a+sw)*.5:
                    choices.extend([((a+c-sw)/2+drift,e+step),((a+c-sw)/2+drift,b-1.02-step)])
                if abs(drift)<(e-b+1.02)*.5:
                    choices.extend([(c+step,(b+e)/2-.51+drift),(a-sw-step,(b+e)/2-.51+drift)])
            for x,y in choices:
                rect=(x,y,x+sw,y+1.02)
                if min(x,y,w-rect[2],h-rect[3])<.32 or any(overlap(rect,q,.22)for q in occ):continue
                occ.append(rect);out[ref]=[round(x+.12,4),round(y+.1,4)];break
            if ref in out:break
    return out

def place(d,seed=0,*,trials=None):
    start=time.perf_counter();W,H=d['width'],d['height'];parts=d['parts'];n=len(parts)
    refs=[p['ref']for p in parts];idx={r:i for i,r in enumerate(refs)}
    fixed={idx[q['ref']]:(q['x'],q['y'],q['angle'])for q in d['locks']}
    encoders=[i for i,p in enumerate(parts)if p['kind']=='AS5600']
    if len(encoders)==1 and encoders[0] not in fixed:fixed[encoders[0]]=(W/2,H/2,0)
    sides=[p['edge']for p in parts];features=[spec(p)for p in parts]
    geometries=[{r:geometry(s['footprint'],r)for r in (0,90,180,270)}for s in features]
    base=[g[0][0] for g in geometries]
    areas=[(c-a)*(e-b) for a,b,c,e in base]
    block=obstacles(d)
    check(sum(areas)<W*H,'capacity','封装的占用面积已经超过板面。')
    adjacency=[[]for _ in parts]
    groups=defaultdict(list)
    for i,p in enumerate(parts):
        for k,net in enumerate(p['pins']):
            if net:groups[net].append((i,k))
    power={'GND','VDD','VCC','3V3','5V',*[q['net']for q in d['rails']]}
    for net,ends in groups.items():
        # Avoid a large common net overwhelming signal adjacency.
        if len(ends)>16:continue
        weight=(.22 if net in power else 1.)/(len(ends)-1)**1.35
        for (i,k),(j,t) in combinations(ends,2):
            if i==j:continue
            adjacency[i].append((j,k,t,weight));adjacency[j].append((i,t,k,weight))
    for i,f in enumerate(features):
        if 'v' not in f['roles']:continue
        a=f['roles'].index('v');b=f['roles'].index('g')
        pv=parts[i]['pins'][a];pg=parts[i]['pins'][b]
        candidates=[j for j,s in enumerate(features)if s['symbol']=='capacitor'and set(parts[j]['pins'])=={pv,pg}]
        if candidates:
            j=candidates[i%len(candidates)];k=parts[j]['pins'].index(pv)
            adjacency[i].append((j,a,k,2.9));adjacency[j].append((i,k,a,2.9))
    best=None;initial=[];moves=0;attempts=trials or (3 if n<26 else 2)
    for trial in range(attempts):
        rng=random.Random(7117+seed*1049+trial*391)
        occupied=[None]*n;poses=[None]*n;pads=[None]*n
        margin=(1.05 if trial==0 else .76)
        courtyard=max(d['gap']+.2,(1.05 if n<=22 else .86) if trial==0 else (.74 if trial==1 else .54))
        def fit(i,x,y,r):
            c,foot=geometries[i][r]
            rect=boxat(c,x,y)
            if min(rect[0],rect[1],W-rect[2],H-rect[3])<margin-.00001:return
            if any(overlap(rect,q,courtyard) for q in block):return
            for j,q in enumerate(occupied):
                if q and i!=j and overlap(rect,q,courtyard):return
            return rect,[(x+p[1],y+p[2]) for p in foot]
        def cost(i,t,bias=1):
            (a,b,c,e),pts=t
            side=sides[i];cx=(a+c)/2;cy=(b+e)/2
            if side=='free':
                z=(abs(cx-W*.5)+abs(cy-H*.5))*.09
                # Reserve a little room for traces and labels near edge connectors.
                z+=max(0,2.5-min(a,b,W-c,H-e))*.6
            else:
                gap,shift,across,length={'left':(a,abs(cy-H/2),c-a,e-b),
                    'right':(W-c,abs(cy-H/2),c-a,e-b),'top':(H-e,abs(cx-W/2),e-b,c-a),
                    'bottom':(b,abs(cx-W/2),e-b,c-a)}[side]
                z=gap*4.7+shift*.12+max(0,across-length)*3
            for j,k,t,w in adjacency[i]:
                if pads[j]:
                    x,y=pts[k];a1,b1=pads[j][t]
                    dx=abs(x-a1);dy=abs(y-b1)
                    z+=w*bias*(max(dx,dy)+.5*min(dx,dy))
            return z
        def commit(i,t,pose):
            occupied[i],pads[i]=t;poses[i]=pose
        legal=True
        for i,pos in fixed.items():
            t=fit(i,*pos)
            if t is None:legal=False;break
            commit(i,t,pos)
        if not legal:continue
        def draw(i,edge=True):
            r=rng.randrange(4)*90
            a,b,c,e=geometries[i][r][0]
            l=math.ceil((margin-a)*10);rt=math.floor((W-margin-c)*10)
            bt=math.ceil((margin-b)*10);tp=math.floor((H-margin-e)*10)
            if l>rt or bt>tp:return None
            x=rng.randint(l,rt);y=rng.randint(bt,tp)
            if edge and rng.random()<.8:
                if sides[i]=='left':x=l
                if sides[i]=='right':x=rt
                if sides[i]=='top':y=tp
                if sides[i]=='bottom':y=bt
            return (x/10,y/10,r)
        remain=set(range(n))-fixed.keys()
        while remain:
            i=max(remain,key=lambda v:(areas[v]+15*(sides[v]!='free')+min(16,len(adjacency[v]))+
              4*sum(w for j,k,t,w in adjacency[v] if pads[j]is not None)+rng.random()*2,-v))
            remain.remove(i)
            chosen=None;score=math.inf
            for it in range(275 if n<25 else 330):
                p=draw(i)
                if p is None:continue
                t=fit(i,*p)
                if t:
                    z=cost(i,t)
                    if z<score:score=z;chosen=t,p
            if not chosen:legal=False;break
            commit(i,*chosen)
        if not legal:continue
        initial.append(round(sum(cost(i,(occupied[i],pads[i]),.5)for i in range(n)),4))
        movable=[i for i in range(n)if i not in fixed]
        steps=0 if not movable else (4000+600*n)
        for it in range(steps):
            i=rng.choice(movable);pct=it/steps
            x,y,r=poses[i];k=rng.random()
            if k<.18:p=draw(i)
            elif k<.35:p=(x,y,(r+90*rng.randint(1,3))%360)
            else:
                span=max(.22,min(W,H)*.25*(1-pct)**2)
                p=(round(x+rng.uniform(-span,span),1),round(y+rng.uniform(-span,span),1),
                   r if k>.44 else rng.randrange(4)*90)
            if not p:continue
            tt=fit(i,*p)
            if not tt:continue
            delta=cost(i,tt)-cost(i,(occupied[i],pads[i]))
            if delta<=0 or rng.random()<math.exp(-delta/(.01+3.5*(1-pct)**4)):
                commit(i,tt,p);moves+=1
        z=sum(cost(i,(occupied[i],pads[i]),.5)for i in range(n))
        if best is None or z<best[0]:best=z,dict(zip(refs,poses)),trial
    check(best is not None,'placement','没有找到满足板框、禁区与锁定位置的合法布局。可增大板面或调整锁定点。')
    costvalue,placed,trial=best
    return dict(placed=placed,labels=legend(d,placed),placement=dict(seed=seed,trials=attempts,committed=moves,
       initial=initial,best=round(costvalue,4),trial=trial,locked=len(fixed),free=n-len(fixed),
       shaftCenter=([W/2,H/2] if len(encoders)==1 and not any(q['ref']==refs[encoders[0]] for q in d['locks']) else None),
       seconds=round(time.perf_counter()-start,3)))
