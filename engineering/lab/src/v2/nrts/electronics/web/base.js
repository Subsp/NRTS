const $=id=>document.getElementById(id);
const one=(q,e=document)=>e.querySelector(q);
const all=(q,e=document)=>[...e.querySelectorAll(q)];
const escapeHtml=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const E=escapeHtml, num=(v,p=3)=>Number(v).toFixed(p),compact=(v,n=4)=>Number(Number(v).toFixed(n)).toString();
const short=v=>v?.slice(0,12)||'—',A=(v,min,max)=>Math.max(min,Math.min(max,v));
const drawings={
 down:"M5 9l7 7 7-7",back:"M20 12H4m7-7-7 7 7 7",next:"m9 5 7 7-7 7",prev:"m15 5-7 7 7 7",up:"M12 21V3m-8 8 8-8 8 8",
 lock:"M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3M12 14v3",
 grid:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",close:"M5 5l14 14M19 5 5 19",
 more:"M4 12h1m6 0h1m6 0h1",sidebar:"M2 3h20v18H2zM9 3v18",sideR:"M2 3h20v18H2zM15 3v18",
 board:"M3 4h18v16H3zM6 7h2v2H6zM16 15h2v2h-2zM9 8h4v4h4v2M6 16h4v-4",chip:"M5 5h14v14H5zM8 2v3m4-3v3m4-3v3M8 19v3m4-3v3m4-3v3M2 8h3m-3 4h3m-3 4h3M19 8h3m-3 4h3m-3 4h3M9 9h6v6H9z",
 cable:"M5 4h4v4H5zM15 16h4v4h-4zM7 8v4h10v4",node:"M9 3h6v5H9zM3 16h6v5H3zM15 16h6v5h-6zM12 8v4M6 16v-4h12v4",
 trace:"M3 18h3l5-5h3l5-5V5M3 15v6h5M16 3h6v6h-6z",compare:"M3 5h7v14H3zM14 5h7v14h-7zM12 2v20",
 aim:"M5 12a7 7 0 1 0 14 0 7 7 0 1 0-14 0M12 2v5m0 10v5M2 12h5m10 0h5",expand:"M9 3H3v6M15 3h6v6m0 6v6h-6M9 21H3v-6",
 fit:"M9 3H3v6M15 3h6v6m0 6v6h-6M9 21H3v-6M7 8h10v8H7z",cursor:"M4 3l16 8-7 2-3 8z",
 hand:"M6 13V6a1.6 1.6 0 0 1 3.2 0v5-7a1.6 1.6 0 0 1 3.2 0v7-6a1.6 1.6 0 0 1 3.2 0v7-4a1.6 1.6 0 0 1 3.2 0v7a7 7 0 0 1-7 7c-3 0-5-2-7.5-6L2 13a1.6 1.6 0 0 1 2.5-2z",
 chat:"M3 4h18v14H9l-6 4zM7 9h10M7 13h6",history:"M3 4v6h6M3.5 10a9 9 0 1 1 1 7M12 7v5l4 2",
 search:"M3 10a7 7 0 1 0 14 0 7 7 0 1 0-14 0M15 15l6 6",moreV:"M12 4v1m0 6v1m0 6v1",
 sliders:"M3 5h4m3 0h11M7 3v5M3 12h12m3 0h3m-6-3v6M3 19h5m3 0h10m-13-3v5",
 book:"M5 3h14v18H5zM9 3v18m3-13h4m-4 4h4",doc:"M5 2h10l4 4v16H5zM14 2v5h5M9 12h6m-6 4h5",
 list:"M4 5h1m4 0h12M4 12h1m4 0h12M4 19h1m4 0h12",
 filter:"M3 4h18l-7 8v7l-4 2v-9z",plus:"M4 12h16m-8-8v16",minus:"M4 12h16",
 layers:"m3 7 9-4 9 4-9 4zM3 12l9 4 9-4M3 17l9 4 9-4",
 pulse:"M2 13h5l3-9 4 16 3-7h5",timing:"M2 9h5V4h9v5h6M2 20h10v-6h10",tick:"m4 12 5 5L20 6",
 handoff:"M13 4H3v16h10m-3-8h11l-5-5m5 5-5 5",download:"M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
 eye:"M2 12s3-7 10-7 10 7 10 7-3 7-10 7S2 12 2 12M9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
 off:"M3 3l18 18M2 12s3-7 10-7 10 7 10 7l-3 4M4 9l-2 3s4 9 13 6",pin:"M12 22s-7-8-7-13a7 7 0 1 1 14 0c0 5-7 13-7 13M10 9a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
 warn:"M12 3 2 21h20zM12 9v5m0 3v.5",info:"M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M12 11v5m0-9v.4",
 folder:"M2 6V4h8l3 3h9v13H2z",link:"M10 7l3-3a5 5 0 0 1 7 7l-3 3M7 10l-3 3a5 5 0 0 0 7 7l3-3M8 16l8-8",
 refresh:"M20 4v6h-6M4 20v-6h6M4 9a8 8 0 0 1 15-1M5 16a8 8 0 0 0 15-1",
 bolt:"M14 2 4 14h7l-1 8 10-13h-7z",plug:"M8 3v5m8-5v5M5 8h14v3a7 7 0 0 1-14 0zM12 18v4",
 stop:"M5 5h14v14H5z"
};
const ic=(name,size=17)=>`<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="${drawings[name]||drawings.doc}"/></svg>`;
all('i[data-icon]').forEach(i=>i.outerHTML=ic(i.dataset.icon));
function btn(action,val,label,icon,css='',title='',more=''){
 return `<button data-do="${action}" data-val="${E(val)}" class="${css}" ${title?'title="'+E(title)+'" aria-label="'+E(title)+'"':''} ${more}>${icon?ic(icon):''}${label}</button>`
}
const iconBtn=(a,v,i,t,css='')=>btn(a,v,'',i,'iconBtn '+css,t);
const chip=(s,style='')=>`<span class="chip ${style}">${E(s)}</span>`;
const badge=(ok,t1='符合',t2='未满足')=>`<span class="tag ${ok?'ok':'bad'}">${ic(ok?'tick':'warn',15)}${ok?t1:t2}</span>`;
const tiny=(s)=>`<span class="sub">${E(s)}</span>`;
const vLine='<span class="vline"></span>',grow='<div class="grow"></div>';
const partNames=Object.fromEntries(D.source.tableParts.map(x=>[x.ref,x.device.replace(/^\S+\s+/,'')]));
Object.assign(partNames,{J1:'供电输入',J2:'调试口',U3:'降压模块',R10:'采样串联电阻',R11:'输入下拉电阻',C13:'滤波电容',R12:'通道配置电阻',R13:'通道配置电阻',R6:'栅极串联电阻',F1:'保险丝',JP2:'引导选择'});
const refs=Object.keys(D.source.parts).sort((a,b)=>a.localeCompare(b,'en',{numeric:true})),nets=Object.keys(D.source.networks);
const partName=k=>partNames[k]||({R:'电阻',C:'电容',D:'二极管',U:'集成电路',FB:'磁珠',Q:'开关管'}[k?.replace(/\d+/g,'')]||'器件');
const netNames={'GND':'接地','USB_5V':'接口供电','USB_CC1':'通道配置一','USB_CC2':'通道配置二','USB_DP':'数据正线','USB_DM':'数据负线','PUMP_CMD':'泵控制','PGATE':'栅极控制','PUMP_LO':'泵低端','STEP':'步进脉冲','nEN':'驱动使能','nFAULT':'驱动故障','SOIL_ADC':'探头采样','SOIL_AO':'探头输出','3V3':'逻辑电源','VIN':'输入电源','HOST_RX':'主机接收','HOST_TX':'主机发送','DIR':'轴方向','HOME':'回零','AINP':'桥正输入','AINN':'桥负输入','HX_DOUT':'测力原码','HX_SCK':'读出时钟','SIG_N':'负桥线','SIG_P':'正桥线','WAKE':'驱动唤醒','FUSED':'熔断保护'};
const netName=n=>netNames[n]||(n?'网络':'无网络');
const pages={board:['整板检查','board'],routes:['定位孔避让','aim'],nets:['图板核对','compare'],mapping:['系统连接','node'],events:['泵与电机互锁','timing'],input:['输入滤波试算','pulse'],rules:['模型约束','sliders'],handoff:['工程交接','handoff'],survey:['样本核验','folder']};
const names={Source:'原始',Repour:'覆铜重算',Route:'走线避让',Candidate:'试验副本'},phases=Object.keys(names);
const layerNames={'1':'顶层走线','2':'底层走线','15':'内层接地','16':'内层走线',pads:'焊盘与过孔',parts:'装配轮廓',ink:'丝印文字'};
const layersOrder=['1','16','2','15','pads','parts','ink'];
const layerColor={1:'#278460',2:'#406DA7',16:'#B66A35',15:'#9BC995',pads:'#B88527',parts:'#657074',ink:'#555E65'};
const tabNames={summary:'检查对比',violations:'问题明细',findings:'原理图',diff:'变更记录',model:'模型依据',source:'来源资料',pins:'引脚归网',events:'事件记录',sample:'样本详情',calls:'工具回执',input:'试算结果'};
const defaultOpen=()=>new Set(['design','system','receive']);
let collapsed=false,largeChat=false,noRight=false,noLeft=false,expandedBottom=false,panMode=false,resultsHeight=0;
const openGroups=defaultOpen();
let pagesOpen=['board','routes','mapping'],backlog=[],S={
 page:'board',phase:'Candidate',table:'summary',selected:'',net:'',ref:'',pin:'',issue:-1,zone:0,
 layers:{'1':true,'2':true,'15':false,'16':true,parts:true,pads:true,ink:false},grid:true,changes:true,
 marks:true,zoom:1,cx:0,cy:0,focus:0,link:0,extra:10,tick:2,ohms:1000,caseNo:Math.max(0,D.survey.findIndex(x=>x.sha256===D.delta.source)),model:'ReviewCandidate',
 ruleMode:'all',sampleFilter:'all',role:'all',netMode:'all',warn:'',detailFilter:'all',inspector:null,
 compact:false,preView:true,traceOnly:false
};
const source=D.source,ownerById=Object.fromEntries(refs.map(k=>[source.parts[k].primitive,k]));
const current=()=>D.reports[S.phase],prior=()=>['Source','Repour'].includes(S.phase);
const levelIndex=(key)=>phases.indexOf(key);
const viewName=()=>pages[S.page][0];
function toast(t){
 $('toast').textContent=t;$('toast').hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('toast').hidden=true,3000)
}
function modal(title,html,wide=false){
 $('popup').hidden=true;$('modalTitle').textContent=title;$('modalBody').innerHTML=html;
 $('modal').classList.toggle('wide',wide);if(!$('modal').open)$('modal').showModal();$('modalBody').scrollTop=0;
}
const propTable=(rows,css='')=>`<dl class="properties ${css}">${rows.map(([a,b])=>`<dt>${E(a)}</dt><dd>${E(b)}</dd>`).join('')}</dl>`;
function download(name,data,mime='application/json'){
 const url=URL.createObjectURL(new Blob([typeof data==='string'?data:JSON.stringify(data,null,2)],{type:mime+';charset=utf-8'}));
 const a=document.createElement('a');a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),3000)
}
function remember(){
 if(!backlog.length||JSON.stringify(backlog.at(-1))!==JSON.stringify(S))backlog.push(JSON.parse(JSON.stringify(S)));
 if(backlog.length>70)backlog.shift()
}
function showPage(k,save=true){
 if(!pages[k])return;
 if(save&&S.page!==k)remember();
 const prev=S.page;
 S.page=k;
 if(!pagesOpen.includes(k))pagesOpen.push(k);
 if(prev!==k){
  S.inspector=null;S.table=({board:'summary',routes:'diff',mapping:'model',events:'events',input:'input',rules:'model',survey:'sample',nets:'pins',handoff:'source'})[k]||'summary';
  S.detailFilter=k==='routes'?'lines':'all';S.issue=-1;S.selected='';
  S.ref='';S.pin='';S.traceOnly=false;
  if(k!=='nets')S.net='';
  if(k==='rules')S.model='Review'+S.phase;
 }
 if(k==='board'&&prev!=='board')fit(false);
 if(k==='nets'&&!source.networks[S.net])S.net='USB_5V';
 if(k==='handoff')S.inspector={type:'review'};
 if(innerWidth<1000)noLeft=true;
 render()
}
function restore(){
 if(!backlog.length)return;
 S=backlog.pop();if(!pagesOpen.includes(S.page))pagesOpen.push(S.page);render()
}
function phaseButton(k,shortName=false){
 return btn('phase',k,`<span>${shortName?({Source:'原件',Repour:'覆铜',Route:'避让',Candidate:'副本'})[k]:names[k]}</span><b>${D.reports[k].count}</b>`,null,S.phase===k?'active':'',names[k]+'，板级违规 '+D.reports[k].count+' 项',`aria-pressed="${S.phase===k}"`)
}
function phaseSwitcher(){
 return `<div class="phases" aria-label="四个检查阶段">${phases.map(x=>phaseButton(x,true)).join('')}</div>`
}
function titleRow(title,sub,extra=''){
 return `<div class="titleRow"><div class="heading"><h1>${E(title)}</h1>${sub?`<small>${E(sub)}</small>`:''}</div>${grow}${extra}</div>`
}
function gotoStage(k){if(!phases.includes(k))return;remember();S.phase=k;S.issue=-1;S.inspector=null;S.detailFilter='all';if(S.page==='rules')S.model='Review'+k;render()}
function hit(action,value,label,css=''){
 return `<button data-do="${action}" data-val="${E(value)}" class="linkButton ${css}">${E(label)}</button>`
}
function summaryCount(){
 return '原始 '+D.reports.Source.count+' 项 · 副本 '+D.reports.Candidate.count+' 项'
}
function treeItem(k,txt,icon,action='page',trailing='',active=S.page===k){
 return btn(action,k,`<span>${E(txt)}</span>${trailing?`<em>${E(trailing)}</em>`:''}`,icon,'treeItem '+(active?'active':''),txt)
}
function group(k,title,rows,count=''){
 const opened=openGroups.has(k);
 return `<section class="treeGroup">${btn('group',k,`<b>${E(title)}</b>${count?`<small>${count}</small>`:''}`,opened?'down':'next','treeHeading','',`aria-expanded="${opened}"`)}${opened?rows:''}</section>`
}
function tree(){
 const q=$('search').value.trim().toLowerCase(),match=s=>!q||s.toLowerCase().includes(q);
 const items=(ks)=>ks.filter(k=>match(pages[k][0])).map(k=>treeItem(k,...pages[k])).join('');
 const allParts=refs.filter(k=>match(k+' '+partName(k)+' '+source.parts[k].value));
 const allNets=nets.filter(k=>match(k+' '+netName(k)));
 const a=allParts.map(k=>treeItem(k,partName(k),'chip','part',k,S.ref===k)).join('');
 const b=allNets.map(k=>treeItem(k,netName(k),'cable','net',k,S.net===k)).join('');
 const el=$('tree'),y=el.scrollTop;
 el.innerHTML=q?(items(Object.keys(pages))+a+b||'<p class="empty">没有匹配的功能或对象</p>'):
  group('design','电路设计',items(['board','routes','nets']))+
  group('system','系统复核',items(['mapping','events','input','rules']))+
  group('receive','评审与资料',items(['handoff','survey']))+`<hr>`+
  group('parts','器件',a,allParts.length)+group('nets','网络',b,allNets.length);
 el.scrollTop=q?0:y;
 $('lookup').classList.toggle('query',!!q);
 $('layers').innerHTML=`<div class="layerHead"><b>版图图层</b>${iconBtn('layers-menu','','sliders','图层设置')}</div>
 <div class="layerList">${layersOrder.slice(0,4).map(k=>btn('layer',k,`<i style="--lc:${layerColor[k]}"></i><span>${layerNames[k]}</span>${ic(S.layers[k]?'eye':'off',15)}`,null,S.layers[k]?'shown':'muted','切换'+layerNames[k],`aria-pressed="${S.layers[k]}"`)).join('')}</div>`;
}
function renderTabs(){
 const available=$('center').clientWidth-(noLeft?40:0)-(noRight?120:48)-(S.page==='board'||S.page==='handoff'?50:174);
 const visible=[...pagesOpen];
 const estimate=ks=>ks.reduce((s,k)=>s+pages[k][0].length*16+(k==='board'?64:84),0);
 while(visible.length>1&&estimate(visible)>available){
   let i=visible.findIndex(k=>k!==S.page&&k!=='board');
   if(i<0)i=visible.findIndex(k=>k!==S.page);
   visible.splice(i,1)
 }
 $('tabs').innerHTML=(noLeft?iconBtn('toggle-left','','sidebar','显示工程导航'):'')+
  `<div class="tabsScroll">${visible.map(k=>`<div class="oneTab ${S.page===k?'active':''}">${btn('page',k,E(pages[k][0]),pages[k][1],'tabName','',`aria-pressed="${S.page===k}"`)}${k==='board'?'':iconBtn('close-page',k,'close','关闭'+pages[k][0])}</div>`).join('')}</div>`+
  iconBtn('menu','views','plus','打开视图')+grow+
  (S.page!=='board'&&S.page!=='handoff'?btn('page','board','回到整板','board','plain returnTo'):'')+
  (noRight?btn('toggle-right','','工程对话','chat','plain'):iconBtn('agent-home','','chat','查看工程对话'));
 const sc=one('.tabsScroll'),inside=one('.oneTab.active');if(inside){sc.scrollLeft=Math.max(0,inside.offsetLeft+inside.offsetWidth-sc.clientWidth)}
}
function toolsBar(){
 const isBoard=S.page==='board';
 let html=iconBtn('back','','back','返回上一步')+vLine;
 if(isBoard){
  html+=iconBtn('mode','pick','cursor','选择图元',panMode?'':'picked')+iconBtn('mode','pan','hand','平移图面',panMode?'picked':'')+
   vLine+btn('toggle','changes','变更对比','compare','plain '+(S.changes?'on':''),'切换原走线与新走线对比')+
   btn('toggle','marks','问题标记','pin','plain '+(S.marks?'on':''),'切换违规位置')+
   btn('layers-menu','','图层','layers','plain optional','图层设置')+grow+
   btn('toggle','grid','网格','grid','plain optional '+(S.grid?'on':''),'切换网格')+vLine+
   btn('fit','','适应窗口','fit','plain','适应窗口')
 }else{
  html+=btn('page','board','整板检查','board','plain')+ic('next',13)+`<b class="crumb">${viewName()}</b>`+grow;
  if(['routes','rules','nets'].includes(S.page))html+=btn('menu','phases',E(names[S.phase]),'layers','plain');
  html+=btn('menu','files','导出','download','plain','导出本次依据')
 }
 $('tools').innerHTML=html;one('[data-do="back"]',$('tools')).disabled=!backlog.length
}
function status(){
 $('where').textContent='四工位控制板  ·  '+viewName();
 $('context').textContent=S.ref?partName(S.ref)+'  '+S.ref+(S.net?'  ·  '+S.net:''):S.net?netName(S.net)+'  '+S.net:
  (S.page==='board'?`${refs.length} 个器件   ·   ${nets.length} 个网络   ·   ${D.plot.vias.length} 个过孔`:'虚拟台架  ·  板内设计');
 $('engine').innerHTML=`<i class="dotStatus"></i>${SESSION?'本机工作台':'离线实测回放'}<span>　待人工评审</span>`
}
