export const $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>Array.from(r.querySelectorAll(s))
export const S={me:null,session:null,projects:[],doc:null,p:null,b:null,r:null,page:'home',focus:'',pkg:'',selected:'',
  menu:false,branchA:'',branchB:'',comparison:null,board:null,review:null,events:null,members:null,busy:false,
  filter:'',source:null,raw:false,changes:{},claims:null,readback:null,zoom:1,shown:'',hotlink:'',viewMode:'logic'}
export const E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
export const fmt=n=>new Intl.NumberFormat('zh-CN').format(n??0)
export const short=(s,n=9)=>String(s||'—').slice(0,n)
export const size=n=>n>1048576?(n/1048576).toFixed(2)+' MB':n>1024?(n/1024).toFixed(1)+' KB':n+' 字节'
export const daytime=(x,full=false)=>{if(!x)return '—';const d=new Date(x),p=n=>String(n).padStart(2,'0');return (full?d.getFullYear()+'-':'')+p(d.getMonth()+1)+'-'+p(d.getDate())+' '+p(d.getHours())+':'+p(d.getMinutes())}
export const last=k=>(k||'').split('::').pop()
export const initials=n=>Array.from(n||'工').slice(0,1).join('').toUpperCase()
export const roleName={admin:'管理员',engineer:'工程师',reviewer:'审查员',reader:'读者'}
export const actionName={diagram:'拓扑编辑',import:'导入原件',source:'编辑模型原文',parameters:'修改参数',board:'板级改线',undo:'局部撤销',attach:'更新附件',fork:'新建方案',tag:'基线标签',submit:'申请合稿',merge:'合入主线',approve:'复核通过',withdraw:'撤回审查',reject:'退回方案',recheck:'独立复验',synced:'仓库核验',sync_error:'同步暂停',retry:'重新核对',share:'启用共享',export:'导出工程',grant:'授权助手',tool:'工具调用'}
export const stateName={open:'开发中',merged:'已合入',pending:'待审查',stale:'已过期',approved:'已合入',rejected:'已退回',withdrawn:'已撤回',queued:'等待同步',running:'同步中',verified:'回读一致',failed:'待核对',holds:'通过',fails:'未通过',unknown:'未决',unverified:'需复核',initial:'初始记录',reviewed:'已复验'}
export const kindName={part:'部件',part_def:'部件定义',port:'端口',port_def:'端口定义',package:'包',connection:'连接',attribute:'属性',requirement:'需求',reference:'引用',item:'对象',action:'动作',constraint:'约束',interface:'接口',attribute_def:'属性定义',allocation:'分配'}
export const icons={
 sideLeft:'M3 4h18v16H3zM9 4v16',sideRight:'M3 4h18v16H3zM15 4v16',
 wrap:'M3 6h18M3 11h14a3 3 0 0 1 0 6h-5m3-3-3 3 3 3M3 17h5',
 errorCircle:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M9 9l6 6m0-6-6 6',
 play:'M7 4l12 8-12 8Z',pause:'M8 4v16M16 4v16',
 star:'M12 3l2.8 5.7 6.2.9-4.5 4.4 1.1 6.3-5.6-3-5.6 3 1.1-6.3L3 9.6l6.2-.9Z',
 pulse:'M2 12h4l3-8 5 16 3-11 2 3h3',
 pcb:'M4 3h16v18H4ZM7 8a2 2 0 1 0 4 0 2 2 0 1 0-4 0M13 15a2 2 0 1 0 4 0 2 2 0 1 0-4 0M11 8h5V3M4 16h4v-1h5',
 route:'M5 4a2 2 0 1 0 0 4 2 2 0 1 0 0-4M19 16a2 2 0 1 0 0 4 2 2 0 1 0 0-4M7 6h10a3 3 0 1 1 0 6H7a3 3 0 1 0 0 6h10',
 cable:'M4 3v4M8 3v4M2 7h8v3a4 4 0 1 1-8 0ZM6 14v3a3 3 0 0 0 6 0V7a3 3 0 0 1 6 0v3m-4 4a4 4 0 1 1 8 0v3h-8zM16 17v4M20 17v4',
 settings:'M5 6h5m4 0h5M5 12h2m4 0h8M5 18h8m4 0h2 M10 4h4v4h-4ZM7 10h4v4H7ZM13 16h4v4h-4Z',
 scan:'M3 8V5a2 2 0 0 1 2-2h3M16 3h3a2 2 0 0 1 2 2v3M3 16v3a2 2 0 0 0 2 2h3m8 0h3a2 2 0 0 0 2-2v-3M8 11a3.5 3.5 0 1 0 7 0 3.5 3.5 0 1 0-7 0M14 14l3 3',
 camera:'M3 7h4l2-3h6l2 3h4v13H3z M8 13a4 4 0 1 0 8 0 4 4 0 1 0-8 0',
 circuit:'M3 17h3l3-11 5 14 3-10 2 7h2 M4 4h2 M18 4h2',
 home:'M3 3h7v8H3z M14 3h7v5h-7z M14 12h7v9h-7z M3 15h7v6H3z',
 model:'M12 3 2 8l10 5 10-5-10-5Z M2 12l10 5 10-5 M2 16l10 5 10-5',
 files:'M3 5h7l2 3h9v12H3z M3 11h18',
 board:'M6 6h12v12H6z M9 9h6v6H9z M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4',
 branches:'M6 3v12 M18 9c0 5-12 2-12 6 M6 15a3 3 0 1 1-.01 0 M18 3a3 3 0 1 1-.01 0',
 review:'M8 5H4v16h16V5h-4 M8 3h8v4H8z M8 14l3 3 5-6',
 history:'M4 5v5h5 M4.5 9a8.5 8.5 0 1 1 .3 7.2 M12 7v5l3 2',
 storage:'M4 6c0-4 16-4 16 0s-16 4-16 0v12c0 4 16 4 16 0V6 M4 12c0 4 16 4 16 0',
 log:'M5 3h14v18H5z M9 8h6M9 12h6M9 16h4',
 users:'M9 4a3.5 3.5 0 1 1-.01 0 M2.5 20v-2a6.5 4 0 0 1 13 0v2 M16 5a3 3 0 0 1 0 6 M18 14c3 0 4 2 4 4v2',
 assistant:'M3 4h18v13H9l-5 4v-4H3z M7 8l3 3-3 3 M13 14h4',
 plus:'M12 4v16M4 12h16',down:'m6 9 6 6 6-6',right:'m9 5 7 7-7 7',left:'m15 5-7 7 7 7',
 go:'M4 12h16m-6-6 6 6-6 6',up:'M12 20V4m-6 6 6-6 6 6',
 tag:'M4 4h9l8 8-9 9-8-8Z M9 8a1 1 0 1 1-.01 0',
 edit:'M4 20l4-1L21 6l-3-3L5 16l-1 4Z M15 6l3 3 M12 20h8',
 search:'M10.5 4a6.5 6.5 0 1 1-.01 0 M15 15l6 6',filter:'M4 6h16M6 12h12M9 18h6',
 check:'M4 12l5 5L20 6',clock:'M12 3a9 9 0 1 1-.01 0 M12 7v6l3 1.5',
 shield:'M12 2l8 3v7c0 5-4 8-8 10-4-2-8-5-8-10V5z M8 12l3 3 5-6',
 arrow:'M5 18V9a3 3 0 0 1 3-3h11 m-4-4 4 4-4 4',refresh:'M3 4v6h6 M21 20v-6h-6 M3 10a9 9 0 0 1 17-3 M21 14a9 9 0 0 1-17 3',
 graph:'M3 8h6v8H3zM15 3h6v6h-6zM15 15h6v6h-6zM9 12h3V6h3M12 12v6h3',
 close:'M5 5l14 14M5 19 19 5',warn:'M12 3 2 21h20Z M12 10v4m0 3v.1',
 source:'M5 3h9l5 5v13H5z M13 3v6h6M9 13h6M9 17h5',
 code:'m7 6-6 6 6 6M17 6l6 6-6 6M14 3l-4 18',merge:'M12 21V4m-5 5 5-5 5 5M3 20v-3c0-4 9-3 9-8M21 20v-3c0-4-9-3-9-8',
 restore:'M3 5v7h7 M3 12c5-9 18-6 18 3 0 3-3 6-7 6',signout:'M10 4H4v16h6 M10 12h11m-5-5 5 5-5 5',
 upload:'M3 16v5h18v-5 M12 16V3M7 8l5-5 5 5',
 download:'M3 16v5h18v-5 M12 3v13m-5-5 5 5 5-5',
 eye:'M2 12c5-10 15-10 20 0-5 10-15 10-20 0Z M12 9a3 3 0 1 1-.01 0',
 pin:'M3 12h4m10 0h4M12 3v4m0 10v4 M12 5a7 7 0 1 1-.01 0 M12 11a1 1 0 1 1-.01 0',
 fit:'M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5',
 minus:'M5 12h14', swap:'M3 7h18l-4-4 M21 17H3l4 4',
 box:'M12 2 3 7v10l9 5 9-5V7Z M3 7l9 5 9-5M12 12v10',
 info:'M12 3a9 9 0 1 1-.01 0 M12 11v5m0-9v.5',
 more:'M5 11a1 1 0 1 1-.01 0 M12 11a1 1 0 1 1-.01 0 M19 11a1 1 0 1 1-.01 0',
 lock:'M5 10h14v11H5z M8 10V7a4 4 0 1 1 8 0v3 M12 14v3',
 diff:'M8 4H3v16h5M16 4h5v16h-5 M12 7v10M9 10h6M9 15h6',
 menu:'M3 5h18M3 12h18M3 19h18',doc:'M4 4h16v16H4zM8 9h8M8 13h8M8 17h4',
 terminal:'M3 4h18v16H3zM7 9l3 3-3 3m6 0h4',stop:'M12 2v10M6 5a9 9 0 1 0 12 0',
 xlink:'M5 5h6M5 5v14h14v-6 M11 13l9-9m-7 0h7v7'
}
export const I=(id,n=17)=>'<svg aria-hidden="true" width="'+n+'" height="'+n+'" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="'+(icons[id]||icons.box)+'"/></svg>'
export const button=(op,label,icon,cls='',props='')=>'<button type="button" class="'+cls+'" data-do="'+op+'" '+props+'>'+(icon?I(icon):'')+E(label)+'</button>'
export const square=(op,label,icon,props='')=>'<button type="button" data-do="'+op+'" class="square" aria-label="'+E(label)+'" title="'+E(label)+'" '+props+'>'+I(icon)+'</button>'
export const badge=(label,kind='')=>'<span class="badge '+kind+'">'+E(label)+'</span>'
export const status=x=>badge(stateName[x]||x,({approved:'ok',verified:'ok',reviewed:'ok',holds:'ok',open:'blue',pending:'gold',queued:'gold',running:'blue',stale:'gold',failed:'bad',fails:'bad',rejected:'bad',unverified:'gold'})[x]||'')
export const opt=(value,label,current)=>'<option value="'+E(value)+'" '+(value===current?'selected':'')+'>'+E(label)+'</option>'
export const data=(k,v)=>'data-'+k+'="'+E(v)+'"'
export const row=(label,value,cls='')=>'<div class="pair '+cls+'"><span>'+E(label)+'</span><strong>'+value+'</strong></div>'
export const code=(x,n=10)=>'<code title="'+E(x)+'">'+E(short(x,n))+'</code>'
export const hint=(label,kind='')=>'<div class="notice '+kind+'">'+I(kind==='warn'?'warn':'info')+'<span>'+E(label)+'</span></div>'
export const empty=(title,detail='',actions='',icon='files')=>'<div class="empty">'+I(icon,32)+'<b>'+E(title)+'</b><p>'+E(detail)+'</p>'+actions+'</div>'
export function panel(title,body,tools='',cls=''){return '<section class="panel '+cls+'"><div class="panel-head"><h3>'+E(title)+'</h3>'+tools+'</div>'+body+'</section>'}
export const can=x=>S.doc?.allowed?.includes(x)
export const num=id=>S.doc?.history?.find(v=>v.id===id)?.number
export const br=id=>S.doc?.branches?.find(b=>b.id===id)?.name||'—'
export const ver=id=>'V'+String(num(id)||0).padStart(2,'0')
export const vs=(id,cls='')=>'<span class="ver '+cls+'">'+E(ver(id))+'</span>'
export const isMain=()=>S.b===S.doc.project.main
export const head=()=>S.doc.branch.head===S.r
export const writable=()=>head()&&!isMain()&&S.doc.branch.state==='open'&&['admin','engineer'].includes(S.me.role)
export const current=()=>({p:S.p,b:S.b,r:S.r})
export const branchMain=()=>S.doc.branches.find(b=>b.id===S.doc.project.main)
export const revjob=id=>S.doc.jobs.find(j=>j.action==='revision'&&j.object===id)
export const tasklabel=r=>actionName[r.action]||r.action
Object.assign(actionName,{combine:'合入独立方案',identity:'补充稳定标识',ask:'授权本轮对话',answer:'模型应答记录'})
Object.assign(actionName,{rehearse:'本版复算',worklog:'变更任务',workexport:'导出工作记录',sample:'样本副本',bench:'电路试验',lab:'采纳电路候选'})
Object.assign(actionName,{revoke:'撤销外接授权',toolCheck:'自检工具连接',localEvidence:'助手本机取证'})
Object.assign(actionName,{toolDebug:'人工调试助手工具'})
Object.assign(actionName,{registerCreate:'工程表建模',register:'工程表与模型联动',motion:'状态回放',designImport:'器件设计交接',circuitBinding:'逐脚绑定核对',restartRepo:'重启共享服务'})
export function alertBar(msg,bad=false){
 const node=$('#toast');node.hidden=false;node.className=bad?'error':'';node.textContent=msg;clearTimeout(S.toast)
 S.toast=setTimeout(()=>{node.hidden=true},bad?7000:3400)
}
export function openDialog(name,body,footer='',cls=''){
 let d=$('#modal');d.className=cls;d.innerHTML='<header><h2 id="modal-title">'+E(name)+'</h2>'+square('close','关闭','close')+'</header><div id="dialog-body">'+body+'</div><div id="dialog-error" role="alert" hidden></div>'+(footer?'<footer>'+footer+'</footer>':'')
 if(!d.open)d.showModal();$('#dialog-body').scrollTop=0
 const first=d.querySelector('[autofocus]');if(first)first.focus()
}
export function closeDialog(){const d=$('#modal');if(d.open)d.close();d.innerHTML='';S.pending=null}
export function showError(e){
 const msg=e?.message||String(e),slot=$('#dialog-error')
 if($('#modal').open&&slot){slot.hidden=false;slot.textContent=msg}
 else if($('#login-error')){$('#login-error').textContent=msg}
 else alertBar(msg,true)
}
export async function work(text,fn) {
 if(S.busy)return
 const busy=$('#busy'),modal=$('#modal');S.busy=true
 $('#busy span').textContent=text;busy.hidden=false;document.body.classList.add('pending')
 const begin=performance.now(),clock=setInterval(()=>{
   const seconds=Math.floor((performance.now()-begin)/1000)
   if(seconds>=2&&!$('#live-tools')){
     const value=text+'　·　'+(seconds>=60?Math.floor(seconds/60)+' 分 ':'')+(seconds%60)+' 秒'
     $('#busy span').textContent=value
     if(modal.open)modal.dataset.busyText=value
   }
 },1000)
 if(modal.open){modal.dataset.busyText=text;modal.setAttribute('aria-busy','true')}
 try{return await fn()}catch(e){showError(e)}finally{
   clearInterval(clock);S.busy=false;busy.hidden=true;document.body.classList.remove('pending');modal.removeAttribute('aria-busy');delete modal.dataset.busyText
 }
}
export async function api(op,payload={},file=false){
 let res
 try{res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-NRTS':'engineering'},body:JSON.stringify({op,...payload})})}
 catch(e){throw new Error('连接中断。请重新打开工作台后核对历史版本，避免重复提交。')}
 if(res.status===401){window.dispatchEvent(new Event('session-ended'));throw new Error('会话已失效。请重新登录，若仍无法进入，请联系管理员核对账号与授权。')}
 if(file&&res.ok)return res.blob()
 const body=await res.json()
 if(!res.ok)throw new Error(body.error||'操作未完成。')
 return body
}
export async function encodeFiles(list,dir=false){
 let files=Array.from(list||[])
 if(dir)files=files.filter(f=>/\.(sysml|kerml)$/i.test(f.name))
 if(!files.length)throw new Error('未选择系统模型或附件。')
 if(files.length>250||files.reduce((n,v)=>n+v.size,0)>134217728)throw new Error('每批最多 250 份文件，总共 128 MB。')
 const arr=[]
 for(let f of files){
    const name=dir?f.webkitRelativePath.split('/').slice(1).join('/'):f.name
    const data=await new Promise((resolve,reject)=>{const rr=new FileReader();rr.onload=()=>resolve(rr.result.split(',')[1]);rr.onerror=()=>reject(new Error('文件读取失败'));rr.readAsDataURL(f)})
    arr.push({name,data})
 }
 return arr
}

