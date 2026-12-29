"""Bind matrix pad centres to the radial escape policy. Millimetre space precedes grid snapping."""
from __future__ import annotations
import math
from .knowledge import K,ensure
from .parts import behavior,actual_pads
from .input import check
from .stackup import ids
M=K.MatrixEscape
F=M.fanout
C=K.PhysicalPolicy.routing
S=K.PhysicalPolicy.mechanical
ensure(F.directRows>=0 and 0<F.pitchRatio<=1 and F.placementTolerance>0,'阵列扇出参数')

def plan(d,placed,pads=None):
    models={p['ref']:behavior(p)for p in d['parts']}
    models={k:v for k,v in models.items()if v and v.get('matrixSide')}
    if not models:return {}
    first=ids(d)[0]
    widths={q['net']:q['mm']for q in d['widths']}
    result={}
    for p in pads if pads is not None else actual_pads(d['parts'],placed):
        m=models.get(p['ref'])
        if not m:continue
        n=m.matrixSide;x,y=p['x'],p['y'];cx,cy,_=placed[p['ref']]
        row,col=divmod(p['pin']-1,n)
        ring=min(row,col,n-1-row,n-1-col)
        if not M.UseBarrel(enabled=F.enabled,occupied=bool(p['net']),ringIndex=ring,copperRows=F.directRows):continue
        offset=M.EscapeOffset(landPitchMm=m.landPitch,spacingRatio=F.pitchRatio)
        check(n%2==0 and C.diagonalAllowed and C.viaAllowed and x!=cx and y!=cy and
              M.BarrelAccess(separationMm=math.hypot(offset,offset),landDiameterMm=m.landDiameter,
                            outsideDiameterMm=C.viaDiameter,minimumGapMm=max(S.viaToPad,C.keepViaPad,d['gap'])),
              'fanout','焊盘到过孔的剩余距离不足，或当前策略不允许此扇出。',[p['key']])
        u=round(x+math.copysign(offset,x-cx),6);v=round(y+math.copysign(offset,y-cy),6)
        net=p['net']
        result[p['key']]=dict(ring=ring,net=net,label=m['contact'+str(p['pin'])].pinLabel,
             via=dict(net=net,x=u,y=v,diameter=C.viaDiameter,drill=C.viaDrill),
             trace=dict(net=net,layer=first,x1=x,y1=y,x2=u,y2=v,width=widths.get(net,d['trace'])))
    return result

def verify(d,b,contacts):
    """Recreate pad-to-via intents and compare against observed copper, not the solver metadata."""
    first=ids(d)[0]
    expected=plan(d,b['placed']);missing=[];mapped={}
    def match(a,b):return abs(a-b)<=F.placementTolerance
    for k,rec in expected.items():
        trace=rec['trace'];via=rec['via'];net=rec['net']
        have=any(t['net']==net and t['layer']==first and match(t['width'],trace['width']) and
             ((match(t['x1'],trace['x1']) and match(t['y1'],trace['y1']) and match(t['x2'],trace['x2']) and match(t['y2'],trace['y2']))or
              (match(t['x2'],trace['x1']) and match(t['y2'],trace['y1']) and match(t['x1'],trace['x2']) and match(t['y1'],trace['y2'])))for t in b['tracks'])
        found=['V'+str(i) for i,v in enumerate(b['vias'],1)if v['net']==net and all(match(v[f],via[f])for f in ('x','y','diameter','drill'))]
        lower=len(found)==1 and (contacts.get(found[0],0)&~1)!=0
        if not M.VerifiedEscape(hasStub=have,hasBarrel=len(found)==1,lowerContact=lower,requireLower=F.requireLowerTrace):
            missing.append(k)
        else:mapped[k]=dict(barrel=found[0],net=net,ring=rec['ring'],label=rec['label'])
    return dict(expected=len(expected),verified=len(mapped),missing=missing,map=mapped)
