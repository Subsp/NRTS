"""Isolated device design projects. The browser never selects a host path or executable."""
from __future__ import annotations
import contextlib,io,json,os,re,sys,subprocess,threading,time,zipfile
from pathlib import Path
from .bench import _env, _read
from .lab_runner import MANIFEST
from .vault import digest,demand,packed,fingerprint,safe_name,safe_set,one,rows,audit,guid,stamp
SCOPE='device-design'
from .workflows import local_home
INDEX='879b1a5230d186e09ec54a98b472bdbd5e6f3226dff2279e5f6f46f43b16afb7'
FILES=('Board.epro2','Circuit.sysml','Board.svg','Schematic.svg','handoff.json','simulation.json','checks.json','proposal.json')
DDL="""CREATE TABLE IF NOT EXISTS device_designs (
 seq INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE, folder TEXT NOT NULL UNIQUE,
 owner TEXT NOT NULL, mode TEXT NOT NULL, parent TEXT NOT NULL, source TEXT NOT NULL,
 status TEXT NOT NULL, started TEXT NOT NULL, ended TEXT NOT NULL DEFAULT '',
 reason TEXT NOT NULL DEFAULT '', inventory TEXT NOT NULL DEFAULT '{}', seal TEXT NOT NULL DEFAULT ''
)"""

def _index(name,sha):
    base=local_home()
    demand(base,'本机尚未部署电路设计组件。')
    root=base/name
    source=_read(root,'manifest.json')
    demand(digest(source)==sha,'本机设计组件与安装清单不符。')
    return root,json.loads(source)

def _sealed(root,index,name):
    demand(name in index,'所选材料不在设计文件清单中。')
    raw=_read(root,name)
    demand(digest(raw)==index[name],'设计原件与登记时不一致，请核对来源。')
    return raw

def _inline(obj):
    return json.dumps(obj,allow_nan=False,ensure_ascii=False,separators=(',',':')).replace('&',r'\u0026').replace('<',r'\u003c').replace('>',r'\u003e').replace('\u2028',r'\u2028').replace('\u2029',r'\u2029')

def _archive():
    root,idx=_index('design',INDEX)
    return json.loads(_sealed(root,idx,'bundle.json'))

def _jobroot(d,rec):
    name=rec['folder']
    demand(re.fullmatch('[0-9a-f-]{36}',name),'本机设计记录无效。')
    root=d.root/'designs'/name
    demand(root.resolve().is_relative_to(d.root.resolve()),'设计目录已改变。')
    return root

def _material(d,item):
    demand(item and item['status']=='done','设计未完成或无权查看。')
    idx=json.loads(item['inventory'])
    demand(fingerprint(idx)==item['seal'],'设计清单已变化。')
    return _jobroot(d,item),idx

def _owned(d,a,code):
    demand(isinstance(code,str) and re.fullmatch('[A-Z][A-Z0-9]{1,5}',code),'设计编号无效。')
    with d.v.db() as db:
        item=one(db,'SELECT * FROM device_designs WHERE code=? AND owner=?',code,a['user'])
    demand(item,'设计不存在或未获授权。')
    return item

def _ready(d,a,code):
    table=_archive()
    if code in table:
        root,idx=_index('design',INDEX)
        return table[code],root,idx,'cases/'+code+'/'
    root,idx=_material(d,_owned(d,a,code))
    return json.loads(_sealed(root,idx,'view.json')),root,idx,'project/'

def _can_edit(d,a):
    return all(d.access.allowed(a,t,SCOPE,['*']) for t in ['edit','attach','export'])
def _editable(d,a):
    d.require(a,'read',SCOPE)
    if not _can_edit(d,a):raise PermissionError('本机设计试改需要电子设计的完整编辑和附件权限。')

def _verify_result(root,req):
    view=json.loads(_read(root,'view.json'))
    base=root/'project'
    files=json.loads(_read(base,'SHA256SUMS.json'))
    demand(type(files)is dict and 5<=len(files)<=450,'候选缺少设计交付清单。')
    for name in files:_sealed(base,files,name)
    supplied={p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file() and not p.is_symlink()}
    demand(supplied==set(files)|{'SHA256SUMS.json'},'交付文件范围与设计不一致。')
    hr=json.loads(_read(base,'handoff.json'))
    demand({k:v for k,v in hr.items() if k!='bindings'}==view['handoff'] and isinstance(hr.get('bindings'),list)
           and files['Circuit.sysml']==hr['snapshot']==view['revision'],'设计快照不一致。')
    if req['mode']!='online':
        demand(hr['predecessor']==req['base']['revision'],'设计起点变化。')
    if view['host']['eligible']:
        demand(files.get('Board.epro2') and files['Board.epro2']==hr['candidate'] and set(FILES)<=supplied,'板级附件或摘要缺失。')
    else:
        demand('Board.epro2' not in files and not hr.get('candidate'),'拦截记录不可包含板图工程。')
    archive=_read(root,'project.zip')
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        demand(len(z.namelist())==len(supplied) and set(z.namelist())==supplied,'设计导出包范围错误。')
        for name in supplied:
            demand(z.getinfo(name).file_size==(base/name).stat().st_size and z.read(name)==_read(base,name),'设计包与原件不一致。')
    return {'project/'+n:digest(_read(base,n)) for n in sorted(supplied)}|{'project.zip':digest(archive),'view.json':digest(_read(root,'view.json'))}

class DesignLibrary:
    def __init__(self,d,bench):
        self.d=d;self.bench=bench;self.active=None;self.closing=False
        with d.v.db(True) as db:
            db.execute(DDL)
            db.execute("UPDATE device_designs SET status='error',ended=?,reason='上次运行已中断，产物未被采用。' WHERE status='working'",(stamp(),))
    def close(self):
        with self.bench.guard:
            self.closing=True
            task=self.active
        if task:
            task[1].set();task[2].join(6)
    def info(self,a):
        d=self.d;d.require(a,'read',SCOPE)
        common=_archive()
        with d.v.db() as db:
            items=rows(db,"SELECT code,status,started,ended,mode,reason FROM device_designs WHERE owner=? ORDER BY seq DESC LIMIT 50",a['user'])
        return dict(common=len(common),history=items,active=next((j['code'] for j in items if j['status']=='working'),''),
             edit=_can_edit(d,a),create=d.access.allowed(a,'create'),export=d.access.allowed(a,'export',SCOPE),model='gpt-6.2-sol')
    def records(self,a,offset=0):
        self.d.require(a, 'read', SCOPE)
        demand(type(offset) is int and 0 <= offset < 10000000, '记录分页无效。')
        with self.d.v.db() as db:
            items=rows(db, "SELECT code,status,started,ended,mode,reason FROM device_designs WHERE owner=? ORDER BY seq DESC LIMIT 21 OFFSET ?",a['user'],offset)
        return dict(history=items[:20],more=len(items)>20)
    def page(self,a,code=''):
        d=self.d
        info=self.info(a)
        base,idx=_index('lab',MANIFEST)
        def source(name):return _sealed(base,idx,'src/v2/nrts/circuit_design/web/'+name).decode()
        table=_archive()
        with d.v.db() as db:
            jobs=rows(db,"SELECT * FROM device_designs WHERE owner=? AND status='done' ORDER BY seq DESC LIMIT 30",a['user'])
        for rec in reversed(jobs):
            root,hashes=_material(d,rec)
            table[rec['code']]=json.loads(_sealed(root,hashes,'view.json'))
        if code and code not in table:
            table[code]=_ready(d,a,code)[0]
        scripts='\n'.join(source(k+'.js') for k in ('shell','canvas','panels','inspect','simulation','actions','events'))
        css=source('style.css')+'\n'+source('panels.css')+'\n'+Path(__file__).with_name('web').joinpath('system.css').read_text('utf8')
        bridge=Path(__file__).with_name('web').joinpath('design-frame.js').read_text('utf8')
        preamble,post=bridge.split('/* main application */')
        left=scripts.index('async function api(path,body)')
        right=scripts.index('async function submit(mode)',left)
        scripts=scripts[:left]+preamble+scripts[right:]+'\n'+post
        html=source('page.html').replace('/*__STYLES__*/',css).replace('/*__CLIENT__*/',scripts)
        html=html.replace('/*__SESSION__*/null','true' if info['edit'] else 'null')
        html=html.replace('/*__BUNDLE__*/null','JSON.parse('+_inline(_inline(table))+')')
        d.require(a,'read',SCOPE)
        return html.encode()
    def start(self,a,x):
        d=self.d;_editable(d,a)
        demand(x.get('confirmed') is True,'请先确认本机设计操作。')
        raw=x.get('payload')
        demand(isinstance(raw,dict) and raw.get('mode') in ('online','model','repair'),'设计操作无效。')
        mode=raw['mode'];parent='';req={'mode':mode}
        if mode=='online':
            s=raw.get('prompt')
            demand(set(raw)=={'mode','prompt','consent'} and raw['consent'] is True and x.get('provider')=='gpt-6.2-sol'
                   and type(s)is str and 1<=len(s.strip())<=1800 and len(s)<=1800,'请确认只发送新建需求与必要的校验反馈。')
            req.update(prompt=s,online_consent=True)
        else:
            parent=raw.get('base')
            demand(type(parent)is str,'请选择起点。')
            view,_,_,_=_ready(d,a,parent)
            demand(view['revision']==raw.get('revision'),'基础修订已变化。')
            req.update(base=view)
            if mode=='model':
                model=raw.get('model')
                demand(set(raw)=={'mode','model','base','revision'} and type(model)is str and model.strip()
                       and len(model.encode())<=480000,'请提供有效的设计模型副本。')
                req.update(source=model)
            else:
                demand(set(raw)=={'mode','base','revision','expected','confirm'} and raw['confirm'] is True and not view['host']['eligible']
                      and view.get('repairPlan') and raw.get('expected')==view['repairPlan']['modelHash'],'调阻依据已更新，请返回对应拦截项。')
        with self.bench.guard:
            demand(not self.bench.busy() and not self.closing,'本机正在执行电路任务，请等待或停止后再试。')
            with d.write,d.v.db(True) as db:
                _editable(d,a)
                cur=db.execute("""INSERT INTO device_designs(folder,owner,mode,parent,source,status,started)
                                 VALUES (?,?,?,?,?,'working',?)""",(guid(),a['user'],mode,parent,fingerprint(req),stamp()))
                code='V'+str(cur.lastrowid).zfill(3)
                db.execute('UPDATE device_designs SET code=? WHERE seq=?',(code,cur.lastrowid))
            stop=threading.Event()
            thread=threading.Thread(target=self._run,args=(a,code,req,stop),daemon=True,name='device-design')
            self.active=(code,stop,thread);self.bench.designBusy=True;thread.start()
        return dict(id=code)
    def _run(self,a,code,req,stop):
        d=self.d;process=None;inventory={};reason='';status='error'
        try:
            record=_owned(d,a,code)
            root=_jobroot(d,record)
            root.mkdir(parents=True,exist_ok=False)
            (root/'job.json').write_text(packed(req),'utf8')
            cmd=[sys.executable,'-I','-B','-X','utf8',str(Path(__file__).with_name('design_runner.py'))]
            with (root/'progress.log').open('wb')as f:
                process=subprocess.Popen(cmd,cwd=root,env=_env(d,root),stdin=subprocess.DEVNULL,stdout=f,stderr=f,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                end=time.monotonic()+1200
                while process.poll() is None:
                    if stop.wait(.7):raise InterruptedError()
                    if time.monotonic()>end:raise TimeoutError()
                    _editable(d,a)
            if process.returncode!=0:
                reason=_read(root,'failure.txt').decode()[:500] if (root/'failure.txt').is_file() else '设计工具未能取得完整回执。'
            else:
                demand(fingerprint(json.loads(_read(root,'job.json')))==record['source'],'试验请求不一致。')
                inventory=_verify_result(root,req)
                _editable(d,a)
                status='done'
        except InterruptedError:reason='已停止本次生成，未采用运行结果。'
        except TimeoutError:reason='运行超时，未采用任何设计。'
        except PermissionError:reason='启动时的授权不再有效，产物未入库。'
        except Exception as e:
            reason=str(e)[:240] if type(e)is ValueError else '设计或交付内容核对失败。'+type(e).__name__
        finally:
            if process and process.poll() is None:
                with contextlib.suppress(OSError,subprocess.TimeoutExpired):process.kill();process.wait(4)
            with self.bench.guard:
                try:
                    with d.write,d.v.db(True)as db:
                        if stop.is_set() or not _can_edit(d,a):
                            status='error';inventory={};reason='已取消，或启动会话已失效。'
                        db.execute('UPDATE device_designs SET status=?,ended=?,reason=?,inventory=?,seal=? WHERE code=? AND owner=?',
                                  (status,stamp(),reason,packed(inventory),fingerprint(inventory),code,a['user']))
                finally:self.bench.designBusy=False;self.active=None
    def status(self,a,code):
        d=self.d;d.require(a,'read',SCOPE)
        item=_owned(d,a,code)
        if item['status']=='error':return dict(status='error',message=item['reason'])
        if item['status']=='done':
            root,index=_material(d,item)
            return dict(status='done',result=json.loads(_sealed(root,index,'view.json')))
        step='已开始本机设计'
        try:step=json.loads((_jobroot(d,item)/'progress.jsonl').read_text('utf8').splitlines()[-1])['stage']
        except (ValueError,KeyError,IndexError,OSError):pass
        return dict(status='working',stage=step)
    def cancel(self,a,code):
        d=self.d;d.require(a,'read',SCOPE)
        _owned(d,a,code)
        with self.bench.guard:
            demand(self.active and self.active[0]==code,'计算已结束，请刷新。')
            self.active[1].set()
        return dict(requested=True)
    def download(self,a,code,name):
        d=self.d;d.require(a,'export',SCOPE)
        view,root,index,prefix=_ready(d,a,code)
        demand(not name or type(name)is str and name==safe_name(name) and '/' not in name,'仅允许导出清单内的设计文件。')
        data=_sealed(root,index,prefix+name if name else prefix.rstrip('/')+'.zip')
        d.require(a,'export',SCOPE)
        return data
    def create(self,a,x):
        d=self.d;d.require(a,'create');d.require(a,'export',SCOPE)
        demand(x.get('confirm')is True,'请确认创建管理副本。')
        code=x['code'];view,root,index,prefix=_ready(d,a,code)
        demand(view['revision']==x.get('revision') and view['host']['eligible'],'当前设计尚未生成可交接的板图。')
        package={n:_sealed(root,index,prefix+n) for n in FILES}
        safe_set(package)
        h=json.loads(package['handoff.json'])
        demand({k:v for k,v in h.items() if k!='bindings'}==view['handoff'] and isinstance(h.get('bindings'),list)
               and h['snapshot']==digest(package['Circuit.sysml']) and h['candidate']==digest(package['Board.epro2']),'模型、板图和交接不一致。')
        d.require(a,'export',SCOPE)
        result=d.create(a,x['name'],package,shared=x.get('shared',False),rules=[])
        with d.v.db(True) as db:
            audit(db,result['project'],a['user'],'designImport',dict(code=code,snapshot=h['snapshot'],candidate=h['candidate'],
                 submission=h['submission'],configuration=h['configuration'],condition=h['condition'],origin='library' if code in _archive() else 'local'),
                 bid=result['branch'],rid=result['revision'])
        return result

