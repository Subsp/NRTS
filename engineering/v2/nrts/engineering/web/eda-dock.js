import {S,E,I,ver,button,can,writable,head,data} from './ui.js'
import {boardFile} from './board-probe.js'
import {traceKey,signalKey,swapSignals,kept,describe,fromReceipts} from './eda-review.js'
import {comparePins} from './eda-canvas.js'

export function action(op,label,icon='',key='',cls='',extra=''){
 return `<button type="button" class="${cls}" data-eda="${op}" ${data('key',key)} ${extra}>${icon?I(icon,16):''}${E(label)}</button>`
}
export const compact=(op,label,icon,key='',extra='')=>action(op,'',icon,key,'ep-icon',`title="${E(label)}" aria-label="${E(label)}" ${extra}`)
const status={pending:'待决定',accepted:'已保留',rejected:'已拒绝'}
const note=(s,t)=>`<div class="ep-fact"><span>${E(s)}</span><strong>${E(t)}</strong></div>`
export function welcome(c){
 const {index,review,selected:t}=c
 if(review.items.size)return ''
 const pair=index.pairFor(t)
 const able=can('export')&&head()
 const prompt=(key,label,icon)=>action('prompt',label,icon,key,'ep-suggestion')
 if(c.artChoice&&!c.artChoice.trace)return `<div class="ep-intro">
 <small>${I('pin',15)} 当前图纸标记</small><h3>${E(c.artChoice.label)}</h3>
 <p>标记来自存档图面，尚未与唯一的模型端点配对。请核对原件。</p>
 ${button('checks','查看本版判据','shield','ep-suggestion')}</div>`
 if(!t)return `<div class="ep-intro"><strong>${I('board')} 核对本版图纸</strong><p>当前只有存档配图。可查看工程原件和模型，缺少配对归网时无法从图像判断引脚连接。</p>
 ${able?prompt('model','检查模型约束','shield'):''}${button('checks','查看本版判据','shield','ep-suggestion')}</div>`
 const {pads}=index.signals.get(signalKey(t))
 return `<div class="ep-intro">
 <small>${I('pin',15)} 本机读取　/　${E(t.board_name)} · #${E(t.net_record)}</small>
 <h3>${E(t.net)}</h3>
 <p>${E(pads.slice(0,5).map(p=>p.label).join('　·　'))}${pads.length>5?' 等 '+pads.length+' 个端点':''}</p>
 ${pair?`<div class="ep-suggest"><b>${I('swap',15)} 可核对换脚</b>
 <p>${E(pair.component)} 的两根信号通往同一器件。先对照新旧引脚，再决定是否保留。</p>
 ${action('stage','对照两根信号','diff',pair.key,'ep-entry')}</div>`:
 `<div class="ep-suggest">${note('归网端点',pads.length+' 个')}${note('铜线连续性','未验证')}
 <p>${t.kind==='branch'?'多端网络按焊盘逐项核对，不提供两脚互换。':'此连接没有适用的换脚组合。'}</p></div>`}
 ${able?`<small class="ep-sub">选择问题后可编辑</small>
 ${prompt('trace','核对端点与同名网络','search')}
 ${prompt('risk',pair?'交换引脚会影响什么？':'还缺哪些电气检查？','shield')}`:''}
 </div>`
}

export function afterTurn(c,turn,i){
 if(turn.p!==S.p||turn.b!==S.b||turn.r!==S.r||turn.base)return ''
 const rows=fromReceipts(turn,c.index,boardFile())
 if(!rows.length)return ''
 const options=new Set(rows.map(row=>c.index.pairFor(row)).filter(Boolean))
 return `<section class="ep-receipt" data-owner="${i}"><strong>${I('pin',15)} 回执中的连接</strong>
 <div>${rows.slice(0,6).map(t=>action('locate',t.board_name+' · '+t.net+' #'+t.net_record,'',traceKey(t))).join('')}</div>
 ${options.size?`<p>以下换脚来自本版可核对的端点。</p>${[...options].map(p=>action('inspect-ref',p.label,'diff',p.key,'ep-entry')).join('')}`:''}
 </section>`
}

function card(c,key,item){
 const {index,review}=c,pair=index.pairs.get(key)
 const open=review.active===key,off=item.status==='rejected',retained=item.status==='accepted'
 const signals=swapSignals(pair),focus=signals.find(s=>s.net===review.highlight)
 const title=pair.board_name+' · '+pair.component
 const records=index.pairTraces.get(key)
 const comparison=open&&!off?`<div class="ep-swap-body">
 <div class="ep-diff-toolbar"><span>${focus?E(focus.net):'两根信号'}</span>
 ${focus?action('all-signals','全部') :''}
 ${compact('step','上一根信号','left','-1')}${compact('step','下一根信号','right','1')}</div>
 ${comparePins(pair,records,focus?.net)}
 <div class="ep-directions">${signals.map(s=>`<button type="button" data-eda="signal" ${data('key',traceKey(records[s.from]))}
  aria-pressed="${s===focus}" class="ep-c${s.tone}"><i></i><b>${E(s.net)}</b><span>${E(s.before.terminal)} → ${E(s.after.terminal)}</span></button>`).join('')}</div>
 <small>${E(item.source)}　·　${pair.verified?'接口结果待复算':'无专用接口判据'}</small></div>`:''
 return `<section class="ep-change ${item.status}${open?' ep-open':''}" ${data('pair',key)}>
 <div class="ep-change-head">
 <button type="button" data-eda="inspect" ${data('key',key)} aria-expanded="${open&&!off}" title="${E(pair.label)}">
 ${I('swap',16)}<b>${E(title)}</b><small>${status[item.status]}</small></button>
 ${compact('drop','移除此组','close',key)}</div>
 ${comparison}
 ${!open||off?`<div class="ep-brief">${E(pair.nets.join(' / '))}</div>`:''}
 <div class="ep-decide">${off||retained?action('reset-one','重新考虑','restore',key):''}
 ${!retained?action('keep','保留','check',key,'ep-keep'):''}
 ${!off?action('reject','拒绝','close',key,'ep-reject'):''}</div></section>`
}

export function reviewList(c){
 const {review:r}=c
 if(!r.items.size)return ''
 return `<section class="ep-review-box">
 <div class="ep-review-title"><button type="button" data-eda="fold" aria-expanded="${!r.compact}">${I(r.compact?'right':'down',14)} 审查改动 <b>${r.items.size}</b></button>
 ${r.items.size>1&&!r.compact?action('keep-all','全保留')+action('reject-all','全拒绝'):''}</div>
 ${r.compact?'':[...r.items].map(([k,x])=>card(c,k,x)).join('')}
 ${r.compact?'':'<p class="ep-scope">只改模型与板图副本的归网，不重布铜线。预演后仍需确认保存。</p>'}
 </section>`
}
export function submitBar({review:r}){
 if(!r.items.size)return ''
 const n=kept(r).length,pending=[...r.items.values()].filter(x=>x.status==='pending').length
 const next=!n&&!pending?'<small>保留原接线</small>':writable()?action('preview','预演 '+n+' 组','play','','major',n?'title="只预演已保留的组"':'disabled title="请先保留至少一组"'):
  can('branch')?button('fork','新建方案继续','branches','major','title="从当前版本建方案，保留本次决定"'):'<small>只读核对</small>'
 const counts=[[n,'保留'],[pending,'待决定'],[r.items.size-n-pending,'拒绝']].filter(([count])=>count)
 return `<span class="ep-review-status">${counts.map(([count,label])=>count+' '+label).join('　·　')}</span>${next}`
}

export function references(c){
 if(!can('export')||!head())return ''
 if(c.artRef&&S.session.electronicsExport)return `<div class="ep-tokens"><span>${E(c.artRef.name+' · '+c.artRef.label)} ${compact('remove-art','移除图纸引用','close')}</span></div>`
 if(!c.index.signals.size)return ''
 const pins=c.refs.map(key=>c.index.traces.get(key)).filter(Boolean)
 return `<div class="ep-tokens">
 ${pins.map(t=>`<span title="${E(describe(t,c.index))}">${action('locate',t.board_name+' · '+t.net+' #'+t.net_record,'pin',traceKey(t))}
 ${compact('unpin','移除引用 '+t.net,'close',traceKey(t))}</span>`).join('')}
 ${action('mention','引用信号','plus','','ep-mention')}
 </div><div id="ep-mentions" hidden></div>`
}
export function compose(c,text){
 if(!text.trim())return ''
 if(S.page==='layout'&&c.artRef&&S.session.electronicsExport)return `[${ver(S.r)} 图纸标记 ${c.artRef.name} · ${c.artRef.label}，归网未核对]\n\n${text}`
 const chosen=c.refs.map(key=>c.index.traces.get(key))
 if(!chosen.length)return text
 if(chosen.some(x=>!x))throw new Error('引用已过期，请重新选择信号。')
 const prefix=chosen.map(t=>describe(t,c.index)).join('\n')
 return `[${ver(S.r)} 已保存的归网记录]\n${prefix}\n\n${text}`
}


// Numeric changes come from the authenticated preview receipt, never from
// parsing the answer. The standard adoption action still re-runs the subset.
const decisions=new WeakMap()
export function parameters(turn,i){
 const keys=Object.keys(turn.proposal||{})
 if(!keys.length)return ''
 const chosen=decisions.get(turn)||new Map()
 const enabled=turn.ok&&writable()&&turn.p===S.p&&turn.b===S.b&&turn.r===S.r
 const indexed=new Map(S.doc.index.parameters.map(p=>[p.key,p]))
 const eligible=k=>enabled&&indexed.get(k)?.editable
 const kept=keys.filter(k=>eligible(k)&&chosen.get(k)==='accepted')
 const decide=(key,choice,label,icon='',cls='')=>action('parameter',label,icon,key,cls,data('choice',choice))
 return `<section class="ep-numbers" id="take-${i}" data-which="${i}">
 <div class="ep-review-title"><b>审查参数 · ${keys.length}</b><span class="grow"></span>
 ${enabled&&keys.length>1?decide('','accepted','全保留')+decide('','rejected','全拒绝'):''}</div>
 ${keys.map(k=>{
   const p=indexed.get(k),value=turn.proposal[k],s=chosen.get(k)||'pending'
   const split=k.split('::'),title=split.slice(-2).join(' · ')
   return `<section class="ep-change ${s}" title="${E(k)}"><div class="ep-param-title">
    <strong>${E(title)}</strong><small>${eligible(k)?status[s]:'只读'}</small></div>
    <div class="ep-value"><code>${E(p?.value??'—')}</code>${I('go',16)}<b>${E(value)}</b><span>${E(p?.unit||'')}</span></div>
    ${eligible(k)?`<div class="ep-decide">
     <input hidden type="checkbox" ${data('key',k)} ${kept.includes(k)?'checked':''}>
     ${s!=='pending'?decide(k,'pending','重新考虑','restore'):''}
     ${s!=='accepted'?decide(k,'accepted','保留','check','ep-keep'):''}
     ${s!=='rejected'?decide(k,'rejected','拒绝','close','ep-reject'):''}</div>`:''}
   </section>`
 }).join('')}
 ${enabled?button('adopt','只预演已保留的 '+kept.length+' 项参数','play','major wide',data('turn',i)+(kept.length?'':' disabled')):'<p>可在开发中的独立方案重新询问并预演。</p>'}
 </section>`
}
export function chooseNumber(el){
 const box=el.closest('.ep-numbers'),i=Number(box?.dataset.which),turn=S.talks?.[i]
 const {key,choice}=el.dataset
 if(!turn?.ok||!turn.proposal||!Object.hasOwn(status,choice)||!writable()||turn.p!==S.p||turn.r!==S.r||turn.b!==S.b)
  throw new Error('这份提议已经过期，请重新核对。')
 const chosen=decisions.get(turn)||new Map()
 for(const k of Object.keys(turn.proposal))if(!key||key===k)chosen.set(k,choice)
 decisions.set(turn,chosen)
 box.outerHTML=parameters(turn,i)
}
