// Called after the editor has selected the requested UUID in a disposable local archive.
const item = __CLI__.args.item;
if(item.roster) {
  const parent = eda.dmt_Schematic;
  if ((await parent.getCurrentSchematicInfo())?.uuid!==item.uuid) throw Error('WRONG_PARENT');
  const pages=(await parent.getCurrentSchematicAllSchematicPagesInfo()).map(x=>x.uuid).sort();
  if(JSON.stringify(pages)!==JSON.stringify(item.roster))throw Error('PAGE_SET');
  const data=await eda.sch_Drc.check(true,false,true);
  if(!Array.isArray(data)||(await parent.getCurrentSchematicInfo())?.uuid!==item.uuid)throw Error('INCOMPLETE');
  return {uuid:item.uuid,items:data,count:data.length};
}
if((await eda.dmt_Pcb.getCurrentPcbInfo())?.uuid!==item.uuid)throw Error('WRONG_PCB');
const r=await eda.pcb_Drc.checkDetailed({includeGroups:false});
if(!Array.isArray(r.violations)||r.violations.length!==r.totalCount||r.failedItems!==0||
   (await eda.dmt_Pcb.getCurrentPcbInfo())?.uuid!==item.uuid)throw Error('INCOMPLETE');
return {uuid:item.uuid,checkedAt:r.checkedAt,state:r.state,failedItems:r.failedItems,items:r.violations,count:r.totalCount};
