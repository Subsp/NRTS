import {S,E,I,$,badge,button,can,data,fmt,hint,empty,writable,br,ver} from './ui.js'
import {context,state,name,location,match,resultBadge,pageBtn,topLink,pairLink,canChange,searchBox} from './station.js'
import {readableKey,measureUnit,symbolFor} from './interconnect.js'
import {issues,issueContent} from './traceability.js'

const values=r=>{
 const expected=r.op||'?'
 const actual=r.status==='fails'?({'=':'≠','==':'≠','<=':'>','>=':'<','>':'≤','<':'≥','!=':'='}[expected]||expected):expected
 return [r.left??'—',actual,r.right??'—'].join(' ')
}
const pick=(key,label,cls='')=>button('ws-parameter',label,'',cls,data('key',key))
const docState=()=>state().diagnosis??={}
const drafts=()=>state().pendingValues??=new Map()
const mayEdit=p=>!!p&&canChange(p.key)&&p.editable&&!S.doc.revision.summary.board&&!S.doc.revision.files['register-index.json']
const selectedRule=(items,key)=>items.find(t=>t.rule.status!=='holds'&&(!key||t.keys.includes(key)))||items.find(t=>!key||t.keys.includes(key))
function selectRule(item,key,mode='rule'){
 const st=docState()
 if(st.mode!==mode||S.page!=='issues'){st.offset=0;st.filter=''}
 st.mode=mode;st.id=item?.id;st.key=key||item?.keys.find(k=>canChange(k))||item?.keys[0]||''
}
function chosen(){
 const m=context(),st=docState(),memory=state().selection
 let item=m.rules[st.id]
 if(!item&&!st.mode){
  const saved=memory.diagnosis
  item=saved&&m.rules.find(v=>v.rule.key===saved.ruleKey&&v.rule.label===saved.label)
  if(item){st.key=saved.key;st.mode=saved.mode}
  else if(issues().length&&!m.rules.some(v=>v.rule.status!=='holds'))st.mode='records'
 }
 if(!item&&st.mode==='parameters'){
  if(!m.params.has(st.key))st.key=m.params.keys().next().value
  item=selectedRule(m.inRules.get(st.key)||[],st.key)
 }
 if(!item&&st.mode!=='parameters')item=selectedRule(m.rules)
 if(st.mode==='records')return {record:true}
 if(!item&&!st.key&&m.params.size===0)return {record:true}
 if(!item&&st.mode!=='parameters')st.mode='parameters'
 if(!st.key||!m.params.has(st.key)||item&&!item.keys.includes(st.key)){
  const preferred=item?.keys.find(k=>m.params.get(k)?.editable&&canChange(k))
  st.key=preferred||item?.keys[0]||m.params.keys().next().value
 }
 st.id=item?.id
 memory.diagnosis={ruleKey:item?.rule.key,label:item?.rule.label,key:st.key,mode:st.mode}
 return {item,p:m.params.get(st.key)}
}
// Follow only explicit two-operand rules sharing the exact same parameter.
// Adjacent instances with a homonymous leaf are not joined.
export function chainFor(item,model){
 if(!item||item.rule.parts?.length||item.keys.length!==2)return item?.keys||[]
 const seq=[...item.keys]
 const extend=before=>{
  const end=before?seq[0]:seq.at(-1)
  const links=(model.inRules.get(end)||[]).filter(x=>x.keys.length===2&&!x.rule.parts?.length&&x.keys[before?1:0]===end)
  const next=links.length===1&&links[0].keys[before?0:1]
  if(next&&!seq.includes(next))before?seq.unshift(next):seq.push(next)
 }
 extend(true);if(seq.length===2)extend(false)
 return seq
}
function graphic(p,ref){
 const n=Number(p.value),m=Number(ref?.value),bits=/bits$/i.test(p.name)||/^(bit|位)$/i.test(measureUnit(p))
 if(!bits||!Number.isSafeInteger(n)||n<1||n>64||!Number.isSafeInteger(m)||m>64||m<1){
  return `<div class="dg-readout">${I(symbolFor(p.owner),31)}<span>${E(p.type?name(p.type):'模型参数')}</span></div>`
 }
 const cap=Math.max(n,m)
 return `<div class="dg-capacity"><div class="dg-slots" style="grid-template-columns:repeat(${cap},1fr)">${Array.from({length:cap},(_,i)=>`<i class="${i<n?'full':'free'}"></i>`).join('')}</div>
 <small>${n} 位${m>n?'　·　与对照值相差 '+(m-n)+' 位':''}</small></div>`
}
function chainDiagram(item,p){
 const model=context()
 const keys=item?chainFor(item,model):[p.key]
 const nodes=keys.map(k=>model.params.get(k))
 const selected=docState().key
 return `<div class="dg-flow">${nodes.map((n,i)=>{
   if(!n)return `<div class="dg-unknown">${E(keys[i])}<small>参数未定位</small></div>`
   const ref=nodes[i-1]||nodes[i+1]
   const connects=x=>!x?.rule.parts?.length&&x?.rule.key===keys[i-1]&&x?.rule.other===n.key
   const rel=i&&(connects(item)?item:model.rules.find(connects))
   const bad=rel&&rel.rule.status!=='holds',on=n.key===selected
   const own=model.objects.get(n.owner)
   const attrs=data('key',n.key)+(item?.keys.includes(n.key)?' '+data('rule',item.id):rel?' '+data('rule',rel.id):'')
   return (i&&rel?`<button data-do="nx-rule" data-rule="${rel.id}" class="dg-join ${bad?'bad':'good'}" title="${E(rel.rule.label)}"><span>${bad?rel.rule.status==='fails'?'未通过':'未决':'通过'}</span>
     <i>${I(bad?'warn':'check',16)}</i><code>${E(values(rel.rule))}</code></button>`:'')+
   `<button class="dg-node ${on?'picked':''} ${bad?'bad':''}" data-do="ws-parameter" ${attrs} aria-pressed="${on}">
   <span class="dg-title">${I(symbolFor(n.owner),18)}<b>${E(readableKey(own||n.owner))}</b></span>
   <span class="dg-number"><span>${E(readableKey(n))}<small>${E(n.name)}</small></span><b>${E(n.value)} <small>${E(measureUnit(n))}</small></b></span>
   ${graphic(n,ref)}
   <span class="dg-foot">${E(name(n.owner))}　·　${E(n.file.split('/').pop())} #${n.line}</span></button>`
  }).join('')}
  ${item&&keys.length===1?`<div class="dg-limit">判据要求 <b>${E(item.rule.op)} ${E(item.rule.right)}</b></div>`:''}</div>`
}
function budget(item){
 const r=item.rule,model=context(),parts=r.parts
 const capacity=parts.reduce((s,t)=>s+(t.sign==='+'?Math.abs(Number(t.value)):0),0)
 const units=new Set(parts.map(t=>model.params.get(t.key)).filter(Boolean).map(measureUnit))
 const u=units.size===1?[...units][0]:r.unit||''
 return `<div class="dg-budget"><div class="dg-budget-list">${parts.map(t=>{
  const p=model.params.get(t.key)
  const w=capacity>0?Math.max(0,Math.min(100,100*Math.abs(Number(t.value))/capacity)):0
  return `<button data-do="ws-parameter" ${data('key',t.key)} data-rule="${item.id}" class="${docState().key===t.key?'picked':''}" ${!p?'disabled':''}>
  ${I(symbolFor(p?.owner||t.key),18)}<b>${E(p?readableKey(p.owner):t.key)}</b><i><em class="${t.sign==='+'?'gain':''}" style="width:${Number.isFinite(w)?w:0}%"></em></i><code>${E(t.sign)} ${E(t.value)} ${E(u)}</code></button>`
 }).join('')}</div><div class="dg-total"><span>${E(r.label)}</span><b>${E(r.left)} <small>${E(u)}</small></b><span>要求　${E(r.op)} ${E(r.right)} ${E(u)}</span>${resultBadge(r)}</div></div>`
}
function evidence(item){
 if(!item)return hint('当前视图只显示模型声明值。此参数没有直接关联的工程判据。')
 const r=item.rule,bad=r.status==='fails'
 const delta=Math.abs(Number(r.left)-Number(r.right))
 const diff=bad&&Number.isFinite(delta)&&delta>0&&['=','==','<=','>=','<','>'].includes(r.op)?'　·　相差 '+Number(delta.toPrecision(10))+' '+measureUnit(context().params.get(r.key)||{}):''
 return `<div class="dg-finding ${bad?'bad':r.status==='holds'?'good':'hold'}">
 ${I(bad?'warn':r.status==='holds'?'check':'info',21)}<span><b>${E(r.label)}</b><small>${E(values(r))}${E(diff)}${bad?'　·　要求 '+E(r.op):''}　·　工程判据${bad?'未通过':r.status==='holds'?'通过':'未决'}</small></span>
 ${button('checks','查看依据','review','small')}</div>`
}
function findingsFor(item,model){
 if(!item||item.rule.status==='holds')return ''
 const [a,b]=item.owners
 const links=item.owners.length===2?model.connected.get(a)?.get(b):null
 const pair=links?.length?pairLink(a,b,links.length===1?links[0].rel.key:'','核对接口 · '+links.length):''
 let msg='当前数据不足以复算。请先核对声明、单位和判据来源。'
 if(item.rule.status==='fails'){
  msg=pair?'已确认模型数值与判据不符。请核对接口规格，实际器件能力仍待确认。':'已确认模型数值与判据不符。请核对声明和判据，再选择要改的参数。'
 }
 return `<div class="dg-advice"><p>${msg}</p>${pair}</div>`
}
function inspector(item,p){
 const m=context()
 if(!p)return `<aside class="dg-inspector">${empty('未能唯一定位参数','请对照模型原文和判据。',pageBtn('files','原件','source'))}</aside>`
 const canEdit=mayEdit(p)
 const assigned=S.me.role==='admin'||S.me.areas.some(a=>a==='*'||a===p.key||p.key.startsWith(a+'::'))
 const all=(m.inRules.get(p.key)||[]),other=all.filter(x=>x!==item)
 const detail=`<section><h3>声明与影响</h3>
 <div class="dg-fields"><span>当前值</span><b>${E(p.value)} ${E(measureUnit(p))}</b>
 <span>声明位置</span>${location(p)}<span>关联判据</span><b>${all.length} 项</b></div>
 ${other.map(x=>button('nx-rule',x.rule.label,'shield','link',data('rule',x.id))).join('')}
 <div class="nx-buttons">${button('trace','影响范围','branches','small',data('key',p.key))}${button('question-at','询问助手','assistant','small',data('key',p.key))}</div></section>`
 const choices=item?.keys.map(k=>m.params.get(k)).filter(Boolean)||[]
 const raw=drafts().get(p.key)??p.value
 const shown=choices.length>1?`<section><h3>选择修改对象</h3>${choices.map(n=>`<button class="dg-choice ${n===p?'picked':''}" data-do="ws-parameter" ${data('key',n.key)} data-rule="${item.id}">${I(n===p?'pin':'box',15)}
 <span>${E(readableKey(n.owner))} · ${E(readableKey(n))}</span><code>${E(n.value)} ${E(measureUnit(n))}</code></button>`).join('')}</section>`:''
 const edit=canEdit?`<section class="dg-editor">
 <label for="dg-value">拟改值　<small>${E(measureUnit(p))}</small></label><div class="dg-input"><code>${E(p.value)}</code>${I('go')}<input autocomplete="off" id="dg-value" ${data('key',p.key)} value="${E(raw)}" maxlength="110"></div>
 <p id="dg-status">先复算全部工程判据，再确认是否保存。</p></section>`:
 `<section class="dg-reason">${I('lock',16)} ${!assigned?'此对象超出当前账号可写范围。':!p.editable?'此声明不支持直接改值。':!writable()?'当前版本只读。修改将保存在独立方案中。':'请通过配对原件的编辑工具修改。'}</section>`
 const controls=canEdit?button('dg-reset','还原','restore')+button('dg-preview','预览影响','review','major','disabled'):
 !writable()&&can('branch')&&p.editable&&assigned?button('fork','建立独立方案','branches','major'):topLink(m.objects.get(p.owner),'定位所属对象')
 return `<aside class="dg-inspector"><h2>${I('filter',17)} 检查与修正</h2>
 <div class="dg-scroll"><section class="dg-object">${I(symbolFor(p.owner),24)}<div><h2>${E(readableKey(p.owner))}</h2><code>${E(name(p.owner)+'.'+p.name)}</code></div></section>
 ${detail}${shown}${edit}${findingsFor(item,m)}</div>
 <div id="dg-pending" aria-live="polite" hidden></div><footer>${controls}</footer></aside>`
}
function dock(item,p){
 const st=docState(),model=context(),all=st.mode==='parameters'
 const rows=all?[...model.params.values()]:model.rules
 const filtered=st.filter?rows.filter(x=>all?match(st.filter,x.key,readableKey(x),x.file):match(st.filter,x.rule.label,...x.keys)):rows
 const offset=Math.min(st.offset||0,Math.max(0,Math.floor((filtered.length-1)/20)*20))
 const n=filtered.slice(offset,offset+20)
 return `<section class="dg-dock">
 <div class="dg-dockhead">
 ${model.rules.length?button('dg-mode','工程判据 '+model.rules.length,'',all?'':'active',data('mode','rule')):''}
 ${model.params.size?button('dg-mode','关联参数 '+model.params.size,'',all?'active':'',data('mode','parameters')):''}
 <div class="grow"></div>${filtered.length>20?button('dg-shift','上一组','left','small',data('offset',offset-20)+(offset?'':' disabled'))+button('dg-shift','下一组','right','small',data('offset',offset+20)+(offset+20>=filtered.length?' disabled':'')):''}
 ${rows.length>=6?`<input type="search" id="dg-search" aria-label="筛选判据或参数" placeholder="查找名称或位置" value="${E(st.filter||'')}">`:''}</div>
 <div class="dg-table"><table><thead><tr>${(all?['参数','所属对象','当前值','相关判据','位置']:['检查项','对照值','结果','涉及对象']).map(s=>'<th>'+s+'</th>').join('')}</tr></thead>
 <tbody>${n.map(x=>all?`<tr class="${p===x?'picked':''}"><td>${pick(x.key,readableKey(x),'link')}</td><td>${E(readableKey(x.owner))}</td><td><code>${E(x.value)} ${E(measureUnit(x))}</code></td>
 <td>${(model.inRules.get(x.key)||[]).map(z=>button('nx-rule',z.rule.label,'','link',data('rule',z.id))).join(' ')||'—'}</td><td>${location(x)}</td></tr>`:
 `<tr class="${x===item?'picked':''}"><td>${button('nx-rule',x.rule.label,'','link',data('rule',x.id))}</td><td><code>${E(values(x.rule))}</code></td><td>${resultBadge(x.rule)}</td>
 <td>${E(x.owners.map(k=>readableKey(k)).join(' · '))||'—'}</td></tr>`).join('')}</tbody></table>
 ${!n.length?'<p class="nx-note">没有匹配项，试试其他名称。</p>':''}</div></section>`
}
function diagnosis(){
 const {item,p,record}=chosen(),list=issues(),m=context()
 if(record)return `<div class="dg-records">${m.rules.length||m.params.size?button('dg-mode','参数与判据','model','small',data('mode','rule')):''}${issueContent()}</div>`
 const failed=m.rules.filter(t=>t.rule.status==='fails'),pending=m.rules.filter(t=>!['holds','fails'].includes(t.rule.status))
 const extra=list.filter(x=>!x.rule).length
 const caption=item?.rule.label||p&&readableKey(p)||'模型参数'
 return `<div class="dg-tools">${I('scan',18)} <b>链路诊断</b>
 ${failed.length||pending.length?button('dg-failed',[failed.length?failed.length+' 项未通过':'',pending.length?pending.length+' 项未决':''].filter(Boolean).join(' · '),'warn','small dg-fail'):m.rules.length?badge(m.rules.filter(x=>x.rule.status==='holds').length+' / '+m.rules.length+' 项通过','ok'):''}
 ${extra?button('dg-mode','其他记录 '+extra,'info','small',data('mode','records')):''}
 <div class="grow"></div>${button('checks','本版复核','review','small') }${button('refresh','刷新结果','refresh','small')}</div>
 <div class="dg-work"><div class="dg-body">
 <div class="ws-paper dg-paper"><div class="ws-crumb">${I('box',15)} ${E(S.doc.project.name)} ${I('right',14)} ${E(br(S.b))} / ${ver(S.r)} ${I('right',14)} <b>${E(caption)}</b></div>
 <div class="dg-stage">${item?.rule.parts?.length?budget(item):p||item?chainDiagram(item,p):''}</div>
 ${evidence(item)}</div>${dock(item,p)}</div>${inspector(item,p)}</div>`
}
// Unsaved values belong to this exact project, branch and revision. They
// never replace the source facts used to draw the diagram or its check marks.
function showDrafts(){
 const holder=$('#dg-pending')
 if(!holder)return
 const model=context(),changes=[...drafts()]
 const visible=changes.length>1||changes.length===1&&changes[0][0]!==docState().key
 holder.hidden=!visible
 if(visible)holder.innerHTML=`<div class="line"><b>${changes.length} 项尚未保存</b>${button('dg-clear','全部放弃','','link')}</div>
 <div class="dg-list">${changes.map(([key,value])=>{
  const p=model.params.get(key)
  if(!p)return ''
  return `<div>${button('ws-parameter',readableKey(p.owner)+' · '+readableKey(p),'','link',data('key',key)+' title="'+E(key)+'"')}
  <code>${E(p.value)} → ${E(value.trim()||'待填')}</code>
  ${button('dg-drop','还原','','link',data('key',key))}</div>`
 }).join('')}</div>`
 const preview=$('[data-do=dg-preview]')
 if(!preview)return
 preview.disabled=!changes.length||changes.some(([key,val])=>!val.trim()||!mayEdit(model.params.get(key)))
 preview.innerHTML=I('review',16)+(visible?'预览 '+changes.length+' 项修改':'预览影响')
}
function bindDiagnosis(draw){
 const edit=$('#dg-value'),filter=$('#dg-search')
 if(edit){
  const update=()=>{
   const p=context().params.get(edit.dataset.key)
   const changed=edit.value.trim()!==String(p.value)
   if(changed)drafts().set(p.key,edit.value)
   else drafts().delete(p.key)
   showDrafts()
   $('[data-do=dg-reset]').disabled=!changed
   $('#dg-status').textContent=changed?'候选值尚未写入。预览后可确认或放弃。':'先复算全部工程判据，再确认是否保存。'
  }
  edit.oninput=update;update()
  edit.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)$('[data-do=dg-preview]').click()}
 }
 if(!edit)showDrafts()
 if(filter)filter.oninput=e=>{
  if(e.isComposing||S.busy)return
  const st=docState(),pos=filter.selectionStart
  st.filter=filter.value;st.offset=0;draw()
  $('#dg-search')?.focus({preventScroll:true});$('#dg-search')?.setSelectionRange(pos,pos)
 }
}
function diagnosisActions({go,draw,preview}){
 const open=()=>S.page==='issues'?draw():go('issues')
 return {
  'nx-rule':({rule})=>{
   const item=context().rules[Number(rule)]
   if(!item)throw new Error('当前版本没有此判据。')
   const key=item.keys.includes(docState().key)?docState().key:''
   selectRule(item,key);return open()
  },
  'ws-parameter':({key,rule})=>{
   const m=context(),item=m.rules[Number(rule)]||selectedRule(m.inRules.get(key)||[],key)
   if(!m.params.has(key))throw new Error('当前参数没有可唯一定位的声明。')
   const all=rule==null&&S.page==='issues'&&docState().mode==='parameters'
   selectRule(item,key,all||!item?'parameters':'rule');return open()
  },
  'dg-mode':({mode})=>{const st=docState();st.mode=mode;st.filter='';st.offset=0;draw()},
  'dg-failed':()=>{selectRule(selectedRule(context().rules));draw()},
  'dg-reset':()=>{drafts().delete(docState().key);draw();$('#dg-value')?.focus()},
  'dg-drop':({key})=>{drafts().delete(key);draw()},
  'dg-clear':()=>{drafts().clear();draw()},
  'dg-shift':({offset})=>{docState().offset=Math.max(0,Number(offset));draw()},
  'dg-preview':()=>{
   const rows=[...drafts()].map(([key,v])=>[context().params.get(key),v.trim()])
   if(!rows.length||rows.some(([p,v])=>!mayEdit(p)||!v||v===String(p.value)))throw new Error('请核对每一项的拟改值及权限。')
   const [[p,value]]=rows,changes=Object.fromEntries(rows.map(([p,v])=>[p.key,v]))
   const intent=rows.length===1?{kind:'parameter',title:readableKey(p.owner)+' · '+readableKey(p),from:p.value,to:value,unit:measureUnit(p)}:null
   return preview('parameters',{changes},intent)
  }
 }
}
export {diagnosis,diagnosisActions,bindDiagnosis}
