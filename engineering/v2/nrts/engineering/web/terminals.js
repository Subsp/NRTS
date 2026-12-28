import {S,E,$,api,button,badge,code,current,data,hint,opt,openDialog,row,ver,head} from './ui.js'
import {ok,cancel,val} from './forms.js'

const label={verified:['本端已核对','ok'],partial:['部分依据','gold'],unresolved:['无法唯一定位','gold'],conflict:['依据冲突','bad']}
const tag=(v,n)=>v?badge(n,'ok'):badge('待核','gold')
function form({board='',ref='',pin=''}={}){
 const a=S.board?.boards
 if(!head()||!a?.length)throw new Error('请先回到方案最新版本，打开板级接线。')
 const k=board||(S.boardPart&&S.boardPart!=='*'?S.boardPart:a.find(v=>v.assigned)?.key||a[0].key)
 openDialog('按端子复核原件',`<div class="stack">
 <label>限定版图<select id="terminal-board">${a.map(v=>opt(v.key,v.name+' / '+v.layout+(v.assigned?' · 已登记归属':' · 未确认归属'),k)).join('')}</select></label>
 <div class="cols"><label>器件位号<input id="terminal-ref" autocomplete="off" autofocus maxlength="128" value="${E(ref)}"></label>
 <label>引脚号<input id="terminal-pin" autocomplete="off" maxlength="128" value="${E(pin)}"></label></div>
 <p class="caption">保留图纸上的大小写与前导零。使用本版原件重新核对原理图实例、符号引脚、封装和版图焊盘。也可在接线表中直接点焊盘记录号。</p>
 ${hint('仅在选定版图核对，不能用其他版图的同名网络补全连接。')}</div>`,cancel()+button('terminal-run','重读并复核','go','major'))
}
function view(x,back=null){
 const d=x.ref+'.'+x.pin,pin=x.proofs.find(t=>t.kind==='pin'),foot=x.proofs.find(t=>t.kind==='footprint')
 const span=(name,key,lines)=>`<div class="path-block"><small>${E(name)}</small><b>${E(key||'缺少依据')}</b><small>${lines?'原件行 '+E(lines):'尚未定位'}</small></div>`
 const flow=span('原理图引脚',d,pin?.line)+span('器件型号与封装',x.model,foot?.line)+span('版图焊盘',x.pads.length?d:'',x.pads.join(' / '))+span('本版网络',x.net,x.netLine)
 const network=x.net&&S.board?.traces?.filter(v=>v.board===x.board&&v.net_record===x.netLine&&v.records.some(r=>x.pads.includes(r)))||[]
 const cite=x.proofs.map(v=>`<details class="fold"><summary>${E(v.label)}　·　原件第 ${v.line} 行</summary>${v.text?`<pre class="codebox">${E(v.text)}</pre>${v.truncated?'<p class="caption pad">原文较长，只展示开头节选。</p>':''}`:'<p class="caption pad">当前权限可查看定位，原件节选需要导出权限。</p>'}</details>`).join('')
 const peers=x.peers.map((v,i)=>`<tr><td><b>${E(v.ref||'无位号')}.${E(v.pin)}</b><small>焊盘记录 ${v.line}</small></td>
 <td>${tag(v.verified,'版图已定位')}</td><td class="break">${E(v.placementDetail)}</td>
 <td>${v.ref&&v.pin?button('terminal-peer','反向复核','branches','small',data('index',i)):'—'}</td></tr>`).join('')
 const nav=(x.offset?button('terminal-page','上一页','left','small',data('offset',Math.max(0,x.offset-12))):'')+(x.next!=null?button('terminal-page','下一页','right','small',data('offset',x.next)):'')
 S.terminal={x,back}
 openDialog('端子复核　/　'+d,`<div class="stack">
 <div class="line"><div><b>${E(x.layout)}</b>　·　${E(ver(S.r))}　·　${(x.elapsedMs/1000).toFixed(1)} 秒</div>${badge(...label[x.status])}</div>
 <div class="terminal-path">${flow}</div>
 ${hint(x.detail,x.status==='verified'?'ok':'warn')}
 <div class="line"><b>同网对端焊盘　${x.total}</b><div class="actions">${nav}</div></div>
 ${peers?`<div class="table-wrap"><table class="narrow terminal-peers"><thead><tr><th>位号与脚号</th><th>版图</th><th>原理图实例</th><th></th></tr></thead><tbody>${peers}</tbody></table></div>`:''}
 ${x.total>12?`<small>本页第 ${x.offset+1} 至 ${x.offset+x.peers.length} 项。分页会重新核对原件。</small>`:''}
 ${hint(x.notice,'warn')}
 <div class="line"><b>原件依据　${x.proofs.length} 条</b><div class="actions">${network.slice(0,5).map(t=>button('diagram-line','拓扑 · 第 '+t.line+' 行','graph','small',data('file',Object.keys(S.doc.revision.files).find(n=>n.split('/').pop().toLowerCase()==='d00.sysml'))+' '+data('line',t.line))).join('')}</div></div>
 <div class="terminal-proof">${cite}${x.peers.filter(v=>v.text).map(v=>`<details class="fold"><summary>同网对端 ${E(v.ref)}.${E(v.pin)}　·　原件第 ${v.line} 行</summary><pre class="codebox">${E(v.text)}</pre>${v.truncated?'<p class="caption pad">仅显示原文节选。</p>':''}</details>`).join('')}</div>
 <details class="fold"><summary>原件和模型的版本摘要</summary><div class="pad">
 ${row('原件成员',E(x.member))}${row('符号标识',E(x.symbol||'待核'))}${row('封装标识',E(x.footprint||'待核'))}${row('原件摘要',code(x.archiveSha,64))}${row('模型摘要',code(x.modelSha,64))}</div></details></div>`,
 (back?button('terminal-back','回到上个端子','left'):'')+button('terminal-more','查另一端子','search')+ok(),'large')
}
async function run(input,back=null){
 const q=current()
 const x=await api('terminalReview',{...q,...input})
 if(x.revision!==S.r||x.branch!==S.b||x.project!==S.p)throw new Error('当前工程或方案已变化，请重新复核。')
 view(x,back)
}
function state(){
 const s=S.terminal
 if(!s||s.x.revision!==S.r||s.x.branch!==S.b||s.x.project!==S.p)throw new Error('记录已过期，请重新复核。')
 return s
}
export function actions(){
 return {
 'terminal-open':form,
 'terminal-run':()=>run({board:val('terminal-board'),ref:val('terminal-ref'),pin:val('terminal-pin')}),
 'terminal-pad':({board,record})=>run({board,record:Number(record)}),
 'terminal-page':({offset})=>{const {x,back}=state();return run({board:x.board,ref:x.ref,pin:x.pin,offset:Number(offset)},back)},
 'terminal-peer':({index})=>{const {x}=state(),v=x.peers[Number(index)]
   return run({board:x.board,record:v.line,ref:v.ref,pin:v.pin},{board:x.board,ref:x.ref,pin:x.pin,offset:x.offset})},
 'terminal-back':()=>run(state().back),
 'terminal-more':()=>form(state().x),
 'terminal-cite':async({layout,ref,pin})=>{
    if(!S.board)S.board=await api('board',current())
    const bs=S.board.boards.filter(b=>b.name===layout)
    if(bs.length!==1)throw new Error('版图名称未能唯一定位。')
    await run({board:bs[0].key,ref,pin})
 }
 }
}

