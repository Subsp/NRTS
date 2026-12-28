// Per-document, read-only audit in a disposable project. Return bounded summaries, never edit.
const spec=__CLI__.args, editor=eda.dmt_EditorControl, project=eda.dmt_Project;
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
let status;
for(let i=0;i<120;i++){
 status=await project.getReadyState(spec.path);
 if(status==='ready'||status==='failed')break;
 await pause(400);
}
if(status!=='ready'||!await project.waitForReady(spec.path,45000))throw Error('NOT_READY');
const ident=list=>list.map(x=>x.uuid).sort();
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const pcbs=await eda.dmt_Pcb.getAllPcbsInfo(),pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();
const ids={pcbs:ident(pcbs),pages:ident(pages)};
if(!equal(ids.pcbs,spec.pcbs)||!equal(ids.pages,spec.pages))throw Error('SCOPE_MISMATCH');
const group=(list,field)=>{
 const counts=Object.create(null);
 for(const x of list){const k=String(x[field]||'(none)');counts[k]=(counts[k]||0)+1}
 return counts
};
async function activate(uuid){
 const tab=await editor.openDocument(uuid);
 if(!tab||!await editor.waitForDocumentReady(tab,65000))throw Error('DOCUMENT_NOT_READY');
 return tab
}
const layouts=[],schematics=[];
for(const pcb of pcbs){
 const r={uuid:pcb.uuid,name:pcb.name};
 let tab;
 try{
   tab=await activate(pcb.uuid);
   r.active=(await eda.dmt_Pcb.getCurrentPcbInfo())?.uuid;
   if(r.uuid!==r.active)throw Error('PCB_NOT_ACTIVE');
   r.components=(await eda.pcb_PrimitiveComponent.getAllPrimitiveId()).length;
   r.nets=(await eda.pcb_Net.getAllNets()).length;
   r.lines=(await eda.pcb_PrimitiveLine.getAllPrimitiveId()).length;
   const d=await eda.pcb_Drc.checkDetailed({includeGroups:true});
   if((await eda.dmt_Pcb.getCurrentPcbInfo())?.uuid!==r.uuid)throw Error('PCB_CHANGED');
   if(!Array.isArray(d.violations))throw Error('NO_DETAILED_RESULT');
   Object.assign(r,{checkedAt:d.checkedAt,state:d.state,count:d.totalCount,returned:d.violations.length,failedItems:d.failedItems,
     categories:group(d.violations,'errorType'),rules:group(d.violations,'ruleName')});
   r.examples=[];
   for(const x of d.violations){
     if(r.examples.length>=12)break;
     if(!r.examples.some(v=>v.category===x.errorType)){
        r.examples.push({category:x.errorType,rule:x.ruleName,obj1:x.obj1,obj2:x.obj2,position:x.position})
     }
   }
 }catch(e){r.error=String(e).slice(0,140)}
 layouts.push(r);
}
// The schematic checker operates on the active schematic. Validate the complete sibling
// roster, then check each parent once. Counts never claim a page was separately checked.
for(const parent of new Set(pages.map(x=>x.parentSchematicUuid))){
 const list=pages.filter(x=>x.parentSchematicUuid===parent);
 const r={uuid:parent,pages:list.length,roster:ident(list)};
 let tab;
 try{
   tab=await activate(list[0].uuid);
   r.active=(await eda.dmt_Schematic.getCurrentSchematicInfo())?.uuid;
   const siblings=await eda.dmt_Schematic.getCurrentSchematicAllSchematicPagesInfo();
   if(r.active!==r.uuid||!equal(r.roster,ident(siblings)))throw Error('SCH_NOT_ACTIVE');
   const items=await eda.sch_Drc.check(true,false,true);
   if((await eda.dmt_Schematic.getCurrentSchematicInfo())?.uuid!==r.uuid)throw Error('SCH_CHANGED');
   if(!Array.isArray(items))throw Error('NO_DETAILED_RESULT');
   Object.assign(r,{count:items.length,counts:group(items,'type'),rules:group(items,'rule')});
 }catch(e){r.error=String(e).slice(0,140)}
 schematics.push(r)
}
return{ids,layouts,schematics,status};
