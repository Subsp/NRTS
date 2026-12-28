import {S,E,$,api,button,data,head,alertBar,closeDialog,openDialog,current,hint,actionName} from './ui.js'
import * as Forms from './forms.js'

const delay=n=>new Promise(resolve=>setTimeout(resolve,n))
let watcher=null
export function needed(kind){
 const m=S.doc.revision.summary
 return ['parameters','source','board','merge'].includes(kind)&&(m.objects>=1200||m.models>=10||m.bytes>=8000000)
}
const phase=x=>({running:'计算中',ready:'已可查看',failed:'待处理'})[x.state]||'待核对'
const kindOf=x=>x.kind==='merge'?'合稿预览':actionName[x.kind]||'预演'
export function indicator(){
 const z=S.calculation
 return z?.job?button('calc-manage','预演 · '+phase(z),'clock','calc-pill top-btn',`title="${E(z.project+' / '+z.branch)}"`):''
}
function remember(z){
 if(watcher){clearTimeout(watcher);watcher=null}
 S.calculation=z?.job?z:null
 const slot=$('#calculation')
 if(slot)slot.innerHTML=indicator()
 if(z?.stale)alertBar('原方案、登录或目标已变化，后台结果已丢弃。没有写入版本。',true)
 if(z?.state==='running'&&S.me){
   const check=async()=>{
     if(S.calculation!==z||!S.me)return
     if(S.busy||document.hidden){watcher=setTimeout(check,3500);return}
     try{
       const next=await api('previewState')
       if(S.calculation!==z||!S.me)return
       remember(next)
       if(next.state==='ready')alertBar('预演结果已备好。请从顶栏取回核对。')
     }catch{if(S.calculation===z&&S.me)watcher=setTimeout(check,6000)}
   }
   watcher=setTimeout(check,3600)
 }
}
export function reset(z){remember(z)}
async function drop(z){
 const info=await api('discardPreview',{job:z.job})
 remember(null)
 alertBar(info.running?'结果已丢弃。当前计算结束后释放资源，未保存或提交。':'已丢弃预演结果，未保存或提交。')
}
async function waitFor(initial){
 let z=initial
 const modal=$('#modal'),was=modal.open,scope=S.me
 if(was)modal.close()
 const box=$('#busy>div'),sub=$('#busy small'),old=sub.textContent
 let command='',handed=false
 sub.textContent='离开页面后，可在本次登录的顶栏找回预演。'
 box.insertAdjacentHTML('beforeend','<div class="actions" id="preview-control"><button type="button" class="major" id="calc-leave">转到后台</button><button type="button" id="calc-drop">丢弃结果</button></div>')
 const decide=choice=>{
   if(command)return
   command=choice;$('#calc-leave').disabled=true;$('#calc-drop').disabled=true
 }
 $('#calc-leave').onclick=()=>decide('leave')
 $('#calc-drop').onclick=()=>decide('drop')
 try{
   let report=null
   for(;;){
    if(scope!==S.me){handed=true;return}
    if(command==='leave'){
      handed=true;closeDialog();remember(z);alertBar('已转到后台。可继续浏览工作台，稍后从顶栏取回。');return
    }
    if(command==='drop'){await drop(z);handed=true;closeDialog();return}
    if(z.state==='failed'){
      $('#preview-control')?.remove()
      await api('discardPreview',{job:z.job});remember(null);throw new Error(z.error)
    }
    if(z.state==='ready'){
      if(!report){
        report=(await api('previewResult',{job:z.job})).report
        continue
      }
      if(z.p!==S.p||z.b!==S.b||z.r!==S.r)throw new Error('当前版本与后台预演不同。')
      $('#preview-control')?.remove()
      const receipt=await api('acceptPreview',{job:z.job})
      if(receipt.token)report.token=receipt.token
      remember(null)
      return report
    }
    for(let k=0;k<10&&!command;k++)await delay(120)
    if(command)continue
    z=await api('previewState',{job:z.job})
    if(!z.job){remember(z);throw new Error('预演已失效，请核对当前方案后重新预演。')}
   }
 }catch(e){
   if(!handed&&S.me===scope){
     if(was&&!modal.open&&modal.childElementCount)modal.showModal()
     try{remember(await api('previewState'))}catch{if(z?.job)remember(z)}
   }
   throw e
 }finally{
   $('#preview-control')?.remove()
   sub.textContent=old
 }
}
export async function start(kind,options,target=null){
 const active=await api('previewState')
 if(active.job){remember(active);throw new Error('本次登录已有预演，请先从顶栏核对或丢弃，再发起下一次。')}
 const z=await api('beginPreview',{...current(),kind,options,target})
 remember(z)
 return waitFor(z)
}
export function actions({loadDoc}){
 return {
  'calc-manage':async()=>{
    const z=await api('previewState')
    remember(z)
    if(!z.job){alertBar('没有可取回的预演。没有执行保存或提交。');return}
    const more=z.state==='running'?'可继续使用工作台，或等待计算结束。':z.state==='ready'?'结果在本机内存保留约 '+Math.ceil(z.remaining/60)+' 分钟。':'请核对失败原因并丢弃，重新发起预演。'
    openDialog('后台预演 · '+phase(z),`<div class="stack">
    <h3>${E(z.project)}　/　${E(z.branch)}</h3>
    <div>${E(kindOf(z))}　·　已计算 ${z.elapsed} 秒</div>
    ${z.error?hint(z.error,'warn'):''}${hint(more+' 取回时会切换到原方案并复核版本与权限。不会自动保存或提交。')}
    <p class="caption">本次登录有效。退出或关闭本机服务后结果不保留。丢弃会作废结果，正在运行的内核仍可能需要一段时间才能退出。</p></div>`,
    button('calc-discard','丢弃结果','close','',data('job',z.job))+button('close','返回','left')+(z.state==='failed'?'':button('calc-resume',z.state==='ready'?'取回并核对':'继续等待','go','major',data('job',z.job))))
  },
  'calc-discard':async({job})=>{await drop({job});closeDialog()},
  'calc-resume':async({job})=>{
    const z=await api('previewState',{job})
    if(!z.job){remember(z);closeDialog();return}
    await loadDoc(z.p,z.b,null,'home')
    if(z.r!==S.r||!head())throw new Error('方案已更新，不能取回旧结果。')
    S.composing=null
    const x=await waitFor(z)
    if(!x)return
    if(x.conflicts?.length)return Forms.conflictDialog(x)
    Forms.previewDialog(x)
  }
 }
}

