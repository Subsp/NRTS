import {S,E,button,badge,opt,data,I,last,fmt,writable,kindName} from './ui.js'
import {buildIndex,isPort,isRequirement,isAction} from './relation-index.js'

const context=()=>buildIndex(S.doc)
const memory={}
function clearStation(){for(const k of Object.keys(memory))delete memory[k]}
function state(){
 const id=JSON.stringify([S.p,S.b,S.r])
 if(memory.key!==id){
  const prev=memory.p===S.p?memory.selection:null
  clearStation()
  Object.assign(memory,{p:S.p,key:id,selection:{...prev},pairs:{},requirements:{},activities:{},issues:{},mode:'all'})
 }
 return memory
}
const name=k=>last(k)||'未命名'
const location=o=>o?.file?button('source',o.file.split('/').pop()+(o.line?' · '+o.line+' 行':''),'source','link nx-origin',data('file',o.file)+' '+data('line',o.line||0)+' title="'+E(o.file)+'"'):''
const bar=(name,body='',mark='')=>`<div class="nx-bar"><h3>${E(name)}</h3>${mark}<span class="grow"></span>${body}</div>`
const pathText=k=>`<span class="nx-fqn" title="${E(k)}">${E(k)}</span>`
const typeOf=o=>kindName[o?.kind]||({requirement_def:'需求定义',ActionDefinition:'动作定义',PerformActionUsage:'执行动作',ReferenceUsage:'引用',VerificationCaseDefinition:'验证用例定义',verification:'验证用例',TransitionUsage:'状态迁移',SuccessionAsUsage:'先后关系',flow:'流动',binding:'绑定',dependency:'依赖',AllocationUsage:'分配',ItemUsage:'数据项',StateDefinition:'状态定义',state:'状态',analysis:'分析',CalculationDefinition:'计算定义',ItemDefinition:'对象定义',part_def:'部件定义'})[o?.kind]||o?.kind||'对象'
const resultBadge=rule=>rule.status==='holds'?badge('通过','ok'):rule.status==='fails'?badge('未通过','bad'):badge('未决','gold')
const pageBtn=(page,label,icon,cls='small')=>button('page',label,icon,cls,data('page',page))
const canChange=key=>writable()&&(S.me.role==='admin'||S.me.areas.some(k=>k==='*'||key===k||key.startsWith(k+'::')))
const topLink=(obj,label='拓扑定位',view='#interconnection')=>obj?.file?button('nx-locate',label,'graph','small',data('file',obj.file)+' '+data('view',view)+' '+data('key',obj.key)):''
const pairLink=(left,right='',wire='',label='双对象关系',cls='small')=>button('nx-pair',label,'branches',cls,
 data('left',left)+' '+data('right',right)+' '+data('wire',wire))
const ruleLink=(id,label,cls='link')=>button('nx-rule',label,'shield',cls,data('rule',id))
function inspectLinks(obj,showRules=true){
 if(!obj||!S.doc)return ''
 const model=context(),key=obj.key,owner=isPort(obj)?obj.owner:key
 const ownWire=model.wireByKey.get(key)
 const wire=ownWire&&ownWire.a.owner!==ownWire.b.owner?ownWire:isPort(obj)?(model.uses.get(key)||[]).find(v=>v.a.owner!==v.b.owner):null
 let out=''
 if(wire){
  const reverse=!ownWire&&wire.b.key===key
  out+=pairLink((reverse?wire.b:wire.a).owner,(reverse?wire.a:wire.b).owner,wire.rel.key)
 }else if(model.connected.has(owner))out+=pairLink(owner)
 if(showRules&&model.inRules.has(key)){
  const items=model.inRules.get(key)
  out+=ruleLink((items.find(x=>x.rule.status!=='holds')||items[0]).id,'检查参数 · '+items.length,'small')
 }
 if(isRequirement(obj)||isAction(obj))out+=button('nx-object',isRequirement(obj)?'需求追溯':'动作关系','graph','small',data('key',key))
 if(model.requirements.length&&!isRequirement(obj)&&!isAction(obj)&&(model.neighbors.get(key)?.length||model.touches.get(key)?.length))
  out+=button('nx-related','反向追溯','review','small',data('key',key))
 return out
}
function searchBox(area,placeholder,value=''){
 return `<label class="nx-search">${I('search',15)}<input type="search" data-nx-search="${area}" maxlength="180" aria-label="${E(placeholder)}" placeholder="${E(placeholder)}" value="${E(value)}"></label>`
}
function pageSlice(items,st,n=12){
 const count=items.length,pages=Math.max(1,Math.ceil(count/n))
 st.page=Math.min(Math.max(st.page||0,0),pages-1)
 const offset=st.page*n
 return {offset,items:items.slice(offset,offset+n),pager:count<=n?'':`<div class="nx-pager">
  <span>${fmt(offset+1)}–${fmt(Math.min(offset+n,count))} / ${fmt(count)}</span>
  ${button('nx-turn','上一页','','small',data('step',-1)+(offset?'':' disabled'))}
  ${button('nx-turn','下一页','','small',data('step',1)+(st.page+1<pages?'':' disabled'))}</div>`}
}
const match=(q,...items)=>!q||items.filter(Boolean).join(' ').toLowerCase().includes(q.trim().toLowerCase())
function scopePicker(key,items,current,aria){
 return `<label class="nx-picker">${E(aria)}<select data-nx-picker="${key}" aria-label="${E(aria)}">${items.map(o=>opt(o.key,o.label,current)).join('')}</select></label>`
}

export {context,state,clearStation,name,bar,location,pathText,typeOf,resultBadge,pageBtn,canChange,topLink,pairLink,ruleLink,inspectLinks,searchBox,pageSlice,match,scopePicker}
