'use strict';
function initProcedure(){
 const dialog=$('procedureDialog');
 let epoch=0,writing=false;
 const reasons={unparsed:'语句需核对',identifier:'名称未解析',competing_transition:'同一状态和事件存在多种结果',
  guard_disagreement:'条件值不一致',transition:'迁移描述不完整',conflicting_name:'流程标识冲突',
  conflicting_initial:'初始状态不唯一',manual_departure:'手工值与资料不同'};
 const errors={'procedure.identity':'请核对来源中的流程名及初始状态，无法确认归属。','procedure.scope':'已有来源不能取消或直接替换。',
  'procedure.states':'状态名称须非空且唯一。','procedure.name':'请填写唯一流程名。','procedure.initial':'请选取列表内的初始状态。',
  'procedure.guard':'条件名称须唯一，可用中文、字母、数字和下划线。','procedure.unknown_guard':'有未声明的条件。',
  'procedure.competition':'同一状态和事件有多条迁移，无法唯一判断。','procedure.endpoint':'起点或终点未声明。',
  'procedure.edge':'请核对起点、事件、终点和名称格式。','procedure.foreign':'此文件由其他方式生成，无法用流程表覆盖。',
  'procedure.budget':'内容超出单次流程的核对范围，请缩小资料范围。','source.stale':'所用原件已变化，请先核对换版。',
  'edit.conflict':'修订已更新，请重新打开流程。','procedure.projection':'往返核对失败，保留现有模型。'};
 const btn=(name,fn,cls)=>{const b=dom('button',name,cls);b.onclick=fn;return b};
 const text=(title,v,edit)=>{
  const n=dom('input');n.setAttribute('aria-label',title);n.value=v;n.placeholder=title;n.maxLength=32;
  n.oninput=()=>edit(n.value.trim());return n
 };
 const opt=(title,v,choices,edit)=>{
  const n=dom('select');n.setAttribute('aria-label',title);
  for(const [key,value] of choices)n.add(new Option(value,key));
  n.value=v;n.onchange=()=>edit(n.value);return n
 };
 function close(){if(!writing){epoch++;dialog.close()}}
 dialog.oncancel=e=>{e.preventDefault();close()};
 function addLabel(host,title,input){
  const cell=dom('label',title);cell.append(input);host.append(cell)
 }
 function open(preferred){
  if(!state.library?.behavior)return;
  let ver=++epoch;
  const base=state.revision;
  const valid=()=>dialog.open&&ver===epoch&&base===state.revision;
  const title=dom('div',null,'atlasHead'),area=dom('div',null,'processGrid'),body=dom('section'),
        side=dom('div',null,'processScene'),footer=dom('div',null,'processFooter'),
        note=dom('small','读取模型…'),proof=dom('section',null,'processProof'),report=dom('div');
  note.setAttribute('role','status');
  const back=btn('← 工作台',close);
  title.append(back,dom('b','运行流程'),dom('small','修订 '+base));
  const go=btn('编译预览',review,'primary');
  const again=btn('返回编辑',()=>{ticket=null;reviewing(false);note.textContent='尚未写入。'});
  const replay=btn('打开回放',()=>run(saved),null);
  const labels=new Map(state.library.sources.map(x=>[x.doc,x.name]));
  let flow=null,pinned=[],docs=[],saved=null,ticket=null,locked=false,candidates=[];
  function fail(error){
   if(!valid())return;
   const key=error.message.split(' ')[0];note.className='danger';
   note.textContent=errors[key]?errors[key]+'　'+error.message:error.message
  }
  function reviewing(value){
   area.hidden=value;proof.hidden=!value;again.hidden=!value;
   go.textContent=value?'确认写入流程':'编译预览';
   go.disabled=value&&!ticket;replay.hidden=!saved||value
  }
  function pause(on){locked=on;body.inert=footer.inert=on;go.disabled=on}
  function issues(host,r){
   if(r.ignored)host.append(dom('small','未作为流程语句读取的其他行 · '+r.ignored));
   if(!r.problems.length)return;
   const block=dom('details',null,'processWarnings');block.open=true;
   block.append(dom('summary','待查 '+r.problems.length+' 项 · 不作为确认依据'));
   for(const p of r.problems){
    const n=p.locator?.line||p.locator?.row||(p.index+1);
    block.append(dom('div',(p.locator?.page?'第 '+p.locator.page+' 页 · ':'')+'第 '+n+' 行　'+(reasons[p.reason]||p.reason)))
   }
   host.append(block)
  }
  async function run(name){
   if(!name||writing)return;
   const e=state.elements.find(x=>x.metaclass==='StateDefinition'&&x.path===name);
   if(e){close();tab='detail';await select(e.id);$('detail').querySelector('.replay button')?.click()}
  }
  async function review(){
   if(!valid()||locked||!flow)return;
   note.className='';
   pause(true);
   try{
    if(ticket){
     writing=true;back.disabled=true;
     const r=await api('library_confirm',{ticket});
     epoch++;dialog.close();await reload();
     status('流程修订 '+r.revision+' · 原文引用 '+r.citations+' 处 · 仍待查 '+r.problems.length+' 项');
     writing=false;
     await run(r.machine);return
    }
    note.textContent='正在编译、回读状态与动作，并核对来源…';
    const r=await api('library_preview',{kind:'procedure',base,docs,flow});
    if(!valid())return;
    proof.replaceChildren(dom('h2',r.machine),dom('p',flow.states.length+' 个状态　'+flow.edges.length+
     ' 条迁移　'+r.citations+' 处引用　'+r.problems.length+' 项待查'));
    if(r.unreachable.length)proof.append(dom('p','从初始状态没有结构路径到达　'+r.unreachable.join('、'),'danger'));
    issues(proof,r);
    proof.append(dom('pre',r.diff||'模型文字没有更改。将重新检查当前引用。'));
    ticket=r.ticket;
    note.textContent=r.eligible?'预览通过，动作只记录在回放中。':'有约束、证据或预览范围问题，未写入。';
    reviewing(true)
   }catch(e){if(ticket){ticket=null;reviewing(false)}fail(e)}
   finally{pause(false);if(!proof.hidden&&!ticket)go.disabled=true;writing=false;back.disabled=false}
  }
  function diagram(){
   side.replaceChildren();
   if(!flow)return;
   const outline=dom('div',null,'processSceneHead');
   outline.append(dom('strong',flow.name||'未命名流程'),dom('small',flow.states.length+' 个状态 / '+flow.edges.length+' 条迁移'));
   side.append(outline);
   const list=dom('div',null,'processMap');side.append(list);
   const names=flow.states.filter(Boolean);
   if(!names.length){list.append(dom('p','从资料提取，或先添加状态。'));return}
   const y=new Map(names.map((s,i)=>[s,i*93+43]));
   const graph=svg(list,'svg',{viewBox:'0 0 360 '+(names.length*93+8),width:360,height:names.length*93+8,
    role:'img','aria-label':'状态与事件方向'});
   const defs=svg(graph,'defs'),m=svg(defs,'marker',{id:'eventArrow',markerWidth:6,markerHeight:6,refX:5,refY:3,orient:'auto'});
   svg(m,'path',{d:'M0 0 L6 3 L0 6 Z',fill:'#83ded2'});
   const used=new Map();
   for(const [i,edge] of flow.edges.entries()){
    const a=y.get(edge.source),b=y.get(edge.target);if(!a||!b)continue;
    const v=b>=a?1:-1,x=180+v*60,slot=used.get(a)||0;used.set(a,slot+1);
    const d=v*(58+Math.min(50,Math.abs(b-a)/6)+slot*7);
    const route=svg(graph,'g',{class:'eventArc',tabindex:0,role:'button','aria-label':'定位迁移 '+(i+1)+' '+edge.event});
    const path=a===b?'M240 '+(a-7)+' C334 '+(a-56)+' 334 '+(a+56)+' 240 '+(a+7):
     'M'+x+' '+a+' C'+(x+d)+' '+a+' '+(x+d)+' '+b+' '+x+' '+b;
    svg(route,'path',{d:path,fill:'none',stroke:'#69b8ae','stroke-width':1.7,'marker-end':'url(#eventArrow)'});
    const cap=svg(route,'text',{x:v>0?300:60,y:(a+b)/2-4,'text-anchor':'middle',fill:'#c1e5df','font-size':12},edge.event.slice(0,8));
    svg(cap,'title',{},edge.event+' → '+edge.target+(edge.action?' / '+edge.action:''));
    route.onclick=()=>body.querySelectorAll('.transitionRow')[i]?.querySelector('input')?.focus();
    route.onkeydown=e=>{if(e.key==='Enter')route.onclick()}
   }
   for(const name of names){
    const at=y.get(name),first=name===flow.initial;
    svg(graph,'rect',{x:120,y:at-20,width:120,height:40,stroke:first?'#e8b84c':'#5e8284',fill:first?'#3b362b':'#203033'});
    const el=svg(graph,'text',{x:180,y:at+5,'text-anchor':'middle',fill:first?'#ffdb82':'#e0eceb'},name.slice(0,8));
    svg(el,'title',{},name)
   }
   const sequence=dom('div',null,'processList');
   for(const [i,e] of flow.edges.entries()){
    const row=btn(e.source+'　→　'+e.target,()=>body.querySelectorAll('.transitionRow')[i]?.querySelector('input')?.focus());
    row.append(dom('small',[e.event,e.guard?'若 '+e.guard:'',e.action?'执行 '+e.action:''].filter(Boolean).join(' · ')));
    sequence.append(row)
   }
   side.append(sequence)
  }
  function edit(){
   body.replaceChildren();
   const tools=dom('div',null,'processTools'),intro=dom('details'),paste=dom('textarea');
   intro.append(dom('summary','输入流程说明'));
   paste.setAttribute('aria-label','流程语句');paste.maxLength=10000;
   paste.placeholder='流程：采集\n初始状态：待机\n待机收到启动后，执行曝光并进入采样\n采样收到结束后，进入待机';
   intro.append(paste,btn('提取手工输入',()=>read({text:paste.value})));
   if(!pinned.length)body.append(intro);
   const manual=opt('流程资料',docs[0]||candidates[0]||'',candidates.map(k=>[k,labels.get(k)||k]),()=>{});
   if(candidates.length){
    manual.disabled=!!pinned.length;
    tools.append(manual,btn('提取资料流程',()=>read({docs:[manual.value]})));body.append(tools)
   }
   body.append(dom('small',docs.length?'绑定来源　'+labels.get(docs[0]):'手工建模 · 无文献引用'),report);
   const head=dom('div',null,'processTools');
   addLabel(head,'流程名',text('流程名',flow.name,v=>{flow.name=v;diagram()}));
   addLabel(head,'初始状态',text('初始状态',flow.initial,v=>{flow.initial=v;diagram()}));
   body.append(head);
   function section(title,action){
    const line=dom('div',null,'processTitle');
    line.append(dom('strong',title),btn('添加'+title,action));body.append(line)
   }
   function remove(title,list,n){
    return btn('移除',()=>{list.splice(n,1);edit()},'removeRow')
   }
   section('状态',()=>{flow.states.push('');edit();body.querySelectorAll('.stateField input')[flow.states.length-1].focus()});
   const cards=dom('div',null,'stateCards');
   flow.states.forEach((s,i)=>{
    const item=dom('div',null,'stateField');
    item.append(text('状态 '+(i+1),s,v=>{flow.states[i]=v;diagram()}),remove('状态',flow.states,i));cards.append(item)
   });body.append(cards);
   section('条件',()=>{flow.guards.push({name:'',value:null});edit();body.querySelectorAll('.guardField input')[flow.guards.length-1].focus()});
   flow.guards.forEach((g,i)=>{
    const item=dom('div',null,'guardField');
    item.append(text('条件 '+(i+1),g.name,v=>{g.name=v}),
      opt('条件值 '+(i+1),String(g.value),[['null','未知'],['true','满足'],['false','不满足']],v=>g.value=JSON.parse(v)),
      remove('条件',flow.guards,i));body.append(item)
   });
   section('迁移',()=>{flow.edges.push({source:'',event:'',target:'',guard:'',action:''});edit();
    body.querySelectorAll('.transitionRow')[flow.edges.length-1].querySelector('input').focus()});
   const cols={source:'起点',event:'事件',guard:'条件',action:'动作',target:'终点'};
   const th=dom('div',null,'transitionLabels');
   for(const v of Object.values(cols))th.append(dom('small',v));body.append(th);
   flow.edges.forEach((edge,i)=>{
    const item=dom('div',null,'transitionRow');
    for(const [field,title] of Object.entries(cols))
     item.append(text('第 '+(i+1)+' 条'+title,edge[field],v=>{edge[field]=v;diagram()}));
    item.append(remove('迁移',flow.edges,i));body.append(item)
   });
   diagram()
  }
  async function read(args={}){
   if(locked)return;
   pause(true);
   note.className='';note.textContent='正在核对…';
   try{
    const x=await api('library_procedure',{base,...args});
    if(!valid())return;
    if(x.candidates){
     candidates=x.candidates;pinned=x.docs;docs=pinned.slice();
     saved=x.flow?'运行流程::'+x.flow.name:null;
     flow=x.flow||{name:'',initial:'',states:[],guards:[],edges:[]};
     if(preferred&&!pinned.length&&candidates.includes(preferred)){pause(false);return read({docs:[preferred]})}
    }else{
     docs=args.docs||[];flow=x.flow;report.replaceChildren();issues(report,x)
    }
    edit();reviewing(false);
    note.textContent='支持逐步回放。只有资料中明确给出的语句会绑定原文。'
   }catch(e){fail(e)}
   finally{pause(false);if(!flow)go.disabled=true}
  }
  area.append(side,body);footer.append(note,replay,again,go);dialog.replaceChildren(title,area,proof,footer);
  reviewing(false);dialog.showModal();read()
 }
 $('openProcedure').onclick=()=>open();
 return {open,get busy(){return writing},stale(){if(dialog.open&&!writing){close();status('流程预览已过期，请重新核对。',true)}}}
}
