import {S,E,$,api,button,badge,hint,row,short,openDialog,closeDialog,alertBar,work,data,daytime} from './ui.js'
import {cancel,ok,val} from './forms.js'
import {saveFile} from './workflow.js'

let info=null,chosen=null,prompt=null,previous=null,timer=0
const frame=()=>$('#device-frame')
const valid=k=>/^[A-Z][A-Z0-9]{1,5}$/.test(k)
const reply=(p,result,error='')=>{
 if(p&&frame()&&p.target===frame().contentWindow)
   p.target.postMessage({nrtsDevice:true,id:p.id,result,error},'*')
}
export function exit(){
 clearTimeout(timer)
 const host=$('#device-desk')
 if(!host)return
 host.remove();$('#app').inert=false;chosen=null;info=null;prompt=null
 if(previous?.isConnected)previous.focus({preventScroll:true})
 previous=null
}
function strip(){
 const buttons=$('#device-actions'),name=$('#device-selected')
 if(!buttons||!info)return
 if(chosen){name.textContent=chosen.key+'　'+chosen.title;name.title=name.textContent}
 else name.textContent=info.common+' 个随附案例 · 个人设计单独保存'
 buttons.innerHTML=(info.active?button('device-status','运行进度','clock','small'):'')+
   (chosen&&info.create&&info.export?(chosen.eligible?button('device-create','建立管理副本','plus','small major'):badge('拦截材料 · 无板图候选','gold')):'')+
   button('device-records','生成记录','history','small')
}
async function track(){
 clearTimeout(timer)
 if(!frame()||!info?.active)return
 try{
   const prev=info.active,now=await api('designInfo')
   if(!frame()||!info)return
   info=now;strip()
   if(prev&&!now.active&&$('#device-running')&&$('#modal').open)await showRecords()
 }catch(e){if(frame())alertBar(e.message,true)}
 if(info?.active)timer=setTimeout(track,3400)
}
export async function open({code=''}={}){
 if(!S.session.design)throw new Error('此工作台未启用器件设计，或当前账号没有电子设计访问权限。')
 if(frame())return
 info=await api('designInfo')
 const to=valid(code)?code:'M01'
 previous=document.activeElement
 const host=document.createElement('section');host.id='device-desk'
 host.setAttribute('aria-label','器件设计与工程交接')
 host.innerHTML=`<div class="rules-strip device-tools">
 ${button('device-return',S.doc?'返回工程':'返回工程库','left','small')}<i></i><span id="device-selected" class="ellipsis"></span><div class="grow"></div>
 <div id="device-actions" class="actions"></div>${button('device-help','使用范围','info','small')}</div>
 <iframe title="器件设计与电路试验" id="device-frame" sandbox="allow-scripts${info.export?' allow-downloads':''}" referrerpolicy="no-referrer" src="/design/view${code?'?code='+to:''}#${to}/board"></iframe>`
 document.body.append(host);$('#app').inert=true;host.querySelector('button').focus();strip()
 if(info.active)timer=setTimeout(track,1800)
}
async function showRecords({offset=0}={}){
 offset=Number(offset)
 const records=await api('designRecords',{offset})
 if(!frame())return
 const names={model:'模型复算',online:'新需求',repair:'自动调阻'}
 const rows=records.history.map(x=>`<div class="device-log">
 <b>${E(x.code)}</b><div><b>${E(names[x.mode])}</b>　${E(daytime(x.started,true))}
 ${x.reason?`<p class="caption break">${E(x.reason)}</p>`:''}</div><div class="actions">
 ${x.status==='done'?button('device-load','打开修订','go','small',data('code',x.code)):x.status==='working'?button('device-status','查看进度','clock','small'):badge('未形成候选','gold')}</div></div>`).join('')
 openDialog('个人设计记录',`<div class="stack"><p>本机设计会保留父修订，只有明确建立管理副本后才进入工程库。电路试验和设计修订的记录分别保存。</p>${rows||hint('还没有生成个人设计。可从左侧打开示例，编辑副本后重新计算。')}</div>`,
 (offset?button('device-records','上一页','left','',data('offset',Math.max(0,offset-20))):'')+
 (records.more?button('device-records','下一页','right','',data('offset',offset+20)):'')+ok(),'large')
}
function confirmation(t){
 const x=t.body,online=x.mode==='online',repair=x.mode==='repair'
 if(prompt||$('#modal').open)throw new Error('请先完成当前确认。')
 if(!info.edit)throw new Error('本账号只能查阅设计。')
 if(!['online','repair','model'].includes(x.mode))throw new Error('无效操作。')
 prompt=t
 openDialog(online?'确认联网生成器件提案':'确认在本机生成新修订',`<div class="stack">
 ${online?`<div>${row('请求模型',E(info.model))}</div><pre class="codebox">${E(x.prompt)}</pre>
 ${hint('仅发送上面的新需求、器件目录及本轮必要的校验反馈。模型最多尝试三次，不附带当前工程，不自动改用其他模型。请勿提交私人资料。','warn')}`:
 `<div>${row('来源修订',E(x.base)+'　'+E(short(x.revision,20)))}${row('操作',repair?'按复算建议调整上拉电阻':'从修改后的系统模型复算')}</div>
 ${hint('在本机重新生成工程副本，求解器及原生编辑器可能需要数分钟。此操作不请求在线模型，不覆盖现有设计。')}`}
 <p class="caption">设计结果单独保存在本机账户下，正式采用需再建立管理副本并独立审查。</p></div>`,
 cancel()+button('device-confirm',online?'授权并开始生成':'开始本机计算','go','major'))
 const dialog=$('#modal')
 dialog.addEventListener('close',()=>{
   if(prompt===t){prompt=null;reply(t,null,'已取消本次设计，没有生成任务。')}
 },{once:true})
}
window.addEventListener('message',async e=>{
 if(e.origin!=='null'||!frame()||e.source!==frame().contentWindow||e.data?.nrtsDevice!==true||!S.me)return
 const m=e.data,token={id:m.id,target:e.source,body:m.body}
 try{
   if(m.kind==='select'){
     chosen=valid(m.key)&&m.key!=='overview'&&m.revision?m:null;strip()
   }else if(m.kind==='file'){
     if(!info.export)throw new Error('当前账号无权导出设计资料。')
     const file=await api('designExport',{code:m.key,name:m.name},true)
     if(frame()&&e.source===frame().contentWindow)saveFile(file,m.name||m.key+'.zip')
   }else if(m.kind==='rpc'){
      if(m.path==='/api/preview')return confirmation(token)
      const match=m.path?.match(/^\/api\/job\/([A-Z][A-Z0-9]{1,5})$/)
      if(!match)throw new Error('不支持的设计操作。')
      const result=await api('designJob',{code:match[1]})
      reply(token,result)
      if(result.status!=='working'&&info?.active===match[1]){info.active='';strip()}
   }
 }catch(err){
   if(m.kind==='rpc')reply(token,null,err.message)
   else alertBar(err.message,true)
 }
})
export function actions({opened}){
 return {'device-open':open,'device-return':exit,'device-records':showRecords,
 'device-confirm':async()=>{
   const t=prompt;if(!t)throw new Error('确认已失效。')
   prompt=null;closeDialog()
   try{
    const result=await api('designStart',{payload:t.body,confirmed:true,provider:t.body.mode==='online'?info.model:''})
    reply(t,result);if(info){info.active=result.id;strip();timer=setTimeout(track,2200)}
   }catch(e){reply(t,null,e.message)}
 },
 'device-load':async({code})=>{closeDialog();exit();await open({code})},
 'device-help':()=>openDialog('器件设计与管理范围',`<div class="stack"><p>随附案例来自本机电路自主设计工作台。此处的原理图、布线、逐脚和仿真记录对应所选设计修订。</p>
 <p>“建立管理副本”会导入系统模型、板图工程、两个图面、交接、仿真、检查和提案共八份文件。完整材料可在设计内导出。进入管理副本后，从“电路试验”核对引脚绑定。采集板试验要求与登记起点完全相同。</p>
 ${hint('设计出图和仿真不会批准实物生产。原工程、管理副本与后续试验不会自动互相覆盖。','warn')}</div>`,ok()),
 'device-status':async()=>{
    const code=info?.active
    if(!code)return showRecords()
    const y=await api('designJob',{code})
    if(y.status!=='working')return showRecords()
    openDialog('本机任务 · '+code,`<div class="stack" id="device-running">${hint(y.stage)}<p>可返回继续浏览。退出登录或停止后本轮结果不会被采用。</p></div>`,button('device-stop','停止本次设计','stop','danger',data('code',code))+button('device-status','刷新','refresh')+ok())
 },
 'device-stop':async({code})=>{await api('designStop',{code});closeDialog();alertBar('已请求停止本次设计。')},
 'device-create':()=>{
    const x=chosen
    if(!x?.eligible)throw new Error('请先打开有板图候选的设计。')
    const def=x.key+' · '+x.title
    openDialog('建立器件设计的管理副本',`<div class="stack"><div>${row('来源设计',E(x.title))}${row('模型摘要',E(short(x.revision,24)))}</div>
    <label>工程名称<input id="device-title" maxlength="80" value="${E(def)}"></label>
    <label class="check"><input id="device-share" type="checkbox">启用本机配套共享仓库</label>
    ${hint('导入八份设计和核验文件，创建独立工程首版。引脚对接和诊断结果请在管理副本中重新核对。','warn')}</div>`,
    cancel()+button('device-copy','核对并建立副本','go','major',data('code',x.key)+' '+data('revision',x.revision)))
 },
 'device-copy':async({code,revision})=>{
    const y=await api('designCreate',{code,revision,name:val('device-title'),shared:$('#device-share').checked,confirm:true})
    exit();await opened(y,'workflow');alertBar('已建立独立管理副本，源设计保持不变。')
 }}
}

