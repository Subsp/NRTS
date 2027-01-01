import {S,E,I,button,badge,fmt,daytime,data,empty,br,ver} from './ui.js'
import {findingTitle} from './interconnect.js'
import {searchBox,match,state} from './station.js'

const visited=new Map(),pinned=new Set()
const version=n=>'V'+String(n).padStart(2,'0')
function remember(page){
 if(!S.doc||page==='members'||!page)return
 const memory=state(),selection=memory.selection
 // Save only navigation state for this exact version, never an input
 // buffer, pending proposal, or uncommitted assignment.
 if(page==='activities'||page==='requirements')selection[page]={...memory[page]}
 if(page==='board')selection.probe={net:memory.net,part:S.boardPart}
 if(page==='reviews')selection.review=S.review?.id
 if(page==='history')selection.revision=memory.inspection?.revision.id
 visited.delete(S.p)
 visited.set(S.p,{branch:S.b,rev:S.r,branchName:br(S.b),version:ver(S.r),page,selection,at:Date.now()})
 if(visited.size>24)visited.delete(visited.keys().next().value)
}
function forget(){visited.clear();pinned.clear();S.libraryQuery='';S.libraryGroup='all'}
const needs=p=>p.pending||p.summary.blocks?.length||p.summary.unresolved
const check=p=>p.pending?badge('待审 '+p.pending,'blue'):p.summary.blocks?.length?badge('暂缓合稿','bad'):p.summary.unresolved?badge('关系待定位','gold'):p.summary.native?.status==='pass'&&p.summary.checkable?badge('可提交审查','ok'):badge('待复核','gold')
const groups=()=>[
 ['all','全部工程','files',()=>true],
 ['recent','最近打开','history',p=>visited.has(p.id)],
 ['pin','已收藏','star',p=>pinned.has(p.id)],
 ['todo','待处理','review',needs],
 ['shared','共享工程','users',p=>p.shared]
]
const activeGroup=()=>groups().find(([id])=>S.libraryGroup===id)||groups()[0]
function libraryTree(){
 const list=S.projects
 const quick=[...visited.keys()].reverse().map(k=>list.find(p=>p.id===k)).filter(Boolean).slice(0,5)
 return `<div class="ws-side-heading">工作区</div><div class="ws-current">${I('box',23)}<span><b>本机工程库</b><small>${fmt(list.length)} 个可访问工程</small></span></div>
 <div class="ws-group">我的工程 <code>PROJECTS</code></div>
 ${groups().map(([k,label,icon,filter])=>`<button data-do="ws-group" data-group="${k}" class="${activeGroup()[0]===k?'selected':''}">${I(icon,17)}<span>${label}</span><code>${list.filter(filter).length}</code></button>`).join('')}
 ${quick.length?'<div class="ws-group">继续工作 <code>RECENT</code></div>'+quick.map(p=>`<button data-do="nx-resume" ${data('id',p.id)}>${I('box',16)}<span class="ellipsis">${E(p.name)}</span><code>${E(visited.get(p.id).version)}</code></button>`).join(''):''}
 <div class="ws-side-bottom">${I('history',15)}最近打开与收藏仅本次登录可见</div>`
}
function projectRows(){
 const found=S.projects.filter(activeGroup()[3]).filter(p=>match(S.libraryQuery,p.name,p.owner))
 if(S.libraryGroup==='recent')found.sort((a,b)=>visited.get(b.id).at-visited.get(a.id).at)
 return found.map(p=>{
  const s=p.summary,pin=pinned.has(p.id)
  return `<div class="ws-project-row"><button data-do="open" ${data('id',p.id)} class="nx-project">
   <i>${I(s.board?'board':'box',19)}</i><span><b title="${E(p.name)}">${E(p.name)}</b><small>${p.shared?'共享':'本机'}　/　${fmt(s.objects)} 对象 · ${fmt(s.connections)} 连接</small></span>
   <span><b>${version(p.latest)}</b><small>主线</small></span><span class="ws-owner" title="${E(p.owner)}">${E(p.owner||'—')}</span><span>${check(p)}</span><span class="ws-time">${daytime(p.created,true)}</span></button>
   <button class="ws-pin" aria-label="${pin?'取消收藏':'收藏'} ${E(p.name)}" aria-pressed="${pin}" data-do="ws-pin" ${data('id',p.id)}>${I('star',17)}</button></div>`
 }).join('')||empty('没有符合条件的工程','可以更改分组或搜索名称。','','search')
}
function projectCenter(){
 const list=S.projects,admin=S.me.role==='admin'
 const controls=admin?button('catalog','使用样本','files')+button('import','新建或导入工程','plus','major'):button('about','本机检查与权限','shield')
 const title=`<div class="ws-center-title"><h1>工程中心</h1><code>PROJECTS</code><div class="grow"></div>${admin?'<span class="ws-drop-hint">可直接拖入模型或工程包</span>':''}${controls}</div>`
 const project=[...visited.keys()].reverse().map(id=>list.find(v=>v.id===id)).find(Boolean)||list[0]
 const resume=visited.get(project?.id),s=project?.summary
 const follow=list.filter(needs).sort((a,b)=>Number(!!b.summary.blocks?.length)-Number(!!a.summary.blocks?.length))
 const label=resume?'继续上次工作':project?'最近建立的工程':'本机工作区'
 const scope=resume&&(resume.branchName!=='主线'||resume.version!==version(project.latest))?`${E(resume.branchName)} <code>${E(resume.version)}</code><i></i>${I('branches',16)} 主线 <code>${version(project.latest)}</code>`:project?`主线 <code>${version(project.latest)}</code>`:''
 const primary=project?button(resume?'nx-resume':'open',resume?'返回工作位置':'打开工程','go','major',data('id',project.id)):admin?button('import','新建或导入工程','plus','major'):''
 const problem=p=>{
  const t=p.summary.blocks?.[0],rule=p.summary.rules?.find(r=>r.status!=='holds'&&r.label===t)
  return rule?findingTitle(rule):t||(p.pending?p.pending+' 份待审查':'有关系未定位')
 }
 return title+`<section class="nx-hero"><img alt="" src="/spacecraft.svg"><div class="nx-hero-info">
 <div class="nx-kicker"><i></i>${label}</div><h2>${E(project?.name||'开始第一个工程')}</h2>
 ${project?`<p>${I('branches',16)} ${scope}</p>
 ${needs(project)?`<button data-do="nx-open" class="ws-attn" ${data('page',!s.blocks?.length&&project.pending?'reviews':'issues')} ${data('id',project.id)}>${I('warn',16)} 主线 · ${E(problem(project))} ${I('right',14)}</button>`:
 `<p class="ws-summary">主线　${fmt(s.models)} 份模型　·　${fmt(s.objects)} 个对象　·　${fmt(s.connections)} 条关系</p>`}`:
 `<p>${admin?'可直接将 SysML 模型或 NRTS 工程包拖入此窗口。':'请由管理员授予工程访问权。'}</p>`}
 <div class="nx-buttons">${primary}${resume?button('nx-open','打开主线','graph','dark-ghost',data('id',project.id)+' '+data('page','topology')):''}</div>
 </div></section>
 <div class="ws-shelves"><section><header><h2>${activeGroup()[1]}</h2><span>${list.filter(activeGroup()[3]).length}</span><div class="grow"></div>${searchBox('library','按名称或负责人查找工程',S.libraryQuery)}</header>
 <div class="ws-project-columns"><span>工程名称</span><span>当前版本</span><span class="ws-owner">负责人</span><span>检查状态</span><span class="ws-time">建立时间</span></div>
 <div id="nx-projects">${projectRows()}</div></section>
 <aside><header><h2>待处理</h2><span>${follow.length}</span></header>
 ${follow.map(p=>`<button class="nx-attention" data-do="nx-open" ${data('id',p.id)} ${data('page',!p.summary.blocks?.length&&p.pending?'reviews':'issues')}>
 ${I(p.summary.blocks?.length?'warn':'review')}<span><b>${E(p.name)}</b><small>${E(problem(p))}</small></span>${I('right',15)}</button>`).join('')||'<p class="nx-note">主线摘要中没有待审、合稿限制或未定位关系。</p>'}
 </aside></div>`
}
function projectActions(loadDoc,draw){
 return {
  'ws-group':({group})=>{S.libraryGroup=group;S.libraryQuery='';draw(false)},
  'ws-pin':({id})=>{if(pinned.has(id))pinned.delete(id);else pinned.add(id);draw()},
  'nx-open':({id,page})=>page==='issues'?loadDoc(id,null,null,'topology',{openFinding:true}):loadDoc(id,null,null,page),
  'nx-resume':({id})=>{
   const last=visited.get(id)
   return last?loadDoc(id,last.branch,last.rev,last.page,{restore:last.selection}):loadDoc(id)
  }
 }
}

export {projectCenter,projectRows,projectActions,remember,forget,libraryTree}
