import {boardProbe,traceButton,keyOf,boardFile as d00,boardDetails} from './board-probe.js'
import {state} from './station.js'
import {memberGraph} from './cockpit.js'
import {S,E,$,$$,api,work,button,square,badge,status,opt,data,row,code,hint,empty,panel,I,fmt,size,short,daytime,last,initials,roleName,actionName,stateName,kindName,can,num,br,ver,vs,isMain,head,writable,current,branchMain,revjob,tasklabel,alertBar,openDialog,closeDialog,showError,encodeFiles} from './ui.js'
import {display,unit,kind,choosePackage,packSelect,graphPanel,wireGraphic} from './graph.js'
import {heading,revbar,tab,when,lineFile,checks,ruleList,editing,zipbar} from './panels.js'

import {wiring,mergeBtn,briefCheck} from './journal.js'
import {boardBook} from './overview-map.js'
const nameBoard=k=>{
 const b=S.board.boards.find(x=>x.key===k)
 return b?(b.assigned?'已归属板组':'独立版图')+' · '+b.name:'—'
}
export function traceTable(){
 const a=S.board,k=S.boardPart||'*',q=S.filter.toLowerCase()
 if(S.showGaps){
  const uncovered=a.unmapped.filter(t=>(k==='*'||t.board===k)&&[t.net,t.net_record,...t.records,...(t.terminals||[])].join(' ').toLowerCase().includes(q))
  return `<div class="trace-note">${fmt(uncovered.length)} / ${fmt(a.unmapped.length)} 个未映射网络。原件中存在，当前系统模型无对应连接。不会推断为断路或验证通过。</div>
   <div class="table-wrap scroll-y"><table><thead><tr><th>版图</th><th>网络名</th><th>原件网络记录</th><th>归属焊盘</th><th>覆盖状况</th></tr></thead><tbody>
   ${uncovered.map(t=>`<tr data-do="gap" data-board="${E(t.board)}" data-record="${t.net_record}"><td>${E(nameBoard(t.board))}</td><td class="mono"><b>${E(t.net)}</b><small>${E(t.terminals?.slice(0,3).join('　')||'')}${t.pads>3?'…':''}</small></td><td class="mono">${t.net_record}</td><td>${t.pads}</td><td>${badge(t.reason,'gold')} ${I('right',12)}</td></tr>`).join('')}</tbody></table></div>`
 }
 const book=boardBook(S.doc.index,S.doc.revision.summary.board),byLocation=new Map(),file=d00()
 if(book)for(const wire of book.byLine.values()){
   if(wire.e.file!==file||!wire.scope.info)continue
   const key=wire.scope.info.key+':'+wire.e.line
   byLocation.set(key,byLocation.has(key)?null:wire)
 }
 const desc=t=>{
   const row=byLocation.get(t.board+':'+t.line)
   if(!row)return ''
   const endpoint=o=>o.part.title+' · 引脚 '+o.code
   return endpoint(row.a)+' ↔ '+(row.net.branch?'多端网络':endpoint(row.b))
 }
 const rows=a.traces.filter(t=>(k==='*'||t.board===k)&&[t.net,t.endpoints,desc(t),t.line,t.net_record,...t.records].join(' ').toLowerCase().includes(q))
 return boardProbe(rows,file)+`<div class="trace-note">显示 ${fmt(rows.length)} / ${fmt(a.traces.length)} 条连接　·　选一行追线，可用 ↑ ↓ 切换</div>
 <div class="table-wrap scroll-y"><table><thead><tr><th>区域</th><th>信号</th><th>连接端点</th><th>归网记录</th><th>模型定位</th></tr></thead><tbody>
 ${rows.slice(0,1000).map(t=>`<tr class="${keyOf(t)===state().net?'nx-picked-trace':''}" data-do="nx-net" ${data('net',keyOf(t))} tabindex="${keyOf(t)===state().net?'0':'-1'}" aria-selected="${keyOf(t)===state().net}"><td>${E(nameBoard(t.board))}${t.same_name_boards>1?`<small>${t.same_name_boards} 个版图同名</small>`:''}</td><td class="mono"><b>${E(t.net)}</b><small>${t.kind==='branch'?'分支':'直连'} · 记录 ${t.net_record}</small></td><td>${desc(t)?`<b>${E(desc(t))}</b><small class="mono">${E(t.endpoints)}</small>`:E(t.endpoints)}${t.ambiguous_records?.length?badge('同名焊盘','gold'):''}</td><td class="mono">${head()&&S.session.localExamples?t.records.map(n=>button('terminal-pad',String(n),'','term-record',data('record',n)+' '+data('board',t.board))).join(' / '):E(t.records.join(' / '))}<small>${t.routing?.total?'布线记录 '+fmt(t.routing.total)+' 条':'未检出布线记录'}</small></td><td><div class="trace-cell">${traceButton(t)}${lineFile(d00(),t.line,'行 '+t.line)}${button('diagram-line','拓扑','graph','link',data('file',d00())+' '+data('line',t.line)+' '+data('net',keyOf(t)))}${S.board.options.some(v=>v.board===t.board&&v.lines.includes(t.line))?button('pair-here','配对','swap','link',data('net',keyOf(t))):''}</div></td></tr>`).join('')}
 </tbody></table></div>`
}
export function pairChoice(){
 const a=S.board
 const current=!S.showGaps&&a.traces.find(t=>keyOf(t)===state().net)
 if(!current){
  S.pair=''
  return `<div class="pad">${S.showGaps?hint('这些网络缺少到系统模型的映射。选择一行核对原件端子，无法据此判断物理通断。','warn'):hint('请选择一条已映射的连接。')}</div>`
 }
 const available=a.options.filter(v=>v.board===current.board&&v.lines.includes(current.line))
 const x=available.find(v=>v.key===S.pair)||available[0]
 if(!x){S.pair='';return boardDetails(current,d00(),'')}
 S.pair=x.key
 const queue=(S.queue||[]).map(k=>a.options.find(v=>v.key===k)).filter(Boolean),included=queue.includes(x)
 return boardDetails(current,d00(),`<div class="ws-pair-edit stack"><div>
 <label>同一器件上的两个端点<select id="pair-choice" aria-label="待交换端点">${available.map(v=>opt(v.key,v.label,S.pair)).join('')}</select></label>
 <p class="caption spacer">共 ${available.length} 对。只列同一器件、共同对端的发送与接收信号或正负信号直连。请核对设计意图。</p></div>
 <div class="line"><b>${E(x.board_name)}</b>${x.verified?status(x.status):badge('无专用接口判据','gold')}</div>
 ${x.terminals.map((term,i)=>`<div class="pair-option"><b class="mono">${E(term)}</b><b class="mono">${E(x.nets[i])}</b><small>原件记录 ${x.records[i]}</small><div class="trace-cell">${lineFile(d00(),x.lines[i],'第 '+x.lines[i]+' 行')}${button('diagram-line','拓扑','graph','link',data('file',d00())+' '+data('line',x.lines[i]))}</div></div>`).join('')}
 <div class="pair-peers">${x.terminals.map((t,i)=>row(t,`<span class="mono">${E(x.peers[i])} → ${E(x.peers[1-i])}</span>`)).join('')}</div>
 ${writable()?`<div class="actions">${button('swap-pins','只预演这一组','swap',queue.length?'':'major') +button('queue-pins',included?'移出批次':'加入批次',included?'minus':'plus','',data('key',x.key))}</div>
 ${queue.length?`<section class="batch-pins"><div class="line"><b>改线批次 · ${queue.length} / ${a.max_pairs}</b>${button('clear-pins','清空','','link')}</div>${queue.map(v=>`<div><span>${E(v.label)}</span>${square('queue-pins','移除此组','close',data('key',v.key))}</div>`).join('')}${button('batch-pins','联合预演 '+queue.length+' 组','swap','major wide')}</section>`:''}`:can('branch')?button('fork','在独立方案中改线','branches','major wide'):''}
 ${hint('当前操作只修改电路副本的端点归网和模型。不会重布铜线、更新原理图或验证电气性能。','warn')}</div>`)
}
export function board(){
 const d=S.doc,a=S.board,r=d.revision,b=r.meta.board
 if(!a)return heading('板级接线',revbar())+panel('原件配对',empty('没有对应的板级模型与电路原件','可在导入时一同选择 D00.sysml 和配套 .epro2 电路原件。',tab('files','查看工程原件','files','major'),'board'))
 const cv=a.coverage,figures=[['配对版图',a.boards.length],['模型连接',a.connections],['已映射网络',fmt(cv.nets)+' / '+fmt(cv.total_nets)],['已映射焊盘',fmt(cv.pads)+' / '+fmt(cv.total_assigned)]]
 const tools=(head()&&S.session.localExamples?button('terminal-open','端子复核','pin'):'')+(b?.changes?.length?button('board-view','本版接线变化','diff'):'')+mergeBtn()+button('checks','检查依据','shield')
 return `<div class="ws-board-summary"><div class="overview-stripe board-count">${figures.map(([k,v])=>`<div><span>${E(k)}</span><b>${v}</b></div>`).join('')}</div>
 <div class="actions">${tools}</div></div>
 <div class="split ws-probe-layout"><div class="stack">
 ${b?.changes?.length?panel('原件与模型同步修改',`<div class="pad">${wiring(b)}</div>`,briefCheck(r.summary)):''}
 <section class="panel ws-probe-panel"><div class="tabbar"><button type="button" data-do="trace-mode" data-kind="mapped" class="${S.showGaps?'':'active'}">已映射连接　${fmt(a.connections)}</button><button type="button" data-do="trace-mode" data-kind="unmapped" class="${S.showGaps?'active':''}">未映射网络　${fmt(a.unmapped.length)}</button></div>
 <div class="toolbar"><label class="query grow">${I('search')}<input id="query" aria-label="查找端点" value="${E(S.filter)}" placeholder="${S.showGaps?'网络名或原件记录号':'信号、器件、端点、归网记录或模型行号'}"></label>
 <select id="board-filter" class="compact">${opt('*','全部版图',S.boardPart)}${a.boards.map(x=>opt(x.key,x.name+' / '+x.layout,S.boardPart)).join('')}</select></div>
 <div id="found">${traceTable()}</div></section></div>
 <div class="stack">${panel('当前连接',`<div id="pair-detail">${pairChoice()}</div>`)}
 <details class="ws-check-more"><summary>覆盖与接口判据　${E(a.failed_rules?a.failed_rules+' 项未通过':'查看依据')}</summary>${panel('覆盖与同名核对',`<div class="pad">${ruleList(a.checks)}<p class="caption spacer">跨版图同名网络共 ${fmt(a.same_name_nets)} 个。以版图和归网记录定位，不能仅按名称认定相连。</p></div>`)}
 ${panel('基线接口判据',`<div class="pad">${ruleList(a.rules)}<p class="caption spacer">${E(a.rules_note)}</p></div>`,badge(a.failed_rules?a.failed_rules+' 项未通过':'人工设定',a.failed_rules?'bad':'gold'))}
 ${hint(a.notice,'warn')}</details></div></div>`
}
export function events(){
 const {events:items,intact}=S.events
 return heading('操作记录','按写入顺序串联本机事件。校验结果仅反映本机记录的连续性。',button('refresh','刷新','refresh'),badge(intact?'摘要链一致':'摘要链异常',intact?'ok':'bad'))+
 panel('工程事件',`<div class="table-wrap"><table><thead><tr><th>时间</th><th>操作者</th><th>事件</th><th>方案或版本</th><th>摘要</th><th>详情</th></tr></thead><tbody>${items.map(t=>`<tr data-do="event" data-id="${t.seq}"><td>${daytime(t.stamp,true)}</td><td>${E(t.actor)}</td><td><b>${E(tasklabel(t))}</b></td><td>${t.rev?vs(t.rev):''} ${E(br(t.branch))}</td><td>${code(t.seal,13)}</td><td>${I('right',14)}</td></tr>`).join('')}</tbody></table></div>`,badge(items.length+' 项'))
}
const authacts={setup:'初始化',login:'登录',logout:'退出',login_denied:'登录失败',locked:'暂时锁定',update_user:'修改账号',create_user:'新建账号'}
export function members(){
 const m=S.members,teams=ids=>ids.includes('*')?'全部授权':ids.map(q=>m.projects.find(t=>t.id===q)?.name||({'rainlily-drc':'规则与电路试验','device-design':'器件设计'})[q]||q).join('、')||'无'
 return heading('成员与权限','项目授权决定可读范围，模型区域限定写入或审查范围。',button('refresh','刷新','refresh')+button('member','添加成员','plus','major'))+
 memberGraph()+`<details class="ws-check-more"><summary>全部账号及授权范围</summary>${panel('本机账号',`<div class="table-wrap"><table><thead><tr><th>成员</th><th>角色</th><th>项目</th><th>可操作区域</th><th>状态</th><th></th></tr></thead><tbody>${m.users.map(t=>`<tr><td><b>${E(t.user)}</b></td><td>${E(roleName[t.role])}</td><td>${E(teams(t.projects))}</td><td class="mono">${E(t.areas.includes('*')?'全部区域':t.areas.join('、')||'无')}</td><td>${!t.enabled?badge('停用','bad'):t.locked_until?badge('暂锁','bad'):badge('启用','ok')}</td><td>${t.user===S.me.user?badge('本人'):button('member','编辑','edit','link',data('user',t.user))}</td></tr>`).join('')}</tbody></table></div>`)}
 </details><details class="ws-check-more"><summary>最近的账号活动</summary>${panel('最近的账号活动',`<div class="table-wrap"><table><thead><tr><th>时间</th><th>发起人</th><th>动作</th><th>成员</th></tr></thead><tbody>${m.events.map(t=>`<tr><td>${daytime(t.at*1000,true)}</td><td>${E(t.actor)}</td><td>${E(authacts[t.action]||t.action)}</td><td>${E(t.target)}</td></tr>`).join('')}</tbody></table></div>`)}
 </details>`
}
const evidenceBadge=k=>badge(({reviewed:'本版已复验',historical:'仅有历史复验',origin:'导入记录',stale:'需重新复核',ambiguous:'声明有歧义'})[k],({reviewed:'ok',historical:'blue',stale:'gold',ambiguous:'bad'})[k]||'')
export function evidence(){
 const list=S.record.items,r=S.doc.revision
 const current=list.find(x=>x.key===S.chosenProof)||list.find(x=>x.state==='stale')||list.find(x=>x.state==='reviewed')||list[0]
 const basis=current?.basis,direct=current?.versions
 const n=list.filter(x=>x.state==='reviewed').length,stale=list.filter(x=>x.state==='stale').length
 const changes=d=>`<div class="proof-change"><div class="line"><span class="flex gap6">${vs(d.rev)} <b class="mono">${E(d.before??'—')} → ${E(d.after??'—')}</b></span>${d.approved?button('review','查审查单','review','link',data('id',d.review)):when(d.rev,'读本版')}</div><p class="caption">${E(d.comment)}　·　${E(d.author)}</p></div>`
 return heading('复核依据',revbar(),button('checks','校验详情','shield')+tab('history','版本记录','history',''))+
 `<div class="split proof-layout"><div class="stack">
 ${panel('按字段核对',list.length?`<div class="table-wrap"><table><thead><tr><th>声明与上下文</th><th>本版值</th><th>最近复验</th><th>依据状态</th></tr></thead>
 <tbody>${list.map(v=>`<tr class="${v===current?'selected':''}" data-do="pick-proof" data-key="${E(v.key)}"><td><b>${E(display(v.key))}</b><small class="mono break">${E(v.key)}</small></td><td class="mono"><b>${E(v.value)}</b></td><td>${v.basis?vs(v.basis.rev)+' '+E(v.basis.author):'—'}</td><td>${evidenceBadge(v.state)}</td></tr>`).join('')}</tbody></table></div>`:empty('本版没有数值声明','可查阅模型校验、结构与文件差异，或板级接口核对记录。',r.summary.board?tab('board','查看板级审查','board','major'):tab('objects','查看对象目录','model','major')),
 badge(n+' 项本版复验 · '+stale+' 项需复核',stale?'gold':''))}
 ${hint('仅沿所选版本的前一版本追溯。另一方案的依据不会直接成为主线的复验记录。数值没变时，历史结论仍然只对原版负责。')}
 </div>
 <div class="stack">${current?panel(display(current.key)+' · 证据记录',`<div class="pad stack"><div class="line">${lineFile(current.file,current.line,'原文第 '+current.line+' 行')}${evidenceBadge(current.state)}</div>
 ${current.alerts.map(a=>hint(ver(a.rev)+'　'+a.reason,'warn')).join('')}
 ${basis?`<div class="evidence-quote"><b>${ver(basis.rev)}　${E(basis.author)}</b><p>${E(basis.note)}</p><small>${daytime(basis.stamp,true)}　${code(basis.seal,12)}</small></div>
 ${button('review','查阅冻结的审查申请','review','wide',data('id',basis.review))}`:hint('尚无此字段的独立合稿复验。导入和自动检查均不代表人工审查通过。')}
 ${current.rules.length?ruleList(current.rules):''}
 ${direct.length?'<div><b>字段变化 · '+current.changes+' 次</b>'+direct.map(changes).join('')+'</div>':''}
 ${button('trace','核查影响范围','graph','wide',data('key',current.key))}</div>`):''}
 ${panel('本次核对范围',`<div class="box-list">${row('读取版本',fmt(S.record.ancestors))}${row('当前模型摘要',code(S.record.modelDigest,14))}${row('来源文件',fmt(r.summary.files))}</div>`)}
 </div></div>`
}


