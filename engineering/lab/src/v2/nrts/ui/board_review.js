// Exact, read-only drill-down into one design file. All interactions use the
// same language route as a typed question, bound by the current reply serial.
import {make,svg,rect,wire,ring,action,text,endpointSymbol,widthOf} from "./drawing.js";

const key=(what,i,tail="")=>"查看本组第"+(i+1)+what+tail;
const device=i=>key("个器件",i);
const common=i=>key("对器件",i,"的共同网络");
const network=i=>key("个网络",i);
const pin=(i,tail)=>key("个端点",i,"的"+tail);
const unit=a=>a.pads?"焊盘":"端子";
const description=x=>[x.ref,x.label,x.model].filter(Boolean).join(" · ");
const purpose=x=>x.label==="*"?"":x.label;
const noun={neighbors:"同网器件",home:"器件共网",pair:"共同网络",component:"器件接点",net:"单个网络",group:"器件分组"};
const point=(x,y)=>[Math.round(x),Math.round(y)];
const cue=(node,id)=>{node.dataset.trace=id;return node};

function circuit(p,id,say,parts,pins,pts,title){
 const e={id,say,left:pins[0],right:pins[1]||"",title,drawA:parts[0],drawB:parts[1],domain:"electrical"};
 const g=wire(p.wires,e,pts,false);
 g.dataset.items=parts.join(" ");g.dataset.pair=pins.join(" ");
 return cue(g,id)
}
function contact(p,item,id,say,x,y,side,caption,span){
 const g=cue(action(p.pins,{id:item.id,title:caption,say},"port"),id);
 g.dataset.endpoint=item.id;g.dataset.object=item.part;
 const start=side>0?x-9:x-span-9;
 rect(g,start,y-15,span+18,30,"",{fill:"transparent"});
 endpointSymbol(g,x,y,"electrical");
 text(g,x+14*side,y,caption,"port-label",side>0?"start":"end",span-8);
 ring(g,start,y-15,span+18,30);
 return g
}
function shape(p,item,say,x,y,w,h,sub=true){
 const g=action(p.faces,{id:item.id,say,title:description(item)},"device");
 g.dataset.object=item.id;
 rect(g,x,y,w,h,"outline");
 const band=h<63?25:30;
 rect(g,x+1,y+1,w-2,band-1,"cap");
 const name=item.ref,desc=purpose(item);
 text(g,x+12,y+band/2,name,"title","start",w-24);
 const left=x+24+widthOf(name,18,true);
 if(sub&&desc&&x+w-left>30)text(g,x+w-12,y+band/2,desc,"note","end",x+w-left-10);
 text(g,x+12,y+(h<63?38:48),item.model,"tag","start",w-24);
 ring(g,x,y,w,h);
 return g
}
function hint(p,at,what){
 text(p.faces,p.w/2,at,what,"note","middle",p.w-24)
}
function view(surface,v,w,h){
 const p=make(surface,Math.ceil(w),Math.ceil(h),{title:v.title,view:"design"});
 p.root.classList.add("design-sheet");
 return p
}

// Put closely coupled parts on facing rows. The ordering changes presentation
// only; graphical edge commands always carry the original returned ordinals.
function arrangement(parts,links){
 const index=new Map(parts.map((c,i)=>[c.id,i]));
 const edges=links.map(e=>[index.get(e.a),index.get(e.b),1+Math.log2(e.count)]);
 const n=parts.length;
 const slots=Array.from(parts.keys());
 const cost=()=>{
  let score=0;
  for(const [a,b,v] of edges){
   const d=Math.abs((slots[a]>>1)-(slots[b]>>1));
   score+=(d+.8*(slots[a]%2===slots[b]%2))*v+(d>1?2:0)
  }
  return score
 };
 let best=cost(),swap=(a,b)=>{[slots[a],slots[b]]=[slots[b],slots[a]]};
 for(let round=0;round<Math.min(n,6);round++){
  let change=false;
  for(let a=0;a<n;a++)for(let b=a+1;b<n;b++){
   swap(a,b);
   const c=cost();
   if(c+.01<best){best=c;change=true}else swap(a,b)
  }
  if(!change)break
 }
 return slots
}

// A deliberately requested broader view keeps the same text scale. Assign
// low-degree nodes to side columns, preferring short or facing connections.
function wideOverview(surface,v,a,W,H){
 const n=a.parts.length,rows=Math.ceil(n/3),w=Math.max(768,W),h=Math.max(rows*66+10,H);
 const p=view(surface,v,w,h);
 const map=new Map(a.parts.map((c,i)=>[c.id,i]));
 const ix=v.links.map(e=>[map.get(e.a),map.get(e.b),Math.log2(1+e.count)]);
 const order=a.parts.map((_,i)=>i);
 function cost(){
  let value=0;
  for(const [i,j,weight] of ix){
   const a=order[i],b=order[j];
   const dc=Math.abs(a%3-b%3),dr=Math.abs(Math.floor(a/3)-Math.floor(b/3));
   value+=dc===2?88:0;
   value+=(dr+(dc===0?1.1:0))*(1+weight)+(dr===0?0:1.5)
  }
  return value
 }
 let score=cost();
 for(let rep=0;rep<7;rep++){
  let moved=false;
  for(let i=0;i<n-1;i++)for(let j=i+1;j<n;j++){
   const k=order[i];order[i]=order[j];order[j]=k;
   const next=cost();
   if(next<score-.01){score=next;moved=true}
   else{order[j]=order[i];order[i]=k}
  }
  if(!moved)break
 }
 const pitch=Math.min(106,(h-10)/rows);
 const ch=Math.max(50,Math.floor(pitch-19)),margin=Math.round(w*.037);
 const gap=Math.min(139,Math.round(w*.095)),bw=Math.floor((w-margin*2-gap*2)/3);
 const boxes=a.parts.map((d,i)=>{
  const col=order[i]%3,row=Math.floor(order[i]/3);
  const x=margin+col*(bw+gap), y=Math.round((h-pitch*rows)/2+pitch*(row+.5)-ch/2);
  shape(p,d,device(i),x,y,bw,ch);
  return {row,col,x,y,left:[],right:[]}
 });
 const loads=[0,0,0,0];
 const lines=ix.map(([a,b],i)=>{
  const l=boxes[a],r=boxes[b],adj=l.col<r.col;
  const same=l.col===r.col;
  const outside=l.col===0?true:l.col===2?false:loads[1]<=loads[2];
  const left=same?outside:!adj,right=same?outside:adj;
  const path={l,r,a,b,i,left,right};
  for(const [box,west,other] of [[l,left,r],[r,right,l]]){
   box[west?"left":"right"].push({other,path});
   loads[box.col+(west?0:1)]++
  }
  return path
 });
 // Give every horizontal run a distinct level within a row and corridor.
 // Endpoints of a direct edge share a level with each other only.
 const groups=new Map();
 for(const b of boxes)for(const [side,west] of [[b.left,true],[b.right,false]]){
  const key=b.row*4+b.col+(west?0:1);
  if(!groups.has(key))groups.set(key,new Map());
  for(const {other,path} of side){
   const routes=groups.get(key);
   if(!routes.has(path))routes.set(path,[]);
   routes.get(path).push({b,west,other})
  }
 }
 for(const entries of groups.values()){
  const sorted=[...entries].sort((a,b)=>a[1][0].other.row-b[1][0].other.row);
  const pitch=Math.min(18,(ch-8)/Math.max(1,sorted.length-1));
  sorted.forEach(([path,points],i)=>{
   for(const {b,west} of points){
    const place=point(b.x+(west?0:bw),b.y+ch/2+(i-(sorted.length-1)/2)*pitch);
    path[b===path.l?"start":"end"]=place
   }
  })
 }
 p.root.classList.add("dense-networks");
 const lanes=[[],[],[],[]],bands=new Map();
 function track(k,y,z){
  const low=Math.min(y,z),high=Math.max(y,z);
  let i=lanes[k].findIndex(r=>r.every(([lo,hi])=>hi+5<low||lo>high+5));
  if(i<0){i=lanes[k].length;lanes[k].push([])}
  lanes[k][i].push([low,high]);
  return [k,i]
 }
 function getX([k,i]){
  const x=k===0?0:margin+k*bw+(k-1)*gap;
  const space=(k===0||k===3)?margin:gap;
  return Math.round(x+4+(space-8)*(i+.5)/lanes[k].length)
 }
 for(const f of lines){
  const {l,r,left,right,start:s,end:t}=f;
  const k=l.col+(left?0:1),j=r.col+(right?0:1);
  if(k===j){
   if(s[1]!==t[1])f.rail=track(k,s[1],t[1]);
   continue
  }
  // A span across the middle column always traverses a free row gap.
  let row=0,cost=Infinity;
  for(let i=0;i<rows-1;i++){
   const rank=(bands.get(i)||0)*5+Math.abs(l.row-i-.5)+Math.abs(r.row-i-.5);
   if(rank<cost){row=i;cost=rank}
  }
  const pos=bands.get(row)||0;
  bands.set(row,pos+1);
  const via=f.via=Math.round((h-pitch*rows)/2+pitch*(row+1)+(pos%2?-1:1)*Math.ceil(pos/2)*4);
  f.rail=track(k,s[1],via);f.exit=track(j,via,t[1])
 }
 for(const f of lines){
  const {a:l,b:r,i,start:s,end:t}=f,e=v.links[i];
  const pts=[s];
  if(f.rail){
   const x=getX(f.rail);
   pts.push([x,s[1]]);
   if(f.exit){
    const y=getX(f.exit);pts.push([x,f.via],[y,f.via],[y,t[1]])
   }else pts.push([x,t[1]])
  }
  pts.push(t);
  const label=a.parts[l].ref+" 与 "+a.parts[r].ref+" · "+e.count+" 个共同网络";
  circuit(p,"shared:"+e.a+":"+e.b,common(i),[e.a,e.b],[],pts,label);
 }
}

function overview(surface,v,a,W,H){
 if(a.parts.length>8)return wideOverview(surface,v,a,W,H);
 const items=a.parts, slots=arrangement(items,v.links);
 const rows=Math.max(1,Math.ceil(items.length/2));
 const w=Math.max(660,W),h=Math.max(H,rows*83+10);
 const p=view(surface,v,w,h);
 if(!items.length){hint(p,h/2,a.folded?"所有器件都已折叠，可以要求显示连接器。":"当前组没有可显示的器件。");return}
 const byId=new Map(items.map((c,i)=>[c.id,{c,i,col:slots[i]%2,row:slots[i]>>1,inner:[],outer:[]}]));
 const links=v.links.map((e,i)=>{
  const l=byId.get(e.a),r=byId.get(e.b),outer=l.col===r.col;
  const side=outer?"outer":"inner";
  const group=outer?"outside"+l.col:"inside";
  const x={l,r,group,i,e,outer};
  l[side].push({link:x,other:r});r[side].push({link:x,other:l});
  return x
 });
 const count=side=>links.filter(z=>z.group===side).length;
 const margin=links.some(z=>z.outer)?Math.min(84,42+7*Math.max(count("outside0"),count("outside1"))):22;
 const gap=Math.min(284,Math.max(170,Math.round(w*.244)));
 const bw=Math.min(355,Math.floor((w-margin*2-gap)/2));
 const cx=w/2, pitch=Math.min(141,(h-10)/rows),ch=Math.min(91,pitch-17);
 const origin=(h-pitch*rows)/2;
 for(const b of byId.values()){
  b.x=Math.round(rows===1&&items.length===1?cx-bw/2:b.col?cx+gap/2:cx-gap/2-bw);
  b.cy=Math.round(origin+pitch*(b.row+.5));
  shape(p,b.c,device(b.i),b.x,Math.round(b.cy-ch/2),bw,ch);
  for(const side of [b.inner,b.outer]){
   side.sort((j,k)=>j.other.row-k.other.row);
   const step=Math.min(24,(ch-12)/Math.max(1,side.length-1));
   side.forEach(({link},j)=>{
    const west=side===b.outer?!b.col:b.col;
    link[b===link.l?"a":"b"]=point(b.x+(west?0:bw),b.cy+(j-(side.length-1)/2)*step)
   })
  }
 }
 const lanes=new Map();
 for(const edge of links){
  const {l,r,i,group,outer,e,a:start,b:end}=edge;
  const pos=lanes.get(group)||0;lanes.set(group,pos+1);
  const t=(pos+.5)/count(group);
  const track=Math.round(outer?(l.col?r.x+bw+(margin-28)*t+12:r.x-(margin-28)*t-12):cx+(gap-100)*(t-.5));
  const pts=start[1]===end[1]?[start,end]:[start,[track,start[1]],[track,end[1]],end];
  const say=common(i),name=l.c.ref+" 与 "+r.c.ref+" · "+e.count+" 个共同网络";
  const g=circuit(p,"shared:"+e.a+":"+e.b,say,[e.a,e.b],[],pts,name);
  if(!outer){
   // Reserve the two strips nearest the devices for count labels. No
   // vertical tracks pass through them, even when several wires cross.
   const use=l.inner.length<=r.inner.length?l:r;
   if(use.inner.length<=Math.max(1,Math.floor((ch-10)/22)+1)&&e.count<1000){
    const pt=l===use?start:end,x=pt[0]+(use.col?-25:25);
    rect(g,x-18,pt[1]-11,36,22,"board-count",{rx:2});
    text(g,x,pt[1],e.count+"","port-label","middle")
   }
  }
 }
}

function component(surface,v,a,W,H){
 const n=a.contacts.length, h=Math.max(H,120+n*46),w=Math.max(W,586);
 const p=view(surface,v,w,h),c=a.parts[0];
 const margin=Math.round(w*.052), gap=Math.min(216,Math.max(64,w*.16));
 const bw=Math.round((w-2*margin-gap)*.52),x=w-margin-(w-2*margin-gap-bw);
 const dy=Math.min(66,Math.floor((h-120)/Math.max(1,n)));
 const ch=Math.max(109,82+n*dy), top=Math.round((h-ch)/2);
 const box=shape(p,c,key("个器件",0,"的位号原文"),margin,top,bw,ch);
 if(!n){
  text(box,margin+12,top+80,a.pads?"没有可核对的焊盘":"没有已核对的多器件网络","note");
  text(p.names,x,h/2,"缺少依据无法判定断路","warning");
  return
 }
 text(p.names,x,top+45,"所在网络","note");
 a.contacts.forEach((e,i)=>{
  const y=Math.round(top+75+dy*(i+.5)),sx=margin+bw,say=pin(i,"网络");
  const caption=unit(a)+" "+e.number;
  circuit(p,e.net,say,[e.part],[e.id],[[sx,y],[x,y]],caption+" · "+e.name);
  const end=cue(action(p.faces,{id:e.net,say,title:e.name},"net-card"),e.net);
  rect(end,x,y-18,w-margin-x,36,"outline");
  text(end,x+12,y,e.name,"tag","start",w-margin-x-24);
  ring(end,x,y-18,w-margin-x,36);
  contact(p,e,e.net,say,sx,y,-1,caption,bw-19);
 });
}
// Distinct design networks only. Each row has a pair of verified contacts.
// Group repeated occurrences by identity, never by model or visible name.
function neighborhood(surface,v,a,W,H){
 const items=new Map(a.parts.map((x,i)=>[x.id,{...x,i}]));
 const anchor=a.parts[0], groups=new Map();
 for(const [i,lane] of a.lanes.entries()){
  const source=a.contacts[lane.left],peer=a.contacts[lane.right];
  if(!groups.has(peer.part))groups.set(peer.part,[]);
  groups.get(peer.part).push({i,source,peer,lane})
 }
 const n=a.lanes.length;
 const both=W>=962&&groups.size>1;
 const sides=[[],[]], counts=[0,0];
 for(const list of groups.values()){
  const k=both&&counts[0]<=counts[1]?0:1;
  counts[k]+=list.length;sides[k].push(list)
 }
 const lanes=Math.max(1,...counts),w=Math.max(W,640),margin=w>=1120?25:14;
 const centerWidth=both?Math.min(298,Math.round(w*.217)):Math.min(320,Math.round(w*.298));
 const left=both?Math.round((w-centerWidth)/2):margin;
 const space=both?left-margin:w-centerWidth-margin*2;
 const pw=Math.min(356,Math.round(space*.57));
 const gap=space-pw;
 const h=Math.max(H,120+lanes*65,...sides.map(items=>items.length*90+36));
 const dy=Math.min(174,Math.floor((h-36)/lanes));
 const p=view(surface,v,w,h);
 p.root.classList.add("peer-map");
 const ref=(x)=>device(items.get(x.id).i);
 function name(parent,part,x,y,width,cls="peer-model"){
  const model=part.model;
  let cut=0;
  while(cut<model.length&&widthOf(model.slice(0,cut+1),15,true)<=width)cut++;
  if(cut&&cut<model.length&&widthOf(model.slice(cut),15,true)<=width){
   const pivot=Math.max(model.lastIndexOf("-",cut-1),model.lastIndexOf("_",cut-1))+1;
   if(pivot&&widthOf(model.slice(pivot),15,true)<=width)cut=pivot;
   text(parent,x,y-9,model.slice(0,cut),cls,"start",width);
   text(parent,x,y+9,model.slice(cut),cls,"start",width)
  }else text(parent,x,y,model,cls,"start",width)
 }
 function box(part,x,y,bw,bh,center=false){
  const g=action(p.faces,{id:part.id,title:description(part),say:ref(part)},"device"+(center?" origin":""));
  g.dataset.object=part.id;
  rect(g,x,y,bw,bh,"outline");
  rect(g,x+1,y+1,bw-2,28,"cap");
  if(center)rect(g,x,y,4,29,"",{fill:"var(--gold)"});
  text(g,x+13,y+15,part.ref,"title","start",bw-24);
  const label=purpose(part),span=bw-40-widthOf(part.ref,18,true);
  if(label&&span>26)text(g,x+bw-13,y+15,label,"note","end",span);
  name(g,part,x+13,y+50,bw-26);
  ring(g,x+1,y+1,bw-2,bh-2);
  return g
 }
 const depth=Math.max(106,Math.min(h-34,lanes*dy-12));
 const top=Math.round((h-depth)/2);
 if(!n){
  box(anchor,w/2-126,h/2-78,252,99,true);
  hint(p,h/2+50,v.note);
  return
 }
 const origin=box(anchor,left,top,centerWidth,depth,true);
 for(let k=0;k<2;k++){
  if(!counts[k])continue;
  const sign=k?1:-1;
  const x=k?w-margin-pw:margin, sx=k?left+centerWidth:left, ex=k?x:x+pw;
  const step=Math.min(180,(h-36)/counts[k]);
  let y=(h-step*counts[k])/2;
  for(const list of sides[k]){
   const bh=Math.round(Math.min(118+Math.max(0,list.length-1)*82,step*list.length-10));
   const by=Math.round(y+(step*list.length-bh)/2);
   const part=items.get(list[0].peer.part);
   box(part,x,by,pw,bh);
   for(const [j,r] of list.entries()){
    const cy=Math.round(by+62+(j+.5)*(bh-62)/list.length);
    const py=Math.max(top+75,Math.min(cy,top+depth-14));
    const mid=(sx+ex)/2,sy=cy;
    const e=r.source,z=r.peer;
    const say=network(r.i),label=e.name+" · "+e.total+" 个端点";
    const line=circuit(p,e.net,say,[e.part,z.part],[e.id,z.id],
      py===cy?[[sx,cy],[ex,cy]]:[[sx,py],[sx+sign*12,py],[sx+sign*12,cy],[ex,cy]],label);
    line.dataset.ordinal=r.i;
    const group=cue(action(p.faces,{id:e.net,title:label,say},"net-card"),e.net);
    const ww=Math.max(58,Math.min(gap-22,widthOf(e.name,14,true)+20));
    rect(group,mid-ww/2,sy-14,ww,28,"outline",{rx:2});
    text(group,mid,sy,e.name,"net-name","middle",ww-10);
    ring(group,mid-ww/2,sy-14,ww,28);
    if(e.total>2){
     const cap="另 "+(e.total-2)+" 端";
     const sz=widthOf(cap,13)+12;
     rect(group,mid-sz/2,sy+16,sz,19,"",{fill:"var(--canvas)"});
     text(group,mid,sy+25,cap,"note","middle")
    }
    const caption=u=>u.number||unit(a)+"待核";
    contact(p,e,e.net,say,sx,py,-sign,caption(e),Math.min(96,centerWidth*.44));
    contact(p,z,e.net,say,ex,cy,sign,unit(a)+" "+caption(z),pw-30);
   }
   y+=list.length*step
  }
 }
 if(!both&&centerWidth>198&&depth>175){
  text(origin,left+13,top+86,a.available+" 个网","note","start",centerWidth*.46);
  text(origin,left+13,top+108,a.peers+" 个对端","note","start",centerWidth*.46)
 }
}

function comparison(surface,v,a,W,H){
 const n=a.shared.length,h=Math.max(H,132+56*n),w=Math.max(W,704);
 const p=view(surface,v,w,h), margin=22;
 const bw=Math.min(304,Math.floor(w*.301)),right=w-margin-bw;
 const mid=Math.min(244,w-2*(bw+margin+36));
 const dy=Math.min(82,Math.floor((h-127)/Math.max(n,1)));
 const height=Math.max(110,n*dy+85),top=Math.round((h-height)/2);
 const ix=margin+bw;
 a.parts.forEach((o,i)=>shape(p,o,device(i),i?right:margin,top,bw,height));
 if(!n){
  text(p.names,w/2,h/2,"没有已核对的共同网络","warning","middle",right-ix-12);
  hint(p,top+height+28,"未查到连接依据，不能据此推断两端断开。");
  return
 }
 a.shared.forEach((r,i)=>{
  const y=Math.round(top+73+(i+.5)*dy),x=w/2;
  const say=network(i),label=r.name+" · "+r.total+" 个端点";
  circuit(p,r.id,say,[r.left.part,r.right.part],[r.left.id,r.right.id],[[ix,y],[right,y]],label);
  const g=cue(action(p.faces,{id:r.id,title:label,say},"net-card"),r.id);
  rect(g,x-mid/2,y-19,mid,38,"outline");
  text(g,x,y,r.name,"tag","middle",mid-12);
  ring(g,x-mid/2,y-19,mid,38);
  for(const side of ["left","right"]){
   const e=r[side],num=r[side+"Count"],left=side==="left";
   const caption=unit(a)+" "+e.number+(num===1?"":" 等 "+num+" 处");
   contact(p,e,r.id,say,left?ix:right,y,left?-1:1,caption,bw-22)
  }
 })
}
function single(surface,v,a,W,H){
 const n=a.contacts.length,rows=Math.max(1,Math.ceil(n/2));
 const h=Math.max(H,rows*111+42),w=Math.max(W,630);
 const p=view(surface,v,w,h),cx=Math.floor(w/2);
 if(!n){
  hint(p,h/2,a.folded?"这个网络的端点都已折叠。可以让我显示连接器。":"这个网络暂无可核对的端点。");
  return
 }
 const entities=new Map(a.parts.map((c,i)=>[c.id,{c,i}]));
 const bw=Math.min(350,Math.floor(w*.357)),gap=Math.min(132,Math.floor(w*.09));
 const pitch=Math.min(164,(h-40)/rows),height=Math.min(106,pitch-16);
 const base=Math.round((h-pitch*rows)/2);
 const ends=a.contacts.map((e,i)=>({e,i,x:i%2?cx+gap:cx-gap-bw,y:Math.round(base+(Math.floor(i/2)+.5)*pitch-height/2)}));
 const pts=ends.map(({y})=>y+height-16),direct=rows===1;
 const id=a.network;
 const all=Array.from(entities.keys());
 const pins=a.contacts.map(e=>e.id);
 if(n>2){
  const g=cue(svg(p.wires,"g",{class:"wire","data-id":id,"data-items":all.join(" "),"data-pair":pins.join(" ")}),id);
  g.style.setProperty("--tone","var(--electrical)");
  for(const cl of ["over","lead"])svg(g,"path",{d:"M"+cx+" "+pts[0]+" V"+pts.at(-1),class:cl})
 }
 for(const {e,i,x,y} of ends){
  const pt=pts[i],left=!(i%2),sx=x+(left?bw:0);
  const {c}=entities.get(e.part);
  const card=shape(p,c,pin(i,"器件"),x,y,bw,height);
  if(e.id===a.origin)card.classList.add("picked");
  card.dataset.contact=e.id;
  const say=pin(i,"原文");
  circuit(p,id,say,all,pins,[[sx,pt],[cx,pt]],e.ref+" · "+unit(a)+" "+e.number);
  const label=contact(p,e,id,say,sx,pt,left?-1:1,unit(a)+" "+e.number,bw-20);
  if(e.id===a.origin)label.classList.add("picked");
  if(!direct&&left&&i+1<n){
   const dot=svg(p.marks,"circle",{cx,cy:pt,r:5,"class":"joint",fill:"var(--electrical)","pointer-events":"none"});
   dot.style.setProperty("--tone","var(--electrical)")
  }
 }
 if(n===1)svg(p.marks,"circle",{cx,cy:pts[0],r:4,fill:"var(--electrical)"});
}
function collection(surface,v,a,W,H){
 const n=a.parts.length,cols=W>882?3:2;
 const rows=Math.max(1,Math.ceil(n/cols));
 const w=Math.max(W,575),h=Math.max(H,rows*91+30);
 const p=view(surface,v,w,h);
 const bw=Math.min(310,(w-58)/cols-22),pitch=Math.min(132,(h-30)/rows);
 const x0=(w-cols*(bw+22))/2+11, y0=(h-pitch*rows)/2;
 a.parts.forEach((c,i)=>{
  const x=x0+(i%cols)*(bw+22),y=y0+Math.floor(i/cols)*pitch+10;
  shape(p,c,device(i),x,y,bw,Math.min(87,pitch-20))
 })
}
// Local questions on a narrow canvas. Use a separate row per network and
// keep both endpoint identities. Optional targets submit the same plain question.
function narrow(surface,v,a,dom){
 const box=dom("section","small-design",null,surface);
 box.dataset.mode=a.mode;
 box.setAttribute("aria-label",v.title);
 const parts=new Map(a.parts.map(item=>[item.id,item]));
 const entry=(parent,kind,say,id)=>{
  const item=dom("button",kind,null,parent);
  item.type="button";item.dataset.say=say;item.dataset.id=id;return item
 };
 function part(x,say,parent=box){
  const item=entry(parent,"device",say,x.id);
  item.dataset.object=x.id;
  dom("b","",x.ref,item);dom("strong","",x.model,item);
  if(purpose(x))dom("small","",purpose(x),item);
  return item
 }
 function terminal(parent,e,say,total=1){
  const item=entry(parent,"port",say,e.id);
  item.dataset.endpoint=e.id;item.dataset.object=e.part;
  item.dataset.trace=e.net;item.dataset.items=e.part;
  const n=unit(a)+" "+e.number+(total===1?"":" 等 "+total+" 处");
  dom("span","",e.ref,item);dom("b","",n,item);
  return item
 }
 function net(parent,name,id,say,owners){
  const item=entry(parent,"net-card",say,id);
  item.dataset.trace=id;item.dataset.items=owners.join(" ");
  dom("strong","",name,item)
 }
 if(a.mode==="neighbors"){
  part(a.parts[0],device(0));
  if(!a.lanes.length)dom("p","no-net",v.note,box);
  for(const [i,r] of a.lanes.entries()){
   const line=dom("div","small-pair",null,box),say=network(i);
   const e=a.contacts[r.left],z=a.contacts[r.right];
   terminal(line,e,say);
   net(line,e.name+(e.total>2?" · 另 "+(e.total-2)+" 端":""),e.net,say,[e.part,z.part]);
   terminal(line,z,say);
   part(parts.get(z.part),device(a.parts.findIndex(x=>x.id===z.part)))
  }
 }else if(a.mode==="pair"){
  a.parts.forEach((x,i)=>part(x,device(i)));
  if(!a.shared.length)dom("p","no-net","没有已核对的共同网络，不能据此判定断开。",box);
  for(const [i,r] of a.shared.entries()){
   const line=dom("div","small-pair",null,box),say=network(i);
   terminal(line,r.left,say,r.leftCount);
   net(line,r.name,r.id,say,[r.left.part,r.right.part]);
   terminal(line,r.right,say,r.rightCount)
  }
 }else if(a.mode==="component"){
  part(a.parts[0],key("个器件",0,"的位号原文"));
  for(const [i,e] of a.contacts.entries()){
   const line=dom("div","small-pin",null,box),say=pin(i,"网络");
   terminal(line,e,say);net(line,e.name,e.net,say,[e.part])
  }
  if(!a.contacts.length)dom("p","no-net",a.pads?"没有可核对的焊盘":"没有已核对的多器件网络。不能推断断开。",box)
 }else{
  const head=dom("strong","small-bus",v.title,box);
  head.dataset.trace=a.network;head.dataset.items=a.parts.map(x=>x.id).join(" ");
  for(const [i,e] of a.contacts.entries()){
   const line=dom("div","small-net",null,box);
   const pad=terminal(line,e,pin(i,"原文"));
   if(e.id===a.origin)pad.classList.add("picked");
   part(parts.get(e.part),pin(i,"器件"),line)
  }
  if(!a.contacts.length)dom("p","no-net",a.folded?"端点均已折叠，可说“显示连接器”。":"没有已核对的端点。",box)
 }
}

export function drawDesign(surface,v,dom){
 const a=v.designReview,b=v.designProof;
 if(b){
  const page=dom("section","port-proof",null,surface);
  const e=b.contact;
  const top=dom("div","port-source",null,page);
  dom("strong","port-symbol",b.part.ref+(e?" · "+unit(b)+" "+e.number:""),top);
  dom("i","citation-stroke",null,top);
  dom("b","",e?e.name:b.part.model,top);
  dom("small","",v.title,top);
  const orig=dom("article","",null,page);
  dom("small","",v.note,orig);
  dom("pre","",v.quote,orig);
  return
 }
 if(surface.clientWidth<(a.mode==="neighbors"?720:590)&&["component","pair","net","neighbors"].includes(a.mode))return narrow(surface,v,a,dom);
 const draw={neighbors:neighborhood,home:overview,component,pair:comparison,net:single,group:collection}[a.mode];
 draw(surface,v,a,surface.clientWidth,surface.clientHeight);
}
export function spotlight(surface,node){
 const key=node?.dataset.trace;
 for(const g of surface.querySelectorAll(".hover"))g.classList.remove("hover");
 if(!key)return;
 const ids=new Set();
 for(const g of surface.querySelectorAll("[data-trace]")){
  if(g.dataset.trace!==key)continue;
  g.classList.add("hover");
  for(const name of (g.dataset.items||"").split(" "))if(name)ids.add(name)
 }
 for(const owner of surface.querySelectorAll(".device")){
  if(ids.has(owner.dataset.object))owner.classList.add("hover")
 }
}

// Plain-language suggestions. No internal object, board key or claim is accepted
// from the client. A keyboard user can submit any of these questions verbatim.
const cmd=(title,say,id)=>({title,say,id});
export function designActions(v){
 const a=v.designReview,b=v.designProof,out=[];
 if(b){
  if(b.more)out.push(cmd("继续看原文","下一页原文"));
  out.push(cmd("返回","返回"));
 }else{
  if(a.mode==="component"){
   out.push(cmd("型号依据",key("个器件",0,"的型号原文")));
  }
  if(a.next)out.push(cmd("下一组","下一组"));
  if(a.mode==="net"&&a.folded)out.push(cmd("显示连接器","显示连接器"));
  if(a.mode!=="home"&&out.length<2)out.push(cmd("返回","返回"));
  if(!out.length)out.push(cmd("查看版图","回到版图"))
 }
 return out
}
export function designNav(v,nav,{by,group,button,dom}){
 const a=v.designReview,b=v.designProof;
 by("tree-title").textContent="设计原件";
 group(nav,"当前版图");
 const t=dom("div","progress-item current",(a||b).name,nav);
 t.title=t.textContent;
 button(nav,"返回","plain","back");
 if(!a)return;
 if(a.mode!=="home")button(nav,"回到版图","plain","tree");
 group(nav,"图中器件");
 for(const [i,item] of a.parts.entries()){
  const title=item.ref+(item.value?" · "+item.value:"");
  const e=button(nav,cmd(title,device(i),item.id),"plain","block");
  e.title=description(item)
 }
}
export function designHeader(v,tabs,bar,title,button,dom){
 const a=v.designReview,b=v.designProof;
 if(a?.mode==="neighbors"&&document.body.hasAttribute("data-contact-map")){
  dom("strong","current-tab",a.pads?"焊盘同网":"引脚同网",tabs);
  dom("b","map-layout",a.name,tabs).title=a.name;
  dom("small","map-file",a.file.split(/[\\/]/).pop(),tabs).title=a.file+" · "+a.sha;
  dom("h1","",v.title,title);
  dom("small","",a.available?"已展开 "+(a.offset+1)+"–"+(a.offset+a.shown)+" / "+a.available+" 个网":"当前没有可见对端",title);
  if(a.peers)dom("small","",a.peers+" 个对端器件",title);
  if(a.folded)dom("small","tip",a.folded+" 个网的对端只有连接器",title);
  return
 }
 button(tabs,"返回","","back");
 if((a||b).returnable)button(tabs,"回到接点图","","branch");
 dom("strong","current-tab",b?"原件核对":a.partial?(a.pads?"局部草稿":"原件引脚"):noun[a.mode],tabs);
 const sub=dom("small","",(a||b).name,tabs);sub.title=(a||b).file;
 if(v.portTrail){
  const r=v.portTrail;
  const trail=dom("small","port-trail",null,bar);
  dom("span","",r.via+" · 端子待核",trail);
  const from=dom("b","","起点 "+r.label,trail);
  from.title=r.label;
 }
 if(b){
  if(b.more)button(bar,"下一页原文","plain","go");
  dom("small","","同一份原件 · 文件指纹已核对",bar);
  dom("h1","",b.part.ref+(b.contact?" · "+unit(b)+" "+b.contact.number:""),title);
  dom("small","",v.title,title);
  return
 }
 if(a.mode!=="home")button(bar,"回到版图","plain","tree");
 if(["home","net"].includes(a.mode))button(bar,a.include?"隐藏连接器":"显示连接器","plain");
 if(a.previous)button(bar,"上一组","plain","back");
 if(a.next)button(bar,"下一组","plain","go");
 dom("h1","",v.title,title).title=v.title;
 const collection=["home","group"].includes(a.mode);
 const suffix=collection?"件":["pair","neighbors"].includes(a.mode)?"个网络":"处";
 const span=a.shown?(a.offset+1)+"–"+(a.offset+a.shown)+" / "+a.available:"0";
 dom("small","",span+" "+suffix,title);
 if(a.mode==="neighbors"){
  dom("small","",a.peers+" 个可见对端器件",title);
  if(a.folded)dom("small","tip",a.folded+" 个网仅连收起的连接器",title)
 }else if(a.folded)dom("small","tip","已折叠 "+a.folded+(collection?" 个连接器":" 个连接器端点"),title)
}
export function designDetails(v,title,box,{dom,button,table}){
 const a=v.designReview,b=v.designProof;
 if(b){
  dom("strong","","取证范围",title);
  const s=dom("div","port-summary",null,box),t=dom("div","",null,s);
  dom("b","",b.name+" · "+b.part.ref,t);
  dom("span","",b.receipt.file,t).title=b.receipt.file;
  const scope=b.contact?b.pads?"仅核对焊盘入网，不推定引脚。":"已核对该端点的板内网络。":"本次引用只对应所指的器件与资料。";
  dom("p","",scope+"不能据此确认实物版本或板间配接。",s);
  return
 }
 if(a.mode==="neighbors"){
  dom("strong","","网络与端点",title);
  dom("span","","每网展开两端 · 位置按原件行号核对",title);
  table(v,["网络",a.parts[0].ref+" · "+unit(a),"对端器件 · "+unit(a),"原件行号","全网端点"],a.lanes.map((r,i)=>{
   const x=a.contacts[r.left],y=a.contacts[r.right];
   return {id:x.net,say:network(i),cells:[x.name,x.number,y.ref+" · "+y.number,x.line+" / "+y.line,r.total]}
  }),box);
 }else if(a.mode==="pair"){
  dom("strong","","共同网络",title);
  dom("span","","按同网端点比较，未指定传输方向",title);
  table(v,["网络",...a.parts.map(x=>x.ref+" · "+unit(a)),"网络总端点"],a.shared.map((x,i)=>{
   const side=k=>x[k].number+(x[k+"Count"]>1?" 等 "+x[k+"Count"]+" 处":"");
   return {id:x.id,say:network(i),cells:[x.name,side("left"),side("right"),x.total]}
  }),box);
 }else if(a.mode==="component"||a.mode==="net"){
  dom("strong","","接点原文",title);
  dom("span","",a.pads?"只核对焊盘，未推定引脚":"同一版图 · 可逐个核对",title);
  if(a.mode==="component")button(title,cmd("查看型号依据",key("个器件",0,"的型号原文")),"compact tail","source");
  table(v,["位号",unit(a),"网络","核对"],a.contacts.map((e,i)=>({
   id:e.id,say:pin(i,"原文"),cells:[e.ref,e.number,e.name,"查看原文"]})),box);
 }else if(v.links.length){
  dom("strong","","共网器件",title);
  dom("span","","数字为共同网络数，不等同于独立信号数",title);
  const parts=new Map(a.parts.map(c=>[c.id,c.ref]));
  table(v,["器件","对端器件","共同网络","核对"],v.links.map((l,i)=>({
   id:"shared:"+l.a+":"+l.b,say:common(i),cells:[parts.get(l.a),parts.get(l.b),l.count,"展开网络"]})),box)
 }else{
  dom("strong","","器件",title);
  dom("span","","当前组未展开同网关系",title);
  table(v,["位号","名称与数值","型号","网络数"],a.parts.map((c,i)=>({
   id:c.id,say:device(i),cells:[c.ref,purpose(c)||"待查",c.model,c.networks]})),box)
 }
}
export function designLegend(a){
 const desc=a.partial&&a.pads?"局部 · "+a.modeledNets+" 个网 · 另有 "+a.outside.nets+" 个网未入模":
   a.pads?"焊盘入网 · 不推定引脚":"只计已核对的多器件网络";
 if(a.mode==="home")return desc+(a.other?" · 另有 "+a.other+" 对未展开":"");
 if(a.mode==="group")return "只按当前条件分组";
 if(a.mode==="neighbors")return (a.pads?"焊盘同网，未推定引脚":"同一版图 · 已核对引脚")+" · 不推定传输方向";
 return desc+" · 不推定方向"
}
