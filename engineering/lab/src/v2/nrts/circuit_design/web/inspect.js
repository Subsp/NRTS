const stages={all:'全部',model:'建模',layout:'布局',routing:'布线',electrical:'电气',native:'原生',diagnostic:'诊断',failed:'异常'};
function otherCase(){
 const target={M01:['M01X','查看 100 皮法反例'],M01X:['M01','回看 70 皮法基线'],M01R:['M01X','对照调整前的超限记录'],A01:['A01G','对照指定增益 16 倍'],A01G:['A01','回看自选增益']}[key];
 return (x.repairPlan?`<div style="margin-top:12px">${btn('repair','复核调阻建议','sim','btn primary')}</div>`:'')+(target?`<button style="margin-top:10px" class="link" data-go="${target[0]}/sim">${ic('arrow')}${target[1]}</button>`:'')
}
function diagnostic(){
 const c=x.checks,n=x.native;
 if(c.blockingFailed)return `<div class="callout negative">${c.blockingFailed} 条阻断约束未通过。该修订没有可交付的板图工程。${btn('faults','定位未通过的约束','arrow','link')}</div>`;
 if(!n)return '<div class="callout">本次没有原生回读记录。</div>';
 if(!c.diagnosticFailed)return '<div class="callout">已生成待复核的候选工程。请复核器件、机械条件与仿真假设。</div>';
 return `<div class="callout"><b>待复核 · 跨图比较</b><br>${n.comparisonRows==null?'试验接口未返回结果。':'试验接口报告 '+n.comparisonRows+' 项差异。'}分别导出两份网表与模型逐脚核对，差异 ${n.summary.mismatches} 项。${btn('diagnostic','查看诊断详情','arrow','link')}</div>`
}
function coverage(){
 const c=x.checks,f=c.blockingFailed||0,pass=c.passed;
 return box('两套内核复核',kv('结论一致',c.agreed+' / '+c.checked,c.agreed===c.checked?'ok':'fault')+
 `<div class="fillbar"><i style="width:${100*pass/c.checked}%"></i><i class="gold" style="width:${100*c.diagnosticFailed/c.checked}%"></i></div>`+
 kv('满足约束',pass,'ok')+kv('阻断失败',f,f?'fault':'ok')+kv('诊断异常',c.diagnosticFailed,c.diagnosticFailed?'warn':'ok'))
}
function reception(){
 const n=x.native?.summary,g=x.geometry;
 const tile=(name,num)=>`<div><span class="big ${num===0?'ok':'fault'}">${num}</span><small>${name}</small></div>`;
 let m= n?`<div class="tiles">${tile('原理图违规',n.schematic)}${tile('板图违规',n.board)}${tile('未布通',n.unconnected)}</div>`+
 kv('逐脚核对',x.native.pins+' / '+x.info.ports)+(x.native.grouped?kv('分组核对 · 图 / 板',x.native.grouped.sch.assignments+' / '+x.native.grouped.pcb.assignments+' 脚'):'')+kv('回读几何差异',n.importDifferences+' 项'):'<p class="dim">尚未通过原生回读。</p>';
 return box('原生工程复查',m+`<div style="height:7px"></div>`+diagnostic())+
 (g&&tab==='board'?box('布线条件',kv('默认线宽',fmt(x.design.trace)+' 毫米')+kv('最小允许间距',fmt(x.design.gap)+' 毫米')+kv('铜到板边',fmt(g.minimum.edge?.mm)+' 毫米')+kv('禁布区 / 固定器件',x.info.keepouts+' / '+x.info.explicitLocks)):box('接线',kv('已连接',x.info.connectedPins+' 脚')+kv('有意留空',(x.info.ports-x.info.connectedPins)+' 脚')+kv('标称参数',x.info.nominalParameters+' 个')))
}
function history(){
 const a=x.receipt?.attempts||[];
 return box('生成记录',kv('提案来源',a.length?'实时工程智能体':x.receipt?.protected?'只读原板':'本地模型')+
 (a.length?kv('提案轮次',a.length+' 轮')+kv('模型等待',a.reduce((z,v)=>z+v.seconds,0).toFixed(1)+' 秒'):'')+
 kv('本机执行',x.host.seconds.toFixed(1)+' 秒')+'<div class="divider"></div><ol class="steps">'+
 x.host.actions.map(v=>`<li><b>${v.receipt}</b><span class="grow"><strong>${E(v.label)}</strong><small class="mono">${E(v.resultHash.slice(0,12))}</small></span><span class="num">${v.seconds.toFixed(1)} s</span></li>`).join('')+
 '</ol><div style="height:14px"></div>'+btn('request','查看原始需求','doc','link'))
}
function inspect(){
 const title={board:'工程复核',sheet:'连线复核',model:'模型定位',sim:'试验台架',checks:'断言复核',files:'工程交接'}[tab];
 let html=`<div class="panelTitle"><span>${title}</span><small class="mono">${key}</small></div>`;
 if(['board','sheet','model'].includes(tab)){
  if(sel)html+=terminals();
  if(tab==='model'){
   html+=box('系统模型',kv('部件 / 引脚',x.info.parts+' / '+x.info.ports)+kv('实际连接',x.info.connectedPins+' 条')+
   kv('设计结构断言',x.host.actions[0].summary.assertions+' 条')+kv('实测规则',x.checks.checked+' 条')+
   '<p class="dim mini">点击引脚行最右侧的符号可定位连接。规则明细可跳转到对应的可执行断言。</p>'+
   '<div style="height:10px"></div>'+btn('edit','编辑模型副本','edit','link'))
  }else if(!sel)html+=reception();
  html+=netBox()+(!sel&&tab!=='model'?box('电气覆盖',kv('已执行',x.simulate.checks.length+' 项')+`<button class="link" data-go="${key}/sim">${ic('sim')}查看台架与边界</button>`+otherCase()):'');
  if(sel&&tab!=='model')html+=reception()
 }else if(tab==='sim'){
  const s=x.simulate;
  html+=box('电气约束',kv('仿真器',s.simulator?.name||'未调用')+kv('测量通过',s.checks.filter(c=>c.ok).length+' / '+s.checks.length)+kv('台架运行',s.runs+' 次')+(s.goals?kv('显式目标已计算',s.evaluatedGoals+' / '+s.goals):kv('试验来源','器件自动台架'))+otherCase());
  if(s.unverified.length)html+=box('未覆盖',`<div class="callout">${s.unverified.map(E).join('<br>')}</div>`);
  if(s.scope.length)html+=box('建模范围',s.scope.map(t=>`<p>${E(t)}</p>`).join(''));
  html+=box('仿真边界',s.notes.map(t=>`<p class="dim">${E(t)}</p>`).join('')+'<p class="dim">数值来自当前试验条件。需另行确认实物误差、噪声、寄生参数与环境影响。</p>');
  html+=box('记录',dl(key,'simulation.json','下载仿真结果')+dl(key,'','下载含台架的项目包'))
 }else if(tab==='checks'){
  const c=x.checks.verdicts[ruleIx];
  html+=coverage();
  if(c)html+=box(c.label,kv('测量',fmt(c.measured)+' '+c.unit)+kv('要求',c.limit)+kv('当前内核',c.toolkit)+kv('接收端',c.receiver)+
  (c.detail?`<p class="dim">${E(c.detail)}</p>`:'')+
  `<div class="codeQuoted" style="margin:10px 0"><span class="mono">${E(x.evidence.split('\n')[c.line-1]?.trim())}</span></div><button class="link" data-evidence="${c.line}">${ic('model')}定位断言 · 第 ${c.line} 行</button>`);
  html+=box('判定说明',diagnostic()+otherCase())+box('来源',dl(key,'CircuitEvidence.sysml','下载本次证据模型')+dl(key,'UnifiedRules.sysml','下载统一规则库'))
 }else{
  html+=box('管理端接口',kv('状态','未绑定 · 待人工复核')+kv('原件写入','禁止')+kv('自动发布','禁止')+kv('修订',x.handoff.revision,'mono')+'<p class="mini dim">接收端可用提交摘要、来源图和逐脚身份重新绑定。当前没有写入管理平台。</p>'+dl(key,'handoff.json','下载交接记录'))+history()
 }
 $('.inspect').innerHTML=html;
 if($('#findNet')){$('#findNet').oninput=e=>{query=e.target.value;filterNets()};filterNets()}
}
