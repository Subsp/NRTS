import {S,E,I,$,$$,api,current,writable,can,head,isMain,button,data,closeDialog,ver,alertBar,showError} from './ui.js'
import * as Chat from './assistant.js'
import {layout} from './editor-split.js'
import {diagram} from './editor-graph.js'

let active=null
const positions=new Map()
const part=name=>name.split('/').at(-1)
const atLine=(line,column=0)=>({start:{line,character:column},end:{line,character:column}})
const tool=(id,label,icon)=>`<button type="button" data-ide="${id}" title="${E(label)}" aria-label="${E(label)}">${I(icon,16)}</button>`
const pane=(name,title,icon)=>`<button data-pane="${name}" title="${title}" aria-label="${title}">${I(icon,17)}</button>`
function names(){
 return Object.keys(S.doc.revision.files).filter(f=>/\.(?:sysml|kerml)$/i.test(f)).sort((a,b)=>
  Number(/\.sysml$/i.test(b))-Number(/\.sysml$/i.test(a))||a.localeCompare(b))
}
function paired(file){
 const board=Object.keys(S.doc.revision.files).filter(k=>/\.epro2$/i.test(k))
 return board.length===1&&part(file).toLowerCase()==='d00.sysml'&&names().filter(n=>part(n).toLowerCase()==='d00.sysml').length===1
}
function permission(file){
 if(paired(file))return '已配对的电路模型，请从板级接线预演修改'
 if(!head())return '历史版本只读'
 if(!can('edit'))return '此账号只读'
 if(isMain())return '主线只读，新建独立方案后编辑'
 if(!writable())return '当前方案已封存'
 if(!S.me.areas.includes('*'))return '整份源码需要全区域编辑权限，可在系统拓扑中修改获授权的对象'
 return ''
}
export function toolbar(){
 return `<div id="ide-tools" aria-label="工作台布局">${pane('explorer','资源管理器','sideLeft')}${pane('source','源码','code')}${pane('diagram','拓扑图','graph')}${pane('ai','工程助手','sideRight')}${tool('reset','恢复默认栏宽','restore')}</div>`
}
export function content(){
 return `<div id="ide-split" aria-label="SysML 工作台"></div>
 <section id="ide-code" class="ide-group" aria-label="源码">
 <header class="ide-head"><div id="ide-tabs"></div>${tool('search','查找（Ctrl / ⌘ + F）','search')}${tool('wrap','自动换行','wrap')}
 ${tool('close-source','收起源码','close')}</header>
 <div id="ide-path"><span class="ellipsis" id="ide-name"></span><span class="grow"></span>
 <div id="ide-action"></div></div>
 <div class="ide-frame"><iframe id="ide-text" title="Monaco · SysML 源码"></iframe><div class="ide-wait">载入源码…</div></div>
 <section id="ide-problems" hidden></section>
 </section>
 <section id="ide-graph" class="ide-group ide-diagram" aria-label="OpenSysML 拓扑">
 <header class="ide-head"><strong>${I('graph',16)}<span class="ellipsis" id="ide-graph-name">Diagram</span></strong>
 <button data-ide="restore" id="ide-hidden" hidden></button><div class="grow"></div>
 <button data-do="page" data-page="topology" title="在系统拓扑中检查连接和参数" aria-label="打开系统拓扑">${I('xlink',15)}</button>
 ${tool('close-diagram','收起拓扑图','close')}</header>
 <div class="ide-frame"><iframe id="ide-canvas" title="OpenSysML · Diagram"></iframe>
 <div id="ide-stale" role="status" hidden></div><div id="ide-rendering" aria-live="polite">正在解析模型…</div></div>
 </section>
 <aside id="ide-ai" class="ide-group" aria-label="NRTS 工程助手">${Chat.sidebar()}</aside>`
}
export function status(){
 return `<button id="ide-counter" data-ide="problems" title="查看 OpenSysML 诊断"></button>
 <span class="grow"></span><span id="ide-position"></span><span class="ide-encoding">UTF-8</span>
 <span id="ide-language"></span>`
}
export function refreshChat(){
 if(!active||S.page!=='editor')return
 $('#ide-ai').innerHTML=Chat.sidebar()
 Chat.bind(refreshChat)
 active.refreshContext()
}
export function dispose(clear=false){
 active?.dispose(clear);active=null
 if(clear)positions.clear()
}
export function unsaved(){return !!active?.dirty()}
export function confirmLeave(){
 if($('#ide-progress:not([hidden])')){
  alertBar('助手正在处理本轮问题。请先停止或等候本轮结束。',true)
  return false
 }
 return !unsaved()||confirm('当前源码还有未保存的修改。要放弃这些修改并离开吗？')
}
export function enterAt(file,line){
 positions.set(S.p,{file,line:Math.max(0,Number(line||1)-1),column:0})
}
export function actions(preview){
 return {
  'ide-save':()=>{
   if(!active?.dirty())throw Error('没有待保存的源码修改。')
   if($('#ide-progress:not([hidden])'))throw Error('请先停止助手或等候本轮结束。')
   return preview('source',active.draft(),{kind:'editor'})
  },
  'ide-diagram':()=>preview('diagram',active.graph.request(),{kind:'editor'}),
  'ide-here':({id})=>{closeDialog();return active.graph.reveal(id)}
 }
}
export function direct(el){
 if(!active||S.page!=='editor')return false
 const item=el.closest('[data-ide],[data-pane]')
 if(!item||item.disabled)return false
 const {ide,pane}=item.dataset
 if(pane)active.split.toggle(pane)
 else active.click(ide,item).catch(showError)
 return true
}
export function showGroup(){
 if(!active)return
 if(!active.split.visible('source'))active.split.toggle('source',true)
 if(!active.split.visible('diagram')&&$('#ide-split').clientWidth>=532)active.split.toggle('diagram',true)
}
export function follow(file,line){return active.open(file,atLine(Math.max(Number(line||1)-1,0)))}
export function mount(){
 const ctx=current(),files=names(),last=positions.get(ctx.p)
 const source=$('#ide-text'),canvas=$('#ide-canvas'),root=$('#ide-split')
 const split=layout(root,[$('#rail'),$('#ide-code'),$('#ide-graph'),$('#ide-ai')],S.me.user)
 let apiEditor,origin=null,value='',base='',file='',target=null,wrap=false,view='',seq=0,epoch=0,timer=null,token=''
 let diagnostics=[],ready=false,closed=false,loading=false,marked='',lastSync=0,cancelLoad
 const live=()=>!closed&&ctx.p===S.p&&ctx.b===S.b&&ctx.r===S.r&&S.page==='editor'&&root.isConnected
 const dirty=()=>!!origin&&value!==base
 const reason=()=>permission(file)
 const codes=()=>$('#ide-problems')
 const openWait=()=>$('.ide-wait',source.parentElement)
 const graph=diagram(canvas,{dirty,pick:v=>{view=v;check()},target:obj=>{target=obj;refreshContext()},reveal:open})
 const retire=()=>{
  if(token&&S.me)api('editor',{...ctx,tab:token,action:'close'}).catch(()=>{})
  token=''
 }
 function remember(){
  if(!origin||!apiEditor)return
  positions.set(ctx.p,{file,view,...apiEditor.position()})
 }
 function refreshContext(){
  const focus=$('#ide-focus')
  if(!focus)return
  const key=target?.fqn
  const path=$('#ide-name')
  if(path&&file){
   const text=key||file
   path.innerHTML=I(key?'box':'source',14)+'<span class="ellipsis" title="'+E(text)+'">'+E(text.split('::').join(' › '))+'</span>'
  }
  focus.hidden=!key||S.talkFocus===key||dirty()||!can('export')||!head()
  if(!focus.hidden){
   focus.title='将 '+key+' 设为助手关注对象'
   focus.innerHTML=I('plus',14)+'<span class="ellipsis">关注 '+E(key.split('::').at(-1))+'</span>'
  }
  $('#ide-unsent').hidden=!dirty()
 }
 function update(){
  const read=reason(),changed=dirty()
  const flag=read?`<span class="ide-ro" title="${E(read)}">${I('lock',13)}${!head()?'历史只读':isMain()?'主线只读':'只读'}</span>`:''
  $('#ide-action').innerHTML=flag+(read?(paired(file)?button('page','板级接线','board','',data('page','board')):
   can('branch')&&S.me.areas.includes('*')&&(isMain()||!head()||!writable())?button('fork','新建方案','branches'):''):
   (changed?tool('discard','还原到当前已保存版本','restore'):'')+
   button('ide-save',changed?'预览保存':'已保存',changed?'review':'check',changed?'major':'',changed?'title="预览变更（Ctrl / ⌘ + S）"':'disabled'))
  $('#ide-code').classList.toggle('is-dirty',changed)
  document.title=(changed?'● ':'')+part(file)+' · '+S.doc.project.name+' · NRTS'
  refreshContext()
 }
 function showProblems(list){
  diagnostics=list
  const n=list.filter(d=>d.severity===1).length,w=list.filter(d=>d.severity===2).length
  const b=$('#ide-counter')
  b.innerHTML=I('errorCircle',14)+' '+n+' '+I('warn',14)+' '+w
  b.classList.toggle('bad',n>0)
  b.setAttribute('aria-label','问题，'+n+' 个错误，'+w+' 个警告')
  codes().innerHTML=`<header><b>问题</b><span>OpenSysML · ${list.length}</span><div class="grow"></div>${tool('problems','收起问题','close')}</header>`+
   (list.length?list.slice(0,150).map((d,i)=>`<button data-ide="issue" data-index="${i}" title="${E(d.message)}">${I(d.severity===1?'errorCircle':'warn',14)}<code>${d.range.start.line+1}:${d.range.start.character+1}</code><span>${E(d.message)}</span></button>`).join(''):'<p>当前文件没有语言服务报告的问题。</p>')
  apiEditor?.mark(list)
 }
 const payload=()=>({...ctx,tab:token,file,seq,...(dirty()?{text:value,sha:origin.sha}:{})})
 async function query(action,extras){
  if(!live()||loading||!origin)return
  const rev=seq,tab=token
  const result=await api('editor',{...payload(),action,...extras})
  if(live()&&tab===token&&rev===seq&&!result.stale)return result.value
 }
 function problem(err){
  if(live())alertBar(err.message||'语言服务暂不可用。',true)
 }
 async function check(){
  clearTimeout(timer)
  if(!live()||!origin)return
  const id=++lastSync,rev=seq
  const valid=()=>live()&&lastSync===id&&rev===seq
  const waiting=$('#ide-rendering')
  graph.pending(true)
  waiting.hidden=false
  waiting.textContent=dirty()?'更新草稿图面…':'正在解析模型…'
  try{
   const result=await api('editor',{...payload(),action:'sync',view})
   if(!valid()||result.stale)return
   showProblems(result.diagnostics)
   const named=(result.views.views||[]).filter(v=>v.supported)
   if(!view||!view.startsWith('#')&&!named.some(v=>v.name===view)){
    view=named.find(v=>v.kind==='interconnection')?.name||named[0]?.name||'#interconnection'
   }
   if(dirty()&&!result.graph){
    graph.outdated('草稿有错误，图面保留上次结果。点击底部问题定位。')
    return
   }
   let d
   if(result.graph){
    view=result.view
    d={view,file,views:result.views,graph:result.graph,bound:false}
   }else{
    d=await api('diagram',{...ctx,file,view})
    if(!valid())return
    if(view==='#interconnection'&&!d.graph.nodes.length&&!d.graph.rows?.length&&!last?.view){
     const fallback=await api('diagram',{...ctx,file,view:'#tree'})
     if(!valid())return
     if(fallback.graph.nodes.length){d=fallback;view='#tree'}
    }
   }
   if(!valid())return
   graph.show(d)
   graph.follow(apiEditor.position())
   marked=''
  }catch(err){
   if(valid()){
    marked=err.message
    graph.outdated('图面未更新 · '+marked)
    waiting.hidden=false
   }
  }finally{
   if(valid()){
    waiting.hidden=!marked
    if(marked)waiting.innerHTML='<button data-ide="retry">重试</button>'
   }
  }
 }
 function change(text){
  if(loading||!live())return
  const before=dirty()
  value=text;seq++;marked=''
  if(before!==dirty())update()
  graph.pending(true)
  clearTimeout(timer)
  timer=setTimeout(check,260)
 }
 function cursor(pos){
  if(!live()||!origin)return
  $('#ide-position').textContent='行 '+(pos.line+1)+'，列 '+(pos.column+1)
  graph.follow(pos)
 }
 function save(){
  if(!live()||$('#modal').open)return
  if(reason()){alertBar(reason());return}
  if(!dirty()){alertBar('当前文件已保存。');return}
  $('#ide-action [data-do=ide-save]')?.click()
 }
 function tabs(){
  const open=$('#ide-tabs')
  open.innerHTML=files.map(n=>`<button data-ide="file" ${data('file',n)} aria-current="${n===file?'page':'false'}" title="${E(n)}">${I('code',15)}<span class="ellipsis">${E(part(n))}</span><i></i></button>`).join('')
  open.querySelector('[aria-current=page]')?.scrollIntoView({block:'nearest',inline:'nearest'})
  $('#ide-name').innerHTML=I('source',14)+'<span class="ellipsis" title="'+E(file)+'">'+E(file)+'</span>'
  $('#ide-graph-name').textContent='Diagram · '+part(file)
  $('#ide-language').textContent=/\.kerml$/i.test(file)?'KerML':'SysML v2'
  for(const b of $$('#rail [data-file]'))b.classList.toggle('selected',b.dataset.file===file)
 }
 async function open(name,range){
  if(!live()||!files.includes(name))return
  if(!ready){cancelLoad={name,range};return}
  if(name===file&&origin){
   closeDialog()
   if(!split.visible('source'))split.toggle('source',true)
   if(range)apiEditor.reveal(range,true)
   return
  }
  if(origin&&!confirmLeave())return
  const id=++epoch
  const wait=openWait()
  wait.hidden=false;wait.textContent='载入源码…'
  closeDialog()
  try{
   const x=await api('source',{...ctx,name})
   if(!live()||id!==epoch)return
   loading=true
   clearTimeout(timer);lastSync++
   graph.reset();retire()
   file=name;origin=x;target=null;seq=0;marked=''
   token=crypto.randomUUID()
   view=file===last?.file?last.view||'':''
   value=base=apiEditor.open(x,!reason())
   loading=false
   tabs();update();showProblems([]);codes().hidden=true
   wait.hidden=true
   const location=range||(last?.file===file?atLine(last.line,last.column):null)
   if(location)apiEditor.reveal(location,!!range)
   cursor(apiEditor.position())
   if(range&&!split.visible('source'))split.toggle('source',true)
   await check()
  }catch(err){
   if(!live()||id!==epoch)return
   loading=false
   wait.hidden=!!origin
   wait.textContent='未能加载源码 · '+err.message
   problem(err)
  }
 }
 async function click(id,item){
  if(id==='reset')return split.reset()
  if(id.startsWith('close-'))return split.toggle(id.slice(6))
  if(id==='file')return open(item.dataset.file)
  if(!origin)return
  if(id==='retry')return check()
  if(id==='restore')return graph.restore()
  if(id==='search')return apiEditor.find()
  if(id==='wrap'){
   wrap=!wrap;apiEditor.wrap(wrap);item.setAttribute('aria-pressed',String(wrap))
  }
  if(id==='discard'&&dirty()&&confirm('放弃此文件的未保存修改，恢复到 '+ver(S.r)+' 吗？'))apiEditor.reset(base)
  if(id==='problems'){
   if(!split.visible('source'))split.toggle('source',true)
   codes().hidden=!codes().hidden
  }
  if(id==='issue'){
   apiEditor.reveal(diagnostics[Number(item.dataset.index)].range,true)
   apiEditor.focus()
  }
  if(id==='focus'&&target?.fqn&&!dirty()){
   if(S.talks?.length&&!confirm('更改关注对象会开始新对话，继续吗？'))return
   S.talkFocus=target.fqn;S.talks=[];refreshChat();$('#question').focus()
  }
 }
 function dispose(clear){
  closed=true;clearTimeout(timer);remember();if(!clear)retire()
  graph.dispose();apiEditor?.dispose();split.dispose()
 }
 active={open,dirty,split,click,dispose,graph,refreshContext,draft:()=>({name:file,sha:origin.sha,text:value})}
 Chat.bind(refreshChat)
 source.addEventListener('load',()=>{
  if(!live())return
  if(!source.contentWindow.installSourceEditor){
   openWait().textContent='Monaco 未能载入。请检查离线编辑器资源。'
   return
  }
  apiEditor=source.contentWindow.installSourceEditor({open:(f,l)=>open(f,atLine(l-1)),cursor,change,query,save,problem,reason,toggle:split.toggle})
  ready=true
  const start=cancelLoad?.name||(files.includes(last?.file)?last.file:files[0])
  if(start)open(start,cancelLoad?.range)
  else openWait().textContent='工程没有 SysML 或 KerML 模型。'
 },{once:true})
 canvas.src='/panel.html'
 source.src='/source-pane.html'
}
window.addEventListener('beforeunload',e=>{if(unsaved()){e.preventDefault();e.returnValue=''}})
