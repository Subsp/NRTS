'use strict';
// Nothing is written to the diary until the operator explicitly submits an assessment.
function initTrial(){
 const cases=[["A1","目录自动接管"],["A2","异构资料提取"],["A3","身份、版本与层次"],["A4","自动生成可编辑模型"],["B1","整机总览"],["B2","连续下钻与返回"],["B3","同对象跨维度切换"],["B4","复杂拓扑检索"],["C1","询问选中对象"],["C2","查询两个对象关系"],["C3","结论与原件互查"],["C4","未知问题自主补读"],["D1","端点局部追踪"],["D2","两端完整路径"],["D3","跨板跨层追踪"],["D4","关系语义区分"],["E1","自然语言增删改"],["E2","接口和拓扑改动"],["E3","参数、需求和约束修改"],["E4","差异、确认和撤销"],["F1","接口与参数兼容性"],["F2","按意图计算工况"],["F3","沿真实路径核验"],["F4","风险与意图偏差"],["G1","同一对象跨来源融合"],["G2","冲突调查与并存"],["G3","资料换版与局部更新"],["G4","失效传播与重新核验"],["H1","资料或语言生成行为"],["H2","编辑行为"],["H3","行为仿真与轨迹"],["H4","异常与不可达判断"],["I1","固化当前工程"],["I2","创建独立设计方案"],["I3","方案语义比较"],["I4","合并、恢复与撤销"],["J1","复杂自然语言目标"],["J2","多智能体协作"],["J3","进度、取消、恢复与改目标"],["J4","主动操作图面和提问"]];
 const modal=dom('dialog',null,'trialPanel');modal.setAttribute('aria-label','体验记录');
 document.body.append(modal);
 let entry=null,buttons=[],last=0,visible=false,session='',cfg=null,store='',boot=true;
 function tick(){
  const now=Date.now();
  if(entry&&visible)entry.visibleMs+=Math.max(0,now-last);
  last=now;visible=!document.hidden;
  if(entry)sessionStorage.setItem(store,JSON.stringify(entry))
 }
 document.addEventListener('visibilitychange',tick);
 window.addEventListener('pagehide',tick);
 document.addEventListener('click',e=>{
  if(!entry||modal.contains(e.target)||e.target.closest('.measureTrial'))return;
  entry.clicks++;tick()
 },true);
 function note(op,args){
  if(!entry)return;
  if(op==='ask'||op==='local_ask'||op==='control_work'&&args.action==='retarget')entry.turns++;
  if(op==='library_confirm'||op==='library_versions'&&['fork','publish','merge','recover'].includes(args.action))entry.approvals++;
  tick()
 }
 function btn(t,f,style){
  const b=dom('button',t,style);b.type='button';b.onclick=f;return b
 }
 function update(){
  for(const b of buttons)b.textContent=entry?'记录中 · '+entry.task:'体验记录'
 }
 function show(){
  if(!cfg)return;
  tick();
  const back=btn('返回',()=>modal.close());
  const heading=dom('div',null,'bar');
  heading.append(dom('h2','体验记录'),dom('span',null,'spacer'),back);
  const project=state.library.projects.find(e=>e.key===state.library.active);
  const label=dom('small',project.name+'　·　'+cfg.commit.slice(0,10));
  modal.replaceChildren(heading,label);
  const picker=dom('select');picker.setAttribute('aria-label','试用任务');
  for(const [id,name] of cases)picker.add(new Option(id+'　'+name,id));
  if(!entry){
   picker.value=$('atlas').open?'B4':$('mapDesk').open?'B1':
    ({plant:'F1',optics:'E4',sequence:'H1',edit:'E1',imager:'I1'})[cfg.project]||'C1';
   modal.append(dom('p','可选。仅统计当前窗口和工程的操作量。提交时保存本地记录，不收集问题、原文、截图或按键。'),
    picker,dom('p','切换到其他工程会暂停本次记录。随时可按 F8 查看。'),
    btn('开始记录',()=>{
     entry={task:picker.value,base:state.revision,start:Date.now(),visibleMs:0,clicks:0,turns:0,approvals:0,
      attempt:crypto.randomUUID().replaceAll('-','')};
     last=entry.start;tick();update();modal.close()
    },'primary'))
  }else{
   const duration=Math.max(entry.visibleMs,Date.now()-entry.start);
   const item=cases.find(([id])=>entry.task===id);
   modal.append(dom('h3',item.join('　')),dom('p',Math.round(entry.visibleMs/1000)+' 秒前台时间　'+entry.clicks+
    ' 次点击　'+entry.turns+' 次提问　'+entry.approvals+' 次提交确认'));
   const result=dom('select');
   result.setAttribute('aria-label','操作结论');
   for(const [v,t] of [['','选择本次体验'],['correct','结果正确且操作成本可接受'],['costly','结果正确，操作费力'],
                       ['incorrect','结果不符合预期'],['interrupted','未完成']])result.add(new Option(t,v));
   modal.append(result);
   function number(title){
    const field=dom('input');field.type='number';field.min='0';field.max='604800';field.step='1';
    field.placeholder='可留空';field.setAttribute('aria-label',title);
    const row=dom('label',title);row.append(field);modal.append(row);return field
   }
   const decisions=number('人工判断次数'),reading=number('阅读说明耗时（秒）'),manual=number('以往手工完成耗时（秒）');
   const status=dom('p'),actions=dom('div',null,'row'),value=f=>f.value===''?null:f.valueAsNumber;
   const point={visibleMs:entry.visibleMs,durationMs:duration};
   const save=btn('提交本地记录',async()=>{
    if(!result.value||[decisions,reading,manual].some(f=>!f.checkValidity())){
     status.textContent='请选择结论，补充项可留空或填非负整数。';return
    }
    save.disabled=discard.disabled=back.disabled=true;
    const {start,...data}=entry;
    try{
     await api('trial_record',{...data,...point,outcome:result.value,end:state.revision,
      decisions:value(decisions),reading:value(reading),manualSeconds:value(manual)});
     sessionStorage.removeItem(store);entry=null;update();
     modal.replaceChildren(heading,dom('p','已保存至本机体验记录目录。工程内容未改变。'))
    }catch(e){status.textContent='未保存　'+e.message}
    finally{save.disabled=discard.disabled=back.disabled=false}
   },'primary');
   const discard=btn('放弃这次记录',()=>{entry=null;sessionStorage.removeItem(store);update();modal.close()});
   actions.append(save,discard);modal.append(actions,status)
  }
  if(!modal.open)modal.showModal()
 }
 document.addEventListener('keydown',e=>{if(cfg&&e.key==='F8'){e.preventDefault();if(modal.open)modal.close();else show()}});
 async function ready(){
  if(!state?.trial||!boot)return;
  boot=false;cfg=state.trial;session=cfg.session;
  store='trial-'+session+'-'+cfg.project;
  try{entry=JSON.parse(sessionStorage.getItem(store))}catch(e){entry=null}
  tick();
  for(const base of [document.querySelector('footer'),document.querySelector('#mapDesk .atlasHead'),document.querySelector('#atlas .atlasHead')]){
   const b=btn('',show,'measureTrial');b.title='体验记录 · F8';base.append(b);buttons.push(b)
  }
  update();
  const key='opened-'+session+'-'+cfg.project;
  if(!sessionStorage.getItem(key)&&cfg.entry){
   sessionStorage.setItem(key,'1');
   if(cfg.entry.kind==='board')await boardController.open(null,cfg.entry.design);
   else if(cfg.entry.kind==='map')await overview.open()
  }
 }
 return {note,ready}
}
