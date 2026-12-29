"""Independent measurements of the actual copper regions retained by a native refill.
All comparisons are in millimetres. Reference planes are additional copper, never a
substitute for the routed connectivity test. The raw paths include cutouts.
"""
from __future__ import annotations
import math,json,hashlib
from .reference import R,Q,P,zone_key
from .knowledge import K
from .input import check
from .stackup import reserved
from .parts import actual_pads
from .audit import rs,ps
from .place import obstacles

def numeric(v):
    check(type(v) in (float,int) and math.isfinite(v),'planeShape','铜皮路径包含非数值或无穷坐标。')
    return v

def contour(data,pitch=R.planePathPitch):
    """Linearise signed central-angle circular arcs to the model chord tolerance."""
    check(type(data)is list and 6<=len(data)<=120000,'planeShape','铜皮闭环记录不完整。')
    def pair(i):return numeric(data[i])*pitch,numeric(data[i+1])*pitch
    x,y=pair(0);points=[(x,y)];i=2;op=None
    while i<len(data):
        if isinstance(data[i],str):op=data[i];i+=1
        check(op in ('L','ARC') and i+1+(op=='ARC')<len(data),'planeShape','仅接受可核对的圆弧和直线。')
        if op=='ARC':
            theta=math.radians(numeric(data[i]));i+=1
            check(1e-9<abs(theta)<2*math.pi-1e-8,'planeShape','圆弧角不合法。')
            u,v=pair(i);k=.5/math.tan(theta/2)
            cx=(u+x)/2-(v-y)*k;cy=(v+y)/2+(u-x)*k
            radius=math.hypot(x-cx,y-cy)
            check(0<radius<1e6,'planeShape','圆弧半径超出执行范围。')
            a=math.atan2(y-cy,x-cx)
            step=2*math.acos(max(-1,1-R.flattenTolerance/radius))
            n=max(2,math.ceil(abs(theta)/step))
            check(len(points)+n<240000,'planeShape','圆弧过密。')
            for j in range(1,n):
                t=a+theta*j/n
                points.append((cx+radius*math.cos(t),cy+radius*math.sin(t)))
        x,y=pair(i);i+=2
        if (x,y)!=points[-1]:points.append((x,y))
    check(len(points)>3 and math.dist(points[0],points[-1])<=P.verifyTolerance,'planeShape','铜皮轮廓未闭合。')
    points[-1]=points[0]
    return points

def rings(p):
    check(set(p)=={'pourFill'} and len(p['pourFill'])==R.requiredRegions,'planeIsland','参考平面须是单个连续区域。')
    data,=p['pourFill']
    check(data['fill']is True and data['strokeWidth']==R.zoneThickness and data.get('path')and
          set(data)<={'id','path','strokeWidth','fill'},'planeShape','未能识别编辑器实铜。')
    return [contour(c)for c in data['path']]

def area(p):
    return math.fsum(x*v-u*y for (x,y),(u,v) in zip(p,p[1:]))/2

def bounds(pts):
    x,y=zip(*pts)
    return min(x),min(y),max(x),max(y)

def contains(point,pts):
    x,y=point;inside=False
    for (a,b),(c,e) in zip(pts,pts[1:]):
        if (b>y)!=(e>y) and x<(c-a)*(y-b)/(e-b)+a:inside=not inside
    return inside

def shapes(d,b):
    for p in actual_pads(d['parts'],b['placed']):
        if not p['drill']:continue
        yield p['key'],p['net'],p['x'],p['y'],p['w'],p['h'],p['shape']=='RECT'
    for i,v in enumerate(b['vias'],1):
        yield 'V'+str(i),v['net'],v['x'],v['y'],v['diameter'],v['diameter'],False
    for i,(l,t,r,u) in enumerate(obstacles(d),1):
        yield 'K'+str(i),None,(l+r)/2,(t+u)/2,r-l,u-t,True

def measure(d,b,layer,paths,stroke):
    """Test every foreign barrel, same-net landing and rectangular exclusion.
    A conservative area ignores the perimeter stroke. Clearances include that stroke.
    """
    g=reserved(d)[layer];W,H=d['width'],d['height']
    r=stroke/2;outer=paths[0];cuts=paths[1:]
    a,t,c,f=bounds(outer)
    setback=min(a,t,W-c,H-f)-r
    cutboxes=[(bounds(loop),loop)for loop in cuts]
    issues=[];termination=missing=foreign=0;minGap=None;worst=None
    signed=[area(k)for k in paths]
    measured=abs(signed[0])-sum(abs(v)for v in signed[1:])
    if setback<P.copperSetback-P.verifyTolerance:issues.append('edge')
    if any(v*signed[0]>=0 for v in signed[1:]) or any(not contains(q[0],outer)for q in cuts):issues.append('winding')
    # Each contour contributes to the edge distance. Bounding boxes only prune
    # candidates with a proven lower bound greater than the current minimum.
    contourList=[((a,t,c,f),outer),*cutboxes]
    for tag,net,x,y,w,h,rect in shapes(d,b):
        center=(x,y);ext=(x-w/2,y-h/2,x+w/2,y+h/2)
        inside=contains(center,outer) and not any(l<=x<=u and lo<=y<=hi and contains(center,p)for (l,lo,u,hi),p in cutboxes)
        if net==g:
            termination+=1
            if not inside:
                issues.append('reference:'+tag);missing+=1
            continue
        if net is not None:foreign+=1
        if inside:
            issues.append('short:'+tag);continue
        dist=math.inf
        for (l,lo,u,hi),loop in contourList:
            if max(l-ext[2],lo-ext[3],ext[0]-u,ext[1]-hi)>dist:continue
            for (xx,yy),(uu,vv) in zip(loop,loop[1:]):
                if min(xx,uu)>ext[2]+dist or max(xx,uu)<ext[0]-dist or min(yy,vv)>ext[3]+dist or max(yy,vv)<ext[1]-dist:continue
                value=rs(ext,(xx,yy,uu,vv)) if rect else ps(x,y,xx,yy,uu,vv)-w/2
                if value<dist:dist=value
        gap=dist-r
        if minGap is None or gap<minGap:minGap=gap;worst=tag
        if gap-R.flattenTolerance<d['gap']-P.verifyTolerance:issues.append('clearance:'+tag)
    ratio=measured/(W*H)
    ok=K.Stackup.SolidPlane(measuredRatio=ratio,lowerRatio=P.minimumRatio,wrongConductors=len(issues),
              knownConnections=termination,missedConnections=missing)
    if termination<R.minimumTerminations:issues.append('termination')
    if not ok and not issues:issues.append('coverage')
    return dict(layer=layer,net=g,ratio=round(ratio,8),coreAreaMm2=round(measured,6),edgeMm=round(setback,6),
        apertureMm=round(stroke,6),cutouts=len(cuts),expectedContacts=termination,missed=missing,foreign=foreign,
        keepouts=len(d['keepouts']),minimumGapMm=None if minGap is None else round(minGap,6),nearest=worst,
        extentMm=[round(z,6)for z in (a,t,c,f)],issues=issues,ok=ok and not issues)

def inspect(d,b,*,require=False):
    wanted=reserved(d);actual=b.get('filledPlanes',{})
    pending=bool(wanted and not actual)
    if pending and not require:return dict(state='pending',count=0,requested=len(wanted),measurements=[],issues=[])
    issues=[];measured=[]
    if set(map(str,wanted))!=set(actual):issues.append('layers')
    for layer in wanted:
        item=actual.get(str(layer))
        if item is None:continue
        planes=rings(item)
        q=measure(d,b,layer,planes,R.imageStroke)
        q['boundaryDigest']=hashlib.sha256(json.dumps(item,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        issues.extend(str(layer)+':'+e for e in q['issues']);measured.append(q)
    return dict(state='failed' if issues else 'checked' if wanted else 'not-required',count=len(measured),
                requested=len(wanted),measurements=measured,issues=issues)

def extract(d,board):
    bykey={zone_key(i):str(i) for i in reserved(d)}
    filled={}
    for key,item in board['POURED']:
        what,link=json.loads(key)
        check(what=='POURED'and link in bykey and bykey[link]not in filled,'planeLink','铜皮与参考层身份不一致。')
        filled[bykey[link]]=item
    return filled
