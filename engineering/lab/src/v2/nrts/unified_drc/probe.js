// Read back inserted ids on an isolated copy only. No editor writes.
const {uuid, keys} = __CLI__.args;
if((await eda.dmt_Pcb.getCurrentPcbInfo())?.uuid!==uuid)throw Error('WRONG_PCB');
const ids = await eda.pcb_PrimitiveLine.getAllPrimitiveId();
const observed=[];
for (const k of keys) {
    if(!ids.includes(k))throw Error('MISSING_PROBE_'+k);
    const line=await eda.pcb_PrimitiveLine.get(k);
    if(!line||line.getState_PrimitiveId()!==k)throw Error('WRONG_LINE_'+k);
    const data={key:k};
    for (const f of ['StartX','StartY','EndX','EndY','LineWidth','Width','Net','Layer']) {
        const getter='getState_'+f;
        if(typeof line[getter]==='function')data[f]=line[getter]();
    }
    observed.push(data);
}
return {observed,count:ids.length};
