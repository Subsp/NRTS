import test from 'node:test'
import assert from 'node:assert/strict'
import {minimum,dimensions,visibleGroups,objectAt} from '../v2/nrts/engineering/web/editor-state.js'
import {words} from '../v2/nrts/engineering/web/source-words.js'

const normal={tree:222,share:.485,assistant:0}
test('Desktop opens in source/diagram/assistant order and the explorer can be added',()=>{
 const preferred=[false,true,true,true]
 assert.deepEqual(visibleGroups(1553,preferred,1),preferred)
 assert.deepEqual(dimensions(1553,preferred,normal),[0,587,623,343])
 assert.deepEqual(dimensions(1553,[true,true,true,true],normal),[222,479,509,343])
 assert.deepEqual(visibleGroups(380,preferred,3),[false,false,false,true])
 assert.deepEqual(visibleGroups(380,preferred,2),[false,false,true,false])
 assert.deepEqual(visibleGroups(380,preferred,1),[false,true,false,false])
})
test('Widths fit at every collapse boundary and after restoring a wide layout on a smaller monitor',()=>{
 for(let mask=1;mask<16;mask++){
  const requested=minimum.map((_,i)=>!!(mask&(1<<i)))
  for(let focus=0;focus<4;focus++){
   if(!requested[focus])continue
   for(const width of [284,390,424,531,532,699,769,770,947,948,1200,2160,4096]){
    const shown=visibleGroups(width,requested,focus)
    assert.ok(shown[focus])
    for(const pref of [normal,{tree:550,share:.99,assistant:1300},{tree:5,share:.1,assistant:15}]){
     const sizes=dimensions(width,shown,pref)
     assert.equal(sizes.reduce((a,b)=>a+b,0),width)
     sizes.forEach((s,i)=>assert.ok(shown[i]?s>=Math.min(width,minimum[i]):s===0))
    }
   }
  }
 }
})
test('Source focus chooses the deepest matching declaration in the active file only',()=>{
 const node=(file,x,y)=>({origin:{file,range:{start:{line:2,character:x},end:{line:2,character:y}}}})
 const parent=node('A.sysml',0,90),port=node('A.sysml',20,30),other=node('B.sysml',20,29)
 const items=[{},other,port,parent]
 assert.equal(objectAt(items,'A.sysml',{line:2,column:20}),port)
 assert.equal(objectAt(items,'A.sysml',{line:2,column:30}),parent)
 assert.equal(objectAt(items,'B.sysml',{line:2,column:25}),other)
 assert.equal(objectAt(items,'B.sysml',{line:2,column:29}),null)
})
test('Vocabulary includes OpenSysML declarations for both languages',()=>{
 for(const k of ['part','port','connection','constraint','requirement','state'])assert.ok(words.sysml.includes(k))
 assert.ok(words.kerml.includes('classifier'))
})
