import {ancestry,revisionGraph,revisionChoice} from './cockpit.js'
import {bar} from './station.js'
import {readableKey} from './interconnect.js'
import {S,E,$,$$,api,work,button,square,badge,status,opt,data,row,code,hint,empty,panel,I,fmt,size,short,daytime,last,initials,roleName,actionName,stateName,kindName,can,num,br,ver,vs,isMain,head,writable,current,branchMain,revjob,tasklabel,alertBar,openDialog,closeDialog,showError,encodeFiles} from './ui.js'
import {display,unit,kind,choosePackage,packSelect,graphPanel,wireGraphic} from './graph.js'
import {heading,revbar,tab,when,lineFile,labSummary,registerNotes,checks,ruleList,editing,zipbar} from './panels.js'

export const vno=x=>'V'+String(x).padStart(2,'0')
const tlabel={project:'建立工程',revision:'写入版本',branch:'建立分支',tag:'固定标签'}
export const taskName=j=>j.action==='revision'?ver(j.object)+'　'+br(S.doc.history.find(v=>v.id===j.object)?.branch):j.action==='branch'?br(j.object):j.action==='tag'?S.doc.tags.find(t=>t.id===j.object)?.name:S.doc.project.name
export const briefCheck=s=>!s.checkable?badge('暂缓合稿','bad'):s.native?.status!=='pass'?badge('仅单引擎核对','gold'):badge('可提交审查','ok')
export const originLink=(k,title='打开')=>button('switch',title,'branches','link',data('b',k))
export const waitReview=()=>S.doc.reviews.find(x=>x.state==='pending'&&x.branch===S.b)
export const mergeBtn=()=>writable()&&S.doc.branch.fork!==S.r?(waitReview()?tab('reviews','查看待审','review','black'):button('plan','预览合稿','merge','black')):''
export function impactView(list,canJump=false){
 if(!list?.length)return '<p class="caption pad">没有找到可追踪的关联。仍需结合修改前后的原文、删改项与附件复核。</p>'
 return `<div class="affected">${list.map(x=>`<div><span>${badge(({selected:'直接对象',candidate:'复核候选',context:'上下文'})[x.status],({selected:'gold',candidate:'blue'})[x.status])}</span>
 <div class="grow"><b class="break">${E(display(x))}</b><small class="mono break">${E(x.key)}</small></div><span class="reason">${E(x.reason)}${x.via?'<small>经 '+E(display(x.via))+'</small>':''}</span>
 ${canJump?lineFile(x.file,x.line,'行 '+x.line):'<span class="muted">行 '+x.line+'</span>'}</div>`).join('')}</div>`
}
export function routeView(x){
 return `<div class="merge-route"><div><small>共同起点</small><b>${vno(x.base)}</b></div>${I('branches',20)}<div><small>独立方案 · ${E(x.branch)}</small><b>${vno(x.source)}</b></div>${I('merge',20)}<div><small>${x.targetName?'合入方案 · '+E(x.targetName):'目标主线'}</small><b>${vno(x.target)}</b></div><div class="authors"><small>${x.targetName?'来源版本记录人':'方案修改人'}</small><b>${E(x.editors?.join('、'))}</b></div></div>`
}
export function wiring(bd){
 if(!bd?.changes?.length)return ''
 const warning=bd.checks?.find(c=>c.key==='routing')
 const detail=`${warning?hint(warning.detail,'warn'):''}${bd.groups?.length?`<details class="fold spacer" open><summary>逐脚变化 · ${bd.groups.length} 组</summary><div class="table-wrap"><table class="narrow"><thead><tr><th>版图 · 引脚</th><th>原件记录</th><th>对端变化</th><th>模型行变化</th><th>接口判据</th></tr></thead><tbody>${bd.groups.map(g=>g.pins.map(p=>`<tr><td>${E(g.board_name)} · ${E(p.terminal)}</td><td>${p.record}</td><td>${E(p.peer_before)} → ${E(p.peer_after)}</td><td>${p.line_before} → ${p.line_after}</td><td>${g.verified?status(g.status):badge('缺判据','gold')}</td></tr>`).join('')).join('')}</tbody></table></div></details>`:''}`
 if(bd.changes.length>2){
  const groups=new Map()
  for(let x of bd.changes){if(!groups.has(x.board))groups.set(x.board,[]);groups.get(x.board).push(x)}
  return `<div class="stack rewire"><div class="line"><h3>${groups.size} 个版图 · 接线变化</h3><div class="actions">${badge(bd.changed_connections+' 条改变','gold')} ${badge(bd.unchanged_connections+' 条保持','ok')}</div></div>${detail}
  ${Array.from(groups.values()).map(group=>`<div><b>${E(group[0].board_name)}</b>${group.length===2?`<div class="cols wiregrid">${wireGraphic({changes:group},'before')}${wireGraphic({changes:group},'after')}</div>`:''}
   ${group.map(x=>row(x.net,`<span class="mono">${E(x.before)}　→　${E(x.after)}</span>`)).join('')}</div>`).join('')}</div>`
 }
 return `<section class="rewire">
 <div class="line"><h3>${E(bd.changes[0].board_name)} · 接线变化</h3><div class="flex gap6">${badge(bd.changed_connections+' 条改变','gold')} ${badge(bd.unchanged_connections+' 条保持','ok')}</div></div>
 <div class="cols wiregrid">${wireGraphic(bd,'before')}${wireGraphic(bd,'after')}</div>
 <div class="table-wrap"><table class="narrow"><thead><tr><th>信号</th><th>模型行号</th><th>改动前</th><th>改动后</th></tr></thead><tbody>
 ${bd.changes.map(x=>`<tr><td><b class="mono">${E(x.net)}</b></td><td>${x.line}</td><td class="mono">${E(x.before)}</td><td class="mono accent">${E(x.after)}</td></tr>`).join('')}</tbody></table></div>
 ${bd.rule_changes?.length?`<div class="rules spacer">${bd.rule_changes.map(x=>`<div class="rule"><b class="grow">${E(x.label)}</b>${status(x.before)}${I('go')}${status(x.after)}</div>`).join('')}</div>`:''}
 ${detail}<p class="caption spacer">这里按电路原件中的端点对绘制。器件、焊盘和信号配对可追溯，布线几何及电气性能需单独验证。</p></section>`
}
const diffLine=x=>'<div class="'+(x.startsWith('+++')||x.startsWith('---')?'filename':x.startsWith('+')?'add':x.startsWith('-')?'del':x.startsWith('@@')?'at':'')+'">'+E(x)+'</div>'
const resolutionList=(items,combined)=>`<div class="rules">${items.map(t=>`<div class="rule"><div class="grow break"><b>${E(t.key)}</b><small>${combined?'当前方案':'主线'} ${E(t.current)}　${combined?'来源方案':'来稿'} ${E(t.incoming)}</small></div>${badge(t.choice==='current'?(combined?'保留当前方案':'保留主线'):(combined?'采用来源方案':'采用来稿'),'gold')}</div>`).join('')}</div>`
export function nativeDiff(x,label,open=false){
 if(!x)return ''
 const describe=s=>s.replace(' (needs explicit confirmation)',' · 需要明确确认').replace(' (changed in the repository since the last-seen commit)',' · 目标在基准后发生变化').replace(' (the annotation names an id the repository branch no longer has)',' · 标识在目标中缺失')
 const details=x.entries.map(r=>`<div class="rule"><div class="grow break"><b>${E(r.element)}</b><small>${E(describe(r.label))}</small>
 ${r.properties.length?`<small>${E(r.properties.join(' · '))}</small>`:''}</div>
 ${badge(({conflict:'冲突',create:'新增',update:'更新',delete:'删除'})[r.kind],r.kind==='conflict'?'bad':r.kind==='delete'?'gold':'blue')}</div>`).join('')
 return `<details class="fold" ${open?'open':''}><summary>${E(label)}　新增 ${x.create} · 更新 ${x.update} · 删除 ${x.delete} · 冲突 ${x.conflict}</summary>
 <div class="pad"><small>按模型图元素统计 · ${E(x.scope==='unbound scope'?'本地完整模型':x.scope)} · 差异摘要 ${E(x.seal.slice(0,14))}</small>
 ${x.uncarried?.length?hint('仓库未参与比对的属性 '+x.uncarried.join('、'),'warn'):''}
 ${x.total>x.entries.length?hint('已列出全部冲突、全部删除及部分其他条目，共 '+x.entries.length+' 项。请展开文件差异核对原件。','warn'):''}
 <div class="rules native-entries">${details||'两份模型图一致'}</div></div></details>`
}
function nativeView(p){
 const u=p.upstream
 if(!u)return ''
 return `<div class="stack"><div class="line"><strong>OpenSysML · 元素变更</strong>
 ${badge(u.confirmConflicts||u.confirmDeletes?'需核对':u.final.delete?'含删除':'已比较',u.confirmConflicts||u.confirmDeletes||u.final.delete?'gold':'blue')}</div>
 ${p.identity?hint('本次为 '+p.identity.annotated+' 个具名对象生成稳定标识。未写入标识的匿名元素 '+p.identity.unnamed+' 个。首次更换标识会显示旧图元素删除、新图元素新增，请核对下方清单。原件不变。'):''}
 ${u.gitFiles?.length?hint('由 Git 三方合并生成候选文本，已重新解析。请核对双方改动。文件 '+u.gitFiles.join('、'),'warn'):''}
 ${(u.wireFiles||[]).map(v=>`<div class="pad connector-review"><strong>按连接重放 · ${E(v.file)}</strong>${row('采用来源',E(v.applied.join('、')||'无'))}${row('跳过整组',E(v.skipped.join('、')||'无'))}</div>`).join('')}
 ${u.original?`<small>共同起点 ${vno(u.baseNumber)}　来源 ${vno(u.sourceNumber)}　目标 ${vno(u.targetNumber)}</small>`:''}
 ${nativeDiff(u.original,'直接同步来源到目标')}
 ${nativeDiff(u.combined,'合成后对照共同起点')}
 ${u.combined?.conflict?hint('旧基准下仍有 '+u.combined.conflict+' 项冲突。请核对对象和文件差异，确认目标已有的改动是否保留。','warn'):''}
 ${nativeDiff(u.final,'相对目标的实际变化',u.confirmDeletes)}
 ${p.summary?.native?.identityProjection?hint('OpenSysML 已校验含标识的完整模型。旧校验器仅在移除标识标注的临时副本上复验工程约束。'):''}
 </div>`
}
export function changeView(plan,{compact=false,inspect=false}={}){
 const {delta:d,summary:s,board:bd,impact:a}=plan
 const changes=d.parameters||[],fl=d.files||[],lines=d.lines||[]
 const isBoard=!!bd?.changes?.length
 let result=`<div class="stack changes">
 ${labSummary(s?.lab)}
 ${plan.resolutions?.length?panel('冲突处理决定',resolutionList(plan.resolutions,plan.operation==='combine'||!!plan.composition)):''}
 ${nativeView(plan)}
 ${isBoard?wiring(bd):''}
 ${changes.length?`<div class="table-wrap"><table class="delta-table narrow"><thead><tr><th>改动项</th><th>修改前</th><th>修改后</th><th>来源</th></tr></thead>
 <tbody>${changes.map(t=>`<tr><td><b>${E(display(t))}</b><small class="mono">${E(t.key)}</small></td>
 <td class="old">${E(t.before??'—')} <small>${E(last(t.oldUnit)||unit(t))}</small></td><td class="new">${E(t.after??'—')} <small>${E(unit(t))}</small></td><td>${E(t.file)}<small>第 ${t.line} 行</small></td></tr>`).join('')}</tbody></table></div>`:''}
 ${!fl.length?hint('两版的全部文件内容一致。'):''}
 ${d.added||d.removed||d.connectionsAdded||d.connectionsRemoved?`<details class="fold"><summary>结构变化　对象 +${d.added} / −${d.removed}　连接 +${d.connectionsAdded} / −${d.connectionsRemoved}</summary>
 <pre class="diff-code">${[...d.removeObjects.map(t=>'- '+t),...d.addObjects.map(t=>'+ '+t),...d.removeLinks.map(t=>'- '+t.join('　')),...d.addLinks.map(t=>'+ '+t.join('　'))].map(diffLine).join('')}</pre><small class="pad">每组至多列出前 40 项</small></details>`:''}
 <div class="test-strip">
 <div class="line"><strong>本版检查</strong><div class="flex gap6">${badge('OpenSysML 通过','ok')}${badge(s.native.status==='pass'?'原生复验通过':s.native.status==='hold'?'原生复验有未决项':'原生复验未完成',s.native.status==='pass'?'ok':'gold')}${s.checkable?(s.native.status==='pass'?badge('未发现阻断项','ok'):badge('旧版记录 · 覆盖不全','gold')):badge(s.blocks.length+' 项阻断','bad')}</div></div>
 ${registerNotes(s.register)}
 ${s.rules.length?ruleList(s.rules):''}
 ${s.blocks.length?hint(s.blocks.join('。'),'error'):''}</div>
 ${fl.length?`<details class="fold" ${!isBoard&&!compact&&!inspect?'open':''}><summary>文件变化　${fl.length} 份　<span class="muted">${E(fl.map(f=>f.name).join('、'))}</span></summary>
 ${lines.length?'<pre class="diff-code">'+lines.map(diffLine).join('')+'</pre>':''}${d.truncated?hint('原文差异只展示前 160 行，每行最多 600 个字符。核对完整内容请导出两版文件。','warn'):''}
 <div class="file-ids">${fl.map(f=>`<div><b class="break grow">${E(f.name)}</b>${code(f.before)}${I('go')}${code(f.after)}</div>`).join('')}</div></details>`:''}
 <details class="fold" ${!compact&&!isBoard?'open':''}><summary>关联范围　${fmt(a.candidates)} 个复核候选　<span class="muted">共 ${fmt(a.total)} 个定位对象</span></summary>
 <p class="caption inset">候选由声明、归属与连接关系推导。名单只提示排查，不代表下游值已修改或实物失效。${a.limited?'只展示部分结果，请分组查看。':''}</p>${impactView(a.items)}</details>
 <details class="fold"><summary>校验详情与模型摘要</summary><div class="pad">${checks(s)}</div></details></div>`
 return result
}
export function branches(){
 const d=S.doc,main=branchMain(),branches=d.branches.slice().sort((a,b)=>a.id===main.id?-1:b.id===main.id?1:b.created.localeCompare(a.created))
 const combine=writable()&&can('edit')&&d.branches.some(t=>t.id!==S.b&&t.id!==d.project.main&&t.state==='open'&&t.head!==t.fork)
 return heading('独立方案','从任意已保存版本建立方案。只有独立审查通过后，主线才会前进。',(combine?button('combine','合入其他方案','branches'):'')+mergeBtn()+(can('branch')?button('fork','新建方案','plus','major'):''))+
 `<div class="split"><section class="panel branch-cards">${branches.map(b=>{
  const is=b.id===main.id, r=d.history.find(x=>x.id===b.head),active=S.b===b.id&&head(),req=d.reviews.find(x=>x.branch===b.id)
  return `<div class="branch-card ${active?'active':''}"><div class="line"><div class="group gap6"><span class="glyph">${I(is?'shield':'branches',18)}</span><h2>${E(b.name)}</h2> ${is?badge('受保护','gold'):status(b.state)} ${!is&&req?.state==='pending'?status('pending'):''}${active?badge('当前','ok'):''}</div><div class="actions">${!active?originLink(b.id,'进入方案'):''}${!is&&b.head!==b.fork?button('diff-two','对比起点','diff','small',data('a',b.fork)+' '+data('b',b.head)):''}${req?button('review','审查记录','review','small',data('id',req.id)):''}</div></div>
  <p class="sub">${is?'主线最新版本':'基于 '+ver(b.fork)+' 创建'} · ${E(b.actor||b.owner)} · ${daytime(b.created,true)}</p>
  <div class="branch-link">${!is?vs(b.fork)+'<i></i>':''}${vs(b.head,'focus')}<b class="ellipsis grow">${E(r?.comment)}</b>${revjob(b.head)?status(revjob(b.head).state):badge('仅本地')}</div></div>`
 }).join('')}</section>
 <div class="stack">${panel('基线标签',d.tags.length?'<div class="box-list">'+d.tags.map(t=>row(t.name,when(t.rev,ver(t.rev)))).join('')+'</div>':empty('尚未固定标签','只有通过检查的主线版本可设为基线。','','tag'),isMain()&&can('tag')?button('tag','加标签','tag','link'):'')}
 ${panel('合稿规则',`<ol class="steps"><li>从共同起点识别两侧改动。</li><li>同文件内互不重叠的数值可以组合。同一参数改成不同值时，必须明确选择。</li><li>独立账号重新校验后才可确认合入。任一侧更新都会让旧申请失效。</li></ol>`)} </div></div>`
}

export const useRevision=(v)=>button('checkout',ver(v),'','link',data('r',v))
function revisionChanges(r){
 const d=r.delta,items=d?.parameters||[]
 if(!r.prev||!d){
  const list=Object.keys(r.files||{})
  return `<section class="nx-section">${bar('导入原件','',badge(list.length+' 份文件'))}<div class="pad ws-files">
   ${list.slice(0,16).map(file=>`<span>${I('source',15)} ${E(file)}</span>`).join('')}
   ${list.length>16?'等 '+fmt(list.length)+' 份文件':''}</div></section>`
 }
 const lines=d.lines||[],links=[...(d.removeLinks||[]).map(a=>['移除',...a]),...(d.addLinks||[]).map(a=>['新增',...a])]
 const file=(d.files||[]).map(f=>f.name).join('、')
 const human=k=>[k.split('::').slice(0,-1).join('::'),k].filter(Boolean).map(readableKey).join(' · ')
 const delta=`${items.map(t=>`<tr><td>${badge('修改参数','blue')}</td><td title="${E(t.key)}"><b>${E(human(t.key))}</b></td>
 <td class="old">${E(t.before??'—')} ${E(last(t.oldUnit)||'')}</td><td class="new">${E(t.after??'—')} ${E(last(t.unit)||'')}</td></tr>`).join('')}
 ${links.map(([type,k,left,right])=>`<tr><td>${badge(type,type==='新增'?'ok':'bad')}</td><td>${E(k)}</td><td>${E(left)}</td><td>${E(right)}</td></tr>`).join('')}`
 const summary=`${fmt(d.files?.length||0)} 份文件　·　对象 +${d.added||0} / −${d.removed||0}　·　关系 +${d.connectionsAdded||0} / −${d.connectionsRemoved||0}`
 return `<section class="nx-section ws-change">${bar('模型差异',button('diff-two','完整对照与检查','diff','link',data('a',r.prev)+' '+data('b',r.id)),badge(ver(r.prev)+' → '+ver(r.id)))}
 <div class="ws-diff-caption"><b>${E(file||'原件无变化')}</b><small>${E(summary)}</small></div>
 ${items.length||links.length?`<div class="table-wrap"><table class="delta-table narrow"><thead><tr><th>变更</th><th>对象或关系</th><th>原值 / 起点</th><th>新值 / 终点</th></tr></thead><tbody>${delta}</tbody></table></div>`:''}
 ${lines.length?`<details class="ws-source-change"><summary>查看原文差异</summary><pre class="diff-code" tabindex="0" aria-label="相对上一版本的原文差异">${lines.map(diffLine).join('')}</pre></details>`:''}
 ${d.truncated?hint('原文片段已截断，请核对两个版本的完整文件。','warn'):''}
 ${links.length<(d.connectionsAdded||0)+(d.connectionsRemoved||0)?hint('表格只展示版本记录保留的部分关系，请结合完整模型核对。'):''}</section>`
}
function selectionRecord(detail,ids,latest){
 const d=S.doc,r=detail.revision,active=r.id===S.r,headId=branchMain().head
 const included=ancestry(d.history,headId).has(r.id)
 const lineage=r.id===headId?badge('主线当前版本','ok'):included?badge('已进入主线历史','blue'):badge('未进入主线','gold')
 const pick=id=>button('nx-revision',ver(id),'','link',data('id',id))
 const reviews=d.reviews.filter(t=>t.src===r.id||t.result===r.id)
 const rules=r.summary.rules||[],held=rules.filter(t=>t.status==='holds').length
 const proof=detail.proofs||[],tags=d.tags.filter(t=>t.rev===r.id)
 const outcome=r.summary.native?.status
 const related=`${reviews.map(q=>`<div class="ws-request"><div class="line">${button('review',q.title,'review','link',data('id',q.id))}${status(q.state)}</div>
 <small>${E(q.author)} · ${ver(q.src)} → 主线 ${ver(q.dest)}</small>${q.reason?`<p>${E(q.reviewer||'审查')}　${E(q.reason)}</p>`:''}</div>`).join('')}`
 return `<aside class="nx-section nx-side ws-selection">
 ${bar('所选版本 '+ver(r.id),'',lineage)}
 <section><div class="line"><b>${E(tasklabel(r))}</b>${active?badge('当前打开','gold'):button('checkout','打开此版本','history','small',data('r',r.id))}</div>
 <h2>${E(r.comment||'未填写修改说明')}</h2>
 <div>${row('记录人',E(r.actor))}${row('所在方案',E(br(r.branch)))}${row('写入时间',daytime(r.stamp,true))}
 ${row('修改基于',r.prev?pick(r.prev):'初始导入')}${r.other?row('第二来源',pick(r.other)):''}${r.meta.target?row('撤销的版本',pick(r.meta.target)):''}
 ${tags.length?row('基线',tags.map(t=>badge(t.name,'gold')).join('')):''}</div>
 ${included&&r.id!==headId?'<p>该版本在主线历史中。后续修改可能覆盖其内容，请与当前主线对照。</p>':''}
 ${r.id!==headId?button('diff-two','与当前主线 '+ver(headId)+' 对照','diff','small',data('a',r.id)+' '+data('b',headId)):''}</section>
 <section><h3>检查与审查</h3><div>
 ${row('模型检查',r.summary.valid?badge('通过','ok'):badge('需复核','gold'))}
 ${row('原生复验',outcome==='pass'?badge('通过','ok'):badge(outcome==='hold'?'未决':'未完成','gold'))}
 ${row('工程判据',rules.length?badge(held+' / '+rules.length+' 通过',held===rules.length?'ok':'bad'):'未设定')}
 ${row('复核依据',status(r.meta.verification||'unverified'))}
 </div>${related||'<p>此版本没有直接关联的审查申请。</p>'}
 ${proof.length?`<details><summary>复验记录 · ${proof.length}</summary>${proof.map(t=>`<p>${E(display(t.subject))} · ${E(t.author)}　${E(t.note)}</p>`).join('')}</details>`:''}
 <details><summary>提交与同步</summary>${row('本机提交',code(r.git,13))}${row('共享库',revjob(r.id)?status(revjob(r.id).state):badge('仅本地'))}</details></section>
 <section class="nx-buttons">${active&&can('branch')?button('fork','从此版本建立方案','branches','small'):''}
 ${active?tab('evidence','复核依据','shield','small'):''}
 ${r.prev&&latest&&ids.has(r.id)?button('undo','撤销这次改动','restore','small',data('id',r.id)):''}</section></aside>`
}
export function timeline(){
 const d=S.doc,r=d.revision,choice=revisionChoice(),{entries,detail,ids}=choice,v=detail.revision
 const items=k=>d.history.map(t=>opt(t.id,ver(t.id)+' · '+br(t.branch)+' / '+t.comment,k)).join('')
 const latest=head()&&(writable()||isMain())&&can('branch')
 const pending=d.reviews.filter(t=>t.state==='pending').length
 const buttons=tab('branches','管理方案','branches')+tab('reviews',pending?'待审 '+pending:'审查记录','review',pending?'major':'')+mergeBtn()+
  (can('tag')&&r.branch===d.project.main?button('tag','标记基线','tag'):'')+zipbar()
 const compare=d.history.length>1?`<details class="ws-check-more"><summary>任意版本对照</summary>
 <section class="panel compare-control"><div><small>从版本</small><select aria-label="对比起点" id="from-rev">${items(S.branchA||v.prev||d.history[0].id)}</select></div>${square('flip','交换版本','swap')}<div><small>到版本</small><select aria-label="对比终点" id="to-rev">${items(S.branchB||v.id)}</select></div>${button('compare','比较差异','diff','major')}</section></details>`:''
 const history=`<details class="ws-check-more"><summary>工程时间线 · ${entries.length} 个版本</summary>
 <div class="timeline">${entries.map(t=>`<div class="point ${t.id===v.id?'active':''} ${t.branch===d.project.main?'main':'fork'}">
 <button class="timeline-touch" data-do="nx-revision" ${data('id',t.id)}><span class="number">${vs(t.id,t.id===v.id?'focus':'')}</span>
 <div class="grow"><b>${E(t.comment)}</b><div class="sub">${E(br(t.branch))}　·　${E(t.actor)}　·　${daytime(t.stamp)}</div></div>
 ${badge(tasklabel(t))}</button>
 <div class="actions">${t.prev?square('diff-two','与上一版本比较','diff',data('a',t.prev)+' '+data('b',t.id)):''}</div></div>`).join('')}</div></details>`
 return `<div class="nx-tools ws-rev-tools"><label class="check"><input id="ancestors" type="checkbox" ${S.ancestors?'checked':''}>只看当前版本的历史</label><div class="grow"></div>${buttons}</div>`+
 (!can('tag')&&S.me.role==='reviewer'?hint('您可以在授权区域内审查。固定工程基线需要完整区域的审查权限或管理员权限。'):'')+
 `<div class="nx-work ws-history"><div class="nx-stack">${revisionGraph(choice)}${revisionChanges(v)}${compare}${history}
 ${latest?hint('撤销将先预览逆向差异，原有历史和标签保留。在主线上发起时会先建立独立方案。'):''}</div>${selectionRecord(detail,ids,latest)}</div>`
}
export function reviewTask(t){
 if(!t)return ''
 return `<div class="review-task"><div class="line"><b>${E(t.goal)}</b><small>${E(t.owner)} · ${ver(t.revision)}</small></div><p>${E(t.criteria)}</p>
 ${(t.targets||[]).map(v=>`<div class="goal-descr"><code>${E(v.key)}</code><b>${E(v.left)} ${E(v.op)} ${E(v.value)} ${E(v.unit)}</b> ${status(v.status)}</div>`).join('')}<small>${t.targets?.length?'量化目标按合稿版本核对。文字中的其他要求仍需逐项确认。':'本任务只登记了文字要求，请审查人逐项核对。'}</small></div>`
}
export function reviews(){
 const d=S.doc,items=d.reviews,x=S.review
 return heading('合稿审查','每份申请都绑定两侧的具体版本与文件摘要。独立审查员复验后才能合入。',mergeBtn()+button('refresh','刷新','refresh'))+
 (items.length?`<div class="review-layout">
 <div class="stack">${panel('全部申请',`<div class="review-list">${items.map(q=>`<button data-do="review" class="${x?.id===q.id?'active':''}" data-id="${q.id}"><div class="line">${status(q.state)} <small>${daytime(q.stamp)}</small></div><strong>${E(q.title)}</strong><span class="sub">${E(q.author)} · ${E(br(q.branch))}</span></button>`).join('')}</div>`,badge(items.length))}
 ${hint('提交人和本次变更的修改人均不能批准自己的方案。旧申请失效后需重新预览并提交。')}</div>
 ${x?panel(x.title,`<div class="pad stack">${routeView(x.plan.context)}
 ${x.plan.task?reviewTask(x.plan.task):`<div class="line"><small>没有绑定变更任务</small>${tab('workflow','查看工作任务','review','link')}</div>`}
 ${['rejected','withdrawn','stale'].includes(x.state)&&can('branch')&&d.branches.find(b=>b.id===x.branch)?.state==='open'?button('resume-review','继续修改此方案','edit','',data('b',x.branch)):''}
 <div class="line"><span class="sub">提交人 ${E(x.author)}　·　摘要 ${code(x.signature,13)}</span><div class="actions">
 ${x.canWithdraw?button('withdraw','撤回申请','restore'):''}${x.canReview?button('reject','退回','restore')+button('recheck','独立复验','shield','major'):''}
 ${x.result?when(x.result,'打开合稿 '+ver(x.result),'major'):''}</div></div>
 ${x.state==='pending'&&!x.canReview?hint('当前账号无法审批这份申请，请由有权限且未参与修改的独立账号复验。','warn'):''}
 ${x.state==='stale'?hint('失效原因　'+(x.reason||'版本已变化。请在最新主线上重新预览合稿。'),'warn'):
   x.reason?hint((x.reviewer||'审查人')+'　'+x.reason,x.state==='approved'?'ok':'warn'):''}
 ${changeView(x.plan.report,{compact:true})}</div>`,status(x.state)):''}</div>`:
 panel('审查队列',empty('还没有申请','在独立方案中保存修改，然后预览合稿。',tab('branches','查看独立方案','branches','major'),'review')))
}
export function storage(){
 const d=S.doc,jobs=d.jobs,done=jobs.filter(j=>j.state==='verified'),fail=jobs.filter(j=>j.state==='failed'),repo=d.repo
 const job=revjob(S.r),proof=job?.receipt,shared=d.project.shared
 return heading('共享仓库',revbar(),button('refresh','刷新','refresh')+(can('manage')?(repo.restartable?button('repo-restart','重启共享服务','refresh','major'):!shared?button('share','启用共享','storage','major'):fail.length?button('retry','对账后重试','refresh','major'):''):''))+
 `<div class="split"><div class="stack">
 <div class="repo-banner"><div class="line"><div><div class="caps">Flexo MMS　/　OpenMBEE</div><h2>${repo.online?'仓库服务已连接':E(repo.message)}</h2></div><b>${done.length}<span> / ${jobs.length}</span></b></div>
 <div class="track"><i style="width:${jobs.length?done.length/jobs.length*100:0}%"></i></div>
 <div class="line"><span>${!shared?'工程只保存在本机':done.length===jobs.length?'全部任务已回读核对':E(repo.activity||'按先后顺序同步工程版本')}</span><span>${fail.length?'待核对 '+fail.length+' · ':''}等待或处理中 ${jobs.length-done.length-fail.length}</span></div></div>
 ${!shared?hint('启用后会按原顺序处理已有的版本、独立方案与标签，并保存原始文件副本。'):''}
 ${fail.length?hint(fail.map(t=>t.message).join('。'),'error'):''}
 ${panel('同步任务',jobs.length?`<div class="table-wrap"><table><thead><tr><th>操作</th><th>对象</th><th>仓库提交</th><th>状态</th><th></th></tr></thead><tbody>
 ${jobs.map(j=>`<tr data-do="receipt" data-seq="${j.seq}" class="${j===job?'selected':''}"><td>${E(tlabel[j.action])}<small>${daytime(j.finished||j.stamp)}</small></td><td><b>${E(taskName(j))}</b></td><td>${code(j.receipt.head,12)}</td><td>${status(j.state)}</td><td>${square('receipt','查看仓库记录','right',data('seq',j.seq))}</td></tr>`).join('')}</tbody></table></div>`:empty('没有待同步内容','','','storage'))}
 </div><div class="stack">${panel('检查所选版本',`<div class="pad stack"><div class="line"><b>${vs(S.r,'focus')}　${E(br(d.revision.branch))}</b>${job?status(job.state):badge('仅本地')}</div><div>
 ${row('本机版本',code(d.revision.git,13))}${row('仓库提交',code(proof?.head,13))}${row('模型与清单三元组',proof?.triples?fmt(proof.triples):'—')}${row('关联原件',proof?.artifacts||'—')}${row('清单摘要',code(proof?.manifest,13))}</div>
 ${proof?.native?`<hr><b>OpenSysML · 元素同步</b>${row('原生提交',code(proof.native.head,16))}${row('同步后差异','0 项')}
 ${row('新增 / 更新 / 删除',[proof.native.counts.create,proof.native.counts.update,proof.native.counts.delete].join(' / '))}
 <details class="fold"><summary>仅保存在完整归档的属性</summary><pre class="diff-code">${E(proof.native.uncarried.join('\n')||'无')}</pre></details>`:''}
 ${job?.state==='verified'?button('confirm','回读历史模型','storage','major wide')+(can('export')?button('download-server','下载并核验仓库原件','download','wide')+'<p class="caption">只下载这一版，不会移动主线。需要恢复时请从历史版新建方案。</p>':''):hint('本机保存与仓库确认分开记录。任务完成后可回读该版本。')}</div>`)}
 ${hint('仓库按分支保存模型图和原件清单。本机保留审查、权限、局部撤销及合稿记录。两个标识分别指向同一次修改的本地提交和仓库提交。')}</div></div>`
}


