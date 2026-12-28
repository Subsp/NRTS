function pageKey(){
 let id=location.hash.substring(1).split('?')[0];return navflat.some(k=>k.id===id)?id:'board'
}
function switchTo(id){
 if(pageKey()===id)render();else location.hash=id;
}
function dispatch(k,v){
 let n=Number(v);
 if(k.startsWith('proof')){return actionProof(k,v)}
 if(k==='benchCase'){const [view,id]=v.split(':');sel[view]=Number(id);sel.frequency=0;switchTo(view);return}
 if(k==='visit'){switchTo(v);return}
 if(k==='searchNow'||k==='resetSearch'){sel.search=k==='searchNow'?$('query').value:'';if(k==='resetSearch')sel.filter='';sel.row=-1;sel.page=0;render();return}
 if(k==='gotoDoc'){
   sel.doc=v;sel.pack=D.docs[v].n;sel.mode=0;sel.search='';sel.filter='';sel.row=0;sel.page=0;switchTo('native');return
 }
 if(k==='lookup'){
   const v1=String(v).split(':');sel.doc=v1[0];sel.pack=D.docs[sel.doc].n;sel.mode=0;sel.search='';sel.filter='';sel.row=Number(v1[1]);sel.page=Math.floor(sel.row/24);switchTo('native');return
 }
 if(k==='pack'){sel.doc=D.projects[n-1].docs[0]}
 if(k==='doc'||k==='mode'||k==='pack'){sel.search='';sel.filter='';sel.row=0;sel.page=0}
 if(k==='filter'){sel.row=0;sel.page=0}
 if(k==='diff'){sel.diffRow=0}
 if(k==='page'){sel.row=-1}
 sel[k]=['doc','search','filter'].includes(k)?v:n;
 render(k==='row'||k==='diffRow'||k==='project')
}
async function render(freeze=false){
 let now=++drawno;
 page=pageKey();document.body.classList.remove('open');
 const meta=navflat.find(v=>v.id===page);
 $('where').innerHTML=ic('folder')+'电路验证'+ic('next')+meta.g+ic('next')+'<b>'+meta.title+'</b>';
 $('tag').innerHTML=`<span class="barMark"></span> R1.2 &nbsp; / &nbsp; ${String(navflat.indexOf(meta)+1).padStart(2,'0')}`;
 $('bottom').textContent=meta.title+'　 /　'+({board:'58 个器件　·　44 个网络　·　82 个过孔',width:'原值与收紧试验　·　逐线核对',route:'每阶段核对 1,506 对几何对象',native:'完整记录　·　支持按对象标识检索',digital:'数字事件仿真　·　11 组用例',analog:'标称与容差组合　·　63 个输入网络',mixed:'混合信号读出　·　20 组用例',inspect:'两种差异方向分列',inventory:'19 个原始工程　·　121 份检查回执',review:'本地模拟接收端　·　未连接远端',probe:'两轮独立导入　·　每轮 117 条测试线'}[page]||'只读复核');
 for(let a of document.querySelectorAll('#nav a')){a.classList.toggle('active',a.getAttribute('href')==='#'+page)}
 if(page==='proof')$('bottom').textContent='模型断言　 /　逐条读取属性、单位和关系式　·　不计未实例化的定义';
 if(page==='summary')$('bottom').textContent='三类电路总览　 /　38 组用例　·　全部符合各自的预期';
 let sc=document.querySelector('.tableWrap')?.scrollTop||0;
 let content=await ({board:boardPage,width:flexPage,route:routePage,summary:summaryPage,proof:proofPage,digital:digitalPage,analog:analogPage,mixed:mixedPage,native:nativePage,probe:probePage,inspect:inspectPage,inventory:inventoryPage,review:reviewPage})[page]();
 if(now!==drawno)return;
 $('doc').innerHTML=content;
 if(freeze&&document.querySelector('.tableWrap'))document.querySelector('.tableWrap').scrollTop=sc;
 const block=document.querySelector('.tableWrap'),act=block?.querySelector('.active');
 if(act&&!freeze){
   const view=block.getBoundingClientRect(),pos=act.getBoundingClientRect();
   if(pos.bottom>view.bottom-2||pos.top<view.top+24)block.scrollTop=Math.max(0,pos.top-view.top-view.height*.38)
 }
 document.title=meta.title+' · 统一规则工作台';
 document.body.dataset.page=page;
 document.body.dataset.rendered=String(now);
}
$('nav').innerHTML=navs.map(([g,links],k)=>`<div class="railgroup"><div class="grouptitle"><span class="groupindex">0${k+1}</span>${g}</div>${links.map(([id,t,icon,n])=>`<a href="#${id}">${ic(icon)}${t}${n?'<span class="navnum">'+n+'</span>':''}</a>`).join('')}</div>`).join('');
$('menu').innerHTML=ic('menu');$('railicon').innerHTML=ic('panel');$('lock').innerHTML=ic('lock')+'原件只读';
$('railbottom').innerHTML=`<div class="line">${ic('inspect')}双工具核验</div><p>${num(F(D.audit.summary.checked))} 条断言结果一致</p><p>包含命中规则的反例</p>`;
$('guide').innerHTML=ic('book')+'资料与术语';$('export').innerHTML=ic('download')+'导出数据';
$('menu').onclick=()=>document.body.classList.toggle('open');
$('quit').onclick=()=>$('manual').close();
$('guide').onclick=()=>$('manual').showModal();
$('text').innerHTML=`<h3>工程与规则</h3>
<p>NRTS（NeRd's Terminal System，工程工作台）在本次试验中调用设计工具，记录操作并核验结果。SysML v2（Systems Modeling Language Version 2，系统建模语言第二版）保存系统设计、规则与判定。DRC（Design Rule Check，设计规则检查）检查布局、电气连接及原理图。PCB（Printed Circuit Board，印制电路板）图形仍由原生编辑器保存。</p>
<p>设计绑定、数字时序、模拟滤波和电桥读出都来自 F 盘 Rainlily R1.2 四工位台架资料。其余工程主要用于验证规则导入和原生回执。图面为重绘的实际坐标、仿真日志与判定，没有硬件实测。所有模型和记录保存在本地，工程管理接口只使用测试身份。</p>
<h3>单位与信号名</h3>
<p>1 密耳（mil，千分之一英寸）等于 0.0254 毫米。模型中的 mm（millimetre，毫米）、s（second，秒）、V（volt，伏特）、F（farad，法拉）及 ohm（欧姆）均为单位符号。板内网络名和器件位号保留原档拼写。</p>
<p>STEP（Step Pulse，步进脉冲）、DIR（Direction，方向）、nEN（Active-Low Enable，低有效使能）和 WAKE（Wake，唤醒）控制步进驱动。HX_SCK（Serial Clock，串行时钟）与 HX_DOUT（Data Output，数据输出）对应称重芯片时钟和数据。SOIL_AO（Analog Output，探头模拟输出）通过滤波后进入 SOIL_ADC（Analog-to-Digital Converter，模数转换器输入）。</p>
<h3>如何查证</h3>
<p>点击左侧页面或表格行查看具体对象。原生记录页支持按规则和标识筛选。导出数据保存当前所选范围。完整的模型、输入电路、仿真边沿、接收端契约和差异清单位于归档包。模型链接依赖相邻目录，建议解压后打开。</p>
<p>判断依据见 <a href="测试报告.md" target="_blank" rel="noopener">测试报告</a>、<a target="_blank" rel="noopener" href="https://www.omg.org/spec/SysML/2.0/Language/PDF#page=160">系统建模语言规范</a>、<a target="_blank" rel="noopener" href="https://prodocs.lceda.cn/cn/pcb/design-design-rule/">编辑器规则说明</a>、<a href="https://www.ti.com/lit/ds/symlink/drv8825.pdf#page=7" target="_blank" rel="noopener">DRV8825 时序</a>、<a href="https://www.st.com/resource/en/application_note/an2834-how-to-optimize-the-adc-accuracy-in-the-stm32-mcus-stmicroelectronics.pdf" target="_blank" rel="noopener">模拟采样说明</a>、<a href="https://datasheet.lcsc.com/lcsc/Avia-Semicon-Xiamen-HX711_C43656.pdf#page=3" target="_blank" rel="noopener">HX711 接口</a>及 <a href="https://cdn.sparkfun.com/assets/e/5/f/5/6/TAL220B.pdf" target="_blank" rel="noopener">TAL220B 传感器</a>。</p>`;
$('export').onclick=()=>{
 const content={title:caption,source:D.audit.indexDigest,scope:page,releaseAllowed:false,payload:exportData};
 const url=URL.createObjectURL(new Blob([JSON.stringify(content,null,2)],{type:'application/json'}));
 const a=document.createElement('a');a.href=url;a.download=caption+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
};
document.addEventListener('click',e=>{
 const target=e.target.closest('[data-action]');
 if(target&&!e.target.closest('a')&&!target.disabled)dispatch(target.dataset.action,target.dataset.value);
 if(e.target.closest('#nav a'))document.body.classList.remove('open');
});
document.addEventListener('change',e=>{if(e.target.dataset.change)dispatch(e.target.dataset.change,e.target.value)});
document.addEventListener('keydown',e=>{
 if(e.key==='Enter'&&e.target.matches('tr.action'))e.target.click();
 if(e.key==='Escape')document.body.classList.remove('open');
 if(e.key==='Enter'&&e.target.id==='proofText'){e.preventDefault();actionProof('proofSearch','')}
 if(e.key==='Enter'&&e.target.id==='query'){e.preventDefault();sel.search=e.target.value;sel.row=-1;sel.page=0;render()}
});
window.addEventListener('hashchange',()=>{window.scrollTo(0,0);render()});
render().catch(e=>{$('doc').textContent='当前页面加载失败。'+e.message;throw e});
