"""Numerical tests compiled from actual component values and physical pin order.
No model-supplied executable or simulator text. All test benches are scoped explicitly.
"""
from __future__ import annotations
from pathlib import Path
import hashlib,math,os,subprocess,tempfile
from collections import defaultdict
from itertools import product
from .input import amount,Halt,check
from .parts import spec,networks,HERE

SPICE_DIGEST='22d5cae2bd32b2e39157a8d27bf457122f68285b72a9ebefdf41551b628233ab'
def spicepath():
    env=os.environ.get('NRTS_NGSPICE')
    p=Path(env)if env else Path('work/unified/tools/Spice64/bin/ngspice_con.exe')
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
        if 'GND' in nets:self.rails['GND']=0
        self.nodes={n:('0'if self.rails.get(n)==0 else 'n'+str(i+1))for i,n in enumerate(nets)}
        self.measures=[];self.scopes=[];self.files={};self.plots=[];self.covered=set();self.runs=0
        self.notes=[];self.artifacts={};self.skipped=[]
    def node(self,n):
        check(n in self.nodes,'net','未定义的测试节点。')
        return self.nodes[n]
    def record(self,label,observed,low,high,unit,*,detail='',goal=None):
        check(all(math.isfinite(v)for v in (observed,low,high)) and low<=high,
               'bench','电气量不完整。')
        ok=low-1e-12<=observed<=high+1e-12
        q=dict(label=label,measured=round(observed,11),low=low,high=high,unit=unit,ok=ok,detail=detail)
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
            style=spec(p)['symbol'];s=p['kind'];pins=p['pins']
            if style in ('resistor','capacitor','inductor'):
                a,b=[self.node(n) for n in pins];v=amount(p['value'],style)
                check(v is not None and v>0,'value','无法转换 '+r+' 的参数。')
                lines.append({'resistor':'R','capacitor':'C','inductor':'L'}[style]+str(i+1)+' '+a+' '+b+' '+value(v))
            elif s in ('TLV9002','LMV358'):
                for j,(out,neg,pos) in enumerate([(0,1,2),(6,5,4)]):
                    k=str(i+1)+'x'+str(j)
                    if not pins[out]:continue
                    a,b,c=[self.node(pins[t])for t in (out,neg,pos)]
                    # Linear small-signal example, 100 dB open-loop, 10 Hz pole. No saturation model.
                    lines.extend([f'Eerr{k} de{k} 0 {c} {b} 100000',f'Rdom{k} de{k} po{k} 1000',
                                  f'Cdom{k} po{k} 0 1.59154943092e-5',f'Ebuf{k} {a} 0 po{k} 0 1'])
            elif s=='LM393B':
                lines.append(f'.model cmp{i} SW(Ron=18 Roff=1e10 Vt=0 Vh=0.00001)')
                for j,(out,neg,pos) in enumerate([(0,1,2),(6,5,4)]):
                    if pins[out]:
                        a,b,c=[self.node(pins[t])for t in (out,neg,pos)]
                        lines.append(f'Scmp{i}x{j} {a} 0 {b} {c} cmp{i}')
            elif style!='connector' and s not in ('ADS1015','AS5600','SN74HC00','SN74HC14'):
                raise Halt('device','本次电气分析没有 '+r+' 的有效器件模型。')
        return lines
    def goal(self,i,y):
        g=self.d['goals'][i]
        suffix={'ac':'交流幅值比','dc':'直流电压','threshold':'翻转电压','logic':'逻辑输出',
                'current':'供电电流','power':'空载功耗','lowpass':'低通截止频率','highpass':'高通截止频率'}[g['kind']]
        unit={'ac':'倍','dc':'V','threshold':'V','logic':'位','current':'mA','power':'mW','lowpass':'Hz','highpass':'Hz'}[g['kind']]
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
            amps=[(p['ref']+'.'+str(j+1),p['pins'][j],p['pins'][7])
                  for p in self.parts if p['kind']in ('TLV9002','LMV358') for j in (0,6) if p['pins'][j]]
            lines=self.base([src]);cmd=[]
            vs=max(self.rails.values(),default=0.)
            dc=self.rails.get(src,0)
            lines.append('Vtest '+orig+' 0 DC '+value(dc)+' AC 1')
            idle=[n for n in sets if n!=src and n not in self.rails and n not in [g['target']for g in goals]]
            # Other independent external voltage inputs are held at their small-signal zero.
            for j,n in enumerate(idle):lines.append(f'Vidle{j} {self.node(n)} 0 0')
            if idle:self.notes.append(src+' 激励时，其他独立电压源按零伏处理。')
            ac=[i for i in ids if goals[i]['kind']in ('ac','lowpass','highpass')]
            th=[i for i in ids if goals[i]['kind']=='threshold']
            targets=sorted(set(goals[i]['target'] for i in ac))
            if ac:
                cmd+=['ac dec 64 0.1 1e7','wrdata sweep.dat '+' '.join('vm('+self.node(t)+')' for t in targets)]
            if th:
                check(vs>0,'stimulus','比较器测试缺少供电。')
                cmd+=['dc Vtest 0 '+value(vs*.55)+' 0.0005','wrdata level.dat '+' '.join('v('+self.node(goals[i]['target'])+')' for i in th)]
            passive=all(spec(p)['symbol']in ('resistor','capacitor','connector')for p in self.parts)
            if passive and dc>0:cmd+=['op','wrdata unloaded.dat i(vtest)']
            for i in ids:
                g=goals[i];node=self.node(g['target']);at=g['at']
                if g['kind']=='ac':
                    check(0<at<=1e8,'stimulus','交流频率需要大于零且不高于 100 兆赫兹。')
                    extra=''.join(' vm('+self.node(n)+')'for _,n,_ in amps)
                    cmd+=['ac lin 1 '+value(at)+' '+value(at),f'wrdata goal{i}.dat vm({node})'+extra]
                elif g['kind']=='dc':
                    check(at<=24,'stimulus','直流激励超过低压试验范围。')
                    extra=''.join(' v('+self.node(n)+')' for _,n,_ in amps)
                    cmd+=['alter Vtest = '+value(at),'op',f'wrdata goal{i}.dat v({node})'+extra]
            t=self.run('linear'+str(idx+1),lines,cmd)
            if 'unloaded'in t:
                current=-t['unloaded'][0][1]*1000
                self.artifacts.setdefault('supply',[]).append(dict(source=src,volts=dc,milliAmps=current,milliWatts=current*dc))
                for i in ids:
                    kind=goals[i]['kind']
                    if kind in ('power','current'):self.goal(i,current*dc if kind=='power' else current)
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
                        if limit<=1e-9 or extreme>limit/math.sqrt(2):continue
                        threshold=limit/math.sqrt(2);crossings=[]
                        for a,b in zip(sweep,sweep[1:]):
                            if (a[j]>=threshold)!=(b[j]>=threshold):
                                crossings.append(math.exp(math.log(a[0])+math.log(b[0]/a[0])*(a[j]-threshold)/(a[j]-b[j])))
                        if len(crossings)!=1:continue
                        freq=crossings[0]
                        self.artifacts.setdefault('corners',[]).append(dict(source=src,output=net,kind=kind,referenceGain=limit,hertz=round(freq,4)))
                        if len(sets)==len(targets)==1:self.artifacts['cutoffHz']=round(freq,2)
                        for i in entries:
                            if goals[i]['kind']==kind:self.goal(i,freq)
            if th:
                table=t['level']
                self.plot('比较器慢扫','传感器输入 · V','输出 · V',[goals[i]['target']for i in th],table)
                for j,i in enumerate(th,1):
                    flips=[(a[0]+b[0])/2 for a,b in zip(table,table[1:])if (a[j]>vs/2)!=(b[j]>vs/2)]
                    self.record(goals[i]['target']+' 翻转次数',len(flips),1,1,'次')
                    if flips:
                        self.goal(i,flips[0])
                        self.artifacts[goals[i]['target']+'_edge']='rising' if table[-1][j]>table[0][j] else 'falling'
            self.scopes.append('根据引脚网表建立的线性阻容、小信号或静态比较器模型')
            if amps:
                self.notes.append('运放采用线性单主极点近似，直流开环增益 10 万，单位增益带宽 1 兆赫。未覆盖输入失调、削顶、噪声和相位裕量。')
                if ac:self.sinusoid(src,goals[ac[-1]]['target'],amps,idle)
            if th:self.notes.append('比较器采用带 18 欧导通电阻的理想开关。直流慢扫没有覆盖传播延时与输入失调。')
    def sinusoid(self,src,dest,amps,idle):
        origin=self.node(src);lines=self.base([src])
        for j,n in enumerate(idle):lines.append(f'Vidle{j} {self.node(n)} 0 0')
        lines+=['Vdrive gen 0 SIN(0 0.020 1000)','Rsrc gen '+origin+' 50','Rscope '+self.node(dest)+' 0 1e6']
        extra=''.join(' v('+self.node(n)+')' for _,n,_ in amps)
        t=self.run('signal'+str(len(self.plots)),lines,['tran 2u 8m 5m 2u','wrdata signal.dat v('+origin+') v('+self.node(dest)+')'+extra])
        table=t['signal']
        low=min(row[2]for row in table);high=max(row[2]for row in table)
        self.artifacts['sineTest']=dict(frequencyHz=1000,sourceOhm=50,loadOhm=1e6,drivePeakMv=20,outputPeakMv=round((high-low)*500,5))
        for j,(pin,wire,rail)in enumerate(amps,3):
            volts=[r[j] for r in table]
            margin=min(min(volts),self.rails[rail]-max(volts))
            self.record(pin+' 正弦输出至电源轨的最小余量',margin,0,self.rails[rail],'V',detail='线性模型 · 1 千赫兹 · 20 毫伏峰值')
        self.plot('20 毫伏正弦激励','时间 · ms','电压 · V',[src,dest],[[row[0]*1000,row[1],row[2]]for row in table])

    def logic(self):
        chips=[p for p in self.parts if p['kind']in ('SN74HC00','SN74HC14')]
        if not chips:return
        gates=[]
        for p in chips:
            pins=p['pins'];ref=p['ref'];supply=pins[13]
            table=([(1,2,3),(4,5,6),(9,10,8),(12,13,11)] if p['kind']=='SN74HC00'
                   else [(1,1,2),(3,3,4),(5,5,6),(9,9,8),(11,11,10),(13,13,12)])
            for a,b,c in table:
                if pins[c-1]:gates.append((pins[a-1],pins[b-1],pins[c-1],supply,ref+'.'+str(c)))
        drivers={c for a,b,c,s,id in gates}
        used={v for a,b,c,s,id in gates for v in [a,b]}
        terminal_order=list(dict.fromkeys(n for p in self.parts if spec(p)['symbol']=='connector'for n in p['pins']if n))
        ins=[n for n in terminal_order if n in used and n not in drivers and n not in self.rails]
        outs=[n for n in terminal_order if n in drivers]
        check(0<len(ins)<=8 and outs,'logic','自动穷举支持 1 到 8 路外部逻辑输入及至少一路输出。')
        check(len({s for a,b,c,s,id in gates})==1,'logic','逻辑模型暂限单一电压域。')
        v=self.rails[gates[0][3]]
        table=[];commands=[];lines=self.base(ins)
        for j,n in enumerate(ins):lines.append(f'Vbit{j} {self.node(n)} 0 0')
        for j,(a,b,c,s,id) in enumerate(gates):
            lines.append(f'Bgate{j} {self.node(c)} 0 V={value(v)}-v({self.node(a)})*v({self.node(b)})/{value(v)}')
        for mask in range(1<<len(ins)):
            bits={n:(mask>>i)&1 for i,n in enumerate(ins)}
            bits.update({n:int(val>0)for n,val in self.rails.items()})
            for it in range(len(gates)+1):
                old=len(bits)
                for a,b,c,s,id in gates:
                    if a in bits and b in bits:bits[c]=int(not(bits[a] and bits[b]))
                if old==len(bits):break
            check(drivers<=bits.keys(),'logic','输出存在反馈环或缺少确定的组合逻辑激励。')
            table.append([mask,*[bits[n]for n in ins+outs]])
            commands.extend([f'alter Vbit{j} = {value(v*bits[n])}'for j,n in enumerate(ins)])
            commands+=['op','wrdata vector'+str(mask)+'.dat '+' '.join('v('+self.node(n)+')'for n in outs)]
        z=self.run('logic',lines,commands)
        errs=0
        for row in table:
            observed=z['vector'+str(row[0])][0][1:]
            errs+=sum(int(abs(x-v*y)>.01)for x,y in zip(observed,row[1+len(ins):]))
        self.record('门级真值表与行为电压模型差异',errs,0,0,'项')
        for i,g in enumerate(self.d['goals']):
            if g['kind']!='logic':continue
            k=int(g['at']);t=g['target']
            check(k==g['at'] and 0<=k<len(table)and t in outs and g['source']in ins,'logic','逻辑测试向量或测量端有误。')
            self.goal(i,table[k][1+len(ins)+outs.index(t)])
        self.artifacts['logic']=dict(columns=['mask',*ins,*outs],rows=table,inputs=ins,outputs=outs)
        self.scopes.append('按物理脚号穷举组合逻辑，再用独立的行为电压源求解器复核全部输出')
        self.notes.append('输入按连接器出现顺序从最低位排列。行为模型只检查稳态真值，未计门延迟、负载或毛刺。')

    def bus(self,p):
        encoder=p['kind']=='AS5600'
        pins=p['pins'];ref=p['ref'];roles=spec(p)['roles']
        sda,scl=[n for n,r in zip(pins,roles)if r=='b']
        supply=pins[roles.index('v')];v=self.rails[supply]
        fixture=next(item for item in self.d['buses'] if item['ref']==ref)
        hz,pf=fixture['hertz'],fixture['loadPf']
        maxns={100000:1000,400000:300}[hz]
        bus={}
        for j,net in enumerate((sda,scl)):
            rs=[amount(q['value'],'resistor')for q in self.parts if spec(q)['symbol']=='resistor'
                and set(q['pins'])=={supply,net}]
            check(rs,'pullup','未找到总线上拉。')
            parallel=1/sum(1/r for r in rs)
            lines=[f'Vcc rail 0 {value(v)}',*[f'R{idx+1} rail line {value(r)}' for idx,r in enumerate(rs)],
                   f'Ctotal line 0 {pf}p IC=0']
            end=parallel*pf*1e-12*6
            t=self.run(f'bus{ref}_{j}',lines,['tran '+value(end/1400)+' '+value(end)+' 0 '+value(end/1400)+' uic',
                                             'wrdata rise.dat v(line)'])['rise']
            def crossing(volts):
                for (a,va),(b,vb) in zip(t,t[1:]):
                    if va<=volts<=vb:return a+(b-a)*(volts-va)/(vb-va)
                raise Halt('rise','电压上升未达到门槛。')
            tr=(crossing(.7*v)-crossing(.3*v))*1e9
            expected=math.log(7/3)*parallel*pf*.001
            self.record(net+' 上升时间',tr,0,maxns,'ns',detail=f'{pf} pF · 30% 至 70%')
            self.record(net+' 与解析值的绝对误差',abs(tr-expected),0,.12,'ns')
            self.record(net+' 低电平下的吸入电流估计',(v-.4)/parallel*1e3,0,3,'mA',detail='按 0.4 伏低电平与 3 毫安测试界限')
            bus[net]=dict(pullUpOhms=parallel,riseNs=round(tr,3),maxCapacitancePf=round(maxns*1000/(parallel*math.log(7/3)),4))
            if j==0:self.plot('总线释放后的上升沿','时间 · μs','线电压 · V',[net],[[r[0]*1e6,r[1]]for r in t])
        addr=0x36 if encoder else {pins[2]:0x48,supply:0x49,sda:0x4a,scl:0x4b}[pins[0]]
        self.artifacts[ref+'Bus']=dict(hertz=hz,pf=pf,lines=bus,address=hex(addr))
        self.scopes.append('上拉网络瞬态与总线时间预算，外接主控和整线电容取明确试验假设')
        self.notes.append(f'{ref} · 总线台架按 {hz//1000} 千赫兹和每线总电容 {pf} 皮法。时序结果取决于外部线缆、控制器和实际寄生。')
        if encoder:self.encoder(ref,pins)
        else:self.adc(ref,pins,hz)

    def encoder(self,ref,pins):
        turn=[]
        for code in range(4096):
            # Round-trip a simulated 12-bit register through the host-side high/low byte decoder.
            hi,lo=divmod(code,256)
            out=((hi&15)<<8)|lo
            turn.append((code,out,out*360/4096))
        self.record('角度寄存器编码回读差异',sum(1 for k,b,_ in turn if k!=b),0,0,'项')
        self.record('一周的有效角度码数',len({b for _,b,_ in turn}),4096,4096,'码')
        self.artifacts[ref+'Angle']=dict(degreesPerCode=360/4096,examples=[turn[i] for i in (0,1024,2048,3072,4095)],
            measuredMagneticField=False,direction='顺时针递增' if pins[7]==pins[3] else '逆时针递增')
        self.notes.append('角度测试仅复核寄存器编码，未模拟磁场、装配偏心、磁体气隙、角度误差或实物应答。')

    def adc(self,ref,pins,hz):
        # Exercise the full external analogue network with each physical input independently.
        input_nets=pins[3:7];terminal={k for p in self.parts if spec(p)['symbol']=='connector' for k in p['pins']}
        channels=[];voltage=self.rails[pins[7]];top=min(3.,voltage*.92)
        for n in input_nets:
            sources={n} if n in terminal else {v for q in self.parts if spec(q)['symbol']=='resistor' and n in q['pins']
                     for v in q['pins']if v!=n and v in terminal and v not in self.rails}
            check(len(sources)==1,'adcPort','无法唯一追溯模拟输入 '+n+' 到外接端子。')
            channels.append(next(iter(sources)))
        check(len(set(channels))==4,'adcPort','四个模拟输入没有分别引出。')
        traces=[];largest=0;other=0;codes=0
        for impedance in [0,100]:
            lines=self.base(channels)
            for j,ch in enumerate(channels):
                dest=self.node(ch)
                if impedance:
                    lines.append(f'Rsrc{j} driver{j} {dest} {impedance}');dest='driver'+str(j)
                lines.append(f'Vin{j} {dest} 0 0')
            commands=[]
            for j in range(4):
                commands+=[f'dc Vin{j} 0 '+value(top)+' '+value(top/24),
                           f'wrdata channel{j}.dat '+' '.join('v('+self.node(t)+')' for t in input_nets)]
            tables=self.run('adc'+ref+'_'+str(impedance),lines,commands)
            for j,ch in enumerate(channels):
                rows=tables['channel'+str(j)]
                check(len(rows)==25,'adc','采集输入扫压点数不足。')
                loss=max(abs(row[j+1]-row[0])for row in rows)/top
                code_prev=-1
                for row in rows:
                    a=row[j+1];code=max(-2048,min(2047,round(a/.002)))
                    check(code>=code_prev,'adc','采集码不单调。')
                    code_prev=code
                    codes+=1
                    largest=max(largest,abs(code*.002-a)*1e3)
                    other=max(other,max(abs(row[i+1])for i in range(4) if i!=j))
                traces.append(dict(input=ch,node=input_nets[j],sourceOhms=impedance,volts=round(rows[-1][j+1],7),
                                    code=code_prev,register=hex((code_prev&4095)<<4),gainErrorPct=round(loss*100,5)))
                self.record(ch+' 静态分压误差',loss*100,0,.25,'%',detail=f'{impedance} Ω 信号源 · '+input_nets[j])
        self.record('理想量化峰值误差',largest,0,1.00001,'mV',detail='±4.096 V 档 · 12 位有符号编码')
        self.record('未激励通道的静态偏移',other*1000,0,.1,'mV')
        # Single-shot write (36 clocks), pointer + two-byte read (45), and margin for scheduling.
        conv=1/(3300*.90)+.000025;bus=81/hz;overhead=.000030
        rate=1/((conv+bus+overhead)*4)
        self.record('四路轮询的每路估计能力',rate,350,825,'次/秒',detail='按配置写入及读取共 81 时钟，另计转换与软件余量')
        self.artifacts[ref+'Samples']=dict(points=codes,channels=traces,rangeVolts=top,idealCodeWidthMv=2,idealPeakErrorMv=round(largest,6),
          dataRate=3300,nominalUpperPerChannel=825,schedulePerChannel=round(rate,3),clockCycles=81,
          conversionUs=round(conv*1e6,4),softwareUs=30)
        self.notes.append('按 ±4.096 伏档、外部源阻抗 0 / 100 欧、片内输入高阻建模。理想码宽与轮询预算不包含芯片噪声、偏移、增益误差、实际固件或抗混叠保证。')
        self.scopes.append('四路独立扫压、输入分压、理想量化和单次转换轮询预算')

    def evaluate(self):
        if 'origin' in self.d:
            self.skipped.append('原板重建仅考察拓扑和几何，本轮未模拟整套控制系统。')
        else:
            self.logic()
            self.linear()
            for p in self.parts:
                if p['kind'] in ('AS5600','ADS1015'):self.bus(p)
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
