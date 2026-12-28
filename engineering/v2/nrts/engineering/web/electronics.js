import {S,E,$,api,work,button,openDialog,hint,current,ver,row} from './ui.js'

const pages=new Set(['board','width','route','summary','digital','analog','mixed','proof','native','probe','inspect','inventory','review'])
let last='board',previous=null,receipt=null,linkage=null,download=false
export function clearElectronics(){
 last='board';receipt=null;previous=null;linkage=null
 $('#rules-desk')?.remove()
}
export function exitRules(){
 const host=$('#rules-desk')
 if(!host)return
 host.remove();$('#app').inert=false;receipt=null
 if(previous?.isConnected)previous.focus({preventScroll:true})
 previous=null
}
export async function showRules({route}={}){
 if(!S.me||!S.session.electronics)throw new Error('请向管理员申请 Rainlily 规则工作台的读取权限。')
 if($('#rules-desk'))return
 if(S.session.archiveInstalled===false){
   openDialog('电子设计 · 本机资料未接入',`<div class="stack"><p>公开工程库提供模型管理、端子复核代码和规则检查入口。电路原件、原生编辑器与板级检查归档由本机另行提供。</p>
   ${hint('想先测试工程影响分析，可以在工程库选择「从样本建立副本」→「供电分配 · 余量核算」。该模型只验证系统级预算。')}
   <p class="caption">已安装配套组件时，请配置 NRTS_DRC_HOME 指向已核对的规则归档目录，NRTS_STUDIO_HOME 指向对应的设计组件目录，再重启工作台。详情见工程目录中的 README.md。</p></div>`,
   button('close','返回工作台','left','major'))
   return
 }
 const info=await api('electronics',S.doc?current():{})
 linkage=info.binding
 download=info.download
 const linked=linkage.status==='exact'||linkage.status==='ancestor'
 const page=pages.has(route)?route:linked?(linkage.status==='exact'?'native':'inventory'):last
 const url='/electronics/view#'+page+(linked?'?archive='+Number(linkage.number):'')
 const from=S.page==='topology'?'工程拓扑':S.doc?'工程工作区':'工程库'
 previous=document.activeElement
 const host=document.createElement('section')
 host.id='rules-desk'
 host.setAttribute('aria-label','电子设计 · 设计规则检查')
 host.innerHTML=`<div class="rules-strip">${button('return-work','返回'+from,'left','small')}<i></i>
 <strong>电子设计</strong><span class="rules-label">设计规则检查</span>
 <div class="grow"></div><b class="rules-current ellipsis" id="rules-current">只读归档 · ${E(info.count)} 个工程</b><span id="rules-binding" class="rules-bind"></span>
 ${button('rules-about','数据来源','info','small')}</div>
 <iframe title="统一规则工作台 · 电子设计" id="rule-frame" sandbox="allow-scripts${download?' allow-downloads':''}" referrerpolicy="no-referrer" src="${E(url)}"></iframe>`
 document.body.append(host)
 $('#app').inert=true
 host.querySelector('button').focus()
}
function updateLabel(data){
 const b=linkage,slot=$('#rules-binding')
 if(!b||!slot)return
 const id=Number(data.archive)
 const label=id?'归档 '+String(id).padStart(2,'0')+' · '+data.title:'跨工程规则与证据'
 const cur=$('#rules-current')
 cur.textContent=label;cur.title=label
 const fromSelected=id===b.number&&data.sha===b.archiveSha
 let mode='neutral',message='独立归档 · 只读'
 if(b.status==='ancestor'){
   mode='warn';message=fromSelected?'原件已改 · 仅供对照，当前版需复检':'当前原件已变更 · 需复检'
 }else if(b.status==='different'||b.status==='multiple'){
   mode='warn';message='未建立唯一匹配 · 仅供参考'
 }else if(b.status==='exact'){
   if(fromSelected){mode='match';message='原件摘要一致 · 历史记录'}
   else message='其他范围 · 只读参考'
 }
 slot.textContent=message;slot.dataset.mode=mode
}
export function rulesInfo(){
 const b=linkage||{}
 const exact=b.status==='exact',known=exact||b.status==='ancestor'
 const status=exact?'当前版本的电路原件与归档文件逐字节一致。这里显示归档记录，尚未对当前整套系统模型重新运行规则检查。':
 b.status==='ancestor'?'原件已经改变。这里的旧记录只供比对，不能用它证明当前方案通过。':
 b.status==='different'?'当前版本的电路原件没有匹配项。没有使用文件名猜测归档归属。':
 b.status==='multiple'?'当前版本包含多份电路文件，没有自动绑定其中任何一份。':'这里打开独立归档，不会把结论写入当前工程。'
 openDialog('电子设计 · 数据来源',`<div class="stack"><strong>${E($('#rules-current')?.textContent)}</strong>
 ${hint(status,exact?'ok':b.sha?'warn':'')}
 ${b.file?`<div>${row('工程版本',E(S.doc?.project.name)+' · '+ver(S.r))}${row('电路原件',E(b.file))}</div>
 <div class="sub break">当前原件摘要<div class="mono">${E(b.sha)}</div></div>`:''}
 ${known?`<div class="sub break">与版本 V${String(b.origin).padStart(2,'0')} 匹配的归档 ${String(b.number).padStart(2,'0')}　${E(b.archive)}<div class="mono">${E(b.archiveSha)}</div></div>`:''}
 <p>数据来自本机「统一规则工作台」。原生记录和工程清单涵盖 19 个工程，三类电路试验使用 Rainlily 四工位控制板，线宽试验来自第 12 号排线板。切换工程或试验只影响当前页面。</p>
 <p>点击“模型断言”中的原文或回执，工作台会先核对附件摘要。归档查看不发送模型，不执行写入或发布。</p></div>`,button('close','知道了','check','major'),'large')
}
export function downloadReceipt(){
 if(!receipt||!download)return
 const link=document.createElement('a'),url=URL.createObjectURL(new Blob([receipt.bom?'\ufeff':'',receipt.text],{type:'text/plain;charset=utf-8'}))
 link.href=url;link.download=receipt.name.split('/').pop()
 link.click();setTimeout(()=>URL.revokeObjectURL(url),5000)
}
async function readReceipt(name){
 if(name.startsWith('https:')){
  const url=new URL(name)
  if(!['www.omg.org','prodocs.lceda.cn','www.ti.com','www.st.com','datasheet.lcsc.com','cdn.sparkfun.com'].includes(url.hostname)||url.username||url.password||url.port)return
  openDialog('外部参考资料',`<div class="stack"><b>${E(url.hostname)}</b><code class="break">${E(url.href)}</code>${hint('此链接来自原规则工作台，打开将访问外部资料。')}</div>`,button('close','取消')+`<a class="rules-out" target="_blank" rel="noreferrer noopener" href="${E(url.href)}">打开资料 ↗</a>`)
  return
 }
 const res=await api('receipt',{name})
 if(!$('#rules-desk'))return
 receipt=res
 const cap=500000
 openDialog('只读附件 · '+name.split('/').pop(),`<div class="stack"><div class="sub break">${E(name)}</div>
 <pre class="rule-raw">${E(res.text.slice(0,cap))}</pre>${res.text.length>cap?hint('仅预览前 50 万个字符，下载后可查看全文。'):''}<div class="mono break sub">核对通过　${E(res.sha)}</div></div>`,
 button('close','返回')+(download?button('receipt-download','保存附件','download','major'):''),'xlarge')
}
window.addEventListener('message',ev=>{
 if(ev.origin!=='null'||!ev.data?.nrtsRules||ev.source!==$('#rule-frame')?.contentWindow)return
 if(pages.has(ev.data.page)){last=ev.data.page;updateLabel(ev.data)}
 if(typeof ev.data.receipt==='string'&&ev.data.receipt.length<=1024&&!$('#modal').open)
  work('正在核对规则附件',()=>readReceipt(ev.data.receipt))
})
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('#modal').open&&!S.busy)exitRules()})

