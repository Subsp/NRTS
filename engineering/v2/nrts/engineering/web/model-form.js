import {E,$,button,I,openDialog,hint,row,opt,data,kindName,last} from './ui.js'
const terms={...kindName,'part def':'部件定义','port def':'端口定义',flow:'流',binding:'绑定',move:'移动对象',addConnection:'新增连接',addMember:'新增成员',rename:'重命名',delete:'删除对象',owner:'上级对象',ownedMembers:'直接成员',connections:'关联连接',specializations:'特化关系',types:'类型',usages:'使用位置',dependencies:'依赖关系'}
const label=x=>terms[x]||x
const input=id=>$('#'+id)?.value.trim()||''
const valid=n=>n.fqn&&n.declaredHere&&n.origin?.file
const combo=(id,items,value)=>`<select id="${id}" required>${items.map(([id,title])=>opt(id,title,value)).join('')}</select>`
const namebox=(txt='名称',value='')=>`<label>${E(txt)}<input id="top-name" maxlength="96" autocomplete="off" autofocus value="${E(value)}" placeholder="输入模型中的标识符"></label>`
export function editForm(op,d,by){
 const nodes=d.graph.nodes.filter(n=>valid(n)&&n.origin.file===d.file)
 const n=by.get(op.id||op.from||op.owner)
 const palette=d.graph.palette||{}
 const kinds=palette.members||[]
 const nodeTitle=n=>n.fqn||n.name
 const ownership=new Map()
 for(const x of nodes){
  for(const a of x.owners||[])if(a.fqn&&!byHas(a.fqn))ownership.set('P'+a.fqn,a.fqn)
 }
 function byHas(key){return nodes.some(z=>z.fqn===key)}
 for(const x of nodes)if(!['port','attribute'].includes(x.kind))ownership.set('N'+x.id,nodeTitle(x))
 if(!ownership.size)ownership.set('P','文件顶层')
 const dest=op.owner?'N'+op.owner:'P'+(n?.owners?.[0]?.fqn||'')
 const owner=`<label>所属对象${combo('top-owner',[...ownership],dest)}</label>`
 let html=''
 if(op.kind==='addMember'){
  if(!kinds.length)throw new Error('请切换到互连图或结构树新增成员。')
  html=owner+`<label>成员类型${combo('top-kind',kinds.map(k=>[k,label(k)]),op.memberKind||(kinds.includes('part')?'part':kinds[0]))}</label>`+namebox()+
  `<label>类型引用（可选）<input id="top-type" autocomplete="off" list="visible-types" placeholder="输入当前范围内可见的类型"><datalist id="visible-types">${nodes.filter(t=>t.kind.endsWith(' def')).map(t=>opt(last(t.fqn),t.fqn,'')).join('')}</datalist></label>`
 }else if(op.kind==='addConnection'){
  const types=palette.connections||[]
  if(!types.length)throw new Error('请切换到互连图建立连接。')
  const endpoints=nodes.filter(z=>['part','port','item','attribute','action','state','interface','reference'].includes(z.kind))
  if(n&&!endpoints.includes(n))endpoints.push(n)
  const choices=endpoints.sort((a,b)=>(b.kind==='port')-(a.kind==='port')).map(t=>[t.id,t.fqn+' · '+label(t.kind)])
  if(choices.length<2)throw new Error('当前文件中没有足够的端点。')
  html=`<label>起点${combo('top-from',choices,op.from)}</label><label>终点${combo('top-to',[['','选择另一端'],...choices],'')}</label>
   <label>关系${combo('top-kind',types.map(k=>[k,label(k)]),'connection')}</label>`+namebox('连接名称（可选）')
 }else{
  if(!n||!valid(n))throw new Error('请从定义文件选择一个可编辑的对象。')
  html=row('选中对象','<code class="break">'+E(n.fqn)+'</code>')
  if(op.kind==='rename')html+=namebox('新名称',last(n.fqn).replace(/^'|'$/g,''))+hint('将尝试同步更新引用该对象的语句，请在预演中核对变动范围。')
  if(op.kind==='move')html+=owner
  if(op.kind==='delete')html+=hint('只预演非级联删除。仍有外部引用时需先处理相关连接。','warn')
 }
 openDialog('拓扑编辑 · '+label(op.kind),`<div class="stack" id="model-command" ${data('op',op.kind)} ${data('id',op.id||'')}>${html}
 ${hint('预演会更新候选模型并运行检查，确认保存后才会新增方案版本。')}</div>`,
 button('close','取消')+button('top-preview','预演变更','eye','major'))
}
export function editRequest(){
 const {op:kind,id}=$('#model-command').dataset
 const v={kind},owner=input('top-owner')
 if(id)v.id=id
 if(owner.startsWith('N'))v.ownerId=owner.slice(1)
 if(owner.startsWith('P'))v.owner=owner.slice(1)
 if($('#top-kind'))v.memberKind=input('top-kind')
 if($('#top-name')){
  v.name=input('top-name')
  if(!v.name&&kind!=='addConnection')throw new Error('请填写对象名称。')
 }
 if(input('top-type'))v.type=input('top-type')
 if(kind==='addConnection'){
   v.fromId=input('top-from');v.toId=input('top-to')
   if(!v.toId||v.fromId===v.toId)throw new Error('请指定两个不同的端点。')
 }
 return v
}
export function relatedForm(x,byName){
 const groups=(x.groups||[]).filter(g=>g.elements?.length)
 openDialog('关联对象 · '+(x.element?.name||''),`<div class="stack">
 ${groups.length?groups.map(g=>`<section><h3>${E(label(g.kind)===g.kind?g.label:label(g.kind))}　${g.elements.length}</h3>
 ${g.elements.map(t=>{
   const n=byName.get(t.fqn),o=t.origin
   return `<div class="line top-relrow"><span class="mono break">${E(t.fqn||t.name)}</span>
   ${n?button('top-here','定位','pin','small',data('id',n.id)):o?.file?button('source','原文','source','small',data('file',o.file)+' '+data('line',o.range.start.line+1)):''}</div>`
 }).join('')}</section>`).join(''):hint('没有查到可直接定位的关联对象。')}
 </div>`,button('close','返回'),'large')
}

