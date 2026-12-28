// Local titles and filenames stay on the workstation. Navigation uses scoped references.
const filters={linked:"有多器件网",other:"当前无可见网",unassigned:"上级待查",eligible:"通过预检",blocked:"预检受阻"};
const leaf=path=>path.split(/[\\/]/).pop();
const fmt=n=>n.toLocaleString("zh-CN");

export function atlasHeader(v,tabs,title,dom){
 const x=v.layoutAtlas;
 dom("strong","current-tab",v.title,tabs);
 dom("b","map-layout",x.designFiles+" 份设计文件",tabs);
 dom("small","map-file",x.include?"已展开连接器":"默认收起连接器",tabs);
 dom("h1","",x.exact||filters[x.filter]||v.title,title);
 dom("small","",x.total?"显示 "+(x.offset+1)+"–"+(x.offset+x.rows.length)+" / "+x.total+" 张":"未找到相符版图",title);
 if(x.repeatedTitleGroups)dom("small","tip","范围内有 "+x.repeatedTitleGroups+" 组同名版图",title)
}

export function drawAtlas(surface,v,dom){
 const a=v.layoutAtlas;
 const card=dom("section","layout-atlas",null,surface);
 const strip=dom("div","la-counts",null,card);
 for(const [name,value] of [["范围内版图",a.layouts],["默认可见",a.defaultVisibleLayouts],
       ["展开连接器可见",a.additionalWithConnectors],["暂无已核多器件网",a.withoutVerifiedNets]]){
  const box=dom("div","",null,strip);
  dom("b","",fmt(value),box);
  dom("span","",name,box)
 }
 const data=dom("div","la-data",null,card);
 const head=dom("div","la-row la-head",null,data);
 for(const name of ["版图与归属","文件与快照","器件","可见 / 已核网","待核网"])dom("span","",name,head);
 const peak=Math.max(1,...a.rows.map(r=>r.verified));
 for(const r of a.rows){
  const row=dom("div","la-row la-item",null,data);
  const identity=dom("div","la-title",null,row);
  dom("b","",r.titleCount?r.name:"无标题",identity).title=r.name;
  if(r.titleCount>1)dom("em","",r.titleCount+" 张同名",identity);
  dom("small",r.parent?"":"la-pending",r.parent?"所属 · "+(r.parentName||"未命名板"):"上级归属待查",identity);
  const file=dom("div","la-file",null,row);
  dom("span","",leaf(r.file),file).title=r.file;
  const location=r.line?"原件第 "+r.line+" 行":"内部标识 "+r.uuid.slice(0,12);
  dom("small","",r.sha.slice(0,12)+" · "+location,file).title=r.archive+" · "+r.uuid;
  const device=dom("div","la-devices",null,row);
  dom("b","",fmt(r.components),device);
  if(r.connectors){
   const flag=dom("small","",r.connectors+" 连接器",device);
   if(r.catalogFolds)flag.title="其中 "+r.catalogFolds+" 个仅按同文件已分类目录记录折叠显示"
  }
  const n=a.include?r.verified:r.visible;
  const count=dom("div","la-metric",null,row);
  dom("b","",fmt(n),count);
  dom("span",""," / "+fmt(r.verified),count);
  const bar=dom("div","la-bar",null,count);
  dom("i","la-all",null,bar).style.width=r.verified/peak*100+"%";
  dom("i","la-seen",null,bar).style.width=n/peak*100+"%";
  dom("div","la-tail"+(r.incomplete?" la-pending":""),fmt(r.incomplete),row)
 }
 if(!a.rows.length)dom("p","la-empty","本次筛选没有匹配项。可按文件名或完整图名继续查找。",data);
 const foot=dom("div","la-foot",null,card);
 dom("span","",a.include?"已包含连接器，按引脚核对。":"深色为默认可见网络，浅色为展开连接器后增加的网络。",foot);
 if(a.next!==null)dom("b","","还有 "+fmt(a.total-a.next)+" 张",foot)
}

const kindLabel={network_and_peers:"网名与对端不同",peers:"对端标注不同",network:"网名不同",
 left_only:"仅左侧有记录",right_only:"仅右侧有记录",ambiguous:"无法逐项配对",same:"标注相同"};
const viewLabel={all:"端号对照",changes:"标注差异",one_side:"单侧记录",shared:"相同标注",ambiguous:"待核标注"};

export function contrastHeader(v,tabs,title,dom){
 const x=v.layoutContrast;
 dom("strong","current-tab",v.title,tabs);
 dom("b","map-layout",x.left.ref,tabs);
 dom("small","map-file","按端号对照 · 已核多器件网",tabs);
 dom("h1","",x.terminal||viewLabel[x.view],title);
 dom("small","",x.total?"显示 "+(x.offset+1)+"–"+(x.offset+x.rows.length)+" / "+x.total+" 个":"本次未匹配",title);
 dom("small","tip",x.sameListedModel==null?"器件型号待核":x.sameListedModel?"资料所列型号相同":"资料所列型号不同",title)
}

export function drawLayoutContrast(surface,v,dom){
 const a=v.layoutContrast;
 const card=dom("section","layout-contrast",null,surface);
 const count=dom("div","lc-counts",null,card);
 for(const [name,n] of [["端号合计",a.allTerminals],["标注相同",a.counts.same],["标注差异",a.changed],
              ["单侧记录",a.counts.left_only+a.counts.right_only],["待核",a.counts.ambiguous]]){
  const span=dom("span","",null,count);
  dom("b","",fmt(n),span);dom("span","",name,span)
 }
 const panel=dom("div","lc-panel",null,card);
 const head=dom("div","lc-row lc-head",null,panel);
 function design(item,index){
  const side=dom("div","lc-scope",null,head);
  const id=dom("div","lc-id",null,side);
  dom("b","",item.title,id);
  dom("span","",item.model||"型号待查",id);
  dom("span","lc-file",leaf(a.files[index]),side).title=a.files[index];
  const origin=dom("small","",null,side);
  dom("span","",item.parentKnown?"归属 · "+(item.parent||"未命名板"):"归属待核",origin);
  dom("span","",item.sha.slice(0,12),origin)
 }
 design(a.left,0);
 const mid=dom("div","lc-centre",null,head);
 dom("b","",a.left.ref,mid);
 dom("small","","端号",mid);
 design(a.right,1);
 function terminal(row,info){
  const block=dom("div","lc-net",null,row);
  if(!info){dom("span","lc-empty","未进入已核投影",block);return}
  if(info.multiplicity>1){dom("span","lc-empty",info.multiplicity+" 条同号记录",block);return}
  const top=dom("div","lc-label",null,block);
  dom("b","",info.name,top);
  const source=dom("small","","焊盘 "+info.line+" 行",top);
  source.title="网络定义 "+info.netLine+" 行 · 引脚 "+info.pinLine+" 行";
  const bottom=dom("div","lc-peer",null,block);
  const n=info.peerCount;
  dom("span","",n==null?"对端待查":n+" 个对端",bottom);
  if(info.additionalLabels)dom("b","","仅此侧 "+info.additionalLabels,bottom);
  if(info.sample?.length){
   const sample=dom("span","lc-examples",info.sample.map(t=>t.ref+" · "+t.number).join("，"),bottom);
   sample.title=info.sample.map(t=>t.ref+" · "+t.number+"  第 "+t.line+" 行").join("\n")
  }
 }
 for(const r of a.rows){
  const row=dom("div","lc-row lc-line",null,panel);
  row.dataset.kind=r.kind;
  terminal(row,r.left);
  const key=dom("div","lc-centre",null,row);
  dom("b","",r.number,key);
  dom("small","",kindLabel[r.kind],key);
  terminal(row,r.right);
 }
 if(!a.rows.length)dom("p","la-empty","当前筛选没有可显示的端号。未进入投影不代表器件没有连接。",panel);
 const foot=dom("div","la-foot",null,card);
 dom("span","","对端按其他器件的位号和端号统计。每侧至多列两例，连接器计入总数。",foot);
 if(a.next!==null)dom("b","","另有 "+fmt(a.total-a.next)+" 个",foot)
}

// Each colour is local to one side. No line ever runs through the part or across designs.
export function padHeader(v,tabs,title,dom){
 const a=v.padContrast;
 dom("strong","current-tab",v.title,tabs);
 dom("b","map-layout","两个封装焊盘",tabs);
 dom("small","map-file","同位号 · 同端号 · 分别核对",tabs);
 dom("h1","",a.ref||a.designator||"两端的网络归属",title);
 dom("small","",a.checked+" 个位号可比",title);
 dom("small","",a.differences+" 个分网方式不同",title);
 if(a.total>1)dom("small","tip","第 "+(a.offset+1)+" / "+a.total+" 项",title)
}

function circuit(host,b,dom){
 const ns="http://www.w3.org/2000/svg";
 const pane=dom("div","pg-schematic",null,host);
 const drawing=document.createElementNS(ns,"svg");
 drawing.setAttribute("viewBox","0 0 100 100");
 drawing.setAttribute("preserveAspectRatio","none");
 drawing.setAttribute("aria-hidden","true");
 pane.append(drawing);
 function line(points,c){
  const e=document.createElementNS(ns,"polyline");
  e.setAttribute("points",points.map(([x,y])=>x+","+y).join(" "));
  e.setAttribute("class","pg-trace "+c);e.setAttribute("vector-effect","non-scaling-stroke");drawing.append(e)
 }
 function dot(x,y,tone,tip){
  const e=dom("i","pg-dot "+tone,null,pane);
  e.style.left=x+"%";e.style.top=y+"%";e.title=tip
 }
 function chip(data,cls){
  const el=dom("div","pg-device "+cls,null,pane);
  const id=dom("div","pg-ref",data.ref,el);
  if(data.value&&data.value!=="*")dom("b","",data.value,id);
  const model=data.model||"型号待查";
  dom("span","pg-model",model,el).title=model;
  return el
 }
 const main=chip(b.part,"pg-main");
 const portYs=[30,70];
 for(const [i,g] of b.groups.entries()){
  const tone=i===1?"pg-b":"pg-a";
  const group=b.points.map((r,i)=>r.network===g.id?i:-1).filter(j=>j!==-1);
  const count=g.samples.length;
  const ys=b.split?(count===2?[portYs[i]-10,portYs[i]+10]:[portYs[i]]):
      count===4?[14,38,62,86]:count===3?[21,50,79]:count===2?[30,70]:[50];
  let tag=dom("div","pg-net "+tone+(i===1?" pg-below":""),g.name,pane);
  tag.title=g.name+" · 原件第 "+g.line+" 行";
  const target=group.map(j=>portYs[j]).concat(ys);
  const top=Math.min(...target),bottom=Math.max(...target);
  if(top<bottom)line([[50,top],[50,bottom]],tone);
  for(const j of group){
   const y=portYs[j],p=b.points[j];
   line([[35,y],[50,y]],tone);
   dot(35,y,tone,p.number+" · 焊盘记录 "+p.line+" 行");
   const l=dom("b","pg-point "+tone,p.number,pane);l.style.top=y+"%";
   l.title=p.number+" · 引脚记录 "+p.pinLine+" 行"
  }
  for(const [j,peer] of g.samples.entries()){
   const y=ys[j];
   line([[50,y],[64,y]],tone);
   const card=chip(peer,"pg-peer");
   card.style.top=y+"%";
   const id=dom("b","pg-other "+tone,peer.number,pane);id.style.top=y+"%";
   id.title=peer.ref+" · "+peer.number+" · 焊盘记录 "+peer.padLine+" 行";
   dot(64,y,tone,id.title)
  }
  if(!count){
   const folded=dom("small","pg-folded","对端已收起",pane);
   folded.style.top=ys[0]+"%"
  }
  for(const y of new Set(target)){
   if((y>top&&y<bottom)||top!==bottom&&group.some(q=>portYs[q]===y)&&ys.includes(y)){
    const e=dom("i","pg-joint "+tone,null,pane);e.style.top=y+"%"
   }
  }
 }
 main.title=b.part.ref+" · 器件记录 "+b.part.line+" 行"
}

export function drawPadContrast(surface,v,dom){
 const a=v.padContrast;
 const layout=dom("section","pad-comparison",null,surface);
 if(!a.total){
  dom("p","pg-no-result",a.designator?"该位号不满足比较条件。需要两侧各有唯一实例、两个已核封装焊盘与一致端号。":"可比记录中未发现一侧同网、另一侧分网的情形。",layout);
  return
 }
 const trail=dom("div","pg-index",null,layout);
 for(const r of a.shown)dom("span",a.ref===r?"pg-active":"",r,trail);
 dom("small","",a.sameModel==null?"型号待查":a.sameModel?"两份资料所列型号相同":"两份资料所列型号不同",trail);
 const pair=dom("div","pg-pair",null,layout);
 for(const [i,b] of [a.left,a.right].entries()){
  const panel=dom("section","pg-card",null,pair);
  const head=dom("div","pg-title",null,panel);
  const id=dom("div","pg-id",null,head);
  dom("b","",b.title,id);
  dom("strong",b.split?"":"pg-shared",b.split?"两个不同网络":"两端同网",id);
  dom("span","",leaf(a.files[i]),head).title=a.files[i];
  circuit(panel,b,dom);
  const wr=dom("div","pg-basis",null,panel);
  for(const [j,p] of b.points.entries()){
   const g=b.groups.find(x=>x.id===p.network);
   const cell=dom("div","pg-proof "+(b.split&&j?"pg-b":"pg-a"),null,wr);
   dom("b","",b.part.ref+" · "+p.number,cell);
   dom("span","","焊盘 "+p.line+" 行",cell);
   dom("span","","网络 "+g.line+" 行",cell)
  }
  const limits=dom("div","pg-source",null,wr);
  const extras=b.groups.reduce((s,g)=>s+g.omitted+g.folded,0);
  const slots=b.proof.blankSlots;
  const audit=dom("small","","封装 2 个焊盘"+(slots?" · 另有 "+slots+" 条空记录":"")+(extras?" · 另 "+extras+" 个对端":""),limits);
  audit.title="封装行 "+b.proof.footprintLines.join("、")+(slots?" · 空记录例 "+b.proof.examples.join("、"):"");
  dom("small","",b.sha.slice(0,12),limits)
 }
 dom("div","pg-note","线条表示同网成员，图中每侧独立配色。没有绘制器件内部通路。",layout)
}
