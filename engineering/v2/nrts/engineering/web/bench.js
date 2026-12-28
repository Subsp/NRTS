import {S,E,$,$$,api,button,badge,code,can,br,ver,vs,short,fmt,data,daytime,current,head,isMain,panel,openDialog,closeDialog,alertBar,hint,row,empty} from './ui.js'
import {heading,revbar,tab,labSummary,lineFile} from './panels.js'
import {cancel,ok} from './forms.js'
import {saveFile} from './workflow.js'

const adc='adc.verify'
const circuit=()=>['Board.epro2','Circuit.sysml','handoff.json'].every(k=>S.doc.revision.files[k])
const ready=()=>circuit()&&head()&&S.doc.branch.state==='open'
const label={candidate:'待独立复验',verified:'复验一致',blocked:'已拦截',stopped:'已停止',running:'计算中',error:'未取得结果'}
const steps={ReadSource:'重读原始资料',Source:'核查原生板图',RepourWrite:'在副本中更新铺铜',Repour:'核对铺铜结果',RoutingIntent:'求解定位孔余量',Route:'调整并核对布线',Candidate:'检查候选板',CandidateReopen:'重新打开候选复核',Reevaluate:'重读原件并重算模型',Validate:'核实参数',Review:'准备复核材料',Build:'生成候选副本',Board:'复查板级规则',SourceGraph:'检查源端连接'}
const metric=(name,val,cls='')=>`<div class="lab-metric ${cls}"><small>${E(name)}</small><b>${E(val??'未测')}</b></div>`
const tag=s=>badge(label[s]||s,({verified:'ok',running:'blue',blocked:'bad',error:'bad',candidate:'gold'})[s]||'')
const spec=q=>q.operation===adc?q.loadPf+' 皮法 · '+(q.adjustPullups?'允许调阻':'保留原阻值'):q.extraUm+' 微米 · 孔边余量'
const get=id=>S.bench?.runs.find(j=>j.id===id)
const use=(op,t,icon,id,style='',props='')=>button('lab-'+op,t,icon,style,data('id',id)+' '+props)
const original=(j)=>j?.parent?get(j.parent):j
const proof=(j)=>S.bench.runs.find(v=>v.parent===j?.id&&v.state==='verified')
const scope=()=>[S.p,S.b,S.r].join('/')
const freshForm=()=>({pf:'100',um:'10',adjust:false})
let poll=null
function sync(data,focus=''){
 const older=S.bench?.scope===scope()?S.bench:null
 const pick=[focus,older?.pick,data.active,data.runs.find(t=>t.here)?.id,data.runs[0]?.id].find(k=>data.runs.some(t=>t.id===k))||''
 S.bench={...data,pick,scope:scope(),form:older?.form||freshForm()}
}
export async function prepare(){
 const k=scope(),result=await api('experiments',current())
 if(k===scope())sync(result)
}
function limits(s){
 if(s.active)return hint('试验正在后台运行。可在本库中查看其他内容。更改试验所用版本会使计算失效。')
 if(!head())return hint('历史版本只读。可从此处建立方案，再发起试验。','warn')
 if(isMain())return hint('此处是受保护的主线。请先新建独立方案，所有试改均在副本执行。')
 return hint('需要本工程的完整编辑与附件权限，以及电子设计访问权限。请联系管理员。','warn')
}
const forkButton=s=>!s.canEdit&&can('branch')&&(!head()||isMain())?button('fork','新建独立方案','branches','major'):''
function configure(s){
 const cap=s.operation===adc,f=s.form,disabled=!s.canEdit||!!s.active
 const buttonSet=`<div class="actions">${forkButton(s)}${button('lab-run','开始本机试验','go',disabled?'':'major',disabled?'disabled':'')}</div>`
 return panel(cap?'采集板 · 负载与上拉电阻':'Rainlily · 定位孔与布线',`<div class="pad stack lab-form">
 ${disabled?limits(s):''}
 <fieldset ${disabled?'disabled':''}>
 ${cap?`<label>总线总负载（皮法）<input id="lab-pf" type="number" min="1" max="1000" step="any" value="${E(f.pf)}" required></label>
 <label class="check"><input type="checkbox" id="lab-adjust" ${f.adjust?'checked':''}>允许同步调整两只上拉电阻</label>
 <p class="caption">可先保持原阻值，再只改变调阻许可，比较相同负载下的两次结果。</p>`:`<label>定位孔附加余量（微米）<input id="lab-um" type="number" min="0" max="100" step="1" value="${E(f.um)}" required></label>
 <p class="caption">重读已登记的原始资料，寻找满足间距的走线位置。余量越大，可用空间越小。</p>`}</fieldset>
 ${buttonSet}
 <p class="caption">${cap?'通常需要数十秒':'通常需要数分钟'}。只读原件，隔离运行本机工具。不会自动合稿或发布。</p></div>`,badge(disabled?'未就绪':'就绪',disabled?'':'ok'))
}
function noBase(s){
 const access=S.me.role==='admin',origin=s.runs.find(t=>t.state==='candidate')
 return panel('当前版本',`<div class="pad stack">
 ${s.attached?labSummary(s.attached):hint(s.enabled?'该版本与登记的采集板、台架输入不同。当前只能查看已有记录。':'本机未部署匹配的电路试验组件，演练库的内置模型仍可使用。','warn')}
 ${circuit()?`<div class="actions">${figureTools()}</div>`:''}
 <p>新的试验须从完整、未改动的登记输入建立独立方案。</p>
 <div class="actions">${origin?button('bench-version','查看试验起点','history','',data('b',origin.branch)+' '+data('r',origin.rev)):''}${access?button('catalog','选择样本','files',''):''}${tab('workflow','复查本版','review','')}</div></div>`)
}
function history(s){
 const list=s.runs.map(j=>`<button data-do="lab-choose" class="lab-record ${j.id===s.pick?'active':''}" ${data('id',j.id)} aria-pressed="${j.id===s.pick}">
 <span><b>${j.parent?'复验 · ':''}${E(spec(j.request))}</b>${tag(j.state)}</span>
 <small>${E(daytime(j.started))}　${E(br(j.branch))} / ${E(ver(j.rev))} ${j.here?'· 本版':''}</small></button>`).join('')
 return panel('最近试验',list?`<div class="lab-list">${list}</div>`:'<p class="caption pad">提交后可在此切换试验、对照结果。</p>',badge(s.runs.length===50?'最近 50 次':s.runs.length+' 次'))
}
function retryable(rec){
 const s=S.bench,j=original(rec)
 return !!(rec&&s?.canEdit&&s.scope===scope()&&s.operation&&s.operation===rec.operation&&rec.here&&!s.active&&
   ['error','stopped'].includes(rec.state)&&(!rec.parent||(j?.here&&j.state==='candidate')))
}
function trialTools(rec){
 const s=S.bench,j=original(rec),v=rec.parent?rec:proof(j),canStart=s.canEdit&&s.operation&&rec.here&&!s.active
 const actions=[]
 if(rec.state==='running'&&(rec.actor===S.me.user||S.me.role==='admin'))actions.push(use('halt','停止试验','stop',rec.id,'danger'))
 if(retryable(rec))actions.push(use('retry',rec.parent?'重新独立复验':'按原条件重试','refresh',rec.id,'major'))
 if(j?.state==='candidate'&&canStart){
  if(v?.state==='verified')actions.push(use('adopt','带入独立方案','go',j.id,'major',data('verify',v.id)))
  else if(!rec.parent)actions.push(use('verify','独立复验','shield',j.id,'major'))
 }
 if(rec.parent&&j)actions.push(use('choose','查看候选','left',j.id))
 if(!rec.parent&&v)actions.push(use('choose','查看复验','shield',v.id))
 if(can('export')&&['blocked','verified','candidate'].includes(rec.state))actions.push(use('export','导出本次材料','download',rec.id))
 if(!rec.here)actions.push(button('bench-version','查看来源版本','history','',data('b',rec.branch)+' '+data('r',rec.rev)))
 return `<div class="actions">${actions.join('')}</div>`
}
function figureTools(job=''){
 return ['board','schematic'].map(view=>use('figure',view==='board'?'查看板图':'查看原理图','eye',job,'',data('view',view))).join('')
}
function welcome(s){
 const isAdc=s.operation===adc
 const title=isAdc?'总线负载与上拉电阻':'定位孔旁的局部布线'
 if(!s.operation&&circuit())return panel('当前设计交接',`<div class="pad stack"><p>可从系统模型逐条核对物理引脚和网络。试验室仅支持与登记起点完全一致的专项操作。</p><div class="actions">${tab('topology','工程拓扑','graph','')}${tab('files','核对原件','files','')}</div>${hint('若要继续调整器件、端点或板框，请在器件设计中编辑来源修订，重新计算并建立新管理副本。')}</div>`)
 const steps=s.operation?['按本版原件生成副本','审查阻断项与候选','从原件独立复验','预演后存入独立方案']:[]
 return panel(s.operation?title:'电路复核入口',`<div class="pad stack">
 ${steps.length?`<div class="lab-steps">${steps.map((t,i)=>`<div><b>0${i+1}</b><span>${t}</span></div>`).join('')}</div>`:''}
 <p>${isAdc?'实测复算会核对两路上升时间、引脚分组、板级结果和模型约束。可以先查看输入图面。':s.operation?'改变走线位置后，核对板级违规、未接点、引脚差异与原理图警告。布线修改仍需单独落实到版图模型。':'可在工程库选择采集板或 Rainlily 四工位台架，也可打开电子设计归档查看历史检查。'}</p>
 <div class="actions">${isAdc?figureTools():''}${tab('topology','工程拓扑','graph','')}${tab('files','核对原件','files','')}</div>
 ${hint('试验起点、参数、候选和复验回执必须逐一对应。打开历史检查不会产生本版的通过结论。')}</div>`)
}
const groupNames={RoutingIntent:'布线目标',ReviewSource:'原始板图',ReviewRepour:'重铺铜',ReviewRoute:'布线修订',ReviewCandidate:'候选结果',InterlockStudy:'联锁研究',InputStudy:'输入条件',CircuitEvidence:'电路证据'}
const list=value=>Array.isArray(value)?value:value?[value]:[]
function ruleReport(rep){
 const rules=list(rep.rules)
 if(!rules.length)return ''
 return `<details class="fold"><summary>逐组核对规则与未满足项（${rules.length} 组）</summary>
 <p class="caption pad">按阶段分别显示。双内核一致表示结果相符，仍需单独审查未满足项。</p>
 <div class="table-wrap"><table class="narrow"><thead><tr><th>阶段</th><th>满足</th><th>双内核一致</th><th>未满足项</th></tr></thead>
 <tbody>${rules.map(t=>`<tr><td>${E(groupNames[t.group]||t.group)}</td><td>${E(t.satisfied)} / ${E(t.total)}</td><td>${E(t.agreed)} / ${E(t.total)}</td><td class="break">${E(t.failed?.join('、')||'—')}</td></tr>`).join('')}</tbody></table></div></details>`
}
const nice=(n,d=3)=>Number.isFinite(n)?Number(n.toFixed(d)):'—'
function riseData(rec,rep,c){
 const measured=Object.entries(c.measured||{})
 if(!measured.length)return ''
 const prior=S.bench.runs.find(x=>x.id!==rec.id&&x.state==='blocked'&&x.branch===rec.branch&&x.rev===rec.rev&&x.operation===adc&&x.request.loadPf===rec.request.loadPf&&x.request.adjustPullups!==rec.request.adjustPullups&&x.report.checks?.measured&&x.started<rec.started)
 const max=Math.max(450,...measured.map(([key,m])=>m.riseNs),...Object.values(prior?.report.checks.measured||{}).map(t=>t.riseNs))
 const bar=(v,t,was=false,limit=300)=>`<div class="lab-bar ${was?'muted-bar':''}"><span>${E(t)}</span><div><i style="width:${Math.max(0,Math.min(100,100*v/max))}%;" class="${v>limit?'over':''}"></i><em style="left:${100*limit/max}%"></em></div><b>${E(nice(v))} 纳秒</b></div>`
 const changes=list(rep.changes)
 return `<section class="lab-rise"><div class="line"><h3>两路上升时间</h3>${badge('限值 300 纳秒','')}</div>
 ${measured.map(([key,m])=>{
 const q=changes.find(v=>v.signal===key),was=prior?.report.checks.measured[key]
 const line=key==='SDA'?'SDA（Serial Data，串行数据）':key==='SCL'?'SCL（Serial Clock，串行时钟）':key
 return `<div class="lab-signal"><div class="line"><b>${E(line)}</b><span>${q?E(q.ref+'　'+q.oldOhms+' → '+q.ohms+' 欧姆'):E(m.pullUpOhms+' 欧姆')}</span></div>
 ${was?bar(was.riseNs,'拦截记录',true):''}${bar(m.riseNs,'本次计算')}
 <small>${q?'计入 '+E(q.tolerancePct)+'% 电阻公差后为 '+nice(q.worstNs)+' 纳秒　·　':''}当前名义阻值下的负载上限为 ${E(m.maxCapacitancePf)} 皮法</small></div>`}).join('')}
 ${prior?use('choose','核对相同负载下的拦截记录','history',prior.id,'link'):''}
 <p class="caption">图中竖线为上限。数据来自计算模型，尚无实物示波结果。</p></section>`
}
function stages(c){
 const keys=['原件','重铺铜','调整走线','候选板'],geom=Object.entries(c.geometry||{})
 return `<div class="stack tight"><div class="line"><h3>各阶段板级违规数</h3>${c.boardReopenedNow?badge('本轮已重开板图','ok'):''}</div>
 <div class="lab-steps">${(c.boardCounts||[]).map((n,i)=>`<div><b class="${n?'hold':'clear'}">${E(n)}</b><span>${E(keys[i]||c.stages?.[i]||'检查')}</span></div>`).join('')}</div>
 ${c.repeatCounts?.length?`<p class="caption">${c.boardReopenedNow?'候选重开检查':'原运行重开回执'}　${E(c.repeatCounts.join('　/　'))}</p>`:''}
 ${geom.length?`<div class="table-wrap"><table class="narrow"><thead><tr><th>网络</th><th>基准间距（毫米）</th><th>实际间距（毫米）</th><th>余量（微米）</th></tr></thead><tbody>${geom.map(([n,v])=>`<tr><td>${E(n)}</td><td>${nice(v.limitMm,6)}</td><td>${nice(v.gapMm,6)}</td><td>${nice(1000*v.marginMm)}</td></tr>`).join('')}</tbody></table></div>`:''}
 ${c.missingSegments?.length?hint('另有 '+c.missingSegments.length+' 条线段未在候选中找到。需核对原件和试改记录。','warn'):''}</div>`
}
function resultBody(rec){
 const rep=rec.report||{},c=rep.checks||{},cap=rec.operation===adc,verified=rec.state==='verified',j=original(rec)
 const changes=list(rep.changes),m=rep.management||{}
 let details=''
 if(rec.state==='running'){
 const elapsed=Math.max(0,Math.round((Date.now()-Date.parse(rec.started))/1000))
 details=`<div class="lab-progress" role="status"><b class="loader"></b><div><b>${E(steps[rec.step]||rec.step||'读取进度')}</b><p>后台运行中　·　${elapsed} 秒</p></div></div>`+hint('可继续浏览其他页面。若停止、授权变化或起点换版，本次结果不能带入方案。')
 }else if(rec.reason)details=hint(rec.reason,'warn')
 else{
 const metricSet=cap?[metric('阻断项',c.blockingFailed,c.blockingFailed?'hold':''),metric('未通过诊断',c.diagnosticFailed,c.diagnosticFailed?'hold':''),metric('板级违规',c.boardCounts?.at(-1)),metric('跨图比较行数',c.comparisonRows)]:[metric('原理图警告',c.schematicWarnings,c.schematicWarnings?'hold':''),metric('跨图比较行数',c.comparisonRows),metric('未连接',c.unconnected),metric('引脚变化',c.pinDelta)]
 details=`<div class="lab-metrics">${metricSet.join('')}</div>
 ${hint(rep.message||'请核对本次材料。',rec.state==='blocked'?'error':verified?'':'warn')}
 ${cap?riseData(rec,rep,c):stages(c)}
 ${rec.state==='blocked'?'':cap&&c.diagnosticFailed?hint('跨图比较诊断仍未通过。请核对输出图面和引脚分组，不能据此批准投产。','warn'):!cap?hint('版图模型未随布线调整，原理图警告和跨图差异尚待复核。只可在方案中保存调查材料，不能合稿。','warn'):''}
 <div class="lab-meta">${row('引脚记录',E(c.pins??'未测'))}${row('绑定',E(m.links??'未测'))}${row('条件检查',E(m.checks??'未测'))}${row('耗时',nice(rep.elapsedSeconds,1)+' 秒')}</div>
 ${j&&j.here&&cap&&j.state==='candidate'?`<div class="actions">${figureTools(j.id)}</div>`:''}
 ${ruleReport(rep)}
 ${changes.length?`<details class="fold"><summary>核对 ${changes.length} 项修改明细</summary><div class="table-wrap"><table class="narrow"><thead><tr><th>对象或记录</th><th>改动字段</th><th>原值</th><th>试改值</th></tr></thead><tbody>${changes.map(t=>`<tr><td>${E(t.ref||t.record||t.field)}</td><td>${E(t.ref?'上拉阻值（欧姆）':t.field==='U1.loadPf'?'负载（皮法）':t.field)}</td><td>${E(t.oldOhms??t.before)}</td><td>${E(t.ohms??t.after)}</td></tr>`).join('')}</tbody></table></div></details>`:''}
 <details class="fold"><summary>查看试验范围与文件摘要</summary><div class="pad stack tight break">
 ${row('输入原件',E(rep.source?.file||'—'))}${row('原件保持不变',rep.source?.unchanged?'是':'未确认')}
 ${[['试验编号',rec.id],['输入',rec.source],['提交',m.submission],['候选',m.candidate],['报告',rec.seal]].filter(q=>q[1]).map(([t,v])=>`<div class="lab-digest"><b>${E(t)}</b><code>${E(v)}</code></div>`).join('')}
 <p class="caption">依据仅覆盖当前输入、请求和配对候选。复验读取原始编辑器回执，不重复打开编辑器。无原件回写、生产或发布授权。</p></div></details>`
 }
 return panel((rec.parent?'独立复验 · ':'试验 · ')+spec(rec.request),`<div class="pad stack">
 <div class="line"><p class="caption">${E(br(rec.branch))}　${vs(rec.rev)}　·　${E(rec.actor)}　·　${daytime(rec.started,true)}</p>${rec.here?badge('本版','blue'):badge('其他方案或版本','gold')}</div>
 ${trialTools(rec)}${details}</div>`,tag(rec.state))
}

export function content(){
 const s=S.bench
 if(!s)return heading('电路试验',revbar())+hint('未能读取本工程试验。请刷新重试。','warn')
 return heading('电路试验',revbar(),(circuit()?button('open-binding','核对逐脚绑定','pin','major',ready()?'':'disabled'):'')+tab('workflow','工作流程','review','')+tab('electronics','归档规则检查','circuit','')+button('lab-refresh','刷新试验','refresh'))+
 `<div class="lab-layout"><aside class="stack">${s.operation?configure(s):noBase(s)}${history(s)}</aside>
 <div class="stack lab-right" id="lab-current">${get(s.pick)?resultBody(get(s.pick)):welcome(s)}</div></div>`
}
function confirm(opts,j=null){
 const q=j?j.request:opts
 S.bench.pending={...opts,scope:scope()}
 openDialog(j?'从原件独立复验':'确认本机电路试验',`<div class="stack">
 <div>${row('工程',E(S.doc.project.name))}${row('起点',E(br(S.b))+' '+vs(S.r))}${row('条件',E(spec(q)))}${j?row('候选提交',E(short(j.report.management?.submission,20))):''}</div>
 <p>${j?'重新读取输入原件和候选，按管理端留存的提交摘要复算两套内核并核对编辑器回执。本步骤不会再启动原生编辑器。':'将使用本机电路工具处理登记输入，在独立目录生成试验材料。计算时间与本机配置有关，可在当前页面查看进度或停止。'}</p>
 ${hint('原始设计保持只读。试验材料不会自动写入方案、合稿或发布。','warn')}</div>`,cancel()+button('lab-confirm',j?'开始复验':'确认并开始','go','major'))
}
async function zoomFigure({id,view}){
 const item=await api('designFigure',{p:S.p,r:S.r,view,job:id||null})
 const caption=(id?'试验候选 · ':'当前版本 · ')+(view==='board'?'板图':'原理图')
 const url='data:image/svg+xml;base64,'+item.content
 openDialog(caption,`<div class="stack"><div class="line"><span class="caption">${E(item.name)}　·　${E(short(item.sha,18))}</span>
 <label class="lab-zoom">图面缩放<input id="lab-scale" type="range" min="100" max="400" step="25" value="100"><output>100%</output></label></div>
 <div id="lab-image"><img alt="${E(caption)}" src="${E(url)}"></div></div>`,ok(),'xlarge')
 $('#lab-scale').oninput=e=>{
   const size=e.target.value+'%'
   $('#lab-image img').style.width=size
   $('.lab-zoom output').textContent=size
 }
}
export function bind(draw){
 clearTimeout(poll)
 if(S.page!=='bench'||!S.bench)return
 const s=S.bench
 for(const [key,id] of [['pf','lab-pf'],['um','lab-um'],['adjust','lab-adjust']]){
  const input=$('#'+id)
  if(input)input.oninput=()=>{s.form[key]=key==='adjust'?input.checked:input.value}
 }
 if(!s.active)return
 async function step(){
   if(S.bench!==s||S.page!=='bench'||!S.me)return
   if(S.busy||$('#modal')?.open||$('#rules-desk')||$('#device-desk')){poll=setTimeout(step,1800);return}
   try{
     const data=await api('experiments',current())
     if(S.bench!==s||S.page!=='bench'||!S.me)return
     if(S.busy||$('#modal')?.open){poll=setTimeout(step,1800);return}
     if(!data.active||s.active!==data.active){sync(data);draw();return}
     s.runs=data.runs
     const card=get(s.pick)
     if(card?.id===s.active){
       const span=$('#lab-current .lab-progress>div')
       if(span)span.innerHTML=`<b>${E(steps[card.step]||card.step||'读取进度')}</b><p>后台运行中　·　${Math.max(0,Math.round((Date.now()-Date.parse(card.started))/1000))} 秒</p>`
     }
     poll=setTimeout(step,2300)
   }catch(e){
     if(S.bench===s&&S.page==='bench'&&S.me)alertBar('试验刷新暂停，请手动刷新。'+e.message,true)
   }
 }
 poll=setTimeout(step,1450)
}
function bindingRows(){
 const x=S.binding,term=$('#pin-filter').value.trim().toLowerCase(),sel=$('#pin-mode').value
 const net=$('#pin-filter').dataset.exactNet
 const list=[...x.rows,...x.openPins].filter(t=>!net||t.net===net).filter(t=>sel==='all'||(sel==='open')===!!t.intentionallyOpen)
   .filter(t=>!term||[t.pin,t.ref,t.label,t.path,t.nominal,t.net,t.pad,t.element].join(' ').toLowerCase().includes(term))
 $('#pin-count').textContent=list.length+' 项'
 $('#pin-rows').innerHTML=list.map(t=>`<tr>
 <td>${button('pin-record',t.pin,'pin','link',data('pin',t.pin))}<small>${E(t.label)}</small></td>
 <td>${t.net?button('pin-net',t.net,'branches','link',data('net',t.net)):badge('明确留空','gold')}</td>
 <td>${E(t.nominal)}<small>${E(t.pad)} · 第 ${E(t.physicalLine)} 条</small></td>
 <td>${lineFile(t.file,t.line,t.path)}<small>${E(t.file)} · 第 ${E(t.line)} 行</small></td>
 <td><div class="actions">${button('pin-map','同网图','branches','small',data('pin',t.pin))}${button('pin-locate','器件图','graph','small',data('key','Circuit::'+t.ref)+' '+data('file',t.file))}</div></td></tr>`).join('')||'<tr><td colspan="5">没有符合筛选条件的记录。</td></tr>'
}
function keepBinding(){
 const x=S.binding
 if(!x||x.project!==S.p||x.revision!==S.r||x.branch!==S.b)throw new Error('已切换版本，请重新核对绑定。')
 return x
}
function renderBinding(term='',mode='all'){
 const x=keepBinding(),sh=x.shared,diag=x.diagnostics
 const status={local:'仅本机版本',failed:'共享核对失败',pending:'等待共享回读',offline:'仓库离线',verified:'已回读两份提交'}
 openDialog('逐脚核对 · '+x.projectName,`<div class="stack">
 <div class="line"><span>${E(x.branchName)}　${vs(x.revision)}　·　${E(x.source.condition)}</span>${badge(status[x.sharedStatus]||'仅本机',sh?'ok':'gold')}</div>
 <div class="lab-metrics">${metric('物理引脚',x.pads)}${metric('已核对模型连接',x.links)}${metric('明确留空',x.openPins.length)}${metric('网络',x.nets)}</div>
 <p class="caption">${E(x.scope)}${sh?' 共享归档 '+E(sh.archiveLinks)+' 条，原生图 '+E(sh.nativeLinks)+' 条。':' 仅按此版的本机提交核对。'}</p>
 ${diag?.length?hint(diag.map(t=>t.label+' '+t.measured+' '+t.unit).join('。')+'。这部分诊断尚未通过。','warn'):''}
 <div class="pins-toolbar"><input id="pin-filter" aria-label="搜索位号、器件、网络、引脚或模型路径" placeholder="搜索位号、器件、网络、引脚或模型路径" value="${E(term)}">
 <select id="pin-mode" aria-label="筛选引脚"><option value="all">全部引脚</option><option value="joined">已归网</option><option value="open">明确留空</option></select>
 <span id="pin-count"></span>${button('pin-clear','清空筛选','refresh','link')}</div>
 <div class="table-wrap pins-wrap"><table class="narrow"><thead><tr><th>器件引脚</th><th>网络</th><th>板图 · 焊盘记录</th><th>系统模型 · 原文位置</th><th>器件拓扑</th></tr></thead><tbody id="pin-rows"></tbody></table></div>
 <details class="fold"><summary>版本、提交和交接依据</summary><div class="pad break">
 ${[['项目',x.project],['方案',x.branch],['修订',x.revision],['本机提交',x.git],['归档提交',sh?.commit],['原生元素提交',sh?.nativeCommit],['提交依据',x.source.submission],['板图摘要',x.source.candidate],['模型摘要',x.source.snapshot]].filter(t=>t[1]).map(([title,v])=>row(title,E(v))).join('')}</div></details></div>`,
 (can('export')&&S.session.electronicsExport?button('download-binding','导出核对回执','download'):'')+ok(),'xlarge')
 $('#pin-filter').oninput=()=>{delete $('#pin-filter').dataset.exactNet;bindingRows()};$('#pin-mode').onchange=bindingRows;$('#pin-mode').value=mode;bindingRows()
}
function pinMap({pin,term,mode,net}) {
 const x=keepBinding(),t=[...x.rows,...x.openPins].find(z=>z.pin===pin)
 if(!t)throw new Error('此版本未找到该引脚。')
 const peers=t.net?x.rows.filter(v=>v.net===t.net&&v.pin!==pin):[]
 const seek=$('#pin-filter')
 if(seek){term=seek.value;mode=$('#pin-mode').value;net=seek.dataset.exactNet||''}
 const back=[data('term',term||''),data('mode',mode||'all'),data('net',net||'')].join(' ')
 const tile=(p,other=false)=>{
   const body=`<span><b>${E(p.pin)}</b> ${E(p.label)} </span><small>${E(p.nominal)} · ${E(p.pad)}</small><small>模型第 ${E(p.line)} 行　板图第 ${E(p.physicalLine)} 条</small>`
   return other?`<button class="pin-point" type="button" data-do="pin-map" ${back} ${data('wire-peer',p.pin)} ${data('pin',p.pin)}>${body}</button>`:`<div class="pin-point origin">${body}</div>`
 }
 const text=t.intentionallyOpen?'模型明确标记此脚留空。空脚不会被视作同一网络。':peers.length?'点右侧引脚切换观察起点。图中关系来自同一版本的焊盘归网和模型端点，不表示信号方向，也未验证铜线导通。':'这个网络只查到当前引脚。请核实设计意图和完整性。'
 openDialog('引脚拓扑 · '+t.pin,`<div class="stack pin-focus">
 <div class="line"><h3>${E(x.board.name)}　${vs(S.r)}</h3>${badge(t.net?'同一网络共 '+(1+peers.length)+' 脚':'明确留空','gold')}</div>
 <p class="caption">${text}</p>
 <div class="pins-graph ${!peers.length?'isolated':''}">${tile(t)}
 <div class="pin-bus"><small>${t.net?'板图网络':'设计声明'}</small><b>${E(t.net||'留空')}</b>${t.endpoints?`<code>${E(t.endpoints[1].join('.'))}</code>`:''}</div>
 <div class="pin-other">${peers.map(p=>tile(p,true)).join('')||`<p>${t.intentionallyOpen?'无对应网络':'无其他端点'}</p>`}</div></div>
 <div class="break">${row(t.net?'模型连接':'端口声明',lineFile(t.file,t.line,t.path))}${row('物理焊盘',E(t.pin+' · '+t.pad+'　/　第 '+t.physicalLine+' 条'))}</div>
 ${x.diagnostics?.length?hint('本版仍有 '+x.diagnostics.length+' 项未通过诊断。请结合电路试验检查原因。','warn'):''}</div>`,
 button('pin-back','返回逐脚表','left','',back)+button('pin-locate','在工程拓扑查看器件','graph','major',data('key','Circuit::'+t.ref)+' '+data('file',t.file))+ok(),'xlarge')
}
function pinDetails(pin){
 const x=keepBinding(),z=[...x.rows,...x.openPins].find(t=>t.pin===pin)
 if(!z)throw new Error('无法定位引脚。')
 const q=$('#pin-filter').value,mode=$('#pin-mode').value,exact=$('#pin-filter').dataset.exactNet||''
 openDialog('引脚依据 · '+z.pin,`<div class="stack"><div class="lab-steps">
 <div><b>${E(z.ref)}</b><span>${E(z.nominal)}</span></div><div><b>${E(z.pad)}</b><span>${E(z.label)}</span></div><div><b>${E(z.net||'留空')}</b><span>物理归网</span></div><div><b>${E(z.line)}</b><span>模型行号</span></div></div>
 <div class="break">${row('模型位置',lineFile(z.file,z.line,z.path))}${row('端口声明',lineFile(z.file,z.portLine))}${row('板图记录','第 '+E(z.physicalLine)+' 条')}
 ${row('连接端点',z.endpoints?E(z.endpoints.map(v=>v.join('.')).join(' → ')):'模型明确留空')}${row('物理器件标识',E(z.component))}${row('模型元素标识',E(z.element))}${row('端点摘要',E(z.endpointHash||'不适用'))}</div>
 ${hint(x.scope)}</div>`,button('pin-back','返回逐脚表','left','',data('term',q)+' '+data('mode',mode)+' '+data('net',exact))+ok(),'large')
}
export function actions({draw,preview}){
 return {
  'open-binding':async()=>{S.binding=await api('circuitBinding',current());renderBinding()},
  'pin-map':pinMap,
  'pin-record':({pin})=>pinDetails(pin),
  'pin-back':({term,mode,net})=>{renderBinding(term,mode);if(net){$('#pin-filter').dataset.exactNet=net;bindingRows()}},
  'pin-net':({net})=>{$('#pin-filter').value=net;$('#pin-filter').dataset.exactNet=net;$('#pin-mode').value='joined';bindingRows()},
  'pin-clear':()=>{$('#pin-filter').value='';delete $('#pin-filter').dataset.exactNet;$('#pin-mode').value='all';bindingRows()},
  'download-binding':()=>saveFile(new Blob([JSON.stringify(keepBinding(),null,2)],{type:'application/json'}),'逐脚核对-'+ver(S.r)+'.json'),
  'lab-refresh':async()=>{await prepare();draw()},
  'lab-choose':({id})=>{if(!get(id))throw new Error('此条试验未载入。请刷新试验。');S.bench.pick=id;draw();if(innerWidth<1000)$('#lab-current')?.scrollIntoView({block:'start'})},
  'lab-run':()=>{
    const op=S.bench.operation,el=$(op===adc?'#lab-pf':'#lab-um')
    if(!el?.checkValidity())throw new Error(op===adc?'请输入 1 到 1000 皮法的总负载。':'附加余量应为 0 到 100 的整数。')
    confirm(op===adc?{operation:op,loadPf:el.valueAsNumber,adjustPullups:$('#lab-adjust').checked}:{operation:op,extraUm:el.valueAsNumber})
  },
  'lab-verify':({id})=>confirm({parent:id},get(id)),
  'lab-retry':({id})=>{
    const rec=get(id)
    if(!retryable(rec))throw new Error('试验起点、权限或运行状态已变化，请刷新。')
    if(rec.parent)return confirm({parent:rec.parent},original(rec))
    const {operation,loadPf,adjustPullups,extraUm}=rec.request
    confirm(operation===adc?{operation,loadPf,adjustPullups}:{operation,extraUm})
  },
  'lab-confirm':async()=>{
    const {scope:k,...args}=S.bench.pending
    if(k!==scope())throw new Error('试验起点已变化。请刷新。')
    const result=await api('experimentStart',{...current(),...args,confirm:true})
    closeDialog()
    sync(await api('experiments',current()),result.id);draw()
  },
  'lab-halt':({id})=>openDialog('停止试验',hint('停止后不会采用本轮结果。若仍需要核对，请从同一版本重新开始。','warn'),cancel()+use('stop','确认停止','stop',id,'danger')),
  'lab-stop':async({id})=>{await api('experimentStop',{p:S.p,job:id});closeDialog();await prepare();draw();alertBar('已申请停止，请等待本机进程退出。')},
  'lab-adopt':({id,verify})=>preview('lab',{job:id,verification:verify}),
  'lab-export':async({id})=>{const bytes=await api('experimentExport',{p:S.p,job:id},true);saveFile(bytes,'电路试验-'+ver(get(id).rev)+'-'+short(id)+'.zip')},
  'lab-figure':zoomFigure
 }
}
