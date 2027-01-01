// Logical connectivity, never an estimate of copper geometry. Only numbers
// computed here are interpolated as coordinates. Labels come from project data.
import {E,data} from './ui.js'
import {traceKey,swapSignals,previewing} from './eda-review.js'

const clip=(value,n=17)=>Array.from(value).length>n?Array.from(value).slice(0,n-1).join('')+'…':value
const ref=terminal=>terminal.includes('.')?terminal.slice(0,terminal.lastIndexOf('.')):terminal
function target(action,key,label,classes,body){
 return `<g class="ep-click ${classes}" role="button" tabindex="0" aria-label="${E(label)}" data-eda="${action}" ${data('key',key)}><title>${E(label)}</title>${body}</g>`
}
function text(x,y,value,cls='',anchor='middle'){
 return `<text class="${cls}" x="${x}" y="${y}" text-anchor="${anchor}">${E(value)}</text>`
}
function shell(x,title,count){
 const h=count===1?156:230,y=160-h/2
 return `<g class="ep-part"><path d="M${x+11} ${y} h146 l11 11 v${h-11} h-168 v-${h-11} Z"/>
 <path class="ep-headline" d="M${x} ${y+58} h168"/>
 <circle cx="${x+16}" cy="${y+17}" r="3"/>${text(x+84,y+39,clip(title,11),'ep-id')}</g>`
}
function pin(left,y,pad,record,key,tone,active,selected){
 const x=left?26:566,port=left?194:566
 return target('select',key,pad+' · 焊盘 #'+record,'ep-pin ep-c'+tone+(active?' ep-hot':'')+(selected?' ep-ring':''),
  `<rect class="ep-slot" x="${x+10}" y="${y-28}" width="148" height="56" rx="4"/>
  ${text(x+84,y-2,clip(pad,14),'ep-terminal')}${text(x+84,y+17,'#'+record,'ep-rec')}
  <circle class="ep-halo" cx="${port}" cy="${y}" r="12"/><circle class="ep-contact" cx="${port}" cy="${y}" r="6"/>`)
}
function wire(d,key,label,tone,active){
 return target('select',key,label,'ep-wire ep-c'+tone+(active?' ep-hot':''),
 `<path d="${d}" class="ep-jump"/><path d="${d}" class="ep-core"/><path d="${d}" class="ep-hit"/>`)
}
function tag(x,y,value,key,tone,active){
 const label=clip(value,14),width=Math.max(88,Math.min(166,30+label.length*9.5))
 return target('select',key,value,'ep-chip ep-c'+tone+(active?' ep-hot':''),
  `<rect x="${x-width/2}" y="${y-16}" width="${width}" height="32" rx="5"/>${text(x,y+5,label)}`)
}
const graph=(label,body)=>`<svg class="ep-schematic" viewBox="0 0 760 320" role="group" aria-label="${E(label)}">${body}</svg>`
function pairGraph(index,trace,pair,review){
 const candidate=previewing(review,pair)
 const rows=index.pairTraces.get(pair.key)
 const signals=swapSignals(pair)
 const items=signals.map(s=>{
  const idx=candidate?s.to:s.from,left=150+s.tone*83,right=150+idx*83,key=traceKey(rows[s.from])
  const active=s.net===trace.net
  const d=`M194 ${left} H370 C430 ${left} 462 ${right} 526 ${right} H566`
  const link=wire(d,key,s.net,s.tone,active)
  const marks=pin(true,left,s.peer,pair.peer_records[s.from],key,s.tone,active,false)+
   pin(false,right,pair.terminals[idx],pair.records[idx],key,s.tone,active,candidate&&active)+tag(288,left,s.net,key,s.tone,active)
  return {active,link,marks}
 }).sort((a,b)=>Number(a.active)-Number(b.active))
 return graph(pair.label,shell(26,ref(pair.peers[0]),2)+shell(566,pair.component,2)+items.map(s=>s.link).join('')+items.map(s=>s.marks).join(''))
}
export function netGraph(index,trace,group,review){
 const pair=index.pairFor(trace)
 if(pair)return pairGraph(index,trace,pair,review)
 const pads=group.pads
 if(pads.length===2&&trace.kind==='direct'){
  const [a,b]=pads
  return graph(trace.net,shell(26,ref(a.label),1)+shell(566,ref(b.label),1)+wire('M194 184 H566',a.key,trace.net,0,true)+
   tag(380,184,trace.net,a.key,0,true)+pin(true,184,a.label,a.record,a.key,0,true,false)+pin(false,184,b.label,b.record,b.key,0,true,false))
 }
 // A bus is a common node. Give each record its own selectable spoke.
 const selected=traceKey(trace),pos=pads.findIndex(p=>p.key===selected)
 const start=Math.max(0,Math.floor(pos/6)*6)
 const shown=pads.slice(start,start+6),leftCount=Math.ceil(shown.length/2)
 const spokes=shown.map((pad,i)=>{
  const left=i<leftCount,num=left?leftCount:shown.length-leftCount
  const y=160+(i-(left?0:leftCount)-(num-1)/2)*96
  const active=pad.key===selected,x=left?26:566,sign=left?-1:1
  const d=`M380 160 H${380+sign*68} C${380+sign*125} 160 ${380+sign*109} ${y} ${380+sign*162} ${y} H${left?194:566}`
  return wire(d,pad.key,pad.label,0,active)+`<rect class="ep-pad-body" x="${x}" y="${y-35}" width="168" height="70" rx="5"/>`+
    pin(left,y,pad.label,pad.record,pad.key,0,active,false)
 })
 return graph(trace.net,spokes.join('')+tag(380,160,trace.net,selected,0,true)+text(380,202,pads.length+' 个端点','ep-total')+
  (pads.length>6?text(380,226,`图中 ${start+1}–${start+shown.length}`,'ep-total'):''))
}

// Two-column swap comparison, adapted from KiCad Pilot renderSwapDiffPanel.
// The wide, transparent path makes the thin line easy to select with a mouse.
export function comparePins(pair,rows,focus){
 const signals=swapSignals(pair)
 const paths=signals.map(s=>{
  const a=22+43*s.from,b=22+43*s.to
  const d=`M119 ${a} C159 ${a} 161 ${b} 199 ${b}`
  const hot=s.net===focus
  const label=s.net+' · '+s.before.terminal+' → '+s.after.terminal
  return {hot,body:target('signal',traceKey(rows[s.from]),label,'ep-diff-line ep-c'+s.tone+(hot?' ep-hot':focus?' ep-faded':''),
   `<rect x="0" y="${a-17}" width="119" height="34" rx="4"/><rect x="201" y="${b-17}" width="119" height="34" rx="4"/>
   ${text(8,a+4,clip(s.before.terminal,6),'ep-diff-pin','start')}${text(111,a+4,clip(s.net,8),'','end')}
   ${text(209,b+4,clip(s.net,8),'','start')}${text(312,b+4,clip(s.after.terminal,6),'ep-diff-pin','end')}
   <path d="${d}" class="ep-core"/><path d="${d}" class="ep-hit"/>
   <circle cx="119" cy="${a}" r="3"/><polygon points="203,${b} 195,${b-4} 195,${b+4}"/>`)}
 }).sort((a,b)=>Number(a.hot)-Number(b.hot))
 return `<div class="ep-diff-titles"><span>当前端点</span><span>换脚后</span></div>
 <svg viewBox="0 0 320 87" class="ep-diff" role="group" aria-label="交换前后，选择信号可在图上追踪">${paths.map(x=>x.body).join('')}</svg>`
}


// On a narrow upright display use the available height for the wire fan-out.
// These use exactly the same row identities and the same before/after choice.
function verticalPin(x,y,pad,key,tone,hot,ring=false){
 return target('select',key,pad.label+' · 焊盘 #'+pad.record,
  'ep-vertical-pad ep-c'+tone+(hot?' ep-hot':'')+(ring?' ep-ring':''),
  `<rect class="ep-slot" x="${x-72}" y="${y-26}" width="144" height="52" rx="5"/>
   ${text(x,y-2,clip(pad.label,13),'ep-terminal')}${text(x,y+16,'#'+pad.record,'ep-rec')}
   <circle class="ep-halo" cx="${x}" cy="${y<160?y+26:y-26}" r="11"/>
   <circle class="ep-contact" cx="${x}" cy="${y<160?y+26:y-26}" r="5"/>`)
}
export function upright(index,t,group,review){
 const pair=index.pairFor(t),paths=[],nodes=[]
 const x=i=>i?267:93
 if(pair){
  const candidate=previewing(review,pair),rows=index.pairTraces.get(pair.key)
  for(const s of swapSignals(pair).sort((a,b)=>Number(a.net===t.net)-Number(b.net===t.net))){
   const a=x(s.tone),dest=candidate?s.after:s.before,b=x(candidate?s.to:s.from)
   const hot=t.net===s.net,key=traceKey(rows[s.from])
   paths.push(wire(`M${a} 65 V125 C${a} 186 ${b} 185 ${b} 248 V255`,key,s.net,s.tone,hot))
   nodes.push(verticalPin(a,39,{label:s.peer,record:pair.peer_records[s.from]},key,s.tone,hot),
    verticalPin(b,281,{label:dest.terminal,record:dest.record},key,s.tone,hot,candidate&&hot),
    tag(a,111,s.net,key,s.tone,hot))
  }
 }else{
  const key=traceKey(t),pos=group.pads.findIndex(p=>p.key===key),start=Math.floor(pos/4)*4
  const pads=group.pads.slice(start,start+4),n=Math.ceil(pads.length/2)
  pads.forEach((p,i)=>{
   const top=i<n,px=(top?n:pads.length-n)===1?180:x(top?i:i-n)
   const y=top?65:255,hot=t.kind==='direct'||p.key===key
   paths.push(wire(`M${px} ${y} C${px} ${top?140:180} 180 ${top?80:240} 180 160`,p.key,p.label,0,hot))
   nodes.push(verticalPin(px,top?39:281,p,p.key,0,hot))
  })
  nodes.push(tag(180,160,t.net,key,0,true))
  if(group.pads.length>4)nodes.push(text(254,164,`${start+1}–${start+pads.length} / ${group.pads.length}`,'ep-total','start'))
 }
 return `<svg class="ep-upright" viewBox="0 0 360 320" role="group" aria-label="${E(t.net)} 端点归网">${paths.join('')}${nodes.join('')}</svg>`
}
