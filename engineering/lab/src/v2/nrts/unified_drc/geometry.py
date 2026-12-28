"""Independent geometric witnesses. Coordinates inside the archive are in mil.
Objects are either round-ended line segments, axis-aligned rectangles, or discs.
An unsupported transform is never silently flattened. This is not a polygon engine.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from pathlib import Path
from dataclasses import dataclass
import math, json, gzip, itertools
from ..kernel import digest,packed,require
from ..electronics.route import Board,read_records,point,sub,cross,project,gap,MM,DRC_MM
from ..electronics.evidence import fingerprint
from .exchange import recover
from .model import Model,read,write
from .batch import check_all,init

def archive(path):
    data=read_records(path)
    uid,={u for family,u,t,k in data if family=='PCB'}
    return uid,{(t,k):v for (family,u,t,k),(_,v) in data.items() if family=='PCB'},data

def by_kind(obj,kind):
    return {k:v for (t,k),v in obj.items() if t==kind}

def restore_rules(out,doc,board,section):
    """Read the parameters from the SysML representation and prove the native binding."""
    source=[]
    for f in doc['ranges']:
        if f['kind']!='Rule':continue
        entries=recover((out/'models'/section/(f['file']+'.sysml')).read_text('utf8'))
        require(fingerprint(entries)==f['roundtrip'],'physical.provenance',f['file'])
        source+=entries
    require(len(source)==len(board['definitions']) and fingerprint(source)==fingerprint(board['definitions']),
        'physical.rules',doc['id'])
    return source

def resolve(entries,families=('SAFE','TRACK','RADIUS','OTHER')):
    result={}
    for e in entries:
        k=json.loads(e['key'])
        v=e['value']
        if e['type']=='RULE_SELECTOR':
            require(not (set(v['ruleKeyValue'])&set(families)),'physical.selector',e['key'])
        elif k[1] in families and v['ruleState']=='DEFAULT':
            require(k[1]not in result,'physical.ambiguous',e['key'])
            result[k[1]]=dict(key=k[2],line=e['line'],values=v['ruleContext'])
    return result

def safe_matrix(rules):
    c=rules['SAFE']['values']
    require(c['isForAll']=='ALL'and len(c['safeSpacing'])==1 and c['safeSpacing'][0]['isOpen'],
          'physical.matrix','layer-specific rule')
    matrix=c['safeSpacing'][0]['content']
    require([len(row)for row in matrix[:13]]==list(range(1,12))+[11,12],'physical.matrix','shape')
    return matrix

def seg_dist(a,b,c,d):
    """Euclidean distance between two closed planar segments, including degenerate cases."""
    u,v=sub(b,a),sub(d,c)
    den=cross(u,v)
    if den:
        st=sub(c,a)
        if 0<=cross(st,v)/den<=1 and 0<=cross(st,u)/den<=1:return 0.0
    return min(math.dist(x,project(x,y,z))for x,y,z in ((a,c,d),(b,c,d),(c,a,b),(d,a,b)))

@dataclass(frozen=True)
class Shape:
    kind:str
    key:str
    layer:int
    net:str
    a:tuple
    b:tuple
    radius:float=0
    rect:bool=False
    @property
    def box(self):
        return (min(self.a[0],self.b[0])-self.radius,min(self.a[1],self.b[1])-self.radius,
                max(self.a[0],self.b[0])+self.radius,max(self.a[1],self.b[1])+self.radius)
    def sides(self):
        x,y=self.a;w,h=self.b
        corners=[(x,y),(w,y),(w,h),(x,h)]
        return list(zip(corners,corners[1:]+corners[:1]))
    def inside(self,p):
        return self.a[0]<=p[0]<=self.b[0] and self.a[1]<=p[1]<=self.b[1]

def distance(s,t):
    if s.rect and t.rect:
        return math.hypot(*(max(0,s.a[i]-t.b[i],t.a[i]-s.b[i]) for i in (0,1)))
    if s.rect or t.rect:
        if t.rect:s,t=t,s
        if s.inside(t.a) or s.inside(t.b):return 0.0
        return max(0.0,min(seg_dist(t.a,t.b,a,b) for a,b in s.sides())-t.radius)
    if s.a==s.b:raw=math.dist(s.a,project(s.a,t.a,t.b))
    elif t.a==t.b:raw=math.dist(t.a,project(t.a,s.a,s.b))
    else:raw=seg_dist(s.a,s.b,t.a,t.b)
    return max(0.0,raw-s.radius-t.radius)

def tracks(obj):
    out=[]
    for key,v in by_kind(obj,'LINE').items():
        if v.get('layerId')not in (1,2,*range(15,47)):continue
        if v.get('width',0)<=0:continue
        out.append(Shape('Track',key,v['layerId'],v.get('netName',''),*point(v),v['width']/2))
    return out

def annuli(obj):
    out=[]
    for key,v in by_kind(obj,'VIA').items():
        p=(v['centerX'],v['centerY'])
        require(v['viaType']=='NORMAL','physical.blind',key)
        for kind,dim in [('Via','viaDiameter'),('Hole','holeDiameter')]:
            out.append(Shape(kind,key,0,v.get('netName',''),p,p,v[dim]/2))
    return out

def pad(kind,key,layer,net,xy,form,w,h):
    x,y=xy
    if form=='RECT':
        return Shape(kind,key,layer,net,(x-w/2,y-h/2),(x+w/2,y+h/2),0,True)
    require(form=='OVAL' or (form=='ELLIPSE'and w==h),'physical.pad',form)
    hx,hy=max(0,w-h)/2,max(0,h-w)/2
    return Shape(kind,key,layer,net,(x-hx,y-hy),(x+hx,y+hy),min(w,h)/2)

def fpc_pads(obj,data):
    attrs=defaultdict(dict);foot=defaultdict(list);nets={}
    for v in by_kind(obj,'ATTR').values():attrs[v['parentId']][v['key']]=v.get('value','')
    for (family,u,t,k),(_,v) in data.items():
        if family=='FOOTPRINT'and t=='PAD':foot[u].append((k,v))
    for k,v in by_kind(obj,'PAD_NET').items():
        _,part,num,kp=json.loads(k);nets[part,kp]=v.get('padNet','')
    out=[]
    for part,c in by_kind(obj,'COMPONENT').items():
        layer=c['layerId'];rot=c['angle']
        require(layer in(1,2) and rot in(0,180) and not any(c.get(x)for x in ('mirror','flip','transform')),
               'physical.orientation',part)
        scale=1 if rot==0 else -1
        pads=foot[attrs[part]['Footprint']]
        require(pads,'physical.pads',part)
        for key,b in pads:
            require(b['layerId']==1 and b['padAngle']%180==0 and not b.get('hole'),'physical.pad',key)
            shape=b['defaultPad']
            require(not shape.get('radius'),'physical.rounded',key)
            xy=(c['x']+scale*b['centerX'],c['y']+scale*(1 if layer==1 else -1)*b['centerY'])
            out.append(pad('SMD Pad',part+key,layer,nets.get((part,key),''),xy,
                           shape['padType'],shape['width'],shape['height']))
    return out

def neighbors(shapes,reach):
    """Bounding-box elimination is conservative. Every pair closer than reach is measured."""
    queue=[]
    for bb,s in sorted(((s.box,s)for s in shapes),key=lambda pair:pair[0][0]):
        left,top,right,bottom=bb
        queue=[(b,t) for b,t in queue if b[2]+reach>=left]
        for b,t in queue:
            if b[1]>bottom+reach or b[3]+reach<top or (t.layer and s.layer and t.layer!=s.layer):continue
            if s.key!=t.key:yield s,t
        queue.append((bb,s))

ORDER=['Track','SMD Pad','Via','Hole','Slot Region']
def ordered(a,b):
    return tuple(sorted([a,b],key=lambda x:(ORDER.index(x.kind),x.key)))

def identity(a,b):
    return tuple(sorted([(a.kind,a.key),(b.kind,b.key)]))

def native_key(v):
    return tuple(sorted([(v['obj1Type'],v['obj1']),(v['obj2Type'],v['obj2'])]))

def width_limits(rules):
    r=rules['TRACK']['values']['track']
    require(r['isOpen'] and len(r['content'])==1,'physical.width','per-layer or inactive')
    w=r['content'][0]
    return w['stroMin'],w['stroMax']

def fpc_limits(rules):
    m=safe_matrix(rules)
    # This board has a uniform submatrix for pad, via and similar copper objects.
    same={m[i][j] for i in range(1,6)for j in range(i+1)}
    holes=set(m[12][:6])
    require(len(same)==len(holes)==1,'physical.matrix','cannot infer nonuniform categories')
    space=next(iter(same));hole=next(iter(holes))
    return {('Track','Track'):m[0][0],('Track','SMD Pad'):space,('Track','Via'):space,
            ('Track','Hole'):hole,('SMD Pad','Via'):space,('SMD Pad','Hole'):hole,
            ('Via','Via'):space,('Via','Hole'):hole,('Hole','Hole'):rules['OTHER']['values']['holeClearance']}

def compare_pairs(shapes,targets,items):
    """Never use native findings as candidates. Native ids are joined after the sweep."""
    facts={};byclass=defaultdict(list)
    for a,b in neighbors(shapes,max(targets.values())+0.1):
        a,b=ordered(a,b)
        kind=a.kind,b.kind
        if kind not in targets:continue
        if kind!=('Hole','Hole') and a.net==b.net and a.net:continue
        key=identity(a,b)
        require(key not in facts,'physical.repeat',key)
        actual=distance(a,b)
        minimum=targets[kind]
        # 1e-8 mil only suppresses machine arithmetic noise in exact equality.
        actual=round(actual,8)
        info=dict(objects=key,kind='/'.join(kind),observed=actual,minimum=minimum,net=[a.net,b.net],
                  layer=a.layer or b.layer,ok=actual>=minimum)
        facts[key]=info
        byclass[info['kind']].append(info)
    native={}
    for v in items:
        if v.get('errorType')not in ('Safe Spacing','Other Spacing'):continue
        a,b=v['obj1Type'],v['obj2Type']
        if (a,b)not in targets and (b,a)not in targets:continue
        key=native_key(v)
        require(key not in native,'physical.duplicate',key)
        native[key]=v
    missing=[]
    for k,v in native.items():
        if k not in facts:missing.append(v['globalIndex']);continue
        row=facts[k]
        row.update(record=v['globalIndex'],nativeGap=10*v['minDistance'],nativeLimit=10*v['clearance'])
        row['delta']=abs(row['observed']-row['nativeGap'])
        require(abs(row['minimum']-row['nativeLimit'])<1e-6,'physical.rule',row)
    summary={}
    for name,rows in sorted(byclass.items()):
        summary[name]=dict(measured=len(rows),reported=sum('record'in t for t in rows),
             failures=sum(not t['ok'] for t in rows),matched=sum('record'in t and not t['ok']for t in rows),
             rejected=[t['record'] for t in rows if 'record'in t and t['ok']],
             additional=[t['objects']for t in rows if 'record'not in t and not t['ok']],
             maxDelta=max((t.get('delta',0)for t in rows),default=0))
    return list(facts.values()),summary,missing

def dimensions(lines,holes,rules,items):
    lo,hi=width_limits(rules)
    r=rules['RADIUS']['values'];out=[]
    sets={'Track':(lo,hi),'Via':(2*r['minRadius'],2*r['maxRadius']),'Hole':(2*r['minInner'],2*r['maxInner'])}
    reports={v['obj1']:v['globalIndex'] for v in items if v['errorType']in ('Track Error','Via Size')}
    for s in lines+holes:
        minimum,maximum=sets[s.kind]
        d=2*s.radius
        item=dict(objects=((s.kind,s.key),),kind=s.kind,observed=d,minimum=minimum,maximum=maximum,layer=s.layer,net=[s.net],
                  ok=minimum<=d<=maximum)
        if s.key in reports:item['record']=reports[s.key]
        out.append(item)
    return out

def rain_clearance(path,rules,items):
    board=Board.open(path);m=safe_matrix(rules)
    # Rows 8 and 11 coincide for line-to-slot/edge in this archive. Reject ambiguous cases.
    require(m[8][0]==m[11][0] and m[8][0]>0,'physical.slot','ambiguous')
    shapes=tracks({k:v for k,(_,v)in board.rows.items()})
    slots=[Shape('Slot Region',key,0,'',val['center'],val['center'],val['radius']) for key,val in board.slots.items()]
    require(len(slots)==2 and len(shapes)==len(board.lines),'physical.scope',len(shapes))
    joints={}
    for t,v in ((native_key(v),v)for v in items if v.get('obj1Type')=='Track'and v.get('obj2Type')=='Slot Region'):
        require(t not in joints and abs(v['clearance']*10-m[8][0])<1e-6,'physical.clearance',v)
        joints[t]=v
    out=[]
    for a,b in itertools.product(shapes,slots):
        raw=distance(a,b)
        require(abs(raw-max(0,gap(board.lines[a.key],board.slots[b.key])/MM))<1e-8,'physical.slot',a.key)
        d=round(raw,8);key=identity(a,b)
        row=dict(objects=key,kind='Track/Slot Region',observed=d,minimum=m[8][0],net=[a.net],layer=a.layer,ok=d>=m[8][0])
        if key in joints:
            v=joints[key]
            row.update(record=v['globalIndex'],nativeGap=v['minDistance']*10,delta=abs(raw-v['minDistance']*10))
            require(row['delta']<1e-4,'physical.calibration',row)
        out.append(row)
    require({r['objects']for r in out if not r['ok']}==set(joints),'physical.mismatch','slots')
    return out,board
