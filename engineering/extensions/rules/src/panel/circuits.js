const testNames={
 intent:'固件意图',boundary:'高电平临界',frequency:'频率过高',high:'高电平不足',low:'低电平不足',setup:'方向建立不足',hold:'方向保持不足',enable:'使能过晚',wake:'唤醒等待不足',lowBoundary:'低电平临界',relaxed:'低速脉冲',
 load:'正向标称载荷',reverse:'反向标称载荷',zero:'空载',lowerSensitivity:'低灵敏度',upperSensitivity:'高灵敏度',nearLimit:'接近正满量程',negativeLimit:'接近负满量程',overload:'正向过载',negativeOverload:'负向过载',commonLow:'共模偏低',commonHigh:'共模偏高',shortFrame:'少一个脉冲',nextB32:'切换到 B 通道',nextA64:'切换到 A 通道 64 倍',longFrame:'多余脉冲',clockTooLong:'时钟高电平过长',clockTooShort:'时钟高电平过短',lowTooShort:'时钟低电平过短',earlyClock:'首个时钟过早',earlySample:'数据采样过早'
};
const metricNames={High:'高电平',Low:'低电平',Period:'步进周期',Setup:'方向建立',Hold:'方向保持',Enable:'使能建立',Wake:'唤醒等待',HighMin:'高电平下限',HighMax:'高电平上限',Ready:'数据就绪',Sample:'采样偏移',ClockMin:'脉冲数下限',ClockMax:'脉冲数上限',NextGain:'下次通道与增益',Code:'有符号读回',Range:'差分量程',CommonLow:'共模下限',CommonHigh:'共模上限',Loss:'稳态损失',Upper:'时间上界',Simulated:'仿真时间常数',PointLoss:'工况损失',PointTime:'工况时间'};
const details=t=>[...new Set(t.failed.map(x=>metricNames[x]||x))].join('、');
function selector(key){
 let cases=D.measure[key];
 return choose(key,cases.map((q,i)=>[i,(q.ok?'通过':'触发')+'　'+testNames[q.name]]),sel[key],'切换测试工况')
}
function passing(group,t){
 let a=D.measure[group],numok=a.filter(q=>q.ok).length;
 return kv('满足全部条件',num(numok,'good')+' / '+a.length+' 组')+kv('按预期触发',num(a.length-numok,'warm')+' 组')+(!t.ok?para('本例触发了'+details(t)+'。'):'')
}
const pinLabel=(x,y,title,sub,w=164)=>box(x,y,w,58,'#f4f7f6','#94aaa3',1.15,2)+tx(x+12,y+23,title,15,C.ink,'start',650)+tt(x+12,y+44,sub,13,C.sub);
function digitalPage(){
 const test=D.measure.digital[sel.digital],o=test.observed,events=test.events,h=o.high/1000,l=o.low/1000,t=h+l;
 let p=rectHead(15,5,930,121,'步进驱动接口','U1   →   U4');
 p+=pinLabel(34,55,'U1 · 主控','STM32G030F6P6',166)+pinLabel(758,55,'U4 · 步进驱动','DRV8825',166);
 for(let i=0;i<3;i++){
   let y=61+i*23;const name=['STEP','DIR','nEN'][i];
   p+=arrow(200,y,758,y,i===0?C.teal:i===1?C.blue:C.grey)+box(414,y-9,125,18,'white')+tt(476,y+5,name,14,C.ink,'middle',650)+box(219,y-8,55,16,'white')+tt(246,y+5,'U1.'+[13,12,15][i],13,C.grey,'middle')+box(680,y-8,55,16,'white')+tt(707,y+5,'U4.'+[7,8,1][i],13,C.grey,'middle');
 }
 p+=rectHead(15,142,930,377,'时序测量 · 首个上升沿为零点','t = 0');
 let left=140,right=918,start=-Math.max(o.enable,o.setup)/1000-1,finish=2*h+l+1.25,X=a=>left+(a-start)/(finish-start)*(right-left),bad=x=>test.failed.includes(x);
 let step=finish-start>40?5:finish-start>22?2:1;
 for(let i=Math.ceil(start/step)*step;i<=finish;i+=step){
  p+=line(X(i),202,X(i),414,i===0?'#819491':'#e1e9e5',i===0?1.4:1,i===0?'4 4':'')+tt(X(i),434,fmt(i,2),12,C.grey,'middle')
 }
 for(let [j,k,lab,init,c] of [[0,'STEP','步进',0,C.teal],[1,'DIR','方向',0,C.blue],[2,'nEN','使能',1,C.ink]]){
   const y=265+71*j;
   p+=tt(34,y-18,k,16,c,'start',700)+tx(34,y+1,lab,12,C.grey)+line(left,y,right,y,'#cbd6d3',1)+line(left,y-37,right,y-37,'#edf1ef');
   const pts=stepPlot(events,k,X,y,37,init,start,finish,3000000);
   if(j===0)p+=points([...pts,[right,y],[left,y]],'transparent',0,'#e5f3ee');
   p+=points(pts,c,2.6);
 }
 const dim=(a,b,y,s,c)=>lineMark(X(a),X(b),y,s,c,4);
 p+=dim(0,h,215,fmt(h)+' 微秒',bad('High')?C.red:C.teal)+dim(h,t,215,fmt(l)+' 微秒',bad('Low')?C.red:C.grey);
 p+=line(X(t),220,X(t),410,'#8ca39e',1.1,'4 4')+circ(X(0),228,4,C.gold,C.ink)+circ(X(t),228,4,C.gold,C.ink);
 p+=tx(34,434,'时间 / 微秒',12,C.grey)+line(15,451,945,451,C.line);
 p+=tx(34,482,'唤醒等待',14,C.ink,'start',600)+tt(34,503,'WAKE',13,C.grey);
 const wx=v=>left+(v/2700)*(right-left);
 p+=box(left,477,right-left,11,'#e7eeeb')+box(left,477,wx(o.wake/1000)-left,11,bad('Wake')?C.red:C.teal);
 p+=line(wx(1700),468,wx(1700),495,C.sand,2)+tx(wx(1700)-7,508,'等待策略 1.7 毫秒',12,C.sand,'end',600)+tx(right,468,'本例 '+fmt(o.wake/1e6,6)+' 毫秒',13,bad('Wake')?C.red:C.teal,'end',600);
 const main=chart('步进信号时序','数字电路　 /　Vivado Simulator 2025.1 · 1 纳秒分辨率',selector('digital'),svg(p,960,530,'步进、方向和使能的事件波形'),leg([[C.teal,'步进脉冲'],[C.blue,'方向命令'],[C.ink,'低有效使能'],[C.gold,'采样边沿','box']],'每个波形点来自事件日志'));
 const metric=(v,key)=>num(fmt(v/1000,3),bad(key)?'bad':'good');
 let rows=[
   ['高电平 / 低电平',metric(o.high,'High')+' / '+metric(o.low,'Low'),'均 ≥ 1.9 微秒',verdict(!bad('High')&&!bad('Low'))],
   ['步进周期',metric(o.period,'Period'),'≥ 4 微秒',verdict(!bad('Period'))],
   ['方向建立 / 保持',metric(o.setup,'Setup')+' / '+metric(o.hold,'Hold'),'均 ≥ 0.65 微秒',verdict(!bad('Setup')&&!bad('Hold'))],
   ['使能建立',metric(o.enable,'Enable'),'≥ 0.65 微秒',verdict(!bad('Enable'))]];
 let table1=dock('仿真边沿间隔','行为模型　·　仿真时间',['检查项','求得值（微秒）','要求','结果'],rows);
 const side1=insp('时序约束','DRV8825',side(testNames[test.name],hero(F(1e6/o.period,2),'千赫兹',verdict(test.ok,'通过','触发约束'),test.ok?'good':'bad'),
    kv('上限',num(250)+' 千赫兹'),kv('本例断言',num(7-test.failed.length)+' / 7 满足'),kv('唤醒等待',num(fmt(o.wake/1e6,6))+' 毫秒')),
    side('判定依据',limit('MinimumTime'),para('步进脉冲的高、低电平和总周期分别检查。即使每段都达 1.9 微秒，周期仍可能低于 4 微秒。'),
    proofButton('StepInterface::'+(test.assertions.find(z=>!z.ok)||test.assertions[2]).k,'查看本例数值代入'),model('circuit/StepInterface.sysml','打开时序断言')),
    side('覆盖情况',passing('digital',test),ref('suite/raw/logic/edges.txt','查看仿真边沿日志')),
    note('时间假设','固件给出 2 微秒方向建立、3 微秒高电平及 2.5 毫秒唤醒等待。本例低电平等其余间隔由激励设定，尚未核实机器码执行时间。'));
 setOutput('步进时序',test);return split(main+table1,side1)
}
function soilDiagram(r){
 let p=rectHead(14,4,932,174,'探头输入网络','J8.3   →   U1.7');
 const y=95;
 p+=circ(58,y,5,C.white,C.ink,2)+tx(37,73,'J8.3',14,C.ink,'start',650,true)+line(63,y,238,y,C.ink,1.9)+tt(143,83,'SOIL_AO',14,C.teal,'middle',600)+resistor(238,y,118)+line(356,y,756,y,C.ink,1.9);
 p+=tt(294,71,'R10',15,C.ink,'middle',650)+tx(294,y+32,F(r)+' 欧姆',14,r===1000?C.teal:C.orange,'middle',650);
 p+=pin(463,y)+line(463,y,463,115,C.ink,1.9)+line(446,115,480,115,C.ink,2.3)+line(446,122,480,122,C.ink,2.3)+line(463,122,463,149,C.ink,1.9)+ground(463,149)+tt(488,121,'C13',14,C.ink,'start',600)+tx(488,140,'10 纳法',13,C.grey);
 p+=pin(615,y)+`<g transform="translate(615 95) rotate(90)">${resistor(0,0,54)}</g>`+ground(615,149)+tt(636,121,'R11',14,C.ink,'start',600)+tx(636,140,'1 兆欧',13,C.grey);
 p+=tt(544,80,'SOIL_ADC',15,C.teal,'middle',650)+pinLabel(757,66,'U1.7 · 模拟输入','STM32G030F6P6',165);
 return p;
}
function analogPage(){
 const row=D.measure.analog[sel.analog],q=row.typical,r=row.nominal,freq=sel.frequency;
 let p=soilDiagram(r)+rectHead(14,193,932,327,freq?'幅频响应 · 正弦小信号':'阶跃响应 · 输入 3.3 伏特',freq?'216 POINTS':'12,069 POINTS');
 const x0=87,xmax=918,y0=260,ymax=469;
 const X=t=>x0+(freq?(Math.log10(t)-2)/(Math.log10(2e6)-2):t/120)*(xmax-x0);
 const Y=t=>ymax-(freq?(t+56)/56:t/3.6)*(ymax-y0);
 const xt=freq?[100,1000,10000,100000,1000000,2000000]:[0,20,40,60,80,100,120],yt=freq?[0,-14,-28,-42,-56]:[0,.8,1.6,2.4,3.2];
 for(let v of xt)p+=line(X(v),y0,X(v),ymax,'#e2e9e6')+tt(X(v),489,freq?(v>999?fmt(v/1000)+'k':v):v,12,C.grey,'middle');
 for(let v of yt)p+=line(x0,Y(v),xmax,Y(v),'#dfe6e3')+tt(x0-13,Y(v)+4,v,13,C.grey,'end');
 p+=line(x0,y0,x0,ymax,'#93a6a2')+line(x0,ymax,xmax,ymax,'#93a6a2')+tx(33,250,freq?'增益 / 分贝':'输出 / 伏特',12,C.sub)+tx(500,511,freq?'频率 / 赫兹（对数刻度）':'时间 / 微秒',12,C.sub,'middle');
 if(!freq)p+=line(x0,Y(3.3),xmax,Y(3.3),C.grey,1.1,'5 4');
 for(let b of D.measure.analog.filter(t=>t!==row).concat(row)){
  const pts=(freq?b.typical.ac:b.typical.trace).filter(([t,v])=>freq||t<=120.2).map(([t,v])=>[X(t),Y(v)]);
  p+=points(pts,b===row?C.teal:b.actual?C.blue:'#c3d2cc',b===row?3:b.actual?2:1.25)
 }
 const t=freq?q.pole:q.tau*1e6,v=freq?20*Math.log10(q.voltage/3.3)-3.01029996:q.voltage*(1-Math.exp(-1));
 const lx=Math.min(X(t)+16,xmax-198),ly=freq?Y(v)+15:Y(v)+9;
 p+=line(X(t),Y(v),X(t),ymax,C.sand,1.3,'5 4')+circ(X(t),Y(v),5,C.gold,C.ink,1.1);
 p+=box(lx,ly,188,48,'#fffae9','#e4c35f',1,2)+tx(lx+12,ly+19,freq?'单极点截止频率':'达到稳态值的 63.2%',12,C.sub)+tx(lx+12,ly+38,freq?f(t/1000,3)+' 千赫兹':f(t,4)+' 微秒',15,C.ink,'start',650);
 const main=chart('探头输入滤波','模拟电路　 /　ngspice 47 · 标称值与容差扫描',tabs('frequency',['阶跃','频响'])+choose('analog',D.measure.analog.map(o=>F(o.nominal)+' 欧姆'+(o.actual?' · 原设计':'')),sel.analog,'选择串联电阻'),svg(p,960,531,'探头分压滤波原理与仿真响应'),leg([[C.teal,'当前串联电阻'],...(row.actual?[]:[[C.blue,'原设计']]),['#becfc8','其他选值'],[C.gold,'特征点','box']],'理想电压源 · 未接入采样负载'));
 let options=[0,1,2,3,4,5,6];
 let table1=dock('电阻扫描 · 最坏工况','7 × 9 组　 /　可点击选值',['串联电阻（欧姆）','最大衰减','时间常数（微秒）','保守上界（微秒）','判定'],options.map(i=>{
   const q=D.measure.analog[i];return {key:'analog',v:i,active:i===sel.analog,cells:[num(F(q.nominal))+(q.actual?'　原设计':''),num(f(q.loss*100,5)+'%',q.loss>.0015?'bad':''),num(f(q.tau*1e6,4)),num(f(q.upper*1e6,3),q.upper>.000015?'bad':''),verdict(q.ok)]}
 }),'tall');
 let info=insp('滤波约束','R10 / C13',side('标称时间常数',hero(f(q.tau*1e6,4),'微秒',verdict(row.ok,'符合试验目标','超出目标'),row.ok?'good':'bad'),
  kv('解析计算',num(f(q.analytic*1e6,4))+' 微秒'),kv('稳态输出',num(f(q.voltage,6))+' 伏特'),kv('截止频率',num(f(q.pole/1000,3))+' 千赫兹')),
  side('最坏工况',kv('直流衰减',num(f(row.loss*100,5)+'%',row.loss>.0015?'bad':'good')+' / 0.15%'),
  kv('时间上界',num(f(row.upper*1e6,3),row.upper>.000015?'bad':'good')+' / 15 微秒'),
  para('时间常数用两只电阻的并联等效值计算。保守上界只取串联电阻最大值与电容最大值的乘积。')),
  side('试验模型',code('τ = (R10 ∥ R11) × C13\n损失 = R10 / (R10 + R11)\n上界 = R10_max × C13_max'),
    proofButton('ProbeInput::resistor'+r+'Upper','展开保守上界检查'),model('circuit/ProbeInput.sysml','查看滤波约束'),ref('suite/raw/spice/rain.cir','查看仿真电路输入')),
  note('试验假设','电阻取 ±1%，电容假设 ±20%。0.15% 和 15 微秒是研究目标，尚未经项目批准。未计入信号源内阻和采样保持电路。'));
 setOutput('探头输入',row);return split(main+table1,info)
}
function bridgeOverview(t,b){
 let p=rectHead(14,4,932,204,'差分输入 · 桥路平衡等效','J7   →   U2');
 const y=125;
 p+=box(35,65,126,112,'#f4f7f6','#aabbb6')+tx(98,94,'电桥等效源',14,C.ink,'middle',650)+tx(98,119,'两臂各 545 欧姆',12,C.grey,'middle')+tx(98,144,fmt(b.drive*1000,3)+' 毫伏',14,C.teal,'middle',600)+tx(98,163,'3.3 伏特激励',12,C.grey,'middle');
 for(let [j,a] of [[0,84],[1,159]]){
    p+=line(161,a,245,a,C.ink,1.8)+tt(197,a-9,j?'SIG_N':'SIG_P',12,C.ink,'middle')+resistor(245,a,83)+tx(286,a-16,j?'R8 · 100 欧姆':'R9 · 100 欧姆',12,C.ink,'middle',550)+line(328,a,492,a,C.ink,1.8)+pin(361,a);
    p+=tt(470,a-9,j?'AINN':'AINP',12,C.teal,'middle')
 }
 p+=line(361,84,361,117,C.ink,1.9)+line(347,117,375,117,C.ink,2.2)+line(347,125,375,125,C.ink,2.2)+line(361,125,361,159,C.ink,1.9)+tx(383,126,'C12 · 10 纳法',12,C.sub);
 p+=box(492,62,117,117,C.ink)+tt(550,95,'HX711',18,'white','middle',700)+tx(550,117,'A 通道',13,'white','middle',600)+tx(550,141,'128 倍',15,C.gold,'middle',650)+tx(550,162,'有符号 24 位',12,'#d0ded9','middle');
 const X=x=>660+x/90*256,Y=y=>116-y/Math.max(.0036,Math.abs(b.drive)*1.13)*56;
 p+=tx(655,58,'输入压差 · 毫伏',12,C.grey)+line(660,68,660,177,C.line)+line(660,Y(0),916,Y(0),C.line,1.1,'3 3')+line(660,177,916,177,C.line);
 for(let x of [0,30,60,90])p+=tt(X(x),195,x,12,C.grey,'middle');
 p+=points(b.trace.filter(pt=>pt[0]<=90).map(([t,v])=>[X(t),Y(v)]),C.teal,2.35)+tx(916,58,sign(b.drive*1000,3),13,C.teal,'end',650)+tx(918,194,'微秒',11,C.grey,'start');
 return p;
}
function mixedPage(){
 const t=D.measure.mixed[sel.mixed],o=t.observed,b=D.bridges.find(z=>z.id===t.channel),events=t.events;
 const starts=events.filter(q=>q[1]==='SCK'&&q[2]===1).map(x=>x[0]),reads=events.filter(q=>q[1]==='SAMPLE');
 const stop=events.find(q=>q[1]==='WORD')[0];
 let p=bridgeOverview(t,b)+rectHead(14,222,932,295,'串行读出 · 本帧数据与下帧配置','U2   →   U1');
 const a=-.6*(o.highMax+o.low)/1000, end=(stop+250)/1000,X=x=>119+(x-a)/(end-a)*796;
 const last=starts[24],y=303;
 if(last)p+=box(X(last/1000)-2,272,919-X(last/1000),175,'#fff3c7');
 for(let j=0;j<starts.length;j++){
   let x=X(starts[j]/1000);
   p+=line(x,279,x,442,j%4===0?'#b2c4be':'#e2ebe7',1)+tt(x,279,j+1,12,C.grey,'middle');
 }
 p+=tt(32,321,'HX_SCK',14,C.ink,'start',650)+tt(32,385,'HX_DOUT',14,C.ink,'start',650)+tx(32,427,'采样值',13,C.grey);
 p+=points(stepPlot(events,'SCK',X,339,39,0,a,end),C.blue,1.65)+points(stepPlot(events,'DOUT',X,397,39,1,a,end),C.teal,2.25);
 for(let j=0;j<reads.length;j++){
  let [time,_,v]=reads[j],x=X(time/1000);
  let mismatch=t.bits[j]!==t.word.toString(2).padStart(24,'0')[j],col=mismatch?C.red:C.ink;
  p+=circ(x,397-v*39,3.2,mismatch?C.red:C.gold,C.ink,.8)+box(x-9,410,18,23,mismatch?'#fae3df':v?'#d2ece3':'#edf2ef','none',0,2)+tt(x,427,v,15,col,'middle',650)
 }
 let suffix=({25:'下帧 A 通道 · 128 倍',26:'下帧 B 通道 · 32 倍',27:'下帧 A 通道 · 64 倍'})[o.clocks]||'脉冲数超出协议范围';
 p+=line(15,451,945,451)+tx(34,479,'理想量化码',13,C.grey)+tt(34,501,t.signed,19,C.ink,'start',650)+arrow(175,485,212,485);
 p+=tx(239,479,'仿真读回',13,C.grey)+tt(239,501,o.readback,19,o.readback===t.signed?C.teal:C.red,'start',650);
 p+=tx(406,478,'取样偏移',13,C.grey)+tx(406,501,fmt(o.sample/1000,3)+' 微秒',16,o.sample<100?C.red:C.ink,'start',600);
 p+=tx(923,479,o.clocks+' 个脉冲',13,C.grey,'end')+tx(923,501,suffix,15,o.clocks===25?C.ink:C.red,'end',600);
 let main=chart('桥式测力采集','混合信号　 /　差分滤波 → 理想量化 → 串行读回',selector('mixed'),svg(p,960,530,'桥路输入、实际仿真波形及二十四位读回'),leg([[C.blue,'时钟'],[C.teal,'数据'],[C.gold,'读数时刻','box'],['#ead080','下帧配置','box']],'当前增益固定为 128 倍'));
 const miss=names=>t.failed.some(q=>names.includes(q));
 const rows=[
   ['差分输入',num(sign(t.input*1000,5))+' 毫伏','±12.890625 毫伏',verdict(!miss(['Range']))],
   ['共模电压',num(f(t.common,3))+' 伏特','1.2 至 2.0 伏特',verdict(!miss(['CommonLow','CommonHigh']))],
   ['读出时钟',num(o.clocks)+' 个','协议 25 至 27 个，项目要求 25 个',verdict(!miss(['NextGain','ClockMin','ClockMax']))],
   ['时序与读回',num(o.readback)+' 码','偏移 ≥ 0.1 微秒，读数与预期一致',verdict(!miss(['HighMin','HighMax','Low','Ready','Sample','Code']))]
 ];
 let side1=insp('采集判定','HX711',side(testNames[t.name],hero(sign(t.input*1000,3),'毫伏',verdict(t.ok,'通过','触发约束'),t.ok?'good':'bad'),
    kv('有符号码',num(o.readback)),kv('模拟前端时间常数',b.tau?num(f(b.tau*1e6,4))+' 微秒':'空载无阶跃'),kv('本例断言',num(12-t.failed.length)+' / 12 满足')),
    side('数据与配置分开判断',para('前 24 个上升沿读出本次结果。总脉冲数决定下次通道和增益，读数正确也可能选错下次配置。'),
      kv('时钟高电平',num(fmt(o.highMax/1000,3))+' 微秒'),kv('时钟低电平',num(fmt(o.low/1000,3))+' 微秒'),kv('就绪至首个时钟',num(fmt(o.ready/1000,3))+' 微秒')),
    side('覆盖情况',passing('mixed',t),proofButton('BridgeReadout0'+(sel.mixed>=10?2:1)+'::'+(t.assertions.find(z=>!z.ok)||t.assertions.find(z=>z.metric==='Code')).k,'查看本例数值代入'),model('circuit/BridgeReadout0'+(sel.mixed>=10?2:1)+'.sysml','打开混合信号断言'),ref('suite/raw/logic/workbench.sv','查看串行收发模型')),
    note('模型边界','电桥按 TAL220B 的标称参数等效。量化与串行信号使用行为模型，未模拟芯片噪声、数字滤波延迟或固件指令周期。'));
 setOutput('测力采集',{test:t,bridge:b});return split(main+dock('混合信号核查','模拟与数字观测共 12 项判据',['检查项','本帧观测','条件','结果'],rows),side1)
}
