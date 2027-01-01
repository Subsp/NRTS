// The same offline Monaco SplitView as the source editor. In a narrow window
// the assistant becomes a drawer; never resize the diagram to zero.
import {SplitView} from './monaco/split.js'

export function mountSplit(root,canvas,dock,user,{drawing=false}={}){
 const key=(drawing?'nrts:eda:properties:1:':'nrts:eda:split:1:')+user,min=drawing?270:316,initial=drawing?310:368
 let preferred=initial,requested=null,forced=null,width=0,mode='',size=0
 try{
  const saved=JSON.parse(localStorage.getItem(key))
  if(Number.isFinite(saved?.width))preferred=Math.max(min,Math.min(600,saved.width))
  if(typeof saved?.open==='boolean')requested=saved.open
 }catch{}
 const clamp=n=>Math.max(min,Math.min(n,width-492,600))
 const panes=[canvas,dock].map((element,i)=>({element,onDidChange:()=>({dispose(){}}),
  get minimumSize(){return forced?forced[i]:mode==='split'?(i?min:width-clamp(width)):0},
  get maximumSize(){return forced?forced[i]:mode==='split'?(i?clamp(width):width-min):(i?0:width)},
  layout(value){if(i===1&&mode==='split')size=value}
 }))
 const split=new SplitView(root,{orientation:1,descriptor:{size:root.clientWidth,
  views:panes.map((view,i)=>({view,size:i?0:root.clientWidth}))}})
 const sash=root.querySelector('.monaco-sash')
 const host=dock.parentElement
 const save=()=>{try{localStorage.setItem(key,JSON.stringify({width:preferred,open:requested}))}catch{}}
 let drawer=false
 const show=()=>width>=824?requested!==false:drawer
 function status(){
  for(const btn of root.querySelectorAll('[data-eda="dock"]'))btn.setAttribute('aria-pressed',String(show()))
  const right=root.querySelector('#ld-right-toggle')
  if(right)right.setAttribute('aria-pressed',String(show()))
  sash.hidden=mode!=='split';sash.tabIndex=sash.hidden?-1:0
  sash.setAttribute('role','separator')
  sash.setAttribute('aria-label',drawing?'画布与右侧面板的分隔条':'板图与助手的分隔条')
  sash.setAttribute('aria-orientation','vertical')
  sash.setAttribute('aria-valuenow',String(Math.round(width-size)))
  sash.setAttribute('aria-valuemin',String(width-clamp(width)))
  sash.setAttribute('aria-valuemax',String(width-min))
  sash.title='拖动调整宽度，方向键微调，双击或 Home 恢复'
 }
 function arrange(){
  width=root.clientWidth
  if(!width||!root.isConnected)return
  if(width>=824)drawer=false
  mode=!show()?'off':width>=824?'split':'drawer'
  root.dataset.mode=mode
  const target=mode==='drawer'?root:host
  if(dock.parentElement!==target)target.append(dock)
  dock.hidden=!show()
  canvas.inert=mode==='drawer'
  size=mode==='split'?clamp(preferred):0
  forced=[width-size,size];split.layout(width);split.saveProportions();forced=null;split.layout(width)
  status()
 }
 function set(open){
  if(width<824)drawer=open
  else{requested=open;save()}
  arrange()
  if(!open)root.querySelector('[data-eda="dock"],#ld-right-toggle')?.focus({preventScroll:true})
  else if(mode==='drawer')dock.querySelector('[data-eda="close"]')?.focus({preventScroll:true})
 }
 const reset=()=>{preferred=initial;save();arrange()}
 split.onDidSashChange(()=>{preferred=Math.round(split.getViewSize(1));save();status()})
 split.onDidSashReset(reset)
 sash.addEventListener('keydown',e=>{
  if(e.key==='Home'||e.key==='Enter'){e.preventDefault();reset();return}
  if(!['ArrowRight','ArrowLeft'].includes(e.key))return
  e.preventDefault()
  preferred=clamp(size+(e.key==='ArrowRight'?-1:1)*(e.shiftKey?40:12))
  save();arrange()
 })
 const observer=new ResizeObserver(()=>{if(width!==root.clientWidth)arrange()})
 observer.observe(root)
 arrange()
 return {set,show,status,dispose(){observer.disconnect();split.dispose()}}
}
