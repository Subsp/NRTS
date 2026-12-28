const agent=D.agent;
const notes=[
 ['原理图警告','91 条网格警告和 1 组悬空引脚，合计 92 条。','table','findings'],
 ['图板比较冲突','内置比较将 44 个网络的版图端显示为空。逐脚表与分网表独立核对一致。','page','nets'],
 ['短线枚举差异','存档有 753 段直线，编辑器返回 752 段。缺失短线位于过孔内。','short-info',''],
 ['固件与板卡绑定','历史修订版未与当前试验副本绑定。','page','events'],
 ['硬件验证','现有输入是虚拟台架资料，未实测实板和实际时序。','event-info',''],
 ['滤波试算限值','留量和滤波参数来自本轮试验假设，未列入批准要求。','page','input']
];
const actionList=(rows,cls='')=>`<div class="actionList ${cls}">${rows.map(([text,stat,a,v,i])=>btn(a,v,`<span>${E(text)}</span>${grow}<small>${E(stat)}</small>${ic('next',14)}`,i||null)).join('')}</div>`;
const clue=(a,v,text)=>btn(a,v,E(text),'doc','clue');
const agentName=`<h3 class="agentTitle"><i>N</i>工程智能体</h3>`;
const refName=p=>partName(p)+' '+p;
let liveMessages=[],running='',busy=false,draft='',mode='review',runStatus='',trialId='',unseen=false;
function summaryCard(){
 if(!agent)return '<p>当前试验没有加载智能体记录。</p>';
 return `<div class="userNote"><small>实测任务摘要</small><p>在隔离副本上消除板级违规，核对系统约束和工程交接条件。</p></div>
 ${agentName}<div class="message">
 <p>板级违规从 <b>${D.reports.Source.count} 项降到 ${D.reports.Candidate.count} 项</b>。重新导入和覆铜复核共四次，结果一致。</p>
 ${actionList([
   ['重算接地覆铜','127 → 4','phase-chat','Repour','layers'],
   ['避让两处定位孔','4 → 1','phase-chat','Route','trace'],
   ['补齐空白通道','1 → 0','phase-chat','Candidate','cable']
 ],'steps')}
 <p>改动 <b>6 段走线</b>，保留器件、网络、线宽和原有规则。两处最小净距都达到试验留量。</p>
 ${clue('page','routes','定位孔间距与原始走线')}
 <div class="notice"><b>待人工评审</b>原理图仍有 92 条警告。跨图比较与独立网表核对结果冲突，另有 1 段短线未被枚举。</div>
 <div class="buttons">${btn('review-issues','','待裁决项','list')}${btn('transcript','','实测原文','chat')}</div>
 </div>`
}
function inspector(info){
 const k=info.key;
 let heading='',body='',entries=[];
 if(info.type==='slot'){
  const c=D.cases[k],g=D.metrics[S.phase].geometry[c.net];
  heading=k?'通道配置线':'接口供电线';
  body=`<p>在电脑维护口 <b>J9</b> 的定位孔附近，核算从孔边到走线边缘的最短距离。</p>${detailDrawing(k,c.options[0],false,prior())}
  ${propTable([['原图网络',c.net],['原始净距',num(c.initialMm,6)+' 毫米'],['当前净距',num(g.gapMm,6)+' 毫米'],['下限',num(c.requiredMm,5)+' 毫米'],['当前裕量',num(g.marginMm*1000,3)+' 微米'],['已试算 / 可选',c.tested+' / '+c.feasible]])}`;
  entries=[['比较两档走线','避让试算','route-zone',k],['聚焦网络',c.net,'net',c.net],['查看坐标变动','6 段','table','diff']]
 }else if(info.type==='issue'){
  const r=current().violations[k];if(!r)return summaryCard();
  heading=violationLabel(r);const t=D.plot.traces[r.obj1],pt=r.position;
  body=`<p>${E(names[S.phase])} · 嘉立创专业版原生检查</p>${propTable([['类别',r.errorType],['对象',r.obj1Type||'图板核对'],['原生键',r.obj1||'整板'],['关联对象',r.obj2||'—'],['位置',pt.x||pt.y?num(pt.x*MM)+'，'+num(pt.y*MM)+' 毫米':'无几何位置'],['所属层',r.layerIds.map(l=>layerNames[l]||l).join('、')||'—'],...(issueGroup(r)==='socket'?[['原始间距',num(r.minDistance*.254,6)+' 毫米'],['要求间距',num(r.clearance*.254,5)+' 毫米']]:[])])}`;
  entries=[['查看同类问题','问题明细','table','violations'],...(t?[['查看所属网络',t[4],'net',t[4]]]:[]),['复核处理结果','四个阶段','table','summary']]
 }else if(info.type==='category'){
  heading=issueGroups[k];
  const title={ground:'接地层重算后，原有的覆铜间距问题全部消失。覆铜轮廓由嘉立创专业版产生。',open:'15 条未连接提示与 9 条飞线是两种计数。重新覆铜后两者都为零。',socket:'三个违规点分布在两个固定孔旁。供电线一侧的两段相邻走线共用一个转角。',identity:'原始引脚网表逐脚一致，但 58 个版图通道标识为空。只补齐通道，网表违规从 1 变为 0。'};
  body=`<p>${title[k]}</p>${propTable(checkRows(k).map((n,i)=>[names[phases[i]],n+' 项']))}`;
  entries=k==='socket'?[['放大接口供电线','电脑维护口','zone',0],['放大配置线','电脑维护口','zone',1]]:k==='identity'?[['对照网表','逐脚核对','page','nets']]:[['查看覆铜后结果','4 项','phase-chat','Repour']]
 }else if(info.type==='part'||info.type==='pin'){
  const [ref,pin]=k.split('.'),p=source.parts[ref],row=pin&&endpointBy(ref,pin),list=source.endpoints.filter(x=>x.ref===ref);
  const m=row&&source.modelMap.find(i=>i.ref===ref&&i.pin===pin);
  heading=refName(ref)+(pin?' · '+pin+' 脚':'');
  body=propTable([['原图值',p.value],['所在图页',p.sheet],['原理图定位','第 '+p.sheetLine+' 行'],['版图定位','第 '+p.layoutLine+' 行'],...(pin?[['引脚归网',row?.net||'未分配'],['原件记录','第 '+row?.line+' 行'],['模型归网',m?'第 '+D.membership[m.element]?.line+' 行':'范围外']]:[['归网引脚',list.filter(x=>x.net).length+' / '+list.length]])]);
  if(row)body+=`<details class="fold"><summary>端点和原生记录键</summary>${propTable([['原生焊盘键',JSON.stringify(row.key)],['归档成员',row.member],['模型元素',m?.element||'未进入网络模型'],['接收端标识',m?D.membership[m.element].runtimeId:'—']])}</details>`;
  entries=pin?[...(row.net?[['查看完整网络',row.net,'net',row.net]]:[]),['查看全部引脚',ref,'part',ref]]:list.map(x=>['引脚 '+x.pin,x.net||'未分配','choose-end',pinLink(x)]);
 }else if(info.type==='trace'||info.type==='net'){
  const t=info.type==='trace'?(prior()?D.plot:D.routed).traces[k]:null,n=t?t[4]:k;
  heading=netName(n)+' · '+n;
  const pins=source.networks[n]||[];
  body=propTable([['端点数',pins.length],['归档直线',Object.values(D.plot.traces).filter(x=>x[4]===n).length+' 段'],...(t?[['层',layerNames[t[3]]],['线宽',num(t[2]*MM,4)+' 毫米'],['当前线段长度',num(dist(t[0],t[1])*MM,6)+' 毫米'],['原生键',k],['本次变更',moved.has(k)?'端点调整':'未变更']]:[])]);
  const index=D.delta.changed.findIndex(op=>op.primitive===k);
  entries=[...(moved.has(k)?[['逐字段对比','本次变更','op',index]]:[]),...pins.map(x=>[refName(x.split('.')[0]),'引脚 '+x.split('.')[1],'choose-end',x])]
 }else if(info.type==='sample'){
  const x=D.survey[k],ls=x.native?.layouts;
  heading=projectName(x);
  body=propTable([['所属样本',x.domain],['原理图页',x.sheets],['版图数量',x.layouts],['焊盘归网',x.assigned+' 项'],['读取范围',stateNames[x.state]],['原生检查范围',scanNames[x.native?.quality]||'待复核'],['板级违规',boardSummary(x)]]);
  entries=[['原件与回执','核对范围','sample-info',k]]
 }else if(info.type==='review'){
  heading='工程管理 · 待裁决';
  body=`<p>版图试验已完成，可以进入评审。以下项目尚未关闭。</p>`;
  entries=notes.map(([a,b,c,d])=>[a,'待核对',c,d]);
 }else if(info.type==='event'){
  const t=S.tick-1,h=D.profile.history.versions;
  heading='输出事件 · '+h['原版'].events[t].ms+' 毫秒';
  body=`<p>按历史记录顺序回放到第 ${S.tick} 个事件。</p>${propTable(Object.entries(h).map(([k,v])=>[k,`电机${v.events[t].motor?'开':'关'} · 水泵${v.events[t].pump?'开':'关'}`]))}<p>时序证据不能由板图检查代替。历史镜像未在此轮执行。</p>`;
  entries=[['控制分支及引脚顺序','查看依据','event-info',''],['电机使能','网络','net','nEN'],['泵控制','网络','net','PUMP_CMD']]
 }else if(info.type==='link'){
  const x=source.links[k];heading=x.name;body=propTable([['维度',x.dimension],['关系类别',x.kind],['性质',x.meaning],['端点',endpointsText(x.expected)],['原件核实',x.board===null?'仅核对模型和资料表':x.board?'一致':'待复核']]);
  entries=[['回查来源','模型与连接表','link-info',k],...(x.pins||[]).map(p=>[pinLink(p),p.net,'choose-end',pinLink(p)])]
 }else if(info.type==='run'){
  const r=current();heading=names[S.phase]+' · 板级复核';
  body=`<p>${['本机原件首次导入。','接地覆铜重算后保存并重开。','两组局部避让后重新打开。','回填空白通道后全新导入。'][levelIndex(S.phase)]}</p>
  ${propTable([['板级违规',r.count+' 项'],['执行失败',r.failedItems+' 项'],['飞线',r.ratlines.count+' 条'],['逐脚差异',r.pinDelta+' 项'],['通道差异',r.channelDelta+' 项'],['原理图警告',r.schematic.warnings+' 条']])}`;
  entries=[['检查明细',r.count+' 项','table','violations'],['查看系统判据','12 项','page','rules'],['返回实测','回执','agent-home','']]
 }else return summaryCard();
 return `<div class="inspector"><div class="inspectorHead">${ic('aim')}<b>${E(heading)}</b></div>${body}${actionList(entries)}
 <div class="buttons">${btn('agent-home','','回到实测对话','back','plain')}</div></div>`
}
function transcript(tag='primary'){
 if(!agent)return;
 const choices={primary:'交付试验',first:'首次试验',review:'回执问答',hold:'无解停止',build:'留量变更'};
 const options={primary:agent,...(D.sessions||{})},r=options[tag];
 if(!r)return;
 const note=/236\s*个端点/.test(r.answer.message)?`<div class="note">${ic('info')}<span>原始回答中“236 个端点”应读作 <b>236 条连接、472 个连接端次（含复用）</b>。工具按连接计数。原文保留供审查。</span></div>`:'';
 modal('真实调用记录',`<div class="buttons">${Object.keys(options).map(k=>btn('transcript',k,E(choices[k]),'',k===tag?'major':'')).join('')}</div>
 <h3>测试问题</h3><p>${E(r.question)}</p>${note}
 <h3>智能体原文</h3><p class="preText">${E(r.answer.message)}</p>
 <h3>实际调用</h3>${gridTable(['回执','操作','耗时','状态'],r.events.map(x=>['archived-receipt',tag+'-'+x.receipt,[x.receipt,E(toolNames[x.tool]||x.tool),num(x.elapsed,2)+' 秒',badge(x.ok,'成功','失败')]]))}
 <p class="footnote">请求模型为 ${E(r.stats.modelRequested)}，推理强度为中。${r.stats.modelReported?'提供方返回 '+E(r.stats.modelReported)+'。':'提供方完成事件未另报实际模型名。'}总耗时 ${num(r.seconds,2)} 秒。</p>`,true)
}
function receiptDetail(i,r=agent,tag=''){
 const row=r.events.find(x=>x.receipt===i);
 if(!row)return;
 modal('工具回执 '+i,`<p><b>${E(toolNames[row.tool]||row.tool)}</b>　${num(row.elapsed,2)} 秒</p>
 <pre>${E(JSON.stringify(r.receipts[i]||{error:row.code},null,2))}</pre>${propTable([['结果摘要',row.resultHash]])}${tag?btn('transcript',tag,'返回本轮记录','back'):''}`)
}
function messageHtml(x,i){
 return `<div class="userNote"><p>${E(x.q)}</p></div>${agentName}${x.error?`<p class="notice">${E(x.error)}</p>`:
  `<p class="preText">${E(x.r.answer.message)}</p><div class="citations">${x.r.answer.evidence.map(k=>btn('live-receipt',i+'-'+k,'回执 '+k,'doc','plain')).join('')}</div>
  ${x.r.display?btn('live-display',i,'在工作台查看','aim'):''}
  ${x.r.trial?`<div class="note">${E(x.r.trial)}</div>`:''}
  ${x.r.downloads&&/^[0-9a-f]{20}$/.test(x.r.downloads)?`<div class="buttons downloads"><a download href="download/${x.r.downloads}/board">下载本轮试验副本</a><a download href="download/${x.r.downloads}/evidence">下载本轮交接包</a></div>`:''}`}`
}
function renderChat(reset=false){
 const side=$('conversation'),pos=side.scrollTop;
 $('chatTopic').innerHTML=`<b>${S.inspector?'所选对象':'四工位控制板 · 隔离试验'}</b>${grow}${S.inspector?iconBtn('agent-home','','close','退出对象详情'):btn('table','calls',agent?.events.length+' 次调用','list','plain compact')}`;
 side.innerHTML=(S.inspector?inspector(S.inspector):summaryCard()+liveMessages.map(messageHtml).join('')+
   (busy?`<div class="pending" role="status">${ic('refresh')}<span id="pendingText">${E(runStatus)}</span></div>`:''));
 side.scrollTop=reset?0:pos;
 composer()
}
function composer(){
 if(!SESSION){
  $('composer').innerHTML=`<div class="offlineBar"><div><b>离线实测回放</b><small>可查看工具原文及本地证据</small></div>${btn('launch-help','','对话说明','chat','major')}</div>`;
  return
 }
 $('composer').innerHTML=`<div class="composeBox">
 <div class="composeMode">${strip('mode-query',mode,{review:'查阅回执',trial:'新建隔离试验'})}</div>
 <textarea id="ask" rows="2" maxlength="1500" aria-label="提问" placeholder="${mode==='trial'?'说明本次试验目标和间距留量…':'询问变更、输入滤波或历史记录…'}" ${busy?'disabled':''}>${E(draft)}</textarea>
 <div class="composeLine">${btn('examples','','参考问题','list','plain compact')}${grow}${busy?iconBtn('cancel','','stop','停止本轮','major'):iconBtn('ask','','up','发送给联网智能体','major')}</div></div>
 <div class="composeHint">${mode==='trial'?'联网规划 · 只操作临时副本':'联网发送问题、近期问答及测量汇总'}</div>`
}
async function request(op,params={}){
 const res=await fetch('command',{method:'POST',credentials:'omit',cache:'no-store',headers:{'Content-Type':'application/json','X-Nrts-Session':SESSION},body:JSON.stringify({op,...params})});
 const json=await res.json();
 if(!res.ok||json.error)throw new Error(json.error||'服务未就绪');return json
}
async function submit(){
 if(!SESSION||busy||!draft.trim()){if(!busy)$('ask')?.focus();return}
 const q=draft.trim();
 if(mode==='trial'&&!/[\u4e00-\u9fff\w]/.test(q))return toast('请输入试验目标');
 draft='';busy=true;S.inspector=null;runStatus=mode==='trial'?'正在准备独立副本…':'正在核对本机回执…';
 renderChat();$('conversation').scrollTop=$('conversation').scrollHeight;
 try{
  let job=await request('start',{mode,question:q});running=job.id;
  while(job.state==='running'){
   await new Promise(next=>setTimeout(next,700));
   job=await request('status',{id:running});
   const p=$('pendingText');runStatus=job.progress||'正在等待本轮调查结果…';if(p)p.textContent=runStatus;
  }
  if(job.state!=='complete'||!job.result)throw new Error(job.message||'本轮没有完成，未生成结论。');
  liveMessages.push({q,r:job.result});
 }catch(e){
  liveMessages.push({q,error:'本轮未完成。'+(String(e.message).includes('fetch')?'请确认本机服务仍在运行。':e.message)+' 没有使用替代回答。'})
 }finally{
  busy=false;running='';S.inspector=null;renderChat();$('conversation').scrollTop=$('conversation').scrollHeight
 }
}
function focusLive(index){
 const view=liveMessages[index]?.r?.display;if(!view)return;
 if(view.stage&&names[view.stage])S.phase=view.stage;
 if(view.ohms)S.ohms=view.ohms;
 if(Number.isInteger(view.extra))S.extra=view.extra;
 if(view.panel==='diff'){showPage('board');tableSelect('diff')}
 else if(pages[view.panel])showPage(view.panel);
 $('conversation').scrollTop=$('conversation').scrollHeight
}
