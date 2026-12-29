"""Geometry in millimetres. Positive X right, positive Y up, counterclockwise angles.
Neither the prompt nor a design can supply executable library data.
"""
from __future__ import annotations
import math
from pathlib import Path
import re
from collections import defaultdict
from functools import lru_cache

HERE=Path(__file__).resolve().parent
from .knowledge import K,ensure
DEVICE={r.deviceKey:r for r in K.Components.rows('device_')}
ROLES={r.shortCode:r for r in K.ContactRoles.rows('role_')}
ROLE={k:s.roleName for k,s in ROLES.items()}
TECH=K.CircuitPolicy
ENV=TECH.envelope
TEST=K.TestProfiles
MEASURES={r.testKey:r for r in TECH.rows('measurement_')}
SYMBOLS={r.symbolName:r for r in TECH.rows('symbol_')}
GRAPHICS={r.symbolName:r for r in K.SchematicStyle.rows('graphic_')}
ensure(set(GRAPHICS)==set(SYMBOLS),'原理图符号未覆盖器件模型')
BUS_MODES={int(r.clockRate):r for r in TEST.rows()if 'clockRate'in r.data}


def convert_geometry(pkg):
    """Enumerate each declared bank in row-major order. All distances are in mm."""
    pads = []
    centers = set()
    x, y = pkg.outlineWidth / 2, pkg.outlineHeight / 2
    ensure(min(x, y) > 0, pkg.path)
    for b in pkg.rows('bank'):
        ensure(type(b.across) is int and type(b.down) is int and
               1 <= b.across <= 256 and 1 <= b.down <= 256 and
               len(pads) + b.across * b.down <= 4096, b.path)
        w, h, drill = b.padWidth, b.padHeight, b.drillSize
        ensure(0 <= drill < min(w, h) and b.padShape in ('RECT', 'OVAL'), b.path)
        for row in range(b.down):
            for col in range(b.across):
                cx = round(b.originX + col * b.incrementX, 6)
                cy = round(b.originY + row * b.incrementY, 6)
                ensure((cx, cy) not in centers, b.path + ' 重复焊盘')
                centers.add((cx, cy))
                pads.append([len(pads) + 1, cx, cy, w, h, drill, b.padShape])
    ensure(pads, pkg.path)
    return dict(pads=pads, body=[[-x, -y, x, -y], [x, -y, x, y],
                                [x, y, -x, y], [-x, y, -x, -y]])


FP={p.landPattern:convert_geometry(p)for p in K.PackageGeometry.rows('pattern')}
ensure(len(FP)==len(K.PackageGeometry.rows()) and len(DEVICE)==len(K.Components.rows()),'重复封装或器件名')
for items,records in ((ROLES,K.ContactRoles.rows()),(MEASURES,TECH.rows('measurement_')),(SYMBOLS,TECH.rows('symbol_')),
                       (GRAPHICS,K.SchematicStyle.rows('graphic_')),(BUS_MODES,[r for r in TEST.rows()if 'clockRate'in r.data])):
    ensure(len(items)==len(records),'重复的模型索引')
def definition(d):
    contacts=d.rows('contact')
    ensure(len(contacts)==len(FP[d.landPattern]['pads']) and
       all(c.pinNumber==i and c.roleCode in ROLE for i,c in enumerate(contacts,1)),d.deviceKey+' pin map')
    if d.get('matrixSide'):
        n=d.matrixSide;lands=FP[d.landPattern]['pads']
        ensure(len(lands)==n*n and len(set(c.pinLabel for c in contacts))==len(lands),d.path+' 方阵引脚表')
        for i,row in enumerate(lands):
            a,b=divmod(i,n)
            ensure(row[4]==row[3]==d.landDiameter and row[5]==0 and row[6]=='OVAL'and
               math.isclose(row[1],(b-(n-1)/2)*d.landPitch,abs_tol=1e-7)and
               math.isclose(row[2],((n-1)/2-a)*d.landPitch,abs_tol=1e-7),d.path+' 方阵落点 '+str(i+1))
    roles=''.join(c.roleCode for c in contacts)
    ensure(d.symbolKind in SYMBOLS,d.deviceKey+' symbol')
    if d.get('profileKey'):ensure(d.profileKey in TEST.data,d.deviceKey+' profile')
    if d.get('protocolKey'):
        ensure(TEST[d.protocolKey].clockRate in BUS_MODES and d.defaultLoad>0,d.deviceKey+' serial')
    if d.get('profileKey') and TEST[d.profileKey].get('topologyKey'):
        ensure(TEST[d.profileKey].topologyKey in K.BehaviorNetwork.data,d.deviceKey+' 拓扑')
    if d.behavior in ('booleanGate','linearStage','switchCompare'):
        groups=d.rows('gate') or d.rows('stage')
        ensure(groups and all(1<=i<=len(contacts)for g in groups for i in g.data.values()),d.deviceKey+' stages')
    if ENV.rolePower in roles:ensure(0<d.lowSupply<=d.highSupply,d.deviceKey+' supply')
    return dict(footprint=d.landPattern,prefix=d.designator,names=[c.pinLabel for c in contacts],
        roles=roles,symbol=d.symbolKind,rating=[d.lowSupply,d.highSupply] if d.get('lowSupply')is not None else None,
        desc=d.useNote)
LIB={k:definition(v)for k,v in DEVICE.items()}
def behavior(p):
    return DEVICE.get(p['kind'])
def family(p):
    return behavior(p).behavior if behavior(p) else None
def descriptors(p):
    return SYMBOLS[spec(p)['symbol']]
def is_bus(p):return bool(behavior(p) and behavior(p).get('protocolKey'))
def profile(p):return TEST[behavior(p).profileKey]
def default_bus(p):
    d=behavior(p)
    return dict(ref=p['ref'],hertz=int(TEST[d.protocolKey].clockRate),loadPf=round(d.defaultLoad*1e12,9))
def address(p):
    d=behavior(p)
    if d.get('fixedAddress')is not None:return d.fixedAddress
    choices={p['pins'][r.strapPin-1]:r.sevenBitAddress for r in d.rows('choice')}
    return choices.get(p['pins'][d.addressPin-1])
def design_defaults():
    from .stackup import choices,DEFAULT
    d=TECH.defaults
    return dict(stack=DEFAULT,stacks=choices(),boardWidthMm=d.initialWidth,boardHeightMm=d.initialHeight,
        trackMm=d.initialTrace,gapMm=d.initialGap,minTraceMm=ENV.minTrace,minGapMm=ENV.minClearance,
        minParts=ENV.minParts,maxParts=ENV.maxParts,maxRailV=ENV.highRail,reference=ENV.referenceNet,
        maxNetLength=ENV.maxNetName,bypassNF=round(d.typicalBypass*1e9,7),hertz=sorted(BUS_MODES),
        loadPf=[ENV.minLoadPf,ENV.maxLoadPf])
def catalog():
    return {k:dict(prefix=v['prefix'],package=v['footprint'],use=v['desc'],
                   pins=['%s/%s'%(a,ROLE[r]) for a,r in zip(v['names'],v['roles'])],volts=v['rating'],
                   **(dict(testBus={k1:y for k1,y in default_bus(dict(kind=k,ref='')).items() if k1!='ref'}) if DEVICE[k].get('protocolKey')else {}))
            for k,v in LIB.items()}
def spec(p):return LIB[p['kind']]
def fp(p):return FP[spec(p)['footprint']]

def rotate(x,y,r):
    if r==0:return x,y
    if r==90:return -y,x
    if r==180:return -x,-y
    if r==270:return y,-x
    raise ValueError('rotation')
@lru_cache(None)
def geometry(name,r):
    f=FP[name]
    pads=[];xs=[];ys=[]
    for index,x,y,w,h,hole,shape in f['pads']:
        x,y=rotate(x,y,r)
        if r%180:w,h=h,w
        pads.append((index,x,y,w,h,hole,shape))
        xs.extend([x-w/2,x+w/2]);ys.extend([y-h/2,y+h/2])
    for a,b,c,d in f['body']:
        for u,v in ((a,b),(c,d)):
            x,y=rotate(u,v,r)
            xs.append(x);ys.append(y)
    return (min(xs),min(ys),max(xs),max(ys)),tuple(pads)
def bounds(part,placed):
    x,y,r=placed
    a,b,c,d=geometry(spec(part)['footprint'],r)[0]
    return tuple(round(t,6) for t in (x+a,y+b,x+c,y+d))
def actual_pads(parts,locations):
    out=[]
    for p in parts:
        ref=p['ref'];x,y,r=locations[ref]
        for i,a,b,w,h,hole,shape in geometry(spec(p)['footprint'],r)[1]:
            out.append(dict(ref=ref,pin=i,x=round(x+a,6),y=round(y+b,6),w=w,h=h,drill=hole,
                            shape=shape,net=p['pins'][i-1],key=f'{ref}.{i}'))
    return out
def networks(parts):
    nets=defaultdict(list)
    for p in parts:
        for i,net in enumerate(p['pins'],1):
            if net:nets[net].append(f"{p['ref']}.{i}")
    return {k:sorted(v) for k,v in sorted(nets.items())}
