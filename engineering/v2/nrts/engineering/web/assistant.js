import {S,E,$,$$,api,button,square,I,badge,code,can,br,ver,vs,fmt,last,data,opt,daytime,current,writable,head,isMain,panel,openDialog,closeDialog,alertBar,hint,row} from './ui.js'
import {heading,revbar,tab,lineFile} from './panels.js'
import {val,cancel,ok} from './forms.js'
import * as Diagram from './topology.js'
import * as Receipts from './receipts.js'
export {reset as resetReceipts} from './receipts.js'
const names={}
export function setToolTitles(titles){Object.assign(names,titles)}
const inline=s=>E(s).replace(/`([^`\n]+)`/g,'<code>$1</code>').replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>')
function prose(s){
 const lines=String(s||'').split(/\r?\n/),parts=[]
 const cols=x=>x.trim().replace(/^\||\|$/g,'').split('|').map(c=>c.trim())
 for(let k=0;k<lines.length;k++){
   let l=lines[k]
   if(l.includes('|')&&lines[k+1]?.includes('---')&&cols(lines[k+1]).every(c=>/^:?-+:?$/.test(c))){
     const titles=cols(l),body=[];k++
     while(lines[k+1]?.includes('|')&&cols(lines[k+1]).length===titles.length)body.push(cols(lines[++k]))
     parts.push(`<div class="table-wrap"><table class="narrow"><thead><tr>${titles.map(c=>'<th>'+inline(c)+'</th>').join('')}</tr></thead><tbody>${body.map(r=>'<tr>'+r.map(c=>'<td>'+inline(c)+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`)
   }else if(/^#{1,4} /.test(l))parts.push('<h3>'+inline(l.replace(/^#+ /,''))+'</h3>')
   else if(l.trim())parts.push('<p>'+inline(l.replace(/^[-*] /,'• '))+'</p>')
 }
 return parts.join('')
}
const toolMarks=a=>(a||[]).map(ev=>badge('#'+ev.receipt+' '+(names[ev.tool]||ev.tool)+(ev.ok?'':' · 拒绝'),ev.ok?'ok':'bad')).join('')
const traceRef=(v)=>`<div class="ref-object"><div><b>${E(last(v.key))}</b><small class="break">${E(v.key)}</small></div>
 <div class="actions">${lineFile(v.file,v.line,'第 '+v.line+' 行')}${v.kind==='attribute'?button('attribute','参数','model','link',data('key',v.key)):''}${button('answer-target','图上定位','graph','link',data('key',v.key)+' '+data('file',v.file))}${button('trace','影响','branches','link',data('key',v.key))}</div></div>`
function trialHistory(x){
 if(!x.proposal||!x.attempts?.length)return ''
 return `<div class="trial-history stack"><b>本机预演记录</b>${x.attempts.map(t=>{
   const chosen=t.receipt===x.proposalReceipt&&!t.blocked
   const why=t.reasons?.length?'未通过或待查的判据　'+t.reasons.join('、'):'请核对本版其余未通过或未决的判据'
   const label=chosen?'已重新预演 · 仅此提议可选':'受阻 · 未采用'
   return `<section><div class="line">${badge('回执 '+t.receipt+'　'+label,chosen?'ok':'bad')}</div>
   ${Object.entries(t.changes).map(([key,v])=>`<div class="caption break">${E(key)} → <b>${E(v)}</b></div>`).join('')}
   ${chosen?'':`<div class="caption">${E(why)}</div>`}${t.limited?'<small>仅列出部分受影响判据。</small>':''}</section>`
 }).join('')}</div>`
}
function reply(x,i,eda=null){
 const ps=Object.entries(x.proposal||{})
 return `<article class="talk" data-turn="${i}"><div class="ask-text">${E(x.question)}</div>
 <div class="answer-text"><div class="line"><b>请求 ${E(x.model)}</b>${badge(x.ok?'回执已核对':x.stopped?'已停止':'未取得有效应答',x.ok?'ok':'gold')}</div>
 <div class="answer-meta">${x.reported?'服务回报 '+E(x.reported):'服务未回报模型名称'}　·　${E(x.elapsed||0)} 秒　·　${E(ver(x.r))}${x.base?'　对照 '+ver(x.base):''}</div>
 <div class="answer-body">${x.ok?prose(x.message):hint(x.error+'。没有自动换用其他模型，也未写入工程。','warn')}</div>
 <div class="actions">${toolMarks(x.events)}${!x.ok?button('copy-question','重新填入问题','restore','small',data('turn',i)):''}</div>
 ${Receipts.actionsFor(x,i)}
 ${trialHistory(x)}
 ${x.citations?.length?`<details class="fold spacer"><summary>查看 ${x.citations.length} 份原始工具回执</summary>${x.citations.map(c=>`<pre class="codebox">${E('回执 '+c.receipt+'\n'+JSON.stringify(c.content,null,2))}</pre>`).join('')}</details>`:''}
 ${eda?eda.parameters(x,i):ps.length?`<div class="adopt" id="take-${i}"><div class="line"><b>选取要重新预演的修改</b>${badge('未保存','gold')}</div>${ps.map(([key,v])=>{
   const p=S.doc.index.parameters.find(p=>p.key===key)
   return `<label class="pick-change"><input type="checkbox" ${p&&writable()?'checked':'disabled'} data-key="${E(key)}"><span><b>${E(last(key))}</b><small>${E(key)}</small></span><strong>${E(p?.value)} → ${E(v)} ${E(p?.unit||'')}</strong></label>`}).join('')}
   ${writable()?button('adopt','在本机重算所选项','go','major',data('turn',i)):hint('只读版本无法执行变更，先建立独立方案。')}</div>`:''}
 ${x.targets?.length?`<details class="fold spacer" ${!eda&&x.targets.length<4&&!ps.length?'open':''}><summary>${x.targets.length} 个可定位对象</summary>${x.targets.map(traceRef).join('')}</details>`:''}</div></article>`
}
const promptList=()=>[
 '核对这一版中能验证的约束和仍缺少的依据，优先告诉我会阻止提交的结果。',
 S.doc.revision.summary.register?'查出直接配对中不合格和缺少依据的项目，列出两侧原始资料名、行号、数值和单位。':S.doc.index.objects.some(v=>v.kind==='state')?'查明状态机允许的输入，回放一次启动后停止，分开说明实际经过的迁移、可达性和仍缺的实物依据。':S.doc.revision.files['handoff.json']?'检查这一版候选的逐脚绑定，列出明确留空的引脚、仍未通过的诊断，以及不能从当前试验证明的内容。':S.doc.revision.summary.board?'找出跨版图同名的器件，说明哪些端点有明确归网记录，哪些还需人工查证。':'找出名称相同但所属部件不同的参数，列出值、定位依据和修改影响。',
 S.talkBase?'比较我授权的两个版本，哪些参数或连接变化了，哪些证据需要重新核对？':'选取一个有连接的部件，按信号实际经过的端口解释上下游，指出能由本版证明的范围。'
]
function scopeInfo(model){
 return `<div class="pad stack">
 <label>请求模型<select id="talk-model">${S.session.assistantModels.map(m=>opt(m,m,model)).join('')}</select></label>
 ${model==='gpt-6.3-sol'?hint('本机验收时服务拒绝了此型号。如需更换，请手动选择。','warn'):''}
 <div>${row('工程',E(S.doc.project.name))}${row('方案',E(br(S.b))+'　'+vs(S.r))}</div>
 <label>额外授权的对照版本<select id="talk-base">${opt('','仅当前版',S.talkBase)}${S.doc.history.filter(v=>v.id!==S.r).map(v=>opt(v.id,ver(v.id)+' · '+br(v.branch)+' / '+v.comment,S.talkBase)).join('')}</select></label>
 ${S.talkFocus?`<div class="assistant-focus"><small>关注的对象</small><b>${E(S.talkFocus)}</b>${button('clear-focus','移除关注','close','link')}</div>`:''}
 <p class="caption">工具可读取授权版本的模型、判据和已存试验摘要。${S.doc.revision.summary.register?'可核对登记表字段、原件行号和配对缺项。':''}${S.doc.index.objects.some(v=>v.kind==='state')?'可在本机回放事件并读取观测结果。':''}有电子设计导出权限时还可核对器件引脚和网络。关注对象用于定位，不会把授权缩小为这个对象。改变模型、对象或对照版会另开对话。</p>
 ${!writable()&&can('branch')?button('fork','新建独立方案','branches','wide'):''}
 <div class="actions">${tab('workflow','回到工作流程','left','link')}${tab('topology','查看图面','graph','link')}</div></div>`
}
export function assistant(){
 const entries=turns(),model=S.talkModel||S.session.assistantModel,able=can('export')&&head(),available=entries.some(t=>t.ok)
 return heading('工程助手',revbar(),button('talk-reset','清空本轮上下文','refresh')+button('provider-about','授权与工具','shield'))+
 `<div class="assistant-layout"><section class="panel engineer-chat"><div class="panel-head"><h3>工程对话</h3>${badge(writable()?'可预演 · 保存须确认':'当前版本只读',writable()?'gold':'')}</div>
 <div id="dialogue-log" aria-live="polite">${entries.length?entries.map((t,i)=>reply(t,i)).join(''):`<div class="ask-empty"><div class="bot-symbol">${I('assistant',25)}</div><h2>${S.talkFocus?'调查 '+E(last(S.talkFocus)):'这次要核对什么？'}</h2>
 <p class="sub">说出目标、需要保留的行为和验收条件。每轮都可以查看证据，并回到对象定位。</p>
 <div class="prompt-choices">${promptList().map((t,i)=>button('fill-ask',t,'arrow','',data('index',i))).join('')}</div></div>`}</div>
 <div class="composer">${!able?hint(head()?'本账号没有向外部服务提供工程信息的权限。':'历史只读。请回到方案最新版本，再按需授权另一版作对照。','warn'):''}
 <textarea id="question" rows="3" maxlength="1600" placeholder="例如，预演两项参数一起改与只改一项的影响。先不要保存。" ${able?'':'disabled'}>${E(S.talkDraft||'')}</textarea>
 ${available?`<label class="check"><input type="checkbox" id="talk-follow" checked>带上同一范围内最近六轮对话，便于追问</label>`:''}
 <label class="check"><input type="checkbox" id="talk-consent" ${able?'':'disabled'}><span>本轮允许将问题、指定上下文和必要的工具结果发送给 <b>${E(model)}</b>。${S.talkBase?'包括所选对照版本。':''}</span></label>
 <div class="line"><small>每轮最多 8 次工程调用　·　不能审批或直接保存</small>${button('ask','授权并询问','go','major',able?'':'disabled')}</div></div></section>
 <aside class="stack">${panel('本轮访问范围',scopeInfo(model))}
  ${panel('本机核对',`<div class="pad stack"><p class="caption">仅用本地程序检查当前版本或比较差异，无需请求模型。</p><div class="actions">${button('rehearse','复算本版','refresh')}${S.talkBase?button('diff-two','本地比较','diff','',data('a',S.talkBase)+' '+data('b',S.r)):button('checks','本版判据','shield')}</div>
  ${able?button('local-evidence','查看助手能取到的依据','review','wide')+(S.motion?.result?'<small>包括刚才在本版执行的回放条件</small>':''):''}
  ${able?button('tool-check','自检本机工具连接','terminal','wide'):''}</div>`)}
 </aside></div>`
}
// The service keeps one active conversation. Follow-ups never implicitly
// reuse a turn from another drawing or from the general project assistant.
function turns(drawing=''){
 const entries=S.talks||[]
 return (entries.at(-1)?.drawing||'')===drawing?entries:[]
}
// Compact presentation of the same conversation, permissions, requests, receipts and proposals.
export function sidebar(eda=null){
 const model=S.talkModel||S.session.assistantModel,able=can('export')&&head()&&(!eda?.drawing||S.session.electronicsExport)
 const entries=turns(eda?.drawing)
 const base=S.talkBase,focus=eda?.drawing?'':S.talkFocus
 const tools=(op,title,icon)=>`<button type="button" data-do="${op}" aria-label="${title}" title="${title}">${I(icon,16)}</button>`
 const title=focus?last(focus):S.doc.project.name
 const prompts=['检查模型约束','找出参数差异','梳理上下游连接']
 if(S.doc.revision.summary.register)prompts[1]='查找登记缺项'
 else if(S.doc.index.objects.some(v=>v.kind==='state'))prompts[1]='检查状态机'
 else if(S.doc.revision.files['handoff.json'])prompts[1]='检查引脚绑定'
 else if(S.doc.revision.summary.board)prompts[1]='对照版图器件'
 if(base)prompts[2]='对比两个版本'
 return `<header class="ide-head"><strong>${I('assistant',16)} 工程助手</strong>${eda?'<span class="ep-module">EDA</span>':''}<div class="grow"></div>
 ${tools('talk-reset','新对话','plus')}${tools('provider-about','授权与工具','shield')}
 <button ${eda?'data-eda="close"':'data-ide="close-ai"'} title="收起工程助手" aria-label="收起工程助手">${I('close',16)}</button></header>
 <section class="engineer-chat ide-talk">
 <details class="ide-context"><summary>${I('box',15)}<span class="ellipsis" title="${E(focus||title)}">${E(title)}</span>
 <code>${E(ver(S.r))}${base?' / '+E(ver(base)):''}</code>${I('down',13)}</summary>
 <div class="ide-options">
 <p>授权范围为当前已保存版本。选定对象只用于定位，未保存的源码不会自动发送。</p>
 <label>附加对照版本<select id="talk-base">${opt('','仅当前版本',base)}${S.doc.history.filter(v=>v.id!==S.r).map(v=>opt(v.id,ver(v.id)+' · '+br(v.branch)+' / '+v.comment,base)).join('')}</select></label>
 ${focus?button('clear-focus','移除关注对象','close','small'):''}
 <div class="actions">${button('checks','本版判据','review','small')}${able?button('local-evidence','本机依据','shield','small'):''}
 ${base?button('diff-two','版本差异','diff','small',data('a',base)+' '+data('b',S.r)):''}</div>
 ${button('tool-settings','工具设置','settings','small link')}</div></details>
 <div id="dialogue-log" aria-live="polite">${entries.length?entries.map((turn,i)=>reply(turn,i,eda)+(eda?.afterTurn(turn,i)||'')).join(''):eda?'<div id="ep-start"></div>':`
 <div class="ide-welcome">
 <i class="ide-ai-mark">${I('assistant',23)}</i>
 <h3>${focus?'核对 '+E(last(focus)):'从当前模型开始'}</h3>
 <p>${able?'选择一项检查，或直接输入问题。':'可以在本机核对模型和工程判据。'}</p>
 ${able?`<div class="ide-prompts">${prompts.map((t,i)=>`<button data-do="fill-ask" data-index="${i}" title="${E(promptList()[i])}">${I(['shield','scan','graph'][i],15)}<span>${t}</span>${I('go',14)}</button>`).join('')}</div>`:
 button('checks','查看本版判据','shield','small')}
 </div>`}${eda?'<div id="ep-review"></div>':''}</div>
 ${eda?'<div id="ep-submit" aria-live="polite"></div>':''}
 <div class="ide-compose">
 ${eda?'<div id="ep-context"></div>':''}
 <div id="ide-unsent" hidden>工程助手读取已保存的 ${E(ver(S.r))}，不含当前草稿。</div>
 <button type="button" id="ide-focus" data-ide="focus" hidden></button>
 ${!able?hint(head()?'此账号仅限本机查看，未获向外部模型发送资料的权限。':'当前为历史版本，请切换到方案最新版后提问。','warn'):''}
 <div class="ide-question">
 <textarea id="question" rows="3" aria-label="给工程助手的消息" maxlength="1600" placeholder="${eda?.drawing?'询问当前图纸或所选对象…':eda?'询问接线或换脚影响，@ 引用信号…':'询问模型、连接或修改影响…'}" ${able?'':'disabled'}>${E(S.talkDraft||'')}</textarea>
 <div class="ide-model"><select id="talk-model" title="请求模型" aria-label="请求模型" ${able?'':'disabled'}>${S.session.assistantModels.map(m=>opt(m,m,model)).join('')}</select>
 <div class="grow"></div><button class="major" data-do="ask" title="发送本轮问题（Ctrl + Enter）" aria-label="授权并询问" ${able?'':'disabled'}>${I('up',15)}发送</button></div></div>
 ${entries.some(t=>t.ok)?'<label class="check"><input type="checkbox" id="talk-follow" checked>带上同一范围内最近六轮对话</label>':''}
 ${able?`<label class="check"><input type="checkbox" id="talk-consent"><span>本轮允许将问题、${base?'两版':'当前版'}上下文及必要的工具结果发送给 ${E(model)}</span></label>`:'<input type="checkbox" hidden disabled id="talk-consent">'}
 ${able&&model==='gpt-6.3-sol'?'<small class="ide-model-note">此前服务拒绝过此型号，可在上方切换。</small>':''}
 <div id="ide-progress" hidden><span></span></div>
 </div></section>`
}
function toolsDialog(){
 openDialog('授权与工程工具',`<div class="stack"><p>当前工作台的对话通过受限工具读取本地数据。每一轮单独授权。模型不能获取保存令牌、审批权限、系统命令或任意文件。</p>
  <h3>网页对话工具</h3><p>按当前版本、授权和资料类型开放。查看本机依据无需向模型提供资料。</p><div class="tool-scope">${Object.entries(names).map(([k,v])=>row(v,E(k))).join('')}</div>
  <h3>外接客户端的可用范围</h3><p>仅含工程概况、对象定位、参数读取、拓扑端点、影响范围和参数预演。签发新凭据会撤销本账号先前的外接凭据，退出登录后失效。</p>
 ${hint('版本比较只供调查，正式送审会执行原生同步差异与独立复算。外接客户端授权与网页对话分开。收回外接授权不会删除已保存的操作记录。')}
 <div class="actions">${can('export')&&head()?button('grant','为外接客户端创建临时授权','plus'):''}${button('revoke','撤销我的授权','lock')}</div>
 <details class="fold"><summary>外接客户端高级设置</summary><p>本机使用 MCP（Model Context Protocol，模型上下文协议），仅需要本工作台时无须配置。临时凭据有效期最多 15 分钟。</p><pre class="codebox">python -m nrts.engineering.assistant\nNRTS_DESK_PORT=${E(location.port)}\nNRTS_DESK_GRANT=〈临时凭据〉</pre></details></div>`,ok(),'large')
}
function mount(){
 const q=$('#question'),log=$('#dialogue-log')
 if(q){q.oninput=()=>S.talkDraft=q.value;q.onkeydown=e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&!e.isComposing)$('#app [data-do="ask"]')?.click()}}
 if(log&&S.talks?.length)log.scrollTop=log.scrollHeight
}
export function bind(draw){
 mount()
 for(const [id,key] of [['talk-base','talkBase'],['talk-model','talkModel']]){
    $('#'+id).onchange=e=>{
       S[key]=e.currentTarget.value
       S.talks=[];draw()
    }
 }
}
export function actions({go,draw,preview,withContext=q=>q}){
 const fill=s=>{
   const q=$('#question')
   q.value=s;q.dispatchEvent(new Event('input',{bubbles:true}));q.focus()
   $('#talk-consent').checked=false
 }
 async function ask(){
   const drawing=$('#eda-shell')?.dataset.sheet||''
   const draft=val('question'),q=withContext(draft),consent=$('#talk-consent').checked,model=$('#talk-model').value,base=$('#talk-base').value,focus=drawing?'':S.talkFocus||''
   if(!consent)throw new Error('请先核对授权范围并勾选本轮同意。未发出任何问题。')
   if(!q.trim()||q.length>1600)throw new Error('请输入问题。包含引用后每轮最多 1600 个字符。')
   const follow=!!$('#talk-follow')?.checked&&turns(drawing).some(t=>t.ok),context=current()
   $('#talk-consent').checked=false
   const dock=$('#ide-progress'),box=dock||$('#busy>div'),msg=$('span',box)
   if(dock){
     dock.hidden=false
     for(const el of $$('#ide-ai :is(textarea,select,input,button)'))if(!el.disabled&&el.dataset.do!=='provider-about'){
       el.dataset.sending='yes';el.disabled=true
     }
   }
   box.insertAdjacentHTML('beforeend','<div id="live-tools" class="actions"></div>'+button('turn-stop','停止本轮','stop','spacer'))
   const stop=$('button[data-do=turn-stop]',box),live=$('#live-tools')
   let cancelled=false,waiting=false
   stop.addEventListener('click',async()=>{
     stop.disabled=true;stop.textContent='正在停止';cancelled=true
     try{await api('turnStop')}catch{stop.textContent='停止未确认，可重试';stop.disabled=false}
   })
   msg.textContent='正在请求 '+model
   const handle=setInterval(async()=>{
      if(waiting||cancelled)return
      waiting=true
      try{
        const x=await api('turnStatus')
        if(x.running&&live.isConnected){msg.textContent=model+' · '+x.elapsed+' 秒 · '+x.calls+'/8 次工程调用 '+(names[x.active]||'');live.innerHTML=toolMarks(x.events)}
      }catch{}finally{waiting=false}
   },1600)
   try{
     const result=await api('ask',{...context,question:q,consent,model,follow,base,focus})
     if(!S.me||S.r!==context.r||S.p!==context.p||S.b!==context.b||dock&&!dock.isConnected)return
     const answer=cancelled?{ok:false,error:'已停止本轮，结果已舍弃',model,elapsed:result.elapsed,events:result.events,stopped:true}:result
     if(!drawing)S.talkDraft=''
     S.talks=[...(follow&&!cancelled?S.talks:[]),{...answer,...context,base,focus,question:q,draft,drawing}].slice(-6)
     draw()
   }finally{
     clearInterval(handle);stop.remove();live.remove()
     if(dock?.isConnected){
       dock.hidden=true
       for(const el of $$('#ide-ai [data-sending]')){delete el.dataset.sending;el.disabled=false}
     }
   }
 }
 return {...Receipts.actions({go,draw},names),'ask':ask,'provider-about':toolsDialog,
  'tool-check':async()=>{
     const state=await api('toolCheck',current())
     openDialog('本机工具连接自检',`<div class="stack">${hint('已启动独立的本机客户端进程，回读所选版本，再撤销自检凭据并尝试重读。本次未请求外部模型。','ok')}
     <div>${row('版本',vs(S.r))}${row('发现工具',E(state.tools.length)+' 项') }${row('模型摘要',badge('一致','ok'))}
     ${row('单项参数',state.parameterChecked?badge('回读一致','ok'):badge('无可查样本','gold'))}
     ${row('撤销后再次读取',badge('已拒绝','ok'))}${row('耗时',E(state.elapsed)+' 秒')}</div>
     <p>${state.tools.map(k=>E(names[k]||k)).join('、')}</p><p class="caption">以上为客户端发现的工具。自检只申请工程概况和参数读取，没有轮换既有外接凭据。</p></div>`,ok())
  },
  'talk-reset':async()=>{await api('turnStop');S.talks=[]
   if(!$('#eda-shell')?.dataset.sheet){S.talkDraft='';S.talkFocus=''}
   S.talkBase='';draw();alertBar('会话已清空。操作记录仍可追溯。')},
  'clear-focus':()=>{S.talkFocus='';S.talks=[];draw()},
  'question-at':async({key})=>{if(S.talkFocus!==key){S.talks=[];S.talkFocus=key;S.talkDraft=''}await go('assistant')},
  'fill-ask':({index})=>fill(promptList()[Number(index)]),
  'copy-question':({turn})=>fill(S.talks[Number(turn)].draft??S.talks[Number(turn)].question),
  'answer-target':async({key,file})=>{await Diagram.prepare({file,view:'#interconnection',depth:0},false);const focused=Diagram.focusQualified(key);S.page='topology';draw(false);if(key!==focused)alertBar('此图定位到上级对象 '+focused)},
  'adopt':async({turn})=>{
     const t=S.talks[Number(turn)],changes=Object.create(null)
     if(!t?.ok||!t.proposal||t.p!==S.p||t.b!==S.b||t.r!==S.r)throw new Error('提议已经过期，请重新询问。')
     for(const el of $$('#take-'+turn+' input:checked'))changes[el.dataset.key]=t.proposal[el.dataset.key]
     if(!Object.keys(changes).length)throw new Error('请至少选择一项。')
     await preview('parameters',{changes})
  }
 }
}
