'use strict';
function designOptions({s,run,result,button,delta,confirmation,text,details,history,picker,actions}){
 const current=s.library.active,main=!s.library.alternative;
 if(main&&s.library.authoring?.length){
  const row=dom('div',null,'shelfRow'),name=dom('input');
  name.setAttribute('aria-label','新方案名称');name.placeholder='新方案名称';name.maxLength=52;
  name.oninput=()=>{result.replaceChildren()};
  row.append(name,button('预览创建方案',()=>run('fork_review',{name:name.value.trim(),commit:picker.value})));
  history.append(dom('h3','从所选固化版创建可编辑方案'),row)
 }
 actions.append(button('比较与合并方案',()=>run('options')));
 let list=[];
 const print=p=>[p.value,p.unit].filter(Boolean).join(' ');
 function menu(r){
  list=r.projects;
  if(r.warnings.length)text('p','有 '+r.warnings.length+' 份登记方案缺失或身份不同，已跳过。');
  text('h3','比较两个修订');
  function point(title,defaultKey,older){
   const row=dom('div',null,'shelfRow'),select=dom('select'),n=dom('input'),quick=dom('select');
   select.setAttribute('aria-label',title+'工程');
   n.type='number';n.min=1;n.setAttribute('aria-label',title+'修订');n.className='compareRevision';
   quick.setAttribute('aria-label',title+'快捷版本');
   for(const p of list)select.add(new Option(p.name,p.key));
   select.value=defaultKey;
   function update(){
    const p=list.find(d=>d.key===select.value);
    quick.replaceChildren(new Option('工作修订 '+p.revision,p.revision));
    for(const x of p.saved)quick.add(new Option('固化 '+x.revision+' · '+x.commit.slice(0,8),x.revision));
    n.max=p.revision;n.value=older?(p.saved.find(v=>v.revision<p.revision)?.revision||p.revision):p.revision;
    quick.value=n.value
   }
   select.onchange=update;quick.onchange=()=>{n.value=quick.value};n.oninput=()=>{quick.value=n.value};update();
   row.append(dom('small',title),select,quick,n);result.append(row);
   return ()=>({project:select.value,revision:Number(n.value)})
  }
  const left=point('基准',main?current:list[0].key,list.length===1);
  const right=point('对照',main?(list.find(p=>!p.main)?.key||current):current,false);
  result.append(button('比较模型',()=>run('compare',{left:left(),right:right()}),'primary'));
  text('small','可输入任一已有的原生模型修订号。数值比较只在对象沿用、工况和单位均可核实后给出。');
  const peers=list.filter(p=>!p.main);
  if(main&&peers.length){
   text('h3','向本工程草稿合并');
   const row=dom('div',null,'shelfRow'),p=dom('select');p.setAttribute('aria-label','待合并方案');
   for(const variant of peers)p.add(new Option(variant.name+'　修订 '+variant.revision,variant.key));
   row.append(p,button('预览合并',()=>run('merge_review',{peer:p.value,choices:{}})));result.append(row);
   text('small','请先在方案中固化要合并的修订。仅接收可重演的参数修改与新增声明。')
  }else if(!main)text('p','可独立保存当前方案。请回主工程审阅合并。')
 }
 function comparison(r,params){
  const label=p=>list.find(x=>x.key===p.project)?.name+'　修订 '+p.revision;
  text('h3',label(params.left)+'　→　'+label(params.right));
  const stats=dom('div',null,'designStats');
  for(const [k,title] of Object.entries({parts:'部件',ports:'端口',interfaces:'接口',connections:'连接',flows:'有向流',
        cases:'状态定义',issues:'待查',citations:'引用'})){
   const cell=dom('div');cell.append(dom('small',title),dom('strong',r.left[k]+' → '+r.right[k]));stats.append(cell)
  }
  result.append(stats);
  text('p',r.graphChanges+' 个元素变更　'+r.linkChanges+' 个关系变更　'+r.issueChanges+' 项待查变更　'+r.sourcesChanged.length+' 份来源版本不同');
  if(r.truncated)text('p','已到比较显示上限，不能断言其余项目相同。');
  const why={missing:'缺值或仅一方存在',lineage:'无法确认参数沿用',context:'无共同且可核实的工况',unit:'未确认单位'};
  for(const m of r.parameters){
   const cell=dom('div',null,'versionCard');
   cell.append(dom('small',(m.after||m.before).path),
     dom('strong',(m.before?.value??'未知')+' → '+(m.after?.value??'未知')),
     dom('small',m.delta?'稳态电输入变化　'+m.delta:'不相减 · '+why[m.reason]));result.append(cell)
  }
  text('small','约束违反 '+r.checks.map(c=>c.violated).join(' → ')+'　未判定 '+r.checks.map(c=>c.undecided).join(' → '));
  if(r.graph.length)delta(r.graph);
  if(r.issueChanges)details('待查类型及数量',JSON.stringify(r.issues,null,2));
  if(r.files.length)details('内容变化的文件',r.files.join('\n'));
  result.append(button('再选两个修订',()=>run('options')))
 }
 function merge(r,params){
  text('h3','复核合并 · 方案修订 '+r.revision+' → 本工程修订 '+r.base);
  text('small','起点 '+r.ancestor.slice(0,12)+'　来源 '+r.source.slice(0,12));
  if(r.conflicts.length){
   const choices={...params.choices};
   text('p','两边修改了同一参数。选择要保留的值后重新编译。');
   for(const c of r.conflicts){
    const row=dom('div',null,'versionCard'),select=dom('select');
    select.setAttribute('aria-label','处理冲突 '+c.path);
    select.add(new Option('请选择保留值',''));
    select.add(new Option('保留本工程　'+print(c.current),'current'));
    select.add(new Option('采用方案　'+print(c.proposed),'proposed'));
    select.value=c.choice||'';
    select.onchange=()=>{
     if(select.value)choices[c.id]=select.value;else delete choices[c.id];
     for(const e of result.querySelectorAll('.mergeReceipt'))e.remove()
    };
    row.append(dom('small',c.path),dom('strong','共同起点 '+print(c.base)),select);
    result.append(row)
   }
   result.append(button('复算合并结果',()=>run('merge_review',{peer:params.peer,choices})))
  }
  const mark=result.lastElementChild;
  if(r.checks){
   text('p','复算满足 '+r.checks.satisfied+' 项　违反 '+r.checks.violated+' 项　未知 '+r.checks.undecided+' 项');
   for(const row of r.checks.rules.filter(x=>x.status!=='satisfied'))text('small',row.name+' · '+row.file+' · '+row.status)
  }
  if(r.diff)details('预览合并差异',r.diff);
  if(r.eligible){
   text('p','本次将新增一个可撤销的本地草稿修订。不会自动固化或覆盖另一方案。');
   confirmation('确认合并到草稿','merge',r)
  }else{
   const why={'variant.conflict':'请选择冲突项。','variant.identical':'没有待合并的差异。','constraint.violated':'组合后违反了工程约束。'};
   text('p',r.blocked.map(k=>why[k]||k).join('　'))
  }
  for(let e=mark?.nextElementSibling;e;e=e.nextElementSibling)e.classList.add('mergeReceipt')
 }
 return (action,r,params)=>{
  if(action==='options')menu(r);
  if(action==='compare')comparison(r,params);
  if(action==='merge_review')merge(r,params);
  if(action==='fork_review'){
   text('h3',r.name+'　/　从修订 '+r.audit.revision+' 建立独立方案');
   text('p',r.elements+' 个元素　'+r.audit.citationCount+' 处引用　'+r.documents+' 份资料快照');
   text('small','来源版本 '+r.audit.commit);
   text('p','方案会创建独立的本机版本库，保留已核对的证据快照和保护规则。原件引用仍需同一授权目录。不会复制会话、任务或审批。');
   confirmation('确认创建独立方案','fork',r)
  }
 }
}