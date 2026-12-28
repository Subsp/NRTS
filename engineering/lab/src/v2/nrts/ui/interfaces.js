// One controller for spoken requests and direct inspection of a parameter pair.
const domains={机械:"mechanical",电气:"electrical",光学:"optical",流体:"fluid",软件:"software",热学:"thermal"};
const previous="上一组",next="下一组",all="检查全部接口";
const select=row=>"核对第"+row.ordinal+"项接口";
const source=(i,row)=>(row?.ends[i]?.assumed?"原设计的":"")+["左端的原文","右端的原文","接线的原文"][i];
const label=(row,i)=>row.ends[i].label+" "+row.ends[i].value;

export function interfaceNav(v,nav,{by,group,button,dom}){
 const f=v.interfaceReview;
 by("tree-title").textContent="接口核验";
 group(nav,"当前工程");
 button(nav,all,"plain","tree");
 if(f.mode==="list"){
  if(f.offset)button(nav,previous,"plain","back");
  if(f.offset+f.rows.length<f.total)button(nav,next,"plain","go");
  if(!f.rows.length)return;
  group(nav,"本组接口");
  for(const row of f.rows){
   const title=row.ends[0].name+" · "+row.ends[1].name;
   button(nav,{title,say:select(row),domain:domains[row.domain]},"plain")
  }
 }else{
  const row=f.rows[0];
  if(f.mode==="quote")button(nav,"回到接口对比","plain","back");
  if(row.temporary)button(nav,"回到设计值","plain","back");
  if(f.total>1)button(nav,"返回核验列表","plain","back");
  group(nav,"核对依据");
  row.ends.forEach((e,i)=>{
   const b=button(nav,{title:(e.assumed?"原设计 · ":"")+e.label,say:source(i,row)},"plain","source");
   if(i===f.side)b.classList.add("picked")
  });
  button(nav,{title:"接线关系",say:source(2)},"plain","link");
  if(f.mode==="quote"&&[0,1].includes(f.side))button(nav,"另一端呢","plain","go")
 }
}

export function interfaceHeader(v,tabs,bar,heading,{button,dom}){
 const f=v.interfaceReview;
 dom("strong","current-tab",f.mode==="list"?"接口核验":f.mode==="quote"?"参数依据":"两端对比",tabs);
 dom("small","",f.rows[0]?.temporary?"临时试算 · 未改工程":"设计声明 · 实物未核实",tabs);
 if(f.mode==="list"){
  const label=f.total>f.batch?"本批 "+f.batch+" 项　":"";
  dom("strong","",label+"满足 "+f.satisfied,bar);
  dom("b","fit-warn","违反 "+f.violated,bar);
  dom("b","fit-open","未知 "+f.unknown,bar);
  if(f.unassessed)dom("small","",f.unassessed+" 条连接未声明规则",bar)
 }else{
  const data=f.rows[0];
  const status=dom("strong","fit-verdict",data.result,bar);
  status.dataset.status=data.status;
  dom("span","",data.comparison,bar);
  if(data.temporary)dom("small","","原设计"+data.baselineResult,bar);
  else if(data.sameType)dom("small","","两端端口同型",bar)
 }
 const title=f.mode==="pair"?f.rows[0].domain+"接口":v.title;
 dom("h1","",title,heading).title=v.title;
 if(f.mode==="list"&&f.total>f.rows.length){
  dom("small","",f.rows[0].ordinal+" – "+f.rows[f.rows.length-1].ordinal+" / "+f.total+" 项",heading)
 }
}

export function interfaceDetails(v,title,box,{dom,table}){
 const f=v.interfaceReview;
 if(f.mode==="list"){
  dom("strong","","当前范围",title);
  const text=f.rows.length?"逐条核对相连端口的参数。可以说出要看的端口或类型。":"没有可供比较的参数对，不能确定接口兼容。";
  dom("p","change-sources",text,box);
  if(f.total>f.batch)dom("p","change-sources","结论仅覆盖当前批次，其他批次需另行核对。",box);
  return
 }
 const r=f.rows[0];
 dom("strong","",f.mode==="quote"?"正在核对的内容":"两端参数",title);
 dom("small","",f.mode==="quote"?f.subject:r.comparison,title);
 table(v,["所属部件","端口","参数","数值","原文"],r.ends.map((e,i)=>({
  id:e.port,say:source(i,r),
  cells:[e.owner,e.name,e.label,(e.assumed?"假设 ":"")+e.value,e.assumed?"仅原值可查":e.citations?e.citations+" 处":"无独立依据"]
 })),box);
 if(f.mode==="quote"&&[0,1].includes(f.side)){
  box.querySelectorAll("tbody tr")[f.side]?.classList.add("picked")
 }
}

function verdict(parent,row,dom){
 const out=dom("strong","fit-verdict",row.result,parent);
 out.dataset.status=row.status;
 return out
}

function half(parent,row,i,dom){
 const x=row.ends[i],col=dom("span","fit-operand",null,parent);
 col.dataset.endpoint=x.port;
 dom("span","fit-name",x.name,col).title=x.owner+" / "+x.name;
 dom("strong","fit-value",label(row,i),col);
 return col
}

export function drawInterfaces(surface,v,dom){
 const f=v.interfaceReview;
 if(f.mode==="list"){
  const group=dom("section","fit-list",null,surface);
  if(!f.rows.length){
   dom("p","fit-empty","当前范围没有可核验的参数对。",group);
   return
  }
  for(const row of f.rows){
   const b=dom("button","fit-row",null,group);
   b.type="button";b.dataset.say=select(row);b.dataset.connection=row.connection;
   b.setAttribute("aria-label",[row.domain,label(row,0),row.comparison,label(row,1),row.result].join("，"));
   b.style.setProperty("--line","var(--"+domains[row.domain]+")");
   dom("b","fit-domain",row.domain,b);
   half(b,row,0,dom);
   dom("strong","fit-rule","要求 "+row.op,b).title=row.comparison;
   half(b,row,1,dom);
   verdict(b,row,dom)
  }
  return
 }
 const row=f.rows[0];
 const group=dom("section","fit-pair",null,surface);
 group.style.setProperty("--line","var(--"+domains[row.domain]+")");
 group.dataset.connection=row.connection;
 const port=i=>{
  const x=row.ends[i],card=dom("button","fit-port",null,group);
  card.type="button";card.dataset.say=source(i,row);card.dataset.endpoint=x.port;
  card.setAttribute("aria-label",x.owner+"，"+x.name+"，"+(x.assumed?"假设":"")+label(row,i)+(x.assumed?"，查看原设计":"，查看原文"));
  if(x.assumed)card.classList.add("assumed");
  dom("strong","fit-owner",x.owner,card);
  const port=dom("span","fit-terminal",x.name,card);
  port.dataset.port=x.port;
  dom("span","fit-param",(x.assumed?"假设 · ":"")+x.label,card);
  dom("b","fit-quantity",x.value,card);
  dom("span","fit-citations",x.assumed?"设计值 "+x.original:x.citations?"原文 "+x.citations+" 处":"无独立原行",card)
 };
 port(0);
 const rule=dom("button","fit-joint",null,group);
 rule.type="button";rule.dataset.say=source(2);
 rule.setAttribute("aria-label","查看这两个端口的接线依据");
 const badge=dom("span","fit-proof",null,rule);
 dom("b","",row.comparison,badge);
 verdict(badge,row,dom);
 port(1)
}

export function interfaceChoices(f){
 const captions=[];
 if(f.mode==="list"){
  if(f.offset)captions.push(previous);
  if(f.offset+f.rows.length<f.total)captions.push(next);
  if(!captions.length)captions.push("返回图面")
 }else if(f.mode==="quote"){
  if(f.side===0||f.side===1)captions.push("另一端呢");
  captions.push("回到接口对比")
 }else{
  if(f.rows[0].temporary)captions.push("回到设计值");
  captions.push(source(0,f.rows[0]),source(1,f.rows[0]))
 }
 return captions.map(s=>({say:s,title:s}))
}
