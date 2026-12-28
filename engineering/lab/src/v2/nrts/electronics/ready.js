// One bounded wait for imported large designs, before the read-only check.
const spec=__CLI__.args,wait=ms=>new Promise(r=>setTimeout(r,ms));
let state,start=Date.now();
for(let i=0;i<240;i++){
 state=await eda.dmt_Project.getReadyState(spec.path);
 if(state==='ready'||state==='failed')break;
 await wait(1000);
}
return {state,elapsed:Date.now()-start};
