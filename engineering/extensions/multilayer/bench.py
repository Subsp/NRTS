"""Numerical tests compiled from actual component values and physical pin order.
No model-supplied executable or simulator text. All test benches are scoped explicitly.
"""
from __future__ import annotations
from pathlib import Path
import hashlib,math,os,subprocess,tempfile
from collections import defaultdict
from itertools import product
from .input import amount,Halt,check
from .parts import spec,networks,HERE,TEST,TECH,ENV,MEASURES,descriptors,behavior,family,profile,is_bus,address
from .transfer import Serial
from .primitive import expand,voltage_expression
LINEAR=TEST.linear
LOGIC=TEST.logic

SPICE_DIGEST='22d5cae2bd32b2e39157a8d27bf457122f68285b72a9ebefdf41551b628233ab'
def spicepath():
    env=os.environ.get('NRTS_NGSPICE')
    check(env,'simulator','请设置 NRTS_NGSPICE 指向已核对的 ngspice 47。')
    p=Path(env)
    check(p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==SPICE_DIGEST,'simulator','未找到经核对的 ngspice 47。')
    return p.resolve()
def run_spice(lines,commands):
    src='\n'.join(['NRTS | generated low-voltage test',
        '.options reltol=1e-8 abstol=1e-13 vntol=1e-10 method=trap','* model nodes listed in nodes.json',
        *lines,'.control','set noaskquit','set wr_singlescale','set numdgt=14',*commands,'quit','.endc','.end',''])
    exe=spicepath()
    with tempfile.TemporaryDirectory()as tmp:
        folder=Path(tmp)
        (folder/'test.cir').write_bytes(src.encode('ascii'))
        try:
            p=subprocess.run([str(exe),'-n','-b','-o','spice.log','test.cir'],cwd=folder,stdin=subprocess.DEVNULL,
                capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=45)
        except subprocess.TimeoutExpired:raise Halt('simulation','电路仿真超时。') from None
        log=(folder/'spice.log').read_text(encoding='utf8',errors='replace') if (folder/'spice.log').is_file()else ''
        check(not p.returncode and not any(z in log.lower() for z in ['fatal error','error:','simulation interrupted','aborted','timestep too small','singular matrix']),
             'simulation','仿真器返回错误或存在奇异矩阵。',[v[:165] for v in log.splitlines()if 'error' in v.lower() or 'singular'in v.lower()][:3])
        tables={};files={'test.cir':src}
        for f in folder.glob('*.dat'):
            text=f.read_text(encoding='ascii')
            table=[[float(t)for t in line.split()]for line in text.splitlines()if line.strip()]
            check(table and all(math.isfinite(z) for r in table for z in r),'simulation','缺失有效仿真数据。')
            tables[f.stem]=table;files[f.name]=text
        expected={c.split()[1].split('.')[0] for c in commands if c.startswith('wrdata ')}
        check(set(tables)==expected,'simulation','仿真器未返回完整的分析结果。')
        files['run.txt']='\n'.join(line for line in log.splitlines()if 'Data Rows'in line or 'ngspice-'in line)+'\n'
    return tables,files

def value(v):
    check(type(v)in (int,float) and math.isfinite(v),'stimulus','非法激励。')
    return format(v,'.13g')

class Suite:
    def __init__(self,d):
        self.d=d;self.parts=d['parts'];self.rails={q['net']:q['volts']for q in d['rails']}
        nets=networks(self.parts)
        if ENV.referenceNet in nets:self.rails[ENV.referenceNet]=0
        self.bound=LINEAR.path
        self.nodes={n:('0'if self.rails.get(n)==0 else 'n'+str(i+1))for i,n in enumerate(nets)}
        self.measures=[];self.scopes=[];self.files={};self.plots=[];self.covered=set();self.runs=0
        self.notes=[];self.artifacts={};self.skipped=[];self.scanGroups={}
    def node(self,n):
        check(n in self.nodes,'net','未定义的测试节点。')
        return self.nodes[n]
    def record(self,label,observed,low,high,unit,*,detail='',goal=None):
        check(all(math.isfinite(v)for v in (observed,low,high)) and low<=high,
               'bench','电气量不完整。')
        observed=round(observed,11)
        ok=TECH.InRange(observed=observed,lowerBound=low,upperBound=high)
        q=dict(label=label,profile=self.bound,measured=round(observed,11),low=low,high=high,unit=unit,ok=ok,detail=detail)
        if goal is not None:q['goal']=goal;self.covered.add(goal)
        self.measures.append(q)
        return q
    def plot(self,label,xlabel,ylabel,names,table,log=False):
        stride=max(1,len(table)//250)
        rows=table[::stride]
        if rows[-1]!=table[-1]:rows.append(table[-1])
        self.plots.append(dict(label=label,x=xlabel,y=ylabel,names=names,
                         data=[[float(format(v,'.9g'))for v in r]for r in rows],log=log))
    def run(self,name,lines,commands):
        t,files=run_spice(lines,commands)
        self.files.update({name+'/'+k:v for k,v in files.items()});self.runs+=1
        return t
    def base(self,stimuli=(),only=None,exclude=None):
        lines=[]
        for net,v in self.rails.items():
            if v and net not in stimuli:lines.append('Vrail'+self.node(net)+' '+self.node(net)+' 0 '+value(v))
        for i,p in enumerate(self.parts):
            r=p['ref']
            if only and r not in only or (exclude and r in exclude):continue
            style=spec(p)['symbol'];kind=family(p);pins=p['pins']
            if kind=='linearElement':
                a,b=[self.node(n) for n in pins];v=amount(p['value'],style)
                check(v is not None and v>0,'value','无法转换 '+r+' 的参数。')
                prefix=descriptors(p).spiceKey
                check(prefix in {'R','C','L'},'element','不支持的仿真原语。')
                lines.append(prefix+str(i+1)+' '+a+' '+b+' '+value(v))
            elif kind in ('linearStage','switchCompare'):
                m=profile(p)
                if kind=='switchCompare':
                    lines.append(f'.model cmp{i} SW(Ron={value(m.onResistance)} Roff={value(m.offResistance)} Vt={value(m.tripVoltage)} Vh={value(m.hysteresis)})')
                for j,section in enumerate(behavior(p).rows('stage')):
                    if not pins[section.outputPin-1]:continue
                    a,b,c=[self.node(pins[t-1])for t in (section.outputPin,section.minusPin,section.plusPin)]
                    k=str(i+1)+'x'+str(j)
                    if kind=='linearStage':
                        cap=TEST.PoleCapacitance(poleHz=m.poleRate,ohms=m.equivalentResistance,tauConstant=math.tau)
                        elements=expand(m.topologyKey,k,
                            nodes=dict(errorNode='de'+k,poleNode='po'+k,stageOutput=a,positiveInput=c,negativeInput=b,referenceNode='0'),
                            values=dict(dcGain=m.dcGain,equivalentResistance=m.equivalentResistance,dominantCapacitance=cap,bufferGain=m.bufferGain))
                    else:
                        elements=expand(m.topologyKey,k,nodes=dict(stageOutput=a,positiveInput=c,negativeInput=b,referenceNode='0'),
                                        values=dict(switchModel='cmp'+str(i)))
                    lines.extend(elements)
            elif kind not in ('terminal','angleWord','sampleBank','booleanGate'):
                raise Halt('device','本次电气分析没有 '+r+' 的有效器件模型。')
        return lines
    def goal(self,i,y):
        g=self.d['goals'][i]
        meta=MEASURES[g['kind']];suffix=meta.displayName;unit=meta.unitSymbol
        detail=g['source']+' → '+g['target']
        if g['kind']=='ac':detail+=' · '+str(g['at'])+' Hz'
        if g['kind']=='logic':detail+=' · 输入组合 '+str(int(g['at']))
        if g['kind']=='dc':detail+=' · 输入 '+str(g['at'])+' V'
        return self.record(g['target']+' '+suffix,y,g['low'],g['high'],unit,detail=detail,goal=i)
    def linear(self):
        goals=self.d['goals'];sets=defaultdict(list)
        for i,g in enumerate(goals):
            if g['kind'] in ('ac','dc','threshold','power','current','lowpass','highpass'):
                sets[g['source']].append(i)
        for idx,(src,ids)in enumerate(sets.items()):
            orig=self.node(src)
            check(orig!='0','stimulus','不能将信号激励直接加在参考地。')
            amps=[(p['ref']+'.'+str(q.outputPin),p['pins'][q.outputPin-1],p['pins'][spec(p)['roles'].index(ENV.rolePower)])
                  for p in self.parts if family(p)=='linearStage' for q in behavior(p).rows('stage') if p['pins'][q.outputPin-1]]
            self.bound=LINEAR.path
            lines=self.base([src]);cmd=[]
            vs=max(self.rails.values(),default=0.)
            dc=self.rails.get(src,0)
            lines.append('Vtest '+orig+' 0 DC '+value(dc)+' AC '+value(LINEAR.acAmplitude))
            idle=[n for n in sets if n!=src and n not in self.rails and n not in [g['target']for g in goals]]
            # Other independent external voltage inputs are held at their small-signal zero.
            for j,n in enumerate(idle):lines.append(f'Vidle{j} {self.node(n)} 0 0')
            if idle:self.notes.append(src+' 激励时，其他独立电压源按零伏处理。')
            ac=[i for i in ids if goals[i]['kind']in ('ac','lowpass','highpass')]
            th=[i for i in ids if goals[i]['kind']=='threshold']
            targets=sorted(set(goals[i]['target'] for i in ac))
            if ac:
                cmd+=[f'ac dec {LINEAR.pointsPerDecade} {value(LINEAR.sweepMin)} {value(LINEAR.sweepMax)}','wrdata sweep.dat '+' '.join('vm('+self.node(t)+')' for t in targets)]
            if th:
                check(vs>0,'stimulus','比较器测试缺少供电。')
                cmd+=['dc Vtest 0 '+value(vs*LINEAR.levelTopFraction)+' '+value(LINEAR.levelStep),'wrdata level.dat '+' '.join('v('+self.node(goals[i]['target'])+')' for i in th)]
            passive=all(descriptors(p).supplyAnalysis for p in self.parts)
            if passive and dc>0:cmd+=['op','wrdata unloaded.dat i(vtest)']
            for i in ids:
                g=goals[i];node=self.node(g['target']);at=g['at']
                if g['kind']=='ac':
                    check(0<at<=LINEAR.frequencyCap,'stimulus','交流频率需要大于零且不高于 100 兆赫兹。')
                    extra=''.join(' vm('+self.node(n)+')'for _,n,_ in amps)
                    cmd+=['ac lin 1 '+value(at)+' '+value(at),f'wrdata goal{i}.dat vm({node})'+extra]
                elif g['kind']=='dc':
                    check(at<=ENV.highRail,'stimulus','直流激励超过低压试验范围。')
                    extra=''.join(' v('+self.node(n)+')' for _,n,_ in amps)
                    cmd+=['alter Vtest = '+value(at),'op',f'wrdata goal{i}.dat v({node})'+extra]
            t=self.run('linear'+str(idx+1),lines,cmd)
            if 'unloaded'in t:
                current=-t['unloaded'][0][1]*1000
                self.artifacts.setdefault('supply',[]).append(dict(source=src,volts=dc,milliAmps=current,milliWatts=TEST.PowerMilliwatts(loadMilliamps=current,supplyVolts=dc)))
                for i in ids:
                    kind=goals[i]['kind']
                    if kind in ('power','current'):self.goal(i,TEST.PowerMilliwatts(loadMilliamps=current,supplyVolts=dc) if kind=='power' else current)
                self.notes.append('无源网络的供电估计按标称参数和空载直流工作点计算，未计实际漏电。')
            for i in ids:
                if 'goal'+str(i)not in t:continue
                vals=t['goal'+str(i)][0];self.goal(i,vals[1])
                if amps:
                    g=goals[i]
                    stages=[]
                    for (pin,wire,rail),val in zip(amps,vals[2:],strict=True):
                        stages.append(dict(pin=pin,net=wire,value=val))
                        if g['kind']=='dc':
                            self.record(pin+' 直流输出在供电范围内',val,0,self.rails[rail],'V',detail=src+' 激励 '+str(g['at'])+' 伏')
                    self.artifacts.setdefault('stages',[]).append(dict(input=src,mode=g['kind'],at=g['at'],outputs=stages))
            if ac:
                sweep=t['sweep']
                self.plot('小信号扫频 · '+src,'频率 · Hz','幅值比',targets,sweep,True)
                for j,net in enumerate(targets,1):
                    entries=[i for i in ac if goals[i]['target']==net and goals[i]['kind']in ('lowpass','highpass')]
                    if not passive and not entries:continue
                    for kind in ('lowpass','highpass'):
                        limit=sweep[0 if kind=='lowpass' else -1][j]
                        extreme=sweep[-1 if kind=='lowpass' else 0][j]
                        if not TEST.HasCutoff(referenceGain=limit,gainFloor=LINEAR.minimumResponse,stopGain=extreme,cutoffScale=LINEAR.cutoffScale):continue
                        threshold=limit*LINEAR.cutoffScale;crossings=[]
                        for a,b in zip(sweep,sweep[1:]):
                            if (a[j]>=threshold)!=(b[j]>=threshold):
                                crossings.append(math.exp(math.log(a[0])+math.log(b[0]/a[0])*(a[j]-threshold)/(a[j]-b[j])))
                        if len(crossings)!=LINEAR.cutoffCrossings:continue
                        freq=crossings[0]
                        self.artifacts.setdefault('corners',[]).append(dict(source=src,output=net,kind=kind,referenceGain=limit,hertz=round(freq,4)))
                        if len(sets)==len(targets)==1:self.artifacts['cutoffHz']=round(freq,2)
                        for i in entries:
                            if goals[i]['kind']==kind:self.goal(i,freq)
            if th:
                table=t['level']
                self.plot('比较器慢扫','传感器输入 · V','输出 · V',[goals[i]['target']for i in th],table)
                for j,i in enumerate(th,1):
                    flips=[(a[0]+b[0])/2 for a,b in zip(table,table[1:])if (a[j]>vs*LINEAR.flipLevel)!=(b[j]>vs*LINEAR.flipLevel)]
                    self.record(goals[i]['target']+' 翻转次数',len(flips),LINEAR.expectedFlips,LINEAR.expectedFlips,'次')
                    if flips:
                        self.goal(i,flips[0])
                        self.artifacts[goals[i]['target']+'_edge']='rising' if table[-1][j]>table[0][j] else 'falling'
            self.scopes.append('根据引脚网表建立的线性阻容、小信号或静态比较器模型')
            if amps:
                self.notes.extend(sorted({profile(p).scopeNote for p in self.parts if family(p)=='linearStage'}))
                if ac:self.sinusoid(src,goals[ac[-1]]['target'],amps,idle)
            if th:self.notes.extend(sorted({profile(p).scopeNote for p in self.parts if family(p)=='switchCompare'}))
    def sinusoid(self,src,dest,amps,idle):
        origin=self.node(src);lines=self.base([src])
        for j,n in enumerate(idle):lines.append(f'Vidle{j} {self.node(n)} 0 0')
        m=LINEAR
        lines+=[f'Vdrive gen 0 SIN(0 {value(m.drivePeak)} {value(m.driveFrequency)})',
            'Rsrc gen '+origin+' '+value(m.sourceResistance),'Rscope '+self.node(dest)+' 0 '+value(m.loadResistance)]
        extra=''.join(' v('+self.node(n)+')' for _,n,_ in amps)
        t=self.run('signal'+str(len(self.plots)),lines,['tran '+' '.join(value(t)for t in (m.transientStep,m.duration,m.skipTime,m.transientStep)),'wrdata signal.dat v('+origin+') v('+self.node(dest)+')'+extra])
        table=t['signal']
        low=min(row[2]for row in table);high=max(row[2]for row in table)
        self.artifacts['sineTest']=dict(frequencyHz=m.driveFrequency,sourceOhm=m.sourceResistance,loadOhm=m.loadResistance,drivePeakMv=m.drivePeak*1000,outputPeakMv=round((high-low)*500,5))
        for j,(pin,wire,rail)in enumerate(amps,3):
            volts=[r[j] for r in table]
            margin=min(min(volts),TEST.NoiseMargin(peakVolts=max(volts),supplyVolts=self.rails[rail]))
            self.record(pin+' 正弦输出至电源轨的最小余量',margin,0,self.rails[rail],'V',detail=f'线性模型 · {m.driveFrequency:g} 赫兹 · {m.drivePeak*1000:g} 毫伏峰值')
        self.plot(f'{m.drivePeak*1000:g} 毫伏正弦激励','时间 · ms','电压 · V',[src,dest],[[row[0]*1000,row[1],row[2]]for row in table])

    def logic(self):
        chips=[p for p in self.parts if family(p)=='booleanGate']
        if not chips:return
        self.bound=LOGIC.path;gates=[];truth=[]
        for p in chips:
            pins=p['pins'];ref=p['ref'];supply=pins[spec(p)['roles'].index(ENV.rolePower)]
            for g in behavior(p).rows('gate'):
                a,b,c=g.firstPin,g.secondPin,g.outputPin
                if pins[c-1]:
                    gates.append((pins[a-1],pins[b-1],pins[c-1],supply,ref+'.'+str(c)))
                    truth.append(profile(p))
        drivers={c for a,b,c,s,id in gates}
        used={v for a,b,c,s,id in gates for v in [a,b]}
        terminal_order=list(dict.fromkeys(n for p in self.parts if descriptors(p).externalAccess for n in p['pins']if n))
        ins=[n for n in terminal_order if n in used and n not in drivers and n not in self.rails]
        outs=[n for n in terminal_order if n in drivers]
        check(TEST.LogicScope(stimuliCount=len(ins),requiredInputs=LOGIC.minInputs,inputBudget=LOGIC.maxInputs,
             readoutCount=len(outs),requiredReadouts=LOGIC.minOutputs,domainsCount=len({s for a,b,c,s,id in gates}),
             allowedDomains=LOGIC.supplyDomains),'logic','逻辑激励数、外接输出或电压域不符合当前逻辑模型。')
        v=self.rails[gates[0][3]]
        table=[];commands=[];lines=self.base(ins)
        for j,n in enumerate(ins):lines.append(f'Vbit{j} {self.node(n)} 0 0')
        for j,(a,b,c,s,id) in enumerate(gates):
            model=truth[j]
            y=[model.lowLow,model.lowHigh,model.highLow,model.highHigh]
            check(all(bit in (0,1) for bit in y),'truth','逻辑模型含非二值状态。')
            curve=voltage_expression(TEST.DecodeGate,dict(bitA=(self.node(a),v),bitB=(self.node(b),v)),
                  dict(lowLow=y[0],lowHigh=y[1],highLow=y[2],highHigh=y[3]))
            lines.append(f'Bgate{j} {self.node(c)} 0 V={value(v)}*{curve}')
        for mask in range(1<<len(ins)):
            bits={n:(mask>>i)&1 for i,n in enumerate(ins)}
            bits.update({n:int(val>0)for n,val in self.rails.items()})
            for it in range(len(gates)+1):
                old=len(bits)
                for (a,b,c,s,id),model in zip(gates,truth,strict=True):
                    if a in bits and b in bits:
                        bits[c]=int(TEST.DecodeGate(lowLow=model.lowLow,lowHigh=model.lowHigh,highLow=model.highLow,highHigh=model.highHigh,bitA=bits[a],bitB=bits[b]))
                if old==len(bits):break
            check(drivers<=bits.keys(),'logic','输出存在反馈环或缺少确定的组合逻辑激励。')
            table.append([mask,*[bits[n]for n in ins+outs]])
            commands.extend([f'alter Vbit{j} = {value(v*bits[n])}'for j,n in enumerate(ins)])
            commands+=['op','wrdata vector'+str(mask)+'.dat '+' '.join('v('+self.node(n)+')'for n in outs)]
        z=self.run('logic',lines,commands)
        errs=0
        for row in table:
            observed=z['vector'+str(row[0])][0][1:]
            errs+=sum(int(abs(x-v*y)>LOGIC.allowedDifference)for x,y in zip(observed,row[1+len(ins):]))
        self.record('门级真值表与行为电压模型差异',errs,0,LOGIC.allowedMismatches,'项')
        for i,g in enumerate(self.d['goals']):
            if g['kind']!='logic':continue
            k=int(g['at']);t=g['target']
            check(k==g['at'] and 0<=k<len(table)and t in outs and g['source']in ins,'logic','逻辑测试向量或测量端有误。')
            self.goal(i,table[k][1+len(ins)+outs.index(t)])
        self.artifacts['logic']=dict(columns=['mask',*ins,*outs],rows=table,inputs=ins,outputs=outs)
        self.scopes.append('按物理脚号穷举组合逻辑，再用独立的行为电压源求解器复核全部输出')
        self.notes.append(LOGIC.scopeNote)

    def bus(self,p):
        f=Serial(self.d,p);t=f.policy;v=f.volts;hz=f.hz;pf=f.pf
        ref=p['ref'];bus={};self.bound=f.mode.path
        for j,net in enumerate(f.lines):
            rs=f.ohms(net);parallel=1/sum(1/r for r in rs)
            lines=expand(t.topologyKey,'',nodes=dict(powerNode='rail',signalNode='line',referenceNode='0'),
                         values=dict(testVoltage=v,parallelResistors=list(rs),loadCapacitance=f.load),initial=t.initialVoltage)
            end=TEST.TotalRiseDuration(ohms=parallel,farads=f.load,intervalFactor=t.durationFactor);step=end/t.samplingIntervals
            table=self.run(f'bus{ref}_{j}',lines,['tran '+value(step)+' '+value(end)+' 0 '+value(step)+' uic',
                                             'wrdata rise.dat v(line)'])['rise']
            def crossing(volts):
                for (a,va),(b,vb) in zip(table,table[1:]):
                    if va<=volts<=vb:return a+(b-a)*(volts-va)/(vb-va)
                raise Halt('rise','电压上升未达到门槛。')
            tr=(crossing(t.upperFraction*v)-crossing(t.lowerFraction*v))*1e9
            expected=f.rise(parallel)*1e9
            self.record(net+' 上升时间',tr,0,round(f.limit*1e9,10),'ns',detail=f'{pf:g} pF · {t.lowerFraction:.0%} 至 {t.upperFraction:.0%}')
            self.record(net+' 与解析值的绝对误差',abs(tr-expected),0,round(t.absoluteError*1e9,10),'ns')
            self.record(net+' 低电平下的吸入电流估计',f.current(parallel)*1e3,0,t.sinkBound*1e3,'mA',
                detail=f'按 {t.lowVoltage:g} 伏低电平与 {t.sinkBound*1000:g} 毫安测试界限')
            bus[net]=dict(pullUpOhms=parallel,riseNs=round(tr,3),maxCapacitancePf=round(f.max_load(parallel)*1e12,4))
            if j==0:self.plot('总线释放后的上升沿','时间 · μs','线电压 · V',[net],[[r[0]*1e6,r[1]]for r in table])
        self.artifacts[ref+'Bus']=dict(hertz=hz,pf=pf,lines=bus,address=hex(address(p)))
        self.scopes.append(t.scopeNote)
        self.notes.append(f'{ref} · 总线台架按 {hz/1000:g} 千赫兹和每线总电容 {pf:g} 皮法。时序结果取决于外部线缆、控制器和实际寄生。')
        self.bound=profile(p).path
        functions={'angleWord':self.encoder,'sampleBank':self.adc}
        check(family(p)in functions,'model','总线行为类型尚未实现。')
        functions[family(p)](p,hz)
    def encoder(self,p,hz):
        ref=p['ref'];pins=p['pins'];m=profile(p);d=behavior(p)
        levels=1<<m.angleBits;radix=1<<m.wordBits;turn=[]
        for code in range(levels):
            hi,lo=divmod(code,radix)
            out=((hi&((levels-1)//radix))<<m.wordBits)|lo
            turn.append((code,out,TEST.FullTurn(sampleCode=out,turnDegrees=m.turnDegrees,levels=levels)))
        self.record('角度寄存器编码回读差异',sum(1 for k,b,_ in turn if k!=b),0,m.allowedMismatches,'项')
        self.record('一周的有效角度码数',len({b for _,b,_ in turn}),levels,levels,'码')
        self.artifacts[ref+'Angle']=dict(degreesPerCode=m.turnDegrees/levels,examples=[turn[i] for i in (0,levels//4,levels//2,levels*3//4,levels-1)],
            measuredMagneticField=False,direction=m.forwardName if pins[d.orientationPin-1]==pins[spec(p)['roles'].index(ENV.roleReturn)]else m.reverseName)
        self.notes.append(m.scopeNote)
    def adc(self,p,hz):
        ref=p['ref'];pins=p['pins'];m=profile(p);model=behavior(p)
        input_nets=[pins[t.inputPin-1]for t in model.rows('channel')];nchannels=len(input_nets)
        terminal={k for item in self.parts if descriptors(item).externalAccess for k in item['pins']}
        channels=[];voltage=self.rails[pins[spec(p)['roles'].index(ENV.rolePower)]];top=min(m.topVoltage,voltage*m.railFraction)
        levels=1<<(m.converterBits-m.codeSignBits);unit=TEST.CodeWidthVolts(positiveVolts=m.positiveRange,positiveCodes=levels)
        check(nchannels==m.expectedChannels and m.pointCount>=m.minPointCount,'channels','通道数与试验台架不符。')
        for n in input_nets:
            sources={n} if n in terminal else {v for q in self.parts if descriptors(q).isPullup and n in q['pins']
                     for v in q['pins']if v!=n and v in terminal and v not in self.rails}
            check(len(sources)==1,'adcPort','无法唯一追溯模拟输入 '+n+' 到外接端子。')
            channels.append(next(iter(sources)))
        check(len(set(channels))==nchannels,'adcPort','模拟输入没有分别引出。')
        traces=[];largest=0;other=0;codes=0
        for source in m.rows('source'):
            impedance=source.resistanceOhms
            lines=self.base(channels);sourceNames=[]
            for j,ch in enumerate(channels):
                nodes=dict(contactNode=self.node(ch),referenceNode='0')
                values=dict(zeroOffset=m.inactiveVoltage)
                if impedance:
                    nodes['sourceNode']='driver'+str(j);values['sourceResistance']=impedance
                emitted=expand(m.sourceTopology if impedance else m.directTopology,j,nodes=nodes,values=values)
                driver,=[entry.split()[0]for entry in emitted if entry.startswith('V')]
                sourceNames.append(driver);lines.extend(emitted)
            commands=[]
            for j in range(nchannels):
                commands+=[f'dc {sourceNames[j]} 0 '+value(top)+' '+value(top/(m.pointCount-1)),
                           f'wrdata channel{j}.dat '+' '.join('v('+self.node(t)+')' for t in input_nets)]
            tables=self.run('adc'+ref+'_'+value(impedance),lines,commands)
            for j,ch in enumerate(channels):
                rows=tables['channel'+str(j)]
                check(len(rows)==m.pointCount,'adc','采集输入扫压点数不足。')
                loss=TEST.DividerErrorPercent(errorVolts=max(abs(row[j+1]-row[0])for row in rows),spanVolts=top)
                code_prev=-levels
                for row in rows:
                    a=row[j+1];code=max(-levels,min(levels-1,round(a/unit)))
                    check(TEST.MonotonicCode(enabledTest=m.checkMonotonic,currentCode=code,previousCode=code_prev),'adc','采集码不单调。')
                    code_prev=code;codes+=1
                    largest=max(largest,abs(code*unit-a)*1e3)
                    other=max(other,max((abs(row[i+1])for i in range(nchannels)if i!=j),default=0))
                traces.append(dict(input=ch,node=input_nets[j],sourceOhms=impedance,volts=round(rows[-1][j+1],7),
                    code=code_prev,register=hex((code_prev%(levels*2))<<(m.storageBits-m.converterBits)),gainErrorPct=round(loss,5)))
                self.record(ch+' 静态分压误差',loss,0,m.lossLimitPercent,'%',detail=f'{impedance:g} Ω 信号源 · '+input_nets[j])
        self.record('理想量化峰值误差',largest,0,round(m.quantizationLimit*1e3,10),'mV',detail=f'±{m.positiveRange:g} V 档 · {m.converterBits} 位有符号编码')
        self.record('未激励通道的静态偏移',other*1000,0,m.inactiveCeiling*1000,'mV')
        conv=TEST.ConversionSeconds(rateHz=m.throughput,marginRatio=m.conversionMargin,guardSeconds=m.guardTime)
        rate=TEST.SamplingRate(conversionSeconds=conv,softwareSeconds=m.softwareTime,clockRate=hz,clocks=m.busClocks,channelCount=nchannels)
        per=TEST.RateUpperBound(sampleFrequency=m.throughput,channelsUsed=nchannels)
        key=tuple(n for n,role in zip(pins,spec(p)['roles']) if role==ENV.roleBus)
        self.scanGroups.setdefault(key,[]).append((ref,m,nchannels,rate,per))
        self.record(f'{ref} · 单片 {nchannels} 路轮询的每路估计能力',rate,m.minimumRate,per,'次/秒',detail=f'按配置写入及读取共 {m.busClocks} 时钟，另计转换与软件余量')
        self.artifacts[ref+'Samples']=dict(points=codes,channels=traces,rangeVolts=top,idealCodeWidthMv=unit*1000,idealPeakErrorMv=round(largest,6),
          dataRate=m.throughput,nominalUpperPerChannel=per,schedulePerChannel=round(rate,3),clockCycles=m.busClocks,
          conversionUs=round(conv*1e6,4),softwareUs=m.softwareTime*1e6)
        self.notes.append(m.scopeNote)
        self.scopes.append('独立扫压、输入分压、理想量化和单次转换轮询预算')

    def combined_schedule(self):
        """Do not count the same wire time for each address independently."""
        for pair,items in self.scanGroups.items():
            if not TEST.SharedSchedule(deviceCount=len(items)):continue
            seconds=sum(TEST.ScanSeconds(standaloneRate=item[3]) for item in items)
            hz=TEST.SharedSamplingRate(groupScanSeconds=seconds)
            total=sum(t[2] for t in items)
            lower=max(t[1].sharedMinimum for t in items)
            bound=min(t[4] for t in items)
            order=[t[0] for t in items]
            self.bound='TestProfiles.'+TEST.SharedSamplingRate.name
            self.record(' / '.join(pair)+f' · 共线 {total} 路顺序轮询的每路预算',hz,lower,bound,'次/秒',
                        detail=' → '.join(order)+f'，每轮 {seconds*1000:.5f} 毫秒。'+items[0][1].scheduleScope)
            self.notes.append(items[0][1].scheduleScope)
            self.artifacts.setdefault('sharedScans',[]).append(dict(lines=list(pair),order=order,channels=total,
                scanSeconds=seconds,perChannel=round(hz,6),minimum=lower))
            for ref,m,n,rate,per in items:
                row=self.artifacts[ref+'Samples']
                row.update(singleDevicePerChannel=row['schedulePerChannel'],schedulePerChannel=round(hz,3))

    def evaluate(self):
        if 'origin' in self.d:
            self.skipped.append('原板重建仅考察拓扑和几何，本轮未模拟整套控制系统。')
        else:
            self.logic()
            self.linear()
            for p in self.parts:
                if is_bus(p):self.bus(p)
            self.combined_schedule()
            missing=sorted(set(range(len(self.d['goals'])))-self.covered)
            if missing:self.skipped.append('未执行目标 '+','.join(str(n+1) for n in missing))
            if not self.measures:self.skipped.append('未定义可执行的电气试验目标。')
        status='failed' if any(not q['ok']for q in self.measures) else 'partial' if self.skipped else 'passed'
        return dict(status=status,runs=self.runs,checks=self.measures,plots=self.plots,scope=list(dict.fromkeys(self.scopes)),
            notes=list(dict.fromkeys(self.notes)),unverified=self.skipped,facts=self.artifacts,nodes=self.nodes,
            simulator=dict(name='ngspice 47',sha256=SPICE_DIGEST) if self.runs else None,
            goals=len(self.d['goals']),evaluatedGoals=len(self.covered))
def simulation(d):
    bench=Suite(d)
    return bench.evaluate(),bench.files
