import {S,E,$,$$,api,work,button,square,badge,status,opt,data,row,code,hint,empty,panel,I,fmt,size,short,daytime,last,initials,roleName,actionName,stateName,kindName,can,num,br,ver,vs,isMain,head,writable,current,branchMain,revjob,tasklabel,alertBar,openDialog,closeDialog,showError,encodeFiles} from './ui.js'
import {inspectLinks,context,bar,canChange} from './station.js'
import {display,unit,kind,choosePackage,packSelect,graphPanel,wireGraphic,boardInspector} from './graph.js'

const changeLink=k=>data('k',k)
export const lineFile=(file,line=0,text=null)=>button('source',text||file+(line?' · '+line+' 行':''),'source','link',data('file',file)+' '+data('line',line))
export const tab=(page,label,icon,style='link')=>button('page',label,icon,style,data('page',page))
export const when=(id,name,style='link')=>button('checkout',name,'history',style,data('r',id))
export const zipbar=()=>can('export')?button('download','导出工程','download'):''
export const editing=()=>{
  if(!head())return can('branch')?button('fork','从这里建方案','branches','major'):''
  if(writable())return button('edit','编辑参数','edit','major')
  return can('branch')?button('fork','新建方案','plus','major'):''
}
export function heading(title,subtitle,buttons='',mark=''){
 return `<div class="heading"><div><div class="title"><h1>${E(title)}</h1>${mark}</div>${subtitle?'<div class="subtitle">'+subtitle+'</div>':''}</div><div class="actions">${buttons}</div></div>`
}
export function revbar(){
 const d=S.doc,r=d.revision,j=revjob(r.id)
 return `<span class="flex gap6">${I('branches',15)}${E(br(S.b))}</span> <i class="sep"></i> ${vs(r.id)} <i class="sep"></i> ${E(r.actor)} · ${daytime(r.stamp,true)} ${j?status(j.state):badge('仅本地')}`
}
export function pickInspector(){
 const paired=boardInspector()
 if(paired)return paired
 const d=S.doc,i=d.index
 const obj=i.objects.find(x=>x.key===S.focus)||i.objects[0]
 if(!obj)return empty('没有可访问的对象')
 const params=i.parameters.filter(p=>p.key===obj.key||p.owner===obj.key)
 const links=i.links.filter(x=>x.key===obj.key||x.sourcePath?.includes(obj.key)||x.targetPath?.includes(obj.key))
 const ports=i.objects.filter(x=>x.owner===obj.key&&x.kind==='port')
 const filename=obj.file.split('/').pop(),label=display(obj)
 const children=i.objects.filter(x=>x.owner===obj.key&&x.kind!=='port'&&x.kind!=='attribute')
 return `<div class="inspector">
   <div class="line"><div class="flex gap6"><span class="glyph">${I(obj.kind==='connection'?'graph':'box',20)}</span>
   <div class="grow"><h2 class="break">${E(label)}</h2>${label!==obj.name?`<div class="mono muted break">${E(obj.name)}</div>`:''}</div></div>${badge(kind(obj.kind))}</div>
   <div class="break sub">${E(obj.owner||'顶层包')}</div>
   <div>${lineFile(obj.file,obj.line,filename+' · 第 '+obj.line+' 行')}</div>
   <div class="nx-buttons">${inspectLinks(obj)}</div>
   <hr>
   ${params.length?`<div class="line"><b>参数</b>${writable()?button('edit','修改','edit','link',data('key',params[0].key)):''}</div>
   <div class="mini-values">${params.slice(0,5).map(k=>`<button data-do="attribute" data-key="${E(k.key)}"><span><b>${E(display(k))}</b>${display(k)!==k.name?`<small>${E(k.name)}</small>`:''}</span><strong>${E(k.value)} <small>${E(unit(k))}</small></strong></button>`).join('')||''}</div>`:''}
   ${ports.length?`<b>端口 <small class="muted">/ ${ports.length}</small></b><div class="actions">${ports.slice(0,7).map(p=>button('graph-node',p.name,'pin','small',data('key',p.key))).join('')}</div>`:''}
   ${links.length?`<b>关联连接 <small class="muted">/ ${links.length}</small></b><div class="link-list">${links.slice(0,4).map(q=>button('graph-edge',q.name,'graph','link',data('key',q.key))).join('')}</div>`:''}
   ${children.length?`<b>直接成员</b><div class="link-list">${children.slice(0,4).map(o=>button('graph-node',display(o),'box','link',data('key',o.key))).join('')}</div>`:''}
   ${button('trace','检查关联范围','graph','wide',data('key',obj.key))}
 </div>`
}
function overviewLines(){
 const r=S.doc.revision,s=r.summary,bd=s.board,c=bd?.coverage
 if(c)return `<div class="overview-stripe">${[['board','版图',bd.boards.length],['graph','模型接线',bd.connections],['pin','两端直连',c.direct],['branches','多端分支',c.branches],['files','模型网络',c.nets]].map(([ic,l,n])=>`<div><span>${I(ic)}${l}</span><b>${fmt(n)}</b></div>`).join('')}</div>
 <div class="scope-note"><strong>与电路原件核对</strong><span>网络 ${fmt(c.nets)} / ${fmt(c.total_nets)}</span><span>已归网焊盘 ${fmt(c.pads)} / ${fmt(c.total_assigned)}</span><span>${fmt(c.total_nets-c.nets)} 个网络未映射</span>${tab('board','核对板级接线','board')}</div>`
 return `<div class="overview-stripe">${[['model','工程对象',fmt(s.objects)],['graph','模型连接',fmt(s.connections)],['edit','数值参数',fmt(s.parameters)],['branches','独立方案',S.doc.branches.length-1],['files','文件快照',s.files]].map(([ic,l,n])=>`<div><span>${I(ic)}${l}</span><b>${n}</b></div>`).join('')}</div>`
}
function projectFacts(s){
 if(!s.board?.coverage)return ''
 return panel('工程快照','<div class="box-list">'+row('工程对象',fmt(s.objects))+row('数值参数',fmt(s.parameters))+row('独立方案',fmt(S.doc.branches.length-1))+row('文件快照',fmt(s.files))+'</div>',tab('files','查看原件','files'))
}
export function overview(){
 const d=S.doc,r=d.revision,s=r.summary,graph=graphPanel(),edits=d.history.slice(0,4)
 const tag=d.tags.filter(x=>x.rev===S.r).map(t=>badge(t.name,'gold')).join('')
 return heading(d.project.name,revbar(),tab('topology','打开拓扑','graph','')+zipbar()+editing(),tag)+
   overviewLines()+
   `<div class="split overview-split"><div class="stack">${graph}
    ${panel('最近修改',`<div class="recent">${edits.map(k=>`<button data-do="checkout" data-r="${k.id}">${vs(k.id,k.id===S.r?'focus':'')}<b class="ellipsis">${E(k.comment)}</b><span class="muted ellipsis">${E(br(k.branch))}</span><time>${daytime(k.stamp)}</time>${I('right',14)}</button>`).join('')}</div>`,tab('history','全部版本','history'))}</div>
    <div class="stack">${panel('对象详情',pickInspector(),square('page','模型与参数','xlink',data('page','params')))}
    ${panel('本版复核',`<div class="box-list">${row('模型解析',badge(s.valid?'通过':'需检查',s.valid?'ok':'bad'))}${row('工程审查',r.meta.verification==='stale'?badge('原依据待复验','gold'):status(r.meta.verification))}${row('项目判据',s.rules.length?E(s.rules.filter(q=>q.status==='holds').length+' / '+s.rules.length+' 通过'):badge('未另设判据'))}</div>`,button('checks','查看依据','','link'))}
   ${projectFacts(s)}</div></div>`
}
function sumDetail(r){
 if(!r.terms?.length)return ''
 if(!r.parts)return hint('算式中有参数缺失、数值超范围或单位不匹配，无法计算。','warn')
 const u=r.unit==='W'?'瓦':r.unit
 return `<div class="rule-sum"><strong>${r.parts.map((p,i)=>E((i?(p.sign==='-'?' − ':' + '):'')+p.value)).join('')} = ${E(r.left)} ${E(u)}</strong>
 <details><summary>查看 ${r.parts.length} 项依据</summary>${r.parts.map(p=>`<div class="break">${E((p.sign==='-'?'减去　':'计入　')+p.key+'　'+p.value+' '+u)}</div>`).join('')}<p>按工程设定的参数算式复算，仅覆盖列出的量。</p></details></div>`
}
export function ruleList(rules,btn=true){
 if(!rules?.length)return `<div class="caption">未配置项目数值判据。语法和结构校验不代表实物通过验证。</div>`
 return `<div class="rules">${rules.map(r=>`<div class="rule"><div class="grow"><b>${E(r.label)}</b><div class="sub break">${r.terms?.length?sumDetail(r):r.op?E(last(r.key)+' '+r.op+' '+(r.other?last(r.other):r.value)+(r.shift?' '+(r.shift.startsWith('-')?'− ':'+ ')+r.shift.replace(/^[+-]/,''):'')+(r.unit?'　'+r.unit:'')):E(r.detail)}</div>${r.other?`<small class="muted break">${E(r.key)}　←　${E(r.other)}</small>`:''}</div>${r.op?`<span class="mono">${E(r.left+' '+r.op+' '+(r.shift&&r.rhsRaw?r.rhsRaw+(r.shift.startsWith('-')?' − ':' + ')+r.shift.replace(/^[+-]/,''):r.right))}</span>`:''}${status(r.status)}</div>`).join('')}</div>`
}
export function labSummary(s){
 if(!s)return ''
 if(s.state!=='verified')return hint(s.message||'旧电路回执已失效。','error')
 const cap=s.operation==='adc.verify',p=s.parameters||{}
 const name=cap?'采集板 · '+p.loadPf+' 皮法 · '+(p.adjustPullups?'允许调阻':'保留阻值'):'台架 · 孔边附加余量 '+p.extraUm+' 微米'
 return `<section class="lab-bound"><div class="line"><b>${E(name)}</b>${badge('已绑定复验回执','blue')}</div>
 <p>${E(s.links??'—')} 项绑定　·　${E(s.checks??'—')} 项检查　·　跨图比较 ${E(s.comparisonRows??'未测')} 行</p>
 <p>${cap?'仍有 '+E(s.diagnostics??'待核')+' 项诊断未通过，复核时请保留。':'原理图保留 '+E(s.warnings??'待核')+' 条警告，版图模型未随走线更新。'}</p>
 <p class="caption">${E(s.message)}</p><details><summary>核对交接摘要</summary><small class="break">提交　${E(s.submission)}<br>候选　${E(s.candidate)}</small></details></section>`
}
export function registerNotes(rc){
 if(!rc||rc.state!=='verified')return ''
 const note=rc.counts?.unmatched?hint('另有 '+rc.counts.unmatched+' 项配对未判定，未计入通过或阻断。'+(rc.missing||[]).map(t=>t.connection+' · '+t.reason).join('，')+'。请在工程表格中核对依据。','warn'):''
 const attention=rc.study?.attention||[]
 const unresolved=attention.length?hint('补充复算仍有差异。'+attention.map(t=>t.label+'，'+t.formula).join('。')+'。该口径不自动阻断合稿，需独立评估。','warn'):''
 const additions=rc.additions?.length?hint('含人工补录的设计声明。'+rc.additions.map(t=>t.connection+' · '+t.basis+(t.original?'':'（数值或来源已再修改）')).join('。')+'。尚无实物证明。','warn'):''
 return note+unresolved+additions
}
export function checks(s){
 const n=s.native,bd=s.board
 return `<div class="stack">
 <div class="cols">${panel('OpenSysML 0.14.1',`<div class="box-list">${row('严格校验',badge(s.valid?'通过':'不通过',s.valid?'ok':'bad'))}${row('模型声明',fmt(s.objects))}${row('错误与警告',s.errors+' / '+s.warnings)}${row('关系未定位',fmt(s.unresolved))}</div>`)}
 ${panel('NRTS 独立复验',`<div class="box-list">${row('编译检查',badge(n.status==='pass'?'通过':n.status==='hold'?'待复核':'未完成',n.status==='pass'?'ok':'gold'))}
 ${n.pathCheck?row('原目录严格检查',E(n.checkedFiles+' 份文件通过'))+row('满足 / 违反 / 未决',E(n.satisfied+' / '+n.violated+' / '+n.undecided))+'<p class="caption pad">'+E(n.reason)+'</p>':n.items?row('原生索引项',fmt(n.items))+row('约束检查',n.rules?E(n.satisfied+' / '+n.rules+' 通过'):'模型未声明可执行规则'):`<p class="caption pad">${E(n.reason||'没有返回复验记录')}</p>`}</div>`)}
 </div>${labSummary(s.lab)}${registerNotes(s.register)}${s.register?hint(s.register.state==='verified'?'已按原表重建并核对模型和来源。直接接口判据 '+s.register.checks+' 项，未通过 '+s.register.failed+' 项。':'当前登记表与系统模型不一致，旧行号不能作为本版依据。',s.register.state==='verified'&&!s.register.failed?'ok':'warn'):''}${panel('当前工程判据',`<div class="pad">${ruleList(s.rules)}</div>`)}
 ${n.pathCheck&&n.invalid?.length?`<details class="fold"><summary>未决和违反项定位（显示前 ${n.invalid.length} 项）</summary><div class="pad stack tight">${n.invalid.map(t=>`<div class="line"><b>${E(t.status==='violated'?'违反':'未决')}　${E(t.name==='<anonymous>'?'匿名约束':t.name)}</b>${lineFile(t.file,t.line,t.file+' · 第 '+t.line+' 行')}</div>`).join('')}</div></details>`:n.invalid?.length?hint('未通过的约束　'+n.invalid.map(t=>t.name+' · '+t.file+' '+t.line+' 行').join('；'),'warn'):''}
 ${bd?panel('板级核查',`<div class="pad">${ruleList(bd.rules)}<p class="caption spacer">${E(bd.notice)}</p></div>`):''}
 ${s.blocks.length?hint(s.blocks.join('。'),'error'):hint('原生索引和开放引擎的统计口径不同。项目判据由工程导入者配置，未覆盖硬件电气与实物验收。')}
 <div class="muted break"><small>模型摘要</small>　<code>${E(s.modelDigest)}</code></div></div>`
}
export function paramTable(q=S.filter){
 const d=S.doc,idx=d.index,scope=S.paramScope||'*',term=q.toLowerCase()
 let result=idx.parameters.filter(p=>(scope==='*'||p.key.startsWith(scope+'::'))&&[p.name,display(p),p.key,p.value,p.file].join(' ').toLowerCase().includes(term))
 if(!result.some(p=>p.key===S.selected))S.selected=result[0]?.key||''
 if(!result.length)return empty('没有匹配的数值参数','可切换至对象目录，或直接查看模型源文件。',tab('objects','浏览模型对象','graph'),'search')
 const marked=new Set((d.revision.delta.parameters||[]).map(v=>v.key))
 return `<div class="table-wrap scroll-y"><table class="values"><thead><tr><th>声明与位置</th><th>所属对象</th><th>当前值</th><th>单位</th><th>操作</th></tr></thead><tbody>${result.map(p=>`<tr class="${p.key===S.selected?'selected':''}" data-do="attribute" data-k="${E(p.key)}" tabindex="0" aria-label="${E(p.key)}"><td><b>${E(display(p))}</b> ${marked.has(p.key)?'<i class="changed"></i>':''}<small class="mono">${E(p.name)} · ${p.line}</small></td><td class="break">${E(display(p.owner))}<small>${E(last(p.owner))}</small></td><td><span class="value-number">${E(p.value)}</span></td><td>${E(unit(p)||'—')}</td><td>${canChange(p.key)&&p.editable?button('edit','修改','edit','link',data('key',p.key)):square('trace','检查关联范围','graph',data('key',p.key))}</td></tr>`).join('')}</tbody></table></div>`
}
export function paramInfo(){
 const d=S.doc,x=d.index.parameters.find(k=>k.key===S.selected)
 if(!x&&d.index.parameters.length)return panel('参数详情',empty('未选中参数','调整查询条件后选择一项。','','model'))
 if(!x)return panel('模型检查',checks(d.revision.summary))
 const change=(d.revision.delta.parameters||[]).find(v=>v.key===x.key)
 const obj=d.index.objects.find(v=>v.key===x.owner)
 const rules=(context().inRules.get(x.key)||[]).map(v=>v.rule)
 const assoc=d.index.links.filter(l=>l.sourcePath.includes(x.owner)||l.targetPath.includes(x.owner))
 return panel('参数详情',`<div class="pad stack">
   <div><h2>${E(display(x))}</h2><div class="mono muted break">${E(x.key)}</div></div>
   <div class="value-big">${change?`<span>${E(change.before)}</span> ${I('go')}`:''}<b>${E(x.value)}</b><small>${E(unit(x))}</small></div>
   <div>${row('所属部件',E(display(x.owner)))}${row('声明类型',E(last(x.type)||'未指定'))}${row('来源',lineFile(x.file,x.line,'第 '+x.line+' 行'))}</div>
   ${rules.length?ruleList(rules):''}
   ${assoc.length?`<div><b>所属部件的连接</b><p class="caption">用于定位复核范围</p><div class="link-list spacer">${assoc.slice(0,4).map(c=>button('graph-edge',c.name,'graph','link',data('key',c.key))).join('')}</div></div>`:''}
   ${button('trace','追踪影响范围','graph','wide',data('key',x.key))}${button('question-at','询问此参数','assistant','wide',data('key',x.key))}
   ${canChange(x.key)&&x.editable?button('edit','修改此参数','edit','major wide',data('key',x.key)):!writable()&&can('branch')?button('fork','建立方案后修改','branches','major wide'):''}
 </div>`)
}
export function params(){
 const d=S.doc
 if(!d.index.parameters.some(k=>k.key===S.selected))S.selected=d.index.parameters[0]?.key||''
 const table=paramTable()
 return heading('模型与参数',revbar(),tab('objects','对象目录','model','')+editing())+
   `<div class="split"><div class="nx-stack"><div id="nx-param-map">${parameterMap()}</div><section class="panel"><div class="toolbar"><label class="query grow">${I('search')}<input id="query" aria-label="查找参数" value="${E(S.filter)}" placeholder="搜索参数名、部件或数值"></label>
    <select id="param-scope" class="compact" aria-label="按模型包筛选">${opt('*','所有模型包',S.paramScope||'*')}${d.index.packages.map(k=>opt(k,display(k),S.paramScope)).join('')}</select></div><div id="found">${table}</div></section></div>
    <div id="param-detail">${paramInfo()}</div></div>`
}
export function objectList(){
 const d=S.doc,i=d.index,term=S.filter.trim().toLowerCase(),what=S.objectKind||'*'
 const result=i.objects.filter(x=>(what==='*'||x.kind===what)&&[x.key,display(x),x.file,kind(x.kind)].join(' ').toLowerCase().includes(term))
 return `<div class="mutepad sub">命中 ${fmt(result.length)} 项 ${result.length>350?' · 先列出 350 项，请缩小检索范围':''}</div>
   <div class="scroll-y"><table><tbody>${result.slice(0,350).map(x=>`<tr data-do="select-object" data-key="${E(x.key)}" class="${x.key===S.focus?'selected':''}"><td width="100">${badge(kind(x.kind))}</td><td><b>${E(display(x))}</b><small class="mono">${E(x.key)}</small></td><td>${lineFile(x.file,x.line,'行 '+x.line)}</td></tr>`).join('')}</tbody></table></div>`
}
export function objects(){
 const d=S.doc,i=d.index
 const kinds=Array.from(new Set(i.objects.map(y=>y.kind)))
 return heading('对象目录',fmt(i.objects.length)+' 个模型声明，'+fmt(i.links.length)+' 条可定位关系',tab('params','返回参数','left','')+tab('home','模型结构','graph',''))+
 `<div class="split"><section class="panel"><div class="toolbar"><label class="query grow">${I('search')}<input id="query" aria-label="查找对象" placeholder="限定名、端口、类型或文件" value="${E(S.filter)}"></label><select id="obj-kind" class="compact">${opt('*','全部类型',S.objectKind||'*')}${kinds.map(k=>opt(k,kind(k),S.objectKind)).join('')}</select></div><div id="found">${objectList()}</div></section>
  <div class="stack">${panel('对象详情',pickInspector())}${i.unresolved?.length?panel('未定位关系',`<div class="pad scroll-y">${i.unresolved.slice(0,35).map(o=>`<div class="pair">${E(o.name||o.kind||'关系')} ${lineFile(o.file,o.line,'行 '+o.line)}</div>`).join('')}</div>`,badge(i.unresolved.length+' 条','gold')):''}</div></div>`
}
export function files(){
 const d=S.doc,r=d.revision,bind=r.files,headjob=revjob(r.id)
 return heading('工程原件',revbar(),(bind['register-index.json']?tab('tables','工程表格','files',''):'')+(writable()&&can('attach')?button('attach','添加或换版','plus'):'')+zipbar())+
 `<div class="split"><div class="stack">${panel('文件快照',`<div class="table-wrap"><table><thead><tr><th>工程路径</th><th>用途</th><th>大小</th><th>内容摘要</th><th>操作</th></tr></thead>
 <tbody>${Object.entries(bind).map(([name,f])=>`<tr><td><b>${E(name)}</b></td><td>${badge(f.model?'模型':'附件',f.model?'blue':'')}</td><td class="nowrap">${size(f.bytes)}</td><td>${code(f.sha,12)}</td><td>${f.model?lineFile(name,0,'查看原文'):button('file-meta','详情','info','link',data('name',name))}</td></tr>`).join('')}</tbody></table></div>`,badge(Object.keys(bind).length+' 份'))}
 ${r.summary.board?panel('电路原件与板级模型',`<div class="pad"><p>已根据归网记录和器件身份核对 ${fmt(r.summary.board.connections)} 条模型连接。</p><div class="spacer">${tab('board','进入板级接线','board','major')}</div></div>`):''}
 ${hint('原始路径和内容摘要随版本保留。修改只作用于工程副本，导出时按本版清单恢复文件。')}</div>
 ${panel('本版文件清单',`<div class="pad stack"><div>${row('本机版本',vs(r.id))}${row('Git 提交',code(r.git,12))}${row('共享状态',headjob?status(headjob.state):badge('仅本地'))}${row('总大小',size(r.summary.bytes))}${headjob?.receipt?.head?row('仓库提交',code(headjob.receipt.head,12)):''}</div>
   ${can('export')?button('download','从本机导出','download','wide'):''}
   ${can('export')&&headjob?.state==='verified'?button('download-server','从共享库恢复原件','storage','wide'):''}
 </div>`)}</div>`
}


function parameterMap(){
 const model=context(),p=model.params.get(S.selected)
 if(!p)return ''
 const owner=model.objects.get(p.owner)
 const checks=model.inRules.get(p.key)||[]
 const item=checks.find(v=>v.rule.status!=='holds')||checks[0]
 const refs=(model.neighbors.get(p.key)||[]).filter(d=>d.basis!=='typing'&&d.peer!==p.owner)
 const peer=refs.length&&model.objects.get(refs[0].peer)
 const block=(k,label,title,desc,op,attrs,focus=false)=>`<button data-do="${op}" ${attrs} class="nx-node ${focus?'accent':''}" title="${E(k)}">
 <span>${E(label)}</span><b>${E(title)}</b><small>${E(desc)}</small></button>`
 const a=owner?block(p.owner,'所属对象',display(owner),kind(owner.kind),'nx-locate',data('file',owner.file)+' '+data('key',p.owner)+' '+data('view','#interconnection')):`<div class="nx-node"><span>声明位置</span><b>${E(p.file)}</b><small>第 ${E(p.line)} 行</small></div>`
 const mid=block(p.key,p.name,p.value+(p.unit?' '+last(p.unit):''),last(p.type)||'参数原文','source',data('file',p.file)+' '+data('line',p.line),true)
 const end=item?block(item.rule.label,'关联判据 · '+(stateName[item.rule.status]||'未决'),item.rule.label,[item.rule.left,item.rule.op,item.rule.right].join(' '),'nx-rule',data('rule',item.id)):
  peer?block(peer.key,'相关声明',display(peer),kind(peer.kind),'nx-object',data('key',peer.key)):
  block(p.key,'可用操作','追踪影响范围','按当前版本查询','trace',data('key',p.key))
 const more=checks.length>1?button('nx-related','全部 '+checks.length+' 条判据','shield','link',data('key',p.key)):''
 return `<div class="nx-section">${bar('参数关联',more)}<div class="nx-gridpaper nx-diagram nx-param">
 <div class="nx-chain">${a}<div class="nx-stem"></div>${mid}<div class="nx-stem ${item||peer?'':'dashed'}"></div>${end}</div></div></div>`
}

export {parameterMap}
