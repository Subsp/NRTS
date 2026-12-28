"""Validate generated proposals and explicit local edits. No executable inputs."""
from __future__ import annotations
import json, math, re
from collections import defaultdict
from .parts import LIB,FP,spec,networks
from .archive import uid

class Halt(ValueError):
    def __init__(self,code,message,details=None):
        self.code=code;self.message=message;self.details=details or []
        super().__init__(code+' · '+message)
    def public(self):return dict(code=self.code,message=self.message,details=self.details)
def check(test,code,message,details=None):
    if not test:raise Halt(code,message,details)
def text(x,n,empty=False):
    check(type(x)==str and (x.strip() or empty) and len(x)<=n and x==x.strip()
          and not any(ord(c)<32 or 127<=ord(c)<160 or c in '\u2028\u2029\u202e' for c in x)
          and not any(c in x for c in ('||','={','\x00')),'text','文本存在空值、控制字符或过长。')
    return x
def unique_json(raw):
    def pairs(vals):
        d={}
        for k,v in vals:
            check(k not in d,'duplicate','同一个对象内的字段不能重复。');d[k]=v
        return d
    def bad(_):raise Halt('finite','数值必须为有限实数。')
    check(isinstance(raw,(bytes,str)) and len(raw)<=1024*512,'size','输入不能超过 512 千字节。')
    try:return json.loads(raw,object_pairs_hook=pairs,parse_constant=bad)
    except (json.JSONDecodeError,RecursionError,UnicodeError):raise Halt('json','无法读取设计文件，请核对格式。')from None
def num(x,lo,hi,what):
    check(type(x)in (int,float) and lo<=x<=hi and math.isfinite(x),'range',f'{what} 要求在 {lo} 到 {hi} 之间。')
    return x
def exact(x,required,optional=()):
    check(type(x)is dict and set(required)<=x.keys() and not (x.keys()-set(required)-set(optional)),
        'structure','字段不全或出现未定义字段。',sorted(set(required)^x.keys())[:12] if isinstance(x,dict) else [])
def arr(x,lo,hi,name):
    check(isinstance(x,list) and lo<=len(x)<=hi,'length',f'{name}的数量应为 {lo} 到 {hi}。')
    return x
def netname(x):
    check(isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_]{0,22}',x),
          'net','网络名限 23 个英文字母、数字或下划线，开头为字母或数字。')
    return x
def amount(value,style):
    t=value.replace('μ','u').replace('µ','u').replace('Ω','').strip()
    if not t:return None
    t=re.sub(r'^([.\d]+)\s+(?=[pnumkKMG]?(?:Ω|[FH]|[Oo]hms?)$)',r'\1',t)
    if not t.isascii() or any(k.isspace() for k in t):return None
    if t.endswith('H') and style!='inductor' or t.endswith('F') and style!='capacitor':return None
    t=re.sub(r'(?<=\d)([RrkmKMGunp])(\d+)$',r'.\2\1',t)
    t=re.sub('(?i:ohms?)$','',t)
    t=re.sub('[FH]$','',t)
    m=re.fullmatch(r'(\d+(?:[.]\d+)?|[.]\d+)(meg|[RrTGMKkmunp]?)',t)
    if not m:return None
    return float(m[1])*{'':1,'R':1,'r':1,'T':1e12,'G':1e9,'M':1e6,'meg':1e6,'k':1e3,'K':1e3,'m':1e-3,'u':1e-6,'n':1e-9,'p':1e-12}[m[2]]
def kindcheck(p,original):
    ref=p['ref'];kind=p['kind']
    check(re.fullmatch('[A-Z]{1,4}[1-9][0-9]{0,3}',text(ref,8)),'ref','位号应为字母前缀和正整数，例如 R1。')
    text(kind,30)
    if original:
        check(kind=='ORIG_'+ref and 'source'in p and re.fullmatch('[0-9a-f]{32}',text(p.get('occurrence'),32)),
             'origin','原始元件身份缺失。')
        src=p['source'];exact(src,['labels','footprint','symbol'])
        check(text(src['footprint'],36)in FP and src['symbol'] in ('box','connector','resistor','capacitor','diode','mos'),
              'source','封装或符号超出原板重建范围。')
        for label in arr(src['labels'],1,64,'引脚名'):text(label,24)
        check(len(src['labels'])==len(FP[src['footprint']]['pads']),'pins','封装与符号的针数不同。')
    else:
        check(kind in LIB and 'source'not in p and 'occurrence' not in p,'catalog',f'{ref} 的 {kind} 不在可核对的器件库内。')
    ss=spec(p)
    check(re.sub('[0-9]+$','',ref)==ss['prefix'],'prefix',ref+' 的位号前缀与用途不匹配。')
    text(p['name'],42);text(p['value'],40)
    check(not any(c in p['value'] for c in '=<>`{}\\;"\''),'value',ref+' 的值含不允许的字符。')
    check(p['edge'] in ('free','left','right','top','bottom'),'edge',ref+' 未指定合法的板边偏好。')
    arr(p['pins'],len(ss['names']),len(ss['names']),ref+' 引脚')
    for i,n in enumerate(p['pins']):
        if n!='':netname(n)
        elif not original:check(ss['roles'][i] in 'otdu','floating',f'{ref}.{i+1} 不得空置。')
    check(any(p['pins']),'floating',ref+' 完全未连接。')
    if not original and ss['symbol'] in ('resistor','capacitor','inductor','diode','led'):
        check(p['pins'][0]!=p['pins'][1],'short',ref+' 的两端接在同一网络。')
        style=ss['symbol']
        if style in ('resistor','capacitor','inductor'):
            v=amount(p['value'],style)
            lo,hi={'resistor':(.001,1e9),'capacitor':(1e-12,.1),'inductor':(1e-9,5)}[style]
            check(v is not None and lo*.999999<=v<=hi*1.000001,'value',ref+' 数值或量级无法识别，请用 4k7、100nF 等明确写法。')
    if ss['rating'] or kind=='AO3400A':
        check(p['value'].upper().startswith(kind),'value',ref+' 型号必须与选用的器件一致。')

def validate(d,*,original=False):
    exact(d,['title','purpose','width','height','trace','gap','parts'],
          ['keepouts','locks','rails','identity','origin','goals','notes','widths','buses'])
    text(d['title'],46);text(d['purpose'],350)
    if 'identity'in d:
        check(re.fullmatch('[0-9a-f]{32}',text(d['identity'],32)),'identity','设计身份不合法。')
    else:d['identity']=uid(d['title'])
    if original:
        check('origin'in d and re.fullmatch('[0-9a-f]{64}',text(d['origin'],64)),'basis','原始工程摘要缺失。')
    else:check('origin'not in d,'private','联网入口不接收本地工程。')
    for k in ('width','height'):num(d[k],10,150,k)
    num(d['trace'],.16,.8,'线宽');num(d['gap'],.16,.65,'间距')
    refs=set();ids=set();parts=arr(d['parts'],2,96,'器件')
    for p in parts:
        exact(p,['ref','kind','value','name','pins','edge'],['source','occurrence'])
        kindcheck(p,original)
        check(p['ref']not in refs,'ref',p['ref']+' 位号重复。')
        occ=p.get('occurrence',uid(d['identity']+'/occurrence/'+p['ref']))
        check(occ not in ids,'identity','稳定身份冲突。')
        refs.add(p['ref']);ids.add(occ)
    nets=networks(parts)
    check(len(nets)>=1 and len(nets)<=220 and sum(len(p['pins']) for p in parts)<=440,'size','网络数或引脚数超出当前求解范围。')
    check(len({s.upper()for s in nets})==len(nets),'case','不能依靠大小写区分网络。')
    for net,endpoints in nets.items():
        check(len(endpoints)>1,'singleton',f'{net} 只有一个端点，请补充接点或明确留空。',endpoints)
    def lst(k,count):return arr(d.setdefault(k,[]),0,count,k)
    for q in lst('keepouts',12):
        exact(q,['x','y','width','height'])
        for xy,wh in [('x','width'),('y','height')]:
            num(q[xy],0,d[wh],xy);num(q[wh],.1,d[wh]-q[xy],wh)
    locked=set()
    for l in lst('locks',96):
        exact(l,['ref','x','y','angle'])
        ref=text(l['ref'],8)
        check(ref in refs and ref not in locked and type(l['angle'])is int and l['angle']in (0,90,180,270),'lock','锁定器件、角度或位号不合法。')
        locked.add(ref);num(l['x'],0,d['width'],'横坐标');num(l['y'],0,d['height'],'纵坐标')
    for name,unit in [('rails','volts'),('widths','mm')]:
        seen=set()
        for q in lst(name,25):
            exact(q,['net',unit]);net=netname(q['net'])
            check(net in nets and net not in seen,'net',net+' 网络不存在或被重复设定。')
            num(q[unit],*( (0,24) if unit=='volts' else (.16,.8) ),unit)
            seen.add(net)
    devices={p['ref']:p['kind'] for p in parts if p['kind']in ('ADS1015','AS5600')}
    if 'buses'not in d:
        d['buses']=[dict(ref=key,hertz=100000 if value=='AS5600' else 400000,
                         loadPf=200 if value=='AS5600' else 70) for key,value in devices.items()]
    for t in lst('buses',20):
        exact(t,['ref','hertz','loadPf'])
        check(text(t['ref'],8) in devices and t['hertz']in (100000,400000),'bus','总线测试缺少有效的器件位号或速率。')
        num(t['loadPf'],1,1000,'测试线电容')
    check(len(devices)==len(d['buses']) and {x['ref']for x in d['buses']}==devices.keys(),'bus','缺少或重复总线测试条件。')
    for t in lst('notes',12):text(t,180)
    for g in lst('goals',20):
        exact(g,['kind','source','target','at','low','high'])
        check(g['kind'] in ('dc','ac','logic','threshold','power','current','lowpass','highpass'),'goal','不支持此电气目标。')
        for field in ('source','target'):
            check(netname(g[field]) in nets,'goal','电气测试的网络不存在。')
        num(g['at'],0,1e9,'激励');num(g['low'],-1e9,1e9,'下限');num(g['high'],g['low'],1e9,'上限')
    if not original:
        electrical(d,nets)
        width_check(d)
    return d

def electrical(d,nets):
    rails={r['net']:r['volts'] for r in d['rails']}
    if 'GND'in nets:
        check(rails.get('GND',0)==0,'supply','GND 的声明电位必须为零。')
        rails['GND']=0
    netroles=defaultdict(list);dc_paths=defaultdict(set);terminals=set()
    bus_modes={};addresses=set();bus_lines={}
    for p in d['parts']:
        s=spec(p);pins=p['pins'];ref=p['ref']
        for i,(n,r)in enumerate(zip(pins,s['roles']),1):
            if n:
                netroles[n].append((ref+'.'+str(i),r))
                if r=='t':terminals.add(n)
        if 'v' in s['roles']:
            pos=pins[s['roles'].index('v')];neg=pins[s['roles'].index('g')]
            check(pos!=neg and rails.get(neg)==0 and pos in rails,'supply',ref+' 需要独立的正电源与零伏地，且必须声明供电电压。')
            num(rails[pos],*s['rating'],ref+' 的电源电压')
            check(any(spec(q)['symbol']=='capacitor' and set(q['pins'])=={pos,neg}
                      and 1e-8<=amount(q['value'],'capacitor')<=2e-5 for q in d['parts']),
                  'bypass',ref+' 的供电与地之间缺少去耦电容。')
        if 'b' in s['roles']:
            data,clock=[t for t,r in zip(pins,s['roles']) if r=='b']
            check(len({data,clock,pos,neg})==4,'bus',ref+' 的串行数据线、时钟线与电源必须分开。')
            fixture=next(q for q in d['buses']if q['ref']==ref)
            pair=(data,clock)
            for i,n in enumerate(pair):
                check(bus_lines.setdefault(n,(i,pair))==(i,pair),'bus','目前只支持同一组数据与时钟成对共享。')
            config=(pos,neg,fixture['hertz'],fixture['loadPf'])
            check(bus_modes.setdefault(pair,config)==config,'bus','同一总线的电压域、速率和整线电容应一致。')
            for n in [data,clock]:
                check(any(spec(q)['symbol']=='resistor' and set(q['pins'])=={pos,n} for q in d['parts']),
                      'busPullup',ref+' 的 '+n+' 缺少独立上拉。')
                check(any(spec(q)['symbol']=='connector' and n in q['pins']for q in d['parts']),
                      'busPort',ref+' 的 '+n+' 缺少对外接口。')
            if p['kind']=='AS5600':
                check(pins[0]==pins[1] and pins[7]in (pos,neg),'encoder',ref+' 只支持双供电脚并联、方向固定的 3.3 伏读角模式。')
            if p['kind']=='ADS1015':
                check(pins[0] in (pos,neg,data,clock),'address','地址选择脚应接到已定义的电位或总线。')
                check(len(set(pins[3:7]))==4,'channels','四个独立输入不得互相短接。')
            addr=0x36 if p['kind']=='AS5600' else {neg:0x48,pos:0x49,data:0x4a,clock:0x4b}[pins[0]]
            check((pair,addr)not in addresses,'address',ref+' 出现重复的总线地址 '+hex(addr)+'。')
            addresses.add((pair,addr))
        if s['symbol']in ('resistor','inductor'):
            a,b=pins;dc_paths[a].add(b);dc_paths[b].add(a)
    for net,entries in netroles.items():
        outputs=[pin for pin,r in entries if r=='o'];opened=any(r=='d' for pin,r in entries)
        check(len(outputs)<=1 and not (outputs and (net in rails or opened)),'drivers',net+' 存在推挽输出冲突或直接连电源。',outputs)
        if opened:check(any(rails.get(b,0)>0 for b in dc_paths[net]),'pullup',net+' 为开路输出，需要上拉电阻。')
    drivers=set(rails)|terminals|{n for n,es in netroles.items() if any(r in 'od'for _,r in es)}
    while True:
        reach=drivers|{w for v in drivers for w in dc_paths[v]}
        if reach==drivers:break
        drivers=reach
    for net,entries in netroles.items():
        if any(r=='i' for _,r in entries):check(net in drivers,'floating',net+' 的输入缺少直流驱动或偏置。')
    for p in d['parts']:
        if spec(p)['symbol']=='led':
            check(any(len(netroles[v])==2 and any(spec(q)['symbol']=='resistor' and v in q['pins'] for q in d['parts']) for v in p['pins']),
                  'limit',p['ref']+' 的指示支路未找到独立串联电阻。')
        if p['kind']=='AO3400A':
            a,b,c=p['pins'];check(len({a,b,c})==3,'short',p['ref']+' 的栅极、源极与漏极必须各自连接。')
    for net in rails:check(net in terminals,'terminal',net+' 缺少外接供电端子。')
    for g in d['goals']:
        source=g['source']
        check(source in terminals and (g['kind']=='logic' or source not in drivers_from_outputs(netroles)),
              'stimulus','试验激励必须从外接端子输入，不能对输出强制施加电压。')
        if g['kind']in ('power','current'):
            check(source==g['target'] and source in rails and rails[source]==g['at'] and rails[source]>0,
                 'stimulus','功率或电流测量需要同一个已声明的正电源网络和额定电压。')
            check(all(spec(p)['symbol']in ('resistor','capacitor','connector')for p in d['parts']),
                 'stimulus','当前供电功耗分析只支持无源阻容板，不能估计有源器件静态电流。')
        if g['kind'] in ('dc','ac','threshold','lowpass','highpass'):
            check(source!=g['target'],'stimulus','激励和响应测点不得相同。')
        if g['kind']=='dc' and source in rails:
            check(g['at']==rails[source],'stimulus','供电测试激励与声明电压不一致。')

def drivers_from_outputs(netroles):
    return {n for n,values in netroles.items() if any(r in 'od'for _,r in values)}


def width_check(d):
    """The router starts at pad centres. Bound the available width without moving copper."""
    sizes={q['net']:q['mm'] for q in d['widths']}
    for p in d['parts']:
        pads=FP[spec(p)['footprint']]['pads']
        for i,x,y,w,h,_,shape in pads:
            net=p['pins'][i-1]
            if not net:continue
            for j,u,v,a,b,hole,form in pads:
                if net==p['pins'][j-1]:continue
                dx=abs(x-u);dy=abs(y-v)
                free=math.hypot(max(dx-a/2,0),max(dy-b/2,0)) if form=='RECT' else math.hypot(dx,dy)-a/2
                gap=math.hypot(max(dx-(a+w)/2,0),max(dy-(b+h)/2,0))
                if form==shape=='RECT':
                    check(gap+1.e-6>=d['gap'],'padGap',p['ref']+' 固定焊盘间距不足，须选择匹配封装或调整可变设计目标。')
                maxw=2*(free-d['gap']-.012)
                check(sizes.get(net,d['trace'])<=maxw+1.e-7,'padEscape',
                      f"{p['ref']}.{i} 的 {net} 无法按所选线宽从焊盘中心引出。保持间距，所有经过该细间距封装的网络宽度上限 {math.floor(maxw*100)/100:.2f} 毫米。若加宽并非用户硬要求，可移除加宽选择。")
