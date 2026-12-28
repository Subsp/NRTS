const modelLabels={ReviewSource:'原始设计',ReviewRepour:'覆铜重算',ReviewRoute:'走线避让',ReviewCandidate:'试验副本',InterlockStudy:'历史互锁',InputStudy:'输入滤波'};
const orderModels=Object.keys(modelLabels);
const modelOpt=()=>`<select id="modelSelect" aria-label="检查模型">${orderModels.map(k=>`<option value="${k}" ${S.model===k?'selected':''}>${modelLabels[k]}</option>`).join('')}</select>`;
const strip=(a,k,vals)=>`<div class="segments">${Object.entries(vals).map(([x,t])=>btn(a,x,E(t),'',k===x?'active':'','',`aria-pressed="${k===x}"`)).join('')}</div>`;
const scene=(header,body,css='')=>{$('canvas').innerHTML=`<div class="scene ${css}">${header}<div class="sceneContent">${body}</div></div>`};
function gridTable(cols,rows,css=''){
 return `<table class="gridTable ${css}"><thead><tr>${cols.map(x=>`<th>${x}</th>`).join('')}</tr></thead>
 <tbody>${rows.length?rows.map(row=>`<tr class="${row[3]||''}" ${row[0]?`tabindex="0" data-do="${row[0]}" data-val="${E(row[1])}"`:''}>${row[2].map(x=>`<td>${x}</td>`).join('')}</tr>`).join(''):`<tr class="noRows"><td colspan="${cols.length}">此范围没有记录</td></tr>`}</tbody></table>`
}
const modelText=k=>k.startsWith('RoutingIntent-')?D.screens[k.split('-')[1]].text:D.studies[k];
function renderRoutes(){
 const check=S.extra===10?D.screen:D.screens?.[S.extra],checkName=S.extra===10?'RoutingIntent':'RoutingIntent-'+S.extra;
 const i=S.zone,c=D.cases[i],opts=optionFor(i),option=opts[0],ins=D.study.ranks[i],original=c.options[0];
 const margin=S.extra===10,second=S.extra===20&&D.variant,ok=option?.clearanceMm>=c.requiredMm;
 const state=margin||second?'整板复核为零':ok?'局部试算':'当前范围无解';
 scene(titleRow('定位孔避让','电脑维护口',strip('route-zone',String(i),{0:'接口供电',1:'通道配置'})),`
 <div class="ruleIntro"><span>走线宽度保持 <b>${compact(D.plot.traces[c.violations[0]][2]*MM)} 毫米</b></span><span>最小净距 <b>${num(c.requiredMm,5)} 毫米</b></span>${grow}${chip(state,margin||second?'success':ok?'':'warn')}</div>
 <div class="comparisons">
 <section><div class="imageTitle"><b>原始走线</b> <strong class="bad">${num(c.initialMm,4)} <small>毫米</small></strong></div>
 ${detailDrawing(i,original,true,true)}<div class="imageFoot"><span>距规则下限</span><b class="bad">−${num(1000*(c.requiredMm-c.initialMm),2)} 微米</b></div></section>
 <section><div class="imageTitle"><b>${margin||second?'试验副本':'当前试算'}</b> <strong class="${ok?'ok':'bad'}">${ok?num(option.clearanceMm,4)+' <small>毫米</small>':'无解'}</strong></div>
 ${ok?detailDrawing(i,option,true):'<div class="noTrial">没有三段平移能同时满足<br>净距和附加留量。</div>'}<div class="imageFoot"><span>距规则下限</span><b class="${ok?'ok':'bad'}">${ok?'+'+num(1000*(option.clearanceMm-c.requiredMm),2)+' 微米':'请调整路径或试验留量'}</b></div></section>
 </div><div class="legend"><span><i class="green"></i>新走线</span><span><i class="old"></i>原始中心线</span><span><i class="amber"></i>净距范围</span>${grow}${btn('zone',i,'在板上定位','aim','plain')}</div>
 <div class="sliderBox"><div class="sliderLine"><b>额外留量</b>
 <input id="extra" type="range" min="0" max="50" step="1" aria-label="额外留量，微米" value="${S.extra}"><output id="extraValue">${S.extra} 微米</output>${btn('margin','10','恢复试验值','refresh','plain')}</div>
 <p>本组试算 ${c.tested} 个位移，${opts.length} 个符合局部条件。${ok?'最小位移方案平移 '+num(Math.abs(option.offsetMm)*1000,0)+' 微米。':''}${margin?'两个局部合并后做过整板复查。':second?'独立副本已复查。整板图与下方明细仍对应 10 微米方案。':'当前试算不修改已核验副本。'}</p>
 ${D.variant?`<div class="buttons trials">${[0,10,20,30].map(n=>btn('margin',n,n+' 微米','',S.extra===n?'major':'')).join('')}${grow}${[10,20,30].includes(S.extra)?btn('transcript',second?'build':margin?'primary':'hold','调用原文','history','plain'):''}
 ${second||margin?btn('download',second?'board20':'board',S.extra+' 微米副本','board')+btn('download',second?'study20':'study','交接包','download'):''}</div>`:''}</div>
 ${check?`<details class="fold" ${check.eligible?'':'open'}><summary>试改前的模型检查 · ${S.extra} 微米 · ${check.passed} / ${check.verified} 项满足</summary><p>两组走线均需有解，同时满足全网净距和位移上限。${check.eligible?'全部通过后才能试改。':'本档未通过。缺少可用方案的一组不再计算净距和位移，未生成整板副本。'}</p>
 ${gridTable(['检查项','实得值','试改门槛','结果'],check.rules.map(x=>['','',[E(x.title),compact(x.actual,8)+' '+E(x.unit),E(x.relation)+' '+compact(x.limit,8),badge(x.ok)]]))}${btn('model-file',checkName,'试改前约束原文','doc')}</details>`:''}
 <details class="fold"><summary>四档对照与搜索边界</summary><p>步长 5 微米，单次法向平移不超过 250 微米。仅搜索共端点、同宽、同网、未锁定的三段相邻直线。先按位移和排序，位移相同时优先净距较大者。表中计数在补齐通道前取得。</p>
 ${gridTable(['留量','供电组可选','配置组可选','局部避让后板级违规'],[...D.alternatives,{extraUm:10,feasible:D.cases.map(x=>x.feasible),count:D.reports.Route.count}].sort((a,b)=>a.extraUm-b.extraUm).map(r=>['margin',r.extraUm,[r.extraUm+' 微米',...r.feasible,r.count===undefined?'无组合，未送检':r.count+' 项（网表）'],r.extraUm===S.extra?'chosen':'']))}</details>`,'routesScene')
}
function renderNets(){
 const n=S.net||'USB_5V',pins=source.networks[n]||[],candidate=current();
 const ee=D.source.endpoints;
 const unassigned=ee.filter(x=>!x.net),selected=S.netMode==='empty'?unassigned:ee.filter(x=>x.net===n);
 const controls=D.fieldTests;
 scene(titleRow('图板核对','双格式回读',strip('net-mode',S.netMode,{all:'具名网络',empty:'无网器件脚'})),`
 <div class="signalStrip">${[['独立引脚',candidate.pinCount],['逐脚差异',candidate.pinDelta],['通道差异',candidate.channelDelta],['跨图异常',candidate.comparator.loaded.count]].map(([t,v])=>`<div><small>${t}</small><b class="${t==='跨图异常'||t.includes('差异')&&v?'warn':''}">${v}</b></div>`).join('')}</div>
 <div class="note warning">${ic('warn')}<span>内置跨图比较对 ${candidate.comparator.loaded.count} 个网络返回空版图侧。独立导出的引脚表与分网表都匹配原件，保留冲突待核。</span></div>
 <div class="selectorLine">
 ${S.netMode==='empty'?'<b>未分配网络的器件脚</b>':`<select id="networkSelect" aria-label="网络">${nets.map(k=>`<option value="${E(k)}" ${k===n?'selected':''}>${E(netName(k))} · ${E(k)}</option>`).join('')}</select>`}
 <span>${selected.length} 个端点</span>${grow}${S.netMode==='empty'?'':btn('net',n,'定位网络','aim')}</div>
 ${gridTable(['所属器件','引脚','归网','原生归档','系统模型'],selected.map(v=>{
   const m=source.modelMap.find(x=>x.ref===v.ref&&x.pin===v.pin);
   return ['choose-end',v.ref+'.'+v.pin,[E(partName(v.ref))+' '+v.ref,E(v.pin),E(v.net||'未分配'),'第 '+v.line+' 行',m?'已映射':'范围外'],S.pin===v.ref+'.'+v.pin?'chosen':'']
 }))}
 ${D.injections?`<div class="buttons experiments">${btn('compare-docs','','跨图比较对照','compare')}${btn('injection-info','','故障对照','trace')}${btn('short-info','','短线核验','aim')}</div>`:''}
 <h3>通道字段的独立对照</h3>
 ${gridTable(['变体','板级违规','引脚差异','通道差异'],Object.entries({'device':'仅同步器件名','channel':'仅补空通道','sync-study':'全量原生同步'}).map(([k,label])=>['field-detail',k,[label,controls[k].count,controls[k].pinDelta,controls[k].channelDelta]]))}
 <p class="footnote">三份副本均从避让后开始。全量同步还会触及焊盘和器件属性等记录，交付副本只补空通道。</p>`,'netsScene')
}
function modelLabel(ref,pin){
 return `<span class="ident">${E(partName(ref))} <b>${E(ref)}</b></span><small>${E(pin)} ${/^\d+$/.test(pin)?' 脚':''}</small>`
}
function renderMapping(){
 const list=source.links.map((x,i)=>({...x,index:i})).filter(x=>S.role==='all'||x.kind===S.role);
 const x=source.links[S.link];
 const card=([k,p])=>btn(source.parts[k]?'part':'link-info',source.parts[k]?k:S.link,source.parts[k]?modelLabel(k,p):`<b>${E(k)}</b><small>${E(p)}</small>`,'','nodeBox');
 const bridge=x.kind==='接线'?x.net[0]:x.kind==='器件内通路'?x.value:'模型声明方向';
 scene(titleRow('系统连接','43 条关系',strip('role',S.role,{all:'全部',接线:'接线',器件内通路:'器件内通路',有向流:'有向流'})),`
 <div class="relationship"><div class="flowTitle"><b>${E(x.name)}</b>${grow}${badge(x.matches&&x.board!==false,x.board===null?'模型及连接表一致':'模型、连接表及原件一致')}</div>
 <div class="connectionChain">${card(x.actual[0])}<div class="bridge ${x.kind==='有向流'?'directed':x.kind==='器件内通路'?'resistor':''}"><b>${E(bridge)}</b><i></i><span>${E(x.kind)}</span></div>${card(x.actual[1])}</div>
 <div class="linkFoot"><small>${E(x.meaning)}</small>${grow}${x.net?btn('net',x.net[0],'在板上查看','aim','plain'):''}${btn('link-info',S.link,'追溯依据','doc','plain')}</div></div>
 ${gridTable(['系统关系','关系类型','端点一','端点二','证据'],list.map(v=>['link',v.index,[E(v.name),E(v.kind),...v.actual.map(p=>E(p.join('.'))),badge(v.matches&&v.board!==false,v.board===null?'有向流':'已核对')],v.index===S.link?'chosen':'']))}
 <p class="footnote">37 条同网接线不推断物理方向。4 条器件内通路保留两侧网络。2 条有向流只取模型中声明的方向。</p>`,'mappingScene')
}
function waveform(x,label){
 const n=x.events.length,w=640,h=143,left=92,right=607,dx=(right-left)/n;
 const edge=i=>left+(i-1)*dx;
 const op=(key,y,color)=>{
   let p=`M64 ${y}`,last=0;
   x.events.forEach(v=>{p+=`H${edge(v.index)}V${y-24*v[key]}`;last=v[key]});
   return `<path d="${p}H${right}" stroke="${color}" stroke-width="2.8" fill="none" stroke-linejoin="round"/>`;
 };
 const ticks=x.events.map(v=>`<g data-do="tick" data-val="${v.index}" tabindex="0" role="button" aria-label="事件 ${v.index}，${v.ms} 毫秒" class="plotHit">
 <rect x="${edge(v.index)}" y="7" width="${dx}" height="126" fill="${v.both?'#F6CFC7':v.index===S.tick?'#FFF2C6':'transparent'}"/>
 <path d="M${edge(v.index)} 9V110" stroke="#BAC6C1" stroke-dasharray="3 3"/>
 <text x="${edge(v.index)+dx/2}" y="125" font-size="12" text-anchor="middle" fill="#394947">${v.ms}${v.ms===2050?(v.index===2?' ①':' ②'):''}</text></g>`).join('');
 return `<div class="wavePanel"><div class="waveHead"><b>${label}</b>${badge(!x.overlap.length,'未见重叠','发现重叠')}${grow}<small>历史整组 ${x.passed} / ${x.checks} 通过</small></div>
 <svg class="wave" viewBox="0 0 640 143" role="img" aria-label="${label}的电机和水泵使能信号">${ticks}<g pointer-events="none"><text x="10" y="44" fill="#305C9B" font-size="14">电机</text><text x="10" y="91" fill="#207D52" font-size="14">水泵</text>
 <path d="M64 54H607M64 99H607" stroke="#CCD5D0"/>${op('motor',54,'#305C9B')}${op('pump',99,'#23805A')}
 <text x="616" y="125" font-size="11" fill="#5A6765">毫秒</text></g></svg></div>`
}
function renderEvents(){
 const h=D.profile.history,versions=h.versions;
 scene(titleRow('泵与电机互锁','历史台架记录',btn('event-info','','查看记录依据','doc')),`
 <p class="callout">第 <b>2,050 毫秒</b>，原版先开泵，后关电机。修订版交换了两次写入的顺序。</p>
 <div class="waves">${waveform(versions['原版'],'原版') }${waveform(versions['修订版'],'修订版')}</div>
 <div class="tickNav">${iconBtn('tick',Math.max(1,S.tick-1),'prev','上一事件')}<b>事件 ${S.tick} / 6</b>${iconBtn('tick',Math.min(6,S.tick+1),'next','下一事件')}
 ${grow}${Object.entries(versions).map(([k,v])=>{const t=v.events[S.tick-1];return `<span class="${t.both?'bad':''}">${k}　电机${t.motor?'开':'关'} · 水泵${t.pump?'开':'关'}</span>`}).join('')}</div>
 <p class="footnote">横轴按事件等距排列，不表示真实时长。同一毫秒只看末态会漏掉原版重叠。当前板的固件尚未绑定。</p>`,'eventScene')
}
function electrical(ohm){
 const m=D.profile.filter.measured,a=D.profile.filter.assumptions,high=ohm*(1+a.seriesTolerance),lo=m.shuntOhm*(1-a.shuntTolerance);
 const loss=high/(high+lo),tau=high*m.capF*(1+a.capPlus)*1e6;
 return {loss,tau,lossOk:loss<=a.lossMax,timeOk:tau<=a.tauMaxUs}
}
function inputPicture(){
 const box=(x,name,k,p)=>`<g transform="translate(${x} 64)" data-do="part" data-val="${k}" tabindex="0" role="button" aria-label="${name} ${k}" class="plotHit">
 <rect width="126" height="64" fill="#fff" stroke="#86988F" rx="1"/><text x="63" y="25">${name}</text><text x="63" y="47" class="faint">${p}</text></g>`;
 return `<svg class="circuitPic" viewBox="0 0 728 244" role="img" aria-label="探头输出经串联电阻到主控，节点上并联下拉电阻与滤波电容">
 <g stroke="#268753" stroke-width="2.4" fill="none"><path d="M143 96H211M337 96H585M427 96V138m0 39v33m-14 0h28m-24 5h20m-16 5h12M530 96V151m-15 0h30m-30 9h30m-15 0v50m-14 0h28m-24 5h20m-16 5h12"/>
 <rect x="419" y="138" width="16" height="39" fill="#fff"/><circle fill="#268753" cx="427" cy="96" r="3"/><circle cx="530" cy="96" r="3" fill="#268753"/></g>
 ${box(17,'探头输出','J8','J8 · 3 脚')}${box(211,'采样串联电阻','R10','R10 · '+S.ohms+' 欧姆')}${box(585,'主控采样','U1','U1 · 7 脚')}
 <text x="177" y="49" class="faint">探头输出网</text><text x="464" y="49" class="faint">采样网</text>
 <g class="plotHit" data-do="part" data-val="R11" tabindex="0" role="button" aria-label="输入下拉电阻"><text x="363" y="154">R11</text><text x="363" y="173" class="faint">1 兆欧</text></g>
 <g class="plotHit" data-do="part" data-val="C13" tabindex="0" role="button" aria-label="滤波电容"><text x="590" y="154">C13</text><text x="590" y="173" class="faint">10 纳法</text></g></svg>`
}
function gauge(title,actual,limit,unit,ok,p){
 return `<div class="gauge"><b>${title}</b>${grow}${badge(ok,'满足假设','超出假设')}<div class="meter"><div style="width:${Math.min(100,actual/limit*72)}%" class="${ok?'pass':'fail'}"></div></div>
 <strong>${num(actual,p)} ${unit}</strong>${grow}<span>上限 ${compact(limit)} ${unit}</span></div>`
}
function renderInput(){
 const v=electrical(S.ohms),a=D.profile.filter.assumptions;
 scene(titleRow('输入滤波试算','探头采样',btn('input-info','','查看假设与公式','doc')),`
 <div class="inputSelection"><b>串联电阻</b><select id="ohms" aria-label="试算串联电阻">${[...new Set([...D.profile.filter.rows.map(x=>x.seriesOhm),S.ohms])].sort((a,b)=>a-b).map(n=>`<option value="${n}" ${n===S.ohms?'selected':''}>${n} 欧姆${n===1000?' · 原设计':''}</option>`).join('')}</select>${grow}${chip(D.profile.filter.rows.some(x=>x.seriesOhm===S.ohms)?'两种工具已核对':'单独计算')}</div>
 ${inputPicture()}
 <div class="gauges">${gauge('直流衰减',v.loss*100,a.lossMax*100,'%',v.lossOk,4)}${gauge('时间常数上界',v.tau,a.tauMaxUs,'微秒',v.timeOk,2)}</div>
 <p class="footnote">理想电压源，忽略采样器负载。电容按上浮 20% 试算。两项限值为研究假设，未更改器件或写入工程要求。</p>`,'inputScene')
}
function renderRules(){
 const r=D.rules[S.model],sel=r.rules.filter(x=>S.ruleMode==='all'||(S.ruleMode==='hold'?x.ok:!x.ok));
 scene(titleRow('模型约束','两种运行时',modelOpt()),`
 <div class="selectorLine">${strip('rule-mode',S.ruleMode,{all:'全部',hold:'满足',fail:'未满足'})}${grow}${btn('model-file',S.model,'查看约束原文','doc')}</div>
 <p class="ruleState">共 ${r.verified} 项，${r.passed} 项满足。两种工具与独立复算的判定一致 ${r.agreed} 项。</p>
 ${gridTable(['检查项','实得值','判据','工作台','OpenSysML'],sel.map(x=>['rule-detail',x.id,[E(x.title),compact(x.actual,6)+' '+E(x.unit),E(x.relation.replace('>=','≥').replace('<=','≤').replace('==','='))+' '+compact(x.limit,6),badge(x.toolkit==='satisfied','满足','未满足'),badge(x.receiver==='holds','满足','未满足')],x.ok?'':'miss']))}
 <div class="note">${ic('info')}<span>原有模型未声明可执行断言。本次使用独立约束文件，显式限定为一个实例。${hit('instance-info','','查看未定实例反例')}</span></div>`,'ruleScene')
}
const handNames=['DesignBasis','DesignStudy','ChangeSet','VerificationRun','ReviewDecision'];
const handTitles=['设计依据','试验任务','变更提议','验证回执','评审决定'];
function renderHandoff(){
 const summaries=[`${Object.keys(source.files).length} 份输入 · ${E(source.scope['构型'])} · ${E(source.scope['设计版本'])}`,
  `${D.cases.reduce((a,b)=>a+b.tested,0)} 次局部试算，额外留量 10 微米`,
  `${D.delta.changed.length} 条记录 · 逆向还原记录流已验证`,
  (D.screen?'6 项试改前检查 · ':'')+'66 项验证 · 四次整板复查为零','等待人工裁决，未授予发布权限'];
 scene(titleRow('工程交接','本机接收接口',D.exports?btn('download','study','完整交接包','download','major'):btn('download','packet','导出交接数据','download')),`
 <div class="managerIntro"><b>OpenSysML</b> <span>${D.study.identity.receiver.version} · ${D.mapping.edges} 条连接逐端核对</span>${grow}${chip('待人工评审','warn')}</div>
 <div class="handoffList">${handNames.map((k,i)=>`<button data-do="object" data-val="${k}"><i>${ic(['folder','sliders','compare','tick','history'][i],20)}</i><div><b>${handTitles[i]}</b><small>${k}</small></div><span>${summaries[i]}</span>${ic('next')}</button>`).join('')}</div>
 <div class="note warning">${ic('lock')}<span>本页展示 10 微米方案。已验证本机读取和重放。尚未绑定工程管理服务的项目、分支与提交，交接数据不含批准权限。</span></div>
 <div class="buttons">${btn('review-issues','','待裁决项','list')}${D.exports?btn('download','board','试验副本','board'):''}${btn('download','packet','交接数据','download')}${btn('download','crosswalk','连接映射','node')}${btn('download','schema','接口规范','doc')}${D.contracts?btn('manager-info','','接入工程管理','plug'):''}</div>`,'handoffScene')
}
const stateNames={parsed:'已解析',partial:'有待核引用',no_layout:'无版图',no_membership:'无归网证据',read_failure:'读取失败'};
const scanNames={stable:'读取前后一致',separate:'逐文档复核',converted:'临时副本转换后复核',active:'按有效文档复核',split:'按有效板组复核'};
const scopeNotes=(r,b)=>[...(b.limits||[]),...(r.state!=='parsed'?[stateNames[r.state]]:[]),...(r.native?.quality==='converted'?['已转换']:[])];
const scanCount=(r,b)=>b.count+' 项'+(scopeNotes(r,b).length?' · '+scopeNotes(r,b).join('、'):'');
function boardSummary(x){
 if(!x.native)return '待核实';
 const rows=x.native.layouts;
 if(!rows.length)return '无版图';
 if(x.sha256===D.delta.source)return rows[0].count+' → 0';
 return rows.length>3?rows.filter(k=>k.count>0).length+' / '+rows.length+' 块有违规':rows.map(k=>k.count+(scopeNotes(x,k).length?' *':'')).join(' / ')
}
const projectName=x=>x.name.replace(/^ProPrj_/,'').replace(/_2026[-\d]+(?=\.epro)/,'').replace(/\.epro2?$/,'');
const sampleRows=()=>D.survey.map((s,i)=>({...s,i})).filter(s=>S.sampleFilter==='all'||(S.sampleFilter==='review'?s.native?.quality!=='stable':S.sampleFilter===s.state));
function renderSurvey(){
 const list=sampleRows();
 const a=D.portfolio;
 scene(titleRow('样本核验','F 盘工程资料',strip('sample-filter',S.sampleFilter,{all:'全部',review:'特殊处理',partial:'有待核引用'})),`
 <div class="ruleIntro"><span>已读 <b>${D.survey.length}</b> 份归档</span><span>原生检查 <b>${a?a.checkedLayouts+' / '+a.layouts:D.survey.filter(x=>x.native).length}</b> 块版图</span>${a?`<span><b>${a.nonzero}</b> 块有违规</span>`:''}${grow}${btn('download','survey','导出明细','download','plain')}</div>
 <p class="scanHint">${a?`${a.zero} 块零违规，其中 ${a.zeroWithCaveats} 块有覆盖限制。`:''}＊表示对象缺失、引用待核或发生转换。选择工程查看逐板结果。</p>
 ${gridTable(['工程','版图','焊盘','资料读取','板级违规'],list.map(x=>['sample',x.i,[E(projectName(x)),x.layouts,x.pads.toLocaleString('zh-CN'),E(stateNames[x.state]),E(boardSummary(x))],S.caseNo===x.i?'chosen':'']),'sampleTable')}
 <p class="footnote">多版图按各自范围列数。无版图时只核原理图。资料读取成功不能说明版图通过。</p>`,'sampleScene')
}
function renderCanvas(){
 $('canvas').classList.toggle('dotted',S.grid);
 ({board:renderBoard,routes:renderRoutes,nets:renderNets,mapping:renderMapping,events:renderEvents,input:renderInput,rules:renderRules,handoff:renderHandoff,survey:renderSurvey})[S.page]()
}
