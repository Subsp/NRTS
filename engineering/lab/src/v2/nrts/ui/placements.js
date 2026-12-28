/* No conducting lines between a schematic and a layout. These are source records. */
export function placementNavigation(v,nav,{by,button,group}){
 by("tree-title").textContent="设计实例";
 group(nav,"当前核对");
 const r=v.placementReview;
 button(nav,r.mode==="quote"?(r.receipt.terminal?"返回引脚":"返回对照"):"返回","plain","back");
 if(r.mode==="pins"){
  group(nav,"当前路径");
  if(r.rows.length===1){
   const names={pin:"符号引脚",number:"引脚编号",footprint:"封装焊盘",pad:"焊盘分配",net:"网络"};
   for(const [key,name] of Object.entries(names)){
    if(r.rows[0].lines[key])button(nav,name+"原行","plain","source")
   }
  }else{
   for(const action of v.choices||[])button(nav,action,"plain","point")
  }
  return
 }
 if(r.mode==="compare"){
  group(nav,r.entries.length>1?"逐项查看":"核对原行");
  for(const action of v.choices||[]){
   if(action.say!=="返回")button(nav,action,"plain",action.say.includes("原行")?"source":"point")
  }
  if(r.status==="single"){
   button(nav,"型号原行","plain","source");
   button(nav,"查看引脚与焊盘","plain","point")
  }
 }
}

export function placementDetails(v,title,box,{dom}){
 delete title.dataset.id;title.title="";
 const r=v.placementReview;
 dom("strong","",r.mode==="pins"?"设计范围":"设计依据",title);
 dom("span","",r.mode==="pins"?"仅限板内":"未建立系统端子映射",title);
 const details=dom("dl","grid-facts",null,box);
 const show=(k,val)=>{
  if(!val)return;
  dom("dt","",k,details);dom("dd","",val,details)
 };
 if(r.mode==="quote"){
  show("档内位置",r.receipt.archive+" · 第 "+r.receipt.line+" 行");
  show("文件指纹",r.receipt.sha.slice(0,12));
  return
 }
 if(r.mode==="pins"){
  const e=r.entries[0],s=r.summary;
  show(e.port?"工程引用":"设计文件",e.port?e.subject:e.document);
  show("设计内板名",e.board);
  show("图页与版图",e.sides.map(x=>x.name).join(" · "));
  show("实例标识",e.instance);
  show("待核实",[
   s.unmatchedPads?s.unmatchedPads+" 个焊盘未对应":"",s.ambiguousNumbers?s.ambiguousNumbers+" 个编号冲突":"",
   s.unscopedBoardRecords?s.unscopedBoardRecords+" 条板内记录归属待查":""
  ].filter(Boolean).join(" · "));
  return
 }
 const files=new Set(r.entries.map(e=>e.hash).filter(Boolean));
 if(files.size===1){
  const e=r.entries.find(e=>e.hash);
  show("设计文件",e.document);
  show("文件指纹",e.hash.slice(0,12));
 }else{
  for(const e of r.entries)show(e.name,e.document||"无单一引用");
 }
 if(r.status==="single")show("核对内容","板级归属、实例标识、位号、器件库、符号与封装")
}

export function drawPlacement(surface,v,dom,interactive=true){
 const r=v.placementReview;
 const shell=dom("section","source-grid occurrence",null,surface);
 shell.dataset.mode=r.mode;
 shell.setAttribute("aria-label",r.label);
 if(r.mode==="pins")return drawPins(shell,r,dom,interactive);
 if(r.mode==="quote"){
  const block=r.receipt;
  dom("b","source-row-title",block.label+" · "+r.label+" · 第 "+block.line+" 行",shell);
  const quote=dom("pre","grid-quote",null,shell);
  const at=block.terminal?block.highlight-r.offset:v.quote.indexOf(block.instance);
  const i=block.instance&&at>=0&&v.quote.slice(at,at+block.instance.length)===block.instance?at:-1;
  if(i<0)quote.textContent=v.quote;
  else{
   quote.append(v.quote.slice(0,i));
   dom("mark","",block.instance,quote);
   quote.append(v.quote.slice(i+block.instance.length))
  }
  return
 }
 const cards=dom("div","placement-list",null,shell);
 for(const [i,e] of r.entries.entries()){
  const card=dom("article","placement-card",null,cards);
  card.dataset.status=e.status;
  card.setAttribute("aria-label",e.subject);
  const head=dom("div","placement-name",null,card);
  dom("strong","",e.name,head);
  dom("b","placement-model",e.model||"型号待核",head);
  if(e.instance)dom("span","placement-key",e.instance,head);
  if(e.reason){
   const c=e.counts;
   dom("p","placement-reason",e.reason+(c?" · 图页 "+c.schematic+" 处，版图 "+c.layout+" 处":""),card)
  }
  if(!e.sides.length)continue;
  const halves=dom("div","placement-halves",null,card);
  for(const side of e.sides){
   const action=(r.entries.length>1?"第"+(i+1)+"项":"")+side.label+(side.hasKey?"标识原行":"放置原行");
   const segment=dom(interactive?"button":"div","placement-record",null,halves);
   if(interactive){
    segment.type="button";segment.dataset.say=action;segment.setAttribute("aria-label",action)
   }
   segment.dataset.entity=side.id;
   dom("span","placement-document",side.label,segment);
   dom("b","placement-location",side.name,segment);
   dom("span","placement-position","第 "+side.line+" 行",segment)
  }
  if(r.entries.length===1){
   const tail=dom("div","placement-tail",null,card);
   dom("span","",e.subject,tail);
   if(e.board)dom("span","","所属板 · "+e.board,tail)
  }
 }
}


function drawPins(shell,r,dom,interactive){
 const e=r.entries[0],s=r.summary;
 const head=dom("div","placement-name",null,shell);
 dom("strong","",e.name,head);
 dom("b","placement-model",e.model||"型号待核",head);
 const gaps=s.mappedPads-s.verifiedPaths;
 const summary=dom("div","pin-counts",null,shell);
 dom("span","",s.sheetPins+" 个引脚 · "+s.mappedPads+" 个已对应焊盘",summary);
 if(r.warningCount||gaps){
  const text=[
   gaps?gaps+" 处网络待查":"",
   s.sheetPins>s.mappedPins?(s.sheetPins-s.mappedPins)+" 个引脚未对应":"",
   s.conflictingAssignments?s.conflictingAssignments+" 处分配冲突":"",
   s.unmatchedPads?s.unmatchedPads+" 个焊盘未对应":"",
   s.ambiguousNumbers?s.ambiguousNumbers+" 个编号冲突":"",
   s.unscopedBoardRecords?s.unscopedBoardRecords+" 条归属待查":""
  ].filter(Boolean).join(" · ");
  dom("strong","pin-alert",text,summary)
 }
 if(!r.rows.length){
  dom("p","placement-reason",r.number==null?"没有可复查的符号引脚。":"没有精确对应 "+r.number+" 的引脚。",shell);
  return
 }
 const fields=dom("div","pin-columns pin-caption",null,shell);
 for(const text of ["原理图引脚","版图焊盘","版图网络"])dom("span","",text,fields);
 for(const [i,item] of r.rows.entries()){
  const row=dom("div","pin-columns pin-trace",null,shell);
  row.dataset.status=item.status;
  row.dataset.pin=item.sheetPin;
  if(item.pad)row.dataset.pad=item.pad;
  if(item.net)row.dataset.net=item.net;
  const index="第"+(i+1)+"项";
  const cell=(value,where,action,kind)=>{
   const possible=interactive&&action;
   const box=dom(possible?"button":"div","pin-point "+kind,null,row);
   if(possible){
    box.type="button";
    box.dataset.say=action;
    box.setAttribute("aria-label",action+" · "+value)
   }
   dom("strong","",value,box);
   if(where)dom("span","","第 "+where+" 行",box)
  };
  cell(item.number,item.lines.number||item.lines.pin,index+"的"+(item.lines.number?"引脚编号":"符号引脚")+"原行","sheet");
  cell(item.padKey||"待核",item.lines.pad,item.pad&&index+"的焊盘分配原行","land");
  cell(item.name||"待查",item.lines.net,item.status==="verified"?"从"+index+"沿网追踪":item.net&&index+"的网络原行","wire");
  if(item.reason)dom("span","pin-reason",item.reason,row)
 }
}
