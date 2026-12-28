const toolNames={coverage:'核对资料范围',native_baseline:'原始板级检查',event_order:'对照历史互锁',rebuild_ground:'重算接地覆铜',explore_clearance:'搜索避让方案',try_spacing:'试改六段走线',try_empty_channels:'补齐空白通道',recheck_candidate:'重开及覆铜复核',verify_models:'双运行时核对',input_response:'输入响应试算',audit_board:'检查板级回执',compare_changes:'比较变更',review_gate:'核对交接条件'};
const diffNames={COMPONENT:'补齐通道',POURED:'重算接地覆铜',LINE:'走线端点'};
const issueGroups={ground:'接地覆铜间距',open:'未连接',socket:'定位孔间距',identity:'网表一致性'};
const issueGroup=x=>x.ruleName==='Ground pour clearance'?'ground':x.errorType==='No Connection'?'open':x.errorType==='Netlist Error'?'identity':'socket';
const violationLabel=x=>issueGroups[issueGroup(x)];
const filename=k=>k.startsWith('layout-')?'焊盘归网模型':k.startsWith('System-')?'系统连接模型':({'Procedure.sysml':'运行流程模型','Workshop.sysml':'自主设计模型'})[k]||k;
const endpointBy=(r,t)=>source.endpoints.find(x=>x.ref===r&&x.pin===t);
const endpointsText=p=>p?.map(x=>x.join('.')).join(' — ')||'';
const units={startX:'起点横坐标',startY:'起点纵坐标',endX:'终点横坐标',endY:'终点纵坐标','attrs.Channel ID':'实例通道',pourFill:'覆铜数组摘要'};
const baseTabs=['summary','violations','findings','diff','model','source'];
const panels={nets:['pins','findings','diff','summary','source'],mapping:['model','pins','source'],input:['input','model','source'],events:['events','model','source'],survey:['sample','source'],handoff:['source','calls','summary','diff']};
const checkRows=(kind)=>phases.map(key=>D.reports[key].violations.filter(x=>issueGroup(x)===kind).length);
const cellCount=(n,k)=>`<span class="tabCount ${n?'bad':'quiet'}">${n}</span>`;
const countIn=(n)=>n===0?'0':String(n);
const pinLink=p=>p.ref+'.'+(p.pin??p.num);
function selection(key){
 if(key==='model'&&S.page==='events')return'InterlockStudy';
 if(key==='model'&&S.page==='input')return'InputStudy';
 if(key==='model'&&S.page==='rules')return S.model;
 return 'Review'+S.phase
}
function bottom(){
 const list=[...(panels[S.page]||baseTabs)];
 if(!list.includes(S.table))list.unshift(S.table);
 let rows=[],cols=[],right='',blank='',v=S.detailFilter,table=S.table;
 if(table==='summary'){
  cols=['检查项','原始','覆铜重算','走线避让','试验副本','处理方式'];
  const note={ground:'接地层重算',open:'重算后复开',socket:'移动六段线',identity:'补齐空通道'};
  rows=Object.entries(issueGroups).map(([k,t])=>['summary-row',k,[t,...checkRows(k).map((n,j)=>`<span class="${!n?'clearN':''} ${j===levelIndex(S.phase)?'strongN':''}">${n}</span>`),note[k]],k===S.selected?'chosen':'']);
 }else if(table==='violations'){
  const allRows=current().violations;
  cols=['类型','对象','层','实测间距','规则下限'];
  rows=allRows.map((r,i)=>({r,i})).filter(x=>v==='all'||issueGroup(x.r)===v).map(({r,i})=>{
    const trace=D.plot.traces[r.obj1],k=issueGroup(r);
    let text=trace?.[4]||({'Via':'过孔','SMD Pad':'贴片焊盘','TH Pad':'通孔焊盘','Copper Region(Filled)':'接地覆铜'})[r.obj1Type]||'图板一致性';
    return ['issue-row',i,[violationLabel(r),E(text),E((r.layerIds||[]).map(l=>layerNames[l]?.replace('走线','')||l).join('、')||'—'),k==='socket'?num(r.minDistance*.254,6)+' 毫米':'—',k==='socket'?num(r.clearance*.254,5)+' 毫米':'—'],i===S.issue?'chosen':'']
  });
  right=`<select aria-label="问题类型" id="detailFilter">${Object.entries({all:'全部问题',...issueGroups}).map(([k,t])=>`<option value="${k}" ${k===v?'selected':''}>${t}</option>`).join('')}</select>`;
  blank=`<div class="noIssues">${ic('tick')}此阶段所选范围未报板级违规。${btn('phase','Source','查看原始','history','plain')}</div>`
 }else if(table==='findings'){
  cols=['原理图警告','位置','涉及对象','数量','状态'];
  rows=D.warnings.map((r,i)=>({r,i})).sort((a,b)=>b.r.primitives.length-a.r.primitives.length).map(({r,i})=>{
   const p=r.primitives[0],name=p.designator||p.name;
   const page=Object.values(source.parts).find(x=>x.pageId===p.sheet)?.sheet;
   return ['warning',i,[r.rule==='CHECKFLOATPIN'?'悬空引脚组':'网络对象偏离网格',E(page?.slice(0,2)||'—')+' 页',E((name||'图元')+(r.primitives.length>1?' 等':'')),r.primitives.length,'待评审']]
  })
 }else if(table==='diff'){
  cols=['变更类别','对象','原件记录','字段数','范围'];
  rows=D.delta.changed.map((op,i)=>({op,i})).sort((a,b)=>['LINE','POURED','COMPONENT'].indexOf(a.op.kind)-['LINE','POURED','COMPONENT'].indexOf(b.op.kind)).filter(({op})=>v==='lines'?op.kind==='LINE':v==='channels'?op.kind==='COMPONENT':v==='pour'?op.kind==='POURED':true).map(({op,i})=>{
   const who=op.kind==='LINE'?D.plot.traces[op.primitive][4]:op.kind==='COMPONENT'?ownerById[op.primitive]:'接地层';
   return ['op',i,[diffNames[op.kind],E(who),'第 '+op.line+' 行',op.fields.length,op.kind==='LINE'?'线宽不变':op.kind==='COMPONENT'?'空值补录':'保留区域标识'],S.net===who||S.ref===who?'chosen':'']
  });
  right=`<select aria-label="变更范围" id="detailFilter">${Object.entries({all:'全部变更',lines:'走线',pour:'覆铜',channels:'通道'}).map(([k,t])=>`<option value="${k}" ${k===v?'selected':''}>${t}</option>`).join('')}</select>`
 }else if(table==='model'){
  if(S.page==='mapping'){
   cols=['关联对象','来源','连接表','模型行','判定'];
   const x=source.links[S.link];
   rows=[[ 'link-info',S.link,[E(x.name),'系统连接','第 '+x.tableLine+' 行','第 '+x.modelLine+' 行',badge(x.matches,'已核对')],'chosen']];
   for(const p of x.pins||[]){
    const member=source.modelMap.find(v=>v.ref===p.ref&&v.pin===p.pin);
    rows.push(['choose-end',pinLink(p),[E(pinLink(p)),E(p.net),'归档第 '+p.line+' 行',member?'第 '+D.membership[member.element].line+' 行':'范围外',member?'原生键一致':'未映射']])
   }
  }else{
   const k=selection('model');cols=['断言','实得值','判据','工作台','OpenSysML'];
   rows=D.rules[k].rules.map(x=>['rule-detail',x.id,[E(x.title),compact(x.actual,6)+' '+x.unit,E(x.relation)+' '+compact(x.limit,6),badge(x.toolkit==='satisfied'),badge(x.receiver==='holds')],x.ok?'':'miss'])
  }
 }else if(table==='pins'){
   let pins=source.endpoints;
   if(S.page==='nets'&&S.netMode==='empty')pins=pins.filter(p=>!p.net);
   else if(S.ref)pins=pins.filter(p=>p.ref===S.ref);
   else if(S.net)pins=pins.filter(p=>p.net===S.net);
   else if(S.page==='mapping')pins=source.links[S.link].pins||[];
   cols=['器件','引脚','具名网络','原件记录','模型映射'];
   rows=pins.map(p=>['choose-end',pinLink(p),[E(partName(p.ref)+' '+p.ref),E(p.pin),E(p.net||'未分配'),'第 '+p.line+' 行',p.net?'已映射':'范围外'],S.pin===pinLink(p)?'chosen':''])
 }else if(table==='events'){
  const h=D.profile.history.versions;
  cols=['毫秒','原版写入','修订版写入','原版重叠','修订版重叠'];
  const signal=x=>(x.signal==='pump'?'水泵':'电机')+(x.value?'开启':'关闭');
  rows=h['原版'].events.map((a,i)=>{const b=h['修订版'].events[i];return['tick',i+1,[a.ms,signal(a),signal(b),a.both?'<b class="bad">有</b>':'无',b.both?'有':'无'],i+1===S.tick?'chosen':'']})
 }else if(table==='input'){
  cols=['串联电阻','直流衰减','时间常数上界','判据','来源'];
  rows=D.profile.filter.rows.map(x=>['resistance',x.seriesOhm,[x.seriesOhm+' 欧姆',num(x.loss*100,4)+' %',num(x.upperUs,2)+' 微秒',badge(x.lossOk&&x.timeOk),x.original?'原件':'假设'],x.seriesOhm===S.ohms?'chosen':''])
 }else if(table==='calls'){
  cols=['工具','状态','耗时','回执摘要'];
  rows=(D.agent?.events||[]).map(r=>['receipt',r.receipt,[E(toolNames[r.tool]),badge(r.ok,'成功','失败'),num(r.elapsed,2)+' 秒',E(short(r.resultHash))]])
 }else if(table==='sample'){
  const r=D.survey[S.caseNo],ls=r.native?.layouts||[],ss=r.native?.schematics||[];
  cols=['工程范围','类型','对象规模','原生检查结果'];
  rows=ls.map((x,i)=>['sample-info',S.caseNo,[E(x.name),'版图',x.lines+' 段直线',E(scanCount(r,x))]]);
  rows.push(...ss.map((x,i)=>['sample-info',S.caseNo,['原理图 '+(i+1),'原理图',x.pages+' 页',x.count+' 条提示']]));
  if(!rows.length)rows=[['sample-info',S.caseNo,[E(projectName(r)),'原始解析',r.pads+' 个焊盘','未做原生检查']]];
  right=hit('sample-info',S.caseNo,'原件详情')
 }else{
  cols=['输入资料','用途','摘要前缀','范围'];
  const used={'设备表.csv':'器件型号','连接表.csv':'有序端点','机器码台架历史核对.json':'互锁时间记录','台架模型边界.md':'建模边界','成品工程检查.json':'历史局部检查','整机虚拟台架结果.json':'历史样本资料','target.c.txt':'引脚写入顺序','control.c.txt':'控制分支','电脑直连、烧录与联合数据.txt':'外部连接'};
  rows=Object.entries(source.files).sort(([x],[y])=>Number(y===source.design)-Number(x===source.design)).map(([k,h])=>['source-info',k,[E(filename(k)),E(used[k]||(k===source.design?'电路归档':'原生模型')),short(h),'输入快照']])
 }
 const selected=$('bottomTabs'),dest=$('records');
 selected.innerHTML=`<div id="detailTabs">${list.map(k=>btn('table',k,tabNames[k],'',S.table===k?'active':'','',`aria-pressed="${S.table===k}"`)).join('')}</div>${grow}<span class="detailCount">${rows.length} 项</span>${right}${iconBtn('expand-detail','','expand','切换明细高度')}${iconBtn('fold-detail','',collapsed?'up':'down',collapsed?'展开明细':'折叠明细')}`;
 dest.innerHTML=!rows.length&&blank?blank:gridTable(cols,rows,'dataTable '+table);
 const active=one('#detailTabs .active');if(active)$('detailTabs').scrollLeft=Math.max(0,active.offsetLeft+active.offsetWidth-$('detailTabs').clientWidth);
}
const peekTable=k=>{S.table=k;S.detailFilter='all';collapsed=false;sizePanels();bottom()};
function tableSelect(k){
 S.table=k;S.detailFilter='all';collapsed=false;sizePanels();bottom();
}
function selectSummary(k){
 remember();S.phase='Source';S.page='board';S.selected=k;S.issue=-1;S.marks=true;S.detailFilter=k;S.table='violations';S.traceOnly=false;S.net='';S.ref='';S.pin='';fit(false);
 if(k==='socket'){S.net='USB_5V';S.zone=0;focusXY(3100,590,4.6)}
 if(k==='open')S.net='GND';
 S.inspector={type:'category',key:k};render()
}
function pickIssue(i){
 const x=current().violations[i];if(!x)return;
 remember();S.issue=i;S.inspector={type:'issue',key:i};S.selected=issueGroup(x);S.table='violations';S.marks=true;S.pin='';S.ref='';S.net=D.plot.traces[x.obj1]?.[4]||'';
 if(x.position.x||x.position.y)focusXY(x.position.x,x.position.y,issueGroup(x)==='socket'?14:3.4);else fit(false);
 render()
}
function pickPart(k,move=true){
 if(!source.parts[k])return;
 remember();S.ref=k;S.net='';S.pin='';S.inspector={type:'part',key:k};S.page='board';S.table='pins';S.issue=-1;S.layers.parts=true;S.layers.pads=true;
 if(move){
   const [l,b,r,t]=D.art.boxes[k];focusXY((l+r)/2,(b+t)/2,A(Math.min(W/(r-l),H/(t-b))*.45,1.3,6))
 }
 if(innerWidth<1000)noLeft=true;render()
}
function pickNet(k,move=true){
 if(!source.networks[k])return;
 remember();S.net=k;S.ref='';S.pin='';S.inspector={type:'net',key:k};S.page='board';S.table='pins';S.issue=-1;
 if(move){
  const points=D.plot.pins.filter(p=>p.net===k).map(p=>p.center);
  for(const l of Object.values(D.plot.traces))if(l[4]===k){points.push(l[0],l[1]);S.layers[l[3]]=true}
  const xs=points.map(v=>v[0]),ys=points.map(v=>v[1]),l=Math.min(...xs),r=Math.max(...xs),b=Math.min(...ys),t=Math.max(...ys);
  focusXY((l+r)/2,(b+t)/2,A(Math.min(W/(r-l+300),H/(t-b+300))*.83,1,6))
 }
 if(innerWidth<1000)noLeft=true;render()
}
function pickPad(k){
 const x=D.plot.pins.find(v=>v.id===k);
 if(!x?.ref){modal('独立安装孔',`<p>该孔无器件归属、无网络。保留在版图中，不参与具名网络映射。</p>${propTable([['原生键',k],['名义孔径',num(x.hole*MM)+' 毫米']])}`);return}
 chooseEnd(pinLink(x),false)
}
function chooseEnd(k,move=true){
 const [ref,pin]=k.split('.'),x=pinBy(ref,pin);
 if(!x)return;remember();
 S.page='board';S.net=x.net;S.ref=x.ref;S.pin=k;S.inspector={type:'pin',key:k};S.table='pins';S.layers.pads=true;S.issue=-1;
 if(move)focusXY(...x.center,6);render()
}
function pickTrace(k){
 const t=D.plot.traces[k];if(!t)return;remember();
 S.pin='';S.net=t[4];S.ref='';S.inspector={type:'trace',key:k};S.table=moved.has(k)?'diff':'pins';S.detailFilter=moved.has(k)?'lines':'all';render()
}
function selectOp(i){
 const op=D.delta.changed[i];
 const rows=op.fields.map(k=>[units[k],`${op.before[k]===''?'空白':op.before[k]} → ${op.after[k]}`]);
 const net=D.plot.traces[op.primitive]?.[4],part=ownerById[op.primitive];
 modal(diffNames[op.kind],`<p>${E(op.member)}　第 ${op.line} 行</p>${propTable([['原生键',op.primitive],...rows,['原始行摘要',op.beforeHash],['变更后行摘要',op.afterHash]])}
 <div class="note">${op.kind==='LINE'?'数值为原始坐标，单位是密耳，一密耳等于 0.0254 毫米。':op.kind==='POURED'?'记录完整覆铜数组的摘要，实际轮廓在试验归档内。':'仅修改空白通道标识，保留原实例身份。'}</div>
 <div class="buttons">${net?btn('zone',net==='USB_5V'?0:1,'定位到走线','aim'):part?btn('part',part,'定位到器件','aim'):btn('summary-row','ground','看原始问题','aim')}</div>`)
}
function linkInfo(i){
 const x=source.links[i],m=D.membership[x.element];
 modal(x.name,`<p>${E(x.meaning)}。${x.kind==='有向流'?'方向来自模型声明。':'端点顺序来自资料，不推断物理方向。'}</p>
 ${propTable([['关系类型',x.kind],['资料端点',endpointsText(x.expected)],['模型端点',endpointsText(x.actual)],['连接表','第 '+x.tableLine+' 行'],['模型文件',x.file],['模型行号',x.modelLine],['工作台标识',x.element],['接收端局部标识',m?.runtimeId]])}
 <div class="buttons">${(x.pins||[]).map(p=>btn('choose-end',pinLink(p),E(pinLink(p))+' · '+E(p.net),'aim')).join('')}</div>`)
}
function issueWarning(i){
 const r=D.warnings[i],p=r.primitives;
 modal(r.rule==='CHECKFLOATPIN'?'悬空引脚组':'网络对象偏离网格',`<p>一条警告涉及 ${p.length} 个对象。原始与试验副本的警告计数相同，尚未豁免。</p>${gridTable(['原图对象','名称或引脚','原图页'],p.map(v=>[v.designator?'choose-end':source.parts[v.name]?'part':'',v.designator?v.designator+'.'+v.name:v.name,[E(v.designator||v.name||'图元'),E(v.name||v.primitiveId),E(Object.values(source.parts).find(x=>x.pageId===v.sheet)?.sheet||v.sheet)]]))}
 <details><summary>查看原生回执</summary><pre>${E(JSON.stringify(r,null,2))}</pre></details>`)
}
function sampleInfo(i){
 const v=D.survey[i],p=v.native;
 modal(projectName(v),`<p>${E(v.name)}</p>${propTable([['分类',v.domain],['解析状态',stateNames[v.state]],['版图数量',v.layouts],['原理图页',v.sheets],['原始焊盘',v.pads],['有归网证据',v.assigned],['网络对象',v.nets],['待核引用',v.issueCount],['原件摘要',v.sha256],...(p?[
 ['原生检查范围',scanNames[p.quality]],['回执摘要',p.receipt],
 ['临时文件转换',Object.entries(p.changedFiles||{}).map(([kind,n])=>kind+' × '+n).join('、')||'无'],
 ['归档中标为删除',(p.removed?.pcbs||0)+' 块版图，'+(p.removed?.pages||0)+' 页原理图']]:[])])}
 ${p?.quality==='active'?'<p class="note warning">完整导入清单未能就绪。仅重建临时清单，保留全部有效文档，图页和版图文件逐个核对一致。</p>':p?.quality==='converted'?'<p class="note warning">临时副本经编辑器自动转换，复查时计数一致、文件稳定，版图文件未被改写。</p>':''}
 ${p?gridTable(['逐板检查','范围','结果'],[...p.layouts.map(x=>['','',[E(x.name),x.lines+' 段直线',E(scanCount(v,x))]]),...p.schematics.map((x,j)=>['','',['原理图 '+(j+1),x.pages+' 页',x.count+' 条提示']])]):'<div class="note">仅验证原件读取情况，没有原生检查结论。</div>'}`)
}
function ruleInfo(id){
 const k=selection('model'),x=D.rules[k].rules.find(r=>r.id===id);
 if(!x)return;modal(x.title,`<p>${E(x.note||'本项按所选快照的实得值判定。')}</p>${propTable([['检查组',modelLabels[k]],['实得值',compact(x.actual,9)+' '+x.unit],['判据',x.relation+' '+x.limit+' '+x.unit],['工作台',x.toolkit==='satisfied'?'满足':'未满足'],['OpenSysML',x.receiver==='holds'?'满足':'未满足'],['模型位置',k+'.sysml 第 '+x.line+' 行']])}
 <pre>${E(D.studies[k].split('\n')[x.line-1]?.trim())}</pre><div class="buttons">${btn('model-file',k,'查看约束原文','doc')}${btn('download','model-'+k,'保存模型','download')}</div>`)
}

const probeNames={clean:'交付副本原样打开',open:'缩短一段步进信号线',touch:'增加一段异网接触线',channel:'清空一项通道标识',short_line:'延长并转平极短线'};
const probeRules={'No Connection':'未连接','Safe Spacing':'安全间距','Netlist Error':'网表错误'};
function injectionInfo(){
 const rows=Object.entries(D.injections).map(([k,x])=>['injection-detail',k,[probeNames[k],x.count,Object.keys(x.rules).map(t=>probeRules[t]).join('、')||'无',x.rats,x.pinDelta,x.channelDelta]]);
 modal('原生检查的故障对照',`<p>从同一份 10 微米试验副本重新导入。每次仅改变一条记录，分别检查并丢弃临时工程。表内均为编辑器回执。</p>
 ${gridTable(['对照条件','违规','类型','飞线','引脚差异','通道差异'],rows)}
 <p class="note">三种故障都能触发违规，逐脚核对网表却都显示零差异。物理断线和间距要看原生几何检查。极短线对照只评估读取范围。</p>
 <div class="buttons">${btn('length-info','','长度与方向对照','trace')}${btn('page','nets','查看图板核对','compare')}</div>`,true)
}
function injectionDetail(k){
 const x=D.injections[k],key=x.delta.keys[0]?.[1];
 const desc={clean:'从头导入交付归档，未改动任何记录。',open:'只改变步进脉冲线上一段直线的末端，缩短 5.08 毫米。两端各出现一项未连接，产生一条飞线。',touch:'在步进脉冲和电机使能网络之间放入一段临时测试线。实测三条间距报告均为零间距，包含同一焊盘的重复报告。',channel:'将一个已有的通道标识置空。引脚归网不变，图板通道出现一项差异。',short_line:'将原始极短记录延至约 20 微米并转为水平。可以直接按键读取，随后用独立试验区分方向与长度。'};
 modal(probeNames[k],`<p>${desc[k]}</p>
 ${propTable([['试验范围','独立副本，未交付故障版'],['变更记录',key||'无'],['原生违规',x.count],['执行失败',0],['引脚差异',x.pinDelta],['回执摘要',x.receipt]])}
 ${x.issues.length?gridTable(['类型','对象一','对象二'],x.issues.map(i=>['','',[probeRules[i.errorType],E(i.obj1||'整板'),E(i.obj2||'—')]])):''}
 <div class="buttons">${btn('injection-info','','返回故障对照','back','plain')}${k==='open'||k==='touch'?btn('probe-trace',k==='open'?key:'b001000000000067','定位未注入故障的原线','aim'):k==='short_line'?btn('short-info','','原始短线','aim'):''}</div>`,true)
}
function lengthInfo(){
 const x=D.probes,rows=x.values.slice().sort((a,b)=>a.shiftUm-b.shiftUm||a.measuredUm-b.measuredUm||b.diagonal-a.diagonal);
 modal('极短线的读取对照',`<p>同一条记录保留层、网络、线宽和原生键。分别沿 45° 与水平方向改变长度，另做平移对照。每次均重新打开独立副本。</p>
 ${gridTable(['方向','最长未读到 · 微米','最短读到 · 微米'],Object.entries(x.bounds).map(([k,v])=>['','',[k==='diagonal'?'45°':'水平',num(v.largestMissing,7),num(v.smallestFound,7)]]))}
 <p class="note warning">仅描述本机本工程的样点结果，不能据此设定通用阈值。原记录仍保留。直接按键读取和两种批量枚举的结果一致。</p>
 ${gridTable(['方向','长度 · 微米','起点平移','能否读取','直线数','违规'],rows.map(r=>['','',[r.diagonal?'45°':'水平',num(r.measuredUm,7),r.shiftUm?r.shiftUm+' 微米':'无',badge(r.found,'读到','未读到'),r.lines,r.violations]]))}
 ${btn('short-info','','查看原始几何','back')}`,true)
}
