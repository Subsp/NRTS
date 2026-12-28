'use strict';
function assistantPanel({form,info,channel,storageKey,base,input,warning,source,refresh,restore,valid}){
 if(!state.assistant)return null;
 const mode=dom('select'),options=dom('details',null,'agentOptions');
 const choices=[['local','本地工程助手'],['external','外部接单']];
 if(state.assistant.model&&!source)choices.splice(1,0,['model','模型辅助 · 合成试验']);
 if(state.assistant.team&&!source)choices.splice(2,0,['team','并行提案 · 合成试验']);
 mode.setAttribute('aria-label','调查方式');
 for(const [k,t] of choices)mode.add(new Option(t,k));
 mode.value='local';
 const explain=()=>{
  info.textContent=mode.value==='external'?'仅入队，需单独启动外部调查员。':
    mode.value==='team'?'用分号分隔两至三条独立操作。向模型发送测试问题和合成摘要，多角色并行并独立复查。':
    mode.value==='model'?'向指定模型发送测试问题和合成工程摘要。确认前不写入。':
     '本地指令与工程工具 · 不调用云端模型。修改须预览确认。'
 };
 mode.onchange=explain;explain();
 input.placeholder=source?'询问器件型号，或问“与 U2 有哪些共同网络”':'调查采集链瓶颈、追踪两端路径，或提出草稿修改…';
 const send=dom('button','接续会话'),code=dom('input');
 code.type='password';code.autocomplete='off';code.placeholder='在此粘贴保存的接续码';code.setAttribute('aria-label','会话接续码');
 options.append(dom('summary','会话接续'),dom('small','仅在这台电脑的同一工程有效。持码者可查看此会话，请勿分享。'),
   dom('code',channel),code,send);
 send.onclick=async()=>{
  const secret=code.value.trim();
  if(!/^[0-9a-f]{32}$/.test(secret)){warning.textContent='接续码格式不正确。';return}
  try{
   const result=await api('conversation',{channel:secret});
   if(!valid())return;
   if(result.revision!==base||!result.entries.length){warning.textContent='找不到本工程的会话记录。';return}
   sessionStorage.setItem(storageKey,secret);
   restore()
  }catch(e){warning.textContent=e.message}
 };
 form.append(mode);form.append(options);
 const steps={scope:'选区',plan:'计划',parallel:'角色分工',role_path:'通路',role_rate:'负载',role_rules:'约束',
   cross_review:'交叉复核',report:'报告',model_route:'路径追踪',native_eval:'参数求值',native_check:'约束检查',
   port_options:'端口核对',source_search:'检索资料',board_pair:'同板端子对照',extract_procedure:'提取流程',study_series:'逐段核验',study_channels:'接口参数',
   read_and_recheck:'补读资料',pin:'快照核对',control:'任务控制',stop:'任务中止',model_plan:'模型规划',
   model_facets:'图面定位',compile_proposal:'编译提案',blocked:'阻塞',inspect:'读取对象'};
 let activeTask=null;
 async function show(q){
  if(!valid()||!q.current||q.base!==base)return;
  const d=q.reply?.work?.diagram;
  if(!d)return;
  try{
   if((await api('revision')).revision!==base){await reload(true);return}
   if(!valid())return;
   if(d.kind==='procedure')procedures.open(d.doc);
   else if(d.kind==='board')await boardController.open(d.other?{...d.target,peer:d.other}:d.target);
   else await overview.investigate(d)
  }catch(e){warning.textContent=e.message}
 }
 function add(el,title,fn,cls=''){
  const b=dom('button',title,cls);b.onclick=fn;el.append(b);return b
 }
 return {
  mode:()=>mode.value,
  accepted(entry,question){
   if(/高亮|切换|定位|聚焦|打开|显示|追踪|画出/.test(question))activeTask=entry.task
  },
  update(rows){
   const q=rows.find(q=>q.task===activeTask);
   if(q?.reply&&q.current){
    activeTask=null;
    if(!document.querySelector('dialog[open]')||source?.design&&q.reply.work?.diagram?.other)show(q)
   }
  },
  entry(q,card){
   if(!q.work)return;
   const task=q.work,events=task.events,trace=dom('details',null,'agentTrace');
   const latest=events[events.length-1];
   const header=steps[latest?.step]||'待启动';
   trace.append(dom('summary',header+' · '+events.length+' 条执行记录'));
   for(const event of events)trace.append(dom('small',(steps[event.step]||event.step)+'　'+event.detail));
   card.append(trace);
   if(q.status==='failed')card.append(dom('p','任务中止 · '+(latest?.detail||'未返回结果'),'danger'));
   if(!q.current||!['working','waiting','paused','failed','exhausted'].includes(q.status))return;
   const controls=dom('div',null,'agentControls');
   const act=async(action,question=null)=>{
    controls.inert=true;
    try{
     await api('control_work',{base,channel,task:q.task,action,question,generation:task.generation});
     if(valid())await refresh()
    }catch(e){warning.textContent=e.message}
    finally{controls.inert=false}
   };
   if(['working','waiting'].includes(q.status))add(controls,'暂停',()=>act('pause'));
   if(['paused','failed','exhausted'].includes(q.status))add(controls,'继续执行',()=>act('resume'));
   if(q.status==='working'||q.status==='waiting'){
    const restart=add(controls,'重新接手',()=>act('resume'));
    restart.title='仅在服务已重启或原执行者失联时使用。之前的结果会失效。'
   }
   add(controls,'修改目标',()=>{
    const goal=dom('textarea');goal.value=q.question;goal.maxLength=1500;goal.setAttribute('aria-label','替换调查目标');
    const box=dom('div',null,'askForm');box.append(goal);add(box,'替换并执行',()=>act('retarget',goal.value));
    controls.replaceChildren(box);goal.focus()
   });
   card.append(controls)
  },
  result(q,box){
   const work=q.reply?.work;
   if(!work||!q.current||base!==q.base)return;
   if(work.diagram)add(box,'定位到图面',()=>show(q),'primary');
   for(const role of work.team||[]){
    box.append(dom('small','角色 '+role.role+' · 第 '+role.attempts+' 次 · '+(role.code||role.effect?.after||role.effect?.before||'单项通过')))
   }
   if(work.commands)add(box,'审阅修改建议',()=>authorActions.open(work.commands),'primary');
   if(work.proposal)add(box,work.proposal.kind==='assembly'?'核对整机草稿':work.proposal.kind==='project'?'核对系统草稿':'复验补读建议',()=>shelf.review(work.proposal),'primary');
   for(const pin of work.citations||[]){
    const loc=pin.locator||{};
    add(box,'↗ '+pin.label+' · '+(loc.row||loc.line?'第 '+(loc.row||loc.line)+' 行':'记录 '+pin.index),
        ()=>shelf.citation(pin),'askRef')
   }
  }
 }
}
