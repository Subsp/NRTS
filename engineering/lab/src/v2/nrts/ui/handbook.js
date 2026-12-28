// Both shells show the same independent document declarations. All visible
// text is rendered literally. Only fixed host phrases can be submitted.
export function handbookNavigation(v,nav,{by,button,group}){
 if(v.manualReview.draft){
  by("tree-title").textContent="手册声明";
  group(nav,"整份参数表");
  if(v.manualReview.mode==="quote")button(nav,"返回预览","plain","back");
  if(v.manualReview.eligible)button(nav,"取消","plain","back");
  return
 }
 by("tree-title").textContent="手册查证";
 group(nav,"查证范围");
 button(nav,"回到查证结果","plain","tree");
 const r=v.manualReview;
 if(r.mode!=="records"){
  group(nav,"按原行核对");
  for(const label of ["参数原行","表头依据","栏目标题","厂商依据","型号依据","文档修订依据"])
   button(nav,label,"plain","source")
 }
 button(nav,"退出查证","plain","back")
}
export function handbookDetails(v,title,box,{dom}){
 delete title.dataset.id;
 title.title="";
 dom("strong","","适用范围",title);
 const r=v.manualReview;
 dom("span","",r.unresolved?"另有 "+r.unresolved+" 项资料待核":"实物适用性未知",title);
 const facts=dom("dl","grid-facts",null,box);
 const field=(key,value)=>{
  dom("dt","",key,facts);
  dom("dd","",value,facts).title=value
 };
 field(r.draft?"资料":"查证对象",r.subject);
 field(r.draft?"整组范围":"本次读取",r.summary);
 if(r.eligible&&r.unseen)field("尚未展示",r.unseen+" 行");
 if(r.mode==="entry")field("文件指纹",r.declarations[0].hash);
 if(r.mode==="quote")field("位置",v.title);
 field("限制","手册声明不能直接证明实物适用。")
}
export function drawHandbook(surface,v,dom,interactive=true){
 const r=v.manualReview;
 const area=dom("section","source-grid handbook",null,surface);
 area.dataset.mode=r.mode;
 if(r.mode==="quote"){
  dom("b","manual-position",r.position,area);
  dom("pre","grid-quote",v.quote,area);
  return
 }
 if(r.layout){
  const s=r.layout;
  const scope=dom("div","manual-origin",null,area);
  dom("b","",s.title+" · "+s.reference+"（第 "+s.line+" 行）",scope);
  dom("span","","物料表"+s.materialPosition+" · "+s.maker+" "+s.model,scope);
  dom("strong","","实物待核",scope)
 }
 if(!r.declarations.length)dom("p","",v.note,area);
 r.declarations.forEach((item,i)=>{
  const press=interactive&&r.mode==="records";
  const row=dom(press?"button":"article","manual-entry",null,area);
  if(press){row.type="button";row.dataset.say="查看第"+(i+1)+"条"}
  row.dataset.status=item.status;
  row.dataset.kind=item.category||"unknown";
  const scope=dom("div","manual-scope",null,row);
  if(r.mode==="records")dom("b","manual-number",i+1,scope);
  const head=dom("div","manual-name",null,scope);
  dom("b","",item.scope,head).title=item.scope;
  dom("span","",item.parameter,head);
  dom("strong","manual-class",item.kind,scope);
  const list=dom("div","manual-values",null,row);
  item.values.forEach(({label,value,before},k)=>{
   const cell=dom("div","manual-bound",null,list);
   if(r.requested===["minimum","typical","maximum"][k])cell.dataset.asked="yes";
   dom("span","",label,cell);
   if(before)dom("small","manual-was",before==="新增"?"新增":"原 "+before,cell);
   dom("strong",value?"":"missing-value",value?value+" "+item.unit:"未给出",cell)
  });
  const footer=dom("div","manual-foot",null,row);
  const origin=item.source+" · "+item.position;
  dom("span","",origin,footer).title=origin;
  const tag=item.reason||(item.category==="absolute"?"不能当作工作范围":item.comparison==="separate_equal"?"不同原件分别保留":"");
  if(tag)dom("b","",tag,footer)
 })
}
