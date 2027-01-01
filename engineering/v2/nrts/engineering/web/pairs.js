import {S,E,$,api,I,button,badge,opt,data,row,fmt,empty,hint,can,current,writable} from './ui.js'
import {context,state,name,bar,location,pathText,typeOf,resultBadge,pageBtn,topLink,ruleLink,searchBox,pageSlice,match,scopePicker} from './station.js'
import {pairOf,identifier,objectPath,replaceable,reviseLine} from './relation-index.js'
import {readableKey,symbolFor} from './interconnect.js'
import {linkHorizontal} from './diagram-vendor.js'
import {proposedName} from './inline-check.js'

const curve=linkHorizontal().source(d=>[0,d]).target(d=>[320,d])
const sameKey=(w,key)=>w.rel.key===key
const activeWire=(pair,st)=>pair.rows.find(w=>sameKey(w,st.wire))
const isBound=()=>!!S.doc.revision.summary.board||Object.hasOwn(S.doc.revision.files||{},'register-index.json')
function selectPair(left,right='',wire=''){
 const st=state(),model=context(),pair=pairOf(model,left,right)
 st.selection.left=pair.left;st.selection.right=pair.right
 st.selection.wire=wire
 st.pairs={page:Math.max(0,Math.floor(pair.rows.findIndex(w=>sameKey(w,wire))/12))}
}
function pairPicker(slot,chosen,other){
 const model=context(),isRight=slot==='right'
 const options=model.choices.filter(k=>!isRight||k!==other)
 const size=k=>model.connected.get(other)?.get(k)?.length||0
 if(isRight)options.sort((a,b)=>size(b)-size(a))
 const tallies=new Map()
 for(const k of options)tallies.set(name(k),(tallies.get(name(k))||0)+1)
 return scopePicker(slot,options.map(k=>{
  const label=tallies.get(name(k))>1?k:name(k)
  return {key:k,label:label+(isRight?'　· '+size(k)+' 条直连':'')}
 }),chosen,isRight?'对象 B':'对象 A')
}
function terminal(end,side,model){
 const typed=(model.neighbors.get(end.key)||[]).filter(d=>d.basis==='typing'&&d.target===end.key)
 const type=typed.length===1?name(typed[0].source):typeOf(end.leaf)
 return `<span class="nx-end ${side}" title="${E(end.path.join(' / '))}"><b>${E(end.caption)}</b><small>${E(type)}</small></span>`
}
function wireRow(w,picked,model,draft){
 const {rel,left,right,reversed}=w
 const direction=rel.directed?(reversed?'←':'→'):''
 const title=rel.name||typeOf(rel)
 const target=draft&&picked?draft:null
 return `<button type="button" class="nx-wire${target?' has-draft':''}${picked?' is-on':''}" aria-pressed="${picked}" data-do="nx-wire" ${data('key',rel.key)}>
 ${terminal(left,'a',model)}
 <span class="nx-link" title="${E(rel.key)}">
 <svg viewBox="0 0 320 34" preserveAspectRatio="none" aria-hidden="true"><path d="${curve(17)}"/></svg>
 <span>${E(target?'拟改接':title)}${direction?'　'+direction:''}</span></span>
 ${terminal(target?{path:[target.owner,target.key],caption:target.name,key:target.key,leaf:target}:right,'b',model)}
 ${target?`<span class="ws-removed"><svg viewBox="0 0 300 40" preserveAspectRatio="none"><path d="M65 0 V20H300"/></svg><s>原连接</s></span><span class="ws-old"><s>${E(right.caption)}</s> 待移除</span>`:''}</button>`
}
function relatedRules(left,right){
 const model=context(),items=(model.inRules.get(left)||[]).filter(v=>v.owners.includes(right))
 if(!items.length)return ''
 return `<section class="nx-section">${bar('两侧对象共用的工程判据',pageBtn('issues','查看全部','shield','link'),badge(items.length))}
 <div class="nx-shortlist">${items.map(v=>`<div>${ruleLink(v.id,v.rule.label)}<code>${E(v.rule.left)} ${E(v.rule.op)} ${E(v.rule.right)}</code>${resultBadge(v.rule)}</div>`).join('')}</div></section>`
}
const canRewire=()=>can('edit')&&(S.me.role==='admin'||S.me.areas.includes('*'))&&(writable()||can('branch'))
const shownOwner=key=>readableKey(key)
function changeEditor(w){
 const st=state().pairs,model=context()
 if(isBound())return hint('配对原件须从板级接线或登记表修改。')+
  (S.doc.revision.summary.board?button('board-line','定位本线归网记录','board','major',data('line',w.rel.line)+' '+data('file',w.rel.file)):pageBtn('tables','工程表格','files'))
 if(!replaceable(model,w))return hint('当前声明无法按单行具名连接定位。可查看原文或进入拓扑编辑。')
 if(!canRewire())return hint(can('branch')?'改接涉及模型原文，需要全部区域的编辑权限。':'当前版本只读。')
 const all=(model.ports.get(w.right.owner)||[]).filter(p=>p.key!==w.right.key&&identifier(p.name))
 const ports=all.filter(p=>!model.uses.has(p.key))
 if(!ports.length)return hint('这一端没有空闲端口。可对调两侧查看另一端。')
 const typeName=p=>(model.neighbors.get(p.key)||[]).filter(d=>d.basis==='typing'&&d.target===p.key).map(d=>name(d.source)).join(' / ')
 const target=ports.find(p=>p.key===st.port),fork=!writable()
 const options=ports.length<=6?`<div class="ws-free-ports" role="group" aria-label="可选端口">${ports.map(p=>`<button data-do="nx-target" ${data('key',p.key)} aria-pressed="${target===p}" title="${E(p.key)}">
 <b>${E(p.name)}</b><small>${E(typeName(p))}</small></button>`).join('')}</div>`:
 `<select id="nx-port" data-nx-picker="port" aria-label="可选端口">${opt('','选择空闲端口',target?.key||'')}
 ${ports.map(p=>opt(p.key,[p.name,typeName(p)].filter(Boolean).join(' · '),target?.key)).join('')}</select>`
 const plan=fork&&target?proposedName(shownOwner(w.right.owner)+' · '+w.right.caption+' 改接 '+target.name):''
 return `<div class="ws-free-label">可选端口 · ${E(shownOwner(w.right.owner))}</div>${options}
 ${target?`<div class="nx-delta"><span>−　${E(shownOwner(w.right.owner)+'.'+w.right.caption)}</span><span>＋　${E(shownOwner(target.owner)+'.'+target.name)}</span></div>
 ${fork?`<label>新方案名称<input id="nx-port-branch" value="${E(plan)}" maxlength="50"></label>`:''}
 <p>只改这一处模型连接。方向和器件能力需单独核对。${fork?'预览会建立方案。':''}</p>`:
 `<p>仅列出尚未连接的端口。要改另一端，请对调两侧。</p>`}
 <div class="nx-buttons">${target?button('nx-cancel','取消','','small'):''}${button('nx-preview',fork?'新建方案并预览':'预览改接','review','major',target?'':'disabled')}</div>`
}
function indirect(steps,model){
 const point=key=>`<div class="ws-hop-node" title="${E(key)}">${I(symbolFor(key),16)}<b>${E(readableKey(key))}</b><span>${E(name(key))}</span>${topLink(model.objects.get(key),'定位')}</div>`
 return `<div class="ws-hops"><h3>两端没有直接连接</h3><p>沿已声明的关系，可以经过以下对象。选择一段查看两侧接口。</p>
 ${point(steps[0].from)}
 ${steps.map(({from,to,rows})=>{
  const {left,right,rel}=rows[0]
  const mark=rows.length>1?rows.length+' 条关系':rel.name||typeOf(rel)
  return `<div class="ws-hop-edge">${button('nx-pair',left.caption+'　·　'+mark+'　·　'+right.caption,'cable','small',data('left',from)+' '+data('right',to)+' '+data('wire',rel.key))}</div>${point(to)}`
 }).join('')}</div>`
}
function pairInspector(w,steps){
 if(steps.length)return `<aside class="nx-section nx-side nx-pair-side">${bar('间接关系','',badge(steps.length+' 段'))}
 <section><h3>经过 ${steps.length-1} 个中间对象</h3><p>图中展示一条连接段数最少的路径。每段由当前版本的连接、接口、流或绑定提供依据。</p>
 <p>同一对象的两个端口之间能否传递信号、信号方向及物理通路仍需单独核对。</p>
 ${pageBtn('topology','查看多对象拓扑','graph')}</section>
 <section><h3>声明位置</h3>${steps.map(({rows})=>`<div class="nx-buttons"><b>${E(rows[0].rel.name||typeOf(rows[0].rel))}</b>${location(rows[0].rel)}</div>`).join('')}</section></aside>`

 if(!w)return `<aside class="nx-section nx-side">${bar('连接详情')}${empty('未选中连接','从左侧画布选中一条连接。','','graph')}</aside>`
 const {rel,left,right}=w
 return `<aside class="nx-section nx-side nx-pair-side">${bar('连接详情','',badge(typeOf(rel)))}
 <section><h2 title="${E(rel.key)}">${E(rel.name||name(rel.key))}</h2>
 ${row('方向',rel.directed?(w.reversed?'B → A':'A → B'):'未声明方向')}${row('声明',location(rel))}</section>
 <section class="ws-terminal"><h3>${isBound()?'配对原件':'替换终点'}</h3>
 ${row('起点',E(shownOwner(left.owner)+'.'+left.caption))}${row('原终点',E(shownOwner(right.owner)+'.'+right.caption))}
 ${changeEditor(w)}</section>
 <details class="ws-end-sources"><summary>端口声明与来源</summary>
 ${[left,right].map((e,i)=>`<section><div class="nx-kicker">${i?'B':'A'}　${E(name(e.owner))}</div>
 <strong>${E(e.caption)}</strong>${pathText(e.key)}
 <div class="nx-buttons">${location(e.leaf)}${topLink(e.leaf,'定位')}</div></section>`).join('')}</details>
 </aside>`
}
function pairContent(){
 const model=context(),st=state().pairs,sel=state().selection
 const pair=pairOf(model,sel.left,sel.right),{left,right,rows}=pair
 const header=''
 if(!left||!right)return header+`<section class="nx-section">${empty('缺少可对照的对象','本版需要两个可定位的模型对象。可在拓扑图查看已有结构和未解析关系。',pageBtn('topology','打开拓扑','graph'),'branches')}</section>`
 const remapped=(sel.left&&sel.left!==left)||(sel.right&&sel.right!==right)||(sel.wire&&!rows.some(w=>sameKey(w,sel.wire)))
 Object.assign(sel,{left,right})
 const visible=rows.filter(w=>match(st.q,w.left.caption,w.right.caption,w.rel.key,w.rel.name))
 const slice=pageSlice(visible,st),picked=slice.items.find(w=>sameKey(w,sel.wire))||slice.items[0]
 if(picked&&sel.wire!==picked.rel.key){sel.wire=picked.rel.key;st.port=''}
 st.wire=picked?.rel.key
 const steps=rows.length?[]:objectPath(model,left,right)
 const draft=picked&&st.port&&model.objects.get(st.port)
 const delta=draft?`<section class="nx-section ws-delta">${bar('待保存差异',location(picked.rel),badge('尚未写入','gold'))}
 <table><thead><tr><th>变更</th><th>起点端口</th><th>终点端口</th><th>连接声明</th></tr></thead>
 <tbody>${[picked.right.caption,draft.name].map((end,i)=>`<tr><td>${badge(i?'＋ 新增':'− 移除',i?'ok':'bad')}</td><td>${E(name(left)+'.'+picked.left.caption)}</td><td>${E(name(right)+'.'+end)}</td><td>${E(name(picked.rel.key))}</td></tr>`).join('')}</tbody></table>
 <p>只替换这一条连接的终点，其余 ${rows.length-1} 条直接连接保留。</p></section>`:''
 const canvas=`<section class="nx-section nx-pair">
 ${bar('端口对照',steps.length?'':searchBox('pairs','查找端口或连接',st.q),badge(steps.length?'经中间对象关联':visible.length+' / '+rows.length+' 条'))}
 <div class="nx-gridpaper" style="--ws-count:${Math.max(1,slice.items.length)};--ws-delta:${draft?37:0}px">
 ${steps.length?indirect(steps,model):`<div class="nx-pair-head">${[left,right].map((k,i)=>`<div title="${E(k)}">${I(symbolFor(k),17)}<b>${E(readableKey(k))}</b><small>${E(name(k))}</small></div>`).join('<span>连接声明</span>')}</div>
 ${slice.items.length?slice.items.map(w=>wireRow(w,w===picked,model,draft)).join(''):empty(rows.length?'未找到匹配连接':'未找到可追溯的对象路径',rows.length?'请更换搜索词。':'当前模型中没有找到由已解析的连接、接口、流和绑定构成的路径。请核对设计声明或未解析端点。',pageBtn('topology','查看多对象拓扑','graph'),'graph')}`}
 </div>${slice.pager}
 <div class="nx-legend">${steps.length?'按对象追溯 · 每段单独核对端口与方向':`<span class="nx-mark"></span>选中连接<span class="nx-mark neutral"></span>其他连接<span class="grow"></span>箭头仅表示模型声明的方向`}</div>
 </section>`
 return header+(remapped?hint('之前选择的对象或连接未在本版找到。请重新确认两侧对象。','warn'):'')+`<div class="nx-tools">${pairPicker('left',left,right)}
 ${button('nx-swap','对调','branches','small')}${pairPicker('right',right,left)}
 <div class="grow"></div>${topLink(model.objects.get(left),'定位 A')}${topLink(model.objects.get(right),'定位 B')}</div>
 <div class="nx-work ws-pairs"><div class="nx-stack">${canvas}${delta}${relatedRules(left,right)}${model.missing.length||S.doc.index.unresolved?.length?hint('本版含未解析关系。可在“问题定位”中核对来源。','warn'):''}</div>${pairInspector(picked,steps)}</div>`
}
function pairActions({go,draw,preview,opened}){
 return {
  'nx-pair':({left,right,wire})=>{selectPair(left,right,wire);return go('pairs')},
  'nx-swap':()=>{const {left,right,wire}=state().selection;selectPair(right,left,wire);draw()},
  'nx-wire':({key})=>{state().selection.wire=key;state().pairs.port='';draw();[...document.querySelectorAll('.nx-wire')].find(v=>v.dataset.key===key)?.focus({preventScroll:true})},
  'nx-target':({key})=>{
    const st=state().pairs
    st.port=st.port===key?'':key
    draw()
    Array.from(document.querySelectorAll('.ws-free-ports button')).find(b=>b.dataset.key===key)?.focus({preventScroll:true})
  },
  'nx-cancel':()=>{state().pairs.port='';draw()},
  'nx-preview':async()=>{
   const model=context(),{selection:s,pairs:st}=state()
   const w=activeWire(pairOf(model,s.left,s.right),st)
   if(!w||isBound()||!canRewire()||!st.port||$('#nx-port')&&$('#nx-port').value!==st.port)throw new Error('连接选择已失效，请重新定位。')
   const source=await api('source',{...current(),name:w.rel.file})
   const changes=reviseLine(model,w,st.port,source)
   if(!writable()){
    const name=$('#nx-port-branch')?.value.trim()
    if(!name)throw new Error('请为新方案填写名称。')
    const before=current(),y=await api('fork',{...before,name})
    if(y.project!==before.p||y.revision!==before.r)throw new Error('工程版本已变化，请重新定位。')
    await opened(y,'pairs',{pairRestore:{...st}})
   }
   if(!writable()||!canRewire()||S.doc.revision.files[source.name]?.sha!==source.sha)throw new Error('权限或模型已变化，请重新选择。')
   await preview('source',changes,{kind:'endpoint',title:shownOwner(w.left.owner)+'.'+w.left.caption,from:shownOwner(w.right.owner)+'.'+w.right.caption,to:shownOwner(w.right.owner)+'.'+name(st.port),wire:w.rel.key})
  }
 }
}

export {pairContent,pairActions,selectPair}
