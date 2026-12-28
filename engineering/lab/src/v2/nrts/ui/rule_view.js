// Views of compiler-bound references. Do not calculate verdicts or infer producer/consumer roles here.
const op=x=>({"<=":"≤",">=":"≥","==":"=","!=":"≠"})[x]||x;
const side=s=>s.length===2?"两侧":s[0]==="left"?"左式":s[0]==="right"?"右式":"引用";
const value=(x,u)=>x==null?"非直接数值":x+(u?" "+u:"");
function ruleName(parent,dom,r){
 dom("strong","",r.name,parent);
 dom("small","","第 "+r.line+" 行",parent)
}
export function ruleNavigation(r,nav,{by,group,dom}){
 by("tree-title").textContent="约束与参数";
 group(nav,r.trial?"本次假设":"已定位断言");
 if(r.trial){
  for(const x of r.entries[0].inputs.filter(x=>x.assumed!=null)){
   const item=dom("div","rule-nav",null,nav);
   dom("span","",x.name,item);
   dom("b","",value(x.value,x.unit)+" → "+value(x.assumed,x.unit),item)
  }
 }else{
  for(const x of r.entries)ruleName(dom("div","rule-nav",null,nav),dom,x)
 }
}
export function ruleHeader(v,tabs,bar,heading,dom){
 const r=v.ruleReview;
 dom("strong","current-tab","约束核对",tabs);
 dom("small","","原生求值",tabs);
 dom("strong","",r.trial?"临时试算 · 未写入":"工作副本 · 只读",bar);
 if(r.other.length)dom("span","","其他变化 "+r.other.length+" 条",bar);
 dom("h1","",v.title,heading)
}
function heading(item,r,trial,dom){
 const line=dom("div","rule-head",null,item);
 ruleName(line,dom,r);
 const badge=dom("b","rule-verdict",(trial?r.original+" → ":"")+r.verdict,line);
 badge.dataset.verdict=r.tone
}
export function drawRules(surface,v,dom){
 const r=v.ruleReview;
 const stage=dom("div","rule-stage",null,surface);
 if(!r.entries.length){
  dom("p","rule-empty","本次范围内未找到能唯一核对的具名断言。",stage);
  return
 }
 const group=dom("section","rule-group",null,stage);
 group.dataset.mode=r.entries.length>1?"overview":"focus";
 for(const row of r.entries){
  const item=dom("article","rule-card",null,group);
  item.dataset.rule=row.id;
  heading(item,row,r.trial,dom);
  if(row.operator)dom("span","rule-operator","比较符 "+op(row.operator),item);
  if(r.entries.length>1){
   dom("span","rule-refcount",row.inputs.length+" 个关联参数",item);
   continue
  }
  const list=dom("div","rule-params",null,item);
  const rank=x=>x.sides[0]==="left"?0:x.sides[0]==="right"?1:2;
  for(const x of [...row.inputs].sort((a,b)=>rank(a)-rank(b))){
   const strip=dom("div","rule-input",null,list);
   strip.dataset.parameter=x.id;
   strip.dataset.assumed=String(x.assumed!=null);
   dom("small","",side(x.sides),strip);
   dom("span","",x.name,strip);
   const vals=dom("span","rule-number",null,strip);
   if(x.calculated){
    vals.dataset.derived="true";
    dom("span","","求值 "+value(x.calculated.value,x.calculated.unit),vals);
    if(r.trial)dom("b",""," → "+(x.trialValue?value(x.trialValue.value,x.trialValue.unit):"未取得"),vals)
   }else{
    dom("span","",value(x.value,x.unit),vals);
    if(x.assumed!=null)dom("b",""," → "+value(x.assumed,x.unit),vals)
   }
  }
  if(!row.inputs.length)dom("p","","未定位可单独试算的数值参数。",list);
  if(r.other.length){
   const more=dom("aside","rule-others",null,item);
   dom("small","","同时变化",more);
   for(const x of r.other){
    const entry=dom("div","",null,more);
    ruleName(entry,dom,x);
    dom("b","",x.original+" → "+x.verdict,entry)
   }
  }
 }
}
