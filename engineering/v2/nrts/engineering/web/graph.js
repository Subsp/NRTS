import {S,E,$,I,button,square,badge,panel,empty,fmt,opt,data,last,kindName,writable,head,isMain} from './ui.js'
const dictionary={ReportedSimulation:'仿真工况',ReportedLogic:'图像处理逻辑',ReportedIntegration:'集成状态',AXU5EVB_P_Test:'仿真平台',simulatedSensor:'模拟传感器',networkInput:'网络输入',processing:'图像处理',classifier:'分类器',frameMemory:'帧存储',classifyImage:'分类图像',storeImage:'存储图像',toClassifier:'分类输出',toMemory:'存储输出',imageInput:'图像输入',widthPixels:'图像宽度',heightPixels:'图像高度',paddedWidthPixels:'补齐宽度',bitsPerSample:'每样本位数',pixelsPerBeat:'每拍像素',classifierBits:'分类位宽',memoryBits:'存储位宽',clockRate:'时钟频率',encodingChain:'编码链路',sensorHead_IMX455:'传感器头板',D00_Review:'平台板级互连',powerLoad:'功率负载',System:'系统',Workshop:'工作区'}
export const display=o=>dictionary[typeof o==='string'?last(o):o?.name]||((typeof o==='string')?last(o):o?.name)||'未命名'
export const unit=x=>x.unit?x.unit.split('::').pop():/Pixels$/.test(x.name)?'像素':/Bits$/.test(x.name)||x.name==='bitsPerSample'?'位':x.name==='pixelsPerBeat'?'像素':''
export const kind=t=>kindName[t]||t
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
export const narrowGraph=matchMedia('(max-width:600px)')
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
  // On narrow windows keep all endpoints in view by routing down the left margin.
  const stacked=narrowGraph.matches,a=edges.length,n=Math.max(1,a),wide=226,rootH=Math.max(140,82+n*30)
  const W=stacked?306:760,H=stacked?rootH+28+138*a:Math.max(306,126*n+32)
  const cy=stacked?14+rootH/2:H/2,left=stacked?62:28,right=stacked?62:506
  const edgeY=i=>cy+39+(stacked?-1:1)*(i-(n-1)/2)*29
  const childY=i=>stacked?rootH+101+i*138:H/2+(i-(n-1)/2)*126
  const elements=[]
  // Truncate by rendered width so CJK names and model identifiers cannot overlap a port or type.
  const ruler=document.createElement('canvas').getContext('2d')
  const style=getComputedStyle(document.documentElement)
  const face=style.getPropertyValue('--nr-font')||'sans-serif',mono=style.getPropertyValue('--nr-code')||'monospace'
  function fit(text,width,font){
    ruler.font=font
    const label=String(text??''),chars=Array.from(label).slice(0,80)
    if(chars.join('')===label&&ruler.measureText(label).width<=width)return E(label)
    while(chars.length&&ruler.measureText(chars.join('')+'…').width>width)chars.pop()
    return E(chars.join('')+'…')
  }
  function draw(x,y,w,h,obj,active,main,i){
    const name=display(obj),kindText=kind(obj.kind),attrs=index.parameters.filter(z=>z.owner===obj.key)
    const portRows=main?edges.map((k,j)=>[k.left,edgeY(j)-y]):[[edges[i].right,79]]
    const onRight=main&&!stacked
    const pp=portRows.map(([port,yy])=>port?`<rect x="${onRight?w-5:-5}" y="${yy-5}" width="10" height="10" rx="2" fill="${main?'#f3c642':'#fff'}" stroke="#35444b" stroke-width="1.5"/><text x="${onRight?w-15:15}" y="${yy+4}" text-anchor="${onRight?'end':'start'}" font-family="var(--nr-code)" font-size="13" fill="#435760"><title>${E(port)}</title>${fit(port,w-30,'13px '+mono)}</text>`:'').join('')
    const attr=attrs[0],alias=name!==obj.name?obj.name:obj.type
    const key=attr?display(attr):alias||(typ==='ownership'?'直接成员':'端口')
    const value=attr?[attr.value??'—',unit(attr)].filter(v=>v!=='').join(' '):alias?'':String(index.objects.filter(z=>z.owner===obj.key&&(typ==='ownership'||z.kind==='port')).length)
    const ink=active?'#fff':'#20272b',accent=active?'#f3c642':'#526a78'
    elements.push(`<g transform="translate(${x} ${y})" data-do="graph-node" data-key="${E(obj.key)}" class="graph-node" tabindex="0" role="button" aria-pressed="${active}" aria-label="${E(name)}"><title>${E(obj.key)}${attr?' · '+E(key)+' '+E(value):''}</title>
      <rect width="${w}" height="${h}" rx="6" fill="#fff"/>
      <path d="M0 34V6Q0 0 6 0H${w-6}Q${w} 0 ${w} 6V34Z" fill="${active?'#22282c':'#eaf0ef'}"/>
      <rect class="node-shell" width="${w}" height="${h}" rx="6" fill="none" stroke="${active?'#22282c':'#92a3a6'}" stroke-width="${active?2:1.3}"/>
      <g transform="translate(11 9)" color="${accent}">${I('box',16)}</g>
      <text x="34" y="22" font-weight="650" font-size="15" fill="${ink}">${fit(name,w-108,'650 15px '+face)}</text>
      <text x="${w-12}" y="21" text-anchor="end" font-size="12" fill="${accent}">${fit(kindText,52,'12px '+face)}</text>
      <g font-family="var(--nr-code)" font-size="12" fill="#53646b">
       <text x="14" y="55">${fit(key,w-(value?92:28),'12px '+mono)}</text>
       <text x="${w-14}" y="55" text-anchor="end" fill="#20272b" font-weight="600">${fit(value,65,'600 12px '+mono)}</text>
      </g>
      <path d="M14 65H${w-14}" stroke="#e2e8e7"/>
      ${pp}
    </g>`)
  }
  const isLive=typ==='connection'
  let paths=edges.map((k,i)=>{
    let y=childY(i),from=isLive?edgeY(i):cy,to=y+(isLive?28:0),x1=stacked?left-(isLive?6:0):left+wide+(isLive?6:0),x2=right-(isLive?6:0)
    let lane=stacked?44-i*10:x1+25+i*7,ly=stacked?y-64:to-11,lx=stacked?right+wide/2:Math.max(lane+63,(x2+lane)/2)
    return `<g data-do="graph-edge" class="edge" data-key="${E(k.key)}"><title>${E(k.name)}</title><path d="M${x1} ${from} H${lane} V${to} H${x2}" fill="none" stroke-linejoin="round" stroke="${isLive?'#446982':'#788689'}" stroke-width="${isLive?1.9:1.55}" ${isLive?'':'stroke-dasharray="5 4"'}/>
      <g transform="translate(${lx} ${ly})"><rect x="-75" y="-16" width="150" height="22" rx="4" fill="#f7f9f8"/><text text-anchor="middle" y="0" font-size="13" font-weight="500" fill="#3a566f">${fit(k.name,142,'500 13px '+face)}</text></g></g>`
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
    return `<path d="M104 ${y(l)} H130 L215 ${y(r)} H242" stroke="${i===0?'#446982':'#a56712'}" stroke-width="2.5" fill="none" ${i?'stroke-dasharray="6 3"':''}/>`
 }).join('')
 const boxes=[left,right].map((g,j)=>g.map((pin,i)=>`<rect x="${j?242:12}" y="${y(i)-17}" width="92" height="34" rx="6" fill="#fff" stroke="#59696d"/><text x="${j?288:58}" y="${y(i)+5}" text-anchor="middle" fill="#192027" font-size="14" font-family="var(--mono)">${E(pin)}</text>`).join('')).join('')
 return `<div class="wire-figure"><div>${side==='after'?'改动后':'改动前'}</div><svg viewBox="0 0 346 135" role="img" aria-label="端点连接示意">${wire}${boxes}</svg></div>`
}

