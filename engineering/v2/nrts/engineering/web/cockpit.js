import {row,S,E,$,I,api,fmt,button,badge,data,ver,br,opt,roleName,last,initials,daytime,actionName} from './ui.js'
import {bar,state} from './station.js'
import {hierarchy,tree,line,curveStepAfter,linkHorizontal} from './diagram-vendor.js'

const route=linkHorizontal()
const stepPath=line().curve(curveStepAfter)
function revisionLayout(records){
 // prev defines the primary tree. Secondary parents are added after layout.
 // Number order is used only to place siblings, never to infer an edge.
 const by=new Map(records.map(v=>[v.id,{v,children:[]}]))
 const root={children:[]}
 for(const x of by.values())(by.get(x.v.prev)||root).children.push(x)
 const h=hierarchy(root).sort((a,b)=>a.data.v.number-b.data.v.number)
 tree().nodeSize([100,191])(h)
 const nodes=h.descendants().slice(1)
 const origin=nodes.length?Math.min(...nodes.map(n=>n.x)):0
 const points=new Map(nodes.map(n=>[n.data.v.id,{v:n.data.v,x:n.y-191+20,y:n.x-origin+20}]))
 const edges=[]
 for(const p of points.values()){
  for(const [id,other] of [[p.v.prev,false],[p.v.other,true]]){
   const prior=points.get(id)
   if(!prior)continue
   edges.push({other,to:p.v.id,from:id,d:route({source:[prior.x+148,prior.y+34],target:[p.x,p.y+34]})})
  }
 }
 return {points,edges,width:Math.max(180,...[...points.values()].map(p=>p.x+168)),height:Math.max(104,...[...points.values()].map(p=>p.y+88))}
}
function ancestry(records,start){
 const byId=new Map(records.map(t=>[t.id,t])),todo=[start],seen=new Set()
 while(todo.length){
  const id=todo.pop(),v=byId.get(id)
  if(!v||seen.has(id))continue
  seen.add(id)
  if(v.prev)todo.push(v.prev)
  if(v.other)todo.push(v.other)
 }
 return seen
}
function revisionChoice(){
 const st=state(),size=40,ids=ancestry(S.doc.history,S.r)
 const entries=S.ancestors?S.doc.history.filter(v=>ids.has(v.id)):S.doc.history
 const chosen=entries.find(t=>t.id===st.inspection?.revision.id)||entries.find(t=>t.id===S.r)
 const index=Math.floor(Math.max(0,entries.indexOf(chosen))/size)
 const range=entries.slice(index*size,(index+1)*size)
 const detail=chosen?.id===st.inspection?.revision.id&&chosen?.id!==S.r?st.inspection:S.doc
 return {entries,ids,size,index,range,detail}
}
async function inspectRevision(id,draw){
 const d=S.doc,p=S.p,t=d.history.find(v=>v.id===id)
 if(!t)throw new Error('该版本不在当前工程中，请刷新历史。')
 const {revision,proofs}=id===S.r?d:await api('info',{p,b:t.branch,r:id})
 if(S.doc!==d||S.p!==p||S.page!=='history')return
 if(revision.id!==id||revision.project!==p)throw new Error('版本记录与所选节点不一致，已保留原选择。')
 state().inspection={revision,proofs}
 S.branchA='';S.branchB=''
 draw(false)
}
function revisionGraph({size,entries,index,range,detail}){
 const g=revisionLayout(range),v=detail.revision
 if(!v)return ''
 const pager=entries.length>size?`${button('nx-versions','较新','','small',data('batch',index-1)+(index<=0?' disabled':''))}
 <small>${index*size+1}–${index*size+range.length} / ${fmt(entries.length)}</small>
 ${button('nx-versions','较早','','small',data('batch',index+1)+((index+1)*size>=entries.length?' disabled':''))}`:''
 const nodes=[...g.points.values()].map(p=>{
  const t=p.v,title=br(t.branch)
  return `<button class="nx-version ${v.id===t.id?'is-on':''} ${t.branch===S.doc.project.main?'ws-main':''}" data-do="nx-revision" ${data('id',t.id)} aria-pressed="${v.id===t.id}" style="left:${p.x}px;top:${p.y}px" title="${E(title+' · '+t.comment)}">
  <span><b>${E(ver(t.id))}</b>${t.id===S.r?badge('当前','gold'):''}<small>${E(actionName[t.action]||t.action)}</small></span>
  <strong>${E(title)}</strong></button>`
 }).join('')
 const diff=(key,txt)=>key?button('diff-two',txt,'diff','small',data('a',key)+' '+data('b',v.id)):''
 const main=S.doc.branches.find(b=>b.id===S.doc.project.main)
 return `<section class="nx-section ws-tree">${bar('方案历史',pager,badge('主线 '+ver(main.head),'blue')+badge(entries.length+' 个版本'))}
 <div class="nx-gridpaper nx-revisions">
 <div style="width:${g.width}px;height:${g.height}px;position:relative">
 <svg class="nx-roads" width="${g.width}" height="${g.height}" aria-hidden="true">${g.edges.map(e=>`<path class="${e.other?'secondary':''} ${e.to===v.id?'hot':''}" d="${e.d}"/>`).join('')}</svg>${nodes}
 </div></div>
 <div class="nx-rev-foot"><div><b>${E(ver(v.id))}　${E(v.comment)}</b><small>${E(v.actor)}　·　${daytime(v.stamp,true)}${v.prev?'　·　来源 '+E(ver(v.prev)):''}${v.other?' / '+E(ver(v.other)):''}</small></div>
 ${diff(v.prev,'与上一版比较')}${diff(v.other,'与第二来源比较')}${v.id!==S.r?button('checkout','打开此版','history','small',data('r',v.id)):''}</div>
 ${g.edges.some(e=>e.other)||pager?`<div class="nx-legend">实线为上一版，虚线为第二来源。仅绘制当前范围内的连线。</div>`:''}</section>`
}
function stateWaveform(parts,step,events){
 const states=[...new Set(parts)],pitch=parts.length<=4?128:parts.length<=8?86:64,label=140
 const height=42+states.length*42,width=label+parts.length*pitch+10
 const pos=i=>label+i*pitch
 const bands=states.map((key,index)=>{
  const y=index*42+47
  const coords=parts.map((k,i)=>[pos(i),k===key?y:y+20])
  coords.push([pos(parts.length),coords.at(-1)[1]])
  const title=last(key),short=title.length<=15?title:title.slice(0,14)+'…'
  return `<g class="${parts[step]===key?'is-on':''}">
   <title>${E(key)}</title><text x="13" y="${y+13}">${E(short)}</text>
   <path d="${stepPath(coords)}"/></g>`
 }).join('')
 const ticks=parts.map((k,i)=>`<line x1="${pos(i)}" x2="${pos(i)}" y1="0" y2="${height}"/>`).join('')
 const buttons=parts.map((key,i)=>{
  const name=i?last(events[i-1]?.event)||'自发':'初态'
  return `<button data-do="motion-step" class="nx-tick ${step===i?'is-on':''}" data-index="${i}" style="left:${pos(i)}px;width:${pitch}px" aria-pressed="${step===i}" title="${E(name+' · '+key)}">第 ${i} 步</button>`
 }).join('')
 return `<section class="nx-section">${bar('状态占用','',badge('离散步序'))}
 <div class="nx-waves"><div style="width:${width}px;position:relative">
 <svg width="${width}" height="${height}" role="img" aria-label="每个状态按回放步号绘制的占用轨迹"><rect x="${pos(step)}" width="${pitch}" height="${height}" fill="#fff1b9"/>${ticks}${bands}</svg>
 ${buttons}</div></div>
 <div class="nx-legend">高位表示当前状态。横轴为实际迁移步号，未提供物理时间。</div></section>`
}
// Keep the selected project fixed while comparing people. A grant for a
// different project must never light up the actions for this project.
function permissionView(person,project){
 const admin=person.role==='admin',engineer=person.role==='engineer',review=person.role==='reviewer'
 const wildcard=admin||person.projects.includes('*'),full=admin||person.areas.includes('*')
 const read=!!project&&(wildcard||person.projects.includes(project.id))
 const access=read&&person.enabled&&!person.locked_until,assigned=full||person.areas.length>0
 const edit=admin||engineer&&assigned
 const reachable=[
  ['读取完整模型',true],['导出工程原件',admin||engineer||review],['编辑独立方案',edit,true],
  ['提交合稿申请',edit,true],['独立复验与审批',admin||review&&assigned,true],['固定基线',admin||review&&full]
 ].map(([title,yes,scoped])=>({title,active:access&&yes,partial:access&&yes&&!!scoped&&!full}))
 return {wildcard,full,read,access,reachable}
}
function memberGraph(){
 const m=S.members,st=state()
 if(!m.users.length)return ''
 const selected=m.users.find(v=>v.user===st.member)||m.users.find(v=>v.role==='engineer')||m.users[0]
 const project=m.projects.find(p=>p.id===(st.scopeProject||S.p))||m.projects[0]
 const {wildcard,full,read,access,reachable}=permissionView(selected,project)
 const visible=full?'全部区域':selected.areas.join('、')||'未授权'
 const availability=!selected.enabled?'账号已停用':selected.locked_until?'账号已暂锁':'账号启用'
 const node=(title,body,note='')=>`<div class="nx-scope"><span>${E(title)}</span><strong>${body}</strong>${note?`<small>${E(note)}</small>`:''}</div>`
 const join=`<svg class="nx-bridge" viewBox="0 0 60 32" preserveAspectRatio="none" aria-hidden="true"><path d="${route({source:[0,16],target:[60,16]})}"/></svg>`
 const edit=selected.user===S.me.user?badge('本人'):button('member','编辑授权','edit','small major',data('user',selected.user))
 const role=selected.role,roleText=E(roleName[role]),area=role==='reader'?'仅可读取':!read?'此工程未授权':visible
 const roster=m.users.map(u=>`<button type="button" data-do="nx-person" ${data('user',u.user)} aria-pressed="${selected.user===u.user}">
 <span>${E(initials(u.user))}</span><div><b>${E(u.user)}</b><small>${E(roleName[u.role])}</small></div>${I('right',13)}</button>`).join('')
 const pick=`<select id="nx-member" aria-label="选择成员">${m.users.map(u=>opt(u.user,u.user,selected.user)).join('')}</select>`
 const info={admin:'可管理成员和工程。提交者和本次变更的修改人都不能批准自己的方案。',engineer:'可以在授权区域内编辑并提交。涉及多个区域时，所有改动都要在授权范围内。',reviewer:'只可审查其他成员的变更，固定基线需要整个工程的审查权限。',reader:'可阅读已授权工程的全部模型、版本和审查依据。无法编辑、导出或审批。'}
 const keys=reachable.filter(x=>x.active)
 const grants=wildcard?'全部工程':selected.projects.map(q=>m.projects.find(t=>t.id===q)?.name||({'rainlily-drc':'规则与电路试验','device-design':'器件设计'})[q]||q).join('、')||'无'
 return `<div class="nx-work ws-grants">
 <div class="nx-stack"><section class="nx-section">${bar('成员与工程授权关系',pick,badge(m.users.length+' 位成员'))}
 <div class="nx-gridpaper nx-roles"><div class="nx-scope-flow ${access?'':'off'}">
 <div class="ws-roster">${roster}</div>
 ${join}${node('授权角色',roleText,role==='engineer'?'在授权区域操作':role==='reviewer'?'不得自审':'')}
 ${join}<div class="nx-stack">
 ${node('当前核对的工程',project?`<select aria-label="选择要核对的工程" id="nx-grant-project">${m.projects.map(p=>opt(p.id,p.name,project.id)).join('')}</select>`:'暂无工程',read?wildcard?'全部工程':'指定工程已授权':'没有读取授权')}
 ${node(role==='reviewer'?'审查区域':role==='engineer'?'编辑区域':'操作区域',E(area))}
 </div>${join}<div class="nx-scope-end">${reachable.map(x=>`<div class="${x.active?'enabled':''}">${I(x.active?'check':'lock',16)}<span>${E(x.title)}</span>${badge(!x.active?'不可用':x.partial?'限定区域':'已授权',x.active?'ok':'')}</div>`).join('')}</div>
 </div></div>
 <div class="nx-legend">${badge(keys.length+' 项可用',keys.length?'ok':'')}　区域限定编辑和审查。获得读取权限后可见该工程的完整模型。</div></section>
 </div>
 <aside class="nx-side nx-section">${bar('授权详情',edit)}
 <section><div class="line"><h2>${E(selected.user)}</h2>${badge(availability,selected.enabled&&!selected.locked_until?'ok':'gold')}</div>
 <div>${row('角色',roleText)}${row('工程范围',E(grants))}${row('当前工程',E(project?.name||'暂无工程'))}${row('生效区域',E(access?area:'无'))}</div></section>
 <section><h3>操作限制</h3><p>${E(access?info[role]:read?availability+'，当前无法执行操作。':'此成员没有当前工程的读取权限。')}</p>
 <p>编辑和审批还需核对具体版本、方案状态与操作对象。</p>
 <p>修改授权将使相关账号的旧会话失效。</p></section></aside></div>`
}
function cockpitActions(draw){
 return {
  'nx-person':({user})=>{state().member=user;draw();$('.ws-roster button[aria-pressed="true"]')?.focus({preventScroll:true})},
  'nx-revision':({id})=>inspectRevision(id,draw),
  'nx-versions':({batch})=>{
    const {entries,size}=revisionChoice()
    return inspectRevision(entries[Number(batch)*size]?.id,draw)
  }
 }
}
let rosterObserver
export function clearCockpit(){
 rosterObserver?.disconnect()
 rosterObserver=null
}
function bindCockpit(draw){
 clearCockpit()
 const select=$('#nx-member'),p=$('#nx-grant-project')
 if(select)select.onchange=()=>{state().member=select.value;draw();$('#nx-member')?.focus({preventScroll:true})}
 if(p)p.onchange=()=>{state().scopeProject=p.value;draw();$('#nx-grant-project')?.focus({preventScroll:true})}
 const picked=$('.ws-roster button[aria-pressed="true"]')
 if(picked){
  const roster=picked.parentNode,svg=roster.nextElementSibling,path=svg.querySelector('path')
  roster.scrollTop=picked.offsetTop-(roster.clientHeight-picked.offsetHeight)/2
  roster.scrollLeft=picked.offsetLeft-(roster.clientWidth-picked.offsetWidth)/2
  const align=()=>{
   const horizontal=getComputedStyle(roster.parentNode).flexDirection!=='column'
   if(!horizontal){
    svg.removeAttribute('style');svg.setAttribute('viewBox','0 0 60 32')
    path.setAttribute('d','M0 16H60')
    return
   }
   const mid=roster.clientHeight/2,offset=picked.offsetTop+picked.offsetHeight/2-roster.scrollTop
   const from=Math.min(mid*2-1,Math.max(1,offset))
   svg.style.height=roster.clientHeight+'px'
   svg.setAttribute('viewBox','0 0 60 '+roster.clientHeight)
   path.setAttribute('d',route({source:[0,from],target:[60,mid]}))
  }
  align()
  roster.onscroll=align
  rosterObserver=new ResizeObserver(align)
  rosterObserver.observe(roster)
 }
 for(const el of document.querySelectorAll('.nx-version.is-on,.nx-tick.is-on,.motion-state.current')){
  const parent=el.closest('.nx-waves,.nx-revisions,.motion-strip')
  if(!parent)continue
  const margin=parent.clientWidth/2
  parent.scrollLeft=Math.max(0,el.offsetLeft-margin+el.offsetWidth/2)
  if(parent.classList.contains('nx-revisions'))parent.scrollTop=Math.max(0,el.offsetTop-(parent.clientHeight-el.offsetHeight)/2)
 }
}

export {permissionView,revisionLayout,ancestry,revisionChoice,revisionGraph,stateWaveform,memberGraph,cockpitActions,bindCockpit}
