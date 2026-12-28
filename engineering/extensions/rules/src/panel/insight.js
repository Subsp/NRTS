const domains={circuit:'电路试验',distance:'原生间距',nativeGroup:'原生分组',nativeTotal:'文档汇总',coverage:'执行完整性',geometry:'独立几何',slotGeometry:'定位孔净距',binding:'设计关联',admission:'阶段检查',stimulus:'临界试验',roundtripWidth:'线宽回写',pinWiring:'引脚连接','reported-pair':'几何见证','selected-law':'规则尺寸'};
const scopes={native:'原生记录',metrology:'跨板复算',physical:'独立扫查',roundtrip:'线宽回写',stages:'设计阶段',circuit:'电路试验'};
const lawNames={Clearance:'长度下限',NoFinding:'未解决数为零',ExactCount:'数值相等',MinimumCount:'数值下限',MaximumCount:'数值上限',NativeDistance:'原生间距下限',MinimumTime:'时间下限',MaximumTime:'时间上限',CommonModeLow:'共模下限',CommonModeHigh:'共模上限',MaximumLoss:'稳态损失',TimeConstantBound:'时间常数上界',DifferentialRange:'差分量程'};
const quickChecks=[['线宽收紧','TighterWidths00::line0000Lo'],['定位孔','P17B01F0001::space00106'],['步进周期','StepInterface::vector02Period'],['探头滤波','ProbeInput::resistor1000Upper'],['读出采样','BridgeReadout02::frame19Sample']];
const proofButton=(subject,label='展开这条断言')=>set('proofFocus',subject,esc(label)+ic('next'),false,'switchlink');
const pf={scope:'',quality:'',law:'',text:'',skip:0,pick:-1,focus:quickChecks[0][1]};
const pageSize=18;
let proofPromise,lastFilter=[],lastKey='';
async function ledger(){
 if(!proofPromise)proofPromise=(async()=>{
   const bin=Uint8Array.from(atob(D.proof),c=>c.charCodeAt(0));const stream=new Blob([bin]).stream().pipeThrough(new DecompressionStream('gzip'));
   const data=JSON.parse(await new Response(stream).text());
   data.index=new Map();data.rows.forEach((a,id)=>data.index.set(data.files[a[0]][1]+'::'+a[1],id));
   if(data.index.size!==D.audit.summary.checked)throw Error('断言索引数量不符');
   return data;
 })();
 return proofPromise
}
function actionProof(k,v){
 if(k==='proofRow'){pf.pick=Number(v);return render(true)}
 if(k==='proofNext'){pf.skip=Number(v);pf.pick=-1;return render()}
 if(k==='proofFocus'||k==='proofClear')Object.assign(pf,{scope:'',quality:'',law:'',text:'',skip:0,pick:-1,focus:k==='proofFocus'?v:''});
 if(k==='proofSearch'){pf.text=$('proofText').value.trim();pf.skip=0;pf.pick=-1}
 if(['proofLaw','proofScope','proofQuality'].includes(k)){
    pf[k.slice(5).toLowerCase()]=v;pf.skip=0;pf.pick=-1;pf.text=$('proofText').value.trim()
 }
 switchTo('proof')
}
function realUnit(v,u){
 const unit={'mm':'毫米','ohm':'欧姆','s':'秒','F':'法拉','V':'伏特','':''}[u];
 return v+(unit?' '+unit:'')
}
const termText=([arg,path,v,u])=>v+(u?' ['+u+']':'');
function formulaLine(law,params){
 const map=Object.fromEntries(params.map(a=>[a[0],termText(a)]));
 return law.replace(/\b[A-Za-z]\w*\b/g,t=>map[t]??t).replaceAll('>=','≥').replaceAll('<=','≤').replaceAll('==','＝').replaceAll('*','×');
}
function pointer(data,id){
 const [idx,key,law,n,args,ok,domain,meta,tool,recv]=data.rows[id];
 const [file,pkg,hash]=data.files[idx];
 return {subject:pkg+'::'+key,model:file,digest:hash,line:n,actual:args.map(([inName,attribute,value,unit,line])=>({inName,attribute,value,unit,line,source:attribute.startsWith('envelope.')?'UnifiedRules.sysml':file})),relation:data.laws[law],rule:law,purpose:domain,origin:meta,toolkit:tool,receiver:recv,result:ok}
}
function proofDetails(data,id){
 const a=pointer(data,id),file=a.model;
 const native=file.match(/^native\/case-\d+\/(P\d\d[BS]\d\d)/);
 const lang=`assert constraint ${a.subject.split('::')[1]} :\n  ${a.rule} {\n${a.actual.map(k=>`  in ${k.inName} = ${k.attribute};`).join('\n')}\n}`;
 const loc=native&&a.origin.row!==undefined?set('lookup',native[1]+':'+a.origin.row,'定位原生检查记录'+ic('next'),false,'switchlink'):'';
 const origin=a.origin;
 return insp('断言原文','L'+a.line,
 side('本条判定',kv('试验条件',verdict(a.result,'满足','未满足')),kv('第一工具',num(a.toolkit)),kv('第二工具',num(a.receiver)),kv('十进制复算',badge('一致','good')),
     origin.obj?kv('板图对象',num(origin.obj)):'',origin.category?kv('触发项',esc(engName(origin.category))):'',origin.nativeRule?kv('命中规则',esc(origin.nativeRule)):'',
     origin.case?kv('用例',esc(testNames[origin.case]||origin.case)):'',loc),
 side('具体用法',code(lang),model(file,'查看模型　·　第 '+a.line+' 行')),
 side('可复用定义',limit(a.rule),model('UnifiedRules.sysml','查看统一规则库')),
 side('双工具回执',ref('suite/results/'+file.replace(/\.sysml$/,'.json'),'查看逐项结果'),ref('suite/plans/'+file.replace(/\.sysml$/,'.json'),'查看预期值与来源索引')),
 note('计数范围','一条原生记录可对应多个判据。同一设计在不同阶段会重复检查。断言数不能直接当作板级问题数。'))
}
async function proofPage(){
 const p=await ledger(),r=p.rows;
 const stamp=JSON.stringify([pf.scope,pf.law,pf.quality,pf.text]);
 if(lastKey!==stamp){
   const match=pf.text.toLowerCase(),array=[];
   for(let k=0;k<r.length;k++){
     const a=r[k],f=p.files[a[0]];
     if((pf.scope&&!f[0].startsWith(pf.scope+'/'))||(pf.law&&a[2]!==pf.law)||(pf.quality&&a[5]!==('yes'===pf.quality)))continue;
     if(match&&![f[1]+'::'+a[1],lawNames[a[2]],a[2],domains[a[6]],JSON.stringify(a[7]),a[4].flat().join(' '),f[0]].some(t=>String(t??'').toLowerCase().includes(match)))continue;
     array.push(k);
   }
   lastFilter=array;lastKey=stamp
 }
 const hits=lastFilter;
 if(pf.focus){
   const n=p.index.get(pf.focus);
   if(n===undefined)throw Error('找不到断言 '+pf.focus);
   pf.pick=n;pf.skip=Math.floor(hits.indexOf(n)/pageSize);pf.focus=''
 }
 const nPage=Math.max(1,Math.ceil(hits.length/pageSize));
 pf.skip=Math.max(0,Math.min(nPage-1,pf.skip));
 const shown=hits.slice(pf.skip*pageSize,(pf.skip+1)*pageSize);
 if(!shown.includes(pf.pick))pf.pick=shown[0]??-1;
 const a=r[pf.pick],q=a&&p.files[a[0]];
 const head=heading('模型断言','共 '+F(r.length)+' 条　 /　13 个可复用定义　 /　选择任意一条查看代入值',`<div class="tabs presets">${quickChecks.map(([text,name])=>set('proofFocus',name,text,!!a&&q[1]+'::'+a[1]===name)).join('')}</div>`);
 const select=(key,choices,cur,name)=>choose(key,[['',name],...Object.entries(choices)],cur,name);
 const filt=`<div class="toolbar explainfilter">${select('proofScope',scopes,pf.scope,'全部来源')}${select('proofLaw',lawNames,pf.law,'全部判据')}${select('proofQuality',{yes:'已满足',no:'未满足'},pf.quality,'全部结论')}<input type="search" id="proofText" placeholder="查模型、断言、实参或用例" value="${esc(pf.text)}" aria-label="查找断言">${set('proofSearch',0,'查找',false,'button')}${set('proofClear',0,'重置')}</div>`;
 const feat=a?`<section class="feature"><div class="rowcap"><b class="mono">${esc(q[1]+'::'+a[1])}</b>${badge(lawNames[a[2]])}</div><div class="substitute"><span class="mono">${esc(formulaLine(p.laws[a[2]],a[4]))}</span>${verdict(a[5])}</div><div class="terms">${a[4].map(([k,path,v,unit,line])=>`<div><span>${esc(k)}　·　第 ${line} 行</span><b>${esc(path)}</b><strong>${esc(realUnit(v,unit))}</strong></div>`).join('')}</div></section>`:'<p class="emptyline">没有找到对应记录。请调整筛选条件。</p>';
 const rows=shown.map(id=>{
   const [f,k,law,ln,args,yes,domain]=r[id],file=p.files[f][1];
   return {key:'proofRow',v:id,active:id===pf.pick,cells:[esc(domains[domain]||domain),dots(file,27),num(k),lawNames[law],num(ln),verdict(yes)]}
 });
 const pager=`<div class="pager">${set('proofNext',pf.skip-1,'上一页')}<span>${F(hits.length)} 条　 /　第 ${F(pf.skip+1)} 页，共 ${F(nPage)} 页</span>${set('proofNext',pf.skip+1,'下一页')}</div>`;
 setOutput('模型断言-'+(a?a[1]:'无结果'),{hitCount:hits.length,selection:a?pointer(p,pf.pick):null,currentPage:shown.map(n=>pointer(p,n))});
 return split(`<section class="sheet proofsheet">${head}${filt}${feat}${titlebar('逐条求值','选择一行查看实参　·　导出当前页')}${table(['来源','模型','断言','判据','原文行','条件'],rows)}${pager}</section>`,a?proofDetails(p,pf.pick):insp('断言原文','',side('当前范围',para('没有对应断言。'),model('UnifiedRules.sysml','查看统一规则库'))))
}
