import {S,E,$,I,button,badge,data,br,ver,last,opt} from './ui.js'

const scope=()=>JSON.stringify([S.me.user,S.p])
const baseline=()=>S.comparedRun?.scope===scope()&&S.comparedRun.run.machine===S.motion?.trial.machine?S.comparedRun:null
const event=e=>e==='@initial'?'初态':e?last(e):'自发迁移'
const rowAt=(run,i)=>i?run.trace[i-1]:{source:null,target:run.initial,event:'@initial'}
const rowMatches=(a,b)=>!!a&&!!b&&a.source===b.source&&a.target===b.target&&a.event===b.event&&a.path===b.path
function difference(a,b){
 const n=Math.max(a.trace.length,b.trace.length)
 for(let i=0;i<=n;i++)if(!rowMatches(rowAt(a,i),rowAt(b,i)))return i
 return -1
}
function plotControls(){
 const {result,playing}=S.motion
 return result?.trace.length?`${button('motion-step','初态','restore','small',data('index',0))}
 ${button('run-play',playing?'暂停':'播放',playing?'pause':'play','small')}`:''
}
export function changeSummary(){
 const {result,step}=S.motion,previous=baseline()?.run
 if(!result||!previous)return ''
 const index=difference(previous,result)
 const describe=(run,i)=>{
  const t=rowAt(run,i)
  return t?event(t.event)+' → '+last(t.target):run.fault?'在此之前中止':'已结束'
 }
 const extra=previous.traceCheck?.requirement&&previous.traceCheck.requirement===result.traceCheck?.requirement&&previous.traceCheck.status!==result.traceCheck.status
 const note=extra?'<small>同一需求的回放结论有变化</small>':''
 if(index===-1){
   const outcome=previous.status===result.status&&previous.blockedEvent===result.blockedEvent?'路径和停止状态相同':'路径相同，停止原因有变化'
   return `<div class="ws-first-change">${I('review',16)} ${outcome}${note}</div>`
 }
 return `<div class="ws-first-change"><b>${index?'第 '+index+' 步首次不同':'初始状态不同'}</b>
 <div><span>对照　${E(describe(previous,index))}</span><span>本次　${E(describe(result,index))}</span></div>
 ${note}${index<=result.trace.length&&step!==index?button('motion-step','定位','pin','link',data('index',index)):''}</div>`
}
function comparison(){
 const {result:r,step}=S.motion
 const marked=baseline(),before=marked?.run
 if(!r&&!marked)return ''
 const cta=(r?button('run-pin',before?'更新对照':'保留本次作对照','pin','small'):'')+
    (before?button('run-clear','清除对照','close','small'):'')
 const title=`<div class="nx-bar"><h3>两次回放对照</h3><span class="grow"></span>${cta}</div>`
 if(!before||!r)return `<section class="nx-section">${title}<p class="nx-note">${before?'已保留 '+E(marked.title)+' 的回放。调整条件后执行下一次回放。':'保留本次结果后，可改变输入或切换本工程方案，比较同一状态机。'}</p></section>`
 const first=difference(before,r),n=Math.max(before.trace.length,r.trace.length)
 const a=before.fault?.reason||'',b=r.fault?.reason||''
 const mismatch=first!==-1||a!==b||before.status!==r.status||before.blockedEvent!==r.blockedEvent
 const marker=first!==-1?'第 '+first+' 步开始不同':mismatch?'停止原因不同':'迁移路径与停止状态一致'
 const cell=t=>t?`<span>${E(event(t.event))}</span> ${I('go',13)} <b>${E(last(t.target))}</b>`:'<small>无此步</small>'
 const label=x=>x.inputs.map(t=>last(t)).join(' → ')||'无事件'
 const table=Array.from({length:n+1},(_,i)=>{
  const left=rowAt(before,i),right=rowAt(r,i)
  return `<tr class="${i===step?'current':''} ${rowMatches(left,right)?'':'different'}">
   <td>${right?button('motion-step','第 '+i+' 步','','link',data('index',i)):'第 '+i+' 步'}</td>
   <td>${cell(left)}</td><td>${cell(right)}</td></tr>`
 }).join('')
 return `<section class="nx-section ws-comparison">${title}<div class="run-conditions">
 <div><small>对照 · ${E(marked.title)}</small>${E(label(before))}${a?'<p>'+E(a)+'</p>':''}</div>
 <div><small>当前 · ${E(br(S.b))} / ${ver(S.r)}</small>${E(label(r))}${b?'<p>'+E(b)+'</p>':''}</div></div>
 <div class="run-outcome">${badge(marker,mismatch?'gold':'ok')}${first!==-1&&first<=r.trace.length?button('motion-step','定位差异','pin','link',data('index',first)):''}
 <small>按迁移步号比对。相同序号不代表相同物理时间。</small></div>
 <div class="table-wrap"><table><thead><tr><th>步号</th><th>对照 · 事件与状态</th><th>当前 · 事件与状态</th></tr></thead><tbody>${table}</tbody></table></div></section>`
}
function bindPlayback(draw){
 const ctx=S.motion
 if(!ctx)return
 clearTimeout(ctx.timer)
 if(!ctx.playing||!ctx.result)return
 const trace=ctx.result
 ctx.timer=setTimeout(()=>{
  if(!ctx.playing||S.page!=='motion'||S.motion!==ctx||ctx.result!==trace||S.r!==trace.revision)return
  if(S.busy||$('#modal').open||document.hidden){ctx.playing=false;const b=$('[data-do=run-play]');if(b)b.textContent='播放';return}
  ctx.step=Math.min(ctx.step+1,trace.trace.length)
  if(ctx.step>=trace.trace.length)ctx.playing=false
  draw()
 },900)
}
function actions(draw){
 return {
  'run-pin':()=>{
   const m=S.motion
   if(!m.result)return
   S.comparedRun={scope:scope(),title:br(S.b)+' / '+ver(S.r),run:structuredClone(m.result)}
   m.playing=false;draw()
  },
  'run-clear':()=>{S.comparedRun=null;draw()},
  'run-play':()=>{
   const m=S.motion
   m.playing=!m.playing
   if(m.playing&&m.step>=m.result.trace.length)m.step=0
   draw()
  }
 }
}
export {actions,bindPlayback,plotControls,comparison,difference}
