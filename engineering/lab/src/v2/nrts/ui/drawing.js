// All line segments are derived from the returned endpoint pairs and explicit group witnesses.
// Layout slots affect card locations only. No inferred link, arrow or cross-board shortcut.
const NS="http://www.w3.org/2000/svg";
const meter=document.createElement("canvas").getContext("2d");
const font=getComputedStyle(document.documentElement).getPropertyValue('--nr-font').trim()||'sans-serif';
export const widthOf=(s,size=14,bold=false)=>{
 meter.font=(bold?'600 ':'400 ')+size+'px '+font;
 return Math.ceil(meter.measureText(s).width)
};
export function svg(parent,tag,attrs={},text){
 const e=document.createElementNS(NS,tag);
 for(const [key,v] of Object.entries(attrs))if(v!==null&&v!==undefined)e.setAttribute(key,v);
 if(text!==undefined)e.textContent=text;
 parent.appendChild(e);
 return e
}
export function rect(parent,x,y,width,height,cl,attrs={}){
 return svg(parent,"rect",{x,y,width:Math.max(0,width),height:Math.max(0,height),class:cl,...attrs})
}
export function text(g,x,y,value,cl="",anchor="start",maxWidth){
 if(!value)return;
 const full=String(value);
 let str=full;
 const size=({title:18,note:13,tag:15,number:25,big:32})[cl]||14;
 const bold=['title','tag','number','big','inverse'].includes(cl);
 if(maxWidth&&widthOf(str,size,bold)>maxWidth){
  const symbols=Array.from(str);
  while(symbols.length&&widthOf(symbols.join('')+'…',size,bold)>maxWidth)symbols.pop();
  str=symbols.join('')+'…'
 }
 const t=svg(g,"text",{x,y,class:cl,"text-anchor":anchor,'dominant-baseline':'central'},str);
 if(str!==full){
  t.dataset.full=full;
  const box=svg(g,'title',{},full);
  box.dataset.original="true";
  t.parentElement.setAttribute('aria-label',full)
 }
 return t
}
const tone=(e,key)=>e.style.setProperty('--tone','var(--'+(key||'unclassified')+')');
export function action(g,entry,cls="",key,when,aria){
 const id=key||entry?.id,cmd=when||entry?.say;
 const item=svg(g,"g",{class:cls,"data-id":id});
 if(cmd){
  item.dataset.say=cmd;
  item.setAttribute("role","button");
  item.setAttribute("aria-label",aria||entry?.title||cmd);
  item.setAttribute("tabindex","0");
  svg(item,"title",{},aria||entry?.detail||cmd)
 }
 return item
}
export function ring(g,x,y,w,h){return rect(g,x,y,w,h,"focus-ring",{stroke:"transparent",fill:"none","pointer-events":"none"})}
export const pathData=points=>points.map(([x,y],i)=>(i?"L":"M")+x+" "+y).join(" ");
export function stroke(g,pts,css="lead",attrs={}){
 return svg(g,"path",{d:pathData(pts),class:css,...attrs})
}
export function endpointSymbol(g,x,y,domain,sel=false){
 tone(g,domain);
 if(sel)svg(g,"circle",{cx:x,cy:y,r:10,fill:"none",stroke:"var(--under)","stroke-width":5});
 if(domain==="mechanical")rect(g,x-6,y-6,12,12,"halo");
 else svg(g,"circle",{cx:x,cy:y,r:5.1,class:"halo"})
}
export function indicator(g,x,y,checked,invalid=false){
 rect(g,x,y,16,16,"",{fill:checked?"#24282B":"white",rx:2,stroke:invalid?"#9D3422":"#364043","stroke-width":1.3});
 if(checked)stroke(g,[[x+3,y+8],[x+7,y+12],[x+13,y+4]],"",{stroke:"#fff","stroke-width":2,fill:"none"});
 if(invalid)text(g,x+8,y+8,"!","warning","middle")
}
export function aligned(box,face,n=0){
 const {x,y,w,h}=box;
 return face=="w"?[x,y+h*.5+n]:face=="e"?[x+w,y+h*.5+n]:face=="s"?[x+w*.5+n,y+h]:[x+w*.5+n,y]
}
export function make(surface,w,h,data){
 const root=svg(surface,"svg",{xmlns:NS,class:"diagram",width:w,height:h,viewBox:"0 0 "+w+" "+h,
  "aria-label":data.title,"data-view":data.view});
 const layers={};
 for(const layer of ["frames","wires","faces","names","pins","marks"])layers[layer]=svg(root,"g",{"data-layer":layer});
 return {root,w,h,...layers}
}
export function wire(parent,e,pts,selected,hit=true){
 const g=action(parent,e,["wire",selected?"picked":"",e.candidate?"candidate":"",e.invalid?"invalid":""].join(" "),
  null,null,e.title+" · "+(e.detail||""));
 tone(g,e.domain);
 g.dataset.pair=[e.left,e.right].join(" ");
 g.dataset.items=[e.drawA,e.drawB].filter(Boolean).join(" ");
 g.dataset.domain=e.domain;
 if(e.candidate)g.dataset.candidate="true";
 if(e.removing)g.dataset.removing="true";
 stroke(g,pts,selected?"under":"over");
 stroke(g,pts,"lead");
 if(hit)stroke(g,pts,"hit focus-ring");
 if(e.direction&&!e.invalid){
  const normal=e.direction[0]===e.left;
  const end=normal?pts.at(-1):pts[0],before=normal?pts.at(-2):pts[1];
  const dist=Math.hypot(end[0]-before[0],end[1]-before[1]);
  if(dist>26){
   const a=Math.atan2(end[1]-before[1],end[0]-before[0]);
   const xf=end[0]-Math.cos(a)*12,yf=end[1]-Math.sin(a)*12;
   const marker=svg(g,'path',{class:'arrow',d:'M-10 -5L0 0L-10 5Z',fill:'var(--tone)',transform:'translate('+xf+' '+yf+') rotate('+(180*a/Math.PI)+')'});
   marker.dataset.origin=(e.directionSources||[]).join(' ')
  }
 }
 return g
}
export function tag(g,e,x,y,label,chosen=false,max=200){
 const wid=Math.min(max,widthOf(label,14,chosen)+16);
 if(wid<widthOf(label)+3)return;
 const obj=action(g,e,"wire-tag");
 rect(obj,x-wid/2,y-12,wid,24,"",{rx:2,fill:chosen?"#24282B":"var(--canvas)"});
 text(obj,x,y-1,label,chosen?"inverse":"", "middle");
 ring(obj,x-wid/2,y-12,wid,24);
 return obj
}
function buttonAt(parent,x,y,label,cmd,options={}){
 const w=widthOf(label)+24,chosen=options.chosen;
 const g=action(parent,{say:cmd,title:label},"diagram-action",options.id);
 rect(g,x,y,w,31,"",{fill:chosen?"var(--selected)":"#fff",stroke:"#A7B2AF",rx:3});
 text(g,x+12,y+15,label);ring(g,x,y,w,31);
 return g
}
function band(p,label,x,y,w,h){
 const frame=svg(p.frames,"g",{class:"section"});
 rect(frame,x,y,w,h,"band");
 const width=widthOf(label,15,true)+18;
 rect(frame,x+12,y-12,width,23,"",{fill:"var(--canvas)"});
 text(frame,x+21,y,label,"tag")
}
function section(p,entry,x,y,w,h,sel,caption=""){
 const f=action(p.frames,entry,"section container"+(entry.id===sel?" picked":""));
 rect(f,x,y,w,h,"band",{fill:"#EEF2EF",stroke:sel===entry.id?"var(--charcoal)":"#97A8A4"});
 rect(f,x,y,w,38,"cap");
 rect(f,x,y,4,38,"",{fill:"#F3C642"});
 text(f,x+16,y+19,entry.title,"title");
 text(f,x+w-14,y+19,caption,"note","end",w-widthOf(entry.title,18,true)-50);
 ring(f,x,y,w,h);return f
}
function plus(g,x,y,n){
 const cmd='展开'+n.title;
 const obj=action(g,{id:n.id,say:cmd,title:cmd},"expand");
 rect(obj,x-12,y-12,24,24,"icon-square",{rx:3});
 stroke(obj,[[x-5,y],[x+5,y]],"",{stroke:"#333B3C","stroke-width":1.8});
 stroke(obj,[[x,y-5],[x,y+5]],"",{stroke:"#333B3C","stroke-width":1.8});
 ring(obj,x-12,y-12,24,24)
}
function box(n,x,y,w,h,options={}){return {n,x:Math.round(x),y:Math.round(y),w:Math.round(w),h:Math.round(h),...options}}
function card(p,b,sel){
 const {n,x,y,w,h}=b;
 const chosen=n.id===sel;
 const g=action(p.faces,n,"device object-card"+(chosen?" picked":""));
 g.dataset.object=n.id;
 const head=b.head||Math.min(h*.48,40);
 rect(g,x,y,w,h,"outline");
 rect(g,x+1,y+1,w-2,head-1,"cap");
 if(chosen)rect(g,x+6,y+8,3,head-16,"",{rx:1.5,fill:"var(--gold)"});
 stroke(g,[[x+1,y+head],[x+w-1,y+head]],"",{stroke:"#D2DAD6"});
 const expandable=(n.slot==="protectionPanel"||n.expand)&&!b.noExpand;
 text(g,x+12,y+head/2,b.functionTitle?n.note:b.short||n.title,"title","start",w-(expandable?49:23));
 if(b.functionTitle)text(g,x+12,y+head+22,n.title,"tag","start",w-24);
 if(b.caption)text(g,x+12,y+h-20,b.caption,"note","start",w-24);
 ring(g,x+2,y+2,w-4,h-4);
 if(expandable)plus(p.marks,x+w-19,y+head/2,n);
 return g
}
function keyXY(b,side){
 const height=b.head||Math.min(b.h*.48,40);
 const edge=(b.h+height)/2;
 const n=side==="w"||side==="e"?height*.5:0;
 return aligned(b,side,n)
}
function partName(e,side){return (side===0?e.sourceName:e.targetName).split(' · ').at(-1)}
function safeName(e,slot,b,side){
 if(b.hidePorts)return "";
 if(b.portNames)return b.portNames[e.domain]||"";
 return partName(e,side)
}

class Layout{
 constructor(p,v){
  this.p=p;this.v=v;this.sel=v.selection?.id;
  this.boxes={};this.locations={};this.labels=[];this.endpoints=new Map();this.mapped=new Set();
  this.ids=v.slots||{};
  this.rows=new Map(v.nodes.map(n=>[n.id,n]));this.targets=new Map(v.selectable.map(n=>[n.id,n]))
 }
 put(slot,x,y,w,h,opt={}){
  const id=this.ids[slot]||slot, n=this.rows.get(id);
  if(!n)return;
  const b=box(n,x,y,w,h,opt);
  this.boxes[id]=b;
  if(!b.blank)card(this.p,b,this.sel);
  return b
 }
 at(slot,domain,side,x,y,options={}){
  const id=this.ids[slot]||slot;
  const entry={point:[Math.round(x),Math.round(y)],side,...options};
  this.locations[id+'|'+domain]=entry
 }
 point(e,k,b,other){
  const id=b.n.id;
  const uid=k?e.right:e.left;
  const custom=this.locations[id+'|'+uid]||this.locations[id+'|'+e.domain];
  if(custom)return custom;
  const left=b.x+b.w/2<other.x+other.w/2;
  const side=left?"e":"w";
  return {point:keyXY(b,side),side}
 }
 pin(e,k,b,pos){
  const [x,y]=pos.point;
  const uid=e.endpoints[k];
  const id=uid+"@"+x+","+y;
  if(this.endpoints.has(id))return;
  this.endpoints.set(id,true);
  let item=this.targets.get(uid);
  if(!item||this.v.comparison)item={id:uid,title:k?e.targetName:e.sourceName,say:e.say};
  // Several graph edges can share the same port. Rendering order must not
  // make a bad suggestion unreachable or recolour the physical endpoint.
  const wrong=this.v.links.filter(link=>link.invalidEndpoints?.includes(uid));
  const repair=wrong.find(link=>link.id===this.sel)||(wrong.length===1?wrong[0]:null);
  if(repair)item={id:uid,title:item.title+" · "+repair.toggle,say:repair.toggle};
  if(this.v.correction?.port===uid)item={id:uid,title:this.v.correction.say,say:this.v.correction.say};
  const chosen=uid===this.sel||this.sel===e.id;
  if(this.v.correction?.port===uid){
   const hint=action(this.p.marks,item,"correct-port");
   svg(hint,"circle",{cx:x,cy:y,r:15,fill:"transparent",stroke:"#B07408","stroke-width":2.5,"stroke-dasharray":"4 3"});
   ring(hint,x-15,y-15,30,30)
  }
  const side=pos.side;
  const g=action(this.p.pins,item,"port"+(uid===this.sel?" picked":""));
  g.dataset.endpoint=uid;g.dataset.object=b.n.id;g.dataset.link=e.id;
  const label=pos.label??safeName(e,b.n.slot,b,k);
  if(label&&["e","w"].includes(side)){
   const sign=side==="w"?1:-1;
   const where=pos.labelSide==="outside"?-sign:sign;
   text(g,x+where*13,y+(pos.dy||0),label,"port-label",where>0?"start":"end",pos.width||b.portWidth||b.w-25)
  }
  const domain=e.endpointDomains?.[k]||e.domain;
  if(repair)svg(g,"circle",{cx:x,cy:y,r:10,fill:"none",stroke:"#9D3422","stroke-width":2,"stroke-dasharray":"3 2"});
  endpointSymbol(g,x,y,domain,chosen&&!repair);
  rect(g,x-12,y-12,24,24,"focus-ring",{fill:"transparent",stroke:"transparent"});
  return g
 }
 plot(options={}){
  const {v,p}=this;
  const active=v.selection?.id;
  const shown=v.links.filter(e=>!options.skip?.(e)).slice().sort((a,b)=>Number(a.id===active)-Number(b.id===active));
  for(const e of shown){
   const b=this.boxes[e.drawA],c=this.boxes[e.drawB];
   if(!b||!c||b===c)continue;
   const a=this.point(e,0,b,c),d=this.point(e,1,c,b);
   const [ax,ay]=a.point,[dx,dy]=d.point;
   const middle=options.route?.(e,a,d);
   const between=middle||((Math.abs(ay-dy)<.1||Math.abs(ax-dx)<.1)?[]:
      [[Math.round((ax+dx)/2),ay],[Math.round((ax+dx)/2),dy]]);
   const pts=[a.point,...between,d.point];
   const picked=e.id===active;
   wire(options.foreground?.(e)?p.names:p.wires,e,pts,picked);
   this.mapped.add(e.id);
   this.pin(e,0,b,a);this.pin(e,1,c,d);
   const label=options.label?.(e,a,d);
   if(label)tag(p.names,e,...label.slice(0,3),picked,label[3]||170);
   if(e.candidate&&!e.removing){
    const x=(ax+dx)/2,y=e.invalid&&Math.abs(ay-dy)>90?Math.min(ay,dy)+2:(ay+dy)/2;
    const check=action(p.marks,{id:e.id,title:e.toggle,say:e.toggle},"toggle");
    check.setAttribute("role","checkbox");check.setAttribute("aria-checked",String(e.selected));
    rect(check,x-17,y+3,34,27,"",{rx:3,fill:e.invalid?"#FFDED0":"var(--selected)"});
    indicator(check,x-8,y+8,e.selected,e.invalid);
    ring(check,x-17,y+3,34,27)
   }
  }
 }
}

const power="powerUnit",board="protectionPanel",drive="driveBoard",motor=drive+"::motor",table="turntable",
 fuse=board+"::fuse",shunt=board+"::shunt",lens="lens",sensor="sensorBoard",camera=sensor+"::camera",
 process="processorBoard", recorder=process+"::recorder",cooler="heatSink",pump="pump";
function joinLabel(e,a,b){
 const [x,y]=a.point,[u,v]=b.point;
 if(Math.abs(y-v)>.5)return;
 const gap=Math.abs(u-x);
 if(gap<widthOf(e.title)+22)return;
 return [(x+u)/2,y-19,e.title,gap-12]
}
function overview(L){
 const {p,v}=L,{w,h}=p;
 const compact=v.view==="system"||v.view==="build";
 const editing=v.view==="build";
 const border=18,pad=42, span=w-pad*2;
 let topH=compact?h*.565:h*.285, topY=22;
 const endH=compact?h*.345:h*.295, endY=h-endH-18;
 const bw=Math.min(214,span*(compact?.235:.204)), gap=(span-bw*(compact?3:4))/(compact?2:3);
 const x=i=>Math.round(pad+(bw+gap)*i);
 band(p,"供电与驱动",border,topY,w-2*border,topH);
 band(p,"图像采集",border,endY,w-2*border,endH);
 const ch=compact?Math.min(96,(topH-68)/2):Math.min(92,topH-40);
 const y0=compact?topY+29:topY+(topH-ch)/2;
 const y1=topY+topH-ch-20;
 const props={head:Math.min(38,ch*.45),portWidth:bw/2-15};
 const a=L.put(power,x(0),y0,bw,ch,props);
 const b=L.put(board,x(1),y0,bw,ch,props);
 const d=L.put(drive,x(2),y0,bw,ch,props);
 const t=L.put(table,x(compact?1:3),compact?y1:y0,bw,ch,{...props,portWidth:bw-26});
 if(compact){
  const m=L.put(motor,x(2),y1,bw,ch,props);
  if(m&&d){
   const at=Math.round(m.x+m.w*.78);
   L.at(drive,"electrical","w",d.x,keyXY(d,"w")[1],{label:"输入端"});
   const rail=v.links.find(e=>e.drawA===d.n.id&&e.drawB===m.n.id);
   if(rail){
    // The board inlet is one port. Both harness and rail must use this same hit target.
    L.at(drive,rail.left,"w",d.x,Math.round(keyXY(d,"w")[1]),{label:"输入端"});
    L.at(motor,rail.right,"n",at,m.y)
   }
  }
 }else{
  const y2=topY+topH+Math.max(22,(endY-topY-topH)*.19);
  const hh=Math.min(124,endY-y2-24);
  band(p,"共用散热",border,y2-8,w-2*border,hh+16);
  const sink=L.put(cooler,w*.331,y2+8,w*.222,hh-16,{head:32,portWidth:75});
  const pc=L.put(pump,x(0),y2+8,bw,hh-16,{head:32});
  if(sink&&d){
   L.at(drive,"thermal","s",d.x+d.w*.5,d.y+d.h);
   const ht=sink.y+sink.h;
   for(const e of v.links.filter(e=>e.domain==="thermal")){
    const hi=e.drawA===d.n.id;
    L.at(cooler,e.right,"e",sink.x+sink.w,ht-(hi?45:15),{label:partName(e,1),width:68})
   }
  }
 }
 const imageW=compact?bw:Math.min(210,span*.235);
 const imageH=Math.min(128,endH-37);
 const imageTop=Math.round(endY+(endH-imageH)/2+4);
 const imageLast=pad+span-imageW;
 const imageX=compact?x(1):Math.min(w*.455,imageLast-imageW-110);
 const cY=imageTop+imageH;
 const l=L.put(lens,pad,imageTop,imageW,imageH,{head:34});
 const s=L.put(sensor,imageX,imageTop,imageW,imageH,{head:34,portWidth:imageW*.5-12});
 const r=L.put(process,imageLast,imageTop,imageW,imageH,{head:34});
 const mainY=cY-47;
 if(l&&s&&r){
  L.at(sensor,"data","e",s.x+s.w,mainY,{label:"视频输出"});
  L.at(process,"data","w",r.x,mainY,{label:"视频输入"});
  L.at(sensor,"software","e",s.x+s.w,cY-16,{label:"控制输入"});
  L.at(process,"software","w",r.x,cY-16,{label:"控制输出"});
  L.at(sensor,"optical","w",s.x,mainY,{label:"光学输入"});
  L.at(lens,"optical","e",l.x+l.w,mainY);
  L.at(sensor,"thermal","n",s.x+s.w-26,s.y)
 }
 L.plot({
  route(e,a,b){
   if(e.invalid&&Math.abs(a.point[1]-b.point[1])>90){
    const x=b.point[0]+(b.side==="w"?-13:13);
    return [[x,a.point[1]],[x,b.point[1]]]
   }
   if(e.domain==="thermal")return [[a.point[0],b.point[1]]];
   if(compact&&e.drawA===L.ids[drive]&&e.drawB===L.ids[motor]){
    const channel=(d.y+d.h+b.point[1])/2;
    return [[a.point[0],channel],[b.point[0],channel]]
   }
   if(e.candidate&&e.role==="flow"){
    const off=36;
    return [[a.point[0],a.point[1]-off],[b.point[0],b.point[1]-off]]
   }
  },
  label(e,a,b){
   if(e.domain==="thermal"){
    const x=a.point[0]+50, y=(a.point[1]+b.point[1])/2;
    return [x,y,e.title,95]
   }
   if(e.candidate&&e.role==="flow")return [(a.point[0]+b.point[0])/2,a.point[1]-54,e.title];
   if(e.domain==="software"&&editing)return;
   if(e.domain==="software")return [(a.point[0]+b.point[0])/2,a.point[1]+15,"控制",62];
   if(e.domain==="data"&&editing)return;
   return joinLabel(e,a,b)
  }
 })
}
function focusPower(L,adjacent){
 const {p,v}=L,{w,h}=p;
 const pad=33, usable=w-pad*2, cardW=Math.round(usable*.198);
 const x=i=>pad+i*(usable-cardW)/3;
 const py=Math.round(h*(adjacent?.145:.205)), bh=Math.min(adjacent?126:148,h*.29);
 const slots=adjacent?[power,board,motor,table]:[power,board,drive,motor];
 if(adjacent){
  band(p,"电机供电",16,py-28,x(2)+cardW, bh+60);
  band(p,"机械驱动",x(3)-16,py-28,cardW+32,bh+60)
 }else{
  text(p.names,pad,py-36,"供电侧","note");
  text(p.names,w-pad,py-36,"负载侧","note","end");
  stroke(p.frames,[[pad+65,py-34],[w-pad-65,py-34]],"",{stroke:"#A6B6B0","stroke-dasharray":"3 4"})
 }
 for(const [i,key] of slots.entries()){
  const b=L.put(key,x(i),py,cardW,bh,{functionTitle:!adjacent,head:39,portWidth:cardW/2-14});
  if(!b)continue;
  if(!adjacent){
   const y=py+bh-23;
   for(const e of v.links){
    if(e.drawA===b.n.id)L.at(key,e.left,"e",b.x+b.w,y,{label:i===1?"输出端":partName(e,0)});
    if(e.drawB===b.n.id)L.at(key,e.right,"w",b.x,y,{label:i===1?"输入端":partName(e,1)})
   }
  }
  if(!adjacent&&key===drive){
   for(const e of v.links){
    if(e.drawA===b.n.id||e.drawB===b.n.id){
     const port=e.drawA===b.n.id?e.left:e.right;
     L.at(key,port,"w",b.x,py+bh-23,{label:""})
    }
   }
  }
  if(key===motor&&adjacent)L.at(motor,"thermal","s",b.x+b.w*.5,b.y+b.h)
 }
 if(adjacent){
  const y=h*.63, bh=Math.min(130,h*.3);
  band(p,"共用散热",16,y-21,w-32,bh+40);
  const sink=L.put(cooler,x(1),y,cardW+40,bh,{head:36,portWidth:76});
  const source=L.put(pump,x(0),y,cardW,bh,{head:36});
  const cam=L.put(camera,x(3),y,cardW,bh,{head:36});
  for(const e of v.links.filter(e=>e.domain==="thermal")){
   if(!sink)continue;
   const upper=e.drawA===L.ids[motor];
   const yy=sink.y+sink.h-(upper?56:22);
   L.at(cooler,e.right,"e",sink.x+sink.w,yy);
   if(!upper&&cam)L.at(camera,e.left,"w",cam.x,yy)
  }
  L.plot({
   route(e,a,b){if(e.domain==="thermal"&&e.drawA===L.ids[motor])return [[a.point[0],b.point[1]]]},
   label(e,a,b){if(e.domain==="thermal"&&e.drawA===L.ids[motor])return [a.point[0]+50,(a.point[1]+b.point[1])/2,e.title];
     return joinLabel(e,a,b)}
  });
  return
 }
 L.plot({label:(e,a,b)=>e.drawA===L.ids[drive]?null:joinLabel(e,a,b),foreground:e=>e.drawA===L.ids[drive]});
 const bottom=Math.round(h*.665),summary=v.summaries.find(s=>s.owner===L.ids[board]);
 const ww=Math.round(w*.47),xh=Math.min(120,h-bottom-22),bx=Math.round(w*.155);
 const panel=L.rows.get(L.ids[board]);
 if(panel){
  stroke(p.frames,[[x(1)+cardW/2,py+bh],[x(1)+cardW/2,bottom]],"",
   {stroke:"#8E9E9A","stroke-dasharray":"5 4"});
  const summaryBox=action(p.faces,{title:"展开保护板",say:"展开保护板"},"summary");
  summaryBox.dataset.witnesses=summary?.witnesses.join(' ')||"";
  rect(summaryBox,bx,bottom,ww,xh,'outline');
  rect(summaryBox,bx+.5,bottom+.5,ww-1,32,'cap');
  text(summaryBox,bx+14,bottom+16,"保护板内部","tag");
  text(summaryBox,bx+ww-14,bottom+16,"展开接线 ›","note","end");
  text(summaryBox,bx+14,bottom+(xh+32)/2,summary?
    summary.external.length+" 段板内接线　·　"+summary.internal.length+" 段器件内部通路":"内部通路未确认",
    summary?"":"warning","start",ww-28);
  ring(summaryBox,bx,bottom,ww,xh)
 }
 const tx=bx+ww+36;
 text(p.names,tx,bottom+16,"相邻通路","tag");
 buttonAt(p.marks,tx,bottom+39,"机械与散热","电机与相邻通路");
 buttonAt(p.marks,tx+119,bottom+39,"图像采集","图像采集")
}
function protect(L){
 const {p,v}=L,{w,h}=p;
 const classic=v.view==="inside";
 const boardNode=L.rows.get(L.ids[board]);
 const space=Math.round(w*.21),innerW=w-2*space,top=classic?Math.max(30,h*.12):Math.max(62,h*.21);
 const height=Math.round((h-top)*(classic?.865:.85));
 if(!boardNode)return;
 section(p,boardNode,space,top,innerW,height,L.sel,"板内接线 "+v.wiring.length+" 段");
 const bounding=L.put(board,space,top,innerW,height,{blank:true,hidePorts:true});
 const by=top+height/2;
 const cw=Math.round(innerW*.32),margin=innerW*.107;
 const cwHeight=Math.min(classic?106:158,height*(classic?.35:.6));
 const fy=classic?top+height*.22:by-cwHeight/2+12;
 const sy=classic?top+height*.66:fy;
 const ratings=v.ratings||[];
 const fmt=k=>{
  const r=ratings.find(x=>x.part===L.ids[k]);
  return r?.rated!=null?"额定 "+r.rated+" 安":"额定值未知"
 };
 const fb=L.put(fuse,space+margin,fy,cw,cwHeight,{caption:fmt(fuse),head:34,hidePorts:true});
 const sb=L.put(shunt,w-space-margin-cw,sy,cw,cwHeight,{caption:fmt(shunt),head:34,hidePorts:true});
 const fyc=Math.round(fy+cwHeight*.56),syc=Math.round(sy+cwHeight*.56);
 const extH=Math.min(92,cwHeight);
 const extW=space-74;
 const src=L.put(power,17,fyc-(extH+34)*.5,extW,extH,{head:34});
 const dst=L.put(drive,w-17-extW,syc-(extH+34)*.5,extW,extH,{head:34});
 for(const [b,key,y,left] of [[fb,fuse,fyc,true],[sb,shunt,syc,false]]){
  if(!b)continue;
  const inside=v.internal.find(e=>e.a===b.n.id);
  for(const e of v.links){
   if(e.drawA===b.n.id)L.at(key,e.left,"e",b.x+b.w,y);
   if(e.drawB===b.n.id)L.at(key,e.right,"w",b.x,y)
  }
  if(inside){
   const part=action(p.names,inside,"internal"+(L.sel===inside.id?" picked":""));
   const center=b.x+b.w/2;
   tone(part,inside.domain);
   part.dataset.internal=inside.id;
   const pts=[[b.x,y],[b.x+b.w,y]];
   if(L.sel===inside.id)stroke(part,pts,"under");
   stroke(part,pts,"lead");
   rect(part,center-23,y-9,46,18,"",{fill:"white",stroke:"#33433E","stroke-width":1.7});
   stroke(part,[[center-21,y],[center+21,y]],"lead");
   stroke(part,pts,"hit focus-ring")
  }else text(p.names,b.x+b.w/2,y,"待确认","warning","middle")
 }
 for(const e of v.links){
  const uid=e.drawA===bounding.n.id?e.left:e.drawB===bounding.n.id?e.right:null;
  if(!uid)continue;
  const entry=e.drawA===L.ids[power]||e.drawB===L.ids[fuse];
  L.at(board,uid,entry?"w":"e",entry?space:w-space,entry?fyc:syc,{label:""});
 }
 if(src)L.at(power,"electrical","e",src.x+src.w,fyc);
 if(dst)L.at(drive,"electrical","w",dst.x,syc);
 text(p.names,space+6,fyc-22,"输入端","note");
 text(p.names,w-space-6,syc-22,"输出端","note","end");
 L.plot({label(e,a,b){
   if(e.drawA===L.ids[fuse]&&e.drawB===L.ids[shunt]){
    const x=(a.point[0]+b.point[0])/2,y=(a.point[1]+b.point[1])/2;
    return classic?[x+55,y,"器件间接线"]:[x,y-23,"板内连接",Math.abs(a.point[0]-b.point[0])-6]
   }
 }});
 if(!classic){
  const ids=v.parts?.backbone||[];
  if(ids.length)backbone(p,ids);
  else text(p.names,space,top-31,v.note,"tag")
 }
}
function backbone(p,items){
 const x=30,span=(p.w-60)/items.length;
 for(const [i,n] of items.entries()){
  const w=span*.73,xc=x+span*i+span/2;
  rect(p.frames,xc-w/2,8,w,35,"",{fill:n.active?"var(--charcoal)":"white",stroke:"#AAB6B1"});
  text(p.names,xc,25,n.title,n.active?"inverse":"tag","middle",w-18);
  if(i&&!n.breakBefore)stroke(p.frames,[[xc-span+w/2,25],[xc-w/2,25]],"",{stroke:"#728A7D","stroke-dasharray":"3 3"})
 }
}
function optics(L){
 const {p,v}=L,{w,h}=p;
 const isTrace=v.view==="trace";
 const top=h*.17,height=h*.63;
 const outer=20,sStart=isTrace?outer:w*.245, sEnd=isTrace?w*.412:w*.552, rStart=isTrace?w*.585:w*.7;
 const center=Math.round(top+h*.24);
 const receiver=w-outer-rStart;
 for(const [key,x,width] of [[sensor,sStart,sEnd-sStart],[process,rStart,receiver]]){
  const n=L.rows.get(L.ids[key]);if(!n)continue;
  section(p,n,x,top,width,height,L.sel,"");
  L.put(key,x,top,width,height,{blank:true,hidePorts:true})
 }
 const cw=Math.min(196,Math.floor((sEnd-sStart)*.68)),ch=Math.min(109,h*.233);
 const cam=L.put(camera,sStart+(sEnd-sStart-cw)/2,center-(ch+34)*.5,cw,ch,{head:34,portWidth:cw*.5-16});
 const rec=L.put(recorder,rStart+(receiver-cw)/2,center-(ch+34)*.5,cw,ch,{head:34});
 if(!isTrace)L.put(lens,outer,center-(ch+34)*.5,sStart-outer-78,ch,{head:34});
 L.at(sensor,"data","e",sEnd,center);
 L.at(process,"data","w",rStart,center);
 L.at(sensor,"software","e",sEnd,top+height*.8);
 L.at(process,"software","w",rStart,top+height*.8);
 if(cam)L.at(camera,"data","e",cam.x+cam.w,center,{label:"帧输出"});
 if(rec)L.at(recorder,"data","w",rec.x,center);
 L.plot({label(e,a,b){
   if(e.domain==="optical")return [(.5*(a.point[0]+b.point[0])),center-22,"光学连接"];
   if(e.role==="interface"||e.domain==="software")return joinLabel(e,a,b)
 }});
 text(p.names,sEnd-14,center+ch*.5+9,"视频输出","note","end");
 text(p.names,rStart+14,center+ch*.5+9,"视频输入","note");
 if(!isTrace){
  text(p.names,sEnd-14,top+height*.8,"控制输入","tag","end");
  text(p.names,rStart+14,top+height*.8,"控制输出","tag")
 }else{
  text(p.names,sStart+22,top+height*.76,"帧起点 · "+(cam?.n.title||"待核实"),"tag");
  text(p.names,w-outer-22,top+height*.76,"终点 · "+(rec?.n.title||"待核实"),"tag","end");
  const stepW=(w-2*outer)/3;
  for(const [i,e] of v.rows.entries()){
   const g=action(p.marks,e,"stage");
   const x=outer+i*stepW;
   rect(g,x,h-55,stepW-1,42,"",{fill:e.id===L.sel?"var(--selected)":"#fff",stroke:"#C3CFCA"});
   text(g,x+16,h-34,e.title,"tag","start",stepW-32);ring(g,x,h-55,stepW-1,42)
  }
 }
}

function values(L){
 const {v,p}=L,{w,h}=p;
 const a=v.analysis;
 const gap=w*.104,x0=22,ww=(w-x0*2-gap*2)/3,x1=x0+ww+gap,x2=x1+ww+gap;
 const ch=Math.min(150,h*.31);
 const ys=[Math.round(h*.31),Math.round(h*.74)],center=(ys[0]+ys[1])/2;
 const compared=a.demand.value!=null;
 const dh=ch+36,hh=center-dh/2;
 text(p.names,x0,29,"模型输入","tag");
 text(p.names,x1,29,"连续电流估算","tag");
 text(p.names,x2,29,"额定值核对","tag");
 function term(item,x,y,width,height,title){
  const record=L.targets.get(item.id)||item;
  const g=action(p.faces,record,"measure"+(L.sel===item.id?" picked":""));
  g.dataset.object=item.id||"";
  rect(g,x,y,width,height,"outline");
  rect(g,x+1,y+1,width-2,38,"cap");
  text(g,x+14,y+20,title,"title","start",width-24);
  ring(g,x+2,y+2,width-4,height-4);
  return g
 }
 function dep(pts,valid,from,to){
  const g=svg(p.wires,"g",{class:"dependency","data-from":from,"data-to":to});
  const [x,y]=pts.at(-1), d=valid?"#536B7D":"#8A989A";
  stroke(g,pts,"",{stroke:d,"stroke-width":2,fill:"none","stroke-dasharray":valid?null:"5 5"});
  if(valid)stroke(g,[[x-8,y-5],[x-1,y],[x-8,y+5]],"",{stroke:d,"stroke-width":2,fill:"none"})
 }
 for(const [i,y] of ys.entries()){
  const t=a.inputs[i],r=a.ratings[i],top=y-ch/2;
  let g=term(t,x0,top,ww,ch,t.name);
  text(g,x0+14,top+(ch+38)/2,t.value==null?"未知":t.value+" "+t.unit,"number","start",ww-28);
  const measured=L.targets.get(r.id),val=r.rated==null?"未知":r.rated+" 安";
  g=term(r,x2,top,ww,ch,measured?.title||"额定值未声明");
  text(g,x2+14,top+60,val,"tag");
  const value=r.margin==null?"差值未知":"差值 "+r.margin+" 安";
  text(g,x2+ww-14,top+60,value,"","end",ww-90);
  if(compared&&r.rated!=null&&Number(r.rated)>0){
   rect(g,x2+14,top+79,ww-28,7,"",{fill:"#E0E6E3"});
   rect(g,x2+14,top+79,(ww-28)*Math.min(1,Number(a.demand.value)/Number(r.rated)),7,"",
    {fill:r.verdict==="violated"?"#A93625":"#347850"})
  }
  const status=!r.applied?(compared&&!a.connected?"仅作假设比较":"无法判断"):
    r.verdict==="satisfied"?"连续工况满足":"超过额定值";
  text(g,x2+14,top+ch-20,status,r.applied&&r.verdict==="satisfied"?"good":"warning","start",ww-28);
  dep([[x0+ww,y],[x0+ww+gap*.52,y],[x0+ww+gap*.52,center+(i?1:-1)*20],[x1,center+(i?1:-1)*20]],t.value!=null,t.id,a.demand.id);
  dep([[x1+ww,center],[x1+ww+gap*.5,center],[x1+ww+gap*.5,y],[x2,y]],r.margin!=null,a.demand.id,r.id)
 }
 const g=term(a.demand,x1,hh,ww,dh,a.demand.name);
 const result=!compared?"无法计算":a.demand.value+" 安";
 text(g,x1+ww*.5,hh+dh*.48,result,compared?"big":"number","middle",ww-24);
 const formula=a.inputs[1].value+" 瓦 ÷ "+a.inputs[0].value+" 伏";
 text(g,x1+ww*.5,hh+dh*.731,compared?formula:"缺少"+a.missing.join("、"),"","middle",ww-18);
 text(g,x1+ww*.5,hh+dh-17,a.connected?"模型估算":"通路未确认",a.connected?"note":"warning","middle");
 text(p.names,x1+ww*.5,h-19,"启动工况未知 · 非实测值","note","middle")
}
// Only draw a join when two declared links leave the same terminal in
// the same layer, share a drawn segment, then actually diverge. A crossing,
// a pair of coincident paths or a repeated label never creates a connection.
export function commonEndSplit(a,b){
 const same=(p,q)=>p[0]===q[0]&&p[1]===q[1];
 const clean=pts=>pts.filter((p,i)=>!i||!same(p,pts[i-1]));
 a=clean(a);b=clean(b);
 if(!a.length||!b.length||!same(a[0],b[0]))return null;
 for(let i=1;i<Math.min(a.length,b.length);i++){
  if(same(a[i],b[i]))continue;
  const p=a[i-1],dx=a[i][0]-p[0],dy=a[i][1]-p[1];
  const u=b[i][0]-p[0],v=b[i][1]-p[1];
  if(dx*v===dy*u&&dx*u+dy*v>0){
   const short=Math.abs(dx)+Math.abs(dy)<Math.abs(u)+Math.abs(v)?a:b;
   return i+1<short.length?short[i]:null
  }
  return i>1?p:null
 }
 return null
}
function terminalJoins(parent,paths){
 const seen=new Map(),dots=new Set();
 for(const {e,pts} of paths){
  if(!e.domain||e.candidate||e.removing||e.invalid)continue;
  for(const [i,id] of [e.left,e.right].entries()){
   if(!id||e.endpoints?.[i]!==id)continue;
   const key=JSON.stringify([id,i?e.drawB:e.drawA,e.domain]);
   const out=i?[...pts].reverse():pts,other=i?e.left:e.right;
   if(!seen.has(key))seen.set(key,[]);
   const branches=seen.get(key);
   for(const peer of branches){
    if(other===peer.other)continue;
    const xy=commonEndSplit(out,peer.out);
    if(!xy||dots.has(key+"@"+xy))continue;
    const dot=svg(parent,"circle",{class:"terminal-join",cx:xy[0],cy:xy[1],r:4.1,
     fill:"var(--tone)","data-branch":id,"pointer-events":"none","aria-hidden":"true"});
    tone(dot,e.domain);
    dots.add(key+"@"+xy)
   }
   branches.push({other,out})
  }
 }
}
function generic(L){
 const {p,v}=L,{w,h}=p, list=v.nodes;
 if(!list.length){
  text(p.names,w/2,h/2,v.note||"这里还没有可以显示的部件。","tag","middle",w-24);
  return
 }
 // Serpentine placement leaves an actual routing corridor between rows. A port
 // has exactly one anchor, even if both sides of an assembly reference it.
 // A short chain can stay on a single row on a wide desktop. Leave a
 // corridor for each genuine link. Do not imply an arrow from the order.
 const linear=list.length===4&&w>=1260&&v.links.length===3&&v.links.every(e=>
   Math.abs(list.findIndex(n=>n.id===e.drawA)-list.findIndex(n=>n.id===e.drawB))===1);
 const columns=list.length===4?(linear?4:2):Math.min(3,list.length);
 const bands=Math.ceil(list.length/columns);
 // Preserve the model suffix when the title and a drill-down marker share a row.
 // Use available whitespace before truncating, keeping space for the return paths.
 const idealGap=columns===3?Math.min(124,Math.floor(w*.117)):Math.min(160,Math.floor(w*.19));
 const limit=columns===1?362:linear?Math.min(320,Math.floor(w*.175)):268;
 const desired=Math.min(limit,Math.max(...list.map(n=>Math.max(
    widthOf(n.label||n.title,18,true)+(n.expand||n.slot==="protectionPanel"?49:23),
    widthOf(n.note||"",13)+24))));
 const gap=columns===1?idealGap:Math.min(idealGap,Math.max(68,Math.floor((w-desired*columns)/columns)));
 const outer=columns===1?0:Math.min(50,gap/2);
 const bw=Math.min(limit,Math.floor((w-outer*2-gap*(columns-1))/columns));
 const x0=Math.round((w-bw*columns-gap*(columns-1))/2);
 const boxes=new Map();
 const grouped=[];
 for(const [i,n] of list.entries()){
  const row=Math.floor(i/columns),col=row%2?columns-1-i%columns:i%columns;
  if(!grouped[row])grouped[row]=[];
  const b={n,row,col,x:x0+col*(bw+gap),slots:new Map(),west:[],east:[],inside:[]};
  boxes.set(n.id,b);grouped[row].push(b)
 }
 for(const e of v.links){
  const a=boxes.get(e.drawA),b=boxes.get(e.drawB);
  if(!a||!b)continue;
  if(a===b)a.inside.push(e);
  for(const [src,dst,uid] of [[a,b,e.left],[b,a,e.right]]){
   if(!src.slots.has(uid))src.slots.set(uid,{uid,ends:[],votes:0});
   const end=src.slots.get(uid);
   end.ends.push(e);
   if(src!==dst)end.votes+=Math.sign(dst.col-src.col)
  }
 }
 for(const b of boxes.values()){
  if(v.section==="ports"||list.length===1){
   for(const s of b.n.ports||[])if(!b.slots.has(s.id))b.slots.set(s.id,{uid:s.id,ends:[],votes:0})
  }
  const order=[...b.slots.values()].sort((a,c)=>Math.abs(c.votes)-Math.abs(a.votes));
  for(const end of order){
   const inside=end.ends.find(e=>e.drawA===e.drawB);
   const partner=inside&&b.slots.get(inside.left===end.uid?inside.right:inside.left);
   let side;
   if(partner?.side)side=partner.side==="e"?"w":"e";
   else if(end.votes)side=end.votes>0?"e":"w";
   else if(b.col===0&&columns>1)side="e";
   else if(b.col===columns-1&&columns>1)side="w";
   else side=b.west.length<=b.east.length?"w":"e";
   end.side=side;
   (side==="e"?b.east:b.west).push(end)
  }
  // Put the port facing an upper neighbor above one facing a lower
  // neighbor. A shared port keeps its one actual anchor.
  const level=s=>s.ends.length?s.ends.reduce((n,e)=>
      n+boxes.get(e.drawA===b.n.id?e.drawB:e.drawA).row,0)/s.ends.length:b.row;
  for(const side of [b.west,b.east])side.sort((a,c)=>level(a)-level(c));
  const maximum=Math.max(1,b.west.length,b.east.length);
  b.model=b.n.note&&typeof b.n.note==="string"?b.n.note:"";
  if(b.n.localDesign)b.model=[b.model,"本地设计"].filter(Boolean).join(" · ");
  const folded=b.n.nestedLinks?"含 "+b.n.childCount+" 个子件 · 内部 "+b.n.nestedLinks+" 条关系":"";
  const other=b.n.otherLinks?"另有 "+b.n.otherLinks+" 条关系":"";
  b.hidden=[folded,other].filter(Boolean);
  b.lines=Math.min(2,b.inside.length);
  b.firstPin=42+(b.model?27:0)+b.lines*27+b.hidden.length*21+20;
  b.ch=Math.max(116,b.firstPin+29*(maximum-1)+23);
 }
 const heights=grouped.map(s=>Math.max(...s.map(b=>b.ch)));
 const room=Math.max(0,h-heights.reduce((a,b)=>a+b,0));
 const between=bands>1?Math.min(room-32,Math.max(84,Math.min(150,room*.58))):0;
 const pad=Math.max(4,Math.round((room-(bands-1)*between)/2));
 const rowY=[pad];
 for(let r=1;r<bands;r++)rowY.push(rowY[r-1]+heights[r-1]+between);
 const terminal=new Map();
 for(const b of boxes.values()){
  const {n}=b;
  const boxHeight=heights[b.row], y=rowY[b.row];
  const subtitle=b.model||(!b.slots.size&&!b.hidden.length?(n.childCount?n.childCount+" 个子件":
                      n.portCount?n.portCount+" 个端口":"当前组没有直接关系"):"");
  const part=L.put(n.id,b.x,y,bw,boxHeight,{head:42,hidePorts:true,
          short:n.label||n.title});
  if(subtitle)text(p.names,b.x+12,y+58,subtitle,"note","start",bw-24);
  for(const [i,hint] of b.hidden.entries())
    text(p.names,b.x+12,y+58+(b.model?24:0)+i*21,hint,"note","start",bw-24);
  b.base=part;
  for(const side of [b.west,b.east]){
   const maxPorts=Math.max(b.west.length,b.east.length);
   const first=y+b.firstPin+(maxPorts-side.length)*14;
   for(const [index,s] of side.entries()){
    const x=s.side==="w"?b.x:b.x+bw;
    const center=first+29*index;
    const name=L.targets.get(s.uid)?.detail?.split(" · ").at(-1)||L.targets.get(s.uid)?.title?.split(" · ").at(-1);
    const width=(b.west.length&&b.east.length?bw*.5:bw)-(b.inside.length?32:19);
    L.at(n.id,s.uid,s.side,x,center);
    const pos=L.locations[n.id+"|"+s.uid];
    terminal.set(s.uid,{pos,b,end:s});
    const extra=b.inside.length?26:13;
    text(p.names,x+(s.side==="w"?extra:-extra),center,name,"port-label",
        s.side==="w"?"start":"end",width);
    if(!s.ends.length){
     const target=L.targets.get(s.uid);
     if(target)L.pin({id:"",endpoints:[s.uid],domain:target.domain||"unclassified"},0,part,pos)
    }
   }
  }
 }
 const lines=[],inside=[];
 const useCount=new Map();
 const endpointPair=e=>JSON.stringify([e.left,e.right].sort());
 for(const e of v.links){
  const a=terminal.get(e.left),b=terminal.get(e.right);
  if(!a||!b)continue;
  if(a.b===b.b){inside.push({e,a,b});continue}
  const dir=Math.sign(b.b.col-a.b.col);
  const faces=dir>0?a.pos.side==="e"&&b.pos.side==="w":a.pos.side==="w"&&b.pos.side==="e";
  const pair=endpointPair(e);
  // Multiple declarations can share BOTH ports. A direct span belongs to
  // one only. Additional relationships get their own corridor and hit path.
  const exclusive=t=>t.end.ends.every(x=>x.drawA===x.drawB||endpointPair(x)===pair);
  const direct=a.b.row===b.b.row&&Math.abs(a.b.col-b.b.col)===1&&faces&&!useCount.has(pair)
    &&exclusive(a)&&exclusive(b);
  useCount.set(pair,(useCount.get(pair)||0)+1);
  lines.push({e,a,b,direct,pair})
 }
 const detours=lines.filter(t=>!t.direct);
 const aisle=new Map(), routes=new Map();
 for(const route of detours){
  const {a,b,pair}=route;
  // For non-adjacent or reversed parallel claims, separate the vertical
  // portions too. A shared terminal is still drawn exactly once.
  route.separate=useCount.get(pair)>1;
  for(const t of [a,b]){
   const code=t.b.col+t.pos.side;
   if(!aisle.has(code))aisle.set(code,[]);
   const points=aisle.get(code);
   const slot=route.separate?route:t;
   if(!points.includes(slot))points.push(slot)
  }
 }
 const xExit=(t,route)=>{
  const exit=t.pos.side==="e"?1:-1;
  const space=aisle.get(t.b.col+t.pos.side);
  const len=space.length;
  const index=space.indexOf(route.separate?route:t);
  // Keep the middle of a direct sibling clear of the detour's wide hit stroke.
  const parallel=space.some(item=>item.separate);
  const gutter=parallel?15:4;
  const start=Math.min(gap/2-gutter-1,t.end.ends.some(e=>e.direction)?30:21);
  const extra=Math.max(0,gap/2-start-gutter);
  const lane=len>1&&parallel?index/(len-1):(index+.5)/len;
  return t.pos.point[0]+exit*Math.round(start+extra*lane)
 };
 const lane=bands>1?(rowY[0]+heights[0]+rowY[1])/2:pad-25;
 const step=Math.min(20,Math.floor(((bands>1?between:pad)-24)/Math.max(1,detours.length)));
 let track=0;
 for(const route of lines){
  const {a,b,e,direct}=route;
  const [x,y]=a.pos.point,[u,vv]=b.pos.point;
  let via=[];
  if(direct){
   if(y!==vv){
    const mid=Math.round((x+u)/2);
    via=[[mid,y],[mid,vv]]
   }
  }else{
   const top=Math.round(lane+step*(bands>1?track-(detours.length-1)/2:-track));
   track++;
   const left=xExit(a,route),right=xExit(b,route);
   via=left===right?[[left,y],[right,vv]]:[[left,y],[left,top],[right,top],[right,vv]]
  }
  routes.set(e.id,via)
 }
 L.plot({route:e=>routes.get(e.id),label(e,a,b){
   const found=lines.find(t=>t.e.id===e.id);
   if(!found?.direct||Math.abs(a.point[1]-b.point[1])>.5)return;
   if([found.a,found.b].some(t=>aisle.has(t.b.col+t.pos.side)))return;
   const label=joinLabel(e,a,b);
   if(!label)return;
   const others=lines.filter(t=>t!==found&&t.direct&&
       [t.a.b,t.b.b].includes(found.a.b)&&[t.a.b,t.b.b].includes(found.b.b));
   if(!others.length||others.every(t=>Math.min(t.a.pos.point[1],t.b.pos.point[1])>a.point[1]))return label;
   if(others.every(t=>Math.max(t.a.pos.point[1],t.b.pos.point[1])<a.point[1])){
    label[1]=a.point[1]+19;
    return label
   }
 }});
 terminalJoins(p.wires,lines.map(({e,a,b})=>({e,pts:[a.pos.point,...routes.get(e.id),b.pos.point]})));
 for(const {e,a,b} of inside){
  const box=a.b.base;
  const shift=t=>t.pos.side==="w"?16:-16;
  const [x,y]=a.pos.point,[u,vy]=b.pos.point;
  const k=a.b.inside.indexOf(e),mid=box.y+42+(a.b.model?27:0)+19+27*k;
  const left=x+shift(a),right=u+shift(b);
  const pts=left===right?[[x,y],[left,y],[left,vy],[u,vy]]:
                [[x,y],[left,y],[left,mid],[right,mid],[right,vy],[u,vy]];
  const compact=!v.details&&v.view==="route";
  const info=compact?{...e,say:"查看内部通路",title:"展开内部通路"}:e;
  const group=wire(p.names,info,pts,L.sel===e.id);
  group.classList.add("internal");
  group.dataset.internal=e.id;
  if(compact)group.classList.add("compact-path");
  text(group,box.x+box.w/2,mid-12,info.title,"note","middle",box.w-42);
  L.mapped.add(e.id);
  L.pin(e,0,box,a.pos);L.pin(e,1,box,b.pos)
 }
}
// On a narrow sheet keep owners and port names on the left, explicit
// connections in a separate routing corridor on the right. The desktop
// minimum sheet width must not make a connected project open off-screen.
function wrapped(value,space,size,bold){
 const lines=[];let row="";
 for(const ch of value||""){
  if(row&&widthOf(row+ch,size,bold)>space){lines.push(row);row=""}
  row+=ch
 }
 if(row)lines.push(row);
 return lines
}
function compactTopology(surface,v){
 const width=surface.clientWidth;
 const rows=new Map(v.nodes.map((n,i)=>[n.id,{i,n,pins:new Map()}]));
 const labels=new Map(v.selectable.map(t=>[t.id,t]));
 function place(b,id,title,edge,k,neighbor){
  if(!b.pins.has(id))b.pins.set(id,{id,title,edge,k,neighbor});
  return b.pins.get(id)
 }
 const routes=[];
 for(const e of v.links){
  const a=rows.get(e.drawA),b=rows.get(e.drawB);
  if(!a||!b||!e.endpoints||e.endpoints[0]!==e.left||e.endpoints[1]!==e.right)return false;
  const point=(owner,other,id,k)=>{
   const port=owner.n.ports?.find(t=>t.id===id);
   const name=port?.title||labels.get(id)?.detail?.split(" · ").at(-1)||partName(e,k);
   return place(owner,id,name,e,k,other.i)
  };
  const start=point(a,b,e.left,0),end=point(b,a,e.right,1);
  if(start===end)return false;
  routes.push({e,start,end,span:Math.abs(a.i-b.i)})
 }
 // Unconnected terminals are still visible in the ports projection.
 if(v.section==="ports"||v.nodes.length===1)for(const b of rows.values()){
  for(const port of b.n.ports||[]){
   place(b,port.id,port.title,{id:"",endpoints:[port.id],domain:port.domain},0,b.i)
  }
 }
 const step=Math.max(16,Math.min(26,Math.floor(width*.28/Math.max(1,routes.length-1))));
 const x=9,right=width-(routes.length?49+step*(routes.length-1):18),bw=right-x;
 if(bw<148)return false;
 const gap=7;
 let total=0;
 for(const row of rows.values()){
  const n=row.n;
  row.slots=[...row.pins.values()].sort((a,b)=>a.neighbor-b.neighbor);
  const longest=Math.max(0,...row.slots.map(s=>widthOf(s.title)));
  const portWidth=Math.min(Math.floor(bw*.5),longest+27);
  row.labelWidth=bw-portWidth;
  const space=row.labelWidth-19-(n.expand?26:0);
  row.title=wrapped(n.label||n.title,space,15,true);
  row.subtitle=wrapped(n.note,space,13,false);
  row.base=19*row.title.length+17*row.subtitle.length;
  row.ports=0;
  for(const slot of row.slots){
   slot.lines=wrapped(slot.title,portWidth-19,14,false);
   slot.height=Math.max(26,slot.lines.length*18+4);
   row.ports+=slot.height
  }
  row.height=Math.max(35,row.base+10,row.ports+6);
  total+=row.height+gap
 }
 const h=Math.max(surface.clientHeight,total+gap);
 const p=make(surface,width,h,v),layout=new Layout(p,v);
 p.root.classList.add("compact-topology");
 let y=Math.round((h-total+gap)/2);
 for(const row of rows.values()){
  const {n,height,slots}=row;
  const chosen=v.selection?.id===n.id;
  const card=action(p.faces,n,"device"+(chosen?" picked":""));
  card.dataset.object=n.id;
  rect(card,x,y,bw,height,"outline");
  rect(card,x+1,y+1,row.labelWidth-2,height-2,"cap");
  if(chosen)rect(card,x+1,y+1,4,height-2,"",{fill:"var(--gold)"});
  let top=Math.round(y+(height-row.base)/2);
  for(const part of row.title){text(card,x+9,top+9,part,"tag");top+=19}
  for(const part of row.subtitle){text(card,x+9,top+8,part,"note");top+=17}
  ring(card,x+2,y+2,bw-4,height-4);
  if(n.expand)plus(p.marks,x+row.labelWidth-15,y+Math.round(height/2),n);
  let pinY=Math.round(y+(height-row.ports)/2);
  for(const s of slots){
   const cy=pinY+Math.round(s.height/2);
   s.pos=[right,cy];
   const pin=layout.pin(s.edge,s.k,{n},{point:s.pos,side:"e",label:""});
   for(const [i,label] of s.lines.entries()){
    text(pin,right-13,cy+(i-(s.lines.length-1)/2)*18,label,"port-label","end")
   }
   pinY+=s.height
  }
  y+=height+gap
 }
 // Give every relationship a distinct lane. Endpoints shared by several
 // claims remain a single target and light up only their real neighbors.
 const paths=[];
 routes.sort((a,b)=>a.span-b.span);
 for(const [i,{e,start,end}] of routes.entries()){
  const lane=right+33+i*step;
  const pts=[start.pos,[lane,start.pos[1]],[lane,end.pos[1]],end.pos];
  paths.push({e,pts});
  const node=wire(p.wires,e,pts,e.id===v.selection?.id);
  if(e.drawA===e.drawB){
   node.classList.add("internal");node.dataset.internal=e.id;
   if(v.view==="route"&&!v.details){
    node.classList.add("compact-path");node.dataset.say="查看内部通路"
   }
  }
 }
 terminalJoins(p.wires,paths);
 return true
}

// A narrow, unconnected group needs no routing corridor. Keep every visible
// part and its real identity on one sheet, including owners with no ports.
function compactGroup(surface,v){
 const w=surface.clientWidth,h=Math.max(surface.clientHeight,8+v.nodes.length*36);
 const p=make(surface,w,h,v);
 const step=Math.min(64,Math.floor((h-8)/v.nodes.length)),gap=5;
 const start=Math.floor((h-v.nodes.length*step+gap)/2);
 p.root.classList.add("compact-group");
 for(const [i,n] of v.nodes.entries()){
  const y=start+i*step,hh=step-gap,cy=Math.round(y+hh/2),left=10;
  const note=(n.localDesign?[n.note,"本地设计"].filter(Boolean).join(" · "):n.note)||[n.childCount?n.childCount+" 个子件":"",n.portCount?n.portCount+" 个端口":""].filter(Boolean).join(" · ")||"本组无直接关系";
  const card=action(p.faces,n,"device"+(v.selection?.id===n.id?" picked":""),null,null,n.title+" · "+note);
  const label=n.label||n.title;
  const space=Math.min(w*.42,widthOf(note,13)+5);
  rect(card,left,y,w-left*2,hh,"outline");
  if(v.selection?.id===n.id)rect(card,left+1,y+1,w-left*2-2,hh-2,"cap");
  text(card,left+10,cy,label,"tag","start",w-2*left-30-space);
  text(card,w-left-10,cy,note,"note","end",space);
  ring(card,left,y,w-left*2,hh)
 }
}
// Ownership is a separate projection. A branch has no signal, arrow,
// direction or traversable endpoint and can never enter the wire layer.
function drawOwnership(surface,v){
 const a=v.ownership,total=v.nodes.length;
 const w=Math.max(248,surface.clientWidth);
 const thin=w<640;
 const head=thin?34:0;
 const min=thin?33:46;
 const h=Math.max(surface.clientHeight,head+10+total*min);
 const p=make(surface,w,h,v);
 p.root.classList.add("ownership-map");
 p.root.setAttribute("aria-label",a.name+"的部件归属 · 灰色支线表示层级");
 const pad=thin?9:Math.min(36,Math.round(w*.034)),gap=thin?4:10;
 const step=Math.min(thin?60:87,Math.floor((h-head-10)/total));
 const body=step-gap;
 const yStart=Math.round((h+head-step*total+gap)/2);
 const middle=i=>Math.round(yStart+body/2+step*i);
 const mid=Math.round((middle(0)+middle(total-1))/2);
 const parentWidth=thin?w-pad*2:Math.min(290,Math.max(146,Math.floor(w*.225)));
 const x=thin?pad+28:pad+parentWidth+Math.max(62,Math.floor(w*.095));
 const spine=thin?pad+10:Math.round((pad+parentWidth+x)/2);
 const pw=thin?Math.min(588,w-2*pad):parentWidth;
 const titleHeight=thin?30:Math.max(80,Math.min(112,h-12));
 const top=thin?Math.max(2,yStart-head-3):mid-titleHeight/2;
 const bar=svg(p.frames,"g",{class:"owner-guide","aria-hidden":"true"});
 const root=svg(p.faces,"g",{class:"owner-root","data-owner":a.parent});
 rect(root,pad,top,pw,titleHeight,"owner-heading");
 rect(root,pad,top,4,titleHeight,"owner-accent");
 if(thin){
  text(root,pad+12,top+15,a.name,"tag","start",pw-125);
  text(root,pad+pw-10,top+15,"直属 "+a.directChildren+" 个部件","note","end",108)
 }else{
  text(root,pad+16,top+titleHeight*.35,a.name,"title","start",pw-29);
  text(root,pad+16,top+titleHeight*.68,"直属 "+a.directChildren+" 个部件","note","start",pw-27)
 }
 const stem=thin?`M${spine} ${top+titleHeight} V${middle(total-1)}`:
  `M${pad+pw} ${mid} H${spine} M${spine} ${middle(0)} V${middle(total-1)}`;
 svg(bar,"path",{d:stem});
 const bw=w-x-pad;
 const small=bw<425||body<43;
 for(const [i,n] of v.nodes.entries()){
  const cy=middle(i),y=yStart+step*i;
  svg(bar,"path",{d:`M${spine} ${cy} H${x}`,"data-parent":a.parent,"data-child":n.id});
  rect(bar,spine-2.5,cy-2.5,5,5,"owner-joint");
  const label=n.title;
  const badges=[n.localDesign?"本地设计":"",n.childCount?n.childCount+" 个子件":"",
               n.nestedLinks?"内部 "+n.nestedLinks+" 条关系":"",n.note||""].filter(Boolean);
  const extra=badges.join(" · ");
  const card=action(p.faces,n,"device owned-part",null,null,label+" · "+n.portCount+" 个端口");
  rect(card,x,y,bw,body,"outline");
  const detail=extra&&(body>=44);
  const space=small?Math.min(117,bw*.36):Math.min(405,bw*.55);
  const available=bw-space-24;
  const size=small||widthOf(label,18,true)>available?"tag":"title";
  text(card,x+11,detail?cy-10:cy,label,size,"start",available);
  if(detail)text(card,x+11,cy+10,extra,"note","start",available);
  if(n.portCount){
   const end=w-pad-11,bound=w-pad-space;
   const tag=small?n.portCount+" 个端口":"端口 "+n.portCount;
   const labelSpace=widthOf(tag,14,true)+18;
   const summary=svg(card,"g",{class:"port-count","data-part":n.id});
   rect(summary,bound,cy-10,5,20,"port-stripe");
   text(summary,bound+11,cy,tag,"tag","start",space-18);
   if(!small){
    let used=0,pos=bound+labelSpace;
    for(const item of n.portSample){
     const width=widthOf(item.name,14)+18;
     const margin=used+1<n.portCount?45:0;
     if(pos+width+margin>end)break;
     const chip=svg(summary,"g",{class:"owner-port","data-port":item.id,"data-owner":item.owner});
     rect(chip,pos,cy-12,width,24,"",{rx:3});
     text(chip,pos+width/2,cy,item.name,"","middle");
     pos+=width+6;used++
    }
    if(used&&n.portCount>used)text(summary,end,cy,"+"+(n.portCount-used),"note","end",end-pos)
   }
  }else{
   text(card,w-pad-13,cy,"未声明端口","note","end",space-8)
  }
  ring(card,x+1,y+1,bw-2,body-2)
 }
}

// One occurrence and its declarations. Guides belong to the annotation
// layer and never acquire the classes, callbacks or endpoints of a wire.
function subjectStatements(surface,v){
 const subject=v.nodes[0],items=v.statements||[],count=items.length;
 const w=Math.max(248,surface.clientWidth),thin=w<615;
 const edge=thin?9:Math.max(26,(w-880)/2);
 const row=thin?54:74,gap=thin?7:12;
 const header=thin?54:96;
 const rightSize=Math.max(1,count)*row+Math.max(0,count-1)*gap;
 const full=thin?header+18+rightSize:Math.max(header,rightSize);
 const h=Math.max(surface.clientHeight,Math.ceil(full+16)),p=make(surface,w,h,v);
 const y0=(h-full)/2,upper=thin?y0:(h-header)/2;
 const bodyY=thin?y0+header+18:(h-rightSize)/2;
 const leftWidth=thin?w-edge*2:Math.min(310,(w-edge*2)*.38);
 const rightX=thin?edge+24:edge+leftWidth+Math.max(72,Math.min(128,(w-edge*2)*.14));
 const span=w-edge-rightX;
 const side=thin?edge+8:(edge+leftWidth+rightX)/2;
 p.root.classList.add("statement-map");
 p.root.setAttribute("data-subject",subject.id);
 const focus=action(p.faces,subject,"device picked statement-subject",null,null,subject.title);
 rect(focus,edge,upper,leftWidth,header,"outline");
 rect(focus,edge,upper,leftWidth,thin?27:46,"cap");
 const context=[subject.detail,subject.localDesign?"本地设计":""].filter(Boolean).join(" · ");
 text(focus,edge+13,upper+(thin?14:23),subject.title,thin?"tag":"title","start",leftWidth-27);
 text(focus,edge+13,upper+(thin?40:70),context||"当前部件","note","start",leftWidth-27);
 ring(focus,edge+2,upper+2,leftWidth-4,header-4);
 const center=i=>bodyY+row/2+i*(row+gap);
 if(!count){
  // Unknown is different from absence. Never draw a relationship into a blank view.
  const note=svg(p.faces,"g",{class:"empty-projection"});
  rect(note,rightX,bodyY,span,row,"");
  text(note,rightX+12,center(0)-10,v.note,"note","start",span-24);
  text(note,rightX+12,center(0)+10,v.missingModel?v.missingModel+" 项尚未投影":"只核对当前模型中的直接声明","note","start",span-24);
  return
 }
 const guide=svg(p.frames,"g",{class:"statement-guide","aria-hidden":"true"});
 const start=thin?"M"+side+" "+(upper+header)+" V"+center(count-1):
  "M"+(edge+leftWidth)+" "+h/2+" H"+side+" M"+side+" "+center(0)+" V"+center(count-1);
 svg(guide,"path",{d:start});
 for(const [i,e] of items.entries()){
  const mid=center(i),top=mid-row/2;
  const caption=[e.declarationKind,e.perspective,e.localDesign?"本地设计":""].filter(Boolean).join(" · ");
  svg(guide,"path",{d:"M"+side+" "+mid+" H"+rightX});
  rect(guide,side-2,mid-2,4,4,"");
  const card=action(p.faces,e,"statement-card",null,null,e.title+" · "+caption);
  card.dataset.statement=e.id;card.dataset.role=e.role;
  rect(card,rightX,top,span,row,"statement-outline");
  rect(card,rightX,top,3,row,"statement-key");
  text(card,rightX+14,mid-(thin?10:13),e.title,"tag","start",span-30);
  text(card,rightX+14,mid+(thin?11:13),caption,"note","start",span-30);
  ring(card,rightX+1,top+1,span-2,row-2)
 }
}

export function isStatementView(v){
 return v.kind==="atlas"&&v.view==="generic"&&v.section==="near"&&v.nodes.length===1&&v.anchor===v.nodes[0].id&&
        v.facet!=="structure"&&!v.totalLinks&&!v.links.length&&Array.isArray(v.statements)&&
        v.statements.every(e=>(e.left===v.anchor&&e.right===e.id)||(e.right===v.anchor&&e.left===e.id))
}

export function drawModel(surface,v){
 if(isStatementView(v)){
  subjectStatements(surface,v);return
 }
 if(v.ownership&&v.nodes.length&&!v.links.length){
  drawOwnership(surface,v);return
 }
 if(v.view==="generic"&&v.nodes.length&&!v.links.length&&surface.clientWidth<720&&
    v.nodes.every(n=>!n.ports?.length)){
  compactGroup(surface,v);return
 }
 const type=v.view;
 const isGeneric=['generic','route'].includes(type);
 if(isGeneric&&surface.clientWidth>0&&surface.clientWidth<720&&v.nodes.length&&
    !v.links.some(e=>e.candidate)&&compactTopology(surface,v))return;
 const minW=isGeneric?Math.min(720,Math.max(580,v.nodes.length*240)):type==='overview'?840:800;
 const minH=isGeneric&&v.nodes.length>3?418:type==='overview'?461:type==='current'?418:417;
 const p=make(surface,Math.max(minW,surface.clientWidth),Math.max(minH,surface.clientHeight),v);
 const L=new Layout(p,v);
 if(['system','overview','build'].includes(type))overview(L);
 else if(['inside','protection'].includes(type))protect(L);
 else if(['power','adjacent'].includes(type))focusPower(L,type==='adjacent');
 else if(['trace','imaging'].includes(type))optics(L);
 else if(type==='current')values(L);
 else generic(L);
 const missing=v.links.filter(e=>!L.mapped.has(e.id));
 if(missing.length){
  p.root.dataset.missing=String(missing.length);
  text(p.marks,p.w/2,10,"另有 "+missing.length+" 条连接见明细","warning","middle")
 }
}
