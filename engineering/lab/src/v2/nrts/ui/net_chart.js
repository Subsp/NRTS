// Each lane is one whole net on one source layout. A row with a gap gets no wire.
const stateName={complete:"端点完整",incomplete:"待核对",single:"单个器件",empty:"空网"};
const reasons={standalone:"独立焊盘缺少器件归属",owner:"归属器件或位号待查",pin:"缺少引脚映射",
 pin_split:"同一引脚的焊盘落在不同网络",competing_assignments:"同一焊盘有多个归属",
 invalid_key:"无法识别焊盘归属",duplicate_name:"原生网络重名",unaccounted_assignment:"焊盘声明未逐一对应"};
const scopeName={read:"原件核对",add:"局部建模",remove:"撤回网络"};
const state=(c,r)=>c.mode==="add"?"✓ 拟加入":c.mode==="remove"?"− 拟撤回":stateName[r.state];

export function networkNavigation(v,nav,{dom,by,group}){
 const c=v.netChart,r=v.intakeReview;
 by("tree-title").textContent="板内网络";
 group(nav,"当前范围");
 dom("div","progress-item",c.parent||"所属板待核",nav);
 dom("div","progress-item current",c.board,nav);
 if(r){
  group(nav,"原件核对");
  for(const [k,n] of Object.entries(r.counts)){
   if(n)dom("div","progress-item",stateName[k]+"　"+n+" 个",nav)
  }
 }else{
  group(nav,"本次提议");
  dom("div","progress-item current",(c.mode==="add"?"补入 ":"撤回 ")+c.total+" 个网",nav);
  dom("div","progress-item","保留 "+c.previous+" 个原有网络",nav);
  if(c.otherNets)dom("div","progress-item",c.otherNets+" 个网仍在范围外",nav)
 }
}
export function networkHeader(v,tabs,bar,title,dom){
 const c=v.netChart;
 dom("strong","current-tab",scopeName[c.mode],tabs);
 dom("small","",c.mode==="read"?"实线为原件同网":"虚线为本次提议 · 未写入",bar);
 const range=c.rows.length?(c.offset+1)+"–"+(c.offset+c.rows.length)+" / "+c.total+" 个网":"本组为空";
 dom("strong",!c.parent?"grid-caution":"",range,bar);
 dom("h1","",v.title,title).title=v.title
}
export function networkDetails(v,title,box,dom){
 const c=v.netChart,r=v.intakeReview;
 delete title.dataset.id;title.title="";
 dom("strong","",c.mode==="read"?"核对范围":"待确认范围",title);
 const facts=dom("dl","grid-facts",null,box);
 const show=(key,value)=>{
  dom("dt","",key,facts);dom("dd","",value,facts)
 };
 show("原件",c.board+" · "+(c.parent||"所属板待查"));
 if(r){
  const batch=r.batch;
  let summary=batch.nets+" / "+r.scoped+" 个网端点完整";
  if(batch.nets)summary+=" · "+batch.components+" 件 · "+batch.pads+" 个焊盘";
  let risk=r.counts.incomplete+" 个网待核";
  if(r.missingAssignments)risk+="，另有 "+r.missingAssignments+" 处焊盘未定网";
  if(r.unresolvedKeys)risk+="，"+r.unresolvedKeys+" 个键无法定位";
  if(r.blockers.includes("layout.size"))risk+="。全选超出上限，请按器件缩小范围";
  if(r.counts.incomplete||r.missingAssignments||r.unresolvedKeys||r.blockers.includes("layout.size")){
   show("缺口",risk+"。");show("全范围",summary)
  }else{
   show("全范围",summary);show("缺口",risk+"。")
  }
 }else{
  show("整组",(c.mode==="add"?"新增 ":"撤回 ")+c.total+" 个网，保留 "+c.previous+" 个已建网。");
  show("影响",c.mode==="add"?"只记录焊盘归属。可先让我展开某一项。":"撤销上次建模后仍保留历史。原件不会改变。")
 }
}
export function drawNetworks(surface,v,dom){
 const c=v.netChart;
 const area=dom("div","net-sheet",null,surface);
 area.dataset.stage=c.mode;
 if(!c.rows.length){
  dom("p","net-empty","这里没有匹配的网络。可以让我恢复全部网络。",area);
  return
 }
 for(const r of c.rows){
  const lane=dom("section","net-lane",null,area);
  lane.dataset.net=r.net;
  lane.dataset.status=r.state;
  const head=dom("header","net-head",null,lane);
  dom("span","net-state",state(c,r),head);
  dom("strong","net-name",r.name,head);
  dom("span","net-size",r.components+" 件 · "+r.pads+" 焊盘",head);
  const points=r.points.slice(0,surface.clientWidth<600?2:3);
  if(!points.length){
   const info=r.state==="incomplete"?(reasons[r.gap]||"存在无法核实的原件端点"):
      r.state==="complete"?"接点均在折叠的连接器上，可让我展开连接器。":
      r.state==="single"?"只核到一个器件，未建立器件间连接。":"没有可核实的器件接点。";
   dom("div","net-stop",info,lane);
   continue
  }
  const group=dom("div","net-distribution",null,lane);
  const tree=dom("div","net-taps",null,group);
  tree.style.setProperty("--taps",points.length);
  const bus=dom("span","net-bus",null,tree);
  bus.setAttribute("aria-hidden","true");
  for(const p of points){
   const terminal=dom("div","net-tap",null,tree);
   terminal.dataset.pad=p.pad;
   terminal.dataset.part=p.part;
   const device=dom("div","net-housing",null,terminal);
   const cap=dom("div","net-cap",null,device);
   dom("strong","",p.ref,cap);
   dom("span","net-contact","端子 "+p.number,cap);
   dom("span","net-kind",p.purpose,device);
   const model=dom("span","net-model",null,device);
   // Prefer a real separator to an isolated character when a model needs two lines.
   for(const piece of p.model.split(/(?<=[_./-])/)){
    if(model.childNodes.length)model.append(document.createElement("wbr"));
    model.append(document.createTextNode(piece))
   }
  }
  const rest=r.pads-r.folded-points.length;
  const note=[];
  if(rest)note.push("另有 "+rest+" 处接点"+(r.also.length?"，含 "+r.also.join("、"):""));
  if(r.folded)note.push("折叠 "+r.folded+" 处连接器接点");
  if(note.length)dom("div","net-rest",note.join(" · "),group)
 }
}
