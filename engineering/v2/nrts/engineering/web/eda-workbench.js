import {marks} from './eda-artwork.js'
// One selection and one review across the two native EDA views.
import {S,$,$$,E,button,writable,alertBar,showError,openDialog,closeDialog,work} from './ui.js'
import {state} from './station.js'
import {hasLayout,bindSheet} from './board-probe.js'
import * as Chat from './assistant.js'
import {indexBoard,signalKey,traceKey,newReview,resume,stage,decide,operation,stamp,findMatches} from './eda-review.js'
import {action,references,welcome,reviewList,submitBar,compose,afterTurn,parameters,chooseNumber} from './eda-dock.js'
import {stageView,signalList} from './eda-stage.js'
import {mountSplit} from './eda-split.js'

let live=null
export function active(){
 return !!S.doc&&((S.page==='board'&&!!S.board)||(S.page==='layout'&&hasLayout()&&!!state().figure))
}
export function drawing(){
 const requested=state().eda?.drawing||state().edaRestore?.drawing
 return ['schematic','both'].includes(requested)&&S.doc.revision.files['Schematic.svg']?requested:'board'
}
export function bookmark(fork){
 if(!active()||!live)return null
 const c=live.c,t=c.selected
 return {p:S.p,r:S.r,active:t&&traceKey(t),signal:t&&signalKey(t),drawing:c.drawing,review:fork?c.review:null,
    zoom:c.zoom,hiddenNets:c.hiddenNets,filter:c.filter,query:c.query}
}
function model(){
 const st=state()
 if(!st.eda||st.eda.index.board!==S.board){
  const index=indexBoard(S.board),prior=st.eda
  const keep=st.edaRestore?.p===S.p?st.edaRestore:null
  const review=keep?.r===S.r?resume(keep.review,index):prior?resume(prior.review,index):newReview(S.board)
  st.eda={index,review,refs:[],auto:true,query:'',filter:'*',zoom:1,hiddenNets:false,
   records:false,collapsed:false,detail:S.page==='layout'?'source':'pads',drawing:drawing()}
  if(keep){
   const target=index.traces.get(keep.active)||index.signals.get(keep.signal)?.first
   if(target)st.net=traceKey(target)
   Object.assign(st.eda,{zoom:keep.zoom,hiddenNets:keep.hiddenNets,query:keep.query,filter:keep.filter})
  }
  delete st.edaRestore
 }
 const c=st.eda
 const trace=c.index.traces.get(st.net)||c.index.traces.values().next().value
 if(trace&&traceKey(trace)!==c.selectedKey){
  if(c.selectedKey){c.query='';c.filter='*'}
  select(c,trace)
 }
 return c
}
function select(c,t){
 if(!t)throw new Error('未能在本版找到该归网记录。')
 const key=traceKey(t),pair=c.index.pairFor(t)
 state().net=key
 c.selected=t;c.selectedKey=key;c.start=null;c.artChoice=null;c.artRef=null
 if(c.auto){
  if(c.refs[0]!==key&&$('#talk-consent'))$('#talk-consent').checked=false
  c.refs=[key]
 }
 if(c.review.items.has(pair?.key)){
  if(c.review.active!==pair.key)c.review.candidate=false
  c.review.active=pair.key;c.review.highlight=t.net
 }
}
export function question(text){
 return active()&&live?compose(live.c,text):text
}
function chatMarkup(c){
 return Chat.sidebar({parameters,afterTurn:(turn,i)=>afterTurn(c,turn,i)})
}
export function content(){
 const c=model()
 return `<div id="eda-shell"><section id="ep-stage" aria-label="板级设计">${stageView(c)}</section>
 <aside id="ide-ai" aria-label="EDA 工程助手">${chatMarkup(c)}</aside>
 <button type="button" class="ep-shade" aria-label="收起工程助手" data-eda="close" tabindex="-1"></button></div>`
}
export function dispose(){
 if(!live)return
 live.split.dispose()
 live=null
}
function scrollToReview(){
 const log=$('#dialogue-log'),box=$('#ep-review')
 if(!log||!box)return
 const card=$('.ep-open',box)||box
 if(box.clientHeight<=log.clientHeight)log.scrollTop=log.scrollHeight
 else log.scrollTop+=card.getBoundingClientRect().top-log.getBoundingClientRect().top-40
}
function renderDock(c,focus=false){
 const start=$('#ep-start'),log=$('#dialogue-log'),y=log.scrollTop
 if(start)start.innerHTML=welcome(c)
 $('#ep-context').innerHTML=references(c)
 $('#ep-review').innerHTML=reviewList(c)
 $('#ep-submit').innerHTML=submitBar(c)
 log.scrollTop=y
 if(focus)scrollToReview()
}
function mountChat(c){
 Chat.bind(refreshChat)
 renderDock(c,!!c.review.items.size)
 const q=$('#question')
 q.addEventListener('input',()=>{
  const match=q.value.slice(0,q.selectionStart).match(/(?:^|\s)@([^\s@]{0,48})$/)
  if(match&&$('#ep-mentions'))mention(c,match[1],q.selectionStart-match[1].length-1)
  else if($('#ep-mentions'))$('#ep-mentions').hidden=true
 })
 q.addEventListener('keydown',e=>{
  const list=$('#ep-mentions')
  if(!list||list.hidden||e.isComposing)return
  if(e.key==='Escape'){e.preventDefault();e.stopPropagation();list.hidden=true}
  if(e.key==='ArrowDown'){e.preventDefault();$('button',list)?.focus()}
  if(e.key==='Enter'&&!e.ctrlKey&&!e.metaKey){e.preventDefault();$('button',list)?.click()}
 })
}
export function refreshChat(){
 if(!live||!active())return
 const c=live.c
 // A question suggested by the UI is bound to that signal until sent.
 // Explicitly pinned references remain in the user's control across turns.
 if(c.promptRef&&!S.talkDraft){
  c.promptRef=false;c.auto=true
  c.refs=c.selected&&!c.artRef?[c.selectedKey]:[]
 }
 $('#ide-ai').innerHTML=chatMarkup(c)
 mountChat(c)
}
function mention(c,q='',pos=null){
 const list=$('#ep-mentions')
 if(!list)return
 c.mention=pos===null?null:[pos,pos+q.length+1]
 const results=findMatches(c.index,q).slice(0,8)
 list.hidden=false
 list.innerHTML=results.map(({first:t})=>action('pin',t.board_name+' · '+t.net+'　#'+t.net_record,'pin',traceKey(t))).join('')||
   '<small>没有匹配的信号</small>'
}
function setPins(c,keys){
 if(keys.length>5)throw new Error('一次最多引用五根信号。')
 c.auto=false;c.promptRef=false;c.refs=keys;c.artRef=null
 $('#talk-consent').checked=false
 $('#ep-context').innerHTML=references(c)
}
function pin(c,key,fromMenu){
 const t=c.index.traces.get(key)
 if(!t)throw new Error('引用已过期。')
 const others=c.refs.filter(k=>signalKey(c.index.traces.get(k))!==signalKey(t))
 setPins(c,[...others,key])
 const q=$('#question')
 if(fromMenu&&c.mention){
  q.setRangeText('',...c.mention,'end');S.talkDraft=q.value
 }
 c.mention=null
 live.split.set(true)
 q.focus()
}
function selectPair(c,key){
 const p=c.index.pairs.get(key)
 if(!p||!c.review.items.has(key))throw new Error('这组换脚已过期。')
 const same=c.index.pairFor(c.selected)?.key===p.key
 select(c,same?c.selected:c.index.pairTraces.get(key)[0])
 c.review.active=key;c.review.candidate=c.review.items.get(key).status!=='rejected'
 c.review.highlight=''
}
function options(c){
 const pairs=[...c.index.pairs.values()]
 const r=c.review
 const rows=pairs.map(p=>`<label class="ep-pick">
 <input type="checkbox" value="${E(p.key)}" ${r.items.has(p.key)?'checked disabled':''}>
 <span><strong>${E(p.board_name)} · ${E(p.nets.join(' / '))}</strong><small>${E(p.terminals.join(' ⇄ '))}　·　原件 #${p.records.join(' / #')}</small></span>
 ${r.items.has(p.key)?'<small>审查中</small>':''}</label>`).join('')
 openDialog('选择要核对的换脚',`<p class="caption">同一器件与同一对端的直连信号。每组一起处理，最多 ${c.index.board.max_pairs} 组。请选择需要对比的版图。</p>
 <div class="ep-picks">${rows}</div>`,button('close','取消')+action('add-checked','加入审查','plus','','major'))
 $('#modal [data-eda="add-checked"]').onclick=()=>{
  const keys=$$('.ep-pick input:checked:not(:disabled)').map(el=>el.value)
  try{
   stage(r,c.index,keys);closeDialog()
   selectPair(c,keys[0]);reveal(c,true)
  }catch(e){showError(e)}
 }
}
function scopedPrompt(c,kind){
 const pair=c.index.pairFor(c.selected)
 const text=kind==='model'?'核对本版模型约束，区分未通过和未执行的检查。':
  kind==='trace'?'请用板级归网工具核对所选网络，列出端子与归网记录，区分其他版图上的同名信号。':
  pair?'请核对 '+pair.nets.join(' 和 ')+' 的归网记录。交换 '+pair.terminals.join(' 与 ')+' 会影响什么？请标出尚未核实的风险，暂不保存。':
   '根据所选信号的归网记录，还需要做哪些电气检查？'
 const q=$('#question')
 if(q.value.trim()){
  alertBar('已保留输入框中的问题，清空后可换用建议问题。')
  q.focus();return
 }
 if(c.selected){
  if(c.auto){
   setPins(c,[traceKey(c.selected)])
   c.promptRef=true
  }else pin(c,traceKey(c.selected),false)
 }
 S.talkDraft=text;q.value=text
 $('#talk-consent').checked=false
 q.focus()
}
function repaint(c,focus=false){
 const stage=$('#ep-stage'),list=$('#ep-results'),pan=$('#ep-pan'),detail=$('.ep-detail')
 const top=list?.scrollTop||0,x=pan?.scrollLeft||0,y=pan?.scrollTop||0,detailTop=detail?.scrollTop||0
 stage.innerHTML=stageView(c)
 if($('#ep-results'))$('#ep-results').scrollTop=top
 if($('#ep-pan'))$('#ep-pan').scrollTo(x,y)
 if($('.ep-detail'))$('.ep-detail').scrollTop=detailTop
 if($('#nx-sheet'))bindSheet()
 bindStage(c)
 live.split.status()
 renderDock(c,focus)
}
function reveal(c,review=false){
 c.records=false;c.networkDrawer=false
 if(!findMatches(c.index,c.query,c.filter).some(s=>s.id===signalKey(c.selected))){c.query='';c.filter='*'}
 if(review)live.split.set(true)
 if(S.page==='layout'){
  c.detail='pads'
  return work('正在定位归网',()=>live.go('board'))
 }
 repaint(c,review)
 $('#ep-results [aria-pressed=true]')?.scrollIntoView({block:'nearest'})
}
function magnify(c,step,point=null){
 const pan=$('#ep-pan'),sheet=$('.ep-paper')
 if(!pan||!sheet)return
 const rect=pan.getBoundingClientRect()
 const x=point?point.clientX-rect.left:pan.clientWidth/2,y=point?point.clientY-rect.top:pan.clientHeight/2
 const zoom=step?Math.max(1,Math.min(6,c.zoom*Math.pow(1.25,step))):1,ratio=zoom/c.zoom
 const left=(pan.scrollLeft+x)*ratio-x,top=(pan.scrollTop+y)*ratio-y
 c.zoom=zoom;sheet.style.width=sheet.style.height=zoom*100+'%'
 pan.scrollTo(left,top)
 $('#ep-scale').textContent=Math.round(zoom*100)+'%'
}
function bindStage(c){
 const search=$('#ep-query'),filter=$('#ep-filter')
 if(search)search.oninput=()=>{
  c.query=search.value;c.start=0
  $('#ep-results').innerHTML=signalList(c)
 }
 if(filter)filter.onchange=()=>{
  c.filter=filter.value;c.start=0
  const hit=findMatches(c.index,c.query,c.filter)[0]
  if(hit)select(c,hit.first)
  else{c.query='';const first=findMatches(c.index,'',c.filter)[0];if(first)select(c,first.first)}
  repaint(c)
 }
 const pan=$('#ep-pan')
 if(!pan)return
 pan.addEventListener('wheel',e=>{
  if(e.ctrlKey||e.metaKey){e.preventDefault();magnify(c,Math.sign(-e.deltaY),e)}
 },{passive:false})
 pan.onpointerdown=e=>{
  if(e.button!==0||c.zoom===1)return
  const x=e.clientX+pan.scrollLeft,y=e.clientY+pan.scrollTop
  pan.onpointermove=p=>{
   if(p.pointerId!==e.pointerId||!(p.buttons&1))return
   if(Math.hypot(p.clientX-e.clientX,p.clientY-e.clientY)>4){
    pan.setPointerCapture(e.pointerId);pan.scrollTo(x-p.clientX,y-p.clientY)
   }
  }
  pan.onpointerup=pan.onlostpointercapture=()=>{pan.onpointermove=null}
 }
}
function view(c,key){
 if(c.artChoice&&!c.artChoice.trace){
  c.artChoice=null;c.artRef=null
  if(c.auto&&c.selected)c.refs=[traceKey(c.selected)]
 }
 if(key==='graph'||key==='records'){
  c.records=key==='records'
  if(c.records){
   S.filter='';S.showGaps=false;S.boardPart=c.selected?.board||'*'
  }
  c.detail='pads'
  if(S.page==='board')repaint(c)
  else return work('正在打开归网记录',()=>live.go('board'))
 }else{
  c.drawing=key;c.detail='source'
  return work('正在读取存档图纸',()=>live.go('layout'))
 }
}
function handle(c,el){
 const {eda:op,key}=el.dataset,r=c.review,index=c.index,split=live.split
 switch(op){
 case 'parameter':return chooseNumber(el)
 case 'view':return view(c,key)
 case 'dock':return split.set(!split.show())
 case 'close':return split.set(false)
 case 'open-review':split.set(true);r.compact=false;return renderDock(c,true)
 case 'nets':
  if($('#ep-stage').clientWidth<690)c.networkDrawer=!c.networkDrawer
  else c.hiddenNets=!c.hiddenNets
  break
 case 'zoom':return magnify(c,Number(key))
 case 'collapse':c.collapsed=!c.collapsed;break
 case 'detail':c.detail=key;c.collapsed=false;break
 case 'art':{
  const [sheet,n]=key.split('-').map(Number),f=state().figure.sheets[sheet]
  const item=marks(f,index).items[n]
  if(!item)return
  if(item.trace){
   select(c,index.traces.get(item.trace))
   c.detail='pads'
  }else{
   c.detail='source'
   if(c.auto)c.refs=[]
   c.artRef=c.auto&&S.session.electronicsExport?{name:f.name,label:item.label}:null
   $('#talk-consent').checked=false
  }
  c.artChoice={label:item.label,net:item.net,ref:item.ref,trace:item.trace}
  break
 }
 case 'remove-art':c.artRef=null;$('#talk-consent').checked=false;return renderDock(c)
 case 'options':return options(c)
 case 'page':c.start=Number(key);$('#ep-results').innerHTML=signalList(c);$('#ep-results').scrollTop=0;return
 case 'select':case 'signal':case 'locate':{
  const t=index.traces.get(key)
  c.networkDrawer=false
  select(c,t)
  if(op==='signal')r.candidate=true
  if(op==='locate'&&$('#eda-shell').dataset.mode==='drawer')split.set(false)
  if(op==='locate'&&S.page==='layout'&&el.closest('#ep-nets'))c.detail='pads'
  else return reveal(c)
  break
 }
 case 'mention':
  if($('#ep-mentions')?.hidden)mention(c)
  else $('#ep-mentions').hidden=true
  return
 case 'unpin':return setPins(c,c.refs.filter(x=>x!==key))
 case 'pin':return pin(c,key,!!el.closest('#ep-mentions'))
 case 'prompt':return scopedPrompt(c,key)
 case 'stage':case 'inspect-ref':case 'inspect':{
  const source=op==='inspect-ref'?'关联工具回执':'手动选择'
  if(op!=='inspect')stage(r,index,[key],source)
  if(op==='inspect'&&key===r.active&&r.items.get(key)?.status!=='rejected'){
   r.active='';r.candidate=false
   return repaint(c)
  }
  selectPair(c,key);return reveal(c,true)
 }
 case 'fold':r.compact=!r.compact;return renderDock(c,true)
 case 'drop':
  r.items.delete(key)
  if(key===r.active){r.active='';r.candidate=false}
  break
 case 'step':{
  const rows=index.pairTraces.get(r.active)
  const at=rows.findIndex(t=>t.net===r.highlight)
  select(c,rows[at<0?(key==='1'?0:1):(at+Number(key)+rows.length)%rows.length])
  r.candidate=true;return reveal(c)
 }
 case 'all-signals':r.highlight='';break
 case 'mode':{
  const pair=index.pairFor(c.selected)
  if(!pair||!r.items.has(pair.key)||r.items.get(pair.key).status==='rejected')return
  r.active=pair.key;r.candidate=key==='preview'
  break
 }
 case 'keep':case 'reset-one':case 'reject':
  decide(r,[key],op==='keep'?'accepted':op==='reject'?'rejected':'pending')
  if(key!==r.active||index.pairFor(c.selected)?.key!==key)selectPair(c,key)
  return reveal(c,true)
 case 'keep-all':case 'reject-all':
  decide(r,[...r.items.keys()],op==='keep-all'?'accepted':'rejected')
  break
 case 'preview':{
  if(!writable()||index.board!==S.board||stamp(S.board)!==r.stamp)throw new Error('版本或权限已变化，请重新载入。')
  const request=operation(r,index)
  return work('正在重读配对原件并校验端点',()=>live.preview('board',{operation:request}))
 }
 default:return
 }
 repaint(c)
}
export function intercept(event,tasks,op){
 if(!live)return false
 if(op==='turn-stop')return true
 const item=event.target.closest('#eda-shell [data-eda],.ep-original [data-eda]')
 const waiting=$('#ide-progress:not([hidden])')
 if(waiting&&(op||item)&&!['provider-about','close'].includes(op)&&!['dock','close'].includes(item?.dataset.eda)){
  alertBar('助手正在处理请求，可先停止本轮。',true);return true
 }
 if(op==='ask'){tasks.ask().catch(showError);return true}
 if(item){
  if(!item.disabled){
   try{handle(live.c,item)}catch(e){showError(e)}
  }
  return true
 }
 return false
}
export function mount({go,preview}){
 const c=model(),root=$('#eda-shell')
 const split=mountSplit(root,$('#ep-stage'),$('#ide-ai'),S.me.user)
 live={c,go,preview,split}
 mountChat(c)
 bindStage(c)
 root.addEventListener('keydown',e=>{
  if(e.isComposing||e.defaultPrevented)return
  if(e.key==='Escape'&&root.dataset.mode==='drawer')split.set(false)
  if(e.target.closest('#ep-mentions')&&['ArrowUp','ArrowDown'].includes(e.key)){
   e.preventDefault()
   const next=e.key==='ArrowDown'?e.target.nextElementSibling:e.target.previousElementSibling
   ;(next||$('#question')).focus()
  }
 })
}
