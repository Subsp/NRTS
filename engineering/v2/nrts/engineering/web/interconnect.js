import {S,E,icons,data,last} from './ui.js'
import {context,name} from './station.js'
import {unit,display} from './graph.js'
import {wireFinding} from './relation-index.js'

const titles={source:'采集源',converter:'转换器',recorder:'记录器',camera:'相机',Camera:'相机',processor:'处理器',fan:'风扇',
 width:'有效宽度',height:'图像高度',paddedWidth:'接收宽度',sampleBits:'采样位宽',capacityBits:'记录容量',lanes:'通道数',queueSize:'队列深度',
 availableWatts:'供电能力',demandWatts:'所需功率'}
export function readableKey(v){
 const k=typeof v==='string'?v:v?.key||''
 if(k==='PowerBudget::source')return '供电源'
 return unquote((/^(AcquisitionRig|PowerBudget|Imaging)::/.test(k)&&titles[name(k)])||display(v))
}
export const symbolFor=k=>/camera|source|sensor|相机|传感器/i.test(name(k))&&!/power/i.test(k)?'camera':/storage|recorder|memory|缓存|记录器/i.test(name(k))?'storage':/supply|power|电源|时钟/i.test(k)?'pulse':'board'
export const measureUnit=p=>unit(p)||(/Watts$/.test(p.name)?'W':'')
function cut(text,max=16){
 let used=0,out=''
 for(const ch of String(text)){
  used+=ch.charCodeAt(0)>255?1.7:1
  if(used>max)return out+'…'
  out+=ch
 }
 return out
}
export function findingTitle(rule){
 if(rule.status==='unknown')return rule.label+' · 未决'
 if(rule.status!=='fails')return rule.label
 if(rule.op==='='&&rule.key&&rule.other&&!rule.shift&&!rule.parts?.length&&last(rule.key)===last(rule.other)){
  return readableKey(rule.key)+'不一致'
 }
 return rule.label+' · 未通过'
}
function issueLabel(rule){
 if(rule.status!=='fails')return '参数待核对'
 if(rule.op==='='&&rule.left!=null&&rule.right!=null&&(String(rule.left)+rule.right).length<9)return rule.left+' ≠ '+rule.right
 return '参数差异'
}
const svgLabel=(x,y,value,css='',anchor='start',max=18)=>`<text x="${x}" y="${y}" class="${css}" text-anchor="${anchor}">${E(cut(value,max))}</text>`
const theme=`.wi{font:13px "Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;fill:#2a3a46}.wi .m{font:12px Menlo,Consolas,monospace;fill:#50657a}.wi .title{font-weight:650;font-size:16px}.wi .wire{stroke:#61798e;stroke-width:1.6;fill:none}.wi .node{fill:#fff;stroke:#889cae;stroke-width:1.2}.wi .cap{fill:#edf2f6;stroke:#889cae}.wi .lit .node{stroke:#b48514;stroke-width:1.8}.wi .lit .cap{fill:#ffe58a;stroke:#c7a036}.wi .hot .wire,.wi .connection:hover .wire{stroke:#2274b0;stroke-width:2.5}.wi .port rect{fill:white;stroke:#56718b;stroke-width:1.6}.wi .port.hot rect,.wi .port:hover rect{fill:#ffda55;stroke:#a0710e}.wi .hot text{fill:#145da1}.wi .bad .wire{stroke:#cd442f;stroke-width:2.4}.wi .bad text,.wi .bad{fill:#be412c}.wi [data-do]{cursor:pointer;outline:none}.wi [data-do]:focus-visible .node,.wi [data-do]:focus-visible rect,.wi [data-do]:focus-visible .wire{stroke:#145da1;stroke-width:3}.wi .param:hover rect{fill:#fff0b9}.wi .hit{fill:none;stroke:transparent;stroke-width:18}.wi .minor{fill:#677f91;font-size:12px}.wi .border{fill:#f4f8fa;fill-opacity:.64;stroke:#90a7b9;stroke-dasharray:6 5}`
// Label and route only model-declared endpoints. The secondary channels
// distinguish cross-group routing on screen, never physical copper traces.
const unquote=s=>String(s||'').replace(/^'|'$/g,'')
const groupedTheme=`.wi .cluster{fill:#f2f6f9;fill-opacity:.60;stroke:#b4c3ce;stroke-dasharray:5 4}.wi .group button{cursor:pointer}.wi .group:hover .cluster,.wi .group.lit .cluster{fill:#fff6d8;stroke:#d8a22b}.wi .aux .wire{stroke:#258476;stroke-dasharray:5 2}.wi .connection:focus .wire{stroke-width:3}.wi .connection.bad .wire{stroke:#bf3e27}.wi .group .title{font-size:15px}.wi .groupcard .title{font-size:16px}.wi .groupcard .m{font-size:14px}.wi .groupcard .param text{font-size:14px}.wi .connection .overlay{font-size:14px}.wi .connection.bad .overlay{font-size:15px;font-weight:bold}.wi .groupcard .foldmark{fill:#6b8294}.wi .connection .overlay{stroke:#fcfdfe;stroke-width:5px;paint-order:stroke fill}.wi .glow .wire{stroke:#347fb3;stroke-width:2.2}.wi .glow.bad .wire{stroke:#bf3e27}`
function groupedContent(plan,selected,active){
 const {width,height,w,groups,edges,cards,owners}=plan
 const model=context()
 const selectedGroup=groups.find(g=>g.n.id===selected)
 const focus=cards.get(selected)||owners.get(selected)||[...cards.values()].find(c=>[...c.east,...c.west,...c.north,...c.south,...c.free].some(p=>p.id===selected))
 const groupSvg=groups.map(g=>{
  const action=g.folded?'展开':'折叠',nameText=unquote(name(g.n.fqn))
  return `<g class="group ${selectedGroup===g?'lit':''}">
   <g role="button" tabindex="0" data-do="top-here" ${data('id',g.n.id)} aria-label="${E(nameText)}">
    <title>${E(g.n.fqn)}</title><rect class="cluster" x="${g.x}" y="${g.y}" width="${g.w}" height="${g.h}" rx="4"/>
    ${svgLabel(g.x+14,g.y+23,nameText,'title','start',15)}</g>
   <g tabindex="0" role="button" data-do="top-group" ${data('id',g.n.id)} aria-label="${E(action+nameText)}" aria-expanded="${!g.folded}">
    <title>${E(action+nameText)}</title><rect x="${g.x+g.w-34}" y="${g.y+6}" width="24" height="23" rx="2" stroke="#b2c0ca" fill="white"/>
    <path d="M${g.x+g.w-28} ${g.y+17.5}h12${g.folded?'m-6 -6v12':''}" stroke="#566e82" stroke-width="1.8"/></g></g>`
 }).join('')
 const links=edges.map(e=>{
  const {a,b,wire,path}=e
  const mark=e.i===active||selected===e.from.id||selected===e.to.id
  const direct=focus&&(a===focus||b===focus)
  const bad=wireFinding(model,wire)
  const d='M'+path.map(x=>x.join(' ')).join('L')
  const attrs=bad?`data-do="qi-open" data-rule="${bad.id}"`:`data-do="nx-pair" ${data('left',wire.a.owner)} ${data('right',wire.b.owner)}`
  const title=wire.rel.key+' · '+e.from.fqn+' / '+e.to.fqn
  const attrLabel=bad?'检查并修改 '+bad.rule.label:'对照 '+wire.rel.key
  const t=e.label,label=bad?issueLabel(bad.rule):unquote(wire.rel.name||last(wire.rel.key))
  const end=path.at(-1),prior=[...path].reverse().find(p=>p[0]!==end[0]||p[1]!==end[1])
  const angle=prior?Math.atan2(end[1]-prior[1],end[0]-prior[0])*180/Math.PI:0
  return `<g class="connection ${e.kind==='bus'?'aux':''} ${mark?'hot':direct?'glow':''} ${bad?'bad':''}" role="button" tabindex="0" ${attrs} ${data('wire',wire.rel.key)} aria-label="${E(attrLabel)}">
   <title>${E(title)}</title><path d="${d}" class="hit"/><path d="${d}" class="wire"/>
   ${wire.rel.directed?`<path transform="translate(${end.join(' ')}) rotate(${angle})" d="M-17 -5L-6 0L-17 5Z" fill="#526a80"/>`:''}
   ${t?svgLabel(t[0],t[1],label,'m overlay',t[2],11):''}</g>`
 }).join('')
 const cardSvg=[...cards.values()].map(c=>{
  const {x,y,n,body}=c,k=n.fqn,h=c.height,bad=c.bad.length
  const port=(p,side)=>{
   const [px,py]=c.xy(side,p),west=side==='west',east=side==='east'
   const visible=west||east,vertical=!visible&&c[side].length===1&&c.group&&!c.fold
   const path=p.fqn.split('::').slice(c.fold?-2:-1).map(unquote).reverse().join(' · ')
   return `<g tabindex="0" role="button" class="port ${p.id===selected?'hot':''}" data-do="top-here" ${data('id',p.id)} aria-label="${E(p.fqn)}">
    <title>${E(p.fqn)}</title><rect x="${px-4}" y="${py-4}" width="8" height="8" rx="1"/>
    ${visible?svgLabel(px+(west?12:-12),py+4,path,'m',west?'start':'end',c.west.length&&c.east.length?10:21):vertical?svgLabel(px-11,py+(side==='north'?-8:17),path,'m','end',11):''}</g>`
  }
  const params=c.params.map(p=>({p,bad:c.bad.some(v=>v.keys.includes(p.key))})).sort((a,b)=>Number(b.bad)-Number(a.bad))
  return `<g class="groupcard ${focus===c?'lit':''}">
  <g role="button" tabindex="0" data-do="top-here" ${data('id',n.id)} aria-label="${E(k)}">
   <title>${E(k)}</title><rect class="node" x="${x}" y="${y}" width="${w}" height="${h}" rx="4"/>
   <path class="cap" d="M${x} ${y+33}v-29q0-4 4-4h${w-8}q4 0 4 4v29Z"/>
   <path d="${icons[symbolFor(k)]}" transform="translate(${x+10} ${y+8}) scale(.76)" stroke="#384c59" fill="none" stroke-width="1.7"/>
   ${svgLabel(x+36,y+22,readableKey(k),'title','start',16)}
   ${bad?`<circle cx="${x+w-16}" cy="${y+16}" r="8" fill="#c74630"/><text x="${x+w-16}" y="${y+21}" fill="white" text-anchor="middle">!</text>`:''}
   ${c.free.length?svgLabel(x+13,y+h-10,c.free.length+' 个未连接端口','minor'):''}
   ${c.fold?svgLabel(x+12,y+h-10,'已折叠 · '+c.group.hidden+' 条内部连接','minor','start',35):''}</g>
  ${['west','east','north','south'].flatMap(side=>c[side].map(p=>port(p,side))).join('')}
  ${params.slice(0,3).map(({p,bad},i)=>{
   const yy=y+36+body+i*24
   const rule=model.inRules.get(p.key)?.find(v=>v.rule.status!=='holds')||model.inRules.get(p.key)?.[0]
   return `<g role="button" tabindex="0" class="param ${bad?'bad':''}" aria-label="${E(p.key)}" data-do="qi-open" ${data('key',p.key)} ${rule?data('rule',rule.id):''}>
    <title>${E(p.key+' · '+p.value)}</title><rect x="${x+7}" y="${yy}" width="${w-14}" height="24" fill="${bad?'#fff0ea':i%2?'white':'#f3f7fa'}" rx="2"/>
    ${svgLabel(x+13,yy+17,readableKey(p),'','start',14)}${svgLabel(x+w-13,yy+17,p.value+' '+measureUnit(p),'m','end',10)}</g>`
   }).join('')}</g>`
 }).join('')
 return `<style>${theme+groupedTheme}</style><g class="wi"><rect x="5" y="23" width="${width-10}" height="${height-36}" rx="5" class="border"/>
 <rect x="26" y="10" fill="#fcfdfe" width="248" height="26"/>${svgLabel(35,28,S.doc.project.name,'title','start',23)}
 ${svgLabel(width-28,45,plan.count+' 部件  /  '+plan.connections+' 条连接','m','end',30)}
 ${groupSvg}${links}${cardSvg}</g>`
}
function content(plan,selected,active){
 if(plan.groups)return groupedContent(plan,selected,active)
 const {width,height,w,edges,cards}=plan
 const model=context(),focus=Array.from(cards.values()).find(c=>c.n.id===selected||[...c.west,...c.east,...c.free].some(p=>p.id===selected)||c.params.some(p=>p.key===selected))
 const links=edges.map(e=>{
  const {left,right,l,r,wire}=e
  const a=left.portY(left.east,l),b=right.portY(right.west,r),x=left.x+w,t=right.x
  const layer=edges.filter(v=>v.left.level===left.level)
  const track=x+26+(plan.dx-52)*(layer.indexOf(e)+1)/(layer.length+1)
  const d=`M${x} ${a}H${track}V${b}H${t}`
  const mark=active===e.i||selected===l.id||selected===r.id||focus===left||focus===right
  const bad=wireFinding(model,wire)
  const label=wire.rel.name||last(wire.rel.key),text=bad?issueLabel(bad.rule):label
  const mid=x+(t-x)/2,y=(a+b)/2-13
  const attrs=bad?`data-do="qi-open" data-rule="${bad.id}"`:`data-do="nx-pair" ${data('left',left.n.fqn)} ${data('right',right.n.fqn)}`
  return `<g class="connection ${mark?'hot':''} ${bad?'bad':''}" role="button" tabindex="0" ${attrs} ${data('wire',wire.rel.key)} aria-label="${E(bad?bad.rule.label:'对照 '+wire.rel.key)}">
  <title>${E(wire.rel.key+' · '+l.fqn+' / '+r.fqn)}</title><path class="hit" d="${d}"/><path class="wire" d="${d}"/>
  ${wire.rel.directed?`<path d="${wire.a.owner===left.n.fqn?'M'+(t-14)+' '+(b-5)+'l9 5-9 5Z':'M'+(x+14)+' '+(a-5)+'l-9 5 9 5Z'}" fill="#526a80"/>`:''}
  ${Math.abs(a-b)<18||layer.length===1?`<rect x="${mid-43}" y="${y-11}" width="86" height="19" fill="${bad?'#fff0ea':'#f7fafc'}" rx="3"/>${svgLabel(mid,y+4,text,'m','middle',10)}`:''}</g>`
 }).join('')
 const cardsSvg=[...cards.values()].map(c=>{
  const k=c.n.fqn,title=readableKey(k),label=title!==name(k)?name(k):'部件'
  const x=c.x,y=c.y,h=c.height
  const port=(n,side,left)=>{
   const point=left?x:x+w,v=c.portY(side,n)
   return `<g tabindex="0" role="button" class="port ${n.id===selected?'hot':''}" data-do="top-here" ${data('id',n.id)} aria-label="${E(n.fqn)}">
   <title>${E(n.fqn)}</title><rect x="${point-4.5}" y="${v-4.5}" height="9" width="9" rx="1"/>
   ${svgLabel(point+(left?14:-14),v+4,name(n.fqn),'m',left?'start':'end',14)}</g>`
  }
  const sy=y+44+Math.max(74,c.rows*35+12)
  const params=c.params.map(p=>({p,bad:c.bad.some(v=>v.keys.includes(p.key))})).sort((a,b)=>Number(b.bad)-Number(a.bad))
  return `<g class="${c===focus?'lit':''}">
  <g role="button" tabindex="0" data-do="top-here" ${data('id',c.n.id)} aria-label="${E(k)}">
  <title>${E(k)}</title><rect class="node" x="${x}" y="${y}" width="${w}" height="${h}" rx="4"/>
  <path class="cap" d="M${x} ${y+39}v-35q0-4 4-4h${w-8}q4 0 4 4v35Z"/>
  <path d="${icons[symbolFor(k)]}" transform="translate(${x+11} ${y+10}) scale(.8)" stroke="#384c59" fill="none" stroke-width="1.7"/>
  ${svgLabel(x+39,y+25,title,'title','start',13)}${svgLabel(x+w-13,y+24,label,'m','end',10)}
  ${c.free.length?svgLabel(x+14,y+h-12,c.free.length+' 个未连接端口','minor'):''}</g>
  ${c.west.map(n=>port(n,c.west,true)).join('')}${c.east.map(n=>port(n,c.east,false)).join('')}
  ${params.slice(0,4).map(({p,bad},i)=>{
   const yy=sy+i*28,rule=model.inRules.get(p.key)?.find(v=>v.rule.status!=='holds')||model.inRules.get(p.key)?.[0]
   return `<g role="button" tabindex="0" class="param ${bad?'bad':''}" aria-label="${E(p.key)}" data-do="qi-open" ${data('key',p.key)} ${rule?data('rule',rule.id):''}>
   <title>${E(p.key+' · '+p.value)}</title><rect x="${x+8}" y="${yy}" fill="${bad?'#fff0ea':i%2?'#fff':'#f3f7fa'}" width="${w-16}" height="28" rx="2"/>
   ${svgLabel(x+16,yy+19,readableKey(p),'','start',13)}${svgLabel(x+w-16,yy+19,p.value+' '+measureUnit(p),'m','end',12)}</g>`
  }).join('')}</g>`
 }).join('')
 return `<style>${theme}</style><g class="wi"><rect x="13" y="30" width="${width-26}" height="${height-45}" rx="6" class="border"/>
 <rect x="29" y="16" fill="#fcfdfe" width="230" height="25"/>${svgLabel(40,35,S.doc.project.name,'title','start',20)}
 ${svgLabel(width-34,55,cards.size+' 部件  /  '+edges.length+' 条连接','m','end',30)}${links}${cardsSvg}</g>`
}
function mountParts(host,plan,desk){
 const {width,height}=plan,view=desk.overview||(desk.overview={k:1,x:0,y:0})
 let id=desk.selected,edge=desk.lineIndex
 host.innerHTML=`<svg id="wi-map" xmlns="http://www.w3.org/2000/svg" role="group" aria-label="部件与端口互连图"></svg>
 <div class="wi-legend"><i></i>已有连接 <i></i>选中链路${plan.edges.some(e=>wireFinding(context(),e.wire))?'<i class="warn"></i>两端参数待核对':''}${plan.groups?'<i class="aux"></i>跨组通道':''}</div>`
 const svg=host.querySelector('svg'),percent=document.querySelector('#map-percent')
 const show=()=>{
  const ratio=svg.clientWidth/Math.max(1,svg.clientHeight)||1
  const w=Math.max(width,height*ratio)/view.k,h=w/ratio
  svg.setAttribute('viewBox',[(width-w)/2-view.x,(height-h)/2-view.y,w,h].join(' '))
  if(percent)percent.textContent=Math.round(view.k*100)+'%'
 }
 const draw=()=>{svg.innerHTML=content(plan,id,edge);show()}
 const fit=()=>{Object.assign(view,{k:1,x:0,y:0});show()}
 const zoom=(factor,pointer)=>{
  const k=Math.min(4,Math.max(.55,view.k*factor))
  if(pointer){
   const rect=svg.getBoundingClientRect(),v=svg.viewBox.baseVal
   const scale=view.k/k-1
   if(rect.width&&rect.height){
    view.x+=((pointer.clientX-rect.left)/rect.width-.5)*v.width*scale
    view.y+=((pointer.clientY-rect.top)/rect.height-.5)*v.height*scale
   }
  }
  view.k=k;show()
 }
 let down
 svg.onpointerdown=e=>{
  if(e.button||e.target.closest('[data-do]'))return
  const ratio=svg.viewBox.baseVal.width/Math.max(1,svg.clientWidth)
  down={x:e.clientX,y:e.clientY,dx:view.x,dy:view.y,ratio}
  svg.setPointerCapture(e.pointerId)
 }
 svg.onpointermove=e=>{
  if(!down||!svg.hasPointerCapture(e.pointerId))return
  view.x=down.dx+(e.clientX-down.x)*down.ratio;view.y=down.dy+(e.clientY-down.y)*down.ratio;show()
 }
 svg.onlostpointercapture=()=>{down=null}
 svg.onwheel=e=>{
  if(e.ctrlKey||e.metaKey||!e.deltaY)return
  e.preventDefault()
  const delta=e.deltaMode?Math.sign(e.deltaY)*90:e.deltaY
  zoom(Math.exp(-Math.max(-105,Math.min(105,delta))*.0016),e)
 }
 const resize=new ResizeObserver(show);resize.observe(host);draw()
 return {fit,zoom,dispose:()=>resize.disconnect(),mark:(node,index)=>{id=node;edge=index;draw()},focus:n=>{
   const c=plan.cards.get(n)||plan.cards.get(desk.by.get(n)?.parent)||plan.owners?.get(n)
   if(!c)return
   const v=svg.viewBox.baseVal
   if(c.x<v.x||c.x+plan.w>v.x+v.width||c.y<v.y||c.y+c.height>v.y+v.height){
    Object.assign(view,{x:width/2-c.x-plan.w/2,y:height/2-c.y-c.height/2});show()
   }
  },download:()=>{
   const blob=new Blob([`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">${svg.innerHTML}</svg>`],{type:'image/svg+xml'})
   const a=document.createElement('a'),url=URL.createObjectURL(blob)
   a.href=url;a.download='互连图.svg';a.click();setTimeout(()=>URL.revokeObjectURL(url),5000)
  }}
}
export {mountParts}
