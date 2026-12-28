import {S,E,api,badge,button,row,roleName,hint,openDialog,can,current} from './ui.js'
import {ok} from './forms.js'

export async function inspect(){
 const r=await api('readiness',S.doc?current():{})
 const levels={ready:['已核对','ok'],check:['待核实','gold'],unavailable:['未就绪','bad'],locked:['未授权','']}
 const badges=r.parts.reduce((a,x)=>{a[x.status]=(a[x.status]||0)+1;return a},{})
 const permissions={edit:'编辑',attach:'原件换版',submit:'送审',review:'独立审查',export:'导出'}
 const title='本机检查 · '+S.session.version
 openDialog(title,`<div class="stack">
 <div class="line"><div><b>${E(S.session.workspace||'本机库')}</b>　${E(roleName[S.me.role])}　·　${E(S.me.user)}</div>
 <div class="actions">${Object.entries(badges).map(([k,n])=>badge(n+' '+levels[k][0],levels[k][1])).join('')}</div></div>
 <div class="line"><div class="actions">${badge('建工程 · '+(r.create?'允许':'无权限'),r.create?'blue':'')}
 ${Object.entries(r.permissions).map(([k,v])=>badge(permissions[k]+' · '+(v?'全域':can(k)?'限区':'无权限'),v?'blue':'')).join('')}</div></div>
 <p class="caption">${S.doc?'权限依据本工程和当前账号。各步仍检查选定范围、最新版本和是否涉及自审。':'打开工程后可在右上角账号菜单检查本工程的权限范围。'} 未请求外部模型，未重启服务。</p>
 <div class="table-wrap"><table class="narrow readiness-table"><thead><tr><th>项目</th><th>状态</th><th>检查范围</th></tr></thead>
 <tbody>${r.parts.map(z=>`<tr data-component="${z.key}"><td><b>${E(z.name)}</b></td><td>${badge(...levels[z.status])}</td><td class="break">${E(z.detail)}</td></tr>`).join('')}</tbody></table></div>
 ${hint('服务只供本机可信环境使用。本机版和工程原件分开保存。关闭浏览器不会停止服务，管理员可从账号菜单关闭。')}
 <details class="fold"><summary>关于此版本</summary><div class="pad">
 ${row('工程工作台',"NRTS（NeRd's Terminal System，工程工作台）") }${row('系统模型','SysML v2（Systems Modeling Language Version 2，系统建模语言第二版）')}
 ${row('本机服务端口',E(location.port))}</div></details></div>`,button('about','重新检查','refresh')+ok(),'large')
}

