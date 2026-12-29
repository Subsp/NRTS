"""Recover a constructive component-side path to a distinct local bypass capacitor.
Only segments joined on their centrelines (including tees) or ending inside the
target land are credited. This deliberately under-approximates accessible copper.
"""
from collections import defaultdict
import math,heapq
from .parts import ENV,spec,descriptors,is_bus,profile
from .input import amount
from .knowledge import K
from .stackup import ids
P=K.PhysicalPolicy
L=P.localPower

def path_graph(tracks,pads):
    edges=defaultdict(list)
    def add(a,b,d):
        if a==b:return
        edges[a].append((b,d));edges[b].append((a,d))
    segments=[((t['x1'],t['y1']),(t['x2'],t['y2'])) for t in tracks]
    # Split collinear joins and tees. Do not rely on solver node IDs.
    vertices=set(q for t in segments for q in t)
    for a,b in segments:
        x,y=a;u,v=b;dx=u-x;dy=v-y;s=dx*dx+dy*dy
        if not s:continue
        points={a,b}
        for p,q in vertices:
            if min(x,u)<=p<=max(x,u) and min(y,v)<=q<=max(y,v) and abs((p-x)*dy-(q-y)*dx)<1e-10:
                points.add((p,q))
        for pad in pads:
            px,py=pad['x'],pad['y']
            k=min(1,max(0,((px-x)*dx+(py-y)*dy)/s))
            loc=(round(x+k*dx,9),round(y+k*dy,9))
            if pad['shape']=='RECT':
                meets=abs(px-loc[0])<=pad['w']/2 and abs(py-loc[1])<=pad['h']/2
            else:meets=math.dist(loc,(px,py))<=pad['w']/2
            if meets:
                points.add(loc);add(pad['key'],loc,math.dist(loc,(px,py)))
        points=sorted(points)
        for a0,b0 in zip(points,points[1:]):add(a0,b0,math.dist(a0,b0))
    return edges

def shortest(edges,start):
    work=[(0,0,start)];dist={start:0};counter=0
    while work:
        length,_,key=heapq.heappop(work)
        if dist[key]!=length:continue
        for child,edge in edges.get(key,()):
            cost=length+edge
            if cost>=dist.get(child,math.inf):continue
            dist[child]=cost;counter+=1;heapq.heappush(work,(cost,counter,child))
    return dist

def inspect_power(d,b,pads):
    domains=defaultdict(list);decouplers=defaultdict(dict)
    result=dict(expected=0,verified=0,missing=[],matches=[],maxMm=L.maximumPath,scope=L.scopeText)
    if 'origin'in d:return result
    for p in d['parts']:
        pins=p['pins'];roles=spec(p)['roles'];ref=p['ref']
        if is_bus(p) and profile(p).get('powerPathCheck'):
            i=roles.index(ENV.rolePower);j=roles.index(ENV.roleReturn)
            domains[pins[i],pins[j]].append(ref+'.'+str(i+1))
        if descriptors(p).isDecoupling and len(pins)==2:
            for i in range(2):
                decouplers[pins[i],pins[1-i]][ref+'.'+str(i+1)]=amount(p['value'],spec(p)['symbol'])
    by_key={p['key']:p for p in pads}
    for key,devices in domains.items():
        if not P.PowerScope(peerCount=len(devices),minimumPeers=L.minConverters):continue
        net,ground=key
        caps=decouplers[key]
        result['expected']+=len(devices)
        surface=ids(d)[0]
        graph=path_graph([t for t in b['tracks'] if t['layer']==surface and t['net']==net],
                         [by_key[k] for k in devices+list(caps)])
        choices={}
        for pin in devices:
            distances=shortest(graph,pin)
            choices[pin]=sorted((distances[c],c)for c in caps if c in distances and P.BypassPath(
                farads=caps[c],lowCapacitance=ENV.minDecoupling,highCapacitance=ENV.maxDecoupling,
                pathMm=distances[c],allowedMm=L.maximumPath))
        assigned={}
        def link(pin,seen):
            for length,cap in choices[pin]:
                if cap in seen:continue
                seen.add(cap)
                if cap not in assigned or link(assigned[cap][0],seen):
                    assigned[cap]=(pin,length)
                    return True
            return False
        for pin in devices:
            if not link(pin,set()):result['missing'].append(pin)
        for cap,(pin,length) in sorted(assigned.items()):
            result['verified']+=1
            result['matches'].append(dict(pin=pin,bypass=cap,rail=net,reference=ground,layer=surface,
                                          farads=caps[cap],pathMm=round(length,7)))
    return result
