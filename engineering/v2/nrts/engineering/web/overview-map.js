// The large-model overview keeps one position per model id and one curve per genuine relation.
// Zooming is purely visual. The detailed neighbourhood is rendered by the upstream panel.
export function overviewMap(el,g,state,shortname,selection,onPick){
 const canvas=document.createElement('canvas'),tip=document.createElement('span')
 canvas.tabIndex=0;canvas.setAttribute('aria-label','工程全图。滚轮缩放，按住拖动平移。可使用右侧名称搜索定位各对象。')
 canvas.id='top-map';tip.className='map-tip';tip.hidden=true
 el.replaceChildren(canvas,tip)
 const font=getComputedStyle(el).getPropertyValue('--nr-font').trim()||'sans-serif'
 const by=new Map(g.nodes.map(n=>[n.id,n])),children=new Map(),at=new Map(),groups=[],points=[],adj=new Map()
 let width=0,height=0,zoom=1,tx=0,ty=0,low=.1,sx=0,sy=0,drag=null,active=selection,activeEdge=null,hot=null,raf=0,stopped=false
 const c=canvas.getContext('2d',{alpha:false})
 const kids=n=>children.get(n.id)||[]
 for(const n of g.nodes){
  if(n.parent&&by.has(n.parent)){
   if(!children.has(n.parent))children.set(n.parent,[])
   children.get(n.parent).push(n)
  }
 }
 function set(n,x,y,type,group,dx=0,dy=0){
  const t={n,x,y,type,group,dx,dy}
  at.set(n.id,t);points.push(t)
  return t
 }
 const roots=g.nodes.filter(n=>!n.parent||!by.has(n.parent))
 const boards=roots.filter(n=>kids(n).some(a=>/^Ref_/.test(a.name))&&kids(n).some(a=>/^Net_/.test(a.name)))
 const sorted=(a,b)=>shortname(a).localeCompare(shortname(b),'en',{numeric:true})
 // Size each column so even the pins of the highest fanout net have distinct hit targets.
 const multi=boards.length>0,cols=Math.min(3,boards.length)
 for(let i=0;i<boards.length;i++){
   const n=boards[i],members=kids(n),nets=members.filter(t=>/^Net_/.test(t.name)),parts=members.filter(t=>!/^Net_/.test(t.name))
   const x=12+Math.floor(i%cols)*363,y=15+Math.floor(i/cols)*686
   const box={x,y,w:349,h:664,n,name:shortname(n),a:parts.length,b:nets.length,count:0,id:i}
   groups.push(box)
   set(n,x+174,y+20,'title',box)
   for(const [list,side] of [[parts,1],[nets,-1]]){
     list.sort(sorted)
     const wt=m=>1+kids(m).length*.14,unit=576/list.reduce((s,m)=>s+wt(m),0)
     let top=y+74
     for(const m of list){
       const dh=wt(m)*unit,nx=side===1?x+66:x+283,ny=top+dh/2
       set(m,nx,ny,side===1?'part':'net',box,side,dh)
       const ports=kids(m)
       ports.forEach((p,j)=>set(p,nx+side*5,top+dh*(.05+.9*(j+.5)/ports.length),'port',box,side,dh/ports.length))
       top+=dh
     }
   }
   width=Math.max(width,x+361);height=Math.max(height,y+679)
 }
 const rest=g.nodes.filter(n=>!at.has(n.id)),base=height+6
 if(rest.length){
   const nc=multi?21:Math.max(4,Math.ceil(Math.sqrt(rest.length)*1.16))
   const pitch=multi?51:32,step=multi?14:25
   width=Math.max(width,nc*pitch+24)
   rest.forEach((n,i)=>set(n,20+(i%nc)*pitch,base+36+Math.floor(i/nc)*step,'free',null,pitch,step))
   height=base+49+(Math.ceil(rest.length/nc)-1)*step
 }
 const strands=[]
 const parents=n=>{
   const a=new Set()
   while(n&&!a.has(n.id)){a.add(n.id);n=by.get(n.parent)}
   return a
 }
 for(const [index,e] of g.edges.entries()){
   const a=at.get(e.from),b=at.get(e.to)
   if(!a||!b)continue
   const ids=new Set([...parents(a.n),...parents(b.n)])
   for(const id of ids){
    if(!adj.has(id))adj.set(id,new Set())
    adj.get(id).add(index)
   }
   if(a.group)a.group.count++
   strands.push({a,b,index})
 }
 let px=1
 function redraw(){if(!raf&&!stopped)raf=requestAnimationFrame(paint)}
 function paint(){
  raf=0
  if(stopped)return
  c.setTransform(px,0,0,px,0,0);c.fillStyle='#f7f9f8';c.fillRect(0,0,sx,sy)
  c.translate(tx,ty);c.scale(zoom,zoom)
  const vis=(x,y,w=0,h=0)=>x*zoom+tx>-w*zoom-14&&y*zoom+ty>-h*zoom-14&&x*zoom+tx<sx+w*zoom+14&&y*zoom+ty<sy+h*zoom+14
  const rect=(x,y,w,h,color)=>{c.fillStyle=color;c.fillRect(x,y,w,h)}
  const label=(t,x,y,size,color='#24292b',bold=500,align='left',max=500)=>{
   c.font=bold+' '+size+'px '+font;c.textAlign=align;c.fillStyle=color;c.fillText(t,x,y,max)
  }
  for(const b of groups){
   c.save();c.beginPath();c.roundRect(b.x,b.y,b.w,b.h,6);c.clip()
   rect(b.x,b.y,b.w,b.h,'#fff');c.strokeStyle='#92a3a6';c.lineWidth=2;c.stroke()
   rect(b.x,b.y,b.w,37,'#22282c');rect(b.x+6,b.y+9,3,19,'#f3c642')
   c.restore()
   label(String(b.id+1).padStart(2,'0'),b.x+15,b.y+24,14,'#f3c642',650)
   label(b.name,b.x+44,b.y+24,16,'#fff',650,'left',185)
   label(b.count+' 条连接',b.x+b.w-13,b.y+24,13,'#fafbfb',500,'right')
   rect(b.x+1,b.y+37,b.w-2,27,'#eaf0ef')
   label('器件  '+b.a,b.x+13,b.y+55,13,'#414f53',600)
   label('多端网络  '+b.b,b.x+b.w-13,b.y+55,13,'#414f53',600,'right')
   rect(b.x+68,b.y+72,1,580,'#edf0ee');rect(b.x+281,b.y+72,1,580,'#edf0ee')
  }
  if(rest.length){
    rect(12,base,width-24,height-base-1,'#e4e9e7')
    label((multi?'定义及其他对象':'模型对象')+'   '+rest.length,21,base+18,12,'#414d51',600)
  }
  const focus=hot?.n.id||active,f=at.get(focus),picked=adj.get(focus)||new Set()
  const highlight=f?.type!=='title'&&picked.size>0,ends=new Set()
  function curve({a,b,index},on){
   if(!vis((a.x+b.x)/2,(a.y+b.y)/2,Math.abs(a.x-b.x)/2,Math.abs(a.y-b.y)/2))return
   c.beginPath();c.moveTo(a.x,a.y)
   const direct=!!a.group&&a.group===b.group&&a.dx===b.dx&&a.dx!==0
   if(direct){
     const radius=Math.min(240,47+Math.abs(b.y-a.y)*.44+((index*7)%23))*a.dx
     c.bezierCurveTo(a.x+radius,a.y,b.x+radius,b.y,b.x,b.y)
   }else{
     const t=(b.x-a.x)*.42
     c.bezierCurveTo(a.x+t,a.y,b.x-t,b.y,b.x,b.y)
   }
   c.lineWidth=on?Math.max(.19,1.9/zoom):Math.max(.08,.87/zoom)
   c.strokeStyle=on?(Number.isInteger(activeEdge)&&index===activeEdge?'#a43617':'#db9905'):(highlight?'#7a899425':direct?'#a876248a':'#44698279')
   c.stroke()
   if(on)for(const v of [a,b]){ends.add(v.n.id);if(v.n.parent)ends.add(v.n.parent)}
  }
  for(const e of strands)if(!highlight||!picked.has(e.index))curve(e,false)
  if(highlight)for(const e of strands)if(picked.has(e.index))curve(e,true)
  for(const p of points){
   const {n,x,y,type,dx,dy}=p
   if(!vis(x,y,75,dy))continue
   const hl=focus===n.id||ends.has(n.id),fg=hl?'#9a6200':'#314248'
   if(type==='title')continue
   if(type==='free'){
     rect(x-2,y-4,dx*.68,7,hl?'#f3c642':'#65777e')
     if(zoom>=2.8)label(shortname(n),x-1,y+1.4,4,'#fff',600,'left',dx*.6)
   }else if(type==='port'){
     const r=Math.min(1.2,dy*.28)
     rect(x-r,y-r,r*2,r*2,hl?'#e49808':'#667982')
     if(zoom>7&&dy*zoom>14)label(shortname(n),x+dx*1.3,y+Math.min(1,4/zoom),Math.min(3,13/zoom),fg,550,dx>0?'left':'right',26)
   }else{
     const h=Math.max(.4,dy*.79)
     rect(x-2.6,y-h/2,5.2,h,hl?'#e2a416':type==='part'?'#46575c':'#c59a30')
     const gap=15/zoom
     if(hl||dy*zoom>=13||y>=(p.group[type+'last']||0)+gap){
       if(hl)rect(dx===1?x-60:x+5,y-Math.min(7,7/zoom),55,Math.min(14,14/zoom),'#fff0bd')
       const t=shortname(n)
       label(t.length>13&&zoom<1.7?t.slice(0,11)+'…':t,x-dx*7,y+Math.min(4,4/zoom),Math.min(11.8,12/zoom),fg,hl?700:500,dx>0?'right':'left',52)
       p.group[type+'last']=y
     }
   }
  }
  for(const b of groups){b.partlast=0;b.netlast=0}
  const z=document.getElementById('map-percent')
  if(z)z.textContent=Math.round(zoom/low*100)+'%'
  Object.assign(state,{zoom:zoom/low,cx:(sx/2-tx)/zoom,cy:(sy/2-ty)/zoom})
}
 function bound(){
   zoom=Math.max(low*.8,Math.min(zoom,44))
   tx=Math.min(sx-40,Math.max(tx,40-width*zoom));ty=Math.min(sy-40,Math.max(ty,40-height*zoom))
   redraw()
 }
 function resize(){
   if(!el.isConnected){dispose();return}
   const box=el.getBoundingClientRect()
   if(!box.width||!box.height)return
   sx=box.width;sy=box.height;px=Math.min(2,window.devicePixelRatio||1)
   canvas.width=Math.round(sx*px);canvas.height=Math.round(sy*px)
   low=Math.max(.01,Math.min((sx-10)/width,(sy-10)/height))
   zoom=(state.zoom||1)*low;tx=sx/2-(state.cx??width/2)*zoom;ty=sy/2-(state.cy??height/2)*zoom
   bound()
 }
 const watcher=new ResizeObserver(resize)
 watcher.observe(el);resize()
 function dispose(){stopped=true;watcher.disconnect();if(raf)cancelAnimationFrame(raf)}
 function scale(f,x=sx/2,y=sy/2){
   const next=Math.max(low*.8,Math.min(zoom*f,44))
   tx=x-(x-tx)*next/zoom;ty=y-(y-ty)*next/zoom;zoom=next;tip.hidden=true;bound()
 }
 function closest(e){
   const xx=(e.offsetX-tx)/zoom,yy=(e.offsetY-ty)/zoom
   let n=null,best=16/zoom
   for(const p of points){
     let dx=xx-p.x,dy=yy-p.y
     if(p.type==='title'&&Math.abs(dx)<170&&Math.abs(dy)<18)return p
     if((p.type==='net'||p.type==='part')&&Math.abs(dy)<p.dy/2&&dx*p.dx<=2&&dx*p.dx>=-62)return p
     if(p.type==='free'&&dx>=0&&dx<p.dx*.68&&Math.abs(dy)<6)return p
     const d=Math.hypot(dx,dy)
     if(d<best){n=p;best=d}
   }
   return n
 }
 canvas.onwheel=e=>{e.preventDefault();scale(Math.exp(-e.deltaY*.0019),e.offsetX,e.offsetY)}
 canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag={x:e.clientX,y:e.clientY,tx,ty};tip.hidden=true}
 canvas.onpointermove=e=>{
  if(drag){tx=drag.tx+e.clientX-drag.x;ty=drag.ty+e.clientY-drag.y;hot=null;bound();return}
  const hit=closest(e)
  if(hot!==hit){hot=hit;redraw()}
  canvas.style.cursor=hit?'pointer':'grab';tip.hidden=!hit
  if(hit){
    const n=hit.n
    tip.textContent=(n.kind==='port'&&by.has(n.parent)?shortname(by.get(n.parent))+' / ':'')+shortname(n)+'  ·  '+(adj.get(n.id)?.size||0)+' 条关系'
    tip.style.left=Math.max(4,Math.min(sx-tip.offsetWidth-8,e.offsetX+16))+'px'
    tip.style.top=Math.max(4,Math.min(sy-tip.offsetHeight-8,e.offsetY+14))+'px'
  }
 }
 canvas.onpointerup=e=>{
   if(drag&&Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<4){
    const pt=closest(e);if(pt)onPick(pt.n.id,false)
   }
   drag=null
 }
 canvas.onpointercancel=()=>{drag=null}
 canvas.onpointerleave=()=>{hot=null;tip.hidden=true;redraw()}
 canvas.ondblclick=e=>{const pt=closest(e);if(pt)onPick(pt.n.id,true)}
 canvas.onkeydown=e=>{if(e.key==='Enter'&&active)onPick(active,true);if(e.key==='+')scale(1.25);if(e.key==='-')scale(.8)}
 return {dispose,mark(id,edge){active=id;activeEdge=edge==null?null:Number(edge);redraw()},
   focus(id,group=false){
    const p=at.get(id);if(!p)return
    const b=p.group
    if(b&&(group||p.type==='title')){zoom=Math.max(low,Math.min(sx/(b.w+20),sy/(b.h+20)));tx=sx/2-(b.x+b.w/2)*zoom;ty=sy/2-(b.y+b.h/2)*zoom}
    else{zoom=b?Math.min(4,sx/368):Math.max(2,low*2);tx=sx/2-(b?b.x+b.w/2:p.x)*zoom;ty=sy/2-p.y*zoom}
    bound()
   },
   fit(){zoom=low;tx=(sx-width*zoom)/2;ty=(sy-height*zoom)/2;bound()},
   counts(){return {nodes:at.size,edges:strands.length,boards:groups.map(b=>[b.name,b.count])}},
   zoom:scale,download(){canvas.toBlob(blob=>{if(!blob)return;const a=document.createElement('a'),url=URL.createObjectURL(blob);a.href=url;a.download='工程全图.png';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)})}
 }
}

