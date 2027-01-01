import {allocationGaps,requirementFacts,allocationDetails,allocatedRequirements,indirectActors,mappedFlow} from './design-chain.js'
import {S,E,button,badge,data,fmt,empty,hint,can,writable,I} from './ui.js'
import {heading,revbar} from './panels.js'
import {context,state,name,bar,location,pathText,typeOf,resultBadge,pageBtn,canChange,topLink,pairLink,ruleLink,searchBox,pageSlice,match} from './station.js'
import {isRequirement,isAction,issueGroups} from './relation-index.js'
import {linkHorizontal} from './diagram-vendor.js'

const basisNames={typing:'类型引用',reference:'引用',expression:'表达式引用',specialization:'特化',subsetting:'子集关系',redefinition:'重定义'}
const edgeLine=linkHorizontal().source(()=>[0,18]).target(()=>[94,18])
const scanKind=x=>isAction(x)?'activities':'requirements'
const ratio=r=>[r.left??'—',r.op||'?',r.right??'—',r.unit||''].join(' ').trim()
const verifyName={pass:'通过',hold:'未通过或待决',incompatible:'结论不一致',unavailable:'工具未配置',unsupported:'覆盖不足',partial:'部分覆盖'}
const issuesFor=new WeakMap()
function issues(doc=S.doc){
 if(issuesFor.has(doc))return issuesFor.get(doc)
 const m=doc.revision.summary,i=doc.index,model=context(),items=[]
 for(const v of model.rules)if(v.rule.status!=='holds'){
  items.push({kind:'判据',title:v.rule.label,why:ratio(v.rule),obj:model.params.get(v.rule.key),rule:v,severity:v.rule.status==='fails'?'未通过':'未决'})
 }
 for(const o of [...(i.unresolved||[]),...model.missing])items.push({
  kind:'端点',title:(o.owner?name(o.owner)+' · ':'')+typeOf(o)+(o.name&&o.name!==o.kind?' '+o.name:''),obj:o,why:o.reason||'端点标识不唯一或无法定位到具体声明。',severity:'未定位'
 })
 for(const a of i.ambiguous||[])items.push({kind:'重名',title:a.key||a.name||String(a),obj:a.file?a:null,why:'同一标识对应多个声明。请在原文核对限定名。',severity:'有歧义'})
 const files=new Set(Object.keys(doc.revision.files||{}))
 for(const message of i.diagnostics||[]){
  const text=typeof message==='string'?message:message.message||JSON.stringify(message)
  const m=text.match(/^(.+?):(\d+):\d+\s+(.+)$/)
  const obj=m&&files.has(m[1])?{file:m[1],line:Number(m[2])}:null
  items.push({kind:'解析',title:obj?m[3]:text,why:obj?obj.file:'模型引擎诊断',obj,severity:/\berror\b/i.test(text)?'错误':'提示'})
 }
 if(m.native?.status&&m.native.status!=='pass'){
  items.push({kind:'复核',title:'独立核验 · '+(verifyName[m.native.status]||m.native.status),why:m.native.reason||'查看本版复核中的引擎信息。',severity:'待复核'})
 }
 if(m.board?.rules?.length){
  for(const r of m.board.rules)if(r.status!=='holds')items.push({kind:'板级',title:r.label||r.key,why:r.detail||'请核对归网记录和原件版本。',severity:r.status==='fails'?'未通过':'待复核'})
 }
 const result=items.map((item,id)=>({...item,id}))
 issuesFor.set(doc,result)
 return result
}
const metric=(label,value,ic,attrs='')=>`<button data-do="nx-issue-filter" ${data('kind',attrs)}><span>${I(ic)}${E(label)}</span><strong>${fmt(value)}</strong></button>`
function evidenceRows(group){
 if(group.records.length===1)return location(group.obj)
 return `<div class="ws-sources"><h3>原文位置 · ${group.records.length} 处</h3>${group.records.map(({obj:o})=>
  `<div>${location(o)}<small title="${E([o.source,o.target].join(' / '))}">${E((o.source?name(o.source):'端点未定')+' / '+(o.target?name(o.target):'端点未定'))}</small></div>`
 ).join('')}</div>`
}
function issueHint(v){
 if(v.records.length>1)return v.obj.file+' · '+v.records.length+' 处　'+v.why
 if(v.kind==='端点'&&v.obj.file)return v.obj.file+' · 第 '+v.obj.line+' 行　'+(v.obj.source||'端点未定')+' / '+(v.obj.target||'端点未定')
 return v.obj?.key||v.obj?.file||v.why
}
function issueContent(){
 const items=issues(),st=state().issues,summary=S.doc.revision.summary
 const all=items.filter(v=>(!st.kind||v.kind===st.kind)&&match(st.q,v.title,v.why,v.obj?.file,v.obj?.key,v.obj?.owner,v.obj?.line,v.obj?.source,v.obj?.target))
 const groups=issueGroups(all),slice=pageSlice(groups,st,10),selected=slice.items.find(v=>v.id===st.id)||slice.items[0]
 st.id=selected?.id
 const native=summary.native||{},invalid=native.invalid||[],nfiles=S.doc.revision.files
 const nativeLinks=native.status==='hold'?`<p>未决 ${fmt(native.undecided)} 项，违反 ${fmt(native.violated)} 项。当前摘要提供 ${invalid.length} 个位置。</p>
 <div class="nx-native-list">${invalid.map(t=>`<div>${nfiles[t.file]?location(t):E(t.file)} ${badge(t.status==='violated'?'违反':'未决',t.status==='violated'?'bad':'gold')}</div>`).join('')}</div>`:''
 const detail=selected?`<section><div class="nx-kicker">${E(selected.kind)}　/　${E(selected.severity)}</div>
 <h2>${E(selected.title)}</h2><p>${E(selected.why)}</p>${selected.obj?pathText(selected.obj.owner||selected.obj.key||selected.obj.file):''}${evidenceRows(selected)}</section>
 <section><h3>下一步</h3>
 ${selected.rule?`<p>核对参与计算的参数和声明位置。在独立方案中预览改值后，再核对相同判据。</p>${ruleLink(selected.rule.id,'查看参数与判据','major')}`:
 selected.kind==='板级'?pageBtn('board','板图追线','board'):selected.kind==='复核'?`${nativeLinks}<p>工具覆盖情况会影响合稿。请核对当前版本的复核记录及本机工具。</p>${button('about','本机检查','shield')} ${pageBtn('evidence','复核依据','review')}`:
 `<p>对照声明和所属对象，核对使用路径、定义及端口。</p><div class="nx-buttons">${topLink(context().objects.get(selected.obj?.owner),'定位所属对象')}${pageBtn('files','工程原件','files')}</div>`}
 </section>`:empty('当前范围无诊断','可调整筛选或查看复核报告。','','shield')
 const counts=kind=>items.filter(v=>v.kind===kind).length
 return heading('诊断记录',revbar(),button('checks','本版复核','review'))+
 `<div class="nx-metrics">${metric('全部记录',items.length,'review')}${metric('未通过或未决判据',counts('判据'),'warn','判据')}${metric('未定位端点',counts('端点'),'pin','端点')}${metric('独立核验待处理',counts('复核'),'shield','复核')}</div>
 <div class="nx-work"><div class="nx-stack">
 <section class="nx-section">${bar('诊断记录',searchBox('issues','查找对象、端点或行号',st.q),badge(groups.length<all.length?groups.length+' 组 · '+all.length+' 条':all.length+' 条'))}
 <div class="nx-tabs">${['',...new Set(items.map(v=>v.kind))].map(kind=>button('nx-issue-filter',kind||'全部','',kind===(st.kind||'')?'small black':'small',data('kind',kind))).join('')}</div>
 ${slice.items.map(v=>`<button type="button" class="nx-item ${v===selected?'is-on':''}" data-do="nx-issue" data-id="${v.id}"><span>${E(v.kind)}</span>
 <span><b>${E(v.title)}</b><small>${E(issueHint(v))}</small></span>${badge(v.severity,['错误','未通过'].includes(v.severity)?'bad':'gold')}</button>`).join('')||empty('没有符合条件的记录','仍可在本版复核中查看覆盖范围。','','shield')}${slice.pager}
 </section>
 ${summary.blocks?.length?`<section class="nx-section">${bar('合稿限制',button('checks','查看依据','review','link'))}<ul class="nx-reasons">${summary.blocks.map(m=>`<li>${E(m)}</li>`).join('')}</ul></section>`:''}
 </div><aside class="nx-side nx-section">${bar('诊断详情')}${detail}</aside></div>`
}
function relationList(obj){
 const model=context(),items=[],keys=new Set()
 function add(key,label,direction,origin){
  const peer=model.objects.get(key)
  if(!peer||peer.key===obj.key)return
  const id=JSON.stringify([key,label,direction,origin?.key])
  if(!keys.has(id)){keys.add(id);items.push({peer,label,direction,origin})}
 }
 for(const rel of model.touches.get(obj.key)||[]){
  const from=rel.source===obj.key||rel.sourcePath?.includes(obj.key)
  const exact=rel.source===obj.key||rel.target===obj.key
  add(from?rel.target:rel.source,typeOf(rel)+(exact?'':' · 经过'),rel.directed?(from?1:-1):0,rel)
 }
 for(const dep of model.neighbors.get(obj.key)||[])add(dep.peer,basisNames[dep.basis]||dep.basis,0,null)
 if(obj.owner)add(obj.owner,'所属对象',0,null)
 for(const child of model.children.get(obj.key)||[])add(child.key,'成员',0,child)
 return items
}
function miniNode(obj,label='',accent=false){
 const owner=name(obj.owner||'')
 return `<button ${data('key',obj.key)} class="nx-node ${accent?'accent':''}" data-do="nx-object" title="${E(obj.key)}">
 <span>${I(isAction(obj)?'graph':isRequirement(obj)?'shield':'box',15)}${E(label||typeOf(obj))}</span>
 <b>${E(name(obj.key))}</b><small>${E(obj.owner?owner:obj.file||'')}</small></button>`
}
function join(label,dir){
 return `<div class="nx-join" title="${E(label)}"><span>${E(label)}</span><svg aria-hidden="true" viewBox="0 0 94 36" preserveAspectRatio="none">
 <path d="${edgeLine({})}"/>${dir?`<path d="${dir>0?'M86 13L93 18L86 23':'M8 13L1 18L8 23'}"/>`:''}</svg></div>`
}
function objectDiagram(obj,rel){
 const before=rel.find(v=>v.direction<0)||rel.find(v=>!v.direction)
 const after=rel.find(v=>v.direction>0)||rel.find(v=>v!==before&&!v.direction)
 const group=(v,isBefore)=>!v?'<span></span><span></span>':isBefore?miniNode(v.peer)+join(v.label,-v.direction):join(v.label,v.direction)+miniNode(v.peer)
 return `<div class="nx-gridpaper nx-diagram"><div class="nx-chain">${group(before,true)}${miniNode(obj,'当前 · '+typeOf(obj),true)}${group(after,false)}</div></div>`
}
function objectDetails(obj){
 const items=relationList(obj),st=state()[S.page],mapped=mappedFlow(obj,context())
 if(st.peer)items.sort((a,b)=>Number(b.peer.key===st.peer)-Number(a.peer.key===st.peer))
 const start=Math.min(Math.max(0,st.skip||0),Math.max(0,items.length-1))
 const view=isAction(obj)?'#action':isRequirement(obj)?'#matrix':'#interconnection'
 const diagram=topLink(obj,view==='#action'?'OpenSysML 动作图':view==='#matrix'?'OpenSysML 矩阵':'拓扑定位',view)
 const buttons=
  button('trace','影响分析','branches','small',data('key',obj.key))+
  button('question-at','询问助手','assistant','small',data('key',obj.key))
 const selected=`<aside class="nx-section nx-side">${bar('对象详情','',badge(typeOf(obj)))}
 <section><h2>${E(name(obj.key))}</h2>${pathText(obj.key)}${location(obj)}
 <div class="nx-buttons">${buttons}</div>
 ${requirementFacts(obj,context())}</section>
 ${allocationDetails(obj,context())}
 <section>${bar('关联声明', '',badge(items.length))}
 <div class="nx-peers">${items.slice(start,start+6).map(v=>`<div><button data-do="nx-object" ${data('key',v.peer.key)} title="${E(v.peer.key)}">
 <small>${E(v.label)}　${v.direction>0?'→':v.direction<0?'←':''} ${E(typeOf(v.peer))}</small><b>${E(name(v.peer.key))}</b></button>
 ${location(v.origin||v.peer)}</div>`).join('')||'<p>索引中没有可唯一定位的关联声明。</p>'}</div>
 ${items.length>6?`<div class="nx-buttons">${button('nx-peers','上一组','','small',data('skip',start-6)+(start?'':' disabled'))}${button('nx-peers','下一组','','small',data('skip',start+6)+(start+6<items.length?'':' disabled'))}</div>`:''}
 </section></aside>`
 return {selected,graph:`<section class="nx-section">${bar(isAction(obj)?'动作上下文':'关系路径',diagram,badge(items.length+' 条'))}
 ${mapped||(isAction(obj)&&actionFlow(obj,items))||objectDiagram(obj,items.slice(start))}<div class="nx-legend">${mapped?'按显式分配和迁移列出。点执行设备定位到模型，点声明核对条件。':'箭头表示有向关系。引用关系不能证明需求已满足。'}</div></section>`}
}


function ruleDetails(item){
 const model=context(),{rule,keys,owners}=item
 const pair=owners.length===2&&model.connected.get(owners[0])?.has(owners[1])?pairLink(owners[0],owners[1]):''
 const facts=keys.map(k=>model.params.get(k)||model.objects.get(k)||{key:k})
 const center=`<div class="nx-node accent"><span>${I('shield',16)}工程判据</span><b>${E(rule.label)}</b>
 <strong>${E(ratio(rule))}</strong>${resultBadge(rule)}</div>`
 const left=facts[0],right=facts[1],term=(p,label)=>p?.file?miniNode(p,label):`<div class="nx-node"><span>未定位</span><b>${E(p?.key)}</b></div>`
 const operand=(p,i)=>`${name(p.owner||p.key)}　${rule.parts?.[i]?.sign||''}${p.value??'—'} ${p.unit||''}`
 const formula=rule.parts?.length?`<div class="nx-terms">${facts.map((p,i)=>`<button data-do="nx-object" ${data('key',p.key)}${p.file?'':' disabled'} title="${E(p.key)}"><small>${E(name(p.owner||p.key))}</small><strong>${E((rule.parts[i]?.sign||'')+' '+(rule.parts[i]?.value??'—'))}</strong></button>`).join('')}<b>=</b>${center}</div>`:
 `<div class="nx-chain">${term(left,operand(left,0))}${join('模型参数',0)}${center}${join(right?'对照参数':'限定值',0)}
 ${right?term(right,operand(right,1)):`<div class="nx-node"><span>限定值</span><b>${E(rule.right)} ${E(rule.unit)}</b></div>`}</div>`
 const graph=`<section class="nx-section">${bar('参数与判据',pair,resultBadge(rule))}<div class="nx-gridpaper nx-diagram">${formula}</div>
 <div class="nx-legend">数值来自当前版本。选择参数查看其声明与关联对象。</div></section>`
 const selected=`<aside class="nx-section nx-side">${bar('判据详情','',resultBadge(rule))}
 <section><h2>${E(rule.label)}</h2><code class="nx-ratio">${E(ratio(rule))}</code>${rule.detail?hint(rule.detail,'warn'):''}
 <p>工程导入时配置的判据。结果仅覆盖列出的参数与比较条件。</p>
 ${!writable()&&can('branch')?button('fork','建立独立方案','branches','major'):''}</section>
 ${facts.map(p=>`<section><div class="nx-kicker">${E(name(p.owner||p.key))}</div>
 <h3>${E(p.name||name(p.key))}　<code>${E(p.value??'—')} ${E(p.unit||'')}</code></h3>
 ${pathText(p.key)}${location(p)}<div class="nx-buttons">
 ${topLink(model.objects.get(p.owner),'定位对象')}
 ${p.editable&&canChange(p.key)?button('edit','修改参数','edit','major small',data('key',p.key)):''}
 ${p.file?button('question-at','询问助手','assistant','small',data('key',p.key)):''}</div></section>`).join('')}
 </aside>`
 return {selected,graph}
}
function focusObject(key){
 const obj=context().objects.get(key)
 if(!obj)throw new Error('此对象在当前版本中无法唯一定位。')
 const page=scanKind(obj)
 state()[page]={mode:isRequirement(obj)||isAction(obj)?'model':'focus',key,page:0}
 if(isAction(obj)&&context().touches.get(key)?.some(l=>l.kind==='SuccessionAsUsage'&&l.directed))state()[page].mode='flow'
 return page
}
function reverseLookup(key){
 const page='requirements'
 state()[page]={mode:'reverse',anchor:key}
 return page
}
function modelRows(list){
 return list.map(obj=>({obj,id:obj.key}))
}
function traceContent(){
 const page=S.page,model=context(),st=state()[page],req=page==='requirements'
 const modelItems=req?model.requirements:model.actions
 const inFlow=req?[]:modelItems.filter(obj=>(model.touches.get(obj.key)||[]).some(rel=>rel.kind==='SuccessionAsUsage'&&rel.directed&&(rel.source===obj.key||rel.target===obj.key)))
 if(!st.mode){
  st.mode=inFlow.length?'flow':'model'
  const gap=req&&!st.key&&allocationGaps(model)[0]
  if(gap)Object.assign(st,{key:gap.requirement,peer:gap.flow,jump:true})
 }
 const reverse=st.mode==='reverse'&&model.objects.has(st.anchor),focused=st.mode==='focus'&&model.objects.has(st.key)
 let available=[]
 if(reverse){
  const selected=model.objects.get(st.anchor),related=relationList(selected)
  const rows=[...new Map([...related.map(v=>v.peer).filter(isRequirement),...allocatedRequirements(selected,model)].map(v=>[v.key,v])).values()]
  available=[...modelRows(rows),...(model.inRules.get(st.anchor)||[])]
 }else if(focused){
  const node=model.objects.get(st.key),related=relationList(node)
  available=modelRows([node,...new Map(related.map(v=>[v.peer.key,v.peer])).values()])
 }else if(st.mode==='rules'||st.mode==='failed'){
  available=model.rules.filter(v=>st.mode==='rules'||v.rule.status!=='holds')
 }else available=modelRows(st.mode==='flow'?inFlow:modelItems)
 const visible=available.filter(v=>v.rule?match(st.q,v.rule.label,...v.keys):match(st.q,v.obj.key,v.obj.file,v.obj.name))
 const find=v=>v.rule?st.id===v.id:v.obj.key===st.key
 const index=visible.findIndex(find)
 if(st.jump&&index!==-1)st.page=Math.floor(index/10)
 st.jump=false
 const slice=pageSlice(visible,st,10),pick=slice.items.find(find)||slice.items[0]
 if(pick?.rule){
  st.id=pick.id;st.key=null
  state().selection.ruleKey=pick.rule.key;state().selection.ruleLabel=pick.rule.label
 }else if(pick?.obj){st.key=pick.obj.key;st.id=null}
 const details=pick?.rule?ruleDetails(pick):pick?.obj?objectDetails(pick.obj):null
 const actions=button('ws-design','需求与功能建模','route','small')
 const subtitle=reverse?'与 '+st.anchor+' 相关的需求与判据':focused?'所选对象与相邻声明':req?'模型需求':'功能架构与动作流'
 const tabs=req?[['model','模型需求',modelItems.length]]:[['flow','有先后关系',inFlow.length],['model','全部动作',modelItems.length]]
 const filter=`<div class="nx-tabs">${tabs.map(([k,label,count])=>button('nx-mode',label+' '+fmt(count),'',k===st.mode?'small black':'small',data('mode',k))).join('')}
 ${reverse||focused?badge(reverse?'反向追溯':'对象上下文','gold'):''}<span class="grow"></span>${searchBox(page,'搜索名称、路径或文件',st.q)}</div>`
 const blank=empty(st.q?'找不到匹配的对象':reverse?'没有直接关联的判据或需求':req?'当前分类没有记录':'本版未索引到动作声明',
 st.q?'请更换搜索词。':reverse?'按明确关系和动作分配回查，其他依赖可通过影响分析查看。':req?'模型需求与工程判据分开列出。可使用建模工具补充或对照原件。':'请查看模型原文或切换到另一个工程。部件间的接线不会作为动作顺序。',
 reverse?button('nx-object','查看对象关系','graph','small',data('key',st.anchor)):pageBtn('files','工程原件','files'),'graph')
 const rows=slice.items.map(v=>{
  const {rule,obj}=v
  const text=rule?rule.label:name(obj.key)
  const title=rule?v.keys.join(' / '):obj.key
  const result=rule?resultBadge(rule):badge((model.touches.get(obj.key)?.length||0)+(model.neighbors.get(obj.key)?.length||0)+' 条引用或关系')
  return `<button data-do="nx-row" ${rule?data('rule',v.id):data('key',obj.key)}
  class="nx-item ${v===pick?'is-on':''}" aria-pressed="${v===pick}">
  <span>${E(rule?'工程判据':typeOf(obj))}</span><span><b>${E(text)}</b><small title="${E(title)}">${E(title)}</small></span>
  <span class="nx-outcome">${rule?`<code>${E(ratio(rule))}</code>`:''}${result}</span></button>`
 }).join('')
 const title=req?'需求与双向追溯':'功能架构与动作流'
 const matrix=req&&st.mode==='model'&&slice.items.length&&!st.list?traceMatrix(slice.items,pick?.obj,st):''
 const toggle=req&&st.mode==='model'?button('nx-matrix-toggle',st.list?'显示矩阵':'显示清单','model','small'):''
 return heading(title,revbar(),actions)+`<div class="nx-work${details?'':' single'}"><div class="nx-stack">
 ${filter}${details?.graph||''}<section class="nx-section">${bar(matrix?'需求关系矩阵':subtitle,toggle,badge(visible.length+' 项'))}${matrix||rows||blank}${slice.pager}</section>
 </div>${details?.selected||''}</div>`
}
function traceActions({go,draw,locate}){
 return {
  'nx-issue-filter':({kind})=>{state().issues={kind};draw()},
  'nx-issue':({id})=>{state().issues.id=Number(id);draw()},
  'nx-mode':({mode})=>{state()[S.page]={mode};draw()},
  'nx-matrix-toggle':()=>{const st=state().requirements;st.list=!st.list;draw()},
  'nx-columns':({offset})=>{state().requirements.col=Number(offset);draw()},
  'nx-cell':({key,peer})=>{Object.assign(state().requirements,{key,peer,skip:0});draw()},
  'nx-row':({key,rule})=>{
   const st=state()[S.page]
   Object.assign(st,{skip:0,peer:'',id:rule!=null?Number(rule):null,key:key||null})
   if(st.mode==='focus')st.page=0
   draw()
  },
  'nx-peers':({skip})=>{state()[S.page].skip=Math.max(0,Number(skip));draw()},
  'nx-related':({key})=>go(reverseLookup(key)),
  'nx-object':({key})=>{const page=focusObject(key);state()[page].jump=true;return go(page)},
  'nx-locate':locate
 }
}

export {traceContent,issueContent,traceActions,issues,relationList}

function traceMatrix(current,chosen,st){
 const seen=new Map()
 const matrix=current.map(({obj})=>{
  const map=new Map()
  const direct=relationList(obj),allocated=indirectActors(obj,context()).map(peer=>({peer,label:'经动作分配'}))
  for(const r of [...allocated,...direct]){
   const {peer}=r
   if(!map.has(peer.key))map.set(peer.key,new Set())
   map.get(peer.key).add(r.label)
   if(!seen.has(peer.key))seen.set(peer.key,{obj:peer,count:0})
   seen.get(peer.key).count++
  }
  return {obj,map}
 })
 const cols=[...seen.values()].sort((a,b)=>b.count-a.count)
 if(!cols.length)return ''
 const offset=Math.min(Math.max(st.col||0,0),Math.max(0,Math.floor((cols.length-1)/5)*5))
 const focus=cols.slice(offset,offset+5).map(v=>v.obj)
 const controls=cols.length>5?`<div class="nx-pager"><span>本页关联对象 ${offset+1}–${offset+focus.length} / ${cols.length}</span>
 ${button('nx-columns','上一组','','small',data('offset',offset-5)+(offset>0?'':' disabled'))}
 ${button('nx-columns','下一组','','small',data('offset',offset+5)+(offset+5<cols.length?'':' disabled'))}</div>`:''
 const head=focus.map(p=>`<th scope="col"><button data-do="nx-related" ${data('key',p.key)} title="${E(p.key)}">
 <b>${E(name(p.key))}</b><small>${E(typeOf(p))}</small></button></th>`).join('')
 const body=matrix.map(({obj,map})=>`<tr class="${obj.key===chosen?.key?'is-on':''}">
 <th scope="row"><button data-do="nx-row" ${data('key',obj.key)} aria-pressed="${obj.key===chosen?.key}" title="${E(obj.key)}"><b>${E(name(obj.key))}</b><small>${E(name(obj.owner))}</small></button></th>
 ${focus.map(p=>{
  const links=map.get(p.key)
  if(!links)return '<td>·</td>'
  const label=[...links].join('、')
  return `<td><button data-do="nx-cell" aria-pressed="${obj.key===chosen?.key&&st.peer===p.key}" ${data('key',obj.key)} ${data('peer',p.key)} title="${E(obj.key+' / '+label+' / '+p.key)}">${E(label)}</button></td>`
 }).join('')}</tr>`).join('')
 return `<div class="nx-matrix"><table><thead><tr><th>需求声明</th>${head}</tr></thead><tbody>${body}</tbody></table></div>${controls}
 <div class="nx-legend">点列名反查对象，点单元格核对关系。空格只表示未找到直接关联。</div>`
}
function actionFlow(obj,items){
 const steps=items.filter(r=>r.origin?.kind==='SuccessionAsUsage'&&r.direction&&isAction(r.peer))
 if(!steps.length)return ''
 const left=steps.filter(r=>r.direction<0).slice(0,4),right=steps.filter(r=>r.direction>0).slice(0,4)
 const count=Math.max(left.length,right.length),height=130*count,mid=height/2
 const route=linkHorizontal()
 const before=left.length>0,after=right.length>0
 const block=before&&after?26:39,space=before&&after?11:17,start=before&&after?0:2.5
 const center=before?start+block+space:start
 const box=(item,x,y,active=false)=>{
  const n=item.peer
  return `<button class="nx-flowbox${active?' is-on':''}" data-do="${active?'source':'nx-object'}" ${data('key',n.key)} ${data('file',n.file)} ${data('line',n.line)}
    style="left:${x}%;width:${block}%;top:${y-50}px" title="${E(n.key)}">
    <span>${I('graph',14)}${active?'当前动作':item.direction<0?'先行动作':'后继动作'}</span><b>${E(name(n.key))}</b><small>${E(name(n.owner))}</small></button>`
 }
 const boxes=[box({peer:obj},center,mid,true)],links=[],markers=[]
 for(const [list,dir] of [[left,-1],[right,1]]){
  list.forEach((step,i)=>{
   const x=center+dir*(block+space),y=mid+(i-(list.length-1)/2)*130
   const source=(dir===1?[center+block,mid]:[x+block,y]),target=dir===1?[x,y]:[center,mid]
   links.push(`<path d="${route({source:[source[0]*10,source[1]],target:[target[0]*10,target[1]]})}"/>`)
   markers.push(`<span class="nx-arrow" style="left:${target[0]}%;top:${target[1]-5}px"></span>`)
   boxes.push(box(step,x,y))
  })
 }
 const refs=steps.slice(0,6).map(v=>location(v.origin)).join('')
 return `<div class="nx-gridpaper nx-flow-scroll"><div class="nx-flow-body" style="height:${height}px">
 <svg aria-hidden="true" viewBox="0 0 1000 ${height}" preserveAspectRatio="none">${links.join('')}</svg>${boxes.join('')}${markers.join('')}</div></div>
 <div class="nx-legend">先后关系原文 ${refs}</div>`
}
