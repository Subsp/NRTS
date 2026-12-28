// Compact review diagrams for the dialogue's native traversal and behavioural runs.
// Positions express order only. Endpoints, direction and enabled state come from the scene.
import {make,svg,rect,text,stroke,widthOf,action,ring} from "./drawing.js";

const color=state=>({satisfied:"#286343",violated:"#9B3023",undecided:"#875710",disabled:"#737C7A",active:"#285CA0"})[state]||"#485D69";
const mid=(a,b)=>Math.round((a+b)/2);
const status=state=>({satisfied:"满足",violated:"违反",undecided:"待核实",disabled:"条件不满足"})[state]||"";
function traceMark(e){
 if(e.atStop)return "停步";
 const seen=e.traversal;
 if(!seen)return "";
 if(seen.count===2)return "第"+seen.first+"、"+seen.last+"步";
 return (seen.count>2?seen.count+"次 · 最近":"")+"第"+seen.last+"步"
}
export function linkLabel(edge,scene){
 if(!scene.stateMachine)return edge.label;
 return [edge.label,traceMark(edge),status(edge.tone)].filter(Boolean).join(" · ")
}
export function leaves(v){
 const lookup=new Map(v.nodes.map(n=>[n.id,n]));
 const name=id=>{
  const n=lookup.get(id);
  return n.kind==="port"?n.name+" · "+n.detail:n.name
 };
 return v.links.map((e,i)=>({id:e.id,cells:[v.kind==="route"?(e.verdict||e.label):linkLabel(e,v),
    name(e.a),name(e.b),e.transfer?({along:"配接 · 流向一到二",against:"配接 · 流向二到一",multiple:"配接 · 两向均有声明"})[e.transfer]:e.directed?(v.stateMachine?"迁移":"有向传输"):e.role==="internal"?"器件内通路":
    e.role==="interface"?"接口配接":e.role==="contains"||e.role==="owns"?"归属":e.role==="references"?"引用":
    e.role==="terminal"?"引脚映射":e.role==="instantiation"?"封装实例":e.role==="membership"?"网络归属":
    e.role==="peer"?"同一网络":e.role==="boundary"?"跨层映射":"结构连接"],
    say:e.step?"解释第"+e.step+"段":null}))
}

function card(l,n,x,y,w,h,terminal=false){
 const isPort=n.kind==="port",pick=n.focus||n.tone==="violated";
 const el=svg(l.faces,"g",{"class":"review-node device"+(pick?" picked":""),
   "data-id":n.id,"data-object":n.id,"data-tone":n.tone,"aria-label":n.name});
 rect(el,x-w/2,y-h/2,w,h,"outline",{rx:n.kind==="state"?11:0});
 const single=n.kind==="state"&&h<47;
 rect(el,x-w/2+1,y-h/2+1,w-2,single?h-2:Math.floor(h/2),"cap",{rx:n.kind==="state"?9:0});
 const desc=n.detail||n.tag||(n.kind==="state"?"状态":"");
 if(n.tone==="violated"||n.tone==="undecided"){
  rect(el,x-w/2,y-h/2,4,h,"",{fill:color(n.tone)})
 }
 const name=single&&pick&&desc?desc+" · "+n.name:n.name;
 text(el,x,single?y:y-h/4,widthOf(name,14,true)>w-16?n.name:name,"tag","middle",w-15);
 if(!single&&desc)text(el,x,y+h/4,desc,isPort?"port-label":"note","middle",w-12);
 if(terminal){
  const portY=y+h/2+12;
  const point=svg(l.pins,"g",{"class":"port","data-endpoint":n.id,"data-id":n.id,
    "data-object":n.id,"aria-label":n.name+" · "+desc});
  point.style.setProperty("--tone","#245F74");
  stroke(point,[[x,y+h/2],[x,portY]],"lead");
  svg(point,"circle",{cx:x,cy:portY,r:5.3,class:"halo"});
  ring(point,x-14,portY-14,28,28);
  svg(point,"title",{},n.name+" · "+desc)
 }
 svg(el,"title",{},[n.name,n.detail,n.tag,status(n.tone)].filter(Boolean).join(" · "))
}
function path(l,v,e,i,pts){
 const uid=e.id||JSON.stringify([e.a,e.b,e.label,i]);
 const label=linkLabel(e,v);
 const g=action(l.wires,{id:uid},"review-edge "+(v.kind==="route"?"wire":"declaration"),uid,e.inquiry||null,label);
 g.setAttribute("aria-label",label);
 g.dataset.domain=e.domain||"unclassified";
 g.dataset.role=e.role;
 g.dataset.from=e.a;g.dataset.to=e.b;g.dataset.tone=e.tone||"";
 if(e.recent)g.dataset.recent="true";
 if(e.traversal)g.dataset.traversed=e.traversal.last;
 if(e.atStop)g.dataset.stopped="true";
 g.dataset.pair=g.dataset.items=[e.a,e.b].join(" ");
 g.dataset.direction=e.directed?"forward":"none";
 if(e.transfer){
  g.dataset.transfer=e.transfer;
  g.setAttribute("aria-label",label+" · "+({along:"流向端点二",against:"流向端点一",multiple:"两向均有传输声明"})[e.transfer])
 }
 const paint=e.atStop?"#905307":e.traversal?"#12664F":v.replay&&!e.tone?"#617582":color(e.tone|| (e.directed?"active":""));
 const ink=e.domain?"var(--"+e.domain+")":paint;
 g.style.setProperty("--tone",ink);
 if(e.tone==="violated")stroke(g,pts,"under",{style:"stroke:#F1BBB4"});
 stroke(g,pts,"over");
 stroke(g,pts,"lead",{"stroke-dasharray":["undecided","disabled"].includes(e.tone)?"6 5":null});
 stroke(g,pts,"hit");
 // An independent FlowUsage may run against traversal order. Leave the
 // structural edge's endpoints, role and direction untouched.
 const markers=e.directed?["along"]:e.transfer==="multiple"?["along","against"]:e.transfer?[e.transfer]:[];
 for(const mark of markers){
  const end=mark==="along"?pts.at(-1):pts[0],last=mark==="along"?pts.at(-2):pts[1];
  const angle=Math.atan2(end[1]-last[1],end[0]-last[0])*180/Math.PI;
  const origin=e.transfer?e.transferSources[mark].join(" "):uid;
  svg(g,"path",{class:"arrow","data-origin":origin,"data-flow":mark,d:"M-11 -5 L0 0 L-11 5 Z",fill:ink,
     transform:"translate("+end[0]+" "+end[1]+") rotate("+angle+") translate("+(v.kind==="route"?-13:0)+" 0)"})
 }
 svg(g,"title",{},label);
 return {uid,paint,label}
}

function replayBadge(e,limit){
 const mark=traceMark(e);
 if(!mark)return null;
 const phrase=e.label+" · "+mark;
 if(widthOf(phrase,14,true)+16<=limit)return [phrase];
 let short=mark;
 if(e.traversal?.count>1&&!e.atStop){
  const t=e.traversal;
  const pair=t.first+"、"+t.last+"步";
  short=t.count===2&&widthOf(pair,14,true)+10<=limit?pair:"第"+t.last+"步"
 }
 return [e.label,short]
}

function badge(l,e,info,x,y,limit){
 const {uid,paint,label}=info;
 const lines=info.lines||[label];
 const w=Math.min(limit,Math.max(...lines.map(t=>widthOf(t,14,true)))+16);
 const cmd=e.inquiry||(e.step?"解释第"+e.step+"段":null);
 const g=action(l.names,{id:uid},"review-key",uid,cmd,label);
 const h=lines.length===2?42:26;
 const dark=e.tone==="violated"||e.recent&&!e.atStop;
 const bg=e.atStop?"#fff2ca":e.traversal?"#d9f1e8":"#fff";
 rect(g,x-w/2,y-h/2,w,h,"",{fill:dark?paint:bg,stroke:paint,rx:3});
 if(e.traversal)g.dataset.traversed=e.traversal.last;
 if(e.atStop)g.dataset.stopped="true";
 if(!cmd)svg(g,"title",{},label);
 for(const [i,t] of lines.entries())text(g,x,y+(i-(lines.length-1)/2)*17,t,dark?"inverse":"","middle",w-10);
 g.setAttribute("aria-label",label);
 if(cmd)ring(g,x-w/2-2,y-h/2-2,w+4,h+4)
}

function rail(surface,v,w){
 // One rail keeps both sides of a junction distinct. Do not stack
 // consecutive out-and-back segments over the same pixels.
 const n=v.nodes.length,h=Math.max(surface.clientHeight,n*36+(n-1)*36+12);
 const l=make(surface,w,h,v),pos=new Map();
 const dy=n===1?0:Math.min(112,(h-48)/(n-1));
 const side=23,left=46,right=w-10,split=Math.floor(left+(right-left)*.51);
 for(const [i,nod] of v.nodes.entries()){
  const y=Math.round(h/2+(i-(n-1)/2)*dy);
  const desc=nod.name+" · "+nod.detail;
  const el=svg(l.faces,"g",{class:"review-node device","data-id":nod.id,"data-object":nod.id,
    "data-tone":nod.tone,"aria-label":desc});
  rect(el,left,y-18,right-left,36,"outline");
  rect(el,left+1,y-17,split-left-1,34,"cap");
  if(nod.tone==="violated"||nod.tone==="undecided")rect(el,left,y-18,4,36,"",{fill:color(nod.tone)});
  text(el,left+8,y,nod.name,"tag","start",split-left-12);
  text(el,split+6,y,nod.detail,"port-label","start",right-split-10);
  svg(el,"title",{},desc);
  const point=svg(l.pins,"g",{"class":"port","data-endpoint":nod.id,"data-id":nod.id,
    "data-object":nod.id,"aria-label":desc});
  point.style.setProperty("--tone","#245F74");
  stroke(point,[[side,y],[left,y]],"lead");
  svg(point,"circle",{cx:side,cy:y,r:5.3,class:"halo"});
  ring(point,side-14,y-14,28,28);
  svg(point,"title",{},desc);
  pos.set(nod.id,y)
 }
 for(const [i,e] of v.links.entries()){
  const a=pos.get(e.a),b=pos.get(e.b);
  const info=path(l,v,e,i,[[side,a],[side,b]]);
  const limit=Math.min(260,right-left);
  const width=Math.min(limit,widthOf(info.label,14,true)+16);
  badge(l,e,info,left+width/2,mid(a,b),limit)
 }
}

function traversal(surface,v){
 const n=v.nodes.length;
 const w=Math.max(315,surface.clientWidth);
 if(w<452)return rail(surface,v,w);
 const cols=Math.min(n,w>=648?3:2);
 const rows=Math.ceil(n/cols);
 const labelWidth=Math.max(102,...v.links.map(e=>widthOf(linkLabel(e,v),14,true)+23));
 const bw=Math.floor(Math.min(205,(w-93-(cols-1)*labelWidth)/cols)),bh=60;
 const h=Math.max(surface.clientHeight,rows*bh+(rows-1)*58+56);
 const dx=cols<=1?0:Math.min((w-92-bw)/(cols-1),bw+160);
 const dy=rows<=1?0:Math.min((h-56-bh)/(rows-1),169);
 const l=make(surface,w,h,v),spots=new Map();
 for(let i=0;i<n;i++){
  const j=Math.floor(i/cols),col=j%2?cols-1-i%cols:i%cols;
  const x=Math.round(w/2+(col-(cols-1)/2)*dx),y=Math.round(h/2-7+(j-(rows-1)/2)*dy);
  card(l,v.nodes[i],x,y,bw,bh,true);
  spots.set(v.nodes[i].id,[x,y+bh/2+12])
 }
 for(const [i,e] of v.links.entries()){
  const [a,b]=spots.get(e.a),[x,y]=spots.get(e.b);
  const outer=a+(a>=w/2?1:-1)*(bw/2+27);
  const pts=b===y?[[a,b],[x,y]]:[[a,b],[outer,b],[outer,y],[x,y]];
  const edge=path(l,v,e,i,pts);
  badge(l,e,edge,mid(a,x),b===y?b-25:b+23,b===y?dx-bw-7:bw)
 }
}
// Independent lanes on either side of the state column keep opposite transitions visible.
// Reuse a lane only when its row intervals do not touch.
function relations(surface,v){
 const ns=[...v.nodes].sort((a,b)=>(a.order??0)-(b.order??0));
 const index=new Map(ns.map((n,i)=>[n.id,i]));
 const rows=ns.length,w=Math.max(surface.clientWidth,350);
 const compare=Boolean(v.flowReview?.difference?.length);
 const minimum=compare?rows*33+6:v.replay?rows*62+9:rows*79+38;
 const h=Math.max(surface.clientHeight,minimum);
 const bh=v.replay||compare?Math.min(58,Math.floor(h/rows)-(compare?9:11)):58;
 const bw=Math.max(compare?102:118,Math.min(222,Math.floor(w*(compare ? .30 : .32))));
 const x=Math.round(w/2),dy=Math.min(152,(h-(v.replay||compare?8:28))/rows);
 const lanes=[[],[]],slots=new Map();
 const yy=ns.map((n,i)=>Math.round(h/2+(i-(rows-1)/2)*dy));
 const l=make(surface,w,h,v);
 if(v.replay)l.root.classList.add("state-replay");
 for(const [i,n] of ns.entries())card(l,n,x,yy[i],bw,bh);
 const layout=v.links.map((e,i)=>{
  const a=index.get(e.a),b=index.get(e.b),s=a<=b?1:0;
  const low=Math.min(a,b),high=Math.max(a,b);
  let lane=lanes[s].findIndex(z=>z.every(([lo,hi])=>lo>high||hi<low));
  if(lane===-1){lane=lanes[s].length;lanes[s].push([])}
  lanes[s][lane].push([low,high]);
  const bind=k=>{
    const key=k+"-"+s;
    if(!slots.has(key))slots.set(key,[]);
    const list=slots.get(key);
    return {list,pos:list.push(i)-1}
  };
  return {e,i,a,b,s,lane,start:bind(a),end:bind(b)}
 });
 const rest=(w-bw)/2-24;
 const shift=({list,pos})=>(pos-(list.length-1)/2)*Math.min(24,(bh-12)/list.length);
 const used=[[],[]];
 for(const {e,i,a,b,s,lane,start,end} of layout){
  const dir=s?1:-1,border=x+dir*bw/2,stem=border+dir*Math.min(rest-16,30+lane*Math.max(4,Math.min(21,(rest-35)/lanes[s].length)));
  const ya=yy[a]+shift(start),yb=yy[b]+shift(end);
  const info=path(l,v,e,i,[[border,ya],[stem,ya],[stem,yb],[border,yb]]);
  const max=Math.max(52,Math.min(190,rest-(v.replay||compare?37:47)));
  if(v.replay)info.lines=replayBadge(e,max);
  if(compare&&status(e.tone)&&widthOf(info.label,14,true)+16>max)info.lines=[e.label,status(e.tone)];
  const half=info.lines?.length===2?21:13;
  const original=mid(ya,yb);
  const gap=e.inquiry?6:3; // keyboard focus extends two pixels around each clickable label
  const allowed=spot=>spot>=half+3&&spot<=h-half-3&&used[s].every(n=>Math.abs(n.y-spot)>=n.half+half+gap);
  const offsets=used[s].flatMap(n=>[n.y+half+n.half+gap,n.y-half-n.half-gap]);
  const y=[original,half+3,h-half-3,...offsets].filter(allowed)
    .sort((a,b)=>Math.abs(a-original)-Math.abs(b-original))[0]??original;
  used[s].push({y,half});
  const width=Math.min(max,Math.max(...(info.lines||[info.label]).map(t=>widthOf(t,14,true)))+16);
  const center=x+dir*(bw/2+Math.min(rest-width/2+8,48+21*lanes[s].length+width/2));
  if(Math.abs(center-stem)>width/2+6)
    stroke(l.names,[[stem,original],[center-dir*width/2, y]],"",{stroke:info.paint,"stroke-width":1.2,fill:"none"});
  badge(l,e,info,center,y,max)
 }
}

export function review(surface,scene){
 if(scene.kind==="route")traversal(surface,scene);
 else relations(surface,scene);
}
