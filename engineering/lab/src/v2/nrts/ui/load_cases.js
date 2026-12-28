// Reuse the host's ordered terminal pairs and verdicts. No client-side rating calculations.
const words={violated:"超限",undecided:"待核",satisfied:"满足",not_applicable:"不适用"};
const state=x=>words[x]||"待核";
const colour=x=>words[x]?x:"undecided";
function label(origin){
 if(!origin)return "无直接引文";
 const sheet=origin.sheet&&origin.sheet!==origin.sourceName&&!/\.csv$/i.test(origin.sourceName)?" / "+origin.sheet:"";
 return origin.sourceName+sheet+(origin.line?" · 第 "+origin.line+" 行":" · "+origin.snapshot)
}
function component(p){
 return p.name+(p.model&&p.model!==p.name?" "+p.model:"")
}
function point(focus){
 if(!focus)return "";
 return focus.role==="internal"?component(focus.left)+" · 内部通路":
        component(focus.left)+" — "+component(focus.right)
}
function selected(row){
 const limits=row.focus?.limits||[];
 return limits.find(x=>x.status==="violated")||limits.find(x=>x.status==="undecided")||null
}
function ownerLabel(owner){
 return component(owner)+(owner.port&&owner.name!==owner.port?" · "+owner.port:"")
}
export function caseHeader(v,tabs,bar,heading,{dom}){
 const m=v.loadCases, n=m.route.length;
 dom("strong","current-tab","工况对照",tabs);
 dom("small","","草稿修订 "+m.revision+" · 设计声明",tabs);
 dom("strong","",m.cases.map(r=>r.phase).join(" / "),bar);
 dom("span","",n?(m.cases.every(r=>r.steps===n)?"同一路径":"已定位")+" · "+n+" 段":"路径未核实",bar);
 dom("span","case-boundary","实装待核",bar);
 dom("h1","",m.origin+" — "+m.destination,heading)
}
function path(v,parent,dom){
 const m=v.loadCases;
 if(!m.route.length)return;
 const trunk=dom("div","case-trace",null,parent);
 trunk.style.setProperty("--steps",String(m.route.length));
 if(m.route.length>10)trunk.classList.add("case-long");
 trunk.setAttribute("aria-label","按端点相邻顺序排列的设计通路");
 const names=dom("div","case-ends",null,trunk);
 const line=dom("div","case-run",null,trunk);
 const points=[m.route[0].left,...m.route.map(e=>e.right)];
 for(const [i,p] of points.entries()){
  const item=dom("div","case-end",null,names);
  item.title=ownerLabel(p);
  dom("strong","",p.name,item);
  if(p.model&&p.model!==p.name)dom("span","",p.model,item);
  dom("small","",p.port,item);
  item.style.gridColumn=(i*2+1)+" / span 2"
 }
 for(const [i,e] of m.route.entries()){
  const states=m.cases.map(r=>r.states[i]);
  const cls=states.includes("violated")?"risk":states.some(s=>s!=="satisfied")?"unknown":"";
  const s=dom("div","case-span "+cls,null,line);
  s.dataset.step=e.step;
  s.setAttribute("aria-label",ownerLabel(e.left)+" — "+ownerLabel(e.right));
  s.title="第 "+e.step+" 段 · "+e.label+" · "+ownerLabel(e.left)+" — "+ownerLabel(e.right);
  dom("b","",String(e.step),s)
 }
}
function markers(row,parent,dom){
 if(!row.states.length)return;
 const strip=dom("div","case-strip",null,parent);
 strip.style.setProperty("--steps",String(Math.min(12,row.states.length)));
 for(const [i,verdict] of row.states.entries()){
  const spot=dom("span",colour(verdict),String(i+1),strip);
  spot.title=row.phase+" · 第 "+(i+1)+" 段"+state(verdict);
  if(row.focus?.step===i+1)spot.setAttribute("aria-current","step")
 }
}
function card(r,wrap,dom){
 const f=r.focus;
 const c=dom("section","case-insight "+colour(r.status),null,wrap);
 const title=dom("div","case-title",null,c);
 dom("strong","",r.phase,title);
 const failed=r.violated.length,missing=r.unknown.length;
 const verdict=failed?failed+" 段超限"+(missing?" · "+missing+" 段待核":""):
                missing?missing+" 段待核":r.status==="satisfied"&&r.steps?r.steps+" 段均满足":state(r.status);
 dom("b","",verdict,title);
 if(f){
  const head=dom("div","case-subject",null,c);
  dom("span","","第 "+f.step+" 段",head);
  dom("strong","",point(f),head);
  dom("small","",f.label,head)
 }else if(!r.steps){
  dom("strong","case-empty",r.reason||"本工况无法复核整条通路",c);
 }
 const stats=dom("div","case-stat",null,c);
 if(f){
  for(const lim of f.limits){
   const timed=lim.role.endsWith("DurationLimit");
   const input=timed?r.inputs.find(p=>p.role.endsWith("Duration")):null;
   const row=dom("div","case-check "+colour(lim.status),null,stats);
   dom("span","",timed?"时长":"电流",row);
   dom("strong","",timed?input?.value||"未知":r.demand,row);
   dom("span","","上限 "+lim.value,row);
   dom("b","",state(lim.status),row);
   row.title=lim.label+" · "+label(lim.origin)
  }
 }else if(r.steps){
  const demand=dom("div","case-check",null,stats);
  dom("span","","需求",demand);dom("strong","",r.demand,demand);
  dom("span","",r.inputs.map(p=>p.value).join(" / "),demand)
 }
 if(r.reason&&r.steps)dom("small","case-remark",r.reason,c);
 if(failed>1)dom("small","case-remark","超限段 "+r.violated.join("、")+" · 上方为沿路径首处",c);
 if(missing>0)dom("small","case-remark","仍待核对第 "+r.unknown.join("、")+" 段",c);
 markers(r,c,dom);
 const lead=selected(r);
 if(lead)dom("small","case-reference",label(lead.origin),c);
 else if(!r.steps)dom("small","case-reference","未借用其他工况的数值",c)
}
export function drawCases(surface,v,dom){
 const m=v.loadCases;
 const board=dom("div","case-board",null,surface);
 board.dataset.phases=String(m.cases.length);
 const holder=dom("div","case-stack",null,board);
 holder.style.setProperty("--cases",String(m.cases.length));
 for(const item of m.cases)card(item,holder,dom);
 path(v,board,dom)
}
export function caseDetails(v,title,box,dom){
 dom("strong","","核验依据",title);
 dom("small","","原行字段 · 仅本机显示",title);
 for(const r of v.loadCases.cases){
  const limit=selected(r);
  const timed=limit?.role.endsWith("DurationLimit");
  const inputs=r.inputs.filter(p=>timed?p.role.endsWith("Duration"):!p.role.endsWith("Duration"));
  const source=limit||inputs[0];
  const item=dom("div","case-witness",null,box);
  dom("b","",r.phase,item);
  const local=dom("div","",null,item);
  const focus=source?.origin;
  const mark=dom("strong","",(limit?"上限 · ":"需求 · ")+label(focus),local);
  if(focus)mark.title="快照 "+focus.snapshot+(focus.citations>1?" · 本次展开一处，共 "+focus.citations+" 处":"");
  const more=inputs.filter(p=>p!==source);
  if(more.length)dom("small","","需求 · "+more.map(p=>label(p.origin)).join(" 和 "),local);
  const a=focus?.cells;
  if(a?.property&&a.value&&a.unit){
   const code=[a.connection_id||a.object_id,a.terminal].filter(Boolean).join(" ");
   const context=[a.revision,a.configuration,a.condition].filter(Boolean).join(" · ");
   const cell=dom("span","",[code,a.property,a.value+" "+a.unit].filter(Boolean).join(" · "),item);
   if(context)dom("small","",context,cell)
  }else if(focus&&!focus.text.trimStart().startsWith("{"))dom("span","",focus.text,item);
  else dom("span","",focus?"可在对话中回看整行":"没有可回读的直接原文",item)
 }
}
