/*
 * Revision-local views of the OpenSysML index. A path through a typed part
 * can include a port declared elsewhere. Retain the use path and its source
 * location instead of joining by the short port name.
 */
const single = new WeakMap()
const isRequirement = obj => ['requirement','requirement_def','RequirementDefinition','RequirementUsage'].includes(obj?.kind)
const isAction = obj => ['action','action_def','ActionDefinition','ActionUsage','PerformActionUsage'].includes(obj?.kind)
const isPort = obj => ['port','PortUsage'].includes(obj?.kind)
const isPart = obj => ['part','PartUsage','part_def','PartDefinition'].includes(obj?.kind)
const isWire = rel => ['connection','interface','flow','binding'].includes(rel.kind)
const title = key => (key||'').split('::').pop()
const identifier = s => /^(?:[\p{L}_][\p{L}\p{N}_]*|'[-\p{L}\p{N}_ .()（）、，。]+')$/u.test(s)
const valueKeys = rule => [...new Set([rule.key,rule.other,...(rule.parts||rule.terms||[]).map(v=>v.key)].filter(Boolean))]
const orderNames = new Intl.Collator('zh-CN',{numeric:true})
function push(map,key,value){
 if(!key)return
 if(!map.has(key))map.set(key,[])
 map.get(key).push(value)
}
function uniqueIndex(items){
 const by=new Map(),duplicates=new Set()
 for(const obj of items){
  if(!obj.key||obj.ambiguous||by.has(obj.key))duplicates.add(obj.key)
  else by.set(obj.key,obj)
 }
 for(const key of duplicates)by.delete(key)
 return by
}
function buildIndex(doc){
 if(single.has(doc))return single.get(doc)
 const idx=doc.index,objects=uniqueIndex(idx.objects),params=uniqueIndex(idx.parameters)
 const children=new Map(),ports=new Map(),neighbors=new Map(),uses=new Map(),touches=new Map(),inRules=new Map()
 const wireByKey=new Map(),identityCount=new Map()
 for(const rel of idx.links)identityCount.set(rel.key,(identityCount.get(rel.key)||0)+1)
 const connected=new Map(),parts=new Set(),wires=[],missing=[],ruleList=doc.revision.summary.rules||[]
 for(const o of objects.values()){
  push(children,o.owner,o)
  if(isPart(o))parts.add(o.key)
  if(isPort(o))push(ports,o.owner,o)
 }
 const endpoint=(rel,side)=>{
  const key=rel[side],path=rel[side+'Path']?.length?rel[side+'Path']:[key],leaf=objects.get(key)
  if(!leaf||path.at(-1)!==key||path.some(k=>!objects.has(k)))return null
  let owner=path.length>1?path[0]:isPort(leaf)?leaf.owner:key
  if(!objects.has(owner))return null
  return {key,path,owner,leaf,caption:path.length>1?path.slice(1).map(title).join('.'):title(key)}
 }
 for(const rel of idx.links){
  if(rel.ambiguous||!rel.key||identityCount.get(rel.key)!==1){missing.push(rel);continue}
  const a=endpoint(rel,'source'),b=endpoint(rel,'target')
  if(!a||!b){missing.push(rel);continue}
  const keys=[...new Set([...a.path,...b.path])]
  for(const k of keys)push(touches,k,rel)
  if(!isWire(rel))continue
  // Skip a common context (e.g. system.a.out and system.b.in).
  // Do not collapse two ports on one part into two fictitious parts.
  let common=0
  while(common<Math.min(a.path.length,b.path.length)-1&&a.path[common]===b.path[common])common++
  if(common&&a.path[common]!==b.path[common]){
   for(const e of [a,b]){
    const candidate=objects.get(e.path[common])
    if(!isPart(candidate))continue
    e.owner=candidate.key
    e.caption=e.path.slice(common+1).map(title).join('.')||title(e.key)
   }
  }
  // Also let a user inspect the precise parts inside distinct containers.
  // Only descend along actual containment. A typed use may resolve to a
  // declaration in another namespace and must keep the instance as owner.
  const local=e=>e.path.length>2&&isPort(e.leaf)&&
   e.path.every((k,i)=>(i===e.path.length-1||isPart(objects.get(k)))&&(!i||objects.get(k).owner===e.path[i-1]))
  const upper=[{...a},{...b}]
  for(const e of [a,b])if(local(e)){
   e.owner=e.leaf.owner;e.caption=title(e.key)
  }
  const wire={rel,a,b}
  wireByKey.set(rel.key,wire)
  wires.push(wire)
  for(const e of [a,b])push(uses,e.key,wire)
  function connect(u,v,aggregate=false){
   if(u.owner===v.owner)return
   for(const [left,right] of [[u,v],[v,u]]){
    parts.add(left.owner)
    if(!connected.has(left.owner))connected.set(left.owner,new Map())
    push(connected.get(left.owner),right.owner,{rel,left,right,reversed:left===v,aggregate})
   }
  }
  connect(a,b)
  if(upper[0].owner!==a.owner||upper[1].owner!==b.owner)connect(...upper,true)
 }
 for(const dep of idx.dependencies||[]){
  if(!objects.has(dep.source)||!objects.has(dep.target))continue
  push(neighbors,dep.source,{...dep,peer:dep.target})
  if(dep.source!==dep.target)push(neighbors,dep.target,{...dep,peer:dep.source})
 }
 const rules=ruleList.map((rule,id)=>{
  const keys=valueKeys(rule),owners=[...new Set(keys.map(k=>params.get(k)?.owner||objects.get(k)?.owner).filter(Boolean))]
  const item={id,rule,keys,owners}
  for(const key of new Set([...keys,...owners]))push(inRules,key,item)
  return item
 })
 const byName=(a,b)=>orderNames.compare(title(a),title(b))||orderNames.compare(a,b)
 const choices=[...parts].sort((a,b)=>Number(connected.has(b))-Number(connected.has(a))||byName(a,b))
 const result={objects,params,children,ports,neighbors,uses,touches,inRules,connected,choices,wires,wireByKey,rules,missing,
  requirements:[...objects.values()].filter(isRequirement),actions:[...objects.values()].filter(isAction)}
 single.set(doc,result)
 return result
}
// A parameter check belongs to its owners. With parallel connections it
// cannot identify a particular port pair. Leave the check on both cards.
function wireFinding(model,wire){
 const {a,b}=wire,links=model.connected.get(a.owner)?.get(b.owner)
 if(links?.length!==1||links[0].aggregate||links[0].rel.key!==wire.rel.key)return
 return model.inRules.get(a.owner)?.find(v=>v.rule.status!=='holds'&&v.owners.length===2&&v.owners.includes(b.owner)&&v.keys.length===2&&v.rule.other)
}
function pairOf(model,left,right){
 const owner=k=>model.connected.has(k)?k:isPort(model.objects.get(k))?model.objects.get(k).owner:k
 left=owner(left);right=owner(right)
 if(!model.choices.includes(left))left=model.choices[0]
 if(!model.choices.includes(right)||right===left)right=model.connected.get(left)?.keys().next().value||model.choices.find(k=>k!==left)
 return {left,right,rows:model.connected.get(left)?.get(right)||[]}
}
// Breadth first over resolved object adjacencies only. This is not a
// directional signal, a through-connection inside a part, or a copper path.
function objectPath(model,start,end){
 if(!start||!end||start===end||!model.connected.has(start)||!model.connected.has(end))return []
 const back=new Map([[start,null]]),queue=[start]
 for(let i=0;i<queue.length;i++){
  const from=queue[i]
  for(const [to,links] of model.connected.get(from)||[]){
   const rows=links.filter(w=>!w.aggregate)
   if(!rows.length||back.has(to))continue
   back.set(to,{from,to,rows})
   if(to===end){
    const steps=[]
    for(let at=end;at!==start;at=back.get(at).from)steps.push(back.get(at))
    return steps.reverse()
   }
   queue.push(to)
  }
 }
 return []
}
// Only offer a narrow, reversible form of named_connections._located.
// Unsupported paths stay inspectable. The existing source preview validates
// file digest, revision, privileges and the full candidate model on the host.
function replaceable(model,wire){
 const {rel,left,right}=wire
 const direct=e=>e.path.length>=2&&e.owner===e.path.at(-2)&&e.key===e.path.at(-1)&&
  e.path.every((k,i)=>{
   const o=model.objects.get(k)
   const owner=i?e.path[i-1]:rel.owner
   return o?.owner===owner&&k===owner+'::'+title(k)&&identifier(title(k))&&
    (i===e.path.length-1?isPort(o):isPart(o))
  })
 return !wire.aggregate&&rel.metaclass==='ConnectionUsage'&&rel.kind==='connection'&&identifier(rel.name)&&
  rel.key===rel.owner+'::'+rel.name&&model.objects.has(rel.key)&&
  (model.touches.get(left.key)||[]).filter(v=>v.key===rel.key).length===1&&
  [left,right].every(direct)
}
function reviseLine(model,wire,port,source){
 const {rel,left,right,reversed}=wire
 if(!replaceable(model,wire)||source.name!==rel.file||!source.sha)throw new Error('当前关系没有可安全替换的单行声明。')
 const obj=model.objects.get(port)
 if(!isPort(obj)||obj.owner!==right.owner||obj.key!==right.owner+'::'+title(port)||!identifier(title(port))||port===right.key)
  throw new Error('请选择同一对象上的另一个具名端口。')
 if((model.uses.get(port)||[]).length)throw new Error('此端口已有连接，请先核对现有接线。')
 const lines=source.text.split(/\r\n|\n|\r/),idx=rel.line-1,line=lines[idx]
 const path=e=>e.path.map(title).join('.')
 const quote=s=>s.replace(/[.*+?^$(){}|[\]\\]/g,'\\$&')
 const start=quote(path(reversed?right:left)),end=quote(path(reversed?left:right))
 const pattern=new RegExp('^([ \\t]*connection[ \\t]+)('+quote(rel.name)+')([ \\t]+connect[ \\t]+)('+start+')([ \\t]+to[ \\t]+)('+end+')([ \\t]*;[ \\t]*)$','u')
 const m=line?.match(pattern)
 if(!m)
  throw new Error('声明与当前索引不完全匹配。请查看模型原文，未发起修改。')
 if(source.text.includes('\r')&&(!source.text.includes('\r\n')||/[\r\n]/.test(source.text.replaceAll('\r\n',''))))
  throw new Error('该文件使用特殊或混合换行，请改用原文编辑。')
 m[reversed?4:6]=[...right.path.slice(0,-1),port].map(title).join('.')
 lines[idx]=m.slice(1).join('')
 return {name:source.name,sha:source.sha,text:lines.join(source.text.includes('\r\n')?'\r\n':'\n')}
}

export {buildIndex,wireFinding,identifier,pairOf,objectPath,isPort,isPart,isAction,isRequirement,replaceable,reviseLine,valueKeys}

// Group only observations about the same qualified declaration. Distinct
// source locations and endpoint paths remain available for inspection.
export function issueGroups(items){
 const seen=new Map(),groups=[]
 for(const v of items){
  const o=v.obj
  const key=v.kind==='端点'&&o?.owner&&o.file&&o.kind?
   JSON.stringify([o.file,o.owner,o.kind,v.why,v.severity]):null
  let group=key&&seen.get(key)
  if(!group){
   group={...v,records:[]}
   groups.push(group)
   if(key)seen.set(key,group)
  }
  group.records.push(v)
 }
 return groups
}
