import {S,E,$,api,button,badge,data,openDialog,hint,ver,last,head,current,alertBar} from './ui.js'
import {ok} from './forms.js'

let local=null
export function reset(){local=null}
const motionLabel={stable:'已稳定',guard_false:'守卫不允许',unhandled:'未处理事件',satisfied:'满足',violated:'不满足',not_applicable:'不适用',undecided:'未决',holds:'通过',fails:'未通过'}
const result=x=>motionLabel[x]||x
const mark=x=>badge(result(x),['stable','satisfied','holds'].includes(x)?'ok':['fails','violated','guard_false','unhandled'].includes(x)?'bad':'gold')
function lines(d){
 const seen=new Set(),rows=[]
 function add(src){
   if(!src?.file||!Number.isInteger(src.row))return
   const k=JSON.stringify([src.file,src.row])
   if(!seen.has(k)){rows.push({file:src.file,row:src.row});seen.add(k)}
 }
 if(d.basis==='register_sources')for(const r of d.rows){add(r);add(r.leftSource);add(r.rightSource);add(r.source)}
 for(const r of d.sourceRows?.rows||[])add(r)
 return rows
}
export function actionsFor(x,i){
 const a=[],seen=new Set()
 for(const {receipt,content:y} of x.citations||[]){
   const b=data('turn',i)+' '+data('receipt',receipt)
   if(y.basis==='state_trace'&&y.trial)a.push(button('evidence-trial','代入回放条件 #'+receipt,'clock','small',b))
   else if(y.basis==='machine_catalog'&&!x.citations.some(c=>c.content.basis==='state_trace'))a.push(button('evidence-motion','查看状态机','clock','small',b))
   if(y.basis==='verified_pin_binding')a.push(button('open-binding','重读逐脚绑定','pin','small'))
   if(y.basis==='terminal_review')a.push(button('terminal-cite','核对 '+y.ref+'.'+y.pin+' 原件','pin','small',data('layout',y.layout)+' '+data('ref',y.ref)+' '+data('pin',y.pin)))
   if(y.basis==='reread_paired_files')a.push(button('evidence-board','回到板级归网','graph','small',b))
   const rows=lines(y)
   for(const [j,row] of rows.entries()){
     const label=row.file+' · '+row.row+' 行'
     if(seen.has(label)||seen.size>=9)continue
     seen.add(label)
     a.push(button('evidence-line',label,'files','small',b+' '+data('index',j)))
   }
   if(rows.length&&!a.some(v=>v.includes('evidence-tables')))a.push(button('evidence-tables','核对工程表格','review','small',b))
 }
 return a.length?`<div class="actions evidence-jumps">${a.join('')}</div>`:''
}
function detail(y,name){
 if(y.basis==='register_sources'){
   const rows=y.rows.slice(0,6)
   return `<div class="stack">${y.paired?badge('模型与表格一致','ok'):badge('原表与模型不同','bad')}
   ${rows.map(r=>`<div class="line"><b class="break">${E(r.label||r.connection)}</b>${r.status?`<span>${E(r.left)} ≤ ${E(r.right)} ${E(r.unit||'')}　${mark(r.status)}</span>`:badge(r.reason||'缺少依据','gold')}</div>`).join('')}
   ${!rows.length?'本项没有返回记录。':y.total>rows.length?'另有 '+(y.total-rows.length)+' 项，请在工程表格中核对。':''}</div>`
 }
 if(y.basis==='machine_catalog')return E(y.available?y.rows.map(r=>r.machine+' · '+r.events.length+' 个已列事件').join(' ／ '):y.reason||'无可回放状态机')
 if(y.basis==='state_trace')return `<div class="line"><b>${E(y.trial.events.map(last).join(' → ')||'空序列')}　·　${E(last(y.current))}</b>${mark(y.status)}${y.observation?mark(y.observation.status):''}</div>
 <p>本次经过 ${y.actual.statesVisited} 个状态和 ${y.actual.transitionsTaken} 条迁移。${y.exploration?(y.exploration.reachabilityComplete?'已在固定守卫下查完可达状态。':'仍有未探明的路径。'):''}</p>`
 if(y.basis==='verified_pin_binding')return E(y.pins+' 个引脚，'+y.linked+' 项关联，'+y.explicitlyOpen+' 个明确留空。')
 if(y.basis==='reread_paired_files')return E('本版重读 '+y.layouts.length+' 个已列版图，共匹配 '+y.total+' 条记录。')
 if(name==='overview')return E(y.models+' 份模型，'+y.objects+' 个对象，'+y.connections+' 条连接。'+(y.blockedReasons?'当前有 '+y.blockedReasons+' 项阻断。':'未发现当前判据的阻断。'))
 if(name==='checks')return y.blocks?.length?y.blocks.map(t=>`<div class="break">${E(t)}</div>`).join(''):E('本版未报告阻断理由。仍需核对未覆盖项。')
 return E(y.total!=null?'本次检索有 '+y.total+' 项。':'已读回。')
}
function showLocal(x,names){
 const okCount=x.events.filter(t=>t.ok).length
 const cells=x.events.map(ev=>{
   const y=x.citations.find(t=>t.receipt===ev.receipt)?.content
   return `<section class="proof-call"><div class="line"><b>#${ev.receipt}　${E(names[ev.tool]||ev.tool)}${y?.section==='missing'?' · 缺项':''}</b>${badge(y?'已取回 · '+ev.elapsed+' 秒':'未取回',y?'ok':'bad')}</div>
   ${y?detail(y,ev.tool)+`<details class="fold"><summary>核对工具原始回执</summary><pre class="codebox">${E(JSON.stringify(y,null,2))}</pre></details>`:hint('请核对版本、权限及观测条件，未取得该项依据。'+E(ev.code),'warn')}</section>`
 }).join('')
 openDialog('助手工具 · 本机取证',`<div class="stack"><div class="line"><b>${E(ver(S.r))}　取回 ${okCount} / ${x.events.length} 份</b>${badge('未连接模型服务','blue')}</div>
 <p>直接调用工程对话使用的本机工具。取回回执只说明调用成功，各项工程结论请分开核对。未保存改动，无实物签核。</p>
 ${x.limited?hint('本次只核对前八项，尚有工具未调用。','warn'):''}${cells}${actionsFor(x,-1)}</div>`,ok(),'large')
}
export function actions({go,draw},names){
 function cited({turn,receipt}){
   const t=Number(turn)===-1?local:S.talks[Number(turn)]
   const c=t?.citations?.find(z=>z.receipt===Number(receipt))
   if(!c||t.p!==S.p||t.b!==S.b||t.r!==S.r||!head())throw new Error('回执范围已变化，请在本版重新核对。')
   return c.content
 }
 return {
  'local-evidence':async()=>{
    const context=current()
    const same=S.motion?.cat?.revision===S.r&&S.motion?.cat?.branch===S.b
    const trial=same&&S.motion.result?S.motion.trial:null
    const r=await api('localEvidence',{...context,base:S.talkBase||null,focus:S.talkFocus||'',trial})
    if(context.r!==S.r||context.p!==S.p||context.b!==S.b)throw new Error('版本已变化，请刷新后复核。')
    local={...r,...context}
    showLocal(local,names)
  },
  'evidence-trial':async input=>{
    const t=structuredClone(cited(input).trial)
    await go('motion')
    if(!S.motion?.cat?.machines.some(y=>y.machine===t.machine))throw new Error('本版找不到回执内的状态机。')
    Object.assign(S.motion,{trial:t,step:0,result:null});draw()
    alertBar('已代入原条件。请检查观测量，点击「执行回放」独立核对。')
  },
  'evidence-line':async input=>{
    const row=lines(cited(input))[Number(input.index)]
    if(!row)throw new Error('回执不含此行。')
    await go('tables')
    const mod=await import('./tables.js')
    await mod.showRow({file:row.file,row:row.row})
  },
  'evidence-tables':async input=>{cited(input);await go('tables')},
  'evidence-motion':async input=>{cited(input);await go('motion')},
  'evidence-board':async input=>{cited(input);await go('board')}
 }
}

