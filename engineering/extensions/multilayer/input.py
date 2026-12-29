"""Validate generated proposals and explicit local edits. No executable inputs."""
from __future__ import annotations
import json, math, re
from collections import defaultdict
from .parts import (LIB,FP,spec,networks,DEVICE,ROLES,ENV,TECH,behavior,descriptors,MEASURES,
                    BUS_MODES,address,default_bus,is_bus,SYMBOLS)
from .knowledge import K,ensure,Formula
from .archive import uid
from .stackup import PROFILES,DEFAULT,reserved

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
def unique_json(raw,*,limit=1024*512):
    def pairs(vals):
        d={}
        for k,v in vals:
            check(k not in d,'duplicate','同一个对象内的字段不能重复。');d[k]=v
        return d
    def bad(_):raise Halt('finite','数值必须为有限实数。')
    check(isinstance(raw,(bytes,str)) and len(raw)<=limit,'size',f'输入不能超过 {limit//1024} 千字节。')
    try:return json.loads(raw,object_pairs_hook=pairs,parse_constant=bad)
    except (json.JSONDecodeError,RecursionError,UnicodeError):raise Halt('json','无法读取设计文件，请核对格式。')from None
def num(x,lo,hi,what):
    check(type(x)in (int,float) and math.isfinite(x) and TECH.InRange(observed=x,lowerBound=lo,upperBound=hi),'range',f'{what} 要求在 {lo} 到 {hi} 之间。')
    return x
def exact(x,required,optional=()):
    check(type(x)is dict and set(required)<=x.keys() and not (x.keys()-set(required)-set(optional)),
        'structure','字段不全或出现未定义字段。',sorted(set(required)^x.keys())[:12] if isinstance(x,dict) else [])
def arr(x,lo,hi,name):
    check(isinstance(x,list) and lo<=len(x)<=hi,'length',f'{name}的数量应为 {lo} 到 {hi}。')
    return x
def netname(x):
    check(isinstance(x,str) and len(x)<=ENV.maxNetName and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_]*',x),
          'net',f'网络名限 {ENV.maxNetName} 个英文字母、数字或下划线，开头为字母或数字。')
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
        check(text(src['footprint'],36)in FP and src['symbol'] in SYMBOLS,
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
        elif not original:check(ROLES[ss['roles'][i]].mayFloat,'floating',f'{ref}.{i+1} 不得空置。')
    check(any(p['pins']),'floating',ref+' 完全未连接。')
    if not original and descriptors(p).get('quantityKey'):
        sx=descriptors(p);v=amount(p['value'],ss['symbol'])
        check(v is not None and TECH.InRange(observed=v,lowerBound=sx.minimum*(1-K.ReviewPlan.evidence.numericalSlack),upperBound=sx.maximum*(1+K.ReviewPlan.evidence.numericalSlack)),
              'value',ref+' 数值或量级无法识别，请核对器件模型量纲与标称值。')
    if not original and behavior(p).checkIdentity:
        check(p['value'].upper().startswith(kind),'value',ref+' 型号必须与选用的器件一致。')

def validate(d,*,original=False):
    exact(d,['title','purpose','width','height','trace','gap','parts'],
          ['keepouts','locks','rails','identity','origin','goals','notes','widths','buses','stack','mounts'])
    selected=d.setdefault('stack',DEFAULT)
    check(type(selected)is str and selected in PROFILES,'stack','未登记的层叠，支持 '+', '.join(PROFILES)+'。')
    text(d['title'],46);text(d['purpose'],350)
    if 'identity'in d:
        check(re.fullmatch('[0-9a-f]{32}',text(d['identity'],32)),'identity','设计身份不合法。')
    else:d['identity']=uid(d['title'])
    if original:
        check('origin'in d and re.fullmatch('[0-9a-f]{64}',text(d['origin'],64)),'basis','原始工程摘要缺失。')
    else:check('origin'not in d,'private','联网入口不接收本地工程。')
    for k in ('width','height'):num(d[k],ENV.minSpan,ENV.maxSpan,k)
    num(d['trace'],ENV.minTrace,ENV.maxTrace,'线宽');num(d['gap'],ENV.minClearance,ENV.maxClearance,'间距')
    refs=set();ids=set();parts=arr(d['parts'],ENV.minParts,ENV.maxParts,'器件')
    for p in parts:
        exact(p,['ref','kind','value','name','pins','edge'],['source','occurrence'])
        kindcheck(p,original)
        check(p['ref']not in refs,'ref',p['ref']+' 位号重复。')
        occ=p.get('occurrence',uid(d['identity']+'/occurrence/'+p['ref']))
        check(occ not in ids,'identity','稳定身份冲突。')
        refs.add(p['ref']);ids.add(occ)
    nets=networks(parts)
    for needed in set(reserved(d).values()):
        check(needed in nets,'referenceNet','所选地平面要求存在参考网络 '+needed+'。')
    check(len(nets)>=ENV.minimumNets and len(nets)<=ENV.maxNets and sum(len(p['pins']) for p in parts)<=ENV.maxContacts,'size','网络数或引脚数超出当前求解范围。')
    check(len({s.upper()for s in nets})==len(nets),'case','不能依靠大小写区分网络。')
    for net,endpoints in nets.items():
        check(TECH.IntentContactCount(contactCount=len(endpoints),minimumCount=ENV.minimumEndpoints),'singleton',f'{net} 只有 {len(endpoints)} 个端点，至少需要 {ENV.minimumEndpoints} 个，请补充接点或明确留空。',endpoints)
    def lst(k,count):return arr(d.setdefault(k,[]),0,count,k)
    for q in lst('keepouts',ENV.maxKeepouts):
        exact(q,['x','y','width','height'])
        for xy,wh in [('x','width'),('y','height')]:
            num(q[xy],0,d[wh],xy);num(q[wh],ENV.smallestZone,d[wh]-q[xy],wh)
    placed=[];policy=K.PhysicalPolicy.mechanical
    for m in lst('mounts',ENV.maxKeepouts):
        exact(m,['x','y','diameter'])
        x=m['x'];y=m['y'];w=m['diameter']
        num(x,0,d['width'],'圆孔中心横坐标');num(y,0,d['height'],'圆孔中心纵坐标')
        num(w,policy.minimumDrill,min(d['width'],d['height']),'机械钻径')
        margins=[min(x-q['x'],y-q['y'],q['x']+q['width']-x,q['y']+q['height']-y)for q in d['keepouts']]
        check(K.PhysicalPolicy.MountEnvelope(marginMm=max(margins,default=-1),diameterMm=w,reserveMm=policy.mountingRim)
              and all(math.hypot(x-a,y-b)>=(w+h)/2+policy.mountingRim for a,b,h in placed),
              'mount','安装孔及其保护间距须落在禁区内，且孔与孔不能重叠。')
        placed.append((x,y,w))
    locked=set()
    for l in lst('locks',ENV.maxParts):
        exact(l,['ref','x','y','angle'])
        ref=text(l['ref'],8)
        check(ref in refs and ref not in locked and type(l['angle'])is int and l['angle']in (0,90,180,270),'lock','锁定器件、角度或位号不合法。')
        locked.add(ref);num(l['x'],0,d['width'],'横坐标');num(l['y'],0,d['height'],'纵坐标')
    for name,unit in [('rails','volts'),('widths','mm')]:
        seen=set()
        for q in lst(name,ENV.maxRails):
            exact(q,['net',unit]);net=netname(q['net'])
            check(net in nets and net not in seen,'net',net+' 网络不存在或被重复设定。')
            num(q[unit],*( (ENV.lowRail,ENV.highRail) if unit=='volts' else (ENV.minTrace,ENV.maxTrace) ),unit)
            seen.add(net)
    devices={p['ref']:p for p in d['parts'] if is_bus(p)}
    if 'buses'not in d:d['buses']=[default_bus(p)for p in devices.values()]
    for t in lst('buses',ENV.maxTests):
        exact(t,['ref','hertz','loadPf'])
        check(text(t['ref'],8) in devices and type(t['hertz']) is int and t['hertz']in BUS_MODES,'bus','总线测试缺少有效的器件位号或速率。')
        num(t['loadPf'],ENV.minLoadPf,ENV.maxLoadPf,'测试线电容')
    check(len(devices)==len(d['buses']) and {x['ref']for x in d['buses']}==devices.keys(),'bus','缺少或重复总线测试条件。')
    for t in lst('notes',12):text(t,180)
    for g in lst('goals',ENV.maxTests):
        exact(g,['kind','source','target','at','low','high'])
        check(g['kind'] in MEASURES,'goal','不支持此电气目标。')
        for field in ('source','target'):
            check(netname(g[field]) in nets,'goal','电气测试的网络不存在。')
        limit=ENV.testValueLimit
        num(g['at'],0,limit,'激励');num(g['low'],-limit,limit,'下限');num(g['high'],g['low'],limit,'上限')
    if not original:
        electrical(d,nets)
        width_check(d)
    return d

WIRING=defaultdict(list)
for _binding in K.WiringChecks.rows('rule'):
    _name=_binding.conditionName
    _condition=K.WiringChecks.get(_name) or TECH[_name]
    ensure(isinstance(_condition,Formula) and _condition.kind=='constraint',_name)
    WIRING[_binding.appliesTo].append((_binding,_condition))

def electrical(d,nets,trace=None):
    """Compute typed graph observations. Rule scopes, binding names and decisions are model-owned."""
    def apply(scope,key,**facts):
        ensure(scope in WIRING,'缺少约束范围 '+scope)
        for b,pred in WIRING[scope]:
            args={k:facts[k]for k in pred.params}
            ok=pred(**args)
            row=dict(subject=key,scope=scope,model=b.path,rule=pred.name,source=pred.loc,inputs=args,holds=ok)
            if trace is not None:trace.append(row)
            check(ok,b.faultKey,str(key)+' · '+b.descriptionText,[row])
    rails={r['net']:r['volts'] for r in d['rails']}
    if ENV.referenceNet in nets:
        check(rails.get(ENV.referenceNet,0)==0,'supply','参考地必须为零伏。')
        rails[ENV.referenceNet]=0
    netroles=defaultdict(list);dc_paths=defaultdict(set);pulled=defaultdict(set);terminals=set()
    bus_modes={};addresses=set();bus_lines={};resistors=set();decouplers=defaultdict(list)
    for p in d['parts']:
        sx=descriptors(p);pins=p['pins'];s=spec(p)
        for i,(n,role)in enumerate(zip(pins,s['roles']),1):
            if n:
                netroles[n].append((p['ref']+'.'+str(i),role))
                if role==ENV.roleTerminal:terminals.add(n)
        if sx.conductsDC:
            a,b=pins;dc_paths[a].add(b);dc_paths[b].add(a)
        if sx.isPullup:
            a,b=pins;pulled[a].add(b);pulled[b].add(a);resistors.add(frozenset(pins))
        if sx.isDecoupling:decouplers[frozenset(pins)].append(amount(p['value'],s['symbol']))
    for p in d['parts']:
        s=spec(p);sx=descriptors(p);chip=behavior(p);pins=p['pins'];ref=p['ref'];roles=s['roles']
        apply('partBody',ref,requiredLimit=sx.requiresSeries,
              hasSeries=any(len(netroles[n])==ENV.exclusiveJunctionSize and pulled[n] for n in pins),
              mustSeparate=sx.distinctPins or sx.distinctEnds,actuallyDistinct=len(pins)==len(set(pins)))
        if ENV.rolePower in roles:
            pos=pins[roles.index(ENV.rolePower)];neg=pins[roles.index(ENV.roleReturn)]
            good=any(ENV.minDecoupling<=c<=ENV.maxDecoupling for c in decouplers[frozenset((pos,neg))])
            apply('supply',ref,differentRails=pos!=neg,zeroReturn=rails.get(neg)==0,knownRail=pos in rails,
                  voltage=rails.get(pos,0),lowerVoltage=s['rating'][0],upperVoltage=s['rating'][1],
                  hasSupply=True,hasDecoupling=good)
        if is_bus(p):
            pair=tuple(n for n,r in zip(pins,roles) if r==ENV.roleBus)
            apply('bus',ref,signalCount=len(pair),busDistinct=len(set(pair)),separated=len(set((*pair,pos,neg))))
            fixture=next(q for q in d['buses']if q['ref']==ref)
            config=(pos,neg,fixture['hertz'],fixture['loadPf'])
            apply('busMode',ref,samePair=all(bus_lines.setdefault(n,(i,pair))==(i,pair) for i,n in enumerate(pair)),
                  sameDomain=bus_modes.setdefault(pair,config)==config)
            for n in pair:
                apply('busLine',ref+' / '+n,externalResistance=frozenset((pos,n))in resistors,wired=True,presence=n in terminals)
            if chip.get('orientationPin'):
                apply('shaft',ref,requireParallel=chip.tieSupplyPins,
                      supplyTied=all(n==pos for n,r in zip(pins,roles)if r==ENV.rolePower),
                      fixedDirection=pins[chip.orientationPin-1]in (pos,neg))
            channels=chip.rows('channel')
            if channels:apply('channel',ref,actual=len({pins[t.inputPin-1]for t in channels}),requiredCount=len(channels))
            addr=address(p)
            apply('address',ref+(' '+hex(addr)if addr is not None else ''),validAddress=addr is not None,alreadyOccupied=(pair,addr)in addresses)
            addresses.add((pair,addr))
    outputs={n for n,es in netroles.items() if any(r in (ENV.rolePushPull,ENV.roleOpen) for _,r in es)}
    drivers=set(rails)|terminals|outputs
    while True:
        reach=drivers|{w for v in drivers for w in dc_paths[v]}
        if reach==drivers:break
        drivers=reach
    for net,entries in netroles.items():
        codes=[r for pin,r in entries]
        apply('net',net,pushPullCount=codes.count(ENV.rolePushPull),permitted=ENV.maxPushPull,
              tiedToRail=net in rails,sharesOpenDrain=ENV.roleOpen in codes,hasOpen=ENV.roleOpen in codes,
              pulled=any(rails.get(b,0)>ENV.terminalFloor for b in pulled[net]),hasInput=ENV.roleInput in codes,reachable=net in drivers)
    for net in rails:apply('rail',net,wired=True,presence=net in terminals)
    for g in d['goals']:
        src=g['source'];meta=MEASURES[g['kind']]
        apply('stimulus',src,fromTerminal=src in terminals,logicTest=meta.stimulusClass=='binary',isOutput=src in outputs,
              passiveOnly=meta.passiveOnly,supplyStimulus=src==g['target'] and src in rails and rails[src]==g['at'] and rails[src]>0,
              passiveNetwork=all(descriptors(p).supplyAnalysis for p in d['parts']),disjointNodes=meta.disjointNodes,
              distinctNodes=src!=g['target'],dcStimulus=meta.stimulusClass=='voltage'and src in rails,sameVoltage=g['at']==rails.get(src))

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
                    check(K.PhysicalPolicy.ClearanceAllowed(observedMm=gap+1.e-6,requiredMm=d['gap']),'padGap',p['ref']+' 固定焊盘间距不足，须选择匹配封装或调整可变设计目标。')
                maxw=TECH.MaximumEscapeWidth(freeMm=free,clearanceMm=d['gap'],allowanceMm=ENV.pinAccessExtra)
                check(K.PhysicalPolicy.ClearanceAllowed(observedMm=maxw+1.e-7,requiredMm=sizes.get(net,d['trace'])),'padEscape',
                      f"{p['ref']}.{i} 的 {net} 无法按所选线宽从焊盘中心引出。保持间距，所有经过该细间距封装的网络宽度上限 {math.floor(maxw*100)/100:.2f} 毫米。若加宽并非用户硬要求，可移除加宽选择。")
