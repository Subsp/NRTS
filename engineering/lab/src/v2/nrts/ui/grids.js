// Each optional pointer action sends exactly the request that can be spoken.
// Never put a title, a filename or a document cell in an executable request.
const titles={files:"资料目录",tables:"原件中的表格",matches:"表内查找",grid:"原表核对",cell:"单元格原文"};
const pick=(r,n)=>"第"+(n+1)+({files:"份",tables:"张表",matches:"处",cases:"项",records:"条原文"}[r.mode]);
function registerNavigation(r,nav,{by,button,group}){
 by("tree-title").textContent="资料";
 group(nav,"声明核对");
 button(nav,"退出核对","plain","back");
 if(r.mode!=="cases")button(nav,"返回列表","plain","tree");
 if(r.mode==="quote"){
  button(nav,"返回对照","plain","back");
  button(nav,"查看表头","plain","source")
 }else if(r.mode==="cases"){
  group(nav,"按问题查看");
  for(const message of ["只看冲突","只看可补全","只看同名","只看不同版本","清除筛选"])
   button(nav,message,"plain","point")
 }
 if(r.prior)button(nav,"返回预览","plain","back")
}
function registerChoices(r){
 const a=[];
 if(r.mode==="quote"){
  if(r.previous)a.push("上一页原文");
  if(r.more)a.push("下一页原文");
  if(r.offset)a.push("上一份");
  if(r.offset+1<r.total)a.push("下一份");
  a.push("返回对照")
 }else{
  if(r.offset)a.push("上一组");
  if(r.offset+r.visible<r.total)a.push("下一组");
  if(r.mode==="records"){
   if(r.fieldOffset>0)a.push("上一项差异");
   if(r.fieldOffset+1<r.fieldCount)a.push("下一项差异");
   a.push("返回列表")
  }else if(!r.total)a.push("清除筛选");
  else if(!a.length)a.push("退出核对")
 }
 return a.map(say=>({title:say,say}))
}
export function gridNavigation(v,nav,{by,button,group,dom}){
 if(v.registerReview?.survey){
  const r=v.registerReview;
  by("tree-title").textContent="分歧调查";
  group(nav,"本轮问题");
  for(const [name,count] of [["待判断",r.waiting],["暂存",r.parked],["资料不全",r.counts.missing],["待核标注",r.counts.labels]])
   if(count)dom("div","progress-item",name+"　"+count+" 组",nav);
  group(nav,"分别核对");
  for(const [name,count] of [["同名",r.counts.namesakes],["不同范围",r.counts.contexts],["可印证",r.counts.aligned]])
   if(count)dom("div","progress-item",name+"　"+count+" 组",nav);
  return
 }
 if(v.registerReview)return registerNavigation(v.registerReview,nav,{by,button,group});
 const r=v.gridReview;
 by("tree-title").textContent="资料";
 group(nav,"核对范围");
 button(nav,"退出读表","plain","back");
 if(r.mode!=="files")button(nav,{title:"资料目录",say:"返回资料目录"},"plain","tree");
 if(r.name&&r.mode!=="tables")button(nav,{title:"本文件的表格",say:"返回表格目录"},"plain","source");
 if(r.mode==="cell"){
  group(nav,"原表");
  button(nav,"回到表格","plain","back");
  if(r.parts>1){
   if(r.part>1)button(nav,"上一段","plain","back");
   if(r.part<r.parts)button(nav,"下一段","plain","go")
  }
 }
 if(r.mode==="grid"){
  group(nav,r.header?"已定位列名":"未推断列名");
  button(nav,r.header?"查看表头":"看第一行","plain","source");
  if(r.target)button(nav,"定位原行","plain","go");
  if(r.height===1)button(nav,"显示多行","plain","go");
  if(r.height>3||r.width>2)button(nav,"少显示一点","plain","point")
 }
}
export function gridHeader(v,tabs,bar,title,{dom}){
 if(v.registerReview){
  const r=v.registerReview;
  dom("strong","current-tab",({cases:r.survey?"调查结果":"声明列表",records:"逐份对照",quote:"原文定位"})[r.mode],tabs);
  dom("small","","只读 · 未写入",tabs);
  dom("strong","",r.mode==="quote"?"原文 "+(r.offset+1)+" / "+r.total:v.note,bar);
  if(r.tag)dom("span",r.warning?"grid-caution":"",r.tag,bar);
  dom("h1","grid-caption",v.title,title).title=v.title;
  return
 }
 const r=v.gridReview;
 dom("strong","current-tab",titles[r.mode],tabs);
 dom("small","","只读 · 未写入",tabs);
 dom("strong","",v.note,bar);
 if(r.warning)dom("span","grid-caution",r.warning,bar).title=r.warning;
 dom("h1","grid-caption",v.title,title).title=v.title;
 if(r.mode==="grid"||r.mode==="cell")dom("small","",r.name,title).title=r.name
}
export function gridDetails(v,title,box,{dom}){
 const r=v.gridReview||v.registerReview;
 dom("strong","",v.registerReview?"核对依据":r.mode==="cell"?"原件定位":"本次读取",title);
 const meta=dom("dl","grid-facts",null,box);
 const field=(name,value)=>{
  dom("dt","",name,meta);
  dom("dd","",value,meta).title=value
 };
 if(r.survey){
  field("调查",r.explanation);
  if(r.scope)field("范围",r.scope);
  if(r.position)field("原件",r.position+" · "+r.hash);
  field("复读",r.documents+" 份 · 登记表 "+r.records+" 行 · 焊盘 "+r.pads+" / "+r.padIssues+" 处");
  if(r.unrelated)field("范围外",r.unrelated+" 项其他记录未逐项调查");
  return
 }
 if(v.registerReview){
  if(r.scope)field("范围",r.scope);
  if(r.tag)field("结论",r.tag);
  field("说明",r.reason||r.explanation);
  if(r.position)field("定位",r.position);
  if(r.hash)field("文件指纹",r.hash);
  field("已复读",r.documents+" 份 · "+r.records+" 行");
  return
 }
 if(r.name)field("资料",r.name);
 if(r.position)field("位置",r.position);
 if(r.hash)field("文件指纹",r.hash);
 if(r.mode==="cell"){
  field("内容",r.parts>1?r.label+" · 第 "+r.part+" / "+r.parts+" 段":r.label)
 }else if(r.mode==="grid"){
  field("原表范围",r.rows+" 行 · "+r.columns+" 列"+(r.target?"　引用位于第 "+r.target+" 行":""))
 }else{
  field("范围",v.note);
  field("选择",r.mode==="files"?"先按文件区分，同名内容分别核对。":r.mode==="tables"?"指定页和表号，或说出当前组的顺序。":"逐格检索，不据此认定为同一对象。")
 }
}
export function gridChoices(r){
 if(r.survey)return [];
 if(["cases","records","quote"].includes(r.mode))return registerChoices(r);
 const options=[];
 if(r.mode==="grid"){
  if(r.row>1)options.push("上一组行");
  if(r.row+r.height<=r.rows)options.push("下一组行");
  if(r.column>1)options.push("上一组列");
  if(r.column+r.width<=r.columns)options.push("下一组列")
 }else if(r.mode==="cell"){
  if(r.previous)options.push("上一页原文");
  if(r.more)options.push("下一页原文");
  if(r.part<r.parts)options.push("下一段");
  options.push("回到表格")
 }else{
  if(r.offset)options.push("上一组");
  if(r.offset+r.shown<r.total)options.push("下一组")
 }
 if(options.length<3&&r.mode!=="cell")options.push("返回");
 return options.map(say=>({title:say,say}))
}
export function drawGrid(surface,v,dom,interactive=true){
 const r=v.gridReview||v.registerReview||v.deltaReview||v.renewal;
 const paper=dom("section","source-grid",null,surface);
 if(v.renewal&&r.mode==="pair"){
  paper.classList.add("connection-comparison");
  for(const pair of v.versions){
   const line=dom("section","version-line",null,paper);
   line.dataset.source=pair.first.startsWith("old")?"old":"new";
   const label=dom("b","version-label",pair.label,line);
   const connection=v.links.find(e=>e.a===pair.first&&e.b===pair.second);
   line.dataset.domain=connection.domain;
   if(line.dataset.source==="new"){
    const status=dom("span","version-approval",r.eligible?"☑ 整组待确认":"当前受阻",label);
    status.title="成组建模。可在对话中撤回本次提议。"
   }
   const drawEnd=id=>{
    const n=v.nodes.find(n=>n.id===id);
    const end=dom("div","version-end",null,line);
    dom("span","",n.ownerPath,end);
    dom("strong","",n.portName,end);
    if(n.changed){
     end.dataset.changed="yes";
     dom("small","",line.dataset.source==="new"?"拟改到这里":"原来的端点",end)
    }
   };
   drawEnd(pair.first);
   const link=dom("div","version-edge",null,line);
   if(connection.directed)link.dataset.flow="yes";
   dom("span","",connection.label,link);
   dom("small","",connection.domainLabel,link);
   drawEnd(pair.second);
   if(connection.payload)dom("p","version-payload","传输内容　"+connection.payload,line)
  }
  return
 }
 if(v.deltaReview||v.registerReview||v.renewal){
  paper.classList.add("register-compare");
  if(r.mode==="quote"){
   const line=dom("div","cell-tag",null,paper);
   if(v.deltaReview||v.renewal)dom("b","",v.note,line);
   else{
    dom("b","",r.position,line);
    dom("span","","文件指纹 "+r.hash,line)
   }
   dom("pre","grid-quote",v.quote,paper);
   return
  }
 }
 if(r.mode==="cell"){
  const tag=dom("div","cell-tag",null,paper);
  dom("b","",r.label,tag);
  if(r.parts>1)dom("span","","原文 "+r.part+" / "+r.parts,tag);
  dom("pre","grid-quote",v.quote||"这个位置没有独立的原文。",paper);
  return
 }
 if(r.mode!=="grid"){
  const group=dom("div","grid-picker",null,paper);
  v.nodes.forEach((n,i)=>{
   const press=interactive&&!r.survey&&r.mode!=="effects";
   const b=dom(press?"button":"article","grid-record",null,group);
   if(n.tone)b.dataset.risk=n.tone;
   if(press){b.type="button";b.dataset.say=pick(r,i)}
   dom("small","",i+1,b);
   const cell=dom("div","",null,b);
   const [label,context]=v.registerReview&&r.mode==="records"?[n.detail,n.name]:[n.name,n.detail];
   dom("strong",n.unfilled?"register-missing":"",label,cell).title=label;
   dom("span","",context,cell).title=context;
   if(n.tag)dom("em","",n.tag,b).title=n.tag
  });
  if(!v.nodes.length)dom("p","",v.note,group);
  return
 }
 const table=dom("table","table-sheet",null,paper);
 table.setAttribute("aria-label",r.name+" "+v.title);
 const heads=dom("tr","",null,dom("thead","",null,table));
 dom("th","", "行",heads);
 r.cells[0].forEach(({column:c},i)=>{
  const pinned=r.anchor===c;
  const h=dom("th",pinned?"row-anchor":"", "第 "+c+" 列"+(pinned?" · 参照":""),heads);
  h.scope="col";
  if(r.headers)dom("strong","",r.headers[i],h).title=r.headers[i]
 });
 const body=dom("tbody","",null,table);
 for(const line of r.cells){
  const index=line[0].row;
  const row=dom("tr",index===r.mark?"matched":index===1&&r.header?"declared":"",null,body);
  dom("th","",index,row).scope="row";
  for(const c of line){
   const td=dom("td",c.column===r.anchor?"row-anchor":"",null,row);
   const b=dom(interactive?"button":"div","grid-value",null,td);
   const request="查看第"+index+"行第"+c.column+"列原文";
   if(interactive){b.type="button";b.dataset.say=request}
   b.dataset.status=c.status;
   const literal=c.text||c.label;
   const name=request+" · "+literal;
   b.setAttribute("aria-label",name);b.title=name;
   dom("span","",literal,b);
   if(c.status!=="text"&&c.text)dom("small","",c.label,b);
   else if(c.more)dom("small","",c.parts>1?"共 "+c.parts+" 段":"有后文",b)
  }
 }
}
