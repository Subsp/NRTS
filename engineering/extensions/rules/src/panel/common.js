'use strict';
const D=JSON.parse(document.getElementById('data').textContent);document.getElementById('data').remove();
const $=s=>document.getElementById(s),esc=v=>String(v??'').replace(/[&<>"']/g,q=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[q]));
const F=(n,d=0)=>Number(n).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d}), f=(n,d=3)=>Number(n).toFixed(d), fmt=(n,d=3)=>Number(Number(n).toFixed(d)).toString(),sign=(n,d=2)=>(n>0?'+':'')+f(n,d);
const C={ink:'#253134',line:'#ced9d6',grey:'#647572',ghost:'#94a49f',sub:'#536665',gold:'#f7c633',sand:'#ad760a',light:'#fff2c4',blue:'#3677ad',teal:'#157e63',mint:'#8fc9b5',red:'#b44234',orange:'#c26d2d',bg:'#f7f9f8',white:'#fff'};
const icons={
 menu:'M3 6h18M3 12h18M3 18h18', lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3m-4 4v3',
 folder:'M3 6h7l2 2h9v11H3zM3 6V4h7l2 2',book:'M3 5q5-2 9 1 5-3 9-1v14q-5-2-9 1-4-3-9-1zM12 6v14',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',file:'M5 3h9l5 5v13H5zM14 3v6h5M8 13h8m-8 4h6',
 board:'M3 4h18v16H3zM6 7h3v3H6zM15 14h3v3h-3zM9 8h4v7h2M6 16h4m6-8h2',
 width:'M4 8h16m-16 8h16M8 4v5m0 6v5M16 4v5m0 6v5M5 12h14M8 10l-3 2 3 2m8-4 3 2-3 2',
 native:'M3 5h18v4H3zM3 12h8v7H3zM15 12h6v7h-6zM6 7h1M7 15v1',
 route:'M4 18h5l7-12h4M4 13h3l5-9M12 20l4-7h4M2 18h2m16-12h2',
 digital:'M2 17h4V7h5v10h5V7h5v10h1', analog:'M2 12c3 0 3-8 6-8s5 16 8 16 3-8 6-8',
 mixed:'M2 8c3 0 3-5 5-5s3 9 5 9 4-8 6-8 2 4 4 4M2 19h6v-5h5v5h5v-5h4',
 inspect:'M5 4h14v16H5zM8 9l2 2 5-5M8 15h8M8 18h5',
 inventory:'M3 4h7v7H3zM14 4h7v7h-7zM3 15h7v5H3zM14 15h7v5h-7z',
 review:'M4 5h10v3M4 5v14h10v-3M9 12h12m-4-4 4 4-4 4',
 link:'M10 14l4-4m-6 1-2 2a4 4 0 1 0 5 5l2-2m3-3 2-2a4 4 0 1 0-5-5l-2 2',
 trace:'M4 7h16M4 17h16M8 4v6m7 4v6M4 12h16M11 9v6',next:'M9 5l7 7-7 7',
 probe:'M3 20h18M5 15h3l2-10 4 14 2-9 4 5',panel:'M3 4h18v16H3zM15 4v16',
 dot:'M12 3v4m0 10v4M3 12h4m10 0h4M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0',
 info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7h.01M12 11v6'
};
const ic=(id)=>`<svg viewBox="0 0 24 24" class="icon" aria-hidden="true"><path d="${icons[id]||icons.file}" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const navs=[
 ['设计核查',[['board','整板复核','board'],['width','线宽规则回写','width'],['route','定位孔避让','route']]],
 ['电路试验',[['summary','三类电路总览','trace'],['digital','数字 · 步进时序','digital'],['analog','模拟 · 探头滤波','analog'],['mixed','混合 · 测力采集','mixed']]],
 ['规则与证据',[['proof','模型断言','inspect'],['native','原生记录溯源','native'],['probe','临界值试验','probe'],['inspect','几何差异','dot'],['inventory','工程清单','inventory','19'],['review','工程交接','review']]]];
const navflat=navs.flatMap(([g,items])=>items.map(([id,title,icon,badge])=>({id,title,g,icon,badge})));
const sel={stage:3,width:1,hole:0,digital:0,analog:2,mixed:0,frequency:0,probe:0,issue:0,diff:0,diffRow:0,pack:17,doc:'P17B01',row:106,page:0,mode:0,search:'',filter:'',project:17,review:0,sweep:27};
sel.page=4;
let page='board',drawno=0,exportData={},caption='';
const set=(k,v,label,active=false,cls='')=>`<button class="${active?'on ':''}${cls}" data-action="${esc(k)}" data-value="${esc(v)}" aria-pressed="${active}">${label}</button>`;
const tabs=(k,labs,cur=sel[k])=>`<div class="tabs">${labs.map((r,i)=>set(k,i,r,i===cur)).join('')}</div>`;
const link=(id,text)=>`<a class="switchlink" href="#${id}">${esc(text)}${ic('next')}</a>`;
const choose=(key,values,selected=sel[key],aria='选择用例')=>`<select data-change="${esc(key)}" aria-label="${esc(aria)}">${values.map((q,i)=>{let [k,txt]=Array.isArray(q)?q:[i,q];return `<option value="${esc(k)}" ${String(selected)===String(k)?'selected':''}>${esc(txt)}</option>`}).join('')}</select>`;
const heading=(title,note,buttons='')=>`<div class="heading"><div><h1>${title}</h1><div class="sub">${note}</div></div><div class="ctrl">${buttons}</div></div>`;
const badge=(t,cls='')=>`<span class="badge ${cls}">${esc(t)}</span>`;
const verdict=(ok,a='满足',b='未满足')=>badge(ok?a:b,ok?'good':'bad');
const num=(v,c='')=>`<span class="num ${c}">${esc(v)}</span>`;
const hero=(v,unit,state='',cls='')=>`<div class="hero"><div class="metric ${cls}">${esc(v)}<span class="unit">${esc(unit)}</span></div>${state}</div>`;
const kv=(l,r,c='')=>`<div class="kv"><span class="l">${esc(l)}</span><span class="r ${c}">${r}</span></div>`;
const side=(t,...body)=>`<section class="side">${t?'<h3>'+t+'</h3>':''}${body.join('')}</section>`;
const para=v=>`<p>${v}</p>`;
const note=(title,copy)=>`<div class="note"><b>${title}</b>${copy}</div>`;
const insp=(label,code,...data)=>`<aside class="inspector"><div class="rhead">${ic('panel')}${label}<span class="mini">${esc(code)}</span></div>${data.join('')}</aside>`;
const model=(file,label='查看模型原文')=>`<a class="modelLink" target="_blank" rel="noopener" href="suite/models/${esc(file)}">${ic('file')}${esc(label)}</a>`;
const ref=(file,label)=>`<a class="modelLink" target="_blank" rel="noopener" href="${esc(file)}">${ic('link')}${esc(label)}</a>`;
function code(s){return `<pre class="codeblock">${esc(s).replace(/\b(attribute|part|assert|constraint|def|in|Integer|Real|LengthValue|TimeValue|ResistanceValue|ElectricPotentialValue|Boolean|String)\b/g,'<strong>$1</strong>')}</pre>`}
function limit(name){const x=D.source.match(new RegExp('constraint def '+name+' [^}]+}'));return x?code(x[0].replaceAll('        ','  ').replace('\n    }','\n}')):''}
const leg=(a,last='')=>`<div class="legends">${a.map(([c,t,type])=>`<span class="key"><i class="swatch ${type||''}" style="color:${c}"></i>${t}</span>`).join('')}<span class="last">${last}</span></div>`;
const chart=(title,sub,buttons,svg,legend='')=>`<section class="canvas">${heading(title,sub,buttons)}<div class="graph">${svg}</div>${legend}</section>`;
const split=(center,aside)=>`<article class="split"><div class="center">${center}</div>${aside}</article>`;
const kpis=arr=>`<div class="kpis">${arr.map(([v,t,c])=>`<div><b class="${c||''}">${esc(v)}</b><span>${esc(t)}</span></div>`).join('')}</div>`;
const table=(names,rows)=>`<div class="tableWrap"><table><thead><tr>${names.map(q=>`<th>${q}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>{let a=Array.isArray(r)?{cells:r}:r;return `<tr class="${a.active?'active ':''}${a.key?'action':''}" ${a.key?'tabindex="0" data-action="'+esc(a.key)+'" data-value="'+esc(a.v)+'"':''}>${a.cells.map(v=>`<td>${v??'—'}</td>`).join('')}</tr>`}).join('')}</tbody></table></div>`;
const titlebar=(t,r='')=>`<div class="secTitle">${t}<span class="count">${r}</span></div>`;
const dock=(title,count,names,rows,cls='')=>`<div class="dock ${cls}">${titlebar(title,count)}${table(names,rows)}</div>`;
const len=(v,k=6)=>f(v,k)+' 毫米';
const dots=(s,n=16)=>{s=String(s??'');return `<span title="${esc(s)}">${esc(s.length>n?s.slice(0,n-5)+'…'+s.slice(-4):s||'—')}</span>`};
const svg=(content,w=960,h=528,label='工程图')=>`<svg xmlns="http://www.w3.org/2000/svg" class="svgtxt" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label)}" preserveAspectRatio="xMidYMid meet"><defs><pattern id="hazard" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(40)"><rect width="9" height="9" fill="#fff5ca"/><rect width="2.5" height="9" fill="#edc34d"/></pattern><pattern id="mesh" width="15" height="15" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r=".7" fill="#cbd8d4"/></pattern></defs>${content}</svg>`;
const tx=(x,y,v,size=14,c=C.ink,anchor='start',bold=400,mono=false)=>`<text x="${x}" y="${y}" font-size="${size}" fill="${c}" text-anchor="${anchor}" font-weight="${bold}"${mono?' class="fixed"':''}>${esc(v)}</text>`;
const tt=(x,y,v,size=15,c=C.ink,anchor='start',bold=500)=>tx(x,y,v,size,c,anchor,bold,true);
const line=(x,y,a,b,c=C.line,w=1,dash='')=>`<line x1="${x}" y1="${y}" x2="${a}" y2="${b}" stroke="${c}" stroke-width="${w}" ${dash?'stroke-dasharray="'+dash+'"':''}/>`;
const circ=(x,y,r,fill=C.white,edge='none',sw=1)=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="${edge}" stroke-width="${sw}"/>`;
const box=(x,y,w,h,fill=C.white,edge='none',sw=1,r=0)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" stroke="${edge}" stroke-width="${sw}" rx="${r}"/>`;
const path=(p,c,w=2,fill='none',extra='')=>`<path d="${p}" stroke="${c}" stroke-width="${w}" fill="${fill}" stroke-linecap="round" stroke-linejoin="round" ${extra}/>`;
const points=(pts,c,w=2,fill='none',extra='')=>path(pts.map((pt,i)=>(i?'L':'M')+f(pt[0],3)+' '+f(pt[1],3)).join(' '),c,w,fill,extra);
const rectHead=(x,y,w,h,label,id='',color=C.gold)=>box(x,y,w,h,'#fff',C.line)+box(x,y,4,36,color)+tx(x+16,y+24,label,15,C.ink,'start',650)+tt(x+w-15,y+23,id,13,C.grey,'end')+line(x,y+36,x+w,y+36);
const cross=(x,y,r=6,c=C.grey)=>line(x-r,y,x+r,y,c,1)+line(x,y-r,x,y+r,c,1);
const lineMark=(a,b,y,s,col=C.ink,h=6)=>line(a,y,b,y,col,1)+line(a,y-h,a,y+h,col,1)+line(b,y-h,b,y+h,col,1)+tx((a+b)/2,y-6,s,13,col,'middle',550);
const pin=(x,y,col=C.ink)=>circ(x,y,3.5,col);
const ground=(x,y)=>line(x-11,y,x+11,y,C.ink,2)+line(x-7,y+5,x+7,y+5,C.ink,2)+line(x-3,y+10,x+3,y+10,C.ink,2);
const arrow=(x,y,x2,y2,c=C.grey)=>line(x,y,x2,y2,c,1.7)+path(`M${x2-7} ${y2-4}L${x2} ${y2}L${x2-7} ${y2+4}`,c,1.7);
function resistor(x,y,len){let pts=[[x,y],[x+len*.15,y]];for(let i=0;i<8;i++)pts.push([x+len*(.2+i*.085),y+(i%2?6:-6)]);pts.push([x+len*.85,y],[x+len,y]);return points(pts,C.ink,1.9)}
function stepPlot(events,key,getX,base,amplitude,initial,start,end,offset=0){
 let lev=initial;const pts=[];
 for(let [t,k,v]of events){if(k!==key)continue;t=(t-offset)/1000;if(t<start){lev=v;continue}if(t>end)break;
 if(!pts.length)pts.push([getX(start),base-lev*amplitude]);pts.push([getX(t),base-lev*amplitude],[getX(t),base-v*amplitude]);lev=v;}
 if(!pts.length)pts.push([getX(start),base-lev*amplitude]);pts.push([getX(end),base-lev*amplitude]);return pts;
}
function setOutput(title,info){caption=title;exportData=info}
