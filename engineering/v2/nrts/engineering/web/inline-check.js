// The diagram remains a view of the saved revision. Even a value copied
// from the opposite end is only a local suggestion until the host checks it.
import {S,$,E,I,button,square,badge,can,writable,current,api,data,br,ver} from './ui.js'
import {context,state,location,pairLink,canChange} from './station.js'
import {readableKey,measureUnit,findingTitle} from './interconnect.js'

function permission(p){
 if(!p?.editable||S.doc.revision.summary.board||S.doc.revision.files['register-index.json'])return ''
 if(canChange(p.key))return 'edit'
 if(writable()||!can('branch')||!['admin','engineer'].includes(S.me.role))return ''
 return S.me.role==='admin'||S.me.areas.some(k=>k==='*'||p.key===k||p.key.startsWith(k+'::'))?'fork':''
}
export function proposedName(label){
 const stem=Array.from(label).slice(0,38).join('')
 const used=new Set(S.doc.branches.map(t=>t.name))
 if(!used.has(stem))return stem
 let n=2
 while(used.has(stem+' '+n))n++
 return stem+' '+n
}
const amount=p=>[p.value,measureUnit(p)].filter(Boolean).join(' ')
const clean=k=>k.replaceAll("'",'')
const ruleFor=(m,p)=>m.inRules.get(p?.key)?.find(x=>x.rule.status!=='holds')||m.inRules.get(p?.key)?.[0]
export function quickData(input){
 const model=context(),given=model.params.get(input.key)
 const item=input.rule!=null?model.rules[Number(input.rule)]:ruleFor(model,given)
 if(item&&(item.rule.parts?.length||item.rule.terms?.length||item.rule.shift||item.keys.length>2))return
 const rows=item?item.keys.map(key=>model.params.get(key)):[given]
 if(!rows.length||rows.some(p=>!p))return
 const p=rows.find(p=>p.key===input.key)||rows[0]
 if(!p||given&&p!==given)return
 const r=item?.rule
 // Do not infer which side is correct. The user explicitly chooses which
 // declaration to adjust. Only exact equality permits copying the other end.
 const canCopy=rows.length===2&&r?.status==='fails'&&r.op==='='&&rows.every(q=>q.unit===p.unit&&q.value!=null)
 return {rows,p,item,canCopy,mode:permission(p)}
}
export function startCheck(input){
 const d=quickData(input)
 if(!d)return false
 const {p,item}=d
 state().inlineCheck={key:p.key,rule:item?.id,chosen:!!input.key}
 return true
}
function facts(d){
 const {rows,item,canCopy}=d,r=item?.rule
 if(!r)return '<p>该参数尚未设置检查条件。</p>'
 const [a,b]=rows
 const cond={'=':'等于','>=':'大于或等于','<=':'小于或等于','<':'小于','>':'大于'}[r.op]||r.op
 const head=b&&r.op==='='&&readableKey(a)===readableKey(b)?'两端的'+readableKey(a)+'应相同':readableKey(a.owner)+'的'+readableKey(a)+'应'+cond+(b?readableKey(b.owner)+'的'+readableKey(b):r.right+' '+measureUnit(a))
 let diff=''
 if(canCopy){
  const delta=Math.abs(Number(a.value)-Number(b.value))
  if(delta&&Number.isSafeInteger(delta))diff='，相差 '+delta+' '+measureUnit(a)
 }
 const known=r.status==='holds'?'已通过':r.status==='fails'?'未通过':'未决'
 return `<div class="qi-rule"><div><b title="${E(r.label)}">${E(canCopy?findingTitle(r):r.label)}</b>${badge(known,r.status==='holds'?'ok':r.status==='fails'?'bad':'gold')}</div><p>${E(head+diff)}。</p></div>`
}
function endpoints(d,st){
 const {rows,p,item,canCopy}=d
 const link=rows.length===2&&context().connected.get(rows[0].owner)?.get(rows[1].owner)
 const current=rows.map((n,i)=>{
  const peer=rows[1-i]
  const accessible=permission(n),copy=accessible&&canCopy
  const label=readableKey(n.owner)
  const name=rows.length>1&&readableKey(peer.owner)===label?clean(n.owner):label
  const describe=copy?'改为 '+amount(peer):item&&rows.length>1&&accessible?'调整':''
  const channel=link?.length===1&&!link[0].aggregate?(i?link[0].right:link[0].left).caption:''
  return `<button type="button" class="qi-end" data-do="qi-select" ${data('key',n.key)} ${copy?data('copy','yes'):''}
    aria-pressed="${n===p&&!!(st.chosen||st.saved)}" title="${E(n.key)}">
    <span><strong>${E(name)}</strong><small>${E(channel||readableKey(n))}</small></span>
    <b>${E(amount(n))}</b>${describe?'<em>'+E(describe)+'</em>':''}</button>`
 }).join('')
 return `<div class="qi-ends">${current}</div>`
}
function editor(d,st){
 const {p,mode}=d
 if(!mode)return `<p class="qi-muted">${I('lock',15)} ${p.editable?'当前版本或授权范围只允许查看这项参数。':'此声明需要通过模型原件编辑。'}</p>`
 const fork=mode==='fork'
 if(fork&&!st.branch)st.branch=proposedName(readableKey(p.owner)+' · '+readableKey(p)+'调整')
 const value=st.value??p.value
 return `<div class="qi-edit">
 <label for="qi-input">${E(readableKey(p.owner))}的${E(readableKey(p))}</label>
 <div class="qi-change"><span>${E(p.value)}</span>${I('go',16)}
 <input id="qi-input" autocomplete="off" maxlength="110" value="${E(value)}"><span>${E(measureUnit(p))}</span>${square('qi-reset','恢复原值','restore')}</div>
 <small id="qi-state" aria-live="polite"></small></div>
 ${fork?`<label class="qi-branch">新方案名称<input id="qi-branch" maxlength="50" value="${E(st.branch)}"></label>`:''}`
}
export function showCheck(host){
 const st=state().inlineCheck,d=st&&quickData(st)
 if(!d)return false
 const {rows,p,item,canCopy,mode}=d,changed=st.saved,main=mode==='fork'
 const [a,b]=rows,links=b&&context().connected.get(a.owner)?.get(b.owner)
 const pair=links?.length?pairLink(a.owner,b.owner,links.length===1?links[0].rel.key:'','核对接口'):''
 const tools=button('ws-parameter','展开诊断','scan','small qi-more',data('key',p.key)+(item?' '+data('rule',item.id):''))+pair
 const saved=changed?`<div class="qi-saved">${I('check',18)}<div><b>${changed.reverted?'已撤销，记录在':'已保存到'} ${ver(S.r)}</b><p>${E(readableKey(p.owner))}　${E(changed.from)} → ${E(amount(p))}</p></div></div>`:''
 const note=main?'预览会新建方案，确认保存后才修改设计。':mode?'保存在「'+br(S.b)+'」中，主线保持不变。':''
 const canPick=rows.length>1&&rows.some(permission)
 const label=canPick&&canCopy?'选择要调整的一端':canPick?'两端参数':'当前声明'
 const waiting=canCopy&&canPick&&!st.chosen
 const showEditor=!changed&&!waiting
 host.dataset.tab='check'
 host.innerHTML=`<div class="qi-head">${I('scan',17)}<b>${changed?'修改结果':item?'检查参数':'参数详情'}</b><span class="grow"></span>${square('qi-close','返回对象属性','close')}</div>
 <div class="qi-body">${saved}${facts(d)}
 <div class="qi-group"><h3>${label}</h3>${endpoints(d,st)}</div>
 ${showEditor?editor(d,st):''}
 ${waiting?`<div class="qi-origin">${rows.map(v=>`<div class="qi-source"><span>${E(readableKey(v.owner))}</span>${location(v)}</div>`).join('')}</div>`:`<div class="qi-source"><span>声明位置</span>${location(p)}</div>`}
 ${canCopy?'<p class="qi-muted">请根据设备规格决定改哪一端。</p>':''}
 <div class="qi-links">${tools}${button('question-at','询问助手','assistant','small',data('key',p.key))}</div></div>
 <footer>${changed?button('qi-close','完成','check','major')+(mode==='edit'&&!changed.reverted?button('qi-undo','撤销本次修改','restore','small',data('id',S.r)):''):
 mode&&!waiting?`<small>${E(note)}</small><div>${button('qi-close','取消')+button('qi-preview',main?'新建方案并预览':'预览修改','review','major','disabled')}</div>`:button('qi-close','返回对象属性','left')}</footer>`
 const input=$('#qi-input'),field=$('#qi-branch')
 if(input){
  const update=()=>{
   const value=input.value.trim(),dirty=value!==String(p.value)
   st.value=input.value
   if(field)st.branch=field.value
   $('#qi-state').textContent=!value?'请输入数值':dirty?'尚未保存，图中仍是当前值。':'输入新值或选择上方的调整选项。'
   $('[data-do=qi-reset]').disabled=!dirty
   $('[data-do=qi-preview]').disabled=!dirty||!value||!!field&&!field.value.trim()
  }
  input.oninput=update
  if(field)field.oninput=update
  for(const el of [input,field].filter(Boolean))el.onkeydown=e=>{
   if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('[data-do=qi-preview]')?.click()}
  }
  update()
 }
 host.scrollTop=0
 return true
}
export function changeCheck(key,copy){
 const st=state().inlineCheck,d=st&&quickData(st)
 const p=d?.rows.find(row=>row.key===key)
 if(!p)return
 const peer=d.rows.find(row=>row!==p)
 const value=copy&&d.canCopy&&permission(p)?peer.value:p.value
 state().inlineCheck={rule:d.item?.id,key,value,chosen:true}
}
export async function previewCheck(opened,preview){
 const st=state().inlineCheck,d=st&&quickData(st)
 if(!d?.mode)throw new Error('当前参数无法修改，请重新查看权限。')
 const {p}=d,value=st.value.trim()
 if(!value||value===String(p.value))throw new Error('请先填写不同于原值的数值。')
 if(!/^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/.test(value))throw new Error('请填写一个数值，单位无需重复输入。')
 if(d.mode==='fork'){
  const name=st.branch.trim()
  if(!name)throw new Error('请为新方案填写名称。')
  const pos=state().selection.topology,before=current()
  const y=await api('fork',{...before,name})
  if(y.project!==before.p||y.revision!==before.r)throw new Error('工程或版本已经变化，请重新核对。')
  await opened(y,'topology',{restore:{topology:pos},inline:{...st}})
 }
 const currentParameter=context().params.get(p.key)
 if(!currentParameter||currentParameter.value!==p.value||permission(currentParameter)!=='edit')throw new Error('权限或声明已变化，请重新选择参数。')
 return preview('parameters',{changes:{[p.key]:value}},{kind:'parameter',title:readableKey(p.owner)+' · '+readableKey(p),
  from:p.value,to:value,unit:measureUnit(p),inline:{key:p.key,rule:st.rule,saved:{from:p.value}}})
}

// The shortcut only exists immediately after a single parameter save.
// A normal server undo preview still checks ancestry, scope and conflicts.
export function undoCheck(id,preview){
 const st=state().inlineCheck,d=st&&quickData(st)
 if(!st?.saved||st.saved.reverted||S.r!==id||d?.mode!=='edit')throw new Error('版本或授权已变化，请在版本记录中重新核对。')
 const {p}=d
 return preview('undo',{target:id,keys:[p.key]},{kind:'parameter',reverting:true,title:readableKey(p.owner)+' · '+readableKey(p),
  from:p.value,to:st.saved.from,unit:measureUnit(p),inline:{key:p.key,rule:st.rule,saved:{from:p.value,reverted:true}}})
}
