function stepDraw(t){
 const events=t.events,o=t.observed,begin=events.find(e=>e[1]==='STEP'&&e[2]===1)[0];
 let X=x=>65+(x+3)/14*333;let g='';
 for(let i=-2;i<=10;i+=2)g+=line(X(i),26,X(i),193,i===0?'#8daaa2':'#e2e9e6',1,i===0?'4 3':'')+tt(X(i),213,i,12,C.grey,'middle');
 g+=line(65,193,398,193,C.ghost)+tx(396,231,'时间 / 微秒',12,C.grey,'end');
 for(let [name,y,col,orig] of [['STEP',82,C.teal,0],['DIR',132,C.blue,0],['nEN',180,C.ink,1]]){
    g+=tt(10,y-10,name,14,col,'start',600)+points(stepPlot(events,name,X,y,29,orig,-3,11,begin),col,2.5);
 }
 const high=o.high/1000,period=o.period/1000;
 g+=box(X(0),53,X(high)-X(0),29,'#177e6120')+box(X(period),53,X(high)-X(0),29,'#177e6120');
 g+=lineMark(X(0),X(period),31,'周期 '+fmt(period)+' 微秒',C.ink,5)+circ(X(0),53,4,C.gold,C.ink)+circ(X(period),53,4,C.gold,C.ink);
 return svg(g,414,240,'由数字仿真边沿日志绘制的步进、方向与使能时序')
}
function soilDraw(row,alt){
 const X=t=>44+t*350/60,Y=u=>192-u*149/3.3;
 let g=tx(12,18,'输出 / 伏特',12,C.grey)+line(X(0),192,X(60),192,C.ghost);
 for(let t of [0,10,20,30,40,50,60])g+=line(X(t),37,X(t),192,'#e1e8e6')+tt(X(t),212,t,12,C.grey,'middle');
 for(let v of [0,1,2,3.3])g+=line(X(0),Y(v),X(60),Y(v),v===3.3?'#acbcb8':'#dce6e2',1,v===3.3?'4 4':'')+tt(34,Y(v)+4,v,12,C.grey,'end');
 g+=tx(395,231,'时间 / 微秒',12,C.grey,'end');
 for(let [q,c]of [[alt,C.orange],[row,C.teal]]){
    let data=q.typical.trace.filter(x=>x[0]<=60.1).map(([t,v])=>[X(t),Y(v)]);
    g+=points(data,c,q===row?2.6:1.9,'none',q===row?'':'stroke-dasharray="6 3"');
 }
 const tau=row.typical.tau*1e6,x=X(tau),y=Y(row.typical.voltage*(1-Math.exp(-1)));
 g+=line(x,y,x,Y(0),C.sand,1.2,'4 3')+circ(x,y,4.5,C.gold,C.ink)+tx(x+10,y+31,'达到稳态的 63.2%',13,C.ink,'start',600);
 g+=line(161,14,181,14,C.teal,2.5)+tx(188,18,'1 千欧',13,C.teal)+line(279,14,301,14,C.orange,2,'6 3')+tx(308,18,'1.5 千欧',13,C.orange);
 return svg(g,414,240,'探头输出的标称阶跃波形与电阻增大后的仿真波形')
}
function bridgeDraw(t){
 const X=x=>69+x*328/20.5;
 let g=tx(10,17,'数据与时钟　·　前 10 位',13,C.sub,'start',550);
 for(let i=0;i<=10;i++)g+=line(X(2*i),34,X(2*i),193,'#e2e9e6')+tt(X(2*i),211,i*2,12,C.grey,'middle');
 for(let [name,y,col]of [['SCK',85,C.blue],['DOUT',136,C.teal]]){
    g+=tt(10,y-11,name,14,col,'start',600)+points(stepPlot(t.events,name,X,y,30,name==='DOUT'?1:0,0,20.5,10),col,2.2)
 }
 g+=tx(10,172,'读回',13,C.ink)+line(69,193,397,193,C.ghost)+tx(397,231,'时间 / 微秒',12,C.grey,'end');
 const bits=t.events.filter(e=>e[1]==='SAMPLE').slice(0,10);
 for(let [time,k,v]of bits){
   let x=X((time-10)/1000);
   g+=circ(x,136-30*v,3.5,C.gold,C.ink,1)+box(x-11,153,22,27,v?'#d2ede3':'#eef3f1')+tt(x,172,v,15,C.ink,'middle',650)
 }
 return svg(g,414,240,'称重接口前十位的实际仿真输出、时钟和采样结果')
}
function summaryPage(){
 let s=D.audit.circuits.scenarios,a=D.measure.analog.find(v=>v.actual),alt=D.measure.analog[4],t=D.measure.digital[0],b=D.measure.mixed[0],fail=D.measure.mixed[19];
 const series=[
    ['digital','数字','步进驱动时序','U1 → DRV8825','步进频率',F(1e6/t.observed.period,2),'千赫兹',stepDraw(t),
       '高、低电平各 3 微秒，满足 4 微秒最小周期。',
       '高、低电平各 1.9 微秒，合计 3.8 微秒。单段达标，周期过短。',2],
    ['analog','模拟','探头输入滤波','J8 → R10 / C13 → U1','标称时间常数',f(a.typical.tau*1e6,4),'微秒',soilDraw(a,alt),
       '原设计保守上界 '+f(a.upper*1e6,2)+' 微秒，最坏稳态损失 '+f(a.loss*100,4)+'%。',
       '串阻改为 1.5 千欧，上界 '+f(alt.upper*1e6,2)+' 微秒，超过本次设定的 15 微秒。',4],
    ['mixed','数模混合','电桥测力采集','J7 → HX711 → U1','有符号读回值',F(b.observed.readback),'码',bridgeDraw(b),
       '输入 +3.3 毫伏，以 25 个脉冲读出，下一帧维持 128 倍。',
       '在时钟上升后 50 纳秒采样，读成 '+F(fail.observed.readback)+'。采样和数据校验都失败。',19]
 ];
 const cards=series.map(([k,kind,title,net,label,val,unit,img,ok,bad,n],idx)=>`<article class="benchCard">
   <div class="benchBar"><b>0${idx+1}</b><span>${kind}</span><span>${net}</span></div>
   <h2>${title}</h2><div class="benchNum"><span>${label}</span><b>${val}</b>${unit}</div>
   <div class="microGraph">${img}</div>
   <div class="benchCopy"><div><b>设计工况</b><p>${ok}</p></div><div><b>反例</b><p>${bad}</p></div></div>
   <div class="benchFoot">${set('benchCase',k+':'+(k==='analog'?2:0),'查看波形 '+ic('next'),false,'switchlink')}${set('benchCase',k+':'+n,'打开反例 '+ic('next'),false,'switchlink')}<span>${s[k].passing} 满足　·　${s[k].failing} 触发</span></div>
 </article>`).join('');
 const all=Object.values(s).reduce((a,b)=>a+b.total,0),yes=Object.values(s).reduce((a,b)=>a+b.passing,0);
 const head=`<div class="banner"><div class="bannerName"><h1>三类电路验证</h1><span>Rainlily R1.2　/　四工位控制板　·　设计工况与反例</span></div><div class="bannerNums"><div><b>${all}</b>组用例</div><div><b>${yes}</b>满足条件</div><div><b>${all-yes}</b>按预期触发</div></div></div>`;
 const foot=`<div class="summaryFoot"><span class="barMark"></span><span>仿真与行为模型　 /　无实物测量</span><span>ngspice 47　·　Vivado Simulator 2025.1</span><span class="grow"></span><span>电路断言 480 条　·　两工具判定一致</span>${set('proofFocus',quickChecks[2][1],'查看断言'+ic('next'),false,'switchlink')}</div>`;
 setOutput('三类电路',{groups:s,results:Object.fromEntries(Object.entries(D.measure).map(([k,x])=>[k,x.map(({name,ok,failed})=>({name,ok,failed}))]))});
 return `<section class="summaryPage">${head}<div class="benchGrid">${cards}</div>${foot}</section>`
}
