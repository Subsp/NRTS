"""Bounded, volatile previews. A worker can never submit a review or save a revision."""
from __future__ import annotations
import copy,threading,time
from .vault import demand,project,branch,fresh,guid,packed


class PreviewQueue:
    def __init__(self, desk):
        self.d=desk
        self.lock=threading.RLock()
        self.jobs={}
        self.workers=set()
        self.closed=False

    def _erase(self,j):
        token=(j.get('result') or {}).get('token')
        if not token:return
        with self.d.plock:
            plan=self.d.plans.get(token)
            if plan and plan[4]==j['owner']:self.d.plans.pop(token,None)

    def _remove(self,j,keep=False):
        if self.jobs.get(j['owner']) is j:self.jobs.pop(j['owner'])
        if not keep:self._erase(j)

    def _trim(self):
        now=time.monotonic()
        for j in list(self.jobs.values()):
            if j['state']!='running' and now>=j['until']:self._remove(j)

    def _check(self,a,j,plan=False):
        p,b,r=j['p'],j['b'],j['r']
        self.d.require(a,'read',p)
        with self.d.v.db() as db:
            proj=project(db,p)
            current=fresh(db,p,b,r)
            demand(proj['main']!=b,'请先建立独立方案。')
            if j['kind']=='merge':fresh(db,p,proj['main'],j['target'])
        if not plan:return proj['name'],current['name']
        token=j['result'].get('token')
        if token:
            with self.d.plock:
                view=self.d.plans.get(token)
                demand(view and view[4]==a._digest and view[0]>time.monotonic(),'预演已到期或已使用，请重新核对。')
                fields=view[3]
            self.d.require(a,'submit' if j['kind']=='merge' else 'edit',p,fields['areas'])
            for act in fields.get('permissions',[]):self.d.require(a,act,p,fields['areas'])
        else:
            # Conflict-only reports contain no save capability. prepare_merge
            # already checked the concrete areas and the session is still live.
            demand(j['kind']=='merge' and j['result'].get('conflicts'),'预演结果不完整。')

    @staticmethod
    def _public(j):
        return dict({k:j[k] for k in ('job','p','b','r','project','branch','kind','state')},
                    elapsed=round(j.get('finished',time.monotonic())-j['start'],1),
                    remaining=max(0,int(j['until']-time.monotonic())) if 'until' in j else None)

    def start(self,a,x):
        kind=x.get('kind')
        demand(kind in ('parameters','board','source','merge'),'该操作不支持后台预演。')
        args=x.get('options',{})
        demand(type(args) is dict and len(packed(args).encode())<=8*1024*1024,'后台预演请求过大或格式不对。')
        j=dict(job=guid(),p=x['p'],b=x['b'],r=x['r'],kind=kind,target=x.get('target'),
               owner=a._digest,state='running',start=time.monotonic())
        j['project'],j['branch']=self._check(a,j)
        # Concrete edit/submit permissions are checked in the ordinary Desk
        # operation, including scoped grants. An all-area grant is not needed.
        if kind=='parameters':
            changes=args.get('changes')
            demand(type(changes) is dict and 1<=len(changes)<=150,'请先选择参数。')
            self.d.require(a,'edit',j['p'],sorted(changes))
        elif kind=='source':self.d.require(a,'edit',j['p'],['*'])
        with self.lock:
            self._trim()
            demand(not self.closed and len(self.workers)<4 and len(self.jobs)<32,'预演队列已满，请稍后重试。')
            demand(a._digest not in self.jobs,'本次登录已有后台预演，请先取回或丢弃该结果。')
            self.jobs[a._digest]=j
            t=threading.Thread(target=self._run,args=(a,j,copy.deepcopy(args)),daemon=True,name='nrts-preview')
            self.workers.add(t)
            try:t.start()
            except Exception:
                self._remove(j);self.workers.discard(t);raise
            return self._public(j)

    def _run(self,a,j,args):
        scope=a,j['p'],j['b'],j['r']
        result=None
        try:
            if j['kind']=='merge':
                result=self.d.prepare_merge(*scope,j['target'],args.get('choices'))
            else:
                result=self.d.preview(*scope,j['kind'],args)
            self._check(a,j)
            error=''
        except PermissionError:
            error='会话或工程权限已变化，原预演未写入工程。'
        except ValueError as exc:
            error=str(exc)[:580] or '无法完成预演，请检查输入。'
        except Exception:
            error='本机运算未完成，请检查本版文件和运行组件后重试。'
        with self.lock:
            try:
                j['result']=result
                if self.jobs.get(j['owner']) is not j or error:self._erase(j)
                j.update(state='failed' if error else 'ready',error=error,finished=time.monotonic(),
                         until=time.monotonic()+(240 if error else 1150))
            finally:self.workers.discard(threading.current_thread())

    def read(self,a,job=None,*,op='state'):
        with self.lock:
            self._trim()
            j=self.jobs.get(a._digest)
            if op=='state' and not j:return {}
            demand(j and ((op=='state' and job is None) or j['job']==job),'后台预演已处理、过期或不属于当前登录。')
            if op=='discard':
                self._remove(j)
                return dict(discarded=True,running=j['state']=='running')
            try:
                self._check(a,j,plan=j['state']=='ready')
            except (ValueError,PermissionError):
                self._remove(j)
                if op=='state':return dict(stale=True)
                raise
            if op=='ack':
                demand(j['state']=='ready' and j.get('viewed'),'请先核对本次预演结果。')
                self._remove(j,keep=True)
                return dict(acked=True,token=j['result'].get('token'))
            info=self._public(j)
            if j['state']=='failed':info['error']=j['error']
            if op=='result':
                demand(j['state']=='ready','请在预演完成后查看结果。')
                info['report']=copy.deepcopy(j['result'])
                info['report'].pop('token',None)
                j['viewed']=True
            return info

    def retire(self,owner):
        with self.lock:
            if owner in self.jobs:self._remove(self.jobs[owner])

    def busy(self):
        with self.lock:return bool(self.workers)

    def close(self):
        with self.lock:
            self.closed=True
            for j in list(self.jobs.values()):self._remove(j)
            pending=list(self.workers)
        for t in pending:t.join(2)

