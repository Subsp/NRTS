// Show the machine, its verification status and the cited text in the same scope.
export function flowNavigation(v,nav,{by,group,button,dom}){
 const f=v.flowReview;
 by("tree-title").textContent="行为流程";
 if(v.flowInput){
  group(nav,"本次描述");
  dom("p","change-range",v.flowInput.total+" 句待核对",nav);
  if(v.flowInput.first>1)button(nav,"上一组","plain","back");
  if(v.flowInput.last<v.flowInput.total)button(nav,"下一组","plain","go");
  button(nav,"取消","plain","back");
  return
 }
 if(!f){
  group(nav,"当前回放");
  for(const item of v.nodes){
   const row=dom("div",item.focus?"progress-item current":"progress-item",item.name,nav);
   row.title=item.name;
   if(item.focus)row.setAttribute("aria-current","step")
  }
  if(v.replay?.groups>1){
   const {position,groups,present}=v.replay;
   dom("p","change-range","第 "+position+" / "+groups+" 组",nav);
   if(position>1)button(nav,"上一组状态","plain","back");
   if(position<groups)button(nav,"下一组状态","plain","go");
   if(!present)button(nav,"回到当前状态","plain","back")
  }
  group(nav,"核对轨迹");
  button(nav,"回退一步","plain","back");
  button(nav,"检查可达性","plain","go");
  button(nav,"重新开始","plain","back");
  return
 }
 group(nav,"本次预览");
 dom("p","change-range",f.states+" 个状态 · "+f.edges+" 条迁移",nav);
 if(f.mode!=="graph"||f.deltaPage)button(nav,"返回预览","plain","back");
 if(f.mode==="graph"&&f.groups>1){
  dom("p","change-range","第 "+f.position+" / "+f.groups+" 组",nav);
  if(f.position>1)button(nav,"上一组","plain","back");
  if(f.position<f.groups)button(nav,"下一组","plain","go")
 }
 if(f.problems&&f.mode!=="problems")button(nav,"查看待查项","plain","source");
 if(f.mode==="problems"){
  if(v.omitted){
   button(nav,"上一组","plain","back");
   button(nav,"下一组","plain","go")
  }
  for(const item of v.nodes)button(nav,{title:item.tag+"原文",say:"查看"+item.tag+"原文"},"plain","source")
 }
 if(f.unusedPage&&!f.manual){
  group(nav,"按条件核对");
  for(const n of v.nodes)button(nav,{title:n.name,say:"核对条件"+n.name+"的依据"},"plain","source")
 }
 if(f.mode==="graph"&&v.links.length){
  group(nav,"按事件核对");
  for(const item of v.links){
   const title=item.ordinal+" · "+item.label;
   if(!f.manual)button(nav,{title,say:item.inquiry},"plain","source");
   else dom("div","progress-item",title,nav)
  }
 }
 button(nav,"取消","plain","back")
}

export function flowHeader(v,tabs,bar,heading,dom){
 const f=v.flowReview;
 dom("strong","current-tab",v.flowInput?"核对描述":f?"流程预览":"状态回放",tabs);
 dom("small","",v.flowInput?"未生成修改":f?(f.eligible?"尚未写入":"不能写入"):v.temporaryGuards?"临时条件 · 未改工程 · 不控制设备":"模型回放 · 不控制设备",tabs);
 if(f){
  const count=f.changeCount||0;
  const note=count?"共 "+count+" 项变动":"初始状态　"+f.initial;
  const n=dom("strong","flow-difference",note,bar);
  n.title=note;
  const warnings=[[f.problems,"项待查"],[f.unknown,"项条件未知"],[f.unreachable,"个状态缺路径"],[f.unused,"项条件未使用"]]
   .filter(([n])=>n>0).map(([n,text])=>n+" "+text);
  if(warnings.length)dom("small","flow-count",warnings.join(" · "),bar)
 }else if(v.flowInput){
  dom("small","","只需更正有歧义的句子",bar)
 }else{
  const current=v.nodes.find(n=>n.focus);
  if(v.replay)dom("strong","","当前状态　"+v.replay.current+(v.replay.present?"":" · 在其他组"),bar);
  else if(current)dom("strong","","当前状态　"+current.name,bar);
  const stop=v.replay?.stop;
  if(stop){
   const title="在“"+stop.event+"”停步 · "+stop.reason;
   const badge=dom("strong","replay-stop",title,bar);
   badge.title=title;
   badge.dataset.reason=stop.status
  }
  if(v.temporaryGuards?.length){
   const guards=v.temporaryGuards.map(g=>g.name+" "+(g.value?"真":"假"));
   const label=dom("small","flow-count","假设　"+guards[0]+(guards.length>1?" 等 "+guards.length+" 项":""),bar);
   label.title=guards.join("　")
  }
  if(v.trajectoryCheck){
   const t=v.trajectoryCheck;
   const badge=dom("strong","trial-status",t.label+" · "+t.name,bar);
   badge.dataset.verdict=t.status;
   badge.title="单条轨迹试算 · "+t.name+" · "+t.label;
  }else if(!stop&&v.traceStatus)dom("small","replay-recent",v.traceStatus,bar)
 }
 dom("h1","",v.title,heading);
 if(v.replay?.groups>1)dom("small","","第 "+v.replay.position+" / "+v.replay.groups+" 组",heading);
 if(f?.mode==="graph"&&f.groups>1)dom("small","","第 "+f.position+" / "+f.groups+" 组",heading)
}

export function flowDetails(v,title,box,{dom,table}){
 const f=v.flowReview;
 if(v.flowInput){
  dom("strong","","下一步",title);
  dom("p","change-sources","告诉我哪句需要改动，以及正确的完整说法。",box);
  return
 }
 if(f?.difference?.length){
  dom("strong","","变动对照",title);
  const range=f.difference.length===f.changeCount?"共 "+f.changeCount+" 项":"本组 "+f.difference.length+" 项 · 共 "+f.changeCount+" 项";
  dom("small","",range+(f.manual?"":" · "+f.citations+" 处引用"),title);
  const rows=f.difference.map((r,i)=>({
   id:"flow-delta-"+i,say:null,cells:[r.kind+" · "+r.name,r.before??"未声明",r.after??"移除"]
  }));
  const t=table(v,["变动项","当前草稿","提议"],rows,box);
  t.classList.add("flow-changes");
  for(const [i,row] of [...t.tBodies[0].rows].entries()){
   const r=f.difference[i];
   row.dataset.change=r.verb;
   row.title=r.label
  }
  return
 }
 if(f?.unusedPage){
  dom("strong","","独立条件",title);
  dom("p","change-sources","当前没有迁移引用这些条件。它们不会改变可达性和回放结果。",box);
  return
 }
 if(f?.mode==="problems"||v.focusFact){
  dom("strong","",v.focusFact?"正在核对的内容":"保留分歧",title);
  dom("p","change-sources",v.focusFact||"可按序号核对原行，待查描述不会自动变成已确认的迁移。",box);
  return
 }
 if(v.trajectoryCheck){
  const t=v.trajectoryCheck;
  dom("strong","","单条轨迹试算",title);
  dom("small","",t.location||"按指定观测映射",title);
  table(v,["观测","指标","目标","结果"],t.observations.map((r,i)=>({
   id:"measure-"+i,say:null,cells:[r.name,r.metric,r.target||"—",r.value]
  })),box);
  dom("p","change-sources",t.note,box);
  return
 }
 dom("strong","","状态迁移",title);
 const overview=f?(f.manual?"依据为本次对话":f.records+" 条原始记录 · "+f.citations+" 处引用"):
  v.replay?.steps?"按声明排列 · 动作仅记录":"动作仅记录";
 dom("small","",overview,title);
 if(!v.links.length){
  dom("p","change-sources","这组状态尚未关联可展示的迁移。",box);
  return
 }
 table(v,[v.replay?"事件（声明序号）":"事件","状态变化","条件","动作"],v.links.map(e=>({
  id:e.id,say:f?.manual?null:e.inquiry,
  cells:[(e.ordinal?e.ordinal+" · ":"")+e.label,
         v.nodes.find(n=>n.id===e.a).name+" → "+v.nodes.find(n=>n.id===e.b).name,
         e.condition||"—",e.action||"—"]
 })),box);
 // Only the active state is selected. A past transition is part of the
 // trace, even when that transition's guard is no longer enabled.
 const items=box.querySelectorAll("tbody tr");
 for(const [i,link] of v.links.entries()){
  items[i].dataset.tone=link.tone||"";
  if(link.recent)items[i].dataset.recent="true";
  if(link.atStop||link.traversal){
   const seen=link.traversal;
   const step=link.atStop?"停步":seen.count>2?seen.count+"次 · 最近第"+seen.last+"步":
    "第"+(seen.count===2?seen.first+"、":"")+seen.last+"步";
   if(link.atStop)items[i].dataset.stopped="true";
   items[i].title=link.atStop?v.replay.stop.reason:seen.count+" 次经过 · 首次第 "+seen.first+" 步 · 最近第 "+seen.last+" 步";
   const label=items[i].querySelector(".label");
   if(label)label.prepend(dom("small","trace-step",step))
  }
 }
 const latest=v.links.findIndex(e=>e.recent),stopped=v.links.findIndex(e=>e.atStop);
 const index=stopped>=0?stopped:latest>=0?latest:v.links.findIndex(e=>e.tone==="undecided");
 if(v.replay){
  const stop=v.replay.stop;
  const mini=dom("div","replay-point","",box);
  if(stop){
   dom("strong","",stop.event+"未执行",mini);
   dom("span","",stop.reason+(stop.related>stop.onPage?" · 另有相关迁移在其他组":""),mini)
  }else if(latest>=0){
   const step=v.links[latest];
   dom("strong","","第 "+step.traversal.last+" 步 · "+step.label,mini);
   dom("span","",step.action?"记录动作 · "+step.action:"没有附加动作",mini)
  }else{
   dom("strong","",v.replay.steps?"最近一步在其他组":"尚未发生迁移",mini);
   dom("span","","本组 "+v.links.length+" 条声明",mini)
  }
 }
 if(index>=0){
  const row=items[index];
  const over=row.getBoundingClientRect().bottom-box.getBoundingClientRect().bottom;
  if(over>0)box.scrollTop=over+1
 }
}

export function flowActions(v,data){
 const r=v.flowReview,actions=[];
 const add=word=>actions.push({title:word,say:word});
 if(!r){
  if(v.flowInput?.last<v.flowInput?.total)add("下一组");
  add("取消");
  return actions
 }
 if(r.mode!=="graph")add("返回预览");
 else if(r.unseen)add(r.position<r.groups?"下一组":"上一组");
 else if(data.pending&&data.confirmation)add(data.confirmation);
 add("取消");
 return actions
}
