'use strict';
// Only handles and identifiers leave the page. Native text and the inverse come from the host.
function initWiring(){
 const dlg=$('wireReview'),body=$('wireBody'),close=dom('button','取消');
 close.id='wireCancel';
 let epoch=0,busy=false;
 const messages={
  'wire.name':'连接名请用英文字母、数字或下划线，不能以数字开头。',
  'wire.type':'需要有唯一明确类型的端口。',
  'wire.port':'请选择两个直接声明的模型端口。',
  'wire.owner':'仅支持简单名称的部件与直接端口。',
  'wire.scope':'目前仅支持文件中唯一顶层包下两个不同部件的端口。',
  'sysml.invalid':'原生编译未通过，请检查连接名、端口和声明位置。',
  'wire.direction':'两个端口声明的方向相同，请核对。',
  'wire.incompatible':'端口类型不同，未建立连接。',
  'wire.duplicate':'这对端口已有结构连接或接口。',
  'wire.multiple':'端点涉及多个实例，需先明确单个实例。',
  'wire.collision':'该名称在当前包内已使用。',
  'wire.evidence':'修改会使已有证据需要复核，已停止保存。',
  'wire.undo':'仅可撤销最新修订中由工作台新增的那条连接。',
  'wire.generated':'不可直接修改已有资料生成的模型文件。',
  'wire.syntax':'无法唯一确定包的结束位置。',
  'wire.file':'此文件未获连线授权。',
  'wire.proposal':'提案不属于当前会话或已过期。',
  'native.locked':'该模型文件已锁定。',
  'edit.conflict':'工程已更新，需重新选择端点并预览。',
  'library.expired':'预览已失效，请重新核对。',
  'constraint.violated':'模型约束违反，无法保存。'
 };
 function enabled(e){
  return !!(state?.library?.draft&&state.library.wiring?.includes(e?.file)&&
   e.kind==='port'&&!e.projectionOnly&&items.get(e.owner)?.kind==='part')
 }
 function latest(){
  const h=state?.history?.[0];
  if(!state?.library?.wiring?.length||h?.actor!=='workbench-wiring'||!h.reason.startsWith('Connect ports ')||
    h.changed.length!==1)return null;
  const edge=items.get(h.changed[0]);
  return edge?.kind==='connection'&&state.library.wiring.includes(edge.file)?edge:null
 }
 function undoButton(edge){
  const b=dom('button','预览撤销连线','drill');
  b.onclick=()=>review({kind:'undo_wire',edge:edge.id},edge.left,edge.right,edge.name);
  return b
 }
 function controls(el,e){
  if(latest()?.id===e.id)el.append(undoButton(e));
  if(!enabled(e))return;
  const b=dom('button',startPort===e.id?'取消连接起点':startPort?'连接到此端口':'设为连接起点','drill');
  b.onclick=()=>{
   if(!startPort||startPort===e.id){
    startPort=startPort?null:e.id;
    status(startPort?'已选 '+e.path+' · 请选择另一部件的端口':'已取消连接起点');
    graph();select(e.id,false)
   }else review({kind:'connect'},startPort,e.id,'')
  };
  if(startPort)el.append(dom('p','起点　'+items.get(startPort).path));
  el.append(b);
  if(!startPort)compare(el,e)
 }
 function compare(el,e){
  const box=dom('details',null,'portOptions'),name=dom('input'),go=dom('button','比较端口','drill');
  const base=state.revision,list=dom('div');
  let sequence=0;
  name.maxLength=80;name.placeholder='输入拟用连接名';name.setAttribute('aria-label','拟用连接名');
  box.append(dom('summary','比较同文件端口'),name,go,list);el.append(box);
  name.oninput=()=>{sequence++;list.replaceChildren()};
  name.onkeydown=ev=>{if(ev.key==='Enter'&&!ev.isComposing)go.click()};
  go.onclick=()=>show(0);
  async function show(offset){
   const label=name.value.trim(),n=++sequence;
   if(!label){list.textContent='请输入拟用连接名，以核对重名。';name.focus();return}
   list.textContent='正在核对模型端口…';
   const current=()=>box.isConnected&&state.revision===base&&sequence===n;
   try{
    const r=await api('port_options',{id:e.id,base,name:label,offset});
    if(!current()||r.revision!==base||r.selected.id!==e.id||r.name!==label)return;
    list.replaceChildren(dom('p','共 '+r.total+' 个其他直接端口 · 仅做结构预检，未编译或确认实物适用性。'));
    for(const p of r.ports){
     const row=dom('button',null,'choice');
     row.dataset.peer=p.id;row.disabled=!!p.blocker;
     row.append(dom('strong',p.path),dom('small',p.declaredType||'类型未知'),
      dom('span',p.blocker?(messages[p.blocker]||'暂不能连接')+' '+p.blocker:'可进入预览'));
     if(!p.blocker)row.onclick=()=>{if(current())review({kind:'connect'},e.id,p.id,label)};
     list.append(row)
    }
    const move=(text,start)=>{const b=dom('button',text);b.onclick=()=>show(start);list.append(b)};
    if(offset)move('上一页',Math.max(0,offset-8));
    if(r.next!==null)move('下一页',r.next)
   }catch(err){if(current())list.textContent=messages[err.message.split(' ')[0]]||err.message}
  }
 }
 function ports(g,portList,cx,cy,hit){
  const list=portList.filter(enabled);
  for(const [i,p] of list.slice(0,3).entries()){
   const y=cy+76+i*28,active=startPort===p.id||selected===p.id;
   const b=svg(g,'g',{class:'wirePort',role:'button',tabindex:0,'data-port':p.id,
    'aria-label':'模型端口 '+p.path,transform:'translate('+(cx-111)+' '+y+')'});
   svg(b,'title',{},p.path);
   svg(b,'rect',{width:222,height:25,rx:5,fill:active?'#473d24':'#242e33',stroke:active?'#f3c642':'#607780'});
   svg(b,'rect',{x:8,y:7,width:10,height:10,rx:2,fill:active?'#f3c642':'#c5d4dc'});
   const label=(startPort===p.id?'起点 · ':'')+p.name;
   svg(b,'text',{x:25,y:17,'font-size':14,style:'fill:#eaf0ef'},label.length>22?label.slice(0,21)+'…':label);
   portEvents(b,p.id);hit(b,p.id)
  }
 }
 function proposal(el,q,channel){
  const c=q.reply.connection;
  if(!q.current||!c||!enabled(items.get(c.left))||!enabled(items.get(c.right)))return;
  const b=dom('button','预览智能体连线提案','drill');
  b.onclick=()=>{
   if($('atlas').open)$('atlas').close();
   review({kind:'proposal',channel,task:q.task},c.left,c.right,c.name)
  };
  el.append(b)
 }
 function review(job,left,right,label){
  const manual=job.kind==='connect',undo=job.kind==='undo_wire',base=state.revision;
  const ends=[items.get(left),items.get(right)];
  if(!ends.every(enabled)||dlg.open)return;
  const id=++epoch,active=()=>dlg.open&&epoch===id&&base===state.revision;
  const title=dom('h2',undo?'撤销模型连线':manual?'新增模型连线':'智能体连线提案');
  const plot=document.createElementNS('http://www.w3.org/2000/svg','svg');
  plot.setAttribute('viewBox','0 0 620 118');
  plot.setAttribute('aria-label','端口连线预览');
  const path=svg(plot,'path',{d:'M194 60H426',stroke:undo?'#f8987c':'#73dcd0','stroke-width':3,'stroke-dasharray':'6 4'});
  const legend=svg(plot,'text',{x:310,y:45,'text-anchor':'middle','font-size':15},undo?'移除':'候选');
  for(const [i,e] of ends.entries()){
   const x=i?426:10;
   svg(plot,'rect',{x,y:18,width:184,height:82,rx:6,fill:'#22282c',stroke:'#92a3a6'});
   for(const [j,text] of [items.get(e.owner).name,e.name].entries())
    svg(plot,'text',{x:x+92,y:49+j*29,'text-anchor':'middle','font-size':16,style:'fill:'+(j?'#f3c642':'#eaf0ef')},
     text.length>17?text.slice(0,16)+'…':text);
   svg(plot,'rect',{x:(i?426:194)-5,y:55,width:10,height:10,rx:2,fill:'#f3c642'})
  }
  const name=dom('input'),note=dom('p','结构连接 · 不声明流向，实物适用性未知。');
  name.placeholder='输入连接名称';name.maxLength=80;name.setAttribute('aria-label','模型连接名称');
  name.value=label;name.readOnly=!manual;
  const result=dom('div'),msg=dom('p'),go=dom('button','编译并预览','primary');
  const buttons=dom('div',null,'row');buttons.append(close,go);
  msg.setAttribute('role','status');
  body.replaceChildren(title,plot,dom('small',ends.map(e=>e.path).join('　/　')),note,name,result,msg,buttons);
  dlg.showModal();
  let ticket=null;
  function reset(){
   ticket=null;result.replaceChildren();msg.textContent='';go.textContent='编译并预览';
   path.setAttribute('stroke-dasharray','6 4');legend.textContent=undo?'移除':'候选'
  }
  name.oninput=reset;
  name.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing&&!ticket)go.click()};
  go.onclick=async()=>{
   if(!active()||busy)return;
   if(!ticket&&manual&&!name.value.trim()){msg.textContent='请输入连接名称。';name.focus();return}
   const saving=!!ticket;
   busy=true;go.disabled=true;name.disabled=true;close.disabled=saving;
   msg.textContent=saving?'正在重新核对并写入…':'正在编译原生模型…';
   let saved;
   try{
    if(!saving){
     const args=manual?{...job,connection:{left,right,name:name.value.trim()}}:job;
     const r=await api('library_preview',{base,...args});
     if(!active())return;
     if(r.revision!==base||r.connection.left!==left||r.connection.right!==right||r.connection.name!==name.value.trim())
      throw Error('edit.conflict');
     const diff=dom('pre',r.diff);
     const v=({unruled:'未声明可执行规则',evaluated:'已执行模型规则',undecided:'有规则尚无法判定'})[r.verification]||r.verification;
     result.append(dom('p',r.file+' · '+r.type+' · '+v+' · 待查 '+r.issues+' 项'),diff);
     msg.textContent='修订 '+base+' 已通过结构核对，尚未写入。';
     legend.textContent=undo?'确认后移除':'确认后新增';path.removeAttribute('stroke-dasharray');
     ticket=r.ticket;go.textContent=undo?'确认撤销':'确认连线';
     go.scrollIntoView({block:'nearest'})
    }else{
     saved=await api('library_confirm',{ticket});
     if(!saved.saved||saved.revision!==base+1)throw Error('edit.conflict');
     dlg.close();startPort=null;tab='detail';$('search').value='';showLinks=true;
     $('links').setAttribute('aria-pressed','true');
     await reload();
     if(state.revision===saved.revision){
      await select(undo?left:saved.edge);
      status('修订 '+saved.revision+(undo?' · 已撤销，历史保留':' · 已保存原生结构连线'))
     }else status('保存后工作区已有更新，请查看活动记录。')
    }
   }catch(e){
    if(saved?.saved)status('草稿已保存，请刷新工作台核对。',true);
    else if(active()){reset();msg.textContent=(messages[e.message.split(' ')[0]]||'核对未通过，请检查。')+'　'+e.message}
   }finally{if(epoch===id){busy=false;go.disabled=false;name.disabled=false;close.disabled=false}}
  };
  if(manual)name.focus();else go.click()
 }
 function dismiss(){
  if(close.disabled)return;
  epoch++;busy=false;dlg.close()
 }
 close.onclick=dismiss;
 dlg.oncancel=e=>{e.preventDefault();dismiss()};
 return {controls,latest,undoButton,ports,proposal,
  get busy(){return busy},
  stale(){if(dlg.open&&!close.disabled){dismiss();status('修订已变化，请重新选择端点。',true)}}}
}
