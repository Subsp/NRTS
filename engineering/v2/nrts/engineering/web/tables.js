import {S,E,$,$$,api,button,badge,can,closeDialog,code,current,data,encodeFiles,fmt,hint,openDialog,opt,panel,row,size,status,writable} from './ui.js'
import {heading,revbar,tab,lineFile} from './panels.js'
import {ok,cancel,val} from './forms.js'
const kindNames={parameter:'参数',equipment:'设备',connection:'接线'}
const btn=(act,label,icon='',attrs='',cls='small')=>button('table-'+act,label,icon,cls,attrs)
const ref=t=>data('file',t.file)+' '+data('row',t.row)
const anchor=t=>btn('row',t.file+'　·　第 '+t.row+' 行','source',ref(t),'link')
const checkList=(s,live=false)=>{
 const src=m=>live?anchor(m):E(m.file+'　'+m.row+' 行')
 return `<div class="register-checks">${s.checks.map(v=>`<div class="register-check">
  <div class="line">${status(v.status)} <b>${E(v.label)}</b></div>
  <strong>${E(v.left)} ${E(v.unit)}　≤　${E(v.right)} ${E(v.unit)}</strong>
  <div class="register-both">${src(v.leftSource)}${src(v.rightSource)}</div>
  </div>`).join('')||'<p class="caption pad">当前表格没有形成可直接比较的端口限值。</p>'}
  ${s.missing.map(v=>`<div class="register-check"><div class="line">${badge('未判定','gold')} <b>${E(v.connection)} · ${E(v.reason)}</b></div>
  <p class="caption break">${E(v.key)}</p>${v.source?src(v.source):''}</div>`).join('')}</div>`
}
const info=s=>`<div class="register-totals">${Object.entries({设备:s.counts.equipment,端口:s.counts.ports,连接:s.counts.connections,参数:s.counts.parameters,原件行:s.counts.rows}).map(([label,n])=>`<div><b>${fmt(n)}</b><small>${E(label)}</small></div>`).join('')}</div>`
const scope=s=>['system','revision','configuration','condition','basis'].map(k=>E(s.context[k])).filter(Boolean).join('　/　')
const warnings=s=>`<details class="fold"><summary>适用范围与未覆盖内容</summary><div class="pad stack">${s.warnings.map(x=>`<p>${E(x)}</p>`).join('')}</div></details>`
function studyDialog(){
 const {study:x,summary:s,paired}=S.tables
 if(!paired||!x?.paired)throw new Error('先核对原件与模型，再做补充复算。')
 const c=x.counts
 const loc=t=>t?anchor(t):'—'
 openDialog('接口复算 · 六类配接',`<div class="stack">
  <div class="line"><b>${c.connections} 条连接　·　${c.covered} 条有候选参数　·　${c.checks} 对可比较</b><div class="actions">
  ${badge(c.holds+' 满足','ok')}${badge(c.failed+' 不满足',c.failed?'bad':'ok')}${badge(c.missing+' 缺项',c.missing?'gold':'')}</div></div>
  <p>直接判据 ${c.direct} 项已在审查中计算。补充复算 ${c.extra} 项用于调查，需结合公差、使用条件与实物另作判断。各项按两端的参数含义配对。</p>
  <div class="table-wrap"><table class="narrow study-list"><thead><tr><th>连接与判据</th><th>登记值对照</th><th>来源行</th><th>结论</th></tr></thead><tbody>
  ${x.rows.map((v,i)=>`<tr data-study="${E(v.connection)}"><td><b>${E(v.label)}</b><small>${E(v.domainLabel)} · ${v.direct?'直接判据':v.status==='unverified'?'待核':'补充复算'}</small>${loc(v.connectionSource)}</td>
   <td class="break"><b>${E(v.formula)}</b><small>${E(v.reason||v.connectionSource.label)}</small></td>
   <td>${v.leftSource?loc(v.leftSource):''}${v.rightSource?loc(v.rightSource):''}</td>
   <td>${v.status==='unverified'?badge('未判定','gold'):status(v.status)}
   ${v.status==='unverified'&&editable()&&s.context.basis==='设计'&&!!v.leftSource!==!!v.rightSource?btn('supply','补录依据','plus',data('index',i),'link'):''}</td></tr>`).join('')}
  </tbody></table></div>
  <details class="fold"><summary>另有 ${c.omitted} 条连接无对应配对</summary><div class="pad stack">
  ${x.omitted.map(v=>`<div class="line"><b>${E(v.connection)}</b> ${loc(v.connectionSource)}</div><p class="caption">${E(v.reason)}</p>`).join('')}</div></details>
  ${warnings(x)}${!editable()&&c.missing?hint('可从本版新建独立方案，由有原件换版权限的成员补录明确的设计声明。'):''}
  </div>`,ok(),'large')
}
function newStatement({index}){
 if(Object.keys(S.tables.pending).length)throw new Error('请先预演已有表格改动，或清空改值后再单独补录。')
 const item=S.tables.study.rows[Number(index)]
 const side=item.leftSource?'right':'left',end=item[side+'Endpoint']
 const name=item[side+'Property'],units=item[side+'Units']
 openDialog('补录设计依据 · '+item.connection,`<div class="stack">
  <div>${row('工况',scope(S.tables.summary))}${row('缺项端口',E(end.object_id+' / '+end.terminal))}
  ${row('接线登记',E(item.connectionSource.file+'　第 '+item.connectionSource.row+' 行'))}${row('现有依据',E(item.formula))}</div>
  <div class="cols"><label>${E(name)}<input id="supply-number" inputmode="decimal" maxlength="30" placeholder="填写有明确依据的数值"></label>
  <label>单位<select id="supply-unit">${units.map(u=>opt(u,u,(item.leftSource||item.rightSource).unit)).join('')}</select></label></div>
  <label>来源或假设依据<input id="supply-note" maxlength="160" placeholder="填写资料名与位置，或明确标为演练假设"></label>
  ${hint('单独新增一份参数表和一份补录说明。原始表格保持不变。会复算该端口关联的所有配接，补齐的直接判据将纳入合稿检查。该声明不能证明实物能力。','warn')}
 </div>`,cancel()+btn('supplement','复算并预演补录','go',data('index',index),'major'))
}
const sources=s=>`<div class="table-wrap"><table class="narrow"><thead><tr><th>原件</th><th>类型</th><th>行数</th><th>内容摘要</th></tr></thead><tbody>
 ${s.sources.map(t=>`<tr><td>${E(t.file)}<small>${size(t.bytes)}</small></td><td>${E(kindNames[t.kind])}</td><td>${t.rows}</td><td>${code(t.sha256,10)}</td></tr>`).join('')}</tbody></table></div>`
export const available=()=>!!S.doc?.revision.files['register-index.json']
const editable=()=>writable()&&can('attach')&&S.me.areas.includes('*')
function inputFiles(){
 return `<label class="drop"><b>选择一组工程登记表</b>
 <input id="table-files" type="file" multiple accept=".csv"><small>每张表单独保存为逗号分隔文件。采用统一码 8 位转换格式。每份小于 2 兆字节，总计最多 8 兆字节。</small></label>`
}
function start(){
 S.tableImport=null
 openDialog('从工程表格建立模型',`<div class="stack">
 <p>选择包含明确设备编号、接线端点和参数的表格。各表需使用同一系统、修订和构型。保留原始文件，仅在确认后写入工程库。</p>
 ${inputFiles()}
 <details class="fold" open><summary>如何准备资料</summary><div class="pad stack">
 <p>每张表填写系统编号、设计版本、构型、工况和依据类型。每条数据占一行。设备编号和接线编号用于识别同一对象。</p>
 ${row('设备表','设备编码、上级设备编码、设备名称、型号')}
 ${row('接线表','连接编号、起点设备编码、起点端口、终点设备编码、终点端口、维度、关系类型')}
 ${row('参数表','设备编码或连接编号、端口、参数、数值、单位')}
 <p class="caption">识别登记字段与已有参数类型。任意文档、无表头资料和未说明的连接需要单独调查。</p></div></details>
 </div>`,cancel()+(S.session.localExamples?btn('example','试用联调架四表','files'):'')+btn('inspect','解析表格和模型','go','','major'),'large')
}
async function encode(){
 const entries=Array.from($('#table-files').files||[])
 if(!entries.length||entries.length>20||entries.some(f=>f.size>=2*1024*1024||!f.name.toLowerCase().endsWith('.csv'))||
   entries.reduce((n,v)=>n+v.size,0)>8*1024*1024)throw new Error('请选择 1 至 20 份逗号分隔表格，每份小于 2 兆字节，合计最多 8 兆字节。')
 return encodeFiles(entries)
}
export async function inspectTables(sample=false){
 const source=sample?{sample:true}:{files:await encode()}
 const x=await api('registerInspect',source),s=x.summary
 S.tableImport={...source,seal:x.seal}
 let title=s.context.system,i=2
 while(S.projects.some(p=>p.name===title))title=s.context.system+' · '+i++
 openDialog('核对来源与生成模型',`<div class="stack table-preview">
 <div class="line"><b>${scope(s)}</b>${badge(x.objects+' 个模型对象 · '+x.links+' 条连接','blue')}</div>
 ${info(s)}
 <div class="cols"><label>新工程名称<input id="copy-title" value="${E(title)}" maxlength="80"></label>
 <label class="check"><input type="checkbox" id="copy-shared"><span>同时加入本机共享仓库</span></label></div>
 <div class="cols"><div class="stack">${panel('输入文件',sources(s))}
 ${hint('设备、连接与参数来源均保留到物理行。带着风险建库后，可以建立独立方案修订。')}
 ${warnings(s)}</div>
 ${panel('端口配对与判据',checkList(s),badge('未通过 '+s.counts.failed+' · 缺项 '+s.counts.unmatched,s.counts.failed?'bad':'gold'))}</div>
 <details class="fold"><summary>查看生成的系统模型 · ${E(s.model)}</summary><pre class="codebox">${E(x.model)}</pre></details>
 </div>`,button(sample?'catalog':'table-new','返回选择','left')+cancel()+btn('create','确认建立工程','plus','','major'),'xlarge')
}
export async function prepare(){
 const scope=current(),x=await api('registerList',scope)
 if(x.revision!==S.r||scope.b!==S.b)throw new Error('登记表版本已变化。')
 const old=S.tables
 S.tables={...x,query:'',filter:'',file:'',pending:{},...((old?.branch===S.b&&old.revision===S.r)?{query:old.query,filter:old.filter,pending:old.pending,file:old.file}:{}),branch:S.b}
}
const matches=(v,k)=>String(v??'').toLowerCase().includes(k.toLowerCase())
function browse(){
 const x=S.tables,s=x.summary
 const matchesKey=new Set(s.checks.filter(t=>t.status!=='holds').flatMap(t=>[t.key,t.other]))
 const by=new Set(s.missing.map(m=>m.key))
 const list=s.rows.map((item,i)=>[item,i]).filter(([t,i])=>
  (!x.filter||(x.filter==='changed'?i in x.pending:x.filter==='failed'?matchesKey.has(t.key):x.filter==='missing'?by.has(t.key):t.kind===x.filter))&&
  (!x.file||x.file===t.file)&&(!x.query||[t.file,t.label,t.key,t.row,...Object.values(t.fields)].some(v=>matches(v,x.query))))
 const mod=editable()&&x.paired
 const at=Math.min(Math.max(0,x.start||0),Math.floor(Math.max(list.length-1,0)/100)*100)
 const table=$('#table-body')
 $('#table-count').textContent=list.length+' 行'
 $('#table-pager').innerHTML=list.length<=100?'':btn('previous','上 100 行','left',!at?'disabled':'')+' '+(at+1)+' — '+Math.min(list.length,at+100)+' '+btn('more','下 100 行','right',at+100>=list.length?'disabled':'')
 table.innerHTML=list.slice(at,at+100).map(([v,i])=>`<tr class="${i in x.pending?'scheduled':''}">
 <td><b>${E(v.label)}</b><small>${E(v.fields.object_id||v.fields.connection_id)} ${E(v.fields.terminal||'')}　${E(kindNames[v.kind])}</small></td>
 <td>${anchor(v)}<small class="mono break">${E(v.key)}</small></td>
 <td class="nowrap">${v.value!==''?E(v.value+' '+v.unit):'—'}</td>
 ${mod?`<td>${v.kind==='parameter'?`<input class="table-number" autocomplete="off" placeholder="保持" aria-label="${E(v.file+' 第 '+v.row+' 行拟改值')}" data-index="${i}" data-line="${v.row}" ${data('file',v.file)} maxlength="32" value="${E(x.pending[i]??'')}">`:'—'}</td>`:''}
 <td>${x.paired?lineFile(s.model,v.modelLine,'第 '+v.modelLine+' 行'):badge('需重建','gold')}</td></tr>`).join('')||'<tr><td colspan="5">没有匹配的登记项。</td></tr>'
}
function refreshCount(){
 const t=$('[data-do="table-preview"]')
 if(!t)return
 const n=Object.keys(S.tables.pending).length
 t.disabled=!n
 $('#table-drafts').textContent='已填 '+n+' 项'
}
export function bind(){
 const x=S.tables
 $('#table-filter').onchange=e=>{x.filter=e.target.value;x.start=0;browse()}
 $('#table-source').onchange=e=>{x.file=e.target.value;x.start=0;browse()}
 $('#table-search').oninput=e=>{x.query=e.target.value.trim();x.start=0;browse()}
 $('#table-body').oninput=e=>{
   const i=e.target.dataset.index
   if(i===undefined)return
   const v=e.target.value.trim()
   if(v&&v!==String(x.summary.rows[i].value))x.pending[i]=v
   else delete x.pending[i]
   e.target.closest('tr').classList.toggle('scheduled',i in x.pending)
   refreshCount()
 }
 browse();refreshCount()
}
export function content(){
 const x=S.tables,s=x.summary,mod=editable()
 const commands=(x.paired?btn('study','六类接口复算','shield','','major'):'')+(mod?btn('change-files','同名表格换版','upload'):can('branch')&&!writable()?button('fork','新建方案','branches',''):'')+tab('topology','工程拓扑','graph','')
 return heading('工程表格',revbar(),commands)+`<div class="stack">
 <div class="line"><b>${scope(s)}</b>${badge(x.paired?'已重建并核对本版来源':'表格与模型不同',x.paired?'ok':'gold')}</div>
 ${x.paired?'':hint('当前表格、生成模型与来源清单不同步。下表只反映原表记录。恢复前请先导出已有方案。','warn')+(mod?btn('recover','按本版表格重建','restore'):'')}
 ${info(s)}
 ${x.paired&&x.study?.counts.extra?`<div class="line study-strip"><div><b>配接核对</b>　${x.study.counts.direct} 项直接判据　·　${x.study.counts.extra} 项补充复算　·　${x.study.counts.missing} 项缺依据</div>
 <div class="actions">${x.study.rows.some(r=>r.status==='fails'&&!r.direct)?badge('补充项有差异，请复核','gold'):''}${btn('study','查看两端与计算式','arrow','','link')}</div></div>`:''}
 ${x.additions?.length?hint('人工补录的设计声明。'+x.additions.map(t=>t.connection+' · '+t.basis+(t.original?'':'（补录后有改动）')).join('。')+'。不代表实物签核。','warn'):''}
 <div class="register-grid"><aside class="stack">
 ${panel('直接接口核对',checkList(s,true),badge('缺项 '+s.counts.unmatched,s.counts.unmatched?'gold':''))}
 ${warnings(s)}<details class="fold"><summary>核对 ${s.sources.length} 份原件摘要</summary>${sources(s)}</details></aside>
 ${panel('来源与模型定位',`<div class="pad stack">
 <div class="table-tools">
 <input id="table-search" type="search" aria-label="查找登记项" placeholder="设备、端口、行号或字段" value="${E(x.query)}">
 <select id="table-filter" aria-label="登记类型">${Object.entries({'':'全部类型',failed:'超限关联行',missing:'缺项',changed:'已填改值',...kindNames}).map(([v,n])=>opt(v,n,x.filter)).join('')}</select>
 <select id="table-source" aria-label="来源表格">${opt('','全部表格',x.file)}${s.sources.map(v=>opt(v.file,v.file,x.file)).join('')}</select>
 </div>
 <div class="line"><div class="actions"><span id="table-count"></span><div id="table-pager"></div></div>
 ${mod&&x.paired?`<div class="actions"><span id="table-drafts"></span>${btn('clear','清空改值','refresh','','link')}${btn('preview','预演表格与模型','go','','major')}</div>`:''}</div>
 <div class="table-wrap register-wrap"><table class="narrow"><thead><tr><th>内容</th><th>来源行与模型声明</th><th>本版数值</th>${mod&&x.paired?'<th>拟改值</th>':''}<th>模型</th></tr></thead><tbody id="table-body"></tbody></table></div>
 <p class="caption">${mod?'改值会联动所选行、模型和索引。空白保留原值，只有保存后才进入独立方案。':'在具备完整编辑和附件权限的独立方案中可以同时试改多行。'}</p>
 </div>`)}</div></div>`
}
export async function showRow({file,row:line}){
   const x=await api('registerRow',{...current(),file,row:Number(line)})
   openDialog('来源行 · '+file+'  /  '+line,`<div class="stack">
   ${hint(x.paired?'已从当前工程版本重读表格，并核对模型和索引。':'只显示本版原始行，模型依据已失效。',x.paired?'ok':'warn')}
   <h3>原始表头</h3><pre class="codebox">${E(x.header)}</pre>
   <h3>原件第 ${E(line)} 行</h3><pre class="codebox">${E(x.text)}</pre>
   <p class="mono break">${E(x.sha)}</p></div>`,btn('locate','回到此行','pin',ref(x))+ok(),'large')
 }
export function actions({opened,preview}){
 return {
 'table-study':studyDialog,'table-supply':newStatement,
 'table-supplement':async({index})=>{
   const t=S.tables.study.rows[Number(index)],source=t.leftSource||t.rightSource
   if(!val('supply-number',false)||!val('supply-note',false))throw new Error('请填写数值及其依据。')
   await preview('register',{supplement:{connection:t.connection,known:source.key,value:val('supply-number'),unit:val('supply-unit'),basis:val('supply-note')}})
 },
 'table-new':start,'table-example':()=>inspectTables(true),'table-inspect':()=>inspectTables(false),
 'table-create':async()=>{
   const y=await api('registerCreate',{...S.tableImport,name:val('copy-title'),shared:$('#copy-shared').checked,confirmed:true})
   S.tableImport=null;await opened(y,'tables')
 },
 'table-row':showRow,'table-locate':({file,row:n})=>{
   const x=S.tables;Object.assign(x,{query:'',file,filter:'',start:Math.floor(x.summary.rows.filter(v=>v.file===file).findIndex(v=>String(v.row)===n)/100)*100})
   $('#table-search').value='';$('#table-source').value=file;$('#table-filter').value='';closeDialog();browse()
   const t=$$('[data-do="table-row"]',$('#table-body')).find(z=>z.dataset.row===n&&z.dataset.file===file)
   if(t){t.closest('tr').classList.add('scheduled');t.scrollIntoView({block:'center'})}
 },
 'table-clear':()=>{S.tables.pending={};browse();refreshCount()},
 'table-preview':()=>preview('register',{edits:Object.entries(S.tables.pending).map(([i,value])=>{
    const r=S.tables.summary.rows[i];return {file:r.file,row:r.row,key:r.key,value}
 })}),
 'table-previous':()=>{S.tables.start=Math.max(0,(S.tables.start||0)-100);browse()},
 'table-more':()=>{S.tables.start=(S.tables.start||0)+100;browse()},
 'table-change-files':()=>openDialog('同名工程表换版',`<div class="stack">${inputFiles()}${hint('仅可替换当前工程内已有的同名表格。修改设计版本时，需要所有相关表格的修订一致。原有判据不得移除或改变目标。','warn')}
 ${S.tables.paired?'':'<label class="check"><input type="checkbox" id="table-replace"><span>确认用表格替换现有不同步的生成模型</span></label>'}</div>`,cancel()+btn('upload','预演换版','upload','','major')),
 'table-upload':async()=>preview('register',{files:await encode(),replaceModel:!!$('#table-replace')?.checked}),
 'table-recover':()=>openDialog('以登记表为准重建模型',hint('本版中未反映到原表的模型改动将不再保留。请先比较并确认将以表格替代。原版本可从历史取回。','warn'),cancel()+btn('rebuild','确认以表格重建并预演','restore','','major')),
 'table-rebuild':()=>preview('register',{rebuild:true,replaceModel:true})
 }
}

