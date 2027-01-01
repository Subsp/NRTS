// No browser or service required. Run with node --test tests/test_eda.mjs.
import assert from 'node:assert/strict'
import test from 'node:test'
import {
 indexBoard,traceKey,signalKey,newReview,resume,stage,decide,kept,
 operation,previewing,swapSignals,findMatches,fromReceipts,describe,
} from '../v2/nrts/engineering/web/eda-review.js'
import {netGraph,comparePins} from '../v2/nrts/engineering/web/eda-canvas.js'
import {marksFor,catalogue,artwork,objectId,parametersFor,bindLabels,newView,zoomAt} from '../v2/nrts/engineering/web/eda-artwork.js'

const hashes={archive_sha256:'a',model_sha256:'m'}
function fixture(){
 const options=[],traces=[]
 for(const [board,n] of [['A',0],['B',20]]){
  const records=[8+n,9+n],nets=['TEST_TX','TEST_RX'],lines=[100+n,102+n],terminals=['J1.1','J1.2']
  const peers=['U1.1','U1.2'],peer_records=[12+n,13+n]
  options.push({key:board,board,board_name:board,component:'J1',lines,terminals,nets,records,peers,peer_records,
   operation:{kind:'swap_endpoints',board,records:[...records],...hashes}})
  nets.forEach((net,i)=>traces.push({board,board_name:board,net_record:n+3+i,net,line:lines[i],kind:'direct',
   records:[records[i],peer_records[i]],terminals:[terminals[i],peers[i]]}))
  for(let i=0;i<3;i++)traces.push({board,board_name:board,net_record:n+5,net:'BUS',line:104+n+2*i,
    kind:'branch',records:[14+n+i],terminals:[['U1.3','J2.1','R3.2'][i]]})
 }
 return {...hashes,options,traces,max_pairs:2}
}
function setup(){
 const b=fixture(),m=indexBoard(b),r=newReview(b)
 return {b,m,r}
}
test('Distinct board identities and multi-drop branches survive lookup',()=>{
 const {b,m}=setup()
 assert.equal(m.signals.size,6)
 assert.equal(m.traces.size,10)
 assert.equal(findMatches(m,'TEST_TX').length,2)
 assert.deepEqual(findMatches(m,'u1.1','B').map(x=>x.first.board),['B'])
 assert.equal(findMatches(m,'#23')[0].first.board,'B')
 assert.equal(m.pairFor(b.traces[6]).board,'B')
 assert.equal(m.pairFor(b.traces[2]),undefined)
 const a=b.traces[2],z=b.traces[4]
 assert.equal(signalKey(a),signalKey(z))
 assert.notEqual(traceKey(a),traceKey(z))
 assert.match(describe(z,m),/R3\.2 \(#16\)/)
 assert.match(describe(z,m),/模型行 108/)
})
test('Pending changes are visual only and cannot be submitted',()=>{
 const {b,m,r}=setup()
 stage(r,m,['A','B','A'])
 assert.equal(r.items.size,2)
 assert(previewing(r,b.options[0]))
 assert(!previewing(r,b.options[1]))
 assert.throws(()=>operation(r,m),/保留/)
 assert.deepEqual(kept(r),[])
})
test('Rejecting the displayed pair restores the live pin; no half swap is possible',()=>{
 const {b,m,r}=setup()
 stage(r,m,['A','B'])
 const row=b.traces[0],group=m.signals.get(signalKey(row))
 const path=()=>netGraph(m,row,group,r)
 const swap=path()
 assert.match(swap,/ep-ring/)
 decide(r,['A'],'rejected')
 assert(!previewing(r,b.options[0]))
 assert.doesNotMatch(path(),/ep-ring/)
 assert.equal(path(),netGraph(m,row,group,newReview(b)))
 decide(r,['B'],'accepted')
 assert.deepEqual(operation(r,m),b.options[1].operation)
 assert.deepEqual(operation(r,m).records,[28,29])
})
test('Keep all, restore one, and reject all never mutate the adapter payload',()=>{
 const {b,m,r}=setup(),original=structuredClone(b)
 stage(r,m,['B','A'])
 decide(r,['A','B'],'accepted')
 assert.deepEqual(operation(r,m),{kind:'swap_batch',operations:[b.options[1].operation,b.options[0].operation]})
 decide(r,['A'],'pending')
 assert.equal(operation(r,m).board,'B')
 decide(r,['A','B'],'rejected')
 stage(r,m,['A'])
 assert(!previewing(r,b.options[0]))
 assert.throws(()=>operation(r,m))
 assert.deepEqual(b,original)
})
test('An out-of-scope candidate and an oversized batch both fail before changing the review',()=>{
 const {b,m,r}=setup()
 b.max_pairs=1
 stage(r,m,['B'])
 assert.throws(()=>stage(r,m,['A']),/最多/)
 assert.throws(()=>stage(r,m,['invented']),/没有/)
 assert.deepEqual([...r.items.keys()],['B'])
 assert.throws(()=>decide(r,['B','C'],'accepted'))
 assert.deepEqual(kept(r),[])
})
test('Restore on a fork re-resolves the current option and rejects stale inputs',()=>{
 const {b,m,r}=setup()
 stage(r,m,['A','B']);decide(r,['B'],'accepted')
 const clone=structuredClone(b),next=indexBoard(clone)
 const copy=resume(r,next)
 assert.equal(operation(copy,next),clone.options[1].operation)
 decide(copy,['A'],'accepted')
 assert.deepEqual(kept(r),['B'])
 for(const key of Object.keys(hashes)){
  const wrong=indexBoard({...b,[key]:'stale'})
  assert.equal(resume(r,wrong).items.size,0)
  assert.throws(()=>operation(r,wrong),/变化/)
 }
})
test('Mismatched native records, board names or stale operation digests cannot be submitted',()=>{
 for(const alter of [op=>op.board='B',op=>op.records.reverse(),op=>op.model_sha256='wrong',op=>op.archive_sha256='wrong']){
  const {b,m,r}=setup()
  stage(r,m,['A']);decide(r,['A'],'accepted')
  alter(b.options[0].operation)
  assert.throws(()=>operation(r,m),/失效/)
 }
})
test('Signal colours and the stationary side stay in place after the stored swap is reread',()=>{
 const {b}=setup(),a=b.options[0]
 const after=structuredClone(a)
 for(const key of ['lines','nets','peers','peer_records'])after[key].reverse()
 const stable=x=>swapSignals(x).map(s=>[s.net,s.tone,s.peer])
 assert.deepEqual(stable(a),stable(after))
 assert.equal(swapSignals(a)[0].after.terminal,swapSignals(after)[0].before.terminal)
})
test('A local board receipt is matched by file, board, net, line and pad list, never by prose',()=>{
 const {b,m}=setup()
 const t=b.traces[5],file='pcb/D00.sysml'
 const row={...t,file,layout:t.board_name}
 const query=(row,basis='reread_paired_files',ok=true)=>fromReceipts({ok,message:'Swap A, J1.1',citations:[
  {content:{basis,rows:[row,row]}}]},m,file)
 assert.deepEqual(query(row),[t])
 for(const bad of [{layout:'A'},{file:'D00.sysml'},{net:'TEST_RX'},{net_record:3},{line:100},{records:[28]},{partialRecords:true}]){
   assert.deepEqual(query({...row,...bad}),[])
 }
 assert.deepEqual(query(row,'another_tool'),[])
 assert.deepEqual(query(row,undefined,false),[])
 assert.deepEqual(fromReceipts({ok:true,message:'A J1.1'},m,file),[])
})
test('Project strings cannot create active HTML in the swap comparison or graph',()=>{
 const b=fixture(),unsafe='"><svg onload=alert(1)>'
 const p=b.options[0];p.nets[0]=unsafe;p.terminals[0]=unsafe;p.label=unsafe
 b.traces[0].net=unsafe
 const index=indexBoard(b),t=b.traces[0]
 for(const svg of [comparePins(p,b.traces,''),netGraph(index,t,index.signals.get(signalKey(t)),newReview(b))]){
  assert(!svg.includes('<svg onload'))
  assert(svg.includes('&lt;svg'))
 }
})
test('Unpaired documents have no implicit signals, candidates or write action',()=>{
 const index=indexBoard(null)
 assert.equal(index.signals.size,0)
 assert.equal(findMatches(index,'').length,0)
 assert.throws(()=>stage(newReview(null),index,['A']))
})

test('A repeated or missing pad or missing digest cannot enter a swap even if the option agrees',()=>{
 for(const mutate of [x=>x.records=[8,8],x=>x.records=[0,8],x=>x.records=null,x=>x.archive_sha256='',x=>x.model_sha256='']){
  const b=fixture()
  mutate(b)
  for(const pair of b.options){mutate(pair);mutate(pair.operation)}
  const m=indexBoard(b),r=newReview(b)
  stage(r,m,['A']);decide(r,['A'],'accepted')
  assert.throws(()=>operation(r,m),/失效/)
 }
})

// The drawing interpreter reads only these DOM fields, never innerHTML.
function element(localName,attrs={},children=[]){
 return {localName,children,closest:()=>null,getAttribute:k=>attrs[k]??null,hasAttribute:k=>Object.hasOwn(attrs,k)}
}
function drawing(groups,attrs={}){
 const root=element('svg',{viewBox:'0 0 100 100',...attrs})
 root.querySelectorAll=()=>groups
 return marksFor({documentElement:root})
}
const rect=()=>element('rect',{x:'1',y:'0',width:'12',height:'8',onclick:'ignored'})
const ref=(name='R3')=>element('g',{'data-ref':name},[rect()])
const pad=(name,net)=>element('g',{'data-ref':name.split('.')[0],'data-pin':name,'data-net':net},[rect()])
const titled=title=>element('g',{},[{localName:'title',textContent:title},rect()])
const entry=(index,kind,name)=>index.objects.get(objectId(kind,name))
test('Drawing titles and board trace lists cannot create identities or infer links',()=>{
 const result=drawing([titled('TEST_TX J1.1 → U1.1'),titled('R3'),titled('U1.2')])
 assert.deepEqual(result.items,[])
 assert.equal(catalogue(result).objects.size,0)
 assert.equal(drawing([ref()],{transform:'scale(2)'}).items.length,0)
 assert.equal(drawing([ref()],{viewBox:'0 0 0 24'}).items.length,0)
 assert.equal(drawing([ref()],{preserveAspectRatio:'none'}).items.length,0)
})
test('Two documents with the same names have separate part, pin and net indices',()=>{
 const contacts=[ref(),pad('R3.1','SDA'),pad('U1.1','SDA')]
 const schematic=catalogue(drawing(contacts)),board=catalogue(drawing([...contacts,pad('J3.2','SDA')]))
 assert.notEqual(entry(schematic,'ref','R3'),entry(board,'ref','R3'))
 assert.equal(entry(schematic,'net','SDA').pins.size,2)
 assert.equal(entry(board,'net','SDA').pins.size,3)
 assert.equal(entry(schematic,'pin','J3.2'),undefined)
 assert.deepEqual(entry(schematic,'ref','R3').indices,[0,1])
 assert.deepEqual(entry(board,'net','SDA').indices,[1,2,3])
 assert.equal(board.shapes[2].id,objectId('pin','U1.1'))
 assert.ok(board.shapes.every(m=>!m.trace))
})
test('A reused terminal with inconsistent names cannot choose a network',()=>{
 const index=catalogue(drawing([pad('J3.2','PWR'),pad('J3.2','GND')]))
 assert.equal(entry(index,'pin','J3.2').ambiguous,true)
})
test('The interactive layer copies only recognised numeric geometry',()=>{
 const group=element('g',{'data-ref':'R4'},[
  rect(),element('script'),element('use',{href:'other.svg'}),
  element('path',{d:'M1 1" onmouseover="bad'}),element('circle',{r:'1',cx:'0',cy:'0',transform:'scale(3)'})
 ])
 assert.equal(drawing([group]).items[0].body,'<rect x="1" y="0" width="12" height="8"/>')
 const name='"><img src=x onerror="bad">'
 const svg=artwork({name:'Sheet.svg',content:'abc'},catalogue(drawing([ref(name)])))
 assert.equal(svg.includes('<img src=x'),false)
 assert.equal((svg.match(/<img /g)||[]).length,1)
})
const param={owner:'Sensor::R3',key:'Sensor::R3::pullOhms',file:'Circuit.sysml',name:'pullOhms',value:1500}
const partR3={name:'R3',kind:'part',key:'Sensor::R3',file:'Circuit.sysml'}
const model=(parameters=[param],objects=[partR3])=>({objects,parameters})
test('Model properties belong only to an unambiguous schematic body in Circuit.sysml',()=>{
 const part=entry(catalogue(drawing([ref()])), 'ref','R3')
 const foreign={...param,file:'Other.sysml'}
 const duplicate={...param,owner:'Other::R3',key:'Other::R3::pullOhms'}
 assert.deepEqual(parametersFor('schematic',part,model([param,foreign])),[param])
 const other={...partR3,key:'Other::R3'}
 assert.deepEqual(parametersFor('schematic',part,model([param,duplicate],[partR3,other])),[])
 assert.deepEqual(parametersFor('schematic',part,model([param],[partR3,other])),[])
 assert.deepEqual(parametersFor('schematic',part,model([param],[{...partR3,ambiguous:true}])),[])
 assert.deepEqual(parametersFor('schematic',part,model([param],[{...partR3,kind:'package'}])),[])
 assert.deepEqual(parametersFor('schematic',part,model([param],[])),[])
 assert.deepEqual(parametersFor('board',part,model()),[])
 const many=catalogue(drawing([ref(),ref(),pad('R3.1','SDA')]))
 for(const obj of many.objects.values())assert.deepEqual(parametersFor('schematic',obj,model()),[])
})
test('A label requires an exact numeric binding on the current schematic and keeps its archived text',()=>{
 const apply=(view='schematic',rows=[param],id=param.key)=>{
  const label=element('text',{'data-parameter':id,'data-ref':'R3'})
  label.textContent='4.7 kΩ'
  const index=catalogue(drawing([ref()]))
  const changed=bindLabels(view,{querySelectorAll:()=>[label]},index,model(rows))
  return {changed,text:label.textContent,labels:entry(index,'ref','R3').labels}
 }
 const value=apply()
 assert.equal(value.changed,true)
 assert.equal(value.text,'1.5 kΩ')
 assert.deepEqual(value.labels.get(param.key),{label:'1.5 kΩ',original:'4.7 kΩ'})
 for(const bad of [apply('board'),apply('schematic',[]),apply('schematic',[param,param]),
   apply('schematic',[param],'Other::R3::pullOhms'),apply('schematic',[{...param,value:'<script>'}])]){
  assert.equal(bad.changed,false)
  assert.equal(bad.text,'4.7 kΩ')
 }
})
test('Native schematic labels supply read-only values without inventing editable parameters',()=>{
 const text=(s,silk=false)=>({...element('text'),textContent:s,classList:{contains:k=>silk&&k==='silk'}})
 const root=element('svg',{viewBox:'0 0 80 50'})
 root.classList={contains:k=>['drawing','schematic'].includes(k)}
 const part=ref()
 part.children.push(text('R3',true),text('4.7 kΩ'),text('Resistor'))
 root.querySelectorAll=()=>[part]
 const obj=entry(catalogue(marksFor({documentElement:root})),'ref','R3')
 assert.equal(obj.nominal,'4.7 kΩ')
 assert.deepEqual(parametersFor('schematic',obj,model([])),[])
 obj.bindings=['Other::R3::pullOhms']
 assert.deepEqual(parametersFor('schematic',obj,model()),[])
})
test('Zoom preserves the model point under the cursor and respects the camera limits',()=>{
 const view=newView(),next=zoomAt(view,2,.25,-.1)
 assert.equal(view.x+.25/view.k,next.x+.25/next.k)
 assert.equal(view.y-.1/view.k,next.y-.1/next.k)
 assert.equal(zoomAt(view,1e5,0,0).k,24)
 assert.equal(zoomAt(view,.0001,0,0).k,.25)
 assert.deepEqual(view,newView())
})
