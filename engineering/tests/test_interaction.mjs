// Run with Node.js 22.12+ or Node.js 24. No browser or npm install is needed.
import test from 'node:test'
import assert from 'node:assert/strict'
import {buildIndex,pairOf,replaceable,reviseLine,valueKeys} from '../v2/nrts/engineering/web/relation-index.js'
import {revisionLayout,stateWaveform} from '../v2/nrts/engineering/web/cockpit.js'
import {S} from '../v2/nrts/engineering/web/ui.js'
import {canChange,clearStation,state} from '../v2/nrts/engineering/web/station.js'

const file='scope.sysml',a='P::a',b='P::b',c='P::c'
const key=(owner,p)=>owner+'::'+p
const obj=(owner,s,kind='port')=>({owner,key:key(owner,s),kind,name:s,file,line:1})
function fixture(){
 const objects=[obj('P','a','part'),obj('P','b','part'),obj('P','c','part'),obj(a,'x'),obj(a,'other'),obj(b,'x'),obj(b,'other'),obj(c,'x'),obj('P','w','connection')]
 const link={key:'P::w',owner:'P',name:'w',metaclass:'ConnectionUsage',kind:'connection',source:key(a,'x'),sourcePath:[a,key(a,'x')],target:key(b,'x'),targetPath:[b,key(b,'x')],file,line:2}
 return {index:{links:[link],objects,parameters:[],dependencies:[]},revision:{summary:{rules:[]}}}
}
const original={name:file,sha:'original',text:'package P {\r\n  connection w connect a.x  to b.x; \r\n}\r\n'}
test('short names are not identities and missing edges are not inferred',()=>{
 const index=buildIndex(fixture())
 assert.equal(pairOf(index,a,b).rows.length,1)
 assert.equal(pairOf(index,a,c).rows.length,0)
 assert.equal(pairOf(index,b,a).rows[0].reversed,true)
 assert.equal(pairOf(index,b,a).rows[0].left.key,'P::b::x')
})
test('typed port uses keep the owner on the actual access path',()=>{
 const doc=fixture(),edge=doc.index.links[0]
 edge.target=key(c,'x')
 edge.targetPath=[b,edge.target]
 const index=buildIndex(doc),wire=pairOf(index,a,b).rows[0]
 assert.equal(wire.right.owner,b)
 assert.equal(wire.right.key,key(c,'x'))
 assert.equal(replaceable(index,wire),false)
})
test('ambiguous names and missing declarations stay out of the diagram',()=>{
 const doc=fixture()
 doc.index.objects.push(obj(b,'x'))
 const index=buildIndex(doc)
 assert.equal(index.missing.length,1)
 assert.equal(index.wires.length,0)
 const absent=fixture();absent.index.links[0].targetPath=['P::missing']
 assert.equal(buildIndex(absent).wires.length,0)
})
test('changing either end preserves every other byte of an explicit declaration',()=>{
 const index=buildIndex(fixture())
 for(const [first,second] of [[a,b],[b,a]]){
  const wire=pairOf(index,first,second).rows[0]
  const result=reviseLine(index,wire,key(second,'other'),original)
  assert.equal(result.sha,original.sha)
  assert.equal(result.text,original.text.replace(second.slice(-1)+'.x',second.slice(-1)+'.other'))
 }
})
test('unsupported syntax, stale source, occupied ports and foreign endpoints are rejected',()=>{
 const index=buildIndex(fixture()),wire=pairOf(index,a,b).rows[0]
 for(const invalid of [
  {...original,sha:''},{...original,name:'different.sysml'},
  ...['a.x to c.x;','a.x to b.x; // comment','a.x to\n b.x;','a.x to b.x; connection z connect a.x to b.x;'].map(t=>({...original,text:'{\nconnection w connect '+t+'\n}'})),
  {...original,text:original.text.replace('package P {','package P {\n')}
 ])assert.throws(()=>reviseLine(index,wire,key(b,'other'),invalid))
 for(const port of [key(a,'other'),key(c,'x'),key(b,'x'),'P::b::missing'])assert.throws(()=>reviseLine(index,wire,port,original))
 index.uses.set(key(b,'other'),[wire])
 assert.throws(()=>reviseLine(index,wire,key(b,'other'),original))
})
test('budget terms remain searchable from every participant',()=>{
 const v={key:'supply',parts:[{key:'supply'},{key:'a'},{key:'b'},{key:'c'}]}
 assert.deepEqual(valueKeys(v),['supply','a','b','c'])
})
test('revision diagram draws only real parents and preserves the second parent',()=>{
 const rows=[{id:'root',number:1},{id:'a',number:2,prev:'root'},{id:'b',number:3,prev:'root'},{id:'c',number:4,prev:'a',other:'b'}]
 const g=revisionLayout(rows)
 assert.equal(g.points.size,4)
 assert.equal(g.edges.length,4)
 assert.equal(g.edges.find(e=>e.other).from,'b')
 assert.notEqual(g.points.get('a').y,g.points.get('b').y)
 assert.equal(revisionLayout(rows.slice(1)).edges.length,2)
})
test('step chart escapes labels and uses actual discrete state sequence',()=>{
 const svg=stateWaveform(['<idle>','b','<idle>'],1,[{event:'A'},{event:'B'}])
 assert.ok(svg.includes('&lt;idle&gt;'))
 assert.ok(!svg.includes('<idle>'))
 assert.equal((svg.match(/data-do="motion-step"/g)||[]).length,3)
 assert.ok(!svg.includes('ms'))
})
test('permissions are bounded by complete name segments and draft selection expires on a revision change',()=>{
 Object.assign(S,{p:'test',b:'draft',r:'v1',doc:{branch:{head:'v1',state:'open'},project:{main:'main'},allowed:['branch']},me:{role:'engineer',areas:['P::a']}})
 clearStation()
 state().pairs.port='P::b::other'
 assert.equal(canChange('P::a::width'),true)
 assert.equal(canChange('P::ab::width'),false)
 S.r='v2'
 assert.equal(state().pairs.port,undefined)
 assert.equal(canChange('P::a::width'),false)
 clearStation()
})


test('nested uses in one container are grouped by their diverging parts',()=>{
 const doc=fixture(),edge=doc.index.links[0]
 const shell=obj('P','system','part')
 doc.index.objects.push(shell)
 edge.sourcePath.unshift(shell.key)
 edge.targetPath.unshift(shell.key)
 const model=buildIndex(doc)
 const wire=pairOf(model,a,b).rows[0]
 assert.equal(wire.left.owner,a)
 assert.equal(wire.right.owner,b)
 assert.equal(replaceable(model,wire),false)
})
test('a repeated relation identity cannot select or rewrite a different wire',()=>{
 const doc=fixture()
 doc.index.links.push({...doc.index.links[0],line:3})
 const model=buildIndex(doc)
 assert.equal(model.wires.length,0)
 assert.equal(model.missing.length,2)
 assert.equal(model.wireByKey.size,0)
})
