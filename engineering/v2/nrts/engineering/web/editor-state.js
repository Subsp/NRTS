// Pure layout and UTF-16 source mapping rules shared by the editor and regression tests.
export const minimum=[178,246,286,238]
export const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n))
export function dimensions(width,shown,prefs){
 if(shown.filter(Boolean).length===1)return shown.map(v=>v?width:0)
 const min=minimum.map((n,i)=>shown[i]?Math.min(n,width):0)
 const side=(i,n)=>shown[i]?clamp(Math.round(n),min[i],width-min.reduce((a,b)=>a+b,0)+min[i]):0
 const tree=side(0,prefs.tree)
 const assistant=Math.min(side(3,prefs.assistant||clamp(width*.221,268,366)),width-tree-min[1]-min[2])
 const middle=width-assistant-tree
 const source=shown[1]?(shown[2]?clamp(Math.round(middle*prefs.share),min[1],middle-min[2]):middle):0
 return [tree,source,middle-source,assistant]
}

export function visibleGroups(width,requested,focus){
  // Collapse the sidebars first. Small windows retain every command in the activity bar.
  const active=requested.slice()
  if(!active[1]&&!active[2])active[1]=true
  const order=[0,3,focus===2?1:2,1,2].filter(i=>i!==focus)
  for(const i of order){
   if(active.reduce((a,b,j)=>a+(b?minimum[j]:0),0)<=width)break
   active[i]=false
  }
  return active
 }

const after=(a,b)=>a.line>b.line||a.line===b.line&&a.character>=b.character
export function objectAt(items,file,p){
 const pos={line:p.line,character:p.column}
 let found=null
 for(const item of items){
  const r=item.origin?.range
  if(item.origin?.file!==file||!r||!after(pos,r.start)||after(pos,r.end))continue
  if(!found||after(r.start,found.origin.range.start)&&after(found.origin.range.end,r.end))found=item
 }
 return found
}
