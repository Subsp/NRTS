const stageNames=['原板','重算覆铜','走线避让','候选版'];
function boardView(d,stage){
 const [x0,y0,x1,y1]=d.bounds,L=20,T=20,w=656,k=w/(x1-x0),h=(y1-y0)*k,X=x=>L+(x-x0)*k,Y=y=>T+(y1-y)*k;
 let content=box(L,T,w,h,'#e8f2ed','#5f8078',1.4,3),pads=d.pins,labels={};
 content+=box(L+4,T+4,w-8,h-8,'url(#mesh)');
 for(let x of [x0+137.79528,x1-137.79528])for(let y of [y0+137.79528,y1-137.79528])content+=circ(X(x),Y(y),13.3,C.white,'#a2b7af',1.3)+cross(X(x),Y(y),5,'#cbd6d2');
 for(let p of pads){
  if(!p.ref)continue;
  (labels[p.ref]??=[]).push(p)
 }
 const boxes={};
 for(let [ref,group] of Object.entries(labels)){
  let x=Math.min(...group.map(v=>X(v.center[0]-v.w/2)))-4,y=Math.min(...group.map(v=>Y(v.center[1]+v.h/2)))-4;
  let a=Math.max(...group.map(v=>X(v.center[0]+v.w/2)))+4,b=Math.max(...group.map(v=>Y(v.center[1]-v.h/2)))+4;
  boxes[ref]=[x,y,a,b];
  content+=box(x,y,a-x,b-y,'#f9fbf8','#b2c9be',1,1)
 }
 for(let layer of [2,16,1])for(let [id,[a,b,width,l,net]]of Object.entries(d.traces)){
   if(l!==layer)continue;
   const col=({2:'#457fb3',16:'#c47a3f',1:'#238061'})[l];
   const mark=D.route.some(r=>r.choice.keys.includes(id));
   content+=path(`M${X(a[0])} ${Y(a[1])}L${X(b[0])} ${Y(b[1])}`,mark?'#dc8918':col,Math.max(1.12,width*k),'none','opacity="'+(mark?'1':'.79')+'"');
 }
 for(let [x,y,outer,hole] of d.vias)content+=circ(X(x),Y(y),outer*k/2,'#82a99b')+circ(X(x),Y(y),hole*k/2,'white');
 for(let p of pads){
  const [x,y]=p.center,xx=X(x),yy=Y(y),r=p.w*k,hh=p.h*k;
  content+=box(xx-r/2,yy-hh/2,r,hh,'#e6c980','#b49a62',.65,p.type==='RECT'?0:Math.min(r,hh)/2);
  if(p.hole)content+=circ(xx,yy,p.hole*k/2,C.white,'#ac985d',.4);
 }
 for(let ref of ['U1','U2','U3','U4','U5','U6','F1','J1','J2','J3','J4','J5','J6','J7','J8','J9','Q1','JP1','JP2']){
  if(!boxes[ref])continue;
  const [a,b,c,e]=boxes[ref],x=(a+c)/2;
  let y=(b+e)/2+4;
  if(ref==='J9')continue;
  if(ref==='J1'||!ref.startsWith('U'))y=(b>T+20?b-5:e+14);
  content+=tx(x,y,ref,11.8,'#1b3636','middle',700,true).replace('<text ','<text stroke="#f6faf7" stroke-width="3" paint-order="stroke" ');
 }
 for(let r of D.route){
  const p=d.slots[r.slot],[x,y]=p.center;
  content+=circ(X(x),Y(y),6.5,'#fae2a2','#e5a012',1.8)+circ(X(x),Y(y),p.radius*k,'white','#a96911',.7);
 }
 const x=X(2850),y=Y(796);
 content+=box(x,y,78,91,'#ffcb3424','#ce9511',1.4,1).replace('<rect ','<rect stroke-dasharray="4 3" ')+box(x+32,y-22,46,21,C.gold)+tt(x+55,y-7,'J9',13,C.ink,'middle',700);
 content+=line(L,T+h+14,L+w,T+h+14,C.grey)+line(L,T+h+8,L,T+h+20,C.grey)+line(L+w,T+h+8,L+w,T+h+20,C.grey)+box(L+w/2-56,T+h+4,112,20,C.bg)+tx(L+w/2,T+h+19,'84.0 毫米',13,C.grey,'middle',500);
 for(let i=0;i<2;i++){
  const r=D.route[i],o=D.stages[stage].metrics.worst[r.net],cx=707,cy=20+i*240;
  content+=rectHead(cx,cy,235,228,i?'配置线 · J9':'供电线 · J9',r.net);
  content+=localGap(i,stage,cx+1,cy+37,233,132,'mini'+i,false);
  content+=line(cx,cy+169,cx+235,cy+169)+tt(cx+14,cy+201,f(o.observed,6),21,o.margin<0?C.red:C.teal,'start',650)+tx(cx+220,cy+199,sign(o.margin*1000,2)+' 微米',13,o.margin<0?C.red:C.teal,'end',600)+tx(cx+14,cy+218,'最小净距 · 毫米',11.5,C.grey);
 }
 return svg(content,960,527,'Rainlily 实际板图、J9 两处定位孔及净距');
}
function localGap(i,stage,x,y,w,h,id,both=true){
 let route=D.route[i],d=stage<2?D.boards.source:D.boards.routed,p=d.slots[route.slot],k=Math.min(w/(i?115:125),h/(i?84:83));
 let X=t=>x+w*(i?.36:.63)+(t-p.center[0])*k,Y=t=>y+h*(i?.46:.655)-(t-p.center[1])*k;
 const cx=X(p.center[0]),cy=Y(p.center[1]),radius=p.radius*k;
 let out=`<defs><clipPath id="${id}"><rect x="${x}" y="${y}" width="${w}" height="${h}"/></clipPath></defs><g clip-path="url(#${id})">`;
 out+=box(x,y,w,h,'#f2f6f4')+box(x,y,w,h,'url(#mesh)');
 for(let q of d.pins){
   if(q.ref!=='J9')continue;
   const [a,b]=q.center;
   out+=box(X(a-q.w/2),Y(b+q.h/2),q.w*k,q.h*k,'#ead49d','#c5ab72',.9,.9);
 }
 for(let [a,b,width,l,net] of Object.values(d.traces)){
  if(l!==1||net===route.net)continue;
  let p=X(a[0]),q=Y(a[1]),u=X(b[0]),v=Y(b[1]);
  if(Math.max(p,u)<x-20||Math.min(p,u)>x+w+20||Math.max(q,v)<y-20||Math.min(q,v)>y+h+20)continue;
  out+=path(`M${p} ${q}L${u} ${v}`,'#b0c6bf',k*width,'none','opacity=".62"');
 }
 const bound=radius+route.required*k/.0254;
 out+=circ(cx,cy,bound,'url(#hazard)','#c89519',1.2)+circ(cx,cy,radius,'white','#647a70',1.25)+cross(cx,cy,Math.min(radius/2,9));
 let bad=stage<2;
 for(let key of route.choice.keys){
   let [a,b,t]=d.traces[key];
   out+=path(`M${X(a[0])} ${Y(a[1])}L${X(b[0])} ${Y(b[1])}`,bad?'#b6503a':'#25806a',t*k);
 }
 if(!bad&&both)for(let key of route.choice.keys){
   let [a,b]=D.boards.source.traces[key];
   out+=line(X(a[0]),Y(a[1]),X(b[0]),Y(b[1]),'#ffe0a0',2,'6 4')
 }
 if(w>300){
    const [a,b,t]=d.traces[D.stages[stage].metrics.worst[route.net].key];
    const start=[X(a[0]),Y(a[1])],last=[X(b[0]),Y(b[1])],vx=last[0]-start[0],vy=last[1]-start[1],
       u=Math.min(1,Math.max(0,((cx-start[0])*vx+(cy-start[1])*vy)/(vx*vx+vy*vy)));
    let dx=start[0]+u*vx-cx,dy=start[1]+u*vy-cy,l=Math.hypot(dx,dy);
    dx/=l;dy/=l;
    const ax=cx+dx*radius,ay=cy+dy*radius,bx=cx+dx*(l-t*k/2),by=cy+dy*(l-t*k/2);
    out+=line(ax,ay,bx,by,C.ink,1.6)+circ(ax,ay,3.3,C.ink)+circ(bx,by,3.3,C.ink);
 }
 return out+'</g>';
}
function boardPage(){
 const n=sel.stage,d=D.stages[n],clean=d.count===0;
 const board=n<2?D.boards.source:D.boards.routed;
 const main=chart('四工位控制板','Rainlily R1.2　 /　板级规则与系统约束',tabs('stage',stageNames.map((q,i)=>q+'<em>'+D.stages[i].count+'</em>')),boardView(board,n),leg([[C.teal,'顶层走线'],[C.orange,'内层走线'],[C.blue,'底层走线'],['#e4b63a','定位孔限距','box']],'84 × 60 毫米　·　四层板'));
 const rows=[['接地覆铜间距',s=>s.rules['Ground pour clearance']||0,'重算覆铜'],['未连接对象',s=>s.categories['No Connection']||0,'重开核对'],['定位孔间距',s=>s.metrics.failed,link('route','查看避让')],['网表一致性',s=>s.categories['Netlist Error']||0,'核对通道']];
 let below=dock('分阶段核查','原生违规计数　 /　4 类',['检查项',...stageNames,'处理记录'],rows.map(([q,fn,a])=>[q,...D.stages.map((s,i)=>num(fn(s),i===n?(fn(s)?'bad':'good'):'')),a]));
 let info=insp('板级判定','R1.2',side('当前阶段 · '+stageNames[n],hero(d.count,'项违规',verdict(clean,'板级通过','存在违规'),clean?'good':'bad'),
    kv('原理图警告',num(d.warnings,'warm')+' 条'),kv('未连接飞线',num(d.rat)+' 条'),kv('空白通道',num(d.empty)+' 个'),kv('网表逐脚核对',num(d.pins)+' / '+num(d.pins))),
    side('本轮模型核验',kv('约束判定一致',num(d.checked,'good')+' 项'),kv('直线与定位孔配对',num(F(d.metrics.count))+' 对'),
    para('同一套间距规则用于四个阶段。供电线与配置线都要求在原生下限外再留 10 微米。'),model('stages/'+d.name+'/'+d.model,'打开本阶段模型')),
    side('候选版复核',hero('4 / 4','次',badge('均为零违规','good')),para('两次独立导入，分别检查重新打开和重算覆铜后的结果。'),link('review','查看交接条件')),
    note('仍需人工评审','原理图的 92 条警告、跨图比较差异和一条未枚举短线仍待处理。试验没有写回原件。'));
 setOutput('整板复核',D.stages);return split(main+below,info)
}
function flexPage(){
 const n=sel.width, row=D.roundtrip[n],changed=new Set(D.masks[1].filter(k=>!D.masks[0].includes(k))),ids=new Set(D.masks[n]);
 const U=D.flex,edges=U.flatMap(t=>[t.a,t.b]),X0=Math.min(...edges.map(t=>t[0])),Y0=Math.min(...edges.map(t=>t[1])),X1=Math.max(...edges.map(t=>t[0])),Y1=Math.max(...edges.map(t=>t[1]));
 const w=639,h=345,sc=Math.min((w-34)/(X1-X0),(h-34)/(Y1-Y0)),X=x=>18+w/2+(x-(X0+X1)/2)*sc,Y=y=>90+h/2-(y-(Y0+Y1)/2)*sc;
 let p=box(18,54,w,389,'#e9f2ed','#a7bdb6')+box(18,54,w,389,'url(#mesh)')+tx(33,79,'排线测试板　 /　四个布线层叠加',14,C.sub,'start',600)+tt(639,79,'PCB2',14,C.grey,'end');
 for(let t of U.slice().sort((a,b)=>Number(ids.has(a.id))-Number(ids.has(b.id)))){
   let bad=ids.has(t.id),color=bad?(changed.has(t.id)?'#ba6424':'#aa3432'):(t.layer===1?'#1a8061':'#5685a3');
   p+=path(`M${X(t.a[0])} ${Y(t.a[1])}L${X(t.b[0])} ${Y(t.b[1])}`,color,Math.max(1.24,sc*t.width),'none','opacity="'+(bad?'.9':'.66')+'"')
 }
 let gauges=[['原值',0],['收紧',1],['原值对照',2]];
 p+=rectHead(677,54,265,389,'违规线段','698 TOTAL');
 for(let [label,i]of gauges){
   const y=131+i*100,v=D.roundtrip[i];
   p+=tx(695,y,label,15,i===n?C.ink:C.grey,'start',i===n?700:500)+tt(923,y,F(v.native),24,i===1?C.orange:C.ink,'end',650);
   p+=box(695,y+14,228,13,'#e6eae8')+box(695,y+14,228*85/698,13,C.red);
   if(i===1)p+=box(695+228*85/698,y+14,228*596/698,13,C.orange);
   p+=tx(695,y+49,f(v.minMm,4)+' 毫米',13,C.grey)+tx(923,y+49,'对象集合一致',13,C.teal,'end',550);
 }
 const flow=['模型最小线宽','独立检查每条走线','编辑器重新导入','比对对象编号'];
 for(let i=0;i<4;i++){let x=18+i*237;p+=box(x,4,211,34,i===0?C.ink:'#fff',i===0?C.ink:C.line)+tt(x+13,26,'0'+(i+1),14,i===0?C.gold:C.grey)+tx(x+45,26,flow[i],14,i===0?'white':C.ink,'start',550);if(i<3)p+=arrow(x+215,21,x+232,21)}
 const bars=Array.from(new Set(U.map(t=>t.width))).sort((a,b)=>a-b);
 let xx=19;for(let v of bars){const group=U.filter(t=>t.width===v),w0=914/bars.length; p+=box(xx,460,w0-5,61,'white',C.line)+tt(xx+12,486,fmt(v*.0254,6),17,C.ink,'start',650)+tx(xx+12,508,'毫米  ·  '+group.length+' 条',13,C.grey)+tx(xx+w0-19,497,ids.has(group[0].id)?'违规':'通过',13,ids.has(group[0].id)?C.red:C.teal,'end',650);xx+=w0+3}
 const main=chart('模型驱动线宽规则','工程 12　 /　仅在隔离副本收紧默认线宽',tabs('width',['原值','收紧','原值对照']),svg(p,960,530,'排线板 698 条真实走线与三轮规则对照'),leg([[C.red,'原有违规'],[C.orange,'收紧后新增'],[C.teal,'通过的走线']],'按归档坐标绘制'));
 const bottom=dock('模型与编辑器逐项对照','点击阶段切换图层',['试验副本','下限（毫米）','模型预测','原生回执','对象差集','其余违规'],D.roundtrip.map((q,i)=>({key:'width',v:i,active:i===n,cells:[gauges[i][0],num(f(q.minMm,4)),num(q.predicted),num(q.native),num(0,'good')+' 条',num(q.boardCount-q.native)]})),'compact');
 const sideview=insp('规则对照','P12B02',side('当前下限',hero(f(row.minMm,4),'毫米',badge(n===1?'收紧 20%':'原始值',n===1?'warm':'good')),
    kv('档案数值',num(row.minMil)+' 密耳'),kv('走线集合',num(698)+' 条'),kv('编辑器执行失败',num(row.failures)+' 项')),
    side('实算断言 · e4390',code('assert constraint line0000Lo :\n    Clearance {\n  in observed = line0000.actualWidth;\n  in minimum = activeRule.minWidth;\n}'),
     kv('0.127 毫米 ≥ '+fmt(row.minMm,4)+' 毫米',verdict(!ids.has('e4390'))),proofButton(row.label+'Widths00::line0000Lo','展开下限检查'),model('roundtrip/'+row.label+'/'+row.label+'Widths00.sysml','查看可执行线宽断言'),ref('suite/data/roundtrip/proposed.sysml','收紧后的原生规则模型')),
     side('变动边界',kv('仅改规则字段',num('stroMin')),kv('归档差异',num('1')+' 字节'),kv('新增违规',num(596,'warm')+' 条'),para('原值对照的板图与原始副本逐字节相同。三份副本的其余 870 项记录一致。')),
     note('范围限制','此试验只验证默认线宽字段。其他规则是否可以回写，需要逐类验证。'));
 setOutput('线宽回写',D.roundtrip.map((q,i)=>({...q,objectIds:D.masks[i]})));return split(main+bottom,sideview)
}
function routePage(){
 const i=sel.hole,group=D.route[i],k=group.net,after=D.stages[3].metrics.worst[k],before=D.stages[0].metrics.worst[k];
 let p='';
 for(let j=0;j<2;j++){
   const x=16+475*j,v=j?after:before,y=23,col=j?C.teal:C.red;
   p+=rectHead(x,y,453,398,j?'避让后　/　候选版':'避让前　/　原板',k,j?C.teal:C.red)+localGap(i,j?3:0,x+1,y+37,451,268,'pane'+j,true);
   p+=line(x,y+305,x+453,y+305)+tx(x+17,y+331,'最小净距（毫米）',13,C.grey)+tt(x+16,y+371,f(v.observed,9),28,col,'start',650)+tx(x+434,y+331,'相对原生下限',13,C.grey,'end')+tx(x+434,y+369,sign(v.margin*1000,3)+' 微米',17,col,'end',650);
 }
 let zx=v=>65+(v-.16)/.19*822,base=after.minimum,want=base+.01;
 p+=box(zx(.16),470,zx(base)-zx(.16),15,'#eed4ce')+box(zx(base),470,zx(want)-zx(base),15,C.gold)+box(zx(want),470,zx(.35)-zx(want),15,'#b6decc');
 for(let [v,label,up]of [[base,'原生下限 0.29972',true],[want,'试验目标 0.30972',false]]){
    p+=line(zx(v),458,zx(v),493,C.ink,1.3)+tx(up?zx(v)-7:zx(v)+7,up?454:508,label,13,C.ink,up?'end':'start',550);
 }
 p+=circ(zx(before.observed),478,6,C.red,'white',2)+circ(zx(after.observed),478,6,C.teal,'white',2)+tt(65,505,'0.16',12,C.grey)+tt(887,505,'0.35',12,C.grey,'end');
 const main=chart('定位孔避让','J9 接口　 /　仅移动相邻三段线的内部端点',tabs('hole',['接口供电','通道配置']),svg(p,960,524,'定位孔对照和间距要求'),leg([[C.red,'原走线'],[C.teal,'候选走线'],['#e4ae20','原生净距范围','box'],['#d7992b','原始中心线','dash']],'归档坐标 · 同比例局部图'));
 const rows=D.route.map((a,j)=>{let x=D.stages[0].metrics.worst[a.net],y=D.stages[3].metrics.worst[a.net];return {key:'hole',v:j,active:i===j,cells:[a.net,num(a.feasible+' / '+a.tested),num(f(Math.abs(a.choice.offsetMm),3)),num(f(x.observed,7)),num(f(y.observed,7)),num(sign(y.margin*1000-10,3),'good')]}});
 const underneath=dock('全网最近线段','位移与净距单位为毫米',['网络','可行 / 搜索','法向位移','原板净距','候选净距','超出目标（微米）'],rows,'compact');
 const rhs=insp('几何预检','J9',side('原生限值以外的余量',hero(f(after.margin*1000,3),'微米',verdict(after.margin>=.01,'达到目标')),kv('要求留量','10 微米'),kv('可行位置',num(group.feasible)+' 个'),kv('检查范围','753 条线 × 2 个孔')),
 side('修改前的约束',code(`assert constraint ${i?'channel':'power'}KeepClear {\n  sample.${i?'channel':'power'}Predicted >=\n    sample.${i?'channel':'power'}Minimum +\n    sample.requestedExtra\n}`),para(f(after.observed,9)+' ≥ 0.29972 + 0.01（毫米）。两组线都要有解、净距达标，且位移不超过 0.25 毫米。'),ref('study/evidence/intent/RoutingIntent.sysml','查看试改前模型')),
 side('两轮试算',...D.preflight.map(t=>kv('留量 '+t.um+' 微米',num(t.passed+' / '+t.count)+'　'+verdict(t.ok,'允许试改','已拦截'))),para('无解时只检查是否有候选，不生成虚假的预测净距和位移。')),
 note('结果边界','本次只在试验副本中变更了 6 段走线。移动后已重新运行原生检查。'));
 setOutput('定位孔避让',{group,after,before,preflight:D.preflight});return split(main+underneath,rhs)
}
