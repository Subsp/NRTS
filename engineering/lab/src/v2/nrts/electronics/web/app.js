function sizePanels(){
 const body=document.body;
 for(const [a,b] of Object.entries({noLeft,noRight,largeChat,collapsed,expandedBottom}))body.classList.toggle(a,b);
 if(resultsHeight>0&&!collapsed&&!expandedBottom)body.style.setProperty('--manual',Math.min(resultsHeight,innerHeight*.56)+'px');else body.style.removeProperty('--manual');
}
function render(){
 sizePanels();tree();renderTabs();toolsBar();renderCanvas();bottom();renderChat(true);status();$('tip').hidden=true;
}
function menu(button,k){
 const p=$('popup'),r=button.getBoundingClientRect();
 const groupItems={
   project:[['整板检查','page','board','board'],['样本核验','page','survey','folder'],['资料来源','table','source','doc']],
   files:[...(D.exports?[['试验副本','download','board','board'],['完整交接包','download','study','handoff']]:[]),['交接数据','download','packet','download'],['接口规范','download','schema','doc'],['连接映射','download','crosswalk','node'],['原生变更记录','download','delta','compare'],['智能体回执','download','agent','chat'],['样本核验表','download','survey','folder']],
   views:[...Object.entries(pages).map(([n,[t,i]])=>[t,'page',n,i]),['工程导航','toggle-left','','sidebar'],['工程对话','toggle-right','','chat']],
   checks:[['四阶段对比','table','summary','compare'],['原理图警告','table','findings','warn'],['模型约束','page','rules','sliders'],...(D.injections?[['故障对照','injection-info','','trace']]:[]),['未枚举短线','short-info','','pin'],['互锁对照','page','events','timing'],['交接条件','review-issues','','handoff']],
   help:[['操作说明','instructions','','info'],['实测调用原文','transcript','','chat'],['术语与缩写','terms','','book'],['如何启动对话','launch-help','','plug'],['关于本次试验','about','','board']],
   phases:phases.map(x=>[names[x]+' · '+D.reports[x].count+' 项','phase',x,'board']),
   layers:layersOrder.map(k=>[layerNames[k]+(k==='15'?' · 重算后':''),'layer',k,S.layers[k]?'tick':'layers'])
 };
 groupItems.all=[...groupItems.views,...groupItems.files,...groupItems.help];
 p.innerHTML=groupItems[k].map(([t,a,x,i])=>btn(a,x,E(t),i,'','',`role="menuitem"`)).join('');
 p.hidden=false;p.style.left=Math.max(8,Math.min(innerWidth-p.offsetWidth-9,r.left))+'px';p.style.top=Math.max(6,r.bottom+p.offsetHeight+4>innerHeight?r.top-p.offsetHeight-4:r.bottom+4)+'px'
}
const glossary=[
 ['NRTS','NeRd’s Terminal System，工程工作台'],['EDA','Electronic Design Automation，电子设计自动化'],['DRC','Design Rule Check，设计规则检查'],
 ['SysML v2','Systems Modeling Language Version 2，系统建模语言第二版'],['OpenSysML','开源系统建模语言运行时，本次作为工程管理侧的独立读取与求值工具。'],
 ['PCB','Printed Circuit Board，印制电路板'],['USB','Universal Serial Bus，通用串行总线'],['CC','Configuration Channel，配置通道'],
 ['ADC','Analog-to-Digital Converter，模数转换器'],['GND','Ground，电路地'],['SHA-256','Secure Hash Algorithm 256-bit，256 位安全散列算法'],
 ['JSON','JavaScript Object Notation，JavaScript 对象表示法'],['模型内标识','OpenSysML 转换产生的本地标识，仅适用于本输入摘要。'],
 ['原图代号','J9、U1 等为器件位号。USB_5V、USB_CC1 和 nEN 等为原图网络名，保留大小写。']
];
const modals={
 'instructions':()=>modal('操作说明',`<h3>追到原件</h3><p>选择整板上的器件、焊盘或走线，右侧显示对象信息。点击下方的问题行，可回到对应检查阶段。用导航栏搜索器件号或网名。</p>
 <h3>查看图面</h3><p>滚轮缩放，拖动平移。放大后可见引脚编号。定位孔局部图按实际坐标绘制，红虚线表示原始中心线，浅黄色范围表示定位孔所需净距。</p>
 <h3>验证范围</h3><p>真实归档包含 4 个铜层。顶层、内层走线和底层默认可见。接地覆铜仅在重算后提供图面。图面用于定位，判定以原生工具回执为准。</p>${propTable([[' / ','搜索功能、器件和网络'],['Esc','关闭弹窗或清除选择'],['Alt + ←','返回上一步'],['0','适应窗口'],['+ / −','缩放版图']])}`),
 'terms':()=>modal('术语与原图代号',propTable(glossary)),
 'launch-help':()=>modal('工程对话',`<p>单文件页面可离线查阅实测依据。若要发起新的智能体调查，解压完整运行包，双击 <b>打开工作台.cmd</b>。</p><p>本机版有“查阅回执”和“新建隔离试验”两个入口。选择后输入目标，再点发送。打开页面、筛选和缩放均不会自动调用模型。</p><p>请勿在问题中写入敏感原文。联网发送本次问题和去标识的测量汇总。查阅模式还会附带近期问答。本机工具只处理指定版本的临时副本。</p>${btn('transcript','','查看实测调用','history')}`),
 'about':()=>modal('关于本次试验',`<p><b>NRTS（NeRd's Terminal System，工程工作台）</b></p><p>四工位虚拟台架 · Rainlily R1.2。本次基于提交 ffc77f4 在独立副本开发。没有变更工作仓库或 F 盘原件。</p>${propTable([['原生检查',D.study.client],['工作台求值','sysmlv2 '+D.study.identity.current.version],['接收端求值','OpenSysML '+D.study.identity.receiver.version],['输入记录',D.delta.sourceRows],['候选摘要',D.delta.candidate],['交接摘要',D.submission]])}<p>试验通过不等于生产批准。系统检查、工程评审和实物验证各自保留独立结论。</p>`),
 'manager-info':()=>modal('接入工程管理',`<p>本机已经核验提交包。项目、分支、提交和根元素由工程管理端提供，当前没有连接远端。</p>
 <h3>接收方需要核对什么</h3><p>在读取回执前后各取一次当前项目上下文，校验构型、修订、工况、需求和输入快照。逐条匹配完整限定名与有序端点摘要。版本变化或漏掉连接时，停止生成挂接记录。</p>
 ${propTable([['申请号',D.submission],['连接数',D.mapping.edges+' 条'],['输入快照',D.packet.DesignBasis.snapshot],['接收状态','待人工评审，不能写入或发布']])}
 <div class="buttons">${btn('download','context','上下文规范','download')}${btn('download','attachment','挂接记录规范','download')}</div>
 <p class="footnote">完整运行包提供工程管理接口文档、只读接收函数和本地演示。演示中的工程标识仅供测试。</p>`),
 'compare-docs':()=>{
  const t=D.compared,labels={ids:'原理图与版图',reverse:'版图与原理图','same-board':'版图自身','same-sch':'原理图自身','ids-board-active':'切回版图后再比较'};
  modal('原生跨图比较对照',`<p>检查同一份副本。交换输入后，空白项仍落在版图一侧。单独导出引脚和分网清单没有复现该差异。</p>
  ${gridTable(['输入顺序','差异数','左侧空白','右侧空白'],Object.entries(labels).map(([k,v])=>['','',[v,t.modes[k].count,t.modes[k].blankLeft,t.modes[k].blankRight]]))}
  <p class="note warning">另试原生文档文件与文档标识的 ${t.filesUnavailable} 种组合，比较器均未返回有效网表。不能将失败当作零差异，也不能将 44 条报告解释为 44 条物理断线。</p>
  ${propTable([['对照回执摘要',t.receipt]])}`,true)
 },
 'injection-info':()=>injectionInfo(),
 'review-issues':()=>modal('待人工裁决',`<p>交接范围仅限本机资料复核，未授权写入或发布。</p><div class="reviewNotes">${notes.map(([a,b,c,d])=>btn(c,d,`<div><b>${E(a)}</b><span>${E(b)}</span></div>${ic('next')}`)).join('')}</div>`),
 'event-info':()=>modal('历史互锁依据',`<p>按每条存档事件的原始次序检查，两路使能初态取关闭。每次写入后，电机使能与泵使能之和必须不大于一。</p>${propTable(Object.entries(D.profile.history.sourceLines).map(([k,lines])=>[k,'第 '+lines.join('、')+' 行']))}
 <p>修订版引脚摘录在开泵分支先撤电机使能，再开泵。旧版记录在第 2,050 毫秒存在反向次序。镜像和实板均未在本轮执行。</p>
 ${propTable(Object.entries(D.profile.history.versions).map(([k,r])=>[k+'镜像摘要',r.image]))}${btn('model-file','InterlockStudy','查看互锁断言','doc')}`),
 'input-info':()=>modal('探头输入的试验假设',`<p>串联电阻 R10 的原图值为 1 千欧，下拉电阻 R11 为 1 兆欧，均有 1% 公差。滤波电容 C13 为 10 纳法。</p><p>按理想源且采样输入阻抗足够高计算。串阻取上限，下拉电阻取下限。直流衰减等于串联电阻除以两电阻之和。</p>
 <p>时间常数以串联电阻上限乘电容上限保守估算。电容上浮 20%、衰减上限 0.15% 和时间常数上限 15 微秒均为本次试验假设。</p>
 ${propTable(Object.entries(D.profile.filter.measured.valueLines).map(([r,v])=>[r,'归档第 '+v+' 行']))}${btn('model-file','InputStudy','查看试算断言','doc')}`),
 'instance-info':()=>modal('不指定实例数量的对照',`<p>同一反例，工作台给出未定，OpenSysML 给出不满足。未把它算入 66 次一致判定。</p><pre>${E(D.negative)}</pre><p>交付模型显式声明单实例。对未定或冲突结果不自动选取通过一方。</p>`),
 'short-info':()=>{const x=D.art.shortLine;modal('未枚举短线',`<p>该线在原始归档和试验副本中均存在，编辑器常规枚举与按键读取均未返回它。保留原始记录。</p>
 ${propTable([['网络',x.stored.net],['线段键',x.stored.key],['过孔键',x.via],['线长',num(x.stored.lengthMm,7)+' 毫米'],['含线宽的外缘半径',num(x.outerRadiusMm,6)+' 毫米'],['钻孔半径',num(x.holeRadiusMm,6)+' 毫米']])}<p>${E(x.scope)}</p>${btn('short-locate','','在板上定位','aim')} ${D.probes?btn('length-info','','长度与方向对照','trace'):''}`)},
 'length-info':()=>lengthInfo(),
 'examples':()=>modal('选择一个问题',`<div class="reviewNotes">${(mode==='review'?['为什么板级检查为零，仍不能发布？','比较原始和试验副本，看定位孔还有多少留量。','为什么每毫秒取一次快照看不到互锁重叠？','把输入串联电阻假设为 1500 欧姆，衰减和时间常数还满足试验限值吗？']:['从原始设计重新检查，在临时副本消除违规，额外留 10 微米。只补空白通道，重开验证并检查系统断言。','试算定位孔多留 30 微米是否可行。如果没有组合，就停在试算并说明边界。']).map(t=>btn('question',t,`<span>${E(t)}</span>${ic('next')}`)).join('')}</div>`)
};
function clearFocus(){
 S.inspector=null;S.ref='';S.net='';S.pin='';S.issue=-1;S.selected='';S.traceOnly=false;S.detailFilter='all';
 if(S.page==='board')S.table='summary';render()
}
function getExport(k){
 const item=D.exports?.[k];
 if(item?.b64){
    const bytes=Uint8Array.from(atob(item.b64),x=>x.charCodeAt(0));
    const binary=/^(board|study)(20)?$/.test(k);
    const url=URL.createObjectURL(new Blob([bytes],{type:binary?'application/zip':'application/json'}));
    const a=document.createElement('a');a.href=url;a.download=item.name;document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),5000);return
 }
 const map={packet:['submission.json',D.packet],crosswalk:['crosswalk.json',D.crosswalk],agent:['agent.json',D.agent],delta:['changes.json',D.delta],survey:['sample-results.json',D.survey],schema:['schema.json',D.schema]};
 if(k.startsWith('model-'))return download(k.slice(6)+'.sysml',modelText(k.slice(6)),'text/plain');
 if(D.contracts?.[k])return download(k+'.schema.json',D.contracts[k]);
 if(!map[k])return;download(...map[k])
}
function switchTable(k){
 if(S.page!=='board'&&baseTabs.includes(k)&&!panels[S.page]?.includes(k)&&S.page!=='rules'&&k!=='source')showPage('board');
 tableSelect(k)
}
function execAction(a,k,b){
 if(a!=='menu'&&a!=='layers-menu')$('popup').hidden=true;
 if($('modal').open)$('modal').close();
 if(modals[a])return modals[a]();
 switch(a){
  case 'home':remember();S.page='board';S.phase='Candidate';fit(false);S.table='summary';clearFocus();break;
  case 'back':restore();break;
  case 'menu':menu(b,k);break;
  case 'layers-menu':menu(b,'layers');break;
  case 'page':showPage(k);break;
  case 'group':if(openGroups.has(k))openGroups.delete(k);else openGroups.add(k);tree();break;
  case 'close-page':{const pos=pagesOpen.indexOf(k);pagesOpen=pagesOpen.filter(x=>x!==k);if(S.page===k)showPage(pagesOpen[Math.max(0,pos-1)]||'board');else renderTabs();break}
  case 'toggle-right':noRight=!noRight;if(innerWidth<=1000&&!noRight)noLeft=true;sizePanels();renderTabs();break;
  case 'toggle-left':noLeft=!noLeft;if(innerWidth<=1000&&!noLeft)noRight=true;sizePanels();renderTabs();break;
  case 'wide-chat':largeChat=!largeChat;sizePanels();break;
  case 'toggle':S[k]=!S[k];renderCanvas();toolsBar();break;
  case 'mode':panMode=k==='pan';toolsBar();renderBoard();break;
  case 'phase':gotoStage(k);break;
  case 'phase-chat':remember();S.page='board';S.phase=k;S.selected='';S.net='';S.ref='';S.pin='';S.traceOnly=false;S.issue=-1;fit(false);S.table='summary';S.inspector={type:'run'};render();break;
  case 'layer':if(S.page!=='board')showPage('board');if(k==='15'&&S.phase==='Source'){toast('接地覆铜图面仅在重算后提供。请选择覆铜、避让或副本。');break}
   S.layers[k]=!S.layers[k];tree();renderBoard();break;
  case 'fit':fit();break;
  case 'zoom':zoom(+k>0?1.35:1/1.35);break;
  case 'zone':selectZone(+k);break;
  case 'net':pickNet(k);break;
  case 'part':pickPart(k);break;
  case 'probe-trace':{const t=D.plot.traces[k];if(!t)break;S.page='board';S.phase='Candidate';S.layers[t[3]]=true;pickTrace(k);focusXY((t[0][0]+t[1][0])/2,(t[0][1]+t[1][1])/2,3.5);render();break}
  case 'injection-detail':injectionDetail(k);break;
  case 'short-locate':{let x=D.art.shortLine.stored;S.page='board';pickTrace(x.key);focusXY(...x.endpoints[0],43);render();break}
  case 'clear-focus':clearFocus();break;
  case 'choose-end':chooseEnd(k);break;
  case 'route-zone':S.zone=+k;showPage('routes');break;
  case 'margin':S.extra=+k;renderRoutes();break;
  case 'net-mode':S.netMode=k;S.ref='';S.pin='';S.table='pins';render();break;
  case 'role':S.role=k;S.link=source.links.findIndex(x=>k==='all'||x.kind===k);S.inspector=null;render();break;
  case 'link':{const old=one('.sceneContent').scrollTop;S.link=+k;S.inspector={type:'link',key:S.link};S.table='model';render();one('.sceneContent').scrollTop=old;break}
  case 'link-info':linkInfo(+k);break;
  case 'tick':S.tick=+k;S.inspector={type:'event'};S.table='events';render();break;
  case 'resistance':S.ohms=+k;renderInput();bottom();break;
  case 'rule-mode':S.ruleMode=k;renderRules();break;
  case 'sample-filter':{
   S.sampleFilter=k;
   const list=sampleRows();
   if(!list.some(x=>x.i===S.caseNo))S.caseNo=list[0]?.i??0;
   S.inspector={type:'sample',key:S.caseNo};S.table='sample';render();break}
  case 'sample':{const old=one('.sceneContent').scrollTop;S.caseNo=+k;S.inspector={type:'sample',key:+k};S.table='sample';render();one('.sceneContent').scrollTop=old;break}
  case 'sample-info':sampleInfo(+k);break;
  case 'table':switchTable(k);break;
  case 'summary-row':selectSummary(k);break;
  case 'issue-row':pickIssue(+k);break;
  case 'warning':issueWarning(+k);break;
  case 'op':selectOp(+k);break;
  case 'rule-detail':ruleInfo(k);break;
  case 'fold-detail':collapsed=!collapsed;expandedBottom=false;sizePanels();bottom();break;
  case 'expand-detail':expandedBottom=!expandedBottom;collapsed=false;sizePanels();bottom();break;
  case 'source-info':modal(filename(k),propTable([['文件',k],['修订',source.scope['设计版本']],['依据',source.scope['依据类型']],['输入摘要',source.files[k]],['读取范围','F 盘只读快照']])+`<p>源文件仅由本机按名称和完整摘要复核。交接包中保留模型与测量依据。</p>`);break;
  case 'model-file':modal(k+'.sysml',`<div class="buttons">${btn('download','model-'+k,'保存模型','download')}</div><pre class="code">${E(modelText(k))}</pre>`,true);break;
  case 'field-detail':{const f=D.fieldTests[k];modal('独立字段对照',`<p>从定位孔避让后仍有一项网表错误的工程开始，分别创建隔离副本。</p>${propTable([['变更类型',f.field||'原生全量同步'],['板级违规',f.count],['逐脚差异',f.pinDelta],['通道差异',f.channelDelta],['回执摘要',f.receipt]])}<h3>受影响的记录类型</h3><pre>${E(JSON.stringify(f.delta,null,2))}</pre>`);break}
  case 'object':modal(handTitles[handNames.indexOf(k)],`<p>${E(k)} · 交接契约 1.0.0</p><pre>${E(JSON.stringify(D.packet[k],null,2))}</pre>`,true);break;
  case 'download':getExport(k);break;
  case 'agent-home':noRight=false;S.inspector=null;sizePanels();renderChat(true);renderTabs();break;
  case 'receipt':receiptDetail(+k);break;
  case 'transcript':transcript(k||'primary');break;
  case 'archived-receipt':{const [tag,n]=k.split('-');receiptDetail(+n,tag==='primary'?agent:D.sessions[tag],tag);break}
  case 'live-receipt':{const [i,n]=k.split('-').map(Number);receiptDetail(n,liveMessages[i].r);break}
  case 'live-display':focusLive(+k);break;
  case 'mode-query':if(!busy){mode=k;composer()}break;
  case 'question':draft=k;composer();$('ask')?.focus();break;
  case 'ask':submit();break;
  case 'cancel':if(running)request('cancel',{id:running}).then(()=>toast('已请求停止，正在关闭当前工具会话。')).catch(()=>toast('无法联系本机服务。'));break;
  case 'dismiss':break;
 }
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-do]');
 if(!b||b.disabled){if(!e.target.closest('#popup'))$('popup').hidden=true;return}
 execAction(b.dataset.do,b.dataset.val||'',b)
});
document.addEventListener('input',e=>{
 const t=e.target;if(t.id==='search')tree();
 if(t.id==='extra')$('extraValue').textContent=t.value+' 微米';
 if(t.id==='ask')draft=t.value
});
document.addEventListener('change',e=>{
 const t=e.target,v=t.value;
 if(t.id==='extra'){S.extra=+v;renderRoutes();$('extra')?.focus({preventScroll:true})}
 if(t.id==='modelSelect'){S.model=v;S.ruleMode='all';S.table='model';render()}
 if(t.id==='networkSelect'){S.net=v;S.ref='';S.pin='';S.inspector={type:'net',key:v};render()}
 if(t.id==='ohms'){S.ohms=+v;renderInput();bottom()}
 if(t.id==='detailFilter'){S.detailFilter=v;bottom()}
});
document.addEventListener('keydown',e=>{
 const t=e.target;
 if(e.isComposing)return;
 if(e.key==='Escape'){
  if($('modal').open)return;
  if(!$('popup').hidden){$('popup').hidden=true;return}
  if(t.id==='search'){t.value='';tree();return}
  if(!t.matches('input,textarea,select'))clearFocus();
  return
 }
 if(t.id==='ask'&&e.key==='Enter'&&!e.shiftKey){e.preventDefault();submit();return}
 if(t.matches('input,textarea,select'))return;
 if((e.key==='Enter'||e.key===' ')&&t.matches('[data-do]:not(button)')){e.preventDefault();execAction(t.dataset.do,t.dataset.val,t);return}
 if($('modal').open)return;
 if(e.altKey&&e.key==='ArrowLeft'){e.preventDefault();restore();return}
 if(e.key==='/'){e.preventDefault();noLeft=false;sizePanels();renderTabs();$('search').focus()}
 if(S.page==='board'&&!e.ctrlKey&&!e.metaKey){
  if(e.key==='0')fit();if(['=','+','-'].includes(e.key))zoom(e.key==='-'?.75:1.33)
 }
});
let dragSplit=null;
$('split').addEventListener('pointerdown',e=>{dragSplit=e.clientY+$('evidence').offsetHeight;$('split').setPointerCapture(e.pointerId);collapsed=expandedBottom=false});
$('split').addEventListener('pointermove',e=>{if(dragSplit){resultsHeight=A(dragSplit-e.clientY,112,innerHeight*.56);sizePanels()}});
for(const x of ['pointerup','pointercancel'])$('split').addEventListener(x,()=>dragSplit=null);
$('split').addEventListener('keydown',e=>{if(['ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();collapsed=expandedBottom=false;resultsHeight=A($('evidence').offsetHeight+(e.key==='ArrowUp'?20:-20),112,innerHeight*.56);sizePanels()}});
let compactWidth=innerWidth<=1000;
if(compactWidth){noRight=true;noLeft=true}
if(innerWidth<1280&&innerWidth>1000)noLeft=true;
addEventListener('resize',()=>{
 if((innerWidth<=1000)!==compactWidth){compactWidth=innerWidth<=1000;noLeft=noRight=compactWidth}
 sizePanels();renderTabs()
});
render();
