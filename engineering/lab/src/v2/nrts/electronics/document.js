// Single requested document or schematic parent. This script does not save.
const spec=__CLI__.args;
const doc=eda.dmt_EditorControl;
const hold=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const counter=(a,k)=>{
 const result=Object.create(null);
 for(const x of a){const t=String(x[k]||"(none)");result[t]=(result[t]||0)+1}
 return result
};
const joint=(a,b)=>a.length===b.length&&[...a].sort().every((k,i)=>k===[...b].sort()[i]);
const uid=x=>x.uuid;
if(spec.mode==='roster'){
 let state;
 for(let i=0;i<100;i++){
  state=await eda.dmt_Project.getReadyState(spec.path);
  if(state==='failed'||state==='ready')break;
  await hold(450)
 }
 if(state!=='ready'||!await eda.dmt_Project.waitForReady(spec.path,40000))throw Error('PROJECT_NOT_READY');
 const pages=await eda.dmt_Schematic.getAllSchematicPagesInfo(),pcbs=await eda.dmt_Pcb.getAllPcbsInfo();
 if(!joint(pages.map(uid),spec.pages)||!joint(pcbs.map(uid),spec.pcbs))throw Error("SCOPE");
 return {state,layouts:pcbs.map(x=>({uuid:x.uuid,name:x.name})),schematics:[...new Set(pages.map(p=>p.parentSchematicUuid))].map(uuid=>({uuid,roster:pages.filter(p=>p.parentSchematicUuid===uuid).map(uid).sort()}))}
}
const item=spec.item;
if(spec.mode==='activate'){
 const tab=await doc.openDocument(item.roster?.[0]||item.uuid);
 if(!tab||!await doc.waitForDocumentReady(tab,45000))throw Error('DOCUMENT_NOT_READY');
 if(!item.roster){
    const active=(await eda.dmt_Pcb.getCurrentPcbInfo())?.uuid;
    if(active!==item.uuid)throw Error('BOARD_MISMATCH');
    return {active,components:(await eda.pcb_PrimitiveComponent.getAllPrimitiveId()).length,
      nets:(await eda.pcb_Net.getAllNets()).length,lines:(await eda.pcb_PrimitiveLine.getAllPrimitiveId()).length}
 }
 const active=(await eda.dmt_Schematic.getCurrentSchematicInfo())?.uuid;
 const siblings=await eda.dmt_Schematic.getCurrentSchematicAllSchematicPagesInfo();
 if(active!==item.uuid||!joint(siblings.map(uid),item.roster))throw Error("PAGE_MISMATCH");
 return {active,pages:item.roster.length}
}
if(spec.mode!=='check')throw Error('MODE');
if(item.roster){
 if((await eda.dmt_Schematic.getCurrentSchematicInfo())?.uuid!==item.uuid)throw Error('NOT_ACTIVE');
 const items=await eda.sch_Drc.check(true,false,true);
 if(!Array.isArray(items)||(await eda.dmt_Schematic.getCurrentSchematicInfo())?.uuid!==item.uuid)throw Error('INCOMPLETE');
 return {count:items.length,counts:counter(items,'type'),rules:counter(items,'rule')}
}
if((await eda.dmt_Pcb.getCurrentPcbInfo())?.uuid!==item.uuid)throw Error('NOT_ACTIVE');
const d=await eda.pcb_Drc.checkDetailed({includeGroups:true});
if((await eda.dmt_Pcb.getCurrentPcbInfo())?.uuid!==item.uuid||!Array.isArray(d.violations))throw Error('INCOMPLETE');
return {checkedAt:d.checkedAt,state:d.state,count:d.totalCount,returned:d.violations.length,failedItems:d.failedItems,
 categories:counter(d.violations,'errorType'),rules:counter(d.violations,'ruleName')};
