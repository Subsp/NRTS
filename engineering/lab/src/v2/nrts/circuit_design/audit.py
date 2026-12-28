"""Independent continuous-geometry check. No access to router grid, tree or search flags.
Rectangular pads, round through pads, round vias and round-ended line segments only.
"""
from __future__ import annotations
from dataclasses import dataclass
from collections import defaultdict,Counter
from itertools import combinations
import math
from .parts import bounds,networks,actual_pads
from .place import obstacles,overlap
from .input import check,Halt

EPS=1e-6
def ps(px,py,a,b,c,d):
    u=c-a;v=d-b
    t=max(0,min(1,((px-a)*u+(py-b)*v)/max(1e-24,u*u+v*v)))
    return math.hypot(a+u*t-px,b+v*t-py)
def ss(a,b,c,d,x,y,u,v):
    s=(c-a)*(v-y)-(d-b)*(u-x)
    if abs(s)>1e-13:
        i=((x-a)*(v-y)-(y-b)*(u-x))/s
        j=((x-a)*(d-b)-(y-b)*(c-a))/s
        if 0<=i<=1 and 0<=j<=1:return 0.
    return min(ps(x,y,a,b,c,d),ps(u,v,a,b,c,d),ps(a,b,x,y,u,v),ps(c,d,x,y,u,v))
def rr(r,t):
    a,b,c,d=r;x,y,u,v=t
    return math.hypot(max(0,a-u,x-c),max(0,b-v,y-d))
def rs(r,seq):
    a,b,c,d=r;x,y,u,v=seq
    if (a<=x<=c and b<=y<=d)or(a<=u<=c and b<=v<=d):return 0.
    return min(ss(*seq,a,b,a,d),ss(*seq,a,d,c,d),ss(*seq,c,d,c,b),ss(*seq,c,b,a,b))

@dataclass(frozen=True,slots=True)
class Mark:
    kind:str
    key:str
    net:str
    layers:int
    rect:bool
    seq:tuple
    radius:float
    box:tuple
def mark(kind,key,net,layers,seq,r=0,rect=False):
    a,b,c,d=seq
    return Mark(kind,key,net,layers,rect,seq,r,(min(a,c)-r,min(b,d)-r,max(a,c)+r,max(b,d)+r))
def distance(a,b):
    if a.rect and b.rect:return rr(a.seq,b.seq)
    if a.rect:return rs(a.seq,b.seq)-b.radius
    if b.rect:return rs(b.seq,a.seq)-a.radius
    return ss(*a.seq,*b.seq)-a.radius-b.radius

def audit(d,b):
    W,H=d['width'],d['height'];limits={q['net']:q['mm']for q in d['widths']}
    netmap=networks(d['parts']);out=[];obj=[];foot={};keeps=obstacles(d)
    counts=Counter();minimum={'gap':None,'edge':None,'viaToPad':None,'trackWidth':None}
    def measure(k,z,a,b=''):
        old=minimum[k]
        if old is None or z<old['mm']:minimum[k]=dict(mm=round(z,7),a=a,b=b)
    def error(code,subject,other='',observed=None):
        counts[code]+=1
        if len(out)<160:out.append(dict(code=code,subject=subject,other=other,observed=observed))
    check(set(b['placed'])=={p['ref']for p in d['parts']},'geometry','布局器件集合不匹配。')
    for p in d['parts']:
        ref=p['ref'];r=bounds(p,b['placed'][ref])
        for other,t in foot.items():
            if overlap(r,t,.20):error('bodyOverlap',ref,other)
        if min(r[0],r[1],W-r[2],H-r[3])<.45-EPS:error('bodyEdge',ref)
        if any(overlap(r,t,.20)for t in keeps):error('bodyKeepout',ref)
        foot[ref]=r
    for q in d['locks']:
        if list(b['placed'][q['ref']])!=[q['x'],q['y'],q['angle']]:error('lock',q['ref'])
    pads=actual_pads(d['parts'],b['placed'])
    for p in pads:
        x,y=p['x'],p['y'];u,v=p['w']/2,p['h']/2
        rect=p['shape']=='RECT'
        check(rect or p['shape']=='OVAL' and abs(u-v)<EPS,'geometry','未知焊盘形状。')
        g=(x-u,y-v,x+u,y+v) if rect else (x,y,x,y)
        obj.append(mark('pad',p['key'],p['net'],3 if p['drill'] else 1,g,0 if rect else u,rect))
    for i,t in enumerate(b['tracks']):
        name=f'T{i+1}';a,c,x,y=[t[k]for k in ('x1','y1','x2','y2')]
        dx,dy=abs(a-x),abs(c-y);n=t['net'];w=t['width'];measure('trackWidth',w,name)
        if not all(math.isfinite(z) for z in [a,c,x,y,w]) or min(dx,dy,abs(dx-dy))>EPS or max(dx,dy)<.049:
            error('geometry',name)
        if n not in netmap or t['layer']not in (1,2):error('unknownRoute',name,n)
        if w+EPS<limits.get(n,d['trace']):error('width',name,n,w)
        obj.append(mark('track',name,n,t['layer'],(a,c,x,y),w/2))
    for i,v in enumerate(b['vias']):
        name=f'V{i+1}';x,y=v['x'],v['y'];n=v['net']
        if not all(math.isfinite(t) for t in [x,y,v['diameter'],v['drill']]) or v['drill']<.25 or (v['diameter']-v['drill'])/2<.13-EPS:error('annulus',name)
        if n not in netmap:error('unknownVia',name)
        obj.append(mark('via',name,n,3,(x,y,x,y),v['diameter']/2))
    roots=list(range(len(obj)))
    def find(i):
        while roots[i]!=i:
            roots[i]=roots[roots[i]];i=roots[i]
        return i
    # Sweep left bounds. The pruning distance is always at least the design limit.
    active=[]
    for i,q in sorted(enumerate(obj),key=lambda x:x[1].box[0]):
        a,b0,c,e=q.box;edge=min(a,b0,W-c,H-e);measure('edge',edge,q.key)
        if edge<.5-EPS:error('edge',q.key,observed=edge)
        for j,box in enumerate(keeps):
            sep=distance(q,mark('block','',None,3,box,0,True))
            if sep<d['gap']-EPS:error('keepout',q.key,str(j+1),round(sep,5))
        floor=max(.8,d['gap'],minimum['gap']['mm'] if minimum['gap'] else W+H,
                  (minimum['viaToPad']['mm'] if minimum['viaToPad'] else W+H) if b['vias'] else 0)
        active=[j for j in active if obj[j].box[2]>=a-floor]
        for j in active:
            t=obj[j]
            vp={q.kind,t.kind}=={'via','pad'}
            if not q.layers & t.layers or t.box[1]>e+floor or t.box[3]<b0-floor:continue
            z=distance(q,t);same=q.net==t.net and bool(q.net)
            if vp:
                measure('viaToPad',z,t.key,q.key)
                if z<.15-EPS:error('viaPad',t.key,q.key,round(z,6))
            if q.kind==t.kind=='via' and z<.16-EPS:error('viaSpacing',t.key,q.key,round(z,6))
            if same:
                if z<=EPS:roots[find(i)]=find(j)
            else:
                measure('gap',z,t.key,q.key)
                if z<d['gap']-EPS:error('short'if z<=EPS else 'clearance',t.key,q.key,round(z,6))
        active.append(i)
    groups=defaultdict(lambda:defaultdict(list))
    for i,q in enumerate(obj):
        if q.net:groups[q.net][find(i)].append(q.key)
    connected=[]
    for n,term in netmap.items():
        clusters=list(groups[n].values())
        pins=[sorted(set(c)&set(term)) for c in clusters]
        if len(clusters)!=1 or not pins or pins[0]!=term:error('open' if all(pins) else 'island',n,observed=pins)
        else:connected.append(n)
    return dict(ok=not counts,findings=out,counts=dict(counts),errors=sum(counts.values()),minimum=minimum,
        totalNets=len(netmap),connected=len(connected),verifiedNets=connected,ends=sum(map(len,netmap.values())),
        pads=len(pads),noConnect=sum(not p['net'] for p in pads),components=len(foot),keepouts=len(keeps),
        layers={str(k):sum(t['layer']==k for t in b['tracks'])for k in (1,2)},
        vias=len(b['vias']),tracks=len(b['tracks']),labels=len(b.get('labels',{})),
        checkMethod='segment/capsule/box pair distances · disjoint-set physical copper connectivity')
