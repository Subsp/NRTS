function showProgress(){
 if(!job)return;
 pop('本机执行中',`<h3 id="stage">${E(job.stage)}</h3><div class="progressBar"></div><p class="dim">本次计算保留在当前本机服务。可关闭此对话框继续查看其他项目。</p><div class="row between"><span id="elapsed" class="mono">${Math.round((Date.now()-job.start)/1000)} 秒</span>${btn('close','返回浏览')}</div>`)
}
async function api(path,body){
 if(!LIVE)throw new Error('请先启动本机服务。');
 const req=await fetch(path,{method:body?'POST':'GET',headers:{'X-NRTS-Key':LIVE,...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{}),cache:'no-store'});
 const data=await req.json();if(!req.ok)throw new Error(data.message||'本机服务没有完成请求。');
 return data
}
async function submit(mode){
 if(job)return showProgress();
 const payload={mode};
 if(mode==='repair'){
  if(!x?.repairPlan)return;
  payload.base=key;payload.revision=x.revision;payload.expected=x.repairPlan.modelHash;payload.confirm=true
 }else if(mode==='online'){
  if(!draft.trim())return message('请填写电路需求');
  if(!$('#consent')?.checked)return message('请先确认允许联网的内容');
  payload.prompt=draft;payload.consent=true
 }else{
  payload.base=parentKey;payload.revision=BUNDLE[parentKey].revision;payload.model=$('#editor').value;
  if(!payload.model.trim())return message('请填写模型')
 }
 job={start:Date.now(),stage:'正在提交本机任务'};showProgress();draw();
 try{
  const info=await api('/api/preview',payload);job.id=info.id;
  for(;;){
   const data=await api('/api/job/'+job.id);
   if(data.status==='done'){
    BUNDLE[job.id]=data.result;const id=job.id;job=null;
    if(modal.open)modal.close();go(id+'/'+normalTab(BUNDLE[id]));message(data.result.host.eligible?'已生成新修订，请复核':'约束未通过，已保留拦截记录');return
   }
   if(data.status==='error')throw new Error(data.message);
   job.stage=data.stage;
   if($('#stage')){$('#stage').textContent=job.stage;$('#elapsed').textContent=Math.round((Date.now()-job.start)/1000)+' 秒'}
   await new Promise(resolve=>setTimeout(resolve,950))
  }
 }catch(err){
  job=null;draw();
  pop('本次没有生成工程',`<div class="callout negative">${E(err.message||'请检查本机服务是否可用。')}</div><p>未修改已有工程。请检查需求、模型或运行环境。</p><div class="row between">${btn('close','关闭')}${btn(mode==='online'?'new':mode==='repair'?'close':'retry',mode==='repair'?'返回查看':'返回编辑','edit','btn primary')}</div>`)
 }
}
function stageChange(v){
 if(tab!=='checks'){ruleStage=v;ruleIx=x.checks.verdicts.findIndex(q=>q.stage===v||(v==='failed'&&!q.ok));go(key+'/checks');return}
 ruleStage=v;ruleIx=x.checks.verdicts.findIndex(q=>q.stage===v||(v==='failed'&&!q.ok));
 $('.contents').innerHTML=rulesPanel();inspect();$('.contents').scrollTop=0;$('.inspect').scrollTop=0
}
document.addEventListener('click',e=>{
 const t=e.target.closest('[data-go],[data-act],[data-network],[data-component],[data-terminal],[data-layer],[data-line],[data-stage],[data-rule],[data-code],[data-evidence]');
 if(!t)return;
 const a=t.dataset;
 if(a.go)return go(a.go);
 if(a.network)return select({net:a.network});
 if(a.component)return select({ref:a.component});
 if(a.terminal)return jump(a.terminal);
 if(a.layer){
  const show=t.classList.toggle('off')===false;t.setAttribute('aria-pressed',show);
  $('.surface .'+a.layer).style.display=show?'':'none';return
 }
 if(a.line){$('.codeLines .focus')?.classList.remove('focus');markLine=+a.line;t.classList.add('focus');return}
 if(a.code)return showCode(0,a.code);
 if(a.evidence)return showCode(+a.evidence,'evidence');
 if(a.stage)return stageChange(a.stage);
 if(a.rule){ruleIx=+a.rule;$$('[data-rule]').forEach(r=>r.classList.toggle('active',r===t));inspect();$('.inspect').scrollTop=0;if(innerWidth<=760)$('.inspect').scrollIntoView({block:'start'});return}
 switch(a.act){
  case 'help':return help();
  case 'request':return requestInfo();
  case 'repair':return tune();
  case 'tune':return submit('repair');
  case 'repaired':modal.close();return go('M01R/sim');
  case 'edit':return edit();
  case 'retry':if(parentKey!==key){location.hash=parentKey+'/model';draw()}return edit();
  case 'new':return create();
  case 'close':return modal.close();
  case 'job':return showProgress();
  case 'draft':return draft.trim()?saveDraft('电路需求.txt',draft):message('请填写需求');
  case 'save':return saveDraft('Circuit.sysml',$('#editor').value);
  case 'changeLoad':{
    const num=Number($('#loadPf').value),ed=$('#editor'),re=/attribute itemLoadpf : Real = [^;]+;/;
    if(!isFinite(num)||num<=0||!re.test(ed.value))return message('未找到可替换的试验台架或输入数值无效');
    ed.value=ed.value.replace(re,'attribute itemLoadpf : Real = '+num+';');ed.oninput();
    const i=ed.value.search(re);ed.focus();ed.setSelectionRange(i,ed.value.indexOf(';',i)+1);ed.scrollTop=(ed.value.slice(0,i).split('\n').length-5)*22;
    return
  }
  case 'online':return submit('online');
  case 'calculate':return submit('model');
  case 'reset':$('#editor').value=x.source;delete drafts[key];if($('#loadPf'))$('#loadPf').value=x.design.buses[0].loadPf;return;
  case 'menu':return $('#nav').classList.toggle('visible');
  case 'clear':return select(null);
  case 'plus':return zoom?.(1.35);
  case 'minus':return zoom?.(1/1.35);
  case 'fit':return zoom?.(0);
  case 'faults':return stageChange('failed');
  case 'diagnostic':return stageChange('diagnostic');
  case 'electrical':return stageChange('electrical');
 }
});
document.addEventListener('keydown',e=>{
 if(modal.open)return;
 if(e.key==='Escape'){$('#nav').classList.remove('visible');if(sel)select(null)}
 if(e.key==='Enter'&&e.target.matches('tr[tabindex]'))e.target.click()
});
addEventListener('hashchange',draw);draw();

function tune(){
 if(job)return showProgress();
 const p=x.repairPlan;if(!p)return;
 const showSaved=BUNDLE.M01R?.revision===p.modelHash;
 pop('只调上拉电阻 · 先核对改动',`<div class="callout">保持现有负载、速率、供电、连线和验收阈值。从 E24 标准阻值中选择满足 ±5% 阻值偏差的最小相对改动。调整前请核对零件规格及外部上拉。</div>
 ${tabular(['网络','位号','原值','建议值','最慢上升','最大吸入电流'],p.changes.map(q=>`<tr><td>${E(q.signal)}</td><td>${q.ref}</td><td>${q.oldOhms} Ω</td><td class="num ok">${q.ohms} Ω</td><td>${fmt(q.worstNs,2)} ns</td><td>${fmt(q.worstMa,3)} mA</td></tr>`).join(''))}
 <p>${p.changes.map(q=>`${q.ref} 在 ${q.loadPf} 皮法下的标称阻值范围为 ${fmt(q.minOhms,1)} 至 ${fmt(q.maxOhms,1)} 欧姆，共 ${q.eligibleValues} 个可选值。`).join('<br>')}</p>
 <p class="dim">这里显示解析预测。实际复算会按标称值与两端阻值分别仿真，合格后重新生成模型、原理图和板图，并在本机核对原生工程。不会替换原修订。</p>
 <div class="row between wrap">${dl(key,'repair-plan.json','下载建议')}${showSaved?btn('repaired','查看已复算的修订','arrow','btn dark'):''}${LIVE?btn('tune','按建议本机复算','sim','btn primary'):showSaved?'':btn('close','关闭')}</div>${LIVE?'':offline()}`,true)
}

