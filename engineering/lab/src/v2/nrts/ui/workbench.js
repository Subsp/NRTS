import {magnify,position,presentArea} from "./viewport.js";
import {spotlight} from "./board_review.js";
import {by,dom,button,diagram,panels,icon} from "./panels.js";

import {TaskControl,retained} from "./task_control.js";

const guard=new TaskControl();
const input=by("message"), log=by("log"), canvas=by("canvas"), notice=by("notice");
const token=location.hash.slice(1)||sessionStorage.getItem("local-token");
const random=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,"0")).join("");
const reload=performance.getEntriesByType("navigation")[0]?.type==="reload";
const sid=(reload&&sessionStorage.getItem("local-token")===token&&sessionStorage.getItem("panel-id"))||random();
if(token){
 sessionStorage.setItem("local-token",token);sessionStorage.setItem("panel-id",sid);
 history.replaceState(null,"",location.pathname)
}

let serial=0, active, current, deferred, poll, stalled, resizing;
const memory=new Map();
const area=()=>[canvas.scrollLeft,canvas.scrollTop,by("details").scrollTop,by("nav").scrollTop];
const scope=v=>JSON.stringify([active.project,active.revision,v.view,v.group,v.net,v.scope,v.anchor,v.facet,v.partPage,v.chunk,v.detailPage,v.section,v.selection?.id,v.showSource,v.details,v.fullName,v.hidden,v.designReview?.member,v.designReview?.mode,v.designReview?.offset,
 v.designReview?.parts?.map(x=>x.id),v.designReview?.contacts?.slice(0,1).map(x=>x.id),v.designReview?.pads,v.designReview?.sha]);
const busy=msg=>{
 by("activity").textContent=msg||"";
 by("activity").classList.toggle("busy",!!msg);
 document.body.dataset.busy=String(!!msg)
};

let followAnswer=true, liveWide=false;
const followLatest=()=>{if(followAnswer)log.scrollTop=log.scrollHeight};
log.addEventListener("scroll",()=>{followAnswer=log.scrollTop+log.clientHeight>=log.scrollHeight-3},{passive:true});
new ResizeObserver(followLatest).observe(log);

function engine(data){
 const badge=by("engine"),a=data.agent;
 const live=a?.driver==="codex";
 const title=live?a.model+" · 中":a?"模拟测试":"本地规则";
 const state=a?.phase||"local";
 const stage=({running:"调查中",failed:"未完成",completed:a?.successful?"已收到工具结果":"未调用工具",
    cancelled:"已停止",ready:"待命",preview:"待你确认",paused:"已暂停",checking:"本地核对",blocked:"未形成修改提议"})[state];
 badge.dataset.state=state;
 badge.textContent=title+(state==="failed"?" · 未完成":"");
 badge.title=stage?title+" · "+stage:"本机规则与工程工具，未连接实时模型";
 if(live)badge.title+=" · 联网模型";
 if(data.continuesAfterConfirmation)badge.title+=" · 确认后续查";
}
function progress(data){
 const a=data.agent;
 if(!data.busy)return "";
 if(!a||a.phase!=="running")return "正在核对";
 if(data.interimGraph)return "临时图 · 核对中 "+Math.floor(a.elapsed||0)+" 秒";
 const state=a.readers?(a.readersDone===a.readers?"交叉复核":"分工核查 "+a.readersDone+"/"+a.readers)
  :a.calls?"调查中":"等候模型";
 return state+" · "+Math.floor(a.elapsed||0)+" 秒"
}

// Plain text only. A table uses native cells, never provider HTML or links.
function explain(container,value){
 const body=dom("div","answer-body",null,container);
 const lines=value.split(/\r?\n/);
 const cells=s=>/^\|.*\|$/.test(s?.trim())?s.trim().slice(1,-1).split("|").map(t=>t.trim()):[];
 const text=[];
 const flush=()=>{
  const part=text.splice(0).join("\n").trim();
  if(part)dom("p","",part,body)
 };
 for(let i=0;i<lines.length;i++){
  const header=cells(lines[i]),rule=cells(lines[i+1]);
  if(header.length<2||rule.length!==header.length||!rule.every(v=>/^:?-{2,}:?$/.test(v))){
   text.push(lines[i]);
   continue
  }
  flush();
  const wrap=dom("div","answer-table",null,body),table=dom("table","",null,wrap);
  const head=dom("tr","",null,dom("thead","",null,table));
  for(const item of header)dom("th","",item,head).scope="col";
  const rows=dom("tbody","",null,table);
  i++;
  while(cells(lines[i+1]).length===header.length){
   const row=dom("tr","",null,rows);
   for(const item of cells(lines[++i]))dom("td","",item,row)
  }
 }
 flush();
 container.addEventListener("toggle",()=>{
  if(!container.open)return;
  const box=log.getBoundingClientRect(),rect=container.getBoundingClientRect();
  if(rect.bottom>box.bottom)log.scrollTop+=Math.max(0,rect.top-box.top-8)
 })
}
function chat(answer,text,scene,rememberRef=true){
 const old=log.lastElementChild;
 if(old?.classList.contains("assistant"))old.classList.add("older");
 if(text)dom("div","user",text,log);
 const message=dom("article","assistant",null,log),author=dom("div","author",null,message);
 dom("span","emblem","N",author);
 const a=active.agent;
 const live=a?.driver==="codex";
 const label=["completed","running"].includes(a?.phase)?(live?"工程智能体":"模拟测试"):a?"工程工作台":"本地助手";
 dom("strong","",label,author);
 if(a?.phase==="running"){
  dom("small","progress-time",Math.floor(a.elapsed||0)+" 秒",author)
 }
 if(a?.phase==="completed"){
  const label=a.readers?"分工核查 "+(a.readersDone-a.readersFailed)+"/"+a.readers:a.successful?"修订 "+active.revision:"未核验工程";
  dom("small","",label,author)
 }
 if(a?.phase==="completed"&&a.unchangedView)dom("small","retained-note","图面保持原样 · "+(scene?.title||"上一视图"),message);
 dom("p","",answer,message);
 if(active.answerDetail&&answer===active.answer){
  const detail=dom("details","answer-detail",null,message);
  dom("summary","",active.pending?"查看智能体的提议说明":"展开完整回答",detail);
  explain(detail,active.answerDetail)
 }
 if(active.localStep&&scene?.replay&&a?.phase==="completed"){
  const t=active.localStep;
  const step=dom("div","local-step",null,message);
  dom("small","",(t.trial?"假设回放":"模型回放")+" · 第 "+t.number+" 步 · "+t.event,step);
  dom("span","",t.start+" → "+t.end,step);
  if(t.action)dom("strong","","记录动作　"+t.action,step)
 }
 const sel=scene?.selection;
 if(sel&&rememberRef&&!scene.comparison&&(!a||a.phase==="completed")){
  const btn=button(message,{title:sel.title,say:sel.say,id:sel.id},"plain ref","point");
  btn.dataset.history="true";btn.dataset.project=active.project;btn.dataset.rev=active.revision;
  btn.dataset.view=scene.view;
  const commands={system:"整机拓扑",inside:"保护板与对象属性",trace:"跨板路径追踪",power:"电机供电",overview:"整机功能总览",
   adjacent:"电机与相邻通路",protection:"保护板内部通路",imaging:"图像采集与记录",current:"供电电流核对",
   board:"单网按位置识别",group:scene.group,bus:"总线功能总览"};
  btn.dataset.return=commands[scene.view]||""
 }
 while(log.childElementCount>90)log.firstElementChild.remove();
 followAnswer=true;
 followLatest()
}
function size(){
 input.style.height="auto";
 input.style.height=Math.min(120,input.scrollHeight)+"px"
}
function decision(data){
 // The hint comes from the trusted host only. Never auto-fill or send it.
 const hint=by("decision");
 const words=data.agent&&data.pending&&!data.busy&&data.confirmation
  ?"可回复“"+data.confirmation+"”或“取消”":"";
 hint.hidden=!words;
 if(hint.textContent!==words)hint.textContent=words
}

function present(data,intent){
 engine(data);
 decision(data);
 const old=active?.scene, v=data.scene;
 // A model can take minutes. Do not rebuild the diagram, move focus or reset scroll on each heartbeat.
 if(data.agent?.phase==="running"&&intent?.action==="poll"&&data.busy&&
    active?.agent?.phase==="running"&&active.project===data.project&&active.revision===data.revision&&
    active.interimGraph===data.interimGraph){
  const p=log.lastElementChild?.querySelector("p");
  if(p&&data.answer!==active.answer)p.textContent=data.answer;
  const elapsed=log.lastElementChild?.querySelector(".progress-time");
  if(elapsed)elapsed.textContent=Math.floor(data.agent.elapsed||0)+" 秒";
  followLatest();
  active=data;
  document.body.dataset.serial=data.serial;
  busy(progress(data));
  poll=setTimeout(()=>send({action:"poll"}),850);
  return
 }
 const prior=area(),previousScale=Number(canvas.dataset.magnification)||100;
 const oldScope=old&&scope(old);
 if(oldScope&&!active.interimGraph)memory.set(oldScope,prior);
 if(memory.size>96)memory.delete(memory.keys().next().value);
 const switched=active&&active.project!==data.project;
 active=data;
 document.body.dataset.serial=data.serial;
 document.body.dataset.revision=data.revision;
 document.body.dataset.pending=data.pending;
 document.body.dataset.interim=String(!!data.interimGraph);
 document.body.dataset.project=data.project;
 if(switched){
  log.replaceChildren();
  memory.clear()
 }
 document.body.dataset.layout=data.layout||"normal";
 setWidth(data.agent?liveWide:data.layout==="chat");
 panels(data);
 magnify(canvas,data.zoomPercent);
 if(v.selection?.kind==="port")hover(null);
 const restore=!data.viewport&&memory.has(scope(v))&&((data.agent&&oldScope===scope(v))||data.restoredView||(!data.agent&&v.kind==="atlas"&&intent?.text&&/返回|恢复|回到/.test(intent.text)));
 if(data.viewport){
  const ratio=data.viewport==="zoom"?Number(canvas.dataset.magnification)/previousScale:1;
  canvas.scrollLeft=(prior[0]+canvas.clientWidth/2)*ratio-canvas.clientWidth/2;
  canvas.scrollTop=(prior[1]+canvas.clientHeight/2)*ratio-canvas.clientHeight/2;
  by("details").scrollTop=prior[2];by("nav").scrollTop=prior[3]
 }else if(restore){
  const [x,y,z,n]=memory.get(scope(v));
  canvas.scrollLeft=x;canvas.scrollTop=y;by("details").scrollTop=z;by("nav").scrollTop=n
 }else if(old?.view!==v.view||old?.scope!==v.scope||old?.partPage!==v.partPage||old?.chunk!==v.chunk||old?.detailPage!==v.detailPage){
  canvas.scrollTop=canvas.scrollLeft=0
 }
 const locate=!restore&&(old?.selection?.id!==v.selection?.id||old?.view!==v.view||old?.selectionHidden&&!v.selectionHidden);
 const moved=presentArea(canvas,v,data.viewport,locate);
 if(data.busy&&intent?.action==="poll"){
  const p=log.lastElementChild?.querySelector("p");
  if(p)p.textContent=data.answer;
  followLatest()
 }else if(intent?.action!=="navigate"){
  // A progress line belongs to the same exchange as the finished result.
  if(log.lastElementChild?.dataset.progress==="true")log.lastElementChild.remove();
  if(moved||data.answer||intent?.text)chat(moved||data.answer,intent?.text,v,!data.busy&&!data.viewport)
 }
 const last=log.lastElementChild;
 if(last){
  last.dataset.current="true";
  last.dataset.progress=String(data.busy)
 }
 for(const ref of log.querySelectorAll("[data-history]")){
  if(ref.dataset.rev!==String(active.revision)||ref.dataset.project!==active.project||v.comparison){
   ref.disabled=true;ref.title="当前范围或修订已改变"
  }else{
   ref.disabled=false;ref.title="定位"+ref.textContent
  }
 }
 if(data.busy)poll=setTimeout(()=>send({action:"poll"}),480);
 if(intent?.key){
  const choices=[...document.querySelectorAll('[data-say]')].filter(e=>!e.disabled&&e.getClientRects().length&&e.tagName===intent.tag
     &&(!intent.closest||e.closest('#'+intent.closest)));
  const found=choices.find(e=>e.dataset.say===intent.key&&(!intent.widget||e.classList.contains(intent.widget)))||
   choices.find(e=>intent.id&&e.dataset.id===intent.id&&(!intent.widget||e.classList.contains(intent.widget)));
  (found||input).focus({preventScroll:true})
 }
 if(intent?.typed||intent?.recovery)input.focus({preventScroll:true});
 busy(progress(data));
 by("send").disabled=false
}

function warning(text,withRetry=false){
 decision({});
 notice.replaceChildren(document.createTextNode(text));
 if(withRetry){
  const btn=dom("button","compact","重试连接",notice);
  btn.addEventListener("click",()=>send({action:"open",recovery:true}))
 }
 notice.hidden=false
}

async function send(intent){
 // A panel resize must not submit the button caption as a new model goal.
 if(active?.agent&&intent.action==="say"&&["展开对话栏","展开对话","恢复宽度"].includes(intent.text)){
  liveWide=intent.text!=="恢复宽度";
  setWidth(liveWide);
  if(intent.typed){input.value="";size();input.focus({preventScroll:true})}
  return
 }
 if(stalled&&!intent.recovery){warning("请先核对当前状态。",true);return}
 if(current){
  // Only unambiguous read navigation may replace an earlier read request.
  if(intent.action==="navigate"&&current.action==="navigate"){
   // The first click can still be in flight when the user opens the same item.
   if(current.gesture==="pick"&&intent.id&&intent.revision===current.revision)deferred=intent;
  }else if(intent.safe&&current.safe&&intent.action==="say"){
   deferred=intent;
   indicate(intent)
  }else if(intent.action==="say"){
   if(current.action!=="open"&&intent.typed&&guard.request(intent.text,active)){
    deferred=null;
    if(intent.text===input.value.trim()){input.value="";size()}
    warning("已收到"+guard.action+"请求，正在核对任务状态。")
   }else warning(intent.typed?retained:"上一项操作还在核对。请等结果返回后再操作。")
  }
  return
 }
 if(intent.action==="say"&&(!serial||!intent.text))return;
 current=intent;
 clearTimeout(poll);
 if(intent.action!=="poll"||!input.value.trim())notice.hidden=true;
 if(intent.recovery){
  document.body.dataset.disconnect="checking";
  busy("正在取回状态");
  by("send").disabled=true
 }
 if(intent.typed&&intent.text===input.value.trim()){
  input.value="";size()
 }
 if(intent.action==="say"){
  indicate(intent);
  busy(intent.safe?"正在定位":"正在核对");
 }
 const body={op:"dialogue",session:sid,action:intent.action};
 body.small=innerWidth<780||innerHeight<670;
 if(intent.action!=="open")body.serial=serial;
 if(intent.action==="say")body.text=intent.text;
 if(intent.action==="navigate"){
  Object.assign(body,{gesture:intent.gesture,target:intent.target,revision:intent.revision});
  indicate(intent)
 }
 const signal=AbortSignal.timeout(100000);
 let received;
 try{
  const response=await fetch("/api",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
   body:JSON.stringify(body),signal});
  const data=await response.json();
  if(!response.ok||!Number.isSafeInteger(data.serial)||data.serial<=serial&&!intent.recovery)throw Error("session");
  if(intent.action!=="open"&&data.serial!==serial+1)throw Error("sequence");
  serial=data.serial;
  received=data;
  stalled=false;
  document.body.dataset.disconnect="false";
  if(data.navigationNotice){
   deferred=null;warning(data.navigationNotice);return
  }
  if(deferred&&current.safe&&(data.revision!==active?.revision||data.project!==active?.project||data.scene.kind!=="atlas"||data.pending)){
   deferred=null
  }
  if(!deferred||!intent.safe){
   present(data,intent);
   if(intent.recovery)warning("已重新核对当前状态，未重发上次操作。")
  }
  if(!guard.action&&intent.follow&&data.scene.kind==="atlas"&&!data.pending&&!deferred&&intent.follow.revision===data.revision){
   deferred=intent.follow
  }
 }catch(error){
  deferred=null;stalled=true;
  document.body.dataset.disconnect="true";
  busy("");by("send").disabled=false;
  if(intent.typed&&intent.text&&!input.value){input.value=intent.text;size()}
  warning("连接中断",true)
 }finally{
  current=null;
  if(guard.action){
   const next=guard.release(received);
   deferred=null;
   if(next)send({action:"say",text:next,control:true});
   else if(received)warning("上一项操作已经结束或范围已变。请核对当前结果，未向后续任务发送指令。")
  }else if(deferred){const chosen=deferred;deferred=null;send(chosen)}
  else indicate({})
 }
}
function indicate(intent){
 for(const el of document.querySelectorAll(".aim"))el.classList.remove("aim");
 if(intent.id&&intent.safe){
  for(const el of document.querySelectorAll("#canvas [data-id], #nav [data-id], #details tr[data-id]")){
   if(el.dataset.id===intent.id)el.classList.add("aim")
  }
 }
}
let lastPick=null;
function direct(node,keyboard,detail){
 const v=active?.scene, id=node.dataset.id, value=node.dataset.say;
 if(!v)return false;
 if(node.dataset.history&&!v.selectable?.some(x=>x.id===id))return false;
 let gesture="",target=id;
 if(v.storedLayouts&&id){
  gesture="open"
 }else if(v.kind==="atlas"&&!v.comparison&&v.view!=="build"){
  if(id&&v.selectable?.some(x=>x.id===id)){
   const now=performance.now(),region=node.closest("#canvas,#nav,#details")?.id;
   const twice=!keyboard&&lastPick?.id===id&&lastPick.region===region&&
    lastPick.revision===active.revision&&lastPick.project===active.project&&
    (detail===2||now-lastPick.time<480);
   gesture=node.classList.contains("line-action")?"source":
    node.classList.contains("expand")||twice?"open":"pick";
   lastPick=gesture==="pick"&&!keyboard?{time:now,id,region,revision:active.revision,project:active.project}:null
  }else if(["返回","查看来源","收起来源"].includes(value)||v.view==="generic"&&
     ["工程拓扑","回到上层","展开当前部件","查看当前部件的端口","只看当前对象的相邻关系",
      "上一组","下一组","定位端点一","定位端点二","上一条资料依据","下一条资料依据"].includes(value)){
   gesture="view";target=value
  }else if(v.view==="generic"&&node.closest("#canvas,#nav,#details,#reply-to")){
   return true
  }
 }else if(v.designReview||v.designProof){
  gesture="view";target=value
 }
 if(!gesture)return false;
 if(active.pending||active.busy){
  if(id)indicate({safe:true,id});
  return true
 }
 if(gesture!=="pick")lastPick=null;
 const intent={action:"navigate",gesture,target,id,revision:active.revision,safe:true};
 if(keyboard){intent.key=value;intent.tag=node.tagName;intent.closest=node.closest("#canvas,#nav,#toolbar,#details")?.id}
 send(intent);
 return true
}
function speak(node, keyboard=false,detail=0){
 if(active?.interimGraph||node.disabled||!node.dataset.say)return;
 if(direct(node,keyboard,detail))return;
 const value=node.dataset.say;
 const intent={action:"say",text:value,id:node.dataset.id, safe:/^定位/.test(value)&&!active?.scene.comparison,
   revision:active?.revision};
 if(keyboard){
  intent.key=value;intent.tag=node.tagName;
  intent.widget=["wire","port","device","toggle","pin-label","wire-tag","ref"].find(k=>node.classList.contains(k));
  intent.closest=node.closest("#canvas,#nav,#toolbar,#details,#detail-caption,#reply-to,#choices")?.id
 }
 if(node.dataset.history&&node.dataset.return&&active.scene.view!==node.dataset.view&&
     !active.scene.selectable?.some(x=>x.id===node.dataset.id)){
  send({action:"say",text:node.dataset.return,follow:intent})
 }else send(intent)
}
document.addEventListener("click",e=>{
 const node=e.target.closest("[data-say]");
 if(node){e.preventDefault();speak(node,e.detail===0,e.detail)}
});
document.addEventListener("keydown",e=>{
 if(e.isComposing||e.keyCode===229)return;
 const node=e.target.closest("[data-say]");
 if(node&&!node.matches("button")&&["Enter"," "].includes(e.key)){
  e.preventDefault();if(!e.repeat)speak(node,true)
 }else if(!e.altKey&&!e.metaKey&&!e.ctrlKey&&e.key.length===1&&!node&&!e.target.closest("a,textarea,input,button")){
  input.focus()
 }
});
by("composer").addEventListener("submit",e=>{
 e.preventDefault();
 const text=input.value.trim();
 if(text)send({action:"say",text,typed:true,safe:false});
 else input.focus()
});
input.addEventListener("input",size);
input.addEventListener("keydown",e=>{
 if(!e.isComposing&&e.keyCode!==229&&e.key==="Enter"&&!e.shiftKey){
  e.preventDefault();
  if(!e.repeat)by("composer").requestSubmit()
 }
});
// Keep the same language action reachable when the chat header is folded.
const mobileChat=window.matchMedia("(max-width:880px)");
function placeChatToggle(){
 const toggle=by("wide");
 if(mobileChat.matches)by("bar").insertBefore(toggle,by("alternate"));
 else by("chat").querySelector(".panel-head").append(toggle)
}
mobileChat.addEventListener("change",placeChatToggle);
placeChatToggle();
function setWidth(wide){
 document.body.classList.toggle("expanded",!!wide);
 by("wide").setAttribute("aria-expanded",String(wide));
 by("wide").textContent=wide?"恢复宽度":"展开对话栏"
}
by("wide").addEventListener("click",()=>{
 send({action:"say",text:by("wide").textContent})
});
const hover=(node)=>{
 const focus=active?.scene.selection;
 const id=node?.dataset.endpoint||(!node&&focus?.kind==="port"?focus.id:null), uid=node?.dataset.id;
 const objects=new Set(), ends=new Set();
 for(const g of canvas.querySelectorAll(".hover"))g.classList.remove("hover");
 if(!id&&!node?.classList.contains('wire'))return;
 for(const g of canvas.querySelectorAll(".wire")){
  const pair=g.dataset.pair.split(' ');
  if(id?pair.includes(id):g.dataset.id===uid){
   g.classList.add("hover");
   pair.forEach(k=>ends.add(k));
   g.dataset.items.split(' ').forEach(k=>objects.add(k))
  }
 }
 for(const obj of canvas.querySelectorAll("[data-object]")){
  if(obj.dataset.endpoint?ends.has(obj.dataset.endpoint):objects.has(obj.dataset.object))obj.classList.add("hover")
 }
};
function pointTo(e){
 if(active?.scene.designReview)spotlight(canvas,e.target.closest("[data-trace]"));
 else hover(e.target.closest(".port,.wire"))
}
canvas.addEventListener("pointerover",pointTo);
canvas.addEventListener("focusin",pointTo);
canvas.addEventListener("focusout",()=>hover(null));
canvas.addEventListener("pointerleave",()=>hover(null));
let previousSize="";
canvas.addEventListener("scroll",()=>position(canvas),{passive:true});
new ResizeObserver(entries=>{
 const box=entries[0].contentRect,key=[box.width,box.height].join("-");
 if(!active||previousSize===key)return;
 previousSize=key;
 const intent=document.activeElement?.closest("#canvas [data-say]")?.dataset.say;
 cancelAnimationFrame(resizing);
 resizing=requestAnimationFrame(()=>{
  const [x,y]=area();
  diagram(active.scene);
  magnify(canvas,active.zoomPercent);
  canvas.scrollTo(x,y);
  presentArea(canvas,active.scene,null,!active.viewport&&!active.restoredView&&(!active.zoomPercent||active.zoomPercent===100));
  if(active.scene.selection?.kind==="port")hover(null);
  if(intent)[...canvas.querySelectorAll("[data-say]")].find(x=>x.dataset.say===intent)?.focus({preventScroll:true})
 })
}).observe(canvas);
by("chat").querySelector("strong").prepend(icon("chat"));
by("build").prepend(icon("branch"));
by("send").disabled=true;
size();input.focus({preventScroll:true});send({action:"open"});
