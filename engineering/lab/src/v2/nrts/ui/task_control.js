// Only these two fixed, non-authorizing operations may cross a response.
// Never replay a typed question, a confirmation, or mutable textarea contents.
const stop=/^(?:请|麻烦|帮我|现在|马上|立即|先|我要|赶快)*(取消|停下|叫停|停掉|终止|停止|放弃|算了|别查了|暂停|等一下|等等)(?:这次|当前|这个|本次|刚才的|正在进行的)?(?:扫描|资料扫描|目录扫描|扫描任务|调查任务|任务|操作|调查|导入|预览|核对|建模|工作|请求)?(?:一下|吧|了)?[。！!]?$/u;
export const retained="这条消息还没有发送。请先看本次结果，再决定是否发送。";
export function control(value){
 const m=stop.exec(value.trim().replace(/[ \t　]+/g,""));
 return !m?null:/^(暂停|等一下|等等)$/.test(m[1])?"暂停":"取消"
}
export class TaskControl{
 request(value,visible){
  const action=control(value);
  if(!action||!visible)return false;
  // A later request cannot turn an outstanding cancellation into a pause.
  if(this.action!=="取消"){
   this.action=action;
   this.scope=[visible.project,visible.revision]
  }
  return true
 }
 release(data){
  const action=this.action,scope=this.scope;
  this.clear();
  if(!action||!data||data.project!==scope[0]||data.revision!==scope[1])return null;
  if(data.busy)return action;
  if(action==="取消"&&data.pending)return "取消预览";
  return null
 }
 clear(){this.action=null;this.scope=null}
}
