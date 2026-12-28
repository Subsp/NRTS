"""Self-contained CAD views. Geometry and labels come from the verified solution.
No third-party scripts, fonts or services are required.
"""
from __future__ import annotations
import math
from html import escape
from .parts import FP,rotate
from .export import write
def f(x):
    return format(float(x),'.6f').rstrip('0').rstrip('.') or '0'
def attr(s):return escape(str(s),quote=True)
def tag(n):return attr(n)
def label(x,y,v,size=9,color='#253e48',anchor='middle',weight=600,extra=''):
    return f'<text x="{f(x)}" y="{f(y)}" text-anchor="{anchor}" fill="{color}" font-weight="{weight}" font-size="{f(size)}" {extra}>{attr(v)}</text>'
def path(points,color,width,extra=''):
    coord=' '.join(f(x)+','+f(y) for x,y in points)
    return f'<polyline points="{coord}" fill="none" stroke="{color}" stroke-linecap="round" stroke-linejoin="round" stroke-width="{f(width)}" {extra}/>'
def rect(x,y,w,h,fill,stroke='none',line=0,radius=0,extra=''):
    return f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}" rx="{f(radius)}" fill="{fill}" stroke="{stroke}" stroke-width="{f(line)}" {extra}/>'
def circle(x,y,r,fill,stroke='none',line=0,extra=''):
    return f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r)}" fill="{fill}" stroke="{stroke}" stroke-width="{f(line)}" {extra}/>'
def svg_start(box,title,typ):
    x,y,w,h=box
    return f'''<svg xmlns="http://www.w3.org/2000/svg" class="drawing {typ}" viewBox="{f(x)} {f(y)} {f(w)} {f(h)}" role="img" aria-label="{attr(title)}" preserveAspectRatio="xMidYMid meet" font-family="Consolas, Microsoft YaHei UI, sans-serif">
<title>{attr(title)}</title>
<style>.drawing text{{user-select:none}}.drawing [data-net],.drawing [data-ref]{{cursor:pointer}}.drawing .quiet{{opacity:.15}}.drawing .chosen .stroke{{stroke:#ca5708}}.drawing .chosen .land{{fill:#ffc600;stroke:#8a4700}}.drawing .isPart .case{{stroke:#b98006;fill:#ffdf67;fill-opacity:.68}}.drawing .isPart .silk{{fill:#a73b00}}.drawing .chosen .netName{{fill:#ab3b00}}.drawing .chosen .pinTag{{stroke:#d49000;fill:#ffebb0}}</style>'''
def board(data):
    d=data['design'];b=data['board'];W=d['width'];H=d['height']
    ratio=max(W/45,H/32);m=max(1.1,ratio*1.5)
    a=[svg_start((-m,-m,W+2*m,H+m*2.7),d['title']+' · 双层布线','pcb')]
    z=a.append
    z('''<defs><pattern id="minorGrid" width="1" height="1" patternUnits="userSpaceOnUse"><circle cx=".5" cy=".5" r=".036" fill="#9bbdb5"/></pattern><pattern id="hold" width=".58" height=".58" patternUnits="userSpaceOnUse" patternTransform="rotate(35)"><rect width=".18" height=".58" fill="#efc95d"/></pattern></defs>''')
    z(rect(.12,.16,W,H,'#d9e3df','none',0,.07))
    z(rect(0,0,W,H,'#e4f0ea','#42685e',.08,.07))
    z(rect(0,0,W,H,'url(#minorGrid)'))
    for k in range(5,int(W),5):
        z(path([(k,0),(k,-.22)],'#6c8581',.045))
        if k%10==0 and k<W-1.5:z(label(k,-.42,k,.55*max(.94,ratio),'#526a67'))
    for k in range(5,int(H),5):
        z(path([(0,H-k),(-.22,H-k)],'#6c8581',.045))
        if k%10==0:z(label(-.33,H-k+.2*ratio,k,.51*max(.94,ratio),'#526a67','end'))
    for q in d['keepouts']:
        x=q['x'];y=H-q['y']-q['height'];w=q['width'];h=q['height']
        z(rect(x,y,w,h,'#fff8db','#bd7c13',.06,0,'stroke-dasharray=".32 .18"'))
        z(rect(x,y,w,h,'url(#hold)'))
        if w>=3:z(label(x+w/2,y+h/2+.28,'禁布',.65,'#694412',extra='paint-order="stroke" stroke="#fff8dc" stroke-width=".24"'))
    for layer,color in [(2,'#487eb6'),(1,'#16836a')]:
        z(f'<g class="layer layer{layer}" opacity="{.82 if layer==2 else .93}">')
        for t in b['tracks']:
            if t['layer']!=layer:continue
            coords=[(t['x1'],H-t['y1']),(t['x2'],H-t['y2'])]
            n=tag(t['net'])
            z(f'<g data-net="{n}" class="track"><title>{n} · {f(t["width"])} mm</title>')
            z(path(coords,color,t['width'],'class="stroke"'))
            z(path(coords,'transparent',max(.42,t['width'])))
            z('</g>')
        z('</g>')
    z('<g class="cases">')
    for p in d['parts']:
        ref=p['ref'];s=data['parts'][ref]
        x,y,r=b['placed'][ref];l,bt,t,h=b['boxes'][ref]
        cw=t-l;ch=h-bt
        z('<g data-ref="'+ref+'"><title>'+attr(ref+' · '+p['name']+' · '+p['value'])+'</title>')
        z(rect(l,H-h,cw,ch,'#f4f8f3','#62857f',.055,.08,'class="case" fill-opacity=".65"'))
        if s['symbol']=='box' and len(p['pins'])>5:
            bw,bh=min(cw,max(3.05,cw*.66)),min(ch,max(3.05,ch*.66))
            if s['footprint'].startswith(('SOIC','SOP','DGS','TSSOP','DCU')):
                bw,bh=(cw-.16,ch*.54) if r%180 else (cw*.54,ch-.16)
            z(rect((l+t-bw)/2,H-(h+bt+bh)/2,bw,bh,'#f9fbf8','#506d68',.07,.12,'class="case"'))
            z(label((l+t)/2,H-(h+bt)/2+.17,s['footprint'][:6],min(.66,bw/4.6),'#304747'))
        z('</g>')
    z('</g><g class="lands">')
    for p in b['pads']:
        x=p['x'];y=H-p['y'];w=p['w'];h=p['h'];r=p['ref']
        n=p['net'];pin=p['pin'];s=data['parts'][r]
        z(f'<g data-net="{tag(n)}" data-ref="{r}" data-pin="{p["key"]}"><title>{r}.{pin} · {attr(s["names"][pin-1])} → {tag(n or "留空")}</title>')
        gold='#e8bf62' if n else '#bbbbb2';edge='#a77b30' if n else '#888b82'
        z(rect(x-w/2,y-h/2,w,h,gold,edge,.038,min(w,h)/2 if p['shape']=='OVAL' else .035,'class="land"'))
        if p['drill']:
            drill=FP[s['footprint']].get('holes',{}).get(str(pin),{})
            dx,dy=(drill['width']*.0254,drill['height']*.0254) if drill else (p['drill'],p['drill'])
            if b['placed'][r][2]%180:dx,dy=dy,dx
            z(rect(x-dx/2,y-dy/2,dx,dy,'white','#af8947',.035,min(dx,dy)/2))
        elif pin==1:
            z(circle(x,y,min(w,h)*.18,'#865619'))
        z('</g>')
    z('</g><g class="holes">')
    for v in b['vias']:
        x=v['x'];y=H-v['y'];z(f'<g data-net="{tag(v["net"])}"><title>{tag(v["net"])} · 过孔</title>')
        z(circle(x,y,v['diameter']/2,'#5f817e','#335b55',.03,'class="land"'))
        z(circle(x,y,v['drill']/2,'#fff'));z('</g>')
    z('</g><g class="numbers">')
    for ref,pos in b['labels'].items():
        x,y=pos
        z(f'<g data-ref="{ref}">')
        z(label(x,H-y-.04,ref,.82 if W>50 else .78,'#142f36','start',700,'stroke-width=".23" stroke="#f5faf6" paint-order="stroke" class="silk"'))
        z('</g>')
    z('</g>')
    dim=H+m*.93
    for x in (0,W):z(path([(x,dim-.26*m),(x,dim+.26*m)],'#58736d',.045))
    z(path([(0,dim),(W*.5-2.1*m,dim)],'#58736d',.045));z(path([(W*.5+2.1*m,dim),(W,dim)],'#58736d',.045))
    z(label(W/2,dim+.18*m,f(W)+' × '+f(H)+' mm',.47*m,'#2b504b'))
    z('</svg>')
    return '\n'.join(a)

def schematic(data):
    d=data['design'];schema=data['schematic'];W=schema['width'];H=schema['height']
    parts={p['ref']:p for p in d['parts']}
    a=[svg_start((0,14,W,H-17),d['title']+' · 引脚连接','schematic')];z=a.append
    z('<defs><pattern id="mesh" width="10" height="10" patternUnits="userSpaceOnUse"><circle cx="5" cy="5" r=".42" fill="#dce5e3"/></pattern></defs>')
    z(rect(3,17,W-6,H-24,'#fff','#bacac6',.65))
    z(rect(4,18,W-8,H-26,'url(#mesh)'))
    z(rect(18,30,3.5,15,'#f3c32f'))
    z(label(28,42,d['title'],10.5,'#1f3037','start',700))
    z(label(W-19,42,str(len(parts))+' 件    /    '+str(len(data['nets']))+' 网    /    '+str(len(schema['pins']))+' 脚',8,'#50635f','end'))
    z(path([(18,55),(W-18,55)],'#c1d2ce',.62))
    rails={q['net'] for q in d['rails'] if q['volts']}
    colors=lambda net:'#587688' if net=='GND' else '#ab551d' if net in rails else '#097665'
    for group in schema.get('groups',[]):
        if len(group['members'])>1:
            gw=group['width']-4
            z(rect(group['x']-gw/2,group['y'],gw,group['height'],'#f4f8f6','#d3e3dc',.68,2))
            z(rect(group['x']-gw/2+5,group['y']+5,8,1.7,'#e8bd31'))
    for w in schema['wires']:
        n=w['net'];color=colors(n);x,y=w['label'];s=w['side']
        z(f'<g data-net="{tag(n)}"><title>{tag(n)} · {attr(" / ".join(w["ends"]))}</title>')
        for stroke in w.get('segments',[w['path']]):z(path(stroke,color,1.25,'class="stroke"'))
        for jx,jy in w.get('junctions',[]):z(circle(jx,jy,2,color))
        if len(w['ends'])==1:
            ex,ey=w['path'][-1];z(circle(ex,ey,1.65,'white',color,.87,'class="pinTag"'))
        z(label(x,y,n,6.2,color,'start' if s==1 else 'end',700,'class="netName" stroke="#fff" stroke-width="1.6" paint-order="stroke"'))
        z('</g>')
    for node in schema['nodes']:
        x,y=node['x'],node['y'];r=node['ref'];h=node['height'];w=node['span'];p=parts[r]
        z(f'<g data-ref="{r}"><title>{r} · {attr(p["name"])}</title>')
        style=node['style']
        if style in ('box','mos','connector'):z(rect(x-w,y-h,w*2,h*2,'#f5f8f7','none',0,0,'class="case"'))
        else:z(rect(x-w-2,y-h,w*2+4,h*2,'white','none',0,0,'class="case"'))
        for seq in node['lines']:z(path([(x+a1,y+b1)for a1,b1 in seq],'#263a42',1.35))
        z(label(x,y-h-16,r,9.4,'#1f3037',extra='class="silk"'))
        z(label(x,y-h-5,p['value'],7.25,'#7e5913'))
        z(label(x,y+h+17,p['name'],min(7.1,144/max(1,len(p['name']))),'#465f68'))
        for pin in node['pins']:
            num=pin['index'];px=x+pin['x'];py=y+pin['y'];side=pin['side'];net=p['pins'][num-1]
            z(f'<g data-net="{tag(net)}" data-ref="{r}" data-pin="{r}.{num}"><title>{r}.{num} · {attr(pin["name"])} → {attr(net or "明确留空")}</title>')
            z(path([(px,py),(px-10*side,py)],'#344a50',1.05))
            if pin['show']:z(label(px-14*side,py+2,pin['name'],6.15,'#273e42','end' if side==1 else 'start',500))
            z(label(px-5.2*side,py-2,num,5.25,'#657475'))
            if net:z(circle(px,py,1.35,colors(net),'none',0,'class="land"'))
            else:
                for k in [-1,1]:z(path([(px-2,py-2*k),(px+2,py+2*k)],'#637dad',1.06))
            z('</g>')
        z('</g>')
    z(path([(18,H-30),(W-18,H-30)],'#c1d2ce',.52))
    z(label(18,H-16,'同名网络相连     ·     叉号为明确留空',6.2,'#607571','start'))
    z(label(W-18,H-16,'NRTS    /    '+data['revision'][:10].upper(),6.2,'#607571','end'))
    z('</svg>')
    return '\n'.join(a)
def attach(data,directory=None):
    if data.get('host') and not data['host']['eligible']:
        from .repair import plan_repair
        hint=plan_repair(data)
        if hint:
            data['repairPlan']={k:v for k,v in hint.items() if k!='source'}
            if directory:write(directory,'repair-plan.json',data['repairPlan'])
    data['sheetSvg']=schematic(data)
    if directory:write(directory,'Schematic.svg',data['sheetSvg'])
    if data.get('board')and data['host']['eligible']:
        data['boardSvg']=board(data)
        if directory:write(directory,'Board.svg',data['boardSvg'])
    return data
