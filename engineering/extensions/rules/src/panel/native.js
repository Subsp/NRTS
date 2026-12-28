const categories={'Safe Spacing':'安全间距','Via Size':'过孔尺寸','Track Error':'线宽','Other Spacing':'其他间距','Netlist Error':'网表一致性','Net Length Range':'网络长度','Differential Pair Error':'差分对','No Connection':'未连接','NETOBJECTONGRID':'偏离格点','CHECKFLOATPIN':'悬空引脚','SHOWDANDLING':'悬空连接','MISSFOOTPRINT':'缺少封装','GLOBALNETSHORTED':'全局网络短接','OBJECTOUTSIDESHEET':'图框以外','ATTRMATCHCODE':'属性匹配','FLAGTONET':'网络标识','ONENETNAME':'网络命名','PIN2PAD':'引脚与焊盘','INCONALLATTR':'属性不一致','INCONPARTATTR':'部件属性不一致'};
const types={'Copper Region(Filled)':'覆铜','Via':'过孔','Track':'走线','Hole':'钻孔','SMD Pad':'贴片焊盘','TH Pad':'通孔焊盘','Plane Zone':'平面区域','Slot Region':'定位孔','Board Outline':'板边','Prohibited Region':'禁止区域','Fill Region':'填充区'};
const typeText=s=>String(s??'').split('/').map(k=>types[k]||k).join(' / ');
const engName=k=>categories[k]||k;
const nameOnly=s=>s.replace(/^ProPrj_/,'').replaceAll('_2026-12-02','').replace(/\.epro2?$/i,'').replace(/_2026-11-18.*$/,'');
let memo={};
async function records(id){
 if(memo[id])return memo[id];
 const bin=Uint8Array.from(atob(D.frames[id]),c=>c.charCodeAt(0));
 const stream=new Blob([bin]).stream().pipeThrough(new DecompressionStream('gzip'));
 const value=JSON.parse(await new Response(stream).text());
 if(Object.keys(memo).length>4)memo={};
 memo[id]=value;return value
}
function nativeLabel(k,q,pcb){return pcb?q.errorType:q.rule}
function nativeIssue(d,q,i,raw){
 const pcb=d.kind==='pcb',g=raw.geometry[i],positive=pcb&&Number(q.clearance)>0&&typeof q.minDistance==='number',contact=pcb&&q.clearance===0;
 const label=pcb?q.errorType:q.rule,cat=engName(label),target=d.files.Finding.find(([a,b])=>a<=i&&i<=b)?.[2],loc=d.path+'/'+target+'.sysml';
 const sev={warn:'警告',error:'错误',fatalError:'致命错误'};
 const details=pcb?
   kv('图层',esc(q.layerIds.join('、')||'未指定'))+kv(typeText(q.obj1Type||'对象一'),dots(q.obj1,26),'mono')+
   (q.obj2?kv(typeText(q.obj2Type),dots(q.obj2,26),'mono'):''):
   kv('关联图元',num(q.primitives?.length||0)+' 个')+para(esc((q.primitives||[]).slice(0,16).map(v=>v.designator?v.designator+'.'+v.name:v.name||v.primitiveId).join('、')));
 const datum='data'+String(i).padStart(5,'0'),dims=raw.dimensions[i]||[];
 const anchor=(name,n,size)=>'metrology/case-'+String(d.n).padStart(2,'0')+'/'+d.id+name+String(Math.floor(n/size)).padStart(4,'0')+'.sysml';
 const key=(name,n)=>name+String(n).padStart(5,'0');
 const feat={lineWidth:'走线宽度',viaDiameter:'过孔外径',holeDiameter:'钻孔直径',differentialGap:'差分间距'};
 const measurements=dims.map(([k,v,a,b,j])=>side(feat[k]+' · 毫米',kv('观测',num(fmt(v*.0254,9))),kv('下限',num(fmt(a*.0254,9))),b!==null?kv('上限',num(fmt(b*.0254,9))):'',kv('单项判定',verdict(v>=a&&(b===null||v<=b))),model(anchor('Selected',j,115),key('tested',j)+' · 尺寸断言'))).join('');
 const geo=g?side('独立几何复算',kv('实算净距',num(f(g[0]*.0254,7))+' 毫米'),kv('对应下限',num(f(g[2]*.0254,7))+' 毫米'),kv('与原生的判断',g[3]===true?badge('存在差异','warm'):badge('均低于下限','good')),model(anchor('Geometry',g[5],185),key('pair',g[5])+' · 间距断言')):'';
 const group=d.groups.find(x=>x.category===(pcb?label:'Schematic')&&x.nativeRule===(pcb?q.ruleName||'':q.rule)&&x.severity===(pcb?'violation':q.type));
 const modeA=d.id+'Index::'+(group?group.id+'Clear':'cleanDocument');
 const spec=(name,j,size)=>anchor(name,j,size).split('/').pop().replace('.sysml','');
 const modeB=dims.length?spec('Selected',dims[0][4],115)+'::'+key('tested',dims[0][4])+'Min':positive?target+'::'+key('space',i):modeA;
 const jumps=proofButton(modeB,positive||dims.length?'查看数值代入':'查看分组计数')+(g?proofButton(spec('Geometry',g[5],185)+'::'+key('pair',g[5])+'Clear','查看复算代入'):'');
 return insp('模型对象',datum,
   side(cat,kv('原生编号',num(q.globalIndex||'S'+(i+1))),kv('检查结果',badge(pcb?'违规':sev[q.type]||q.type,q.type==='warn'?'warm':'bad')),kv('命中规则',dots(q.ruleName||q.rule||'系统检查',28)),details),
   measurements+(dims.length?side('尺寸判据',limit('Clearance'),positive&&!g?para('没有完成独立几何复算。'):''):positive?side('原生数值判定',kv('测得间距',num(fmt(q.minDistance,9))),kv('所需间距',num(fmt(q.clearance,9))),para('以上两值按同一原生坐标单位直接比较。'),limit('NativeDistance'),g?'':para('没有完成独立几何复算。')):side('原生事实判定',
     para(contact?'两个距离字段为零。此处保留原生接触冲突，不对两项零值作普通间距比较。':'原生工具提供该对象的检查事实。模型按类别和严重度统计，检查是否有未解决记录。'),limit('NoFinding')))+geo,
   side('原文定位',kv('文档前缀',num(d.id)),kv('模型对象',num(datum)),jumps,model(loc,'查看该记录的类型化字段'),model(d.path+'/'+d.id+'Index.sysml','查看分组断言')),
   note('核验范围','模型记录可还原到原生回执。几何复算只覆盖支持的对象，未能独立判定的检查仍保留编辑器结论。'))
}
function nativeRule(d,q,i){
 const name=d.sheetRule||d.path+'/'+d.files.Rule.find(([a,b])=>a<=i&&i<=b)[2]+'.sysml',fields=JSON.parse(q.key),selector=q.type==='RULE_SELECTOR';
 return insp('原生定义',d.id,side(selector?'适用对象':'规则参数',kv('记录类型',esc(q.type),'mono'),kv('归档行',num(q.line)),kv('模型对象',num('data'+String(i).padStart(5,'0'))),kv('状态',esc(q.value.ruleState??'选择器'))),
   side('原始定义',d.sheetRule?para('原理图关联配置中的走线定义。此项未用作原理图电气判据。'):'',code(JSON.stringify(fields,null,2)),code(JSON.stringify(q.value,null,2)),model(name,'查看对应模型')),
   note('保留原始单位','规则上下文中的显示单位可能与对象内部坐标不同。几何复算使用已标定的转换，原始字段保持原样。'))
}
async function nativePage(){
 let d=D.docs[sel.doc],project=D.projects[d.n-1],raw=await records(sel.doc),rules=!!sel.mode,pcb=d.kind==='pcb';
 let list=rules?raw.rules:raw.issues,search=sel.search.trim().toLowerCase();
 let label=q=>rules?q.type:nativeLabel(d,q,pcb);
 let all=list.map((q,i)=>({q,i})),filtered=all.filter(({q})=>(!sel.filter||label(q)===sel.filter)&&(!search||JSON.stringify(q).toLowerCase().includes(search)));
 let cats=[...new Set(list.map(label))],max=Math.max(1,Math.ceil(filtered.length/24));sel.page=Math.max(0,Math.min(max-1,sel.page));
 let block=filtered.slice(24*sel.page,24*(sel.page+1)),idx=block.find(x=>x.i===sel.row)||block[0];sel.row=idx?.i??-1;
 const head=heading('原生记录溯源','从归档规则、选择器和检查记录定位到模型字段',tabs('mode',['检查记录','规则与选择器']));
 const toolbar=`<div class="toolbar">${choose('pack',D.projects.map(t=>[t.n,String(t.n).padStart(2,'0')+'　'+nameOnly(t.name)]),sel.pack,'选择工程')}${choose('doc',project.docs.map(k=>[k,k+'　'+(D.docs[k].kind==='pcb'?D.docs[k].name:'原理图 · '+D.docs[k].pages+' 页')]),sel.doc,'选择文档')}</div>`;
 const filter=`<div class="toolbar">${choose('filter',[['','全部类别'],...cats.map(q=>[q,engName(q)])],sel.filter,'筛选规则')}<input id="query" placeholder="搜索对象、网络或规则，按回车" value="${esc(sel.search)}" aria-label="搜索对象、网络或规则">${set('searchNow',0,'查找',false,'button')}${set('resetSearch',0,'重置')}</div>`;
 let th=rules?['模型对象','类型','适用名称','源文件行号']:['原生编号','类别',pcb?'对象一':'图元','原生命中规则','核查方式'];
 let rows=block.map(({q,i})=>{
   let typed=pcb&&(q.clearance>0&&'minDistance'in q||raw.dimensions[i]);
   let id=rules?JSON.parse(q.key):null;
   return {key:'row',v:i,active:i===sel.row,cells:rules?[num('data'+String(i).padStart(5,'0')),esc(q.type),dots(id.slice(1).flat().join(' · '),36),num(q.line)]:
    [num(q.globalIndex||'S'+(i+1)),esc(engName(label(q))),pcb?dots(q.obj1,21):esc((q.primitives||[]).length+' 个'),dots(q.ruleName||q.rule||'系统检查',26),typed?(raw.geometry[i]?badge('数值 + 几何','good'):badge('数值判定')):badge('原生事实','warm')]}
 });
 let paging=`<div class="pager">${set('page',sel.page-1,'上一页')}<span>${F(filtered.length)} 项　 /　第 ${sel.page+1} 页，共 ${max} 页</span>${set('page',sel.page+1,'下一页')}</div>`;
 let right=idx?(rules?nativeRule(d,idx.q,idx.i):nativeIssue(d,idx.q,idx.i,raw)):insp('文档状态',d.id,side('当前范围',para(!list.length?(rules?'此文档没有板级规则定义。':'本次回执在此文档未返回检查项。'):'没有符合筛选条件的记录。'),model(d.path+'/'+d.id+'Index.sysml','查看文档索引')));
 setOutput('原生溯源-'+sel.doc,{document:d,rows:filtered});
 return split(`<section class="sheet">${head}${toolbar}${filter}${titlebar(pcb?'板图  /  '+esc(d.name):'原理图  /  '+d.pages+' 页',(pcb?d.definitions+' 个板级定义　·　'+F(d.selectors)+' 个选择器':d.sheetCount+' 个附属规则定义')+'　·　'+F(d.count)+' 条记录')}${table(th,rows)}${paging}</section>`,right)
}
function probePage(){
 const rows=D.probes.sweep.filter(q=>q.kind===(sel.probe?'width':'spacing')),metric=sel.probe?'width':'spacing',range=D.probes.intervals[metric];
 const no=range.noAlertMil*25.4,yes=range.firstAlertMil*25.4;
 let p=rectHead(15,5,930,313,'临界值附近的原生响应','02 RUNS  /  39 LEVELS');
 const x=v=>100+(v+.3)/3.5*805;
 let local=rows.filter(q=>q.deficit>=-.01&&q.deficit<=.12);
 p+=box(x(no),63,x(yes)-x(no),196,'url(#hazard)')+line(x(no),58,x(no),261,C.sand,1.2)+line(x(yes),58,x(yes),261,C.sand,1.2);
 for(let i=0;i<=3;i+=.5)p+=line(x(i),70,x(i),260,'#d6e1dd',1,'3 4')+tt(x(i),282,f(i,1),13,C.grey,'middle');
 for(let [key,y,label,c]of [['sys',105,'明文限值',C.blue],['native',208,'编辑器',C.teal]]){
    p+=tx(30,y-8,label,13,C.ink,'start',650)+tx(30,y+13,'触发',12,C.grey)+tx(30,y+48,'通过',12,C.grey);
    p+=line(92,y,916,y,C.line)+line(92,y+41,916,y+41,C.line);
    let pts=local.map(q=>[x(q.deficit*25.4),y+((key==='sys'?!q.ok:q.alert)?0:41)]);
    p+=points(pts,c,1.6,'none','opacity=".55"');
    for(let xy of pts)p+=circ(...xy,4.1,c,'white',1)
 }
 p+=tx(x(no)-9,64,'未报警  '+fmt(no,4),13,C.sand,'end',600)+tx(x(yes)+9,64,'已报警  '+fmt(yes,4),13,C.sand,'start',600)+tx(480,304,'低于规则下限的距离（微米）',13,C.sub,'middle');
 p+=rectHead(15,335,930,182,'注入方式 · 三条测试线一组','39 × 3');
 const thick=13;p+=path('M72 416H390',C.teal,thick)+path('M72 449H390',C.blue,thick)+path('M72 489H390',C.orange,11);
 p+=tx(421,421,'上方两条走线分属不同网络，只改变间距。',14,C.ink)+tx(421,450,'编辑器逐条返回坐标、网络、图层与线宽。',14,C.sub)+tx(421,494,'下方单线独立改变线宽，分别核对两个判据。',14,C.ink);
 let main=chart('临界值试验','排线板副本　 /　相同激励分两次独立导入',tabs('probe',['间距','线宽']),svg(p,960,530,'严格限值与编辑器报警区间的比较'),leg([[C.blue,'模型严格比较'],[C.teal,'原生编辑器'],[C.gold,'相邻测试点之间','box']],'仅绘制临界值附近的样本'));
 let tab=dock('两种判据的触发点','单位均为微米',['参数','最大未报警差额','最小已报警差额','严格判定触发','原生报警'],Object.entries(D.probes.intervals).map(([key,x])=>({active:key===metric,key:'probe',v:key==='spacing'?0:1,cells:[key==='width'?'线宽':'间距',num(fmt(x.noAlertMil*25.4,4)),num(fmt(x.firstAlertMil*25.4,4)),num(x.strictFailure)+' / 39',num(x.reported)+' / 39']})),'compact');
 setOutput('临界值试验',D.probes);return split(main+tab,insp('原生响应','P12B02',
 side('上方采样点已报警',hero(fmt(yes,4),'微米',badge('两轮相同','good')),kv('下方采样点未报警',num(fmt(no,4))+' 微米'),kv('相邻点间隔',num(f(yes-no,3))+' 微米')),
 side('对照结果',kv('每轮测试线',num(117)+' 条'),kv('每项测试级数',num(39)+' 级'),kv('严格比较触发',num(36)+' 级'),kv('编辑器报警',num(range.reported)+' 级'),para('每次按相同的对象编号查找命中项。其他新增违规不计为这个判据的触发。')),
 side('保留严格限值',limit('Clearance'),model('physical/StimulusM0000.sysml','查看注入试验模型'),ref('suite/data/physical/probes.json','查看两轮结果')),
 note('不能当作统一容差','这是本板、本版本、指定几何和离散激励的触发区间。未据此放宽任何设计规则。')))
}
function inspectPage(){
 let alt=sel.diff===1,rows=alt?D.additional:D.investigations,k=sel.diffRow,cur=rows[k]||rows[0];
 let head=heading('几何复算差异','原生判定和独立几何结果并列保留',tabs('diff',['原生报警','复算额外检出']));
 const labels=alt?['对象类型','对象标识','网络','实算毫米','下限毫米','差额微米']:['文档','编号','几何类型','原生毫米','实算毫米','下限毫米'];
 let data=rows.map((q,i)=>({key:'diffRow',v:i,active:i===k,cells:alt?[esc(typeText(q[0])),dots(q[1],22),dots(q[2],20),num(f(q[4],6)),num(f(q[5],6)),num(f(q[6],4),'warm')]:[num(q[0]),esc(q[2]),esc(typeText(q[3])),num(f(q[6],5)),num(f(q[7],5),'warm'),num(f(q[8],5))]}));
 let rhs=alt?side('排线板 · 独立检出',kv('类型',esc(typeText(cur[0]))),kv('对象',dots(cur[1],27)),kv('网络',dots(cur[2],28)),kv('层编号',num(cur[3])),kv('差额',num(f(cur[6],6),'warm')+' 微米'),link('probe','检查临界值试验')):side('选中对象',kv('来源',num(cur[0]+' / '+cur[2])),kv('对象一',dots(cur[4],25)),kv('对象二',dots(cur[5],25)),kv('规则',dots(cur[9],22)),kv('复算值减原生值',num(sign((cur[7]-cur[6])*1e3,3),'warm')+' 微米'),set('lookup',cur[0]+':'+cur[1],'回到原生记录 '+ic('next'),false,'switchlink'));
 const stats=alt?[[811,'已匹配原生间距'],[115,'额外间距对','warm'],[20,'额外孔径项','warm'],[135,'附加复查项']]:[[F(38565),'带正限值的间距记录'],[F(30128),'独立复算成功'],[F(29824),'同样低于限值','good'],[304,'判定不一致','warm']];
 let left=`<section class="sheet">${head}${kpis(stats)}${titlebar(alt?'排线板独立扫查':'均涉及已填充覆铜','选择一行查看对象　/　'+rows.length+' 条')}${table(labels,data)}</section>`;
 setOutput(alt?'复算额外检出':'原生报警差异',rows);
 return split(left,insp('差异定位','REVIEW',rhs,side('两个方向分别统计',para('对 30,128 对原生报警对象复算时，有 304 对没有重现违规。'),para('另对排线板主动搜索，找到原生清单之外的 115 对间距、20 个孔径。两份清单范围不同。')),
 side('复算精度',kv('复算值接近原生值',num(F(D.independent.near))+' 对'),kv('数值对照范围','±0.127 微米'),kv('弧线离散弓高上界','0.0508 微米'),para('数值对照范围只用于衡量两种测量的接近程度。是否违规仍按规则原值判断。')),
 note('差异未裁决','覆铜的边界、有效图层和编辑器内部处理可能影响结果。未用独立复算覆盖任何原生报警。')))
}
function inventoryPage(){
 let rows=D.projects,a=rows[sel.project-1],max=Math.max(...rows.map(t=>t.board+t.sheet));
 let grid=rows.map((q,i)=>({key:'project',v:q.n,active:q===a,cells:[num(String(q.n).padStart(2,'0')),`<span class="truncate" title="${esc(q.name)}">${esc(nameOnly(q.name))}</span>`,q.layouts,q.pages,num(F(q.board)),num(F(q.sheet)),`<span class="strip"><i style="width:${100*q.board/max}%;background:${C.teal}"></i><i style="width:${100*q.sheet/max}%;background:${C.orange}"></i></span>`]}));
 const top=heading('工程清单','F 盘原始资料　 /　按在用板图和原理图组核对',link('native','查看原生记录'));
 const main=`<section class="sheet">${top}${kpis([[19,'工程'],[62,'板图'],[375,'原理图页面'],[F(55290),'完整原生记录']])}${titlebar('样本范围','绿色为板级违规　·　橙色为原理图记录')}${table(['编号','工程名称','板图','图页','板级违规','原理图记录','合计分布'],grid)}</section>`;
 let rhs=insp('工程信息','F / '+String(a.n).padStart(2,'0'),side(esc(nameOnly(a.name)),kv('板图',num(a.layouts)+' 份'),kv('原理图组',num(a.parents)+' 组'),kv('原理图报错',num(a.errors)+' 条'),kv('板级规则',num(F(a.definitions))+' 项'),kv('选择器',num(F(a.selectors))+' 项'),kv('原件指纹',dots(a.sha,19),'mono')),
 side('定位到具体文档',...a.docs.slice(0,9).map(k=>{let q=D.docs[k];return `<div class="kv">${set('gotoDoc',k,esc(k)+' '+dots(q.kind==='pcb'?q.name:q.pages+' 页',10),false,'switchlink')}<span class="r">${F(q.count)} 条</span></div>`}),a.docs.length>9?para('打开任一文档后，可在原生记录页切换全部 '+a.docs.length+' 份文档。'):''),
 side('整体还原范围',kv('板级定义',num(F(1242))),kv('规则选择器',num(F(13982))),kv('图纸配置中的规则',num(D.audit.native.sheetRuleCount)),ref('表格/规则与选择器.csv','导出规则索引')),
 note('统计口径',a.n===7?'大型工程按七个在用板组分别检查，以文档标识核对全部 146 页。':'原生记录总数包含板级违规和各种严重度的原理图记录。不同版本和板图分别计数。'));
 setOutput('工程清单',rows);return split(main,rhs)
}
function reviewPage(){
 const a=D.manager.accepted,r=D.gate,entries=[['资料绑定','14 份源文件','设计、固件与模型','核对指纹'],['模型判定',F(D.audit.summary.checked)+' 条断言','双工具逐项重放','结果一致'],['板图复开','4 次检查','两次独立导入','板级为零'],['工程交接',a.linkCount+' 条连接','逐项核对端点','仅供评审']];
 let p='';
 for(let i=0;i<4;i++){
   let x=14+240*i,q=entries[i];
   p+=box(x,24,210,162,'white',C.line)+box(x,24,210,5,i===3?C.gold:C.teal)+tt(x+16,57,'0'+(i+1),16,C.grey)+tx(x+53,57,q[0],15,C.ink,'start',650)+tx(x+16,98,q[1],20,C.ink,'start',650)+tx(x+16,124,q[2],13,C.grey)+tx(x+16,159,q[3],14,i===3?C.sand:C.teal,'start',650);
   if(i<3)p+=arrow(x+214,105,x+236,105)
 }
 p+=rectHead(14,211,930,294,'尚未解决的工程事项','REVIEW REQUIRED',C.gold);
 let items=[['原理图检查','92 条','91 个偏离格点对象，另有一组 16 个悬空引脚。'],['跨图比较','44 项','独立逐脚核对一致，原生跨图比较仍有差异。'],['原生枚举','1 段','归档共有 753 段直线，编辑器仅返回 752 段。'],['固件与台架','待实测','行为仿真尚未验证固件周期、噪声或整机硬件。']];
 items.forEach(([k,v,s],i)=>{let y=283+i*60;p+=circ(39,y-5,4,C.sand)+tx(57,y,k,15,C.ink,'start',650)+tx(238,y,v,16,C.sand,'start',650)+tx(387,y,s,14,C.sub);if(i<3)p+=line(33,y+24,921,y+24,'#e0e7e3')});
 const main=chart('工程评审交接','OpenSysML　 /　只读接收接口与版本核验',badge('待人工评审','warm'),svg(p,960,523,'交接依赖与仍待追踪的工程事项'),leg([[C.teal,'核验完成'],[C.gold,'人工评审']],'本地测试身份，未绑定远端工程'));
 const below=dock('接口反例试验','9 / 9 个异常输入均被拒绝',['异常类型','试验内容','结果'],[['绑定完整性','缺少连接、端点顺序反转',badge('拒绝 2 项','good')],['来源与版本','提交标识、快照、源模型、需求版本改变',badge('拒绝 4 项','good')],['工程上下文','构型、工况或设计版本改变',badge('拒绝 3 项','good')]],'compact');
 let ix=insp('本地交接','READ ONLY',side('接收端核验',hero(a.linkCount,'条连接',badge('绑定一致','good')),kv('提交标识',dots(a.submission,18),'mono'),kv('候选指纹',dots(a.candidate,18),'mono'),kv('本次附加断言',num(F(a.checkCount))+' 条'),kv('写入 / 发布','均未授权','warm')),
   side('智能体操作',kv('工具调用',num(r.length)+' 次'),kv('预期拒绝',num(r.filter(q=>!q.ok).length)+' 次'),para('在本机按固定次序调用受限工具，验证越序、参数越界和预检未通过时的拦截。没有请求远端模型推理。')),
   side('接口文件',ref('study/interface/submission.json','设计与变更提交包'),ref('suite/data/manager/attachment.json','模型核验附件'),ref('suite/data/manager/attachment.schema.json','附件数据格式'),ref('suite/data/manager/context.schema.json','管理端上下文格式')),
   note('接入时必须重新绑定','由工程管理主机提供真实项目、分支、提交、根元素和有序连接。包内身份只用于本地回归测试。'));
 setOutput('工程交接',D.manager);return split(main+below,ix)
}
