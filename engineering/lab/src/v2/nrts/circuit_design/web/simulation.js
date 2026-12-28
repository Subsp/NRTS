const ink=['#0e7a65','#cf6d1d','#285f99','#6c419a','#b74051'];
function chart(p,idx){
 const samples=p.data,log=p.log?Math.log10:x=>x,
 xs=samples.map(r=>log(r[0])),ys=samples.flatMap(r=>r.slice(1)),lo=Math.min(...xs),hi=Math.max(...xs),low=Math.min(...ys),high=Math.max(...ys);
 const ypad=Math.max((high-low)*.065,.00001),bot=low-ypad,top=high+ypad;
 const X=a=>62+(a-lo)*622/(hi-lo||1),Y=b=>230-(b-bot)*190/(top-bot);
 const line=(x,y,a,b,s='#dce5e2')=>`<path d="M${x} ${y}L${a} ${b}" stroke="${s}" stroke-width="1" fill="none"/>`;
 const word=(x,y,v,align='middle')=>`<text x="${x}" y="${y}" fill="#536966" font-size="12" text-anchor="${align}">${E(v)}</text>`;
 let svg=word(62,19,p.y,'start')+word(684,275,p.x+(p.log?' · 对数坐标':''),'end');
 const labels=v=>Math.abs(v)<.0003?'0':Math.abs(v)>=1000000?fmt(v/1e6,2)+'M':Math.abs(v)>=1000?fmt(v/1000,2)+'k':Math.abs(v)<.001&&v?v.toExponential(1):fmt(v,3);
 for(let i=0;i<=5;i++){const v=low+(high-low)*i/5;svg+=line(62,Y(v),684,Y(v))+word(54,Y(v)+4,labels(v),'end');if(high===low)break}
 const n=p.log?Math.max(2,Math.min(9,Math.round(hi-lo))):6;
 for(let i=0;i<=n;i++){const v=lo+(hi-lo)*i/n;svg+=line(X(v),40,X(v),230)+word(X(v),250,labels(p.log?10**v:v))}
 svg+=line(62,40,62,230,'#859997')+line(62,230,684,230,'#859997');
 p.names.forEach((name,i)=>{
 const pts=samples.map((r,j)=>X(xs[j]).toFixed(2)+','+Y(r[i+1]).toFixed(2)).join(' ');
 svg+=`<polyline points="${pts}" stroke="${ink[i%ink.length]}" stroke-width="2.45" fill="none" stroke-linecap="round" stroke-linejoin="round" />`
 });
 return panel(p.label,`<div class="plot" data-plot="${idx}"><svg viewBox="0 0 720 282" class="mono" aria-label="${E(p.label)}" role="img">${svg}<line class="cursor" x1="62" x2="62" y1="39" y2="230" opacity="0" stroke="#9a701a" stroke-dasharray="4 3"/></svg><div class="plotLegend">${p.names.map((name,i)=>`<span><b style="background:${ink[i%ink.length]}"></b>${E(name)}</span>`).join('')}</div></div>`,`<small class="axis" data-index="${idx}">${samples.length} 个显示点 · 移动指针读数</small>`)
}
document.addEventListener('pointermove',e=>{
 const plot=e.target.closest?.('[data-plot]');if(!plot||!x)return;
 const p=x.simulate.plots[+plot.dataset.plot],svg=$('svg',plot),samples=p.data,
 cur=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse()).x,
 fx=p.log?Math.log10:v=>v,min=fx(samples[0][0]),max=fx(samples.at(-1)[0]),at=r=>62+(fx(r[0])-min)*622/(max-min||1);
 const r=samples.reduce((a,b)=>Math.abs(at(a)-cur)<Math.abs(at(b)-cur)?a:b),k=at(r),c=$('.cursor',plot);
 c.setAttribute('x1',k);c.setAttribute('x2',k);c.setAttribute('opacity',1);
 $('.axis',plot.parentElement).textContent=fmt(r[0],5)+' '+p.x.split('·').at(-1).trim()+'　'+p.names.map((s,i)=>s+' '+fmt(r[i+1],5)).join('　')
});
function simulation(){
 const s=x.simulate,f=s.facts,c=s.checks.filter(r=>!r.ok),items=[];
 const notes=(k,v,t,fail=false)=>`<div class="panel"><div class="label">${E(k)}</div><h2 class="${fail?'fault':''}">${E(v)}</h2><p>${E(t)}</p></div>`;
 if(x.receipt?.repair){
  const estimates=x.receipt.repair.changes,tries=x.receipt.verification;
  items.push(panel('调阻后复算 · 保持负载和速率',tabular(['网络','位号','原值 → 新值','−5% 时间','标称时间','+5% 时间'],estimates.map(e=>{
    const time=d=>tries.find(r=>r.resistanceDeltaPct===d)?.statuses.find(v=>v.label===e.signal+' 上升时间')?.measured;
    return `<tr><td>${E(e.signal)}</td><td>${E(e.ref)}</td><td class="mono">${e.oldOhms} → ${e.ohms} Ω</td>${[-5,0,5].map(v=>`<td class="num ok">${fmt(time(v),2)} ns</td>`).join('')}</tr>`
  }).join(''))+`<div class="pad"><p class="dim">已对标称值和两端阻值分别执行完整电气检查。只改变独立上拉电阻，未计线缆和控制器参数误差。</p></div>`))
 }
 if(c.length)items.push(`<div class="callout negative"><b>${c.length} 项超限</b>　${E(c.map(v=>v.label+' '+fmt(v.measured,3)+' '+v.unit).join('，'))}。本次工程导出已阻断。${otherCase()}</div>`);
 if(!s.checks.length)items.push(panel('未覆盖的电气行为',`<div class="pad"><p>${E(s.unverified.join(' ')||'当前模型没有可执行的电气台架。')}</p><p class="dim">几何连通性与电气性能分开记录，请从「规则检查」查看已执行的项目。</p></div>`));
 for(const [k,bus] of Object.entries(f))if(k.endsWith('Bus')){
 const [line,meta]=Object.entries(bus.lines)[0],limit=s.checks.find(q=>q.label===line+' 上升时间');
 items.push(`<div class="infoGrid">${notes(line+' 上升时间',fmt(meta.riseNs,3)+' ns','允许上限 '+(limit?.high??'—')+' 纳秒 · 30% 至 70%',limit&&!limit.ok)}${notes('总线负载',bus.pf+' pF',bus.hertz/1000+' 千赫兹 · 估计上限 '+fmt(meta.maxCapacitancePf,2)+' 皮法',bus.pf>meta.maxCapacitancePf)}</div>`)}
 const a=f.sineTest;
 if(a){
 const g=s.checks.find(c=>c.detail?.endsWith('· '+a.frequencyHz+' Hz')&&c.unit==='倍');
 items.push(`<div class="infoGrid">${g?notes(a.frequencyHz+' 赫兹 · 电压增益',fmt(g.measured,5)+' ×','要求 '+g.low+' 至 '+g.high+' 倍',!g.ok):notes('输入峰值',a.drivePeakMv+' mV','信号源内阻 '+a.sourceOhm+' 欧姆')}${notes('正弦输出峰值',fmt(a.outputPeakMv,3)+' mV','激励峰值 '+a.drivePeakMv+' 毫伏 · 负载 '+a.loadOhm+' 欧姆')}</div>`)}
 if(f.corners?.length)items.push(panel('小信号截止频率',tabular(['激励','测点','类型','通带参考幅值','截止频率'],f.corners.map(q=>`<tr><td>${E(q.source)}</td><td>${E(q.output)}</td><td>${q.kind==='lowpass'?'低通':'高通'}</td><td class="mono">${fmt(q.referenceGain,5)}</td><td class="num ok">${fmt(q.hertz,2)} Hz</td></tr>`).join(''))+'<div class="pad"><p class="dim">以通带参考幅值的 1/√2 为阈值，在对数频率轴上插值。</p></div>'));
 if(f.supply?.length)for(const t of f.supply)items.push(`<div class="infoGrid">${notes('电源电流',fmt(t.milliAmps,5)+' mA',t.source+' · '+t.volts+' 伏')}${notes('空载功耗',fmt(t.milliWatts,5)+' mW','标称参数 · 直流工作点')}</div>`);
 if(f.stages?.length)items.push(panel('运放各输出脚',tabular(['激励','条件','引脚','测点','相对输入增益 / 直流电压'],f.stages.flatMap(s=>s.outputs.map(o=>`<tr><td>${E(s.input)}</td><td>${s.at} ${s.mode==='ac'?'Hz':'V'}</td><td>${E(o.pin)}</td><td class="mono">${E(o.net)}</td><td class="num">${fmt(o.value,5)} ${s.mode==='ac'?'×':'V'}</td></tr>`)).join(''))));
 if(f.logic)items.push(panel('组合逻辑真值表',tabular(f.logic.columns.slice(1),f.logic.rows.map(row=>`<tr>${row.slice(1).map((n,i)=>`<td class="num ${i>=f.logic.inputs.length?'ok':''}">${n}</td>`).join('')}</tr>`).join('')),'<small>按实际管脚求解</small>'));
 items.push(...s.plots.map(chart));
 for(const [k,r] of Object.entries(f)){
 if(k.endsWith('Samples'))items.push(panel('四路静态扫压 · 3 伏端点',tabular(['输入','输入脚','源阻抗','脚上电压','理想码值','幅值误差'],r.channels.map(q=>`<tr><td>${E(q.input)}</td><td>${E(q.node)}</td><td>${q.sourceOhms} Ω</td><td>${q.volts} V</td><td class="mono">${q.code}</td><td>${q.gainErrorPct}%</td></tr>`).join(''))+`<div class="pad"><p class="dim">理想码宽 ${r.idealCodeWidthMv} 毫伏。按每次 ${r.clockCycles} 个总线时钟和台架开销估算，轮询约 ${fmt(r.schedulePerChannel,1)} 次/秒/路。未测量实际固件吞吐量。</p></div>`,`<small>共 ${r.points} 个输入点</small>`));
 if(k.endsWith('Angle'))items.push(panel('角度码换算 · 软件回读',tabular(['模拟输入码','回读码','角度'],r.examples.map(row=>`<tr>${row.map(v=>`<td class="mono">${fmt(v,5)}</td>`).join('')}</tr>`).join(''))+'<div class="pad"><p>未测量实际磁场、偏心误差与角度精度。</p></div>'))
 }
 if(s.checks.length)items.push(panel('台架测量',tabular(['项目','测量值','要求','结果'],s.checks.map(q=>`<tr><td><b>${E(q.label)}</b>${q.detail?`<br><small class="dim">${E(q.detail)}</small>`:''}</td><td class="mono">${E(fmt(q.measured,5))} ${E(q.unit)}</td><td class="mono">${q.low===q.high?E(q.low):E(q.low)+' ～ '+E(q.high)}</td><td>${q.ok?chip('通过','green'):chip('拦截','red')}</td></tr>`).join('')),btn('electrical','查看对应约束','model','link')));
 return '<div class="stack">'+items.join('')+'</div>'
}
