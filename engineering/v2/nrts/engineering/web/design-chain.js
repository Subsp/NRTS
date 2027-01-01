import {S,E,$,$$,button,I,can,current,api,data,opt,openDialog,hint,writable,br,ver,empty} from './ui.js'
import {context,state,name,location,topLink} from './station.js'
import {isAction,isPart,isRequirement} from './relation-index.js'
import {readableKey} from './interconnect.js'

const plain=x=>name(x).replace(/^'|'$/g,'')
const named=k=>k.split('::').every(t=>/^(?:[\p{L}_][\p{L}\p{N}_]*|'[-\p{L}\p{N}_ .()（）、，。]+')$/u.test(t))
const titleText=value=>{
 const s=String(value||'').trim()
 if(!s||s.length>80||!/^[-\p{L}\p{N}_ .()（）、，。]+$/u.test(s))throw new Error('请填写 1 至 80 字的名称，可包含文字、数字、空格、括号、句号、下划线或短横。')
 return "'"+s+"'"
}
const scoped=()=>can('edit')&&(S.me.role==='admin'||S.me.areas.includes('*'))&&!S.doc.revision.summary.board&&!S.doc.revision.files['register-index.json']
const allowed=()=>writable()&&scoped()
const canFork=()=>!writable()&&can('branch')&&scoped()&&models().length
const models=()=>Object.keys(S.doc.revision.files).filter(s=>/\.sysml$/i.test(s))
const blank=()=>({action:'',actor:'',newActor:'',input:'',output:'',condition:'',retry:''})
function initial(){
 const model=context(),obj=model.objects.get(state().requirements?.key)
 return {file:models()[0],requirement:isRequirement(obj)&&named(obj.key)?obj.key:'',title:'',children:'',flow:'',rows:[blank()]}
}
function declarations(spec,model){
 if(!spec.rows.length)throw new Error('请至少添加一个动作。')
 let number=1
 while(model.objects.has('Design_'+number))number++
 const pkg='Design_'+number,rows=spec.rows,req=spec.requirement||titleText(spec.title),flow=titleText(spec.flow)
 if(spec.requirement&&(!isRequirement(model.objects.get(req))||!named(req)))throw new Error('原需求已经变化，请重新选择。')
 if(req===flow)throw new Error('请用不同名称区分需求与功能。')
 const actors=new Set(),args=new Set(),names=rows.map(r=>titleText(r.action)),valid=new Set(names)
 if(valid.size!==names.length)throw new Error('同一功能中的动作需要不同名称。')
 const assignees=rows.map(row=>{
  if(!row.actor)return ''
  if(row.actor==='@new'){
   const actor=titleText(row.newActor)
   if(actor===flow||actor===req)throw new Error('设备名与新建需求或功能重名。')
   actors.add(actor);return actor
  }
  if(!model.choices.includes(row.actor)||model.objects.get(row.actor)?.kind!=='part'||!named(row.actor))throw new Error('执行设备不在当前模型中，请重新选择。')
  const target=reference(model.objects.get(row.actor),model)
  if(!target)throw new Error('找不到所选设备的完整声明路径，请重新选择。')
  return target
 })
 const code=['package '+pkg+' {']
 if(!spec.requirement){
  const subs=spec.children.split(/\r?\n/).map(x=>x.trim()).filter(Boolean).map(titleText)
  if(new Set(subs).size!==subs.length)throw new Error('请检查重复的子需求。')
  code.push('    requirement '+req+(subs.length?' {':';'))
  for(const sub of subs)code.push('        requirement '+sub+';')
  if(subs.length)code.push('    }')
 }
 for(const actor of actors)code.push('    part '+actor+';')
 code.push('    action '+flow+' {')
 rows.forEach((row,i)=>{
  if(!row.condition.trim()&&row.retry!=='')throw new Error('返回动作需要明确的条件。')
  if(row.condition.trim()){
   if(i===rows.length-1)throw new Error('请为有条件的动作添加下一步。')
   const key=titleText(row.condition)
   if(valid.has(key))throw new Error('条件输入和动作需使用不同的名称。')
   args.add(key)
  }
 })
 for(const arg of args)code.push('        in attribute '+arg+' : ScalarValues::Boolean;')
 rows.forEach((row,i)=>{
  const io=[]
  if(row.input.trim())io.push('in item '+titleText(row.input)+';')
  if(row.output.trim())io.push('out item '+titleText(row.output)+';')
  if(io.length===2&&row.input.trim()===row.output.trim())throw new Error('同一动作的输入与输出需使用不同名称。')
  code.push('        action '+names[i]+(io.length?' { '+io.join(' ')+' }':';'))
 })
 for(let i=0;i<names.length-1;i++){
  const row=rows[i],guard=row.condition.trim()?titleText(row.condition):''
  code.push('        first '+names[i]+(guard?' if '+guard:'')+' then '+names[i+1]+';')
  if(guard&&row.retry!==''){
   const target=Number(row.retry)
   if(!Number.isInteger(target)||target<0||target>i)throw new Error('请选择条件不成立时返回的动作。')
   code.push('        first '+names[i]+' if not '+guard+' then '+names[target]+';')
  }
 }
 code.push('    }','    dependency designBasis from '+flow+' to '+req+';')
 assignees.forEach((actor,i)=>{
  if(actor)code.push('    allocation assign'+(i+1)+' allocate '+flow+'.'+names[i]+' to '+actor+';')
 })
 code.push('}')
 return {text:code.join('\n'),key:spec.requirement||pkg+'::'+req,flow:pkg+'::'+flow}
}
function actorChoices(keys,active=''){
 const short=new Map(),display=key=>readableKey(key)
 for(const key of keys)short.set(display(key),(short.get(display(key))||0)+1)
 return keys.map(k=>opt(k,short.get(display(k))>1?k:display(k),active)).join('')
}
function focusStep(i){
 const next=$$('.dc-step')[i]
 next?.scrollIntoView({block:'nearest'})
 $('[data-field=action]',next)?.focus({preventScroll:true})
}
function designDialog(spec=initial()){
 if(!allowed()||!models().length){
  const fork=canFork()
  return openDialog('需求与功能建模',hint(fork?'当前版本只读。请先创建独立方案，在方案中建立需求与动作。':'当前操作需要可编辑的独立方案、普通 SysML 原件和全部区域的模型编辑权限。配对原件请使用对应设计工具。'),button('close','关闭')+(fork?button('fork','建立独立方案','branches','major',data('resume','design')):''))
 }
 const m=context(),nodes=m.choices.filter(key=>m.objects.get(key).kind==='part'&&reference(m.objects.get(key),m))
 const requirement=m.requirements.filter(r=>named(r.key))
 const chooseActor=(actor,i)=>`<label>执行设备<select data-field="actor" aria-label="第 ${i+1} 步执行设备">${opt('','暂未分配',actor)}${opt('@new','＋ 新建设备',actor)}${actorChoices(nodes,actor)}</select></label>`
 const field=(key,label,value,placeholder='')=>`<label>${label}<input data-field="${key}" value="${E(value)}" maxlength="80" placeholder="${E(placeholder)}"></label>`
 const steps=spec.rows.map((r,i)=>`<div class="dc-step" data-step="${i}">
  <span class="dc-order">${String(i+1).padStart(2,'0')}</span>${field('action','动作',r.action,'动作名称')}${chooseActor(r.actor,i)}
  <div class="dc-new" ${r.actor==='@new'?'':'hidden'}>${field('newActor','设备名称',r.newActor,'新建或复用本次同名设备')}</div>
  ${button('dc-remove','移除','minus','small',data('index',i)+(spec.rows.length===1?' disabled':''))}
  <details ${r.input||r.output||r.condition?'open':''}><summary>输入、输出${i<spec.rows.length-1?'与分支':''}</summary>
   <div>${field('input','输入项',r.input)}${field('output','输出项',r.output)}
   ${i<spec.rows.length-1?field('condition','进入下一步的条件',r.condition,'布尔输入名称，可选')+`<label>条件为假时<select data-field="retry">${opt('','未指定返回动作',r.retry)}${spec.rows.slice(0,i+1).map((s,j)=>opt(String(j),'回到第 '+(j+1)+' 步 '+s.action,r.retry)).join('')}</select></label>`:''}</div>
  </details></div>`).join('')
 openDialog('需求与功能建模',`<div id="dc-form"><div class="dc-spec"><label>模型文件<select id="dc-file">${models().map(k=>opt(k,k,spec.file)).join('')}</select></label>
 <label>需求<select id="dc-existing">${opt('','＋ 新建需求',spec.requirement)}${requirement.map(r=>opt(r.key,r.key,spec.requirement)).join('')}</select></label>
 <div id="dc-newreq" ${spec.requirement?'hidden':''}>${field('title','需求名称',spec.title,'检测到目标后保存图像')}
 <label>子需求（可选）<textarea id="dc-children" rows="3" maxlength="1400" placeholder="每行一项">${E(spec.children)}</textarea></label></div>
 ${field('flow','功能名称',spec.flow,'图像处理')}<p>先写下动作顺序。设备可以稍后分配，输入、输出和条件按需展开。</p></div>
 <div class="dc-steps"><div class="line"><h3>动作与执行设备</h3><span class="grow"></span>${button('dc-add','添加动作','plus','small')}</div>
 <div class="dc-tip">在动作栏按回车添加下一步，也可以一次粘贴多行动作。</div>${steps}
 <details id="dc-source"><summary>查看候选模型声明</summary><pre></pre></details></div></div>`,
 `<small>${E(br(S.b))} · ${ver(S.r)}　待预览</small>`+button('close','放弃')+button('dc-preview','预览建模结果','review','major'),'xlarge dc-editor')
 const form=$('#dc-form')
 form.onkeydown=event=>{
  if(event.key!=='Enter'||event.isComposing||!event.target.matches('[data-field=action]'))return
  event.preventDefault()
  const i=Number(event.target.closest('.dc-step').dataset.step)
  if(i+1<spec.rows.length)focusStep(i+1)
  else if(event.target.value.trim())$('[data-do=dc-add]').click()
 }
 form.onpaste=event=>{
  const field=event.target
  if(!field.matches('[data-field=action]')||!event.clipboardData)return
  const rows=event.clipboardData.getData('text/plain').split(/\r\n?|\n/).map(v=>v.trim()).filter(Boolean)
  if(rows.length<2)return
  event.preventDefault()
  if(rows.length>150||rows.some(v=>v.length>80)){
   $('.dc-tip').textContent='请每次粘贴 150 行以内，每个动作名称不超过 80 字。'
   return
  }
  const spec=readDesign(),i=Number(field.closest('.dc-step').dataset.step)
  // Inserted actions must not change the identity of existing retry targets.
  const overwrite=!field.value||field.selectionStart===0&&field.selectionEnd===field.value.length
  if(overwrite)spec.rows[i].action=rows.shift()
  for(const row of spec.rows)if(row.retry!==''&&Number(row.retry)>i)row.retry=String(Number(row.retry)+rows.length)
  spec.rows.splice(i+1,0,...rows.map(action=>({...blank(),action})))
  designDialog(spec);focusStep(i+rows.length)
 }
 form.onchange=event=>{
  const t=event.target
  if(t.id==='dc-existing')$('#dc-newreq').hidden=!!t.value
  if(t.dataset.field==='actor')$('.dc-new',t.closest('.dc-step')).hidden=t.value!=='@new'
 }
 const source=$('#dc-source')
 const update=()=>{
  if(!source.open)return
  const out=$('pre',source)
  try{out.textContent=declarations(readDesign(),m).text}catch(e){out.textContent=e.message}
 }
 source.ontoggle=update;form.oninput=update
}
function readDesign(){
 const form=$('#dc-form')
 const fields=el=>Object.fromEntries($$('[data-field]',el).map(n=>[n.dataset.field,n.value.trim()]))
 return {...fields($('.dc-spec',form)),file:$('#dc-file').value,requirement:$('#dc-existing').value,children:$('#dc-children').value,rows:$$('.dc-step',form).map(row=>({...blank(),...fields(row)}))}
}
function designActions({preview}){
 return {
  'ws-design':()=>designDialog(),
  'dc-more':({key})=>assignmentForm(context().objects.get(key)),
  'dc-device':({key})=>assignmentForm(context().objects.get(key)),
  'dc-assign':({key})=>assignDevice(key,preview),
  'dc-add':()=>{
   const spec=readDesign()
   spec.rows.push(blank());designDialog(spec)
   focusStep(spec.rows.length-1)
  },
  'dc-remove':({index})=>{
   const d=readDesign(),i=Number(index)
   if(d.rows.length===1)return
   d.rows.splice(i,1)
   for(const row of d.rows){
    if(row.retry==='')continue
    if(Number(row.retry)===i)row.retry=''
    else if(Number(row.retry)>i)row.retry=String(Number(row.retry)-1)
   }
   designDialog(d);focusStep(Math.min(i,d.rows.length-1))
  },
  'dc-preview':async()=>{
   if(!allowed())throw new Error('当前版本或权限已经变化，请重新打开。')
   const draft=readDesign(),next=declarations(draft,context()),before=state().key
   const original=await api('source',{...current(),name:draft.file})
   if(!S.me||!S.doc||before!==state().key)throw new Error('工作版本已切换，请重新打开建模工具。')
   const options={name:draft.file,sha:original.sha,text:original.text+'\n'+next.text+'\n'}
   await preview('source',options,{kind:'design',target:next.key,flow:next.flow,draft})
  }
 }
}
const allocated=rel=>['allocation','AllocationUsage'].includes(rel.kind)
function actionsOf(root,m){
 const steps=(m.children.get(root.key)||[]).filter(isAction)
 return steps.length?steps:[root]
}
function actorList(step,m){
 const result=new Map()
 for(const r of m.touches.get(step.key)||[]){
  if(!allocated(r))continue
  const peer=r.source===step.key?r.target:r.target===step.key?r.source:null
  const o=m.objects.get(peer)
  if(isPart(o))result.set(o.key,o)
 }
 return [...result.values()]
}
function flowsFor(req,m){
 const out=new Map()
 for(const rel of m.touches.get(req.key)||[]){
  if(rel.kind!=='dependency')continue
  const o=m.objects.get(rel.source===req.key?rel.target:rel.target===req.key?rel.source:'')
  if(isAction(o))out.set(o.key,o)
 }
 return [...out.values()]
}
const missingAllocations=new WeakMap()
// Only count distinct actions in explicitly related requirements. Missing
// assignments are design work, independent of numeric checks and approvals.
export function allocationGaps(m){
 if(missingAllocations.has(m))return missingAllocations.get(m)
 const unique=new Map()
 for(const r of m.requirements)for(const flow of flowsFor(r,m)){
  for(const step of actionsOf(flow,m)){
   if(!['action','ActionUsage','PerformActionUsage'].includes(step.kind)||unique.has(step.key)||actorList(step,m).length)continue
   unique.set(step.key,{requirement:r.key,flow:flow.key,step:step.key})
  }
 }
 const out=[...unique.values()]
 missingAllocations.set(m,out)
 return out
}
function allocatedRequirements(obj,m){
 if(!isPart(obj))return []
 const rows=[]
 for(const req of m.requirements){
  const found=flowsFor(req,m).some(act=>actionsOf(act,m).some(o=>actorList(o,m).some(d=>d.key===obj.key)))
  if(found)rows.push(req)
 }
 return rows
}
function indirectActors(req,m){
 const actors=new Map()
 for(const flow of flowsFor(req,m))for(const step of actionsOf(flow,m)){
  for(const o of actorList(step,m))actors.set(o.key,o)
 }
 return [...actors.values()]
}
// Read locations from the same frozen revision that supplied the index.
// A missing source only disables the extra labels, never the relationship.
async function prepareDesignLabels(){
 const m=context(),st=state()
 if(st.flowSources)return
 const links=S.doc.index.links.filter(l=>l.kind==='TransitionUsage'||allocated(l))
 const files=[...new Set(links.map(r=>r.file))].filter(f=>S.doc.revision.files[f]?.bytes<1500000).slice(0,4)
 const results=await Promise.allSettled(files.map(name=>api('source',{...current(),name})))
 const labels=new Map()
 for(const result of results){
  if(result.status!=='fulfilled'||!S.doc)continue
  const x=result.value
  if(S.doc.revision.files[x.name]?.sha===x.sha)labels.set(x.name,x.text.split(/\r?\n/))
 }
 if(S.doc&&m===context())st.flowSources=labels
}
function declarationLine(o){return state().flowSources?.get(o.file)?.[o.line-1]||''}
function condition(rel){
 if(rel.kind!=='TransitionUsage')return ''
 const text=declarationLine(rel).trim(),a=name(rel.source),b=name(rel.target)
 if(!text.startsWith('first '+a+' if ')||!text.endsWith(' then '+b+';'))return ''
 return text.slice(('first '+a+' if ').length,-(' then '+b+';').length).replace(/^not /,'非 ').replaceAll("'","")
}
function direction(o){
 const line=declarationLine(o),part=name(o.key),start=line.indexOf(part)
 if(start<0||start!==line.lastIndexOf(part))return '数据项'
 const prefix=line.slice(0,start).trim()
 return /\bin item$/.test(prefix)?'输入':/\bout item$/.test(prefix)?'输出':'数据项'
}
function reference(obj,m){
 if(!obj||!named(obj.key))return ''
 const parts=[]
 let o=obj
 while(o&&o.kind!=='package'&&parts.length<32){
  parts.unshift(name(o.key))
  o=m.objects.get(o.owner)
 }
 if(o?.kind!=='package')return ''
 return o.key+'::'+parts.join('.')
}
function resumeAssignment(key){return assignmentForm(context().objects.get(key))}
function assignControl(step,m,more=false){
 if(!reference(step,m))return ''
 const extra=data('key',step.key)
 if(allowed())return button(more?'dc-more':'dc-device',more?'增加设备':'分配设备','plus','small',extra)
 if(canFork())return button('fork',more?'建方案追加设备':'建方案分配','branches','small',data('resume','assign')+' '+extra+' title="新建独立方案，为'+E(plain(step.key))+'分配设备"')
 return ''
}
function assignmentForm(step){
 const m=context()
 if(!allowed()||!isAction(step)||!reference(step,m))throw new Error('当前动作或版本不允许新增分配。')
 const assigned=actorList(step,m),available=m.choices.map(key=>m.objects.get(key))
  .filter(o=>o?.kind==='part'&&reference(o,m)&&!assigned.includes(o))
 openDialog('为动作选择执行设备',`<div class="stack"><strong>${E(plain(step.key))}</strong>
 ${assigned.length?`<div>已有分配　${assigned.map(o=>E(o.key)).join('、')}</div>`:''}
 <label>${assigned.length?'增加执行设备':'执行设备'}<select id="dc-device">
 ${actorChoices(available.map(o=>o.key))}${opt('@new','＋ 新建设备','')}</select></label>
 <label id="dc-part-field" ${available.length?'hidden':''}>设备名称<input id="dc-new-part" maxlength="80" placeholder="在模型中增加一个部件"></label>
 ${hint('将增加一条分配声明，保留原有执行设备与动作顺序。')}</div>`,button('close','取消')+button('dc-assign','预览分配','review','major',data('key',step.key)))
 $('#dc-device').onchange=e=>{$('#dc-part-field').hidden=e.target.value!=='@new'}
}
async function assignDevice(key,preview){
 const m=context(),step=m.objects.get(key),choice=$('#dc-device')?.value,actor=m.objects.get(choice)
 if(!allowed()||!isAction(step)||!reference(step,m))throw new Error('动作或权限已变化，请重新打开。')
 const prior=actorList(step,m),action=reference(step,m),create=choice==='@new'
 const device=create?titleText($('#dc-new-part').value):reference(actor,m)
 if(!create&&(actor?.kind!=='part'||!device||prior.includes(actor)))throw new Error('设备已分配或无法唯一定位，请重新选择。')
 let n=1
 while(m.objects.has('Assignment_'+n))n++
 const original=await api('source',{...current(),name:step.file})
 if(!S.doc||m!==context()||original.sha!==S.doc.revision.files[step.file]?.sha)throw new Error('工程已切换，请重新选择动作。')
 const added=create?'    part '+device+';\n':''
 const candidate=`\npackage Assignment_${n} {\n${added}    allocation assignment allocate ${action} to ${device};\n}\n`
 const old=prior.map(o=>plain(o.key)),newName=create?plain(device)+'（新建）':plain(actor.key)
 await preview('source',{name:step.file,sha:original.sha,text:original.text+candidate},{kind:'allocation',title:plain(step.key),
  from:old.join('、')||'未分配',to:[...old,newName].join('、'),target:state().requirements.key,step:key})
}
function allocationDetails(obj,m){
 if(!isAction(obj))return ''
 const devices=actorList(obj,m),add=assignControl(obj,m,!!devices.length)
 if(!devices.length&&!add)return ''
 return `<section class="dc-executors"><div class="line"><h3>执行设备 · ${devices.length}</h3>
 ${add}</div>
 ${devices.map(d=>{
  const ports=m.ports.get(d.key)||[]
  return `<div class="dc-part-ports">${topLink(d,readableKey(d.key))}<small>${ports.length?'设备声明的端口':'未见直接声明的端口'}</small>
  <div class="nx-buttons">${ports.map(p=>topLink(p,plain(p.key))).join('')}</div></div>`
 }).join('')}
 ${devices.length?'<p>分配关系定位到设备。动作数据项对应的具体端口仍需接口声明。</p>':''}</section>`
}
function requirementFacts(obj,m){
 if(!isRequirement(obj))return ''
 const actions=flowsFor(obj,m)
 const evidence=(m.touches.get(obj.key)||[]).some(r=>{
   const peer=m.objects.get(r.source===obj.key?r.target:r.source)
   return ['verification','VerificationCaseDefinition','VerificationCaseUsage'].includes(peer?.kind)
 })
 return `<div class="dc-verification">
 ${actions.length?`<span>关联功能 · ${actions.length} 项</span>`:'<span class="dc-missing">未找到直接关联的功能</span>'}
 <span>${evidence?'可定位验证用例，结论需另查。':'当前索引未找到直接关联的验证用例。'}</span></div>`
}
function flowMap(steps,obj,m,edges,focus){
 const x=212,w=158,margin=10,width=x*steps.length-54+2*margin
 const col=new Map(steps.map((o,i)=>[o.key,i]))
 const links=[]
 let lanes=0
 for(const rel of edges){
  const i=col.get(rel.source),j=col.get(rel.target)
  if(i==null||j==null)continue
  const a=margin+i*x,b=margin+j*x,t=condition(rel)
  const directed=rel.directed||!!t,style=rel.kind==='TransitionUsage'?'guard':'seq'
  const d=j===i+1?`M${a+w} 112H${b-4}`:`M${a+w/2+8} 184V${218+lanes*28}H${b+w/2-8}V188`
  const tx=j===i+1?a+w+27:(a+b+w)/2,ty=j===i+1?97:212+lanes*28
  const label=t||(rel.kind==='TransitionUsage'?'条件':j===i+1?'':'后续')
  if(j!==i+1)lanes++
  links.push(`<g class="${style}" tabindex="0" role="button" data-do="source" ${data('file',rel.file)} data-line="${Number(rel.line)}" aria-label="核对迁移 ${E(label)}">
    <title>${E(declarationLine(rel).trim()||rel.key)}</title><path d="${d}" ${directed?'marker-end="url(#dc-arrow)"':''}/><path class="dc-target" d="${d}"/>
    <text x="${tx}" y="${ty}" text-anchor="middle">${E(label.length>6&&j===i+1?label.slice(0,5)+'…':label)}</text></g>`)
 }
 const h=203+lanes*28
 const cards=steps.map((step,i)=>{
  const devices=actorList(step,m),items=(m.children.get(step.key)||[]).filter(o=>o.kind==='ItemUsage')
  const owner=devices.find(d=>d.key===focus)||devices[0],label=plain(step.key)
  const add=owner&&allowed()&&reference(step,m)?button('dc-more','','plus','small dc-extend',data('key',step.key)+' aria-label="为'+E(label)+'增加设备" title="增加执行设备"'):''
  const assigned=owner?topLink(owner,readableKey(owner.key)+(devices.length>1?' 等 '+devices.length+' 项':''))+add:
    assignControl(step,m)||'<span>未分配</span>'
  const body=items.map(o=>`<small title="${E(o.key)}">${direction(o)}　${E(plain(o.key))}</small>`).join('')
  return `<div class="dc-stage" style="left:${(margin+i*x)/width*100}%;width:${w/width*100}%">
   <div class="dc-allocation ${owner?'assigned':'gap'}">${assigned}</div>
   <button class="dc-action ${step.key===obj.key||devices.some(device=>device.key===focus)?'here':''}" data-do="nx-object" ${data('key',step.key)} title="${E(step.key)}">
    <b>${I('route',15)}${E(label)}</b><span>${body||'<small>无直接数据项</small>'}</span>
    <small>${owner?'已分配执行设备':'未找到设备分配'}</small>
   </button></div>`
 }).join('')
 return `<div class="dc-map" style="min-width:${width}px;height:${h}px">
 <svg width="100%" height="${h}" viewBox="0 0 ${width} ${h}" preserveAspectRatio="none"><defs><marker id="dc-arrow" orient="auto" markerWidth="6" markerHeight="6" refX="5.5" refY="3"><polygon points="0 0,6 3,0 6" fill="#526b83"/></marker></defs>${links.join('')}</svg>
 ${cards}</div>`
}
function mappedFlow(obj,m){
 const parent=m.objects.get(obj.owner)
 const st=state()[S.page],focus=st.peer||st.anchor
 const flows=isRequirement(obj)?flowsFor(obj,m):[]
 const chosen=flows.find(f=>f.key===focus||actionsOf(f,m).some(s=>actorList(s,m).some(d=>d.key===focus)))
 const flow=isAction(obj)?isAction(parent)?parent:obj:chosen||flows[0]
 if(!flow)return ''
 const steps=actionsOf(flow,m)

 const ids=new Set(steps.map(x=>x.key)),unassigned=steps.filter(x=>!actorList(x,m).length)
 const edges=S.doc.index.links.filter(r=>ids.has(r.source)&&ids.has(r.target)&&((r.kind==='SuccessionAsUsage'&&r.directed)||r.kind==='TransitionUsage'))
 if(!steps.length||steps.length>18)return ''
 const buttonFor=(o,icon)=>button('nx-object',plain(o.key),icon,'dc-requirement',data('key',o.key)+' title="'+E(o.key)+'"')
 return `<div class="dc-path ws-paper"><div class="dc-title">${isRequirement(obj)?buttonFor(obj,'shield')+I('right',15):''}${buttonFor(flow,'route')}
 ${flows.length>1?`<small>共 ${flows.length} 项功能，选择矩阵中的关联项切换</small>`:''}
 <span class="grow"></span>${unassigned.length?'<small>'+unassigned.length+' 个动作未找到分配</small>':'<small>均可定位到执行设备</small>'}</div>
 ${flowMap(steps,obj,m,edges,focus)}</div>`
}
export {resumeAssignment,allocationDetails,requirementFacts,declarations,designDialog,designActions,allocatedRequirements,indirectActors,mappedFlow,prepareDesignLabels}
