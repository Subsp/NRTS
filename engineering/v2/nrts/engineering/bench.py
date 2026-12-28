"""Version-scoped electrical trials, isolated from the source files and engineering data store."""
from __future__ import annotations
import base64,contextlib,io,json,os,re,subprocess,sys,threading,time,zipfile
from pathlib import Path
from .vault import (audit,branch,decode,demand,digest,fingerprint,fresh,guid,manifest,one,
                    packed,project,revision,rows,safe_name,safe_set,stamp)
from .electronics import SCOPE
from .workflows import local_home,read_case
from .lab_runner import MANIFEST

DDL="""CREATE TABLE IF NOT EXISTS circuit_trials (
 id TEXT PRIMARY KEY, project TEXT NOT NULL, branch TEXT NOT NULL, rev TEXT NOT NULL,
 actor TEXT NOT NULL, started TEXT NOT NULL, operation TEXT NOT NULL, source TEXT NOT NULL,
 request TEXT NOT NULL, parent TEXT NOT NULL, state TEXT NOT NULL, ended TEXT NOT NULL DEFAULT '',
 report TEXT NOT NULL DEFAULT '{}', seal TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT ''
)"""
CONFIG={'rainlily.route':('rain','Rainlily_R1_2.epro2'),'adc.verify':('circuit','Circuit.sysml')}
CODE='nrts.circuit-result/1.0.0'
MARK='NRTS-CircuitReview.json'
CHECK_KEY=re.compile(r'[0-9a-f]{64}')
def _folder(d,j):
    demand(type(j)is str and re.fullmatch('[0-9a-f-]{36}',j),'未知电路试验。')
    return d.root/'experiments'/j/'result'

def _basis(d,p,b,r,op,*,current=True):
    demand(op in CONFIG,'不支持本次电路操作。')
    key,name=CONFIG[op]
    with d.v.db() as db:
        if current:
            fresh(db,p,b,r)
            demand(project(db,p)['main']!=b,'请先建立独立方案再发起电路试验。')
        rev=revision(db,p,r)
    registered=read_case(key)
    demand(manifest(registered)==rev['files'],'所选版本与试验所需的完整输入不同。请从匹配的原始版另建方案。')
    demand(d.v.raw(rev)==registered,'快照回读与登记的原件不一致。')
    return digest(registered[name])

def _permit(d,a,p,edit=False):
    d.require(a,'read',p);d.require(a,'read',SCOPE)
    if edit:
        d.require(a,'attach',p,['*']);d.require(a,'edit',p,['*'])

def _card(db,p,j):
    row=one(db,'SELECT * FROM circuit_trials WHERE project=? AND id=?',p,j)
    demand(row,'找不到该工程的试验。')
    return decode(row,'request','report')

def _read(root,name):
    loc=(root/safe_name(name)).resolve()
    demand(loc.is_relative_to(root.resolve()) and loc.is_file() and loc.stat().st_size<=32*1024**2,'试验附件缺失或超出允许范围。')
    return loc.read_bytes()

_PHASES={
    'ValidateRuntime':'核对本机组件','ReadSource':'重读原始资料','Source':'核查原生板图',
    'RepourWrite':'更新铺铜','Repour':'核对铺铜','RoutingIntent':'求解定位孔余量',
    'Route':'调整布线','Candidate':'检查候选','CandidateReopen':'重开候选',
    'Reevaluate':'重算模型','Validate':'核实参数','Review':'准备复核材料',
    'Build':'生成试验副本','Board':'复查板级规则','SourceGraph':'核查源端连接',
    'Handoff':'交接校验','Finalize':'写入回执'
}
_PHASES.update({s:s for s in (
    '读取并核对系统模型副本','编译系统模型并核对逐脚连接','生成电气台架并测量',
    '绘制原理图并求解板图','在独立会话中重开工程并核对网表','两套内核复核规则与回执',
    '生成工程副本与交接记录','从已拦截修订重建上拉约束，复算标称值与电阻偏差')})

def _unsuccessful(root,op,rc):
    """Use only bounded diagnostic metadata. An error can never supply editable files."""
    phase='';failure='未收到完整回执。请检查本机组件和输入，再按原条件重试。'
    try:
        progress=root/'progress.jsonl'
        if progress.stat().st_size<=256*1024:
            lines=_read(root,'progress.jsonl').splitlines()
            for line in reversed(lines):
                step=json.loads(line)['step']
                if isinstance(step,str) and step in _PHASES:
                    phase=_PHASES[step]
                    break
    except (OSError,ValueError,IndexError,KeyError,TypeError,RecursionError):
        pass
    try:
        if rc==2 and (root/'report.json').stat().st_size<=2*1024**2:
            x=json.loads(_read(root,'report.json'))
            if isinstance(x,dict) and x.get('contract')==CODE and x.get('operation')==op and x.get('status')=='error':
                failure={
                    'eda.command':'原生编辑器未返回成功回执。请检查本机编辑器是否就绪，稍后按原条件重试。',
                    'eda.client_version':'原生编辑器版本与本机复验组件不匹配，请核对安装版本。',
                    'TimeoutExpired':'本机工具超时。请等编辑器就绪后再试。',
                    'FileNotFoundError':'请核对原件、仿真组件和嘉立创专业版路径（NRTS_EDITOR），修改后重启工作台。',
                    'PermissionError':'不能访问本机工具或试验资料，请检查可用权限。',
                    'stale':'登记输入已改变。请核对版本并从匹配的原件重新建立方案。',
                    'runtime':'本机组件或标准库不一致，请先核对安装。'
                }.get(x.get('error'),failure)
    except (OSError,ValueError,TypeError,RecursionError):
        pass
    return ('最后进度为“'+phase+'”。' if phase else '')+failure+' 此次未取得有效结论，任何候选均未采用。'

def _payload(d,job):
    root=_folder(d,job['id'])
    rep=job['report']
    demand(job['state'] in ('candidate','blocked','verified') and job['state']==rep.get('status') and
           fingerprint(rep)==job['seal'] and packed(json.loads(_read(root,'report.json')))==packed(rep),'电路回执不完整或已变化。')
    return rep,root

def _file(rep,root,name):
    demand(name in rep['hashes'],'未登记的试验附件。')
    data=_read(root,name)
    demand(digest(data)==rep['hashes'][name],'试验附件已发生变化，请重新计算。')
    return data

def _request(op,x,source):
    demand(type(op) is str and op in CONFIG and type(x) is dict, '请选择已登记的电路试验。')
    out=dict(contract='nrts.circuit-run/1.0.0',operation=op,expectedSource=source)
    if op=='adc.verify':
        pf=x.get('loadPf');fix=x.get('adjustPullups',False)
        demand(type(pf) in (int,float) and 1<=pf<=1000 and type(fix)is bool,'请输入 1 至 1000 皮法的总负载。')
        return dict(out,loadPf=pf,adjustPullups=fix)
    um=x.get('extraUm')
    demand(type(um)is int and 0<=um<=100,'附加余量必须为 0 到 100 的整数，单位为微米。')
    return dict(out,extraUm=um)

def _check_report(rep,root,req,rc,parent):
    op=req['operation']
    state=rep.get('status')
    demand(rep.get('contract')==CODE and rep.get('decision')=='pending-human-review' and
           rep.get('writeAllowed') is False and rep.get('releaseAllowed') is False,'试验报告版本或授权边界不符。')
    demand(state in (('verified',) if parent else ('candidate','blocked')) and rc==(3 if state=='blocked' else 0),'电路计算未能完成。')
    demand(rep.get('operation')==('verify' if parent else op) and (not parent or rep.get('verifies')==op),'回执对应的试验类型不同。')
    source=rep['source']
    demand(source['unchanged'] is True and source['sha256']==req['expectedSource'],'输入版本已改变。')
    expected={k:v for k,v in req.items() if k not in ('contract','operation')}
    demand(rep.get('parameters')==expected,'回执参数不一致。')
    hashes=rep['hashes'];art=rep['artifacts']
    demand(isinstance(hashes,dict) and 1<=len(hashes)<=256,'试验报告缺少完整附件清单。')
    for name in hashes:_file(rep,root,name)
    if not parent:
        demand(json.loads(_file(rep,root,'request.json'))==req,'实际运行请求与本轮不一致。')
    if state=='candidate':
        m=rep['management']
        demand(CHECK_KEY.fullmatch(m['submission']) and art['candidate'] and hashes[art['candidate']]==m['candidate'] and
               art['review'] in hashes and rep['checks']['boardReopenedNow'] is True,'候选、交接或重开检查缺失。')
        if op=='adc.verify':demand(hashes[art['model']]==m['snapshot'],'候选模型与交接摘要不同。')
    else:
        demand(art.get('candidate') is None,'非候选报告中不应存在候选设计。')
        if parent:
            demand(rep['management']['submission']==parent['report']['management']['submission'],'复验与原提交不符。')
    return state

def _env(d,tmp):
    env={k:v for k,v in os.environ.items() if (not k.upper().startswith(('NRTS_','PYTHON','OPENAI_','CODEX_')) or k in ('NRTS_SYSML','NRTS_LIB','NRTS_EDITOR','NRTS_RAIN_ROOT','NRTS_CAMERA_ROOT'))}
    # The native editor creates deeply nested paths. Use the library's separate, short scratch root.
    scratch=Path(os.environ.get('NRTS_STUDIO_SCRATCH',d.root/'temp')).resolve()
    scratch.mkdir(exist_ok=True,parents=True)
    return dict(env,NRTS_OPENSYSML=str(d.tools/'sysml.exe'),NRTS_STUDIO_HOME=str(local_home()),TEMP=str(scratch),TMP=str(scratch))

class Bench:
    def __init__(self,d):
        self.d=d;self.guard=threading.RLock();self.active={};self.closing=False;self.designBusy=False
        with d.v.db(True) as db:
            db.execute(DDL)
            db.execute("CREATE INDEX IF NOT EXISTS by_design ON circuit_trials(project,started)")
            db.execute("UPDATE circuit_trials SET state='stopped',ended=?,reason='上次运行中断，未采用结果。' WHERE state='running'",(stamp(),))
    def busy(self):
        with self.guard:return bool(self.active or self.designBusy)
    def close(self):
        with self.guard:
            self.closing=True
            active=list(self.active.values())
        for stop,thread in active:stop.set()
        for stop,thread in active:thread.join(6)
    def start(self,a,p,b,r,x):
        d=self.d
        _permit(d,a,p,True)
        demand(x.get('confirm') is True,'需要本人确认本次本地试验。')
        home=local_home()
        demand(home and digest((home/'lab/manifest.json').read_bytes())==MANIFEST,'本机未安装匹配的电路试验组件。')
        j=guid();parent_id=x.get('parent','');parent=None
        if parent_id:
            with d.v.db() as db:parent=_card(db,p,parent_id)
            demand(parent['rev']==r and parent['branch']==b and parent['state']=='candidate','只能复验当前方案版本产生的候选。')
            _payload(d,parent)
            op=parent['operation']
        else:op=x.get('operation')
        source=_basis(d,p,b,r,op)
        req=parent['request'] if parent else _request(op,x,source)
        demand(req['expectedSource']==source,'原始电路与候选所用起点不同。')
        stop=threading.Event()
        t=threading.Thread(target=self._run,args=(a,p,b,r,j,req,parent,stop),daemon=True,name='electrical-trial')
        with self.guard:
            demand(not self.active and not self.designBusy and not self.closing,'本库已有电路任务。请等待当前任务完成或停止。')
            with d.write,d.v.db(True) as db:
                _permit(d,a,p,True);fresh(db,p,b,r)
                db.execute("""INSERT INTO circuit_trials(id,project,branch,rev,actor,started,operation,source,request,parent,state)
                              VALUES(?,?,?,?,?,?,?,?,?,?,'running')""",(j,p,b,r,a['user'],stamp(),op,source,packed(req),parent_id))
                audit(db,p,a['user'],'bench',dict(id=j,state='running',request=req,parent=parent_id),bid=b,rid=r)
            self.active[j]=(stop,t);t.start()
        return dict(id=j)
    def _run(self,a,p,b,r,j,req,parent,stop):
        d=self.d;root=_folder(d,j);tmp=root.parent
        proc=None;reason='';state='error';rep={}
        try:
            tmp.mkdir(parents=True,exist_ok=False)
            args=[sys.executable,'-I','-B','-X','utf8',str(Path(__file__).with_name('lab_runner.py'))]
            if parent:
                args+=['--verify',str(_folder(d,parent['id'])),'--expect-submission',parent['report']['management']['submission']]
            else:
                path=tmp/'input.json';path.write_text(packed(req),encoding='utf8')
                args+=['--request',str(path)]
            args+=['--out',str(root)]
            expiry=time.monotonic()+1200
            with (tmp/'stdout.txt').open('wb') as out,(tmp/'progress.log').open('wb') as progress:
                proc=subprocess.Popen(args,cwd=tmp,env=_env(d,tmp),stdout=out,stderr=progress,stdin=subprocess.DEVNULL,
                                      creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                while proc.poll() is None:
                    if stop.wait(.6):raise InterruptedError()
                    if time.monotonic()>expiry:raise TimeoutError()
                    _permit(d,a,p,True)
                    with d.v.db() as db:fresh(db,p,b,r)
            if proc.returncode not in (0,3):
                raise ValueError(_unsuccessful(root,'verify' if parent else req['operation'],proc.returncode))
            rep=json.loads(_read(root,'report.json'))
            demand(packed(rep)==packed(json.loads((tmp/'stdout.txt').read_bytes())),'计算进程和文件中的报告不同。')
            state=_check_report(rep,root,req,proc.returncode,parent)
            _basis(d,p,b,r,req['operation'])
        except InterruptedError:state='stopped';reason='已请求停止，不采纳任何产物。'
        except TimeoutError:state='error';reason='运行超过 20 分钟，结果已作废。'
        except PermissionError:state='stopped';reason='会话授权已变化或系统无法访问隔离目录。'
        except (ValueError,KeyError,TypeError) as e:
            state='error';reason=str(e)[:200] if type(e)is ValueError else '电路报告结构或版本不符。'
        except Exception as e:state='error';reason='本机计算中断，未采用产物。'+type(e).__name__
        finally:
            if proc and proc.poll() is None:
                with contextlib.suppress(OSError,subprocess.TimeoutExpired):
                    proc.kill();proc.wait(4)
            try:
                with self.guard,d.write,d.v.db(True) as db:
                    if stop.is_set():state='stopped';reason='已取消，不采纳任何产物。'
                    if state in ('candidate','blocked','verified'):
                        try:_permit(d,a,p,True);fresh(db,p,b,r)
                        except (PermissionError,ValueError):state='stopped';reason='方案或授权已更新，结果已过期。'
                    if state in ('error','stopped'):rep={}
                    db.execute('UPDATE circuit_trials SET state=?,ended=?,report=?,seal=?,reason=? WHERE id=?',
                               (state,stamp(),packed(rep),fingerprint(rep),reason,j))
                    audit(db,p,a['user'],'bench',dict(id=j,state=state,seal=fingerprint(rep),parent=parent['id'] if parent else '',
                          submission=(rep.get('management') or {}).get('submission','')),bid=b,rid=r)
            finally:
                with self.guard:self.active.pop(j,None)
    def cancel(self,a,p,j):
        d=self.d;_permit(d,a,p)
        with self.guard:
            with d.v.db() as db:rec=_card(db,p,j)
            demand(rec['actor']==a['user'] or a['role']=='admin','仅发起者或管理员可停止本次计算。')
            demand(j in self.active,'计算已结束，请刷新。')
            self.active[j][0].set()
        return dict(requested=True)
    def list(self,a,p,b,r):
        d=self.d;_permit(d,a,p)
        with d.v.db() as db:
            rv=revision(db,p,r);br=branch(db,p,b)
            current=br['head']==r and br['state']=='open'
            can_edit=current and project(db,p)['main']!=b and all(d.access.allowed(a,m,p,['*']) for m in ('attach','edit'))
            records=[decode(x,'request','report') for x in rows(db,"SELECT * FROM circuit_trials WHERE project=? ORDER BY started DESC, rowid DESC LIMIT 50",p)]
        home=local_home();mode='';active=''
        enabled=bool(home and (home/'lab/manifest.json').is_file() and digest((home/'lab/manifest.json').read_bytes())==MANIFEST)
        if enabled:
            for op,(key,name) in CONFIG.items():
                if name in rv['files'] and (home/'examples'/(key+'.json')).is_file() and rv['files']==manifest(read_case(key)):mode=op
        for v in records:
            v['here']=v['rev']==r and v['branch']==b
            if v['state']=='running':
                active=v['id'];v['step']='正在加载本机电路组件'
                try:
                    last=(_folder(d,active)/'progress.jsonl').read_text('utf8').splitlines()[-1]
                    v['step']=json.loads(last)['step'][:120]
                except (OSError,ValueError,KeyError,IndexError,TypeError):pass
            if v.get('report'):
                if fingerprint(v['report'])!=v['seal']:
                    v.update(report={},state='error',reason='试验摘要不一致。');continue
                v['report']={k:v['report'].get(k) for k in ('message','status','operation','parameters','started','finished','elapsedSeconds','checks','changes','source','management','rules','artifacts','verifies')}
        return dict(operation=mode,runs=records,active=active,canEdit=can_edit,attached=rv['summary'].get('lab'),enabled=enabled)
    def export(self,a,p,j):
        d=self.d;_permit(d,a,p);d.require(a,'export',p);d.require(a,'export',SCOPE)
        with d.v.db() as db:job=_card(db,p,j)
        rep,root=_payload(d,job)
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('report.json',packed(rep))
            for name in rep['hashes']:z.writestr(name,_file(rep,root,name))
            z.writestr('NRTS-scope.json',packed({k:job[k] for k in ('id','project','branch','rev','state','parent','seal')}))
        with d.write,d.v.db(True) as db:
            _permit(d,a,p);d.require(a,'export',p);d.require(a,'export',SCOPE)
            audit(db,p,a['user'],'trialexport',dict(id=j,seal=job['seal']),bid=job['branch'],rid=job['rev'])
        return buf.getvalue()

def visuals(d,a,p,r,kind,j=None):
    _permit(d,a,p)
    demand(kind in ('board','schematic'),'无法识别电路图种类。')
    name='Board.svg' if kind=='board' else 'Schematic.svg'
    with d.v.db() as db:
        rev=revision(db,p,r)
        if j:
            job=_card(db,p,j)
            demand(job['rev']==r,'试验图与版本不符。')
            rep,root=_payload(d,job)
            raw=_file(rep,root,rep['artifacts'][kind])
        else:
            demand(name in rev['files'] and 'Circuit.sysml' in rev['files'],'本版未附带此电路图。')
            raw=d.v.get(rev['files'][name]['sha'])
    demand(len(raw)<=2_000_000,'图面过大，请从工程包查看。')
    _permit(d,a,p)
    return dict(content=base64.b64encode(raw).decode('ascii'),sha=digest(raw),name=name)

def _bound_at_save(d,a,pid,bid,head,entry,files):
    with d.v.db() as db:raw=d.v.raw(revision(db,pid,head))
    rebuilt,meta=prepare_revision(d,a,pid,bid,head,raw,entry['extra']['bench'])
    demand(meta==entry['extra']['bench'] and rebuilt==files,'复验材料在预览后发生变化，请重新试验。')

def prepare_revision(d,a,pid,bid,head,raw,options):
    _permit(d,a,pid,True)
    with d.v.db() as db:
        first=_card(db,pid,options['job']);check=_card(db,pid,options['verification'])
    demand(first['state']=='candidate' and check['state']=='verified' and check['parent']==first['id'] and
           all(t['branch']==bid and t['rev']==head for t in (first,check)),'试验与复验必须对应当前方案的同一候选。')
    _basis(d,pid,bid,head,first['operation'])
    rep,root=_payload(d,first);proof,subroot=_payload(d,check)
    _check_report(rep,root,first['request'],0,None)
    _check_report(proof,subroot,first['request'],0,first)
    m=rep['management'];files=raw.copy();adc=first['operation']=='adc.verify'
    if adc:
        for name in raw:files[name]=_file(rep,root,'project/'+name)
    else:
        files[CONFIG[first['operation']][1]]=_file(rep,root,rep['artifacts']['candidate'])
    files['Electrical/Review.zip']=_file(rep,root,rep['artifacts']['review'])
    files['Electrical/Run.json']=packed(rep).encode()
    files['Electrical/Verify.json']=packed(proof).encode()
    files['Electrical/Verification.json']=_file(proof,subroot,proof['artifacts']['verification'])
    meta=dict(job=first['id'],verification=check['id'],jobDigest=first['seal'],checkDigest=check['seal'],
              source=first['source'],submission=m['submission'],candidate=m['candidate'],branch=bid,rev=head,
              operation=first['operation'],manifest=fingerprint(manifest(files)),project=pid)
    files[MARK]=packed(meta).encode()
    safe_set(files)
    return files,meta

