// Monaco ships VS Code's SplitView and Sash. Keep each pane mounted while its width changes.
import {SplitView} from './monaco/split.js'

import {clamp,minimum,dimensions,visibleGroups} from './editor-state.js'
const ids=['explorer','source','diagram','ai']
const names=['资源管理器','源码','拓扑图','工程助手']
const defaults=()=>({tree:222,share:.485,assistant:0})
export function layout(root,panes,user){
 const key='nrts:editor:widths:1:'+user
 let prefs=defaults()
 try{
  const old=JSON.parse(localStorage.getItem(key))
  for(const k of Object.keys(prefs))if(Number.isFinite(old?.[k])&&old[k]>=0)prefs[k]=old[k]
 }catch{}
 // The explorer initially sits next to the stage in the shared application shell.
 panes[0].remove()
 let width=root.clientWidth,focus=1,requested=[false,true,true,true],shown=[],fixed=null
 shown=visibleGroups(width,requested,focus)
 const sizes=dimensions(width,shown,prefs)
 const views=panes.map((element,i)=>({
  element,
  get minimumSize(){return fixed?fixed[i]:shown[i]?Math.min(minimum[i],width):0},
  get maximumSize(){return fixed?fixed[i]:shown[i]?width:0},
  onDidChange:()=>({dispose(){}}),
  layout(size){element.hidden=!size}
 }))
 const split=new SplitView(root,{orientation:1,descriptor:{size:width,views:views.map((view,i)=>({view,size:sizes[i]}))}})
 const sashes=Array.from(root.querySelectorAll('.monaco-sash'))
 function remember(){
  const [tree,a,b,ai]=views.map((_,i)=>split.getViewSize(i))
  if(tree)prefs.tree=tree
  if(ai)prefs.assistant=ai
  if(a&&b)prefs.share=a/(a+b)
  try{localStorage.setItem(key,JSON.stringify(prefs))}catch{}
 }
 function status(){
  for(const button of document.querySelectorAll('[data-pane]')){
   const active=shown[ids.indexOf(button.dataset.pane)]
   button.setAttribute('aria-pressed',String(active))
  }
  sashes.forEach((el,i)=>{
   const next=shown.findIndex((v,k)=>k>i&&v)
   const live=shown[i]&&next!==-1
   el.hidden=!live
   el.tabIndex=live?0:-1
   if(!live)return
   const size=split.getViewSize(i)
   el.setAttribute('role','separator')
   el.setAttribute('aria-label',names[i]+'和'+names[next]+'的分隔条')
   el.setAttribute('aria-orientation','vertical')
   el.setAttribute('aria-valuemin',String(views[i].minimumSize))
   el.setAttribute('aria-valuemax',String(width-views.reduce((n,v,k)=>n+(i===k?0:v.minimumSize),0)))
   el.setAttribute('aria-valuenow',String(size))
   el.title='拖动调整宽度，双击恢复默认布局'
  })
 }
 function arrange(){
  width=root.clientWidth
  if(!width)return
  shown=visibleGroups(width,requested,focus)
  const wanted=dimensions(width,shown,prefs)
  // Pin target widths during this single layout pass, then let the native handles move freely.
  fixed=wanted
  split.layout(width)
  split.saveProportions()
  fixed=null
  split.layout(width)
  status()
 }
 function reset(){
  prefs=defaults()
  try{localStorage.removeItem(key)}catch{}
  arrange()
 }
 split.onDidSashChange(()=>{remember();status()})
 split.onDidSashReset(reset)
 sashes.forEach((el,i)=>el.addEventListener('keydown',e=>{
  if(e.key==='Enter'||e.key==='Home'){e.preventDefault();reset();return}
  if(!['ArrowRight','ArrowLeft'].includes(e.key))return
  e.preventDefault()
  const next=shown.findIndex((v,k)=>k>i&&v)
  const sizes=views.map((v,j)=>split.getViewSize(j))
  const delta=clamp((e.key==='ArrowRight'?1:-1)*(e.shiftKey?40:12),minimum[i]-sizes[i],sizes[next]-minimum[next])
  sizes[i]+=delta;sizes[next]-=delta
  fixed=sizes;split.layout(width);split.saveProportions();fixed=null;split.layout(width)
  remember();status()
 }))
 function toggle(id,open=false){
  const i=ids.indexOf(id)
  if(i<0)return
  if(!shown[i]||open){
   requested[i]=true;focus=i
  }else{
   requested[i]=false
   if(!requested[1]&&!requested[2])requested[i===1?2:1]=true
   focus=requested[1]?1:2
  }
  arrange()
 }
 let next=0
 const resize=new ResizeObserver(()=>{
  if(!next&&root.clientWidth!==width)next=requestAnimationFrame(()=>{next=0;arrange()})
 })
 resize.observe(root)
 arrange()
 return {toggle,reset,visible:id=>shown[ids.indexOf(id)],dispose(){cancelAnimationFrame(next);resize.disconnect();split.dispose()}}
}
