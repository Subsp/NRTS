// Containment rails are charcoal. Dashed file/placement witnesses are not wires.
const fileName=v=>v.split(/[\\/]/).pop();

export function indexHeader(v,tabs,title,dom){
 const x=v.projectIndex;
 dom("strong","current-tab",v.title,tabs);
 dom("b","map-layout",x.name,tabs);
 dom("small","map-file",x.projectConnections?"正式关系另见工程拓扑":"暂无正式接线",tabs);
 dom("h1","",x.name,title);
 dom("small","",x.view==="children"?x.children+" 个直属部件":x.ports+" 个正式端口",title);
 if(x.total)dom("small","",x.offset+1+"–"+(x.offset+x.rows.length)+" / "+x.total,title);
 const k=x.statuses.corroborated||0;
 if(x.view==="ports"&&x.total)dom("small","tip",k+" 个设计实例互证 · "+(Object.values(x.statuses).reduce((s,b)=>s+b,0)-k)+" 个待查",title)
 else dom("small","tip","正式归属与文件引用",title)
}

export function drawIndex(surface,v,dom){
 const x=v.projectIndex;
 const ports=x.view==="ports";
 const card=dom("section","ix-project",null,surface);
 const key=dom("div","ix-key",null,card);
 dom("span","ix-belongs",ports?"端口归属":"部件归属",key);
 dom("span","ix-cite",ports?"实例互证":"直接引用",key);
 dom("small","",ports?"只核对资料中的实例，未确认端子接线":"仅显示当前层，按正式端口数排序",key);
 const figure=dom("div","ix-body",null,card);
 const root=dom("div","ix-owner",null,figure);
 dom("small","",ports?"所属对象":"当前层级",root);
 dom("strong","",x.name,root);
 dom("span","",ports?x.ports+" 个端口":x.children+" 个下级部件",root);
 const group=dom("div","ix-rows",null,figure);
 if(!x.rows.length)dom("div","ix-empty",ports?"本次范围没有匹配的正式端口。":"当前对象没有直属部件。",group);
 for(const row of x.rows){
  const rail=dom("div","ix-rail"+(ports?" ix-port-row":""),null,group);
  const part=dom("section","ix-part",null,rail);
  dom("b","",row.name,part);
  if(!ports){
   dom("small","",row.ports+" 个端口"+(row.children?" · "+row.children+" 个子部件":""),part);
   const doc=dom("div","ix-files"+(!row.files.length?" ix-unresolved":""),null,rail);
   if(row.files.length){
    const first=row.files[0];
    const el=dom("span","",fileName(first.file),doc);
    el.title=row.files.map(v=>v.file+" · "+v.sha.slice(0,12)).join("\n");
    const extra=row.fileCount>1?" · 另有 "+(row.fileCount-1)+" 份":"";
    dom("small","",first.sha.slice(0,12)+" · 本文件 "+first.count+" 处引用"+extra,doc)
   }else dom("span","",row.references?"引用尚未定位":"无直接文献引用",doc);
   if(row.unchecked||Object.keys(row.errors).length)dom("small","ix-alert","另有引用未核对",doc);
   continue
  }
  dom("small","","正式端口",part);
  if(!row.component){
   const warning=dom("div","ix-unresolved",null,rail);
   dom("b","","待查",warning);
   dom("span","",row.problem,warning);
   continue
  }
  const match=dom("div","ix-match",null,rail);
  const chips=dom("div","ix-trail",null,match);
  for(const [i,r] of [row.sheet,row.board].entries()){
   const el=dom("div","ix-side",null,chips);
   dom("small","",(i?"版图":"图页")+" · "+r.line+" 行",el);
   dom("b","",r.name+" / "+r.ref,el).title="实例标识在第 "+r.keyLine+" 行"
  }
  const desc=dom("div","ix-chip",null,chips);
  dom("small","",row.connector?"连接器 · 默认收起":"库型号",desc);
  dom("b","",row.model||"型号未列",desc);
  dom("small","ix-source",fileName(row.file)+" · "+row.sha.slice(0,12),match).title=row.file
 }
 if(x.next!==null)dom("div","ix-more","另有 "+(x.total-x.next)+" 项，可继续看下一组。",card)
}
