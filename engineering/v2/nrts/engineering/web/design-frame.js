// Trusted host adapter concatenated with the pinned device viewer inside an opaque sandbox.
const channelPending=new Map()
let channelStep=0
function sendStudio(message){
 if(parent===window)return
 parent.postMessage({nrtsDevice:true,...message},location.origin)
}
function api(path,body){
 return new Promise((resolve,reject)=>{
   const id=++channelStep
   channelPending.set(id,{resolve,reject})
   sendStudio({id,path,body,kind:'rpc'})
 })
}
addEventListener('message',e=>{
 if(e.source!==parent||e.origin!==location.origin||e.data?.nrtsDevice!==true)return
 const {id,error,result}=e.data
 const pending=channelPending.get(id)
 if(!pending)return
 channelPending.delete(id)
 if(error)pending.reject(new Error(error))
 else pending.resolve(result)
})
/* main application */
function tellHost(){
 sendStudio({kind:'select',key,revision:x?.revision,title:x?.design?.title,eligible:x?.host?.eligible,diagnostics:x?.host?.diagnosticFailures})
}
addEventListener('hashchange',tellHost)
document.addEventListener('click',event=>{
 const a=event.target.closest('a[download]')
 if(!a)return
 const link=a.getAttribute('href')||''
 const m=link.match(/^cases\/([A-Z][A-Z0-9]{1,5})(?:\.zip|\/([^/]+))$/)
 if(!m)return
 event.preventDefault()
 sendStudio({kind:'file',key:m[1],name:m[2]?decodeURIComponent(m[2]):''})
},true)
tellHost()

