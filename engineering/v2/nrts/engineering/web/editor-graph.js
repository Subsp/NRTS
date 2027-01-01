import {objectAt} from './editor-state.js'
import {S,$,api,current,writable,can,work,button,openDialog,hint,alertBar,showError} from './ui.js'
import {editForm,editRequest,relatedForm} from './model-form.js'

const titles={'#interconnection':'互连图','#tree':'结构树','#mixed':'综合关系图','#action':'动作流','#case':'用例图','#state':'状态图','#table':'元素表','#matrix':'关系矩阵','#sequence':'时序图'}
function choices(views){
 const named=(views.views||[]).filter(x=>x.supported).map(v=>({value:v.name,label:v.name+' · '+(titles['#'+v.kind]||v.kind),supported:true}))
 return [...named,...Object.keys(titles).filter(v=>views.pseudoViews?.includes(v)).map(value=>({value,label:titles[value],supported:true}))]
}
function projectGraph(doc,hidden){
 const {graph:g,placement:p}=doc
 // Only apply a saved route to its own edge index in the frozen model.
 const blocked=new Set(hidden)
 const nodes=g.nodes.filter(n=>{
  if(blocked.has(n.parent))blocked.add(n.id)
  return !blocked.has(n.id)
 }).map(n=>({...n,...(p&&Object.hasOwn(p.nodes,n.id)?p.nodes[n.id]:{})}))
 const edges=g.edges.map((e,i)=>{
  const link={...e}
  delete link.trace
  if(p&&Object.hasOwn(p.edges,i))link.route=p.edges[i]
  return link
 }).filter(e=>!blocked.has(e.from)&&!blocked.has(e.to))
 return {...g,stated:g.view?g.stated:'',nodes,edges}
}
export function diagram(frame,host){
 let ready=false,doc=null,drawn=0,style='theme',moving=false,stale=false,selected='',items=[],hidden=new Set(),changing=false
 const post=data=>frame.contentWindow?.postMessage(data,location.origin)
 const sendFocus=id=>{
  post({type:'highlight',id})
  if(id&&!id.startsWith('row:'))post({type:'nrtsFocus',id,ifOutside:true})
 }
 const indicate=()=>{
  const back=$('#ide-hidden')
  back.hidden=!hidden.size
  if(hidden.size)back.textContent='恢复 '+hidden.size+' 项'
 }
 function issue(fresh=false){
  if(!doc||!ready)return
  post({type:'views',views:choices(doc.views),selected:doc.view})
  post({type:'render',result:projectGraph(doc,hidden),selected:doc.view,style,routing:'model',related:true,
   hideRelations:[],drawn:++drawn,canEdit:writable()&&!doc.bound&&!host.dirty(),bound:doc.bound,fresh,embedded:true})
  if(selected)sendFocus(selected)
  indicate()
 }
 function pending(value){
  changing=value
  frame.closest('.ide-diagram').classList.toggle('changing',value)
 }
 function outdated(note=''){
  stale=!!note
  pending(false)
  frame.closest('.ide-diagram').classList.toggle('stale',stale)
  $('#ide-stale').hidden=!stale;$('#ide-stale').textContent=note
 }
 function show(d){
  const fresh=d.view!==doc?.view||d.file!==doc?.file
  if(fresh||!d.stamp||d.stamp!==doc?.stamp)hidden.clear()
  doc=d
  items=[...d.graph.nodes,...(d.graph.rows||[]).map((row,i)=>({...row,id:'row:'+i}))]
  selected=''
  outdated()
  issue(fresh)
 }
 function follow(p){
  if(!doc||stale||changing)return
  const obj=objectAt(items,doc.file,p),id=obj?.id||''
  if(id===selected)return
  selected=id
  sendFocus(selected)
  host.target(obj)
 }
 async function reveal(id){
  const n=items.find(v=>v.id===id)
  if(!n)return
  selected=id;sendFocus(id);host.target(n)
  const o=n.origin
  if(o?.file&&o.range)await host.reveal(o.file,o.selectionRange||o.range)
  else alertBar('此图元未提供可定位的工程声明。')
 }
 async function arrange(m){
  if(moving||host.dirty()||!doc?.stamp||hidden.size||changing||stale){
   post({type:'revert',message:hidden.size?'请先恢复隐藏图元，再保存排版。':'请先核对当前版本，再调整布局。'})
   return
  }
  const old=doc
  moving=true
  try{
   const placement=await api('arrange',{...current(),stamp:old.stamp,seq:old.placement.seq,nodes:m.nodes||[],edges:m.edges||[],reset:!!m.reset})
   if(doc===old&&frame.isConnected){old.placement=placement;issue(!!m.reset)}
  }catch(e){post({type:'revert',message:e.message});throw e}
  finally{moving=false}
 }
 function edit(op){
  if(doc.bound)return openDialog('配对电路',hint('请使用板级接线预演，同步修改原件和模型。'),button('page','打开板级接线','board','major','data-page="board"'))
  if(!writable()){
   if(can('branch'))return openDialog('当前版本只读',hint('从当前版本新建独立方案后即可编辑。'),button('fork','新建方案','branches','major'))
   return alertBar('当前账号或版本只读。')
  }
  if(host.dirty()||!doc.stamp)return alertBar('请先预览并保存源码草稿，再开始图形修改。',true)
  editForm(op,doc,new Map(doc.graph.nodes.map(n=>[n.id,n])))
  $('#modal [data-do="top-preview"]').dataset.do='ide-diagram'
 }
 async function related(id){
  if(!doc.stamp)return alertBar('请先保存当前草稿后查询关联对象。')
  const old=doc
  const answer=await api('diagramRelated',{...current(),stamp:doc.stamp,id})
  if(doc!==old||!frame.isConnected)return
  relatedForm(answer,new Map(doc.graph.nodes.map(n=>[n.fqn,n])))
  for(const el of document.querySelectorAll('#modal [data-do="top-here"]')){
   el.dataset.do='ide-here'
  }
 }
 function message(e){
  if(e.source!==frame.contentWindow||e.origin!==location.origin||!e.data?.nrtsPanel)return
  const m=e.data.payload
  if(!m||m.drawn!=null&&m.drawn!==drawn)return
  if(m.type==='ready'){ready=true;issue(true);return}
  if(m.type==='style'){style=m.style;return}
  if(m.type==='failed'){outdated(String(m.message||'图面载入失败').slice(0,180));return}
  if(m.type==='pick'&&doc&&!S.busy){host.pick(m.view);return}
  if(!doc||stale||changing||S.busy){
   if(['place','reparent'].includes(m.type))post({type:'revert'})
   return
  }
  try{
   if(m.type==='reveal')reveal(m.id).catch(showError)
   if(m.type==='revealRow')reveal('row:'+m.row).catch(showError)
   if(m.type==='place')arrange(m).catch(showError)
   if(m.type==='edit')edit(m.action)
   if(m.type==='related')work('读取关联对象',()=>related(m.id))
   if(m.type==='hide'){hidden.add(m.id);issue()}
   if(m.type==='reparent'){post({type:'revert'});edit({kind:'move',id:m.id,owner:m.owner})}
  }catch(e){showError(e)}
 }
 window.addEventListener('message',message)
 return {show,pending,outdated,follow,reveal,
  restore(){hidden.clear();issue()},
  reset(){doc=null;items=[];selected='';hidden.clear();indicate();outdated();pending(true)},
  request(){
   if(!doc?.stamp||host.dirty()||stale||changing)throw Error('请先核对当前图面和草稿。')
   return {stamp:doc.stamp,operations:[editRequest()]}
  },
  dispose(){window.removeEventListener('message',message)}
 }
}
