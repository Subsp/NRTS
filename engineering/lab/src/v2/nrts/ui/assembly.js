'use strict';
// These labels describe source records, never an inferred physical assembly.
function assembleActions({files,api,valid,base,button,preview,content,failed}){
 if(!files.some(f=>f.schedules?.length))return;
 const area=dom('section',null,'assemblyBox'),hint=dom('p','核对设备清单与接线表…');
 area.append(dom('h3','整机结构与接线'),hint);content.append(area);
 api('library_assemblies',{base}).then(result=>{
  if(!valid()||result.revision!==base)return;
  const selector=dom('select');
  selector.setAttribute('aria-label','选择设计版本和工况');
  const run=button('一键建立',()=>preview({kind:'assembly',group:selector.value},'整机草稿'),'primary');
  const group=result.choices;
  if(!group.length){
   hint.textContent='缺少系统编号、设计版本或构型。'+result.unknown+' 行待查。';return
  }
  if(group.length>1)selector.add(new Option('选择版本、构型和工况',''));
  for(const row of group){
   const s=row.scope;
   const opt=new Option([s.system,s.revision,s.configuration,s.condition||'工况未声明',s.basis||'依据类型未声明'].join(' · '),row.key);
   selector.add(opt)
  }
  function update(){
   const row=group.find(e=>e.key===selector.value);
   run.textContent=row?.generated?'复核整机草稿':'一键建立';
   run.disabled=!row?.equipment;
   hint.textContent=row?row.equipment+' 行设备 · '+row.connection+' 行接线及流向 · '+row.parameter+' 行参数 · '+row.invalid+
    ' 行格式待查。'+(row.equipment?'先预览再保存。':'缺少相同版本和构型的设备表。'):
    group.length+' 种适用范围。未跨工况合并。';
   if(result.unknown)hint.textContent+=' 另有 '+result.unknown+' 行缺少适用范围。'
  }
  selector.onchange=update;
  const controls=dom('div',null,'shelfRow');
  controls.append(selector,run);area.append(controls);update()
 }).catch(e=>{if(valid())failed(e)})
}
function assemblyPreview(r,panel,label){
 const kinds=r.relations;
 panel.append(dom('strong',r.title),dom('p',r.objects+' 个设备 · '+r.ports+' 个端口 · '+
  r.links+' 条关系 · '+r.attributes+' 个参数'),
  dom('p',(kinds.connection||0)+' 条连接 · '+(kinds.internal||0)+' 条内部通路 · '+(kinds.interface||0)+
     ' 个配接 · '+(kinds.flow||0)+' 条有向流'),
  dom('small',r.files+' 份原件 · '+r.citations+' 条记录引用 · 实物适用性未确认'));
 if(r.operatingParameters||r.series)panel.append(dom('p',r.series+' 段已声明串联 · '+r.operatingParameters+' 项可核对参数。保存后在整机总图核验。'));
 if(r.retainedManual)panel.append(dom('p','保留 '+r.retainedManual+' 项手工增补。'));
 if(r.rechecked)panel.append(dom('p','复查失效依据及待查项 '+r.rechecked+' 条'));
 if(r.removed.length)panel.append(dom('p','将移除 '+r.removed.length+' 条关系 · '+r.removed.join('、'),'danger'));
 if(r.changedEnds.length)panel.append(dom('p','端点有变化 · '+r.changedEnds.join('、'),'danger'));
 if(r.partial){
  const pending=dom('details'),notes={context:'适用范围缺失',parent:'父级不明',conflict:'同一标识存在不同记录',
   endpoint:'端点所属设备待查',terminal_type:'端口角色或类型不一致',quantity:'非单一实例',
   quantity_value:'参数或单位不明确',literal:'名称不可用于声明',relation:'关系类型或载荷缺失',cycle:'循环归属',
   internal:'内部通路或自连接不明确',domain:'领域未知',terminal_circuit:'同一端口有不同用途',
   parameter_role:'参数用途未明确',parameter_target:'需唯一指定设备端口或连接',parameter_unit:'量纲或单位不受支持',
   parameter_value:'数值格式或范围不受支持',parameter_conflict:'同一作用域的参数记录相互矛盾',parameter_owner:'未找到匹配的端口用途或串联段',
   circuit:'回路或两端用途未明确',operating_scope:'缺少工况或依据类型'};
  pending.open=true;pending.append(dom('summary','未建模 '+r.quarantined+' 行 · 仅保留独立有效记录','danger'));
  for(const e of r.samples)pending.append(dom('p',label(e.doc)+' 第 '+e.locator.row+' 行 · '+(notes[e.reason]||e.reason)));
  if(r.quarantined>r.samples.length)pending.append(dom('small','这里只列出前 '+r.samples.length+' 行，其余在待查列表。'));
  panel.append(pending)
 }
 const rows=dom('details');rows.append(dom('summary','核对连接端点和原始行'));
 for(const row of r.pairs)rows.append(dom('p',row.name+'　'+row.start+(row.flow?' → ':' ↔ ')+row.end),
  dom('small',label(row.doc)+' · '+row.locator.sheet+' · 第 '+row.locator.row+' 行'));
 if(r.links>r.pairs.length)rows.append(dom('small','已列出前 '+r.pairs.length+' 条关系。'));
 if(r.pairs.length)panel.append(rows);
 if(!r.eligible)panel.append(dom('p','工程核验未通过 · 约束违反 '+r.violated+' 项 · 需重新复核 '+r.evidenceReview+' 项。','danger'))
}
