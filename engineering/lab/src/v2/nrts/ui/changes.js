// Read-only rendering of the host's current change group. It cannot manufacture
// commands, name a different terminal or include a change from the next group.
const state=v=>!v.eligible?"校验未通过":v.unshown?"尚有 "+v.unshown+" 项未展示":v.undo?"待确认撤销":"尚未写入";
const range=v=>v.total===1?"1 项变更":"第 "+(v.offset+1)+(v.shown>1?"–"+(v.offset+v.shown):"")+" 项，共 "+v.total+" 项";
const links=v=>Object.values(v.connections);

export function changeNav(scene,nav,{by,group,button,dom}){
 const v=scene.changeReview;
 by("tree-title").textContent="本次修改";
 group(nav,"变更预览");
 dom("p","change-range",range(v),nav);
 if(v.offset)button(nav,"上一组","plain","back");
 if(v.offset+v.shown<v.total)button(nav,"下一组","plain","go");
 group(nav,"继续核对");
 if(v.team)button(nav,"查看分工结果","plain","tree");
 if(!v.undo&&v.direct+v.dependent)button(nav,"查看影响范围","plain","branch");
 if(Object.values(v.checks).some(Boolean))button(nav,"查看核验结果","plain","source");
 if(v.eligible)button(nav,"取消预览","plain","back")
}

export function changeHeader(scene,tabs,bar,title,dom){
 const v=scene.changeReview;
 dom("strong","current-tab",scene.title,tabs);
 dom("small","",state(v),tabs);
 dom("strong","",range(v),bar);
 if(v.dependent)dom("small","","另有 "+v.dependent+" 项依赖",bar);
 dom("h1","",v.merge?"合入方案 · "+v.merge.name:links(v).length?(v.undo?"撤销范围":"端口与连接"):v.undo?"恢复上一版":"拟议变更",title);
 if(v.merge)dom("small","","传入修订 "+v.merge.revision+" · 当前草稿",title);
 else if(links(v).length)dom("small","","仅设计声明",title)
}

export function changeLegend(v){
 return links(v).length?"虚线为待变更的连接。未确认传输方向或实物配接。":
        !v.eligible?"本次提议未通过，不能写入。":v.undo?"生成新修订，保留现有历史。":
        v.unshown?"查看其余修改后才能确认。":"确认前，当前草稿保持不变。"
}

export function changeDetails(v,title,box,dom){
 const r=v.changeReview;
 dom("strong","","核验结果",title);
 if(r.team)dom("small","",r.team.summary,title);
 if(r.reproducedFormalFields)dom("small","","原工程 "+r.reproducedFormalFields+" 处字段已复核 · 本地设计不继承原件依据",title);
 const row=dom("div","change-checks",null,box);
 let count=0;
 for(const [k,label] of [["violated","违反"],["undecided","待查"],["satisfied","满足"],["not_applicable","不适用"]]){
  if(!r.checks[k])continue;
  const tag=dom("b","",r.checks[k]+" 项"+label,row);
  tag.dataset.outcome=k;
  count++
 }
 if(!count)dom("span","","没有可求值的规则，未判定工程可行性。",row);
 const files=new Set(links(r).map(c=>c.file));
 if(files.size)dom("p","change-sources","模型文件　"+[...files].join("、"),box);
 else if(r.dependent||r.direct)dom("p","change-sources","已有声明　直接 "+r.direct+" 项　间接 "+r.dependent+" 项",box)
}

function terminal(parent,x,dom){
 const el=dom("div","change-terminal",null,parent);
 el.dataset.id=x.id;el.dataset.owner=x.owner;el.title=x.path;
 dom("strong","",x.ownerName,el);
 dom("span","",x.portName,el)
}

export function drawChanges(surface,scene,dom){
 const v=scene.changeReview;
 const pane=dom("div","change-review",null,surface);
 pane.dataset.status=v.eligible?"proposed":"blocked";
 pane.dataset.many=String(v.shown>2);
 for(const n of scene.nodes){
  const c=v.connections[n.id];
  if(!c){
   const box=dom("article","change-item",null,pane);
   box.dataset.risk=n.tone;
   dom("span","change-op",n.tag||(v.undo?"恢复文件":"修改"),box);
   dom("b","",n.name,box);
   dom("span","change-description",n.detail,box);
   continue
  }
  const pair=dom("article","change-pair",null,pane);
  pair.dataset.action=c.side;pair.dataset.edge=c.id;
  terminal(pair,c.ends[0],dom);
  const line=dom("div","change-wire",null,pair);
  const op=c.side==="remove"?"拟移除":v.undo?"拟恢复":"拟新增";
  const name=dom("b","",c.caption,line);
  name.title=c.name;
  dom("div","change-track",null,line).setAttribute("aria-hidden","true");
  dom("span","",op+(c.kind==="InterfaceUsage"?"接口":"连接"),line);
  terminal(pair,c.ends[1],dom)
 }
}
