// Keep the original SVG inside an image. Build a separate hit layer from a
// tiny, numeric geometry subset. Never insert project markup into the page.
import {E,data} from './ui.js'
import {traceKey} from './eda-review.js'
const numeric=/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/
const paths=/^[\d,.+\-\sMmLlHhVvCcSsQqTtAaZzEe]+$/
const allow=new Map([['path',['d']],['rect',['x','y','width','height']],['circle',['cx','cy','r']],
 ['line',['x1','y1','x2','y2']],['polyline',['points']],['polygon',['points']]])
function shape(el){
 const tag=el.localName,attrs=allow.get(tag)
 if(!attrs||el.hasAttribute('transform'))return ''
 let args=''
 for(const key of attrs){
  const v=el.getAttribute(key)||''
  if(v.length>16384||!(key==='d'||key==='points'?paths:numeric).test(v))return ''
  args+=` ${key}="${E(v)}"`
 }
 return `<${tag}${args}/>`
}
const clean=v=>v&&v.length<=130&&!/[\u0000-\u001f]/.test(v)?v:''
const hint=g=>[...g.children].find(el=>el.localName==='title')?.textContent?.trim()||''
function pairedGroups(index){
 const out=new Map()
 if(index.board?.boards.length!==1)return out
 for(const v of index.signals.values()){
  const name=v.first.net
  if(out.has(name)||v.rows.some(t=>t.ambiguous_records?.length))out.set(name,null)
  else out.set(name,v)
 }
 return out
}
function complete(pads,keys){
 return pads.length>0&&pads.length===keys.size&&new Set(pads.map(p=>p.label)).size===pads.length&&
   pads.every(p=>p.label&&keys.has(p.label))
}
export function marksFor(doc,index){
 const fallback={items:[],box:''}
 const root=doc.documentElement
 if(root.localName!=='svg'||root.hasAttribute('transform')||root.hasAttribute('preserveAspectRatio')&&
  !/^xMidYMid(\s+meet)?$/.test(root.getAttribute('preserveAspectRatio')))return fallback
 const coords=root.getAttribute('viewBox')?.trim().split(/[\s,]+/).map(Number)||[]
 if(coords.length!==4||!coords.every(Number.isFinite)||coords[2]<=0||coords[3]<=0)return fallback
 const signals=pairedGroups(index),items=[],pinSets=new Map()
 for(const group of root.querySelectorAll('g')){
  if(group.closest('defs,clipPath,symbol,mask,pattern,[transform],[display="none"]'))continue
  let net=clean(group.getAttribute('data-net')),ref=clean(group.getAttribute('data-ref')),pin=clean(group.getAttribute('data-pin'))
  // The teaching drawings include the entire end list in a group title.
  // A partial match or a bare text label is not a binding.
  if(!net&&!ref&&!pin){
   const [name,...parts]=hint(group).split(/[\s→↔]+/u)
   const linked=signals.get(name)
   if(!linked||parts.length!==linked.pads.length||!complete(linked.pads,new Set(parts)))continue
   net=name;pinSets.set(net,new Set(parts))
  }
  if(net&&pin){
   if(!pinSets.has(net))pinSets.set(net,new Set())
   pinSets.get(net).add(pin)
  }
  const body=Array.from(group.children,shape).join('')
  if(!body)continue
  if(items.length>=5000)return fallback
  items.push({net,ref,pin,body,label:[pin||ref,net].filter(Boolean).join(' · ')})
 }
 for(const item of items){
  const linked=signals.get(item.net)
  if(!linked||!complete(linked.pads,pinSets.get(item.net)||new Set()))continue
  item.trace=item.pin?linked.pads.find(p=>p.label===item.pin)?.key:traceKey(linked.first)
 }
 return {box:coords.join(' '),items}
}
function decode(figure,index){
 try{
  const xml=new TextDecoder('utf-8',{fatal:true}).decode(Uint8Array.from(atob(figure.content),v=>v.charCodeAt(0)))
  if(/<!doctype|<!entity|<\?xml-stylesheet/i.test(xml))return {items:[]}
  return marksFor(new DOMParser().parseFromString(xml,'image/svg+xml'),index)
 }catch{return {items:[]}}
}
export function marks(figure,index){
 if(!figure.markers||figure.sourceIndex!==index){
  figure.markers=decode(figure,index);figure.sourceIndex=index
 }
 return figure.markers
}
function overlay(c,figure,n){
 const {box,items}=marks(figure,c.index)
 if(!items.length)return ''
 const picked=c.artChoice
 const tokens=items.map((item,i)=>{
  const active=picked?.net?item.net===picked.net:picked?.ref?item.ref===picked.ref:
    item.trace&&c.selected?.net===item.net
  const name='图纸标记 '+item.label
  return `<g class="ep-mark${active?' ep-mark-active':''}" role="button" tabindex="0"
    data-eda="art" ${data('key',n+'-'+i)} aria-label="${E(name)}"><title>${E(name)}</title>${item.body}</g>`
 }).join('')
 return `<svg class="ep-overlay" viewBox="${box}" role="group" aria-label="可选择的图纸标记">${tokens}</svg>`
}
export const partsOf=fig=>fig.sheets||[fig]
export function artwork(c,fig){
 const sheets=partsOf(fig)
 return `<div class="ep-prints ${sheets.length===2?'ep-double':''}">${sheets.map((f,i)=>`<div class="ep-print">
 ${sheets.length===2?`<header>${f.view==='schematic'?'原理图':'PCB'}　<span>${E(f.name)}</span></header>`:''}
 <div ${i?'':'id="nx-sheet"'} class="nx-gridpaper ep-sheet" tabindex="0" aria-label="${E(f.name)}，拖动平移或滚动缩放">
  <div class="ep-sheet-world"><img src="data:image/svg+xml;base64,${E(f.content)}" draggable="false" alt="${E(f.name)}">${overlay(c,f,i)}</div>
 </div></div>`).join('')}</div>`
}
