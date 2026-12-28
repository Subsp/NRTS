// Grouped counts only. A shared witness may occur on several projections.
export function facetNavigation(c,nav,{by,group,dom}){
 by("tree-title").textContent="工程层级";
 group(nav,"对照范围");
 dom("b","facet-subject",c.subject,nav);
 dom("small","facet-nav-note",c.children?"不含 "+c.children+" 个子部件的内部关系":"仅核对本部件",nav)
}
export function facetHeader(v,tabs,bar,heading,dom){
 const c=v.facetComparison;
 dom("strong","current-tab","维度对照",tabs);
 dom("small","","同一部件",tabs);
 const count=c.rows.filter(x=>x.available).length;
 dom("strong","",count+" / "+c.rows.length+" 个维度有记录",bar);
 if(c.omitted)dom("span","","另有 "+c.omitted+" 项未投影",bar);
 dom("h1","",v.title,heading)
}
export function drawFacets(surface,v,dom){
 const c=v.facetComparison;
 const stage=dom("div","facet-stage",null,surface);
 const content=dom("section","facet-table",null,stage);
 content.setAttribute("aria-label",c.subject+" 的直接记录");
 content.dataset.part=c.id;
 const live=c.rows.filter(x=>x.available),missing=c.rows.filter(x=>!x.available);
 if(live.length){
  const head=dom("div","facet-metric facet-key",null,content);
  for(const s of ["维度","直接关系","其中有方向","声明"])dom("span","",s,head);
  for(const r of live){
   const row=dom("div","facet-metric",null,content);
   row.dataset.facet=r.facet;
   const name=dom("strong","",r.title,row);
   if(r.facet==="requirement"&&r.kinds.length>0&&r.kinds.length<=2){
    const summary=r.kinds.map(k=>k.count+" "+k.label).join(" · ");
    dom("small","facet-subtypes",summary,name)
   }
   for(const k of ["links","arrows","statements"]){
    const cell=dom("span","",r[k]?String(r[k]):"—",row);
    cell.dataset.measure=k;
    cell.dataset.count=r[k]
   }
  }
 }
 if(missing.length){
  const blank=dom("div","facet-missing",null,content);
  dom("b","","未见直接记录",blank);
  const list=dom("div","",null,blank);
  for(const r of missing)dom("span","",r.title,list).dataset.facet=r.facet
 }
 dom("p","facet-foot","维度可重叠，不能相加。未见记录不代表实物不存在。",content)
}
