"""Geometry in millimetres. Positive X right, positive Y up, counterclockwise angles.
Neither the prompt nor a design can supply executable library data.
"""
from __future__ import annotations
import math
import json
from pathlib import Path
import re
from collections import defaultdict
from functools import lru_cache

HERE=Path(__file__).resolve().parent
BASE=json.loads((HERE/'layers.json').read_text(encoding='utf-8'))
FP=BASE['footprints']

def outline(x,y):
    return [[-x,-y,x,-y],[x,-y,x,y],[x,y,-x,y],[-x,y,-x,-y]]

# Derive the shorter pin rows from the 1.27 mm lead spacing in the archived SOP16.
for n in (8,14):
    rows=[]
    for index in range(1,n+1):
        left=index<=n//2
        slot=index-1 if left else n-index
        rows.append([index, -2.85 if left else 2.85,round((n/4-.5-slot)*1.27,5),1.65,.65,0,'RECT'])
    FP['SOIC'+str(n)]=dict(pads=rows,body=outline(3.75,n*.3175+.05))
for n in (1,6,7,8,9,10,12,16):
    FP[f'HDR2.54_{n}']=dict(pads=[[i+1,round((i-(n-1)/2)*2.54,5),0,1.68,1.68,1.0,
                              'OVAL' if i else 'RECT'] for i in range(n)],body=outline(n*1.27,1.275))
FP['0603']=dict(pads=[[i+1,(-.8,.8)[i],0,.85,.95,0,'RECT']for i in range(2)],body=outline(1.275,.56))
FP['DGS10']=dict(pads=[[i+1,-2.2 if i<5 else 2.2, (2-i)*.5 if i<5 else (i-7)*.5,
                           1.45,.30,0,'RECT'] for i in range(10)],body=outline(3,1.55))
LIB={}
def define(kind,prefix,footprint,pins,roles,symbol='box',rating=None,desc=''):
    names=pins.split() if isinstance(pins,str) else pins
    if len(names)!=len(FP[footprint]['pads']) or len(roles)!=len(names):
        raise ValueError('library count '+kind)
    LIB[kind]=dict(footprint=footprint,prefix=prefix,names=names,roles=roles,symbol=symbol,
                   rating=rating,desc=desc)
for size in ['0805','0603','1206']:
    for kind,symbol,desc in [('R','resistor','电阻，值为欧姆'),('C','capacitor','无极性电容，值为法拉'),
                              ('L','inductor','电感，值为亨利'),('LED','led','指示灯，1 阴极 2 阳极')]:
        define(kind+size,'D' if kind=='LED' else kind,size,'K A' if kind=='LED' else '1 2','pp',symbol,None,desc)
for n in (1,2,3,4,5,6,7,8,9,10,12,16):
    define(f'J{n}','J',f'HDR2.54_{n}',list(map(str,range(1,n+1))),'t'*n,'connector',None,'单排接口，2.54 毫米')
for n in (2,4):
    define(f'TERM{n}','J',f'TERM5.08_{n}',list(map(str,range(1,n+1))),'t'*n,'connector',None,'接线端子，5.08 毫米')
define('TP','TP','HDR2.54_1','1','t','connector',None,'单针测试点')
define('D0805','D','0805','K A','pp','diode',None,'二极管，须匹配焊盘')
define('SMB','D','SMB','K A','pp','diode',None,'二极管')
define('AO3400A','Q','SOT23','G S D','ipp','mos',None,'N 沟道开关')
define('SN74HC00','U','SOIC14','1A 1B 1Y 2A 2B 2Y GND 3Y 3A 3B 4Y 4A 4B VCC','iioiiogoiioiiv','box',[2,6],'四组二输入与非门')
define('SN74HC14','U','SOIC14','1A 1Y 2A 2Y 3A 3Y GND 4Y 4A 5Y 5A 6Y 6A VCC','ioioiogoioioiv','box',[2,6],'六路施密特反相器')
define('TLV9002','U','SOIC8','OUTA INA- INA+ V- INB+ INB- OUTB V+','oiigiiov','box',[1.8,5.5],'双运算放大器')
define('LM393B','U','SOIC8','OUTA INA- INA+ GND INB+ INB- OUTB VCC','diigiidv','box',[2,36],'双比较器，集电极开路')
define('LMV358','U','SOIC8','OUTA INA- INA+ GND INB+ INB- OUTB VCC','oiigiiov','box',[2.7,5.5],'双运算放大器，适合低压信号调理，注意输入共模和输出摆幅')
define('AS5600','U','SOIC8','VDD5V VDD3V3 OUT GND PGO SDA SCL DIR','vvogu bb i'.replace(' ',''),'box',[3,3.6],
       '磁式角度传感器。仅支持 3.3 伏读角模式，两个供电脚都接 3.3 伏，PGO 内置上拉可悬空，SDA 和 SCL 分别外接上拉，DIR 电平固定，传感器中心对准轴心。')
define('ADS1015','U','DGS10','ADDR ALERT_RDY GND AIN0 AIN1 AIN2 AIN3 VDD SDA SCL','idgiiiivbb','box',[2,5.5],
       '四路模拟采集，ADDR 指定地址，ALERT_RDY 闲置可空，SDA 和 SCL 各自需要上拉。外部控制器配置工作范围和采样率。')
ROLE={'p':'passive','t':'terminal','i':'input','o':'output','d':'openDrain','g':'return','v':'supply','x':'unclassified',
      'b':'externalBusPullup','u':'optionalInternalPullup'}

def catalog():
    return {k:dict(prefix=v['prefix'],package=v['footprint'],use=v['desc'],
                   pins=['%s/%s'%(a,ROLE[r]) for a,r in zip(v['names'],v['roles'])],volts=v['rating'])
            for k,v in LIB.items()}
def spec(p):
    if p['kind'].startswith('ORIG_'):
        s=p['source']
        return dict(footprint=s['footprint'],prefix=re.sub(r'[0-9]+$','',p['ref']),names=s['labels'],
                    roles='x'*len(s['labels']),symbol=s['symbol'],rating=None,desc='原件重建')
    return LIB[p['kind']]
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
