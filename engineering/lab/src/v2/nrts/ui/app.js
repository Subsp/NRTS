'use strict';
const $=id=>document.getElementById(id);
const token=location.hash.slice(1)||sessionStorage.getItem('session');
if(token!==sessionStorage.getItem('session'))sessionStorage.removeItem('projectHandle');
let projectHandle=sessionStorage.getItem('projectHandle')||'',switchingProject=false;
if(token){sessionStorage.setItem('session',token);history.replaceState(null,'',location.pathname)}
let state,items=new Map(),selected=null,tab='detail',zoom=1,showLinks=true,showIssues=true,seq=0,preview=null,pan=[0,0],layout=new Map(),drag;
let parent=null,page=0;
const backStack=[];
const pageSize=()=>items.get(parent)?.layoutRole==='NativeDesignMember'?12:6;
let startPort=null,editLink=null,verification=null;
const qualified=id=>{let path=[];while(items.has(id)){let e=items.get(id);path.unshift(e.name);id=e.owner}return path.join('.')};
const prefer=['sensor','core','out','power','clock','memory'];
const types={part:'部件',port:'端口',connection:'连接',part_def:'部件定义',port_def:'端口定义',attribute:'属性'};
const parts=e=>e.kind==='part'||e.kind==='part_def';
function entries(){
 const list=state.elements.filter(e=>parts(e)&&(e.owner??null)===parent);
 if(state.native){
  const endpoints=new Set(projection().flatMap(r=>[r.left,r.right]));
  return list.sort((a,b)=>Number(endpoints.has(b.id))-Number(endpoints.has(a.id)));
 }
 return list.sort((a,b)=>(prefer.indexOf(a.id)+7)%7-(prefer.indexOf(b.id)+7)%7);
}
const currentNodes=()=>entries().slice(page*pageSize(),(page+1)*pageSize());
function changeLevel(id,p=0){
 parent=id;page=p;zoom=1;pan=[0,0];layout.clear();
 $('search').value='';
 const target=currentNodes()[0]?.id;
 if(target)select(target);else{tree();graph()}
}
$('up').onclick=()=>{const from=parent;changeLevel(items.get(from)?.owner??null);if(from)select(from)};
$('prev').onclick=()=>changeLevel(parent,page-1);
$('next').onclick=()=>changeLevel(parent,page+1);
const wires=()=>state.elements.filter(e=>e.kind==='connection');
const projection=()=>state.projections.find(v=>v.scope===parent)?.links||[];
function focusPort(id){
 const graph=$('graph'),targets=new Set(),links=new Set();
 if(items.get(id)?.kind==='port'){
  for(const edge of projection())if(edge.ports.includes(id)){
   links.add(edge.id);targets.add(edge.left);targets.add(edge.right)
  }
  targets.add(portOwner(id))
 }else id=null;
 const peers=new Set([id]);
 for(const k of links){const edge=items.get(k);peers.add(edge?.left);peers.add(edge?.right)}
 for(const el of graph.querySelectorAll('.wirePort')){
  el.classList.toggle('portHot',el.dataset.port===id);
  el.classList.toggle('dimmed',!!id&&!peers.has(el.dataset.port))
 }
 for(const el of graph.querySelectorAll('.wire,.node,.terminal')){
  const hot=el.classList.contains('node')?targets.has(el.dataset.key):links.has(el.dataset.key);
  el.classList.toggle('dimmed',!!id&&!hot);
  el.classList.toggle('portHot',!!id&&hot);
 }
}
function portEvents(el,id){
 el.addEventListener('mouseenter',()=>focusPort(id));
 el.addEventListener('mouseleave',()=>focusPort(selected));
 el.addEventListener('focus',()=>focusPort(id));
 el.addEventListener('blur',()=>focusPort(selected))
}
const title=e=>e?.note&&e.note.length<18?e.note:e?.name||'';
const portOwner=id=>items.get(id)?.owner;
const connections=e=>wires().filter(w=>[w.left,w.right,portOwner(w.left),portOwner(w.right)].includes(e.id));
function dom(tag,text,cls){
 const el=document.createElement(tag); if(text!=null)el.textContent=text;if(cls)el.className=cls;return el;
}
function svg(parent,tag,attrs={},text){
 const el=document.createElementNS('http://www.w3.org/2000/svg',tag);
 for(let [k,v] of Object.entries(attrs))el.setAttribute(k,v);
 if(text!=null)el.textContent=text;parent.append(el);return el;
}
function status(msg,bad=false){$('status').textContent=msg;$('status').className=bad?'error':''}
async function api(op,args={}){
 const res=await fetch('/api',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json',...(projectHandle?{'X-NRTS-Project':projectHandle}:{})},body:JSON.stringify({op,...args})});
 const val=await res.json();
 if(!res.ok)throw Error(val.error+' '+JSON.stringify(val.detail??''));
 if(state?.trial)trialDesk.note(op,args);
 return val;
}
const showError=e=>status(e.message,true);
async function reload(preserve=false){
 if(preserve&&state&&(await api('revision')).revision===state.revision)return;
 const s=await api('snapshot');
 if(switchingProject)return;
 const resume=!state&&s.library?.resume;
 if(s.library){
  if(projectHandle&&s.library.active!==projectHandle)throw Error('工程已切换，请重新打开');
  projectHandle=s.library.active;
  sessionStorage.setItem('projectHandle',projectHandle)
 }
 if(state&&s.revision<state.revision)return;
 if(state&&preserve&&s.revision===state.revision)return;
 if(state&&s.revision!==state.revision){wireActions.stale();authorActions.stale();procedures.stale()}
 if(state&&s.revision!==state.revision&&startPort){
  startPort=null;status('工作区已更新，请重新选择起点',true)
 }
 if(state?.revision!==s.revision){verification=null;backStack.length=0}
 if(state&&state.revision!==s.revision&&$('atlas').open){
  $('atlas').close();status('资料修订已变化，请重新打开版图全景',true)
 }
 if(state&&state.revision!==s.revision&&$('mapDesk').open)$('mapDesk').close();
 $('openProcedure').hidden=!s.library?.behavior;
 $('openMap').hidden=!s.native||!s.elements.length;
 $('openBoard').hidden=!s.boardSources?.length;
 $('askTab').hidden=!s.conversation;
 if(!s.conversation&&tab==='desk')tab='detail';
 if(state?.revision!==s.revision)questionDrafts.clear();
 state=s;items=new Map(s.elements.map(e=>[e.id,e]));
 $('project').textContent=s.project;$('rev').textContent='R'+String(s.revision).padStart(3,'0');
 $('mode').textContent=s.native?'原生模型 · 只读':s.editable?'本地编辑':'本地只读';
 $('health').textContent='工作区在线';
 $('download').disabled=!!s.native;
 $('download').title=s.native?'多文件模型请用 native-export 原样导出':'';
 $('amount').textContent=s.elements.length;
 const staleRefs=s.issues.filter(i=>['source.changed','source.subject_changed'].includes(i.kind)).length;
 $('changes').textContent=staleRefs?staleRefs+' 项依据需重新核验 · 旧模型保留，待核对后方可固化。':s.native?'原生模型 · '+wires().filter(e=>e.metaclass==='FlowUsage').length+' 条流 · '+wires().filter(e=>e.metaclass==='InterfaceUsage').length+' 个接口 · '+wires().filter(e=>e.metaclass==='ConnectionUsage').length+' 条结构连接':wires().length?'最近活动　/　'+s.history[0].actor+'　·　'+s.history[0].reason:'尚无系统连接。资料中的同网记录不会自动变成板间配接。';
 $('docs').replaceChildren(dom('h3','来源快照　'+s.sources.length),...s.sources.map(d=>dom('p',d.id+'　·　'+d.count+' 条','note')));
 $('count').textContent='　'+wires().length+' 条连接';
 if(!items.has(parent))parent=null;
 if(!currentNodes().length)page=0;
 if(!items.has(selected))selected=entries()[0]?.id||s.elements[0]?.id;
 if(!preserve)status('已读取第 '+s.revision+' 版');
 shelf.update(s);
 if(resume&&items.has(resume))await select(resume,'resume');
 else await select(selected,false);
}
async function select(id,user=true){
 let generation=++seq;
 if(user===true&&selected&&selected!==id&&items.has(selected)){
  backStack.push({id:selected,parent,page,pan:[...pan],zoom,layout:new Map(layout),filter:$('search').value});
  if(backStack.length>20)backStack.shift()
 }
 selected=id;
 if(user){
  if(tab!=='desk')tab='detail';
  let pick=items.get(id);
  if(pick?.kind==='connection')pick=projection().some(p=>p.id===id)?null:items.get(pick.left);
  while(pick&&!parts(pick))pick=items.get(pick.owner);
  if(pick){
   const old=parent;
   parent=pick.owner??null;
   const idx=entries().findIndex(t=>t.id===pick.id);
   if(parent!==old||page!==Math.floor(idx/pageSize())){zoom=1;pan=[0,0];layout.clear()}
   page=Math.floor(idx/pageSize());
  }
 }
 $('focus').textContent=id?'选中　'+id:'未选择对象';
 tree();graph();renderSide();
 if(!id)return;
 try{
  if(user===true)await api('select',{id,base:state.revision});
  const d=await api('trace',{id});
  if(generation===seq&&d.revision===state.revision&&tab==='detail'){
   // Late source reads must not replace an active port comparison or reset its field.
   const trace=$('detail').querySelector('.portTrace');
   if(trace)renderSources(trace,d);else renderSide(d)
  }
 }catch(e){showError(e)}
}
function buttonFor(e,label,cls){
 let b=dom('button',null,cls);b.dataset.id=e.id;b.title=e.name+' · '+e.id;
 b.append(dom('span',label),dom('small',e.metaclass||types[e.kind])); b.onclick=()=>select(e.id);if(e.kind==='port')portEvents(b,e.id);return b;
}
function more(el,list,draw){
 let count=0;
 function append(){
  for(const item of list.slice(count,count+40))draw(item);
  count+=40;
  if(list.length>count){
   const b=dom('button','再显示 '+Math.min(40,list.length-count)+' 项','drill');
   b.onclick=()=>{b.remove();append()};el.append(b)
  }
 }
 append()
}
function tree(){
 const q=$('search').value.toLowerCase();
 const list=q?state.elements.filter(e=>(e.name+' '+e.id+' '+e.note+' '+(e.externalId||'')+' '+(e.dimension||'')+' '+(e.path||'')+' '+(e.metaclass||'')).toLowerCase().includes(q)):currentNodes();
 if(q&&state.native){
  const rank=e=>[e.name,e.note,e.id,e.path].some(s=>s?.toLowerCase()===q)?0:
   [e.name,e.note].some(s=>s?.toLowerCase().includes(q))?1:2;
  list.sort((a,b)=>rank(a)-rank(b));
 }
 const panel=$('parts');panel.replaceChildren();
 let i=q?0:page*pageSize();
 more(panel,list,e=>{
  const b=buttonFor(e,title(e),e.id===selected?'selected':'');
  b.prepend(dom('span',String(i+1).padStart(2,'0'),'icon'));panel.append(b);i++;
 });
 if(!list.length)panel.append(dom('p','没有匹配项','note'));
 if(!q){
  const bridges=projection().filter(r=>r.crossing);
  if(bridges.length){
   panel.append(dom('h3','图间接口 · '+bridges.length));
   more(panel,bridges,r=>{
    const b=buttonFor(items.get(r.id),r.ports.map(qualified).join(' ↔ '),'portal');
    b.title=b.textContent;panel.append(b);
    if(r.boundary){
     const dst=items.get(r.ports[r.left===null?0:1]);
     panel.append(buttonFor(dst,'↗ '+qualified(dst.id),'portal'))
    }
   })
  }
 }
}
function statePanel(el,e){
 const panel=dom('section',null,'replay'),base=state.revision;
 const label={stable:'等待事件',guard_false:'守卫条件不满足',unhandled:'当前状态不处理此事件',
  ambiguous:'多个转换同时成立',undecided:'守卫条件未知',cycle:'自动转换成环',limit:'达到回放步数上限'};
 const verdict={satisfied:'满足',violated:'违反',not_applicable:'不适用',undecided:'无法判定'};
 const short=path=>path.split('::').at(-1);
 let choice=null;
 function button(text,handler,cls='choice'){
  const b=dom('button',text,cls);b.onclick=handler;return b;
 }
 function valid(){return panel.isConnected&&base===state.revision&&selected===e.id}
 function timeline(r){
  const rail=dom('div',null,'traceRail'), readout=dom('div',null,'traceFrame');
  const slider=dom('input'),steps=r.trace.length;
  slider.type='range';slider.min='0';slider.max=String(steps);slider.value=String(steps);
  slider.setAttribute('aria-label','查看轨迹步');slider.disabled=!steps;
  const back=button('‹',()=>seek(-1),'traceArrow'),forward=button('›',()=>seek(1),'traceArrow');
  back.setAttribute('aria-label','上一步');forward.setAttribute('aria-label','下一步');
  const seek=by=>{slider.value=String(Number(slider.value)+by);draw()};
  function draw(){
   const n=Number(slider.value),t=r.trace[n-1],s=t?t.target:r.initial;
   back.disabled=n===0;forward.disabled=n===steps;
   slider.setAttribute('aria-valuetext','第 '+n+' 步 · '+s);
   const marker=dom('span',n+' / '+steps,'stepNo');
   const title=dom('strong',short(s));title.title=s;
   readout.replaceChildren(marker,title);
   if(t){
    const signal=t.event?short(t.event):'自动';
    const detail=dom('small',short(t.source)+' → '+short(t.target)+' · '+signal);
    detail.title=t.path+(t.event?' · '+t.event:'');
    readout.append(detail);
    if(t.guard!==null)readout.append(dom('small','守卫 '+t.guard+' · 已满足'));
   }else readout.append(dom('small','初始状态'));
   if(n<steps){
    readout.append(dom('small','查看历史步 · 需求结果仍对应整段轨迹'));
    const count=r.trace.slice(0,n).filter(t=>t.event).length;
    if(r.trace[n].event)readout.append(button('从这一步继续',()=>play(r.inputs.slice(0,count)),'prefix'));
    else readout.append(dom('small','自动转换中，暂不能插入事件'));
   }
  }
  slider.oninput=draw;rail.append(back,slider,forward);draw();
  panel.append(readout,rail);
 }
 function trialPanel(r){
  if(!r.requirements.length)return;
  const trial=dom('div',null,'trial'),form=dom('div'),pick=dom('select');
  pick.setAttribute('aria-label','选择轨迹需求');
  pick.add(new Option('选择轨迹需求',''));
  for(const req of r.requirements)pick.add(new Option(req.requirement,req.requirement));
  const specs=[['steps','转换总数'],['consumed','已消费事件数'],['final','结束于',r.states],
   ['entries','进入次数',r.states],['first_entry','首次到达步',r.states],
   ['events','事件次数',r.events],['transitions','转换次数',r.transitions.map(t=>t.path)]];
  function edit(){
   form.replaceChildren();
   const req=r.requirements.find(x=>x.requirement===pick.value);
   if(!req)return;
   const fields=[],apply=button('核对本次轨迹',()=>{
    const bindings=Object.fromEntries(fields.map(([k,s])=>[k,JSON.parse(s.value)]));
    choice={requirement:req.requirement,bindings};play(r.inputs)
   },'primary');
   const update=()=>{apply.disabled=fields.some(([,s])=>!s.value)};
   const same=choice?.requirement===req.requirement;
   form.append(dom('small',req.file+' · '+req.subject));
   for(const field of req.fields){
    const row=dom('label',field),s=dom('select');
    s.setAttribute('aria-label','观测 '+field);s.add(new Option('选择观测量',''));
    for(const [metric,description,targets] of specs){
     if((metric==='final')!==(req.types[field]==='Boolean'))continue;
     for(const target of targets||[null]){
      const display=description+(target?' · '+target:'');
      const opt=new Option(display,JSON.stringify({metric,target}));
      opt.title=display;s.add(opt);
      const prior=same&&choice.bindings[field];
      if(prior&&prior.metric===metric&&prior.target===target)opt.selected=true;
     }
    }
    s.onchange=()=>{choice=null;update();form.querySelector('.outcome')?.remove()};
    row.append(s);form.append(row);fields.push([field,s]);
   }
   update();form.append(apply,dom('small','按所选映射试算 · 不写回工程'));
   const result=r.traceCheck;
   if(!result||!same||result.requirement!==req.requirement)return;
   const outcome=dom('div',null,'outcome '+result.status);outcome.setAttribute('role','status');
   outcome.append(dom('strong','轨迹需求 · '+verdict[result.status]));
   for(const [k,obs] of Object.entries(result.observations)){
    const value=obs.value===null?'未观察到':typeof obs.value==='boolean'?(obs.value?'是':'否'):String(obs.value);
    outcome.append(dom('div',k+'　'+value));
   }
   if(result.reason)outcome.append(dom('small',result.reason==='incomplete_trace'?'轨迹尚未完整消费':'缺少必要观测'));
   if(result.status==='not_applicable')outcome.append(dom('small','需求前提不成立'));
   for(const d of result.rule?.details||[])outcome.append(dom('small',d.file+' · 第 '+d.line+' 行'));
   form.append(outcome);
  }
  pick.onchange=()=>{choice=null;edit()};
  if(choice)pick.value=choice.requirement;
  trial.append(pick,form);edit();panel.append(trial);
 }
 function surveyPanel(r){
  const survey=r.pathSurvey;
  if(!survey){
   panel.append(button('探索可达路径',()=>play(r.inputs,64)));return;
  }
  const routes=dom('div',null,'replayPaths');
  routes.append(dom('h3','状态 '+survey.statesVisited+' / '+r.states.length+
   '　转换 '+survey.transitionsTaken+' / '+r.transitions.length));
  routes.append(dom('small','固定守卫 · 点击路径将从初态重新回放'));
  if(survey.limits.length)routes.append(dom('p','达到探索上限 · 待探索 '+survey.pending+' 条','danger'));
  for(const c of survey.cases){
   const path=c.inputs.map(short).join(' → ')||'初态';
   const desc=c.status==='stable'?short(c.current):label[c.status];
   const b=button(path+' · '+desc,()=>play(c.inputs));
   b.title=c.inputs.join(' → ')+' · '+c.current;
   routes.append(b);
  }
  if(survey.untaken.length){
   const missing=dom('details');
   missing.append(dom('summary','未经过的转换 · '+survey.untaken.length));
   for(const path of survey.untaken)missing.append(dom('p',path));
   routes.append(missing);
  }
  panel.append(routes);
 }
 async function play(events,path_budget=0){
  panel.replaceChildren(dom('p','正在核对原生状态与守卫条件…'));
  try{
   const r=await api('simulate',{base,machine:e.path,events,path_budget,...choice});
   if(!valid()||r.revision!==base)return;
   const current=dom('h3','当前状态 · '+short(r.current));current.title=r.current;
   panel.replaceChildren(current,dom('small','只读回放 · 非实物验证 · 修订 '+base),
    dom('p',label[r.status]+' · 已消费 '+r.consumed+' / '+events.length+' 个事件',
     r.status==='stable'?'note':'danger'));
   timeline(r);
   if(r.verification==='violated'||r.verification==='undecided')
    panel.append(dom('p',r.verification==='violated'?'模型存在违反的约束':'部分模型约束无法判定','danger'));
   if(r.blockedEvent)panel.append(dom('p','停止于 '+r.blockedEvent));
   if(r.status==='stable'){
    for(const signal of r.events){
     const b=button(signal,()=>play([...events,signal]));
     b.setAttribute('aria-label',signal);b.disabled=events.length>=128;
     const outgoing=r.transitions.filter(t=>t.source===r.current&&t.event===signal);
     const hint=!outgoing.length?'未接收':outgoing.some(t=>t.enabled===null)?'未知':
      !outgoing.some(t=>t.enabled)?'守卫阻止':outgoing.filter(t=>t.enabled).length>1?'歧义':'可触发';
     b.append(dom('span',hint,hint==='可触发'?'available':'inactive'));panel.append(b);
    }
   }
   const controls=dom('div',null,'traceControls');
   if(events.length)controls.append(button('撤回末次事件',()=>play(events.slice(0,-1)),''));
   controls.append(button('重置回放',()=>play([]),''));
   panel.append(controls);trialPanel(r);surveyPanel(r);
   const details=dom('details');
   details.append(dom('summary','转换路径 · '+r.trace.length),dom('p',r.initial));
   for(const t of r.trace)details.append(dom('p',(t.event||'自动')+' → '+t.target+' · '+t.path+(t.action?' · 记录动作 '+short(t.action):'')));
   panel.append(details);
   for(const t of r.transitions.filter(t=>t.source===r.current)){
    const line=dom('p',(t.event||'自动')+' → '+short(t.target));
    if(t.action)line.append(dom('small',' · 记录动作 '+short(t.action)));
    if(t.guard!==null)line.append(dom('small',' · '+t.guard+' '+(t.enabled===null?'未知':t.enabled?'满足':'不满足')));
    panel.append(line);
   }
  }catch(error){
   if(!valid())return;
   const retry=choice;
   choice=null;
   panel.replaceChildren(dom('p','回放中止 · '+error.message,'danger'));
   if(retry)panel.append(button('仅回放事件',()=>play(events)));
   panel.append(button('重置回放',()=>play([])));
  }
 }
 panel.append(button('运行状态机',()=>play([])));el.append(panel);
}
// The selection and revision belong to a question, never to a worker's mutable global selection.
const questionDrafts=new Map();
let pollDesk, deskVersion=0;
function randomKey(){
 return Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('');
}
function drawDesk(el,source=null){
 const base=state.revision,id=source?.id??selected,pick=source||items.get(id);
 const scope=JSON.stringify([base,id,source?.design,source?.issue]);
 const storageKey=projectHandle?'conversation-'+projectHandle:'conversation';
 const channel=sessionStorage.getItem(storageKey)||randomKey();
 sessionStorage.setItem(storageKey,channel);
 const draft=questionDrafts.get(scope)||{text:'',request:randomKey()};
 const title=dom('div',null,'askFocus');
 title.append(dom('small','选区　/　修订 '+base),dom('strong',pick?.path||'请选择工程对象'),
              dom('small',pick?.file||''));
 const input=dom('textarea'),send=dom('button','发送问题','primary');
 input.rows=3;input.maxLength=1500;input.placeholder='想了解这个对象的哪些信息？';
 input.setAttribute('aria-label','调查问题');input.value=draft.text;
 const actions=dom('div',null,'askActions'),resume=dom('button',null,'resume');
 const info=dom('small','仅本地保存。需外部智能体接单，不会自动调用模型或修改工程。');
 const feed=dom('div',null,'askFeed'),warning=dom('div',null,'danger');
 warning.setAttribute('role','alert');
 feed.setAttribute('role','log');feed.setAttribute('aria-label','调查记录');
 const form=dom('div',null,'askForm');
 actions.append(dom('small','Ctrl + Enter'),send);
 const exercise=state.exercise;
 form.append(title);
 if(exercise&&!source){
  const block=dom('section',null,'portExercise');
  block.append(dom('small',exercise.model+' · 仅合成练习 · 每项限一次'));
  if(id!==exercise.id)block.append(dom('p','请选 sourceUnit 的 lightOut 端口，再从下方选择固定问题。'));
  else{
   block.append(dom('p','点击将向模型发送该固定问题和合成端口摘要。下方自由输入仍只进本地队列。'));
   exercise.questions.forEach((q,i)=>{
    const b=dom('button',q,'choice');
    b.disabled=exercise.used.includes(i);
    b.onclick=async()=>{
     b.disabled=true;
     try{
      await api('port_exercise',{id,base,channel,index:i,request:randomKey()});
      exercise.used.push(i);
      if(view===deskVersion)await refresh()
     }catch(e){
      warning.textContent=e.message.startsWith('exercise.used')?'此练习已使用，可查看本窗口的调查记录。':e.message;
      b.disabled=false
     }
    };
    block.append(b)
   })
  }
  form.append(block)
 }
 const helper=assistantPanel({form,info,channel,storageKey,base,input,warning,source,refresh,
  restore:()=>{questionDrafts.delete(scope);clearTimeout(pollDesk);el.replaceChildren();drawDesk(el,source)},
  valid:()=>state.revision===base&&view===deskVersion&&el.isConnected});
 form.append(resume,input,actions,info,warning);el.append(form,feed);
 function edit(){
  input.disabled=!pick||!!draft.busy;
  send.disabled=input.disabled||!draft.text.trim();
  send.textContent=draft.busy?'发送中…':draft.parent?'发送追问':'发送问题';
  resume.hidden=!draft.parent;
  resume.textContent=draft.parent?'×　追问 · '+draft.previous:'';
 }
 function save(){
  draft.text=input.value;draft.request=randomKey();
  if(draft.text||draft.parent)questionDrafts.set(scope,draft);
  else questionDrafts.delete(scope);
  edit();
 }
 input.oninput=save;
 input.onkeydown=e=>{if(e.ctrlKey&&e.key==='Enter'&&!e.isComposing){e.preventDefault();send.click()}};
 resume.onclick=()=>{if(!draft.busy){draft.parent=null;save();input.focus()}};
 edit();
 const view=++deskVersion;
 let last='',read=0;
 function row(q){
  const card=dom('article',null,'askEntry');
  const labels={waiting:q.work?'本地任务排队中':'等待外部智能体接单',working:'调查中',answered:'已回复',cancelled:'已取消',paused:'已暂停',failed:'执行中止',
                expired:'已超时',stale:'修订已变更 · 需重新提问',exhausted:'接单超时 · 已停止重试'};
  const heading=dom('div',null,'askState');
  heading.append(dom('span',labels[q.status]),dom('small','修订 '+q.base));
  card.append(heading,dom('strong',q.target.path),dom('p',(q.parent?'追问　':'你　')+q.question));
  if(q.status==='working')card.append(dom('small',q.actor+' · 第 '+q.attempt+' 次接单'));
  helper?.entry(q,card);
  if(['waiting','working','paused','failed'].includes(q.status)){
   const cancel=dom('button','取消调查');
   cancel.onclick=async()=>{
    cancel.disabled=true;
    try{await api('cancel_question',{channel,task:q.task});await refresh()}
    catch(e){warning.textContent=e.message;cancel.disabled=false}
   };
   card.append(cancel);
  }
  if(q.reply){
   const result=dom('div',null,'askReply');
   result.append(dom('small',q.actor+'　/　'+(q.reply.outcome==='unknown'?'暂无法判定':'调查建议 · 未经确认')),
                 dom('p',q.reply.text));
   if(!q.current)result.append(dom('small','历史答复 · 引用已停用','danger'));
   for(const ref of q.reply.references){
    const link=dom('button','↗　'+ref.path,'askRef');
    link.title=ref.file+' · '+ref.type;
    link.disabled=!q.current||(!ref.issue&&!ref.design&&!items.has(ref.id));
    link.onclick=async()=>{
     try{
      if((await api('revision')).revision!==q.base){await reload(true);return}
      if(view!==deskVersion||!el.isConnected)return;
      if(ref.issue){
       if($('atlas').open)$('atlas').close();
       await showIssue(ref.id,ref.issue);return
      }
      if(ref.design){await boardController.open(ref);return}
      if($('atlas').open)$('atlas').close();
      tab='detail';await select(ref.id);
     }catch(e){warning.textContent=e.message}
    };
    result.append(link,dom('small',ref.issue?'核对原件第 '+ref.line+' 行 · 仍待查':ref.design?'原件第 '+ref.line+' 行 · '+ref.factCount+' 条直接事实':ref.sources+' 条直接引用 · '+ref.issues+' 项待复核'));
   }
   if(q.current&&q.target.issue?.group&&q.target.lookup)
    result.append(issueButton('复核整组',()=>{
     if($('atlas').open)$('atlas').close();
     compareIssues(q.target.issue.doc,0,'',q.target.lookup,null,q.target.issue.group)
    }));
   helper?.result(q,result);
   wireActions.proposal(result,q,channel);
   if(q.current&&q.target.id===id&&JSON.stringify(q.target.design)===JSON.stringify(source?.design)&&
       JSON.stringify(q.target.issue)===JSON.stringify(source?.issue)){
    const follow=dom('button','追问');
    follow.onclick=()=>{
     if(draft.busy)return;
     draft.parent=q.task;draft.previous=q.question.slice(0,48);save();input.focus();
    };
    result.append(follow);
   }
   card.append(result);
  }
  return card;
 }
 async function refresh(){
  if(view!==deskVersion||!el.isConnected)return;
  clearTimeout(pollDesk);
  const n=++read;
  try{
   const data=await api('conversation',{channel});
   if(view!==deskVersion||n!==read)return;
   if(data.revision!==base){await reload(true);return}
   if(warning.textContent.startsWith('记录同步中断'))warning.textContent='';
   const next=JSON.stringify(data.entries);
   if(next!==last){
    feed.replaceChildren(...data.entries.map(row));
    helper?.update(data.entries);
    if(!data.entries.length)feed.append(dom('p','尚无调查记录。发送时固定当前选区和修订。','note'));
    last=next;
   }
   if(data.entries.some(q=>['waiting','working'].includes(q.status)))
    pollDesk=setTimeout(refresh,1500);
  }catch(e){
   if(view!==deskVersion||n!==read)return;
   warning.textContent='记录同步中断 · '+e.message;
   pollDesk=setTimeout(refresh,5000);
  }
 }
 send.onclick=async()=>{
  if(send.disabled)return;
  draft.busy=true;edit();warning.textContent='';
  try{
   const mode=helper?.mode()||'external';
   const answer=await api(mode==='external'?'ask':'local_ask',{mode,base,id,design:source?.design,issue:source?.issue,channel,question:draft.text,request:draft.request,parent:draft.parent});
   if(mode!=='external')helper.accepted(answer.entry,draft.text);
   draft.text=input.value='';draft.parent=null;draft.request=randomKey();questionDrafts.delete(scope);
  }catch(e){
   const message=e.message.startsWith('investigation.busy')?'同时最多调查四个问题，请等待回复或取消一项。':e.message;
   warning.textContent=message;if(view!==deskVersion)status(message,true)
  }
  finally{
   draft.busy=false;
   if(view===deskVersion){edit();await refresh()}
   else if(!source&&!$('atlas').open&&tab==='desk'&&state.revision===base&&selected===id)renderSide();
  }
 };
 refresh();
}

function renderSources(el,data){
 if(data){
  el.append(dom('h3','来源　'+data.sources.length));
  if(!data.sources.length)el.append(dom('p','此元素没有直接引用。'));
  for(const link of data.sources){
   const d=dom('details');d.append(dom('summary',(state.library?.boundNames?.[link.source]||link.source)+'  /  查看依据'),dom('blockquote',link.quote||JSON.stringify(link.locator)),dom('small',link.origin==='layout_schedule'?'物料表与版图原生键一致 · 实物适用性未知':link.origin==='materials'?'已定位表格字段 · 语义待核对':link.origin==='layout'?'原生记录 · 尚未确认装配':link.quote?'已定位原文 · 语义待核对':'原生记录'),dom('p','快照 '+link.sha256.slice(0,16)));
   if(link.origin==='project')d.append(dom('p','原工程 · '+link.externalId+' · '+link.field.join('.')+' · 第 '+link.locator.line+' 行'));
   if(link.origin==='layout')d.append(dom('p','板内设计 · '+link.role+' · '+link.label));
   if(link.quote){
    const loc=link.locator;
    if(state.library&&Number.isInteger(link.index)){
     const verify=dom('button','重查原件','choice');
     verify.onclick=()=>shelf.citation({doc:link.source,sha256:link.sha256,index:link.index,
       label:state.library.boundNames?.[link.source]||link.source});
     d.append(verify)
    }
    d.append(dom('small',loc.sheet&&loc.row?loc.sheet+'　·　第 '+loc.row+' 行':loc.page&&loc.line?'第 '+loc.page+' 页　·　第 '+loc.line+' 行':JSON.stringify(loc)));
   }
   el.append(d)
  }
  if(data.issues.length)el.append(dom('p','待复核 '+data.issues.length+' 项','danger'));
 }
}
function renderSide(data){
 clearTimeout(pollDesk);deskVersion++;
 const el=$('detail');el.replaceChildren();
 document.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-selected',String(tab===b.dataset.tab)));
 if(tab==='desk'){drawDesk(el);return}
 if(tab==='history'){
  authorActions.history(el);
  const recent=wireActions.latest();
  if(recent)el.append(wireActions.undoButton(recent));
  for(const h of state.history){
   const row=dom('div',null,'event');
   row.append(dom('small','R'+h.revision+'   /   '+h.actor),dom('p',h.reason),dom('small',h.changed.length?h.changed.length+' 个元素变化':h.revision?'来源或引用更新':'初始状态'));
   el.append(row)
  }
  return;
 }
 if(tab==='issues'){
  el.append(dom('h2',state.issues.length+' 项来源问题'));
  for(const source of state.boardSources||[]){
   const pending=state.issues.filter(x=>x.source===source.doc);
   if(!pending.length)continue;
   const b=dom('button','查看来源版图 · '+(state.library?.boundNames?.[source.doc]||source.doc)+' · '+pending.length+' 项','choice');
   b.onclick=()=>boardController.open(null,source).catch(showError);el.append(b);
   if(state.library&&pending.some(x=>nativeIssues[x.kind]))
    el.append(issueButton('核对问题原行 · '+(state.library?.boundNames?.[source.doc]||source.doc),()=>issueList(source.doc),'primary'));
   if(state.library&&pending.some(x=>x.kind==='native.pad_net_unresolved'))
    el.append(issueButton('按网络标注对照 · '+source.doc,()=>compareIssues(source.doc)))
  }
  more(el,state.issues,issue=>{
   const reason=nativeIssues[issue.kind];
   if(reason){
    const raw=dom('details');
    raw.append(dom('summary',issue.kind),dom('p',JSON.stringify(issue.detail)));
    el.append(dom('h3',issue.source+' · '+reason,'danger'),raw)
   }else el.append(dom('h3',issue.kind,'danger'),dom('p',issue.source+' · '+JSON.stringify(issue.detail)));
   for(const id of issue.targets)if(items.has(id))el.append(buttonFor(items.get(id),title(items.get(id)),'choice'));
  });
  const unresolved=state.elements.filter(e=>e.kind==='attribute'&&e.value===undefined&&!e.displayValue||e.kind==='port'&&!connections(e).length);
  el.append(dom('h3','待核对 · 未赋值或未连接'),dom('p','未接端口可以是预留设计。'));
  more(el,unresolved,e=>el.append(buttonFor(e,e.name,'choice')));
  return;
 }
 if(backStack.length){
  const previous=backStack.at(-1),back=dom('button','← 返回 '+title(items.get(previous.id)),'drill');
  back.onclick=()=>{backStack.pop();parent=previous.parent;page=previous.page;pan=previous.pan;zoom=previous.zoom;
   layout=previous.layout;$('search').value=previous.filter;select(previous.id,false)};
  el.append(back)
 }
 let e=items.get(selected);
 if(!e){el.append(dom('p','当前模型没有元素。'));authorActions.controls(el,null);return}
 el.append(dom('span',(e.metaclass||types[e.kind])+'   /   '+e.id,'tag'),dom('h2',title(e)));
 if(e.path)el.append(dom('p',e.file+' · '+e.path));
 linkPanel(el,e);
 if(['Component','Net'].includes(e.layoutRole)&&state.boardSources?.length){
  const locate=dom('button','在版图中定位','choice'),base=state.revision;
  locate.onclick=async()=>{
   const current=seq;
   try{
    const r=await api('board_locate',{base,id:e.id});
    if(seq===current&&selected===e.id&&state.revision===base&&!$('atlas').open)
     await boardController.open(r.target)
   }catch(err){if(seq===current)showError(err)}
  };
  el.append(locate)
 }
 if(data&&state.native&&(e.metaclass==='StateDefinition'||e.metaclass==='StateUsage'&&e.definition))statePanel(el,e);
 if(e.projectionOnly)el.append(dom('p','实例端口投影 · 声明见 '+items.get(e.declaration).path));
 if(title(e)!==e.name)el.append(dom('p',e.name));
 if(e.note&&e.note!==title(e))el.append(dom('p',e.note));
 if(e.displayModel)el.append(dom('p','型号　'+e.displayModel+(e.displayMaker?'　·　'+e.displayMaker:'')));
 if(e.kind==='attribute')el.append(dom('p',e.displayValue?'表列值　'+e.displayValue:e.value===undefined?'当前值未知':'当前值　'+e.value+(e.unit?' '+e.unit:'')));
 if(e.quantity)el.append(dom('p','数量　'+e.quantity));
 if(state.native&&e.references?.length){
  el.append(dom('h3','原生引用'));
  for(const key of e.references){const dest=items.get(key);if(dest)el.append(buttonFor(dest,dest.path,'choice'))}
 }
 if(e.kind==='connection'&&!state.native){
  el.append(dom('h3','工程约束'));
  if(!e.constraints?.length)el.append(dom('p','未建立约束 · 配接性未知'));
  const labels={satisfied:'满足',violated:'违反',undecided:'无法判定'};
  for(const rule of e.constraints||[]){
   const verdict=verification?.rules.find(r=>r.connection===e.id&&r.name===rule.name);
   const label=verdict?labels[verdict.status]:'待检查';
   el.append(dom('p',rule.name+' · '+label,verdict?.status==='violated'?'error':'note'));
   const operand=id=>{const a=items.get(id);return qualified(id)+' ('+(a.value??'未知')+(a.unit?' '+a.unit:'')+')'};
   el.append(dom('p',operand(rule.lhs)+' '+rule.op+' '+operand(rule.rhs)));
   if(verdict?.reason)el.append(dom('small',verdict.reason));
  }
 }
 for(let k of ['owner','definition','left','right']){
  if(!e[k])continue;
  let o=items.get(e[k]);
  el.append(dom('h3',({owner:'所属对象',definition:'定义',left:'端点 A',right:'端点 B'})[k]),buttonFor(o,(o.owner?title(items.get(o.owner))+' / ':'')+o.name,'choice'))
 }
 const children=state.elements.filter(i=>i.owner===e.id);
 const related=connections(e);
 if(children.length)el.append(dom('h3','下级元素　'+children.length));
 if(children.some(parts)){
  const b=dom('button','进入下层','drill');b.onclick=()=>changeLevel(e.id);el.append(b)
 }
 more(el,children,child=>el.append(buttonFor(child,child.kind==='attribute'?child.name+' · '+(child.displayValue??((child.value??'未知')+(child.unit?' '+child.unit:''))):child.name,'choice')));
 if(related.length)el.append(dom('h3','模型连接　'+related.length));
 for(const link of related)el.append(buttonFor(link,title(link),'choice'));
 if(!data&&state.native&&e.kind==='port')el.append(dom('div',null,'portTrace'));
 else renderSources(el,data);
 authorActions.controls(el,e);
 wireActions.controls(el,e);
 if(state.editable){
  if(e.kind==='port'){
   let bind=dom('button',!startPort?'设为连接起点':startPort===e.id?'取消起点':'连接到此端口','drill');
   bind.onclick=()=>{
    if(!startPort){startPort=e.id;status('已选 '+qualified(e.id)+'，请选择另一端口');renderSide(data)}
    else if(startPort===e.id){startPort=null;status('已取消连接');renderSide(data)}
    else openEdit(e,startPort)
   };
   if(startPort)el.append(dom('p','起点　'+qualified(startPort)));
   el.append(bind);
  }
  let rename=dom('button','修改名称','rename');rename.onclick=()=>openEdit(e);el.append(rename)
 }
}
function graph(){
 const g=$('graph');g.replaceChildren();
 const total=entries().length;
 const pages=Math.ceil(total/pageSize());
 $('scope').hidden=!parent&&pages<=1;
 $('scopeName').textContent=parent?title(items.get(parent)):'工程根层';
 $('up').disabled=!parent;$('prev').disabled=!page;$('next').disabled=page+1>=pages;
 $('page').textContent=(page+1)+' / '+Math.max(1,pages);
 const nodes=currentNodes(),rows=Math.max(1,Math.ceil(nodes.length/3)),height=Math.max(640,rows*280+80);
 const edges=projection().filter(r=>!r.boundary).map(r=>({...items.get(r.id),from:r.left,to:r.right,crossing:r.crossing}));
 const selLink=edges.find(r=>r.id===selected);
 if(selLink){
  const endpoints=[...new Set([selLink.from,selLink.to])];
  for(const id of endpoints)if(!nodes.some(n=>n.id===id)){
   const replace=nodes.findLastIndex(n=>!endpoints.includes(n.id));
   if(nodes.length>=pageSize()&&replace>=0)nodes.splice(replace,1);
   nodes.push(items.get(id));
  }
 }
 const drawn=new Set(nodes.map(x=>x.id));
 const visible=edges.filter(e=>drawn.has(e.from)&&drawn.has(e.to)).length;
 $('count').textContent=showLinks?'　可见 '+visible+' / '+wires().length+' 条连接':'　已隐藏 '+wires().length+' 条连接';
 const width=1000,scale=1/zoom;
 g.setAttribute('viewBox',[(width-width*scale)/2-pan[0],(height-height*scale)/2-pan[1],width*scale,height*scale].join(' '));
 $('scale').textContent=Math.round(zoom*100)+'%';
 const coords=new Map(),W=226,H=126,sel=items.get(selected),marked=new Set([selected,sel?.owner,portOwner(sel?.left),portOwner(sel?.right)]);
 if(!nodes.length){
  if(!parent&&state.boardSources?.length){
   const open=svg(g,'g',{role:'button',tabindex:0,'aria-label':'浏览已导入的版图',style:'cursor:pointer'});
   svg(open,'rect',{x:260,y:248,width:480,height:132,fill:'#1c3136',stroke:'#65c5bd'});
   svg(open,'text',{x:500,y:305,'text-anchor':'middle','font-size':28,style:'fill:#7ce1d8'},'打开版图全景 ↗');
   svg(open,'text',{x:500,y:345,'text-anchor':'middle','font-size':17},'只读来源 · 尚未建立正式模型部件');
   open.onclick=()=>$('openBoard').click();
   open.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();open.onclick()}};
  }else svg(g,'text',{x:500,y:300,'text-anchor':'middle'},'暂无部件');
  return
 }
 for(const [i,node] of nodes.entries()){
  const count=Math.min(3,nodes.length);
  coords.set(node.id,layout.get(node.id)||[500+(i%3-(count-1)/2)*343,height/2+(Math.floor(i/3)-(rows-1)/2)*300]);
 }
 const hit=(el,id)=>{el.addEventListener('click',()=>{if(!drag?.moved)select(id)});el.addEventListener('keydown',ev=>{if(['Enter',' '].includes(ev.key)){ev.preventDefault();select(id)}})};
 const routes=new Map(),dots=[];
 function pair(w){return [w.from,w.to].sort().join('|')}
 for(const w of edges){
  const k=pair(w);if(!routes.has(k))routes.set(k,[]);
  routes.get(k).push(w.id)
 }
 if(showLinks)for(const e of edges){
  const a=e.from,b=e.to,p=coords.get(a),q=coords.get(b);
  if(!p||!q)continue;
  let [x,y]=p,[u,v]=q,dx=u-x,dy=v-y,sx=Math.sign(dx),sy=Math.sign(dy),d,cx,cy;
  const bundle=routes.get(pair(e)),rank=bundle.indexOf(e.id);
  const shift=(rank-(bundle.length-1)/2)*Math.min(40,94/Math.max(1,bundle.length-1));
  if(a===b){
   const rise=35+rank*34;cx=x;cy=y-H/2-rise;
   x+=45;u-=45;y-=H/2;v-=H/2;d='M'+x+' '+y+' V'+cy+' H'+u+' V'+v;
  }
  else if(Math.abs(dy)<90){
   y+=shift;v+=shift;x+=sx*W/2;u-=sx*W/2;cx=(x+u)/2;cy=(y+v)/2;
   d='M'+x+' '+y+' H'+cx+' V'+v+' H'+u;
  }else{
   x+=shift;u+=shift;
   if(Math.abs(dx)>150){x+=sx*57;u-=sx*57}
   y+=sy*H/2;v-=sy*H/2;cx=(x+u)/2;cy=(y+v)/2+(Math.abs(dx)>150?Math.sign(dx)*19+shift:0);
   d='M'+x+' '+y+' V'+cy+' H'+u+' V'+v;
  }
  const on=e.id===selected||[a,b,e.left,e.right].includes(selected),color=on?'#f3c642':e.crossing?'#c9a2fd':'#7896ab';
  const wire=svg(g,'g',{class:'wire',role:'button',tabindex:0,'aria-label':'连接 '+title(e),'data-key':e.id});
  svg(wire,'title',{},title(e)+'　'+qualified(e.left)+(e.metaclass==='FlowUsage'?' → ':' ↔ ')+qualified(e.right));
  svg(wire,'path',{d,stroke:'transparent','stroke-width':25,fill:'none'});
  svg(wire,'path',{d,class:'line',stroke:color,'stroke-width':on?3:2,fill:'none'});
  dots.push([x,y,e.left,e.id],[u,v,e.right,e.id]);
  if(zoom>=0.72){
   const raw=(e.metaclass==='FlowUsage'?'→ ':e.metaclass==='InterfaceUsage'?'⇄ ':'')+title(e),max=/^[ -~]+$/.test(raw)?8:5;
   const t=raw.length>max?raw.slice(0,max-1)+'…':raw;
   const len=Math.min(90,[...t].reduce((n,c)=>n+(c.charCodeAt(0)<128?8:15),14));
   svg(wire,'rect',{x:cx-len/2,y:cy-15,width:len,height:30,rx:4,fill:'#192328',stroke:on?color:'#42555e'});
   svg(wire,'text',{x:cx,y:cy+5,'text-anchor':'middle','font-size':14,style:'fill:'+color},t);
  }
  hit(wire,e.id)
 }
 for(const [i,e] of nodes.entries()){
  const [cx,cy]=coords.get(e.id),on=marked.has(e.id),color=on?'#f3c642':e.layoutRole==='Net'?'#d4af62':'#52656f';
  const node=svg(g,'g',{class:'node',role:'button',tabindex:0,'aria-label':'对象 '+title(e),'data-key':e.id,transform:'translate('+(cx-W/2)+' '+(cy-H/2)+')'});
  const sub=state.elements.filter(k=>k.owner===e.id);
  const ports=sub.filter(k=>k.kind==='port');
  const numeric=sub.filter(k=>k.kind==='attribute'&&(k.displayValue||typeof k.value==='number'));
  const rating=numeric.map(k=>k.name+' '+(k.displayValue??(k.value+(k.unit?' '+k.unit:'')))).join(' · ');
  const pending=state.issues.some(k=>k.targets.includes(e.id))||sub.some(k=>k.kind==='port'&&!connections(k).length||k.kind==='attribute'&&k.value===undefined&&!k.displayValue);
  svg(node,'title',{},e.name+' / '+(e.displayModel||e.id)+(rating?' · '+rating:''));
  svg(node,'rect',{class:'shell',x:0,y:0,width:W,height:H,rx:6,fill:'#20292e',stroke:color,'stroke-width':on?2:1.5});
  svg(node,'path',{d:'M1 35V7Q1 1 7 1H219Q225 1 225 7V35Z',fill:on?'#22282c':'#33424a'});
  svg(node,'path',{d:'M19 10L11 14V22L19 26L27 22V14ZM11 14L19 18L27 14M19 18V26',fill:'none',stroke:on?'#f3c642':'#bdd2db','stroke-width':1.5,'stroke-linejoin':'round'});
  const role={Net:'板内网络',Pad:'焊盘',Component:'器件',Board:'设计板卡',NativeDesignMember:'板内版图'}[e.layoutRole];
  const name=title(e),label=role||types[e.kind]||e.kind;
  const kind=svg(node,'text',{x:W-12,y:22,'text-anchor':'end','font-size':12,style:'fill:'+(on?'#f3c642':'#d3e2e7')},label);
  const heading=svg(node,'text',{x:34,y:23,'font-weight':600,'font-size':15},name);
  const limit=W-60-kind.getComputedTextLength();
  const chars=Array.from(name).slice(0,48);
  while(chars.length&&heading.getComputedTextLength()>limit){chars.pop();heading.textContent=chars.join('')+'…'}
  svg(node,'text',{x:15,y:59,'font-size':13,style:'fill:#c0d2d9'},String(i+1).padStart(2,'0')+'   /   '+ports.length+' 端口');
  if(pending&&showIssues)svg(node,'text',{x:W-14,y:59,'text-anchor':'end','font-size':13,style:'fill:#f3c642'},'待查');
  if(zoom>=0.72){
   const local=role?edges.filter(r=>r.layoutRole==='padOnNet'&&(r.from===e.id||r.to===e.id)):[];
   const peers=[...new Set(local.map(r=>title(items.get(r.from===e.id?r.to:r.from))))].sort();
   const context=role&&(e.layoutRole==='Component'||e.layoutRole==='Net')?
    (peers.length?(e.layoutRole==='Net'?'器件 ':'网络 ')+peers.join(' · '):'无已投影连接'):'';
   svg(node,'text',{x:15,y:82,class:'tech','font-size':13},context&&e.displayModel?e.displayModel.slice(0,21):context?(context.length>18?context.slice(0,17)+'…':context):e.displayModel?(e.displayModel.length>21?e.displayModel.slice(0,20)+'…':e.displayModel):e.path?e.path.slice(-23):name===e.name?'# '+e.id.slice(0,19):e.name.slice(0,21));
   svg(node,'path',{d:'M14 94H211',stroke:'#42545c'});
   svg(node,'text',{x:15,y:116,'font-size':13,style:'fill:#b3c4cb'},context&&e.displayModel?(rating?rating.slice(0,12)+' · ':'')+context.slice(0,15):context?local.length+' 条板内连接':rating?rating.slice(0,23)+(rating.length>23?'…':''):sub.some(parts)?sub.filter(parts).length+' 下级部件   /   '+ports.length+' 端口':connections(e).length+' 条连接');
  }
  node.setAttribute('aria-pressed',String(on));
  hit(node,e.id);
  wireActions.ports(g,ports,cx,cy,hit)
 }
 // A boundary stub always navigates to its exact peer port. No ghost part is inserted.
 const borders=new Map();
 if(showLinks)for(const r of projection().filter(r=>r.boundary)){
  const id=r.left??r.right;
  if(!coords.has(id))continue;
  if(!borders.has(id))borders.set(id,[]);
  borders.get(id).push(r)
 }
 for(const [node,rows] of borders){
  const [x,y]=coords.get(node);
  rows.slice(0,3).forEach((r,i)=>{
   const source=r.ports[r.left===null?1:0],dest=r.ports[r.left===null?0:1];
   const ax=x-W/2+26+i*73,ay=y+H/2;
   const portal=svg(g,'g',{class:'wire boundary',role:'button',tabindex:0,'data-key':r.id,
      'aria-label':'转到端口 '+qualified(dest)});
   svg(portal,'title',{},qualified(source)+' ↔ '+qualified(dest));
   svg(portal,'path',{d:'M'+ax+' '+ay+'v23',stroke:'#c9a2fd','stroke-width':2,class:'line'});
   svg(portal,'rect',{x:ax-24,y:ay+22,width:69,height:24,fill:'#33284a',stroke:'#b99ee4'});
   svg(portal,'text',{x:ax+9,y:ay+38,'text-anchor':'middle','font-size':12,style:'fill:#e5d4ff'},'↗ '+items.get(dest).name.slice(0,6));
   dots.push([ax,ay,source,r.id]);hit(portal,dest)
  });
  if(rows.length>3)svg(g,'text',{x:x+78,y:y+H/2+65,'font-size':12},'+'+(rows.length-3))
 }
 for(const [x,y,id,link] of dots){
  const dot=svg(g,'rect',{class:'terminal',x:x-5,y:y-5,width:10,height:10,rx:2,fill:'#eaf0ef',stroke:'#607780','stroke-width':1.5,
    'data-key':link,'data-port':id,role:'button',tabindex:0,'aria-label':'端口 '+qualified(id)});
  svg(dot,'title',{},qualified(id)+' · '+title(items.get(link)));
  portEvents(dot,id);hit(dot,id)
 }
 focusPort(selected)
}
function openEdit(e,left=null){
 editLink=left?{left,right:e.id}:null;
 $('editTitle').textContent=left?'新建模型连接':'修改模型名称';
 $('editHint').textContent=left?qualified(left)+' ↔ '+qualified(e.id)+'。仅记录设计关系，未建立配接约束，尚无原文依据。请输入英文连接名。':'保留对象标识和连接。请输入英文字母、数字及下划线，以字母开头。';
 preview=null;$('newname').value=left?'':e.name;$('feedback').textContent='';$('apply').textContent='预览修改';
 $('editor').showModal();$('newname').select()
}
$('newname').oninput=()=>{preview=null;$('apply').textContent='预览修改';$('feedback').textContent=''};
$('apply').onclick=async()=>{
 $('apply').disabled=true;
 try{
  if(!preview){
   const args={...(editLink||{id:selected}),base:state.revision,name:$('newname').value};
   const r=await api(editLink?'connect':'rename',{...args,preview:true});
   if(!r.changed.length)throw Error('名称尚未改变');
   preview=args;$('feedback').textContent=(editLink?'新增连接 ':items.get(selected).name+' → ')+args.name+' （第 '+args.base+' 版）';
   $('apply').textContent='确认应用';
  }else{
   const r=await api(editLink?'connect':'rename',{...preview,preview:false});
   $('editor').close();startPort=null;
   if(editLink){selected=r.id;$('search').value=''}
   await reload();await select(selected);status(editLink?'已添加模型连接，尚无直接引用':'名称已更新，标识未改变')
  }
 }catch(e){$('feedback').textContent=e.message;preview=null;$('apply').textContent='预览修改'}
 finally{$('apply').disabled=false}
};
$('cancel').onclick=()=>$('editor').close();
$('reload').onclick=()=>reload().catch(showError);
$('search').oninput=tree;
for(let b of document.querySelectorAll('[data-tab]'))b.onclick=()=>{tab=b.dataset.tab;select(selected,false)};
$('fit').onclick=()=>{layout.clear();zoom=1;pan=[0,0];graph()};
function scale(f){zoom=Math.max(.48,Math.min(4,zoom*f));graph()}
$('plus').onclick=()=>scale(1.2);$('minus').onclick=()=>scale(1/1.2);
$('graph').onwheel=e=>{e.preventDefault();scale(e.deltaY>0?.9:1.11)};
$('graph').onpointerdown=e=>{
 if(e.button!==0)return;
 const g=$('graph'),node=e.target.closest('.node');
 if(e.target.closest('.wire,.terminal,.wirePort'))return;
 const point=new DOMPoint(e.clientX,e.clientY).matrixTransform(g.getScreenCTM().inverse());
 const m=node?.transform.baseVal.getItem(0).matrix;
 drag={key:node?.dataset.key,point,xy:node?[m.e+113,m.f+63]:[...pan],inverse:g.getScreenCTM().inverse()};
};
window.addEventListener('pointermove',e=>{
 if(!drag||!(e.buttons&1))return;
 const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(drag.inverse),dx=p.x-drag.point.x,dy=p.y-drag.point.y;
 if(!drag.moved&&Math.hypot(dx,dy)<6)return;
 drag.moved=true;
 const xy=[drag.xy[0]+dx,drag.xy[1]+dy];
 if(drag.key)layout.set(drag.key,xy);else pan=xy;
 graph()
});
window.addEventListener('pointerup',()=>setTimeout(()=>{drag=null},0));
$('links').onclick=()=>{$('links').setAttribute('aria-pressed',showLinks=!showLinks);graph()};
$('issues').onclick=()=>{$('issues').setAttribute('aria-pressed',showIssues=!showIssues);graph()};
$('check').onclick=async()=>{
 $('check').disabled=true;status('正在检查类型、引用和工程约束…');
 try{
  const r=await api('validate');
  if(r.revision!==state.revision){status('版本已变化，请刷新后重新检查',true);return}
  verification=r.summary.verification;
  const v=verification;
  await select(selected,false);
  if(state.revision!==r.revision)return;
  const stale=state.issues.some(i=>['source.changed','source.subject_changed'].includes(i.kind));
  status((stale?'存在失效引用 · 当前结果仅针对旧模型。':'')+'第 '+r.revision+' 版 · '+r.summary.errors+' 错误 · '+r.summary.warnings+' 警告 · 约束满足 '+v.satisfied+' / 违反 '+v.violated+' / 无法判定 '+v.undecided+(state.native?' / 不适用 '+(v.not_applicable??0)+(v.status==='unruled'?' · 未设可执行规则':' · 原生规则单独求值'):' · 未设规则 '+v.unruled+' 条连接')+' · 未核验实物',stale||v.violated>0)
 }
 catch(e){showError(e)}finally{$('check').disabled=false}
};
$('download').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([state.sysml],{type:'text/plain'}));a.download='Workspace-r'+state.revision+'.sysml';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)};
const overview=initOverview();
const boardController=initBoard(()=>state,api,$,dom,drawDesk,
 key=>{tab='detail';return select(key)},
 ()=>{clearTimeout(pollDesk);deskVersion++;if(tab==='desk')renderSide()});
const wireActions=initWiring();
const authorActions=initAuthoring();
const procedures=initProcedure();
const shelf=initLibrary(()=>state,api,$,dom,reload,key=>{
 if(!state.library.projects.some(p=>p.key===key))return;
 switchingProject=true;sessionStorage.setItem('projectHandle',key);location.reload()
});
const trialDesk=initTrial();
reload().then(()=>trialDesk.ready()).catch(showError);
setInterval(()=>{if(state&&!document.hidden&&!$('editor').open&&!drag&&!wireActions.busy&&!authorActions.busy&&!procedures.busy)reload(true).catch(showError)},3500);
