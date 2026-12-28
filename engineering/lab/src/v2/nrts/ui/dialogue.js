import {drawVersion} from "./version_review.js";
import {drawNetworks} from "./net_chart.js";
import {drawMating,drawLayoutChoice,drawSegments} from "./segments.js";
import {drawPlacement} from "./placements.js";
import {drawHandbook} from "./handbook.js";
import {drawGrid} from "./grids.js";
import {TaskControl,retained} from "./task_control.js";
(() => {
 const get=id=>document.getElementById(id),input=get('message'),surface=get('canvas');
 const token=location.hash.slice(1)||sessionStorage.getItem('local-token');
 const random=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
 const reload=performance.getEntriesByType('navigation')[0]?.type==='reload';
 const sid=(reload&&sessionStorage.getItem('local-token')===token&&sessionStorage.getItem('dialog-id'))||random();
 if(token){
  sessionStorage.setItem('local-token',token);sessionStorage.setItem('dialog-id',sid);
  history.replaceState(null,'',location.pathname)
 }
 const dom=(tag,cls,text,parent)=>{
  const e=document.createElement(tag);if(cls)e.className=cls;
  if(text!=null)e.textContent=text;
  if(parent)parent.append(e);
  return e
 };
 const svg=(name,attrs)=>{
  const e=document.createElementNS('http://www.w3.org/2000/svg',name);
  for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));return e
 };
 const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
 let frame,serial=0,timer,writing=false,polling=false,visible,sceneKey='',resize;
 const guard=new TaskControl();
 function tile(v,action=false){
  const t=dom('div',(action?'task':'unit')+(v.focus?' active':''));
  t.dataset.kind=v.kind;t.dataset.tone=v.tone;
  t.title=[v.name,v.detail,v.tag].filter(Boolean).join(' · ');
  t.setAttribute('role','group');t.setAttribute('aria-label',t.title);
  const tag=dom('span','label',v.tag);
  if(v.tag&&!action)t.append(tag);
  t.append(dom('b','',v.name));
  if(v.detail||action)t.append(dom('small','',v.detail));
  if(action)t.append(tag);
  return t
 }
 function plan(nodes,links,w,h,route){
  const n=nodes.length, small=w<620, dense=n>8||h<305;
  const cols=route?Math.min(n,w<840?2:n===4&&w>990?4:3):
      Math.max(1,Math.min(n,small?2:w<860?3:5,Math.ceil(Math.sqrt(n*w/Math.max(h,250)*.68))));
  const rows=Math.ceil(n/cols);
  const cellH=clamp(h/rows,dense?90:114,rows===1?240:257);
  const cellW=Math.min(w/cols,cols===1?360:370);
  const width=route?clamp(cellW-(small?56:100),Math.min(cellW-12,106),224):
                       clamp(cellW*(n>2?.70:.73),Math.min(cellW-14,134),dense?202:236);
  const height=!route&&small?Math.min(cellH-12,128):
                    clamp(cellH*.57,dense?66:79,dense?87:107);
  const y0=Math.max(0,(h-cellH*rows)/2);
  const spots=nodes.map((_,i)=>{
   const r=Math.floor(i/cols),size=Math.min(cols,n-cols*r);
   const col=route&&r%2?cols-1-(i%cols):i%cols;
   return {x:w/2+(col-((route?cols:size)-1)/2)*cellW,y:y0+(r+.5)*cellH,r,c:col}
  });
  const byId=new Map(nodes.map((e,i)=>[e.id,i])),arcs=links.map(e=>[byId.get(e.a),byId.get(e.b)]);
  function cost(){
   let value=0;
   for(const [a,b] of arcs){
    const l=spots[a],r=spots[b],dx=Math.abs(l.x-r.x)/cellW,dy=Math.abs(l.y-r.y)/cellH;
    value+=dx*dx+dy*dy+(dx*dy>.1?.8:0)+(dx>1.2||dy>1?6:0)
   }
   const k=nodes.findIndex(n=>n.focus);
   if(k>=0)value+=.25*(Math.abs(spots[k].x-w/2)/cellW+Math.abs(spots[k].y-h/2)/cellH);
   return value
  }
  if(!route&&n<=22){
   let score=cost();
   for(let k=0;k<3;k++)for(let i=0;i<n-1;i++)for(let j=i+1;j<n;j++){
    [spots[i],spots[j]]=[spots[j],spots[i]];
    const s=cost();
    if(s<score-.001)score=s;else [spots[i],spots[j]]=[spots[j],spots[i]]
   }
  }
  return {coords:new Map(nodes.map((e,i)=>[e.id,spots[i]])),width,height,dense,cellH,cellW,totalH:Math.max(h,rows*cellH)}
 }
 function graph(scene){
  const w=surface.clientWidth,h=surface.clientHeight;
  if(!w||!h)return;
  const route=scene.kind==='route';
  const {coords,width,height,dense,cellH,cellW,totalH}=plan(scene.nodes,scene.links,w,h,route);
  const canvas=svg('svg',{class:'lines',width:w,height:totalH,viewBox:'0 0 '+w+' '+totalH});
  const defs=svg('defs',{}),marker=svg('marker',{id:'flowArrow',viewBox:'0 0 10 10',refX:9,refY:5,orient:'auto',markerWidth:7,markerHeight:7});
  marker.append(svg('path',{d:'M0 0 L10 5 L0 10Z',fill:'#e6b1d8'}));defs.append(marker);canvas.append(defs);
  const lanes=new Map(),labels=[];
  scene.links.forEach((e,i)=>{
   const a=coords.get(e.a),b=coords.get(e.b);if(!a||!b)return;
   const dx=b.x-a.x,dy=b.y-a.y,sgnX=Math.sign(dx)||1,sgnY=Math.sign(dy)||1;
   let pts;
   if(e.a===e.b){
    const x=a.x+width/2;
    pts=[[x,a.y-12],[x+9,a.y-12],[x+9,a.y+12],[x,a.y+12]]
   }else if(!dy&&Math.abs(dx)<cellW*1.3){
    pts=[[a.x+sgnX*width/2,a.y],[b.x-sgnX*width/2,b.y]]
   }else if(!dx&&Math.abs(dy)<cellH*1.3){
    pts=[[a.x,a.y+sgnY*height/2],[b.x,b.y-sgnY*height/2]]
   }else if(Math.abs(dy)>cellH*1.3){
    const mid=clamp(a.x+(a.x<w/2?-1:1)*cellW/2,4,w-4);
    const inY=b.y-sgnY*cellH/2;
    pts=[[a.x+Math.sign(mid-a.x)*width/2,a.y],[mid,a.y],[mid,inY],[b.x,inY],[b.x,b.y-sgnY*height/2]]
   }else{
    const lane=((i*3)%5-2)*Math.min(5,(cellH-height)/8);
    const route=dy?(a.y+b.y)/2+lane:clamp(a.y-cellH*.5+lane,4,totalH-4);
    const dir=Math.sign(route-a.y),back=Math.sign(route-b.y);
    const pad=clamp((i%3-1)*12,-width*.21,width*.21);
    pts=[[a.x+pad,a.y+dir*height/2],[a.x+pad,route],[b.x+pad,route],[b.x+pad,b.y+back*height/2]]
   }
   const key=[e.a,e.b].sort().join(':');
   const lane=lanes.get(key)||0;lanes.set(key,lane+1);
   if(lane&&pts.length===2){
    const shift=Math.ceil(lane/2)*(scene.stateMachine?28:13)*(lane%2?-1:1);
    pts=pts.map(([x,y])=>[x+(!dx?shift:0),y+(!dy?shift:0)])
   }
   const line=svg('polyline',{points:pts.map(p=>p.join(',')).join(' '),class:'line '+e.role});
   if(e.tone)line.setAttribute('data-tone',e.tone);
   if(e.directed)line.setAttribute('marker-end','url(#flowArrow)');
   if((route||scene.stateMachine)&&pts.length===2){
    const x=(pts[0][0]+pts[1][0])/2,y=(pts[0][1]+pts[1][1])/2;
    let label=e.label;
    if(!dy&&Math.abs(dx)-width<92)label=label.replace('器件内通路','内部').replace(' · ','·');
    const space=dy?126:Math.abs(dx)-width-(e.directed?24:4);
    const size=clamp(space/(label.length+.65),10,13);
    const pad=Math.min(space,size*(label.length+.3));
    if(pad>=26){
     const group=svg('g',{'data-tone':e.tone,class:'inline'});
     const x2=e.directed&&!dy?x-sgnX*7:x;
     group.append(svg('rect',{x:x2-pad/2,y:y-12,width:pad,height:24,fill:'#172125'}));
     const text=svg('text',{x:x2,y:y+4,'text-anchor':'middle','font-size':size});
     text.textContent=label;group.append(text);labels.push(group)
    }
   }
   const title=svg('title',{});title.textContent=e.label+(e.count>1?' × '+e.count:'');
   line.append(title);canvas.append(line)
  });
  canvas.append(...labels);surface.append(canvas);
  for(const v of scene.nodes){
   const t=tile(v),s=coords.get(v.id);
   if(dense||width<164)t.classList.add('dense');
   Object.assign(t.style,{width:width+'px',height:height+'px',left:s.x-width/2+'px',top:s.y-height/2+'px'});
   surface.append(t)
  }
 }
 function render(scene){
  surface.replaceChildren();surface.dataset.mode=scene.kind;
  get('title').textContent=scene.title;
  get('note').textContent=scene.note;
  if(scene.matingReview){
   drawMating(surface,scene,dom,false)
  }else if(scene.layoutChoice){
   drawLayoutChoice(surface,scene,dom)
  }else if(scene.versionReview){
   drawVersion(surface,scene,dom)
  }else if(scene.netChart){
   drawNetworks(surface,scene,dom)
  }else if(scene.segmentReview){
   get("note").textContent=scene.note;
   drawSegments(surface,scene,dom,false)
  }else if(scene.placementReview){
   get("note").textContent=[scene.placementReview.label,scene.note].join(" · ");
   drawPlacement(surface,scene,dom,false)
  }else if(scene.manualReview){
   const r=scene.manualReview;
   get("note").textContent=[r.summary,r.unresolved?"另有 "+r.unresolved+" 项待核":"实物适用性未知",scene.note].join(" · ");
   drawHandbook(surface,scene,dom,false)
  }else if(scene.renewal){
   const r=scene.renewal;
   get("note").textContent=[r.eligible?"建模预览 · 未写入":"不可写入",r.scope,scene.note].join(" · ");
   drawGrid(surface,scene,dom,false)
  }else if(scene.deltaReview){
   const r=scene.deltaReview;
   get("note").textContent=["换版预览 · 未写入",r.status,r.scope,scene.note].filter(Boolean).join(" · ");
   drawGrid(surface,scene,dom,false)
  }else if(scene.registerReview){
   const r=scene.registerReview;
   get("note").textContent=[r.tag,r.scope,scene.note].filter(Boolean).join(" · ");
   drawGrid(surface,scene,dom,false)
  }else if(scene.gridReview){
   const r=scene.gridReview;
   get('note').textContent=[r.name,scene.note,r.warning,r.hash&&('文件指纹 '+r.hash)].filter(Boolean).join(' · ');
   drawGrid(surface,scene,dom,false)
  }else if(scene.kind==='quote'){
   const q=dom('div','quote');q.append(dom('p','',scene.quote));surface.append(q)
  }else if(!scene.nodes.length){
   surface.append(dom('div','empty',scene.kind==='graph'?'这一层暂无可展示的关系':'暂无对应记录'))
  }else if(['graph','route'].includes(scene.kind)){
   graph(scene)
  }else{
   const list=dom('div',scene.kind);
   for(const e of scene.nodes){
    const t=tile(e,true);
    if(scene.kind==='steps')t.prepend(dom('span','number',String(e.id).split('-')[0].padStart(2,'0')));
    list.append(t)
   }
   surface.append(list)
  }
  surface.scrollTop=0
 }
 function show(data){
  visible=data;
  serial=data.serial;
  document.body.dataset.serial=String(data.serial);
  document.body.dataset.busy=String(data.busy);
  document.body.dataset.offer=String(data.pending);
  get('project').textContent=data.project;
  const engine=data.agent?.driver==='codex'?data.agent.model+' · 中':data.agent?'模拟测试':'本地规则';
  get('revision').textContent=engine+' · '+(data.readOnly?'只读':'草稿')+' · 修订 '+data.revision;
  get('badge').textContent=data.pending?'待你确认':data.busy?'正在调查':'';
  get('voice').hidden=!data.answer;
  get('reply').textContent=data.answer;
  const key=JSON.stringify(data.scene);
  if(key!==sceneKey){sceneKey=key;frame=data.scene;render(frame)}
  if(data.busy)timer=setTimeout(()=>call('poll'),470)
 }
 function measure(){
  input.style.height='auto';input.style.height=Math.min(128,input.scrollHeight)+'px'
 }
 async function call(action,text,interrupt=false){
  if(polling||writing)return;
  clearTimeout(timer);
  writing=action!=='poll';polling=!writing;
  const payload={op:'dialogue',session:sid,action};
  payload.small=innerWidth<780||innerHeight<670;
  if(action!=='open')payload.serial=serial;
  if(action==='say'){
   payload.text=text;
   document.body.dataset.busy='true';
   get('badge').textContent='正在核对';
   if(!interrupt){input.value='';measure()}
  }
  let received;
  try{
   const response=await fetch('/api',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(payload)});
   const data=await response.json();
   if(!response.ok)throw new Error(data.error||'dialogue');
   received=data;
   show(data)
  }catch(e){
   get('voice').hidden=false;
   get('reply').textContent='连接中断';
   get('badge').textContent='待重新连接';
   document.body.dataset.busy='false';document.body.dataset.disconnect='true'
  }finally{
   writing=polling=false;
   if(guard.action){
    const next=guard.release(received);
    if(next)call('say',next,true);
    else if(received)get('badge').textContent='操作已结束，请核对结果。'
   }
  }
 }
 input.addEventListener('input',measure);
 input.addEventListener('keydown',e=>{
  if(e.isComposing||e.keyCode===229||e.key!=='Enter'||e.shiftKey)return;
  e.preventDefault();
  if(e.repeat||!input.value.trim()||!serial)return;
  if(writing||polling){
   if(guard.request(input.value,visible)){
    input.value='';measure();
    get('badge').textContent='正在核对'+guard.action+'请求'
   }else get('badge').textContent=retained;
   return
  }
  call('say',input.value.trim())
 });
 document.addEventListener('keydown',e=>{
  if(!e.ctrlKey&&!e.altKey&&!e.metaKey&&e.key.length===1&&document.activeElement!==input)input.focus()
 });
 new ResizeObserver(()=>{
  cancelAnimationFrame(resize);
  if(['graph','route'].includes(frame?.kind))resize=requestAnimationFrame(()=>render(frame))
 }).observe(surface);
 input.focus();call('open')
})();
