// Keep the original SVG inside an image. Build a separate hit layer from a
// tiny, numeric geometry subset. Never insert project markup into the page.
import {E,data} from './ui.js'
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

// Native schematic groups have direct children for the reference, value
// and part name. These labels are for reading only, never an edit binding.
function nativeNominal(root,group,ref){
 if(!ref||!root.classList?.contains('drawing')||!root.classList.contains('schematic'))return ''
 const labels=Array.from(group.children).filter(el=>el.localName==='text')
 if(labels.length!==3||!labels[0].classList?.contains('silk')||labels[0].textContent!==ref)return ''
 return clean(labels[1].textContent?.trim())
}

// Read the semantic groups emitted by circuit_design/drawing.py. A drawing
// owns its index. Neither net names nor designators link separate documents.
export function marksFor(doc){
 const fallback={items:[],box:null}
 const root=doc.documentElement
 if(root.localName!=='svg'||root.hasAttribute('transform')||root.hasAttribute('preserveAspectRatio')&&
  !/^xMidYMid(\s+meet)?$/.test(root.getAttribute('preserveAspectRatio')))return fallback
 const box=root.getAttribute('viewBox')?.trim().split(/[\s,]+/).map(Number)||[]
 if(box.length!==4||!box.every(Number.isFinite)||box[2]<=0||box[3]<=0)return fallback
 const items=[]
 for(const group of root.querySelectorAll('g')){
  if(group.closest('defs,clipPath,symbol,mask,pattern,[transform],[display="none"]'))continue
  const net=clean(group.getAttribute('data-net')),ref=clean(group.getAttribute('data-ref')),pin=clean(group.getAttribute('data-pin'))
  if(!net&&!ref&&!pin)continue
  const pieces=Array.from(group.children,shape)
  const body=pieces.join('')
  if(!body)continue
  if(items.length>=5000)return fallback
  const title=clean(hint(group))
  const grip=pieces.filter(p=>/^<(path|line|polyline) /.test(p)).join('')
  items.push({net,ref,pin,body,title,grip,nominal:pin?'':nativeNominal(root,group,ref)})
 }
 return {box,items}
}
export function decode(figure,model){
 try{
  const xml=new TextDecoder('utf-8',{fatal:true}).decode(Uint8Array.from(atob(figure.content),v=>v.charCodeAt(0)))
  if(!/<!doctype|<!entity|<\?xml-stylesheet/i.test(xml)){
   const doc=new DOMParser().parseFromString(xml,'image/svg+xml')
   const index=catalogue(marksFor(doc))
   if(bindLabels(figure.view,doc,index,model))
    index.rendered='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(new XMLSerializer().serializeToString(doc))
   return index
  }
 }catch{}
 return catalogue({items:[],box:null})
}
export const objectId=(kind,name)=>kind+'|'+name
export function catalogue({items,box}){
 const objects=new Map(),shapes=[],parts=[],nets=[]
 function add(kind,name,i){
  if(!name)return null
  const id=objectId(kind,name)
  if(!objects.has(id)){
   const obj={kind,name,id,indices:[],pins:new Set(),bodyCount:0,title:''}
   objects.set(id,obj)
   if(kind==='ref')parts.push(obj)
   if(kind==='net')nets.push(obj)
  }
  const o=objects.get(id);o.indices.push(i)
  return o
 }
 items.forEach(({net,ref,pin,body,title,grip,nominal},i)=>{
  const component=add('ref',ref,i),signal=add('net',net,i),pad=add('pin',pin,i)
  if(pad){
   component?.pins.add(pad.id)
   signal?.pins.add(pad.id)
   if(pad.indices.length>1&&(ref!==pad.ref||net!==pad.net))pad.ambiguous=true
   Object.assign(pad,{ref,net})
  }else if(component)component.bodyCount++
  const obj=pad||component||signal
  if(!obj)return
  if(!obj.title)obj.title=title
  if(nominal)obj.nominal=nominal
  shapes.push({body,grip,id:obj.id,title:title||obj.name})
 })
 const order=(a,b)=>a.name.localeCompare(b.name,'zh-CN',{numeric:true})
 parts.sort(order);nets.sort(order)
 return {objects,shapes,parts,nets,box}
}
// Only expose an unambiguous, local Circuit.sysml owner on the schematic.
// A pin, a track, a label or an element in the PCB cannot target a parameter.
export function partFor(view,object,model){
 if(view!=='schematic'||object?.kind!=='ref'||object.bodyCount!==1)return
 const hits=model.objects.filter(p=>p.file==='Circuit.sysml'&&p.kind==='part'&&p.name===object.name)
 if(hits.length!==1||!hits[0].key||hits[0].ambiguous)return
 if(object.bindings?.some(key=>key.split('::').slice(0,-1).join('::')!==hits[0].key))return
 return hits[0]
}
export function parametersFor(view,object,model){
 const part=partFor(view,object,model)
 if(!part)return []
 const rows=model.parameters.filter(p=>p.file==='Circuit.sysml'&&p.owner===part.key&&!p.ambiguous)
 return new Set(rows.map(p=>p.key)).size===rows.length?rows:[]
}
// Only committed, explicitly bound numeric labels may override the visible
// copy. Preserve the downloaded bytes and the archived value for inspection.
export function bindLabels(view,doc,index,model){
 if(view!=='schematic'||!index.parts.length)return false
 const labels=doc.querySelectorAll('text[data-parameter][data-ref]')
 if(labels.length>5000)return false
 const bindings=[]
 for(const node of labels){
  if(node.children.length||node.closest('defs,clipPath,symbol,mask,pattern,[transform]'))continue
  const ref=index.objects.get(objectId('ref',node.getAttribute('data-ref')))
  if(!ref)continue
  const key=node.getAttribute('data-parameter')
  ref.bindings??=[]
  ref.bindings.push(key)
  bindings.push({node,ref,key})
 }
 let changed=false
 for(const {node,ref,key} of bindings){
  const rows=parametersFor(view,ref,model).filter(p=>p.key===key)
  if(rows.length!==1)continue
  const p=rows[0],v=String(p.value)
  if(!numeric.test(v)||!Number.isFinite(Number(v)))continue
  const unit=p.unit?.split('::').at(-1)||(p.name==='pullOhms'?'Ω':p.name==='loadPF'?'pF':'')
  const label=unit==='Ω'&&Number(v)>=1000&&Number.isSafeInteger(+v)?v/1000+' kΩ':[v,unit].filter(Boolean).join(' ')
  const original=node.textContent.trim()
  if(!original||original===label||label.length>32)continue
  ref.labels??=new Map()
  ref.labels.set(key,{original,label})
  node.textContent=label
  changed=true
 }
 return changed
}
export function artwork(figure,index){
 const {shapes,box}=index
 const overlay=shapes.length?`<svg class="ld-overlay" viewBox="${box.join(' ')}" role="group" aria-label="当前图纸对象">
  ${shapes.map(({id,body,grip,title},i)=>`<g class="ld-mark" ${data('spot',i)} ${data('object',id)}
   aria-label="${E(title)}"><title>${E(title)}</title>${body}${grip?'<g class="ld-grip">'+grip+'</g>':''}</g>`).join('')}</svg>`:''
 return `<div id="nx-sheet" class="ld-surface" tabindex="0" aria-label="${E(figure.name)}，滚轮缩放，右键拖动画布">
 <div class="ld-world"><img src="${E(index.rendered||'data:image/svg+xml;base64,'+figure.content)}" draggable="false" alt="${E(figure.name)}">${overlay}</div></div>`
}

export function newView(){
 return {x:.5,y:.5,k:1}
}
const clamp=k=>Math.max(.25,Math.min(k,24))
// Same pointer-relative zoom as the standalone NRTS canvas. Coordinates
// here are fractions of the document, independent of the panel width.
export function zoomAt(camera,ratio,dx,dy){
 const k=clamp(camera.k*ratio)
 return {x:camera.x+dx*(1/camera.k-1/k),y:camera.y+dy*(1/camera.k-1/k),k}
}
export function bindCanvas(doc,select,contextMenu){
 const host=document.getElementById('nx-sheet'),world=host.querySelector('.ld-world')
 const marks=[...world.querySelectorAll('.ld-mark')]
 const img=world.querySelector('img')
 const output=document.getElementById('nx-zoom-label')
 let width=1,height=1,drag
 function paint(){
  const {x,y,k}=doc.camera
  world.style.transform=`translate(${host.clientWidth/2-x*width*k}px,${host.clientHeight/2-y*height*k}px) scale(${k})`
  output.textContent=Math.round(k*100)+'%'
 }
 function resize(){
  if(!host.clientWidth||!host.clientHeight)return
  const [,,w,h]=doc.index.box||[0,0,img.naturalWidth||1,img.naturalHeight||1]
  const base=.94*Math.min(host.clientWidth/w,host.clientHeight/h)
  width=base*w;height=base*h
  world.style.width=width+'px';world.style.height=height+'px'
  paint()
 }
 const size=new ResizeObserver(resize)
 size.observe(host);img.onload=resize;resize()
 function zoom(step,e){
  const rect=host.getBoundingClientRect()
  const x=e?(e.clientX-rect.left-rect.width/2)/width:0
  const y=e?(e.clientY-rect.top-rect.height/2)/height:0
  doc.camera=step?zoomAt(doc.camera,Math.pow(1.2,step),x,y):newView()
  paint()
 }
 function focus(large=false){
  const picked=doc.index.objects.get(doc.selected)
  if(!picked||!doc.index.box||!width||!height)return
  const [x0,y0,w,h]=doc.index.box
  let x1=Infinity,y1=Infinity,x2=-Infinity,y2=-Infinity
  for(const i of picked.indices){
   const r=marks[i].getBBox()
   x1=Math.min(x1,r.x);y1=Math.min(y1,r.y);x2=Math.max(x2,r.x+r.width);y2=Math.max(y2,r.y+r.height)
  }
  if(![x1,y1,x2,y2].every(Number.isFinite))return
  const fit=Math.min(host.clientWidth*w/(width*(x2-x1||w/100)),host.clientHeight*h/(height*(y2-y1||h/100)))
  doc.camera={x:((x1+x2)/2-x0)/w,y:((y1+y2)/2-y0)/h,k:large?Math.min(10,Math.max(1,fit*.72)):doc.camera.k}
  paint()
 }
 function highlight(){
  const obj=doc.index.objects.get(doc.selected)
  const chosen=new Set(obj?.indices)
  const fixed=new Set(doc.index.objects.get(doc.highlighted)?.indices)
  world.classList.toggle('ld-highlight-net',!!fixed.size||obj?.kind==='net')
  marks.forEach((node,i)=>{
   node.classList.toggle('ld-hot',chosen.has(i)||fixed.has(i))
   node.classList.toggle('ld-current',!!fixed.size&&doc.selected!==doc.highlighted&&chosen.has(i))
  })
 }
 host.addEventListener('wheel',e=>{
  e.preventDefault()
  if(e.deltaY)zoom(-Math.sign(e.deltaY),e)
 },{passive:false})
 host.oncontextmenu=e=>e.preventDefault()
 host.onpointerdown=e=>{
  if(e.button!==2&&e.button!==1&&e.pointerType!=='touch')return
  e.preventDefault()
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,pos:doc.camera,moved:false,hit:e.target.closest('.ld-mark')?.dataset.object||''}
  host.setPointerCapture(e.pointerId);host.classList.add('ld-moving')
 }
 host.onpointermove=e=>{
  if(!drag||e.pointerId!==drag.id)return
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y
  if(!drag.moved&&Math.hypot(dx,dy)<4)return
  drag.moved=true
  const {x,y,k}=drag.pos
  doc.camera={k,x:x-dx/(width*k),y:y-dy/(height*k)}
  paint()
 }
 host.onpointerup=e=>{
  if(e.pointerId!==drag?.id)return
  if(e.button===2&&!drag.moved)contextMenu(e,drag.hit)
  if(e.pointerType==='touch'&&!drag.moved){
   const hit=document.elementFromPoint(e.clientX,e.clientY)
   select(hit?.closest('.ld-mark')?.dataset.object||'')
  }
  drag=null;host.classList.remove('ld-moving')
 }
 host.onpointercancel=host.onlostpointercapture=()=>{drag=null;host.classList.remove('ld-moving')}
 host.onclick=e=>{
  if(e.button!==0||e.pointerType==='touch')return
  select(e.target.closest('.ld-mark')?.dataset.object||'')
 }
 host.ondblclick=e=>{if(e.button===0&&e.target.closest('.ld-mark'))focus(true)}
 highlight()
 return {zoom,focus,highlight,dispose(){img.onload=null;size.disconnect()}}
}
