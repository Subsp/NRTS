"""Deterministic multi-start placement. Rectangular courtyards, locked poses, edge bias,
pad-to-pad weighted wire length, short decoupling loops and legal annealing moves."""
from __future__ import annotations
import random,math,time
from collections import defaultdict,Counter
from .parts import spec,geometry,bounds,networks,actual_pads
from .input import Halt,check
from itertools import combinations
from types import SimpleNamespace
from .parts import ENV,behavior,descriptors
from .knowledge import K
P=SimpleNamespace(**K.PhysicalPolicy.placement.data)
A=SimpleNamespace(**K.PlacementSearch.anneal.data)
L=K.PlacementSearch.legend
OFFSETS=[t.distanceMm for t in L.rows('step')]
DRIFTS=[sign*x.distanceMm for x in L.rows('drift')for sign in (1,-1)]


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
    for ref in sorted(boxes,key=lambda k:(not k.startswith(tuple(L.priorityPrefixes.split())),-len(k),k)):
        a,b,c,e=boxes[ref];sw=L.advance*len(ref)+L.padding
        for step in OFFSETS:
            choices=[((a+c-sw)/2,e+step),((a+c-sw)/2,b-L.heightMm-step),
                     (c+step,(b+e)/2-L.heightMm/2),(a-sw-step,(b+e)/2-L.heightMm/2)]
            for drift in DRIFTS:
                if abs(drift)<(c-a+sw)*.5:
                    choices.extend([((a+c-sw)/2+drift,e+step),((a+c-sw)/2+drift,b-L.heightMm-step)])
                if abs(drift)<(e-b+L.heightMm)*.5:
                    choices.extend([(c+step,(b+e)/2-L.heightMm/2+drift),(a-sw-step,(b+e)/2-L.heightMm/2+drift)])
            for x,y in choices:
                rect=(x,y,x+sw,y+L.heightMm)
                if min(x,y,w-rect[2],h-rect[3])<L.edgePadding or any(overlap(rect,q,L.elementGap)for q in occ):continue
                occ.append(rect);out[ref]=[round(x+L.offsetX,4),round(y+L.offsetY,4)];break
            if ref in out:break
    return out

def place(d,seed=0,*,trials=None):
    start=time.perf_counter();W,H=d['width'],d['height'];parts=d['parts'];n=len(parts)
    refs=[p['ref']for p in parts];idx={r:i for i,r in enumerate(refs)}
    fixed={idx[q['ref']]:(q['x'],q['y'],q['angle'])for q in d['locks']}
    encoders=[i for i,p in enumerate(parts)if behavior(p) and behavior(p).get('centerOnShaft')]
    if K.PhysicalPolicy.ShaftCenter(instances=len(encoders),lockedAlready=bool(encoders and encoders[0] in fixed)):fixed[encoders[0]]=(W/2,H/2,0)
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
    power={v.netName for v in K.PhysicalPolicy.placement.rows('supply')} | {q['net'] for q in d['rails']}
    for net,ends in groups.items():
        # Avoid a large common net overwhelming signal adjacency.
        if len(ends)>P.limitAdjacency:continue
        weight=(P.powerWeight if net in power else P.signalWeight)/(len(ends)-1)**P.fanoutExponent
        for (i,k),(j,t) in combinations(ends,2):
            if i==j:continue
            adjacency[i].append((j,k,t,weight));adjacency[j].append((i,t,k,weight))
    for i,f in enumerate(features):
        if ENV.rolePower not in f['roles']:continue
        a=f['roles'].index(ENV.rolePower);b=f['roles'].index(ENV.roleReturn)
        pv=parts[i]['pins'][a];pg=parts[i]['pins'][b]
        candidates=[j for j,s in enumerate(features)if s['symbol']=='capacitor'and set(parts[j]['pins'])=={pv,pg}]
        if candidates:
            j=candidates[i%len(candidates)];k=parts[j]['pins'].index(pv)
            adjacency[i].append((j,a,k,P.decouplingWeight));adjacency[j].append((i,k,a,P.decouplingWeight))
    best=None;initial=[];moves=0;attempts=trials or (P.numSmall if n<P.reduceTrialsAt else P.numLarge)
    for trial in range(attempts):
        rng=random.Random(A.firstSeed+seed*A.seedJump+trial*A.trialJump)
        occupied=[None]*n;poses=[None]*n;pads=[None]*n
        margin=(P.marginEarly if trial==0 else P.marginLate)
        courtyard=max(d['gap']+P.extraCourt,(P.earlyCourt if n<=P.smallCount else P.largeCourt) if trial==0 else (P.middleCourt if trial==1 else P.lateCourt))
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
                z=(abs(cx-W*.5)+abs(cy-H*.5))*P.centerPenalty
                # Reserve a little room for traces and labels near edge connectors.
                z+=max(0,P.innerReserve-min(a,b,W-c,H-e))*P.innerWeight
            else:
                gap,shift,across,length={'left':(a,abs(cy-H/2),c-a,e-b),
                    'right':(W-c,abs(cy-H/2),c-a,e-b),'top':(H-e,abs(cx-W/2),e-b,c-a),
                    'bottom':(b,abs(cx-W/2),e-b,c-a)}[side]
                z=gap*P.sidePenalty+shift*P.shiftPenalty+max(0,across-length)*P.depthPenalty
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
            l=math.ceil((margin-a)*(1/P.pitch));rt=math.floor((W-margin-c)*(1/P.pitch))
            bt=math.ceil((margin-b)*(1/P.pitch));tp=math.floor((H-margin-e)*(1/P.pitch))
            if l>rt or bt>tp:return None
            x=rng.randint(l,rt);y=rng.randint(bt,tp)
            if edge and rng.random()<P.edgeProbability:
                if sides[i]=='left':x=l
                if sides[i]=='right':x=rt
                if sides[i]=='top':y=tp
                if sides[i]=='bottom':y=bt
            return (x/(1/P.pitch),y/(1/P.pitch),r)
        remain=set(range(n))-fixed.keys()
        while remain:
            i=max(remain,key=lambda v:(areas[v]+A.sideRank*(sides[v]!='free')+min(P.limitAdjacency,len(adjacency[v]))+
              A.neighborBias*sum(w for j,k,t,w in adjacency[v] if pads[j]is not None)+rng.random()*A.randomRank,-v))
            remain.remove(i)
            chosen=None;score=math.inf
            for it in range(A.smallDraws if n<A.switchCount else A.largeDraws):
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
        steps=0 if not movable else (A.baselineSteps+A.stepsPerPart*n)
        for it in range(steps):
            i=rng.choice(movable);pct=it/steps
            x,y,r=poses[i];k=rng.random()
            if k<A.replaceProbability:p=draw(i)
            elif k<A.rotateCumulative:p=(x,y,(r+90*rng.randint(1,3))%360)
            else:
                span=max(A.minimumSpan,min(W,H)*A.spanFraction*(1-pct)**2)
                p=(round(x+rng.uniform(-span,span),1),round(y+rng.uniform(-span,span),1),
                   r if k>A.keepAngleAt else rng.randrange(4)*90)
            if not p:continue
            tt=fit(i,*p)
            if not tt:continue
            delta=cost(i,tt)-cost(i,(occupied[i],pads[i]))
            if delta<=0 or rng.random()<math.exp(-delta/(A.finalTemperature+A.initialHeat*(1-pct)**4)):
                commit(i,tt,p);moves+=1
        z=sum(cost(i,(occupied[i],pads[i]),.5)for i in range(n))
        if best is None or z<best[0]:best=z,dict(zip(refs,poses)),trial
    check(best is not None,'placement','没有找到满足板框、禁区与锁定位置的合法布局。可增大板面或调整锁定点。')
    costvalue,placed,trial=best
    return dict(placed=placed,labels=legend(d,placed),placement=dict(seed=seed,trials=attempts,committed=moves,
       initial=initial,best=round(costvalue,4),trial=trial,locked=len(fixed),free=n-len(fixed),
       shaftCenter=([W/2,H/2] if len(encoders)==1 and not any(q['ref']==refs[encoders[0]] for q in d['locks']) else None),
       seconds=round(time.perf_counter()-start,3)))
