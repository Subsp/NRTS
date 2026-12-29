import {S,E,$,$$,api,button,square,I,fmt,ver,br,badge,last,data,opt,row,hint,alertBar,openDialog,closeDialog,can,head,isMain,writable,current,work,showError,kindName} from './ui.js'
import {display,unit} from './graph.js'
import {overviewMap,boardBook,boardDetail,readable,schematicMap} from './overview-map.js'
import {structureMap} from './structure-map.js'
import {editForm,editRequest,relatedForm} from './model-form.js'

const labels={'#interconnection':'互连图','#tree':'结构树','#mixed':'综合关系图','#action':'动作流','#case':'用例图','#state':'状态图','#table':'元素表','#matrix':'关系矩阵','#sequence':'时序图'}
const orders=Object.keys(labels)
let desk=null,shown=null,map=null,drawn=0,arranging=false,revision=0
const B=(act,txt,ic='',prop='',cl='small')=>button('top-'+act,txt,ic,cl,prop)
const X=(act,txt,ic,prop='')=>square('top-'+act,txt,ic,prop)
const kind=t=>kindName[t?.replaceAll(' ','_')]||t||'对象'
const literal=n=>n?.fqn||n?.name||n?.id||''
const terminal=n=>last(n?.name||n?.fqn||n?.id||'').replace(/^'|'$/g,'')
const simple=n=>terminal(n).replace(/_[NTcPg][0-9a-f]{12,16}$/i,'').replace(/^(Ref|Net|Scope)_/,'')
const device=n=>desk?.book?.entry.get(n?.id)
const shownName=n=>readable(device(n))||simple(n)
const caption=n=>{if(device(n)?.title)return readable(device(n));let key=simple(n);return display(key)===key?key:display(key)+' · '+key}
const node=id=>desk.by.get(id)
const frame=()=>$('#model-frame')
const send=msg=>frame()?.contentWindow?.postMessage(msg,location.origin)
const large=()=>!!desk.book||desk.doc.graph.form==='mermaid'&&(desk.by.size>320||desk.doc.graph.edges.length>420)
const structured=()=>desk.hierarchy
const editable=()=>writable()&&!desk.doc.bound
const selected=()=>node(desk.selected)
const rootName=n=>{let cur=n,limit=0;while(cur&&cur.parent&&node(cur.parent)&&limit++<60)cur=node(cur.parent);return cur?shownName(cur):''}
function path(n){
 let cur=n,a=[],seen=new Set()
 while(cur&&!seen.has(cur.id)){seen.add(cur.id);a.push(cur.id);cur=node(cur.parent)}
 return a
}
function linksOf(id){return desk.adj.get(id)||[]}
function structure(doc,old,keep){
 const g=doc.graph,by=new Map(g.nodes.map(n=>[n.id,n])),kids=new Map(),adj=new Map(),names=new Map()
 const same=old?.doc.project===doc.project&&old.doc.rev===doc.rev&&old.doc.file===doc.file
 const sameView=keep&&same&&old.doc.view===doc.view&&old.doc.depth===doc.depth
 for(const n of g.nodes){
   if(n.parent){if(!kids.has(n.parent))kids.set(n.parent,[]);kids.get(n.parent).push(n.id)}
   if(n.fqn)names.set(n.fqn,n)
 }
 desk={doc,by,kids,adj,names,selected:'',mode:'whole',page:0,find:'',filter:'',searchPage:0,inspect:true,viewstate:null,mapstate:{},wide:old?.wide||false}
 desk.book=doc.bound&&doc.view==='#interconnection'&&g.form==='mermaid'?boardBook(g,S.doc.revision.summary.board,S.doc.index):null
 for(const [i,e] of g.edges.entries()){
   for(const id of new Set([...path(node(e.from)),...path(node(e.to))])){
     if(!adj.has(id))adj.set(id,[])
     adj.get(id).push(i)
   }
 }
 const oldSelection=old?.doc.project===doc.project?old.by.get(old.selected):null
 const kept=oldSelection?.fqn?names.get(oldSelection.fqn):null
 const connected=g.nodes.filter(n=>!n.parent&&linksOf(n.id).length).sort((a,b)=>linksOf(b.id).length-linksOf(a.id).length)
 const pick=kept||connected[0]||g.nodes.find(n=>n.kind==='part')||g.nodes[0]
 desk.selected=pick?.id||''
 desk.hierarchy=!doc.bound&&g.form==='mermaid'&&by.size>=36&&kids.size>0&&g.nodes.some(n=>!by.has(n.parent))
 if(structured()&&large())desk.mode='structure'
 if(sameView)for(const k of ['mode','page','find','filter','searchPage','inspect','viewstate','mapstate','anchor','linksPage','directory'])desk[k]=old[k]
 else if(kept&&old?.mode==='near'&&old.doc.view===doc.view){desk.anchor=kept.id;desk.mode='near'}
}
export function clear(){revision++;map?.dispose();desk=null;shown=null;map=null;arranging=false}
export function focusQualified(key){
 const paths=key.split('::')
 let n=null
 while(paths.length&&!n){
   const at=paths.join('::'),choices=[...desk.by.values()].filter(v=>v.fqn&&v.fqn.replace(/'/g,'')===at)
   if(choices.length===1)n=choices[0]
   else if(choices.length>1){
     const declared=choices.filter(v=>v.declaredHere&&v.origin?.file===desk.doc.file)
     if(declared.length===1)n=declared[0]
     else break
   }
   paths.pop()
 }
 if(!n)throw new Error('当前图面没有唯一匹配的图元。请按所属实例、文件或行号进一步定位。')
 Object.assign(desk,{selected:n.id,anchor:n.id,mode:desk.book?'whole':'near',inspect:true,page:0,linksPage:0,find:'',filter:'',viewstate:null})
 return n.fqn.replace(/'/g,'')
}
export function followLine(line){
 const i=desk.doc.graph.edges.findIndex(e=>e.trace?.line===Number(line))
 if(i<0)throw new Error('此原件行在当前版本的互连图没有唯一位置。')
 const e=desk.doc.graph.edges[i]
 const ea=node(e.from),eb=node(e.to)
 const a=node(ea?.parent)||ea,b=node(eb?.parent)||eb
 const n=e.trace.kind==='branch'?b:linksOf(a.id).length<=linksOf(b.id).length?a:b
 const page=Math.floor(linksOf(n.id).indexOf(i)/14)
 Object.assign(desk,{selected:n.id,inspect:true,find:'',filter:'',linksPage:Math.floor(linksOf(n.id).indexOf(i)/8),mode:desk.book?'whole':'near',anchor:n.id,lineIndex:i,page:Math.max(0,page),viewstate:null})
}
export async function prepare(opts={},keep=true){
 const target=current(),before=desk,retain=before?.doc.project===target.p,seq=++revision
 const req={...target,file:retain?before.doc.file:'',view:retain?before.doc.view:'#interconnection',depth:retain?before.doc.depth:0,...opts}
 let doc
 try{doc=await api('diagram',req)}
 catch(err){
   if(!retain||before.doc.rev===target.r||!S.me)throw err
   doc=await api('diagram',target)
 }
 if(seq!==revision||target.p!==S.p||target.r!==S.r||!S.me)return
 structure(doc,before,keep)
}
function currentViews(){
 const c=desk.doc.views
 return [...orders.filter(v=>c.pseudoViews.includes(v)).map(value=>({value,label:labels[value],supported:true})),...c.views.map(x=>({value:x.name,label:x.name,supported:true}))]
}
function showTools(){
 const d=desk.doc,g=d.graph
 return `<div class="top-title">
 <div class="top-brand">${I('graph',21)}<h1>工程拓扑</h1>${badge(ver(S.r),'ink')}</div>
 <select id="model-file" title="模型文件" aria-label="模型文件">${d.files.map(v=>opt(v,v,d.file)).join('')}</select>
 <div class="top-total">${fmt(g.nodes.length||g.rows?.length)} ${g.form==='mermaid'?'个图元':'行'}<i></i>${fmt(g.edges.length)} 条关系</div>
 <div class="grow"></div><div class="top-tools">
 ${d.bound?button('page','板级接线','board','small',data('page','board')):!writable()&&can('branch')?button('fork','新建方案','branches','small major'):editable()&&g.palette?.members?.length?B('add','新增对象','plus','','small major'):''}
 ${B('view-options','图面设置','filter')}${can('export')?X('export','导出当前图面','download'):''}
 ${X('wide',desk.wide?'恢复导航':'展开工作区','fit')}${X('inspect','收起或展开对象详情','model')}</div></div>`
}
function sidebar(){
 return `<aside id="top-inspector">
 <div class="top-search"><div class="top-search-box">${I('search',17)}<input id="top-find" autocomplete="off" placeholder="搜索名称、端口或连接" aria-label="搜索图元" value="${E(desk.find)}">${X('clear','清除搜索','close')}</div>
 <select aria-label="图元类型" id="top-filter">${opt('','全部类型',desk.filter)}${Array.from(new Set(desk.doc.graph.nodes.map(n=>n.kind))).map(k=>opt(k,kind(k),desk.filter)).join('')}${desk.doc.graph.edges.length?opt('@edges','全部关系',desk.filter):''}</select></div>
 <div id="top-results" hidden></div><div id="top-info"></div></aside>`
}
function inside(){
 return `${showTools()}<div class="top-grid${desk.inspect?'':' closed'}">
 <div class="top-board"><div id="top-scope"></div><div id="top-field"></div>
 <div id="top-foot"></div></div>${sidebar()}</div>`
}
export function content(){return `<div id="top-space">${inside()}</div>`}
function setWide(){
 $('#app').classList.toggle('diagram-wide',!!desk.wide)
 $('.top-grid').classList.toggle('closed',!desk.inspect)
 const t=$('[data-do="top-wide"]')
 if(t)t.title=desk.wide?'恢复导航':'展开工作区'
}
function switchMode(mode,anchor=desk.selected,page=0){
 if(mode==='near'&&!node(anchor))return
 Object.assign(desk,{mode,anchor,page,viewstate:null,linksPage:0})
 renderField()
}
function projection(){
 const g=desk.doc.graph
 if(desk.mode!=='near'||!node(desk.anchor)||g.form!=='mermaid')return {nodes:g.nodes,edges:g.edges,index:null,items:0,pages:1}
 const anchor=node(desk.anchor),ids=new Set(path(anchor)),around=linksOf(anchor.id)
 let pages=1,items=0,index=[]
 const add=id=>path(node(id)).forEach(t=>ids.add(t))
 const descendants=desk.kids.get(anchor.id)||[]
 if(around.length){
   const batch=large()?14:30
   items=around.length;pages=Math.ceil(items/batch);desk.page=Math.min(desk.page,pages-1)
   index=around.slice(desk.page*batch,(desk.page+1)*batch)
   for(const idx of index){const edge=g.edges[idx];add(edge.from);add(edge.to)}
   if(!large()&&descendants.length<=30)descendants.forEach(add)
 }else if(descendants.length){
   items=descendants.length;pages=Math.ceil(items/32);desk.page=Math.min(desk.page,pages-1)
   descendants.slice(desk.page*32,(desk.page+1)*32).forEach(add)
 }
 return {nodes:g.nodes.filter(n=>ids.has(n.id)),edges:index.map(i=>g.edges[i]),index,items,pages}
}
function gdisplay(){
 const g=desk.doc.graph,p=desk.doc.placement
 const own=desk.mode==='whole',portCounts=new Map(),containers=new Set()
 // Give dense leaf parts room for the upstream router's side ports.
 // Avoid overriding user dimensions or resizing compound nodes.
 for(const item of shown.nodes)if(item.parent){
   if(item.kind==='port')portCounts.set(item.parent,1+(portCounts.get(item.parent)||0))
   else containers.add(item.parent)
 }
 const nodes=shown.nodes.map(n=>{
   let out={...n}
   if(own&&Object.hasOwn(p.nodes,n.id))Object.assign(out,p.nodes[n.id])
   const ports=portCounts.get(n.id)||0
   if(ports>=3&&!containers.has(n.id)&&!out.height&&!out.width){
     out.height=42+25*ports
     out.width=Math.max(115,Math.min(440,36+String(out.name||'').length*8))
   }
   if(desk.doc.bound&&!own){
     out.name=shownName(n)||n.name
     if(desk.book&&n.kind==='part'&&!containers.has(n.id)){
       out.width=Math.max(out.width||0,Math.min(330,52+out.name.length*14))
       out.height=out.height||Math.max(60,34+ports*22)
     }
     if(device(n)?.role==='pin')out.name='引脚 '+device(n).code
     if(!desk.book&&n.kind==='port'&&shown.edges.some(e=>e.trace?.kind==='direct'))out.name=out.name.replace(/^Pin_/,'')
   }
   return out
 })
 const edges=shown.edges.map((e,i)=>{
   const edge={...e}
   if(own&&Object.hasOwn(p.edges,i))edge.route=p.edges[i]
   if(!own&&desk.doc.bound&&e.trace?.kind==='direct'&&shown.edges.length<=4&&e.trace.net.length<=18)edge.label=e.trace.net
   delete edge.trace
   return edge
 })
 return {...g,nodes,edges}
}
function issue(fresh=false){
 if(!frame()||!shown)return
 send({type:'views',views:currentViews(),selected:desk.doc.view})
 send({type:'render',result:gdisplay(),selected:desk.doc.view,style:'theme',routing:'model',related:true,hideRelations:[],drawn:++drawn,canEdit:editable(),bound:desk.doc.bound,fresh})
 if(selected())send({type:'highlight',id:desk.selected})
}
function toolrow(){
 const d=desk.doc,near=desk.mode==='near',tree=desk.mode==='structure',big=large()&&!near
 $('#top-scope').innerHTML=`<div class="top-modes">${structured()?B('structure','层级图','branches','',tree?'small picked':'small'):''}${B('whole',desk.book?'接线原理图':large()?'全图索引':'全图','graph','',near||tree?'small':'small picked')}
 ${d.graph.form==='mermaid'?B('near','局部图','pin',selected()?'':'disabled',near?'small picked':'small'):''}</div>
 ${near?`<strong class="ellipsis" title="${E(literal(node(desk.anchor)))}">${E(caption(node(desk.anchor)))}</strong>
 <span>${fmt(shown.nodes.length)} 个图元 · ${fmt(shown.edges.length)} 条关系</span>
 ${shown.pages>1?`${X('prev','上一组','left',desk.page?'':'disabled')}${desk.page+1} / ${shown.pages}${X('next','下一组','right',desk.page+1<shown.pages?'':'disabled')}`:''}`:
 (big||tree)?`<select id="large-view" aria-label="视图">${currentViews().map(x=>opt(x.value,x.label,d.view)).join('')}</select>${d.bound&&d.view==='#interconnection'?`<span class="map-key direct">直连 ${d.graph.edges.filter(e=>e.trace?.kind==='direct').length}</span><span class="map-key branch">分支 ${d.graph.edges.filter(e=>e.trace?.kind==='branch').length}</span>`:tree?'':'<span>全部图元</span>'}`:
 `<span>${d.bound?'与电路原件配对':d.graph.form==='mermaid'?'OpenSysML · 拖动整理图面，右击查看操作':'OpenSysML · 选择行查看声明'}</span>`}
 <div class="grow"></div>${large()&&desk.doc.bound?`<select aria-label="定位板组" id="locate-board">${opt('','定位板组','')}${desk.doc.graph.nodes.filter(n=>!n.parent&&n.kind==='part').map(n=>opt(n.id,shownName(n),'')).join('')}</select>`:''}
 ${big&&!tree?`${X('out','缩小','minus')}<small id="map-percent"></small>${X('in','放大','plus')}${X('fit','全图适应','fit')}`:''}`
 $('#large-view')?.addEventListener('change',e=>switchView({view:e.target.value}))
 $('#locate-board')?.addEventListener('change',e=>{if(e.target.value){select(e.target.value);if(map)map.focus(e.target.value,true);else switchMode('near');e.target.value=''}})
}
function foot(){
 const paired=desk.doc.bound,state=desk.doc.placement
 $('#top-foot').innerHTML=`<span>${I(!editable()?'lock':'edit',14)}${paired?'电路配对 · 通过板级接线修改':writable()?'方案可编辑 · 先预演再保存':isMain()?'主线保护 · 建立独立方案后编辑':'当前版本只读'}</span><div class="grow"></div>
 <span>${desk.mode==='near'?'局部布局仅供查看':desk.mode==='structure'?'节点表示图中实例，数值取自源声明':desk.book?'按模型接线分网显示 · 不表示实际走线路径':large()?'按模型连接绘制':desk.doc.graph.form!=='mermaid'?'表格视图':arranging?'正在保存个人布局…':Object.keys(state.nodes).length||Object.keys(state.edges).length?'个人布局已保存':'布局与模型分开保存'}</span>`
}
function renderField(){
 if(!$('#top-field'))return
 map?.dispose();map=null
 shown=projection()
 toolrow();foot()
 const mount=$('#top-field');mount.replaceChildren()
 if(desk.mode==='structure'&&structured()){
   map=structureMap(mount,desk,simple,kind,select,id=>switchMode('near',id))
 }else if(large()&&desk.mode==='whole'){
   map=desk.book?schematicMap(mount,desk.book,desk.mapstate,desk.selected,select):overviewMap(mount,desk.doc.graph,desk.mapstate,simple,desk.selected,(id,dive)=>{select(id,false);if(dive)switchMode('near',id)})
   if(desk.book&&desk.lineIndex!=null)map.mark(desk.selected,desk.lineIndex)
   const totals=map.counts()
   $('#top-map').dataset.figures=JSON.stringify(totals)
   if(totals.nodes!==desk.by.size||totals.edges!==desk.doc.graph.edges.length)alertBar('部分关系端点未出现在此视图，请核对模型原文。',true)
 }else{
   const f=document.createElement('iframe')
   f.title='OpenSysML 工程图形面板'
   f.id='model-frame'
   f.src='/panel.html'+(desk.viewstate?'#'+encodeURIComponent(JSON.stringify(desk.viewstate)):'')
   mount.append(f)
 }
 renderSelection()
}
export function mount(){
 if(!desk||!$('#top-space'))return
 setWide()
 $('#model-file').onchange=e=>switchView({file:e.target.value,view:'#interconnection'})
 $('#top-find').oninput=e=>{desk.find=e.target.value;desk.searchPage=0;search()}
 $('#top-find').onkeydown=e=>{if(e.key==='Enter')$('#top-results button[data-do="top-here"]')?.click();if(e.key==='Escape')clearSearch()}
 $('#top-filter').onchange=e=>{desk.filter=e.target.value;desk.searchPage=0;search()}
 search();renderField()
}
function switchView(opts){
 if(!desk||S.busy)return
 work('正在读取模型视图',async()=>{
   try{await prepare(opts,false);if(!$('#top-space'))return;$('#top-space').innerHTML=inside();mount()}
   catch(e){$('#model-file').value=desk.doc.file;send({type:'views',views:currentViews(),selected:desk.doc.view});throw e}
 })
}
function breadcrumb(n){
 const chain=[],seen=new Set()
 let at=n.parent?node(n.parent):null
 while(at&&!seen.has(at.id)&&chain.length<8){seen.add(at.id);chain.unshift(shownName(at));at=at.parent?node(at.parent):null}
 return chain.slice(-3).join(' / ')||rootName(n)
}
function search(){
 const results=$('#top-results')
 if(!results)return
 const term=desk.find.trim().toLowerCase(),filter=desk.filter,g=desk.doc.graph
 if(!term&&!filter){results.hidden=true;results.replaceChildren();return}
 const test=(...args)=>args.join(' ').toLowerCase().includes(term)
 let found=[]
 if(filter!=='@edges')for(const n of g.nodes){
   if(filter&&n.kind!==filter)continue
   if(test(literal(n),caption(n),rootName(n),n.type,n.detail,device(n)?.model,device(n)?.code,device(n)?.nets[0]?.code))found.push({item:n,id:n.id,desc:breadcrumb(n)+' · '+kind(n.kind)+(n.origin?.line?' · 行 '+n.origin.line:''),priority:term&&simple(n).toLowerCase()===term?0:terminal(n).toLowerCase().includes(term)?1:2})
 }
 if(!filter||filter==='@edges')g.edges.forEach((e,i)=>{
  const net=desk.book?.byLine.get(i)?.net
  if(test(literal(e),net?.title,e.label,e.trace?.net,e.trace?.endpoints,e.trace?.net_record,caption(node(e.from)),caption(node(e.to))))found.push({heading:net?net.title+' · '+net.code:null,item:e.trace?{name:e.trace.net}:e,edge:i,id:e.from,desc:e.trace?rootName(node(e.from))+' · '+e.trace.endpoints:kind(e.kind)+' · '+caption(node(e.from))+' ↔ '+caption(node(e.to)),priority:3})
 })
 if(!filter)(g.rows||[]).forEach((r,i)=>{if(test(...r.cells))found.push({item:{name:r.cells[0]},row:i,desc:r.cells[1],priority:1})})
 found.sort((a,b)=>a.priority-b.priority)
 const page=desk.searchPage,pages=Math.ceil(found.length/24)
 results.innerHTML=`<div class="top-cap"><span>${fmt(found.length)} 个匹配</span><div class="grow"></div>
 ${pages>1?`${X('results-prev','上页','left',page?'':'disabled')}${page+1}/${pages}${X('results-next','下页','right',page+1<pages?'':'disabled')}`:''}</div>`+
 found.slice(page*24,page*24+24).map(v=>`<button class="hit" data-do="top-here" ${data('id',v.id)} ${v.row!=null?data('row',v.row):v.edge!=null?data('edge',v.edge):''} title="${E(literal(v.item)+' · '+v.desc)}"><b class="ellipsis">${E(v.heading||caption(v.item)||v.desc)}</b><small class="ellipsis">${E(v.desc)}</small></button>`).join('')
 results.hidden=false
}
function clearSearch(){
 desk.searchPage=0;desk.find='';desk.filter=''
 $('#top-find').value='';$('#top-filter').value=''
 search()
}
function originButton(n){
 const o=n?.origin,ln=(o?.selectionRange?.start?.line??o?.range?.start?.line??0)+1
 return o?.file?button('source',o.file.split('/').pop()+' · 第 '+ln+' 行','source','top-origin link',data('file',o.file)+' '+data('line',ln)):'<span class="muted">模型库或派生对象</span>'
}
function relation(i){
 const e=desk.doc.graph.edges[i],a=node(e.from),b=node(e.to),net=desk.book?.byLine.get(i)?.net
 const line=(left,n)=>n?`<button data-do="top-here" ${data('id',n.id)} title="${E(literal(n))}">
 <i>${left?'A':'B'}</i><span class="ellipsis">${E(n.kind==='port'&&node(n.parent)?shownName(node(n.parent))+' / ':'')}${E(shownName(n))}</span></button>`:''
 return `<div class="top-relation"><div class="line"><small class="ellipsis" title="${E(e.fqn)}">${E(net?net.title+' · '+net.code:e.trace?.net||simple(e)||e.label||kind(e.kind))}</small>${e.origin?.file?button('source','原文','','link',data('file',e.origin.file)+' '+data('line',(e.origin.range.start.line+1))):''}</div>${line(true,a)}${line(false,b)}
 ${e.trace?button('board-line','归网记录 '+e.trace.net_record+' · 板级接线','board','link trace-route',data('line',e.trace.line)):''}</div>`
}
function renderSelection(){
 const host=$('#top-info'),n=selected(),d=desk.doc,g=d.graph
 if(!host)return
 if(!n){
   host.innerHTML=`<div class="top-cap">${E(labels[d.view]||d.view)}</div><p>${g.rows?.length?'选择表格行，查看声明所在的模型原文。':'此视图没有显示对象。请从视图菜单中选择其他表示方式。'}</p>`
   return
 }
 const key=literal(n).replace(/'/g,''),idx=S.doc.index,t=idx.objects.find(x=>x.key===key),type=({board:'版图',net:'网络',part:'器件',pin:'引脚',tap:'接点'})[device(n)?.role]||kind(n.kind)
 const props=idx.parameters.filter(p=>p.key===key||p.owner===key)
 const edges=linksOf(n.id),children=desk.kids.get(n.id)||[],ePage=desk.linksPage||0
 const edit=(k,title,ic,props='')=>B(k,title,ic,data('id',n.id)+' '+props)
 const canChange=editable()&&n.declaredHere&&n.origin?.file===d.file
 const origin=node(n.parent)
 host.innerHTML=`<div class="top-cap">对象详情<div class="grow"></div>${badge(type)}</div>
 <section class="top-obj"><h2>${E(device(n)?.title||caption(n))}</h2>${desk.book?boardDetail(device(n))+`<details><summary>原始标识</summary><div class="top-path">${E(literal(n))}</div></details>`:`<div class="top-path">${E(literal(n))}</div>`}
 ${originButton(n)}
 ${origin?`<div class="top-parent">所属　${B('here',shownName(origin),'up',data('id',origin.id),'link')}</div>`:''}
 ${n.type?row('类型',E(n.type)):''}
 <div class="top-links">${edit('near','局部图','pin')}${n.fqn?edit('related','关联对象','graph'):''}${t?button('trace','影响','branches','small',data('key',t.key))+button('question-at','询问','assistant','small',data('key',t.key)):''}</div>
 ${canChange?`<div class="top-links changes">${g.palette?.members?.length?edit('add','新增成员','plus'):''}${g.palette?.connections?.length?edit('link','连接','arrow'):''}
 ${edit('rename','改名','edit')}${edit('move','移动','branches')}${edit('delete','删除','close')}</div>`:''}</section>
 ${props.length?`<section class="top-detail"><h3>参数 <small>${props.length}</small></h3>${props.map(p=>`<button class="top-prop" data-do="${writable()&&p.editable&&!d.bound?'edit':'attribute'}" ${data('key',p.key)} title="${E(p.key)}"><span>${E(display(p.key))}</span><b>${E(p.value)} ${E(unit(p))}</b>${I(writable()&&p.editable&&!d.bound?'edit':'right',14)}</button>`).join('')}</section>`:''}
 ${edges.length?`<section class="top-detail"><div class="top-cap">关联关系 <small>${fmt(edges.length)}</small><div class="grow"></div>
 ${edges.length>8?`${X('links-prev','上组','left',ePage?'':'disabled')}${ePage+1}/${Math.ceil(edges.length/8)}${X('links-next','下组','right',(ePage+1)*8<edges.length?'':'disabled')}`:''}</div>
 ${edges.slice(ePage*8,(ePage+1)*8).map(relation).join('')}</section>`:''}
 ${children.length?`<section class="top-detail"><h3>直接成员 <small>${fmt(children.length)}</small></h3>
 ${children.slice(0,10).map(id=>`<button class="top-prop" data-do="top-here" ${data('id',id)} title="${E(literal(node(id)))}"><span class="ellipsis">${E(shownName(node(id)))}</span><small>${E(kind(node(id)?.kind))}</small>${I('right',14)}</button>`).join('')}
 ${children.length>10?B('all-kids','查找全部成员','search',data('id',n.id),'link'):''}</section>`:''}`
 host.scrollTop=0
}
function select(id,center=true,edge){
 const n=node(id)
 if(!n)return
 desk.selected=id;desk.lineIndex=edge;desk.linksPage=edge==null?0:Math.max(0,Math.floor(linksOf(id).indexOf(Number(edge))/8))
 if(!desk.inspect){desk.inspect=true;setWide()}
 if(map){map.mark(id,edge);if(center)map.focus(id)}
 if(frame()){
  if(!shown.nodes.some(t=>t.id===id))switchMode('near',id)
  send({type:'highlight',id})
  if(center)send({type:'nrtsFocus',id})
 }
 renderSelection()
}
function selectRow(i){
 const o=desk.doc.graph.rows?.[i]
 if(!o)return
 const id='row:'+i
 send({type:'highlight',id})
 const el=frame()?.contentDocument?.querySelector('[data-opensysml-row="'+Number(i)+'"]')
 el?.scrollIntoView({block:'center'})
 $('#top-info').innerHTML=`<div class="top-cap">表格记录 · ${Number(i)+1}</div><section class="top-obj"><h2>${E(o.cells[0])}</h2><div class="top-path">${E(o.cells.slice(1).filter(Boolean).join(' · '))}</div>${originButton(o)}</section>`
}
async function savePlacement(m){
 if(desk.mode==='near'){send({type:'revert',message:'局部视图按连接动态排布，请在全图整理布局。'});return}
 if(arranging){send({type:'revert',message:'前一次布局还在保存。'});return}
 const d=desk.doc
 arranging=true;foot()
 try{
  const layout=await api('arrange',{...current(),stamp:d.stamp,seq:d.placement.seq,nodes:m.nodes||[],edges:m.edges||[],reset:!!m.reset})
  if(d!==desk?.doc)return
  d.placement=layout
  if(frame())issue(!!m.reset)
 }catch(e){if(d===desk?.doc)send({type:'revert',message:e.message});throw e}
 finally{arranging=false;if($('#top-foot'))foot()}
}
async function rel(id){
 const x=await api('diagramRelated',{...current(),stamp:desk.doc.stamp,id})
 relatedForm(x,desk.names)
}
function edit(op){
 if(!editable()){
   if(desk.doc.bound){openDialog('此模型与电路原件配对',hint('请通过板级接线预演修改，让原件、模型和证据保持一致。'),button('page','打开板级接线','board','major',data('page','board')));return}
   if(can('branch'))openDialog('建立独立方案后编辑',hint('当前版本受保护，拓扑编辑需要先建立独立方案。'),button('fork','新建独立方案','branches','major'))
   else alertBar('当前账号或版本仅支持查看。',true)
   return
 }
 editForm(op,desk.doc,desk.by)
}
function settings(){
 const d=desk.doc
 openDialog('图面设置',`<div class="stack"><label>图形展开层数<select id="top-depth">${[0,1,2,3,4,5,8,12,16,24,32].map(k=>opt(k,k?k+' 层':'模型默认',d.depth)).join('')}</select></label>
 ${hint('更改展开层数会重新读取模型。整理布局只影响本人在此版本、此文件和此视图中的显示。')}
 ${row('当前视图',E(labels[d.view]||d.view))}${row('手动布局',Object.keys(d.placement.nodes).length+' 个图元，'+Object.keys(d.placement.edges).length+' 条连线')}
 <div>${B('reset','重置本视图个人布局','restore',Object.keys(d.placement.nodes).length||Object.keys(d.placement.edges).length?'':'disabled')}</div>
 <p class="sub">鼠标滚轮缩放，拖动空白处平移。单击图元查看详情。可编辑的方案支持右键修改结构，也可选择两个端点预演连接。</p></div>`,
 button('close','取消')+B('depth','应用设置','check','','major'))
}
function exportPicture(){
 const svg=frame()?.contentDocument?.querySelector('#diagram svg')
 if(map){map.download();return}
 if(!svg)throw new Error('请先选择一个可绘制的图形视图。')
 // Standalone SVG, with only the geometry and presentation properties from this drawing.
 const clone=svg.cloneNode(true),aa=[svg,...svg.querySelectorAll('*')],bb=[clone,...clone.querySelectorAll('*')]
 for(const [i,a] of aa.entries()){
   const c=a.ownerDocument.defaultView.getComputedStyle(a),target=bb[i]
   for(const prop of ['fill','stroke','stroke-width','stroke-dasharray','font-family','font-size','font-weight','color','opacity','text-anchor','paint-order','dominant-baseline','stroke-linejoin','stroke-linecap'])target.style[prop]=c.getPropertyValue(prop)
 }
 clone.querySelectorAll('.edge-handles,.segment,.waypoint,script,foreignObject').forEach(e=>e.remove())
 const dims=svg.viewBox.baseVal
 if(dims.width&&dims.height){clone.style.width='';clone.style.height='';clone.setAttribute('width',dims.width);clone.setAttribute('height',dims.height)}
 clone.style.backgroundColor='#f6f8f7'
 const link=document.createElement('a'),url=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(clone)],{type:'image/svg+xml'}))
 link.href=url;link.download=desk.doc.file.split('/').pop()+'-'+ver(S.r)+'-拓扑.svg'
 link.click();setTimeout(()=>URL.revokeObjectURL(url),2000)
}
export function actions(preview){
 return {
  'top-related':({id})=>rel(id),
  'top-preview':()=>preview('diagram',{stamp:desk.doc.stamp,operations:[editRequest()]}),
  'top-export':exportPicture,
  'top-reset':async()=>{closeDialog();if(desk.mode!=='whole')switchMode('whole');await savePlacement({reset:true})}
 }
}
export function direct(op,x){
 if(!op.startsWith('top-')||!desk)return false
 try{
  switch(op.slice(4)){
   case 'here':
    closeDialog()
    clearSearch()
    if(x.row!=null)selectRow(Number(x.row))
    else select(x.id,true,x.edge)
    break
   case 'clear':clearSearch();break
   case 'structure':if(structured())switchMode('structure');break
   case 'whole':switchMode('whole');break
   case 'near':switchMode('near',x.id||desk.selected);break
   case 'next':switchMode('near',desk.anchor,desk.page+1);break
   case 'prev':switchMode('near',desk.anchor,Math.max(0,desk.page-1));break
   case 'links-prev':desk.linksPage=Math.max(0,desk.linksPage-1);renderSelection();break
   case 'links-next':desk.linksPage=(desk.linksPage||0)+1;renderSelection();break
   case 'results-prev':case 'results-next':desk.searchPage+=op==='top-results-prev'?-1:1;search();$('#top-results').scrollTop=0;break
   case 'all-kids':clearSearch();desk.find=literal(node(x.id))+'::';$('#top-find').value=desk.find;search();break
   case 'add':edit({kind:'addMember',owner:x.id});break
   case 'link':edit({kind:'addConnection',from:x.id});break
   case 'rename':case 'delete':case 'move':edit({kind:op.slice(4),id:x.id});break
   case 'view-options':settings();break
   case 'depth':{const depth=Number($('#top-depth').value);closeDialog();if(depth!==desk.doc.depth)switchView({depth});break}
   case 'in':case 'out':map?.zoom(op==='top-in'?1.35:1/1.35);break
   case 'fit':map?.fit();break
   case 'wide':desk.wide=!desk.wide;setWide();break
   case 'inspect':desk.inspect=!desk.inspect;setWide();break
   default:return false
  }
 }catch(e){showError(e)}
 return true
}
window.addEventListener('message',e=>{
 if(e.origin!==location.origin||!desk||S.page!=='topology'||!frame()||e.source!==frame().contentWindow||!e.data?.nrtsPanel)return
 const m=e.data.payload
 if(!m||m.drawn!=null&&m.drawn!==drawn)return
 try{
  switch(m.type){
   case 'ready':issue(!desk.viewstate?.viewport);break
   case 'viewport':desk.viewstate={viewport:m.viewport,hidden:m.hidden,followFit:m.followFit};break
   case 'failed':alertBar('图形面板未能完成绘制。'+String(m.message).slice(0,130),true);break
   case 'pick':if(!S.busy)switchView({view:m.view});break
   case 'reveal':select(m.id,false);break
   case 'revealRow':selectRow(m.row);break
   case 'related':select(m.id,false);work('正在定位关联对象',()=>rel(m.id));break
   case 'edit':if(!S.busy)edit(m.action);break
   case 'reparent':send({type:'revert'});if(!S.busy)edit({kind:'move',id:m.id,owner:m.owner});break
   case 'place':if(!S.busy)savePlacement(m).catch(showError);else send({type:'revert'});break
  }
 }catch(err){showError(err)}
})

