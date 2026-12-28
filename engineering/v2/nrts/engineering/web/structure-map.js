// A containment view over the actual graph. Ids refer to occurrences in this
// projection. Repeated definitions retain each instance's ancestry.
import {S,E,fmt,data,I} from './ui.js'
import {unit} from './graph.js'

export function structureMap(mount,d,short,kind,select,near) {
 const nodes=d.doc.graph.nodes,by=d.by,kids=id=>d.kids.get(id)||[]
 const roots=nodes.filter(n=>!by.has(n.parent))
 const order=new Map(nodes.map((n,i)=>[n.id,i])),weight=new Map()
 const count=id=>d.adj.get(id)?.length||0
 const area=n=>weight.get(n.id)||1
 const cmp=(a,b)=>area(b)-area(a)||count(b.id)-count(a.id)||order.get(a.id)-order.get(b.id)
 for(const n of nodes){
   let parent=n,seen=new Set()
   while(parent&&!seen.has(parent.id)){
     seen.add(parent.id)
     weight.set(parent.id,1+(weight.get(parent.id)||0))
     parent=by.get(parent.parent)
   }
 }
 roots.sort(cmp)
 const values=new Map()
 for(const p of S.doc.index?.parameters||[]){
   if(p.ambiguous||!p.key)continue
   values.set(p.key,values.has(p.key)?null:p)
 }
 const initial=by.get(d.selected)||roots[0],query=d.directory||''
 let chosen=initial?.id,filter=query,root=null,lastBase=null,offset=0,group='',destroyed=false
 const pageSize=10
 const label=n=>kind(n.kind)==='abstract part def'?'抽象部件定义':kind(n.kind)
 const chain=id=>{
   const list=[],seen=new Set()
   let n=by.get(id)
   while(n&&!seen.has(n.id)){seen.add(n.id);list.unshift(n);n=by.get(n.parent)}
   return list
 }
 const at=n=>n.origin?.selectionRange?.start?.line??n.origin?.range?.start?.line
 const escaped=(s,max)=>E(String(s??'').length>max?String(s).slice(0,max-1)+'…':s)
 const inView=n=>!filter||[short(n),n.fqn,label(n)].join(' ').toLowerCase().includes(filter.trim().toLowerCase())
 const attrs=n=>[data('occurrence',n.id),`title="${E(n.fqn||n.name||n.id)}"`].join(' ')
 const showDir=focus=>{
   const list=roots.filter(inView)
   const prev=dir.scrollTop
   dir.innerHTML=list.map(n=>`<button type="button" ${attrs(n)} class="atlas-option ${n.id===root?.id?'current':''}">
      <span class="ellipsis">${E(short(n))}</span>
      <small>${E(label(n))}　·　${fmt(area(n))} 图元${count(n.id)?'　·　'+fmt(count(n.id))+' 关系':''}</small>
      <i style="width:${Math.max(3,Math.round(100*area(n)/area(roots[0])))}%"></i></button>`).join('')||'<p class="caption pad">未找到顶层名称。可用右侧搜索查找下层成员。</p>'
   dir.scrollTop=prev
   if(focus)dir.querySelector('.current')?.scrollIntoView({block:'nearest',inline:'nearest'})
   size.textContent=list.length+' / '+roots.length
 }
 mount.innerHTML=`<div class="atlas"><aside class="atlas-directory">
 <header><div class="line"><b>顶层对象</b><small id="atlas-size"></small></div>
 <label class="atlas-query">${I('search',14)}<input id="atlas-find" placeholder="筛选顶层名称" aria-label="筛选顶层名称" value="${E(filter)}"></label></header>
 <div id="atlas-roots"></div></aside>
 <div class="atlas-body"><div id="atlas-crumbs"></div><div id="atlas-title"></div>
 <div id="atlas-chart"></div><div id="atlas-pages"></div></div></div>`
 const get=s=>mount.querySelector(s),dir=get('#atlas-roots'),size=get('#atlas-size'),chart=get('#atlas-chart')
 function draw(reveal=true){
   if(destroyed)return
   const n=by.get(chosen)||roots[0]
   if(!n)return
   const base=kids(n.id).length?n:(by.get(n.parent)||n),parents=chain(base.id)
   root=parents[0]||n
   if(reveal&&filter&&!inView(root)){filter='';get('#atlas-find').value='';d.directory=''}
   showDir(reveal)
   const all=kids(base.id).map(x=>by.get(x)).filter(Boolean).sort(cmp)
   if(base.id!==lastBase){group='';offset=0}
   lastBase=base.id
   if(reveal&&n!==base&&group&&n.kind!==group)group=''
   const items=group?all.filter(p=>p.kind===group):all
   if(reveal&&n!==base)offset=pageSize*Math.floor(Math.max(0,items.findIndex(a=>a.id===n.id))/pageSize)
   if(offset>=items.length)offset=0
   const page=items.slice(offset,offset+pageSize)
   const current=items.length?Math.floor(offset/pageSize)+1:0,num=Math.ceil(items.length/pageSize)
   get('#atlas-crumbs').innerHTML=parents.map(p=>`<button type="button" class="link" ${attrs(p)}>${E(short(p))}</button>`).join(I('right',12))
   get('#atlas-crumbs').scrollLeft=get('#atlas-crumbs').scrollWidth
   const types=[...new Set(all.map(c=>c.kind))]
   get('#atlas-title').innerHTML=`<div><div class="atlas-type">${E(label(base))}　/　${fmt(area(base))} 个图元　·　${fmt(count(base.id))} 条相关关系</div>
   <h2 title="${E(base.fqn)}">${E(short(base))}</h2></div>
   <button class="small major" type="button" data-atlas-open="${E(base.id)}">${I('pin',14)} 查看局部图</button>`
   const pages=get('#atlas-pages')
   pages.innerHTML=`<select aria-label="筛选直接成员" id="atlas-kind"><option value="">全部成员（${all.length}）</option>
   ${types.map(t=>`<option value="${E(t)}" ${t===group?'selected':''}>${E(label({kind:t}))}（${all.filter(c=>c.kind===t).length}）</option>`).join('')}</select>
   <span class="grow">层级线表示成员归属</span>
   <button class="small" type="button" aria-label="上一组成员" data-atlas-shift="-1" ${offset?'':'disabled'}>${I('left',14)}</button>${current} / ${num}
   <button class="small" type="button" aria-label="下一组成员" data-atlas-shift="1" ${offset+pageSize<items.length?'':'disabled'}>${I('right',14)}</button>`
   get('#atlas-kind').onchange=e=>{group=e.target.value;offset=0;draw(false)}
   const height=76+Math.max(1,page.length)*66,mid=52
   const face=(item,y)=>{
     const active=item.id===chosen,inner=kids(item.id).length,ln=at(item)
     const att=values.get(item.fqn?.replaceAll("'",""))
     const meta=[label(item),Number.isInteger(ln)?'声明第 '+(ln+1)+' 行':'',inner?fmt(inner)+' 个成员':'',count(item.id)?fmt(count(item.id))+' 条关系':''].filter(Boolean).join('　·　')
     const info=att&&att.value!=null?'声明 '+att.value+' '+(unit(att)||''):inner?'展开成员　›':'查看详情'
     return `<path d="M30 ${y+26}h26" stroke="${active?'#946d0b':'#748985'}" stroke-width="${active?2:1.5}"/>
     <g role="button" tabindex="0" data-occurrence="${E(item.id)}" aria-label="${E(short(item)+' '+meta)}">
     <title>${E((item.fqn||item.name)+' · '+meta+' · '+info)}</title>
     <rect x="55" y="${y}" width="553" height="54" rx="3" fill="${active?'#fff0bc':'white'}" stroke="${active?'#946d0b':'#b4c2be'}"/>
     <rect x="55" y="${y}" width="5" height="54" fill="${active?'#d6a721':inner?'#244543':att?'#5b7ca6':'#b6c5c1'}"/>
     <text x="74" y="${y+21}" font-size="14" font-weight="600">${escaped(short(item),38)}</text>
     <text x="74" y="${y+41}" fill="#536463" font-size="12">${escaped(meta,52)}</text>
     <text x="594" y="${y+30}" fill="${inner?'#254c42':'#425b71'}" text-anchor="end" font-size="12" font-weight="600">${escaped(info,20)}</text></g>`
   }
   chart.innerHTML=`<svg aria-label="${E(short(base))} 的直接成员" role="group" width="628" height="${height}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 628 ${height}" font-family="Segoe UI,Microsoft YaHei,sans-serif" fill="#202c31">
   <rect width="628" height="${height}" fill="#f5f7f6"/>
   ${page.length?`<path d="M30 ${mid}V${74+26+(page.length-1)*66}" stroke="#748985" stroke-width="1.5"/>`:''}
   <g role="button" tabindex="0" data-occurrence="${E(base.id)}" aria-label="${E(short(base))}">
   <rect x="13" y="12" width="595" height="42" rx="3" fill="#22292c"/>
   <rect x="13" y="12" width="5" height="42" fill="#f3c642"/>
   <text x="29" y="38" fill="white" font-size="14" font-weight="600">${escaped(short(base),42)}</text>
   <text x="594" y="38" fill="#ffdb75" text-anchor="end" font-size="12">直属成员 ${all.length}　·　${current} / ${num} 组</text></g>
   ${page.length?page.map((p,i)=>face(p,74+i*66)).join(''):'<text x="24" y="97" font-size="14">当前视图未展开直接成员。请查看相关对象或其他视图。</text>'}</svg>`
   chart.scrollTop=0
   if(reveal&&chosen!==base.id){
     const pos=page.findIndex(p=>p.id===chosen)
     if(pos>=0)chart.scrollTop=Math.max(0,100+pos*66-chart.clientHeight*.43)
   }
 }
 const host=get('.atlas')
 host.onclick=e=>{
   const o=e.target.closest('[data-occurrence],[data-atlas-shift],[data-atlas-open]')?.dataset
   if(!o)return
   if(o.occurrence)select(o.occurrence)
   else if(o.atlasOpen){select(o.atlasOpen);near(o.atlasOpen)}
   else if(o.atlasShift){offset+=Number(o.atlasShift)*pageSize;draw(false)}
 }
 host.onkeydown=e=>{
   if((e.key===' '||e.key==='Enter')&&e.target.matches('g[data-occurrence]')){
     e.preventDefault();select(e.target.dataset.occurrence)
     chart.querySelector('g[tabindex]')?.focus({preventScroll:true})
   }
 }
 get('#atlas-find').oninput=e=>{filter=e.target.value;d.directory=filter;showDir(false)}
 draw(true)
 return {mark(id){chosen=id;draw(true)},focus(){},dispose(){destroyed=true},
   download(){
     const picture=chart.querySelector('svg')
     if(!picture)return
     const url=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(picture)],{type:'image/svg+xml'}))
     const link=document.createElement('a')
     link.href=url;link.download='层级图-'+short(by.get(lastBase)).replace(/[^\w\u4e00-\u9fff-]/g,'_')+'-'+(1+Math.floor(offset/pageSize))+'.svg'
     link.click();setTimeout(()=>URL.revokeObjectURL(url),2000)
   }}
}

