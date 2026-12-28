const modal=$('#modal');
function pop(title,html,wide=false){
 modal.className=wide?'wide':'';modal.innerHTML=`<div class="modalTitle"><strong>${E(title)}</strong><button data-act="close" aria-label="关闭">${ic('close')}</button></div><div class="overlay">${html}</div>`;
 if(!modal.open)modal.showModal();$('.overlay',modal).scrollTop=0
}
function help(){
 pop('使用说明与术语',`<h3>从需求到工程</h3>
 <p>双击「启动设计.cmd」进入本机服务。按「新建设计」输入可公开的低压电路需求，确认后才会联网。仅浏览已有电路可直接打开离线网页。</p>
 <p>从「设计模型」编辑副本可在本机重算。直接点击板图焊盘、走线或原理图的网络标号，右侧可查器件和引脚。点击引脚旁的代码图标，可定位至模型原文。</p>
 <p>外部软件在本机执行。若缺少模型内核、仿真器或原生编辑器，会显示缺失原因。原板资料只在本机读取。</p>
 <div class="callout">本工具只生成低压试验候选。仿真按已建台架评估，未覆盖的功能与工程用途仍须人工核对。未批准制造或发布。</div>
 <h3>名称与单位</h3>
 <div class="dim">NRTS（NeRd's Terminal System，工程工作台）<br>SysML v2（Systems Modeling Language Version 2，系统建模语言第二版）<br>OpenSysML（Open Systems Modeling Language，开放系统建模语言工具）<br>DRC（Design Rule Check，设计规则检查）<br>I²C（Inter-Integrated Circuit，集成电路间总线）<br>SDA（Serial Data，串行数据线）与 SCL（Serial Clock，串行时钟线）<br>ADC（Analog-to-Digital Converter，模数转换器）<br>GND（Ground，地）与 VDD（Drain Supply Voltage，正电源）<br>SVG（Scalable Vector Graphics，可缩放矢量图形）<br>CSV（Comma-Separated Values，逗号分隔值）<br>JSON（JavaScript Object Notation，脚本对象表示法）<br>V 伏 · mV 毫伏 · Ω 欧姆 · Hz 赫兹 · ms 毫秒 · μs 微秒 · ns 纳秒 · mA 毫安 · mW 毫瓦 · pF 皮法 · mm 毫米</div>`)
}
function requestInfo(){
 const r=x.receipt||{},a=r.attempts||[];
 pop(key+' · 需求与设计假设',`<h3>提交的需求</h3><p class="requestPreview">${E(x.request||x.design.purpose)}</p>
 ${a.length?`<h3>生成记录</h3><p class="dim">已请求 ${E(a[0].requested)} · ${E(a[0].effort)}　/　${a.length} 轮。${a.at(-1).reported?'返回标识 '+E(a.at(-1).reported):'服务未回传模型标识。'}</p>${a.filter(t=>t.correction).map(t=>`<div class="callout">本机退回提案　${E(t.correction.message)}</div>`).join('')}<p>${E(r.message)}</p>`:''}
 ${r.reviewNote?`<div class="callout">${E(r.reviewNote)}</div>`:''}
 ${x.receipt?.repair||key==='M01X'?'<div class="callout">下方为初次设计说明。当前修订的测试电容和阻值以器件表、模型和数值复算为准。</div>':''}
 <h3>设计说明</h3><p>${E(x.design.purpose)}</p><ol style="margin:0;padding-left:20px">${x.design.notes.map(t=>`<li>${E(t)}</li>`).join('')}</ol><div class="callout">以上为设计意图和假设。已计算的指标列在「电气仿真」和「规则检查」。</div>`)
}
let draft='',drafts={},parentKey=null;
const offline=()=>`<div class="callout">当前为离线浏览。可保存草稿。要执行生成或复算，请双击同目录的「启动设计.cmd」，在本机服务中载入草稿。</div>`;
function saveDraft(name,content){
 const url=URL.createObjectURL(new Blob([content],{type:'text/plain;charset=UTF-8'})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),6000)
}
function create(){
 if(job)return showProgress();
 pop('新建 · 自然语言设计',`<div class="field"><span>说明用途、供电和可验证的目标</span>
 <textarea id="brief" rows="6" maxlength="1800" placeholder="例如，设计一块供传感器使用的低通滤波板。截止频率约 2 千赫兹，输入和输出各用一个双针接口。">${E(draft)}</textarea></div>
 <div class="row wrap"><label class="filePick">${ic('doc')}载入需求<input id="textFile" type="file" hidden accept=".txt"></label>${btn('draft','保存草稿','download','link')}<span class="grow"></span><span class="mini dim" id="counter">${draft.length} / 1800</span></div>
 <p class="dim">支持低压实验电路和库内器件。智能体可决定拓扑、参数和逐脚连接。本机执行结构校验、仿真、布局布线及原生回读。超出范围会报告原因。</p>
 ${LIVE?`<label class="row" style="align-items:flex-start"><input type="checkbox" id="consent"><span class="dim">我确认以上需求可联网提交给 Codex。发送范围包括这段文字、公开器件目录、格式说明及必要的提案与退回原因。不会自动附带当前项目或原件。</span></label>`:offline()}
 <div class="row between">${btn('close','取消')}${LIVE?btn('online','联网生成候选','arrow','btn primary'):btn('draft','下载需求草稿','download','btn primary')}</div>`);
 const node=$('#brief');node.oninput=()=>{draft=node.value;$('#counter').textContent=draft.length+' / 1800'};
 $('#textFile').onchange=async e=>{const f=e.target.files[0];if(f){if(f.size>7200)return message('需求文件过大');const t=await f.text();if(t.length>1800)return message('需求超出 1800 字符');node.value=t;node.oninput()}};
 node.focus()
}
function edit(){
 if(job)return showProgress();
 parentKey=key;
 pop(key+' · 编辑设计模型副本',`<p class="dim">保留器件身份，按当前文件的结构修改标称值、端点、板框或试验条件。保存新的修订，原件保持不变。${x.design.origin?'原板样本受保护，重排只允许修改几何约束。':'结构由本机编译，修改不会发给在线模型。'}</p>
 <div class="row wrap"><label class="filePick">${ic('doc')}载入模型<input type="file" accept=".sysml,.txt" id="sourceFile" hidden></label>${btn('reset','恢复本版','back','link')}<div class="grow"></div>${btn('save','另存模型','download','link')}</div>
 <textarea spellcheck="false" wrap="off" class="model" id="editor" aria-label="编辑系统模型">${E(drafts[key]??x.source)}</textarea>
 ${x.source.includes('itemLoadpf')?`<div class="row wrap"><label for="loadPf">每线电容（皮法）</label><input id="loadPf" type="number" min="1" max="1000" step="1" value="${x.design.buses[0].loadPf}">${btn('changeLoad','写入首个台架','edit','link')}</div>`:''}
 ${LIVE?'':offline()}<div class="row between">${btn('close','关闭')}${LIVE?btn('calculate','本机重新计算','arrow','btn primary'):btn('save','下载模型草稿','download','btn primary')}</div>`,true);
 const ed=$('#editor');ed.oninput=()=>{drafts[key]=ed.value};
 $('#sourceFile').onchange=async e=>{const f=e.target.files[0];if(f){if(f.size>400000)return message('文件超过允许长度');ed.value=await f.text();ed.oninput()}};
 if(markLine&&sourceKind==='source'){const p=ed.value.split('\n').slice(0,markLine-1).join('\n').length+1;ed.focus();ed.setSelectionRange(p,ed.value.indexOf('\n',p));ed.scrollTop=(markLine-5)*22}
}
