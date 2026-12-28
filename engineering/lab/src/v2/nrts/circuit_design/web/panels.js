function jump(pin){
 const [r,num]=pin.split('.'),n=part(r).pins[+num-1];
 sel=n?{net:n,pin}:{ref:r,pin};
 const arr=x.source.split('\n'),begin=arr.findIndex(l=>l.includes('part '+r+'[1]'));
 markLine=arr.findIndex((l,i)=>n?l.includes('connection wire_'+r+'_'+num+' connect'):i>begin&&l.includes('attribute intentionallyOpen'+num+' '))+1;
 sourceKind='source';go(key+'/model')
}
function showCode(line,kind){sourceKind=kind;markLine=line;go(key+'/model')}
function scrollCode(){
 const el=$('.codeLines .focus');if(el){const p=el.parentElement;p.scrollTop=el.offsetTop-p.offsetTop-p.clientHeight*.4}
}
function color(s){
 const tokens=String(s).split(/("(?:[^"\\]|\\.)*"|\/\/.*|\b(?:package|part|private|import|port|def|connection|connect|to|attribute|in|assert|constraint|true|false|Integer|Real|String|Boolean|LengthValue|TimeValue)\b)/g);
 return tokens.map((w,i)=>i%2?w.startsWith('"')?`<em>${E(w)}</em>`:w.startsWith('//')?`<span class="lit">${E(w)}</span>`:`<mark>${E(w)}</mark>`:E(w)).join('')
}
function codeView(){
 const items=x[sourceKind].trimEnd().split('\n');
 return `<div class="editPanel"><div class="toolbar wrap"><div class="seg">${[['source','器件和连接'],['evidence','实测断言']].map(([k,a])=>`<button class="${sourceKind===k?'on':''}" data-code="${k}">${a}</button>`).join('')}</div><div class="grow"></div>${btn('edit','编辑副本','edit','btn primary')}</div>
 <div class="codePanel"><div class="codeHeader"><span class="mono">${sourceKind==='source'?'Circuit.sysml':'CircuitEvidence.sysml'}</span><div class="grow"></div><small>${markLine?'定位到第 '+markLine+' 行　 /　':''}${items.length} 行</small></div>
 <div class="codeLines">${items.map((s,i)=>`<div class="${i+1===markLine?'focus':''}" data-line="${i+1}"><span class="lno">${i+1}</span><span>${color(s)}</span></div>`).join('')}</div></div>
 <div class="row between wrap"><small class="dim">SysML v2（Systems Modeling Language Version 2，系统建模语言第二版）</small>${dl(key,sourceKind==='source'?'Circuit.sysml':'CircuitEvidence.sysml','下载当前文件')}</div></div>`
}
function rulesPanel(){
 const c=x.checks,a=c.verdicts;
 const available=Object.keys(stages).filter(k=>k==='all'||k==='failed'||a.some(v=>v.stage===k));
 const filtered=a.map((q,i)=>[q,i]).filter(([q])=>ruleStage==='all'||(ruleStage==='failed'?!q.ok:q.stage===ruleStage));
 const b=a.filter(q=>q.blocking).length;
 return `<div class="stack"><div class="infoGrid"><div class="panel"><div class="label">阻断约束通过</div><h2 class="${c.blockingFailed?'fault':''}">${b-c.blockingFailed} / ${b}</h2><p>失败时停止导出工程。</p></div><div class="panel"><div class="label">诊断异常</div><h2 style="color:${c.diagnosticFailed?'#935c12':'#086c56'}">${c.diagnosticFailed}</h2><p>保留异常并要求复核。</p></div></div>
 <div class="row between wrap"><div class="seg">${available.map(k=>`<button class="${k===ruleStage?'on':''}" data-stage="${k}">${stages[k]}</button>`).join('')}</div><small class="dim">选择行可查看断言</small></div>
 ${(ruleStage==='diagnostic'||ruleStage==='failed')&&c.diagnosticFailed?'<div class="callout">跨图比较试验接口返回的板图侧数据为空。两份独立导出的原生网表、回读实体和系统模型有单独的核对记录，诊断异常仍保留。</div>':''}
 <section class="panel">${tabular(['阶段','约束','测量值','要求','状态','证据行'],filtered.map(([q,i])=>`<tr data-rule="${i}" tabindex="0" class="${i===ruleIx?'active':''}"><td class="dim">${stages[q.stage]}</td><td><b>${E(q.label)}</b></td><td class="mono">${E(fmt(q.measured))} ${E(q.unit)}</td><td class="mono">${E(q.limit)}</td><td>${q.ok?chip('通过','green'):q.blocking?chip('拦截','red'):chip('复核','amber')}</td><td><button data-evidence="${q.line}" class="link mono">${q.line} ${ic('open')}</button></td></tr>`).join('')||'<tr><td colspan="6" class="empty">无匹配规则</td></tr>')}</section>
 <p class="dim mini">两套内核独立求值。同为不满足，也会被记作结论一致。</p></div>`
}
function filesPanel(){
 const entries=[
 ['Board.epro2','可编辑的原理图和双层板',x.boardSvg],['Schematic.svg','原理图矢量图',true],['Board.svg','板图矢量图',x.boardSvg],
 ['Circuit.sysml','器件、端口与逐脚接线',true],['CircuitEvidence.sysml','由本次实测绑定的断言',true],['UnifiedRules.sysml','统一规则库',true],['物料与位置.csv','器件、封装与坐标',true],['逐脚对照.csv','含明确留空的引脚',true],['约束明细.csv','约束、测量与双端判断',true],
 ['proposal.json','电路提案',true],['netlist.json','模型网表',true],['physical-netlist.json','板图导出网表',x.native],['schematic-netlist.json','原理图导出网表',x.native],
 ['schematic-groups.net','按网络分组的原理图接点',x.native?.grouped],['physical-groups.net','按网络分组的板图接点',x.native?.grouped],
 ['repair-plan.json','仅更换上拉电阻的建议',x.repairPlan],['original.sysml','增补功耗判据前的模型',key==='A04'],
 ['simulation.json','台架条件、响应和边界',true],['geometry.json','几何测量与连通性',x.boardSvg],['editor.json','回读检查与逐脚记录',x.native],['host.json','本机工具回执',true],['handoff.json','工程管理交接包',true],['receiver.json','接收端模型回读',true],['generation.json','需求与提案回执',x.receipt],['SHA256SUMS.json','完整性校验清单',true]];
 return `<div class="stack"><section class="panel pad"><div class="row between wrap"><div><h2>${key} · ${x.boardSvg?'候选工程':'拦截记录'}</h2><p class="dim">独立副本　 /　 修订 ${x.revision.slice(0,12)}</p></div>${dl(key,'','下载全部','btn primary')}</div></section>${diagnostic()}
 <section class="panel">${tabular(['文件','内容',''],entries.filter(i=>i[2]).map(([f,t])=>`<tr><td class="mono">${E(f)}</td><td>${E(t)}</td><td>${dl(key,f,'下载')}</td></tr>`).join(''))}</section>
 <p class="dim mini">完整压缩包内含仿真输入与输出（若有）。文件名中的扩展名及专业术语见「使用说明及术语」。</p></div>`
}
