// Coverage uses record counts on the same scale. Locations are not issue totals.
const count=n=>n.toLocaleString("zh-CN");
function metrics(v){
 const a=v.gapOverview;
 if(a.view==="pages")return [[a.uniqueAffectedPages,"受影响页"],[a.pageOverlap,"两类均有"],[a.unlocatedPageRecords,"缺页码记录"]];
 if(!a.snapshotOnly)return [[a.locatedPads,"已定位焊盘"],[a.verifiedGroups,"版图内标注组"],[a.padsWithCaseHint,"有大小写线索"]];
 return [[a.records,"原始记录"],[a.documents,"涉及资料"],[a.kinds,"问题类型"]]
}
export function coverageHeader(v,tabs,title,dom){
 const a=v.gapOverview;
 dom("strong","current-tab","资料核对",tabs);
 dom("small","",a.snapshotOnly?"工程快照":"已回读设计原件",tabs);
 dom("h1","",v.title,title);
 if(a.file)dom("small","",a.file,title).title=a.file;
 if(a.total>a.rows.length)dom("small","tip",(a.offset+1)+"–"+(a.offset+a.rows.length)+" / "+a.total+" 组",title)
}
export function drawCoverage(surface,v,dom){
 const a=v.gapOverview;
 const box=dom("section","coverage",null,surface);
 box.dataset.mode=a.view;
 box.setAttribute("aria-label",v.title);
 const head=dom("header","",null,box);
 for(const [n,title] of metrics(v)){
  const stat=dom("div","",null,head);
  dom("strong","",count(n),stat);
  dom("span","",title,stat)
 }
 const rows=dom("div","coverage-list",null,box);
 const hasBars=a.view!=="pages";
 if(!a.rows.length)dom("p","",!a.records?"此范围没有待核记录。":"当前范围没有符合条件的分组。",rows);
 for(const r of a.rows){
  const row=dom("article","",null,rows);
  const desc=dom("div","",null,row);
  dom("strong","",r.title,desc).title=r.title;
  dom("small","",r.detail,desc).title=r.detail;
  if(hasBars){
   const bar=dom("div","coverage-bar",null,row);
   const mark=dom("i","",null,bar);
   mark.style.width=(a.scale?100*r.count/a.scale:0)+"%";
   bar.setAttribute("aria-hidden","true")
  }
  dom("b","",count(r.count)+" 条",row)
 }
 const footer=dom("footer","",null,box);
 if(a.view==="overview"&&a.imageReports+a.noTextReports){
  dom("strong","",a.uniqueAffectedPages+" 页",footer);
  dom("span","","有图片或正文待核，其中 "+a.pageOverlap+" 页同时遇到两类问题。",footer)
 }
 if(!a.snapshotOnly&&a.unlocatedPads)dom("span","",a.unlocatedPads+" 条未定位，未计入版图组。",footer);
 if(a.caseHintsOnly)dom("span","","仅列同版图存在大小写近名的标注。",footer)
}

export function pictureHeader(v,tabs,title,dom){
 const pic=v.slidePicture;
 dom("strong","current-tab","图面原件",tabs);
 dom("small","",pic.filename,tabs).title=pic.filename;
 dom("h1","",v.title,title);
 dom("small","", "第 "+(pic.index+1)+" / "+pic.count+" 张",title);
 if(pic.hidden)dom("small","tip","原稿隐藏页",title)
}

export async function drawPicture(surface,v,dom){
 const pic=v.slidePicture;
 const figure=dom("figure","local-picture",null,surface);
 const holder=dom("div","",null,figure);
 const status=dom("span","","正在读取嵌入原图…",holder);
 const note=dom("figcaption","",null,figure);
 dom("strong","",pic.width+" × "+pic.height,note);
 dom("span","",pic.asset,note).title=pic.member+" · "+pic.relation+" · "+pic.asset;
 dom("span","","文稿 "+pic.snapshot.slice(0,12)+" · 图片 "+pic.sha.slice(0,12),note).title=pic.snapshot+" / "+pic.sha;
 const mime=pic.format==="PNG"?"image/png":pic.format==="JPEG"?"image/jpeg":null;
 let bitmap;
 try{
  if(!mime)throw Error();
  const raw=Uint8Array.from(atob(pic.content),s=>s.charCodeAt(0));
  bitmap=await createImageBitmap(new Blob([raw],{type:mime}));
  if(!figure.isConnected)return;
  const canvas=document.createElement("canvas");
  canvas.width=bitmap.width;canvas.height=bitmap.height;
  canvas.setAttribute("aria-label","第 "+pic.page+" 页嵌入的第 "+(pic.index+1)+" 张原图");
  canvas.getContext("2d").drawImage(bitmap,0,0);
  holder.replaceChildren(canvas)
 }catch{
  status.textContent="浏览器无法显示此图，内容仍待核对。"
 }finally{bitmap?.close()}
}
