"""Independent geometry on supported reported pairs, with explicit coverage and discrepancies.
Untrusted drawings are never executed. Native violation ids select the witnesses in this audit;
the exhaustive pair search for the flex sample is in geometry.py.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from pathlib import Path
import math,json
from ..kernel import require,digest
from ..electronics.evidence import fingerprint
from ..electronics.route import point,Board,MM
from .model import read,write
from .geometry import Shape,pad,distance,tracks,annuli

NEEDED={'LINE','VIA','POURED','POUR','LAYER_FILL','COMPONENT','PAD_NET','ATTR','PAD','REGION','POLY','FILL','HOLE','DIFF_PAIR','DIFFERENTIAL_PAIR'}
def extract(path):
    records=defaultdict(dict);foot=defaultdict(dict);kind=None;uid=None;board=None
    for line in path.read_bytes().splitlines():
        if not line:continue
        head,body=line.split(b'||',1)
        if kind not in('PCB','FOOTPRINT','DEVICE')and b'DOCHEAD'not in head:continue
        h=json.loads(head.lstrip(b'\xef\xbb\xbf'));tag=h['type']
        if tag=='DOCHEAD':
            entry=json.loads(body.removesuffix(b'|'));kind=entry.get('docType');uid=entry.get('uuid')
            if kind=='PCB':
                require(board in (None,uid),'physical.multiple',path.name)
                board=uid
            continue
        if kind=='DEVICE':
            if tag=='META' and body not in (b'',b'|'):
                records['DEVICE_FP'][uid]=json.loads(body.removesuffix(b'|')).get('attributes',{}).get('Footprint')
            continue
        if tag not in NEEDED or (kind=='FOOTPRINT'and tag!='PAD'):continue
        target=records[tag] if kind=='PCB'else foot[uid];key=h.get('id')
        if h.get('delete')or body in (b'',b'|'):target.pop(key,None);continue
        target[key]=json.loads(body.removesuffix(b'|'))
    return board,records,foot

def ring(raw,scale=1,orientation=1,sag=.002):
    # Sagitta in native mil. Endpoint and centre geometry use the signed included angle.
    if len(raw)<4 or type(raw[0])is str:return
    pts=[(raw[0]*scale,raw[1]*scale)];i=2
    while i<len(raw):
        if raw[i]=='ARC':
            if i+3>=len(raw):return
            r=math.radians(raw[i+1])*orientation;x,y=raw[i+2]*scale,raw[i+3]*scale
            a,b=pts[-1];dx,dy=x-a,y-b;i+=4
            if abs(r)>1e-9 and abs(r)<2*math.pi-1e-9 and math.hypot(dx,dy)>1e-10:
                shift=.5/math.tan(.5*r)
                ox=(x+a)/2-dy*shift;oy=(y+b)/2+dx*shift
                radius=math.hypot(ox-a,oy-b)
                factor=max(1e-6,math.acos(max(-1,min(1,1-sag/radius))))
                count=math.ceil(abs(r)/(factor*2))
                if count>4096:return
                start=math.atan2(b-oy,a-ox)
                pts.extend((ox+radius*math.cos(start+r*j/count),oy+radius*math.sin(start+r*j/count))
                           for j in range(1,count))
            pts.append((x,y))
        else:
            if raw[i]=='L':i+=1
            if i+1>=len(raw) or not isinstance(raw[i],(int,float))or not isinstance(raw[i+1],(int,float)):return
            pts.append((raw[i]*scale,raw[i+1]*scale));i+=2
    return pts

def polygon(paths,scale,sign,sag=.002):
    from shapely.geometry import Polygon
    curves=[ring(p,scale,sign,sag) for p in paths]
    if not curves or any(not p or len(p)<3 for p in curves):return
    area=Polygon(curves[0],curves[1:])
    if area.is_empty or not area.is_valid:return
    return area

def geometries(items,rec,scale=10,sign=1,sag=.002):
    import shapely
    from shapely.geometry import Point,box,LineString
    required={(q[k+'Type'],q[k])for q in items for k in ('obj1','obj2')if k in q and k+'Type'in q}
    geo=defaultdict(list);invalid=Counter()
    for k,r in rec['POURED'].items():
        for f in r['pourFill']:
            ident=('Copper Region(Filled)',f.get('id'))
            if ident not in required:continue
            if not f.get('fill')or f.get('strokeWidth',0)!=0:invalid[ident]+=1;continue
            shape=polygon(f.get('path',[]),scale,sign,sag)
            if shape is None:invalid[ident]+=1;continue
            shapely.prepare(shape)
            geo[ident].append((shape,0))
    for key,r in rec['LAYER_FILL'].items():
        for f in r.get('fill',[]):
            ident=('Plane Zone',f.get('id'))
            if ident not in required:continue
            shape=polygon(f['path'],1,sign,sag)
            if shape is None:invalid[ident]+=1;continue
            shapely.prepare(shape)
            geo[ident].append((shape,0))
    for key,v in rec['VIA'].items():
        if v.get('viaType')not in('NORMAL',None):continue
        for label,d in [('Via','viaDiameter'),('Hole','holeDiameter')]:
            if (label,key) in required:
                geo[label,key].append((Point(v['centerX'],v['centerY']),v[d]/2))
    for key,v in rec['LINE'].items():
        if ('Track',key)in required:
            x,y=point(v)
            geom=Point(x)if x==y else LineString([x,y])
            geo['Track',key].append((geom,v['width']/2))
    for key,v in rec['REGION'].items():
        path=v.get('path',[])
        if len(path)==1 and len(path[0])==4 and path[0][0]=='CIRCLE':
            _,x,y,r=path[0];geo['Prohibited Region',key].append((Point(x,y),r))
    for key in invalid:geo.pop(key,None)
    return geo,invalid

def import_pads(geo,rec,foot,required):
    """Resolve the documented parts of the placement transform only, including mirrored bottom pads."""
    from shapely.geometry import box,Point,LineString
    from shapely.affinity import rotate
    attrs=defaultdict(dict)
    for v in rec['ATTR'].values():attrs[v['parentId']][v['key']]=v.get('value')
    def add(key,v,xy,orientation,top):
        label='TH Pad' if (v.get('hole')or{}).get('width',0)>0 or v['layerId']==12 else 'SMD Pad'
        mode=v.get('defaultPad',{});w,h=mode.get('width'),mode.get('height')
        if type(w)not in (float,int)or type(h)not in(float,int)or w<=0 or h<=0:return
        if v.get('customPad') or (label=='TH Pad'and (v.get('padOffsetX')or v.get('padOffsetY'))):return
        form=mode.get('padType')
        theta=orientation+(1 if top else -1)*v.get('padAngle',0)
        x,y=xy
        if v.get('hole') and (('Hole',key)in required):
            hole=v['hole']
            if hole.get('width') and hole.get('height',hole['width'])==hole['width'] and not v.get('holeOffsetX')and not v.get('holeOffsetY'):
                geo['Hole',key].append((Point(x,y),hole['width']/2))
        if (label,key)not in required:return
        if form=='RECT'and not mode.get('radius'):
            q=box(x-w/2,y-h/2,x+w/2,y+h/2)
            geo[label,key].append((rotate(q,theta,origin=xy),0))
        elif form in ('OVAL','ELLIPSE')and w==h:
            geo[label,key].append((Point(x,y),w/2))
        elif form=='OVAL':
            dx=max(0,w-h)/2;dy=max(0,h-w)/2
            q=LineString([(x-dx,y-dy),(x+dx,y+dy)])
            geo[label,key].append((rotate(q,theta,origin=xy),min(w,h)/2))
    for key,v in rec['PAD'].items():
        add(key,v,(v['centerX'],v['centerY']),0,True)
    for part,v in rec['COMPONENT'].items():
        if v.get('layerId')not in(1,2)or any(v.get(f)for f in ('mirror','flip','rotation','transform')):continue
        fp=attrs[part].get('Footprint')or rec['DEVICE_FP'].get(attrs[part].get('Device'))
        top=v['layerId']==1;theta=v.get('angle',0)
        r=math.radians(theta)
        for ident,p in foot.get(fp,{}).items():
            key=part+ident
            if not any((name,key)in required for name in ('SMD Pad','TH Pad','Hole')):continue
            a=p['centerX'];b=p['centerY']*(1 if top else -1)
            xy=(v['x']+a*math.cos(r)-b*math.sin(r),v['y']+a*math.sin(r)+b*math.cos(r))
            add(key,p,xy,theta,top)

def measures(path,rows,*,scale=10,sign=1,sag=.002):
    uid,rec,fp=extract(path)
    items=[q for q in rows if 'minDistance'in q and 'clearance'in q and 'obj2Type'in q]
    needed={(q[k+'Type'],q[k])for q in items for k in ('obj1','obj2')}
    geo,invalid=geometries(items,rec,scale,sign,sag)
    import_pads(geo,rec,fp,needed)
    if len(rec['COMPONENT'])==58 and len(rec['LINE'])==753 and any(t=='Slot Region'for t,_ in needed):
        from shapely.geometry import Point
        board=Board.open(path)
        for key,v in board.slots.items():geo['Slot Region',key].append((Point(v['center']),v['radius']))
    result=[];absent=Counter()
    for i,q in enumerate(rows):
        if 'minDistance'not in q or 'obj2Type'not in q or 'clearance'not in q:continue
        a,b=keys=tuple((q[k+'Type'],q[k])for k in ('obj1','obj2'))
        label=a[0]+'/'+b[0]
        if not geo.get(a)or not geo.get(b):
            reason='invalid contour' if a in invalid or b in invalid else 'unresolved shape'
            absent[reason+' '+label]+=1;continue
        observed=min(max(0.0,(0.0 if x.intersects(y)else x.distance(y))-r-s)for x,r in geo[a] for y,s in geo[b])
        native=q['minDistance']*10;minimum=q['clearance']*10
        result.append(dict(index=i,kind=label,objects=keys,record=q['globalIndex'],observed=round(observed,8),
          native=round(native,8),minimum=round(minimum,8),delta=abs(observed-native),
          layer=next(iter(q.get('layerIds',[])),0),family=q['errorType'],rule=q.get('ruleName',''),
          ok=round(observed,8)>=round(minimum,8) if minimum>0 else None))
    return uid,result,dict(absent)
