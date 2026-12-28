/* Distinct networks occupy disjoint rows. The gaps are never drawn as edges. */
export function segmentNav(v,nav,{by,group,button}){
 const r=v.segmentReview;
 by("tree-title").textContent="版图核对";
 group(nav,r.board);
 button(nav,"返回","plain","back");
 if(r.mode==="comparison"&&r.segments){
  group(nav,"本组网络");
  for(const seg of r.segments)button(nav,{title:seg.network.name,say:"沿第"+seg.number+"段追踪"},"plain")
 }else if(r.contacts){
  group(nav,r.mode==="gaps"?"未核实":"焊盘原行");
  r.contacts.forEach(({point:p},i)=>{
   if(p.index!=null)button(nav,{title:(p.number||"待查")+" · 第 "+p.line+" 行",say:"第"+(i+1)+"项焊盘原行"},"plain")
  })
 }
}
export function segmentDetails(v,title,box,{dom}){
 const r=v.segmentReview;
 delete title.dataset.id;title.title="";
 dom("strong","",r.mode==="quote"?"依据":"调查范围",title);
 const facts=dom("dl","grid-facts",null,box);
 function show(k,value){
  if(!value)return;
  dom("dt","",k,facts);dom("dd","",value,facts)
 }
 if(r.passageProof||r.passages){
  show("版图",r.board+" · 所属板 "+(r.parent||"未核实"));
  show(r.passageProof?"声明原件":"设计文件",r.file+" · "+r.sha.slice(0,12));
  if(r.passages)show("范围",r.passages.system+(r.search?" · 最多查 "+r.search.maxBoundaries+" 处两脚器件":" · 仅核查设计声明"))
 }else{
  show("版图",r.board);
  show("所属板",r.parent||"未核实");
  show("设计文件",r.file);
  show("文件指纹",r.sha.slice(0,12))
 }
 if(r.archive)show("档内位置",r.archive+" · 第 "+r.line+" 行");
 if(r.search){
  if(!r.passages)show("范围","最多 "+r.search.maxBoundaries+" 处两脚器件，内部通路均待证");
  show("未扩大核对",r.search.stops.map(s=>s.network.name).join("、")+(r.search.moreStops?" 等":""))
 }
 if(r.issues){
  if(r.issues.incomplete)show("整张版图",r.issues.incomplete+" 个网络有端点缺口");
  if(r.issues.uncertainAssignments)show("未归属记录",r.issues.uncertainAssignments+" 处")
 }
}
function cell(box,dom,classes,say,interactive){
 const el=dom(say&&interactive?"button":"div","seg-box "+classes,null,box);
 if(say&&interactive){
  el.type="button";el.dataset.say=say;el.setAttribute("aria-label",say)
 }
 return el
}
function device(box,dom,side,say,interactive){
 const p=side.component,pt=side.one;
 const el=cell(box,dom,"seg-part",say,interactive);
 el.dataset.part=p.id;
 if(pt)el.dataset.pad=pt.pad;
 const id=dom("span","seg-id",null,el);
 dom("strong","",p.ref,id);
 dom("b","seg-pin",pt?pt.number+" 脚":side.count+" 个焊盘",id);
 dom("span","seg-model",p.model||"型号待查",el);
 if(p.value)dom("span","seg-rating",p.value,el)
}
function network(box,dom,net,hint,say,interactive){
 const el=cell(box,dom,"seg-net",say,interactive);
 if(net)el.dataset.net=net.id;
 dom("strong","",net?.name||"网络待查",el);
 dom("span","seg-hint",hint,el)
}
function gap(box,dom,g){
 const el=dom("div","seg-gap",null,box);
 el.dataset.part=g.component;
 dom("b","",g.ref,el);
 dom("span","",g.numbers.join(" 脚 / ")+" 脚",el);
 const tag=g.review;
 el.dataset.status=tag?.status||"unknown";
 dom("span","",tag?.text||"内部通路待证",el)
}
function comparison(shell,dom,r,interactive){
 if(!r.segments){
  const stops=r.stops||[];
  if(!stops.length){
   dom("p","seg-empty",r.search.limited||r.search.depthLimited?"达到调查上限，无法判定。":"缺少足够的同网记录。没有跨过缺口推定连接。",shell);
   return
  }
  for(const [i,s] of stops.slice(0,3).entries()){
   const box=cell(shell,dom,"seg-stop","第"+(i+1)+"项缺口",interactive);
   box.dataset.net=s.network.id;
   dom("span","seg-hint","第 "+(i+1)+" 项 · "+s.ref,box);
   dom("strong","",s.network.name,box);
   dom("span","seg-warn",s.network.issues+" 处未核实",box)
  }
  if(stops.length>3||r.moreStops)dom("p","seg-warn","另有未显示的缺口，可缩小到某一脚。",shell);
  return
 }
 for(const [i,s] of r.segments.entries()){
  if(s.before)gap(shell,dom,s.before);
  const group=dom("article","seg-hop",null,shell);
  group.dataset.number=s.number;
  const key="第"+s.number+"段";
  const line=dom("div","seg-line",null,group);
  line.dataset.net=s.network.id;
  device(line,dom,s.left,key+"左端焊盘",interactive);
  network(line,dom,s.network,key+" · "+(s.others?"另有 "+s.others+" 件":"两件同网"),"沿"+key+"追踪",interactive);
  device(line,dom,s.right,key+"右端焊盘",interactive);
  // Show a transition once, immediately before its following segment.
  // A one-row focus also shows the adjacent pending boundary.
  if(r.segments.length===1&&s.after)gap(shell,dom,s.after)
 }
}
function contacts(shell,dom,r,interactive){
 const item=r.part;
 const summary=dom("div","seg-subject",null,shell);
 if(r.mode==="gaps"){
  dom("strong","",r.network.name,summary);
  dom("span","","网络声明 · 第 "+r.network.line+" 行",summary)
 }else{
  dom("strong","",item.ref,summary);
  dom("b","",item.model,summary);
  if(item.value)dom("span","",item.value,summary)
 }
 for(const [i,{warning,point:p}] of r.contacts.entries()){
  const row=dom("article","seg-contact",null,shell);
  const line=dom("div","seg-line seg-two",null,row);
  line.dataset.known=String(p.verified);
  if(p.net)line.dataset.net=p.net;
  const key="第"+(i+1)+"项";
  const el=cell(line,dom,"seg-part",p.index==null?"":key+"焊盘原行",interactive);
  if(p.pad)el.dataset.pad=p.pad;
  if(p.component)el.dataset.part=p.component;
  const id=dom("span","seg-id",null,el);
  dom("strong","",p.ref||"归属待核",id);
  dom("b","seg-pin",(p.number||"待查")+(p.pin?" 脚":" 号焊盘"),id);
  dom("span","seg-hint","第 "+p.line+" 行",el);
  network(line,dom,p.network,p.network?"声明 · "+p.network.line+" 行":"未定位声明",p.network?key+"网络原行":null,interactive);
  if(warning)dom("div","seg-warn",warning,row)
 }
 if(!r.contacts.length)dom("p","seg-empty",r.label,shell)
}
export function drawSegments(surface,v,dom,interactive=true){
 const r=v.segmentReview;
 const box=dom("section","source-grid net-map",null,surface);
 box.dataset.mode=r.mode;
 box.setAttribute("aria-label",v.title);
 const head=dom("div","seg-head",null,box);
 dom("strong","",r.board,head);
 dom("span","",r.label,head);
 if(r.warning)dom("b","seg-warn",r.warning,head);
 if(r.mode==="passage_scopes"){
  for(const [i,item] of r.scopes.entries()){
   const row=cell(box,dom,"seg-scope","第"+(i+1)+"组",interactive);
   dom("b","",(i+1)+" · "+item.title,row);
   dom("span","",item.subtitle,row)
  }
  return
 }
 if(r.passages){
  const a=r.passages;
  const state=dom("div","seg-scope-current",null,box);
  dom("span","",a.scope,state);
  dom("b","",a.declared+" / "+a.total+" 处有设计声明",state);
  if(a.single)gap(box,dom,{...a.single,review:a.single})
 }
 if(r.mode==="quote"){
  if(r.passageProof&&r.cells?.length){
   const grid=dom("dl","mat-cells",null,box);
   for(const [field,value] of r.cells){
    dom("dt","",field,grid);dom("dd","",value,grid)
   }
   dom("span","seg-hint","第 "+(r.offset+1)+"–"+(r.offset+r.cells.length)+" 列，共 "+r.total+" 列",box)
  }else{
   if(!r.passageProof)dom("strong","source-row-title",v.title,box);
   dom("pre","grid-quote",v.quote,box)
  }
 }else if(r.mode==="comparison")comparison(box,dom,r,interactive);
 else contacts(box,dom,r,interactive)
}

// The choices are descriptive labels. Interpretation stays in the dialogue.
export function drawLayoutChoice(surface,v,dom){
 const r=v.layoutChoice,box=dom("section","source-grid layout-locate",null,surface);
 box.dataset.level=r.level;
 box.setAttribute("aria-label",r.scope);
 const intro=dom("div","locate-head",null,box);
 dom("strong","",r.source||r.refs.join("、"),intro);
 if(r.options)dom("small","",(r.offset+1)+"–"+(r.offset+v.nodes.length)+" / "+r.options,intro);
 for(const item of v.nodes){
  const row=dom("article","locate-match",null,box);
  if(item.tone)row.dataset.tone=item.tone;
  dom("strong","",item.name,row);
  dom("span","",item.detail,row);
  if(item.tag)dom("b","",item.tag,row)
 }
 const note=r.level==="inventory"?(r.options?"每网计一次 · 不判断实物导通":"当前筛选下没有版图，文件已保留"):
   r.level==="empty"?"没有用其他位号代替。":"只用于定位 · 实物身份和通路仍待核对";
 dom("small","locate-note",note,box)
}

/* One row per board. The declaration sits between the rows, never on an
   electrical rail. Network identity is a native key, not its printed name. */
export function matingNav(v,nav,{by,group,dom,button}){
 const r=v.matingReview;
 by("tree-title").textContent="板间配接";
 group(nav,r.audit?"已查 "+r.audit.checked+" 条":r.name||v.title);
 if(r.mode==="pair"){
  for(const end of r.ends){
   dom("div","progress-item",end.label+" · "+end.owner,nav)
  }
  if(r.scope)dom("div","progress-item",r.scope,nav)
 }
 button(nav,"返回","plain","back")
}
export function matingDetails(v,title,box,{dom}){
 const r=v.matingReview;
 delete title.dataset.id;title.title="";
 dom("strong","",r.mode==="quote"?"原件位置":"核对范围",title);
 const facts=dom("dl","grid-facts",null,box);
 function show(label,value){
  if(value){dom("dt","",label,facts);dom("dd","",value,facts)}
 }
 if(r.mode==="list"){
  if(r.audit){
   show("已复查",r.audit.files+" 份资料 · "+r.audit.scopes+" 组工况及构型");
   show("已收起",r.audit.hidden+" 条配接声明")
  }else{
   show("来源","整机接线表");
   show("范围","每次仅核对一条配接与两端设计文件。")
  }
 }else if(r.mode==="quote"){
  show("位置",r.archive||r.locator.sheet);show("原行",r.line);
  show("文件指纹",r.sha.slice(0,12))
 }else{
  for(const e of r.ends){
   const position=e.verified?" · 网络第 "+e.network.line+" 行":"";
   show(e.label,([e.file,e.layout].filter(Boolean).join(" · ")||e.reason)+position)
  }
  show("接线表",r.sources===1&&r.row?"第 "+r.row+" 行":r.sources+" 条依据");
  show(r.other?"已折叠":"适用性",r.other||"仅核对设计声明，实物与传输方向待查。")
 }
}
function boardHalf(box,dom,e,interactive){
 const side=dom("section","mat-half",null,box);
 side.dataset.side=e.side;
 const title=dom("div","mat-owner",null,side);
 dom("small","",e.label,title);
 const owners=e.path?.length>2?[e.path[0],"另 "+(e.path.length-2)+" 层",e.owner]:e.path;
 const name=dom("strong","",owners?owners.join(" / "):e.owner,title);
 if(owners)name.title=e.path.join(" / ");
 dom("span","seg-pin",e.port,title);
 if(!e.verified){
  dom("div","mat-missing",e.reason,side);
  return
 }
 const net=e.network;
 const line=dom("div","seg-line mat-line",null,side);
 line.dataset.net=net.id;
 line.dataset.extend=String(e.canTrace);
 if(e.hold)line.dataset.hold="yes";
 const part=cell(line,dom,"mat-port",null,false);
 part.dataset.part=e.component;
 const id=dom("div","seg-id",null,part);
 dom("b","",e.ref,id);
 dom("span","seg-pin",e.number+" 脚",id);
 dom("span","seg-model",e.model||"型号待查",part);
 if(e.count>1)dom("small","seg-hint",e.count+" 个焊盘",part);
 const mid=cell(line,dom,"seg-net","查看"+e.label+"的网络",interactive&&e.canTrace);
 mid.dataset.net=net.id;
 dom("strong","",net.name,mid);
 dom("span","seg-hint","板内网",mid);
 const far=cell(line,dom,"mat-peer",null,false);
 if(e.peer){
  far.dataset.part=e.peer.id;
  const tags=e.peerPins||[];
  const ends=tags.length>1?" · "+tags.length+" 号位":tags.length?" · "+tags[0]:"";
  dom("b","",e.peer.ref+ends,far);
  dom("span","seg-model",e.peer.model||"型号待查",far)
 }else if(e.hold){
  dom("span","seg-warn",e.hold,far)
 }else if(e.canTrace){
  dom("b","",net.components-1+" 个其他器件",far);
  dom("small","seg-hint","可展开",far)
 }else{
  dom("span","seg-warn",e.reason,far)
 }
}
export function drawMating(surface,v,dom,interactive=true){
 const r=v.matingReview;
 const box=dom("section","source-grid net-map mat-map",null,surface);
 box.dataset.mode=r.mode;
 if(r.route)box.dataset.path=r.route;
 box.setAttribute("aria-label",v.title);
 if(r.mode==="list"){
  const head=dom("div","seg-head",null,box);
  dom("strong","",r.audit?r.audit.context||"接线表核对范围":"接线表声明",head);
  dom("span","",r.total?(r.offset+1)+"–"+(r.offset+r.shown)+" / "+r.total:"0 项",head);
  if(r.audit?.summary)dom("div","mat-counts",r.audit.summary,box);
  for(const n of v.nodes){
   const row=dom("article","locate-match",null,box);
   if(n.tone)row.dataset.tone=n.tone;
   dom("strong","",n.name,row);dom("span","",n.detail,row)
  }
  dom("small","seg-hint",r.audit?v.note:"选取后逐端核对原件",box);
  return
 }
 if(r.mode==="quote"){
  const head=dom("div","seg-head",null,box);
  dom("strong","",v.title,head);
  dom("span","",v.note,head);
  if(r.cells){
   const table=dom("dl","mat-cells",null,box);
   for(const [key,value] of r.cells){
    dom("dt","",key,table);dom("dd","",value||"未填写",table)
   }
   dom("span","seg-hint","第 "+(r.offset+1)+"–"+(r.offset+r.cells.length)+" 列，共 "+r.total+" 列",box)
  }else dom("pre","grid-quote",v.quote,box);
  return
 }
 const supported=r.status==="design_pair";
 const header=dom("div","seg-head",null,box);
 dom("strong","",r.name,header);
 dom("span","",r.scope,header);
 dom("b","seg-warn","实物导通和方向待查",header);
 boardHalf(box,dom,r.ends[0],interactive);
 if(r.focus){
  dom("div","mat-boundary"+(r.status==="design_pair"?"":" seg-warn"),r.other,box);
  return
 }
 const bridge=dom("div","mat-boundary",null,box);
 bridge.dataset.known=String(supported);
 dom("b","",supported?("设计配接 · "+r.name):r.reason==="same_design_board"?"板实例待查":r.route?"停在板边界":"仅有声明",bridge);
 dom("span","",supported?"两侧网络独立":"未跨板",bridge);
 boardHalf(box,dom,r.ends[1],interactive)
}
