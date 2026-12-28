'use strict';
// A source view has its own selection. A pad here is never a formal system port.
function initBoard(snapshot,api,$,dom,drawDesk,jumpModel,onLeave){
 const dlg=$('atlas'),canvas=$('boardMap'),ctx=canvas.getContext('2d'),panel=$('boardInfo'),
       query=$('boardSearch'),doc=$('boardDoc'),member=$('boardMember');
 let gen=0,data=null,all=false,parts=[],nets=[],byId=new Map(),selected=null,hover=null;
 let z=1,x=0,y=0,w=1,h=1,drag=null,frame=0;
 function schedule(){if(!frame)frame=requestAnimationFrame(()=>{frame=0;if(dlg.open)paint()})}
 function size(){
  const d=Math.min(2,devicePixelRatio||1);
  w=canvas.clientWidth;h=canvas.clientHeight;
  canvas.width=w*d;canvas.height=h*d;ctx.setTransform(d,0,0,d,0,0);schedule()
 }
 new ResizeObserver(size).observe(canvas);
 function fit(list=parts,cap=1.5){
  if(!list.length)return;
  let a=Infinity,b=Infinity,c=-Infinity,d=-Infinity;
  for(const p of list){a=Math.min(a,p.x);b=Math.min(b,p.y);c=Math.max(c,p.x);d=Math.max(d,p.y)}
  z=Math.min(cap,w/(c-a+240),h/(d-b+136));x=w/2-z*(a+c)/2;y=h/2-z*(b+d)/2;schedule()
 }
 function layout(){
  // Breadth-first ordering places neighbours on a serpentine grid; rail fan-out comes last.
  const pending=new Set(parts.slice().sort((a,b)=>b.edges.length-a.edges.length||a.id.localeCompare(b.id)));
  const order=[];
  while(pending.size){
   const start=pending.values().next().value,queue=[start];pending.delete(start);
   for(const p of queue){
    order.push(p);
    for(const net of [...p.edges].sort((a,b)=>a.ends.length-b.ends.length)){
     if(net.visited)continue;
     net.visited=true;
     for(const e of net.ends){const q=byId.get(e.part);if(pending.delete(q))queue.push(q)}
    }
   }
  }
  const cols=Math.max(1,Math.ceil(Math.sqrt(order.length*.8)));
  order.forEach((p,i)=>{const j=Math.floor(i/cols);p.x=208*(j%2?cols-1-i%cols:i%cols);p.y=j*105});
  for(const net of nets){
   const peers=net.ends.map(e=>byId.get(e.part));
   net.peers=peers;
   net.x=peers.reduce((a,p)=>a+p.x,0)/peers.length;
   net.y=peers.reduce((a,p)=>a+p.y,0)/peers.length;
   if(net.x%208===0&&net.y%105===0)net.y+=48
  }
 }
 const sockets=dom('div',null,'mapSockets'),locator=dom('span',null,'terminalFocus');
 sockets.setAttribute('aria-label','选中器件的版图端子');locator.setAttribute('role','status');
 locator.hidden=true;canvas.after(sockets);sockets.append(locator);
 let socketKey='',pinPage=0,activeEnd=null,parked=[];
 function pads(p){
  return p.edges.flatMap(net=>net.ends.filter(e=>e.part===p.id).map(end=>({net,end})))
    .sort((a,b)=>String(a.end.number).localeCompare(String(b.end.number),undefined,{numeric:true})||a.end.line-b.end.line)
 }
 function highlightTerminal(net,end){
  activeEnd=end;hover=net;
  const peers=new Set(net?.ends.map(e=>e.part));
  locator.hidden=!end;
  locator.textContent=end?'端子 '+end.number+'　·　焊盘行 '+end.line+'　/　'+net.name+'　·　'+
    peers.size+' 个器件，'+net.ends.length+' 个端点':'';
  for(const b of sockets.querySelectorAll('button'))b.classList.toggle('hot',!!end&&b.dataset.pad===end.pad);
  schedule()
 }
 function terminals(){
  const p=data&&!pair&&!isolated&&!marks&&selected&&!selected.ends&&parts.includes(selected)?selected:null;
  const key=p?[gen,p.id,pinPage,x,y,z,w,h].join('/'):'';
  if(socketKey===key)return;
  socketKey=key;
  sockets.replaceChildren(locator);locator.hidden=true;
  if(activeEnd){activeEnd=null;hover=null}
  if(!p||z<.68)return;
  for(const [i,{net,end}] of pads(p).slice(pinPage*16,pinPage*16+16).entries()){
   const b=dom('button','', 'terminalDot'),top=i<8;
   const title=p.ref+'　端子 '+end.number+'　'+net.name+'　焊盘行 '+end.line;
   b.setAttribute('aria-label',title);b.title=title;b.dataset.pad=end.pad;b.dataset.net=net.id;
   b.style.left=x+(p.x+(i%8-3.5)*20)*z+'px';
   b.style.top=y+(p.y+(top?-32:32))*z+'px';
   b.onmouseenter=b.onfocus=()=>highlightTerminal(net,end);
   b.onmouseleave=b.onblur=()=>{if(activeEnd===end)highlightTerminal(null,null)};
   b.onclick=()=>pick(net,true);
   sockets.append(b)
  }
 }
 function looseParts(){
  if(!parked.length)return;
  const box=dom('details',null,'unrouted'),list=dom('div');
  box.append(dom('summary','未画线器件 · '+parked.length+' 个'),list);panel.append(box);
  const present=new Set(data.nets.flatMap(n=>n.ends.map(e=>e.part)));
  function page(start){
   list.replaceChildren(dom('p','同样保留在设计中，暂时缺少可见的已核验多器件网络。'));
   if(start)action(list,'上一组',()=>page(start-20));
   for(const p of parked.slice(start,start+20)){
    const b=action(list,p.ref+'　'+(p.label.model||'型号待查')+'　'+(p.label.value||''),()=>focusTarget(p));
    b.append(dom('small',(present.has(p.id)?'受连接器筛选影响':'无可核验的多器件网络')+' · 原件第 '+p.line+' 行'))
   }
   if(start+20<parked.length)action(list,'下一组',()=>page(start+20))
  }
  box.ontoggle=()=>{if(box.open&&!list.childElementCount)page(0)}
 }
 function build(){
  pinPage=0;activeEnd=null;socketKey='reset';
  clearMarks();pair=isolated=selected=hover=null;query.value='';
  byId=new Map(data.components.map(c=>[c.id,{...c,edges:new Set()}]));
  nets=[];
  for(const n of data.nets){
   const ends=n.ends.filter(e=>all||!byId.get(e.part).label.connector);
   if(new Set(ends.map(e=>e.part)).size<2)continue;
   const net={...n,ends,hidden:n.ends.length-ends.length};
   nets.push(net);
   for(const e of ends)byId.get(e.part).edges.add(net)
  }
  parts=[...byId.values()].filter(p=>p.edges.size);
  parked=[...byId.values()].filter(p=>!p.edges.size&&(all||!p.label.connector));
  for(const p of parts)p.edges=[...p.edges];
  layout();size();fit();
  $('connectors').textContent=all?'隐藏连接器':'显示连接器';
  $('connectors').setAttribute('aria-pressed',String(all));
  counts();
  $('boardStatus').textContent='来源只读 · '+(data.parent?'所属板卡 '+data.parent:'父板未确认')+
    '　/　'+data.orphanPads+' 个焊盘缺归属　/　滚轮缩放 · 拖动平移 · 单击查看 · 双击放大 · Esc 返回';
  info()
 }
 // A single-net view draws one row for every pad, including repeated pads on a device.
 let isolated=null;
 function isolate(net){
  if(isolated){pick(net,true);return}
  const terminals=net.ends.map((end,i)=>({end,part:byId.get(end.part),x:i%2?194:-194,y:Math.floor(i/2)*96}));
  isolated={net,terminals};hover=null;query.value='';
  $('boardStats').textContent='单网 · '+net.name+'　'+terminals.length+' 个可见端点';
  const last=terminals[terminals.length-1].y;
  z=Math.min(1.5,w/750,h/(last+170));x=w/2;y=h/2-last*z/2;info();schedule()
 }
 function drawBus(){
  const {net,terminals}=isolated;
  const last=terminals[terminals.length-1].y;
  ctx.save();ctx.translate(x,y);ctx.scale(z,z);ctx.strokeStyle='#ffd574';ctx.lineWidth=2/z;
  ctx.beginPath();ctx.moveTo(0,-24);ctx.lineTo(0,last+24);ctx.stroke();
  ctx.textAlign='center';ctx.textBaseline='middle';
  ctx.fillStyle='#ffdb82';ctx.font='bold 16px Consolas';ctx.fillText(net.name,0,-64,680);
  for(const row of terminals){
   const {part:p,end:e}=row,side=Math.sign(row.x);
   ctx.beginPath();ctx.moveTo(0,row.y);ctx.lineTo(side*62,row.y);ctx.stroke();
   ctx.fillStyle='#ffc962';ctx.fillRect(side*62-4,row.y-4,8,8);
   ctx.fillStyle=hover===p?'#35534f':'#1e3036';ctx.fillRect(row.x-128,row.y-35,256,70);
   ctx.fillStyle='#8adad0';ctx.font='bold 14px Segoe UI';ctx.fillText(p.ref+'　·　焊盘 '+e.number,row.x,row.y-19,238);
   ctx.fillStyle='#fff';ctx.font='15px Consolas';ctx.fillText(p.label.model||'型号待查',row.x,row.y,236);
   ctx.fillStyle='#b0c6cc';ctx.font='12px Microsoft YaHei';ctx.fillText((p.label.value||p.label.category||'')+'　原件第 '+e.line+' 行',row.x,row.y+20,235)
  }
  ctx.restore()
 }
 function restoreOverview(){
  if(!isolated)return;
  isolated=null;
  counts()
 }
 let pair=null,marks=null;
 const dock=dom('section',null,'pendingDock');
 dock.setAttribute('aria-label','未入图的待查器件');
 function clearMarks(){
  marks=null;dock.remove();dock.replaceChildren()
 }
 function compareMarks(group){
  const visible=new Map(parts.map(p=>[p.id,p]));
  const marked=new Set(group.rows.map(r=>visible.get(r.component)).filter(Boolean));
  clearMarks();
  marks={group,marked};
  selected=hover=pair=isolated=null;
  panel.replaceChildren(dom('small','待查标注 · 未证明连接'),dom('h2',group.label,'netLabel'),
   dom('p','本页 '+group.rows.length+' 项 · 图中定位 '+marked.size+' 个器件'),
   dom('p','金框仅标识待查器件。未将这些焊盘画为同网，已有网络显示为背景。'));
  for(const row of group.rows){
   const p=visible.get(row.component),item=byId.get(row.component);
   const label=(row.designator||'器件待查')+' · 端子 '+(row.terminal||'未标注')+' · 第 '+row.line+' 行';
   const locate=()=>{if(p)fit([p]);else if(item)inspectSource(row.component)};
   const b=action(panel,label,locate);
   if(!p&&item){
    if(!dock.childElementCount){
     dock.append(dom('strong','未入图 · 仅核对器件和端子'));
     canvas.parentElement.append(dock)
    }
    const reason=!data.nets.some(n=>n.ends.some(e=>e.part===item.id))?'无已核验的多器件网络':
     item.label.connector?'已隐藏连接器':'连接器筛选';
    const card=action(dock,'',locate);
    card.dataset.issue=row.id;
    card.append(dom('strong',item.ref+'　'+(item.label.model||'型号待查')),
     dom('span','端子 '+(row.terminal||'未标注')+' · 第 '+row.line+' 行'),
     dom('small',[item.label.value,reason,'查记录'].filter(Boolean).join(' · ')))
   }
   b.dataset.issue=row.id;
   b.disabled=!item;
   b.append(dom('small',[(item?.label.model||'型号待查'),item?.label.value,
    p?'定位器件':item?'当前图未显示，查记录':'归属待查'].filter(Boolean).join(' · ')));
   if(p){
    b.onmouseenter=b.onfocus=()=>{hover=p;schedule()};
    b.onmouseleave=b.onblur=()=>{hover=null;schedule()}
   }
  }
  size();
  if(marked.size){action(panel,'适配对照器件',()=>fit([...marked]));fit([...marked])}
  action(panel,'返回普通版图',()=>{pick(null);fit()});
  panel.parentElement.scrollTop=0;schedule()
 }
 // Compare by shared net identity. Never join on part label or network name.
 function common(a,b){
  const other=new Set(b.edges);
  return a.edges.filter(n=>other.has(n)).sort((m,n)=>
   m.ends.length+m.hidden-n.ends.length-n.hidden||m.name.localeCompare(n.name,undefined,{numeric:true}))
 }
 function choosePeer(a){
  const area=dom('section'),field=dom('input'),results=dom('div');
  field.type='search';field.placeholder='输入对端位号或型号';
  field.setAttribute('aria-label','查找对端器件');
  const choices=parts.filter(p=>p!==a).map(p=>({p,count:common(a,p).length}));
  function list(){
   const q=field.value.trim().toLowerCase(),exact=p=>p.ref.toLowerCase()===q;
   const hits=choices.filter(({p,count})=>q?[p.ref,p.label.model,p.label.value].join(' ').toLowerCase().includes(q):count);
   hits.sort((x,y)=>Number(exact(y.p))-Number(exact(x.p))||y.count-x.count||x.p.ref.localeCompare(y.p.ref));
   results.replaceChildren(dom('small',q?hits.length+' 个结果':'有共同网络的可见器件'));
   for(const {p,count} of hits.slice(0,60)){
    action(results,p.ref+' · '+(p.label.model||'型号待查')+' · 行 '+p.line+' · '+count+' 网',()=>compare(a,p))
   }
   if(hits.length>60)results.append(dom('p','仅列前 60 项，请缩小范围'))
  }
  action(area,'返回 '+a.ref,()=>info());
  area.append(dom('h2','与 '+a.ref+' 对照'),field,results);
  panel.replaceChildren(area);panel.parentElement.scrollTop=0;
  field.oninput=list;list();field.focus()
 }
 function compare(a,b){
  selected=a;hover=null;isolated=null;query.value='';
  const rows=common(a,b).map(n=>({
   n,left:n.ends.filter(e=>e.part===a.id),right:n.ends.filter(e=>e.part===b.id)
  }));
  pair={a,b,rows};
  $('boardStats').textContent=a.ref+'  /  '+b.ref+'　'+rows.length+' 条共同可见网络';
  z=Math.min(1.6,w/778,h/(Math.max(rows.length,1)*46+154));
  x=w/2;y=(h-(Math.max(rows.length,1)*46-94)*z)/2;
  pairInfo();schedule()
 }
 function pairInfo(){
  const {a,b,rows}=pair;
  panel.replaceChildren();panel.parentElement.scrollTop=0;
  action(panel,'返回 '+a.ref,()=>{if(parts.includes(a))pick(a,true);else{pick(null);inspectSource(a.id)}});
  if(parts.includes(a))action(panel,'换一个对端',()=>{pick(a,true);choosePeer(a)});
  panel.append(dom('h2',a.ref+'  /  '+b.ref),dom('p',rows.length+' 条共同可见网络 · 只按原生网络标识对照'),
    dom('p','未入图的网络不参与比较。未检出不能证明断开。可在全景查看 '+(data.reasons.incomplete||0)+' 条待核验网络。'));
  const labels=ends=>ends.map(e=>e.number).join('、');
  for(const {n,left,right} of rows){
   const btn=action(panel,n.name+'　'+a.ref+' / '+labels(left)+'　'+b.ref+' / '+labels(right)+'　·　共 '+(n.ends.length+n.hidden)+' 端',
    ()=>pick(n,true));
   btn.onmouseenter=btn.onfocus=()=>{hover=n;schedule()};
   btn.onmouseleave=btn.onblur=()=>{hover=null;schedule()}
  }
 }
 function drawPair(){
  const {a,b,rows}=pair;
  ctx.save();ctx.translate(x,y);ctx.scale(z,z);ctx.textAlign='center';ctx.textBaseline='middle';
  for(const [p,side] of [[a,-1],[b,1]]){
   ctx.fillStyle='#1d3439';ctx.fillRect(side*248-125,-118,250,85);
   ctx.fillStyle='#81e5db';ctx.font='bold 20px Segoe UI';ctx.fillText(p.ref,side*248,-96,235);
   ctx.fillStyle='#eef4f5';ctx.font='15px Consolas';ctx.fillText(p.label.model||'型号待查',side*248,-72,235);
   ctx.fillStyle='#a7bbc2';ctx.font='13px Microsoft YaHei';ctx.fillText('原件第 '+p.line+' 行',side*248,-49)
  }
  if(!rows.length){ctx.fillStyle='#ffda88';ctx.fillText('当前范围未检出共同网络，不能判定断开',0,0)}
  rows.forEach(({n,left,right},i)=>{
   const row=i*46,hot=n===hover,extra=n.ends.length+n.hidden-left.length-right.length;
   ctx.fillStyle=hot?'#403623':'#17252d';ctx.fillRect(-373,row-20,746,40);
   ctx.fillStyle=hot?'#ffcf72':'#4dbcb6';ctx.fillRect(-248,row-1,496,2);
   ctx.fillStyle=hot?'#594421':'#26383f';ctx.fillRect(-137,row-19,274,38);
   ctx.fillStyle='#eef4f5';ctx.font='bold 16px Consolas';ctx.fillText(n.name,0,row-(extra?7:0),266);
   if(extra){ctx.fillStyle='#ffc568';ctx.font='12px Microsoft YaHei';ctx.fillText('另有 '+extra+' 个端点',0,row+10)}
   for(const [ends,side] of [[left,-1],[right,1]]){
    const t=ends.length>2?ends.length+' 个焊盘':ends.map(e=>e.number).join('、');
    ctx.fillStyle=hot?'#ffcf72':'#8cf4e4';ctx.fillRect(side*248-5,row-5,10,10);
    ctx.font='bold 16px Consolas';ctx.fillText(t,side*311,row,104)
   }
  });
  ctx.restore()
 }
 function counts(){
  $('boardStats').textContent=parts.length+' 器件　'+nets.length+' 网络　'+nets.reduce((n,e)=>n+e.ends.length,0)+' 端点'+(parked.length?'　另 '+parked.length+' 未画线':'');
 }
 function paint(){
  terminals();
  ctx.clearRect(0,0,w,h);if(!data)return;
  if(pair){drawPair();return}
  if(!nets.length){
   ctx.save();ctx.textAlign='center';ctx.fillStyle='#e1f4f1';ctx.font='bold 18px Microsoft YaHei';
   ctx.fillText(data.nets.length?'隐藏连接器后没有可见网络':'没有可核验的多器件网络',w/2,h/2-15,w-32);
   ctx.fillStyle='#88d9cd';ctx.font='14px Microsoft YaHei';
   ctx.fillText(data.nets.length?'点「显示连接器」查看 '+data.nets.length+' 条板内网络':'请在右栏查看未画出的网络及原因',w/2,h/2+19,w-32);
   ctx.restore();return
  }
  if(isolated){drawBus();return}
  const focus=marks?(marks.marked.has(hover)?hover:null):hover||selected;
  const lit=new Set(marks?[]:focus?.ends?[focus]:focus?.edges||[]),active=new Set();
  for(const n of lit)for(const p of n.peers)active.add(p);
  ctx.save();ctx.translate(x,y);ctx.scale(z,z);
  function line(n,hot){
   ctx.strokeStyle=hot?'#ffcc68':(marks||focus)?'#273239':n.ends.length===2?'#427f86':'#726049';
   ctx.lineWidth=(hot?2:0.8)/z;ctx.beginPath();
   for(const p of n.peers){ctx.moveTo(p.x,p.y);ctx.lineTo(n.x,n.y)}
   ctx.stroke();
   if(hot||z>.35){ctx.fillStyle=ctx.strokeStyle;ctx.fillRect(n.x-3/z,n.y-3/z,6/z,6/z)}
  }
  for(const n of nets)if(!lit.has(n))line(n,false);
  for(const n of lit)line(n,true);
  ctx.textAlign='center';ctx.textBaseline='middle';
  for(const p of parts){
   if((p.x+90)*z+x<0||(p.x-90)*z+x>w||(p.y+36)*z+y<0||(p.y-36)*z+y>h)continue;
   const hot=active.has(p),main=p===focus||marks?.marked.has(p);
   ctx.globalAlpha=marks?(main?1:.18):(focus&&!hot ? .27 : 1);
   ctx.fillStyle=main?'#594421':hot?'#294449':p.edges.length>12?'#284246':'#192930';
   ctx.fillRect(p.x-85,p.y-32,170,64);
   ctx.strokeStyle=main?'#ffd576':hot?'#7ce1d8':p.edges.length>12?'#70cec4':'#51656d';
   ctx.lineWidth=(main||hot?1.7:.8)/z;ctx.strokeRect(p.x-85,p.y-32,170,64);
   if(z>.55){
    ctx.fillStyle='#8adad0';ctx.font='bold 14px Segoe UI';ctx.fillText(p.ref+'   '+(p.label.value||''),p.x,p.y-17,160);
    ctx.fillStyle='#f4f6f4';ctx.font='14px Consolas';ctx.fillText(p.label.model||'型号待查',p.x,p.y+1,162);
    ctx.fillStyle='#adc2c8';ctx.font='12px Microsoft YaHei';ctx.fillText(p.label.category||p.edges.length+' 网',p.x,p.y+19,160)
   }else if(z>.22||hot||main||p.edges.length>12){
    ctx.fillStyle='#e1f4f1';ctx.font=(Math.min(41,12/z))+'px Segoe UI';ctx.fillText(p.ref,p.x,p.y,155)
   }
  }
  ctx.restore();
  if(focus){
   const text=focus.ends?focus.name+'  ·  '+focus.ends.length+' 个端点':focus.ref+'   '+(focus.label.model||'')+'   '+focus.edges.length+' 网';
   ctx.fillStyle='#11191ef5';ctx.fillRect(12,h-43,Math.min(440,w-24),32);ctx.fillStyle='#ffda88';ctx.font='14px Segoe UI';ctx.fillText(text,22,h-26,w-52)
  }
 }
 function pick(p,center=false){
  clearMarks();
  if(pair){pair=null;counts();if(!p)fit();else center=true}
  if(isolated){restoreOverview();if(!p)fit();else center=true}
  pinPage=0;activeEnd=null;socketKey='reset';selected=p;hover=null;query.value='';panel.replaceChildren();info();panel.parentElement.scrollTop=0;
  if(center||p&&!p.ends&&z<.68)fit(p.ends?p.peers:[p]);schedule()
 }
 function button(label,entity){
  const b=dom('button',label);
  b.onclick=()=>pick(entity,true);
  b.onmouseenter=b.onfocus=()=>{hover=entity;schedule()};
  b.onmouseleave=b.onblur=()=>{hover=null;schedule()};panel.append(b)
 }
 function action(host,label,run){
  const b=dom('button',label);b.onclick=run;host.append(b);return b
 }
 function evidenceButton(p){
  action(panel,'原始记录与调查',()=>inspectSource(p.id))
 }
 async function inspectSource(id){
  const current=gen,box=dom('section'),s=data;
  panel.replaceChildren();panel.parentElement.scrollTop=0;
  if(marks)action(panel,'返回标注对照',()=>compareMarks(marks.group));
  else action(panel,selected?'返回选区':'返回全景',()=>info());
  panel.append(box);box.textContent='正在核对原始记录…';
  const active=()=>current===gen&&dlg.open&&box.isConnected&&snapshot().revision===s.revision;
  try{
   const design={doc:s.source,sha:s.sha256,member:s.member};
   const r=await api('board_record',{base:s.revision,design,id});
   if(!active()||r.revision!==s.revision)return;
   const t=r.target;
   box.replaceChildren(dom('small',t.type==='Net'?'板内网络':'设计器件'),dom('h2',t.path),
    dom('p',t.file+' · '+r.locator.member+' · 原件第 '+t.line+' 行'));
   if(!selected){
    box.append(dom('p','未画入当前可见网络，仍可核对原始记录。'));
    if(!all&&s.nets.some(n=>n.id===id||n.ends.some(e=>e.part===id))){
     action(box,'显示连接器并定位',()=>{
      all=true;build();
      const p=parts.find(e=>e.id===id)||nets.find(e=>e.id===id);
      if(p)pick(p,true)
     }).className='isolate'
    }
    const skipped=s.excluded.find(e=>e.id===id);
    if(skipped?.issues){
     const reasons={owner:'器件缺失',mapping:'引脚映射缺失',number:'引脚编号不符'};
     const pending=dom('details');
     pending.append(dom('summary',skipped.issues.length+' 个端点待核验'));
     for(const i of skipped.issues)pending.append(dom('p',reasons[i.reason]+' · 第 '+i.line+' 行'));
     box.append(pending)
    }
   }
   box.append(dom('p',r.total+' 条直接事实 · 实物适用性未知'));
   if(r.model){
    action(box,'返回模型对象',async()=>{
     try{
      const head=await api('revision');
      if(!active())return;
      if(head.revision!==s.revision)throw Error('修订已变化，请重新定位');
      dlg.close();await jumpModel(r.model.id)
     }catch(e){if(active())box.append(dom('p',e.message,'danger'))}
    });
    box.append(dom('p',r.model.path))
   }else box.append(dom('p','未绑定模型 · 仅查看原生资料'));
   action(box,'发起调查',()=>{
    box.replaceChildren();action(box,'返回原始记录',()=>inspectSource(id));
    drawDesk(box,t);box.querySelector('textarea').focus()
   }).className='isolate';
   const raw=dom('details');
   raw.append(dom('summary','查看原生记录和定位'),dom('pre',JSON.stringify({
    record:r.record,locator:r.locator,display:r.display,snapshot:design
   },null,2)));
   box.append(raw);
   if(r.total){
    const facts=dom('details');
    facts.append(dom('summary',r.truncated?'查看前 '+r.facts.length+' 条直接事实':'查看直接事实'));
    for(const f of r.facts)facts.append(dom('p',f.predicate),dom('pre',JSON.stringify(f,null,2)));
    box.append(facts)
   }
  }catch(e){if(active())box.textContent='无法核对 · '+e.message}
 }
 function focusTarget(ref){
  if(ref.peer){
   const pair=[ref.id,ref.peer].map(id=>data.components.find(p=>p.id===id));
   if(pair.some(p=>!p)||ref.id===ref.peer)throw Error('同板对照对象不可用');
   if(!all&&pair.some(p=>p.label.connector)){all=true;build()}
   const [a,b]=pair.map(p=>byId.get(p.id));
   if(a.edges instanceof Set)a.edges=[...a.edges];
   if(b.edges instanceof Set)b.edges=[...b.edges];
   clearMarks();return compare(a,b)
  }
  const p=parts.find(p=>p.id===ref.id)||nets.find(n=>n.id===ref.id);
  pick(p||null,!!p);return inspectSource(ref.id)
 }
 function info(){
  panel.replaceChildren();const p=selected;
  if(!data)return;
  const text=(tag,t)=>panel.append(dom(tag,t));
  const q=query.value.trim().toLowerCase();
  if(q){
   const hits=[...parts,...nets].filter(e=>(e.ends?e.name:[e.ref,e.label.model,e.label.value,e.label.category].join(' ')).toLowerCase().includes(q));
   const rank=e=>(e.ref||e.name).toLowerCase()===q?0:1;
   hits.sort((a,b)=>rank(a)-rank(b));text('small',hits.length+' 项 · 当前可见范围');
   const present=new Set([...parts,...nets].map(e=>e.id));
   const others=[...data.components,...data.excluded,...data.nets].filter(e=>!present.has(e.id)&&
    [e.ref||e.name,e.label?.model,e.label?.value,e.label?.category].join(' ').toLowerCase().includes(q));
   if(others.length)text('small',others.length+' 项 · 未入图或被筛选');
   const rows=hits.concat(others).sort((a,b)=>rank(a)-rank(b));
   for(const e of rows.slice(0,80)){
    if(present.has(e.id))button(e.ends?'网络　'+e.name:e.ref+'　'+(e.label.model||'型号待查')+'　'+(e.label.value||'')+' · 行 '+e.line,e);
    else action(panel,'未入图 · '+(e.ref||e.name)+' · 第 '+e.line+' 行'+(e.label?.model?' · '+e.label.model:''),()=>focusTarget(e))
   }
   if(rows.length>80)text('p','显示前 80 项，请缩小检索范围。');
   return
  }
  if(!p){
   text('small','原始设计　/　'+data.source);text('h2',data.name);
   if(!nets.length&&data.nets.length){
    text('p','连接器筛选隐藏了全部 '+data.nets.length+' 条可核验多器件网络。');
    action(panel,'显示连接器并查看全景',()=>{all=true;build()}).className='isolate'
   }
   text('p','显示同一版图内归属与引脚映射均可核验的多器件网络。点器件后，悬停青色端子可单独追踪网络。');
   text('p','青色为双端网络，褐色为多端网络。连线不表示传输方向或装配状态。');
   const r=data.reasons;
   text('p','原件 '+data.components.length+' 个器件，'+data.pads+' 个焊盘。隐藏 '+(data.nets.length-nets.length)+' 条连接器相关网络。');
   text('p','未画出 '+(r.incomplete||0)+' 条待核验、'+(r.single||0)+' 条单器件、'+(r.empty||0)+' 条无归网记录的网络。');
   const detail=dom('details');detail.append(dom('summary','查看待核验网络'));
   for(const e of data.excluded)if(e.issues){
    const reason={owner:'器件缺失',mapping:'引脚映射缺失',number:'引脚编号不符'};
    action(detail,e.name+'　'+e.issues.map(i=>reason[i.reason]+' · 第 '+i.line+' 行').join('、'),()=>focusTarget(e))
   }
   panel.append(detail);looseParts();text('small','连接最多的器件');
   for(const e of [...parts].sort((a,b)=>b.edges.length-a.edges.length).slice(0,10))button(e.ref+'　'+(e.label.model||'')+'　'+e.edges.length+' 网',e)
  }else if(p.ends){
   text('small','板内同网　/　原件第 '+p.line+' 行');text('h2',p.name);evidenceButton(p);
   text('p',p.ends.length+' 个可见端点 · 隐藏 '+p.hidden+' 个连接器端点');
   const bus=dom('button',isolated?'返回全景并保留选网':'只看这一网');
   bus.className='isolate';bus.onclick=()=>isolate(p);panel.append(bus);
   for(const e of p.ends){
    const part=byId.get(e.part);button(part.ref+' · '+e.number+'　'+(part.label.model||'')+'　焊盘行 '+e.line,part)
   }
  }else{
   text('small',p.ref+'　/　'+(p.label.category||'器件'));text('h2',p.label.model||'型号待查');evidenceButton(p);
   text('p',(p.label.value||'')+'　'+p.edges.length+' 个网络 · 原件第 '+p.line+' 行');
   action(panel,'查两器件同网',()=>choosePeer(p)).className='isolate';
   if(p.label.line)text('p','型号关联行 '+p.label.linkLine+' · 库记录行 '+p.label.line);
   const ends=pads(p),pages=Math.ceil(ends.length/16),nav=dom('section',null,'terminalNav');
   function go(i){pinPage=i;fit([p]);update()}
   const prev=action(nav,'上一组',()=>go(pinPage-1)),spot=action(nav,'',()=>go(pinPage)),
    next=action(nav,'下一组',()=>go(pinPage+1));
   function update(){
    prev.hidden=next.hidden=pages<2;prev.disabled=!pinPage;next.disabled=pinPage+1>=pages;
    spot.textContent='放大端子 '+(pinPage*16+1)+'–'+Math.min(ends.length,pinPage*16+16)+' / '+ends.length
   }
   update();panel.append(nav);
   text('small','焊盘编号　/　网络　/　原始行');
   for(const n of p.edges)for(const e of n.ends)if(e.part===p.id)button(e.number+'　'+n.name+'　·　'+e.line,n)
  }
  text('small','资料　'+data.archive);text('p',data.sha256)
 }
 function hit(e){
  const a=(e.offsetX-x)/z,b=(e.offsetY-y)/z;
  if(pair){
   if(b>=-118&&b<=-33&&Math.abs(Math.abs(a)-248)<=125)return a<0?pair.a:pair.b;
   const i=Math.round(b/46);
   return Math.abs(a)<=373&&Math.abs(i*46-b)<=20?pair.rows[i]?.n||null:null
  }
  if(isolated)return isolated.terminals.find(t=>Math.abs(t.x-a)<128&&Math.abs(t.y-b)<35)?.part||null;
  for(const p of parts)if(Math.abs(p.x-a)<86&&Math.abs(p.y-b)<33)return p;
  let best=6/z,target=null;
  for(const n of nets)for(const p of n.peers){
   const dx=n.x-p.x,dy=n.y-p.y,t=Math.max(0,Math.min(1,((a-p.x)*dx+(b-p.y)*dy)/(dx*dx+dy*dy||1)));
   const d=Math.hypot(a-p.x-t*dx,b-p.y-t*dy);
   if(d<best){best=d;target=n}
  }
  return target
 }
 canvas.onwheel=e=>{
  e.preventDefault();const old=z;z=Math.max(.02,Math.min(4,z*(e.deltaY<0?1.22:1/1.22)));
  x=e.offsetX-(e.offsetX-x)*z/old;y=e.offsetY-(e.offsetY-y)*z/old;schedule()
 };
 canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag={a:e.clientX,b:e.clientY,x,y};hover=null};
 canvas.onpointermove=e=>{
  if(drag){x=drag.x+e.clientX-drag.a;y=drag.y+e.clientY-drag.b}
  else hover=hit(e);schedule()
 };
 canvas.onpointerup=e=>{if(drag&&Math.hypot(e.clientX-drag.a,e.clientY-drag.b)<4)pick(hit(e));drag=null;schedule()};
 canvas.onpointercancel=()=>{drag=null};
 canvas.onpointerleave=()=>{hover=null;schedule()};
 canvas.ondblclick=e=>{const p=hit(e);if(p)pick(p,true)};
 query.oninput=()=>{clearMarks();schedule();if(pair){pair=null;selected=hover=null;counts();fit()}info()};
 $('allBoard').onclick=()=>{pick(null);fit()};
 $('connectors').onclick=()=>{
  if(data){
   const comparison=marks?.group;all=!all;build();
   if(comparison)compareMarks(comparison)
  }
 };
 $('leaveBoard').onclick=()=>dlg.close();
 dlg.onclose=()=>{if(dlg.open)return;onLeave();gen++;data=null;parts=[];nets=[];byId.clear();clearMarks();pair=isolated=selected=hover=drag=null};
 async function fetchView(list,ref,memberId=null,comparison=null){
  clearMarks();
  const current=++gen,s=snapshot(),params={base:s.revision,...s.boardSources[doc.selectedIndex]};
  data=null;parts=[];nets=[];pair=isolated=selected=hover=null;panel.replaceChildren();query.value='';schedule();
  $('boardStats').textContent='正在核对版图…';$('boardStatus').textContent='';
  try{
   if(list){
    member.replaceChildren();
    const r=await api('board_list',params);
    if(current!==gen||!dlg.open)return;
    member.replaceChildren(...r.members.map(m=>new Option(m.name+' · 行 '+m.line,m.id)));
    if(ref||memberId){
     member.value=ref?ref.design.member:memberId;
     if(!member.value)throw Error('引用版图不可用')
    }
   }
   if(!member.value){$('boardStats').textContent='此资料未包含可浏览版图';return}
   const r=await api('board_view',{...params,member:member.value});
   if(current!==gen||!dlg.open||snapshot().revision!==r.revision)return;
   data=r;build();
   if(comparison&&r.member===comparison.member&&r.sha256===params.sha&&r.source===params.doc)
    compareMarks(comparison);
   if(ref)await focusTarget(ref)
  }catch(e){if(current===gen)$('boardStats').textContent='无法载入 · '+e.message}
 }
 doc.onchange=()=>fetchView(true);member.onchange=()=>fetchView(false);
 async function open(ref,source=null){
  if(ref&&dlg.open&&data&&data.source===ref.design.doc&&data.sha256===ref.design.sha&&data.member===ref.design.member)
   return focusTarget(ref);
  const list=snapshot().boardSources;
  const target=ref?ref.design:source;
  const idx=target?list.findIndex(d=>d.doc===target.doc&&d.sha===target.sha):0;
  if(idx<0)throw Error('所引资料已换版或不再可用');
  const library=snapshot().library;
  const names=new Map((library?.inbox?library.sources:[]).map(d=>[d.doc,d.name]));
  all=false;doc.replaceChildren(...list.map(d=>new Option(library?.boundNames?.[d.doc]||names.get(d.doc)||d.doc,d.sha)));doc.selectedIndex=idx;
  if(!dlg.open)dlg.showModal();
  await fetchView(true,ref,source?.member,source?.comparison)
 }
 $('openBoard').onclick=()=>open();
 return {open}
}
