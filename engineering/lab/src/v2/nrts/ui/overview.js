'use strict';
function initOverview(){
 const modal=$('mapDesk'),g=$('systemGraph'),side=$('mapInfo'),facet=$('mapFacet'),query=$('mapSearch');
 const start=$('routeStart'),end=$('routeEnd'),mode=$('routeMode'),bar=$('mapRoute');
 const choices={structure:'结构',physical:'物理设计',electrical:'电气',mechanical:'机械',optical:'光学',
  thermal:'热学',fluid:'流体',software:'软件',communication:'通信',function:'功能',data:'数据',
  energy:'能量',interface:'接口',flow:'有向流',requirement:'需求及约束',behavior:'行为'};
 const labels={contains:'包含',owns:'所属',references:'引用',flow:'有向流',connection:'结构连接',
  internal:'器件内通路',boundary:'跨层',membership:'焊盘归网',interface:'接口'};
 const dims={contains:'#59717a',owns:'#668a9a',references:'#a4a7d7',interface:'#79b6ff',
  connection:'#73cec5',membership:'#e8b84c',flow:'#f29ec9',boundary:'#81d4ca',internal:'#e8b84c'};
 let model,base,focus,epoch=0,drag,box,home,nodeEls,edgeEls,route,step=0;
 const name=id=>title(items.get(id)),path=id=>items.get(id)?.path||name(id);
 const trim=(s,n)=>[...s].length<=n?s:[...s].slice(0,n-1).join('')+'…';
 const active=n=>n===epoch&&modal.open&&state.revision===base;
 const report=t=>$('mapStatus').textContent=t;
 const setBox=r=>{box=r;g.setAttribute('viewBox',r.join(' '))};
 const reset=()=>{if(home)setBox([...home])};
 const button=(to,text,fn,cls='choice')=>{
  const b=dom('button',text,cls);b.onclick=fn;to.append(b);return b
 };
 const matches=(id,text)=>[path(id),name(id),items.get(id)?.externalId,items.get(id)?.displayModel]
  .some(x=>x?.toLowerCase().includes(text.toLowerCase()));
 function exit(id){
  if(!items.has(id)||!modal.open||base!==state.revision)return;
  modal.close();$('search').value='';tab='detail';select(id)
 }
 function highlight(id){
  const neighbours=new Set([id]);
  const hot=[];
  for(const [el,r] of edgeEls){
   const on=[r.left,r.right,r.id,r.a,r.b].includes(id);
   if(on){neighbours.add(r.left);neighbours.add(r.right);hot.push(el)}
  }
  const dim=id&&([...nodeEls.keys()].includes(id)||hot.length);
  for(const [el] of edgeEls){el.classList.toggle('soft',!!dim&&!hot.includes(el));el.classList.toggle('hot',hot.includes(el))}
  for(const [key,el] of nodeEls){el.classList.toggle('soft',!!dim&&!neighbours.has(key));el.classList.toggle('hot',key===id)}
 }
 function interactive(el,id,pick){
  el.setAttribute('role','button');el.setAttribute('tabindex','0');el.dataset.key=id;
  el.setAttribute('aria-label',path(id));svg(el,'title',{},path(id));
  el.onclick=()=>{if(!drag?.moved)pick()};
  el.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();pick()}};
  el.onpointerenter=()=>{if(!drag)highlight(id)};
  el.onpointerleave=()=>highlight(route?route[step]?.id:focus)
 }
 function render(nodes,links,pick,linear=false){
  g.replaceChildren();nodeEls=new Map();edgeEls=new Map();
  const marker=svg(svg(g,'defs'),'marker',{id:'flowTip',viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:7,markerHeight:7,orient:'auto-start-reverse'});
  svg(marker,'path',{d:'M0 0 L10 5 L0 10 Z',fill:dims.flow});
  if(!nodes.length){
   home=[0,0,850,420];reset();
   svg(g,'text',{x:425,y:195,'text-anchor':'middle',fill:'#b8cdcc','font-size':18},'该视图尚无显式建模的对象或关系');
   return
  }
  const n=nodes.length,cols=Math.min(n,linear?3:Math.max(2,Math.ceil(Math.sqrt(n*1.05))));
  const rows=Math.ceil(n/cols),sx=linear?335:270,sy=linear?162:153,W=202,H=80;
  const pos=new Map(),count=new Map();
  for(const [i,id] of nodes.entries()){
   const row=Math.floor(i/cols),col=row%2?cols-1-i%cols:i%cols;
   pos.set(id,[col*sx+sx/2,row*sy+sy/2])
  }
  home=[-14,-14,cols*sx+28,rows*sy+28];reset();
  for(const link of links){
   if(!pos.has(link.left)||!pos.has(link.right))continue;
   const [x1,y1]=pos.get(link.left),[x2,y2]=pos.get(link.right);
   const dx=x2-x1,dy=y2-y1;
   const code=[link.left,link.right].sort().join('/');
   const j=count.get(code)||0;count.set(code,j+1);
   const color=statusColor[link.status]||dims[link.role]||'#73cec5',dotted=['contains','owns','references'].includes(link.role);
   const edge=svg(g,'g',{'data-role':link.role});edgeEls.set(edge,link);
   const offset=j%2?-(j+1)*7:j*7;
   let d,mx=(x1+x2)/2,my=(y1+y2)/2;
   if(dx===0&&dy===0){
    d='M'+(x1+48)+' '+(y1-H/2)+' c 0 -50 -96 -50 -96 0';my=y1-H/2-38;
   }else{
    const wide=Math.abs(dx)/W>=Math.abs(dy)/H;
    const a=wide?Math.sign(dx)*W/2:offset,b=wide?offset:Math.sign(dy)*H/2;
    const x=x1+a,y=y1+b,u=wide?x2-a:x2+a,v=wide?y2+b:y2-b;
    const long=Math.abs(dx)>sx||Math.abs(dy)>sy;
    if(wide&&long){
     my=y1+Math.sign(dy||1)*(H/2+20)+offset;
     d='M'+x+' '+y+' C'+(x+Math.sign(dx)*25)+' '+y+' '+x+' '+my+' '+(x+Math.sign(dx)*36)+' '+my+' H'+(u-Math.sign(dx)*32)+' Q'+(u-Math.sign(dx)*20)+' '+my+' '+u+' '+v;
    }else if(!wide&&long){
     mx=x1+Math.sign(dx||1)*(W/2+16)+offset;
     d='M'+x+' '+y+' Q'+mx+' '+(y+Math.sign(dy)*5)+' '+mx+' '+(y+Math.sign(dy)*25)+' V'+(v-Math.sign(dy)*28)+' Q'+mx+' '+v+' '+u+' '+v;
    }else{
     mx=(x+u)/2;my=(y+v)/2;
     d=wide?'M'+x+' '+y+' C'+mx+' '+y+' '+mx+' '+v+' '+u+' '+v:'M'+x+' '+y+' C'+x+' '+my+' '+u+' '+my+' '+u+' '+v
    }
   }
   const stroke=svg(edge,'path',{d,fill:'none',stroke:color,'stroke-width':dotted?1.6:2.4,'stroke-dasharray':dotted?'6 5':'none'});
   if(link.role==='flow')stroke.setAttribute('marker-end','url(#flowTip)');
   svg(edge,'path',{d,stroke:'transparent',fill:'none','stroke-width':11,style:'stroke:transparent;stroke-width:11px'});
   if(linear||link.role==='flow'||link.role==='interface'){
    if(link.status)edge.dataset.verdict=link.status;
    const label=statusLabel[link.status]||labels[link.role]||'连接';
    svg(edge,'rect',{x:mx-38,y:my-12,width:76,height:24,rx:4,fill:'#151a1e',stroke:color});
    svg(edge,'text',{x:mx,y:my+4,'text-anchor':'middle','font-size':12,fill:color},label)
   }
   interactive(edge,link.id,()=>pick(link.id));
   edge.setAttribute('aria-label',labels[link.role]+' · '+path(link.left)+' / '+path(link.right)+' · '+name(link.id))
  }
  for(const id of nodes){
   const [x,y]=pos.get(id),e=items.get(id);
   const block=svg(g,'g',{class:'point',transform:'translate('+(x-W/2)+' '+(y-H/2)+')'});
   nodeEls.set(id,block);interactive(block,id,()=>pick(id));
   const parent=items.get(e.owner);
   svg(block,'rect',{width:W,height:H,rx:6,fill:'#20292e',stroke:'#607780'});
   svg(block,'path',{class:'cap',d:'M1 33V7Q1 1 7 1H195Q201 1 201 7V33Z',fill:'#33424a'});
   svg(block,'path',{d:'M17 9L10 13V21L17 25L24 21V13ZM10 13L17 17L24 13M17 17V25',fill:'none',stroke:'#f3c642','stroke-width':1.4,'stroke-linejoin':'round'});
   const heading=svg(block,'text',{x:31,y:22,'font-weight':600,'font-size':15},trim(name(id),20));
   const line=svg(block,'text',{x:13,y:51,'font-size':12,style:'fill:#d5e2e5'},trim(e.kind==='port'?'端口 · '+name(e.owner):types[e.kind]||e.metaclass||e.kind,23));
   const detail=svg(block,'text',{x:13,y:69,'font-size':12,style:'fill:#acc0c5'},trim(e.displayModel||e.dimension||parent?.name||e.file||'',24));
   for(const t of [heading,line,detail]){
    const chars=Array.from(t.textContent);
    while(chars.length&&t.getComputedTextLength()>W-13-Number(t.getAttribute('x'))){chars.pop();t.textContent=chars.join('')+'…'}
   }
  }
  highlight(linear?route[step]?.id:focus)
 }
 function info(id){
  focus=id;side.replaceChildren();highlight(focus);
  const el=items.get(id);
  if(!el){side.append(dom('h2',choices[facet.value]),dom('p','选择图中对象或检索名称。'));return}
  side.append(dom('small',el.metaclass),dom('h2',name(id)),dom('p',path(id)));
  const visible=nodeEls.has(id)||[...edgeEls.values()].some(r=>[r.id,r.a,r.b].includes(id));
  if(!visible)side.append(dom('p','保留选区 · 当前视图无直接记录或已折叠。','danger'));
  button(side,'在工作台检查',()=>exit(id),'primary');
  const keys=[...new Set([...(model.domains[id]||[]),...model.links.filter(r=>[r.left,r.right,r.id].includes(id)).flatMap(r=>r.facets)])];
  if(keys.length){
   const list=dom('div',null,'row');side.append(dom('h3','相关视图'),list);
   for(const key of keys)button(list,choices[key],()=>{facet.value=key;show()},'')
  }
  if(['part','port'].includes(el.kind)){
   const row=dom('div',null,'row');side.append(dom('h3','端点追踪'),row);
   for(const [field,text] of [[start,'设为起点'],[end,'设为终点']])
    button(row,text,()=>{bar.hidden=false;field.value=id;reset()},'')
  }
  const related=[...edgeEls.values()].filter(r=>[r.left,r.right,r.id,r.a,r.b].includes(id));
  side.append(dom('h3','当前关系 · '+related.length));
  more(side,related,r=>{
   const peer=r.left===id?r.right:r.left;
   button(side,(labels[r.role]||r.role)+' · '+name(peer)+' / '+name(r.id),()=>info(id===r.id?peer:r.id))
  });
  const ports=state.elements.filter(p=>p.kind==='port'&&p.owner===id);
  if(ports.length)side.append(dom('h3','端口 · '+ports.length));
  more(side,ports,p=>button(side,name(p.id),()=>info(p.id)));
  if(el.owner&&items.has(el.owner))button(side,'↑ '+name(el.owner),()=>info(el.owner));
  if(el.kind==='connection')
   for(const p of [el.left,el.right])button(side,path(p),()=>info(p))
 }
 function show(){
  if(!model)return;epoch++;route=null;query.value='';
  const key=facet.value,subset=model.links.filter(r=>r.facets.includes(key));
  const ids=new Set();
  if(key==='structure')for(const e of state.elements)if(e.kind==='part')ids.add(e.id);
  for(const [id,ds] of Object.entries(model.domains))if(ds.includes(key)&&items.get(id)?.kind!=='port')ids.add(id);
  const relations=subset.map(r=>{
   ids.add(r.left);ids.add(r.right);
   const e=items.get(r.id);
   return {...r,a:e?.left,b:e?.right}
  });
  const omit=new Set();
  if(ids.size>130){
   for(const id of ids)if(['Component','Net','Pad'].includes(model.roles[id]))omit.add(id)
  }
  const keep=new Set([...ids].filter(id=>!omit.has(id)).slice(0,180));
  const list=relations.filter(r=>keep.has(r.left)&&keep.has(r.right)).slice(0,620);
  // Order adjacent objects together within the grid. Never collapse an edge onto a different identity.
  const near=new Map([...keep].map(id=>[id,new Set()]));
  for(const r of list){near.get(r.left).add(r.right);near.get(r.right).add(r.left)}
  const order=[],todo=new Set([...keep].sort((a,b)=>near.get(b).size-near.get(a).size||path(a).localeCompare(path(b))));
  function visit(id){
   if(!todo.delete(id))return;
   order.push(id);
   for(const n of [...near.get(id)].sort((a,b)=>near.get(a).size-near.get(b).size))visit(n)
  }
  while(todo.size)visit(todo.values().next().value);
  render(order,list,info);info(focus);
  report(choices[key]+'　'+order.length+' / '+ids.size+' 个对象 · '+list.length+' / '+relations.length+' 条关系　│　'+
    '未投影连接 '+model.omitted.length+' · 未绑定资料 '+model.unattached.length+
    (ids.size>keep.size?' · 部分对象已收起，可检索定位或进入版图全景':'')+
    '　│　虚线为从属或引用，实线为模型关系。实物适用性未知')
 }

 const statusLabel={violated:'违反',satisfied:'满足',undecided:'无法判定',not_applicable:'不适用'};
 const statusColor={violated:'#ff8b78',satisfied:'#76d4b9',undecided:'#f6cb72',not_applicable:'#b8bfce'};
 const why={
  no_profile:'未声明工况和参数角色。仅凭类型、名称或同一网络无法判断适用性。',
  ambiguous_path:'存在多个可能路径，无法确认单一路径负载。',non_terminal:'途中包含其他电源或负载。',
  series_not_declared:'尚未逐段声明串联通路。',branch_current_unknown:'存在分支，需要确认分流负载。',
  unprojected_endpoint:'存在未投影的端点。',not_dc_source_to_load:'起点与终点未声明为直流电源和用电端。',
  missing_rating:'本段缺少相应额定值或持续时间。',ambiguous_rating:'本段存在多个额定值，需要区分适用条件。',
  missing_input:'缺少当前工况的输入。不能借用电源铭牌或其他工况。',
  shaft_power_is_not_input:'轴输出功率无法直接换算为电输入功率。还需要同一工况的效率等依据。',
  ambiguous_input:'存在多个输入，需要区分工况。',nonpositive_or_unbound:'功率、电压、电流或时间非正或未知。',
  no_complementary_roles:'没有声明互补的接口参数。',missing_role:'缺少配对参数。',ambiguous_role:'同一参数存在多项取值。',
  demand_not_evaluated:'原生求值未给出可复查的电流。',unbound_or_indeterminate:'参数缺值或求值不确定。',
  incomplete_circuit:'存在未能建模的端点或接线，不能排除支路。请先核对待查行。',
  source_changed:'资料有变化。请先重新核验受影响的对象。',no_explicit_path:'结构通路不完整。',inconclusive:'搜索尚未覆盖全部可能路径。'
 };
 const phases={steady:'稳态',startup:'启动',stall:'堵转',design:'接口参数'};
 function phaseButtons(parent){
  const group=dom('div',null,'row');parent.append(group);
  for(const k of ['steady','startup','stall']){
   button(group,phases[k]+'核验',()=>study(k),'')
  }
 }
 function showValue(area,param,caption){
  const row=dom('div',null,'row');
  button(row,caption+'　'+(param.value||'未知'),()=>exit(param.id));
  for(const proof of param.evidence||[]){
   if(!state.library)continue;
   const label=state.library.boundNames?.[proof.doc]||proof.doc;
   const loc=proof.locator,place=loc.sheet?loc.sheet+' 第 '+loc.row+' 行':JSON.stringify(loc);
   button(row,'数值原行 · '+label+' · '+place,()=>shelf.citation({doc:proof.doc,sha256:proof.sha,index:proof.index,label}),'')
  }
  area.append(row)
 }
 async function study(phase,offset=0){
  if(!model)return;
  const n=++epoch,design=phase==='design';
  report('正在按当前修订重新解析角色并求值…');
  try{
   const r=await api(design?'study_interfaces':'study_series',design?{base,offset}:{base,start:start.value,end:end.value,phase});
   if(!active(n)||r.revision!==base)return;
   const rows=r.rows,summary=r.counts;
   side.replaceChildren();query.value='';
   side.append(dom('h3',phases[phase]+' · '+statusLabel[r.status]));
   if(!design){
    phaseButtons(side);
    if(r.demand)side.append(dom('h2','需求 '+r.demand));
    for(const p of r.inputs)showValue(side,p,name(p.id));
    if(r.expression){
     const proof=dom('details');proof.append(dom('summary','原生计算式'),dom('p',r.expression));side.append(proof)
    }
   }
   if(r.reason)side.append(dom('p',why[r.reason]||r.reason,'danger'));
   const controls=dom('div',null,'row');side.append(controls);
   button(controls,'查看总图',()=>show(),'');
   if(!design)button(controls,'返回路径',trace,'');
   if(offset)button(controls,'上一页',()=>study(phase,Math.max(0,offset-16)),'');
   if(r.next!=null)button(controls,'下一页',()=>study(phase,r.next),'');
   const note=design?'当前页 '+rows.length+' / '+r.total+' · 另有 '+r.unassessed+' 条未设配对规则':'仅核验已声明串联路径和指定工况';
   report(note+'　│　满足 '+(summary.satisfied||0)+' · 违反 '+(summary.violated||0)+' · 无法判定 '+(summary.undecided||0)+'　│　未核验实物');
   if(!rows.length){
    if(design){route=null;render([],[],exit)}
    side.scrollTop=0;return
   }
   const labelsFor=rows.map(r=>({...r,role:r.role||'connection'}));
   route=labelsFor;step=0;
   const nodes=[...new Set(rows.flatMap(r=>[r.left,r.right]))];
   const desc=dom('article',null,'assessment'),buttons=[];
   side.append(desc);
   function review(i){
    step=i;const row=rows[i];
    buttons.forEach((b,k)=>b.setAttribute('aria-pressed',i===k));
    desc.replaceChildren(dom('strong',(choices[row.domain]||labels[row.role]||'连接')+' · '+name(row.id)));
    desc.append(dom('small',path(row.left)+' ↔ '+path(row.right)));
    if(row.reason)desc.append(dom('p',why[row.reason]||row.reason,'danger'));
    for(const p of row.parameters){
     showValue(desc,p,name(items.get(p.id).owner)+' / '+name(p.id))
    }
    const proof=dom('details');proof.append(dom('summary','逐项核验依据'));
    for(const entry of row.checks||[]){
     proof.append(dom('p',statusLabel[entry.status]+'　'+(entry.expression||why[entry.reason]||entry.reason)))
    }
    if(row.checks?.length)desc.append(proof);
    button(desc,'定位连接',()=>exit(row.id),'');
    highlight(row.id)
   }
   function pick(id){
    const i=rows.findIndex(x=>x.id===id);
    if(i<0){exit(id);return}
    review(i);side.scrollTop=0
   }
   rows.forEach((row,i)=>{
    const b=button(side,(offset+i+1)+'　'+name(row.id)+' · '+statusLabel[row.status],()=>{review(i);side.scrollTop=0},'routeStep');
    b.dataset.verdict=row.status;b.style.borderLeft='4px solid '+statusColor[row.status];
    buttons.push(b)
   });
   render(nodes,labelsFor,pick,true);
   review(Math.max(0,rows.findIndex(x=>x.status==='violated')));side.scrollTop=0
  }catch(e){if(active(n))report('核验未完成 · '+e.message)}
 }
 function results(result,index=0){
  side.replaceChildren();query.value='';step=0;
  const paths=result.paths;
  const roleText={no_explicit_continuation:'没有下一段显式连接',payload_not_proven:'传输内容未对齐',hop_limit:'达到步数上限'};
  side.append(dom('strong',paths.length?'找到 '+paths.length+' 条路径':'未找到有依据的完整路径'));
  if(result.truncated)side.append(dom('p','达到搜索或展示上限，仍可能有其他路径。'));
  if(result.missingPorts.length)side.append(dom('p','对象无直接声明的端口，请进入下级部件选取端口。'));
  report('仅核对设计模型 · '+result.branches.length+' 处分支记录 · '+result.omitted+' 条未投影 · '+result.withoutQuotes+
    ' 条缺引文被排除　│　结构连接不提供方向或实物适用性');
  if(paths.length){
   const row=dom('div',null,'row');
   if(paths.length>1){
    for(let i=0;i<paths.length;i++)button(row,'路径 '+(i+1),()=>results(result,i),'').setAttribute('aria-pressed',i===index);
    side.append(row)
   }
   route=paths[index];
   const nodes=[route[0].start.id,...route.map(r=>r.end.id)];
   const links=route.map(r=>({...r,left:r.start.id,right:r.end.id}));
   const desc=dom('div'),buttons=[];
   const pick=id=>{
    const i=route.findIndex(r=>r.id===id);
    if(i<0){
     desc.replaceChildren(dom('p',path(id)));
     button(desc,'检查端口',()=>exit(id));highlight(id);return
    }
    step=i;const r=route[i];
    buttons.forEach((b,j)=>b.setAttribute('aria-pressed',i===j));
    desc.replaceChildren(dom('h3',name(r.id)),dom('p',r.path),dom('p',r.file+' · '+r.evidenceCount+' 处引文'));
    for(const proof of r.evidence){
     const label=state.library?.boundNames?.[proof.doc]||proof.doc;
     const loc=proof.locator,place=loc.sheet?loc.sheet+' 第 '+loc.row+' 行':JSON.stringify(loc);
     if(state.library)button(desc,'核对原行 · '+label+' · '+place,()=>shelf.citation(
        {doc:proof.doc,sha256:proof.sha,index:proof.index,label}));
     else desc.append(dom('small',label+' · '+place))
    }
    button(desc,'检查此段',()=>exit(r.id));
    highlight(id)
   };
   side.append(dom('h3',route.length+' 段 · '+(mode.value==='flow'?'按声明方向':'结构方向未知')),desc);
   if(mode.value==='structure')phaseButtons(side);
   for(const [i,r] of route.entries()){
    const b=button(side,(i+1)+'　'+labels[r.role]+' · '+name(r.id),()=>pick(r.id),'routeStep');
    b.append(dom('small',path(r.start.id)+(mode.value==='flow'?' → ':' ↔ ')+path(r.end.id)));buttons.push(b)
   }
   render(nodes,links,pick,true);pick(route[0].id);
  }else{
   route=null;
   render([result.start,result.end],[],exit);
   side.append(dom('p','只依据已建模关系判断。未找到路径也不能证明实物断开。'));
  }
  if(result.stops.length)side.append(dom('h3','断点与分支末端'));
  for(const stop of result.stops)
   button(side,path(stop.port)+' · '+roleText[stop.reason],()=>exit(stop.port));
  if(result.branches.length)side.append(dom('h3','可选分支'));
  for(const b of result.branches)button(side,path(b.port)+' · '+b.choices+' 个方向',()=>exit(b.port));
  side.scrollTop=0
 }
 async function trace(){
  const n=++epoch;
  if(!start.value||!end.value||start.value===end.value){report('请选择两个不同的端点或部件');return}
  report('正在逐段追踪…');
  try{
   const result=await api('model_route',{base,start:start.value,end:end.value,mode:mode.value,requireQuotes:$('routeQuoted').checked});
   if(active(n))results(result)
  }catch(e){if(active(n)){show();report('追踪未完成 · '+e.message)}}
 }
 async function open(id=selected,key='structure',pair=null){
  const n=++epoch;base=state.revision;model=null;focus=id;route=null;
  side.replaceChildren();g.replaceChildren();bar.hidden=!pair;facet.value=key;$('routeQuoted').checked=false;
  mode.value=pair?.mode||'structure';
  if(!modal.open)modal.showModal();
  report('正在核对语义投影…');
  try{
   const r=await api('model_facets',{base});
   if(!active(n))return;
   model=r;
   const opts=state.elements.filter(e=>['part','port'].includes(e.kind)&&!['Net','Pad'].includes(r.roles[e.id]));
   for(const el of [start,end]){
    const fragment=document.createDocumentFragment();
    fragment.append(new Option(el===start?'选择起点':'选择终点',''));
    for(const e of opts)fragment.append(new Option(e.path,e.id));
    el.replaceChildren(fragment)
   }
   show();
   if(pair){start.value=pair.start;end.value=pair.end;await trace()}
  }catch(e){if(active(n))report('无法投影 · '+e.message)}
 }
 facet.replaceChildren(...Object.entries(choices).map(([v,t])=>new Option(t,v)));
 facet.onchange=show;$('mapFit').onclick=reset;
 $('openMap').onclick=()=>open();$('closeMap').onclick=()=>modal.close();
 modal.onclose=()=>{epoch++;model=null;route=null;g.replaceChildren();side.replaceChildren()};
 $('mapTrace').onclick=()=>{bar.hidden=false;if(!start.value&&focus)start.value=focus;reset()};
 $('backMap').onclick=()=>{bar.hidden=true;show()};
 $('traceNow').onclick=trace;
 $('mapAssess').onclick=()=>study('design');
 for(const field of [start,end,mode,$('routeQuoted')])field.onchange=()=>{epoch++;show();report('追踪条件已改变，请重新计算')};
 query.oninput=()=>{
  if(!model)return;
  epoch++;const q=query.value.trim();
  if(!q){show();return}
  const hits=state.elements.filter(e=>matches(e.id,q));
  side.replaceChildren(dom('strong','全部视图 · '+hits.length+' 项'));
  more(side,hits,e=>button(side,e.path,()=>{focus=e.id;show()}))
 };
 g.onwheel=e=>{
  if(!box)return;
  e.preventDefault();const z=e.deltaY>0?1.2:1/1.2;
  if(box[2]*z<220||box[2]*z>home[2]*2)return;
  const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(g.getScreenCTM().inverse());
  setBox([p.x+(box[0]-p.x)*z,p.y+(box[1]-p.y)*z,box[2]*z,box[3]*z])
 };
 g.onpointerdown=e=>{
  if(!box||e.button!==0)return;
  drag={x:e.clientX,y:e.clientY,box:[...box],scale:g.getScreenCTM().a};
  if(!e.target.closest('[role=button]'))g.setPointerCapture(e.pointerId)
 };
 g.onpointermove=e=>{
  if(!drag||!(e.buttons&1))return;
  const x=e.clientX-drag.x,y=e.clientY-drag.y;
  if(Math.hypot(x,y)>5)drag.moved=true;
  if(drag.moved)setBox([drag.box[0]-x/drag.scale,drag.box[1]-y/drag.scale,...drag.box.slice(2)])
 };
 g.onpointerup=()=>setTimeout(()=>{drag=null},0);g.onpointercancel=()=>{drag=null};
 return {open,
  async investigate(diagram){
   if(diagram.kind==='channels'){await open();if(modal.open)await study('design')}
   else if(diagram.kind==='focus')await open(diagram.focus,diagram.facet);
   else if(['route','series'].includes(diagram.kind)){
    await open(diagram.start,'structure',diagram);
    if(modal.open&&diagram.kind==='series'&&start.value===diagram.start&&end.value===diagram.end)await study(diagram.phase)
   }
  }
 }
}
