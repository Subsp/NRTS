'use strict';
// Explicit local host reviews only. The investigator never sees this page's one-use ticket.
function versionPanel({s,api,body,dialog,close,button,valid,back,setWriting,reload,switchTo}){
 const base=s.revision,client=randomKey(),actions=dom('div',null,'versionActions');
 const name=s.library.projects.find(p=>p.key===s.library.active).name;
 const notice=dom('p','','shelfStatus'),result=dom('section',null,'versionResult');
 const history=dom('section'),picker=dom('select'),audit=button('复核并预览恢复',()=>run('restore',{commit:picker.value}));
 const review=button('审阅当前修订',()=>run('review'),'primary');
 let busy=false;
 const messages={
  'variant.name':'请填写 1 至 52 个字的方案名，不包含路径符号。',
  'library.duplicate':'该方案名已使用，请换一个名称。',
  'variant.point':'请选择本工程或同一起点的有效方案修订。',
  'variant.family':'只能在主工程中合并其独立方案。',
  'variant.protected':'来源、保护范围或依据有变，需先核对资料。',
  'variant.unpublished':'待合并方案的最新修订尚未固化，请先在该方案中固化。',
  'variant.untracked':'无法重放部分操作，请分开核对文件和参数差异。',
  'variant.add_collision':'两边都新增了同名声明。需核对身份，不能自动认作同一对象。',
  'variant.structural':'包含删除、改名或移动，需先单独核对对象身份。',
  'variant.disabled':'需要从有编辑授权的主工程创建方案。',
  'variant.limit':'方案数或改动数达到本机限制。请核对本次范围。',
  'revision.unknown':'没有这一修订，请核对修订号。',
  'release.unresolved':'当前修订仍有来源问题，未固化。请先查看待查项。',
  'release.unlisted':'已引用的资料不在本机授权清单内，无法核验原文件。',
  'source.stale':'已引用的资料与原快照不一致。请核对文件版本。',
  'library.unavailable':'授权的本地副本不可用，请检查资料。',
  'library.expired':'凭据已失效，请重新审阅。',
  'release.stale':'修订或本地版本已变化，请重新审阅。',
  'release.review_required':'版本基线已改变，未写入。请重新审阅。',
  'release.no_changes':'模型、证据及保护范围与最新版本一致。',
  'release.not_applicable':'有规则在当前条件下不适用，不能固化。',
  'constraint.violated':'模型违反约束，不能固化。',
  'constraint.undecided':'仍有无法判定的约束，不能固化。',
  'native.draft_only':'尚无可固化的原生模型。请先建立草稿。',
  'release.reopen':'未能完整重建模型，未开放副本。'
 };
 const verification=r=>r.verification==='unruled'?'未声明可执行规则':'已执行模型规则';
 const text=(tag,value)=>result.append(dom(tag,value));
 function policy(r){
  text('p',verification(r)+' · '+r.citationCount+' 条引用 · 已核对本地记录，不证明实物适用性。');
  text('small','模型散列　'+r.modelHash);
  text('small','锁定文件　'+(r.locked.join('、')||'无')+'　/　受保护流　'+(Object.keys(r.pinned).join('、')||'无'));
  if(Object.keys(r.pinned).length)details('查看受保护流端点',JSON.stringify(r.pinned,null,2))
 }
 function details(label,value){
  const d=dom('details',null,'sourceRecord');
  d.append(dom('summary',label),dom('pre',value));result.append(d)
 }
 function delta(graph){
  const links=graph.filter(r=>r.before?.kind==='connection'||r.after?.kind==='connection');
  const area=dom('div',null,'versionGraph'),rows=dom('div'),nav=dom('div',null,'versionActions');
  const search=dom('input');
  search.type='search';search.placeholder='筛选元素名称或端点路径';search.maxLength=200;
  search.setAttribute('aria-label','筛选版本差异');search.oninput=()=>draw(0);
  let lines=links.length>0;
  function draw(offset){
   const q=search.value.trim().toLowerCase(),scope=lines?links:graph;
   const list=q?scope.filter(r=>[r.before,r.after].some(e=>e&&[e.path,e.left,e.right].some(
    field=>field&&field.toLowerCase().includes(q)))):scope;
   rows.replaceChildren();nav.replaceChildren();
   if(links.length&&links.length<graph.length)
    nav.append(button(lines?'所有元素':'仅看连接',()=>{lines=!lines;draw(0)}));
   if(!list.length){rows.append(dom('p','没有匹配的差异。筛选只影响显示。'));return}
   if(offset)nav.append(button('上组',()=>draw(offset-6)));
   nav.append(dom('small',(offset+1)+'–'+Math.min(offset+6,list.length)+' / '+list.length));
   if(offset+6<list.length)nav.append(button('下组',()=>draw(offset+6)));
   for(const r of list.slice(offset,offset+6)){
    for(const [tag,e] of [[r.after?'变更前':'移除',r.before],[r.before?'变更后':'新增',r.after]]){
     if(!e)continue;
     const card=dom('div',null,'versionCard');
     card.append(dom('small',tag+'　'+e.path));
     if(e.kind==='connection'){
      const pair=dom('div',null,'versionPair');
      pair.append(dom('span',e.left),dom('i'),dom('span',e.right));card.append(pair)
     }
     rows.append(card)
    }
   }
  }
  if(graph.length>6)area.append(search);
  area.append(nav,rows);result.append(area);draw(0)
 }
 function confirmation(label,action,r){
  const row=dom('div',null,'versionActions');
  row.append(button('放弃本次审阅',()=>run('history')),button(label,()=>run(action,{ticket:r.ticket}),'primary'));
  result.append(row)
 }
 function showReview(r){
  text('h3',r.head?'相对 '+r.head.slice(0,12)+' · 修订 '+base:'首个本机版本 · 修订 '+base);
  text('p',r.fileCount+' 份模型文件 · '+r.files.length+' 份内容变化 · '+r.graph.length+' 个元素变化');
  text('p',r.sourceCount+' 份被引资料 · 引用增加 '+r.citationsAdded+'，移除 '+r.citationsRemoved+
   (r.policyChanged?' · 保护或投影设置有变化':''));
  policy(r);
  const memberships=s.elements.filter(e=>e.layoutRole==='padOnNet').length;
  if(memberships)text('p','当前模型含 '+memberships+' 条焊盘归网。归网只表示板内网络成员关系，不能确认跨板配接。');
  if(!r.changed)return;
  if(r.graph.length)delta(r.graph);
  for(const file of r.files){
   const label=!file.previous?'新增':!file.current?'删除':'修改';
   details(label+'　'+file.file+' · 展开原生差异',r.diff[file.file])
  }
  if(r.affected.length)details('受影响文件 · '+r.affected.length,r.affected.join('\n'));
  text('p','将当前修订的全部模型和清单保存到本机版本库。不会合并、上传或包含原件及对话。');
  confirmation('确认固化到本机','publish',r)
 }
 function showAudit(r){
  text('h3','复核通过 · 原修订 '+r.revision+' · '+r.elements+' 个元素');
  text('small',r.commit);policy(r);details('将恢复 '+r.files.length+' 份文件',r.files.join('\n'));
  text('p','将在独立目录重建只读模型，保留文件锁和受保护流。不会覆盖当前工程。原始资料、证据定位和会话仍在原工程。');
  confirmation('确认恢复为独立副本','recover',r)
 }
 function renderHistory(r){
  picker.replaceChildren();
  for(const e of r.entries)picker.add(new Option('修订 '+(e.revision??'待核')+' · '+e.commit.slice(0,12),e.commit));
  history.hidden=!r.entries.length;
  if(!r.entries.length)notice.textContent='尚未固化本机版本。'
 }
 function lock(write){
  setWriting(write);close.disabled=write;
  for(const el of body.querySelectorAll('button,select,input'))el.disabled=busy
 }
 async function run(action,params={}){
  if(busy||!valid())return;
  const write=['publish','recover','fork','merge'].includes(action);
  busy=true;lock(write);result.replaceChildren();notice.className='shelfStatus';
  notice.textContent=write?'正在重新核验并写入本机…':action==='history'?'正在读取本机记录…':'正在编译并复查引用…';
  const request=(op,args)=>api('library_versions',{action:op,client,base,...args});
  let saved;
  try{
   const r=await request(action,params);
   if(!valid())return;
   notice.textContent='';
   if(action==='history'){renderHistory(r);return}
   if(action==='review'){notice.textContent=r.changed?'尚未固化，请核对以下差异。':messages['release.no_changes'];showReview(r)}
   if(action==='restore')showAudit(r);
   showAlternatives(action,r,params);
   if(write){
    saved=r;
    if(action==='fork'){
     await reload();
     notice.textContent='已创建独立方案 · '+r.name;
     text('p','起点已固化，证据引用 '+r.citations+' 处，主工程内容保持不变。');
     result.append(button('打开新方案',()=>switchTo(r.project),'primary'))
    }else if(action==='merge'){
     await reload();
     notice.textContent='已合并到修订 '+r.revision+' · 尚未固化';
     text('p','请重新核对草稿，也可以从活动栏撤销本次合并。');
     result.append(button('返回本工程',()=>dialog.close()))
    }else if(action==='publish'){
     renderHistory(await request('history'));
     notice.textContent='已固化到本机 · 修订 '+r.revision;
     text('small','完整提交标识　'+r.commit);
     text('small','模型散列　'+r.modelHash)
    }else{
     await reload();
     notice.textContent='已重建并复验 '+r.elements+' 个元素 · 原工程不变';
     text('p','工作台目录下的 '+r.folder+'。模型文本与版本清单保存在其中的 model 目录。');
     text('small','本次服务可切换到副本。重启后保留目录，工程清单不自动增加。');
     result.append(button('打开恢复工程',()=>switchTo(r.project),'primary'))
    }
   }
  }catch(e){
   if(!valid())return;
   const code=e.message.split(' ')[0];
   notice.className='danger';notice.textContent=saved?'写入已完成，请刷新后核对 '+(saved.folder||saved.commit):
     (messages[code]||'操作未完成。请重新打开本机版本核对状态。')+'　'+code;
   if(code==='release.unresolved'){
    const groups=new Map();
    for(const x of s.issues){
     const kind=({'native.pad_net_unresolved':'焊盘归网待查','native.parent_unresolved':'父级归属待查'})[x.kind]||x.kind;
     const label=x.source+' · '+kind;groups.set(label,(groups.get(label)||0)+1)
    }
    for(const [label,n] of groups)text('p',label+'　'+n+' 项');
    const sources=s.boardSources.filter(d=>s.issues.some(x=>x.source===d.doc));
    if(sources.length){
     text('p','按来源资料查看版图。未确定的归属和网络不会自动补全。');
     const actions=dom('div',null,'versionActions');
     for(const source of sources)actions.append(button('查看来源版图 · '+source.doc,()=>{
      dialog.close();boardController.open(null,source).catch(showError)
     }));
     result.append(actions)
    }
    result.append(button('查看待查项',()=>{dialog.close();document.querySelector('[data-tab=issues]').click()}))
   }
  }finally{busy=false;if(valid())lock(false)}
 }
 picker.setAttribute('aria-label','本机历史版本');
 picker.onchange=()=>{result.replaceChildren();notice.textContent='请复核选中的版本。'};
 notice.setAttribute('role','status');history.hidden=true;
 const selectRow=dom('div',null,'shelfRow');selectRow.append(picker,audit);
 history.append(dom('h3','恢复历史模型 · 最近 50 版'),selectRow);
 actions.append(button('返回工程与资料',back),review);
 const showAlternatives=designOptions({s,run,result,button,delta,confirmation,text,details,history,picker,actions});
 body.replaceChildren(dom('h2','本机版本　/　'+name),actions,history,notice,result);
 dialog.scrollTop=0;run('history')
}
