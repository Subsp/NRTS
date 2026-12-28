'use strict';
// This view only follows server-verified issue identifiers and exact local record scopes.
const nativeIssues={
 'native.pad_net_unresolved':'焊盘归网待查','native.parent_unresolved':'父级归属待查',
 'native.pad_assignment_ambiguous':'焊盘分配歧义','native.pad_owner_unresolved':'焊盘归属待查',
 'native.net_ambiguous':'网络定义歧义','native.parent_ambiguous':'父级归属歧义'
};
function issueError(e){
 const code=e.message.split(' ')[0];
 return (({
  'issue.ambiguous':'记录无法唯一确定','issue.missing':'重读未找到原问题',
  'issue.label':'原始标注不唯一，需逐项检查','issue.group_size':'不能按整组引用该范围',
  'issue.snapshot':'解析结果与原有快照不一致','issue.no_line':'缺少可复查的原始行号',
  'issue.stale':'引用与当前证据不一致','issue.unlisted':'清单未授权该资料',
  'source.stale':'文件已变化，请核对快照','library.unavailable':'授权副本不可用',
  'investigation.stale':'工程修订已变更','source.block_integrity':'保存的来源记录校验失败'
 })[code]||'核验未通过')+'　'+code
}
function issueButton(label,fn,cls='choice'){
 const b=dom('button',label,cls);b.onclick=fn;return b
}
function issuePanel(){
 clearTimeout(pollDesk);deskVersion++;tab='issues';
 document.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-selected',String(tab===b.dataset.tab)));
 const el=$('detail'),panel=dom('section',null,'issuePanel');
 el.replaceChildren(panel);el.scrollTop=0;
 return panel
}
async function issueList(doc,offset=0,query=''){
 const base=state.revision,panel=issuePanel(),msg=dom('p','正在复查授权副本…');
 panel.append(issueButton('← 全部待查',()=>renderSide()),dom('h2',doc+' · 原行核对'),msg);
 try{
  const r=await api('issue_page',{doc,base,offset});
  if(!panel.isConnected||state.revision!==base||r.revision!==base)return;
  const input=dom('input'),list=dom('div',null,'issueRows'),nav=dom('div',null,'issueNav');
  input.type='search';input.placeholder='筛选当前页的器件、端子或行号';input.setAttribute('aria-label','筛选待查原行');
  input.value=query;
  const rows=r.results.sort((a,b)=>(a.line??Infinity)-(b.line??Infinity));
  function draw(){
   const q=input.value.trim().toLowerCase();
   const visible=rows.filter(x=>[x.id,x.path,x.title,x.error].some(f=>f&&f.toLowerCase().includes(q)));
   msg.textContent='共 '+r.total+' 项 · 本页 '+(offset+1)+'–'+(offset+rows.length)+' · 匹配 '+visible.length;
   list.replaceChildren();
   for(const x of visible){
    const b=issueButton('',()=>showIssue(x.id,x.issue,()=>issueList(doc,offset,input.value)));
    b.dataset.issue=x.id;
    if(x.error){b.disabled=true;b.textContent=x.id+' · '+issueError(Error(x.error))}
    else{
     const label=[x.designator,x.terminal?'端子 '+x.terminal:''].filter(Boolean).join('　');
     b.append(dom('strong',label||nativeIssues[x.code]||x.code),dom('small',
      (label?nativeIssues[x.code]+' · ':'')+'原件第 '+x.line+' 行'))
    }
    list.append(b)
   }
  }
  if(offset)nav.append(issueButton('上一页',()=>issueList(doc,offset-40)));
  if(r.next!==null)nav.append(issueButton('下一页',()=>issueList(doc,r.next)));
  input.oninput=draw;panel.append(input,nav,list);draw()
 }catch(e){if(panel.isConnected)msg.textContent=issueError(e)}
}

async function compareIssues(doc,offset=0,query='',focus=null,back=null,expected=null){
 const base=state.revision,panel=issuePanel(),msg=dom('p','按快照和版图核对标注…');
 panel.append(issueButton('← 返回待查',back||(()=>renderSide())),dom('h2',doc+' · 网络标注对照'),msg);
 try{
  const r=await api('issue_groups',{base,doc,offset,focus});
  if(!panel.isConnected||r.revision!==base||state.revision!==base)return;
  if(expected&&r.groups[0]?.target?.issue.group!==expected)throw Error('issue.stale');
  const input=dom('input'),list=dom('div',null,'issueRows'),nav=dom('div',null,'issueNav');
  const restore=()=>compareIssues(doc,offset,input.value,focus,back,expected);
  input.type='search';input.placeholder='筛选本页标注、器件或行号';input.setAttribute('aria-label','筛选网络标注');
  input.value=query;
  const note=dom('p','同一版图内按原文精确分组。标注相同不能证明电气连接。');
  function draw(){
   const q=input.value.toLowerCase();
   const rows=r.groups.filter(g=>[g.label,g.title,...g.rows.map(row=>row.path)].some(f=>f?.toLowerCase().includes(q)));
   if(!focus)msg.textContent=r.issues+' 项焊盘待查 · '+r.total+' 组 · 本页匹配 '+rows.length;
   else msg.textContent='本组 '+r.groups[0].total+' 项 · 从第 '+(offset+1)+' 项开始';
   list.replaceChildren();
   for(const g of rows){
    const b=issueButton('',()=>view(g));
    b.dataset.group=g.token;
    b.append(dom('strong',g.label,'netLabel'),
     dom('small',g.total+' 项 · '+(g.definition==='ambiguous'?'网络定义有歧义':'缺少有效网络定义')),
     dom('small',g.rows.map(row=>row.designator||'器件待查').join('、')+(g.rows.length<g.total?' …':'')));
    list.append(b)
   }
  }
  async function view(g){
   const body=issuePanel(),controls=dom('div',null,'issueNav'),status=dom('p');
   body.append(issueButton('← 返回对照清单',focus?(back||(()=>renderSide())):restore),
    dom('h2',g.label,'netLabel'),dom('small',g.title+' · '+g.nativeKey[1]),
    dom('p',(g.definition==='ambiguous'?'网络定义有歧义':'未找到有效网络定义')+' · '+g.total+' 项待查，未建立连接。'));
   if(g.target)controls.append(issueButton('调查整组',()=>{
    const place=issuePanel();
    place.append(issueButton('← 回到对照组',()=>compareIssues(doc,0,'',g.token,back||restore,g.target.issue.group)));
    drawDesk(place,g.target);place.querySelector('textarea').focus()
   },'primary'));
   const compare=issueButton('在版图中对照',async()=>{
    compare.disabled=true;
    try{
     const checked=await api('issue_groups',{base,doc,offset:focus?offset:0,focus:g.token});
     if(!body.isConnected||base!==state.revision)return;
     const fresh=checked.groups[0];
     if(checked.revision!==base||fresh.member!==g.member||JSON.stringify(fresh.rows)!==JSON.stringify(g.rows))
      throw Error('issue.stale');
     await boardController.open(null,{doc,sha:checked.sha,member:g.member,comparison:fresh})
    }catch(e){status.className='danger';status.textContent=issueError(e)}
    finally{compare.disabled=false}
   });
   controls.append(compare);body.append(controls,status);
   if(g.total>8)body.append(dom('p','超过一次可引用的 8 项。按页展示并逐项核查，不提交不完整的组答复。'));
   const start=focus?offset:0;
   if(start||g.rows.length<g.total){
    const pages=dom('div',null,'issueNav');
    if(start)pages.append(issueButton('上组原行',()=>compareIssues(doc,start-8,'',g.token,back||restore)));
    pages.append(dom('small',(start+1)+'–'+(start+g.rows.length)+' / '+g.total));
    if(start+g.rows.length<g.total)pages.append(issueButton('下组原行',()=>compareIssues(doc,start+8,'',g.token,back||restore)));
    body.append(pages)
   }
   const members=dom('div',null,'issueRows');
   for(const row of g.rows){
    const b=issueButton('',()=>showIssue(row.id,row.issue,()=>compareIssues(doc,start,'',g.token,back||restore)));
    b.dataset.issue=row.id;
    b.append(dom('strong',(row.designator||'器件待查')+' · 端子 '+(row.terminal||'未标注')),
     dom('small','原件第 '+row.line+' 行 · 核对原行'));
    members.append(b)
   }
   body.append(members)
  }
  if(focus){await view(r.groups[0]);return}
  if(offset)nav.append(issueButton('上一页',()=>compareIssues(doc,offset-20)));
  if(r.next!==null)nav.append(issueButton('下一页',()=>compareIssues(doc,r.next)));
  input.oninput=draw;panel.append(note,input,nav,list);draw()
 }catch(e){if(panel.isConnected){msg.className='danger';msg.textContent=issueError(e)}}
}

async function showIssue(id,issue,back=()=>renderSide()){
 const base=state.revision,panel=issuePanel(),msg=dom('p','正在核对原行和来源散列…');
 panel.append(issueButton('← 返回待查',back),msg);
 try{
  const r=await api('issue_record',{base,id,issue});
  if(!panel.isConnected||state.revision!==base||r.revision!==base)return;
  const t=r.target,c=r.context,d=t.issue,actions=dom('div',null,'issueNav');
  msg.textContent='修订 '+base+' · 已定位原行 · 问题仍待查';
  panel.append(dom('h2',t.path),dom('p',c.title||d.doc),actions);
  if(state.conversation)actions.append(issueButton('调查此问题',()=>{
   const place=issuePanel();
   place.append(issueButton('← 回到问题原行',()=>showIssue(id,d,back)));
   drawDesk(place,t);place.querySelector('textarea').focus()
  },'primary'));
  if(c.nativeKind==='PCB')actions.append(issueButton(c.component?'在版图中定位器件':'查看所属版图',async()=>{
   try{
    const fresh=await api('issue_record',{base,id,issue:d});
    if(!panel.isConnected||fresh.revision!==state.revision)return;
    const design={doc:d.doc,sha:d.sha,member:d.member};
    await boardController.open(c.component?{design,id:c.component}:null,design)
   }catch(e){msg.textContent=issueError(e)}
  }));
  for(const row of r.records){
   const box=dom('section',null,'issueLine'),raw=dom('details');
   box.append(dom('strong','原件第 '+row.line+' 行'),dom('small',row.archive));
   const net=row.fields.padNet??row.fields.netName;
   if(net)box.append(dom('p','原行网络标注　'+net+' · 归属尚未确认'));
   raw.append(dom('summary','展开原行'+(row.truncated?'前 1200 字符':'')),dom('pre',row.excerpt),
    dom('small','原行散列　'+row.sha256));box.append(raw);panel.append(box)
  }
  const details=dom('details');details.append(dom('summary','来源与问题标识'),
   dom('p','问题　'+id),dom('p','文件散列　'+d.sha),dom('p','成员　'+d.member),
   dom('p','内部键　'+JSON.stringify(c.recordKey)),dom('p','解析记录　'+r.parserIssue));
  panel.append(details,dom('p','本次调查不会更改归网、归属或版本状态。'))
 }catch(e){if(panel.isConnected){msg.className='danger';msg.textContent=issueError(e)}}
}
