// Revision-local interaction logic. Run with Node 24, no network or packages.
import assert from 'node:assert/strict'
import test from 'node:test'
import {buildIndex,pairOf,objectPath,replaceable,reviseLine,wireFinding,issueGroups} from '../v2/nrts/engineering/web/relation-index.js'
import {linkedParts} from '../v2/nrts/engineering/web/part-layout.js'
import {ancestry,permissionView} from '../v2/nrts/engineering/web/cockpit.js'
import {difference} from '../v2/nrts/engineering/web/compare-run.js'
import {declarations,allocationGaps} from '../v2/nrts/engineering/web/design-chain.js'

const file='Capture.sysml',pkg='System',opt=pkg+"::'相机'",box=pkg+"::'数据处理'"
const camera=opt+"::'组 1'",fpga=box+"::'控制器'",memory=box+"::'缓存'"
const cell=(key,kind,owner=key.split('::').slice(0,-1).join('::'))=>({name:key.split('::').at(-1),key,kind,owner,file,line:1})
const port=(base,name)=>cell(base+'::'+name,'port')
const bits=key=>key+'::sampleBits'
const conn=(name,from,to)=>({...cell(pkg+'::'+name,'connection'),metaclass:'ConnectionUsage',line:2,
 source:from.at(-1),target:to.at(-1),sourcePath:from,targetPath:to})
function fixture(extra=false){
 const objects=[cell(pkg,'package'),...[opt,box,camera,fpga,memory].map(k=>cell(k,'part')),
  port(camera,'OUT'),port(camera,'ALT'),port(fpga,'IN'),port(fpga,'FREE'),port(fpga,'DATA'),port(memory,'IN')]
 const links=[
  conn('readFrame',[opt,camera,camera+'::OUT'],[box,fpga,fpga+'::IN']),
  conn('buffer',[box,fpga,fpga+'::DATA'],[box,memory,memory+'::IN'])
 ]
 if(extra)links.push(conn('copy',[opt,camera,camera+'::ALT'],[box,fpga,fpga+'::FREE']))
 objects.push(...links.map(l=>cell(l.key,'connection')))
 const parameters=[camera,fpga,memory].map(k=>({...cell(bits(k),'attribute'),value:'16',editable:true}))
 const rules=[{key:bits(camera),other:bits(fpga),op:'=',status:'fails'},{key:bits(fpga),other:bits(memory),op:'<=',status:'holds'}]
 return {index:{links,objects,parameters,dependencies:[]},revision:{summary:{rules}}}
}
function graph(doc){
 const nodes=doc.index.objects.filter(v=>['part','port'].includes(v.kind)).map(v=>({
  id:v.key,kind:v.kind,fqn:v.key,parent:v.owner===pkg?'':v.owner
 }))
 return {nodes,edges:doc.index.links.map(l=>({from:l.source,to:l.target,fqn:l.key})),form:'mermaid'}
}

test('actual nested owners, group pairs and intermediate object hops stay distinct',()=>{
 const m=buildIndex(fixture())
 const row=pairOf(m,camera,fpga).rows[0],upper=pairOf(m,opt,box).rows[0]
 assert.equal(row.left.key,camera+'::OUT')
 assert.equal(row.right.owner,fpga)
 assert.ok(replaceable(m,row))
 assert.ok(upper.aggregate)
 assert.ok(!replaceable(m,upper))
 assert.deepEqual(objectPath(m,opt,box),[])
 assert.deepEqual(objectPath(m,camera,memory).map(s=>s.to),[fpga,memory])
 assert.deepEqual(objectPath(m,memory,camera).map(s=>s.to),[fpga,camera])
 assert.deepEqual(objectPath(m,camera,'missing'),[])
})

test('qualified endpoint rewrite preserves the original declaration, separators and digest',()=>{
 const model=buildIndex(fixture()),row=pairOf(model,camera,fpga).rows[0]
 const line="    connection readFrame connect '相机'.'组 1'.OUT to '数据处理'.'控制器'.IN;"
 const source={name:file,text:'package System {\r\n'+line+'\r\n}\r\n',sha:'snapshot'}
 assert.deepEqual(reviseLine(model,row,fpga+'::FREE',source),{...source,text:source.text.replace('.IN;','.FREE;')})
 assert.deepEqual(reviseLine(model,pairOf(model,fpga,camera).rows[0],camera+'::ALT',source),{...source,text:source.text.replace('.OUT ','.ALT ')})
 assert.throws(()=>reviseLine(model,row,memory+'::IN',source),/同一对象/)
 assert.throws(()=>reviseLine(model,row,fpga+'::DATA',source),/已有连接/)
 assert.throws(()=>reviseLine(model,row,fpga+'::FREE',{...source,text:source.text.replace('组 1','组 2')}),/不完全匹配/)
})

test('folding a subsystem hides only its internal wire and keeps external terminal identity',()=>{
 const doc=fixture(),g=graph(doc),m=buildIndex(doc)
 for(const folded of [[],[box],[opt],[opt,box]]){
  const plan=linkedParts(g,m,new Set(folded))
  assert.equal(plan.count,3)
  const hidden=folded.includes(box)?1:0
  assert.equal(plan.edges.length,2-hidden)
  assert.equal(plan.groups.find(x=>x.n.fqn===box).hidden,hidden)
  assert.equal(plan.edges[0].to.fqn,fpga+'::IN')
  for(const e of plan.edges){
   for(const [x,y] of e.path)assert.ok(Number.isFinite(x)&&Number.isFinite(y))
   e.path.slice(1).forEach(([x,y],i)=>assert.ok(e.path[i][0]===x||e.path[i][1]===y))
  }
 }
})

test('ambiguous copies, mismatched endpoint, missing identity or repeated edge defer to the native diagram',()=>{
 for(const modify of [
  g=>g.nodes.push({...g.nodes[0],id:'duplicate'}),
  g=>g.edges[0].to=memory+'::IN',
  g=>g.nodes.find(n=>n.id===camera).fqn='',
  g=>g.edges.push({...g.edges[0]})
 ]){
  const doc=fixture(),g=graph(doc)
  modify(g)
  assert.equal(linkedParts(g,buildIndex(doc)),undefined)
 }
})

test('a two-owner parameter mismatch never selects a parallel wire or a budget operand',()=>{
 let doc=fixture(),m=buildIndex(doc)
 assert.equal(wireFinding(m,m.wires[0]).id,0)
 assert.equal(wireFinding(m,m.wires[1]),undefined)
 m=buildIndex(fixture(true))
 for(const wire of m.wires)assert.equal(wireFinding(m,wire),undefined)
 doc=fixture()
 doc.revision.summary.rules[0].parts=[{key:bits(memory),sign:'-'}]
 m=buildIndex(doc)
 assert.equal(wireFinding(m,m.wires[0]),undefined)
})

const step=(action,opts={})=>({action,actor:'',input:'',output:'',condition:'',retry:'',...opts})
const design=()=>({title:'检测到目标后保存图像',flow:'采集处理',children:'检测目标\n保存图像',rows:[
 step('采集',{actor:camera}),step('检测',{actor:fpga,input:'图像',output:'结果'}),
 step('触发判断',{condition:'有效',retry:'0'}),step('保存',{actor:'@new',newActor:'记录器'})
]})
test('a requirement, actions, I/O, negative branch and incomplete allocations have explicit SysML declarations',()=>{
 const d=declarations(design(),buildIndex(fixture()))
 assert.equal(d.key,"Design_1::'检测到目标后保存图像'")
 assert.match(d.text,/in item '图像'; out item '结果';/)
 assert.match(d.text,/first '触发判断' if not '有效' then '采集';/)
 assert.match(d.text,/allocation assign1 allocate '采集处理'\.'采集' to System::'相机'\.'组 1';/)
 assert.equal((d.text.match(/allocation /g)||[]).length,3)
 assert.ok(!d.text.includes('allocation assign3'))
 assert.ok(!/satisfy |verify /.test(d.text))
})

test('invalid edits fail before generating candidates',()=>{
 for(const change of [
  d=>d.rows[0].action='检测',
  d=>d.title="x'; part z; //",
  d=>d.rows[2].retry='3',
  d=>d.rows[2].condition='',
  d=>d.rows[1].output='图像',
  d=>d.rows[0].actor='missing'
 ]){
  const d=design()
  change(d)
  assert.throws(()=>declarations(d,buildIndex(fixture())))
 }
 const doc=fixture()
 doc.index.objects=doc.index.objects.filter(o=>o.key!==pkg)
 assert.throws(()=>declarations(design(),buildIndex(doc)),/完整声明路径/)
})

test('permissions are evaluated for the chosen project, restricted area and current account state',()=>{
 const project={id:'one'}
 const person={enabled:true,role:'engineer',projects:['two'],areas:[camera]}
 const enabled=(p)=>permissionView({...person,...p},project).reachable.filter(x=>x.active)
 assert.equal(enabled({}).length,0)
 const actions=enabled({projects:['one']})
 assert.equal(actions.length,4)
 assert.equal(actions.filter(v=>v.partial).length,2)
 assert.deepEqual(enabled({role:'reader',projects:['*']}).map(x=>x.title),['读取完整模型'])
 assert.equal(enabled({role:'reviewer',projects:['*']}).some(x=>x.title==='固定基线'),false)
 assert.equal(enabled({role:'admin',locked_until:'tomorrow'}).length,0)
 assert.equal(enabled({role:'admin',enabled:false}).length,0)
})

test('adoption follows both parents and terminates at missing records and cycles',()=>{
 const h=[{id:'base'},{id:'main',prev:'base',other:'picked'},{id:'picked',prev:'base'},{id:'other',prev:'base'}]
 assert.deepEqual(ancestry(h,'main'),new Set(['main','base','picked']))
 assert.ok(!ancestry(h,'main').has('other'))
 assert.equal(ancestry([{id:'x',prev:'x',other:'missing'}],'x').size,1)
})

test('compare actual transitions including the initial state and the first absent step',()=>{
 const run={initial:'Idle',trace:[{source:'Idle',target:'Live',event:'Start',path:'P::activate'}]}
 assert.equal(difference(run,structuredClone(run)),-1)
 assert.equal(difference(run,{...run,initial:'Boot'}),0)
 assert.equal(difference(run,{...run,trace:[]}),1)
 assert.equal(difference(run,{...run,trace:[{...run.trace[0],path:'Q::activate'}]}),1)
 assert.equal(difference(run,{...run,trace:[...run.trace,{source:'Live',target:'Idle',event:'Stop'}]}),2)
})

test('related endpoints share one row without losing severity, file, owner or position',()=>{
 const obj={file:'one.sysml',owner:'A::camera',kind:'SuccessionAsUsage'}
 const at=(id,over={},why='missing')=>({id,kind:'端点',why,severity:'未定位',obj:{...obj,line:id,...over}})
 const rows=[at(3),at(4,{owner:'B::camera'}),at(7),at(8,{file:'two.sysml'}),at(11,{},'another reason'),
  at(12,{owner:''}),at(13,{owner:''}),{...at(14),kind:'判据'},{...at(15),severity:'错误'}]
 const groups=issueGroups(rows)
 assert.deepEqual(groups.map(g=>g.records.map(r=>r.obj.line)),[[3,7],[4],[8],[11],[12],[13],[14],[15]])
 assert.equal(groups[0].records[1],rows[2])
})

test('only unassigned steps in explicitly linked requirements count, once per action',()=>{
 const d=fixture(),r='System::需求',b='System::需求二',f='System::图像处理',s=f+'::采集',t=f+'::保存'
 const rel=(key,kind,source,target)=>({...cell(key,kind),source,target})
 d.index.objects.push(cell(r,'requirement'),cell(b,'requirement'),cell(f,'action'),cell(s,'action'),cell(t,'action'),cell('Unrelated','action'))
 d.index.links.push(rel('one','dependency',r,f),rel('two','dependency',b,f),rel('three','AllocationUsage',s,camera))
 assert.deepEqual(allocationGaps(buildIndex(d)),[{requirement:r,flow:f,step:t}])
 const saved=structuredClone(d)
 saved.index.links.push(rel('four','AllocationUsage',t,memory))
 assert.deepEqual(allocationGaps(buildIndex(saved)),[])
 assert.equal(allocationGaps(buildIndex(d)).length,1)
})
