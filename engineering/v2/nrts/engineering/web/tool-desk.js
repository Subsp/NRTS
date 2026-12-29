import { $, S, E, I, api, br, can, current, head, openDialog, opt, ver } from './ui.js'

const fmt=value=>JSON.stringify(value,null,2)
const icon=(name,label)=>I(name,16)+E(label)
const button=(op,label,cls='',attrs='')=>`<button type="button" data-inspector="${op}" class="${cls}" ${attrs}>${label}</button>`
const raw=value=>`<pre class="td-json" tabindex="0">${E(fmt(value))}</pre>`
const pill=(text,tone='')=>`<span class="td-pill ${tone}">${E(text)}</span>`
const warning=msg=>`<p class="td-warning" role="alert">${E(msg)}</p>`
const projectReason=()=>!S.doc?'先打开一个工程，即可调试该版本的工具。':
 !can('export')?'当前账号没有该工程的导出权限。可使用合成样例评测。':
 !head()?'历史版本无法单独调试。打开方案最新版后，可选择历史版作为对照。':''

function example(tool){
 const args={...tool.example}
 const focus=S.talkFocus||S.focus
 const selected=S.doc.index.objects.find(v=>v.key===focus&&!v.ambiguous)
 const part=selected||S.doc.index.objects.find(v=>v.kind==='part'&&!v.ambiguous)
 if(part&&['topology','impact'].includes(tool.name))args.key=part.key
 if(part&&tool.name==='locate')args.query=part.key.split('::').pop()
 return fmt(args)
}

function metrics(data){
 const c=data.coverage
 if(c&&typeof c.declared==='number')return `<dl class="td-stats">${[
  ['相关连接',data.total],['显式端口',c.declared],['图中已连',c.connected],['图内无边',c.noEdge],
  ['未映射',c.unmapped],['端点残缺',c.incomplete]
 ].map(([k,v])=>`<div><dt>${k}</dt><dd>${E(v)}</dd></div>`).join('')}</dl>`
 return ''
}

function tableView(data){
 const ports=data.section==='ports', rows=ports?data.ports:data.connections
 const statuses={connected:'图中已连',noEdge:'图内无边',unmapped:'未映射',incomplete:'端点残缺'}
 const titles=ports?['显式端口','图中状态','相关边数','定义位置']:['连接','端点一','端点二','定义位置']
 const label=rows.length?`第 ${data.offset+1}–${data.offset+rows.length} 项，共 ${data.sectionTotal} 项`:'当前页无记录'
 return `<p class="td-desc">${ports?'端口':'连接'} · ${label}</p>
  ${data.omitted?warning('本页包含超长记录，请缩小查询范围。'):''}
  <div class="td-scroll"><table><thead><tr>${titles.map(x=>'<th>'+x+'</th>').join('')}</tr></thead>
   <tbody>${rows.map(x=>{
    if(x.omitted)return '<tr><td colspan="4">超长记录未展示</td></tr>'
    const cells=ports?[x.key,statuses[x.status]||x.status,x.edgeCount??'未知']:[x.name,x.source||'缺端点',x.target||'缺端点']
    cells.push(x.file+(x.line?' · '+x.line:''))
    return '<tr>'+cells.map(v=>'<td>'+E(v)+'</td>').join('')+'</tr>'
   }).join('')}</tbody></table></div>`
}

export function toolSettings(){
 const why=projectReason(), scope=current(), me=S.me
 const versions=why?'':S.doc.history.filter(v=>v.id!==S.r).map(v=>opt(v.id,ver(v.id)+' · '+br(v.branch)+' / '+v.comment,'')).join('')
 openDialog('设置 · 智能体工具',`<div id="tool-desk">
 <div class="td-top">
  <nav aria-label="工具设置">${button('manual',icon('terminal','人工调试'))}${button('suite',icon('check','自动评测'))}</nav>
  <span>${I('lock',14)}本机执行 · 不调用在线模型</span>
 </div>
 <div id="td-manual">
 ${why?`<div class="td-blank">${I('lock',30)}<p>${E(why)}</p>${button('suite','查看自动评测')}</div>`:
 `<div class="td-scope"><div><strong>${E(S.doc.project.name)}</strong>　${E(br(S.b))} · ${E(ver(S.r))}</div>
 <label>比较基准<select id="td-base">${opt('','仅当前版','')}${versions}</select></label></div>
 <div class="td-work"><aside id="td-list"></aside><section id="td-detail"></section></div>`}
 </div><section id="td-suite" hidden></section>
 <div class="td-note" role="status" id="td-note"></div></div>`,'','xlarge td-dialog')
 const root=$('#tool-desk'), q=s=>$(s,root)
 const stillHere=()=>root.isConnected&&S.me===me&&S.p===scope.p&&S.r===scope.r&&S.b===scope.b
 let tools=[],selected=null,base=null,report=null,busy=false,pageArgs=null
 const drafts=new Map()
 function status(value){q('#td-note').textContent=value}
 function tab(manual){
  q('#td-manual').hidden=!manual
  q('#td-suite').hidden=manual
  for(const k of ['manual','suite'])q('[data-inspector="'+k+'"]').setAttribute('aria-pressed',String(manual===(k==='manual')))
  status(manual?(why?'仅显示本机可用操作。':'每次单独执行，记录调试事件。参数和结果仅在本次窗口内显示。'):'只用合成样例，不读取当前工程。')
 }
 async function execute(action,message){
  if(busy)return
  busy=true
  q('#td-manual').inert=true
  q('#td-suite').inert=true
  root.setAttribute('aria-busy','true')
  q('#td-error')?.remove()
  status(message)
  try{await action()}catch(e){
   if(stillHere()){
    q('#td-note').insertAdjacentHTML('beforebegin',`<div id="td-error">${warning(e.message)}</div>`)
    status('请核对输入及当前版本后重试。')
   }
  }finally{
   busy=false;root.removeAttribute('aria-busy')
   q('#td-manual').inert=false
   q('#td-suite').inert=false
  }
 }
 function pick(name){
  if(selected&&q('#td-args'))drafts.set(selected.name,q('#td-args').value)
  selected=tools.find(t=>t.name===name)
  pageArgs=null
  if(!selected)return
  for(const b of root.querySelectorAll('[data-tool]'))b.setAttribute('aria-pressed',String(b.dataset.tool===name))
  const t=selected, schema=t.inputSchema, fields=Object.entries(schema.properties)
  const disabled=t.simulation&&(!can('edit')||S.doc.branch.state!=='open'||S.doc.project.main===scope.b)
  q('#td-detail').innerHTML=`<div class="td-row"><h3>${E(t.title)} <code>${E(t.name)}</code></h3>${pill(t.simulation?'仅预演':'只读')}</div>
   <p class="td-desc">${E(t.description)}</p>
   <details class="td-doc"><summary>参数说明与定义 · ${fields.length} 项</summary>
   ${fields.map(([key,f])=>`<p><code>${E(key)}</code> · ${schema.required?.includes(key)?'必填':'可选'}　${E(f.description||f.type)}</p>`).join('')}
   ${raw(schema)}</details>
   <div class="td-row"><label for="td-args">输入参数</label>
    <div>${name==='topology'?button('ports','查端口','small')+button('connections','查连接','small'):''}
    ${button('reset','重置示例','link small')}</div>
   </div>
   <textarea id="td-args" spellcheck="false" rows="${name==='preview_many'?9:5}">${E(drafts.get(name)??example(t))}</textarea>
   <div class="td-row"><span>${disabled?'预演需要可编辑的开放独立方案。':'请核对示例中的对象与数值。'}</span>
   ${button('run',icon('go',t.simulation?'运行预演':'运行工具'),'major',disabled?'disabled':'')}</div>
   <div id="td-result" aria-live="polite"><p class="td-idle">运行后可在此查看回执、耗时和原始数据。</p></div>`
  q('#td-detail').scrollTop=0
  if(q('#td-list').scrollWidth>q('#td-list').clientWidth)q('[data-tool][aria-pressed=true]').scrollIntoView({block:'nearest',inline:'center'})
  status('每次单独执行，记录调试事件。不会保存工程修改。')
 }
 async function catalog(){
  base=q('#td-base').value||null
  const name=selected?.name
  tools=[];selected=null;drafts.clear()
  q('#td-list').innerHTML=''
  q('#td-detail').innerHTML='<p class="td-idle">正在核对版本与权限…</p>'
  let data
  try{data=await api('toolCatalog',{...scope,base})}
  catch(e){
   q('#td-detail').innerHTML=button('reload','重读目录')
   throw e
  }
  if(!stillHere())return
  tools=data.tools
  let group=''
  q('#td-list').innerHTML=`<div class="td-label">本轮目录 · ${tools.length} 项</div>`+tools.map(t=>{
   const title=group===t.group?'':`<h4>${E(t.group)}</h4>`
   group=t.group
   return title+button('pick',`<b>${E(t.title)}</b><code>${E(t.name)}</code>`,'',`data-tool="${E(t.name)}"`)
  }).join('')
  pick(tools.some(t=>t.name===name)?name:tools[0]?.name)
 }
 function args(){
  let a
  try{a=JSON.parse(q('#td-args').value)}catch{throw new Error('参数格式有误，请检查双引号、逗号与大括号。')}
  if(!a||typeof a!=='object'||Array.isArray(a))throw new Error('请输入一个参数对象。')
  return a
 }
 function clearResult(){
  pageArgs=null
  q('#td-result').innerHTML=''
 }
 async function run(){
  if(!selected||q('[data-inspector="run"]').disabled)return
  clearResult()
  const input=args(), name=selected.name
  const result=await api('toolDebug',{...scope,base,name,arguments:input})
  if(!stillHere())return
  const a=result.response, d=a.data||{}, out=q('#td-result')
  const hasNext=Number.isSafeInteger(d.next)&&d.next>(input.offset||0)&&selected.inputSchema.properties.offset
  pageArgs=hasNext?{...input,offset:d.next}:null
  const partial=d.partial||d.changesLimited||d.limited||d.packagesPartial||d.checksPartial||d.partialBlocks||d.nativeDetailsLimited
  const keys=name==='locate'?(d.rows||[]).filter(r=>r.key&&!r.ambiguous).slice(0,4):[]
  out.innerHTML=`<div class="td-row"><strong>工具回执</strong>
    <div>${pill(a.ok?'调用成功':'调用失败',a.ok?'good':'fail')}${partial?pill('部分结果','warn'):''}
    ${pill('版本 '+a.revision+' · '+result.durationMs+' 毫秒')}
    ${hasNext?button('next','下一页','small'):''}</div></div>
    ${a.ok?'':warning(a.hint||a.error||'本次调用未完成。')}
    ${metrics(d)}
    ${d.scope&&typeof d.scope==='string'?`<p class="td-desc">${E(d.scope)}</p>`:''}
    ${keys.length?`<div class="td-jump">查拓扑 ${keys.map(r=>button('use',E(r.key),'small',`data-key="${E(r.key)}"`)).join('')}</div>`:''}
    ${name==='topology'&&a.ok?tableView(d):''}
    ${name==='topology'&&a.ok?`<details class="td-doc"><summary>原始回执</summary>${raw(a)}</details>`:raw(a)}`
  out.scrollIntoView({block:'nearest'})
  status('回执仅对应本次调用，不消耗助手对话次数。关闭窗口后清空。')
 }
 function renderSuite(){
  const r=report
  q('#td-suite').innerHTML=`<div class="td-intro"><div><h3>离线回归评测</h3>
   <p>使用内存中的相机模型和模拟授权，检查工具选择范围、接线、分页、权限与回执。</p></div>
   ${button('evaluate',icon('go',r?'重新评测':'运行评测'),'major')}</div>
   ${!r?`<div class="td-blank">${I('shield',34)}<strong>使用内置样例</strong>
    <p>无需打开工程。评测执行本地工具逻辑，不评价在线模型的回答。</p></div>`:
   `<div class="td-row td-summary"><div>${pill(r.passed+' / '+r.total+' 通过',r.failed?'warn':'good')}
   ${r.failed?pill(r.failed+' 项失败','fail'):''}${pill('耗时 '+r.durationMs+' 毫秒')}</div>
   ${button('download',icon('download','导出报告'),'small')}</div>
   <div class="td-cases" tabindex="0">${[...r.cases].sort((a,b)=>Number(a.ok)-Number(b.ok)).map(c=>
    `<div class="td-case">${pill(c.ok?'通过':'失败',c.ok?'good':'fail')}
     <div><b>${E(c.title)}</b><p>${E(c.detail)}</p></div><code>${E(c.durationMs)} 毫秒</code></div>`).join('')}</div>`}`
 }
 function download(){
  const url=URL.createObjectURL(new Blob([fmt(report)],{type:'application/json'}))
  const a=document.createElement('a')
  a.href=url;a.download='nrts-tool-evaluation.json';a.click()
  setTimeout(()=>URL.revokeObjectURL(url),3000)
 }
 root.addEventListener('input',e=>{if(e.target.id==='td-args')clearResult()})
 root.addEventListener('change',e=>{
  if(e.target.id==='td-base')execute(catalog,'正在核对比较范围…')
 })
 root.addEventListener('click',e=>{
  const t=e.target.closest('button[data-inspector]')
  if(!t||busy||!stillHere())return
  e.preventDefault()
  const op=t.dataset.inspector
  q('#td-error')?.remove()
  if(op==='manual'||op==='suite'){tab(op==='manual');return}
  if(op==='pick')return pick(t.dataset.tool)
  if(op==='reload')return execute(catalog,'正在读取工具目录…')
  if(op==='evaluate')return execute(async()=>{
   const r=await api('toolEvaluate')
   if(!stillHere())return
   report={...r,version:S.session.version,evaluatedAt:new Date().toISOString(),mode:'offline'}
   renderSuite()
   status('已完成 '+r.total+' 项本机检查。报告仅含合成样例结果。')
  },'正在执行合成样例…')
  if(op==='download')return download()
  if(op==='reset'){q('#td-args').value=example(selected);clearResult();return}
  if(op==='use'){pick('topology');q('#td-args').value=fmt({key:t.dataset.key,section:'connections'});return}
  if(op==='ports'||op==='connections'){
   try{q('#td-args').value=fmt({...args(),section:op,offset:0});clearResult()}
   catch(err){status(err.message)}
   return
  }
  if(op==='next'&&pageArgs)q('#td-args').value=fmt(pageArgs)
  if(op==='run'||op==='next')execute(run,'正在执行本机工具…')
 })
 renderSuite()
 tab(!why)
 if(!why)execute(catalog,'正在读取工具目录…')
}

