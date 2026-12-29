
// The two views use different identities (index keys vs diagram occurrences).
// Join only by actual parent and endpoint ids, never by the lettering on a drawing.
import {E,fmt} from './ui.js'
const rawName=n=>(n?.name||n?.fqn||'').split('::').pop().replace(/^'|'$/g,'')
const stripTag=s=>s.replace(/_[NTcPg][0-9a-f]{12,16}$/i,'')
const roles={C:'电容',R:'电阻',L:'电感',D:'二极管',LED:'发光二极管',CN:'连接器',J:'连接器',P:'连接器',U:'集成电路',IC:'集成电路',F:'保险丝',Q:'晶体管',SW:'开关',TP:'测试点',OSC:'振荡器',FB:'磁珠',Y:'晶振'}
const defined={DesignScope:'板组定义',UnplacedScope:'独立版图定义',SharedElectricalNet:'多端网络定义',DesignTerminal:'电气端子定义'}
function netUse(code){
 const k=code.toUpperCase()
 const exact={GND:'接地',AGND:'模拟地',DGND:'数字地',VCC:'供电',VDD:'供电',FPGA_TCK:'可编程逻辑测试时钟',FPGA_TDI:'可编程逻辑测试数据输入',FPGA_TDO:'可编程逻辑测试数据输出',FPGA_TMS:'可编程逻辑测试模式选择',DP_AUX_OUT:'显示辅助通道输出'}
 if(Object.hasOwn(exact,k))return exact[k]
 const volts=k.match(/^(?:VCC|VDD)(\d+)V(\d*)$/)
 if(volts)return volts[1]+(volts[2]?'.'+volts[2]:'')+' 伏供电'
 if(/^VCCO_\d+$/.test(k))return '输入输出供电'
 if(/(?:^|_)UART\d*_TX$/.test(k))return '串口发送'
 if(/(?:^|_)UART\d*_RX$/.test(k))return '串口接收'
 if(/(?:^|_)TCK$/.test(k))return '测试时钟'
 if(/^PS_MIO\d+$/.test(k))return '处理系统复用信号'
 if(/^PS_LED\d+$/.test(k))return '处理系统指示灯信号'
 if(/(?:^|_)CLK\d*([_+-]|$)/.test(k))return '时钟信号'
 if(/(?:^|_)TX\d*([_+-]|$)/.test(k))return '发送信号'
 if(/(?:^|_)RX\d*([_+-]|$)/.test(k))return '接收信号'
 if(/[\u3400-\u9fff]/.test(code))return code
 return ''
}
const books=new WeakMap()
export function boardBook(data,summary,source=data){
 if(!data||!summary?.boards?.length)return null
 if(books.has(data))return books.get(data)
 const nodes=data.nodes||data.objects,lines=data.edges||data.links
 const index=!data.nodes,entry=new Map(),groups=[],byLine=new Map(),records=new Map()
 const id=n=>index?n.key:n.id
 for(const n of nodes){
   const name=rawName(n),code=stripTag(name).replace(/^(Scope|Ref|Net|Pin|Type)_/,'')
   const item={id:id(n),n,raw:name,code,owner:index?n.owner:n.parent,nets:[],count:0}
   if(n.ambiguous)continue
   if(entry.has(item.id))return null
   entry.set(item.id,item)
   if(n.kind==='part'&&name.startsWith('Scope_')){
     const info=summary.boards.filter(b=>b.name.replace(/[^a-zA-Z0-9_]/g,'_')===code)
     Object.assign(item,{role:'board',board:item,parts:[],info:info.length===1?info[0]:null})
     item.title=item.info?.assigned?'已归属板组':item.info?'独立版图':'电路版图'
     groups.push(item)
   }else if(Object.hasOwn(defined,name)||name.startsWith('Type_')){
     item.role='definition';item.title=defined[name]||'器件型号定义'
   }
 }
 if(!groups.length)return null
 const modelTypes=new Map()
 for(const d of source.dependencies||[]){
   if(d.basis!=='typing'||!d.source?.split('::').pop().startsWith('Type_'))continue
   const type=stripTag(d.source.split('::').pop()).slice(5)
   modelTypes.set(d.target,modelTypes.has(d.target)?'':type)
 }
 for(const x of entry.values()){
   const scope=entry.get(x.owner)
   if(scope?.role!=='board')continue
   x.board=scope
   if(x.raw.startsWith('Ref_')){
     x.role='part';x.symbol=x.code.match(/^([A-Za-z]+)(?=\d)/)?.[1].toUpperCase()||''
     x.model=modelTypes.get(x.n.fqn||x.n.key)
     // Technical prefixes are hints. A typed connector can also carry a U reference.
     if(/^(WAFER_|CONN_|PZ254V_)/i.test(x.model))x.symbol='J'
     if(/^(Res_|FRC0\d{3})/i.test(x.model))x.symbol='R'
     if(/^CAP_/i.test(x.model))x.symbol='C'
     if(/^BLM\d/i.test(x.model))x.symbol='FB'
     x.title=roles[x.symbol]||'器件（用途待核）'
     if(x.symbol==='U'&&x.model&&!/^(?:SN|TPS|TXS|DS|SI|TPD)\d/i.test(x.model))x.title='器件（用途待核）'
     if(/^TPD\d/i.test(x.model))x.title='保护器件'
     scope.parts.push(x)
   }else if(x.raw.startsWith('Net_')){x.role='net';x.title=netUse(x.code)||'多端网络'}
 }
 for(const x of entry.values()){
   if(x.n.kind!=='port')continue
   const parent=entry.get(x.owner)
   if(!parent?.board)continue
   Object.assign(x,{part:parent,board:parent.board,role:parent.role==='net'?'tap':'pin'})
   x.title=x.role==='tap'?'网络接点':'引脚'
 }
 const take=(item,net)=>{
   if(!item.nets.includes(net))item.nets.push(net)
   item.count++
 }
 let linked=0
 for(const [i,e] of lines.entries()){
   let a=entry.get(index?e.source:e.from),b=entry.get(index?e.target:e.to)
   if(a?.role==='tap')[a,b]=[b,a]
   if(a?.role!=='pin'||!['pin','tap'].includes(b?.role)||a.board!==b.board)continue
   const scope=a.board,branch=b.role==='tap',tr=e.trace
   if(tr&&(tr.kind!==(branch?'branch':'direct')||scope.info&&scope.info.key!==tr.board))continue
   const owner=branch?b.part:null,key=owner?.id??('edge:'+i)
   let net=records.get(key)
   if(!net){
     const code=tr?.net??(owner?.code||stripTag(rawName(e)).replace(/^Net_/,''))
     net={key,owner,code,board:scope,branch,record:tr?.net_record,pins:[],lines:[],use:netUse(code)}
     records.set(key,net);scope.nets.push(net)
   }
   if(tr&&net.record!==tr.net_record)continue
   const wire={i,e,net,a,b,scope}
   net.lines.push(wire);byLine.set(index?e.key:i,wire)
   net.pins.push({pin:a,wire})
   if(!branch)net.pins.push({pin:b,wire})
   take(a,net);take(b,net);take(a.part,net);if(b.part!==a.part)take(b.part,net)
   scope.count++;linked++
 }
 if(!linked)return null
 const sortKey=n=>n.use&&n.branch?0:n.use?1:n.branch?2:3
 const compare=new Intl.Collator('zh-CN',{numeric:true})
 for(const scope of groups){
   scope.nets.sort((a,b)=>sortKey(a)-sortKey(b)||compare.compare(a.code,b.code))
   for(const net of scope.nets){
     const ends=[...new Set(net.pins.map(v=>v.pin.part.title))]
     net.title=net.use||(ends.length===1?ends[0]+'互连':ends.slice(0,2).join('与')+(ends.length>2?'等':'')+'互连')
     if(net.owner){net.owner.title=net.title;net.owner.code=net.code}
     for(const {pin} of net.pins)pin.title=(net.use||'')+'引脚'
   }
   for(const item of scope.parts){
     const names=new Set(item.nets.map(n=>n.use))
     if(names.has('串口发送')&&names.has('串口接收')&&names.size===2)
       item.title=item.symbol==='J'?'串口连接器':'串口收发端'
     else if(names.size&&[...names].every(n=>n.startsWith('可编程逻辑测试'))&&item.title==='连接器')item.title='测试连接器'
     else if(names.size===1&&names.has('时钟信号')&&item.symbol==='C')item.title='时钟信号电容'
     else if(names.size===1&&item.nets[0]?.use.endsWith('供电')&&item.symbol==='C')item.title='供电网络电容'
   }
 }
 const book={groups,entry,byLine,linked,total:lines.length,nodes:nodes.length}
 books.set(data,book)
 return book
}
export function readable(x){
 if(!x?.title)return ''
 return x.title+(x.role==='tap'||x.code===x.title?'':' · '+x.code)
}
export function boardDetail(x){
 if(!x?.role)return ''
 const props=x.role==='board'?[['图中器件',x.parts.length],['模型网络',x.nets.length],['连接',x.count]]:
  x.role==='part'?[['原图位号',x.code],...(x.model?[['型号声明',x.model]]:[]),['关联网络',x.nets.length],['模型连接',x.count]]:
  x.role==='net'?[['网络',x.code],['已绘端点',x.count]]:
  x.role==='pin'?[['所属器件',readable(x.part)],['引脚',x.code]]:
  x.role==='definition'?[['模型声明',x.code]]:x.role==='tap'?[['所属网络',readable(x.part)]]:[]
 return props.length?'<div class="wire-props">'+props.map(([a,b])=>'<span>'+a+'</span><b>'+E(b)+'</b>').join('')+'</div>':''
}
// Keep a complete network together whenever possible. Every visible stub has
// an actual edge and an actual pin. A continuation never creates a new net.
function shared(page){
 const ids=item=>item.pins.map(t=>t.pin.part)
 const unique=page.every(p=>p.pins.length<=4&&p.pins.length===p.net.pins.length&&new Set(ids(p)).size===p.pins.length)
 return unique?ids(page[0]).filter(x=>page.every(p=>ids(p).includes(x))):[]
}
export function sheets(nets,capacity=5,bankLimit=4){
 const pages=[]
 let page=[],rows=0
 function flush(){if(page.length)pages.push(page);page=[];rows=0}
 for(let i=0;i<nets.length;i++){
   const net=nets[i]
   // Keep consecutive signals on the same pair of packages together even
   // when an unrelated net would fit above them on a preceding page.
   const series=nets.slice(i,i+Math.min(capacity,bankLimit)).map(n=>({net:n,pins:n.pins,k:0}))
   while(series.length>1&&shared(series).length!==2)series.pop()
   if(series.length>1){
     flush();pages.push(series);i+=series.length-1;continue
   }
   const n=net.pins.length
   for(let k=0;k<n;k+=2*capacity){
     const pins=net.pins.slice(k,k+2*capacity),h=Math.ceil(pins.length/2)
     if(rows+h>capacity)flush()
     page.push({net,pins,k});rows+=h
   }
 }
 flush()
 return pages
}
function glyph(s){
 const shapes={
  C:'M0 10H8M8 2V18M13 2V18M13 10H21',
  R:'M0 10H4V6H17V14H4V10M17 10H21',L:'M0 10H2Q5 0 8 10Q11 0 14 10Q17 0 20 10H21',
  D:'M0 10H5V4L15 10L5 16V10M15 4V16M15 10H21',
  J:'M16 2H4V18H16ZM10 6H21M10 10H21M10 14H21',
  U:'M4 2H17V18H4ZM0 6H4M0 10H4M0 14H4M17 6H21M17 10H21M17 14H21'
 }
 return '<path d="'+(shapes[s==='CN'||s==='P'?'J':s]||'M0 10H5V4H16V16H5V10M16 10H21')+'" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/>'
}
const clip=(s,max)=>{
 let out='',w=0
 for(const c of s){w+=c.charCodeAt(0)>255?2:1.12;if(w>max)return out+'…';out+=c}
 return out
}
export function circuitSheet(page,home=false,selected='',edge=null,narrow=false){
 const W=820,base=410
 let y=12,body=''
 const target=(x,wire=null)=>{
   if(home)return wire?'data-do="graph-edge" data-key="'+E(wire.e.key)+'"':'data-do="graph-node" data-key="'+E(x.id)+'"'
   return 'data-object="'+E(x.id)+'"'+(wire?' data-wire="'+wire.i+'"':'')
 }
 const txt=(x,y,s,size=14,bold=500,color='#203638',anchor='start')=>'<text x="'+x+'" y="'+y+'" font-size="'+size+'" font-weight="'+bold+'" fill="'+color+'" text-anchor="'+anchor+'">'+E(s)+'</text>'
 const common=page.length>1?shared(page):[]
 if(narrow&&page.length)return smallSheet(page,target,txt,selected,edge,home)
 if(common.length===2)return pinBank(page,common,target,txt,selected,edge,home)
 for(const {net,pins,k} of page){
   const rows=Math.ceil(pins.length/2),h=40+rows*70
   const count=k||pins.length!==net.pins.length?(k+1)+'–'+(k+pins.length)+' / '+net.pins.length:net.pins.length
   const head=net.owner||net.pins[0].pin,first=net.lines[0]
   const selectedNet=net.owner?.id===selected||net.lines.some(l=>l.i===edge||home&&l.e.key===selected)
   const wireColor=selectedNet?'#a16100':'#157162'
   const legend=net.branch?'多端网络':'两端直连'
   body+='<g transform="translate(0 '+y+')" data-net-key="'+E(net.key)+'">'
   body+='<path d="M20 35H800" stroke="#ccd9d6" stroke-dasharray="3 4"/>'
   body+='<g role="button" tabindex="0" '+target(head,net.branch?null:first)+'><title>'+E(net.title+' · '+net.code)+'</title>'
   body+='<rect x="20" y="2" width="5" height="20" fill="#e3ab13"/>'+txt(36,18,clip(net.title,32),16,700)
   body+=txt(412,18,clip(net.code,32),14,550,'#456062','middle')+txt(798,18,legend+'   ·   '+count+' 个端点',13,550,'#51656a','end')+'</g>'
   const cy=70
   if(rows>1)body+='<path d="M410 '+cy+'v'+((rows-1)*70)+'" stroke="'+wireColor+'" stroke-width="2" fill="none"/>'
   for(const [i,{pin,wire}] of pins.entries()){
     const item=pin.part,right=i%2,py=cy+70*Math.floor(i/2),xx=right?544:24
     const on=item.id===selected||pin.id===selected||wire.i===edge||home&&wire.e.key===selected
     const title=readable(item)+' · 引脚 '+pin.code+' · '+net.code
     const dx=right?544:276,contact=right?521:299
     const route='M'+dx+' '+py+'H'+base
     const fg=on?'#9a5a00':'#23434a',ink=on?'#b67400':wireColor
     body+='<g class="wire-edge" role="button" tabindex="0" '+target(pin,wire)+' aria-label="'+E(title)+'"><title>'+E(title)+'</title><path d="'+route+'" stroke="transparent" stroke-width="16"/><path d="'+route+'" stroke="'+ink+'" stroke-width="2" fill="none"/><circle cx="'+contact+'" cy="'+py+'" r="3.8" fill="#fff" stroke="'+ink+'" stroke-width="1.8"/></g>'
     body+='<g class="wire-device" role="button" tabindex="0" '+target(item)+' aria-label="'+E(title)+'" transform="translate('+xx+' '+(py-26)+')"><title>'+E(title)+'</title>'
     body+='<rect width="252" height="52" rx="3" fill="'+(on?'#fff4c9':'#fffefa')+'" stroke="'+fg+'" stroke-width="'+(on?2.3:1.4)+'"/>'
     body+='<g transform="translate('+(right?216:13)+' 16)" color="'+fg+'">'+glyph(item.symbol)+'</g>'
     const labelX=right?201:48,align=right?'end':'start'
     body+=txt(labelX,22,clip(item.title,17),15,650,fg,align)+txt(labelX,41,'位号  '+clip(item.code,16),12,500,'#576b70',align)
     body+='<path d="M'+(right?57:195)+' 7v38" stroke="#c8d3d2"/>'+txt(right?28:224,20,'引脚',11,500,'#526a6b','middle')+txt(right?28:224,39,clip(pin.code,5),14,700,fg,'middle')+'</g>'
     if(i%2===0&&pins.length>2&&(i+1<pins.length||i>0&&i+2<pins.length))body+='<circle cx="410" cy="'+py+'" r="4" fill="'+wireColor+'"/>'
   }
   body+='</g>';y+=h+12
 }
 return {width:W,height:y,body:'<defs><pattern id="wire-dots" width="16" height="16" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="0.95" fill="#ccdcd8"/></pattern></defs><rect width="100%" height="100%" fill="#f8fbfa"/><rect width="100%" height="100%" fill="url(#wire-dots)"/>'+body}
}


// If two actual devices recur across every net, keep each package intact and
// expose the distinct pin rows. Junctions are drawn only on a single net.
function pinBank(page,common,target,txt,selected,edge,home){
 const rows=[],w=820
 let cursor=54
 for(const part of page){
   const taps=part.pins.filter(t=>!common.includes(t.pin.part)).sort((a,b)=>a.pin.part.title.localeCompare(b.pin.part.title,'zh'))
   rows.push({...part,taps,y:cursor+22})
   cursor+=taps.length?112:76
 }
 const h=cursor+6
 let body='<rect width="100%" height="100%" fill="#f8fbfa"/><defs><pattern id="wire-grid" width="16" height="16" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".9" fill="#cadbd8"/></pattern></defs><rect width="100%" height="100%" fill="url(#wire-grid)"/>'
 const group=(attr,name,cls='')=>'<g role="button" tabindex="0" class="'+cls+'" '+attr+' aria-label="'+E(name)+'"><title>'+E(name)+'</title>'
 for(const [j,obj] of common.entries()){
   const x=j?654:16,center=x+75
   const on=obj.id===selected
   body+=group(target(obj),readable(obj)+' · '+(obj.model||''),'wire-device')+'<rect x="'+x+'" y="12" width="150" height="'+(h-24)+'" stroke="'+(on?'#ae7200':'#27444d')+'" stroke-width="1.8" fill="'+(on?'#fff2c6':'#fdfcf6')+'"/>'
   body+='<rect x="'+x+'" y="12" width="150" height="37" fill="'+(on?'#815100':'#263438')+'"/>'
   body+=txt(center,36,clip(obj.title,16),16,650,'white','middle')
   body+=txt(center,h-27,'位号  '+clip(obj.code,13),14,650,'#23434a','middle')+'</g>'
 }
 for(const {net,pins,taps,y} of rows){
   const on=net.owner?.id===selected||net.lines.some(l=>l.i===edge||home&&l.e.key===selected)
   const green=on?'#ac6900':'#147462'
   const cable=(t,d,joined=false)=>{
     const active=selected===t.pin.id||t.pin.part.id===selected||t.wire.i===edge
     const desc=readable(t.pin.part)+' · 引脚 '+t.pin.code+' · '+net.code
     return group(target(t.pin,t.wire),desc)+'<path d="'+d+'" stroke="transparent" stroke-width="14"/><path d="'+d+'" fill="none" stroke="'+(active?'#b36c00':green)+'" stroke-width="2"/>'+ (joined?'<circle cx="'+joined+'" cy="'+y+'" r="4" fill="'+green+'"/>':'')+'</g>'
   }
   const first=pins[0]
   body+='<g data-net-key="'+E(net.key)+'">'+group(target(net.owner||first.pin,net.branch?null:first.wire),net.title+' · '+net.code)+txt(190,y-10,clip(net.title,29),15,650)+txt(631,y-10,clip(net.code,24),13,550,'#44606a','end')+'</g>'
   for(const [j,obj] of common.entries()){
     const t=pins.find(a=>a.pin.part===obj),x=j?654:166
     body+=cable(t,'M'+x+' '+y+'H410')
     body+=group(target(t.pin,t.wire),readable(obj)+' · 引脚 '+t.pin.code)+'<circle cx="'+x+'" cy="'+y+'" r="4" fill="#fff" stroke="'+green+'" stroke-width="2"/>'
     body+=txt(x+(j?14:-14),y+5,'引脚  '+clip(t.pin.code,9),14,600,'#27444d',j?'start':'end')+'</g>'
   }
   taps.forEach((t,i)=>{
     const obj=t.pin.part,x=taps.length===1?410:i?526:294
     body+=cable(t,'M'+x+' '+y+'v22',x)
     const hot=selected===obj.id||selected===t.pin.id||t.wire.i===edge
     body+=group(target(obj),readable(obj)+' · 引脚 '+t.pin.code,'wire-device')+'<g transform="translate('+(x-94)+' '+(y+22)+')">'
     body+='<rect width="188" height="43" rx="2" stroke="'+(hot?'#985d00':'#46686a')+'" stroke-width="1.4" fill="'+(hot?'#fff1c6':'#fffffa')+'"/><g transform="translate(12 12)" color="#27444d">'+glyph(obj.symbol)+'</g>'
     body+=txt(44,18,clip(obj.title,17),14,650)+txt(44,35,'位号 '+clip(obj.code,7)+'   ·   引脚 '+clip(t.pin.code,6),12,500,'#4e646c')+'</g></g>'
   })
   body+='</g>'
 }
 return {width:w,height:h,body}
}
function smallSheet(page,target,txt,selected,edge,home){
 let y=7,body=''
 for(const {net,pins,k} of page){
   body+='<g data-net-key="'+E(net.key)+'" transform="translate(0 '+y+')">'
   const first=pins[0]
   body+='<g role="button" tabindex="0" '+target(net.owner||first.pin,net.branch?null:first.wire)+'>'+txt(12,17,clip(net.title,36),15,700)+txt(12,34,clip(net.code,31),12,500,'#496565')+txt(354,34,(k||pins.length!==net.pins.length? (k+1)+'–'+(k+pins.length)+' / ':'')+net.pins.length+' 个端点',12,500,'#496565','end')+'</g>'
   if(pins.length>1)body+='<path d="M19 60v'+((pins.length-1)*38)+'" stroke="#157162" stroke-width="2"/>'
   pins.forEach(({pin,wire},i)=>{
     const py=60+i*38,item=pin.part,hot=selected===item.id||selected===pin.id||edge===wire.i||home&&selected===wire.e.key
     body+='<g class="wire-edge" role="button" tabindex="0" '+target(pin,wire)+'><path d="M19 '+py+'h29" stroke="transparent" stroke-width="18"/><path d="M19 '+py+'h29" stroke="#157162" stroke-width="2"/>'+(i&&i<pins.length-1?'<circle cx="19" cy="'+py+'" r="3" fill="#157162"/>':'')+'</g>'
     body+='<g class="wire-device" role="button" tabindex="0" '+target(item)+' transform="translate(48 '+(py-15)+')"><title>'+E(readable(item)+' 引脚 '+pin.code)+'</title><rect width="306" height="30" rx="2" fill="'+(hot?'#fff1c6':'white')+'" stroke="#496565"/><g transform="translate(9 5)" color="#284544">'+glyph(item.symbol)+'</g>'+txt(40,20,clip(item.title,16),13,650)+txt(152,20,'位号 '+clip(item.code,6),12)+txt(296,20,'引脚 '+clip(pin.code,6),12,600,'#294b4b','end')+'</g>'
   })
   body+='</g>';y+=52+38*pins.length
 }
 return {width:366,height:y,body:'<rect width="100%" height="100%" fill="#f7faf9"/>'+body}
}


// Board sheets are views over the checked, version-bound interconnection graph.
export function schematicMap(el,book,state,selection,onPick){
 let board=book.entry.get(selection)?.board||book.groups[0],active=selection,edge=null
 let filter='all',pages=[],page=0,sheet,drag=null,zoom=1,x=0,y=0,base=1
 el.innerHTML='<section class="wire-map"><div class="wire-nav"></div><div class="wire-view"><svg id="top-map" xmlns="http://www.w3.org/2000/svg" aria-label="板级接线原理图" tabindex="0"></svg></div><div class="wire-bottom"></div></section>'
 const q=k=>el.querySelector(k),nav=q('.wire-nav'),svg=q('#top-map'),view=q('.wire-view'),bottom=q('.wire-bottom')
 const opt=(v,t,selected)=>'<option value="'+E(v)+'" '+(selected?'selected':'')+'>'+E(t)+'</option>'
 const btn=(v,t,disabled=false)=>'<button class="small" type="button" data-sheet="'+v+'" '+(disabled?'disabled':'')+'>'+E(t)+'</button>'
 const contains=(part,id,line)=>line!=null?part.pins.some(t=>t.wire.i===line):part.net.owner?.id===id||part.pins.some(({pin,wire})=>pin.id===id||pin.part.id===id||wire.b.id===id)
 let narrow=false
 function options(){
   return board.nets.filter(n=>filter==='all'||(filter==='multi'?n.branch:filter==='direct'?!n.branch:n.pins.some(t=>t.pin.part.id===filter)))
 }
 function reset(){
   pages=sheets(options())
   page=0
 }
 function pan(){
   const w=view.clientWidth,h=svg.clientHeight
   if(!w||!h||!sheet)return
   base=Math.max(.01,Math.min(w/sheet.width,h/sheet.height))
   const k=base*zoom,dx=Math.max(0,(sheet.width-w/k)/2),dy=Math.max(0,(sheet.height-h/k)/2)
   x=Math.min(dx,Math.max(-dx,x));y=Math.min(dy,Math.max(-dy,y))
   svg.setAttribute('viewBox',[(sheet.width-w/k)/2+x,(sheet.height-h/k)/2+y,w/k,h/k].join(' '))
   const perc=document.getElementById('map-percent')
   if(perc)perc.textContent=Math.round(zoom*100)+'%'
 }
 function fit(){zoom=1;x=y=0;pan()}
 function scale(f,px=0,py=0){
   const next=Math.max(.75,Math.min(8,zoom*f))
   x+=px/base*(1/zoom-1/next);y+=py/base*(1/zoom-1/next)
   zoom=next;pan()
 }
 function paint(recenter=false){
   const curr=pages[page]||[],nets=options(),item=book.entry.get(active),device=item?.role==='pin'?item.part:item
   const wired=device?.role==='part'&&device.board===board&&device.count>0
   const related=curr.find(p=>contains(p,active,edge))?.net||curr[0]?.net
   const choices=nets.map(n=>opt(n.key,n.title+' · '+n.code,n===related)).join('')
   const focus=book.entry.get(filter)
   nav.innerHTML='<div class="wire-caption"><strong>'+E(readable(board))+'</strong><span>'+fmt(board.parts.length)+' 个器件　'+fmt(board.nets.length)+' 个网络　'+fmt(board.count)+' 条连接</span></div>'+
    '<div class="wire-picker"><select aria-label="按接线类别筛选">'+opt('all','全部网络',filter==='all')+opt('direct','两端直连',filter==='direct')+opt('multi','多端网络',filter==='multi')+(focus?opt(filter,readable(focus),true):'')+'</select>'+
    '<select aria-label="定位网络" '+(nets.length?'':'disabled')+'>'+(choices||'<option>没有匹配的网络</option>')+'</select>'+
    (focus?btn('clear','显示全部'):wired?btn('device','仅看此器件'):'')+'</div>'
   narrow=view.clientWidth<520
   sheet=circuitSheet(curr,false,active,edge,narrow)
   svg.style.height=narrow&&curr.length?Math.ceil(sheet.height*view.clientWidth/sheet.width)+'px':'100%'
   svg.innerHTML=curr.length?sheet.body:'<text x="410" y="84" text-anchor="middle" fill="#45555b">此范围未找到连接，请切换接线类别。</text>'
   if(!curr.length)sheet.height=180
   const start=curr.length?nets.indexOf(curr[0].net)+1:0
   const msg=item?.role==='definition'?'已选类型定义，详情见右侧':item?.role==='part'&&!item.count?'所选器件在模型中没有接线':curr.length?'网络 '+start+'–'+(start+curr.length-1)+' / '+nets.length+'　·　实心点表示同网汇合':'共 0 个网络'
   bottom.innerHTML='<span>'+E(msg)+'</span><div>'+btn('prev','上一页',page===0)+'<b>'+(pages.length?page+1:0)+' / '+pages.length+'</b>'+btn('next','下一页',page+1>=pages.length)+'</div>'
   const [category,list]=nav.querySelectorAll('select')
   category.onchange=()=>{filter=category.value;reset();if(pages.length)chooseNet(pages[0][0].net);else paint(true)}
   list.onchange=()=>{
     const net=nets.find(n=>n.key===list.value)
     if(net)chooseNet(net)
   }
   if(recenter){view.scrollTop=0;fit()}else pan()
 }
 function chooseNet(net){
   const w=net.lines[0]
   onPick(net.owner?.id||w.a.id,false,w.i)
 }
 function mark(id,line){
   const target=book.entry.get(id)
   if(!target)return
   active=id;edge=line==null?null:Number(line)
   const change=target.board&&target.board!==board
   if(change||target.role==='board'){board=target.board;filter='all';reset()}
   const find=()=>pages.findIndex(p=>p.some(item=>contains(item,id,edge)))
   let i=find()
   if(i===-1&&target.nets.length&&filter!=='all'){filter='all';reset();i=find()}
   const keep=pages[page]?.some(p=>contains(p,id,edge))
   if(!keep&&i>=0)page=i
   paint(change||!keep)
 }
 function step(k){
   if(!pages[page+k])return
   page+=k
   const {net,pins}=pages[page][0],first=pins[0]
   onPick(net.owner?.id||first.pin.id,false,first.wire.i)
   fit();view.scrollTop=0
 }
 el.onclick=e=>{
   const action=e.target.closest('[data-sheet]')?.dataset.sheet
   if(action==='prev'||action==='next'){step(action==='next'?1:-1);return}
   if(action==='device'||action==='clear'){
     const a=book.entry.get(active)
     filter=action==='clear'?'all':a?.part?.id||active;reset();paint(true);return
   }
 }
 svg.onwheel=e=>{
   e.preventDefault()
   const r=svg.getBoundingClientRect()
   scale(Math.exp(-e.deltaY*.0019),e.clientX-r.left-r.width/2,e.clientY-r.top-r.height/2)
 }
 const pick=el=>{const d=el.closest('[data-object]')?.dataset;if(d)onPick(d.object,false,d.wire)}
 svg.onpointerdown=e=>{
   if(e.button!==0)return
   drag={clientX:e.clientX,clientY:e.clientY,x,y,el:e.target}
   svg.setPointerCapture(e.pointerId)
 }
 svg.onpointermove=e=>{
   if(!drag)return
   x=drag.x-(e.clientX-drag.clientX)/(zoom*base);y=drag.y-(e.clientY-drag.clientY)/(zoom*base);pan()
 }
 svg.onpointerup=e=>{
   const start=drag;drag=null
   if(start&&Math.hypot(e.clientX-start.clientX,e.clientY-start.clientY)<4)pick(start.el)
 }
 svg.onpointercancel=()=>{drag=null}
 svg.onkeydown=e=>{
   if(e.key==='Enter'||e.key===' '){e.preventDefault();pick(e.target)}
   if(e.key==='+'||e.key==='-')scale(e.key==='+'?1.25:.8)
   if(e.key==='ArrowLeft'||e.key==='ArrowRight')step(e.key==='ArrowRight'?1:-1)
 }
 const observer=new ResizeObserver(()=>{if(narrow||view.clientWidth<520)paint(true);else pan()})
 observer.observe(view)
 reset();mark(selection)
 if(!sheet)paint(true)
 return {
   dispose(){observer.disconnect();el.onclick=null},mark,focus(){fit()},fit,zoom:scale,
   counts(){return {nodes:book.nodes,edges:book.linked,boards:book.groups.map(b=>[b.code,b.count])}},
   download(){
     const pic=svg.cloneNode(true)
     pic.removeAttribute('id');pic.removeAttribute('style');pic.setAttribute('viewBox','0 0 '+sheet.width+' '+sheet.height)
     pic.setAttribute('width',sheet.width);pic.setAttribute('height',sheet.height)
     pic.setAttribute('font-family','Microsoft YaHei, sans-serif')
     const link=document.createElement('a'),url=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(pic)],{type:'image/svg+xml'}))
     link.href=url;link.download='接线原理图-'+board.code+'-第'+(page+1)+'页.svg';link.click()
     setTimeout(()=>URL.revokeObjectURL(url),2000)
   }
 }
}

// The large-model overview keeps one position per model id and one curve per genuine relation.
// Zooming is purely visual. The detailed neighbourhood is rendered by the upstream panel.
export function overviewMap(el,g,state,shortname,selection,onPick){
 const canvas=document.createElement('canvas'),tip=document.createElement('span')
 canvas.tabIndex=0;canvas.setAttribute('aria-label','工程全图。滚轮缩放，按住拖动平移。可使用右侧名称搜索定位各对象。')
 canvas.id='top-map';tip.className='map-tip';tip.hidden=true
 el.replaceChildren(canvas,tip)
 const font=getComputedStyle(el).getPropertyValue('--nr-font').trim()||'sans-serif'
 const by=new Map(g.nodes.map(n=>[n.id,n])),children=new Map(),at=new Map(),groups=[],points=[],adj=new Map()
 let width=0,height=0,zoom=1,tx=0,ty=0,low=.1,sx=0,sy=0,drag=null,active=selection,activeEdge=null,hot=null,raf=0,stopped=false
 const c=canvas.getContext('2d',{alpha:false})
 const kids=n=>children.get(n.id)||[]
 for(const n of g.nodes){
  if(n.parent&&by.has(n.parent)){
   if(!children.has(n.parent))children.set(n.parent,[])
   children.get(n.parent).push(n)
  }
 }
 function set(n,x,y,type,group,dx=0,dy=0){
  const t={n,x,y,type,group,dx,dy}
  at.set(n.id,t);points.push(t)
  return t
 }
 const roots=g.nodes.filter(n=>!n.parent||!by.has(n.parent))
 const boards=roots.filter(n=>kids(n).some(a=>/^Ref_/.test(a.name))&&kids(n).some(a=>/^Net_/.test(a.name)))
 const sorted=(a,b)=>shortname(a).localeCompare(shortname(b),'en',{numeric:true})
 // Size each column so even the pins of the highest fanout net have distinct hit targets.
 const multi=boards.length>0,cols=Math.min(3,boards.length)
 for(let i=0;i<boards.length;i++){
   const n=boards[i],members=kids(n),nets=members.filter(t=>/^Net_/.test(t.name)),parts=members.filter(t=>!/^Net_/.test(t.name))
   const x=12+Math.floor(i%cols)*363,y=15+Math.floor(i/cols)*686
   const box={x,y,w:349,h:664,n,name:shortname(n),a:parts.length,b:nets.length,count:0,id:i}
   groups.push(box)
   set(n,x+174,y+20,'title',box)
   for(const [list,side] of [[parts,1],[nets,-1]]){
     list.sort(sorted)
     const wt=m=>1+kids(m).length*.14,unit=576/list.reduce((s,m)=>s+wt(m),0)
     let top=y+74
     for(const m of list){
       const dh=wt(m)*unit,nx=side===1?x+66:x+283,ny=top+dh/2
       set(m,nx,ny,side===1?'part':'net',box,side,dh)
       const ports=kids(m)
       ports.forEach((p,j)=>set(p,nx+side*5,top+dh*(.05+.9*(j+.5)/ports.length),'port',box,side,dh/ports.length))
       top+=dh
     }
   }
   width=Math.max(width,x+361);height=Math.max(height,y+679)
 }
 const rest=g.nodes.filter(n=>!at.has(n.id)),base=height+6
 if(rest.length){
   const nc=multi?21:Math.max(4,Math.ceil(Math.sqrt(rest.length)*1.16))
   const pitch=multi?51:32,step=multi?14:25
   width=Math.max(width,nc*pitch+24)
   rest.forEach((n,i)=>set(n,20+(i%nc)*pitch,base+36+Math.floor(i/nc)*step,'free',null,pitch,step))
   height=base+49+(Math.ceil(rest.length/nc)-1)*step
 }
 const strands=[]
 const parents=n=>{
   const a=new Set()
   while(n&&!a.has(n.id)){a.add(n.id);n=by.get(n.parent)}
   return a
 }
 for(const [index,e] of g.edges.entries()){
   const a=at.get(e.from),b=at.get(e.to)
   if(!a||!b)continue
   const ids=new Set([...parents(a.n),...parents(b.n)])
   for(const id of ids){
    if(!adj.has(id))adj.set(id,new Set())
    adj.get(id).add(index)
   }
   if(a.group)a.group.count++
   strands.push({a,b,index})
 }
 let px=1
 function redraw(){if(!raf&&!stopped)raf=requestAnimationFrame(paint)}
 function paint(){
  raf=0
  if(stopped)return
  c.setTransform(px,0,0,px,0,0);c.fillStyle='#f7f9f8';c.fillRect(0,0,sx,sy)
  c.translate(tx,ty);c.scale(zoom,zoom)
  const vis=(x,y,w=0,h=0)=>x*zoom+tx>-w*zoom-14&&y*zoom+ty>-h*zoom-14&&x*zoom+tx<sx+w*zoom+14&&y*zoom+ty<sy+h*zoom+14
  const rect=(x,y,w,h,color)=>{c.fillStyle=color;c.fillRect(x,y,w,h)}
  const label=(t,x,y,size,color='#24292b',bold=500,align='left',max=500)=>{
   c.font=bold+' '+size+'px '+font;c.textAlign=align;c.fillStyle=color;c.fillText(t,x,y,max)
  }
  for(const b of groups){
   c.save();c.beginPath();c.roundRect(b.x,b.y,b.w,b.h,6);c.clip()
   rect(b.x,b.y,b.w,b.h,'#fff');c.strokeStyle='#92a3a6';c.lineWidth=2;c.stroke()
   rect(b.x,b.y,b.w,37,'#22282c');rect(b.x+6,b.y+9,3,19,'#f3c642')
   c.restore()
   label(String(b.id+1).padStart(2,'0'),b.x+15,b.y+24,14,'#f3c642',650)
   label(b.name,b.x+44,b.y+24,16,'#fff',650,'left',185)
   label(b.count+' 条连接',b.x+b.w-13,b.y+24,13,'#fafbfb',500,'right')
   rect(b.x+1,b.y+37,b.w-2,27,'#eaf0ef')
   label('器件  '+b.a,b.x+13,b.y+55,13,'#414f53',600)
   label('多端网络  '+b.b,b.x+b.w-13,b.y+55,13,'#414f53',600,'right')
   rect(b.x+68,b.y+72,1,580,'#edf0ee');rect(b.x+281,b.y+72,1,580,'#edf0ee')
  }
  if(rest.length){
    rect(12,base,width-24,height-base-1,'#e4e9e7')
    label((multi?'定义及其他对象':'模型对象')+'   '+rest.length,21,base+18,12,'#414d51',600)
  }
  const focus=hot?.n.id||active,f=at.get(focus),picked=adj.get(focus)||new Set()
  const highlight=f?.type!=='title'&&picked.size>0,ends=new Set()
  function curve({a,b,index},on){
   if(!vis((a.x+b.x)/2,(a.y+b.y)/2,Math.abs(a.x-b.x)/2,Math.abs(a.y-b.y)/2))return
   c.beginPath();c.moveTo(a.x,a.y)
   const direct=!!a.group&&a.group===b.group&&a.dx===b.dx&&a.dx!==0
   if(direct){
     const radius=Math.min(240,47+Math.abs(b.y-a.y)*.44+((index*7)%23))*a.dx
     c.bezierCurveTo(a.x+radius,a.y,b.x+radius,b.y,b.x,b.y)
   }else{
     const t=(b.x-a.x)*.42
     c.bezierCurveTo(a.x+t,a.y,b.x-t,b.y,b.x,b.y)
   }
   c.lineWidth=on?Math.max(.19,1.9/zoom):Math.max(.08,.87/zoom)
   c.strokeStyle=on?(Number.isInteger(activeEdge)&&index===activeEdge?'#a43617':'#db9905'):(highlight?'#7a899425':direct?'#a876248a':'#44698279')
   c.stroke()
   if(on)for(const v of [a,b]){ends.add(v.n.id);if(v.n.parent)ends.add(v.n.parent)}
  }
  for(const e of strands)if(!highlight||!picked.has(e.index))curve(e,false)
  if(highlight)for(const e of strands)if(picked.has(e.index))curve(e,true)
  for(const p of points){
   const {n,x,y,type,dx,dy}=p
   if(!vis(x,y,75,dy))continue
   const hl=focus===n.id||ends.has(n.id),fg=hl?'#9a6200':'#314248'
   if(type==='title')continue
   if(type==='free'){
     rect(x-2,y-4,dx*.68,7,hl?'#f3c642':'#65777e')
     if(zoom>=2.8)label(shortname(n),x-1,y+1.4,4,'#fff',600,'left',dx*.6)
   }else if(type==='port'){
     const r=Math.min(1.2,dy*.28)
     rect(x-r,y-r,r*2,r*2,hl?'#e49808':'#667982')
     if(zoom>7&&dy*zoom>14)label(shortname(n),x+dx*1.3,y+Math.min(1,4/zoom),Math.min(3,13/zoom),fg,550,dx>0?'left':'right',26)
   }else{
     const h=Math.max(.4,dy*.79)
     rect(x-2.6,y-h/2,5.2,h,hl?'#e2a416':type==='part'?'#46575c':'#c59a30')
     const gap=15/zoom
     if(hl||dy*zoom>=13||y>=(p.group[type+'last']||0)+gap){
       if(hl)rect(dx===1?x-60:x+5,y-Math.min(7,7/zoom),55,Math.min(14,14/zoom),'#fff0bd')
       const t=shortname(n)
       label(t.length>13&&zoom<1.7?t.slice(0,11)+'…':t,x-dx*7,y+Math.min(4,4/zoom),Math.min(11.8,12/zoom),fg,hl?700:500,dx>0?'right':'left',52)
       p.group[type+'last']=y
     }
   }
  }
  for(const b of groups){b.partlast=0;b.netlast=0}
  const z=document.getElementById('map-percent')
  if(z)z.textContent=Math.round(zoom/low*100)+'%'
  Object.assign(state,{zoom:zoom/low,cx:(sx/2-tx)/zoom,cy:(sy/2-ty)/zoom})
}
 function bound(){
   zoom=Math.max(low*.8,Math.min(zoom,44))
   tx=Math.min(sx-40,Math.max(tx,40-width*zoom));ty=Math.min(sy-40,Math.max(ty,40-height*zoom))
   redraw()
 }
 function resize(){
   if(!el.isConnected){dispose();return}
   const box=el.getBoundingClientRect()
   if(!box.width||!box.height)return
   sx=box.width;sy=box.height;px=Math.min(2,window.devicePixelRatio||1)
   canvas.width=Math.round(sx*px);canvas.height=Math.round(sy*px)
   low=Math.max(.01,Math.min((sx-10)/width,(sy-10)/height))
   zoom=(state.zoom||1)*low;tx=sx/2-(state.cx??width/2)*zoom;ty=sy/2-(state.cy??height/2)*zoom
   bound()
 }
 const watcher=new ResizeObserver(resize)
 watcher.observe(el);resize()
 function dispose(){stopped=true;watcher.disconnect();if(raf)cancelAnimationFrame(raf)}
 function scale(f,x=sx/2,y=sy/2){
   const next=Math.max(low*.8,Math.min(zoom*f,44))
   tx=x-(x-tx)*next/zoom;ty=y-(y-ty)*next/zoom;zoom=next;tip.hidden=true;bound()
 }
 function closest(e){
   const xx=(e.offsetX-tx)/zoom,yy=(e.offsetY-ty)/zoom
   let n=null,best=16/zoom
   for(const p of points){
     let dx=xx-p.x,dy=yy-p.y
     if(p.type==='title'&&Math.abs(dx)<170&&Math.abs(dy)<18)return p
     if((p.type==='net'||p.type==='part')&&Math.abs(dy)<p.dy/2&&dx*p.dx<=2&&dx*p.dx>=-62)return p
     if(p.type==='free'&&dx>=0&&dx<p.dx*.68&&Math.abs(dy)<6)return p
     const d=Math.hypot(dx,dy)
     if(d<best){n=p;best=d}
   }
   return n
 }
 canvas.onwheel=e=>{e.preventDefault();scale(Math.exp(-e.deltaY*.0019),e.offsetX,e.offsetY)}
 canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag={x:e.clientX,y:e.clientY,tx,ty};tip.hidden=true}
 canvas.onpointermove=e=>{
  if(drag){tx=drag.tx+e.clientX-drag.x;ty=drag.ty+e.clientY-drag.y;hot=null;bound();return}
  const hit=closest(e)
  if(hot!==hit){hot=hit;redraw()}
  canvas.style.cursor=hit?'pointer':'grab';tip.hidden=!hit
  if(hit){
    const n=hit.n
    tip.textContent=(n.kind==='port'&&by.has(n.parent)?shortname(by.get(n.parent))+' / ':'')+shortname(n)+'  ·  '+(adj.get(n.id)?.size||0)+' 条关系'
    tip.style.left=Math.max(4,Math.min(sx-tip.offsetWidth-8,e.offsetX+16))+'px'
    tip.style.top=Math.max(4,Math.min(sy-tip.offsetHeight-8,e.offsetY+14))+'px'
  }
 }
 canvas.onpointerup=e=>{
   if(drag&&Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<4){
    const pt=closest(e);if(pt)onPick(pt.n.id,false)
   }
   drag=null
 }
 canvas.onpointercancel=()=>{drag=null}
 canvas.onpointerleave=()=>{hot=null;tip.hidden=true;redraw()}
 canvas.ondblclick=e=>{const pt=closest(e);if(pt)onPick(pt.n.id,true)}
 canvas.onkeydown=e=>{if(e.key==='Enter'&&active)onPick(active,true);if(e.key==='+')scale(1.25);if(e.key==='-')scale(.8)}
 return {dispose,mark(id,edge){active=id;activeEdge=edge==null?null:Number(edge);redraw()},
   focus(id,group=false){
    const p=at.get(id);if(!p)return
    const b=p.group
    if(b&&(group||p.type==='title')){zoom=Math.max(low,Math.min(sx/(b.w+20),sy/(b.h+20)));tx=sx/2-(b.x+b.w/2)*zoom;ty=sy/2-(b.y+b.h/2)*zoom}
    else{zoom=b?Math.min(4,sx/368):Math.max(2,low*2);tx=sx/2-(b?b.x+b.w/2:p.x)*zoom;ty=sy/2-p.y*zoom}
    bound()
   },
   fit(){zoom=low;tx=(sx-width*zoom)/2;ty=(sy-height*zoom)/2;bound()},
   counts(){return {nodes:at.size,edges:strands.length,boards:groups.map(b=>[b.name,b.count])}},
   zoom:scale,download(){canvas.toBlob(blob=>{if(!blob)return;const a=document.createElement('a'),url=URL.createObjectURL(blob);a.href=url;a.download='工程全图.png';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)})}
 }
}

