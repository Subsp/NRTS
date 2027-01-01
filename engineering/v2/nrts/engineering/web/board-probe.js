import {S,$,E,I,data,api,fmt,button,badge,empty,hint,row,short,head,ver,br} from './ui.js'
import {heading,revbar} from './panels.js'
import {state,bar,location,pageBtn} from './station.js'

// Only the board adapter can associate a display name with a raw pad.
// Match by layout + net record + model line. A net name is not an identity.
const keyOf=t=>JSON.stringify([t.board,t.net_record,t.line])
const onNet=(x,t)=>x.board===t.board&&x.net_record===t.net_record
function boardFile(){
 const names=Object.keys(S.doc.revision.files).filter(f=>f.toLowerCase().split('/').pop()==='d00.sysml')
 return names.length===1?names[0]:''
}
function mappedTrace(traces,{line,file,net}){
 if(!file||file!==boardFile())throw new Error('此声明未核对到唯一的配对模型。请在板图追线中核对原件。')
 const found=traces.filter(t=>t.line===Number(line)&&(!net||keyOf(t)===net))
 if(found.length!==1)throw new Error('无法唯一定位指定的版图与网络，已保留当前选择。请核对配对原件。')
 return found[0]
}
function boardDetails(t,file,editor){
 const st=state(),board=S.board.boards.find(x=>x.key===t.board),route=t.routing
 const info=route?`${fmt(route.line_count)} 段直线　${fmt(route.arc_count)} 段圆弧　${fmt(route.via_count)} 个过孔`:'暂无布线摘要'
 const terminals=t.records.map((record,i)=>`<div class="ws-record"><span>${E(t.terminals?.[i]||'端子名待核对')}</span><code>#${E(record)}</code></div>`).join('')
 return `<div class="ws-trace pad"><div class="line"><h2>${E(t.net)}</h2>${badge(t.kind==='branch'?'多端分支':'两端直连','blue')}</div>
 ${row('版本',E(br(S.b))+' · '+ver(S.r))}${row('版图',E(t.board_name+' / '+(board?.layout||'—')))}
 ${row('网络记录','#'+E(t.net_record))}${row('模型声明',location({file,line:t.line}))}
 <div class="ws-bindings"><h3>端子与原件归网</h3>${terminals}
 ${t.kind==='branch'?'<p>本分支只对应一个焊盘。汇接点代表网络。</p>':''}</div>
 <div class="ws-physical">${row('原件归网',badge('已映射','ok'))}${row('走线记录',route?.total?fmt(route.total)+' 条':route?'未检出':'未提供')}
 ${row('铜线连续性',badge('未验证','gold'))}
 <details><summary>同网布线记录</summary><p>${E(info)}</p>
 ${route?.sample_records?.length?`<p>原件记录 ${E(route.sample_records.join('、'))}${route.partial?' 等':''}</p>`:''}
 <p>仅有归网或布线记录还无法确定铜线是否连续。</p></details></div>
 ${editor?`<details id="pair-editor" ${st.editingNet===keyOf(t)?'open':''}><summary>局部改线 · 核对可交换端点</summary>${editor}</details>`:hint('这条连接没有可复核的交换组合。可以核对已有归网及模型声明。')}
 </div>`
}
function boardProbe(rows,file){
 const st=state()
 if(!rows.length){st.net='';st.editingNet='';return empty('本次筛选没有匹配的已映射连接','请检查版图、信号名或归网记录号。','','board')}
 const t=rows.find(v=>keyOf(v)===st.net)||rows[0]
 if(st.net!==keyOf(t))st.editingNet=''
 st.net=keyOf(t)
 const traces=S.board.traces.filter(v=>onNet(v,t))
 const pin=(rec,index)=>{
  const label=t.terminals?.length===t.records.length?t.terminals[index]:'归网记录 '+rec
  const title=rec?'焊盘归网 #'+rec:'多端汇接'
  const tag=rec?label:t.net
  return `<div class="nx-pad"><small>${E(title)}</small><b>${E(tag)}</b>
  ${rec&&head()&&S.session.localExamples?button('terminal-pad','复核端子','pin','link',data('record',rec)+' '+data('board',t.board)):''}</div>`
 }
 const branchMap=traces.length>1&&traces.every(s=>s.kind==='branch'&&s.records.length===1)
 const select=items=>items.slice(0,28).map(s=>{
  const active=keyOf(t)===keyOf(s)
  const label=s.terminals?.length===1&&s.terminals[0]?s.terminals[0]:'记录 '+s.records[0]
  return `<button data-do="nx-net" ${data('net',keyOf(s))} aria-pressed="${active}" title="${E(s.endpoints)}">
    <b>${E(label)}</b><small>焊盘 #${E(s.records[0])}</small></button>`
 }).join('')
 const peers=S.board.traces.filter(v=>v.net===t.net&&v.board!==t.board)
 const others=[...new Map(peers.map(s=>[s.board,s])).values()]
 const match=S.board.options.find(o=>o.board===t.board&&o.lines.includes(t.line))
 const identity=`${t.board_name} · #${t.net_record}`

 return `<section class="nx-probe">
 <div class="nx-signal"><div class="nx-signal-cap"><span>${I('board',16)} ${E(identity)}</span>
 <span>${t.kind==='branch'?fmt(traces.length)+' 条分支':'直连'}　/　原件归网</span></div>
 ${branchMap?`<div class="ws-bus"><b>${E(t.net)}</b><div class="ws-bus-endpoints">${select(traces)}</div>${traces.length>28?'更多分支见下表':''}</div>`:
 `<div class="nx-signal-row">${pin(t.records[0],0)}<div class="nx-bus"><i></i><strong>${E(t.net)}</strong><i></i></div>${pin(t.records[1],1)}</div>`}
 <div class="nx-signal-note">${E(t.endpoints)}　·　逻辑连接示意，实际走线待核对</div>
 </div>
 <div class="nx-evidence">
 ${t.ambiguous_records?.length?hint('存在同名焊盘，请按原件归网记录号复核。','warn'):''}
 ${others.length?`<div class="nx-net-links"><small>其他版图同名，分别核对</small>${others.slice(0,10).map(o=>button('nx-other',o.board_name+' · #'+o.net_record,'board','small',data('net',keyOf(o)))).join('')}</div>`:''}
 <div class="nx-buttons">${button('diagram-line','定位拓扑','graph','small',data('file',file)+' '+data('line',t.line)+' '+data('net',keyOf(t)))}
 ${match?button('pair-here','核对可交换端点','swap','small',data('net',keyOf(t))):''}
 ${hasLayout()?pageBtn('layout','查看板图','board'):''}
 ${location({file,line:t.line})}</div></div></section>`
}
const traceButton=t=>button('nx-net','追线','pin','link',data('net',keyOf(t)))
function hasLayout(){
 const f=S.doc?.revision.files
 return !!(S.session?.electronics&&f?.['Board.svg']&&f?.['Circuit.sysml'])
}
async function prepareLayout(view='board'){
 if(!hasLayout())throw new Error('当前版本没有可读取的 PCB 配图。')
 const ctx=state(),scope=ctx.key,file=view==='board'?'Board.svg':'Schematic.svg',r=S.r,p=S.p
 const entry=S.doc.revision.files[file]
 if(!entry)throw new Error('本版本未附带此图。')
 const figure=await api('designFigure',{p,r,view})
 if(S.r!==r||S.p!==p||state().key!==scope)throw new Error('版本已切换，请重新打开板图。')
 if(figure.sha!==entry.sha||figure.name!==file)throw new Error('配图摘要与版本清单不一致。请核对原件。')
 ctx.figure={...figure,view,scale:1}
}
function layoutContent(){
 const figure=state().figure,files=S.doc.revision.files
 const title=heading('PCB 布局与原理图',revbar(),pageBtn('bench','电路试验','circuit')+pageBtn('files','工程原件','files'))
 if(!figure||!hasLayout())return title+empty('本版缺少已核对的图面','请打开附有板图的电路工程。')
 const board=figure.view==='board',label=board?'PCB 布局':'原理图'
 const tools=`<div class="nx-tools">
 ${button('nx-layout','PCB 布局','board',board?'small black':'small',data('view','board'))}
 ${button('nx-layout','原理图','graph',!board?'small black':'small',data('view','schematic')+(files['Schematic.svg']?'':' disabled'))}
 ${badge('只读','blue')}<span class="grow"></span>${button('nx-zoom','缩小','minus','small',data('scale',-1))}
 <output id="nx-zoom-label">${Math.round(figure.scale*100)}%</output>
 ${button('nx-zoom','放大','plus','small',data('scale',1))}${button('nx-zoom','适应窗口','fit','small',data('scale',0))}
 </div>`
 const binding=['Board.epro2','Circuit.sysml','handoff.json'].every(k=>files[k])&&head()&&S.doc.branch.state==='open'
 return title+tools+`<div class="nx-work"><section class="nx-section">
 <div id="nx-sheet" class="nx-gridpaper" tabindex="0" aria-label="拖动浏览或使用方向键平移图面"><img draggable="false" alt="${E(label+' · '+figure.name)}" src="data:image/svg+xml;base64,${E(figure.content)}"></div>
 <div class="nx-legend">拖动平移，使用缩放按钮或按住 Ctrl / ⌘ 滚动。数据来自本版配图。</div></section>
 <aside class="nx-side nx-section">${bar('图面来源','',badge('摘要相符','ok'))}
 <section><h2>${E(figure.name)}</h2>${row('文件摘要',E(short(figure.sha,18)))}${row('图面类型',label)}
 <p>本视图显示版本中保存的图面。几何编辑、设计规则检查和引脚绑定分别使用对应工具。</p></section>
 <section><h3>交叉核对</h3>${S.session.archiveInstalled?'':'<p>本机尚未接入电子设计规则资料。</p>'}<div class="nx-buttons">
 ${binding?button('open-binding','核对逐脚绑定','pin','small major'):''}
 ${pageBtn('topology','系统拓扑','graph')}${S.doc.revision.summary.board?pageBtn('board','板图追线','board'):''}
 ${S.session.archiveInstalled?pageBtn('electronics','规则检查','shield'):''}</div></section></aside></div>`
}
function scaleSheet(step,point){
 const host=$('#nx-sheet'),img=host?.querySelector('img'),fig=state().figure
 if(!img||!fig)return
 const rect=host.getBoundingClientRect(),x=point?point.clientX-rect.left:host.clientWidth/2,y=point?point.clientY-rect.top:host.clientHeight/2
 const scale=step===0?1:Math.min(8,Math.max(1,fig.scale*Math.pow(1.25,step)))
 const ratio=scale/fig.scale
 const left=(host.scrollLeft+x)*ratio-x,top=(host.scrollTop+y)*ratio-y
 fig.scale=scale
 img.style.width=scale*100+'%';img.style.height=scale*100+'%'
 host.scrollTo(left,top)
 $('#nx-zoom-label').textContent=Math.round(scale*100)+'%'
}
function bindSheet(){
 const host=$('#nx-sheet')
 if(!host)return
 const fig=state().figure,img=host.querySelector('img')
 img.style.width=fig.scale*100+'%';img.style.height=fig.scale*100+'%'
 host.addEventListener('wheel',e=>{
  if(!e.ctrlKey&&!e.metaKey)return
  e.preventDefault();scaleSheet(Math.sign(-e.deltaY),e)
 },{passive:false})
 host.onpointerdown=e=>{
  if(e.button!==0)return
  host.setPointerCapture(e.pointerId)
  const x=e.clientX+host.scrollLeft,y=e.clientY+host.scrollTop
  host.onpointermove=p=>{if(p.pointerId===e.pointerId)host.scrollTo(x-p.clientX,y-p.clientY)}
  host.onlostpointercapture=()=>{host.onpointermove=null}
 }
}
function boardActions(draw){
 function choose({net},switchLayout){
  const trace=S.board.traces.find(t=>keyOf(t)===net)
  if(!trace)throw new Error('此连接已不在当前版图中。')
  if(state().net!==net){state().editingNet='';S.pair=''}
  state().net=net
  if(switchLayout){S.boardPart=trace.board;S.filter=''}
  else if(S.filter&&!Array.from(document.querySelectorAll('#found tr[data-net]')).some(r=>r.dataset.net===net))S.filter=''
  const previous=$('#found .table-wrap'),scroll=previous?.scrollTop||0,left=previous?.scrollLeft||0
  draw()
  const active=$('#found tr.nx-picked-trace'),list=$('#found .table-wrap')
  if(list&&active){
   list.scrollTop=scroll;list.scrollLeft=left
   active.focus({preventScroll:true})
   const rect=active.getBoundingClientRect(),port=list.getBoundingClientRect()
   const top=port.top+(list.querySelector('thead')?.offsetHeight||0)
   if(rect.top<top)list.scrollTop+=rect.top-top
   else if(rect.bottom>port.bottom)list.scrollTop+=rect.bottom-port.bottom
  }
  if(matchMedia('(max-width:1050px)').matches)$('.nx-probe')?.scrollIntoView({block:'nearest'})
 }
 return {
  'nx-net':x=>choose(x,false),
  'nx-other':x=>choose(x,true),
  'nx-layout':async({view})=>{await prepareLayout(view);draw()},
  'nx-zoom':({scale})=>scaleSheet(Number(scale))
 }
}

export {boardFile,boardDetails,mappedTrace,boardProbe,traceButton,boardActions,layoutContent,hasLayout,prepareLayout,bindSheet,keyOf}
