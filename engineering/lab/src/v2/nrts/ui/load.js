// The chat and direct inspection share the same checked path and input identities.
const baseline="回到设计值",path="回到路径";
const source=entry=>(entry.assumed?"原设计的":"")+entry.label+"的原文";

export function loadNav(v,nav,{by,group,button,dom}){
 const r=v.loadReview;
 by("tree-title").textContent=r.phase+"核验";
 group(nav,"当前工作区");
 button(nav,"返回图面","plain","back");
 if(r.mode!=="route")button(nav,path,"plain","go");
 if(r.temporary)button(nav,baseline,"plain","back");
 if(r.inputs.length){
  group(nav,r.temporary?"试算条件":"设计输入");
  for(const entry of r.inputs){
   const subject=entry.label+" "+entry.value;
   dom("div","progress-item",subject,nav).title=subject;
   if(entry.assumed)dom("small","load-flag","本次假设",nav)
  }
 }
 if(r.total){
  group(nav,"设计工况");
  for(const label of ["稳态","启动","堵转"]){
   const b=button(nav,{title:label,say:label+"呢"},"plain","go");
   if(r.phase===label&&!r.temporary)b.classList.add("picked")
  }
 }
}

export function loadHeader(v,tabs,bar,heading,{button,dom}){
 const r=v.loadReview;
 dom("strong","current-tab",r.temporary?"临时试算":r.phase+"核验",tabs);
 dom("small","",r.temporary?"未改工程 · 实物未核实":"设计声明 · 实物未核实",tabs);
 if(r.mode==="route"&&r.total){
  dom("strong","",v.note,bar)
 }else dom("strong","",r.mode==="quote"?(r.subject||"核对原文"):r.phase+"需求 "+r.demand,bar);
 if(r.total){
  dom("b","fit-warn","超限 "+r.violated,bar);
  dom("b","fit-open","未知 "+r.gaps,bar)
 }else dom("b","fit-open","未核实",bar);
 dom("h1","",v.title,heading).title=v.title
}

export function inputDetails(v,title,box,{dom,table}){
 const r=v.loadReview;
 dom("strong","",r.mode==="quote"?"核对原文":"核对输入",title);
 dom("small","",r.mode==="quote"?(r.subject||r.phase):r.phase+" · "+r.demand,title);
 if(r.inputs.length)table(v,["参数","本次数值","取值依据","资料"],r.inputs.map(x=>({
  id:x.parameter||x.role,say:source(x),
  cells:[x.label,x.value,x.assumed?"临时假设":x.parameter?"设计声明":"未知",
         x.assumed?"查看原设计":x.citations?x.citations+" 处":"缺原行"]
 })),box);
 else dom("p","change-sources","未能确认唯一的串联路径或负载输入。",box)
}

export function loadChoices(v){
 const r=v.loadReview,actions=[];
 if(r.mode!=="route")actions.push(path);
 if(r.temporary)actions.push(baseline);
 if(r.mode==="route"&&r.total){
  const start=v.links[0]?.step,end=v.links[v.links.length-1]?.step;
  if(start>1)actions.push("上一组");
  if(end<r.total)actions.push("下一组");
  if(!actions.length||r.violated||r.gaps)actions.push("为什么")
 }
 if(!actions.length)actions.push("返回图面");
 return actions.map(s=>({say:s,title:s}))
}

// The underlying path and statuses belong to one validated calculation. Keeping
// only a short index around the selected link also works for a 24-segment route.
export function drawLoadSegment(surface,v,dom){
 const review=v.loadReview,s=review.segment;
 const frame=dom("section","load-section",null,surface);
 const board=dom("div","load-board",null,frame);
 const line=dom("header","load-index",null,board);
 dom("strong","",review.phase+"通路",line);
 dom("span","","第 "+review.step+" / "+review.total+" 段",line);
 const group=dom("ol","load-strip",null,line);
 for(const item of s.nearby){
  const cell=dom("li","",null,group);
  cell.dataset.status=item.status;
  if(item.step===review.step)cell.setAttribute("aria-current","step");
  const label={satisfied:"满足",violated:"违反",undecided:"待核"}[item.status]||"待核";
  cell.title="第 "+item.step+" 段 · "+item.name+" · "+label;
  cell.setAttribute("aria-label",cell.title);
  dom("span","",item.step,cell)
 }
 const [first,last]=s.ends;
 const shared=first.owner&&first.owner===last.owner;
 const enclosure=shared?dom("article","load-internal",null,board):board;
 if(shared){
  enclosure.dataset.owner=first.owner;
  const label=dom("header","",null,enclosure);
  dom("strong","",first.part,label);
  if(first.model)dom("span","load-model",first.model,label)
 }
 const path=dom("div","load-span",null,enclosure);
 path.dataset.relation=s.relation;
 for(const [i,e] of s.ends.entries()){
  if(i===1){
   const wire=dom("div","load-connection",null,path);
   dom("span","",s.role,wire)
  }
  const card=dom("article","load-end",null,path);
  card.dataset.owner=e.owner||"";
  if(!shared){
   dom("strong","",e.part,card);
   if(e.model)dom("span","load-model",e.model,card)
  }
  const port=dom("b","load-port",e.label,card);
  port.dataset.port=e.port
 }
 for(const el of path.querySelectorAll(".load-end")){
  el.addEventListener("mouseenter",()=>path.classList.add("traced"));
  el.addEventListener("mouseleave",()=>path.classList.remove("traced"))
 }
 const table=dom("div","load-ratings",null,board);
 const row=dom("div","",null,table);
 for(const t of ["核对项目",review.temporary?"试算需求":"设计需求","该段上限","结论"])dom("span","",t,row);
 for(const item of s.comparisons){
  const line=dom("div","",null,table);
  line.dataset.status=item.status;
  dom("span","",item.title,line);
  dom("strong","",item.requested,line);
  dom("strong","",item.allowed,line);
  dom("b","",item.verdict,line)
 }
}
