"""Arrange symbols by graph and produce actual electrical paths and named nets.
All native wires have a pin endpoint. Cross-sheet equivalence is by explicit NET attribute.
"""
from __future__ import annotations
import math
from .parts import spec,GRAPHICS
from .knowledge import K,ensure
GRID=K.SchematicStyle.pageStyle.nodeGrid

def symbol(part):
    s=spec(part)
    names=s['names'];style=s['symbol'];n=len(names);g=GRAPHICS[style]
    pins=[];lines=[]
    def pin(i,side,y):
        pins.append(dict(index=i+1,name=names[i],side=side,x=side*(span+GRID),y=y,show=g.showName,
                         id='p'+str(i+1),role=s['roles'][i]))
    if g.styleKind=='vector':
        span,height=g.halfSpan,g.halfHeight
        contacts=g.rows('terminal')
        ensure(len(contacts)==n and all(t.sideCode in (-1,1) for t in contacts),g.path)
        for i,t in enumerate(contacts):pin(i,t.sideCode,t.ordinate)
        lines=[[(v.xValue,v.yValue)for v in l.rows('vertex')]for l in g.rows('stroke')]
        ensure(lines and all(len(row)>1 for row in lines),g.path)
    elif g.styleKind=='singleRow':
        span=g.halfSpan;height=max(g.minHeight,n*GRID+g.clearanceUnits)
        side=-1 if part['edge']==g.reverseEdge else 1
        lines=[[(-span,-height),(span,-height),(span,height),(-span,height),(-span,-height)]]
        a,b,delta=g.markLeft,g.markRight,g.markRadius
        for i in range(n):
            y=(2*i-n+1)*GRID
            pin(i,side,y)
            lines.append([(a,y-delta),(b,y-delta),(b,y+delta),(a,y+delta),(a,y-delta)])
    else:
        ensure(g.styleKind=='splitRow',g.path)
        left=(n+1)//2
        span=math.ceil(max(g.minSpan,min(g.maxSpan,max(map(len,names))*g.nameWidth+g.horizontalPadding))/GRID)*GRID
        height=left*GRID+g.clearanceUnits
        lines=[[(-span,-height),(span,-height),(span,height),(-span,height),(-span,-height)]]
        for i in range(n):
            side=-1 if i<left else 1
            y=((i if side==-1 else n-i-1)*2-left+1)*GRID
            pin(i,side,y)
    return dict(span=span,height=height,pins=pins,lines=lines,style=style)
