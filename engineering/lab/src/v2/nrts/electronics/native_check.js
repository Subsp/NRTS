// This script is called ONLY inside a freshly opened local copy. No network API.
const spec = __CLI__.args;
const wait = ms => new Promise(r => setTimeout(r,ms));
const tree = eda.dmt_Project;
let state;
for(let i=0;i<90;i++) {
  state = await tree.getReadyState(spec.path);
  if(state==='ready' || state==='failed') break;
  await wait(400);
}
if (state!=='ready' || !await tree.waitForReady(spec.path,35000)) throw Error('PROJECT_NOT_READY:'+state);
const pcbs=await eda.dmt_Pcb.getAllPcbsInfo(), pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();
const same=(a,b)=>JSON.stringify([...a].sort())===JSON.stringify([...b].sort());
if(!Array.isArray(pcbs) || !Array.isArray(pages) ||
   !same(pcbs.map(x=>x.uuid),spec.pcbs) || !same(pages.map(x=>x.uuid),spec.pages)) throw Error('PROJECT_SCOPE_MISMATCH');
const results=[];
let pcbNetFile,schNetFile;
async function activate(uuid) {
  const tab=await eda.dmt_EditorControl.openDocument(uuid);
  if(!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab,40000))throw Error('DOCUMENT_NOT_READY');
}
async function readNetlist(manager,kind) {
  try {
    const file=await manager.getNetlistFile("Validation-"+kind,"JLCEDA");
    if(!file || !file.size)throw Error("No netlist");
    if(kind==='pcb')pcbNetFile=file;
    else schNetFile=file;
    return JSON.parse((await file.text()).replace(/^\uFEFF/,''));
  } catch(e) { return {readError:String(e).slice(0,200)}; }
}
async function grouped(manager) {
  try {
    const f=await manager.getNetlistFile("Validation","Protel2");
    return (await f.text()).replace(/^\uFEFF/,'');
  } catch(e) {return null}
}
for (const p of pcbs) {
  let r={kind:'pcb',uuid:p.uuid,name:p.name};
  try {
    await activate(p.uuid);
    r.refs=(await eda.pcb_PrimitiveComponent.getAll()).map(x=>x.getState_Designator());
    r.nets=(await eda.pcb_Net.getAllNets()).map(n=>n.net);
    const tracks=await eda.pcb_PrimitiveLine.getAll();
    r.lines=tracks.length;
    if (spec.netlists) {
      r.lineIds=tracks.map(t=>t.getState_PrimitiveId());
      r.listedIds=await eda.pcb_PrimitiveLine.getAllPrimitiveId();
      r.direct=[];
      for(const key of spec.probeLines||[]) {
        const v=await eda.pcb_PrimitiveLine.get(key);
        r.direct.push({id:key,found:!!v,reported:v?.getState_PrimitiveId()});
      }
    }
    r.drc=await eda.pcb_Drc.checkDetailed({includeGroups:true});
    if(spec.schematics.length===1 && pcbs.length===1 && spec.netlists) {
      try { r.comparison=await eda.sys_Tool.netlistComparison(spec.schematics[0],p.uuid); }
      catch(e) { r.compareError=String(e).slice(0,200); }
    }
    if (spec.sync) {
      if(!spec.repour || pcbs.length!==1 || spec.schematics.length!==1 ||
        r.drc.failedItems!==0 || r.drc.totalCount!==1 || r.drc.violations[0].errorType!=='Netlist Error' ||
        !spec.path.includes('/sync-study/')) throw Error('SYNC_SCOPE');
      r.synced=await eda.pcb_Document.importChanges(spec.schematics[0],true);
      if(!r.synced)throw Error("SYNC_FAILED");
      await wait(900);
      await activate(p.uuid);
    }
    if (spec.repour) {
      if (!r.refs.length || !r.nets.length || pcbs.length!==1) throw Error("UNVERIFIED_BOARD");
      const filled=await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
      r.rebuilt=filled.length;
      if(!r.rebuilt)throw Error("NO_POUR_REBUILT");
      await wait(550);
      r.after=await eda.pcb_Drc.checkDetailed({includeGroups:true});
      r.saved=await eda.pcb_Document.save();
      if(!r.saved)throw Error("SAVE_FAILED");
      await wait(950);
    }
    if(spec.netlists) {
      r.netlist=await readNetlist(eda.pcb_ManufactureData,'pcb');
      r.grouped=await grouped(eda.pcb_ManufactureData);
      try{const rats=await eda.pcb_Document.getRatlines(); r.ratlines={count:rats.total??rats.items.length,hasMore:rats.hasMore};}catch(e){r.ratlines={error:true}}
    }
  } catch(e) { r.error=String(e).slice(0,300); }
  results.push(r);
}
for(const parent of new Set(pages.map(p=>p.parentSchematicUuid))) {
  let r={kind:'sch',uuid:parent,pages:[]};
  try {
    for(const page of pages.filter(p=>p.parentSchematicUuid===parent)) {
      await activate(page.uuid);
      const components=await eda.sch_PrimitiveComponent.getAll();
      r.pages.push({id:page.uuid,parts:components.map(x=>[x.getState_Designator(),x.getState_OtherProperty()?.Value])});
    }
    r.drc=await eda.sch_Drc.check(true,false,true);
    if(!Array.isArray(r.drc))throw Error("MISSING_VALIDATION_DETAILS");
    if(spec.netlists){
      r.netlist=await readNetlist(eda.sch_ManufactureData,'sch');
      r.grouped=await grouped(eda.sch_ManufactureData);
    }
  } catch(e){r.error=String(e).slice(0,300)}
  results.push(r);
}
const audit={};
if (spec.netlists && pcbs.length===1 && spec.schematics.length===1) {
  const pcb=pcbs[0].uuid, sch=spec.schematics[0];
  for(const [key,a,b] of [['sameBoard',pcb,pcb],['sameSheet',sch,sch],['reversed',pcb,sch],['loaded',sch,pcb],['files',schNetFile,pcbNetFile]]) {
    try{
      if(!a||!b) throw Error('No netlist input');
      const diff=await eda.sys_Tool.netlistComparison(a,b);
      audit[key]={count:diff.length,missingFirst:diff.filter(i=>!(i.net1??i.netlist1Name)?.length).length,missingSecond:diff.filter(i=>!(i.net2??i.netlist2Name)?.length).length,example:diff[0]};
    } catch(e) { audit[key]={error:String(e).slice(0,130)} }
  }
}
return {state,results,audit};
