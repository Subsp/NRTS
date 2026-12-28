'use strict';
// Navigation is always bound to a host-produced reference and to the current revision.
function linkPanel(container,e){
 const base=state.revision,card=dom('section',null,'linkPanel');
 const active=()=>card.isConnected&&selected===e.id&&base===state.revision;
 function action(parent,label,fn,cls='choice'){
  const b=dom('button',label,cls);
  b.onclick=async()=>{
   if(!active())return;
   b.disabled=true;
   try{await fn()}catch(err){if(active())parent.append(dom('p',err.message,'danger'))}
   finally{b.disabled=false}
  };
  parent.append(b);return b
 }
 function jump(parent,label,id){
  if(items.has(id))action(parent,label,()=>select(id))
 }
 function pages(offset,next,load){
  const nav=dom('div',null,'row');
  if(offset)action(nav,'上一页',()=>load(Math.max(0,offset-12)),'');
  if(next!=null)action(nav,'下一页',()=>load(next),'');
  card.append(nav)
 }
 async function citations(offset=0){
  card.replaceChildren(dom('p','正在复核资料版本与原文…'));
  const r=await api('project_references',{id:e.id,base,offset});
  if(!active()||r.revision!==base)return;
  card.replaceChildren(dom('strong','原工程引用 · '+r.total+' 条'));
  card.append(dom('p','定位到器件标注不代表已确定引脚或实物配接。','note'));
  for(const row of r.rows){
   const c=row.component,entry=dom('article',null,'sourceRecord');
   entry.append(dom('small',row.name||'未确认来源'));
   if(row.error)entry.append(dom('p','待查 · '+row.error,'danger'));
   else{
    entry.append(dom('p',row.location+' · '+(row.status==='located'?'已定位原文':'仅快照一致')));
    if(row.excerpt)entry.append(dom('blockquote',row.excerpt));
    if(c){
     entry.append(dom('strong',c.ref+' · '+(c.kind==='PCB'?'版图标注':'图页标注')),
      dom('p',c.chain.map(m=>m.name||m.kind).reverse().join(' › ')||'归属待查'),
      dom('small',c.archive+' · 原件第 '+c.rawLine+' 行'));
     if(row.target)action(entry,'定位版图器件',()=>boardController.open(row.target));
     else if(row.status==='located')for(const v of c.layouts)
      action(entry,'同板版图 · '+v.name+' · 行 '+v.line,()=>boardController.open(null,{doc:row.doc,sha:row.sha,member:v.member}));
    }
    const more=dom('details');
    more.append(dom('summary','资料快照'),dom('small',row.sha));entry.append(more)
   }
   card.append(entry)
  }
  pages(offset,r.next,citations)
 }
 async function memberships(offset=0){
  card.replaceChildren(dom('p','正在核对模型、焊盘和来源记录…'));
  const r=await api('model_memberships',{id:e.id,base,offset});
  if(!active()||r.revision!==base)return;
  card.replaceChildren(dom('strong',r.connected+' 条已建模归网 · '+r.unassigned+' 个未归网焊盘'));
  card.append(dom('p','板内设计 · 信号方向及实物适用性未知','note'));
  for(const row of r.rows){
   const entry=dom('article',null,'sourceRecord');
   const {part,pad,net,connection}=row;
   jump(entry,(part.label||'器件')+' · '+(part.scheduleModel||part.display?.model||'型号待查'),part.id);
   jump(entry,'焊盘 '+(pad.label||'未标号')+' · 原件第 '+pad.line+' 行',pad.id);
   if(net){
    jump(entry,'网络 '+(net.label||'未命名'),net.id);
    jump(entry,'核对归网依据',connection.id)
   }else entry.append(dom('small','当前模型无归网依据'));
   action(entry,'回查来源器件',()=>boardController.open({id:part.record,design:{doc:r.design.doc,sha:r.design.sha,member:r.design.member}}));
   card.append(entry)
  }
  pages(offset,r.next,memberships)
 }
 if(e.origin==='project'){
  card.append(dom('small','原工程标识　'+e.externalId+(e.dimension?' · '+e.dimension:'')));
  if(state.library?.inbox&&['part','port'].includes(e.kind))action(card,'核对引用资料',()=>citations());
 }else if(state.modelBoards?.some(b=>b.file===e.file)&&
    (['Component','Pad','Net','NativeDesignMember'].includes(e.layoutRole)||['port','connection'].includes(e.kind))){
  action(card,'核对模型归网',()=>memberships())
 }
 if(card.childElementCount)container.append(card)
}
