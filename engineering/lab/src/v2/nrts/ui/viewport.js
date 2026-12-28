// Only move the view of already painted elements. A pan never selects something else.
function bounds(canvas){
 const w=canvas.clientWidth,h=canvas.clientHeight;
 return {w,h,x:Math.max(0,canvas.scrollWidth-w),y:Math.max(0,canvas.scrollHeight-h)}
}
export function position(canvas){
 const {w,h,x,y}=bounds(canvas),header=document.getElementById("heading");
 let map=header.querySelector(".window-map");
 if((x<2&&y<2)||!w||!h||!canvas.querySelector("svg.diagram")){
  map?.remove();
  return
 }
 if(!map){
  map=document.createElement("span");
  map.className="window-map";
  map.appendChild(document.createElement("i"));
  map.setAttribute("role","img");
  header.append(map)
 }
 const point=map.firstElementChild;
 const pct=n=>(100*n).toFixed(1)+"%";
 Object.assign(point.style,{
  width:pct(w/(w+x)),height:pct(h/(h+y)),
  left:pct(canvas.scrollLeft/(w+x)),top:pct(canvas.scrollTop/(h+y))
 });
 map.title="浅色框表示画布中的可见区域。可以说“向右看一屏”或“回到当前选区”。";
 map.setAttribute("aria-label","画布局部，左边距 "+pct(canvas.scrollLeft/(w+x))+"，上边距 "+pct(canvas.scrollTop/(h+y))+"。"+map.title)
}
export function magnify(canvas,level=100){
 // Only resize the drawn scene. Keep model coordinates, hit targets and data unchanged.
 const percent=Number.isInteger(level)&&level>=65&&level<=240?level:100;
 const svg=canvas.querySelector("svg.diagram");
 const compact=canvas.querySelector(".small-design");
 const target=svg||compact;
 if(target&&percent!==100){
  if(svg){
   const r=svg.viewBox.baseVal;
   svg.setAttribute("width",r.width*percent/100);
   svg.setAttribute("height",r.height*percent/100)
  }else compact.style.zoom=String(percent/100)
  target.dataset.magnification=percent
 }
 canvas.dataset.magnification=target?percent:100
}
function focusOn(canvas,view,force){
 const uid=view.selection?.id||(view.designReview?.mode==="component"&&view.designReview.parts[0]?.id);
 if(!uid||view.selectionHidden)return false;
 const targets=[...canvas.querySelectorAll("[data-id]")].filter(e=>e.dataset.id===uid&&e.getClientRects().length);
 const item=targets.find(e=>e.matches(".port,.measure,.device,.wire,.container,.internal"))||targets[0];
 if(!item)return false;
 const rect=item.getBoundingClientRect(),frame=canvas.getBoundingClientRect();
 const left=rect.left-frame.left,top=rect.top-frame.top;
 const {w,h}=bounds(canvas);
 if(force||left<0||left+rect.width>w)canvas.scrollLeft+=Math.round(left+(rect.width-w)/2);
 if(force||top<0||top+rect.height>h)canvas.scrollTop+=Math.round(top+(rect.height-h)/2);
 return true
}
export function presentArea(canvas,view,command,focus=false){
 const {x,y,w,h}=bounds(canvas);
 let note="";
 if(command==="origin"){
  canvas.scrollTo(0,0)
 }else if(command==="zoom"){
  if(!canvas.querySelector("svg.diagram,.small-design"))note="当前内容没有可缩放的拓扑图。";
 }else if(command==="target"){
  if(!focusOn(canvas,view,true))note="选区没有独立的图上位置，视窗保持不变。"
 }else if(command){
  const half=command.endsWith("Half"),move=command.replace(/Half$/,"");
  const [a,b]=({up:[0,-1],left:[-1,0],right:[1,0],down:[0,1]})[move]||[0,0];
  const before=[canvas.scrollLeft,canvas.scrollTop];
  // A little overlap keeps a crossing wire identifiable while paging.
  canvas.scrollBy(Math.round(w*(half ? .44 : .86))*a,Math.round(h*(half ? .44 : .86))*b);
  if(before[0]===canvas.scrollLeft&&before[1]===canvas.scrollTop){
   note=x<2&&y<2?"当前内容已完整显示。":"已到画布这一侧的边界。"
  }
 }else if(focus&&(x>1||y>1))focusOn(canvas,view,false);
 position(canvas);
 return note
}
