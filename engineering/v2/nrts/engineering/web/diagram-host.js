// Host shim only. The signed release's webview and routing library stay byte-for-byte upstream.
;(()=>{
 'use strict'
 const q=id=>document.getElementById(id)
 const send=payload=>{if(parent!==window)parent.postMessage({nrtsPanel:true,payload},location.origin)}
 let restore=null
 try{restore=JSON.parse(decodeURIComponent(location.hash.slice(1)))}catch{}
 let followFit=!restore?.viewport||restore?.followFit===true
 window.acquireVsCodeApi=()=>({
  getState(){return restore||undefined},
  setState(state){restore=state;send({type:'viewport',viewport:state.viewport,hidden:state.hidden,followFit});return state},
  postMessage(payload){
   if(payload.type==='layout'){
    // Let the upstream bundled layout engine take over when Graphviz is unavailable.
    window.postMessage({type:'laidOut',id:payload.id},location.origin);return
   }
   send(payload)
  }
 })
 const zh={'Go to declaration':'查看声明位置','Show related elements…':'查找关联对象…','Hide from diagram':'从图面隐藏','Connect to…':'连接至…','Rename…':'重命名…','Move to…':'移动到…','Delete…':'删除…','Add to the model':'添加模型对象','Add…':'新增…','Add other…':'新增其他对象…','Laying out…':'正在排列图形…','VS Code theme':'工程黑黄','part':'部件','attribute':'属性','port':'端口','item':'项','connection':'连接','binding':'绑定','reference':'引用','flow':'流','composition':'组成','containment':'包含','typing':'类型','action':'动作','requirement':'需求','state':'状态','package':'包','interface':'接口','part def':'部件定义','port def':'端口定义'}
 const translate=k=>zh[k]||k.replace(/^Add (.+)…$/,(_,kind)=>'新增'+(zh[kind]||' '+kind)+'…')
  .replace(/^Hold Shift and release over a node to move (.+) into it\.$/,'按住 Shift 拖动到另一节点，预演移动 $1。')
  .replace(/^Release to move (.+) into (.+)\.$/,'松开鼠标预演将 $1 移入 $2。')
  .replace(/^Nothing to draw:.*/s,'此视图没有可显示的图元。请尝试互连图、结构树或元素表。')
 const localize=()=>{
  for(const el of document.querySelectorAll('#menu li,#style option,#status')){
    if(!el.childElementCount&&el.textContent){const v=translate(el.textContent);if(v!==el.textContent)el.textContent=v}
  }
  for(const el of document.querySelectorAll('#relation-list label')){
   for(const n of el.childNodes)if(n.nodeType===3&&zh[n.nodeValue.trim()])n.nodeValue=zh[n.nodeValue.trim()]
  }
 }
 for(const k of ['menu','style','status','relation-list'])new MutationObserver(localize).observe(q(k),{subtree:true,childList:true})
 let timer=0,fit=followFit,resizeTimer=0
 const manual=()=>{followFit=false;fit=false}
 for(const id of ['zoom-in','zoom-out','zoom-reset'])q(id).addEventListener('click',manual,true)
 q('zoom-fit').addEventListener('click',()=>{followFit=true},true)
 q('diagram').addEventListener('wheel',manual,{passive:true,capture:true})
 addEventListener('keydown',e=>{if(['+','=','-','0'].includes(e.key))manual()},true)
 const resize=new ResizeObserver(()=>{
   clearTimeout(resizeTimer)
   resizeTimer=setTimeout(()=>{
     if(followFit&&q('diagram').clientWidth&&q('diagram').querySelector('svg')&&!q('status').textContent.includes('排列'))q('zoom-fit').click()
   },64)
 })
 resize.observe(q('diagram'))
 // On a very wide interconnection, a full fit can shrink 14px labels below 5px.
 // Start with the most-connected pair in view. An explicit Fit or manual zoom always wins.
 let opening=null
 const element=id=>q('diagram').querySelector('[data-opensysml-id="'+CSS.escape(id)+'"]')
 const zoomToWork=(graph)=>{
  if(!graph||graph.kind!=='interconnection'||!graph.edges?.length||!q('diagram').clientWidth)return
  const svg=q('diagram').querySelector('svg')
  if(!svg?.viewBox.baseVal.width||svg.clientWidth/svg.viewBox.baseVal.width>.7)return
  const byId=new Map(graph.nodes.map(n=>[n.id,n]))
  const owner=id=>{
   for(let i=0;i<50&&byId.get(id)?.parent;i++)id=byId.get(id).parent
   return id
  }
  const count=new Map()
  for(const e of graph.edges){
   const a=owner(e.from),b=owner(e.to)
   if(!a||!b||a===b)continue
   const key=JSON.stringify([a,b].sort())
   count.set(key,(count.get(key)||0)+1)
  }
  if(!count.size)return
  const pair=JSON.parse([...count].sort((a,b)=>b[1]-a[1])[0][0]).map(element)
  if(pair.some(n=>!n))return
  q('zoom-reset').click()
  const a=pair[0].getBoundingClientRect(),b=pair[1].getBoundingClientRect()
  const d=q('diagram'),frame=d.getBoundingClientRect()
  d.scrollLeft+=((a.left+a.right+b.left+b.right)/4-(frame.left+frame.right)/2)
  d.scrollTop+=((a.top+a.bottom+b.top+b.bottom)/4-(frame.top+frame.bottom)/2)
 }
 const ready=()=>{
  clearTimeout(timer)
  timer=setTimeout(()=>{
   if(document.body.dataset.bound==='yes'){
    for(const label of q('diagram').querySelectorAll('.port-label')){
     if(label.textContent.trim()==='Tap')label.style.display='none'
    }
    // Never let a net caption hide a pin number, even for unusually long labels.
    const ports=[...q('diagram').querySelectorAll('.port-label')].filter(t=>t.style.display!=='none').map(t=>t.getBoundingClientRect())
    for(const label of q('diagram').querySelectorAll('.edge-label')){
      const box=label.getBoundingClientRect(),cx=(box.left+box.right)/2
      const row=ports.filter(r=>r.top<box.bottom&&box.top<r.bottom)
      const slot=2*Math.min(Infinity,...row.map(r=>Math.max(r.left-cx,cx-r.right)-5))
      if(slot<box.width&&slot>box.width*.65&&label.getComputedTextLength){
        label.setAttribute('lengthAdjust','spacingAndGlyphs')
        label.setAttribute('textLength',Math.max(2,label.getComputedTextLength()*slot/box.width))
      }else if(slot<box.width)label.style.display='none'
    }
   }
   if(fit&&q('diagram').querySelector('svg')&&!q('status').textContent.includes('排列')){
    fit=false;q('zoom-fit').click()
    zoomToWork(opening);opening=null
   }
   send({type:'painted',status:q('status').textContent,hasPicture:!!q('diagram').querySelector('svg,table')})
  },85)
 }
 for(const id of ['diagram','status'])new MutationObserver(ready).observe(q(id),{childList:true})
 addEventListener('message',e=>{
  if(e.origin!==location.origin||e.source!==parent||!e.data)return
  if(e.data.type==='render'){
    if(e.data.fresh){fit=true;followFit=true;opening=e.data.embedded?e.data.result:null}
    document.body.classList.toggle('ide-embedded',!!e.data.embedded)
    document.body.dataset.readonly=e.data.canEdit?'no':'yes'
    document.body.dataset.bound=e.data.bound?'yes':'no'
    ready()
  }
  if(e.data.type==='nrtsFocus'){
   const target=element(e.data.id)
   if(!target)return
   if(e.data.ifOutside){
    const a=target.getBoundingClientRect(),d=q('diagram'),b=d.getBoundingClientRect()
    const x=(a.left+a.right)/2,y=(a.top+a.bottom)/2
    if(x<b.left+10||x>b.right-10)d.scrollLeft+=x-(b.left+b.right)/2
    if(y<b.top+10||y>b.bottom-10)d.scrollTop+=y-(b.top+b.bottom)/2
   }else target.scrollIntoView({block:'center',inline:'center'})
  }
  if(e.data.type==='nrtsFit'){fit=false;q('zoom-fit').click()}
 })
 addEventListener('error',e=>send({type:'failed',message:e.message||'图形面板加载失败。'}))
})()

