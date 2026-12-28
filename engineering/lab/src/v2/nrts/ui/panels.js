import {caseHeader,caseDetails,drawCases} from "./load_cases.js";
import {mergeNav,mergeHeader,mergeDetails,drawMerge,versionNav,versionHeader,versionDetails,drawVersion,updateNavigation,updateHeader,updateDetails,drawContrast,drawPublication} from "./version_review.js";
import {networkNavigation,networkHeader,networkDetails,drawNetworks} from "./net_chart.js";
import {indexHeader,drawIndex} from "./project_index.js";
import {atlasHeader,drawAtlas,contrastHeader,drawLayoutContrast,padHeader,drawPadContrast} from "./layout_atlas.js";
import {marksHeader,drawMarks} from "./layout_marks.js";
import {drawCoverage,coverageHeader,drawPicture,pictureHeader} from "./coverage.js";
import {designNav,designHeader,designLegend,designDetails,designActions,drawDesign} from "./board_review.js";
import {changeNav,changeHeader,changeLegend,changeDetails,drawChanges} from "./changes.js";
import {interfaceNav,interfaceHeader,interfaceDetails,drawInterfaces,interfaceChoices} from "./interfaces.js";
import {drawMating,matingNav,matingDetails,drawLayoutChoice,drawSegments,segmentNav,segmentDetails} from "./segments.js";
import {drawPlacement,placementNavigation,placementDetails} from "./placements.js";
import {handbookNavigation,handbookDetails,drawHandbook} from "./handbook.js";
import {gridNavigation,gridHeader,gridDetails,gridChoices,drawGrid} from "./grids.js";
import {loadNav,loadHeader,inputDetails,loadChoices,drawLoadSegment} from "./load.js";
import {facetNavigation,facetHeader,drawFacets} from "./facet_view.js";
import {ruleNavigation,ruleHeader,drawRules} from "./rule_view.js";
import {flowNavigation,flowHeader,flowDetails,flowActions} from "./flow.js";
import {review,leaves} from "./review.js";
import {svg,drawModel,isStatementView} from "./drawing.js";
import {drawCopper,location} from "./copper.js";

export const by=id=>document.getElementById(id);
const shape={
 back:'M8 4L3 9l5 5M3 9h9q4 0 4 5', tree:'M7 2h4v4H7zM2 13h4v4H2zM12 13h4v4h-4zM9 6v3M4 13V9h10v4',
 branch:'M2 3h5v5H2zM11 11h5v5h-5zM7 5h6v6', link:'M5 13L13 5M2 12h4v4H2zM12 2h4v4h-4z',
 chat:'M2 3h14v10H8l-5 3v-3H2zM5 7h8M5 10h5',
 expand:'M3 7V3h4M11 3h4v4M15 11v4h-4M7 15H3v-4',
 source:'M4 2h7l4 4v10H4zM11 2v5h4M7 10h5M7 13h5',
 block:'M3 4h12v11H3zM3 8h12', point:'M3 9a6 6 0 1 1 12 0 6 6 0 1 1-12 0M9 1v5M9 12v5M1 9h5M12 9h5',
 add:'M3 9h12M9 3v12',tick:'M2 9l5 5 9-10',go:'M7 4l5 5-5 5',arrow:'M9 16V3M3 9l6-6 6 6',
 net:'M2 4h6l3 10h5M2 14h5l4-10h5',zoom:'M3 3h10v10H3zM13 13l4 4M5 8h6M8 5v6'
};
export function dom(tag,cls,value,parent){
 const n=document.createElement(tag);
 if(cls)n.className=cls;
 if(value!==undefined&&value!==null)n.textContent=String(value);
 if(parent)parent.append(n);
 return n
}
const types={electrical:"电气",mechanical:"机械",thermal:"热连接",fluid:"冷却液",optical:"光学",data:"数据",
 software:"控制",unclassified:"连接",dependency:"计算依赖",pending:"候选",joint:"汇接点",pin:"接点"};
export function icon(key){
 const s=document.createElementNS("http://www.w3.org/2000/svg","svg");
 s.setAttribute("class","icon");s.setAttribute("viewBox","0 0 18 18");s.setAttribute("aria-hidden","true");
 svg(s,"path",{d:shape[key]||shape.block,fill:"none",stroke:"currentColor","stroke-linecap":"round",
  "stroke-linejoin":"round","stroke-width":1.45});
 return s
}
function chip(key){
 const i=dom("i","swatch"+(key==="pending"?" pending":""));
 if(key==="pin"||key==="joint"){
  i.style.cssText="width:11px;height:11px;border-radius:50%;border:2px solid var(--electrical);background:"+(key==="joint"?"var(--electrical)":"white")
 }else i.style.setProperty("--tone","var(--"+key+",#687270)");
 return i
}
export function button(parent,b,cls="",symbol){
 if(typeof b==="string")b={say:b,title:b};
 const e=dom("button",cls);
 e.type="button";e.title=b.title;
 if(symbol)e.append(icon(symbol));
 else if(b.domain)e.append(chip(b.domain));
 dom("span","",b.title,e);
 if(b.say)e.dataset.say=b.say;
 if(b.id)e.dataset.id=b.id;
 if(b.disabled){e.disabled=true;e.title=b.reason||"当前不可用"}
 parent.append(e);
 return e
}
function group(p,title){return dom("div","group-title",title,p)}
const copper=v=>["bus","board","group"].includes(v.view);
const classic=v=>["system","inside","trace","board","build"].includes(v.view);
function itemButton(obj,n,selection,options={}){
 const entry={title:n.title,say:n.say,id:n.id,domain:n.domain};
 const b=button(obj,entry,'plain'+(options.indent?' indent':''),options.icon);
 if(selection===n.id&&n.id){
  b.classList.add("picked");
  b.setAttribute("aria-current","true")
 }
 return b
}

function portsView(surface,v){
 const proof=v.formalProof;
 if(proof){
  const paper=dom("section","port-proof",null,surface);
  paper.dataset.id=proof.id;
  const label=dom("div","port-source",null,paper);
  dom("strong","port-symbol",proof.port,label);
  dom("i","citation-stroke",null,label);
  dom("b","",proof.medium+" · "+proof.designator,label);
  dom("small","","仅核对资料中的位号",label);
  const original=dom("article","",null,paper);
  dom("small","",proof.name,original);
  const quote=dom("pre","",null,original);
  const literal='"value":'+JSON.stringify(proof.designator);
  const start=v.quote.indexOf(literal);
  if(start<0||v.quote.lastIndexOf(literal)!==start)quote.textContent=v.quote;
  else{
   quote.append(document.createTextNode(v.quote.slice(0,start)));
   dom("mark","", literal,quote);
   quote.append(document.createTextNode(v.quote.slice(start+literal.length)))
  }
  const strip=dom("div","port-steps",null,paper);
  if(proof.previous)button(strip,"上一页原文","compact","back");
  if(proof.next)button(strip,"下一页原文","compact","go");
  if(proof.count>1){
   dom("span","", "第 "+(proof.index+1)+" 处，共 "+proof.count+" 处",strip);
   if(proof.index>0)button(strip,"上一条依据","compact","back");
   if(proof.index+1<proof.count)button(strip,"下一条依据","compact","go")
  }
  return
 }
 const group=dom("section","port-review",null,surface);
 const labels=dom("div","port-line port-labels",null,group);
 for(const h of ["正式端口","","引用位置","定位结果",""])dom("span","",h,labels);
 for(const [i,n] of v.nodes.entries()){
  const row=dom("button","port-line",null,group);
  row.type="button";row.dataset.say="查看本组第"+(i+1)+"个端口的依据";
  row.title=n.name+" · "+n.detail;row.dataset.id=n.id;row.dataset.status=n.status;
  dom("strong","port-symbol",n.name,row);
  dom("i",n.occurrences?"citation-stroke":"",null,row);
  const where=n.occurrences?n.kinds.join("、")+" · "+n.occurrences+" 处":"缺少直接引用";
  dom("span","",where,row);
  dom("b","port-status",n.tag,row);
  row.append(icon("source"));
  row.setAttribute("aria-label", "查看 "+n.name+" 的依据，"+where+"，"+n.tag)
 }
}
function portsDetails(v,title,box){
 const proof=v.formalProof;
 const summary=dom("div","port-summary",null,box);
 if(proof){
  dom("strong","","核对原件",title);
  dom("span","",proof.part+" / "+proof.port,title);
  const info=dom("div","",null,summary);
  dom("b","",proof.medium+" · "+proof.designator+"　原件复查通过", info);
  dom("span","","文件指纹 "+proof.sha.slice(0,12), info).title=proof.sha;
  dom("p","","位号可以在资料里核对。尚不能确定它对应哪个物理端子。",summary)
 }else{
  dom("strong","","本组核对",title);
  const r=v.formalReview;
  const info=dom("div","",null,summary);
  for(const [count,tag] of [[r.unique,"单一版图器件"],[r.mentions,"仅有提及"],[r.shown-r.unique-r.mentions,"需复查"]]){
   if(count)dom("b","",count+" 个"+tag,info)
  }
  dom("p","","要确认具体端子，还需要接口定义或接线资料。",summary)
 }
}

function findingsView(surface,v){
 const a=v.unresolved;
 if(a.level==="original"){
  const paper=dom("section","port-proof",null,surface);
  const context=dom("div","port-source",null,paper);
  dom("strong","",a.archive+" · 第 "+a.line+" 行",context);
  dom("small","",a.truncated?"原行摘录 · 仍有未列内容":"核对原行",context);
  const card=dom("article","",null,paper);
  dom("small","",a.file,card);
  dom("pre","",v.quote,card);
  const strip=dom("div","port-steps",null,paper);
  if(a.offset)button(strip,"上一页原文","compact","back");
  if(a.offset+a.count<a.total)button(strip,"下一页原文","compact","go");
  if(a.lineIdx)button(strip,"上一行","compact","back");
  if(a.lineIdx+1<a.moreLines)button(strip,"下一行","compact","go");
  return
 }
 const host=dom("section","findings",null,surface);
 const groups=a.level==="groups",pads=a.level==="pads";
 if(!v.nodes.length){dom("strong","",v.title,host);return}
 if(groups||pads){
  const heads=dom("div","finding-row finding-head",null,host);
  for(const text of (groups?["原始标注",a.file?"版图和位置":"版图和来源","待查焊盘"]:["器件和焊盘","原始标注","原件位置"]))dom("span","",text,heads)
 }
 for(const [i,n] of v.nodes.entries()){
  const row=dom("button","finding-row",null,host);
  row.type="button";
  row.dataset.id=n.id;
  row.dataset.say="查看本组第"+(i+1)+"项";
  row.title=[n.name,n.detail,n.source,n.location,n.explanation].filter(Boolean).join(" · ");
  const name=dom("strong","",n.name,row);
  if(groups||pads)name.prepend(icon(groups?"source":"point"));
  const center=dom("span","",n.detail||"",row);
  if(groups)dom("small","",a.file?n.location:n.source+" · "+n.location,center);
  dom("b","",pads?n.location:n.tag||"查看",row);
  row.setAttribute("aria-label",row.title)
 }
}
function findingsNav(nav,a){
 by("tree-title").textContent="资料核对";
 group(nav,"当前范围");
 button(nav,"回到原图","plain","tree");
 if(a.canGroup)button(nav,"按同标注分组","plain","source");
 if(a.level==="groups"||a.level==="pads"||a.level==="original"){
  group(nav,"焊盘归网待查");
  button(nav,"全部标注","plain","source");
  if(a.level!=="groups")button(nav,"返回","plain","back")
 }
 if(a.total>a.count){
  const suffix=a.level==="original"?"页原文":"组";
  group(nav,a.level==="original"?"按页核对":"按组核对");
  if(a.offset)button(nav,"上一"+suffix,"plain","back");
  if(a.offset+a.count<a.total)button(nav,"下一"+suffix,"plain","go")
 }
}
function findingsDetails(v,title,box){
 const a=v.unresolved;
 const note=dom("div","port-summary",null,box);
 dom("strong","",a.level==="original"?"引用范围":"核对边界",title);
 const line=dom("div","",null,note);
 if(a.file)dom("b","",a.file,line);
 if(a.sha)dom("span","","文件指纹 "+a.sha.slice(0,12),line).title=a.sha;
 const desc=a.level==="groups"?"相同标注按文件、版图分别统计。空格以 ␣ 标出。":
    a.reason?a.reason+"。需要同一版图的网络定义和归属记录。":a.explanation;
 if(desc)dom("p","",desc,note)
}

function navigation(v){
 const nav=by("nav");nav.replaceChildren();
 const sel=v.selection?.id;
 const board=copper(v);
 by("tree-title").textContent=v.statements?.length?"部件与声明":v.section==="ports"?"部件与端口":v.ownership?"工程层级":board?(v.view==="board"?"同网器件":"功能通路"):classic(v)?"工程对象":"功能通路";
 if(v.kind!=="atlas"){
  if(v.facetComparison)return facetNavigation(v.facetComparison,nav,{by,group,dom});
  if(v.ruleReview)return ruleNavigation(v.ruleReview,nav,{by,group,dom});
  if(v.plannedTopology){
   by("tree-title").textContent="资料来源";
   const t=v.proposalTotals;
   if(t.designScope)dom("div","progress-item",t.designScope,nav).title=t.designScope;
   for(const name of v.registerNames)dom("div","progress-item",name,nav).title=name;
   if(t.attached>v.registerNames.length)dom("div","progress-item","另有 "+(t.attached-v.registerNames.length)+" 份",nav);
   dom("div","progress-item",t.citations+(t.formal?" 处字段引用":" 条原行引用"),nav);
   if(t.formal&&t.issues)dom("div","progress-item",t.issues+" 条待查记录",nav);
   if(t.verifiedPairs)dom("div","progress-item",t.designs+" 份设计 · "+t.verifiedPairs+" 处配接已核对两端",nav);
   return
  }
  if(v.recordFields){
   by("tree-title").textContent="核验依据";
   dom("div","progress-item",v.title,nav);
   dom("div","progress-item","已重新核对表头与数据行",nav);
   return
  }
  if(v.loadCases){
   by("tree-title").textContent="工况对照";
   for(const c of v.loadCases.cases)dom("div","progress-item",c.phase,nav);
   return
  }
  if(v.matingReview)return matingNav(v,nav,{by,dom,button,group});
  if(v.layoutChoice){
   by("tree-title").textContent="设计范围";
   group(nav,"当前问题");
   for(const ref of v.layoutChoice.refs)dom("div","progress-item current",ref,nav);
   group(nav,"查找范围");
   dom("div","progress-item","已核对 "+v.layoutChoice.scanned+" 张版图",nav);
   return
  }
  if(v.sourceContrast||v.unitReview||v.publication)return updateNavigation(v,nav,{by,dom});
  if(v.divergence)return mergeNav(v,nav,{by,dom,group});
  if(v.versionReview)return versionNav(v,nav,{by,dom,group});
  if(v.netChart)return networkNavigation(v,nav,{by,dom,group});
  if(v.segmentReview)return segmentNav(v,nav,{by,button,group});
  if(v.placementReview)return placementNavigation(v,nav,{by,button,group});
  if(v.manualReview)return handbookNavigation(v,nav,{by,button,group});
  if(v.renewal){
   by("tree-title").textContent="建模核对";
   group(nav,"当前提议");
   button(nav,"返回预览","plain","back");
   group(nav,"按连接查看");
   for(const q of ["哪些关系会变","只看拟撤下的连接","只看新增连接","列出所有连接"])
    button(nav,q,"plain","point");
   return
  }
  if(v.deltaReview){
   by("tree-title").textContent="换版核对";
   group(nav,"当前提议");
   button(nav,"返回预览","plain","back");
   button(nav,"查看差异","plain","source");
   button(nav,"查看整份换版影响","plain","tree");
   if(v.deltaReview.mode==="records")group(nav,"回查记录");
   if(v.deltaReview.mode==="records"){
    button(nav,"旧版原行","plain","source");
    button(nav,"新版原行","plain","source")
   }
   return
  }
  if(v.gridReview||v.registerReview)return gridNavigation(v,nav,{by,group,button,dom});
  if(v.loadReview)return loadNav(v,nav,{by,group,button,dom});
  if(v.interfaceReview)return interfaceNav(v,nav,{by,group,button,dom});
  if(v.stateMachine||v.flowInput||v.flowReview)return flowNavigation(v,nav,{by,group,button,dom});
  if(v.teamReview){
   by("tree-title").textContent="本次分工";
   group(nav,"整批核验");
   if(v.teamReview.pending)button(nav,"返回提议","plain","back");
   if(v.teamReview.violations)button(nav,"为什么违反","plain","source");
   button(nav,"取消","plain","back");
   return
  }
  if(v.changeReview)return changeNav(v,nav,{by,group,button,dom});
  if(v.designReview||v.designProof)return designNav(v,nav,{by,group,button,dom});
  if(v.unresolved)return findingsNav(nav,v.unresolved);
  if(v.formalReview||v.formalProof){
   by("tree-title").textContent="端口核对";
   group(nav,"范围");
   button(nav,"回到整机","plain","tree");
   const r=v.formalReview,p=v.formalProof;
   const line=dom("div","progress-item current",r?r.owner:p.part,nav);
   line.title=line.textContent;
   if(p){
    group(nav,"资料引用");
    dom("div","progress-item current",p.port,nav);
    if(p.returnable)button(nav,"回到端口核对","plain","back")
   }else if(r.total>r.shown){
    group(nav,"按组核对");
    if(r.offset)button(nav,"上一组","plain","back");
    if(r.offset+r.shown<r.total)button(nav,"下一组","plain","go")
   }
   return
  }
  if(v.evidenceChain){
   const chain=v.evidenceChain;
   by("tree-title").textContent="原生设计";
   group(nav,"来源");
   const file=dom("div","progress-item",chain.source.split("/").at(-1),nav);
   file.title=chain.source;
   dom("div","progress-item",chain.snapshot,nav);
   group(nav,"所在版图");
   dom("div","progress-item current",chain.layout,nav);
   group(nav,"位号与引脚");
   dom("div","progress-item current",chain.component+" · "+chain.pinNumber+" 脚",nav);
   dom("div","progress-item","脚号声明 · 第 "+chain.numberLine+" 行",nav);
   return
  }
  group(nav,"当前工作区");button(nav,"返回图面","plain","back");
  if(v.kind==="route"||v.stateMachine){
   group(nav,v.stateMachine?"状态":"经过的部件");
   const seen=new Set();
   for(const item of v.nodes){
    if(seen.has(item.name))continue;
    seen.add(item.name);
    const sub=dom("div",item.focus?"progress-item current":"progress-item",item.name,nav);
    sub.title=item.name;
    if(item.focus)sub.setAttribute("aria-current","step")
   }
  }
  return
 }
 if(v.view==="build"){
  group(nav,v.undo?"上次建立的关系":"待建立关系");
  for(const r of v.rows)itemButton(nav,r,sel,{icon:r.checked&&!v.undo?"tick":"link"});
 }else if(board){
  group(nav,"查看范围");
  for(const b of v.nav.slice(0,2)){
   const el=button(nav,b,"plain","tree");
   el.classList.toggle("current",v.view==="bus"&&b.title.includes("总览")||v.view==="board"&&b.title.includes("位置"))
  }
  if(v.canInspectLayout)button(nav,{title:"核对设计原件",say:"核对设计原件"},"plain","source");
  if(v.canInspectLayout&&!v.contactHold&&v.selection?.kind==="contact"&&!v.selectionHidden)
   button(nav,{title:"查看接点原件",say:"查看这个接点的版图原件"},"plain","point");
  group(nav,"同一网络 · "+v.groups.length+" 组");
  for(const g of v.groups){
   itemButton(nav,g,sel,{icon:"block"});
   for(const n of v.nodes.filter(n=>n.group===g.title)){
    for(const c of n.contacts){
     const title=n.contacts.length>1?c.role:n.where;
     const item=itemButton(nav,{...c,title},sel,{icon:"point",indent:true});
     item.title=c.title
    }
   }
  }
  if(v.selectionHidden)itemButton(nav,v.selection,sel,{icon:"point"})
 }else{
  if(v.view==="system"||v.view==="inside"){
   group(nav,"部件与组件");
   const entries=v.nodes.slice();
   if(v.view==="system"){
    const slots=['powerUnit','protectionPanel','driveBoard','driveBoard::motor','turntable','lens','sensorBoard','processorBoard'];
    entries.sort((a,b)=>slots.indexOf(a.slot)-slots.indexOf(b.slot))
   }
   for(const n of entries)itemButton(nav,n,sel,{icon:"block",indent:n.slot?.includes("::")});
  }else{
   group(nav,"工程范围");
   for(const b of v.nav){
    const el=button(nav,b,"plain",b.title.includes("总")?"tree":"branch");
    if(b.title===v.title)el.classList.add("current")
   }
  }
  if(v.view==="generic"||v.view==="route"){
   group(nav,"本组部件");
   for(const n of v.nodes)itemButton(nav,n,sel,{icon:"block"})
  }
  if(v.ownership)return;
  if(v.view==="current"){
   group(nav,"参数与限值");
   for(const n of v.selectable)itemButton(nav,n,sel,{icon:"source"})
  }else{
   group(nav,v.view==="trace"||v.view==="route"?"路径分段":v.section==="ports"?"当前端口":
      ["behavior","function","requirement"].includes(v.facet)?"工程声明":"当前关系");
   const keys=new Set();
   for(const r of v.rows){itemButton(nav,r,sel);keys.add(r.id)}
   if(v.selection&&!keys.has(sel)&&!nav.querySelector(".picked")){
    group(nav,"当前选择");itemButton(nav,v.selection,sel,{icon:"point"})
   }
  }
 }
 const pick=nav.querySelector(".picked");
 if(pick&&pick.offsetTop>nav.offsetTop+nav.clientHeight-45)nav.scrollTop=pick.offsetTop-nav.offsetTop-nav.clientHeight*.62;
}
function passage(surface,v){
 const info=v.sourcePassage;
 const stage=dom("div","source-stage",null,surface);
 const card=dom("article","source-passage",null,stage);
 const head=dom("header","",null,card);
 dom("strong","",info.location||"原件摘录",head);
 dom("small","","文件快照 "+info.snapshot,head);
 const body=dom("blockquote","",null,card);
 const chars=Array.from(v.quote);
 if(info.highlight){
  const {start,end}=info.highlight;
  body.append(document.createTextNode(chars.slice(0,start).join("")));
  dom("mark","",chars.slice(start,end).join(""),body);
  body.append(document.createTextNode(chars.slice(end).join("")))
 }else body.textContent=v.quote;
 if(info.prior||info.more){
  const range=[info.prior?"前面还有原文":"",info.more?"后面还有原文":""].filter(Boolean);
  if(info.highlight?.partial)range.push("仅高亮本段覆盖的部分");
  dom("small","passage-range",range.join(" · "),card)
 }
 if(info.gap){
  const gap=dom("div","passage-gap",null,card);
  dom("strong","","未覆盖",gap);
  dom("span","",info.gap,gap)
 }
}
function legends(v){
 const row=by("legend"),side=by("keyline");
 row.replaceChildren();side.replaceChildren();
 let legends=v.legend?.slice()||[];
 if(v.designReview&&v.designReview.mode!=="group"){
  legends.push("electrical");
  if(v.designReview.contacts.length||v.designReview.mode==="pair")legends.push("pin");
  if(v.designReview.mode==="net"&&v.designReview.contacts.length>2)legends.push("joint")
 }
 if(copper(v))legends.push("pin","joint");
 if(v.view==="build")legends.push("pending");
 side.hidden=!legends.length;
 if(v.sourcePassage)return;
 if(legends.length)dom("p","",copper(v)?"板图语义":"关系图层",side);
 const key=dom("div","key",null,side);
 for(const type of legends){
  const el=dom("span","legend-entry");
  const marker=chip(type);
  if(type==="pin"&&v.designReview)marker.style.borderColor="#057c8d";
  el.append(marker,document.createTextNode((copper(v)||v.designReview)&&type==="electrical"?"同一网络":v.undo&&type==="pending"?"待撤销":types[type]||"连接"));
  if(!["pin","joint"].includes(type))key.append(el.cloneNode(true));
  row.append(el)
 }
 const note=v.registerReview?.survey?(v.registerReview.category==="labels"?"相同标注不证明同网，未建立连接。":"只核对原件，未修改任何声明。"):v.matingReview?.audit?"起点与终点按接线表排列，方向待核。":v.manualReview?"手册参数与实物适用性分开核对。":v.renewal?"端点名称相同不证明实物相同。":v.registerReview?(v.registerReview.mode==="quote"?v.note:v.registerReview.mode==="records"?"空白不表示取值相同，原文按文件单独核对。":"同名不合并，版本和工况分开核对。"):v.changeReview?changeLegend(v.changeReview):v.designReview?designLegend(v.designReview):v.designProof?"仅核对来源，未修改工程":v.formalReview||v.formalProof?"虚线只表示资料引用，未建立物理连接。":v.note|| (v.kind==="atlas"?"按当前范围显示":"");
 const el=dom("small","",note,row);
 el.title=note
}
function header(v,data){
 const traditional=classic(v);
 document.body.classList.toggle("classic",traditional);
 document.body.classList.toggle("functional",!traditional);
 document.body.classList.toggle("board",v.view==="board");
 by("project").textContent=copper(v)?"相机 · 扫描板":data.project;
 by("project").title=data.project;
 by("access").textContent=data.readOnly?"只读副本":v.undo?"待确认 · 尚未撤销":v.comparison?"待确认 · 未写入":v.receipt?.status||"本地草稿";
 const alt=by("alternate"),build=by("build");
 alt.hidden=!v.alternate||Boolean(v.comparison);
 if(v.alternate){alt.textContent=v.alternate.title;alt.dataset.say=v.alternate.say}
 build.hidden=!(v.buildAllowed||v.buildSeparate);
 build.dataset.say=v.buildSeparate?"打开待建立副本并一键建立":"一键建立";
 build.title=v.buildSeparate?"在独立待建立副本中预览":"查看有依据的待建立关系";
 const tabs=by("tabs"),bar=by("toolbar"),title=by("heading");
 tabs.replaceChildren();bar.replaceChildren();title.replaceChildren();
 if(v.projectIndex)return indexHeader(v,tabs,title,dom);
 if(v.padContrast)return padHeader(v,tabs,title,dom);
 if(v.layoutContrast)return contrastHeader(v,tabs,title,dom);
 if(v.layoutAtlas)return atlasHeader(v,tabs,title,dom);
 if(v.markPlot)return marksHeader(v,tabs,title,dom);
 if(v.slidePicture)return pictureHeader(v,tabs,title,dom);
 if(v.gapOverview)return coverageHeader(v,tabs,title,dom);
 if(v.sourcePassage){
  dom("strong","current-tab","核对原文",tabs);
  const role=v.sourcePassage.role;
  const text=role==="heading"?"表头":role==="mention"?"仅为文字提及":"引用位置已复核";
  dom("strong","",text,bar);
  dom("small","",role==="heading"?"核对列含义":role==="mention"?"不能据此确认连接":"适用性需另行判断",bar);
  dom("h1","",v.title,title);
  return
 }
 if(v.facetComparison)return facetHeader(v,tabs,bar,title,dom);
 if(v.ruleReview)return ruleHeader(v,tabs,bar,title,dom);
 if(v.plannedTopology){
  const g=v.plannedTopology,t=v.proposalTotals;
  by("access").textContent="建模预览 · 未写入";
  dom("strong","current-tab","建模预览",tabs);
  dom("small","","仅设计草稿",tabs);
  dom("strong","","拟导入 "+t.attached+" 份资料",bar);
  dom("span","",t.objects+(t.formal?" 个部件 · ":" 个设备 · ")+t.ports+" 个端口 · "+t.links+
      (t.formal?" 条正式关系":" 条关系"),bar);
  dom("h1","",g.title,title);
  if(v.groupCount>1)dom("small","","第 "+(v.planPosition+1)+" / "+v.groupCount+" 组"+(v.moreGroups?"（部分预览）":""),title);
  if(g.hidden.length)dom("small","",g.hidden.join(" · "),title);
  return
 }
 if(v.recordFields){
  dom("strong","current-tab","原行核对",tabs);
  dom("strong","",v.title,bar);
  dom("span","",v.note.split(" · ")[0],bar);
  dom("h1","","按原表列序展示",title);
  return
 }
 if(v.sourceContrast||v.unitReview||v.publication)return updateHeader(v,tabs,bar,title,dom);
 if(v.loadCases)return caseHeader(v,tabs,bar,title,{dom});
 const primary=copper(v)?"总线功能总览":v.view==="generic"||v.view==="route"?"工程拓扑":"整机拓扑";
 if(v.kind==="atlas"){
  const primaryBtn=button(tabs,primary,primary===v.title||v.view==="bus"?"active":"","tree");
  if(v.comparison){primaryBtn.dataset.say="取消预览";primaryBtn.title="取消预览，返回拓扑"}
  if(!primaryBtn.classList.contains("active")){
   const here=dom("strong","current-tab",v.undo?"撤销预览":v.view==="build"?"一键建立":v.title,tabs);
   here.prepend(icon("branch"));
   here.setAttribute("aria-current","page");here.style.cursor="default"
  }else if(v.view==="system"){
   button(tabs,"整机功能总览","","branch");
  }else if(v.view==="bus"){
   button(tabs,{title:"单网核查",say:"按位置查看单网"},"","net")
  }
  dom("small","",data.readOnly?"只读":"工作副本",tabs);
  if(!v.comparison&&v.back)button(bar,"返回","plain back","back");
  if(!v.comparison){
   for(const item of v.tools){
    const b=button(bar,item,"plain");
    if(item.title===v.title||item.title==="按位置查看"&&v.view==="board"||item.title==="按功能查看"&&v.view==="bus")
      b.setAttribute("aria-pressed","true")
   }
  }else{
   dom("strong","",v.note,bar);
   if(v.duplicates?.length)dom("small","",v.duplicates.length+" 条已存在，已跳过",bar)
  }
 }else{
  if(v.unresolved){
   const a=v.unresolved;
   button(tabs,"回到原图","","back");
   dom("strong","current-tab","资料待查",tabs);
   dom("small","",a.subtitle,bar);
   dom("h1","",v.title,title);
   if(a.total>0)dom("small","","第 "+(a.offset+1)+"–"+(a.offset+a.count)+" / "+a.total+(a.level==="original"?" 字":a.level==="groups"?" 组":" 项"),title);
   return
  }
  if(v.matingReview){
   dom("strong","current-tab","板间配接",tabs);
   dom("small","",v.matingReview.mode==="quote"?"重读原件":"设计依据 · 只读",bar);
   dom("h1","",v.title,title);
   return
  }
  if(v.layoutChoice){
   const r=v.layoutChoice;
   dom("strong","current-tab",r.scope,tabs);
   dom("small","","查阅设计 · 未修改模型",bar);
   dom("h1","",r.level==="inventory"?r.refs[0]+" · 按同网数排序":
        r.refs.join("、")+" · "+(r.level==="empty"?"没有匹配":r.level==="members"?"选择版图":"选择设计文件"),title);
   return
  }
  if(v.divergence)return mergeHeader(v,tabs,bar,title,dom);
  if(v.versionReview)return versionHeader(v,tabs,bar,title,dom);
  if(v.netChart)return networkHeader(v,tabs,bar,title,dom);
  if(v.segmentReview){
   const r=v.segmentReview;
   button(tabs,"返回","","back");
   dom("strong","current-tab","版图核对",tabs);
   dom("small","",r.mode==="quote"?"重读原件":"仅限当前版图 · 方向待核",bar);
   dom("h1","",v.title,title);
   return
  }
  if(v.placementReview){
   const r=v.placementReview;
   button(tabs,r.mode==="quote"?(r.receipt.terminal?"返回引脚":"返回对照"):"返回","","back");
   dom("strong","current-tab",r.mode==="pins"||r.receipt?.terminal?"引脚路径":"设计实例",tabs);
   dom("small","",r.mode==="pins"?"引脚 · 焊盘 · 版图网":"只读 · 保留独立记录",bar);
   dom("strong",r.status==="unresolved"?"grid-caution":"",r.label,bar);
   dom("h1","",v.title,title);
   return
  }
  if(v.frameReview){
   const r=v.frameReview;
   button(tabs,"返回图面","","back");
   dom("strong","current-tab","试算 · "+r.flow,tabs).title=r.flow;
   dom("small","",r.sharedStreams?r.sharedStreams+" 路同时共用 · 未压缩试算":"单路未压缩 · 对话工况",bar);
   dom("strong",r.warning?"grid-caution":"",r.warning||r.structure,bar);
   dom("h1","",v.title,title);
   dom("small","",(r.sharedStreams?"每路 ":"")+r.frame,title);
   return
  }
  if(v.manualReview){
   const r=v.manualReview;
   dom("strong","current-tab",r.draft?"手册声明":"手册查证",tabs);
   dom("small","",r.eligible?"整组预览 · 未写入":r.draft?"只读核对":"只读 · 未写入",tabs);
   dom("strong","",r.summary,bar);
   if(r.unresolved)dom("span","grid-caution","另有 "+r.unresolved+" 项待核",bar);
   dom("h1","grid-caption",v.title,title).title=v.title;
   if(r.mode==="records")dom("small","",v.note,title);
   return
  }
  if(v.renewal){
   const r=v.renewal;
   dom("strong","current-tab","建模对照",tabs);
   dom("small","",r.eligible?"预览 · 未写入":"不可写入",tabs);
   dom("strong","",v.note,bar);
   dom("h1","grid-caption",v.title,title).title=v.title;
   return
  }
  if(v.deltaReview){
   dom("strong","current-tab","登记表换版",tabs);
   dom("small","","尚未写入",tabs);
   dom("strong","",v.deltaReview.summary,bar);
   dom("h1","grid-caption",v.title,title).title=v.title;
   if(v.deltaReview.status)dom("small","",v.deltaReview.status,title);
   return
  }
  if(v.gridReview||v.registerReview)return gridHeader(v,tabs,bar,title,{dom});
  if(v.loadReview)return loadHeader(v,tabs,bar,title,{button,dom});
  if(v.interfaceReview)return interfaceHeader(v,tabs,bar,title,{button,dom});
 if(v.stateMachine||v.flowInput||v.flowReview)return flowHeader(v,tabs,bar,title,dom);
  if(v.teamReview){
   const r=v.teamReview;
   dom("strong","current-tab","分工结果",tabs);
   dom("small","",r.verdict,bar);
   dom("h1","",v.title,title);
   dom("small","",r.total+" 项中 "+r.checked+" 项单独通过",title);
   return
  }
  if(v.changeReview)return changeHeader(v,tabs,bar,title,dom);
  if(v.designReview||v.designProof)return designHeader(v,tabs,bar,title,button,dom);
  if(v.formalReview||v.formalProof){
   const r=v.formalReview,p=v.formalProof;
   button(tabs,p?.returnable?"回到端口核对":"回到整机","","back");
   dom("strong","current-tab",p?"原文核对":"端口清单",tabs);
   dom("small","",p?"原件 · 已核对文件指纹":"按所属部件核对 · 未修改工程",bar);
   dom("h1","",p?p.part+" / "+p.port:v.title,title);
   dom("small","",p?p.location:"第 "+(r.offset+1)+"–"+(r.offset+r.shown)+" 项，共 "+r.total+" 项",title);
   return
  }
  if(v.evidenceChain){
   dom("strong","current-tab",v.evidenceChain.layout,tabs);
   dom("small","","原件复核 · 只读",bar);
   dom("h1","",v.title,title);
   return
  }
  button(tabs,"返回图面","","back");
  dom("small","",v.stateMachine?"模型回放 · 未控制设备":v.kind==="route"?"逐段追踪":"当前任务",bar);
  if(v.kind==="route"&&v.note)dom("strong","",v.note,bar)
 }
 dom("h1","",v.title,title);
 if(v.subtitle)dom("small","",v.subtitle,title);
 if(v.hidden?.length)dom("span","tip",v.hidden.join(" · "),title);
 else if(v.view==="current")dom("span","tip","计算依赖 · 连续工况",title);
 else if(v.view==="trace")dom("span","tip",v.path.length+" 段",title);
 else if(v.continuity&&v.continuity!=="connected"&&!v.comparison)dom("span","tip",v.continuity,title)
}
function table(v,headers,rows,parent){
 const t=dom("table","",null,parent);
 const head=dom("thead","",null,t),tr=dom("tr","",null,head);
 for(const name of headers)dom("th","",name,tr);
 const body=dom("tbody","",null,t);
 for(const r of rows){
  const selected=Boolean(r.id)&&v.selection?.id===r.id;
  const line=dom("tr",selected?"picked":"",null,body);
  line.dataset.id=r.id;
  if(r.say){line.dataset.say=r.say;line.tabIndex=0}
  for(const [i,val] of r.cells.entries()){
   const c=dom("td","",null,line);
   if(i===0){
    const label=dom("span","label",null,c);
    if(r.toggle){
     const toggle=button(label,{title:"",say:r.toggle,id:r.id},"line-action",r.invalid?"point":r.checked?"tick":"block");
     toggle.title=r.toggle;toggle.setAttribute("aria-label",r.toggle);
     toggle.setAttribute("aria-checked",String(Boolean(r.checked)));toggle.setAttribute("role","checkbox")
    }
    if(r.domain)label.append(chip(r.domain));
    dom("span","",val,label)
   }else if(val==="查看来源"){
    const b=button(c,{title:val,say:"查看"+r.title+"的来源",id:r.id},"line-action","source");
    b.title=r.title+"的来源"
   }else c.textContent=val;
  }
 }
 return t
}
function evidence(v,parent){
 const t=dom("table","evidence",null,parent);
 const body=dom("tbody","",null,t);
 for(const [i,e] of v.evidence.entries()){
  const line=dom("tr",i===0?"picked":"",null,body);
  if(e.id)line.dataset.id=e.id;
  dom("td","",e.title,line);
  const detail=dom("td","",null,line);
  dom(e.origin?.file?"code":"span","",e.text,detail);
  const source=dom("td","",null,line);
  if(e.url&&/^https:\/\/(?:www\.)?(?:ti\.com|microcrystal\.com|lcsc\.com|te\.com)\//.test(e.url)){
   const a=dom("a","",e.source,source);
   a.target="_blank";a.rel="noopener noreferrer";a.href=e.url
  }else source.textContent=e.source||""
 }
 if(!v.evidence.length)dom("td","",v.selection?.kind==="port"?"此端点的归属可见，缺少独立声明。":"尚未定位到原文。",dom("tr","",null,body))
}
function spot(v,parent){
 const cols=dom("div","detail-columns",null,parent),info=dom("dl","",null,cols),s=v.selection;
 const field=(label,value,wide=false)=>{
  dom("dt","",label,info);dom("dd",wide?"wide":"",value,info)
 };
 field("当前器件",s.refName);field("板上位置",s.where);
 field("所属网络",v.netTitle);field("当前接点",s.role);
 if(v.details)field("器件型号",v.model,true);
 else field("核对说明",v.peers?.length>1?"同一器件的两个接点可分别选择。":v.deviceFunction||"接点用途待核实",true);
 const map=dom("div","spot",null,cols);
 location(map,v);
 dom("small","","相对位置 · 按器件分布",map)
}
function details(v){
 const title=by("detail-caption"),box=by("details");
 title.replaceChildren();box.replaceChildren();box.scrollTop=0;
 if(v.ruleReview||v.facetComparison||v.sourcePassage||v.gapOverview||v.slidePicture||v.markPlot||v.layoutAtlas||v.layoutContrast||v.padContrast||v.projectIndex)return;
 if(v.plannedTopology){
  const g=v.plannedTopology;
  const t=v.proposalTotals;
  dom("strong","",t.formal?"正式记录 · 本组":"拟建立的关系 · 本组",title);
  dom("small","",t.verifiedPairs?"设计依据 · 实物导通未知 · 未写入":"预览未写入",title);
  if(g.rows.length)table(g,g.columns,g.rows.map(r=>({...r,say:""})),box);
  else if(t.formal&&!t.links){
   const desc=dom("div","owner-brief",null,box);
   dom("strong","",(g.ownership?"灰色支线仅表示归属。":"")+"正式连接为零。",desc);
   dom("span","",(t.sketches?t.sketches+" 条示意关联不计入连接。":"")+(t.issues?"保留 "+t.issues+" 条待查记录。":""),desc)
  }else dom("div","progress-item","本组没有可显示的直接关系",box);
  return
 }
 if(v.formalPorts){
  delete title.dataset.id;title.title="";
  dom("strong","","本组端口",title);
  const t=v.formalPorts,desc=dom("div","owner-brief",null,box);
  dom("strong","",t.count+" 个端口的原记录维度均为“"+t.dimension+"”。",desc);
  dom("span","","类型未声明。本组无正式连接，位置不表示方向。",desc);
  return
 }
 if(v.ownership){
  delete title.dataset.id;title.title="";
  dom("strong","","本层结构",title);
  const t=v.ownership;
  const desc=dom("div","owner-brief",null,box);
  dom("strong","",t.directChildren+" 个直属部件，合计 "+t.childPorts+" 个端口。"+(t.parentPorts?"上级另有 "+t.parentPorts+" 个端口。":""),desc);
  dom("span","","灰色支线表示归属。当前层没有正式连接。",desc);
  return
 }
 if(v.recordFields){
  dom("strong","","引用位置",title);
  dom("small","","原件只读",title);
  dom("div","progress-item",v.title+" · "+v.note,box);
  return
 }
 if(v.sourceContrast||v.unitReview||v.publication)return updateDetails(v,title,box,dom);
 if(v.loadCases)return caseDetails(v,title,box,dom);
 const sel=v.selection;
 if(v.frameReview){
  const r=v.frameReview;
  delete title.dataset.id;title.title="";
  dom("strong","","净载荷 · 吉比特每秒",title);
  dom("span","",r.ceiling==null?"未计开销和缓存":(r.sharedStreams?"每路":"整帧")+"上限 "+r.ceiling+" 帧/秒",title);
  const report=dom("table","frame-table",null,box);
  report.setAttribute("aria-label","所查有向流和当前试算");
  const body=dom("tbody","",null,report);
  const [flow]=leaves(v);
  const row=dom("tr","",null,body);
  row.dataset.id=flow.id;
  row.dataset.scenario=r.status;
  const target=dom("td","frame-target",null,row);
  const verdict=dom("strong","frame-verdict",r.label,target);
  verdict.dataset.tone=r.tone;
  dom("span","frame-pair",flow.cells[1]+" → "+flow.cells[2],target);
  const chart=dom("div","frame-rates",null,dom("td","frame-measure",null,row));
  chart.dataset.result=r.status;
  const max=Math.max(Number(r.required),Number(r.available));
  for(const [key,label] of [["required","所需"],["available","可用"]]){
   const line=dom("div","frame-rate",null,chart);
   line.dataset.field=key;
   const value=r[key];
   dom("span","",label,line);
   const rail=dom("div","frame-rail",null,line);
   rail.setAttribute("aria-hidden","true");
   if(value!=null)dom("i","",null,rail).style.width=100*Number(value)/max+"%";
   dom("b","",value??"待补充",line)
  }
  return
 }
 if(v.matingReview)return matingDetails(v,title,box,{dom});
 if(v.layoutChoice){
  delete title.dataset.id;title.title="";
  const r=v.layoutChoice;
  const inventory=r.level==="inventory";
  dom("strong","",inventory?"核对范围":"定位依据",title);
  const facts=dom("dl","grid-facts",null,box);
  const rows=inventory?[["版图",r.total+" / "+r.scanned+" 张 · 已查 "+r.files+" 份文件"],
      ["缺证",r.withIncomplete+" 张有未计入的网 · "+r.withoutParent+" 张所属板待查"],
      ["范围",r.foldedOnly+" 张只在展开连接器后可见同网。"]]:
      [["位号",r.refs.join("、")],["匹配",r.files+" 份文件 · "+r.total+" 张版图"],
      ["边界","同名不保证是同一实物，位号共现也不能证明连通。"]];
  for(const [key,value] of rows){
   dom("dt","",key,facts);dom("dd","",value,facts)
  }
  return
 }
 if(v.divergence)return mergeDetails(v,title,box,dom);
 if(v.versionReview)return versionDetails(v,title,box,dom);
 if(v.netChart)return networkDetails(v,title,box,dom);
 if(v.segmentReview)return segmentDetails(v,title,box,{dom});
 if(v.placementReview)return placementDetails(v,title,box,{dom});
 if(v.manualReview)return handbookDetails(v,title,box,{dom});
 if(v.renewal){
  delete title.dataset.id;title.title="";
  dom("strong","","提议范围",title);
  const meta=dom("dl","grid-facts",null,box),r=v.renewal,c=r.counts;
  const risks=[["撤下",c.withdrawn],["改接",c.rerouted],["类型变化",c.retyped],["新增",c.introduced],["待核",r.quarantine]]
   .filter(a=>a[1]).map(([k,n])=>k+" "+n).join(" · ");
  if(risks)dom("span","renewal-counts",risks,title);
  for(const [k,value] of [["已有关系","拟撤下 "+(c.withdrawn||0)+" 条，端点路径变化 "+(c.rerouted||0)+" 条，类型变化 "+(c.retyped||0)+" 条"],
        ["新关系",(c.introduced||0)+" 条"],["另行保留",r.quarantine+" 行待核，"+r.manual+" 项人工增补"],["设计",r.scope]]){
   dom("dt","",k,meta);dom("dd","",value,meta)
  }
  return
 }
 if(v.deltaReview){
  delete title.dataset.id;title.title="";
  dom("strong","","换版范围",title);
  const meta=dom("dl","grid-facts",null,box),r=v.deltaReview;
  for(const [k,value] of [["资料",r.file],["适用范围",r.scope],["文件指纹",r.previous+" → "+r.sha],
                          ["整份资料","共 "+r.affected+" 项需复核"]]){
   if(!value)continue;
   dom("dt","",k,meta);dom("dd","",value,meta)
  }
  return
 }
 if(v.gridReview||v.registerReview){
  delete title.dataset.id;title.title="";
  return gridDetails(v,title,box,{dom})
 }
 if(v.loadReview&&(v.loadReview.mode!=="route"||!v.links.length)){
  delete title.dataset.id;title.title="";
  return inputDetails(v,title,box,{dom,table})
 }
 if(v.interfaceReview){
  delete title.dataset.id;title.title="";
  return interfaceDetails(v,title,box,{dom,table})
 }
 if(v.stateMachine||v.flowInput||v.flowReview||v.focusFact){
  delete title.dataset.id;title.title="";
  return flowDetails(v,title,box,{dom,table})
 }
 if(v.teamReview){
  delete title.dataset.id;title.title="";
  dom("strong","","整批结论",title);
  const r=v.teamReview;
  dom("div","",r.verdict+"。"+(r.pending?"可以回到提议查看变更。":r.violations?"可以追问超限原因。":"请说明要更正哪一项及具体改法。"),box);
  return
 }
 if(v.changeReview){
  delete title.dataset.id;title.title="";
  return changeDetails(v,title,box,dom)
 }
 if(v.designReview||v.designProof){
  delete title.dataset.id;title.title="";
  return designDetails(v,title,box,{dom,button,table})
 }
 if(v.unresolved){
  delete title.dataset.id;title.title="";
  findingsDetails(v,title,box);
  return
 }
 if(v.formalReview||v.formalProof){
  delete title.dataset.id;title.title="";
  portsDetails(v,title,box);return
 }
 const caption=v.statements?.length?"工程声明":v.stateMachine?"状态迁移":v.kind==="route"?"逐段依据":v.inspection?"接口核对":v.showSource?"来源资料":v.undo?"待撤销":v.comparison?"候选关系":v.properties?"对象属性":
  v.section==="ports"?"端口属性":v.view==="current"?"模型核对":v.view==="trace"||v.view==="route"?"路径明细":
  v.view==="bus"?"功能分组":copper(v)?"接点明细":v.view==="protection"?"板内接线":"关系属性";
 dom("strong","",caption,title);
 if(sel){
  title.dataset.id=sel.id;title.title=sel.title;
  dom("span","",sel.title,title)
 }else{delete title.dataset.id;title.title=""}
 dom("div","grow",null,title);
 if(v.contactHold){
  dom("p","lookup-hold","图中保留上次位置。请说明这次要查的器件、位置或接点。",box);
  return
 }
 if(sel&&!v.selectionHidden&&sel.kind!=="bundle"){
  button(title,v.showSource?"收起来源":"查看来源","compact","source");
  if(copper(v)){
   if(v.hasFullName)button(title,v.fullName?"收起全名":"查看全名","compact");
   button(title,v.details?"隐藏型号":"查看型号","compact")
  }
 }
 if(v.comparison){
  button(title,"取消预览","compact");
  const approval=v.undo?"确认撤销":"确认应用";
  const confirm=button(title,{title:approval+" · "+v.selectedCount+" 条",say:approval},"major compact","tick");
  confirm.disabled=!v.canApply;
  if(!v.canApply)confirm.title=v.undo?"请先收起来源，核对撤销范围":v.editing?"请先核对错误端点":"请勾选待建立的关系"
 }
 if((v.kind==="graph"||v.kind==="route")&&v.links?.length){
  table(v,[v.stateMachine?"事件及条件":v.kind==="route"?"路径段":"关系",
    v.stateMachine?"原状态":"端点一",v.stateMachine?"目标状态":"端点二","类别"],leaves(v),box);
  const issue=v.links.find(e=>e.tone==="violated")||v.links.find(e=>e.tone==="undecided");
  if(issue){
   const line=box.querySelectorAll("tbody tr")[v.links.indexOf(issue)];
   line.dataset.tone=issue.tone;
   const over=line.getBoundingClientRect().bottom-box.getBoundingClientRect().bottom;
   if(over>0)box.scrollTop=over+1
  }
  return
 }
 if(v.inspection){
  const grade=v.inspection;
  const line=dom("div","grade",null,box);
  line.dataset.id=grade.connection;
  line.dataset.result=grade.status;
  dom("strong","",({satisfied:"满足",violated:"违反",undecided:"未知",not_applicable:"不适用"})[grade.status]||"未知",line);
  dom("span","",grade.rows[0]?.statement||"未声明可核对的成对参数。",line);
  if(grade.rows.length>1)dom("small","","还有 "+(grade.rows.length-1)+" 项参数",line);
  dom("span","","实物未核实",line)
 }
 if(v.showSource){evidence(v,box);return}
 if(v.fullName){
  const extra=dom("div","complete-name",null,box);
  dom("strong","",sel.where+" · "+sel.role,extra);
  dom("p","",v.fullName,extra);
  return
 }
 if(v.view==="board"&&sel&&!v.selectionHidden){spot(v,box);return}
 if(v.properties){
  table(v,["属性","当前值","所属对象","依据"],
    v.properties.map((p,i)=>({id:p.origin||sel.id,cells:[p.title,p.value,sel.title,p.label||"部件归属"]})),box);
  return
 }
 if(v.rows?.length){
  table(v,v.columns,v.rows,box);
  const pick=box.querySelector("tr.picked");
  if(pick){
   const y=pick.getBoundingClientRect().bottom-box.getBoundingClientRect().bottom;
   if(y>0)box.scrollTop=y+1
  }
 }else{
  const e=dom("div","",v.note||"可直接继续提问。",box);e.style.padding="16px"
 }
}
export function diagram(v){
 const surface=by("canvas");surface.replaceChildren();
 if(v.projectIndex)return drawIndex(surface,v,dom);
 if(v.padContrast)return drawPadContrast(surface,v,dom);
 if(v.layoutContrast)return drawLayoutContrast(surface,v,dom);
 if(v.layoutAtlas)return drawAtlas(surface,v,dom);
 if(v.markPlot)return drawMarks(surface,v,dom);
 if(v.slidePicture)return drawPicture(surface,v,dom);
 if(v.gapOverview)return drawCoverage(surface,v,dom);
 if(v.sourcePassage)return passage(surface,v);
 if(v.plannedTopology){
  drawModel(surface,v.plannedTopology);
  // No pending identity is an editable, clickable or already selected object.
  for(const el of surface.querySelectorAll("[data-say],[tabindex],[role=button]")){
   el.removeAttribute("data-say");el.removeAttribute("tabindex");el.removeAttribute("role")
  }
  return
 }
 if(v.facetComparison)return drawFacets(surface,v,dom);
 if(v.ruleReview)return drawRules(surface,v,dom);
 if(v.divergence)return drawMerge(surface,v,dom);
 if(v.publication)return drawPublication(surface,v,dom);
 if(v.sourceContrast)return drawContrast(surface,v,dom);
 if(v.loadCases)return drawCases(surface,v,dom);
 if(v.matingReview){
  drawMating(surface,v,dom)
 }else if(v.layoutChoice){
  drawLayoutChoice(surface,v,dom)
 }else if(v.versionReview){
  drawVersion(surface,v,dom)
 }else if(v.netChart){
  drawNetworks(surface,v,dom)
 }else if(v.segmentReview){
  drawSegments(surface,v,dom)
 }else if(v.placementReview){
  drawPlacement(surface,v,dom)
 }else if(v.manualReview){
  drawHandbook(surface,v,dom)
 }else if(v.gridReview||v.registerReview||v.deltaReview||v.renewal){
  drawGrid(surface,v,dom)
 }else if(v.loadReview?.mode==="step"&&v.loadReview.segment){
  drawLoadSegment(surface,v,dom)
 }else if(v.interfaceReview&&v.interfaceReview.mode!=="quote"){
  drawInterfaces(surface,v,dom)
 }else if(v.changeReview){
  drawChanges(surface,v,dom)
 }else if(v.designReview||v.designProof){
  drawDesign(surface,v,dom)
 }else if(v.recordFields){
  const sheet=dom("dl","replayed-row",null,surface);
  for(const field of v.recordFields){
   const cell=dom("div",field.focus?"key-cell":"",null,sheet);
   dom("dt","",field.heading,cell);
   const value=dom("dd","",field.value||"（空）",cell);
   if(!field.value)value.className="empty"
  }
 }else if(v.unresolved){
  findingsView(surface,v)
 }else if(v.formalReview||v.formalProof){
  portsView(surface,v)
 }else if(copper(v)){
  drawCopper(surface,v)
 }else if(v.kind==="atlas"&&v.view!=="networks"){
  drawModel(surface,v)
 }else if((v.kind==="graph"||v.kind==="route")&&v.nodes.length&&(v.stateMachine||v.links.length)){
  review(surface,v)
 }else{
  const list=dom("div","basic",null,surface);
  for(const n of v.nodes||[]){
   const card=dom("article",n.focus?"picked":"",null,list);
   if(v.storedLayouts){
    card.dataset.id=n.id;card.dataset.say="打开版图";
    card.tabIndex=0;card.setAttribute("role","button");card.title="打开 "+n.name
   }
   card.dataset.risk=n.tone||"";
   if(n.tag)dom("span","change-op",n.tag,card);
   dom("h3","",n.name,card);dom("p","",n.detail,card)
  }
  for(const e of v.links||[]){
   const a=v.nodes.find(n=>n.id===e.a),b=v.nodes.find(n=>n.id===e.b);
   if(a&&b)dom("article","full",[a.name," · ",e.label," · ",b.name].join(""),list)
  }
  if(v.quote)dom("article","full",typeof v.quote==="string"?v.quote:v.quote.text,list);
  if(!list.childElementCount)dom("article","full",v.note||"可以继续向工程助手提问。",list)
 }
}
function compose(v,data){
 const ref=by("reply-to"),options=by("choices"),context=by("context");
 ref.replaceChildren();options.replaceChildren();context.replaceChildren();
 const sel=v.selection;
 dom("span","",v.undo?"撤销关系 · 预览":v.view==="build"?"建立关系 · 预览":v.title,context);
 dom("span","condition",v.undo?"尚未撤销":v.view==="build"?"尚未写入":data.readOnly?"只读调查":"当前范围",context);
 if(sel){
  let chosen=button(ref,{title:sel.title,say:sel.say,id:sel.id},"ref","point");
  if(sel.localDesign)dom("span","live-origin","本地设计",ref);
  if(v.selectionHidden){
   chosen.textContent="已收起 · "+sel.title;
   chosen.dataset.say="恢复"+sel.group
  }
  ref.dataset.id=sel.id
 }else delete ref.dataset.id;
 const actions=v.gridReview||v.registerReview?gridChoices(v.gridReview||v.registerReview):v.loadReview?loadChoices(v):v.interfaceReview?interfaceChoices(v.interfaceReview):v.flowReview||v.flowInput?flowActions(v,data):v.designReview||v.designProof?designActions(v):v.choices?.slice()||[];
 if(!actions.length&&v.view==="build"){
  const pick=v.rows.find(x=>x.id===sel?.id);
  if(pick?.toggle)actions.push({title:pick.toggle,say:pick.toggle})
 }else if(!actions.length&&v.kind==="atlas"&&!v.showSource){
  if(sel?.kind==="contact"&&!v.selectionHidden&&!v.contactHold){
   if(v.peers?.length>1)for(const c of v.peers)actions.push({title:c.role,say:c.say,id:c.id});
   else actions.push({title:"查看接点依据",say:"查看来源"})
  }else if(sel?.kind==="bundle"){
   actions.push({title:"展开"+sel.title,say:sel.say})
  }else if(sel?.kind==="link"||sel?.kind==="part"){
   actions.push({title:"查看来源",say:"查看来源"});
   if(v.view==="system"&&sel?.title?.includes("供电"))actions.push({title:"展开保护板",say:"展开保护板"});
   if(v.view==="power")actions.push({title:"核对电流",say:"核对电流"});
  }
 }else if(!actions.length&&v.kind!=="atlas"){
  if(v.unresolved){
   const a=v.unresolved;
   if(a.canGroup)actions.push({title:"按同标注分组",say:"按同标注分组"});
   if(a.level==="original"||a.level==="pads")actions.push({title:"返回",say:"返回"});
   if(a.level==="groups"&&!a.count)actions.push({title:"全部标注",say:"全部标注"});
   const suffix=a.level==="original"?"页原文":"组";
   if(a.offset)actions.push({title:"上一"+suffix,say:"上一"+suffix});
   if(a.offset+a.count<a.total)actions.push({title:"下一"+suffix,say:"下一"+suffix})
  }else if(v.formalReview){
   const r=v.formalReview;
   if(r.offset)actions.push({title:"上一组",say:"上一组"});
   if(r.offset+r.shown<r.total)actions.push({title:"下一组",say:"下一组"});
   if(!data.condensed&&r.shown>3)actions.push({title:"只讲重点",say:"只讲重点"})
  }else if(v.formalProof){
   const label=v.formalProof.returnable?"回到端口核对":"回到整机";
   actions.push({title:label,say:label})
  }else if(v.teamReview){
   if(v.teamReview.pending)actions.push({title:"返回提议",say:"返回提议"});
   if(v.teamReview.violations)actions.push({title:"为什么违反",say:"为什么违反"});
   actions.push({title:"取消",say:"取消"})
  }else if(data.pending){
   if(v.changeReview?.unshown)actions.push({title:"下一组",say:"下一组"});
   else if(data.confirmation)actions.push({title:data.confirmation,say:data.confirmation});
   actions.push({title:"取消",say:"取消"})
  }
  else if(v.changeReview?.checks.violated)actions.push({title:"为什么违反",say:"为什么违反"});
  else if(!v.evidenceChain)actions.push({title:"返回图面",say:"返回图面"})
 }
 if(!data.agent)for(const a of actions)button(options,a,"compact"+(a.id&&a.id===sel?.id?" picked":""),a.id?"point":"go");
 const status=by("selected");
 status.textContent=sel?(v.contactHold?"上次位置 · ":v.selectionHidden?"已收起 · ":"当前 · ")+sel.title:"当前范围 · "+v.title;
 status.title=status.textContent;
 if(sel)status.dataset.id=sel.id;else delete status.dataset.id;
 by("scope").textContent=v.receipt?v.receipt.status:v.undo?"尚未撤销":v.comparison?"尚未应用":data.readOnly?"只读视图":"本地工程";
 by("condition").textContent=v.sourcePassage?"本机原文 · 修订 "+data.revision:v.matingReview?.audit?"只读核对 · 修订 "+data.revision:v.registerReview?"只读核对 · 未写入":v.unresolved?"待查记录 · 未写入":v.formalProof||v.formalReview?"端子映射待查":v.comparison?v.note:data.pending?"预览待确认":v.note||v.title
}
export function panels(data){
 const v=data.scene;
 document.body.dataset.view=v.view||v.kind;
 document.body.toggleAttribute("data-route-summary",Boolean(v.kind==="route"&&v.links.length<=3&&
  !data.pending&&!v.showSource&&!v.comparison&&!v.inspection&&!v.properties&&v.links.every(x=>!x.tone)));
 document.body.toggleAttribute("data-picture",Boolean(v.slidePicture));
 document.body.toggleAttribute("data-coverage",Boolean(v.gapOverview||v.slidePicture||v.markPlot||v.layoutAtlas||v.layoutContrast||v.padContrast||v.projectIndex));
 document.body.toggleAttribute("data-plot",Boolean(v.markPlot));
 document.body.toggleAttribute("data-passage-view",Boolean(v.sourcePassage));
 document.body.toggleAttribute("data-contact-map",Boolean(data.agent&&v.designReview?.mode==="neighbors"));
 document.body.toggleAttribute("data-facet-view",Boolean(v.facetComparison));
 document.body.toggleAttribute("data-rule-view",Boolean(v.ruleReview));
 // Collapse only a duplicate list. Keep source, error, and proposal panels.
 document.body.toggleAttribute("data-statement-view",Boolean(data.agent&&!data.pending&&isStatementView(v)&&
  !v.showSource&&!v.properties&&!v.inspection&&!v.comparison&&!v.unresolved&&
  v.rows.length===v.statements.length&&v.rows.every((row,i)=>row.id===v.statements[i].id)));
 header(v,data);navigation(v);legends(v);details(v);compose(v,data);diagram(v);
 by("toolbar").classList.remove("live-scope");
 if(data.agent&&v.view==="generic"){
  const bar=by("toolbar");
  bar.replaceChildren();
  bar.classList.add("live-scope");
  if(v.back)button(bar,"返回","plain back","back");
  if(v.nav.some(a=>a.say==="回到上层"))button(bar,"回到上层","plain","tree");
  for(const a of v.tools)if(!["选择起点","选择终点"].includes(a.title))button(bar,a,"plain");
  if(v.showSource)for(const a of v.choices)if(a.title.endsWith("条资料依据"))button(bar,a,"plain");
  const ports=v.section==="ports";
  const count=ports?v.totalPorts:v.totalParts;
  const visible=ports?v.rows.length:v.nodes.length;
  dom("span","",ports?"端口清单":"本层部件",bar);
  dom("span","",visible+" / "+count,bar);
  if(v.moreParts||v.partPage||v.chunk)dom("span","","第 "+(v.partPage+1)+(v.partGroups?" / "+v.partGroups:"")+" 组",bar);
  if(v.chunks>1)dom("span","","组内 "+(v.chunk+1)+" / "+v.chunks,bar);
  if(v.crossing)dom("span","",v.crossing+" 条跨组关系",bar);
  if(v.visibleLocalDesigns)dom("span","live-origin","本组本地设计 "+v.visibleLocalDesigns+" 项",bar);
  if(v.statements?.length)dom("span","","声明 "+v.statements.length+" / "+v.totalStatements,bar);
  if(v.ownership)dom("span","","本组 "+v.ownership.groupPorts+" 个端口",bar);
  else if(!v.totalLinks&&v.facet==="structure")dom("span","",ports?"本组没有正式连接":"当前范围没有正式连接",bar)
 }
 const legend=by("legend");
 // The compact footer can repeat a whole note. Never collapse a legend with
 // line symbols, distinct advice or a status that has changed to pending.
 legend.toggleAttribute("data-repeated-note",Boolean((v.netChart||v.matingReview?.route||v.replay||v.ruleReview||v.facetComparison)&&
  legend.childElementCount===1&&legend.firstElementChild.tagName==="SMALL"&&
  legend.textContent&&legend.textContent===by("condition").textContent));
 by("canvas").dataset.id=v.selection?.id||"";
 document.body.dataset.selected=v.selection?.id||"";
 document.body.dataset.review=String(v.comparison||false)
}
