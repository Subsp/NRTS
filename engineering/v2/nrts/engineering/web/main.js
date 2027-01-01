import {designActions,designDialog,prepareDesignLabels,resumeAssignment} from './design-chain.js'
import {loginScene,confirmLogin} from './login-scene.js'
import {S,E,$,$$,api,work,button,square,badge,status,opt,data,row,code,hint,empty,panel,I,fmt,size,short,daytime,last,initials,roleName,actionName,stateName,kindName,can,num,br,ver,vs,isMain,head,writable,current,branchMain,revjob,tasklabel,alertBar,openDialog,closeDialog,showError,encodeFiles} from './ui.js'
import {display,unit,kind,choosePackage,packSelect,graphPanel,wireGraphic,narrowGraph} from './graph.js'
import {heading,revbar,tab,when,lineFile,checks,ruleList,editing,zipbar} from './panels.js'
import {changeView,routeView,impactView,taskName,briefCheck,vno,mergeBtn,wiring} from './journal.js'

import {overview,params,paramInfo,parameterMap,paramTable,objects,objectList,files} from './panels.js'
import {branches,timeline,reviews,storage} from './journal.js'
import {events,board,traceTable,pairChoice,members,evidence} from './modules.js'
import * as Chat from './assistant.js'
import * as Eda from './eda-workbench.js'
import * as Editor from './editor.js'
import {toolSettings} from './tool-desk.js'
import * as Preflight from './preflight.js'
import * as Terminals from './terminals.js'
import * as Previews from './previews.js'
import * as Lab from './bench.js'
import * as Motion from './motion.js'
import * as Tables from './tables.js'
import * as Device from './design.js'
import * as F from './forms.js'
import * as Workspace from './workspace.js'
import {navigation} from './workspace.js'
import {state} from './station.js'
import {hasLayout,prepareLayout,mappedTrace,keyOf} from './board-probe.js'
import * as BenchUI from './workbench.js'
import * as Diagram from './topology.js'
import * as Flow from './workflow.js'
import {showRules,exitRules,clearElectronics,rulesInfo,downloadReceipt} from './electronics.js'
const views={editor:Editor.content,topology:Diagram.content,home:overview,params,objects,files,board,branches,history:timeline,reviews,evidence,storage,events,members,assistant:Chat.assistant,...BenchUI.views}
views.workflow=Flow.content
views.bench=Lab.content
views.motion=Motion.content
views.tables=Tables.content
let setupKey=new URLSearchParams(location.hash.slice(1)).get('setup')||''
let entry=new URLSearchParams(location.hash.slice(1)).get('entry')||'projects'
if(location.hash)history.replaceState(null,'','/')
const admin=()=>S.me?.role==='admin'
const online=()=>S.doc?.repo||S.session.repo||{}
function escLogin(){
 Eda.dispose();Editor.dispose(true)
 Previews.reset(null)
 BenchUI.clear();Diagram.clear();clearElectronics();Device.exit();S.binding=null;$('#app').inert=false
 closeDialog()
 Chat.resetReceipts();S.terminal=null;S.talks=[];S.record=null;S.pair='';S.showGaps=false;S.flow=null;S.catalog=null;S.talkDraft='';S.talkFocus='';S.talkBase='';S.talkModel='';S.tables=null;S.tableImport=null;S.motion=null;S.comparedRun=null;S.bench=null
 Object.assign(S,{me:null,doc:null,p:null,b:null,r:null,projects:[],board:null,members:null,review:null,incoming:null,events:null,source:null,filter:'',page:'projects'})
}
function loginView(){
 escLogin()
 const setup=S.session.setup,hasKey=!!setupKey,btn=setup?'建立管理员并进入':'登录工作台'
 const app=$('#app')
 app.className='signin'
 app.innerHTML=`<div class="welcome"><section class="splash"><div class="login-brand"><img alt="" src="/mark.svg"><b>NRTS</b><span>工程管理</span></div>
 <div class="brand-copy"><div class="stripes"></div><h1>从模型到<br>工程基线<span>.</span></h1><p>在同一份模型上开展独立设计，<br>为每次变更保留可追溯的依据。</p></div>
 <div class="splash-bottom">LOCAL WORKSPACE　/　${E(S.session.version)}</div>
 ${loginScene()}</section>
 <section class="sign-box"><div class="entry-state" role="status"></div><div class="sign-form"><div class="caps"><i class="dot"></i> 本机工作台</div><h2>${setup?'首次设置':'登录工程库'}</h2><p>${setup?'创建第一个管理员账号。口令仅在本机校验。':'使用分配给你的本机工程账号。'}</p>
 ${setup&&!hasKey?hint('请通过启动程序输出的首次设置地址进入。若地址已丢失，请关闭服务后重新启动。','warn'):`<form id="login" class="stack">
 <label>账号<input id="user" autocomplete="username" maxlength="64" required placeholder="输入账号" autofocus></label>
 <label>口令<input id="password" type="password" autocomplete="${setup?'new-password':'current-password'}" required maxlength="256" placeholder="${setup?'15 至 256 个字符':'输入口令'}"></label>
 ${setup?'<label>确认口令<input id="confirm-pass" type="password" autocomplete="new-password" required maxlength="256"></label>':''}
 <div id="login-error" role="alert"></div>
 <button type="submit" class="major wide">${btn}${I('go')}</button></form>`}
 ${S.session.external&&!setup?button('external','外部身份登录','shield','wide spacer'):''}
 <div class="caption auth-foot">${I('lock',14)} 仅限本机访问　·　工程数据保存在本地</div></div></section></div>`
 $('#user')?.focus()
}
async function session(interactive=false){
 S.session=await api('session')
 Chat.setToolTitles(S.session.toolTitles)
 S.me=S.session.actor
 if(!S.me){loginView();return}
 Previews.reset(S.session.preview)
 setupKey=''
 if(interactive){
   closeDialog()
   const actor=S.me,scene=$('.welcome')
   try{
     const [list]=await Promise.all([api('list'),confirmLogin()])
     if(S.me!==actor||!scene?.isConnected)return
     showLibrary(list)
     if(!matchMedia('(prefers-reduced-motion: reduce)').matches){
       $('#base').animate([{opacity:0,transform:'translateY(9px)'},{opacity:1,transform:'none'}],{duration:290,easing:'ease-out'})
     }
   }catch(e){
     if(scene?.isConnected){
       scene.classList.remove('is-confirmed')
       scene.querySelector('.sign-form').inert=false
       scene.querySelector('.entry-state').textContent=''
     }
     throw e
   }
 }else await showProjects()
 await visitEntry()
}
async function visitEntry(){
 const route=entry;entry='projects'
 if(route==='electronics'){
   try{await showRules()}catch(e){showError(e)}
 }else if(route==='topology'||route==='board'){
   const options=S.projects.filter(p=>Boolean(p.summary.board)===(route==='board'))
   if(options.length===1){
     try{await loadDoc(options[0].id,null,null,'topology')}
     catch(e){await showProjects();showError(e)}
   }
 }
}
window.addEventListener('hashchange',()=>{
 const choice=new URLSearchParams(location.hash.slice(1)).get('entry')
 if(!['topology','board','electronics'].includes(choice))return
 history.replaceState(null,'','/')
 if(S.busy||$('#modal').open||!Editor.confirmLeave())return
 entry=choice
 if(S.me)work('正在打开工作区',visitEntry)
})
narrowGraph.addEventListener?.('change',()=>{
 if(S.page==='home'&&S.doc&&$('#model-graphic'))draw()
})
window.addEventListener('session-ended',()=>{if(S.session)loginView()})
const authTabs=typeof BroadcastChannel==='function'?new BroadcastChannel('nrts-workbench-identity'):null
if(authTabs)authTabs.onmessage=e=>{
 if(e.data==='changed'&&S.me){loginView();alertBar('其他标签页已更改登录会话，本页已清空。请重新登录或刷新。')}
 if(e.data==='retired'&&$('#grant-value'))closeDialog()
}
async function signIn(){
 const setup=S.session.setup,user=F.val('user'),password=$('#password').value
 if(setup&&password!==$('#confirm-pass').value)throw new Error('两次输入的口令不一致。')
 await api(setup?'setup':'login',{user,password,setup:setupKey})
 authTabs?.postMessage('changed')
 await session(true)
}
function repoLabel(){
 const d=S.doc,z=online(),j=d?.jobs||[],pending=j.filter(t=>t.state!=='verified'),bad=pending.some(t=>t.state==='failed')
 const label=d&&!d.project.shared?'仅本机':bad?'待核对':pending.length?'待同步 '+pending.length:z.online?'共享库在线':z.message
 return `<i class="dot ${bad?'fail':pending.length?'wait':!z.online?'off':''}"></i><span>${E(label||'正在连接')}</span>`
}
function toolbar(){
 if(!S.doc)return ''
 const d=S.doc
 let note=d.warning?hint(d.warning,'error'):''
 if(!head())note+=`<div class="head-banner">${I('history')}<span class="grow">正在查看 ${ver(S.r)} 历史记录。当前方案最新版本为 ${ver(d.branch.head)}。</span>${button('switch','返回最新','restore','small',data('b',S.b))}</div>`
 else if(!isMain()&&d.branch.state==='open'&&!['branches','reviews','history','board','storage','events','members'].includes(S.page)){
    if(S.page==='workflow')note+=`<div class="head-banner">${I('branches')}<span class="grow">从 ${ver(d.branch.fork)} 建立　·　主线仍为 ${ver(branchMain().head)}</span>${mergeBtn()}</div>`
 }
 return note+'<div id="new-data" hidden></div>'
}
function draw(keep=true){
 Eda.dispose();Editor.dispose()
 const railOffset=$('#rail')?.scrollTop||0
 const app=$('#app'),top=keep?$('#screen')?.scrollTop||0:0
 const same=app.dataset.p===S.p
 const collapsed=same?[...document.querySelectorAll('#rail details')].map(e=>!e.open):[]
 app.dataset.p=S.p||''
 app.className='ws '+(S.page==='topology'?'topology-active':'')
 app.dataset.view=S.page
 const eda=Eda.active()
 app.classList.toggle('ep-active',eda)
 const content=eda?Eda.content():views[S.page]()
 app.innerHTML=Workspace.header(Previews.indicator())+`<div id="base">${Workspace.rail()}<nav id="rail" aria-label="工程资源管理器">${navigation()}</nav><div class="ws-stage">${S.page==='editor'?'':Workspace.tabs()}<main id="screen"><div class="page">${toolbar()}${content}</div></main></div></div><footer id="statusbar">${Workspace.footer(repoLabel())}</footer>`
 document.querySelectorAll('#rail details').forEach((el,i)=>{if(collapsed[i])el.open=false})
 document.title=(S.doc?.project.name||'工程库')+' · NRTS'
 $('#screen').scrollTop=top
 const rail=$('#rail'),active=rail.querySelector('.selected')
 rail.scrollTop=railOffset
 if(active&&rail.clientHeight){
   const row=active.getBoundingClientRect(),clip=rail.getBoundingClientRect()
   if(row.bottom>clip.bottom)rail.scrollTop+=row.bottom-clip.bottom+10
   else if(row.top<clip.top)rail.scrollTop-=clip.top-row.top+10
 }
 if(S.page==='editor'){
   $('#bar .ws-search').insertAdjacentHTML('afterend',Editor.toolbar())
   $('#statusbar .grow').outerHTML=Editor.status()
   Editor.mount()
 }
 if(S.page==='topology')Diagram.mount()
 if(S.page==='assistant')Chat.bind(draw)
 if(eda)Eda.mount({go,preview})
 if(S.page==='motion')Motion.bind(draw)
 if(S.page==='tables')Tables.bind()
 Lab.bind(draw)
 BenchUI.bind(draw)
}
async function showProjects(){
 showLibrary(await api('list'))
}
function showLibrary(list){
 $('#toast').hidden=true
 BenchUI.forgetPath()
 Object.assign(S,{p:null,b:null,r:null,doc:null,projects:list,page:'projects',members:null,board:null,review:null,filter:'',source:null,events:null})
 closeDialog();draw(false)
}
async function loadDoc(p,b=null,r=null,page='editor',options={}){
 const d=await api('info',{p,b,r})
 if(d.revision.id!==S.r||d.branch.id!==S.b){Chat.resetReceipts();S.terminal=null;S.talks=[];S.showGaps=false;S.record=null;S.flow=null;S.pair='';S.talkDraft='';S.talkFocus='';S.talkBase='';S.tables=null;S.tableImport=null;S.motion=null;S.bench=null;S.binding=null}
 if(p!==S.p)Object.assign(S,{comparedRun:null,selected:'',pkg:'',focus:'',zoom:1,hotlink:'',paramScope:'*',boardPart:'*',objectKind:'*',pair:'',ancestors:false})
 Object.assign(S,{p,b:d.branch.id,r:d.revision.id,doc:d,source:null,board:null,review:null,branchA:'',branchB:'',incoming:null,members:null,events:null})
 if(options.edaRestore?.drawings&&options.edaRestore.p===p)state().drawingRestore=options.edaRestore.drawings
 else if(options.edaRestore)state().edaRestore=options.edaRestore
 if(options.boardTarget&&page==='board')Object.assign(state(),{net:options.boardTarget,editingNet:options.boardTarget})
 if(options.restore){
   const saved=options.restore,memory=state()
   memory.selection={...saved}
   if(saved.requirements)memory.requirements={...saved.requirements}
   if(saved.activities)memory.activities={...saved.activities}
   if(saved.probe){
    memory.net=saved.probe.net
    S.boardPart=saved.probe.part||'*'
   }
   if(page==='history'&&saved.revision&&saved.revision!==S.r){
    const record=d.history.find(v=>v.id===saved.revision)
    if(record){
     const {revision,proofs}=await api('info',{p,b:record.branch,r:record.id})
     if(S.doc===d&&revision.project===p&&revision.id===record.id)memory.inspection={revision,proofs}
    }
   }
   if(page==='reviews')options.key=saved.review
 }
 if(options.pairRestore)state().pairs=options.pairRestore
 if(options.inline)state().inlineCheck=options.inline
 if(options.actionTarget)state().activities={key:options.actionTarget,mode:'model',jump:true}
 if(options.designTarget)state().requirements={key:options.designTarget,mode:'model',jump:true}
 if((page==='layout'||page==='schematic')&&!hasLayout(page==='layout'?'board':'schematic'))page='editor'
 await go(page,options)
}
async function opened(y,page='editor',opts={}){
 await loadDoc(y.project,y.branch,y.revision,page,opts)
 if(y.warning)alertBar(y.warning,true)
}
async function go(page,{key='',keep=false,restore=null,openFinding=false}={}){
 if(page==='projects')return showProjects()
 if(page==='params'&&S.doc&&S.doc.index.parameters.length){
  const key=S.doc.index.parameters.some(v=>v.key===S.selected)?S.selected:S.doc.index.parameters[0].key
  state().diagnosis={mode:'parameters',key}
  page='issues'
 }
 if(page==='electronics')return showRules()
 if(page==='device')return Device.open()
 if(!S.doc&&page!=='members')return showProjects()
 if(page==='topology'){
   try{
    await Diagram.prepare({},true,false,restore)
    if(openFinding&&!Diagram.openFinding())page='issues'
   }
   catch(e){
    if(!S.doc||!S.me)throw e
    page='home'
    alertBar('此模型的图形面板暂不可用，已保留工程摘要。'+e.message,true)
   }
 }
 if(['activities','requirements'].includes(page))await prepareDesignLabels()
 if(page==='workflow')await Flow.prepare()
 if(page==='bench')await Lab.prepare()
 if(page==='layout'||page==='schematic')await prepareLayout(page==='layout'?'board':'schematic')
 if(page==='motion')await Motion.prepare()
 if(page==='tables')await Tables.prepare()
 if(page==='board'&&!S.board&&S.doc.revision.summary.board)S.board=await api('board',current())
 if(page==='events')S.events=await api('events',{p:S.p})
 if(page==='evidence'){S.record=await api('evidence',current());S.chosenProof=key}
 if(page==='members')S.members=await api('members')
 if(page==='reviews'){
   const r=S.doc.reviews.find(t=>t.id===key)||S.doc.reviews.find(t=>t.state==='pending')||S.doc.reviews[0]
   S.review=r?await api('review',{p:S.p,key:r.id}):null
 }
 if(!keep)S.filter=''
 S.page=page
 closeDialog();draw(keep)
}
async function reload(){
 if(!S.doc)return go(S.page)
 await loadDoc(S.p,S.b,head()?null:S.r,S.page,{key:S.page==='reviews'?S.review?.id:'',keep:true})
}
async function navigate(page){
 BenchUI.forgetPath()
 if(['workflow','reviews','branches','history','storage'].includes(page)&&S.doc)return loadDoc(S.p,S.b,head()?null:S.r,page)
 return go(page)
}
function menu(trigger,content){
 const old=$('.dropdown')
 if(old){
  old.remove()
  if(old.dataset.owner===trigger.dataset.do&&old.dataset.key===(trigger.dataset.key||''))return
 }
 const box=trigger.getBoundingClientRect()
 $('#app').insertAdjacentHTML('beforeend',`<div class="dropdown">${content}</div>`)
 const node=$('.dropdown')
 node.dataset.owner=trigger.dataset.do;node.dataset.key=trigger.dataset.key||''
 node.style.left=Math.max(2,Math.min(innerWidth-node.offsetWidth-6,box.left))+'px';node.style.top=Math.max(4,Math.min(innerHeight-node.offsetHeight-5,box.bottom+5))+'px'
}
function branchPicker(el){
 const d=S.doc
 menu(el,`<div class="cap">选择方案</div>${d.branches.map(b=>`<button data-do="switch" data-b="${b.id}" class="${S.b===b.id?'selected':''}">${I(b.id===d.project.main?'shield':'branches')}<b class="grow ellipsis">${E(b.name)}</b>${b.state==='merged'?badge('已合入'):''}${vs(b.head)}</button>`).join('')}<hr>
 ${can('branch')?button('fork','新建方案','plus'):''}${can('tag')&&d.revision.branch===d.project.main?button('tag','固定基线','tag'):''}${tab('branches','管理全部方案','branches','')}`)
}
function profile(el){
 menu(el,`<div class="cap">${E(S.me.user)}　·　${E(roleName[S.me.role])}</div><p class="caption break">${S.me.areas.includes('*')?'全部区域':E(S.me.areas.join('、')||'只读')}</p><hr>
 ${button('projects','工程库','files')}${admin()?tab('members','成员与权限','users',''):''}${button('tool-settings','设置 · 智能体工具','filter')}${button('about','本机检查与权限','info')}${button('logout','退出登录','signout')}${admin()?'<hr>'+button('stop','关闭本机服务','stop'):''}`)
}
function chooseNode(key,edge=false){
 const idx=S.doc.index,o=idx.objects.find(k=>k.key===key),l=idx.links.find(k=>k.key===key)
 if(!o&&!l)throw new Error('在当前模型范围内没有定位到该对象。')
 S.hotlink=l?.key||'';S.focus=key
 S.pkg=idx.packages.filter(k=>k===key||key.startsWith(k+'::')).sort((a,b)=>b.length-a.length)[0]||S.pkg
 S.page='home';draw()
}
function zoom(dir){
 S.zoom=dir==='fit'?1:Math.min(2.5,Math.max(.6,S.zoom+(dir==='plus' ? .15 : -.15)))
 $('#model-graphic').style.width=(S.zoom*100)+'%'
}
const intents=new WeakMap()
async function preview(kind,options,context=null){
 S.composing=kind==='combine'?options:null
 const x=Previews.needed(kind)?await Previews.start(kind,options):await api('preview',{...current(),kind,options})
 if(!x)return
 if(x.conflicts?.length)return F.conflictDialog(x)
 if(context)intents.set(x,context)
 F.previewDialog(x,context)
}
function nativeConfirmation(report){
 const u=report.upstream
 if(u?.confirmConflicts&&!$('#resolve-native')?.checked)throw new Error('请先核对 OpenSysML 冲突并明确确认。')
 if(u?.confirmDeletes&&!$('#delete-native')?.checked)throw new Error('请先核对并确认删除的元素。')
 return u?.confirmDeletes||u?.confirmConflicts?report.confirmSeal:null
}
async function plan(choices){
 S.composing=null
 const x=Previews.needed('merge')?await Previews.start('merge',{choices},branchMain().head):await api('plan',{...current(),target:branchMain().head,choices})
 if(!x)return
 if(x.conflicts?.length)return F.conflictDialog(x)
 F.previewDialog(x)
}
async function doUndo(){
 const options={target:S.revertId}
 if(!$('#undo-full')?.checked){
   options.keys=$$('.rollback:checked').map(e=>e.value)
   if(!options.keys.length)throw new Error('请选择至少一个有权限撤销的参数。')
 }
 if(isMain()){
   const y=await api('fork',{...current(),name:F.val('revert-name')})
   await opened(y,'history')
 }
 await preview('undo',options)
}
async function diffTwo(a,b){
 if(!a||!b||a===b)throw new Error('请选定两个不同版本。')
 const result=await api('compare',{p:S.p,base:a,r:b})
 S.branchA=a;S.branchB=b
 openDialog('版本差异 · '+ver(a)+' → '+ver(b),`<div class="stack"><div class="line"><span class="flex gap6">${vs(a)}${E(br(S.doc.history.find(v=>v.id===a).branch))}${I('go')}${vs(b,'focus')}${E(br(S.doc.history.find(v=>v.id===b).branch))}</span>${badge(result.delta.files.length+' 份文件变化','gold')}</div>${changeView(result)}</div>`,
 button('close','关闭')+when(a,'打开 '+ver(a),'')+when(b,'打开 '+ver(b),'major'),'xlarge')
}
function decideForm(transition){
 const withdraw=transition==='withdraw'
 openDialog(withdraw?'撤回当前申请':'退回修改',`<div class="stack"><b>${E(S.review.title)}</b>${F.noteField(withdraw?'撤回原因':'退回原因')}${hint('保存的方案版本仍然可以查阅，主线不会改变。')}</div>`,F.cancel()+button('decide',withdraw?'撤回':'确认退回','check','major',data('transition',transition)))
}
async function decide(transition){
 const key=S.review.id
 const note=F.val('note')
 let y
 try{y=await api('decide',{p:S.p,key,decision:transition,note,token:S.pending?.token})}
 catch(err){
    if(transition==='approve'&&S.me&&S.p){
      const latest=await api('review',{p:S.p,key}).catch(()=>null)
      if(latest&&latest.state!=='pending'){
        S.pending=null;closeDialog();await loadDoc(S.p,null,null,'reviews',{key})
        alertBar('该审查已失效或已处理，请核对当前状态。',true);return
      }
      const btn=$('#modal [data-do="approve"]')
      if(btn){btn.disabled=true;btn.textContent='请返回后重新复验'}
    }
    throw err
 }
 if(transition==='approve'){await opened(y,'reviews',{key});alertBar('审查已记录，主线已建立 '+ver(S.r))}
 else{await loadDoc(S.p,null,null,'reviews',{key});alertBar('处理意见已保存。')}
}

async function download(remote){
 const rev=ver(S.r),blob=await api('export',{...current(),remote},true)
 const url=URL.createObjectURL(blob),a=document.createElement('a')
 a.href=url;a.download=S.doc.project.name.replace(/[\\/:*?"<>|]/g,'-')+'-'+rev+(remote?'-仓库原件':'')+'.zip'
 document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),45000)
 if($('#modal').open)closeDialog()
 alertBar((remote?'已从共享库取回并核对':'已核对本机')+'原件，开始导出 '+rev+'。')
}
const tasks={
 ...BenchUI.actions({go,draw,preview,loadDoc,opened}),
 ...Workspace.actions({go,draw}),
 ...designActions({preview}),
 'dc-return':()=>{
  const draft=intents.get(S.pending)?.draft
  if(!draft)throw new Error('此建模预览不再有效。')
  closeDialog();designDialog(draft)
 },
 ...Chat.actions({go,draw:()=>S.page==='editor'?Editor.refreshChat():Eda.active()?Eda.refreshChat():draw(),preview,withContext:Eda.question}),
 ...Editor.actions(preview),
 'ide-open':async({file,line})=>{Editor.enterAt(file,line);await go('editor')},
 ...Lab.actions({go,draw,preview}),
 ...Motion.actions({draw}),
 ...Tables.actions({opened,preview}),
 ...Terminals.actions(),
 ...Previews.actions({loadDoc}),
 ...Device.actions({opened}),
 ...Flow.actions({opened,loadDoc,draw}),
 'electronics':showRules,'return-work':exitRules,'rules-about':rulesInfo,'receipt-download':downloadReceipt,
 ...Diagram.actions(preview,opened,x=>tasks[x.key?'ws-parameter':'nx-rule'](x)),
 'projects':showProjects,'refresh':reload,'page':({page})=>navigate(page),
 'board-line':async input=>{
   if(!S.board)S.board=await api('board',current())
   const trace=mappedTrace(S.board.traces,input)
   S.showGaps=false;S.boardPart=trace.board;S.filter='';S.pair=''
   Object.assign(state(),{net:keyOf(trace),editingNet:''})
   await go('board')
 },
 'diagram-line':async({line,file,net})=>{
   if(!S.board)S.board=await api('board',current())
   const trace=mappedTrace(S.board.traces,{line,file,net})
   await Diagram.prepare({file,view:'#interconnection',depth:0},false)
   Diagram.followLine(line,keyOf(trace))
   state().net=keyOf(trace)
   S.page='topology';closeDialog();draw(false)
 },
 'external':()=>openDialog('外部身份登录',`<div class="stack">
   <label>访问令牌<input type="password" id="id-token" autocomplete="off" autofocus maxlength="32768" spellcheck="false" placeholder="请使用签发给本工作台的访问令牌"></label>
   <p class="caption">仅使用组织为此工程库签发的短期访问令牌。请勿填入账号口令、身份令牌或刷新令牌。登录后的权限由本机成员授权决定。</p></div>`,F.cancel()+button('external-login','登录','shield','major')),
 'external-login':async()=>{
   const token=F.val('id-token')
   $('#id-token').value=''
   await api('external',{token})
   authTabs?.postMessage('changed');await session(true)
 },
 'logout':async()=>{await api('logout');authTabs?.postMessage('changed');await session()},
 'stop':()=>openDialog('关闭本机工作台',hint('将结束此工程库的所有本机连接，请先保存其他窗口的改动。已保存的版本与待同步记录会保留。','warn'),F.cancel()+button('do-stop','关闭服务','stop','danger')),
 'do-stop':async()=>{await api('stop');escLogin();$('#app').className='signin';$('#app').innerHTML='<div class="startup">已请求关闭服务。可关闭此页面，待启动窗口退出后重新打开。</div>'},
 'about':Preflight.inspect,
 'import':F.importForm,'inspect':F.inspect,
 'create':async()=>{
   const blank=S.incoming.blank,y=await F.createProject()
   await opened(y,'editor')
   alertBar(blank?'新建方案后即可编辑源码，也可从编辑菜单定义需求和功能。':'已创建初始版本，源文件保持不变。')
 },
 'open':({id})=>loadDoc(id),
 'switch':({b})=>loadDoc(S.p,b,null,BenchUI.inside(S.page)||['editor','workflow','bench','assistant','topology','params','board','files','objects','history','schematic','layout'].includes(S.page)?S.page:'home'),
 'bench-version':({b,r})=>loadDoc(S.p,b,r,'bench'),
 'pin-locate':async({key,file})=>{await Diagram.prepare({file,view:'#interconnection',depth:0},false);Diagram.focusQualified(key);closeDialog();S.page='topology';draw(false)},
 'checkout':({r})=>loadDoc(S.p,S.doc.history.find(v=>v.id===r).branch,r,['editor','topology','history','storage','files','schematic','layout'].includes(S.page)?S.page:'home'),
 'fork':({resume,key})=>{
   F.nameForm()
   if(resume==='design'||resume==='assign')Object.assign($('#modal [data-do=do-fork]').dataset,{resume,key:key||''})
 },
 'tag':()=>F.nameForm(true),
 'do-fork':async({resume,key})=>{
   const boardTarget=S.page==='board'&&$('#pair-editor')?.open?state().net:''
   const edaRestore=Eda.bookmark(true)
   const y=await api('fork',{...current(),name:F.val('entry')})
   const page=BenchUI.inside(S.page)||['editor','workflow','assistant','bench','motion','tables','topology','files','board','params','objects','history','layout','schematic'].includes(S.page)?S.page:S.doc.revision.summary.board?'board':'params'
   const designTarget=resume==='assign'?state().requirements.key:'',actionTarget=resume==='assign'?state().activities.key:''
   await opened(y,page,{boardTarget,designTarget,actionTarget,edaRestore})
   if(resume==='assign')resumeAssignment(key)
   else if(resume==='design')designDialog()
   else alertBar('已进入独立方案，主线不变。')
  },
 'do-tag':async()=>{await api('tag',{...current(),name:F.val('entry')});await reload();alertBar('基线标签已写入。')},
 'member':({user})=>F.memberForm(user),'set-member':async({existing})=>{await F.setMember(existing);await go('members');alertBar('账号与授权已保存。')},
 'edit':({key})=>F.editForm(key),'attach':F.attachForm,
 'preview-edit':()=>preview('parameters',F.changesFromForm()),
 'preview-attach':async()=>preview('attach',{files:await encodeFiles($('#attachment').files)}),
 'source':async({file,line})=>{S.source={...await api('source',{...current(),name:file}),line:Number(line||0)};F.sourceForm()},
 'identity':()=>preview('identity',{name:S.source.name}),
 'file-meta':({name})=>{const f=S.doc.revision.files[name];openDialog('文件快照',`<div class="stack"><b class="break">${E(name)}</b>${row('原件大小',size(f.bytes))}<div class="sub break">文件内容摘要<br><code>${E(f.sha)}</code></div></div>`,F.ok())},
 'checks':()=>openDialog('本版复核 · '+ver(S.r),checks(S.doc.revision.summary),F.ok(),'large'),
 'trace':async({key})=>{
    const list=await api('trace',{...current(),key})
    openDialog('关联范围 · '+display(key),`<div class="stack"><div class="line"><b class="mono break">${E(key)}</b>${badge(list.filter(r=>r.status==='candidate').length+' 个复核候选','blue')}</div>
    ${hint('复核候选依据现有声明、部件与端点关系生成，需逐项判断。上下文只用来定位，不会自动改写关联模型。')}
    ${impactView(list.slice(0,400),true)}${list.length>400?hint('只显示前 400 项。'):''}</div>`,F.ok(),'xlarge')
 },
 'board-view':()=>openDialog('本版端点变化',wiring(S.doc.revision.meta.board),F.ok(),'large'),
 'save':async()=>{
   const req=S.pending,key=req.delta.parameters[0]?.key,kind=req.operation
   const edaRestore=Eda.bookmark(false)
   const y=await api('save',{...current(),token:req.token,note:F.val('note'),confirmation:nativeConfirmation(req)})
   if(key)S.selected=key
   const intent=intents.get(req)
   if(edaRestore&&['parameters','board'].includes(kind)){
     await opened(y,S.page,{edaRestore})
     alertBar('已保存至 '+ver(S.r)+'，主线保持不变。')
     return
   }
   if(intent?.kind==='editor'||S.page==='editor'&&['parameters','source','diagram'].includes(kind)){
     await opened(y,'editor')
     alertBar('修改已保存到 '+ver(S.r)+'，主线保持不变。')
     return
   }
   if(intent?.inline){
     const topology=state().selection.topology
     await opened(y,'topology',{inline:intent.inline,restore:{topology}})
     return
   }
   if(intent?.kind==='allocation'){
     await opened(y,S.page==='activities'?'activities':'requirements',{designTarget:intent.target,actionTarget:intent.step})
     alertBar('已保存设备分配，主线保持不变。')
     return
   }
   if(intent?.kind==='design'){
     await opened(y,'requirements',{designTarget:intent.target})
     alertBar('已保存需求与功能设计到 '+ver(S.r)+'，主线保持不变。')
     return
   }
   await opened(y,kind==='undo'?'history':BenchUI.inside(S.page)&&['parameters','source'].includes(kind)?S.page:kind==='diagram'||S.page==='topology'&&kind==='parameters'?'topology':S.page==='workflow'?'workflow':kind==='lab'?'bench':kind==='register'||req.register?'tables':S.page==='motion'?'motion':req.board?'board':kind==='source'||kind==='attach'?'files':'params')
   alertBar('已保存 '+ver(S.r)+'。原文件和主线均保持不变。')
 },
 'undo':async({id})=>{const r=S.doc.history.find(x=>x.id===id);F.undoForm(id,await api('compare',{p:S.p,base:r.prev,r:id}))},
 'preview-undo':doUndo,
 'compare':()=>diffTwo(F.val('from-rev'),F.val('to-rev')),
 'diff-two':({a,b})=>diffTwo(a,b),
 'plan':()=>plan(),
 'combine':()=>{const list=S.doc.branches.filter(t=>t.id!==S.b&&t.id!==S.doc.project.main&&t.state==='open'&&t.head!==t.fork)
   openDialog('合入当前独立方案',`<div class="stack">${row('当前方案',E(br(S.b))+'　'+vs(S.r))}
    <label>选择要带入的方案<select id="other-branch">${list.map(t=>opt(t.id,t.name+' · '+ver(t.head))).join('')}</select></label>
    ${hint('只在当前方案保存一个含两个来源的新版本。来源方案和主线不动。跨区域组合需要整个项目的编辑权限。','warn')}</div>`,F.cancel()+button('preview-combine','比较并预演','merge','major'))},
 'preview-combine':()=>{const peer=S.doc.branches.find(t=>t.id===F.val('other-branch'));return preview('combine',{branch:peer.id,source:peer.head})},
 'resolve':async()=>{const choices=Object.create(null);for(let k of $$('.conflict')){const n=$('input:checked',k);if(!n)throw new Error('请为每一项冲突明确选择保留内容。');choices[k.dataset.key]=n.value}if(S.composing)return preview('combine',{...S.composing,choices});await plan(choices)},
 'submit':async()=>{const y=await api('submit',{...current(),task:$('#task-choice')?.value||'',token:S.pending.token,note:F.val('note'),confirmation:nativeConfirmation(S.pending)});await opened(y,'reviews',{key:y.review});alertBar('已提交，等待独立账号审查。')},
 'resume-review':({b})=>loadDoc(S.p,b,null,'workflow'),
 'review':({id})=>loadDoc(S.p,S.b,head()?null:S.r,'reviews',{key:id}),
 'recheck':async()=>F.previewDialog(await api('recheck',{p:S.p,key:S.review.id})),
 'approve':()=>decide('approve'),'reject':()=>decideForm('reject'),'withdraw':()=>decideForm('withdraw'),'decide':({transition})=>decide(transition),



 'confirm':async()=>F.readback(await api('confirm',current())),
 'receipt':({seq})=>F.showReceipt(S.doc.jobs.find(x=>x.seq===Number(seq))),
 'event':({id})=>F.eventInfo(S.events.events.find(x=>x.seq===Number(id))),
 'repo-restart':async()=>{await api('restartRepo',current());await reload();alertBar('正在重启本机共享服务。已有提交和队列保留。')},
 'retry':async()=>{await api('retry',current());await reload();alertBar('已请求核对及重试。')},
 'share':()=>openDialog('启用共享仓库',hint('将复制所有历史版本与原件、方案和标签到本机共享仓库。后续变更也会自动排队。'),F.cancel()+button('do-share','加入同步队列','storage','major')),
 'do-share':async()=>{await api('share',current());await reload()},
 'download':()=>download(false),'download-server':()=>download(true),
 'grant':async()=>{const y=await api('grant',current());authTabs?.postMessage('retired');if(S.me)F.grantForm(y)},
 'revoke':async()=>{await api('revoke');authTabs?.postMessage('retired');closeDialog();alertBar('本账号的外接客户端凭据已撤销。网页会话仍保留。')}
}
function updateResults(){
 const fn={board:traceTable,params:paramTable,objects:objectList}[S.page]
 if(fn&&$('#found'))$('#found').innerHTML=fn()
 if(S.page==='params'&&$('#nx-param-map')){$('#nx-param-map').innerHTML=parameterMap();$('#param-detail').innerHTML=paramInfo()}
 if(S.page==='board'&&$('#pair-detail'))$('#pair-detail').innerHTML=pairChoice()
}
function direct(op,t,x){
 switch(op){
 case 'close':closeDialog();S.incoming=null;break
 case 'ws-menu':menu(t,Workspace.menuItems(x.key));break
 case 'profile':profile(t);break
 case 'tool-settings':toolSettings();break
 case 'branch-picker':branchPicker(t);break
 case 'nav':$('#rail').classList.toggle('open');break
 case 'pick-proof':S.chosenProof=x.key;draw();break
 case 'pair-here':{
   const t=S.board.traces.find(t=>keyOf(t)===x.net)
   const target=t&&S.board.options.find(v=>v.board===t.board&&v.lines.includes(t.line))
   if(!target)throw new Error('未定位到这条连接的可交换端点。')
   Object.assign(state(),{net:x.net,editingNet:x.net})
   S.pair=target.key
   updateResults()
   $('#pair-editor')?.scrollIntoView({block:'nearest'})
   break
 }
 case 'trace-mode':state().editingNet='';S.showGaps=x.kind==='unmapped';S.filter='';draw();break
 case 'gap':{
  const item=S.board.unmapped.find(v=>v.net_record===Number(x.record)&&x.board===v.board),scope=S.board.boards.find(b=>b.key===item.board)
  openDialog('未映射网络 · '+item.net,`<div class="stack"><div>${row('版图',E(scope.name+' / '+scope.layout))}${row('原件记录',String(item.net_record))}${row('归属焊盘',fmt(item.pads))}</div><div><h3>端子与归网记录号</h3><pre class="codebox spacer">${E(item.records.map((n,i)=>(item.terminals[i]||'未命名')+'　'+n+(item.ambiguous_records?.includes(n)?'　同名焊盘':'')).join('\n')||'无')}</pre></div>${hint('未在本版系统模型找到对应连接。请对照电路原件与模型覆盖范围后再判断。','warn')}</div>`,F.ok())
  break
 }
 case 'read-mode':
   for(const mode of ['files','dir','blank'])$('#pick-'+mode).hidden=x.type!==mode
   $('#source-extra').closest('label').hidden=$('#import-hint').hidden=x.type==='blank'
   $$('[data-do="read-mode"]').forEach(el=>el.classList.toggle('active',el===t))
   break
 case 'add-rule':F.addRule();break
 case 'add-term':F.addTerm(t);break
 case 'remove-term':t.closest('.sum-term').remove();break
 case 'remove-rule':t.closest('.new-rule').remove();break
 case 'remove-goal':t.closest('.target-input').remove();break
 case 'add-area':{const area=$('#area-list');area.value=x.area==='*'?'*':Array.from(new Set([...area.value.split(/\n/).filter(a=>a&&a!=='*'),x.area])).join('\n');break}
 case 'graph-node':case 'graph-edge':case 'select-object':chooseNode(x.key,op==='graph-edge');break
 case 'attribute':S.selected=x.k||x.key;if(S.page!=='params'){state().diagnosis={key:S.selected,mode:'parameters'};S.page='issues';draw(false)}else{$$('#found tr[data-k]').forEach(n=>n.classList.toggle('selected',n.dataset.k===S.selected));$('#param-detail').innerHTML=paramInfo();$('#nx-param-map').innerHTML=parameterMap()}break
 case 'plus':case 'minus':case 'fit':zoom(op);break
 case 'flip':{const a=$('#from-rev'),b=$('#to-rev'),r=b.value;b.value=a.value;a.value=r;break}
 case 'reveal':{const g=$('#grant-value');g.type=g.type==='password'?'text':'password';if(g.type==='text')g.select();break}
 default:throw new Error('操作未绑定，请刷新。')
 }
}
const waitMsgs={
 'terminal-run':'正在独立重读原理图、封装与焊盘','terminal-peer':'正在从对端反向核对原件',
 'terminal-pad':'正在从焊盘重读原理图与版图','terminal-cite':'正在按端子核对本版原件',
 'terminal-page':'正在重新核对本页同网端点','terminal-back':'正在复核上一端子',
 'about':'正在核对本机组件和当前账号的权限范围',
 'local-evidence':'正在本机逐项核对助手工具，不连接模型服务',
 'device-copy':'正在核对交接资料与原生拓扑', 'lab-adopt':'正在核对候选、原件和复验回执', 'lab-export':'正在逐件核对试验导出包', 'copy-case':'正在核对原件、构建模型与版本库','preview-variant':'正在核对端点与删除清单','rehearse':'正在从本版文件重建模型并重算判据','export-audit':'正在核验原件和操作记录',
 'open-binding':'正在复核物理引脚、原生元素和本版提交','top-preview':'正在回写候选模型并独立复核','electronics':'正在核对电子设计工作台',
 inspect:'正在读取模型和配对原件',create:'正在保存初始版本与原件快照',open:'正在装载工程索引',plan:'合成两侧改动并重新校验',recheck:'从冻结的文件重新编译并复验',
 save:'正在写入新版本与文件清单',approve:'正在核对两侧版本并写入主线',compare:'正在计算差异',confirm:'正在访问共享仓库的历史图',
 'download-server':'从历史提交取回原件并核验摘要','preview-edit':'正在重新校验并分析影响','preview-undo':'正在执行逆向差异检查',
 'ide-save':'正在解析和校验整份模型','ide-diagram':'正在核对图形修改',board:'核对端点与归网记录'
}
document.addEventListener('click',e=>{
 if(S.busy)return
 const t=e.target.closest('[data-do]'),op=t?.dataset.do
 if(!['profile','branch-picker','ws-menu'].includes(op))$('.dropdown')?.remove()
 if(op!=='nav')$('#rail')?.classList.remove('open')
 if(Eda.active()&&Eda.intercept(e,tasks,op)){e.preventDefault();return}
 if(Editor.direct(e.target)){e.preventDefault();return}
 if(!t||t.disabled)return
 e.preventDefault()
 if(S.page==='editor'){
   if(op==='turn-stop')return
   if(op==='ask'){tasks.ask().catch(showError);return}
   if(op==='source'){Editor.follow(t.dataset.file,t.dataset.line).catch(showError);return}
   if(op==='nav'){$('#ide-tools [data-pane="explorer"]').click();return}
   if(op==='page'&&t.dataset.page==='editor'){closeDialog();Editor.showGroup();return}
   const leave=['page','projects','switch','checkout','do-fork','refresh','logout','stop','calc-resume','ws-parameter','nx-rule','nx-object','pin-locate','answer-target','attribute','ws-diagnose','question-at','create','copy-case','review','ide-open','nx-locate','ws-design','ws-attribute','ws-issue','do-tag','register-create']
   if(leave.includes(op)&&!Editor.confirmLeave())return
   if(op==='adopt'&&Editor.unsaved()){alertBar('请先保存或还原源码草稿，再采用助手建议。',true);return}
 }
 const input=t.dataset
 if(t.closest('#ws-results'))closeDialog()
 if($('#dialog-error'))$('#dialog-error').hidden=true
 if(Diagram.direct(op,input))return
 if(tasks[op])work(waitMsgs[op]||'正在处理',()=>tasks[op](input))
 else try{direct(op,t,input)}catch(err){showError(err)}
})
// Accept files only on the project centre. A drop is an inspection request,
 // never a commit to a project, upload to the shared library or overwrite.
const fileDrag=e=>e.dataTransfer?.types.includes('Files')
const acceptsDrop=()=>S.me?.role==='admin'&&S.page==='projects'&&!S.busy&&!$('#modal').open
document.addEventListener('dragover',e=>{
 if(!fileDrag(e))return
 e.preventDefault()
 const ready=acceptsDrop()
 e.dataTransfer.dropEffect=ready?'copy':'none'
 $('#app').classList.toggle('ws-dragging',ready)
})
document.addEventListener('dragleave',e=>{if(!e.relatedTarget)$('#app').classList.remove('ws-dragging')})
document.addEventListener('drop',e=>{
 $('#app').classList.remove('ws-dragging')
 if(!fileDrag(e))return
 e.preventDefault()
 if(!acceptsDrop())return
 const files=[...e.dataTransfer.files]
 work(waitMsgs.inspect,()=>F.inspectDrop(files))
})
document.addEventListener('submit',e=>{e.preventDefault();if(e.target.id==='login')work('正在验证账号',signIn)})
document.addEventListener('keydown',e=>{
 if(S.me&&!S.busy&&!$('#modal').open&&(e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){
  e.preventDefault(); Workspace.quickFind();return
 }
 if(e.key==='Escape'&&!S.busy&&!$('#modal').open&&!$('.dropdown')&&!e.target.matches('#top-find'))Diagram.closeCheck()
 if(e.key==='Escape'){$('.dropdown')?.remove();$('#rail')?.classList.remove('open')}
 if(!S.busy&&!e.isComposing&&S.page==='board'&&e.target.matches('#found tr[data-net]')&&['ArrowUp','ArrowDown','Enter',' '].includes(e.key)){
  e.preventDefault()
  const t=e.key==='ArrowDown'?e.target.nextElementSibling:e.key==='ArrowUp'?e.target.previousElementSibling:e.target
  if(t?.dataset.net)t.click()
  return
 }
 if(!S.busy&&!e.isComposing&&!e.defaultPrevented&&['Enter',' '].includes(e.key)&&e.target.matches('[role="button"]:not(button),tr[data-do="attribute"]')){
  e.preventDefault()
  if(!e.repeat)e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}))
  return
 }
 if(e.key==='Enter'&&!e.isComposing&&!e.repeat&&e.target.matches('#note,#entry,#project-title'))$('#modal footer button.major')?.click()
})
$('#modal').addEventListener('cancel',e=>{e.preventDefault();if(!S.busy)closeDialog()})
document.addEventListener('input',e=>{
 const t=e.target
 if(t.id==='query'){S.filter=t.value;updateResults()}
 if(t.matches('.parameter-entry'))t.closest('.param-edit').classList.toggle('modified',t.value!==t.dataset.old)
})
document.addEventListener('toggle',e=>{
 if(e.target.id==='pair-editor'&&e.target.isConnected)state().editingNet=e.target.open?state().net:''
},true)
document.addEventListener('change',e=>{
 const t=e.target
 if(t.matches('.rhs')){const row=t.closest('.rule-choices');$('.rhs-value',row).hidden=!!t.value;$('.rule-offset',t.closest('.new-rule')).hidden=!t.value;row.classList.toggle('paired',!!t.value)}
 if(t.matches('#source-files,#source-dir')&&t.files.length&&!$('#project-title').value)$('#project-title').value=(t.files[0].webkitRelativePath?.split('/')[0]||t.files[0].name.replace(/\.[^.]+$/,'')).slice(0,80)
 switch(t.id){
 case 'param-scope':S.paramScope=t.value;updateResults();break
 case 'board-filter':S.boardPart=t.value;state().editingNet='';updateResults();break
 case 'obj-kind':S.objectKind=t.value;updateResults();break
 case 'pack-group':S.pkg=t.value;S.focus='';S.zoom=1;S.hotlink='';draw();break
 case 'pair-choice':S.pair=t.value;$('#pair-detail').innerHTML=pairChoice();break
 case 'ancestors':S.ancestors=t.checked;state().inspection=null;S.branchA='';S.branchB='';draw(false);break
 case 'all-projects':$$('.project-check').forEach(x=>x.disabled=t.checked);break
 case 'account-role':$('#scope-areas').hidden=['reader','admin'].includes(t.value);$('#scope-projects').hidden=t.value==='admin';break
 case 'undo-full':$$('.rollback').forEach(x=>x.disabled=t.checked);break
 }
})
let active=Date.now(),checking=false
for(let name of ['pointerdown','keydown','wheel','focus'])window.addEventListener(name,()=>active=Date.now(),{passive:true})
setInterval(async()=>{
 const d=S.doc
 if(!S.me||!d||S.busy||checking||document.hidden||Date.now()-active>120000||$('#modal').open||$('.dropdown'))return
 checking=true
 try{
   const y=await api('poll',{p:S.p})
   if(S.doc!==d||S.busy||$('#modal').open)return
   const diff=d.jobs.length!==y.jobs.length||d.jobs.some((x,i)=>x.state!==y.jobs[i]?.state)||d.repo.online!==y.repo.online||d.repo.message!==y.repo.message||d.repo.activity!==y.repo.activity
   d.jobs=y.jobs;d.repo=y.repo
   if(diff&&['storage','files'].includes(S.page)){const t=$('#screen').scrollTop;draw();$('#screen').scrollTop=t}
   else if(diff){$('#repo-indicator').innerHTML=repoLabel()}
   if(y.newest!==d.history[0].number||y.main!==branchMain().head||d.generation&&y.generation!==d.generation){
      const block=$('#new-data')
      if(block){block.innerHTML=`<div class="head-banner"><span class="grow">工程、审查或方案已更新。当前页面仍保留打开时的内容。</span>${button('refresh','载入更新','refresh','small')}</div>`;block.hidden=false}
   }
 }catch{}finally{checking=false}
},4000)
session().catch(e=>{$('#app').innerHTML='<div class="startup">'+E(e.message)+'</div>'})
