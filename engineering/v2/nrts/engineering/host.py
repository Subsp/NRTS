"""Loopback-only NRTS application boundary. A browser may supply bytes, never a server filesystem path."""
from __future__ import annotations
import base64,binascii,contextlib,hashlib,http.cookies,io,json,mimetypes,os,re,secrets,sqlite3,sys,threading,time,urllib.parse,zipfile
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from ..kernel import Problem,packed,digest
from .desk import Desk
from .vault import demand,safe_set,safe_name,manifest,stamp,revision,branch,project,one,rows,audit
from .runtime import RepoError
from . import __version__
from .conversation import Turns
from .agent.catalog import TITLES
from . import workflows
from .bench import Bench,visuals
from .design import DesignLibrary,SCOPE as DESIGN_SCOPE
from .electronics import Electronics,SCOPE,POLICY
WEB=Path(__file__).parent/'web'

def file_set(items,*,draft=None):
    demand(type(items) is list and 1<=len(items)<=250,'请选择文件。')
    out={}
    for item in items:
        name=safe_name(item['name'])
        demand(name not in out,'同一路径不能重复导入。')
        try:value=base64.b64decode(item['data'],validate=True)
        except (TypeError,binascii.Error):raise ValueError('文件读取不完整。')
        out[name]=value
    if len(out)==1 and next(iter(out)).lower().endswith('.zip'):
        return recover_bundle(next(iter(out.values())),draft=draft)
    return out

def recover_bundle(data,*,draft=None):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            entries=z.infolist();names=[f.filename for f in entries]
            demand(1<len(names)<=251 and len(names)==len(set(names)) and
                   all(0<=e.file_size<=96*1024**2 for e in entries) and sum(f.file_size for f in entries)<=130*1024**2,'压缩包内容过大或含重名文件。')
            demand('nrts-manifest.json' in names and z.getinfo('nrts-manifest.json').file_size<=2*1024**2,'请选择由此工作台导出的含清单工程包。')
            meta=json.loads(z.read('nrts-manifest.json'))
            files=meta['files']
            demand(set(names)=={'nrts-manifest.json',*('project/'+k for k in files)},'压缩包与文件清单不符。')
            out={safe_name(k):z.read('project/'+k) for k in files}
            safe_set(out)
            demand(manifest(out)==files,'工程包内容与原清单不符。')
            if draft is not None:
                # Only during inspection. The summary is untrusted, even if
                # every source byte matches the supplied manifest.
                summary=meta.get('summary')
                draft['rules']=summary.get('rules',[]) if isinstance(summary,dict) else []
            return out
    except (zipfile.BadZipFile,KeyError,RuntimeError,UnicodeError,TypeError,json.JSONDecodeError):
        raise ValueError('工程包不完整，请重新导出。')

def inspect_files(desk,actor,items):
    from .model import policies
    draft={}
    result=desk.inspect_input(actor,file_set(items,draft=draft))
    if 'rules' in draft:
        try:
            # Rebuild declarations against current model facts. Never pass
            # through reported values, status, approval or verification.
            rules=draft['rules']
            fields=('key','op','label','value','other','shift')
            demand(isinstance(rules,list) and all(
                isinstance(r,dict) and all(isinstance(r.get(k,''),str) for k in fields)
                for r in rules),'包内判据格式错误。')
            result['ruleDraft']=policies(rules,result)
        except (ValueError,TypeError,OverflowError):
            result['ruleDraft']=[]
            result['ruleNotice']='包内判据无法完整匹配本次解析的模型，未自动带入。请按原件重新设置。'
    return result

class Gateway:
    def __init__(self,desk):
        self.d=desk
        self.grants={}
        self.turns=Turns(desk)
        from .previews import PreviewQueue
        from .editor import EditorSessions
        self.editors=EditorSessions(desk)
        self.previews=PreviewQueue(desk)
        self.bench=Bench(desk)
        self.design=DesignLibrary(desk,self.bench)
        self.electronics=Electronics(desk)
        self.lock=threading.RLock()
    def command(self,a,op,x,session):
        d=self.d;p=x.get('p');b=x.get('b');r=x.get('r')
        if op=='list':return d.list_projects(a)
        if op=='beginPreview':return self.previews.start(a,x)
        if op in ('previewState','previewResult','discardPreview','acceptPreview'):
            stage={'previewState':'state','previewResult':'result','discardPreview':'discard','acceptPreview':'ack'}[op]
            return self.previews.read(a,x.get('job'),op=stage)
        if op=='readiness':
            from .readiness import inspect
            return inspect(self,a,p)
        if op=='catalog':return workflows.catalog(d,a)
        if op=='terminalReview':
            from .terminal_review import inspect
            return inspect(d,a,p,b,r,x.get('board'),x.get('ref',''),x.get('pin',''),
                           record=x.get('record'),offset=x.get('offset',0))
        if op=='copyCase':return workflows.copy_case(d,a,x)
        if op in ('registerInspect','registerCreate'):
            d.require(a,'create')
            from .registers import inspect_or_create
            batch=workflows.read_case('register') if x.get('sample') is True else file_set(x['files'])
            return inspect_or_create(d,a,x,batch,op=='registerCreate')
        if op in ('registerList','registerRow'):
            from .registers import review
            return review(d,a,p,b,r,lookup=None if op=='registerList' else (x.get('file'),x.get('row')))
        if op in ('motionCatalog','motionRun'):
            from . import replay
            if op=='motionCatalog':
                result=replay.catalog(d,a,p,b,r)
                with d.v.db() as db:
                    saved=rows(db,"SELECT detail,actor,stamp FROM events WHERE action='motion' AND project=? AND branch=? AND rev=? ORDER BY seq DESC LIMIT 12",p,b,r)
                result['recent']=[dict(z,detail=json.loads(z['detail'])) for z in saved]
                return result
            request=x.get('trial')
            demand(type(request) is dict and len(packed(request).encode())<=96*1024 and
                   set(request)<={'machine','events','maxSteps','pathBudget','requirement','bindings'},'回放请求不完整或超出范围。')
            result=replay.run(d,a,p,b,r,request)
            with d.v.db(True) as db:
                d.require(a,'read',p)
                demand(branch(db,p,b)['head']==r,'回放期间工程已更新，请重新核对。')
                audit(db,p,a['user'],'motion',dict(trial=request,status=result['status'],steps=len(result['trace']),
                    traceHash=result['traceHash'],outcome=(result.get('traceCheck') or {}).get('status')),bid=b,rid=r)
            return result
        if op=='variant':return workflows.variant(d,a,p,b,r,x.get('variant'))
        if op=='daybook':return workflows.daybook(d,a,p,b,r)
        if op=='worklog':return workflows.worklog(d,a,p,b,r,x)
        if op=='rehearse':return workflows.rehearse(d,a,p,b,r)
        if op=='auditReport':return workflows.report(d,a,p,b,r)
        if op=='experiments':return self.bench.list(a,p,b,r)
        if op=='designInfo':return self.design.info(a)
        if op=='designRecords':return self.design.records(a,x.get('offset',0))
        if op=='designStart':return self.design.start(a,x)
        if op=='designStop':return self.design.cancel(a,x['code'])
        if op=='designJob':return self.design.status(a,x['code'])
        if op=='designExport':return self.design.download(a,x['code'],x.get('name',''))
        if op=='designCreate':return self.design.create(a,x)
        if op=='circuitBinding':
            from .circuit_binding import validate
            from .vault import fresh
            result=validate(d,a,p,b,r)
            with d.write,d.v.db(True) as db:
                d.require(a,'read',p);d.require(a,'read',SCOPE);fresh(db,p,b,r)
                audit(db,p,a['user'],'circuitBinding',dict(basis=result['basis'],links=result['links'],pads=result['pads'],
                    submission=result['source']['submission'],commit=result['context']['commitId']),bid=b,rid=r)
            return result
        if op=='experimentStart':return self.bench.start(a,p,b,r,x)
        if op=='experimentStop':return self.bench.cancel(a,p,x['job'])
        if op=='experimentExport':return self.bench.export(a,p,x['job'])
        if op=='designFigure':return visuals(d,a,p,r,x.get('view'),x.get('job'))
        if op=='poll':return d.sync_state(a,p)
        if op=='info':return d.info(a,p,b,r)
        if op=='editor':return self.editors.request(a,session,x)
        if op=='diagram':return d.panel.present(a,p,r,x)
        if op=='arrange':return d.panel.arrange(a,p,r,x)
        if op=='diagramRelated':return d.panel.related(a,p,r,x)
        if op=='electronics':return self.electronics.info(a,p,r)
        if op=='receipt':return self.electronics.read(a,x.get('name'))
        if op=='inspect':
            d.require(a,'create')
            return inspect_files(d,a,x['files'])
        if op=='create':
            d.require(a,'create')
            return d.create(a,x['name'],file_set(x['files']),shared=x.get('shared',True),rules=x.get('rules',[]))
        if op=='fork':return d.fork(a,p,r,x['name'])
        if op=='tag':return d.tag(a,p,r,x['name'])
        if op=='preview':
            options=x['options']
            if x['kind']=='register' and isinstance(options,dict) and 'files' in options:
                d.require(a,'attach',p,['*'])
                options=dict(files=file_set(options['files']),replaceModel=options.get('replaceModel') is True)
            if x['kind']=='attach':
                d.require(a,'attach',p,['*'])
                options=dict(files=file_set(options['files']))
            return d.preview(a,p,b,r,x['kind'],options)
        if op=='save':return d.save(a,x['token'],x['note'],x.get('confirmation'),scope=(p,b,r))
        if op=='compare':return d.compare(a,p,x['base'],r)
        if op=='plan':return d.prepare_merge(a,p,b,r,x['target'],x.get('choices'))
        if op=='submit':return d.submit(a,x['token'],x['note'],x.get('confirmation'),scope=(p,b,r),task_id=x.get('task'))
        if op=='review':return d.review(a,p,x['key'])
        if op=='recheck':return d.recheck(a,p,x['key'])
        if op=='decide':return d.decide(a,p,x['key'],x['decision'],x['note'],x.get('token'))
        if op=='source':return d.source(a,p,r,x['name'])
        if op=='events':return d.events(a,p)
        if op=='evidence':return d.evidence(a,p,r)
        if op=='trace':return d.trace(a,p,r,x['key'])
        if op=='board':return d.inspect_board(a,p,r)
        if op=='share':return d.share(a,p)
        if op=='retry':return d.retry(a,p)
        if op=='restartRepo':return d.restart_repository(a,p)
        if op=='export':return d.export(a,p,r,remote=x.get('remote') is True)
        if op=='confirm':
            d.require(a,'read',p)
            status=d.sync.readback(p,r)
            d.require(a,'read',p)
            return status
        if op=='members':
            return dict(users=d.access.list_users(a),events=d.access.list_events(a,50),projects=d.list_projects(a))
        if op=='setUser':
            with d.write:
                d.access.set_user(a,x['user'],x['role'],x['projects'],x['areas'],x.get('password'),x.get('enabled',True),create_only=x.get('createOnly') is True)
            return dict(saved=True)
        if op in ('toolCatalog','toolDebug','toolEvaluate'):
            from .tool_desk import handle
            return handle(d,a,op,x)
        if op=='grant':
            d.require(a,'export',p)
            return self.grant(a,session,p,b,r)
        if op=='ask':return self.turns.ask(a,session,p,b,r,x)
        if op=='localEvidence':
            from .conversation import local_evidence
            return local_evidence(d,a,p,b,r,x)
        if op=='turnStatus':return self.turns.status(session)
        if op=='turnStop':return self.turns.stop(session)
        if op=='toolCheck':
            from .client_check import run
            return run(self,self.server_port,a,session,p,b,r)
        if op=='revoke':
            return dict(revoked=True,count=self.retire(user=a['user']))
        raise ValueError('未知操作。')
    def retire(self,*,user=None,session=None):
        if not (user or session):return 0
        if session:
            from .access import _digest
            self.previews.retire(_digest(session))
            self.editors.retire(session)
        with self.lock:
            current=[self.grants.pop(key) for key,g in list(self.grants.items())
                     if (user and g['user']==user) or (session and g['session']==session)]
        if current:
            with self.d.v.db(True) as db:
                for g in current:
                    audit(db,g['p'],g['user'],'revoke',dict(reason='logout' if session else 'manual'),
                          bid=g['b'],rid=g['r'])
        return len(current)
    def grant(self,a,session,p,b,r):
        d=self.d
        token=secrets.token_urlsafe(34)
        d.require(a,'export',p)
        if d.access.lookup(session)!=a:raise PermissionError('请重新登录后授权。')
        with d.v.db(True) as db:
            demand(branch(db,p,b)['head']==r,'仅允许为当前最新版本授予工具读取权限。')
            revision(db,p,r)
            audit(db,p,a['user'],'grant',dict(minutes=15),bid=b,rid=r)
            with self.lock:
                d.require(a,'export',p)
                for key,g in list(self.grants.items()):
                    if g['until']<=time.monotonic():self.grants.pop(key)
                    elif g['user']==a['user'] and g.get('purpose')!='check':
                        self.grants.pop(key)
                        audit(db,g['p'],g['user'],'revoke',dict(reason='replaced'),bid=g['b'],rid=g['r'])
                self.grants[digest(token.encode())]=dict(user=a['user'],session=session,p=p,b=b,r=r,until=time.monotonic()+900)
        return dict(grant=token,expires=900)
    def tool(self,token,x):
        d=self.d
        key=digest(token.encode())
        with self.lock:g=self.grants.get(key)
        if not g or g['until']<=time.monotonic():raise PermissionError('工具授权已过期或撤销。')
        a=d.access.lookup(g['session'])
        if not a:raise PermissionError('当前账号的登录状态已失效。')
        p,b,r=(g[k] for k in ('p','b','r'))
        d.require(a,'export',p)
        op=x['tool']
        if g.get('purpose')=='check' and op not in ('overview','parameters'):
            raise PermissionError('本机自检只允许回读概况与参数。')
        with d.v.db() as db:
            demand(branch(db,p,b)['head']==r,'工程已换版，原授权失效。请重新选择版本。')
            rev=revision(db,p,r)
        index=d.v.index(rev)
        if op=='overview':result=dict(branch=b,revision=r,number=rev['number'],summary=rev['summary'],packages=index['packages'][:100])
        elif op=='locate':
            q=str(x.get('query','')).casefold()[:140]
            found=[z for z in index['objects'] if q in z['key'].casefold()]
            result=dict(total=len(found),matches=found[:40],revision=r)
        elif op=='topology':
            result=d.panel.neighborhood(a,p,r,index,x['key'],offset=x.get('offset',0),
                                        section=x.get('section','connections'))
        elif op=='impact':
            result=d.trace(a,p,r,x['key'])[:80]
        elif op=='parameters':
            q=str(x.get('query','')).casefold()[:140]
            result=[z for z in index['parameters'] if q in z['key'].casefold()][:60]
        elif op=='preview':
            # An assistant can request a bounded calculation, never obtain a confirmation token.
            result=d.preview(a,p,b,r,'parameters',dict(changes=x['changes']),simulate=True)
            result['delta'].pop('lines',None)
        else:raise PermissionError('只开放已授权的查询和预演操作。')
        with d.v.db(True) as db:
            demand(branch(db,p,b)['head']==r,'版本已更新，请重新授权。')
            d.require(a,'export',p)
            with self.lock:
                if self.grants.get(key) is not g or g['until']<=time.monotonic():
                    raise PermissionError('工具授权已过期或撤销。')
                audit(db,p,a['user'],'tool',dict(tool=op),bid=b,rid=r)
        return result

class Host(ThreadingHTTPServer):
    # Each browser window requests several independent scripts and style sheets at once.
    request_queue_size=96
    daemon_threads=True
    allow_reuse_address=False
    def __init__(self,desk,port=0):
        super().__init__(('127.0.0.1',port),Handler)
        self.gate=Gateway(desk);self.desk=desk
        self.gate.server_port=self.server_port
        self.addr='127.0.0.1:'+str(self.server_address[1]);self.origin='http://'+self.addr
        self.cookie='nrts_'+secrets.token_hex(7)
        self.window_key=secrets.token_hex(16)
        self.setupkey=secrets.token_urlsafe(24)
        self.assets={'/'+f.name:f for f in WEB.iterdir() if f.is_file() and f.suffix in ('.js','.css','.svg','.html','.woff2')}
        for name in ('editor.js','editor.css','split.js','split.css','worker.js','codicon.ttf','NOTICES.txt'):
            self.assets['/monaco/'+name]=WEB/'monaco'/name
        self.assets['/']=WEB/'index.html'
        self.assets['/official-view.js']=desk.tools/'diagram'/'webview.js'
        self.assets['/libavoid.wasm']=desk.tools/'diagram'/'libavoid.wasm'
    def url(self,entry='projects'):
        params={}
        if self.desk.access.setup_required():params['setup']=self.setupkey
        if entry in ('topology','board','electronics'):params['entry']=entry
        return self.origin+'/'+(('#'+urllib.parse.urlencode(params)) if params else '')
    def server_close(self):
        if hasattr(self,'gate'):
            self.gate.turns.close()
            self.gate.previews.close()
            self.gate.editors.retire()
            self.gate.design.close()
            self.gate.bench.close()
        super().server_close()
    def handle_error(self,request,client_address):
        if not isinstance(sys.exc_info()[1],(ConnectionAbortedError,ConnectionResetError,BrokenPipeError)):
            print('本机请求未完成。',type(sys.exc_info()[1]).__name__,file=sys.stderr)

class Handler(BaseHTTPRequestHandler):
    server_version='NRTS'
    sys_version=''
    def log_message(self,*args):pass
    def reply(self,status,data,kind=None,extra=None):
        if kind is None:
            kind='application/json; charset=utf-8';data=packed(data).encode()
        self.send_response(status)
        for k,v in {'Content-Type':kind,'Content-Length':str(len(data)),'Connection':'close','Cache-Control':'no-store',
                    'Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY',
                    'Cross-Origin-Resource-Policy':'same-origin','Cross-Origin-Opener-Policy':'same-origin',
                    'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data: blob:; connect-src 'self'; frame-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'; object-src 'none'",
                    **(extra or {})}.items():self.send_header(k,v)
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.headers.get_all('Host')!=[self.server.addr]:return self.reply(403,dict(error='来源未授权。'))
        if self.path=='/window' and not self.server.desk.access.setup_required():
            return self.reply(200,self.server.window_key.encode('ascii'),'text/plain')
        design=re.fullmatch(r'/design/view(?:\?code=([A-Z][A-Z0-9]{1,5}))?',self.path)
        if design or self.path=='/electronics/view':
            s=self.server
            cookies=http.cookies.SimpleCookie(self.headers.get('Cookie',''))
            a=s.desk.access.lookup(cookies[s.cookie].value if s.cookie in cookies else '')
            if not a:return self.reply(401,dict(error='请先登录工程库。'))
            try:page=s.gate.design.page(a,design.group(1) or '') if design else s.gate.electronics.view(a)
            except PermissionError:return self.reply(403,dict(error='此账号没有电子设计工作台的读取权限。'))
            except (OSError,ValueError):return self.reply(404,dict(error='本机电子设计组件不可用。'))
            headers=POLICY
            if not s.desk.access.allowed(a,'export',DESIGN_SCOPE if design else SCOPE):
                headers={**POLICY,'Content-Security-Policy':POLICY['Content-Security-Policy'].replace(' allow-downloads','')}
            return self.reply(200,page,'text/html; charset=utf-8',headers)
        f=self.server.assets.get(self.path)
        if not f or not f.is_file():return self.reply(404,dict(error='未找到资源。'))
        kind={'.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8','.svg':'image/svg+xml','.woff2':'font/woff2','.wasm':'application/wasm','.ttf':'font/ttf','.txt':'text/plain; charset=utf-8'}[f.suffix]
        extra=None
        if self.path=='/source-pane.html':
            extra={'X-Frame-Options':'SAMEORIGIN','Content-Security-Policy':"default-src 'none'; script-src 'self'; worker-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'self'; form-action 'none'; base-uri 'none'; object-src 'none'"}
        if self.path=='/panel.html':
            extra={'X-Frame-Options':'SAMEORIGIN','Content-Security-Policy':"default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'self'; form-action 'none'; base-uri 'none'; object-src 'none'"}
        return self.reply(200,f.read_bytes(),kind,extra)
    def reject_post(self,message):
        # Decide and send the denial before touching the body. On Windows a close
        # with unread request data can interrupt delivery of an ordinary 403.
        self.reply(403,dict(error=message))
        lengths=self.headers.get_all('Content-Length') or []
        if (len(lengths)!=1 or not re.fullmatch(r'[0-9]{1,4}',lengths[0])
                or self.headers.get_all('Transfer-Encoding') or self.headers.get_all('Expect')):
            return
        left=int(lengths[0])
        if not 0<left<=8192:return
        deadline=time.monotonic()+0.15
        try:
            while left:
                seconds=deadline-time.monotonic()
                if seconds<=0:break
                self.connection.settimeout(seconds)
                n=len(self.rfile.read1(left))
                if not n:break
                left-=n
        except OSError:
            pass  # The response is complete. There is nothing else to send.
    def do_POST(self):
        s=self.server;d=s.desk
        if self.headers.get_all('Host')!=[s.addr] or self.headers.get_content_type()!='application/json' or self.headers.get('Transfer-Encoding'):
            return self.reject_post('无效来源或请求格式。')
        tools=self.path=='/tools'
        if tools:
            if self.headers.get('Origin') or not self.headers.get('Authorization','').startswith('Bearer '):return self.reject_post('需要专用工具授权。')
        elif self.path!='/api' or self.headers.get_all('Origin')!=[s.origin] or self.headers.get('X-NRTS')!='engineering':
            return self.reject_post('工程操作仅接受本机工作台请求。')
        try:
            lengths=self.headers.get_all('Content-Length') or []
            demand(len(lengths)==1 and lengths[0].isdigit(),'无效请求长度。')
            size=int(lengths[0])
            if size>(128*1024 if tools else 176*1024**2):return self.reply(413,dict(error='导入内容过大，请分批处理。'))
            self.connection.settimeout(90)
            x=json.loads(self.rfile.read(size).decode('utf8'))
            demand(type(x)==dict,'无效请求。')
            if tools:return self.reply(200,s.gate.tool(self.headers['Authorization'][7:],x))
            op=x['op']
            cookies=http.cookies.SimpleCookie(self.headers.get('Cookie',''))
            sid=cookies[s.cookie].value if s.cookie in cookies else ''
            a=d.access.lookup(sid)
            def cookie(v):
                return {'Set-Cookie':s.cookie+'='+v+'; Path=/; HttpOnly; SameSite=Strict'+('' if v else '; Max-Age=0')}
            if op=='session':return self.reply(200,dict(actor=a,setup=d.access.setup_required(),version=__version__,external=d.oidc,
                toolTitles=TITLES if a else {},
                preview=s.gate.previews.read(a) if a else {},
                repo=d.sync.status() if a else None,electronics=bool(a and d.access.allowed(a,'read',SCOPE)),assistantModel=s.gate.turns.model if a else '',
                archiveInstalled=bool(a and d.access.allowed(a,'read',SCOPE) and (s.gate.electronics.root/'SHA256SUMS.json').is_file()),
                assistantModels=getattr(s.gate.turns,'models',[s.gate.turns.model]) if a else [],electronicsExport=bool(a and d.access.allowed(a,'export',SCOPE)),
                workspace=os.getenv('NRTS_DESK_LABEL',d.root.name) if a else '',localExamples=bool(a and workflows.local_home()),
                design=bool(a and d.access.allowed(a,'read',DESIGN_SCOPE) and workflows.local_home() and (workflows.local_home()/'design'/'manifest.json').is_file())))
            if op in ('login','setup','external'):
                if op=='setup':
                    if not secrets.compare_digest(s.setupkey,x.get('setup','')):raise PermissionError('请从本机启动程序打开首次设置。')
                    d.access.setup(x['user'],x['password'])
                new=d.access.login_oidc(x['token']) if op=='external' else d.access.login(x['user'],x['password'])
                if sid:
                    s.gate.turns.stop(sid)
                    d.access.logout(sid)
                    s.gate.retire(session=sid)
                return self.reply(200,dict(actor=d.access.lookup(new)),extra=cookie(new))
            if op=='logout':
                s.gate.turns.stop(sid)
                if sid:
                    d.access.logout(sid)
                    s.gate.retire(session=sid)
                return self.reply(200,{'ok':True},extra=cookie(''))
            if not a:return self.reply(401,dict(error='请先登录，或重新验证已过期的会话。'))
            if op=='stop':
                d.require(a,'manage')
                demand(not s.gate.previews.busy(),'仍有后台预演正在计算，已丢弃的任务也需等待当前计算结束。')
                demand(not s.gate.bench.busy(),'仍有本机电路任务，请从电路试验或器件设计中停止或等待结束。')
                self.reply(200,dict(stopping=True))
                threading.Thread(target=s.shutdown,daemon=True).start()
                return
            data=s.gate.command(a,op,x,sid)
            if isinstance(data,bytes):
                self.reply(200,data,'application/zip',{'Content-Disposition':'attachment; filename="nrts-project.zip"'})
            else:self.reply(200,data)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):return
        except PermissionError as e:self.reply(403,dict(error=str(e) if not e.filename else '无法访问本机存储。'))
        except RepoError as e:self.reply(409,dict(error=str(e)))
        except (KeyError,IndexError,TypeError,OverflowError,UnicodeError,binascii.Error):self.reply(400,dict(error='输入数据不完整或格式不符合要求。'))
        except ValueError as e:self.reply(422,dict(error=str(e)[:680]))
        except Problem as e:self.reply(409,dict(error='NRTS 本机内核未完成操作。'+str(e.code)[:90]))
        except sqlite3.IntegrityError:self.reply(409,dict(error='存在重复记录，已拒绝重复操作。'))
        except Exception as e:
            print('操作中断',type(e).__name__,file=sys.stderr)
            self.reply(500,dict(error='本机操作未完成。请检查日志并在刷新后核对实际版本。'))

