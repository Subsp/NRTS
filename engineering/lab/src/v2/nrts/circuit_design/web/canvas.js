function canvas(){
 const board=tab==='board',g=x.geometry,t=x.info;
 const toggle=(a,l,c='')=>`<button class="tool" aria-pressed="true" data-layer="${a}">${c?`<i style="--sw:${c}"></i>`:''}${l}</button>`;
 const layers=board?toggle('layer1','顶层','#16836a')+toggle('layer2','底层','#487eb6')+toggle('cases','封装')+toggle('numbers','位号'):`<button data-act="clear" class="tool">${ic('net')}显示全部网络</button>`;
 const leg=board?'<span><i class="land" style="--sw:#d2a13b"></i>焊盘</span><span><i class="land" style="--sw:#5f817e;border-radius:50%"></i>过孔</span><span><i style="--sw:#ca5708"></i>选中网络</span>':'<span><i style="--sw:#097665"></i>信号</span><span><i style="--sw:#ab551d"></i>供电</span><span><i style="--sw:#587688"></i>地</span><span>同名网络相连</span>';
 const metrics=board?[['物理布通',g.connected+' / '+g.totalNets,'网'],['总线长',x.board.routing.length.toFixed(1),'毫米'],['线段',g.tracks],['过孔',g.vias],['最小间距',fmt(g.minimum.gap?.mm),'毫米']]:
 [['器件',t.parts,'个'],['已接引脚',t.connectedPins],['明确留空',t.ports-t.connectedPins],['网络',t.networks],['原生差异',x.native?.summary.mismatches??'—','脚']];
 return `<div class="toolRow"><div class="tools">${layers}</div><div class="tools">
 <button class="tool" data-act="minus" aria-label="缩小">${ic('minus')}</button><button class="tool mono" data-act="fit" title="恢复全图" id="magnification">100%</button><button class="tool" data-act="plus" aria-label="放大">${ic('plus')}</button><button data-act="fit" class="tool" aria-label="适应画布">${ic('fit')}</button>
 </div></div><div class="surface">${board?x.boardSvg:x.sheetSvg}<div class="probe"></div></div>
 <div class="legend">${leg}<span class="mono">滚轮缩放 · 拖动平移 · 点击追踪</span></div>${band(metrics)}`;
}
function setupCanvas(){
 const host=$('.surface'),svg=$('svg',host),tip=$('.probe',host);
 const v=svg.viewBox.baseVal,initial=[v.x,v.y,v.width,v.height];
 let [bx,by,bw,bh]=initial, drag=null;
 function repaint(){
  svg.setAttribute('viewBox',[bx,by,bw,bh].join(' '));
  $('#magnification').textContent=Math.round(initial[2]/bw*100)+'%';
 }
 zoom=(factor,cx=bx+bw/2,cy=by+bh/2)=>{
  if(factor===0){[bx,by,bw,bh]=initial;repaint();return}
  const k=Math.max(.7,Math.min(initial[2]/bw*factor,36)),newW=initial[2]/k;
  bx=cx-(cx-bx)*newW/bw;by=cy-(cy-by)*newW/bw;bw=newW;bh=initial[3]/k;repaint()
 };
 function point(e){return new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse())}
 const peek=e=>e.target.closest('[data-net],[data-ref]')?.dataset;
 host.addEventListener('wheel',e=>{e.preventDefault();const p=point(e);zoom(e.deltaY>0?.83:1.205,p.x,p.y);tip.style.display='none'},{passive:false});
 host.onpointerdown=e=>{
  if(e.button!==0)return;
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,bx,by,o:peek(e),moved:false,s:svg.getScreenCTM().a};host.setPointerCapture(e.pointerId);tip.style.display='none'
 };
 host.onpointermove=e=>{
  if(drag&&drag.id===e.pointerId){
   let dx=e.clientX-drag.x,dy=e.clientY-drag.y;
   if(drag.moved||Math.hypot(dx,dy)>4){drag.moved=true;bx=drag.bx-dx/drag.s;by=drag.by-dy/drag.s;repaint();host.classList.add('grab')}
   return
  }
  const a=peek(e);if(!a){tip.style.display='none';return}
  tip.textContent=[a.pin||a.ref,a.net??(a.ref?part(a.ref)?.value:null)].filter(Boolean).join('  ·  ');
  const r=host.getBoundingClientRect();tip.style.display='block';tip.style.left=Math.max(0,Math.min(r.width-tip.offsetWidth,e.clientX-r.left+13))+'px';tip.style.top=Math.max(0,e.clientY-r.top-36)+'px'
 };
 host.onpointerleave=()=>tip.style.display='none';
 host.onpointerup=e=>{
  if(!drag||drag.id!==e.pointerId)return;
  const {moved,o}=drag;drag=null;host.classList.remove('grab');
  if(!moved)select(o?(o.net?{net:o.net,pin:o.pin}:{ref:o.ref,pin:o.pin}):null)
 };
 host.onpointercancel=()=>{drag=null;host.classList.remove('grab')};
 highlight()
}
const part=r=>x.design.parts.find(p=>p.ref===r);
const pinName=id=>{const [r,j]=id.split('.');return x.parts[r].names[+j-1]};
function highlight(){
 const s=$('.surface');if(!s)return;
 const focus=sel?.ref?part(sel.ref):null;
 const use=new Set(sel?.net?[sel.net]:(focus?.pins.filter(Boolean)||[]));
 const refs=new Set(sel?.net?x.nets[sel.net].map(k=>k.split('.')[0]):focus?[focus.ref]:[]);
 $$('[data-net],[data-ref]',s).forEach(g=>{
  const a=g.dataset,picked=use.has(a.net),linked=refs.has(a.ref);
  g.classList.toggle('chosen',picked);g.classList.toggle('isPart',!!focus&&linked);
  g.classList.toggle('quiet',!!sel&&!(picked||linked))
 })
}
function select(obj){sel=obj;query='';highlight();inspect();if(innerWidth<=760&&sel)$('.inspect').scrollIntoView({block:'start'})}
function terminals(){
 const list=sel.net?x.nets[sel.net]:part(sel.ref).pins.map((v,i)=>sel.ref+'.'+(i+1));
 const rows=list.map(id=>{
  const [r,j]=id.split('.'),n=part(r).pins[+j-1],label=sel.net?part(r).value:n;
  return `<tr ${sel.pin===id?'class="active"':''}><td><button data-component="${r}" class="link mono">${E(id)}</button></td><td class="mono">${E(pinName(id))}</td><td>${!sel.net&&n?`<button class="link" data-network="${E(n)}">${E(n)}</button>`:E(label||'留空')}</td><td><button aria-label="定位 ${id} 模型语句" class="link" data-terminal="${id}" title="定位模型语句">${ic('model')}</button></td></tr>`
 }).join('');
 const t=sel.net?null:part(sel.ref),sub=t?t.name+' · '+t.value+' · '+x.parts[t.ref].footprint:list.length+' 个引脚 · '+new Set(list.map(p=>p.split('.')[0])).size+' 个器件';
 const pt=t?x.board?.placed?.[t.ref]:null;
 return `<div class="probeCard"><div class="row between"><h2>${E(sel.net||sel.ref)}</h2>${btn('clear','取消选择','close','link')}</div><p>${E(sub)}</p></div>`+
 box('逐脚追踪',tabular(['引脚','名称',sel.net?'标称值':'网络','模型'],rows)+(pt?kv('坐标 / 角度',pt[0]+'，'+pt[1]+' 毫米 / '+pt[2]+'°'):'')+
 `<div class="row wrap" style="margin-top:12px">${['board','sheet'].map(k=>k!==tab&&(k!=='board'||x.boardSvg)?`<button data-go="${key}/${k}" class="link">${ic(k)}定位到${tabs[k]}</button>`:'').join('')}</div>`)
}
function filterNets(){
 const node=$('.netlist');if(!node)return;
 const q=query.toUpperCase().trim();
 const nets=Object.entries(x.nets).filter(([n,pins])=>n.toUpperCase().includes(q)||pins.some(p=>p.startsWith(q)));
 const parts=x.design.parts.filter(p=>q&&(p.ref.includes(q)||p.kind.toUpperCase().includes(q)||p.name.includes(q)||p.value.toUpperCase().includes(q)));
 node.innerHTML=parts.map(p=>`<button class="netRow ${sel?.ref===p.ref?'on':''}" data-component="${p.ref}">${ic('part')}<span class="mono">${p.ref}</span><span class="grow ellipsis">${E(p.value)}</span></button>`).join('')+
 nets.map(([n,p])=>`<button class="netRow ${sel?.net===n?'on':''}" data-network="${E(n)}">${ic('net')}<span class="mono grow ellipsis">${E(n)}</span><span class="num">${p.length}</span><small>脚</small></button>`).join('')||'<p class="dim mini">没有匹配的网络或位号</p>'
}
function netBox(){
 return box('器件与网络',`<input class="quick" id="findNet" value="${E(query)}" aria-label="搜索网络或位号" placeholder="搜索网络、位号或型号"><div class="netlist"></div>`)
}
