import {S,E,$,$$,api,work,button,square,badge,status,opt,data,row,code,hint,empty,panel,I,fmt,size,short,daytime,last,initials,roleName,actionName,stateName,kindName,can,num,br,ver,vs,isMain,head,writable,current,branchMain,revjob,tasklabel,alertBar,openDialog,closeDialog,showError,encodeFiles} from './ui.js'
import {display,unit,kind,choosePackage,packSelect,graphPanel,wireGraphic} from './graph.js'
import {heading,revbar,tab,when,lineFile,checks,ruleList,editing,zipbar} from './panels.js'
import {changeView,nativeDiff,routeView,impactView,taskName,briefCheck,vno,mergeBtn,wiring,reviewTask} from './journal.js'

export const cancel=()=>button('close','取消')
export const ok=()=>button('close','知道了','','major')
export const val=(id,need=true)=>{let n=$('#'+id),s=n?.value?.trim()||'';if(!s&&need){n?.focus();throw new Error('请填写必填项。')}return s}
export const noteField=(label='修改说明',text='')=>`<label class="note-field">${label}<input id="note" placeholder="说明变更目的，最多 180 字" maxlength="180" value="${E(text)}" autocomplete="off" required></label>`
const editable=key=>S.me.role==='admin'||S.me.areas.some(k=>k==='*'||key===k||key.startsWith(k+'::'))
export function importForm(){
 S.incoming=null
 openDialog('新建或导入工程',`<div class="stack">
 <div class="line"><span class="caption">从设备、接线和参数登记表开始</span>${button('table-new','从工程表格建模','files','small')}</div>
 <label>工程名称<input type="text" id="project-title" maxlength="80" placeholder="填写易于识别的名称" autofocus></label>
 <div><div class="tabbar"><button class="active" data-do="read-mode" data-type="files">选择文件</button><button data-do="read-mode" data-type="dir">选择模型目录</button><button data-do="read-mode" data-type="blank">从需求开始</button></div>
 <label class="drop" id="pick-files"><span>${I('files',23)} 选择一个或多个模型，也支持本工作台导出的工程包</span>
 <input type="file" accept=".sysml,.kerml,.zip" id="source-files" multiple></label>
 <label class="drop" id="pick-dir" hidden><span>${I('files',23)} 保留目录层级，只读入 .sysml 与 .kerml 文件</span>
 <input type="file" id="source-dir" webkitdirectory multiple></label>
 <div id="pick-blank" hidden>将建立仅含空白模型包的 Project.sysml。确认初始版本后，可以在独立方案中添加需求、动作与设备。</div></div>
 <label>配套原件或附件（可选）<input type="file" id="source-extra" multiple>
 <small>电路联动请同时选择 D00.sysml 及其配套的 .epro2 工程。</small></label>
 <label class="check"><input id="shared" type="checkbox" ${S.session.repo?.message==='仅本地模式'?'':'checked'}><span><b>同时写入本机共享仓库</b> <small>每次保存后排队同步，离线时保留待办。</small></span></label>
 <div id="import-hint">${hint('原始文件保持不变，导入前会进行模型解析和校验。')}</div></div>`,cancel()+button('inspect','解析并检查','go','major'),'large')
}

export function grantForm(x){
 openDialog('临时助手授权',`<div class="stack">${hint('仅显示本次。请仅交给可信的本机客户端，不要发往对话或放入截图。有效期 15 分钟。','warn')}
 ${row('本机端口',E(location.port))}<label>临时凭据<input id="grant-value" class="mono" value="${E(x.grant)}" type="password" readonly autocomplete="off"></label>
 ${button('reveal','显示或隐藏','eye','wide')}</div>`,ok())
}
export function showReceipt(x){
 const r=x.receipt,fields=[['任务状态',status(x.state)],['排队时间',daytime(x.stamp,true)],['仓库分支',code(r.branch,34)],['仓库提交',code(r.head,36)],['处理次数',String(x.tries)]]
 if(x.action==='revision'&&r.head)fields.push(['前一提交',code(r.previous,36)],['写入响应',E(r.archive??r.status??'历史对账')],['版本清单',code(r.manifest,33)],['模型图大小',size(r.graphBytes||0)],['三元组',fmt(r.triples)],['原件数量',fmt(r.artifacts)])
 if(r.native)fields.push(['原生模型分支',code(r.native.branch,42)],['原生模型提交',code(r.native.head,36)],['上次同步基准',code(r.native.previous,36)],['同步复查',E(r.native.recovered?'恢复后回读一致':'未发现剩余差异')])
 if(r.native?.counts){
  const c=r.native.counts
  fields.push([r.native.recovered?'恢复时剩余差异':'原生同步预览',E(`新增 ${c.create} · 更新 ${c.update} · 删除 ${c.delete} · 冲突 ${c.conflict}`)])
 }
 if(r.native?.uncarried?.length)fields.push(['仓库未参与比对的属性',E(r.native.uncarried.join('、'))])
 openDialog(taskName(x)+' · 同步记录',`<div class="stack"><div>${fields.map(([k,v])=>row(k,v)).join('')}</div>
 ${x.message?hint(x.message,x.state==='failed'?'error':''):''}
 ${r.status===412?hint('接口返回前置条件失败。已另查分支与历史提交，确认版本清单和工程图可读。此状态根据回读结果判定。','warn'):''}</div>`,
 button('close','关闭')+(x.action==='revision'?button('checkout','打开本版','history','major',data('r',x.object)):x.action==='tag'&&S.doc.tags.find(t=>t.id===x.object)?button('checkout','打开标签版本','history','major',data('r',S.doc.tags.find(t=>t.id===x.object).rev)):''))
}
export function readback(x){
 let rows=x.parameters||[]
 openDialog('共享仓库回读 · '+ver(S.r),`<div class="stack">
 ${hint('已重新访问仓库的历史提交，项目、版本及文件清单与本机留存一致。','ok')}
 <div class="cols"><div>${row('历史提交',code(x.commit,18))}${row('分支目前指向',code(x.current,18))}${row('所选版本',x.current===x.commit?badge('分支最新','ok'):badge('历史版本','gold'))}</div>
 <div>${row('文件清单',code(x.manifest,18))}${row('三元组',fmt(x.triples))}${row('本次回读',daytime(x.stamp,true))}</div></div>
 ${rows.length?panel('图中数值与本地声明',`<div class="table-wrap"><table class="narrow readback-grid"><thead><tr><th>参数</th><th>行号</th><th>本机</th><th>仓库图</th><th>对照</th></tr></thead><tbody>
 ${rows.map(p=>`<tr><td><b>${E(display(p.key))}</b> <small class="mono break">${E(p.key).replaceAll('::','::<wbr>')}</small></td><td>${p.line}</td><td class="mono">${E(p.local)}</td><td class="mono"><b>${E(p.value??'—')}</b></td><td>${p.matched===true?badge('一致','ok'):p.matched===false?badge('不符','bad'):badge('未匹配','gold')}</td></tr>`).join('')}</tbody></table></div>`,badge(rows.filter(r=>r.matched).length+' / '+rows.length)):''}
 ${x.parameterNote?hint(x.parameterNote):''}
 <p class="caption">文件内容在“下载并核验仓库原件”时重新读取并逐份核对摘要。回读历史版本不会改变当前方案。</p></div>`,
 button('close','关闭')+(can('export')?button('download-server','下载并核验仓库原件','download','major'):''),'xlarge')
}
export function eventInfo(x){
 openDialog(tasklabel(x)+' · 操作记录',`<div class="stack"><div>${row('操作时间',daytime(x.stamp,true))}${row('操作账号',E(x.actor))}${row('版本',x.rev?vs(x.rev):'—')}${row('上一摘要',code(x.prior,26))}${row('本条摘要',code(x.seal,26))}</div>
 <pre class="codebox">${E(JSON.stringify(x.detail,null,2))}</pre></div>`,ok(),'large')
}

function importRules(s,files){
 if(s.ruleNotice)return hint(s.ruleNotice,'warn')
 if(!s.ruleDraft?.length){
  return !('ruleDraft' in s)&&files.length===1&&/\.zip$/i.test(files[0].name)?
   hint('当前服务仅读取包内原件。如需数值判据，请在下方重新设置。','warn'):''
 }
 const params=new Map(s.parameters.map(p=>[p.key,p]))
 const describe=k=>{
  const p=params.get(k)
  return p?[last(p.owner).replaceAll("'",""),display(p),p.value,unit(p)].filter(Boolean).join(' '):k
 }
 const human=t=>[describe(t.key),...(t.terms||[]).map(row=>row.sign+' '+describe(row.key)),t.op==='='?'应等于':t.op,t.other?describe(t.other):t.value,t.shift?'（右侧偏移 '+t.shift+'）':''].filter(Boolean).join(' ')
 const line=t=>[t.key,...(t.terms||[]).map(row=>row.sign+' '+row.key),t.op,t.other||t.value,t.shift?'（右侧偏移 '+t.shift+'）':''].filter(Boolean).join(' ')
 return `<section class="ws-import-rules"><div class="line"><h3>包内判据 · ${s.ruleDraft.length} 项</h3>${badge('待选择','gold')}</div>
 <p>选中要带入的条件。系统会以本次导入的模型重新计算，原有结论和审查意见不会带入。</p>
 <div>${s.ruleDraft.map((t,i)=>`<label><input type="checkbox" class="ws-import-rule" value="${i}"><span><b>${E(t.label)}</b><code title="${E(line(t))}">${E(human(t))}</code></span></label>`).join('')}</div></section>`
}
export async function inspect(){
 const name=val('project-title'),dir=!$('#pick-dir').hidden,blank=!$('#pick-blank').hidden
 const files=blank?[{name:'Project.sysml',data:btoa('package ProjectModel { }\n')}]:await encodeFiles($(dir?'#source-dir':'#source-files').files,dir)
 if(!blank&&$('#source-extra').files.length)files.push(...await encodeFiles($('#source-extra').files))
 return reviewInput(name,files,$('#shared').checked,blank)
}
export async function inspectDrop(inputs){
 const zip=inputs.length===1&&/\.zip$/i.test(inputs[0].name)
 if(!zip&&(!inputs.length||!inputs.every(f=>/\.(sysml|kerml)$/i.test(f.name))))throw new Error('请拖入一个 NRTS 工程包，或一个或多个模型文件。有配套原件时请使用“新建或导入工程”。')
 const files=await encodeFiles(inputs,false)
 const base=Array.from(inputs[0].name.replace(/\.[^.]+$/,'')).slice(0,70).join('')||'新工程'
 let name=base,i=2
 while(S.projects.some(v=>v.name===name))name=base+' '+i++
 return reviewInput(name,files,false,false,true)
}
async function reviewInput(name,files,shared,blank,dropped=false){
 const s=await api('inspect',{files})
 S.incoming={s,name,files,shared,blank}
 const rows=Object.entries(s.files)
 openDialog(blank?'确认建立空白工程':'确认导入工程',`<div class="stack">
 <div class="line">${dropped?`<label>工程名称<input id="drop-title" value="${E(name)}" maxlength="80"></label>`:`<h2 class="break">${E(name)}</h2>`}<div class="actions">${badge('OpenSysML 校验通过' ,'ok')}${badge(shared?'本机 + 共享仓库':'仅本机','gold')}</div></div>
 <div class="overview-stripe inside">${[['对象',s.objects],['关系',s.links],['参数',s.parameters.length],['文件',rows.length]].map(([k,v])=>`<div><span>${k}</span><b>${fmt(v)}</b></div>`).join('')}</div>
 <details class="fold"><summary>原件及内容摘要 · ${E(rows.length===1?rows[0][0]:rows.length+' 份文件')}</summary><div class="file-ids">${rows.map(([name,x])=>`<div><b class="grow break">${E(name)}</b><span>${size(x.bytes)}</span>${code(x.sha,13)}</div>`).join('')}</div></details>
 ${s.board?hint('已配对 '+s.board.connections+' 条模型连接，覆盖 '+s.board.boards.length+' 个版图。'+s.board.rules_note):''}
 ${importRules(s,files)}
 ${s.parameters.some(v=>v.editable)?`<div><div class="line"><h3>数值审查条件（可选）</h3>${button('add-rule','添加判据','plus','small')}</div>
 <p class="caption spacer">导入时设定。后续每个方案与合稿都会检查。相同单位的不同属性可以互相比较。</p><div id="new-rules" class="stack"></div></div>`:''}
 ${hint('确认后保存初始版本，受保护的主线只通过独立审查接收新版本。')}</div>`,
 button('import','重新选择','left')+button('create','建立工程','check','major'),'large')
}
export function addRule(){
 const ps=S.incoming.s.parameters.filter(p=>p.editable)
 const options=ps.map(p=>opt(p.key,display(p)+' · '+display(p.owner)+' / 行 '+p.line+'　'+p.key)).join('')
 $('#new-rules').insertAdjacentHTML('beforeend',`<div class="new-rule"><div class="flex gap6">
 <input type="text" class="rule-name" aria-label="判据名称" maxlength="60" placeholder="判据名称，留空则使用参数名">${square('remove-rule','移除此条规则','close')}</div>
 <div class="rule-choices"><select class="lhs" aria-label="左侧参数">${options}</select><select class="cmp" aria-label="比较关系">${['<=','<','=','>=','>'].map(x=>opt(x,x,'<=')).join('')}</select>
 <select class="rhs" aria-label="右侧参数或数值">${opt('','指定数值','')}${options}</select>
 <input type="text" class="rhs-value" aria-label="目标数值" placeholder="输入数值"></div>
 <div class="terms"></div><div class="actions">${button('add-term','在左侧加减参数','plus','small')}<small>可组合最多 12 个同单位参数</small></div>
 <label class="rule-offset" hidden>右侧偏移量（同单位，可为负数）<input class="rhs-shift" type="text" placeholder="右侧参数加此数值，留空为零" maxlength="48"></label></div>`)
 $$('.rule-name').at(-1).focus()
}
export function addTerm(t){
 const el=t.closest('.new-rule'),all=$$('.sum-term',el)
 if(all.length>=11)throw new Error('每条判据最多支持 12 项。')
 const src=$('.lhs',el),prior=new Set([src.value,...all.map(z=>$('.term-key',z).value)])
 const opts=S.incoming.s.parameters.filter(p=>p.editable)
 const unit=opts.find(p=>p.key===src.value)?.unit
 const chosen=opts.find(p=>p.unit===unit&&!prior.has(p.key))
 if(!chosen)throw new Error('没有其他可用的同单位参数。')
 $('.terms',el).insertAdjacentHTML('beforeend',`<div class="sum-term"><select class="term-sign" aria-label="算式符号"><option value="+">加上</option><option value="-">减去</option></select>
 <select class="term-key" aria-label="算式中的参数">${opts.filter(p=>p.unit===unit).map(p=>opt(p.key,p.key+' · '+p.value+' '+unit,p.key===chosen.key?p.key:'')).join('')}</select>
 ${square('remove-term','移除此项','close')}</div>`)
}
export async function createProject(){
 const {files,shared}=S.incoming
 const name=$('#drop-title')?val('drop-title'):S.incoming.name
 const rules=$$('.new-rule').map(el=>({key:$('.lhs',el).value,op:$('.cmp',el).value,other:$('.rhs',el).value,value:$('.rhs-value',el).value.trim(),label:$('.rule-name',el).value.trim(),shift:$('.rhs',el).value?$('.rhs-shift',el).value.trim():'',
   terms:$$('.sum-term',el).map(z=>({sign:$('.term-sign',z).value,key:$('.term-key',z).value}))}))
 const carried=$$('.ws-import-rule:checked').map(t=>S.incoming.s.ruleDraft[Number(t.value)])
 return api('create',{name,files,shared,rules:[...carried,...rules]})
}
export function memberForm(user){
 const m=S.members,account=m.users.find(x=>x.user===user),a=account||{user:'',role:'engineer',projects:S.p?[S.p]:[],areas:[],enabled:true}
 const features=S.doc?.index.packages||[],board=S.doc?.revision.summary.board
 const choices=[...features,...(board?.boards||[]).map(z=>'D00_Review::'+z.name)]
 openDialog(account?'编辑成员':'添加成员',`<div class="stack"><div class="formgrid">
 <label>账号<input id="account" value="${E(a.user)}" maxlength="64" autocomplete="off" ${account?'readonly':'autofocus'}></label>
 <label>角色<select id="account-role">${['engineer','reviewer','reader','admin'].map(k=>opt(k,roleName[k],a.role)).join('')}</select></label></div>
 <label>${account?'重置口令（留空保持原口令）':'初始口令'}<input id="account-pass" type="password" autocomplete="new-password" placeholder="15 至 256 个字符" maxlength="256"></label>
 <div id="scope-projects" ${a.role==='admin'?'hidden':''}><b>可读取的工程</b>
 <div class="check-grid spacer"><label class="check"><input type="checkbox" id="all-projects" ${a.projects.includes('*')?'checked':''}>全部工程（含未来工程）</label>
 ${[...m.projects,{id:"rainlily-drc",name:"电子设计 · 规则归档、批准工程的电路试验与绑定核对"},{id:"device-design",name:"器件设计 · 案例与个人修订（试改需全部区域权限）"}].map(t=>`<label class="check"><input type="checkbox" class="project-check" value="${E(t.id)}" ${a.projects.includes(t.id)?'checked':''} ${a.projects.includes('*')?'disabled':''}>${E(t.name)}</label>`).join('')}</div></div>
 <div id="scope-areas" ${['admin','reader'].includes(a.role)?'hidden':''}><label>可写入或审查的区域<textarea id="area-list" rows="2" class="mono" placeholder="每行一个对象路径，全部区域填写 *">${E(a.areas.join('\n'))}</textarea>
 <small>精确到模型路径及其下级。留空则无操作区域。整份原文修改、通用附件更新和打标签均需完整授权。</small></label>
 <div class="actions spacer">${button('add-area','全部区域','','small',data('area','*'))}${choices.slice(0,15).map(k=>button('add-area',k,'plus','small',data('area',k))).join('')}</div></div>
 <label class="check"><input id="account-on" type="checkbox" ${a.enabled?'checked':''}>允许登录</label>${hint('授权项目后成员能阅读完整模型。工程师和审查员还能导出项目文件，管理员拥有全部项目权限。','warn')}</div>`,
 cancel()+button('set-member','保存成员','check','major',data('existing',account?'1':'0')),'large')
}
export async function setMember(existing){
 const user=val('account'),password=$('#account-pass').value||null,role=val('account-role')
 if(existing==='0'&&S.members.users.find(u=>u.user.toLowerCase()===user.toLowerCase()))throw new Error('该用户已存在，请使用编辑入口。')
 const projects=$('#all-projects').checked?['*']:$$('.project-check:checked').map(t=>t.value)
 const areas=role==='reader'?[]:val('area-list',false).split(/\n/).map(x=>x.trim()).filter(Boolean)
 if(role!=='admin'&&!projects.length&&$('#account-on').checked)throw new Error('至少为处于启用状态的成员选择一个可读工程。')
 await api('setUser',{user,password,role,projects,areas,enabled:$('#account-on').checked,createOnly:existing==='0'})
}
export function nameForm(tag=false){
 const q=tag?'基线标签':'独立方案',v=tag?'写入后不能移动同名标签。':'方案从当前已保存版本出发。后续修改只进入方案，直到独立复核完成。'
 openDialog((tag?'标记':'新建')+q,`<div class="stack">${row('起点',vs(S.r)+'　'+E(br(S.b)))}<label>${q}名称<input id="entry" autofocus maxlength="${tag?60:50}" placeholder="${tag?'如 首次设计评审':'如 传感器宽度调整'}" autocomplete="off"></label>${hint(v)}</div>`,cancel()+button(tag?'do-tag':'do-fork',tag?'固定标签':'建立并进入',tag?'tag':'branches','major'))
}

export function editForm(key){
 if(!writable())throw new Error('请选择处于开发中的方案最新版本。')
 const ps=S.doc.index.parameters.filter(x=>x.editable)
 if(!ps.length)throw new Error('没有可直接编辑的数值。请在工程原件中检查模型声明。')
 const need=ps.find(t=>t.key===key),allowed=ps.filter(t=>editable(t.key))
 openDialog('在方案中编辑参数',`<div class="stack">
 <div class="line"><div class="flex gap6">${I('branches')}<b>${E(br(S.b))}</b> ${vs(S.r)}</div>${badge('授权 '+allowed.length+' / '+ps.length+' 个参数',allowed.length?'gold':'bad')}</div>
 <div class="input-rows">${ps.map(t=>`<label class="param-edit ${editable(t.key)?'':'locked'} ${t===need?'target':''}" title="${E(t.key)}" data-param="${E(t.name)}">
 <span><b>${E(display(t))}</b><small class="mono break">${E(t.key)}</small></span>
 <span class="mono old-val">${E(t.value)}</span>${I('go',15)}
 <input aria-label="${E(t.key)}" type="text" class="mono parameter-entry" data-key="${E(t.key)}" data-old="${E(t.value)}" value="${E(t.value)}" ${editable(t.key)?'':'disabled'} maxlength="110" autocomplete="off">
 <small>${editable(t.key)?E(unit(t)):I('lock',15)}</small></label>`).join('')}</div>
 ${hint('只提交实际发生变化的数值，未授权项显示为灰色。修改会重新解析整个模型，已有审查依据需重新确认。')}</div>`,
 cancel()+button('preview-edit','预览影响','go','major',!allowed.length?'disabled':''),'large')
 const field=$$('.parameter-entry').find(el=>el.dataset.key===key)||$('.parameter-entry:not(:disabled)')
 if(field&&!field.disabled){field.focus();field.select()}
}
export function changesFromForm(){
 const changes=Object.fromEntries($$('.parameter-entry:not(:disabled)').filter(n=>n.value.trim()!==n.dataset.old).map(n=>[n.dataset.key,n.value.trim()]))
 if(!Object.keys(changes).length)throw new Error('请先修改至少一个数值。')
 return {changes}
}
export function attachForm(){
 openDialog('添加附件或替换同名版本',`<div class="stack"><label>选择附件<input id="attachment" type="file" multiple></label>${hint('同名附件会在新版本中被替换。以前的版本仍可以导出原件。已与模型绑定的电路必须通过板级接线入口修改。','warn')}</div>`,cancel()+button('preview-attach','检查附件','files','major'))
}
const highlight=s=>s.startsWith('//')?'<span class="comment">'+E(s)+'</span>':E(s).replace(/(^|[\s:])((?:part|port|package|def|attribute|connection|private|import|connect|item|action|constraint|requirement|to)\b|[-+]?\d+(?:\.\d+)?\b)/g,(m,l,t)=>l+'<span class="'+(/^[0-9+-]/.test(t)?'digit':'keyword')+'">'+t+'</span>')
export function sourceForm(edit=false){
 const x=S.source,readOnly=!writable()||!can('edit')||(S.doc.revision.summary.board&&x.name.split('/').pop().toLowerCase()==='d00.sysml')
 const lines=x.text.split(/\r?\n/)
 const content=edit?`<textarea class="source-edit" id="source-editor" wrap="off" spellcheck="false">${E(x.draft??x.text)}</textarea>`:
 `<pre id="reader" class="source-text">${lines.map((s,i)=>`<div class="${i+1===x.line?'anchor':''}" id="ln-${i+1}"><span class="ln">${i+1}</span><span>${highlight(s)||' '}</span></div>`).join('')}</pre>`
 openDialog((edit?'编辑原文 · ':'模型原文 · ')+x.name,`<div class="stack"><div class="line"><div class="flex gap6">${vs(S.r)} <b>${E(br(S.b))}</b>　${lines.length} 行 · ${size(x.bytes)}</div>${code(x.sha,15)}</div>
 ${content}${edit?hint('此操作需要全区域写权限。先检查修改范围和模型校验，再决定是否保存方案。','warn'):''}</div>`,
 button('close','关闭')+(edit?button('preview-source','预览原文修改','go','major'):readOnly?'':(x.name.toLowerCase().endsWith('.sysml')?button('identity','预览补充稳定标识','tag'):'')+button('source-edit','编辑原文','edit','major')),'xlarge')
 if(!edit&&x.line){const line=$('#ln-'+x.line);if(line)$('#reader').scrollTop=line.offsetTop-$('#reader').clientHeight*.4}
 if(edit&&x.line){const ta=$('#source-editor');ta.focus();ta.setSelectionRange(lines.slice(0,x.line-1).join('\n').length+1,lines.slice(0,x.line).join('\n').length);ta.scrollTop=(x.line-8)*23}
}
export function undoForm(id,report){
 const v=S.doc.history.find(x=>x.id===id),params=report.delta.parameters,whole=report.delta.files.some(f=>f.role!=='model')||report.delta.added||report.delta.removed||!params.length
 S.revertId=id
 openDialog('局部撤销 · '+ver(id),`<div class="stack">
 <div class="line"><b>${E(v.comment)}</b><span>${vs(id)} 的改动 → 当前 ${vs(S.r,'focus')}</span></div>
 ${params.length?`<div class="rules">${params.map(p=>`<label class="rule check"><input type="checkbox" value="${E(p.key)}" class="rollback" ${editable(p.key)?'checked':'disabled'}><span class="grow"><b>${E(display(p))}</b><small>${E(p.key)}</small></span><b class="mono">${E(p.after)} → ${E(p.before)}</b></label>`).join('')}</div>`:''}
 ${can('edit')?`<label class="check"><input id="undo-full" type="checkbox" ${whole?'checked':''}>撤销该次提交的所有改动，包括原件和结构</label>`:''}
 ${isMain()?`<label>新建撤销方案<input id="revert-name" value="撤销 ${ver(id)} · 基于 ${ver(S.r)}" maxlength="50"></label>`:''}
 ${hint('在当前版本上逆向应用所选改动，保留其他成员之后的修改。同一项如果已经再次变化，将停止并提示冲突。')}
 ${isMain()?hint('下一步会先建立独立方案。即使取消预览，新建的空方案也会保留。','warn'):''}</div>`,
 cancel()+button('preview-undo',isMain()?'建方案并预览':'预览撤销','restore','major'),'large')
}
function compactReview(report,context){
 const s=report.summary,u=report.upstream
 const rules=s.rules||[],failed=rules.filter(x=>x.status!=='holds')
 const changed=rules.filter(x=>{
  const old=S.doc.revision.summary.rules?.find(q=>q.key===x.key&&q.other===x.other&&q.label===x.label)
  return !old||old.left!==x.left||old.right!==x.right||old.status!==x.status
 })
 const impacts=[...new Set([...failed,...changed])]
 const title=context.reverting?'确认撤销本次修改':{endpoint:'确认改接',parameter:'确认参数修改',allocation:'确认设备分配'}[context.kind]
 const old=context.from+' '+(context.unit||''),proposed=context.to+' '+(context.unit||'')
 // The note states the proposed change only. The reason is the author's.
 const description=(context.reverting?'撤销修改 · ':'')+context.title+'　'+old.trim()+' → '+proposed.trim()
 const checks=rules.length?(rules.length-failed.length)+' / '+rules.length+' 项通过':'未配置数值判据'
 const blocks=s.blocks||[]
 const risk=!!(failed.length||blocks.length||!s.checkable)
 S.pending=report
 openDialog(title,`<div class="ws-review"><div class="line"><span>${E(br(S.b))} · ${ver(S.r)}</span>${badge('候选 · 未写入','gold')}</div>
 <section><h3>${E(context.title)}</h3>${context.wire?`<small>${E(context.wire)}</small>`:''}
 <div class="ws-change"><del>${E(old)}</del>${I('go',18)}<ins>${E(proposed)}</ins></div></section>
 <section><div class="line"><h3>检查结果</h3>${badge(checks,failed.length?'bad':rules.length?'ok':'')}</div>
 ${impacts.map(q=>`<div class="ws-result"><span>${E(q.label)}</span>${badge(q.status==='holds'?'通过':q.status==='fails'?'未通过':'未决',q.status==='holds'?'ok':q.status==='fails'?'bad':'gold')}</div>`).join('')}
 ${blocks.length?`<ul>${blocks.map(t=>'<li>'+E(t)+'</li>').join('')}</ul>`:''}
 ${context.kind==='endpoint'?hint('只修改系统模型中的连接声明。板级归网和实际布线不会跟随修改。'):''}</section>
 <details class="ws-full-review"><summary>完整差异与检查依据</summary>${changeView(report,{compact:false})}</details>
 ${u?.confirmConflicts?'<label class="check"><input id="resolve-native" type="checkbox">我已核对原生冲突，同意采用当前候选。</label>':''}
 ${u?.confirmDeletes?`<label class="check"><input id="delete-native" type="checkbox">已核对并确认删除 ${E(u.final.delete)} 个模型图元素。</label>`:''}
 ${hint(risk?'当前检查有待处理项。可保存在独立方案中，合稿仍受限制。':'确认后只更新当前独立方案。主线不变。',risk?'warn':'ok')}</div>`,
 noteField('修改说明（可编辑）',description.length<=180?description:'')+button('close',context.reverting?'保留修改':'返回调整')+button('save',context.reverting?'确认撤销':'保存到方案','check','major'),'ws-review-dialog')
 $('#modal details.ws-full-review').ontoggle=e=>{if(e.target.isConnected)$('#modal').classList.toggle('wide-review',e.target.open)}
}

export function previewDialog(report,context=null){
 if(report.mode==='edit'&&['endpoint','parameter','allocation'].includes(context?.kind)&&!report.register&&!report.board&&!report.composition&&!report.task&&!report.taskChoices?.length)return compactReview(report,context)
 const edit=report.mode==='edit',approved=report.mode==='approve',pass=report.summary.checkable
 S.pending=report
 const summary=context?.kind==='design'?'需求与功能建模 · 保存前核对':edit?(actionName[report.operation]||'变更')+' · '+br(S.b):approved?'独立复验已通过':'合稿预览'
 const btn=edit?button('save','保存到方案','check','major'):approved?button('approve','确认合入主线','merge','major'):pass?button('submit','提交独立审查','review','major'):button('close','返回修改','restore','major')
 openDialog(summary,`<div class="stack">
 ${edit?`<div class="line"><span>${vs(S.r)}　${E(br(S.b))}　→　待保存</span>${pass?badge('仅保存方案','gold'):badge('仅允许保存方案 · 合稿受阻','bad')}</div>`:routeView(report)}
 ${context?.kind==='design'?`<div class="dc-confirm"><strong>${E(context.draft.title||context.draft.requirement)}</strong><span>功能　${E(context.draft.flow)}</span>
 ${context.draft.rows.map((r,i)=>`<div>${i+1}. ${E(r.action)}　→　${E(r.actor==='@new'?r.newActor:r.actor||'未分配设备')}</div>`).join('')}</div>`:''}
 ${report.composition?routeView(report.composition):''}
 ${report.register?.supplement?hint('本次补录已复算该端口的全部关联配接。合计 '+report.summary.register.checks+' 项直接判据，其中 '+report.summary.register.failed+' 项未通过。','warn'):''}
 ${report.register?`<div class="stack tight">${hint((report.register.replacingUnmatched?'将替换脱离表格的模型改动。':'')+'由 '+(report.register.changed.length?report.register.changed.join('、'):'现有工程表')+' 重新计算模型及逐行索引。外部原始资料保持不变。',report.register.replacingUnmatched?'warn':'')}
 ${report.register.rows.length?`<div class="table-wrap"><table class="narrow"><thead><tr><th>来源行</th><th>工程对象</th><th>原值</th><th>拟改</th></tr></thead><tbody>${report.register.rows.map(v=>`<tr><td>${E(v.file)}　${E(v.row)}</td><td class="mono break">${E(v.key)}</td><td>${E(v.before)} ${E(v.unit)}</td><td>${E(v.after)} ${E(v.unit)}</td></tr>`).join('')}</tbody></table></div>`:''}</div>`:''}
 ${approved?hint('已重新解析冻结的文件，并逐项核对提交时的审查报告。复验摘要 '+short(report.seal,16),'ok'):''}
 ${report.task?reviewTask(report.task):''}
 ${report.taskChoices?.length?`<div><label>关联变更任务<select id="task-choice">${opt('','独立提交，不作为任何任务的完成依据')}${report.taskChoices.map(t=>opt(t.id,t.goal)).join('')}</select></label><div id="task-summary"></div></div>`:''}
 ${changeView(report,{compact:!edit||!!report.board})}
 ${!approved&&report.upstream?.confirmConflicts?'<label class="check"><input id="resolve-native" type="checkbox">我已逐项核对原生冲突，同意以当前目标为基准采用以上候选内容。</label>':''}
 ${!approved&&report.upstream?.confirmDeletes?`<label class="check"><input id="delete-native" type="checkbox">确认本次删除 ${report.upstream.final.delete} 个模型图元素，允许同步相应删除。</label>`:''}
 ${!edit&&!pass?hint('存在未通过的检查，不能提交合稿。主线保持不变。','error'):''}
 </div>`, (edit||pass?noteField(edit?'修改说明':approved?'复核结论':'合稿说明',!edit&&!approved?S.doc.revision.comment:'')+(context?.kind==='design'?button('dc-return','返回调整','restore'):cancel()):'')+btn,'xlarge')
 const choose=$('#task-choice')
 if(choose)choose.onchange=()=>{
   const t=report.taskChoices.find(o=>o.id===choose.value)
   const bad=t?.targets.some(v=>v.status!=='holds')
   $('#task-summary').innerHTML=reviewTask(t)+(bad?hint('未达到所选任务的目标，暂不能关联送审。','warn'):'')
   const submit=$('#modal [data-do="submit"]');if(submit)submit.disabled=!!bad
 }
}
export function conflictDialog(x){
 const undo=x.mode==='undo'
 openDialog(undo?'撤销遇到重叠改动':x.mode==='combine'?'两个方案发生冲突':'主线与方案发生冲突',`<div class="stack">
 <div class="line"><b>${x.conflicts.length} 项工程取舍</b>${badge((x.original?.conflict||0)+' 处原生模型元素冲突','gold')}</div><small>一处工程改动可能影响多个模型元素。下方每组单独选择，原生差异另行核对。</small>
 ${nativeDiff(x.original,'OpenSysML · 原生差异')}
 ${undo?'':routeView(x)} ${hint(undo?'已停止自动撤销。以下对象在目标修改后发生了变化，请基于最新内容手工复核。':'共同起点之后，两侧对同一项作了不同修改。逐项决定保留哪个版本，再验算合稿结果。','warn')}
 ${x.conflicts.map((t,i)=>`<section class="panel pad stack conflict" data-key="${E(t.key)}">
 <div class="line"><b class="break">${E(t.key)}</b><span class="sub">共同起点　${code(String(t.before??'—'),18)}</span></div>
 ${t.reason?hint(t.reason,'warn'):''}
 ${t.group?.length?`<div class="sub break">关联操作　${E(t.group.join('、'))}</div>`:''}
 <div class="cols">${[['current',undo?'当前版本':x.mode==='combine'?'保留当前方案':'保留主线'],['incoming',undo?'撤销目标':x.mode==='combine'?'采用来源方案':'采用方案']].map(([k,name])=>`<label class="pick-side">${undo?'':`<input type="radio" name="choose_${i}" value="${k}" ${t.blockedIncoming&&k==='incoming'?'disabled':''}>`}<span>${t.blockedIncoming&&k==='incoming'?'端点不完整 · 不可选':name}</span><b class="mono break">${E(t[k]??'—')}</b></label>`).join('')}</div></section>`).join('')}</div>`,
 undo?ok():cancel()+button('resolve','重新预览合稿','merge','major'),'large')
}


