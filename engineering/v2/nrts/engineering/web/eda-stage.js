import {artwork,partsOf,marks} from './eda-artwork.js'
import {S,E,I,fmt,opt,data,button,square,can,head,ver,badge} from './ui.js'
import {state,location,pageBtn} from './station.js'
import {hasLayout,boardFile} from './board-probe.js'
import {board as sourceRecords} from './modules.js'
import {ruleList} from './panels.js'
import {traceKey,signalKey,findMatches,previewing} from './eda-review.js'
import {netGraph,upright} from './eda-canvas.js'
import {action,compact} from './eda-dock.js'

export function signalList(c){
 const results=findMatches(c.index,c.query,c.filter)
 const current=c.selected&&signalKey(c.selected)
 const pos=results.findIndex(x=>x.id===current),length=80
 const start=Math.min(Math.max(0,results.length-1),c.start??(pos<0?0:Math.floor(pos/length)*length))
 return `<div class="ep-results-head"><span>网络</span><span>${fmt(results.length)}</span></div>`+
 (results.length?results.slice(start,start+length).map(({id,first:t,pads})=>{
  const p=c.index.pairFor(t),status=c.review.items.get(p?.key)?.status
  return `<button type="button" data-eda="locate" ${data('key',traceKey(t))} aria-pressed="${current===id}"
   title="${E(t.board_name+' · '+t.net+' #'+t.net_record+'　'+pads.slice(0,8).map(p=>p.label).join('、'))}">
   <span>${I(t.kind==='branch'?'branches':'route',15)}<b>${E(t.net)}</b>
   ${p?`<i class="${status||''}">${I(status==='accepted'?'check':status==='rejected'?'close':'swap',13)}</i>`:''}</span>
   <small>${E(t.board_name)} · #${t.net_record}　${pads.length} 端</small></button>`
 }).join(''):'<p>没有匹配网络</p>')+
 (results.length>length?`<div class="ep-pager">${compact('page','上一批','left',String(start-length),start?'':'disabled')}
  ${start+1}–${Math.min(start+length,results.length)}${compact('page','下一批','right',String(start+length),start+length<results.length?'':'disabled')}</div>`:'')
}
function explorer(c){
 const boards=c.index.board.boards
 return `<aside id="ep-nets" aria-label="网络选择">
 <div class="ep-search"><label>${I('search',15)}<input id="ep-query" type="search" placeholder="查信号或引脚" aria-label="查信号或引脚" value="${E(c.query)}" maxlength="140"></label>
 ${boards.length>1?`<select id="ep-filter" aria-label="筛选版图">${opt('*','全部版图',c.filter)}${boards.map(b=>opt(b.key,b.name+' / '+b.layout,c.filter)).join('')}</select>`:''}</div>
 <div id="ep-results">${signalList(c)}</div>
 ${c.index.pairs.size?action('options','换脚候选　'+c.index.pairs.size,'swap','','ep-library'):''}</aside>`
}
function tools(c){
 const inLayout=S.page==='layout'
 const tab=(key,label,icon,on)=>action('view',label,icon,key,'ep-view',`aria-pressed="${on}"`)
 return `<div class="ep-bar">
 ${button('nav','工程','files','ep-tree','title="显示工程资源管理器"')}
 ${S.board?compact('nets','显示或隐藏网络列表','sideLeft','','aria-pressed="'+(!c.hiddenNets)+'"'):''}
 <div class="ep-tabs">
 ${S.board?tab('graph','归网图','graph',!inLayout&&!c.records):''}
 ${hasLayout()?tab('board','PCB','pcb',inLayout&&state().figure?.view==='board')+
  (S.doc.revision.files['Schematic.svg']?(tab('schematic','原理图','circuit',inLayout&&state().figure?.view==='schematic')+tab('both','双图','sideLeft',inLayout&&state().figure?.view==='both')):''):''}
 ${S.board?tab('records','原件记录','source',!inLayout&&c.records):''}
 </div><span class="grow"></span>
 ${c.review.items.size? action('open-review','审查 '+c.review.items.size,'diff','','ep-count'):''}
 ${action('dock','助手','assistant','','ep-dock-btn','title="显示或隐藏工程助手"')}
 </div>`
}
function zoomBar(c,drawing=false){
 const v=drawing?state().figure.scale:c.zoom
 const zoom=(val,label,icon)=>drawing?square('nx-zoom',label,icon,data('scale',val)):compact('zoom',label,icon,String(val))
 return `<div class="ep-zoom">${zoom(-1,'缩小','minus')}<output id="${drawing?'nx-zoom-label':'ep-scale'}">${Math.round(v*100)}%</output>${zoom(1,'放大','plus')}${zoom(0,'适应窗口','fit')}</div>`
}
function drawingPanel(c){
 const f=state().figure,sheets=partsOf(f),pick=c.artChoice
 const hot=sheets.some(s=>marks(s,c.index).items.length)
 const label=pick?pick.label:c.selected&&hot&&sheets.some(s=>marks(s,c.index).items.some(i=>i.trace&&i.net===c.selected.net))?c.selected.net:''
 return `<div class="ep-drawing">
 <div class="ep-caption">${I('files',15)}<b>${sheets.length===2?'原理图与 PCB':E(sheets[0].name)}</b>${badge('存档只读','blue')}
 <span class="grow"></span>${zoomBar(c,true)}</div>
 ${artwork(c,f)}
 <div class="ep-caption"><span title="${E(sheets.map(v=>v.name+' · '+v.sha).join(' / '))}">${I('check',15)} 摘要相符</span>
 ${label?`<strong class="ep-art-label">${E(label)}</strong>`:hot?'<span>选取图中标记</span>':''}
 <span class="grow"></span>${c.selected&&(!pick||pick.trace)?action('view','归网图','route','graph'):''}${pageBtn('files','工程原件','files')}</div>
 </div>`
}
function graphPanel(c){
 const {index,selected:t,review:r}=c
 if(!t)return `<div class="ep-no-net"><p>本版没有已映射的网络。请核对未映射范围与原始记录。</p>${action('view','原件记录','source','records')}</div>`
 const pair=index.pairFor(t),group=index.signals.get(signalKey(t)),candidate=previewing(r,pair)
 const reviewable=pair&&r.items.has(pair.key)&&r.items.get(pair.key).status!=='rejected'
 const n=pair?.lines.indexOf(t.line)
 const labels=pair?[pair.peers[n],pair.terminals[candidate?1-n:n]]:group.pads.map(p=>p.label)
 const line=labels.slice(0,5).map(E).join(' <i>─</i> ')+(labels.length>5?' …':'')
 const marked=r.items.get(pair?.key)?.status
 return `<div class="ep-net-canvas${candidate?' ep-preview':''}">
 <div class="ep-scene-head"><span class="ep-layout-id">${E(t.board_name)}</span><strong>${E(t.net)}</strong><span class="ep-no">#${t.net_record}</span>
 <span class="grow"></span>
 ${reviewable?`<div class="ep-mode">${action('mode','当前','','now','',`aria-pressed="${!candidate}"`)}
 ${action('mode','换脚预览','','preview','',`aria-pressed="${candidate}"`)}</div>`:`<span class="ep-saved">${E(ver(S.r))} · 当前</span>`}</div>
 <div id="ep-pan" tabindex="0" aria-label="归网图。拖动平移，按住 Ctrl 或 ⌘ 滚动缩放">
 <div class="ep-paper" style="width:${100*c.zoom}%;height:${100*c.zoom}%">${netGraph(index,t,group,r)}${upright(index,t,group,r)}</div></div>
 <div class="ep-scene-foot"><span><i></i>${candidate?'换脚预览 · 未保存':'端点归网 · 非铜线走向'}</span>${zoomBar(c)}</div></div>
 <div class="ep-selection"><div class="ep-selected-text"><strong>${E(t.net)}</strong><span title="${E(labels.join(' · '))}">${line}</span></div><span class="grow"></span>
 ${can('export')&&head()?action('pin','引用','plus',traceKey(t),'ep-ref'):''}
 ${pair?action('stage',marked==='rejected'?'查看决定':marked?'查看审查':'审查换脚','swap',pair.key,'major'):
   action('detail','核对端点','pin','pads','ep-more')}
 </div>`
}
function detailBar(c){
 const t=c.selected,isDrawing=S.page==='layout'
 const tab=(key,label,icon)=>action('detail',label,icon,key,'',`aria-pressed="${c.detail===key}"`)
 const n=S.board?.failed_rules||0
 const mark=S.doc.revision.meta.board?.changes
 const status=mark?.length?button('board-view','本版变化 '+mark.length,'diff','small ep-changed'):''
 return `<section class="ep-info ${c.collapsed?'ep-shut':''}">
 <header>${t?tab('pads','端点 '+c.index.signals.get(signalKey(t)).pads.length,'pin'):''}
 ${S.board?tab('checks','检查'+(n?' '+n:''),'shield'):''}
 ${isDrawing?tab('source','图纸','files'):''}${status}<span class="grow"></span>
 ${compact('collapse',c.collapsed?'展开详情':'收起详情',c.collapsed?'up':'down')}</header>
 ${c.collapsed?'':`<div class="ep-detail">${details(c)}</div>`}</section>`
}
function details(c){
 const t=c.selected,files=S.doc.revision.files
 if(c.detail==='source'||!S.board){
  const binding=['Board.epro2','Circuit.sysml','handoff.json'].every(k=>files[k])&&head()&&S.doc.branch.state==='open'
  return `<p>存档图面不随换脚预览变化。请在归网图核对模型连接，几何修改需另行复核。</p>
  <div class="ep-cross">${binding?button('open-binding','核对逐脚绑定','pin','small major'):''}
  ${pageBtn('bench','电路试验','circuit')}${pageBtn('topology','拓扑','graph')}
  ${S.session.archiveInstalled?pageBtn('electronics','规则检查','shield'):''}</div>`
 }
 if(!t||c.detail==='checks'){
  return `<div class="ep-rules">${ruleList(S.board.checks)}${ruleList(S.board.rules)}
   <p>${E(S.board.rules_note)}</p>${button('checks','本版判据','shield','small')}</div>`
 }
 const group=c.index.signals.get(signalKey(t)),candidate=previewing(c.review,c.index.pairFor(t))
 const pad=p=>`<button type="button" data-eda="locate" ${data('key',p.key)} aria-pressed="${p.key===traceKey(t)}">
 <b>${E(p.label)}</b><small>焊盘 #${p.record}</small>${I('pin',13)}</button>`
 return `<div class="ep-source-row">
 <b>${candidate?'当前归网（保存前）':'当前归网'}</b>${location({file:boardFile(),line:t.line})}
 <span class="grow"></span>${button('diagram-line','定位拓扑','graph','link',data('file',boardFile())+' '+data('line',t.line)+' '+data('net',traceKey(t)))}</div>
 <div class="ep-pads">${group.pads.map(pad).join('')}</div>
 <div class="ep-fine">${t.ambiguous_records?.length?'存在同名焊盘，请核对原件记录号。':t.same_name_boards>1?'另有同名网络，已按版图和归网记录区分。':''}${t.routing?.total?fmt(t.routing.total)+' 条布线记录。':''}铜线连续性未验证。</div>`
}
export function stageView(c){
 const records=S.page==='board'&&c.records
 const main=records?`<div class="ep-original">${sourceRecords()}</div>`:
  `<div class="ep-area${c.hiddenNets?' ep-no-tree':''}${c.networkDrawer?' ep-with-drawer':''}">
   ${S.board?explorer(c):''}
   <div class="ep-work">${S.page==='layout'?drawingPanel(c):graphPanel(c)}${detailBar(c)}</div></div>`
 return tools(c)+main
}
