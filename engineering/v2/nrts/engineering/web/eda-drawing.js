// Schematic and PCB are ordinary document tabs. Each owns one drawing,
// one selection and one viewport. Only the current document is mounted.
import {S,$,$$,I,E,ver,work,showError,alertBar} from './ui.js'
import {state,canChange} from './station.js'
import * as Chat from './assistant.js'
import {artwork,bindCanvas,decode,newView,objectId,parametersFor} from './eda-artwork.js'
import {explorer,toolbar,selected,properties,dockTabs,items,leftContents,lower,edits,modelRows,tool,command,canAsk,refName,titleOf} from './eda-inspector.js'
import {parameters,chooseNumber} from './eda-dock.js'
import {mountSplit} from './eda-split.js'

let live=null
const drawingKind=()=>S.page==='layout'?'board':S.page==='schematic'?'schematic':''
export const active=()=>!!(S.doc&&drawingKind()&&state().drawings?.has(drawingKind()))
const drawing=()=>state().drawings.get(drawingKind())
export function bookmark(){
 if(!live)return null
 const drawings=new Map(state().drawingRestore)
 for(const [view,figure] of state().drawings){
  const d=figure.document
  if(!d)continue
  const edits=S.doc.index.parameters.filter(p=>d.drafts.has(p.key))
   .map(p=>({key:p.key,owner:p.owner,base:String(p.value),value:d.drafts.get(p.key)}))
  drawings.set(view,{sha:d.sha,selected:d.selected,left:d.left,highlighted:d.highlighted,
   camera:{...d.camera},open:new Set(d.open),search:d.search,edits,b:S.b,draft:d.draft})
 }
 return {p:S.p,drawings}
}
function restoreEdits(d,prev){
 // Revalidate each draft independently after saving. Never overwrite a
 // committed edit or reassign a draft to a new owner, role or branch.
 if(prev.b!==S.b)return
 d.draft=prev.draft
 for(const {key,owner,base,value} of prev.edits){
  const part=d.index.objects.get(objectId('ref',owner.split('::').at(-1)))
  const row=parametersFor(d.view,part,S.doc.index).find(p=>p.key===key&&p.owner===owner)
  if(row?.editable&&canChange(key)&&String(row.value)===base&&value.trim()!==base)d.drafts.set(key,value)
 }
}
function model(figure){
 if(figure.document)return figure.document
 const d={view:figure.view,sha:figure.sha,name:figure.name,index:decode(figure,S.doc.index),
  left:'tree',selected:'',highlighted:'',search:'',searchOpen:new Map(),open:new Set(),limit:180,right:'properties',bottom:'',
  camera:newView(),drafts:new Map(),draft:'',quote:true,hidden:false}
 const st=state(),prev=st.drawingRestore?.get(d.view)
 if(prev&&prev.sha===d.sha){
  d.left=prev.left;d.camera=prev.camera;d.open=prev.open;d.search=prev.search
  if(d.index.objects.has(prev.selected))d.selected=prev.selected
  if(d.index.objects.has(prev.highlighted))d.highlighted=prev.highlighted
  restoreEdits(d,prev)
 }
 st.drawingRestore?.delete(d.view)
 figure.document=d
 return d
}
const chat=d=>Chat.sidebar({parameters,drawing:d.view,afterTurn:()=>''})
export function content(){
 const figure=drawing(),d=model(figure)
 return `<div id="eda-shell" class="ld-drawing" data-sheet="${d.view}">
 <section id="ep-stage" aria-label="${refName(d)}">
 ${toolbar(d)}
 <div class="ld-desk">${explorer(d)}
  <div class="ld-center">${artwork(figure,d.index)}<section id="ld-bottom" aria-label="底部面板">${lower(d)}</section></div>
 </div></section>
 <aside id="ide-ai" aria-label="属性与工程助手">${dockTabs(d)}
 <section id="ld-properties" aria-label="属性面板">${properties(d)}</section>
 <section id="ld-chat" aria-label="工程助手">${chat(d)}</section></aside>
 <button type="button" class="ep-shade" aria-label="收起右侧面板" data-draw="hide" tabindex="-1"></button></div>`
}
function reference(d){
 const o=selected(d)
 return o&&d.quote&&canAsk()?refName(d)+' · '+titleOf(d,o)+' '+o.name:''
}
export function question(text){
 if(!text.trim()||!live)return text
 const {d}=live,label=reference(d)
 return label?`[${ver(S.r)} · ${d.name} · ${label}，仅引用所选对象名称]\n\n${text}`:text
}
function updateContext(d){
 const label=reference(d)
 $('#ep-context').innerHTML=label?`<div class="ep-tokens"><span><b>${I('pin',13)}${E(label)}</b>${tool('unquote','移除引用','close','','class="ep-icon"')}</span></div>`:''
 $('#talk-consent').checked=false
 const start=$('#ep-start')
 if(start)start.innerHTML=`<div class="ep-intro"><h3>${E(label||d.name)}</h3>
 <p>${label?'问题会附带当前文档名和所选对象名称。':'可在画布上选择对象，再向助手提问。'}</p></div>`
}
function bindChat(d){
 Chat.bind(()=>refreshChat(true))
 const q=$('#question')
 q.value=d.draft
 q.oninput=()=>{d.draft=q.value}
 updateContext(d)
}
export function refreshChat(keepDraft=false){
 if(!live)return
 const {d}=live
 if(!keepDraft)d.draft=''
 $('#ld-chat').innerHTML=chat(d)
 bindChat(d)
}
function setRight(d,tab){
 d.right=tab
 $('#ld-properties').hidden=tab!=='properties'
 $('#ld-chat').hidden=tab!=='ai'
 for(const b of $$('#ld-dock-tabs [data-draw="right"]'))b.setAttribute('aria-pressed',String(b.dataset.key===tab))
 if(tab==='ai'&&S.talks?.length)$('#dialogue-log').scrollTop=$('#dialogue-log').scrollHeight
}
function showLeft(d,show){
 const small=$('#ep-stage').clientWidth<680
 if(small)d.drawer=show
 else d.hidden=!show
 layoutLeft(d)
}
function layoutLeft(d){
 const stage=$('#ep-stage'),small=stage.clientWidth<680
 if(!small)d.drawer=false
 const open=small?!!d.drawer:!d.hidden
 $('#ld-explorer').hidden=!open
 $('#ld-left-toggle').setAttribute('aria-pressed',String(open))
}
function showPending(d){
 const button=$('#ld-pending')
 const dirty=S.doc.index.parameters.filter(p=>d.drafts.has(p.key))
 const next=dirty.find(p=>objectId('ref',p.owner.split('::').at(-1))!==d.selected)||dirty[0]
 button.hidden=!next
 if(!next)return
 const ref=next.owner.split('::').at(-1)
 button.textContent=dirty.length+' 项未提交'
 button.dataset.key=objectId('ref',ref)
 button.title='只预演当前元件。定位到 '+ref+' 的待改参数'
}
function sync(d){
 for(const el of $$('#ld-items [data-entry]'))el.setAttribute('aria-pressed',String(el.dataset.entry===d.selected))
 for(const el of $$('[data-needs-selection]'))el.disabled=!selected(d)
 $('#ld-highlight').disabled=!networkOf(d)
 $('#ld-highlight').setAttribute('aria-pressed',String(!!d.highlighted))
 $('#ld-clear').disabled=!d.highlighted&&!selected(d)
 $('#ld-properties').innerHTML=properties(d)
 live.canvas.highlight()
 showPending(d)
 updateContext(d)
}
function select(id,{center=false,fit=false}={}){
 const {d,split,canvas}=live
 if(busy())return
 if(id&&!d.index.objects.has(id))return
 if(d.selected!==id){
  d.selected=id;d.quote=true
  sync(d)
 }
 if(d.drawer&&(!id||center))showLeft(d,false)
 if(id&&center)canvas.focus(fit)
 if(id&&$('#eda-shell').dataset.mode==='off'&&$('#ep-stage').clientWidth>=824)split.set(true)
}
function chooseLeft(d,tab){
 d.left=tab;d.search='';d.searchOpen.clear();d.limit=180
 $('#ld-left-content').innerHTML=leftContents(d)
 for(const b of $$('#ld-explorer [data-draw="left"]'))b.setAttribute('aria-pressed',String(b.dataset.key===tab))
}
function goDocument(key){
 if(busy()||!['board','schematic'].includes(key))return
 if(key===live.d.view){
  if(live.d.drawer)showLeft(live.d,false)
  return
 }
 const page=key==='board'?'layout':'schematic'
 return work('正在打开图纸',()=>live.go(page))
}
function previewFields(){
 const {d,preview}=live
 const rows=edits(d)
 if(!rows.length)throw new Error('没有可预演的属性修改。')
 const changes=Object.fromEntries(rows.map(p=>[p.key,d.drafts.get(p.key).trim()]))
 if(Object.values(changes).some(x=>!x))throw new Error('属性值不能为空。')
 return work('正在预演所选元件的模型修改',()=>preview('parameters',{changes}))
}
function busy(){
 return S.busy||!!$('#ide-progress:not([hidden])')
}
function networkOf(d){
 const o=selected(d)
 if(o?.kind==='net')return o
 if(o?.kind==='pin'&&o.net&&!o.ambiguous)return d.index.objects.get(objectId('net',o.net))
}
function highlight(d){
 const net=networkOf(d)
 if(!net)return
 d.highlighted=net.id
 if(d.selected===net.id)sync(d)
 else select(net.id)
}
function clearHighlights(d){
 d.highlighted=''
 if(d.selected)select('')
 else sync(d)
}
function dismiss(e){
 const box=$('#ld-popup')
 if(box&&!box.contains(e?.target||null))box.remove()
}
function contextMenu(e,id){
 if(busy())return
 dismiss()
 if(id)select(id)
 const {d}=live,host=$('.ld-center'),box=host.getBoundingClientRect()
 const menu=document.createElement('div')
 menu.id='ld-popup'
 menu.innerHTML=(networkOf(d)?command('highlight','高亮网络','route'):'')+
  (selected(d)||d.highlighted?command('clear','取消全部高亮','close'):'')+
  (selected(d)?command('fit-item','适应选中','scan'):'')+
  command('zoom','适应全部','fit','0')
 host.append(menu)
 menu.style.left=Math.max(0,Math.min(e.clientX-box.left,box.width-menu.offsetWidth-4))+'px'
 menu.style.top=Math.max(0,Math.min(e.clientY-box.top,box.height-menu.offsetHeight-4))+'px'
}
function run(b){
 const {d,split,canvas}=live,{draw:action,key}=b.dataset
 switch(action){
 case 'sidebar':showLeft(d,$('#ld-explorer').hidden);return
 case 'left':chooseLeft(d,key);return
 case 'unfold':
  if(d.search.trim())d.searchOpen.set(key,b.getAttribute('aria-expanded')!=='true')
  else if(d.open.has(key))d.open.delete(key)
  else d.open.add(key)
  $('#ld-items').innerHTML=items(d)
  return
 case 'more':d.limit+=180;$('#ld-items').innerHTML=items(d);return
 case 'zoom':canvas.zoom(Number(key));return
 case 'fit-item':canvas.focus(true);return
 case 'clear':clearHighlights(d);return
 case 'highlight':highlight(d);return
 case 'jump':
  select(key,{center:true,fit:true})
  if($('#eda-shell').dataset.mode==='drawer')split.set(false)
  return
 case 'right':setRight(d,key);return
 case 'ask-about':
  d.quote=true;updateContext(d);setRight(d,'ai')
  $('#question').focus();return
 case 'unquote':d.quote=false;updateContext(d);return
 case 'hide':split.set(false);return
 case 'inspector':split.set(!split.show());return
 case 'pending':
  select(key,{center:true})
  if(!split.show())split.set(true)
  setRight(d,'properties')
  $('#ld-properties [data-param]')?.focus()
  return
 case 'bottom':
 case 'lower':
  d.bottom=action==='lower'?(d.bottom?'':'log'):(d.bottom===key?'':key)
  $('#ld-bottom').innerHTML=lower(d);showPending(d);return
 case 'undo-fields':
  for(const p of modelRows(d))d.drafts.delete(p.key)
  $('#ld-properties').innerHTML=properties(d);showPending(d);return
 case 'preview':return previewFields()
 }
}
export function intercept(event,tasks,op){
 if(!live)return false
 if(op==='turn-stop')return true
 const el=event.target.closest('#eda-shell [data-draw],#eda-shell [data-entry],#eda-shell [data-doc],#eda-shell [data-eda]')
 if(busy()&&(el||op)&&!['provider-about','close'].includes(op)&&!['inspector','hide'].includes(el?.dataset.draw)){
  alertBar('请先完成或停止本轮提问。',true);return true
 }
 if(op==='ask'){tasks.ask().catch(showError);return true}
 if(!el)return false
 if(el.disabled)return true
 try{
  if(el.closest('#ld-popup'))dismiss()
  if(el.dataset.entry){
   const item=live.d.index.objects.get(el.dataset.entry)
   const fit=event.detail>=2
   select(el.dataset.entry,{center:fit||item?.kind!=='ref'||!!live.d.drawer,fit})
  }
  else if(el.dataset.doc){
   for(const file of $$('#ld-explorer [data-doc]'))file.classList.toggle('ld-pointed',el===file)
   if(event.detail===0||event.detail>=2)goDocument(el.dataset.doc)
  }else if(el.dataset.eda==='parameter')chooseNumber(el)
  else if(el.dataset.draw)run(el)
  else if(el.dataset.eda==='close')live.split.set(false)
 }catch(e){showError(e)}
 return true
}
function keydown(e){
 if(!live||e.defaultPrevented||e.isComposing||e.repeat||e.altKey||e.ctrlKey||e.metaKey||$('#modal')?.open||busy())return
 const t=e.target
 if(t.matches('[data-param]')&&e.key==='Enter'){
  e.preventDefault()
  if(!$('#ld-properties [data-draw="preview"]')?.disabled)$('#ld-properties [data-draw="preview"]')?.click()
  return
 }
 if(t.closest('input,textarea,select,[contenteditable="true"]'))return
 if(e.key==='Escape'){
  if($('#ld-popup')){dismiss();e.preventDefault();return}
  if($('.dropdown')||$('#rail.open'))return
  if($('#eda-shell').dataset.mode==='drawer')live.split.set(false)
  else if(live.d.drawer)showLeft(live.d,false)
  else clearHighlights(live.d)
  e.preventDefault()
  return
 }
 if(e.key.toLowerCase()==='k'){
  e.preventDefault();live.canvas.zoom(0);return
 }
 if(e.key.toLowerCase()==='h'){
  if(live.d.view==='board'&&e.shiftKey)clearHighlights(live.d)
  else if(live.d.view==='board'||e.shiftKey)highlight(live.d)
  else return
  e.preventDefault();return
 }
 const panel={'[':'sidebar',']':'inspector','\\':'lower'}[e.key]
 if(panel){e.preventDefault();$('button[data-draw="'+panel+'"]').click();return}
 if(t.matches('[data-doc],[data-entry]')&&['ArrowUp','ArrowDown'].includes(e.key)){
  const rows=$$('#ld-explorer [data-doc],#ld-explorer [data-entry]')
  const next=rows[rows.indexOf(t)+(e.key==='ArrowUp'?-1:1)]
  if(next){e.preventDefault();next.focus()}
 }
}
export function mount({go,preview}){
 const root=$('#eda-shell'),figure=drawing(),d=figure.document
 const split=mountSplit(root,$('#ep-stage'),$('#ide-ai'),S.me.user,{drawing:true})
 const canvas=bindCanvas(d,select,contextMenu)
 const size=new ResizeObserver(()=>layoutLeft(d))
 size.observe($('#ep-stage'))
 live={d,split,canvas,go,preview,size}
 bindChat(d);setRight(d,d.right);sync(d);layoutLeft(d)
 root.addEventListener('input',e=>{
  const t=e.target
  if(t.id==='ld-search'){
   d.search=t.value;d.searchOpen.clear();d.limit=180
   $('#ld-items').innerHTML=items(d);$('#ld-items').scrollTop=0
  }else if(t.hasAttribute('data-param')){
   const row=modelRows(d).find(p=>p.key===t.dataset.param)
   if(!row?.editable||!canChange(row.key))return
   if(t.value.trim()===String(row.value))d.drafts.delete(row.key)
   else d.drafts.set(row.key,t.value)
   showPending(d)
   $('#ld-properties [data-draw="preview"]').disabled=edits(d).length===0
  }
 })
 document.addEventListener('keydown',keydown)
 document.addEventListener('pointerdown',dismiss,true)
}
export function dispose(){
 if(!live)return
 document.removeEventListener('keydown',keydown)
 document.removeEventListener('pointerdown',dismiss,true)
 live.size.disconnect()
 live.canvas.dispose()
 live.split.dispose()
 live=null
}
