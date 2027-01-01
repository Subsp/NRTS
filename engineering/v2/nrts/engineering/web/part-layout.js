// The layout consumes exact endpoints from the OpenSysML view and the
// version index. If an occurrence is missing or not unique, keep the
// upstream diagram. Coordinates never generate new model relationships.
export function linkedParts(g,model,folded=new Set()){
 if(g.form!=='mermaid'||!g.edges.length||g.edges.length>64)return
 const visible=g.nodes.filter(n=>n.kind==='part'||n.kind==='port')
 if(visible.some(n=>!n.fqn)||new Set(visible.map(n=>n.fqn)).size!==visible.length)return
 if(new Set(g.nodes.map(n=>n.id)).size!==g.nodes.length||new Set(g.edges.map(e=>e.fqn)).size!==g.edges.length)return
 if(g.nodes.some(n=>n.kind==='part'&&n.parent))return groupedParts(g,model,folded)
 const by=new Map(g.nodes.map(n=>[n.id,n]))
 const parts=g.nodes.filter(n=>n.kind==='part'&&!n.parent)
 if(parts.length<2||parts.length>18||parts.some(n=>!model.objects.has(n.fqn)))return
 const cards=new Map(parts.map(n=>[n.id,{n,west:[],east:[],links:[],level:-1}]))
 const edges=[]
 for(const [i,e] of g.edges.entries()){
  const from=by.get(e.from),to=by.get(e.to)
  if(!from||!to||from.kind!=='port'||to.kind!=='port')return
  const a=cards.get(from.parent),b=cards.get(to.parent),wire=model.wireByKey.get(e.fqn)
  if(!a||!b||a===b||!wire||wire.a.key!==from.fqn||wire.b.key!==to.fqn)return
  if(wire.a.owner!==a.n.fqn||wire.b.owner!==b.n.fqn)return
  a.links.push(b);b.links.push(a)
  edges.push({i,wire,from,to,a,b})
 }
 if(g.nodes.some(n=>n.kind==='part'&&n.parent||n.kind==='port'&&!cards.has(n.parent)))return
 const layers=[]
 for(const start of cards.values()){
  if(start.level!==-1)continue
  const q=[start]
  start.level=0
  for(const card of q){
   ;(layers[card.level]??=[]).push(card)
   for(const adjacent of card.links)if(adjacent.level===-1){
    adjacent.level=card.level+1;q.push(adjacent)
   }
  }
 }
 for(const e of edges){
  if(e.a.level===e.b.level)return
  const ab=e.a.level<e.b.level
  e.left=ab?e.a:e.b;e.right=ab?e.b:e.a
  e.l=ab?e.from:e.to;e.r=ab?e.to:e.from
  if(!e.left.east.includes(e.l))e.left.east.push(e.l)
  if(!e.right.west.includes(e.r))e.right.west.push(e.r)
 }
 const w=228,dx=136,dy=44
 for(const c of cards.values()){
  c.free=g.nodes.filter(n=>n.parent===c.n.id&&n.kind==='port'&&!c.west.includes(n)&&!c.east.includes(n))
  c.params=[...model.params.values()].filter(p=>p.owner===c.n.fqn)
  c.rules=model.inRules.get(c.n.fqn)||[]
  c.bad=c.rules.filter(x=>x.rule.status!=='holds')
  c.rows=Math.max(1,c.east.length,c.west.length)
  c.height=48+Math.max(74,c.rows*35+12)+(c.params.length?Math.min(4,c.params.length)*28+16:0)+(c.free.length?30:0)
  c.x=42+(w+dx)*c.level
 }
 const measure=layer=>layer.reduce((s,c)=>s+c.height,0)+(layer.length-1)*dy
 const singleRow=layers.every(layer=>layer.length===1)
 const baseline=Math.max(...[...cards.values()].map(c=>Math.max(74,c.rows*35+12)))/2
 const span=Math.max(...layers.map(measure))
 const width=84+w*layers.length+dx*(layers.length-1),height=Math.max(...layers.map(layer=>measure(layer)+(singleRow?baseline-Math.max(74,layer[0].rows*35+12)/2:0)))+128
 for(const layer of layers){
  let y=76+(singleRow?baseline-Math.max(74,layer[0].rows*35+12)/2:(span-measure(layer))/2)
  for(const c of layer){
   c.y=y;y+=c.height+dy
   c.portY=(side,n)=>c.y+44+Math.max(74,c.rows*35+12)/2+(side.indexOf(n)-(side.length-1)/2)*35
  }
 }
 return {width,height,w,dx,edges,cards}
}

// One column per declared subsystem. Ungrouped parts stay in a separate
// row. Paths use spaces between columns and a channel above that row.
// Folding suppresses only internal edges and retains external port ids.
function groupedParts(g,model,folded){
 const all=g.nodes.filter(n=>n.kind==='part'),parts=new Map(all.map(n=>[n.id,n]))
 const parents=new Set(all.map(n=>n.parent).filter(Boolean))
 if(!parents.size||parents.size>5||all.length-parents.size>18)return
 for(const n of all){
  if(!model.objects.has(n.fqn)||n.parent&&(!parts.has(n.parent)||parents.has(n.id)))return
 }
 const groups=all.filter(n=>parents.has(n.id)).map((n,i)=>({n,i,folded:folded.has(n.fqn),members:[],hidden:0}))
 const parentOf=new Map(groups.map(x=>[x.n.id,x]))
 const by=new Map(g.nodes.map(n=>[n.id,n]))
 if(g.nodes.some(n=>['port','attribute'].includes(n.kind)&&(!parts.has(n.parent)||parents.has(n.parent))))return
 const cards=new Map(),bottom=[],owners=new Map()
 const card=(n,group)=>{
  const c={n,group,west:[],east:[],north:[],south:[],fold:group?.folded}
  cards.set(n.id,c)
  if(group)group.members.push(c)
  else bottom.push(c)
  return c
 }
 for(const n of all){
  if(parents.has(n.id))continue
  const group=parentOf.get(n.parent)
  if(!group&&n.parent)return
  const c=group?.folded?(group.members[0]||card(group.n,group)):card(n,group)
  owners.set(n.id,c)
 }
 if(bottom.length>5||!groups.every(x=>x.members.length))return
 const edges=[],buses=[],rails=new Map(),between=new Map()
 function hook(c,n,side){
  if(!c[side].includes(n))c[side].push(n)
  return {c,n,side}
 }
 function gutter(map,id,edge){
  if(!map.has(id))map.set(id,[])
  const list=map.get(id)
  list.push(edge)
  edge.track=list
 }
 for(const [i,source] of g.edges.entries()){
  const from=by.get(source.from),to=by.get(source.to),wire=model.wireByKey.get(source.fqn)
  if(!wire||from?.kind!=='port'||to?.kind!=='port'||wire.a.key!==from.fqn||wire.b.key!==to.fqn)return
  const a=owners.get(from.parent),b=owners.get(to.parent)
  if(!a||!b||wire.a.owner!==parts.get(from.parent).fqn||wire.b.owner!==parts.get(to.parent).fqn)return
  if(a===b&&a.fold){a.group.hidden++;continue}
  if(a===b)return
  const e={i,wire,from,to,a,b}
  edges.push(e)
  if(a.group&&a.group===b.group){
   const layer=a.group.members,diff=layer.indexOf(b)-layer.indexOf(a)
   if(Math.abs(diff)!==1)return
   e.kind='column';e.start=hook(a,from,diff>0?'south':'north');e.end=hook(b,to,diff>0?'north':'south')
  }else if(a.group&&b.group&&Math.abs(a.group.i-b.group.i)===1){
   const forward=a.group.i<b.group.i
   e.kind='across';e.start=hook(a,from,forward?'east':'west');e.end=hook(b,to,forward?'west':'east')
   gutter(between,Math.min(a.group.i,b.group.i),e)
  }else{
   // A rail is allocated independently on each side of a long edge.
   e.kind='bus'
   const end=(c,n)=>{
    if(!c.group)return hook(c,n,'north')
    const p=hook(c,n,'west')
    gutter(rails,c.group.i,p)
    return p
   }
   e.start=end(a,from);e.end=end(b,to)
   buses.push(e)
  }
 }
 const w=220,margin=46,dy=53,dx=110
 for(const c of cards.values()){
  const used=new Set([...c.north,...c.south,...c.west,...c.east])
  if(c.north.length>4||c.south.length>4)return
  c.free=g.nodes.filter(n=>n.parent===c.n.id&&n.kind==='port'&&!used.has(n))
  c.params=[...model.params.values()].filter(p=>p.owner===c.n.fqn)
  c.rules=model.inRules.get(c.n.fqn)||[]
  c.bad=c.rules.filter(x=>x.rule.status!=='holds')
  c.rows=Math.max(c.east.length,c.west.length)
  c.body=Math.max(0,c.rows*25+(c.rows?8:0))
  c.height=42+c.body+Math.min(3,c.params.length)*24+(c.free.length?23:0)+(c.fold?24:0)
  c.xy=(side,n)=>{
   const arr=c[side],slot=arr.indexOf(n)-(arr.length-1)/2
   if(side==='west'||side==='east')return [c.x+(side==='east'?w:0),c.y+37+c.body/2+slot*25]
   return [c.x+w/2+slot*44,c.y+(side==='south'?c.height:0)]
  }
 }
 if([...rails.values()].some(list=>list.length>5))return
 const width=Math.max(groups.length*w+(groups.length-1)*dx,bottom.length*w+(bottom.length-1)*45)+margin*2
 const sizes=groups.map(col=>col.members.reduce((h,c)=>h+c.height,0)+(col.members.length-1)*dy)
 const tallest=Math.max(...sizes,130)
 for(const group of groups){
  const {members,i}=group
  const x=(width-(groups.length*w+(groups.length-1)*dx))/2+i*(w+dx)
  const top=99
  const extra=members.length===1?0:Math.min(40,(tallest-sizes[i])/(members.length-1))
  let y=top+(tallest-sizes[i]-extra*(members.length-1))/2
  for(const c of members){c.x=x;c.y=y;y+=c.height+dy+extra}
  Object.assign(group,{x:x-13,y:60,w:w+26,h:tallest+56})
 }
 const channel=99+tallest+34,lower=channel+buses.length*12+24
 const gap=bottom.length?Math.max(40,(width-bottom.length*w)/(bottom.length+1)):0
 bottom.forEach((c,i)=>{c.x=gap+(w+gap)*i;c.y=lower})
 const height=lower+Math.max(0,...bottom.map(c=>c.height))+38
 function point(p){return p.c.xy(p.side,p.n)}
 function track(p){return p.track.indexOf(p)}
 for(const e of edges){
  const [x,y]=point(e.start),[u,v]=point(e.end)
  let path=[[x,y]],label=null
  if(e.kind==='column'){
   const mid=(y+v)/2
   if(x!==u)path.push([x,mid],[u,mid])
   else if(e.start.c[e.start.side].length===1)label=[x+9,mid+3,'start']
  }else if(e.kind==='across'){
   const r=(track(e)+1)/(e.track.length+1),at=Math.min(x,u)+26+(dx-52)*r
   if(y!==v)path.push([at,y],[at,v])
   if(Math.abs(y-v)<12&&e.track.length===1)label=[(x+u)/2,(y+v)/2-10,'middle']
  }else{
   const r=channel+buses.indexOf(e)*12
   const rail=(p,x,y)=>p.track?[[x-20-track(p)*6,y],[x-20-track(p)*6,r]]:[[x,r]]
   path.push(...rail(e.start,x,y),...rail(e.end,u,v).reverse())
  }
  path.push([u,v])
  e.path=path;e.label=label
 }
 return {width,height,w,dx,edges,cards,groups,owners,count:owners.size,connections:g.edges.length}
}
