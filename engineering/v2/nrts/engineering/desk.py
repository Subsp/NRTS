"""The only write path used by the NRTS engineering desk and its integration layer."""
from __future__ import annotations
import base64,copy,difflib,io,json,os,re,secrets,sqlite3,threading,time,zipfile
from pathlib import Path
from .access import Access
from .evidence import field_evidence
from .vault import (Vault,ancestry,audit,branch,common,decode,demand,digest,fingerprint,fresh,guid,is_model,
                    manifest,models,one,packed,project,revision,rows,safe_name,safe_set,schedule,stamp,title)
from .engine import Engine
from .upstream import annotate
from .board import compare_board,inspect_board,preview_board
from .model import (assessment,board_pair,board_summary,checked,delta,impact,overlay,param_map,policies,project_type)
from .replica import Replicator
from .runtime import LocalStack,RepoError,verify_runtime
from .drawing import Panel

def viewrow(r):
    return {k:v for k,v in r.items() if k not in ('idx','files','meta')}
def safe_note(s,maxlen=180):
    return title(s,maxlen)
def assert_project_name(db,name):
    demand(not one(db,'SELECT id FROM projects WHERE name=?',name),'工程名已存在，请起一个不同的名称。')
def signature(obj):
    return fingerprint(obj)
def verify_age(a,b):demand(a==b,'版本发生变化。请刷新列表并重新预览。')
def area_list(report,op,changes,opts):
    if op=='parameters' and 'register' not in report.get('summary',{}):return sorted(changes)
    if op=='board':
        return sorted({'D00_Review::'+x['board_name'] for x in report['changes']})
    return ['*']
def contributing(db,pid,src,base):
    history=ancestry(db,pid,src)-ancestry(db,pid,base)
    return [r for r in rows(db,'SELECT id,actor,meta,action FROM revisions WHERE project=?',pid) if r['id'] in history]
def combined_areas(changes):
    areas=set()
    for record in changes:areas.update(json.loads(record['meta']).get('areas',['*']))
    return ['*'] if '*' in areas or not areas else sorted(areas)
def files_for_manifest(vault,names):
    raw={safe_name(name):vault.get(item['sha']) for name,item in names.items()}
    demand(manifest(raw)==names,'待审文件清单已变化。')
    return raw
def board_compare(old,new):
    pair=board_pair(old)
    if pair and board_pair(new)==pair:
        a,m=pair
        if old[a]!=new[a] or old[m]!=new[m]:return compare_board(old[a],old[m],new[a],new[m])
    return None

class Desk:
    def __init__(self,root:Path,tools:Path,*,flexo=True,oidc=None,validate_runtime=True):
        self.root=Path(root).resolve()
        self.root.mkdir(parents=True,exist_ok=True)
        self.tools=Path(tools).resolve()
        if validate_runtime:verify_runtime(self.tools)
        self.v=Vault(self.root/'versions')
        self.access=Access(self.root/'identity',oidc=oidc)
        self.oidc=bool(oidc)
        self.engine=Engine(self.tools/'sysml.exe',self.root/'temp')
        self.panel=Panel(self)
        self.plans={}
        self.plock=threading.Lock()
        self.write=threading.RLock()
        self.stack=LocalStack(self.tools,self.root/'repository') if flexo else None
        # The sync lane never shares mutable engine state with an input preview.
        self.sync=Replicator(self.v,Engine(self.tools/'sysml.exe',self.root/'graph-temp'),self.stack)
        self.boot_thread=None
        if self.stack:
            self.boot_thread=threading.Thread(target=self.stack.boot,daemon=True,name='FlexoBoot')
            self.boot_thread.start()
            self.sync.start()
    def close(self):
        self.sync.close()
        if self.boot_thread:self.boot_thread.join(4)
    def require(self,actor,action,pid='',areas=None):
        if not self.access.allowed(actor,action,pid,areas):
            raise PermissionError('当前账号没有这项工程或区域权限。请检查角色、授权范围和会话。')
    def _plan(self,a,mode,fields,render):
        with self.plock:
            now=time.monotonic()
            self.plans={k:v for k,v in self.plans.items() if v[0]>now}
            # Plans retain content hashes, never unbounded in-memory copies.
            items=[k for k,v in self.plans.items() if v[1]==a['user']]
            for k in items[:-7]:self.plans.pop(k,None)
            if len(self.plans)>126:self.plans.pop(next(iter(self.plans)))
            token=secrets.token_urlsafe(28)
            # Neither an API caller mutating its returned report, nor a later
            # login to the same account, may change or confirm this preview.
            self.plans[token]=(now+1200,a['user'],mode,copy.deepcopy(fields),a._digest)
        return dict(render,token=token,mode=mode,ttl=1200)
    def _take(self,a,mode,token):
        with self.plock:
            r=self.plans.get(token)
            demand(r and r[0]>time.monotonic() and r[1]==a['user'] and r[2]==mode
                   and r[4]==getattr(a,'_digest',None),'预览已使用、失效或登录会话已变更。请重新预览。')
            del self.plans[token]
            return r[3]
    def _materialize(self,files):
        for value in files.values():self.v.put(value)
        return manifest(files)
    def _published(self,pid,bid,rid):
        self.v.repair(pid)
        self.sync.wake.set()
        return dict(project=pid,branch=bid,revision=rid,warning=self.v.ref_error)
    def inspect_input(self,a,files):
        self.require(a,'create')
        index=checked(self.engine,files)
        return dict(engine=index['engine'],parameters=index['parameters'],packages=index['packages'],objects=len(index['objects']),
                    links=len(index['links']),valid=index['valid'],diagnostics=index['diagnostics'][:12],files=manifest(files),
                    board=board_summary(files))
    def create(self,a,name,raw,*,shared=True,rules=None):
        self.require(a,'create')
        demand(type(shared) is bool,'请选择仓库位置。')
        name=title(name)
        with self.v.db() as db:assert_project_name(db,name)
        idx=checked(self.engine,raw);constraints=policies(rules or [],idx)
        bd=board_summary(raw)
        summary=assessment(raw,idx,constraints,board=bd)
        from .gates import extend_assessment
        extend_assessment(summary,raw,idx)
        pid,bid=guid(),guid();now=stamp()
        who=a['user']
        with self.write,self.v.db(True) as db:
            self.require(a,'create')
            assert_project_name(db,name)
            db.execute('INSERT INTO projects VALUES(?,?,?,?,?,?,?)',(pid,name,who,bid,now,packed(constraints),int(shared)))
            db.execute('INSERT INTO branches VALUES(?,?,?,?,?,?,?,?)',(bid,pid,'主线','','',who,now,'open'))
            if shared:schedule(db,pid,'project',pid)
            r=self.v.append(db,project(db,pid),branch(db,pid,bid),raw,idx,summary,{},'import','导入原始工程',who,
                dict(origin='user_files',areas=['*'],profile=project_type(raw),verification='initial'))
        return self._published(pid,bid,r['id'])
    def fork(self,a,pid,rid,name):
        self.require(a,'branch',pid)
        name=title(name,50);bid=guid()
        with self.write,self.v.db(True) as db:
            self.require(a,'branch',pid)
            proj=project(db,pid);revision(db,pid,rid)
            if one(db,'SELECT id FROM branches WHERE project=? AND name=?',pid,name):raise ValueError('该方案名已存在。')
            db.execute('INSERT INTO branches VALUES(?,?,?,?,?,?,?,?)',(bid,pid,name,rid,rid,a['user'],stamp(),'open'))
            audit(db,pid,a['user'],'fork',dict(name=name),bid=bid,rid=rid)
            if proj['shared']:schedule(db,pid,'branch',bid)
        return self._published(pid,bid,rid)
    def tag(self,a,pid,rid,name):
        self.require(a,'tag',pid)
        name=title(name,60)
        with self.write,self.v.db(True) as db:
            self.require(a,'tag',pid)
            proj=project(db,pid);r=revision(db,pid,rid)
            main=branch(db,pid,proj['main'])
            demand(r['branch']==proj['main'] and rid in ancestry(db,pid,main['head']),'只能为主线已入库版本建立基线标签。')
            demand(r['summary']['checkable'],'该版本仍有未通过的检查，暂不能打标签。')
            demand(not one(db,'SELECT id FROM tags WHERE project=? AND name=?',pid,name),'同名标签已存在，原标签未移动。')
            key=guid()
            db.execute('INSERT INTO tags VALUES(?,?,?,?,?,?)',(key,pid,name,rid,a['user'],stamp()))
            if proj['shared']:schedule(db,pid,'tag',key)
            audit(db,pid,a['user'],'tag',dict(name=name),bid=main['id'],rid=rid)
        return self._published(pid,main['id'],rid)
    def share(self,a,pid):
        self.require(a,'manage')
        with self.write,self.v.db(True) as db:
            self.require(a,'manage')
            p=project(db,pid);demand(not p['shared'],'该工程已在共享队列中。')
            db.execute('UPDATE projects SET shared=1 WHERE id=?',(pid,))
            schedule(db,pid,'project',pid);sent={p['main']}
            for r in rows(db,'SELECT id,branch FROM revisions WHERE project=? ORDER BY number',pid):
                if r['branch'] not in sent:
                    schedule(db,pid,'branch',r['branch']);sent.add(r['branch'])
                schedule(db,pid,'revision',r['id'])
            for b in rows(db,'SELECT id FROM branches WHERE project=?',pid):
                if b['id'] not in sent:schedule(db,pid,'branch',b['id'])
            for t in rows(db,'SELECT id FROM tags WHERE project=?',pid):schedule(db,pid,'tag',t['id'])
            audit(db,pid,a['user'],'share',{'source':'local'})
        self.sync.wake.set()
        return {'ok':True}
    def _candidate(self,p,old,files,*,bd=None,extra=None,verification_engine=None,origin=None,source=None,composition=None):
        oldraw=self.v.raw(old)
        if files==oldraw:raise ValueError('没有产生内容变化。')
        engine=verification_engine or self.engine
        before=self.v.index(old)
        idx=checked(engine,files)
        candidate=models(files);target=models(oldraw)
        native={}
        if origin is not None:
            base=target if origin['id']==old['id'] else self.v.raw(origin,True)
            incoming=self.v.raw(source,True)
            native['original']=(composition['original'] if composition else
                                engine.sync_diff(incoming,target,base))
            # Reuse a comparison only within this exact composition. The
            # independent reviewer always replays against a fresh engine.
            native['combined']=(native['original'] if candidate==incoming else
                                engine.sync_diff(candidate,target,base))
            native['baseNumber']=origin['number']
            native['sourceNumber']=source['number']
            native['targetNumber']=old['number']
        native['final']=(native['combined'] if origin is not None and base==target else
                         engine.sync_diff(candidate,target))
        demand(not native['final']['conflict'],'OpenSysML 拒绝相对目标版本的提交。')
        native['gitFiles']=(composition or {}).get('gitFiles',[])
        if (composition or {}).get('wireFiles'):
            native['wireFiles']=composition['wireFiles']
        # A signed field choice already resolves an exact numerical collision.
        # Other residual native disagreements (including shifted source spans)
        # need a separate explicit acknowledgement of this specific preview.
        explicit={x['key'] for x in (extra or []) if x['kind']=='parameter' and x['choice']=='incoming'}
        unresolved=native.get('combined',{}).get('conflict',0)
        if bd is None:bd=board_compare(oldraw,files)
        delta_view=delta(before,idx,oldraw,files,details=True)
        only_chosen=False
        if unresolved and explicit and not native['gitFiles'] and all(x['kind']=='parameter' for x in extra):
            # A choice covers only the exact bytes obtained by replaying those
            # literal edits. Even a comment in another file needs a separate check.
            values={x['key']:x['incoming'] for x in extra if x['choice']=='incoming'}
            expected={x['key']:x['current'] for x in extra if x['choice']=='incoming'}
            try:
                edited=engine.edit(models(oldraw),values,expected)
                if 'register-index.json' in oldraw:
                    from .register_import import replay_values
                    replay=replay_values(oldraw,values,edited)
                else:replay={**oldraw,**edited}
                only_chosen=replay==files
            except ValueError:
                pass
        native['confirmConflicts']=bool(unresolved and not only_chosen)
        native['confirmDeletes']=bool(native['final']['delete'])
        impact_view=impact(engine,idx,delta_view,before=before)
        summary=assessment(files,idx,p['constraints'],board=board_summary(files),comparison=bd)
        from .gates import extend_assessment
        extend_assessment(summary,files,idx,desk=self,pid=p['id'],previous=old,previous_raw=oldraw)
        if old['summary']['board'] and not summary['board']:raise ValueError('不允许拆分原件和已绑定的板级模型。')
        report=dict(delta=delta_view,impact=impact_view,summary=summary,board=bd,upstream=native,
                    changes=[x['key'] for x in delta_view['parameters']],resolutions=(extra or []))
        return idx,report
    def _consent(self,engine,report,files,old,confirmation):
        upstream=report.get('upstream')
        demand(upstream,'旧预览没有 OpenSysML 依据，请重新预览。')
        if upstream['confirmConflicts'] or upstream['confirmDeletes']:
            demand(confirmation==signature(upstream),'需要核对当前 OpenSysML 冲突或删除清单并明确确认。')
        if upstream['confirmDeletes']:
            confirmed=engine.sync_diff(models(files),self.v.raw(old,True),confirmed=True)
            demand(not confirmed['refused'] and confirmed['keySeal']==upstream['final']['keySeal'],'OpenSysML 删除复核不一致。')
        return upstream['confirmDeletes']
    def preview(self,a,pid,bid,head,op,options,*,simulate=False):
        self.require(a,'read',pid)
        demand(type(options)==dict,'缺少变更内容。')
        demand(not simulate or op=='parameters','助手仅可预演数值修改。')
        with self.v.db() as db:
            p=project(db,pid);fresh(db,pid,bid,head)
            demand(bid!=p['main'],'主线只接收复核后的合稿，请先建立独立方案。')
            old=revision(db,pid,head)
        raw=self.v.raw(old);after=dict(raw);bd=None;permissions=[];extra={};provenance={}
        if op=='parameters':
            changes=options.get('changes')
            demand(isinstance(changes,dict) and 1<=len(changes)<=150,'一次请选择 1 至 150 个参数。')
            areas=sorted(changes)
            self.require(a,'edit',pid,areas)
            source=param_map(self.v.index(old))
            demand(all(k in source and source[k]['editable'] for k in areas),'存在不可编辑或位置不明的属性。')
            if 'register-index.json' in raw:
                from .registers import change,parameter_source
                areas=['*']
                self.require(a,'edit',pid,areas)
                self.require(a,'attach',pid,areas)
                permissions.append('attach')
                after,extra['register']=change(raw,parameter_source(raw,changes))
            else:
                after.update(self.engine.edit(models(raw),changes,{k:source[k]['value'] for k in changes}))
        elif op=='diagram':
            demand(not simulate,'图形编辑由工程师确认。')
            changed,areas,info=self.panel.change(a,pid,head,raw,options)
            after.update(changed)
            extra['diagram']=info
        elif op=='identity':
            areas=['*'];self.require(a,'edit',pid,areas)
            name=options.get('name')
            demand(name in raw and is_model(name),'请选择工程中的模型文件。')
            demand(not board_pair(raw) or name!=board_pair(raw)[1],'请保持板级模型和原件配对。')
            after[name],extra['identity']=annotate(self.engine,models(raw),name,pid)
        elif op=='source':
            areas=['*'];self.require(a,'edit',pid,areas)
            fname=options.get('name');text=options.get('text')
            demand(fname in raw and is_model(fname) and isinstance(text,str),'请选择可编辑的模型源文件。')
            demand(not board_pair(raw) or fname!=board_pair(raw)[1],'已绑定的板级模型须通过原件联动操作。')
            demand(options.get('sha')==digest(raw[fname]),'文件已经换版，请重新载入原文。')
            b=raw[fname];code='utf-8-sig' if b.startswith(b'\xef\xbb\xbf') else 'utf-8'
            sep='\r\n' if b'\r\n' in b else '\n'
            after[fname]=text.replace('\r\n','\n').replace('\r','\n').replace('\n',sep).encode(code)
        elif op=='attach':
            areas=['*'];self.require(a,'attach',pid,areas);permissions.append('attach')
            new=options.get('files');safe_set(new,False)
            demand(all(not is_model(n) for n in new),'请使用模型原文入口修改系统模型。')
            from .registers import INDEX,SUPPLEMENT
            demand(all(n.casefold()!=INDEX and not (INDEX in raw and
                       (n.lower().endswith('.csv') or n.casefold().startswith(SUPPLEMENT.casefold()))) for n in new),
                   '工程登记表和来源行清单须通过「工程表格」核对及换版，不能用普通附件替换。')
            if board_pair(raw):demand(all(not n.lower().endswith('.epro2') for n in new),'请通过板级变更入口更新已绑定的原件。')
            after.update(new)
        elif op=='register':
            from .registers import change
            areas=['*']
            self.require(a,'edit',pid,areas)
            self.require(a,'attach',pid,areas)
            permissions.append('attach')
            after,extra['register']=change(raw,options)
        elif op=='lab':
            demand(not simulate,'电路试改请由工程师发起。')
            areas=['*']
            self.require(a,'edit',pid,areas)
            self.require(a,'attach',pid,areas)
            permissions.append('attach')
            from .bench import prepare_revision
            after,extra['bench']=prepare_revision(self,a,pid,bid,head,raw,options)
        elif op=='board':
            pair=board_pair(raw);demand(pair,'请先导入相匹配的 D00 模型和电路原件。')
            archive,name=pair
            action=options.get('operation')
            demand(type(action) is dict,'请选择待修改的端点。')
            info=old['summary']['board']
            from .board import operation_areas
            areas=operation_areas(info,action)
            demand(areas,'没有定位到所选版图。')
            self.require(a,'edit',pid,areas);self.require(a,'attach',pid,areas);permissions.append('attach')
            after[archive],after[name],bd=preview_board(raw[archive],raw[name],action)
            extra['operation']=action
        elif op=='combine':
            # This target is always a draft. The source remains open and unchanged.
            areas=['*'];self.require(a,'edit',pid,areas)
            source=options.get('source');source_branch=options.get('branch')
            demand(source_branch not in (bid,p['main']),'请选择另一个独立方案。')
            with self.v.db() as db:
                sb=fresh(db,pid,source_branch,source);db_name=branch(db,pid,bid)['name']
                demand(source!=sb['fork'],'所选方案尚未修改。')
                extra_rev=revision(db,pid,source)
                base=common(db,pid,head,source)
                demand(base!=source,'当前方案已经包含该版本。')
                origin=revision(db,pid,base)
                editors=sorted({r['actor'] for r in contributing(db,pid,source,base)})
            context=dict(base=origin['number'],source=extra_rev['number'],target=old['number'],branch=sb['name'],
                         editors=editors,targetName=db_name)
            out=overlay(self.engine,self.v.raw(origin),raw,self.v.raw(extra_rev),self.v.index(origin),self.v.index(old),self.v.index(extra_rev),
                        choices=options.get('choices'))
            if out['conflicts']:return dict(mode='combine',conflicts=out['conflicts'],original=out['original'],**context)
            provenance=dict(origin=origin,source=extra_rev,composition=out)
            after=out['files']
            extra=dict(combined=source,sourceBranch=source_branch,resolutions=out['resolved'],composition=context)
        elif op=='undo':
            target=options.get('target');only=options.get('keys')
            with self.v.db() as db:
                rev=revision(db,pid,target)
                demand(rev['prev'] and target in ancestry(db,pid,head),'无法撤销初始版本或不属于当前历史的修改。')
                prev=revision(db,pid,rev['prev'])
            if only is not None:demand(type(only)==list and all(isinstance(k,str) for k in only),'需要明确选择撤销目标。')
            areas=sorted(set(only)) if only else rev['meta'].get('areas',['*'])
            if 'register-index.json' in raw:
                areas=['*']
                self.require(a,'edit',pid,areas)
                self.require(a,'attach',pid,areas)
            self.require(a,'undo',pid,areas);permissions.append('undo')
            back=overlay(self.engine,self.v.raw(rev),raw,self.v.raw(prev),self.v.index(rev),self.v.index(old),self.v.index(prev),only=only)
            if back['conflicts']:return dict(mode='undo',conflicts=back['conflicts'],blocked=True,original=back['original'])
            provenance=dict(origin=rev,source=prev,composition=back)
            after=back['files'];extra.update(target=target,keys=only)
        else:raise ValueError('未知变更类型。')
        self.require(a,'edit',pid,areas)
        if op in ('combine','undo') and any(not is_model(k) and raw.get(k)!=after.get(k) for k in set(raw)|set(after)):
            self.require(a,'attach',pid,areas)
            permissions.append('attach')
        idx,report=self._candidate(p,old,after,bd=bd,extra=extra.get('resolutions'),**provenance)
        if 'register' in extra:report['register']=extra['register']
        if op=='lab':report['bench']=extra['bench']
        if op=='identity':
            report['identity']=extra['identity']
            demand(not report['changes'],'补充标识改变了工程参数，已停止。')
        if op=='parameters':
            demand(set(report['changes'])==set(changes),'待提交的参数集合不同，请移除未变化项。')
        if op=='undo' and options.get('keys'):
            demand(set(report['changes'])<=set(options['keys']),'撤销范围超出已选字段，请重新选择。')
        if simulate:
            demand(op=='parameters','助手仅可预演数值修改。')
            report.pop('upstream',None)
            return dict(report,operation=op,mode='simulation')
        draft=dict(pid=pid,bid=bid,head=head,areas=areas,raw=self._materialize(after),op=op,extra=extra,permissions=permissions,report=report)
        return self._plan(a,'edit',draft,dict(report,operation=op,composition=extra.get('composition'),confirmSeal=signature(report['upstream'])))
    def save(self,a,token,note,confirmation=None,*,scope=None):
        comment=safe_note(note)
        entry=self._take(a,'edit',token)
        pid,bid,head=(entry[k] for k in ('pid','bid','head'))
        demand(scope is None or scope==(pid,bid,head),'预览对应的工程、方案或版本与当前界面不同。请重新预览。')
        self.require(a,'edit',pid,entry['areas'])
        if entry['op']=='lab':
            from .bench import _permit,_bound_at_save
            _permit(self,a,pid,True)
        files=files_for_manifest(self.v,entry['raw'])
        if entry['op']=='lab':_bound_at_save(self,a,pid,bid,head,entry,files)
        idx=checked(self.engine,files)
        report=entry['report']
        with self.v.db() as db:old=revision(db,pid,head)
        delete_ok=self._consent(self.engine,report,files,old,confirmation)
        with self.write,self.v.db(True) as db:
            self.require(a,'edit',pid,entry['areas'])
            if entry['op']=='lab':_permit(self,a,pid,True)
            for action in entry['permissions']:self.require(a,action,pid,entry['areas'])
            p=project(db,pid);b=fresh(db,pid,bid,head)
            demand(bid!=p['main'],'主线不可直接修改。')
            demand(idx['digest']==report['summary']['modelDigest'],'预览与即将提交的模型不同。')
            meta=dict(areas=entry['areas'],impact=report['impact'],board=report['board'],verification='stale',**entry['extra'])
            meta.update(upstream=report['upstream'],deleteConfirmed=delete_ok,confirmed=signature(report['upstream']) if confirmation else '')
            other=meta.get('combined','')
            if other:fresh(db,pid,meta['sourceBranch'],other)
            r=self.v.append(db,p,b,files,idx,report['summary'],report['delta'],entry['op'],comment,a['user'],meta,other=other)
            db.execute("UPDATE reviews SET state='stale',resolved=? WHERE project=? AND branch=? AND state='pending'",(stamp(),pid,bid))
        return self._published(pid,bid,r['id'])

    def compare(self,a,pid,base,rid):
        self.require(a,'read',pid)
        with self.v.db() as db:
            x=revision(db,pid,base)
            y=revision(db,pid,rid)
        old=self.v.raw(x);new=self.v.raw(y)
        ix=self.v.index(x);iy=self.v.index(y)
        change=delta(ix,iy,old,new,details=True)
        try:bd=board_compare(old,new)
        except ValueError as e:bd=dict(notice=str(e),changes=[])
        upstream=dict(final=self.engine.sync_diff(models(new),models(old)))
        return dict(base=x['number'],target=y['number'],delta=change,board=bd,impact=impact(self.engine,iy,change,before=ix),upstream=upstream,
                    checksBefore=x['summary'],summary=y['summary'])
    def prepare_merge(self,a,pid,bid,head,target,choices=None):
        self.require(a,'read',pid)
        with self.v.db() as db:
            p=project(db,pid);main=p['main']
            demand(bid!=main,'请选择独立方案。')
            b=fresh(db,pid,bid,head);fresh(db,pid,main,target)
            demand(not one(db,"SELECT id FROM reviews WHERE project=? AND branch=? AND state='pending'",pid,bid),'这个方案已经提交审查。')
            base=common(db,pid,head,target)
            demand(head!=base,'该方案相对主线没有新修改。')
            src=revision(db,pid,head);dest=revision(db,pid,target);orig=revision(db,pid,base)
            touched=contributing(db,pid,head,base)
            areas=combined_areas(touched)
            editors=sorted({r['actor'] for r in touched})
        self.require(a,'submit',pid,areas)
        candidate=overlay(self.engine,self.v.raw(orig),self.v.raw(dest),self.v.raw(src),self.v.index(orig),self.v.index(dest),self.v.index(src),choices=choices)
        commonview=dict(base=orig['number'],source=src['number'],target=dest['number'],editors=editors,branch=b['name'])
        if candidate['conflicts']:return dict(mode='submit',conflicts=candidate['conflicts'],original=candidate['original'],**commonview)
        files=candidate['files']
        candidate_index,report=self._candidate(p,dest,files,extra=candidate['resolved'],origin=orig,source=src,composition=candidate)
        from .workflows import assess_tasks
        tasks=assess_tasks(self,pid,head,candidate_index)
        plan=dict(pid=pid,bid=bid,src=head,dest=target,base=base,areas=areas,authors=editors,
                  files=self._materialize(files),report=report,context=commonview)
        plan['taskChoices']=tasks
        return self._plan(a,'submit',plan,dict(report,taskChoices=tasks,confirmSeal=signature(report['upstream']),**commonview))
    def submit(self,a,token,note,confirmation=None,*,scope=None,task_id=None):
        note=safe_note(note)
        plan=self._take(a,'submit',token)
        pid,bid=plan['pid'],plan['bid']
        demand(scope is None or scope==(pid,bid,plan['src']),'合稿预览与当前工程、方案或版本不一致。请重新预览。')
        self.require(a,'submit',pid,plan['areas'])
        with self.v.db() as db:dest=revision(db,pid,plan['dest'])
        plan['deleteConfirmed']=self._consent(self.engine,plan['report'],files_for_manifest(self.v,plan['files']),dest,confirmation)
        plan['confirmed']=signature(plan['report']['upstream']) if confirmation==signature(plan['report']['upstream']) else ''
        demand(plan['report']['summary']['checkable'],'还有未通过的检查。可以保存为方案，暂时不能申请合入主线。')
        with self.write,self.v.db(True) as db:
            self.require(a,'submit',pid,plan['areas'])
            p=project(db,pid);fresh(db,pid,bid,plan['src']);fresh(db,pid,p['main'],plan['dest'])
            demand(not one(db,"SELECT id FROM reviews WHERE project=? AND branch=? AND state='pending'",pid,bid),'该分支已有审查请求。')
            from .workflows import confirm_task
            confirm_task(db,pid,plan,task_id)
            key=guid()
            db.execute("""INSERT INTO reviews(id,project,branch,src,dest,base,author,title,stamp,plan,signature,state)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (key,pid,bid,plan['src'],plan['dest'],plan['base'],a['user'],note,stamp(),packed(plan),signature(plan),'pending'))
            audit(db,pid,a['user'],'submit',dict(review=key,note=note,seal=signature(plan)),bid=bid,rid=plan['src'])
        return dict(project=pid,branch=bid,revision=plan['src'],review=key)
    def _review(self,db,a,pid,key,guard=True):
        self.require(a,'read',pid)
        r=decode(one(db,'SELECT * FROM reviews WHERE id=? AND project=?',key,pid),'plan')
        demand(r and signature(r['plan'])==r['signature'],'审查内容不存在或摘要失配。')
        plan=r['plan']
        if guard:
            self.require(a,'review',pid,plan['areas'])
            if a['user']==r['author'] or a['user'] in plan['authors']:
                raise PermissionError('提交人和本次修改的参与人不能审查自己的方案。请使用独立审查账号。')
            demand(r['state']=='pending','该请求已处理或版本已过期。')
            fresh(db,pid,r['branch'],r['src']);fresh(db,pid,project(db,pid)['main'],r['dest'])
        return r
    def review(self,a,pid,key):
        with self.v.db() as db:
            r=self._review(db,a,pid,key,False)
            r['canReview']=(r['state']=='pending' and a['user']!=r['author'] and a['user'] not in r['plan']['authors']
                 and self.access.allowed(a,'review',pid,r['plan']['areas']))
            r['canWithdraw']=r['state']=='pending' and r['author']==a['user']
            return r
    def recheck(self,a,pid,key):
        with self.v.db() as db:
            r=self._review(db,a,pid,key);p=project(db,pid);dest=revision(db,pid,r['dest'])
            origin=revision(db,pid,r['base']);src=revision(db,pid,r['src'])
        plan=r['plan'];files=files_for_manifest(self.v,plan['files'])
        demand('upstream' in plan['report'],'该申请早于原生差异核验，请撤回后重新提交。')
        # Replay the proposed choices from the three immutable inputs. Rechecking
        # just a candidate blob does not attest which competing edits it retained.
        choices={x['key']:x['choice'] for x in plan['report']['resolutions']}
        engine=Engine(self.tools/'sysml.exe',self.root/'recheck')
        replay=overlay(engine,self.v.raw(origin),self.v.raw(dest),self.v.raw(src),
                       self.v.index(origin),self.v.index(dest),self.v.index(src),choices=choices)
        demand(not replay['conflicts'] and replay['files']==files,'三方重新合成的文件与送审件不一致。请重新提交。')
        index,report=self._candidate(p,dest,files,extra=replay['resolved'],verification_engine=engine,origin=origin,source=src,composition=replay)
        self._consent(engine,report,files,dest,plan.get('confirmed'))
        demand(report['summary']['checkable'],'复验未通过。')
        demand(signature(report)==signature(plan['report']),'复验结果与提交时不同。请退回并重新提交。')
        with self.write,self.v.db(True) as db:
            self._review(db,a,pid,key)
            audit(db,pid,a['user'],'recheck',dict(review=key,seal=r['signature'],engine=index['engine'],modelDigest=index['digest']),
                  bid=r['branch'],rid=r['src'])
        payload=dict(pid=pid,key=key,signature=r['signature'],checked=stamp())
        if plan.get('task'):
            from .model import evaluate
            task=plan['task']
            with self.v.db() as db:
                original=one(db,"SELECT detail FROM events WHERE project=? AND action='worklog' AND rev=? AND actor=? AND json_extract(detail,'$.id')=? AND json_extract(detail,'$.action')='open'",pid,task['revision'],task['owner'],task['id'])
            demand(original,'原始任务已不可读。')
            original=json.loads(original['detail'])
            demand(evaluate(original.get('targets',[]),index)==task['targets'] and all(o['status']=='holds' for o in task['targets']),'关联数值目标复算不一致。')
        return self._plan(a,'approve',payload,dict(report,**plan['context'],task=plan.get('task'),checked=payload['checked'],seal=r['signature']))
    def decide(self,a,pid,key,transition,note,token=None):
        note=safe_note(note)
        demand(transition in ('reject','withdraw','approve'),'无效审查操作。')
        if transition=='approve':
            cached=self._take(a,'approve',token)
            demand(cached['pid']==pid and cached['key']==key,'确认令牌与该审批不匹配。')
            with self.v.db() as db:
                initial=self._review(db,a,pid,key)
            files=files_for_manifest(self.v,initial['plan']['files'])
            idx=checked(self.engine,files)
        with self.write,self.v.db(True) as db:
            r=self._review(db,a,pid,key,transition!='withdraw')
            if transition=='withdraw':
                if r['author']!=a['user']:raise PermissionError('只能撤回本人提交的请求。')
                demand(r['state']=='pending','该请求已处理。')
            p=project(db,pid);plan=r['plan'];now=stamp()
            if transition!='approve':
                state='rejected' if transition=='reject' else 'withdrawn'
                db.execute('UPDATE reviews SET state=?,reviewer=?,reason=?,resolved=? WHERE id=?',(state,a['user'],note,now,key))
                audit(db,pid,a['user'],transition,dict(review=key,note=note),bid=r['branch'],rid=r['src'])
                return dict(project=pid,branch=r['branch'],review=key,state=state)
            self.require(a,'merge',pid,plan['areas'])
            demand(cached['signature']==r['signature'] and signature(initial['plan'])==r['signature'],'审查依据已变化。')
            report=plan['report']
            demand(report['summary']['checkable'] and idx['digest']==report['summary']['modelDigest'],'复验失效。')
            b=fresh(db,pid,p['main'],plan['dest'])
            meta=dict(areas=plan['areas'],impact=report['impact'],board=report['board'],review=key,seal=r['signature'],
                      upstream=report['upstream'],deleteConfirmed=plan['deleteConfirmed'],confirmed=plan.get('confirmed'),
                      author=r['author'],editors=plan['authors'],reviewer=a['user'],rechecked=cached['checked'],
                      resolutions=report['resolutions'],verification='reviewed',decision=note)
            result=self.v.append(db,p,b,files,idx,report['summary'],report['delta'],'merge',r['title'],a['user'],meta,other=plan['src'])
            rid=result['id']
            db.execute("UPDATE reviews SET state='approved',result=?,reviewer=?,reason=?,resolved=? WHERE id=?",(rid,a['user'],note,now,key))
            db.execute("UPDATE branches SET state='merged' WHERE id=?",(r['branch'],))
            db.execute("UPDATE reviews SET state='stale',resolved=? WHERE project=? AND state='pending' AND dest<>?",(now,pid,rid))
            for x in report['delta']['parameters']:
                db.execute('INSERT INTO evidence VALUES (?,?,?,?,?,?,?)',(pid,rid,plan['src'],x['key'],a['user'],note,now))
            audit(db,pid,a['user'],'approve',dict(review=key,note=note,source=plan['src'],previous=b['head'],seal=r['signature']),bid=b['id'],rid=rid)
        return self._published(pid,b['id'],rid)

    def list_projects(self,a):
        with self.v.db() as db:
            result=[]
            for p in rows(db,'SELECT id,name,main,owner,created,shared FROM projects ORDER BY created DESC'):
                pid=p['id']
                if not self.access.allowed(a,'read',pid):continue
                b=branch(db,pid,p['main']);r=revision(db,pid,b['head'])
                p.update(latest=r['number'],id=pid,revision=r['id'],summary=r['summary'],
                         branches=db.execute("SELECT COUNT(*) FROM branches WHERE project=? AND state='open'",(pid,)).fetchone()[0],
                         pending=db.execute("SELECT COUNT(*) FROM reviews WHERE project=? AND state='pending'",(pid,)).fetchone()[0])
                result.append(p)
        return result
    def _jobs(self,db,pid):
        return [decode(r,'receipt') for r in rows(db,'SELECT * FROM jobs WHERE project=? ORDER BY seq DESC',pid)]
    def _generation(self,db,pid):
        return db.execute("""SELECT MAX(seq) FROM events WHERE project=? AND action IN
          ('import','fork','tag','submit','approve','reject','withdraw','share','merge','parameters','board','source','identity','combine','undo','attach','lab','diagram','worklog')""",(pid,)).fetchone()[0]
    def info(self,a,pid,bid=None,rid=None):
        self.require(a,'read',pid)
        with self.v.db() as db:
            db.execute('BEGIN')
            p=project(db,pid);bid=bid or p['main']
            b=branch(db,pid,bid);rid=rid or b['head'];r=revision(db,pid,rid)
            branches=rows(db,'SELECT * FROM branches WHERE project=? ORDER BY created',pid)
            history=rows(db,'SELECT id,branch,number,prev,other,action,comment,actor,stamp,git FROM revisions WHERE project=? ORDER BY number DESC',pid)
            tags=rows(db,'SELECT * FROM tags WHERE project=? ORDER BY stamp DESC',pid)
            reviews=rows(db,"SELECT id,branch,src,dest,base,author,title,stamp,signature,state,reviewer,reason,resolved,result,json_extract(plan,'$.task.id') AS taskId FROM reviews WHERE project=? ORDER BY stamp DESC",pid)
            evidence=rows(db,'SELECT * FROM evidence WHERE project=? AND rev=?',pid,rid)
            jobs=self._jobs(db,pid)
            generation=self._generation(db,pid)
        index=self.v.index(r)
        visible={k:v for k,v in index.items() if k not in ('diagnostic_records',)}
        allowed=[mode for mode in ('read','export','tag','branch','manage','create','edit','review','submit','merge','undo','attach')
                 if self.access.allowed(a,mode,pid)]
        return dict(project=p,branches=branches,branch=b,revision=r,history=history,index=visible,
                    tags=tags,reviews=reviews,proofs=evidence,jobs=jobs,generation=generation,allowed=allowed,repo=self.sync.status(),warning=self.v.ref_error)
    def evidence(self,a,pid,rid):
        self.require(a,'read',pid)
        with self.v.db() as db:
            db.execute('BEGIN')
            result=field_evidence(self.v,db,pid,rid)
        self.require(a,'read',pid)
        return result
    def events(self,a,pid):
        self.require(a,'read',pid)
        with self.v.db() as db:events=rows(db,'SELECT * FROM events WHERE project=? ORDER BY seq',pid)
        prev='';valid=True
        for e in events:
            valid&=e['prior']==prev and e['seal']==fingerprint([e[k] for k in ('project','actor','action','branch','rev','stamp','detail','prior')])
            prev=e['seal'];e['detail']=json.loads(e['detail'])
        return dict(intact=valid,events=events[::-1])
    def restart_repository(self,a,pid):
        self.require(a,'manage')
        with self.write:
            self.require(a,'manage')
            demand(self.stack and self.sync.status().get('restartable') and not self.boot_thread.is_alive(),
                   '仓库服务未启用、正在启动或已连接，请保持当前服务。')
            demand(not self.sync.processing,'还有仓库任务在执行，请稍后重试。')
            with self.v.db() as db:project(db,pid)
            self.stack.close()
            self.stack=LocalStack(self.tools,self.root/'repository')
            self.sync.stack=self.stack
            self.boot_thread=threading.Thread(target=self.stack.boot,daemon=True,name='FlexoRestart')
            self.boot_thread.start()
            with self.v.db(True) as db:audit(db,pid,a['user'],'restartRepo',dict(action='restart'))
        return dict(started=True)
    def retry(self,a,pid):
        self.require(a,'manage')
        with self.write,self.v.db(True) as db:
            self.require(a,'manage')
            project(db,pid)
            count=db.execute("UPDATE jobs SET state='queued',message='重试前先对账' WHERE project=? AND state='failed'",(pid,)).rowcount
            audit(db,pid,a['user'],'retry',dict(jobs=count))
        self.sync.wake.set()
        return dict(queued=count)
    def sync_state(self,a,pid):
        self.require(a,'read',pid)
        with self.v.db() as db:
            p=project(db,pid)
            return dict(jobs=self._jobs(db,pid),repo=self.sync.status(),main=branch(db,pid,p['main'])['head'],generation=self._generation(db,pid),
                        newest=db.execute('SELECT MAX(number) FROM revisions WHERE project=?',(pid,)).fetchone()[0],
                        latestEvent=db.execute('SELECT MAX(seq) FROM events WHERE project=?',(pid,)).fetchone()[0])
    def source(self,a,pid,rid,name):
        self.require(a,'read',pid)
        with self.v.db() as db:r=revision(db,pid,rid)
        demand(name in r['files'] and is_model(name),'仅支持查看已入库模型原文。')
        f=r['files'][name];data=self.v.get(f['sha'])
        return dict(name=name,sha=f['sha'],bytes=f['bytes'],text=data.decode('utf-8-sig'))
    def trace(self,a,pid,rid,key):
        self.require(a,'read',pid)
        with self.v.db() as db:r=revision(db,pid,rid)
        return self.engine.impacts(self.v.index(r),[key])
    def inspect_board(self,a,pid,rid):
        self.require(a,'read',pid)
        with self.v.db() as db:r=revision(db,pid,rid)
        pair=board_pair(r['files'])
        demand(pair,'工程缺少对应的 D00 模型或电路原件。')
        return inspect_board(*(self.v.get(r['files'][k]['sha']) for k in pair))
    def export(self,a,pid,rid,*,remote=False):
        self.require(a,'export',pid)
        with self.v.db() as db:r=revision(db,pid,rid)
        raw=self.sync.readback(pid,rid,retrieve=True) if remote else self.v.raw(r)
        safe_set(raw)
        demand(manifest(raw)==r['files'],'原件不匹配，拒绝导出。')
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            z.writestr('nrts-manifest.json',packed({k:r[k] for k in ('id','project','number','git','branch','stamp','files','summary','prev','other')}))
            for k,v in raw.items():z.writestr('project/'+k,v)
        self.require(a,'export',pid)
        with self.v.db(True) as db:audit(db,pid,a['user'],'export',dict(remote=remote,files=len(raw)),rid=rid)
        return out.getvalue()


