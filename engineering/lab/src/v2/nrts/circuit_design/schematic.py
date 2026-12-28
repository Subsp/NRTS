"""Arrange symbols by graph and produce actual electrical paths and named nets.
All native wires have a pin endpoint. Cross-sheet equivalence is by explicit NET attribute.
"""
from __future__ import annotations
import math
from .parts import spec

def symbol(part):
    s=spec(part)
    names=s['names'];style=s['symbol'];n=len(names)
    pins=[];lines=[];height=12;span=20
    def pin(i,side,y,show=True):
        pins.append(dict(index=i+1,name=names[i],side=side,x=side*(span+10),y=y,show=show,
                         id='p'+str(i+1),role=s['roles'][i]))
    if style in ('resistor','capacitor','diode','led','inductor'):
        pin(0,-1,0,False);pin(1,1,0,False)
        if style=='resistor':
            lines=[[(-20,0),(-16,0),(-16,-5),(16,-5),(16,5),(-16,5),(-16,0)],[(16,0),(20,0)]]
        elif style=='capacitor':
            lines=[[(-20,0),(-4,0)],[(-4,-10),(-4,10)],[(4,-10),(4,10)],[(4,0),(20,0)]]
        elif style=='inductor':
            lines=[[(-20,0)]+[(x,round(-8*abs(math.sin(math.pi*(x+20)/10)),2))for x in range(-19,21)]]
        else:
            lines=[[(-20,0),(-9,0)],[(-9,-9),(-9,9)],[(-9,0),(9,-9),(9,9),(-9,0)],[(9,0),(20,0)]]
            if style=='led':

                for a in (-6,1):
                    lines += [[(a,7),(a+6,13),(a+3,13)],[(a+6,13),(a+6,10)]]
    elif style=='connector':
        span=10;height=max(14,n*10+2)
        side=-1 if part['edge']=='right' else 1
        lines=[[(-span,-height),(span,-height),(span,height),(-span,height),(-span,-height)]]
        for i in range(n):
            y=(2*i-n+1)*10
            pin(i,side,y,False)
            lines.append([(-4,y-3),(3,y-3),(3,y+3),(-4,y+3),(-4,y-3)])
    else:
        left=(n+1)//2
        span=math.ceil(max(38,min(89,max(map(len,names))*5+12))/10)*10
        height=left*10+3
        lines=[[(-span,-height),(span,-height),(span,height),(-span,height),(-span,-height)]]
        for i in range(n):
            side=-1 if i<left else 1
            y=((i if side==-1 else n-i-1)*2-left+1)*10
            pin(i,side,y)
    return dict(span=span,height=height,pins=pins,lines=lines,style=style)
