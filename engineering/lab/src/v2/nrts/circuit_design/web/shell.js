'use strict';
const $=(s,node=document)=>node.querySelector(s), $$=(s,node=document)=>Array.from(node.querySelectorAll(s));
const E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=(v,d=4)=>typeof v==='number'?String(+v.toPrecision(Math.max(1,Math.floor(Math.log10(Math.abs(v)||1))+1+d))):String(v??'—');
const glyphs={
 grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 board:'M3 4h18v16H3z M6 8h4v4H6z M14 8h3 M14 11h4 M8 12v4h9 M17 15v2',
 sheet:'M3 5h5v4H3z M16 15h5v4h-5z M8 7h4v10h4 M7 13v6 M4 16h6 M15 7h6 M18 4v6',
 model:'M7 6l-5 6 5 6 M17 6l5 6-5 6 M14 3l-4 18',
 sim:'M3 4v16h18 M3 13h4l3-8 4 12 3-8 2 4h3',
 checks:'M12 2l8 3v7q0 6-8 10-8-4-8-10V5z M8 12l3 3 5-6',
 files:'M2 6h7l3 3h10v11H2z M3 6V4h7l3 3h6v2',
 plus:'M12 5v14 M5 12h14',minus:'M4 12h16',chev:'M9 5l7 7-7 7',
 help:'M12 22a10 10 0 1 1 0-20 10 10 0 1 1 0 20 M9 9a3 3 0 1 1 4 3q-1 .5-1 2 M12 17v.4',
 doc:'M5 2h9l5 5v15H5z M14 2v5h5 M8 12h8 M8 16h8',
 download:'M12 3v12 M7 10l5 5 5-5 M4 15v5h16v-5', close:'M5 5l14 14 M19 5L5 19',check:'M4 12l5 5L20 6',
 arrow:'M4 12h16 M13 5l7 7-7 7',back:'M20 12H4 M11 5l-7 7 7 7',menu:'M3 6h18 M3 12h18 M3 18h18',
 edit:'M14 5l5 5 M3 21l2-6L17 3q1-1 2 0l2 2q1 1 0 2L9 19z M13 21h8',
 net:'M3 3h5v5H3z M16 16h5v5h-5z M8 5h5v13h3 M13 9h7',
 part:'M5 5h14v14H5z M3 8h2 M3 12h2 M3 16h2 M19 8h2 M19 12h2 M19 16h2 M8 3v2 M12 3v2 M16 3v2 M8 19v2 M12 19v2 M16 19v2',
 fit:'M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6 M8 9h8v6H8z',alert:'M12 3L2 21h20z M12 9v5 M12 17v.2',
 open:'M14 4h6v6 M20 4L10 14 M10 5H4v15h15v-6', layers:'M2 8l10-5 10 5-10 5z M2 12l10 5 10-5 M2 16l10 5 10-5'
};
const ic=n=>`<i class="icon" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="${glyphs[n]||glyphs.doc}"/></svg></i>`;
const btn=(act,label,ico='',cl='btn')=>`<button type="button" class="${cl}" data-act="${act}" aria-label="${E(label)}">${ico?ic(ico):''}${E(label)}</button>`;
const chip=(label,cl='',ico='')=>`<span class="chip ${cl}">${ico?ic(ico):''}${E(label)}</span>`;
const box=(label,inside)=>`<section class="box">${label?`<div class="label">${E(label)}</div>`:''}${inside}</section>`;
const kv=(k,v,cl='')=>`<div class="kv"><span>${E(k)}</span><span class="${cl}">${E(v)}</span></div>`;
const figures=o=>`<div class="figures">${Object.entries(o).map(([k,v])=>`<div class="figure"><span>${E(k)}</span><b>${E(v)}</b></div>`).join('')}</div>`;
const band=arr=>`<div class="summaryBand">${arr.map(([k,v,u])=>`<div class="metric"><small>${E(k)}</small><b>${E(v)}</b><em>${E(u||'')}</em></div>`).join('')}</div>`;
const panel=(name,body,extra='')=>`<section class="panel"><div class="panelTitle"><span class="label">${E(name)}</span>${extra}</div>${body}</section>`;
const tabular=(head,rows)=>`<div class="scrollX"><table><thead><tr>${head.map(x=>`<th>${E(x)}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>`;
const dl=(key,file,text,cls='link',ico='download')=>`<a class="${cls}" href="cases/${encodeURIComponent(key)}${file?'/'+encodeURIComponent(file):'.zip'}" download="${E(file||key+'.zip')}">${ic(ico)}${E(text)}</a>`;
const tabs={board:'板图',sheet:'原理图',model:'设计模型',sim:'电气仿真',checks:'规则检查',files:'工程文件'};
const desc={
 A01:['两级运放','LMV358 · 自选增益','自主选取参数的两级交流耦合放大器'],
 A01G:['指定增益 16 倍','LMV358 · 16 倍目标','第二个独立需求，允许增益偏差 3%'],
 D06:['磁式编码器','AS5600 · 绝对角度','集成电路间总线，磁轴位于板中心'],
 M01:['四路模数转换','ADS1015 · 4 路单端','四路独立输入，外接控制器轮询'],
 D01:['与非门半加器','组合逻辑','两片四路与非门完成一位加法'],
 M02:['双阈值比较','模拟与数字接口','检测两个翻转电平及输出方向'],
 A02:['传感器低通','无源滤波','传感器信号的低通滤波与截止频率'],
 A03:['双通道缓冲','电压跟随器','高阻信号缓冲与输出隔离'],
 A04:['等阻分压','无源分压','等值电阻串和两个滤波输出'],
 A05:['双路低通','独立双路低通','两个不同截止频率，保留首轮退回原因'],
 M01X:['负载超限','ADS1015 · 反例','总线负载改为 100 皮法，保留其他设置'],
 M01R:['调阻复算','ADS1015 · 修订','保持 100 皮法负载，仅修改独立上拉电阻']
};
const groups=[['补充题复测',['A01','A01G','D06','M01']],['新需求验证',['A02','A03','A04','A05','D01','M02']],['拦截与修订',['M01X','M01R']]];
const getDesc=k=>desc[k]||[BUNDLE[k].design.title,'本次会话','本地生成的独立修订'];
const stateFor=x=>!x.host.eligible?chip('已拦截','red','alert'):x.native?.passed?chip('待复核','amber'):chip('仅本地候选','amber');
const normalTab=x=>x.boardSvg?'board':'checks';
let key,tab,x,sel=null,ruleStage='all',ruleIx=-1,sourceKind='source',markLine=0,query='',zoom=null,toastTimer,job=null;
function message(s){const t=$('#toast');t.textContent=s;t.classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.classList.remove('show'),3200)}
function go(where){
 $('#nav').classList.remove('visible');
 if(location.hash==='#'+where)draw();else location.hash=where;
}
function nav(){
 const recent=Object.keys(BUNDLE).filter(k=>!Object.hasOwn(desc,k)).reverse();
 const entries=recent.length?[['本次生成',recent],...groups]:groups;
 const all=Object.keys(BUNDLE).length;
 return `<div class="navtop"><span>设计项目</span><span class="mono dim">${all}</span></div><div class="navscroll">
 <button data-go="overview" class="navrow ${key==='overview'?'selected':''}">${ic('grid')}全部项目</button>
 ${entries.map(([g,keys])=>`<div class="navgroup">${g}<b>${keys.length.toString().padStart(2,'0')}</b></div>`+keys.filter(k=>BUNDLE[k]).map(k=>`<button data-go="${k}/${normalTab(BUNDLE[k])}" title="${E(BUNDLE[k].design.title)}" class="navrow ${key===k?'selected':''}"><span class="code">${E(k)}</span><span class="ellipsis grow">${E(getDesc(k)[0])}</span>${!BUNDLE[k].host.eligible?'<span class="fault">'+ic('alert')+'</span>':''}</button>`).join('')).join('')}
 </div><div class="navfoot"><div class="row"><span class="dot ${LIVE?'':'amber'}"></span><b>${LIVE?'本机设计服务':'离线浏览'}</b></div><small>${LIVE?'在线提案需单独确认，模型复算在本机执行。':'生成新电路请双击同目录的「启动设计.cmd」。'}</small>${btn('help','使用说明及术语','help','link')}</div>`;
}
function draw(){
 const [a,b]=(location.hash.slice(1)||'M01/board').split('/');
 const next=(a==='overview'||Object.hasOwn(BUNDLE,a))?a:'M01';
 if(next!==key){sel=null;ruleStage='all';ruleIx=-1;sourceKind='source';markLine=0;query=''}
 key=next;x=BUNDLE[key];tab=x?(Object.hasOwn(tabs,b)&&!(b==='board'&&!x.boardSvg)?b:normalTab(x)):'overview';
 const navtop=$('.navscroll')?.scrollTop||0;
 $('#nav').innerHTML=nav();
 const scroll=$('.navscroll'), here=scroll.querySelector('.navrow.selected');
 scroll.scrollTop=navtop;
 if(here&&scroll.clientHeight){
  const frame=scroll.getBoundingClientRect(), row=here.getBoundingClientRect();
  if(row.top<frame.top)scroll.scrollTop-=frame.top-row.top+6;
  else if(row.bottom>frame.bottom)scroll.scrollTop+=row.bottom-frame.bottom+6;
 }
 $('#top').innerHTML=`<button class="menuSmall" data-act="menu" aria-label="导航">${ic('menu')}</button><button data-go="overview" class="brand" title="NRTS（NeRd's Terminal System，工程工作台）"><span class="logo">NRTS</span><strong>电路自主设计</strong></button><span class="tech">0.4 &nbsp;/&nbsp; DESIGN WORKBENCH</span><span class="grow"></span>${x?`<button class="barBtn" data-act="request" aria-label="查看需求">${ic('doc')}<span>需求与假设</span></button><a class="barBtn" href="cases/${key}.zip" download="${key}.zip" aria-label="下载当前项目">${ic('download')}<span>导出项目</span></a>`:btn('help','使用说明','help','barBtn')}${btn('new','新建设计','plus','btn primary')}`;
 $('#crumb').innerHTML=`<button class="row" data-go="overview">${ic('grid')}全部项目</button>${x?`${ic('chev')}<span class="mono">${key}</span>${ic('chev')}<b>${tabs[tab]}</b>`:'<b> /　实测总览</b>'}<span class="grow"></span>${x?stateFor(x)+`<span class="stripe"></span><span class="trail" title="内容修订">${x.revision.slice(0,12)}</span>`:chip('本地快照')}`;
 $('#status').innerHTML=`<span>${LIVE?'127.0.0.1 · 本机服务':'离线副本'}</span><span class="optional">${x?E(x.handoff.condition):'可编辑工程 · 验证记录 · 模型交接'}</span><span class="grow"></span>${job?btn('job','查看生成进度','sim','barBtn'):''}<span class="optional">${x?'两端结论一致 '+x.checks.agreed+' / '+x.checks.checked:'OpenSysML 0.14.1'}</span><span>只读原件 · 未发布</span>`;
 if(!x){$('#screen').innerHTML=overview();return}
 const t=x.receipt?.repair?(key==='M01R'?'四路采集':x.design.title)+' · 调阻复算':key==='M01X'?'四路采集 · 负载超限':key==='A01G'?'LMV358 两级放大 · 16 倍':x.design.title;
 $('#screen').innerHTML=`<div class="desk"><div class="workarea"><div class="intro"><div class="caption"><h1>${E(t)}</h1><p>${E(getDesc(key)[1])}　/　${x.design.width} × ${x.design.height} 毫米　/　${x.boardSvg?'双层板':'未生成板图'}</p></div>${figures({'器件':x.info.parts,'引脚':x.info.ports,'网络':x.info.networks})}</div>
 <nav class="tabs">${Object.entries(tabs).filter(([k])=>k!=='board'||x.boardSvg).map(([k,label])=>`<button class="tab ${k===tab?'active':''}" data-go="${key}/${k}">${ic(k)}${label}${k==='checks'&&(x.checks.blockingFailed+x.checks.diagnosticFailed)?'<i class="flag"></i>':''}</button>`).join('')}</nav>
 <div class="contents"></div></div><aside class="inspect"></aside></div>`;
 zoom=null;
 const area=$('.contents');
 if(['board','sheet'].includes(tab)){area.innerHTML=canvas();setupCanvas()}
 if(tab==='model'){area.innerHTML=codeView();scrollCode()}
 if(tab==='sim')area.innerHTML=simulation();
 if(tab==='checks')area.innerHTML=rulesPanel();
 if(tab==='files')area.innerHTML=filesPanel();
 inspect();
 const active=$('.tab.active');if(active)active.parentNode.scrollLeft=Math.max(0,active.offsetLeft-active.parentNode.offsetLeft-15);
 document.title=`${key} · ${tabs[tab]} · 电路自主设计`;
}
function overview(){
 const entries=Object.entries(BUNDLE),good=entries.filter(([k,v])=>v.host.eligible);
 const sum=f=>good.reduce((a,[k,v])=>a+f(v),0);
 const order=[...Object.keys(BUNDLE).filter(k=>!desc[k]).reverse(),...groups.flatMap(g=>g[1])];
 return `<div class="overview"><div class="pagehead"><div><h1>设计与验证总览</h1><p>从逐脚模型到双层板。器件与网络仅统计已出图项目，包含独立修订。</p></div>
 ${figures({'已出图':good.length,'器件':sum(v=>v.info.parts),'布通网络':sum(v=>v.geometry.connected),'已拦截':entries.length-good.length})}</div>
 <div class="blocktitle"><div class="label">补充测试的三类电路</div><small class="dim">点击项目进入板图</small></div>
 <div class="cards">${['A01G','D06','M01'].filter(k=>BUNDLE[k]).map(k=>{
 const v=BUNDLE[k],art=v.boardSvg||v.sheetSvg;
 return `<a class="card" href="#${k}/${normalTab(v)}"><div class="hd"><span class="key">${k}</span><span class="grow">${E(getDesc(k)[1])}</span>${ic('open')}</div><div class="art">${art.replaceAll('minorGrid',k+'grid').replaceAll('hold',k+'hold')}</div>
 <div class="pad"><h2>${E(v.design.title)}</h2><p>${E(getDesc(k)[2])}</p></div><div class="stat"><span><b>${v.info.parts}</b> 件</span><span><b>${v.info.ports}</b> 脚</span><span><b>${v.simulate.checks.length}</b> 条电气约束</span></div></a>`}).join('')}</div>
 <div class="blocktitle"><div class="label">本地项目台账</div><span class="mini dim">原生违规合计含原理图与板图</span></div>
 <section class="panel">${tabular(['编号','设计','器件','接线 / 全脚','布通 / 网络','电气约束','原生违规','诊断异常','状态'],order.filter(k=>BUNDLE[k]).map(k=>{
 const v=BUNDLE[k],g=v.geometry,n=v.native?.summary;
 return `<tr data-go="${k}/${normalTab(v)}" tabindex="0"><td class="mono">${k}</td><td><b>${E(v.design.title)}</b>${v.receipt?.repair?' · 调阻':k==='M01X'?' · 超限':''}</td><td>${v.info.parts}</td><td>${v.info.connectedPins} / ${v.info.ports}</td><td>${g?g.connected+' / '+g.totalNets:'未执行'}</td><td>${v.simulate.checks.length||'未覆盖'}</td><td class="${n&&!n.board&&!n.schematic?'ok':''}">${n?n.board+n.schematic:'未执行'}</td><td class="warn">${n?v.checks.diagnosticFailed:'—'}</td><td>${stateFor(v)}</td></tr>`}).join(''))}</section>
 <div style="margin-top:14px" class="callout">原生跨图比较试验接口产生了差异。独立导出的原理图网表和板图网表另与系统模型逐脚比对。查阅各项目的「规则检查」可查看两组结果。工程均保留人工复核状态。</div></div>`;
}
