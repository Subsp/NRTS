import {S,E,I,data,button,head,can,ver} from './ui.js'
import {hasLayout} from './board-probe.js'
import {canChange,location,pageBtn} from './station.js'
import {measureUnit} from './interconnect.js'
import {objectId,parametersFor,partFor} from './eda-artwork.js'

export const tool=(op,title,icon,key='',more='')=>`<button type="button" data-draw="${op}" ${data('key',key)}
 aria-label="${E(title)}" title="${E(title)}" ${more}>${I(icon,16)}</button>`
export const command=(op,label,icon,key='',more='')=>`<button type="button" data-draw="${op}" ${data('key',key)} ${more}>${icon?I(icon,15):''}${E(label)}</button>`
const flag=(op,key,title,current)=>command(op,title,'',key,`aria-pressed="${key===current}"`)
const groups={ref:'元件',net:'网络'}
export const titleOf=(d,o)=>o.kind==='pin'?(d.view==='board'?'焊盘':'引脚'):groups[o.kind]
const iconFor={ref:'board',net:'route',pin:'pin'}
export const refName=d=>d.view==='board'?'PCB':'原理图'
const fold=(title,inside)=>`<details class="ld-group" open><summary>${I('down',13)}${E(title)}</summary>${inside}</details>`
export const selected=d=>d.index.objects.get(d.selected)

function tree(d){
 const file=(kind,title,icon,name)=>`<button type="button" data-doc="${kind}" title="双击打开 ${name}"
  aria-current="${kind===d.view?'page':'false'}">${I(icon,16)}<span>${title}</span><small>${name}</small></button>`
 const docs=(hasLayout('schematic')?file('schematic','原理图','circuit','Schematic.svg'):'')+
   (hasLayout()?file('board','PCB','pcb','Board.svg'):'')
 return `<div class="ld-project">${fold('工程设计',`<div class="ld-root" title="${E(S.doc.project.name)}">${I('box',16)}
  <b>${E(S.doc.project.name)}</b></div><div class="ld-files">${docs}</div>`)}
  ${fold('工程原件',button('source','Circuit.sysml','source','',data('file','Circuit.sysml'))+
   (S.doc.revision.summary.board?pageBtn('board','板图追线','route'):'')+
   pageBtn('files','全部原件','files'))}</div>`
}
function entry(d,o,sub=false){
 const text=sub&&d.left==='ref'?o.net:''
 const detail=o.kind==='pin'?text: o.pins.size||''
 return `<button type="button" class="ld-item" ${data('entry',o.id)} aria-pressed="${d.selected===o.id}"
  title="${E(o.title||o.name)}">${I(iconFor[o.kind],14)}<span>${E(o.name)}</span>${detail&&detail!==o.name?`<small>${E(detail)}</small>`:''}</button>`
}
export function items(d){
 const all=d.left==='ref'?d.index.parts:d.index.nets
 const q=d.search.trim().toLowerCase()
 const matches=new Map()
 const hit=o=>[o.name,o.title,o.net].join(' ').toLowerCase().includes(q)
 const rows=q?all.filter(o=>{
  if(hit(o))return true
  const pins=[...o.pins].filter(id=>hit(d.index.objects.get(id)))
  if(pins.length)matches.set(o.id,pins)
  return !!pins.length
 }):all
 const label=groups[d.left]
 const shown=rows.slice(0,d.limit)
 if(!rows.length)return `<p class="ld-empty">${q?'没有匹配项':'此文件没有可定位的'+label+'标记'}</p>`
 const list=shown.map(o=>{
  const pins=matches.get(o.id)??[...o.pins]
  const open=q?(d.searchOpen.get(o.id)??(matches.has(o.id)||d.open.has(o.id))):d.open.has(o.id)
  return `<div class="ld-line">${o.pins.size?tool('unfold',(open?'收起':'展开')+o.name,open?'down':'right',o.id,`aria-expanded="${open}"`):'<i></i>'}
    ${entry(d,o)}</div>${open?`<div class="ld-children">${pins.map(id=>entry(d,d.index.objects.get(id),true)).join('')}</div>`:''}`
 }).join('')
 return `<div class="ld-count">${label} (${rows.length})</div>${list}${rows.length>shown.length?
  command('more','显示更多','down','','class="ld-more"'):''}`
}
export function leftContents(d){
 if(d.left==='tree')return tree(d)
 return `<label class="ld-search">${I('search',15)}<input id="ld-search" type="search" maxlength="150" autocomplete="off"
  aria-label="查找${groups[d.left]}" placeholder="查找${d.left==='ref'?'位号':'网络'}或${d.view==='board'?'焊盘':'引脚'}" value="${E(d.search)}"></label>
  <div id="ld-items" class="ld-list">${items(d)}</div>`
}
export function explorer(d){
 const tabs=[['tree','工程'],['ref','元件'],['net','网络']]
 return `<aside id="ld-explorer" aria-label="工程设计">
 <div class="ld-tabs">${tabs.map(([id,name])=>flag('left',id,name,d.left)).join('')}<span class="grow"></span>${tool('sidebar','收起左侧面板  [','left')}</div>
 <div id="ld-left-content">${leftContents(d)}</div></aside>`
}

const prop=(name,value)=>`<div class="ld-prop"><span>${E(name)}</span><div>${value}</div></div>`
const value=(name,v)=>prop(name,E(v))
const fields={nominal:'标称值',componentType:'元件类型',labelText:'名称',pullOhms:'上拉电阻',loadPF:'负载电容'}
function parameter(d,p){
 const label=Object.hasOwn(fields,p.name)?fields[p.name]:p.name
 const unit=measureUnit(p)||(p.name==='pullOhms'?'Ω':p.name==='loadPF'?'pF':'')
 const editable=p.editable&&canChange(p.key)
 const amount=d.drafts.get(p.key)??String(p.value)
 const field=editable?`<input type="text" maxlength="256" autocomplete="off" ${data('param',p.key)}
 aria-label="${E(label)}" title="${E(p.key)}" value="${E(amount)}">`:`<b title="${E(p.key)}">${E(p.value)}</b>`
 return prop(label,`<div class="ld-edit">${field}${unit?`<small>${E(unit)}</small>`:''}</div>`)
}
export function modelRows(d){
 return parametersFor(d.view,selected(d),S.doc.index)
}
export function edits(d){
 return modelRows(d).filter(p=>p.editable&&canChange(p.key)&&d.drafts.has(p.key)&&d.drafts.get(p.key).trim()!==String(p.value))
}
function modelSection(d){
 const rows=modelRows(d)
 if(!rows.length){
  const part=partFor(d.view,selected(d),S.doc.index)
  return part?fold('模型声明',`<div class="ld-actions">${location(part)}</div>`):''
 }
 const enabled=rows.some(p=>p.editable&&canChange(p.key))
 const fork=!enabled&&head()&&can('branch')&&rows.some(p=>p.editable)
 const options=enabled?command('undo-fields','还原','restore')+
  command('preview','预演修改','play','','class="major"'+(edits(d).length?'':' disabled')):
  fork?button('fork','新建方案修改','branches','major'):''
 return fold('模型属性',rows.map(p=>parameter(d,p)).join('')+`<div class="ld-actions">${location(rows[0])}
 <span class="grow"></span>${options}</div>`)
}
function linked(d,name,kind,key){
 const obj=d.index.objects.get(objectId(kind,key))
 return obj?prop(name,command('jump',key,'',obj.id,'class="ld-link"')):value(name,key||'—')
}
function connections(d,o){
 const pins=[...o.pins].map(k=>d.index.objects.get(k))
 if(!pins.length)return ''
 const pinTitle=d.view==='board'?'焊盘':'引脚'
 return fold(pinTitle+' ('+pins.length+')',pins.map(p=>prop(p.name,
   `<div class="ld-pin-row"><span>${E(p.ambiguous?'待核对':p.net||'—')}</span>
   ${tool('jump','定位 '+p.name,'pin',p.id)}</div>`)).join(''))
}
export function properties(d){
 const o=selected(d)
 if(!o)return fold(refName(d)+'属性',
  value('工程',S.doc.project.name)+value('文档',d.name)+value('版本',ver(S.r))+value('类型','存档图纸')+
  (d.index.objects.size?value('元件',d.index.parts.length)+value('网络',d.index.nets.length):''))+
  (!d.index.objects.size?'<p class="ld-empty">此图没有可选对象，支持缩放和平移。</p>':'')
 let body=''
 if(o.kind==='ref'){
  const parts=o.title.split(/\s+·\s+/u)
  body=value('位号',o.name)
  if(parts[0]===o.name){
   if(parts[1])body+=value('名称',parts[1])
   if(parts[2]&&!o.labels)body+=value('图纸标注',parts.slice(2).join(' · '))
  }
  if(o.nominal&&o.bodyCount===1&&!parts[2]&&!o.labels)body+=value('图纸标注',o.nominal)
  for(const {original,label} of o.labels?.values()||[])body+=value('原件标注',original)+value('当前标注',label)
 }else if(o.kind==='net'){
  body=value('网络名称',o.name)+value('图中连接点',o.pins.size)
 }else{
  body=value('编号',o.name)
  if(!o.ambiguous)body+=linked(d,'元件','ref',o.ref)+linked(d,'网络','net',o.net)
  else body+=value('标记','存在同名对象，请核对原件')
 }
 return fold(titleOf(d,o)+'属性',body)+modelSection(d)+connections(d,o)+
  (canAsk()?`<div class="ld-actions">${command('ask-about','询问工程助手','assistant')}</div>`:'')
}
export const canAsk=()=>can('export')&&head()&&S.session.electronicsExport
export function lower(d){
 const files=S.doc.revision.files
 const binding=['Board.epro2','Circuit.sysml','handoff.json'].every(k=>files[k])&&head()&&S.doc.branch.state==='open'
 const content=d.bottom==='checks'?`<div class="ld-actions">${button('checks','本版判据','shield')}
 ${binding?button('open-binding','核对逐脚绑定','pin'):''}
 ${pageBtn('bench','电路试验','circuit')}${S.session.archiveInstalled?pageBtn('electronics','规则检查','shield'):''}</div>`:
 `<div class="ld-log">${I('check',15)} ${E(d.name)}　·　${E(ver(S.r))}　·　图纸摘要与版本清单一致
 <code title="${E(d.sha)}">${E(d.sha.slice(0,12))}</code></div>`
 return `<div class="ld-tabs">${flag('bottom','log','日志',d.bottom)}${flag('bottom','checks','检查',d.bottom)}
 <button id="ld-pending" data-draw="pending" hidden></button><span class="grow"></span><span class="ld-hint">滚轮缩放　右键平移</span>
 ${tool('lower',d.bottom?'收起底部面板  \\':'展开底部面板  \\',d.bottom?'down':'up')}</div>${d.bottom?content:''}`
}
export function toolbar(d){
 return `<div class="ld-tools">
 ${tool('sidebar','左侧面板  [','sideLeft','','id="ld-left-toggle"')}
 <i></i>${tool('zoom','缩小','minus','-1')}<output id="nx-zoom-label">100%</output>
 ${tool('zoom','放大','plus','1')}${tool('zoom','适应全部  K','fit','0')}
 ${tool('fit-item','适应选中','scan','','data-needs-selection')}
 ${tool('highlight',d.view==='board'?'高亮网络  H':'高亮网络  Shift + H','route','','id="ld-highlight"')}
 ${tool('clear',d.view==='board'?'取消全部高亮  Shift + H':'取消全部高亮  Esc','close','','id="ld-clear"')}
 <span class="grow"></span><small>${I('lock',13)} ${d.index.rendered?'模型标注 · 原件只读':'存档图纸'}</small>
 ${tool('inspector','右侧面板  ]','sideRight','','id="ld-right-toggle"')}
 </div>`
}
export function dockTabs(d){
 return `<div class="ld-tabs" id="ld-dock-tabs">${flag('right','properties','属性',d.right)}${flag('right','ai','工程助手',d.right)}
 <span class="grow"></span>${tool('hide','收起右侧面板  ]','right','','data-eda="close"')}</div>`
}
