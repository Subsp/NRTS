import * as Player from './compare-run.js'
import {stateWaveform} from './cockpit.js'
import {S,E,$,$$,api,badge,button,data,daytime,code,head,can,writable,current,hint,empty,panel,row,ver,last,opt} from './ui.js'
import {heading,revbar,tab,lineFile} from './panels.js'
import {saveFile} from './workflow.js'
const status={stable:'运行至稳定状态',guard_false:'守卫条件不满足',unhandled:'没有匹配事件的迁移',limit:'达到步数上限',undecided:'未决',cycle:'遇到自发循环',ambiguous:'迁移不唯一',violated:'未满足',satisfied:'满足',not_applicable:'不适用'}
const metrics={events:'消费事件次数',entries:'进入状态次数',first_entry:'首次进入的步号',transitions:'迁移次数',steps:'运行步数',consumed:'已处理事件数',final:'最终位于该状态'}
const B=(act,label,ic='',attrs='',cls='small')=>button('motion-'+act,label,ic,cls,attrs)
const signal=k=>badge(status[k]||k,k==='satisfied'||k==='stable'?'ok':k==='not_applicable'||k==='undecided'?'gold':'bad')
export const available=()=>S.doc?.index?.objects?.some(x=>['state','StateDefinition','StateUsage'].includes(x.kind))
const locate=r=>r?.file?lineFile(r.file,r.line||0):''
const selected=()=>S.motion.cat.machines.find(m=>m.machine===S.motion.trial.machine)
const requirement=()=>selected()?.requirements.find(v=>v.requirement===S.motion.trial.requirement)
const start=machine=>({machine,events:[],maxSteps:64,pathBudget:16})
const titleFor=(k,choices)=>choices.filter(v=>last(v)===last(k)).length>1?k:last(k)
function targets(metric){
 const m=selected()
 return metric==='events'?m.events:metric==='transitions'?m.transitions.map(t=>t.path):['entries','first_entry','final'].includes(metric)?m.states:[]
}
function emptyReading(kind){
 if(kind==='Boolean')return {metric:'final',target:''}
 return {metric:'',target:''}
}
export async function prepare(){
 if(!head()){S.motion=null;return}
 const scope=current()
 const cat=await api('motionCatalog',scope)
 if(S.r!==scope.r||S.b!==scope.b||S.p!==scope.p)throw new Error('当前工程已变化，请重开回放。')
 const carry=S.motion&&S.motion.cat.revision===S.r&&S.motion.cat.branch===S.b
 S.motion={cat,trial:carry?S.motion.trial:start(cat.machines[0]?.machine||''),result:carry?S.motion.result:null,step:carry?S.motion.step:0}
}
function inputs(){
 const {cat,trial:t}=S.motion,m=selected(),req=requirement()
 return panel('回放条件',`<div class="pad stack">
 <label>状态机<select id="motion-machine">${cat.machines.map(v=>opt(v.machine,v.machine,t.machine)).join('')}</select></label>
 <div class="line"><span>初始　<b class="mono">${E(last(m.initial))}</b></span> ${locate(m)}</div>
 <div><div class="line"><b>按顺序添加事件</b>${B('clear','清空','','','link')}</div>
 <div class="actions">${m.events.map((v,i)=>B('add',titleFor(v,m.events),'plus',data('index',i)+' '+`title="${E(v)}"`)).join('')||'<span class="caption">此机仅有自发迁移</span>'}</div></div>
 <div class="motion-inputs">${t.events.map((v,i)=>`<div><span>${i+1}</span><b class="ellipsis" title="${E(v)}">${E(titleFor(v,m.events))}</b>${B('remove','移除','',data('index',i),'link')}</div>`).join('')||'<p class="caption">空序列将从初态检查自发迁移。</p>'}</div>
 <label>代入本次需求<select id="motion-requirement">${opt('','仅回放，不核对需求',t.requirement||'')}${m.requirements.map(x=>opt(x.requirement,x.requirement,t.requirement)).join('')}</select></label>
 ${req?`<div class="motion-spec">
 <p class="caption">为每个观测字段选择量和目标。${locate(req)}</p>
 ${req.fields.map((field,i)=>{
   const allowed=req.types[field]==='Boolean'?['final']:Object.keys(metrics).filter(k=>k!=='final')
   const v=t.bindings[field],opts=targets(v.metric)
   return `<div><b class="break">${E(field)}</b>
   <select data-reading="${i}" aria-label="${E(field)} 观测量">${opt('','选择观测量',v.metric)}${allowed.map(n=>opt(n,metrics[n],v.metric)).join('')}</select>
   ${opts.length?`<select data-probe="${i}" aria-label="${E(field)} 目标">${opt('','选择目标',v.target)}${opts.map(k=>opt(k,titleFor(k,opts),v.target)).join('')}</select>`:''}</div>`
 }).join('')}</div>`:''}
 <details class="fold"><summary>步数与可达性探索</summary><div class="pad cols">
 <label>最多步数<input id="motion-limit" type="number" min="1" max="256" value="${t.maxSteps}"></label>
 <label>探索次数<input id="motion-budget" type="number" min="0" max="256" value="${t.pathBudget}"></label></div>
 <p class="caption pad">探索次数为 0 时只计算本次序列。最多 128 个输入，最多 256 步。</p></details>
 ${B('run','执行回放','go','','major wide')}
 </div>`,badge('只读','blue'))
}
function sequence(){
 const m=selected(),{result:x,step}=S.motion
 const trace=x?.trace||[],parts=[m.initial,...trace.map(t=>t.target)]
 const here=parts[step]||m.initial
 const chart=parts.map((k,i)=>{
   const hop=trace[i-1]
   return `${hop?`<div class="motion-hop ${i>step?'future':''}" title="${E(hop.path)}">
   <small>${E(hop.event?titleFor(hop.event,m.events):'自发')}</small><i></i>
   <small>${E(last(hop.path))}</small></div>`:''}
   <button class="motion-state ${i===step?'current':i>step?'future':''}" data-do="motion-step" data-index="${i}" title="${E(k)}">
   <small>${i?'第 '+i+' 步':'起始状态'}</small><strong>${E(titleFor(k,m.states))}</strong></button>`
 }).join('')
 const state=x?signal(x.status):badge('等待回放')
 const next=trace[step],done=step>0?trace[step-1]:null
 return panel('实际路径',`<div class="stack pad">
 <div class="line"><b class="break">${E(m.machine)}</b>${locate(m.definitionLocation)}</div>
 <div class="motion-strip">${chart}${x?.fault?`<div class="motion-refused">×　${E(status[x.status])}<small>${E(x.blockedEvent||'')}</small></div>`:''}</div>
 ${x?`<div class="motion-nav">${Player.plotControls()}${B('step','上一步','left',data('index',step-1)+(step?'':' disabled'))}
 <span>${step} / ${trace.length}　${E(last(here))}</span>
 ${B('step','下一步','right',data('index',step+1)+(step<trace.length?'':' disabled'))}
 <span class="grow"></span><small>已处理 ${x.consumed} / ${x.inputs.length} 个事件</small></div>
 ${Player.changeSummary()}
 ${stateWaveform(parts,step,trace)}
 ${done||next?`<div class="caption">${done?'刚执行 '+E(last(done.path))+'　'+locate(done):'首个迁移 '+E(last(next.path))+'　'+locate(next)}</div>`:''}
 ${x.fault?hint(x.fault.reason+'　当前状态 '+x.current+(x.blockedEvent?'，尚未处理 '+x.blockedEvent:''),'error'):''}`:'<p class="caption">在回放条件中选择事件，再执行回放。初态独立显示，未执行的迁移不计入路径。</p>'}
 </div>`,state)
}
function readings(){
 const {cat,result:x}=S.motion,c=x?.traceCheck,ck=x?.checks||cat.checks
 return panel('需求与模型检查',`<div class="stack pad">
 ${c?`<div class="line"><b class="break">${E(c.requirement)}</b>${signal(c.status)}</div>
 ${Object.entries(c.observations).map(([name,v])=>row(name,E(metrics[v.metric]+'　'+(v.target||'')+'　→　'+(v.value===true?'是':v.value===false?'否':v.value??'未取得')))).join('')}
 ${c.reason?hint(c.reason==='incomplete_trace'?'回放中断，未据此判定需求。':'本次未获得完整观测，不能判定。','warn'):''}
 <p class="caption">此结论只适用于本次输入和所选观测量。尚未验证实物。</p>`:hint(x?'本次未代入需求。':'可把回放中的计数或结束状态绑定到需求，再做独立判断。')}
 ${ck?`<div class="line"><b>原模型约束</b>${badge('满足 '+ck.satisfied+'　违反 '+ck.violated+'　未决 '+ck.undecided,ck.violated?'bad':ck.undecided?'gold':'ok')}</div>
 ${ck.undecided?hint('模型原始检查仍有未决约束。一次回放不会替代原模型判据或解除合稿限制。','warn'):''}
 <div class="actions">${(ck.rules||[]).slice(0,8).map(t=>locate(t)).join('')}</div>`:''}
 </div>`)
}
function rules(){
 const m=selected(),x=S.motion.result,taken=new Set((x?.trace||[]).map(e=>e.path))
 return panel('状态与迁移',`<div class="table-wrap"><table class="narrow"><thead><tr><th>起点 / 终点</th><th>事件 · 迁移</th><th>固定守卫</th><th>依据</th></tr></thead><tbody>
 ${m.transitions.map(t=>`<tr><td title="${E(t.source+' → '+t.target)}"><b>${E(last(t.source))}　→　${E(last(t.target))}</b></td>
 <td>${E(t.event?titleFor(t.event,m.events):'自发迁移')}<small>${E(last(t.path))} ${taken.has(t.path)?' · 已经过':''}</small></td>
 <td>${t.guard?`${badge(t.enabled===true?'成立':t.enabled===false?'不成立':'未决',t.enabled===true?'ok':'gold')} <small>${E(t.guard)}　${locate(t.guardLocation)}</small>`:'无'}</td><td>${locate(t)}</td></tr>`).join('')}</tbody></table></div>`,badge(m.states.length+' 状态 · '+m.transitions.length+' 迁移'))
}
function survey(){
 const {result:x}=S.motion,y=x?.pathSurvey
 if(!x)return ''
 return panel('路径覆盖',`<div class="pad stack"><div class="line"><span>本次实际经过</span>${badge(x.coverage.statesVisited+'/'+x.states.length+' 状态　'+x.coverage.transitionsTaken+'/'+x.transitions.length+' 迁移','blue')}</div>
 ${y?`<div class="line"><b>额外探索 ${y.cases.length} 组</b>${badge(y.reachabilityComplete?'固定守卫下已穷尽可达状态':'还有未探明路径',y.reachabilityComplete?'ok':'gold')}</div>
 <p>${E(y.reachabilityComplete?(y.unreachable.length?'未能到达 '+y.unreachable.join('、'):'所有状态在当前守卫下可达。'):'尚有 '+y.pending+' 组输入待查。未经过的状态不能据此判为不可达。')}</p>
 <details class="fold"><summary>查看探索序列</summary><div class="table-wrap"><table class="narrow"><thead><tr><th>输入</th><th>停留状态</th><th>结果</th><th></th></tr></thead>
 <tbody>${y.cases.map((r,i)=>`<tr><td>${E(r.inputs.map(last).join(' → ')||'空')}</td><td>${E(last(r.current))}</td><td>${signal(r.status)}</td><td>${B('case','代入序列','',data('index',i),'link')}</td></tr>`).join('')}</tbody></table></div></details>
 <p class="caption">每个稳定状态只展开一条最短输入前缀。不能据此证明所有时序需求。</p>`:'本次未开启可达性探索。'}
 ${row('轨迹摘要',code(x.traceHash,24))}</div>`)
}
function recent(){
 const prior=S.motion.cat.recent
 if(!prior?.length)return ''
 return panel('本版回放记录',`<div class="pad stack">${prior.map((x,i)=>`<div class="line"><div><b>${E(x.actor)}</b>　${E(daytime(x.stamp,true))} <small>${E(x.detail.trial.events.map(last).join(' → ')||'空序列')}</small></div>
 ${signal(x.detail.outcome||x.detail.status)}${B('recall','取回条件','',data('index',i),'link')}</div>`).join('')}</div>`)
}
export function content(){
 const cat=S.motion?.cat
 const tools=(can('branch')&&!writable()?button('fork','新建方案','branches'):'')+tab('topology','工程拓扑','graph','')+tab('params','查看参数','model','')
 const header=heading('状态与波形 · 事件回放',revbar(),tools+(can('export')&&S.motion?.result?B('export','导出回执','download','','major'):''))
 if(!cat)return header+hint('历史版本只读。请返回当前方案最新版本，或从历史版本新建方案后再回放。','warn')
 const other=cat.unsupported?.length?hint('另有 '+cat.unsupported.length+' 个对象暂不支持。'+cat.unsupported.slice(0,3).map(t=>t.machine+' · '+t.reason).join('。'),'warn'):''
 if(!cat.available)return header+other+empty('没有可回放的状态机',cat.reason||cat.scope,tab('files','核对原件','files',''))
 return header+other+`<div class="motion-grid"><div class="stack ws-conditions">${inputs()}${recent()}</div>
 <div class="stack ws-observations">${sequence()}${Player.comparison()}${readings()}
 <details class="fold"><summary>迁移条件与可达路径</summary>${rules()}${survey()}<p class="caption">${E(cat.scope)}</p></details></div></div>`
}
export function bind(draw){
 if(!$('#motion-machine'))return
 const ctx=S.motion,t=ctx.trial
 Player.bindPlayback(draw)
 const redraw=()=>{ctx.playing=false;ctx.result=null;ctx.step=0;draw()}
 $('#motion-machine').onchange=e=>{ctx.trial=start(e.target.value);redraw()}
 $('#motion-requirement').onchange=e=>{
   delete t.bindings;delete t.requirement
   if(e.target.value){
     t.requirement=e.target.value
     const q=requirement()
     t.bindings=Object.fromEntries(q.fields.map(n=>[n,emptyReading(q.types[n])]))
   }
   redraw()
 }
 for(const el of $$('[data-reading]'))el.onchange=()=>{t.bindings[requirement().fields[el.dataset.reading]]={metric:el.value,target:''};redraw()}
 for(const el of $$('[data-probe]'))el.onchange=()=>{t.bindings[requirement().fields[el.dataset.probe]].target=el.value;redraw()}
 for(const [id,field] of [['#motion-limit','maxSteps'],['#motion-budget','pathBudget']]){
   $(id).oninput=e=>{t[field]=e.target.valueAsNumber;if(ctx.result){redraw();$('details:has('+id+')').open=true;$(id).focus()}}
 }
 const pick=$('.motion-strip .current')
 if(pick)pick.parentNode.scrollLeft=Math.max(0,pick.offsetLeft-pick.parentNode.clientWidth*.5+pick.offsetWidth/2)
}
export function actions({draw}){
 function update(events){
   if(events.length>128)throw new Error('每次最多输入 128 个事件。')
   S.motion.playing=false;S.motion.trial.events=[...events];S.motion.result=null;S.motion.step=0;draw()
 }
 return {
  ...Player.actions(draw),
  'motion-add':({index})=>update([...S.motion.trial.events,selected().events[Number(index)]]),
  'motion-remove':({index})=>update(S.motion.trial.events.filter((_,i)=>i!==Number(index))),
  'motion-clear':()=>update([]),
  'motion-case':({index})=>update(S.motion.result.pathSurvey.cases[Number(index)].inputs),
  'motion-recall':({index})=>{S.motion.trial=structuredClone(S.motion.cat.recent[Number(index)].detail.trial);update(S.motion.trial.events)},
  'motion-step':({index})=>{S.motion.playing=false;const step=Number(index);if(step>=0&&step<=(S.motion.result?.trace.length||0)){S.motion.step=step;draw()}},
  'motion-export':()=>saveFile(new Blob([JSON.stringify(S.motion.result,null,2)],{type:'application/json'}),'状态回放-'+ver(S.r)+'.json'),
  'motion-run':async()=>{
    const ctx=S.motion,t=structuredClone(ctx.trial)
    for(const [k,v] of Object.entries(t.bindings||{})){
      if(!v.metric||(!v.target&&targets(v.metric).length))throw new Error('请为 '+k+' 选择观测量和目标。')
      if(!v.target)delete v.target
    }
    const x=await api('motionRun',{...current(),trial:t})
    if(S.motion!==ctx||S.r!==x.revision||S.b!==x.branch)return
    ctx.playing=false;ctx.result=x;ctx.step=x.trace.length
    ctx.cat.recent.unshift({stamp:new Date().toISOString(),actor:S.me.user,detail:{trial:t,status:x.status,outcome:x.traceCheck?.status}})
    ctx.cat.recent=ctx.cat.recent.slice(0,12);draw()
  }
 }
}

