// The visible resources depend on the current revision. Retain the original
// handlers, including permissions, for infrequent workbench tools.
import {S,E,I,$,button,can,br,ver,branchMain,data,head,writable,isMain,initials,roleName,openDialog,closeDialog} from './ui.js'
import {findingTitle,readableKey,measureUnit} from './interconnect.js'
import {context,state} from './station.js'
import {allocationGaps} from './design-chain.js'
import {libraryTree} from './project-center.js'
import {issues} from './traceability.js'
import {hasLayout} from './board-probe.js'
import {available as motionReady} from './motion.js'
import {available as tablesReady} from './tables.js'

const titles={
 editor:['源码与拓扑','code'],
 topology:['系统拓扑','graph'],pairs:['双对象关系','cable'],issues:['链路诊断','scan'],params:['关联参数','model'],
 requirements:['需求追溯','shield'],activities:['功能与动作流','route'],schematic:['原理图','circuit'],layout:['PCB 布局','pcb'],board:['板图追线','route'],
 motion:['状态与波形','pulse'],history:['版本与审查','branches'],members:['成员与权限','users'],
 home:['工程摘要','home'],workflow:['工作记录','review'],assistant:['工程助手','assistant'],objects:['对象目录','box'],files:['工程原件','files'],
 branches:['独立方案','branches'],reviews:['合稿审查','review'],evidence:['复核依据','shield'],events:['操作记录','log'],storage:['共享仓库','storage'],
 bench:['电路试验','circuit'],device:['器件设计','board'],electronics:['电子设计','pcb'],tables:['工程表格','model']
}
const admin=()=>S.me?.role==='admin'
const visible=k=>{
 if(k==='members')return admin()
 if(k==='device')return !!S.session.design
 if(k==='electronics')return !!S.session.electronics
 if(!S.doc)return false
 switch(k){
  case 'board':return !!S.doc.revision.summary.board
  case 'layout':return hasLayout()
  case 'schematic':return hasLayout('schematic')
  case 'bench':return !!S.session.electronics
  case 'tables':return tablesReady()
  case 'motion':return motionReady()
  case 'pairs':return context().choices.length>1
  case 'requirements':return context().requirements.length>0
  case 'activities':return context().actions.length>0
  case 'params':return !!S.doc.index.parameters.length
  case 'issues':return !!(context().rules.length||issues().length||S.doc.index.parameters.length)
  default:return true
 }
}
const sections=[
 ['系统模型','MODEL',['editor','topology','requirements','activities']],
 ['板图与试验','DESIGN',['schematic','layout','board','motion','tables']],
 ['工程协作','TEAM',['history','members']]
]
const project=()=>S.doc?.project
const icon=(op,title,ic,attrs='',css='')=>`<button type="button" class="ws-icon ${css}" title="${E(title)}" aria-label="${E(title)}" data-do="${op}" ${attrs}>${I(ic,18)}</button>`
const trigger=(key,txt,ic='')=>button('ws-menu',txt,ic,'ws-trigger',data('key',key)+' aria-haspopup="true"')
function navTitle(k){
 if(['branches','reviews','evidence'].includes(k))return 'history'
 if(['pairs','issues','params','objects','home'].includes(k))return 'topology'
 return k
}
function rail(){
 if(project()&&S.page==='editor'){
  const action=(id,txt,ic)=>`<button data-pane="${id}" title="${txt}" aria-label="${txt}">${I(ic,21)}</button>`
  const link=k=>visible(k)?icon('page',...titles[k],data('page',k)):''
  return `<div id="ws-icons">${action('explorer','工程资源管理器','files')}${icon('ws-search','搜索命令或对象','search')}
   ${link('history')}${link('topology')}${link('issues')}${link('schematic')}${link('layout')}${link('board')}${link('motion')}
   <div class="grow"></div>${action('ai','显示或隐藏工程助手','assistant')}${icon('tool-settings','智能体工具设置','settings')}</div>`
 }
 const rows=project()?['editor','topology',...['schematic','layout','board','motion'].filter(visible),'history']:[]
 return `<div id="ws-icons">${icon('projects','工程中心','files','',!project()?'active':'')}
 ${rows.map(k=>icon('page',...titles[k],data('page',k),navTitle(S.page)===k?'active':'')).join('')}
 ${project()?`<hr>${icon('page','工程助手','assistant',data('page','assistant'),S.page==='assistant'?'active':'')}`:''}
 <div class="grow"></div>${icon('tool-settings','智能体工具设置','settings')}</div>`
}
function navigation(){
 if(!project())return libraryTree()
 const files=Object.keys(S.doc.revision.files||{}).filter(k=>/\.(sysml|kerml|epro2|svg)$/i.test(k))
 const jump=k=>{
  const [label,ic]=titles[k],selected=navTitle(S.page)===k,extra=k==='history'?S.doc.reviews.filter(r=>r.state==='pending').length:0
  const gaps=k==='requirements'?allocationGaps(context()):[]
  const cue=gaps.length?`<b class="ws-count ws-gap" title="${E(gaps.length+' 个动作未找到执行设备分配，例如「'+readableKey(gaps[0].step)+'」')}">${gaps.length} 待分配</b>`:''
  return `<button class="${selected?'selected':''}" data-do="page" ${data('page',k)} ${selected?'aria-current="true"':''}>${I(ic,17)}<span>${label}</span>${cue}${extra?'<b class="ws-count">'+extra+'</b>':''}</button>`
 }
 return `<div class="ws-side-heading">工程资源管理器${icon('ws-menu','工程操作','more',data('key','file'))}</div>
 <button data-do="projects" class="ws-current">${I('box',22)}<span class="ellipsis"><b title="${E(project().name)}">${E(project().name)}</b><small>${S.doc.revision.summary.models} 份模型 · ${S.doc.index.links.length} 条关系</small></span>${I('down',14)}</button>
 <button class="ws-branch" data-do="branch-picker">${I('branches',16)}<span class="ellipsis">${E(br(S.b))}</span><code>${ver(S.r)}</code>${I('down',14)}</button>
 ${sections.map(([label,en,keys])=>{
  const list=keys.filter(visible)
  return list.length?`<details open><summary class="ws-group">${I('down',13)}${label}<code>${en}</code></summary>${list.map(jump).join('')}</details>`:''
 }).join('')}
 <details class="ws-docs" open><summary class="ws-group">${I('down',13)}关联原件<code>FILES</code></summary>
 ${files.slice(0,S.page==='editor'?files.length:4).map(f=>`<button data-do="${/\.(sysml|kerml)$/i.test(f)?'source':'file-meta'}" ${data('file',f)} ${data('name',f)} title="${E(f)}">${I('source',15)}<span class="ellipsis">${E(f.split('/').pop())}</span></button>`).join('')}
 ${button('page','全部原件','files','ws-allfiles',data('page','files'))}</details>
 <div class="ws-side-bottom">${I('storage',15)}本机工作区 <span class="grow"></span>主线 <code>${ver(branchMain().head)}</code></div>`
}
function diagnosticsLink(){
 const m=context(),problems=issues(),failed=m.rules.filter(x=>x.rule.status!=='holds')
 const minor=problems.length-failed.length
 const outstanding=state().pendingValues?.size||0
 if(outstanding)return button('ws-parameter',outstanding+' 项未保存','edit','ws-check hold',data('key',state().pendingValues.keys().next().value))
 const text=failed.length?failed.length+' 项判据需处理':minor?minor+' 项待核对':m.rules.length?'判据 '+m.rules.length+' / '+m.rules.length:'参数'
 if(!visible('issues'))return ''
 if(S.page==='topology'&&failed.length===1&&!minor)return button('qi-open',findingTitle(failed[0].rule),'warn','ws-check bad',data('rule',failed[0].id))
 return button('ws-diagnose',text,problems.length?'warn':m.rules.length?'check':'model','ws-check '+(failed.length?'bad':minor?'hold':'ok'))
}
function tabs(){
 if(!project())return ''
 const k=S.page
 const primary=k==='topology',drawing=k==='schematic'||k==='layout'
 const tab=(id,active)=>`<button data-do="page" data-page="${id}" class="ws-tab ${active?'active':''}" ${active?'aria-current="page"':''}>${I(titles[id][1],16)}${titles[id][0]}</button>`
 return `<div id="ws-tabs">${tab('editor',false)}${tab('topology',primary)}
 ${drawing?['schematic','layout'].filter(visible).map(id=>tab(id,k===id)).join(''):''}
 ${!primary&&!drawing?tab(k,true)+icon('page','关闭当前视图，回到拓扑','close',data('page','topology'),'ws-close'):''}
 <div id="ws-return"></div><div class="grow"></div>${!['issues','params'].includes(k)?diagnosticsLink():''}
 ${icon('ws-menu','可用视图','more',data('key','view'))}</div>`
}
function header(calc){
 const p=project()
 const menus=p?[['file','文件'],['edit','编辑'],['view','视图'],['tools','工具'],['team','协作'],['help','帮助']]:[['file','文件'],['tools','工具'],['help','帮助']]
 return `<header id="bar">${icon('nav','导航','menu','','mobile-only')}<button type="button" class="brand" data-do="projects" aria-label="NRTS 工程中心"><img alt="" src="/mark.svg"><strong>NRTS</strong></button>
 <nav class="ws-menus">${menus.map(m=>trigger(...m)).join('')}</nav>
 <div class="ws-path">${I(p?'box':'files',17)}<button data-do="projects" class="ellipsis">${E(p?.name||'工程中心')}</button>
 <i>/</i>${p?`<button data-do="branch-picker" class="ellipsis">${E(br(S.b))}</button><code>${ver(S.r)}</code>`:'本机工作区'}</div>
 <div id="calculation">${calc}</div><button class="ws-search" data-do="ws-search" aria-label="搜索命令或对象">${I('search',16)}<span>搜索命令或对象</span><kbd>${/Mac|iP(hone|ad)/.test(navigator.platform)?'⌘ K':'Ctrl K'}</kbd></button>
 ${icon('refresh','重新载入','refresh') }${icon('about','本机检查与权限','info')}
 <button id="ws-user" data-do="profile" title="${E(S.me.user)}" class="ws-avatar" aria-label="账号菜单">${E(initials(S.me.user))}</button></header>`
}
function footer(repo){
 const p=project(),k=S.page
 return `<b class="ws-key"><i></i> ${k==='editor'?'SYSML':p?'2D　/　'+E(titles[k]?.[0]||'工程'):'NRTS'}</b>
 ${p?`<span>${I('branches',14)}${E(br(S.b))} / ${ver(S.r)}</span>
 <span>${I(head()&&writable()?'edit':'lock',14)}${!head()?'历史只读':isMain()?'主线保护':writable()?'方案可编辑':'只读'}</span>`:''}
 <span class="ws-role">${I('shield',14)}${E(roleName[S.me.role])}</span><div class="grow"></div>
 <button id="repo-indicator" data-do="${p?'page':'refresh'}" data-page="storage">${repo}</button>
 <span class="ws-platform">${I('storage',14)} 本机工作区</span><code>NRTS　/　SYSML v2</code>`
}
function menuItems(key){
 const view=(k,txt='')=>visible(k)?button('page',txt||titles[k][0],titles[k][1],'',data('page',k)):''
 const items={
 file:()=>button('projects','工程中心','files')+(admin()?button('import','新建或导入工程','upload')+button('catalog','从样本建立副本','plus'):'')+view('files')+(can('export')?button('download','导出工程','download'):''),
 edit:()=> (can('branch')?button('fork','新建独立方案','branches'):'')+view('pairs','对照两端并改接')+view('issues','检查与修改参数')+view('objects')+view('editor','编辑模型原文')+button('ws-design','需求与功能建模','route'),
 view:()=>view('editor')+view('topology')+view('pairs')+view('issues')+view('requirements')+view('activities')+view('schematic')+view('layout')+view('board')+view('motion')+view('tables')+view('home')+view('workflow'),
 tools:()=>view('assistant')+view('bench')+view('device')+view('electronics')+(project()?button('checks','本版复核','review'):'')+button('tool-settings','智能体工具设置','settings'),
 team:()=>view('history')+view('branches')+view('reviews')+view('evidence')+view('members')+view('events')+view('storage'),
 help:()=>button('wayfinder','查看操作路径','go')+button('about','本机检查与权限','shield')+button('ws-search','搜索命令或对象','search')
 }
 return items[key]?.()||''
}
function quickFind(){
 openDialog('搜索命令或对象',`<div class="stack"><input type="search" id="ws-find" role="combobox" aria-label="搜索命令或对象" autocomplete="off" aria-autocomplete="list" aria-expanded="true" aria-controls="ws-results" placeholder="${project()?'搜索设备、端口、参数、问题或命令':'搜索工程或命令'}" autofocus>
 <div id="ws-results" role="listbox"></div></div>`)
 const field=$('#ws-find'),box=$('#ws-results')
 const index=project()&&context()
 const aliases={
  board:'AI EDA AIEDA 归网 查线 换脚 信号 板级设计',
  schematic:'AI EDA AIEDA 电路图 Schematic',
  layout:'AI EDA AIEDA 板级设计 焊盘'
 }
 let active=0
 function mark(i){
  const rows=box.querySelectorAll('button')
  const previous=rows[active]
  if(previous)previous.setAttribute('aria-selected','false')
  if(!rows.length){field.removeAttribute('aria-activedescendant');return}
  active=Math.max(0,Math.min(i,rows.length-1))
  const chosen=rows[active]
  chosen.setAttribute('aria-selected','true')
  field.setAttribute('aria-activedescendant',chosen.id)
  chosen.scrollIntoView({block:'nearest'})
 }
 function list(){
  const term=field.value.trim().toLowerCase(),tokens=term.split(/\s+/)
  const fits=(...data)=>{const text=data.join(' ').toLowerCase();return tokens.every(t=>text.includes(t))}
  const results=[]
  if(index){
   // A search for a visible device or parameter name must also work when
   // the SysML file gives it a different, qualified or untranslated name.
   if(term){
    for(const {rule,id,keys} of index.rules){
     const title=findingTitle(rule)
     if(rule.status==='holds'||!fits(title,rule.label))continue
     const key=keys.find(k=>index.params.has(k))
     if(key)results.push(button(S.page==='topology'?'qi-open':'nx-rule',title+'　·　'+rule.label,'warn','',data('rule',id)))
     if(results.length>=4)break
    }
    let count=0
    for(const p of index.params.values()){
     const value=[p.value,measureUnit(p)].filter(v=>v!=null&&v!=='').join(' ')
     const label=readableKey(p.owner)+' · '+readableKey(p)
     if(!fits(p.key,label,value))continue
     results.push(button('qi-open',label+'　'+value,'model','',data('key',p.key)+' title="'+E(p.key)+'"'))
     if(++count>=8)break
    }
   }
   let shown=0
   for(const o of index.objects.values()){
    if(!o.file||index.params.has(o.key))continue
    const label=readableKey(o.key)
    if(!fits(o.key,o.name,label,o.owner&&readableKey(o.owner)))continue
    const where=o.key.split('::').slice(0,-1).join(' / ').replaceAll("'",'')
    const caption=label+(where?'　·　'+where:'')
    const attr=data('view','#interconnection')+' '+data('file',o.file)+' '+data('key',o.key)+' title="'+E(o.key)+'"'
    results.push(button('nx-locate',caption,'pin','',attr))
    if(++shown>=16)break
   }
   if(fits('需求与功能建模'))results.push(button('ws-design','需求与功能建模','route'))
  }else for(const p of S.projects)if(fits(p.name,p.owner))results.push(button('open',p.name,'box','',data('id',p.id)))
  for(const k of Object.keys(titles))if(visible(k)&&fits(titles[k][0],aliases[k]||''))results.push(button('page',titles[k][0],titles[k][1],'',data('page',k)))
  box.innerHTML=results.join('')||'<p class="nx-note">当前范围没有匹配项。</p>'
  box.querySelectorAll('button').forEach((row,i)=>{
   row.id='ws-result-'+i;row.setAttribute('role','option');row.setAttribute('aria-selected','false');row.tabIndex=-1
  })
  box.scrollTop=0;mark(0)
 }
 field.oninput=list
 field.onkeydown=e=>{
  if(e.isComposing||e.altKey||e.metaKey||e.ctrlKey)return
  if(['ArrowDown','ArrowUp'].includes(e.key)){
   e.preventDefault();mark(active+(e.key==='ArrowDown'?1:-1))
  }else if(e.key==='Enter'){
   e.preventDefault();if(!e.repeat)box.querySelector('[aria-selected=true]')?.click()
  }
 }
 list()
}
function actions({go}){
 return {'ws-search':quickFind,'ws-diagnose':()=>{
  const m=context(),first=m.rules.find(r=>r.rule.status!=='holds')
  state().diagnosis=first?{id:first.id,mode:'rule'}:issues().length?{mode:'records'}:{mode:'rule'}
  return go('issues')
 }}
}
export {rail,navigation,tabs,header,footer,menuItems,quickFind,actions,visible}
