const W=D.plot.bounds[2],H=D.plot.bounds[3],toY=y=>H-y,MM=.0254;
const moved=new Set(D.plan.operations.map(x=>x.primitive));
const slots=Object.values(D.plot.slots);
const pinBy=(ref,n)=>D.plot.pins.find(p=>p.ref===ref&&p.num===n);
const nearest=(p,a,b)=>{
 const x=b[0]-a[0],y=b[1]-a[1],t=A(((p[0]-a[0])*x+(p[1]-a[1])*y)/(x*x+y*y||1),0,1);
 return [a[0]+t*x,a[1]+t*y]
};
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
const lineSvg=(p,q,width,color,extra='')=>`<path d="M${p[0]} ${toY(p[1])}L${q[0]} ${toY(q[1])}" stroke="${color}" stroke-width="${width}" fill="none" stroke-linecap="round" ${extra}/>`;
const at=(x,y)=>`translate(${x} ${toY(y)})`;
function groundPath(){
 return D.art.ground.map(row=>{
   let p=[row[0],row[1]],path=`M${p[0]*10} ${toY(p[1]*10)}`;
   for(let i=2;i<row.length;){
     if(row[i]==='L'){i++;continue}
     if(row[i]==='ARC'){
       const angle=row[i+1],q=[row[i+2],row[i+3]],r=5*dist(p,q)/Math.sin(Math.abs(angle)*Math.PI/360);
       path+=`A${r} ${r} 0 ${Math.abs(angle)>180?1:0} ${angle>0?0:1} ${q[0]*10} ${toY(q[1]*10)}`;p=q;i+=4
     }else{
       p=[row[i],row[i+1]];path+=`L${p[0]*10} ${toY(p[1]*10)}`;i+=2
     }
   }
   return path+'Z'
 }).join('')
}
function padSvg(p,dim=false,highlight=false,label=false){
 const [x,y]=p.center;
 const [hw,hh,ht]=D.art.drill[p.id]||[p.hole,p.hole,'ROUND'];
 const pin=`${p.ref}.${p.num}`;
 const active=p.ref&&S.pin===pin;
 const color=active?'#F0B41A':highlight?'#DCAA2D':p.ref?'#DDC480':'#899793';
 const border=active?'#171A19':highlight?'#685112':p.ref?'#907838':'#5F6C69';
 const text=p.ref?`${partName(p.ref)} ${p.ref} · ${p.num} 脚　${p.net||'未分配网络'}`:'独立安装孔';
 const box=(w,h,fill,stroke,width)=>`<rect x="${-w/2}" y="${-h/2}" width="${w}" height="${h}" rx="${p.type==='RECT'?0:Math.min(w,h)/2}" fill="${fill}" stroke="${stroke}" stroke-width="${width}"/>`;
 return `<g transform="${at(x,y)}" data-hit="pad" data-key="${E(p.id)}" data-tip="${E(text)}" opacity="${dim?.38:1}">${active?box(p.w+19,p.h+19,'#cee5fb','#356DA2',4):''}${box(p.w,p.h,color,border,highlight?3:2)}
 ${p.hole?`<rect class="drill" data-shape="${ht}" x="${-hw/2}" y="${-hh/2}" width="${hw}" height="${hh}" rx="${Math.min(hw,hh)/2}" stroke="${border}" stroke-width="1.55" fill="#F8FAF8"/>`:''}
 ${label&&p.ref?`<text class="pinNumber" x="0" y="1" font-size="${Math.min(17,p.h*.65,p.w*.52)}" text-anchor="middle" dominant-baseline="middle">${E(p.num)}</text>`:''}</g>`
}
function boardArt(){
 const f=prior()?D.plot:D.routed,ls=S.layers,focus=S.net,ref=S.ref;
 const attached=new Set(ref?D.plot.pins.filter(p=>p.ref===ref&&p.net).map(p=>p.net):[]);
 const bright=n=>focus?n===focus:ref?attached.has(n):false;
 const filter=!!(ref||focus);
 let tracks='',halo='',outlines='',high='',pads='',ink='',marks='',via='',labels='',ground='',ids='';
 if(ls[15]&&S.phase!=='Source')ground=`<path d="${groundPath()}" fill="#98C995" opacity=".58" fill-rule="evenodd" pointer-events="none"/>`;
 const entries=Object.entries(f.traces).sort((a,b)=>[2,16,1].indexOf(a[1][3])-[2,16,1].indexOf(b[1][3]));
 for(const [id,[p,q,w,layer,net]] of entries){
   if(!ls[layer])continue;
   const hi=bright(net);
   if(S.traceOnly&&filter&&!hi)continue;
   const attrs=`data-hit="line" data-tip="${E((net?netName(net)+'  '+net:'无网走线')+'  ·  '+layerNames[layer]+'  ·  线宽 '+compact(w*MM,4)+' 毫米')}" data-key="${id}"`;
   const change=S.changes&&moved.has(id);
   const stroke=hi?'#008733':change?'#06794E':layerColor[layer];
   if(hi||change)halo+=lineSvg(p,q,w+(change?21:13)/Math.min(5,Math.sqrt(S.zoom)),change?'#F6CD46':'#B8D8F3','pointer-events="none"');
   const target=lineSvg(p,q,w,stroke,attrs+` opacity="${hi||change?1:filter?.17:layer===1?.77:.72}"`);
   if(hi||change)high+=target;else tracks+=target;
   if(change&&!prior()){
     const [oldA,oldB]=D.plot.traces[id];
     high+=lineSvg(oldA,oldB,Math.max(1.5,3/S.zoom),'#AD3F2F','stroke-dasharray="5 3" pointer-events="none"')
   }
 }
 if(ls.pads){
  for(const [x,y,w,h,n]of f.vias){
    if(S.traceOnly&&filter&&!bright(n))continue;
    via+=`<g transform="${at(x,y)}" data-hit="via" data-key="${E(n)}" data-tip="${E(n)} · 过孔　孔径 ${compact(h*MM)} 毫米" opacity="${filter&&!bright(n)?.4:1}"><circle r="${w/2}" fill="${bright(n)?'#0D9C68':'#89A69B'}" stroke="#497567" stroke-width="2"/><circle r="${h/2}" fill="#F4FAF7"/></g>`
  }
  for(const p of f.pins){
   const hot=(focus&&p.net===focus)||(ref&&p.ref===ref);
   if(S.traceOnly&&filter&&!hot)continue;
   pads+=padSvg(p,filter&&!hot,hot,S.zoom>3.2);
  }
 }
 if(ls.parts)for(const [k,[l,b,r,t]] of Object.entries(D.art.boxes)){
  const hot=k===ref,linked=focus&&source.networks[focus]?.some(s=>s.startsWith(k+'.'));
  const mid=(l+r)/2,h=(b+t)/2,w=r-l,len=t-b;
  const isMain=/^(U|J|F1$|Q)/.test(k);
  const visible=!S.traceOnly||!filter||hot||linked;
  if(!visible)continue;
  outlines+=`<rect data-hit="part" data-key="${k}" data-tip="${E(partName(k)+' '+k+'　'+source.parts[k].value)}" x="${l}" y="${toY(t)}" width="${w}" height="${len}" stroke="${hot?'#1F282A':linked?'#017047':'#6E8580'}" stroke-width="${hot?6:linked?4:2.8}" fill="${hot?'#F9DD79':linked?'#B2EED0':'#FFFFFF'}" fill-opacity="${hot?.42:linked?.23:.22}" opacity="${filter&&!hot&&!linked?.35:1}"/>`;
  if(hot||linked||isMain||S.zoom>1.9){
    const size=Math.min(56/S.zoom**.62,Math.min(w/(k.length*.66+.3),len*.52));
    if(size>9/S.zoom||hot){
     const y=toY(h);
     const tw=Math.max(k.length*size*.64+size*.28,23);
     const tx=mid-tw/2,ty=y-size*.59;
     labels+=`<g data-hit="part" data-key="${k}" data-tip="${E(partName(k)+' '+k+'　'+source.parts[k].value)}" opacity="${filter&&!hot&&!linked?.52:1}" class="partLabel"><rect x="${tx}" y="${ty}" width="${tw}" height="${size*1.18}" fill="${hot?'#24282B':linked?'#FFF2C6':'#F6FAF7'}" rx="3" opacity="${hot?1:.91}"/><text text-anchor="middle" dominant-baseline="central" x="${mid}" y="${y}" fill="${hot?'#F8CF52':'#233E3A'}" font-weight="650" font-size="${size}">${k}</text></g>`
    }
  }
 }
 if(ls.ink)ink=D.art.ink.map(v=>`<text x="${v.x}" y="${toY(v.y)}" font-size="${v.size}" fill="#384244" pointer-events="none">${E(v.text)}</text>`).join('');
 for(const [i,c]of D.cases.entries()){
   const s=f.slots[c.slot];
   const [x,y]=s.center;
   const radius=s.radius+c.requiredMm/MM;
   ids+=`<g transform="${at(x,y)}" data-hit="slot" data-key="${i}" data-tip="${i?'通道配置':'接口供电'} · 定位孔，点击放大"><circle r="${s.radius}" stroke="#222B2B" stroke-width="2.8" fill="#FFFFFF"/>${S.changes?`<circle r="${radius}" stroke="${prior()?'#B34634':'#407D65'}" stroke-width="2" stroke-dasharray="5 3" fill="none"/>`:''}</g>`
 }
 if(S.marks){
   const grouped=new Map();
   current().violations.forEach((v,i)=>{
    const {x,y}=v.position;if(!x&&!y)return;
    const key=`${Math.round(x/12)}-${Math.round(y/12)}`;
    if(!grouped.has(key))grouped.set(key,{v,i,rows:[i]});else grouped.get(key).rows.push(i)
   });
   for(const {v,i,rows} of grouped.values()){
     const {x,y}=v.position,rr=(rows.includes(S.issue)?33:21)/Math.min(S.zoom,12);
     const shade=v.errorType==='No Connection'?'#AD6516':'#B23F35';
     marks+=`<g transform="${at(x,y)}" data-hit="issue" data-key="${i}" data-tip="${E(violationLabel(v))} · ${rows.length} 项"><circle r="${rr}" fill="#FFFBFA" stroke="${shade}" stroke-width="${rr*.23}"/><text fill="${shade}" font-size="${rr*1.45}" font-weight="700" text-anchor="middle" dominant-baseline="central">${rows.length>1?rows.length:'!'}</text></g>`
   }
 }
 let ring='';
 if(S.changes&&S.zoom<2.7){
   const [l,b,r,t]=D.art.boxes.J9;
   ring=`<g pointer-events="none"><rect x="${l-52}" y="${toY(t)-30}" width="${r-l+75}" height="${t-b+60}" stroke="#423D27" fill="none" stroke-width="6"/><rect x="${l-51}" y="${toY(t)-30}" width="${r-l+73}" height="${t-b+60}" stroke="#F3C642" fill="none" stroke-width="18" stroke-dasharray="95 90"/></g>`;
 }
 return `<rect x="0" y="0" width="${W}" height="${H}" fill="#EDF4EF" stroke="#476356" stroke-width="6"/>${ground}${outlines}${halo}${tracks}${high}${via}${pads}${ink}${labels}${ids}${ring}${marks}`
}
function optionFor(i){
 const c=D.art.search[i],want=c.requiredMm+S.extra/1000;
 return c.options.filter(v=>v.clearanceMm>=want)
}
function translated(i,choice){
 const ts={};
 for(const key of choice.keys)ts[key]=JSON.parse(JSON.stringify(D.plot.traces[key]));
 const f={startX:[0,0],startY:[0,1],endX:[1,0],endY:[1,1]};
 for(const o of choice.changes){let [p,q]=f[o.field];ts[o.primitive][p][q]=o.after}
 return ts
}
function detailDrawing(i,entry,large=false,showOld=false){
 const c=D.cases[i],slot=D.plot.slots[c.slot],[x,y]=slot.center;
 const to=entry&&!showOld?translated(i,entry):D.plot.traces;
 const keys=entry?.keys||c.options[0].keys;
 const r=slot.radius,req=r+c.requiredMm/MM;
 let bg='',fg='',best=null,bestGap=Infinity;
 const box=[x-(i?48:66),toY(y)-(i?41:52),i?108:120,i?82:80];
 const area=[x-92,y-82,x+92,y+82];
 const near=p=>p[0]>=area[0]&&p[1]>=area[1]&&p[0]<=area[2]&&p[1]<=area[3];
 for(const [key,t]of Object.entries(D.plot.traces)){
  if(t[3]===1&&(near(t[0])||near(t[1]))&&!keys.includes(key))bg+=lineSvg(t[0],t[1],t[2],'#DAE6DE')
 }
 for(const p of D.plot.pins.filter(p=>near(p.center))){
   const [px,py]=p.center;
   bg+=`<rect x="${px-p.w/2}" y="${toY(py)-p.h/2}" width="${p.w}" height="${p.h}" fill="#E4D7AE" stroke="#B6A67B" stroke-width=".5" rx="${p.type==='RECT'?0:Math.min(p.w,p.h)/2}"/>`
 }
 for(const k of keys){
  const [a,b,w]=to[k];
  const focus=nearest(slot.center,a,b),d=dist(focus,slot.center)-w/2-r;
  if(d<bestGap){bestGap=d;best=[focus,w]}
  fg+=lineSvg(a,b,w,showOld||!entry?'#697E7A':'#278460')
 }
 if(!showOld&&entry){
   for(const k of keys){
     const [a,b,w]=D.plot.traces[k];
     fg+=lineSvg(a,b,w+.3,'#B14636','opacity=".18"')+lineSvg(a,b,1.1,'#B6412E','stroke-dasharray="3.2 1.7"')
   }
 }
 const [p,w]=best,dx=(p[0]-x)/dist(p,[x,y]),dy=(p[1]-y)/dist(p,[x,y]);
 const from=[x+r*dx,y+r*dy],end=[p[0]-w/2*dx,p[1]-w/2*dy];
 const arrow=`<g fill="#29332F">${lineSvg(from,end,large?.62:.9,'#29332F')}${[from,end].map(q=>`<circle cx="${q[0]}" cy="${toY(q[1])}" r="1.13"/>`).join('')}</g>`;
 const pass=bestGap*MM>=c.requiredMm;
 return `<svg viewBox="${box.join(' ')}" class="zoomDrawing" role="img" aria-label="${i?'通道配置':'接口供电'}线与定位孔几何局部图">${bg}
 <g transform="${at(x,y)}">
 <circle r="${req}" fill="${pass?'#F4DFA1':'#F8D5B9'}" fill-opacity=".52" stroke="${pass?'#B98612':'#BA6735'}" stroke-width=".7" stroke-dasharray="2.3 1.7"/>
 <circle r="${r}" fill="#FFFFFF" stroke="#31443D" stroke-width="1.25"/>
 <path d="M-5 0h10M0 -5v10" fill="none" stroke="#7A8783" stroke-width=".75"/>
 </g>${fg}${arrow}</svg>`
}
function miniRoutes(){
 return `<div class="insets"><div class="insetTitle"><b>定位孔间距</b><small>毫米</small></div>${D.cases.map((c,i)=>{
  const gap=D.metrics[S.phase].geometry[c.net];
  return `<button class="inset ${S.net===c.net?'active':''}" data-do="zone" data-val="${i}" title="定位到${i?'通道配置':'接口供电'}线"><span class="inLabel">${i?'通道配置线':'接口供电线'} ${ic('expand',15)}</span>
  ${detailDrawing(i,c.options[0],false,prior())}
  <span class="inVal"><b class="${gap.marginMm<0?'bad':'ok'}">${num(gap.gapMm,4)}</b><small>${gap.marginMm>=0?'+':''}${num(gap.marginMm,4)}</small></span></button>`
 }).join('')}<p>规则下限 ${num(D.cases[0].requiredMm,5)}</p>${btn('page','routes','比较避让方案','compare','goStudy')}</div>`
}
function renderBoard(){
 const no=current().count===0;
 $('canvas').innerHTML=`<div id="boardShell">${titleRow('板级检查',no?'试验副本 · 复开已核':'违规 '+current().count+' 项',phaseSwitcher())}
 <div class="boardBody"><div id="stage" class="${panMode?'panning':''}">
 <svg id="pcb" role="img" aria-label="四工位控制板，实际版图坐标与走线" preserveAspectRatio="xMidYMid meet">${boardArt()}</svg>
 <div class="boardFloat">${S.net||S.ref?btn('clear-focus','','清除选中','close','clearSelection'):''}
 ${S.net||S.ref?btn('toggle','traceOnly',S.traceOnly?'显示全部':'仅看相关','aim','clearSelection'):''}</div>
 <div class="zoomBar">${iconBtn('zoom','-1','minus','缩小')}<button data-do="fit">${Math.round(S.zoom*100)}%</button>${iconBtn('zoom','1','plus','放大')}</div>
 </div>${miniRoutes()}</div>
 <div class="legend"><span><i class="green"></i>${prior()?'当前走线':'副本走线'}</span>${S.changes?'<span><i class="old"></i>原始中心线</span><span><i class="amber"></i>定位孔净距范围</span>':''}${grow}<small>${Math.round(W*MM)} × ${Math.round(H*MM)} 毫米　·　四层板</small></div></div>`;
 setView();bindBoard()
}
function setView(){
 const svg=$('pcb');if(!svg)return;
 const width=(W+168)/S.zoom,height=(H+152)/S.zoom;
 const x=S.cx||W/2,y=S.cy||H/2;
 svg.setAttribute('viewBox',`${x-width/2} ${y-height/2} ${width} ${height}`);
 one('.zoomBar button:nth-child(2)').textContent=Math.round(S.zoom*100)+'%'
}
function fit(renderNow=true){S.cx=0;S.cy=0;S.zoom=1;if(renderNow)renderBoard()}
function zoom(factor,atPoint){
 const z=A(S.zoom*factor,.75,65),rate=S.zoom/z;
 const cx=S.cx||W/2,cy=S.cy||H/2;
 S.cx=atPoint?A(atPoint.x+(cx-atPoint.x)*rate,1,W):cx;
 S.cy=atPoint?A(atPoint.y+(cy-atPoint.y)*rate,1,H):cy;
 S.zoom=z;setView();
 clearTimeout(zoom.timer);zoom.timer=setTimeout(()=>{if($('pcb')&&!panDrag)$('pcb').innerHTML=boardArt()},125)
}
function focusXY(x,y,z){
 S.cx=A(x,1,W);S.cy=A(toY(y),1,H);S.zoom=z
}
function selectZone(i){
 remember();S.page='board';S.zone=i;S.why='';S.net=D.cases[i].net;S.ref='J9';S.pin='';S.issue=-1;
 S.changes=true;S.layers[1]=true;S.layers.pads=true;S.inspector={type:'slot',key:i};
 S.table='diff';S.detailFilter='lines';focusXY(...slots[i].center,13);render()
}
function svgPoint(svg,e){return new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse())}
let panDrag=null;
function bindBoard(){
 const svg=$('pcb');
 const hide=()=>$('tip').hidden=true;
 svg.addEventListener('wheel',e=>{e.preventDefault();hide();zoom(e.deltaY>0?.83:1.2,svgPoint(svg,e))},{passive:false});
 svg.addEventListener('pointerdown',e=>{
   if(e.button!==0&&e.button!==1)return;
   hide();const pt=svgPoint(svg,e);
   panDrag={x:e.clientX,y:e.clientY,id:e.pointerId,pt,hit:e.target.closest('[data-hit]'),moved:false,center:[S.cx||W/2,S.cy||H/2],scale:svg.getScreenCTM().a};
   svg.setPointerCapture(e.pointerId)
 });
 svg.addEventListener('pointerleave',hide);
 svg.addEventListener('pointermove',e=>{
  if(panDrag){
   const d=panDrag,x=e.clientX-d.x,y=e.clientY-d.y;
   if(Math.hypot(x,y)>3)d.moved=true;
   if(d.moved){svg.classList.add('dragging');S.cx=A(d.center[0]-x/d.scale,1,W);S.cy=A(d.center[1]-y/d.scale,1,H);setView()}
   return
  }
  const t=e.target.closest('[data-tip]');
  if(!t||panMode)return hide();
  $('tip').textContent=t.dataset.tip;$('tip').hidden=false;$('tip').style.left=Math.min(e.clientX+12,innerWidth-$('tip').offsetWidth-10)+'px';
  $('tip').style.top=Math.min(e.clientY+18,innerHeight-50)+'px'
 });
 svg.addEventListener('pointercancel',()=>{panDrag=null;hide()});
 svg.addEventListener('pointerup',e=>{
  const d=panDrag;panDrag=null;svg.classList.remove('dragging');hide();
  if(!d||d.moved||panMode||!d.hit)return;
  const {hit,key}=d.hit.dataset;
  if(hit==='part')pickPart(key,false);
  if(hit==='via')pickNet(key,false);
  if(hit==='pad')pickPad(key);
  if(hit==='line')pickTrace(key);
  if(hit==='slot')selectZone(+key);
  if(hit==='issue')pickIssue(+key)
 });
}
