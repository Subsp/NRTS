import {svg,make,action,text,rect,ring,wire,stroke,endpointSymbol,tag} from "./drawing.js";

function taps(p,v){
 const records=[];
 const mid=Math.round(p.w*(v.view==="group"?.38:.5)),pad=18;
 const tone="var(--electrical)";
 function tap(ps,x,y,side,group=false){
  let item=ps;
  if(!group)item={...ps,left:ps.id,right:ps.net,drawA:ps.part,drawB:ps.net};
  else item={...ps,left:ps.id,right:v.net,drawA:ps.id,drawB:v.net};
  const chosen=ps.id===v.selection?.id;
  wire(p.wires,item,[[mid,y],[x,y]],chosen);
  const g=action(p.pins,ps,"port"+(chosen?" picked":""));
  g.dataset.endpoint=ps.id;g.dataset.object=ps.owner||ps.id;
  g.dataset.net=v.net;
  endpointSymbol(g,x,y,"electrical",chosen);
  rect(g,x-12,y-12,24,24,"focus-ring",{stroke:"transparent",fill:"transparent"});
  records.push(y)
 }
 function finish(){
  if(!records.length)return;
  const start=Math.min(...records),end=Math.max(...records);
  const active=svg(p.wires,"g",{class:"net","data-net":v.net});
  active.style.setProperty('--tone',tone);
  stroke(active,[[mid,start],[mid,end]],"lead");
  for(const y of new Set(records))svg(active,"circle",{cx:mid,cy:y,r:4.8,class:"joint"});
  const yy=Math.max(15,start-34);
  if(yy<start-16)stroke(active,[[mid,yy+8],[mid,start]],"lead");
  tag(p.marks,{title:v.netTitle,say:"按功能查看"},mid,yy,v.netTitle,true)
 }
 function bundle(entry,x,y,w,h,side){
  const e=action(p.faces,entry,"device group");
  e.dataset.object=entry.id;
  e.dataset.members=entry.witnesses.join(" ");
  rect(e,x,y,w,h,"outline");
  text(e,x+12,y+h/2,entry.title,"tag","start",w-92);
  text(e,x+w-12,y+h/2,entry.contacts+" 个接点","note","end");
  ring(e,x,y,w,h);
  tap(entry,side>0?x+w:x,y+h/2,side,true)
 }
 function device(n,x,y,w,h,side,expanded){
  const active=n.contacts.some(e=>e.id===v.selection?.id);
  const who=active?n.contacts.find(e=>e.id===v.selection?.id):n.contacts[0];
  const obj=action(p.faces,who,"device"+(active?" picked":""));
  obj.dataset.object=n.id;
  obj.dataset.count=String(n.contacts.length);
  const tight=h<67;
  rect(obj,x,y,w,h,"outline");
  if(active)rect(obj,x+1,y+1,w-2,h-2,"",{fill:"#FFF9E9"});
  if(active)rect(obj,side>0?x+1:x+w-5,y+1,4,h-2,"",{fill:"var(--gold)"});
  if(expanded){
   const head=Math.min(37,Math.max(27,h*.43));
   rect(obj,x+1,y+1,w-2,head,"cap");
   text(obj,x+14,y+head/2,n.where,"tag","start",w-141);
   text(obj,x+w-12,y+head/2,n.title,"note","end",115);
   n.contacts.forEach((pin,i)=>{
    const cy=Math.round(y+head+((i+.5)/n.contacts.length)*(h-head));
    const label=action(p.names,pin,"pin-label");
    if(pin.id===v.selection?.id)rect(label,x+9,cy-12,151,24,"",{fill:"var(--selected)"});
    text(label,x+16,cy,pin.role,"port-label","start",w*.52);
    ring(label,x+8,cy-12,152,24);
    tap(pin,x,cy,-1)
   });
   if(n.contacts.length>1){
    const xb=x+w-28;
    stroke(p.names,[[xb-7,y+head+12],[xb,y+head+12],[xb,y+h-13],[xb-7,y+h-13]],"",{fill:"none",stroke:"#6A7679"});
    text(p.names,xb-15,y+(head+h)/2,"同一器件","note","end")
   }
  }else{
   const tx=side>0?x+14:x+w-14,anchor=side>0?"start":"end";
   const yc=y+h*.5;
   const [layer,area,coordinates]=n.where.split(" · ");
   const split=coordinates&&n.group==="用途待核实";
   const name=split?n.title+" · "+area:n.title;
   const place=split?layer+" · "+coordinates:n.where;
   text(obj,tx,yc-(tight?9:12),name,"title",anchor,w-154);
   text(obj,tx,yc+(tight?11:13),place,"note",anchor,w-154);
   n.contacts.forEach((pin,i)=>{
    const cy=Math.round(y+h*(i+.5)/n.contacts.length);
    const end=side>0?x+w:x;
    const label=action(p.names,pin,"pin-label");
    if(pin.id===v.selection?.id)rect(label,side>0?end-135:end+9,cy-13,126,26,"",{fill:"var(--selected)"});
    text(label,end-side*16,cy,pin.role,"port-label",side>0?"end":"start",140);
    ring(label,side>0?end-143:end+9,cy-13,134,26);
    tap(pin,end,cy,side)
   })
  }
  ring(obj,x+2,y+2,w-4,h-4)
 }
 const full=v.view==="board";
 if(full){
  const order=["温度采集","通道切换","电流监测","时钟通信","电阻支路","板间连接","用途待核实"];
  const compare=(a,b)=>order.indexOf(a.group)-order.indexOf(b.group)||
     (a.group==="温度采集"?(a.side==="底层"?0:1)-(b.side==="底层"?0:1):b.contacts.length-a.contacts.length)||
     (a.position===b.position?a.id.localeCompare(b.id):a.position.localeCompare(b.position,"zh-CN"));
  const parts=v.nodes.slice().sort(compare);
  const sides=[[],[]];
  for(const n of parts){
   const index=n.group==="用途待核实"?(sides[0].length>sides[1].length?1:0):
     ["温度采集","通道切换"].includes(n.group)?0:1;
   sides[index].push(n)
  }
  const count=a=>a.reduce((sum,n)=>sum+n.contacts.length,0);
  // Keep a two-contact part in one card. Row centres follow contact counts, not array indexes.
  const max=Math.max(count(sides[0]),count(sides[1]),1);
  const gap=v.groups.some(g=>g.title==="用途待核实")?78:96, width=mid-gap-pad;
  const rows=Math.max(59,Math.floor((p.h-26)/max));
  for(const [i,items] of sides.entries()){
   let y=18;
   for(const n of items){
    const x=i?mid+gap:pad, height=rows*n.contacts.length;
    device(n,x,y,width,height-8,i?-1:1,false);
    y+=height
   }
  }
 }else{
  const right=mid+Math.round(p.w*.108),rw=p.w-pad-right;
  const bodyX=right-44;
  rect(p.frames,bodyX,17,p.w-pad-bodyX,p.h-33,"band");
  const lab=action(p.names,{title:"收起"+v.group,say:"收起"+v.group},"subheading");
  rect(lab,bodyX+17,5,135,24,"",{fill:"var(--canvas)"});
  text(lab,bodyX+25,17,v.group+"　−","tag");ring(lab,bodyX+17,5,135,24);
  const neighbors=v.neighborGroups||[];
  const gap=Math.floor((p.h-73)/Math.max(1,neighbors.length));
  text(p.names,pad,24,"同网的其他功能","tag");
  neighbors.forEach((item,i)=>bundle(item,pad,45+i*gap,mid-pad-106,Math.min(54,gap-14),1));
  const total=Math.max(1,v.visibleContacts);
  const step=Math.floor((p.h-64)/total);
  let y=41;
  for(const n of v.nodes.slice().sort((a,b)=>b.contacts.length-a.contacts.length)){
   const h=step*n.contacts.length;
   device(n,right,y,rw-16,h-12,-1,true);
   y+=h
  }
 }
 finish()
}

function summary(p,v){
 const perRow=Math.min(3,v.groups.length);
 if(!perRow)return;
 const gap=Math.min(58,p.w*.062);
 const margin=25;
 const width=Math.floor((p.w-margin*2-gap*(perRow-1))/perRow);
 const h=Math.min(148,p.h*.323), yTop=Math.round(p.h*.085), yEnd=p.h-yTop-h;
 const mid=Math.round(p.h*.5);
 const trunk=svg(p.wires,"g",{class:"net","data-net":v.net});
 trunk.style.setProperty("--tone","var(--electrical)");
 const points=[];
 for(const [i,n] of v.groups.entries()){
  const top=i<perRow;
  const x=margin+i%perRow*(width+gap),y=top?yTop:yEnd;
  const box=action(p.faces,n,"device group"+(v.selection?.id===n.id?" picked":""));
  box.dataset.object=n.id;
  box.dataset.members=n.witnesses.join(" ");
  rect(box,x,y,width,h,"outline");rect(box,x+1,y+1,width-2,43,"cap");
  text(box,x+17,y+22,n.title,"title","start",width-55);
  rect(box,x+width-37,y+10,23,23,"icon-square",{rx:3});
  text(box,x+width-25,y+21,"+","title","middle");
  text(box,x+17,y+65,n.device,"tag","start",width-30);
  text(box,x+17,y+91,n.count+" 个器件 · "+n.contacts+" 个接点","","start",width-30);
  if(h>=128)text(box,x+17,y+h-17,n.detail,"note","start",width-30);
  ring(box,x+2,y+2,width-4,h-4);
  const a=x+width/2,cy=top?y+h:y;
  points.push(a);
  wire(p.wires,{...n,left:n.id,right:v.net,drawA:n.id,drawB:v.net},[[a,mid],[a,cy]],false);
  const pin=action(p.pins,n,"port");
  pin.dataset.endpoint=n.id;
  endpointSymbol(pin,a,cy,"electrical");
  rect(pin,a-12,cy-12,24,24,"focus-ring",{fill:"transparent",stroke:"transparent"})
 }
 stroke(trunk,[[Math.min(...points),mid],[Math.max(...points),mid]],"lead");
 for(const x of new Set(points))svg(p.pins,"circle",{cx:x,cy:mid,r:5,fill:"var(--electrical)"});
 const x=points.length>1?(points[0]+points[1])/2:p.w/2;
 tag(p.names,{say:"按位置查看单网",title:v.netTitle},x,mid-19,v.netTitle,true)
}

export function drawCopper(surface,v){
 const width=Math.max(v.view==="group"?830:790,surface.clientWidth);
 const height=Math.max(422,surface.clientHeight,v.view==="board"?59*Math.ceil(v.visibleContacts/2)+26:
   v.view==="group"?Math.max(94*v.visibleContacts+64,70*v.neighborGroups.length+74):410);
 const p=make(surface,width,height,v);
 if(v.view==="bus")summary(p,v);
 else taps(p,v)
}

export function location(parent,v){
 const spot=svg(parent,"svg",{width:168,height:87,viewBox:"0 0 168 87","aria-label":"相对器件分布"});
 rect(spot,1,1,166,85,"",{fill:"#FFF",stroke:"#A5B5B0"});
 for(let x=1;x<4;x++)stroke(spot,[[x*42,2],[x*42,85]],"",{stroke:"#DFE5E1","stroke-dasharray":"3 3"});
 stroke(spot,[[1,43],[167,43]],"",{stroke:"#DFE5E1","stroke-dasharray":"3 3"});
 const id=v.selection?.part;
 for(const t of [...v.points].sort((a,b)=>Number(a.id===id)-Number(b.id===id))){
  if(t.x==null||t.y==null)continue;
  const chosen=t.id===id;
  const cx=10+148*t.x,cy=9+69*t.y;
  const g=svg(spot,"g",{"data-point":t.id});
  if(chosen)svg(g,"circle",{r:7,cx,cy,fill:"var(--gold)",stroke:"var(--ink)","stroke-width":1.3,class:"marker"});
  svg(g,"circle",{r:chosen?2.8:3,cx,cy,fill:chosen?"var(--ink)":"#8C9997"})
 }
}
