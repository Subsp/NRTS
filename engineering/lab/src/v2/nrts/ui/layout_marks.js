// Read-only coordinates. Preserve each source segment, never close gaps,
// bridge layers, draw guessed pads or connect device origins to a track.
const paint=["#017b86","#5667a4","#b0542d","#567337","#84734b","#9b537a","#2373a3","#935847","#4e806b","#6d548b"];
const types={LINE:"线段",VIA:"过孔",ARC:"圆弧",POUR:"铺铜",FILL:"填充",POLY:"多边形",PAD:"焊盘图元"};
const fmt=n=>n.toLocaleString("zh-CN");

export function marksHeader(v,tabs,title,dom){
 const m=v.markPlot;
 dom("strong","current-tab",v.title,tabs);
 dom("b","map-layout",m.title,tabs);
 dom("small","map-file",m.file.split(/[\\/]/).pop(),tabs).title=m.file;
 dom("h1","",m.name||m.title,title).title=m.name||m.title;
 if(m.pads)dom("small","",fmt(m.pads)+" 条焊盘记录",title);
 dom("small","",fmt(m.matches)+" 条"+(m.name?"同名":"具名")+"图元记录",title);
 dom("small","tip",m.sha.slice(0,12),title).title=m.sha
}

function bounds(rows,parts){
 let x=Infinity,y=Infinity,X=-Infinity,Y=-Infinity;
 function add(xx,yy){
  x=Math.min(x,xx);X=Math.max(X,xx);
  y=Math.min(y,yy);Y=Math.max(Y,yy)
 }
 for(const r of rows){
  add(r[2],r[3]);
  if(r.length===6)add(r[4],r[5])
 }
 for(const c of parts)if(c.xy)add(...c.xy);
 if(!isFinite(x))return null;
 return {x,y,X,Y,cx:(x+X)/2,cy:(y+Y)/2,width:Math.max(1,X-x),height:Math.max(1,Y-y)}
}

function diagram(holder,m,layers,dom){
 const c=dom("canvas","native-plot",null,holder);
 c.setAttribute("aria-label",m.title+" · "+(m.name||"具名图元")+"的线段和过孔位置");
 const w=holder.clientWidth,h=holder.clientHeight;
 if(!w||!h)return;
 const ratio=Math.min(2,Math.max(1,window.devicePixelRatio||1),3300/Math.max(w,h));
 c.width=Math.round(w*ratio);c.height=Math.round(h*ratio);
 const g=c.getContext("2d");
 g.scale(ratio,ratio);
 const selected=m.plot.focus,other=m.plot.context;
 const fixed=m.landings?.shown.length;
 const positions=fixed?m.landings.shown.map(a=>({
  xy:a.xy,ref:m.parts.find(p=>p.id===a.id).ref+" · "+a.number
 })):m.parts;
 const scope=bounds(selected,positions)||bounds(other,[]);
 if(!scope)return;
 const narrow=w<540,pad=fixed?(narrow?37:62):narrow?21:40;
 const scale=Math.min((w-pad*2)/scope.width,(h-pad*2)/scope.height);
 const X=x=>(x-scope.cx)*scale+w/2,Y=y=>(scope.cy-y)*scale+h/2;
 const palette=new Map(layers.map((id,i)=>[id,paint[i%paint.length]]));
 const full=m.reason==="layout";
 const hot=!full&&m.reason!=="declared";
 function plot(records,background){
  const lines=new Map(),holes=[];
  for(const r of records){
   if(r.length===4){holes.push(r);continue}
   const [line,id,x,y,x2,y2]=r;
   const color=background?"#d4dcdb":palette.get(id)||"#74868d";
   if(!lines.has(color))lines.set(color,new Path2D());
   const path=lines.get(color);
   path.moveTo(X(x),Y(y));path.lineTo(X(x2),Y(y2))
  }
  g.save();
  g.lineCap="round";g.lineJoin="round";
  const thick=background?.75:full?.85:hot?1.65:2.75;
  g.globalAlpha=background?.73:full?.81:1;
  for(const [color,path] of lines){
   if(!background&&!full){
    g.lineWidth=thick+2.5;g.strokeStyle="#fff";g.stroke(path)
   }
   g.lineWidth=thick;g.strokeStyle=color;g.stroke(path)
  }
  if(holes.length){
   const points=new Path2D(),r=background?1.35:full?1.65:hot?2.5:4;
   for(const row of holes){
    const x=X(row[2]),y=Y(row[3]);
    points.moveTo(x+r,y);points.arc(x,y,r,0,Math.PI*2)
   }
   g.strokeStyle=background?"#d5dedb":full?"#4c6260":"#8b6122";
   g.lineWidth=background?.7:full?.95:1.5;
   g.fillStyle=background||full?"white":"#f7d570";
   g.fill(points);g.stroke(points)
  }
  g.restore()
 }
 plot(other,true);
 plot(selected,false);
 const places=positions.filter(x=>x.xy).map(part=>({part,x:X(part.xy[0]),y:Y(part.xy[1])}));
 const blocked=places.map(a=>[a.x-7,a.y-7,14,14]);
 if(fixed)for(const q of selected){
  if(q.length===4)blocked.push([X(q[2])-6,Y(q[3])-6,12,12])
 }
 const clash=([x,y,width,height])=>blocked.some(([bx,by,bw,bh])=>x<bx+bw+3&&x+width+3>bx&&y<by+bh+3&&y+height+3>by);
 g.font="600 14px 'Segoe UI',sans-serif";g.textBaseline="middle";
 for(const {part,x,y} of places){
  const bw=12+g.measureText(part.ref).width,bh=23;
  let room=null;
  for(const d of [12,34,58,82]){
   for(const [dx,dy] of [[d,-d-bh],[-d-bw,d],[d,d],[-d-bw,-d-bh],[d,-11],[-d-bw,-11],[-bw/2,-d-bh],[-bw/2,d]]){
    const box=[x+dx,y+dy,bw,bh];
    if(box[0]>2&&box[1]>2&&box[0]+bw<w-2&&box[1]+bh<h-2&&!clash(box)){room=box;break}
   }
   if(room)break
  }
  g.save();
  if(room){
   blocked.push(room);
   const [l,t]=room;
   g.beginPath();g.moveTo(x,y);g.lineTo(l+bw/2,t+bh/2);
   g.strokeStyle="#304044";g.setLineDash([3,3]);g.lineWidth=1.5;g.stroke();
   g.fillStyle=fixed?"#035961":"#293a3e";g.fillRect(l,t,bw,bh);
   g.fillStyle="#fff";g.fillText(part.ref,l+6,t+bh/2)
  }
  g.restore();
  if(fixed){
   g.beginPath();g.arc(x,y,6.2,0,Math.PI*2);
   g.fillStyle="#fff";g.fill();
   g.strokeStyle="#035961";g.lineWidth=2.5;g.stroke();
   g.fillStyle="#efad17";g.fillRect(x-2.5,y-2.5,5,5);
   continue
  }
  g.fillStyle="#263536";g.fillRect(x-5,y-5,10,10);
  g.fillStyle="#ffcf43";g.fillRect(x-3,y-3,6,6)
 }
}

export function drawMarks(surface,v,dom){
 const m=v.markPlot,parts=m.parts;
 const box=dom("section","mark-sheet",null,surface);
 const layout=dom("div","mark-figure",null,box);
 const holder=dom("div","mark-paper",null,layout);
 const side=dom("aside","mark-key",null,box);
 const full=m.reason==="layout";
 const layers=[...new Set(m.plot.focus.filter(r=>r.length===6&&r[1]!=null).map(r=>r[1]))].sort((a,b)=>a-b);
 const legend=dom("div","mark-legend",null,layout);
 for(const [i,id] of layers.slice(0,5).entries()){
  const item=dom("span","",null,legend);
  dom("i","",null,item).style.background=paint[i%paint.length];
  dom("span","","层号 "+id,item)
 }
 if(layers.length>5)dom("span","","另有 "+(layers.length-5)+" 层",legend);
 if(m.plot.focus.some(r=>r.length===4))dom("span","via-symbol","过孔",legend);
 if(m.landings?.shown.length)dom("span","pad-symbol","焊盘标称中心",legend);
 else if(parts.some(p=>p.xy))dom("span","chip-symbol","器件原点",legend);
 if(!full&&m.plot.context.length)dom("span","muted-key","灰色为同版图背景",legend);
 function caption(label){dom("h2","",label,side)}
 function item(name,desc){
  const line=dom("div","mark-stat",null,side);
  dom("b","",name,line);dom("span","",desc,line)
 }
 if(m.pads){
  caption("焊盘原标注");
  item((m.ref||"未标位号")+" · "+(m.terminal||"端号待查"),"第 "+m.line+" 行");
  if(m.alternate){
   const alt=dom("div","mark-warning",null,side);
   dom("small","","同版图大小写近名",alt);
   dom("b","",m.alternate.name,alt);
   dom("small","","定义在第 "+m.alternate.line+" 行 · 尚未采用",alt)
  }else{
   dom("p","mark-warning",m.reason==="ambiguous"?"精确同名定义有歧义":m.variants?m.variants+" 个近名均待核":"缺少精确同名定义",side)
  }
 }
 if(parts.length){
  caption(full?"定位器件":"同网器件");
  for(const p of parts){
   const line=dom("div","mark-part",null,side);
   dom("b","",p.ref,line);
   const caption=dom("span","",p.model,line);
   caption.title=p.model;
   if(p.value&&p.value!=="*"&&p.value!==p.model)dom("strong","mark-value",p.value,caption);
   if(!p.xy)dom("small","","位置待查",line)
  }
  if(m.peers>parts.length)dom("small","","已列 "+parts.length+" / "+m.peers+" 个可见器件",side)
 }
 if(m.landings){
  const a=m.landings;
  caption("线端与焊盘中心重合");
  dom("small","",a.exact+" / "+a.checked+" 个 · 仅核对所列器件",side);
  const details=dom("div","mark-pad-group",null,side);
  for(const r of a.shown){
   const part=parts.find(p=>p.id===r.id);
   const cell=dom("div","mark-pad",null,details);
   dom("b","",part.ref+" · "+r.number,cell);
   dom("span","","线段 "+r.traceLine+" 行",cell);
   dom("small","","封装 "+r.footprintLine+" 行 · 焊盘 "+r.line+" 行",cell);
   cell.title=r.footprintArchive+" · "+r.footprintLine+" / "+r.archive+" · "+r.traceLine
  }
  if(a.exact>a.shown.length)dom("small","","图中标出 "+a.shown.length+" 个",side);
  if(a.checked>a.exact)dom("small","mark-incomplete","其余位置未证实，不据此判断断路。",side)
 }
 caption(full?"具名记录":"同名记录");
 for(const e of m.examples){
  const row=dom("div","mark-stat",null,side);
  dom("span","",types[e.kind]||e.kind,row);
  dom("small","","例 · "+e.line+" 行",row).title=e.archive+" · "+e.line;
  dom("b","",fmt(m.types[e.kind]),row)
 }
 if(!m.examples.length)dom("small","","未见有据可查的图元标注",side);
 if(m.plot.incomplete)dom("p","mark-warning","有未定位、歧义或超限图元，图示不完整。",side);
 dom("small","mark-caution",m.pads?"标注匹配仅作线索，未建立连接。":m.landings?"只核对同层标称位置，未验证导通或实装。":"只画线段与过孔，器件原点不能作为端子。",side)
 // Finish the grid (including the side key) before measuring its drawing area.
 if(m.plot.focus.length||parts.some(x=>x.xy))diagram(holder,m,layers,dom);
 else dom("strong","mark-empty",m.name?"未见可投影的精确同名线段或过孔":"缺少可绘制的原件位置",holder);
}
