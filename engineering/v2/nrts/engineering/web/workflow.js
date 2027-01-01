import {S,E,$,$$,button,square,badge,fmt,size,data,code,hint,empty,panel,I,row,opt,ver,br,vs,daytime,can,head,writable,isMain,current,branchMain,tasklabel,actionName,roleName,openDialog,closeDialog,api,alertBar} from './ui.js'
import {heading,revbar,checks,tab,when} from './panels.js'
import * as F from './forms.js'
import {available as hasMotion} from './motion.js'
import {available as hasTables,inspectTables} from './tables.js'

const steps=['建立副本','定位与调查','独立试改','复算与对比','独立审查','追溯与恢复']
const number=n=>String(n).padStart(2,'0')
const jump=(action,label,icon,props='',primary=false)=>button(action,label,icon,primary?'major':'',props)
const titleFor={open:'发起任务',note:'工程记录',done:'核对完成',cancel:'搁置任务',reopen:'重新打开'}
const markFor={budget:'circuit',valve:'clock',imaging:'graph',paired:'board',lanes:'swap',rig:'assistant',rain:'circuit',circuit:'board',motion:'clock',register:'files',apollo:'box'}
const links=(a,b)=>data('a',a)+' '+data('b',b)
const startButton=()=>button('catalog','从样本建立副本','files','major')
export function intro(){
 const admin=S.me.role==='admin',list=S.projects
 return `<section class="flow-strip"><div class="flow-name"><div><span class="flow-id">WORKSPACE　/　${E(S.session.version)}</span>${badge(S.session.workspace||'本机','gold')}</div>
 <h2>${list.length?'选择工程，继续工作':'从工程副本开始'}</h2><p>${list.length?'进入工程后，在「工作流程」查看当前方案与下一步。':'选择已登记的模型，或导入自己的工程与配套原件。'}</p></div>
 <div class="flow-tools"><div class="steps-mini">${steps.map((t,i)=>`<div><span>${number(i+1)}</span>${E(t)}</div>`).join('')}</div><div class="actions">${admin?startButton():''}${button('wayfinder','查看操作路径','go','dark-ghost')}</div></div></section>`
}
export function guide(){
 const paths=[
 ['准备','由管理员建立样本副本，或导入模型、原件与审查条件。为修改人和独立审查人分别建立账号。','members','成员与权限'],
 ['调查','进入工程定位对象。用工程助手询问影响，打开回执回到原文、拓扑或参数。外部模型需逐轮授权。','assistant','工程助手'],
 ['变更','先从选定版本建立独立方案。按需改参数、拓扑或接线。电路试验会保留独立的运行记录。','branches','独立方案'],
 ['复算','核对改动清单、判据与未覆盖范围。保留受阻方案，写下原因或退回修改。','workflow','工作流程'],
 ['协作','从原始版本再开方案。两边修改后合入当前方案，明确处理冲突，再提交审查。','reviews','合稿审查'],
 ['复核','在右上角退出登录，由未参与修改或提交的另一个账号登录。打开待审项，复验后批准或退回。','reviews','查看审查单'],
 ['恢复','在历史中选择两个版本比较，按字段撤销或从旧版新建方案。主线恢复同样需要审查。','history','版本历史'],
 ['留证','给已核对的主线加标签，核验共享回读并导出。工作记录和电路试验保存在本机，需另行导出。','storage','共享仓库']]
 openDialog('从需求到版本验收',`<div class="stack">${paths.map(([name,h,page,label],i)=>`<div class="quick-help"><b>${number(i+1)}　${name}</b><span>${E(h)}</span>${(page==='members'?S.me.role==='admin':!!S.doc)?tab(page,label,'right','link'):''}</div>`).join('')}${hint('换成另一个登录账号只验证角色边界。真实工程仍应由另一位工程师作出独立判断。')}</div>`,F.ok(),'large')
}
async function catalog(){
 const rows=S.catalog=await api('catalog')
 openDialog('选择工程副本',`<div class="stack"><p class="sub">每次都会在本机建立一份新工程，保留原件。构造模型用于排查边界，不作实物依据。</p>
 <div class="sample-grid">${rows.map(x=>`<button class="sample-choice" data-do="pick-sample" data-key="${x.key}" ${x.available?'':'disabled'}><div class="line"><span class="foldermark">${I(markFor[x.key])}</span>${badge(x.available?x.kind:'本机未安装',x.available?'':'gold')}</div><b>${E(x.name)}</b><span>${E(x.detail)}</span><small>${x.available?'选择此工程':'需另行导入'} ${I('go',14)}</small></button>`).join('')}</div></div>`,F.cancel()+button('import','手动导入其他工程','upload'),'xlarge')
}
function selectCase({key}){
 if(key==='register')return inspectTables(true)
 const x=S.catalog.find(y=>y.key===key)
 let n=x.name,i=2
 while(S.projects.some(p=>p.name===n))n=x.name+' · '+i++
 openDialog('建立本机副本',`<div class="stack">
 <label>新工程名称<input id="copy-title" value="${E(n)}" maxlength="80" autofocus></label>
 <p>${E(x.detail)}</p>
 ${x.rules.length?panel('随示例启用的试验判据',`<div class="pad stack">${x.rules.map(t=>`<div class="flex gap6">${I('check',14)} ${E(t)}</div>`).join('')}<small>这些是演练条件，不替代项目负责人给出的实际指标。</small></div>`):hint('保留模型本身的检查。未额外添加示例数值条件。')}
 <label class="check"><input id="copy-shared" type="checkbox"><span>同时加入本机共享仓库 <small>不选则只写入本地版本库，可稍后启用共享。</small></span></label>
 ${hint('将核对样本并建立初始版本。不会为你生成修改结果、审批意见或账号。')}</div>`,button('catalog','返回样本','left')+button('copy-case','确认建立副本','plus','major',data('key',key)))
}
export async function prepare(){S.flow=await api('daybook',current())}
const reviewer=()=>can('review')||(S.me.role==='reviewer'&&S.me.areas.length>0)
const access=()=>can('branch')||reviewer()
function todoCard(t){
 const canEnd=t.owner===S.me.user||S.me.role==='admin'
 const controls=t.state==='open'?(access()?button('write-note','补充记录','plus','small',data('id',t.id)+ ' '+data('mode','note')):'')+(canEnd?button('write-note','搁置','','small',data('id',t.id)+' '+data('mode','cancel'))+button('write-note','核对完成','check','small',data('id',t.id)+' '+data('mode','done')):''):canEnd?button('write-note','重新打开','restore','small',data('id',t.id)+' '+data('mode','reopen')):''
 return `<section class="task-record"><div class="line"><strong>${E(t.goal)}</strong>${t.state==='open'?badge('进行中','blue'):badge(t.state==='done'?(t.applies?'本版已核对':'仅历史版已核对'):'已搁置',t.applies?'ok':'')}</div>
 <p class="sub break">${E(t.criteria)}</p>
 ${(t.targets||[]).map(v=>`<div class="goal-descr"><code>${E(v.key)}</code> <b>${E(v.op)} ${E(v.value)} ${E(v.unit)}</b></div>`).join('')}
 <div class="caption">${E(t.owner)}　从 ${E(br(t.branch))} · ${ver(t.start)} 发起　${daytime(t.log[0].stamp,true)}</div>
 ${t.log.length>1?`<details class="fold" ${t.state==='open'?'open':''}><summary>查看 ${t.log.length-1} 条记录</summary>${t.log.slice(1).reverse().map(x=>`<div class="wlog"><div class="line"><b>${E(titleFor[x.detail.action])}　·　${E(x.actor)}</b><span class="caption">${daytime(x.stamp,true)} ${when(x.rev,ver(x.rev))}</span></div>${E(x.detail.note)}</div>`).join('')}</details>`:''}
 <div class="actions">${controls}</div></section>`
}
function addGoal(){
 if($$('.target-input').length>=12)throw new Error('一项任务最多 12 个量化目标。')
 const options=S.doc.index.parameters.filter(t=>t.editable).map(v=>opt(v.key,v.key+'　当前 '+v.value+' '+(v.unit||''))).join('')
 $('#target-list').insertAdjacentHTML('beforeend',`<div class="target-input"><select class="goal-key" aria-label="验收参数">${options}</select><select class="goal-op" aria-label="比较符">${['=','<=','>=','<','>'].map(s=>opt(s,s,'=')).join('')}</select><input class="goal-number" aria-label="目标值" placeholder="目标值" maxlength="100">${square('remove-goal','删除目标','close')}</div>`)
}
function writeForm({id,mode='open'}){
 const task=S.flow.tasks.find(t=>t.id===id)
 const main=mode==='open'
 const problem=mode==='done'&&!isMain()
 openDialog(titleFor[mode],`<div class="stack">${revbar()}
 ${mode==='cancel'?hint('搁置后，已关联的待审请求将失效。重新打开任务后需重新送审。','warn'):mode==='reopen'?hint('重新打开后需补充新的核对记录。旧观察不能直接用于关闭任务。'):''}
 ${main?`<label>变更目标<input id="work-goal" maxlength="160" placeholder="写明目标、范围和需要保留的行为" autofocus></label><label>验收条件<textarea id="work-criteria" maxlength="400" rows="4" placeholder="应检查的参数、连接、否定场景和交付物"></textarea></label>`:
 `<b>${E(task.goal)}</b>${problem?hint('核对完成应在主线进行，先回到主线并确认独立审查结果。','warn'):`<label>${mode==='note'?'本版实际观察及未决项':'处理依据'}<textarea id="work-text" rows="5" maxlength="600" autofocus></textarea></label>`}`}
 ${main&&S.doc.index.parameters.some(p=>p.editable)?`<div><div class="line"><b>量化目标（可选）</b>${button('add-goal','添加参数目标','plus','small')}</div><div id="target-list"></div><small>提交时选择关联本任务，将按合稿后的实际值核对。其余文字要求仍由审查人判断。</small></div>`:''}
 ${hint(mode==='done'?'需有关联本任务的独立审查和本版核对记录。只对这一版有效。':'记录留在本机，绑定当前方案与版本。不能替代工程审批或实物验证。')}</div>`,
 F.cancel()+(problem?button('switch','返回主线','go','major',data('b',S.doc.project.main)):button('record-work','保存记录','check','major',data('mode',mode)+' '+data('id',id||''))))
}
function station(i,icon,label,desc,buttons,mark='',lead=false){
 return `<div class="station ${lead?'now':''}"><span class="axis-label">${number(i)}</span><div class="station-content"><div class="line"><h3>${I(icon)}${label}</h3>${mark}</div><p class="sub">${E(desc)}</p><div class="actions">${buttons}</div></div></div>`
}
const saw=(name)=>S.flow.activity.find(e=>e.action===name&&e.rev===S.r)
function currentActions(){
 const d=S.doc,f=S.flow,r=d.revision,s=r.summary,master=isMain(),active=writable(),changed=!master&&d.branch.fork!==S.r
 const board=!!s.board,lab=['rain','circuit'].includes(f.sample)||!!s.lab||!!S.doc.revision.files['Circuit.sysml']
 const pending=d.reviews.filter(x=>x.state==='pending'),mine=pending.find(x=>x.branch===S.b)
 const old=!head(),tested=saw('rehearse')?.result,approved=d.reviews.find(x=>x.result===S.r&&x.state==='approved')
 const variant=active&&Object.keys(f.templates).length
 const focus=old?5:!s.checkable?3:pending.length&&reviewer()?4:!active?(approved?5:2):changed?(!tested?3:4):2
 const rules=(s.blocks.length?hint(s.blocks.slice(0,4).join('　·　')+(s.blocks.length>4?'　还有 '+(s.blocks.length-4)+' 项':''),'warn'):'')+(s.native.status!=='pass'?hint('第二套模型核对未通过或未完成。'+(s.native.reason||'请查阅校验详情。'),'warn'):'')
 const view=tab('topology','查看拓扑','graph','')+tab('assistant','询问助手','assistant','')+tab('files','原件','files','link')+(hasMotion()?tab('motion','状态回放','clock','major'):'')+(hasTables()?tab('tables','工程表格','files','major'):'')
 const modify=active?((hasTables()?tab('tables','联动修改表格','files','major'):board?tab('board','选择接线','board','major'):variant?button('choose-variant','载入通道改动','swap','major'):s.parameters?button('edit','编辑参数','edit','major'):tab('topology','图形编辑','edit','major'))+tab('files','模型原文','source','')):can('branch')?button('fork',old?'从此版建方案':'新建独立方案','plus','major'):''
 const compare=(changed?button('diff-two','对比起点','diff','',links(d.branch.fork,S.r)):r.prev?button('diff-two','对比上一版','diff','',links(r.prev,S.r)):'')
 const other=d.branches.some(b=>b.id!==S.b&&b.id!==d.project.main&&b.state==='open'&&b.head!==b.fork)
 const resolve=(changed&&active&&!mine?button('plan','预览合稿','merge'):'')+(other&&active&&can('edit')?button('combine','合入其他方案','branches'):'')+tab('reviews','合稿审查','review','')
 return `<div class="flow-hero"><div><span class="flow-id">${old?'HISTORY':master?'BASELINE':'WORKING COPY'}　/　${ver(S.r)}</span><h2>${E(br(S.b))}</h2><p>${E(f.detail||'按当前版本核对模型、原件与审查记录。')}</p></div><div class="hero-stats"><div><b>${fmt(s.files)}</b>文件</div><div><b>${fmt(s.objects)}</b>对象</div><div><b>${fmt(s.connections)}</b>连接</div></div></div>${rules}
 <div class="flow-grid"><div class="stack">${panel('操作路径',`<div class="workflow-stations">
 ${station(1,'graph','定位对象与原件',board?'按版图和网络核对真实端点。并非每个网络都已有模型连接。':'选择对象查源文件与关联范围。询问助手需本人确认可发送的工程范围。',view,saw('answer')?badge(saw('answer').result.valid?'有助手回执':'本轮助手失败',saw('answer').result.valid?'blue':'gold'):'')}
 ${station(2,'branches','独立变更',active?(variant?'在源版本新建两个方案，分别载入通道裁减与换线。':'修改只会进入所选方案，确认预演后才保存。'):master?'主线受保护。新建方案，或打开已有方案继续工作。':'当前版本只读，可从这个起点另建方案。',modify+tab('branches','查看方案','branches','')+(lab&&S.session.electronics?tab('bench','电路试验','circuit',''):''),badge(active?'可编辑':'只读',active?'blue':''),focus===2)}
 ${station(3,'shield','复算与影响',tested?'已用本版文件重新解析。结果限于列出的检查项，原来未消除的阻断仍然有效。':'从文件快照重新构建模型并执行现有判据。不会批准、改写或代替电路专项检查。',button('rehearse','重新计算','refresh',focus===3?'major':'')+compare+button('checks','查看判据','eye','link'),tested?badge(tested.checkable?'本版已复算':'复算有阻断',tested.checkable?'ok':'bad'):badge('未见本版复算'),focus===3)}
 ${station(4,'review','合稿与独立审查',pending.length?'有待审申请。提交人和参与修改的账号均不能自审。':'需要时先合入另一份独立方案。主线变更须经另一位有权限的审查人复验。',resolve,approved?badge('已批准','ok'):pending.length?badge(pending.length+' 份待审','gold'):'',focus===4)}
 ${station(5,'history','回读、恢复与交付','从历史对比或撤销修改。可从旧版新建恢复方案。同步和校验完成后，再取回共享仓库原件。',tab('history','历史与恢复','history','')+tab('storage','仓库与导出','storage','')+(master&&can('tag')&&s.checkable?button('tag','固定基线','tag','link'):''),saw('export')?badge('有导出记录','blue'):'',focus===5)}
 </div>`,button('wayfinder','完整路径','info','link'))}</div>
 <div class="stack">${panel('本机变更任务',f.tasks.length?f.tasks.map(todoCard).join(''):empty('尚无变更任务','记录目标、验收条件和本次测试的实际观察。',access()?button('write-note','新建任务','plus'):'','review'),access()&&f.tasks.length?button('write-note','新建','plus','small'):'')}
 ${panel('本版证据',`<div class="pad">${row('版本来源',E(tasklabel(r)))}${row('模型判据',s.checkable?(s.native.status==='pass'?badge('无当前阻断','ok'):badge('单引擎 · 未全验','gold')):badge(s.blocks.length+' 条阻断','bad'))}${row('独立审查',approved?E(approved.reviewer):'本版未记录')}${row('固定标签',E(d.tags.filter(t=>t.rev===S.r).map(t=>t.name).join('、')||'无'))}
 ${f.activity.filter(x=>x.rev===S.r).slice(0,7).map(z=>`<div class="flow-log"><span>${E(actionName[z.action]||z.action)}</span><small>${E(z.actor)} · ${daytime(z.stamp)}</small></div>`).join('')}<div class="actions spacer">${tab('events','操作记录','log','link')}${tab('evidence','字段依据','shield','link')}</div></div>`)}
 ${S.me.role==='admin'?panel('分权核对',`<div class="pad stack"><p class="sub">为工程师与独立审查人分别指定工程和可操作区域。切换账号后重新打开同一工程。</p><div class="actions">${tab('members','成员与权限','users','')}${button('logout','退出登录','signout','link')}</div></div>`):''}
 </div></div>`
}
export function content(){
 return heading('工作流程',revbar(),button('refresh','刷新','refresh')+(can('export')?button('export-audit','导出工作记录','download'):'')+tab('assistant','工程助手','assistant','major'))+currentActions()
}
export function saveFile(blob,name){
 const a=document.createElement('a'),url=URL.createObjectURL(blob)
 a.href=url;a.download=name.replace(/[\\/:*?"<>|]/g,'-');document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000)
}
export function actions({opened,loadDoc,draw}){
 return {catalog,'pick-sample':selectCase,wayfinder:guide,
 'copy-case':async({key})=>{const v=await api('copyCase',{name:F.val('copy-title'),case:key,shared:$('#copy-shared').checked,confirm:true})
   await opened(v,'topology');alertBar('已建立独立副本，请核对工程及判据。')},
 'write-note':writeForm,
 'add-goal':addGoal,
 'record-work':async({mode,id})=>{
   const input=mode==='open'?{goal:F.val('work-goal'),criteria:F.val('work-criteria'),targets:$$('.target-input').map(x=>({key:$('.goal-key',x).value,op:$('.goal-op',x).value,value:$('.goal-number',x).value.trim()}))}:{id,seq:S.flow.tasks.find(t=>t.id===id).seq,note:F.val('work-text')}
   await api('worklog',{...current(),...input,action:mode})
   await loadDoc(S.p,S.b,S.r,'workflow',{keep:true});alertBar('已写入当前版本的本机工作记录。')},
 'choose-variant':()=>openDialog('选择通道变更',`<div class="stack">${hint('这些是可编辑的构造场景。逐字比较候选原文，确认删除清单后才保存。每种修改从同一原始版本开始。')}${Object.entries(S.flow.templates).map(([k,v])=>button('preview-variant',v,'swap','wide',data('key',k))).join('')}</div>`,F.cancel()),
 'preview-variant':async({key})=>F.previewDialog(await api('variant',{...current(),variant:key})),
 'rehearse':async()=>{const y=await api('rehearse',current());await prepare();draw();openDialog('从文件快照重新计算 · '+ver(S.r),`<div class="stack">${hint('复算依据为本版原件和判据，不能代替独立审查、原生电路复检或实物试验。')}${row('清单摘要',code(y.record.digest,22))}${checks(y.summary)}</div>`,F.ok(),'large')},
 'export-audit':async()=>{const report=await api('auditReport',current());saveFile(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}),S.doc.project.name+'-'+ver(S.r)+'-工作记录.json')}
 }
}

