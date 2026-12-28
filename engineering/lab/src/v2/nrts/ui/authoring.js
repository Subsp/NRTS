'use strict';
function initAuthoring(){
 const dialog=$('authorDialog');
 const titles={package:'创建独立模型包',part:'新增模块',port:'新增端口',port_def:'定义端口类型',
  item_def:'定义传输内容',interface_def:'定义互补接口',connect:'建立连接',quantity:'新增参数',
  set:'修改参数',move:'移动模块',rename:'改名',delete:'删除',constraint:'增加约束',undo:'撤销最近的草稿编辑'};
 const feedback={
  'constraint.violated':'原生工程约束被违反。请修正参数或方案。',
  'native.intent_mismatch':'该变更会改变受保护的流向。','author.evidence':'影响了已有引用。需按来源换版流程重新核对。',
  'author.large_diff':'改动过多，请拆成更小的一组。','author.file':'此文件受保护或没有编辑授权。',
  'author.in_use':'其他对象仍引用此项。请先核对依赖。','author.name':'名称不能为空或包含控制字符、引号和语法分隔符。',
  'author.value':'值须为普通十进制数字，单位要单独填写。','author.unit':'请沿用原单位。','author.literal':'只能修改明确给定的常数。',
  'author.scope':'选区超出支持范围。请先在所属模块声明边界。','author.target':'缺少对象或前一个操作未选中。',
  'author.exists':'当前层已经有同名声明。','author.protected':'含有受保护的目标或要求。','author.generated':'资料生成模型须从源头调整。',
  'wire.scope':'连接两端须在共同上层或相邻的父子层。','wire.incompatible':'两端声明的类型或接口角色不相容。',
  'wire.duplicate':'两个端口已有结构连接。','wire.multiple':'端口或所属器件有多个实例。','wire.direction':'请核对端口方向和接口顺序。',
  'edit.conflict':'修订已更新。请返回工作台重新选择。','library.expired':'预览已过期，请重新预览。'
 };
 let generation=0,writing=false;
 function btn(title,fn,cls=''){const b=dom('button',title,cls);b.onclick=fn;return b}
 const active=()=>!!state.native&&!!state.library?.draft&&!!state.library.authoring?.length;
 const targetLabel=id=>items.get(id)?.path||id||'';
 function open(commands=null,undo=false,context=null){
  if(!active()||dialog.open)return;
  const base=state.revision,rev=++generation;
  const valid=()=>dialog.open&&rev===generation&&base===state.revision;
  const fields=dom('section'),proof=dom('section'),msg=dom('p'),buttons=dom('div',null,'row');
  const cancel=btn('取消',()=>dismiss()),go=btn('预览修改',run,'primary');
  const error=dom('p',null,'danger');error.setAttribute('role','alert');
  const body=dom('div',null,'authorForm');
  msg.setAttribute('role','status');
  let ticket=null,sequence=0,read,proposed=false;
  function reset(){
   sequence++;ticket=null;proof.replaceChildren();msg.textContent='';error.textContent='';
   go.textContent='预览修改';go.disabled=false
  }
  function field(to,type,label,value,options){
   const el=dom(type);
   el.setAttribute('aria-label',label);
   if(options)for(const [v,t] of options)el.add(new Option(t,v));
   if(value!=null)el.value=value;
   el.oninput=reset;
   const line=dom('label',label);line.append(el);to.append(line);return el
  }
  const describe=c=>[titles[c.op],targetLabel(c.target||c.left||c.parent||c.file),c.name,
     targetLabel(c.right),c.value,c.unit].filter(Boolean).join(' · ');
  dialog.replaceChildren(dom('small','修订 '+base+'　/　仅隔离草稿'),dom('h2',undo?'撤销最近的修改':commands?'审阅助手建议':'编辑工程草稿'),
                         fields,proof,msg,error,buttons);
  buttons.append(cancel,go);
  if(!commands&&!undo){
   const e=context,types=state.elements.filter(x=>x.metaclass==='PortDefinition');
   const scoped=state.library.authoring;
   const ops=[];
   if(e&&scoped.includes(e.file)){
    if(['Package','PartUsage'].includes(e.metaclass))ops.push('part','quantity');
    if(e.metaclass==='Package')ops.push('port_def','item_def');
    if(e.metaclass==='PartUsage'){
     if(types.length)ops.push('port');if(e.origin!=='schedule')ops.push('move')
    }
    if(e.kind==='attribute'&&e.origin!=='schedule')ops.push('set');
    if(e.origin!=='schedule'&&['port','part','attribute','connection'].includes(e.kind))ops.push('rename','delete')
   }
   const empty=scoped.filter(f=>!state.elements.some(x=>x.file===f));
   if(empty.length)ops.push('package');
   if(!ops.length)return;
   if(e)fields.append(dom('p',e.path));
   const kind=field(fields,'select','操作',null,ops.map(k=>[k,titles[k]]));
   fields.append(body);
   function rebuild(){
    reset();body.replaceChildren();
    const op=kind.value,inputs={};
    const add=(k,t,value=null,choices=null)=>{inputs[k]=field(body,choices?'select':'input',t,value,choices)};
    if(op==='package')add('file','目标文件',null,empty.map(x=>[x,x]));
    if(!['move','delete','set'].includes(op))add('name','名称',op==='rename'?e.name:'');
    if(op==='move')add('parent','新所属模块',null,state.elements.filter(x=>x.file===e.file&&['part','Package'].includes(x.kind)
        &&x.id!==e.id&&x.id!==e.owner).map(x=>[x.id,x.path]));
    if(op==='port'){
     add('definition','端口定义',null,types.map(x=>[x.id,x.path]));
     add('conjugated','角色',null,[['no','原角色'],['yes','共轭角色']])
    }
    if(op==='quantity'||op==='set'){
     add('value','参数值');add('unit','参数单位');
     body.append(dom('small','如 V（伏）、A（安）、W（瓦）、mm（毫米）。无量纲留空，修改时保留原单位。'))
    }
    if(op==='delete')body.append(dom('p','删除所选声明及其内部成员。仍有引用或存在受保护项时会阻止保存。','danger'));
    read=()=>{
     const q={op};
     if(['rename','delete','move','set'].includes(op))q.target=e.id;
     else if(op!=='package')q.parent=e.id;
     for(const [k,f] of Object.entries(inputs))q[k]=k==='conjugated'?f.value==='yes':f.value.trim();
     return [q]
    }
   }
   kind.onchange=rebuild;rebuild()
  }else if(commands){
   proposed=true;
   fields.append(dom('small','可取消勾选部分操作。依赖不完整时会停止，并保留草稿原状。'));
   const checks=commands.map(c=>{
    const label=dom('label',null,'authorChoice'),check=dom('input');check.type='checkbox';check.checked=true;
    check.onchange=reset;label.append(check,dom('span',describe(c)));fields.append(label);return check
   });
   read=()=>commands.filter((_,i)=>checks[i].checked)
  }
  async function run(){
   if(!valid()||go.disabled)return;
   const epoch=++sequence,isSave=!!ticket;
   go.disabled=true;error.textContent='';
   if(isSave){writing=true;cancel.disabled=true;fields.inert=true}
   msg.textContent=isSave?'正在复验并保存…':'正在编译草稿并检查依赖和约束…';
   let saved;
   try{
    if(!isSave){
     const ops=undo?null:read();
     if(!undo&&!ops.length)throw Error('请至少保留一项操作');
     const r=await api('library_preview',undo?{base,kind:'undo_edit'}:{base,kind:'edit',commands:ops});
     if(!valid()||epoch!==sequence)return;
     const {satisfied,violated,undecided}=r.checks;
     proof.replaceChildren(dom('h3',r.effects.length+' 项操作 · '+r.files.join('、')),
        dom('p','约束满足 '+satisfied+' · 违反 '+violated+' · 无法判定 '+undecided+' · 不适用 '+(r.checks.not_applicable||0)));
     for(const x of r.effects)proof.append(dom('div',titles[x.op]+'　'+[x.before,x.after].filter((v,i,a)=>v&&a.indexOf(v)===i).join(' → ')));
     if(r.impact.total){
      const links=dom('details');
      links.append(dom('summary','直接影响 '+r.impact.direct+' 项 · 间接依赖 '+r.impact.dependent+' 项'));
      for(const item of r.impact.rows)links.append(dom('div',item.path));
      if(r.impact.next!=null)links.append(dom('small','仅展示前 '+r.impact.rows.length+' 项'));
      proof.append(links)
     }
     for(const rule of r.checks.rules.filter(x=>x.status!=='satisfied').slice(0,8)){
      proof.append(dom('p',(rule.name||rule.file)+' · '+rule.file+' 第 '+rule.line+' 行　'+(rule.reason||rule.status),'danger'))
     }
     proof.append(dom('pre',r.diff));
     if(!r.eligible){
      msg.textContent='未写入草稿。';
      error.textContent=r.blocked.map(k=>feedback[k]||k).join('　');return
     }
     ticket=r.ticket;go.textContent=undo?'确认撤销':'确认保存修改';
     msg.textContent='预览通过。仅修改当前草稿，尚未核验实物。'
    }else{
     saved=await api('library_confirm',{ticket});
     if(!saved.saved||saved.revision!==base+1)throw Error('edit.conflict');
     dialog.close();tab='detail';$('search').value='';
     await reload();
     const focus=saved.effects.map(x=>x.new).reverse().find(k=>items.has(k));
     if(focus&&state.revision===saved.revision)await select(focus);
     status('修订 '+saved.revision+(undo?' · 已撤销并保留历史':' · 已保存草稿'))
    }
   }catch(e){
    if(saved?.saved)status('已保存，请刷新工作台核对。',true);
    else if(rev===generation&&epoch===sequence){
     reset();error.textContent=(feedback[e.message.split(' ')[0]]||'请检查选区和输入。')+'　'+e.message
    }
   }finally{
    if(isSave)writing=false;
    if(generation===rev){cancel.disabled=false;fields.inert=false;if(epoch===sequence)go.disabled=false}
   }
  }
  dialog.showModal();
  if(undo||proposed)go.click()
 }
 function dismiss(){
  if(writing)return;
  generation++;dialog.close()
 }
 dialog.oncancel=e=>{e.preventDefault();dismiss()};
 return {open,controls(el,e){
   if(!active())return;
   const saved=state.library.authoring;
   const blank=saved.some(f=>!state.elements.some(x=>x.file===f));
   if(blank||e&&saved.includes(e.file)&&(e.origin!=='schedule'||e.kind==='part')&&['Package','part','port','attribute','connection'].includes(e.kind))
    el.append(btn(e&&saved.includes(e.file)?'编辑草稿':'创建独立模型包',()=>open(null,false,e),'choice'))
  },
  history(el){
   if(active()&&state.history[0]?.actor==='workbench-author'&&state.history[0].reason.startsWith('Typed edit '))
    el.append(btn(titles.undo,()=>open(null,true),'choice'))
  },
  stale(){if(dialog.open&&!writing){dismiss();status('旧修改预览已关闭，请重新核对。',true)}},
  get busy(){return writing}
 }
}
