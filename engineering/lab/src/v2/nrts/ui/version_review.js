// A different row for each historical revision. Never join equal port labels across rows.
const identity=o=>o.name+" · 修订 "+o.revision;
const count=v=>{
 const r=v.versionReview;
 const last=r.offset+(r.detail?1:v.nodes.length);
 return r.total?((last===r.offset+1?"第 "+last:r.offset+1+"–"+last)+" / "+r.total+" 项"):"没有对应变化"
};

export function versionNav(v,nav,{group,by,dom}){
 const c=v.versionReview;
 by("tree-title").textContent="比较范围";
 for(const [i,item] of c.sides.entries()){
  group(nav,i?"对照":"起点");
  if(c.sides[0].name!==c.sides[1].name)dom("div","progress-item",item.name,nav).title=item.name;
  dom("div","progress-item current","修订 "+item.revision,nav)
 }
}
export function versionHeader(v,tabs,bar,title,dom){
 const r=v.versionReview;
 dom("strong","current-tab",r.label,tabs);
 dom("small","","历史对照 · 只读",bar);
 dom("strong","",count(v),bar);
 dom("h1","",v.title,title).title=v.title
}
export function versionDetails(v,title,box,dom){
 const r=v.versionReview;
 delete title.dataset.id;title.title="";
 dom("strong","","比较依据",title);
 const caption=r.area==="sources"?"保存的快照和引用不能证明当前原件未改动。":
  r.area==="issues"?"移出待查记录不代表问题已解决。":
  r.area==="checks"?"按各自的适用条件求值，缺值不能算满足。":
  v.links?.length?"线条只连接同一修订中的两个端口。仅有向流标箭头。":
  r.area==="values"?"数值仅在用途、工况、单位、沿革和证据均可比时相减。":
  "可以问“接线怎么变了”“只看端口”或“资料有变化吗”。";
 dom("p","edition-hint",caption,box)
}

function device(dom,host,p){
 const card=dom("div","edition-port",null,host);
 dom("strong","",p.detail,card);
 dom("span","",p.name,card)
}

export function drawVersion(surface,v,dom){
 const c=v.versionReview;
 const sheet=dom("section","edition-sheet",null,surface);
 sheet.dataset.area=c.area;
 sheet.dataset.detail=String(c.detail);
 const index=new Map(v.nodes.map(n=>[n.id,n]));
 if(!c.detail){
  const head=dom("div","edition-names",null,sheet);
  for(const [i,s] of c.sides.entries())dom("strong","",(i?"对照　":"起点　")+identity(s),head);
  if(!v.nodes.length){
   dom("div","edition-empty","当前范围没有对应记录。",sheet);
   return
  }
  for(const n of v.nodes){
   const row=dom("article","edition-item",null,sheet);
   row.dataset.tone=n.tone;
   dom("strong","",n.name,row);
   dom("span","",n.detail,row);
   if(n.tag)dom("small","",n.tag,row)
  }
  return
 }
 for(const [i,slot] of ["before","after"].entries()){
  const box=dom("article","edition-snapshot",null,sheet);
  box.dataset.side=slot;
  dom("strong","edition-stamp",(i?"对照　":"起点　")+identity(c.sides[i]),box);
  const link=v.links.find(e=>e.a===slot+"a"&&e.b===slot+"b");
  if(link){
   const path=dom("div","edition-path",null,box);
   path.dataset.role=link.role;
   device(dom,path,index.get(link.a));
   const middle=dom("div","edition-bridge",null,path);
   const line=dom("div","edition-line",null,middle);
   line.dataset.directed=String(link.directed);
   dom("span","",link.label,middle);
   dom("small","",({interface:"接口配接",flow:"有向流",connection:"结构连接"})[link.role],middle);
   dom("i","edition-dot start",null,path);
   dom("i","edition-dot end"+(link.directed?" arrow":""),null,path);
   device(dom,path,index.get(link.b))
  }else{
   const p=index.get(slot);
   const body=dom("div","edition-field",null,box);
   dom("b","",p.name,body);
   if(p.detail)dom("span","",p.detail,body)
  }
 }
}

// The host supplies the exact model units, change bounds and declared values.
// No raw syntax or numeric conversion is interpreted by the browser.
export function updateNavigation(v,nav,{by,dom}){
 const p=v.publication,change=v.sourceContrast;
 by("tree-title").textContent=p?"保存范围":"原生模型";
 if(p){
  dom("div","progress-item current","本机版本 · 修订 "+p.revision,nav);
  dom("div","progress-item",p.files+" 份模型文本",nav);
  if(p.imported)dom("div","progress-item","来自导入 "+p.imported+" 份",nav);
  dom("div","progress-item",p.sourceCount+" 份外部资料有引用",nav)
 }else if(change){
  dom("div","progress-item",change.name,nav).title=change.name;
  const parts=change.path.split("::");
  for(const name of parts.slice(-5))dom("div","progress-item"+(name===parts.at(-1)?" current":""),name,nav).title=name
 }else{
  dom("div","progress-item current","换版范围",nav);
  dom("div","progress-item",v.unitReview.updated+" 份原件有变化",nav);
  dom("div","progress-item","保留本地编辑 "+v.unitReview.retained+" 份",nav)
 }
}
export function updateHeader(v,tabs,bar,heading,dom){
 const c=v.sourceContrast,p=v.publication,r=v.unitReview;
 const label=p?"保存预览":r?"换版预览":"声明对照";
 dom("strong","current-tab",label,tabs);
 if(p){
  dom("strong","","本机版本 · 修订 "+p.revision,bar);
  dom("span","",p.files+" 份模型文本",bar);
  dom("span","","待确认",bar);
  dom("h1","",v.title,heading);
  const start=p.offset||0;
  dom("small","","第 "+(start+1)+"–"+(start+v.nodes.length)+" / "+p.total+" 项",heading)
 }else{
  if(c){
   dom("strong","",c.name,bar);
   dom("span","","第 "+c.line+" 行",bar)
  }else dom("strong","",r.updated+" 份原件变化",bar);
  const state=c?.conflict?"双方有改动":r?.blocked.length?"未通过":"原件只读";
  dom("span",c?.conflict||r?.blocked.length?"edition-alert":"",state,bar);
  dom("h1","",c?c.path.split("::").slice(-2).join(" / "):v.title,heading).title=c?.path||v.title
 }
}
export function updateDetails(v,title,box,dom){
 const c=v.sourceContrast,p=v.publication,r=v.unitReview;
 delete title.dataset.id;title.title="";
 dom("strong","",p?"保存内容":c?"声明原行":"复核结果",title);
 if(p){
  const summary=dom("div","edition-out",null,box);
  dom("strong","",p.files+" 份完整模型文本与核验清单，含导入副本 "+p.imported+" 份。",summary);
  dom("p","",p.citationCount+" 条引用。仅本机保存，不打包外部资料原件及对话。",summary)
 }else if(c){
  dom("small","","第 "+c.line+" 行 · 仅在本机显示",title);
  for(const [side,label] of [["local","草稿"],["incoming","原件"]]){
   const line=dom("div","edition-decl",null,box);
   dom("b","",label,line);
   dom("code","",c[side].text,line)
  }
 }else{
  dom("p","edition-hint","更新副本 "+r.direct+" 份，关联复核 "+r.dependent+" 份。原有编辑保留 "+r.retained+" 份。",box);
  dom("p","edition-hint","约束满足 "+r.checks.satisfied+" 条，违反 "+r.checks.violated+" 条，待核 "+r.checks.undecided+" 条，不适用 "+r.checks.not_applicable+" 条。",box)
 }
}
export function drawContrast(surface,v,dom){
 const c=v.sourceContrast;
 const sheet=dom("section","edition-compare",null,surface);
 const hint=c.conflict?"同一文件两边都改过，保留当前草稿":c.blocked?"未通过换版核验，保留当前草稿":
            c.pending?"待确认 · 尚未替换草稿":"只读对照 · 尚未替换草稿";
 sheet.dataset.state=c.blocked?"blocked":c.conflict?"conflict":c.pending?"preview":"reading";
 const line=dom("div","edition-pair",null,sheet);
 for(const [key,name] of [["local","本地草稿"],["incoming","外部原件"]]){
  const group=dom("div","edition-side",null,line);
  dom("span","",name,group);
  dom("strong","",c[key].value,group)
 }
 dom("div","edition-decision",hint,sheet);
 if(v.unitReview){
  const checks=v.unitReview.checks;
  const status=dom("div","edition-verdict",null,sheet);
  const tags=[];
  for(const [key,name] of [["satisfied","满足"],["violated","违反"],["undecided","待核"],["not_applicable","不适用"]]){
   if(checks[key])tags.push(name+" "+checks[key]+" 条")
  }
  status.textContent=tags.length?"约束复核　"+tags.join(" · "):"没有已声明的可核验约束"
 }
}

export function drawPublication(surface,v,dom){
 const ledger=dom("section","edition-ledger",null,surface);
 ledger.setAttribute("aria-label","本组版本差异");
 for(const item of v.nodes){
  const row=dom("div","publication-row",null,ledger);
  dom("small","",item.tag||"内容",row);
  dom("strong","",item.name,row);
  dom("span","",item.detail,row)
 }
}

// Every column is scoped to its own revision. Units come from the same
// receipts as the checked conflict, never from parsing the agent's words.
const mergeColumns=[["base","共同起点"],["current","当前草稿"],["proposed","传入版本"]];

export function mergeNav(v,nav,{by,dom,group}){
 const c=v.divergence;
 by("tree-title").textContent="合并范围";
 for(const [key,label] of mergeColumns){
  group(nav,label);
  const name=key==="proposed"?c.proposed:c.current;
  dom("div","progress-item",name,nav).title=name;
  dom("div","progress-item current","修订 "+c.revisions[key],nav)
 }
}
export function mergeHeader(v,tabs,bar,heading,dom){
 const c=v.divergence,end=c.offset+c.rows.length;
 dom("strong","current-tab","方案合并",tabs);
 dom("strong","",c.total===1?"1 项分歧":"第 "+(c.offset+1)+"–"+end+" 项 / 共 "+c.total+" 项",bar);
 dom("small","","未合并",bar);
 dom("h1","",v.title,heading).title=v.title
}
export function mergeDetails(v,title,box,dom){
 delete title.dataset.id;title.title="";
 dom("strong","","如何处理分歧",title);
 const c=v.divergence;
 const cue=c.offset+c.rows.length<c.total?"可说“查看下一组”":
     (c.total===1?"可说“保留当前值”":"按部件或序号说出保留值");
 dom("p","edition-hint merge-hint",cue+"，核验并确认后才合并。",box)
}
export function drawMerge(surface,v,dom){
 const c=v.divergence;
 const sheet=dom("section","edition-sheet merge-sheet",null,surface);
 sheet.setAttribute("aria-label","合并前的参数对照");
 for(const r of c.rows){
  const card=dom("article","merge-difference",null,sheet);
  const title=dom("header","",null,card);
  dom("span","merge-index","第 "+r.position+" 项",title);
  const path=dom("div","merge-path",null,title);
  dom("span","",r.path.slice(0,-1).join(" / "),path);
  dom("strong","",r.path.at(-1),path);
  const values=dom("div","merge-values",null,card);
  for(const [key,label] of mergeColumns){
   const cell=dom("div","",null,values);
   cell.dataset.side=key;
   dom("span","",label,cell);
   dom("strong","",r[key],cell);
   dom("small","","修订 "+c.revisions[key],cell)
  }
 }
}
