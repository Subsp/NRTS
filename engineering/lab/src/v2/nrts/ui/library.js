'use strict';
// A new page owns a fixed project. Switching never changes the destination of an in-flight request.
function initLibrary(snapshot,api,$,dom,reload,switchTo){
 const dialog=$('shelf'),body=$('shelfBody'),close=$('closeShelf');
 let epoch=0,writing=false;
 const notes={
  'library.unchanged':'与已附加快照一致，无需换版。',
  'layout.no_matches':'表中没有足够的原生键可核对器件。请勿按相似位号合并。',
  'project.exists':'已建立系统草稿，不会覆盖当前模型。',
  'project.missing':'工程对象或关系文件尚未附加，或目录中出现了新文件。请先复核目录。',
  'project.incomplete':'缺少根对象，或先前的对象文件已经移动。请先复核目录。',
  'project.identity':'对象标识重复或缺失，不能按名称推断身份。',
  'project.end':'关系端点、对象或维度不匹配，模型未写入。',
  'folder.busy':'已有两个目录任务正在处理，请等待或取消一个任务。',
  'folder.cancelled':'已取消目录读取。没有保存修订。',
  'folder.limit':'目录超过 4096 项。请按独立资料集合拆分后重试，本次没有导入。',
  'folder.replaced':'授权目录已更换。请重新打开工程并确认目录。',
  'folder.disabled':'未对当前草稿授权资料目录。',
  'library.expired':'预览已过期或已使用，请重新预览。',
  'library.duplicate_source':'相同内容已作为其他资料附加。',
  'library.exists':'此资料标识已使用，不覆盖原有快照。',
  'library.read_only':'当前工程仅供查看。',
  'library.unavailable':'清单中的资料或工程已不可用。',
  'library.parse':'资料无法解析，请检查文件格式和内容是否完整。',
  'library.io':'本机资料无法读取，请检查文件是否可用。',
  'schedule.extension_mismatch':'手工增补引用的设备身份已改变，拒绝自动迁移。',
  'schedule.extension_target':'手工增补的目标已经改变，原草稿保留。',
  'schedule.empty':'当前范围内没有已核实的设备，不能建立拓扑。',
  'schedule.edited':'生成的声明已改变，拒绝覆盖。请先复核来源与工作区。',
  'schedule.protected':'请通过设备清单与接线表复核生成的声明。',
  'source.stale':'文件与预览或已附加的快照不同，已停止写入。',
  'source.size':'文件超过允许大小。',
  'source.too_large':'提取结果超过工作区容量。',
  'edit.conflict':'工程已更新，请刷新后重新预览。',
  'native.separate_workspace':'此工程已有旧版模型，请选择独立的原生草稿工程。',
  'layout.exists':'此版图已建模，不会重复生成。',
  'layout.parent':'版图缺少唯一且已核验的父板。仍可使用版图全景查看原始资料。',
  'layout.size':'器件、焊盘和网络合计须在 1 至 2500 个之间。可继续查看来源图。',
  'layout.incomplete':'有器件或焊盘缺少可核验归属。可继续查看来源图。',
  'layout.conflict':'同一记录存在竞争归属，请先复核原始资料。'
 };
 function button(text,fn,style){
  const b=dom('button',text,style);b.onclick=fn;return b
 }
 function readSource(doc){
  const view=++epoch,base=snapshot().revision;
  const q=dom('input'),result=dom('div'),count=dom('p'),address=dom('small');
  q.type='search';q.maxLength=200;q.placeholder='检索已附加快照';q.setAttribute('aria-label','检索原文');
  const row=dom('div',null,'shelfRow'),nav=dom('div',null,'row');
  let request=0;
  async function fetchPage(offset=0){
   const n=++request;
   const valid=()=>view===epoch&&dialog.open&&n===request&&snapshot().revision===base;
   count.textContent='正在检索…';address.textContent='';result.replaceChildren();nav.replaceChildren();
   try{
    const r=await api('library_search',{doc,base,query:q.value,offset});
    if(!valid())return;
    address.textContent='资料散列　'+r.sha256;
    count.textContent=r.total?'共 '+r.total+' 条 · 显示 '+(offset+1)+' 至 '+(offset+r.results.length):'没有命中记录';
    for(const entry of r.results){
     const locator=entry.locator||{},parts=[];
     if(locator.member)parts.push(locator.member);
     if(locator.page)parts.push('第 '+locator.page+' 页');
     if(locator.sheet)parts.push(locator.sheet);
     if(locator.paragraph)parts.push('第 '+locator.paragraph+' 段');
     if(locator.hidden)parts.push('隐藏页');
     if(locator.line||locator.row)parts.push('第 '+(locator.line||locator.row)+' 行');
     const block=dom('article',null,'sourceRecord');
     block.append(dom('small',parts.join(' · ')||'记录索引 '+entry.index),dom('pre',entry.text));
     if(entry.truncated)block.append(dom('small','此记录仅显示前 2400 个字符。'));
     const detail=dom('details');detail.append(dom('summary','完整定位'),dom('pre',JSON.stringify(locator,null,2)));
     block.append(detail);result.append(block)
    }
    if(offset)nav.append(button('上一页',()=>fetchPage(Math.max(0,offset-8))));
    if(offset+r.results.length<r.total)nav.append(button('下一页',()=>fetchPage(offset+8)));
    dialog.scrollTop=0
   }catch(e){if(valid())count.textContent='无法读取来源 · '+e.message}
  }
  q.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)fetchPage()};
  q.oninput=()=>{request++;nav.replaceChildren();count.textContent='按回车检索';result.replaceChildren()};
  row.append(q,button('检索',()=>fetchPage(),'primary'));
  body.replaceChildren(dom('h2',doc+'　/　修订 '+base),address,row,count,nav,result);
  dialog.showModal();q.focus();fetchPage()
 }
 function show(message='',preferred=null,request=null){
  const view=++epoch,s=snapshot(),lib=s.library,base=s.revision;
  const current=lib.projects.find(p=>p.key===lib.active);
  const valid=()=>view===epoch&&dialog.open;
  const name=dom('h2',current.name);
  const projects=dom('select'),open=button('切换工程',()=>switchTo(projects.value));
  projects.setAttribute('aria-label','选择工程');
  for(const p of lib.projects)projects.add(new Option(p.name+' · '+(p.draft?'隔离草稿':'只读'),p.key));
  projects.value=lib.active;open.disabled=true;
  const picker=dom('div',null,'shelfRow');picker.append(projects,open);
  const meta=dom('p','修订 '+base+'　/　'+s.elements.length+' 个模型元素　/　'+s.sources.length+' 份资料');
  const content=dom('section'),feedback=dom('p',message,'shelfStatus');
  feedback.setAttribute('role','status');
  body.replaceChildren(name,picker,meta,content,feedback);
  projects.onchange=()=>{
   open.disabled=projects.value===lib.active;
   content.hidden=!open.disabled;
   feedback.textContent=open.disabled?message:'只切换本窗口。未发送的问题和未确认的预览将关闭。'
  };
  if(lib.versions)content.append(button('本机版本',()=>{
   const n=++epoch;
   versionPanel({s,api,body,dialog,close,button,valid:()=>n===epoch&&dialog.open,
    back:()=>show(),setWriting:v=>{writing=v},reload,switchTo})
  }));
  if(lib.recovered){
   content.append(dom('p','恢复模型 · 只读。原始资料及证据定位请回原工程查看。'),dom('small',lib.recovered));
   return
  }
  if(!lib.draft){
   content.append(dom('p','当前工程仅供查看。可切换至隔离草稿工程以附加资料或生成版图草稿。'));
   return
  }
  const panel=dom('section',null,'shelfReview');
  let syncButtons=()=>{};
  const lock=busy=>{
   for(const c of body.querySelectorAll('button,select'))c.disabled=busy;
   if(!busy){open.disabled=projects.value===lib.active;syncButtons()}
  };
  function failed(e){
   if(!valid())return;
   const code=e.message.split(' ')[0];
   panel.replaceChildren();
   feedback.textContent=(notes[code]||'操作未完成，请核对资料并刷新确认工程状态。')+'　'+e.message;
   feedback.className='danger';lock(false)
  }
  function clear(){
   panel.replaceChildren();feedback.className='shelfStatus';feedback.textContent=''
  }
  async function preview(job,caption){
   clear();lock(true);
   feedback.textContent='正在核对资料和修订，尚未写入…';
   try{
    const r=await api('library_preview',{base,...job});
    if(!valid())return;
    if(snapshot().revision!==base||r.revision!==base)throw Error('edit.conflict');
    const attach=job.kind==='attach',project=job.kind==='project';
    const refresh=job.kind==='refresh',pair=job.kind==='reconcile';
    feedback.textContent='预览通过 · 确认前不会写入。';
    const assembly=job.kind==='assembly';
    if(assembly){
     assemblyPreview(r,panel,label);
     if(!r.eligible){
      feedback.textContent='暂时无法保存。';panel.append(button('返回资料',()=>show()));panel.scrollIntoView({block:'nearest'});return
     }
     if(r.partial)feedback.textContent='部分可用 · 待查记录将保留，不会写入推测关系。'
    }else if(refresh){
     panel.append(dom('strong',caption),
      dom('p',r.records+' 条新记录 · '+r.invalidated+' 处旧依据将失效，原模型和历史仍保留。'),
      dom('small','原散列　'+r.previous),dom('p','新散列　'+r.sha));
     drawImpact(panel,r.impact,job.doc)
    }else if(pair){
     const op=r.operating,v=r.verification;
     panel.append(dom('strong',caption),dom('p',op.eligible?'工况校验通过，实物适用性未知。':'待查 · 本次禁止写入。','note'));
     if(v)panel.append(dom('p','满足 '+v.satisfied+' · 违反 '+v.violated+' · 未知 '+v.undecided,v.violated?'danger':'note'));
     if(op.blocked)panel.append(dom('p',op.blocked,'danger'));
     if(op.followUp)for(const x of op.followUp.reads)panel.append(dom('p','补读 · '+label(x.source)+' · '+JSON.stringify(x.locator)),dom('blockquote',x.excerpt));
     if(op.cases)panel.append(dom('p',op.cases.length+' 项工况 · '+op.changedCount+' 项变化 · 可复核 '+op.replaceCount+' 项失效依据'));
     for(const [name,status] of Object.entries(op.results||{}))panel.append(dom('p',name+' · '+status));
     const detail=dom('details');detail.append(dom('summary','条件、差异与依据'),dom('pre',JSON.stringify(op,null,2)),dom('pre',r.diff||''));panel.append(detail);
     if(!op.eligible){
      feedback.textContent='工况有冲突或资料不足，未保存。';
      panel.append(button('返回资料',()=>show()));panel.scrollIntoView({block:'nearest'});return
     }
    }else panel.append(dom('strong',caption),dom('p',project?
     r.objects+' 个对象 · '+r.ports+' 个端口 · '+r.connections+' 条正式关系。保留 '+r.skippedSketches+' 项示意记录作为资料。只还原设计结构，实物适用性未知。':attach?
     r.records+' 条来源记录 · 工程现有及新增问题共 '+r.issues+' 项。仅附加快照，不自动生成模型。':
     r.components+' 个器件 · '+r.pads+' 个焊盘 · '+r.nets+' 个网络 · '+r.connections+' 条归网 · '+r.padsWithoutNet+' 个未归网焊盘。仅生成板内设计草稿，不确认装配。'),
     dom('small',(project?'预览散列　':'资料散列　')+r.sha));
    if(r.schedule){
     const q=r.schedule;
     panel.append(dom('p','物料表 · 已核对 '+q.typed+' 个器件 · 未匹配 '+q.untyped+' 个。'+(q.partial?'部分匹配，未补猜。':'')));
     const reasons=dom('details');reasons.append(dom('summary','匹配原因与原行'),dom('pre',JSON.stringify(q,null,2)));panel.append(reasons)
    }
    if(r.fileHash)panel.append(dom('small','草稿散列　'+r.fileHash));
    const actions=dom('div',null,'row');
    actions.append(button('放弃预览',()=>show('',job.doc)),button(assembly?'确认建立整机草稿':refresh?'确认换版':pair?'确认保存核验结果':project?'确认建立系统草稿':attach?'确认附加快照':'确认保存草稿',async()=>{
     if(writing||!valid())return;
     writing=true;close.disabled=true;lock(true);feedback.textContent='正在重新校验…';
     let saved;
     try{
      saved=await api('library_confirm',{ticket:r.ticket});
      if(assembly&&!saved.saved&&saved.revision===base){writing=false;close.disabled=false;show('核对一致 · 没有创建重复修订');return}
      if(!saved.saved||saved.revision!==base+1)throw Error('edit.conflict');
      await reload();
      if(assembly&&valid()){
       show('已复核整机草稿 · 修订 '+saved.revision);
       const launch=button('打开整机拓扑',()=>{dialog.close();overview.open()},'primary');
       body.querySelector('.shelfStatus').after(launch);return
      }
      if(valid())show((refresh?'已更新资料快照':pair?'已保存工况核验':project?'已建立系统草稿':attach?'已附加快照':'已保存版图草稿')+' · 修订 '+saved.revision,job.doc)
     }catch(e){
      if(saved?.saved)show('已保存修订 '+saved.revision+'，请刷新工作台。');
      else failed(e)
     }finally{writing=false;close.disabled=false}
    },'primary'));
    panel.append(actions);panel.scrollIntoView({block:'nearest'})
   }catch(e){failed(e)}
  }
  if(lib.inbox){
   const describe={ready:'可导入',unchanged:'未变化',duplicate:'内容重复',linked:'链接已跳过',changed:'待换版',
    unreadable:'无法读取',unsupported:'格式未支持',rejected:'未通过解析',depth:'超过目录深度',
    excluded:'版本目录已排除',missing:'原路径未找到'};
   async function discover(){
    clear();lock(true);feedback.textContent='正在读取授权目录并核对内容…';
    try{
     const scan=randomKey();
     let done=false,stopping=false,timer;
     const stop=button('取消扫描',async()=>{
      stopping=true;stop.disabled=true;
      feedback.textContent='正在结束当前文件的读取…';
      try{await api('library_cancel',{scan})}catch(e){if(!done){stopping=false;stop.disabled=false}}
     });
     panel.append(stop);
     const poll=async()=>{
      if(done)return;
      if(!valid()){stop.click();return}
      try{
       const p=await api('library_progress',{scan});
       if(!done&&valid()&&!stopping)feedback.textContent='已读 '+p.done+' / '+p.total+'　'+(p.path||'核验中…')
      }catch(e){/* The final request owns the outcome. */}
      if(!done)timer=setTimeout(poll,600)
     };
     timer=setTimeout(poll,400);
     let r;
     try{r=await api('library_preview',{kind:'directory',base,scan})}
     finally{done=true;clearTimeout(timer);stop.remove()}
     if(stopping)throw Error('folder.cancelled');
     if(!valid())return;
     if(r.revision!==base||snapshot().revision!==base)throw Error('edit.conflict');
     feedback.textContent='共 '+r.files.length+' 项 · '+r.attached+' 份可附加 · '+r.records+' 条记录';
     panel.append(dom('strong','预览 · '+lib.inbox),dom('p',(r.starter?'保存资料快照，同时创建空白的「自主设计」包供编辑。':'仅保存可导入的资料快照。')+'旧版本、未读图片和缺少依据的关系保留待查。'));
     const lookup=new Map([...lib.sources.map(x=>[x.doc,x.name]),...r.files.map(f=>[f.doc,f.path])]);
     for(const [status,n] of Object.entries(r.counts)){
      const block=dom('details');
      block.append(dom('summary',(describe[status]||status)+' · '+n));
      for(const f of r.files.filter(x=>x.status===status)){
       const row=dom('article',null,'sourceRecord');
       row.append(dom('strong',f.path));
       if(f.error)row.append(dom('p',f.error,'danger'));
       if(f.sameAs)row.append(dom('p','与 '+(lookup.get(f.sameAs)||f.sameAs)+' 内容相同，未合并对象身份。'));
       if(f.records!==undefined)row.append(dom('p',f.records+' 条记录 · '+f.issues+' 项待查'));
       if(f.sha)row.append(dom('small','内容散列　'+f.sha));
       block.append(row)
      }
      panel.append(block)
     }
     const actions=dom('div',null,'row');
     actions.append(button('放弃预览',()=>show()));
     if(r.attached)actions.append(button('确认批量附加',async()=>{
      if(!valid()||writing)return;
      writing=true;close.disabled=true;lock(true);feedback.textContent='正在复核目录、文件和修订…';
      let result;
      try{
       result=await api('library_confirm',{ticket:r.ticket});
       if(!result.saved||result.revision!==base+1)throw Error('edit.conflict');
       await reload();
       if(valid())show('已批量附加 '+result.attached+' 份资料 · 修订 '+result.revision)
      }catch(e){
       if(result?.saved)show('已保存修订 '+result.revision+'，请刷新工作台。');
       else failed(e)
      }finally{writing=false;close.disabled=false}
     },'primary'));
     panel.append(actions);panel.scrollIntoView({block:'nearest'})
    }catch(e){failed(e)}
   }
   content.append(dom('h3','资料目录 · '+lib.inbox),button('扫描并预览目录',discover,'primary'))
  }
  if(lib.inbox&&lib.sources.some(d=>d.name==='对象.json'&&s.sources.some(q=>q.id===d.doc))){
   if(s.elements.some(e=>e.origin==='project'))content.append(dom('p','已还原系统结构 · 旧工程的正式端口与板内焊盘分别保留。'));
   else content.append(button('预览系统草稿',()=>preview({kind:'project'},'由旧工程正式记录建立系统草稿')))
  }
  const known=lib.sources.filter(d=>s.sources.some(x=>x.id===d.doc));
  const label=id=>lib.sources.find(d=>d.doc===id)?.name||id;
  const files=known.map(d=>({...d,...s.sources.find(x=>x.id===d.doc)}));
  assembleActions({files,api,valid,base,button,preview,content,failed});
  const tables=files.filter(f=>['.csv','.xlsx'].includes(f.ext)&&!f.schedules?.length), manuals=files.filter(f=>['.md','.txt','.pdf'].includes(f.ext));
  function field(title,list){
   const el=dom('select');el.setAttribute('aria-label',title);
   for(const x of list)el.add(new Option(x.name,x.doc));
   if(preferred&&list.some(x=>x.doc===preferred))el.value=preferred;
   return el
  }
  function drawImpact(to,impact,doc){
   const box=dom('div');
   box.append(dom('p','直接影响 '+impact.direct+' 个对象 · 间接影响 '+impact.dependent+' 个对象。'));
   function fill(data){
    for(const r of data.rows)box.append(dom('p',r.via?'经 '+r.viaPath+' → '+r.path:'直接 · '+r.path));
    if(data.next!==null){
     const load=button('更多依赖',async()=>{
      load.disabled=true;
      try{const page=await api('dependency_page',{base,doc,offset:data.next});if(valid()){load.remove();fill(page)}}catch(e){failed(e)}
     });
     box.append(load)
    }
   }
   fill(impact);to.append(box)
  }
  if(files.length){
   const group=dom('details'),line=dom('div',null,'shelfRow'),file=field('选择待换版资料',files);
   line.append(file,button('预览换版',()=>preview({kind:'refresh',doc:file.value},'资料换版 · '+label(file.value))));
   group.append(dom('summary','资料换版与依赖'),line,button('查看失效依赖',async()=>{
    clear();
    try{
     const p=await api('dependency_page',{base,offset:0});
     if(valid()){drawImpact(panel,p,null);panel.scrollIntoView({block:'nearest'})}
    }catch(e){failed(e)}
   }));
   if(tables.length&&manuals.length){
    const manual=field('选择技术手册',manuals),table=field('选择工况表',tables);
    group.append(dom('h3','通过手册快照和工况核验'),manual,table,
     button('核验并预览',()=>preview({kind:'reconcile',doc:manual.value,schedule:table.value},label(manual.value)+' / '+label(table.value))))
   }
   content.append(group)
  }
  const unused=lib.sources.filter(d=>!s.sources.some(e=>e.id===d.doc));
  if(unused.length){
   const source=dom('select'),line=dom('div',null,'shelfRow');
   source.setAttribute('aria-label','选择待导入资料');
   for(const d of unused)source.add(new Option(d.name+' · '+d.doc,d.doc));
   if(unused.some(d=>d.doc===preferred))source.value=preferred;
   line.append(source,button('预览导入',()=>preview({kind:'attach',doc:source.value},source.selectedOptions[0].text)));
   content.append(dom('h3','附加资料'),line);
  }else content.append(dom('p','清单中没有待附加资料。'));
  const designs=(s.boardSources||[]).filter(b=>lib.sources.some(d=>d.doc===b.doc));
  if(designs.length){
   const file=dom('select'),member=dom('select'),line=dom('div',null,'shelfRow');
   file.setAttribute('aria-label','选择已附加设计');member.setAttribute('aria-label','选择版图成员');
   for(const b of designs)file.add(new Option(lib.sources.find(d=>d.doc===b.doc).name+' · '+b.doc,b.doc));
   if(designs.some(d=>d.doc===preferred))file.value=preferred;
   let loading=0;
   const material=field('指定版图物料表',[{name:'仅建版图，不附加物料',doc:''},...tables]);
   const inspect=button('预览版图草稿',()=>{
    const d=designs[file.selectedIndex];
    const kind=material.value?{kind:'matched_layout',schedule:material.value}:{kind:'layout'};
    preview({...kind,...d,member:member.value},file.selectedOptions[0].text+' / '+member.selectedOptions[0].text)
   });
   syncButtons=()=>{inspect.disabled=member.disabled=!member.value||file.disabled};
   const refresh=async()=>{
    const n=++loading;
    member.replaceChildren();inspect.disabled=member.disabled=true;
    try{
     const result=await api('board_list',{base,...designs[file.selectedIndex]});
     if(!valid()||n!==loading)return;
     for(const m of result.members)member.add(new Option(m.name+' · 行 '+m.line,m.id));
     if(!member.value)member.add(new Option('无可用版图',''));
     syncButtons()
    }catch(e){
     if(valid()&&n===loading){
      feedback.textContent='无法加载版图 · '+e.message;feedback.className='danger'
     }
    }
   };
   file.onchange=refresh;
   line.append(member,inspect);
   content.append(dom('h3','从已附加设计建立草稿'),file);
   if(tables.length)content.append(material);
   content.append(line);refresh()
  }
  content.append(panel);
  if(request?.kind==='assembly')preview(request,'整机草稿');
  if(request?.kind==='project')preview(request,'系统草稿');
  if(request?.kind==='reconcile')preview(request,'补读工况表与手册，重新核验')
 }
 close.onclick=()=>dialog.close();
 dialog.oncancel=e=>{if(writing)e.preventDefault()};
 dialog.onclose=()=>{epoch++;body.replaceChildren()};
 $('openShelf').onclick=()=>{dialog.showModal();show()};
 return {
  review(request){
   if(!['reconcile','assembly','project'].includes(request?.kind)||!snapshot().library?.draft)return;
   dialog.showModal();show('',null,request)
  },
  async citation(pin){
   const base=snapshot().revision,n=++epoch;
   if(!dialog.open)dialog.showModal();
   body.replaceChildren(dom('p','正在重新核对原件和引用位置…'));
   try{
    const data=await api('citation_record',{base,doc:pin.doc,sha256:pin.sha256,index:pin.index});
    if(!dialog.open||snapshot().revision!==data.revision||epoch!==n)return;
    const loc=data.locator;
    body.replaceChildren(dom('h2',pin.label),dom('p','原件散列已复查 · 修订 '+base),dom('small',data.sha256),
     dom('p',JSON.stringify(loc)),dom('pre',data.text),dom('p',data.truncated?'已截断为前 4800 个字符。':''),
     button('继续查阅',()=>readSource(data.doc)))
   }catch(e){if(dialog.open&&epoch===n)body.replaceChildren(dom('p','原件无法复核，旧引用已停用。','danger'),dom('p',e.message))}
  },
  update(s){
   $('openShelf').hidden=!s.library;
   if(!s.library)return;
   const p=s.library.projects.find(p=>p.key===s.library.active);
   $('project').textContent=p.name;
   const displayNames=new Map((s.library.sources||[]).map(x=>[x.doc,x.name]));
   $('docs').replaceChildren(dom('h3','查阅来源　'+s.sources.length),...s.sources.map(d=>
    button((s.library.boundNames?.[d.id]||displayNames.get(d.id)||d.id)+'　·　'+d.count+' 条',()=>readSource(d.id),'choice')));
   $('mode').textContent=p.draft?'隔离草稿':'工程只读';
   if(dialog.open&&!writing)show('工程修订已变化，旧预览已关闭。');
   else if(s.library.guided&&!s.revision&&!dialog.open){
    dialog.showModal();show('原目录保持只读。先扫描并核对资料，确认后存入独立草稿。')
   }
  }
 }
}
