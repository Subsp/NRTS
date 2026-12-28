import {S,E,$,I,button,square,badge,panel,empty,fmt,opt,data,last,kindName,writable,head,isMain} from './ui.js'
const dictionary={ReportedSimulation:'仿真工况',ReportedLogic:'图像处理逻辑',ReportedIntegration:'集成状态',AXU5EVB_P_Test:'仿真平台',simulatedSensor:'模拟传感器',networkInput:'网络输入',processing:'图像处理',classifier:'分类器',frameMemory:'帧存储',classifyImage:'分类图像',storeImage:'存储图像',toClassifier:'分类输出',toMemory:'存储输出',imageInput:'图像输入',widthPixels:'图像宽度',heightPixels:'图像高度',paddedWidthPixels:'补齐宽度',bitsPerSample:'每样本位数',pixelsPerBeat:'每拍像素',classifierBits:'分类位宽',memoryBits:'存储位宽',clockRate:'时钟频率',encodingChain:'编码链路',sensorHead_IMX455:'传感器头板',D00_Review:'平台板级互连',powerLoad:'功率负载',System:'系统',Workshop:'工作区'}
export const display=o=>dictionary[typeof o==='string'?last(o):o?.name]||((typeof o==='string')?last(o):o?.name)||'未命名'
export const unit=x=>x.unit?x.unit.split('::').pop():/Pixels$/.test(x.name)?'像素':/Bits$/.test(x.name)||x.name==='bitsPerSample'?'位':x.name==='pixelsPerBeat'?'像素':''
export const kind=t=>kindName[t]||t
const cut=(s,n=21)=>Array.from(s||'').length>n?Array.from(s).slice(0,n-1).join('')+'…':s
export function choosePackage(){
  const d=S.doc.index
  if(d.packages.includes(S.pkg))return S.pkg
  const counts=new Map()
  for(const l of d.links)counts.set(l.owner,(counts.get(l.owner)||0)+1)
  const keys=d.packages.slice()
  S.pkg=keys.sort((a,b)=>Math.min(8,counts.get(b)||0)-Math.min(8,counts.get(a)||0))[0]||''
  return S.pkg
}
export const packSelect=()=>`<select id="pack-group" class="compact" aria-label="模型包">${S.doc.index.packages.map(k=>opt(k,display(k),S.pkg)).join('')}</select>`
export function objectGraph(){
  const index=S.doc.index, map=new Map(index.objects.map(x=>[x.key,x])),pack=choosePackage()
  const within=k=>!pack||k===pack||k.startsWith(pack+'::')
  const links=index.links.filter(z=>within(z.key)||within(z.owner))
  const nodeKey=(path,k)=>path?.length>1?path[0]:map.get(k)?.kind==='port'?map.get(k).owner:k
  const endpoint=(l,b)=>nodeKey(l[b+'Path'],l[b])
  let nodes=index.objects.filter(x=>within(x.key)&&['part','part_def','item','action','requirement','requirement_def','interface'].includes(x.kind))
  if(!nodes.length)nodes=index.objects.filter(x=>within(x.key)&&x.kind!=='package'&&x.kind!=='port')
  const pick=map.get(S.focus)
  const focus=pick&&within(pick.key)?(map.get(pick.owner)?.kind==='part'?pick.owner:pick.key):''
  let center,edges=[],others=[],typ='connection',count=0
  if(links.length){
    const score=new Map()
    for(const l of links)for(const side of ['source','target']){
      let a=endpoint(l,side);if(map.has(a))score.set(a,(score.get(a)||0)+1)
    }
    center=score.has(focus)?focus:Array.from(score.keys()).sort((a,b)=>score.get(b)-score.get(a))[0]
    const list=links.filter(z=>endpoint(z,'source')===center||endpoint(z,'target')===center)
    list.sort((a,b)=>Number(b.key===S.hotlink)-Number(a.key===S.hotlink))
    count=list.length
    for(let l of list){
      let forward=endpoint(l,'source')===center
      let other=endpoint(l,forward?'target':'source')
      if(!map.has(other)||other===center)continue
      edges.push({other,reverse:!forward,name:l.name,key:l.key,left:last(l[forward?'source':'target']),right:last(l[forward?'target':'source'])})
      if(edges.length===4)break
    }
  }
  if(!edges.length){
    typ='ownership'
    center=focus&&map.has(focus)&&!['package','attribute','port'].includes(map.get(focus).kind)?focus:nodes.find(x=>nodes.some(y=>y.owner===x.key))?.key||pack||nodes[0]?.key
    others=nodes.filter(x=>x.owner===center).slice(0,4)
    if(!others.length&&map.has(center)&&map.get(center).owner){
      let up=map.get(center).owner
      if(map.has(up)){center=up;others=nodes.filter(x=>x.owner===center).slice(0,4)}
    }
    count=nodes.filter(x=>x.owner===center).length
    edges=others.map(x=>({other:x.key,left:'',right:'',name:'包含',key:x.key,reverse:false}))
  }
  if(!center||!map.has(center))return {html:empty('此包没有可定位的图形节点','可在模型与参数中查阅原始声明。'),center:'',count:0}
  const root=map.get(center),selected=S.focus&&map.has(S.focus)&&within(S.focus)?S.focus:center
  S.focus=selected
  const a=edges.length,n=Math.max(1,a),W=760,H=Math.max(306,126*n+32)
  const cy=H/2, left=28,right=506,wide=226,gap=right-left-wide,rootH=Math.max(140,82+n*30)
  const edgeY=i=>cy+39+(i-(n-1)/2)*29
  const childY=i=>H/2+(i-(n-1)/2)*126
  const elements=[]
  function draw(x,y,w,h,obj,active,main,i){
    let kindText=kind(obj.kind),name=display(obj),english=obj.name,attrs=index.parameters.filter(z=>z.owner===obj.key)
    let line=main?'':edges[i].right
    const portRows=main?edges.map((k,j)=>[k.left,edgeY(j)-y]):[[line,79]]
    const pp=portRows.map(([name,yy])=>name?`<rect x="${main?w-5:-5}" y="${yy-5}" width="10" height="10" fill="${main?'#f3c642':'#fff'}" stroke="#373f42" stroke-width="1.4"/><text x="${main?w-15:15}" y="${yy+4}" text-anchor="${main?'end':'start'}" font-family="var(--mono)" font-size="13" fill="#48575a">${E(cut(name,24))}</text>`:'').join('')
    const fields=attrs.length&&(!main?!line:!edges.some(e=>e.left))?`<text x="14" y="${h-13}" font-size="12" fill="#52605f">${attrs.length} 个参数</text>`:''
    elements.push(`<g transform="translate(${x} ${y})" data-do="graph-node" data-key="${E(obj.key)}" class="graph-node" tabindex="0" role="button" aria-label="${E(name)}"><title>${E(obj.key)}</title>
      <path d="M0 0 H${w-11} L${w} 11 V${h} H0Z" fill="#fff" stroke="${active?'#363c3d':'#929e9e'}" stroke-width="${active?2:1.2}"/>
      <path d="M0 0 H${w-11} L${w} 11 V34 H0Z" fill="${main?'#292e31':active?'#ffedaf':'#e8edea'}"/>
      <path d="M0 0h5v34H0z" fill="${main||active?'#f3c642':'#959fa0'}"/>
      <text x="15" y="23" font-weight="650" font-size="15" fill="${main?'#fff':'#21262a'}">${E(cut(name,16))}</text>
      <text x="${w-11}" y="22" text-anchor="end" font-size="11" fill="${main?'#f3cd5e':'#536164'}">${E(cut(kindText,5))}</text>
      <text x="15" y="55" font-family="var(--mono)" font-size="13" fill="#475152">${E(cut(english,27))}</text>
      ${pp}${fields}
    </g>`)
  }
  const isLive=typ==='connection'
  let paths=edges.map((k,i)=>{
    let y=childY(i),from=isLive?edgeY(i):cy,to=y+(isLive?28:0),x1=left+wide+(isLive?6:0),x2=right-(isLive?6:0)
    let lane=x1+25+i*7,ly=to-11,lx=Math.max(lane+63,(x2+lane)/2)
    return `<g data-do="graph-edge" class="edge" data-key="${E(k.key)}"><title>${E(k.name)}</title><path d="M${x1} ${from} H${lane} V${to} H${x2}" fill="none" stroke="${isLive?'#466885':'#788689'}" stroke-width="${isLive?1.9:1.55}" ${isLive?'':'stroke-dasharray="5 4"'}/>
      <g transform="translate(${lx} ${ly})"><rect x="-75" y="-16" width="150" height="22" rx="2" fill="#f8faf8"/><text text-anchor="middle" y="0" font-size="13" font-weight="500" fill="#3a566f">${E(cut(k.name,19))}</text></g></g>`
  }).join('')
  draw(a?left:(W-wide)/2,cy-rootH/2,wide,rootH,root,selected===center,true,0)
  edges.forEach((l,i)=>draw(right,childY(i)-51,wide,102,map.get(l.other),selected===l.other,false,i))
  const info=isLive?`显示 ${a} / ${count} 条关联连接`:`显示 ${a} / ${count} 个直接成员`
  return {center,count,html:`<div class="drawing" id="drawing"><svg id="model-graphic" viewBox="0 0 ${W} ${H}" aria-label="按实际模型声明绘制的结构图" style="width:${S.zoom*100}%">${paths}${elements.join('')}</svg></div>
    <div class="graph-foot"><span class="flex gap6"><i class="sampleline ${isLive?'':'dashed'}"></i>${isLive?'模型声明的连接':'包含关系'}</span><span>${info}</span></div>`}
}
export function graphPanel(){
  const plot=objectGraph()
  return `<section class="panel diagram">
   <div class="panel-head"><h3>模型结构</h3>${button("page","打开拓扑","graph","small","data-page=topology")}${packSelect()}<div class="flex gap4">${square('minus','缩小','minus')}${square('fit','还原比例','fit')}${square('plus','放大','plus')}</div></div>
   <div class="canvas">${plot.html}</div></section>`
}
export function wireGraphic(report,side){
 const lines=(report?.changes||[]).slice(0,2)
 if(lines.length!==2)return ''
 const a=lines.map(x=>x[side].split(' ↔ ')),keys=Array.from(new Set(a.flat())).sort((x,y)=>x.localeCompare(y,'en',{numeric:true}))
 const left=keys.filter(x=>x.split('.')[0]===keys[0].split('.')[0]),right=keys.filter(x=>!left.includes(x))
 if(left.length!==2||right.length!==2)return ''
 const y=i=>40+i*60
 const wire=lines.map((row,i)=>{
    const l=left.indexOf(a[i].find(x=>left.includes(x))),r=right.indexOf(a[i].find(x=>right.includes(x)))
    return `<path d="M104 ${y(l)} H130 L215 ${y(r)} H242" stroke="${i===0?'#3d6285':'#a56712'}" stroke-width="2.5" fill="none" ${i?'stroke-dasharray="6 3"':''}/>`
 }).join('')
 const boxes=[left,right].map((g,j)=>g.map((pin,i)=>`<rect x="${j?242:12}" y="${y(i)-17}" width="92" height="34" fill="#fff" stroke="#59696d"/><text x="${j?288:58}" y="${y(i)+5}" text-anchor="middle" fill="#192027" font-size="14" font-family="var(--mono)">${E(pin)}</text>`).join('')).join('')
 return `<div class="wire-figure"><div>${side==='after'?'改动后':'改动前'}</div><svg viewBox="0 0 346 135" role="img" aria-label="端点连接示意">${wire}${boxes}</svg></div>`
}

