// Only use identities returned by the D00 adapter. Neither a designator nor a
// net name identifies a board, and a multi-drop net has several source lines.
export const traceKey=t=>JSON.stringify([t.board,t.net_record,t.line])
export const signalKey=t=>JSON.stringify([t.board,t.net_record])
const lineKey=(board,line)=>JSON.stringify([board,line])
export const stamp=board=>JSON.stringify([board?.archive_sha256,board?.model_sha256])

export function indexBoard(board){
 const traces=new Map(),signals=new Map(),pairs=new Map(),byLine=new Map()
 for(const trace of board?.traces||[]){
  const id=signalKey(trace)
  if(!signals.has(id))signals.set(id,{id,first:trace,rows:[],pads:[]})
  const group=signals.get(id)
  group.rows.push(trace)
  trace.records.forEach((record,i)=>group.pads.push({record,label:trace.terminals?.[i]||'#'+record,key:traceKey(trace)}))
  traces.set(traceKey(trace),trace)
 }
 for(const pair of board?.options||[]){
  pairs.set(pair.key,pair)
  for(const line of pair.lines)byLine.set(lineKey(pair.board,line),pair)
 }
 const pairFor=t=>t&&byLine.get(lineKey(t.board,t.line))
 const pairTraces=new Map()
 for(const row of traces.values()){
  const p=pairFor(row)
  if(!p)continue
  if(!pairTraces.has(p.key))pairTraces.set(p.key,[])
  pairTraces.get(p.key)[p.lines.indexOf(row.line)]=row
 }
 return {board,traces,signals,pairs,pairFor,pairTraces}
}

export function newReview(board){
 return {stamp:stamp(board),items:new Map(),active:'',candidate:false,highlight:'',compact:false}
}
export function stage(review,index,keys,source='手动选择'){
 if(review.stamp!==stamp(index.board))throw new Error('原件已变化，请重新选择换脚。')
 const unique=[...new Set(keys)]
 if(!unique.length||unique.some(k=>!index.pairs.has(k)))throw new Error('当前版本没有对应的候选。')
 if(new Set([...review.items.keys(),...unique]).size>index.board.max_pairs)
  throw new Error('一次最多核对 '+index.board.max_pairs+' 组。请先移除不需要的组。')
 for(const key of unique)if(!review.items.has(key))review.items.set(key,{status:'pending',source})
 review.active=unique[0]
 review.candidate=review.items.get(review.active).status!=='rejected'
 review.compact=false
}
export function decide(review,keys,status){
 if(!['pending','accepted','rejected'].includes(status)||keys.some(k=>!review.items.has(k)))
  throw new Error('这组换脚已不在审查列表。')
 for(const key of keys)review.items.get(key).status=status
 if(keys.includes(review.active))review.candidate=status!=='rejected'
}
export const kept=review=>[...review.items].filter(([,x])=>x.status==='accepted').map(([key])=>key)
export const previewing=(review,pair)=>!!pair&&review.candidate&&pair.key===review.active&&
 ['pending','accepted'].includes(review.items.get(pair.key)?.status)

export function operation(review,index){
 if(review.stamp!==stamp(index.board))throw new Error('原件已变化，请重新选择换脚。')
 const keys=kept(review)
 if(!keys.length||keys.length>index.board.max_pairs)throw new Error('请先保留需要预演的完整换脚组。')
 const used=new Set()
 const operations=keys.map(key=>{
  const p=index.pairs.get(key),op=p?.operation
  if(!op||op.kind!=='swap_endpoints'||stamp(op)!==review.stamp||p.board!==op.board||
     !op.archive_sha256||!op.model_sha256||!Array.isArray(op.records)||!Array.isArray(p.records)||
     p.records.length!==2||op.records.length!==2||new Set(op.records).size!==2||
     op.records.some((r,i)=>!Number.isSafeInteger(r)||r<1||p.records[i]!==r||used.has(r)))
   throw new Error('候选已失效或端点重复，请重新读取原件。')
  op.records.forEach(r=>used.add(r))
  return op
 })
 return operations.length===1?operations[0]:{kind:'swap_batch',operations}
}

// A fork may carry UI decisions only when both inputs, the starting revision
// and the project are identical. Always resolve operations from the new read.
export function resume(review,index){
 const next=newReview(index.board)
 if(review?.stamp!==next.stamp)return next
 for(const [key,v] of review.items)if(index.pairs.has(key))next.items.set(key,{...v})
 if(next.items.has(review.active))Object.assign(next,{active:review.active,candidate:review.candidate,highlight:review.highlight})
 return next
}

// Adapted from KiCad Pilot ui.html (MIT, see KiCad-Pilot.LICENSE.txt).
// Keep colour attached to the signal as it crosses to the other pin.
export function swapSignals(pair){
 const entries=pair.terminals.map((terminal,i)=>({
  terminal,old_net:pair.nets[i],new_net:pair.nets[1-i],record:pair.records[i]
 }))
 const map=new Map(),order=[]
 // Sort by the stationary end, so reloading a saved swap cannot change
 // either the visual lane or the signal colour.
 const stationary=pair.peer_records[0]<pair.peer_records[1]?entries:[...entries].reverse()
 for(const e of stationary){
  for(const n of [e.old_net,e.new_net]){
   if(n&&!map.has(n)){map.set(n,order.length);order.push(n)}
  }
 }
 return order.map(net=>{
  const from=entries.findIndex(e=>e.old_net===net),to=entries.findIndex(e=>e.new_net===net)
  return {net,tone:map.get(net),from,to,before:entries[from],after:entries[to],peer:pair.peers[from]}
 })
}
export function findMatches(index,q,board='*'){
 const word=q.trim().toLowerCase()
 return [...index.signals.values()].filter(({first:t,rows,pads})=>(board==='*'||board===t.board)&&
  (!word||[t.board_name,t.net,'#'+t.net_record,...rows.map(r=>r.line),...pads.flatMap(p=>[p.label,'#'+p.record])]
     .some(x=>String(x).toLowerCase().includes(word))))
}
export function describe(trace,index){
 const group=index.signals.get(signalKey(trace))
 const pads=group.pads.slice(0,8).map(p=>p.label+' (#'+p.record+')')
 const more=group.pads.length>pads.length?' 等 '+group.pads.length+' 个端点':''
 return '版图 '+trace.board_name+' · 网络 '+trace.net+' #'+trace.net_record+
  ' · 模型行 '+trace.line+' · '+pads.join('、')+more
}

// Resolve references in the local tool ledger. Free-form answers can never
// supply operation data. Row order alone isn't stable across queries.
export function fromReceipts(turn,index,file){
 const links=new Map()
 if(!turn.ok||!file)return []
 for(const ref of turn.citations||[]){
  const c=ref.content
  if(c?.basis!=='reread_paired_files'||!Array.isArray(c.rows))continue
  for(const row of c.rows){
   if(row.file!==file||row.partialRecords||!Array.isArray(row.records))continue
   const matches=[...index.traces.values()].filter(t=>t.board_name===row.layout&&t.net_record===row.net_record&&
    t.line===row.line&&t.net===row.net&&t.records.length===row.records.length&&t.records.every((x,i)=>x===row.records[i]))
   if(matches.length===1)links.set(traceKey(matches[0]),matches[0])
  }
 }
 return [...links.values()]
}
