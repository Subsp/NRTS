"""Local Flexo services. Each instance uses a separate Jena TDB2 dataset and temporary service identity."""
from __future__ import annotations
import atexit,contextlib,ctypes,hashlib,json,os,re,secrets,shutil,socket,subprocess,threading,time
from pathlib import Path
import http.client
from urllib.parse import urlsplit
from dataclasses import dataclass
import jwt

class RepoError(RuntimeError):
    pass

def freeport():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]

def java_executable():
    choices=[]
    if os.getenv('NRTS_JAVA'): choices.append(Path(os.environ['NRTS_JAVA']))
    if os.getenv('JAVA_HOME'): choices.append(Path(os.environ['JAVA_HOME'])/'bin'/'java.exe')
    for folder in ['Microsoft','Eclipse Adoptium','Java']:
        choices.extend(sorted((Path(os.environ.get('ProgramFiles','C:/Program Files'))/folder).glob('jdk-21*/bin/java.exe'),reverse=True))
    if shutil.which('java'):choices.append(Path(shutil.which('java')))
    for p in choices:
        if p.is_file():return str(p.resolve())
    raise RepoError('未找到 Java 21，请检查 JAVA_HOME 或 NRTS_JAVA。')

def verify_runtime(tools):
    manifest=json.loads((tools/'checksums.json').read_text('utf8'))
    for name,expect in manifest.items():
        file=tools/name
        if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=expect:
            raise RepoError('运行组件校验失败，请重新解压发行包。组件 '+file.name)
    return len(manifest)

def win_guard():
    """Tie the launched child processes to this instance, including console shutdown."""
    if os.name!='nt':return None
    from ctypes import wintypes as w
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, pointer-size aware.
    U=ctypes.c_size_t
    class BASIC(ctypes.Structure):
        _fields_=[('per_process',ctypes.c_int64),('per_job',ctypes.c_int64),('flags',w.DWORD),
                  ('minimum',U),('maximum',U),('active',w.DWORD),('affinity',U),('priority',w.DWORD),('scheduling',w.DWORD)]
    class LIMITS(ctypes.Structure):
        _fields_=[('basic',BASIC),('io',ctypes.c_uint64*6),('size',U*4)]
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateJobObjectW.restype=w.HANDLE
    k.CreateJobObjectW.argtypes=[w.LPVOID,w.LPCWSTR]
    k.SetInformationJobObject.argtypes=[w.HANDLE,ctypes.c_int,w.LPVOID,w.DWORD]
    k.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE]
    k.CloseHandle.argtypes=[w.HANDLE]
    h=k.CreateJobObjectW(None,None)
    lim=LIMITS()
    lim.basic.flags=0x2000
    if h and k.SetInformationJobObject(h,9,ctypes.byref(lim),ctypes.sizeof(lim)):
        return (k,h)
    if h:k.CloseHandle(h)
    return None

@dataclass
class Reply:
    status:int
    headers:dict
    body:bytes
    def ok(self,*extra):
        if self.status//100!=2 and self.status not in extra:
            raise RepoError('仓库返回 '+str(self.status)+'，未确认本次操作，请查看同步记录。')
        return self
    def json(self):return json.loads(self.body)

class LocalStack:
    def __init__(self,tools:Path,root:Path):
        self.tools=tools.resolve()
        self.root=root.resolve()
        self.root.mkdir(parents=True,exist_ok=True)
        self.port={}
        self.proc={}
        self.secret=secrets.token_urlsafe(48)
        self.jobs=None
        self.closed=threading.Event()
        self.ready=threading.Event()
        self.issue=''
        self.stage='准备本机共享仓库'
        self._threads=[]
        self._life=threading.RLock()
        atexit.register(self.close)
    def url(self,key):
        return 'http://127.0.0.1:'+str(self.port[key])
    def token(self):
        now=int(time.time())
        return jwt.encode(dict(iss=self.url('layer')+'/nrts',aud=['nrts-flexo'],username='nrts-workspace',
                               groups=[],iat=now,exp=now+1800),self.secret,algorithm='HS256')
    def call(self,service,method,path,body=None,*,kind=None,accept=None,headers=None,timeout=100):
        if self.closed.is_set():raise RepoError('服务停止中。')
        if not path.startswith('/') or path.startswith('//') or any(a in path for a in ('..','://','\\','\n','\r')):
            raise ValueError('无效仓库路径。')
        h={'Accept':accept or ('application/json' if service=='api' else 'text/turtle'),
           'Authorization':'Bearer '+self.token(),'Connection':'close'}
        if isinstance(body,(dict,list)):
            kind='application/json';body=json.dumps(body,ensure_ascii=False).encode()
        elif isinstance(body,str):body=body.encode('utf8')
        if kind:h['Content-Type']=kind
        if headers:h.update(headers)
        conn=http.client.HTTPConnection('127.0.0.1', self.port[service], timeout=timeout)
        try:
            conn.request(method,path,body=body,headers=h)
            r=conn.getresponse()
            return Reply(r.status,{k.lower():v for k,v in r.getheaders()},r.read())
        except (OSError,http.client.HTTPException) as e:
            raise RepoError('仓库连接中断或超时，已保留本机版本。重试将先核对仓库现状。') from e
        finally:conn.close()
    def running(self):
        return self.ready.is_set() and all(p.poll() is None for p in self.proc.values()) and len(self.proc)==3
    def _launch(self,key,args,env):
        with self._life:
            if self.closed.is_set():raise RepoError('已中止启动。')
            p=subprocess.Popen(args,env=env,cwd=self.root,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self.proc[key]=p
            if self.jobs:self.jobs[0].AssignProcessToJobObject(self.jobs[1],int(p._handle))
        def drain():
            try:
                with (self.root/(key+'.log')).open('w',encoding='utf8') as f:
                    for raw in p.stdout:
                        if f.tell()>262144:continue
                        s=raw.decode('utf-8','replace')[:400]
                        if not re.search(r'\bWARN\b|\bERROR\b|[A-Za-z]Exception|Error:|OutOfMemory',s): continue
                        s=re.sub(r'(?i)(bearer |authorization[:=]|eyJ)[^\s,]+','[private]',s.replace(self.secret,'[private]'))
                        f.write(s.rstrip()+'\n');f.flush()
            finally:p.stdout.close()
        t=threading.Thread(target=drain,daemon=True)
        t.start();self._threads.append(t)
    def _wait(self,key):
        label={'ds':'图存储服务','layer':'模型仓库服务','api':'工程接口服务'}[key]
        note='请查看本机工程库下的 repository/'+key+'.log。'
        for _ in range(750):
            if self.closed.is_set() or self.proc[key].poll() is not None:raise RepoError(label+'未启动。'+note)
            try:
                with socket.create_connection(('127.0.0.1',self.port[key]),.2):return
            except OSError:self.closed.wait(.12)
        raise RepoError(label+'启动超时。'+note)
    def boot(self):
        try:
            self._start()
        except Exception as exc:
            self.issue=str(exc) if isinstance(exc,RepoError) else '本机仓库启动失败，'+type(exc).__name__
            self.stage='待检查'
            self.close()
        return self
    def _start(self):
        java=java_executable()
        for key in ('ds','layer','api'):
            while True:
                port=freeport()
                if port not in self.port.values():break
            self.port[key]=port
        self.jobs=win_guard()
        env={k:v for k,v in os.environ.items() if k.upper() in ('PATH','SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','SYSTEMDRIVE','NUMBER_OF_PROCESSORS','OS','PROCESSOR_ARCHITECTURE')}
        env.update(TMP=str(self.root),TEMP=str(self.root))
        def j(mb):
            return [java,'-XX:ActiveProcessorCount=3','-Duser.home='+str(self.root),'-Djava.io.tmpdir='+str(self.root),
                    '-Djava.net.preferIPv4Stack=true','-Dfile.encoding=UTF-8','-Xms24m','-Xmx'+str(mb)+'m',
                    '-XX:+UseSerialGC','-XX:TieredStopAtLevel=4']
        jar=self.tools/'fuseki.jar'
        store=self.root/'tdb2'
        if not store.exists():
            self.stage='初始化持久化存储'
            tmp=self.root/('init-'+secrets.token_hex(6));tmp.mkdir()
            res=subprocess.run(j(280)+['-cp',str(jar),'tdb2.tdbloader','--loader=basic','--loc='+str(tmp),str(self.tools/'cluster.trig')],
                    cwd=self.root,env=env,timeout=100,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if res.returncode or not (tmp/'Data-0001').is_dir():
                (self.root/'initialization.log').write_bytes(res.stdout[-8192:])
                locked=b'AccessDenied' in res.stdout or b'tdb.lock' in res.stdout
                if locked:raise RepoError('共享存储暂时无法取得目录写入权限或文件锁，请检查占用后重试。')
                raise RepoError('共享存储初始化未完成，请检查运行组件及可写空间。诊断详情保留在本机初始化日志。')
            tmp.rename(store)
        if not any(store.glob('Data-*')):raise RepoError('仓库目录缺少已初始化的数据，拒绝覆盖。')
        self.stage='启动图存储与项目接口'
        self._launch('ds',j(965)+['-jar',str(jar),'--localhost','--port='+str(self.port['ds']),'--tdb2','--loc='+str(store),'--update','/ds'],env)
        for key in ('layer','api'):
            e=dict(env)
            if key=='layer':
                e.update(FLEXO_MMS_QUERY_URL=self.url('ds')+'/ds/sparql',FLEXO_MMS_UPDATE_URL=self.url('ds')+'/ds/update',
                       FLEXO_MMS_GRAPH_STORE_PROTOCOL_URL=self.url('ds')+'/ds/data',FLEXO_MMS_ROOT_CONTEXT='http://layer1-service',
                       JWT_DOMAIN=self.url(key)+'/nrts',JWT_AUDIENCE='nrts-flexo',JWT_REALM='nrts',JWT_SECRET=self.secret)
            else:
                e.update(FLEXO_HOST='127.0.0.1',FLEXO_PORT=str(self.port['layer']),FLEXO_PROTOCOL='http',FLEXO_SYSMLV2_ORG='sysmlv2')
            self._launch(key,j(970 if key=='layer' else 350)+['-Dlogback.configurationFile='+str(self.tools/'quiet.xml'),'-cp',str(self.tools/key/'*'),
                       'io.ktor.server.netty.EngineMain','-config='+str(self.tools/(key+'.conf')),'-host=127.0.0.1','-port='+str(self.port[key])],e)
        for key in ('ds','layer','api'): self._wait(key)
        self.stage='检查共享仓库'
        r=self.call('layer','GET','/orgs/sysmlv2')
        if r.status==404:
            self.call('layer','PUT','/orgs/sysmlv2','<> <http://purl.org/dc/terms/title> "NRTS"@en .',kind='text/turtle').ok()
        else:r.ok()
        self.call('api','GET','/projects').ok()
        self.stage='共享仓库在线';self.ready.set()
    def close(self):
        with self._life:
            if self.closed.is_set():return
            self.closed.set();self.ready.clear()
            for key,p in reversed(list(self.proc.items())):
                with contextlib.suppress(Exception):
                    if p.poll() is None:p.terminate()
                    try:p.wait(timeout=6)
                    except subprocess.TimeoutExpired:p.kill();p.wait(timeout=4)
            if self.jobs:
                self.jobs[0].CloseHandle(self.jobs[1]);self.jobs=None
            for t in self._threads:t.join(1)

