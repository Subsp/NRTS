"""Build named subcircuits from shared nets. Layout uses stable input order for channel
ties only. Component pin numbers and terminal membership never change when a symbol flips."""
from collections import Counter,defaultdict
from itertools import groupby
import math,re
from .parts import spec,networks,GRAPHICS,ENV
from .knowledge import K,ensure
S=K.SchematicStyle.pageStyle
T=K.SchematicStyle.gridTuning
G=S.nodeGrid
PRIORITY={r.edgeName:r.rankOrder for r in K.SchematicStyle.placementRank.rows('pref')}
ensure(G>0 and S.minBank>=2 and min(S.maxSignalBank,S.maxSupplyBank)>=S.minBank,'原理图网格或分组数')
from .schematic import symbol

def blocks(design):
    parts=design['parts'];prio={p['ref']:n for n,p in enumerate(parts)}
    sensitive={net for p in parts for net,role in zip(p['pins'],spec(p)['roles'])if role==ENV.roleInput}
    power={ENV.referenceNet,*[k['net']for k in design['rails']]}
    if 'origin'in design:power.update(n for n,v in networks(parts).items() if len(v)>S.largeRailAfter)
    banks={};others=[]
    for p in parts:
        if GRAPHICS[spec(p)['symbol']].passiveBank and len(p['pins'])==2 and all(p['pins']):
            banks[p['ref']]=p
        else:others.append(p)
    panels=[]
    while banks:
        on=defaultdict(list)
        for k,p in banks.items():
            for net in set(p['pins'])-power:on[net].append(k)
        if not on:break
        # Prefer bus branches linked by a signal, then use the original pin order.
        net,keys=min(on.items(),key=lambda q:(-len(q[1]),q[0] not in sensitive,-sum(bool(set(banks[k]['pins'])&power)for k in q[1]),
                              prio[q[1][0]],q[0]))
        if len(keys)<S.minBank:break
        g=[banks.pop(k)for k in keys[:S.maxSignalBank]]
        g.sort(key=lambda p:(bool(set(p['pins'])&power),next((n for n in p['pins'] if n!=net),''),prio[p['ref']]))
        panels.append((net,g))
    panels.sort(key=lambda x:(-len(x[1]),min(prio[p['ref']]for p in x[1])))
    per_rail=defaultdict(list)
    for p in banks.values():
        if set(p['pins'])<=power:per_rail[tuple(sorted(p['pins']))].append(p)
    for key,group in per_rail.items():
        while len(group)>=S.minBank:
            items=group[:min(S.maxSupplyBank,len(group))];group=group[len(items):]
            panels.append((ENV.referenceNet if ENV.referenceNet in key else key[0],items))
            for p in items:banks.pop(p['ref'])
    panels.extend(('',[p]) for p in banks.values())
    # Rows of equal function. Edge preference affects interface order, not pin identity.
    def rank(p):
        return PRIORITY[p['edge']]
    others=sorted(others,key=lambda p:(rank(p),prio[p['ref']]))
    return [('',[p])for p in others],panels,power

def plan(d):
    active,passives,power=blocks(d);count=len(d['parts'])
    symbols={p['ref']:symbol(p)for p in d['parts']}
    order={p['ref']:i for i,p in enumerate(d['parts'])}
    def tile(group):
        net,parts=group
        items=[];height=0;ext=S.initialExtent
        for p in parts:
            s=symbols[p['ref']];height+=s['height']*2+S.verticalGap
            ext=max(ext,s['span']+S.terminalMargin+math.ceil(max(map(len,p['pins']))*S.pinTextChar),
                    min(S.maxNameExtent,math.ceil(sum(S.latinWidth if ord(c)<128 else S.cjkWidth for c in p['name'])/2+S.labelMargin)))
            # Keep the common node to the right and use the numeric pin at that location.
            if net and p['pins'][0]==net:
                for pin in s['pins']:pin['x']*=-1;pin['side']*=-1
                s['lines']=[[(-x,y)for x,y in row]for row in s['lines']]
            items.append(p)
        return dict(net=net,parts=items,height=height,w=2*G*math.ceil((ext+S.unitClearance)/G))
    devices=[tile(v)for v in active]
    analog=[tile(v)for v in passives]
    n=len(devices)+len(analog)
    cols=max(S.minColumns,min(S.maxColumns,round(math.sqrt(S.aspectTarget*n))))
    for r in T.rows('order'):
        if r.firstCount<=n<=r.lastCount and (r.fixedDevices==0 or len(devices)==r.fixedDevices):
            cols=min(n,r.columnCount)
    rows=[]
    if n<=S.singleRowThrough:
        pivot=1 if len(devices)>=2 else len(devices)
        rows=[devices[:pivot]+analog+devices[pivot:]]
    else:
        def chunks(ts,limit):
            if not ts:return []
            blocks=math.ceil(len(ts)/limit);out=[]
            for i in range(blocks):
                k=math.ceil(len(ts)/(blocks-i));out.append(ts[:k]);ts=ts[k:]
            return out
        if len(devices)>=2:
            rows.extend(chunks(devices,max(cols, min(T.maxActiveBlock,len(devices)))))
            if len(rows[-1])<cols and analog and len(analog)%cols:
                # Singletons may sit next to the devices. Keep repeated branches together.
                while len(rows[-1])<cols and analog and not analog[-1]['net'] and len(analog)%cols:
                    rows[-1].insert(len(rows[-1])-1,analog.pop())
        else:analog=devices+analog
        many=[x for x in analog if len(x['parts'])>=2]
        one=[x for x in analog if len(x['parts'])==1]
        if len(many)>=cols or len(many)==cols-1 and len(one)>=cols:
            rows+=chunks(many,cols)+chunks(one,cols)
        else:rows+=chunks(analog,cols)
    W=max(S.minimumCanvas,max(sum(q['w']for q in row) for row in rows)+2*G)
    nodes=[];pins=[];groups=[];y0=S.headingDepth
    for ri,row in enumerate(rows):
        H=math.ceil(max(t['height'] for t in row)/G)*G+G
        extra=(W-2*G-sum(t['w'] for t in row))/len(row)
        cursor=G
        for ci,q in enumerate(row):
            cell=q['w']+extra
            x=round((cursor+cell/2)/G)*G;cursor+=cell
            origin=y0+round((H-q['height'])/(2*G))*G;grp=len(groups)
            group=dict(x=x,y=y0+S.groupOffset,width=cell-G,height=H-2*S.boxPadding,name=q['net'],members=[])
            for p in q['parts']:
                ref=p['ref'];s=symbols[ref]
                y=round((origin+S.anchorInset+s['height'])/G)*G
                origin+=s['height']*2+S.verticalGap
                nodes.append(dict(ref=ref,x=x,y=y,col=ci,row=ri,group=grp,**s))
                group['members'].append(ref)
                for pin in s['pins']:
                    k=pin['index'];net=p['pins'][k-1]
                    pins.append({**pin,'ref':ref,'key':f'{ref}.{k}','net':net,'x':x+pin['x'],'y':y+pin['y'],
                               'col':ci,'row':ri,'group':grp})
            groups.append(group)
        y0+=H+S.groupGap
    H=y0+S.footerDepth
    wires=[];joined=set()
    def add(terms,strokes,points=()):
        q=terms[0];net=q['net'];k=q['side']
        assert all(p['net']==net and p['key']not in joined for p in terms)
        joined.update(v['key']for v in terms)
        wires.append(dict(net=net,ends=[v['key'] for v in terms],side=k,
                      path=strokes[0],segments=strokes,junctions=list(points),label=[q['x']+S.labelOffsetX*k,q['y']-S.labelOffsetY]))
    def need(net):return max(S.minLabelLeader,G*math.ceil((len(net)*S.netTextChar+S.leadSpacing)/G))
    for g,group in enumerate(groups):
        # Keep direct branches on the drawing grid.
        pts=[p for p in pins if p['group']==g]
        for side in (-1,1):
            edge=sorted([p for p in pts if p['side']==side],key=lambda p:p['y'])
            for n,seq in groupby(edge,key=lambda p:p['net']):
                ends=list(seq)
                if not n or len(ends)<2:continue
                x=ends[0]['x']+need(n)*side
                if not all(p['x']==ends[0]['x']for p in ends):continue
                links=[[(p['x'],p['y']),(x,p['y'])]for p in ends]
                links+=[[(x,a['y']),(x,b['y'])]for a,b in zip(ends,ends[1:])]
                add(ends,links,[(x,p['y']) for p in ends[1:-1]])
    occupied=defaultdict(list)
    for a in sorted(pins,key=lambda q:q['y']):
        if not a['net'] or a['side']<0 or a['key']in joined:continue
        choices=[p for p in pins if p['net']==a['net']and p['key']not in joined and p['side']==-1
                 and p['col']==a['col']+1 and p['row']==a['row']]
        if not choices:continue
        b=min(choices,key=lambda p:abs(p['y']-a['y']))
        bottom,top=sorted([a['y'],b['y']]);channel=(a['row'],a['col'])
        if top-bottom>S.linkHeight or any(not (top+G<x or bottom-G>y)for x,y in occupied[channel]):continue
        bend=round((groups[a['group']]['x']+(groups[a['group']]['width']+G)/2)/G)*G
        if bend-a['x']<need(a['net']) or b['x']-bend<S.cornerExit:continue
        occupied[channel].append((bottom,top))
        path=[(a['x'],a['y'])]
        if bottom!=top:path.extend([(bend,a['y']),(bend,b['y'])])
        path.append((b['x'],b['y']))
        add([a,b],[path])
    # Terminate a facing pin directly on an adjacent shared spine when possible.
    by_pin={q['key']:q for q in pins}
    for wire in wires:
        first=by_pin[wire['ends'][0]]
        if len(wire['segments'])<3:continue
        step=first['side']
        for q in pins:
            if q['key']in joined or q['net']!=wire['net'] or q['side']!=-step:continue
            if q['row']!=first['row'] or q['col']!=first['col']+step:continue
            y=q['y']
            for j,seg in enumerate(wire['segments']):
                if len(seg)!=2:continue
                (x,u),(other,v)=seg
                if x!=other or not u<y<v:continue
                channel=(q['row'],min(q['col'],first['col']))
                if any(lo-G/2<y<hi+G/2 for lo,hi in occupied[channel]):continue
                if (q['x']-x)*step<G:continue
                wire['segments'][j]=[(x,u),(x,y)]
                wire['segments'].extend([[(x,y),(x,v)],[(x,y),(q['x'],y)]])
                joined.add(q['key']);wire['ends'].append(q['key'])
                wire['junctions'].append((x,y));occupied[channel].append((y,y))
                break
    for pin in pins:
        if pin['key']in joined or not pin['net']:continue
        x,y,k=pin['x'],pin['y'],pin['side']
        add([pin],[[(x,y),(x+need(pin['net'])*k,y)]])
    if joined!={p['key']for p in pins if p['net']}or len(nodes)!=count:raise ValueError('incomplete schematic')
    # A named stub and a joined wire use the same pin-coverage requirement. Independent
    # grid tracing catches unintended junctions before the native editor opens the file.
    occupied={(q['x'],q['y']):q['net']for q in pins}
    if len(occupied)!=len(pins):raise ValueError('coincident pins')
    for wire in wires:
        for seg in wire['segments']:
            for (x,y),(a,b) in zip(seg,seg[1:]):
                if x!=a and y!=b:raise ValueError('non-orthogonal symbol wire')
                for u in range(min(a,x),max(a,x)+1,G):
                    for v in range(min(b,y),max(b,y)+1,G):
                        if occupied.setdefault((u,v),wire['net'])!=wire['net']:raise ValueError('ambiguous junction')
    return dict(nodes=nodes,pins=pins,wires=wires,width=W,height=H,groups=groups,nc=[p['key']for p in pins if not p['net']])
