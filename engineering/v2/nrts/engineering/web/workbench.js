import {diagnosis,diagnosisActions,bindDiagnosis} from './diagnosis.js'
import {layoutContent,boardActions,bindSheet} from './board-probe.js'
import {bindCockpit,cockpitActions,clearCockpit} from './cockpit.js'
import {S,$,alertBar,closeDialog,button} from './ui.js'
import {pairContent,pairActions,selectPair} from './pairs.js'
import {traceContent,traceActions,issues} from './traceability.js'
import {state,clearStation} from './station.js'
import {projectCenter,projectRows,projectActions,remember,forget} from './project-center.js'
import * as Diagram from './topology.js'

const views={layout:layoutContent,pairs:pairContent,requirements:traceContent,activities:traceContent,issues:diagnosis,projects:projectCenter}
const inside=page=>['pairs','requirements','activities','issues'].includes(page)
function clear(){clearCockpit();clearStation();forget()}
function count(){return S.doc?issues().length:0}
async function locate({view,key,file},draw){
 const target=S.r
 const populated=await Diagram.prepare({view,file,depth:0},false,true)
 if(target!==S.r||!S.me)return
 if(!populated){
  alertBar('OpenSysML 在此文件中没有可展示的图元，已保留当前视图。可通过原文位置核对。')
  return
 }
 let reason=''
 if(view!=='#matrix'){
  try{
   const actual=Diagram.focusQualified(key)
   if(actual!==key&&actual.replace(/'/g,'')!==key)reason='当前图只展示到上级对象 '+actual+'。具体声明请在原文核对。'
  }catch{
   reason='已打开对应文件，图中没有唯一匹配的对象。请用原文位置核对。'
  }
 }
 S.page='topology';closeDialog();draw(false)
 if(reason)alertBar(reason,true)
}
const labels={topology:'拓扑',pairs:'端口对照',requirements:'需求与判据',activities:'动作',issues:'诊断记录',home:'总览',objects:'对象目录',params:'参数表'}
const trail=()=>state().trail||(state().trail=[])
function forgetPath(){if(S.doc)state().trail=[]}
function capture(){
 const m=state()
 return {page:S.page,top:$('#screen').scrollTop,scope:m.key,
  context:structuredClone({selection:m.selection,pairs:m.pairs,requirements:m.requirements,activities:m.activities,issues:m.issues,diagnosis:m.diagnosis}),
  selected:S.selected,filter:S.filter,paramScope:S.paramScope}
}
function bindPath(){
 $('#nx-back')?.remove()
 if(!S.doc)return
 const last=trail().at(-1)
 if(!last||last.there!==S.page||last.page==='topology')return
 const host=$('#ws-return')
 if(host)host.insertAdjacentHTML('afterbegin',button('nx-back','返回'+labels[last.page],'left','small','id="nx-back"'))
}
function actions({go,draw,loadDoc,preview,opened}){
 const tasks={...pairActions({go,draw,preview,opened}),...traceActions({go,draw,locate:x=>locate(x,draw)}),
   ...diagnosisActions({go,draw,preview}),...projectActions(loadDoc,draw),...cockpitActions(draw),...boardActions(draw),
  'nx-back':async()=>{
    const back=trail().pop()
    if(!back||back.scope!==state().key)return
    Object.assign(state(),back.context)
    Object.assign(S,{selected:back.selected,filter:back.filter,paramScope:back.paramScope})
    await go(back.page,{keep:true})
    $('#screen').scrollTop=back.top
  },
  'nx-turn':({step})=>{
    const st=state()[S.page]
    st.page=(st.page||0)+Number(step);st.port='';st.skip=0;st.col=0;st.peer=''
    draw()
  }
 }
 for(const op of ['nx-object','nx-rule','nx-related','nx-pair','nx-locate']){
  const follow=tasks[op]
  tasks[op]=async input=>{
   if(!labels[S.page])return follow(input)
   const old=capture()
   await follow(input)
   if(!S.doc||state().key!==old.scope||S.page===old.page&&op!=='nx-related'&&op!=='nx-pair'||op==='nx-locate'&&S.page!=='topology')return
   const history=trail()
   if(history.length>=12)history.shift()
   history.push({...old,there:S.page})
   bindPath()
  }
 }
 return tasks
}
function bind(draw){
 bindCockpit(draw);bindSheet();bindDiagnosis(draw);bindPath()
 if(S.doc)remember(S.page)
 const query=$('[data-nx-search]')
 if(query)query.addEventListener('input',e=>{
  if(S.busy||e.isComposing)return
  const q=query.value,pos=query.selectionStart
  if(query.dataset.nxSearch==='library'){
   S.libraryQuery=q;$('#nx-projects').innerHTML=projectRows();return
  }
  const st=state()[S.page]
  Object.assign(st,{q,page:0,skip:0,col:0,peer:'',port:''})
  draw()
  const next=$('[data-nx-search]')
  next?.focus({preventScroll:true});next?.setSelectionRange(pos,pos)
 })
 for(const picker of document.querySelectorAll('[data-nx-picker]'))picker.addEventListener('change',()=>{
  if(S.busy)return
  const {left}=state().selection,slot=picker.dataset.nxPicker
  if(slot==='left')selectPair(picker.value)
  else if(slot==='right')selectPair(left,picker.value)
  else if(slot==='port')state().pairs.port=picker.value
  draw()
  $('[data-nx-picker="'+slot+'"]')?.focus({preventScroll:true})
 })
}

export {views,inside,actions,bind,clear,forgetPath,count}
